"""hodsense part 17: multi-instance kits - N game copies on THIS PC (the folder game_mi, kit work/mi_kit), each
one driven and read through Game-sense. Design and decisions: docs/research/MULTI_INSTANCE_GAMESENSE.md.

A launch whose setup has "instances" is set up by MiSetup (not hs_setup.Setup): the old multi-instance harness
(work/mi_harness.py, work/multi_instance/mih.py, work/gameport_check/mictl.py) is used as the library that starts the
room server, the pad daemon padd.py (X360 pads 1-4 + the pad-4 owner block), the kit's Mod Loader and the instances
(Play = instance 1, Start Instance n), and stops all of it by PID. Nothing here brings a window to the front or sends
keys: the games start without the focus (HOD_START_NOACTIVATE), sit behind the user's windows (tile = HWND_BOTTOM,
SWP_NOACTIVATE) and are seen by PrintWindow.

  "setup": {"instances": {"n": 2-6, "mods": {mod id: {"enabled": true, "options": {..}}},
                          "override": {"n": 2, "drop": [uuid, ..], "env": {"K": "V"}}, "focus_watch_s": 5, "tile": true,
                          "tunnel": true, "env": {"K": "V"}},
            "level": {"make": SCRIPT, "json": LEVEL.json, "id", "name", "title", "chapter": 12-31 | 33 and up,
                      "modules": [clone name, ..]},   (level: optional; 33 and up needs netplay "when": "after_start")
            "netplay": {"enabled": true, "name", "server", "when": "make" | "after_start"}}   (game_mi's toml: MiSetup.netplay)

setup.level (the custom test level): made by its script, exported by work/mi_kit's editor and installed by mi_kit's
Mod Loader (in this process, before the stack's Mod Loader starts) into game_mi's content folder. Every instance reads
that one folder: Play's --user_data_root is game_mi/user, and each Start Instance / inst_override instance's
user/0000000000000000 is a junction to it (instances.prepare), so all copies hold the same chapter data before they
start. level.modules: clone names (DLL_XXXXX) whose built modules (projects/enemymods/<name>, untracked, so not in the
kit's tools) are copied into the kit's module store before the export, as hs_setup's setup.files does for one game. remove() takes it out again (Mod Loader forget: the package, the list entry, the exported file, the editor
project when this run wrote it); leftovers are taken out before the install (stale_entries: the same export path,
file name or level id; for a Survival arena every installed zz* test arena, and other installed arenas stop it, but not on
an OpenHoD build with "survival-chapters": Survival's chapter is chosen in the lobby there, `lobby create --mode survival
--chapter N`, and no survival-arena mod is needed). The
online lobby's chapter row is not learned, so a stage start is not steered there: the `windows` read names each
instance's selected chapter (GameData+0xFC3 -> the stage list entry's chapter) and on_level / level_listed, so a kit's
expects FAIL by name when the stage is not the kit's level.

instances.env: {"K": "V"} (strings) put into the kit Mod Loader's environment at its start (mictl.ml_start), so the
games it starts inherit them (e.g. a dev-only HOD_DEV_FEATURES the loader reads). HOD_FAKE_STEAM, HOD_TUNNEL_NETEM,
HOD_START_NOACTIVATE and HOD_PAD_OWNER are the stack's own and refused.

instances.tunnel true: the Steam tunnel instead of the room server, as work/mi_harness.py --tunnel does it: no room
server and no search_only; the kit's Mod Loader starts with HOD_FAKE_STEAM=1 (netem.LocalSteam: a test room on this
PC alone) and HOD_TUNNEL_NETEM=<launch run folder>/netem.json (written {} = conditions off before the loader starts;
the bridge rereads it whenever it changes). The starts are the old harness's tunnel_host / tunnel_join ones: the
loader's /api/online/host (wait for phase "hosting" with an own_address), /api/online/steady on (Steadier
connection, as the old harness), /api/online/launch (instance 1, its toml gets the tunnel's values), then
/api/online/guest once per instance 2..n (the loader's "Add a local guest": the next free instance, its own slot).
The game's own room steps are the same as with the room server (the old harness drove nav.json's host / join in both
modes), so a kit's lead-in stays `lobby create` on instance 1 and `lobby quick` on the others. There is no room
server log: whether a guest joined shows in instance 1's game log (`inst1_game` expects). At the end the loader is
asked to leave the room (/api/online/leave: it puts game_mi's toml back once the games are closed; its next start
does it otherwise). Not with override (Start Instance only), setup.netplay (the tunnel writes the toml) or a level
chapter above 32 (the loader refuses an online room then). The work/mi_kit Mod Loader must have netem.py with
LocalSteam (checked before the stack starts).

Steps (on top of hs_run's; instance 1 is the launch's own game, so plain hs / press / pad / read / watch act on it):
  {"inst_hs": "lobby quick --mode coop", "inst": 2}   a hodsense command on instance n (its PID, its pad, its local
        player): run as its own process, so several can run at once; same rc rules as hs ("ok_rc"). A `read KIND`
        command's value ("as") is its JSON, any other command's its output lines.
  {"inst_pad": "R:600,_:200", "inst": 2}             timed holds on instance n's pad (hs_run's pad grammar)
  {"inst_stop": 1}                                   end instance n's game by its own PID mid-run (the host quitting):
        later windows read it as no window (up false), hs / pad steps on it fail by name, the end stop skips it.
        With setup.ml_pads n is 2 to 4 (instance 1 is the launch's own game): the game goes without a goodbye, as in a
        crash, and {"ml": "/api/launch_instance", "body": {"n": n}} may start it again at once, on the same pad
  {"netem": {"seed": 1, "default": {"delay_ms": 25, "loss": 0.05}, "links": {"1>2": {..}}}}   (tunnel launches only)
        writes that profile (hs_netem.py's format) to <run>/netem.json at
        once (a temp file, then os.replace, as netmatrix.write_profile); the bridge rereads it within 0.25 s of a change
        (Netem.reload: mtime and size; outage_at_s counts from that reread).
        {} = conditions off; {"netem": "PATH.json"} reads the profile from that file (kit-relative). The step text and
        the launch log carry the profile written; "as" gets it.
  {"windows": 5, "sheet": "NAME", "as": "w"}          per instance: window up, foreground, minimized, PrintWindow
        picture lit (not black), mean brightness, game frames per second over the seconds (stage clock x 60),
        focus seen at its start, local player slot, the selected chapter (stage_pos, chapter, stage_name, chapters =
        the stage list's chapter numbers; level_chapter, level_listed, on_level with setup.level, else None) and the
        running stage (run_index = stage manager +0x0C, run_chapter, run_name, on_run_level: Survival runs the position
        +0xFC3 on a build with "survival-chapters"; on an older one the arena of the survival-arena mod, whatever +0xFC3 says);
        "sheet" also writes every window side by side (shots/NAME.png).
  "with_inst_hs": {"2": "play --minutes 2 --no-learn", ..} on an hs, inst_hs or watch step: those commands run on
        those instances meanwhile (a folded autoplay on several instances at once); their lines go to the var
        "with_as" as {n: lines} (a `read KIND` there: last_json(var[n]) in an expect gives its JSON, unlike an inst_hs
        step's "as"); "with_ok_rc" (default [0]) and "with_wait" (s, default 900) as box_ok_rc / box_wait.
  {"watch": "ctrl", "inst": 2, "with_inst_pad": {"1": "A:120,_:300"}, ..}  a watch step may sample instance n's
        memory ("inst": its players, its local slot) and hold another instance's pad meanwhile ("with_inst_pad":
        {n: inst_pad sequence}): what one machine does, read frame by frame on another.
Logs: expects may read "inst<n>_proxy" / "inst<n>_game" (instance n's hodproxy.log / OpenHoD.log) and "room"
(the local room server's log, hrnp.log, room-server launches only: "<name> connected to room CODE (N members)" lines,
mih.RoomLog.RE_JOIN; so a kit expects the member count, e.g. {"log": "room", "re": r"connected to room \w{6} \(2
members\)", "since": "launch"}).

Pads: instance n's hodsense pad address is a bridge here (127.0.0.1, a free port) that speaks paddaemon.py's lines
('set A,R' / 'reset') and passes them to padd.py as pad min(n, 4); for instances 4-6 (one shared pad 4) every line
first names the instance in the owner block ('owner 4 n'), so only that copy's proxy reads it (HOD_PAD_OWNER). A
sharer whose proxy log lacks the owner-mode line fails the step (never a focus grab). Only one pad-4 sharer may act
at a time (validate refuses two in one step).

setup "ml_pads": N (2-4; only with "launch_by": "modloader", never with setup.instances): the kit's own Mod Loader starts
the games (its ml steps: Play / the fork online panel's start = instance 1, launch_instance n = instance n), each on its
own XInput pad n (the kit's loader_data/instances.json own_pads, put back at stop). Game-sense starts padd.py's pads
1..N by own PID instead of its one-pad daemon, a bridge per game (MlPads), and instance 1's backend plays on bridge 1.
inst_hs / inst_pad / with_inst_hs / with_inst_pad / watch "inst" work as above (instance n's PID = the n-th game the
loader started); windows and netem need setup.instances. setup.env goes into the loader's environment, so
every game it starts inherits it. Logs: "path:" expects (the loader's game_logs/1 and instances/<n> folders).

setup "keep_alive" (true | {"every_s": S}, hs_setup's form) with setup.instances: the same test-only Lua mod
(data/keep_alive) goes into the kit Mod Loader's store for this launch as hodsense-keep-alive.hodmod (packed with
that EVERY_S, taken out again at the end) and is enabled in the kit's hodmods.json next to instances.mods. Every
instance loads it, and the mod acts only on its own machine's (local) player, so each instance keeps its own player
alive: a co-op game over can't end the stage before a kit's reads. At stop each instance's proxy log is counted
("keep_alive instance n: on, H heals, K killing hits cut"; NOT SEEN when the mod did not load there).
"""
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

import hs_net
import hs_slots

HERE = os.path.dirname(os.path.abspath(__file__))
if "__compiled__" in globals():   # (compiled into hodtools: the modules sit in tools/, this folder holds the data)
    HERE = os.path.join(HERE, "hodsense")
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
WORK = os.path.join(REPO, "work")          # (the old harness: dev checkout only)
HODSENSE = os.path.join(HERE, "hodsense.py")

MAX_INST, SHARED_PAD = 6, 4
VERBS = {"inst_hs", "inst_pad", "windows", "inst_stop", "netem"}
KEYS = {"inst", "with_inst_pad", "with_inst_hs", "with_as", "with_ok_rc", "with_wait", "sheet"}
WITH_ON = ("hs", "inst_hs", "inst_pad", "watch")
ON_INSTANCE = ("watch", "api", "poison_kill", "boss_hp", "remove_enemy", "pad_line")   # (runner steps that take "inst": act on that instance)
INST_LOG = re.compile(r"^inst([1-6])_(proxy|game)$")
SETUP_KEYS = {"n", "mods", "override", "focus_watch_s", "tile", "hodmods", "tunnel", "env"}
STACK_ENV = ("HOD_FAKE_STEAM", "HOD_TUNNEL_NETEM", "HOD_START_NOACTIVATE", "HOD_PAD_OWNER")   # (the stack sets these)
KEEP_ALIVE_FILE = "hodsense-keep-alive.hodmod"   # (setup.keep_alive: the packed mod's name in the kit's store)
NETEM_FILE = "netem.json"            # (tunnel launches: <launch run folder>/netem.json, HOD_TUNNEL_NETEM)
NOT_WITH_INSTANCES = ("attach", "save_patch", "save_items", "files", "mods", "reuse", "prepare")
LEVEL_KEYS = {"make", "json", "id", "name", "title", "chapter", "modules"}
FIRST_CHAPTER, LAST_CHAPTER = 12, 31     # (Mod Loader: 1-11 base game + official DLC; 32 kept for the editor's Play)
EDITOR_CHAPTER, TOP_CHAPTER = 32, 999999   # (33-99: the HoD proxy's "chapters" feature, named by Play's start_setup; above:
#                                          an OpenHoD build with "chapters-any", modloader.top_chapter)
STAGE_MGR, MGR_ELAPSED = 0x8291D9C8, 0x50
STAGE_LIST = (0xCC, 0xD0)            # stage manager +0xCC/+0xD0: the stage list (entry +0 chapter, +0x10 -> name) [data]
SEL_STAGE = 0x82933588 + 0xFC3       # u8 GameData+0xFC3: the chosen list position, the stage a start loads; online
#                                      the synced chapter [code FAST_PLAY 3; ONLINE_SYNC_AND_DESYNC "Stage" CONFIRMED]
MGR_INDEX, IDLE_INDEX = 0x0C, 0xFFFFFFFF   # stage manager +0x0C: the list index of the running stage (-1: none);
#                                      Survival runs +0xFC3 too on a build with "survival-chapters" (SURVIVAL_CHAPTERS.md); an older one ignores it
#                                      and runs index 0 or the survival-arena mod's arena (hodlib/survivalarena.py, SURVIVAL_STAGES.md)
SURV_SETS = ("package/data/stage/survival_set.dat", "package/data/stage/survival_set_hard.dat")   # (a Survival arena)
LIT_LEVEL, LIT_SHARE = 16, 0.02      # (a picture is "lit" when > 2 % of its pixels are brighter than 16/255)
PADD_LOCK = threading.RLock()        # (one padd.py line sequence at a time: pad 4's owner + its set stay together)


def shared(n):
    return n >= SHARED_PAD


def pad_of(n):
    return min(n, SHARED_PAD)


# ------------------------------------------------------------------------------------------------ validation
def launch_instances(kit, ln):
    s = dict(kit.get("setup") or {})
    s.update(ln.get("setup") or {})
    return s, s.get("instances")


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def own_ok_rc(st):
    """Whether a step's with_ok_rc is for the runner's own with_hs / with_box_hs on a watch."""
    return "watch" in st and ("with_hs" in st or "with_box_hs" in st)


def validate_launch(kit, ln):
    """Errors of a launch's multi-instance parts (setup.instances, inst steps, inst logs; [] for a plain launch) and
    of every launch's setup.netplay form."""
    errs = []
    s, inst = launch_instances(kit, ln)
    lid = ln.get("id", "?")
    n = 1
    if inst is not None:
        if not isinstance(inst, dict):
            return ["%s: setup.instances must be an object" % lid]
        for key in inst:
            if key not in SETUP_KEYS:
                errs.append("%s: setup.instances: unknown key %r" % (lid, key))
        n = inst.get("n")
        if not isinstance(n, int) or isinstance(n, bool) or not 2 <= n <= MAX_INST:
            errs.append("%s: setup.instances.n must be 2-%d" % (lid, MAX_INST))
            n = MAX_INST
        for key in NOT_WITH_INSTANCES:
            if s.get(key) is not None:     # (null: a launch drops a kit-wide key, e.g. "mods": null)
                errs.append("%s: setup.%s does not go with setup.instances (game_mi and work/mi_kit are used as they "
                            "are; mods go in instances.mods)" % (lid, key))
        errs += level_errs(lid, s.get("level"))
        errs += instance_levels_errs(lid, s, n)
        ch = (s.get("level") or {}).get("chapter") if isinstance(s.get("level"), dict) else None
        np = s.get("netplay") if isinstance(s.get("netplay"), dict) else {}
        if isinstance(ch, int) and ch > EDITOR_CHAPTER and np.get("when") != "after_start":
            errs.append("%s: setup.level.chapter %d (above 32) with instances needs setup.netplay {\"when\": "
                        "\"after_start\"}: Play (the Mod Loader's Start) refuses a chapter above 32 while game_mi's "
                        "online play is on" % (lid, ch))
        if s.get("level") and s.get("cleanup", True) is False:
            errs.append("%s: setup.cleanup false would leave the level installed in game_mi (shared by later runs)"
                        % lid)
        if not isinstance(inst.get("mods", {}), dict):
            errs.append("%s: setup.instances.mods is {mod id: {\"enabled\": true, ..}}" % lid)
        hm = inst.get("hodmods", [])
        if not (isinstance(hm, list) and all(isinstance(x, str) and x.endswith(".hodmod") for x in hm)):
            errs.append("%s: setup.instances.hodmods is a list of .hodmod file paths (put into the kit's Mod Loader "
                        "store for this launch, taken out again at the end; enable them in instances.mods)" % lid)
        pr = s.get("proxy")
        if pr is not None and not (isinstance(pr, str) and pr):
            errs.append("%s: setup.proxy is \"ask\" (--proxy PATH) or a dxgi.dll path" % lid)
        ov = inst.get("override")
        if ov is not None:
            k = _int(ov.get("n")) if isinstance(ov, dict) else None
            if k is None or not 2 <= k <= n:
                errs.append("%s: setup.instances.override.n must be 2-%d (instance 1 is Play)" % (lid, n))
            elif set(ov) - {"n", "drop", "env"}:
                errs.append("%s: setup.instances.override: keys n, drop, env" % lid)
        env = inst.get("env", {})
        if not (isinstance(env, dict) and all(isinstance(k, str) and k and isinstance(x, str) for k, x in env.items())):
            errs.append("%s: setup.instances.env is {\"NAME\": \"value\", ..} (strings)" % lid)
        else:
            for k in sorted(set(env) & set(STACK_ENV)):
                errs.append("%s: setup.instances.env: %s is set by the stack itself" % (lid, k))
        tun = inst.get("tunnel", False)
        if not isinstance(tun, bool):
            errs.append("%s: setup.instances.tunnel is true or false" % lid)
        elif tun:
            if ov is not None:
                errs.append("%s: setup.instances.tunnel does not go with override (the tunnel's guests are the Mod "
                            "Loader's Start Instance)" % lid)
            if s.get("netplay") is not None:
                errs.append("%s: setup.netplay does not go with setup.instances.tunnel (the tunnel writes game_mi's "
                            "netplay lines itself)" % lid)
            if isinstance(ch, int) and ch > EDITOR_CHAPTER:
                errs.append("%s: setup.level.chapter %d with setup.instances.tunnel: the Mod Loader refuses an online "
                            "room while a chapter above 32 is installed" % (lid, ch))
    elif s.get("instance_levels") is not None:
        errs.append("%s: setup.instance_levels goes with setup.instances (a level per game instance)" % lid)
    ml = False   # (setup.ml_pads: the kit Mod Loader's own games on pads 1..N; MlPads)
    mlp = s.get("ml_pads")
    if mlp is not None:
        if not isinstance(mlp, int) or isinstance(mlp, bool) or not 2 <= mlp <= ML_GAMES_MAX:
            errs.append("%s: setup.ml_pads must be 2-%d" % (lid, ML_GAMES_MAX))
        elif mlp > ML_PADS_MAX and __import__("hs_setup").pad_kind(s) == "vigem":
            errs.append("%s: setup.ml_pads %d needs software pads, and this launch uses ViGEm (Windows has %d pads)"
                        % (lid, mlp, ML_PADS_MAX))
        elif s.get("launch_by") != "modloader":
            errs.append("%s: setup.ml_pads goes with setup.launch_by \"modloader\" (the kit Mod Loader's own games)"
                        % lid)
        elif inst is not None:
            errs.append("%s: setup.ml_pads does not go with setup.instances (game_mi has its own pads)" % lid)
        else:
            ml, n = True, mlp
    import hs_setup
    errs += hs_setup.netplay_errs(lid, s.get("netplay"))   # (every launch: one form for both set-ups)
    errs += hs_setup.kind_files_errs(lid, s.get("features"), s.get("kind_files"))
    ka = s.get("keep_alive")
    if isinstance(ka, dict) and ka.get("mem") is True and inst is None and not ml:
        errs.append("%s: setup.keep_alive.mem (the memory heal loop) needs setup.instances or setup.ml_pads; a single "
                    "game uses the Lua form" % lid)
    for c in ln.get("cases") or []:
        where = "%s/%s" % (lid, c.get("id"))
        for st in c.get("steps") or []:
            v = next((x for x in st if x in VERBS), None)
            mine = v or any(k in st for k in KEYS if not (k == "with_ok_rc" and own_ok_rc(st)))
            if not mine:
                continue
            if ml and v in ("windows", "netem"):
                errs.append("%s: %s needs a launch with setup.instances (not ml_pads)" % (where, v))
                continue
            if ml and v == "inst_stop" and st[v] == 1:
                errs.append("%s: inst_stop 1 does not go with setup.ml_pads (instance 1 is the launch's own game: hs close)" % where)
                continue
            if inst is None and not ml:
                errs.append("%s: %s needs a launch with setup.instances (or setup.ml_pads)"
                            % (where, v or "with_inst_hs/inst"))
                continue
            errs += validate_step(st, v, n, where, ml)
            if v == "netem" and not inst.get("tunnel"):
                errs.append("%s: netem needs setup.instances.tunnel true (the profile is read by the tunnel's bridge)"
                            % where)
        for e in (c.get("expect") or []) + (c.get("skip_if") or []):
            m = INST_LOG.match(str(e.get("log", "")))
            if m and (inst is None or int(m.group(1)) > n):
                errs.append("%s: log %s: no such instance in this launch" % (where, e["log"]))
            if e.get("log") == "room" and (inst is None or inst.get("tunnel")):
                errs.append("%s: log room: only a room-server launch (setup.instances without tunnel) has a room "
                            "server log" % where)
    return errs


def level_errs(lid, lv):
    """Errors of a multi-instance launch's setup.level ([] for none)."""
    if lv is None:
        return []
    if not isinstance(lv, dict) or not isinstance(lv.get("json"), str) or not lv["json"]:
        return ["%s: setup.level with instances is {\"json\": LEVEL.json, \"make\": SCRIPT, \"id\", \"name\", \"title\", "
                "\"chapter\"}" % lid]
    errs = ["%s: setup.level: %r does not go with setup.instances (keys %s)" % (lid, k, ", ".join(sorted(LEVEL_KEYS)))
            for k in sorted(set(lv) - LEVEL_KEYS)]
    for k in ("make", "id", "name", "title"):
        if k in lv and not (isinstance(lv[k], str) and lv[k]):
            errs.append("%s: setup.level.%s must be a non-empty string" % (lid, k))
    mods = lv.get("modules", [])
    if not (isinstance(mods, list) and all(isinstance(m, str) and re.fullmatch(r"DLL_[A-Za-z0-9]{5}", m) for m in mods)):
        errs.append("%s: setup.level.modules is a list of clone names (DLL_XXXXX)" % lid)
    ch = lv.get("chapter")
    if ch is not None and (not isinstance(ch, int) or isinstance(ch, bool) or ch == EDITOR_CHAPTER
                           or not FIRST_CHAPTER <= ch <= TOP_CHAPTER):
        errs.append("%s: setup.level.chapter must be %d-%d or %d-%d (33 and up: what the game takes; or left "
                    "out: the first free one of %d-%d)" % (lid, FIRST_CHAPTER, LAST_CHAPTER, EDITOR_CHAPTER + 1,
                                                          TOP_CHAPTER, FIRST_CHAPTER, LAST_CHAPTER))
    return errs


def instance_levels_errs(lid, s, n):
    """Errors of setup.instance_levels {"2": {"json": ..}, ..} of a multi-instance launch ([] without the key): instance
    k's own level, served over the shared setup.level's chapter by instance k's own redirect table (KitLevel.
    install_instance). Instance 1 is Play's game: its level is setup.level and never overridden."""
    il = s.get("instance_levels")
    if il is None:
        return []
    w = "%s: setup.instance_levels" % lid
    if not isinstance(il, dict) or not il:
        return ["%s is {\"2\": {\"json\": LEVEL.json, ..}, ..} (instance number -> its level)" % w]
    errs = []
    if not isinstance(s.get("level"), dict):
        errs.append("%s needs setup.level (the shared level whose chapter the instances' levels take the place of)" % w)
    inst = s.get("instances") if isinstance(s.get("instances"), dict) else {}
    if inst.get("tunnel"):
        errs.append("%s does not go with setup.instances.tunnel (the Mod Loader picks the tunnel's guests, not the kit)" % w)
    ov = inst.get("override") if isinstance(inst.get("override"), dict) else {}
    import hs_setup
    for key, lv in il.items():
        k = _int(key) if isinstance(key, str) and key.isdigit() else None
        if k == 1:
            errs.append("%s: instance 1 is Play's game: its level is setup.level, never overridden" % w)
            continue
        if k is None or not 2 <= k <= n:
            errs.append("%s: %r is no instance of this launch (2-%d)" % (w, key, n))
            continue
        if ov.get("n") == k:
            errs.append("%s: instance %d is started by setup.instances.override, not Start Instance: its own redirect "
                        "table is never written" % (w, k))
        where = "%s[%s]" % (w, key)
        if not isinstance(lv, dict) or not isinstance(lv.get("json"), str) or not lv["json"]:
            errs.append("%s is {\"json\": LEVEL.json, \"make\": SCRIPT, \"id\", \"name\", \"title\"}" % where)
            continue
        errs += [e.replace("%s: setup.level" % lid, where) for e in level_errs(lid, lv)
                 if "setup.level.chapter" not in e and "setup.level.modules" not in e]
        for bad in ("chapter", "modules"):
            if bad in lv:
                errs.append("%s: %r does not go there (the chapter is the shared level's; a clone module cannot be "
                            "served per instance)" % (where, bad))
        mk = lv.get("make")
        if mk is not None and not isinstance(mk, str):
            continue
        if mk:
            if not os.path.isfile(hs_setup.rel(mk)):
                errs.append("%s.make: %s is not a file" % (where, mk))
        else:
            path = hs_setup.rel(lv["json"])
            try:
                with open(path, encoding="utf-8") as f:
                    ok = isinstance(json.load(f), dict)
            except (OSError, ValueError):
                ok = False
            if not ok:
                errs.append("%s.json: %s is not a level file (a JSON object): level name not found or unreadable"
                            % (where, lv["json"]))
    return errs


def _cmd_errs(cmd, where, what):
    import hs_play
    try:
        argv = shlex.split(cmd) if isinstance(cmd, str) else None
    except ValueError as e:
        return ["%s: %s %r: %s" % (where, what, cmd, e)]
    if not argv or argv[0] == "run":
        return ["%s: %s %r: a hodsense command (not run)" % (where, what, cmd)]
    errs = []
    if argv[0] == "play":
        for i, x in enumerate(argv):
            try:
                if x == "--snap" and i + 1 < len(argv):
                    hs_play.parse_event(argv[i + 1])
                elif x == "--at" and i + 1 < len(argv):
                    hs_play.parse_at(argv[i + 1])
            except SystemExit as e:
                errs.append("%s: %s" % (where, e))
    return errs


def validate_step(st, v, n, where, own_pads=False):
    """own_pads: every game has pads of its own (setup.ml_pads), so any of them may act together. Else instances 4-6 share one."""
    errs = []
    one = (lambda i: False) if own_pads else shared
    k = st.get("inst")
    if v in ("inst_hs", "inst_pad"):
        if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= n:
            errs.append("%s: %s needs \"inst\": 1-%d" % (where, v, n))
            k = None
    elif "inst" in st:
        if not any(x in st for x in ON_INSTANCE):
            errs.append("%s: \"inst\" goes only on inst_hs / inst_pad / %s" % (where, " / ".join(ON_INSTANCE)))
        elif not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= n:
            errs.append("%s: \"inst\" of a %s step: 1-%d" % (where, next(x for x in ON_INSTANCE if x in st), n))
    wp = st.get("with_inst_pad")
    if wp is not None:
        if "watch" not in st or not isinstance(wp, dict) or not wp:
            errs.append("%s: with_inst_pad is {\"instance\": \"pad sequence\", ..} on a watch step" % where)
        else:
            for key, seq in wp.items():
                i = _int(key)
                if i is None or not 1 <= i <= n:
                    errs.append("%s: with_inst_pad instance %r: 1-%d" % (where, key, n))
                else:
                    errs += validate_step({"inst_pad": seq, "inst": i}, "inst_pad", n, where, own_pads)
            if len([i for i in map(_int, wp) if i and one(i)]) > 1 or any(
                    str(key) in (st.get("with_inst_hs") or {}) for key in wp):
                errs.append("%s: with_inst_pad: one actor per pad in a step" % where)
    if v == "inst_stop":
        i = st["inst_stop"]
        if not isinstance(i, int) or isinstance(i, bool) or not 1 <= i <= n:
            errs.append("%s: inst_stop is an instance number 1-%d" % (where, n))
    if v == "netem":
        p = st["netem"]
        if isinstance(p, str):
            if not p.lower().endswith(".json"):
                errs.append("%s: netem is a profile object or a .json file path" % where)
        elif isinstance(p, dict):
            e = netem_errors(p)
            if e:
                errs.append("%s: netem: %s" % (where, e))
        else:
            errs.append("%s: netem is a profile object ({} = off) or a .json file path" % where)
    if v == "inst_hs":
        errs += _cmd_errs(st["inst_hs"], where, "inst_hs")
    if v == "inst_pad" and not str(st["inst_pad"]).startswith("$"):   # (a sequence from a step before, as `pad` takes one: it is put in before the step runs)
        import hodsense as hs
        try:
            seq = hs.parse_seq(st["inst_pad"])
            bad = [b for b, _ in seq for x in b.split("+") if x not in ("_", "") and x.upper() not in hs.PAD_BUTTONS]
            if bad:
                errs.append("%s: inst_pad: unknown buttons %s" % (where, sorted(set(bad))))
        except (ValueError, AttributeError) as e:
            errs.append("%s: inst_pad %r: %s" % (where, st["inst_pad"], e))
    if v == "windows":
        w = st["windows"]
        if w is not True and (not isinstance(w, (int, float)) or isinstance(w, bool) or not 0 <= w <= 120):
            errs.append("%s: windows is seconds (0-120) or true" % where)
        if "sheet" in st and not re.match(r"^[\w.-]+$", str(st["sheet"])):
            errs.append("%s: sheet is a file name (letters, digits, _ . -)" % where)
    elif "sheet" in st:
        errs.append("%s: \"sheet\" goes only on a windows step" % where)
    w = st.get("with_inst_hs")
    if w is not None:
        verb = v or next((x for x in st if x in WITH_ON), None)
        if verb not in WITH_ON:
            errs.append("%s: with_inst_hs goes only on an hs, inst_hs, inst_pad or watch step" % where)
        if not isinstance(w, dict) or not w:
            errs.append("%s: with_inst_hs is {\"instance\": \"command\", ..}" % where)
        else:
            main = 1 if verb in ("hs", "watch") else k
            acting = [main] if main else []
            for key, cmd in w.items():
                i = _int(key)
                if i is None or not 1 <= i <= n:
                    errs.append("%s: with_inst_hs instance %r: 1-%d" % (where, key, n))
                    continue
                if i in acting:
                    errs.append("%s: with_inst_hs: instance %d is already acting in this step" % (where, i))
                acting.append(i)
                errs += _cmd_errs(cmd, where, "with_inst_hs %s" % key)
            if len([i for i in acting if one(i)]) > 1:
                errs.append("%s: instances %s share pad %d: only one of them may act in a step" % (
                    where, sorted(i for i in acting if one(i)), SHARED_PAD))
    else:
        for key in ("with_as", "with_ok_rc", "with_wait"):
            if key in st and not (key == "with_ok_rc" and own_ok_rc(st)):
                errs.append("%s: %s goes with with_inst_hs" % (where, key))
    return errs


# ------------------------------------------------------------------------------------------------ netem profiles
def netem_errors(profile):
    """'' when the bridge would take `profile`, else why not (hs_netem.parse_profile; a bad file turns conditions off)."""
    if not isinstance(profile, dict):
        return "the profile is not a JSON object"
    import hs_netem
    try:
        hs_netem.parse_profile(profile)
    except Exception as e:   # noqa: BLE001  (ValueError, or AttributeError from a wrongly shaped section)
        return str(e)
    return ""


def write_netem(path, profile):
    """The profile to `path` at once: a temp file, then os.replace (the bridge never reads half a file)."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=1)
    os.replace(tmp, path)


# ------------------------------------------------------------------------------------------------ the old step language
def seq_from_steps(text):
    """The old harness's pad steps ('A; w 500; hold R 800; D+A', mih.parse_steps) as hs_run's pad grammar
    ('A:100,_:150,_:500,R:800,D+A:100,_:150'): a tap is 100 ms down + 150 ms up, as padd/mictl played it."""
    sys.path.insert(0, os.path.join(WORK, "multi_instance"))
    import mih
    out = []
    for op in mih.parse_steps(text):
        if op[0] == "w":
            out.append("_:%d" % round(op[1]))
        elif op[0] == "hold":
            out.append("%s:%d" % (op[1].replace(",", "+"), round(op[2])))
        else:
            out += ["%s:100" % op[1].replace(",", "+"), "_:150"]
    return ",".join(out)


# ------------------------------------------------------------------------------------------------ pad bridge
def translate(line, inst):
    """One hodsense pad line -> padd.py lines for instance inst's pad; None = a line padd.py has no form for."""
    w = line.split()
    if not w:
        return []
    pad = pad_of(inst)
    own = ["owner %d %d" % (SHARED_PAD, inst)] if shared(inst) else []
    if w[0] == "set":
        return own + (["set %d %s" % (pad, w[1])] if len(w) > 1 and w[1] else ["reset %d" % pad])
    if w[0] == "reset":
        return own + ["reset %d" % pad]
    return None


class Bridge:
    """127.0.0.1:<free port> speaking paddaemon.py's lines for instance inst; send(line) -> padd.py's reply."""

    def __init__(self, inst, send):
        self.inst, self.send, self.errors, self.holder = inst, send, [], None   # (holder: the connection that holds buttons)
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(8)
        self.srv.settimeout(0.5)
        self.port = self.srv.getsockname()[1]
        self.stop = threading.Event()
        threading.Thread(target=self._accept, daemon=True).start()

    def addr(self):
        return "127.0.0.1:%d" % self.port

    def _accept(self):
        while not self.stop.is_set():
            try:
                c, _ = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            c.settimeout(None)
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _do(self, lines, c=None, holds=False):
        with PADD_LOCK:
            self.holder = c if holds else None
            for ln in lines:
                r = self.send(ln)
                if r != "ok":
                    self.errors.append("%s -> %s" % (ln, r))
                    return "error " + r
        return "ok"

    def _serve(self, c):
        f = c.makefile("rw")
        try:
            for line in f:
                if not line.strip():
                    continue
                if line.split()[0] == "quit":      # (an instance client never stops the shared daemon)
                    r = "ok"
                else:
                    lines = translate(line, self.inst)
                    if lines is None:
                        self.errors.append("not supported by padd.py: %s" % line.strip())
                        r = "error not supported"
                    else:
                        r = self._do(lines, c, line.split()[0] == "set" and len(line.split()) > 1)
                f.write(r + "\n")
                f.flush()
        except (OSError, ValueError):
            pass
        finally:
            try:
                with PADD_LOCK:   # (a connection ending releases the buttons it holds, never the next one's, as paddaemon)
                    if self.holder is c:
                        self._do(translate("reset", self.inst))
            except Exception:  # noqa: BLE001
                pass
            for x in (f, c):
                try:
                    x.close()
                except OSError:
                    pass

    def close(self):
        self.stop.set()
        try:
            self.srv.close()
        except OSError:
            pass


# ------------------------------------------------------------------------------------------------ ml_pads
ML_GAMES_MAX = 6         # (the Mod Loader's own most, instances.MAX: an online room holds 6 players; software pads have no limit of their own)
ML_PADS_MAX = 4          # (ViGEm: XInput's pads; instance n reads its own in the background, HOD_PAD=n. For the 4th the set-up names the pads
#                          in HOD_OWN_PADS (hs_setup.slot_env): else the Mod Loader gives it pad 4 only while in front)
PADD = os.path.join(WORK, "multi_instance", "padd.py")


def xinput_slots():
    """The XInput slots (1-based) that report a pad now."""
    import ctypes
    xi = ctypes.WinDLL("xinput1_4")
    buf = ctypes.create_string_buffer(16)
    return [u + 1 for u in range(4) if xi.XInputGetState(u, buf) == 0]


class PaddLink:
    """One line connection to padd.py: cmd(line) -> its reply ('error ...' when the link is down)."""

    def __init__(self, port):
        self.port, self.f, self.s, self.done = port, None, None, False   # (done: quit sent, never reconnect)

    def cmd(self, line):
        with PADD_LOCK:
            if self.done:
                return "error padd.py stopped"
            try:
                if self.f is None:
                    self.s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
                    self.f = self.s.makefile("rw")
                self.f.write(line + "\n")
                self.f.flush()
                r = self.f.readline().strip()
                if not r:
                    raise ConnectionError("padd.py closed the connection")
                return r
            except (OSError, ConnectionError) as e:
                self.close()
                return "error %s" % e

    def close(self):
        for x in (self.f, self.s):
            try:
                if x:
                    x.close()
            except OSError:
                pass
        self.f = self.s = None


class MlPads:
    """setup "ml_pads": N (2-4) with "launch_by": "modloader": the kit Mod Loader's own games, instance n = the n-th game
    it started (Play or the fork online panel's start first, then Start Instance n), each reading its own XInput pad n
    (the kit's loader_data/instances.json "own_pads": true -> HOD_PAD=n). Here: padd.py with X360 pads 1..N, by own PID
    on a free port (never beside hodsense's one-pad daemon: plug order = XInput slot, so every slot must be free
    first), and one Bridge per instance. hs_run's inst_hs / inst_pad / with_inst_hs / with_inst_pad steps reach the
    games through hs_mi.step as with setup.instances (pid_of / player_of / hs / drive)."""

    def __init__(self, n, game_pids, run_dir, log, popen=subprocess.Popen, slots=xinput_slots, link=PaddLink,
                 sleep=time.sleep, py=sys.executable, api=False):
        self.api = api           # (setup.api_access, OpenHoD: every game is read through its own API, never its memory)
        self.backend = None      # (hs_run.LiveBackend, set at each launch: api_sense(n) / api_open(n))
        self.n, self.game_pids, self.run, self.log = n, game_pids, run_dir, log
        self.popen, self.slots, self.link, self.sleep, self.py = popen, slots, link, sleep, py
        self.proc, self.pad, self.port, self.bridges, self.pids, self.out = None, None, None, {}, {}, None
        self.slots_got = []      # (the XInput slot of pad 1..N: 1..N, or others beside another run's pads)
        self.win = Win32(None)   # (local_slot reads guest memory by PID only)
        self.heal = None         # (setup.keep_alive.mem: hs_heal.HealLoop)
        self.pid_lock = threading.Lock()
        self.due, self.gone = [], set()   # (launch: instances being started; pids an instance had before its newest game)

    def start(self):
        import hs_setup
        held, beside = self.slots(), hs_setup.shared_run()
        if held and not beside:   # (beside another run: its pads hold slots, and the pads here take the next ones)
            raise RuntimeError("ml_pads: XInput slot(s) %s already hold a pad (hodsense's pad daemon, Steam, a leftover "
                               "virtual pad?): padd.py's pads must take slots 1-%d in order; stop it by its own PID first"
                               % (",".join(map(str, held)), self.n))
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        os.makedirs(self.run, exist_ok=True)
        out = self.out = open(os.path.join(self.run, "padd.log"), "a")
        try:
            self.proc = self.popen([self.py, "-I", "-B", PADD, "--x360", str(self.n), "--ds4", "0", "--port", str(self.port),
                                    "--owner-map", "HoDPadOwnerML%d" % os.getpid()],
                                   stdout=out, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            hs_slots.child(getattr(self.proc, "pid", None), "pads (padd.py)")   # (at once: plugging takes a second a pad)
            self.pad = self.link(self.port)
            r = "no answer"
            for _ in range(60):   # (padd.py plugs one pad a second, then listens)
                self.sleep(0.5)
                if self.proc.poll() is not None:
                    break
                r = self.pad.cmd("ping")
                if r == "ok":
                    break
            if r != "ok":
                raise RuntimeError("ml_pads: padd.py did not come up (%s): see padd.log" % r)
            if beside:
                for _ in range(10):
                    r = self.pad.cmd("mine")
                    got = [int(x) for x in r.replace("mine", "").split(",") if x.strip().isdigit()]
                    if len(got) == self.n and all(got):
                        break
                    self.sleep(0.5)
                if len(got) != self.n or not all(got) or len(set(got)) != self.n:
                    raise RuntimeError("ml_pads: padd.py's pads have no XInput slot each (%s)" % r)
            else:
                r = self.pad.cmd("xinput")
                got = [int(x) for x in r.replace("slots", "").split(",") if x.strip().isdigit()]
                if got != list(range(1, self.n + 1)):
                    raise RuntimeError("ml_pads: padd.py's pads are in XInput slots %s, not 1-%d (%s)" % (got, self.n, r))
            self.slots_got = got
            for k in range(1, self.n + 1):
                self.bridges[k] = Bridge(k, self.pad.cmd)
            self.log("ml_pads: padd.py pid %d on %d, X360 pads in slots %s; bridges %s" % (
                self.proc.pid, self.port, ",".join(map(str, got)),
                ", ".join("%d=%s" % (k, b.addr()) for k, b in sorted(self.bridges.items()))))
        except BaseException:   # (any failure after the log opened: padd.py, its pads and the bridges go)
            self.stop()
            raise

    def heal_set(self, every_s):
        """setup.keep_alive.mem for this launch: the heal loop (hs_heal) over instances 1..N on, or off when every_s is
        None. Called before each launch (the pads are reused between launches); a loop for another period is replaced."""
        if self.heal and (every_s is None or self.heal.every_s != every_s):
            self.heal_stop()
        if every_s and not self.heal:
            import hs_heal
            self.heal = hs_heal.HealLoop(self.n, self.pid_of, every_s, self.log,
                                         client_fn=self._api_client if self.api else None)
            self.heal.start()

    def _api_client(self, n):
        if self.backend is None:
            raise ConnectionError("no launch yet")
        return self.backend.api_sense(n)._client()

    def heal_stop(self):
        if self.heal:
            self.heal.stop()
            self.heal = None

    def check(self):
        r = self.pad.cmd("ping") if self.pad else "not started"
        if r != "ok":
            raise RuntimeError("ml_pads: padd.py does not answer (%s): its pads can't be plugged again in order mid-run" % r)

    def stop(self):
        self.heal_stop()
        for b in self.bridges.values():
            b.close()
        self.bridges = {}
        if self.pad:
            self.pad.cmd("quit")   # ("bye": padd.py unplugs its pads and exits)
            self.pad.done = True
            self.pad.close()
            self.pad = None
        if self.proc:
            for _ in range(6):
                if self.proc.poll() is not None:
                    break
                self.sleep(0.5)
            if self.proc.poll() is None:
                subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/F"], capture_output=True)
            self.log("ml_pads: padd.py pid %d stopped" % self.proc.pid)
            self.proc = None
        if self.out:
            self.out.close()
            self.out = None

    # -- hs_mi.step's instance interface
    def pad_addr(self, n):
        return self.bridges[n].addr()

    def _number(self):
        """Gives each new game its instance: the one being started (launch), else the next number. Under pid_lock."""
        pids = self.game_pids()
        for p in pids:   # (oldest first)
            if p in self.gone or p in self.pids.values():
                continue
            n = self.due.pop(0) if self.due else max(self.pids, default=0) + 1
            if n in self.pids:
                self.gone.add(self.pids[n])
            self.pids[n] = p
        return pids

    def launch(self, n, post):
        """post() starts instance n through the kit's Mod Loader (Start Instance n) -> its answer. The next new game is
        n's, also when n ran before: a restarted instance keeps its number and its pad."""
        with self.pid_lock:
            self._number()
            self.due.append(n)
        r = None
        try:
            r = post()
        finally:
            if not isinstance(r, dict) or r.get("error") or "http" in r:   # (refused: instance n stays what it was)
                with self.pid_lock:
                    if n in self.due:
                        self.due.remove(n)
        return r

    def watched(self, fresh=True):
        """{instance: pid of its newest game} (hs_gone.GamesWatch); not fresh: as numbered last, without a new process list."""
        with self.pid_lock:
            if fresh:
                self._number()
            return dict(self.pids)

    def forget(self):
        """The launch is over: its games are gone, the next launch numbers its own."""
        with self.pid_lock:
            self.pids, self.due, self.gone = {}, [], set()

    def pid_of(self, n):
        """Instance n's newest game: the n-th game the loader started, or the one a later Start Instance n started. Kept
        once seen, so a game that ends never shifts the later ones down."""
        with self.pid_lock:   # (the heal thread asks too: one numbering)
            if n not in self.pids or n in self.due:
                pids = self._number()
                if n not in self.pids or n in self.due:
                    raise RuntimeError("instance %d: the kit's Mod Loader has started %d game(s) so far" % (n, len(pids)))
            return self.pids[n]

    def stop_instance(self, n):
        """inst_stop: end instance n's game by its own PID mid-run, without a goodbye (as in a crash), and wait until it is
        gone, so the Mod Loader takes a Start Instance n at once. Its pad and its number stay for that. -> the step's text."""
        pid = self.pid_of(n)
        if pid not in self.game_pids():   # (ended before: the number may belong to another process now)
            raise RuntimeError("instance %d's game (pid %d) does not run any more (closed or crashed?): not killing" % (n, pid))
        self.kill(pid)
        for _ in range(100):
            if pid not in self.game_pids():
                self.log("inst_stop: instance %d (pid %d) stopped" % (n, pid))
                return "instance %d (pid %d) stopped" % (n, pid)
            self.sleep(0.1)
        raise RuntimeError("instance %d's game (pid %d) still runs 10 s after it was ended" % (n, pid))

    @staticmethod
    def kill(pid):
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)   # (pid_of: in game_pids just now)

    def player_of(self, n):
        try:
            if self.api:
                return self.backend.api_sense(n).local_slot() or n
            return self.win.local_slot(self.pid_of(n)) or n
        except Exception:  # noqa: BLE001  (no game yet / not in a stage: the start order [guess])
            return n

    def hs(self, n, argv, timeout=1800, player=None):
        """A hodsense command on instance n as its own process: (rc, lines)."""
        acc = []
        if self.api and __import__("hodsense").api_argv(argv):   # (OpenHoD: that game's own access file)
            try:
                acc = ["--api-access", __import__("hs_run").open_waiting(lambda: self.backend.api_open(n), argv)]
            except (OSError, RuntimeError) as e:
                return 1, ["FAIL %s: instance %d's game API is not there (%s)" % (argv[0], n, e)]
        shots = getattr(self.backend, "shots_dir", None)   # (its pictures go to the run's folder, as the first game's do)
        if shots:
            acc = ["--shots-dir", shots] + acc
        cmd = [sys.executable, "-I", "-B", HODSENSE] + acc + ["--pid", str(self.pid_of(n)), "--pad", self.pad_addr(n),
               "--player", str(player or self.player_of(n))] + list(argv)
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=__import__("hs_clone").names_env(),
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"")
            out = out.decode("utf-8", "replace") if isinstance(out, bytes) else out
            return 1, out.splitlines() + ["timed out after %d s" % timeout]
        return r.returncode, (r.stdout + r.stderr).splitlines()

    def drive(self, n, seq):
        """Timed holds (hs_run pad grammar) on instance n's pad, through its bridge."""
        import hodsense as hs
        pad = hs.Pad(("127.0.0.1", self.bridges[n].port))
        try:
            for b, ms in hs.parse_seq(seq):
                pad.hold([] if b in ("_", "") else b.split("+"))
                self.sleep(ms / 1000.0)
        finally:
            pad.close()
        errs = self.bridges[n].errors
        if errs:
            raise RuntimeError("pad %d: %s" % (n, "; ".join(errs[-3:])))


PORTS_ENV = "HODSENSE_PADS"   # (each game's line port, instance 1 first: a kit's own script talks to instance n's pads there)


class SoftPort:
    """Instance n's line port on the software pad server, where MlPads has a Bridge."""
    def __init__(self, port):
        self.port, self.errors = port, []

    def addr(self):
        return "127.0.0.1:%d" % self.port

    def close(self):
        pass


class MlSoftPads(MlPads):
    """MlPads with software pads (softpad.py): one server, a port and pads of its own per game; no XInput slot is taken, so
    nothing depends on what else is plugged in. feed: the address the games read from; plugged: pads each game starts with."""
    feed, plugged = None, 1

    def start(self):
        import hs_setup
        socks = [socket.socket() for _ in range(self.n)]
        for s in socks:   # (all held at once: n different free ports)
            s.bind(("127.0.0.1", 0))
        self.ports = [s.getsockname()[1] for s in socks]
        for s in socks:
            s.close()
        os.makedirs(self.run, exist_ok=True)
        self.out = open(os.path.join(self.run, "padd.log"), "a")
        try:
            self._up(hs_setup.SOFTPAD_CMD)
        except BaseException:
            self.stop()
            raise
        self.bridges = {k: SoftPort(p) for k, p in enumerate(self.ports, 1)}
        os.environ[PORTS_ENV] = ",".join(b.addr() for _, b in sorted(self.bridges.items()))   # (a kit's own script)
        self.log("ml_pads: software pads pid %d, a port per game: %s" % (
            self.proc.pid, ", ".join("%d=%s" % (k, b.addr()) for k, b in sorted(self.bridges.items()))))

    def _up(self, cmd):
        self.proc = self.popen(cmd + ["--feed", self.feed, "--ports", ",".join(map(str, self.ports)), "--pads", str(self.plugged)],
                               stdout=self.out, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        hs_slots.child(getattr(self.proc, "pid", None), "pads (softpad.py)")
        self.port = self.ports[0]
        for _ in range(40):
            self.sleep(0.25)
            if self.proc.poll() is not None:
                break
            if self._answers():
                return
        raise RuntimeError("ml_pads: the software pads did not come up: see padd.log")

    def plug_as_started(self):
        """A reuse launch: each game has the pads it starts with, whatever the launch before did to them."""
        for p in self.ports:
            with socket.create_connection(("127.0.0.1", p), timeout=5) as s:
                s.sendall(b"start %d\n" % self.plugged)
                if s.makefile("r").readline().strip() != "ok":
                    raise RuntimeError("ml_pads: the software pads on %d refused to start over" % p)

    def _answers(self):
        import hs_setup
        return hs_setup.soft_feed_of(("127.0.0.1", self.port)) == self.feed

    def check(self):
        """Started again when it is gone: the games' streams come back by themselves."""
        import hs_setup
        if self.proc.poll() is None and self._answers():
            return
        self.log("ml_pads: the software pads are gone: starting them again")
        if self.proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/F"], capture_output=True)
        self._up(hs_setup.SOFTPAD_CMD)

    def stop(self):
        os.environ.pop(PORTS_ENV, None)
        if self.proc and self.proc.poll() is None:
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=2) as s:
                    s.sendall(b"quit\n")
            except OSError:
                pass
        super().stop()   # (waits for it, and ends it by its PID when it stays)


# ------------------------------------------------------------------------------------------------ windows (Win32)
class Win32:
    """Read-only window and memory facts of game_mi's instances (mictl's lookups); never activates anything."""

    def __init__(self, mictl):
        self.m = mictl

    def windows(self):
        return self.m.instance_windows()

    def pids(self):
        import ctypes
        import ctypes.wintypes as wt
        out = {}
        for n, hw in self.windows().items():
            p = wt.DWORD()
            ctypes.windll.user32.GetWindowThreadProcessId(wt.HWND(hw), ctypes.byref(p))
            out[n] = p.value
        return out

    def foreground(self):
        import ctypes
        return ctypes.windll.user32.GetForegroundWindow() or None

    def iconic(self, hw):
        import ctypes
        import ctypes.wintypes as wt
        return bool(ctypes.windll.user32.IsIconic(wt.HWND(hw)))

    def picture(self, hw):
        """{"mean": 0-255, "lit": share of pixels > LIT_LEVEL} of the window's PrintWindow picture, or None."""
        im = self.m.grab_window(hw)
        if im is None:
            return None
        return picture_stats(im.convert("L").histogram())

    def tile(self):
        self.m.tile()

    def sheet(self, name, run_dir):
        import shutil
        blank = self.m.shot(name)
        src = os.path.join(self.m.RUN, "shots", name + ".png")
        dst = os.path.join(run_dir, "shots")
        os.makedirs(dst, exist_ok=True)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(dst, name + ".png"))
        return os.path.join(dst, name + ".png"), blank

    @staticmethod
    def _mem(pid):
        import ctrlmem as cm
        return cm.Live(pid)

    def clock(self, pid):
        """The stage clock (s, the stage manager's elapsed float) of that game, or None outside a stage."""
        import struct
        m = self._mem(pid)
        d = m.read(STAGE_MGR, 4)
        mg = struct.unpack(">I", d)[0] if d and len(d) == 4 else 0
        if not is_guest_ptr(mg):
            return None
        d = m.read(mg + MGR_ELAPSED, 4)
        return struct.unpack(">f", d)[0] if d and len(d) == 4 else None

    def stage(self, pid):
        """{"pos": the chosen stage list position (u8 GameData+0xFC3) or None (unreadable, or one past the byte: below), "rows": [(chapter, name)] of the stage
        list in list order, "run": the running stage's list index (manager +0x0C) or None} of that game (as
        hs_menu.stage_rows / dev_unlock_lib.stage_list read it)."""
        import struct
        m = self._mem(pid)

        def u32(a):
            d = m.read(a, 4) if a else None
            return struct.unpack(">I", d)[0] if d and len(d) == 4 else 0

        def ptr(a):
            return is_guest_ptr(a)
        d = m.read(SEL_STAGE, 1)
        out = {"pos": d[0] if d else None, "rows": [], "run": None}
        mg = u32(STAGE_MGR)
        if not ptr(mg):
            return out
        ri = u32(mg + MGR_INDEX)
        out["run"] = None if ri == IDLE_INDEX else ri
        b, e = u32(mg + STAGE_LIST[0]), u32(mg + STAGE_LIST[1])
        if not ptr(b) or e < b or (e - b) % 4:
            return out
        raw_list = []
        while b < e:   # (as many as the game lists, a page at a time: a wrong end stops where the memory does)
            d = m.read(b, min(e - b, 4096 - b % 4096))
            if not d:
                return out
            raw_list.append(d)
            b += len(d)
        ents = [x for (x,) in struct.iter_unpack(">I", b"".join(raw_list))]
        for ent in ents:
            if not ptr(ent):
                out["rows"].append((0, "?"))
                continue
            na = u32(ent + 0x10)
            raw = (m.read(na, 32) or b"") if ptr(na) else b""
            out["rows"].append((u32(ent), raw.split(b"\0")[0].decode("latin-1")))
        if out["pos"] == 0xFF and len(ents) > 256:   # (OpenHoD keeps a position past the byte beside it: 0xFF stands for
            out["pos"] = out["run"] if (out["run"] or 0) >= 0xFF else None   # all of them; the running index is whole)
        return out

    def local_slot(self, pid):
        """The player slot this game drives itself (entity +0x930 == 1), or None (no players: not in a stage)."""
        import struct
        import ctrlmem as cm
        m = self._mem(pid)
        for slot, (e, _c, _b) in sorted(cm.players(m).items()):
            d = m.read(e + 0x930, 4)
            if d and len(d) == 4 and struct.unpack(">i", d)[0] == 1:
                return slot
        return None


def is_guest_ptr(a):
    """A guest pointer, as hodsense.is_ptr: heap objects sit near 0x4xxxxxxx (players 0x4122xxxx [live 12-07 M1e]),
    so the old 0x80000000-0xA0000000 test turned every stage manager away (fps, chapter None, chapters [])."""
    return 0x10000 <= a < 0xFFFF0000


def picture_stats(hist):
    """A 256-bin grey histogram -> {"mean", "lit"}."""
    tot = float(sum(hist)) or 1.0
    return {"mean": round(sum(i * c for i, c in enumerate(hist)) / tot, 1),
            "lit": round(sum(hist[LIT_LEVEL + 1:]) / tot, 4)}


def stage_facts(st, level_chapter):
    """Win32.stage's read -> the windows step's chapter fields (None where unreadable; level_* None without a level)."""
    st = st or {}
    pos, rows = st.get("pos"), st.get("rows") or []
    ch, name = rows[pos] if pos is not None and 0 <= pos < len(rows) else (None, None)
    chapters = [c for c, _ in rows]
    ri = st.get("run")
    rch, rname = rows[ri] if isinstance(ri, int) and 0 <= ri < len(rows) else (None, None)
    return dict(stage_pos=pos, chapter=ch, stage_name=name, chapters=chapters, level_chapter=level_chapter,
                level_listed=(level_chapter in chapters) if level_chapter else None,
                on_level=(ch == level_chapter) if level_chapter else None,
                run_index=ri, run_chapter=rch, run_name=rname,
                on_run_level=(rch is not None and rch == level_chapter) if level_chapter else None)


def fps_of(c0, c1, t0, t1):
    """Game frames per second over a wall span: the stage clock's advance x 60, or None (no clock / no span)."""
    import math
    if c0 is None or c1 is None or not (math.isfinite(c0) and math.isfinite(c1)) or t1 - t0 <= 0.2:
        return None
    return round(60.0 * (c1 - c0) / (t1 - t0), 1)


# ------------------------------------------------------------------------------------------------ the set-up
def _harness(n, override, run_dir):
    if not os.path.isfile(os.path.join(WORK, "mi_harness.py")):
        raise RuntimeError("a kit with several games on one PC needs our own harness (work/mi_harness.py), which the public source leaves out")
    sys.path.insert(0, WORK)
    import mi_harness
    mi_harness.RESULTS = os.path.join(run_dir, "mi")    # (its evidence folder: inside this launch's run folder)
    ov = None
    if override:
        ov = {"n": int(override["n"]), "drop": list(override.get("drop") or []), "env": dict(override.get("env") or {})}
    return mi_harness.Harness(n, [], peak_s=0, stage=False, override=ov)


def _netplay_toml():
    """hodlib/netplay_toml (top-level toml keys, CRLF/BOM kept): the file beside this tools folder, else the import."""
    path = os.path.join(os.path.dirname(HERE), "hodlib", "netplay_toml.py")
    if os.path.isfile(path):
        import importlib.util
        spec = importlib.util.spec_from_file_location("hs_mi_netplay_toml", path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    from hodlib import netplay_toml
    return netplay_toml


def _inside(p, folder):
    p, folder = os.path.normcase(os.path.abspath(p)), os.path.normcase(os.path.abspath(folder))
    return p == folder or p.startswith(folder.rstrip(os.sep) + os.sep)


def _pack(path):
    """(editor id or None, is a Survival arena) of a .hodchapter (its manifest and file names); (None, False) when it
    can't be read (gone, not a zip)."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            m = json.loads(z.read("manifest.json").decode("utf-8")) if "manifest.json" in names else {}
            if "links.json" in names:   # (files that are the game's own: named there, not in the zip, hodlib/gamelinks.py)
                names |= {"package/" + rel for rel in json.loads(z.read("links.json").decode("utf-8"))["files"]}
    except (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile):
        return None, False
    eid = m.get("editor_id") if isinstance(m, dict) else None
    return (eid if isinstance(eid, str) and eid else None), any(n in names for n in SURV_SETS)


def survival_chapters(exe):
    """Whether the kit's game has Survival's chapter in its own menus (the kit's hodlib; False with older tools)."""
    try:
        from hodlib import hodmod
        return hodmod.fork_survival_chapters(exe)
    except (ImportError, AttributeError):
        return False


def stale_entries(mods, path, level_id, arena):
    """[(Mod Loader list entry, why)] to take out before installing the export `path` of level `level_id`: an entry
    of the same export path, of the same file name (an export made elsewhere, e.g. by a test kit), or whose package
    carries the same editor id; for a Survival arena (`arena`) also every installed zz* test arena (editor id zz...)."""
    out, base = [], os.path.basename(path).lower()
    for m in mods:
        mp = m.get("path") or ""
        eid, surv = _pack(mp)
        if _inside(mp, path):
            why = "the same export"
        elif mp and os.path.basename(mp).lower() == base:
            why = "the same file name"
        elif level_id and eid == level_id:
            why = "the same level id %s" % level_id
        elif arena and surv and m.get("installed") and (eid or "").lower().startswith("zz"):
            why = "a zz test Survival arena (%s)" % eid
        else:
            continue
        out.append((m, why))
    return out


def set_aside(market, headers, aside, prefix):
    """Move every chapter package folder (`prefix`NN) of the content folder `market`, and its header, into a new
    folder under `aside`; -> the names moved. A chapter left by another kit needs game mods this kit does not turn on,
    and the game then refuses the start."""
    names = [n for n in (sorted(os.listdir(market)) if os.path.isdir(market) else [])
             if n.startswith(prefix) and n[len(prefix):].isdigit() and os.path.isdir(os.path.join(market, n))]
    if not names:
        return []
    os.makedirs(aside, exist_ok=True)
    box = tempfile.mkdtemp(prefix=time.strftime("%Y%m%d_%H%M%S_"), dir=aside)
    for n in names:
        os.replace(os.path.join(market, n), os.path.join(box, n))
        h = os.path.join(headers, n + ".header")
        if os.path.isfile(h):
            os.replace(h, os.path.join(box, n + ".header"))
    return names


def restore_aside(market, headers, aside):
    """Put back everything set_aside moved (also what a run that died left there), oldest first (the original wins a
    name); -> (names put back,
    paths kept in `aside` because the content folder holds that name again)."""
    back, kept = [], []
    for stamp in sorted(os.listdir(aside) if os.path.isdir(aside) else []):
        box = os.path.join(aside, stamp)
        for n in sorted(os.listdir(box)):
            src = os.path.join(box, n)
            if not os.path.isdir(src):
                continue
            if os.path.exists(os.path.join(market, n)):
                kept.append(src)
                continue
            os.makedirs(market, exist_ok=True)
            os.replace(src, os.path.join(market, n))
            if os.path.isfile(src + ".header"):
                os.makedirs(headers, exist_ok=True)
                os.replace(src + ".header", os.path.join(headers, n + ".header"))
            back.append(n)
        if not os.listdir(box):
            os.rmdir(box)
    return back, kept


class KitLevel:
    """setup.level for game_mi (see the module text): the kit's level exported by `kit`'s editor and installed by its
    Mod Loader, in this process, into `game`'s content folder (game/user: shared by every instance). Never anything
    outside the kit and the game_mi copy; refuses a game folder that is not a game_mi test copy."""

    def __init__(self, kit, game, log=print):
        self.kit, self.copy, self.log = kit, game, log
        self.entry = self.chapter = self.path = self.proj = None
        self.enemy_names = {}               # ({custom enemy id: game name} of the installed level, for hs_clone.NAMES)
        self.proj_made = False
        self.aside = None                   # (set once chapters may have been moved out: uninstall puts them back)
        self.pkg = self.pkg_folder = None   # (the shared level's package number and installed folder, set by install)
        self.rows = {}                      # ({n: the instance's level_rows.txt this run wrote, for uninstall})
        self.scratch = []                   # (folders made for instance levels, taken out again by uninstall)
        self.inst_projs = []                # (project files made for instance levels)

    def _loader(self):
        import hs_setup
        if os.path.basename(os.path.normpath(self.copy)).lower() != "game_mi" or hs_setup.is_source_path(self.copy):
            raise RuntimeError("setup.level: %s is not the game_mi test copy: refusing to install there" % self.copy)
        hs_setup.Setup._kit_path(self)       # (the kit's own tools first on sys.path; another kit's modules forgotten)
        hs_setup.Setup._gamepaths(self)      # (exe / game data / content root = the game_mi copy, whatever paths.json says)
        hs_setup._pefile()
        import server
        from modloader import modloader as ml
        if not (_inside(server.__file__, self.kit) and _inside(ml.__file__, self.kit)):
            raise RuntimeError("kit imports resolved outside the kit: %s %s" % (server.__file__, ml.__file__))
        cr = ml.config().get("content_root") or ""
        if not _inside(cr, self.copy):
            raise RuntimeError("setup.level: the kit's Mod Loader writes to %r, not into %s: refused" % (cr, self.copy))
        return server, ml

    def install(self, lv):
        """Make, export, install; -> the chapter number."""
        import hs_setup
        if lv.get("make"):
            subprocess.run([sys.executable, "-I", hs_setup.rel(lv["make"])], cwd=hs_setup.BASE[0], check=True)
        with open(hs_setup.rel(lv["json"]), encoding="utf-8") as f:
            p = json.load(f)
        for k in ("id", "name", "title"):
            if lv.get(k):
                p[k] = lv[k]
        server, ml = self._loader()
        for name in lv.get("modules") or ():   # (a clone's built module: the export packs it from the kit's store)
            import shutil
            src = os.path.join(REPO, "projects", "enemymods", name)
            if not os.path.isdir(src):
                raise RuntimeError("setup.level.modules: %s has no built module in %s" % (name, src))
            dst = os.path.join(self.kit, "projects", "enemymods", name)
            shutil.copytree(src, dst, dirs_exist_ok=True)
            self.log("level: module %s -> %s" % (name, dst))
        os.makedirs(server.sharepack.PROJECTS, exist_ok=True)
        self.proj = os.path.join(server.sharepack.PROJECTS, p["name"] + ".json")
        self.proj_made = not os.path.exists(self.proj)
        with open(self.proj, "w") as f:
            json.dump(p, f)
        out = os.path.join(self.kit, "chapters")
        os.makedirs(out, exist_ok=True)
        import inspect   # (installed in the copies, as the editor's Install: OpenHoD's modules stay in; a kit made
        if "private_modules" in inspect.signature(server.export_chapter).parameters:   # before 2026-12-13 has no such
            path = server.export_chapter(p, out, private_modules=True)                   # argument: as before)
        else:
            self.log("kit tools older than 2026-12-13: the pack leaves OpenHoD's enemy modules out")
            path = server.export_chapter(p, out)
        arena = isinstance(p.get("survival"), dict)
        for old, why in stale_entries(ml.state()["mods"], path, p.get("id"), arena):
            # (an earlier install of this level, left by a run or test that did not get to remove(); for a Survival
            # arena also other zz* test arenas: two arenas and no pick make an older game's Survival keep its own stage. forget with
            # False: the list entry and the installed package go, the entry's file stays where it is)
            ml.forget(old["id"], False)
            self.log("level: took out the leftover install %s (entry %s, %s: %s)" % (
                os.path.basename(old.get("path") or ""), old["id"], old.get("title") or "", why))
        from hodlib import chapterpack
        cfg = ml.config()
        self.aside = (ml.marketplace(cfg), ml.headers_dir(cfg), os.path.join(self.kit, "aside_chapters"))
        moved = set_aside(*self.aside, chapterpack.MOD_PREFIX)
        if moved:
            self.log("level: set aside the older chapters %s into %s (put back at the end)" % (
                ", ".join(moved), self.aside[2]))
        if arena and not survival_chapters(ml.config().get("exe")):
            other = [m for m in ml.state()["mods"] if m.get("installed") and _pack(m.get("path"))[1]]
            if other:
                raise RuntimeError("setup.level: other Survival arenas are installed in the kit's Mod Loader (%s): "
                                   "Survival would not play this one; take them out first" % ", ".join(
                                       "%s %s" % (m["id"], m.get("title") or m.get("path")) for m in other))
        e = ml.track(path, False)
        self.entry, self.path = e["id"], path
        skip = getattr(chapterpack, "EDITOR_CHAPTER", 32)
        slots = ml.state()["slots"]
        chapter = lv.get("chapter") or next((c for c in range(ml.RESERVED + 1, ml.MAX_STAGES + 1)
                                             if c != skip and c <= len(slots) and not slots[c - 1]["entries"]), None)
        if chapter is None:
            raise RuntimeError("setup.level: no free chapter in the kit's Mod Loader (%s)" % self.kit)
        if chapter > EDITOR_CHAPTER:   # (33-99: the kit's Mod Loader must know them and its proxy carry "chapters")
            top = ml.top_chapter() if hasattr(ml, "top_chapter") else getattr(ml, "MAX_STAGES", EDITOR_CHAPTER)
            if chapter > top:
                raise RuntimeError("setup.level.chapter %d: work/mi_kit's Mod Loader takes chapters up to %d (%s): "
                                   "refresh the kit's tools from HEAD and give --proxy a HoD proxy with the chapters "
                                   "feature (mark \"hodchapters 1\")" % (chapter, top, "no chapters feature in its "
                                   "proxy" if hasattr(ml, "top_chapter") else "an older Mod Loader: no chapters 33-99"))
        r = ml.install(e["id"], chapter)
        self.chapter = chapter
        pkg = r.get("package") if isinstance(r, dict) else None   # (its custom enemies' game names: `read dlc` "@id")
        folder = next((q["folder"] for q in ml.packages(ml.config()) if q["package"] == pkg), None) if pkg else None
        self.pkg, self.pkg_folder = pkg, folder
        import hs_setup
        self.enemy_names = hs_setup.enemy_names_in(folder) if folder else {}
        if self.enemy_names:
            self.log("custom enemies' game names: %s" % ", ".join("%s=%s" % kv for kv in sorted(self.enemy_names.items())))
        shared = os.path.join(self.copy, "user", "0000000000000000")
        self.log("level %s exported %s, installed as chapter %d into %s (every instance's user/0000000000000000 links "
                 "there): %s" % (p.get("id"), path, chapter, shared, json.dumps(r, default=str)[:300]))
        return chapter

    def install_instance(self, n, lv, loader_data):
        """setup.instance_levels: instance n's own level over the shared chapter. The level is exported and installed
        (chapterpack.install, the shared chapter's package number and chapter) into a scratch folder of the kit, never
        into the game's content folder; every file of it that differs from the shared package's (or is new) becomes a
        row of <loader_data>/instances/<n>/level_rows.txt, which the kit Mod Loader's instance start turns into
        `content:` rows of instance n's own redirect table (instances.redirects_env). Only instance n's folder and the
        scratch folder are written: instance 1's (Play's) files are never touched. -> the rows' count."""
        if self.entry is None or self.pkg is None or not self.pkg_folder or not os.path.isdir(self.pkg_folder):
            raise RuntimeError("setup.instance_levels: the shared level must be installed first (setup.level)")
        if not isinstance(n, int) or n < 2:
            raise RuntimeError("setup.instance_levels: instance %r is not 2 or more (instance 1 is Play)" % (n,))
        import hs_setup
        if lv.get("make"):
            subprocess.run([sys.executable, "-I", hs_setup.rel(lv["make"])], cwd=hs_setup.BASE[0], check=True)
        with open(hs_setup.rel(lv["json"]), encoding="utf-8") as f:
            p = json.load(f)
        for k in ("id", "name", "title"):
            if lv.get(k):
                p[k] = lv[k]
        server, ml = self._loader()
        from hodlib import chapterpack
        os.makedirs(server.sharepack.PROJECTS, exist_ok=True)
        proj = os.path.join(server.sharepack.PROJECTS, p["name"] + ".json")
        if not os.path.exists(proj):
            with open(proj, "w") as f:
                json.dump(p, f)
            self.inst_projs.append(proj)
        base = os.path.join(self.kit, "instance_levels", str(n))
        shutil.rmtree(base, ignore_errors=True)
        self.scratch.append(base)
        out = os.path.join(base, "pack")
        os.makedirs(out)
        import inspect
        if "private_modules" in inspect.signature(server.export_chapter).parameters:
            path = server.export_chapter(p, out, private_modules=True)
        else:
            path = server.export_chapter(p, out)
        cdir, hdir = os.path.join(base, "content"), os.path.join(base, "headers")
        try:
            info = chapterpack.install(path, cdir, hdir, self.pkg, self.chapter,
                                       game_data=ml.game_data_dir(ml.config()))
        except chapterpack.PackError as e:   # (the scratch content folder holds no DLC: a level with custom enemies that
            raise RuntimeError(              # need it cannot be built there)
                "setup.instance_levels[%d]: the level could not be installed in the kit's scratch folder (%s). An "
                "instance level with custom enemies built from DLC enemies is not supported: use enemies of the "
                "base game or none" % (n, e)) from None
        mine = info["folder"]
        rows = diff_package(self.pkg_folder, mine)
        loc = os.path.join(loader_data, "instances", str(n))
        os.makedirs(loc, exist_ok=True)
        rp = os.path.join(loc, "level_rows.txt")
        key = os.path.basename(self.pkg_folder)
        with open(rp, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join("%s/%s\t%s\n" % (key, rel, real) for rel, real in rows))
        self.rows[n] = rp
        self.log("instance %d: own level %s, %d file(s) differ from the shared chapter's package: %s" % (
            n, p.get("id"), len(rows), rp))
        return len(rows)

    def uninstall(self):
        """Take this run's level out again (package, list entry, exported file, the project file when made here), then
        put the set-aside chapters back."""
        for rp in self.rows.values():
            try:
                os.remove(rp)
            except OSError:
                pass
        self.rows = {}
        for d in self.scratch:
            shutil.rmtree(d, ignore_errors=True)
        self.scratch = []
        for pj in self.inst_projs:
            try:
                os.remove(pj)
            except OSError:
                pass
        self.inst_projs = []
        if self.entry is None:
            self._restore()
            return
        server, ml = self._loader()
        ml.forget(self.entry, True)
        left = [s for s in ml.state()["slots"] for x in s["entries"] if x.get("mod_id") == self.entry]
        if left:
            raise RuntimeError("setup.level: entry %s still installed after forget: %s" % (self.entry, left[:1]))
        if self.proj_made and self.proj and os.path.isfile(self.proj):
            os.remove(self.proj)
        self.log("level taken out: chapter %s, entry %s, %s" % (self.chapter, self.entry, self.path))
        self.entry = None
        self._restore()

    def _restore(self):
        if self.aside is None:
            return
        back, kept = restore_aside(*self.aside)
        if back:
            self.log("level: put the chapters %s back" % ", ".join(back))
        if kept:
            self.log("level: still set aside (the name is taken in the game folder): %s" % ", ".join(kept))
        self.aside = None


def diff_package(shared, mine):
    """The files of an instance's own installed chapter package (`mine`) that differ from the shared one's, or that the
    shared one lacks -> [(relative path with /, absolute file)] sorted. The same chapter, so mod.json (it names the
    source and install time) is left out. A file the shared package has and the instance's lacks cannot be left out for
    one instance (rows only replace or add): RuntimeError; so does a different level script."""
    def walk(root):
        out = {}
        for d, _, fs in os.walk(root):
            for f in fs:
                full = os.path.join(d, f)
                out[os.path.relpath(full, root).replace(os.sep, "/")] = full
        return out
    a, b = walk(shared), walk(mine)
    gone = sorted(x for x in a if x not in b and x != "mod.json")
    if gone:
        raise RuntimeError("setup.instance_levels: the shared level's package has files this instance's level lacks "
                           "(%s): give both levels the same kinds of layers and files" % ", ".join(gone[:5]))
    rows = []
    for rel in sorted(b):
        if rel == "mod.json":
            continue
        if rel not in a or not _same_file(a[rel], b[rel]):
            if rel.lower().endswith(".lua"):
                raise RuntimeError("setup.instance_levels: the level script %s differs between the levels: one script "
                                   "for every instance" % rel)
            rows.append((rel, b[rel]))
    return rows


def _same_file(x, y):
    if os.path.getsize(x) != os.path.getsize(y):
        return False
    with open(x, "rb") as f, open(y, "rb") as g:
        return f.read() == g.read()


def plan(s):
    inst = s["instances"]
    n = inst["n"]
    out = ["game_mi copy and kit work/mi_kit as they are (mictl.py make / sync; never the install); hodsense's own "
           "pad daemon on 47615 must be down (it would take XInput slot 1)",
           ("stack: Steam tunnel test room (no room server): padd.py X360 pads 1-%d + owner block HoDPadOwner, kit "
            "Mod Loader --no-browser (HOD_START_NOACTIVATE, HOD_PAD_OWNER, HOD_FAKE_STEAM=1, HOD_TUNNEL_NETEM=<run>/"
            "netem.json, written {} first)" if inst.get("tunnel") else
            "stack: room server (UDP 47660), padd.py X360 pads 1-%d + owner block HoDPadOwner, kit Mod Loader "
            "--no-browser (HOD_START_NOACTIVATE, HOD_PAD_OWNER)") % min(n, 4),
           "kit hodmods.json: pad-message-box + %s" % (", ".join(sorted(inst.get("mods") or {})) or "nothing else")]
    for k in range(1, n + 1):
        ov = inst.get("override") or {}
        if inst.get("tunnel"):
            out.append("instance %d: %s, pad %d%s, no focus (watched %s s)" % (
                k, "Mod Loader online host + Steadier on + online launch" if k == 1 else "Mod Loader \"Add a local "
                "guest\" (/api/online/guest)", pad_of(k), " (shared: owner block)" if shared(k) else "",
                inst.get("focus_watch_s", 5)))
            continue
        how = "Play" if k == 1 else "inst_override (own feature data%s%s)" % (
            ", drop %s" % ",".join(ov.get("drop") or []) if ov.get("drop") else "",
            ", env %s" % ",".join(sorted(ov.get("env") or {})) if ov.get("env") else "") \
            if ov.get("n") == k else "Start Instance %d" % k
        out.append("instance %d: %s, pad %d%s, no focus (watched %s s)" % (
            k, how, pad_of(k), " (shared: owner block)" if shared(k) else "", inst.get("focus_watch_s", 5)))
    for k, lv in sorted((s.get("instance_levels") or {}).items()):
        out.append("instance %s: own level %s over the shared chapter (its files as content: rows of its own redirect "
                   "table; instance 1 keeps the shared level)" % (k, lv.get("json")))
    if s.get("proxy"):
        out.insert(1, "proxy: game_mi/dxgi.dll := %s for this launch (the old one kept, put back at the end)" % s["proxy"])
    import hs_setup
    if hs_setup.keep_alive_mem_every(s.get("keep_alive")):
        out.append("keep_alive.mem: every instance's own local player written back to max HP every %g s from the "
                   "runner (guest memory, no Lua mod)" % hs_setup.keep_alive_mem_every(s["keep_alive"]))
    elif s.get("keep_alive") not in (None, False):
        out.append("mod %s (keep_alive, every %g s) into the kit Mod Loader's store for this launch and enabled: every "
                   "instance keeps its own local player alive" % (hs_setup.KEEP_ALIVE_ID,
                                                                 hs_setup.keep_alive_every(s["keep_alive"])))
    for f in inst.get("hodmods") or []:
        out.append("mod file %s into the kit Mod Loader's store for this launch (taken out at the end)" % f)
    lv = s.get("level")
    if lv:
        out.insert(1, "level %s (%s): exported by work/mi_kit's editor, installed by its Mod Loader as chapter %s into "
                      "game_mi/user (shared by every instance), taken out again at the end; the lobby's chapter row is "
                      "not learned: `windows` reads each instance's chapter (on_level)" % (
                          lv.get("json"), lv.get("name") or "its own name", lv.get("chapter") or "first free"))
        if lv.get("modules"):
            out.insert(2, "level modules %s: copied from projects/enemymods into work/mi_kit's module store before the "
                          "export" % ", ".join(lv["modules"]))
    np = s.get("netplay")
    if np:
        out.append("netplay in game_mi's OpenHoD.toml (kept, put back at the end): %s" % (
            "netplay_enabled = false before Play (instance 1 boots offline; Play's start passes with a chapter above 32), "
            "then enabled %s once instance 1's window is up, before instance 2 starts (instances 2+ copy it; Start "
            "Instance forces netplay_enabled = true there)" % str(np.get("enabled", True)).lower()
            if np.get("when") == "after_start" else "enabled %s before Play" % str(np.get("enabled", True)).lower()))
    if inst.get("env"):
        out.append("Mod Loader environment (the games inherit it): %s" % ", ".join(
            "%s=%s" % kv for kv in sorted(inst["env"].items())))
    out.append("tile behind the user's windows" if inst.get("tile", True) else "windows left where they open")
    out.append("stop: every game_mi PID started here, %spadd.py, Mod Loader, room server (by PID)" % (
        "the loader leaves the test room (game_mi's toml put back), " if inst.get("tunnel") else ""))
    return out


class MiSetup:
    """hs_setup.Setup's interface (prepare, make, level, netplay, mods, pads, start, stop, remove, logs) for N
    instances. Extra: pad_addr(n), pid_of(n), hs(n, argv), drive(n, seq), windows(seconds, sheet, run_dir)."""
    multi = True

    def __init__(self, setup, run_dir, log=print, harness=None, win=None, probe=None, runner=None,
                 sleep=time.sleep, now=time.time, kitlevel=None):
        self.s, self.run, self.log = setup, run_dir, log
        os.makedirs(run_dir, exist_ok=True)
        self.h, self.win, self.probe, self.runner = harness, win, probe, runner
        self.kitlevel, self.chapter = kitlevel, None    # (setup.level: KitLevel, made in level(); its chapter)
        self.sleep, self.now = sleep, now
        self.bridges, self.pids, self.started, self.fg_seen, self.owner_ok = {}, {}, set(), {}, set()
        self.stopped = set()   # (instances ended by an inst_stop step)
        self.stack_up, self.pid, self.copy, self.proxy = False, None, None, None
        self.owned = False     # (set once preflight saw no game_mi process: from then on every game_mi PID is ours)
        self.proxy_baks, self.proxy_md5, self.hodmods_in = [], None, []
        self.heal = None    # (setup.keep_alive.mem: hs_heal.HealLoop, started at the end of start())

    @property
    def cfg(self):
        return self.s["instances"]

    @property
    def n(self):
        return int(self.cfg["n"])

    @property
    def tunnel(self):
        return self.cfg.get("tunnel") is True

    @property
    def netem_path(self):
        return os.path.join(os.path.abspath(self.run), NETEM_FILE)

    def ml_env(self):
        """The kit Mod Loader's extra environment: instances.env, plus the tunnel's two variables."""
        said = {k: v for k, v in (self.s.get("env") or {}).items() if k == "HOD_LOG_FULL"}   # (the kit's own word, wherever it stands)
        env = {**hs_net.GAME_ENV, **said, **(self.cfg.get("env") or {})}   # (hs_net.py: from this PC only)
        if self.tunnel:
            env.update({"HOD_FAKE_STEAM": "1", "HOD_TUNNEL_NETEM": self.netem_path})
        return env

    def _kit_tunnel_check(self):
        """In place of the old harness's sync_kit (--kit-src): work/mi_kit's Mod Loader must already carry netem.py
        with LocalSteam (HOD_FAKE_STEAM); nothing is copied into the kit here."""
        p = os.path.join(self.h.m.KIT, "tools", "modloader", "netem.py")
        try:
            with open(p, encoding="utf-8") as f:
                ok = "LocalSteam" in f.read()
        except OSError:
            ok = False
        if not ok:
            raise RuntimeError("setup.instances.tunnel: %s has no netem.py with LocalSteam (HOD_FAKE_STEAM): the "
                               "Mod Loader has no tunnel since 2026-12-26, only an older kit copy still does" % os.path.dirname(p))
        self.log("tunnel: kit Mod Loader has netem.py (LocalSteam); profile %s" % self.netem_path)

    def _start_stack(self):
        """The old harness's start_stack, with instances.env (and for the tunnel its variables) merged into the Mod
        Loader's start, and for the tunnel the kit check in place of sync_kit."""
        h, m = self.h, self.h.m
        env = self.ml_env()
        if "HOD_DEV_FEATURES" in env:   # (modloader.py's dev hook: a kit Mod Loader copy from before it would run without)
            try:
                with open(os.path.join(m.KIT, "tools", "modloader", "modloader.py"), encoding="utf-8") as f:
                    hook = "HOD_DEV_FEATURES" in f.read()
            except OSError:
                hook = False
            if not hook:
                raise RuntimeError("instances.env HOD_DEV_FEATURES: %s's modloader.py has no such hook: refresh "
                                   "work/mi_kit's tools from a HEAD with it (mictl.py sync)" % m.KIT)
        if ((self.cfg.get("mods") or {}).get("collision-shapes") or {}).get("enabled"):
            # (since 6c04c330 the Mod Loader names wide-maps for a start with Enhanced Level Editor Features on: a kit
            # Mod Loader copy from before it starts the game without it, and levels over 409 cells wrap online. That
            # copy ran C-online-wide-map-x-wrap WM1 2026-12-12 14:26 and failed for it)
            try:
                with open(os.path.join(m.KIT, "tools", "modloader", "modloader.py"), encoding="utf-8") as f:
                    wide = "WIDE_MAPS_ID" in f.read()
            except OSError:
                wide = False
            if not wide:
                raise RuntimeError("instances.mods collision-shapes: %s's modloader.py is from before wide-maps "
                                   "(6c04c330) and would start without it: refresh work/mi_kit's tools from HEAD "
                                   "(git archive HEAD tools, then robocopy into work\\mi_kit\\tools /E /XD __pycache__ "
                                   "bin loader_data)" % m.KIT)
        if self.tunnel:
            h.tunnel, h.join_cond, h.netem_path = True, None, self.netem_path
            h.sync_kit = self._kit_tunnel_check       # (instance attribute: the harness's own copies from --kit-src)
        orig = getattr(m, "ml_start", None)
        if env and orig is not None:
            def ml_start(extra_env=None):
                e = dict(extra_env or {})
                e.update(env)
                return orig(e)
            m.ml_start = ml_start
        try:
            h.start_stack()
        finally:
            if env and orig is not None:
                m.ml_start = orig
        if self.tunnel:   # (the harness wrote netmatrix's baseline; the loader's bridge starts only at the online launch)
            write_netem(self.netem_path, {})
        if env:
            self.log("Mod Loader environment: %s" % ", ".join("%s=%s" % kv for kv in sorted(env.items())))

    def set_netem(self, profile):
        """The netem step: `profile` to <run>/netem.json at once. -> the step's text."""
        if not self.tunnel:
            raise RuntimeError("netem: this launch has no setup.instances.tunnel")
        e = netem_errors(profile)
        if e:
            raise RuntimeError("netem: %s (the bridge would turn conditions off)" % e)
        write_netem(self.netem_path, profile)
        txt = "%s := %s" % (self.netem_path, json.dumps(profile, sort_keys=True))
        self.log("netem: " + txt)
        return txt

    # -- set-up (run_kit's order: prepare, make, level, mods, pads, start)
    def prepare(self):
        if self.h is None:
            self.h = _harness(self.n, self.cfg.get("override"), self.run)
        if self.win is None:
            self.win = Win32(self.h.m)
        if self.probe is None:
            import hs_setup
            self.probe = hs_setup.pad_probe
        self.copy = self.h.m.GAME
        self.proxy = os.path.join(self.copy, "dxgi.dll")
        self.put_back_toml()   # (a run that died after setup.netplay's write: its backup goes back first)
        st = self.probe()
        if st != "down":
            raise RuntimeError("hodsense's one-pad daemon answers on 47615 (%s): its pad would take an XInput slot "
                               "before padd.py's pads 1-4; stop it by its own PID first" % st)
        self.h.preflight()      # (game_mi has no running process; stale pids.json entries of ours cleared)
        self.owned = True
        self.swap_proxy()
        self.install_hodmods()
        self.install_keep_alive()

    def make(self):
        self.log("game_mi %s and kit %s used as they are" % (self.h.m.GAME, self.h.m.KIT))

    # -- setup.proxy (--proxy PATH: the build under test) and instances.hodmods (a test mod for this launch only)
    def proxy_targets(self):
        """The dxgi.dll files the Mod Loader's Start copies from / checks: game_mi's own and the kit's tools/bin one (the
        loader syncs the kit's over game_mi's at each start, 2026-12-07 first mmap run: md5 26ce00ea came back)."""
        return [self.proxy, os.path.join(self.h.m.KIT, "tools", "bin", "hodproxy", "dxgi.dll")]

    def swap_proxy(self):
        """setup.proxy over every proxy_targets() file for this launch; each old one is kept as <file>.hodsense_bak
        and put back by remove(). A backup left by a run that died is put back first."""
        want = self.s.get("proxy")
        import hs_setup
        for t in self.proxy_targets():
            bak = t + ".hodsense_bak"
            if os.path.isfile(bak):
                shutil.copy2(bak, t)
                os.remove(bak)
                self.log("proxy: put back the %s an earlier run had set aside" % t)
        if not want:
            return
        src = want if os.path.isabs(want) else hs_setup.rel(want)
        if not os.path.isfile(src):
            raise RuntimeError("setup.proxy %s: no such file" % src)
        for t in self.proxy_targets():
            bak = t + ".hodsense_bak"
            shutil.copy2(t, bak)
            self.proxy_baks.append((t, bak))
            shutil.copy2(src, t)
        self.proxy_md5 = hs_setup.md5(self.proxy)
        self.log("proxy: %s := %s (md5 %s; the old ones are kept until the end)" % (
            " and ".join(self.proxy_targets()), src, self.proxy_md5))

    def install_hodmods(self):
        """instances.hodmods: each file into the kit Mod Loader's store (loader_data/hodmods) before the stack starts."""
        import hs_setup
        d = os.path.join(self.h.m.LDATA, "hodmods")
        os.makedirs(d, exist_ok=True)
        for f in self.cfg.get("hodmods") or []:
            src = f if os.path.isabs(f) else hs_setup.rel(f)
            if not os.path.isfile(src):
                raise RuntimeError("instances.hodmods %s: no such file (build it first)" % src)
            dst = os.path.join(d, os.path.basename(src))
            if os.path.isfile(dst) and hs_setup.md5(dst) != hs_setup.md5(src):
                raise RuntimeError("instances.hodmods: %s is already in the kit's store with other content (a standing "
                                   "mod of that name: not replaced)" % dst)
            if not os.path.isfile(dst):
                shutil.copy2(src, dst)
                self.hodmods_in.append(dst)
                self.log("mod %s put into the kit's Mod Loader store" % os.path.basename(dst))

    def keep_alive_s(self):
        """setup.keep_alive's heal period in seconds, or None when off."""
        import hs_setup
        return hs_setup.keep_alive_every(self.s.get("keep_alive"))

    def install_keep_alive(self):
        """setup.keep_alive: the keep-alive mod packed (this launch's EVERY_S) into the kit Mod Loader's store, so
        start() can enable it for every instance. A file of that name left by a run that died is ours: replaced."""
        ka = self.keep_alive_s()
        if not ka:
            return
        import hs_setup
        data = hs_setup.pack_folder(hs_setup.keep_alive_mod(self.run, ka))
        dst = os.path.join(self.h.m.LDATA, "hodmods", KEEP_ALIVE_FILE)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.isfile(dst):
            self.log("keep_alive: an earlier run's %s in the kit's store replaced" % KEEP_ALIVE_FILE)
        with open(dst, "wb") as f:
            f.write(data)
        if dst not in self.hodmods_in:
            self.hodmods_in.append(dst)     # (taken out by put_back_proxy_and_mods)
        self.log("keep_alive: on for every instance (each keeps its own local player), a hurt player healed to max "
                 "every %g s, a killing hit leaves 1 HP" % ka)

    def keep_alive_report(self):
        """Per instance: did the mod load there, and how often it acted (its proxy log)."""
        import hs_setup
        for k in range(1, self.n + 1):
            c = hs_setup.keep_alive_count([self.h.log_path(k, "proxy")])
            self.log("keep_alive instance %d: %s, %d heals, %d killing hits cut" % (
                k, "on" if c["on"] else "NOT SEEN in its proxy log (the mod may not have loaded)", c["heal"],
                c["saved"]))

    def level(self):
        """setup.level: installed once into game_mi's shared content folder before any instance starts (KitLevel)."""
        ld = os.path.join(self.h.m.KIT, "tools", "modloader", "loader_data")
        for k in range(2, MAX_INST + 1):   # (a level_rows.txt a crashed run left: a launch without instance_levels has none)
            stale = os.path.join(ld, "instances", str(k), "level_rows.txt")
            if os.path.isfile(stale) and not (self.s.get("instance_levels") or {}).get(str(k)):
                os.remove(stale)
                self.log("instance %d: took out a leftover level_rows.txt" % k)
        lv = self.s.get("level")
        if not lv:
            return None
        if not self.owned:
            raise RuntimeError("setup.level: prepare did not finish (a game_mi process may be running)")
        if self.kitlevel is None:
            self.kitlevel = KitLevel(self.h.m.KIT, self.copy, self.log)
        self.chapter = self.kitlevel.install(lv)
        il = self.s.get("instance_levels")
        if il:
            ld = os.path.join(self.h.m.KIT, "tools", "modloader", "loader_data")
            for k in sorted(il, key=int):
                self.kitlevel.install_instance(int(k), il[k], ld)
        self.enemy_names = dict(getattr(self.kitlevel, "enemy_names", None) or {})   # (hs_run copies it into hs_clone.NAMES)
        return self.chapter

    def netplay(self, when="make"):
        """setup.netplay on game_mi's own OpenHoD.toml (Play reads it; Start Instance n copies it into instance
        n's folder and forces netplay_enabled = true there: instances.instance_toml). hs_run's "make" call does nothing:
        the writes happen in start(), around Play:
          "before_play": "when": "make" (the default) writes the lines; "after_start" writes netplay_enabled = false,
            so Play's start_setup passes its netplay_chapters_check (a chapter above 32 installed) and instance 1
            boots offline (single player);
          "after_play": "after_start" writes the lines once instance 1's window is up (the game read its toml before it
            made its window: the window options are in that file) and before instance 2 starts.
        The file's old bytes are kept as OpenHoD.toml.hodsense_bak and put back by remove() (or by the next
        prepare() after a run that died). -> the {key: literal} written, or None."""
        np = self.s.get("netplay")
        if not np or when == "make":
            return None
        after = np.get("when", "make") == "after_start"
        if when == "before_play":
            want = {"netplay_enabled": "false"} if after else self._netplay_lines(np)
        elif when == "after_play":
            if not after:
                return None
            want = self._netplay_lines(np)
        else:
            raise ValueError("netplay: when %r" % when)
        t = self._toml()
        if not os.path.isfile(t):
            raise RuntimeError("setup.netplay: %s has no OpenHoD.toml (mictl.py make writes it)" % self.copy)
        bak = t + ".hodsense_bak"
        if not os.path.isfile(bak):
            shutil.copy2(t, bak)
        nt = _netplay_toml()
        with open(t, "rb") as f:
            raw = f.read()
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = nt.edit_text((raw[3:] if bom else raw).decode("utf-8"), want)
        with open(t, "wb") as f:
            f.write((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))
        self.log("netplay in game_mi's OpenHoD.toml (%s%s): %s" % (
            when, ": instance 1 boots offline" if when == "before_play" and after else
            ": instance 1 is up; instances 2+ copy it" if when == "after_play" else "",
            ", ".join("%s = %s" % kv for kv in want.items())))
        return want

    @staticmethod
    def _netplay_lines(np):
        nt = _netplay_toml()
        want = {"netplay_enabled": "true" if np.get("enabled", True) else "false"}
        if np.get("name") is not None:
            want["netplay_name"] = nt._quote(nt.clean_name(np["name"]))
        if np.get("server") is not None:
            want["netplay_server"] = nt._quote(np["server"])
        return want

    def _toml(self):
        import hs_setup
        if os.path.basename(os.path.normpath(self.copy or "")).lower() != "game_mi" or hs_setup.is_source_path(self.copy):
            raise RuntimeError("setup.netplay: %s is not the game_mi test copy: refusing to write its settings" % self.copy)
        return hs_slots.game_toml(self.copy)

    def put_back_toml(self):
        """game_mi's OpenHoD.toml as it was before setup.netplay's writes (a few tries: a just-closed game)."""
        t = hs_slots.game_toml(self.copy or "")
        bak = t + ".hodsense_bak"
        if not self.copy or not os.path.isfile(bak):
            return
        self._toml()
        for i in range(10):
            try:
                shutil.copy2(bak, t)
                break
            except OSError:
                if i == 9:
                    raise
                self.sleep(1.0)
        os.remove(bak)
        self.log("netplay: game_mi's OpenHoD.toml put back")

    def mods(self):
        pass      # (written into the kit's hodmods.json in start(): the stack's own start writes it empty)

    def pads(self, quiet=False):
        if not self.stack_up:
            self._start_stack()
            self.stack_up = True
            bad = [x for x in self.h.res["steps"] if not x["ok"]]
            if bad:
                raise RuntimeError("stack: %s %s" % (bad[0]["step"], bad[0]["info"]))
            for k in range(1, self.n + 1):
                self.bridges[k] = Bridge(k, self._send)
            self.log("pad bridges: %s" % ", ".join("%d=%s" % (k, b.addr()) for k, b in sorted(self.bridges.items())))
            return
        r = self._send("ping")
        if r != "ok":
            raise RuntimeError("padd.py does not answer (%s): its pads can't be plugged again in order mid-run" % r)

    def _send(self, line):
        with PADD_LOCK:
            try:
                return self.h.pad.cmd(line)
            except (OSError, ConnectionError) as e:
                return "error %s" % e

    def _watch_focus(self, seconds):
        end = self.now() + seconds
        while True:
            fg = self.win.foreground()
            for k, hw in self.win.windows().items():
                if fg and hw == fg:
                    self.fg_seen[k] = True
                    self.log("FOCUS: instance %d's window was in front" % k)
            if self.now() >= end:
                return
            self.sleep(0.25)

    def start(self):
        mods = dict(self.cfg.get("mods") or {})
        if self.keep_alive_s():
            import hs_setup
            mods[hs_setup.KEEP_ALIVE_ID] = {"enabled": True}
        self.h.write_mods(mods)
        self.netplay("before_play")
        for k in range(1, self.n + 1):
            ok = self._tunnel_start(k) if self.tunnel else self.h.start_instance(k)
            self.started |= set(self.win.pids().values())
            for p in self.started:
                hs_slots.child(p, "game (instances)")
            if not ok:
                bad = [x for x in self.h.res["steps"] if not x["ok"]]
                raise RuntimeError("instance %d did not start: %s" % (k, bad[-1]["info"] if bad else "window not up"))
            self.fg_seen.setdefault(k, False)
            self._watch_focus(float(self.cfg.get("focus_watch_s", 5)))
            if k == 1:
                self.netplay("after_play")   # (instance 1 up and past its toml read; before Start Instance 2)
        self.pids = self.win.pids()
        self.started |= set(self.pids.values())
        missing = [k for k in range(1, self.n + 1) if k not in self.pids]
        if missing:
            raise RuntimeError("no window for instance(s) %s after the starts" % missing)
        if self.cfg.get("tile", True):
            self.win.tile()
        self.pid = self.pids[1]
        self.log("instances up: %s" % ", ".join("%d=pid %d" % kv for kv in sorted(self.pids.items())))
        if self.proxy_md5:
            import hs_setup
            now = hs_setup.md5(self.proxy)
            if now != self.proxy_md5:
                raise RuntimeError("game_mi/dxgi.dll changed during the starts (md5 %s, set %s): the Mod Loader put its "
                                   "own proxy there" % (now, self.proxy_md5))
        import hs_setup
        mem_s = hs_setup.keep_alive_mem_every(self.s.get("keep_alive"))
        if mem_s and not self.heal:
            import hs_heal
            self.heal = hs_heal.HealLoop(self.n, self.pid_of, mem_s, self.log)
            self.heal.start()
        return self.pid

    def _online(self, path, body=None):
        r = self.h.m.post(path, body)
        return r if isinstance(r, dict) else {}

    def _wait(self, fn, timeout, every=1.0):
        end = self.now() + timeout
        while True:
            v = fn()
            if v or self.now() >= end:
                return v
            self.sleep(every)

    def _tunnel_start(self, k):
        """Instance k through the Mod Loader's test room (the old harness's tunnel_host / tunnel_join starts, without
        their nav.json pad steps: the kit's lobby create / lobby quick do the game's part). -> its window came up."""
        res = self.h.res["steps"]

        def bad(step, info):
            res.append({"step": step, "ok": False, "info": info})
            return False
        if k == 1:
            self._online("/api/online/host")
            st = self._wait(lambda: (lambda s: s if s.get("phase") == "hosting" and s.get("own_address") else None)(
                self._online("/api/online/state")), 20)
            if not st:
                return bad("tunnel test room made", "no room (/api/online/state never showed phase hosting with an "
                                                    "own_address): is HOD_FAKE_STEAM reaching the kit's Mod Loader?")
            self.log("tunnel: test room made: %s" % json.dumps(st, default=str)[:200])
            self._online("/api/online/steady", {"on": True})
            r = self._online("/api/online/launch")
            what = "online launch"
        else:
            r = self._online("/api/online/guest")
            what = "add local guest %d" % k
        if r.get("error") or r.get("http"):
            return bad(what, str(r.get("error") or r)[:300])
        self.log("tunnel: %s: %s" % (what, r.get("own_address") or r.get("guests") or "ok"))
        if not self._wait(lambda: k in self.win.windows(), 90):
            return bad("window %d up" % k, "no window for instance %d after %s" % (k, what))
        return True

    # -- the steps' helpers
    def pid_of(self, n):
        if n in self.stopped:
            raise RuntimeError("instance %d was stopped by an inst_stop step" % n)
        if n not in self.pids:
            self.pids.update(self.win.pids())
            self.started |= set(self.pids.values())
        if n not in self.pids:
            raise RuntimeError("instance %d has no window (closed or crashed?)" % n)
        return self.pids[n]

    def stop_instance(self, n):
        """inst_stop: end instance n's game by its own PID mid-run (the host quitting). Its pad bridge stays (the
        others' pads are untouched); later windows read it as no window, hs / pad steps on it fail by name, and the
        end-of-run stop has nothing left of it to kill. -> the step's text."""
        pid = self.pid_of(n)
        if self.win.pids().get(n) != pid:    # (crashed earlier: the cached PID may belong to another process now)
            raise RuntimeError("instance %d has no window with pid %d (closed or crashed?): not killing" % (n, pid))
        self.h.m.kill(pid, tree=False)
        self.started.discard(pid)
        self.pids.pop(n, None)
        if n == 1:
            self.pid = None
        self.stopped.add(n)
        self.log("inst_stop: instance %d (pid %d) stopped" % (n, pid))
        return "instance %d (pid %d) stopped" % (n, pid)

    def pad_addr(self, n):
        return self.bridges[n].addr()

    def ensure_owner(self, n):
        """Instances 4-6: their proxy took owner mode for pad 4 (padmap.h line), else RuntimeError (never a focus grab)."""
        if not shared(n) or n in self.owner_ok:
            return
        sys.path.insert(0, os.path.join(WORK, "multi_instance"))
        import mih
        path = self.h.log_path(n, "proxy")
        end = self.now() + 15
        while not mih.owner_mode_on(path, n):
            if self.now() >= end:
                raise RuntimeError("instance %d can't read pad %d in the background: its hodproxy.log has no 'pad: on "
                                   "(... owner block ... names instance %d' line (proxy older than padmap.h owner mode, "
                                   "or HOD_PAD_OWNER did not reach it)" % (n, SHARED_PAD, n))
            self.sleep(0.5)
        self.owner_ok.add(n)

    def player_of(self, n):
        try:
            return self.win.local_slot(self.pid_of(n)) or n
        except Exception:  # noqa: BLE001  (not in a stage / unreadable: the join order [guess])
            return n

    def hs(self, n, argv, timeout=1800, player=None):
        """A hodsense command on instance n as its own process: (rc, lines)."""
        self.ensure_owner(n)
        cmd = [sys.executable, "-I", "-B", HODSENSE, "--pid", str(self.pid_of(n)), "--pad", self.pad_addr(n),
               "--player", str(player or self.player_of(n))] + list(argv)
        if self.runner:
            return self.runner(cmd, timeout)
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=__import__("hs_clone").names_env(),
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"")
            out = out.decode("utf-8", "replace") if isinstance(out, bytes) else out
            return 1, out.splitlines() + ["timed out after %d s" % timeout]
        return r.returncode, (r.stdout + r.stderr).splitlines()

    def drive(self, n, seq):
        """Timed holds (hs_run pad grammar) on instance n's pad, through its bridge."""
        import hodsense as hs
        self.ensure_owner(n)
        pad = hs.Pad(("127.0.0.1", self.bridges[n].port))
        try:
            for b, ms in hs.parse_seq(seq):
                pad.hold([] if b in ("_", "") else b.split("+"))
                self.sleep(ms / 1000.0)
        finally:
            pad.close()
        errs = self.bridges[n].errors
        if errs:
            raise RuntimeError("pad %d: %s" % (pad_of(n), "; ".join(errs[-3:])))

    def windows(self, seconds, sheet=None, run_dir=None):
        """{n: {...}} for every instance; see the module text. Never activates a window."""
        wins = self.win.windows()
        pids = dict(self.pids)
        pids.update(self.win.pids())

        def clocks():
            out = {}
            for k in range(1, self.n + 1):
                try:
                    out[k] = self.win.clock(pids[k]) if k in pids else None
                except Exception:  # noqa: BLE001
                    out[k] = None
            return out
        t0, c0 = self.now(), clocks()
        if seconds:
            self.sleep(float(seconds))
        t1, c1 = self.now(), clocks()
        fg = self.win.foreground()
        out = {}
        for k in range(1, self.n + 1):
            hw = wins.get(k)
            pic = self.win.picture(hw) if hw else None
            try:
                slot = self.win.local_slot(pids[k]) if k in pids else None
            except Exception:  # noqa: BLE001
                slot = None
            try:
                st = self.win.stage(pids[k]) if k in pids else None
            except Exception:  # noqa: BLE001  (unreadable: every chapter field None, on_level False with a level)
                st = None
            out[k] = dict(pid=pids.get(k), up=hw is not None, fg=bool(hw and fg == hw),
                          iconic=bool(hw and self.win.iconic(hw)), lit=bool(pic and pic["lit"] > LIT_SHARE),
                          mean=pic["mean"] if pic else None, fps=fps_of(c0[k], c1[k], t0, t1),
                          started_fg=self.fg_seen.get(k, False), local_slot=slot, **stage_facts(st, self.chapter))
        if sheet:
            path, blank = self.win.sheet(sheet, run_dir or self.run)
            out[0] = {"sheet": path, "blank": list(blank or [])}
        return out

    # -- stop
    def stop(self, pads=True):
        if self.h is None or not self.owned:   # (prepare failed: nothing was started here, so nothing is stopped)
            self.log("multi-instance stop: nothing of ours to stop (prepare did not finish)")
            return
        if self.heal:
            self.heal.stop()      # (before the games are killed: its report is logged here)
            self.heal = None
        try:
            self.h.collect()      # (every instance's logs + proxy option lines into the run folder's mi/)
        except Exception as e:  # noqa: BLE001
            self.log("collect failed: %r" % e)
        if self.keep_alive_s():
            try:
                self.keep_alive_report()
            except Exception as e:  # noqa: BLE001
                self.log("keep_alive count failed: %r" % e)
        alive = set()
        try:
            alive = set(self.win.pids().values())
        except Exception as e:  # noqa: BLE001
            self.log("window list failed: %r" % e)
        for pid in sorted(self.started | alive):   # (preflight saw no game_mi process: every one now is ours)
            self.h.m.kill(pid, tree=False)
            self.log("stopped game_mi pid %d" % pid)
        self.started.clear()
        self.pids, self.pid = {}, None
        if pads and self.tunnel and self.stack_up:
            try:   # (the loader leaves the test room and puts game_mi's toml back once the games are gone)
                r = self._online("/api/online/leave")
                self.log("tunnel: left the test room%s" % (": " + str(r.get("error")) if r.get("error") else ""))
                self.sleep(3.0)
            except Exception as e:  # noqa: BLE001  (its next start puts the toml back: restore_when_closed)
                self.log("tunnel: leave failed: %r" % e)
        if pads:
            for b in self.bridges.values():
                b.close()
            self.bridges = {}
            self.h.stop()        # (padd.py quit + its PID, the Mod Loader and the room server by their PIDs)
            self.stack_up = False

    def put_back_proxy_and_mods(self):
        """setup.proxy's backup back over game_mi/dxgi.dll (a few tries: a just-closed game may still hold it) and
        instances.hodmods' files out of the kit's store."""
        try:
            for t, bak in list(self.proxy_baks):
                if not os.path.isfile(bak):
                    continue
                for i in range(10):
                    try:
                        shutil.copy2(bak, t)
                        break
                    except OSError:
                        if i == 9:
                            raise
                        self.sleep(1.0)
                os.remove(bak)
                self.proxy_baks.remove((t, bak))
                self.log("proxy: %s put back" % t)
        finally:
            for dst in self.hodmods_in:
                if os.path.isfile(dst):
                    os.remove(dst)
                    self.log("mod %s taken out of the kit's store" % os.path.basename(dst))
            self.hodmods_in = []

    def remove(self):
        """game_mi and the kit stay (standing test copies); this run's level is taken out (after stop(): every game
        closed, the stack's Mod Loader stopped). A failure raises: hs_run logs it as 'cleanup failed'."""
        try:
            try:
                self.put_back_proxy_and_mods()  # (first: a failing level uninstall must not leave the test proxy in game_mi)
            finally:
                self.put_back_toml()
        finally:
            kl = self.kitlevel
            if kl is not None and (kl.entry is not None or getattr(kl, "aside", None)):   # (aside: a failed install)
                self.kitlevel.uninstall()
        self.log("game_mi kept (a standing test copy: mictl.py remove takes it away)")

    def logs(self):
        d = {"proxy": self.h.log_path(1, "proxy"), "game": self.h.log_path(1, "game")}
        for k in range(1, self.n + 1):
            d["inst%d_proxy" % k] = self.h.log_path(k, "proxy")
            d["inst%d_game" % k] = self.h.log_path(k, "game")
        d["room"] = "" if self.cfg.get("tunnel") else (getattr(self.h, "server_log", "") or "")   # (hrnp.log, live)
        return d


# ------------------------------------------------------------------------------------------------ the runner's steps
def _value(argv, lines):
    if argv and argv[0] == "read" and lines:
        try:
            return json.loads(lines[-1])
        except ValueError:
            return None
    return lines


def step(runner, v, st, vars_, marks, run_dir):
    """(ok, text) of a multi-instance step (inst_hs / inst_pad / windows) or of any step with with_inst_hs."""
    mi = getattr(runner.b, "mi", None)
    if mi is None:
        return False, "%s: this launch has no setup.instances" % (v or "with_inst_hs")
    ths = []
    for key, cmd in sorted((st.get("with_inst_hs") or {}).items()):
        res = []

        def run_cmd(k=int(key), argv=shlex.split(cmd), res=res):
            try:
                res.append(mi.hs(k, argv))
            except (Exception, SystemExit) as e:  # noqa: BLE001
                res.append((1, ["instance %d %s failed: %s" % (k, argv[:2], e)]))
        th = threading.Thread(target=run_cmd, daemon=True)
        th.start()
        ths.append((int(key), cmd, th, res))
    pads = []
    for key, seq in sorted((st.get("with_inst_pad") or {}).items()):
        err = []

        def run_pad(k=int(key), seq=seq, err=err):
            try:
                mi.drive(k, seq)
            except (Exception, SystemExit) as e:  # noqa: BLE001
                err.append("instance %d pad failed: %s" % (k, e))
        th = threading.Thread(target=run_pad, daemon=True)
        pads.append((th, err))
    val = None
    try:
        if v == "inst_hs":
            argv = shlex.split(st["inst_hs"])
            rc, lines = mi.hs(st["inst"], argv, player=st.get("player"))
            ok = rc in st.get("ok_rc", [0])
            val = _value(argv, lines)
            txt = "instance %d rc %d: %s" % (st["inst"], rc, lines[-1] if lines else "")
            if _gone(lines):
                ok, txt = False, "its game closed or crashed during the play: " + txt
            if rc != 0 and len(lines) > 1:
                for ln in lines[:-1][-40:]:
                    runner.out("      | " + ln)
        elif v == "inst_pad":
            mi.drive(st["inst"], st["inst_pad"])
            ok, txt = True, "instance %d pad" % st["inst"]
        elif v == "inst_stop":
            ok, txt = True, mi.stop_instance(st["inst_stop"])
        elif v == "netem":
            prof = st["netem"]
            if isinstance(prof, str):
                import hs_setup
                with open(hs_setup.rel(prof), encoding="utf-8") as f:
                    prof = json.load(f)
            ok, txt, val = True, mi.set_netem(prof), prof
        elif v == "windows":
            secs = 3 if st["windows"] is True else st["windows"]
            val = mi.windows(secs, st.get("sheet"), run_dir)
            ok = True
            txt = "; ".join("%d: %s%s%s fps %s%s" % (k, "up" if w["up"] else "NO WINDOW", " FRONT" if w["fg"] else "",
                                                     " lit" if w["lit"] else " BLACK", w["fps"],
                                                     "" if w.get("on_level") is None else " chapter %s%s" % (
                                                         w.get("chapter"), "" if w["on_level"] else " NOT THE LEVEL"))
                            for k, w in sorted(val.items()) if k)
            if 0 in val:
                txt += "; sheet %s%s" % (val[0]["sheet"], " blank %s" % val[0]["blank"] if val[0]["blank"] else "")
                vars_.setdefault("_shots", []).append(val[0]["sheet"])
        else:     # (hs / watch with with_inst_hs: the runner's own step, the others running meanwhile)
            plain = {k: x for k, x in st.items() if k not in KEYS}
            # (online the host's slot is not 1 [live 12-07: p9 host, p10 guest]: instance 1's own slot for this step
            # only, put back after; an explicit "player" in the step wins)
            keep = (getattr(runner.b, "player", None), runner.player)
            keep_pid = getattr(runner.b, "pid", None)
            keep_api = getattr(runner.b, "api_inst", 1)
            seen = st.get("inst", 1) if any(x in st for x in ON_INSTANCE) else 1   # (a watch samples, the guest-write steps act on, another instance)
            if seen != 1:
                runner.b.pid = mi.pid_of(seen)
                runner.b.api_inst = seen   # (OpenHoD: that game's API; unused without setup.api_access)
            if "player" not in st:
                pl = mi.player_of(seen)
                if hasattr(runner.b, "player"):
                    runner.b.player = pl
                runner.player = pl
                plain["player"] = pl     # (the runner's own host_slot must not swap it back to instance 1's)
            try:
                for th, _err in pads:
                    th.start()
                ok, txt = runner.step(plain, vars_, marks, run_dir)
                for th, err in pads:
                    th.join(float(st.get("with_wait", 900)))
                    if err or th.is_alive():
                        ok, txt = False, txt + "; " + (err[0] if err else "a pad sequence did not end")
            finally:
                if seen != 1:
                    runner.b.pid, runner.b.api_inst = keep_pid, keep_api
                if hasattr(runner.b, "player"):
                    runner.b.player = keep[0]
                runner.player = keep[1]
            return _join(ths, st, vars_, ok, txt, runner)
    except (Exception, SystemExit) as e:  # noqa: BLE001
        _join(ths, st, vars_, False, "", runner)
        raise
    if st.get("as"):
        vars_[st["as"]] = val
    ok, txt = _join(ths, st, vars_, ok, txt, runner)
    a = st[v]
    return ok, "%s %s: %s" % (v, a if isinstance(a, str) else json.dumps(a), txt)


def _gone(lines):
    import hs_run
    return hs_run.game_gone(lines)


def _join(ths, st, vars_, ok, txt, runner):
    if not ths:
        return ok, txt
    got = {}
    for k, cmd, th, res in ths:
        th.join(float(st.get("with_wait", 900)))
        rc, lines = res[0] if res else (1, ["did not finish in %s s" % st.get("with_wait", 900)])
        got[k] = lines
        good = rc in st.get("with_ok_rc", [0]) and not _gone(lines)   # (a play whose game was gone fails)
        ok = ok and good
        txt += "; instance %d rc %d: %s" % (k, rc, lines[-1] if lines else "")
        runner.out("  with_inst_hs %d %r rc %d: %s" % (k, cmd, rc, lines[-1] if lines else ""))
    if st.get("with_as"):
        vars_[st["with_as"]] = got
    return ok, txt
