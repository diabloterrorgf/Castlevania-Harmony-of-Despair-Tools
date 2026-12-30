"""hodsense part: the stage's enemy spawners (`read spawners`), and a watch for their respawns.

A spawner keeps a pool of children. When one is dying (+0x1D2, the byte poison_kill waits for) the game's spawner step
82249EF8 marks its slot waiting, draws a point in the spawn box, starts a 3-5 s timer (3.0 at 821BE748, 5.0 at 821D8700) and, on the host of an online
stage, sends type 16 (one entry per slot drawn in that step); at 0 the child is put on the point. The receiver 82249C80
writes an entry's point and timer into the same slot of the guest's spawner: the first entry's only in the game's own
code, every entry's on OpenHoD since 2026-12-20 (spawner-msg). The point stays in the slot until
the next draw. Layouts, all [code] (the recompiled functions, 2026-12-15):
  enemy manager *(0x8291D8F4): +668 / +672 begin / end of the spawners' handles (made in 8224C8B8; found by 8224B730)
  spawner: +196 x1, +200 y1, +204 x2, +208 y2 (f32), +212 respawns done, +216 total (0 = no limit), +224 used up,
           +240 / +244 begin / end of the slot pointers, +252 id (what type 16 names)
  slot: +0 child's handle, +4 waiting (u8), +8 timer (f32, s), +12 / +16 the point (f32)
A guest may draw a point of its own too (the step runs on every machine, only the send is the host's), and the stage's
random numbers are shared: equal points alone don't prove the message. Nor do whole tenths (wired(), what the wire carries): the drawn points were
whole pixels in every run of 2026-12-15."""
import struct
import time

import hodsense as hs

ENEMY_MANAGER = 0x8291D8F4


def _ptrs(mem, a):
    """The u32 words of the vector whose begin / end pointers are at a / a + 4 ([] when it is empty or not sane)."""
    return [w for (w,) in struct.iter_unpack(">I", hs.vector(mem, a) or b"")]


def spawners(sn):
    """[{id, obj, box, respawns, total, slots: [{idx, waiting, timer, x, y, child: {handle, name, x, y, hp, dead}}]}] of
    the running stage, None when there is no enemy manager."""
    mem = sn.mem
    mgr = mem.u32(ENEMY_MANAGER)
    if not mgr:
        return None
    table = dict(sn.table())
    ents = {e["handle"]: e for e in sn.entities()}
    out = []
    for h in _ptrs(mem, mgr + 668):
        o = table.get(h)
        if not o:
            continue
        slots = []
        for i, s in enumerate(_ptrs(mem, o + 240)):
            c = ents.get(mem.u32(s))
            slots.append(dict(idx=i, waiting=mem.u8(s + 4), timer=mem.f32(s + 8), x=mem.f32(s + 12), y=mem.f32(s + 16),
                              child={k: c[k] for k in ("handle", "name", "x", "y", "hp", "dead")} if c else None))
        out.append(dict(id=mem.u32(o + 252), obj=o, box=[mem.f32(o + a) for a in (196, 200, 204, 208)],
                        respawns=mem.u32(o + 212), total=mem.u32(o + 216), slots=slots))
    return out


def watch(sn, seconds, every_ms=20, clock=time.time, sleep=time.sleep):
    """{"spawners": the last read, "respawns": [..]}: each slot that goes from waiting to not waiting within seconds,
    {t, spawner, idx, x, y (its point), child (read again 0.1 s later: the read that finds the respawn takes the child
    before the slot, so it can still hold the old place)}. It ends at the first read that finds a respawn. A slot that is not waiting at the start has to be seen waiting first: start this within the 3 s a child
    stays away at least."""
    end, was, got, cur = clock() + seconds, {}, [], None
    while True:
        cur = spawners(sn)
        for sp in cur or []:
            for s in sp["slots"]:
                k = (sp["id"], s["idx"])
                if was.get(k) and not s["waiting"]:
                    got.append(dict(t=clock(), spawner=sp["id"], idx=s["idx"], x=s["x"], y=s["y"], child=s["child"]))
                was[k] = s["waiting"]
        if got:
            sleep(0.1)
            now = {(sp["id"], s["idx"]): s["child"] for sp in spawners(sn) or [] for s in sp["slots"]}
            for r in got:
                r["child"] = now.get((r["spawner"], r["idx"]))
        if got or clock() >= end:
            return dict(spawners=cur, respawns=got)
        sleep(every_ms / 1000.0)


def read(sn, st):
    """The read step: the list, or with "seconds" the watch's dict. None outside a stage."""
    if not st.get("seconds"):
        return spawners(sn)
    v = watch(sn, float(st["seconds"]), float(st.get("every_ms", 20)))
    return v if v["spawners"] is not None else None


def wired(v):
    """True when coordinate v is a whole number of tenths within f32 precision (below 8192 px): what a position is after
    the wire. A drawn one passes too when it is a whole pixel, as every one seen so far: no proof of the message."""
    return abs(v * 10 - round(v * 10)) <= 0.0062
