"""SotN (PS1) sprites -> Harmony of Despair sprite files, for the Shield Rod and Familiars ports (CVHDmods).

Clean reimplementations of DanaCrysalis's converters, read from their source (never run):
  * mods/shield-rod/tools/shield_rod.py:92-176, 237-252   the Shield Rod weapon sprite      (rod_sprite)
  * mods/shield-rod/tools/build_shield_sotn.py:20-164      the 13 shield spells' art         (shield_spells)
  * mods/familiars/tools/familiar_art.py:58-338            the five familiars in P_ARU_00    (familiars)
Every output is made on the player's machine from two inputs: their own SotN USA disc (an opened hodlib.dumps.Ps1Disc,
or anything with read_file(path)) and their own HoD data folder (a callable read(rel) -> bytes, rel relative to the
game's data/ folder: folder_reader() makes one). The functions return {output file name: bytes} plus a frame map
where the Mod Loader's feature needs one; nothing is written. report() checks the outputs against Dana's sha256s.

Byte-exact with Dana: the files are written field for field the way their hodsprite.py writer does (records that are
not changed are copied as read, which is what that writer gives back for them).

The spell art needs the spell traces: the primitives SotN's shield spell code draws, tick by tick, recorded by running
that code (Dana: Unicorn, tools/trace_sotn_shields.py + trace_sotn_children.py; ours: hodlib/sotn_trace.py on
hodlib/r3000.py, the same 184 traces byte for byte, about 5 s). Which 128x128 cells become T_SF pages and which patch
frames the OPDs get depends on them. shield_spells() makes them from the disc unless it is given some (Traces: Dana's
layout, a folder or a zip, or the same dicts in memory). The palettes (C_ARSH00/01.COL), the notice page and every
page's pixels do not depend on them.

SotN formats used (all little-endian, from the disc):
  WEAPON0.BIN   slots of 0x7000 bytes: 0x4000 of 4bpp graphics (a 256x128 sheet, low nibble = left pixel), then
                0x3000 of overlay code/data loaded at 0x8017A000: sprite bank at 0x8017A040 (pointer list, entry 0
                empty, to (u16 count, 11 x s16 per part: flags, x, y, w, h, clut, tileset, left, top, right, bottom)),
                WeaponAnimation records (u32 pose lists, u32 hitbox table, u16 palette) and pose lists (u16:
                frame & 0x1FF, hitbox >> 9; 0xFFFF ends).
  F_GAME.BIN    33 VRAM blocks of 8 KB placed by DRA.BIN's x table at +0xC958 (32 s16); the 4bpp font page is block
                8 (128x128); palettes at +0x40000 (CLUT 0x100 first, 32 bytes each, 15-bit BGR).
  SERVANT/TT_00n.BIN, FT_00n.BIN   familiar overlays (loaded at 0x80170000: sprite part tables, CLUTs, animation
                tables) and their 4bpp texture banks (banks 0 and 1 side by side in a 256-wide sheet, bank 2 a 128
                page at +0x4000).
HoD formats: .col (0x20 header, 4096 x B,G,R,pad), .csr (0x230 header, 4bpp, HIGH nibble = left pixel), .opd (see
hodlib/sprites.py and hodlib/opd.py; section 2 textures 38-byte entries, section 3 frames 45 + 8/hitbox + 22/part,
section 4 animations 39 + 21/step).

Standard library only.
"""
import hashlib
import io
import json
import os
import struct
import zipfile

from . import ziputil
from . import opd as _opd
from . import txrc as _txrc

__all__ = ["SotnSpriteError", "folder_reader", "check_disc", "rod_sprite", "shield_spells", "familiars", "Traces",
           "build_all", "report", "check_inputs", "read_opd", "refuse_converted", "CONVERTED", "DANA_SHA256",
           "DANA_INPUT_SHA256", "DISC_SHA1"]


# (a sprite's palette name, its .col file's name: the slot holds 11 characters, or the template's own name if longer;
# romart refuses a longer .col name when a recipe is parsed)
PALETTE_NAME_MAX = 11


class SotnSpriteError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise SotnSpriteError(what)


# ------------------------------------------------------------------------------------------------ inputs

# SHA-1 of the USA disc files read here (WEAPON0/DRA as checked by Dana's shield_rod.py:58; the rest from the USA
# disc, recorded 2026-11-23).
DISC_SHA1 = {
    "SLUS_000.67": "54828d4e44ea9575f2a0917ff63def42a304abff",   # (its code runs in every spell trace)
    "BIN/WEAPON0.BIN": "b8dcd64f95d197d3f59ab3e46f67897ecdc477cb",
    "DRA.BIN": "2eac5f7162e77416166c2511c787995488f01c37",
    "BIN/F_GAME.BIN": "a88e8f88078fd42f7198bd6f3becbd0c798d5541",
    "SERVANT/TT_000.BIN": "82dd4ae1c4e3dc0fd483a49e5e4ab4fc5e25ada7",
    "SERVANT/FT_000.BIN": "43776ee1b830dd601e3fa06d7311152db15c7e1d",
    "SERVANT/TT_001.BIN": "326c9d2f9b9e2af678f5d63b30b31fba99ae75d4",
    "SERVANT/FT_001.BIN": "43776ee1b830dd601e3fa06d7311152db15c7e1d",
    "SERVANT/TT_002.BIN": "4589bb04fe475439c6d6e9b7273a8971ad859b4d",
    "SERVANT/FT_002.BIN": "53eb4ce6254a9e24a9067eb0a5311bc747ba0bc0",
    "SERVANT/TT_003.BIN": "b54466dec3923d43bd08d71bec688da252153984",
    "SERVANT/FT_003.BIN": "4dbfa3e913b17b8e76b5dc95357138fba1503ad2",
    "SERVANT/TT_004.BIN": "0f2ff898829ead77bb15545324c7b8958f9fb4e1",
    "SERVANT/FT_004.BIN": "081f59dbc1b475ec506f5b37743be01cd545a369",
}

# Dana's expected outputs: ShieldRodInstaller 1.5.2, resources/payload.json ("spell_assets" and "extras.outputs"),
# for HoD TU2 base files with the sha256s in "original_shields" / "extras.base_files". The rod sprite (package 19) has
# no recorded hash. Dana's 1.5.2 makes no T_SRFX pages (SHIELD_ROD_PORT.md E6: unreferenced, dropped).
DANA_SHA256 = {
    "C_ARFM.COL": "efc83d0cb7b8a1c034afe2faefb2a5353cb24cced116155a292505e31c5a7ac4",
    "C_ARSH00.COL": "5e8a0c5135327eedefa4b8130c36b1cab0bed8d02effda791b6c07ce49341372",
    "C_ARSH01.COL": "76dc21b9815ad2fe7e1a199a9a4c13f1fd9641ab4b7d7c7f82d2c1dac9f6ffe6",
    "P_ARSH00.OPD": "216ce209bbc61f5d3bf482e59189beebb328c1c4e253f5890e09b01e54bf0baf",
    "P_ARSH01.OPD": "97f8d9dd5077cc5cb458b9f799855fd50e4d172a86a6025524e15a13c772d87e",
    "P_ARSH02.OPD": "ddf92656b55a5789ec1061c4cc9fff4d4c9abe4415bd7f87a205e7cdd1adc6fb",
    "P_ARSH03.OPD": "7682fad89939ef1396dda9618ac560ab89241a84a49a03c24dc9f9d6c35e6d7d",
    "P_ARSH04.OPD": "fd2e1adaeb5fa626d362f293dfb0911eb9987750dfd12e98bd105ec9eb4cbb5d",
    "P_ARSH05.OPD": "d296f3587a2047b4f7a085a68693f6d65d4f252837c79eefc803a316acf78ef3",
    "P_ARSH06.OPD": "ed702ddfdb3ffb8f68a90c196c66f3cbc80fd30e3f23a1f89c26b5f1bca9d31c",
    "P_ARSH07.OPD": "d5bf6da1d4e79235eaad6b290fce50cfa2f77909fafdf82103291e3bb411b42a",
    "P_ARSH08.OPD": "762fdc7ee196e3ffac6e724934cae7ba45b32dab420dfcda3916afe8f9078387",
    "P_ARSH09.OPD": "5e71572b8d1be6f3f3c49b69cb482dad80342914d30baec3b18014079d776552",
    "P_ARSH0A.OPD": "89b4fbcde0a3daf0455f13d66baa0d1553f6d6fc3ee85fd7e1e19f1d3694701c",
    "P_ARSH0B.OPD": "80890aa42a1bbf113389468e81d194a90cfbc129df2b010f8aff466b3007df18",
    "P_ARU_00.OPD": "d56c4f1f293121e59fd576c48a4c0b2a1ed615107cd39de8f978c4487653f4a0",
    "T_ARFM01.CSR": "e386196fb993b34df2d6d7c5e3fbc1edf5a7dded15f55fb7abd85a4d9590d26b",
    "T_ARFM02.CSR": "990c6ac9b90b7cae0480371f1a27b9bdfb1f97fe8260dc5c91db0199fd6f31bc",
    "T_ARFM03.CSR": "62bd3981aaa0fb766e96aeac02ea3c3ced6b5a5b69b73ce652266aac8ab1b4c9",
    "T_ARFM04.CSR": "63585a816dd0ac4771ca42417c9102d0bd02cd051de21762bc24e3ecb7ae1281",
    "T_SF080.CSR": "19b6156d926ca7f33581d0bb955604b365f29e56151b6560317e925cc5054ba0",
    "T_SF083.CSR": "240418cb47281670bc78a20194652f5875fecbfb6d17203aca80b82d0b8084c0",
    "T_SF090.CSR": "9ac41053b6c6440ace2e259e7f6c33b0d4bd17bf3eb2586ecb59335267bc5f60",
    "T_SF093.CSR": "e3fcc1a960522eea5675c91f033cfac316d9656b24fe3da4381c7ad78b702348",
    "T_SF0A0.CSR": "cb9967376fb2b86096bac3bec883b90975b70cef1445a13e1302f41d567a5216",
    "T_SF0A1.CSR": "05fc3893c3ef90b79b82dc4995e30526ea14d67257fc8a782d6f232e55881b13",
    "T_SF0A3.CSR": "38461d82f0c85110a77450f760045ae383cd6e6429dd68640a407c4c5ae64513",
    "T_SF0B0.CSR": "7121ccf5d9a10193261984dcc9353937adc98bca58ed9284911ec5bea61107d6",
    "T_SF0B3.CSR": "7320cc46de7db008573547dc2a66de744f1f03c9914fa648c0759ec022e0236b",
    "T_SF170.CSR": "e8d30eaac49475aae46c469e02e6ba65abca5b2327ac8c91d1446e68332b0e68",
    "T_SF171.CSR": "42c81b2f5899c3b6b0f870ff2cd73ab8c411076216b1bd487e131e4697744a19",
    "T_SF173.CSR": "a6a66ba28dda3e68d5c34c22c02c2960d99ad7db900338d703aca26ba687d1cf",
    "T_SF180.CSR": "d86747a39f086a799b0da21efd3d5497b33c604140e594d1d72ac7dbc1ab52a1",
    "T_SF183.CSR": "96019af1520b6538aa6a108d28ba3b35635db88e67f90bf32622dbd05f509849",
    "T_SF190.CSR": "ae3e4fe1d87c076e553d30ccc015f0414a986ac4f7907d43f78c2bdfb66cd866",
    "T_SF193.CSR": "d589ff481dd2162cacfe985d4073871b673990c2612ddf6b34528b89f7a282b7",
    "T_SF1A0.CSR": "daac5cb43b14cb4791420dff72ea95965453b1f1498d8c8110b2e96f14d1417e",
    "T_SF1A3.CSR": "657ce9b7022d1d1f7d42575e17c0fa0320461299a96954725b8e1782605c2967",
    "T_SF1B0.CSR": "a3dc2b712a292def11e051becc715251c1519410fac040e907a34a85667f3b70",
    "T_SF1B3.CSR": "9edf3cdcc42ae64c65c0d6b0484703a3e7f507a82015b1cb9148e19fb481679c",
    "T_SF1C0.CSR": "7c13c830d7f7fb911954d194eb651d4acc42f9e295e1d0c4d6ef487f89c45f6c",
    "T_SF1C2.CSR": "a3e29aa5a607051b3c1831f905e5a9cb47b7818ae05619eb4459a5d1ad4c5a41",
    "T_SF1C3.CSR": "6171896fb795a6f1fbfb1715efd5f9bd8c2993652600db73743be7e23e824248",
    "T_SF1D0.CSR": "64f718fe64230281b6ca4f83f01be45657ab2cca0436c1a78681f5e6685a3226",
    "T_SF1D3.CSR": "38427f5f6d8ad82d96faee1081efdc67fbb2517b7817eaf64f6d4eb0dc121c50",
    "T_SF340.CSR": "3be724ec597110d75371cc51b797e7fda892327601652c8ab397e543247a99e2",
    "T_SF343.CSR": "785a9ac78b4fec3dccde370c108947276c8fe97f4c7d814372a49306074facd2",
    "T_SF3A3.CSR": "785a9ac78b4fec3dccde370c108947276c8fe97f4c7d814372a49306074facd2",
    "T_SFNOTICE.CSR": "dbb6decc991eb9288a7f7a9cd8beebd9b5691557aa8f782ea375968fc3c135df",
}


# The HoD inputs (relative to data/) Dana's outputs were made from: TU2 base files ("original_shields" and
# "extras.base_files" of the same payload), plus the rod sprite's and shield table's inputs, recorded from the TU2
# dev game 2026-11-23 (the same in a fresh v0.6.0 install). Other inputs give other (still valid) outputs.
DANA_INPUT_SHA256 = {
    "opd/player/aru/C_X2BASE.COL": "92afa773351d18c9b4a94643dff2c46074fc2c68c3890690f331d73a6e617811",
    "opd/player/aru/P_ARU_00.OPD": "15603f34e72657ba57bb39788c4999332ad0948d1f5aaf42ac6f6728bcad0115",
    "opd/player/aru/T_ARU_00.CSR": "5b775b7782de616f2e38ea49970f6dd3e88341a52a647c26bcf70205fb0c96d1",
    "opd/weapon/ar/C_ARSH00.COL": "8973cb0e594f0e5565c7c5ac49855fc58506ca60034fb73e4cd2162ee6a678e6",
    "opd/weapon/ar/C_ARSH01.COL": "282324a955b61cf765a882eee3270a1c14ebc85b90992022445b830499a59787",
    "opd/weapon/ar/P_ARSH00.OPD": "5d85fdc8b332a066e4f3de09cfa12fab883e1e483f98c0f561317ee83168f5ed",
    "opd/weapon/ar/P_ARSH01.OPD": "b3f43f2e0ad2a54d9050bbf40628d1cb50e04f0a7454d592885885ddacc32dd2",
    "opd/weapon/ar/P_ARSH02.OPD": "7584b9974ecbf4f233376d05437ecca39b2d2a839682528cb009b8db481cd056",
    "opd/weapon/ar/P_ARSH03.OPD": "0ff2ac7293b27bdfe3ef673dfc70fbbdc6a5274b9067505c47b43268df92eea2",
    "opd/weapon/ar/P_ARSH04.OPD": "36a9eab0ac524ccea38af2bdd6b5b9ceb7687eaef90287871ce61874c4849d74",
    "opd/weapon/ar/P_ARSH05.OPD": "a2fdfa7acddb8c9c08367dc48a0cd9e8f50593b63c405fd5a7d7e8015c028723",
    "opd/weapon/ar/P_ARSH06.OPD": "a1d2120167d089e3b674b8a0b3bd2623f16fd99d4ea36b6e385701e9d65964ca",
    "opd/weapon/ar/P_ARSH07.OPD": "3665b172878fbc172d2ae7e1fdf325b8dc63a065b203bfce1df47c4d0b4c3ebe",
    "opd/weapon/ar/P_ARSH08.OPD": "6860c07c055b673389d2459f2de8d2d5e32358a1d7b3a19e9a565af2e77a2bc3",
    "opd/weapon/ar/P_ARSH09.OPD": "8c40b77e6119eef1d5d384edb4b5717465e20fdba09931ecbd2c97403cad20ad",
    "opd/weapon/ar/P_ARSH0A.OPD": "74e4dd81d66c50f0480614adaf715897dbc94a884031abb368a16ce425759d7c",
    "opd/weapon/ar/P_ARSH0B.OPD": "489cdc2fd3915074e0da83e8233bddf620ea6169ebc0a18393b3d9a2a7c4917c",
    "opd/weapon/ar/P_ARSW04.OPD": "f808cf4c0e7768cc29d2396c88e629ea438bd98a8e0ae74e5b3e72b3300253f3",
    # (the shields' first pages: their 0x230-byte headers go into every T_SF page and T_SFNOTICE)
    "opd/weapon/ar/T_ARSH00.CSR": "3be724ec597110d75371cc51b797e7fda892327601652c8ab397e543247a99e2",
    "opd/weapon/ar/T_ARSH01.CSR": "19b6156d926ca7f33581d0bb955604b365f29e56151b6560317e925cc5054ba0",
    "opd/weapon/ar/T_ARSH02.CSR": "9ac41053b6c6440ace2e259e7f6c33b0d4bd17bf3eb2586ecb59335267bc5f60",
    "opd/weapon/ar/T_ARSH03.CSR": "cb9967376fb2b86096bac3bec883b90975b70cef1445a13e1302f41d567a5216",
    "opd/weapon/ar/T_ARSH04.CSR": "7121ccf5d9a10193261984dcc9353937adc98bca58ed9284911ec5bea61107d6",
    "opd/weapon/ar/T_ARSH05.CSR": "e8d30eaac49475aae46c469e02e6ba65abca5b2327ac8c91d1446e68332b0e68",
    "opd/weapon/ar/T_ARSH06.CSR": "d86747a39f086a799b0da21efd3d5497b33c604140e594d1d72ac7dbc1ab52a1",
    "opd/weapon/ar/T_ARSH07.CSR": "ae3e4fe1d87c076e553d30ccc015f0414a986ac4f7907d43f78c2bdfb66cd866",
    "opd/weapon/ar/T_ARSH08.CSR": "daac5cb43b14cb4791420dff72ea95965453b1f1498d8c8110b2e96f14d1417e",
    "opd/weapon/ar/T_ARSH09.CSR": "a3dc2b712a292def11e051becc715251c1519410fac040e907a34a85667f3b70",
    "opd/weapon/ar/T_ARSH0A.CSR": "7c13c830d7f7fb911954d194eb651d4acc42f9e295e1d0c4d6ef487f89c45f6c",
    "opd/weapon/ar/T_ARSH0B.CSR": "64f718fe64230281b6ca4f83f01be45657ab2cca0436c1a78681f5e6685a3226",
    "opd/weapon/ar/T_ARSW03.CSR": "19e3ba62479beb915da1409a54acc4d7e8342f718d81a315af43de247267df7a",
    "player/weaponset.dat": "5e16c45739fee354e9c3e11eae4508a58faf8769da0a84ff1814c8b01a0a2c1b",
    "text/textres_en.txrc": "472be5b07ba44245ccacc12c66d7ba77fda9267f0ca7717131dd5a0a5aa9f1c0",
}


def check_inputs(read):
    """{data/ path: True (as Dana's) / False (differs) / None (missing)} for DANA_INPUT_SHA256."""
    out = {}
    for rel, h in sorted(DANA_INPUT_SHA256.items()):
        try:
            out[rel] = hashlib.sha256(read(rel)).hexdigest() == h
        except (SotnSpriteError, OSError):
            out[rel] = None
    return out


def folder_reader(data_dir):
    """read(rel) over a HoD data/ folder (rel like "opd/weapon/ar/P_ARSH00.OPD"); names are matched without case."""
    def read(rel):
        p = os.path.join(data_dir, *rel.split("/"))
        if not os.path.isfile(p):
            folder, name = os.path.split(p)
            hit = [n for n in (os.listdir(folder) if os.path.isdir(folder) else []) if n.upper() == name.upper()]
            _need(hit, "%s is not in the game's data folder" % rel)
            p = os.path.join(folder, hit[0])
        with open(p, "rb") as f:
            return f.read()
    return read


def _disc_get(disc, path):
    b = disc.read_file(path) if hasattr(disc, "read_file") else disc.get(path)
    _need(isinstance(b, (bytes, bytearray)), "%s is not on the disc" % path)
    return b


def check_disc(disc, names=None):
    """{disc file: bytes} of the files a converter reads, each checked against the USA release's SHA-1."""
    out = {}
    for name in names or DISC_SHA1:
        b = _disc_get(disc, name)
        _need(hashlib.sha1(b).hexdigest() == DISC_SHA1[name], "%s differs from the SotN USA release" % name)
        out[name] = b
    return out


# ------------------------------------------------------------------------------------------------ HoD files

CSR_HEADER = 0x230


def csr_bytes(header, w, h, px):
    """A 4-bit .csr: header (0x230 bytes, w/h at 0x20 set), then pixels (HIGH nibble = left pixel)."""
    _need(len(header) >= CSR_HEADER, "short page header")
    _need(len(px) == w * h and w * h % 2 == 0, "page pixel count")
    _need(header[0x24] != 1, "8-bit page header")
    hdr = bytearray(header[:CSR_HEADER])
    struct.pack_into(">HH", hdr, 0x20, w, h)
    return bytes(hdr) + bytes((px[i] << 4) | px[i + 1] for i in range(0, len(px), 2))


def csr_pixels(data):
    """(w, h, pixels) of a 4-bit .csr."""
    w, h = struct.unpack_from(">HH", data, 0x20)
    out = []
    for b in data[CSR_HEADER:CSR_HEADER + w * h // 2]:
        out += (b >> 4, b & 15)
    return w, h, out


def col_entries(data):
    """(header, 4096 x [b, g, r, pad] lists) of a .col."""
    _need(len(data) >= 0x20 + 4096 * 4, "short palette file")
    return data[:0x20], [list(data[0x20 + 4 * i:0x24 + 4 * i]) for i in range(4096)]


COL_DEPTH = {2: 31, 1: 63, 0: 255}      # .col header byte 0x1F -> channel maximum


def col_top(header, what="palette file"):
    """The channel maximum of a .col header (31, 63 or 255)."""
    _need(len(header) >= 0x20 and header[0x1F] in COL_DEPTH, "%s: unknown colour depth" % what)
    return COL_DEPTH[header[0x1F]]


def col_bytes(header, entries):
    """Written as Dana's write_col does: the header, then exactly 4096 entries (B, G, R, pad)."""
    top = col_top(header)
    out = bytearray(header)
    for e in entries:
        _need(max(e[:3]) <= top, "palette channel above %d" % top)
        out += bytes(e)
    return bytes(out)


def _bgr15(c, top=31):
    """[b, g, r, 0] for a PS1 15-bit colour (bit 15, the STP bit, is dropped), scaled to the file's depth."""
    return [(c >> 10 & 31) * top // 31, (c >> 5 & 31) * top // 31, (c & 31) * top // 31, 0]


def texture_entry(name, w=128, h=128, flag=1):
    """A new 38-byte page entry, as Dana's Texture.encode writes one."""
    raw = name.encode("ascii")
    _need(len(raw) <= 32, "page name too long")
    return bytes([len(raw)]) + raw.ljust(32, b"\0") + struct.pack(">HHB", w, h, flag)


def frame_record(head, hitboxes, parts):
    """A frame record: the 45-byte head (counts at +39 set), s16 x4 hitboxes, then 22-byte parts
    (x, y, page, u, v, w, h, flags; 6-byte tail)."""
    h = bytearray(head[:45])
    struct.pack_into(">HH", h, 39, len(hitboxes), len(parts))
    out = bytes(h) + b"".join(struct.pack(">hhhh", *b) for b in hitboxes)
    for p in parts:
        x, y, page, u, v, w, hh, flags = p[:8]
        tail = p[8] if len(p) > 8 else bytes(6)
        out += struct.pack(">hhHHHHHH", x, y, page, u, v, w, hh, flags) + tail
    return out


def anim_record(head, steps):
    """An animation record: the 39-byte head (step count at +33 set), then (frame, delay, 17-byte tail) steps."""
    h = bytearray(head[:39])
    struct.pack_into(">H", h, 33, len(steps))
    return bytes(h) + b"".join(struct.pack(">HH", f, d) + t for f, d, t in steps)


def anim_steps(rec):
    """[(frame, delay, 17-byte tail)] of an animation record."""
    n = struct.unpack_from(">H", rec, 33)[0]
    return [struct.unpack_from(">HH", rec, 39 + 21 * k) + (rec[43 + 21 * k:60 + 21 * k],) for k in range(n)]


class OpdDoc:
    """A sprite definition held as its sections and raw records (hodlib/opd.py reads the records), written back the
    way Dana's hodsprite.write_opd does: records not changed come out byte for byte."""

    def __init__(self, data):
        try:
            self._parse(data)
        except SotnSpriteError:
            raise
        except (struct.error, IndexError, ValueError, TypeError) as e:     # (another version's or a damaged file)
            raise SotnSpriteError("not a sprite file this converter can read (%s)" % e) from None

    def _parse(self, data):
        _need(data[:2] in (b"\x03t", b"\x00\x04"), "not an opd file")
        secs = _opd.sections(data)
        _need(len(secs) == 5, "unexpected sprite file (%d sections)" % len(secs))
        for i in range(4):
            _need(secs[i][0] + secs[i][1] == secs[i + 1][0], "sections not back to back")
        _need(secs[4][0] + secs[4][1] == len(data), "last section does not end the file")
        body = [data[o:o + s] for o, s in secs]
        self.head = data[:secs[0][0]]
        self.size_extra = len(data) - struct.unpack_from(">I", data, 0x20)[0]
        self.info, self.palette_block = body[0], body[1]
        tex = body[2]
        n = struct.unpack_from(">H", tex, 0)[0]
        _need(len(tex) == 16 + 38 * n, "page list size")
        self.tex_head = tex[:16]
        self.textures = [tex[16 + 38 * i:54 + 38 * i] for i in range(n)]
        self.frames_head, self.anims_head = body[3][:16], body[4][:16]
        self.frames = _opd.records(data, "frame")
        self.anims = _opd.records(data, "anim")
        self.palette, self.texture_names()          # (names readable)
        for rec in self.frames:
            _need(len(rec) >= 45, "short frame record")
            nh, np_ = struct.unpack_from(">HH", rec, 39)
            _need(len(rec) >= 45 + 8 * nh + 22 * np_, "short frame record")
        for rec in self.anims:
            _need(len(rec) >= 39 and len(rec) >= 39 + 21 * struct.unpack_from(">H", rec, 33)[0],
                  "short animation record")

    @property
    def palette(self):
        n = self.palette_block[5]
        return self.palette_block[6:6 + n].decode("ascii")

    @palette.setter
    def palette(self, name):
        """As Dana's setter: the new length, the name, zeros over the rest of the old name."""
        raw = name.encode("ascii")
        old = self.palette_block[5]
        _need(len(raw) <= max(old, PALETTE_NAME_MAX), "palette name longer than the slot")
        b = bytearray(self.palette_block)
        b[5] = len(raw)
        b[6:6 + max(old, len(raw))] = raw.ljust(max(old, len(raw)), b"\0")
        self.palette_block = bytes(b)

    def texture_names(self):
        return [t[1:1 + t[0]].decode("ascii") for t in self.textures]

    def frame_head(self, i):
        return self.frames[i][:45]

    def frame_parts(self, i):
        """[(x, y, page, u, v, w, h, flags)] of frame i."""
        rec = self.frames[i]
        nh, np_ = struct.unpack_from(">HH", rec, 39)
        at = 45 + 8 * nh
        return [struct.unpack_from(">hhHHHHHH", rec, at + 22 * k) for k in range(np_)]

    def to_bytes(self):
        tex = bytearray(self.tex_head)
        struct.pack_into(">H", tex, 0, len(self.textures))
        tex += b"".join(self.textures)
        fr = bytearray(self.frames_head)
        struct.pack_into(">H", fr, 0, len(self.frames))
        fr += b"".join(self.frames)
        an = bytearray(self.anims_head)
        struct.pack_into(">H", an, 0, len(self.anims))
        an += b"".join(self.anims)
        out = bytearray(self.head)
        table = []
        for s in (self.info, self.palette_block, bytes(tex), bytes(fr), bytes(an)):
            table.append((len(out), len(s)))
            out += s
        struct.pack_into(">I", out, 0x20, len(out) - self.size_extra)
        for i, (o, n) in enumerate(table):
            struct.pack_into(">II", out, 0x24 + 8 * i, o, n)
        return bytes(out)


def read_opd(read, rel):
    """OpdDoc of the game's data/ file rel; errors name the file."""
    data = read(rel)
    try:
        return OpdDoc(data)
    except SotnSpriteError as e:
        raise SotnSpriteError("%s: %s" % (rel, e)) from None


CONVERTED = "already has the mod's frames: use the game's own file"


def _plain_name(name, ext=None, prefix=""):
    """A plain file name as the game's sprite pages and palettes have: letters, digits and _ then .EXT (when given,
    that extension; prefix: its start, as C_ for palettes). No folder part, no device name."""
    import re
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,40}\.[A-Za-z0-9]{1,4}", name):
        return False
    if ext and not name.upper().endswith(ext.upper()):
        return False
    if prefix and not name.upper().startswith(prefix.upper()):
        return False
    return name.split(".")[0].upper() not in ("CON", "PRN", "AUX", "NUL") and \
        not re.fullmatch(r"(COM|LPT)[0-9]", name.split(".")[0].upper())


def refuse_converted(doc, rel, page_prefixes, palette=None):
    """Refuse a sprite file a mod's installer already converted in place (it lists the mod's pages or palette)."""
    names = [n.upper() for n in doc.texture_names()]
    done = any(n.startswith(p) for n in names for p in page_prefixes) or \
        (palette is not None and doc.palette.upper() == palette.upper())
    _need(not done, "%s %s" % (rel, CONVERTED))


def _nibbles_low_first(data):
    out = []
    for b in data:
        out += (b & 15, b >> 4)
    return out


# ------------------------------------------------------------------------------------------------ SotN weapons

WEAPON_BASE = 0x8017A000          # weapon overlay load address
SLOT_SIZE, GFX_SIZE, CODE_SIZE = 0x7000, 0x4000, 0x3000
ROD = {"slot": 7, "animations": 0x8017AC28, "count": 1, "sprite_id": 0x1B}
# The native HoD club sprites HoD made from SotN slots (Dana's --validate): name -> slot spec.
NATIVE_CLUBS = {"P_ARSW04.OPD": {"slot": 2, "animations": 0x8017ABC4, "count": 1},   # Mace
                "P_ARSW03.OPD": {"slot": 4, "animations": 0x8017B2F4, "count": 2},   # Holy Rod
                "P_ARSW07.OPD": {"slot": 6, "animations": 0x8017ABC4, "count": 1}}   # Moon Rod
MACE_SPRITE, CLUB_PALETTE, ROD_PAGE_HEADER = "P_ARSW04.OPD", "C_ARSW03.COL", "T_ARSW03.CSR"
AR = "opd/weapon/ar/"


class WeaponSlot:
    """One slot of WEAPON0.BIN: graphics and overlay code/data."""

    def __init__(self, weapon0, n):
        _need(len(weapon0) >= (n + 1) * SLOT_SIZE, "WEAPON0.BIN too short for slot %d" % n)
        self.n = n
        self.gfx = weapon0[n * SLOT_SIZE:n * SLOT_SIZE + GFX_SIZE]
        self.code = weapon0[n * SLOT_SIZE + GFX_SIZE:(n + 1) * SLOT_SIZE]

    def u16(self, a):
        return struct.unpack_from("<H", self.code, a - WEAPON_BASE)[0]

    def u32(self, a):
        return struct.unpack_from("<I", self.code, a - WEAPON_BASE)[0]

    def frames(self, table=0x8017A040):
        """Sprite bank: [[(flags, x, y, w, h, clut, tileset, left, top, right, bottom), ...] per frame]."""
        ptrs, a, first = [], table, None
        while first is None or a < first:
            p = self.u32(a)
            a += 4
            ptrs.append(p)
            if p:
                first = p if first is None else min(first, p)
        out = []
        for p in ptrs[1:]:
            n = self.u16(p)
            out.append([struct.unpack_from("<11h", self.code, p + 2 + 0x16 * k - WEAPON_BASE) for k in range(n)])
        return out

    def animations(self, at, count):
        """[(palette, [pose list, ...], hitbox table)] from WeaponAnimation records; a pose list is [(frame, hitbox)]."""
        out = []
        for k in range(count):
            rec = at + 16 * k
            lists_at, props, palette = self.u32(rec), self.u32(rec + 4), self.u16(rec + 8)
            lists, i = [], 0
            while i < 7 and WEAPON_BASE < self.u32(lists_at + 4 * i) < WEAPON_BASE + CODE_SIZE:
                q, seq = self.u32(lists_at + 4 * i), []
                while self.u16(q) != 0xFFFF:
                    v = self.u16(q)
                    seq.append((v & 0x1FF, (v >> 9) & 0x7F))
                    q += 2
                lists.append(seq)
                i += 1
            out.append((palette, lists, props))
        return out

    def hitbox(self, props, index):
        return struct.unpack_from("<4b", self.code, props + 4 * index - WEAPON_BASE)

    def sheet(self):
        """The slot's 256x128 sheet as rows of palette indices."""
        px = _nibbles_low_first(self.gfx)
        return [px[y * 256:(y + 1) * 256] for y in range(128)]

    def page(self, half):
        """128x128 page: the left (0) or right (1) half of the sheet, as a flat pixel list."""
        out = []
        for y in range(128):
            out += _nibbles_low_first(self.gfx[y * 128 + half * 64:y * 128 + half * 64 + 64])
        return out


def convert_weapon(slot, spec, template, texture_names):
    """A HoD weapon sprite from a SotN weapon slot, shaped like `template` (an OpdDoc) -> (OpdDoc, pages used).
    The rules HoD itself used (Dana's shield_rod.py:11-20): SotN frame n -> HoD frame n - 1; part (x, y) ->
    (x + 32, y + 31), parts in reverse order; clut c -> HoD palette c + the slot's palette offset; flag bit 1 -> HoD
    flip 0x02; hitbox (cx, cy, w, h) -> (cx + 32 - w, cy + 31 - h, 2w, 2h); pose list i + 1 -> HoD animation i."""
    frames, anims = slot.frames(), slot.animations(spec["animations"], spec["count"])
    hit = {}
    for palette, lists, props in anims:
        for seq in lists:
            for f, h in seq:
                if f and (f - 1) not in hit and h:
                    cx, cy, w, hh = slot.hitbox(props, h)
                    if w or hh:
                        hit[f - 1] = (cx + 32 - w, cy + 31 - hh, 2 * w, 2 * hh)
    palette = anims[0][0]
    _need(all(a[0] == palette for a in anims), "one palette offset per sprite")
    _need(template.frames and template.anims, "the template sprite has no frames or no animations")
    head = template.frame_head(0)
    out_frames, pages = [], set()
    for i, parts in enumerate(frames):
        hp = []
        for flags, x, y, w, h, clut, _tileset, left, top, _right, _bottom in reversed(parts):
            page = left // 128
            pages.add(page)
            hp.append((x + 32, y + 31, page, left - 128 * page, top, w, h, ((clut + palette) << 8) | (flags & 2)))
        out_frames.append(frame_record(head, [hit[i]] if i in hit else [], hp))
    hod_lists = [seq for _, lists, _ in anims for seq in lists[1:7]]
    _need(len(hod_lists) == 6 * len(anims), "expected seven pose lists per animation")
    tanims = [(rec[:39], anim_steps(rec)) for rec in template.anims]
    by_len = {}
    for a in tanims:
        by_len[len(a[1])] = a
    out_anims, last = [], 0
    for i, seq in enumerate(hod_lists):
        if i < len(tanims) and len(tanims[i][1]) == len(seq):
            tpl = tanims[i]
        else:
            tpl = by_len.get(len(seq), tanims[0])
        steps = []
        for k, (f, _) in enumerate(seq):
            src = tpl[1][min(k, len(tpl[1]) - 1)]
            steps.append((f - 1, src[1], src[2]))
            last = max(last, f - 1)
        ahead = tpl[0] if i < len(tanims) else tanims[i % len(tanims)][0]
        out_anims.append(anim_record(ahead, steps))
    _need(pages and max(pages) < len(texture_names), "parts use pages %s" % sorted(pages))
    sp = OpdDoc(template.to_bytes())
    sp.frames = out_frames[:last + 1]            # HoD drops unused trailing frames
    sp.anims = out_anims
    sp.textures = [texture_entry(n) for n in texture_names[:max(pages) + 1]]
    return sp, sorted(pages)


def rod_sprite(disc, read, sprite_id=ROD["sprite_id"]):
    """The Shield Rod's sprite (package 19 files): {"P_ARSW1B.OPD", "T_ARSW1B.CSR"[, "T_ARSW1BB.CSR"]: bytes}.
    WEAPON0 slot 7, shaped like HoD's Mace (P_ARSW04.OPD, palette C_ARSW03.COL); page header from T_ARSW03.CSR."""
    weapon0 = check_disc(disc, ["BIN/WEAPON0.BIN"])["BIN/WEAPON0.BIN"]
    slot = WeaponSlot(weapon0, ROD["slot"])
    template = read_opd(read, AR + MACE_SPRITE)
    _need(template.palette == CLUB_PALETTE, "%s names %s, not %s" % (MACE_SPRITE, template.palette, CLUB_PALETTE))
    names = ["T_ARSW%02X.CSR" % sprite_id, "T_ARSW%02XB.CSR" % sprite_id]
    sp, used = convert_weapon(slot, ROD, template, names)
    hdr = read(AR + ROD_PAGE_HEADER)[:CSR_HEADER]
    out = {names[p]: csr_bytes(hdr, 128, 128, slot.page(p)) for p in used}
    out["P_ARSW%02X.OPD" % sprite_id] = sp.to_bytes()
    return out


def validate_clubs(disc, read):
    """Rebuild HoD's native club sprites (Mace, Holy Rod, Moon Rod) from their SotN slots, as Dana's --validate does:
    -> {name: {"frames", "wrong", "anims_match", "page_match", "hitbox_retouches"}} (Moon Rod skipped when the game
    has no P_ARSW07). HoD retouched some palettes and hitboxes (by 1 px) by hand: those are counted, not failed."""
    weapon0 = check_disc(disc, ["BIN/WEAPON0.BIN"])["BIN/WEAPON0.BIN"]
    out = {}
    for name, spec in NATIVE_CLUBS.items():
        try:
            data = read(AR + name)
        except (SotnSpriteError, OSError):          # (not in this game: skipped)
            continue
        try:
            native = OpdDoc(data)
        except SotnSpriteError as e:
            raise SotnSpriteError("%s: %s" % (AR + name, e)) from None
        _need(native.textures, "%s has no pages" % (AR + name))
        slot = WeaponSlot(weapon0, spec["slot"])
        sp, _ = convert_weapon(slot, spec, native, native.texture_names())

        def geometry(doc, i):
            return [p[:7] + (p[7] & 0xFF,) for p in doc.frame_parts(i)]

        def boxes(doc, i):
            rec = doc.frames[i]
            nh = struct.unpack_from(">H", rec, 39)[0]
            return [struct.unpack_from(">hhhh", rec, 45 + 8 * k) for k in range(nh)]

        def near(a, b):
            return len(a) == len(b) and all(x[:2] == y[:2] and abs(x[2] - y[2]) <= 1 and abs(x[3] - y[3]) <= 1
                                            for x, y in zip(a, b))
        nf = len(sp.frames)
        wrong = [i for i in range(min(nf, len(native.frames)))
                 if geometry(sp, i) != geometry(native, i) or not near(boxes(sp, i), boxes(native, i))]
        if nf > len(native.frames):
            wrong.append(nf)
        retouch = sum(boxes(sp, i) != boxes(native, i) for i in range(min(nf, len(native.frames))))
        anims_ok = [[s[0] for s in anim_steps(a)] for a in sp.anims] == \
                   [[s[0] for s in anim_steps(a)] for a in native.anims]
        page = read(AR + native.texture_names()[0])
        page_ok = csr_pixels(page)[2] == slot.page(0)
        out[name] = {"frames": nf, "native_frames": len(native.frames), "wrong": wrong, "anims_match": anims_ok,
                     "page_match": page_ok, "hitbox_retouches": retouch}
    return out


# ------------------------------------------------------------------------------------------------ shield spells

SPELL_SHIELDS = ("Leather Shield", "Knight Shield", "Iron Shield", "Axe Knight Shield", "Herald Shield",
                 "Dark Shield", "Goddess Shield", "Shaman Shield", "Medusa Shield", "Skull Shield", "Fire Shield",
                 "Alucard Shield", "Alucart Shield")      # Dana's SPELL_ENUM order (HoD English names)
SPELL_SLOTS = (8, 9, 10, 11, 23, 24, 25, 26, 27, 28, 29, 52, 58)   # their SotN WEAPON0 slots, same order
SHIELD_CATEGORY, ALUCARD = 14, 2
NOTICE_PALETTE = 233
F_GAME_PALETTES = 0x40000
DRA_VRAM_X = 0xC958


def shield_items(read):
    """{HoD English shield name: (item id, Alucard sprite id ar/P_ARSH%02X)} from the player's base tables."""
    base = read("player/weaponset.dat")
    text = read("text/textres_en.txrc")
    _need(base[:4] == b"WEPN", "weaponset.dat is not a WEPN table")
    out = {}
    try:
        count = struct.unpack_from(">I", base, 8)[0]
        _need(len(base) >= 16 + 150 * count, "player/weaponset.dat: shorter than its %d rows" % count)
        names = _txrc.read(text)[1][0][0]
        for i in range(count):
            row = base[16 + 150 * i:16 + 150 * (i + 1)]
            if struct.unpack_from(">H", row, 0x0A)[0] == SHIELD_CATEGORY:
                out[names[struct.unpack_from(">I", row, 0x3C)[0]]] = (i + 0x33, row[0x54 + 4 * (ALUCARD - 1) + 3])
    except SotnSpriteError:
        raise
    except (struct.error, IndexError, KeyError, ValueError, TypeError) as e:
        raise SotnSpriteError("player/weaponset.dat or text/textres_en.txrc is not a version this converter "
                              "knows (%s)" % e) from None
    _need(set(out) == set(SPELL_SHIELDS), "unexpected shields in weaponset.dat: %s" % sorted(out))
    return out


def _boot_rects(dra):
    """Where F_GAME.BIN's 8 KB blocks lie in VRAM, in file order: [(x, y, width in words, height)]. 32 texture blocks of
    32 x 128, their x from DRA.BIN's table, two in the upper half of the texture rows (from 256) and two in the lower
    (from 384) in turn; then the 256 x 16 palette strip at (0, 240)."""
    columns = struct.unpack_from("<32h", dra, DRA_VRAM_X)
    rects = [(x, 384 if n % 4 >= 2 else 256, 32, 128) for n, x in enumerate(columns)]
    x, y, w, h = rects[26]
    rects[26] = (x, y + 1, w, h - 1)              # (this one starts a row lower and is a row shorter)
    return rects + [(0, 240, 256, 16)]


def common_vram(dra, f_game):
    """The 1024x512 VRAM (rows of u16) with F_GAME.BIN's blocks in place, as after the game's start."""
    vram = [[0] * 1024 for _ in range(512)]
    for n, (x, y, w, h) in enumerate(_boot_rects(dra)):
        _need(0 <= x and x + w <= 1024 and y + h <= 512, "VRAM block %d outside VRAM" % n)
        for r in range(h):
            vram[y + r][x:x + w] = struct.unpack_from("<%dH" % w, f_game, n * 8192 + r * w * 2)
    return vram


def _f_game_palette(f_game, clut):
    """[b, g, r, 0] x 16 of F_GAME CLUT `clut` (0x100 is the first one stored)."""
    return [_bgr15(c) for c in struct.unpack_from("<16H", f_game, F_GAME_PALETTES + (clut - 0x100) * 32)]


def notice_messages(f_game):
    """The six buff notices (ATK UP, DEF UP, ...) cut from SotN's font page (F_GAME block 8), each a list of 8 rows,
    every pixel doubled in width (Dana's build_shield_sotn.py:35-45)."""
    words = _nibbles_low_first(f_game[8 * 8192:9 * 8192])

    def phrase(pieces):
        rows = [[] for _ in range(8)]
        for piece in pieces:
            for r in range(8):
                if isinstance(piece, tuple):
                    x, end, y = piece
                    rows[r] += words[(y + r) * 128 + x:(y + r) * 128 + end]
                else:
                    rows[r] += [0] * piece
        return [[p for p in row for _ in (0, 1)] for row in rows]
    up = (36, 45, 93)
    protection = [(33, 72, 111), 4, (74, 91, 111), 8]
    return [phrase([(91, 120, 102), 4, up]), phrase([(60, 89, 102), 4, up]), phrase([(82, 127, 93), 4, up]),
            phrase(protection + [(93, 108, 111)]), phrase(protection + [(65, 94, 120)]),
            phrase(protection + [(110, 127, 111)])]


def notice_page(messages):
    """The 128x128 T_SFNOTICE page: message n in rows 16n..16n+7, its part past 128 px in rows 16n+8..16n+15."""
    page = [0] * (128 * 128)
    for n, rows in enumerate(messages):
        width = len(rows[0])
        for r in range(8):
            first = rows[r][:128]
            page[(n * 16 + r) * 128:(n * 16 + r) * 128 + len(first)] = first
            if width > 128:
                rest = rows[r][128:]
                page[(n * 16 + 8 + r) * 128:(n * 16 + 8 + r) * 128 + len(rest)] = rest
    return page


def spell_sheet(weapon0, slotno, vram):
    """The 256x256 sheet a spell samples: the shield slot's sheet over the rod's (slot 7), an 8x8 VRAM patch at
    (240, 128) and one opaque pixel at (255, 255) (Dana's build_shield_sotn.py:64-67). Rows of indices."""
    page = WeaponSlot(weapon0, slotno).sheet() + WeaponSlot(weapon0, ROD["slot"]).sheet()
    page = [list(r) for r in page]
    for r in range(8):            # qpage[8:16, 120:128]: VRAM words at x 896 + 30..31, rows 264..271
        for c in range(8):
            qx = 120 + c
            word = vram[256 + 8 + r][896 + qx // 4]
            page[128 + r][240 + c] = (word >> (4 * (qx % 4))) & 15
    page[255][255] = 1
    return page


def _cell_pixels(page, cell):
    y0, x0 = (cell // 2) * 128, (cell % 2) * 128
    out = []
    for r in range(128):
        out += page[y0 + r][x0:x0 + 128]
    return out


def prim_patch(raw, base_palette):
    """(cell, palette) of the patch frame a traced 52-byte primitive samples (Dana's patch(), keys only)."""
    clut, tpage = struct.unpack_from("<H", raw, 14)[0], struct.unpack_from("<H", raw, 26)[0]
    us = [raw[i] for i in (12, 24, 36, 48)]
    vs = [raw[i] for i in (13, 25, 37, 49)]
    x, y, w, h = min(us), min(vs), max(us) - min(us) + 1, max(vs) - min(vs) + 1
    pal = base_palette + clut - 0x110
    if clut == 0x19F:
        pal = 230
    elif clut == 0x15F:
        pal = 231
    elif clut == 0x190:
        x, y, w, h, pal = 240, 128, 8, 8, 232
    elif clut == 0 or tpage == 0:
        x, y, w, h, pal = 255, 255, 1, 1, 231
    _need(x // 128 == (x + w - 1) // 128 and y // 128 == (y + h - 1) // 128, "primitive crosses a 128 cell")
    _need(0 <= pal < 256, "primitive palette %d" % pal)
    return (y // 128) * 2 + x // 128, pal


def drawn_prims(trace):
    """The primitives of a trace that get drawn (Dana's export_frames: not mode bit 8, at least 3 distinct corners),
    as raw 52-byte records in order."""
    for f in trace["frames"]:
        for p in f["prims"]:
            raw = bytes.fromhex(p) if isinstance(p, str) else bytes(p)
            if struct.unpack_from("<H", raw, 50)[0] & 8:
                continue
            xy = {struct.unpack_from("<hh", raw, i) for i in (8, 20, 32, 44)}
            if len(xy) < 3:
                continue
            yield raw


TRACES_MAX = 256 << 20   # (bytes of traces in one zip: Dana's 57 files are a few MB)


class Traces:
    """Dana-layout spell traces: sotn_spell_traces/<slot:02>_<facing>.json and sotn_child_traces/<slot:02>_*.json
    (a folder holding them, possibly under modding/build/, or a zip of it). parent(slot, facing) and children(slot)
    give the decoded dicts; children come in Dana's order (sorted file names). from_dicts() takes the same data in
    memory (for the future ps1-mips-trace recipe)."""

    def __init__(self, files):
        self.files = files          # {"spell/08_0": loader, bytes or dict, "child/08_0_0": ...}

    @classmethod
    def open(cls, path):
        """path: a folder or a zip (a path or an open binary file). A zip is read whole and closed here."""
        files = {}
        if zipfile.is_zipfile(path):
            with ziputil.BoundedZip(path, TRACES_MAX) as z:
                for n in z.namelist():
                    if cls._key(n):
                        cls._add(files, n, z.read(n))
        else:
            _need(os.path.isdir(path), "%s: not a folder or a zip of spell traces" % path)
            for root, _dirs, names in os.walk(path):
                for name in sorted(names):
                    full = os.path.join(root, name)
                    cls._add(files, full, (lambda p=full: _read_file(p)))
        _need(files, "%s: no spell traces in it" % path)
        return cls(files)

    @staticmethod
    def _key(n):
        parts = n.replace("\\", "/").split("/")
        if len(parts) >= 2 and parts[-1].endswith(".json"):
            kind = {"sotn_spell_traces": "spell", "sotn_child_traces": "child"}.get(parts[-2])
            if kind:
                return "%s/%s" % (kind, parts[-1][:-5])
        return None

    @classmethod
    def _add(cls, files, n, loader):
        key = cls._key(n)
        if key:
            _need(key not in files, "two %s traces named %s.json (in different folders): give one set"
                  % tuple(key.split("/")))
            files[key] = loader

    @classmethod
    def from_dicts(cls, parents, children):
        """parents {(slot, facing): dict}; children {slot: [(file stem, dict), ...]}."""
        files = {"spell/%02d_%d" % k: v for k, v in parents.items()}
        for slot, items in children.items():
            for stem, d in items:
                files["child/" + stem] = d
        return cls(files)

    def _get(self, key):
        v = self.files[key]
        if callable(v):
            v = v()
        if isinstance(v, (bytes, bytearray, str)):
            try:
                v = json.loads(v)
            except ValueError as e:
                raise SotnSpriteError("%s trace %s is damaged (%s)" % tuple(key.split("/") + [e])) from None
        _need(isinstance(v, dict), "%s trace %s is not a trace" % tuple(key.split("/")))
        return v

    def parent(self, slot, facing):
        key = "spell/%02d_%d" % (slot, facing)
        _need(key in self.files, "spell trace %02d_%d missing" % (slot, facing))
        return self._get(key)

    def child_stems(self, slot):
        """The child trace names of a slot, in Dana's order (sorted)."""
        return sorted(k[6:] for k in self.files if k.startswith("child/%02d_" % slot))

    def children(self, slot):
        return [self._get("child/" + s) for s in self.child_stems(slot)]

    def checked(self, slot, code_sha256):
        """([facing 0 trace, facing 1 trace], [child traces in Dana's order]) of a shield slot, refused unless the set
        is whole and of this code: both spell traces, exactly the child routines sotn_trace.child_jobs(slot) names,
        every one made from code with this sha256 (so a partial or mixed set stops here)."""
        from .sotn_trace import child_jobs
        parents = []
        for facing in (0, 1):
            d = self.parent(slot, facing)
            _need(d.get("code_sha256") == code_sha256, "spell trace %02d_%d is not of this disc's code" % (slot, facing))
            _need(d.get("slot", slot) == slot and d.get("facing", facing) == facing,
                  "spell trace %02d_%d holds another trace (slot %r, facing %r)" % (slot, facing, d.get("slot"),
                                                                                   d.get("facing")))
            parents.append(d)
        want, have = sorted(j[0] for j in child_jobs(slot)), self.child_stems(slot)
        missing, extra = sorted(set(want) - set(have)), sorted(set(have) - set(want))
        _need(not missing and not extra, "child traces of slot %02d: %d of %d%s%s" % (
            slot, len(set(have) & set(want)), len(want), "; missing %s" % ", ".join(missing[:5]) if missing else "",
            "; not traced by this tool: %s" % ", ".join(extra[:5]) if extra else ""))
        kids = []
        for s in have:
            d = self._get("child/" + s)
            _need(d.get("code_sha256") == code_sha256, "child trace %s is not of this disc's code" % s)
            parts = s.split("_")
            _need(d.get("slot", slot) == slot and (len(parts) < 2 or d.get("facing", int(parts[1])) == int(parts[1])),
                  "child trace %s holds another trace (slot %r, facing %r)" % (s, d.get("slot"), d.get("facing")))
            kids.append(d)
        return parents, kids


def _read_file(path):
    with open(path, "rb") as f:
        return f.read()


def unconverted_shields(read):
    """Refuses, as shield_spells would, when a mod has put the frames into the shields' sprites already: asked before the disc's code is
    traced, which takes many seconds (Shield Rod is looked at beside Familiars, which is on, at every check of the mods)."""
    items = shield_items(read)
    for sid in sorted({items[name][1] for name in SPELL_SHIELDS}):
        rel = AR + "P_ARSH%02X.OPD" % sid
        refuse_converted(read_opd(read, rel), rel, ("T_SF",))


def shield_spells(disc, read, traces=None):
    """The shield spells' art: {"P_ARSH00..0B.OPD", "C_ARSH00/01.COL", "T_SF<slot><cell>.CSR"..., "T_SFNOTICE.CSR":
    bytes} and a frame map {shield name: {"slot", "sprite", "patch_frames", "notice_frames"}} (the frame numbers the
    feature's trace data refers to). Port of Dana's build_shield_sotn.py:30-164 (the trace header is not made here).
    traces: a Traces, or None to trace the disc's spell code now (hodlib/sotn_trace.py)."""
    disc_files = check_disc(disc, ["SLUS_000.67", "BIN/WEAPON0.BIN", "DRA.BIN", "BIN/F_GAME.BIN"])   # (before any
    # of its code is traced: another version or a patched disc stops here, by name)
    if traces is None:
        from . import sotn_trace
        traces = Traces.from_dicts(*sotn_trace.all_traces(disc))
    weapon0, f_game = disc_files["BIN/WEAPON0.BIN"], disc_files["BIN/F_GAME.BIN"]
    vram = common_vram(disc_files["DRA.BIN"], f_game)
    messages = notice_messages(f_game)
    npage = notice_page(messages)
    items = shield_items(read)
    sprites, cols, out, frame_map = {}, {}, {}, {}
    notice_header = None
    for name, slotno in zip(SPELL_SHIELDS, SPELL_SLOTS):
        sid = items[name][1]
        if sid not in sprites:
            rel = AR + "P_ARSH%02X.OPD" % sid
            sprites[sid] = sp = read_opd(read, rel)
            refuse_converted(sp, rel, ("T_SF",))
            _need(sp.textures and len(sp.frames) > 61 and sp.frame_parts(61),
                  "%s: no pages, or no frame 61 with parts (not the sprite this conversion is for)" % rel)
        sp = sprites[sid]
        _need(_plain_name(sp.palette, ".COL", "C_"), "%s names an odd palette %r" % (rel, sp.palette))
        _need(_plain_name(sp.texture_names()[0], ".CSR"), "%s names an odd page %r" % (rel, sp.texture_names()[0]))
        # The palette: the original file each time, rows 230-233 replaced (identical for every shield).
        hdr, pals = col_entries(read(AR + sp.palette))
        _need(col_top(hdr, sp.palette) == 31, "%s: not the 5-bit palette this conversion is for" % sp.palette)
        pals[230 * 16:231 * 16] = _f_game_palette(f_game, 0x19F)
        pals[231 * 16:232 * 16] = [[0, 0, 0, 0]] + [[31, 31, 31, 0]] * 15
        pals[232 * 16:233 * 16] = _f_game_palette(f_game, 0x190)
        ink = [[0, 0, 0, 0] for _ in range(16)]
        ink[4], ink[5] = [0, 31, 0, 0], [0, 28, 0, 0]
        pals[233 * 16:234 * 16] = ink
        cols[sp.palette] = col_bytes(hdr, pals)
        shield = WeaponSlot(weapon0, slotno)
        page = spell_sheet(weapon0, slotno, vram)
        texture_header = read(AR + sp.texture_names()[0])[:CSR_HEADER]
        notice_header = texture_header
        tiles, patch_ids = {}, {}
        f61 = sp.frame_head(61)
        base_palette = sp.frame_parts(61)[0][7] >> 8

        def tile_for(cell):
            if cell not in tiles:
                tex = "T_SF%02X%d.CSR" % (slotno, cell)
                tiles[cell] = len(sp.textures)
                sp.textures.append(texture_entry(tex))
                out[tex] = csr_bytes(texture_header, 128, 128, _cell_pixels(page, cell))
            return tiles[cell]

        def take(trace):
            try:
                raws = list(drawn_prims(trace))
            except (KeyError, TypeError, ValueError, struct.error) as e:
                raise SotnSpriteError("a spell trace of slot %02d is damaged (%s)" % (slotno, e)) from None
            for raw in raws:
                _need(len(raw) == 52, "a spell trace of slot %02d is damaged (primitive size)" % slotno)
                key = prim_patch(raw, base_palette)
                if key not in patch_ids:
                    cell, pal = key
                    head = bytearray(f61)
                    struct.pack_into(">hh", head, 33, 0, 0)
                    frame = len(sp.frames)
                    page_id = tile_for(cell)
                    sp.frames.append(frame_record(head, [], [(0, 0, page_id, 0, 0, 128, 128, pal << 8)]))
                    patch_ids[key] = frame
        code_sha = hashlib.sha256(shield.code).hexdigest()
        parents, kids = traces.checked(slotno, code_sha)     # (both facings, then the children in Dana's order)
        for data in parents + kids:
            take(data)
        # Every shield shows its own six notices from one shared page (one page entry per shield pass).
        notice_tex = len(sp.textures)
        sp.textures.append(texture_entry("T_SFNOTICE.CSR"))
        notice_ids = []
        for n, rows in enumerate(messages):
            width = len(rows[0])
            parts = []
            for cell, left in enumerate(range(0, width, 128)):
                parts.append((left, 0, notice_tex, 0, n * 16 + cell * 8, min(128, width - left), 8,
                              NOTICE_PALETTE << 8))
            head = bytearray(f61)
            struct.pack_into(">hh", head, 33, width // 2, 0)
            notice_ids.append(len(sp.frames))
            sp.frames.append(frame_record(head, [], parts))
        frame_map[name] = {"slot": slotno, "sprite": sid, "patch_frames": sorted(patch_ids.values()),
                           "notice_frames": notice_ids}
    out["T_SFNOTICE.CSR"] = csr_bytes(notice_header, 128, 128, npage)   # (last pass's header, as Dana's last write)
    out.update(cols)
    for sid, sp in sprites.items():
        out["P_ARSH%02X.OPD" % sid] = sp.to_bytes()
    return out, frame_map


# ------------------------------------------------------------------------------------------------ familiars

ARU = "opd/player/aru/"
OVERLAY_BASE = 0x80170000
PAGE = 128
GHOST_SLOT = 25
FAMILIAR_COL = "C_ARFM.COL"
FAMILIAR_PAGES = ("T_ARFM01.CSR", "T_ARFM02.CSR", "T_ARFM03.CSR", "T_ARFM04.CSR", "T_ARFM05.CSR", "T_ARFM06.CSR")
FAERIE_SLOTS = (30, 31)
FAERIE_ANIMS = (3, 4, 5, 11, 12, 14, 15, 16, 18, 41, 44)
GHOST_PARTS = 20
TRAIL_U, TRAIL_V, TRAIL_SLOT = 120, 120, 29
ORB_U, ORB_V = 112, 120


def servant_overlay(tt, ft):
    """(3 servant CLUTs, FT bank, [Ghost part dicts]) of a servant overlay (Dana's overlay())."""
    at = tt.find(struct.pack("<II", 0, OVERLAY_BASE + 0xC8))
    _need(at >= 0, "servant sprite-part table not found")
    table = struct.unpack_from("<34I", tt, at)
    last = table[32] - OVERLAY_BASE
    cluts = [struct.unpack_from("<16H", tt, last + 28 + 32 * k) for k in range(3)]
    _need(all(c[0] == 0 for c in cluts), "servant palettes not found after the sprite parts")
    parts = []
    for k in range(1, GHOST_PARTS + 1):
        p = table[k] - OVERLAY_BASE
        _need(struct.unpack_from("<h", tt, p)[0] == 1, "part %d has more than one piece" % k)
        _flags, x, y, w, h, clut, tileset, u0, v0, u1, v1 = struct.unpack_from("<11h", tt, p + 2)
        _need(tileset == 0 and (u1 - u0, v1 - v0) == (w, h) and u1 <= PAGE and v1 <= PAGE, "part %d shape" % k)
        _need(0 <= clut < 3, "part %d uses palette %d" % (k, clut))
        parts.append(dict(index=k, x=x, y=y, w=w, h=h, clut=clut, u=u0, v=v0))
    return cluts, parts


def texture_rect(ft, bank, u, v, w, h):
    """Pixels (bytes of indices) of a rectangle of a servant texture bank."""
    _need(0 <= u < u + w <= PAGE and 0 <= v < v + h <= PAGE, "texture rectangle outside its bank")
    offset, stride = (bank * 64, 128) if bank < 2 else (16384, 64)
    return bytes((ft[offset + row * stride + col // 2] >> (4 * (col & 1))) & 15
                 for row in range(v, v + h) for col in range(u, u + w))


def attacking_art(files):
    """Bat, Demon and Sword pieces as (x, y, palette slot, w, h, pixels) per frame, and their palettes."""
    bat, bat_tex = files["SERVANT/TT_000.BIN"], files["SERVANT/FT_000.BIN"]
    bat_frames = []
    for index in range(21, 31):
        at = struct.unpack_from("<I", bat, 0x40 + index * 4)[0] - OVERLAY_BASE
        count, _, x, y, w, h, clut, bank, u, v, u1, v1 = struct.unpack_from("<12h", bat, at)
        _need((count, clut, bank, u1 - u, v1 - v) == (1, 2, 0, w, h), "Bat part %d" % index)
        bat_frames.append([(x, y, 20, w, h, texture_rect(bat_tex, bank, u, v, w, h))])
    demon, demon_tex = files["SERVANT/TT_003.BIN"], files["SERVANT/FT_003.BIN"]
    demon_slots = (21, 27, 28)
    demon_frames = []
    for index in (*range(1, 6), *range(41, 53)):       # five wing poses, then three four-frame casts
        at = struct.unpack_from("<I", demon, 0x40 + index * 4)[0] - OVERLAY_BASE
        count = struct.unpack_from("<h", demon, at)[0]
        _need(3 <= count <= 4, "Demon part %d" % index)
        pieces = []
        for i in range(count):
            _, x, y, w, h, clut, bank, u, v, u1, v1 = struct.unpack_from("<11h", demon, at + 2 + i * 22)
            _need(0 <= clut < 3 and 0 <= bank < 3 and (u1 - u, v1 - v) == (w, h), "Demon piece")
            px = texture_rect(demon_tex, bank, u, v, w, h)
            if any(px):
                pieces.append((x, y, demon_slots[clut], w, h, px))
        demon_frames.append(list(reversed(pieces)))
    sword, sword_tex = files["SERVANT/TT_004.BIN"], files["SERVANT/FT_004.BIN"]
    sword_frames = [[(-12, -28, 94, 24, 56, texture_rect(sword_tex, 1, 40, 0, 24, 56))],
                    [(-12, -28, 94, 24, 56, texture_rect(sword_tex, 1, 64, 0, 24, 56))]]
    palettes = {20: struct.unpack_from("<16H", bat, 0x488), 94: struct.unpack_from("<16H", sword, 0x40)}
    palettes.update({slot: struct.unpack_from("<16H", demon, 0x1990 + i * 32) for i, slot in enumerate(demon_slots)})
    return {"Bat": bat_frames, "Demon": demon_frames, "Sword": sword_frames}, palettes


def shown_piece(ft, bank, flags, x, y, box):
    """(x, y, w, h, pixels) of a sprite piece as SotN shows it: box = its texture rectangle (u0, v0, u1, v1). The flags
    say which edge columns and rows of the texture are left out (0x10 left, 0x04 right, 0x20 top, 0x08 bottom) and
    whether the picture is turned over sideways (0x02) or upside down (0x01); what is left stays where it was, so the
    corner moves by the edge that ends up on its side."""
    u0, v0, u1, v1 = box
    columns = [int(bool(flags & bit)) for bit in (0x10, 0x04)]      # (texels off the left and the right)
    lines = [int(bool(flags & bit)) for bit in (0x20, 0x08)]        # (off the top and the bottom)
    w, h = u1 - u0 - sum(columns), v1 - v0 - sum(lines)
    px = texture_rect(ft, bank, u0 + columns[0], v0 + lines[0], w, h)
    across, down = (-1 if flags & 0x02 else 1), (-1 if flags & 0x01 else 1)
    rows = [px[at:at + w][::across] for at in range(0, w * h, w)]
    return x + columns[::across][0], y + lines[::down][0], w, h, b"".join(rows[::down])


def faerie_art(tt, ft):
    """(frames by SotN part number, palettes, animations) of the Faerie (TT_002), each piece as SotN shows it."""
    parts = [struct.unpack_from("<I", tt, 0x40 + 4 * k)[0] for k in range(126)]
    _need(parts[0] == 0 and all(OVERLAY_BASE < p < OVERLAY_BASE + len(tt) for p in parts[1:]), "Faerie part table")
    last = max(parts) - OVERLAY_BASE
    clut_at = (last + 2 + 22 * struct.unpack_from("<h", tt, last)[0] + 7) & ~7
    palettes = [struct.unpack_from("<16H", tt, clut_at + 32 * i) for i in range(4)]
    _need(all(p[0] == 0 for p in palettes), "Faerie palettes not found after her parts")
    table = None
    for at in range(clut_at, len(tt) - 8, 4):
        p = struct.unpack_from("<I", tt, at)[0]
        if OVERLAY_BASE < p < OVERLAY_BASE + len(tt) and struct.unpack_from("<I", tt, at + 4)[0] == p + 8 \
                and tt[p - OVERLAY_BASE:p - OVERLAY_BASE + 8] == bytes([1, 0, 1, 0, 0, 0, 0, 0]):
            table = at
            break
    _need(table is not None, "Faerie animation table not found")
    anims, todo = {}, list(FAERIE_ANIMS)
    while todo:
        k = todo.pop()
        if k in anims:
            continue
        at, steps = struct.unpack_from("<I", tt, table + 4 * k)[0] - OVERLAY_BASE, []
        while True:
            duration, part = struct.unpack_from("<hh", tt, at)
            at += 4
            steps.append((duration, part))
            if duration <= 0:
                break
            _need(len(steps) < 4096, "Faerie animation %d does not end" % k)
        if steps[-1][0] == -2:
            todo.append(steps[-1][1])
        anims[k] = steps
    frames = {}
    for part in sorted({p for steps in anims.values() for d, p in steps if d > 0 and p > 1}):
        at = parts[part] - OVERLAY_BASE
        pieces = []
        for i in range(struct.unpack_from("<h", tt, at)[0]):
            flags, x, y, w, h, clut, bank, u0, v0, u1, v1 = struct.unpack_from("<11h", tt, at + 2 + 22 * i)
            _need((u1 - u0, v1 - v0) == (w, h) and 0 <= clut < 2 and 0 <= bank < 3, "Faerie piece %d/%d" % (part, i))
            x, y, w, h, px = shown_piece(ft, bank, flags, x, y, (u0, v0, u1, v1))
            if any(px):
                pieces.append((x, y, FAERIE_SLOTS[clut], w, h, px))
        _need(pieces, "Faerie part %d is empty" % part)
        frames[part] = list(reversed(pieces))
    return frames, {FAERIE_SLOTS[i]: palettes[i] for i in range(2)}, anims


def crop_tile(piece):
    """The piece cut to its opaque pixels (position moved to match)."""
    x, y, slot, w, h, pixels = piece
    used = [(i % w, i // w) for i, pixel in enumerate(pixels) if pixel]
    left, top = min(u for u, _ in used), min(v for _, v in used)
    right, bottom = max(u for u, _ in used) + 1, max(v for _, v in used) + 1
    cropped = b"".join(pixels[row * w + left:row * w + right] for row in range(top, bottom))
    return x + left, y + top, slot, right - left, bottom - top, cropped


def pack_tiles(frames):
    """Distinct pieces packed into 128x128 pages on horizontal shelves, tallest (then widest) first; ties keep
    first-seen order (Dana's pack_tiles) -> (pages as bytearrays, {(w, h, px): (page, x, y)})."""
    tiles = dict.fromkeys((w, h, px) for group in frames.values() for frame in group for _, _, _, w, h, px in frame)
    pages, shelves, locations = [], [], {}
    for w, h, px in sorted(tiles, key=lambda tile: (-tile[1], -tile[0])):
        _need(any(px), "empty familiar sprite piece")
        _need(w <= PAGE and h <= PAGE, "familiar piece larger than a page")
        shelf = next((row for row in shelves if row[2] >= h and row[3] + w <= PAGE), None)
        if shelf is None:
            page, y = len(pages) - 1, sum(row[2] for row in shelves if row[0] == len(pages) - 1)
            if page < 0 or y + h > PAGE:
                page, y = len(pages), 0
                pages.append(bytearray(PAGE * PAGE))
            shelf = [page, y, h, 0]
            shelves.append(shelf)
        page, y, _, x = shelf
        for row in range(h):
            at = (y + row) * PAGE + x
            pages[page][at:at + w] = px[row * w:(row + 1) * w]
        shelf[3] += w
        locations[w, h, px] = (page, x, y)
    return pages, locations


def familiars(disc, read):
    """The familiars' art: {"P_ARU_00.OPD", "C_ARFM.COL", "T_ARFM01.CSR".."T_ARFM04.CSR": bytes} and the frame map
    the familiars feature reads (Dana's alucard_familiar_art.h as data). Port of Dana's familiar_art.py:210-338."""
    rel = ARU + "P_ARU_00.OPD"
    body = read_opd(read, rel)
    refuse_converted(body, rel, ("T_ARFM",), FAMILIAR_COL)
    _need(body.palette.upper() == "C_X2BASE.COL", "%s names the palette %s, not C_X2BASE.COL (another mod's version?)"
          % (rel, body.palette))
    _need(body.frames and body.textures, "%s has no frames or no pages" % rel)
    names = ["BIN/F_GAME.BIN"] + ["SERVANT/%s_%03d.BIN" % (k, n) for n in range(5) for k in ("TT", "FT")]
    files = check_disc(disc, names)
    first_frame = len(body.frames)
    template = body.frames[0]
    pivot_x, pivot_y = struct.unpack_from(">HH", template, 33)
    _need((pivot_x, pivot_y) == (32, 31), "unexpected body frame anchor")
    page_header = read(ARU + "T_ARU_00.CSR")[:CSR_HEADER]
    last_flag = body.textures[-1][37]
    out, fmap = {}, {}

    def add_page(name, pixels):
        out[name] = csr_bytes(page_header, PAGE, PAGE, list(pixels))
        body.textures.append(texture_entry(name, PAGE, PAGE, last_flag))

    def add_frame(name, pieces):
        head = bytearray(template[:45])
        label = name.encode("ascii")
        head[0], head[1:33] = len(label), label.ljust(32, b"\0")
        body.frames.append(frame_record(head, [], [(x + pivot_x, y + pivot_y, page, u, v, w, h, slot << 8)
                                                   for x, y, page, u, v, w, h, slot in pieces]))

    cluts, ghost_parts = servant_overlay(files["SERVANT/TT_001.BIN"], files["SERVANT/FT_001.BIN"])
    ft1 = files["SERVANT/FT_001.BIN"]
    pixels = bytearray(texture_rect(ft1, 0, 0, 0, PAGE, PAGE))
    block = files["BIN/F_GAME.BIN"][8 * 8192:9 * 8192]
    shades = {10: 6, 12: 7}         # the shared orb, recoloured with the Ghost's flame shades
    orb = [shades.get(block[((48 + y) * PAGE + 120 + x) // 2] >> (4 * (x & 1)) & 15, 0)
           for y in range(8) for x in range(8)]
    _need(any(orb), "orb not found in F_GAME.BIN")
    for y in range(8):
        at = (ORB_V + y) * PAGE + ORB_U
        _need(not any(pixels[at:at + 8]), "orb spot is used")
        pixels[at:at + 8] = bytes(orb[y * 8:(y + 1) * 8])
    for y in range(4):              # solid tile for the Sword's ribbon
        at = (TRAIL_V + y) * PAGE + TRAIL_U
        _need(not any(pixels[at:at + 4]), "ribbon tile spot is used")
        pixels[at:at + 4] = bytes([1] * 4)
    ghost_page = len(body.textures)
    add_page(FAMILIAR_PAGES[0], pixels)
    for part in ghost_parts:
        add_frame("ARFM01_%02d" % part["index"], [(part["x"], part["y"], ghost_page, part["u"], part["v"], part["w"],
                                                  part["h"], GHOST_SLOT + part["clut"])])
    add_frame("ARFM01_ORB", [(-4, -4, ghost_page, ORB_U, ORB_V, 8, 8, GHOST_SLOT)])
    fmap["GhostFirstFrame"] = first_frame
    fmap["GhostOrbFrame"] = len(body.frames) - 1

    attacking, palettes = attacking_art(files)
    faerie, faerie_palettes, faerie_anims = faerie_art(files["SERVANT/TT_002.BIN"], files["SERVANT/FT_002.BIN"])
    palettes.update(faerie_palettes)
    faerie_parts = list(faerie)
    attacking["Faerie"] = [faerie[p] for p in faerie_parts]
    attacking = {name: [[crop_tile(piece) for piece in frame] for frame in frames]
                 for name, frames in attacking.items()}
    extra_start = len(body.textures)
    pages, locations = pack_tiles(attacking)
    _need(len(pages) <= len(FAMILIAR_PAGES) - 1, "familiar art exceeds the allocated texture pages")
    for name, page in zip(FAMILIAR_PAGES[1:], pages):
        add_page(name, page)
    for name, frames in attacking.items():
        if name == "Faerie":
            continue
        fmap["%sFirstFrame" % name] = len(body.frames)
        for i, frame in enumerate(frames, 1):
            pieces = []
            for x, y, slot, w, h, px in frame:
                page, u, v = locations[w, h, px]
                pieces.append((x, y, extra_start + page, u, v, w, h, slot))
            add_frame("ARFM_%s_%02d" % (name.upper(), i), pieces)
    sword_start = len(body.frames) - len(attacking["Sword"])
    fmap["SwordUpgradedFrame"] = sword_start + 1
    fmap["SwordTrailFrame"] = len(body.frames)
    add_frame("ARFM_SWORD_TRAIL", [(-2, -2, ghost_page, TRAIL_U, TRAIL_V, 4, 4, TRAIL_SLOT)])
    part_frames = [0] * 126
    for part, frame in zip(faerie_parts, attacking["Faerie"]):
        part_frames[part] = len(body.frames)
        pieces = []
        for x, y, slot, w, h, px in frame:
            page, u, v = locations[w, h, px]
            pieces.append((x, y, extra_start + page, u, v, w, h, slot))
        add_frame("ARFM02_%03d" % part, pieces)
    steps, starts = [], [0xFFFF] * 46
    for k in sorted(faerie_anims):
        starts[k] = len(steps)
        steps += faerie_anims[k]
    fmap["FaeriePartFrame"] = part_frames
    fmap["FaerieSteps"] = [list(s) for s in steps]
    fmap["FaerieAnimStart"] = starts

    palettes[TRAIL_SLOT] = (0, 15 | (23 << 5) | (31 << 10)) + (0,) * 14
    hdr, pals = col_entries(read(ARU + "C_X2BASE.COL"))
    top = col_top(hdr, ARU + "C_X2BASE.COL")
    palettes.update({GHOST_SLOT: cluts[0], GHOST_SLOT + 1: cluts[1]})
    for slot, clut in palettes.items():
        cur = pals[slot * 16:(slot + 1) * 16]
        _need(clut[0] == 0 and not any(e[:3] != [0, 0, 0] for e in cur), "palette slot %d is in use" % slot)
        pals[slot * 16:(slot + 1) * 16] = [[0, 0, 0, 0] if i == 0 else _bgr15(c, top) for i, c in enumerate(clut)]
    out[FAMILIAR_COL] = col_bytes(hdr, pals)
    body.palette = FAMILIAR_COL
    out["P_ARU_00.OPD"] = body.to_bytes()
    fmap["Pages"] = 1 + len(pages)
    fmap["Frames"] = [first_frame, len(body.frames) - 1]
    return out, fmap


# ------------------------------------------------------------------------------------------------ all + report

def build_all(disc, read, traces=None):
    """{output name: bytes} of every Shield Rod and Familiars sprite output, and the frame maps (traces: as for
    shield_spells)."""
    out = dict(rod_sprite(disc, read))
    maps = {}
    spells, maps["shield_spells"] = shield_spells(disc, read, traces)
    out.update(spells)
    fam, maps["familiars"] = familiars(disc, read)
    out.update(fam)
    return out, maps


def _parse_check(name, data):
    """A short structural description of an output, read back with hodlib's own readers."""
    up = name.upper()
    if up.endswith(".CSR"):
        w, h, px = csr_pixels(data)
        _need(len(data) == CSR_HEADER + w * h // 2, "%s: size" % name)
        return "page %dx%d, %d colours used" % (w, h, len(set(px)))
    if up.endswith(".COL"):
        _need(len(data) == 0x20 + 4096 * 4, "%s: size" % name)
        return "palette file, 256 rows"
    if up.endswith(".OPD"):
        doc = OpdDoc(data)
        _need(doc.to_bytes() == data, "%s: does not write back the same" % name)
        n = len(doc.frames)
        for a in doc.anims:
            _need(all(f < n for f, _d, _t in anim_steps(a)), "%s: an animation uses a missing frame" % name)
        return "%d frames, %d animations, %d pages, palette %s" % (n, len(doc.anims), len(doc.textures), doc.palette)
    return "%d bytes" % len(data)


def report(outputs, expected=None):
    """[{name, size, sha256, expected, match, how}] per output; match is None where no expected hash is known."""
    expected = DANA_SHA256 if expected is None else expected
    rows = []
    for name in sorted(outputs):
        data = outputs[name]
        h = hashlib.sha256(data).hexdigest()
        exp = expected.get(name)
        rows.append({"name": name, "size": len(data), "sha256": h, "expected": exp,
                     "match": None if exp is None else h == exp, "how": _parse_check(name, data)})
    return rows


def format_report(rows):
    lines = []
    for r in rows:
        state = "no hash" if r["match"] is None else ("MATCH" if r["match"] else "DIFFERS")
        lines.append("%-16s %8d  %-7s  %s" % (r["name"], r["size"], state, r["how"]))
    return "\n".join(lines)
