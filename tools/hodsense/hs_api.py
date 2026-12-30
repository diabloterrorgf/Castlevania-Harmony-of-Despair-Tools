"""Game-sense over the OpenHoD game API (T-sense-openhod-api part 2, OPENHOD_GAME_API.md §7).

On an OpenHoD copy started with setup.api_access, `ApiSense` stands where `hodsense.Sense(m)` stands on the older PC build: the
same entities / records / frame shapes, plus the parts hs_scene.state, hs_save.snapshot and hs_hits read, all through
API reads (openhodapi.Client) and never the game's memory. The older PC build keeps the memory route unchanged.

`sn.mem` and `sn.m` are stand-ins that raise ApiGap on any use: a Game-sense path not moved onto the API yet fails
with the read it tried, instead of opening the process. The gaps the API has no read for yet are listed in GAPS.

Handles: the API's "p:<idx>:<gen>" / "e:..." / "a:..." text <-> Game-sense's u32 handle (gen << 16 | idx).
"""
import math
import os
import sys
import threading
import time

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TOOLS not in sys.path:   # (hodlib: a command on a second instance (inst_hs) starts without the tools folder)
    sys.path.insert(0, TOOLS)
import ctrlmem as cm
import hs_api_play
import hs_gone

NAN = float("nan")
BOOK_STATES = {3: "closed", 4: "opening", 5: "open", 6: "closing"}   # (hs_menu.BOOK_STATES)
GAPS = ("raw guest reads (read mem, sn.mem / sn.m): never routed, by design", "save mastery, the chat wheel and the Create Team form on a build before API 22",
        "the live shape table (grid(): a level's own collision shapes, codes 0x10-0x1F, come from the mod's kind file: hs_shapes.apply_api)",
        "the scene tree (CLI only; its root is a guess)",
        "ctrl fields with no name in player.get (CTRL_FIELDS, RAW_CTRL; other raw offsets)",
        "ctrl fields added in game API 31 (motion, next, gravity, ma_*, body velocity, equipment, attack_kind...) or 33 (motion_anim, "
        "sound_queue), the Harpy's and LastBomb's words and the shots' speed, name and words (33) on an older build")


# Guest addresses a kit's `read mem` names that the game API serves by name: address -> ApiSense method (u32 value).
MEM_BY_NAME = {0x8291CB84: "voice_jp"}   # (the voice-language flag, kVoiceJp: game API 31's sound.cues voice_jp)


class ApiGap(RuntimeError):
    """A read Game-sense makes that the OpenHoD API has no read for yet (OpenHoD runs never read game memory)."""


class _NoMem:
    """sn.mem / sn.m on the API route: any use is an ApiGap naming it."""

    def __init__(self, what, sense):
        self._what, self.api_sense = what, sense

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        raise ApiGap("%s.%s: a raw guest-memory read; an OpenHoD run reads only through the game API (no API read for "
                     "this yet: T-sense-openhod-api)" % (self._what, name))


def handle_u32(text):
    """"p:5:3" -> 0x00030005 (gen << 16 | idx); None for null/bad."""
    try:
        _, i, g = str(text).split(":")
        return (int(g) & 0xFFFF) << 16 | (int(i) & 0xFFFF)
    except (ValueError, TypeError):
        return None


def handle_text(u, letter="e"):
    """The API's text of a u32 handle (handle_u32 back): 0x00030005 -> "e:5:3"."""
    return "%s:%d:%d" % (letter, u & 0xFFFF, u >> 16)


def slot_of(number):
    """The key (1 up) of a player number (None for no number): ctrlmem's rule, so both read routes agree."""
    return cm.slot_of(number)


def _char_number(c):
    """Whether c is a character the save API reads: an official one or a seat 1-16, or a mod character's run id (0x120 up)."""
    return 1 <= c <= 16 or c >= 0x120


def _num(v):
    return NAN if v is None else float(v)


def _ok(r):
    return r.get("ok") if isinstance(r, dict) and "ok" in r else None


def shape_box(kind, p):
    """hodsense.read_shape on the API's {kind, p[8]}: (kind, x0, y0, x1, y1, pts) or None."""
    # (only the floats the kind uses must be there, as read_shape reads them: the API nulls a non-finite or huge float,
    # and a rect's or circle's unused tail may hold anything)
    used = {1: (0, 1, 2, 3), 2: (0, 2, 3), 3: tuple(range(8))}.get(kind)
    if not used or not p or len(p) < 8 or any(p[i] is None for i in used):
        return None
    f = [float(v) if v is not None else NAN for v in p]
    if kind == 1:
        ax, ay, bx, by = f[:4]
        pts = [(ax, ay), (bx, by)]
        box = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
    elif kind == 2:
        r, cx, cy = f[0], f[2], f[3]
        if not r > 0:
            return None
        pts = [(cx, cy, r)]
        box = (cx - r, cy - r, cx + r, cy + r)
    elif kind == 3:
        pts = [(f[2 * i], f[2 * i + 1]) for i in range(4)]
        box = (min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts))
    else:
        return None
    if not all(math.isfinite(v) for v in box) or box[2] - box[0] > 4096 or box[3] - box[1] > 4096:
        return None
    return (kind,) + box + (pts,)


def feet(row):
    """The feet y (ctrlmem.feet_y) of a player.get / stage.players row: its position y and its body box "hurt"."""
    import ctrlmem
    hb = row.get("hurt")
    return ctrlmem.feet_y(row.get("y"), hb[3] if hb and len(hb) == 4 else None)


SIDES = {"attack": 0x80000000, "probe": 0x40000000, "body": 0}
PLAYER_FIELDS = ["x", "y", "state", "facing_left", "hp", "hp_max", "mp", "hit_lock", "hurt", "hurt_kind"]
ENEMY_FIELDS = ["x", "y", "vx", "vy", "facing", "hp", "hp_max", "dead", "dying", "kind_name", "net_id",
                "pending_damage"]
# `read ctrl` / `watch ctrl` fields (ctrlmem.FIELDS names) the game API serves: name -> (player.get's key, how). The
# fork's player.get answers x, y, centre_x/y, state, prev_state, facing_left (a bool), hp, hp_max, mp, hit_lock,
# invulnerable, hurt [x0, y0, x1, y1] and hurt_kind (api_reads.cpp PlayerFields; any other name is dropped silently),
# at ctrlmem's offsets (state = ctrl+572, y = entity+0x8D8, the box = entity+0x980..0x98C), and since game API 31 the
# keys of CTRL_FIELDS_31, "equipment" and RAW_CTRL's. "number" comes from the players list. Any other field (local:
# the list's "local" is a bool, not ctrlmem's 1 / 2; sound_queue; a raw spec at an offset with no name) has no API
# read: an ApiGap names it.
CTRL_FIELDS = {"x": ("x", None), "y": ("y", None), "state": ("state", None), "prev": ("prev_state", None),
               "facing": ("facing_left", "int"), "hurt_kind": ("hurt_kind", None), "hp": ("hp", None),
               "mp": ("mp", None), "hit_lock": ("hit_lock", None), "box_l": ("hurt", 0), "box_t": ("hurt", 1),
               "box_r": ("hurt", 2), "box_b": ("hurt", 3), "number": ("number", "players")}
# Fields player.get serves since game API 31 (api_reads.cpp PlayerFields, at ctrlmem's offsets): name -> player.get key.
CTRL_FIELDS_31 = {"next": "next_state", "motion": "motion", "gravity": "gravity", "ma_on": "ma_on",
                  "ma_state": "ma_state", "ma_art": "ma_art", "ma_cost": "ma_cost", "vx": "vx", "vy": "vy",
                  "body_ax": "body_ax", "body_g": "body_g"}
# Raw base+offset specs (ctrlmem.parse_field) kits read that player.get serves by name: (base, offset) -> (key, how).
RAW_CTRL = {("ctrl", 608): ("attack_kind", None), ("ctrl", 604): ("attack_request", None),
            ("ctrl", 612): ("attack_phase", None), ("ctrl", 596): ("can_act", None),
            ("entity", 0x1DC): ("attack_attrs", None),   # (a wrong name: motion 45's animation in the motion table at +0x74)
            ("entity", 0xA64): ("guard_slot", None),
            ("entity", 0xA80): ("guardian_out", "int")}   # (guardian_object: player.get gives only whether one is out)
CTRL_API = 31
# Fields player.get serves since game API 33: motion_anim (no ctrlmem name: the animation the motion running shows, entity +0x74 + 8 *
# motion) and sound_queue (hs_audio.sound_queue's list).
CTRL_FIELDS_33 = ("motion_anim", "sound_queue")
FOES_API = 33   # (the Harpy's, LastBomb's and Menace's words, a shot's speed, name and words)
EQUIP_SLOTS = 15   # (player.get's "equipment": the loadout's item id per slot, slots 0-14)
for _f, _a in CTRL_FIELDS_31.items():
    CTRL_FIELDS[_f] = (_a, None)
CTRL_FIELDS["equip0"] = ("equipment", "slot0")
CTRL_FIELDS.update({_f: (_f, None) for _f in CTRL_FIELDS_33})
CTRL_FIELDS["hp_max"] = ("hp_max", None)   # (served since API 1; no ctrlmem name: OpenHoD kits only)
CTRL_FIELDS["mp_max"] = ("mp_max", None)
FRAME_MS = 1000.0 / 60   # (a game frame: watch ctrl's every_ms -> snapshot frames)


def ctrl_field(f):
    """A `read ctrl` field (a ctrlmem name or a raw base+offset[:type] spec) -> (player.get key, how), or None when the
    API has no read for it. A raw spec at a named field's offset reads that field; equip+4n reads slot n of
    player.get's "equipment". Other raw specs stay gaps: the API serves fields by name only."""
    if f in CTRL_FIELDS:
        return CTRL_FIELDS[f]
    try:
        _, (b, o, _t) = cm.parse_field(f)
    except SystemExit:
        return None
    if b == "equip" and o % 4 == 0 and 0 <= o // 4 < EQUIP_SLOTS:
        return ("equipment", "slot%d" % (o // 4))
    if (b, o) in RAW_CTRL:
        return RAW_CTRL[(b, o)]
    for name, (fb, fo, _ft, _src) in cm.FIELDS.items():
        if (fb, fo) == (b, o) and name in CTRL_FIELDS:
            return CTRL_FIELDS[name]
    return None


def ctrl_needs_31(fields):
    """Whether any of `fields` reads a player.get key added in game API 31."""
    new = set(CTRL_FIELDS_31.values()) | {"equipment"} | {a for a, h in RAW_CTRL.values() if a != "guardian_out"}
    return any((ctrl_field(f) or ("",))[0] in new for f in fields)


def ctrl_api_of(fields):
    """The game API version `fields` need (0: any)."""
    if any((ctrl_field(f) or ("",))[0] in CTRL_FIELDS_33 for f in fields):
        return FOES_API
    return CTRL_API if ctrl_needs_31(fields) else 0


def ctrl_api_fields(fields):
    """ctrlmem field names (or raw specs, ctrl_field) -> the player.get keys to ask for (each once, in order; ["state"]
    when none: whether the player is there); ApiGap for a field the API has no read for, before anything is asked."""
    out = []
    for f in fields:
        got = ctrl_field(f)
        if got is None:
            raise ApiGap("ctrl field %r: no game API read for it yet (the API serves %s, equip+4n, and a raw spec at "
                         "one of their offsets)" % (f, ", ".join(sorted(CTRL_FIELDS))))
        a, how = got
        if how != "players" and a not in out:
            out.append(a)
    return out or ["state"]


def ctrl_values(fields, got, number=None):
    """player.get's answer (and the players list's number) -> Runner.ctrl's {field: value}, in ctrlmem's forms
    (facing 1 / 0); None where the API gave none (a non-finite float, no hurt box, no such equipment slot)."""
    out = {}
    for f in fields:
        a, how = ctrl_field(f)
        v = number if how == "players" else (got or {}).get(a)
        if isinstance(how, int):
            v = v[how] if isinstance(v, list) and len(v) == 4 else None
        elif isinstance(how, str) and how.startswith("slot"):
            n = int(how[4:])
            v = v[n] if isinstance(v, list) and n < len(v) else None
        elif how == "int" and v is not None:
            v = int(bool(v))
        out[f] = v
    return out


class ApiSense(hs_api_play.PlayReads):
    """hodsense.Sense's shapes through the OpenHoD API. client: an openhodapi.Client; opener: a callable that makes a
    new one (a closed pipe is reopened once per read)."""

    def __init__(self, client, opener=None):
        self.api, self.opener = client, opener
        self.mem = _NoMem("sn.mem", self)
        self.m = _NoMem("sn.m", self)

    def close(self):
        """Lets go of the pipe: closed when no other sense of this process uses it (pool_client)."""
        pool_release(self.api)

    # -- plumbing
    def _client(self):
        if getattr(self.api, "closed", False) and self.opener:
            self.api = self.opener()
        return self.api

    def batch(self, calls):
        """[(name, args)] at one drain point -> [ok value or None] (an error item is None)."""
        return self.batches([calls])[0]

    def batches(self, groups):
        """Several batch() calls sent together, each answered in a line of its own (normally at the same drain point)."""
        from hodlib import openhodapi as oa

        def ask(c):
            return c.batches(groups) if len(groups) > 1 else [c.batch(groups[0])]
        try:
            try:
                rs = ask(self._client())
            except oa.Closed:
                if not self.opener:
                    raise
                self.api = self.opener()
                rs = ask(self.api)
        except oa.ApiError as e:   # (a whole batch refused: "too long" = its one reply line passed the 64 KiB cap)
            raise RuntimeError("hs_api: the batch %s was refused (%s)" % ([n for g in groups for n, _ in g], e)) from e
        return [[_ok(r) for r in g] for g in rs]

    def table(self):
        raise ApiGap("Sense.table(): the entity table's objects (no raw table on the API: objects() reads them by name)")

    # -- game API 31: the cue slots, the voice language, the objects that are neither players nor enemies
    def _paged31(self, name, key, args=None):
        """(cues, objects) Every row of a game API 31 read that pages with from / next, and its last page's other keys."""
        self.need(CTRL_API, name)
        rows, at, last = [], None, {}
        while True:
            r = self._need18(name, dict(args or {}, **({} if at is None else {"from": at})) or None)
            if not r:
                return rows, last
            rows += r.get(key) or []
            last = r
            at = hs_api_play._next(r, at)
            if at is None:
                return rows, last

    def cues(self, name=None):
        """hs_sound.cues' shape through sound.cues: {gen, last, active, slots, hits}; None when the table is not there
        yet. Names are the raw fields (an old tail may stay): matched as a prefix, the longest name first."""
        names = sorted([name] if isinstance(name, str) else list(name or []), key=len, reverse=True)
        rows, r = self._paged31("sound.cues", "slots")
        gen, n = r.get("counter"), r.get("count")
        if gen is None or not n:
            return None
        last, active, hits = None, [], []
        for s in rows:
            nm, state, sg = s.get("name") or "", int(s.get("state") or 0), s.get("start")
            if not nm:
                continue
            if sg == gen:
                last = nm
            if state:
                active.append(nm)
            hit = next((x for x in names if nm.startswith(x)), None)
            if hit is not None:
                hits.append([sg, state, hit])
        return {"gen": gen, "last": last, "active": sorted(active), "slots": n, "hits": sorted(hits)}

    def voice_jp(self):
        """The voice-language flag (guest 0x8291CB84: 1 = Japanese voices) through sound.cues' voice_jp; None unread."""
        v = self._paged31("sound.cues", "slots")[1].get("voice_jp")
        return None if v is None else int(bool(v))

    def objects(self, type_word=None):
        """stage.objects: the entity table's objects that are neither players nor enemies, [{h (u32), kind, type_word,
        vtable, owner (u32 or None), x, y, module, module_vtable}] (x, y, owner only for type word 0x30000; module only
        for the shot wrapper; game API 33: vx, vy for type word 0x30000, name and words {state, timer} for the shots the API
        names: Brauner's and the Harpy's)."""
        rows = self._paged31("stage.objects", "objects", None if type_word is None else {"type_word": type_word})[0]
        return [dict(o, h=handle_u32(o.get("h")), owner=handle_u32(o.get("owner"))) for o in rows]

    # -- hs_scene.state's reads
    def scene_parts(self, grid=None):
        """The raw half of hs_scene.state: (dict with every key state() fills before its kind rule, unreadable)."""
        from hodlib import openhodapi as oa
        s = dict(t=time.time(), presence=0, where="title", book=None, page=None, msgbox=False, mgr_state=None,
                 stage_index=None, elapsed=None, limit=None, result=None, players=0, room=None, px=None, py=None,
                 zoom=None)
        try:
            scene, mgr, cam, pl = self.batch([("game.scene", None), ("stage.manager", None), ("camera.get", None),
                                              ("players", None)])
        except (oa.Closed, ConnectionError, TimeoutError, OSError):
            s["where"] = "UNREADABLE (game gone?)"
            return s, True
        if not scene:
            s["where"] = "UNREADABLE (game gone?)"
            return s, True
        from hs_menu import PRESENCE_NAMES
        pres = scene.get("presence")
        s["presence"] = 0 if pres is None else int(pres)
        s["where"] = PRESENCE_NAMES.get(s["presence"], "?%d" % s["presence"])
        mb = scene.get("msgbox")
        s["msgbox"] = mb is not None and int(mb) == -2
        bk = scene.get("book")
        if bk:
            st = bk.get("state")
            s["book"] = None if st is None else BOOK_STATES.get(int(st), "?%d" % int(st))
            s["page"] = bk.get("page_type")
        if mgr and mgr.get("state") is not None:
            s.update(mgr_state=mgr.get("state"), stage_index=mgr.get("stage_index"), result=mgr.get("result"),
                     elapsed=mgr.get("elapsed"), penalty=mgr.get("penalty"), limit=mgr.get("limit"))
        z = (cam or {}).get("zoom")
        s["zoom"] = float(z) if z is not None and math.isfinite(float(z)) else None
        pl = {slot_of(p.get("number")): p.get("h") for p in (pl or []) if slot_of(p.get("number"))}
        s["players"] = len(pl)
        if pl:
            g = self.batch([("player.get", {"h": pl[min(pl)], "fields": ["x", "y", "hurt"]})])[0] or {}
            x, y = g.get("x"), feet(g)
            if x is not None and math.isfinite(x) and math.isfinite(y):
                s["px"], s["py"] = float(x), float(y)
                if grid:
                    r = self.batch([("stage.room_at", {"x": s["px"], "y": s["py"] - 1})])[0]
                    s["room"] = r.get("room") if r else None
        return s, False

    # -- hs_save.snapshot
    def save_snapshot(self, chars=None):
        cs = list(chars or range(1, 17))
        calls = [("save.gold", None), ("save.characters", None), ("save.inventory", None)] + \
            [("save.equipment", {"character": c}) for c in cs if _char_number(c)]
        r = self.batch(calls)
        if r[2] is None:
            raise SystemExit("FAIL save: the save model is not readable through the OpenHoD API (save.inventory)")
        ch = r[1] or {}
        out = dict(gold=r[0] or 0, char=ch.get("local_character") or 0, selected=ch.get("selected_character") or 0,
                   equipped={}, owned={})
        # (API 22: save.mastery without an item. Not answered, as by an older build, or null words: no "mastery" key, so
        # hs_run.mastery says None, never 0)
        ms = [c for c in cs if 1 <= c <= 16]
        try:
            words = self.batch([("save.mastery", {"character": c}) for c in ms]) if ms else []
        except RuntimeError:   # (the whole batch refused)
            words = [None]
        if all(isinstance(p, list) and len(p) == 50 and None not in p for p in words):
            out["mastery"] = {c: [int(v) for v in p] for c, p in zip(ms, words) if any(p) or chars}
        for c, ids in zip([c for c in cs if _char_number(c)], r[3:]):
            ids = [int(v or 0) for v in (ids or [0] * 15)]
            if any(ids) or chars:
                out["equipped"][c] = ids
        for i, b in enumerate(r[2]):
            if b:
                out["owned"][i] = (int(b) >> 4, int(b) & 15)
        return out

    # -- identities by UUID (game API 6; T-recomp-fork-uuid-api): an older build answers None ("unknown function")
    def _one(self, name, args):
        from hodlib import openhodapi as oa
        try:
            return self.batch([(name, args)])[0]
        except (oa.ApiError, RuntimeError):
            return None

    def lookup(self, kind, uuid):
        """A UUID's engine index this run (kind enemy/item/chapter/character/package/clone_class); None: unknown or
        not installed."""
        return self._one("ids.lookup", {"kind": kind, "uuid": uuid})

    def uuid_of(self, kind, index):
        """The UUID of an engine index this run, or None."""
        return self._one("ids.uuid", {"kind": kind, "index": int(index)})

    def kills(self, enemy):
        """An enemy's defeated count by UUID text (installed or dormant) or record index; None when unreadable."""
        return self._one("save.kills", {"enemy": enemy})

    def bestiary(self):
        """Every Monster Compendium entry by UUID ([{uuid, record, name, kills, seen, hard, first_kill_time,
        dormant}]); [] when unreadable."""
        return self._one("save.bestiary", None) or []

    def mastery(self, character, item):
        """A character's mastery points of one item (game API 5 save.mastery; extension ids too); None: unreadable."""
        return self._one("save.mastery", {"character": int(character), "item": int(item)})

    def cleared(self, chapter=None, difficulty=None):
        """Chapters' cleared bytes (game API 16 save.cleared; difficulty 0 Normal, 1 Hard): chapter and difficulty: the
        byte; chapter only: [normal, hard]; difficulty only: chapters 1-32; neither: 32 [normal, hard] pairs. None:
        unreadable, or a build before API 16."""
        a = {k: int(v) for k, v in (("chapter", chapter), ("difficulty", difficulty)) if v is not None}
        return self._one("save.cleared", a or None)

    # -- the map, the items in the stage and the chests (game API 18, T-sense-fork-field-items)
    def _need18(self, name, args=None):
        """The read's answer; None outside a stage. An ApiGap on a build whose game API has no such read."""
        from hodlib import openhodapi as oa
        v = self._one(name, args)
        if v is None:
            try:
                newest = ((self.batch([("game.version", None)])[0] or {}).get("game_api") or [0, 0])[1]
            except (oa.ApiError, RuntimeError):
                newest = 0
            if newest < 18:
                raise ApiGap("%s needs game API 18 (this build serves %s)" % (name, newest))
            try:   # (why: outside a stage is no answer; any other refusal is not "nothing there")
                return self._client().call(name, args or {})
            except oa.ApiError as e:
                if e.error != "no stage":
                    raise RuntimeError("%s: %s" % (name, e)) from e
        return v

    def grid(self):
        """hodsense.Grid of the stage's map through stage.cells (the overlay's codes applied), or None outside a stage."""
        import hodsense as hs
        codes, rooms, y, w, h = bytearray(), bytearray(), 0, 0, 0
        while y is not None:
            g = self._need18("stage.cells", {"y": y})
            if not g:
                return None
            w, h = g["w"], g["h"]
            for v, n in zip(g["runs"][::2], g["runs"][1::2]):
                codes += bytes([v & 0xFF]) * n
                rooms += bytes([v >> 8]) * n
            y = g.get("next")
        return hs.Grid(w, h, codes, rooms, "game API") if w and len(codes) == w * h else None

    def char_id(self):
        """The local character (save.characters), a mod character's run id too; 0 when unreadable."""
        return int((self._one("save.characters", None) or {}).get("local_character") or 0)

    @staticmethod
    def item_text(item, uuid=None, typ=None, index=None):
        """An item's name: the game's for a stock id; kind#index and the UUID for a mod's."""
        import hs_save
        if item is None:
            return "?"
        if item <= 8330:
            return hs_save.item_name(item)
        kind = hs_save.KINDS.get(typ, "item")
        return "%s (%s)" % ("%s#%s" % (kind, index) if index is not None else "mod item 0x%X" % item, uuid or "no UUID")

    def drops(self):
        """hs_status.drops' rows through items.field_items (+ uuid, h); [] outside a stage."""
        import hs_status
        out = []
        for d in self._need18("items.field_items") or []:
            u, typ, gid = handle_u32(d.get("h")), d.get("type"), d.get("item")
            kind = hs_status.ITEM_TYPES.get(typ, "type %s" % typ)
            name = kind if typ in (1, 2) else self.item_text(gid, d.get("uuid"), typ, d.get("index"))
            out.append(dict(tag="D%d" % ((u or 0) & 0xFFFF), handle=u, obj=None, h=d.get("h"), id=gid, uuid=d.get("uuid"),
                            type=typ, kind=kind, name=name, armed=int(bool(d.get("armed"))),
                            done=int(bool(d.get("done"))), x=_num(d.get("x")), y=_num(d.get("y"))))
        return out

    def chests(self):
        """hs_act.chests' rows through items.chests (+ gave: {item, uuid, to, seq} or None); [] outside a stage."""
        out = []
        for c in self._need18("items.chests") or []:
            u = handle_u32(c.get("h"))
            out.append(dict(tag="C%d" % ((u or 0) & 0xFFFF), handle=u, obj=None, h=c.get("h"),
                            state=-1 if c.get("state") is None else c["state"], x=_num(c.get("x")), y=_num(c.get("y")),
                            style=-1 if c.get("style") is None else c["style"], opened=int(bool(c.get("opened"))),
                            opener=handle_u32(c.get("opener")) or 0, shown=int(bool(c.get("shown"))), pools=None,
                            gave=c.get("gave")))
        return out

    def gives(self, since=0):
        """(newest number, [{seq, from, chest, to, item, uuid, instant}]): what the game gave (items.gives)."""
        g = self._need18("items.gives", {"since": int(since)}) or {}
        return g.get("seq") or 0, g.get("gives") or []

    def give_from(self, act, h, since, seconds):
        """The first give of thing h (handle text) to act's player numbered above since, waited for; or None."""
        t0, me = act.now(), self.player_handle(act.player)
        want = handle_u32(h)
        while me:
            for g in self.gives(since)[1]:   # (by number: the thing is gone by now, its kind letter may differ)
                if handle_u32(g.get("from")) == want and handle_u32(g.get("to")) == handle_u32(me[0]):
                    return g
            if act.now() - t0 >= seconds:
                return None
            act.sleep(0.05)
        return None

    # -- read ctrl / watch ctrl (hs_run.Runner.ctrl, Runner._watch): player.get, never memory
    def player_handle(self, slot, fresh=False):
        """(API handle "p:<idx>:<gen>", player number) of player `slot` (slot_of's key: 1 up, online 9 up) from the
        players list, kept until a read with it fails (fresh: look it up again); None when that player is not there."""
        hs_ = self.__dict__.setdefault("_handles", {})
        if fresh or slot not in hs_:
            pl = self.batch([("players", None)])[0] or []
            p = next((p for p in pl if p.get("h") and slot_of(p.get("number")) == slot), None)
            if p is None:
                hs_.pop(slot, None)
                return None
            hs_[slot] = (p["h"], p.get("number"))
        return hs_[slot]

    def local_slot(self):
        """The slot (cm.players' key) of the player this game drives itself, or None (not in a stage)."""
        for p in self.batch([("players", None)])[0] or []:
            if p.get("local") and slot_of(p.get("number")):
                return slot_of(p["number"])
        return None

    def ctrl(self, fields, slot):
        """Runner.ctrl on OpenHoD: {field: value} of player `slot` through player.get (CTRL_FIELDS), or None when that
        player is not there. A field with no API read raises ApiGap before anything is asked."""
        want = ctrl_api_fields(fields)
        if ctrl_api_of(fields):
            self.need(ctrl_api_of(fields), "read ctrl %s" % ", ".join(map(str, fields)))
        for fresh in (False, True):   # (a kept handle the game made again: looked up once more)
            hn = self.player_handle(slot, fresh)
            if hn is None:
                return None
            g = self.batch([("player.get", {"h": hn[0], "fields": want})])[0]
            if g is not None:
                return ctrl_values(fields, g, hn[1])
        return None

    def watch_ctrl(self, slot, fields, seconds, every_ms=FRAME_MS, clock=time.time):
        """watch ctrl on OpenHoD, frame-locked: one snapshot of player.get that the game sends at its drain point every
        round(every_ms / 16.7) frames (at least 1: every game frame for every_ms 16) for `seconds` s
        (OPENHOD_GAME_API.md §3.2). [{field: value, "frame": the game frame, "t": s since the start}]; [] when the
        player is not there or nothing came. A field with no API read raises ApiGap first."""
        want = ctrl_api_fields(fields)
        if ctrl_api_of(fields):
            self.need(ctrl_api_of(fields), "read ctrl %s" % ", ".join(map(str, fields)))
        hn = self.player_handle(slot, True)
        if hn is None:
            return []
        c = self._client()
        sid = c.snapshot([("player.get", {"h": hn[0], "fields": want})], every=max(1, int(round(every_ms / FRAME_MS))))
        out, t0 = [], clock()
        try:
            while not getattr(c, "closed", False):
                left = seconds - (clock() - t0)
                if left <= 0:
                    break
                s = c.next_snapshot(sid, timeout=min(1.0, max(0.05, left)))
                g = ((s or {}).get("data") or {}).get("player.get") or {}
                if "ok" not in g:   # (no line in time, or this frame's read failed: the next frame may answer)
                    continue
                d = ctrl_values(fields, g["ok"], hn[1])
                d.update(frame=s.get("frame"), t=round(clock() - t0, 3))
                out.append(d)
        finally:
            if not getattr(c, "closed", False):
                try:
                    c.unsnapshot(sid)
                except Exception:  # noqa: BLE001  (the game may be gone: the samples read so far stand)
                    pass
        return out

    def watch_foes(self, names=None, seconds=3.0, every_ms=FRAME_MS, clock=time.time):
        """watch foes: the enemies and the named shots of every game frame (or every round(every_ms / 16.7) frames) for
        `seconds` s, from one snapshot the game sends at its drain point (game API 33), so each row is one moment between
        two updates. names: the game names' beginnings ("harpy", "brau": Brauner and his shots, "lastbomb"; any case; None: all,
        an enemy the game gives no name, such as the mummy, with name None).
        [{"frame", "t": s since the start, "clock": the stage's elapsed s, "foes": [{h, name, shot, x, y, vx, vy, hp, dead, words}],
        "cut": there were more than one answer page holds}]; h: the handle's text; words: the API's (None for an enemy
        without any), hp and dead None for a shot. A frame whose read failed has no row: check the number of rows, too."""
        self.need(FOES_API, "watch foes")
        want = [n.lower() for n in ([names] if isinstance(names, str) else names or [])]
        c = self._client()
        sid = c.snapshot([("stage.enemies", None), ("stage.objects", {"type_word": 0x30000}), ("stage.manager", None)],
                         every=max(1, int(round(every_ms / FRAME_MS))))
        out, t0 = [], clock()
        try:
            while not getattr(c, "closed", False):
                left = seconds - (clock() - t0)
                if left <= 0:
                    break
                s = c.next_snapshot(sid, timeout=min(1.0, max(0.05, left)))
                d = (s or {}).get("data") or {}
                en, ob, mgr = (_ok(d.get(k)) for k in ("stage.enemies", "stage.objects", "stage.manager"))
                if en is None or ob is None:   # (no line in time, or this frame's read failed: the next frame may answer)
                    continue
                rows = [(r.get("kind_name") or r.get("name"), False, r) for r in en.get("enemies") or []] + \
                       [(r.get("name"), True, r) for r in ob.get("objects") or []]
                foes = [dict({k: r.get(k) for k in ("h", "x", "y", "vx", "vy", "hp", "dead", "words")}, name=n, shot=shot)
                        for n, shot, r in rows if (n or not shot) and   # (a collider without a name is no named shot)
                        (not want or any((n or "").lower().startswith(w) for w in want))]
                out.append({"frame": s.get("frame"), "t": round(clock() - t0, 3), "clock": (mgr or {}).get("elapsed"),
                            "foes": foes, "cut": en.get("next") is not None or ob.get("next") is not None})
        finally:
            if not getattr(c, "closed", False):
                try:
                    c.unsnapshot(sid)
                except Exception:  # noqa: BLE001  (the game may be gone: the samples read so far stand)
                    pass
        return out

    # -- hodsense.Sense: entities, records, frame
    def _read(self, everything=False):
        if everything:
            raise ApiGap("Sense.entities(everything=True): entities other than players and enemies")
        if self.api_newest() >= hs_api_play.PLAY_API:
            return self.read_play()
        pl, en, mgr = self.batch([("players", None), ("enemies", {"max": 64}), ("stage.manager", None)])   # (64: the read's cap)
        pls = [(slot_of(p.get("number")) or 0, p.get("h")) for p in (pl or [])]
        ens = [e.get("h") for e in (en or [])]
        self._ids = {e.get("h"): (e.get("record"), e.get("uuid")) for e in (en or [])}   # (API 6: record + uuid)
        calls = [("player.get", {"h": h, "fields": PLAYER_FIELDS}) for _, h in pls] + \
                [("entity.get", {"h": h, "fields": ENEMY_FIELDS}) for h in ens]
        got = self.batch(calls) if calls else []
        # (stage.records alone: a batch's reply is one pipe line, and the records may fill most of it by themselves;
        # a frame later than the entities at most, joined on handles as the memory route's records are)
        got.append(self.batch([("stage.records", None)])[0])
        return pls, ens, got, mgr

    def _entities(self, pls, ens, got):
        out = []
        self._players = {slot: dict(g, handle=handle_u32(h)) for (slot, h), g in zip(pls, got[:len(pls)]) if g}
        for (slot, h), g in zip(pls, got[:len(pls)]):
            if g is None:
                continue
            u = handle_u32(h)
            x, y = _num(g.get("x")), _num(g.get("y"))
            ent = dict(tag="P%d" % slot if slot else "P?%X" % ((u or 0) & 0xFFFF), kind="P", handle=u, obj=None,
                       slot=slot, name="player%d" % slot, x=x, y=feet(g), pos_y=y, face=-1 if g.get("facing_left") else 1,
                       hp=_num(g.get("hp")), hpmax=NAN, state=-1 if g.get("state") is None else int(g["state"]),
                       x_body=_num(g.get("body_x")), ctrl=None, body=None, dead=0, boxes=[],
                       mp=_num(g.get("mp")), lock=int(g.get("hit_lock") or 0), hurt_kind=int(g.get("hurt_kind") or 0),
                       mpmax=_num(g.get("mp_max")), char=g.get("character"), held=bool(g.get("held")),
                       local=g.get("local"))
            hb = g.get("hurt")
            if hb and len(hb) == 4 and all(v is not None for v in hb) and math.isfinite(x) and math.isfinite(y):
                ent["default_hurt"] = (x + hb[0], y + hb[1], x + hb[2], y + hb[3])
            out.append(ent)
        for h, g in zip(ens, got[len(pls):len(pls) + len(ens)]):
            if g is None:
                continue
            u = handle_u32(h)
            fa = g.get("facing")
            net = g.get("net_id")
            out.append(dict(tag="E%d" % ((u or 0) & 0xFFFF), kind="E", handle=u, obj=None, slot=0,
                            name=g.get("kind_name") or "?", x=_num(g.get("x")), y=_num(g.get("y")),
                            vx=_num(g.get("vx")), vy=_num(g.get("vy")), face=1 if fa is not None and fa > 0 else -1,
                            hp=_num(g.get("hp")), hpmax=_num(g.get("hp_max")), state=-1,
                            dead=int(bool(g.get("dead"))) | int(bool(g.get("dying"))) << 1, boxes=[],
                            pending=_num(g.get("pending_damage")), boss=g.get("boss"), words=g.get("words"),
                            net=None if net is None else int(net).to_bytes(2, "big"),
                            record=g.get("record", getattr(self, "_ids", {}).get(h, (None, None))[0]),
                            uuid=g.get("uuid", getattr(self, "_ids", {}).get(h, (None, None))[1])))
        return out

    _told_truncated = False

    @classmethod
    def _records(cls, rec):
        from hodsense import role_of
        if (rec or {}).get("truncated") and not cls._told_truncated:   # (the reply stopped at the line size: said once)
            cls._told_truncated = True
            print("hs_api: stage.records was cut at the pipe's line size (%d records); later cuts not repeated"
                  % len(rec.get("records") or []))
        out = []
        for r in (rec or {}).get("records") or []:
            sh = shape_box(r.get("kind"), r.get("p"))
            if not sh or r.get("flags") is None:
                continue
            # (src_kind: the source handle's letter, "p" player, "e" enemy, "a" any other object, e.g. a projectile)
            out.append(dict(list=r.get("list"), side=SIDES.get(r.get("role"), 0), flags=r["flags"], area=r.get("area"),
                            src_kind=str(r.get("source") or "")[:1],
                            src=handle_u32(r.get("source")) or 0, owner=handle_u32(r.get("owner")) or 0,
                            owner_type=r.get("owner_type"), role=role_of(r["flags"]), shape=sh[0], box=sh[1:5],
                            pts=sh[5]))
        return out

    def entities(self, everything=False):
        pls, ens, got, _ = self._read(everything)
        return self._entities(pls, ens, got)

    def records(self, tries=3):
        """Every collision record of the frame (stage.records, read under the collision lock: no best-of-N)."""
        return self._records(self.batch([("stage.records", None)])[0])

    records_once = records

    def frame(self, everything=False, tries=3):
        pls, ens, got, mgr = self._read(everything)
        ents = self._entities(pls, ens, got)
        recs = self._records(got[-1])
        byh = {e["handle"]: e for e in ents}
        for r in recs:
            e = byh.get(r["owner"]) or byh.get(r["src"])
            r["who"] = e["tag"] if e else "-"
            if e:
                e["boxes"].append(r)
        el = (mgr or {}).get("elapsed")
        return dict(t=time.time(), entities=ents, records=recs, gt=NAN if el is None else float(el))


# One pipe per game for the whole process: the game serves 4 clients (api_pipe.h kMaxClients), and a play with its hook
# commands, a with_hs command, a background burst and the runner would be more. {access file: [client, users, launch id]}
_POOL, _POOL_LOCK = {}, threading.Lock()


def pool_client(access_file, client="hodsense", timeout=10.0):
    """This process's Client of the game an access file names (pool_release gives it back). A new one when the last is
    closed or the file is another launch's."""
    from hodlib import openhodapi as oa
    key = os.path.normcase(os.path.abspath(access_file))
    was = _POOL.get(key)
    if was and getattr(was[0], "closed", False):   # (the pipe closed: a crashing game's process ends a moment later)
        hs_gone.settle()
    hs_gone.poll()
    with _POOL_LOCK:
        try:
            launch = oa.read_access(access_file).get("launch_id")
        except (OSError, ValueError, KeyError) as e:
            raise ConnectionError("no game API access file %s (%s): the game did not start, or has ended"
                                  % (access_file, e)) from e
        ent = _POOL.get(key)
        if not ent or ent[2] != launch or getattr(ent[0], "closed", False):
            ent = _POOL[key] = [oa.Client.from_access(access_file, client=client, timeout=timeout), 0, launch]
        ent[1] += 1
        return ent[0]


def pool_release(c):
    with _POOL_LOCK:
        key = next((k for k, e in _POOL.items() if e[0] is c), None)
        if key is not None:
            _POOL[key][1] -= 1
            if _POOL[key][1] > 0:
                return
            del _POOL[key]
    if hasattr(c, "close"):
        c.close()


def open_sense(access_file, client="hodsense", timeout=10.0, cls=None):
    """An ApiSense on the game an access file (setup.api_access) names; reopened from the file when the pipe closes."""

    def opener():
        return pool_client(access_file, client, timeout)
    return (cls or ApiSense)(opener(), opener)
