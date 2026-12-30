package dev.openhod.app;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/**
 * The mods installed on this device: which are on, and their order (top first). Files and format are the PC Mod
 * Loader's (tools/modloader/hodmods.py): modloader/hodmods/*.hodmod, and modloader/hodmods.json with
 * {mod id: {"enabled", "options", "order"}}. What the page doesn't know in that file stays in it.
 * This class only keeps the player's choices. Checking a mod against the game and handing it to the game at a start
 * is the installer's work (ANDROID_PLAN.md section 4).
 */
final class ModList {
    private static final int LARGEST = 16 << 20;   // (a manifest; the largest today is far below 1 MB)

    /** Something the player can choose in a mod. */
    static final class Option {
        String id;
        String label;
        final List<String> values = new ArrayList<>();
        final List<String> names = new ArrayList<>();
        int standard;              // (places in values)
        int chosen;
        boolean keyboard;          // it chooses a key: here the KEYS button on the screen presses it
    }

    static final class Mod {
        String id;
        String uuid;
        String title;
        String summary;
        int version;
        boolean on;
        boolean ours;              // it comes with the app and can't be removed
        String problem;            // why it can't be turned on here, or null
        String game;               // the player's own game whose copy its files are still to be made from, or ""
        String source;             // what the mod calls that game (phone_games.py)
        boolean gameHere;          // that copy is kept in this app already
        boolean gameRequired;      // without its files the mod can't be on
        String gameText = "";      // what is said of it, or "" for the page's own words
        final List<Option> options = new ArrayList<>();
        private long order;
        private Map<?, ?> manifest = Collections.emptyMap();

        boolean lacksGame() {
            return !game.isEmpty() && gameRequired;
        }
    }

    private final File app;
    private final File folder;
    private final File state;
    private final Map<?, ?> problems;
    private final Map<?, ?> options;
    private final Map<?, ?> games;
    private Map<String, Object> saved = new LinkedHashMap<>();
    final List<Mod> mods = new ArrayList<>();
    /** The titles of the mods here that are part of OpenHoD now: in no list, whatever was stored about them. */
    final List<String> partOfGame = new ArrayList<>();
    /** Their uuids and ids (phone.py writes them, hodlib/builtinmods.py). A mod that needs one has it. */
    private final List<?> builtIn;

    /** There while the player's choices and what was last prepared for the game differ; phone.py's prepare takes it away. */
    static File changed(File app) {
        return new File(app, "modloader/changed");
    }

    static void markChanged(File app) throws IOException {
        TomlFile.write(changed(app), "1\n");
    }

    /** ours: the folder of the mods that come with the app (LoaderService unpacks it), null when there is none. */
    ModList(File app, File ours) throws IOException {
        this.app = app;
        folder = new File(app, "modloader/hodmods");
        state = new File(app, "modloader/hodmods.json");
        problems = map(told(app, "problems.json"));
        options = map(told(app, "options.json"));
        games = map(told(app, "own_games.json"));
        builtIn = list(told(app, "built_in.json"));
        if (state.isFile()) {
            Object all = Json.read(new String(Files.readAllBytes(state.toPath()), StandardCharsets.UTF_8));
            if (!(all instanceof Map)) {
                throw new IOException("the list of mods (hodmods.json) is damaged");
            }
            saved = cast(all);
        }
        List<File> files = new ArrayList<>(files(folder));
        int added = files.size();
        files.addAll(files(ours));
        Map<String, Mod> ids = new HashMap<>();
        for (File file : files) {
            Mod mod = read(file);
            if (isPartOfGame(mod.id, mod.uuid)) {
                if (!partOfGame.contains(mod.title)) {
                    partOfGame.add(mod.title);
                }
                continue;
            }
            mod.ours = files.indexOf(file) >= added;
            if (mod.ours) {   // (as hodmods.Mods.layout: an added file is used in its place only as a newer version of it)
                Mod added2 = ids.get(mod.id);
                if (added2 != null && added2.uuid.equals(mod.uuid) && added2.version > mod.version) {
                    continue;
                }
                if (added2 != null) {
                    mods.remove(added2);
                    ids.values().remove(added2);
                    ids.values().remove(added2);   // (it is there by its id and by its uuid)
                }
            }
            Mod twin = ids.get(mod.id);
            if (twin == null) {
                twin = mod.uuid.isEmpty() ? null : ids.get(mod.uuid);
            }
            if (twin != null) {
                mod.problem = "Another file here is the same mod (" + twin.title + ").";
                mod.on = false;
                mod.id = null;   // (its state and its options belong to the other one)
                mod.game = "";
                mod.gameText = "";
                mod.options.clear();
                mod.order = Long.MAX_VALUE;
            } else {
                ids.put(mod.id, mod);
                if (!mod.uuid.isEmpty()) {
                    ids.put(mod.uuid, mod);
                }
            }
            mods.add(mod);
        }
        mods.sort((a, b) -> Long.compare(a.order, b.order));   // (stable: mods without a place stay by file name)
    }

    /** Whether a mod is part of OpenHoD: by its uuid, by its id only when it has none (as hodlib/builtinmods.py is_built_in). */
    boolean isPartOfGame(String id, String uuid) {
        return builtIn.contains(uuid.isEmpty() ? id : uuid.toLowerCase(java.util.Locale.ROOT));
    }

    private static List<File> files(File folder) {
        File[] found = folder == null ? null
                : folder.listFiles((dir, name) -> name.toLowerCase(java.util.Locale.ROOT).endsWith(".hodmod"));
        if (found == null) {
            return Collections.emptyList();
        }
        Arrays.sort(found);
        return Arrays.asList(found);
    }

    private Mod read(File file) {
        Mod mod = new Mod();
        mod.id = file.getName().replaceAll("(?i)\\.hodmod$", "").toLowerCase(java.util.Locale.ROOT);
        mod.title = file.getName();
        mod.uuid = "";
        mod.summary = "";
        mod.game = "";
        try (ZipFile zip = new ZipFile(file)) {
            ZipEntry entry = zip.getEntry("hodmod.json");
            if (entry == null) {
                throw new IOException("no hodmod.json inside");
            }
            Object value;
            try (InputStream in = zip.getInputStream(entry)) {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] buffer = new byte[1 << 14];
                for (int n; (n = in.read(buffer)) > 0; ) {
                    out.write(buffer, 0, n);
                    if (out.size() > LARGEST) {
                        throw new IOException("its hodmod.json is too large");
                    }
                }
                value = Json.read(new String(out.toByteArray(), StandardCharsets.UTF_8));
            }
            Map<?, ?> m = map(value);
            if (!(m.get("id") instanceof String)) {
                throw new IOException("it names no id");
            }
            mod.manifest = m;
            mod.id = (String) m.get("id");
            mod.title = text(m.get("title"), mod.id);
            mod.summary = text(m.get("summary"), "");
            mod.uuid = text(m.get("uuid"), "").toLowerCase(java.util.Locale.ROOT);
            mod.version = number(m.get("version"), 0);
            String why = text(problems.get(mod.id), "");
            if (!why.isEmpty()) {
                mod.problem = why;
            }
            Map<?, ?> asked = map(games.get(mod.id));
            mod.game = text(asked.get("name"), "");
            mod.source = text(asked.get("source"), "");
            mod.gameHere = Boolean.TRUE.equals(asked.get("here"));
            mod.gameRequired = Boolean.TRUE.equals(asked.get("required"));
            mod.gameText = text(asked.get("text"), "");
        } catch (IOException | RuntimeException e) {
            mod.problem = "This file can't be read: " + e.getMessage();
        }
        Map<?, ?> s = map(saved.get(mod.id));
        mod.on = Boolean.TRUE.equals(s.get("enabled"));
        int order = number(s.get("order"), -1);
        mod.order = order < 0 ? Long.MAX_VALUE - 1 : order;
        for (Object one : list(options.get(mod.id))) {
            Option option = option(map(one), map(s.get("options")));
            if (option != null) {
                mod.options.add(option);
            }
        }
        return mod;
    }

    /** An option as the Mod Loader describes it, with the player's choice: a value it doesn't have counts as the default, as on the PC. */
    private static Option option(Map<?, ?> from, Map<?, ?> chosen) {
        Option o = new Option();
        o.id = text(from.get("id"), "");
        o.label = text(from.get("label"), o.id);
        for (Object c : list(from.get("choices"))) {
            Object value = map(c).get("value");
            if (value instanceof String) {
                o.values.add((String) value);
                o.names.add(text(map(c).get("label"), (String) value));
            }
        }
        o.standard = o.values.indexOf(from.get("default"));
        if (o.id.isEmpty() || o.standard < 0) {
            return null;
        }
        int at = o.values.indexOf(chosen.get(o.id));
        o.chosen = at < 0 ? o.standard : at;
        o.keyboard = Boolean.TRUE.equals(from.get("keyboard"));
        return o;
    }

    /**
     * What the Mod Loader last found out about the mods (phone.py writes it), {mod id: ...}: problems.json why one can never run on
     * this device, own_games.json which of the player's own games it still needs, options.json what the player can choose in it; and built_in.json, a list: the mods that are part of the game.
     */
    private static Object told(File app, String file) {
        try {
            return Json.read(new String(Files.readAllBytes(new File(app, "modloader/" + file).toPath()), StandardCharsets.UTF_8));
        } catch (IOException | RuntimeException e) {   // (none yet: the start refuses such a mod too, with the same words)
            return null;
        }
    }

    /** Why the mod can't be turned on beside the ones that are on, or null. */
    String refusal(Mod mod) {
        if (mod.problem != null) {
            return mod.problem;
        }
        if (mod.lacksGame()) {
            return mod.gameHere ? "Its files are still to be made from your copy of " + mod.game + "."
                    : "It needs your own copy of " + mod.game + ": what it takes from it is made on this device.";
        }
        for (Object d : list(mod.manifest.get("depends"))) {
            Map<?, ?> need = map(d);
            if (isPartOfGame(null, text(need.get("uuid"), ""))) {
                continue;
            }
            Mod other = byUuid(need.get("uuid"));
            boolean there = other != null && other.on;
            if (!there && !Boolean.TRUE.equals(need.get("optional"))) {
                return "It needs " + name(need, other) + (other == null ? ", which isn't installed." : ": turn that on first.");
            }
            if (there && (other.version < number(need.get("min_version"), 0)
                    || other.version > number(need.get("max_version"), Integer.MAX_VALUE))) {
                return "It doesn't work with the version of " + other.title + " that is installed.";
            }
        }
        for (Mod other : mods) {
            if (other != mod && other.on && (clash(mod, other) || clash(other, mod))) {
                return "It can't be on together with " + other.title + ".";
            }
        }
        return null;
    }

    private static boolean clash(Mod a, Mod b) {
        for (Object c : list(a.manifest.get("conflicts_with"))) {
            if (!b.uuid.isEmpty() && b.uuid.equalsIgnoreCase(text(map(c).get("uuid"), ""))) {
                return true;
            }
        }
        for (Object t : list(a.manifest.get("touches"))) {
            if (list(b.manifest.get("touches")).contains(t)) {
                return true;
            }
        }
        return false;
    }

    /** Turns a mod on or off. Mods that need one that goes off go off with it; gives their titles. */
    List<String> turn(Mod mod, boolean on) throws IOException {
        List<String> also = new ArrayList<>();
        if (on) {
            String why = refusal(mod);
            if (why != null) {
                throw new IOException(why);
            }
        }
        mod.on = on;
        if (!on) {
            for (boolean again = true; again; ) {
                again = false;
                for (Mod m : mods) {
                    if (m.on && needsOneThatIsOff(m)) {
                        m.on = false;
                        also.add(m.title);
                        again = true;
                    }
                }
            }
        }
        save();
        return also;
    }

    private boolean needsOneThatIsOff(Mod mod) {
        for (Object d : list(mod.manifest.get("depends"))) {
            Mod other = byUuid(map(d).get("uuid"));
            if (!Boolean.TRUE.equals(map(d).get("optional")) && other != null && !other.on) {
                return true;
            }
        }
        return false;
    }

    /** Moves a mod one place up (-1) or down (1). */
    void move(Mod mod, int by) throws IOException {
        int from = mods.indexOf(mod);
        int to = from + by;
        if (from >= 0 && to >= 0 && to < mods.size() && mod.id != null && mods.get(to).id != null) {
            Collections.swap(mods, from, to);
            save();
        }
    }

    private void save() throws IOException {
        int place = 0;
        for (Mod mod : mods) {
            if (mod.id == null) {
                continue;
            }
            Map<String, Object> s = saved.get(mod.id) instanceof Map ? cast(saved.get(mod.id)) : new LinkedHashMap<>();
            s.put("enabled", mod.on);
            s.put("order", new BigDecimal(place++));
            saved.put(mod.id, s);
        }
        markChanged(app);   // (first: a choice that is kept without it would never reach the game)
        TomlFile.write(state, Json.write(saved));
    }

    Mod byId(String id) {
        for (Mod m : mods) {
            if (m.id != null && m.id.equals(id)) {
                return m;
            }
        }
        return null;
    }

    /** A key of a keyboard that mods listen to: as scripts call it, as the player reads it, and what it does. */
    static final class Key {
        final String key;
        final String name;
        String what;

        private Key(String key, String name, String what) {
            this.key = key;
            this.name = name;
            this.what = what;
        }
    }

    /**
     * The keys of the mods in started (their ids), as the player has set them in their options, for the KEYS button on the screen. One
     * that several listen to is there once, with all it does.
     */
    List<Key> keys(List<String> started) {
        Map<String, Key> all = new LinkedHashMap<>();
        for (Mod mod : mods) {
            for (Option o : started.contains(mod.id) ? mod.options : Collections.<Option>emptyList()) {
                String key = o.keyboard ? o.values.get(o.chosen) : "";
                if (key.isEmpty() || key.equals("off")) {
                    continue;
                }
                // ("Key: hitboxes", "AI view (rooms, targets)": what a small button has room for)
                String what = o.label.replaceFirst("(?i)^keys?\\s*:\\s*", "").replaceFirst("\\s*\\([^()]*\\)$", "");
                Key there = all.get(key);
                if (there == null) {
                    all.put(key, new Key(key, o.names.get(o.chosen), what));
                } else {
                    there.what += ", " + what;
                }
            }
        }
        return new ArrayList<>(all.values());
    }

    /** Takes the option's choice number index. */
    void choose(Mod mod, Option option, int index) throws IOException {
        chosen(mod).put(option.id, option.values.get(index));
        option.chosen = index;
        save();
    }

    /** Every option of the mod back to its default: a choice that isn't there is one. What the page doesn't know stays. */
    void defaults(Mod mod) throws IOException {
        for (Option option : mod.options) {
            chosen(mod).remove(option.id);
            option.chosen = option.standard;
        }
        save();
    }

    /** The mod's "options" in hodmods.json. */
    private Map<String, Object> chosen(Mod mod) {
        Map<String, Object> s = saved.get(mod.id) instanceof Map ? cast(saved.get(mod.id)) : new LinkedHashMap<>();
        Map<String, Object> all = s.get("options") instanceof Map ? cast(s.get("options")) : new LinkedHashMap<>();
        s.put("options", all);
        saved.put(mod.id, s);
        return all;
    }

    private Mod byUuid(Object uuid) {
        for (Mod m : mods) {
            if (m.id != null && !m.uuid.isEmpty() && uuid instanceof String && m.uuid.equalsIgnoreCase((String) uuid)) {
                return m;
            }
        }
        return null;
    }

    private static String name(Map<?, ?> link, Mod other) {
        return other != null ? other.title : text(link.get("name"), "another mod");
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> cast(Object map) {
        return (Map<String, Object>) map;
    }

    private static Map<?, ?> map(Object v) {
        return v instanceof Map ? (Map<?, ?>) v : Collections.emptyMap();
    }

    private static List<?> list(Object v) {
        return v instanceof List ? (List<?>) v : Collections.emptyList();
    }

    private static String text(Object v, String otherwise) {
        return v instanceof String && !((String) v).isEmpty() ? (String) v : otherwise;
    }

    private static int number(Object v, int otherwise) {
        return v instanceof BigDecimal ? ((BigDecimal) v).intValue() : otherwise;
    }
}
