package dev.openhod.app;

import android.content.Context;

import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Map;

/**
 * The game's program where the app doesn't bring it: made on this device from the player's files (phone_code.py), in
 * files/code. An app that brings it (libharmonyrecomp.so among its libraries) has no use for this class.
 */
final class OwnProgram {
    private static final String LIBRARY = "libharmonyrecomp.so";

    private OwnProgram() {}

    /** This app makes the program itself: it came with what that takes (android_app.py --kit). */
    static boolean needed(Context context) {
        return stamp(context) != null;
    }

    /** The main library made on this device for this version of the app; null when there is none (yet). */
    static File library(Context context) {
        String stamp = stamp(context);
        return stamp == null ? null : library(context.getFilesDir(), stamp);
    }

    /** A build put new files in place and was stopped before the program had their part: new DLC would be missing in the game. */
    static boolean unfinished(Context context) {
        return needed(context) && new File(context.getFilesDir(), SaveChange.UNDONE).exists();
    }

    /** A program was made here before, by this app or an older one: making it anew is an update, most of it stays. */
    static boolean before(Context context) {
        return needed(context) && new File(context.getFilesDir(), "code/code.json").isFile();
    }

    static File library(File app, String stamp) {
        File code = new File(app, "code");
        try {
            Object read = Json.read(new String(Files.readAllBytes(new File(code, "code.json").toPath()), StandardCharsets.UTF_8));
            Map<?, ?> all = read instanceof Map ? (Map<?, ?>) read : null;
            if (all == null || !stamp.equals(all.get("stamp")) || !(all.get("folder") instanceof String)
                    || !((String) all.get("folder")).matches("lib-[0-9a-f]+")) {
                return null;
            }
            File library = new File(new File(code, (String) all.get("folder")), LIBRARY);
            return library.isFile() ? library : null;
        } catch (IOException e) {
            return null;
        }
    }

    private static String stamp(Context context) {
        try (BufferedReader in = new BufferedReader(new InputStreamReader(context.getAssets().open("loader/kit.txt"),
                StandardCharsets.US_ASCII))) {
            return in.readLine();
        } catch (IOException e) {   // (an app that brings the program)
            return null;
        }
    }
}
