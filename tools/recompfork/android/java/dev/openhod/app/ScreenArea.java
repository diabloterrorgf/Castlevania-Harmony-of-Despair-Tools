package dev.openhod.app;

/**
 * Where the game's picture goes on a screen with a camera hole, notch or island, and rounded corners. Plain numbers in the
 * window's pixels, no Android classes: test_android_settings.py runs it on the PC. GameArea fills it from what Android reports.
 *
 * Left and right always get the same: the picture stays in the middle, nothing jumps when the phone is turned the other
 * way round, and the health bars (placed when a stage starts) are right in both directions.
 */
final class ScreenArea {
    /** Black bars around the picture. */
    final int barLeft, barTop, barRight, barBottom;
    /** How far in from each side (left and right, top and bottom) of what is left something may still be covered. */
    final int marginX, marginY;

    private ScreenArea(int left, int top, int right, int bottom, int marginX, int marginY) {
        barLeft = left;
        barTop = top;
        barRight = right;
        barBottom = bottom;
        this.marginX = marginX;
        this.marginY = marginY;
    }

    /**
     * behind: the picture goes behind the camera, else bars keep it clear of it. left to bottom: how far the cut-out reaches
     * in from each side. radius: of the largest rounded corner, 0 for square ones.
     */
    static ScreenArea of(boolean behind, int left, int top, int right, int bottom, int radius) {
        int side = Math.max(left, right);
        if (behind) {
            return corners(0, 0, 0, side, Math.max(top, bottom), radius);
        }
        if (side > 0) {   // (the bars are there anyway: wide enough that the corners don't cut the picture either)
            side = Math.max(side, radius);
        }
        // What the bars leave of the corners, seen from the picture's own corner; the less protected of top and bottom counts.
        ScreenArea seen = corners(0, 0, 0, side, Math.min(top, bottom), radius);
        return new ScreenArea(side, top, side, bottom, seen.marginX - side, seen.marginY - Math.min(top, bottom));
    }

    /** x, y grown until a box that far in from both sides of a corner is clear of its rounding. */
    private static ScreenArea corners(int side, int top, int bottom, int x, int y, int radius) {
        int both = (int) Math.ceil(radius * (1 - Math.sqrt(0.5)));   // (the least that does it on both sides alike)
        if (x >= both) {
            y = Math.max(y, beside(x, radius));
        } else if (y >= both) {
            x = Math.max(x, beside(y, radius));
        } else {
            x = y = both;
        }
        return new ScreenArea(side, top, side, bottom, x, y);
    }

    /** This far in on one side of a corner, how far in it has to be on the other one. */
    private static int beside(int in, int radius) {
        if (in >= radius) {
            return 0;
        }
        double off = radius - in;
        return (int) Math.ceil(radius - Math.sqrt((double) radius * radius - off * off));
    }
}
