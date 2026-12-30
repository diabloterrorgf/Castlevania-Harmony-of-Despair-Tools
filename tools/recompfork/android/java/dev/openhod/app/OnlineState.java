package dev.openhod.app;

import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * What the running game says about its online room, line by line as the PC's Mod Loader reads it (docs/research/F7_ONLINE.md
 * section 9, item 3), and what the player should read of it. No Android classes here: test_android_settings.py runs it on the PC.
 */
final class OnlineState {
    /** The game's options for the next start, once: OnlineActivity sets them, GameActivity takes them. */
    private static List<String> next;

    static synchronized void next(List<String> args) {
        next = args;
    }

    static synchronized boolean waits() {
        return next != null;
    }

    static synchronized List<String> take() {
        List<String> args = next;
        next = null;
        return args;
    }

    private static final String MATCH = "Close the game, open the icon \"OpenHoD Settings\" and there Play online: it can set your game mods like the host's.";
    /** Host: what others join with, a room code or a direct code; empty until the game has it, and for who joins. */
    String join = "";
    private boolean coded;
    /** Everybody in the room, this player too. */
    List<String> players = new ArrayList<>();
    /** The game is out of the room, or never got in. */
    boolean failed;
    private boolean in;
    private String error = "";
    private String mods;
    private String said = "";
    /** Why the game is out of the room, once it was said; empty while it isn't out. */
    private String told = "";

    /** Takes a line of the game's. Returns what to show now, or null. */
    String line(String line) {
        Object read;
        try {
            read = Json.read(line);
        } catch (IOException e) {
            return null;
        }
        if (!(read instanceof Map)) {
            return null;
        }
        Map<?, ?> all = (Map<?, ?>) read;
        if (all.get("online") instanceof Map) {
            return once(online((Map<?, ?>) all.get("online")));
        }
        if (all.get("mods_differ") instanceof String) {
            mods = (String) all.get("mods_differ");
            return once(MATCH);
        }
        if (all.get("refused") instanceof String) {
            return once("Not let in: " + all.get("refused"));
        }
        if (all.get("notice") instanceof String && !(failed && sameNews((String) all.get("notice"), told))) {
            return once((String) all.get("notice"));
        }
        return null;
    }

    private String online(Map<?, ?> now) {
        String state = text(now.get("state"));
        List<String> names = new ArrayList<>();
        String host = "";
        Object members = now.get("members");
        for (Object m : members instanceof List ? (List<?>) members : new ArrayList<>()) {
            if (m instanceof Map) {
                String name = text(((Map<?, ?>) m).get("name"));
                names.add(name);
                host = Boolean.TRUE.equals(((Map<?, ?>) m).get("host")) ? name : host;
            }
        }
        players = names;
        coded = text(now.get("mode")).startsWith("code-");
        join = text(now.get("mode")).equals("code-join") ? "" : text(now.get("join"));   // (a guest has its room's code, too)
        failed = state.equals("failed");
        if (failed) {
            String why = text(now.get("error"));
            error = why.isEmpty() ? error : why;
            in = false;
            if (why.isEmpty() || why.equals(told)) {   // (the state comes again whenever something else in it changes)
                return null;
            }
            told = why;
            return sameNews(said, why) ? null : why;
        }
        told = "";
        boolean first = !in && state.equals("in") && join.isEmpty();
        in = state.equals("in");
        return first ? "You are in " + (host.isEmpty() ? "the room" : "the room of " + host) + "." : null;
    }

    private static String text(Object value) {
        return value instanceof String ? (String) value : "";
    }

    /** The game tells a refusal twice, as its state and as a notice. */
    private String once(String text) {
        if (text == null || text.isEmpty() || text.equals(said)) {
            return null;
        }
        said = text;
        return text;
    }

    /** A notice that says nothing beyond the reason: "Lost the link to the host." after "the link to the host was lost". */
    private static boolean sameNews(String notice, String reason) {
        return !reason.isEmpty() && words(reason).containsAll(words(notice));
    }

    private static java.util.Set<String> words(String text) {
        return new java.util.HashSet<>(java.util.Arrays.asList(
                text.toLowerCase(java.util.Locale.ROOT).replaceAll("[^\\p{L}\\p{N}]+", " ").trim().split(" ")));
    }

    /** A room nobody has joined yet: what the host has to send to the others. Else null. */
    String invite() {
        return join.isEmpty() || failed || players.size() > 1 ? null
                : coded ? "Your room is open. Tap here to send the others the room code."   // (not shown over the game: somebody may watch the screen)
                : "Your room is open. The others join with this direct code (tap to send it):\n" + join;
    }

    /** One line for the notice. */
    String summary() {
        if (failed) {
            return error.isEmpty() ? "Not in a room." : error;
        }
        return players.size() > 1 ? players.size() + " players: " + String.join(", ", players) : !join.isEmpty()
                ? "Nobody has joined yet. Tap Send to send the others your " + (coded ? "room" : "direct") + " code." : "Joining...";
    }

    /** modloader/online_last.json, which the page and phone_online.py read; null when there is nothing to tell afterwards. */
    String kept() {
        if (error.isEmpty() && mods == null) {
            return null;
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("text", error);
        if (mods != null) {
            out.put("mods", mods);
        }
        return Json.write(out);
    }
}
