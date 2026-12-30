"""Offline test of src/hod/api/gen_api.py: the outputs are current, api.toml's rules refuse bad rows, the table and
the schema agree. Writes nothing."""
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("gen_api", HERE.parent / "api" / "gen_api.py")
ga = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ga)

fails = passes = 0


def check(cond, what):
    global fails, passes
    if cond:
        passes += 1
    else:
        fails += 1
        print("FAIL", what)


FIELDS = ga.model_fields()
TEXT = ga.SOURCE.read_text(encoding="utf-8")


def refused(text, what):
    try:
        ga.load(text, FIELDS)
    except ga.ApiError:
        check(True, what)
    else:
        check(False, what + " (accepted)")


ROW = '''oldest = 1
newest = 1
[[function]]
name = "%s"
kind = "%s"
since = %d
args = [%s]
result = "int"
fields = [%s]
doc = "x"
'''


def row(name="a.b", kind="read", since=1, args="", fields=""):
    return ROW % (name, kind, since, args, fields)


# the real file
files = ga.outputs(TEXT)
check(all(ga.same(p, t) for p, t in files.items()), "api_gen.h, api_gen.cpp and api_schema.json are current")
d = ga.load(TEXT, FIELDS)
names = [f["name"] for f in d["functions"]]
for need in ("api.describe", "game.version", "game.build", "game.scene", "game.frame", "stage.current", "stage.size",
             "stage.cell", "stage.room_at", "players", "player.get", "enemies", "entity.get", "shapes",
             "save.equipment", "save.owned", "save.gold", "camera.get", "looks.list"):
    check(need in names, "the step-1 read %s is declared" % need)
check({e["name"] for e in d["events"]} >= {"spawn", "remove", "stage_start", "stage_end", "scene_changed"},
      "the step-1 events are declared")
h = files[ga.OUT_H]
check(re.search(r"kFunctionCount = %d;" % len(names), h) is not None, "kFunctionCount matches the rows")
check(all("Api_%s(" % n.replace(".", "_") in h for n in names), "a handler is declared per function")
schema = json.loads(files[ga.OUT_JSON])
check(schema["api"] == [d["oldest"], d["newest"]] and sorted(schema["functions"]) == sorted(names),
      "the schema lists every function and the version range")
check(schema["functions"]["stage.cell"]["args"] == {"x": {"type": "int", "optional": False},
                                                    "y": {"type": "int", "optional": False}}, "stage.cell's args")
cpp = files[ga.OUT_CPP]
body = cpp.split("const char kDescribeJson[] =", 1)[1].split(";\n", 1)[0]
embedded = "".join(json.loads(s) for s in re.findall(r'^\s+("(?:[^"\\]|\\.)*")\s*$', body + "\n", re.M))
check(embedded == files[ga.OUT_JSON], "kDescribeJson is api_schema.json's text")
check("model::Field::save_gold" in cpp, "a declared model field reaches the table as its Field id")

# the rules
check(len(ga.load(row(), FIELDS)["functions"]) == 1, "a plain row loads")
refused(row(kind="write"), "an unknown kind")
refused(row(since=2), "a since above newest")
refused(row(name="A.b"), "a name not in lower_snake_case")
refused(row(name="a.b.c"), "a name with two dots")
refused(row(args='{name = "x", type = "float"}'), "an unknown arg type")
refused(row(args='{name = "x", type = "int"}, {name = "x", type = "int"}'), "an arg declared twice")
refused(row(fields='"player.nope"'), "a field that is not in fields.toml")
refused(row(fields='"save.gold", "save.gold"'), "a field listed twice")
refused(row() + row().split("\n", 2)[2], "a function declared twice")
refused(row().replace('doc = "x"\n', ""), "a row without doc")
refused(row().replace("oldest = 1", "oldest = 2"), "oldest above newest")
refused(row() + '[[event]]\nname = "Bad"\nsince = 1\ndata = "{}"\nsource = "x"\ndoc = "x"\n', "a bad event name")
refused(row() + 'extra = 1\n', "an unknown key in a function")
# online authority (§2.2): reads any, commands host by default; game.mark changes nothing
refused(row() + 'online = "host"\n', "a read with online other than any")
refused(row(kind="command") + 'online = "everyone"\n', "an unknown online value")
check(ga.load(row(kind="command"), FIELDS)["functions"][0]["online"] == "host", "a command defaults to online host")
check(ga.load(row(kind="test") + 'online = "owner"\n', FIELDS)["functions"][0]["online"] == "owner", "online owner")
check(schema["functions"]["game.mark"]["online"] == "any" and schema["functions"]["players"]["online"] == "any",
      "the schema carries online")
check("Online::kAny" in cpp and "Online online;" in h, "the table carries online")

print("test_gen_api: %d passed, %d failed" % (passes, fails))
sys.exit(1 if fails else 0)
