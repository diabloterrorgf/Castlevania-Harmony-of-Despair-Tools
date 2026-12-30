package dev.openhod.app;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** What the pages of ExtrasActivity say about the Mod Loader's answers (tools/modloader/phone_extras.py). No Android classes: tested on the PC. */
final class Extras {
    private Extras() {
    }

    static List<?> list(Object v) {
        return v instanceof List ? (List<?>) v : Collections.emptyList();
    }

    static Map<?, ?> map(Object v) {
        return v instanceof Map ? (Map<?, ?>) v : Collections.emptyMap();
    }

    static String text(Object v) {
        return v == null ? "" : String.valueOf(v);
    }

    static long number(Object v) {
        return v instanceof Number ? ((Number) v).longValue() : 0;
    }

    static boolean yes(Object v) {
        return Boolean.TRUE.equals(v);
    }

    static String size(long bytes) {
        return bytes <= 0 ? "" : bytes < 1 << 20 ? Math.max(1, bytes >> 10) + " KB" : String.format(Locale.ROOT, "%.1f MB", bytes / 1048576.0);
    }

    // ---------------------------------------------------------------- profiles
    /** The mods of a profile, a line each for those that can't be on. */
    static String profile(Map<?, ?> p) {
        List<String> here = new ArrayList<>();
        StringBuilder rest = new StringBuilder();
        for (Object o : list(p.get("mods"))) {
            Map<?, ?> m = map(o);
            if ("here".equals(m.get("state"))) {
                here.add(text(m.get("title")));
            } else {
                rest.append("\n").append(text(m.get("title"))).append(": ").append("missing".equals(m.get("state"))
                        ? "not on this device. Add the mod again, and the profile turns it on." : sentence(text(m.get("why"))));
            }
        }
        return (here.isEmpty() ? rest.length() == 0 ? "No mods." : "" : String.join(", ", here) + ".").concat(rest.toString()).trim();
    }

    private static String sentence(String words) {
        return words.isEmpty() ? "it can't be on here." : words.substring(0, 1).toUpperCase(Locale.ROOT) + words.substring(1) + (words.endsWith(".") ? "" : ".");
    }

    // ---------------------------------------------------------------- mods that change the same things
    static String overlaps(Map<?, ?> all) {
        int count = list(all.get("pairs")).size();
        long refused = number(all.get("refused"));
        return count == 0 ? "No two mods that are on, and no two music packs, change the same thing."
                : count + (count == 1 ? " pair" : " pairs") + " of mods change the same things"
                + (refused == 0 ? "." : ", and " + refused + " can't be on together.");
    }

    static String overlap(Map<?, ?> pair) {
        StringBuilder out = new StringBuilder(yes(pair.get("refused")) ? "The game doesn't start with both on: turn one off." : "");
        for (Object o : list(pair.get("items"))) {
            Map<?, ?> i = map(o);
            out.append(out.length() == 0 ? "" : "\n").append(text(i.get("label"))).append(": ").append(text(i.get("what"))).append("\nWho wins: ")
                    .append(i.get("winner") == null ? "not decided by the Mod Loader" : text(i.get("winner")));
        }
        return out.toString();
    }

    // ---------------------------------------------------------------- newer versions
    /** What stands under a mod: result is modupdates.py's, or null before a look. */
    static String update(Map<?, ?> mod, Map<?, ?> result) {
        String now = "Version " + text(mod.get("version")) + ".";
        if (!yes(mod.get("published"))) {
            return now + " It doesn't say where newer versions are.";
        }
        return result == null || result.isEmpty() ? now : now + " " + sentence(text(result.get("message")));
    }

    /** The button's words for an update that can be downloaded, or null. */
    static String download(Map<?, ?> mod, Map<?, ?> result) {
        Map<?, ?> asset = result == null ? Collections.emptyMap() : map(result.get("asset"));
        if (result == null || !"update".equals(result.get("state")) || asset.get("api") == null) {
            return null;
        }
        String size = size(number(asset.get("size")));
        return "Get " + text(result.get("latest")) + " of " + text(mod.get("title")) + (size.isEmpty() ? "" : " (" + size + ")");
    }

    // ---------------------------------------------------------------- the order of the characters
    /** The PC page's order (static/charorder.js): the stored ones first, also one that is not installed now, then the rest: {uuid, name, below}. */
    static List<String[]> order(Map<?, ?> all) {
        List<String[]> out = new ArrayList<>(), rest = new ArrayList<>();
        for (Object uuid : list(all.get("order"))) {
            out.add(new String[] {text(uuid), text(uuid), "Not installed"});
        }
        for (Object o : list(all.get("characters"))) {
            Map<?, ?> c = map(o);
            String[] row = {text(c.get("uuid")), text(c.get("name")), yes(c.get("official")) ? "" : "From a mod"};
            boolean stored = false;
            for (int i = 0; i < out.size(); i++) {
                if (out.get(i)[0].equals(row[0])) {
                    out.set(i, row);
                    stored = true;
                }
            }
            if (!stored) {
                rest.add(row);
            }
        }
        out.addAll(rest);
        return out;
    }

    // ---------------------------------------------------------------- music of chapters above 32
    static final String[][] SLOTS = {{"stage", "Stage"}, {"boss", "Boss"}, {"extra", "Extra"}};
    static final String OWN = "The level's own music";

    /** The names of the tracks to choose from, the level's own first; the cues beside them are cues(). */
    static List<String> tracks(Map<?, ?> all) {
        List<String> out = new ArrayList<>();
        out.add(OWN);
        for (Object o : list(all.get("tracks"))) {
            out.add(text(map(o).get("group")) + ": " + text(map(o).get("title")));
        }
        return out;
    }

    static List<String> cues(Map<?, ?> all) {
        List<String> out = new ArrayList<>();
        out.add("");
        for (Object o : list(all.get("tracks"))) {
            out.add(text(map(o).get("cue")));
        }
        return out;
    }

    static String picked(Map<?, ?> all, String cue) {
        int at = cues(all).indexOf(cue);
        return at < 0 ? cue + " (no such track now: the level's own music plays)" : tracks(all).get(at);
    }
}
