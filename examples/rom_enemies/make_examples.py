"""Writes the two example enemies of this folder (enemies made from scratch whose art comes from the player's ROM):

  Skeleton__CotM_-zrcsk.hodenemy  Circle of the Moon's Skeleton, walking the built-in patrol
  Bat__OoE_-zrobt.hodenemy        Order of Ecclesia's Bat, flapping in place

    python examples/rom_enemies/make_examples.py

They are made the way the Enemy Maker's "From a ROM…" makes them (tools/editor/enemymaker.py own_rom_use) and carry
no ROM bytes: the ROM block names the files and sha256 values, each frame is a reference into the ROM, and the body
boxes are numbers. The body boxes are the frames' drawn outlines, so both ROMs must be taken on this PC first (the
Enemy Maker's "From a ROM…: Choose your copy…"); without them the script stops and says so. Nothing is written but
the two files here (a temporary enemy library is used and removed).
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "editor"))
from hodlib import enemylib  # noqa: E402
from hodlib.scratch import ownedit, ownrom  # noqa: E402
import enemymaker  # noqa: E402

STATS = {"hp": 40, "attack": 12, "defense": 0, "defense2": 0, "points": 20, "common": 0, "common_chance": 0,
         "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0] * 11, "bestiary": True}
EXAMPLES = [
    # (id, table, table enemy, name, description, move, animation order)
    ("zrcsk", "cotm", "skeleton", "Skeleton (CotM)",
     "Circle of the Moon's Skeleton, drawn from your own ROM. It walks back and forth.",
     {"think": "patrol", "gravity": True, "box": "auto",
      "patrol": {"speed": 30, "ledges": "turn", "pause_chance": 3, "pauses": [0.8, 1.4], "idle": 0, "walk": 0}},
     None),
    ("zrobt", "ooe", "bat", "Bat (OoE)",
     "Order of Ecclesia's Bat, drawn from your own ROM. It flaps in place.",
     {"think": "idle", "gravity": False, "box": None},
     [2, 0, 1]),   # (its flapping loop first: standing still plays animation 0)
]


def auto_box(tid, te, own):
    t = ownrom.table(tid)
    srcs = ownrom.open_sources({"rom": ownrom.enemy_rom(t, ownrom.table_enemy(t, te))}, ownrom.table_reader(t))
    f = own["frames"][own["anims"][0]["keys"][0][0]]
    _, (px, py) = ownrom.draw(srcs, f["rom"], f.get("palette", 0))
    x0, y0, x1, y1 = f["boxes"][0]
    hw = min(max(px - x0, x1 - px, 1), 25)
    return [-hw, y0 - py + 1, hw, y1 - py + 1]


def main():
    for tid in ("cotm", "ooe"):
        if not ownrom.table_status(ownrom.table(tid))["ready"]:
            sys.exit("take your %s first (Enemy Maker: From a ROM…, Choose your copy…)" % ownrom.table(tid)["label"])
    tmp = tempfile.mkdtemp(prefix="rom_enemy_examples_")
    old = enemylib.LIB
    enemylib.LIB = os.path.join(tmp, "lib")
    try:
        for eid, tid, te, name, desc, move, order in EXAMPLES:
            own = ownedit.new_own(eid, 0x87F00000)
            r = enemymaker.own_rom_use({"enemy": {"name": name, "own": own}, "table": tid, "id": te})
            own = r["own"]
            if order:
                own["anims"] = [own["anims"][i] for i in order]
            own["move"] = dict(move)
            if move["box"] == "auto":   # (as the Behaviour tab's "from box 0": its first frame's body, feet at the pivot)
                own["move"]["box"] = auto_box(tid, te, own)
            own = ownedit.validate(own, name)
            ownedit.check_build(own, None, name)
            enemylib.save(dict(STATS, id=eid, version=0, kind="own", base="own", name=name, desc=desc, own=own))
            for fn in os.listdir(HERE):   # (the old copy of this example)
                if fn.endswith("-%s%s" % (eid, enemylib.EXT)):
                    os.remove(os.path.join(HERE, fn))
            print("wrote", enemylib.export_pack(eid, HERE))
    finally:
        enemylib.LIB = old
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
