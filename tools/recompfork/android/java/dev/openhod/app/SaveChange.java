package dev.openhod.app;

import java.io.File;
import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.Collections;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.function.ToLongFunction;

/**
 * Other saves in the place of the ones on this device: out of a zip, or the copy that was kept when that happened before. The only way
 * in this app by which saves are replaced.
 *
 * - A player's game save and everything kept beside it (the mods' saves, the numbers the save goes by) belong together: they are
 *   replaced together, and what the new ones don't have is gone, too (a player's other files, as the profile, stay where nothing
 *   replaces them). Players who aren't among the new saves keep theirs. New
 *   saves of mods without a game save replace those mods' saves alone.
 * - First what is replaced is copied to saves_kept/TIME. Without room for that nothing happens. The copies that the Mod Loader makes
 *   before a start (modloader/save_backups, hodlib/savebackups.py) can be put back in the same way.
 * - Then all of it or nothing: a note (.saves_change) says what is being done; after an error, and at the next start of an app that
 *   Android ended in the middle of it, everything is as it was (recover).
 * - Levels, music packs and DLC that come along go in only where the device has none under that name, number or chapter (SavePackages):
 *   never two mixed in one folder, and never two the game can't start with.
 */
final class SaveChange {
    static final String KEPT = "saves_kept";
    static final String WORK = ".import";              // (where a zip is unpacked)
    private static final String SAVES = OldNames.SAVES;
    private static final String NOTE = ".saves_change";
    private static final String WHOLE = "whole.txt";   // (beside a copy: the players whose things are all in it)
    private static final String TITLE = "58410A7A";
    private static final String PACKAGES = "00000002";
    private static final String SHARED = "0000000000000000/" + TITLE + "/" + PACKAGES;
    /** There while the program made on the device lacks something of the files in place (OwnProgram, phone_game.py). */
    static final String UNDONE = ".program_undone";
    private static final String BACKUPS = "modloader/save_backups";
    private static final String ALL_THERE = "_mod_save_data/_chapters.saved";     // (written last: without it the copy broke off half way)
    private static final String BACKUP_STAMP = "yyyyMMdd-HHmmss";
    private static final String STAMP = "yyyy-MM-dd_HH-mm-ss-SSS";      // (a copy's name: they are sorted by it)
    private static final int MOST = 5;                 // (copies that stay)
    private static final long SPARE = 8L << 20;
    private static final long SAME = 2500;             // (ms: a zip counts in steps of two seconds)
    private static final String PLAYER = "(?!0{16})[0-9A-Fa-f]{16}";

    /** For the tests: the space there is, and what is called before each step of a change. */
    static ToLongFunction<File> room = File::getUsableSpace;
    static Runnable step = () -> { };

    private final File files;
    private final File top;
    private final File from;
    private final boolean times;
    private final Set<String> whole = new TreeSet<>();
    private final Set<String> came = new LinkedHashSet<>();
    private final Set<String> gone = new LinkedHashSet<>();
    private final Set<String> beside = new LinkedHashSet<>();      // (files the device doesn't have and that belong to nobody)
    private final Set<String> packages = new LinkedHashSet<>();
    private final SavePackages found;
    private final boolean same;
    private String kept = "";

    /** work: the folder with the new OpenHoD folder in it (none: nothing comes). times: its files' times are the times they were saved at. */
    SaveChange(File files, File work, boolean times) throws IOException {
        this.files = files;
        this.times = times;
        top = new File(files, SAVES);
        from = new File(work, SAVES);
        File list = new File(work, WHOLE);
        if (list.isFile()) {
            whole.addAll(Files.readAllLines(list.toPath(), StandardCharsets.UTF_8));
        }
        found = new SavePackages(new File(top, SHARED), new File(from, SHARED));
        List<String> incoming = list(from), here = list(top);
        Set<String> units = new LinkedHashSet<>(), folders = new LinkedHashSet<>();
        for (String name : incoming) {
            if (name.endsWith("/savedata.dat") && name.contains("/00000001/") && !player(name).isEmpty() && !name.startsWith("hodmods/")) {
                whole.add(player(name));
                folders.add(name.substring(0, name.lastIndexOf('/') + 1).toUpperCase(Locale.ROOT));
            }
        }
        for (String name : incoming) {
            String folder = packageOf(name), player = player(name);
            if (name.startsWith("cache/") || name.startsWith("hodmods/store.lock")) {
                continue;
            } else if (folder != null) {
                boolean header = name.endsWith(".header") && name.contains("/Headers/");
                boolean goes = folder.startsWith(SHARED + "/") ? found.in.contains(folder.substring(SHARED.length() + 1))
                        : !new File(top, folder).exists() && new File(from, folder).isDirectory();
                if (goes) {
                    packages.add(folder);
                    if (header) {
                        beside.add(name);
                    }
                }
            } else if (whole.contains(player)) {
                came.add(name);
            } else if (!player.isEmpty() && name.startsWith("hodmods/")) {
                came.add(name);
                units.add(unit(name));
            } else if (!new File(top, name).exists()) {
                beside.add(name);
            }
        }
        for (String name : here) {
            boolean save = false;
            for (String folder : folders) {
                save |= name.toUpperCase(Locale.ROOT).startsWith(folder);
            }
            if (packageOf(name) == null && (save || came.contains(name) || units.contains(unit(name))
                    || name.startsWith("hodmods/") && whole.contains(player(name)))) {
                gone.add(name);
            }
        }
        same = came.equals(gone) && equal(came);
    }

    /** Whether saves on this device would be replaced by other ones: the player is asked first. */
    boolean asks() {
        return !gone.isEmpty() && !same;
    }

    /** The question. game: the zip brings the game, too. */
    String question(boolean game) {
        long here = saved(top, gone), there = saved(from, came);
        StringBuilder out = new StringBuilder("Replace the saves on this device with the ones in the zip?");
        out.append("\n\nOn this device: ").append(here > 0 ? "last saved " + day(here) : "no time known").append(".\nIn the zip: ");
        if (there <= 0) {
            out.append("no time known.");
        } else {
            out.append(times ? "last saved " : "not later than ").append(day(there)).append('.');
        }
        int newer = here <= 0 || there <= 0 ? 0 : there + SAME < here ? -1 : times && there > here + SAME ? 1 : 0;
        out.append(newer < 0 ? "\n\nTHE SAVES ON THIS DEVICE ARE NEWER." : newer > 0 ? "\n\nThe ones in the zip are newer." : "\n\nWhich of the two is newer isn't known.");
        out.append("\n\nMods' own saves are replaced with them. A copy of what is here now is kept first: \"Put earlier saves back\" brings it back.");
        return out.append(game ? "\n\nKeep mine takes only the game's files, and DLC and levels that this device doesn't have." : "\n\nKeep mine changes nothing.").toString();
    }

    /** What of the zip stays out whatever the player answers, or "". */
    String told() {
        return found.told();
    }

    /** DLC comes in that the device didn't have. */
    boolean bringsDlc() {
        return found.dlc;
    }

    /**
     * Before put(), so that an app that ends in between prepares once for nothing, and never not at all: what the game's next start needs is
     * made anew. loader: the app has its Mod Loader, which has to make the levels, music and mods' packages ready even when nothing was
     * ever prepared here. makes: the program is made on this device, and has no code for DLC that comes in.
     */
    void mark(boolean loader, boolean makes) throws IOException {
        if (makes && found.dlc) {
            TomlFile.write(new File(files, UNDONE), "1");
        }
        mark(files, loader && !packages.isEmpty());
    }

    /** The mods' files are made from the game's, and other saves may count their items differently: they are prepared again before the game's
     *  next start, and the page Mods looks anew at what is in the game (SettingsActivity: without this file it asks the Mod Loader).
     *  always: also where nothing was prepared yet. */
    static void mark(File files, boolean always) throws IOException {
        if (always || new File(files, "modloader/start.json").exists()) {
            ModList.markChanged(files);
        }
        new File(files, "modloader/content.json").delete();
    }

    /** First of all: the copy of what is replaced. saves false: the saves stay, only what lies beside them comes in. */
    void keep(boolean saves) throws IOException {
        if (!saves || same) {
            came.clear();
            gone.clear();
        }
        if (gone.isEmpty()) {
            return;
        }
        long bytes = 0;
        for (String name : gone) {
            bytes += new File(top, name).length();
        }
        need(files, bytes, "to keep a copy of the saves that are here");
        String name = new SimpleDateFormat(STAMP, Locale.ROOT).format(new Date());
        File all = new File(files, KEPT), to = new File(all, name);
        for (int n = 2; to.exists(); n++) {
            to = new File(all, name + "_" + n);
        }
        File part = new File(all, to.getName() + ".part");
        try {
            deleteAll(part);
            for (String one : gone) {
                step.run();
                copy(new File(top, one), new File(part, SAVES + "/" + one));
            }
            Files.write(new File(part, WHOLE).toPath(), whole, StandardCharsets.UTF_8);
            if (!part.renameTo(to)) {
                throw new IOException("the copy of your saves can't be put in place");
            }
        } catch (IOException | RuntimeException e) {
            deleteAll(part);
            throw new IOException("no copy of the saves that are here could be made, so nothing was changed (" + words(e) + ")", e);
        }
        kept = to.getName();
    }

    /** After keep(): the change itself, whole or not at all. -> how many files of saves came in */
    int put() throws IOException {
        List<String> all = new ArrayList<>(came);
        all.addAll(beside);
        if (all.isEmpty() && packages.isEmpty()) {
            return 0;
        }
        Map<String, Object> note = new LinkedHashMap<>();
        note.put("kept", kept);
        note.put("came", all);
        note.put("packages", new ArrayList<>(packages));
        File file = new File(files, NOTE);
        try {
            TomlFile.write(file, Json.write(note));
            for (String name : gone) {
                if (!came.contains(name)) {
                    step.run();
                    Files.delete(new File(top, name).toPath());
                    tidy(new File(top, name).getParentFile());
                }
            }
            for (String name : packages) {
                if (new File(from, name).isDirectory()) {
                    move(name);
                }
            }
            for (String name : all) {
                move(name);
            }
            Files.delete(file.toPath());
        } catch (IOException | RuntimeException e) {
            try {
                undo(files);
            } catch (IOException | RuntimeException again) {
                throw new IOException("the saves could not be replaced (" + words(e) + "), and not yet be put back as they were (" + words(again)
                        + "): that is tried again when the app starts. Their copy is safe", e);
            }
            throw new IOException("the saves could not be replaced, so they are as they were (" + words(e) + ")", e);
        }
        prune();
        return came.size();
    }

    /** What keep() made isn't needed: something else went wrong before put(). */
    void forget() {
        if (!kept.isEmpty()) {
            drop(new File(files, KEPT + "/" + kept));
        }
    }

    /** A copy goes: first its name, so that one that is cut off here is on no list with half of its files (recover takes the rest away). */
    private static void drop(File copy) {
        File part = new File(copy.getPath() + ".part");
        deleteAll(part);
        boolean named = copy.renameTo(part);
        step.run();
        deleteAll(named ? part : copy);
    }

    private void move(String name) throws IOException {
        step.run();
        File to = new File(top, name);
        Files.createDirectories(to.getParentFile().toPath());
        Files.move(new File(from, name).toPath(), to.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    }

    // ---------------------------------------------------------------- after one that broke off
    /** At the start of the app's own process, before anything reads the saves: a change that was cut off is undone. */
    static synchronized void recover(File files) throws IOException {
        File[] halves = new File(files, KEPT).listFiles((dir, name) -> name.endsWith(".part"));
        for (File half : halves == null ? new File[0] : halves) {
            deleteAll(half);
        }
        if (new File(files, NOTE).isFile()) {
            undo(files);
        }
    }

    static boolean halfDone(File files) {
        return new File(files, NOTE).isFile();
    }

    private static void undo(File files) throws IOException {
        File file = new File(files, NOTE), top = new File(files, SAVES);
        if (!file.isFile()) {   // (nothing was begun)
            return;
        }
        Object read = Json.read(new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8));
        Map<?, ?> note = read instanceof Map ? (Map<?, ?>) read : Collections.emptyMap();
        String name = note.get("kept") instanceof String ? (String) note.get("kept") : "";
        File copy = new File(files, KEPT + "/" + name);
        if (!name.isEmpty() && !copy.isDirectory()) {
            throw new IOException("the copy " + name + " is not there");
        }
        for (Object one : strings(note.get("packages"))) {   // (the device had none of these)
            deleteAll(new File(top, one.toString()));
        }
        for (Object one : strings(note.get("came"))) {       // (nor these, or they are in the copy)
            File here = new File(top, one.toString());
            Files.deleteIfExists(here.toPath());
            tidy(here.getParentFile());
        }
        if (!name.isEmpty()) {
            File from = new File(copy, SAVES);
            for (String one : list(from)) {
                copy(new File(from, one), new File(top, one));
            }
        }
        Files.delete(file.toPath());
        if (!name.isEmpty()) {
            drop(copy);   // (the same as what is in place)
        }
    }

    // ---------------------------------------------------------------- the copies that were kept
    /** The names of the ones made here, the newest first. */
    static List<String> copies(File files) {
        String[] names = new File(files, KEPT).list((dir, name) -> !name.endsWith(".part") && new File(dir, name + "/" + SAVES).isDirectory());
        List<String> out = new ArrayList<>(names == null ? Collections.<String>emptyList() : Arrays.asList(names));
        Collections.sort(out, Collections.reverseOrder());
        return out;
    }

    /** All that can be put back, the newest first: their folders, from the app's. */
    static List<String> all(File files) {
        List<String> out = new ArrayList<>();
        for (String name : copies(files)) {
            out.add(KEPT + "/" + name);
        }
        String[] names = new File(files, BACKUPS).list((dir, name) -> name.matches("\\d{8}-\\d{6}_(start|clear)_.*") && new File(dir, name + "/" + ALL_THERE).isFile());
        for (String name : names == null ? new String[0] : names) {
            out.add(BACKUPS + "/" + name);
        }
        out.sort((a, b) -> Long.compare(made(b), made(a)));
        return out;
    }

    private static long made(String copy) {
        String name = copy.substring(copy.lastIndexOf('/') + 1);
        try {
            return new SimpleDateFormat(copy.startsWith(BACKUPS) ? BACKUP_STAMP : STAMP, Locale.ROOT).parse(name).getTime();
        } catch (java.text.ParseException e) {   // (a name of the player's own)
            return 0;
        }
    }

    /** The files of a copy: {name in the save folder: the file}. */
    private static Map<String, File> in(File copy) {
        Map<String, File> out = new LinkedHashMap<>();
        try {
            boolean ours = copy.getParentFile().getName().equals(KEPT);
            for (String name : list(ours ? new File(copy, SAVES) : copy)) {
                String to = ours ? name : name.startsWith("_mod_save_data/") ? "hodmods/" + name.substring(15) : name;
                if (ours || !player(to).isEmpty() || to.contains("-SAVES/")) {   // (else a mark, or what a Play of the PC's editor left)
                    out.put(to, new File(ours ? new File(copy, SAVES) : copy, name));
                }
            }
        } catch (IOException e) {
            out.clear();
        }
        return out;
    }

    /** What the list says of one. */
    static String about(File files, String copy) {
        Map<String, File> all = in(new File(files, copy));
        long game = 0, any = 0;
        for (Map.Entry<String, File> one : all.entrySet()) {
            long at = one.getValue().lastModified();
            any = Math.max(any, at);
            game = one.getKey().endsWith("/savedata.dat") ? Math.max(game, at) : game;
        }
        long saved = game > 0 ? game : any, made = made(copy);
        return (saved > 0 ? "Last saved " + day(saved) : "No time known")
                + (made <= 0 ? "" : "\n(" + (copy.contains("_clear_") ? "kept before records were cleared, " : copy.startsWith(BACKUPS) ? "kept before the game started, " : "replaced ") + day(made) + ")");
    }

    /** One of them (all) in the place of the present saves, of which a copy is kept first, too. work: an empty folder. */
    static void putBack(File files, String copy, File work) throws IOException {
        Map<String, File> names = all(files).contains(copy) ? in(new File(files, copy)) : Collections.<String, File>emptyMap();
        if (names.isEmpty()) {
            throw new IOException("this copy is not there any more");
        }
        long bytes = 0;
        for (File one : names.values()) {
            bytes += one.length();
        }
        need(files, bytes, "to put these saves back");
        for (Map.Entry<String, File> one : names.entrySet()) {
            copy(one.getValue(), new File(work, SAVES + "/" + one.getKey()));
        }
        File list = new File(files, copy + "/" + WHOLE);
        if (list.isFile()) {
            copy(list, new File(work, WHOLE));
        }
        SaveChange change = new SaveChange(files, work, true);
        change.keep(true);
        change.put();
    }

    private void prune() {
        List<String> all = copies(files);
        all.remove(kept);   // (whatever the clock says)
        for (String name : all.subList(Math.min(kept.isEmpty() ? MOST : MOST - 1, all.size()), all.size())) {
            drop(new File(files, KEPT + "/" + name));
        }
    }

    // ---------------------------------------------------------------- what belongs to what
    /** The player a file of the save folder belongs to (their number, in capitals), or "". */
    private static String player(String name) {
        String[] parts = name.split("/");
        if (parts[0].matches(PLAYER)) {
            return parts[0].toUpperCase(Locale.ROOT);
        }
        for (int i = 1; parts[0].equals("hodmods") && !parts[1].equals("_backups") && i < parts.length - 1; i++) {
            if (parts[i].matches(PLAYER)) {
                return parts[i].toUpperCase(Locale.ROOT);
            }
        }
        return "";
    }

    /** The folder of one mod's saves of one player. */
    private static String unit(String name) {
        String[] parts = name.split("/");
        for (int i = 1; parts[0].equals("hodmods") && i < parts.length - 1; i++) {
            if (parts[i].matches(PLAYER)) {
                return String.join("/", Arrays.copyOf(parts, i + 1)).toUpperCase(Locale.ROOT);
            }
        }
        return "";
    }

    /** The folder of the level, music pack or DLC a file belongs to (its header, too), or null. */
    private static String packageOf(String name) {
        String[] p = name.split("/");
        if (p.length > 4 && p[1].equals(TITLE) && p[2].equals(PACKAGES)) {
            return String.join("/", p[0], p[1], p[2], p[3]);
        }
        if (p.length == 5 && p[1].equals(TITLE) && p[2].equals("Headers") && p[3].equals(PACKAGES)) {
            return String.join("/", p[0], p[1], PACKAGES, p[4].replaceAll("\\.header$", ""));
        }
        return null;
    }

    private boolean equal(Collection<String> names) throws IOException {
        for (String name : names) {
            File a = new File(top, name), b = new File(from, name);
            if (a.length() != b.length() || !Arrays.equals(Files.readAllBytes(a.toPath()), Files.readAllBytes(b.toPath()))) {
                return false;
            }
        }
        return true;
    }

    /** When these were last saved: the game's own save counts where there is one. */
    private static long saved(File top, Collection<String> names) {
        long game = 0, any = 0;
        for (String name : names) {
            long at = new File(top, name).lastModified();
            any = Math.max(any, at);
            if (name.endsWith("/savedata.dat")) {
                game = Math.max(game, at);
            }
        }
        return game > 0 ? game : any;
    }

    private static String day(long time) {
        return new SimpleDateFormat("d MMMM yyyy, HH:mm", Locale.ENGLISH).format(new Date(time));
    }

    // ---------------------------------------------------------------- files
    private static void need(File files, long bytes, String what) throws IOException {
        long lacks = bytes + SPARE - room.applyAsLong(files);
        if (lacks > 0) {
            throw new IOException("there is not enough space on this device " + what + ", so nothing was changed. Free " + ((lacks >> 20) + 1) + " MB and try again");
        }
    }

    /** Every file below a folder, by its name from there. */
    private static List<String> list(File top) throws IOException {
        List<String> out = new ArrayList<>();
        list(top, "", out);
        return out;
    }

    private static void list(File folder, String name, List<String> out) throws IOException {
        File[] all = folder.listFiles();
        if (all == null) {
            if (folder.isDirectory()) {
                throw new IOException("can't read " + folder);
            }
            return;
        }
        Arrays.sort(all);
        for (File f : all) {
            if (f.isDirectory()) {
                list(f, name + f.getName() + "/", out);
            } else {
                out.add(name + f.getName());
            }
        }
    }

    private static void copy(File from, File to) throws IOException {
        Files.createDirectories(to.getParentFile().toPath());
        Files.copy(from.toPath(), to.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.COPY_ATTRIBUTES);
        try (FileChannel c = FileChannel.open(to.toPath(), StandardOpenOption.WRITE)) {
            c.force(true);
        }
        to.setLastModified(from.lastModified());
    }

    /** Folders that are empty now go, up to the save folder. */
    private static void tidy(File folder) {
        while (folder != null && !folder.getName().equals(SAVES) && folder.delete()) {
            folder = folder.getParentFile();
        }
    }

    static void deleteAll(File file) {
        File[] list = file.listFiles();
        for (File f : list == null ? new File[0] : list) {
            deleteAll(f);
        }
        file.delete();
    }

    private static List<?> strings(Object v) {
        return v instanceof List ? (List<?>) v : Collections.emptyList();
    }

    private static String words(Exception e) {
        return e.getMessage() != null ? e.getMessage() : e.toString();
    }
}
