package dev.openhod.app;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The buttons on the screen: where each one is, which fingers hold what, and what that comes to on a pad. Plain numbers in the view's
 * pixels, no Android classes: test_android_settings.py runs it on the PC. TouchPad draws it and hands it the fingers.
 * docs/research/ANDROID_TOUCH_CONTROLS.md has the rules.
 */
final class TouchArea {
    /** The title's XINPUT bits. */
    static final int UP = 1, DOWN = 2, LEFT = 4, RIGHT = 8, START = 0x10, BACK = 0x20, RS = 0x80, LB = 0x100, RB = 0x200, A = 0x1000,
            B = 0x2000, X = 0x4000, Y = 0x8000;
    /** No bits of the pad's: its two triggers. */
    static final int LT = 0x10000, RT = 0x20000;
    /** Uses the item with one tap; what that takes on a pad is the game's affair (nativeItem). */
    static final int ITEM = 0x40000;
    /** Opens and closes the keys of a keyboard that mods listen to. */
    static final int KEYS = 0x80000;

    static final class Control {
        final String name;
        /** What it holds down; 0 for the stick. */
        final int holds;
        /** The middle and half the width and height. */
        double x, y, rx, ry;

        private Control(String name, int holds) {
            this.name = name;
            this.holds = holds;
        }

        boolean stick() {
            return holds == 0;
        }

        /** Round at its ends, like the picture of it; more: how many times as big it is for a finger. */
        private double away(double px, double py, double more) {
            double r = Math.min(rx, ry), dx = Math.max(0, Math.abs(px - x) - (rx - r)), dy = Math.max(0, Math.abs(py - y) - (ry - r));
            return Math.hypot(dx, dy) - r * more;
        }
    }

    private static final int FACE = A | B | X | Y;
    /** A finger needn't hit a button's picture exactly; between two of A B X Y it presses both. */
    private static final double WIDER = 1.35;
    static final double STICK = 11, KNOB = 5;
    private static final double DEAD = 0.18, HOLD = Math.toRadians(6);
    /** The health bars and the clock: this much of the height at the top stays free. */
    static final double HUD = 0.18;
    /** What the layout needs at size 1, in mm. */
    private static final double HIGH = 50.4, WIDE = 82;

    final List<Control> controls = new ArrayList<>();
    /** Pixels per mm, the player's size in it, made smaller when the screen is too small. */
    final double unit;
    /** The size that comes to: the player's, or the biggest that fits on this screen. */
    final double size;
    private final double left, right, top, bottom;
    private final boolean dpad;
    private final Map<Integer, Finger> fingers = new LinkedHashMap<>();
    private Control stick;
    /** Where the stick stands, and stood before a finger took it along. */
    private double homeX, homeY;

    private static final class Finger {
        final boolean stick;
        /** The place in keys of the one it holds until it lifts, -1 for none. */
        int key = -1;
        double x, y;
        int holds;

        Finger(boolean stick) {
            this.stick = stick;
        }
    }

    /**
     * width, height: the whole screen's. marginX, marginY: what may be covered at its sides (ScreenArea). mm: pixels in one. moved: how
     * far the player has moved a control, in mm, as places() writes it. dpad: a fixed one instead of the stick (always so in menus).
     * count: how many keys the KEYS button opens; 0: a stage has no such button.
     */
    TouchArea(double width, double height, double marginX, double marginY, double mm, double size, boolean stage, boolean dpad, String moved, int count) {
        this.dpad = dpad || !stage;
        turns = stage;
        left = marginX;
        right = width - marginX;
        top = marginY;
        bottom = height - marginY;
        unit = Math.min(mm * size, Math.min((bottom - Math.max(top, height * HUD)) / HIGH, (right - left) / WIDE));
        this.size = unit / mm;
        double u = unit, lx = left + 20.5 * u, rx = right - 20.5 * u, y = bottom - 20 * u, face = 8.3;
        stick = add("stick", 0, lx, y, STICK, STICK);
        add("A", A, rx, y + face * u, 4.7, 4.7);
        add("B", B, rx + face * u, y, 4.7, 4.7);
        add("X", X, rx - face * u, y, 4.7, 4.7);
        add("Y", Y, rx, y - face * u, 4.7, 4.7);
        add("LB", LB, rx - 18.5 * u, y + 5 * u, 4.3, 4.3);
        add("RB", RB, rx - 14.5 * u, y - 9 * u, 4.3, 4.3);
        if (stage) {
            double middle = (left + right) / 2, low = bottom - 5.2 * u;
            add("LT", LT, left + 12 * u, y - 19 * u, 5.5, 4.1);
            add("RT", RT, rx + 1.5 * u, y - 19 * u, 5.5, 4.1);
            add("ITEM", ITEM, rx + 1.5 * u, y - 27 * u, 5.1, 2.9);
            add("BACK", BACK, middle - 11.5 * u, low, 5.1, 2.9);
            add("ZOOM", RS, middle, low, 5.1, 2.9);
            add("START", START, middle + 11.5 * u, low, 5.1, 2.9);
            if (count > 0) {
                add("KEYS", KEYS, middle - 23 * u, low, 5.1, 2.9);
            }
        } else {   // (the book's hints stand at the bottom, its title in the middle of the top)
            add("BACK", BACK, right - 18 * u, top + 4.4 * u, 5.1, 2.9);
            add("START", START, right - 6.8 * u, top + 4.4 * u, 5.1, 2.9);
            // (as high as a stage's, but at the edge, where they cover the frame and not the lists; only while they do something)
            add("LT", LT, left + 6.8 * u, y - 19 * u, 5.5, 4.1);
            add("RT", RT, right - 6.8 * u, y - 19 * u, 5.5, 4.1);
        }
        if (stage) {   // (the player moves the stage's; the menus' stay where nothing is hidden)
            move(moved);
            if (count > 0) {
                open(count, bottom - 9.7 * u, height * HUD);
            }
        }
        homeX = stick.x;
        homeY = stick.y;
    }

    private Control add(String name, int holds, double x, double y, double rx, double ry) {
        Control c = new Control(name, holds);
        c.x = x;
        c.y = y;
        c.rx = rx * unit;
        c.ry = ry * unit;
        controls.add(c);
        shifts.put(name, new double[2]);
        return c;
    }

    // ---- the keys

    /** The opened keys' places, in the order the app has the keys in. Their names are not here. */
    final List<Control> keys = new ArrayList<>();
    /** They are on the screen. */
    boolean open;
    /** The pad's buttons are on the screen; else (a controller is connected) KEYS is there alone. */
    boolean pad = true;
    /** LT and RT do something: always in a stage, in the menus on the pages with a long list. */
    boolean turns;

    /** Rows above BACK, ZOOM, START, between the stick and LB; over the whole width, or smaller, where that is too narrow for them. */
    private void open(int count, double low, double high) {
        double from = left + 32.5 * unit, to = right - 44.3 * unit;
        high = Math.max(high, top);
        Control opener = controls.get(controls.size() - 1);   // (KEYS itself, wherever the player has put it, stays free)
        int free = 0;
        for (double size = unit; size > unit / 50; size *= 0.95) {
            int whole = count + free;
            int fit = (int) ((to - from + size) / (14 * size));
            if (fit < 3 && fit < whole || Math.ceil(whole / (double) fit) * 10 * size > low - high) {   // (then over the other buttons)
                from = left + size;
                to = right - size;
                fit = (int) ((to - from + size) / (14 * size));
            }
            int rows = fit < 1 ? 0 : (whole + fit - 1) / fit;
            if (rows == 0 || rows * 10 * size > low - high) {
                continue;
            }
            int inRow = (whole + rows - 1) / rows;
            keys.clear();
            for (int n = 0; n < whole && keys.size() < count; n++) {
                int row = n / inRow, here = Math.min(inRow, whole - row * inRow);
                Control c = new Control("", 0);
                c.x = (from + to) / 2 + (n % inRow - (here - 1) / 2.0) * 14 * size;
                c.y = low - 4.5 * size - (rows - 1 - row) * 10 * size;
                c.rx = 6.5 * size;
                c.ry = 4.5 * size;
                if (Math.abs(c.x - opener.x) >= c.rx + opener.rx || Math.abs(c.y - opener.y) >= c.ry + opener.ry) {
                    keys.add(c);
                }
            }
            if (keys.size() == count) {
                return;
            }
            free++;   // (the same size again, with room for one more)
            size /= 0.95;
        }
    }

    /** The key at that place, or -1. */
    private int key(double x, double y) {
        for (int n = 0; open && n < keys.size(); n++) {
            Control c = keys.get(n);
            if (Math.abs(x - c.x) <= c.rx * 1.05 && Math.abs(y - c.y) <= c.ry * 1.05) {
                return n;
            }
        }
        return -1;
    }

    boolean keyHeld(int n) {
        for (Finger f : fingers.values()) {
            if (f.key == n) {
                return true;
            }
        }
        return false;
    }

    // ---- the player's own places

    private final Map<String, double[]> shifts = new LinkedHashMap<>();
    /** Where KEYS was put, while it isn't there: it stays in the file. */
    private String unseen = "";

    /** "A 1.5 -2;LT 0 4": mm to the right and down. A name that isn't there, or a number that is none, is left out. */
    private void move(String moved) {
        for (String one : moved == null ? new String[0] : moved.split(";")) {
            String[] part = one.trim().split(" ");
            if (part[0].equals("KEYS") && !shifts.containsKey("KEYS")) {
                unseen = one.trim();
            }
            if (part.length != 3 || !shifts.containsKey(part[0])) {
                continue;
            }
            try {
                double dx = Double.parseDouble(part[1]), dy = Double.parseDouble(part[2]);
                if (Math.abs(dx) < 1000 && Math.abs(dy) < 1000) {   // (also no NaN)
                    drag(part[0], dx * unit, dy * unit);
                }
            } catch (NumberFormatException e) {
                // (a file the player changed)
            }
        }
    }

    /** Moves a control by so many pixels, never off the screen. */
    void drag(String name, double dx, double dy) {
        for (Control c : controls) {
            if (c.name.equals(name)) {
                double x = Math.max(left + c.rx, Math.min(right - c.rx, c.x + dx)), y = Math.max(top + c.ry, Math.min(bottom - c.ry, c.y + dy));
                double[] shift = shifts.get(name);
                shift[0] += (x - c.x) / unit;
                shift[1] += (y - c.y) / unit;
                c.x = x;
                c.y = y;
                if (c == stick) {
                    homeX = x;
                    homeY = y;
                }
            }
        }
    }

    /** One that was put where something else covers it (from x to x, above low) goes below that. True: it had to. */
    boolean clear(String name, double from, double to, double low) {
        for (Control c : controls) {
            if (c.name.equals(name) && c.x + c.rx > from && c.x - c.rx < to && c.y - c.ry < low) {
                drag(name, 0, low - (c.y - c.ry));
                return true;
            }
        }
        return false;
    }

    String places() {
        StringBuilder out = new StringBuilder();
        for (Map.Entry<String, double[]> e : shifts.entrySet()) {
            double x = Math.round(e.getValue()[0] * 10) / 10.0, y = Math.round(e.getValue()[1] * 10) / 10.0;
            if (x != 0 || y != 0) {
                out.append(out.length() == 0 ? "" : ";").append(e.getKey()).append(' ').append(x).append(' ').append(y);
            }
        }
        return unseen.isEmpty() ? out.toString() : out.length() == 0 ? unseen : out + ";" + unseen;
    }

    /** The control under a finger that would move it, or null. */
    Control at(double x, double y) {
        Control best = null;
        for (Control c : controls) {
            if (c.away(x, y, WIDER) <= 0 && (best == null || c.away(x, y, 1) < best.away(x, y, 1))) {
                best = c;
            }
        }
        return best;
    }

    // ---- the fingers

    /** False: nothing of ours is there, and the finger is the game window's (its message boxes). */
    boolean down(int id, double x, double y) {
        int key = hit(x, y) == KEYS ? -1 : key(x, y);
        if (key >= 0) {   // (an opened key is above everything else but KEYS)
            Finger f = new Finger(false);
            f.key = key;
            fingers.put(id, f);
            return true;
        }
        int holds = hit(x, y);
        boolean onStick = holds == 0 && pad && forStick(x, y);
        if (holds == 0 && !onStick) {
            return false;
        }
        Finger f = new Finger(onStick);
        if (onStick) {
            if (!dpad) {   // (the stick comes to the thumb, so that the thumb begins at rest)
                stick.x = x;   // (also at the edge, where part of it is off the screen)
                stick.y = y;
            }
        }
        fingers.put(id, f);
        follow(f, x, y);
        if ((f.holds & KEYS) != 0) {
            open = !open;
        }
        return true;
    }

    void move(int id, double x, double y) {
        Finger f = fingers.get(id);
        if (f != null) {
            follow(f, x, y);
        }
    }

    void up(int id) {
        Finger f = fingers.remove(id);
        if (f != null && f.stick) {
            stick.x = homeX;
            stick.y = homeY;
        }
    }

    /** Lets go of everything: another app, another screen. */
    void clear() {
        for (Integer id : new ArrayList<>(fingers.keySet())) {
            up(id);
        }
    }

    /** The pad's buttons, LT and RT among them. */
    int held() {
        int all = 0;
        for (Finger f : fingers.values()) {
            all |= f.holds;
        }
        return all;
    }

    /** Where the stick's knob is, from its middle, in pixels; for the picture. */
    double[] knob() {
        for (Finger f : fingers.values()) {
            if (f.stick) {
                double dx = f.x - stick.x, dy = f.y - stick.y, far = Math.hypot(dx, dy), most = (STICK - KNOB) * unit;
                return far <= most ? new double[] {dx, dy} : new double[] {dx * most / far, dy * most / far};
            }
        }
        return new double[2];
    }

    private void follow(Finger f, double x, double y) {
        f.x = x;
        f.y = y;
        if (f.key >= 0) {
            return;
        }
        if (!f.stick) {
            f.holds = hit(x, y);
            return;
        }
        double dx = x - stick.x, dy = y - stick.y, far = Math.hypot(dx, dy);
        if (!dpad && far > stick.rx) {   // (it goes along: the way back stays as short as ever)
            stick.x += dx * (far - stick.rx) / far;
            stick.y += dy * (far - stick.rx) / far;
        }
        f.holds = far < DEAD * stick.rx ? 0 : direction(Math.atan2(-dy, dx), f.holds);
    }

    /** One of eight directions; the one that is held keeps a little of its neighbours' room. */
    private static int direction(double angle, int before) {
        final int[] eight = {RIGHT, RIGHT | UP, UP, UP | LEFT, LEFT, LEFT | DOWN, DOWN, DOWN | RIGHT};
        for (int n = 0; n < 8; n++) {
            double off = Math.abs(Math.IEEEremainder(angle - n * Math.PI / 4, 2 * Math.PI));
            if (eight[n] == before && off <= Math.PI / 8 + HOLD) {
                return before;
            }
        }
        return eight[(int) Math.round(angle / (Math.PI / 4)) & 7];
    }

    /** What a finger there presses: the nearest button, or two neighbours of A B X Y. */
    private int hit(double x, double y) {
        Control best = null;
        int face = 0;
        for (Control c : controls) {
            if (c.stick() || !there(c) || c.away(x, y, c.holds == KEYS ? 1.1 : WIDER) > 0) {   // (KEYS: the thumb of the stick is near)
                continue;
            }
            face |= c.holds & FACE;
            if (best == null || c.away(x, y, 1) < best.away(x, y, 1)) {
                best = c;
            }
        }
        return best == null ? 0 : (best.holds & FACE) != 0 ? face : best.holds;
    }

    boolean there(Control c) {
        return c.holds == KEYS || pad && (turns || (c.holds & (LT | RT)) == 0);
    }

    private boolean forStick(double x, double y) {
        for (Finger f : fingers.values()) {
            if (f.stick) {
                return false;
            }
        }
        if (dpad) {
            return Math.hypot(x - stick.x, y - stick.y) <= stick.rx * 1.25;
        }
        // (around its place, wherever the player has put it, and beside its picture no further than the middle of the screen)
        double off = Math.hypot(x - homeX, y - homeY);
        return off <= stick.rx || off <= stick.rx * 2.4 && (x - (left + right) / 2) * (homeX - (left + right) / 2) > 0;
    }

    /**
     * How many pixels are free below the game's picture when it stands at the top of a room that is higher than it: the buttons get
     * them all, instead of half of them. shape: the picture's as the settings have it ("16:9", "2400x1080"; anything else fills the room).
     */
    static int below(String shape, int width, int height) {
        String[] part = shape == null ? new String[0] : shape.split("[:x]");
        try {
            double w = part.length == 2 ? Double.parseDouble(part[0]) : 0, h = part.length == 2 ? Double.parseDouble(part[1]) : 0;
            int free = w > 0 && h > 0 ? height - (int) Math.ceil(width * h / w) : 0;
            return free < height * 0.02 ? 0 : free;   // (a sliver isn't worth it)
        } catch (NumberFormatException e) {
            return 0;
        }
    }

    /** The place in a list of sizes one step from now, which may stand between two of them. */
    static int step(String[] sizes, double now, int step) {
        int next = step > 0 ? sizes.length - 1 : 0;
        for (int n = 0; n < sizes.length; n++) {   // (they grow)
            double size = Double.parseDouble(sizes[n]);
            if (step > 0 && size > now + 0.001) {
                return n;
            }
            next = step < 0 && size < now - 0.001 ? n : next;
        }
        return next;
    }

    /** Whether anything is on the screen: the buttons, or in a stage KEYS alone. */
    static boolean any(boolean there, boolean stage, int keys) {
        return there || stage && keys > 0;
    }

    /** Whether the buttons are on the screen. mode: the setting's auto, on or off. */
    static boolean shown(String mode, boolean controller) {
        return mode.equals("on") || mode.equals("auto") && !controller;
    }
}
