package dev.openhod.app;

import android.app.Activity;
import android.content.Context;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.content.res.TypedArray;
import android.graphics.Color;
import android.graphics.Insets;
import android.os.Build;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

/**
 * What the app's own pages share: one column that scrolls, and a line at the bottom that stays in sight (say).
 *
 * Android 15 and later draw an app's page under the status bar, the navigation bar, the camera and, with a title bar, under that
 * too. So the pages have no title bar (the heading is part of the page), and everything sits in a frame that keeps clear of
 * what Android reports: also while scrolling nothing slides under a bar. Every text wraps, none is shortened.
 */
final class Page {
    final LinearLayout list;
    private final Activity activity;
    private final TextView message;
    private final View messageBox;
    private final ProgressBar messageBar;
    private final int pad;
    private boolean cutout;
    private Runnable cutoutFound;

    /** In onCreate, right after super.onCreate: makes the page the activity's content. */
    Page(Activity activity) {
        this.activity = activity;
        pad = dp(activity, 16);
        activity.requestWindowFeature(Window.FEATURE_NO_TITLE);
        list = new Column(activity, dp(activity, 640));
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(pad, pad, pad, pad);
        ScrollView scroll = new ScrollView(activity);
        scroll.addView(list, new ScrollView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER_HORIZONTAL));
        message = new TextView(activity);
        message.setTextSize(15);
        message.setTextColor(color(activity, android.R.attr.textColorPrimary));
        message.setPadding(pad, pad * 3 / 4, pad, pad * 3 / 4);
        message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        LinearLayout column = new Column(activity, dp(activity, 640));
        column.setOrientation(LinearLayout.VERTICAL);   // (the bar under the words, not beside them)
        column.addView(message, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        messageBar = bar(activity);
        LinearLayout.LayoutParams under = wide();
        under.setMargins(pad, 0, pad, pad * 3 / 4);
        column.addView(messageBar, under);
        ScrollView box = new Low(activity);
        box.addView(column, new ScrollView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER_HORIZONTAL));
        box.setBackgroundColor(color(activity, android.R.attr.colorControlHighlight));
        box.setVisibility(View.GONE);
        messageBox = box;
        LinearLayout frame = new LinearLayout(activity);
        frame.setOrientation(LinearLayout.VERTICAL);
        frame.addView(scroll, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        frame.addView(box, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        activity.setContentView(frame);
        underTheBars(activity.getWindow());
        frame.setOnApplyWindowInsetsListener((view, insets) -> {
            keepClear(view, insets);
            if (!cutout && insets.getDisplayCutout() != null) {
                cutout = true;
                if (cutoutFound != null) {
                    view.post(cutoutFound);
                }
            }
            return insets;
        });
    }

    /**
     * Whether the screen has a camera hole, notch or island. The display doesn't always tell (seen on Android 16 with one at
     * both ends), the window's insets do, but only once the page is laid out: found runs when it turns out later.
     */
    @SuppressWarnings("deprecation")
    boolean hasCutout(Runnable found) {
        cutoutFound = found;
        cutout |= activity.getWindowManager().getDefaultDisplay().getCutout() != null;
        return cutout;
    }

    /** The line at the bottom; null or empty takes it away. */
    void say(String words) {
        say(words, -1);
    }

    /** As say, with a bar under the words; share: what is done, 0 to 1, or less than 0 for no bar. */
    void say(String words, double share) {
        message.setText(words);
        messageBox.setVisibility(words == null || words.isEmpty() ? View.GONE : View.VISIBLE);
        set(messageBar, share);
    }

    /** A bar for work that says how far it is, in the colours of the game's start picture; hidden until it is set. */
    static ProgressBar bar(Context context) {
        ProgressBar bar = new ProgressBar(context, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(1000);
        bar.setProgressTintList(ColorStateList.valueOf(0xFFB9A26A));
        bar.setVisibility(View.GONE);
        return bar;
    }

    /** share: what is done, 0 to 1; less than 0 hides the bar. */
    static void set(ProgressBar bar, double share) {
        bar.setVisibility(share < 0 ? View.GONE : View.VISIBLE);
        bar.setProgress((int) Math.round(Math.max(0, share) * 1000));
    }

    TextView heading(String words, int size) {
        return add(words, size, android.R.attr.textColorPrimary, size > 22 ? 0 : pad * 3 / 2, pad / 2);
    }

    /** An explaining text. */
    TextView text(String words) {
        return add(words, 14, android.R.attr.textColorSecondary, 0, pad / 2);
    }

    private TextView add(String words, int size, int color, int above, int below) {
        TextView t = label(activity, words, size, color);
        t.setPadding(0, above, 0, below);
        list.addView(t, wide());
        return t;
    }

    static TextView label(Context context, String words, int size, int color) {
        TextView t = new TextView(context);
        t.setText(words);
        t.setTextSize(size);
        t.setTextColor(color(context, color));
        return t;
    }

    Button button(String label, View.OnClickListener click) {
        Button b = new Button(activity);
        b.setText(label);
        b.setAllCaps(false);
        b.setOnClickListener(click);
        list.addView(b, wide());
        return b;
    }

    /** A reason from the Mod Loader as a sentence. */
    static String sentence(String words) {
        return Character.toUpperCase(words.charAt(0)) + words.substring(1) + (words.endsWith(".") ? "" : ".");
    }

    /** The screen stays on while the Mod Loader works for minutes: with a dark one Android stops the app in the middle. */
    static void keepOn(Activity page, boolean busy) {
        if (busy) {
            page.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        } else {
            page.getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }
    }

    static LinearLayout.LayoutParams wide() {
        return new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    }

    /** The app's castle in one colour, for its notices (res/drawable/notice.xml). */
    static int noticeIcon(Context context) {
        return context.getResources().getIdentifier("notice", "drawable", context.getPackageName());
    }

    static int dp(Context context, int size) {
        return Math.round(size * context.getResources().getDisplayMetrics().density);
    }

    static int color(Context context, int attribute) {
        TypedArray found = context.obtainStyledAttributes(new int[] {attribute});
        try {
            return found.getColor(0, Color.GRAY);
        } finally {
            found.recycle();
        }
    }

    /** The same on every Android version: the page's own background goes on behind the bars. */
    @SuppressWarnings("deprecation")
    private static void underTheBars(Window window) {
        boolean light = (window.getContext().getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                != Configuration.UI_MODE_NIGHT_YES;
        window.setStatusBarColor(Color.TRANSPARENT);
        window.setNavigationBarColor(Color.TRANSPARENT);
        window.setNavigationBarContrastEnforced(false);
        WindowManager.LayoutParams values = window.getAttributes();
        values.layoutInDisplayCutoutMode = Build.VERSION.SDK_INT >= 30
                ? WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
                : WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        window.setAttributes(values);
        if (Build.VERSION.SDK_INT >= 30) {
            window.setDecorFitsSystemWindows(false);
            WindowInsetsController controller = window.getInsetsController();
            int dark = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                    | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;   // (dark signs on a light page)
            if (controller != null) {
                controller.setSystemBarsAppearance(light ? dark : 0, dark);
            }
        } else {
            window.getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    | (light ? View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR : 0));
        }
    }

    @SuppressWarnings("deprecation")
    private static void keepClear(View frame, WindowInsets insets) {
        if (Build.VERSION.SDK_INT >= 30) {
            Insets in = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout()
                    | WindowInsets.Type.ime());
            frame.setPadding(in.left, in.top, in.right, in.bottom);
            return;
        }
        android.view.DisplayCutout cut = insets.getDisplayCutout();
        frame.setPadding(Math.max(insets.getSystemWindowInsetLeft(), cut == null ? 0 : cut.getSafeInsetLeft()),
                Math.max(insets.getSystemWindowInsetTop(), cut == null ? 0 : cut.getSafeInsetTop()),
                Math.max(insets.getSystemWindowInsetRight(), cut == null ? 0 : cut.getSafeInsetRight()),
                Math.max(insets.getSystemWindowInsetBottom(), cut == null ? 0 : cut.getSafeInsetBottom()));
    }

    /** As wide as its room, but no wider than a line is good to read (a tablet, a phone on its side). */
    private static final class Column extends LinearLayout {
        private final int most;

        Column(Context context, int most) {
            super(context);
            this.most = most;
        }

        @Override
        protected void onMeasure(int width, int height) {
            super.onMeasure(MeasureSpec.makeMeasureSpec(Math.min(MeasureSpec.getSize(width), most), MeasureSpec.EXACTLY), height);
        }
    }

    /** At most a third of the page: a longer text scrolls in it. */
    private static final class Low extends ScrollView {
        Low(Context context) {
            super(context);
        }

        @Override
        protected void onMeasure(int width, int height) {
            int most = getResources().getDisplayMetrics().heightPixels / 3;
            super.onMeasure(width, MeasureSpec.makeMeasureSpec(most, MeasureSpec.AT_MOST));
        }
    }
}
