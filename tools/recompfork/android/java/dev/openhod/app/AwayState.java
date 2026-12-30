package dev.openhod.app;

/**
 * Whether the player is away from the game: nobody sees it, or the phone rings. The game then stands still, and online goes
 * on without its sound (src/hod/away/away.h in the fork). Plain Java: SettingsTest runs it on a PC.
 */
final class AwayState {
    // AudioManager's modes. A voice chat beside the game (MODE_IN_COMMUNICATION) is no call that came in.
    static final int NORMAL = 0;
    static final int RINGING = 1;

    private boolean hidden;
    private boolean call;
    private int mode;

    /** The game's screen is stopped: another app, the home screen, the lock button. Beside another app it isn't. */
    void hidden() {
        hidden = true;
    }

    /** The game's screen is there again and the player's. */
    void seen() {
        hidden = false;
    }

    /** What the phone's sound is for now: a call that rings, that is spoken, or that is over. */
    void mode(int now) {
        mode = now;
        if (now == RINGING) {
            call = true;
        } else if (now == NORMAL) {
            call = false;
        }
    }

    /** A button or a touch in the game: it is seen, and who plays on during a call may. While it rings that says nothing. */
    void acted() {
        hidden = false;
        if (mode != RINGING) {
            call = false;
        }
    }

    boolean away() {
        return hidden || call;
    }
}
