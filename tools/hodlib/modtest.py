"""`hodtools test`: a mod's behaviour scripts run offline, with no game (spec v0.20 F "An offline test runner"; Behaviour
API follow-up B part 6).

  hodtools test <mod folder | file.hodmod> [--tests DIR] [--test NAME] [-v]
  hodtools test <mod> --from-log <log> [--record N] [--out tests/NAME.json] [--no-log]

The first form runs every test of the mod (tests/*.json in the mod's folder; for a .hodmod the "tests" folder beside it,
or --tests): its Lua and WebAssembly scripts in the real behaviour engine (the HoD proxy's own engine headers, built
into tools/bin/hodmodtest/hodmod_test.exe by tools/hodmodtest/build.cmd) against a mock game, each test on a fresh load
of the mod in debug mode, the mod's folder written as the Mod Loader writes it at Start. It prints PASS or FAIL per
test with why, the calls the mod made, its log and its budget lines (-v: every step), and exits 1 when a test fails.

The second form turns a recording (hod.debug.record in the game, debug mode: its lines are in the Mod Loader's logs,
hodproxy.log and hodproxy.1-4.log in the game's hodmods folder) into a test file: each update of the recorded player
becomes an "update" step, each input or hurt its own step with the fields the mod read set before it and the game's
answer as the expectation, and the mod's log lines as expected lines (--no-log: none). Events the runner can't drive
offline (hit, attack, cast, an enemy's...) are listed under "skipped". --record N picks a recording (default: the
mod's last one in that log).

A test file (JSON):
  {"name": "...", "fields": {"hp": 100, "is_local": true, ...}, "data": {"<data name>": <JSON>},
   "stage_start": true, "steps": [<step>, ...]}
  fields: the test player's fields at the start (player 1, this machine's; the catalogue's player fields such as hp,
    hp_max, mp, x, y, facing, character; a module template's or the mod's host character's fields such as state,
    next_state, grounded; the mock's own: floor_push, wall_left, wall_right, ceiling_push, atk, int, skill_power,
    status.0-2, stage_w, stage_h, mastery.N (hod.mastery's points of skill index N), owned.T.I (hod.owned of item kind
    T index I)). A value is a number, true / false or null (not readable).
  data: a data file of the mod replaced for this test (and the value of one the Mod Loader makes at Start).
  stage_start: a stage_start before the first step (default true).
    A value may also be an item's name: one of the mod's own ("boots") or a game item ("game:armor/sandals"), as in
    {"equip.3": "boots"}.
  A step: {"event": "update" | "input" | "hurt" | "cast" | "stage_start" | "stage_end" | "spawn" | "state", ...,
           "fields": {...} (set before the step), "expect": {...}}
    update: "dt" (seconds, default 1/60), "repeat" (default 1): the player's updates (the global and the player's frame
      and ticks, timers, the end-of-update drain). input: "held", "pressed" (default held), "released" (default 0).
    hurt: "amount", "elements", "status"; "of": N (1-99: enemy N is hurt, by a weapon's collider, not the player),
      "by": 1 (the player behind that collider is the test player). hit: "of": N (default 1), "hp_lost", "direct": 1
      (the attacker is the player itself, not a weapon's collider): its handlers run at the next update. cast: "item" (a name, as above: the player uses this skill), "level" (default 0),
      "x", "y", "dir" (where it leaves the hand: default the player's place, 1): the cast event and the claims; when
      they answer "handled", the cast_fire event at the next update. spawn: a host character's spawn. state: "phase" ("enter" | "update" |
      "exit"), "base", "other" (a host character's script state).
  expect: cast "result" ("handled", "refuse" or "native": the game makes its own), input "held" / "pressed" /
    "released" / "consume", hurt "amount" / "cancel" (the game's answer after the
    chain); "fields" {name: value} after the step; "calls" (each text must be in one of the step's calls, such as
    "strike power=75", "set next_state=38", "call recover", "sound <cue>"), "no_calls"; "log" (each text in one of
    the mod's log lines of the step), "no_log"; "off": true when the mod must go off at this step (else a mod that
    goes off fails the test).
"""
import argparse
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import behaviourmod, cotmkit, gamenames, helperprog, hodmod, itemslots, mod2check, texture_art   # noqa: E402

RUNNER = os.path.join(TOOLS, "bin", "hodmodtest", "hodmod_test.exe")
RUNNER2 = os.path.join(TOOLS, "bin", "hodmodtest", "hodmod_test2.exe")   # (behaviour API 2: the engine as OpenHoD builds it)
BUILD = os.path.join(TOOLS, "hodmodtest", "build.cmd")
ENGINE = os.path.join(TOOLS, "hodproxy", "behaviour")
FORK_TREE = os.environ.get("HOD_FORK_TREE") or os.path.join(ROOT, "recomps", "hodfork", "HarmonyRecomp-sdk")
# (an OpenHoD checkout: build.cmd's 2nd argument builds RUNNER2 from it)
OWN_ITEM_BASE = 0x2100   # (api 2 offline: a mod's own items are numbered from here up, past the game's, 0x208A)
EXT_BASE, EXT_SHIFT, EXT_TYPES = 0x10000, 20, (3, 15)   # (OpenHoD's extension ids: src/hod/items/items.h)
RUNNER_API = 2   # (hodmod_test.exe: the HoD proxy's engine, bh_api.h kApiVersion 1, for api 1 mods; hodmod_test2.exe:
#                  -DHOD_FORK_HOST, OpenHoD's bh_values.h and runner.cpp's stand-ins for bh_host.cpp, for api 2 mods)
EVENTS = ("update", "input", "hurt", "hit", "cast", "stage_start", "stage_end", "spawn", "state")
STEP_KEYS = {"update": ("dt", "repeat"), "input": ("held", "pressed", "released"),
             "hurt": ("amount", "elements", "status", "of", "by"), "hit": ("of", "hp_lost", "direct"),
             "cast": ("item", "level", "x", "y", "dir"), "stage_start": (), "stage_end": (), "spawn": (),
             "state": ("phase", "base", "other", "dt")}
EXPECT_KEYS = {"input": ("held", "pressed", "released", "consume"), "hurt": ("amount", "cancel"), "cast": ("result",)}
EXPECT_ANY = ("fields", "calls", "no_calls", "log", "no_log", "off")
PHASES = {"enter": 0, "update": 1, "exit": 2}
NAME_RE = re.compile(r"^[a-z0-9_.]{1,47}\Z")
ITEM_RE = re.compile(r"^(game:[a-z]+/)?[a-z0-9][a-z0-9-]{0,63}\Z")   # (an item's name in a test)
MAX_STEPS = 10000
UPDATE_EVENTS = ("frame", "tick", "before_update", "after_update", "anim", "land", "display")   # (a recording's events
#                                                                    the runner's "update" step makes again)


class TestError(ValueError):
    pass


# --- the mod --------------------------------------------------------------------------------------------------------

def _zip(manifest, files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("hodmod.json", json.dumps(manifest))
        for name in sorted(files):
            z.writestr(name, files[name])
    return buf.getvalue()


def read_mod(path):
    """(hodmod.Patch, the tests folder) of a .hodmod or a mod folder: hodmod.json and its files, either under files/
    as in the .hodmod or flat beside it (examples/wasm/pack_hodmod.py's layout: "files/behaviour/main.lua" read as
    main.lua). Raises TestError."""
    try:
        if os.path.isdir(path):
            mpath = os.path.join(path, "hodmod.json")
            if not os.path.isfile(mpath):
                raise TestError("%s has no hodmod.json" % path)
            with open(mpath, encoding="utf-8") as f:
                manifest = json.load(f)
            files = {}
            fdir = os.path.join(path, "files")
            for d, _, names in os.walk(fdir):
                for n in names:
                    p = os.path.join(d, n)
                    files[os.path.relpath(p, path).replace(os.sep, "/")] = open(p, "rb").read()
            named = []
            for b in (manifest.get("behaviour") or {}, manifest if manifest.get("format_version") == 2 else {}):
                # (a format 2 mod names its scripts and data at the top)
                named += [s.get("wasm") or s.get("lua") for s in b.get("scripts") or [] if isinstance(s, dict)]
                named += [v for v in (b.get("data") or {}).values() if isinstance(v, str)]
                named += [v.get("file") for v in (b.get("data") or {}).values() if isinstance(v, dict)]
                named += [v for v in (b.get("bins") or {}).values() if isinstance(v, str)]
                named += [c.get("motions") for c in (b.get("characters") or []) if isinstance(c, dict)] if b is manifest else []
            for p in named:
                if isinstance(p, str) and p not in files and p.startswith("files/"):
                    flat = os.path.join(path, *p[len("files/behaviour/"):].split("/")) \
                        if p.startswith("files/behaviour/") else None
                    if flat and os.path.isfile(flat):
                        files[p] = open(flat, "rb").read()
            patch = hodmod.Patch(_zip(manifest, files))
            return patch, os.path.join(path, "tests")
        patch = hodmod.Patch(path)
        return patch, os.path.join(os.path.dirname(os.path.abspath(path)), "tests")
    except (OSError, ValueError) as e:
        raise TestError("%s: %s" % (path, e)) from None


def _block(patch, test):
    """The behaviour block as write_mods takes it, with this test's offline numbers: host characters on seats 13-16
    (the engine's host seats), other character references on ids 1 up, items numbered 1 up, the data files the Mod
    Loader makes at Start from the test's "data" (else {})."""
    b = dict(patch.m["behaviour"])
    if mod_api(patch) >= behaviourmod.VALUES_API and b.get("api", 1) < behaviourmod.VALUES_API:   # (a format 2 mod)
        b["api"], b["mod_uuid"] = behaviourmod.VALUES_API, patch.uuid.replace("-", "").lower()
    over = test.get("data") or {}
    built = {"data": {}, "bins": {}}
    for d in b.get("data") or []:
        if "file" not in d:
            built["data"][d["name"]] = json.dumps(over.get(d["name"], {})).encode("ascii")
    for d in b.get("bins") or []:
        if "file" not in d:
            built["bins"][d["name"]] = b""
    b["built"] = built
    if b.get("characters") is not None:
        got, host = {}, 0
        for k, (name, ref) in enumerate(b["characters"].items()):
            if "host" in ref:
                seat = {"id": 13 + host, "bit": 1 << (12 + host), "index": 12 + host, "base": 0}
                host += 1
            else:
                seat = {"id": k + 1, "bit": 1 << k, "index": k, "base": 0}
            got[name] = dict({"uuid": ref.get("character"), "name": ref.get("name")}, **seat)
            if "host" in ref:
                got[name].update(behaviourmod.host_keys(ref))
        b["characters_data"] = over.get("characters", got)
    if any("module" in e for e in b.get("enemies") or []):   # (modules without a slot: the files' names a PC that has no
        # other mod picks)
        b["module_paths"] = cotmkit.module_paths(patch.m, names=cotmkit.pick_names(patch.m))
    if (b.get("assets") or {}).get("textures"):   # (assets.textures: the frames the loader's check gives them)
        b["textures_data"] = texture_art.files(patch.id, b["assets"]["textures"], lambda n: patch.files.get(n))[1]
    if patch.m.get("mod2") and patch.m["mod2"].sounds:   # (a format 2 mod's banks: made at the install, here only their paths)
        b["assets"] = dict(b.get("assets") or {"textures": [], "sprites": []}, sounds=[
            {"id": s.id, "xsb": "data/sound/VX_T%03d.xsb" % k, "xwb": "data/sound/VX_T%03d.xwb" % k}
            for k, s in enumerate(patch.m["mod2"].sounds)])
    if patch.m.get("mod2"):   # (its sprites, by the names a package with this mod alone has)
        from hodlib import sharedpack
        rows = mod2check.sprite_data(patch.m["mod2"], sharedpack.tags_of([patch.m["mod2"]]))
        if rows:
            b["assets"] = dict(b.get("assets") or {"textures": [], "sounds": []}, sprites=rows)
    if b.get("items") is not None:   # (an official entry has its real numbers; the others get offline ids that skip those)
        got = {name: itemslots.official_info(ref, "behaviour.items.%s" % name)
               for name, ref in b["items"].items() if itemslots.is_official(ref)}
        # (api 2: as OpenHoD numbers a mod's item, an extension id of its kind's type past the stock range, which the
        #  runner's item table decodes (src/hod/items/items.cpp IdOf); the mod's UUID for each, which hod.item(uuid)
        #  finds; one with no kind: above every game item's id, OWN_ITEM_BASE)
        v2 = b.get("api", 1) >= behaviourmod.VALUES_API
        used, n, ext = {x["id"] for x in got.values()}, OWN_ITEM_BASE if v2 else 0, {}
        for name, ref in b["items"].items():
            if name not in got:
                u = ref.get("item") if v2 and isinstance(ref, dict) and isinstance(ref.get("item"), str) else None
                k = itemslots.KINDS.get(ref.get("kind")) if v2 and isinstance(ref, dict) else None
                if k is not None and EXT_TYPES[0] <= k.type <= EXT_TYPES[1]:
                    off = ext[k.type] = ext.get(k.type, -1) + 1
                    got[name] = {"kind": k.name, "type": k.type, "index": itemslots.STOCK_RANGE.get(k.name, k.count) + off,
                                 "id": EXT_BASE + (k.type << EXT_SHIFT) + off, "cast": k.cast, "uuid": u}
                    continue
                n += 1
                while n in used:
                    n += 1
                got[name] = {"kind": None, "type": 0, "index": n, "id": n, "cast": 0, "uuid": u}
        b["items_data"] = over.get("items", {name: got[name] for name in b["items"]})
    if patch.m.get("mod2"):   # (its characters' typed commands ask for the martial arts by the numbers above)
        own = {x["uuid"]: x["index"] for x in (b.get("items_data") or {}).values() if isinstance(x, dict) and x.get("uuid")}
        b["commands_data"] = mod2check.commands_data(patch.m["mod2"], lambda u: own.get(u, 0))
    return b


def mod_api(patch):
    """The behaviour API a mod's scripts run as: a format 2 mod's VALUES_API (OpenHoD with script values: mod2check),
    else its behaviour block's "api"."""
    if patch.m.get("mod2"):
        return behaviourmod.VALUES_API
    return patch.m["behaviour"].get("api", 1)


def _write_values(root, block):
    """An api 2 test's kinds/game_names.txt (hod.item and hod.character's "game:" names) and values.txt (the UUIDs the
    runner's value resolvers answer: "char <uuid> <number>" for the game's characters and the mod's own at their offline seats, "item <uuid> <id> <official>"
    for the game's items and the mod's own at their offline ids) in the test's root (runner.cpp fork_values_load)."""
    rows = []
    for kind, d in gamenames.names().items():
        for g in d.values():
            if kind == "character":
                rows.append("char %s %d" % (g.uuid, g.number))
            elif gamenames.OFFICIAL.get(kind) == "item":
                rows.append("item %s %d 1" % (g.uuid, g.number))
    # (the mod's own characters: without them the test player is nobody's, and a script a character lists hears no cast,
    #  pickup or item use. Ids to 12 are this file's stand-ins for a reference to one of the game's)
    for v in (block.get("characters_data") or {}).values():
        if isinstance(v, dict) and v.get("uuid") and v.get("id", 0) > 12:
            rows.append("char %s %d" % (v["uuid"], v["id"]))
    for v in (block.get("items_data") or {}).values():
        if isinstance(v, dict) and v.get("uuid") and v.get("id"):
            rows.append("item %s %d 0" % (v["uuid"], v["id"]))
    os.makedirs(os.path.join(root, "kinds"), exist_ok=True)   # (the engine's loader reads it there: bh_loader.h)
    with open(os.path.join(root, "kinds", gamenames.FORK_FILE), "w", encoding="utf-8", newline="\n") as f:
        f.write(gamenames.fork_text())
    with open(os.path.join(root, "values.txt"), "w", encoding="ascii", newline="\n") as f:
        f.write("".join(r + "\n" for r in rows))


def host_seat(patch):
    """The first host character's id offline (13), or None."""
    chars = (patch.m.get("behaviour") or {}).get("characters") or {}
    return 13 if any("host" in r for r in chars.values()) else None


# --- tests ----------------------------------------------------------------------------------------------------------

def _value(v, what):
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, (int, float)) and v == v and abs(v) < 1e15 or isinstance(v, str) and ITEM_RE.match(v):
        return v
    raise TestError("%s: a number, true, false, null or an item's name" % what)


def _fields(v, what):
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise TestError("%s: {name: value}" % what)
    for k, x in v.items():
        if not isinstance(k, str) or not NAME_RE.match(k):
            raise TestError("%s: %r is not a field name (a-z 0-9 _ .)" % (what, k))
        _value(x, "%s.%s" % (what, k))
    return dict(v)


def _texts(v, what):
    if not isinstance(v, list) or not all(isinstance(x, str) and x and "\n" not in x for x in v):
        raise TestError("%s: a list of texts" % what)
    return v


def parse_test(obj, name):
    """A test file's JSON checked -> {"name", "fields", "data", "stage_start", "steps"}. Raises TestError."""
    if not isinstance(obj, dict):
        raise TestError("%s: a test is a JSON object" % name)
    unknown = set(obj) - {"name", "fields", "data", "stage_start", "steps", "skipped", "recorded", "format"}
    if unknown:
        raise TestError("%s: unknown key %s" % (name, sorted(unknown)[0]))
    t = {"name": obj.get("name") or name, "fields": _fields(obj.get("fields"), name + ".fields"),
         "data": obj.get("data") or {}, "stage_start": obj.get("stage_start", True), "steps": []}
    if not isinstance(t["name"], str) or "\n" in t["name"]:
        raise TestError("%s: name is one line of text" % name)
    if not isinstance(t["data"], dict) or not isinstance(t["stage_start"], bool):
        raise TestError("%s: data is {name: JSON}, stage_start true or false" % name)
    steps = obj.get("steps")
    if not isinstance(steps, list) or not steps or len(steps) > MAX_STEPS:
        raise TestError("%s: steps is a list of 1-%d steps" % (name, MAX_STEPS))
    for i, s in enumerate(steps):
        what = "%s step %d" % (name, i + 1)
        if not isinstance(s, dict) or s.get("event") not in EVENTS:
            raise TestError("%s: event is one of %s" % (what, ", ".join(EVENTS)))
        ev = s["event"]
        bad = set(s) - {"event", "fields", "expect"} - set(STEP_KEYS[ev])
        if bad:
            raise TestError("%s: %s takes no %s" % (what, ev, sorted(bad)[0]))
        for k in STEP_KEYS[ev]:
            if k == "phase":
                if k in s and not (isinstance(s[k], str) and s[k] in PHASES):
                    raise TestError("%s: phase is enter, update or exit" % what)
            elif k == "item":
                if not isinstance(s.get(k), str) or not ITEM_RE.match(s[k]):
                    raise TestError("%s: item is the name of the skill that is used" % what)
            elif k in s and not (isinstance(s[k], (int, float)) and not isinstance(s[k], bool) and s[k] == s[k]):
                raise TestError("%s: %s is a number" % (what, k))
        if "of" in s and not (isinstance(s["of"], int) and 1 <= s["of"] <= 99):
            raise TestError("%s: of is 1-99" % what)
        if ev == "update" and not (isinstance(s.get("repeat", 1), int) and 1 <= s.get("repeat", 1) <= 100000):
            raise TestError("%s: repeat is 1-100000" % what)
        exp = s.get("expect") or {}
        if not isinstance(exp, dict):
            raise TestError("%s: expect is an object" % what)
        bad = set(exp) - set(EXPECT_ANY) - set(EXPECT_KEYS.get(ev, ()))
        if bad:
            raise TestError("%s: expect has no %s for %s" % (what, sorted(bad)[0], ev))
        for k in ("calls", "no_calls", "log", "no_log"):
            if k in exp:
                _texts(exp[k], "%s expect.%s" % (what, k))
        if "fields" in exp:
            _fields(exp["fields"], what + " expect.fields")
        for k in EXPECT_KEYS.get(ev, ()):
            if k in exp:
                _value(exp[k], "%s expect.%s" % (what, k))
        t["steps"].append(dict(s, fields=_fields(s.get("fields"), what + ".fields"), expect=exp))
    return t


def load_tests(folder, only=None):
    """The tests of a folder (*.json, by name), parsed. only: one test's file name (without .json) or name."""
    if not os.path.isdir(folder):
        raise TestError("no tests: %s is not a folder (put the mod's tests in tests/*.json, or give --tests)" % folder)
    out = []
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".json"):
            continue
        try:
            with open(os.path.join(folder, fn), encoding="utf-8") as f:
                obj = json.load(f)
        except (OSError, ValueError) as e:
            raise TestError("%s: %s" % (fn, e)) from None
        t = parse_test(obj, fn[:-5])
        if only is None or only in (fn[:-5], t["name"]):
            out.append(t)
    if not out:
        raise TestError("no tests in %s%s" % (folder, " named %s" % only if only else ""))
    return out


def _item(name, block):
    """{"id", "cast", "index"} of an item's name in a test: the mod's own (its offline numbers) or a "game:" one."""
    if name.startswith(gamenames.PREFIX):
        g = next((g for d in gamenames.names().values() for g in d.values() if g.ref == name and gamenames.OFFICIAL.get(g.kind) == "item"), None)
        if g is not None:
            kind, index = itemslots.index_of_id(g.number)
            return {"id": g.number, "cast": itemslots.KINDS[kind].cast, "index": index}
    else:
        got = (block.get("items_data") or {}).get(name)
        if isinstance(got, dict) and "id" in got:
            return got
    raise TestError("no item is named %r" % name)


def _field_line(name, v, block=None):
    if isinstance(v, str):
        v = _item(v, block or {})["id"]
    if v is None:
        return "field %s nil -" % name
    if isinstance(v, bool):
        return "field %s b %d" % (name, 1 if v else 0)
    if isinstance(v, int):
        return "field %s i %d" % (name, v)
    return "field %s n %r" % (name, float(v))


def script(mid, runs):
    """The runner's script: runs [(feature root, test, default character, its behaviour block)]."""
    lines = ["mod %s" % mid]
    for root, t, seat, *more in runs:
        block = more[0] if more else None
        lines += ["root %s" % root, "test %s" % t["name"]]
        if seat is not None and "character" not in t["fields"]:
            lines.append(_field_line("character", seat))
        lines += [_field_line(k, v, block) for k, v in t["fields"].items()]
        k = 0
        if t["stage_start"]:
            lines.append("step 0 stage_start")
        for k, s in enumerate(t["steps"], 1):
            lines += [_field_line(n, v, block) for n, v in s["fields"].items()]
            args = []
            if s["event"] == "cast":
                it = _item(s["item"], block)
                if not it["cast"]:
                    raise TestError("%s: step %d: %s is no skill: a cast needs one" % (t["name"], k, s["item"]))
                args += ["kind=%d" % it["cast"], "index=%d" % it["index"]]
            for key in STEP_KEYS[s["event"]]:
                if key in s and key != "item":
                    v = PHASES[s[key]] if key == "phase" else s[key]
                    args.append("%s=%r" % (key, v))
            lines.append(" ".join(["step %d %s" % (k, s["event"])] + args))
        lines.append("end")
    return "\n".join(lines) + "\n"


def sources(api):
    """What tools/hodmodtest/build.cmd compiles for a mod of behaviour API `api`."""
    return helperprog.below(os.path.join(TOOLS, "hodmodtest")) + (helperprog.fork(FORK_TREE) if api >= 2 else helperprog.engine())


def runner(build=True, api=1):
    """The offline runner for a mod of behaviour API `api`: hodmod_test.exe (api 1: the HoD proxy's engine) or
    hodmod_test2.exe (api 2: OpenHoD's), built first in a checkout when it is missing or made from other sources
    (api 2: from the OpenHoD checkout FORK_TREE). Raises TestError when there is none."""
    exe = RUNNER2 if api >= 2 else RUNNER
    have = os.path.isfile(exe)
    args = ["cmd", "/c", "call", BUILD]   # ("call": cmd keeps the quotes of the three paths with spaces)
    can = os.path.isfile(BUILD)
    if api >= 2:
        can = can and os.path.isfile(os.path.join(FORK_TREE, "src", "hod", "behaviour", "bh_values.h"))
        args += [os.path.dirname(exe), FORK_TREE]
    if build and can and helperprog.state(exe, sources(api)) != "own":
        sys.stderr.write("building the offline runner (tools/hodmodtest/build.cmd%s)...\n" %
                         (" with OpenHoD's engine" if api >= 2 else ""))
        try:
            helperprog.ensure(exe, sources(api), args)
        except helperprog.BuildError as e:
            if not have:
                raise TestError("the offline runner could not be built: %s" % e)
            sys.stderr.write("the offline runner could not be rebuilt: the older one runs (%s)\n" % str(e)[-300:])
        have = os.path.isfile(exe)
    if not have:
        if api >= 2:
            raise TestError("no offline runner for behaviour API 2 (tools/bin/hodmodtest/hodmod_test2.exe): a release "
                            "ships it; in a checkout tools/hodmodtest/build.cmd builds it from an OpenHoD checkout "
                            "(%s)" % FORK_TREE)
        raise TestError("no offline runner (tools/bin/hodmodtest/hodmod_test.exe): a release ships it; in a checkout "
                        "tools/hodmodtest/build.cmd builds it")
    return exe


def parse_output(text):
    """The runner's lines -> [{"name", "loaded", "steps": {k: {"answer", "calls", "log", "fields", "off"}}, "load",
    "end", "ms"}]."""
    tests, cur = [], None
    for line in text.splitlines():
        head, _, rest = line.partition(" ")
        if head == "test":
            cur = {"name": rest, "loaded": False, "steps": {}, "load": [], "end": {"log": [], "proxy": [],
                                                                              "calls": [], "off": False,
                                                                              "stats": None}, "ms": 0}
            tests.append(cur)
        elif cur is None:
            continue
        elif head == "loaded":
            cur["loaded"] = rest.strip() == "1"
        elif head == "load":
            cur["load"].append(rest.partition(" ")[2])
        elif head == "done":
            cur["ms"] = float(rest or 0)
        elif head in ("step", "end"):
            if head == "step":
                k, _, rest = rest.partition(" ")
                st = cur["steps"].setdefault(int(k), {"answer": None, "calls": [], "log": [], "proxy": [],
                                                       "fields": None, "off": False, "error": None})
            else:
                st = cur["end"]
            kind, _, rest = rest.partition(" ")
            if kind == "answer":
                st["answer"] = json.loads(rest)
            elif kind == "fields":
                st["fields"] = json.loads(rest)
            elif kind == "call":
                st["calls"].append(rest)
            elif kind in ("log", "proxy"):
                st[kind].append(rest)
            elif kind == "off":
                st["off"] = True
            elif kind == "stats":
                st["stats"] = json.loads(rest)
            elif kind == "error":
                st["error"] = rest
    return tests


def _same(a, b):
    if isinstance(b, bool) or isinstance(a, bool):
        return type(a) is type(b) and a == b
    if a is None or b is None:
        return a is b
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(float(a) - float(b)) <= 1e-6 * max(1.0, abs(float(b)))


def check(t, out, block=None):
    """The failures of one test's output against its expectations: ["step 3 (input): held 16, expected 24", ...]."""
    fails = []
    if not out["loaded"]:
        why = [l for l in out["load"] if "not loaded" in l or "error" in l.lower()] or out["load"][-3:]
        return ["the mod did not load: %s" % ("; ".join(why) or "no reason logged")]
    went_off = None
    s0 = out["steps"].get(0)   # (the stage_start before the steps: a mod that goes off there fails the test)
    if s0 and (s0["off"] or s0["error"]):
        why = [x for x in s0["log"] if not re.search(r": \[(debug|info|warn|error)\] ", x)][-3:]
        fails.append("stage_start: %s (%s)" % (s0["error"] or "the mod went off", "; ".join(why) or "see its log"))
        if s0["off"]:
            return fails
    for k, s in enumerate(t["steps"], 1):
        got = out["steps"].get(k)
        what = "step %d (%s)" % (k, s["event"])
        if got is None:
            fails.append("%s: not run (the mod went off before it)" % what)
            break
        if got["error"]:
            fails.append("%s: %s" % (what, got["error"]))
        exp = s["expect"]
        for key in EXPECT_KEYS.get(s["event"], ()):
            if key in exp and not _same((got["answer"] or {}).get(key), exp[key]):
                fails.append("%s: %s %s, expected %s" % (what, key, json.dumps((got["answer"] or {}).get(key)),
                                                        json.dumps(exp[key])))
        for n, v in (exp.get("fields") or {}).items():
            have = (got["fields"] or {}).get(n)
            if not _same(have, _item(v, block)["id"] if isinstance(v, str) else v):
                fails.append("%s: field %s %s, expected %s" % (what, n, json.dumps(have), json.dumps(v)))
        for c in exp.get("calls") or []:
            if not any(c in x for x in got["calls"]):
                fails.append("%s: no call %r (calls: %s)" % (what, c, "; ".join(got["calls"]) or "none"))
        for c in exp.get("no_calls") or []:
            if any(c in x for x in got["calls"]):
                fails.append("%s: a call %r was made" % (what, c))
        for c in exp.get("log") or []:
            if not any(c in x for x in got["log"]):
                fails.append("%s: no log line with %r" % (what, c))
        for c in exp.get("no_log") or []:
            if any(c in x for x in got["log"]):
                fails.append("%s: a log line with %r" % (what, c))
        if got["off"]:
            went_off = k
            if not exp.get("off"):
                why = [x for x in got["log"] if not re.search(r": \[(debug|info|warn|error)\] ", x)][-3:]
                fails.append("%s: the mod went off (%s)" % (what, "; ".join(why) or "see its log"))
            break
        if exp.get("off"):
            fails.append("%s: expected the mod to go off" % what)
    if went_off is None and out["end"]["off"]:
        fails.append("stage_end: the mod went off")
    return fails


def run(path, tests_dir=None, only=None, verbose=False, out=sys.stdout, exe=None):
    """Runs a mod's tests; prints the report; -> (passed, failed). Raises TestError."""
    patch, default_tests = read_mod(path)
    if not patch.m.get("behaviour") or not patch.m["behaviour"].get("scripts"):
        raise TestError("%s has no behaviour scripts to test" % path)
    api = mod_api(patch)
    if api > RUNNER_API:   # (the engine would refuse it at load: every test "went off" with no word why)
        raise TestError("%s is made for behaviour API %d; the offline runners have API %d at most: test it in the "
                        "game" % (path, api, RUNNER_API))
    tests = load_tests(tests_dir or default_tests, only)
    mid, seat = patch.id, host_seat(patch)
    # (a format 1 mod that needs an OpenHoD feature uses calls only OpenHoD's engine has: that engine runs api 1 mods too)
    exe = exe or runner(api=behaviourmod.VALUES_API if patch.m.get("needs_features") else api)
    with tempfile.TemporaryDirectory(prefix="hodmodtest_") as tmp:
        runs = []
        for i, t in enumerate(tests):
            root = os.path.join(tmp, "t%d" % i)
            try:
                block = _block(patch, t)
                behaviourmod.write_mods(root, [(mid, block, patch.files, True)], grown=True,
                                        fields=True)   # (the tools' own engine: it reads field lines, bh_loader.h, as
                #                                        the Mod Loader writes them for a proxy with FIELDS_MARK)
                if api >= behaviourmod.VALUES_API:
                    _write_values(root, block)
            except behaviourmod.BehaviourError as e:
                raise TestError("%s: the mod can't be written for the engine: %s" % (t["name"], e)) from None
            runs.append((root, t, seat, block))
        sp = os.path.join(tmp, "script.txt")
        with open(sp, "w", encoding="utf-8", newline="\n") as f:
            f.write(script(mid, runs))
        r = subprocess.run([exe, sp], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
    try:
        results = parse_output(r.stdout)
    except ValueError as e:   # (a damaged line: the runner stopped mid-line)
        raise TestError("the offline runner's output is damaged (%s): %s" % (e, r.stdout[-400:])) from None
    if len(results) != len(tests):
        raise TestError("the offline runner stopped (exit %d): %s" % (r.returncode, (r.stdout + r.stderr)[-600:]))
    passed = failed = 0
    for (_root, t, _seat, block), res in zip(runs, results):
        fails = check(t, res, block)
        if fails:
            failed += 1
            out.write("FAIL  %s (%d steps, %.0f ms)\n" % (t["name"], len(t["steps"]), res["ms"]))
            for f in fails[:20]:
                out.write("        %s\n" % f)
        else:
            passed += 1
            out.write("PASS  %s (%d steps, %.0f ms)\n" % (t["name"], len(t["steps"]), res["ms"]))
        if verbose or fails:
            _details(t, res, out, verbose)
    out.write("%d passed, %d failed\n" % (passed, failed))
    return passed, failed


def _details(t, res, out, verbose):
    """The calls and the mod's log of each step (all with -v; else the mod's log of a failed test), and its budget
    lines (the engine's per-stage peaks: the stats)."""
    for line in res["load"]:
        if verbose:
            out.write("        load: %s\n" % line)
    for k in sorted(res["steps"]):
        s = res["steps"][k]
        ev = "stage_start" if k == 0 else t["steps"][k - 1]["event"]
        if verbose:
            for c in s["calls"]:
                out.write("        step %d %s: call %s\n" % (k, ev, c))
            if s["answer"] is not None:
                out.write("        step %d %s: answer %s\n" % (k, ev, json.dumps(s["answer"])))
        for line in s["log"]:
            out.write("        step %d %s: %s\n" % (k, ev, line))
    stats = [l for l in res["end"]["log"] if ": budget " in l]
    for line in res["end"]["log"]:
        if line not in stats:
            out.write("        end: %s\n" % line)
    for line in stats:
        out.write("        stats: %s\n" % line)
    for h in ((res["end"].get("stats") or {}).get("handlers") or []):   # (hod.debug.stats of the test: per handler)
        out.write("        stats: %s (%s): %d calls, instructions max %d, total %d, cpu max %.3f ms\n"
                  % (h.get("name"), h.get("runtime"), h.get("calls", 0), h.get("max", 0), h.get("total", 0),
                     h.get("cpu_max", 0.0)))


# --- recordings -------------------------------------------------------------------------------------------------------

# OpenHoD's log has "<date> <time> <level> <module> t<thread> openhod: " before each line of its engine, the HoD proxy's
# log nothing (modloader/proxylog.py FORK_HEAD)
_FORK_HEAD = re.compile(r"^\d{4}-\d\d-\d\d \d[\d:.]* .*?openhod: ")
_REC = re.compile(r"^([A-Za-z0-9_.\-]{1,47}): \[info\] [0-9.]+ t=(\d+) (?:p\d+|-) record (\d+): (\{.*\})\s*$")
_SCRIPT = re.compile(r"^([A-Za-z0-9_.\-]{1,47}): \[(?:debug|info|warn|error)\] [0-9.]+ (?:t=(\d+) (?:p\d+|-) )?(\S+) "
                     r"(\S+): (.*)$")


def recordings(text, mid):
    """{n: [(kind, value)]} of mod mid's recordings in a log's text: kind "rec" (a JSON line) or "log" (a script line
    of the mod's own, its message).

    The engine writes a step's line when the next recorded event begins (bh_record.h rec_event), so the script lines
    before a step line are its handlers'. Before the first step there are also the lines the handler that called
    hod.debug.record wrote after the call: its event, at the begin line's tick, is not recorded (the recording began
    inside its chain). Those are no step's: a line at the begin's tick is dropped unless the first step is at that tick
    and of that line's event (a second handler of the starting event in one chain is the case this can't tell apart:
    its lines and the starting handler's are both kept then)."""
    recs, order = {}, []
    pending = []          # [(tick or None, event column, message)]
    first = None          # (the begin's tick until the recording's first step; None otherwise)
    for line in text.splitlines():
        line = _FORK_HEAD.sub("", line, count=1)
        m = _REC.match(line)
        if m and m.group(1) == mid:
            tick, n = int(m.group(2)), int(m.group(3))
            try:
                obj = json.loads(m.group(4))
            except ValueError:
                continue
            if n not in recs:
                recs[n] = []
                order.append(n)
            if obj.get("begin") or "end" in obj:   # (a line before the begin, or after an end, is no step's: the
                pending = []                         #  handler that started it, other stages, other recordings)
                first = tick if obj.get("begin") else None
            elif first is not None:   # (the first step: the starting handler's lines after the call are no step's)
                ev = obj.get("ev")
                pending = [p for p in pending if p[0] != first or (tick == first and p[1] == ev)]
                first = None
            recs[n] += [("log", x[2]) for x in pending]
            pending = []
            recs[n].append(("rec", obj))
            continue
        s = _SCRIPT.match(line)
        if s and s.group(1) == mid and s.group(3) not in ("trace", "record"):
            pending.append((int(s.group(2)) if s.group(2) else None, s.group(3), s.group(5)))
    return recs, order


def from_recording(items, name, logs=True):
    """A recording's lines -> a test (JSON object). Raises TestError."""
    begin = next((v for k, v in items if k == "rec" and v.get("begin")), None)
    if begin is None:
        raise TestError("the recording's begin line is missing (the log was cut)")
    end = next((v for k, v in items if k == "rec" and "end" in v), None)
    fields = {}
    if "character" in begin:
        fields["character"] = begin["character"]
    if "local" in begin:
        fields["is_local"] = begin["local"]
    steps, skipped, update_at = [], [], {}
    logs_wait = []
    cur = [None]   # (the update the steps so far are in)

    def close_until(u):   # (the player's updates before update u: each one with no recorded event is a plain update
        if cur[0] is None:  #  step, a run of them one step with repeat)
            cur[0] = u
        while cur[0] < u:
            if cur[0] in update_at:
                cur[0] += 1
                continue
            n = 0
            while cur[0] < u and cur[0] not in update_at:
                n, cur[0] = n + 1, cur[0] + 1
            steps.append(dict({"event": "update"}, **({"repeat": n} if n > 1 else {})))

    for kind, v in items:
        if kind == "log":
            logs_wait.append(v)
            continue
        if "u" not in v or "ev" not in v or not isinstance(v["u"], int) or v["u"] < 0:
            continue
        ev, u, args = v["ev"], v["u"], v.get("args") or []
        if cur[0] is not None and u < cur[0]:
            continue   # (out of order: not from one recording)
        close_until(u)
        reads = {k: x for k, x in (v.get("reads") or {}).items() if NAME_RE.match(k)}
        ans = v.get("answer") or {}
        if ev in UPDATE_EVENTS:
            st = update_at.get(u)
            if st is None:
                st = {"event": "update", "fields": {}, "expect": {}}
                update_at[u] = st
                steps.append(st)
            if ev == "frame" and len(args) > 1 and isinstance(args[1], (int, float)) and not isinstance(args[1], bool):
                if args[1] > 0 and abs(args[1] - 1 / 60) > 1e-9:
                    st["dt"] = args[1]
            for k, x in reads.items():
                st["fields"].setdefault(k, x)
        elif ev == "input" and len(args) >= 4:
            st = {"event": "input", "held": args[1], "pressed": args[2], "released": args[3], "fields": reads,
                  "expect": {k: ans[k] for k in ("held", "pressed", "released", "consume") if k in ans}}
            steps.append(st)
        elif ev == "hurt" and len(args) >= 3:
            st = {"event": "hurt", "amount": args[2], "elements": args[3] if len(args) > 3 else 0,
                  "status": args[4] if len(args) > 4 else 0, "fields": reads,
                  "expect": {k: ans[k] for k in ("amount", "cancel") if k in ans}}
            steps.append(st)
        elif ev in ("stage_start", "stage_end"):
            st = {"event": ev, "fields": reads, "expect": {}}
            steps.append(st)
        else:
            skipped.append("%s (update %d): not run offline" % (ev, u))
            st = None
        if st is not None and logs and logs_wait:
            st["expect"].setdefault("log", []).extend(logs_wait)
        logs_wait = []
    if cur[0] is not None:   # (the last update: the recorded count of them when the recording ended, else one more)
        last = end.get("updates") if end and isinstance(end.get("updates"), int) else None
        close_until(last if last is not None and last > cur[0] else cur[0] + 1)
    for st in steps:   # (empty parts left out: a plain file)
        for k in ("fields", "expect"):
            if k in st and not st[k]:
                del st[k]
    if not steps:
        raise TestError("the recording has no step the runner can play (its events: %s)" % begin.get("events"))
    t = {"name": name, "recorded": {"player": begin.get("player"), "ticks": begin.get("ticks"),
                                    "events": begin.get("events"), "end": end.get("end") if end else "cut"},
         "fields": fields, "steps": steps}
    if skipped:
        t["skipped"] = skipped
    parse_test(t, name)   # (what it makes is a valid test)
    return t


def convert(path, log, record=None, out_path=None, logs=True, out=sys.stdout):
    """--from-log: writes the test file (default <mod tests>/recording_<n>.json); -> its path."""
    patch, tests_dir = read_mod(path)
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError as e:
        raise TestError("%s: %s" % (log, e)) from None
    recs, order = recordings(text, patch.id)
    if not order:
        raise TestError("no recording of %s in %s (hod.debug.record, debug mode on)" % (patch.id, log))
    n = order[-1] if record is None else record
    if n not in recs:
        raise TestError("no recording %d of %s in %s (there: %s)" % (n, patch.id, log, ", ".join(map(str, order))))
    t = from_recording(recs[n], "recording %d" % n, logs)
    dst = out_path or os.path.join(tests_dir, "recording_%d.json" % n)
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        json.dump(t, f, indent=1)
        f.write("\n")
    out.write("written: %s (%d steps%s)\n" % (dst, len(t["steps"]), ", %d skipped" % len(t["skipped"])
                                                 if t.get("skipped") else ""))
    return dst


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hodtools test", description="Runs a mod's behaviour scripts offline, with no "
                                 "game, against its tests (tests/*.json); or makes a test from a recording.")
    ap.add_argument("mod", help="the mod's folder (hodmod.json and its files) or its .hodmod")
    ap.add_argument("--tests", help="the tests' folder (default: tests/ in the mod's folder, or beside the .hodmod)")
    ap.add_argument("--test", help="only this test (its file name or name)")
    ap.add_argument("-v", "--verbose", action="store_true", help="every step's calls, answers and log lines")
    ap.add_argument("--from-log", metavar="LOG", help="make a test from a hod.debug.record recording in this log (OpenHoD's or the HoD proxy's)")
    ap.add_argument("--record", type=int, help="with --from-log: the recording's number (default: the mod's last)")
    ap.add_argument("--out", help="with --from-log: the test file to write")
    ap.add_argument("--no-log", action="store_true", help="with --from-log: no expected log lines")
    a = ap.parse_args(argv)
    try:
        if a.from_log:
            convert(a.mod, a.from_log, a.record, a.out, not a.no_log)
            return 0
        _p, failed = run(a.mod, a.tests, a.test, a.verbose)
        return 1 if failed else 0
    except TestError as e:
        sys.stderr.write("hodtools test: %s\n" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
