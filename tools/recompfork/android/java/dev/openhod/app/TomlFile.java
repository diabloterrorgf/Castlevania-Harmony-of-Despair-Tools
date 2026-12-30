package dev.openhod.app;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.List;

/**
 * The game's settings file (OpenHoD.toml), changed line by line: every line that isn't changed stays as it is,
 * comments too. The game writes one "name = value" per line below a [scope]; a value over several lines is only kept.
 * No Android classes here: tools/recompfork/test_android_settings.py runs it on the PC.
 */
final class TomlFile {
    private final File file;
    private final List<String> lines = new ArrayList<>();

    TomlFile(File file) throws IOException {
        this.file = file;
        if (file.isFile()) {
            String text = new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8);
            if (text.startsWith("\uFEFF")) {
                text = text.substring(1);
            }
            for (String line : text.split("\r?\n", -1)) {
                lines.add(line);
            }
        }
        trimEnd();
    }

    /** The value of "scope.name" as plain text (a string without its quotes), or null when the file has none. */
    String get(String key) {
        List<Integer> at = find(key);
        return at.isEmpty() ? null : plain(lines.get(at.get(0)));
    }

    /** Sets "scope.name"; raw is the value as TOML writes it (see quote). */
    void set(String key, String raw) {
        int dot = key.lastIndexOf('.');
        String scope = key.substring(0, dot);
        String line = key.substring(dot + 1) + " = " + raw;
        List<Integer> at = find(key);
        for (int i = at.size() - 1; i > 0; i--) {   // (a second line of one setting would make the file invalid)
            lines.remove((int) at.get(i));
        }
        if (!at.isEmpty()) {
            String old = lines.get(at.get(0));
            lines.set(at.get(0), old.substring(0, equalsAt(old)).replaceAll("\\s+$", "") + " = " + raw);
            return;
        }
        int start = -1;
        int stop = lines.size();
        for (int i = 0; i < lines.size(); i++) {
            String table = table(lines.get(i));
            if (table == null) {
                continue;
            }
            if (start >= 0) {
                stop = i;
                break;
            }
            if (table.equals(scope)) {
                start = i;
            }
        }
        if (start < 0) {
            if (!lines.isEmpty()) {
                lines.add("");
            }
            lines.add("[" + scope + "]");
            lines.add(line);
            return;
        }
        while (stop > start + 1 && lines.get(stop - 1).trim().isEmpty()) {
            stop--;
        }
        lines.add(stop, line);
    }

    /** Writes a new file beside the old one and swaps them, so a full disk never leaves half a file. */
    void save() throws IOException {
        trimEnd();
        write(file, String.join("\n", lines) + "\n");
    }

    static void write(File file, String text) throws IOException {
        File parent = file.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
            throw new IOException("can't make " + parent);
        }
        File fresh = new File(file.getPath() + ".new");
        try (FileOutputStream out = new FileOutputStream(fresh)) {
            out.write(text.getBytes(StandardCharsets.UTF_8));
            out.getFD().sync();
        }
        Files.move(fresh.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    }

    static String quote(String text) {
        return '"' + text.replace("\\", "\\\\").replace("\"", "\\\"") + '"';
    }

    private void trimEnd() {
        while (!lines.isEmpty() && lines.get(lines.size() - 1).trim().isEmpty()) {
            lines.remove(lines.size() - 1);
        }
    }

    private List<Integer> find(String key) {
        List<Integer> out = new ArrayList<>();
        String scope = "";
        for (int i = 0; i < lines.size(); i++) {
            String line = lines.get(i);
            String table = table(line);
            if (table != null) {
                scope = table;
                continue;
            }
            int equals = equalsAt(line);
            if (equals < 0) {
                continue;
            }
            String name = bare(line.substring(0, equals));
            if (key.equals(scope.isEmpty() ? name : scope + "." + name)) {
                out.add(i);
            }
        }
        return out;
    }

    /** The table's name when the line is a [table] or [[table]] line, else null. */
    private static String table(String line) {
        String t = line.trim();
        if (!t.startsWith("[") || t.indexOf(']') < 0) {
            return null;
        }
        String rest = t.substring(t.lastIndexOf(']') + 1).trim();
        int comment = t.indexOf('#');
        if (comment >= 0) {
            t = t.substring(0, comment).trim();
            rest = t.endsWith("]") ? "" : "x";
        }
        String name = t.replace("[", "").replace("]", "");
        return rest.isEmpty() && name.matches("[A-Za-z0-9_.\"' -]+") ? bare(name) : null;
    }

    private static int equalsAt(String line) {
        String t = line.trim();
        return t.isEmpty() || t.startsWith("#") ? -1 : line.indexOf('=');
    }

    private static String bare(String name) {
        return name.replaceAll("[\"'\\s]", "");
    }

    private static String plain(String line) {
        String v = line.substring(line.indexOf('=') + 1).trim();
        if (v.startsWith("'")) {
            int end = v.indexOf('\'', 1);
            return end < 0 ? v : v.substring(1, end);
        }
        if (v.startsWith("\"")) {
            StringBuilder out = new StringBuilder();
            for (int i = 1; i < v.length() && v.charAt(i) != '"'; i++) {
                if (v.charAt(i) == '\\' && i + 1 < v.length()) {
                    i++;
                }
                out.append(v.charAt(i));
            }
            return out.toString();
        }
        int comment = v.indexOf('#');
        return (comment < 0 ? v : v.substring(0, comment)).trim();
    }
}
