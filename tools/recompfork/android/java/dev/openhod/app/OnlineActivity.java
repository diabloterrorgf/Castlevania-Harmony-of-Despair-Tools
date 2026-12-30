package dev.openhod.app;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.TextView;

import java.io.File;
import java.io.IOException;
import java.math.BigDecimal;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Play online, opened from the files screen: open a room or join one with what its host sent, for one start. The PC's Mod Loader code
 * checks what is typed (phone_online.py), and can set the game mods as a host's that refused this player for them. While the
 * game plays online it shows the room instead (OnlineRoom), and afterwards it can add the files the host sent.
 */
public class OnlineActivity extends Activity {
    private static final int NOTICE = 1;
    private static final int HOST = 101;
    private static final int JOIN = 102;
    private static final int CODE = 111;
    private static final int DIRECT = 112;
    private Page page;
    private RadioGroup mode;
    private RadioGroup way;
    private TextView kind;
    private TextView down;
    private Button direct;
    private Map<?, ?> codes;   // whether room codes can be used now (roomcodes.py); null: the game on this device has none
    private EditText join;
    private EditText name;
    private EditText port;
    private TextView portLabel;
    private CheckBox router;
    private TextView joinLabel;
    private TextView about;
    private TextView rules;
    private TextView last;
    private Button match;
    private Button start;
    private boolean asked;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        page = new Page(this);
        page.heading("Play online", 26);
        players = page.text("");
        roomText = page.text("");
        fetch = page.button("Get the host's files", v -> {
            fetch.setEnabled(false);
            OnlineRoom.ask(Collections.singletonMap("do", "fetch"));
        });
        share = new CheckBox(this);
        share.setText("Let players download my chapters and game mods (in this game only)");
        share.setOnClickListener(v -> {
            Map<String, Object> ask = new LinkedHashMap<>();
            ask.put("do", "share");
            ask.put("on", share.isChecked());
            OnlineRoom.ask(ask);
        });
        page.list.addView(share, Page.wide());
        back = page.button("Back to the game", v -> startActivity(new Intent(this, GameActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)));
        int form = page.list.getChildCount();
        files = page.text("");
        add = page.button("Add the host's files", v -> loader("Adding the host's files. This can take some minutes...", "add_host", "", (ok, text, all) -> look(text)));
        drop = page.button("Delete them", v -> loader("One moment...", "online_drop", "", (ok, text, all) -> look(text)));
        last = page.text("");
        match = page.button("Set my game mods like the host's", v -> loader("Setting your game mods...", "online_match", "", (ok, text, all) -> {
            tellLast();
            String notes = ContentList.notes(all);
            look(notes.isEmpty() ? text : text + "\n" + notes);
        }));
        page.text("You play with others on a phone or a PC. Steam rooms can't be joined from Android, but a PC that hosts on "
                + "Steam can let players join by direct code too (\"Direct\" in the Online window of HoD Tools). Everybody needs the same version of "
                + "OpenHoD and the same official DLC, but for the character DLC: a player without one sees another character in its place.");
        mode = new RadioGroup(this);
        mode.setId(100);
        radio(mode, JOIN, "Join a room");
        radio(mode, HOST, "Open a room");
        page.list.addView(mode, Page.wide());
        way = new RadioGroup(this);
        way.setId(110);
        way.setPadding(Page.dp(this, 30), 0, 0, 0);
        radio(way, CODE, "Room code: you get a short code to send to the others. No player sees another's IP");
        radio(way, DIRECT, "Direct: the others see your IP, and outside your own Wi-Fi your router has to let them in");
        page.list.addView(way, Page.wide());
        down = page.text("");
        direct = page.button("Use Direct (the others see your IP)", v -> way.check(DIRECT));
        joinLabel = page.text("What the host sent you (a room code or a direct code)");
        join = field(103, InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
        join.addTextChangedListener(new TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {
            }

            @Override
            public void onTextChanged(CharSequence s, int start, int before, int count) {
            }

            @Override
            public void afterTextChanged(Editable s) {
                fields();
            }
        });
        kind = page.text("");
        about = page.text("");
        page.text("Your name in the game");
        name = field(104, InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        portLabel = page.text("Port of this device (leave it as it is unless something else uses it)");
        port = field(105, InputType.TYPE_CLASS_NUMBER);
        router = new CheckBox(this);
        router.setId(106);
        router.setText("Ask the router to open the port, so that players from the internet can join");
        router.setChecked(true);
        router.setOnClickListener(v -> fields());
        page.list.addView(router, Page.wide());
        rules = page.text("");
        start = page.button("Start the game online", v -> start());
        for (int i = form; i < page.list.getChildCount(); i++) {
            offline.add(page.list.getChildAt(i));
        }
        page.button("Back", v -> finish());
        mode.check(JOIN);
        way.check(DIRECT);
        mode.setOnCheckedChangeListener((group, id) -> fields());
        way.setOnCheckedChangeListener((group, id) -> fields());
        fields();
    }

    /** The room's part, while the game runs, and the rest of the page otherwise. */
    private TextView players;
    private TextView roomText;
    private Button fetch;
    private CheckBox share;
    private Button back;
    private TextView files;
    private Button add;
    private Button drop;
    private final List<View> offline = new ArrayList<>();
    private Map<?, ?> shown;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable follow = this::follow;

    private void follow() {
        main.removeCallbacks(follow);
        Map<?, ?> now = GameActivity.running ? OnlineRoom.shown() : Collections.emptyMap();
        if (!now.equals(shown)) {
            shown = now;
            fields();
        }
        main.postDelayed(follow, 500);
    }

    @Override
    protected void onPause() {
        super.onPause();
        main.removeCallbacks(follow);
    }

    private static void visible(View one, boolean yes) {
        one.setVisibility(yes ? View.VISIBLE : View.GONE);
    }

    /** True when the page shows a room. */
    private boolean room() {
        Map<?, ?> now = GameActivity.running ? OnlineRoom.shown() : Collections.emptyMap();
        boolean room = !now.isEmpty(), host = Boolean.TRUE.equals(now.get("host"));
        List<String> lines = new ArrayList<>();
        for (Object one : now.get("players") instanceof List ? (List<?>) now.get("players") : new ArrayList<>()) {
            lines.add(String.valueOf(one));
        }
        players.setText(lines.isEmpty() ? "Nobody else is in the room." : String.join("\n\n", lines));
        String text = now.get("text") instanceof String ? (String) now.get("text") : "";
        roomText.setText(text);
        visible(players, room && (text.isEmpty() || !lines.isEmpty()));
        visible(roomText, room && !text.isEmpty());
        fetch.setEnabled(true);
        visible(fetch, room && Boolean.TRUE.equals(now.get("ask")));
        share.setChecked(Boolean.TRUE.equals(now.get("share")));
        visible(share, room && host && !Boolean.FALSE.equals(now.get("can_share")));
        visible(back, room);
        for (View one : offline) {
            visible(one, !room);
        }
        return room;
    }

    private void radio(RadioGroup group, int id, String words) {
        RadioButton one = new RadioButton(this);
        one.setId(id);
        one.setText(words);
        group.addView(one);
    }

    private EditText field(int id, int type) {
        EditText one = new EditText(this);
        one.setId(id);   // (Android keeps the text when the page is made again)
        one.setInputType(type);
        one.setSingleLine(true);
        page.list.addView(one, Page.wide());
        return one;
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (!asked) {
            look(null);
        }
        fields();
        follow();
    }

    private static final String FREE = "New characters, drops, chests, the shop, pictures, sounds and texts are free. A player who hasn't got "
            + "your new character sees Axe Armor in its place.";

    /** What the page starts with: the name and port of the last time, and the mods everybody in the room needs. */
    private void look(String then) {
        loader(then == null ? "One moment..." : then, "online", "", (ok, text, all) -> {
            asked = ok;
            page.say(ok ? then : text);
            if (!ok) {
                return;
            }
            if (name.getText().length() == 0 && all.get("name") instanceof String) {
                name.setText((String) all.get("name"));
            }
            if (port.getText().length() == 0 && all.get("port") instanceof BigDecimal) {
                port.setText(((BigDecimal) all.get("port")).toPlainString());
            }
            if (then == null && all.get("router") instanceof Boolean) {
                router.setChecked((Boolean) all.get("router"));
            }
            codes = all.get("codes") instanceof Map ? (Map<?, ?>) all.get("codes") : null;
            if (!RoomCodes.usable(codes)) {
                way.check(DIRECT);
            } else if (then == null && !"ip".equals(all.get("way"))) {
                way.check(CODE);
            }
            fields();
            List<String> must = new ArrayList<>();
            for (Object one : all.get("must") instanceof List ? (List<?>) all.get("must") : new ArrayList<>()) {
                must.add(String.valueOf(one));
            }
            rules.setText(must.isEmpty() ? "None of the game mods you have on restricts who can play with you. " + FREE
                    : "Everybody in the room needs these game mods, with the same settings: " + String.join(", ", must)
                    + ". " + FREE + " Turn mods on and off under Mods.");
        });
    }

    /** The way this start goes online: "code-host", "code-join", "ip-host" or "ip-join"; "" when it can't start like this. */
    private String chosen() {
        String of = hosts() ? way.getCheckedRadioButtonId() == CODE ? "code" : "ip" : RoomCodes.kindOf(join.getText().toString());
        if (of.equals("code") && (!RoomCodes.usable(codes) || hosts() && !RoomCodes.downText(codes).isEmpty())) {   // (the server's answer is about new rooms)
            return "";
        }
        return of.equals("code") || of.equals("ip") ? of + (hosts() ? "-host" : "-join") : "";
    }

    private boolean hosts() {
        return mode.getCheckedRadioButtonId() == HOST;
    }

    private void fields() {
        boolean free = !GameActivity.running && !FilesActivity.RUNNING.get();
        Page.keepOn(this, FilesActivity.RUNNING.get());
        add.setEnabled(free);
        drop.setEnabled(free);
        if (room()) {
            page.say(null);
            return;
        }
        tellLast();
        joinLabel.setVisibility(hosts() ? View.GONE : View.VISIBLE);
        join.setVisibility(hosts() ? View.GONE : View.VISIBLE);
        boolean code = hosts() ? way.getCheckedRadioButtonId() == CODE : RoomCodes.kindOf(join.getText().toString()).equals("code");
        String typed = join.getText().toString(), why = code && hosts() ? RoomCodes.downText(codes) : "";
        kind.setText(RoomCodes.kindText(typed, codes));
        visible(kind, !hosts() && !typed.trim().isEmpty());
        visible(way, hosts() && codes != null);
        // (said, and left to the player: Direct shows the IP, so it is never taken by itself)
        down.setText(why + " If one of you plays on a PC, open the room there on Steam and turn \"Direct\" on too: phones then join with its "
                + "direct code. Or open a direct room here.");
        visible(down, !why.isEmpty());
        visible(direct, !why.isEmpty());
        visible(port, !code);
        visible(portLabel, !code);
        visible(router, hosts() && !code && !mobile());
        visible(about, code ? why.isEmpty() : hosts());
        about.setText(code ? (hosts() ? "When the game runs it shows the room code, which the others join with, and you can send it. " : "")
                + "With a room code, chapters and game mods are not sent between players. If somebody lacks one, this page names it."
                : mobile() ? "This device is on mobile data: others can hardly ever reach a room there. Use a Wi-Fi network, or let another player open the room."
                : "When the game runs it shows your direct code, which the others join with, and you can send it. Players in your own network can join. "
                + (router.isChecked() ? "For others the game asks your router to open the port. If the router doesn't do it, the game says so: open the port by hand then, "
                        + "or let somebody else open the room."
                        : "For others you have to open this device's UDP port on your router by hand."));
        start.setEnabled(free && !chosen().isEmpty());
        match.setEnabled(free);
        if (GameActivity.running) {
            page.say("The game is still open: close it first (swipe it away in the recent apps).");
        }
    }

    private boolean mobile() {
        ConnectivityManager net = getSystemService(ConnectivityManager.class);
        NetworkCapabilities has = net.getNetworkCapabilities(net.getActiveNetwork());
        return has != null && has.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR);
    }

    /** Why the last online game ended, from the file OnlineLink wrote. */
    private void tellLast() {
        String text = "";
        boolean mods = false;
        try {
            Object read = Json.read(new String(Files.readAllBytes(OnlineLink.last(getFilesDir()).toPath()), java.nio.charset.StandardCharsets.UTF_8));
            if (read instanceof Map) {
                Object why = ((Map<?, ?>) read).get("text");
                text = why instanceof String ? (String) why : "";
                mods = ((Map<?, ?>) read).get("mods") instanceof String;
            }
        } catch (IOException e) {
            // (it ended well, or there was none)
        }
        last.setText("Last time: " + text);
        last.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
        match.setVisibility(mods ? View.VISIBLE : View.GONE);
        File sent = new File(getFilesDir(), "modloader/host_files.hodlist");   // (phone_content.py HOST_FILES)
        files.setText("Chapters and game mods the last host sent are on this device (" + ((sent.length() >> 20) + 1)
                + " MB). Add them, then join again. The host's version takes the place of another one you have.");
        for (View one : new View[] {files, add, drop}) {
            visible(one, sent.isFile());
        }
    }

    private void loader(String doing, String command, String argument, LoaderClient.Told done) {
        if (GameActivity.running || !FilesActivity.RUNNING.compareAndSet(false, true)) {
            page.say(GameActivity.running ? "The game is still open: close it first (swipe it away in the recent apps)."
                    : "Something else is still going on: try again when it is done.");
            return;
        }
        page.say(doing);
        ContentList.stop(getFilesDir()).delete();   // (pressed on the page Mods as something ended there: not meant for this)
        LoaderClient.ask(this, command, argument, (ok, text, all) -> {
            if (!isDestroyed()) {
                fields();
                done.told(ok, text, all);
            }
        });
        fields();
    }

    /** First asks whether the notice may be shown that keeps the game going behind another app. It starts whatever the answer. */
    private void start() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {"android.permission.POST_NOTIFICATIONS"}, NOTICE);
        } else {
            go();
        }
    }

    @Override
    public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request == NOTICE) {
            go();
        }
    }

    private void go() {
        Map<String, Object> ask = new LinkedHashMap<>();
        ask.put("mode", chosen());
        ask.put("join", join.getText().toString());
        ask.put("name", name.getText().toString());
        ask.put("port", port.getText().toString());
        ask.put("router", router.isChecked());
        loader("Starting...", "online_start", Json.write(ask), (ok, text, all) -> {
            List<String> args = OnlineLink.args(all);
            if (!ok || args == null) {
                page.say(text.isEmpty() ? "The Mod Loader gave no answer." : text);
                return;
            }
            OnlineState.next(args);
            setResult(RESULT_OK, new Intent());   // (the files screen prepares the mods and starts the game)
            finish();
        });
    }
}
