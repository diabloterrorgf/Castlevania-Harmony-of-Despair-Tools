package dev.openhod.app;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** What the save holds that can be cleared, as the Mod Loader told it (tools/modloader/phone_saves.py), and what the player ticked. */
final class SaveRecords {
    static final class Item {
        String key;
        String label;
        String detail;
        boolean empty;
        List<String> change = new ArrayList<>();
        List<String> cleared = new ArrayList<>();
    }

    static final class Group {
        String id;
        String title;
        String about;
        String unknown;      // why an empty group may have something all the same, or ""
        boolean base;        // the game's own chapters, not a mod's
        boolean uncleared;   // whether its chapters can also be marked as not cleared
        final List<Item> items = new ArrayList<>();
    }

    final List<Group> groups = new ArrayList<>();
    final Set<String> ticked = new LinkedHashSet<>();
    final Set<String> uncleared = new LinkedHashSet<>();

    SaveRecords(Map<?, ?> answer) {
        for (Object g : list(answer.get("groups"))) {
            Map<?, ?> m = g instanceof Map ? (Map<?, ?>) g : Collections.emptyMap();
            Group group = new Group();
            group.id = text(m.get("id"));
            group.title = text(m.get("title"));
            group.about = text(m.get("about"));
            group.unknown = text(m.get("unknown"));
            group.base = Boolean.TRUE.equals(m.get("base"));
            group.uncleared = Boolean.TRUE.equals(m.get("uncleared"));
            for (Object i : list(m.get("items"))) {
                Map<?, ?> n = i instanceof Map ? (Map<?, ?>) i : Collections.emptyMap();
                Item item = new Item();
                item.key = text(n.get("key"));
                item.label = text(n.get("label"));
                item.detail = text(n.get("detail"));
                item.empty = Boolean.TRUE.equals(n.get("empty"));
                for (Object o : list(n.get("change"))) {
                    item.change.add(text(o));
                }
                for (Object o : list(n.get("cleared"))) {
                    item.cleared.add(text(o));
                }
                group.items.add(item);
            }
            groups.add(group);
        }
        groups.sort((a, b) -> Boolean.compare(a.base, b.base));   // (the mods' first)
    }

    /** What the ticks change, a line each. */
    List<String> lines() {
        List<String> out = new ArrayList<>();
        for (Group g : groups) {
            for (Item i : g.items) {
                if (!ticked.contains(i.key)) {
                    continue;
                }
                for (String c : i.change) {
                    out.add(g.title + ": " + c);
                }
                if (uncleared.contains(g.id) && !i.cleared.isEmpty()) {
                    out.add(g.title + ": chapter " + i.label + " marked not cleared (" + String.join(", ", i.cleared) + ")");
                }
            }
        }
        return out;
    }

    /** The question to the Mod Loader. */
    String asked() {
        Map<String, Object> marks = new LinkedHashMap<>();
        for (String g : uncleared) {
            marks.put(g, true);
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("keys", new ArrayList<Object>(ticked));
        out.put("uncleared", marks);
        return Json.write(out);
    }

    private static List<?> list(Object v) {
        return v instanceof List ? (List<?>) v : Collections.emptyList();
    }

    private static String text(Object v) {
        return v instanceof String ? (String) v : "";
    }
}
