"""Write the base clones' AI table and source hooks (clonesai_gen.inc; RECOMP_FORK_PLAN.md §9g, phase P2).

Base clones with settings of their own (hodmods\\baseclones.txt: an AI program, own sprites, gravity, sounds) run the
HoD proxy's own think and first-update bodies (proxy/hodproxy/bcx.h). The proxy gets there through copied vtables whose
+112 / +8 slots are thunks; OpenHoD keeps every object's own vtable and overrides each base class's own think (vt+112)
and first update (vt+8) in source: a strong sub_<address> (REX_HOOK_RAW) per distinct function of the 43 non-boss
classes, which runs the game's own __imp__sub_<address> unless r3 is a copy with settings of the class whose slot that
function is (bh_clonesai.h cai_wrap). The bosses are data only (their copies' room values are bosscopy_game.cpp's;
x1dr00's think is a stub many classes share): in the table, never hooked.

The table is the HoD proxy's kBaseClasses (tools/hodproxy/hodproxy.cpp: name, factory, vtable, think = vtable +112,
first update = vtable +8, title update 2), the order of clones.cpp kBaseClasses (test_f5ai checks both).

  python gen_clonesai.py          write clonesai_gen.inc
  python gen_clonesai.py --check  exit 1 when it is stale or an address is defined elsewhere (run_tests.cmd runs this)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "clonesai_gen.inc"
SRC = HERE.parent.parent   # (src/: every other strong definition of a game function lives there)

# name, factory, vtable, think (vt+112), first update (vt+8), boss (data only: no hooks)
CLASSES = [
    ("evil", 0x822DCE98, 0x821E3408, 0x822DD1A0, 0x82347750, 0),
    ("majo", 0x822E7DA0, 0x821E38A0, 0x822E7FD0, 0x82347750, 0),
    ("fu_sg", 0x822E2498, 0x821E35A8, 0x822E2838, 0x82347750, 0),
    ("spec00", 0x822E6188, 0x821E37B0, 0x822E6720, 0x822E61D8, 0),
    ("disk00", 0x822DAB78, 0x821E3338, 0x822DAE38, 0x82347750, 0),
    ("snip0", 0x822E3CD8, 0x821E36F0, 0x822E3FB8, 0x822E3D28, 0),
    ("fm68", 0x822DF310, 0x821E34F8, 0x822DF750, 0x822DF360, 0),
    ("ya_skl", 0x8236CD68, 0x821E54F8, 0x8236D278, 0x8236CDB8, 0),
    ("zombi", 0x8236E708, 0x821E55F0, 0x8236E9E0, 0x8236E758, 0),
    ("axe_am", 0x822F2820, 0x821E3B00, 0x822F32D8, 0x822E3D28, 0),
    ("halfh", 0x82323670, 0x821E42E8, 0x82323778, 0x823236C0, 0),
    ("nirus", 0x8233E130, 0x821E4A08, 0x8233E558, 0x8233E180, 0),
    ("sf_bor", 0x82352698, 0x821E4F28, 0x82352AE8, 0x82347750, 0),
    ("minoHD", 0x82336E78, 0x821E4800, 0x82337A00, 0x82336F00, 0),
    ("matan0", 0x8232E730, 0x821E45C8, 0x8232ED70, 0x8232E780, 0),
    ("succ", 0x823559B0, 0x821E5090, 0x82356AE0, 0x82355A00, 0),
    ("grasha", 0x82320448, 0x821E4238, 0x82320D70, 0x82320498, 0),
    ("sf_une", 0x82354A40, 0x821E4FE0, 0x82354E58, 0x82354B00, 0),
    ("imp", 0x8232A068, 0x821E4500, 0x8232B1C0, 0x8232A0B8, 0),
    ("pros", 0x82342E08, 0x821E4BE0, 0x82343830, 0x82342E78, 0),
    ("maze", 0x82331300, 0x821E4698, 0x82332338, 0x823313E0, 0),
    ("cyupa", 0x822FD410, 0x821E3CA8, 0x822FE178, 0x822FD460, 0),
    ("sakyu", 0x823476A0, 0x821E4CF0, 0x82348210, 0x82347750, 0),
    ("YA_SK7", 0x822EA428, 0x821E3998, 0x822EA9C0, 0x822EA478, 0),
    ("ent", 0x8230A690, 0x821E3ED8, 0x8230AA28, 0x8230A6E0, 0),
    ("final", 0x8230E6E0, 0x821E3FB0, 0x8230EE50, 0x8230E730, 0),
    ("dula00", 0x82301470, 0x821E3DC0, 0x823023F8, 0x823014C0, 0),
    ("syoku", 0x8235A028, 0x821E5158, 0x8235AB50, 0x8235A078, 0),
    ("frank", 0x82314D60, 0x821E40A8, 0x82316600, 0x82314EC0, 0),
    ("frdm", 0x8231C198, 0x821E4188, 0x8231CCE0, 0x8231C1E8, 0),
    ("thdm", 0x8235ED38, 0x821E5238, 0x8235F9F0, 0x8235ED88, 0),
    ("sedm", 0x8234D340, 0x821E4E30, 0x8234E1B0, 0x8234D390, 0),
    ("boosk", 0x822F7070, 0x821E3BD0, 0x822F7968, 0x822F70C0, 0),
    ("oferia", 0x823402A8, 0x821E4AE0, 0x82340EC8, 0x823402F8, 0),
    ("wdrag", 0x82368228, 0x821E5418, 0x82368B60, 0x82368428, 0),
    ("amala", 0x822ED1F8, 0x821E3A48, 0x822EE1F8, 0x822ED248, 0),
    ("armc02", 0x822C7F90, 0x821E2D68, 0x822C85C0, 0x82240B88, 0),
    ("eye", 0x822CBEB8, 0x821E2F20, 0x822CC4A8, 0x822CBF08, 0),
    ("fu_he", 0x822CF958, 0x821E2FF8, 0x822CFF10, 0x822CF9A8, 0),
    ("harpy", 0x822D2AF0, 0x821E30E0, 0x822D3590, 0x82347750, 0),
    ("buer", 0x822C9678, 0x821E2E70, 0x822C9C58, 0x822C96C8, 0),
    ("troop", 0x82363FE0, 0x821E5368, 0x823643D8, 0x82364030, 0),
    ("mimi00", 0x823358C0, 0x821E4748, 0x82335AB0, 0x82347750, 0),
    ("fafni", 0x8228ECD8, 0x821E2658, 0x8228FE90, 0x8228ED28, 1),
    ("puppet", 0x822ACCC0, 0x821E29E0, 0x822ADEE8, 0x822ACD10, 1),
    ("last", 0x8229DD60, 0x821E2748, 0x8229F598, 0x8229DF28, 1),
    ("brau", 0x82268C30, 0x821E1F38, 0x8226A990, 0x82268C80, 1),
    ("death", 0x822BA248, 0x821E2C68, 0x822BA9A0, 0x822BA298, 1),
    ("asyu", 0x8225FAB0, 0x821E1CD8, 0x82260CC8, 0x8225FD98, 1),
    ("x1dr00", 0x8225D2B0, 0x821E1AE8, 0x825F4170, 0x8225D300, 1),
]


def hooks() -> list[tuple[int, int, list[str]]]:
    """(address, role 0 think / 1 first update, the classes whose slot it is), sorted by address; the non-boss classes."""
    by: dict[tuple[int, int], list[str]] = {}
    for name, _f, _v, think, vt8, boss in CLASSES:
        if boss:
            continue
        by.setdefault((think, 0), []).append(name)
        by.setdefault((vt8, 1), []).append(name)
    roles: dict[int, set[int]] = {}
    for (a, r) in by:
        roles.setdefault(a, set()).add(r)
    both = [a for a, r in roles.items() if len(r) > 1]
    if both:   # (one function as one class's think and another's first update: never; the wrapper takes one role)
        raise SystemExit("gen_clonesai: a function is both a think and a first update: "
                         + ", ".join(f"{a:08X}" for a in both))
    return sorted(((a, r, names) for (a, r), names in by.items()), key=lambda t: t[0])


def elsewhere(addrs: set[int]) -> list[str]:
    """Strong definitions of these functions anywhere else in src/ (a second one is a link error): REX_HOOK_RAW and
    the other macros that define a sub_<address>, the behaviour hooks, the ports."""
    found = []
    pat = re.compile(r"\b(?:REX_HOOK_RAW|COPY_PORT|PORT_FUNC|HUB_PORT_FUNC|REX_STUB)\s*\(\s*sub_([0-9A-Fa-f]{8})"
                     r"|HOD_BOSSCOPY_\w+\(\s*([0-9A-Fa-f]{8})|REX_EXTERN\(\s*__imp__sub_([0-9A-Fa-f]{8})"
                     r"|^sub_([0-9A-Fa-f]{8})\s*$", re.M)   # (the last: items_ported.txt's ported functions)
    for p in SRC.rglob("*"):
        if p.suffix not in (".cpp", ".h", ".inc", ".txt") or not p.is_file() or p == OUT:
            continue
        parts = p.relative_to(SRC).parts
        if "proxy" in parts or "tests" in parts or p.name == "bh_host.cpp":   # (bh_host.cpp includes OUT)
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in pat.finditer(text):
            a = int(next(g for g in m.groups() if g), 16)
            if a in addrs:
                found.append(f"{p.relative_to(SRC)}: {m.group(0).strip()}")
    return found


def ported() -> dict[int, str]:
    """{address: file} of the think ports that name themselves for these hooks (CAI_PORT_FUNC, ports/framestep.h): the
    game build names such a port openhod_fs_sub_<address>, and its hook runs it as the game's own function."""
    out = {}
    pat = re.compile(r"^\s*CAI_PORT_FUNC\(\s*sub_([0-9A-Fa-f]{8})\s*\)", re.M)
    for p in (SRC / "hod" / "ports").glob("*.cpp"):
        for m in pat.finditer(p.read_text(encoding="utf-8", errors="ignore")):
            out[int(m.group(1), 16)] = p.name
    return out


def render() -> str:
    hs = hooks()
    port = ported()
    stray = sorted(set(port) - {a for a, _r, _n in hs})
    if stray:   # (a port nothing would call: its function stays the generated one)
        raise SystemExit("gen_clonesai: CAI_PORT_FUNC on a function no clone hook has: "
                         + ", ".join(f"{a:08X} ({port[a]})" for a in stray))
    out = [
        "// Generated by src/hod/behaviour/gen_clonesai.py. Do not edit: edit its CLASSES and run it again.",
        "// Base clones' own AI in source (RECOMP_FORK_PLAN.md §9g): the classes (HOD_CAI_CLASS: name, factory, vtable,",
        "// think vt+112, first update vt+8, boss) and one source hook per distinct think / first-update function of the",
        f"// {sum(1 for c in CLASSES if not c[5])} non-boss classes (HOD_CAI_HOOK: address, role 0 think / 1 first update).",
        f"// {len(hs)} hooks; HOD_CAI_HOOK_PORT: the game's own function is a port in source (openhod_fs_sub_<address>,",
        "// CAI_PORT_FUNC in src/hod/ports), which the hook runs in place of the generated __imp__.",
        "#ifdef HOD_CAI_CLASS",
    ]
    for name, f, v, t, e, boss in CLASSES:
        out.append(f'HOD_CAI_CLASS("{name}", 0x{f:08X}, 0x{v:08X}, 0x{t:08X}, 0x{e:08X}, {boss})')
    out.append("#endif")
    out.append("#ifdef HOD_CAI_HOOK")
    for a, r, names in hs:
        what = f"{'think' if r == 0 else 'first update'}: {' '.join(names)}"
        if a in port:
            out.append(f"HOD_CAI_HOOK_PORT({a:08X}, {r})   // {what} (port: {port[a]})")
        else:
            out.append(f"HOD_CAI_HOOK({a:08X}, {r})   // {what}")
    out.append("#endif")
    return "\n".join(out) + "\n"


def main() -> int:
    text = render()
    addrs = {a for a, _r, _n in hooks()}
    dup = elsewhere(addrs)
    if dup:
        print("gen_clonesai: these functions are defined elsewhere in src/ already:\n  " + "\n  ".join(dup),
              file=sys.stderr)
        return 1
    if "--check" in sys.argv[1:]:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("gen_clonesai: clonesai_gen.inc is stale: run python src/hod/behaviour/gen_clonesai.py",
                  file=sys.stderr)
            return 1
        print(f"gen_clonesai: {len(addrs)} hooks current")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"gen_clonesai: {len(addrs)} hooks written to {OUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
