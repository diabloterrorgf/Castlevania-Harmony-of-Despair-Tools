"""Source check: no hubcore::block_ok call passes a literal size under 4.

block_ok (hubcore.h) refuses n < 4, so a 1- or 2-byte check is always false and the read behind it never runs
(the menu event's character id, ff39d758, and a shot's "level" field were both always nil that way). A byte or
half-word field is checked as its own 4-byte word instead.

Run: python -I tools/hodproxy/test_block_ok_sizes.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOTS = [HERE, os.path.join(HERE, "..", "nathanmodule"), os.path.join(HERE, "..", "enemyai")]
SKIP_DIRS = {"vendor", "lua", "wamr", "wasm3", "proof", "__pycache__"}
CALL = re.compile(r"\bblock_ok\s*\(")


def args_of(text, start):
    """The top-level arguments of the call whose '(' is at text[start]; None when unbalanced."""
    depth, cur, out, i = 0, [], [], start
    while i < len(text):
        c = text[i]
        if c == "(":
            depth += 1
            if depth > 1:
                cur.append(c)
        elif c == ")":
            depth -= 1
            if depth == 0:
                out.append("".join(cur).strip())
                return out
            cur.append(c)
        elif c == "," and depth == 1:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    return None


def literal(s):
    s = s.strip().rstrip("uUlL")
    try:
        return int(s, 0)
    except ValueError:
        return None


def scan_text(text):
    """[(line, size)] for each block_ok call whose last argument is an integer literal under 4."""
    bad = []
    for m in CALL.finditer(text):
        a = args_of(text, m.end() - 1)
        if not a or len(a) != 3:
            continue
        n = literal(a[2])
        if n is not None and n < 4:
            bad.append((text.count("\n", 0, m.start()) + 1, n))
    return bad


def scan():
    bad = []
    for root in ROOTS:
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for f in files:
                if not f.endswith((".h", ".cpp", ".inc")):
                    continue
                p = os.path.join(d, f)
                with open(p, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
                if "block_ok" not in text:
                    continue
                for line, n in scan_text(text):
                    bad.append(f"{os.path.relpath(p, os.path.join(HERE, '..', '..'))}:{line}: block_ok size {n}")
    return bad


def main():
    fails = 0

    def check(cond, what):
        nonlocal fails
        print(("ok   " if cond else "FAIL ") + what)
        fails += 0 if cond else 1

    # the scanner itself
    check(scan_text("x = hubcore::block_ok(b, o + 0x204, 1) ? 1 : 0;") == [(1, 1)], "a 1-byte check is found")
    check(scan_text("if (!block_ok(b, f(a, 2), 0x2)) return;") == [(1, 2)], "a hex size behind a nested call")
    check(scan_text("block_ok(b, a, 4); block_ok(b, a, 0x1D4); block_ok(b, a, n);") == [], "4, 0x1D4, a name: fine")
    check(scan_text("static bool block_ok(uint8_t* b, uint32_t a, uint32_t n) {") == [], "the definition: skipped")
    bad = scan()
    for line in bad:
        print("   " + line)
    check(not bad, "the proxy sources: no block_ok with a size under 4")
    print(f"{fails} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
