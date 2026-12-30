package dev.openhod.app;

/** What the start picture shows (StartPicture), without Android's part. */
final class StartState {
    /** The game's answers, as src/hod/startpicture/startpicture.h in the fork has them; from 0 to 1000: the part that is done. */
    static final int MOVING = -1, GONE = -2;
    /** After this long without anything new the player reads what to do. */
    static final long LONG_MS = 60000;

    static final String TITLE = "Starting the game\u2026";
    static final String[] NOTHING = {};
    static final String[] FIRST = {"Preparing the graphics for this device.", "Later starts are faster."};
    static final String[] LONG = {"This takes unusually long.", "If nothing happens, close the app and start it again."};

    /** A piece of the bar goes from left to right in this time. */
    private static final long ROUND_MS = 1600;
    private static final double PIECE = 0.3;

    private int answer = MOVING;
    private long changed = -1;
    /** The driver's work was counted in this start: its text stays until the game draws. */
    private boolean first;

    void answer(int now, long ms) {
        if (changed < 0 || now != answer) {
            changed = ms;
        }
        answer = now;
        first |= now >= 0;
    }

    boolean moving() {
        return answer < 0;
    }

    double from(long ms) {
        return moving() ? Math.max(0, place(ms)) : 0;
    }

    double to(long ms) {
        return moving() ? Math.min(1, place(ms) + PIECE) : Math.min(1, answer / 1000.0);
    }

    private double place(long ms) {
        return (ms % ROUND_MS) / (double) ROUND_MS * (1 + PIECE) - PIECE;
    }

    String[] lines(long ms) {
        return ms - changed > LONG_MS ? LONG : first ? FIRST : NOTHING;
    }
}
