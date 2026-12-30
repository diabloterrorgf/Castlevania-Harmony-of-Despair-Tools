"""List the generated functions that call given guest functions (fork collision RE sweep).

py -3 -I callers.py GENERATED_DIR OUT_JSON sub_823C31D8 [sub_... ...]
Writes {target: {module: [caller, ...]}} and prints counts.
"""
import json
import os
import re
import sys

FUNC = re.compile(r"^(?:DEFINE_REX_FUNC|PPC_FUNC_IMPL)\((?:__imp__)?(sub_[0-9A-F]{8})\)")


def main():
    gen, out, targets = sys.argv[1], sys.argv[2], sys.argv[3:]
    pats = {t: re.compile(r"\b" + t + r"\(ctx") for t in targets}
    res = {t: {} for t in targets}
    for mod in sorted(os.listdir(gen)):
        d = os.path.join(gen, mod)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if not (fn.endswith(".cpp") and "recomp" in fn):
                continue
            cur = None
            with open(os.path.join(d, fn), encoding="utf-8", errors="replace") as f:
                for line in f:
                    m = FUNC.match(line)
                    if m:
                        cur = m.group(1)
                        continue
                    if "(ctx" not in line:
                        continue
                    for t, p in pats.items():
                        if p.search(line) and cur:
                            lst = res[t].setdefault(mod, [])
                            if cur not in lst:
                                lst.append(cur)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    for t in targets:
        print(t, {m: len(v) for m, v in res[t].items()})


if __name__ == "__main__":
    main()
