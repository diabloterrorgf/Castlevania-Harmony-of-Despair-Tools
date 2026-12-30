package dev.openhod.app;

import java.io.IOException;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * JSON as Map, List, String, BigDecimal, Boolean and null, in the file's order. Android's own org.json exists only on a
 * device, and the mod list is tested on the PC.
 */
final class Json {
    private static final int DEEPEST = 200;
    private final String text;
    private int at;
    private int depth;

    private Json(String text) {
        this.text = text;
    }

    static Object read(String text) throws IOException {
        Json json = new Json(text.startsWith("\uFEFF") ? text.substring(1) : text);
        Object value = json.value();
        json.space();
        if (json.at != json.text.length()) {
            throw json.bad();
        }
        return value;
    }

    private IOException bad() {
        return new IOException("not valid JSON at character " + at);
    }

    private void space() {
        while (at < text.length() && " \t\r\n".indexOf(text.charAt(at)) >= 0) {
            at++;
        }
    }

    private char next() throws IOException {
        if (at >= text.length()) {
            throw bad();
        }
        return text.charAt(at);
    }

    private boolean take(char c) throws IOException {
        space();
        if (next() != c) {
            return false;
        }
        at++;
        return true;
    }

    private Object value() throws IOException {
        space();
        char c = next();
        if (c == '{' || c == '[') {
            if (++depth > DEEPEST) {
                throw bad();
            }
            at++;
            Object out = c == '{' ? object() : array();
            depth--;
            return out;
        }
        if (c == '"') {
            return string();
        }
        for (String word : new String[] {"true", "false", "null"}) {
            if (text.startsWith(word, at)) {
                at += word.length();
                return word.equals("null") ? null : (Object) word.equals("true");
            }
        }
        int start = at;
        while (at < text.length() && "+-.eE0123456789".indexOf(text.charAt(at)) >= 0) {
            at++;
        }
        try {
            return new BigDecimal(text.substring(start, at));
        } catch (NumberFormatException e) {
            throw bad();
        }
    }

    private Map<String, Object> object() throws IOException {
        Map<String, Object> out = new LinkedHashMap<>();
        if (take('}')) {
            return out;
        }
        do {
            space();
            String key = string();
            if (!take(':')) {
                throw bad();
            }
            out.put(key, value());
        } while (take(','));
        if (!take('}')) {
            throw bad();
        }
        return out;
    }

    private List<Object> array() throws IOException {
        List<Object> out = new ArrayList<>();
        if (take(']')) {
            return out;
        }
        do {
            out.add(value());
        } while (take(','));
        if (!take(']')) {
            throw bad();
        }
        return out;
    }

    private String string() throws IOException {
        if (next() != '"') {
            throw bad();
        }
        StringBuilder out = new StringBuilder();
        for (at++; next() != '"'; at++) {
            char c = next();
            if (c != '\\') {
                out.append(c);
                continue;
            }
            at++;
            c = next();
            int plain = "\"\\/bfnrt".indexOf(c);
            if (plain >= 0) {
                out.append("\"\\/\b\f\n\r\t".charAt(plain));
            } else if (c == 'u' && at + 4 < text.length() && text.substring(at + 1, at + 5).matches("[0-9a-fA-F]{4}")) {
                out.append((char) Integer.parseInt(text.substring(at + 1, at + 5), 16));
                at += 4;
            } else {
                throw bad();
            }
        }
        at++;
        return out.toString();
    }

    static String write(Object value) {
        StringBuilder out = new StringBuilder();
        write(value, out, "\n");
        return out.append('\n').toString();
    }

    private static void write(Object value, StringBuilder out, String line) {
        if (value instanceof Map) {
            String inner = line + " ";
            String between = "{";
            for (Map.Entry<?, ?> e : ((Map<?, ?>) value).entrySet()) {
                out.append(between).append(inner);
                write(e.getKey(), out, inner);
                out.append(": ");
                write(e.getValue(), out, inner);
                between = ",";
            }
            out.append(between.equals("{") ? "{}" : line + "}");
        } else if (value instanceof List) {
            String between = "[";
            for (Object v : (List<?>) value) {
                out.append(between);
                write(v, out, line);
                between = ", ";
            }
            out.append(between.equals("[") ? "[]" : "]");
        } else if (value instanceof String) {
            out.append('"');
            for (char c : ((String) value).toCharArray()) {
                if (c == '"' || c == '\\') {
                    out.append('\\').append(c);
                } else if (c < 32 || c > 126) {
                    out.append(String.format(java.util.Locale.ROOT, "\\u%04x", (int) c));
                } else {
                    out.append(c);
                }
            }
            out.append('"');
        } else {
            out.append(value instanceof BigDecimal ? ((BigDecimal) value).toString() : String.valueOf(value));
        }
    }
}
