#!/usr/bin/env python3
"""Round-trip test of src/hod/gen_hooks.py (RECOMP_FORK_PLAN.md §9 F2).

The generated codegen config and C++ table are read back and must give exactly the hooks of hooks.toml (the real
file and a sample with every option); each malformed declaration must be refused with a message.
usage: python src/hod/tests/test_gen_hooks.py
"""
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gen_hooks as g  # noqa: E402

failures = 0


def check(cond, what):
    global failures
    if not cond:
        failures += 1
        print("FAIL", what)


SAMPLE = """
[[hook]]
name = "plain"
address = 0x82400000
event = "test.plain"
owner = "test"
registers = []

[[hook]]
name = "skip_me"
address = 0x82400010
event = "test.skip.pre"
owner = "test"
registers = ["r3", "r4", "f1"]
skippable = true
note = "a skippable \\"entry\\" hook"

[[hook]]
name = "after_one"
address = 0x82400020
event = "test.after"
owner = "test"
registers = ["r31"]
after_instruction = true
"""


def read_back_toml(text):
    """The midasm entries of a generated config, as hook dicts (the fields a hook can set)."""
    out = []
    for e in tomllib.loads(text).get("midasm_hook", []):
        check(set(e) <= {"address", "name", "registers", "return_on_true", "after_instruction"},
              "unexpected midasm fields %s" % sorted(e))
        check(e["name"].startswith("HodHook_"), "midasm name %s" % e["name"])
        out.append({"name": e["name"][len("HodHook_"):], "address": e["address"], "registers": e["registers"],
                    "skippable": e.get("return_on_true", False), "after_instruction": e.get("after_instruction", False)})
    return out


ROW = re.compile(r'^\s+\{"([a-z0-9_]+)", 0x([0-9A-F]{8}), "([^"]*)", "([^"]*)", (\d+), \{([^}]*)\}, (true|false), '
                 r'(true|false)\},$', re.M)


def read_back_h(text):
    out = []
    for m in ROW.finditer(text):
        regs = [r.strip().strip('"') for r in m.group(6).split(",") if r.strip()]
        check(int(m.group(5)) == len(regs), "reg_count of %s" % m.group(1))
        out.append({"name": m.group(1), "address": int(m.group(2), 16), "event": m.group(3), "owner": m.group(4),
                    "registers": regs, "skippable": m.group(7) == "true", "after_instruction": m.group(8) == "true"})
    count = re.search(r"kHookCount = (\d+);", text)
    check(count and int(count.group(1)) == len(out), "kHookCount matches the rows")
    return out


def round_trip(text, label):
    hooks = g.load(text, g.upstream_addresses())
    keys = ("name", "address", "registers", "skippable", "after_instruction")
    back = read_back_toml(g.render_toml(hooks))
    check([{k: h[k] for k in keys} for h in hooks] == back, "%s: codegen config round trip" % label)
    back_h = read_back_h(g.render_h(hooks))
    keys_h = keys + ("event", "owner")
    check([{k: h[k] for k in keys_h} for h in hooks] == back_h, "%s: C++ table round trip" % label)
    cpp = g.render_cpp(hooks)
    test_inc = g.render_test(hooks)
    for i, h in enumerate(hooks):
        sig = g.signature(h)
        check(sig + " {" in cpp, "%s: definition of %s" % (label, sig))
        check(sig + ";" in g.render_h(hooks), "%s: declaration of %s" % (label, sig))
        check(("case %d: " % i) in test_inc and "HodHook_%s(" % h["name"] in test_inc, "%s: test call %s" % (label, h["name"]))
        body = cpp.split(sig + " {", 1)[1].split("\n}", 1)[0]
        check("Armed(hod::HookId::%s)" % g.camel(h["name"]) in body.split("\n")[1], "%s: %s checks Armed first" % (label, h["name"]))
        check(("return hod::bus::Raise" in body) == h["skippable"], "%s: %s returns the bus result iff skippable"
              % (label, h["name"]))
        check(sig.startswith("bool ") == h["skippable"], "%s: %s return type" % (label, h["name"]))
    return hooks


def refused(text, part, label, taken=None):
    try:
        g.load(text, g.upstream_addresses() if taken is None else taken)
    except g.HookError as e:
        check(part in str(e), "%s: message %r lacks %r" % (label, str(e), part))
        return
    check(False, "%s: accepted" % label)


def main():
    real = round_trip(g.SOURCE.read_text(encoding="utf-8"), "hooks.toml")
    check(len(real) >= 1, "hooks.toml declares hooks")
    sample = round_trip(SAMPLE, "sample")
    check([h["name"] for h in sample] == ["plain", "skip_me", "after_one"], "sample order kept")
    check("return_on_true = true" in g.render_toml(sample) and "after_instruction = true" in g.render_toml(sample),
          "sample options rendered")
    check(g.render_test(sample).count("case ") == 3, "sample test calls")
    # the committed outputs are what the generator gives now
    for path, text in g.outputs(g.SOURCE.read_text(encoding="utf-8")).items():
        check(g.same(path, text), "%s is stale" % path.name)
    check(g.include_ok(), "harmonyrecomp_config_tu2.toml includes the generated file")

    one = '[[hook]]\nname = "%s"\naddress = %s\nevent = "a.b"\nowner = "x"\nregisters = %s\n%s'
    refused(one % ("Bad", "0x82400000", "[]", ""), "lower_snake_case", "bad name")
    refused(one % ("a", "0x82400002", "[]", ""), "word-aligned", "unaligned address")
    refused(one % ("a", "0x81000000", "[]", ""), "word-aligned", "address outside the game")
    # (the config's last upstream hooks, the widescreen ones, became source ports: a sample stands in for one)
    refused(one % ("a", "0x82471E1C", "[]", ""), "HarmonyUiPerspectiveAspect", "address of an upstream mid-asm hook",
            {0x82471E1C: "HarmonyUiPerspectiveAspect (sample.toml)"})
    refused(one % ("a", "0x82400000", '["v3"]', ""), "r0-r31", "vector register")
    refused(one % ("a", "0x82400000", '["r32"]', ""), "r0-r31", "r32")
    refused(one % ("a", "0x82400000", '["r3", "r3"]', ""), "repeat", "repeated register")
    refused(one % ("a", "0x82400000", "[%s]" % ", ".join('"r%d"' % i for i in range(9)), ""), "more than",
            "too many registers")
    refused(one % ("a", "0x82400000", "[]", "skippable = true\nafter_instruction = true\n"), "skippable",
            "skippable after the instruction")
    refused(one % ("a", "0x82400000", "[]", "colour = 1\n"), "unknown fields", "unknown field")
    refused(one % ("a", "0x82400000", "[]", 'skippable = "yes"\n'), "true or false", "non-bool flag")
    refused((one % ("a", "0x82400000", "[]", "")) + (one % ("a", "0x82400004", "[]", "")), "used twice", "same name")
    refused((one % ("a", "0x82400000", "[]", "")) + (one % ("b", "0x82400000", "[]", "")), "also hook", "same address")
    refused('[[hook]]\nname = "a"\naddress = 0x82400000\nowner = "x"\nregisters = []\n', "'event' is missing",
            "missing event")
    refused((one % ("a", "0x82400000", "[]", "")).replace('"a.b"', '"nodot"'), "area.what", "event without a dot")
    refused("x = 1\n", "unknown top-level", "top-level key")
    refused("[[hook]\n", "hooks.toml:", "TOML syntax")

    print("%s: gen_hooks round trip (%d hooks in hooks.toml)" % ("FAIL" if failures else "PASS", len(real)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
