package dev.openhod.app;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * What the Mod Loader prepared for the game's next start: modloader/start.json, written by phone.py with the HOD_*
 * values the PC's Mod Loader sets for the game. No Android classes here: test_android_settings.py runs it on the PC.
 */
final class StartValues {
    private StartValues() {}

    /**
     * Whether the mods have to be prepared before the game may start: something changed since (ModList.changed), or the
     * last prepare was another version of the app's (what the game can do, or how it is prepared, may differ).
     * An app that never prepared anything needs nothing. version: this app's Mod Loader, null when it has none.
     */
    static boolean stale(File app, String version) {
        if (ModList.changed(app).exists()) {
            return true;
        }
        if (!file(app).exists()) {
            return false;
        }
        try {
            return version == null || !version.equals(all(app).get("build"));
        } catch (IOException e) {
            return true;
        }
    }

    /** The values for the game, none when nothing was prepared. */
    static Map<String, String> read(File app) throws IOException {
        if (!file(app).exists()) {
            return Collections.emptyMap();
        }
        Object env = all(app).get("env");
        if (!(env instanceof Map)) {
            throw new IOException("start.json has no values");
        }
        Map<String, String> out = new LinkedHashMap<>();
        for (Map.Entry<?, ?> e : ((Map<?, ?>) env).entrySet()) {
            String name = String.valueOf(e.getKey());
            if (!name.matches("HOD_[A-Z0-9_]+") || !(e.getValue() instanceof String)) {
                throw new IOException("start.json has a value that isn't the game's: " + name);
            }
            out.put(name, (String) e.getValue());
        }
        return out;
    }

    /** The ids of the mods that go into the start, none when nothing was prepared. */
    static List<String> mods(File app) throws IOException {
        List<String> out = new ArrayList<>();
        Object mods = file(app).exists() ? all(app).get("mods") : null;
        for (Object id : mods instanceof List ? (List<?>) mods : Collections.emptyList()) {
            out.add(String.valueOf(id));
        }
        return out;
    }

    private static File file(File app) {
        return new File(app, "modloader/start.json");
    }

    private static Map<?, ?> all(File app) throws IOException {
        Object v = Json.read(new String(Files.readAllBytes(file(app).toPath()), StandardCharsets.UTF_8));
        if (!(v instanceof Map)) {
            throw new IOException("start.json is damaged");
        }
        return (Map<?, ?>) v;
    }
}
