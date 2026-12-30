"""hodsense part 9 (+ part 11 on the same timeline): hit and damage log. Samples every player and enemy as fast as it
can (or --hz) and prints one line per event, keyed by the stage clock (frame = elapsed * 60):

  hodsense.py hits [--seconds 10] [--hz 60] [--jsonl F] [--sound] [--quiet-samples]
      events: hit (victim, damage, hp after, attacker = whose attack box overlapped the victim's hurt box this sample
      or the one before, else "no attack box seen"; shot = whose box filed under another owner did, when one did,
      with shot_kind "object" (a shot object's: a projectile) or "record" (none: e.g. a `hitbox` rect)), heal, mp (spent/gained: subweapon_cost checks), hurt (hit lock
      on: the reaction hit's i-frames; hurt kind), kill, gone, spawn, death, respawn, pending (an enemy's incoming
      damage queued), sound on/off (--sound: the game's own audio session peak)
  hodsense.py hits --selftest

Checks it serves (the API batch): hurt_rule (damage and attacker per hit), subweapon_cost (mp events), hurt_self (a
player hit with no attack box: "no attack box seen"), kills.

Facts: enemy HP +0x98/+0x9C [code]; enemy incoming damage f32 +576 and net id u16 +552 [code sub_8224B5F0,
modloader desync.py]; player hit lock u8 +0x9A0 [code 8244BF10]; hurt kind ctrl+692 [batch]; attack boxes = the
collision records with flag 0x2 [proxy for enemies; guess for players]; stage clock manager+0x50 [game]. A sample is
not a frame: two hits inside one sample show as one hit with the summed damage [guess: sample at >= 60 Hz].
"""
import json
import time

import hodsense as hs

STAGE_MGR = 0x8291D9C8


def is_shot_obj(sn, h, tab):
    """True when handle h is a shot object (entity-table type +16 == 0x30000). tab: {} filled once per sample."""
    if not h:
        return False
    if getattr(sn, "api", None) is not None:   # (OpenHoD: stage.records gives the source's kind; see _snap_api)
        return False
    if not tab:
        tab.update(sn.table())
        tab.setdefault(0, 0)   # (marks the table read, even when empty)
    o = tab.get(h)
    return bool(o) and sn.mem.u32(o + 16) == 0x30000


def snap(sn, fr):
    if getattr(sn, "api", None) is not None:
        return _snap_api(fr)
    mem = sn.mem
    mg = mem.u32(STAGE_MGR)
    gt = mem.f32(mg + 0x50) if hs.is_ptr(mg) else float("nan")
    ents, tab = {}, {}
    for e in fr["entities"]:
        hb, _ = hs.hurt_box(e)
        # (a shot's record has the shot's own handle as source (+16) and the firer as owner (+20) [code 82484180], so it
        # is filed under the firer: these boxes tell a shot's hit from the firer's body or swing)
        fired = [r for r in e["boxes"] if r.get("owner") != r.get("src")]
        # (of those, the ones whose source is a shot object in the entity table, type +16 == 0x30000 as hs_clone.shots:
        # a real shot; the rest are boxes the exe files under another owner, e.g. an attack-shape rect from the
        # object's +396 vector (`hitbox`, a DLC base's own rect; source the enemy, no owner [code 822575F8]): resolved now, as a shot may be gone by the hit)
        objs = [r for r in fired if is_shot_obj(sn, r.get("src"), tab)] if fired else []
        d = dict(tag=e["tag"], name=e["name"], kind=e["kind"], hp=e["hp"], hurt=hb, atk=hs.attack_boxes(e),
                 shot=hs.attack_boxes(dict(boxes=fired)), shot_obj=hs.attack_boxes(dict(boxes=objs)),
                 dead=e["dead"], state=e["state"], handle=e["handle"])
        if e["kind"] == "P":
            d.update(mp=mem.f32(e["body"] + 8) if hs.is_ptr(e["body"]) else float("nan"),
                     lock=mem.u8(e["obj"] + 0x9A0),
                     hurt_kind=mem.s32(e["ctrl"] + 692) if hs.is_ptr(e["ctrl"]) else 0)
        else:
            d.update(pending=mem.f32(e["obj"] + 576), net=mem.raw(e["obj"] + 552, 2))
        ents[e["handle"]] = d
    return dict(t=fr["t"], gt=gt, ents=ents)


def _snap_api(fr):
    """snap() on hs_api.ApiSense's frame: the same dict; the per-kind extras came with the entity reads and a shot
    object is a record whose source is neither a player nor an enemy (stage.records gives a type word only for the
    owner, which is the firer)."""
    ents = {}
    for e in fr["entities"]:
        hb, _ = hs.hurt_box(e)
        fired = [r for r in e["boxes"] if r.get("owner") != r.get("src")]
        objs = [r for r in fired if r.get("src_kind") == "a"]
        d = dict(tag=e["tag"], name=e["name"], kind=e["kind"], hp=e["hp"], hurt=hb, atk=hs.attack_boxes(e),
                 shot=hs.attack_boxes(dict(boxes=fired)), shot_obj=hs.attack_boxes(dict(boxes=objs)),
                 dead=e["dead"], state=e["state"], handle=e["handle"])
        if e["kind"] == "P":
            d.update(mp=e.get("mp", float("nan")), lock=e.get("lock", 0), hurt_kind=e.get("hurt_kind", 0))
        else:
            d.update(pending=e.get("pending", float("nan")), net=e.get("net"))
        ents[e["handle"]] = d
    return dict(t=fr["t"], gt=fr.get("gt", float("nan")), ents=ents)


def attackers(victim, now, prev, boxes="atk"):
    out = []
    for s in (now, prev):
        if not s:
            continue
        for h, e in s["ents"].items():
            if h == victim["handle"] or e["kind"] == victim["kind"] and victim["kind"] == "E":
                continue
            if any(hs.overlaps(b, victim["hurt"]) for b in e[boxes]) and e["tag"] not in out:
                out.append(e["tag"])
    return out


class Timeline:
    def __init__(self, sn, sound=None):
        self.sn, self.sound, self.prev, self.prev2, self.last_hitter = sn, sound, None, None, {}

    def sample(self):
        fr = self.sn.frame(tries=1)
        cur = snap(self.sn, fr)
        evs = []
        p = self.prev
        if p:
            for h, e in cur["ents"].items():
                o = p["ents"].get(h)
                who = "%s(%s)" % (e["tag"], e["name"][:10])
                if not o:
                    evs.append(("spawn", who, dict(hp=e["hp"])))
                    continue
                if hs.fin(o["hp"], e["hp"]) and e["hp"] < o["hp"]:
                    by = attackers(e, cur, p) or attackers(e, self.prev2, None)
                    if not by:      # (a read between the per-frame clear and refill sees no boxes: read again)
                        by = attackers(e, snap(self.sn, self.sn.frame(tries=3)), None)
                    self.last_hitter[h] = by
                    d = dict(damage=round(o["hp"] - e["hp"], 2), hp=e["hp"], by=",".join(by) or "no attack box seen")
                    shot = attackers(e, cur, p, "shot") or attackers(e, self.prev2, None, "shot")
                    if shot:        # (only then: whose shot's box overlapped)
                        d["shot"] = ",".join(shot)
                        # ("object": a shot object's box (a projectile) overlapped; "record": only a box the exe filed
                        # under another owner, no shot object's, e.g. a `hitbox` rect: an attack box, not a shot)
                        obj = attackers(e, cur, p, "shot_obj") or attackers(e, self.prev2, None, "shot_obj")
                        d["shot_kind"] = "object" if obj else "record"
                    evs.append(("hit", who, d))
                elif hs.fin(o["hp"], e["hp"]) and e["hp"] > o["hp"]:
                    evs.append(("heal", who, dict(amount=round(e["hp"] - o["hp"], 2), hp=e["hp"])))
                if e["kind"] == "P":
                    if hs.fin(o["mp"], e["mp"]) and abs(e["mp"] - o["mp"]) >= 0.5:
                        evs.append(("mp", who, dict(change=round(e["mp"] - o["mp"], 2), mp=e["mp"])))
                    if e["lock"] and not o["lock"]:
                        evs.append(("hurt", who, dict(hit_lock=1, hurt_kind=e["hurt_kind"], state=e["state"])))
                    elif e["hurt_kind"] != o["hurt_kind"] and e["hurt_kind"]:
                        evs.append(("hurt", who, dict(hurt_kind=e["hurt_kind"], state=e["state"])))
                    if hs.fin(o["hp"], e["hp"]) and o["hp"] > 0 >= e["hp"]:
                        evs.append(("death", who, dict(by=",".join(self.last_hitter.get(h, [])) or "?")))
                    if hs.fin(o["hp"], e["hp"]) and o["hp"] <= 0 < e["hp"]:
                        evs.append(("respawn", who, dict(hp=e["hp"])))
                else:
                    if hs.fin(e["pending"]) and e["pending"] > 0 and not (hs.fin(o["pending"]) and o["pending"] > 0):
                        evs.append(("pending", who, dict(damage=e["pending"])))
                    died = (hs.fin(o["hp"], e["hp"]) and o["hp"] > 0 >= e["hp"]) or (e["dead"] and not o["dead"])
                    if died:
                        evs.append(("kill", who, dict(by=",".join(self.last_hitter.get(h, [])) or "?")))
            for h, o in p["ents"].items():
                if h not in cur["ents"]:
                    evs.append(("gone", "%s(%s)" % (o["tag"], o["name"][:10]),
                                dict(last_hp=o["hp"], by=",".join(self.last_hitter.get(h, [])) or "-")))
        if self.sound:
            peak, ev = self.sound.sample()
            cur["peak"] = peak
            if ev:
                evs.append(("sound", "pid %d" % self.sound.pid, dict(what=ev)))
        self.prev2, self.prev = self.prev, cur
        return cur, evs


def fmt_ev(cur, ev):
    kind, who, d = ev
    f = "f%d" % round(cur["gt"] * 60) if hs.fin(cur["gt"]) else "f?"
    return "%9.3f %-7s %-6s %-20s %s" % (cur["t"] % 1000, f, kind, who, " ".join(
        "%s=%s" % (k, ("%.1f" % v) if isinstance(v, float) else v) for k, v in d.items()))


def cmd(args, sn):
    snd = None
    if args.sound:
        import hs_sound
        snd = hs_sound.SoundTrack(hs_sound.Meter(), args.pid)
    tl = Timeline(sn, snd)
    out = open(args.jsonl, "a", encoding="utf-8") if args.jsonl else None
    end, every, n_ev = time.time() + args.seconds, 1.0 / args.hz, 0
    while time.time() < end:
        t0 = time.time()
        cur, evs = tl.sample()
        for ev in evs:
            print(fmt_ev(cur, ev), flush=True)
            n_ev += 1
        if out and (evs or args.quiet_samples is False):
            out.write(json.dumps(dict(t=cur["t"], gt=cur["gt"], peak=cur.get("peak"),
                                      events=[dict(kind=k, who=w, **d) for k, w, d in evs],
                                      ents={e["tag"]: dict(hp=e["hp"], dead=e["dead"]) for e in cur["ents"].values()}),
                                 default=str) + "\n")
        time.sleep(max(0.0, every - (time.time() - t0)))
    print("%d events in %.0f s" % (n_ev, args.seconds))
    return 0


def selftest():
    import hs_sound
    m, a = hs.synth()
    sn = hs.Sense(m)
    mg = 0x52000000
    m.blocks[mg] = bytes(0x110)
    m.put(STAGE_MGR, ">I", mg)
    tl = Timeline(sn, hs_sound.SoundTrack(hs_sound.FakeMeter([0, 0.5, 0.5, 0, 0, 0, 0]), 99))
    seen = []

    def step(gt):
        m.put(mg + 0x50, ">f", gt)
        cur, evs = tl.sample()
        seen.extend((k, w.split("(")[0], d) for k, w, d in evs)
        return evs
    step(1.0)
    # the zombie's attack box (700-736) overlaps a player hurt box moved to x 720; player loses 30 HP, hit lock on
    m.put(a["P"] + 0x8D4, ">f", 720.0)
    rec = 0x45006000
    m.put(rec + 0x40 + 8, ">4f", 716.0, 696.0, 724.0, 735.0)
    m.put(a["PB"] + 4, ">f", 290.0)
    m.put(a["P"] + 0x9A0, ">B", 1)
    step(1.1)
    assert ("hit", "P1", dict(damage=30.0, hp=290.0, by="E9")) in seen, seen
    assert any(k == "hurt" and w == "P1" for k, w, _ in seen), seen
    assert any(k == "sound" for k, _, _ in seen), seen
    # an attack box the zombie owns whose source is another object, no shot (a `hitbox` rect): shot, kind "record"; then
    # that source a shot object in the table (type +16 == 0x30000), as 82484180 files a projectile: kind "object"
    m.put(rec + 0x200 + 16, ">I", 0x000B000B)
    m.put(a["PB"] + 4, ">f", 280.0)
    step(1.12)
    assert ("hit", "P1", dict(damage=10.0, hp=280.0, by="E9", shot="E9", shot_kind="record")) in seen, seen
    shot = 0x41004000
    m.blocks[shot] = bytes(0x100)
    m.put(shot + 16, ">I", 0x30000)
    m.put(0x40100000 + 11 * 16, ">II", 0x000B000B, shot)
    m.put(a["PB"] + 4, ">f", 270.0)
    step(1.14)
    assert ("hit", "P1", dict(damage=10.0, hp=270.0, by="E9", shot="E9", shot_kind="object")) in seen, seen
    m.put(rec + 0x200 + 16, ">I", 0x00070009)
    m.put(0x40100000 + 11 * 16, ">II", 0, 0)
    # MP spent (a subweapon), then the zombie dies with no attack box seen; then it is removed
    m.put(a["PB"] + 8, ">f", 50.0)
    m.put(a["Z"] + 0x98, ">f", 0.0)
    step(1.2)
    assert ("mp", "P1", dict(change=-10.0, mp=50.0)) in seen, seen
    assert ("hit", "E9", dict(damage=50.0, hp=0.0, by="no attack box seen")) in seen, seen
    assert any(k == "kill" and w == "E9" for k, w, _ in seen), seen
    m.put(0x40100000 + 9 * 16, ">II", 0, 0)
    step(1.3)
    assert any(k == "gone" and w == "E9" for k, w, _ in seen), seen
    lines = [fmt_ev(dict(t=0.0, gt=1.1), ("hit", "P1(player1)", dict(damage=30.0, hp=290.0, by="E9")))]
    assert lines[0].split()[1] == "f66", lines
    print("hits: ok (%d events: hit+attacker, hurt, mp, kill, gone, sound on the same timeline)" % len(seen))
    return 0
