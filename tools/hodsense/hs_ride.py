"""hodsense ride (T-sense-nav-gimmicks G2): moving floors and lifts as nav moves.

A mover is a collision object (hs_nav.solids_of) whose box goes back and forth between two ends. `sample_movers` finds
them live by watching the objects for a few seconds. `RideMap` (an hs_nav.NavMap) adds a "ride" move for each mover
end: from a stand spot where a move lands on the floor while it stands at that end (planned on a copy of the map
with the floor stamped there), to each spot a move from the floor's other end reaches. `RideNav` (mixed into an
hs_nav.Nav) drives it: wait until the floor is at the boarding end, take the boarding move, stand still while it
carries the player, take the move off when it reaches the other end.

[guess, checked by kits/gimmick_gamecheck.json] a floor's box top is where the player stands; floors carry the
player standing on them; back-and-forth floors turn at their ends without a long stop.
Selftest: hodsense.py --selftest ride (RideSim: hs_nav.SimGame with moving floors in its memory and physics)."""
import math
import time

import hodsense as hs
import hs_nav
import hs_stage

END_TOL = 6.0        # px: a floor this close to an end is "at" it
BOARD_RANGE = 160.0  # px: stand spots this close to a floor's end are tried as boarding spots
TIME_BOARD = True    # time a boarding jump or fall so it lands as the floor reaches its end (False: the old way, for
#                      the selftest's control run)


def box_of(mem, obj):
    """The current box of one collision object (type 1 box, 2 circle, 3 quad), or None."""
    shp = mem.u32(obj + 8)
    if not hs.is_ptr(shp):
        return None
    kind = mem.u32(shp + 4)
    if kind == 1:
        xa, ya, xb, yb = (mem.f32(shp + k) for k in (8, 12, 16, 20))
        b = (min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb))
    elif kind == 2:
        cx, cy, r = (mem.f32(shp + k) for k in (8, 12, 16))
        b = (cx - r, cy - r, cx + r, cy + r)
    elif kind == 3:
        xs = [mem.f32(shp + k) for k in (8, 16, 24, 32)]
        ys = [mem.f32(shp + k + 4) for k in (8, 16, 24, 32)]
        b = (min(xs), min(ys), max(xs), max(ys))
    else:
        return None
    return b if all(hs.fin(v) for v in b) else None


def top_of(b):
    """(centre x, top y) of a box."""
    return ((b[0] + b[2]) / 2.0, b[1])


def movers_from_tracks(tracks, min_range=16.0):
    """tracks: {obj: (solid dict, [(t, box)])} -> [mover dict]: objects whose box top moved at least min_range px,
    their two ends (the extremes along the axis it moved most on), its speed (median px/s of the moving samples) and
    its size. A floor seen only partway between its ends gives the ends it was seen at [guess: enough samples
    (several seconds) catch both ends of the shipped ones: Chapter 1 #58 takes 2.6 s each way]."""
    out = []
    for obj, (s, tr) in tracks.items():
        if len(tr) < 3 or not s.get("floor"):
            continue
        tops = [(t, top_of(b), b) for t, b in tr]
        xs, ys = [p[0] for _, p, _ in tops], [p[1] for _, p, _ in tops]
        rx, ry = max(xs) - min(xs), max(ys) - min(ys)
        if max(rx, ry) < min_range:
            continue
        ax = 0 if rx >= ry else 1
        lo = min(tops, key=lambda q: q[1][ax])
        hi = max(tops, key=lambda q: q[1][ax])
        sp = sorted(math.hypot(b[1][0] - a[1][0], b[1][1] - a[1][1]) / (b[0] - a[0])
                    for a, b in zip(tops, tops[1:]) if b[0] > a[0] and (b[1][0] != a[1][0] or b[1][1] != a[1][1]))
        speed = sp[len(sp) // 2] if sp else 30.0
        w, h = tr[-1][1][2] - tr[-1][1][0], tr[-1][1][3] - tr[-1][1][1]
        out.append(dict(i=len(out), obj=obj, id=s.get("id"), solid=bool(s.get("solid")), floor=True,
                        a=lo[1], b=hi[1], w=w, h=h, speed=max(speed, 1.0), axis="xy"[ax]))
    return out


def turns(tr, min_range=16.0):
    """How often a track's box top turned back along the axis it moved most on (None: it did not move)."""
    tops = [top_of(b) for _, b in tr]
    xs, ys = [p[0] for p in tops], [p[1] for p in tops]
    rx, ry = max(xs) - min(xs), max(ys) - min(ys)
    if max(rx, ry) < min_range:
        return None
    v = xs if rx >= ry else ys
    sg = [1 if b > a else -1 for a, b in zip(v, v[1:]) if abs(b - a) > 0.25]
    return sum(1 for a, b in zip(sg, sg[1:]) if a != b)


def sample_movers(sn, seconds=8.0, dt=0.1, sleep=time.sleep, now=time.monotonic, max_seconds=24.0):
    """Watch every collision object for at least `seconds`, and on until every one that moves has turned back twice
    (both its ends seen) or `max_seconds`; return the movers (movers_from_tracks). [game 2026-12-06 G3 GS3: 8 s caught
    part of a 7.6 s stroke (x 456 <-> 760 at 40 px/s); the plan's floor end was mid-pit and the boarding jump fell
    into the spikes.] Samples carry the clock read after each pass (a pass over many objects takes time)."""
    tracks = {}
    t0 = now()
    while True:
        sols = hs_nav.live_solids(sn)
        t = now() - t0
        for s in sols:
            if s["box"]:
                tracks.setdefault(s["obj"], (s, []))[1].append((t, s["box"]))
        if t >= max_seconds - 1e-9:
            break
        if t >= seconds - 1e-9:
            tn = [turns(tr) for s, tr in tracks.values() if s.get("floor") and len(tr) >= 3]
            if all(k is None or k >= 2 for k in tn):
                break
        sleep(dt)
    return movers_from_tracks(tracks)


FURIKO_ARM = (96, 160, 224, 288, 224)   # (arm length per look w0 when w1 is 0: docs/research/GIMMICK_PARAMS.md)
FURIKO_TOP = -23.0   # [guess] the swing floor's top above the arm's end (GD 2026-12-08 00:10 planned F14's board end at
#                      x ~1913 (= 1968 - 96 sin 35) on row 141; offline reach is the same for -23, -16 and -8)
FURIKO_W = 48.0      # [guess] the swing floor's width


def movers_from_level(path):
    """Movers for an offline map (no game): every furiko (pendulum) in the level's normal layer as a floor going
    between its two swing ends (w1 arm, w2 swing degrees each side, w3 period s; editor's furiko labels) at the speed
    that crosses in half a period. The live map samples the real ones (sample_movers); this only lets offline reach
    see past the swings (Chapter 1 room 48's spike floor, T-sense-ch1-spike-pits)."""
    import json
    import struct
    out = []
    for o in json.load(open(path, encoding="utf-8")).get("normal", {}).get("gimmicks", []):
        if o.get("name") != "furiko":
            continue
        p = o.get("params", "")
        w = [p[i:i + 8] for i in range(0, len(p), 8)]
        if len(w) < 4:
            continue
        look = int(w[0], 16)
        arm = int(w[1], 16) or FURIKO_ARM[min(look, len(FURIKO_ARM) - 1)]
        sw = abs(struct.unpack(">f", bytes.fromhex(w[2]))[0])
        per = struct.unpack(">f", bytes.fromhex(w[3]))[0]
        if not (hs.fin(sw) and hs.fin(per)) or per <= 0 or sw < 1.0:
            continue
        th = math.radians(min(sw, 89.0))
        x, y = hs_stage.gimmick_px(o)
        ty = y + arm * math.cos(th) + FURIKO_TOP
        a, b = (x - arm * math.sin(th), ty), (x + arm * math.sin(th), ty)
        out.append(dict(i=len(out), obj=None, id=o.get("id"), solid=False, floor=True, a=a, b=b, w=FURIKO_W, h=16.0,
                        speed=max((b[0] - a[0]) / (per / 2.0), 1.0), axis="x", src="level furiko"))
    return out


def at_end(m, end):
    """The mover's box (solid dict shape) standing at end ("a" or "b")."""
    cx, ty = m[end]
    return dict(obj=m["obj"], on=True, floor=True, solid=m["solid"], oneway=not m["solid"],
                box=(cx - m["w"] / 2.0, ty, cx + m["w"] / 2.0, ty + m["h"]))


class RideMap(hs_nav.NavMap):
    """A NavMap with ride moves for movers (sample_movers). The plain grid is kept for the end maps."""

    def __init__(self, grid, model, movers=(), **kw):
        hs_nav.NavMap.__init__(self, grid, model, **kw)
        self.movers = list(movers)
        self.ride_edges = {}   # (stand spot key -> [(dest key, cost, move)])
        self.end_maps = {}
        for m in self.movers:
            for e0, e1 in (("a", "b"), ("b", "a")):
                self._add_rides(m, e0, e1, grid, kw)

    def end_map(self, m, end, grid, kw):
        k = (m["i"], end)
        if k not in self.end_maps:
            self.end_maps[k] = hs_nav.NavMap(grid, self.m, solids=list(kw.get("solids") or ()) + [at_end(m, end)],
                                             **{x: v for x, v in kw.items() if x != "solids"})
        return self.end_maps[k]

    def floor_spot(self, nm, m, end):
        """The stand spot on the mover's top in an end map (the column nearest its centre), or None. At an end level
        with a floor of the map (a lift resting on the ground) it is that floor's own spot."""
        cx, ty = m[end]
        best = None
        for n in nm.nodes.values():
            if abs(n["y"] - ty) <= 16.0 and abs(n["x"] - cx) <= m["w"] / 2.0:
                if best is None or abs(n["x"] - cx) < abs(best["x"] - cx):
                    best = n
        return best

    def _add_rides(self, m, e0, e1, grid, kw):
        na, nb = self.end_map(m, e0, grid, kw), self.end_map(m, e1, grid, kw)
        pa, pb = self.floor_spot(na, m, e0), self.floor_spot(nb, m, e1)
        if not pa or not pb:
            return
        (ax, ay), (bx, by) = m[e0], m[e1]
        ride_t = math.hypot(bx - ax, by - ay) / m["speed"]
        boards = [(pa["key"], 0.0, dict(kind="walk", d=0))] if pa["key"] in self.nodes else []   # (step on)
        for k, n in self.nodes.items():
            if k not in na.nodes or math.hypot(n["x"] - ax, n["y"] - ay) > BOARD_RANGE:
                continue   # (a solid floor stamped at its end covers the spots under it)
            for dest, c, mv in na.edges(k):
                if dest == pa["key"]:
                    boards.append((k, c, mv))
        if not boards:
            return
        offs = [(dest, c, mv) for dest, c, mv in nb.edges(pb["key"]) if dest in self.nodes]
        if pb["key"] in self.nodes:   # (the far end is level with a floor: stay, it is that spot)
            offs.append((pb["key"], 0.0, dict(kind="stand")))
        for k, cb, mvb in boards:
            for dest, ce, mve in offs:
                if dest == k:
                    continue
                cost = cb + ride_t * 1.5 + ce + 0.5   # (half a wait on average for the floor to come back, plus a margin)
                mv = dict(kind="ride", mover=m["i"], board=e0, off=e1, on=mvb, then=mve, spot_on=pa["key"],
                          spot_off=pb["key"], ride_t=ride_t)
                lst = self.ride_edges.setdefault(k, [])
                old = next((j for j, x in enumerate(lst) if x[0] == dest), None)
                if old is None:
                    lst.append((dest, cost, mv))
                elif cost < lst[old][1]:
                    lst[old] = (dest, cost, mv)

    def edges(self, key):
        base = hs_nav.NavMap.edges(self, key)
        extra = self.ride_edges.get(key)
        if not extra:
            return base
        best = {d: (c, mv) for d, c, mv in base}
        for d, c, mv in extra:
            if d not in best or c < best[d][0]:
                best[d] = (c, mv)
        return [(d, c, mv) for d, (c, mv) in best.items()]


class RideNav:
    """Mixin for hs_nav.Nav (first in the bases): runs "ride" moves. The Nav's map must be a RideMap."""

    def mover_box(self, m):
        if hasattr(self.a.sn, "api"):   # (OpenHoD: stage.solids, by the object's key)
            return self.a.sn.solid_now(m["obj"])
        return box_of(self.a.sn.mem, m["obj"])

    def wait_mover(self, m, end, limit, centre=False):
        """Hold still until the mover is within END_TOL of its end; True when it got there. centre: the player rides
        it, so step back toward its middle whenever more than a quarter of its width off (an edge rider drops off
        [sim: boarded at the left edge, fell when the floor moved on])."""
        t0 = self.a.now()
        ex, ey = m[end]
        while self.a.now() - t0 < limit:
            b = self.mover_box(m)
            btns = []
            if b:
                cx, ty = top_of(b)
                if math.hypot(cx - ex, ty - ey) <= END_TOL:
                    self.a.pad.hold([])
                    return True
                me = self.a.me() if centre else None
                if me and abs(me["x"] - cx) > m["w"] / 4.0:
                    btns = ["R" if cx > me["x"] else "L"]
            self.tick(btns, react=False)
        self.a.pad.hold([])
        return False

    def on_mover(self, m, me):
        b = self.mover_box(m)
        return bool(b and me and b[0] - 2 <= me["x"] <= b[2] + 2 and abs(me["y"] - b[1]) <= 6.0)

    riding = None     # (the mover the move off is played from)
    boarding = None   # (the mover a boarding move aims at)
    _on_reads = 0

    def landed_on_object(self, me):
        """A boarding move has landed once the player stands on its mover for 2 reads, not rising (states 11 jump, 12
        air jump [game traces]): a swinging floor never lets the feet stay put, so the plain landing test (feet still
        on a map floor) ran the air move to its 5 s limit while the floor carried Soma about [game 2026-12-08 GD
        10:46: F14's boarding air traces ran 200 ticks; landed x 1958 y 2336 and x 2036 y 2269, "not on the floor"]."""
        m = self.boarding
        if m is None or me.get("state") in (11, 12) or not self.on_mover(m, me):
            self._on_reads = 0
            return False
        self._on_reads += 1
        return self._on_reads >= 2

    def settle(self, limit=1.5, react=False):
        """Nav.settle; while getting off a mover, standing on it for 2 reads is settled: its feet never stay put, and
        waiting for them to let it carry the player back from its end [sim 2026-12-08: a 90 px/s floor took the
        rider back 30 px before the drop off it, into the pit]."""
        m = self.riding
        if m is None:
            return hs_nav.Nav.settle(self, limit, react)
        t0, n, me = self.a.now(), 0, None
        while self.a.now() - t0 < limit:
            me = self.tick([], react=react)
            if not self.on_mover(m, me):   # (off it: landed elsewhere after the move off, the plain settle)
                return hs_nav.Nav.settle(self, max(limit - (self.a.now() - t0), 0.1), react)
            n += 1
            if n >= 2:
                return me
        return me

    def board_flight(self, m, mv, src):
        """Seconds the boarding move (a jump or fall from stand spot src) flies before it lands on the floor at its
        boarding end, as the end map plans it; None when it cannot tell."""
        inner = mv["on"]
        em = self.nm.end_maps.get((m["i"], mv["board"]))
        n = em and src is not None and (em.nodes.get(tuple(src)) or self.nm.nodes.get(tuple(src)))
        if not n or inner["kind"] not in ("jump", "fall"):
            return None
        a = em.fly(n["x"], n["y"], inner["d"], release=inner.get("release"), jumps=inner.get("jumps", 1),
                   start="jump" if inner["kind"] == "jump" else "walk", full=inner.get("full", False),
                   late=inner.get("late", 0.0), max_t=4.0 if inner["kind"] == "jump" else em.fall_t(n["y"]))
        return a.t if a and a.key == mv["spot_on"] else None

    def timed_board(self, m, mv, src, tf, limit):
        """Stand on the take-off spot, time the floor between its two ends (half its period, h), then wait so the
        move, flying tf s, lands as the floor comes back to its boarding end. [game 2026-12-08 GD 00:10: room 48's
        F14 boarding jump (x2 full, air jump into the fall, ~1 s) was started when the floor reached its end, so the
        floor had swung away by the landing: fell to x 1866-1872 y 2336 three times, then died.] True when it
        waited; False with the reason when the floor never came."""
        here = self.nm.nodes.get(tuple(src))
        me = self.settle(1.0, react=True)
        if here and me and abs(me["x"] - here["x"]) > 4:
            ok, me = self.walk_to(here["x"], 1 if here["x"] > me["x"] else -1)
            if not ok:
                return False, me
            self.settle(0.6)
        if not self.wait_mover(m, mv["board"], limit):
            return False, "the floor never came to its %s end" % mv["board"]
        t1 = self.a.now()
        if not self.wait_mover(m, mv["off"], limit):
            return False, "the floor never came to its %s end" % mv["off"]
        t2 = self.a.now()
        h = max(t2 - t1, 0.2)
        t3 = self.a.now()
        for _ in range(4):   # (the lag to take-off: Nav.run_move's settle reads 4 times, at this game's read rate)
            self.tick([], react=False)
        lag = self.a.now() - t3
        arrive = t2 + h + END_TOL / m["speed"]   # (wait_mover saw it enter the END_TOL zone: aim at the end itself)
        while arrive - tf - lag < self.a.now():
            arrive += 2 * h
        go = arrive - tf - lag
        self.log("  ride F%d: timed boarding: flight %.2f s, the floor's end to end %.2f s, launch in %.2f s" % (
            m["i"], tf, h, go - self.a.now()))
        while self.a.now() < go:
            self.tick([], react=False)
        return True, ""

    def run_move(self, kind, dest, mv, src=None):
        if kind != "ride":
            return hs_nav.Nav.run_move(self, kind, dest, mv, src)
        nm = self.nm
        m = next(x for x in nm.movers if x["i"] == mv["mover"])
        period = 2.0 * mv["ride_t"] + 2.0
        name = "ride F%d %s->%s" % (m["i"], mv["board"], mv["off"])
        inner = mv["on"]
        tf = self.board_flight(m, mv, src) if TIME_BOARD and inner["kind"] not in ("walk", "slide") else None
        if tf is not None and tf * m["speed"] > m["w"] / 4.0:   # (the floor moves on noticeably during the flight)
            ok, why = self.timed_board(m, mv, src, tf, period + 1.0)
            if not ok:
                return False, "%s: %s" % (name, why)
        elif not self.wait_mover(m, mv["board"], period + 1.0):
            return False, "%s: the floor never came to its %s end (%.0f,%.0f)" % (name, mv["board"], *m[mv["board"]])
        if inner["kind"] in ("walk", "slide"):   # (step on toward the floor's live centre and stop once on it: a
            ok, res, t0 = False, "", self.a.now()  # walk to the end spot's fixed x walks off the floor as it leaves)
            while self.a.now() - t0 < 3.0:
                me, b = self.a.me(), self.mover_box(m)
                if self.on_mover(m, me) and abs(me["x"] - (b[0] + b[2]) / 2.0) <= m["w"] / 4.0:
                    ok = True   # (on it and near its middle)
                    break
                if not me or not b:
                    break
                self.tick(["R" if (b[0] + b[2]) / 2.0 > me["x"] else "L"], react=False)
            self.a.pad.hold([])
        else:
            self.nm = nm.end_maps[(m["i"], mv["board"])]   # (the floor as a stand spot while it waits there)
            self.boarding, self.riding, self._on_reads = m, m, 0   # (lands on it; settles on it once there)
            try:
                ok, res = hs_nav.Nav.run_move(self, inner["kind"], mv["spot_on"], inner, src)
            finally:
                self.nm, self.boarding, self.riding = nm, None, None
        me = self.a.me()
        if not self.on_mover(m, me):
            return False, "%s: not on the floor after boarding (%s)" % (name, res if not ok else "x=%.0f y=%.0f" % (
                me["x"], me["y"]) if me else "player gone")
        if not self.wait_mover(m, mv["off"], mv["ride_t"] * 2.5 + 1.0, centre=True):
            return False, "%s: the floor never reached its %s end" % (name, mv["off"])
        if not self.on_mover(m, self.a.me()):
            return False, "%s: fell off on the way" % name
        self.moves.append(name)
        me = self.a.me()
        self.log("  %s: rode it to x=%.0f y=%.0f" % (name, me["x"], me["y"]) if me else "  %s: rode it" % name)
        if mv["then"]["kind"] == "stand":   # (off by staying: the end is that floor's spot)
            # Step off while the floor is at its end, else it carries the rider back [game 2026-12-06 G3 GS3: rode
            # to x=722 (the rider keeps near the floor's middle), the spot was cell 47; settle alone stayed on and rode
            # it back]. A spot the floor's end box still covers is no way off (the floor carries whoever stands on
            # it), so then the step goes just past the box's edge in the ride's direction [sim: stopped at x=742 on
            # the spot and on the floor's edge, borne back].
            def at_dest(me):
                here = me and nm.node_at(me["x"], me["y"])
                return bool(here and abs(here["key"][0] - dest[0]) <= 1 and here["key"][1] == dest[1])
            dn = nm.nodes.get(tuple(dest))
            dx = dn["x"] if dn else dest[0] * 16 + 8.0
            b = self.mover_box(m)
            sx = m[mv["off"]][0] - m[mv["board"]][0]
            edge = False   # (True: walk on until past dx, the box's edge, not just near it)
            if b and abs(sx) >= 8.0 and b[0] - 2 <= dx <= b[2] + 2:
                tx = b[2] + 9.0 if sx > 0 else b[0] - 9.0   # (9: the floor may creep on up to END_TOL px [review])
                tn = nm.node_at(tx, dest[1] * 16.0)
                if tn and tn["key"][1] == dest[1]:
                    dx, edge = tx, True
                    lo, hi = sorted((dest[0], tn["key"][0]))

                    def at_dest(me):   # (off the floor, on dest's row between dest and the spot past the edge: a
                        here = me and nm.node_at(me["x"], me["y"])   # wide floor's dest is columns from its edge)
                        return bool(here and here["key"][1] == dest[1] and lo - 1 <= here["key"][0] <= hi + 1 and
                                    not self.on_mover(m, me))
            t0 = self.a.now()
            me = self.a.me()
            while me and self.a.now() - t0 < 1.5 and (
                    (me["x"] - dx) * sx < 0 if edge else abs(me["x"] - dx) > 4.0):
                self.tick(["R" if dx > me["x"] else "L"], react=False)
                me = self.a.me()
            self.a.pad.hold([])
            me = self.settle(1.0)
            if at_dest(me):
                return True, me
            return False, "%s: at x=%.0f y=%.0f, not at %s" % (name, me["x"], me["y"], dest) if me else \
                "%s: player gone" % name
        self.nm, self.riding = nm.end_maps[(m["i"], mv["off"])], m
        try:
            inner = mv["then"]
            ok, res = hs_nav.Nav.run_move(self, inner["kind"], dest, inner, mv["spot_off"])
        finally:
            self.nm, self.riding = nm, None
        return ok, res


class RNav(RideNav, hs_nav.Nav):
    pass


# --------------------------------------------------------------------------------------------- simulator
class RideSim(hs_nav.SimGame):
    """hs_nav.SimGame with moving floors: each floor is a collision object in the image (solids_of reads it), goes
    back and forth between its ends at its speed, is a one-way cell row in the physics map where it stands (rebuilt
    when it crosses a cell), and carries a player standing on it."""

    def __init__(self, grid, model, x, y, floors=(), **kw):
        self.floors = [dict(f, x=float(f["a"][0]), y=float(f["a"][1]), dir=1) for f in floors]
        self._cells = None
        hs_nav.SimGame.__init__(self, grid, model, x, y, **kw)
        mem = hs.Mem(self.mm)
        st = mem.u32(hs.STAGE)
        vec, lst, arr = 0x46100000, 0x46100100, 0x46100200
        self.mm.put(st + 4, ">II", vec, vec + 4)
        self.mm.put(vec, ">I", lst)
        self.mm.put(lst + 20, ">II", arr, arr + 4 * len(self.floors))
        for i, f in enumerate(self.floors):
            f["obj"], f["shp"] = 0x46101000 + 0x40 * i, 0x46102000 + 0x40 * i
            self.mm.put(arr + 4 * i, ">I", f["obj"])
            self.mm.put(f["obj"], ">III", 0x200 + i, 0x1, f["shp"])
        self.put_floors()

    def floor_box(self, f):
        return (f["x"] - f["w"] / 2.0, f["y"], f["x"] + f["w"] / 2.0, f["y"] + f["h"])

    def put_floors(self):
        for f in getattr(self, "floors", ()):
            if "shp" in f:
                b = self.floor_box(f)
                self.mm.put(f["shp"] + 4, ">Iffff", 1, b[0], b[1], b[2], b[3])

    def rebuild(self):
        sols = [dict(on=True, floor=True, solid=False, box=self.floor_box(f)) for f in getattr(self, "floors", ())]
        closed = [w["box"] for w in self.walls if w["kind"] == "break" and not w["broken"]]
        g = hs_nav.WallGrid(self.g, closed) if closed else self.g
        self.nm = hs_nav.NavMap(hs_nav.SolidGrid(g, sols) if sols else g, self.md)

    def step(self, dt):
        """Floors move first; a player standing on one (feet at its top, not in the air) moves with it and stays on
        its top unless they jump or walk off its edge (the game's probes test objects before cells [code])."""
        rider = None
        for f in self.floors:
            b = self.floor_box(f)
            if not self.air and b[0] - 1 <= self.x <= b[2] + 1 and (abs(self.y - b[1]) <= 2 or
                                                                    abs(self.y - hs_nav.cell(b[1] + 1) * 16) <= 1):
                rider = f
            (ex, ey), (sx, sy) = (f["b"] if f["dir"] > 0 else f["a"]), (f["x"], f["y"])
            dist = math.hypot(ex - sx, ey - sy)
            stepd = min(dist, f["speed"] * dt)
            f["x"], f["y"] = (sx + (ex - sx) * stepd / dist, sy + (ey - sy) * stepd / dist) if dist > 1e-9 else (sx, sy)
            if dist - stepd <= 1e-9:
                f["dir"] = -f["dir"]
            if f is rider:
                self.x += f["x"] - sx
        cells = tuple((hs_nav.cell(f["x"]), hs_nav.cell(f["y"] + 1)) for f in self.floors)
        if cells != self._cells:
            self._cells = cells
            self.rebuild()
        if rider:
            self.y, self.air, self.vy = rider["y"], False, 0.0
        self.put_floors()
        hs_nav.SimGame.step(self, dt)
        if rider and self.vy >= 0:
            b = self.floor_box(rider)
            if b[0] - 1 <= self.x <= b[2] + 1:   # (still over it and not jumping: on its top)
                self.y, self.air, self.vy = rider["y"], False, 0.0
                self.write()


def selftest():
    print("hs_ride selftest")
    soma = hs_nav.Model(1, path=__import__("os").devnull)
    c = hs_nav.course(70)
    hs_nav.rect(c, 30, 16, 45, 18, ".")   # (a 16-cell pit, x 480-735: too wide to jump)
    hs_nav.rect(c, 30, 19, 45, 19, "^")
    g = hs_nav.ascii_grid(hs_nav.rows_of(c), room=lambda cx, cy: 1 if cx < 30 else 2 if cx < 46 else 3)
    floor = dict(a=(472.0, 256.0), b=(744.0, 256.0), w=32.0, h=16.0, speed=40.0)
    # movers from samples
    tracks = {}
    for k in range(80):   # (8 s: one full stroke each way takes 6.8 s)
        t = k * 0.1
        ph = (t * 40.0) % 544.0
        x = 472.0 + (ph if ph <= 272.0 else 544.0 - ph)
        tracks.setdefault(0x500, (dict(obj=0x500, id=7, floor=True, solid=False), []))[1].append(
            (t, (x - 16.0, 256.0, x + 16.0, 272.0)))
    tracks[0x600] = (dict(obj=0x600, floor=True, solid=True), [(k * 0.1, (100.0, 200.0, 132.0, 216.0)) for k in range(60)])
    mv = movers_from_tracks(tracks)
    assert len(mv) == 1 and mv[0]["obj"] == 0x500 and mv[0]["axis"] == "x" and abs(mv[0]["a"][0] - 472) <= 4 and \
        abs(mv[0]["b"][0] - 744) <= 4 and abs(mv[0]["speed"] - 40.0) < 1.0 and mv[0]["w"] == 32.0, mv
    print("  ok   movers from samples: one floor 472 <-> 744 at 40 px/s; the still object is not a mover")
    m = dict(mv[0], i=0, a=floor["a"], b=floor["b"])
    plain = hs_nav.NavMap(g, soma)
    st = plain.node_at(4 * 16 + 8, 256)
    far = lambda n: n["x"] > 800
    assert not plain.plan(st["key"], far)[0]
    rm = RideMap(g, soma, [m])
    path = rm.plan(st["key"], far)[0]
    assert path and any(p[3]["kind"] == "ride" for p in path), path
    print("  ok   RideMap: the pit has no way across without the floor; with it the route rides it (%d moves)" % len(path))
    # drive it in the simulator: the floor starts at its far end, so the agent must wait for it
    game = RideSim(g, soma, 4 * 16 + 8, 256.0, floors=[dict(floor, a=floor["b"], b=floor["a"])])
    sn = hs.Sense(game.mm)
    logs = []
    act = hs.Actor(sn, game, g, 1, sleep=game.sleep, now=game.now, log=logs.append)
    live = sample_movers(sn, seconds=8.0, dt=0.1, sleep=game.sleep, now=game.now)
    assert len(live) == 1 and abs(live[0]["a"][0] - 472) <= 8 and abs(live[0]["b"][0] - 744) <= 8, live
    rm2 = RideMap(g, soma, live)
    nav = RNav(act, rm2, react=False, log=logs.append)
    ok, why = nav.goto(lambda n: n["x"] > 800 and not n["low"], "past the pit", timeout=60.0)
    me = act.me()
    assert ok and me["x"] > 790 and game.hp == 320.0, (ok, why, me, logs[-12:])
    assert any(s.startswith("ride F0") for s in nav.moves), nav.moves
    assert any(ln.startswith("  ride F0") and "rode it" in ln for ln in logs), logs[-12:]   # (GS3 reads this line)
    print("  ok   simulator: waits for the floor, rides it over the spikes, steps off past the pit (%s)" % why)
    # a spot under the floor's end box ("stand" exit): step past the box's edge, not stay on it and ride back [game
    # 2026-12-06 G3 GS3: stayed on at x=722 and rode it back]
    game = RideSim(g, soma, 4 * 16 + 8, 256.0, floors=[dict(floor, a=floor["b"], b=floor["a"])])
    sn = hs.Sense(game.mm)
    act = hs.Actor(sn, game, g, 1, sleep=game.sleep, now=game.now, log=logs.append)
    rm3 = RideMap(g, soma, sample_movers(sn, seconds=8.0, dt=0.1, sleep=game.sleep, now=game.now))
    end = rm3.node_at(744, 256)["key"]
    path = rm3.plan(rm3.node_at(4 * 16 + 8, 256)["key"], lambda n: n["key"] == end)[0]
    assert path and path[-1][3]["kind"] == "ride" and path[-1][3]["then"]["kind"] == "stand", path[-1:]
    nav = RNav(act, rm3, react=False, log=logs.append)
    n0 = len(logs)
    ok, why = nav.goto(lambda n: n["key"] == end, "the floor's end spot", timeout=60.0)
    assert ok and abs(act.me()["x"] - 744) <= 24 and game.hp == 320.0 and \
        not any(ln.startswith("  replan") for ln in logs[n0:]), (ok, why, act.me(), logs[n0:])
    print("  ok   simulator: a ride whose end spot is under the floor's box steps off past its edge (%s)" % why)
    # the same with a 64 px floor: its end spot is columns from the edge, the step off still counts [review 2026-12-06]
    wide = dict(floor, a=(496.0, 256.0), b=(744.0, 256.0), w=64.0)   # (end box 712-776 over the ground at 736+)
    game = RideSim(g, soma, 4 * 16 + 8, 256.0, floors=[dict(wide, a=wide["b"], b=wide["a"])])
    sn = hs.Sense(game.mm)
    act = hs.Actor(sn, game, g, 1, sleep=game.sleep, now=game.now, log=logs.append)
    rm4 = RideMap(g, soma, sample_movers(sn, seconds=8.0, dt=0.1, sleep=game.sleep, now=game.now))
    spot = rm4.node_at(744, 256)["key"]
    path = rm4.plan(rm4.node_at(4 * 16 + 8, 256)["key"], lambda n: n["key"] == spot)[0]
    assert path and path[-1][3]["kind"] == "ride" and path[-1][3]["then"]["kind"] == "stand", (spot, path[-1:])
    nav = RNav(act, rm4, react=False, log=logs.append)
    n0 = len(logs)
    ok, why = nav.goto(lambda n: n["key"] == spot, "the wide floor's end spot", timeout=60.0)
    me = act.me()
    assert ok and abs(me["x"] - 744) <= 24 and game.hp == 320.0 and not any(ln.startswith("  replan") for ln in logs[n0:]), \
        (ok, why, me, spot, logs[n0:])
    print("  ok   simulator: a 64 px floor's end spot %s: stepped off past its edge, no replan (%s)" % (spot, why))
    # a lift (Chapter 1 #58's kind): up beside a wall 128 px high, too high to jump
    c2 = hs_nav.course(60)
    hs_nav.rect(c2, 31, 8, 58, 15, "#")
    g2 = hs_nav.ascii_grid(hs_nav.rows_of(c2))
    lift = dict(a=(472.0, 256.0), b=(472.0, 128.0), w=32.0, h=16.0, speed=40.0)
    top = lambda n: n["x"] > 560 and n["y"] == 128
    p2 = hs_nav.NavMap(g2, soma)
    s2 = p2.node_at(4 * 16 + 8, 256)
    assert not p2.plan(s2["key"], top)[0], "the wall should be too high"
    game2 = RideSim(g2, soma, 4 * 16 + 8, 256.0, floors=[dict(lift, a=lift["b"], b=lift["a"])])
    sn2 = hs.Sense(game2.mm)
    act2 = hs.Actor(sn2, game2, g2, 1, sleep=game2.sleep, now=game2.now, log=logs.append)
    live2 = sample_movers(sn2, seconds=8.0, dt=0.1, sleep=game2.sleep, now=game2.now)
    assert len(live2) == 1 and live2[0]["axis"] == "y", live2
    nav2 = RNav(act2, RideMap(g2, soma, live2), react=False, log=logs.append)
    ok2, why2 = nav2.goto(top, "on the wall", timeout=60.0)
    assert ok2 and act2.me()["y"] == 128.0 and any(s.startswith("ride F0") for s in nav2.moves), (ok2, why2, logs[-8:])
    print("  ok   simulator: a lift up beside a 128 px wall, off onto its top (%s)" % why2)
    # a solid floor (flags 3) stamped at an end covers ground spots: the map still builds [review 2026-12-06]
    gf = hs_nav.ascii_grid(hs_nav.rows_of(hs_nav.course(30)))
    solid = dict(i=0, obj=1, solid=True, a=(120.0, 240.0), b=(120.0, 150.0), w=32.0, h=16.0, speed=40.0, axis="y")
    RideMap(gf, soma, [solid])
    print("  ok   a solid mover resting over ground spots: RideMap builds")
    # a 7.6 s stroke (the G3 level's x 456 <-> 760 at 40 px/s), started mid-way: sampling goes on past 8 s until both
    # ends are seen [game 2026-12-06 GS3: 8 s caught part of it]
    long_ = dict(a=(456.0, 256.0), b=(760.0, 256.0), w=32.0, h=16.0, speed=40.0)
    g3 = RideSim(g, soma, 4 * 16 + 8, 256.0, floors=[long_])
    for _ in range(60):   # (3 s in: the floor is mid-way when sampling starts)
        g3.step(0.05)
    t_s = g3.now()
    lv = sample_movers(hs.Sense(g3.mm), seconds=8.0, dt=0.1, sleep=g3.sleep, now=g3.now)
    assert len(lv) == 1 and abs(lv[0]["a"][0] - 456) <= 6 and abs(lv[0]["b"][0] - 760) <= 6, lv
    print("  ok   a 7.6 s stroke started mid-way: both ends seen (%.0f, %.0f) after %.1f s of sampling" % (
        lv[0]["a"][0], lv[0]["b"][0], g3.now() - t_s))
    # a fast floor boarded by a jump up onto it (room 48 GD 00:10's kind): the floor moves on during the ~0.8 s
    # flight, so the jump is timed to land as it reaches its end; untimed it misses and falls into the spikes
    global TIME_BOARD
    high = dict(a=(536.0, 224.0), b=(744.0, 256.0), w=32.0, h=16.0, speed=90.0)   # (off at ground level)
    res = {}
    for timed in (False, True):
        TIME_BOARD = timed
        try:
            gh = RideSim(g, soma, 4 * 16 + 8, 256.0, floors=[dict(high, a=high["b"], b=high["a"])])
            snh = hs.Sense(gh.mm)
            lg = []
            acth = hs.Actor(snh, gh, g, 1, sleep=gh.sleep, now=gh.now, log=lg.append)
            rmh = RideMap(g, soma, sample_movers(snh, seconds=8.0, dt=0.1, sleep=gh.sleep, now=gh.now))
            p = rmh.plan(rmh.node_at(4 * 16 + 8, 256)["key"], far)[0]
            assert p and any(q[3]["kind"] == "ride" and q[3]["on"]["kind"] == "jump" for q in p), p
            navh = RNav(acth, rmh, react=False, replans=0, log=lg.append)
            okh, whyh = navh.goto(lambda n: n["x"] > 800 and not n["low"], "past the pit", timeout=30.0)
            res[timed] = (okh, gh.hp, whyh, [ln for ln in lg if "ride F" in ln][:4])
        finally:
            TIME_BOARD = True
    assert not (res[False][0] and res[False][1] == 320.0), ("control: the untimed boarding should miss", res[False])
    assert res[True][0] and res[True][1] == 320.0 and any("timed boarding" in ln for ln in res[True][3]), res[True]
    # a landing on a floor that is mid-stroke going up or down (its feet never stay put) ends the boarding air move,
    # not air_move's 5 s limit [game GD 2026-12-08 10:46: 200-tick boarding traces on Chapter 1's swings]
    steep = dict(a=(600.0, 160.0), b=(600.0, 240.0), w=48.0, h=16.0, speed=30.0)
    for hook in (True, False):
        gs = RideSim(g, soma, 600.0, 160.0, floors=[steep])
        for _ in range(20):   # (mid-stroke, the player on it)
            gs.step(1 / 60.0)
        f = gs.floors[0]
        gs.x, gs.y, gs.air, gs.vy = f["x"], f["y"], False, 0.0
        gs.write()
        acts = hs.Actor(hs.Sense(gs.mm), gs, g, 1, sleep=gs.sleep, now=gs.now, log=logs.append)
        ns = RNav(acts, RideMap(g, soma, [dict(steep, i=0, obj=0x46101000, id=None, solid=False, floor=True,
                                               axis="x")]), react=False, log=logs.append)
        ns.boarding = ns.nm.movers[0] if hook else None
        t = gs.now()
        ns.air_move(dict(kind="jump", d=0, release=0, jumps=1), acts.me())
        dt_air, on = gs.now() - t, ns.on_mover(ns.nm.movers[0], acts.me())
        if hook:
            assert dt_air < 1.5 and on, (dt_air, on, acts.me())
            print("  ok   a hop on a lift mid-stroke ends on it after %.2f s" % dt_air)
        else:
            assert dt_air > 2.0, ("control: without the hook the air move should run on", dt_air)
    # the same for a fall (walking off a ledge) onto a lift mid-stroke just past it: Nav.run_move's fall loop
    drop = dict(a=(504.0, 264.0), b=(504.0, 288.0), w=48.0, h=16.0, speed=20.0)   # (in the pit, over its spikes)
    for hook in (True, False):
        gs = RideSim(g, soma, 456.0, 256.0, floors=[drop])
        for _ in range(30):
            gs.step(1 / 60.0)
        acts = hs.Actor(hs.Sense(gs.mm), gs, g, 1, sleep=gs.sleep, now=gs.now, log=logs.append)
        ns = RNav(acts, RideMap(g, soma, [dict(drop, i=0, obj=0x46101000, id=None, solid=False, floor=True,
                                               axis="y")]), react=False, log=logs.append)
        mvr = ns.nm.movers[0]
        em = ns.nm.end_maps[(0, "b")]   # (as run_move plays a boarding: the floor stamped at its lower end)
        spot = ns.nm.floor_spot(em, mvr, "b")
        assert spot, "no floor spot at the lift's end"
        ns.nm = em
        ns.boarding = ns.riding = mvr if hook else None
        t = gs.now()
        ns.run_move("fall", spot["key"], dict(kind="fall", d=1, release=40.0))
        dt_fall, on = gs.now() - t, ns.on_mover(mvr, acts.me())
        if hook:
            assert dt_fall < 2.5 and on, (dt_fall, on, acts.me())
            print("  ok   a fall onto a lift mid-stroke ends on it after %.2f s" % dt_fall)
        else:
            assert dt_fall > 4.0, ("control: without the hook the fall should run on", dt_fall)
    print("  ok   simulator: a 90 px/s floor boarded by a jump: untimed it misses (%s), timed it lands and rides (%s)" % (
        res[False][2], res[True][2]))
    # offline movers from a level's furiko (Chapter 1 room 48's: look 0, swing 35, period 3.5)
    import json
    import os
    import tempfile
    fd, lp = tempfile.mkstemp(suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"normal": {"gimmicks": [
                dict(x=1968, y=2200, name="furiko", params="0000000000000000420c00004060000000000000"),
                dict(x=100, y=100, name="furiko", params="00000000000000000000000040600000"),   # (no swing)
                dict(x=100, y=100, name="moveFloor", params="00000000")]}}, f)
        fm = movers_from_level(lp)
    finally:
        os.remove(lp)
    assert len(fm) == 1 and abs(fm[0]["a"][0] - 1912.9) < 0.5 and abs(fm[0]["b"][0] - 2023.1) < 0.5 and \
        abs(fm[0]["a"][1] - (2200 + 96 * math.cos(math.radians(35)) + FURIKO_TOP)) < 0.01 and \
        abs(fm[0]["speed"] - 110.1 / 1.75) < 0.5, fm
    print("  ok   offline movers from a level: one furiko, ends x %.0f <-> %.0f at %.0f px/s" % (
        fm[0]["a"][0], fm[0]["b"][0], fm[0]["speed"]))
    print("hs_ride selftest: all ok")
