"""Offline test of the character save move at the Mod Loader's start (modloader.remap_saves with hodlib/charsave.py,
CHARACTER_SLOTS_DESIGN §5, piece S6), on a temporary loader data folder and content root (never the real ones):
Nathan off (a save with a record from before S6) moves his rows to his mod's save folder, on again brings them back byte for byte, and a start whose
numbers can't be read is refused while a character is seated.

  .venv/Scripts/python.exe -I tools/modloader/test_charsave_start.py
"""
import os
import shutil
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import charsave as cs, charseats, itemslots, modstores, saveremap as sr  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []
XUID = "B13EBABEBABEBABE"


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def seats(at):
    s = charseats.Seats()
    s.at = dict(at)
    s.owner = {u: cs.NATHAN_MOD for u in at}
    return s


def main():
    tmp = tempfile.mkdtemp(prefix="charsave_start_")
    real = {k: getattr(ml, k) for k in ("DATA", "HODMODS", "config")}
    real_running = modstores.game_running
    try:
        data = os.path.join(tmp, "loader_data")
        root = os.path.join(tmp, "content")
        save = os.path.join(root, XUID, ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
        os.makedirs(os.path.dirname(save))
        d = bytearray(sr.SAVE_SIZE)
        nathan = bytes((i * 7) % 255 + 1 for i in range(cs.ROW_SIZE))
        cs.write_rows(d, 12, nathan)
        with open(save, "wb") as f:
            f.write(d)
        # a C2 record from before S6 (no character kind): seat 12's rows are the compiled Nathan's (pinned there up to
        # 0.7.1); with no record at all they would be parked as unclaimed (pooled after 0.7.1: test_charsave)
        sr.write_snapshot(sr.snapshot_path(data, XUID, save), {"glyph": {}}, sr.sha256(bytes(d)))
        cfg = {"exe": "", "content_root": root}
        ml.DATA = data
        ml.HODMODS = types.SimpleNamespace(slots_path=os.path.join(data, itemslots.REGISTRY_FILE), start_seats=None)
        ml.config = lambda: cfg
        modstores.game_running = lambda running=None: False
        ml.HODMODS.start_seats = seats({})
        notes = ml.remap_saves(cfg, [])
        with open(save, "rb") as f:
            out = f.read()
        rows_file = cs.rows_path(root, cs.NATHAN_MOD, XUID)
        check(cs.read_rows(out, 12) == bytes(cs.ROW_SIZE) and cs.load_file(rows_file)[charseats.NATHAN]["rows"] == nathan,
              "Nathan off: his rows in his mod's save folder under the content root (%s)" % notes)
        ml.HODMODS.start_seats = seats({charseats.NATHAN: 12})
        ml.remap_saves(cfg, [])
        with open(save, "rb") as f:
            check(cs.read_rows(f.read(), 12) == nathan, "Nathan on: his progress back byte for byte")
        # An OpenHoD seatless start (T-recomp-fork-uuid-char-seatless): no seat-row move, the rows at 12-15 stay for the
        # fork's adoption of rows saved before OHCR (seatless review r2 MAJOR: the mover zeroed them)
        from hodlib import charmodules
        ml.HODMODS.start_seats = charmodules.SeatlessSeats()
        ml.remap_saves(cfg, [])
        with open(save, "rb") as f:
            check(cs.read_rows(f.read(), 12) == nathan, "seatless start: seat 12's rows left in the save")
        ml.HODMODS.start_seats = seats({charseats.NATHAN: 12})
        # Numbers that can't be read, with a character seated: refused (the rows would not move).
        real_cn = sr.current_numbers

        def bad(*a):
            raise sr.RemapError("damaged")
        sr.current_numbers = bad
        try:
            ml.remap_saves(cfg, [])
            check(False, "unreadable numbers with a seated character: refused")
        except ml.chapterpack.PackError as e:
            check("characters could not be checked" in str(e), "unreadable numbers with a seated character: refused")
        except Exception as e:  # noqa: BLE001
            check(False, "unexpected %r" % e)
        finally:
            sr.current_numbers = real_cn
    finally:
        for k, v in real.items():
            setattr(ml, k, v)
        modstores.game_running = real_running
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
