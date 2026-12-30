"""hodsense part 10: per-instance reads and a desync snapshot across instances (mi_harness game_mi instances or any
OpenHoD.exe processes). Reads only; never brings a window to the front.

  hodsense.py instances                       every running OpenHoD.exe: pid, exe folder, presence, session,
                                              local player number, players and enemies count
  hodsense.py multi [--pids A B ..] [--tol 16] [--save F.json]
                                              one snapshot per instance taken back to back, then every field compared:
                                              stage, clock gap, players by number (x/y, HP, state), enemies by net id
                                              (HP, x/y, dead); DIFF lines, last line PASS (no diff) / FAIL
  hodsense.py multi --selftest

Every instance's guest is at host 0x1_0000_0000 + G in its own process [data ctrlmem/desync.py].
Facts: presence GameData+0x1013, chapter +4035, difficulty +4036 [code FAST_PLAY]; online path flag u8 GameData+19280
[code title / SP page]; session object *(0x829034E0 + 32) [code 82441B00: is-host is a virtual call on it, so host vs
join is not read: [guess] the host's local player number is 0]; local u32 entity+0x930 == 1 [code 8245CCE8]; player
number +0x938 [proxy]; enemy net id u16 +552, HP +0x98/+0x9C, incoming damage f32 +576 [code sub_8224B5F0, desync.py].
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import time

import hodsense as hs
import hs_slots

SESSION = 0x829034E0 + 32


def processes(name=None):
    """[(pid, exe path)] of the games that run (name: of the processes with that image name) (Win32 EnumProcesses; no shell)."""
    psapi, k32 = ctypes.WinDLL("psapi"), ctypes.WinDLL("kernel32")
    arr = (wt.DWORD * 4096)()
    got = wt.DWORD()
    psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(got))
    names = {n.lower() for n in ([name] if name else hs_slots.game_names())}
    out = []
    k32.OpenProcess.restype = wt.HANDLE
    for pid in arr[:got.value // 4]:
        h = k32.OpenProcess(0x1000, False, pid)     # (PROCESS_QUERY_LIMITED_INFORMATION)
        if not h:
            continue
        buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) and \
                os.path.basename(buf.value).lower() in names:
            out.append((pid, buf.value))
        k32.CloseHandle(h)
    return out


def snapshot(sn, label=""):
    mem = sn.mem
    s = dict(label=label, t=time.time(), presence=mem.u8(hs.GAME_STATE + 0x1013), chapter=mem.u8(hs.GAME_STATE + 4035),
             difficulty=mem.u8(hs.GAME_STATE + 4036), online=mem.u8(hs.GAME_STATE + 19280),
             session=mem.u32(SESSION) != 0, clock=None, players={}, enemies={})
    mg = mem.u32(0x8291D9C8)
    if hs.is_ptr(mg):
        s["clock"] = mem.f32(mg + 0x50)
        if s["chapter"] == 0xFF and 0xFF < mem.u32(mg + 0x0C) < 0xFFFFFFFF:   # (a list position past the byte: the running one)
            s["chapter"] = mem.u32(mg + 0x0C)
    for slot, (e, ctrl, body) in hs.cm.players(sn.m).items():
        num = mem.s32(e + 0x938)
        s["players"][num] = dict(slot=slot, local=mem.s32(e + 0x930), x=mem.f32(e + 0x8D4), y=hs.player_feet(mem, e),
                                 hp=mem.f32(body + 4) if hs.is_ptr(body) else float("nan"),
                                 state=mem.s32(ctrl + 572) if hs.is_ptr(ctrl) else -1)
    for h, o in sn.table():
        if not mem.u32(o + 8) & 4:
            continue
        d = mem.raw(o + 552, 2)
        net = int.from_bytes(d, "big") if d else 0xFFFF
        if net == 0xFFFF:
            continue
        rec = mem.u32(o + 0xC0)
        s["enemies"][net] = dict(name=mem.cstr(rec + 0x50) if hs.is_ptr(rec) else "?", hp=mem.f32(o + 0x98),
                                 hpmax=mem.f32(o + 0x9C), pending=mem.f32(o + 576), x=mem.f32(o + 0x58),
                                 y=mem.f32(o + 0x5C), dead=mem.u8(o + 0x17))
    s["local"] = [n for n, p in s["players"].items() if p["local"] == 1]
    return s


def fmt(s):
    return ("%s presence=%d ch=%d diff=%d online=%d session=%s clock=%s local=%s players=%s enemies=%d" % (
        s["label"], s["presence"], s["chapter"], s["difficulty"], s["online"], "yes" if s["session"] else "no",
        "%.2f" % s["clock"] if s["clock"] is not None and hs.fin(s["clock"]) else "-", s["local"],
        sorted(s["players"]), len(s["enemies"])))


def compare(snaps, tol=16.0):
    """DIFF lines over the same fields of every snapshot (the first is the reference)."""
    out = []
    if len(snaps) < 2:
        return ["only %d instance" % len(snaps)]
    ref = snaps[0]
    for s in snaps[1:]:
        tag = "%s vs %s" % (ref["label"], s["label"])
        for k in ("presence", "chapter", "difficulty", "online"):
            if ref[k] != s[k]:
                out.append("DIFF %s: %s %s != %s" % (tag, k, ref[k], s[k]))
        if ref["clock"] is not None and s["clock"] is not None and hs.fin(ref["clock"], s["clock"]):
            gap = abs(ref["clock"] - s["clock"]) - abs(ref["t"] - s["t"])
            if gap > 1.0:
                out.append("DIFF %s: stage clocks %.2f / %.2f (%.1f s apart beyond the read gap)" % (
                    tag, ref["clock"], s["clock"], gap))
        for n in sorted(set(ref["players"]) | set(s["players"])):
            a, b = ref["players"].get(n), s["players"].get(n)
            if not a or not b:
                out.append("DIFF %s: player %d only on %s" % (tag, n, ref["label"] if a else s["label"]))
                continue
            if hs.fin(a["x"], a["y"], b["x"], b["y"]) and (abs(a["x"] - b["x"]) > tol or abs(a["y"] - b["y"]) > tol):
                out.append("DIFF %s: player %d at %.0f,%.0f / %.0f,%.0f" % (tag, n, a["x"], a["y"], b["x"], b["y"]))
            if hs.fin(a["hp"], b["hp"]) and abs(a["hp"] - b["hp"]) > 1.0:
                out.append("DIFF %s: player %d hp %.0f / %.0f" % (tag, n, a["hp"], b["hp"]))
            if a["state"] != b["state"]:
                out.append("NOTE %s: player %d state %d / %d (a remote copy may lag a frame)" % (
                    tag, n, a["state"], b["state"]))
            if (a["local"] == 1) and (b["local"] == 1):
                out.append("DIFF %s: player %d is local on both" % (tag, n))
        for n in sorted(set(ref["enemies"]) | set(s["enemies"])):
            a, b = ref["enemies"].get(n), s["enemies"].get(n)
            if not a or not b:
                e = a or b
                out.append("DIFF %s: enemy #%d %s only on %s" % (tag, n, e["name"], ref["label"] if a else s["label"]))
                continue
            if hs.fin(a["hp"], b["hp"]) and abs(a["hp"] - b["hp"]) > 1.0:
                pend = " (pending %.0f / %.0f)" % (a["pending"], b["pending"]) if (a["pending"] or b["pending"]) else ""
                out.append("DIFF %s: enemy #%d %s hp %.0f / %.0f%s" % (tag, n, a["name"], a["hp"], b["hp"], pend))
            if a["name"] != b["name"] or (hs.fin(a["hpmax"], b["hpmax"]) and abs(a["hpmax"] - b["hpmax"]) > 1.0):
                out.append("DIFF %s: enemy #%d is %s %.0f / %s %.0f" % (tag, n, a["name"], a["hpmax"], b["name"],
                                                                         b["hpmax"]))
            if bool(a["dead"]) != bool(b["dead"]):
                out.append("DIFF %s: enemy #%d %s dead %d / %d" % (tag, n, a["name"], a["dead"], b["dead"]))
            if hs.fin(a["x"], a["y"], b["x"], b["y"]) and (abs(a["x"] - b["x"]) > tol or abs(a["y"] - b["y"]) > tol):
                out.append("DIFF %s: enemy #%d %s at %.0f,%.0f / %.0f,%.0f" % (tag, n, a["name"], a["x"], a["y"],
                                                                               b["x"], b["y"]))
    return out


def open_all(pids):
    out = []
    for pid in pids:
        out.append((pid, hs.Sense(hs.cm.Live(pid))))
    return out


def cmd(args, sn=None):
    pids = args.pids or [p for p, _ in processes()]
    if not pids:
        print("FAIL: no OpenHoD.exe running")
        return 1
    paths = dict(processes())
    snaps = []
    for pid, s in open_all(pids):
        sp = snapshot(s, "pid%d" % pid)
        snaps.append(sp)
        if args.cmd == "instances":
            print("%s  %s" % (fmt(sp), os.path.dirname(paths.get(pid, "?"))))
    if args.cmd == "instances":
        return 0
    for sp in snaps:
        print(fmt(sp))
    diffs = compare(snaps, args.tol)
    print("\n".join(diffs) if diffs else "no differences")
    if args.save:
        json.dump(snaps, open(args.save, "w"), indent=0, default=str)
    bad = [d for d in diffs if not d.startswith("NOTE")]
    empty = [sp["label"] for sp in snaps if sp["presence"] not in (4, 5) or not sp["players"]]
    if len(snaps) < 2 or empty:
        print("INCONCLUSIVE multi: %d instance(s); not in a stage with players: %s" % (len(snaps), empty or "-"))
        return 2
    print(("PASS" if not bad else "FAIL") + " multi: %d instances, %d differences" % (len(snaps), len(bad)))
    return 0 if not bad else 1


def selftest():
    m1, a1 = hs.synth()
    m2, a2 = hs.synth()
    for m in (m1, m2):
        m.blocks[hs.GAME_STATE] = bytes(20000)
        m.put(hs.GAME_STATE + 0x1013, ">B", 5)
    for m, a in ((m1, a1), (m2, a2)):
        m.put(a["Z"] + 552, ">H", 7)
    s1, s2 = snapshot(hs.Sense(m1), "A"), snapshot(hs.Sense(m2), "B")
    assert s1["players"][0]["hp"] == 320.0 and s1["enemies"][7]["name"] == "zombi", s1
    assert compare([s1, s2]) == [], compare([s1, s2])
    m2.put(a2["Z"] + 0x98, ">f", 38.0)
    m2.put(a2["Z"] + 576, ">f", 12.0)
    m2.put(a2["P"] + 0x8D4, ">f", 340.0)
    d = compare([s1, snapshot(hs.Sense(m2), "B")])
    assert d == ["DIFF A vs B: player 0 at 300,736 / 340,736",
                 "DIFF A vs B: enemy #7 zombi hp 50 / 38 (pending 0 / 12)"], d
    live = processes()
    print("multi: ok (snapshot, compare; %d OpenHoD.exe running now)" % len(live))
    return 0
