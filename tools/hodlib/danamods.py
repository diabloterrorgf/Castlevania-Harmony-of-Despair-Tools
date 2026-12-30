"""Dana's CVHDmods in the package: HoD Tools 1.0.0 ships five of them this one time, in mod format 2 (the user, 2026-12-27:
"we are updating them to the new standards and shipping them this one time"). Their sources are in tools/modloader/dana/,
tools/pack_dana_mods.py packs them. Exactly these five are shipped, with nothing compiled and no picture or sound of another
game: every picture a .hodmod carries is named here (PICTURES), and make_package.py and make_github_release.py refuse the rest.
The separate mod Shield Rod isn't among them (the user, 2026-12-30): "familiars" has the rod.
(The compiled code ported from Dana's older versions never ships: proxyrelease.DANA_PACKAGES.)"""
import hashlib
import os

from . import hodmod, modpack, shippedmods, ziputil

# id -> uuid (as Dana released them: saves know a mod by it)
MODS = {
    "cotm-enemies": "df6aba9f-4ba9-5eed-968b-bc070f0fe895",
    "familiars": "8c2f6b14-9eed-5c18-b1d1-76cce0d910d0",
    "glyphs": "9e10c84c-f890-58aa-b863-e1243c9c6b46",
    "nathan": "bdfa65ec-5776-56e0-aff3-5faf57048e5b",
    "rusty": "e399d2d4-635f-4876-8357-7db8b13cba20",
}
POWERS = {("cotm-enemies", "enemy-kit")}   # (enemies of its own, made of recipes: shippedmods.privileged)
TEXT = (".lua", ".json")
# The pictures in them, each looked at (2026-12-27): sha256 -> what it is. Dana's docs/LEGAL.md says the authors made them.
# Rusty's menu picture is made from the player's own disk (recipe rom-picture): the drawn one of Dana's versions isn't ours to ship.
# Nathan's two dive kicks are cut from the player's ROM (cotm-nathan-art, "kicks"): Dana's pictures of them are pieces of its frames.
PICTURES = {
    "5f300ff24ab442fdf3b646edfe317ab763e366c62c148df657b571dea63387e7": "Nathan's portrait, made for the mod",
    "45c6ec7bcbdf843af494afd8952ad96ee34b7b538e7b5aabc9fac51851b4b7ab": "the card slot's picture (Nathan and the familiars), drawn for the mod",
}


def folder_files(folder):
    """{path in the .hodmod: bytes} that a mod's folder packs to (its tests/ aside)."""
    return packed_files(modpack.pack(folder)[1])


def packed_files(source):
    """{path: bytes} in a .hodmod (a path or its bytes)."""
    import io
    with ziputil.SafeZip(io.BytesIO(source) if isinstance(source, bytes) else source) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}


def problems(mod_id, source):
    """[why] a .hodmod isn't one of the five as they may ship."""
    out = []
    try:
        p = hodmod.Patch(source)
        files = packed_files(source)
    except (hodmod.PatchError, OSError, ValueError) as e:
        return ["it can't be read (%s)" % e]
    if p.m["id"] != mod_id or p.m["uuid"] != MODS.get(mod_id):
        out.append("its id and uuid aren't Dana's")
    if not p.m.get("mod2"):
        out.append("it isn't in mod format 2")
    power = [w for w in shippedmods.privileged(p.m) if (mod_id, w) not in POWERS]
    if power:
        out.append("it needs powers only the tools' own mods have (%s)" % ", ".join(power))
    for n, b in sorted(files.items()):
        if n.lower().endswith(".png"):
            if hashlib.sha256(b).hexdigest() not in PICTURES:
                out.append("%s is a picture nobody looked at (danamods.PICTURES)" % n)
        elif not n.lower().endswith(TEXT):
            out.append("%s is neither a script, a table nor a picture" % n)
        else:
            try:
                b.decode("utf-8")
            except UnicodeDecodeError:
                out.append("%s isn't text" % n)
    return out


def package_problems(mods_folder):
    """[why] a package's modloader/mods folder doesn't hold exactly Dana's five, as they may ship."""
    out = []
    there = {n.lower(): n for n in (os.listdir(mods_folder) if os.path.isdir(mods_folder) else ())}
    rec = shippedmods.load(mods_folder) or {}
    for mid in MODS:
        n = there.get(mid + hodmod.EXT)
        if n is None:
            out.append("%s is missing" % mid)
            continue
        path = os.path.join(mods_folder, n)
        why = problems(mid, path)
        out += ["%s: %s" % (mid, w) for w in why]
        if not why and rec.get(mid) != shippedmods.entry(hodmod.Patch(path).m):
            out.append("%s: shipped.json has another version of it" % mid)
    for n in sorted(there.values()):   # (anything else of Dana's: another name, or a mod that isn't one of the six)
        if n.lower().endswith(hodmod.EXT) and n[:-len(hodmod.EXT)].lower() not in MODS:
            try:
                m = hodmod.Patch(os.path.join(mods_folder, n)).m
            except (hodmod.PatchError, OSError) as e:
                out.append("%s can't be read (%s)" % (n, e))
                continue
            if m["uuid"] in MODS.values() or str(m.get("author") or "").startswith(shippedmods.DANA_AUTHOR) and m["id"] != "charlotte-triple-jump":
                out.append("%s is Dana's and not one of the five" % n)   # (the triple jump: our own code from Dana's idea)
    return out
