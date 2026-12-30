package dev.openhod.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;

/**
 * Lies over the game's window from its first moment until the game draws, because that is black for many seconds on a
 * phone and looks like a crash. The bar shows a real part only while something is counted (the graphics driver's work at
 * the first start, and after an update of the app or of Android); else it only moves. The game's own messages are dialogs
 * and lie above it, and a game that ends takes it along.
 */
final class StartPicture extends View {
    private static final long ASK_MS = 100, FADE_MS = 300;

    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final StartState state = new StartState();
    private boolean leaving;

    /** Null when the game's library is from before it had this: nobody would take the picture away. */
    static StartPicture over(Context context) {
        try {
            if (nativeStart() == StartState.GONE) {
                return null;
            }
        } catch (UnsatisfiedLinkError e) {
            return null;
        }
        return new StartPicture(context);
    }

    private StartPicture(Context context) {
        super(context);
        paint.setTextAlign(Paint.Align.CENTER);
        setClickable(true);   // (no press goes through to buttons nobody sees)
        setSoundEffectsEnabled(false);
        state.answer(StartState.MOVING, SystemClock.uptimeMillis());
    }

    private final Runnable ask = new Runnable() {
        @Override
        public void run() {
            int answer = nativeStart();
            if (answer == StartState.GONE) {
                leave();
                return;
            }
            state.answer(answer, SystemClock.uptimeMillis());
            invalidate();
            postDelayed(this, ASK_MS);
        }
    };

    /** Asks only while the game's screen is seen: the start stands still behind another app. */
    @Override
    protected void onWindowVisibilityChanged(int visibility) {
        super.onWindowVisibilityChanged(visibility);
        removeCallbacks(ask);
        if (visibility == VISIBLE && !leaving) {
            ask.run();
        }
    }

    @Override
    protected void onDetachedFromWindow() {
        removeCallbacks(ask);
        super.onDetachedFromWindow();
    }

    private void leave() {
        if (leaving) {
            return;
        }
        leaving = true;
        animate().alpha(0).setDuration(FADE_MS).withEndAction(() -> {
            ViewGroup parent = (ViewGroup) getParent();
            if (parent != null) {
                parent.removeView(this);
            }
        });
    }

    @Override
    protected void onDraw(Canvas canvas) {
        long now = SystemClock.uptimeMillis();
        float w = getWidth(), h = getHeight(), unit = Math.min(w, h) / 100;
        canvas.drawColor(0xFF12141C);
        paint.setColor(0xFFEBEBF0);
        paint.setTypeface(Typeface.DEFAULT_BOLD);
        paint.setTextSize(6 * unit);
        canvas.drawText(StartState.TITLE, w / 2, h / 2 - 7 * unit, paint);

        float bar = Math.min(90 * unit, w * 0.7f), left = (w - bar) / 2, top = h / 2 - 1.2f * unit, thick = 2.4f * unit, round = thick / 2;
        paint.setColor(0xFF343948);
        canvas.drawRoundRect(left, top, left + bar, top + thick, round, round, paint);
        paint.setColor(0xFFB9A26A);
        float from = (float) state.from(now), to = (float) state.to(now);
        if (to > from) {
            canvas.drawRoundRect(left + from * bar, top, left + to * bar, top + thick, round, round, paint);
        }

        paint.setColor(0xFFA9AEBC);
        paint.setTypeface(Typeface.DEFAULT);
        paint.setTextSize(3.8f * unit);
        float y = h / 2 + 9 * unit;
        for (String line : state.lines(now)) {
            canvas.drawText(line, w / 2, y, paint);
            y += 5.5f * unit;
        }
        if (!leaving && state.moving()) {
            postInvalidateDelayed(33);
        }
    }

    private static native int nativeStart();
}
