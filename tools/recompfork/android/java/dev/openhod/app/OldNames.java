package dev.openhod.app;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;

/**
 * The names of the game's settings file and save folder in the app's folder, and the ones they had before OpenHoD 1.0.0. The first
 * start of a newer app gives what is there the new names, once, and keeps a copy of the old settings and saves (not of the DLC and
 * the installed levels, which can be big: those only move). The game's own src/names.h has the same names.
 */
final class OldNames {
    static final String SETTINGS = "OpenHoD.toml";
    static final String SAVES = "OpenHoD";
    static final String OLD_SETTINGS = "harmonyrecomp.toml";
    static final String OLD_SAVES = "harmonyrecomp";
    static final String KEPT_SETTINGS = "harmonyrecomp.toml.old";
    static final String KEPT_SAVES = "harmonyrecomp-saves-old";
    private static final String TITLE = "58410A7A", SAVE_TYPE = "00000001";

    private OldNames() {}

    /** Before anything reads these files. What can't be done now is tried again at the next start; nothing is lost meanwhile. */
    static synchronized void takeOver(File files) {
        File old = new File(files, OLD_SETTINGS), now = new File(files, SETTINGS);
        if (old.isFile() && !now.exists()) {
            keep(old, new File(files, KEPT_SETTINGS));
            old.renameTo(now);
        }
        old = new File(files, OLD_SAVES);
        now = new File(files, SAVES);
        if (old.isDirectory() && (!now.exists() || empty(now))) {
            File[] players = old.listFiles();
            for (File player : players == null ? new File[0] : players) {
                keep(new File(player, TITLE + "/" + SAVE_TYPE),
                        new File(files, KEPT_SAVES + "/" + player.getName() + "/" + TITLE + "/" + SAVE_TYPE));
            }
            now.delete();   // (an empty one)
            old.renameTo(now);   // (in one step: a start that breaks off leaves the one or the other)
        }
    }

    private static boolean empty(File folder) {
        String[] names = folder.list();
        return names != null && names.length == 0;
    }

    /** A copy of a file or folder. Without room for it there is none: the original only gets its new name, so nothing is missing. */
    private static void keep(File from, File to) {
        try {
            if (from.isDirectory()) {
                File[] list = from.listFiles();
                for (File f : list == null ? new File[0] : list) {
                    keep(f, new File(to, f.getName()));
                }
            } else if (from.isFile()) {
                File parent = to.getParentFile();
                if (parent != null) {
                    Files.createDirectories(parent.toPath());
                }
                Files.copy(from.toPath(), to.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.COPY_ATTRIBUTES);
            }
        } catch (IOException e) {
            to.delete();   // (no half copy)
        }
    }
}
