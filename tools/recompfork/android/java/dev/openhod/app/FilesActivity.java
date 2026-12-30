package dev.openhod.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.ActivityManager;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.system.Os;
import android.system.OsConstants;
import android.util.Log;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.ProgressBar;
import android.widget.TextView;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * The app's first screen. With the game's files in place it starts the game at once. Without them, or when the player
 * opens "OpenHoD Settings", it offers:
 * - Choose your game folder: a folder with the player's own Xbox 360 packages (game, title update 2, DLC). What it holds
 *   is said, then one button unpacks and checks it (PickedFolder, phone_game.py); it can be stopped and goes on later.
 * - Bring saves in: a save zip. (Tests bring the game in as a zip too: assets/ replaces the game files.)
 *   Before other saves replace the ones that are here, the player is asked and a copy is kept: Put earlier saves back (SaveChange).
 * - Export saves: the saves (files/OpenHoD, without its cache) go into a zip the player puts where they like.
 *   Removing the app deletes its folder, saves included.
 * - Play online: OnlineActivity. The game itself then talks to the other players; nothing else here goes on the network.
 * - Mods, and Settings: two pages of SettingsActivity. The settings' saves buttons come back here, where the file picker is.
 * The player picks every file in Android's own file picker.
 */
public class FilesActivity extends Activity {
    private static final int PICK_ZIP = 1;
    private static final int EXPORT_SAVES = 2;
    private static final int SETTINGS = 3;
    private static final int GAME_FOLDER = 4;
    private static final int NOTICE = 5;
    private static final int ONLINE = 6;
    private static final String HOW = "OpenHoD plays your own copy of Castlevania: Harmony of Despair.\n\n"
            + "Make a folder on this device (not the Download folder itself, Android doesn't allow that one) and put your own "
            + "Xbox 360 files in it: the game, title update 2 and, if you have them, the DLC. Their names don't matter. Then "
            + "choose that folder here.";
    /** The folders of the app's folder a zip may fill. Anything else in a zip is skipped. */
    private static final String ASSETS = "assets";
    private static final String SAVES = OldNames.SAVES;

    /** One import or export at a time, also across a second copy of this screen (the job's thread outlives it). */
    static final AtomicBoolean RUNNING = new AtomicBoolean();
    /** What the last import or export says, also for a copy of this screen made meanwhile (dark mode, font size). */
    private static volatile String told;
    private final Handler main = new Handler(Looper.getMainLooper());
    private TextView status;
    private ProgressBar bar;
    private final List<Button> buttons = new ArrayList<>();
    private Button play;
    private Button build;
    private Button stop;
    /** The last look at the game folder found something to build. */
    private static volatile boolean ready;
    /** A build can be stopped; other jobs can't. */
    private static volatile boolean building;
    /** The mods are prepared before the game starts; that can be stopped while it builds a character's program part. */
    private static volatile boolean preparing;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (askTerms()) {
            return;
        }
        if (savedInstanceState == null) {
            OnlineState.next(null);   // (one that was asked for and never came to the game)
        }
        boolean asked = getIntent().getComponent() != null
                && getIntent().getComponent().getClassName().endsWith(".Files");
        boolean start = !asked && hasGame() && savedInstanceState == null && !RUNNING.get() && !OwnProgram.unfinished(this);
        if (start && !Components.prepareFirst(this) && !SaveChange.halfDone(getFilesDir())) {   // (else play() may have something to say: below, on a page)
            play();
            return;
        }
        layout();
        if (savedInstanceState == null) {
            onNewIntent(getIntent());
        }
        if (RUNNING.get()) {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            show(told != null ? told : "The Mod Loader is still working.");
            return;
        }
        if (savedInstanceState == null && debugJob()) {
            return;
        }
        if (start) {   // (the mods first: play() says so, and starts the game when they are ready)
            play();
            return;
        }
        String last = told;
        told = null;
        show(last != null ? last : hasGame() ? "The game's files are in place." : HOW);
        if (last == null && (!hasGame() || OwnProgram.unfinished(this)) && savedInstanceState == null && (gameFolder().usable() || gameFiles())) {
            look();   // (a build that was stopped or broke off goes on from here)
        }
    }

    /** Accepted, but the answer could not be kept (no space left): not asked again until the app is started anew. */
    private static volatile boolean acceptedUnsaved;

    /** This screen shows the question about the terms and nothing else. */
    private boolean asking;

    /**
     * Once, before anything else: a page with the Terms of Service and the Privacy Policy, "I accept" and "Close". The answer is a file
     * in the app's folder, the number of the terms, and is told to nobody. Again only when that number is higher (TERMS.md). A debug
     * build asks only with "--es terms ask", so no test and no kit stands before it. -> whether it is asked
     */
    private boolean askTerms() {
        if (acceptedUnsaved) {
            return false;
        }
        boolean debug = (getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
        if (debug && !"ask".equals(getIntent().getStringExtra("terms"))) {
            return false;
        }
        File kept = new File(getFilesDir(), "terms_accepted");
        Licenses all;
        try {
            all = new Licenses(AboutActivity.read(this, "index.json"));
        } catch (IOException e) {
            Log.w("openhodfiles", "terms", e);
            return false;
        }
        int before = Licenses.accepted(kept);
        if (before >= all.terms) {
            return false;
        }
        asking = true;
        Page page = new Page(this);
        page.heading("Before you start", 26);
        page.text(before == 0
                ? "OpenHoD has Terms of Service and a Privacy Policy. Please read them. To use the app, you have to accept the terms."
                : "The Terms of Service have changed since you accepted them. Please read them again. To go on using the app, you have to accept them.");
        for (Licenses.Part text : all.texts) {
            page.button(text.name, v -> startActivity(AboutActivity.text(this, text)));
        }
        page.text("The licences of the code come first: what they allow you doesn't depend on your answer.\n\n"
                + "Your answer stays on this device, nothing is sent. You are asked once, and again only if the terms change in substance.");
        page.button("I accept", v -> {
            try {
                Licenses.accept(kept, all.terms);
            } catch (IOException e) {
                Log.w("openhodfiles", "terms", e);
                acceptedUnsaved = true;   // (goes on, so that saves can be exported and space made)
            }
            // (this screen from its beginning, with what it was opened for; no flags: with the launcher's own, Android would only
            // bring this task to the front and make no new screen)
            startActivity(new Intent(getIntent()).setFlags(0));
            finish();
        });
        page.button("Close", v -> finish());
        return true;
    }

    /**
     * Tests only (debug builds): adb shell am start -n PACKAGE/dev.openhod.app.Files --es zip NAME, or --es export NAME,
     * takes or writes NAME in the app's cache folder instead of a file the picker gives. The result goes to the log
     * (tag openhodfiles) as "files: done ..." or "files: failed ...". A zip's saves then replace the ones that are here without a
     * question (a copy is kept all the same); with --es saves ask it is asked.
     */
    private boolean debugJob() {
        if ((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) == 0) {
            return false;
        }
        String zip = getIntent().getStringExtra("zip");
        String export = getIntent().getStringExtra("export");
        if (zip != null) {
            File file = cacheFile(zip);
            work("Copying the zip's files...", () -> {
                try (InputStream in = new FileInputStream(file)) {
                    return importZip(in, !"ask".equals(getIntent().getStringExtra("saves")));
                }
            });
            return true;
        }
        if (export != null) {
            File file = cacheFile(export);
            work("Writing the saves...", () -> {
                try (OutputStream out = new FileOutputStream(file)) {
                    return writeSaves(out);
                }
            });
            return true;
        }
        return false;
    }

    /** A plain file name in the app's cache folder: nothing that climbs out of it. */
    private File cacheFile(String name) {
        if (name.isEmpty() || name.contains("/") || name.contains("\\") || name.contains("..")) {
            throw new IllegalArgumentException("not a plain file name: " + name);
        }
        return new File(getCacheDir(), name);
    }

    private static final String ONLINE_PAGE = "dev.openhod.app.online";

    /** Opens the page Play online over this one, which is needed below it: it starts the game with what is chosen there. */
    static Intent online(Context context) {
        return new Intent().setClassName(context, "dev.openhod.app.Files").putExtra(ONLINE_PAGE, true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (asking) {
            return;
        }
        if (intent.getBooleanExtra(ONLINE_PAGE, false)) {
            startActivityForResult(new Intent(this, OnlineActivity.class), ONLINE);
        }
    }

    private void layout() {
        Page page = new Page(this);
        page.heading("OpenHoD", 28);
        status = page.text("");
        status.setTextSize(16);
        bar = Page.bar(this);
        page.list.addView(bar, Page.wide());
        build = button(page, "Build the game", v -> build());
        stop = button(page, "Stop", v -> stopBuild());
        play = button(page, "Play", v -> {
            if (!onlineReady) {
                OnlineState.next(null);
            }
            onlineReady = false;
            play();
        });
        online = button(page, "Play online", v -> startActivityForResult(new Intent(this, OnlineActivity.class), ONLINE));
        button(page, "Choose your game folder", v -> pickFolder());
        look = button(page, "Look for new DLC", v -> look());
        button(page, "Mods", v -> startActivity(SettingsActivity.mods(this)));
        button(page, "Settings",
                v -> startActivityForResult(new Intent(this, SettingsActivity.class), SETTINGS));
        button(page, "Bring saves in", v -> pickZip());
        button(page, "Export saves", v -> exportSaves());
        earlier = button(page, "Put earlier saves back", v -> putBack());
        if (OwnProgram.needed(this)) {
            button(page, "Send the build report", v -> shareReport());
        }
        logs = page.button("Share the game's logs", v -> shareLogs());
        if (AboutActivity.there(this)) {   // (always there to read, also during a build)
            page.button("About and licences", v -> startActivity(new Intent(this, AboutActivity.class)));
        }
    }

    private Button button(Page page, String text, View.OnClickListener click) {
        Button button = page.button(text, click);
        buttons.add(button);
        return button;
    }

    private void show(String text) {
        status.setText(text);
        Page.set(bar, -1);
        boolean busy = RUNNING.get();
        for (Button b : buttons) {
            b.setEnabled(!busy);
        }
        play.setEnabled(!busy && hasGame());
        play.setVisibility(hasGame() ? View.VISIBLE : View.GONE);
        online.setEnabled(play.isEnabled());
        online.setVisibility(hasGame() && Components.version(this) != null ? View.VISIBLE : View.GONE);
        build.setText(hasGame() ? "Add the new files" : gameFiles() && OwnProgram.before(this) ? "Update the game" : "Build the game");
        build.setVisibility(ready && !busy ? View.VISIBLE : View.GONE);
        stop.setEnabled(true);
        stop.setVisibility(busy && building ? View.VISIBLE : View.GONE);
        earlier.setVisibility(SaveChange.all(getFilesDir()).isEmpty() ? View.GONE : View.VISIBLE);
        logs.setVisibility(GameLog.newest(logFolder()).isEmpty() ? View.GONE : View.VISIBLE);
        look.setText(hasGame() ? "Look for new DLC" : "Look again");
        look.setVisibility(gameFolder().usable() || gameFiles() && !hasGame() ? View.VISIBLE : View.GONE);
    }

    private Button look;
    private Button earlier;
    private Button logs;
    private Button online;
    /** The mods were prepared for an online start while the player was elsewhere: Play goes on with it. */
    private boolean onlineReady;

    // ---------------------------------------------------------------- the player's game folder
    private PickedFolder gameFolder() {
        return new PickedFolder(this, PickedFolder.GAME);
    }

    private void pickFolder() {
        try {
            startActivityForResult(PickedFolder.picker(), GAME_FOLDER);
        } catch (ActivityNotFoundException e) {   // (some TV boxes and handhelds)
            show("This device has no folder picker: install a file manager that offers one.");
        }
    }

    private void look() {
        packages("game_look", "Looking at your files...");
    }

    private void stopBuild() {
        try {
            new FileOutputStream(preparing ? ContentList.stop(getFilesDir()) : new File(getFilesDir(), ".build_stop")).close();
            stop.setEnabled(false);
        } catch (IOException e) {
            Log.w("openhodfiles", "stop", e);
        }
    }

    /** Opens the folder's packages and has the Mod Loader's Python look at them or build with them. */
    private void packages(String command, String doing) {
        boolean builds = command.equals("game_build");
        if (GameActivity.running) {   // (a look would wait for the room's end: OnlineRoom)
            show("The game is still open: close it first (swipe it away in the recent apps).");
            return;
        }
        if (!RUNNING.compareAndSet(false, true)) {
            show("Something else is still going on: wait for it.");
            return;
        }
        told = doing;
        ready = false;
        building = builds;
        new File(getFilesDir(), ".build_stop").delete();
        new File(getFilesDir(), ".build_progress").delete();
        show(doing);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        PickedFolder folder = gameFolder();
        new Thread(() -> {
            try {
                // (without the folder, the program can still be made anew from the files that are in place, after an app update)
                List<PickedFolder.Opened> files = new ArrayList<>();
                boolean anew = OwnProgram.needed(this) && gameFiles();
                if (folder.usable() || !anew) {
                    try {
                        files = folder.packages();
                    } catch (IOException e) {   // (the folder is gone)
                        if (!anew || hasGame() && !OwnProgram.unfinished(this)) {
                            throw e;
                        }
                    }
                }
                List<PickedFolder.Opened> found = files;
                main.post(() -> LoaderClient.ask(this, command, found, (ok, text, all) -> {
                    ready = Boolean.TRUE.equals(all.get("ready")) || Boolean.TRUE.equals(all.get("stopped")) || builds && !hasGame();   // (stopped, or a file to put right)
                    packagesDone(said(text, all) + (ready && OwnProgram.needed(this) ? DeviceState.warning(this) : ""));
                }));
            } catch (IOException | RuntimeException e) {
                Log.w("openhodfiles", "game folder", e);
                main.post(() -> {
                    RUNNING.set(false);
                    packagesDone("That didn't work: " + e.getMessage());
                });
            }
        }, "openhod-folder").start();
    }

    private static String said(String text, Map<?, ?> all) {
        Object lines = all.get("lines");
        StringBuilder said = new StringBuilder(text);
        for (Object line : lines instanceof List ? (List<?>) lines : new ArrayList<>()) {
            said.append("\n\n").append(line);
        }
        return said.toString();
    }

    /** First asks whether the notice of the build (LoaderService) may be shown. It builds whatever the player answers. */
    private void build() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {"android.permission.POST_NOTIFICATIONS"}, NOTICE);
        } else {
            packages("game_build", "Checking your files...");
        }
    }

    @Override
    public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request == NOTICE) {
            packages("game_build", "Checking your files...");
        }
    }

    /** Called once in a new process, before its first screen: a build that goes on from an earlier one is this one's too. */
    static void takeUp(Context app) {
        File folder = app.getFilesDir();
        if (!Building.goesOn(folder) || !RUNNING.compareAndSet(false, true)) {
            return;
        }
        told = "Your game is still being built...";
        building = true;
        new Thread(() -> {
            while (Building.goesOn(folder)) {
                android.os.SystemClock.sleep(500);
            }
            Map<?, ?> all = Collections.emptyMap();
            try {
                Object read = Json.read(Building.answer(folder));
                all = read instanceof Map ? (Map<?, ?>) read : all;
            } catch (IOException e) {
                // (it left no answer)
            }
            Object text = all.get("text");
            String line = text instanceof String && !((String) text).isEmpty() ? (String) text : "The build ended before it was done. Go on with it.";
            String said = said(Character.toUpperCase(line.charAt(0)) + line.substring(1), all);
            boolean more = !Boolean.TRUE.equals(all.get("ok")) || Boolean.TRUE.equals(all.get("stopped"));
            new Handler(Looper.getMainLooper()).post(() -> {
                Log.i("openhodfiles", "packages: " + said.replace('\n', ' '));
                told = said;
                ready = more;
                building = false;
                RUNNING.set(false);   // (the screens see it: follow)
            });
        }, "openhod-build").start();
    }

    /** What the player can send when a build went wrong or was slow: the device's kind, the steps' times and what this
     *  page says (which can name one of the player's files). The player sees the text in the app they pick before it is sent. */
    private void shareReport() {
        StringBuilder text = new StringBuilder("OpenHoD build report\n").append(device())
                .append("The page says: ").append(status.getText()).append("\n");
        try {
            text.append(new String(java.nio.file.Files.readAllBytes(new File(getFilesDir(), "code/report.txt").toPath()),
                    java.nio.charset.StandardCharsets.UTF_8));
        } catch (IOException e) {
            text.append("No program was made here yet.\n");
        }
        startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain")
                .putExtra(Intent.EXTRA_TEXT, text.toString()), "Send the build report"));
    }

    private String device() {
        StringBuilder text = new StringBuilder();
        ActivityManager.MemoryInfo memory = new ActivityManager.MemoryInfo();
        getSystemService(ActivityManager.class).getMemoryInfo(memory);
        text.append("Device: ").append(Build.MANUFACTURER).append(' ').append(Build.MODEL).append(", ").append(Build.HARDWARE)
                .append(", Android ").append(Build.VERSION.RELEASE).append(" (").append(Build.VERSION.SDK_INT).append(")\n")
                .append("Memory: ").append(memory.totalMem >> 20).append(" MB, processor cores: ")
                .append(Runtime.getRuntime().availableProcessors()).append(", page size: ").append(Os.sysconf(OsConstants._SC_PAGESIZE))
                .append(", heat now: ").append(getSystemService(PowerManager.class).getCurrentThermalStatus()).append(" (0 none, 3 hot)\n")
                .append("App: ").append(Components.version(this)).append("\n");
        return text.toString();
    }

    private File logFolder() {
        return new File(getFilesDir(), "logs");
    }

    /** The game's newest logs and its last crash for whoever helps with a fault (GameLog: without addresses and names). The player reads
     *  all of it here first; nothing leaves the app before they choose where it goes. */
    private void shareLogs() {
        StringBuilder text = new StringBuilder("OpenHoD logs\n").append(device());
        try {
            List<String> names = new ArrayList<>();
            File settings = new File(getFilesDir(), OldNames.SETTINGS);
            if (settings.isFile()) {
                names.add(new TomlFile(settings).get("online.name"));
            }
            text.append(ends()).append('\n').append(GameLog.text(logFolder(), names));
        } catch (IOException | RuntimeException | OutOfMemoryError e) {
            show("The logs can't be read: " + e.getMessage());
            return;
        }
        String all = text.toString();
        TextView words = new TextView(this);
        words.setText(all);
        words.setTextSize(11);
        words.setTypeface(android.graphics.Typeface.MONOSPACE);
        words.setTextIsSelectable(true);
        int pad = Page.dp(this, 16);
        words.setPadding(pad, pad, pad, pad);
        android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        scroll.addView(words);
        dialog = fresh().setTitle("This is all that is shared")
                .setView(scroll)
                .setPositiveButton("Share", (d, w) -> startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain")
                        .putExtra(Intent.EXTRA_SUBJECT, "OpenHoD logs").putExtra(Intent.EXTRA_TEXT, all), "Share the game's logs")))
                .setNegativeButton("Cancel", null).show();
        show("Players' names and addresses are taken out. It still holds facts about this device and which mods and levels are in use.");
    }

    /** How Android says the app ended the last times, newest first: crashes, and when it took the memory. */
    private String ends() {
        StringBuilder out = new StringBuilder();
        if (Build.VERSION.SDK_INT >= 30) {
            for (android.app.ApplicationExitInfo one : getSystemService(ActivityManager.class).getHistoricalProcessExitReasons(null, 0, 20)) {
                String why = one.getReason() == android.app.ApplicationExitInfo.REASON_CRASH ? "crash"
                        : one.getReason() == android.app.ApplicationExitInfo.REASON_CRASH_NATIVE ? "crash in the game's program"
                        : one.getReason() == android.app.ApplicationExitInfo.REASON_ANR ? "it didn't answer"
                        : one.getReason() == android.app.ApplicationExitInfo.REASON_LOW_MEMORY ? "Android needed the memory"
                        : one.getReason() == android.app.ApplicationExitInfo.REASON_SIGNALED ? "ended by signal " + one.getStatus() : null;
                if (why != null) {
                    out.append(new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.ROOT).format(new Date(one.getTimestamp()))).append(": ").append(why)
                            .append(one.getProcessName().contains(":") ? " (the Mod Loader)" : "").append(one.getPss() > 0 ? ", " + (one.getPss() >> 10) + " MB in use" : "").append('\n');
                }
            }
        }
        return out.length() == 0 ? "" : "The app's last ends:\n" + out;
    }

    private void packagesDone(String text) {
        building = false;
        told = text;
        Log.i("openhodfiles", "packages: " + text.replace('\n', ' '));
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (!isDestroyed()) {
            told = null;   // (else the copy of this screen that is there now shows it)
            show(text);
        }
    }

    /** How far the build is, from the file phone_game.py writes. */
    private void showProgress() {
        try {
            Object read = Json.read(new String(java.nio.file.Files.readAllBytes(
                    new File(getFilesDir(), ".build_progress").toPath()), java.nio.charset.StandardCharsets.UTF_8));
            Map<?, ?> all = read instanceof Map ? (Map<?, ?>) read : Collections.emptyMap();
            Object done = all.get("done");
            Object whole = all.get("whole");
            if (done instanceof Number && whole instanceof Number && ((Number) whole).longValue() > 0) {
                String size = Boolean.TRUE.equals(all.get("bytes")) ? ", " + (((Number) done).longValue() >> 20) + " of "
                        + (((Number) whole).longValue() >> 20) + " MB" : "";
                status.setText(all.get("what") + "...\n\n" + ((Number) done).longValue() * 100 / ((Number) whole).longValue() + " %"
                        + size + "\n\nKeep this page open: your phone may build much slower while you use another app or the screen is off. "
                        + "It goes on there too, and you can stop and go on later.");
            }
        } catch (IOException e) {
            // (not written yet, or gone since)
        }
    }

    /** How far the mods are, from the file phone.py writes; what the page showed last stays while there is none. */
    private void showPreparing() {
        String now = ContentList.progressText(getFilesDir());
        if (now != null) {
            boolean stopping = ContentList.stop(getFilesDir()).exists();
            status.setText(stopping ? "Stopping..." : "Preparing the mods...\n\n" + now + "\n\nThis goes on while you use another app.");
            Page.set(bar, stopping ? -1 : ContentList.progressShare(getFilesDir()));
            stop.setVisibility(View.VISIBLE);
            stop.setEnabled(!stopping);
        }
    }

    private boolean hasGame() {
        return gameFiles() && (!OwnProgram.needed(this) || OwnProgram.library(this) != null);
    }

    private boolean gameFiles() {
        return new File(getFilesDir(), ASSETS + "/default.xex").isFile();
    }

    /** Play has made what was new in the program once in this process. */
    private static volatile boolean tried;

    private void play() {
        if (RUNNING.get()) {
            show("The Mod Loader or a copy is still working: wait for it.");
            return;
        }
        if (SaveChange.halfDone(getFilesDir())) {   // (never with half of the saves)
            try {
                SaveChange.recover(getFilesDir());
            } catch (IOException | RuntimeException e) {
                show("The game was not started: other saves were being put in place when the app ended, and the ones before can't be put back yet ("
                        + e.getMessage() + "). Free some space and try again.");
                return;
            }
        }
        if (OwnProgram.unfinished(this) && !tried && gameFiles() && !GameActivity.running) {   // (new DLC: the game would start without it. Once: when that doesn't work, Play still plays)
            tried = true;
            onlineReady = OnlineState.waits();   // (Play goes online after it, as it was asked to)
            build();
            return;
        }
        if (Components.prepareFirst(this)) {
            // What a mod put in place stays in the game until it is prepared again, also when the mod is off or gone.
            ContentList.stop(getFilesDir()).delete();
            ContentList.progress(getFilesDir()).delete();
            preparing = true;
            if (!RUNNING.compareAndSet(false, true)) {
                preparing = false;
                return;
            }
            LoaderClient.ask(this, "prepare", "", (ok, text, all) -> {
                preparing = false;
                String notes = ContentList.notes(all);
                if (isDestroyed()) {
                    told = notes.isEmpty() ? told : notes;   // (for the copy of this screen that is there now)
                    return;
                }
                boolean ready = ok && !Components.prepareFirst(this);
                if (ready && resumed && notes.isEmpty()) {
                    play();
                    return;
                }
                onlineReady = ok && OnlineState.waits();
                text = notes.isEmpty() ? text : text + "\n\n" + notes;
                if (ready && resumed) {   // (read before the game covers it)
                    dialog = fresh().setMessage(notes).setPositiveButton("Play", (d, w) -> play())
                            .setNegativeButton("Not now", null).show();
                    show(text);
                } else {
                    show(onlineReady ? text + "\n\nPlay starts the game online now." : ok ? text : "The game was not started: " + text);
                }
            });
            show("Preparing the mods...");
            return;
        }
        startActivity(new Intent(this, GameActivity.class));
        finish();
    }

    private boolean resumed;

    /** The buttons follow what goes on elsewhere: the Mod Loader may work on after its screen was left. */
    private final Runnable follow = new Runnable() {
        private boolean busy;

        @Override
        public void run() {
            if (busy != RUNNING.get()) {
                busy = !busy;
                if (!busy && told != null) {
                    show(told);
                    told = null;
                    getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                } else {
                    show(status.getText().toString());
                }
            }
            if (busy && building) {
                showProgress();
            } else if (busy && preparing) {
                showPreparing();
            } else if (!busy) {
                ask();   // (a zip that was unpacked for a copy of this screen that is gone)
            }
            main.postDelayed(this, 500);
        }
    };

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        if (status != null) {
            show(status.getText().toString());
            main.post(follow);
            ask();
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        resumed = false;
        main.removeCallbacks(follow);
    }

    private void pickZip() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");   // (some file apps give zips no type)
        intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[] {"application/zip", "application/x-zip-compressed",
                "application/octet-stream"});
        startActivityForResult(intent, PICK_ZIP);
    }

    private void exportSaves() {
        if (!new File(getFilesDir(), SAVES).isDirectory()) {
            show("There are no saves yet.");
            return;
        }
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("application/zip");
        intent.putExtra(Intent.EXTRA_TITLE, "openhod-saves-"
                + new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).format(new Date()) + ".zip");
        startActivityForResult(intent, EXPORT_SAVES);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == SETTINGS) {
            String what = result == RESULT_OK && data != null ? data.getStringExtra(SettingsActivity.DO) : null;
            if (SettingsActivity.EXPORT.equals(what)) {
                exportSaves();
            } else if (SettingsActivity.IMPORT.equals(what)) {
                pickZip();
            } else if (SettingsActivity.PUT_BACK.equals(what)) {
                putBack();
            }
            return;
        }
        if (request == ONLINE) {
            if (result == RESULT_OK) {
                play();
            }
            return;
        }
        if (result != RESULT_OK || data == null || data.getData() == null) {
            return;
        }
        if (request == GAME_FOLDER) {
            try {
                gameFolder().keep(data.getData());
            } catch (SecurityException e) {
                show("Android didn't give lasting access to this folder: choose another one.");
                return;
            }
            look();
            return;
        }
        Uri uri = data.getData();
        if (request == PICK_ZIP) {
            work("Copying the zip's files...", () -> {
                try (InputStream in = getContentResolver().openInputStream(uri)) {
                    if (in == null) {
                        throw new IOException("the file can't be read");
                    }
                    return importZip(in, false);
                }
            });
        } else if (request == EXPORT_SAVES) {
            if (!new File(getFilesDir(), SAVES).isDirectory()) {
                show("There are no saves yet.");
                return;
            }
            work("Writing the saves...", () -> {
                try (OutputStream out = getContentResolver().openOutputStream(uri, "wt")) {
                    if (out == null) {
                        throw new IOException("the place can't be written");
                    }
                    return writeSaves(out);
                }
            });
        }
    }

    private interface Job {
        String run() throws IOException;
    }

    /** Runs a job away from the screen's thread; the screen stays on meanwhile. */
    private void work(String doing, Job job) {
        if (!RUNNING.compareAndSet(false, true)) {
            show("Another copy or export is still running: wait for it.");
            return;
        }
        told = doing;
        show(doing);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        new Thread(() -> {
            String done;
            try {
                done = job.run();
                Log.i("openhodfiles", "files: done " + done);
            } catch (Throwable e) {   // (an Error too: the buttons must come back)
                done = "That didn't work: " + (e.getMessage() != null ? e.getMessage() : e.toString());
                Log.w("openhodfiles", "files: failed " + e, e);
            }
            boolean asks = done == null;
            told = asks ? "The zip has other saves than this device: say which stay." : done;
            RUNNING.set(false);
            String text = told;
            main.post(() -> {
                getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                show(text);
                if (!isDestroyed()) {
                    told = null;   // (else the copy of this screen that is there now shows it)
                    ask();
                }
            });
        }, "openhod-files").start();
    }

    /**
     * Unpacks the zip into a new folder first and puts it in place at the end, so a zip that breaks off leaves everything as it was
     * (SaveZip, SaveChange). When it has other saves than this device the player is asked before anything changes. -> what to say, or
     * null: the question (ask) comes first. sure: it isn't asked (a debug build's test).
     */
    private String importZip(InputStream in, boolean sure) throws IOException {
        gameClosed();
        whole();
        File work = new File(getFilesDir(), IMPORT);
        deleteAll(work);
        if (!work.mkdirs()) {
            throw new IOException("no room for " + work);
        }
        boolean waits = false;
        try {
            SaveZip zip;
            try {
                zip = SaveZip.unpack(in, work, (count, bytes) -> main.post(() ->
                        status.setText("Copying the zip's files... " + count + " files, " + (bytes >> 20) + " MB")));
            } catch (IOException e) {
                throw getFilesDir().getUsableSpace() < 1 << 20 ? new IOException("there is not enough space on this device to unpack the zip. Nothing was changed", e) : e;
            }
            SaveChange change = new SaveChange(getFilesDir(), work, zip.times);
            if (change.asks() && !sure) {
                question = change.question(zip.game);
                asked = zip;
                waits = true;
                return null;
            }
            return putInPlace(zip, true);
        } finally {
            if (!waits) {
                deleteAll(work);   // (also after a zip that broke off or a full disk)
            }
        }
    }

    /** A change of the saves that broke off, and couldn't be undone then, is undone before anything is built on them. */
    private void whole() throws IOException {
        try {
            SaveChange.recover(getFilesDir());
        } catch (IOException | RuntimeException e) {
            throw new IOException("the saves are still half changed from before, and can't be put back yet (" + e.getMessage() + "). Free some space and try again", e);
        }
    }

    private void gameClosed() throws IOException {
        if (GameActivity.running) {
            throw new IOException("the game is still open: close it first (swipe it away in the recent apps)");
        }
    }

    /** What was unpacked goes in place. saves: also in the place of the saves that are here; else only what lies beside them. */
    private String putInPlace(SaveZip zip, boolean saves) throws IOException {
        gameClosed();
        whole();
        File files = getFilesDir();
        File work = new File(files, IMPORT);
        if (!work.isDirectory()) {
            throw new IOException("the unpacked zip is gone: choose it again");
        }
        SaveChange change = new SaveChange(files, work, zip.times);
        tried = false;
        change.keep(saves);
        try {
            change.mark(Components.version(this) != null, OwnProgram.needed(this));   // (first: see there)
            if (zip.game) {
                // The old files step aside first and go only once the new ones are in place.
                File now = new File(files, ASSETS);
                File old = new File(files, ".assets_old");
                deleteAll(old);
                if (now.exists() && !now.renameTo(old)) {
                    throw new IOException("can't move the old game files aside");
                }
                if (!new File(work, ASSETS).renameTo(now)) {
                    old.renameTo(now);
                    throw new IOException("can't move the game files in place");
                }
                deleteAll(old);
            }
        } catch (IOException e) {
            change.forget();
            throw e;
        }
        int count;
        try {
            count = change.put();
        } catch (IOException e) {
            throw zip.game ? new IOException("the game's files are in place, but " + e.getMessage(), e) : e;
        }
        return (zip.game ? "The game's files are in place (" + zip.count + " files, " + (zip.bytes >> 20) + " MB)." : "Done.")
                + (count > 0 ? " Saves brought in: " + count + " files." : "")
                + (SaveChange.copies(files).isEmpty() || count == 0 ? "" : " A copy of the ones before is kept: \"Put earlier saves back\".")
                + (change.bringsDlc() && OwnProgram.needed(this) && hasGame() ? " New DLC came in: press Play, and it is added to the game first. Then press Play again." : "")
                + (change.told().isEmpty() ? "" : " " + change.told());
    }

    private static final String IMPORT = SaveChange.WORK;
    /** A zip that is unpacked and waits for the player's answer; also for a copy of this screen made meanwhile. */
    private static volatile String question;
    private static volatile SaveZip asked;
    private AlertDialog dialog;

    /** One window at a time: the one before goes. */
    private AlertDialog.Builder fresh() {
        if (dialog != null) {
            dialog.dismiss();
        }
        return new AlertDialog.Builder(this);
    }

    private void ask() {
        String text = question;
        SaveZip zip = asked;
        if (text == null || zip == null || RUNNING.get() || isDestroyed() || dialog != null && dialog.isShowing()) {
            return;
        }
        dialog = fresh().setMessage(text)
                .setPositiveButton("Replace", (d, w) -> answer(zip, true))
                .setNegativeButton("Keep mine", (d, w) -> answer(zip, false))
                .setCancelable(false).show();
    }

    private void answer(SaveZip zip, boolean replace) {
        question = null;
        asked = null;
        work(replace ? "Keeping a copy of your saves..." : "Finishing...", () -> {
            try {
                return replace || zip.game ? putInPlace(zip, replace) + (replace ? "" : " Your saves stay as they are.") : "Nothing was changed: your saves stay as they are.";
            } finally {
                deleteAll(new File(getFilesDir(), IMPORT));
            }
        });
    }

    /** The saves that were here before other ones came: the player chooses which. */
    private void putBack() {
        List<String> copies = SaveChange.all(getFilesDir());
        String[] lines = new String[copies.size()];
        for (int i = 0; i < lines.length; i++) {
            lines[i] = SaveChange.about(getFilesDir(), copies.get(i));
        }
        if (lines.length == 0) {
            show("No earlier saves are kept.");
            return;
        }
        dialog = fresh().setTitle("Put earlier saves back").setItems(lines, (d, i) ->
                dialog = fresh().setMessage("Put these saves back?\n\n" + lines[i]
                        + "\n\nThey take the place of the ones that are here now, of which a copy is kept first, too.")
                        .setPositiveButton("Put back", (e, w) -> work("Putting the saves back...", () -> {
                            gameClosed();
                            whole();
                            File work = new File(getFilesDir(), IMPORT);
                            deleteAll(work);
                            try {
                                SaveChange.mark(getFilesDir(), false);
                                SaveChange.putBack(getFilesDir(), copies.get(i), work);
                            } finally {
                                deleteAll(work);
                            }
                            return "The earlier saves are back.";
                        }))
                        .setNegativeButton("Cancel", null).show())
                .setNegativeButton("Cancel", null).show();
    }

    private String writeSaves(OutputStream out) throws IOException {
        File saves = new File(getFilesDir(), SAVES);
        if (!saves.isDirectory()) {
            throw new IOException("there are no saves yet");
        }
        if (!GameActivity.running) {
            whole();
        }
        return "Saves exported: " + SaveZip.write(out, saves) + " files. Choose this zip here to bring them back.";
    }

    private static void deleteAll(File file) {
        SaveChange.deleteAll(file);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (dialog != null) {
            dialog.dismiss();
        }
    }
}
