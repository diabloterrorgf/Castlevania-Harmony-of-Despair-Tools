package dev.openhod.app;

import android.content.Context;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.util.Log;
import android.os.Process;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;

import org.libsdl.app.SDLActivity;
import org.libsdl.app.SDLSurface;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * The app's only screen. SDL does the work: it loads the libraries, makes the window and calls SDL_main of the library
 * the manifest names. The SDK's other libraries come in with that one.
 */
public class GameActivity extends SDLActivity {
    private static final String LIBRARY = "openhod.library";

    /**
     * Ours comes first and brings SDL in. SDL needs the shared C++ library, and that one uses the allocator of whatever
     * loaded it: with SDL first it would be Android's, and our code frees its memory with the SDK's (the app aborts).
     * SDL is named all the same: only a library that Java loads itself gets its JNI_OnLoad called.
     */
    @Override
    protected String[] getLibraries() {
        return new String[] {library(), "SDL3"};
    }

    /** A program made on this device lies in the app's folder; the SDK's libraries it needs come from the app's own. */
    @Override
    public void loadLibraries() {
        File own = OwnProgram.library(this);
        if (own == null) {
            super.loadLibraries();
            return;
        }
        System.load(own.getPath());
        System.loadLibrary("SDL3");
    }

    /** SDL would take the last one of getLibraries. */
    @Override
    protected String getMainSharedObject() {
        File own = OwnProgram.library(this);
        return own != null ? own.getPath() : getApplicationInfo().nativeLibraryDir + "/lib" + library() + ".so";
    }

    private String library() {
        try {
            Bundle values = getPackageManager()
                    .getApplicationInfo(getPackageName(), PackageManager.GET_META_DATA).metaData;
            return values.getString(LIBRARY);
        } catch (PackageManager.NameNotFoundException e) {
            throw new IllegalStateException(e);   // (our own package)
        }
    }

    /**
     * The game is drawn for a wide screen. SDL would allow every orientation here because the game's window can be
     * resized, and a phone whose rotation is locked would then show it upright with bars above and below.
     */
    @Override
    public void setOrientationBis(int w, int h, boolean resizable, String hint) {
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
    }

    /** True while the game's screen exists: FilesActivity replaces no game files under a running game. */
    static volatile boolean running;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        running = true;
        super.onCreate(savedInstanceState);
        if (mBrokenLibraries) {   // (SDL shows why in a message; the window has no content whose bars could be hidden)
            return;
        }
        // The mods' values: the libraries are loaded, the game's main starts later (with the window), and reads them as on a PC.
        // Set by SDL inside the native code, not with Os.setenv: where Android translates our libraries (the emulator), Java
        // has an environment of its own. Whether the values are still right was asked before this screen was made (Components).
        try {
            for (Map.Entry<String, String> value : StartValues.read(getFilesDir()).entrySet()) {
                nativeSetenv(value.getKey(), value.getValue());
            }
        } catch (IOException e) {
            Log.w("openhod", "started without mods", e);
        }
        File access = new File(getFilesDir(), "openhod_api_access.json");
        if (debug() && access.isFile()) {   // (tests: hodlib/openhodapi.py puts it there with adb, and the game deletes it)
            nativeSetenv("HOD_API_TOKEN_FILE", access.getPath());
        }
        List<String> online = OnlineState.take();
        if (online != null) {
            String id = UUID.randomUUID().toString().replace("-", "");
            nativeSetenv("HOD_LAUNCH_ID", id);   // (the game serves its live link to who names it)
            args = online;
            link = new OnlineLink(this, id);
        }
        away = new Away(this, online != null, this::tellAway);
        PhoneSettings.Touch how = new PhoneSettings.Touch(new File(getFilesDir(), OldNames.SETTINGS), new File(getFilesDir(), "touch_places.json"));
        touch = new TouchPad(this, how, how.keys ? keys() : Collections.<ModList.Key>emptyList(), pad);
        addContentView(touch, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        area = new GameArea(this, mLayout, PhoneSettings.behindCamera(new File(getFilesDir(), OldNames.SETTINGS)), this::room);
        View start = StartPicture.over(this);   // (above the buttons: they come when the game does)
        if (start != null) {
            addContentView(start, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
            if (link != null) {
                link.front();   // (what goes wrong online is said during the start too)
            }
        }
        shape = PhoneSettings.shape(new File(getFilesDir(), OldNames.SETTINGS));
        pad.shown(touch.there());
        hideSystemBars();
        // SDL shows the bars again a moment later, because the game's window isn't full screen (its
        // COMMAND_CHANGE_WINDOW_STYLE), and so may Android: whenever one is there, it goes again.
        getWindow().getDecorView().setOnApplyWindowInsetsListener((view, insets) -> {
            if (hasWindowFocus() && !isInMultiWindowMode() && GameArea.barShown(insets)) {   // (beside another app the bar can't go)
                view.post(this::hideSystemBars);
            }
            area.apply(insets);
            touch.sides(area.sideX(), area.sideY());
            return view.onApplyWindowInsets(insets);
        });
    }

    /** The keys the mods of this start listen to. */
    private List<ModList.Key> keys() {
        try {
            List<String> started = StartValues.mods(getFilesDir());
            return started.isEmpty() ? Collections.<ModList.Key>emptyList() : new ModList(getFilesDir(), Components.ownMods(this)).keys(started);
        } catch (IOException | RuntimeException e) {
            Log.w("openhod", "no KEYS button", e);
            return Collections.emptyList();
        }
    }

    private GameArea area;
    /** The buttons on the screen (null: the libraries didn't load). */
    private TouchPad touch;

    private final TouchPad.Game pad = new TouchPad.Game() {
        @Override
        public void pad(boolean there, int buttons, int lt, int rt) {
            try {
                nativeTouch(there, buttons, lt, rt);
            } catch (UnsatisfiedLinkError e) {   // (the test app, or a game library from before it had this)
                Log.w("openhod", "the library takes no touch controls");
            }
        }

        @Override
        public void item() {
            try {
                nativeItem();
            } catch (UnsatisfiedLinkError e) {
                Log.w("openhod", "the library has no ITEM button");
            }
        }

        @Override
        public void key(String key, boolean down) {
            try {
                if (!nativeKey(key, down)) {
                    Log.w("openhod", "the game knows no key " + key);
                }
            } catch (UnsatisfiedLinkError e) {
                Log.w("openhod", "the library takes no keys");
            }
        }

        @Override
        public void shown(boolean there) {
            if (area != null) {
                area.top(there ? shape : null);
            }
        }

        @Override
        public boolean inStage() {
            try {
                return nativeInStage();
            } catch (UnsatisfiedLinkError e) {
                return true;
            }
        }

        @Override
        public boolean turns() {
            try {
                return nativeMenuTurns();
            } catch (UnsatisfiedLinkError e) {
                return false;
            }
        }

        @Override
        public boolean notice() {
            try {
                return nativeNotice();
            } catch (UnsatisfiedLinkError e) {
                return false;
            }
        }
    };

    private static native boolean nativeMenuTurns();

    private static native boolean nativeNotice();

    private static native void nativeTouch(boolean there, int buttons, int lt, int rt);

    private static native boolean nativeInStage();

    private static native void nativeItem();

    private static native boolean nativeKey(String key, boolean down);

    /** The picture's shape, as the settings have it. */
    private String shape;
    /** An online start's: what it adds to the game's options, and who follows the room. */
    private List<String> args = Collections.emptyList();
    private OnlineLink link;
    /** Whether the player looks at another app (null: the libraries didn't load). */
    private Away away;

    private void tellAway(boolean gone) {
        try {
            nativeAway(gone);
        } catch (UnsatisfiedLinkError e) {   // (the test app, or a game library from before it had this)
            Log.w("openhod", "the game goes on behind another app");
        }
    }

    private static native void nativeAway(boolean gone);

    @Override
    protected void onStart() {
        super.onStart();
        if (touch != null) {
            touch.ask(true);
        }
    }

    /** Nobody sees the game any more. Beside another app (split screen) this doesn't come. */
    @Override
    protected void onStop() {
        super.onStop();
        if (touch != null) {
            touch.letGo();
            touch.ask(false);
        }
        if (away != null) {
            away.hidden();
        }
    }

    /** Beside another app the game may be seen without having the focus. */
    @Override
    protected void onResume() {
        super.onResume();
        if (away != null && isInMultiWindowMode()) {
            away.seen();
        }
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (away != null && event.getAction() == KeyEvent.ACTION_DOWN) {
            away.acted();
        }
        if (touch != null) {
            touch.input(event);
        }
        return super.dispatchKeyEvent(event);
    }

    @Override
    public boolean dispatchGenericMotionEvent(MotionEvent event) {
        if (touch != null) {
            touch.input(event);
        }
        return super.dispatchGenericMotionEvent(event);
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent event) {
        if (away != null && event.getActionMasked() == MotionEvent.ACTION_DOWN) {
            away.acted();
        }
        return super.dispatchTouchEvent(event);
    }

    /** The game takes its picture's shape and the place of its health bars from this (src/widescreen.cpp in the fork). */
    private void room(int width, int height, int marginX, int marginY, boolean cutout) {
        try {
            nativeScreen(width, height, marginX, marginY, cutout);
        } catch (UnsatisfiedLinkError e) {   // (the test app, or a game library from before it had this)
            Log.w("openhod", "the library doesn't take the screen's shape");
        }
    }

    private static native void nativeScreen(int width, int height, int marginX, int marginY, boolean cutout);

    /** SDL would count the sides where Android takes swipes as covered too, and knows nothing of our bars. */
    @Override
    protected SDLSurface createSDLSurface(Context context) {
        return new SDLSurface(context) {
            @Override
            public WindowInsets onApplyWindowInsets(View view, WindowInsets insets) {
                WindowInsets rest = super.onApplyWindowInsets(view, insets);
                if (area != null) {
                    SDLActivity.onNativeInsetsChanged(area.marginX(), area.marginX(), area.marginY(), area.marginY());
                }
                return rest;
            }
        };
    }

    /**
     * The process ends with the game. Android would keep it for the next start, but the game's library can't run twice in
     * one process, and SDL then exits instead of starting it: the player's next tap on the icon would only close the app
     * (B-fork-android-second-start). `running` stays true, so no import begins in the last moments.
     */
    @Override
    protected void onDestroy() {
        if (link != null) {
            link.end();
        }
        if (away != null) {
            away.end();
        }
        Thread game = mSDLThread;   // (null when the game's main has returned by itself)
        try {
            super.onDestroy();
        } finally {
            new Thread(() -> {
                try {
                    if (game != null) {
                        game.join(10000);   // (SDL waited a second: time for a save that is being written)
                    }
                    // An export of the saves runs in the same process: wait for it, and let no other one begin.
                    while (!FilesActivity.RUNNING.compareAndSet(false, true)) {
                        Thread.sleep(100);
                    }
                } catch (InterruptedException e) {
                    // (nobody interrupts it; end the process all the same)
                }
                Process.killProcess(Process.myPid());
            }, "openhod-end").start();
        }
    }

    /** The bars come back when the player swipes them in or another app was in front; hide them again. */
    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            hideSystemBars();
            if (away != null) {   // (not in onStart: some phones start the screen behind their lock already)
                away.seen();
            }
        }
    }

    /**
     * Full screen whatever the game's own setting says (SDL shows the bars for a window that isn't full screen). A swipe
     * from the edge shows them for a moment. SDL keeps hiding them itself while it thinks full screen is on.
     */
    private void hideSystemBars() {
        if (getWindow() == null || mBrokenLibraries) {
            return;
        }
        mFullscreenModeActive = true;
        GameArea.hideBars(getWindow());
    }

    private boolean debug() {
        return (getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
    }

    /** An online start's options (OnlineActivity). And for tests: adb shell am start --esa args a,b. Any app could send them, so only in debug builds. */
    @Override
    protected String[] getArguments() {
        String[] given = debug() ? getIntent().getStringArrayExtra("args") : null;
        List<String> all = new ArrayList<>(args);
        all.addAll(Arrays.asList(given != null ? given : new String[0]));
        return all.toArray(new String[0]);
    }
}
