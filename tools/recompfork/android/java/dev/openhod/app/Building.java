package dev.openhod.app;

import android.util.Log;

import java.io.Closeable;
import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

/**
 * A build outlives the process of the app's screens: Android or the player may end that one while LoaderService, a process of
 * its own with a notice, works on. The service holds a lock on a file as long as it builds (it goes with the process, however
 * that ends) and leaves its answer in another file. A new process of the screens finds both here.
 */
final class Building {
    private static final String LOCK = ".build_running";
    private static final String ANSWER = ".build_answer";

    private Building() {}

    /** The lock; close ends it. */
    static final class Mark implements Closeable {
        private final RandomAccessFile file;

        private Mark(RandomAccessFile file) {
            this.file = file;
        }

        @Override
        public void close() {
            try {
                if (file != null) {
                    file.close();
                }
            } catch (IOException e) {
                Log.w("openhodfiles", "build lock", e);
            }
        }
    }

    /** LoaderService: a build begins. It isn't held up when the file can't be locked. */
    static Mark begin(File folder) {
        new File(folder, ANSWER).delete();
        RandomAccessFile file = null;
        try {
            file = new RandomAccessFile(new File(folder, LOCK), "rw");
            file.getChannel().lock();
        } catch (IOException e) {
            Log.w("openhodfiles", "build lock", e);
        }
        return new Mark(file);
    }

    /** LoaderService: what the build answers. */
    static void said(File folder, String json) {
        try {
            Files.write(new File(folder, ANSWER).toPath(), json.getBytes(StandardCharsets.UTF_8));
        } catch (IOException e) {
            Log.w("openhodfiles", "build answer", e);
        }
    }

    /** The screens' process: the service is building. */
    static boolean goesOn(File folder) {
        File path = new File(folder, LOCK);
        if (!path.exists()) {
            return false;
        }
        try (RandomAccessFile file = new RandomAccessFile(path, "rw"); FileLock lock = file.getChannel().tryLock()) {
            return lock == null;
        } catch (IOException e) {
            Log.w("openhodfiles", "build lock", e);
            return false;
        }
    }

    /** The last build's answer, "" when it left none (its process was ended). */
    static String answer(File folder) {
        try {
            return new String(Files.readAllBytes(new File(folder, ANSWER).toPath()), StandardCharsets.UTF_8);
        } catch (IOException e) {
            return "";
        }
    }
}
