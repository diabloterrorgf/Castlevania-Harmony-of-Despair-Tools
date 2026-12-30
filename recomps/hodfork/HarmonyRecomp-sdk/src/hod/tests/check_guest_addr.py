"""No plain `base + address` in OpenHoD's guest memory helpers: hod::GuestAt (src/hod/guestaddr.h) adds the 0x1000 that
Android's generated code adds from 0xE0000000 up. A helper without it works on Windows and reads 4 KiB off there (the
sound heap's port crashed the Android build that way). Looks at the form every helper has: a byte pointer b / base
plus a parameter a / addr. The vendored engine and src/hod/vendor have their own rule (HOD_GUEST_PHYS_OFFSET)."""
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SKIP = ("/behaviour/proxy/", "/vendor/", "/tests/")
OWN = {"guestaddr.h", "net/history.h"}  # (history.h has the same rule itself)
RAW = re.compile(r"(?:\*\)\(?|>\(|[(,] ?)(?:b|base) \+ (?:a|addr)(?:[,)](?! %)| \+)")


def bad(line):
    return RAW.search(line.split("//")[0]) is not None


def main():
    for s, want in (("return *reinterpret_cast<uint8_t*>(b + a);", 1), ("std::memcpy(&v, base + a, 4);", 1),
                    ("return *(uint32_t*)(base + addr);", 1), ("std::memcpy(&v, ::hod::GuestAt(b, a), 4);", 0),
                    ("const uint64_t check = sum + b + a;", 0)):
        if bad(s) != bool(want):
            print("FAIL: the check itself:", s)
            return 1
    n = 0
    for d, _, files in os.walk(ROOT):
        for f in files:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, ROOT).replace("\\", "/")
            if not f.endswith((".h", ".cpp")) or rel in OWN or any(s in "/" + rel for s in SKIP):
                continue
            with open(p, encoding="utf-8") as fh:
                for i, line in enumerate(fh, 1):
                    if bad(line):
                        print(f"FAIL: src/hod/{rel}:{i}: guest address without hod::GuestAt: {line.strip()[:120]}")
                        n += 1
    print("guest addresses: " + (f"{n} plain" if n else "every helper goes through hod::GuestAt: ok"))
    return 1 if n else 0


sys.exit(main())
