package dev.openhod.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.math.BigDecimal;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/**
 * Five small pages of what the PC's Mod Loader has too (tools/modloader/phone_extras.py): the mods' profiles, mods that change the same
 * things, newer versions of mods, the order of the characters, and the music of chapters above 32. Opened from SettingsActivity. Each asks the
 * Mod Loader when it opens and after each change; the words are in Extras. GitHub is asked only when the player presses the button for it.
 */
public class ExtrasActivity extends Activity {
    static final String PROFILES = "profiles";
    static final String OVERLAPS = "overlaps";
    static final String UPDATES = "updates";
    static final String ORDER = "char_order";
    static final String MUSIC = "chapter_music";
    private static final String TAG = "openhodextras";
    private static final String WHICH = "which";
    private static final int IMPORT = 1;
    private static final int EXPORT = 2;
    private static final int ASKED = 8000;       // (modupdates.py TIMEOUT)
    private static final int LOADED = 60000;

    static Intent page(Context context, String which) {
        return new Intent(context, ExtrasActivity.class).putExtra(WHICH, which);
    }

    /** A download that this process works at, also for a copy of this page made meanwhile. */
    private static volatile boolean fetching;
    private static volatile boolean stop;

    private String which;
    private Page page;
    private int pad;
    private AlertDialog dialog;
    private Map<?, ?> all = Collections.emptyMap();       // (the Mod Loader's last answer; empty before the first)
    private Map<?, ?> results = Collections.emptyMap();   // (of the last look for newer versions)
    private List<String[]> order = new ArrayList<>();
    private boolean moved;       // (an order that isn't saved yet)
    private String exporting;    // (the profile whose file the player chooses a place for)

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        which = getIntent().getStringExtra(WHICH);
        exporting = state == null ? null : state.getString("exporting");
        unsaved = state == null ? null : state.getStringArrayList("order");
        pad = Page.dp(this, 16);
        page = new Page(this);
        fill(null);
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putString("exporting", exporting);
        ArrayList<String> uuids = new ArrayList<>();
        for (String[] one : order) {
            uuids.add(one[0]);
        }
        state.putStringArrayList("order", moved ? uuids : unsaved);
    }

    private ArrayList<String> unsaved;   // (an order moved about in a copy of this page that is gone)
    private String said;
    private boolean waits;               // (the page shows that something is going on)

    /** What goes on elsewhere, or in a copy of this page that is gone, ends without a word to this one. */
    private final Runnable follow = new Runnable() {
        @Override
        public void run() {
            if (waits != (busy() != null)) {
                if (all.isEmpty() && waits) {
                    load();
                } else {
                    fill(null);
                }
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
    protected void onResume() {
        super.onResume();
        if (all.isEmpty() && busy() == null) {
            load();
        } else {
            fill(said);   // (its own work may be going on: the file picker was in front)
        }
        page.list.postDelayed(follow, 500);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        stop |= fetching;   // (nobody would take what comes)
        if (dialog != null) {
            dialog.dismiss();
        }
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        leave();
    }

    private void leave() {
        if (!moved) {
            finish();
            return;
        }
        show(new AlertDialog.Builder(this).setMessage("The new order isn't saved yet.")
                .setPositiveButton("Save it", (d, w) -> saveOrder(true)).setNegativeButton("Leave it as it was", (d, w) -> finish()));
    }

    // ---------------------------------------------------------------- the Mod Loader
    private static String busy() {
        return GameActivity.running ? "The game is still open: close it first (swipe it away in the recent apps)."
                : FilesActivity.RUNNING.get() ? "Something else is still going on: wait until it is done." : null;
    }

    private void load() {
        ask("One moment...", which, Collections.<String, Object>emptyMap(), null);
    }

    /** then: what happens with an answer that says yes; null: the page shows it. */
    private void ask(String doing, String command, Map<String, Object> argument, Consumer<Map<?, ?>> then) {
        if (busy() != null || !FilesActivity.RUNNING.compareAndSet(false, true)) {
            fill(null);
            return;
        }
        fill(doing);
        LoaderClient.ask(this, command, Json.write(argument), (ok, text, answer) -> {
            if (isDestroyed()) {
                return;
            }
            if (ok && then != null) {
                then.accept(answer);
            } else if (ok) {
                take(answer);
                fill(text);
            } else {
                fill(text);
            }
        });
    }

    private void take(Map<?, ?> answer) {
        all = answer;
        if (which.equals(ORDER)) {
            order = Extras.order(answer);
            moved = unsaved != null;
            if (moved) {
                List<String> before = unsaved;
                order.sort(java.util.Comparator.comparingInt(one -> before.contains(one[0]) ? before.indexOf(one[0]) : before.size()));
                unsaved = null;
            }
        }
    }

    private static Map<String, Object> with(Object... pairs) {
        Map<String, Object> out = new LinkedHashMap<>();
        for (int i = 0; i + 1 < pairs.length; i += 2) {
            out.put((String) pairs[i], pairs[i + 1]);
        }
        return out;
    }

    // ---------------------------------------------------------------- the page
    private boolean free;

    private void fill(String message) {
        View focus = page.list.findFocus();
        Object at = focus == null ? null : focus.getTag();
        page.list.removeAllViews();
        String why = busy();
        free = why == null;
        waits = !free;
        said = message;
        page.say(message != null && !message.isEmpty() ? message : fetching ? "Still downloading..." : why);
        switch (which) {
            case PROFILES:
                profiles();
                break;
            case OVERLAPS:
                overlaps();
                break;
            case UPDATES:
                updates();
                break;
            case ORDER:
                order();
                break;
            default:
                music();
        }
        page.button("Back", v -> leave()).setTag("back");
        View again = at == null ? null : page.list.findViewWithTag(at);   // (on a pad the row keeps the focus)
        if (again == null || !again.isEnabled() || !again.requestFocus()) {
            page.list.requestFocus();
        }
    }

    private Button button(String label, String tag, View.OnClickListener click) {
        Button b = page.button(label, click);
        b.setTag(tag);
        b.setEnabled(free);
        return b;
    }

    private void show(AlertDialog.Builder box) {
        if (dialog != null) {
            dialog.dismiss();
        }
        dialog = box.show();
    }

    // ---------------------------------------------------------------- profiles
    private void profiles() {
        page.heading("Mod profiles", 26);
        page.text("A profile is a set of your mods, with their order and options. Switching to one turns its mods on and all others off. Chapters and "
                + "music stay as they are.");
        button("Save the mods that are on now", "save", v -> name("Name of the profile", "", name -> save(name)));
        button("Add a profile from a file", "import", v -> pick(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), IMPORT));
        if (!all.isEmpty() && Extras.list(all.get("profiles")).isEmpty()) {
            page.text("There are no profiles yet.");
        }
        for (Object o : Extras.list(all.get("profiles"))) {
            Map<?, ?> p = Extras.map(o);
            String name = Extras.text(p.get("name"));
            page.heading(name + (Extras.yes(p.get("matches")) ? " (on now)" : ""), 18);
            page.text(Extras.profile(p));
            button("Switch to " + name, "switch " + name, v -> ask("Switching to " + name + "...", PROFILES, with("do", "switch", "name", name), null))
                    .setEnabled(free && !Extras.yes(p.get("matches")));
            button("Change " + name, "change " + name, v -> change(name));
        }
    }

    private void change(String name) {
        List<String> what = Arrays.asList("Save the mods that are on now in it", "Rename", "Copy", "Save as a file, to share it", "Delete");
        show(new AlertDialog.Builder(this).setTitle(name).setNegativeButton("Cancel", null).setItems(what.toArray(new String[0]), (d, index) -> {
            switch (index) {
                case 0:
                    save(name);
                    break;
                case 1:
                    name("New name", name, now -> ask("One moment...", PROFILES, with("do", "rename", "name", name, "new", now), null));
                    break;
                case 2:
                    ask("One moment...", PROFILES, with("do", "duplicate", "name", name), null);
                    break;
                case 3:
                    exporting = name;
                    pick(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("application/octet-stream")
                            .putExtra(Intent.EXTRA_TITLE, name + ".hodprofile"), EXPORT);
                    break;
                default:
                    show(new AlertDialog.Builder(this).setMessage("Delete the profile " + name + "? The mods stay as they are.")
                            .setPositiveButton("Delete", (e, w) -> ask("One moment...", PROFILES, with("do", "delete", "name", name), null))
                            .setNegativeButton("Keep", null));
            }
        }));
    }

    private void save(String name) {
        boolean there = false;
        for (Object o : Extras.list(all.get("profiles"))) {
            there |= Extras.text(Extras.map(o).get("name")).equalsIgnoreCase(name.trim());
        }
        if (!there) {
            ask("Saving...", PROFILES, with("do", "save", "name", name), null);
            return;
        }
        show(new AlertDialog.Builder(this).setMessage("Replace the profile " + name + " with the mods that are on now?")
                .setPositiveButton("Replace", (d, w) -> ask("Saving...", PROFILES, with("do", "save", "name", name, "replace", true), null))
                .setNegativeButton("Keep", null));
    }

    private void name(String title, String now, Consumer<String> then) {
        EditText field = new EditText(this);
        field.setSingleLine(true);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        field.setText(now);
        field.setSelection(now.length());
        LinearLayout box = new LinearLayout(this);
        box.setPadding(pad * 3 / 2, pad / 2, pad * 3 / 2, 0);
        box.addView(field, Page.wide());
        show(new AlertDialog.Builder(this).setTitle(title).setView(box).setNegativeButton("Cancel", null)
                .setPositiveButton("OK", (d, w) -> then.accept(field.getText().toString())));
        if (dialog.getWindow() != null) {
            dialog.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);
        }
        field.requestFocus();
    }

    private void pick(Intent intent, int request) {
        try {
            startActivityForResult(intent, request);
        } catch (ActivityNotFoundException e) {
            fill("This device has no app that shows files.");
        }
    }

    private interface Work {
        void run() throws IOException;
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        String name = exporting;
        exporting = null;
        Uri place = result == RESULT_OK && data != null ? data.getData() : null;
        if (place == null || request == EXPORT && name == null) {
            return;
        }
        File file = new File(getCacheDir(), "chosen-profile.hodprofile");
        if (request == IMPORT) {
            copy("Reading the file...", () -> {
                try (InputStream in = getContentResolver().openInputStream(place); OutputStream out = new FileOutputStream(file)) {
                    pour(in, out);
                }
            }, () -> ask("Adding the profile...", PROFILES, with("do", "import", "path", file.getPath()), null));
            return;
        }
        ask("Saving the file...", PROFILES, with("do", "export", "name", name, "path", file.getPath()), answer -> {
            take(answer);
            copy("Saving the file...", () -> {
                try (InputStream in = new FileInputStream(file); OutputStream out = getContentResolver().openOutputStream(place, "wt")) {
                    pour(in, out);
                } finally {
                    file.delete();
                }
            }, () -> fill(Extras.text(answer.get("text"))));
        });
    }

    /** A small file, away from the screen's thread. */
    private void copy(String doing, Work work, Runnable then) {
        if (!FilesActivity.RUNNING.compareAndSet(false, true)) {
            fill(null);
            return;
        }
        fill(doing);
        new Thread(() -> {
            String wrong = null;
            try {
                work.run();
            } catch (IOException | RuntimeException e) {
                Log.w(TAG, "a profile's file", e);
                wrong = "That didn't work: " + (e.getMessage() == null ? e.toString() : e.getMessage());
            }
            String said = wrong;
            runOnUiThread(() -> {
                FilesActivity.RUNNING.set(false);
                if (isDestroyed()) {
                    return;
                }
                if (said != null) {
                    fill(said);
                } else {
                    then.run();
                }
            });
        }, "openhod-profile").start();
    }

    private static void pour(InputStream in, OutputStream out) throws IOException {
        if (in == null || out == null) {
            throw new IOException("its app gives nothing");
        }
        byte[] buffer = new byte[1 << 14];
        long most = 2 << 20;   // (profiles.py takes 1 MB, and says so)
        for (int n; most > 0 && (n = in.read(buffer)) > 0; most -= n) {
            out.write(buffer, 0, n);
        }
    }

    // ---------------------------------------------------------------- mods that change the same things
    private void overlaps() {
        page.heading("Mods that change the same things", 26);
        if (all.isEmpty()) {
            return;
        }
        page.text(Extras.overlaps(all));
        for (Object o : Extras.list(all.get("pairs"))) {
            Map<?, ?> pair = Extras.map(o);
            List<?> titles = Extras.list(pair.get("titles"));
            View head = page.heading(Extras.text(titles.get(0)) + " and " + Extras.text(titles.get(1)), 18);
            head.setFocusable(true);   // (so a pad scrolls the page)
            page.text(Extras.overlap(pair));
        }
        for (Object note : Extras.list(all.get("notes"))) {
            page.text(Page.sentence(Extras.text(note)));
        }
    }

    // ---------------------------------------------------------------- newer versions of mods
    private void updates() {
        page.heading("Newer versions of your mods", 26);
        page.text("Some mods say where on GitHub their newer versions are. This app asks there only when you press the button. "
                + "GitHub then sees your internet address and which of these mods are asked for, nothing else about you.");
        if (all.isEmpty()) {
            return;
        }
        boolean some = !Extras.list(all.get("ask")).isEmpty();
        if (some) {
            button("Look for newer versions", "look", v -> look());
        } else {
            page.text("None of your mods says where newer versions are. You can still add a newer file by hand on the page Mods.");
        }
        if (fetching) {
            page.button("Stop", v -> {
                stop = true;
                page.say("Stopping...");
            }).setTag("stop");
        }
        for (Object o : Extras.list(all.get("versions"))) {
            Map<?, ?> mod = Extras.map(o);
            String id = Extras.text(mod.get("id")), title = Extras.text(mod.get("title"));
            Map<?, ?> result = Extras.map(results.get(id));
            page.heading(title, 18);
            page.text(Extras.update(mod, result));
            String get = Extras.download(mod, result);
            if (get != null) {
                button(get, "get " + id, v -> show(new AlertDialog.Builder(this)
                        .setMessage(get + " from GitHub? It takes the place of version " + Extras.text(mod.get("version")) + ". That one is kept, so you can go back.")
                        .setPositiveButton("Get it", (d, w) -> download(id, title)).setNegativeButton("Not now", null)));
            }
            if (Extras.number(mod.get("backups")) > 0 || Extras.yes(mod.get("shipped"))) {
                button("Back to the version before", "back " + id, v -> show(new AlertDialog.Builder(this).setMessage("Go back to the version of " + title + " before the last update?")
                        .setPositiveButton("Go back", (d, w) -> changed("Going back...", "update_back", with("id", id))).setNegativeButton("Keep this one", null)));
            }
        }
    }

    private File answers() {
        return new File(getCacheDir(), "mod_updates.json");
    }

    private static HttpURLConnection open(URL url) throws IOException {
        return (HttpURLConnection) url.openConnection();
    }

    private interface Fetch {
        /** The answers to write down, or null when it was stopped. */
        Map<String, Object> run(ModFetch from);
    }

    /** Something from the network, away from the screen's thread, with Stop; then the Mod Loader reads the answers. */
    private void fetch(String doing, List<?> hosts, Fetch what, Runnable then) {
        if (busy() != null || !FilesActivity.RUNNING.compareAndSet(false, true)) {
            fill(null);
            return;
        }
        stop = false;
        fetching = true;
        fill(doing);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        new Thread(() -> {
            String wrong = null;
            try {
                Map<String, Object> got = what.run(new ModFetch(ExtrasActivity::open, hosts, () -> stop));
                if (got == null) {
                    wrong = "Stopped. Nothing was changed.";
                } else {
                    TomlFile.write(answers(), Json.write(got));
                }
            } catch (IOException | RuntimeException e) {
                Log.w(TAG, "from GitHub", e);
                wrong = "That didn't work: " + (e.getMessage() == null ? e.toString() : e.getMessage());
            }
            String said = wrong;
            runOnUiThread(() -> {
                fetching = false;
                FilesActivity.RUNNING.set(false);
                if (isDestroyed()) {
                    return;
                }
                getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                if (said != null) {
                    fill(said);
                } else {
                    then.run();
                }
            });
        }, "openhod-updates").start();
    }

    private void tell(String words, double share) {
        runOnUiThread(() -> {
            if (!isDestroyed() && fetching && !stop) {
                page.say(words, share);
            }
        });
    }

    private void look() {
        List<?> asked = Extras.list(all.get("ask"));
        long most = Extras.number(all.get("most"));
        fetch("Asking GitHub...", Extras.list(all.get("hosts")), from -> from.all(asked, most, ASKED, n -> tell("Asking GitHub...", (double) n / asked.size())),
                () -> ask("Comparing the versions...", "updates_read", with("answers", answers().getPath()), answer -> {
                    results = Extras.map(answer.get("results"));
                    fill(Extras.text(answer.get("text")));
                }));
    }

    private void download(String id, String title) {
        File file = new File(getCacheDir(), "chosen-update.hodmod");
        ask("One moment...", "update_get", with("id", id, "answers", answers().getPath()), answer -> {
            Map<?, ?> get = Extras.map(answer.get("get"));
            String url = Extras.text(get.get("url"));
            long size = Extras.number(answer.get("size"));
            String doing = "Getting " + title + "...";
            long[] told = {0};
            fetch(doing, Extras.list(answer.get("hosts")), from -> {
                Map<String, Object> got = from.get(url, Extras.map(get.get("headers")), Extras.number(answer.get("most")), file, LOADED, n -> {
                    if (n - told[0] > 1 << 16) {
                        told[0] = n;
                        tell(doing + " " + Extras.size(n) + (size > 0 ? " of " + Extras.size(size) : ""), size > 0 ? Math.min(1, (double) n / size) : -1);
                    }
                });
                return got == null ? null : added(got, url);
            }, () -> changed("Checking and adding " + title + "...", "update_put", with("id", id, "answers", answers().getPath())));
        });
    }

    /** The answers of the look with this one: the Mod Loader asks for both again. */
    private Map<String, Object> added(Map<String, Object> got, String url) {
        Map<String, Object> out = new LinkedHashMap<>();
        try {
            for (Map.Entry<?, ?> e : Extras.map(Json.read(new String(java.nio.file.Files.readAllBytes(answers().toPath()), java.nio.charset.StandardCharsets.UTF_8))).entrySet()) {
                out.put(Extras.text(e.getKey()), e.getValue());
            }
        } catch (IOException e) {
            Log.w(TAG, "the answers are gone", e);   // (the Mod Loader says so)
        }
        out.put(url, got);
        return out;
    }

    /** A mod's file is another one now, or stays: the list is read again either way, and what was said stays on the page. */
    private void changed(String doing, String command, Map<String, Object> argument) {
        if (busy() != null || !FilesActivity.RUNNING.compareAndSet(false, true)) {
            fill(null);
            return;
        }
        fill(doing);
        LoaderClient.ask(this, command, Json.write(argument), (ok, text, answer) -> {
            new File(getCacheDir(), "chosen-update.hodmod").delete();
            if (isDestroyed()) {
                return;
            }
            if (ok) {   // (what was found before says nothing about the version that is there now)
                Map<Object, Object> left = new LinkedHashMap<>(results);
                left.remove(argument.get("id"));
                results = left;
            }
            ask(text, UPDATES, Collections.<String, Object>emptyMap(), now -> {
                take(now);
                fill(text);
            });
        });
    }

    // ---------------------------------------------------------------- the order of the characters
    private void order() {
        page.heading("Order of the characters", 26);
        page.text("The order in Character Select, also for characters of mods that are on.");
        for (int i = 0; i < order.size(); i++) {
            String[] one = order.get(i);
            LinearLayout row = new LinearLayout(this);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setMinimumHeight(4 * pad);
            LinearLayout words = new LinearLayout(this);
            words.setOrientation(LinearLayout.VERTICAL);
            words.addView(Page.label(this, one[1], 16, android.R.attr.textColorPrimary), Page.wide());
            if (!one[2].isEmpty()) {
                words.addView(Page.label(this, one[2], 14, android.R.attr.textColorSecondary), Page.wide());
            }
            row.addView(words, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
            int at = i;
            sign(row, "\u25B2", "Move " + one[1] + " up", "up " + one[0], i > 0, v -> move(at, -1));
            sign(row, "\u25BC", "Move " + one[1] + " down", "down " + one[0], i + 1 < order.size(), v -> move(at, 1));
            page.list.addView(row, Page.wide());
        }
        if (!order.isEmpty()) {
            button("Save this order", "save", v -> saveOrder(false)).setEnabled(free && moved);
            button("Back to the game's own order", "own", v -> ask("Saving...", ORDER, with("order", new ArrayList<Object>()), null))
                    .setEnabled(free && (moved || !Extras.list(all.get("order")).isEmpty()));
        }
    }

    private void sign(LinearLayout row, String sign, String what, String tag, boolean can, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(sign);
        b.setContentDescription(what);
        b.setTag(tag);
        b.setEnabled(free && can);
        b.setOnClickListener(click);
        b.setMinWidth(4 * pad);
        b.setMinimumWidth(4 * pad);
        row.addView(b, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
    }

    private void move(int at, int by) {
        Collections.swap(order, at, at + by);
        moved = true;
        String[] one = order.get(at + by);
        fill(null);
        View other = page.list.findViewWithTag((by < 0 ? "down " : "up ") + one[0]);   // (an arrow with nowhere left to go gives the focus to the other)
        View same = page.list.findViewWithTag((by < 0 ? "up " : "down ") + one[0]);
        View next = same != null && same.isEnabled() ? same : other;
        if (next != null) {
            next.requestFocus();
        }
    }

    private void saveOrder(boolean leave) {
        List<Object> uuids = new ArrayList<>();
        for (String[] one : order) {
            uuids.add(one[0]);
        }
        ask("Saving...", ORDER, with("order", uuids), leave ? answer -> finish() : null);
    }

    // ---------------------------------------------------------------- music of chapters above 32
    private void music() {
        page.heading("Music of chapters above 32", 26);
        page.text("For chapters up to 32 you choose the music in the game. For the others you choose it here; that counts before the game's own music menu.");
        if (all.isEmpty()) {
            return;
        }
        String problem = Extras.text(all.get("problem"));
        if (!problem.isEmpty()) {
            page.text(Page.sentence(problem));
        }
        List<String> names = Extras.tracks(all), cues = Extras.cues(all);
        if (Extras.list(all.get("chapters")).isEmpty()) {
            page.text("No chapter above 32 is in the game.");
        }
        for (Object o : Extras.list(all.get("chapters"))) {
            Map<?, ?> c = Extras.map(o);
            String number = Extras.text(c.get("chapter"));
            page.heading("Chapter " + number + ": " + Extras.text(c.get("title")), 18);
            for (String[] slot : Extras.SLOTS) {
                String cue = Extras.text(Extras.map(c.get("picks")).get(slot[0]));
                page.list.addView(Choices.row(this, slot[1], Extras.picked(all, cue), null, slot[0] + " " + number, free, false,
                        v -> dialog = Choices.ask(this, slot[1], names, cues.indexOf(cue),
                                index -> ask("Saving...", MUSIC, with("chapter", new BigDecimal(number), slot[0], cues.get(index)), null))), Page.wide());
            }
        }
    }
}
