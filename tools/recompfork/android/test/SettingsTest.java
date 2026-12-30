package dev.openhod.app;

import java.io.File;
import java.util.ArrayList;
import java.util.List;

/** Run by tools/recompfork/test_android_settings.py: the classes without Android, on the PC. One command per start. */
public class SettingsTest {
    public static void main(String[] a) throws Exception {
        if (a[0].equals("list")) {          // the page's settings, for the comparison with the PC's list
            List<Object> out = new ArrayList<>();
            for (PhoneSettings.Group g : PhoneSettings.GROUPS) {
                for (PhoneSettings.Item i : g.items) {
                    List<Object> row = new ArrayList<>();
                    row.add(java.util.Arrays.asList(i.keys));
                    row.add(java.util.Arrays.asList(i.values));
                    row.add(i.text);
                    row.add(i.standard);
                    out.add(row);
                }
            }
            System.out.print(Json.write(out));
        } else if (a[0].equals("names")) {  // FOLDER: the app's folder of an older app, at the first start of this one
            OldNames.takeOver(new File(a[1]));
        } else if (a[0].equals("notes")) {  // JSON: the Mod Loader's answer -> what the page adds
            System.out.print(ContentList.notes((java.util.Map<?, ?>) Json.read(a[1])));
        } else if (a[0].equals("records")) {   // FILE KEY ... [+GROUP]: the lines of these ticks, then the question to the Mod Loader
            SaveRecords r = new SaveRecords((java.util.Map<?, ?>) Json.read(new String(java.nio.file.Files.readAllBytes(new File(a[1]).toPath()), java.nio.charset.StandardCharsets.UTF_8)));
            for (int n = 2; n < a.length; n++) {
                (a[n].startsWith("+") ? r.uncleared : r.ticked).add(a[n].replaceFirst("^\\+", ""));
            }
            System.out.println(String.join("|", r.lines()));
            System.out.print(r.asked().replaceAll("\\s*\\n\\s*", ""));
        } else if (a[0].equals("logs")) {   // FOLDER NAME ...: what is shared of the game's logs
            System.out.write(GameLog.text(new File(a[1]), java.util.Arrays.asList(a).subList(2, a.length)).getBytes(java.nio.charset.StandardCharsets.UTF_8));
            System.out.flush();
        } else if (a[0].equals("saves")) {  // FILES WHAT ...: export ZIP; bring ZIP ask|replace|keep; put NAME; copies; recover. OPTIONS: room=BYTES fail=STEP die=STEP
            saves(new File(a[1]), a);
        } else if (a[0].equals("set")) {    // FILE KEY INDEX ...
            for (int n = 2; n + 1 < a.length; n += 2) {
                PhoneSettings.change(new File(a[1]), item(a[n]), Integer.parseInt(a[n + 1]));
            }
        } else if (a[0].equals("all")) {    // FOLDER: every choice of every setting, a file each
            for (PhoneSettings.Group g : PhoneSettings.GROUPS) {
                for (PhoneSettings.Item i : g.items) {
                    for (int c = 0; c < i.values.length; c++) {
                        PhoneSettings.change(new File(a[1], i.keys[0] + "." + c + ".toml"), i, c);
                    }
                }
            }
        } else if (a[0].equals("get")) {    // FILE KEY ...: index, value, shown
            TomlFile file = new TomlFile(new File(a[1]));
            for (int n = 2; n < a.length; n++) {
                PhoneSettings.Item i = item(a[n]);
                System.out.println(i.index(file) + "|" + i.value(file) + "|" + PhoneSettings.shown(i, file));
            }
        } else if (a[0].equals("named")) {  // FILE KEY ...: the value as the page writes it
            TomlFile file = new TomlFile(new File(a[1]));
            for (int n = 2; n < a.length; n++) {
                System.out.println(item(a[n]).shown(file));
            }
            System.out.println(PhoneSettings.behindCamera(new File(a[1])));
        } else if (a[0].equals("area")) {   // (behind LEFT TOP RIGHT BOTTOM RADIUS) ...: the bars, then the margins
            for (int n = 1; n + 5 < a.length; n += 6) {
                ScreenArea s = ScreenArea.of(a[n].equals("behind"), Integer.parseInt(a[n + 1]), Integer.parseInt(a[n + 2]),
                        Integer.parseInt(a[n + 3]), Integer.parseInt(a[n + 4]), Integer.parseInt(a[n + 5]));
                System.out.println(s.barLeft + " " + s.barTop + " " + s.barRight + " " + s.barBottom + " " + s.marginX + " " + s.marginY);
            }
        } else if (a[0].equals("touch")) {   // WIDTH HEIGHT MARGINX MARGINY MM SIZE stage|menu[:KEYS[:alone]] stick|dpad PLACES WORD ...   (menu+: a page with a long list)
            // a word: down ID X Y, move ID X Y, up ID, drag NAME X Y or clear, with commas; X and Y in pixels, or NAME+DX,NAME+DY in mm
            String[] layout = a[7].split(":");   // (alone: a controller is connected)
            TouchArea t = new TouchArea(Double.parseDouble(a[1]), Double.parseDouble(a[2]), Double.parseDouble(a[3]), Double.parseDouble(a[4]),
                    Double.parseDouble(a[5]), Double.parseDouble(a[6]), layout[0].equals("stage"), a[8].equals("dpad"), a[9],
                    layout.length > 1 ? Integer.parseInt(layout[1]) : 0);
            t.pad = layout.length < 3;
            t.turns |= layout[0].equals("menu+");
            java.util.Map<String, Object> out = new java.util.LinkedHashMap<>();
            java.util.Map<String, Object> at = new java.util.LinkedHashMap<>();
            for (TouchArea.Control c : t.controls) {
                if (!t.there(c) && t.pad) {
                    continue;
                }
                at.put(c.name, java.util.Arrays.<Object>asList(c.x + "", c.y + "", c.rx + "", c.ry + "", c.holds + ""));
            }
            out.put("at", at);
            out.put("unit", t.unit + "");
            out.put("size", t.size + "");
            List<Object> held = new ArrayList<>();
            for (int n = 10; n < a.length; n++) {
                String[] w = a[n].split(",");
                String took = "";
                if (w[0].equals("down")) {
                    took = t.down(Integer.parseInt(w[1]), place(t, w[2], true), place(t, w[3], false)) ? "" : "no";
                } else if (w[0].equals("move")) {
                    t.move(Integer.parseInt(w[1]), place(t, w[2], true), place(t, w[3], false));
                } else if (w[0].equals("up")) {
                    t.up(Integer.parseInt(w[1]));
                } else if (w[0].equals("drag")) {
                    t.drag(w[1], Double.parseDouble(w[2]) * t.unit, Double.parseDouble(w[3]) * t.unit);
                } else if (w[0].equals("under")) {   // under NAME FROM TO LOW
                    took = t.clear(w[1], Double.parseDouble(w[2]), Double.parseDouble(w[3]), Double.parseDouble(w[4])) ? "moved" : "free";
                } else {
                    t.clear();
                }
                StringBuilder keys = new StringBuilder();
                for (int k = 0; k < t.keys.size(); k++) {
                    keys.append(t.keyHeld(k) ? " key" + k : "");
                }
                held.add(took.isEmpty() ? t.held() + keys.toString() : took);
            }
            out.put("held", held);
            out.put("open", t.open);
            List<Object> places = new ArrayList<>();
            for (TouchArea.Control c : t.keys) {
                places.add(java.util.Arrays.<Object>asList(c.x + "", c.y + "", c.rx + "", c.ry + ""));
            }
            out.put("keys", places);
            out.put("places", t.places());
            TouchArea.Control stick = t.controls.get(0);
            out.put("stick", java.util.Arrays.<Object>asList(stick.x + "", stick.y + "", t.knob()[0] + "", t.knob()[1] + ""));
            System.out.print(Json.write(out));
        } else if (a[0].equals("shape")) {   // FILE: the shape whose picture moves up
            System.out.println(PhoneSettings.shape(new File(a[1])));
        } else if (a[0].equals("any")) {   // whether there is a view: buttons, stage, keys
            for (int n = 0; n < 8; n++) {
                System.out.print(TouchArea.any((n & 4) != 0, (n & 2) != 0, (n & 1) * 3) ? "1" : "0");
            }
        } else if (a[0].equals("below")) {   // (SHAPE WIDTH HEIGHT) ...
            for (int n = 1; n + 2 < a.length; n += 3) {
                System.out.print(TouchArea.below(a[n], Integer.parseInt(a[n + 1]), Integer.parseInt(a[n + 2])) + " ");
            }
        } else if (a[0].equals("steps")) {   // NOW ...: up, down
            for (int n = 1; n < a.length; n++) {
                String[] sizes = {"0.7", "0.85", "1", "1.15", "1.3"};
                System.out.print(TouchArea.step(sizes, Double.parseDouble(a[n]), 1) + "" + TouchArea.step(sizes, Double.parseDouble(a[n]), -1) + " ");
            }
        } else if (a[0].equals("touch_keep")) {   // PLACES-FILE WIDTH HEIGHT PLACES
            new PhoneSettings.Touch(new File(a[1] + ".none"), new File(a[1])).keep(Integer.parseInt(a[2]), Integer.parseInt(a[3]), a[4].trim());
        } else if (a[0].equals("touch_set")) {   // FILE PLACES-FILE WIDTH HEIGHT
            PhoneSettings.Touch t = new PhoneSettings.Touch(new File(a[1]), new File(a[2]));
            System.out.println(t.mode + "|" + t.size + "|" + t.opacity + "|" + t.dpad + "|" + t.tick + "|" + t.keys + "|" + t.places(Integer.parseInt(a[3]), Integer.parseInt(a[4]))
                    + "|" + TouchArea.shown(t.mode, false) + "|" + TouchArea.shown(t.mode, true));
        } else if (a[0].equals("startpicture")) {   // ANSWER MS ...: what the start picture shows after each
            StartState state = new StartState();
            for (int n = 1; n + 1 < a.length; n += 2) {
                long ms = Long.parseLong(a[n + 1]);
                state.answer(Integer.parseInt(a[n]), ms);
                String[] lines = state.lines(ms);
                System.out.printf(java.util.Locale.ROOT, "%.3f %.3f %s\n", state.from(ms), state.to(ms),
                        lines == StartState.LONG ? "long" : lines == StartState.FIRST ? "first" : "-");
            }
        } else if (a[0].equals("away")) {   // WORD ...: whether the player is away after each
            AwayState state = new AwayState();
            for (int n = 1; n < a.length; n++) {
                if (a[n].equals("hidden")) {
                    state.hidden();
                } else if (a[n].equals("seen")) {
                    state.seen();
                } else if (a[n].equals("acted")) {
                    state.acted();
                } else {   // (AudioManager's mode)
                    state.mode(Integer.parseInt(a[n]));
                }
                System.out.print(state.away() ? "1" : "0");
            }
        } else if (a[0].equals("online")) {   // FILE: the game's lines; what is shown, and what stands at the end
            java.nio.charset.Charset utf = java.nio.charset.StandardCharsets.UTF_8;
            OnlineState state = new OnlineState();
            List<Object> shown = new ArrayList<>();
            for (String line : new String(java.nio.file.Files.readAllBytes(new File(a[1]).toPath()), utf).split("\n")) {
                String text = state.line(line);
                if (text != null) {
                    shown.add(text);
                }
            }
            java.util.Map<String, Object> out = new java.util.LinkedHashMap<>();
            out.put("shown", shown);
            out.put("invite", state.invite());
            out.put("join", state.join);
            out.put("summary", state.summary());
            out.put("kept", state.kept());
            System.out.print(Json.write(out));
        } else if (a[0].equals("typed")) {   // TEXT WORD: under the field of Play online; what roomcodes.py says, - for nothing
            System.out.println(RoomCodes.kindText(a[1], java.util.Collections.singletonMap("word", a[2].equals("-") ? "" : a[2])));
        } else if (a[0].equals("down")) {    // JSON: roomcodes.py's answer
            Object codes = Json.read(a[1]);
            System.out.println(RoomCodes.downText(codes instanceof java.util.Map ? (java.util.Map<?, ?>) codes : null));
        } else if (a[0].equals("relay")) {   // GAME-PORT LOADER-PORT ID: OnlineLink's and OnlineRoom's part; stdin: the page
            java.nio.charset.Charset utf = java.nio.charset.StandardCharsets.UTF_8;
            java.net.Socket game = new java.net.Socket("127.0.0.1", Integer.parseInt(a[1]));
            java.net.Socket loader = new java.net.Socket("127.0.0.1", Integer.parseInt(a[2]));
            java.io.OutputStream out = game.getOutputStream();
            out.write(("{\"hello\": \"" + a[3] + "\"}\n").getBytes(utf));
            RoomRelay relay = new RoomRelay(loader.getInputStream(), loader.getOutputStream(), line -> {
                try {
                    out.write((line + "\n").getBytes(utf));
                } catch (java.io.IOException e) {
                    System.err.println(e);
                }
            }, room -> {
                System.out.println(Json.write(room).replace("\n", ""));
                System.out.flush();
            });
            relay.start();
            Thread page = new Thread(() -> {
                try (java.io.BufferedReader in = new java.io.BufferedReader(new java.io.InputStreamReader(System.in, utf))) {
                    for (String line; (line = in.readLine()) != null; ) {
                        relay.line(line);
                    }
                } catch (java.io.IOException e) {
                    System.err.println(e);
                }
            });
            page.setDaemon(true);
            page.start();
            java.io.BufferedReader in = new java.io.BufferedReader(new java.io.InputStreamReader(game.getInputStream(), utf));
            for (String line; (line = in.readLine()) != null; ) {
                relay.line(line);
            }
            relay.end();
        } else if (a[0].equals("licences")) {   // INDEX TEXT
            java.nio.charset.Charset utf = java.nio.charset.StandardCharsets.UTF_8;
            Licenses all = new Licenses(new String(java.nio.file.Files.readAllBytes(new File(a[1]).toPath()), utf));
            java.util.Map<String, Object> out = new java.util.LinkedHashMap<>();
            List<Object> files = new ArrayList<>();
            for (Licenses.Part p : all.parts) {
                files.add(p.file);
            }
            List<Object> texts = new ArrayList<>();
            for (Licenses.Part p : all.texts) {
                texts.add(p.name + "|" + p.file);
            }
            out.put("texts", texts);
            out.put("terms", all.terms);
            File kept = new File(a[1] + ".accepted");
            List<Object> before = new ArrayList<>();
            before.add(Licenses.accepted(kept));
            Licenses.accept(kept, 12);
            before.add(Licenses.accepted(kept));
            java.nio.file.Files.write(kept.toPath(), "x".getBytes(utf));
            before.add(Licenses.accepted(kept));
            java.nio.file.Files.delete(kept.toPath());
            out.put("accepted", before);
            out.put("about", all.about());
            out.put("files", files);
            out.put("pieces", new ArrayList<Object>(Licenses.pieces(new String(java.nio.file.Files.readAllBytes(new File(a[2]).toPath()), utf), 4000)));
            new java.io.PrintStream(System.out, true, "UTF-8").print(Json.write(out));
        } else if (a[0].equals("start")) {  // FOLDER VERSION: stale, then the values
            System.out.println("stale|" + StartValues.stale(new File(a[1]), a[2].isEmpty() ? null : a[2]));
            try {
                for (java.util.Map.Entry<String, String> e : StartValues.read(new File(a[1])).entrySet()) {
                    System.out.println(e.getKey() + "|" + e.getValue());
                }
            } catch (java.io.IOException e) {
                System.out.println("refused|" + e.getMessage());
            }
        } else if (a[0].equals("content")) {   // FOLDER: chapters, music, progress; then what the names NAME ... are
            ContentList list = new ContentList(new File(a[1]));
            ModList mods = new ModList(new File(a[1]), null);
            for (ContentList.Entry e : list.chapters) {
                System.out.println("chapter|" + e.id + "|" + e.title + "|" + e.chapter + "|" + e.on + "|" + e.problem + "|" + ContentList.missing(e, mods));
            }
            for (ContentList.Entry e : list.music) {
                System.out.println("music|" + e.id + "|" + e.title + "|" + e.tracks + "|" + e.on + "|" + e.problem + "|" + e.rom);
            }
            System.out.println("progress|" + ContentList.progressText(new File(a[1])));
            System.out.println("share|" + Math.round(ContentList.progressShare(new File(a[1])) * 1000));
            for (int n = 2; n < a.length; n++) {
                System.out.println("name|" + ContentList.ours(a[n]) + "|" + ContentList.notHere(a[n]));
            }
        } else if (a[0].equals("fetch")) {   // PORT FILE|- MOST STOP-AFTER URL HOST ...: ModFetch against the test's own server, which stands for every host
            String base = "http://127.0.0.1:" + a[1];
            long[] seen = {0};
            long after = Long.parseLong(a[4]);
            ModFetch from = new ModFetch(url -> (java.net.HttpURLConnection) new java.net.URL(base + "/" + url.getHost() + url.getPath()).openConnection(),
                    java.util.Arrays.asList(a).subList(6, a.length), () -> after >= 0 && seen[0] > after);
            System.out.print(Json.write(from.get(a[5], java.util.Collections.singletonMap("X-Test", "yes"), Long.parseLong(a[3]), a[2].equals("-") ? null : new File(a[2]), 2000,
                    n -> seen[0] = n)));
        } else if (a[0].equals("fetch_all")) {   // PORT URL ...: a whole look
            String base = "http://127.0.0.1:" + a[1];
            List<Object> ask = new ArrayList<>();
            for (int n = 2; n < a.length; n++) {
                java.util.Map<String, Object> one = new java.util.LinkedHashMap<>();
                one.put("url", a[n]);
                one.put("headers", new java.util.LinkedHashMap<String, Object>());
                ask.add(one);
            }
            System.out.print(Json.write(new ModFetch(url -> (java.net.HttpURLConnection) new java.net.URL(base + "/" + url.getHost() + url.getPath()).openConnection(),
                    java.util.Arrays.asList("a.test"), () -> false).all(ask, 1000, 2000, n -> { })));
        } else if (a[0].equals("extras")) {   // JSON-FILE: the pages' words for the Mod Loader's answers
            java.util.Map<?, ?> all = Extras.map(Json.read(new String(java.nio.file.Files.readAllBytes(new File(a[1]).toPath()), java.nio.charset.StandardCharsets.UTF_8)));
            java.util.Map<String, Object> out = new java.util.LinkedHashMap<>();
            List<Object> said = new ArrayList<>();
            for (Object p : Extras.list(all.get("profiles"))) {
                said.add(Extras.profile(Extras.map(p)));
            }
            out.put("profiles", said);
            out.put("overlaps", Extras.overlaps(all));
            said = new ArrayList<>();
            for (Object p : Extras.list(all.get("pairs"))) {
                said.add(Extras.overlap(Extras.map(p)));
            }
            out.put("pairs", said);
            said = new ArrayList<>();
            for (Object m : Extras.list(all.get("versions"))) {
                java.util.Map<?, ?> result = Extras.map(Extras.map(all.get("results")).get(Extras.map(m).get("id")));
                said.add(java.util.Arrays.<Object>asList(Extras.update(Extras.map(m), result), Extras.download(Extras.map(m), result)));
            }
            out.put("versions", said);
            said = new ArrayList<>();
            for (String[] one : Extras.order(all)) {
                said.add(java.util.Arrays.<Object>asList(one[0], one[1], one[2]));
            }
            out.put("order", said);
            out.put("tracks", Extras.tracks(all));
            out.put("cues", Extras.cues(all));
            out.put("picked", java.util.Arrays.<Object>asList(Extras.picked(all, ""), Extras.picked(all, "BGM_1"), Extras.picked(all, "BGM_GONE")));
            System.out.print(Json.write(out));
        } else if (a[0].equals("keys")) {   // FOLDER: the keys of the mods that are in the start
            for (ModList.Key k : new ModList(new File(a[1]), null).keys(StartValues.mods(new File(a[1])))) {
                System.out.println(k.key + "|" + k.name + "|" + k.what);
            }
        } else if (a[0].equals("options")) {   // FOLDER ID [OPTION INDEX | defaults -] ...: the mod's options after the changes
            for (int n = 3; n + 1 < a.length; n += 2) {
                ModList list = new ModList(new File(a[1]), null);
                ModList.Mod mod = list.byId(a[2]);
                if (a[n].equals("defaults")) {
                    list.defaults(mod);
                }
                for (ModList.Option o : mod.options) {
                    if (a[n].equals(o.id)) {
                        list.choose(mod, o, Integer.parseInt(a[n + 1]));
                    }
                }
            }
            ModList.Mod mod = new ModList(new File(a[1]), null).byId(a[2]);
            for (ModList.Option o : mod == null ? new ArrayList<ModList.Option>() : mod.options) {
                System.out.println(o.id + "|" + o.label + "|" + o.names.get(o.chosen) + "|" + o.names.get(o.standard) + "|" + o.keyboard);
            }
        } else if (a[0].equals("mods")) {   // FOLDER [on|off|up|down ID] ...: the list after the changes
            File ours = new File(a[1], "ours");
            ModList list = new ModList(new File(a[1]), ours);
            for (int n = 2; n + 1 < a.length; n += 2) {
                ModList.Mod mod = null;
                for (ModList.Mod m : list.mods) {
                    mod = a[n + 1].equals(m.id) ? m : mod;
                }
                try {
                    if (a[n].equals("on") || a[n].equals("off")) {
                        System.out.println("also|" + String.join(",", list.turn(mod, a[n].equals("on"))));
                    } else {
                        list.move(mod, a[n].equals("up") ? -1 : 1);
                    }
                } catch (java.io.IOException e) {
                    System.out.println("refused|" + e.getMessage());
                }
            }
            for (String title : new ModList(new File(a[1]), ours).partOfGame) {
                System.out.println("part|" + title);
            }
            for (ModList.Mod m : new ModList(new File(a[1]), ours).mods) {
                System.out.println("mod|" + m.id + "|" + m.on + "|" + m.problem + "|" + m.ours);
                if (!m.gameText.isEmpty()) {
                    System.out.println("text|" + m.id + "|" + m.gameText);
                }
            }
        }
    }

    /** What FilesActivity does with a save zip, without its screen. */
    private static void saves(File files, String[] a) throws Exception {
        int[] steps = {0};
        SaveChange.step = () -> steps[0]++;
        for (String o : a) {
            if (o.startsWith("room=")) {
                SaveChange.room = f -> Long.parseLong(o.substring(5));
            } else if (o.startsWith("fail=") || o.startsWith("die=")) {
                int at = Integer.parseInt(o.substring(o.indexOf('=') + 1));
                SaveChange.step = () -> {
                    if (++steps[0] == at) {
                        if (o.startsWith("die=")) {
                            Runtime.getRuntime().halt(9);
                        }
                        throw new IllegalStateException("the test lets it fail");
                    }
                };
            }
        }
        File work = new File(files, SaveChange.WORK);
        try {
            if (a[2].equals("export")) {
                try (java.io.FileOutputStream out = new java.io.FileOutputStream(a[3])) {
                    System.out.print(SaveZip.write(out, new File(files, "OpenHoD")));
                }
            } else if (a[2].equals("bring")) {
                SaveChange.deleteAll(work);
                SaveZip zip;
                try (java.io.FileInputStream in = new java.io.FileInputStream(a[3])) {
                    zip = SaveZip.unpack(in, work, (n, b) -> { });
                }
                SaveChange change = new SaveChange(files, work, zip.times);
                if (a[4].equals("ask")) {
                    System.out.print(change.asks() ? change.question(zip.game) : "no question");
                } else {
                    java.util.List<String> more = java.util.Arrays.asList(a).subList(5, a.length);
                    change.keep(a[4].equals("replace"));
                    change.mark(more.contains("loader"), more.contains("makes"));
                    System.out.print(change.put() + (more.contains("say") ? "|" + change.told() + "|" + change.bringsDlc() : ""));
                }
            } else if (a[2].equals("put")) {
                SaveChange.deleteAll(work);
                SaveChange.putBack(files, a[3], work);
            } else if (a[2].equals("copies")) {
                for (String name : SaveChange.all(files)) {
                    System.out.println(name + "|" + SaveChange.about(files, name).replace('\n', ' '));
                }
            } else {
                System.out.print(SaveChange.halfDone(files));
                SaveChange.recover(files);
            }
        } catch (java.io.IOException e) {
            System.out.print("REFUSED " + e.getMessage());
        }
        SaveChange.deleteAll(work);
        System.err.print(steps[0]);
    }

    /** "812.5", or "X+3" / "stick-9.5": so many mm from that control's middle. */
    private static double place(TouchArea t, String text, boolean x) {
        for (TouchArea.Control c : t.controls) {
            if (text.startsWith(c.name) && (text.length() == c.name.length() || "+-".indexOf(text.charAt(c.name.length())) >= 0)) {
                String rest = text.substring(c.name.length());
                return (x ? c.x : c.y) + (rest.isEmpty() ? 0 : Double.parseDouble(rest) * t.unit);
            }
        }
        return Double.parseDouble(text);
    }

    private static PhoneSettings.Item item(String key) {
        for (PhoneSettings.Group g : PhoneSettings.GROUPS) {
            for (PhoneSettings.Item i : g.items) {
                if (i.keys[0].equals(key)) {
                    return i;
                }
            }
        }
        throw new IllegalArgumentException(key);
    }
}
