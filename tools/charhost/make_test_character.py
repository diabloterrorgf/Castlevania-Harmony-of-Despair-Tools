"""A test character mod on a character host, seat 13 (CHARACTER_HOST_DESIGN.md §10 H1, §12g, CHARACTER_SLOTS G1):
`charhost-test13.hodmod` on the Simon host (the default), `charhost-soma13.hodmod` on the Soma host (--template soma),
`charhost-maria13.hodmod` on the Maria host (--template maria) or `charhost-charlotte13.hodmod` on the Charlotte host
(--template charlotte) or `charhost-shanoa13.hodmod` on the Shanoa host (--template shanoa) or `charhost-julius13.hodmod`
on the Julius host (--template julius) or `charhost-jonathan13.hodmod` on the Jonathan host (--template jonathan),
ADDED mods (not ones that come with the tools) for the game-test runner. Never shipped: they
carry stand-in copies of the player's own body art and voice banks (Simon's from DLC 15, Soma's from the base game,
Maria's from DLC 12 with her body's eight pages and palette beside it, Charlotte's from the base game with her 19
pages and palette beside it, design 12j), read from the game named by --exe, so they are written under work/
(git-ignored) and stay on this PC.

What one holds (the markup character of design §6.2, nothing native):
  characters  one character, its own UUID, preferred seat 13
  packages    the record, a def-clone {"from": {"host": <template>}, "seat": 13} (id 13, "Test13" at +0x6C, the
              template's seat-named model folder at +0x7C; the template character's name and text ids) whose weapon
              fields name the package's own weapon; the weapon table (a table-row from the host: the template's
              starting weapon with seat 13's bit and sprite slot, weapon index WEAPON[template], design §12g) and six
              text banks with its name; the select and status art (nathan-menu-art, seat 13, a placeholder portrait
              drawn here); and with seat_names the stand-ins at the template's placeholder names (Simon: p_simon.opd
              as chost13/p_body.opd, VX_CIMON / VXJ_CIMON as VX_CH13 / VXJ_CH13; Soma: p_soma.opd as ch13/p_body.opd,
              VX_SOMA / VXJ_SOMA as VX_CH13 / VXJ_CH13; no VX_CH13_DAM cue in them: no damage voice)
  overlays    table-bits on every table the template character's bit opens (Simon: armour and sub-weapons; Soma:
              armour and souls), adding the character's bit by reference (this start's seat); a DLC's table only
              while that DLC is installed (equipment.bits_overlays)
  behaviour   one tiny Lua script (a log line at stage start, nothing else: the character plays as the bare host)
              and the host entry {"host": <template>}; --no-script leaves the host entry's script doing nothing at all.
              --native-off <group,...> lists the template's native_off groups in the host entry (check C7: Charlotte
              with spell,spell_charge); the title, the log line and the default file name say so.

  .venv/Scripts/python.exe -I tools/charhost/make_test_character.py [--template simon|soma|maria|charlotte|shanoa|julius|jonathan] [--exe <harmonyrecomp.exe>]
      [--out <file>] [--no-script] [--native-off <group,...>]
"""
import argparse
import hashlib
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import gamefiles  # noqa: E402

SEAT = 13
BUILT = 17
DEF = "data/player/player_test13.def"
PORTRAIT = "files/test13/portrait.png"
SCRIPT = "files/behaviour/test13.lua"
# per template: the mod's id, UUIDs (mod, character, package), title, weapon index, its text, stand-ins
# (the player's own files -> the host's placeholder names, which seat_names puts at seat 13's)
MODS = {
    "simon": {"id": "charhost-test13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1c0b13",
                                                 "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1c0c13",
                                                 "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1c0d13"),
              "name": "Host Test 13", "title": "Simon",
              "weapon": 0x93,   # (147: no official, pinned or item-slots index; Nathan's 0x91-0x92, Shield Rod's 0xA0)
              "text": {"en": ["Host Whip", "Simon's whip, borrowed by the\nseat test character."]},
              # (each body's pages and palette go beside it: their names are made the character's own at each start)
              "stand_ins": {"dlc:15/data/opd/player/simon/p_simon.opd": "data/opd/player/chost/p_body.opd",
                            "dlc:15/data/opd/player/simon/c_simon.col": "data/opd/player/chost/c_simon.col",
                            "dlc:15/data/opd/player/simon/f_simon00.csr": "data/opd/player/chost/f_simon00.csr",
                            "dlc:15/data/opd/player/simon/f_simon01.csr": "data/opd/player/chost/f_simon01.csr",
                            "dlc:15/data/sound/VX_CIMON.xsb": "data/sound/VX_CH.xsb",
                            "dlc:15/data/sound/VX_CIMON.xwb": "data/sound/VX_CH.xwb",
                            "dlc:15/data/sound/VXJ_CIMON.xsb": "data/sound/VXJ_CH.xsb",
                            "dlc:15/data/sound/VXJ_CIMON.xwb": "data/sound/VXJ_CH.xwb"},
              "needs_text": "the Simon Belmont DLC, package 15, is needed"},
    "soma": {"id": "charhost-soma13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1c5b13",
                                                "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1c5c13",
                                                "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1c5d13"),
             "name": "Soma Host Test 13", "title": "Soma",
             "weapon": 0x94,   # (148: as Simon's, and another one, so both test mods can be on together)
             "text": None,     # (the template's: weapon 5's name and description in the base game's text)
             "stand_ins": dict({"data/opd/player/soma/p_soma.opd": "data/opd/player/ch/p_body.opd",
                                "data/opd/player/soma/c_soma.col": "data/opd/player/ch/c_soma.col",
                                "data/sound/VX_SOMA.xsb": "data/sound/VX_CH.xsb",
                                "data/sound/VX_SOMA.xwb": "data/sound/VX_CH.xwb",
                                "data/sound/VXJ_SOMA.xsb": "data/sound/VXJ_CH.xsb",
                                "data/sound/VXJ_SOMA.xwb": "data/sound/VXJ_CH.xwb"},
                               **{"data/opd/player/soma/f_soma%02x.csr" % k: "data/opd/player/ch/f_soma%02x.csr" % k
                                  for k in range(0x37)}),
             "needs_text": "the base game's Soma files are needed"},
    "yoko": {"id": "charhost-yoko13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1ce513",
                                                "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1ce613",
                                                "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1ce713"),
             "name": "Yoko Host Test 13", "title": "Yoko",
             "weapon": 0x9D,   # (157: past Alucard's 0x9C, before the Shield Rod's 0xA0; no official or pinned index)
             "text": None,     # (the template's: weapon 113's name and description in the base game's text)
             # (her body p_yoko.opd names its 12 pages and palette without a folder: they go beside the body, design
             # 12j. Her staff has no weapon art (its row's sprite ids are all 0xFFFFFFFF): it is drawn in her body)
             "stand_ins": dict({"dlc:14/data/opd/player/yoko/p_yoko.opd": "data/opd/player/ch/p_body.opd",
                                "dlc:14/data/opd/player/yoko/c_yoko.col": "data/opd/player/ch/c_yoko.col",
                                "dlc:14/data/sound/VX_YOKO.xsb": "data/sound/VX_CH.xsb",
                                "dlc:14/data/sound/VX_YOKO.xwb": "data/sound/VX_CH.xwb",
                                "dlc:14/data/sound/VXJ_YOKO.xsb": "data/sound/VXJ_CH.xsb",
                                "dlc:14/data/sound/VXJ_YOKO.xwb": "data/sound/VXJ_CH.xwb"},
                               **{"dlc:14/data/opd/player/yoko/f_yoko%02X.csr" % k:
                                  "data/opd/player/ch/f_yoko%02X.csr" % k for k in range(0x0C)}),
             "needs_text": "the Yoko Belnades DLC, package 14, is needed"},
    "maria": {"id": "charhost-maria13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1c9b13",
                                                  "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1c9c13",
                                                  "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1c9d13"),
              "name": "Maria Host Test 13", "title": "Maria",
              "weapon": 0x96,   # (150: past Nathan host's 0x95; no official, pinned or item-slots index)
              "text": None,     # (the template's: weapon 77's name and description in the base game's text)
              # (her body names its eight pages and palette without a folder, and she is a DLC character whose
              # sprite isn't preloaded by name: the pages go beside the body, design 12j)
              "stand_ins": dict({"dlc:12/data/opd/player/maria/P_2P_0.OPD": "data/opd/player/chost/p_body.opd",
                                 "dlc:12/data/opd/player/maria/C_2PLAY.COL": "data/opd/player/chost/C_2PLAY.COL",
                                 "dlc:12/data/sound/VX_MARIA.xsb": "data/sound/VX_CH.xsb",
                                 "dlc:12/data/sound/VX_MARIA.xwb": "data/sound/VX_CH.xwb",
                                 "dlc:12/data/sound/VXJ_MARIA.xsb": "data/sound/VXJ_CH.xsb",
                                 "dlc:12/data/sound/VXJ_MARIA.xwb": "data/sound/VXJ_CH.xwb"},
                                **{"dlc:12/data/opd/player/maria/F_2P_%d.%s" % (k, "CSR" if k < 5 else "csr"):
                                   "data/opd/player/chost/F_2P_%d.%s" % (k, "CSR" if k < 5 else "csr")
                                   for k in range(8)}),
              "needs_text": "the Maria Renard DLC, package 12, is needed"},
    "charlotte": {"id": "charhost-charlotte13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1ca713",
                                                          "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1ca813",
                                                          "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1ca913"),
                  "name": "Charlotte Host Test 13", "title": "Charlotte",
                  "weapon": 0x98,   # (152: past Maria's 0x96, 0x97 left to the Shanoa test; no official or pinned index)
                  "text": None,     # (the template's: weapon 122's name and description in the base game's text)
                  # (her body names its 19 pages and palette without a folder; they go beside the body, as Maria's,
                  # since the host's body now opens from its package, ctrl entry 147, design 12j)
                  "stand_ins": dict({"data/opd/player/tpf/p_tpf.opd": "data/opd/player/chost/p_body.opd",
                                     "data/opd/player/tpf/C_TPF.COL": "data/opd/player/chost/C_TPF.COL",
                                     "data/sound/VX_CHARLOTTE.xsb": "data/sound/VX_CH.xsb",
                                     "data/sound/VX_CHARLOTTE.xwb": "data/sound/VX_CH.xwb",
                                     "data/sound/VXJ_CHARLOTTE.xsb": "data/sound/VXJ_CH.xsb",
                                     "data/sound/VXJ_CHARLOTTE.xwb": "data/sound/VXJ_CH.xwb"},
                                    **{"data/opd/player/tpf/f_tpf%02x.csr" % k: "data/opd/player/chost/f_tpf%02x.csr" % k
                                       for k in range(0x13)}),
                  "needs_text": "the base game's Charlotte files are needed"},
    "shanoa": {"id": "charhost-shanoa13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cb713",
                                                    "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cb813",
                                                    "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cb913"),
               "name": "Shanoa Host Test 13", "title": "Shanoa",
               "weapon": 0x97,   # (151: past Maria's 0x96, before Charlotte's 0x98; no official or pinned index)
               "text": None,     # (the template's: weapon 15's name and description in the base game's text)
               # (her body names its 34 pages and palette without a folder: they go beside the body, design 12j. Her
               # weapon art is the template's: host-weapon-art publishes p_rap0b.opd as p_wp0b.opd, the name the exe
               # asks a host seat for, SHANOA_TEMPLATE_RE 10.2)
               "stand_ins": dict({"data/opd/player/syanoa/p_rplay.opd": "data/opd/player/chost/p_body.opd",
                                  "data/opd/player/syanoa/c_rplay.col": "data/opd/player/chost/c_rplay.col",
                                  "data/sound/VX_SHANOA.xsb": "data/sound/VX_CH.xsb",
                                  "data/sound/VX_SHANOA.xwb": "data/sound/VX_CH.xwb",
                                  "data/sound/VXJ_SHANOA.xsb": "data/sound/VXJ_CH.xsb",
                                  "data/sound/VXJ_SHANOA.xwb": "data/sound/VXJ_CH.xwb"},
                                 **{"data/opd/player/syanoa/f_rplay%02x.csr" % k:
                                    "data/opd/player/chost/f_rplay%02x.csr" % k for k in range(0x22)}),
               "needs_text": "the base game's Shanoa files are needed"},
    "julius": {"id": "charhost-julius13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cc413",
                                                    "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cc513",
                                                    "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cc613"),
               "name": "Julius Host Test 13", "title": "Julius",
               "weapon": 0x99,   # (153: past Charlotte's 0x98; no official, pinned or item-slots index)
               "text": None,     # (the template's: weapon 123's name and description in the base game's text)
               # (his body names its 34 pages and palette without a folder: they go beside the body, design 12j; no
               # f_juli1e.csr in the game, and the body doesn't name one. His whip art, p_wpa9.opd with its three
               # pages, is the template's: host-weapon-art)
               "stand_ins": dict({"dlc:11/data/opd/player/julius/p_juli.opd": "data/opd/player/chost/p_body.opd",
                                  "dlc:11/data/opd/player/julius/c_juli.col": "data/opd/player/chost/c_juli.col",
                                  "dlc:11/data/sound/VX_JULIUS.xsb": "data/sound/VX_CH.xsb",
                                  "dlc:11/data/sound/VX_JULIUS.xwb": "data/sound/VX_CH.xwb",
                                  "dlc:11/data/sound/VXJ_JULIUS.xsb": "data/sound/VXJ_CH.xsb",
                                  "dlc:11/data/sound/VXJ_JULIUS.xwb": "data/sound/VXJ_CH.xwb"},
                                 **{"dlc:11/data/opd/player/julius/f_juli%02x.csr" % k:
                                    "data/opd/player/chost/f_juli%02x.csr" % k for k in range(0x23) if k != 0x1E}),
               "needs_text": "the Julius Belmont DLC, package 11, is needed"},
    "jonathan": {"id": "charhost-jonathan13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cd713",
                                                        "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cd813",
                                                        "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cd913"),
                 "name": "Jonathan Host Test 13", "title": "Jonathan",
                 "weapon": 0x9B,   # (155: past Julius's 0x99, 0x9A left to the Richter test; no official or pinned index)
                 "text": None,     # (the template's: weapon 123's name and description in the base game's text)
                 # (his body P_TPM.OPD names its 27 pages and palette C_TPM.COL without a folder: they go beside the
                 # body, design 12j. His whip art, p_wp75.opd, is the template's: host-weapon-art)
                 "stand_ins": dict({"data/opd/player/tpm/P_TPM.OPD": "data/opd/player/chost/p_body.opd",
                                    "data/opd/player/tpm/c_tpm.col": "data/opd/player/chost/C_TPM.COL",
                                    "data/sound/VX_JONATHAN.xsb": "data/sound/VX_CH.xsb",
                                    "data/sound/VX_JONATHAN.xwb": "data/sound/VX_CH.xwb",
                                    "data/sound/VXJ_JONATHAN.xsb": "data/sound/VXJ_CH.xsb",
                                    "data/sound/VXJ_JONATHAN.xwb": "data/sound/VXJ_CH.xwb"},
                                   **{"data/opd/player/tpm/f_tpm%s.csr" % s: "data/opd/player/chost/f_tpm%s.csr" % s
                                      for s in ["%02x" % k for k in range(0x1A)] + ["1A"]}),
                 "needs_text": "the base game's Jonathan files are needed"},
    "richter": {"id": "charhost-richter13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1ce113",
                                                      "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1ce213",
                                                      "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1ce313"),
                "name": "Richter Host Test 13", "title": "Richter",
                "weapon": 0x9A,   # (154: past Julius's 0x99, before Jonathan's 0x9B; no official or pinned index)
                "text": None,     # (the template's: weapon 123's name and description in the base game's text)
                # (his body P_0S_RIC.OPD names its 29 pages and palette without a folder, in capitals (S0_RI_00.CSR,
                # C_0S_RIC.COL; six as SO_RI_1A.csr): they go beside the body under the names it gives, design 12j.
                # His package's c_yoko.col isn't named. His whip art, p_wp74.opd (one page), is the template's)
                "stand_ins": dict({"dlc:13/data/opd/player/ric/P_0S_RIC.OPD": "data/opd/player/chost/p_body.opd",
                                   "dlc:13/data/opd/player/ric/c_0s_ric.col": "data/opd/player/chost/C_0S_RIC.COL",
                                   "dlc:13/data/sound/VX_RICHTER.xsb": "data/sound/VX_CH.xsb",
                                   "dlc:13/data/sound/VX_RICHTER.xwb": "data/sound/VX_CH.xwb",
                                   "dlc:13/data/sound/VXJ_RICHTER.xsb": "data/sound/VXJ_CH.xsb",
                                   "dlc:13/data/sound/VXJ_RICHTER.xwb": "data/sound/VXJ_CH.xwb"},
                                  **{"dlc:13/data/opd/player/ric/s0_ri_%02x.csr" % k:
                                     "data/opd/player/chost/S0_RI_%02X.CSR" % k
                                     for k in list(range(0x0B)) + list(range(0x0C, 0x17)) + [0x19]},
                                  **{"dlc:13/data/opd/player/ric/SO_RI_%02X.csr" % k:
                                     "data/opd/player/chost/SO_RI_%02X.csr" % k for k in range(0x1A, 0x20)}),
                "needs_text": "the Richter Belmont DLC, package 13, is needed"},
    "axearmor": {"id": "charhost-axearmor13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cfd13",
                                                        "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cfe13",
                                                        "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cff13"),
                 "name": "Axe Armor Host Test 13", "title": "Axe Armor",
                 "weapon": None,   # (no equipment: Axe Armor starts with none and no table row has his bit 0x8000)
                 "text": None,
                 # (his body P_AXE_PL.OPD names its one page F_AXE_PL.CSR and palette c_axe_pl.col without a folder:
                 # they go beside the body, design 12j. No voice banks: his module names none)
                 "stand_ins": {"data/opd/player/axe_pl/P_AXE_PL.OPD": "data/opd/player/chost/p_body.opd",
                               "data/opd/player/axe_pl/F_AXE_PL.CSR": "data/opd/player/chost/F_AXE_PL.CSR",
                               "data/opd/player/axe_pl/c_axe_pl.col": "data/opd/player/chost/c_axe_pl.col"},
                 "needs_text": "the base game's Axe Armor files are needed"},
    "alucard": {"id": "charhost-alucard13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cf113",
                                                      "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cf213",
                                                      "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cf313"),
                "name": "Alucard Host Test 13", "title": "Alucard",
                "weapon": 0x9C,   # (156: past Jonathan's 0x9B; no official or pinned index)
                "text": None,     # (the template's: weapon 47's name and description in the base game's text)
                # (his body P_ARU_00.OPD names its 61 pages T_ARU_00-3C.CSR and palette C_X2BASE.COL without a folder,
                # in capitals: they go beside the body under those names, design 12j. His sword art, ar/P_ARSW00.OPD
                # published as wp/p_wp00.opd with T_ARSW01.CSR / C_ARSW01.COL, is the template's: host-weapon-art)
                "stand_ins": dict({"data/opd/player/aru/P_ARU_00.OPD": "data/opd/player/chost/p_body.opd",
                                   "data/opd/player/aru/C_X2BASE.COL": "data/opd/player/chost/C_X2BASE.COL",
                                   "data/sound/VX_ALUCARD.xsb": "data/sound/VX_CH.xsb",
                                   "data/sound/VX_ALUCARD.xwb": "data/sound/VX_CH.xwb",
                                   "data/sound/VXJ_ALUCARD.xsb": "data/sound/VXJ_CH.xsb",
                                   "data/sound/VXJ_ALUCARD.xwb": "data/sound/VXJ_CH.xwb"},
                                  **{"data/opd/player/aru/T_ARU_%02X.CSR" % k:
                                     "data/opd/player/chost/T_ARU_%02X.CSR" % k for k in range(0x3D)}),
                "needs_text": "the base game's Alucard files are needed"},
    "fuma": {"id": "charhost-fuma13", "uuids": ("7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cfa13",
                                                "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cfb13",
                                                "7c1e5a40-13c8-4d2e-9b0a-5f3e2d1cfc13"),
             "name": "Getsu Host Test 13", "title": "Getsu",
             "weapon": 0x9E,   # (158: past Yoko's 0x9D, 0x9F left to Axe Armor; no official or pinned index)
             # (the template's weapon 144 has its text in DLC 16's banks, not the base game's: the mod names it)
             "text": {"en": ["Host Sword", "Getsu's sword, borrowed by the\nseat test character."]},
             # (his body p_fuma.opd names its two pages and palette c_fuma.col without a folder: they go beside the
             # body, design 12j. He has no voice banks (his module names none). His sword art, p_wpad.opd from DLC
             # 16, is the template's: host-weapon-art)
             "stand_ins": dict({"dlc:16/data/opd/player/fuma/p_fuma.opd": "data/opd/player/chost/p_body.opd",
                                "dlc:16/data/opd/player/fuma/c_fuma.col": "data/opd/player/chost/c_fuma.col"},
                               **{"dlc:16/data/opd/player/fuma/f_fuma%02d.csr" % k:
                                  "data/opd/player/chost/f_fuma%02d.csr" % k for k in range(2)}),
             "needs_text": "the Getsu Fuma DLC, package 16, is needed"},
}
# (kept for callers of the Simon test character: its UUIDs and stand-ins under their earlier names)
MOD_UUID, CHAR_UUID, PKG_UUID = MODS["simon"]["uuids"]
STAND_INS = {k.split("/", 1)[1]: v for k, v in MODS["simon"]["stand_ins"].items()}


def _lua(template, native_off=()):
    off = (", native_off %s" % ",".join(native_off)).encode() if native_off else b""
    return (b'-- %s: the bare %s host on seat 13 (no moves of its own; design 10 H1)\n'
            b'hod.on("stage_start", function() hod.log("info", "%s: on the %s host, seat 13%s") end)\n' % (
                MODS[template]["id"].encode(), MODS[template]["title"].encode(), MODS[template]["id"].encode(),
                MODS[template]["title"].encode(), off))


LUA = _lua("simon")


def portrait():
    """A plain placeholder portrait (a grey figure on a dark blue ground, "13"): PNG bytes."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (400, 600), (20, 30, 60, 255))
    d = ImageDraw.Draw(im)
    d.ellipse((140, 60, 260, 190), fill=(190, 190, 200, 255))
    d.rectangle((120, 190, 280, 470), fill=(150, 150, 165, 255))
    d.rectangle((130, 470, 190, 590), fill=(120, 120, 135, 255))
    d.rectangle((210, 470, 270, 590), fill=(120, 120, 135, 255))
    d.text((185, 300), "13", fill=(255, 220, 60, 255))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def manifest(script=True, template="simon", read=None, native_off=()):
    """(manifest, its files) for the template's test character. read(game path): the game's files, for the equipment
    overlays' pins (equipment.bits_overlays); None leaves the overlays out (a manifest for the structure only).
    native_off: the template's native_off groups to list in the host entry (the behaviour block's check refuses
    others)."""
    import make_hodmods   # (the HarmonyRecomp v0.6.0 builds the HoD proxy runs behaviour mods on)
    from charhost import equipment, template as T
    spec = MODS[template]
    mod_uuid, char_uuid, pkg_uuid = spec["uuids"]
    t = T.load(template)
    native_off = list(native_off)
    lua = _lua(template, native_off) if script else b"-- %s: no script logic (the bare host)\n" % spec["id"].encode()
    equip = T.equipment(t) is not None   # (a template without equipment, Axe Armor's: no weapon row, no overlays)
    make = {DEF: {"kind": "def-clone", "params": {"from": {"host": template}, "seat": SEAT,
                                                  "fields": equipment.def_fields(t, spec["weapon"]) if equip else {}}},
            "data/menu/": {"kind": "nathan-menu-art", "params": {"files": {"nathan_menu_art.png": PORTRAIT},
                                                                 "seat": SEAT}}}
    if equip:
        make.update(equipment.package_make(t, SEAT, spec["weapon"], BUILT, spec["text"]))
    m = {"format": "hodmod", "format_version": 1, "uuid": mod_uuid, "id": spec["id"], "version": 2,
         "title": "Test character on the %s host (seat 13)%s" % (
             spec["title"], ", native_off " + ",".join(native_off) if native_off else ""),
         "summary": "A test character for HoD Tools' character host: plays as the bare %s host on seat 13 with "
                    "stand-in art and voice from your own %s files, and %s's starting weapon. For testing only." % (
                        spec["title"], spec["title"], spec["title"]),
         "author": "HoD Map Editor", "needs": ["packages", "behaviour", "file-overlay", "table-edit"],
         "builds": [{"name": n, "family": "harmonyrecomp", "tested": False}
                    for n in (make_hodmods.V060, make_hodmods.V060_SETUP)],
         "characters": [{"uuid": char_uuid, "name": spec["name"], "seat": SEAT, "package": "test13", "def": DEF}],
         "packages": [{"id": "test13", "uuid": pkg_uuid, "title": spec["name"], "built_package": BUILT,
                       "seat_names": True, "make": make}],
         "behaviour": {"api": 1, "scripts": [{"id": "test13", "lua": SCRIPT}], "families": ["harmonyrecomp"],
                       "characters": {"test13": {"character": char_uuid, "host": template, "scripts": ["test13"]}}}}
    if native_off:
        m["behaviour"]["characters"]["test13"]["native_off"] = native_off
    if read is not None and equip:
        m["overlays"] = equipment.bits_overlays(t, char_uuid, SEAT, read)
    return m, {SCRIPT: lua, PORTRAIT: portrait()}


def build(exe, script=True, template="simon", native_off=()):
    """(.hodmod bytes) from the game at exe (its own files: the stand-ins and the equipment tables)."""
    import make_hodmods
    from hodlib import hodmod
    read, _stack = make_hodmods.glyph_reader(exe)
    m, files = manifest(script, template, read, native_off)
    for src, dst in MODS[template]["stand_ins"].items():
        b = read(src)
        if b is None:
            raise SystemExit("%s is not in this game (%s)" % (src, MODS[template]["needs_text"]))
        files["files/packages/test13/" + dst] = b
    return hodmod.build_patch(m, files)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--template", choices=sorted(MODS), default="simon")
    ap.add_argument("--exe", default=gamefiles.EXE)
    ap.add_argument("--out", default=None, help="default work/charhost/<mod id>.hodmod")
    ap.add_argument("--no-script", action="store_true", help="the script does nothing at all")
    ap.add_argument("--native-off", default="", metavar="GROUP,...",
                    help="the template's native_off groups to turn off (e.g. spell,spell_charge for Charlotte's C7)")
    a = ap.parse_args(argv)
    native_off = [g.strip() for g in a.native_off.split(",") if g.strip()]
    from charhost import template as T
    groups = [g["group"] for g in T.load(a.template)["native_off"]]
    bad = [g for g in native_off if g not in groups]
    if bad or len(set(native_off)) != len(native_off):
        ap.error("--native-off: %s's groups, each once (%s)" % (a.template, ", ".join(groups)))
    out = a.out or os.path.join(REPO, "work", "charhost", MODS[a.template]["id"] + (
        "-nativeoff" if native_off else "") + ".hodmod")
    data = build(a.exe, not a.no_script, a.template, native_off)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "wb") as f:
        f.write(data)
    print("%s (%d bytes, sha256 %s)" % (out, len(data), hashlib.sha256(data).hexdigest()[:16]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
