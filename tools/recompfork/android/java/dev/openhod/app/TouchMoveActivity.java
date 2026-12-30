package dev.openhod.app;

import android.app.Activity;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.File;
import java.io.IOException;
import java.util.HashMap;
import java.util.Map;

/**
 * Where the player moves the buttons of a stage and makes them bigger or smaller, on a screen laid out as the game's is (GameArea).
 * Opened from the settings, while the game is closed: it reads both at its next start.
 */
public final class TouchMoveActivity extends Activity {
    private File settings;
    private PhoneSettings.Touch how;
    private Places places;
    private GameArea area;
    private TextView text;
    private View buttons;
    private static final String DRAG = "Drag a button to move it";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        settings = new File(getFilesDir(), OldNames.SETTINGS);
        how = new PhoneSettings.Touch(settings, new File(getFilesDir(), "touch_places.json"));
        setTheme(android.R.style.Theme_Material_NoActionBar);
        FrameLayout all = new FrameLayout(this);
        FrameLayout behind = new FrameLayout(this);   // (GameArea gives this one the bars beside the camera)
        places = new Places();
        all.addView(behind, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        all.addView(places, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        all.addView(panel(), new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.CENTER_HORIZONTAL | Gravity.TOP));
        setContentView(all);
        area = new GameArea(this, behind, PhoneSettings.behindCamera(settings), (w, h, x, y, cut) -> places.remake());
        GameArea.hideBars(getWindow());
        getWindow().getDecorView().setOnApplyWindowInsetsListener((view, insets) -> {
            area.apply(insets);
            places.remake();
            return view.onApplyWindowInsets(insets);
        });
    }

    @Override
    public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if (focus) {
            GameArea.hideBars(getWindow());
        }
    }

    /** What was moved is kept, however the page is left. */
    @Override
    protected void onPause() {
        super.onPause();
        places.keep();
    }

    private View panel() {
        int pad = (int) (8 * getResources().getDisplayMetrics().density);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER_HORIZONTAL);
        box.setPadding(2 * pad, pad, 2 * pad, pad);
        text = new TextView(this);
        text.setText(DRAG);
        text.setTextSize(16);
        text.setTextColor(0xFFFFFFFF);
        box.addView(text);
        LinearLayout row = new LinearLayout(this);
        row.addView(button("Smaller", v -> size(-1)));
        row.addView(button("Bigger", v -> size(1)));
        row.addView(button("Reset", v -> places.reset()));
        row.addView(button("Done", v -> finish()));
        box.addView(row);
        buttons = row;
        return box;
    }

    private Button button(String name, View.OnClickListener then) {
        Button b = new Button(this);
        b.setText(name);
        b.setAllCaps(false);
        b.setOnClickListener(then);
        return b;
    }

    /** One step of the settings page's; it is in the same list there. */
    private void size(int step) {
        for (PhoneSettings.Group g : PhoneSettings.GROUPS) {
            for (PhoneSettings.Item i : g.items) {
                if (!i.keys[0].equals(PhoneSettings.SIZE)) {
                    continue;
                }
                // (from the size they really have: a low screen makes a big one smaller)
                double shown = places.now == null ? how.size : Math.min(how.size, places.now.size);
                if (step > 0 && shown < how.size - 0.001) {
                    text.setText("Bigger ones don't fit on this screen");
                    return;
                }
                int next = TouchArea.step(i.values, shown, step);
                try {
                    text.setText(DRAG);
                    places.keep();
                    PhoneSettings.change(settings, i, next);
                    how.size = Double.parseDouble(i.values[next]);
                    places.remake();
                } catch (IOException e) {
                    Log.w("openhodtouch", "size", e);
                    text.setText("Not saved: " + e.getMessage());
                }
            }
        }
    }

    private final class Places extends View {
        private final TouchPicture picture = new TouchPicture();
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Map<Integer, float[]> fingers = new HashMap<>();
        private final Map<Integer, String> holds = new HashMap<>();
        private TouchArea now;
        private String kept = "";
        private int width, height;

        Places() {
            super(TouchMoveActivity.this);
        }

        void remake() {
            keep();
            width = getWidth();
            height = getHeight();
            fingers.clear();
            holds.clear();
            if (width <= 0 || height <= 0) {
                now = null;
                return;
            }
            kept = how.places(width, height);
            now = new TouchArea(width, height, area.sideX(), area.sideY(), TouchPad.perMm(this), how.size, true, how.dpad, kept, how.keys ? 1 : 0);
            invalidate();
        }

        void reset() {
            if (now != null) {
                now = new TouchArea(width, height, area.sideX(), area.sideY(), TouchPad.perMm(this), how.size, true, how.dpad, "", how.keys ? 1 : 0);
                fingers.clear();
                holds.clear();
                text.setText(DRAG);
                keep();
                invalidate();
            }
        }

        void keep() {
            if (now == null || now.places().equals(kept)) {
                return;
            }
            try {
                how.keep(width, height, now.places());
                kept = now.places();
            } catch (IOException e) {
                Log.w("openhodtouch", "places", e);
                text.setText("Not saved: " + e.getMessage());
            }
        }

        @Override
        protected void onSizeChanged(int w, int h, int oldW, int oldH) {
            super.onSizeChanged(w, h, oldW, oldH);
            if (area != null) {
                remake();
            }
        }

        @Override
        public boolean onTouchEvent(MotionEvent e) {
            int at = e.getActionIndex(), action = e.getActionMasked();
            if (now == null) {
                return false;
            }
            if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN) {
                text.setText(DRAG);
                TouchArea.Control c = now.at(e.getX(at), e.getY(at));
                if (c != null && !holds.containsValue(c.name)) {
                    holds.put(e.getPointerId(at), c.name);
                    fingers.put(e.getPointerId(at), new float[] {e.getX(at), e.getY(at)});
                }
            } else if (action == MotionEvent.ACTION_MOVE) {
                for (int n = 0; n < e.getPointerCount(); n++) {
                    float[] was = fingers.get(e.getPointerId(n));
                    if (was != null) {
                        now.drag(holds.get(e.getPointerId(n)), e.getX(n) - was[0], e.getY(n) - was[1]);
                        was[0] = e.getX(n);
                        was[1] = e.getY(n);
                    }
                }
            } else {   // (a finger lifts, or all)
                for (Map.Entry<Integer, String> one : holds.entrySet()) {   // (under Smaller to Done no finger would get it again)
                    if (action != MotionEvent.ACTION_POINTER_UP || one.getKey() == e.getPointerId(at)) {
                        View panel = (View) buttons.getParent();
                        double from = panel.getX() + buttons.getX();
                        now.clear(one.getValue(), from, from + buttons.getWidth(), panel.getY() + buttons.getY() + buttons.getHeight());
                    }
                }
                if (action == MotionEvent.ACTION_POINTER_UP) {
                    fingers.remove(e.getPointerId(at));
                    holds.remove(e.getPointerId(at));
                } else {
                    fingers.clear();
                    holds.clear();
                }
                keep();
            }
            invalidate();
            return true;
        }

        @Override
        protected void onDraw(Canvas canvas) {
            canvas.drawColor(0xFF1C2230);
            if (now == null) {
                return;
            }
            float high = (float) (height * TouchArea.HUD);
            paint.setColor(0xFF2A3246);
            canvas.drawRect(0, 0, width, high, paint);
            paint.setColor(0xFF9AA4BC);
            paint.setTextSize((float) (2.6 * now.unit));
            canvas.drawText("Health bars", (float) (area.sideX() + 3 * now.unit), high - (float) (1.2 * now.unit), paint);
            picture.draw(canvas, now, how.dpad, Math.max(0.5, how.opacity), 0);
        }
    }
}
