package dev.openhod.app;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;

import java.util.ArrayList;
import java.util.List;

/** How the buttons on the screen look: in the game (TouchPad) and where they are moved (TouchMoveActivity). */
final class TouchPicture {
    private static final int WHITE = 0xEBEBF0, DARK = 0x12141C;

    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private double opacity;
    /** The game shows a notice where BACK, ZOOM, START and KEYS stand: they are faint so long. */
    boolean notice;

    TouchPicture() {
        paint.setTypeface(Typeface.DEFAULT_BOLD);
        paint.setTextAlign(Paint.Align.CENTER);
    }

    /** cross: the d-pad instead of the stick. held: what the fingers hold (TouchArea.held). */
    void draw(Canvas canvas, TouchArea area, boolean cross, double opacity, int held) {
        this.opacity = opacity;
        paint.setStrokeWidth((float) (0.42 * area.unit));
        for (TouchArea.Control c : area.controls) {
            if (!area.there(c)) {
                continue;
            }
            if (c.stick()) {
                this.opacity = opacity;
                stick(canvas, area, c, cross, held);
                continue;
            }
            boolean on = (held & c.holds) != 0 || c.holds == TouchArea.KEYS && area.open;
            int color = color(c.holds);
            this.opacity = notice && !on && (c.holds & (TouchArea.BACK | TouchArea.RS | TouchArea.START | TouchArea.KEYS)) != 0 ? opacity * 0.2 : opacity;
            float r = (float) Math.min(c.rx, c.ry), l = (float) (c.x - c.rx), t = (float) (c.y - c.ry), e = (float) (c.x + c.rx), b = (float) (c.y + c.ry);
            fill(on ? color : DARK, on ? 1.35 : 0.62);
            canvas.drawRoundRect(l, t, e, b, r, r, paint);
            line(color, on ? 2.2 : 1.35);
            canvas.drawRoundRect(l, t, e, b, r, r, paint);
            fill(c.holds == TouchArea.KEYS && area.open ? DARK : 0xFFFFFF, 1.75);
            paint.setTextSize(r * (c.name.length() == 1 ? 1.15f : c.name.length() == 2 ? 0.95f : 0.85f));
            canvas.drawText(c.name, (float) c.x, (float) c.y - (paint.ascent() + paint.descent()) / 2, paint);
        }
    }

    /** The opened keys, each with what it does below its name. */
    void keys(Canvas canvas, TouchArea area, List<ModList.Key> keys, double opacity) {
        this.opacity = opacity;
        for (int n = 0; area.open && n < area.keys.size(); n++) {
            TouchArea.Control c = area.keys.get(n);
            boolean on = area.keyHeld(n);
            float u = (float) (c.ry / 4.5), l = (float) (c.x - c.rx), t = (float) (c.y - c.ry), e = (float) (c.x + c.rx), b = (float) (c.y + c.ry);
            paint.setStrokeWidth(0.42f * u);
            fill(on ? WHITE : DARK, on ? 1.35 : 1.25);
            canvas.drawRoundRect(l, t, e, b, 1.6f * u, 1.6f * u, paint);
            line(WHITE, on ? 2.2 : 1.35);
            canvas.drawRoundRect(l, t, e, b, 1.6f * u, 1.6f * u, paint);
            fill(on ? DARK : 0xFFFFFF, 2);
            float wide = (float) (2 * c.rx) - 1.2f * u;
            fit(canvas, keys.get(n).name, (float) c.x, t + 3.1f * u, 2.7f * u, wide);
            List<String> lines = lines(keys.get(n).what, 1.65f * u, wide);
            for (int i = 0; i < lines.size(); i++) {
                fit(canvas, lines.get(i), (float) c.x, t + (5.35f + 1.6f * i) * u, 1.65f * u, wide);
            }
        }
    }

    /** One line, made smaller when it is too wide. */
    private void fit(Canvas canvas, String text, float x, float y, float size, float wide) {
        paint.setTextSize(size);
        float now = paint.measureText(text);
        if (now > wide) {
            paint.setTextSize(size * wide / now);
        }
        canvas.drawText(text, x, y, paint);
    }

    /** Up to three lines; what doesn't fit ends in dots. */
    private List<String> lines(String text, float size, float wide) {
        paint.setTextSize(size);
        List<String> out = new ArrayList<>();
        for (String word : text.trim().split("\\s+")) {
            String longer = out.isEmpty() ? word : out.get(out.size() - 1) + " " + word;
            if (!out.isEmpty() && paint.measureText(longer) <= wide) {
                out.set(out.size() - 1, longer);
            } else if (out.size() < 3) {
                out.add(word);
            } else {
                out.set(2, out.get(2) + "...");
                break;
            }
        }
        return out;
    }

    private void stick(Canvas canvas, TouchArea area, TouchArea.Control c, boolean cross, int held) {
        float x = (float) c.x, y = (float) c.y, r = (float) c.rx, u = (float) area.unit;
        path.reset();
        if (cross) {
            float t = 3.6f * u;
            float[][] at = {{-t, -r}, {t, -r}, {t, -t}, {r, -t}, {r, t}, {t, t}, {t, r}, {-t, r}, {-t, t}, {-r, t}, {-r, -t}, {-t, -t}};
            for (int n = 0; n < at.length; n++) {
                if (n == 0) {
                    path.moveTo(x + at[n][0], y + at[n][1]);
                } else {
                    path.lineTo(x + at[n][0], y + at[n][1]);
                }
            }
            path.close();
        } else {
            path.addCircle(x, y, r, Path.Direction.CW);
        }
        fill(DARK, 0.55);
        canvas.drawPath(path, paint);
        line(WHITE, 1.1);
        canvas.drawPath(path, paint);
        int[] way = {TouchArea.RIGHT, TouchArea.DOWN, TouchArea.LEFT, TouchArea.UP};
        for (int n = 0; n < 4; n++) {   // (the arrows)
            canvas.save();
            canvas.rotate(90 * n, x, y);
            path.reset();
            path.moveTo(x + r * 0.8f + 1.3f * u, y);
            path.lineTo(x + r * 0.8f - 1.3f * u, y - 1.7f * u);
            path.lineTo(x + r * 0.8f - 1.3f * u, y + 1.7f * u);
            path.close();
            fill(0xFFFFFF, (held & way[n]) != 0 ? 2 : 1.1);
            canvas.drawPath(path, paint);
            canvas.restore();
        }
        if (!cross) {
            double[] knob = area.knob();
            float kx = x + (float) knob[0], ky = y + (float) knob[1], kr = (float) (TouchArea.KNOB * area.unit);
            fill(WHITE, 1.1);
            canvas.drawCircle(kx, ky, kr, paint);
            line(0xFFFFFF, 1.6);
            canvas.drawCircle(kx, ky, kr, paint);
        }
    }

    private static int color(int holds) {
        return holds == TouchArea.A ? 0x78D25A : holds == TouchArea.B ? 0xEB5046 : holds == TouchArea.X ? 0x5096F0
                : holds == TouchArea.Y ? 0xF5C33C : WHITE;
    }

    private void fill(int rgb, double strength) {
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(rgb | (int) (255 * Math.min(1, opacity * strength)) << 24);
    }

    private void line(int rgb, double strength) {
        fill(rgb, strength);
        paint.setStyle(Paint.Style.STROKE);
    }
}
