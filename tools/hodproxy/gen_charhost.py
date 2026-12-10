"""Writes tools/hodproxy/charhost_templates.h: the character host templates (tools/charhost/templates/*.json, H2) as the
proxy's tables (charhost.h, spec v0.23, CHARACTER_HOST_DESIGN.md H5).

The JSON is the source; this script adds only what H5 needs that H2 did not record, each fingerprinted here against
the template's own module image (the engine checks the same fingerprints in each seat's clone at the host player's
first update, so a wrong rva fails closed, never runs):
  - ctor:    the state-object constructor (r3 the object, r4 ctrl: +0 the base state vtable, +4 ctrl, +8 ctrl+88,
             +12 ctrl entry 271, +16 0.0), the call init makes for every state (SIMON_TEMPLATE_RE §2.1);
  - tryhurt: TryHurt (r3 a state object -> r3 low byte: it changed the state), the first call of every state update
             (R7, spec question Q1);
  - nofloor: the no-floor check (the same shape: setState 15), every state update's second call (Q1);
  - startmotion (optional): an attack state's own start-motion function, its state vtable's entry 5 (r3 the state
             object, r4 the motion, r5 -> obj+28: ctrl+584 = r4, ctrl+7 = ctrl+8 = 1, the motion timers reset), which
             `held` rules call to start their motion (Simon 0x1BEF8, states 23-25; Soma's states have none: a bare
             write);
  - free_motions: the motion ids named motions take (spec v0.23 D, Q7), in order: ids whose stock entry has no
             animation (word 0 = 0xFF, checked here) and that neither the module nor the exe sets (read in the module's
             motion writes, ctrl+584; the exe's per-motion overrides stop at 0x49). Read from the template's motions
             table "free" (template.free_motions, as the Mod Loader does): Simon 193-235, Soma 45 ids (SOMA_TEMPLATE_RE
             §4.5).
The motion entry (8 bytes, the table at the template's `motions` rva, each player's copy at entity+0x74): word 0 the
animation index in the character's .opd animation list (0xFF: keep the current one; the exe reads it in 8244A250 and
gives it to 823D4098), word 1 flags (0 or 2; no reader found in the exe or the module: kept).
usage: python -I tools/hodproxy/gen_charhost.py [--check]   (--check: exit 1 when the header is out of date)
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from charhost import template as T   # noqa: E402

OUT = os.path.join(HERE, "charhost_templates.h")
TEMPLATES = ("simon", "soma", "maria", "charlotte", "shanoa", "julius", "jonathan", "richter", "alucard", "axearmor",
             "fuma", "yoko")

# (name -> {fact: (rva, words)}): read in each module's recompiled code (generated/dllsimon, dllsoma, ...) and the RE docs
EXTRA = {
    "simon": {"ctor": (0x1C6F8, 26), "tryhurt": (0x1C760, 84), "nofloor": (0x1C8B0, 30), "startmotion": (0x1BEF8, 29)},
    "soma": {"ctor": (0x1B020, 26), "tryhurt": (0x1B088, 84), "nofloor": (0x1B1D8, 30)},
    "maria": {"ctor": (0x1A230, 26), "tryhurt": (0x1A298, 84), "nofloor": (0x1A3E8, 30)},
    "charlotte": {"ctor": (0x1A978, 26), "tryhurt": (0x1A9E0, 84), "nofloor": (0x1AB30, 30), "startmotion": (0x1A120, 31)},
    # (slotaccept: her slot donor, state 38, has the shared accept-attack answer 1 (li r3,1); the copy points its accept
    #  word at the shared answer 0 (SHANOA_TEMPLATE_RE.md 4.4), as the other templates' donors answer)
    "shanoa": {"ctor": (0x1A6E0, 26), "tryhurt": (0x1A748, 84), "nofloor": (0x1A898, 30), "startmotion": (0x19E88, 31),
               "slotaccept": (0x1CC48, 2)},
    # (no slotaccept: his slot donor, state 10, already answers 0; startmotion is states' vt[5] at 0x32C0/0x32D8/0x32F0;
    #  all four match Simon's code word for word but the addresses: JULIUS_TEMPLATE_RE.md 11)
    "julius": {"ctor": (0x1E5E8, 26), "tryhurt": (0x1E650, 84), "nofloor": (0x1E7A0, 30), "startmotion": (0x1DDE8, 29)},
    # (the six below: no slotaccept, each slot vtable's accept is `li r3,0`; ctor/tryhurt/nofloor are Simon's code but the
    #  module-relative words, startmotion stores what Simon's does (31-word ones: another register allocation) and is
    #  vt[5] of three state vtables; jonathan, alucard and axearmor read in the plain images, not the TU2 recompiles)
    "jonathan": {"ctor": (0x1BC68, 26), "tryhurt": (0x1BCD0, 84), "nofloor": (0x1BE20, 30), "startmotion": (0x1B468, 29)},
    "richter": {"ctor": (0x1B998, 26), "tryhurt": (0x1BA00, 84), "nofloor": (0x1BB50, 30), "startmotion": (0x1B130, 31)},
    "alucard": {"ctor": (0x1C468, 26), "tryhurt": (0x1C4D0, 84), "nofloor": (0x1C620, 30), "startmotion": (0x1BD18, 31)},
    "axearmor": {"ctor": (0x1C638, 26), "tryhurt": (0x1C6A0, 84), "nofloor": (0x1C7F0, 30), "startmotion": (0x1BDD0, 31)},
    "fuma": {"ctor": (0x1C6F8, 26), "tryhurt": (0x1C760, 84), "nofloor": (0x1C8B0, 30), "startmotion": (0x1BEF8, 29)},
    "yoko": {"ctor": (0x1C800, 26), "tryhurt": (0x1C868, 84), "nofloor": (0x1C9B8, 30), "startmotion": (0x1BFA8, 31)},
}
MAX_FREE = 64
# The six base-game modules the title update patches (data/player_dll/<module>.dllp, applied by the SDK at load): the
# game runs the TU2 code, whose functions sit at other rvas (same code, re-aimed branches; TryHurt's word 65 is a code
# address). A base player of these six is recognised by these TU2 starts and fingerprints (charhost.h base_template,
# FAIL EM2 2026-12-03); the plain ones (EXTRA) stay for the host clones, made from the plain module. Read by
# tools/hodproxy/find_tu2_sigs.py (`--check` re-derives them from the plain image and the TU2 recompile).
# (name -> {fact: (rva, words, code_sig)})
TU2 = {
    "soma": {"ctor": (0x1B148, 26, 0xA8964A3CEC390C3A), "tryhurt": (0x1B1B0, 84, 0x6FD6A67FFE1429AB)},
    "charlotte": {"ctor": (0x1A9D8, 26, 0xB7E95CB12D5E5D3B), "tryhurt": (0x1AA40, 84, 0xA27898CCAB462E8D)},
    "shanoa": {"ctor": (0x1A788, 26, 0xE42BA7A95C10A186), "tryhurt": (0x1A7F0, 84, 0x7CC04AE70F68DB77)},
    "jonathan": {"ctor": (0x1BCA0, 26, 0x5C3498725A29BC08), "tryhurt": (0x1BD08, 84, 0x5B45B48015DB6C27)},
    "alucard": {"ctor": (0x1C610, 26, 0x01D8F801B8D478F1), "tryhurt": (0x1C678, 84, 0x766305B1EFCDA3ED)},
    "axearmor": {"ctor": (0x1C5F8, 26, 0x33E564E646E7E029), "tryhurt": (0x1C660, 84, 0x6CE66DCB13116D2B)},
}
# Every template's base class keeps these at the same ctrl offsets (both base updates are the same code: Soma RE §4.1)
DT_AT = 564      # ctrl+564: the frame's seconds, the base update's own dt (no state update gets an f1)
STATES_AT = 92   # ctrl+92: the 54 state-object pointers
OBJECTS = {"entity": 0, "ctrl": 1, "body": 2, "jump_state": 3}
TYPES = {"i32": 0, "u32": 1, "u8": 2, "f32": 3}
ACCESS = {"read": 0, "owner_write": 1}


# TryHurt's setState call (ctrl vtable entry 86, vt+344): the words at TryHurt + these offsets, in every template's
# plain image (and the TU2 recompiles: the same code); the call returns to TryHurt + TRYHURT_RET (charhost.h kTryHurtRet)
TRYHURT_CALL_WORDS = {0x4C: 0x816B0158, 0x50: 0x7D6903A6, 0x54: 0x4E800421}
TRYHURT_RET = 0x58
# hod.reset_attack (spec v0.61): ctrl vtable entry 122, the module's attack reset, is in every template's plain image
# `li r11,6; li r10,3; stw r11,attack_kind(r3); stw r10,attack_phase(r3); stw r11,attack_request(r3); blr` (Simon
# 0x14750; the state objects' reset vt[4], Simon 0x1CB18, stores the same through obj+4). The engine copies those three
# stores, so the field offsets are checked against the code here.
RESET_ATTACK_ENTRY = 122
RESET_ATTACK = (("attack_kind", 6), ("attack_phase", 3), ("attack_request", 6))   # (the store order)


def num(v):
    return T.num(v)


def u32(image, rva):
    return struct.unpack_from(">I", image, rva)[0]


def c_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def one(name):
    t = T.load(name)
    errs = T.validate(t)
    if errs:
        raise SystemExit("%s: %s" % (name, errs[0]))
    path = T.default_module(t)
    if not path:
        raise SystemExit("%s: the template's module is not in the checkout (%s)" % (name, t["module"]["path"]))
    with open(path, "rb") as f:
        image = T.unpack(f.read())
    sigs = {k: (rva, w, T.code_sig(image, rva, w)) for k, (rva, w) in EXTRA[name].items()}
    m, st = t["module"], t["states"]
    objs = t["objects"]
    for o, want in (("ctrl", 0x924), ("body", 0x58), ("jump_state", 0x88)):
        if num(objs[o]["at"]) != want:
            raise SystemExit("%s: object %s at %s, the engine's %#x" % (name, o, objs[o]["at"], want))
    hooks = {h["name"]: h for h in t["hooks"]}
    ss, cmd = hooks["script_states"], hooks["martial_query"]
    mo, vc = hooks["motions"], hooks["voice_cue"]
    if mo["entry_size"] != 8 or num(mo["player_copy"]) != 0x74:
        raise SystemExit("%s: the motion table is not 8-byte entries copied to entity+0x74" % name)
    free = T.free_motions(t)   # (the template's motions table "free": the one list the Mod Loader reads too)
    if any(not isinstance(i, int) for i in free) or len(free) > MAX_FREE or len(set(free)) != len(free):
        raise SystemExit("%s: free_motions: more than %d, or repeated" % (name, MAX_FREE))
    for i in free:
        if not 0 <= i < mo["count"] or u32(image, num(mo["rva"]) + 8 * i) != 0xFF:
            raise SystemExit("%s: free motion %d has an animation in the module's table" % (name, i))
    silent = vc["answers"]["silent"]
    if T.code_sig(image, num(silent["rva"]), silent["words"]) != num(silent["sig"]):
        raise SystemExit("%s: voice_cue's silent answer differs from its fingerprint" % name)
    if num(vc["vtable_rva"]) != num(m["vtable_rva"]) or             u32(image, num(m["vtable_rva"]) + 4 * vc["entry"]) != num(m["image_base"]) + num(vc["stock_rva"]):
        raise SystemExit("%s: voice_cue's vtable word is not its stock function" % name)
    so = st["slot_object"]
    if not set(so["states"]) <= set(st["slots"]) or len(st["slots"]) > 16:
        raise SystemExit("%s: the slot objects' states are not among its (at most 16) slots" % name)
    fields = []
    for fname, f in t["fields"].items():
        if "object" not in f:
            continue
        lo, hi = f.get("range", [0, 0])
        fields.append("    {%s, %d, %d, %d, %d, %r, %r, %r}" % (
            c_str(fname), OBJECTS[f["object"]], num(f["offset"]), TYPES[f["type"]], ACCESS[f["access"]], float(lo),
            float(hi), float(f.get("default", 0))))
    offs = []
    for g in t["native_off"]:
        kind, mask, at, frm, to = 0, 0, 0, 0, 0
        stops = g.get("also_stops", [])
        if "suppress_pressed" in g:
            kind, mask = 1, num(g["suppress_pressed"])
        elif "redirect_state" in g:
            kind, frm, to = 2, g["redirect_state"]["from"], g["redirect_state"]["to"]
        elif "clear_bits" in g:
            cb = g["clear_bits"]
            if cb["object"] != "ctrl" or cb["type"] != "u32":
                raise SystemExit("%s: native_off %s: clear_bits on %s %s" % (name, g["group"], cb["object"], cb["type"]))
            kind, mask, at = 3, num(cb["bits"]), num(cb["offset"])
        else:
            raise SystemExit("%s: native_off %s: an unknown kind" % (name, g["group"]))
        if len(stops) > 1:
            raise SystemExit("%s: native_off %s: more than one also_stops" % (name, g["group"]))
        offs.append("    {%s, %d, 0x%X, %d, %d, %d, %d, %d}" % (c_str(g["group"]), kind, mask, at, frm, to,
                                                              stops[0] if stops else 0, 1 if g.get("required") else 0))
    der = {k: f["derived"] for k, f in t["fields"].items() if "derived" in f and "in" in f["derived"]}
    g_in, c_in = der["grounded"]["in"], der["crouching"]["in"]
    if der["grounded"]["field"] != "air_mode" or der["crouching"]["field"] != "state" or len(g_in) > 4 or len(c_in) > 4:
        raise SystemExit("%s: grounded/crouching are not the shapes the engine reads" % name)
    mv = t["move"]
    for k in ("walk_speed", "jump_velocity", "gravity_scale"):
        if mv[k]["kind"] != "scale":
            raise SystemExit("%s: move.%s is not a scale" % (name, k))
    aj = mv["air_jumps_max"]
    slots = st["slots"]
    rows = [
        "  {%s, %s, 0x%X, %d," % (c_str(name), c_str(t["base"]), num(m["vtable_rva"]), m["vtable_entries"]),
        "   %d, {%s}," % (len(slots), ", ".join(str(s) for s in slots)),
        "   %d, {%s}, // slots made by the engine (no native object)" % (
            len(so["states"]), ", ".join(str(s) for s in so["states"])),
        "   0x%X, %d, 0x%X, // the slot vtable (words 3-4 copied), the slot object's size, the allocator word" % (
            num(ss["vtable_rva"]), so["size"], num(so["alloc_word_rva"])),
    ]
    for k in ("ctor", "tryhurt", "nofloor"):
        rva, w, sig = sigs[k]
        rows.append("   {0x%X, %d, 0x%016XULL}, // %s" % (rva, w, sig, k))
    f = cmd["function"]
    rows.append("   %d, {0x%X, %d, 0x%016XULL}, // martial_query: ctrl vtable entry, its stock function" % (
        cmd["entry"], num(f["rva"]), f["words"], num(f["sig"])))
    rows.append("   %d, %d, %d, %d, {%s}, %d, {%s}, // states: count, idle, fall, death, landing, hurt" % (
        st["count"], st["idle"], st["fall"], st["death"], ", ".join(str(s) for s in st["landing"][:2]),
        len(st["hurt"][:6]), ", ".join(str(s) for s in st["hurt"][:6])))
    rows.append("   %d, {%s}, %d, {%s}, // grounded (air_mode in), crouching (state in)" % (
        len(g_in), ", ".join(str(x) for x in g_in), len(c_in), ", ".join(str(x) for x in c_in)))
    rows.append("   %r, %r, %d, %d, %d, {%s}, {%s}, // move scales; air jumps: native, max, the air-jump state, "
                "take-offs, resets" % (
                    float(mv["walk_speed"]["range"][0]), float(mv["walk_speed"]["range"][1]), aj["native"],
                    aj["range"][1], aj["air_jump_state"], ", ".join(str(s) for s in aj["take_off_states"][:2]),
                    ", ".join(str(s) for s in aj["reset_states"][:2])))
    rows.append("   %d, kFields_%s, %d, kOff_%s," % (len(fields), name, len(offs), name))
    rows.append("   %d, %d, %s, // motions: count, free ids (named motions take them in order)" % (
        mo["count"], len(free), "kFreeMotions_%s" % name if free else "nullptr"))
    rows.append("   %d, 0x%X, {0x%X, %d, 0x%016XULL}, // voice_cue: ctrl vtable entry, stock rva, the silent answer" % (
        vc["entry"], num(vc["stock_rva"]), num(silent["rva"]), silent["words"], num(silent["sig"])))
    sm = sigs.get("startmotion")
    rows.append("   {0x%X, %d, 0x%016XULL}, // startmotion: an attack state's vt[5] (0: none)" % (sm if sm else (0, 0, 0)))
    sa = sigs.get("slotaccept")
    if sa and [struct.unpack_from(">I", image, sa[0] + 4 * k)[0] for k in range(2)] != [0x38600000, 0x4E800020]:
        raise SystemExit("%s: slotaccept 0x%X is not `li r3,0; blr`" % (name, sa[0]))
    rows.append("   {0x%X, %d, 0x%016XULL}, // slot_accept: the slot copy's accept answer (0: the donor's own)" % (
        sa if sa else (0, 0, 0)))
    sites = [num(x["lr"]) for x in t.get("base_id_sites", [])]   # (template.validate checked them: <= 16, exe code)
    rows.append("   %d, %d, {%s}, // base_id_sites: the module's id, answered at these exe return addresses" % (
        num(m["character_id"]), len(sites), ", ".join("0x%08X" % a for a in sites) or "0"))
    # (hurt_react: TryHurt's one setState call, ctrl vtable entry 86 at TryHurt+0x54, returns to TryHurt+0x58; the
    #  recompiled bctrl sets ctx.lr to the module's own address, so the thunk also matches recomp_base + that rva)
    th = sigs["tryhurt"][0]
    if [u32(image, th + o) for o in TRYHURT_CALL_WORDS] != list(TRYHURT_CALL_WORDS.values()):
        raise SystemExit("%s: TryHurt's setState call is not `lwz r11,344(r11); mtctr r11; bctrl` at +0x4C" % name)
    ra = u32(image, num(m["vtable_rva"]) + 4 * RESET_ATTACK_ENTRY) - num(m["image_base"])
    fa = [t["fields"].get(k, {}) for k, _ in RESET_ATTACK]
    if any(f.get("object") != "ctrl" or f.get("type") != "i32" for f in fa):
        raise SystemExit("%s: attack_kind / attack_phase / attack_request are not ctrl i32 fields" % name)
    reg = {6: 11, 3: 10}   # (li r11,6; li r10,3)
    want = [0x39600006, 0x39400003] + [0x90030000 | reg[v] << 21 | num(f["offset"]) for f, (_, v) in
                                       zip(fa, RESET_ATTACK)] + [0x4E800020]
    if not 0 <= ra < len(image) - 4 * len(want) or [u32(image, ra + 4 * k) for k in range(len(want))] != want:
        raise SystemExit("%s: ctrl vtable entry %d is not the attack reset over its attack fields" % (
            name, RESET_ATTACK_ENTRY))
    rows.append("   0x%08X}, // recomp_base: the module's image base (TryHurt's setState call returns to %s+0x%X)" % (
        num(m["image_base"]), "TryHurt", TRYHURT_RET))
    return name, fields, offs, rows, free


def render():
    out = ["// charhost_templates.h: generated by tools/hodproxy/gen_charhost.py from tools/charhost/templates/*.json and the",
           "// fingerprints it reads in each template's module (DO NOT EDIT; re-run the script after a template changes).",
           "#pragma once", "#include <cstdint>", "", "namespace charhost {", "",
           "static const uint32_t kDtAt = %d, kStatesAt = %d;   // (ctrl offsets every template's base class shares)" % (
               DT_AT, STATES_AT), ""]
    tmpl_rows = []
    for name in TEMPLATES:
        n, fields, offs, rows, free = one(name)
        if free:
            out.append("static const uint16_t kFreeMotions_%s[] = {%s};" % (n, ", ".join(str(i) for i in free)))
        out.append("static const Field kFields_%s[] = {" % n)
        out += [x + "," for x in fields]
        out.append("};")
        out.append("static const NativeOffGroup kOff_%s[] = {" % n)
        out += [x + "," for x in offs]
        out.append("};")
        tmpl_rows += rows
    out.append("static const Template kTemplates[] = {")
    out += tmpl_rows
    out.append("};")
    out.append("static const int kNumTemplates = %d;" % len(TEMPLATES))
    out += ["// The TU2 starts of a base player's state-object constructor and TryHurt in the modules the title update",
            "// patches (base_template accepts these or the template's own plain ones; gen_charhost.TU2)",
            "struct BaseTu2 {", "  int tmpl;   // kTemplates index", "  Sig ctor, tryhurt;", "};",
            "static const BaseTu2 kBaseTu2[] = {"]
    for name in TEMPLATES:
        if name in TU2:
            c, h = TU2[name]["ctor"], TU2[name]["tryhurt"]
            out.append("    {%d, {0x%X, %d, 0x%016XULL}, {0x%X, %d, 0x%016XULL}},   // %s" % (
                TEMPLATES.index(name), c[0], c[1], c[2], h[0], h[1], h[2], name))
    out.append("};")
    missing = sorted(set(TU2) - set(TEMPLATES))
    if missing:
        raise SystemExit("TU2 names no template: %s" % missing)
    out.append("static const int kNumBaseTu2 = %d;" % len(TU2))
    out += ["", "}  // namespace charhost", ""]
    return "\n".join(out)


def main(argv):
    text = render()
    if "--check" in argv:
        cur = open(OUT, encoding="utf-8").read() if os.path.isfile(OUT) else ""
        if cur != text:
            print("charhost_templates.h is out of date: run python -I tools/hodproxy/gen_charhost.py")
            return 1
        print("charhost_templates.h is up to date")
        return 0
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("wrote %s (%d templates)" % (OUT, len(TEMPLATES)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
