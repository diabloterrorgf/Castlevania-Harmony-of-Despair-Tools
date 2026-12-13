"""hodsense part 12: `hodsense.py run KIT` - a game check from a kit file, end to end, with no judgement calls:
set up (copy, kit, level, mods: hs_setup.py) -> launch -> goto -> act -> check -> record PASS/FAIL rows into a results
file (one appended section) and, when this PC's config names one, a status index (only the rows the kit names, one
line each, in place), then stop the game by its own PID. Paths in a kit file are relative to the kit file; this PC's
paths (games folder, lock file, results files, the player's own ROMs as "$source:NAME") live only in
hodsense.local.json beside hodsense.py (or --config FILE), so kit files can be shared.

  hodsense.py run KIT.json [--launch L1,L2] [--cases ID,..] --lock-ok [--holder TEXT]   live (user's OK + test lock)
  hodsense.py run KIT.json --attach [--pid N]         steps against a game already running (still needs --lock-ok)
  hodsense.py run KIT.json --plan                      what it would do (set-up, steps, checks); touches nothing
  hodsense.py run --check [KIT ..]                     validate kit files (default: every *.json in config kits_dir)
  hodsense.py run --coverage [KIT ..]                  per kit: cases judged by reads/logs, by eyes, by the user
  --no-record | --results FILE --index FILE           where results go (default: config results/index, else the run folder)
  --video | --record PATH                              an MP4 of every case (as if the kit said "record": true);
                                                       PATH: a folder, or F.mp4 (one case and window: that file, else
                                                       F_<case>[_i<n>].mp4)

KIT FILE (JSON; full reference in tools/hodsense/KITS.md):
  {"kit": "...", "title": "...", "checklist": "CHECKLIST.md",
   "status_rows": {"<TEST_STATUS_INDEX Feature cell>": ["case id", ..]},
   "setup": {copy, source, kit, proxy, prepare, level, mods, save_patch, env, start, attach},   (hs_setup.py)
   "case_mod": {"next": "RS", "run": "LS", "order": ["case title", ..], "log": "proxy",
                "run_re": "GC RUN {n} {title}"},            (mods whose cases are picked with one button, run with another)
   "launches": [{"id": "L1", "title": "...", "setup": {overrides}, "cases": [
       {"id": "GI1", "title": "...", "needs": "user|two-pc|eyes" (optional: not machine-run),
        "steps": [{VERB: ARG, ...}, ..], "expect": [{KIND: ..}, ..], "skip_if": [{"log": .., "re": ..}]}]}]}
  "record": true on the kit, a launch or a case (the nearest one wins): a video of each case with the game's own
  sound, one MP4 per case and game window next to the run's results (<launch>_<case>[_i<n>].mp4, hs_record.py);
  "clips": [{as, when, pre, post, max, question, ask, label}] on a recorded case: review clips, only the pieces to
  watch/hear, cut at read-triggered times into <run>/review/<question>.mp4 + REVIEW.md (hs_clips.py)
STEP VERBS: hs "goto character" (any hodsense command, in process; must PASS unless "ok_rc": [0, 1]) | press BTN
  (menu press, >= 1 s apart) | probe BTN (+times, gap s: a mod's own probe key, not a game ability) | pad "U+X:120,_:40" (timed holds, gameplay) | hold BTN + ms | sleep S | wait COND
  (+timeout) | read status|save|ctrl|scene|ui|drops|frame|mem|file|banks (+fields/addr/type/path, "as"; mem + "size" N:
  N raw bytes as a hex string, compared in an expr by slicing [2*from:2*to]) | watch ctrl|status
  (+fields, seconds, every_ms, with_pad "D+X:120,D:300" played meanwhile, "as") | hits S ("as") | meter S (+hz, "as") | fps S (+window as_is|minimized,
  "as": the game's frames a second from the stage clock, the window minimized first without focus; hs_fps.py) | mark NAME | shot NAME | kitcase TITLE |
  box LINE (sandbox agent) | box_pad STEPS | box_logs | box_hs "status" (a hodsense command run in the box on the
  box's game, through the agent's `hs` line; same rc rules as hs) | ml PATH (+body, loader host|box, "as") |
  run [argv] ("as") | end_stage S (or true = 5 s: the stage times up S s from now, the game's own time-up path; a
  guest write: the stage manager's limit float, only while it runs) | boss_hp V (the one huge-HP boss's HP := V,
  only lowering) | remove_enemy NAME (the one live non-boss enemy so named: its delete byte, removed without dying)
  | poison_kill NAME [+"vt": hex] (the one live enemy so named: HP 1 and a due poison tick, the game's tick kills it;
  these four are hodsense's only guest writes, each refused unless its one target matches). A read step with "on": "box" reads the box's
  game instead (any kind but file).
  Multi-instance launches (setup.instances, N game copies on this PC; hs_mi.py): inst_hs CMD + inst N | inst_pad SEQ +
  inst N | windows S (+sheet NAME) | with_inst_hs {"N": CMD} on hs/inst_hs/watch (+with_as, with_ok_rc, with_wait);
  logs inst<N>_proxy / inst<N>_game.
EXPECT KINDS: {"log": proxy|game|box_proxy|box_game|path:REL, "re": .. or "text": "literal words", "min": 1, "absent": false, "since": MARK,
  "as": NAME} | {"expr": "python over the case's vars + helpers", "what": "..", "show": "a value to write down"} | {"eyes": "what to look at",
  "shot": NAME} (a LOOK row: the runner never judges a picture).
Helpers in expr: approx(a, b, tol), bursts(meter, thr=None) -> [(start_s, length_s)], values(watch, field),
  owned(save, item) -> copies, equipped(save, char, slot), mastery(save, char, index) -> points (None: the read
  had no mastery words), item(name) -> global id, n(log_as) -> match count,
  first(log_as) -> first match's groups, enemies(frame[, alive_only]) -> living enemies of a read frame,
  player_in(frame, slot) -> that player's entity, alive_at_end(play) -> the game still read at the play's end (the
  "no crash" check), end_snap(play) -> that end snapshot, None if the game was gone (a play step whose game was
  gone also FAILS by itself), flight(act_cast_line) -> the thrown box's last frame, the collision cells under and
  ahead of it and whether it ended early (hs_act.parse_flight), plus len abs min max all any sorted round set list int float str sum range dict zip enumerate tuple.
Results: PASS / FAIL / SKIP (a skip_if line, e.g. "SKIP/ERR" for a call not in the build) / LOOK (every read and
log check passed; a shot still needs eyes) / NEEDS (case marked needs: user/two-pc; not run)."""
import contextlib
import json
import os
import re
import shlex
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if "__compiled__" in globals():   # (compiled into hodtools: the modules sit in tools/, this folder holds the data)
    HERE = os.path.join(HERE, "hodsense")
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
KITDIR = [os.getcwd()]   # (the folder of the kit file in use: kit paths, `run` steps and path: logs are relative to it)


def _cfg(key):
    import hs_setup
    return hs_setup.CFG.get(key)


def kits_dir():
    return _cfg("kits_dir")


def runs_dir():
    return _cfg("runs_dir") or os.path.join(KITDIR[0], "runs")


def sandbox_dir():
    d = _cfg("sandbox_dir")
    if not d:
        raise RuntimeError("two-PC steps need \"sandbox_dir\" (the Windows Sandbox kit) in hodsense.local.json")
    return d


def box_wav(name, timeout=180.0):
    """A capture the box's game made (`listen --detach --wav C:/share/out/audio/NAME`), as the host sees it. The box
    writes the WAV only when its capture ends (renamed into place whole, an older one removed at the start), so this
    waits for it up to `timeout` s rather than read a file that is not there yet."""
    p = os.path.join(sandbox_dir(), "share", "out", "audio", name)
    end = time.time() + timeout
    while not os.path.isfile(p) and time.time() < end:
        time.sleep(1.0)
    if not os.path.isfile(p):
        raise RuntimeError("the box's capture %s did not appear within %.0f s" % (name, timeout))
    return {"wav": p}


def kit_base(kit):
    """Where a kit's relative paths start: the kit file's folder, or its "base" (relative to that folder)."""
    d = os.path.dirname(os.path.abspath(kit["_path"]))
    return os.path.normpath(os.path.join(d, kit.get("base") or "."))


def kit_path(p):
    return p if os.path.isabs(p) else os.path.join(KITDIR[0], p)

STEP_VERBS = {"hs", "press", "probe", "pad", "hold", "sleep", "wait", "read", "watch", "hits", "meter", "mark", "shot",
              "kitcase", "box", "box_pad", "box_logs", "box_hs", "ml", "run", "listen", "end_stage"}
STEP_KEYS = {"as", "timeout", "fields", "seconds", "every_ms", "hz", "ms", "addr", "type", "path", "body", "loader",
             "ok_rc", "times", "gap", "player", "what", "char", "items", "on", "with_pad", "with_box_pad", "with_hs", "with_box_hs", "box_as",
             "box_ok_rc", "box_wait", "tag", "name", "parts", "side", "size",
             "near"}   # (near: read dlc / shots picks the enemy nearest a game x, a copy beside its control for clips)
READ_KINDS = {"dlc", "shots", "enemies", "status", "save", "ctrl", "scene", "ui", "drops", "frame", "mem", "file", "banks", "music", "text", "prompt", "handles",
              "files", "cues"}   # (cues: the game's cue slots, which name each play asked for: hs_sound.cues)
EXPECT_KINDS = {"log", "expr", "eyes"}
EXPECT_KEYS = {"re", "text", "min", "absent", "since", "as", "what", "shot", "max", "show"}
LOG_SOURCES = {"proxy", "game", "box_proxy", "box_game"}
CASE_KEYS = {"id", "title", "steps", "expect", "skip_if", "needs", "note", "record", "clips", "size"}   # (clips: hs_clips.py; size: [w, h] | "native")
NEEDS = {"user", "two-pc", "eyes", "build", "learn"}   # (learn: a menu edge or field the first live run must find)

# end_stage: the stage's own time-up [game TIME_LIMIT.md 2.2-3, 2026-11-29: limit = elapsed + 6 -> HUD 0:00.00 6 s later,
# manager flags + 0x400, result +0x4C = -1]. The only guest write hodsense makes: one float, the manager's limit.
STAGE_MGR, MGR_STATE, MGR_ELAPSED, MGR_LIMIT, MGR_RUNNING = 0x8291D9C8, 0x04, 0x50, 0x64, 3
END_STAGE_DEFAULT, END_STAGE_MAX = 5, 600

# multi-instance kits (N game copies on this PC, setup.instances): inst_hs / inst_pad / windows, with_inst_hs, logs
# inst<n>_proxy / inst<n>_game [hs_mi.py, docs/research/MULTI_INSTANCE_GAMESENSE.md]
INST_VERBS = {"inst_hs", "inst_pad", "windows", "inst_stop", "netem"}
INST_LOG_RE = re.compile(r"^(inst[1-6]_(proxy|game)|room)$")   # (room: hs_mi's room server log)
STEP_VERBS |= INST_VERBS
STEP_KEYS |= {"inst", "with_inst_pad", "with_inst_hs", "with_as", "with_ok_rc", "with_wait", "sheet"}


def end_stage(m, seconds=END_STAGE_DEFAULT):
    """Makes the running stage time up `seconds` from now: writes elapsed + seconds into the stage manager's limit
    (+0x64, big-endian float) and nothing else. m: a ctrlmem reader with write (Live, or hodsense's MemImage).
    (ok, text)."""
    import math
    import struct

    def rd(a, fmt):
        d = m.read(a, 4)
        return struct.unpack(fmt, d)[0] if d and len(d) == 4 else None
    mgr = rd(STAGE_MGR, ">I")
    if not mgr:
        return False, "no stage manager (*%08X is 0 or unreadable): not in a stage" % STAGE_MGR
    state = rd(mgr + MGR_STATE, ">I")
    if state != MGR_RUNNING:
        return False, "stage manager %08X state %s, not 3 (running): nothing written" % (mgr, state)
    el, lim = rd(mgr + MGR_ELAPSED, ">f"), rd(mgr + MGR_LIMIT, ">f")
    if el is None or not math.isfinite(el) or el < 0:
        return False, "elapsed (+0x50) %r is not a clock: nothing written" % el
    if lim is None or not math.isfinite(lim) or lim <= 0:
        return False, "limit (+0x64) %r is not a finite limit: nothing written" % lim
    new = struct.pack(">f", el + float(seconds))
    if not hasattr(m, "write"):
        return False, "this reader can't write guest memory (a snapshot)"
    m.write(mgr + MGR_LIMIT, new)
    if m.read(mgr + MGR_LIMIT, 4) != new:
        return False, "limit write at %08X did not hold" % (mgr + MGR_LIMIT)
    return True, "stage manager %08X: limit %.2f -> %.2f s (elapsed %.2f; time-up in %g s)" % (
        mgr, lim, struct.unpack(">f", new)[0], el, seconds)


# boss_hp / remove_enemy (2026-12-07, boss_checks AB5b / AB4b): two more bounded guest writes, each on the ONE live enemy
# the step names (refused, nothing written, when none or several match). Enemy object [code]: +0x98 HP (float; the
# game's damage lowers it: 82241300 / the stand-in's 82253B50 apply the pending damage +576 to it), +0x9C max HP, +0xEC
# the boss byte, +0x17 (+23) the delete byte (the enemy manager frees an object with it set: ENEMY_AI.md "obj+23 = 1
# (delete)"; Dracula's minion sweep 8224C2B0 removes non-bosses this way: ANY_ENEMY_BOSS.md section 1), +0x1D2 (+466)
# dying.
#   boss_hp V      the one live boss-byte enemy whose max HP is >= BOSS_HP_MIN_MAX: HP := V (1 <= V < its HP; only
#                  lowers). For a huge-HP boss's death and clear in a bounded run; its max HP stays.
#   remove_enemy N the one live enemy named N (EnemyParam name, as hodsense reads it) with no boss byte: +23 := 1, the
#                  game's own removal without dying (as the minion sweep does; never a boss, which the sweep keeps).
ENEMY_HP, ENEMY_BOSS, ENEMY_DELETE, ENEMY_DYING = 0x98, 0xEC, 0x17, 0x1D2
BOSS_HP_MIN_MAX = 100000
STEP_VERBS |= {"boss_hp", "remove_enemy"}


def _live_enemies(sn):
    import hodsense as hs
    return [e for e in sn.entities() if e["kind"] == "E" and not e["dead"] and hs.fin(e["hp"]) and e["hp"] > 0]


def boss_hp(sn, value):
    """Sets the one huge-HP boss's HP to value (see above). sn: a hodsense Sense whose reader can write. (ok, text)."""
    import struct
    m = sn.m
    cands = [e for e in _live_enemies(sn) if sn.mem.u8(e["obj"] + ENEMY_BOSS) == 1 and
             (e["hpmax"] or 0) >= BOSS_HP_MIN_MAX]
    if len(cands) != 1:
        return False, "%d live boss-byte enemies with max HP >= %d (one wanted): nothing written %s" % (
            len(cands), BOSS_HP_MIN_MAX, [(e["name"], e["hp"], e["hpmax"]) for e in cands][:4])
    e = cands[0]
    if not 1 <= value < e["hp"]:
        return False, "%s HP %.0f: %g would not lower it (1 <= V < HP): nothing written" % (e["name"], e["hp"], value)
    if not hasattr(m, "write"):
        return False, "this reader can't write guest memory (a snapshot)"
    new = struct.pack(">f", float(value))
    m.write(e["obj"] + ENEMY_HP, new)
    if m.read(e["obj"] + ENEMY_HP, 4) != new:
        return False, "HP write at %08X did not hold" % (e["obj"] + ENEMY_HP)
    return True, "%s %s (object %08X): HP %.0f -> %g of %.0f" % (e["tag"], e["name"], e["obj"], e["hp"], value,
                                                                e["hpmax"])


def remove_enemy(sn, name):
    """Sets the delete byte +23 of the one live, non-boss enemy named name (see above). (ok, text)."""
    m = sn.m
    cands = [e for e in _live_enemies(sn) if str(e["name"]).lower() == str(name).lower()]
    if len(cands) != 1:
        return False, "%d live enemies named %r (one wanted): nothing written" % (len(cands), name)
    e = cands[0]
    if sn.mem.u8(e["obj"] + ENEMY_BOSS) or sn.mem.u8(e["obj"] + ENEMY_DYING):
        return False, "%s %s has the boss byte or is dying: nothing written (the game's sweep keeps bosses)" % (
            e["tag"], e["name"])
    if not hasattr(m, "write"):
        return False, "this reader can't write guest memory (a snapshot)"
    m.write(e["obj"] + ENEMY_DELETE, b"\x01")
    if m.read(e["obj"] + ENEMY_DELETE, 1) != b"\x01":
        return False, "delete byte write at %08X did not hold" % (e["obj"] + ENEMY_DELETE)
    return True, "%s %s (object %08X, HP %.0f): delete byte +23 set (removed without dying)" % (
        e["tag"], e["name"], e["obj"], e["hp"])


# poison_kill (2026-12-08, reserve 169, C-proxy-boss-copy-picks / C-proxy-dra3-walk): ends ONE live enemy through the
# game's own poison tick, for a form a fight can't reach (Dracula's 1st form: T-sense-air-hunt-high-head). The generic
# per-frame enemy step 822417E0 [code] (called at the end of a boss form's own vt+0x1C: Dracula's fighter 82272F60 and
# x1dr01 8227B1B8, after they apply the pending damage +0x240): +0x210 poison time and +0x214 tick timer -= dt;
# +0x210 < 0 clears the poison byte +0x20C; with +0x20C set, not dying (+0x1D2) and +0x214 < 0: HP -= 1.0 and +0x214 =
# 1.0 (both the float at 82102FDC), and HP <= 0 calls vt+0x5C (generic kill 822404D8: vt+0x98(0) -> for both Dracula
# forms 824CCC48, a tail call of vt+0x88, their death start / change; then +0x1D2 = 1, HP 0). No boss-byte test on
# that path [code]. Writes: HP := 1 (only when it is above 1), +0x210 := 2.0, +0x214 := 0.0, then +0x20C := 1 (no
# poison effect object +0x224 is made: none is read on the tick). Then it watches up to POISON_WAIT s for +0x1D2.
#   poison_kill N [vt V]  the one live enemy named N (and, with "vt", whose vtable word is V, hex: Dracula's controller
#                         and his fighter are both named x1dr00) that is not dying.
ENEMY_POISON, ENEMY_POISON_T, ENEMY_POISON_TICK = 0x20C, 0x210, 0x214
POISON_WAIT = 4.0
STEP_VERBS |= {"poison_kill"}
STEP_KEYS |= {"vt"}


def poison_kill(sn, name, vt=None, wait=POISON_WAIT, sleep=None):
    """Ends the one live enemy named name (vtable vt, hex, when given) through the game's poison tick (see above).
    (ok, text): ok when its dying byte +0x1D2 is set within wait s."""
    import struct
    import time
    m = sn.m
    cands = [e for e in _live_enemies(sn) if str(e["name"]).lower() == str(name).lower() and
             (vt is None or sn.mem.u32(e["obj"]) == int(str(vt), 16))]
    if len(cands) != 1:
        return False, "%d live enemies named %r%s (one wanted): nothing written %s" % (
            len(cands), name, " with vtable %s" % vt if vt is not None else "",
            [(e["tag"], "%08X" % (sn.mem.u32(e["obj"]) or 0)) for e in _live_enemies(sn)
             if str(e["name"]).lower() == str(name).lower()][:4])
    e = cands[0]
    o = e["obj"]
    if sn.mem.u8(o + ENEMY_DYING):
        return False, "%s %s is dying already: nothing written" % (e["tag"], e["name"])
    if not hasattr(m, "write"):
        return False, "this reader can't write guest memory (a snapshot)"
    writes = []
    if e["hp"] > 1.0:
        writes.append((o + ENEMY_HP, struct.pack(">f", 1.0)))
    writes += [(o + ENEMY_POISON_T, struct.pack(">f", 2.0)), (o + ENEMY_POISON_TICK, struct.pack(">f", 0.0)),
               (o + ENEMY_POISON, b"\x01")]
    for a, b in writes:
        m.write(a, b)
    t0 = time.time()
    sleep = sleep or time.sleep
    while True:
        dying = sn.mem.u8(o + ENEMY_DYING)
        if dying or time.time() - t0 >= wait:
            break
        sleep(0.1)
    hp = sn.mem.f32(o + ENEMY_HP)
    txt = "%s %s (object %08X, vtable %08X): HP %.0f -> 1, poison tick due" % (
        e["tag"], e["name"], o, sn.mem.u32(o) or 0, e["hp"])
    if dying:
        return True, txt + "; dying byte +0x1D2 set by the game (HP now %s)" % hp
    return False, txt + "; no death within %g s (HP now %s, poison byte %s)" % (wait, hp, sn.mem.u8(o + ENEMY_POISON))


STEP_KEYS |= {"until", "tries"}   # (press X until a wait condition holds: Runner.press_until)
STEP_VERBS |= {"fps"}             # (the game's frames a second, window as is or minimized: hs_fps.py)
STEP_KEYS |= {"window"}


class KitError(Exception):
    pass


# ------------------------------------------------------------------------------------------------ kit files
def load_kit(path):
    try:
        k = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise KitError("%s: %s" % (path, e))
    errs = validate(k)
    if errs:
        raise KitError("%s:\n  %s" % (path, "\n  ".join(errs)))
    k["_path"] = path
    return k


def validate(k):
    errs, ids = [], set()
    for key in ("kit", "title", "launches"):
        if key not in k:
            errs.append("missing top-level %r" % key)
    if "base" in k and (not isinstance(k["base"], str) or os.path.isabs(k["base"])):
        errs.append("base must be a folder relative to the kit file")
    cm = k.get("case_mod")
    if cm:
        if cm.get("pick_re") and "{n}" not in cm["pick_re"]:
            errs.append("case_mod.pick_re must contain {n}")
        for key in ("next", "run", "order", "run_re"):
            if key not in cm:
                errs.append("case_mod needs %r" % key)
        if "{n}" not in cm.get("run_re", "{n}"):
            errs.append("case_mod.run_re must contain {n}")
    for li, ln in enumerate(k.get("launches") or []):
        if "id" not in ln or "cases" not in ln:
            errs.append("launch %d needs id and cases" % li)
            continue
        import hs_mi   # (setup.instances, inst steps and inst logs: their own rules)
        errs += hs_mi.validate_launch(k, ln)
        import hs_setup
        errs += hs_setup.keep_alive_errs(dict(k.get("setup") or {}, **(ln.get("setup") or {})).get("keep_alive"),
                                         "%s: setup" % ln["id"])
        for c in ln["cases"]:
            cid = c.get("id")
            where = "%s/%s" % (ln["id"], cid)
            if not cid or cid in ids:
                errs.append("%s: missing or repeated case id" % where)
            ids.add(cid)
            for key in c:
                if key not in CASE_KEYS:
                    errs.append("%s: unknown case key %r" % (where, key))
            if c.get("needs") and c["needs"] not in NEEDS:
                errs.append("%s: needs must be one of %s" % (where, ", ".join(sorted(NEEDS))))
            marks = {"case", "launch"}
            for st in c.get("steps") or []:
                verbs = [v for v in st if v in STEP_VERBS]
                if len(verbs) != 1:
                    errs.append("%s: a step needs exactly one verb of %s: %s" % (where, sorted(STEP_VERBS), st))
                    continue
                v = verbs[0]
                for key in st:
                    if key != v and key not in STEP_KEYS:
                        errs.append("%s: step %s: unknown key %r" % (where, v, key))
                if v == "read" and st["read"] not in READ_KINDS:
                    errs.append("%s: read %r: one of %s" % (where, st["read"], sorted(READ_KINDS)))
                if "on" in st and (v != "read" or st["on"] != "box" or st.get("read") == "file"):
                    errs.append("%s: \"on\": \"box\" goes only on a read step (not file)" % where)
                if v == "watch" and st["watch"] not in ("ctrl", "status", "music", "cues", "dlc"):
                    errs.append("%s: watch is ctrl, status, music, cues or dlc" % where)
                if ("until" in st or "tries" in st) and (v != "press" or not st.get("until")):
                    errs.append("%s: until / tries go only on a press step, with until" % where)
                if ("with_pad" in st or "with_box_pad" in st) and v != "watch":
                    errs.append("%s: with_pad / with_box_pad go only on a watch step" % where)
                if v == "listen" and (not st.get("as") or not (st["listen"] in ("start", "stop") or (
                        isinstance(st["listen"], (int, float)) and st["listen"] > 0))):
                    errs.append("%s: listen is \"start\", \"stop\" or seconds, with \"as\"" % where)
                if v == "fps" and not (isinstance(st["fps"], (int, float)) and not isinstance(st["fps"], bool)
                                       and 1 <= st["fps"] <= 600 and st.get("window", "as_is") in ("as_is", "minimized")):
                    errs.append("%s: fps is seconds (1-600), window as_is or minimized" % where)
                if "window" in st and v != "fps":
                    errs.append("%s: window goes only on an fps step" % where)
                if v == "end_stage" and not (st["end_stage"] is True or (
                        isinstance(st["end_stage"], (int, float)) and not isinstance(st["end_stage"], bool)
                        and 0 < st["end_stage"] <= END_STAGE_MAX)):
                    errs.append("%s: end_stage is seconds (0 < S <= %d) or true (%d s)" % (where, END_STAGE_MAX,
                                                                                         END_STAGE_DEFAULT))
                if v == "boss_hp" and not (isinstance(st["boss_hp"], (int, float)) and not isinstance(
                        st["boss_hp"], bool) and 1 <= st["boss_hp"] < BOSS_HP_MIN_MAX):
                    errs.append("%s: boss_hp is the HP to set (1 <= V < %d)" % (where, BOSS_HP_MIN_MAX))
                if v == "remove_enemy" and not (isinstance(st["remove_enemy"], str) and st["remove_enemy"].strip()):
                    errs.append("%s: remove_enemy is an enemy name" % where)
                if v == "poison_kill" and not (isinstance(st["poison_kill"], str) and st["poison_kill"].strip()):
                    errs.append("%s: poison_kill is an enemy name" % where)
                if "vt" in st and (v != "poison_kill" or not (isinstance(st["vt"], str) and
                                                               re.fullmatch(r"[0-9A-Fa-f]{8}", st["vt"]))):
                    errs.append("%s: vt (8 hex digits, a vtable word) goes only on a poison_kill step" % where)
                if v == "kitcase":
                    if not cm:
                        errs.append("%s: kitcase needs a case_mod block" % where)
                    elif st["kitcase"] not in cm.get("order", []):
                        errs.append("%s: kitcase %r is not in case_mod.order" % (where, st["kitcase"]))
                if "scale" in st and (v != "shot" or isinstance(st["scale"], bool) or not isinstance(
                        st["scale"], (int, float)) or not 0.05 <= st["scale"] <= 1.0):
                    errs.append("%s: scale (0.05-1.0) goes only on a shot step" % where)
                if v == "mark":
                    marks.add(st["mark"])
                if "with_box_hs" in st and v not in ("hs", "watch"):
                    errs.append("%s: with_box_hs goes only on an hs or a watch step" % where)
                if "with_hs" in st and v != "watch":
                    errs.append("%s: with_hs goes only on a watch step" % where)
                for v2 in (v, "with_box_hs", "with_hs"):
                    if v2 not in st or (v2 not in ("hs", "box_hs", "with_box_hs", "with_hs")):
                        continue
                    argv = shlex.split(st[v2])
                    if not argv or argv[0] in ("run",):
                        errs.append("%s: %s step %r" % (where, v, st[v]))
                    elif argv[0] == "play":   # (a folded check's hooks: events and commands as play parses them)
                        import hs_play
                        for i, x in enumerate(argv):
                            try:
                                if x == "--snap" and i + 1 < len(argv):
                                    hs_play.parse_event(argv[i + 1])
                                elif x == "--at" and i + 1 < len(argv):
                                    hs_play.parse_at(argv[i + 1])
                            except SystemExit as e:
                                errs.append("%s: %s" % (where, e))
                        if "--no-fight" in argv:   # (play's default --until is clear, which needs a fight)
                            u = next((x[8:] for x in argv if x.startswith("--until=")), None) or next(
                                (argv[i + 1] for i, x in enumerate(argv[:-1]) if x == "--until"), "clear")
                            try:
                                hs_play.check_no_fight(u, True)
                            except SystemExit as e:
                                errs.append("%s: %s" % (where, e))
            for e in (c.get("expect") or []) + (c.get("skip_if") or []):
                kinds = [x for x in e if x in EXPECT_KINDS]
                if len(kinds) != 1:
                    errs.append("%s: an expect needs exactly one of %s: %s" % (where, sorted(EXPECT_KINDS), e))
                    continue
                for key in e:
                    if key not in EXPECT_KINDS and key not in EXPECT_KEYS:
                        errs.append("%s: expect: unknown key %r" % (where, key))
                if "log" in e:
                    src = e["log"]
                    if src not in LOG_SOURCES and not src.startswith("path:") and not INST_LOG_RE.match(src):
                        errs.append("%s: log source %r" % (where, src))
                    if ("re" in e) == ("text" in e):
                        errs.append("%s: a log expect needs re or text (one of them)" % where)
                    elif "re" in e:
                        try:
                            re.compile(e["re"])
                        except re.error as x:
                            errs.append("%s: bad re %r: %s" % (where, e["re"], x))
                    if e.get("since") and e["since"] not in marks:
                        errs.append("%s: since %r is no mark of this case" % (where, e["since"]))
                if "expr" in e:
                    try:
                        compile(e["expr"], "<expect>", "eval")
                    except SyntaxError as x:
                        errs.append("%s: expr %r: %s" % (where, e["expr"], x))
                if "show" in e:
                    try:
                        compile(e["show"], "<show>", "eval")
                    except SyntaxError as x:
                        errs.append("%s: show %r: %s" % (where, e["show"], x))
            if not c.get("needs") and not c.get("steps") and not c.get("expect"):
                errs.append("%s: no steps, no expect and no needs" % where)
            if "clips" in c:   # (review clips cut from the case's video at read times: hs_clips.py)
                errs += __import__("hs_clips").validate(c["clips"], where, {st.get("as") for st in c.get("steps") or []})
    if ((k.get("launches") or [{}])[0].get("setup") or {}).get("reuse"):
        errs.append("the first launch can't reuse a copy")
    for feat, cids in (k.get("status_rows") or {}).items():
        for cid in cids:
            if cid not in ids:
                errs.append("status_rows %r names unknown case %r" % (feat[:40], cid))
    return errs


# LOOK shots (user, 2026-12-12: "100% for all LOOK shots"): a shot an eyes expect cites is taken at the full window
# (scale 1); a shot no eyes expect cites keeps its navigation/state size (a shot step 0.5, overlay's own 0.5).
LOOK_SCALE, NAV_SCALE = 1.0, 0.5
SHOT_CMDS = ("overlay", "burst", "msgbox")   # (msgbox NAME: the native message box's picture, setup data none)
STEP_KEYS |= {"scale"}   # (a shot step's own scale: {"shot": NAME, "scale": 0.5})
STEP_KEYS |= {"names"}   # (read enemies: only these enemy names)
_BURST_FRAME_RE = re.compile(r"(.+)_\d{2}_\d{2}")


def look_names(k):
    """The shot names the kit's eyes expects cite (a burst frame NAME_KK_II also names its burst NAME)."""
    out = set()
    for ln in k.get("launches") or []:
        for c in ln.get("cases") or []:
            for e in c.get("expect") or []:
                n = e.get("shot") if "eyes" in e else None
                if isinstance(n, str) and n:
                    out.add(n)
                    m = _BURST_FRAME_RE.fullmatch(n)
                    if m:
                        out.add(m.group(1))
    return out


def _shot_cmds(argv):
    """The overlay / burst commands in one hodsense argv: [(index or None, its argv)]; index None = the argv itself,
    else a play hook token EVENT=COMMAND (`--at "boss=overlay NAME"`)."""
    out = [(None, argv)] if argv[:1] and argv[0] in SHOT_CMDS else []
    for i, x in enumerate(argv[1:], 1):
        if "=" in x and not x.startswith("-"):
            try:
                sub = shlex.split(x.split("=", 1)[1])
            except ValueError:
                continue
            if sub[:1] and sub[0] in SHOT_CMDS:
                out.append((i, sub))
    return out


def _cmd_scale(sub):
    """A shot command's --scale (float), or None when it gives none."""
    for j, x in enumerate(sub):
        if x == "--scale" and j + 1 < len(sub):
            try:
                return float(sub[j + 1])
            except ValueError:
                return None
        if x.startswith("--scale="):
            try:
                return float(x[8:])
            except ValueError:
                return None
    return None


def look_cmd(s, names):
    """An hs command string with `--scale 1` added to each overlay / burst that names a LOOK shot and gives no --scale
    (an explicit --scale is kept: run --check warns about it). Unchanged (the same string) when nothing applies."""
    if not names or not isinstance(s, str) or not any(c in s for c in SHOT_CMDS):
        return s
    try:
        argv = shlex.split(s)
    except ValueError:
        return s
    changed = False
    for i, sub in _shot_cmds(argv):
        if len(sub) > 1 and sub[1] in names and _cmd_scale(sub) is None:
            if i is None:
                argv += ["--scale", "1"]
            else:
                argv[i] += " --scale 1"
            changed = True
    return shlex.join(argv) if changed else s


LOOK_CMD_KEYS = ("hs", "box_hs", "inst_hs", "with_hs", "with_box_hs")


def look_step(st, names):
    """A step with its LOOK shot commands at full scale (look_cmd), or the same step when nothing changes."""
    new = dict(st)
    for key in LOOK_CMD_KEYS:
        if key in st:
            new[key] = look_cmd(st[key], names)
    if isinstance(st.get("with_inst_hs"), dict):
        new["with_inst_hs"] = {n: look_cmd(v, names) for n, v in st["with_inst_hs"].items()}
    return new if new != st else st


def look_scale_warnings(k):
    """`run --check` WARN lines (never a failure): an eyes expect that names no shot, or cites one that a step takes
    at a scale below 1 (an explicit {"shot", "scale"} or `--scale`), or one no step of the kit takes."""
    taken = {}   # name -> [scale or None (the default: LOOK_SCALE once cited)]
    for ln in k.get("launches") or []:
        for c in ln.get("cases") or []:
            for st in c.get("steps") or []:
                if isinstance(st.get("shot"), str):
                    taken.setdefault(st["shot"], []).append(st.get("scale"))
                if isinstance(st.get("sheet"), str):   # (hs_mi's windows sheet: mictl's own full-size grabs)
                    taken.setdefault(st["sheet"], []).append(None)
                strs = [st[x] for x in LOOK_CMD_KEYS if isinstance(st.get(x), str)]
                strs += [v for v in (st.get("with_inst_hs") or {}).values() if isinstance(v, str)] \
                    if isinstance(st.get("with_inst_hs"), dict) else []
                for s in strs:
                    try:
                        argv = shlex.split(s)
                    except ValueError:
                        continue
                    for _, sub in _shot_cmds(argv):
                        if len(sub) > 1:
                            taken.setdefault(sub[1], []).append(_cmd_scale(sub))
    out = []
    for ln in k.get("launches") or []:
        for c in ln.get("cases") or []:
            where = "%s/%s" % (ln.get("id"), c.get("id"))
            for e in c.get("expect") or []:
                if "eyes" not in e:
                    continue
                n = e.get("shot")
                if not n:
                    out.append("%s: eyes %r names no shot (a LOOK needs a named full-scale shot)" % (
                        where, str(e["eyes"])[:60]))
                    continue
                m = _BURST_FRAME_RE.fullmatch(n)
                sc = taken.get(n, []) + (taken.get(m.group(1), []) if m else [])
                if not sc:
                    out.append("%s: eyes shot %r is taken by no step of this kit (its scale can't be checked)" % (
                        where, n))
                low = sorted({x for x in sc if x is not None and float(x) < 1.0})
                if low:
                    out.append("%s: eyes shot %r is taken at scale %s (a LOOK shot is scale 1: drop the scale)" % (
                        where, n, ", ".join("%g" % x for x in low)))
    return out


def kit_files(paths):
    if paths:
        return paths
    d = kits_dir()
    if not d or not os.path.isdir(d):
        raise SystemExit("name the kit files, or set \"kits_dir\" in hodsense.local.json")
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json"))


def classify(case):
    """auto (reads/logs only), auto+look, look (only eyes), needs-<x> (not machine-run)."""
    if case.get("needs"):
        return "needs-" + case["needs"]
    ex = case.get("expect") or []
    eyes = any("eyes" in e for e in ex)
    machine = any("log" in e or "expr" in e for e in ex) or any("hs" in s or "kitcase" in s for s in case.get("steps") or [])
    return "auto+look" if machine and eyes else "auto" if machine else "look" if eyes else "auto"


def coverage(paths, out=print):
    tot = {}
    for p in kit_files(paths):
        k = load_kit(p)
        cnt = {}
        for ln in k["launches"]:
            for c in ln["cases"]:
                cnt[classify(c)] = cnt.get(classify(c), 0) + 1
        n = sum(cnt.values())
        out("%-28s %3d cases: %s" % (k["kit"], n, ", ".join("%s %d" % kv for kv in sorted(cnt.items()))))
        for kk, v in cnt.items():
            tot[kk] = tot.get(kk, 0) + v
    n = sum(tot.values()) or 1
    auto = tot.get("auto", 0)
    mach = auto + tot.get("auto+look", 0)
    out("TOTAL %d cases: %s" % (sum(tot.values()), ", ".join("%s %d" % kv for kv in sorted(tot.items()))))
    out("machine-judged %d%% (no eyes at all %d%%); not machine-run yet (learn/build/eyes/user/two-pc) %d%%"
        % (round(100 * mach / n), round(100 * auto / n),
           round(100 * sum(v for kk, v in tot.items() if kk.startswith("needs")) / n)))
    return tot


# ------------------------------------------------------------------------------------------------ helpers for expr
def text_re(text):
    """A hand-written "text" expect: the literal words, any run of whitespace between them matches any whitespace."""
    return r"\s+".join(re.escape(w) for w in text.split())


def approx(a, b, tol=0.01):
    return a is not None and b is not None and abs(a - b) <= tol


def bursts(m, thr=None, min_len=0.1):
    """[(start s, length s)] of the meter samples above thr (default: the quiet level, the 20th percentile, +0.1)."""
    ts, ps = m.get("t") or [], m.get("p") or []
    if not ps:
        return []
    if thr is None:
        thr = sorted(ps)[len(ps) // 5] + 0.1
    out, start = [], None
    for t, p in zip(ts + [None], ps + [0.0]):
        if p > thr and start is None:
            start = t
        elif p <= thr and start is not None:
            end = t if t is not None else ts[-1]
            if end - start >= min_len:
                out.append((round(start - ts[0], 3), round(end - start, 3)))
            start = None
    return out


def values(watch, field):
    """The distinct values of a field in a watch, in order (a frame sequence in short)."""
    out = []
    for s in watch or []:
        v = s.get(field)
        if not out or out[-1] != v:
            out.append(v)
    return out


def _item_id(name):
    if isinstance(name, int):
        return name
    import hs_save
    try:
        return int(hs_save.find_item(name))
    except SystemExit as e:              # (find_item ends a CLI run; in an expect it is a KeyError)
        raise KeyError(str(e))


def at_state(watch, state, field):
    """A watched field's value at the first sample in a state (None if the watch never saw that state)."""
    return next((smp.get(field) for smp in watch or () if smp.get("state") == state), None)


def owned(save, name):
    o = (save or {}).get("owned", {})
    v = o.get(_item_id(name)) or o.get(str(_item_id(name)))
    return v[0] if v else 0


def equipped(save, char, slot):
    e = (save or {}).get("equipped", {})
    ids = e.get(char) or e.get(str(char)) or []
    return ids[slot] if slot < len(ids) else None


def mastery(save, char, index):
    """A character's mastery points for skill index 0-49 (its index within the item kind: sub-weapon, glyph, spirit,
    beast) in a `read save`; 0 for a character with none; None when the save read had no mastery words."""
    m = (save or {}).get("mastery")
    if m is None:
        return None
    pts = m.get(char) or m.get(str(char)) or []
    return pts[index] if 0 <= index < len(pts) else 0


def hurt(frame, tag="P1"):
    """(box (l, t, r, b), source) of an entity's hurt box in a `read frame`: source list (the game's registered box),
    default (the player's default box) or guess; (None, None) if the tag is not there."""
    import hodsense as hs
    e = next((x for x in (frame or {}).get("entities", []) if x["tag"] == tag), None)
    return hs.hurt_box(e) if e else (None, None)


def size(box):
    return (round(box[2] - box[0], 1), round(box[3] - box[1], 1)) if box else None


def mean(m):
    """Mean peak of a `meter` step's samples (0.0 for none)."""
    ps = (m or {}).get("p") or []
    return sum(ps) / len(ps) if ps else 0.0


def has_seq(xs, pat, tol=0.1):
    """True when xs holds pat as a run of neighbours, each within tol (burst lengths in order)."""
    for i in range(len(xs) - len(pat) + 1):
        if all(abs(xs[i + j] - p) <= tol for j, p in enumerate(pat)):
            return True
    return False


def worn(save, name):
    """True when any character's loadout in a `read save` holds the item."""
    gid = _item_id(name)
    return any(gid in ids for ids in ((save or {}).get("equipped") or {}).values())


def enemies(frame, alive_only=True):
    """Enemies in a `read frame` (host or box): [entity], only the living ones (hp > 0, no dead/dying bits) unless
    alive_only is False."""
    es = [e for e in (frame or {}).get("entities", []) if e.get("kind") == "E"]
    return [e for e in es if not e.get("dead") and (e.get("hp") or 0) > 0] if alive_only else es


def player_in(frame, slot):
    """A player's entity in a `read frame` by slot number (P1 = 1), or None."""
    return next((e for e in (frame or {}).get("entities", []) if e.get("kind") == "P" and e.get("slot") == slot), None)


def _ev_is(ev, want):
    return want is None or ev == want or ev.startswith(want + ":")


def snaps(lines, ev=None):
    """A folded play step's snapshots (`play --snap EVENT`, its output lines as the step's var): [dict], those of one
    event when ev is given ("kill" also matches "kill:NAME"; "room:3" only room 3)."""
    out = []
    for ln in lines or []:
        p = ln.strip().split(" ", 2)
        if len(p) == 3 and p[0] == "snap" and _ev_is(p[1], ev):
            try:
                out.append(json.loads(p[2]))
            except ValueError:
                pass
    return out


def snap(lines, ev):
    """The first snapshot of an event in a folded play step's lines, or None."""
    return (snaps(lines, ev) or [None])[0]


def cap_time(sn, cap):
    """Seconds into a `listen` capture at which a play snapshot was taken (its wall time - the capture's cap_t0)."""
    return sn["wall"] - cap["cap_t0"]


def reached_at(lines, cap, name):
    """cap_time of the first play snapshot (any event) whose player stands in the same room (map area) as an enemy of
    that name, or None. That is the boss rules' own "a player reached the stage boss" in a stage with map areas
    (hodproxy bossrules.h player_near)."""
    for sn in sorted(snaps(lines), key=lambda d: d["wall"]):
        if sn.get("room") and any(e["name"] == name and e.get("room") == sn["room"] for e in sn.get("enemies", [])):
            return cap_time(sn, cap)
    return None


def cap_cut(cap, a, b):
    """The part of a capture from a to b seconds (clipped to it)."""
    r = cap["rate"]
    return {"rate": r, "pcm": cap["pcm"][max(0, int(a * r)) * 2:max(0, int(b * r)) * 2]}


def track_scores(cap, track, a, b, win=2.0):
    """find_in's score of every win-second window (1 s steps) of the capture lying wholly inside a..b seconds; empty
    when no window fits (so max() of it raises and the expect fails)."""
    import hs_audio
    a, b = max(0.0, a), min(b, len(cap["pcm"]) / 2.0 / cap["rate"])
    ref = hs_audio.read_wav(track) if isinstance(track, str) else track
    out = []
    while a + win <= b + 1e-6:
        out.append(hs_audio.find_in(cap_cut(cap, a, a + win), ref, seconds=win - 0.01)["score"])
        a += 1.0
    return out


def mean_rms(cap, a, b):
    """RMS (0..1) of the capture from a to b seconds; None when that stretch is under 1 s."""
    import hs_audio
    part = cap_cut(cap, a, b)
    sec = len(part["pcm"]) / 2.0 / part["rate"]
    return hs_audio.loudness(part, window=sec)[0] if sec >= 1.0 else None


GONE_REASON = "game memory unreadable"   # (hs_play.GONE_REASON)


def game_gone(lines):
    """True when the game closed or crashed during a play step: its end snapshot reads kind 'unreadable' (or none),
    or the verdict line says so. A gone game reads as no player, no enemies and no clock, so check this, not those."""
    sn = snap(lines, "end")
    if sn is not None and sn.get("kind") in (None, "unreadable"):
        return True
    return any(str(ln).startswith(("PASS play", "FAIL play", "GAVE UP play")) and
               (GONE_REASON in str(ln) or "screen: unreadable" in str(ln)) for ln in lines or [])


def end_snap(lines):
    """The play's end snapshot when the game was still there (stage, result, loading, title or menu), else None."""
    return None if game_gone(lines) else snap(lines, "end")


def alive_at_end(lines):
    """The play reached its end snapshot and the game still read then: a kit's "no crash" check."""
    return end_snap(lines) is not None


def hooks_ran(lines, ev=None):
    """A folded play step's hook commands (`play --at EVENT=COMMAND`): [{event, cmd, rc, last}] (rc None: skipped)."""
    out = []
    for ln in lines or []:
        m = re.match(r"\s*hook (\S+): (.*) -> (?:rc (\S+): (.*)|skipped .*)$", ln)
        if m and _ev_is(m.group(1), ev):
            rc = m.group(3)
            out.append(dict(event=m.group(1), cmd=m.group(2), rc=int(rc) if rc and rc.lstrip("-").isdigit() else None,
                            last=m.group(4) or ""))
    return out


def meter_series(lines):
    """A play step's sound meter (`play --meter HZ`): {t, p} like a `meter` step's value (for bursts()), or None."""
    for ln in reversed(lines or []):
        s = ln.strip()
        if s.startswith("meter {"):
            try:
                d = json.loads(s[6:])
                return {"t": d["t"], "p": d["p"]}
            except (ValueError, KeyError):
                return None
    return None


def hook_json(lines, ev=None):
    """The values of a play step's `read KIND` hooks (`--at "EVENT=read music"`): each hook's last line as JSON, in
    order (None for a hook that failed, was skipped or printed no JSON)."""
    out = []
    for h in hooks_ran(lines, ev):
        try:
            out.append(json.loads(h["last"]) if h["rc"] == 0 else None)
        except ValueError:
            out.append(None)
    return out


def bosses(sn):
    """The boss-flagged enemies of a play snapshot (or [])."""
    return [e for e in (sn or {}).get("enemies", []) if e.get("boss")]


def play_ok(lines):
    """A play step's verdict line starts with PASS."""
    return any(str(ln).startswith("PASS play") for ln in lines or [])


def subst(v, vars_):
    """"$name" / "$name.key" in a step's string arguments -> that var (a value read by an earlier step)."""
    if isinstance(v, str) and v.startswith("$") and len(v) > 1:
        name, *keys = v[1:].split(".")
        if name not in vars_:
            raise KeyError("no var %r for %s" % (name, v))
        cur = vars_[name]
        for k in keys:
            cur = cur[int(k)] if isinstance(cur, (list, tuple)) else cur[k]
        return cur
    if isinstance(v, list):
        return [subst(x, vars_) for x in v]
    if isinstance(v, dict):
        return {k: subst(x, vars_) for k, x in v.items()}
    return v


EXPR_BUILTINS = {"len": len, "abs": abs, "min": min, "max": max, "all": all, "any": any, "sorted": sorted,
                 "round": round, "bool": bool, "set": set, "list": list, "int": int, "float": float, "str": str, "sum": sum,
                 "range": range, "dict": dict, "zip": zip, "enumerate": enumerate, "tuple": tuple, "isinstance": isinstance,
                 "True": True, "False": False, "None": None}


# ------------------------------------------------------------------------------------------------ backends
def box_answer(reply):
    """The agent's `hs` reply (one JSON line {"rc", "out"}) -> (rc, lines); an agent error line is rc 2."""
    try:
        d = json.loads(reply)
        return int(d["rc"]), list(d["out"])
    except (ValueError, TypeError, KeyError):
        return 2, [str(reply)]


def _int_keys(d):
    """JSON turns int keys (item ids in a save read) into strings: back to ints."""
    return {int(k) if isinstance(k, str) and k.lstrip("-").isdigit() else k: v for k, v in d.items()}


READ_STEP_KEYS = ("read", "fields", "addr", "type", "player", "size", "names")


def box_read_value(box_hs, st):
    """A read step on the box's game: `hodsense.py read KIND --step JSON` there; its last line is the JSON value."""
    step = {k: st[k] for k in READ_STEP_KEYS if k in st}
    rc, lines = box_hs(["read", st["read"], "--step", json.dumps(step)])
    if rc != 0 or not lines:
        return None
    try:
        return json.loads(lines[-1], object_hook=_int_keys)
    except ValueError:
        return None


def read_state(sn, st, pl):
    return Runner.read_sense(sn, st, pl)


_OUT_LOCK, _OUT_LOCAL, _OUT_USERS = threading.Lock(), threading.local(), [0]


class _ThreadOut:
    """sys.stdout while a capture() is open: a capturing thread writes to its own buffer, every other thread to the
    real stdout. (contextlib.redirect_stdout swaps one global: two threads' swaps could leave a buffer installed, and
    all later output was lost.)"""

    def __init__(self, real):
        self.real = real

    def _to(self):
        buf = getattr(_OUT_LOCAL, "buf", None)
        return self.real if buf is None else buf

    def write(self, s):
        return self._to().write(s)

    def flush(self):
        self._to().flush()

    def __getattr__(self, name):
        return getattr(self.real, name)


@contextlib.contextmanager
def capture(buf):
    """This thread's print output goes into buf."""
    with _OUT_LOCK:
        if not isinstance(sys.stdout, _ThreadOut):
            sys.stdout = _ThreadOut(sys.stdout)
        _OUT_USERS[0] += 1
    prev = getattr(_OUT_LOCAL, "buf", None)
    _OUT_LOCAL.buf = buf
    try:
        yield buf
    finally:
        _OUT_LOCAL.buf = prev
        with _OUT_LOCK:
            _OUT_USERS[0] -= 1
            if not _OUT_USERS[0] and isinstance(sys.stdout, _ThreadOut):
                sys.stdout = sys.stdout.real


class LiveBackend:
    """The real game: hodsense reads on its PID, the paddaemon pad, its log files, the sandbox agent (two-PC kits)."""

    def __init__(self, pid, logs, player=1, pad="127.0.0.1:47615", base="100000000"):
        import hodsense as hs
        self.find_pid = None   # (setup launch_by modloader: the game shows only after a kit step starts it)
        self.ml_url = None     # (and `ml` steps for the host go to the kit's own Mod Loader)
        self.hs_mod, self.pid, self.logs, self.player, self.pad_s, self.base = hs, pid, logs, player, pad, base
        self._pad = None
        self.meter = None
        self.shots_dir = None   # (the run's own pictures folder: set by Runner.run_case; every hs command gets --shots-dir)

    @property
    def pid(self):
        if not self._pid and self.find_pid:
            self._pid = self.find_pid()
            if not self._pid:
                raise RuntimeError("no game yet: the kit's Mod Loader has not started one (a step before this must)")
        return self._pid

    @pid.setter
    def pid(self, v):
        self._pid = v

    def sense(self):
        import ctrlmem as cm
        return self.hs_mod.Sense(cm.Live(self.pid, int(self.base, 16)))

    def pad(self):
        if self._pad is None:
            host, _, port = self.pad_s.rpartition(":")
            self._pad = self.hs_mod.Pad((host or "127.0.0.1", int(port)))
        return self._pad

    def press(self, btn, hold_ms=100):
        self.hs_mod.menu_press(self.pad(), btn, hold_ms)

    def hold(self, btns, ms):
        p = self.pad()
        p.hold(btns)
        time.sleep(ms / 1000.0)
        p.hold([])

    def pad_seq(self, seq):
        for b, ms in self.hs_mod.parse_seq(seq):
            self.pad().hold([] if b in ("_", "") else b.split("+"))
            time.sleep(ms / 1000.0)
        self.pad().hold([])

    def hs(self, argv):
        """One hodsense command in process: (exit code, output lines)."""
        import io
        buf = io.StringIO()
        full = ["--pid", str(self.pid), "--pad", self.pad_s, "--base", self.base, "--player", str(self.player)] + argv
        if self.shots_dir:
            full = ["--shots-dir", self.shots_dir] + full
        if self._pad is not None:        # (hodsense opens its own pad connection: give the daemon a free socket)
            self._pad.close()
            self._pad = None
        try:
            with capture(buf):
                rc = self.hs_mod.main(full)
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 1
            if not isinstance(e.code, int) and e.code:
                buf.write(str(e.code) + "\n")
        return rc or 0, buf.getvalue().splitlines()

    def log_path(self, src):
        if src.startswith("path:"):
            return kit_path(src[5:])
        if src in ("box_proxy", "box_game"):
            d = os.path.join(sandbox_dir(), "share", "out", "logs")
            if src == "box_proxy":
                return os.path.join(d, "hodproxy.log")
            logs = [os.path.join(d, f) for f in os.listdir(d) if f.startswith("harmonyrecomp")] if os.path.isdir(d) else []
            return max(logs, key=os.path.getmtime, default="")
        return self.logs().get(src, "") if callable(self.logs) else self.logs.get(src, "")

    def fps(self, seconds, window):
        """The `fps` step on the real game: the window minimized first without focus when asked (hs_fps.py)."""
        import time
        import hs_fps
        import hs_record
        hwnd, _ = hs_record.find_window(pid=self.pid)
        iconic = None
        if window == "minimized" and hwnd:
            iconic = hs_fps.minimize(hwnd)
            time.sleep(hs_fps.SETTLE_S)
        sn = self.sense()

        def clock():
            mg = sn.mem.u32(0x8291D9C8)   # (the stage manager; +0x50 elapsed game seconds: hs_scene.state)
            c = sn.mem.f32(mg + 0x50) if self.hs_mod.is_ptr(mg) else None
            return c if c is not None and self.hs_mod.fin(c) else None
        r = hs_fps.measure(clock, time.time, time.sleep, seconds)
        return dict(r, window=window, hwnd=bool(hwnd), iconic=iconic, power=hs_fps.state(self.pid))

    def peak(self):
        if self.meter is None:
            import hs_sound
            self.meter = hs_sound.Meter()
        p = self.meter.peak(self.pid)
        if p == 0.0:
            self.meter.refresh()
        return p

    def listen_start(self, name):
        import hs_audio
        self.caps = getattr(self, "caps", {})
        if name in self.caps:
            self.caps.pop(name).stop()
        self.caps[name] = hs_audio.ProcessCapture(self.pid).start()

    def listen_stop(self, name):
        c = getattr(self, "caps", {}).pop(name, None)
        if c is None:
            raise KitError("listen stop %s: no capture started" % name)
        return c.stop()

    def shot(self, name, run_dir, scale=NAV_SCALE):
        rc, out = self.hs(["overlay", name, "--scale", "%g" % scale])
        return " ".join(out[-1:]) if rc == 0 else "shot failed: %s" % " ".join(out[-2:])

    def _ctl(self):
        sys.path.insert(0, sandbox_dir())
        import ctl
        return ctl

    def box(self, line):
        c = self._ctl()
        return c.line((c.box_ip(), c.BOX_PORT), line)

    def box_pad(self, steps):
        self._ctl().pad("2", steps)
        return "ok"

    def box_hs(self, argv):
        return box_answer(self.box("hs " + shlex.join(argv)))

    def box_read(self, st):
        return box_read_value(self.box_hs, st)

    def ml(self, loader, path, body):
        if loader == "box":
            return json.loads(self.box("ml %s %s" % (path, json.dumps(body or {}))))
        if self.ml_url:   # (the kit's own Mod Loader, setup launch_by modloader)
            import urllib.error
            import urllib.request
            rq = urllib.request.Request(self.ml_url + path, data=json.dumps(body or {}).encode("utf-8"),
                                        headers={"Content-Type": "application/json", "X-HoD-Loader": "1"})
            try:
                return json.loads(urllib.request.urlopen(rq, timeout=180).read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                return {"http": e.code, "error": e.read().decode("utf-8", "replace")[:400]}
            except (OSError, ValueError) as e:
                return {"http": 0, "error": str(e)}
        return self._ctl().post(path, json.dumps(body or {}))

    def run(self, argv):
        import subprocess
        c = [sys.executable if a == "py" else a for a in argv]
        if c[0] == sys.executable and "-I" not in c:
            c.insert(1, "-I")
        r = subprocess.run(c, cwd=KITDIR[0], capture_output=True, text=True, timeout=900)
        return r.returncode, (r.stdout + r.stderr).splitlines()

    sleep = staticmethod(time.sleep)
    now = staticmethod(time.monotonic)

    def close(self):
        busy = self.hs_mod.burst_wait()   # (a `burst --bg` still capturing gets its frames before the game is stopped)
        if busy:
            print("background bursts still capturing when the launch ended: %s" % ", ".join(busy))
        if self._pad is not None:
            self._pad.close()
            self._pad = None


# ------------------------------------------------------------------------------------------------ the runner
class Runner:
    def __init__(self, kit, backend, out=print, player=1):
        self.k, self.b, self.out, self.player = kit, backend, out, player
        self.cm = kit.get("case_mod")
        self.cur_case = 1          # (the kit mod's selected case: it starts on the first)
        self.results = []          # [(case, result, evidence list)]
        self.vars, self.logs = {}, {}   # (kept across the launch's cases: a later case can use an earlier read)
        self.look = look_names(kit)     # (shots an eyes expect cites: taken at LOOK_SCALE)

    # -- logs
    def size(self, src):
        p = self.b.log_path(src)
        try:
            return os.path.getsize(p) if p else 0
        except OSError:
            return 0

    def text(self, src, since):
        p = self.b.log_path(src)
        if not p or not os.path.isfile(p):
            return None
        data = open(p, "rb").read()
        off = since.get(src, 0) if since else 0
        if off > len(data):            # (rewritten since the mark: the whole new file counts)
            off = 0
        return data[off:].decode("utf-8", "replace")

    def mark(self):
        srcs = set(LOG_SOURCES)
        for ln in self.k["launches"]:
            for c in ln["cases"]:
                for e in (c.get("expect") or []) + (c.get("skip_if") or []):
                    if str(e.get("log", "")).startswith("path:") or INST_LOG_RE.match(str(e.get("log", ""))):
                        srcs.add(e["log"])
        if self.cm:
            srcs.add(self.cm.get("log", "proxy"))
        return {s: self.size(s) for s in srcs}

    def wait_log(self, src, rx, since, timeout):
        end = self.b.now() + timeout
        while True:
            t = self.text(src, since) or ""
            m = list(re.finditer(rx, t, re.M))
            if m:
                return m
            if self.b.now() >= end:
                return []
            self.b.sleep(0.25)

    # -- steps
    def kitcase(self, title):
        cm = self.cm
        order, src = cm["order"], cm.get("log", "proxy")
        n_all, want = len(order), order.index(title) + 1
        any_rx = cm["run_re"].replace("{n}", r"(\d+)").replace("{title}", r"(.*?)")
        pick_rx = cm["pick_re"].replace("{n}", r"(\d+)").replace("{title}", r"(.*?)") if cm.get("pick_re") else None
        for attempt in range(3):
            if pick_rx:          # (the mod says which case is picked: run only once it is the wanted one)
                for _ in range(n_all + 2):
                    if (want - self.cur_case) % n_all == 0:
                        break
                    since = {src: self.size(src)}
                    self.b.press(cm["next"])
                    m = self.wait_log(src, pick_rx, since, 3)
                    if m:
                        self.cur_case = int(m[-1].group(1))
                if (want - self.cur_case) % n_all:
                    return False, "case %d never picked (last picked %d)" % (want, self.cur_case)
            else:
                for _ in range((want - self.cur_case) % n_all):
                    self.b.press(cm["next"])
            hits = []
            for _ in range(2):   # (a dropped run press: once more)
                since = {src: self.size(src)}
                self.b.press(cm["run"])
                hits = self.wait_log(src, any_rx, since, cm.get("timeout", 6))
                if hits:
                    break
            if not hits:
                return False, "no %r line after %s (case %d %s)" % (any_rx, cm["run"], want, title)
            got = int(hits[-1].group(1))
            self.cur_case = got
            if got == want:
                return True, hits[-1].group(0).strip()[:200]
            self.out("  kitcase: the mod ran case %d, wanted %d (a dropped %s press): again" % (got, want, cm["next"]))
        return False, "case %d never selected" % want

    def read(self, st):
        kind = st["read"]
        if kind == "file":
            p = st["path"]
            p = self.b.log_path(p) if p in LOG_SOURCES or p == "save" or p.startswith("path:") else kit_path(p)
            return open(p, "rb").read() if p and os.path.isfile(p) else None
        if st.get("on") == "box":
            return self.b.box_read(st)
        return self.read_sense(self.b.sense(), st, st.get("player", self.player))

    @staticmethod
    def read_sense(sn, st, pl):
        # (one read step's value, every kind but file, from a Sense: the runner's and `hodsense.py read`'s)
        kind = st["read"]
        if kind == "status":
            import hs_status
            ps = hs_status.players(sn)
            return next((p for p in ps if p["slot"] == pl), None)
        if kind == "save":
            import hs_save
            return hs_save.snapshot(sn.mem)
        if kind == "ctrl":
            if pl == "all":   # (every player object of this machine: {slot: {fields.., "entity": addr, "local": 1|2}})
                import ctrlmem as cm
                ps = cm.players(sn.m)
                out = {}
                for slot in sorted(ps):
                    v = Runner.ctrl(sn, st.get("fields") or [], slot) or {}
                    v.update(entity=ps[slot][0], local=sn.mem.s32(ps[slot][0] + 0x930))
                    out[slot] = v
                return out
            return Runner.ctrl(sn, st.get("fields") or [], pl)
        if kind == "scene":
            import hs_scene
            return hs_scene.state(sn)
        if kind == "ui":
            import hs_menu
            return hs_menu.screen(sn.mem)
        if kind == "drops":
            import hs_status
            return hs_status.drops(sn)
        if kind == "frame":
            return sn.frame(tries=3)
        if kind == "banks":
            import hs_sound
            return hs_sound.banks(sn.mem)
        if kind == "music":   # (the music manager: state, slots' tracks, the playing cue's handle and track)
            import hs_sound
            return hs_sound.music(sn.mem)
        if kind == "cues":   # (the cue slots: the newest start's name, the names in use, the starts of "name")
            import hs_sound
            return hs_sound.cues(sn.mem, st.get("name"))
        if kind in ("handles", "files"):   # (the game's 4,095 object handles / 2,048 file records: hs_limits)
            import hs_limits
            return getattr(hs_limits, kind)(sn.mem)
        if kind == "text":
            import hs_menu
            return hs_menu.find_text(sn.mem.m, st["what"])
        if kind == "prompt":   # (the on-screen button prompts: [{addr, text, reply, state, sender}], hs_menu.prompts)
            import hs_menu
            return hs_menu.prompts(sn.mem)
        if kind == "enemies":   # (every live net enemy of this machine, keyed by its net id as a string: {name, x, y,
            # hp, dead}; hs_multi.snapshot's table walk. "names": only those names; for host-vs-guest checks online)
            import hs_multi
            want = set(st.get("names") or [])
            return {str(n): {k: e[k] for k in ("name", "x", "y", "hp", "dead")}
                    for n, e in hs_multi.snapshot(sn)["enemies"].items() if not want or e["name"] in want}
        if kind in ("dlc", "shots"):   # (an Enemy Maker clone's parts / its shot count: hs_clone)
            import hs_clone
            return hs_clone.read(sn, st)
        if kind == "mem":
            # "addr": an expression, or a pointer chain [base, offset, ...]: base + the first offset, then for each
            # further offset the u32 read there + that offset (["$st.obj", "0x9C8", 76]: *(obj + 0x9C8) + 76)
            parts = st["addr"] if isinstance(st["addr"], list) else [st["addr"]]
            parts = [x if isinstance(x, int) else int(eval(x, {"__builtins__": {}})) for x in parts]
            a = sum(parts[:2])
            for off in parts[2:]:
                a = sn.mem.u32(a)
                if not a:
                    return None
                a += off
            if "size" in st:   # (a block: N raw bytes as hex, None when unreadable; 64 KiB at most)
                n = int(st["size"])
                if not 0 < n <= 0x10000:
                    raise KitError("read mem: size %r (1..65536)" % st["size"])
                d = sn.mem.raw(a, n)
                return d.hex() if d and len(d) == n else None
            t = st.get("type", "u32")
            return {"u8": sn.mem.u8, "u32": sn.mem.u32, "s32": sn.mem.s32, "f32": sn.mem.f32}[t](a)
        raise KitError("read %s" % kind)

    @staticmethod
    def ctrl(sn, fields, pl):
        import ctrlmem as cm
        import struct
        ps = cm.players(sn.m)
        if pl not in ps:
            return None
        bases = cm.bases(sn.m, ps[pl])   # (entity, ctrl, body and equip: *(entity + 0x9C8))
        out = {}
        for f in fields:
            if f == "sound_queue":   # (the player module's sound ids queued this frame: [ids] or None [hs_audio SQ_*])
                import hs_audio
                out[f] = hs_audio.sound_queue(sn.m, bases["ctrl"])
                continue
            name, (b, o, typ) = cm.parse_field(f)
            raw = sn.m.read(bases[b] + o, 4) if bases[b] else None
            if raw is None:
                out[name] = None
                continue
            out[name] = struct.unpack(">f", raw)[0] if typ == "f" else struct.unpack(">i", raw)[0] if typ == "i" \
                else struct.unpack(">I", raw)[0]
            if f == "hit_lock":    # (a byte flag: the first byte of the word)
                out[name] = raw[0]
        return out

    def watch(self, st):
        end, every, outl = self.b.now() + st.get("seconds", 3), st.get("every_ms", 30) / 1000.0, []
        t0 = self.b.now()
        ths = []
        self.watch_gone = ""   # (with_hs / with_box_hs: the key whose play lost its game)
        # (pad sequences play while the samples are taken: a swing's frames; with_box_pad is the box's pad in
        # ctl.py's grammar, "w 700; RT", e.g. the guest answering a Dual Crush the host started)
        for key, play_fn in (("with_pad", self.b.pad_seq), ("with_box_pad", self.b.box_pad)):
            if st.get(key):
                import threading
                err = []

                def play(fn=play_fn, seq=st[key], err=err):
                    try:
                        fn(seq)
                    except (Exception, SystemExit) as e:  # noqa: BLE001  (a pad that can't play: say so in the log)
                        err.append(e)
                th = threading.Thread(target=play, daemon=True)
                th.start()
                ths.append((key, th, err))
        # (hodsense commands run meanwhile: with_hs on this game, with_box_hs on the box's; e.g. a two-instance Dual
        # Crush, the host's `act dualcrush` and the guest's `act dualcrush --answer`, sampled by this watch)
        for key, run_fn in (("with_hs", self.b.hs), ("with_box_hs", self.b.box_hs)):
            if st.get(key):
                import threading
                res = []

                def run_cmd(fn=run_fn, argv=shlex.split(st[key]), res=res):
                    try:
                        res.append(fn(argv))
                    except (Exception, SystemExit) as e:  # noqa: BLE001
                        res.append((1, ["%s failed: %s" % (argv[:2], e)]))
                th = threading.Thread(target=run_cmd, daemon=True)
                th.start()
                ths.append((key, th, res))
        try:
            return self._watch(st, end, every, outl, t0)
        finally:
            for key, th, err in ths:
                th.join(max(10, st.get("seconds", 3) + 30) if key in ("with_hs", "with_box_hs") else 10)
                if key in ("with_hs", "with_box_hs"):
                    rc, lines = err[0] if err else (1, ["did not finish"])
                    self.out("  %s %r rc %d: %s" % (key, st[key], rc, lines[-1] if lines else ""))
                    if game_gone(lines):
                        self.watch_gone = key
                elif err:
                    self.out("  %s %r did not play: %s: %s" % (key, st[key], type(err[0]).__name__, err[0]))

    def _watch(self, st, end, every, outl, t0):
        pl = st.get("player", self.player)
        many = isinstance(pl, list)     # ("player": [1, 2]: both sampled each tick; the value is {1: [...], 2: [...]})
        by = {p: [] for p in pl} if many else {pl: outl}
        while True:
            for p, lst in by.items():
                nm = st.get("name")
                for who in (nm if isinstance(nm, list) else [nm]):   # ("name": [a, b] on a dlc watch: each sampled, tagged "who")
                    s = self.read({"read": st["watch"], "fields": st.get("fields"), "player": p, "name": who})
                    if s is not None:
                        s = dict(s)
                        s["t"] = round(self.b.now() - t0, 3)
                        if isinstance(nm, list):
                            s["who"] = who
                        lst.append(s)
            if self.b.now() >= end:
                return by if many else outl
            self.b.sleep(every)

    def listen(self, a, name, run_dir):
        """(ok, text, capture or None): the game's own audio [hs_audio]; a stopped capture is also a WAV in the run
        folder (audio_NAME.wav), for anyone who wants to hear what was judged."""
        import hs_audio
        self.cap_t0s = getattr(self, "cap_t0s", {})   # (cap_t0: wall time a capture began, for cap_time)
        if a == "start":
            self.b.listen_start(name)
            self.cap_t0s[name] = time.time()
            return True, "capture started", None
        if a != "stop":
            self.b.listen_start(name)
            self.cap_t0s[name] = time.time()
            self.b.sleep(float(a))
        rate, pcm = self.b.listen_stop(name)
        path = hs_audio.write_wav(os.path.join(run_dir, "audio_%s.wav" % name), rate, pcm)
        val = {"rate": rate, "pcm": pcm, "wav": path, "cap_t0": self.cap_t0s.pop(name, None)}
        lv = hs_audio.loudness(val)
        return True, "%.1f s, loudest second rms %.3f, %s" % (len(pcm) / 2.0 / rate, max(lv) if lv else 0.0,
                                                               os.path.basename(path)), val

    def refs(self):
        import hs_audio
        if getattr(self, "_refs", None) is None:
            self._refs = hs_audio.Refs()
        return self._refs

    def hits(self, seconds):
        import hs_hits
        tl, evs = hs_hits.Timeline(self.b.sense()), []
        end = self.b.now() + seconds
        while self.b.now() < end:
            cur, ev = tl.sample()
            for kind, who, d in ev:
                evs.append(dict(d, kind=kind, who=who, gt=cur.get("gt")))
            self.b.sleep(1 / 60.0)
        return evs

    def meter(self, seconds, hz):
        t, p, end, t0 = [], [], self.b.now() + seconds, self.b.now()
        while self.b.now() < end:
            t.append(round(self.b.now() - t0, 3))
            p.append(self.b.peak())
            self.b.sleep(1.0 / hz)
        return {"t": t, "p": p}

    @contextlib.contextmanager
    def host_slot(self, st):
        """In a multi-instance launch, instance 1's own player slot for this step only (online the host's slot is not 1
        [live 12-07: p9 host, p10 guest; mi_widemap WM1 12-12: "player 1 not found"]), as hs_mi.step does for a step with
        with_inst_hs. Covers hs, press_until, wait, read and watch steps; a step with its own "player" keeps it."""
        mi = getattr(self.b, "mi", None)
        if mi is None or "player" in st:
            yield
            return
        keep = (getattr(self.b, "player", None), self.player)
        pl = mi.player_of(1)
        if hasattr(self.b, "player"):
            self.b.player = pl
        self.player = pl
        try:
            yield
        finally:
            if hasattr(self.b, "player"):
                self.b.player = keep[0]
            self.player = keep[1]

    def press_until(self, btn, st):
        """(ok, text): press btn, then `hs wait UNTIL` for "timeout" s (default 8); pressed again while it doesn't hold,
        at most "tries" presses (default 4). Each try's screen goes to the log. [live 2026-12-07 mod_save_data L2 (no
        save, fast start off): one START on the title, 5 s after it showed, was taken (book None -> closed) but stayed
        on the title for 38 s; hs_menu goto retries START there for the same reason (LK1/LK2 2026-12-06)]"""
        until, tries, timeout = st["until"], int(st.get("tries", 4)), st.get("timeout", 8)
        with self.host_slot(st):
            rc, lines = self.b.hs(["wait", "expr:True", "--timeout", "0"])     # (the screen before the first press)
        self.out("      press %s until %s: before: %s" % (btn, until, lines[-1] if lines else "rc %d" % rc))
        last = ""
        for i in range(1, tries + 1):
            self.b.press(btn, st.get("ms", 100))
            with self.host_slot(st):
                rc, lines = self.b.hs(["wait", until, "--timeout", str(timeout)])
            last = lines[-1] if lines else "rc %d" % rc
            self.out("      press %s try %d/%d: %s" % (btn, i, tries, last))
            if rc == 0:
                return True, "%s x%d: %s" % (btn, i, last)
        return False, "%s pressed %d times, %s never held: %s" % (btn, tries, until, last)

    def step(self, st, vars_, marks, run_dir):
        """(ok, text) for one step; values go into vars_ under "as"."""
        v = next(x for x in st if x in STEP_VERBS)
        st = look_step(subst(st, vars_), getattr(self, "look", ()))   # (LOOK shots at full scale)
        if v in INST_VERBS or st.get("with_inst_hs") or st.get("with_inst_pad") or (v in ("watch", "poison_kill", "boss_hp", "remove_enemy") and "inst" in st):   # (another instance of a multi-instance launch: hs_mi.py)
            import hs_mi
            return hs_mi.step(self, v if v in INST_VERBS else None, st, vars_, marks, run_dir)
        a = st[v]
        val, ok, txt = None, True, ""
        if v == "hs":
            bth, bres = None, []
            if st.get("with_box_hs"):   # (the box plays at the same time: a folded two-PC play, both instances at once)
                import threading

                def box_play(argv=shlex.split(st["with_box_hs"]), res=bres):
                    try:
                        res.append(self.b.box_hs(argv))
                    except (Exception, SystemExit) as e:  # noqa: BLE001
                        res.append((1, ["box play failed: %s" % e]))
                bth = threading.Thread(target=box_play, daemon=True)
                bth.start()
            with self.host_slot(st):
                rc, lines = self.b.hs(shlex.split(a))
            ok = rc in st.get("ok_rc", [0])
            val, txt = lines, (lines[-1] if lines else "rc %d" % rc)
            if bth:   # (join the box's play: it ends within its own --minutes; its lines go to the var box_as)
                bth.join(float(st.get("box_wait", 900)))
                brc, blines = bres[0] if bres else (1, ["box play did not finish"])
                if st.get("box_as"):
                    vars_[st["box_as"]] = blines
                bok = brc in st.get("box_ok_rc", [0])
                ok = ok and bok
                txt += "; box rc %d: %s" % (brc, blines[-1] if blines else "")
                if game_gone(blines):
                    ok, txt = False, "the box's game closed or crashed during the play: " + txt
            if game_gone(lines):
                ok, txt = False, "the game closed or crashed during the play: " + txt
            if (rc != 0 or a.startswith("ui ")) and len(lines) > 1:   # (a walk or a failure: every line in the log)
                for ln in lines[:-1][-60:]:
                    self.out("      | " + ln)
        elif v == "press" and st.get("until"):
            ok, txt = self.press_until(a, st)
        elif v == "press":
            self.b.press(a, st.get("ms", 100))
        elif v == "probe":       # a mod's own probe key (not a game ability): "times" presses, "gap" s apart (default 1 x, 3 s)
            n, gap = int(st.get("times", 1)), float(st.get("gap", 3))
            for i in range(n):
                if i:
                    self.b.sleep(gap)
                self.b.press(a, st.get("ms", 100))
        elif v == "pad":
            self.b.pad_seq(a)
        elif v == "hold":
            self.b.hold(a.split("+"), st.get("ms", 300))
        elif v == "sleep":
            self.b.sleep(float(a))
        elif v == "wait":
            with self.host_slot(st):
                rc, lines = self.b.hs(["wait", a, "--timeout", str(st.get("timeout", 30))])
            ok, txt = rc == 0, (lines[-1] if lines else "rc %d" % rc)
        elif v == "read":
            with self.host_slot(st):
                val = self.read(st)
            ok = val is not None
            txt = "read %s %s" % (a, "ok" if ok else "unreadable")
        elif v == "watch":
            with self.host_slot(st):
                val = self.watch(st)
            ok, txt = bool(val), "%d samples" % len(val)
            if self.watch_gone:
                ok, txt = False, "the %sgame closed or crashed during the %s play: %s" % (
                    "box's " if self.watch_gone == "with_box_hs" else "", self.watch_gone, txt)
        elif v == "hits":
            val = self.hits(float(a))
            txt = "%d events" % len(val)
        elif v == "meter":
            val = self.meter(float(a), st.get("hz", 20))
            txt = "%d samples, bursts %s" % (len(val["p"]), bursts(val)[:6])
        elif v == "fps":
            val = self.b.fps(float(a), st.get("window", "as_is"))
            ok = val.get("fps") is not None
            txt = "fps %s over %.1f s, window %s%s, throttling %s" % (
                val.get("fps"), val.get("wall") or 0, val.get("window"), " (iconic)" if val.get("iconic") else "",
                val.get("power"))
        elif v == "mark":
            marks[a] = self.mark()
        elif v == "shot":   # (a LOOK shot, one an eyes expect cites: the full window unless the step gives a scale)
            txt = self.b.shot(a, run_dir, float(st.get("scale", LOOK_SCALE if a in getattr(self, "look", ()) else NAV_SCALE)))
            vars_.setdefault("_shots", []).append(txt)
        elif v == "kitcase":
            ok, txt = self.kitcase(a)
        elif v == "box":
            val = self.b.box(a)
            ok, txt = not str(val).startswith("error"), str(val)[:200]
        elif v == "box_pad":
            txt = self.b.box_pad(a)
        elif v == "box_hs":
            rc, lines = self.b.box_hs(shlex.split(a))
            ok = rc in st.get("ok_rc", [0])
            val, txt = lines, (lines[-1] if lines else "rc %d" % rc)
            if game_gone(lines):
                ok, txt = False, "the box's game closed or crashed during the play: " + txt
        elif v == "box_logs":
            val = self.b.box("logs")
            ok, txt = str(val).startswith("copied"), str(val)
        elif v == "ml":
            val = self.b.ml(st.get("loader", "host"), a, st.get("body"))
            ok, txt = not (isinstance(val, dict) and "http" in val), json.dumps(val, default=str)[:200]
        elif v == "run":
            rc, val = self.b.run(a)
            ok, txt = rc in st.get("ok_rc", [0]), (val[-1] if val else "rc %d" % rc)
        elif v == "listen":
            ok, txt, val = self.listen(a, st["as"], run_dir)
            if val is None:
                return ok, "listen %s: %s" % (a, txt)
        elif v == "end_stage":
            ok, txt = end_stage(self.b.sense().m, END_STAGE_DEFAULT if a is True else float(a))
        elif v == "boss_hp":
            ok, txt = boss_hp(self.b.sense(), float(a))
        elif v == "remove_enemy":
            ok, txt = remove_enemy(self.b.sense(), a)
        elif v == "poison_kill":
            ok, txt = poison_kill(self.b.sense(), a, st.get("vt"))
        if st.get("as"):
            vars_[st["as"]] = val
        return ok, "%s %s: %s" % (v, a if isinstance(a, str) else json.dumps(a), txt)

    # -- expects
    def env(self, vars_, logs):
        e = dict(EXPR_BUILTINS)
        import hs_audio as au
        e.update(approx=approx, bursts=bursts, values=values, owned=owned, equipped=equipped, mastery=mastery, item=_item_id,
                 hurt=hurt, size=size, mean=mean, has_seq=has_seq, worn=worn, enemies=enemies,
                 player_in=player_in, snaps=snaps, snap=snap, end_snap=end_snap, alive_at_end=alive_at_end, hooks_ran=hooks_ran, hook_json=hook_json, meter_series=meter_series, bosses=bosses,
                 play_ok=play_ok, cue_starts=__import__("hs_sound").starts,
                 voice=lambda cap, char, ids: au.voice(cap, char, ids, self.refs()),
                 voices=lambda cap, char, ids: au.detect(cap, char, ids, self.refs()),
                 vscores=lambda cap, char, ids: au.scores(cap, char, ids, self.refs())[:4],
                 tones=au.tones, crush_start=au.crush_start, crush_stage=au.crush_stage, loud=au.loudness,
                 CRUSH_START_IDS=au.CRUSH_START_IDS, CRUSH_STAGE_IDS=au.CRUSH_STAGE_IDS,
                 box_wav=box_wav,
                 heard=lambda cap, char, ids=None: [d["id"] for d in au.detect(cap, char, ids, self.refs())],
                 find_in=au.find_in,
                 cap_time=cap_time, reached_at=reached_at, track_scores=track_scores, mean_rms=mean_rms,
                 se_copies=au.se_copies, se_clusters=au.clusters, queued=au.queued_frames,
                 kit_file=lambda rel: os.path.join(REPO, (self.k.get("setup") or {}).get("kit", ""), rel),
                 at_state=at_state,
                 n=lambda name: len(logs.get(name) or []), matches=lambda name: list(logs.get(name) or []),
                 first=lambda name: (logs.get(name) or [None])[0])
        e["flight"] = __import__("hs_act").parse_flight   # (flight: the cast line's flight note as numbers)
        e.update(vars_)
        return e

    def expect(self, ex, vars_, marks, logs):
        if "eyes" in ex:
            return None, "LOOK: %s%s" % (ex["eyes"], " (shot %s)" % ex["shot"] if ex.get("shot") else "")
        if "log" in ex:
            since = marks.get(ex.get("since", "case"), marks.get("case"))
            t = self.text(ex["log"], since)
            if t is None:
                return False, "log %s missing (%s)" % (ex["log"], self.b.log_path(ex["log"]))
            rx = ex.get("re") or text_re(ex["text"])
            m = list(re.finditer(rx, t, re.M))
            if ex.get("as"):
                logs[ex["as"]] = [x.groups() or (x.group(0),) for x in m]
            if ex.get("absent"):
                ok = not m
            else:
                ok = len(m) >= ex.get("min", 1) and (ex.get("max") is None or len(m) <= ex["max"])
            shown = m[0].group(0).strip()[:160] if m else "no match"
            return ok, "log %s /%s/ x%d%s: %s" % (ex["log"], rx[:80], len(m), " (absent wanted)"
                                                  if ex.get("absent") else "", shown)
        try:
            g = self.env(vars_, logs)
            g["__builtins__"] = {}        # (one globals dict: comprehensions in the expr see every var)
            ok = bool(eval(ex["expr"], g))
            why = ""
        except Exception as e:  # noqa: BLE001  (an unreadable value is a FAIL with the reason)
            ok, why = False, " (%s: %s)" % (type(e).__name__, e)
        if ex.get("show"):         # (a value to write down with the result, judged or not)
            try:
                why += " [%s = %s]" % (ex["show"], repr(eval(ex["show"], g))[:200])
            except Exception as e:  # noqa: BLE001
                why += " [%s: %s]" % (ex["show"], type(e).__name__)
        return ok, "%s: %s%s" % (ex.get("what") or ex["expr"][:100], "ok" if ok else "no", why)

    # -- cases
    def run_case(self, case, launch_marks, run_dir):
        if case.get("needs"):
            r = ("NEEDS", ["needs %s: %s" % (case["needs"], case.get("note") or "not machine-run")])
            self.results.append((case,) + r)
            self.out("NEEDS %s %s" % (case["id"], case.get("title", "")))
            return r
        marks, vars_, logs, ev = {"launch": launch_marks}, self.vars, self.logs, []
        if hasattr(self.b, "shots_dir"):    # (LOOK shots: into this run's folder, never over an earlier run's picture)
            self.b.shots_dir = os.path.join(run_dir, "shots")
        vars_.pop("_shots", None)
        marks["case"] = self.mark()
        ok_all = True
        for st in case.get("steps") or []:
            try:
                ok, txt = self.step(st, vars_, marks, run_dir)
            except (Exception, SystemExit) as e:  # noqa: BLE001  (a step that breaks is a FAIL; the run goes on)
                ok, txt = False, "step %s raised %s: %s" % (st, type(e).__name__, e)
            if not ok:
                ev.append("FAIL " + txt)
                ok_all = False
                break
            if any(k in st for k in ("hs", "kitcase", "wait", "end_stage", "boss_hp", "remove_enemy", "poison_kill", "inst_hs", "windows")):
                ev.append(txt)
        for sk in case.get("skip_if") or []:
            ok, txt = self.expect(sk, vars_, marks, logs)
            if ok:
                r = ("SKIP", ["skip: " + txt])
                self.results.append((case,) + r)
                self.out("SKIP %s %s" % (case["id"], txt))
                return r
        look = False
        for ex in case.get("expect") or []:
            ok, txt = self.expect(ex, vars_, marks, logs)
            if ok is None:
                look = True
            elif not ok:
                ok_all = False
                txt = "FAIL " + txt
            ev.append(txt)
        res = "FAIL" if not ok_all else "LOOK" if look else "PASS"
        if vars_.get("_shots"):
            ev.append("shots: " + "; ".join(vars_["_shots"]))
        self.results.append((case, res, ev))
        self.out("%s %s %s" % (res, case["id"], case.get("title", "")))
        for line in ev:
            self.out("    " + line)
        return res, ev


# ------------------------------------------------------------------------------------------------ case videos
def wants_video(kit, ln, case, args):
    """"record" on the case, else the launch, else the kit; --video records every case."""
    if getattr(args, "video", False) or getattr(args, "record", None):
        return not case.get("needs")
    for d in (case, ln, kit):
        if "record" in d:
            return bool(d["record"]) and not case.get("needs")
    return False


def videos_prepare(kit, chosen, args, cases, log):
    """Before the first launch (never while a stage runs): build the recorder's helper and pick its encoder when any
    chosen case films. Returns False (and logs why) when recording can't work: the run then goes on unfilmed."""
    if not any(wants_video(kit, ln, c, args) for ln in chosen for c in ln["cases"] if not cases or c["id"] in cases):
        return False
    try:
        import hs_record
        hs_record.build(out=log)
        log("videos: helper %s, encoder %s" % (hs_record.EXE, hs_record.pick_encoder()[0]))
        return True
    except Exception as e:  # noqa: BLE001  (recording never breaks a run)
        log("videos: off for this run: %s: %s" % (type(e).__name__, e))
        return False


def case_videos(kit, ln, case, args, pid, mi, run_dir, log):
    """Start one hs_record.Recorder per game window for this case: [(label, Recorder)]. Never fails the case: a
    recorder that cannot start is logged and skipped. A pid whose window never came is remembered (a later case
    waits 3 s for it, not 30)."""
    recs = []
    try:
        if not wants_video(kit, ln, case, args) or getattr(args, "_videos_ok", None) is False:
            return recs
        import hs_record
        missed = args.__dict__.setdefault("_video_missed", set())
        pids = dict(getattr(mi, "pids", None) or {}) if mi else {}
        targets = [("i%d" % n, p) for n, p in sorted(pids.items())] if len(pids) > 1 else [("", pid)]
        for tag, p in targets:
            name = "%s %s" % (case.get("id"), tag)
            try:
                path = video_path(args, run_dir, ln, case, tag, len(targets))
                name = os.path.basename(path)
                hwnd, t_end = None, time.time() + (3 if (ln["id"], p) in missed else 30)   # (a case may start
                while not hwnd and time.time() < t_end:                                    # before the window)
                    hwnd, _ = hs_record.find_window(pid=p)
                    if not hwnd:
                        time.sleep(0.5)
                if not hwnd:
                    missed.add((ln["id"], p))
                    raise RuntimeError("no window for pid %s" % p)
                sz = case.get("size") or ln.get("size") or kit.get("size")   # [w, h]; default 1920x1080, "native" = leave
                if sz != "native":
                    try:
                        got = hs_record.set_client_size(hwnd, *(sz or hs_record.LOOK_SIZE))
                        log("video %s: window client %dx%d" % (name, got[0], got[1]))
                    except Exception as e:  # noqa: BLE001  (a window that won't size is filmed as it is)
                        log("video %s: not resized: %s: %s" % (name, type(e).__name__, e))
                recs.append((tag, hs_record.Recorder(hwnd, p, path).start()))
            except Exception as e:  # noqa: BLE001
                log("video %s: not recorded: %s: %s" % (name, type(e).__name__, e))
    except Exception as e:  # noqa: BLE001
        log("videos: not recorded: %s: %s" % (type(e).__name__, e))
    return recs


def video_path(args, run_dir, ln, case, tag, n_windows):
    """Where a case's video goes: the run folder, or --record's folder / file (F.mp4 is used as is for a run of one
    case and one window; later cases or other windows get F_<case>[_i<n>].mp4)."""
    name = "%s_%s%s.mp4" % (ln["id"], case["id"], "_" + tag if tag else "")
    dest = getattr(args, "record", None)
    if not dest:
        return os.path.join(run_dir, name)
    dest = os.path.abspath(dest)
    if not dest.lower().endswith(".mp4"):
        return os.path.join(dest, name)
    used = getattr(args, "_record_used", False)
    args._record_used = True
    if not used and n_windows == 1:
        return dest
    return "%s_%s%s.mp4" % (dest[:-4], case["id"], "_" + tag if tag else "")


def case_videos_stop(recs, results, case, log):
    """Stop this case's recorders; each file's line goes into the case's evidence."""
    for tag, rec in recs:
        try:                     # (each one on its own: one failing never leaves the others running or fails the case)
            import hs_record
            line = "video%s: %s" % (" " + tag if tag else "", hs_record.summary(rec.stop()))
        except Exception as e:  # noqa: BLE001
            line = "video%s: stop failed: %s: %s" % (" " + tag if tag else "", type(e).__name__, e)
            try:
                rec.proc.kill()
            except Exception:  # noqa: BLE001
                pass
        try:
            log(line)
            if results and results[-1][0] is case:
                results[-1][2].append(line)
        except Exception:  # noqa: BLE001
            pass


# ------------------------------------------------------------------------------------------------ recording
def _cell(s):
    return str(s).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def results_section(kit, results, t0, t1, info):
    head = "## %s %s-%s KST - hodsense run: %s (%s)" % (time.strftime("%Y-%m-%d", time.localtime(t0)),
                                                       time.strftime("%H:%M", time.localtime(t0)),
                                                       time.strftime("%H:%M", time.localtime(t1)), kit["title"],
                                                       os.path.basename(kit["_path"]))
    lines = [head, "",
             "Runner: `hodsense.py run` (results from reads and log lines, no judgement calls; LOOK = every read passed "
             "and a shot still needs eyes; NEEDS = not machine-run). " + _cell(info), "",
             "| Case | Result | Evidence |", "|---|---|---|"]
    for case, res, ev in results:
        lines.append("| %s %s | **%s** | %s |" % (_cell(case["id"]), _cell(case.get("title", "")), res,
                                                   _cell("; ".join(ev))[:900]))
    return head, lines


def append_section(path, lines):
    """Append at the end, keeping the file's own line ending (CRLF or LF, from its last line); re-read right before
    and check the old bytes are an unchanged prefix of the new."""
    old = open(path, "rb").read()
    nl = (b"\r\n" if old.endswith(b"\r\n") else b"\n") if old.endswith(b"\n") else \
        (b"\r\n" if b"\r\n" in old else b"\n")
    sep = b"" if old.endswith(b"\n") or not old else nl
    add = sep + (nl if old else b"") + nl.join(x.encode("utf-8") for x in lines) + nl
    with open(path, "ab") as f:      # (only the new bytes: a line another session adds meanwhile is kept)
        f.write(add)
    if not open(path, "rb").read().startswith(old):
        raise RuntimeError("%s changed under the append" % path)


INDEX_COLS = ("feature", "status", "evidence", "still not covered")


def _index_header(lines, i):
    """Lower-case column names of the table that holds line i (its first `|` line), or None."""
    j = i
    while j > 0 and lines[j - 1].startswith(b"|"):
        j -= 1
    if j == i:
        return None
    return [c.strip().strip("|").strip().lower() for c in lines[j].decode("utf-8", "replace").split(" | ")]


def update_index_row(path, feature, status, evidence, still):
    """Rewrite the one TEST_STATUS_INDEX row whose Feature cell (or ID cell: `C-...`) is `feature`: Status, Evidence
    (new first, the old evidence kept after it) and Still-not-covered. The columns are found by the table's header,
    so the ID column (to-do migration M3, TODO_TRACKING.md section 5.2) and the old 5-column shape both work.
    Everything else byte for byte."""
    raw = open(path, "rb").read()
    nl = b"\r\n" if b"\r\n" in raw else b"\n"
    lines = raw.split(nl)
    hits = []
    for i, ln in enumerate(lines):
        if not ln.startswith(b"| "):
            continue
        names = _index_header(lines, i)
        if not names or any(c not in names for c in INDEX_COLS):
            continue
        cells = ln.decode("utf-8", "replace").split(" | ")
        if len(cells) < names.index("feature") + 1:
            continue
        keys = {cells[names.index("feature")].strip().strip("|").strip()}
        if names[0] == "id":
            keys.add(cells[0].strip().strip("|").strip().strip("`*"))
        if feature in keys:
            hits.append((i, names))
    if len(hits) != 1:
        raise RuntimeError("TEST_STATUS_INDEX: %d rows with the feature %r (need exactly 1)" % (len(hits), feature))
    i, names = hits[0]
    cells = lines[i].decode("utf-8").split(" | ")
    if len(cells) != len(names):   # (a cell holding " | " would shift the columns: leave such a row to a person)
        raise RuntimeError("TEST_STATUS_INDEX: the row %r has %d cells, its header %d" % (feature, len(cells),
                                                                                          len(names)))
    fs, fe, fn = (names.index(c) for c in INDEX_COLS[1:])
    last = len(cells) - 1
    old_ev = cells[fe].strip().strip("|").strip() if fe == last else cells[fe].strip()
    cells[fs] = status
    cells[fe] = evidence + ("" if old_ev in ("", "-") else "; earlier: " + old_ev)
    cells[fn] = _cell(still)
    for k in (fs, fe, fn):   # the last cell keeps the row's closing bar
        if k == last and lines[i].decode("utf-8").rstrip().endswith("|"):
            cells[k] += " |"
    lines[i] = " | ".join(cells).encode("utf-8")
    new = nl.join(lines)
    open(path, "wb").write(new)
    chk = open(path, "rb").read().split(nl)
    if len(chk) != len(lines) or any(a != b for j, (a, b) in enumerate(zip(raw.split(nl), chk)) if j != i):
        raise RuntimeError("TEST_STATUS_INDEX: more than one line changed")


def row_status(results, cids):
    got = [(c["id"], r) for c, r, _ in results if c["id"] in cids]
    if not got or all(r in ("SKIP", "NEEDS", "ERROR") for _, r in got):
        return None
    rs = [r for _, r in got]
    status = "FAIL (open)" if "FAIL" in rs else "PASS" if all(r == "PASS" for r in rs) and len(got) == len(cids) \
        else "PARTIAL"
    left = ["%s %s" % (cid, r) for cid, r in got if r != "PASS"] + \
        ["%s not run" % cid for cid in cids if cid not in dict(got)]
    return status, ", ".join(left) or "-"


def record(kit, results, t0, t1, info, results_path, index_path=None, out=print):
    """Append the section to results_path; rewrite index rows only when an index file is given."""
    head, lines = results_section(kit, results, t0, t1, info)
    if not os.path.isfile(results_path):
        open(results_path, "wb").close()
    append_section(results_path, lines)
    out("recorded: %s (%s)" % (head, results_path))
    if not index_path:
        return
    for feat, cids in (kit.get("status_rows") or {}).items():
        rs = row_status(results, cids)
        if rs:
            try:
                update_index_row(index_path, feat, rs[0], "§ %s" % head[3:], rs[1])
                out("index row %r -> %s" % (feat[:60], rs[0]))
            except (OSError, RuntimeError) as e:
                out("index row %r NOT updated: %s" % (feat[:60], e))


# ------------------------------------------------------------------------------------------------ entry
def plan_text(kit, launches=None, cases=None, out=print):
    import hs_setup
    out("kit %s: %s" % (kit["kit"], kit["title"]))
    for ln in kit["launches"]:
        if launches and ln["id"] not in launches:
            continue
        s = launch_setup(kit, ln)
        own = ln.get("setup") or {}
        out("launch %s: %s" % (ln["id"], ln.get("title", "")))
        if own.get("reuse"):
            out("  setup: the copy and kit of the launch before; game restarted%s%s; start %s" % (
                "; level " + str((own["level"] or {}).get("json")) if "level" in own else "",
                "; mods now exactly: " + ", ".join(m.get("id") or m.get("file") for m in own["mods"]) if "mods" in own else "",
                json.dumps(s.get("start") or {})))
        else:
            for p in (__import__("hs_mi").plan if s.get("instances") else hs_setup.plan)(s):
                out("  setup: " + p)
        for c in ln["cases"]:
            if cases and c["id"] not in cases:
                continue
            out("  case %s [%s] %s" % (c["id"], classify(c), c.get("title", "")))
            for st in c.get("steps") or []:
                out("    do  " + json.dumps(st))
            for ex in c.get("expect") or []:
                out("    exp " + json.dumps(ex))


def launch_setup(kit, ln, args=None):
    """The kit's setup with the launch's overrides; "proxy": "ask" takes --proxy (the build under test)."""
    s = dict(kit.get("setup") or {})
    s.update(ln.get("setup") or {})
    if s.get("proxy") == "ask":
        given = getattr(args, "proxy", None) if args else None
        if args is not None and not given and not getattr(args, "plan", False):
            raise SystemExit("FAIL run: kit %s needs the build under test: --proxy PATH\\dxgi.dll" % kit["kit"])
        s["proxy"] = given or "<--proxy: the build under test>"
    return s


def run_kit(kit, args, out=print):
    import hs_setup
    launches = set(args.launch.split(",")) if args.launch else None
    cases = set(args.cases.split(",")) if args.cases else None
    ok, why = hs_setup.lock_ok(args.holder)
    if not args.lock_ok or not ok:
        raise SystemExit("FAIL run: a launch needs the user's OK in chat and the test lock; pass --lock-ok once you "
                         "hold it (holder text %r). Lock: %s" % (args.holder, why))
    asks = [kit.get("setup") or {}] + [ln.get("setup") or {} for ln in kit["launches"]]
    if getattr(args, "proxy", None) and not any(s.get("proxy") == "ask" for s in asks):
        # (a --proxy the kit doesn't take was ignored: the run used tools/bin's dll, 2026-12-07 modify_item G4 rerun)
        raise SystemExit("FAIL run: kit %s does not take --proxy (no setup says \"proxy\": \"ask\"): it would run "
                         "tools/bin/hodproxy/dxgi.dll, not %s" % (kit["kit"], args.proxy))
    if getattr(args, "proxy", None):   # (from the shell's folder: hs_setup.rel would read it from the kit file's)
        args.proxy = os.path.abspath(args.proxy)
        if not os.path.isfile(args.proxy):
            raise SystemExit("FAIL run: --proxy %s: no such file" % args.proxy)
    t0 = time.time()
    run_dir = os.path.join(runs_dir(), "%s_%s" % (kit["kit"], time.strftime("%Y%m%d-%H%M%S")))
    os.makedirs(run_dir, exist_ok=True)
    logf = open(os.path.join(run_dir, "run.log"), "a", encoding="utf-8")

    def log(m):
        out(m)
        logf.write(time.strftime("%H:%M:%S ") + m + "\n")
        logf.flush()
    allres, info = [], []
    chosen = [ln for ln in kit["launches"] if (not launches or ln["id"] in launches)
              and any(not c.get("needs") and (not cases or c["id"] in cases) for c in ln["cases"])]
    for ln in kit["launches"]:            # (all-`needs` launches: recorded as NEEDS without a game)
        if ln not in chosen and (not launches or ln["id"] in launches):
            allres += [(c, "NEEDS", ["needs %s: %s" % (c["needs"], c.get("note") or "not machine-run")])
                       for c in ln["cases"] if c.get("needs") and (not cases or c["id"] in cases)]
    if chosen and any((ln.get("setup") or {}).get("reuse") for ln in chosen[:1]):
        raise SystemExit("FAIL run: the first launch picked reuses an earlier one: pick that launch too (--launch)")
    args._videos_ok = videos_prepare(kit, chosen, args, cases, log) if chosen else None
    su = None
    broke = None             # (the id of a launch whose set-up or run broke: a reuse launch after it can't start)
    for li, ln in enumerate(chosen):
        s = launch_setup(kit, ln, args)
        todo = [c for c in ln["cases"] if not cases or c["id"] in cases]
        nxt = chosen[li + 1] if li + 1 < len(chosen) else None
        keep = bool(nxt and (nxt.get("setup") or {}).get("reuse"))
        log("== launch %s: %s" % (ln["id"], ln.get("title", "")))
        pid, r, attached = None, None, False
        try:
            if su and not s.get("reuse"):
                raise RuntimeError("internal: an earlier copy is still up")
            if args.attach or s.get("attach"):
                pid = args.pid
                if not pid:
                    pid = hs_setup.find_game_pid(s.get("exe") or "harmonyrecomp.exe")
                logs = {"proxy": args.proxy_log or "", "game": args.game_log or ""}
                attached = True
                if not pid:
                    raise RuntimeError("--attach: no running game")
            elif su and s.get("reuse") and broke:
                raise RuntimeError("reuse: the launch before it broke (%s)" % broke)
            elif su and s.get("reuse"):    # (same copy and kit: new mods/level only if this launch names them)
                own = ln.get("setup") or {}
                su.s = s
                if "level" in own:
                    su.level()
                    __import__("hs_clone").NAMES = dict(getattr(su, "enemy_names", None) or {})   # (`read dlc` "@id")
                if "netplay" in own:
                    su.netplay()
                if "mods" in own or "env" in own or "keep_alive" in own:   # (keep_alive is one of the mods)
                    su.mods()
                su.pads()
                pid = su.start()
                logs = su.logs
                info.append("launch %s: same copy, game pid %d" % (ln["id"], pid))
            else:
                if s.get("reuse"):
                    raise RuntimeError("reuse: the launch before it did not run (pick it too with --launch)")
                su = (__import__("hs_mi").MiSetup if s.get("instances") else hs_setup.Setup)(
                    s, os.path.join(run_dir, ln["id"]), log)   # (setup.instances: N game_mi instances, hs_mi.py)
                su.prepare()
                su.make()
                su.level()
                __import__("hs_clone").NAMES = dict(getattr(su, "enemy_names", None) or {})   # (`read dlc` "@id")
                su.mods()
                su.pads()
                pid = su.start()
                broke = None
                logs = su.logs
                info.append("launch %s: copy %s, proxy md5 %s, game pid %d" % (ln["id"], su.copy,
                                                                               hs_setup.md5(su.proxy), pid))
            mi = su if getattr(su, "multi", False) and not attached else None   # (instance 1 plays on its bridge)
            be = LiveBackend(pid, logs, args.player, mi.pad_addr(1) if mi else args.pad, args.base)
            be.mi = mi
            if su and not attached and getattr(su, "ml_url", None):   # (setup launch_by modloader)
                be.ml_url, be.find_pid = su.ml_url, su.ml_game_pid
                if getattr(su, "mlpads", None):   # (setup ml_pads: instance 1 on its bridge; inst steps via hs_mi.step)
                    be.pad_s, be.mi = su.mlpads.pad_addr(1), su.mlpads
            r = Runner(kit, be, log, args.player)
            lm = r.mark()
            if not attached:      # (the game rewrote its logs at this start: the launch's lines start at 0)
                lm = {k: 0 for k in lm}
            for c in todo:
                if su and not attached:   # (the pad daemon still answers, or ours is started again)
                    if be._pad is not None:   # (first: an old one-connection daemon would not answer the probe, and a
                        be._pad.close()       # connection from before a restart would be dead)
                        be._pad = None
                    su.pads(quiet=True)
                recs = case_videos(kit, ln, c, args, pid, mi, run_dir, log)
                try:
                    r.run_case(c, lm, run_dir)
                finally:
                    case_videos_stop(recs, r.results, c, log)
                    if c.get("clips"):   # (review clips: the pieces to watch, found at read times)
                        __import__("hs_clips").collect(c, lambda: r.env(r.vars, r.logs), recs, run_dir, log)
            be.close()
            allres += r.results
            r = None
        except (Exception, SystemExit) as e:  # noqa: BLE001  (set-up broke: its cases are ERROR, never a FAIL)
            log("launch %s failed: %s: %s" % (ln["id"], type(e).__name__, e))
            broke = ln["id"]
            if r is not None:
                allres += r.results
            done = {c["id"] for c, _, _ in allres}
            allres += [(c, "ERROR", ["launch %s set-up/run broke: %s" % (ln["id"], e)]) for c in todo
                       if c["id"] not in done]
        finally:
            if su:
                su.stop(pads=not keep)
                try:   # (the launch's hodproxy.log kept as evidence before the copy goes [coordinator 2026-12-06])
                    import shutil
                    pl = su.logs()["proxy"]
                    if os.path.isfile(pl):
                        shutil.copyfile(pl, os.path.join(run_dir, "%s_hodproxy.log" % ln["id"]))
                except Exception as e:  # noqa: BLE001
                    log("hodproxy.log not kept: %s" % e)
                if not keep:
                    if s.get("cleanup", True):
                        try:
                            su.remove()
                        except Exception as e:  # noqa: BLE001
                            log("cleanup failed (remove by hand): %s" % e)
                    su = None
    if os.path.isfile(os.path.join(run_dir, "review", "clips.json")):   # (review clips: cut after the games are gone)
        __import__("hs_clips").render(run_dir, log, kit.get("title", ""))
    t1 = time.time()
    with open(os.path.join(run_dir, "results.json"), "w") as f:
        json.dump([{"id": c["id"], "result": res, "evidence": ev} for c, res, ev in allres], f, indent=1)
    if not args.no_record and allres:
        record(kit, allres, t0, t1, "; ".join(info), args.results or _cfg("results")
               or os.path.join(run_dir, "results.md"), args.index or _cfg("index"), log)
    n = {}
    for _, res, _ in allres:
        n[res] = n.get(res, 0) + 1
    log("%s run %s: %s" % ("FAIL" if n.get("FAIL") or n.get("ERROR") else "PASS", kit["kit"], ", ".join("%s %d" % kv for kv in sorted(n.items()))))
    return 1 if n.get("FAIL") or n.get("ERROR") else 0


def add_parser(sub):
    s = sub.add_parser("run", help="a kit file end to end")
    s.add_argument("kits", nargs="*")
    s.add_argument("--plan", action="store_true")
    s.add_argument("--check", action="store_true")
    s.add_argument("--coverage", action="store_true")
    s.add_argument("--launch")
    s.add_argument("--cases")
    s.add_argument("--lock-ok", action="store_true")
    s.add_argument("--holder", help="text of your own holder line in the Desktop lock (required with --lock-ok)")
    s.add_argument("--attach", action="store_true")
    s.add_argument("--proxy", help="the HoD proxy build under test, for kits whose setup says \"proxy\": \"ask\"")
    s.add_argument("--proxy-log", help="--attach: the game's hodproxy.log")
    s.add_argument("--game-log", help="--attach: the game's harmonyrecomp log")
    s.add_argument("--no-record", action="store_true")
    s.add_argument("--video", action="store_true", help='an MP4 of every case (as "record": true in the kit)')
    s.add_argument("--record", metavar="PATH", help="--video into this folder, or this F.mp4 (see the docstring)")
    s.add_argument("--results", help="results file to append to (default: config \"results\", else the run folder)")
    s.add_argument("--index", help="status index whose kit rows are updated (default: config \"index\", else none)")
    s.add_argument("--config", help="this PC's settings (default: hodsense.local.json beside hodsense.py)")


def cmd(args):
    import hs_setup
    hs_setup.load_config(args.config)
    try:
        if args.coverage:
            coverage(args.kits)
            return 0
        if args.check:
            for p in kit_files(args.kits):
                k = load_kit(p)
                print("ok", p)
                for w in look_scale_warnings(k):   # (LOOK shots below scale 1: a warning, never a failure)
                    print("  WARN look scale: " + w)
            return 0
        if len(args.kits) != 1:
            raise SystemExit("run: give one kit file (or --check / --coverage)")
        kit = load_kit(args.kits[0])
        KITDIR[0] = hs_setup.BASE[0] = kit_base(kit)
        if args.plan:
            plan_text(kit, set(args.launch.split(",")) if args.launch else None,
                      set(args.cases.split(",")) if args.cases else None)
            return 0
        return run_kit(kit, args)
    except KitError as e:
        print("FAIL kit: %s" % e)
        return 1


# ------------------------------------------------------------------------------------------------ selftest
class SimBackend:
    """A game with no game: hodsense's synthetic image (one player, one zombie) with a save model, a fake case-runner
    mod that answers RS/LS by writing log lines (and drops the first RS press), a fake meter with three bursts, and
    a fake sandbox agent. The clock is virtual: nothing sleeps."""

    def __init__(self, tmp):
        import hodsense as hs
        self.hs_mod = hs
        self.m, self.a = hs.synth()
        self.inv = 0x829345A0 + 0x3E8
        self.m.blocks[0x829345A0] = bytes(0x3E8 + 0x2100)
        self.m.put(0x829345A0 + 0x28, ">15I", *([0x33] + [0] * 14))
        self.tmp = tmp
        self.proxy = os.path.join(tmp, "hodproxy.log")
        open(self.proxy, "w").write("pad-message-box: on\n")
        self.t = 0.0
        self.case, self.n_cases, self.dropped, self.presses = 1, 4, False, []
        self.titles = ["actors", "grant boots +3", "hurt_self 20", "gravity 0.5"]
        self.snap = os.path.join(tmp, "snap.bin")
        self.p0 = None
        import ctrlmem as cm
        rec = cm.Recorder(self.m)
        rec.blocks = dict(self.m.blocks)   # (the whole image: in-process hodsense commands read it as a snapshot)
        rec.save(self.snap)

    def sense(self):
        return self.hs_mod.Sense(self.m)

    def log(self, line):
        open(self.proxy, "a").write(line + "\n")

    def press(self, btn, hold_ms=100):
        self.presses.append(btn)
        self.t += 1.0
        if btn == "RS":
            if not self.dropped:          # (the first RS is dropped, as menu presses closer than 1 s can be)
                self.dropped = True
                return
            self.case = self.case % self.n_cases + 1
            self.log("GC -> case %d %s" % (self.case, self.titles[self.case - 1]))
        elif btn == "LS":
            title = self.titles[self.case - 1]
            if title == "grant boots +3":
                self.m.put(self.inv + 0x230, ">B", 0x30)
            if title == "hurt_self 20":
                pb = self.a["PB"]
                self.m.put(pb + 4, ">f", 300.0)
                self.log("GC hurt event amount 20 self true")
            if title == "gravity 0.5":
                self.log("GC RUN %d %s SKIP/ERR: attempt to call nil" % (self.case, title))
                return
            self.log("GC RUN %d %s ok" % (self.case, title))

    def hold(self, btns, ms):
        self.presses.append("+".join(btns))
        self.t += ms / 1000.0

    def pad_seq(self, seq):
        self.presses.append(seq)

    def hs(self, argv):
        import io
        buf = io.StringIO()
        try:
            with capture(buf):
                rc = self.hs_mod.main(["--snapshot", self.snap] + argv)
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 1
        return rc or 0, buf.getvalue().splitlines()

    def log_path(self, src):
        if src == "proxy":
            return self.proxy
        if src.startswith("path:"):
            return os.path.join(self.tmp, src[5:])
        return ""

    def fps(self, seconds, window):   # (the synthetic game: 60 frames a second as is, 40 minimized)
        import hs_fps
        rate = 1.0 if window == "as_is" else 2.0 / 3
        c0 = self.t
        r = hs_fps.measure(lambda: (self.t - c0) * rate, self.now, self.sleep, seconds)
        return dict(r, window=window, hwnd=True, iconic=window == "minimized" or None,
                    power=dict(control=5, state=0, timer_kept=True, speed_kept=True))

    def peak(self):
        # quiet 0.15; bursts 4 s after the first sample (0.4 s long), at 8 s (0.9 s), at 12 s (1.6 s): 50 ms ticks
        if self.p0 is None:
            self.p0 = self.t
        k = round((self.t - self.p0) * 20)
        return 0.45 if (80 <= k < 88 or 160 <= k < 178 or 240 <= k < 272) else 0.15

    def listen_start(self, name):
        self.listen_t = self.t

    def listen_stop(self, name):        # (1.5 s at 16 kHz: silence, then hs_audio's synthetic voice 21 at 0.5 s)
        import hs_audio
        import numpy as np
        x = np.zeros(24000, np.float32)
        v = hs_audio._synth_voice(21, 16000, 0.6)
        x[8000:8000 + len(v)] += v
        return 16000, (x * 32767).astype("<i2").tobytes()

    def shot(self, name, run_dir, scale=NAV_SCALE):
        self.shot_scales = dict(getattr(self, "shot_scales", {}), **{name: scale})
        return "shots/%s.png" % name

    def box(self, line):
        return {"logs": "copied 3", "game": "pid 42"}.get(line, "ok")

    def box_pad(self, steps):
        return "ok"

    def box_hs(self, argv):     # (the "box" is the same synthetic game: the agent's JSON answer, round-tripped)
        rc, lines = self.hs(argv)
        return box_answer(json.dumps({"rc": rc, "out": lines}))

    def box_read(self, st):
        return box_read_value(self.box_hs, st)

    def ml(self, loader, path, body):
        return {"code": "ABCD"} if path.endswith("state") else {"ok": True}

    def run(self, argv):
        return 0, ["ran " + " ".join(argv)]

    def sleep(self, s):
        self.t += s

    def now(self):
        return self.t

    def close(self):
        pass


SIM_KIT = {
    "kit": "selftest", "title": "runner selftest",
    "status_rows": {"Selftest feature A": ["K1", "K2"], "Selftest feature B": ["K3", "K4"]},
    "case_mod": {"next": "RS", "run": "LS", "log": "proxy", "run_re": "GC RUN {n} {title}", "pick_re": "GC -> case {n} ",
                 "order": ["actors", "grant boots +3", "hurt_self 20", "gravity 0.5"]},
    "launches": [{"id": "L1", "cases": [
        {"id": "K1", "title": "grant", "steps": [{"read": "save", "as": "s0"}, {"kitcase": "grant boots +3"},
                                                 {"read": "save", "as": "s1"}],
         "expect": [{"log": "proxy", "re": r"GC RUN (\d+) grant boots \+3 ok", "as": "run"},
                    {"expr": "s1['owned'].get(0x230, (0,))[0] == 3 and s0['owned'].get(0x230) is None",
                     "what": "owned 0 -> 3"}, {"expr": "first('run')[0] == '2'", "what": "case 2 ran"}]},
        {"id": "K2", "title": "hurt", "steps": [{"read": "status", "as": "b"}, {"kitcase": "hurt_self 20"},
                                                {"read": "status", "as": "a"}, {"shot": "hurt"}],
         "expect": [{"expr": "approx(b['hp'] - a['hp'], 20)", "what": "HP -20"},
                    {"log": "proxy", "re": "hurt event amount 20 self true"},
                    {"eyes": "damage number shown", "shot": "hurt"}]},
        {"id": "K3", "title": "gravity (not in this build)", "steps": [{"kitcase": "gravity 0.5"}],
         "skip_if": [{"log": "proxy", "re": r"GC RUN \d+ gravity 0\.5 SKIP/ERR"}],
         "expect": [{"expr": "False"}]},
        {"id": "K4", "title": "tones and tools", "steps": [
            {"mark": "m"}, {"meter": 16, "hz": 20, "as": "mt"}, {"hs": "status"}, {"read": "ctrl",
                                                                                   "fields": ["hp", "state"], "as": "c"},
            {"box": "logs"}, {"ml": "/api/online/state", "loader": "box", "as": "st"}, {"run": ["py", "x.py"]},
            {"box_hs": "status"}, {"read": "status", "on": "box", "as": "bst"}, {"read": "save", "on": "box", "as": "bsv"},
            {"read": "frame", "on": "box", "as": "bfr"}, {"fps": 10, "as": "f1"},
            {"fps": 10, "window": "minimized", "as": "f2"}],
         "expect": [{"expr": "[round(l, 1) for s, l in bursts(mt)][:3] == [0.4, 0.9, 1.6]", "what": "burst lengths"},
                    {"expr": "f1['fps'] == 60.0 and f2['fps'] == 40.0 and f2['iconic'] and f2['power']['timer_kept']",
                     "what": "fps step (as is / minimized)"},
                    {"expr": "c['state'] == 1 and st['code'] == 'ABCD'", "what": "ctrl + loader reads"},
                    {"expr": "bst['hp'] > 0 and bst['slot'] == 1 and bsv['equipped'][1][0] == 0x33 and "
                             "len(enemies(bfr)) == 1", "what": "box reads (agent JSON)", "show": "round(bst['hp'])"},
                    {"log": "proxy", "re": "Traceback", "absent": True, "since": "m"}]},
        {"id": "K5", "title": "fails on a wrong value", "steps": [{"read": "status", "as": "p"}],
         "expect": [{"expr": "p['hp'] == 1", "what": "HP 1"}]},
        {"id": "K6", "title": "two PCs", "needs": "two-pc", "note": "the box side"}]}]}


def look_selftest(r, be, tmp):
    """LOOK shots (user, 2026-12-12): a shot an eyes expect cites is taken at scale 1, other shots keep their size;
    run --check warns (never fails) about a cited shot taken below 1, a cited one no step takes, an unnamed one."""
    assert be.shot_scales.get("hurt") == LOOK_SCALE, be.shot_scales   # (SIM_KIT K2: {"shot": "hurt"} + eyes "hurt")
    seen = []     # (LiveBackend: every hs command carries the run's pictures folder once the runner set it)
    lb = LiveBackend(1, {})
    lb.hs_mod = type("M", (), {"main": staticmethod(lambda argv: seen.append(argv) or 0)})()
    lb.hs(["status"])
    lb.shots_dir = os.path.join(tmp, "run", "shots")
    lb.hs(["overlay", "a"])
    assert "--shots-dir" not in seen[0] and seen[1][:2] == ["--shots-dir", lb.shots_dir], seen
    r.step({"shot": "nav1"}, {}, {}, tmp)
    r.step({"shot": "hurt", "scale": 0.5}, {}, {}, tmp)
    assert be.shot_scales["nav1"] == NAV_SCALE and be.shot_scales["hurt"] == 0.5, be.shot_scales
    names = {"a", "b", "bur"}
    assert look_cmd("overlay a", names) == "overlay a --scale 1"
    assert look_cmd("overlay a --scale 0.5", names) == "overlay a --scale 0.5"     # (explicit: kept, warned)
    assert look_cmd("overlay z", names) == "overlay z"                            # (not cited: untouched)
    assert look_cmd("burst bur --n 4 --bg", names) == "burst bur --n 4 --bg --scale 1"
    p = 'play --until clear --at "boss=overlay b" --at "end=overlay z --scale 0.5"'
    assert shlex.split(look_cmd(p, names)) == ["play", "--until", "clear", "--at", "boss=overlay b --scale 1", "--at",
                                               "end=overlay z --scale 0.5"], look_cmd(p, names)
    st = {"hs": "overlay q"}
    assert look_step(st, names) is st and look_step({"hs": "overlay a"}, names) == {"hs": "overlay a --scale 1"}
    kit = {"kit": "t", "title": "t", "launches": [{"id": "L", "cases": [
        {"id": "A", "steps": [{"shot": "a"}, {"shot": "n", "scale": 0.5}, {"hs": "overlay b --scale 0.75"},
                              {"hs": "burst bur --n 3 --scale 0.5 --bg"}, {"hs": "play --at \"end=overlay e --scale 0.5\""}],
         "expect": [{"eyes": "x", "shot": "a"}, {"eyes": "y", "shot": "b"}, {"eyes": "z", "shot": "bur_00_02"},
                    {"eyes": "w", "shot": "e"}, {"eyes": "v"}, {"eyes": "u", "shot": "gone"}]}]}]}
    assert look_names(kit) == {"a", "b", "bur_00_02", "bur", "e", "gone"}, look_names(kit)
    assert not validate(kit), validate(kit)
    w = look_scale_warnings(kit)
    assert len(w) == 5 and not [x for x in w if "'a'" in x] and [x for x in w if "'b'" in x and "0.75" in x] and \
        [x for x in w if "bur_00_02" in x and "0.5" in x] and [x for x in w if "'e'" in x] and \
        [x for x in w if "names no shot" in x] and [x for x in w if "'gone'" in x and "no step" in x], w
    assert not look_scale_warnings(SIM_KIT), look_scale_warnings(SIM_KIT)
    bad = json.loads(json.dumps(kit))
    bad["launches"][0]["cases"][0]["steps"] += [{"hs": "status", "scale": 0.5}, {"shot": "q", "scale": 2}]
    assert len([e for e in validate(bad) if "scale" in e]) == 2, validate(bad)


def selftest():
    import io
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="hs_run_")
    try:
        # folded play steps: the hook lines hs_play prints, read back by the expect helpers
        fl = ['play: stage x', '  snap start {"event":"start","enemies":[{"name":"z","hp":5,"boss":true}]}',
              '  snap kill:zombi {"event":"kill:zombi","enemies":[]}', '  hook boss: overlay a --scale 0.5 -> rc 0: ok',
              '  hook kill:zombi: read status -> skipped (more than 40 hook commands)', 'PASS play --until clear: met']
        assert [d["event"] for d in snaps(fl)] == ["start", "kill:zombi"] and snaps(fl, "kill")[0]["event"] == \
            "kill:zombi" and snap(fl, "room:3") is None and bosses(snap(fl, "start"))[0]["hp"] == 5, snaps(fl)
        st0 = '  snap start {"event":"start","kind":"stage","enemies":[],"clock":[1.0,300.0]}'
        endl = ('  snap end {"event":"end","t":360.0,"kind":"%s","me":null,"enemies":[],'
                '"clock":[null,null]}')
        dead = [st0, endl % "unreadable", "GAVE UP play --until clear: time limit: 6 min"]
        live, res = [st0, endl % "stage", "PASS play --until clear: met"], [st0, endl % "result"]
        why = ["GAVE UP play --until clear: %s for 3 s (game closed or crashed?)" % GONE_REASON]
        import hs_play
        assert hs_play.GONE_REASON == GONE_REASON

        class _BlkMem:   # (read mem + size: raw bytes as hex; None when unreadable)
            def raw(self, a, n):
                return bytes((a + i) & 0xFF for i in range(n)) if a < 0x1000 else None

        _bsn = type("S", (), {"mem": _BlkMem()})()
        assert Runner.read_sense(_bsn, {"read": "mem", "addr": "0x10", "size": 3}, 1) == "101112"
        assert Runner.read_sense(_bsn, {"read": "mem", "addr": "0x2000", "size": 3}, 1) is None
        try:
            Runner.read_sense(_bsn, {"read": "mem", "addr": "0x10", "size": 0}, 1)
            raise AssertionError("size 0 accepted")
        except KitError:
            pass
        assert "size" in STEP_KEYS and "size" in READ_STEP_KEYS
        assert game_gone(dead) and game_gone(why) and not game_gone(live) and not game_gone(res) and \
            not game_gone(fl) and end_snap(dead) is None and alive_at_end(live) and alive_at_end(res) and \
            not alive_at_end(fl) and not alive_at_end(why), (end_snap(dead), alive_at_end(live))

        class _GoneB:
            def __init__(self, lines):
                self.lines = lines

            def hs(self, argv):
                return 2, self.lines
            box_hs = hs
        for verb in ("hs", "box_hs"):
            for lines_, want in ((dead, False), (why, False), (live, True)):
                rg = Runner(SIM_KIT, _GoneB(lines_), out=lambda *_: None)
                got = rg.step({verb: "play --until clear", "ok_rc": [0, 1, 2]}, {}, {}, None)
                assert got[0] is want and (want or "closed or crashed" in got[1]), (verb, got)
        class _TitleB:      # (press until: the first START is taken but stays on the title; the second leaves it)
            def __init__(self, left_after):
                self.left_after, self.presses, self.waits = left_after, [], []

            def press(self, btn, ms=100):
                self.presses.append(btn)

            def hs(self, argv):
                self.waits.append(argv[1])
                if argv[1] == "expr:True":
                    return 0, ["PASS wait expr:True: title presence=0(title) book=None page=None"]
                left = len(self.presses) >= self.left_after
                return (0 if left else 1), ["%s wait msgbox: title presence=0(title) book=closed page=None%s" % (
                    "PASS" if left else "FAIL", " MSGBOX" if left else "")]
        for left_after, want, n in ((2, True, 2), (9, False, 3)):
            tb, tout = _TitleB(left_after), []
            got = Runner(SIM_KIT, tb, out=tout.append).step({"press": "START", "until": "msgbox", "tries": 3,
                                                              "timeout": 8}, {}, {}, None)
            assert got[0] is want and tb.presses == ["START"] * n and tb.waits[0] == "expr:True" and \
                sum("press START try" in x for x in tout) == n and "before:" in tout[0], (got, tb.presses, tout)
        tk = json.loads(json.dumps(SIM_KIT))
        tk["launches"][0]["cases"][0]["steps"] = [{"press": "START", "until": "msgbox", "tries": 3},
                                                  {"press": "A", "tries": 2}, {"wait": "title", "until": "msgbox"}]
        assert len([e for e in validate(tk) if "until / tries" in e]) == 2, validate(tk)
        assert hooks_ran(fl, "boss") == [dict(event="boss", cmd="overlay a --scale 0.5", rc=0, last="ok")] and \
            hooks_ran(fl, "kill")[0]["rc"] is None and play_ok(fl), hooks_ran(fl)
        fm = fl + ['  hook room:3: read music -> rc 0: {"state": 2, "playing": 4}', '  hook end: read music -> rc 1: null']
        assert hook_json(fm, "room:3") == [{"state": 2, "playing": 4}] and hook_json(fm, "kill") == [None] and \
            hook_json(fm, "end") == [None] and hook_json(fm, "boss") == [None], hook_json(fm)
        fk = json.loads(json.dumps(SIM_KIT))
        fk["launches"][0]["cases"][0]["steps"] = [{"hs": "play --until clear --snap room:x --at 'boss=play'"}]
        assert len([e for e in validate(fk) if "hook" in e or "play" in e]) == 2, validate(fk)
        fk["launches"][0]["cases"][0]["steps"] = [{"hs": "status", "with_box_hs": "play --until clear --snap room:x"},
                                                  {"box_hs": "status", "with_box_hs": "status"}]
        assert len([e for e in validate(fk) if "with_box_hs" in e or "room:x" in e or "event" in e]) >= 2, validate(fk)
        fk["launches"][0]["cases"][0]["steps"] = [{"hs": "status", "with_box_hs": "play --until clear --snap end"}]
        assert not [e for e in validate(fk) if "with_box_hs" in e or "play" in e], validate(fk)
        assert eval("bool(1)", {"__builtins__": {}}, dict(EXPR_BUILTINS))   # (kits use bool(...))
        assert not validate(SIM_KIT), validate(SIM_KIT)
        bad = json.loads(json.dumps(SIM_KIT))
        bad["launches"][0]["cases"][0]["steps"].append({"kitcase": "nope"})
        bad["launches"][0]["cases"][1]["expect"].append({"log": "proxy", "re": "(", "since": "zz"})
        errs = validate(bad)
        assert any("not in case_mod.order" in e for e in errs) and any("bad re" in e for e in errs) \
            and any("no mark" in e for e in errs), errs
        be = SimBackend(tmp)
        out = []
        r = Runner(dict(SIM_KIT, _path=os.path.join(tmp, "selftest.json")), be, out.append)
        lm = r.mark()
        for c in SIM_KIT["launches"][0]["cases"]:
            r.run_case(c, lm, tmp)
        got = {c["id"]: res for c, res, _ in r.results}
        assert got == {"K1": "PASS", "K2": "LOOK", "K3": "SKIP", "K4": "PASS", "K5": "FAIL", "K6": "NEEDS"}, \
            (got, "\n".join(out))
        assert be.presses[:3] == ["RS", "RS", "LS"], be.presses   # (dropped RS: no pick line, pressed again, then run)
        ev = dict((c["id"], e) for c, _, e in r.results)
        assert any("HP 1: no" in x for x in ev["K5"]), ev["K5"]
        assert any("[round(bst['hp']) = 320]" in x for x in ev["K4"]), ev["K4"]
        look_selftest(r, be, tmp)
        w2 = r.watch({"watch": "status", "player": [1, 2], "seconds": 0.1, "every_ms": 30, "with_pad": "X:40",
                      "with_box_pad": "RT"})   # (both players a tick)
        assert set(w2) == {1, 2} and w2[1] and w2[1][0]["slot"] == 1, w2
        n0 = len(out)     # (two hodsense commands meanwhile: this game's and the box's, e.g. a two-instance Dual Crush)
        w3 = r.watch({"watch": "status", "player": [1], "seconds": 0.1, "every_ms": 30, "with_hs": "status",
                      "with_box_hs": "status"})
        assert w3[1] and sum("with_hs 'status' rc 0" in x or "with_box_hs 'status' rc 0" in x for x in out[n0:]) == 2, out[n0:]
        # (a with_hs / with_box_hs play whose game closed fails the watch step)
        gone = ["PASS play --until clear: stopped, %s for 3 s" % GONE_REASON]
        for key, name in (("with_hs", "hs"), ("with_box_hs", "box_hs")):
            setattr(be, name, lambda argv: (0, gone))
            okg, txtg = r.step({"watch": "status", "seconds": 0.1, "every_ms": 30, key: "status"}, {}, {}, tmp)[:2]
            delattr(be, name)
            assert not okg and "closed or crashed" in txtg, (key, okg, txtg)
        # (two threads capturing at once, ending in the order that left one's buffer on sys.stdout)
        real, a_in, b_in, bufs = sys.stdout, threading.Event(), threading.Event(), [io.StringIO(), io.StringIO()]

        def cap_a():
            with capture(bufs[0]):
                a_in.set()
                b_in.wait(5)
                print("a")

        def cap_b():
            a_in.wait(5)
            with capture(bufs[1]):
                b_in.set()
                tha.join(5)
                print("b")
        tha, thb = threading.Thread(target=cap_a), threading.Thread(target=cap_b)
        tha.start()
        thb.start()
        thb.join(10)
        assert sys.stdout is real and [x.getvalue() for x in bufs] == ["a" + chr(10), "b" + chr(10)], [x.getvalue() for x in bufs]
        wk = dict(SIM_KIT, _path=os.path.join(tmp, "selftest.json"))
        wk["launches"] = [dict(wk["launches"][0], cases=[{"id": "W1", "title": "w", "steps": [
            {"watch": "status", "seconds": 1, "with_hs": "act dualcrush", "with_box_hs": "act dualcrush --answer"}],
            "expect": []}])]
        assert not [e for e in validate(wk) if "with_" in e], validate(wk)
        wk["launches"][0]["cases"][0]["steps"] = [{"hs": "status", "with_hs": "status"}]
        assert [e for e in validate(wk) if "with_hs" in e], validate(wk)
        # recording: CRLF results file (old bytes kept as a prefix), LF index (one row changed)
        res = os.path.join(tmp, "results.md")
        old_res = b"# Game test results\r\n\r\n## old section\r\n| a | b |\r\n"
        open(res, "wb").write(old_res)
        idx = os.path.join(tmp, "index.md")
        rows = ["# Test status index", "", "| Release | Feature | Status | Evidence | Still not covered |",
                "|---|---|---|---|---|", "| 0.9 | Selftest feature A | owed (kit) | Kit: x | everything |",
                "| 0.9 | Selftest feature B | owed (kit) | - | all |", "| 0.9 | Other | PASS | y | - |", ""]
        open(idx, "wb").write("\n".join(rows).encode())
        record(dict(SIM_KIT, _path=os.path.join(tmp, "selftest.json")), r.results, 0, 60, "sim", res, idx,
               out.append)
        nb = open(res, "rb").read()
        assert nb.startswith(old_res) and b"\r\n| K1 grant | **PASS** |" in nb and \
            b"\n" not in nb[len(old_res):].replace(b"\r\n", b""), nb[-400:]
        il = open(idx, "rb").read().decode().split("\n")
        assert il[4].startswith("| 0.9 | Selftest feature A | PARTIAL | \u00a7 ") and "earlier: Kit: x" in il[4] \
            and il[4].endswith("| K2 LOOK |"), il[4]
        assert il[5].startswith("| 0.9 | Selftest feature B | PARTIAL | ") and il[5].endswith("| K3 SKIP |"), il[5]
        assert [il[i] for i in (0, 1, 2, 3, 6, 7)] == [rows[i] for i in (0, 1, 2, 3, 6, 7)]
        # a row named twice or not at all is refused, the file untouched
        before = open(idx, "rb").read()
        try:
            update_index_row(idx, "Missing feature", "PASS", "x", "-")
            raise AssertionError("missing row accepted")
        except RuntimeError:
            pass
        assert open(idx, "rb").read() == before
        # the ID column (to-do migration): columns found by the header; a row matched by Feature or by its C- id
        idx6 = os.path.join(tmp, "index6.md")
        rows6 = ["# Test status index", "", "| ID | Release | Feature | Status | Evidence | Still not covered |",
                 "|---|---|---|---|---|---|", "| C-sense-a | 0.9 | Selftest feature A | owed (kit) | Kit: x | all |",
                 "| C-em-7 | 0.9 | Old item 7 | owed (game) | - | everything |", "| C-x-y | 0.9 | Other | PASS | y | - |", ""]
        open(idx6, "wb").write("\r\n".join(rows6).encode())
        update_index_row(idx6, "Selftest feature A", "PASS", "§ run", "-")
        update_index_row(idx6, "C-em-7", "PARTIAL", "§ run 2", "the rest")
        il6 = open(idx6, "rb").read().decode().split("\r\n")
        assert il6[4] == "| C-sense-a | 0.9 | Selftest feature A | PASS | § run; earlier: Kit: x | - |", il6[4]
        assert il6[5] == "| C-em-7 | 0.9 | Old item 7 | PARTIAL | § run 2 | the rest |", il6[5]
        assert [il6[i] for i in (0, 1, 2, 3, 6, 7)] == [rows6[i] for i in (0, 1, 2, 3, 6, 7)]
        # helpers
        assert values([{"s": 1}, {"s": 1}, {"s": 26}, {"s": 1}], "s") == [1, 26, 1]
        assert has_seq([1.6, 0.4, 0.95, 1.55, 0.4], [0.4, 0.9, 1.6]) and not has_seq([0.4, 1.6, 0.9], [0.4, 0.9, 1.6])
        assert subst({"ml": "/x", "body": {"code": "$h.code", "n": ["$l.1"]}}, {"h": {"code": "AB"}, "l": [5, 6]}) == \
            {"ml": "/x", "body": {"code": "AB", "n": [6]}}
        assert worn({"equipped": {3: [0, 0x620]}}, 0x620) and not worn({"equipped": {3: [0]}}, 0x620)
        assert mean({"p": [0.1, 0.3]}) == 0.2
        assert mastery({"mastery": {10: [0] * 5 + [40] + [0] * 44}}, 10, 5) == 40 and \
            mastery({"mastery": {"10": [7] * 50}}, 10, 49) == 7 and mastery({"mastery": {}}, 3, 0) == 0 and \
            mastery({"equipped": {}}, 10, 5) is None and mastery({"mastery": {10: [1] * 50}}, 10, 50) == 0
        # listen: a capture step writes the WAV; the expr helpers find the voice (references from a fake loader)
        import hs_audio
        vs = {}
        ok, txt = r.step({"listen": 1.5, "as": "q"}, vs, {}, tmp)
        assert ok and os.path.isfile(os.path.join(tmp, "audio_q.wav")) and "1.5 s" in txt, txt
        r._refs = hs_audio.Refs(lambda ch, vid: ("SYN_%d" % vid, 16000, hs_audio._synth_voice(vid, 16000, 0.6)))
        env = r.env(vs, {})
        assert eval("voice(q, 'x', [18, 21, 27]) == 21 and voices(q, 'x', [18, 21, 27])[0]['t'] == 0.5", env),             hs_audio.scores(vs["q"], "x", [18, 21, 27], r._refs)
        assert any("listen" in e for e in validate({"kit": "k", "title": "t", "setup": {}, "launches": [{"id": "L",
                   "title": "t", "cases": [{"id": "C", "title": "t", "steps": [{"listen": "go", "as": "q"}]}]}]}))
        # end_stage: refused outside a running stage (nothing written), then limit = elapsed + S, only that float
        import struct
        mg = 0x52000000
        be.m.blocks[mg] = bytes(0x110)
        ok, txt = r.step({"end_stage": 5}, vs, {}, tmp)
        assert not ok and "not in a stage" in txt, txt
        be.m.put(STAGE_MGR, ">I", mg)
        be.m.put(mg + 0x64, ">f", 1800.0)
        be.m.put(mg + 0x50, ">f", 42.5)
        be.m.put(mg + 4, ">I", 1)
        ok, txt = r.step({"end_stage": 5}, vs, {}, tmp)
        assert not ok and "not 3" in txt and be.m.read(mg + 0x64, 4) == struct.pack(">f", 1800.0), txt
        be.m.put(mg + 4, ">I", 3)
        be.m.put(mg + 0x64, ">f", float("nan"))
        ok, txt = r.step({"end_stage": 5}, vs, {}, tmp)
        assert not ok and "finite" in txt, txt
        be.m.put(mg + 0x64, ">f", 1800.0)
        before = be.m.blocks[mg]
        ok, txt = r.step({"end_stage": True}, vs, {}, tmp)
        after = be.m.blocks[mg]
        assert ok and struct.unpack(">f", after[0x64:0x68])[0] == 47.5 and \
            before[:0x64] + before[0x68:] == after[:0x64] + after[0x68:], txt
        ok, txt = r.step({"end_stage": 2.5}, vs, {}, tmp)
        assert ok and struct.unpack(">f", be.m.read(mg + 0x64, 4))[0] == 45.0, txt
        assert not end_stage(__import__("ctrlmem").Image(dict(be.m.blocks)))[0]   # (a snapshot can't write)
        for bad_s in (0, -1, "5", False, END_STAGE_MAX + 1):
            assert any("end_stage" in e for e in validate({"kit": "k", "title": "t", "launches": [{"id": "L", "cases": [
                {"id": "C", "title": "t", "steps": [{"end_stage": bad_s}]}]}]})), bad_s
        assert not validate({"kit": "k", "title": "t", "launches": [{"id": "L", "cases": [
            {"id": "C", "title": "t", "steps": [{"end_stage": 5}, {"end_stage": True}, {"wait": "result"}]}]}]})
        # cues: a watch of the cue slots names its starts
        import hs_sound
        ct = 0xE0300000
        if not be.m.read(hs_sound.CUE_SLOTS, 4):
            be.m.blocks[hs_sound.CUE_SLOTS & ~0xFFF] = bytes(0x1000)
        be.m.blocks[hs_sound._h(ct)] = bytes(2 * hs_sound.CUE_SIZE)
        be.m.put(hs_sound.CUE_SLOTS, ">I", ct)
        be.m.put(hs_sound.CUE_COUNT, ">I", 2)
        be.m.put(hs_sound.CUE_GEN, ">H", 4)
        be.m.put(hs_sound._h(ct), ">iH13s", -1, 4, b"VXJ_PROS_ATK")
        wc = r.watch({"watch": "cues", "name": "VXJ_PROS_ATK", "seconds": 0.1, "every_ms": 30})
        assert wc and all(s["last"] == "VXJ_PROS_ATK" for s in wc) and hs_sound.starts(wc) == [4], wc
        assert r.read({"read": "cues", "name": "VX_PROS_ATK"})["hits"] == []
        assert not validate({"kit": "k", "title": "t", "launches": [{"id": "L", "cases": [
            {"id": "C", "title": "t", "steps": [{"read": "cues", "name": "VX_A"},
                                                {"watch": "cues", "name": "VX_A", "seconds": 1}]}]}]})
        be.m.put(hs_sound.CUE_SLOTS, ">I", 0)
        # boss_hp / remove_enemy: the synthetic zombie (50/50 HP, no boss byte) at its object
        zo = [e for e in r.b.sense().entities() if e["kind"] == "E"][0]["obj"]
        hp_at = lambda: struct.unpack(">f", be.m.read(zo + ENEMY_HP, 4))[0]
        ok, txt = r.step({"boss_hp": 30}, vs, {}, tmp)
        assert not ok and "0 live boss-byte" in txt and hp_at() == 50.0, txt   # (no boss byte)
        be.m.put(zo + ENEMY_BOSS, ">B", 1)
        ok, txt = r.step({"boss_hp": 30}, vs, {}, tmp)
        assert not ok and hp_at() == 50.0, txt   # (max HP 50 < BOSS_HP_MIN_MAX)
        be.m.put(zo + ENEMY_HP, ">ff", 999999.0, 999999.0)
        ok, txt = r.step({"boss_hp": 30}, vs, {}, tmp)
        assert ok and hp_at() == 30.0 and "999999 -> 30" in txt, txt
        ok, txt = r.step({"boss_hp": 40}, vs, {}, tmp)
        assert not ok and hp_at() == 30.0, txt   # (never raises)
        ok, txt = r.step({"remove_enemy": "zombi"}, vs, {}, tmp)
        assert not ok and "boss byte" in txt and be.m.read(zo + ENEMY_DELETE, 1) == b"\0", txt
        be.m.put(zo + ENEMY_BOSS, ">B", 0)
        ok, txt = r.step({"remove_enemy": "skeleton"}, vs, {}, tmp)
        assert not ok and "0 live enemies" in txt, txt
        ok, txt = r.step({"remove_enemy": "ZOMBI"}, vs, {}, tmp)
        assert ok and be.m.read(zo + ENEMY_DELETE, 1) == b"\x01", txt
        ok, txt = r.step({"remove_enemy": "zombi"}, vs, {}, tmp)
        assert not ok, txt   # (already removed: no live match)
        be.m.put(zo + ENEMY_DELETE, ">B", 0)
        be.m.put(zo + ENEMY_HP, ">ff", 50.0, 50.0)
        # poison_kill: refused (nothing written) for no / a wrong-vtable match or a dying one; else HP 1, poison timers,
        # the poison byte last; ok only once the game sets the dying byte (here the fake sleep plays the game)
        snz = r.b.sense()
        pz = lambda: (hp_at(), be.m.read(zo + ENEMY_POISON, 1), be.m.read(zo + ENEMY_POISON_T, 8))
        before_pz = pz()
        ok, txt = r.step({"poison_kill": "skeleton"}, vs, {}, tmp)
        assert not ok and "0 live enemies" in txt and pz() == before_pz, txt
        ok, txt = r.step({"poison_kill": "zombi", "vt": "%08X" % ((snz.mem.u32(zo) + 4) & 0xFFFFFFFF)}, vs, {}, tmp)
        assert not ok and "0 live enemies" in txt and "with vtable" in txt and pz() == before_pz, txt
        be.m.put(zo + ENEMY_DYING, ">B", 1)
        ok, txt = poison_kill(snz, "zombi")
        assert not ok and pz() == before_pz, txt   # (a dying one is not a live match: _live_enemies drops it)
        be.m.put(zo + ENEMY_DYING, ">B", 0)
        slept = []
        ok, txt = poison_kill(snz, "ZOMBI", "%08X" % snz.mem.u32(zo), wait=1.0,
                              sleep=lambda s: (slept.append(s), be.m.put(zo + ENEMY_DYING, ">B", 1)))
        assert ok and hp_at() == 1.0 and be.m.read(zo + ENEMY_POISON, 1) == b"\x01" and \
            be.m.read(zo + ENEMY_POISON_T, 8) == struct.pack(">ff", 2.0, 0.0) and slept and "set by the game" in txt, txt
        be.m.put(zo + ENEMY_DYING, ">B", 0)
        be.m.put(zo + ENEMY_HP, ">f", 0.5)
        ok, txt = poison_kill(snz, "zombi", wait=0.2, sleep=lambda s: None)
        assert not ok and hp_at() == 0.5 and "no death within" in txt, txt   # (HP <= 1 is left; no death: FAIL)
        be.m.put(zo + ENEMY_POISON, ">B", 0)
        be.m.put(zo + ENEMY_POISON_T, ">ff", 0.0, 0.0)
        be.m.put(zo + ENEMY_HP, ">ff", 50.0, 50.0)
        for bad in ({"poison_kill": ""}, {"poison_kill": 3}, {"poison_kill": "x", "vt": "821E21A"},
                    {"poison_kill": "x", "vt": 0x821E21A0}, {"remove_enemy": "x", "vt": "821E21A0"}):
            assert validate({"kit": "k", "title": "t", "launches": [{"id": "L", "cases": [
                {"id": "C", "title": "t", "steps": [bad]}]}]}), bad
        assert not validate({"kit": "k", "title": "t", "launches": [{"id": "L", "cases": [
            {"id": "C", "title": "t", "steps": [{"poison_kill": "x1dr00", "vt": "821E21A0"}, {"poison_kill": "x1dr01"}]}]}]})
        for bad in ({"boss_hp": 0}, {"boss_hp": True}, {"boss_hp": BOSS_HP_MIN_MAX}, {"boss_hp": "5"},
                    {"remove_enemy": ""}, {"remove_enemy": 3}):
            assert validate({"kit": "k", "title": "t", "launches": [{"id": "L", "cases": [
                {"id": "C", "title": "t", "steps": [bad]}]}]}), bad
        assert not validate({"kit": "k", "title": "t", "launches": [{"id": "L", "cases": [
            {"id": "C", "title": "t", "steps": [{"boss_hp": 30}, {"remove_enemy": "ya_skl"}]}]}]})
        bad2 = json.loads(json.dumps(SIM_KIT))
        bad2["launches"][0]["setup"] = {"reuse": True}
        assert any("first launch" in e for e in validate(bad2))
        # every converted kit validates; coverage adds up
        hs_setup_cfg = __import__("hs_setup")
        if not hs_setup_cfg.CFG:
            hs_setup_cfg.load_config()
        files = kit_files(None) if kits_dir() else []
        for p in files:
            load_kit(p)
        cov = coverage(None, out=lambda m: None) if files else {}
        print("run: sim kit ok (%s); %d kit files valid, %d cases" % (", ".join("%s %s" % kv for kv in sorted(got.items())),
                                                                     len(files), sum(cov.values()) if cov else 0))
        # set-up plan (offline): forbidden copies refused; lock parsing
        import hs_setup
        try:
            hs_setup.plan({"copy": "game"})
            raise AssertionError("copy=game accepted")
        except ValueError:
            pass
        assert any("fast start" in x for x in hs_setup.plan({"copy": "game_hs", "start": {"number": 12}}))
        lk = os.path.join(tmp, "lock.md")
        open(lk, "w").write("# lock\n\n## Current holder\nnone\n")
        assert not hs_setup.lock_ok("hodsense runner", lk)[0]
        open(lk, "w").write("# lock\n\n## Current holder\nGAME TESTING - hodsense runner (since ...)\n")
        assert hs_setup.lock_ok("hodsense runner", lk)[0] and not hs_setup.lock_ok("other session here", lk)[0]
        assert not hs_setup.lock_ok("hodsense", lk)[0]          # (too short to tell sessions apart)
        saved = dict(hs_setup.CFG)
        hs_setup.CFG.clear()
        assert hs_setup.lock_ok(None)[0]                         # (no lock file configured: --lock-ok alone)
        hs_setup.CFG.update(saved)
        # hand-written "text" expects: literal words, any whitespace
        assert re.search(text_re("GC RUN 3 hod.sound (x)"), "GC  RUN 3\thod.sound (x) ok")
        bad3 = json.loads(json.dumps(SIM_KIT))
        bad3["launches"][0]["cases"][0]["expect"] = [{"log": "proxy", "re": "a", "text": "a"}]
        assert any("re or text" in e for e in validate(bad3))
        assert hs_setup.resolve("lv.json", "/k").replace("\\", "/") == "/k/lv.json"
        # a folder mod (as the examples ship) packs into a .hodmod with its script at the manifest's path
        ex = os.path.join(REPO, "examples", "script_features", "debug_inspect")
        if os.path.isdir(ex):
            import io
            import zipfile
            z = zipfile.ZipFile(io.BytesIO(hs_setup.pack_folder(ex)))
            assert any(n.endswith("files/behaviour/main.lua") for n in z.namelist()), z.namelist()
        print("run: recording, index rows, set-up plan and lock ok")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
