package dev.openhod.app;

import android.app.Activity;
import android.app.AppComponentFactory;
import android.app.Application;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;

import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;

/**
 * Makes the app's screens for Android. The game's screen can be opened without Play, from its card in the recent apps:
 * when the mods have to be prepared first, or the Mod Loader is at work, a screen that only goes to the files screen
 * is made in its place. GameActivity can't do that itself: SDL loads the game's library in its onCreate, and
 * the process ends in its onDestroy.
 */
public class Components extends AppComponentFactory {
    private static Application app;
    private static boolean looked;

    @Override
    public Application instantiateApplication(ClassLoader loader, String name)
            throws InstantiationException, IllegalAccessException, ClassNotFoundException {
        app = super.instantiateApplication(loader, name);
        return app;
    }

    @Override
    public Activity instantiateActivity(ClassLoader loader, String name, Intent intent)
            throws InstantiationException, IllegalAccessException, ClassNotFoundException {
        if (!looked) {   // (this process is new; a build may go on from an earlier one)
            looked = true;
            OldNames.takeOver(app.getFilesDir());
            try {   // (only in this process: the Mod Loader's may start while saves are being put in place)
                SaveChange.recover(app.getFilesDir());
            } catch (IOException | RuntimeException e) {
                android.util.Log.w("openhodfiles", "the saves", e);   // (the game doesn't start before it worked: FilesActivity.play)
            }
            File work = new File(app.getFilesDir(), SaveChange.WORK), old = new File(app.getFilesDir(), SaveChange.WORK + "_old");
            if (work.renameTo(old) || old.exists()) {   // (a zip that was unpacked when the app ended)
                new Thread(() -> SaveChange.deleteAll(old), "openhod-old").start();
            }
            FilesActivity.takeUp(app);
        }
        if (name.equals(GameActivity.class.getName()) && (FilesActivity.RUNNING.get() || SaveChange.halfDone(app.getFilesDir()) || prepareFirst(app)
                || OwnProgram.needed(app) && OwnProgram.library(app) == null)) {
            return new ToFiles();
        }
        return super.instantiateActivity(loader, name, intent);
    }

    /** The Mod Loader's process: Android may start it without a screen of the app. */
    @Override
    public Service instantiateService(ClassLoader loader, String name, Intent intent)
            throws InstantiationException, IllegalAccessException, ClassNotFoundException {
        OldNames.takeOver(app.getFilesDir());
        return super.instantiateService(loader, name, intent);
    }

    /** The mods that come with this version of the app; not there before the Mod Loader ran once. Null in the test app. */
    static File ownMods(Context context) {
        String version = version(context);
        return version == null ? null : new File(context.getFilesDir(), "loader/" + version + "/tools/modloader/mods");
    }

    static boolean prepareFirst(Context context) {
        return StartValues.stale(context.getFilesDir(), version(context));
    }

    /** The version of the Mod Loader in this app (android_app.py loader_files), null in the test app, which has none. */
    static String version(Context context) {
        try (BufferedReader in = new BufferedReader(new InputStreamReader(context.getAssets().open("loader/version.txt"),
                StandardCharsets.US_ASCII))) {
            return in.readLine();
        } catch (IOException e) {
            return null;
        }
    }

    /** In the game's place: FilesActivity prepares the mods and then starts the game. */
    public static class ToFiles extends Activity {
        @Override
        protected void onCreate(Bundle savedInstanceState) {
            super.onCreate(savedInstanceState);
            startActivity(new Intent(this, FilesActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            finish();
        }
    }
}
