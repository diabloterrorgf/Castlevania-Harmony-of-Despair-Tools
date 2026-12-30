package dev.openhod.app;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * The game settings a phone build can use, with the choices the page offers. They are the PC Mod Loader's
 * (tools/modloader/gamesettings.py), without what a phone doesn't have: window, monitor and full screen, keyboard and
 * mouse, pad drivers, folders and the update check.
 * test_android_settings.py compares the two lists: a setting that is new on the PC has to be put in here or named there.
 */
final class PhoneSettings {
    private PhoneSettings() {}

    static final class Item {
        final String label;
        final String note;
        final String[] keys;       // (all of them get the value: the two resolution scales go together)
        final boolean text;        // a string in the file, else a number or true/false
        final String standard;     // what the game uses without a line in the file
        final String[] values;
        final String[] names;
        String needsKey;           // shown only while this other setting has needsValue
        String needsValue;

        Item(String label, String note, String key, boolean text, String standard, String... choices) {
            this.label = label;
            this.note = note;
            this.keys = key.split(",");
            this.text = text;
            this.standard = standard;
            values = new String[choices.length / 2];
            names = new String[choices.length / 2];
            for (int i = 0; i < values.length; i++) {
                values[i] = choices[2 * i];
                names[i] = choices[2 * i + 1];
            }
        }

        Item needs(String key, String value) {
            needsKey = key;
            needsValue = value;
            return this;
        }

        String value(TomlFile file) {
            String v = file.get(keys[0]);
            if (keys[0].equals(RATE) && (v == null || same(v, "0"))) {
                return "false".equals(file.get(VSYNC)) ? "1000" : standard;   // (how the game reads a rate that isn't set)
            }
            return v == null ? standard : v;
        }

        /** The value as the page shows it: its name in the list, else the file's own, a whole number without ".0". */
        String shown(TomlFile file) {
            int at = index(file);
            String v = value(file);
            return at >= 0 ? names[at] : text ? v : v.replaceFirst("^(-?\\d+)\\.0*$", "$1");
        }

        /** The place of the file's value in values, or -1 for one the page doesn't offer (it is shown and left alone). */
        int index(TomlFile file) {
            String v = value(file);
            for (int i = 0; i < values.length; i++) {
                if (same(values[i], v)) {
                    return i;
                }
            }
            return -1;
        }

        void choose(TomlFile file, int index) {
            if (keys[0].equals(VSYNC)) {   // (without a rate of its own the game would run unlimited with it off)
                String rate = file.get(RATE);
                if (rate == null || same(rate, "0")) {
                    file.set(RATE, "60");
                }
            }
            for (String key : keys) {
                file.set(key, text ? TomlFile.quote(values[index]) : values[index]);
            }
        }
    }

    static final class Group {
        final String title;
        final List<Item> items = new ArrayList<>();

        Group(String title) {
            this.title = title;
        }
    }

    private static final String RATE = "gpu.vblank_rate";
    private static final String VSYNC = "gpu.vsync";
    private static final String PRECOMPILE = "gpu.precompile_shaders";
    /** Read by GameActivity before the game starts; on a screen without a cut-out it changes nothing. */
    static final String CAMERA = "harmony.camera_area";
    static final String TOUCH = "harmony.touch_controls";
    static final String SIZE = "harmony.touch_size";
    private static final String[] BUTTONS = {"A", "B", "X", "Y", "LB", "RB", "LT", "RT", "Back", "Start", "LS", "RS",
            "Up", "Down", "Left", "Right"};

    static final List<Group> GROUPS = make();

    private static List<Group> make() {
        List<Group> all = new ArrayList<>();
        Group picture = new Group("Picture");
        all.add(picture);
        picture.items.add(new Item("Frame rate", "Online play always runs at 60. A phone's own power saving or performance mode can slow the game. "
                + "On Samsung: Settings, Device care, Performance profile, Standard.", RATE, false, "60",
                "30", "30", "60", "60", "120", "120", "1000", "Unlimited"));
        picture.items.add(new Item("Inner resolution", "Higher is sharper and needs a faster device.",
                "gpu.resolution_scale_x,gpu.resolution_scale_y", false, "1",
                "1", "1x (the game's own)", "2", "2x", "3", "3x", "4", "4x"));
        picture.items.add(new Item("Vertical sync", "Off can tear the picture.", VSYNC, false, "true",
                "true", "On", "false", "Off"));
        picture.items.add(new Item("Picture shape", "Shows more or less of the world, never stretched.",
                "harmony.aspect_ratio", true, "auto",
                "auto", "Auto (this screen)", "16:9", "16:9", "16:10", "16:10", "4:3", "4:3", "21:9", "21:9"));
        picture.items.add(new Item("Health bars and map", "Where they sit on a wide picture.",
                "harmony.hud_placement", true, "edges", "edges", "At the edges", "middle", "In the middle"));
        picture.items.add(new Item("Camera hole or notch", "On the whole screen, health bars and map still keep clear of the camera.",
                CAMERA, true, "bars", "bars", "Black bars beside it", "behind", "Whole screen, picture behind the camera"));
        picture.items.add(new Item("Picture size", null, "gpu.xenos.present_scaling", true, "fit",
                "fit", "Fit (whole picture)", "integer", "Whole multiples (crisp)", "stretch", "Stretch"));
        picture.items.add(new Item("Picture filter", null, "gpu.xenos.present_filter", true, "bilinear",
                "bilinear", "Bilinear (smooth)", "nearest", "Nearest (crisp pixels)",
                "sharp_bilinear", "Sharp bilinear", "fsr1", "FSR 1"));
        picture.items.add(new Item("FSR sharpness", null, "gpu.xenos.present_sharpness", false, "0.2",
                "0", "Sharpest", "0.2", "Sharp", "1", "Medium", "2", "Soft").needs("gpu.xenos.present_filter", "fsr1"));
        picture.items.add(new Item("Filter for the game's art", null, "gpu.texture_filter", true, "game",
                "game", "The game's own", "nearest", "Nearest (crisp pixels)", "bilinear", "Bilinear (smooth)"));
        picture.items.add(new Item("Anti-aliasing", null, "gpu.xenos.swap_post_effect", true, "none",
                "none", "Off", "fxaa", "FXAA"));
        picture.items.add(new Item("Texture colors", "Exact needs about 160 MB more memory in big chapters and hardly looks different.",
                "gpu.xenos.block_colors", true, "auto",
                "auto", "Automatic", "exact", "Exact (as on the Xbox 360)", "packed", "Economy (less memory)"));
        picture.items.add(new Item("Skip far sprites", "Faster in levels with very many enemies.",
                "harmony.skip_far_sprites", false, "false", "false", "Off", "true", "On"));
        picture.items.add(new Item("Build shaders at the start",
                "The first start takes longer; after that the picture stutters less. Later starts load what was built.",
                PRECOMPILE, false, "true", "true", "On", "false", "Off"));
        picture.items.add(new Item("Show the shader progress", "A line and a bar at the top left while they are built.",
                "gpu.precompile_overlay", false, "true", "true", "On", "false", "Off").needs(PRECOMPILE, "true"));
        picture.items.add(new Item("Show the frame rate", null, "harmony.show_fps", false, "false",
                "false", "Off", "true", "On"));

        Group sound = new Group("Sound and game");
        all.add(sound);
        sound.items.add(new Item("Sound", null, "apu.mute", false, "false", "false", "On", "true", "Off"));
        sound.items.add(new Item("Character voices when they fight", "Default: as in the original game. Local: quieter with the "
                + "distance. Everywhere: as loud on the whole map. Names and chat are always heard.",
                "harmony.character_voices", true, "default", "default", "Default", "local", "Local", "everywhere", "Everywhere"));
        sound.items.add(new Item("Game language", null, "kernel.user_language", false, "1",
                "1", "English", "2", "Japanese", "3", "German", "4", "French", "5", "Spanish", "6", "Italian",
                "7", "Korean", "8", "Chinese (traditional)", "9", "Portuguese", "10", "Chinese (simplified)",
                "11", "Polish", "12", "Russian"));
        sound.items.add(new Item("Compendium shows enemies seen but not defeated", null, "harmony.compendium_seen",
                false, "false", "false", "Off", "true", "On"));

        Group touch = new Group("Buttons on the screen");
        all.add(touch);
        touch.items.add(new Item("Show them", "Automatic: while no controller is connected. A device with built-in controls always has one: choose Always there.", TOUCH, true, "auto",
                "auto", "Automatic", "on", "Always", "off", "Never"));
        touch.items.add(new Item("Size of the buttons", null, SIZE, false, "1",
                "0.7", "Very small", "0.85", "Small", "1", "Normal", "1.15", "Big", "1.3", "Very big"));
        touch.items.add(new Item("How solid they are", null, "harmony.touch_opacity", false, "0.5",
                "0.2", "Hardly there", "0.35", "Faint", "0.5", "Half", "0.75", "Strong", "1", "Solid"));
        touch.items.add(new Item("To move", "The menus always have a d-pad.", "harmony.touch_move", true, "stick",
                "stick", "A stick, where your thumb comes down", "dpad", "A d-pad in a fixed place"));
        touch.items.add(new Item("Vibrate when a button is pressed", null, "harmony.touch_tick", false, "true", "true", "On", "false", "Off"));
        touch.items.add(new Item("KEYS button", "Opens the keyboard keys your mods listen to. Automatic: in a stage, while a mod that uses such keys is on, "
                + "with a controller too.", "harmony.touch_keys", true, "auto", "auto", "Automatic", "off", "Never"));

        Group pad = new Group("Controller");
        all.add(pad);
        pad.items.add(new Item("Vibration", null, "hid.vibration", false, "true", "true", "On", "false", "Off"));
        for (String button : BUTTONS) {
            String[] choices = new String[2 * BUTTONS.length + 2];
            for (int i = 0; i < BUTTONS.length; i++) {
                choices[2 * i] = choices[2 * i + 1] = BUTTONS[i];
            }
            choices[2 * BUTTONS.length] = choices[2 * BUTTONS.length + 1] = "None";
            pad.items.add(new Item("The game's " + button + " is", null,
                    "remap." + button.toLowerCase(java.util.Locale.ROOT), true, button, choices));
        }
        return Collections.unmodifiableList(all);
    }

    /** Whether the picture goes behind the camera; bars beside it when the file can't be read. */
    static boolean behindCamera(java.io.File file) {
        try {
            return "behind".equals(new TomlFile(file).get(CAMERA));
        } catch (IOException e) {
            return false;
        }
    }

    /** The picture's shape; auto (the whole screen) when the file can't be read. */
    static String shape(java.io.File file) {
        try {
            TomlFile now = new TomlFile(file);
            String value = now.get("harmony.aspect_ratio");
            return value == null || "stretch".equals(now.get("gpu.xenos.present_scaling")) ? "auto" : value;   // (a stretched one fills any room)
        } catch (IOException e) {
            return "auto";
        }
    }

    /** The buttons on the screen as the player wants them (TouchPad); as they come when the file can't be read. */
    static final class Touch {
        String mode = "auto";
        double size = 1, opacity = 0.5;
        boolean dpad, tick = true, keys = true;
        private final java.io.File moved;

        /** moved: where the player has put the buttons, for each shape of screen (written when they are moved). */
        Touch(java.io.File file, java.io.File moved) {
            this.moved = moved;
            try {
                TomlFile now = new TomlFile(file);
                String value = now.get(TOUCH);
                mode = value == null ? mode : value;
                size = number(now.get(SIZE), size, 0.6, 1.6);
                opacity = number(now.get("harmony.touch_opacity"), opacity, 0.1, 1);
                dpad = "dpad".equals(now.get("harmony.touch_move"));
                tick = !"false".equals(now.get("harmony.touch_tick"));
                keys = !"off".equals(now.get("harmony.touch_keys"));
            } catch (IOException e) {
                // (the game starts with its own values too)
            }
        }

        private static double number(String text, double standard, double least, double most) {
            try {
                return text == null ? standard : Math.max(least, Math.min(most, Double.parseDouble(text)));
            } catch (NumberFormatException e) {
                return standard;
            }
        }

        /** A folded and an unfolded phone have their own places. */
        String places(int width, int height) {
            try {
                Object all = Json.read(new String(java.nio.file.Files.readAllBytes(moved.toPath()), java.nio.charset.StandardCharsets.UTF_8));
                Object one = all instanceof java.util.Map ? ((java.util.Map<?, ?>) all).get(shape(width, height)) : null;
                return one instanceof String ? (String) one : "";
            } catch (IOException e) {
                return "";
            }
        }

        void keep(int width, int height, String places) throws IOException {
            java.util.Map<String, Object> all = new java.util.LinkedHashMap<>();
            try {
                Object old = Json.read(new String(java.nio.file.Files.readAllBytes(moved.toPath()), java.nio.charset.StandardCharsets.UTF_8));
                if (old instanceof java.util.Map) {
                    for (java.util.Map.Entry<?, ?> e : ((java.util.Map<?, ?>) old).entrySet()) {
                        all.put(String.valueOf(e.getKey()), e.getValue());
                    }
                }
            } catch (IOException e) {
                // (none yet)
            }
            if (places.isEmpty()) {
                all.remove(shape(width, height));
            } else {
                all.put(shape(width, height), places);
            }
            TomlFile.write(moved, Json.write(all));
        }

        static String shape(int width, int height) {
            return String.valueOf(Math.round(10.0 * width / height));
        }
    }

    /** Whether the page shows it now (FSR's sharpness only with FSR). */
    static boolean shown(Item item, TomlFile file) {
        if (item.needsKey == null) {
            return true;
        }
        for (Group g : GROUPS) {
            for (Item other : g.items) {
                if (other.keys[0].equals(item.needsKey)) {
                    return other.value(file).equals(item.needsValue);
                }
            }
        }
        return false;
    }

    private static boolean same(String a, String b) {
        if (a.equals(b)) {
            return true;
        }
        try {
            return Math.abs(Double.parseDouble(a) - Double.parseDouble(b)) < 1e-6;
        } catch (NumberFormatException e) {
            return false;
        }
    }

    /** Reads the file again, sets one choice and writes it. */
    static void change(java.io.File file, Item item, int index) throws IOException {
        TomlFile now = new TomlFile(file);
        item.choose(now, index);
        now.save();
    }
}
