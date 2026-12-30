package dev.openhod.app;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * The chapters and music packs on this device, as the Mod Loader last wrote them down for this screen
 * (tools/modloader/phone_content.py, content.json), and what each kind of .hod* file is to a phone.
 */
final class ContentList {
    static final class Entry {
        String id;
        String title;
        String author;
        int chapter;          // (0: not in the game, or a music pack)
        int tracks;
        boolean on;
        String problem;
        boolean editor;       // (with unlisted: a level that a PC's Level Editor put into the game)
        boolean unlisted;     // it came in with a save zip: in the game, but its file isn't here
        boolean here;         // (that copy is kept in this app already)
        String rom;           // the player's own copy its music or its enemies have to be made from first, or ""
        private List<?> needs = Collections.emptyList();
    }

    /** A copy of the player's own game, kept in this app for the enemies of chapters. */
    static final class Rom {
        String game;
        String name;
        long bytes;
    }

    final List<Rom> roms = new ArrayList<>();
    final List<Entry> chapters = new ArrayList<>();
    final List<Entry> music = new ArrayList<>();

    /** What is going on in the Mod Loader while it adds files or makes music, and the file that stops it. */
    static File progress(File app) {
        return new File(app, "modloader/progress.json");
    }

    static File stop(File app) {
        return new File(app, "modloader/stop");
    }

    ContentList(File app) throws IOException {
        File file = new File(app, "modloader/content.json");
        if (!file.isFile()) {
            return;   // (nothing was added yet)
        }
        Map<?, ?> all = map(Json.read(new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8)));
        read(all.get("chapters"), chapters);
        read(all.get("music"), music);
        for (Object o : list(all.get("roms"))) {
            Rom rom = new Rom();
            rom.game = text(map(o).get("game"));
            rom.name = text(map(o).get("name"));
            rom.bytes = number(map(o).get("bytes"));
            if (!rom.game.isEmpty()) {
                roms.add(rom);
            }
        }
    }

    private static void read(Object from, List<Entry> to) {
        for (Object o : list(from)) {
            Map<?, ?> m = map(o);
            Entry e = new Entry();
            e.id = text(m.get("id"));
            e.title = text(m.get("title"));
            e.author = text(m.get("author"));
            e.chapter = number(m.get("chapter"));
            e.tracks = number(m.get("tracks"));
            e.on = Boolean.TRUE.equals(m.get("on"));
            e.editor = Boolean.TRUE.equals(m.get("editor"));
            e.unlisted = Boolean.TRUE.equals(m.get("unlisted"));
            e.problem = text(m.get("problem"));
            e.rom = text(m.get("rom"));
            e.here = Boolean.TRUE.equals(m.get("here"));
            e.needs = list(m.get("needs"));
            if (!e.id.isEmpty()) {
                to.add(e);
            }
        }
    }

    /** The mods a chapter needs that aren't on now, or null when it has all: the game doesn't start without them. */
    static String missing(Entry chapter, ModList mods) {
        List<String> off = new ArrayList<>();
        for (Object o : chapter.needs) {
            Map<?, ?> need = map(o);
            boolean on = mods.isPartOfGame(text(need.get("id")), text(need.get("uuid")));   // (a list written before it was)
            for (ModList.Mod mod : mods.mods) {
                on |= mod.on && mod.id != null && (mod.id.equals(text(need.get("id")))
                        || !mod.uuid.isEmpty() && mod.uuid.equalsIgnoreCase(text(need.get("uuid"))));
            }
            if (!on) {
                off.add(text(need.get("title")));
            }
        }
        return off.isEmpty() ? null
                : "It needs " + String.join(" and ", off) + ": turn " + (off.size() == 1 ? "it" : "them") + " on under Mods.";
    }

    /** What the Mod Loader has to say besides (a mod left out, no copy of the saves): each on a line of its own, or "". */
    static String notes(Map<?, ?> answer) {
        List<String> out = new ArrayList<>();
        for (Object o : list(answer.get("notes"))) {
            String one = text(o).trim();
            if (!one.isEmpty()) {
                one = Character.toUpperCase(one.charAt(0)) + one.substring(1);
                one = one.matches("(?s).*[.!?:)\"]$") ? one : one + ".";
                if (!out.contains(one)) {
                    out.add(one);
                }
            }
        }
        return String.join("\n", out);
    }

    /** How far the Mod Loader is, or null when it doesn't say. */
    static String progressText(File app) {
        try {
            Map<?, ?> m = map(Json.read(new String(Files.readAllBytes(progress(app).toPath()), StandardCharsets.UTF_8)));
            int whole = number(m.get("whole"));
            return whole < 1 ? null : Math.min(number(m.get("done")) + 1, whole) + " of " + whole + ": " + text(m.get("what"));
        } catch (IOException | RuntimeException e) {   // (not there, or just being replaced)
            return null;
        }
    }

    /** The part of the work that is done, 0 to 1, or -1 when it doesn't say: whole steps, and what is done of the one it is at. */
    static double progressShare(File app) {
        try {
            Map<?, ?> m = map(Json.read(new String(Files.readAllBytes(progress(app).toPath()), StandardCharsets.UTF_8)));
            int whole = number(m.get("whole"));
            int parts = number(m.get("parts"));
            double inside = parts < 1 ? 0 : Math.min(1, Math.max(0, number(m.get("part")) / (double) parts));
            return whole < 1 ? -1 : Math.min(1, Math.max(0, (number(m.get("done")) + inside) / whole));
        } catch (IOException | RuntimeException e) {
            return -1;
        }
    }

    /** Whether a file of this name belongs to the tools at all. */
    static boolean ours(String name) {
        String low = name.toLowerCase(Locale.ROOT);
        return low.matches(".*\\.hod[a-z]+") || low.endsWith(".hodlevel.zip");
    }

    /** Why a kind of file has nothing to play on a phone, or null for one that can be added (phone_content.NOT_HERE). */
    static String notHere(String name) {
        String low = name.toLowerCase(Locale.ROOT);
        if (low.endsWith(".hodmod") || low.endsWith(".hodchapter") || low.endsWith(".hodmusic") || low.endsWith(".hodlist") || low.endsWith(".hodprofile")) {
            return null;
        }
        if (low.endsWith(".hodenemy")) {
            return "an enemy for the Enemy Maker on a PC. Here an enemy comes with the chapter that uses it.";
        }
        if (low.endsWith(".hodlevel.zip")) {
            return "a level to edit on a PC. Ask its author for the .hodchapter, which is the one to play.";
        }
        if (low.endsWith(".hodsave")) {
            return "a save from a PC's Mod Loader. Bring saves in takes the zip that HoD Tools makes for a phone.";
        }
        return "not a kind of file this app knows.";
    }

    private static Map<?, ?> map(Object v) {
        return v instanceof Map ? (Map<?, ?>) v : Collections.emptyMap();
    }

    private static List<?> list(Object v) {
        return v instanceof List ? (List<?>) v : Collections.emptyList();
    }

    private static String text(Object v) {
        return v instanceof String ? (String) v : "";
    }

    private static int number(Object v) {
        return v instanceof java.math.BigDecimal ? ((java.math.BigDecimal) v).intValue() : 0;
    }
}
