"""Shared UUID test vectors (tools/hodlib/data/uuid_vectors.json): the Python side.

The OpenHoD fork computes the same UUIDs in C++ (recomps/hodfork/.../src/hod/ids/uuid.cpp, OPENHOD_UUID_CONTENT.md
§2.1) and its test (src/hod/tests/test_ids.cpp) reads this same file. This test proves every vector is what
identity.py gives, so the two suites together prove the languages agree.

  py -3 -I -m hodlib.test_uuid_vectors            check the file
  py -3 -I -m hodlib.test_uuid_vectors --write    (re)make it from identity.py
"""
import json
import os
import sys
import uuid

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    __package__ = "hodlib"

from hodlib import identity as idn   # noqa: E402

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "uuid_vectors.json")

V5_NAMES = ["", "a", "official/item/5", "hodmod/x/y", "unowned/42/enemy/DLL_ab12c",
            "enemy/" + "zombi.210", "chapter/été", "日本語/\U0001F600",
            "x" * 55, "y" * 56, "z" * 64, "w" * 119, "v" * 120, "u" * 200]
OFFICIAL = [("enemy", 0), ("enemy", 52), ("enemy", 56), ("enemy", 126), ("item", 5), ("item", 0x33),
            ("chapter", 1), ("chapter", 11), ("character", 1), ("character", 16), ("package", 7), ("package", 29)]
PARENTS = ["e3aba805-1edb-410a-894d-fca76d81b2ad", "6e55c659-a89a-5382-a312-6a40a141cc7b",
           "00000000-0000-4000-8000-000000000002"]


def make():
    v5 = [{"ns": str(idn.NS_HOD), "name": n, "uuid": str(uuid.uuid5(idn.NS_HOD, n))} for n in V5_NAMES]
    v5 += [{"ns": p, "name": "enemy/DLL_ab12c", "uuid": str(uuid.uuid5(uuid.UUID(p), "enemy/DLL_ab12c"))}
           for p in PARENTS]
    off = [{"kind": k, "number": n, "uuid": idn.official(k, n)} for k, n in OFFICIAL]
    return {"version": 1,
            "note": "Shared by tools/hodlib/test_uuid_vectors.py and the OpenHoD fork's src/hod/tests/test_ids.cpp: "
                    "v5 = uuid.uuid5(ns, name) with name as UTF-8; official = identity.official(kind, number).",
            "v5": v5, "official": off}


def main(argv):
    if "--write" in argv:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        with open(PATH, "w", encoding="utf-8", newline="\n") as f:
            json.dump(make(), f, indent=1, ensure_ascii=False)
            f.write("\n")
        print("wrote", PATH)
        return 0
    with open(PATH, encoding="utf-8") as f:
        data = json.load(f)
    bad = 0
    for v in data["v5"]:
        if str(uuid.uuid5(uuid.UUID(v["ns"]), v["name"])) != v["uuid"]:
            bad += 1
            print("FAIL v5", v)
    for v in data["official"]:
        if idn.official(v["kind"], v["number"]) != v["uuid"]:
            bad += 1
            print("FAIL official", v)
    if data != make():
        bad += 1
        print("FAIL the file is not what --write makes (run it with --write)")
    n = len(data["v5"]) + len(data["official"])
    print("uuid vectors: %d checked, %d failed" % (n, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
