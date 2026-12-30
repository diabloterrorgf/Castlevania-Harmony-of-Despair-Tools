package dev.openhod.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.widget.CheckBox;

import java.util.List;

/**
 * Clears records in the game's save (opened from the settings, Saves): what there is and what goes are the Mod Loader's words, the same as
 * in HoD Tools' "Clear Save Data". The player ticks, reads all that goes, and says yes; a copy of the saves is kept first.
 */
public class RecordsActivity extends Activity {
    private Page page;
    private AlertDialog dialog;
    private SaveRecords records;
    private boolean asking;
    /** A clear that a copy of this page asked for, which is gone (dark mode, font size), and what came of it. */
    private static volatile boolean clearing;
    private static volatile String told;

    /** Reads the save as soon as nothing else goes on. */
    private final Runnable follow = new Runnable() {
        @Override
        public void run() {
            if (records == null && !asking && !GameActivity.running && !FilesActivity.RUNNING.get()) {
                String after = told;
                told = null;
                ask("save_records", "", "Reading the save...", after);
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
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        page = new Page(this);
        fill(null);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (records == null && !asking) {
            fill(GameActivity.running ? "The game is still open: close it first (swipe it away in the recent apps)." : clearing ? "Clearing..."
                    : FilesActivity.RUNNING.get() ? "Something else is still going on. The save is read when it is done." : null);
        }
        page.list.post(follow);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (!isChangingConfigurations()) {
            told = null;   // (nobody comes after this page)
        }
        if (dialog != null) {
            dialog.dismiss();
        }
    }

    /** after: what to say once the page is there again (null: the answer's own text). */
    private void ask(String command, String argument, String doing, String after) {
        if (GameActivity.running) {
            fill("The game is still open: close it first (swipe it away in the recent apps).");
            return;
        }
        if (!FilesActivity.RUNNING.compareAndSet(false, true)) {
            fill("Something else is still going on: try again when it is done.");
            return;
        }
        records = null;
        asking = true;
        clearing = command.equals("save_clear");
        fill(doing);
        LoaderClient.ask(this, command, argument, (ok, text, all) -> {
            asking = false;
            boolean cleared = clearing;
            clearing = false;
            if (isDestroyed()) {
                told = !isChangingConfigurations() ? told : cleared ? text : after != null ? after : told;
                return;
            }
            if (command.equals("save_clear")) {   // (what is there now)
                ask("save_records", "", "Reading the save...", text);
                return;
            }
            records = new SaveRecords(all);
            String notes = ContentList.notes(all);
            String said = after != null ? after : text;
            fill(notes.isEmpty() ? said : said.isEmpty() ? notes : said + "\n" + notes);
        });
    }

    private void fill(String message) {
        page.list.removeAllViews();
        page.heading("Clear records in the save", 26);
        page.say(message);
        if (records != null) {
            boolean base = false;
            for (SaveRecords.Group group : records.groups) {
                if (group.base && !base) {
                    base = true;
                    page.text("From here on it is the game's own progress, not a mod's.");
                }
                group(group);
            }
            page.button("Clear what is ticked", v -> sure()).setTag("clear");
        }
        page.button("Back", v -> finish()).setTag("back");
    }

    private void group(SaveRecords.Group group) {
        page.heading(group.title, 20);
        page.text(!group.items.isEmpty() ? group.about : group.unknown.isEmpty() ? "Nothing in this save." : group.unknown);
        for (SaveRecords.Item item : group.items) {
            tick(item.detail.isEmpty() ? item.label : item.label + ": " + item.detail, records.ticked, item.key).setEnabled(!item.empty);
        }
        if (group.uncleared && !group.items.isEmpty()) {
            tick("Also mark the ticked ones as not cleared (the chapters after them lock until they are cleared again)", records.uncleared, group.id);
        }
    }

    private CheckBox tick(String text, java.util.Set<String> to, String key) {
        CheckBox box = new CheckBox(this);
        box.setText(text);
        box.setTextSize(16);
        box.setMinHeight(Page.dp(this, 48));
        box.setChecked(to.contains(key));
        box.setOnCheckedChangeListener((view, on) -> {
            if (on) {
                to.add(key);
            } else {
                to.remove(key);
            }
        });
        page.list.addView(box, Page.wide());
        return box;
    }

    private void sure() {
        List<String> lines = records.lines();
        if (lines.isEmpty()) {
            page.say("Tick what to clear.");
            return;
        }
        String asked = records.asked();
        dialog = new AlertDialog.Builder(this).setMessage("Clear these from the save?\n\n\u2022 " + String.join("\n\u2022 ", lines)
                + "\n\nA copy of the saves is kept first: \"Put earlier saves back\" brings it back.")
                .setPositiveButton("Clear", (d, w) -> ask("save_clear", asked, "Clearing...", null))
                .setNegativeButton("Keep", null).show();
    }
}
