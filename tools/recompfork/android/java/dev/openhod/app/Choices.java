package dev.openhod.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ArrayAdapter;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.List;

/** A setting on the app's pages: its row, and the list of its choices (SettingsActivity, OptionsActivity). */
final class Choices {
    interface Pick {
        void picked(int index);
    }

    private Choices() {
    }

    /** The setting, below it what is chosen, below that what it does (or null). none: there is nothing to choose, now says why. */
    static LinearLayout row(Activity activity, String label, String now, String note, String tag, boolean can, boolean none,
                            View.OnClickListener click) {
        int pad = Page.dp(activity, 16);
        LinearLayout row = new LinearLayout(activity);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(4 * pad);
        row.setPadding(0, pad / 2, 0, pad / 2);
        row.addView(Page.label(activity, label, 16, android.R.attr.textColorPrimary), Page.wide());
        row.addView(Page.label(activity, now, 16, none ? android.R.attr.textColorSecondary : android.R.attr.colorAccent), Page.wide());
        if (note != null) {
            row.addView(Page.label(activity, note, 14, android.R.attr.textColorSecondary), Page.wide());
        }
        TypedValue press = new TypedValue();
        activity.getTheme().resolveAttribute(android.R.attr.selectableItemBackground, press, true);
        row.setBackgroundResource(press.resourceId);
        row.setContentDescription(label + ": " + now + (note == null ? "" : ". " + note));
        row.setTag(tag);
        boolean on = can && !none;
        row.setEnabled(on);
        row.setFocusable(on);
        row.setAlpha(on || none ? 1 : 0.5f);
        if (on) {
            row.setOnClickListener(click);
        }
        return row;
    }

    /** The choices as a list over the whole width; now: the chosen one, -1 for none. pick hears of another one only. */
    static AlertDialog ask(Activity activity, String label, List<String> names, int now, Pick pick) {
        int pad = Page.dp(activity, 16);
        TextView title = Page.label(activity, label, 20, android.R.attr.textColorPrimary);   // (Android's own ends in dots)
        title.setPadding(3 * pad / 2, 5 * pad / 4, 3 * pad / 2, pad / 2);
        ArrayAdapter<String> list = new ArrayAdapter<String>(activity, android.R.layout.simple_list_item_single_choice, names) {
            @Override
            public View getView(int at, View old, ViewGroup parent) {
                TextView line = (TextView) super.getView(at, old, parent);
                line.setSingleLine(false);
                line.setEllipsize(null);
                line.setTextSize(16);
                line.setPadding(3 * pad / 2, pad / 2, 3 * pad / 2, pad / 2);
                return line;
            }
        };
        return new AlertDialog.Builder(activity).setCustomTitle(title)
                .setSingleChoiceItems(list, now, (d, index) -> {
                    d.dismiss();
                    if (index != now) {
                        pick.picked(index);
                    }
                }).setNegativeButton("Cancel", null).show();
    }
}
