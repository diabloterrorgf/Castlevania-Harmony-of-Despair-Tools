package dev.openhod.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.Switch;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Two pages, each opened by its own button on the files screen: Mods (mods(Context): the files to add, the installed mods
 * with on, off and order, chapters, music) and Settings (the game settings a phone can use, PhoneSettings, and the
 * saves). Each change is written at once. What goes on is shown on both. While the game's screen exists everything is
 * shown but can't be changed: the game writes the same settings file when it closes.
 */
public class SettingsActivity extends Activity {
    /** This is the page Mods, not Settings (in the intent, so it stays when Android makes the screen again). */
    private static final String MODS = "mods";
    /** What the files screen should do when this one closes: its buttons need the file picker, which it has already. */
    static final String DO = "do";
    static final String EXPORT = "export";
    static final String IMPORT = "import";
    static final String PUT_BACK = "put back";
    private static final int PICK_MOD = 1;
    private static final int MODS_FOLDER = 2;
    private static final int PICK_ROM = 3;
    /** The soundtrack pack the player is choosing their game's file for (the screen may be made again meanwhile). */
    private static volatile String romFor;
    private static volatile boolean romForEnemies;   // (a chapter's or a mod's, not a soundtrack's)
    private static volatile String romSource;        // (what a mod calls the game; null: it is for a chapter or a soundtrack)
    /** What the last look into the mods folder found; null before it. */
    private static volatile List<PickedFolder.Item> inFolder;

    static Intent mods(Context context) {
        return new Intent(context, SettingsActivity.class).putExtra(MODS, true);
    }

    private boolean forMods;
    private File settings;
    private Page page;
    private AlertDialog dialog;
    private boolean locked;
    private boolean busy;
    private String said;
    private int pad;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (savedInstanceState != null && romFor == null) {
            romFor = savedInstanceState.getString("romFor");   // (Android ended the app while the file picker was open)
            romForEnemies = savedInstanceState.getBoolean("romForEnemies");
            romSource = savedInstanceState.getString("romSource");
        }
        forMods = getIntent().getBooleanExtra(MODS, false);
        settings = new File(getFilesDir(), OldNames.SETTINGS);
        pad = Page.dp(this, 16);
        page = new Page(this);
    }

    /** The page follows what goes on elsewhere: a job may have been started by a copy of this screen that is gone. */
    private final Runnable follow = new Runnable() {
        @Override
        public void run() {
            if (busy != FilesActivity.RUNNING.get()) {
                fill(null);
            } else if (busy && stoppable) {
                String now = ContentList.progressText(getFilesDir());
                boolean stopping = ContentList.stop(getFilesDir()).exists();
                page.say(stopping ? "Stopping..." : now == null ? working : working + " " + now,
                        stopping || now == null ? -1 : ContentList.progressShare(getFilesDir()));
            }
            page.list.postDelayed(this, 500);
        }
    };

    @Override
    protected void onPause() {
        super.onPause();
        page.list.removeCallbacks(follow);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (dialog != null) {
            dialog.dismiss();
        }
    }

    /** Filled each time it comes to the front: the game may have been opened or closed, or changed its settings. */
    @Override
    protected void onResume() {
        super.onResume();
        page.list.postDelayed(follow, 500);
        File ours = Components.ownMods(this);
        // (built_in.json: the Mod Loader has never told this version of the app about the mods; the build of the game doesn't)
        boolean unpacked = ours == null || ours.isDirectory();
        if (forMods && ours != null && (!unpacked || !new File(getFilesDir(), "modloader/built_in.json").isFile() || !new File(getFilesDir(), "modloader/content.json").isFile()) && !GameActivity.running && !FilesActivity.RUNNING.get()
                && new File(getFilesDir(), "assets/default.xex").isFile()) {
            loader(unpacked ? "Reading the mods..." : "Unpacking the Mod Loader, once for each version of the app...", "list", "");
            return;
        }
        fill(null);
    }

    private void fill(String message) {
        View focus = page.list.findFocus();
        Object at = focus == null ? null : focus.getTag();
        page.list.removeAllViews();
        said = message;
        busy = FilesActivity.RUNNING.get();
        locked = GameActivity.running || busy;
        Page.keepOn(this, busy);
        page.heading(forMods ? "Mods" : "Settings", 26);
        if (busy) {
            page.say(working);
        } else if (locked) {
            page.say("The game is still open: close it first (swipe it away in the recent apps) to change anything here.");
        } else {
            page.say(message);
        }
        if (busy && stoppable) {
            page.button("Stop", v -> stop()).setTag("stop");
        }
        if (forMods) {
            mods();
        } else {
            settings();
            page.heading("Characters", 20);
            extra("Order of the characters", ExtrasActivity.ORDER);
            page.heading("Saves", 20);
            page.text("Removing the app deletes its saves. Export them to keep a copy.");
            action("Export saves", EXPORT);
            action("Bring saves in", IMPORT);
            if (!SaveChange.all(getFilesDir()).isEmpty()) {
                action("Put earlier saves back", PUT_BACK);
            }
            page.button("Clear records in the save", v -> startActivity(new Intent(this, RecordsActivity.class))).setEnabled(!locked);
        }
        page.button("Back", v -> finish());
        focusAgain(at);
    }

    /** On a pad the button that was pressed keeps the focus; an arrow that has nowhere left to go gives it to the other. */
    private void focusAgain(Object tag) {
        if (tag == null) {
            return;
        }
        String name = tag.toString();
        String other = name.startsWith("up ") ? "down " + name.substring(3)
                : name.startsWith("down ") ? "up " + name.substring(5) : name;
        for (String next : new String[] {name, other}) {
            View view = page.list.findViewWithTag(next);
            if (view != null && view.isEnabled() && view.requestFocus()) {
                return;
            }
        }
        page.list.requestFocus();
    }

    private void failed(String what, Exception e) {
        Log.w("openhodsettings", what, e);
        fill(what + ": " + (e.getMessage() != null ? e.getMessage() : e.toString()));
    }

    // ---------------------------------------------------------------- the Mod Loader
    private static String working = "";   // (what is going on, also for a second copy of this screen)
    private static String unread = "";    // (files that never reached the Mod Loader: said with its answer)
    private static final long SPARE = 50L << 20;
    private static boolean stoppable;     // (it looks for the stop file between two files, or two tracks)

    private void stop() {
        try {
            File file = ContentList.stop(getFilesDir());
            File folder = file.getParentFile();
            if (!folder.isDirectory() && !folder.mkdirs()) {
                throw new IOException("no folder for it");
            }
            new FileOutputStream(file).close();
            page.say("Stopping...");
        } catch (IOException e) {
            failed("It can't be stopped", e);
        }
    }

    /** Has the Mod Loader do something; the page is locked until it answers. */
    private void loader(String doing, String command, String argument) {
        if (GameActivity.running) {
            fill(null);
            return;
        }
        String before = working;
        boolean could = stoppable;
        working = doing;
        stoppable = command.equals("add_many") || command.equals("make_music") || command.equals("take_rom") || command.equals("prepare");
        // (take_rom and make_music with a file come right after its copying, whose Stop still counts)
        boolean first = command.equals("prepare") || (command.equals("take_rom") || command.equals("make_music")) && !argument.contains("\"path\"");
        if (first && !FilesActivity.RUNNING.get()) {   // (what an earlier one left)
            ContentList.stop(getFilesDir()).delete();
            ContentList.progress(getFilesDir()).delete();
        }
        if (!LoaderClient.ask(this, command, argument, (ok, text) -> {
            stoppable = false;
            String more = unread;
            unread = "";
            if (!isDestroyed()) {
                fill(more.isEmpty() ? text : text + "\n" + more);
            }
        })) {
            working = before;
            stoppable = could;
            fill("Something else is still going on: try again when it is done.");
            return;
        }
        fill(null);
    }

    private void pickMod() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");   // (no app knows the type of a .hodmod)
        intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        startActivityForResult(intent, PICK_MOD);
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putString("romFor", romFor);
        state.putBoolean("romForEnemies", romForEnemies);
        state.putString("romSource", romSource);
    }

    /** What take_rom and make_music are asked: for a chapter or music pack, or (source: what it calls the game) for a mod. */
    private static Map<String, Object> asked(String id, String source) {
        Map<String, Object> asked = new LinkedHashMap<>();
        asked.put(source == null ? "id" : "mod", id);
        if (source != null) {
            asked.put("source", source);
        }
        return asked;
    }

    private void pickRom(String entry, boolean enemies) {
        romFor = entry;
        romForEnemies = enemies;
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        startActivityForResult(intent, PICK_ROM);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PICK_MOD && result == RESULT_OK && data != null) {
            List<Uri> chosen = new ArrayList<>();
            ClipData several = data.getClipData();   // (one file comes as getData alone, several in the clip)
            for (int i = 0; several != null && i < several.getItemCount(); i++) {
                chosen.add(several.getItemAt(i).getUri());
            }
            if (chosen.isEmpty() && data.getData() != null) {
                chosen.add(data.getData());
            }
            List<PickedFolder.Item> files = new ArrayList<>();
            for (Uri uri : chosen) {
                files.add(named(uri));
            }
            take(files, null, false);
            return;
        }
        if (result != RESULT_OK || data == null || data.getData() == null) {
            return;
        }
        if (request == PICK_ROM && romFor != null) {
            take(Collections.singletonList(named(data.getData())), romFor, romForEnemies);
        } else if (request == MODS_FOLDER) {
            try {
                new PickedFolder(this, PickedFolder.MODS).keep(data.getData());
                lookForMods();
            } catch (SecurityException e) {
                fill("Android didn't give lasting access to this folder: choose another one.");
            }
        }
    }

    /** A chosen file with the name and size its app gives it. */
    private PickedFolder.Item named(Uri uri) {
        String name = null;
        long size = 0;
        try (Cursor row = getContentResolver().query(uri, new String[] {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE}, null, null, null)) {
            if (row != null && row.moveToFirst()) {
                name = row.getString(0);
                size = row.getLong(1);
            }
        } catch (RuntimeException e) {
            Log.w("openhodsettings", "a chosen file's name", e);
        }
        return new PickedFolder.Item(uri, name == null || name.isEmpty() ? "The file" : name, size);
    }

    private void pickModsFolder() {
        try {
            startActivityForResult(PickedFolder.picker(), MODS_FOLDER);
        } catch (ActivityNotFoundException e) {
            fill("This device has no folder picker: use Add files.");
        }
    }

    /** Lists the folder's .hod* files. Nothing is copied before the player adds one. */
    private void lookForMods() {
        PickedFolder folder = new PickedFolder(this, PickedFolder.MODS);
        new Thread(() -> {
            String said = null;
            try {
                List<PickedFolder.Item> found = new ArrayList<>();
                for (PickedFolder.Item item : folder.files()) {
                    if (ContentList.ours(item.name)) {
                        found.add(item);
                    }
                }
                inFolder = found;
                if (found.isEmpty()) {
                    said = "There are no .hodmod, .hodchapter, .hodmusic or .hodlist files in this folder.";
                }
            } catch (IOException | RuntimeException e) {
                Log.w("openhodsettings", "mods folder", e);
                inFolder = null;
                said = "The mods folder can't be read: " + e.getMessage();
            }
            String text = said;
            runOnUiThread(() -> {
                if (!isDestroyed()) {
                    fill(text);
                }
            });
        }, "openhod-mods-folder").start();
    }

    private void folder() {
        boolean chosen = new PickedFolder(this, PickedFolder.MODS).usable();
        page.button(chosen ? "Choose another mods folder" : "Choose your mods folder", v -> pickModsFolder()).setEnabled(!locked);
        if (!chosen) {
            return;
        }
        page.button("Look in your mods folder", v -> lookForMods()).setEnabled(!locked);
        List<PickedFolder.Item> all = new ArrayList<>();
        for (PickedFolder.Item item : inFolder != null ? inFolder : new ArrayList<PickedFolder.Item>()) {
            if (ContentList.notHere(item.name) == null) {
                all.add(item);
            }
        }
        if (all.size() > 1) {
            page.button("Add all " + all.size() + " files", v -> take(all, null, false)).setEnabled(!locked);
        }
        for (PickedFolder.Item item : inFolder != null ? inFolder : new ArrayList<PickedFolder.Item>()) {
            String why = ContentList.notHere(item.name);
            if (why == null) {
                page.button("Add " + item.name, v -> take(Collections.singletonList(item), null, false)).setEnabled(!locked);
            } else {
                page.text(item.name + ": " + why);
            }
        }
    }

    /**
     * Copies the files into the app and has the Mod Loader check and add them, or make the music of the soundtrack pack
     * music from the one file, or (enemies) keep that file for the enemies of the chapter of that name. Everything else waits
     * meanwhile; the Mod Loader deletes or keeps the copies.
     */
    private void take(List<PickedFolder.Item> files, String music, boolean enemies) {
        if (files.isEmpty()) {
            return;
        }
        if (GameActivity.running || !FilesActivity.RUNNING.compareAndSet(false, true)) {
            fill(GameActivity.running ? null : "Something else is still going on: try again when it is done.");
            return;
        }
        File stop = ContentList.stop(getFilesDir());
        stop.delete();
        ContentList.progress(getFilesDir()).delete();
        working = files.size() == 1 ? "Reading " + files.get(0).name + "..." : "Reading " + files.size() + " files...";
        stoppable = true;
        fill(null);
        new Thread(() -> {   // (from a cloud drive it may take a while)
            File[] older = getCacheDir().listFiles((dir, name) -> name.startsWith("chosen-"));
            for (File f : older != null ? older : new File[0]) {
                f.delete();   // (nothing else is going on: one that broke off left it)
            }
            List<Object> copies = new ArrayList<>();
            List<File> made = new ArrayList<>();
            List<String> failed = new ArrayList<>();
            boolean full = false;
            for (PickedFolder.Item item : files) {
                if (stop.exists() || full) {
                    break;
                }
                // (a game's file is told apart by its ending too)
                String end = item.name.replaceAll("^.*(\\.[A-Za-z0-9]{1,12})$", "$1");
                File copy = new File(getCacheDir(), "chosen-" + made.size() + (end.startsWith(".") && end.length() < 14 ? end : ".file"));
                made.add(copy);
                try {
                    copy(item, copy, stop);
                    Map<String, Object> one = new LinkedHashMap<>();
                    one.put("path", copy.getPath());
                    one.put("name", item.name);
                    copies.add(one);
                } catch (IOException | RuntimeException e) {
                    Log.w("openhodsettings", music != null ? "the player's own copy" : "file " + item.name, music != null ? null : e);
                    copy.delete();
                    full = getCacheDir().getUsableSpace() < SPARE;
                    int after = files.size() - files.indexOf(item) - 1;
                    failed.add(full ? "There is not enough space on this device for " + item.name
                            + (after == 0 ? "." : after == 1 ? " and the file after it." : " and the " + after + " files after it.")
                            : item.name + " could not be copied: " + e.getMessage());
                }
            }
            boolean stopped = stop.exists();
            if (stopped || copies.isEmpty()) {
                for (File f : made) {
                    f.delete();
                }
            }
            runOnUiThread(() -> {
                FilesActivity.RUNNING.set(false);
                stoppable = false;
                if (stopped || copies.isEmpty()) {
                    stop.delete();
                    if (!isDestroyed()) {
                        fill(stopped ? "Stopped: nothing was added." : String.join("\n", failed));
                    }
                    return;
                }
                if (music != null) {
                    Map<String, Object> asked = asked(music, romSource);
                    asked.put("path", made.get(0).getPath());
                    if (enemies) {
                        loader("Reading your copy and making what comes from it, this can take some minutes...", "take_rom", Json.write(asked));
                    } else {
                        loader("Making the music, this can take some minutes...", "make_music", Json.write(asked));
                    }
                } else {
                    unread = String.join("\n", failed);
                    loader("Adding...", "add_many", Json.write(Collections.singletonMap("files", copies)));
                }
            });
        }, "openhod-mod").start();
    }

    private void copy(PickedFolder.Item from, File to, File stop) throws IOException {
        if (from.size > 0 && from.size + SPARE > getCacheDir().getUsableSpace()) {
            throw new IOException("not enough space");
        }
        try (InputStream in = getContentResolver().openInputStream(from.uri); OutputStream out = new FileOutputStream(to)) {
            if (in == null) {
                throw new IOException("its app gives nothing");
            }
            byte[] buffer = new byte[1 << 16];
            for (int n, blocks = 0; (n = in.read(buffer)) > 0; blocks++) {
                out.write(buffer, 0, n);
                if (blocks % 64 == 63 && stop.exists()) {
                    throw new IOException("stopped");
                }
            }
        }
    }

    // ---------------------------------------------------------------- chapters and music
    /** A page of its own (ExtrasActivity); the Mod Loader has to be free for it. */
    private void extra(String label, String which) {
        Button b = page.button(label, v -> startActivity(ExtrasActivity.page(this, which)));
        b.setTag("extra " + which);
        b.setEnabled(!locked);
    }

    private void content(ModList mods) {
        page.heading("Chapters", 20);
        ContentList list;
        try {
            list = new ContentList(getFilesDir());
        } catch (IOException | RuntimeException e) {
            Log.w("openhodsettings", "chapters", e);
            page.text("The chapters and music packs can't be shown: " + e.getMessage());
            return;
        }
        if (list.chapters.isEmpty()) {
            page.text("No chapters were added. Add a .hodchapter file above, and it is in the game's list of chapters.");
        }
        for (ContentList.Entry one : list.chapters) {
            String needs = mods == null || !one.on ? null : ContentList.missing(one, mods);
            pack(one, one.chapter > 0 ? "Chapter " + one.chapter + ": " + one.title : one.title,
                    !one.problem.isEmpty() ? Page.sentence(one.problem)
                            : !one.rom.isEmpty() ? "It needs your own copy of " + one.rom + ": what comes from it is made on this device."
                            : needs != null ? needs : one.author.isEmpty() ? "" : "By " + one.author);
            if (!one.rom.isEmpty() && one.problem.isEmpty()) {
                page.button("Choose your copy of " + one.rom, v -> {
                    romSource = null;
                    pickRom(one.id, true);
                }).setEnabled(!locked);
            }
        }
        for (ContentList.Entry one : list.chapters) {
            if (one.on && one.chapter > 32) {   // (the game's own menu for the music ends there)
                extra("Music of chapters above 32", ExtrasActivity.MUSIC);
                break;
            }
        }
        for (ContentList.Rom rom : list.roms) {
            page.text("Your copy of " + rom.name + " (" + ((rom.bytes + (1 << 20) - 1) >> 20) + " MB) is kept in this app for the mods, chapters and "
                    + "music packs that are made with it. It is only read, and never leaves this device.");
            page.button("Remove your copy of " + rom.name, v -> show(new AlertDialog.Builder(this)
                    .setMessage("Remove your copy of " + rom.name + " from this app? Your own file stays where it is, and chapters that are in the game and mods that have their files keep them.")
                    .setPositiveButton("Remove", (d, w) -> loader("Removing your copy...", "drop_rom", rom.game))
                    .setNegativeButton("Keep", null))).setEnabled(!locked);
        }
        page.heading("Music", 20);
        if (list.music.isEmpty()) {
            page.text("The game plays its own music. Add a .hodmusic file above for more.");
            return;
        }
        page.text("A music pack that is on adds its tracks to the ones you choose from in the game. It changes nothing by itself, "
                + "except in chapters made for it.");
        boolean on = false;
        List<String> gone = new ArrayList<>();
        for (ContentList.Entry one : list.music) {
            on |= one.on;
            if (one.unlisted) {
                gone.add(one.title);
            }
            pack(one, one.title, !one.problem.isEmpty() ? Page.sentence(one.problem) : one.rom.isEmpty()
                    ? one.tracks + (one.tracks == 1 ? " track" : " tracks")
                    : "Its music is made on this device from your own copy of " + one.rom + ".");
            if (!one.rom.isEmpty() && one.problem.isEmpty()) {
                if (one.here) {
                    page.button("Make its music", v -> loader("Making the music, this can take some minutes...", "make_music",
                            Json.write(asked(one.id, null)))).setEnabled(!locked);
                } else {
                    page.button("Choose your copy of " + one.rom, v -> {
                        romSource = null;
                        pickRom(one.id, false);
                    }).setEnabled(!locked);
                }
            }
        }
        page.button("Back to the game's own music", v -> {
            if (gone.isEmpty()) {
                loader("Taking the music packs out...", "own_music", "");
                return;
            }
            show(new AlertDialog.Builder(this).setMessage("This removes " + String.join(" and ", gone) + ": the file isn't in this app, so to have the music again you need it. "
                    + "The other music packs only go off.")
                    .setPositiveButton("Remove", (d, w) -> loader("Taking the music packs out...", "own_music", ""))
                    .setNegativeButton("Keep", null));
        })
                .setEnabled(!locked && on);
    }

    /** A chapter or a music pack: its switch puts it into the game or takes it out, the cross removes it. */
    private void pack(ContentList.Entry one, String title, String below) {
        Switch on = new Switch(this);
        on.setText(title);
        on.setTextSize(16);
        on.setMinHeight(3 * pad);
        on.setSwitchPadding(pad);
        on.setTag("on " + one.id);
        on.setChecked(one.on);
        on.setEnabled(!locked && !one.unlisted && (one.on || one.problem.isEmpty() && one.rom.isEmpty()));
        on.setOnCheckedChangeListener((view, checked) -> page.list.post(() -> loader(
                checked ? "Putting " + one.title + " into the game..." : "Taking " + one.title + " out...", checked ? "put_in" : "take_out", one.id)));
        LinearLayout.LayoutParams first = Page.wide();
        first.topMargin = pad / 2;
        page.list.addView(on, first);
        if (one.unlisted) {   // (it can't go in again without its file)
            page.text((below.isEmpty() ? "" : below + "\n") + (one.editor ? "It came in with your saves, from the Level Editor on a PC."
                    : "It came in with your saves, without its file. Add the file to turn it off and on here."));
        } else if (!below.isEmpty()) {
            page.text(below);
        }
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.END);
        sign(row, "\u2715", "Remove " + one.title, "remove " + one.id, true,
                v -> show(new AlertDialog.Builder(this).setMessage("Remove " + one.title + "?"
                                + (one.unlisted ? " Its file isn't in this app: to have it again you need the file." : ""))
                        .setPositiveButton("Remove", (d, w) -> loader("Removing " + one.title + "...", "drop", one.id))
                        .setNegativeButton("Keep", null)));
        page.list.addView(row, Page.wide());
    }

    // ---------------------------------------------------------------- mods
    private void mods() {
        page.heading("Add files", 20);
        page.text("Mods, chapters, music packs and lists: .hodmod, .hodchapter, .hodmusic and .hodlist. Mod profiles (.hodprofile) go in here too.");
        page.button("Add files", v -> pickMod()).setEnabled(!locked);
        folder();
        content(modList());
    }

    /** The mods' own part of the page; null when they can't be shown. */
    private ModList modList() {
        page.heading("Installed mods", 20);
        ModList list;
        try {
            list = new ModList(getFilesDir(), Components.ownMods(this));
        } catch (IOException e) {
            Log.w("openhodsettings", "mods", e);
            page.text("The mods can't be shown: " + e.getMessage());
            return null;
        }
        if (!list.partOfGame.isEmpty()) {
            page.text("Part of OpenHoD now, so there is nothing to turn on: " + String.join(", ", list.partOfGame) + ".");
        }
        if (list.mods.isEmpty()) {
            page.text(list.partOfGame.isEmpty() ? "No mods are installed on this device." : "No other mods are installed on this device.");
            return list;
        }
        page.text("Play gets the mods ready after a change. Where two mods change the same thing, the lower one builds "
                + "on the upper one.");
        for (ModList.Mod mod : list.mods) {
            row(list, mod);
        }
        page.button("Prepare the mods that are on", v -> loader("Preparing the mods...", "prepare", ""))
                .setEnabled(!locked);
        extra("Mod profiles: sets of mods to switch between", ExtrasActivity.PROFILES);
        extra("Mods that change the same things", ExtrasActivity.OVERLAPS);
        extra("Newer versions of your mods", ExtrasActivity.UPDATES);
        return list;
    }

    /** The name with its switch over the whole width, what the mod does, then its buttons: a long name has room. */
    private void row(ModList list, ModList.Mod mod) {
        Switch on = new Switch(this);
        on.setText(mod.title);
        on.setTextSize(16);
        on.setMinHeight(3 * pad);
        on.setSwitchPadding(pad);
        on.setTag("on " + mod.id);
        on.setChecked(mod.on);
        on.setEnabled(!locked && mod.id != null && (mod.problem == null && !mod.lacksGame() || mod.on));
        on.setOnCheckedChangeListener((view, checked) -> change(() -> {
            List<String> also = list.turn(mod, checked);
            return also.isEmpty() ? null : "Turned off too, because they need it: " + String.join(", ", also);
        }));
        LinearLayout.LayoutParams first = Page.wide();
        first.topMargin = pad / 2;
        page.list.addView(on, first);
        String below = mod.problem != null ? Page.sentence(mod.problem) : mod.summary;
        if (!below.isEmpty()) {
            page.text(below);
        }
        if (mod.problem == null && !mod.game.isEmpty()) {
            page.text(mod.lacksGame() ? list.refusal(mod) : !mod.gameText.isEmpty() ? mod.gameText : "More of it can be made from your own copy of " + mod.game + ".");
            if (mod.gameHere) {
                page.button("Make its files", v -> loader("Making the mod's files, this can take some minutes...", "take_rom",
                        Json.write(asked(mod.id, mod.source)))).setEnabled(!locked);
            } else {
                page.button("Choose your copy of " + mod.game, v -> {
                    romSource = mod.source;
                    pickRom(mod.id, true);
                }).setEnabled(!locked);
            }
        }
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.END);
        int place = list.mods.indexOf(mod);
        if (!mod.options.isEmpty()) {
            Button options = sign(row, "Options", "Options of " + mod.title, "options " + mod.id, true,
                    v -> startActivity(new Intent(this, OptionsActivity.class).putExtra(OptionsActivity.MOD, mod.id)));
            options.setAllCaps(false);
            options.setEnabled(true);   // (that page is locked by itself)
        }
        sign(row, "\u25B2", "Move " + mod.title + " up", "up " + mod.id, mod.id != null && place > 0, v -> move(list, mod, -1));
        sign(row, "\u25BC", "Move " + mod.title + " down", "down " + mod.id, mod.id != null && place + 1 < list.mods.size()
                && list.mods.get(place + 1).id != null, v -> move(list, mod, 1));
        sign(row, "\u2715", "Remove " + mod.title, "remove " + mod.id, mod.id != null && !mod.ours,
                v -> show(new AlertDialog.Builder(this).setMessage("Remove " + mod.title + "?")
                        .setPositiveButton("Remove", (d, w) -> loader("Removing the mod...", "remove", mod.id))
                        .setNegativeButton("Keep", null)));
        page.list.addView(row, Page.wide());
    }

    private Button sign(LinearLayout row, String sign, String what, String tag, boolean can, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(sign);
        b.setContentDescription(what);
        b.setTag(tag);
        b.setEnabled(!locked && can);
        b.setOnClickListener(click);
        b.setMinWidth(4 * pad);
        b.setMinimumWidth(4 * pad);
        row.addView(b, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return b;
    }

    private void move(ModList list, ModList.Mod mod, int by) {
        change(() -> {
            list.move(mod, by);
            return null;
        });
    }

    private void show(AlertDialog.Builder made) {
        dialog = made.show();
    }

    private interface Change {
        String run() throws IOException;
    }

    /** Makes a change, then shows the page as the files are now (posted: the view that was touched goes away). */
    private void change(Change change) {
        page.list.post(() -> {
            if (GameActivity.running || FilesActivity.RUNNING.get()) {
                fill(null);
                return;
            }
            try {
                fill(change.run());
            } catch (IOException e) {
                failed("Not changed", e);
            }
        });
    }

    // ---------------------------------------------------------------- the game's settings
    private void settings() {
        TomlFile file;
        try {
            file = new TomlFile(settings);
        } catch (IOException e) {
            Log.w("openhodsettings", "settings", e);
            page.text("The game's settings can't be read: " + e.getMessage());
            return;
        }
        for (PhoneSettings.Group group : PhoneSettings.GROUPS) {
            page.heading(group.title, 20);
            for (PhoneSettings.Item item : group.items) {
                if (PhoneSettings.shown(item, file)) {
                    choice(item, file);
                }
            }
            if (group.items.get(0).keys[0].equals(PhoneSettings.TOUCH)) {
                page.button("Move the buttons", v -> startActivity(new Intent(this, TouchMoveActivity.class))).setEnabled(!locked);
            }
        }
    }

    /** The setting, below it what is chosen, below that what it does; a tap opens the choices as a list over the whole width. */
    private void choice(PhoneSettings.Item item, TomlFile file) {
        boolean noCamera = item.keys[0].equals(PhoneSettings.CAMERA) && !page.hasCutout(() -> fill(said));
        String now = noCamera ? "This screen has none, so there is nothing to choose." : item.shown(file);
        LinearLayout row = Choices.row(this, item.label, now, noCamera ? null : item.note, item.keys[0], !locked, noCamera, v -> choose(item, file));
        page.list.addView(row, Page.wide());
    }

    private void choose(PhoneSettings.Item item, TomlFile file) {
        int now = item.index(file);
        List<String> names = new ArrayList<>(Arrays.asList(item.names));
        if (now < 0) {
            names.add(item.shown(file));   // (set elsewhere, for example in the game: shown, and left alone)
        }
        dialog = Choices.ask(this, item.label, names, now < 0 ? names.size() - 1 : now, index -> {
            if (index < item.values.length) {
                set(item, index);
            }
        });
    }

    private void set(PhoneSettings.Item item, int index) {
        if (!GameActivity.running && !FilesActivity.RUNNING.get()) {
            try {
                PhoneSettings.change(settings, item, index);
            } catch (IOException e) {
                failed("Not saved", e);
                return;
            }
        }
        fill(null);
    }

    // ---------------------------------------------------------------- views
    private void action(String label, String what) {
        page.button(label, v -> {
            setResult(RESULT_OK, new Intent().putExtra(DO, what));
            finish();
        }).setEnabled(!locked || what.equals(EXPORT));
    }
}
