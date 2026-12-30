"""Offline test of src/hod/api/model/gen_model.py: --check catches drift (a stale model_gen.h, a fact that no longer
holds in the generated code), the table's rules, and the views' offsets. Writes only under %TEMP%."""
import importlib.util
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("gen_model", HERE.parent / "api" / "model" / "gen_model.py")
gm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gm)

fails = passes = 0


def check(cond, what):
    global fails, passes
    if cond:
        passes += 1
    else:
        fails += 1
        print("FAIL", what)


def refused(text, what):
    try:
        gm.render(gm.load(text))
    except gm.ModelError:
        check(True, what)
        return
    check(False, what + " (was accepted)")


BASE = '''
[defaults]
builds = ["tu2"]
[[global]]
name = "mgr"
kind = "slot"
addr = 0x8291D9C8
source = "[code] sub_82592938"
check = { fn = 0x82592938, uses = ['^lfs f\\d+,80\\(r\\d+\\)$'] }
[[object]]
name = "mgr"
reach = "global:mgr"
[[field]]
object = "mgr"
name = "elapsed"
type = "f32"
at = 0x50
source = "[code] sub_82592938"
check = { fn = 0x82592938, uses = ['^lfs f\\d+,80\\(r\\d+\\)$'] }
[[field]]
object = "mgr"
name = "grid"
type = "u32"
at = 0x28
index = [["a", 1, 16, 60], ["b", 0, 14, 4]]
source = "[save] test"
'''

# the real table loads and renders; the committed header is current
real = gm.load(gm.SOURCE.read_text(encoding="utf-8"))
text = gm.render(real)
check(gm.same(gm.OUT, text), "model_gen.h matches fields.toml")
check(len(real["fields"]) >= 60, "at least the §7.3 step-1 set (~60 fields)")
for f in real["fields"]:
    check(gm.TAG.search(f["source"]) is not None, "field %s.%s has a source tag" % (f["object"], f["name"]))
    check(not (f["guess"] and f["check"]), "guess row %s.%s is out of the check set" % (f["object"], f["name"]))
for name in ("PlayerView", "EnemyView", "StageManagerView", "SaveView", "CameraView", "MapHeaderView",
             "CollRecordView", "ShapeView", "GameView", "MenuBookView"):
    check(("class %s {" % name) in text, "view %s" % name)

# offsets of an indexed row: (a - first) * stride
small = gm.render(gm.load(BASE))
check("addr_ + 0x28u + (a - 1u) * 60u + b * 4u" in small, "two-index offset uses each stride")
check("if (a < 1u || a > 16u || b > 14u) return std::nullopt;" in small, "index bounds")
check("0x8291D9C8u, 4u, 0x82592938u" in small, "global row")

# the table's rules
refused(BASE.replace('source = "[save] test"', 'source = "no tag"'), "a source without a tag")
refused(BASE.replace('source = "[save] test"', 'source = "[guess] x"\ncheck = { fn = 0x82592938, uses = ["x"] }'),
        "a [guess] row with a check")
refused(BASE.replace('at = 0x28', 'at = 0x10000'), "an offset over 0xFFFF")
refused(BASE.replace('type = "u32"', 'type = "u64"'), "an unknown type")
refused(BASE.replace('reach = "global:mgr"', 'reach = "global:nope"'), "a reach to no global")
refused(BASE.replace('addr = 0x8291D9C8', 'addr = 0x10000'), "a global outside the image")
refused(BASE + '\n[[field]]\nobject = "mgr"\nname = "w"\ntype = "f32"\nat = 0\nwritable = true\nsource = "[code] x"\n',
        "a writable row without limits")
refused(BASE + '\n[[field]]\nobject = "mgr"\nname = "w"\ntype = "f32"\nat = 0\nrange = [0, 10]\nwritable = true\n'
        'limits = [0, 20]\nsource = "[code] x"\n', "limits outside the range")

# --check against a fake generated folder: the fact holds, then drifts (a title update moved the offset), then the
# function is gone
with tempfile.TemporaryDirectory() as td:
    gen = Path(td) / "generated" / "default"
    gen.mkdir(parents=True)
    body = "DEFINE_REX_FUNC(sub_82592938) {\n\t// lis r11,-32110\n\t// lfs f13,80(r11)\n\tctx.f13 = 0;\n}\n"
    (gen / "harmonyrecomp_recomp.0.cpp").write_text(body, encoding="utf-8")
    m = gm.load(BASE)
    check(gm.code_facts(m, gen) == [], "facts hold against matching code")
    (gen / "harmonyrecomp_recomp.0.cpp").write_text(body.replace("80(r11)", "84(r11)"), encoding="utf-8")
    bad = gm.code_facts(m, gen)
    check(len(bad) == 2 and all("no line matching" in b for b in bad), "a moved offset fails both facts: %r" % bad)
    (gen / "harmonyrecomp_recomp.0.cpp").write_text(body.replace("sub_82592938", "sub_82592940"), encoding="utf-8")
    bad = gm.code_facts(m, gen)
    check(len(bad) == 2 and all("not in the generated code" in b for b in bad), "a missing function fails its facts")
    check(gm.code_facts(m, Path(td) / "none") is None, "no generated code: not checked")

    # main --check: stale header and drifted facts both fail; current header passes
    src, out = Path(td) / "fields.toml", Path(td) / "model_gen.h"
    src.write_text(BASE, encoding="utf-8")
    gm.SOURCE, gm.OUT, gm.ROOT, gm.GENERATED = src, out, Path(td), Path(td) / "nogen"
    check(gm.main(["g", "--check"]) == 1, "--check fails when model_gen.h is missing")
    check(gm.main(["g"]) == 0 and out.exists(), "writes model_gen.h")
    check(gm.main(["g", "--check"]) == 0, "--check passes when current")
    out.write_bytes(out.read_bytes().replace(b"\n", b"\r\n"))
    check(gm.main(["g", "--check"]) == 0, "--check passes on a CRLF checkout of a current header")
    src.write_text(BASE.replace("at = 0x50", "at = 0x54"), encoding="utf-8")
    check(gm.main(["g", "--check"]) == 1, "--check catches a changed fact (stale header)")
    gm.main(["g"])
    gm.GENERATED = gen
    (gen / "harmonyrecomp_recomp.0.cpp").write_text(body.replace("80(r11)", "84(r11)"), encoding="utf-8")
    src.write_text(BASE, encoding="utf-8")
    gm.main(["g"])
    check(gm.main(["g", "--check"]) == 1, "--check catches code drift with a current header")

print("test_gen_model: %d passed, %d failed" % (passes, fails))
sys.exit(1 if fails else 0)
