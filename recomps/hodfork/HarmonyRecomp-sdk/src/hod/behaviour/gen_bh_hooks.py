"""Write the behaviour host's source hooks (bh_hooks_gen.inc) from the proxy's feature table (fork phase F5).

The hub (proxy/hodproxy/hub.h, built with HOD_FORK_HOST) runs each feature's ordered chain on a game function. In the
proxy it gets there by an entry jump; here every game function a fork feature may hook gets a source hook at build
time: a strong definition of the generated sub_<address> (REX_HOOK_RAW) that runs the game's own __imp__sub_<address>
until boot arms its slot, then the chain (hub::fork_run). This script reads features.h's kSpecs (the synced copy in
proxy/hodproxy) and writes one hook per distinct address of the features OpenHoD runs (FEATURES), plus the host's own
stage hooks (bh_host.cpp kStageSpecs: STAGE), minus addresses another part of OpenHoD already defines (OWNED); a ported function (PORTED) keeps its hook, which
runs the port.

  python gen_bh_hooks.py          write bh_hooks_gen.inc
  python gen_bh_hooks.py --check  exit 1 when it is stale (scripts/build.py and tests/run_tests.cmd run this)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FEATURES_H = HERE / "proxy" / "hodproxy" / "features.h"
OUT = HERE / "bh_hooks_gen.inc"

# The proxy features OpenHoD runs from F5: the behaviour engine and the engine kinds. Not here: wide-maps (module
# functions: late hooks), roster (F6), chapters / collision-guard / oneway-walls (F4 rows of their own), card-icon and
# nathan-dss (retired), the dev rows (census, netprobe, hitcensus, hubtest*).
# boss-rules, enemy-paths and gimmick-tags are not hub chains here: OpenHoD answers them in the game's own code
# (src/hod/levelrules, LEVEL_EDITOR_FORK_SOURCE.md §2c), and bh_host.cpp leaves their rows out of the hub's table.
FEATURES = ["behaviour", "menu-icons"]
# The stage task's enter, leave and update (the proxy hooks them through the dispatcher: hodproxy.cpp h_stage_*), and the
# stage start that picks the chapter (bh_stagestart.h)
STAGE = [0x82479490, 0x82479568, 0x82479620, 0x82593438]
# Game functions another part of OpenHoD defines already: the feature's rows there are left out (logged by boot)
OWNED = {
    0x822ABC00: "bosscopy_game.cpp (menace-rects: Menace copies' rects, F4)",
}

# Game functions OpenHoD ports in source that a feature also hooks: the source hook keeps the name and runs the port
# (not the generated __imp__) as the game's own function, before boot arms the slot and as the chain's original.
PORTED = {
    0x82246DF0: ("openhod_port_sub_82246DF0", "grab/grab_ports.cpp: an enemy's hit, refused when a throw must not make it"),
    0x82250B78: ("openhod_port_sub_82250B78", "ports/standin_make.cpp: a DLC enemy's stand-in, a script enemy's own object"),
    0x82247990: ("openhod_port_sub_82247990", "bestiary_ports.cpp: the kill handler counting by UUID"),
    # chapters_gen.cpp (make_ports.py HUB_HOOKED): the save's extension area
    0x8259CC08: ("openhod_port_sub_8259CC08", "chapters_gen.cpp: the save write with the extension area"),
    0x8259CF98: ("openhod_port_sub_8259CF98", "chapters_gen.cpp: the save load with the extension area"),
    0x82593438: ("openhod_port_sub_82593438", "chapters_gen.cpp: the stage start, the chapter's BGM keys"),
    0x823C31D8: ("HodCellRead_Game", "collision.cpp: the cell read, the engine kind collision_shapes"),
    0x823AEBF8: ("openhod_port_sub_823AEBF8", "levelrules_ports.cpp: the warp mirror's draw, a tagged mirror hidden"),
    0x823C4C40: ("openhod_port_sub_823C4C40", "grab/grab_ports.cpp: the shape registration, a held enemy hurts nobody"),
    0x823C5098: ("openhod_port_sub_823C5098", "ports/solids.cpp: the touch query, without the game's heap"),
    0x8245BFA8: ("openhod_port_sub_8245BFA8", "chars_game.cpp: the character table as a roster"),
    0x823EAC40: ("openhod_port_sub_823EAC40", "chars/sets_game.cpp: the equipment row build, the skill sets' title"),
    0x823EC8C8: ("openhod_port_sub_823EC8C8", "items/martial_game.cpp: the Martial Arts page's update, 5 rows over the list"),
    0x823DC320: ("openhod_port_sub_823DC320", "chars/selvoice_game.cpp: the select voice, a mod character's too"),
    0x82411980: ("openhod_port_sub_82411980", "char_select.cpp: Character Select's update, rows by UUID"),
    0x82412880: ("openhod_port_sub_82412880", "char_select.cpp: Character Select's draw, rows by UUID"),
    0x8244CA98: ("openhod_port_sub_8244CA98", "items/castas.cpp: a cast, the other shot a copy's cast makes"),
    0x82487EF8: ("openhod_port_sub_82487EF8", "items/shots_game.cpp: the shot factory, a copied skill's shot as its original's"),
    0x8248D998: ("openhod_port_sub_8248D998", "items/shots_game.cpp: a shot library's preload, a mod's shot without one"),
    0x825B3890: ("openhod_port_sub_825B3890", "textkeys_game.cpp: the text lookup, mod text by name + ids with no string"),
    # chars_wide_gen.cpp (chars/wide_sites.py HOOKED): the current character wide, its rows by RowEA (its mid-asm
    # hook stage_enter is in the copy, as in the generated code)
    0x82479490: ("openhod_wide_sub_82479490", "chars_wide_gen.cpp: the stage task enter, the current character wide"),
}

# Game functions OpenHoD ports in source with the item-id sweep (src/hod/items/items_ported.txt, written by
# gen_items_walks.py): the port is openhod_items_sub_<address>, run by such a hook as the game's own function.
PORTED_FILE = HERE.parent / "items" / "items_ported.txt"


def items_ported() -> set[int]:
    if not PORTED_FILE.exists():
        return set()
    out = set()
    for line in PORTED_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("sub_"):
            out.add(int(line[4:], 16))
    return out


ROW = re.compile(r'\{"([a-z0-9-]+)",\s*0x([0-9A-Fa-f]{8})\b')


def addresses() -> list[int]:
    text = FEATURES_H.read_text(encoding="utf-8")
    start = text.index("static const hub::Spec kSpecs[] = {")
    end = text.index("\n};", start)
    seen = set()
    for m in ROW.finditer(text, start, end):
        if m.group(1) in FEATURES:
            seen.add(int(m.group(2), 16))
    seen.update(STAGE)
    return sorted(a for a in seen if a not in OWNED)


def original(a: int) -> str:
    """The game's own function the hook runs: the port when OpenHoD ports it, else the generated __imp__."""
    items = items_ported()
    if a in PORTED and a in items:
        raise SystemExit(f"gen_bh_hooks: sub_{a:08X} is ported twice ({PORTED[a][1]}; items_ported.txt)")
    if a in PORTED:
        return PORTED[a][0]
    return f"openhod_items_sub_{a:08X}" if a in items else f"__imp__sub_{a:08X}"


def render(addrs: list[int]) -> str:
    out = [
        "// Generated by gen_bh_hooks.py from proxy/hodproxy/features.h's kSpecs: do not edit.",
        f"// {len(addrs)} source hooks: the game functions of {', '.join(FEATURES)} and the stage task's four,",
        "// minus " + "; ".join(f"sub_{a:08X} ({w})" for a, w in sorted(OWNED.items())) + ".",
        "// Ported in source (the hook runs the port as the game's own function): "
        + "; ".join(f"sub_{a:08X} -> {n} ({w})" for a, (n, w) in sorted(PORTED.items())) + ".",
        "// Included once, by bh_host.cpp, after hub.h.",
        "",
    ]
    for a in addrs:
        h = f"{a:08X}"
        own = original(a)
        out += [
            f"REX_EXTERN({own});",
            f"static std::atomic<int> g_bh_slot_{h}{{-1}};",
            f"REX_HOOK_RAW(sub_{h}) {{",
            f"  const int k = g_bh_slot_{h}.load(std::memory_order_acquire);",
            f"  if (k < 0) return {own}(ctx, base);",
            "  hub::fork_run(k, &ctx, base);",
            "}",
        ]
    out += ["", "static const hub::ForkHook kBhForkHooks[] = {"]
    out += [f"    {{0x{a:08X}u, reinterpret_cast<hub::Fn>(&{original(a)}), &g_bh_slot_{a:08X}}}," for a in addrs]
    out += ["};", ""]
    return "\n".join(out)


def main() -> int:
    text = render(addresses())
    if "--check" in sys.argv[1:]:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("gen_bh_hooks: bh_hooks_gen.inc is stale: run src/hod/behaviour/gen_bh_hooks.py", file=sys.stderr)
            return 1
        print("gen_bh_hooks: bh_hooks_gen.inc is current")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"gen_bh_hooks: {text.count('REX_HOOK_RAW')} source hooks written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
