package dev.openhod.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.ConnectivityManager;
import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.net.Network;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Follows the running game's online room, in the place of the PC's Mod Loader: the game serves its live link on a socket of
 * this app's own. What the player has to know is shown over the picture for a while, without taking the pad from the game
 * (no dialog, no focus), and stands in the notice (OnlineService).
 */
final class OnlineLink extends ConnectivityManager.NetworkCallback {
    private static final String TAG = "openhodonline";
    private static final String SOCKET = "hodfork-1";   // (src/hod/platform/localstream.cpp AddressOf)
    private static final long SHOWN = 15000;

    private static final class Said {
        final String text;
        final boolean page;   // (a tap opens the page Play online)
        final long until = SystemClock.uptimeMillis() + SHOWN;

        Said(String text, boolean page) {
            this.text = text;
            this.page = page;
        }
    }

    private final Activity activity;
    private final String id;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final TextView banner;
    private final List<Said> said = new ArrayList<>();
    private final OnlineState state = new OnlineState();
    private final Runnable draw = this::draw;
    private final OnlineRoom room;
    private volatile boolean over;
    private volatile LocalSocket socket;
    private Network network;

    /** id: the HOD_LAUNCH_ID this start of the game has. */
    OnlineLink(Activity activity, String id) {
        this.activity = activity;
        this.id = id;
        int pad = Page.dp(activity, 10);
        banner = new TextView(activity);
        banner.setTextColor(Color.WHITE);
        banner.setTextSize(14);
        banner.setBackgroundColor(0xC0000000);
        banner.setPadding(pad, pad, pad, pad);
        banner.setMaxWidth(Page.dp(activity, 560));
        banner.setFocusable(false);
        banner.setVisibility(View.GONE);
        banner.setOnClickListener(v -> tapped());
        FrameLayout.LayoutParams at = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        at.topMargin = pad * 2;
        activity.addContentView(banner, at);
        room = new OnlineRoom(activity, this::write, this::told);
        OnlineService.start(activity);
        try {
            activity.getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(this, main);
        } catch (RuntimeException e) {
            Log.w(TAG, "the network isn't watched", e);
        }
        new Thread(this::follow, "openhod-online").start();
    }

    /** Above what was added to the screen since. */
    void front() {
        banner.bringToFront();
    }

    /** With the game's screen. */
    void end() {
        over = true;
        main.removeCallbacksAndMessages(null);
        try {
            activity.getSystemService(ConnectivityManager.class).unregisterNetworkCallback(this);
        } catch (RuntimeException e) {
            Log.w(TAG, "the network wasn't watched", e);
        }
        room.end();
        close(socket);
        OnlineService.stop(activity);
    }

    private static void close(LocalSocket one) {
        if (one != null) {
            try {
                one.close();
            } catch (IOException e) {
                Log.w(TAG, "close", e);
            }
        }
    }

    /** The game serves the link once its online start begins, which can take a minute, and keeps its lines until then. */
    private void follow() {
        while (!over) {
            LocalSocket one = new LocalSocket();
            socket = one;
            try {
                one.connect(new LocalSocketAddress(SOCKET, LocalSocketAddress.Namespace.ABSTRACT));
                synchronized (writing) {
                    one.getOutputStream().write(("{\"hello\": \"" + id + "\"}\n").getBytes(StandardCharsets.US_ASCII));
                    linked = true;
                }
                BufferedReader in = new BufferedReader(new InputStreamReader(one.getInputStream(), StandardCharsets.UTF_8));
                for (String line; (line = in.readLine()) != null && !over; ) {
                    room.line(line);
                    if (line.startsWith("{\"ctl")) {   // (for the Mod Loader's room alone, up to 350 KB)
                        continue;
                    }
                    String got = line;
                    main.post(() -> take(got));
                }
            } catch (IOException e) {
                // (not served yet, or the game is ending)
            } finally {
                synchronized (writing) {
                    linked = false;
                }
                close(one);
            }
            SystemClock.sleep(500);
        }
    }

    private final Object writing = new Object();
    private boolean linked;   // (with the lock: the game has had its hello, which must be the first line)

    /** A line of the Mod Loader's room for the game. */
    private void write(String line) {
        synchronized (writing) {
            LocalSocket one = socket;
            if (!linked || one == null) {
                return;
            }
            try {
                one.getOutputStream().write((line + "\n").getBytes(StandardCharsets.US_ASCII));
            } catch (IOException e) {
                Log.w(TAG, "a message to the other players is lost", e);
            }
        }
    }

    private String lastBanner = "";

    /** The room said something new: what the player should know now is shown once. */
    private void told() {
        Object banner = room.now().get("banner");
        if (over || !(banner instanceof String) || ((String) banner).isEmpty() || banner.equals(lastBanner)) {
            return;   // (it is empty for a moment whenever the setups are compared again)
        }
        lastBanner = (String) banner;
        say(lastBanner, true);
    }

    private void take(String line) {
        if (over) {
            return;
        }
        String text = state.line(line);
        if (text != null) {
            say(text, false);   // (never into Android's log: it may hold a player's address; the game's own log has it without)
        }
        String kept = state.kept();
        if (kept != null && !kept.equals(written)) {
            written = kept;
            try {
                TomlFile.write(last(activity.getFilesDir()), kept);
            } catch (IOException e) {
                Log.w(TAG, "the page won't know why", e);
            }
        }
        OnlineService.show(activity, state.summary(), state.failed ? "" : state.join);
        draw();
    }

    private String written;
    private boolean sent;

    static File last(File app) {
        return new File(app, "modloader/online_last.json");
    }

    private void say(String text, boolean page) {
        said.add(new Said(text, page));
        while (said.size() > 3) {
            said.remove(0);
        }
        draw();
    }

    private void draw() {
        main.removeCallbacks(draw);
        long now = SystemClock.uptimeMillis();
        said.removeIf(s -> s.until <= now);
        List<String> lines = new ArrayList<>();
        for (Said s : said) {
            lines.add(s.text);
        }
        String invite = state.invite();
        if (invite != null && !sent) {
            lines.add(invite);
        }
        banner.setText(String.join("\n\n", lines));
        banner.setVisibility(lines.isEmpty() ? View.GONE : View.VISIBLE);
        if (!said.isEmpty()) {
            main.postDelayed(draw, said.get(0).until - now + 50);
        }
    }

    private void tapped() {
        if (state.invite() != null && !sent) {
            sent = activity.getSystemService(android.app.NotificationManager.class).areNotificationsEnabled();   // (the notice still has it)
            draw();
            activity.startActivity(send(state.join));
        } else {
            boolean page = said.stream().anyMatch(s -> s.page);
            said.clear();
            draw();
            if (page) {
                activity.startActivity(FilesActivity.online(activity));
            }
        }
    }

    /** The line alone: the other player pastes the whole message into their Join field. */
    static Intent send(String join) {
        return Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, join),
                "Send it to the other players");
    }

    /** The game's connection belongs to the address it began with. */
    @Override
    public void onAvailable(Network now) {
        if (network != null && !network.equals(now) && !over) {
            say("This device is on another network now. If the others are gone from the game, close it and join again.", false);
        }
        network = now;
    }

    /** What this start's answer from phone_online.py has for the game; null when it isn't one. */
    static List<String> args(Map<?, ?> all) {
        Object given = all.get("args");
        List<String> out = new ArrayList<>();
        for (Object one : given instanceof List ? (List<?>) given : new ArrayList<>()) {
            if (!(one instanceof String) || !((String) one).startsWith("--hod.")) {
                return null;
            }
            out.add((String) one);
        }
        return out.isEmpty() ? null : out;
    }
}
