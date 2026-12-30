"""OpenHoD level scripts, the tools side (docs/research/OPENHOD_LEVEL_SCRIPTS.md section 1).

A level made in the Level Editor can carry a Lua script (project field "level_script"). Export chapter package puts it into
the .hodchapter as script.lua with the manifest field "script": {"lua": "script.lua"} (chapterpack format
FORMAT_LEVEL_SCRIPT), the installed chapter folder keeps it, and an OpenHoD start (never the HoD proxy's: that engine
refuses the `chapter` line) writes one behaviour mod per installed chapter that has one:

    <feature data>\\behaviour\\level-<first 16 hex digits of the level UUID>\\main.lua, behaviour.txt
        api <engine api> / lua main / chapter <n> / uuid <level UUID, 32 lower hex>

Its id goes on HOD_BEHAVIOUR after the game mods' ones. Level scripts count toward the engine's behaviour mods
(behaviourmod.script_mods_max) and, on a build with such a limit, HOD_BEHAVIOUR's 2047 characters; what does not fit is
left out and named.

Run-time spawns (OpenHoD "spawn-enemy", docs/research/OPENHOD_SPAWN_ENEMY.md): a script line `--@spawn <kind>` (a Lua
comment: an enemy record name or UUID) becomes a `spawn <kind>` line of its behaviour.txt, so hod.spawn_enemy may make
that kind in the level's stages besides the kinds the level places itself. On a build without the feature the lines are
left out (that engine refuses an unknown line) and logged.

Named objects (OpenHoD "stage-orders", docs/research/OPENHOD_SCRIPT_STAGE_CHANGES.md): a gimmick placement's "script_name" is
what the script calls it (hod.switch("cellar door", true)). The build puts a line `--@object <x> <y> <gimmick> <name>` for each at
the script's end (package_script), and the start makes `object` lines of behaviour.txt of them. A script that changes blocks
(BLOCKS_RE; OpenHoD "stage-blocks") has its level built as tile maps, whatever its size (build_package.py).

Items and characters as values (OpenHoD "script-values", docs/research/OPENHOD_SCRIPT_VALUES_PLAN.md): a script line `--@api 2`
makes it an `api 2` script. One without the line stays `api 1`, so a level made before means what it did. On a build without
the feature an `api 2` script is left out and logged: as `api 1` its names and values would be errors.
"""
import json
import os
import re
import shutil

FILE = "script.lua"                  # inside the .hodchapter and the installed chapter folder
MANIFEST = {"lua": FILE}             # the manifest's "script" field
MAX_BYTES = 1 << 20                  # the script text, UTF-8 (the engine's kLuaMaxBytes)
MOD_PREFIX = "level-"
MAX_VALUE = 2047                     # HOD_BEHAVIOUR's characters
MAX_CHAPTER = 999999999              # the `chapter` line's range (the engine's: 9 digits)
SPAWN_LINE_RE = re.compile(rb"^[ \t]*--@spawn[ \t]+(\S+)[ \t]*\r?$", re.M)   # a script's `--@spawn <kind>` lines
OBJECT_LINE_RE = re.compile(rb"^[ \t]*--@object[ \t]+(\d{1,6})[ \t]+(\d{1,6})[ \t]+([\x21-\x7e]{1,23})[ \t]+([^\r\n]*?)[ \t]*\r?$", re.M)
OBJECTS_FEATURE, BLOCKS_FEATURE = "stage-orders", "stage-blocks"   # (the OpenHoD stamp's)
SURVIVAL_FEATURE = "survival-end"   # (... hod.end_survival)
BLOCKS_RE = re.compile(r"\b(?:copy|clear|restore)_blocks\b")      # (what the engine calls them: hod.copy_blocks ..)
MAX_NAME = 40                        # a name for the script, in characters
API_LINE_RE = re.compile(rb"^[ \t]*--@api[ \t]+(\S+)[^\r\n]*\r?$", re.M)     # its `--@api <n>` line; a note may follow


class LevelScriptError(ValueError):
    pass


def project_script(project):
    """The level's script text ("" for none): the project's "level_script" when it is a non-blank string. Raises
    LevelScriptError past MAX_BYTES (UTF-8) or with a NUL character."""
    v = project.get("level_script") if isinstance(project, dict) else None
    if not isinstance(v, str) or not v.strip():
        return ""
    if "\x00" in v:
        raise LevelScriptError("the level script has a NUL character")
    if len(v.encode("utf-8", "replace")) > MAX_BYTES:
        raise LevelScriptError("the level script is over %d KB" % (MAX_BYTES >> 10))
    return v


def object_name(v):
    """A placement's "script_name" cleaned: one line without spaces at its ends, at most MAX_NAME characters; "" for none."""
    if not isinstance(v, str):
        return ""
    return "".join(c if c >= " " and c not in "\x7f\u2028\u2029" else " " for c in v).strip()[:MAX_NAME].strip()


def gimmick_name(g):
    """A gimmick placement's whole name without its '+' link marks: the record's name field holds 16 characters, the rest
    goes on in "mid" (editor.js fullName)."""
    name = str(g.get("name", ""))
    if len(name) >= 16:
        try:
            name += bytes.fromhex(str(g.get("mid") or "")).split(b"\0")[0].decode("latin-1")
        except ValueError:
            pass
    return name.lstrip("+")


def project_objects(project):
    """[(x, y, gimmick, name)] of the placements the level names for its script, each once, over its layers. x, y: the record's
    words (as bossrooms._marks: 0-65535, past them in a level over 512 cells a side)."""
    from .survivalarena import PLACEMENT_MODES
    out = []
    for mode in PLACEMENT_MODES:
        for g in ((project.get(mode) or {}).get("gimmicks") or []) if isinstance(project, dict) else []:
            name = object_name(g.get("script_name")) if isinstance(g, dict) else ""
            what = gimmick_name(g) if name else ""
            if not name or not re.match(r"^[\x21-\x7e]{1,23}\Z", what):
                continue
            x, y = (int(g.get(k) or 0) for k in "xy")
            row = (x & 0xFFFF if x < 0 else x, y & 0xFFFF if y < 0 else y, what, name)
            if row not in out:
                out.append(row)
    return out


def package_script(project):
    """The script as its package carries it: project_script's text and a line for each object the level names ("" for no script)."""
    text = project_script(project)
    rows = project_objects(project) if text else []
    if not rows:
        return text
    return text + ("" if text.endswith("\n") else "\n") + "".join("--@object %d %d %s %s\n" % r for r in rows)


def works_objects(project):
    """Whether the level's script works or reads named objects."""
    return bool(re.search(r"\bhod\s*\.\s*switch(?:ed)?\b", project_script(project)))


def changes_blocks(project):
    """Whether the level's script changes blocks: its level is then drawn from tiles."""
    return bool(BLOCKS_RE.search(project_script(project)))


def objects(lua):
    """[(x, y, gimmick, name)] of a script's `--@object` lines (bytes), each once."""
    out = []
    for m in OBJECT_LINE_RE.finditer(lua or b""):
        row = (int(m.group(1)), int(m.group(2)), m.group(3).decode("ascii"), object_name(m.group(4).decode("utf-8", "replace")))
        if row[3] and max(row[:2]) <= 0x1FFFF and row not in out:
            out.append(row)
    return out


def has_script(project):
    """Whether the project has a (non-blank) level_script: what makes the level format 14 (version.LEVEL_FORMAT)."""
    v = project.get("level_script") if isinstance(project, dict) else None
    return isinstance(v, str) and bool(v.strip())


def manifest_script(m):
    """A manifest's "script" field cleaned: dict(MANIFEST) when it names script.lua, else None."""
    s = m.get("script") if isinstance(m, dict) else None
    return dict(MANIFEST) if isinstance(s, dict) and s.get("lua") == FILE else None


def mod_id(uuid_text):
    """The behaviour mod id of a level: level- + the first 16 hex digits of its UUID (lower case, no dashes)."""
    return MOD_PREFIX + compact(uuid_text)[:16]


def compact(uuid_text):
    """A UUID as 32 lower case hex digits."""
    h = str(uuid_text).replace("-", "").replace("{", "").replace("}", "").strip().lower()
    if len(h) != 32 or any(c not in "0123456789abcdef" for c in h):
        raise LevelScriptError("not a UUID: %r" % (uuid_text,))
    return h


def spawn_kinds(lua):
    """The kinds a script's `--@spawn <kind>` lines name (bytes or str), in order, each once -> (kinds, [bad words]):
    a kind is an enemy record name (1-15 printable) or an enemy UUID (behaviourmod.SPAWN_KIND_RE)."""
    from . import behaviourmod
    if isinstance(lua, str):
        lua = lua.encode("utf-8", "replace")
    kinds, bad = [], []
    for m in SPAWN_LINE_RE.finditer(lua or b""):
        w = m.group(1).decode("ascii", "replace")
        if not behaviourmod.SPAWN_KIND_RE.match(w):
            bad.append(w)
        elif w not in kinds:
            kinds.append(w)
    return kinds, bad


def script_api(lua):
    """The api a level script (bytes) is written for: its first `--@api` line's number, 1 without one, None for a word that is
    no api these tools know."""
    from . import behaviourmod
    m = API_LINE_RE.search(lua or b"")
    return {None: behaviourmod.API, b"1": behaviourmod.API, b"2": behaviourmod.VALUES_API}.get(m and m.group(1))


def left_out(lua, values):
    """Why a start leaves this level script (bytes) out for its `--@api` line, or None. values: the build runs api 2
    scripts (OpenHoD "script-values")."""
    from . import behaviourmod
    api = script_api(lua)
    if api is None:
        return "its --@api line is not 1 or 2"
    return "it is for api 2, which a newer OpenHoD build runs" if api > behaviourmod.API and not values else None


def behaviour_text(api, chapter, uuid_text, spawns=(), named=()):
    """The level mod's behaviour.txt (LF); spawns: its `spawn` lines (OpenHoD "spawn-enemy" builds only), named: objects' rows
    (OBJECTS_FEATURE builds only)."""
    return "api %d\nlua main\nchapter %d\nuuid %s\n" % (api, chapter, compact(uuid_text)) + \
        "".join("spawn %s\n" % k for k in spawns) + "".join("object %d %d %s %s\n" % r for r in named)


def collect(pkgs, chapters):
    """The level scripts of the installed chapters: [{"id", "uuid", "chapter", "title", "lua": bytes}] in package order.
    pkgs: the Mod Loader's packages(cfg); chapters: {level uuid: chapter number this start} (installed_numbers'
    "chapter"). A chapter without script.lua, without a uuid or number, or with a script over MAX_BYTES is left out; so
    is a second chapter with the same level uuid.
    The Level Editor's own installs (kind "editor": Install and Play's copy) run their script too: it is the built
    project's "level_script" (editor_project.json), at the chapter of the package's stage. Play's copy carries the real
    level's uuid: its mod is named from a uuid made from that one (v5 "play-copy"), so both run, each in its chapter."""
    from . import identity
    out, seen = [], set()

    def editor_level(p):
        try:
            with open(os.path.join(p.get("folder") or "", "editor_project.json"), encoding="utf-8") as f:
                proj = json.load(f)
            lua = package_script(proj).encode("utf-8")
        except (OSError, ValueError, TypeError, RecursionError):
            return None
        stages = p.get("stages") or []
        ch = stages[0].get("chapter") if stages and isinstance(stages[0], dict) else None
        if not lua or not identity.is_uuid(proj.get("uuid")):
            return None
        u = identity.parse(proj["uuid"])
        play = proj.get("id") == "__playtest__"
        if play:   # (Play's copy carries the real level's uuid: its own id, so the level's install keeps its script)
            u = identity._v5(u, ["play-copy"], "Play copy")
        return u, ch, lua, proj.get("name") or proj.get("title") or p.get("title"), play

    rows = []
    for p in pkgs:
        if p.get("kind") == "editor" and p.get("folder"):
            r = editor_level(p)
            if r:
                rows.append((0 if r[4] else 1, r[0], r[1], r[2], r[3]))
            continue
        mod = p.get("mod") or {}
        if p.get("kind") != "mod" or not identity.is_uuid(mod.get("uuid")):
            continue
        u = identity.parse(mod["uuid"])
        path = os.path.join(p.get("folder") or "", FILE)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "rb") as f:
                lua = f.read(MAX_BYTES + 1)
        except OSError:
            continue
        rows.append((1, u, (chapters or {}).get(u), lua, mod.get("title") or p.get("title")))
    rows.sort(key=lambda r: r[0])   # (stable: Play's copy first, then package order)
    for _first, u, ch, lua, title in rows:
        if not isinstance(ch, int) or isinstance(ch, bool) or not 1 <= ch <= MAX_CHAPTER:
            continue
        mid = mod_id(u)
        if not lua.strip() or len(lua) > MAX_BYTES or mid in seen:
            continue
        seen.add(mid)
        out.append({"id": mid, "uuid": compact(u), "chapter": ch, "lua": lua, "title": str(title or mid)})
    return out


def write(feature_root, levels, value, log=None, spawn_lines=False, most=64, values=False, log_full=None,
          lists=False, named=False, survival=True):
    """Write the level mods' folders into <feature_root>\\behaviour\\ and put their ids after `value` (the game mods'
    HOD_BEHAVIOUR value). Stale level-* folders go. -> (the new value, [titles left out]): a level script whose id would
    pass `most` mods or MAX_VALUE characters is left out, and log(line) says which; most None: no limit of either
    (behaviourmod.script_mods_max).
    spawn_lines: the build reads
    `spawn` lines (OpenHoD "spawn-enemy"): a script's `--@spawn` kinds go into its behaviour.txt; else they are left
    out and logged. A bad `--@spawn` word is left out and logged. values: the build runs `--@api 2` scripts (OpenHoD
    "script-values"); else they are left out, as is one with a bad `--@api` word. log_full: the line writer for the
    scripts past the limit (None: log), for a caller that names those itself. lists: the build takes any number of `spawn`
    lines (behaviourmod.LISTS_FEATURE); else those past behaviourmod.MAX_SPAWN are left out and logged. named: the build
    reads `object` lines (OBJECTS_FEATURE); else a script that works objects is logged. survival: the build has
    hod.end_survival (SURVIVAL_FEATURE); else a script that calls it is logged."""
    from . import behaviourmod
    log_full = log_full or log
    ids = [x for x in (value or "").split(",") if x]
    kept, left = [], []
    for lv in levels:
        if lv["id"] in ids:   # (a game mod already has this id: not both)
            continue
        why = left_out(lv["lua"], values)
        if why:
            left.append(lv["title"])
            if log:
                log("level script of %s left out: %s" % (lv["title"], why))
            continue
        trial = ids + [x["id"] for x in kept] + [lv["id"]]
        if most is not None and (len(trial) > most or len(",".join(trial)) > MAX_VALUE):
            left.append(lv["title"])
            if log_full:
                log_full("level script of %s (%s) left out: a start holds at most %d behaviour mods and %d characters of ids"
                    % (lv["title"], lv["id"], most, MAX_VALUE))
        else:
            kept.append(lv)
    base = os.path.join(feature_root, "behaviour")
    os.makedirs(base, exist_ok=True)
    keep_ids = {x["id"] for x in kept} | set(ids)   # (a game mod whose id starts with level- stays)
    for d in os.listdir(base):
        if d.startswith(MOD_PREFIX) and d not in keep_ids and os.path.isdir(os.path.join(base, d)):
            shutil.rmtree(os.path.join(base, d), ignore_errors=True)
    for lv in kept:
        spawns, bad = spawn_kinds(lv["lua"])
        if log and bad:
            log("level script of %s: --@spawn %s left out (an enemy record name of 1-15 letters or a UUID)"
                % (lv["title"], ", ".join(bad)))
        if spawn_lines and not lists and len(spawns) > behaviourmod.MAX_SPAWN:
            if log:
                log("level script of %s: --@spawn %s left out (this OpenHoD build takes %d in one script)"
                    % (lv["title"], ", ".join(spawns[behaviourmod.MAX_SPAWN:]), behaviourmod.MAX_SPAWN))
            spawns = spawns[:behaviourmod.MAX_SPAWN]
        if log and spawns and not spawn_lines:
            log("level script of %s: its --@spawn lines are left out (this OpenHoD build has no run-time spawns)"
                % lv["title"])
        rows = objects(lv["lua"])
        if log and rows and not named and re.search(rb"\bswitch(?:ed)?\b", OBJECT_LINE_RE.sub(b"", lv["lua"])):
            log("level script of %s: it works doors, switches or lifts, which a newer OpenHoD build does: here they don't move for it"
                % lv["title"])
        if log and not survival and re.search(rb"\bend_survival\b", lv["lua"]):
            log("level script of %s: it ends Survival rounds itself (hod.end_survival), which a newer OpenHoD build does: here a "
                "round ends by its clock" % lv["title"])
        behaviourmod._write_folder(os.path.join(base, lv["id"]), {
            "main.lua": lv["lua"],
            "behaviour.txt": behaviour_text(script_api(lv["lua"]), lv["chapter"], lv["uuid"],
                                            spawns if spawn_lines else (), rows if named else ()).encode("utf-8")})
    return ",".join(ids + [x["id"] for x in kept]), left
