"""Offline checks for the OpenHoD fork's Game settings page (gamesettings.py), the fork's launch command and its v0.14
instance files (OPENHOD_LAUNCHER_SPEC.md 2.1, 3.1, 3.2). A stand-in fork folder in a temp folder; nothing is started.
  py -3 -I tools/modloader/test_gamesettings.py"""
import json
import os
import shutil
import sys
import tempfile
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import gamepaths  # noqa: E402
from modloader import gamesettings as G  # noqa: E402
from modloader import instances as I  # noqa: E402

os.environ.setdefault("HOD_ROOM_SERVER", "http://127.0.0.1:9")   # (room codes can be chosen: their settings are in every round trip)
FAILS = []


def check(c, what):
    print(("ok   " if c else "FAIL ") + what)
    if not c:
        FAILS.append(what)


def fork(tmp, toml=None):
    exe = os.path.join(tmp, "OpenHoD.exe")
    open(exe, "wb").write(b"MZ")
    json.dump({"version": "x", "mod_host_api": 2, "features": [G.ONLINE_FEATURE, G.CODES_FEATURE, G.VOICES_FEATURE]}, open(os.path.join(tmp, "hodfork.json"), "w"))
    if toml is not None:
        open(os.path.join(tmp, "OpenHoD.toml"), "w", encoding="utf-8", newline="").write(toml)
    return exe


def sample(it):
    t = it["type"]
    if t == "bool":
        return True
    if t == "choice":
        return it["choices"][-1][0]
    if t == "int":
        return it.get("min", 0) + 1
    if t == "float":
        return min(2.5, it.get("max", 2.5))
    return "v-" + it["key"].replace(".", "_")


def toml_of(tmp):
    with open(os.path.join(tmp, "OpenHoD.toml"), "rb") as f:
        return tomllib.load(f)


def test_roundtrip(label, start):
    print("-- every setting round-trips on " + label)
    tmp = tempfile.mkdtemp()
    try:
        exe = fork(tmp, start)
        every = {k: sample(it) for k, it in G.SETTINGS.items()}
        G.write(exe, every)
        got = {it["key"]: it["value"] for g in G.read(exe)["groups"] for it in g["items"]}
        bad = [k for k, v in every.items() if got[k] != v]
        check(not bad, "all %d values read back (%s)" % (len(every), bad[:3]))
        d = toml_of(tmp)
        check(d["ui"]["fullscreen"] is True and d["gpu"]["xenos"]["swap_post_effect"] == "v-gpu_xenos_swap_post_effect"
              and d["remap"]["a"] == "None", "the file holds the scoped tables ([ui], [gpu.xenos], [remap])")
        text = open(os.path.join(tmp, "OpenHoD.toml"), encoding="utf-8").read()
        import re
        check(not re.search(r"^(fullscreen|user_language|vsync|merge_controllers|remap_a|show_fps|keybind_a)\s*=",
                                re.split(r"^\[", text, maxsplit=1, flags=re.M)[0], re.M),
              "no v0.8 flat line left beside a v0.14 one")
        G.write(exe, {k: None for k in every})
        got = {it["key"]: it["set"] for g in G.read(exe)["groups"] for it in g["items"]}
        check(not any(got.values()), "every setting taken out again")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_shader_precompile():
    print("-- the shader pre-compile: on by default, off is written into [gpu]")
    tmp = tempfile.mkdtemp()
    try:
        exe = fork(tmp, "")
        page = G.read(exe)
        storage = next(g for g in page["groups"] if g["id"] == "storage")
        items = {it["key"]: it for it in storage["items"]}
        check(items.get("gpu.precompile_shaders", {}).get("default") is True
              and items.get("gpu.precompile_overlay", {}).get("default") is True,
              "both keys on the Saves and shader cache group, default on")
        check(items["gpu.precompile_overlay"].get("needs") == "gpu.precompile_shaders", "the overlay needs the pre-compile")
        G.write(exe, {"gpu.precompile_shaders": False, "gpu.precompile_overlay": False})
        d = toml_of(tmp)
        check(d["gpu"]["precompile_shaders"] is False and d["gpu"]["precompile_overlay"] is False,
              "[gpu] precompile_shaders = false and precompile_overlay = false in the file")
        G.write(exe, {"gpu.precompile_shaders": None})
        check("precompile_shaders" not in toml_of(tmp).get("gpu", {}), "taken out again (the game's default: on)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_discord():
    print("-- Discord's switches: on the Online group (Windows), on by default, no part of how a start goes online")
    if os.name != "nt":
        check(not any(k.startswith("harmony.discord") for k in G.SETTINGS), "none where the game can't talk to Discord")
        return
    tmp = tempfile.mkdtemp()
    try:
        exe = fork(tmp, "")
        was = os.environ.pop("HOD_ROOM_SERVER", None)
        from hodlib import roomserver
        real, roomserver.URL = roomserver.URL, ""
        waits = {it["key"]: it for g in G.read(exe)["groups"] if g["id"] == "online" for it in g["items"]}
        roomserver.URL = real
        check("harmony.discord_codes" not in waits and all(c[0] != "code" for c in waits["online.play"]["choices"]),
              "while our room server has no address: room codes can't be chosen, no switch for them")
        os.environ["HOD_ROOM_SERVER"] = "http://127.0.0.1:9"
        items = {it["key"]: it for g in G.read(exe)["groups"] if g["id"] == "online" for it in g["items"]}
        os.environ.pop("HOD_ROOM_SERVER") if was is None else os.environ.update(HOD_ROOM_SERVER=was)
        check(items.get("harmony.discord_presence", {}).get("default") is True and items.get("harmony.discord_mods", {}).get("default") is True,
              "both there, on")
        check(items["harmony.discord_codes"]["default"] is False and [c[0] for c in items["online.play"]["choices"]] == ["off", "code", "steam", "direct"], "Discord's for room codes: there, off")
        json.dump({"version": "x", "mod_host_api": 2, "features": [G.ONLINE_FEATURE]}, open(os.path.join(tmp, "hodfork.json"), "w"))
        old = {it["key"]: it for g in G.read(exe)["groups"] if g["id"] == "online" for it in g["items"]}
        check("harmony.discord_codes" not in old and all(c[0] != "code" for c in old["online.play"]["choices"]), "a build without room codes: neither the choice nor that switch")
        G.write(exe, {"harmony.discord_mods": False})
        check(toml_of(tmp) == {"harmony": {"discord_mods": False}}, "[harmony] discord_mods = false in the file")
        saved = G.saved_online(exe)
        check(saved["set"] == set() and not any(k.startswith("discord") for k in saved), "saved_online holds online.* only")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_texture_colors():
    print("-- texture colors: automatic without a line, three words in the file, next start")
    tmp = tempfile.mkdtemp()
    try:
        exe = fork(tmp, "")
        item = next(it for g in G.read(exe, False)["groups"] for it in g["items"] if it["key"] == "gpu.xenos.block_colors")
        check(item["default"] == "auto" and item["restart"] and not item["set"], "automatic by default, next start")
        for value in ("exact", "packed", "auto"):
            G.write(exe, {"gpu.xenos.block_colors": value})
            check(toml_of(tmp)["gpu"]["xenos"]["block_colors"] == value, "[gpu.xenos] block_colors = %s" % value)
        try:
            G.write(exe, {"gpu.xenos.block_colors": "low"})
            check(False, "another word is refused")
        except G.SettingsError:
            check(True, "another word is refused")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_character_voices():
    with tempfile.TemporaryDirectory() as tmp:
        exe = os.path.join(tmp, "OpenHoD.exe")
        open(exe, "wb").close()

        def row(features):
            with open(os.path.join(tmp, "hodfork.json"), "w") as f:
                json.dump({"version": "x", "mod_host_api": 2, "features": features}, f)
            return [it for g in G.read(exe)["groups"] for it in g["items"] if it["key"] == G.CHARACTER_VOICES]
        check(row([]) == [], "Character voices: not there for an OpenHoD that doesn't know it")
        it = row([G.VOICES_FEATURE])[0]
        check([c[1] for c in it["choices"]] == ["Default", "Local", "Everywhere"] and it["default"] == "default" and it["value"] is None,
              "Character voices: Default, Local, Everywhere; Default from the start")
        for value in ("local", "everywhere", "default"):
            G.write(exe, {G.CHARACTER_VOICES: value})
            check(row([G.VOICES_FEATURE])[0]["value"] in (value, None if value == "default" else value) and
                  toml_of(tmp).get("harmony", {}).get("character_voices", "default") == value, "Character voices: %s is written" % value)
        try:
            G.write(exe, {G.CHARACTER_VOICES: "loud"})
            check(False, "Character voices: another word is refused")
        except G.SettingsError:
            check(True, "Character voices: another word is refused")


def test_output_device():
    print("-- the output device: this PC's devices, the chosen one also while it is not connected")
    from modloader import instances
    old = instances.output_devices, instances.device_name
    here = [{"id": "{0.0.0.00000000}.{aa}", "name": "Headphones"}, {"id": "{0.0.0.00000000}.{bb}", "name": "TV (2)"}]
    instances.output_devices, instances.device_name = lambda: here, lambda i: "Old headset" if i.endswith("{cc}") else ""
    tmp = tempfile.mkdtemp()
    try:
        exe = fork(tmp, "")
        item = lambda: next(it for g in G.read(exe, False)["groups"] for it in g["items"] if it["key"] == G.OUTPUT_DEVICE)
        check(item()["type"] == "choice" and [c[1] for c in item()["choices"]] == ["Headphones", "TV (2)"] and not item()["set"]
              and "restart" not in item(), "a choice of the PC's devices, Default without a line, taken by a running game")
        G.write(exe, {G.OUTPUT_DEVICE: here[1]["id"]})
        check(toml_of(tmp)["apu"]["output_device"] == here[1]["id"], "[apu] output_device = the id, as the game writes it")
        check(item()["set"] and item()["value"] == here[1]["id"] and "note" not in item(), "shown")
        G.write(exe, {G.OUTPUT_DEVICE: "{0.0.0.00000000}.{CC}".lower()})
        it = item()
        check(it["choices"][-1] == ["{0.0.0.00000000}.{cc}", "Old headset (not connected)"] and "not connected" in it["note"]
              and it["value"] == it["choices"][-1][0], "one that is gone stays chosen and says so")
        G.write(exe, {"gpu.vsync": True, G.OUTPUT_DEVICE: it["value"]})
        check(toml_of(tmp)["apu"]["output_device"] == it["value"], "saving the page again keeps it")
        G.write(exe, {G.OUTPUT_DEVICE: "Headphones"})
        check(item()["value"] == here[0]["id"] and len(item()["choices"]) == 2, "a name in the file is that device")
        for text in ('output_device = ""', 'output_device = "default"'):   # (the game's own line for Default)
            with open(os.path.join(tmp, "OpenHoD.toml"), "w", encoding="utf-8") as f:
                f.write("[apu]\n%s\n" % text)
            check(not item()["set"] and "note" not in item(), "%s is Default" % text)
        G.write(exe, {G.OUTPUT_DEVICE: ""})
        check("output_device" not in toml_of(tmp).get("apu", {}), "Default takes the line out")
    finally:
        instances.output_devices, instances.device_name = old
        shutil.rmtree(tmp, ignore_errors=True)


def test_graphics_api():
    print("-- the graphics API: Vulkan's failures shown, kept by other saves, cleared when it is chosen again")
    if os.name != "nt":
        return
    tmp = tempfile.mkdtemp()
    try:
        exe = fork(tmp, "")
        item = lambda running=False: next(it for g in G.read(exe, running)["groups"] for it in g["items"] if it["key"] == "gpu.driver")
        trials = lambda: sorted(n for n in os.listdir(tmp) if n.startswith("gpu-trial-"))

        def leave(name, text="trying"):
            with open(os.path.join(tmp, name), "w") as f:
                f.write(text + "\n")
        check(item()["default"] == "d3d12" and item()["restart"] and not item()["set"], "Direct3D 12 by default, next start")
        G.write(exe, {"gpu.driver": "vulkan"})
        check(toml_of(tmp)["gpu"]["driver"] == "vulkan" and "note" not in item(), "[gpu] driver = vulkan, no failure")
        leave("gpu-trial-vulkan-1-1.txt")
        check("note" not in item(), "one dead start is no failure yet")
        leave("gpu-trial-vulkan-2-2.txt")
        check("note" in item() and [G.VULKAN_RETRY, "Vulkan: try it again"] in item()["choices"], "two are, with a way back")
        check("note" not in item(True) and len(G.SETTINGS["gpu.driver"]["choices"]) == 2, "not while the game runs")
        G.write(exe, {"gpu.vsync": False, "gpu.driver": "vulkan"})
        check(len(trials()) == 2, "saving the page again keeps the record")
        G.write(exe, {"gpu.driver": G.VULKAN_RETRY})
        check(not trials() and toml_of(tmp)["gpu"]["driver"] == "vulkan" and "note" not in item(), "try again clears it")
        fresh = os.path.join(tmp, "gpu-fresh-vulkan.txt")
        check(os.path.isfile(fresh), "and tells the game not to trust its kept pipelines")
        os.remove(fresh)
        G.write(exe, {"gpu.driver": "d3d12"})
        G.write(exe, {"gpu.driver": "vulkan"})
        check(not os.path.exists(fresh), "not without a failure")
        leave("gpu-trial-vulkan-3-3.txt", "lost")
        leave("gpu-trial-other-4-4.txt")
        check("note" in item(), "a lost card is a failure at once")
        G.write(exe, {"gpu.driver": "d3d12"})
        check(len(trials()) == 2 and "note" not in item(), "Direct3D 12 chosen: no note, the record stays")
        G.write(exe, {"gpu.driver": "vulkan"})
        check(trials() == ["gpu-trial-other-4-4.txt"], "Vulkan chosen again clears its own files only")
        try:
            G.write(exe, {"gpu.driver": "metal"})
            check(False, "an unknown API is refused")
        except G.SettingsError:
            check(True, "an unknown API is refused")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_graphics_keys():
    print("-- graphics keys (OPENHOD_GRAPHICS_MENU.md 7): frame rate, present scaling/filter/sharpness, art filter")
    tmp = tempfile.mkdtemp()
    try:
        exe = fork(tmp, "")
        items = {it["key"]: it for g in G.read(exe)["groups"] for it in g["items"]}
        check(items["gpu.vblank_rate"].get("needs") is None, "the frame rate no longer needs vsync")
        check([c[0] for c in items["gpu.vblank_rate"]["choices"]] == [30, 60, 120, 1000], "frame rate 30 60 120 1000 (Unlimited)")
        check(items["gpu.vblank_rate"]["choices"][-1][1] == "Unlimited", "1000 is labelled Unlimited")
        check([c[0] for c in items["gpu.xenos.present_scaling"]["choices"]] == ["fit", "integer", "stretch"], "present_scaling values")
        check([c[0] for c in items["gpu.xenos.present_filter"]["choices"]] == ["bilinear", "nearest", "sharp_bilinear", "fsr1"],
              "present_filter values")
        check([c[0] for c in items["gpu.texture_filter"]["choices"]] == ["game", "nearest", "bilinear"], "texture_filter values")
        G.write(exe, {"gpu.vsync": False, "gpu.vblank_rate": 1000, "gpu.xenos.present_scaling": "integer",
                      "gpu.xenos.present_filter": "fsr1", "gpu.xenos.present_sharpness": 0.5, "gpu.texture_filter": "nearest"})
        d = toml_of(tmp)
        check(d["gpu"]["vsync"] is False and d["gpu"]["vblank_rate"] == 1000 and d["gpu"]["texture_filter"] == "nearest",
              "[gpu] vsync, vblank_rate and texture_filter written together")
        x = d["gpu"]["xenos"]
        check(x["present_scaling"] == "integer" and x["present_filter"] == "fsr1" and x["present_sharpness"] == 0.5,
              "[gpu.xenos] present_* written")
        for bad in ({"gpu.xenos.present_scaling": "zoom"}, {"gpu.xenos.present_filter": "lanczos"},
                    {"gpu.xenos.present_sharpness": 3}, {"gpu.texture_filter": "trilinear"}, {"gpu.vblank_rate": 90}):
            try:
                G.write(exe, bad)
                check(False, "refused: %s" % bad)
            except G.SettingsError:
                check(True, "refused: %s" % bad)
        G.write(exe, {"gpu.vblank_rate": None, "gpu.texture_filter": None})
        d = toml_of(tmp)
        check("vblank_rate" not in d["gpu"] and "texture_filter" not in d["gpu"] and d["gpu"]["xenos"]["present_filter"] == "fsr1",
              "blank takes a key out; the others stay")
        # an old file (vsync off, rate 0) reads back untouched: the page shows its value, doesn't rewrite it
        exe2 = fork(tmp, "[gpu]\nvsync = false\nvblank_rate = 0\n")
        v = {it["key"]: it for g in G.read(exe2)["groups"] for it in g["items"]}["gpu.vblank_rate"]
        check(v["set"] and v["value"] == 0, "an old vblank_rate = 0 is read as set (the page leaves it alone)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_old_names_and_comments():
    print("-- v0.8 lines go, comments and other tables stay, bad input refused")
    tmp = tempfile.mkdtemp()
    try:
        exe = fork(tmp, '# mine\nfullscreen = true\nuser_language = 2\n"gpu.vsync" = false\nnetplay_name = "Me"\n'
                        '\n[title]\ngame_root = "G"   # data\n')
        G.write(exe, {"ui.fullscreen": False, "kernel.user_language": 1, "gpu.vsync": True})
        text = open(os.path.join(tmp, "OpenHoD.toml"), encoding="utf-8").read()
        d = toml_of(tmp)
        check(d["ui"]["fullscreen"] is False and d["kernel"]["user_language"] == 1 and d["gpu"]["vsync"] is True,
              "v0.14 values written")
        check("fullscreen = true" not in text and "user_language = 2" not in text and '"gpu.vsync"' not in text,
              "the flat v0.8 and dotted lines with the same meaning are gone")
        check("# mine" in text and 'netplay_name = "Me"' in text and 'game_root = "G"   # data' in text,
              "comments, other keys and tables kept")
        before = open(os.path.join(tmp, "OpenHoD.toml"), encoding="utf-8").read()
        for bad in ({"gpu.vblank_rate": 45}, {"ui.window_width": 10}, {"nope.x": 1}, {"ui.fullscreen": "yes"},
                    {"remap.a": "Z"}, {"harmony.aspect_ratio": "a\nb"}):
            try:
                G.write(exe, bad)
                check(False, "refused: %s" % bad)
            except G.SettingsError:
                pass
        check(open(os.path.join(tmp, "OpenHoD.toml"), encoding="utf-8").read() == before,
              "a wrong value leaves the file untouched")
        open(os.path.join(tmp, "OpenHoD.toml"), "w").write("this is [not toml\n")
        try:
            G.write(exe, {"ui.fullscreen": True})
            check(False, "an unreadable file is left alone")
        except G.SettingsError:
            check(open(os.path.join(tmp, "OpenHoD.toml")).read() == "this is [not toml\n", "an unreadable file is left alone")
        os.remove(os.path.join(tmp, "OpenHoD.toml"))
        check(G.first_setup(exe) and toml_of(tmp)["harmony"] == {"save_location": "install"}, "first setup makes a file")
        check(not G.first_setup(exe), "first setup leaves an existing file")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_save_folder():
    print("-- the effective save folder")
    tmp = tempfile.mkdtemp()
    try:
        exe = fork(tmp, "")
        docs = os.path.join(gamepaths.documents_folder(), "OpenHoD Saves")
        check(G.effective_save_folder(exe) == docs, "default of a build without the rule: Documents\\OpenHoD Saves")
        G.write(exe, {"harmony.save_location": "install"})
        check(G.effective_save_folder(exe) == os.path.join(tmp, "user"), "install: <exe>\\user")
        G.write(exe, {"harmony.save_location": "D:/saves"})
        check(G.effective_save_folder(exe) == os.path.normpath("D:/saves"), "a folder")
        open(os.path.join(tmp, "OpenHoD.toml"), "w").write('[app]\nuser_root = "U"\n[harmony]\nsave_location = "install"\n')
        check(G.effective_save_folder(exe) == os.path.join(tmp, "U"), "[app] user_root wins")
        os.makedirs(os.path.join(tmp, "U", "0000000000000000"))
        open(os.path.join(tmp, "U", "0000000000000000", "f"), "w").write("x")
        out = G.backup_saves(exe, os.path.join(tmp, "bk"), "s1")
        check(os.path.isfile(os.path.join(out, "0000000000000000", "f")), "backup copies the folder")
        try:
            G.copy_saves(os.path.join(tmp, "U"), os.path.join(tmp, "bk"))
            check(False, "copy into a folder with files refused")
        except G.SettingsError:
            check(True, "copy into a folder with files refused")
        G.copy_saves(os.path.join(tmp, "U"), os.path.join(tmp, "new"))
        check(os.path.isfile(os.path.join(tmp, "new", "0000000000000000", "f")), "copy to a new folder")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_launch_command():
    print("-- the fork's launch command")
    tmp = tempfile.mkdtemp()
    try:
        exe = fork(tmp, "")
        paths = {"exe": exe, "game_data": r"C:\gd", "content_root": r"C:\content", "layout": "player"}
        cmd = gamepaths.launch_command(paths)
        check(cmd == [exe, "--title.game_root=C:\\gd", "--title.update_root=C:\\gd"],
              "scoped --title.* names and no --app.user_root for instance 1 (%s)" % cmd[1:])
        check(gamepaths.launch_command(paths, keys=True)[1] == "--hid.mnk_mode=true", "keys: --hid.mnk_mode")
        data, update = os.path.join(tmp, "assets"), os.path.join(tmp, "update")
        for d in (data, update):
            os.makedirs(d)
        open(gamepaths.game_config_path(exe), "w", encoding="utf-8").write('[title]\ngame_root = "assets"\nupdate_root = "update"\n')
        roots = lambda: gamepaths.launch_command({"exe": exe, "game_data": data})[1:]
        check(roots() == ["--title.game_root=" + data, "--title.update_root=" + data], "a folder named for the update without one in it: the game's")
        open(os.path.join(update, "default.xexp"), "wb").close()
        check(roots() == ["--title.game_root=" + data, "--title.update_root=" + update], "title update 2 in a folder of its own is told to the game")
        open(os.path.join(data, "default.xexp"), "wb").close()
        check(roots() == ["--title.game_root=" + data, "--title.update_root=" + data], "in the game's folder: that one counts")
        os.remove(os.path.join(tmp, "hodfork.json"))
        stock = gamepaths.launch_command(paths)
        check("--game_data_root=C:\\gd" in stock and "--user_data_root=C:\\content" in stock, "a stock build keeps the v0.8 names")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_instance_files():
    print("-- v0.14 instance files")
    tmp = tempfile.mkdtemp()
    try:
        exe = fork(tmp, '[ui]\nfullscreen = true\n[harmony]\nsave_location = "install"\n')
        main = open(os.path.join(tmp, "OpenHoD.toml"), encoding="utf-8").read()
        t = I.fork_instance_toml(main, 2, True)
        d = tomllib.loads(t)
        check(d["ui"]["fullscreen"] is False and d["hid"]["drivers"] == "xinput" and d["harmony"]["save_location"] == "install",
              "windowed, xinput for own pads, the rest of the player's file kept")
        check("netplay" not in t and "input_backend" not in t and "log_file" not in t, "no v0.8 netplay_*, input_backend or log_file keys")
        d = tomllib.loads(I.fork_instance_toml('[hid]\ndrivers = "sdl3"\n', 3, False))
        check("drivers" not in d.get("hid", {}), "own pads off: no hid.drivers override")
        open(os.path.join(tmp, "OpenHoD.toml"), "wb").write(b"\xef\xbb\xbf" + main.encode())   # (a BOM from an old Notepad)
        content, data = os.path.join(tmp, "content"), os.path.join(tmp, "ld")
        os.makedirs(content)
        folder = I.prepare(data, 3, exe, content, True)
        check(tomllib.load(open(os.path.join(folder, "OpenHoD.toml"), "rb"))["ui"]["fullscreen"] is False,
              "prepare writes the instance's v0.14 file for a fork")
        cmd = I.start_cmd([exe, "--title.game_root=G", "--app.user_root=X"], folder)
        check(cmd.count("--app.user_root=" + os.path.join(folder, "user")) == 1 and "--app.user_root=X" not in cmd
              and "--app.config_file=" + os.path.join(folder, "OpenHoD.toml") in cmd
              and "--app.log_root=" + folder in cmd and "--log.file_name=" + os.path.join(folder, "OpenHoD.log") in cmd, "instance command: own user, config and log")
        env = I.launcher_env(I.start_env({}, 3, folder, {"own_pads": True, "devices": {}}))
        check(env["HOD_LAUNCHER"] == "1" and len(env["HOD_LAUNCH_ID"]) == 32 and env["HOD_INSTANCE"] == "3", "launcher variables")
        check(I.online_note(exe) == "", "no netplay_enabled warning on a fork")
        i_env, i_args = I.play_extras({"devices": {}, "own_pads": True}, exe)
        check(i_env == {"HOD_PAD": "1"} and i_args == [], "instance 1 on a fork: no --input_backend")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_endpoints():
    print("-- the page's functions (a stand-in fork, the game closed then running)")
    from modloader import modloader as M
    from hodlib import chapterpack
    tmp = tempfile.mkdtemp()
    saved = (M.config, M.game_running, M._store)
    try:
        exe = fork(tmp, "")
        stored = {}
        M.config = lambda: {"exe": exe, "content_root": "C:\\old"}
        M._store = lambda n, o: stored.__setitem__(n, o)
        M.game_running = lambda: False
        v = M.game_settings_view()
        check(v["fork"] and len(v["groups"]) == 7 and not v["running"], "the view of a fork")
        r = M.game_settings_save({"ui.fullscreen": True, "harmony.save_location": "install"})
        check(r["ok"] and toml_of(tmp)["ui"]["fullscreen"] is True and stored["config.json"]["content_root"] == os.path.join(tmp, "user"),
              "save writes the file and moves the Mod Loader's content folder with the save location")
        M.game_running = lambda: True
        check(M.game_settings_view()["running"], "the view says it is running")
        try:
            M.game_settings_save({"ui.fullscreen": False})
            check(False, "read-only while the game runs")
        except chapterpack.PackError:
            check(toml_of(tmp)["ui"]["fullscreen"] is True, "read-only while the game runs")
        os.remove(os.path.join(tmp, "hodfork.json"))
        check(M.game_settings_view()["fork"] is False, "a stock build has no page")
    finally:
        M.config, M.game_running, M._store = saved
        shutil.rmtree(tmp, ignore_errors=True)


test_roundtrip("a v0.14 file", "[ui]\nfullscreen = false\n")
test_roundtrip("a v0.8 file", 'fullscreen = true\nuser_language = 2\nvsync = false\nmerge_controllers = true\nremap_a = "B"\nshow_fps = true\n')
test_roundtrip("an empty file", "")
test_old_names_and_comments()
test_shader_precompile()
test_texture_colors()
test_discord()
test_character_voices()
test_output_device()
test_graphics_api()
test_graphics_keys()
test_save_folder()
test_launch_command()
test_instance_files()
test_endpoints()
print("\n%d failure(s)" % len(FAILS))
sys.exit(1 if FAILS else 0)
