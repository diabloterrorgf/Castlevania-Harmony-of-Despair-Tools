package dev.openhod.app;

import android.app.Activity;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Rect;
import android.hardware.input.InputManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.view.HapticFeedbackConstants;
import android.view.InputDevice;
import android.view.InputEvent;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;

import java.util.Collections;
import java.util.List;

/**
 * The buttons on the screen over the game's picture, for who has no controller (TouchArea has where they are and what the fingers
 * hold). The game gets them as an ordinary pad (GameActivity.nativeTouch). A touch beside them goes on to the game's window.
 */
final class TouchPad extends View implements InputManager.InputDeviceListener {
    interface Game {
        /** The buttons came or went. */
        void shown(boolean there);

        /** there: the buttons are on the screen; else nothing is held. lt, rt: 0 or 255. */
        void pad(boolean there, int buttons, int lt, int rt);

        /** The ITEM button went down: the game does the rest (item.h in the fork). */
        void item();

        /** A key of a keyboard went down or up, for mods alone. key: as their scripts call it. */
        void key(String key, boolean down);

        boolean inStage();

        /** LT and RT turn pages on the menu page that is open. */
        boolean turns();

        /** The game shows a notice at the bottom of its picture. */
        boolean notice();
    }

    private final Game game;
    private final PhoneSettings.Touch how;
    /** What the KEYS button opens: the keys the running mods listen to. Also there with a controller, or when the player wants no buttons. */
    private final List<ModList.Key> keys;
    private final boolean[] keysDown;
    private final InputManager inputs;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final TouchPicture picture = new TouchPicture();
    private TouchArea area;
    private boolean stage;
    /** A controller sent something that Android doesn't list as one. */
    private boolean used;
    private boolean there;
    private int sideX, sideY;
    private int told = -1;

    TouchPad(Activity activity, PhoneSettings.Touch how, List<ModList.Key> keys, Game game) {
        super(activity);
        this.how = how;
        this.keys = keys;
        keysDown = new boolean[keys.size()];
        this.game = game;
        inputs = (InputManager) activity.getSystemService(Context.INPUT_SERVICE);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        there = TouchArea.shown(how.mode, controller());
        layer();
    }

    /** With nothing to draw there is no view either: Android would lay an empty one over every picture of the game's. */
    private void layer() {
        int now = TouchArea.any(there, stage, keys.size()) ? VISIBLE : INVISIBLE;
        if (now != getVisibility()) {
            setVisibility(now);
        }
    }

    @Override
    protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        inputs.registerInputDeviceListener(this, main);
        look();   // (a controller may have come since the constructor looked)
        ask(true);
    }

    @Override
    protected void onDetachedFromWindow() {
        super.onDetachedFromWindow();
        inputs.unregisterInputDeviceListener(this);
        ask(false);
        letGo();
    }

    /** Whether the game is asked for its layout: not behind another app. */
    void ask(boolean on) {
        main.removeCallbacks(ask);
        if (on) {
            main.post(ask);
        }
    }

    private int misses;

    /** The menus and the stages have their own layouts, and only the game knows which one it is in. */
    private final Runnable ask = new Runnable() {
        @Override
        public void run() {
            boolean now = game.inStage();
            misses = now ? 0 : misses + 1;
            if (now != stage && (now || misses > 3)) {   // (a game that stood still for a moment is still in its stage)
                stage = now;
                remake();
            }
            boolean turns = stage || game.turns();
            if (area != null && turns != area.turns) {
                area.turns = turns;
                if (!turns && (area.held() & (TouchArea.LT | TouchArea.RT)) != 0) {   // (a finger rests on one that goes)
                    letGo();
                }
                invalidate();
            }
            boolean notice = stage && game.notice();
            if (notice != picture.notice) {
                picture.notice = notice;
                invalidate();
            }
            main.postDelayed(this, 200);
        }
    };

    /** What the camera and round corners may cover at the sides of the whole screen. */
    void sides(int x, int y) {
        if (x != sideX || y != sideY) {
            sideX = x;
            sideY = y;
            remake();
        }
    }

    /** Nobody looks at the game, or its screen changed: no finger holds anything any more. */
    void letGo() {
        if (area != null) {
            area.clear();
        }
        tell();
    }

    /** Every input of the game's screen that is no touch. */
    void input(InputEvent event) {
        InputDevice from = event.getDevice();
        boolean pad = event instanceof KeyEvent && KeyEvent.isGamepadButton(((KeyEvent) event).getKeyCode())
                || event.isFromSource(InputDevice.SOURCE_JOYSTICK);
        if (pad && !used && (from == null || !from.isVirtual())) {
            used = true;
            look();
        }
    }

    boolean there() {
        return there;
    }

    @Override
    public void onInputDeviceAdded(int id) {
        look();
    }

    @Override
    public void onInputDeviceRemoved(int id) {
        used = false;
        look();
    }

    @Override
    public void onInputDeviceChanged(int id) {
        look();
    }

    private void look() {
        boolean now = TouchArea.shown(how.mode, used || controller());
        if (now != there) {
            there = now;
            game.shown(there);
            if (area != null) {
                area.clear();
                area.pad = there;
            }
            told = -1;
            layer();
            noSwipes();
            invalidate();
        }
        tell();
    }

    /** Keyboards and remotes say of themselves that they are gamepads too (seen on the emulator). */
    private static boolean controller() {
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice d = InputDevice.getDevice(id);
            if (d != null && !d.isVirtual() && d.supportsSource(InputDevice.SOURCE_GAMEPAD)
                    && d.getKeyboardType() != InputDevice.KEYBOARD_TYPE_ALPHABETIC && d.hasKeys(KeyEvent.KEYCODE_BUTTON_A)[0]) {
                return true;
            }
        }
        return false;
    }

    @Override
    protected void onSizeChanged(int w, int h, int oldW, int oldH) {
        super.onSizeChanged(w, h, oldW, oldH);
        remake();
    }

    private void remake() {
        letGo();
        int w = getWidth(), h = getHeight();
        boolean open = stage && area != null && area.open;   // (another shape of the screen leaves the keys as they were)
        area = w <= 0 || h <= 0 ? null : new TouchArea(w, h, sideX, sideY, perMm(this), how.size, stage, how.dpad, how.places(w, h), keys.size());
        if (area != null) {
            area.pad = there;
            area.open = open;
        }
        layer();
        noSwipes();
        invalidate();
    }

    /** A thumb on the stick is no swipe back. */
    private void noSwipes() {
        if (area != null && Build.VERSION.SDK_INT >= 29) {
            TouchArea.Control c = area.controls.get(0);
            Rect rect = new Rect(0, (int) (c.y - c.ry), (int) (c.x + c.rx), (int) (c.y + c.ry));
            setSystemGestureExclusionRects(there ? Collections.singletonList(rect) : Collections.emptyList());
        }
    }

    /** Pixels in a millimetre. Some devices tell nonsense about their screen: then what Android draws its own pages with. */
    static double perMm(View view) {
        DisplayMetrics d = view.getResources().getDisplayMetrics();
        double told = (d.xdpi + d.ydpi) / 2;
        return (told > d.densityDpi * 0.7 && told < d.densityDpi * 1.4 ? told : d.densityDpi) / 25.4;
    }

    @Override
    public boolean onTouchEvent(MotionEvent e) {
        if (area == null || !there && area.keys.isEmpty()) {
            return false;
        }
        int before = area.held();
        int at = e.getActionIndex();
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                area.clear();   // (the first finger: nothing can be held)
                if (!area.down(e.getPointerId(at), e.getX(at), e.getY(at))) {
                    tell();
                    return false;
                }
                break;
            case MotionEvent.ACTION_POINTER_DOWN:
                area.down(e.getPointerId(at), e.getX(at), e.getY(at));
                break;
            case MotionEvent.ACTION_MOVE:
                for (int n = 0; n < e.getPointerCount(); n++) {
                    area.move(e.getPointerId(n), e.getX(n), e.getY(n));
                }
                break;
            case MotionEvent.ACTION_POINTER_UP:
                area.up(e.getPointerId(at));
                break;
            default:   // (up, cancel)
                area.clear();
        }
        int fresh = area.held() & ~before & ~(TouchArea.UP | TouchArea.DOWN | TouchArea.LEFT | TouchArea.RIGHT);
        if ((fresh & TouchArea.ITEM) != 0) {
            game.item();
        }
        if ((tell() | fresh != 0) && how.tick) {
            performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
        }
        invalidate();
        return true;
    }

    /** True: a key went down. */
    private boolean tell() {
        boolean pressed = false;
        for (int n = 0; n < keysDown.length; n++) {
            boolean down = area != null && area.keyHeld(n);
            if (down != keysDown[n]) {
                keysDown[n] = down;
                pressed |= down;
                game.key(keys.get(n).key, down);
            }
        }
        int held = there && area != null ? area.held() & ~(TouchArea.ITEM | TouchArea.KEYS) : 0;
        int now = held | (there ? 1 << 30 : 0);
        if (now != told) {
            told = now;
            game.pad(there, held & 0xFFFF, (held & TouchArea.LT) != 0 ? 255 : 0, (held & TouchArea.RT) != 0 ? 255 : 0);
        }
        return pressed;
    }

    @Override
    protected void onDraw(Canvas canvas) {
        if (area != null) {   // (it leaves out what isn't there)
            picture.draw(canvas, area, how.dpad || !stage, how.opacity, area.held());
            picture.keys(canvas, area, keys, how.opacity);
        }
    }
}
