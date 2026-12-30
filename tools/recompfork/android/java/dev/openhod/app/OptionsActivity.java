package dev.openhod.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.util.Log;
import android.view.View;

import java.io.IOException;
import java.util.List;

/**
 * One mod's options, opened from the mods' list (SettingsActivity; extra "mod": its id). What there is to choose comes from the
 * Mod Loader (ModList.Option), so every mod's options are here. Each change is written at once, as on the settings page, and
 * like there everything is shown but can't be changed while the game's screen exists.
 */
public class OptionsActivity extends Activity {
    static final String MOD = "mod";

    private Page page;
    private AlertDialog dialog;
    private boolean locked;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        page = new Page(this);
    }

    /** The game or the Mod Loader may start or end while this page is open. */
    private final Runnable follow = new Runnable() {
        @Override
        public void run() {
            if (locked != locked()) {
                fill(null);
            }
            page.list.postDelayed(this, 500);
        }
    };

    @Override
    protected void onResume() {
        super.onResume();
        fill(null);
        page.list.postDelayed(follow, 500);
    }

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

    private static boolean locked() {
        return GameActivity.running || FilesActivity.RUNNING.get();
    }

    private void fill(String message) {
        View focus = page.list.findFocus();
        Object at = focus == null ? null : focus.getTag();
        page.list.removeAllViews();
        locked = locked();
        page.say(GameActivity.running ? "The game is still open: close it first (swipe it away in the recent apps) to change anything here."
                : locked ? "Something else is still going on: wait until it is done." : message);
        ModList list = null;
        ModList.Mod mod = null;
        String wrong = "This mod is not here any more.";
        try {
            list = new ModList(getFilesDir(), Components.ownMods(this));
            mod = list.byId(getIntent().getStringExtra(MOD));
        } catch (IOException e) {
            Log.w("openhodsettings", "options", e);
            wrong = "The mods can't be shown: " + e.getMessage();
        }
        if (mod == null) {
            page.heading("Options", 26);
            page.text(wrong);
        } else {
            options(list, mod);
        }
        page.button("Back", v -> finish()).setTag("back");
        View again = at == null ? null : page.list.findViewWithTag(at);   // (on a pad the row keeps the focus)
        if (again != null && again.isEnabled()) {
            again.requestFocus();
        }
    }

    private void options(ModList list, ModList.Mod mod) {
        page.heading(mod.title, 26);
        page.text("What you change here counts from the next start of the game." + (mod.on ? "" : " This mod is off: turn it on to use it."));
        boolean keys = false;
        boolean changed = false;
        for (ModList.Option option : mod.options) {
            keys |= option.keyboard;
            changed |= option.chosen != option.standard;
            if (!option.keyboard) {
                row(list, mod, option);
            }
        }
        if (keys) {
            page.heading("Keys on a keyboard", 20);
            page.text("On this device the KEYS button on the screen presses these, in a stage.");
            for (ModList.Option option : mod.options) {
                if (option.keyboard) {
                    row(list, mod, option);
                }
            }
        }
        if (mod.options.isEmpty()) {
            page.text("This mod has no options.");
            return;
        }
        ModList all = list;
        page.button("Back to the defaults", v -> dialog = new AlertDialog.Builder(this).setMessage("Set every option of " + mod.title + " back to its default?")
                .setPositiveButton("Set back", (d, w) -> change(() -> all.defaults(mod)))
                .setNegativeButton("Keep", null).show()).setEnabled(!locked && changed);
    }

    private void row(ModList list, ModList.Mod mod, ModList.Option option) {
        List<String> names = option.names;
        page.list.addView(Choices.row(this, option.label, names.get(option.chosen), null, "option " + option.id, !locked, false,
                v -> dialog = Choices.ask(this, option.label, names, option.chosen, index -> change(() -> list.choose(mod, option, index)))), Page.wide());
    }

    private interface Change {
        void run() throws IOException;
    }

    private void change(Change change) {
        if (locked()) {
            fill(null);
            return;
        }
        String said = null;
        try {
            change.run();
        } catch (IOException e) {
            Log.w("openhodsettings", "option", e);
            said = "Not changed: " + e.getMessage();
        }
        fill(said);
    }
}
