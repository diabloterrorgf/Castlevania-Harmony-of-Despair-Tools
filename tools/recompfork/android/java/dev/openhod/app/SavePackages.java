package dev.openhod.app;

import java.io.DataInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Which of the levels, music packs, mods' packages and DLC of a save zip go into the game. Each of ours has a number (HoDMod_12), a level
 * a chapter number too: with one number given twice the game does not start (modloader.check_installed). So what the device has already,
 * or whose number something there has, stays out, and told() says so. DLC goes in when the device has no folder of that name.
 */
final class SavePackages {
    private static final Pattern OURS = Pattern.compile("(HoDMod_|HoDEditor_|HoDMusic_|HoDGameMod_|HoDTitles_)([0-9]{1,9})");
    private static final Pattern NUMBER = Pattern.compile("package([0-9]{1,9})\\.dat", Pattern.CASE_INSENSITIVE);
    private static final String TITLES = "HoDTitles_";
    private static final String SHARED = "openhod-shared";   // (mod2check.SHARED_ID: like the titles made by the Mod Loader itself, and nothing a player added)

    /** The folders that go in. */
    final Set<String> in = new LinkedHashSet<>();
    /** One of them is a DLC. */
    boolean dlc;

    private final Set<Integer> numbers = new HashSet<>();
    private final Set<Integer> chapters = new HashSet<>();
    private final Set<String> uuids = new HashSet<>();
    private final List<String> same = new ArrayList<>();
    private final List<String> taken = new ArrayList<>();
    private final List<String> damaged = new ArrayList<>();

    /** One folder of packages. */
    private static final class One {
        final File folder;
        final String kind;       // ("": not one of ours, so a DLC)
        int number;
        int chapter;
        String uuid = "";
        String title;
        boolean shared;
        boolean whole = true;

        One(File folder) {
            this.folder = folder;
            title = folder.getName();
            Matcher name = OURS.matcher(title);
            kind = name.matches() ? name.group(1) : "";
            if (kind.isEmpty()) {
                String[] files = new File(folder, "000info").list();
                Arrays.sort(files == null ? files = new String[0] : files);
                for (String file : files) {
                    Matcher info = NUMBER.matcher(file);
                    if (number == 0 && info.matches()) {
                        number = Integer.parseInt(info.group(1));
                    }
                }
                return;
            }
            number = Integer.parseInt(name.group(2));
            boolean editor = kind.equals("HoDEditor_");
            try {
                Object read = Json.read(new String(Files.readAllBytes(new File(folder, editor ? "editor_project.json" : "mod.json").toPath()), StandardCharsets.UTF_8));
                if (!(read instanceof Map)) {
                    throw new IOException("no description");
                }
                Map<?, ?> all = (Map<?, ?>) read;
                Object uuid = all.get("uuid"), title = all.get("title"), chapter = all.get("installed_chapter");
                this.uuid = uuid instanceof String ? ((String) uuid).toLowerCase(Locale.ROOT) : "";
                if (title instanceof String && !((String) title).trim().isEmpty()) {
                    this.title = ((String) title).trim().replaceAll("\\s+", " ");
                }
                shared = kind.equals(TITLES) || SHARED.equals(all.get("hodmod"));
                this.chapter = !editor && chapter instanceof Number ? ((Number) chapter).intValue() : 0;
            } catch (IOException | RuntimeException e) {
                whole = editor;
            }
            if (chapter == 0 && (editor || kind.equals("HoDMod_"))) {
                File stage = new File(folder, String.format(Locale.ROOT, "data/stage/stage%02d_def.dat", number));
                try (DataInputStream data = new DataInputStream(new FileInputStream(stage))) {
                    data.readFully(new byte[0x20]);
                    chapter = data.readInt();
                } catch (IOException e) {   // (without its stage: the start says so)
                    chapter = 0;
                }
            }
        }
    }

    /** Two folders with packages in them: the device's, and the zip's. */
    SavePackages(File here, File from) {
        for (One one : all(here)) {
            take(one);
        }
        for (One one : all(from)) {
            File there = new File(here, one.folder.getName());
            if (one.kind.isEmpty()) {
                if (!there.exists()) {
                    in.add(one.folder.getName());
                    dlc = true;
                    take(one);
                }
            } else if (one.shared) {
                if (!there.exists() && !numbers.contains(one.number) && !kind(here, one.kind)) {
                    in.add(one.folder.getName());
                    take(one);
                }
            } else if (!one.whole) {
                damaged.add(one.title);
            } else if (!one.uuid.isEmpty() && uuids.contains(one.uuid)) {
                if (!there.exists() || !new One(there).uuid.equals(one.uuid)) {   // (else the very same place: nobody misses it)
                    same.add(one.title);
                }
            } else if (there.exists() || numbers.contains(one.number) || one.chapter > 0 && chapters.contains(one.chapter)) {
                One other = there.exists() ? new One(there) : one;
                if (other == one || !one.uuid.isEmpty() || !other.uuid.isEmpty() || !other.title.equals(one.title)) {
                    taken.add(one.title);
                }
            } else {
                in.add(one.folder.getName());
                take(one);
            }
        }
    }

    private void take(One one) {
        numbers.add(one.number);
        if (one.chapter > 0) {
            chapters.add(one.chapter);
        }
        if (!one.uuid.isEmpty()) {
            uuids.add(one.uuid);
        }
    }

    private static boolean kind(File top, String kind) {
        String[] names = top.list((dir, name) -> name.startsWith(kind));
        return names != null && names.length > 0;
    }

    /** The DLC first (they always go in), then the levels, what the PC's Level Editor left last of these, then the rest. */
    private static List<One> all(File top) {
        List<One> out = new ArrayList<>();
        File[] folders = top.listFiles(File::isDirectory);
        Arrays.sort(folders == null ? folders = new File[0] : folders);
        for (File folder : folders) {
            if (!folder.getName().endsWith(".old") && !folder.getName().startsWith("hodmod_")) {   // (left by an install that broke off: none to the Mod Loader)
                out.add(new One(folder));
            }
        }
        List<String> order = Arrays.asList("", "HoDMod_", "HoDEditor_", "HoDMusic_", "HoDGameMod_", TITLES);
        Collections.sort(out, (a, b) -> Integer.compare(order.indexOf(a.kind), order.indexOf(b.kind)));
        return out;
    }

    /** What stayed out, for the player; "" when nothing did. */
    String told() {
        StringBuilder out = new StringBuilder();
        if (!taken.isEmpty()) {
            out.append("Not brought in, because something on this device has the same number: ").append(String.join(", ", taken)).append(". Add them under Mods.");
        }
        if (!damaged.isEmpty()) {
            out.append(out.length() > 0 ? " " : "").append("Not brought in, because they are damaged in the zip: ").append(String.join(", ", damaged)).append(". Add them under Mods.");
        }
        if (!same.isEmpty()) {
            out.append(out.length() > 0 ? " " : "").append("Not brought in, because this device has them already: ").append(String.join(", ", same)).append('.');
        }
        return out.toString();
    }
}
