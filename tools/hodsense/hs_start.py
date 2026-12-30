"""hodsense part: a stage's start on OpenHoD, frame by frame: where the camera goes before the stage clock counts, and for
how long (`watch start`, `read start`). The game API only (camera.get and stage.manager in one snapshot a frame).

What the game does [code, docs/research/MULTI_BOSS.md §3]: while a stage loads the camera shows the whole map (stage task state 3),
a view that begins at the stage's left edge; at the countdown's end (the same frame on every PC) the intro pan visits each Target, rests there, and comes back to this
PC's player; then the clock (stage manager +0x50, set to 0 when the stage begins) starts to count. With every Stage boss's
camera intro off the camera goes from the whole-map view to the player in one frame, and the clock counts from the next frame
at the earliest (stage task state 9 sets the camera, state 10 lets the clock run a frame later): "wait" is 1 or more. It is 0 when
the camera never left that view, as with the player's first zoom on "whole stage": such a start says nothing about the pan.

So a start is judged from the camera's last rest at the stage's left edge on: a level for it has its player starts and
Targets far enough from that edge that no other view touches it (the back buffer's half width and more)."""
import time

REST = 8           # (frames the camera stands still to count as a rest)
CORNER = 8.0       # (px: a view that begins this near the stage's left edge is the whole-map view)


def view(cam):
    """One camera.get answer as {cx, cy: the view's middle, l, r: its left and right edge (game px), z}, or None."""
    z, sx, sy, w, h = (cam.get(k) for k in ("zoom", "scroll_x", "scroll_y", "back_w", "back_h"))
    if None in (z, sx, sy, w, h) or not z > 1e-3:
        return None
    return dict(cx=round((sx + w / 2.0) / z, 1), cy=round((h / 2.0 - sy) / z, 1), l=round(sx / z, 1),
                r=round((sx + w) / z, 1), z=round(z, 3))


def summary(rows, back=None, dropped=0):
    """rows: [(frame, elapsed, view or None)] up to the frame the clock first counts in (its elapsed > 0; a start whose
    clock never counted has none). {"clock": it counted, "wait": frames from the whole-map view's last one to it (None: no
    such view seen; 0: the camera never left it), "stops": the rests between the two [{cx, cy, l, r, z, frames}], "back": the back buffer, "dropped"}."""
    clock = bool(rows) and (rows[-1][1] or 0) > 0
    runs = []   # (the same view for n frames on end: by frame numbers, so a missed line is no gap)
    for f, _, v in rows[:-1] if clock else rows:
        if v is None:
            continue
        if runs and runs[-1][0] == v:
            runs[-1][2] = f
        else:
            runs.append([v, f, f])
    end = rows[-1][0] if rows else 0
    span = [dict(v, frames=(runs[i + 1][1] if i + 1 < len(runs) else end) - a) for i, (v, a, _) in enumerate(runs)]
    corner = max((i for i, s in enumerate(span) if s["l"] <= CORNER and s["frames"] >= REST), default=None)
    out = dict(clock=clock, wait=None, stops=[], back=back, dropped=dropped)
    if corner is not None:
        out["stops"] = [s for s in span[corner + 1:] if s["frames"] >= REST]
        out["wait"] = end - runs[corner + 1][1] if corner + 1 < len(runs) else 0
    return out


def read(sn, st, clock=time.time):
    """The step's value: summary() of the next stage start within "seconds" (default 120); "restart": true restarts the
    running stage first (game API stage.restart, offline). None without a game API."""
    if not hasattr(sn, "api"):
        return None
    c = sn._client()
    sid = c.snapshot([("camera.get", None), ("stage.manager", None)], every=1)
    rows, began, back, dropped, t0 = [], False, None, 0, clock()
    try:
        if st.get("restart"):
            c.call("stage.restart", {})
        while not getattr(c, "closed", False):
            left = float(st.get("seconds", 120)) - (clock() - t0)
            if left <= 0:
                break
            s = c.next_snapshot(sid, timeout=min(1.0, max(0.05, left)))
            if not s:
                continue
            dropped += s.get("dropped") or 0
            d = s.get("data") or {}
            mgr, cam = ((d.get(k) or {}).get("ok") for k in ("stage.manager", "camera.get"))
            if mgr is None:
                continue
            el = mgr.get("elapsed") or 0.0
            if not began:   # (the stage before still counts, or its time stands: the new one begins at 0)
                began = el == 0
                if not began:
                    continue
            if cam and cam.get("back_w"):
                back = [cam["back_w"], cam["back_h"]]
            rows.append((s.get("frame") or 0, el, view(cam or {})))
            if el > 0:
                break
    finally:
        if not getattr(c, "closed", False):
            try:
                c.unsnapshot(sid)
            except Exception:  # noqa: BLE001  (the game may be gone: what was read stands)
                pass
    return summary(rows, back, dropped)
