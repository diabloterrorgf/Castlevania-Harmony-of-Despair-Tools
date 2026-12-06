"""Behaviour-engine proof game test (HOD_PROXY_START_HERE.md 8.3 "Test all"). Only with the user's OK and the test
lock held (take it BEFORE setup: setup writes into the game copy).

  python -I bh_proof.py setup [first]    fresh copy recomps/wrexxial/game_bhproof of game (never game_fresh_v060), the
                                         dev proxy in it, the glyphs mod's start built for the copy by the Mod
                                         Loader's own code (rows, text, art redirects, the compiled features'
                                         settings) into tools/hodproxy/tests/harness/out/proof_loader, and the behaviour mods
                                         (the three proofs and bh-items) in its feature folder; the glyphs' numbers
                                         are the loader's (item slots): first N pre-registers Refectio at N and Arma
                                         Custos at N + 1 (default: the loader's own, 8 / 9), each proof's items.json
                                         and the state get them
  python -I bh_proof.py run <mode> [s]   compiled | lua | wasm: Play's fast start into chapter 1 as Shanoa with that
                                         mode's variables; waits s seconds (default 20)
  python -I bh_proof.py player           the local player: object, HP/MP, position, equipment words
  python -I bh_proof.py equip [a] [b]    glyph items 0x80D+a / 0x80D+b (default: setup's numbers) into her first two
                                         glyph slots
  python -I bh_proof.py hp <value>       sets her HP (to watch a heal)
  python -I bh_proof.py shots <n> <ms> <prefix>   n half-size screenshots of the game window, ms apart
  python -I bh_proof.py log [pattern]    the copy's hodproxy.log lines of the behaviour engine and the glyphs
  python -I bh_proof.py close            closes the copy's game by its PID (never other processes)

Shield Rod comparison (compiled hub feature vs the proof-shield-rod behaviour mod; Alucard, character 1):
  python -I bh_proof.py sr-setup         writes ONLY under tools/hodproxy/tests/harness/out (no game folder, no lock needed): the
                                         feature data root out/sr_feature_data (shield-rod/shield-rod.dat + .txt, and
                                         behaviour/proof-shield-rod/ with spells.bin + items.json) and out/sr_redirects.txt
                                         (the Mod Loader's redirects of out/sr_loader, roots pointed at the copy). Needs
                                         `setup` done first (the copy with the dev proxy)
  python -I bh_proof.py run sr-compiled [s]   HOD_FEATURES=shield-rod, no behaviour mod, Alucard (default s 20)
  python -I bh_proof.py run sr-lua [s]        HOD_BEHAVIOUR=proof-shield-rod, no compiled shield-rod, Alucard
  python -I bh_proof.py sr-equip [shield_item]   rod item into hand word 0 (and the shield item into word 1 if given)
  python -I bh_proof.py sr-summary       snapshots the live log for the last sr run and prints the lines to compare
  --dry-run (anywhere)                   run / sr-setup / sr-equip print the env, files and arguments, touch nothing
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
SRC = os.path.join(ROOT, "recomps", "wrexxial", "game")
COPY = os.path.join(ROOT, "recomps", "wrexxial", "game_bhproof")
DLL = os.path.join(ROOT, "tools", "hodproxy", "tests", "harness", "out", "proxy", "dxgi.dll")
EXE = os.path.join(COPY, "harmonyrecomp.exe")
LOG = os.path.join(COPY, "hodmods", "hodproxy.log")
OUT = os.path.join(ROOT, "tools", "hodproxy", "tests", "harness", "out")
LDATA = os.path.join(OUT, "proof_loader")
STATE = os.path.join(OUT, "proof_state.json")
PROOF = os.path.join(ROOT, "tools", "hodproxy", "behaviour", "proof")
TITLE_ID = "58410A7A"
DRY = False
SR_LOADER = os.path.join(OUT, "sr_loader")
SR_BUILT = os.path.join(SR_LOADER, "built", "e1186f43600b6ce9")
SR_FEATURE = os.path.join(SR_LOADER, "features", "shield-rod")
SR_ROOT = os.path.join(OUT, "sr_feature_data")
SR_REDIRECTS = os.path.join(OUT, "sr_redirects.txt")
SR_MOD = "proof-shield-rod"
SR_MODES = ("sr-compiled", "sr-lua")
ALUCARD = 1
assert "game_fresh_v060" not in COPY

ITEMS_LUA = r"""
-- bh-items: step 2's items 6-8 in a stage (deferred work, rules, budgets): logs what it sees
local function say(...) hod.log('info', 'ITEMS', ...) end
local rule, mpmod, body
local hurt_n = 0
hod.on('stage_start', function() say('stage_start') rule, mpmod, body = nil, nil, nil end)
hod.on('frame', function(p, dt)
  if not p.is_local then return end
  if not rule then
    rule = hod.damage_rule{target = p, scale = 0.5}
    mpmod = hod.modifier{stat = 'mp_gain', player = p, scale = 2}
    body = hod.body_override(p, {palette = 1})
    say('rules', rule ~= nil, mpmod ~= nil, body)
    for _, st in ipairs({'int', 'def', 'lck', 'atk'}) do hod.modifier{stat = st, player = p, add = 10} end
  end
end, {filter = {player = true}})
hod.on('hurt', function(t, s, amount)
  hurt_n = hurt_n + 1
  if hurt_n <= 6 then say('hurt', hod.debug.dump(t), 'amount', amount) end
end)
hod.on('mp_gain', function(p, amount, src) if src ~= hod.mp_sources.curse then say('mp_gain', amount, src) end end)
hod.every(10, function() say('alive', 'deferred', hod.deferred()) end)
hod.on('stage_end', function() say('stage_end') end)
-- the plume check: Refectio's sprite (shared with proof-refectio) and whether its band frames' sizes were learned
local RFX = hod.sprite("data/opd/skill/rfx/p_rfx00.opd")
hod.every(2, function()
  local known, first = 0, nil
  for f = 26, 105 do
    local x, y, w, h = hod.frame_rect(RFX, f)
    if x then known = known + 1; first = first or string.format("%d: %.0f %.0f %.0f %.0f", f, x, y, w, h) end
  end
  say('plume rects', known, 'of 80', first or '-')
end)
local hits = 0
hod.on('hit', function(a, t, lost, el)
  hits = hits + 1
  if hits <= 40 then say('hit', hod.debug.dump(a), '->', hod.debug.dump(t), 'lost', lost) end
end)
"""


HITS_LUA = r"""
-- bh-hits: the hit log only (no modifiers): the baseline for damage comparisons
local n = 0
hod.on('hit', function(a, t, lost)
  n = n + 1
  if n <= 40 then hod.log('info', 'ITEMS', 'hit', hod.debug.dump(a), '->', hod.debug.dump(t), 'lost', lost) end
end)
"""


def marketplace(cfg):
    return os.path.join(cfg["content_root"], "0000000000000000", TITLE_ID, "00000002")


PROOF_ITEMS = {"proof-refectio": {"refectio": "glyphs/refectio"}, "proof-arma-custos": {"arma-custos": "glyphs/arma-custos"},
               "proof-refectio-wasm": {"refectio": "glyphs/refectio"}}   # (each proof's behaviour block "items")


def glyph_numbers():
    """{"refectio": index, "arma-custos": index} of setup's start."""
    st = json.load(open(STATE))
    return {k.split("/")[1]: v["index"] for k, v in st["items"].items()}


def setup(first=None):
    if game_pid():
        sys.exit("the copy's game is running: close it first")
    if os.path.exists(COPY):
        shutil.rmtree(COPY)
    shutil.copytree(SRC, COPY, ignore=shutil.ignore_patterns("logs", "hodproxy.log", "hodproxy.prev.log"))
    shutil.copy2(DLL, os.path.join(COPY, "dxgi.dll"))
    if os.path.exists(LDATA):
        shutil.rmtree(LDATA)
    os.makedirs(os.path.join(LDATA, "hodmods"))
    if first is not None:   # (the loader's registry, as if these numbers had been given before: a v1 file, which the
        # loader migrates to v2 by the glyphs' uuids at this start, C1)
        json.dump({"version": 1, "glyph": {"glyphs/refectio": first, "glyphs/arma-custos": first + 1}},
                  open(os.path.join(LDATA, "item_slots.json"), "w"))
    for d in glob.glob(os.path.join(ROOT, "tools", "modloader", "loader_data", "hodmods", "glyphs-RESOURCES-*")):
        shutil.copytree(d, os.path.join(LDATA, "hodmods", os.path.basename(d)))   # (the art built before)
    # (the glyphs mod no longer ships in tools/modloader/mods (72559a4, Dana's ports leave the package): added here as
    # a player adds Dana's release, the loader's own rules for a FORMER copy, same id and uuids, so the numbers stay)
    shutil.copy2(os.path.join(ROOT, "tools", "dana_mods", "glyphs.hodmod"), os.path.join(LDATA, "hodmods"))
    store = {"hodmods.json": {"glyphs": {"enabled": True, "order": 0, "options": {}}}}
    from hodlib import enemyproxy, hodmod
    enemyproxy.PROXY = DLL   # (the Mod Loader reads the proxy's marks and features from it)
    from modloader import hodmods
    cfg = {"exe": EXE, "content_root": os.path.join(COPY, "user")}
    m = hodmods.Mods(os.path.join(ROOT, "tools", "modloader", "mods"), LDATA,
                     lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                     lambda c: os.path.join(COPY, "assets"), lambda c: marketplace(c), lambda c: [])
    act = m.before_start(cfg, False)
    print("mods:", [a["id"] for a in act], "redirects:", m.start_redirects)
    slots = m.scan(cfg)[1].slots   # (the same numbers the start was built with)
    items = {k: slots.info(u) for k, u in (("glyphs/refectio", "b13f8b09-daa8-535d-96e0-7649388a674e"),
                                           ("glyphs/arma-custos", "c58f9173-ee07-5a2e-a167-3384b99ca4fb"))}   # (C1: by uuid)
    print("glyph numbers:", {k: v["index"] for k, v in items.items()})
    feats = m.features(act)
    hub = sorted(f for f, v in feats.items() if v == hodmod.HUB_VAR)
    root = m.write_feature_data(m.hub_settings(act, hub), m.hub_data(act, hub), m.hub_computed(act, hub, {}))
    beh = os.path.join(root, "behaviour")
    if os.path.exists(beh):
        shutil.rmtree(beh)
    for mid in ("proof-refectio", "proof-arma-custos", "proof-refectio-wasm"):
        dst = os.path.join(beh, mid)
        os.makedirs(dst)
        for f in os.listdir(os.path.join(PROOF, mid)):
            if f.endswith((".txt", ".json", ".lua")):
                shutil.copy2(os.path.join(PROOF, mid, f), dst)
    shutil.copy2(os.path.join(OUT, "proof-refectio-wasm.wasm"), os.path.join(beh, "proof-refectio-wasm", "main.wasm"))
    for mid, names in PROOF_ITEMS.items():   # (what the Mod Loader writes for a behaviour block's "items")
        json.dump({n: items[k] for n, k in names.items()}, open(os.path.join(beh, mid, "items.json"), "w"), indent=1)
    os.makedirs(os.path.join(beh, "bh-hits"))
    open(os.path.join(beh, "bh-hits", "behaviour.txt"), "w", newline="\n").write("api 1\nlua main\n")
    open(os.path.join(beh, "bh-hits", "main.lua"), "w", newline="\n").write(HITS_LUA)
    os.makedirs(os.path.join(beh, "bh-items"))
    open(os.path.join(beh, "bh-items", "behaviour.txt"), "w", newline="\n").write("api 1\nlua main\n")
    open(os.path.join(beh, "bh-items", "main.lua"), "w", newline="\n").write(ITEMS_LUA)
    json.dump({"redirects": m.start_redirects, "hub": hub, "root": root, "feats": feats, "items": items}, open(STATE, "w"),
              indent=1)
    print("hub features:", hub, "feature data:", root)


def sr_settings():
    """{key: number} of shield-rod.txt (the compiled feature's settings, written by the Mod Loader)."""
    out = {}
    for l in open(os.path.join(SR_FEATURE, "shield-rod.txt"), encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#"):
            k, _, v = l.partition(" ")
            try:
                out[k] = float(v) if "." in v else int(v)
            except ValueError:
                pass
    return out


def sr_redirects_text():
    """The Mod Loader's redirects.txt for the shield rod start, with the two root lines pointed at the copy (it was built
    for recomps/wrexxial/game; the proxy matches game paths below the root)."""
    lines = open(os.path.join(SR_BUILT, "redirects.txt"), encoding="utf-8").read().splitlines()
    roots = {"game": os.path.join(COPY, "assets"), "content": marketplace({"content_root": os.path.join(COPY, "user")})}
    out = []
    for l in lines:
        m = re.match(r"root (game|content) ", l)
        out.append("root %s %s" % (m.group(1), roots[m.group(1)]) if m else l)
    return "\n".join(out) + "\n"


def sr_items_json():
    """items.json of the Lua mod ("data items", ITEM_SLOTS_SPEC.md's form {kind, type, index, id, cast}): the rod's
    numbers from shield-rod.txt (main.lua reads rod_item = id, rod_weapon = index)."""
    st = sr_settings()
    return {"shield-rod": {"kind": "weapon", "type": 3, "index": st["rod_weapon"], "id": st["rod_item"], "cast": 1}}


def sr_setup():
    src = os.path.join(PROOF, SR_MOD)
    for n in (os.path.join(SR_FEATURE, "shield-rod.dat"), os.path.join(SR_FEATURE, "shield-rod.txt"),
              os.path.join(SR_BUILT, "redirects.txt"), src):
        if not os.path.exists(n):
            sys.exit("missing: %s%s" % (n, " (the mod is being written by another agent)" if n == src else ""))
    if not os.path.isdir(COPY):
        print("note: the copy %s does not exist yet: run `setup` first (under the test lock)" % COPY)
    dat = os.path.join(SR_ROOT, "shield-rod")
    mod = os.path.join(SR_ROOT, "behaviour", SR_MOD)
    files = sorted(f for f in os.listdir(src) if f.endswith((".txt", ".json", ".lua")))
    beh = open(os.path.join(src, "behaviour.txt"), encoding="utf-8").read() if "behaviour.txt" in files else ""
    print("feature data root:", SR_ROOT)
    print("  shield-rod/: shield-rod.dat, shield-rod.txt (compiled mode)")
    print("  behaviour/%s/: %s; spells.bin <- shield-rod.dat (behaviour.txt bin lines: %s); items.json (generated)" %
          (SR_MOD, ", ".join(files), re.findall(r"^bin\s+.*$", beh, re.M) or "none"))
    print("redirects:", SR_REDIRECTS, "(%d lines)" % len(sr_redirects_text().splitlines()))
    print("items.json:", json.dumps(sr_items_json()))
    if DRY:
        print("dry run: nothing written")
        return
    if os.path.exists(SR_ROOT):
        shutil.rmtree(SR_ROOT)
    os.makedirs(dat)
    os.makedirs(mod)
    for f in ("shield-rod.dat", "shield-rod.txt"):
        shutil.copy2(os.path.join(SR_FEATURE, f), dat)
    for f in files:
        shutil.copy2(os.path.join(src, f), mod)
    shutil.copy2(os.path.join(SR_FEATURE, "shield-rod.dat"), os.path.join(mod, "spells.bin"))
    json.dump(sr_items_json(), open(os.path.join(mod, "items.json"), "w"), indent=1)
    open(SR_REDIRECTS, "w", newline="\n").write(sr_redirects_text())
    print("written")


def sr_env(mode):
    from hodlib import hodmod
    env = {hodmod.HUB_DATA_VAR: SR_ROOT, "HOD_REDIRECTS": SR_REDIRECTS}
    if mode == "sr-compiled":
        env[hodmod.HUB_VAR] = "shield-rod"   # (no behaviour mod)
    else:
        env[hodmod.BEHAVIOUR_VAR] = SR_MOD   # (no compiled shield-rod: HOD_FEATURES unset)
    return env


def sr_snapshot(mode):
    if os.path.exists(LOG):
        shutil.copy2(LOG, os.path.join(OUT, "sr_log_%s.log" % mode))


SR_CAST = r"shield-rod: cast the .* Shield spell for \d+ MP"
SR_PATTERNS = [("compiled casts", SR_CAST), ("compiled other", r"shield-rod:"),
               ("Lua mod", r"proof-shield-rod|SHIELDROD|shield_rod|Shield Rod"),
               ("sound bank", r"behaviour: sound bank .*queued"),
               ("sound cue", r"behaviour: sound cue .* is not loaded"),
               ("turned off", r"turned off|budget over|Lua panic")]


def sr_summary():
    last = os.path.join(OUT, "sr_last_mode.txt")
    if os.path.exists(last):
        sr_snapshot(open(last).read().strip())
    for mode in SR_MODES:
        f = os.path.join(OUT, "sr_log_%s.log" % mode)
        print("=== %s (%s)" % (mode, f if os.path.exists(f) else "no log yet"))
        if not os.path.exists(f):
            continue
        lines = open(f, encoding="utf-8", errors="replace").read().splitlines()
        for title, pat in SR_PATTERNS:
            if (mode == "sr-lua") == title.startswith("compiled") or (mode == "sr-compiled" and title == "Lua mod"):
                continue
            hit = [l for l in lines if re.search(pat, l)]
            if title == "compiled other":
                hit = [l for l in hit if not re.search(SR_CAST, l)]
            print("-- %s: %d line(s)" % (title, len(hit)))
            for l in hit[:40]:
                print("   " + l)


def sr_equip(shield=None):
    st = sr_settings()
    if DRY:
        print("dry run: would write %d to hand word 0%s" % (st["rod_item"], "" if shield is None else ", %d to word 1" % shield))
        return
    info, words = local_player()
    print("before:", json.dumps(info["words"][:4]))
    eq = int(info["equip"], 16)
    write_u32(eq, st["rod_item"])
    if shield is not None:
        write_u32(eq + 4, shield)
    print("after: ", json.dumps(local_player()[0]["words"][:4]))
    if shield is None:
        print("no shield id given: equip a shield (Alucard Shield) from the menu, or pass its item id")


def mode_env(mode):
    if mode in SR_MODES:
        return sr_env(mode)
    st = json.load(open(STATE))
    from hodlib import hodmod
    env = {hodmod.HUB_DATA_VAR: st["root"]}
    if st["redirects"]:
        env["HOD_REDIRECTS"] = st["redirects"]
    if mode == "compiled":
        env[hodmod.HUB_VAR] = ",".join(st["hub"])
    elif mode == "lua":
        env[hodmod.BEHAVIOUR_VAR] = "proof-refectio,proof-arma-custos,bh-items"
    elif mode == "base":   # (the hit log only: no modifiers, the baseline)
        env[hodmod.BEHAVIOUR_VAR] = "bh-hits"
    elif mode == "wasm":
        env[hodmod.BEHAVIOUR_VAR] = "proof-refectio-wasm,proof-arma-custos"
    else:
        sys.exit("mode: compiled | lua | wasm | base | sr-compiled | sr-lua")
    others = [f for f in st["hub"] if f not in ("refectio", "arma-custos")]   # (the glyphs mod's other features, if any)
    if mode != "compiled" and others:
        env[hodmod.HUB_VAR] = ",".join(others)
    return env


def log_lines(pat=None):
    if not os.path.exists(LOG):
        return []
    text = open(LOG, encoding="utf-8", errors="replace").read()
    keep = re.compile(pat) if pat else re.compile(r"behaviour|proof-|bh-items|refectio|arma-custos|features: |fastplay")
    return [l for l in text.splitlines() if keep.search(l)]


def game_pid():
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "(Get-Process harmonyrecomp -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq '%s' }).Id" % EXE],
                         capture_output=True, text=True).stdout.split()
    return int(out[0]) if out else None


def run(mode, secs, glyph=None, char=None):
    if char is None:
        char = ALUCARD if mode in SR_MODES else 5
    if DRY:
        print("dry run: run %s for %d s, character %d, exe %s" % (mode, secs, char, EXE))
        print("env:", json.dumps(mode_env(mode), indent=1))
        if mode in SR_MODES:
            print("needs: %s, %s and the copy %s (setup)" % (SR_ROOT, SR_REDIRECTS, COPY))
        return
    if game_pid():
        sys.exit("the copy's game is running: close it first")
    if mode in SR_MODES and not (os.path.isdir(SR_ROOT) and os.path.exists(SR_REDIRECTS)):
        sys.exit("run sr-setup first")
    env = os.path.join(OUT, "proof_env_%s.json" % mode)
    json.dump(mode_env(mode), open(env, "w"))
    if mode in SR_MODES:
        open(os.path.join(OUT, "sr_last_mode.txt"), "w").write(mode)
    if os.path.exists(LOG):
        os.replace(LOG, LOG + ".%s.prev" % mode)
    from hodlib import enemyproxy
    enemyproxy.PROXY = DLL
    import play_chapter
    sys.argv = ["play_chapter.py", "--number", "1", "--character", str(char), "--exe", EXE, "--start-env", env,
                "--launch", json.dumps([EXE, "--user_data_root=" + os.path.join(COPY, "user")])]
    t0 = time.time()
    nums = glyph_numbers() if char == 5 else {}
    glyph = nums.get("refectio") if glyph is None else glyph
    import threading
    done = threading.Event()

    def prime():   # (Shanoa's saved equipment: Refectio in slot 8, Arma Custos in slot 12, owned; the stage equips
        import dump_guest   #  her from the save model, which the game loads at boot: written until the stage runs)
        dump_guest.set_target(EXE)
        sm = 0x82933588 + 0x1018
        base = sm + (6 * 15) * 4 - 20
        n = 0
        while not done.is_set():
            try:
                dump_guest.write_guest(base + 4 * 8, (0x80D + glyph).to_bytes(4, "big"))
                dump_guest.write_guest(base + 4 * 12, (0x80D + nums["arma-custos"]).to_bytes(4, "big"))
                for g in (glyph, nums["arma-custos"]):
                    dump_guest.write_guest(sm + 0x3E8 + 0x80D + g, bytes([0x13]))
                n += 1
            except BaseException:  # noqa: BLE001  (no game yet)
                pass
            time.sleep(0.05)
        print("primed", n, "times")
    th = threading.Thread(target=prime, daemon=True)
    if char == 5:   # (Shanoa only: the glyphs go in her saved slots)
        th.start()
    else:
        done.set()
    try:
        play_chapter.main()
    finally:
        done.set()
        if th.is_alive():
            th.join(2)
        pid = game_pid()
        print("game pid", pid, "after %.1f s" % (time.time() - t0))
    time.sleep(secs)
    if mode in SR_MODES:
        sr_snapshot(mode)
        print("\n".join(log_lines(r"behaviour|shield-rod|proof-|features: |fastplay|turned off")[-60:]))
    else:
        print("\n".join(log_lines()[-60:]))


# --- guest memory (dump_guest: guest G at host 0x1_0000_0000 + G, big-endian) ---------------------------------------
def mem():
    import dump_guest
    dump_guest.set_target(EXE)
    k32, h = dump_guest.open_process(dump_guest.find_pid())
    rd = lambda a, n=4: dump_guest.read_guest(k32, h, a, n)  # noqa: E731
    return dump_guest, k32, h, rd


def u32(b):
    return int.from_bytes(b, "big")


def f32(b):
    import struct
    return struct.unpack(">f", b)[0]


def local_player():
    dg, k32, h, rd = mem()
    try:
        m = u32(rd(0x8291D9F0))
        table, end = u32(rd(m + 0xAC)), u32(rd(m + 0xB0))
        found = []
        for e in range(table, min(end, table + 65536 * 16), 16):
            hnd, obj = u32(rd(e)), u32(rd(e + 4))
            if not obj or not (u32(rd(obj + 8)) & 2):
                continue
            if u32(rd(obj + 0x930)) == 1:
                found.append((hnd, obj))
        if not found:
            sys.exit("no local player")
        hnd, obj = found[0]
        p = u32(rd(obj + 0x924))
        s = u32(rd(p + 88)) if p else 0
        eq = u32(rd(obj + 0x9C8))
        words = [u32(rd(eq + 4 * k)) for k in range(15)] if eq else []
        info = {"handle": hex(hnd), "obj": hex(obj), "stats": hex(s), "equip": hex(eq),
                "hp": f32(rd(s + 4)) if s else None, "hp_max": (f32(rd(s + 16)) + f32(rd(s + 28))) if s else None,
                "mp": f32(rd(s + 8)) if s else None, "x": f32(rd(obj + 0x8EC)), "y": f32(rd(obj + 0x8F0)),
                "words": [hex(w) for w in words]}
        return info, words
    finally:
        k32.CloseHandle(h)


def write_u32(a, v):
    import dump_guest
    dump_guest.set_target(EXE)
    dump_guest.write_guest(a, v.to_bytes(4, "big"))


def write_f32(a, v):
    import struct
    import dump_guest
    dump_guest.set_target(EXE)
    dump_guest.write_guest(a, struct.pack(">f", v))


def shots(n, gap_ms, prefix):
    import ctypes
    from ctypes import wintypes
    from PIL import ImageGrab
    import play_chapter
    hwnd = play_chapter.find_window()
    r = wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
    for i in range(n):
        img = ImageGrab.grab((r.left, r.top, r.right, r.bottom), all_screens=True)
        img = img.resize((img.width // 2, img.height // 2))
        img.save("%s_%02d.png" % (prefix, i))
        time.sleep(gap_ms / 1000)
    print("saved", n)


def main():
    global DRY
    if "--dry-run" in sys.argv:
        DRY = True
        sys.argv.remove("--dry-run")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "log"
    if cmd in ("-h", "--help", "help"):
        print(__doc__)
    elif cmd == "sr-setup":
        sr_setup()
    elif cmd == "sr-equip":
        sr_equip(int(sys.argv[2]) if len(sys.argv) > 2 else None)
    elif cmd == "sr-summary":
        sr_summary()
    elif cmd == "setup":
        if DRY:
            sys.exit("dry run: setup copies the whole game: not supported")
        setup(int(sys.argv[2]) if len(sys.argv) > 2 else None)
    elif cmd == "run":
        run(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 20, int(sys.argv[4]) if len(sys.argv) > 4 else None,
            int(sys.argv[5]) if len(sys.argv) > 5 else None)
    elif cmd == "player":
        print(json.dumps(local_player()[0], indent=1))
    elif cmd == "equip":
        a = int(sys.argv[2]) if len(sys.argv) > 2 else glyph_numbers()["refectio"]
        b = int(sys.argv[3]) if len(sys.argv) > 3 else glyph_numbers()["arma-custos"]
        info, words = local_player()
        slots = [k for k, w in enumerate(words) if 0x80D <= w < 0x80D + 0x100]
        print("glyph slots", slots, [hex(words[k]) for k in slots])
        eq = int(info["equip"], 16)
        for k, g in zip(slots[:2], (a, b)):
            write_u32(eq + 4 * k, 0x80D + g)
        print(json.dumps(local_player()[0]["words"]))
    elif cmd == "hp":
        info, _ = local_player()
        write_f32(int(info["stats"], 16) + 4, float(sys.argv[2]))
        print(json.dumps(local_player()[0], indent=1))
    elif cmd == "shots":
        shots(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
    elif cmd == "log":
        print("\n".join(log_lines(sys.argv[2] if len(sys.argv) > 2 else None)))
    elif cmd == "close":
        pid = game_pid()
        if pid:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        print("closed", pid)


if __name__ == "__main__":
    main()
