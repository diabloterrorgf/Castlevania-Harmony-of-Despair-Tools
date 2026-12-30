"""Game-sense's autoplay over the OpenHoD game API (T-sense-openhod-api; game API 19, OPENHOD_GAME_API.md §4.5).

`PlayReads` is the part of hs_api.ApiSense that hs_play, hs_nav, hs_ride and hs_stage ask instead of guest memory: the
whole frame in one drain point, the collision objects, the gimmicks, the stage's name and difficulty. Each method gives
the shape its memory twin gives; "obj" is an opaque key (the API's `key` or the handle), never an address to read.
"""
import math

PLAY_API = 19            # (the game API version with these reads)
GAP_API = 24             # (entity.anims, sound.banks, the Puppet Master's and the Nova Skeleton's words)

# The state words of a boss (stage.enemies `words`) -> hs_play.BOSS_EXTRA_READS' labels (Menace).
MENACE_WORDS = (("intro", "intro_done"), ("step", "intro_step"), ("state", "state"), ("tx", "target_x"),
                ("ty", "target_y"), ("deft", "default_target"), ("floor", "on_floor"), ("ledge", "on_ledge"),
                ("pick", "mode"))


def solid_box(kind, p):
    """hs_nav.solids_of's box from the API's kind and p (a circle's centre comes first here), or None."""
    n = {1: 4, 2: 3, 3: 8}.get(kind)
    if not n or not p or len(p) < n or any(v is None for v in p[:n]):
        return None
    f = [float(v) for v in p[:n]]
    if kind == 1:
        b = (min(f[0], f[2]), min(f[1], f[3]), max(f[0], f[2]), max(f[1], f[3]))
    elif kind == 2:
        b = (f[0] - f[2], f[1] - f[2], f[0] + f[2], f[1] + f[2])
    else:
        b = (min(f[::2]), min(f[1::2]), max(f[::2]), max(f[1::2]))
    return b if all(math.isfinite(v) and abs(v) < 1e6 for v in b) else None


def _int(v, default=0):
    return default if v is None else int(v)


def _next(r, at):
    """Where a paged read goes on (None: that was the last page). It always moves forward, or the read would never end."""
    n = (r or {}).get("next")
    if n is not None and n <= (at or 0):
        raise RuntimeError("a paged read stands still at %s" % n)
    return n


class PlayReads:
    """Mixed into hs_api.ApiSense: uses its batch(), _one() and _client()."""

    def api_newest(self):
        """The newest game API version this build serves (asked once; 0 when it could not be read)."""
        if not self.__dict__.get("_newest"):
            self._newest = int(((self._one("game.version", None) or {}).get("game_api") or [0, 0])[1] or 0)
        return self._newest

    def need(self, api, what):
        from hs_api import ApiGap
        if self.api_newest() < api:
            raise ApiGap("%s needs game API %d (this build serves %d)" % (what, api, self.api_newest()))

    def need_play(self, what):
        self.need(PLAY_API, what)

    def paged(self, name, key, args=None):
        """Every row of a read that pages with from / next ([] outside a stage). Raises when the game refuses
        the read twice: an empty list would look like "the stage has none"."""
        self.need_play(name)
        out, at = [], None
        while True:
            r = self._need18(name, dict(args or {}, **({} if at is None else {"from": at})) or None)
            if not r:
                return out
            out += r.get(key) or []
            at = _next(r, at)
            if at is None:
                return out

    def banks(self):
        """hs_sound.banks' shape through sound.banks: {"sb", "wb": the names} + {"sb_cap", "wb_cap": the lists' sizes}.
        Raises when a list can't be read: an empty list would look like "no bank is loaded"."""
        self.need(GAP_API, "read banks")
        out = {}
        for k, kind in (("sb", "sound"), ("wb", "wave")):
            out[k], at = [], None
            while True:
                r = self._need18("sound.banks", dict({"kind": kind}, **({} if at is None else {"from": at})))
                if not r or r.get("capacity") is None:
                    raise RuntimeError("sound.banks: the game's %s bank list can't be read now" % kind)
                out[k] += [b.get("name") or "" for b in r.get("banks") or []]
                out[k + "_cap"] = r["capacity"]
                at = _next(r, at)
                if at is None:
                    break
        return out

    def enemy_shown(self, h, page=None):
        """(stage.enemies' row of enemy h with its words, entity.anims' answer, the page the row was on), both of one
        drain point when the row is still on `page` (the last call's); (None, None, None) when it is gone. Raises
        when either read fails or the animations are not whole."""
        self.need(GAP_API, "read dlc")
        at = page
        while True:
            ask = None if at is None else {"from": at}
            en, an = self.batch([("stage.enemies", ask), ("entity.anims", {"h": h})])
            if en is None:
                if self._need18("stage.enemies", ask) is None:   # (it raises for anything but "outside a stage")
                    return None, None, None
                raise RuntimeError("stage.enemies gave no answer")
            row = next((e for e in en.get("enemies") or [] if e.get("h") == h), None)
            if row:
                if not an or an.get("complete") is False:
                    raise RuntimeError("entity.anims of %s: %s" % (h, "not whole (the answer was full)" if an else "no answer"))
                return row, an, at
            if page is not None:   # (the table moved: from the start again)
                at = page = None
                continue
            at = _next(en, at)
            if at is None:
                return None, None, None

    # -- the frame
    def read_play(self):
        """ApiSense._read's tuple from one drain point: stage.players, stage.enemies and stage.manager in one line and
        stage.records in another, sent together (the older reads took three drains, so three frames)."""
        from hs_api import slot_of
        (pl, en, mgr), (rec,) = self.batches([[("stage.players", None), ("stage.enemies", None), ("stage.manager", None)],
                                              [("stage.records", None)]])
        rows, at = list((en or {}).get("enemies") or []), _next(en, None)
        while at is not None:   # (a stage with more enemies than one line holds: the rest a frame later)
            en = self.batch([("stage.enemies", {"from": at})])[0] or {}
            rows += en.get("enemies") or []
            at = _next(en, at)
        # record + uuid: read when an enemy is first seen, not each frame. Kept with the record's name, which both follow
        # from: a handle alone comes back in the next stage (the game's handle table starts over) for another enemy.
        ids = self.__dict__.setdefault("_ids", {})
        if any(ids.get(e.get("h"), (0, 0, 0))[2] != e.get("kind_name") for e in rows):
            for e in self.paged("stage.enemies", "enemies", {"ids": True}):
                ids[e.get("h")] = (e.get("record"), e.get("uuid"), e.get("kind_name"))
            for e in rows:
                if ids.get(e.get("h"), (0, 0, 0))[2] != e.get("kind_name"):   # (gone between the two reads)
                    ids[e.get("h")] = (None, None, e.get("kind_name"))
        pl = pl or []
        return ([(slot_of(p.get("number")) or 0, p.get("h")) for p in pl], [e.get("h") for e in rows],
                list(pl) + rows + [rec], mgr)

    def player_row(self, slot):
        """stage.players' row of one player, read now (cm.players' slot number); None when not there."""
        from hs_api import slot_of
        self.need_play("stage.players")
        return next((p for p in self._one("stage.players", None) or [] if slot_of(p.get("number")) == slot), None)

    def last_player(self, slot):
        """{handle, x, pos_y (the position, not the feet), held} of one player as the last frame() had it, or None."""
        p = self.__dict__.get("_players", {}).get(slot)
        if not p or p.get("x") is None or p.get("y") is None:
            return None
        return dict(handle=p["handle"], x=float(p["x"]), pos_y=float(p["y"]), held=bool(p.get("held")))

    # -- the stage
    def feature_data(self):
        """The folder with the engine kinds' files this start loaded (mods.loaded), or None."""
        self.need_play("mods.loaded's feature_data")
        return (self._one("mods.loaded", None) or {}).get("feature_data")

    def difficulty(self):
        """0 Normal, 1 Hard; None when unreadable."""
        self.need_play("the difficulty (game.scene)")
        return (self._one("game.scene", None) or {}).get("difficulty")

    def stage_rows(self):
        """hs_menu.stage_rows: [(name, chapter)] of the stage list in list order (stage.list)."""
        return [(r.get("stage") or "?", _int(r.get("chapter"))) for r in self._one("stage.list", None) or []]

    def stage_name(self):
        """The running stage's name ("" when unreadable), as hs_stage.stage_name gives it."""
        i = (self._one("stage.manager", None) or {}).get("stage_index")
        rows = self.stage_rows()
        return rows[i][0] if i is not None and 0 <= i < len(rows) else ""

    # -- collision objects
    def solids(self):
        """hs_nav.solids_of's rows through stage.solids."""
        out = []
        for s in self.paged("stage.solids", "solids"):
            fl = _int(s.get("flags"))
            out.append(dict(obj=s.get("key"), id=_int(s.get("id")), flags=fl, on=not fl & 0xC0000000, floor=bool(fl & 1),
                            solid=bool(fl & 2), oneway=bool(fl & 1) and not fl & 2, kind=_int(s.get("kind")),
                            box=solid_box(s.get("kind"), s.get("p")), area=_int(s.get("area")),
                            water=bool(fl & 8) and not fl & 3))
        return out

    def solid_now(self, key):
        """The current box of one collision object (hs_ride.box_of), or None when it is gone."""
        return next((s["box"] for s in self.solids() if s["obj"] == key), None)

    # -- gimmicks
    def gimmicks(self, *kinds):
        return [g for g in self.paged("stage.gimmicks", "gimmicks") if not kinds or g.get("kind") in kinds]

    def warps(self):
        """hs_nav.live_warps' rows."""
        out = []
        for g in self.gimmicks("warp_mirror"):
            a, b = ([_int(v) for v in (g.get(k) or (0, 0))] for k in ("a", "b"))
            out.append(dict(i=len(out), a=(float(a[0]), float(a[1])), b=(float(b[0]), float(b[1])),
                            mode=_int(g.get("mode")), tag="", obj=g.get("h"), state=_int(g.get("state")),
                            end=_int(g.get("player_end")), warping=_int(g.get("warping")), src="live"))
        return out

    def walls(self):
        """hs_nav.live_walls' rows (breakable walls, then hidden ones, as there)."""
        out = []
        for g in self.gimmicks("break_wall"):
            x, y, w, h = (_int(g.get(k)) for k in ("x", "y", "w_px", "h_px"))
            out.append(dict(kind="break", spot=(x, y), box=(float(x), float(y), float(x + w), float(y + h)),
                            state=_int(g.get("state")), hits=_int(g.get("hits")), broken=bool(g.get("broken")),
                            obj=g.get("h")))
        for g in self.gimmicks("erase_wall"):
            st = _int(g.get("state"))
            out.append(dict(kind="hidden", spot=(_int(g.get("x")), _int(g.get("y"))), state=st, broken=st >= 2,
                            trigger=bool(g.get("triggered")), obj=g.get("h")))
        return out

    def maidens(self):
        """The iron maidens that can hurt: [dict(obj, x, y, box or None, state, holds (u32 handle or 0), fired)]."""
        from hs_api import handle_u32
        out = []
        for g in self.gimmicks("iron_maiden"):
            if g.get("trap") is not True or g.get("x") is None or g.get("y") is None:
                continue
            b = g.get("box") or []
            out.append(dict(obj=g.get("h"), x=float(g["x"]), y=float(g["y"]), state=_int(g.get("state")),
                            box=tuple(float(v) for v in b) if len(b) == 4 and None not in b else None,
                            holds=handle_u32(g.get("holds")) or 0, fired=bool(g.get("fired"))))
        return out


def boss_words(e):
    """(ai, extra) of an ApiSense enemy row as hs_play.snap_of keeps them: ai (state, mode) or None, extra Menace's
    labelled words or None. ai only for the bosses whose words have a mode: autoplay learns attacks from the pair, and
    the Puppet Master's and the Nova Skeleton's words (API 24) are for `read dlc`."""
    w = e.get("words")
    if not w:
        return None, None
    ai = (_int(w.get("state")), _int(w.get("mode"))) if "mode" in w else None
    return ai, {k: w.get(n) for k, n in MENACE_WORDS} if "intro_step" in w else None
