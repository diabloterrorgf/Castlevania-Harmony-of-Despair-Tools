"""hodsense part 15a: stage knowledge for autoplay (hs_play). Any stage, read from the game: no hand-made stage files.

  hodsense.py play --stage [--data DIR | --level FILE]   rooms, room links, the boss area and why, what was learned

What it knows, and where from (tags: [code] read in code, [data] read in the game's files, [game] seen in the game,
[guess] not checked):
  * the collision grid and each cell's room id (high byte) from memory: hodsense.Grid.from_memory [code+game];
  * the stage's name: the stage manager's list entry at its stage index (hs_menu.stage_rows) [data];
  * the stage's own files when found (the copy's data folder, --data DIR, else tools/hodlib.library's game data):
    *_set.dat placements, stageNN_def.dat (+0x28/+0x2C: the pause map's boss marker in map px; build_package writes
    it there) [data]. A Level Editor level JSON (--level) gives the same for a test level, with its "boss_room";
  * the boss area, best evidence first, each source kept by name:
      live      an enemy whose boss byte (+0xEC) is 1 [code ANY_ENEMY_BOSS.md; not game-read on base bosses yet]
      level     a level JSON's boss_room / boss_rooms_more [data: the editor's own field]
      placement a placed enemy named as a base-game boss (fafni, puppet, last, brau, death, asyu, x1dr00) [data]
      rules     the level's boss-rules placements that must be beaten ("Stage boss" / "Must be beaten": a level
                JSON's flags, else the installed chapters' rows; hodlib.bossrules); their rooms always join the
                area found above [data]
      marker    the def's map marker -> the room under it. The map is the editor's minimap layout (margin 40 in a
                511x399 map, centred) [data: on every base stage the marker is in the boss placement's room or, on
                Chapter 1, the touching tower room 5 (placement room 4)]
      doors     rooms with bossDoor gimmicks that touch the area above (the area's entrances) [data]
  * room links: rooms whose open (not solid) cells touch; the nav map adds the links its moves cross.

Learned data (data/stages.json, as reach.json): per stage name + grid hash: rooms visited, link travel times, links
that failed, death spots and what a death did, enemy threat and kill costs per enemy name, boss danger maps per boss
name (hs_play.BossLearner). Writes are best effort (a read-only folder only loses the learning)."""
import hashlib
import json
import math
import os
import sys

import hodsense as hs

STAGES_FILE = os.path.join(hs.NOTES, "stages.json")
BOSS_BYTE = 0xEC                      # [code] enemy object +236: the stage's boss (ANY_ENEMY_BOSS.md)
BASE_BOSSES = ("fafni", "puppet", "last", "brau", "death", "asyu", "x1dr00")   # (hodlib.customenemies.BASE_GAME_BOSSES)
MAP_W, MAP_H, MAP_MARGIN = 511, 399, 40   # (pause map layout: hodlib.build_package.minimap_image)


def open_cell(c):
    """A cell a body can be in (not solid, not a full wall)."""
    return hs.code_class(c) not in ("solid",) and not hs.is_wall(c)


# ------------------------------------------------------------------------------------------------- the stage
class Stage:
    """Rooms, links, the boss area. rooms: {r: {box (px), cells, cx, cy}}; links: {r: set(r)}."""

    def __init__(self, name, key, rooms, links, boss_area=(), sources=(), entrances=(), hazards=None, marker=None):
        self.name, self.key = name, key
        self.rooms, self.links = rooms, {r: set(v) for r, v in links.items()}
        self.boss_area, self.sources, self.entrances = set(boss_area), list(sources), set(entrances)
        self.hazards = hazards or {}
        self.marker = marker   # (room under the map marker, or None)

    def link(self, a, b):
        self.links.setdefault(a, set()).add(b)
        self.links.setdefault(b, set()).add(a)

    def centre(self, r):
        d = self.rooms.get(r)
        return (d["cx"], d["cy"]) if d else None

    def room_dist(self, a, b):
        ca, cb = self.centre(a), self.centre(b)
        return math.hypot(ca[0] - cb[0], ca[1] - cb[1]) if ca and cb else 1e9

    def hops(self, start):
        """{room: link count} from start over the room links (BFS)."""
        out, q = {start: 0}, [start]
        while q:
            r = q.pop(0)
            for o in sorted(self.links.get(r, ())):
                if o not in out:
                    out[o] = out[r] + 1
                    q.append(o)
        return out

    def lines(self):
        out = ["stage %s: %d rooms, %d links" % (self.name or "?", len(self.rooms),
                                                 sum(len(v) for v in self.links.values()) // 2)]
        if self.boss_area:
            out.append("boss area: rooms %s%s" % (sorted(self.boss_area), (", entrances %s" % sorted(self.entrances))
                                                   if self.entrances else ""))
        else:
            out.append("boss area: not known (no live boss, no stage files): autoplay explores")
        for src, rooms, info in self.sources:
            out.append("  %-9s rooms %s  %s" % (src, sorted(rooms), info))
        return out


def grid_hash(grid):
    return hashlib.sha1(bytes(grid.codes) + bytes(grid.rooms)).hexdigest()[:12]


def rooms_of(grid):
    """{r: {box, cells, cx, cy}} over open cells (the room's open-cell centre), and the touching-room links."""
    acc, links = {}, {}
    w, h = grid.w, grid.h
    for cy in range(h):
        for cx in range(w):
            r = grid.rooms[cy * w + cx]
            if not r:
                continue
            a = acc.setdefault(r, [1e9, 1e9, -1, -1, 0, 0.0, 0.0, 0])
            a[0], a[1], a[2], a[3] = min(a[0], cx), min(a[1], cy), max(a[2], cx), max(a[3], cy)
            a[4] += 1
            if open_cell(grid.codes[cy * w + cx]):
                a[5] += cx
                a[6] += cy
                a[7] += 1
                for dx, dy in ((1, 0), (0, 1)):
                    x2, y2 = cx + dx, cy + dy
                    if x2 < w and y2 < h:
                        o = grid.rooms[y2 * w + x2]
                        if o and o != r and open_cell(grid.codes[y2 * w + x2]):
                            links.setdefault(r, set()).add(o)
                            links.setdefault(o, set()).add(r)
    rooms = {}
    for r, a in acc.items():
        n = a[7] or 1
        cx = (a[5] / n if a[7] else (a[0] + a[2]) / 2.0) * 16 + 8
        cy = (a[6] / n if a[7] else (a[1] + a[3]) / 2.0) * 16 + 8
        rooms[r] = dict(box=(a[0] * 16, a[1] * 16, (a[2] + 1) * 16, (a[3] + 1) * 16), cells=a[4], cx=cx, cy=cy,
                        open=a[7])
    return rooms, links


def hazards_of(grid):
    """{room: [(x, y) px of hazard cells]}."""
    out = {}
    for i, c in enumerate(grid.codes):
        if c and hs.code_class(c) == "hazard":
            cx, cy = i % grid.w, i // grid.w
            out.setdefault(grid.rooms[i], []).append((cx * 16 + 8, cy * 16 + 8))
    return out


def room_at(grid, x, y, reach=3):
    """The room of the cell at px (x, y); when that cell has none, the nearest room within reach cells."""
    cx, cy = int(math.floor(x / 16.0)), int(math.floor(y / 16.0))
    r = grid.room(cx, cy)
    if r:
        return r
    best = None
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            o = grid.room(cx + dx, cy + dy)
            if o and (best is None or abs(dx) + abs(dy) < best[0]):
                best = (abs(dx) + abs(dy), o)
    return best[1] if best else 0


def marker_cell(mx, my, w, h):
    """Map marker px -> level cell (the editor's minimap layout)."""
    sc = min((MAP_W - 2 * MAP_MARGIN) / float(w), (MAP_H - 2 * MAP_MARGIN) / float(h))
    ox, oy = (MAP_W - w * sc) / 2.0, (MAP_H - h * sc) / 2.0
    return int((mx - ox) / sc), int((my - oy) / sc)


# ------------------------------------------------------------------------------------------------- stage files
def gimmick_px(g):
    """(x, y) in pixels of a level JSON's gimmick: its x and y are the stage file's words, extended past 32767 px."""
    hst = _hst()
    px = hst.g_px if hst else int
    return px(int(g["x"])), px(int(g["y"]))


def _hst():
    """hodlib.stage (the one place that knows a placement's words: x_px, y_px, g_px), or None."""
    try:
        sys.path.insert(0, os.path.join(hs.REPO, "tools"))
        from hodlib import stage
        return stage
    except ImportError:
        return None


def stage_files(name, data_dir=None):
    """{enemies: [(name, x, y)], gimmicks: [(name, x, y, params hex)], marker: (x, y) or None, src} of the stage's
    own files, or None. data_dir: a folder holding data/stage (a game copy's game-data or a content package)."""
    if not name:
        return None
    hst = _hst()
    if hst is None:
        return None
    setp = defp = None
    sdef = None
    if data_dir:
        d = os.path.join(data_dir, "data", "stage")
        setp = os.path.join(d, name + "_set.dat")
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else ():
            if fn.endswith("_def.dat"):
                try:
                    for sd in hst.StageDef.parse_all(open(os.path.join(d, fn), "rb").read()):
                        if sd.stage == name:
                            sdef, defp = sd, fn
                except (OSError, ValueError):
                    pass
    else:
        try:
            from hodlib import library
            src = next((s for s in library.stages() if s.key == name), None)
        except Exception:   # (no game data found on this PC)
            src = None
        if src:
            setp, sdef, defp = src.set_normal, src.sdef, "library"
    if not setp or not os.path.exists(setp):
        return None
    try:
        sf = hst.SetFile.parse(open(setp, "rb").read())
    except (OSError, ValueError):
        return None
    return dict(enemies=[(e.name, hst.x_px(e.x), hst.y_px(e.y)) for e in sf.enemies],
                gimmicks=[(g.name, hst.g_px(g.x), hst.g_px(g.y), g.params.hex()) for g in sf.gimmicks],
                marker=(sdef.u28, sdef.u2c) if sdef and (sdef.u28 or sdef.u2c) else None,
                src="%s%s" % (os.path.basename(setp), (" + " + defp) if defp else ""))


def level_files(path):
    """The same dict from a Level Editor level JSON (its places are the stage file's words), plus its boss rooms."""
    hst = _hst()
    if hst is None:
        return None
    try:
        p = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    d = p.get("normal") or {}
    ens = []
    base_of = {"@" + str(c.get("id")): str(c.get("base")) for c in p.get("custom_enemies") or [] if isinstance(c, dict)}
    for e in d.get("enemies") or []:
        try:   # (a placed custom copy "@id" counts as its base: a weak Astarte copy is still Astarte's placement)
            ens.append((base_of.get(str(e.get("name")), str(e.get("name"))),
                        float(hst.x_px(int(e["x"]))), float(hst.y_px(int(e["y"])))))
        except (KeyError, ValueError, TypeError):
            pass
    gms = []
    for g in d.get("gimmicks") or []:
        try:
            gms.append((str(g.get("name")), hst.g_px(int(g["x"])), hst.g_px(int(g["y"])), str(g.get("params") or "")))
        except (KeyError, ValueError, TypeError):
            pass
    rooms = [int(p["boss_room"])] if p.get("boss_room") else []
    more = p.get("boss_rooms_more") or []
    if isinstance(more, str):
        more = [v for v in more.replace(",", " ").split()]
    for v in more:
        try:
            if 1 <= int(v) <= 255 and int(v) not in rooms:
                rooms.append(int(v))
        except ValueError:
            pass
    rows = rows_of_project(p)
    return dict(enemies=ens, gimmicks=gms, marker=None, boss_rooms=rooms, src=os.path.basename(path),
                rule_rows=rows, rules=rules_of(rows))


# ------------------------------------------------------------------------------------------------- boss rules
RULE_KINDS = ("boss", "need")   # (the placements that must be beaten: a "Stage boss" or "Must be beaten"; a tag-only row is a decoy)
RULE_NEAR = 160.0               # (px: a named row matches a live enemy first seen this close to the placement)
RULE_NEAR_ANY = (64.0, 96.0)    # (px x, y: a "*" row (made from scratch, named at install) matches by position only)
RULE_GONE = 5                   # (frames in a row an enemy is missing before it counts as gone: its row freed)
DIFFICULTY = 4036              # (GameData +4036: 0 Normal, 1 Hard [MULTI_BOSS.md, SAVE_NUMBER_KEYED_FIELDS.md])


def layer_of(sn):
    """"normal" / "hard" from the difficulty (OpenHoD: game.scene; else its byte), or None when unreadable."""
    try:
        v = sn.difficulty() if hasattr(sn, "api") else sn.mem.u8(hs.GAME_STATE + DIFFICULTY)
    except Exception:
        return None
    return {0: "normal", 1: "hard"}.get(v)


def _bossrules():
    try:
        sys.path.insert(0, os.path.join(hs.REPO, "tools"))
        from hodlib import bossrules
        return bossrules
    except ImportError:
        return None


def rows_of_project(project):
    br = _bossrules()
    return br.project_rows(project) if br else []


def rules_of(rows, layer=None):
    """[(kind, name, x, y)] in game px (a row's x and y are the stage record's words; y without the solo/co-op
    bits) of the rows that must be beaten, each spot once (a row for Normal and one for Hard at one spot are one).
    layer "normal" / "hard": the difficulty played; a row for the other one is left out (None: every row)."""
    out, seen, hst = [], set(), _hst()
    for r in rows or [] if hst else []:
        if r.get("kind") not in RULE_KINDS or (layer and r.get("layer") and r["layer"] != layer):
            continue
        k = (str(r["name"]).lower(), hst.x_px(r["x"]), hst.y_px(r["y"]))
        if k not in seen:
            seen.add(k)
            out.append((r["kind"], k[0], float(k[1]), float(k[2])))
    return out


def content_root_of(pid):
    """The game copy's content root (<exe folder>/user, where the Mod Loader and the editor install) of a running
    game, or None."""
    try:
        sys.path.insert(0, os.path.join(hs.REPO, "tools"))
        from hodlib import procs
        exe = procs.image_path(pid) if pid else None
    except Exception:   # (unreadable: no rows, the boss byte and stock names still work)
        return None
    d = os.path.join(os.path.dirname(exe), "user") if exe else None
    return d if d and os.path.isdir(d) else None


MARKETPLACE = ("0000000000000000", "58410A7A", "00000002")   # (the installed packages: modloader.marketplace())


def installed_rows(stage, content_root):
    """The installed chapters' and editor installs' boss-rules rows for that stage name (the rows the Mod Loader writes
    to the proxy's boss_rules.txt: hodlib.bossrules.rows_from_content over modloader.marketplace()); rules_of() them."""
    br = _bossrules()
    if not (br and stage and content_root):
        return []
    return br.rows_from_content(os.path.join(content_root, *MARKETPLACE)).get(stage, [])


def installed_rules(stage, content_root, layer=None):
    return rules_of(installed_rows(stage, content_root), layer)


class RuleBosses:
    """Which live enemies are the level's boss-rules placements (boss byte 0 when the enemy's class is an ordinary
    one: a ya_skl or zombi copy made a Stage boss; F6 boss_music 2026-12-07). Decided once per sighting (an enemy's
    object handle and name), where the enemy is first seen (its spawn spot, near the placement); each row matches one
    enemy at most, and the enemies first seen in one frame share the rows nearest first (a decoy of the same name seen
    with the boss doesn't take its row). An enemy gone from a whole frame (dead, unloaded) is forgotten and its row
    freed: a slot the game hands to a new enemy is a new sighting, and a boss that respawns matches its row again."""

    def __init__(self, rules):
        self.rules = list(rules or [])
        self.of = {}        # ((handle, name): row index or None)
        self.used = set()
        self.gone = {}      # ((handle, name): frames in a row it was missing from)

    @staticmethod
    def key(tag, name):
        return (tag, str(name).split(".")[0].lower())

    def see(self, ents, whole=True):
        """ents: [(handle or tag, name, x, y)] of one frame (whole: every live enemy of it, so the ones missing are
        gone). Decides the ones not seen before."""
        if whole and ents:   # (an empty frame is a failed read, not every enemy gone)
            here = {self.key(t, n) for t, n, _, _ in ents}
            for k in list(self.of):
                if k in here:
                    self.gone.pop(k, None)
                elif self.gone.get(k, 0) + 1 >= RULE_GONE:   # (one bad read never demotes a boss that walked away)
                    self.gone.pop(k, None)
                    self.used.discard(self.of.pop(k))
                else:
                    self.gone[k] = self.gone.get(k, 0) + 1
        new, pairs = {}, []
        for tag, name, x, y in ents:
            k = self.key(tag, name)
            if k in self.of or k in new:
                continue
            new[k] = None
            for i, (_, rn, rx, ry) in enumerate(self.rules):
                if i in self.used or (rn != "*" and rn != k[1]):
                    continue
                if rn == "*":
                    if abs(x - rx) <= RULE_NEAR_ANY[0] and abs(y - ry) <= RULE_NEAR_ANY[1]:
                        pairs.append((math.hypot(x - rx, y - ry), k, i))
                elif math.hypot(x - rx, y - ry) <= RULE_NEAR:
                    pairs.append((math.hypot(x - rx, y - ry), k, i))
        for _, k, i in sorted(pairs, key=lambda p: p[0]):
            if new[k] is None and i not in self.used:
                new[k] = i
                self.used.add(i)
        self.of.update(new)

    def is_boss(self, tag, name):
        return self.of.get(self.key(tag, name)) is not None

    def match(self, tag, name, x, y):
        """One enemy alone (see() with one, the others kept): whether it is a boss-rules placement."""
        self.see([(tag, name, x, y)], whole=False)
        return self.is_boss(tag, name)


def as_level_json(files):
    """A minimal level JSON (normal.gimmicks) so hs_nav.walls_from_level / warps_from_level read stage files as-is.
    files has pixels, a level JSON the stage file's words."""
    hst = _hst()
    word = hst.g_word if hst else int
    return {"normal": {"gimmicks": [{"name": n, "x": word(int(x)), "y": word(int(y)), "params": p}
                                    for n, x, y, p in files["gimmicks"]]}}


# ------------------------------------------------------------------------------------------------- boss area
def boss_evidence(grid, files=None, live=(), links=None):
    """-> (area set, [(source, rooms, info)], entrances set, marker room). live: [(name, x, y)] of boss-byte enemies."""
    srcs, area, marker_room = [], set(), None
    if live:
        rs = {room_at(grid, x, y - 1) for _, x, y in live} - {0}
        if rs:
            srcs.append(("live", rs, "boss byte +0xEC = 1: %s" % ", ".join(sorted({n for n, _, _ in live}))))
    if files and files.get("boss_rooms"):
        srcs.append(("level", set(files["boss_rooms"]), "the level's boss_room"))
    if files:
        pl = [(n, x, y) for n, x, y in files["enemies"] if n.lower() in BASE_BOSSES]
        rs = {room_at(grid, x, y - 1) for _, x, y in pl} - {0}
        if rs:
            srcs.append(("placement", rs, "placed %s (%s)" % (", ".join(sorted({n for n, _, _ in pl})), files["src"])))
        if files.get("rules"):   # (the level's boss-rules placements: every room one of them is in joins the area)
            rs = {room_at(grid, x, y - 1) for _, _, x, y in files["rules"]} - {0}
            if rs:
                srcs.append(("rules", rs, "boss rules: %s" % ", ".join(
                    sorted({"%s %s" % (k, n) for k, n, _, _ in files["rules"]}))))
        if files.get("marker"):
            cx, cy = marker_cell(files["marker"][0], files["marker"][1], grid.w, grid.h)
            marker_room = room_at(grid, cx * 16 + 8, cy * 16 + 8)
            if marker_room:
                srcs.append(("marker", {marker_room}, "pause-map marker (%d, %d) -> cell (%d, %d)" % (
                    files["marker"][0], files["marker"][1], cx, cy)))
    for src, rs, _ in srcs:   # (best source first: live > level > placement > rules > marker; each is the whole area)
        area = set(rs)
        break
    if area and files:
        # (a marker room touching the area is the same fight: Chapter 1's tower, placement 4, marker 5)
        for src, rs, _ in srcs:
            if src == "rules":   # (each must-be-beaten placement's room is boss area, near the live boss or not)
                area |= rs
            elif src in ("placement", "marker") and links and any(r in area or area & links.get(r, set()) for r in rs):
                area |= rs
    ent = set()
    if files and area:
        drs = {room_at(grid, x, y) for n, x, y, _ in files["gimmicks"] if n.lstrip("+") == "bossDoor"} - {0}
        for r in drs:
            if r in area or (links and area & links.get(r, set())):
                ent.add(r)
        if ent:
            srcs.append(("doors", ent, "bossDoor gimmicks"))
    return area, srcs, ent, marker_room


def build(grid, name="", files=None, live=()):
    rooms, links = rooms_of(grid)
    area, srcs, ent, mroom = boss_evidence(grid, files, live, links)
    return Stage(name, "%s#%s" % (name or "?", grid_hash(grid)), rooms, links, area | ent, srcs, ent,
                 hazards_of(grid), mroom)


def is_boss(sn, e):
    """Whether enemy e of a frame has the game's boss byte set (OpenHoD: stage.enemies' boss)."""
    return e.get("boss") is True if hasattr(sn, "api") else sn.mem.u8(e["obj"] + BOSS_BYTE) == 1


def live_bosses(sn):
    """[(name, x, y)] of live enemies with the boss byte set."""
    out = []
    for e in sn.entities():
        if e["kind"] == "E" and is_boss(sn, e) and hs.fin(e["x"], e["y"]):
            out.append((e["name"], e["x"], e["y"]))
    return out


def stage_name(sn):
    try:
        if hasattr(sn, "api"):   # (OpenHoD: stage.manager + stage.list)
            return sn.stage_name()
        import hs_menu
        mg = sn.mem.u32(hs_menu.STAGE_MGR)
        i = sn.mem.u32(mg + 0x0C) if hs.is_ptr(mg) else None
        rows = hs_menu.stage_rows(sn.mem)
        return rows[i][0] if i is not None and 0 <= i < len(rows) else ""
    except Exception:   # (unreadable: the name only picks the files and the cache key)
        return ""


# ------------------------------------------------------------------------------------------------- learned cache
class Memory:
    """data/stages.json: {"stages": {key: {...}}, "enemies": {name: {...}}, "bosses": {name: {...}}}."""

    def __init__(self, path=STAGES_FILE):
        self.path = path
        try:
            self.d = json.load(open(path, encoding="utf-8")) if path else {}
        except (OSError, ValueError):
            self.d = {}
        self.read = json.dumps(self.d)   # (as it was in the file: save() writes this run's changes only)
        for k in ("stages", "enemies", "bosses"):
            self.d.setdefault(k, {})

    def stage(self, key):
        s = self.d["stages"].setdefault(key, {})
        for k, v in (("visited", []), ("travel", {}), ("blocked", []), ("deaths", []), ("death_kind", ""),
                     ("boss_area", []), ("runs", 0), ("clears", 0)):
            s.setdefault(k, v)
        return s

    def enemy(self, name):
        e = self.d["enemies"].setdefault(name, {})
        for k, v in (("contact", []), ("dealt", []), ("kills", 0), ("kill_s", [])):
            e.setdefault(k, v)
        return e

    def boss(self, name):
        b = self.d["bosses"].setdefault(name, {})
        for k, v in (("bins", {}), ("ticks", 0), ("hits", []), ("fights", 0), ("won", 0), ("fight_s", [])):
            b.setdefault(k, v)
        return b

    def save(self):
        if not self.path:
            return False
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            now = json.dumps(self.d)
            hs.hs_slots.save_changes(self.path, json.loads(self.read), json.loads(now), indent=1, sort_keys=True)
            self.read = now
            return True
        except OSError:
            return False


def keep(lst, v, n=20):
    """Append v to a learned list, keeping the last n."""
    lst.append(v)
    del lst[:-n]
    return lst


def avg(lst, default):
    vals = [v for v in lst if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)]
    return sum(vals) / len(vals) if vals else default


# ------------------------------------------------------------------------------------------------- selftest
def synth_grid(layout, rooms_of_cols=None):
    """A Grid from ASCII rows ('#' solid, '.' open, '^' hazard) with room ids from rooms_of_cols(cx, cy)."""
    h, w = len(layout), len(layout[0])
    codes, rms = bytearray(w * h), bytearray(w * h)
    for cy, row in enumerate(layout):
        for cx, ch in enumerate(row):
            codes[cy * w + cx] = {"#": 0x03, ".": 0x00, "^": 0x04, "=": 0x01}[ch]
            rms[cy * w + cx] = rooms_of_cols(cx, cy) if rooms_of_cols else 1
    return hs.Grid(w, h, codes, rms, "synth")


def selftest():
    def ok(name, cond):
        print(("  ok   " if cond else "  FAIL ") + name)
        if not cond:
            raise SystemExit("hs_stage selftest failed: " + name)
    print("hs_stage selftest")
    # three rooms side by side (cols 0-9, 10-19, 20-29), a wall closing 2|3 except one opening; spikes in room 3
    rows = ["#" * 30] + ["#" + "." * 28 + "#" for _ in range(6)] + ["#" * 30]
    rows = [list(r) for r in rows]
    for cy in range(1, 7):
        rows[cy][20] = "#" if cy < 5 else "."    # (an opening low down)
    rows[6][25] = "^"
    rows = ["".join(r) for r in rows]
    g = synth_grid(rows, lambda cx, cy: 1 + cx // 10)
    st = build(g, "stage99_00")
    ok("three rooms with boxes", sorted(st.rooms) == [1, 2, 3] and st.rooms[2]["box"] == (160, 0, 320, 128))
    ok("links from touching open cells", st.links[1] == {2} and st.links[2] == {1, 3})
    ok("hazard cell in room 3", st.hazards.get(3) == [(25 * 16 + 8, 6 * 16 + 8)])
    ok("no evidence: no boss area", not st.boss_area and "explores" in " ".join(st.lines()))
    # evidence: placement + marker + door; live wins over placement
    files = dict(enemies=[("zombi", 40, 100), ("fafni", 400, 112)], gimmicks=[("+bossDoor", 300, 100, "")],
                 marker=None, src="t")
    st = build(g, "s", files)
    ok("placement -> room 3, door room 2 is the entrance",
       st.boss_area == {2, 3} and st.entrances == {2} and [s[0] for s in st.sources] == ["placement", "doors"])
    st = build(g, "s", files, live=[("gergoth", 40, 100)])
    ok("live boss byte wins (room 1)", 1 in st.boss_area and st.sources[0][0] == "live")
    # marker on a real-sized map: the cell maps back into the room
    w, h = 270, 152
    sc = min(431.0 / w, 319.0 / h)
    mx, my = (511 - w * sc) / 2 + 100.5 * sc, (399 - h * sc) / 2 + 20.5 * sc
    ok("marker px -> cell", marker_cell(mx, my, w, h) == (100, 20))
    lv = dict(enemies=[], gimmicks=[], marker=None, boss_rooms=[2], src="lv")
    ok("level boss_room", build(g, "s", lv).boss_area == {2})
    # boss rules: the must-be-beaten rows are bosses (game px: record x / 2, y without the solo/co-op bits)
    rr = rules_of([{"kind": "boss", "x": 800, "y": 0x4000 | 100, "name": "ya_skl"},
                   {"kind": "boss", "x": 800, "y": 0x4000 | 100, "name": "ya_skl", "layer": "hard"},
                   {"kind": "tag", "x": 100, "y": 100, "name": "zombi"},
                   {"kind": "need", "x": 140, "y": 100, "name": "*"}])
    ok("rules_of: boss + need rows once each, tag-only decoy left out, game px",
       rr == [("boss", "ya_skl", 400.0, 100.0), ("need", "*", 70.0, 100.0)])
    lv = dict(enemies=[], gimmicks=[], marker=None, src="lv", rules=rr)
    st = build(g, "s", lv)
    ok("rules -> boss area rooms 1 and 3 (each must-be-beaten room)",
       st.boss_area == {1, 3} and st.sources[0][0] == "rules")
    st = build(g, "s", lv, live=[("gergoth", 200, 100)])
    ok("live boss byte (room 2) and the rules rooms together", st.boss_area == {1, 2, 3})
    st = build(g, "s", dict(lv, enemies=[("fafni", 400, 112)], rules=[("need", "zombi", 40.0, 100.0)]))
    ok("a placed stock boss (room 3) keeps its room; a must-be-beaten zombi's room 1 joins it",
       st.boss_area == {1, 3} and st.sources[0][0] == "placement")
    st = build(g, "s", dict(lv, boss_rooms=[2], rules=[("need", "zombi", 40.0, 100.0)]))
    ok("the level's boss_room 2 keeps first place; the rules room joins", st.boss_area == {1, 2})
    lr = [{"kind": "boss", "x": 800, "y": 100, "name": "ya_skl", "layer": "normal"},
          {"kind": "boss", "x": 200, "y": 100, "name": "ya_skl", "layer": "hard"},
          {"kind": "need", "x": 140, "y": 100, "name": "zombi"}]
    ok("layer: Normal play leaves Hard's rows out, rows for both stay; no layer known: all",
       [r[2] for r in rules_of(lr, "normal")] == [400.0, 70.0] and [r[2] for r in rules_of(lr, "hard")] == [100.0, 70.0]
       and len(rules_of(lr)) == 3)
    rb2 = RuleBosses([("boss", "ya_skl", 400.0, 100.0)])
    rb2.see([("E1", "ya_skl", 500.0, 100.0), ("E2", "ya_skl", 405.0, 100.0)])
    ok("one frame: the nearer ya_skl takes the row, the lower tag seen with it does not",
       rb2.is_boss("E2", "ya_skl") and not rb2.is_boss("E1", "ya_skl"))
    rb2.see([])   # (a failed read: nothing forgotten)
    for _ in range(RULE_GONE - 1):
        rb2.see([("E1", "ya_skl", 500.0, 100.0)])   # (the boss E2 missing for fewer frames than RULE_GONE: still a boss)
    ok("a boss missing from a few frames (bad reads) stays the boss", rb2.is_boss("E2", "ya_skl"))
    rb2.see([("E1", "ya_skl", 500.0, 100.0)])   # (the boss E2 died: gone for RULE_GONE frames)
    rb2.see([("E1", "ya_skl", 500.0, 100.0), ("E2", "ya_skl", 900.0, 100.0)])
    ok("the boss gone: its slot taken by a ya_skl far away is no boss (a new sighting); a known decoy stays no boss",
       not rb2.is_boss("E2", "ya_skl") and not rb2.is_boss("E1", "ya_skl"))
    rb2.see([("E3", "ya_skl", 402.0, 100.0), ("E2", "ya_skl", 900.0, 100.0)])
    ok("a boss that respawns (new slot) at its placement matches the freed row again", rb2.is_boss("E3", "ya_skl"))
    rb2.see([("E2", "ya_skl", 900.0, 100.0)])
    rb2.see([("E3", "zombi", 40.0, 100.0), ("E2", "ya_skl", 900.0, 100.0)])
    ok("an ordinary enemy in the dead boss's old slot is no boss", not rb2.is_boss("E3", "zombi"))
    ok("a '*' row: a body fallen 90 px below still matches; 70 px aside does not",
       RuleBosses([("need", "*", 70.0, 100.0)]).match("E1", "x", 70.0, 190.0) and
       not RuleBosses([("need", "*", 70.0, 100.0)]).match("E1", "x", 140.0, 100.0))
    rb = RuleBosses(rr)
    ok("a ya_skl first seen near its row is a boss", rb.match("E5", "ya_skl", 420, 100) and rb.match("E5", "ya_skl", 900, 40))
    ok("a second ya_skl is not (the row is taken); a far one neither",
       not rb.match("E6", "ya_skl", 400, 100) and not RuleBosses(rr).match("E7", "ya_skl", 900, 100))
    ok("a '*' row matches by position only, near", RuleBosses(rr).match("E8", "anything", 80, 100) and
       not RuleBosses(rr).match("E9", "anything", 200, 100))
    ok("a tag taken over by another kind is a new sighting", not rb.match("E5", "zombi", 420, 100))
    import types
    real = globals()["_bossrules"]
    seen = []
    globals()["_bossrules"] = lambda: types.SimpleNamespace(
        rows_from_content=lambda d: seen.append(os.path.basename(d)) or {"stage20_00": [{"kind": "boss", "x": 800, "y": 100, "name": "ya_skl"}]})
    import tempfile
    root = tempfile.mkdtemp()
    try:
        ok("installed rules: the content root's package folder, by stage name",
           installed_rules("stage20_00", root) == [("boss", "ya_skl", 400.0, 100.0)] and seen == ["00000002"]
           and installed_rules("stage21_00", root) == [] and installed_rules("stage20_00", None) == [])
    finally:
        globals()["_bossrules"] = real
        os.rmdir(root)
    # memory round trip
    import tempfile
    p = os.path.join(tempfile.mkdtemp(), "stages.json")
    m = Memory(p)
    keep(m.stage("k")["deaths"], [1, 2])
    keep(m.enemy("zombi")["contact"], 12.0)
    ok("memory saves and loads", m.save() and Memory(p).enemy("zombi")["contact"] == [12.0] and
       Memory(p).stage("k")["deaths"] == [[1, 2]])
    ok("keep trims", keep(list(range(30)), 30, n=5) == [26, 27, 28, 29, 30])
    # the base game's own files (when this PC has them): every base stage's boss area holds its boss placement
    try:
        sys.path.insert(0, os.path.join(hs.REPO, "tools"))
        from hodlib import library, stage as hst
        srcs = [s for s in library.stages() if s.package == 0 and os.path.exists(s.hit)]
    except Exception:
        srcs = []
    checked = 0
    for s in srcs:
        hh = hst.Hit2.parse(open(s.hit, "rb").read())
        flat = [c for row in hh.cells for c in row]
        gg = hs.Grid(hh.width, hh.height, bytearray(c & 0xFF for c in flat), bytearray(c >> 8 for c in flat), s.key)
        f = stage_files(s.key)
        if not f:
            continue
        st = build(gg, s.key, f)
        pl = next((x for x in st.sources if x[0] == "placement"), None)
        mk = next((x for x in st.sources if x[0] == "marker"), None)
        ok("%s: boss area %s holds the placement %s and the marker room %s" % (
            s.key, sorted(st.boss_area), sorted(pl[1]) if pl else "-", sorted(mk[1]) if mk else "-"),
           pl is not None and pl[1] <= st.boss_area and (mk is None or mk[1] <= st.boss_area))
        checked += 1
    print("  (base stages checked from this PC's game files: %d)" % checked)
    import tempfile
    lv = os.path.join(tempfile.gettempdir(), "hs_stage_selftest_level.json")
    json.dump({"boss_room": 3, "custom_enemies": [{"id": "wasyu", "base": "asyu", "attack": 1}],
               "normal": {"enemies": [{"name": "@wasyu", "x": 4800, "y": 735}, {"name": "zombi", "x": 1120, "y": 735}]}},
              open(lv, "w", encoding="utf-8"))
    lf = level_files(lv)
    os.remove(lv)
    ok("level JSON: a placed custom copy '@wasyu' counts as its base asyu", lf and lf["enemies"][0][0] == "asyu" and
       lf["enemies"][1][0] == "zombi" and lf["boss_rooms"] == [3])
    json.dump({"normal": {"enemies": [{"name": "ya_skl", "x": 800, "y": 100, "boss": True},
                                      {"name": "zombi", "x": 300, "y": 100, "boss_tag": True}]}},
              open(lv, "w", encoding="utf-8"))
    lf = level_files(lv)
    os.remove(lv)
    ok("level JSON: its 'Stage boss' placement is a rule, its tag-only decoy is not",
       lf and lf["rules"] == [("boss", "ya_skl", 400.0, 100.0)])
    w = _hst()
    far = dict(name="zombi", x=w.x_word(33232, 1), y=w.y_word(33119, 0x4000))
    with open(lv, "w", encoding="utf-8") as f:
        json.dump(dict(normal=dict(enemies=[far], gimmicks=[dict(name="candle", x=w.g_word(33056), y=w.g_word(-32), params="")])), f)
    lf = level_files(lv)
    os.remove(lv)
    ok("level JSON of a big level: places past 32767 px, a gimmick above the level",
       lf and lf["enemies"] == [("zombi", 33232.0, 33119.0)] and lf["gimmicks"] == [("candle", 33056, -32, "")]
       and rules_of([dict(far, kind="boss")]) == [("boss", "zombi", 33232.0, 33119.0)])
    print("hs_stage selftest: all ok")
