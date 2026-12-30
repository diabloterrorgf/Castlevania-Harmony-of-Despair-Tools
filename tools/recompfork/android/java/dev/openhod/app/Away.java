package dev.openhod.app;

import android.app.Activity;
import android.media.AudioManager;
import android.os.Build;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Log;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;

import org.libsdl.app.SDLControllerManager;

import java.util.function.Consumer;

/** Tells the game when the player is away (AwayState) and when they are back. On the app's main thread. */
final class Away {
    private static final String TAG = "openhodaway";
    /** Playing alone: time for a stage that is loading or a save that is being written; then the phone may sleep. */
    private static final long ALONE = 30000;
    /** Online: the lock button must not stop the game either, but a forgotten game must not empty the battery. */
    private static final long ONLINE = 30 * 60000;

    private final Activity activity;
    private final Consumer<Boolean> game;
    private final boolean online;
    private final AwayState state = new AwayState();
    private final PowerManager.WakeLock awake;
    private AudioManager.OnModeChangedListener calls;
    private boolean told;

    /** game: takes true for away. online: this start of the game is an online one. */
    Away(Activity activity, boolean online, Consumer<Boolean> game) {
        this.activity = activity;
        this.online = online;
        this.game = game;
        awake = activity.getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "openhod:away");
        awake.setReferenceCounted(false);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {   // (before Android 12 only a call's own screen counts)
            AudioManager audio = activity.getSystemService(AudioManager.class);
            calls = mode -> {
                state.mode(mode);
                tell();
            };
            audio.addOnModeChangedListener(activity.getMainExecutor(), calls);
            state.mode(audio.getMode());
        }
        tell();
    }

    /** The screen stopped. */
    void hidden() {
        state.hidden();
        releasePads();
        tell();
    }

    /** The screen is there again: it has the focus, or it is beside another app. */
    void seen() {
        state.seen();
        tell();
    }

    /** A button or a touch in the game. */
    void acted() {
        if (told) {
            state.acted();
            tell();
        }
    }

    /** With the game's screen. */
    void end() {
        if (calls != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            activity.getSystemService(AudioManager.class).removeOnModeChangedListener(calls);
            calls = null;
        }
        awake.release();
    }

    private void tell() {
        boolean away = state.away();
        if (away == told) {
            return;
        }
        told = away;
        Log.i(TAG, away ? "the player is away" : "the player is back");
        if (away) {
            awake.acquire(online ? ONLINE : ALONE);
        } else {
            awake.release();
        }
        game.accept(away);
    }

    /**
     * What was held when the player left counts as let go: Android gives this screen no more news of a pad, so the character
     * would walk on online, and at once after the return.
     */
    private static void releasePads() {
        long now = SystemClock.uptimeMillis();
        MotionEvent.PointerProperties[] pointer = {new MotionEvent.PointerProperties()};
        MotionEvent.PointerCoords[] middle = {new MotionEvent.PointerCoords()};   // (every axis 0)
        for (int id : InputDevice.getDeviceIds()) {
            if (!SDLControllerManager.isDeviceSDLJoystick(id)) {
                continue;
            }
            MotionEvent event = MotionEvent.obtain(now, now, MotionEvent.ACTION_MOVE, 1, pointer, middle, 0, 0, 1, 1, id, 0,
                    InputDevice.SOURCE_JOYSTICK, 0);
            SDLControllerManager.handleJoystickMotionEvent(event);
            event.recycle();
            release(id, KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_CENTER);
            release(id, KeyEvent.KEYCODE_BUTTON_A, KeyEvent.KEYCODE_BUTTON_MODE);
            release(id, KeyEvent.KEYCODE_BUTTON_1, KeyEvent.KEYCODE_BUTTON_16);
        }
    }

    private static void release(int id, int first, int last) {
        for (int key = first; key <= last; key++) {
            SDLControllerManager.onNativePadUp(id, key, 0);
        }
    }
}
