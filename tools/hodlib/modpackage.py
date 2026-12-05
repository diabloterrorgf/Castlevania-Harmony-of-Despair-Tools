"""Game mods' own content packages: a .hodmod may bring whole DLC packages (new items, souls, text, sprites, sounds), which
the Mod Loader installs the way it installs chapters and music packs, as an unpacked package folder in the game's
content folder, <content>/HoDGameMod_<NN>, plus its content header, under a package number it picks itself.

A package is assembled on the player's machine from the mod's own files (files/packages/<package id>/...) and, for files
taken from the player's own copy of another game, its resources ("res:raw/...", hodlib/resources.py): the mod holds
none of another game's files. The mod's files are named for the number the author built them with ("built_package");
the loader renames the names that carry it for the number it picks (renumber below). The contents never carry the
number: a DLC table's text indexes count within its own package, and items, souls and glyphs use global indexes.

The block (in hodmod.json, capability "packages"):

  "packages": [{"id": "shield-rod", "title": "Shield Rod", "built_package": 19, "max_package": 63,
                "add": {"data/opd/weapon/ar/T_ARSW1B.CSR": "res:raw/sotn/T_ARSW1B.CSR"}}]

files/packages/<id>/... in the mod are the package's own files (data/... and 000info/...); 000info/package<NN>.dat is
written by the loader. max_package: the highest number the package may get (enemy packages: 20, their Compendium keys).

"make": {path in the package: {kind, params}}: files made on the player's machine. A table-row, text-bank or def-clone
recipe (hodlib/recipes.py) makes the one file it is named for, its text ids taking the package's own number. A package
kind (hodlib/resrecipes.py PACKAGE_KINDS: Nathan's art, banks, module and menu art) makes several files in one run, from
the mod's resources (a ROM kind), the game's files and the mod's own files it names in its params ("files"); a make
entry names one of them by its path, or a whole folder of the kind ("data/opd/player/nathan/": every file the run puts
there). Every file of the run must be taken by the package's make entries (its other outputs, such as a feature's data
file, are the mod's features', hodlib/hodmod.py). Runs are kept in the mod's resources folder's out/.
A package kind's entry may instead take one named output of its run and put it at the entry's own path ("take": the
output's file name; CHARACTER_HOST_DESIGN.md H6): a host character's package takes the body sprite and voice banks
another package of the mod makes (the same kind and params: one run) at the host's placeholder names, which
"seat_names" then moves to its seat's. A run whose entries in a package all "take" leaves its other outputs to the
mod's other package:

  "make": {"data/opd/player/chost/p_body.opd": {"kind": "cotm-nathan-art", "params": {...}, "take": "p_nathan.opd"}}

A folder entry's "take" may name a folder of the run instead ("data/opd/player/nathan/"): every output the run puts
there, by its own name, in the entry's folder, except the ones another entry of the package takes by name from the same
run (the host Nathan's body pages and palette beside his p_body.opd). With "seat_names", every file in a placeholder's
folder moves with it (chost/ -> chost<seat>/: an .opd names its pages and palette without a folder):

  "make": {"data/opd/player/chost/": {"kind": "cotm-nathan-art", "params": {...}, "take": "data/opd/player/nathan/"}}

  "make": {"data/player/player_test12.def": {"kind": "def-clone", "params": {...}},
           "data/opd/player/nathan/": {"kind": "cotm-nathan-art", "params": {"files": {...}}},
           "data/opd/weapon/wp/": {"kind": "cotm-nathan-art", "params": {"files": {...}}},
           "data/player/dllTest12.dll": {"kind": "nathan-module", "params": {}}}

Shot modules (docs/research/CATACOMBS_PORT.md §3.3, step L6): a package kind's make entry may also name a game module
of its own in dll/shot/ (dll/shot/<name>.dll, <name> dllshot + 1-13 letters or digits, never an official module's:
the HoD proxy's shot pool registers it, hodlib/enemyproxy.is_pool_shot_name; the loader lets a package carry one only as
a shot of its mod's enemy_kit, cotmkit.added_shots_problem), or
the folder "dll/shot/" (every module the run puts there): the kit package's shots,
souls and spells, made by the mod's own build from the player's DLC (hodlib/moduleclone.py). Never one of the
package's own files or an "add" (the mod carries no game module), and in a mod you add only as module-clone shots of
its enemy kit (the Mod Loader's hodmods.Mods.scan says why otherwise: their host libraries are native code built on the player's PC,
which hodlib/enemyproxy.py registers from <package>/hodmods/<profile>/, beside the module in dll/shot/).
spec["shot_modules"] lists the make entries that name them (empty without any).
"""
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
import uuid

from . import chapterpack, gamepaths, recipes, resources, resrecipes

PREFIX = "HoDGameMod_"
FOLDER_RE = re.compile(r"^HoDGameMod_[0-9]{2}\Z")
TITLE_PREFIX = "HoD Game Mod: "
MAX_PACKAGES = 4
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")
REL_RE = re.compile(r"^(data|000info)/[A-Za-z0-9_\-./]{1,200}\Z")
SHOT_DIR = "dll/shot/"
SHOT_RE = re.compile(r"^dll/shot/(dllshot[A-Za-z0-9]{1,13})\.dll\Z")   # (a shot module a package kind makes, L6)
# names that carry the package number (only these are renamed): 000info/packageNN.dat, textresNN_xx.txrc,
# <table>_dlcNN.dat, iconNN_<sheet>.dds, EnemyParamNN.dat, bgmNN_def.dat
NUMBERED = [re.compile(p, re.I) for p in (r"^(package)(\d\d)(\.dat)\Z", r"^(textres)(\d\d)(_[a-z]{2}\.txrc)\Z",
                                          r"^(.+_dlc)(\d\d)(\.dat)\Z", r"^(icon)(\d\d)(_[a-z]+\.dds)\Z",
                                          r"^(EnemyParam)(\d\d)(\.dat)\Z", r"^(bgm)(\d\d)(_def\.dat)\Z",
                                          r"^(enemy)(\d\d)(_def\.dat)\Z", r"^(enemy_)(\d\d)(_[a-z0-9_]+\.dds)\Z")]
# a chapter's files: chapters are installed as chapters (.hodchapter), never inside a game mod's package
CHAPTER_RE = re.compile(r"^data/(stage/|arc/stage|map/)", re.I)
# files the Mod Loader or the HoD proxy act on (custom enemies run in the proxy): not standalone content either
PROXY_FILES_RE = re.compile(r"^data/enemy/custom_enemies\.json\Z", re.I)


class ModPackageError(ValueError):
    """A packages block that is not valid, or a package that can't be made or installed."""


DEVICE_RE = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9]|conin\$|conout\$)(\..*)?\Z", re.I)


def _rel(v, what):
    if not isinstance(v, str) or not REL_RE.match(v) or \
            any(p in ("", ".", "..") or p.endswith(".") or DEVICE_RE.match(p) for p in v.split("/")):
        raise ModPackageError("%s: a path in the package (data/... or 000info/...)" % what)
    return v


def parse(block, names=()):
    """The packages block checked (names: the files in the .hodmod). Raises ModPackageError."""
    if not isinstance(block, list) or not 1 <= len(block) <= MAX_PACKAGES:
        raise ModPackageError("packages: a list of 1 to %d" % MAX_PACKAGES)
    out, ids = [], set()
    for p in block:
        if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not ID_RE.match(p["id"]) or set(p) - {"id", "title", "built_package",
                                                                                          "max_package", "add", "make",
                                                                                          "player_module", "seat_names"}:
            raise ModPackageError("packages: {id, title, built_package, max_package, add, make, player_module, "
                                  "seat_names}")
        pid = p["id"]
        if pid in ids:
            raise ModPackageError("package %s: named twice" % pid)
        ids.add(pid)
        title = p.get("title", pid)
        if not isinstance(title, str) or not 1 <= len(title) <= 60 or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF
                                                                          or 0x202A <= ord(c) <= 0x202E for c in title):
            raise ModPackageError("package %s: title of 1 to 60 characters" % pid)
        built = p.get("built_package")
        mx = p.get("max_package", chapterpack.NAMED_PACKAGES)
        for v, w in ((built, "built_package"), (mx, "max_package")):   # (above 63 a package's text shows another's)
            if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= chapterpack.NAMED_PACKAGES:
                raise ModPackageError("package %s: %s is a number from 1 to %d" % (pid, w, chapterpack.NAMED_PACKAGES))
        prefix = "files/packages/%s/" % pid
        own = sorted(n[len(prefix):] for n in names if n.startswith(prefix)
                     and not re.fullmatch(r"000info/package\d\d\.dat", n[len(prefix):], re.I))   # (the loader writes it)
        for rel in own:
            _rel(rel, "package %s file %s" % (pid, rel))
            if rel.lower().startswith("000info/"):
                raise ModPackageError("package %s: %s: the loader writes the package's 000info itself" % (pid, rel))
        add = p.get("add", {})
        if not isinstance(add, dict) or len(add) > 256:
            raise ModPackageError("package %s: add is {path in the package: res:<resource>}" % pid)
        added = {}
        for rel, src in add.items():
            _rel(rel, "package %s add" % pid)
            if rel.lower().startswith("000info/"):
                raise ModPackageError("package %s: %s: the loader writes the package's 000info itself" % (pid, rel))
            if not isinstance(src, str) or not src.startswith("res:"):
                raise ModPackageError("package %s add %s: res:<one of the mod's resources>" % (pid, rel))
            added[rel] = src[4:]
        mk = p.get("make", {})
        if not isinstance(mk, dict) or len(mk) > 64:
            raise ModPackageError("package %s: make is {path in the package: {kind, params}}" % pid)
        made = {}
        for rel, r in mk.items():
            folder = isinstance(rel, str) and rel.endswith("/")   # (a package kind's outputs in that folder, all)
            if isinstance(rel, str) and rel.lower().startswith("dll/"):   # (a shot module made by the mod's build:
                # a package kind's, never an official module's name)
                _shot_name_ok(pid, rel)
                if not isinstance(r, dict) or set(r) != {"kind", "params"} or r["kind"] not in resrecipes.PACKAGE_KINDS:
                    raise ModPackageError("package %s make %s: a shot module is made by one of the mod's build kinds "
                                          "(%s)" % (pid, rel, ", ".join(resrecipes.PACKAGE_KINDS) or "none yet"))
                made[rel] = _resource_make(pid, rel, r, folder, names)
                continue
            _rel(rel[:-1] if folder else rel, "package %s make" % pid)
            if rel.lower().startswith("000info/"):
                raise ModPackageError("package %s: %s: the loader writes the package's 000info itself" % (pid, rel))
            if isinstance(r, dict) and "take" in r and r.get("kind") in resrecipes.PACKAGE_KINDS and \
                    set(r) == {"kind", "params", "take"} and folder == (isinstance(r["take"], str) and
                                                                       r["take"].endswith("/")):
                # (one named output of the run at this entry's path; or, for a folder, a folder of the run's outputs)
                made[rel] = _resource_make(pid, rel, r, folder, names)
                continue
            if not isinstance(r, dict) or set(r) != {"kind", "params"} or r["kind"] not in MAKE_KINDS + \
                    resrecipes.PACKAGE_KINDS:
                raise ModPackageError("package %s make %s: {kind: %s, params}" % (
                    pid, rel, " | ".join(MAKE_KINDS + resrecipes.PACKAGE_KINDS)))
            if r["kind"] in resrecipes.PACKAGE_KINDS:
                made[rel] = _resource_make(pid, rel, r, folder, names)
                continue
            if folder:
                raise ModPackageError("package %s make %s: a folder is made by one of %s (a %s makes one file)" % (
                    pid, rel, ", ".join(resrecipes.PACKAGE_KINDS), r["kind"]))
            try:
                made[rel] = {"kind": r["kind"], "params": recipes.parse(r["kind"], r["params"])}
            except recipes.RecipeError as e:
                raise ModPackageError("package %s make %s: %s" % (pid, rel, e)) from None
            if not recipes.makes_new(r["kind"], made[rel]["params"]) and r["kind"] == "table-row":
                raise ModPackageError("package %s make %s: a package's table is a new one (no append mode)" % (pid, rel))
            for src, sha in recipes.sources(r["kind"], made[rel]["params"]):
                d = re.fullmatch(recipes.DLC_PATH_RE, src, re.I)
                if not d:
                    continue
                if r["kind"] not in DLC_SOURCE_KINDS:
                    raise ModPackageError("package %s make %s: a %s file is made from the base game's files only (not "
                                          "official DLC files)" % (pid, rel, r["kind"]))
                if int(d.group(1)) not in gamepaths.OFFICIAL_NAMES:   # (as hodmod's dlc: paths: official DLC only,
                    # never another mod's package, whose number the loader picks and whose files are not the game's)
                    raise ModPackageError("package %s make %s: %s is not a file of an official DLC package" % (
                        pid, rel, src))
                if not sha:
                    raise ModPackageError("package %s make %s: a file made from an official DLC's %s names its sha256 "
                                          "(from_sha256)" % (pid, rel, src))
        seats = {r["params"]["seat"] for r in made.values() if "seat" in r["params"]}
        if len(seats) > 1:   # (one package is one character's: its def, menu art and the rest all name the same seat)
            raise ModPackageError("package %s: its recipes name different character seats (%s)" % (
                pid, ", ".join(map(str, sorted(seats)))))
        if seats and any("seat" not in r["params"] for r in made.values()
                         if r["kind"] in ("def-clone", "nathan-menu-art")):   # (one that names none would default to 12;
            # character-menu-art always names one)
            raise ModPackageError("package %s: a def-clone and a nathan-menu-art recipe either all name the seat %s or "
                                  "none does" % (pid, next(iter(seats))))
        added_all = list(added) + list(made)
        for rel in own + added_all:
            if CHAPTER_RE.match(rel):
                raise ModPackageError("package %s: %s is a chapter's file (chapters are installed as chapters, not in a "
                                      "game mod's package)" % (pid, rel))
            if PROXY_FILES_RE.match(rel):
                raise ModPackageError("package %s: %s is run by the HoD proxy (custom enemies), which a package can't "
                                      "use" % (pid, rel))
            base = rel.rpartition("/")[2]
            for rx in NUMBERED:
                m = rx.match(base)
                if m and int(m.group(2)) != built:
                    raise ModPackageError("package %s: %s carries another package's number (it must carry %02d)" % (
                        pid, rel, built))
        lower = [r.lower() for r in own + added_all]
        if len(set(lower)) != len(lower):
            raise ModPackageError("package %s: a file is named twice (its own and added)" % pid)
        for rel in own + list(added):   # (a file the package carries or adds where a package kind makes its files)
            hit = [f for f in made if f.endswith("/") and rel.lower().rpartition("/")[0] + "/" == f.lower()]
            if hit:
                raise ModPackageError("package %s: %s is in %s, which %s makes" % (pid, rel, hit[0], made[hit[0]]["kind"]))
        if not any(r.startswith(("data/", SHOT_DIR)) for r in own + added_all):
            raise ModPackageError("package %s: no data/ files" % pid)
        # (a folder a package kind makes holds what its run puts there: two packages' folder entries clash only as the
        # same run, e.g. not Nathan's menu art for seat 12 and his host's for seat 13)
        def _files(names_, make_):
            return {r.lower() if not r.endswith("/") else
                    (r.lower(), json.dumps([make_[r]["kind"], make_[r]["params"]], sort_keys=True)) for r in names_}
        mine = {r.lower() for r in own + added_all}
        runs_mine = _files(own + added_all, made)
        for prev in out:
            same = {x if isinstance(x, str) else x[0] for x in runs_mine & _files(
                prev["own"] + list(prev["add"]) + list(prev["make"]), prev["make"])}
            if same:
                raise ModPackageError("packages %s and %s both carry %s (the game would read only one)" % (
                    prev["id"], pid, sorted(same)[0]))
        from . import playerhost   # (hodlib/playerhost.py: the package's player module, built on this PC)
        try:
            pm = playerhost.parse(p.get("player_module"), pid)
        except playerhost.PlayerHostError as e:
            raise ModPackageError(str(e)) from None
        if pm is not None and pm["dll"].lower() not in mine and pm["dll"].lower().rpartition("/")[0] + "/" not in mine:
            raise ModPackageError("package %s: player_module %s is no file of the package (its own or one it makes)"
                                  % (pid, pm["dll"]))
        seat_files, seat_folders = _seat_maps(pid, p.get("seat_names"), own, made, next(iter(seats), None))
        if any(r["kind"] == "def-clone" and r["params"].get("host") for r in made.values()):   # (a host character:
            # the host build places the seat's module in the installed package, hodlib/playerhost.place_host)
            mods = [r for r in own + added_all if re.fullmatch(r"data/player/dll[^/]*\.dll", r, re.I)]
            if pm is not None or mods:
                raise ModPackageError("package %s: a host character's package carries no player module (%s): the "
                                      "character host is built on the player's PC" % (
                                          pid, mods[0] if mods else "player_module"))
        out.append({"id": pid, "title": title, "built_package": built, "max_package": mx, "own": own, "add": added,
                    "make": made, "player_module": pm, "seat": next(iter(seats), None), "seat_files": seat_files,
                    "seat_folders": seat_folders,
                    "shot_modules": sorted(r for r in made if r == SHOT_DIR or SHOT_RE.match(r))})
    return out


def seat_placeholders(t):
    """{placeholder path: (patch name, per-seat pattern)} of a character host template's per-seat file names (its
    "string" patches naming a game file: the body sprite, the voice banks). A placeholder is the patch's own
    "placeholder" (the body sprite: "data/opd/player/chost/p_body.opd" for chost{seat}/p_ch{seat}.opd, a file name of
    the seat's own because the game reuses a body sprite loaded under the same file name), else the path with "{seat}"
    left out ("data/sound/VX_CH"); a bank name without an extension stands for its .xsb and .xwb."""
    out = {}
    for x in t["patches"]:
        if x["kind"] != "string":
            continue
        v = x["value"].replace("\\", "/").lstrip("/")
        if not v.lower().startswith("data/"):
            continue
        for ext in ([""] if "." in v.rpartition("/")[2] else [".xsb", ".xwb"]):
            out[((x.get("placeholder") or v.replace("{seat}", "")) + ext).lower()] = (x["name"], v + ext)
    return out


def seat_folders(t):
    """{placeholder folder: per-seat folder pattern} of a character host template's per-seat file names whose folder
    names the seat ("data/opd/player/chost/": "data/opd/player/chost{seat}/"): every file in such a folder moves with
    its placeholder (the body sprite's pages and palette, which its .opd names without a folder)."""
    out = {}
    for x in t["patches"]:
        v = x["value"].replace("\\", "/").lstrip("/") if x["kind"] == "string" else ""
        head = v.rpartition("/")[0] + "/"
        if v.lower().startswith("data/") and "{seat}" in head:
            out[head.replace("{seat}", "").lower()] = head
    return out


def _seat_files(pid, on, own, made, seat):
    """{own path: the seat's path} of a package's "seat_names" (_seat_maps' first half; {} when off)."""
    return _seat_maps(pid, on, own, made, seat)[0]


def _seat_maps(pid, on, own, made, seat, token=None):
    """A package's "seat_names" (CHARACTER_HOST_DESIGN.md §6.2): true puts the files it carries at its character
    host's placeholder names (seat_placeholders) at the seat's names ("chost13/p_body.opd", "VX_CH13.xsb"), the names
    the host build patches into the seat's clone, and every other file it carries or takes in a placeholder's folder
    (seat_folders: chost/) in the seat's folder (chost13/) under its own name -> ({own or taken path: the seat's path},
    {a folder entry's folder in a placeholder's folder: the seat's folder}); ({}, {}) when off. token: the text put
    for "{seat}" instead of the seat's number (a benched character's names, bench())."""
    if on is None or on is False:
        return {}, {}
    if on is not True:
        raise ModPackageError("package %s: seat_names is true (or left out)" % pid)
    hosts = {r["params"]["host"] for r in made.values() if r["kind"] == "def-clone" and r["params"].get("host")}
    if len(hosts) != 1 or seat is None:
        raise ModPackageError("package %s: seat_names goes with one def-clone from a character host (its seat and its "
                              "names)" % pid)
    from . import behaviourmod   # (the templates' one loader)
    t = behaviourmod.host_template(next(iter(hosts)))
    names = seat_placeholders(t)
    dirs = seat_folders(t)
    out, folders = {}, {}
    tok = str(seat) if token is None else token
    for rel in list(own) + [k for k, r in made.items() if r.get("take")]:   # (and the files it takes from a run)
        hit = names.get(rel.lower())
        head, _, base = rel.rpartition("/")
        moved = dirs.get(head.lower() + "/") if head else None
        if hit:
            out[rel] = hit[1].replace("{seat}", tok)
        elif moved and not base:   # (a folder entry taking a run's folder: its outputs go in the seat's folder)
            folders[rel] = moved.replace("{seat}", tok)
        elif moved:
            out[rel] = moved.replace("{seat}", tok) + base
    if not out and not folders:
        raise ModPackageError("package %s: seat_names, but it carries none of host %s's per-seat files (%s)" % (
            pid, next(iter(hosts)), ", ".join(sorted(v[1].replace("{seat}", "") for v in names.values()))))
    taken = {r.lower() for r in list(own) + list(made) if r not in out and r not in folders}
    clash = sorted(v for v in list(out.values()) + list(folders.values()) if v.lower() in taken)
    if clash:
        raise ModPackageError("package %s: it carries %s both by its seat's name and as a seat_names file" % (
            pid, clash[0]))
    return out, folders


SEAT_DEF_RE = re.compile(r"(data/player/player_test)(1[2-5])(\.def)\Z", re.I)


def reseat(spec, seat):
    """A parsed package (parse()'s) moved to this start's character seat `seat` (12-15) -> a new spec: each seat-aware
    recipe's "seat" (def-clone, nathan-menu-art, a host weapon table-row; a host def-clone's seat-named fields and a
    host weapon row's mask and sprite slot too: recipes.reseat), its
    seat_names files at the new seat's names, and a def named for its old seat (data/player/player_test<seat>.def)
    named for the new one, so two characters' packages never carry the same record name. The same spec when its seat
    is already `seat`, it has none, or `seat` is None (no seat this start: kept as made). CHARACTER_SLOTS_DESIGN.md
    §3 (S3), CHARACTER_HOST_DESIGN.md §12d. Raises ModPackageError."""
    old = spec.get("seat")
    if old is None or seat is None or seat == old or spec.get("player_module") is not None:
        return spec   # (a package with a player module of its own stays as built: its module is its seat's,
        #              hodlib/playerhost.py; only host characters move)
    if not isinstance(seat, int) or isinstance(seat, bool) or not 12 <= seat <= 15:
        raise ModPackageError("package %s: seat %r is not a character seat (12-15)" % (spec["id"], seat))
    made = {}
    for rel, r in spec["make"].items():
        p = r["params"]
        if "seat" in p and r["kind"] in ("def-clone", "table-row"):   # (a host weapon row: the seat's bit and slot)
            try:
                p = recipes.reseat(r["kind"], p, seat)
            except recipes.RecipeError as e:
                raise ModPackageError("package %s make %s: %s" % (spec["id"], rel, e)) from None
        elif "seat" in p:   # (nathan-menu-art, character-menu-art: their names take NN = seat - 1 when they run)
            p = dict(p, seat=seat)
        m = SEAT_DEF_RE.match(rel)
        if r["kind"] == "def-clone" and m and int(m.group(2)) == old:
            rel = "%s%d%s" % (m.group(1), seat, m.group(3))
        made[rel] = dict(r, params=p)
    if len({k.lower() for k in made}) != len(made) or {k.lower() for k in made} & {
            k.lower() for k in spec["own"] + list(spec["add"]) if k not in (spec.get("seat_files") or {})}:
        raise ModPackageError("package %s: its record's name for seat %d is a file it carries already" % (
            spec["id"], seat))
    out = dict(spec, make=made, seat=seat)
    if spec.get("seat_files") or spec.get("seat_folders"):   # (and every file in a placeholder's folder)
        out["seat_files"], out["seat_folders"] = _seat_maps(spec["id"], True, spec["own"], made, seat)
    return out


BENCH_ART_RE = re.compile(r"(data/menu/(?:chara_SEL|ui_chara|ui_face|g_face))(\d\d)(\.dds)\Z", re.I)
BENCH_TOKEN = "b%d"   # (a benched character's per-seat file names: "{seat}" -> b<parking id>, chostb17/..., VX_CHb17.xsb)


def bench(spec, parking, seat):
    """A parsed package of a host character moved to the bench (docs/research/CHARACTER_ROSTER_DESIGN.md §2 R-a, §7):
    built as for `seat` (reseat: the first seat holding its template, whose names its record, voice cues and weapon
    row use; its module is that seat's), then its def-clone's id is the parking id `parking` (17-31; the module name
    stays "Test<seat>") and its def file data/player/player_test<parking>.def, its menu art at NN = parking - 1
    (assemble renames the textures the menu-art kinds make for the seat), and its seat_names files at bench names
    ("{seat}" -> b<parking>: chostb17/p_body.opd, VX_CHb17.xsb), which no seat's module names: the HoD proxy serves
    them under the seat's names only while the character holds it (roster.txt alias lines). The spec gets "bench"
    (the parking id) and "bench_names" ({bench name or folder: the seat's name or folder}: the alias lines' pairs).
    Raises ModPackageError."""
    from . import charseats
    if spec.get("seat") is None or spec.get("player_module") is not None:
        raise ModPackageError("package %s: only a character on a character host waits on the bench" % spec["id"])
    if parking not in charseats.PARKING or seat not in charseats.SEATS:
        raise ModPackageError("package %s: bench id %r on seat %r (17-31 on 12-15)" % (spec["id"], parking, seat))
    s = reseat(spec, seat)
    if not any(r["kind"] == "def-clone" and "seat" in r["params"] for r in s["make"].values()):
        raise ModPackageError("package %s: a benched character's package makes its def-clone (its record)" %
                              spec["id"])
    made = {}
    for rel, r in s["make"].items():
        if r["kind"] == "def-clone" and "seat" in r["params"]:
            r = dict(r, params=dict(r["params"], parking=parking))
            m = SEAT_DEF_RE.match(rel)
            if m:
                rel = "%s%d%s" % (m.group(1), parking, m.group(3))
        made[rel] = r
    if len({k.lower() for k in made}) != len(made) or {k.lower() for k in made} & {
            k.lower() for k in s["own"] + list(s["add"]) if k not in (s.get("seat_files") or {})}:
        raise ModPackageError("package %s: its bench record's name is a file it carries already" % spec["id"])
    out = dict(s, make=made, bench=parking, bench_names={})
    if s.get("seat_files") or s.get("seat_folders"):
        files, folders = _seat_maps(spec["id"], True, s["own"], made, seat, token=BENCH_TOKEN % parking)
        out["seat_files"], out["seat_folders"] = files, folders
        out["bench_names"] = dict({files[k]: v for k, v in s["seat_files"].items() if k in files},
                                  **{folders[k]: v for k, v in s["seat_folders"].items() if k in folders})
    return out


def bench_art(out, spec):
    """assemble's last step for a benched package (bench()): the menu textures named for its seat (NN = seat - 1)
    renamed for its parking id (NN = parking - 1)."""
    if not spec.get("bench"):
        return out
    old, new = "%02d" % (spec["seat"] - 1), "%02d" % (spec["bench"] - 1)
    res = {}
    for k, v in out.items():
        m = BENCH_ART_RE.match(k)
        res[m.group(1) + new + m.group(3) if m and m.group(2) == old else k] = v
    if len({k.lower() for k in res}) != len(res):
        raise ModPackageError("package %s: its menu art for bench id %d is a file it carries already" % (
            spec["id"], spec["bench"]))
    return res


def _bench_name(prefix, name):
    """A body page's or palette's name for a benched character: `prefix` + name (at most 15 letters, the .opd's name
    field), else `prefix` + a digest of it (the extension kept for a palette)."""
    stem, ext = (name[:-4], name[-4:]) if name.lower().endswith((".col", ".csr")) else (name, "")
    new = prefix + stem + ext
    if len(new) <= 15:
        return new
    return prefix + hashlib.sha1(name.lower().encode()).hexdigest()[:15 - len(prefix) - len(ext)] + ext


def _opd_with_names(blob, names):
    """An .opd's bytes with its page and palette names renamed ({old name: new name}; sprites.Opd._name_fields: a
    u8 length and the text in a 16-byte field). -> (bytes, {old: new} of the names it holds)."""
    import struct
    from . import sprites
    fd, tmp = tempfile.mkstemp(suffix=".opd")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(blob)
        fields = sprites.Opd(tmp).name_fields
    except (ValueError, IndexError, struct.error) as e:
        raise ModPackageError("a benched character's body .opd can't be read (%s)" % e) from None
    finally:
        os.unlink(tmp)
    out, used = bytearray(blob), {}
    for at, kind, text in fields:
        if kind == "label":
            continue
        new = names(text)
        enc = new.encode("latin-1")
        out[at:at + 16] = bytes([len(enc)]) + enc + bytes(15 - len(enc))
        used[text] = new
    return bytes(out), used


def bench_body(out, spec):
    """assemble's last step for a benched package (bench()): the game finds an .opd's pages and palette beside it by
    name and keeps them by name, so a benched character's pages, which the HoD proxy serves in the seat's folder
    beside the holder's (roster.txt, CHARACTER_ROSTER_DESIGN §7), get names of their own: each .opd in its bench
    folders names them "b<parking id>" + their name, and the files are renamed to match."""
    if not spec.get("bench"):
        return out
    prefix = BENCH_TOKEN % spec["bench"]
    folders = {v.lower() for v in (spec.get("seat_folders") or {}).values()} | {
        v.rpartition("/")[0].lower() + "/" for v in (spec.get("seat_files") or {}).values()
        if v.lower().endswith(".opd")}
    res = dict(out)
    for k in [k for k in out if k.lower().endswith(".opd") and k.rpartition("/")[0].lower() + "/" in folders]:
        b, used = _opd_with_names(out[k], lambda n: _bench_name(prefix, n))
        res[k] = b
        head = k.rpartition("/")[0] + "/"
        for old, new in used.items():
            for o, n in ((old, new), (old + ".csr", new + ".csr")):
                hit = next((x for x in res if x.lower() == (head + o).lower()), None)
                if hit is not None and o.lower() != n.lower():
                    res[head + n] = res.pop(hit)
    if len({k.lower() for k in res}) != len(res):
        raise ModPackageError("package %s: its bench page names clash with a file it carries" % spec["id"])
    return res


BENCH_MODULE = "data/player/dllTest%d_b%d.dll"   # (a benched package's stand-in module file: seat, parking id)
BENCH_MODULE_SIZE = 512


def bench_module(out, spec):
    """assemble's last step for a benched package (bench()): a stand-in file data/player/dllTest<seat>_b<parking>.dll.
    The game's DLC loop (8245BFA8) makes a package's player records only for the def entries whose module name (here
    "Test<seat>") is part of the path of a data/player/ .dll file in the same package, so without one the benched
    record is never made. The file is never loaded: the swap keeps the seat's module path and the HoD proxy takes the
    benched records out of the table right after it is built; its name is never the seat's own module
    (dllTest<seat>.dll). Zeros, 512 bytes."""
    if not spec.get("bench"):
        return out
    rel = BENCH_MODULE % (spec["seat"], spec["bench"])
    if any(k.lower() == rel.lower() for k in out):
        raise ModPackageError("package %s: it carries %s, its bench module's name" % (spec["id"], rel))
    return dict(out, **{rel: bytes(BENCH_MODULE_SIZE)})


def _shot_name_ok(pid, rel):
    """A shot module's path in the package: dll/shot/dllshot<name>.dll, its name never an official module's."""
    from . import enemyproxy
    if rel == SHOT_DIR:
        return rel
    m = SHOT_RE.match(rel)
    if m and m.group(1).lower() in enemyproxy.OFFICIAL_SHOTS:
        raise ModPackageError("package %s: %s is an official shot module's name (the game would run the official "
                              "module for it)" % (pid, rel))
    if not m or not enemyproxy.is_pool_shot_name(m.group(1)):
        raise ModPackageError("package %s: %s is not a shot module of its own the HoD proxy registers (dll/shot/<name>"
                              ".dll, <name> dllshot and 1-13 letters or digits)" % (pid, rel))
    return rel


def carries_modules(specs):
    """Whether a parsed packages block makes game modules (shot modules: only the tools' own mods may)."""
    return any(s.get("shot_modules") for s in specs or [])


def _resource_make(pid, rel, r, folder, names):
    """A make entry of a package kind (hodlib/resrecipes.py PACKAGE_KINDS) checked: a file it makes (its path in the
    package, the one the kind puts that output at) or one of its folders (every output it puts there); the mod's own
    files it reads must be in the mod."""
    kind = r["kind"]
    take = None
    try:
        params = resrecipes.parse(kind, r["params"])
        if "take" in r and folder:   # (a folder of the run's package outputs, put in the folder rel)
            take = r["take"]
            if take not in resrecipes.package_folders(kind, params):
                raise resrecipes.RecipeError("take names none of its folders (%s)" % ", ".join(
                    resrecipes.package_folders(kind, params)))
        elif "take" in r:   # (one output by its file name, put at rel: its own path is the run's)
            t = r["take"]
            dst = resrecipes.output(kind, params, t) if isinstance(t, str) and "/" not in t else None
            if not dst or dst[0] != "package":
                raise resrecipes.RecipeError("take names none of its package files (%r)" % (t,))
            take = dst[1]
        elif folder:
            if rel not in resrecipes.package_folders(kind, params):
                raise resrecipes.RecipeError("its folders are %s" % ", ".join(resrecipes.package_folders(kind, params)))
        elif resrecipes.output(kind, params, rel.rpartition("/")[2]) != ("package", rel):
            raise resrecipes.RecipeError("it does not make %s" % rel)
    except resrecipes.RecipeError as e:
        raise ModPackageError("package %s make %s: %s" % (pid, rel, e)) from None
    for name, path in resrecipes.carried(kind, params).items():
        if path not in names:
            raise ModPackageError("package %s make %s: %s reads the mod's %s (%s), which the mod does not carry" % (
                pid, rel, kind, path, name))
    return {"kind": kind, "params": params, "take": take} if take else {"kind": kind, "params": params}


def renumber(rel, built, pkg):
    """A package file's name for package `pkg`, where the mod's files are named for `built`."""
    if built == pkg:
        return rel
    head, _, base = rel.rpartition("/")
    for rx in NUMBERED:
        m = rx.match(base)
        if m and int(m.group(2)) == built:
            base = "%s%02d%s" % (m.group(1), pkg, m.group(3))
            break
    return (head + "/" + base) if head else base


MAKE_KINDS = ("table-row", "text-bank", "def-clone")   # (package files made from the player's own game files:
# hodlib/recipes.py; text ids in them take the package's own number, the one the loader picks, as their top byte)
# Kinds whose source may be an official DLC's file (dlc:NN/data/..., read only, pinned by from_sha256: a def cloned
# from Simon's player_simon.def, a weapon row cloned from his weaponset_dlc15.dat). The caller's read() resolves it
# as hodmod.Stack does: the installed official package NN, never a mod's own (HoDGameMod_NN, HoDMod_NN, ...).
DLC_SOURCE_KINDS = ("table-row", "def-clone")


def assemble(spec, patch_files, res, pkg, read=None, mod_id=None):
    """{path in the package: bytes} for package number pkg. patch_files: the .hodmod's files; res: its Resources (or
    None) for the "add" files, each of which must have been taken from the player's own copy; read(game path): the
    player's game file, for the "make" files (a dlc:NN/... path: installed official package NN's, as hodmod.Stack
    reads it; its sha256 must be the one the recipe pins). Text ids in made files take pkg's byte (pkg x 4).
    mod_id: the mod's id; given, a package whose player module has module code (playerhost "code") gets the
    generated headers of its runs written for that code (write_headers) before this returns."""
    prefix = "files/packages/%s/" % spec["id"]
    out, count = {}, 0
    for rel in spec["own"]:   # (seat_files: a host character's files at its seat's names)
        out[renumber((spec.get("seat_files") or {}).get(rel, rel), spec["built_package"], pkg)] = \
            patch_files[prefix + rel]
    runs, claimed, headers, whole = {}, {}, {}, set()   # (a package kind runs once for every make entry naming it with the same
    # params)
    named = {}   # (run key -> the outputs entries take by name: a folder take leaves them to those entries)
    for rel, r in spec.get("make", {}).items():
        if r.get("take") and not rel.endswith("/"):
            named.setdefault(json.dumps([r["kind"], r["params"]], sort_keys=True), set()).add(r["take"])
    for rel, r in spec.get("make", {}).items():
        if r["kind"] not in resrecipes.PACKAGE_KINDS:
            continue
        key = json.dumps([r["kind"], r["params"]], sort_keys=True)   # (a seat is in the params: another seat, another
        # run; resrecipes.made keys its cache by them too, so a set of seats that comes back is not rebuilt)
        if key not in runs:
            outs = _resource_run(spec, r, patch_files, res, read)
            runs[key] = resrecipes.package_outputs(r["kind"], r["params"], outs)
            headers.update(resrecipes.header_outputs(r["kind"], r["params"], outs))
            claimed[key] = set()
        if r.get("take") and rel.endswith("/"):   # (a folder of the run's outputs, by their own names, in this folder:
            # the seat's folder with seat_names)
            took = sorted(p for p in runs[key] if p.rpartition("/")[0] + "/" == r["take"] and p not in named.get(key, ()))
            if not took:
                raise ModPackageError("package %s: %s made nothing in %s for %s" % (spec["id"], r["kind"], r["take"], rel))
            to = (spec.get("seat_folders") or {}).get(rel, rel)
            for p in took:
                out[renumber(to + p.rpartition("/")[2], spec["built_package"], pkg)] = runs[key][p]
            count += len(took)
            continue
        if r.get("take"):   # (one output at this entry's own path, its seat's name with seat_names)
            if r["take"] not in runs[key]:
                raise ModPackageError("package %s: %s made no %s for %s" % (spec["id"], r["kind"], r["take"], rel))
            out[renumber((spec.get("seat_files") or {}).get(rel, rel), spec["built_package"], pkg)] = \
                runs[key][r["take"]]
            count += 1
            continue
        whole.add(key)
        took = [p for p in runs[key] if (p.rpartition("/")[0] + "/" == rel if rel.endswith("/") else p == rel)]
        if not took:
            raise ModPackageError("package %s: %s made nothing for %s" % (spec["id"], r["kind"], rel))
        for p in took:
            if p.lower().startswith(SHOT_DIR):
                _shot_name_ok(spec["id"], p)
            out[renumber(p, spec["built_package"], pkg)] = runs[key][p]
        claimed[key].update(took)
        count += len(took)
    for key, outs in runs.items():   # (every file a run makes goes in the package: none is left out unnoticed; a run
        # the package only takes from leaves the rest to the mod's other package)
        if key not in whole:
            continue
        left = sorted(set(outs) - claimed[key])
        if left:
            raise ModPackageError("package %s: %s also made %s, which the package does not take (name its folder in "
                                  "make)" % (spec["id"], json.loads(key)[0], ", ".join(left[:3])))
    for rel, name in spec["add"].items():
        if res is None:
            raise ModPackageError("package %s needs files from your own games, and the mod has none" % spec["id"])
        try:
            p = res.path(name)
        except ValueError as e:
            raise ModPackageError(str(e)) from None
        with open(p, "rb") as f:
            out[renumber(rel, spec["built_package"], pkg)] = f.read()
    for rel, r in spec.get("make", {}).items():
        if r["kind"] in resrecipes.PACKAGE_KINDS:
            continue
        if read is None:
            raise ModPackageError("package %s makes files from the game's, and the game's files are not known" % spec["id"])
        count += 1
        try:
            for src, sha in recipes.sources(r["kind"], r["params"]):   # (an official DLC's file: the version pinned)
                if not src.lower().startswith("dlc:"):
                    continue
                b = read(src)
                if b is None:
                    raise recipes.RecipeError("%s is missing" % src)
                if hashlib.sha256(b).hexdigest() != sha:
                    raise recipes.RecipeError("%s is another version than the one the mod was made from" % src)
            out[renumber(rel, spec["built_package"], pkg)] = recipes.run(r["kind"], r["params"], read, pkg=pkg)
        except (recipes.RecipeError, OSError) as e:
            raise ModPackageError("package %s: %s can't be made (%s)" % (spec["id"], rel, e)) from None
    if len({k.lower() for k in out}) != len(spec["own"]) + len(spec["add"]) + count:
        raise ModPackageError("package %s: two of its files get the same name for package %d" % (spec["id"], pkg))
    out = bench_module(bench_body(bench_art(out, spec), spec), spec)   # (a benched package: its art and pages named
    # for it, and the stand-in module file its record needs)
    out = {k: v for k, v in out.items() if not re.fullmatch(r"000info/package\d+\.dat", k, re.I)}
    out["000info/package%02d.dat" % pkg] = b"PackageInfo\r\n"
    pm = spec.get("player_module")
    if pm is not None:
        from . import playerhost
        try:
            playerhost.check_files(pm, out)
        except playerhost.PlayerHostError as e:
            raise ModPackageError("package %s: %s" % (spec["id"], e)) from None
        if mod_id is not None and pm.get("code"):
            write_headers(mod_id, spec, headers)
    return out


def write_headers(mod_id, spec, headers):
    """The generated headers a package's player module code includes (its runs' "headers" outputs, {name: text}),
    with the code's own (tools/nathanmodule: headers()), into playerhost.headers_dir(mod_id, package id), where the
    code's extra() reads them when the module is built. -> the folder."""
    from . import playerhost
    pm = spec.get("player_module")
    if not pm or not pm.get("code"):
        raise ModPackageError("package %s has no player module code to write headers for" % spec["id"])
    try:
        code = playerhost.code_module(pm)
        art = {n: t for n, t in headers.items() if n in code.ART_HEADERS}
        body = {n: t for n, t in headers.items() if n in code.BODY_HEADERS}
        return code.write_headers(playerhost.headers_dir(mod_id, spec["id"]), code.headers(art, body))
    except (playerhost.PlayerHostError, ImportError, OSError, ValueError) as e:
        raise ModPackageError("package %s: its player module's headers can't be written (%s)" % (spec["id"], e)) from None


def _resource_run(spec, r, patch_files, res, read):
    """{output name: bytes} of one run of a package kind (hodlib/resrecipes.py), kept in the mod's resources folder's
    out/ between checks: from the source of the mod's resources block it reads (a ROM kind; res: the mod's Resources),
    the game's files (read, as for the other make kinds) and the mod's own files it carries (patch_files)."""
    kind = r["kind"]
    if read is None:
        raise ModPackageError("package %s makes files from the game's, and the game's files are not known" % spec["id"])
    reader = res.reader() if res is not None and hasattr(res, "reader") else None
    src = None
    try:
        if not resrecipes.is_game(kind):
            sid = resrecipes.source_of(res.spec, kind, r["params"]) if reader is not None else None
            if sid is None:
                raise ModPackageError("package %s needs files from your own %s (%s), and the mod takes none" % (
                    spec["id"], resrecipes.source_kind(kind, r["params"]), kind))
            src = resrecipes.ResourceFiles(reader, sid)
        outputs, _inputs = resrecipes.made(kind, r["params"], src, read, reader.out_dir if reader else None,
                                           files=patch_files)
    except (resrecipes.RecipeError, resources.ResourceError, OSError) as e:
        raise ModPackageError("package %s: %s can't be made (%s)" % (spec["id"], kind, e)) from None
    return outputs


def content_hash(files, title=""):
    h = hashlib.sha256(title.encode("utf-8") + b"\0")
    for rel in sorted(files):
        h.update(rel.encode() + b"\0" + hashlib.sha256(files[rel]).digest())
    return h.hexdigest()


def sweep_old(content_dir):
    """Remove HoDGameMod_NN.*.old folders an earlier swap could not delete."""
    for d in os.listdir(content_dir) if os.path.isdir(content_dir) else []:
        if d.startswith(PREFIX) and d.endswith(".old"):
            shutil.rmtree(os.path.join(content_dir, d), ignore_errors=True)


def installed(content_dir, duplicates=None):
    """{(mod id, package id): {"package", "folder", "sha256", "name"}} of the game mods' packages in the content folder.
    duplicates: a list that gets every further folder with a key already seen (or an unreadable mod.json)."""
    out = {}
    for name in sorted(os.listdir(content_dir)) if os.path.isdir(content_dir) else []:
        if not FOLDER_RE.match(name) or not os.path.isdir(os.path.join(content_dir, name)):   # (a stray file or a dead
            continue                                                                         # link is no package)
        num = name[len(PREFIX):]
        folder = os.path.join(content_dir, name)
        try:
            with open(os.path.join(folder, "mod.json"), encoding="utf-8") as f:
                m = json.load(f)
        except (OSError, ValueError):
            m = {}
        key = (m.get("hodmod"), m.get("package_id")) if isinstance(m, dict) else (None, None)
        ent = {"package": int(num), "folder": folder, "sha256": m.get("content_sha256") if isinstance(m, dict) else None,
               "name": name}
        if not all(isinstance(k, str) for k in key):
            key = ("?", name)
        if key in out and duplicates is not None:
            duplicates.append(ent)
        else:
            out[key] = ent
    return out


def install(files, content_dir, headers_dir, pkg, header_template, mod_id, spec, extra=None):
    """Install the assembled files as <content_dir>/HoDGameMod_<pkg> with its header. -> its mod.json (with "folder")."""
    if not 1 <= pkg <= min(spec["max_package"], chapterpack.NAMED_PACKAGES):
        raise ModPackageError("package %s needs a number from 1 to %d" % (spec["id"], spec["max_package"]))
    content_id = "%s%02d" % (PREFIX, pkg)
    final = os.path.join(content_dir, content_id)
    os.makedirs(content_dir, exist_ok=True)
    chapterpack.sweep_leftovers(content_dir)
    sweep_old(content_dir)
    work = tempfile.mkdtemp(prefix="hodmod_", dir=content_dir)   # (the loader's sweep knows hodmod_ folders)
    try:
        dst = os.path.join(work, content_id)
        root = os.path.realpath(dst)
        for rel, data in files.items():
            out = os.path.join(dst, *rel.split("/"))
            if os.path.commonpath([os.path.realpath(out), root]) != root:
                raise ModPackageError("unsafe path in package: %s" % rel)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "wb") as f:
                f.write(data)
        info = dict(kind="hodmod", hodmod=mod_id, package_id=spec["id"], title=spec["title"], installed_package=pkg,
                    content_sha256=content_hash(files, spec["title"]), installed=time.strftime("%Y-%m-%d %H:%M:%S"),
                    **(extra or {}))
        with open(os.path.join(dst, "mod.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, indent=1, ensure_ascii=False)
        with open(header_template, "rb") as f:
            hdr = bytearray(f.read())
        if len(hdr) != chapterpack.HEADER_SIZE:
            raise ModPackageError("the DLC header used as a base is not a content header")
        name16 = (TITLE_PREFIX + spec["title"]).encode("utf-16-be")[:254]
        if len(name16) >= 2 and 0xD8 <= name16[-2] <= 0xDB:
            name16 = name16[:-2]
        hdr[8:8 + 256] = name16.ljust(256, b"\0")
        hdr[0x108:0x108 + 42] = content_id.encode().ljust(42, b"\0")
        os.makedirs(headers_dir, exist_ok=True)
        header = os.path.join(headers_dir, content_id + ".header")
        old_header = open(header, "rb").read() if os.path.exists(header) else None
        with open(header, "wb") as f:
            f.write(hdr)
        backup = None
        if os.path.exists(final):
            backup = "%s.%s.old" % (final, uuid.uuid4().hex[:6])
            try:
                chapterpack.retry(os.rename, final, backup)
            except OSError as e:
                chapterpack._put_back(header, old_header)
                raise ModPackageError("%s can't be replaced (is the game running?): %s" % (content_id, e)) from None
        try:
            chapterpack.retry(os.rename, dst, final)
        except Exception:
            if backup and os.path.exists(backup) and not os.path.exists(final):
                chapterpack.retry(os.rename, backup, final)
            chapterpack._put_back(header, old_header)
            raise
        if backup:
            shutil.rmtree(backup, ignore_errors=True)
        info["folder"] = final
        return info
    finally:
        shutil.rmtree(work, ignore_errors=True)


def uninstall(content_dir, headers_dir, pkg, name=None):
    content_id = name if name and FOLDER_RE.match(name) else "%s%02d" % (PREFIX, pkg)
    final = os.path.join(content_dir, content_id)
    header = os.path.join(headers_dir, content_id + ".header")
    if not os.path.isdir(final):
        try:
            if os.path.exists(header):
                os.remove(header)
        except OSError:
            pass
        return False
    gone = "%s.%s.old" % (final, uuid.uuid4().hex[:6])
    try:
        chapterpack.retry(os.rename, final, gone)
    except OSError as e:
        raise ModPackageError("%s can't be taken out (is the game running?): %s" % (content_id, e)) from None
    shutil.rmtree(gone, ignore_errors=True)
    header = os.path.join(headers_dir, content_id + ".header")
    try:
        if os.path.exists(header):
            os.remove(header)
    except OSError:
        pass
    return True
