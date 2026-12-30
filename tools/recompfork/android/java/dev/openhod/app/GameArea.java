package dev.openhod.app;

import android.app.Activity;
import android.graphics.Color;
import android.os.Build;
import android.view.DisplayCutout;
import android.view.RoundedCorner;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;

/** The full screen part of the game's screen: no bars of Android's, and the picture beside or behind the camera (ScreenArea). */
final class GameArea {
    interface Listener {
        /** The picture's room in pixels, what may be covered at its sides, and whether the screen has a camera cut-out. */
        void changed(int width, int height, int marginX, int marginY, boolean cutout);
    }

    private final View content;
    private final boolean behind;
    private final Listener listener;
    private ScreenArea area = ScreenArea.of(false, 0, 0, 0, 0, 0);
    private boolean cutout;
    /** The picture's shape while it stands at the top (TouchArea.below), else null. */
    private String atTop;

    /** content: the view that fills the window; its padding becomes the black bars. */
    GameArea(Activity activity, View content, boolean behind, Listener listener) {
        this.content = content;
        this.behind = behind;
        this.listener = listener;
        content.setBackgroundColor(Color.BLACK);
        Window window = activity.getWindow();
        // The window always covers the whole screen, also on the long sides; the bars are ours. Android 15 and later would
        // ignore its own setting for that.
        WindowManager.LayoutParams values = window.getAttributes();
        values.layoutInDisplayCutoutMode = Build.VERSION.SDK_INT >= 30
                ? WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
                : WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        window.setAttributes(values);
        if (Build.VERSION.SDK_INT >= 30) {
            window.setDecorFitsSystemWindows(false);   // (once: each call makes Android report the bars again)
        }
        content.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> {
            if (atTop != null && (r - l != or - ol || b - t != ob - ot)) {
                below = below();   // (what is told now is of the new size; the old one's room could leave next to nothing)
                v.post(this::place);   // (not within a layout)
            }
            tell();
        });
    }

    /** With each report of Android's: at the start, when the phone is turned, folded or the window changes its size. */
    void apply(WindowInsets insets) {
        DisplayCutout cut = insets.getDisplayCutout();
        cutout = cut != null;
        area = ScreenArea.of(behind, cut == null ? 0 : cut.getSafeInsetLeft(), cut == null ? 0 : cut.getSafeInsetTop(),
                cut == null ? 0 : cut.getSafeInsetRight(), cut == null ? 0 : cut.getSafeInsetBottom(), radius(insets));
        place();
    }

    /** With the buttons on the screen a picture lower than the screen moves up, and they stand in the room below it. */
    void top(String shape) {
        if (shape == null ? atTop != null : !shape.equals(atTop)) {
            atTop = shape;
            place();
        }
    }

    /** Of the size that the window has now. */
    private int below() {
        int width = content.getWidth() - area.barLeft - area.barRight, height = content.getHeight() - area.barTop - area.barBottom;
        return atTop == null || width <= 0 || height <= 0 ? 0 : TouchArea.below(atTop, width, height);
    }

    private void place() {
        below = below();
        content.setPadding(area.barLeft, area.barTop, area.barRight, area.barBottom + below);
        tell();
    }

    private int below;

    /** The same from the edge of the whole screen: the buttons on it may stand in the black bars (TouchPad). */
    int sideX() {
        return area.barLeft + area.marginX;
    }

    int sideY() {
        return Math.max(area.barTop, area.barBottom) + area.marginY;
    }

    int marginX() {
        return area.marginX;
    }

    int marginY() {
        return area.marginY;
    }

    private void tell() {
        int width = content.getWidth() - area.barLeft - area.barRight;
        int height = content.getHeight() - area.barTop - area.barBottom - below;
        if (width > 0 && height > 0) {
            listener.changed(width, height, area.marginX, area.marginY, cutout);
        }
    }

    private static int radius(WindowInsets insets) {
        int most = 0;
        if (Build.VERSION.SDK_INT >= 31) {   // (Android doesn't tell before that)
            for (int at : new int[] {RoundedCorner.POSITION_TOP_LEFT, RoundedCorner.POSITION_TOP_RIGHT,
                    RoundedCorner.POSITION_BOTTOM_RIGHT, RoundedCorner.POSITION_BOTTOM_LEFT}) {
                RoundedCorner corner = insets.getRoundedCorner(at);
                most = Math.max(most, corner == null ? 0 : corner.getRadius());
            }
        }
        return most;
    }

    /** Hides the status and navigation bar. A swipe from the edge shows them for a moment; Android takes them away again. */
    @SuppressWarnings("deprecation")
    static void hideBars(Window window) {
        window.clearFlags(WindowManager.LayoutParams.FLAG_FORCE_NOT_FULLSCREEN);
        window.addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN);
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController controller = window.getInsetsController();
            if (controller != null) {
                controller.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                controller.hide(WindowInsets.Type.systemBars());
            }
        } else {
            window.getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        }
    }

    /** A bar that a swipe shows for a moment doesn't count: Android doesn't report it, and takes it away itself. */
    @SuppressWarnings("deprecation")
    static boolean barShown(WindowInsets insets) {
        if (Build.VERSION.SDK_INT >= 30) {
            return insets.isVisible(WindowInsets.Type.statusBars()) || insets.isVisible(WindowInsets.Type.navigationBars());
        }
        return insets.getSystemWindowInsetTop() > 0;
    }
}
