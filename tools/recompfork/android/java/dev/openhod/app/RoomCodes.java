package dev.openhod.app;

import java.util.Map;

/** What the page Play online says about what a host sent, and about room codes (rooms over Cloudflare). Plain Java, tested on a PC. */
final class RoomCodes {
    private RoomCodes() {
    }

    /** Which of the three was typed (forkonline.py kind_of): "code", "steam", "ip", or "" for none of them. */
    static String kindOf(String typed) {
        String text = typed.replaceAll("\\s", "");
        if (text.matches(".*[#:.].*")) {
            return "ip";
        }
        if (text.matches("[0-9]{15,20}")) {
            return "steam";
        }
        return text.replaceAll("[-\u2010-\u2014]", "").matches("[0-9A-Za-z]{12}") ? "code" : "";
    }

    /** False when nothing can be done by room code at all: no room server yet, or a game without them. */
    static boolean usable(Map<?, ?> codes) {
        Object word = codes == null ? "too_old" : codes.get("word");
        return !"not_ready".equals(word) && !"too_old".equals(word);
    }

    /** What stands under the field: what was typed, and what it means for the player. */
    static String kindText(String typed, Map<?, ?> all) {
        if (typed.trim().isEmpty()) {
            return "";
        }
        boolean codes = usable(all);
        switch (kindOf(typed)) {
            case "code":
                return codes ? "A room code. No player sees another's IP." : ("not_ready".equals(all == null ? null : all.get("word")) ? "A room code. Room codes are not ready yet."
                        : "A room code, which this version of OpenHoD can't use: update the app first.");
            case "steam":
                return "A Steam room number. Phones can't join Steam rooms: ask the host for " + (codes ? "a room code." : "a direct code.");
            case "ip":
                return "A direct code. The host will see your IP.";
            default:
                return "This is neither a room code nor a direct code. Copy the whole code again.";
        }
    }

    /** Why room codes can't be used now, or "" when they can (roomcodes.py: word, until). */
    static String downText(Map<?, ?> codes) {
        Object word = codes == null ? null : codes.get("word"), until = codes == null ? null : codes.get("until");
        if (!(word instanceof String) || ((String) word).isEmpty()) {
            return "";
        }
        if (word.equals("not_ready")) {
            return "Room codes are not ready yet.";
        }
        if (word.equals("too_old")) {
            return "Room codes need a newer OpenHoD.";
        }
        long at = until instanceof Number ? ((Number) until).longValue() : 0;
        return word.equals("limit") && at > 0
                ? "Room codes don't work until " + (at - System.currentTimeMillis() / 1000 < 86400 ? java.text.DateFormat.getTimeInstance(java.text.DateFormat.SHORT)
                        : java.text.DateFormat.getDateInstance(java.text.DateFormat.LONG)).format(new java.util.Date(at * 1000)) + "."
                : "Room codes don't work right now.";
    }
}
