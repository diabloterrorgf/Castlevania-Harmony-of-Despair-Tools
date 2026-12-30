"""A made-up game mod with one cloned enemy and one cloned shot module that a WebAssembly behaviour script drives, to check
a WASM mod's own enemy and shot in the game (Lua/WASM parity stage 3: think, dying, enemy_move, enemy_shot, shot_think;
tools/hodproxy/behaviour/proof/proof-wasm-parity/README.md, "wasm-enemy").

  .venv/Scripts/python.exe tools/make_test_wasm_enemy_mod.py [--out work/test_mods/zz_wasm_enemy.hodmod]

The mod ("zz-wasm-enemy", package kit) makes, on the player's PC from the official DLC 02 and 04 (as make_test_shot_mod.py):
  * the enemy module DLL_ZzWsm (module-clone of DLL_FCbat, slot 0x86C00000) with the Bat's own sheets copied into
    its kit sprites (the recipe's "art": "template"),
  * the shot module dllshotZzWasm (module-clone of dllshotRegionHuman, slot 0x86D00000, shot id 0x4052; no art of its
    own: Legion's sheet is not in the kit package, so the shots are not drawn, only their updates are checked),
and its behaviour block declares them as enemy "wbat" (think instead, base bat, preloads its shot) and shot "wball"
(think beside, base legion_body), run by proof-wasm-parity/wasm-enemy/main.wasm (build it first: that folder's
..\\build.cmd). A level places the enemy as any kit enemy (the Level Editor's mod enemies).
"""
import argparse
import copy
import json
import os
import sys
import uuid
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from hodlib import hodmod, identity  # noqa: E402
from make_test_shot_mod import BASE, picture  # noqa: E402

MOD_ID = "zz-wasm-enemy"
ENEMY, ENEMY_SLOT = "DLL_ZzWsm", "0x86C00000"
SHOT, SHOT_SLOT, SHOT_ID = "dllshotZzWasm", "0x86D00000", 0x4052
# The clone's art: the Bat's own sheets, copied from the player's DLC 04 into the kit (module-clone "art": "template";
# a clone left on the template's path finds no sheet in its own package: invisible, no hit box, runner 26 2026-12-03).
# The common sheet is pointed at a missing path, as the CotM clones' (moduleclone FC_COMMON: asking for the real one
# from the kit package took Charlotte's R. Fireball's sprite).
ART_STRINGS = {"sprite": "data/enemy/{name}/p_FCbat.opd", "common_sprite": "data/enemy/{name}/p_ZzWsmc.opd",
               "module_name": "{name}"}
WASM = os.path.join(HERE, "hodproxy", "behaviour", "proof", "proof-wasm-parity", "wasm-enemy", "main.wasm")


def build():
    with zipfile.ZipFile(BASE) as z:
        m = json.loads(z.read("hodmod.json").decode("utf-8"))
    pk = copy.deepcopy(m["packages"][0])
    mod_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, "hodmapeditor:test-mod:" + MOD_ID))   # (the same each build)
    out = {k: m[k] for k in ("format", "format_version", "made_with", "online", "builds") if k in m}
    out.update({
        "id": MOD_ID, "version": 1, "uuid": mod_uuid, "title": "WASM enemy check (test mod)",
        "summary": "A made-up test mod: a cloned bat and a cloned shot driven by a WebAssembly behaviour script, for "
                   "checking a WASM mod's own enemy and shot in the game.",
        "author": "HoD Map Editor tests", "needs": ["packages", "behaviour"], "touches": ["shot-id-0x%04x" % SHOT_ID],
        "groups": [],
        "packages": [{"id": "kit", "title": "WASM enemy check", "built_package": pk.get("built_package", 10),
                      "max_package": pk.get("max_package", 63), "uuid": identity.migrate_package(mod_uuid, "kit"),
                      "make": {"dll/shot/%s.dll" % SHOT: {"kind": "module-clone", "params": {
                          "template": "dllshotRegionHuman", "name": SHOT, "slot": SHOT_SLOT, "set": {"shot_id": SHOT_ID},
                          "what": "test shot"}}}}],
        "enemy_kit": {
            "package": "kit",
            "recipes": [{"kind": "module-clone", "params": {"template": "DLL_FCbat", "name": ENEMY, "slot": ENEMY_SLOT,
                                                            "what": "test bat", "art": "template",
                                                            "strings": ART_STRINGS}}],
            "enemies": {ENEMY: {"title": "WASM test bat", "desc": "A test enemy from a made-up mod.", "boss": False,
                                "template": "DLL_FCbat", "slot": ENEMY_SLOT, "voice": None,
                                "stats": {"hp": 10, "attack": 2, "defense": 0, "points": 1}, "kit_shots": [SHOT]}},
            "shots": {SHOT: SHOT_SLOT}, "items": [], "templates": [2, 4],
            "files": {"%s/portrait.png" % ENEMY: "files/kit/portrait.png"}},
        "behaviour": {
            "api": 1, "families": m.get("behaviour", {}).get("families", ["harmonyrecomp"]),
            "scripts": [{"id": "main", "wasm": "files/behaviour/main.wasm"}],
            "enemies": [{"id": "wbat", "slot": "auto", "module": ENEMY, "think": "instead", "base": "bat",
                         "preload_shots": [{"category": 11, "id": SHOT_ID}]}],
            "shots": [{"id": "wball", "slot": "auto", "module": SHOT, "think": "beside", "base": "legion_body"}]}})
    with open(WASM, "rb") as f:
        wasm = f.read()
    files = {"files/kit/portrait.png": picture(),
             "files/behaviour/main.wasm": wasm}
    return out, files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "work", "test_mods", "zz_wasm_enemy.hodmod"))
    a = ap.parse_args()
    manifest, files = build()
    from hodlib import cotmkit
    p = hodmod.parse_manifest(manifest, set(files))   # (checked as the Mod Loader checks it)
    why = cotmkit.added_shots_problem(p)
    if why:
        raise SystemExit("the test mod is refused: %s" % why)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("hodmod.json", json.dumps(manifest, indent=1, ensure_ascii=False))
        for name, data in files.items():
            z.writestr(name, data)
    print("wrote %s (%d bytes): enemy %s at %s (wbat), shot %s at %s id 0x%04X (wball)" % (
        a.out, os.path.getsize(a.out), ENEMY, ENEMY_SLOT, SHOT, SHOT_SLOT, SHOT_ID))


if __name__ == "__main__":
    main()
