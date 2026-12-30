package dev.openhod.app;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** The list app_licenses.py puts into the app (assets/licenses/index.json): what the app holds, by whom, under which licence. */
final class Licenses {
    static final class Part {
        String name;
        String what;
        String licence;
        String address;
        String file;
        /** Its licence promises the source of this very version. */
        boolean source;
    }

    final String version;
    /** The number of the ReXGlue SDK the game was built with; empty when the package doesn't say. */
    final String rexglue;
    /** Where the source of this version is; empty in a test app. */
    final String source;
    final List<Part> parts = new ArrayList<>();
    /** The number of the terms the app asks for once; 0: none come with it. */
    final int terms;
    /** The Terms of Service and the Privacy Policy (name and file only). */
    final List<Part> texts = new ArrayList<>();

    Licenses(String index) throws IOException {
        Object read = Json.read(index);
        if (!(read instanceof Map)) {
            throw new IOException("the list of licences can't be read");
        }
        Map<?, ?> all = (Map<?, ?>) read;
        version = text(all.get("version"));
        rexglue = text(all.get("rexglue"));
        source = text(all.get("source"));
        for (Object o : all.get("parts") instanceof List ? (List<?>) all.get("parts") : new ArrayList<>()) {
            Map<?, ?> m = (Map<?, ?>) o;
            Part p = new Part();
            p.name = text(m.get("name"));
            p.what = text(m.get("what"));
            p.licence = text(m.get("licence"));
            p.address = text(m.get("address"));
            p.file = text(m.get("file"));
            p.source = Boolean.TRUE.equals(m.get("source"));
            parts.add(p);
        }
        terms = all.get("terms") instanceof Number ? ((Number) all.get("terms")).intValue() : 0;
        for (Object o : all.get("texts") instanceof List ? (List<?>) all.get("texts") : new ArrayList<>()) {
            Map<?, ?> m = (Map<?, ?>) o;
            Part p = new Part();
            p.name = text(m.get("name"));
            p.file = text(m.get("file"));
            texts.add(p);
        }
    }

    /** The number of the terms accepted on this device (one line in the file), 0 when none. */
    static int accepted(File file) {
        try (InputStream in = new FileInputStream(file)) {
            byte[] some = new byte[12];
            int n = in.read(some);
            return n <= 0 ? 0 : Math.max(0, Integer.parseInt(new String(some, 0, n, StandardCharsets.US_ASCII).trim()));
        } catch (IOException | NumberFormatException e) {
            return 0;
        }
    }

    static void accept(File file, int terms) throws IOException {
        try (OutputStream out = new FileOutputStream(file)) {
            out.write((terms + "\n").getBytes(StandardCharsets.US_ASCII));
        }
    }

    /** What the page says above the list. */
    String about() {
        StringBuilder names = new StringBuilder();
        for (Part p : parts) {
            if (p.source) {
                names.append(names.length() == 0 ? "" : ", ").append(p.name);
            }
        }
        return "Version " + version + (rexglue.isEmpty() ? "" : " [ReXGlue " + rexglue + "]") + "\n\n"
                + "An unofficial fan project, not affiliated with or endorsed by Konami. Castlevania: Harmony of Despair is a trademark of "
                + "Konami Digital Entertainment.\n\n"
                + "This app brings no game files. You need your own copy of the game and of any DLC you use, and what the app makes from "
                + "them is for you alone: don't pass it on.\n\n"
                + (source.isEmpty() ? "This is a test version: not to be passed on."
                        : "OpenHoD is free. The source of this very version, also of the parts under the GPL and LGPL (" + names + "), is here:\n" + source);
    }

    /** A long text in pieces of at most about size characters, cut at empty lines or line ends: one huge text view is slow. */
    static List<String> pieces(String text, int size) {
        List<String> out = new ArrayList<>();
        int at = 0;
        while (text.length() - at > size) {
            int cut = text.lastIndexOf("\n\n", at + size);
            if (cut <= at) {
                cut = text.lastIndexOf('\n', at + size);
            }
            if (cut <= at) {
                cut = at + size;
                out.add(text.substring(at, cut));
                at = cut;
                continue;
            }
            out.add(text.substring(at, cut));
            at = cut + 1;   // (the line end itself: the next piece is on a line of its own anyway)
        }
        out.add(text.substring(at));
        return out;
    }

    private static String text(Object v) {
        return v instanceof String ? (String) v : "";
    }
}
