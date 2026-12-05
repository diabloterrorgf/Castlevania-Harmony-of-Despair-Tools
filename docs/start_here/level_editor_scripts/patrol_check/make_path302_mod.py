"""Owed game test 302's test mod (ENEMY_PATROL_PATHS.md §8; DEV ONLY, never shipped): "zz-path-enemy", two Bat clones
whose scripts follow the patrol paths a level links to them through hod.enemy_path:

  * DLL_ZzPtL (slot 0x86A00000) declared as enemy "lpath", think instead, driven by path302/lpath.lua
    (hod.enemy_path(e) -> hod.enemy_move; not flying: vy 0);
  * DLL_ZzPtW (slot 0x86B00000) declared as enemy "wpath", think instead, driven by path302/wpath.c built to WASM
    (enemy_path(e, 0, flying 1, dst) -> enemy_move).

Both clones copy the Bat's sheets from the player's DLC 04 (module-clone "art": "template"), as
tools/make_test_wasm_enemy_mod.py's bat. Add the .hodmod in the Mod Loader, turn it on, then play mkpath302.py's
level (PATROL_LEVEL=p302 patrol_run.py <port>).

  .venv/Scripts/python.exe -I docs/start_here/level_editor_scripts/patrol_check/make_path302_mod.py
  -> work/test_mods/zz_path_enemy.hodmod"""
import copy
import json
import os
import subprocess
import sys
import uuid
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = r"C:\Users\<you>\Desktop\HoD Map Editor"
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import hodmod, identity  # noqa: E402
from make_test_shot_mod import BASE, picture  # noqa: E402

MOD_ID = "zz-path-enemy"
CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang.exe")
OUT = os.path.join(ROOT, "work", "test_mods", "zz_path_enemy.hodmod")
ENEMIES = {"lpath": ("DLL_ZzPtL", "0x86A00000", "Path test bat (Lua)"),
           "wpath": ("DLL_ZzPtW", "0x86B00000", "Path test bat (WASM)")}


def wasm():
    out = os.path.join(ROOT, "work", "test_mods", "wpath.wasm")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run([CLANG, "--target=wasm32", "-mcpu=mvp", "-O2", "-nostdlib", "-fno-builtin", "-Wl,--no-entry",
                    "-Wl,--allow-undefined", "-Wl,--initial-memory=131072", "-Wl,--max-memory=16777216",
                    os.path.join(HERE, "path302", "wpath.c"), "-o", out], check=True)
    return open(out, "rb").read()


def build():
    with zipfile.ZipFile(BASE) as z:
        m = json.loads(z.read("hodmod.json").decode("utf-8"))
    pk = copy.deepcopy(m["packages"][0])
    mod_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, "hodmapeditor:test-mod:" + MOD_ID))
    out = {k: m[k] for k in ("format", "format_version", "made_with", "online", "builds") if k in m}
    recipes, kit_enemies, files_map = [], {}, {}
    for eid, (mod, slot, title) in ENEMIES.items():
        recipes.append({"kind": "module-clone", "params": {
            "template": "DLL_FCbat", "name": mod, "slot": slot, "what": "path test bat", "art": "template",
            "strings": {"sprite": "data/enemy/{name}/p_FCbat.opd", "common_sprite": "data/enemy/{name}/p_%sc.opd" % mod[4:],
                        "module_name": "{name}"}}})
        kit_enemies[mod] = {"title": title, "desc": "A test enemy that follows its patrol path by script.",
                            "boss": False, "template": "DLL_FCbat", "slot": slot, "voice": None,
                            "stats": {"hp": 500, "attack": 1, "defense": 0, "points": 1}, "kit_shots": []}
        files_map["%s/portrait.png" % mod] = "files/kit/portrait.png"
    out.update({
        "id": MOD_ID, "version": 1, "uuid": mod_uuid, "title": "Patrol path script check (test mod)",
        "summary": "A made-up test mod: two cloned bats whose Lua and WebAssembly scripts follow the level's patrol "
                   "paths (hod.enemy_path). DEV ONLY.",
        "author": "HoD Map Editor tests", "needs": ["packages", "behaviour"], "touches": [], "groups": [],
        "packages": [{"id": "kit", "title": "Patrol path script check", "built_package": pk.get("built_package", 10),
                      "max_package": pk.get("max_package", 63), "uuid": identity.migrate_package(mod_uuid, "kit"),
                      "make": {}}],
        "enemy_kit": {"package": "kit", "recipes": recipes, "enemies": kit_enemies, "shots": {}, "items": [],
                      "templates": [2, 4], "files": files_map},
        "behaviour": {
            "api": 1, "families": m.get("behaviour", {}).get("families", ["wrexxial"]),
            "scripts": [{"id": "lpath", "lua": "files/behaviour/lpath.lua"},
                        {"id": "wpath", "wasm": "files/behaviour/wpath.wasm"}],
            "enemies": [{"id": eid, "slot": "auto", "module": mod, "think": "instead", "base": "bat"}
                        for eid, (mod, _s, _t) in ENEMIES.items()]}})
    files = {"files/kit/portrait.png": picture(),
             "files/behaviour/lpath.lua": open(os.path.join(HERE, "path302", "lpath.lua"), "rb").read(),
             "files/behaviour/wpath.wasm": wasm(),
             # (a package carries at least one data/ file; the clones' modules and sheets are the kit's)
             "files/packages/kit/data/zz_path_enemy.txt": b"patrol path script check (test mod)\n"}
    return out, files


def main():
    manifest, files = build()
    hodmod.parse_manifest(manifest, set(files))   # (checked as the Mod Loader checks it)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("hodmod.json", json.dumps(manifest, indent=1, ensure_ascii=False))
        for name, data in files.items():
            z.writestr(name, data)
    print("wrote %s (%d bytes)" % (OUT, os.path.getsize(OUT)))


if __name__ == "__main__":
    main()
