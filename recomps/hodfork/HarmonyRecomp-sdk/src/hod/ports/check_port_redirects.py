"""A whole-function port (REX_HOOK_RAW) replaces the generated function, so codegen-time changes inside it no
longer apply: a [[call_redirect]] whose `function` is a ported function, and a [[midasm_hook]] whose address lies in
one. This check fails when that happens and the port does not do it itself.

  py -3 -I src\\hod\\ports\\check_port_redirects.py [GENERATED_DIR] [--no-generated-ok]

- call_redirect: the port's source must name the redirect's `target` and must not call the `callee` directly
  (`sub_X(ctx`). (Frame pacing, 2026-12-13: the collision redirects of the Amalaric Sniper and the Dead Warrior were
  lost this way.)
- midasm_hook: always an error (a ported function has no mid-asm hooks: put the hook's logic in the port). Needs a
  generated tree (GENERATED_DIR, default generated/default) to find which function holds the address; without one
  the check fails unless --no-generated-ok.
- WRAPPERS: ports that run the whole generated body (`__imp__sub_X(`) on every path keep its redirects and mid-asm
  hooks: listed by hand (a port that reimplements any path must not be listed), and the source must still call it.
- OWN_HOOKS: a wrapper with one path past the generated body that does its mid-asm hooks' work there itself: listed by
  hand with each hook and the call that does it; the source must hold those calls and __imp__sub_X. Any other hook in
  that function is still an error.
- The target check is per source file, not per function: a file with several ports could hide one port's missing
  redirect behind another's call (none today).
"""
import bisect
import glob
import os
import re
import sys

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
# The codegen configs: the manifest's `includes`, followed recursively. The manifest is written by scripts/build.py
# (git-ignored); without it, start from the title update config it includes.
MANIFEST = "harmonyrecomp_manifest.toml"
FALLBACK = "harmonyrecomp_config_tu2.toml"
# Port macros: REX_HOOK_RAW itself and the files' wrappers (PORT_FUNC, HUB_PORT_FUNC, COPY_PORT, ...). A wrapper with
# the address baked in (bestiary_ports.cpp: #define KILL_PORT_FUNC PORT_FUNC(sub_82247990)) is counted from its
# #define line. HUB_PORT_FUNC (make_ports.py HUB_HOOKED) is a port another source hook runs as openhod_port_sub_X; that
# hook (the behaviour hub's, direct play's stage task entry) runs the port and is not one itself: a file that names
# openhod_port_sub_X is not counted as a port of X. (CAI_PORT_FUNC, framestep.h: a think port that base clones' AI
# hooks too; the port replaces the function all the same)
HOOK = re.compile(r"\b(?:REX_HOOK_RAW|PORT_FUNC|HUB_PORT_FUNC|COPY_PORT|CAI_PORT_FUNC)\(sub_([0-9A-Fa-f]{8})\)")


def ported():
    """{function address: [source files that hook it]} over src/."""
    out = {}
    for path in glob.glob(os.path.join(REPO, "src", "**", "*.cpp"), recursive=True):
        if os.sep + "tests" + os.sep in path:
            continue
        text = open(path, encoding="utf-8", errors="replace").read()
        for m in HOOK.finditer(text):
            line = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
            if re.match(r"\s*#\s*define\s+(?:REX_HOOK_RAW|PORT_FUNC|HUB_PORT_FUNC|COPY_PORT|CAI_PORT_FUNC)\b", line):
                continue  # the macro's own definition, not a port
            if "openhod_port_sub_" + m.group(1).upper() in text:
                continue  # a hook that runs the port (HUB_PORT_FUNC), not the port
            if path in out.get(int(m.group(1), 16), []):
                continue
            out.setdefault(int(m.group(1), 16), []).append(path)
    return out


def entries():
    """(file, kind, dict of key = value) for every [[call_redirect]] / [[midasm_hook]] in the configs."""
    seen = set()
    todo = [MANIFEST if os.path.exists(os.path.join(REPO, MANIFEST)) else FALLBACK]
    while todo:
        name = todo.pop(0)
        if name in seen:
            continue
        seen.add(name)
        path = os.path.join(REPO, name)
        if not os.path.exists(path):
            continue
        text = open(path, encoding="utf-8").read()
        inc = re.search(r"^includes\s*=\s*\[([^\]]*)\]", text, re.M)
        if inc:
            todo += re.findall(r'"([^"]+)"', inc.group(1))
        for block in re.split(r"\n(?=\[\[)", text):
            m = re.match(r"\s*\[\[(call_redirect|midasm_hook)\]\]", block)
            if not m:
                continue
            kv = dict(re.findall(r"^(\w+)\s*=\s*\"?([^\"\n]*)\"?\s*$", block, re.M))
            yield name, m.group(1), kv


def function_starts(gen_dir):
    starts = []
    for path in glob.glob(os.path.join(gen_dir, "harmonyrecomp_recomp.*.cpp")):
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("DEFINE_REX_FUNC(sub_"):
                    starts.append(int(line[20:28], 16))
    starts.sort()
    return starts


def port_text(src, seen=None):
    """A port's source with the copy-port bodies it #includes (gen_copyport.py's .inc files): what it compiles."""
    seen = seen if seen is not None else set()
    src = os.path.normpath(src)
    if src in seen or not os.path.isfile(src):
        return ""
    seen.add(src)
    text = open(src, encoding="utf-8", errors="replace").read()
    for inc in re.findall(r'^\s*#\s*include\s+"([^"]+\.inc)"', text, re.M):
        text += "\n" + port_text(os.path.join(os.path.dirname(src), inc), seen)
    return text


# {function: why}: whole-body wrappers (see the docstring)
WRAPPERS = {
    0x8224CA78: "clones_game.cpp: the whole stock make of a spawner's member, then the clones' record (standin_created)",
    0x825BEAE8: "entitytable.cpp: the take's rows appended under the lock, then the whole stock take (entity_alloc)",
    0x825BE380: "entitytable.cpp: a row given back is counted, then the whole stock give-back (entity_free)",
    0x825BF680: "levelrules_ports.cpp: the whole stock update pass, then admit::Updated (object_first_update_pre/_post)",
    0x825BF818: "heldview.cpp: the picture's scroll for a held player, then the whole stock handler (a counter down and up)",
    0x82243EA8: "levelrules_ports.cpp: the path's velocity in +128, the whole stock collision, then the enemy's own back",
    0x82441518: "bossorders_game.cpp: a boss order's payload copied with its sender's tail, then the whole stock send, on every path",
}

# {function: {mid-asm hook: the call that does its work on the path past the body}} (see the docstring)
OWN_HOOKS = {
    # bossorders_game.cpp: an order that names its boss skips the game's list of receivers; all others run the whole body
    0x82613B68: {"HodHook_net_dispatch": "nettap::OfferOrder", "HodHook_boss_cmd_pre": "bo::HandOver",
                 "HodHook_boss_cmd_post": "bo::HandOver"},
}


def wraps(src, func):
    """A listed whole-body wrapper whose source calls __imp__sub_X: it keeps the body's redirects and hooks."""
    return func in WRAPPERS and re.search(r"__imp__sub_%08X\s*\(" % func, port_text(src), re.I) is not None


def does_itself(src, func, hook):
    """A listed wrapper that calls __imp__sub_X and, on its other path, what does this hook's work."""
    call = OWN_HOOKS.get(func, {}).get(hook)
    text = port_text(src) if call else ""
    return bool(call) and call + "(" in text and re.search(r"__imp__sub_%08X\s*\(" % func, text, re.I) is not None


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    gen_dir = args[0] if args else os.path.join(REPO, "generated", "default")
    hooks = ported()
    starts = function_starts(gen_dir) if os.path.isdir(gen_dir) else []
    errors = []
    found = list(entries())
    if not any(kind == "call_redirect" for _, kind, _ in found):
        errors.append("no [[call_redirect]] entries read from %s or %s: the check would prove nothing" % (MANIFEST, FALLBACK))
    for cfg, kind, kv in found:
        if kind == "call_redirect":
            func = int(kv.get("function", "0"), 16)
            if func not in hooks:
                continue
            target, callee = kv.get("target", ""), int(kv.get("callee", "0"), 16)
            for src in hooks[func]:
                if wraps(src, func):
                    continue
                text = port_text(src)
                rel = os.path.relpath(src, REPO)
                if not re.search(r"\b%s\s*\(" % re.escape(target), text):
                    errors.append("%s: sub_%08X is ported but does not call %s (%s redirects its calls of sub_%08X)"
                                  % (rel, func, target, cfg, callee))
                if re.search(r"(?:\b|__imp__)sub_%08X\s*\(\s*\w+\s*,\s*\w+\s*\)" % callee, text, re.I):
                    errors.append("%s: calls sub_%08X directly inside ported sub_%08X; %s redirects it to %s"
                                  % (rel, callee, func, cfg, target))
        elif kind == "midasm_hook" and starts:
            addr = int(kv.get("address", "0"), 16)
            i = bisect.bisect_right(starts, addr) - 1
            name = kv.get("name", "")
            # (a copy-port keeps the generated body, mid-asm hook calls included: the hook still runs there)
            kept = i >= 0 and all((name and re.search(r"\b%s\s*\(" % re.escape(name), port_text(p))) or wraps(p, starts[i])
                                  or does_itself(p, starts[i], name)
                                  for p in hooks.get(starts[i], []))
            if i >= 0 and starts[i] in hooks and not kept:
                errors.append("%s: mid-asm hook %s at 0x%08X lies in ported sub_%08X (%s): it no longer runs"
                              % (cfg, kv.get("name", "?"), addr, starts[i],
                                 ", ".join(os.path.relpath(p, REPO) for p in hooks[starts[i]])))
    if not starts and "--no-generated-ok" not in sys.argv:
        errors.append("no generated tree at %s: the mid-asm part cannot run (pass --no-generated-ok to skip it)" % gen_dir)
    for e in errors:
        print("FAIL:", e)
    print("%s: port redirects (%d ported functions%s)" % ("FAIL" if errors else "PASS", len(hooks),
                                                          "" if starts else "; mid-asm part skipped: no generated tree"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
