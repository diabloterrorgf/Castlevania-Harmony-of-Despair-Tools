"""Is this checkout's generated tree (generated/, made by scripts/build.py's codegen) current for its codegen configs?

run_tests.cmd checks the test copies of generated functions (gen_extract.py, make_ports.py, the copy-port and items
generators' --check) against generated/default. Those checks only mean something when that tree was made from this
checkout's configs: a worktree that pulled or merged config changes (harmonyrecomp_*.toml, the SDK pin, the title
update) but has not run codegen since still holds the old tree, and every check then blames correct committed copies
(2026-12-14: the HarmonyRecomp-sdk worktree's tree kept the removed HarmonyFrameStep mid-asm calls, so
gen/fs_amalaric.inc "differed" and run_tests stopped there; B-fork-gen-tree-stale).

build.py writes the hash of everything codegen depends on besides the game binary (codegen_inputs_hash) into
generated/.harmonyrecomp-codegen after each codegen run. This compares it with the hash of the checkout as it is now.

usage: gen_tree_state.py [REPO]   (REPO: the fork checkout, default the one this file is in)
exit 0: current, or no stamp to tell (a tree made without build.py: the checks run as before)
exit 10: stale (the generated-tree checks are skipped; rerun scripts/build.py, or --codegen-only)
other: error
"""
import importlib.util
import os
import sys

STALE = 10


def main(argv):
    repo = os.path.abspath(argv[0] if argv else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
    sys.dont_write_bytecode = True  # a check: leave the checkout's scripts/__pycache__ alone
    spec = importlib.util.spec_from_file_location('hr_build', os.path.join(repo, 'scripts', 'build.py'))
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)  # only definitions and path constants at import
    stamp = build.CODEGEN_STAMP
    if not stamp.exists():
        print('gen_tree_state: no %s (tree not made by build.py): checking it as it is' % stamp.name)
        return 0
    made = stamp.read_text().strip()
    now = build.codegen_inputs_hash()
    if made == now:
        print('gen_tree_state: generated tree current (%s)' % now)
        return 0
    print('gen_tree_state: WARNING generated tree is STALE (made from codegen inputs %s, the checkout is now %s):'
          % (made, now))
    print('gen_tree_state: SKIPPING the checks against generated/; rerun scripts\\build.py (or --codegen-only) to run them')
    return STALE


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
