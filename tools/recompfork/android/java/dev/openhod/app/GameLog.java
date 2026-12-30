package dev.openhod.app;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * The game's newest logs and its last crash as one text that a player can share (FilesActivity.shareLogs), without what gives somebody
 * away: addresses, names in online play, players' numbers. The game leaves room codes, keys and addresses outside the own network out
 * by itself (privacy.h in the fork); what it leaves in is taken out here.
 */
final class GameLog {
    private static final int LOGS = 2;
    private static final int HEAD = 15000;        // (characters of a long log's beginning, and of its end)
    private static final int TAIL = 25000;
    private static final int CRASH = 12000;
    private static final int LOOK = 8;            // (logs in which a crash is looked for: nothing prunes them)
    private static final int START = 1 << 16;     // (bytes of a very long log's beginning, and of its end)
    private static final int END = 1 << 20;
    private static final Pattern CRASHED = Pattern.compile("==== \\S+ crash report, .*?(?:==== end of crash report ====|\\z)", Pattern.DOTALL);
    private static final String LINE = "(?m)^.*\\[online\\] ";
    /** Where the online part of the game writes a player's name. */
    private static final Pattern[] NAMES = {
        Pattern.compile(LINE + "started as \\S+ '(.+)' \\(game "),
        Pattern.compile(LINE + "(?:link to|traffic with) '(.+?)'[:,]"),
        Pattern.compile(LINE + "refused a joiner: (.{1,40}?): "),              // (they never became a member: no other line has the name)
        Pattern.compile(LINE + "\\s*[0-9A-Fa-f]{16} host '(.+)' at "),
        Pattern.compile(LINE + "R1 desync frame \\d+: Desync with (.{1,40}?): "),
        Pattern.compile(LINE + "skipping lobby \\S+ of '(.+?)': "),
        Pattern.compile(LINE + "chapters: the (?:Survival )?room of (.+?) plays "),
        Pattern.compile(LINE + "(?:chapters|ids|mods|palettes|next chapter): (?!(?:the|a|an|our|nothing|script|custom|characters|synced|member|this) )(.{1,40}?)"
                + "(?:'s (?:game|tables|chapter|chest)| sent (?:its|our)| asks for | hasn't got | has no UUID| can't go )"),
        Pattern.compile(LINE + "R1 owner: enemy .* -> (.+?) \\("),
        Pattern.compile(LINE + "R1 owner: (?!\\d)(.+?) (?:is the host now|left; )"),
    };
    private static final Pattern IP4 = Pattern.compile("(?<!build )(?<![\\w.])(?!0\\.)(?!127\\.0\\.0\\.1(?!\\d))\\d{1,3}(?:\\.\\d{1,3}){3}(?![\\d.]*\\w)");
    private static final Pattern IP6 = Pattern.compile("(?i)(?<![\\w:])(?=[0-9a-f:]*[0-9a-f])[0-9a-f]{0,4}(?::[0-9a-f]{0,4}){3,7}(?:%\\w+)?(?![\\w:])");
    private static final Pattern NUMBER = Pattern.compile("(?<![\\w])[0-9A-Fa-f]{16}(?![\\w])");
    private static final Pattern FOLDER = Pattern.compile("/(?:storage|sdcard|mnt)/[^\\s'\",;)\\x00]*");

    private GameLog() {}

    /** The logs, the newest first. */
    static List<File> newest(File folder) {
        File[] all = folder.listFiles((dir, name) -> name.endsWith(".log"));
        List<File> out = new ArrayList<>(all == null ? new ArrayList<>() : Arrays.asList(all));
        out.sort((a, b) -> a.lastModified() != b.lastModified() ? Long.compare(b.lastModified(), a.lastModified()) : b.getName().compareTo(a.getName()));
        return out;
    }

    /** names: what this device's player is called online. */
    static String text(File folder, Collection<String> names) throws IOException {
        List<File> files = newest(folder);
        List<String> texts = new ArrayList<>();
        Set<String> known = new LinkedHashSet<>();
        for (String name : names) {
            if (name != null && !name.trim().isEmpty()) {
                known.add(name.trim());
            }
        }
        String crash = null, crashed = "";
        int looked = 0;
        for (File file : files) {
            boolean shown = texts.size() < LOGS;
            if (!shown && (crash != null || texts.size() + looked++ >= LOOK)) {
                break;
            }
            String text = read(file);
            if (crash == null) {
                Matcher m = CRASHED.matcher(text);
                while (m.find()) {
                    crash = m.group();
                    crashed = file.getName();
                }
                if (crash != null) {
                    names(text, known);
                }
            }
            if (shown) {
                names(text, known);
                texts.add(text);
            }
        }
        StringBuilder out = new StringBuilder("The last crash: ");
        // (cleaned before it is cut: half a name would stay)
        String[] clean = new String[texts.size() + 1];
        clean[0] = crash == null ? "" : crash;
        for (int i = 0; i < texts.size(); i++) {
            clean[i + 1] = texts.get(i);
        }
        clean = clean(String.join("\0", clean), known).split("\0", -1);
        out.append(crash == null ? "none in the logs that are here.\n" : "in " + crashed + "\n" + cut(clean[0], CRASH, 0) + "\n");
        for (int i = 0; i < texts.size(); i++) {
            out.append("\n======== ").append(files.get(i).getName()).append(i == 0 ? " (the newest)" : "").append(" ========\n")
                    .append(cut(clean[i + 1], HEAD, TAIL)).append('\n');
        }
        return out.toString();
    }

    private static void names(String text, Set<String> to) {
        for (Pattern p : NAMES) {
            for (Matcher m = p.matcher(text); m.find(); ) {
                to.add(m.group(1));
            }
        }
    }

    /** The text without names, addresses, players' numbers and the device's shared folders. The same one gets the same stand-in. */
    static String clean(String text, Collection<String> names) {
        List<String> all = new ArrayList<>(names);
        all.sort((a, b) -> b.length() - a.length());   // (a name inside of another one)
        Map<String, String> known = new LinkedHashMap<>();
        for (String name : names) {
            known.put(name, "<player " + (known.size() + 1) + ">");
        }
        for (String name : all) {
            text = Pattern.compile("(?<![\\p{L}\\p{N}_<])" + Pattern.quote(name) + "(?![\\p{L}\\p{N}_>])").matcher(text)
                    .replaceAll(Matcher.quoteReplacement(known.get(name)));
        }
        text = each(text, IP4, "address");
        text = each(text, IP6, "address");
        text = each(text, NUMBER, "number");
        return FOLDER.matcher(text).replaceAll("<folder>");
    }

    private static String each(String text, Pattern what, String word) {
        Map<String, String> known = new LinkedHashMap<>();
        StringBuffer out = new StringBuffer();
        Matcher m = what.matcher(text);
        while (m.find()) {
            String is = m.group();
            if (!known.containsKey(is)) {
                known.put(is, "<" + word + " " + (known.size() + 1) + ">");
            }
            m.appendReplacement(out, Matcher.quoteReplacement(known.get(is)));
        }
        return m.appendTail(out).toString();
    }

    private static String cut(String text, int head, int tail) {
        if (text.length() <= head + tail) {
            return text;
        }
        return text.substring(0, head) + "\n[... " + (text.length() - head - tail) + " characters left out ...]\n" + text.substring(text.length() - tail);
    }

    private static String read(File file) throws IOException {
        byte[] all;
        if (file.length() <= START + END) {
            all = Files.readAllBytes(file.toPath());
        } else {
            all = new byte[START + END];
            try (RandomAccessFile in = new RandomAccessFile(file, "r")) {
                in.readFully(all, 0, START);
                in.seek(in.length() - END);
                in.readFully(all, START, END);
            }
            all[START - 1] = all[START] = '\n';
        }
        ByteArrayOutputStream out = new ByteArrayOutputStream(all.length);
        for (byte b : all) {
            if (b != 0) {
                out.write(b);
            }
        }
        return new String(out.toByteArray(), StandardCharsets.UTF_8);
    }
}
