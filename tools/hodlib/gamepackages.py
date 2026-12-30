"""The player's own Xbox 360 packages -> the folder the game runs from (T-recomp-fork-x1-android-build-on-phone).

Used by OpenHoD's Android app (modloader/phone_game.py), which gets open files, not paths; it works on any system.
  look(f, size)        what one open file is: the game, title update, a DLC package, or why it is none of them
  sort_out(found)      which of them a build takes, what is missing, what to tell the player
  Build(...).run()     unpacks them, checking every block, and puts the result in place at the end

A package is known by its content, never by its file's name. Each 4 KiB block has a SHA-1 in the package's hash tables, those
have theirs in tables above, and the top table's is in the header: damage anywhere is found, and said with the file's name.
Signatures are not checked. A build that was stopped or broke off goes on where it was: a file that is there already is
compared with the package block by block and written only when it differs.
"""
import hashlib
import json
import mmap
import os
import re
import shutil
import struct

from . import buildtarget, officialdlc, stfs

TITLE = 0x58410A7A
GAME, UPDATE, DLC = "game", "update", "dlc"
TYPES = {0x000D0000: GAME, 0x000B0000: UPDATE, 0x00000002: DLC}
# The one version OpenHoD's code is made from: the game 0.0.1.4 with title update 2 (0.0.2.4). SHA-256 of the program files.
PROGRAM = {GAME: ("default.xex", "0d625b8143e6f25aca7fa483fbd4b649cd01bcd446bb26b78a0ee25b46e66dd8"),
           UPDATE: ("default.xexp", "4228a979f7ff7542f56b337e6606e7b4d2ff6bd228ce480034a54cf7dbd0bd27")}
DLC_NAMES = {1: "Pyramid stage", 2: "Legion stage", 3: "Lord of Flies stage", 4: "Origins stage", 7: "Getsu Fuma stage",
             11: "Julius", 12: "Maria", 13: "Richter", 14: "Yoko", 15: "Simon", 16: "Fuma", 28: "Music pack 1", 29: "Music pack 2"}
ARCHIVES = ((b"PK\x03\x04", "zip"), (b"Rar!", "rar"), (b"7z\xbc\xaf\x27\x1c", "7z"))
HEAD = 0x1000
STATE = ".openhod-packages"   # (in assets/: which game and update package it was made from. It comes and goes with the folder)
SPARE = 200 << 20   # (left free on the device beside what a build writes)
DAT = re.compile(r"^000info/package(\d\d)\.dat$", re.I)
CONTENT = os.path.join("0000000000000000", "%08X" % TITLE)


class PackageError(ValueError):
    """Said to the player as it is."""


class Stopped(Exception):
    pass


class Package(stfs.Stfs):
    """A read-only package (LIVE, PIRS) in an open file. close() it."""

    def __init__(self, f, size):
        try:
            self._map = mmap.mmap(f.fileno(), size, access=mmap.ACCESS_READ)
        except (OSError, ValueError) as e:   # (an app that hands files out as a stream, a cloud drive for example)
            raise PackageError("can't be read from there: copy it to the device itself") from e
        try:
            super().__init__(self._map)
            if self.sex:
                raise PackageError("is not an original package (a console can write to this kind)")
            if self.first + ((self._backing(max(self.total_blocks, 1) - 1) + 1) << 12) > size:
                raise PackageError("is cut short: copy it again")
        except stfs.StfsError as e:
            self.close()
            raise PackageError("is damaged (%s): copy it again" % e) from e
        except BaseException:
            self.close()
            raise
        self.root = self._map[0x381:0x395]   # (stands for the whole content)
        self._good = set()

    def close(self):
        self._map.close()

    def _check(self, offset, want, what):
        block = self._map[offset:offset + stfs.BLOCK]
        if hashlib.sha1(block, usedforsecurity=False).digest() != want:
            raise PackageError("is damaged (%s): copy it again" % what)
        return block

    def _table(self, level, n):
        """Where the hash table of this level over data block n lies, checked up to the header."""
        per0, per1, step0, step1 = stfs.PER_TABLE, stfs.PER_L1, *self.step
        if level == 0:
            at = self._hash_entry(n - n % per0)
        else:
            row = n // per1
            block = (step0 if not row else row * step1 + 1) if level == 1 else step1
            at = self.first + (block << 12)
        if at not in self._good:
            top = 0 if self.total_blocks <= per0 else 1 if self.total_blocks <= per1 else 2
            if level >= top:
                want = self.root
            else:
                entry = self._table(level + 1, n) + (n // per0 % per0 if level == 0 else n // per1) * 0x18
                want = self._map[entry:entry + 20]
            self._check(at, want, "its block list")
            self._good.add(at)
        return at

    def block(self, n, what):
        entry = self._table(0, n) + n % stfs.PER_TABLE * 0x18
        return self._check(self._addr(n), self._map[entry:entry + 20], what)

    def blocks_of(self, e):
        """The file's data, block by block and checked."""
        left = e["size"]
        need = (left + stfs.BLOCK - 1) // stfs.BLOCK
        if need > e["blocks"]:
            raise PackageError("is damaged (%s): copy it again" % e["path"])
        try:
            numbers = self._blocks(e["start"], need, e["consecutive"])
            for n in numbers:
                yield self.block(n, e["path"])[:left]
                left -= stfs.BLOCK
        except stfs.StfsError as error:
            raise PackageError("is damaged (%s): copy it again" % error) from error

    def whole(self, path):
        for e in self.files:
            if not e["dir"] and e["path"].lower() == path.lower():
                return b"".join(self.blocks_of(e))
        return None


def look(f, size, name=""):
    """What an open file is: {"kind", "name", "title", "bytes", "root", "number"}, or {"kind": "wrong", "why"} for one the
    player should hear about, or None for a file that has nothing to do with the game."""
    f.seek(0)
    head = f.read(HEAD)
    for magic, what in ARCHIVES:
        if head.startswith(magic) and name.lower().endswith("." + what):
            return {"kind": "wrong", "name": name, "why": "is a %s archive: unpack it, the packages in it are looked for" % what}
    if head[:4] not in stfs.MAGICS:
        return None
    if len(head) < HEAD:
        return {"kind": "wrong", "name": name, "why": "is cut short: copy it again"}
    content, title = struct.unpack_from(">I", head, 0x344)[0], struct.unpack_from(">I", head, 0x360)[0]
    if title != TITLE:
        label = head[0x411:0x491].decode("utf-16-be", "replace").split("\0")[0].strip()
        return {"kind": "wrong", "name": name, "why": "belongs to another game%s" % (" (%s)" % label if label else "")}
    if content not in TYPES:
        return {"kind": "wrong", "name": name, "why": "is neither the game, its title update nor DLC (a save, for example)"}
    kind = TYPES[content]
    try:
        p = Package(f, size)
    except PackageError as e:
        return {"kind": "wrong", "name": name, "why": str(e)}
    try:
        out = {"kind": kind, "name": name, "title": p.display_name.strip(), "root": p.root.hex(), "number": None,
               "bytes": sum(e["size"] for e in p.files if not e["dir"])}
        if kind == DLC:
            hits = [DAT.match(n) for n in p.names()]
            out["number"] = next((int(h.group(1)) for h in hits if h), None)
            if out["number"] is None:
                return {"kind": "wrong", "name": name, "why": "is a DLC package without the game's own package number"}
            out["title"] = DLC_NAMES.get(out["number"]) or out["title"] or "DLC %d" % out["number"]
        else:
            program, want = PROGRAM[kind]
            data = p.whole(program)
            if data is None:
                return {"kind": "wrong", "name": name, "why": "has no %s in it" % program}
            if hashlib.sha256(data).hexdigest() != want:
                return {"kind": "wrong", "name": name, "why": (
                    "is another version of the game than the one OpenHoD knows (0.0.1.4)" if kind == GAME else
                    "is another title update than the one OpenHoD needs (title update 2, version 0.0.2.4)")}
        return out
    except PackageError as e:
        return {"kind": "wrong", "name": name, "why": str(e)}
    finally:
        p.close()


def sort_out(found):
    """look()'s answers -> {"ready", "take": [index], "text": [lines for the player]}. The same package twice is taken once."""
    take, lines, seen = [], [], {}
    for i, one in enumerate(found):
        if one and one["kind"] in (GAME, UPDATE, DLC):
            key = (one["kind"], one["number"])
            if key in seen:
                if found[seen[key]]["root"] != one["root"]:
                    lines.append("%s is there twice, in two versions: %s is used, %s is left out." % (
                        one["title"], found[seen[key]]["name"], one["name"]))
                continue
            seen[key] = i
            take.append(i)
    order = (GAME, UPDATE, DLC)
    take.sort(key=lambda i: (order.index(found[i]["kind"]), found[i]["number"] or 0))
    dlc = [found[i] for i in take if found[i]["kind"] == DLC]
    head = ["Game: " + ("found" if (GAME, None) in seen else "MISSING. It is the one big file (about 360 MB), from the folder 000D0000."),
            "Title update 2: " + ("found" if (UPDATE, None) in seen else "MISSING. It is a small file (about 2.4 MB), from the folder 000B0000."),
            "DLC: %s" % (", ".join(d["title"] for d in dlc) if dlc else "none found. The game runs without it.")]
    absent = [n for k, n in sorted(DLC_NAMES.items()) if k not in {d["number"] for d in dlc}]
    if dlc and absent:
        head.append("DLC not in this folder: %s." % ", ".join(absent))
    lines += ["%s %s." % (one["name"], one["why"]) for one in found if one and one["kind"] == "wrong"]
    return {"ready": (GAME, None) in seen and (UPDATE, None) in seen, "take": take, "text": head + lines}


def _spelling(root, path):
    """path as root spells its folders and files: a title update may write a name in other letters than the game."""
    at, out = root, []
    for part in path.split("/"):
        names = os.listdir(at) if os.path.isdir(at) else []
        hit = part if part in names else next((n for n in names if n.lower() == part.lower()), part)
        out.append(hit)
        at = os.path.join(at, hit)
    return "/".join(out)


def header_file(name, title):
    """The small file the runtime keeps beside an installed DLC package (XCONTENT_AGGREGATE_DATA and its license mask)."""
    label = title.encode("utf-16-be")[:0xFE].ljust(0x100, b"\0")
    return (struct.pack(">II", 1, 2) + label + name.encode("ascii")[:42].ljust(44, b"\0") + bytes(12)
            + struct.pack(">I", TITLE) + bytes(4) + struct.pack("<I", 1))


class Build:
    """packages: [(what look() said, open file, size)] as sort_out picked them. folder: the app's folder, which gets assets/
    and OpenHoD/. progress(done bytes, all bytes, what) and stop() -> True come from the caller."""

    def __init__(self, folder, packages, progress=lambda done, whole, what: None, stop=lambda: False, free=None):
        self.folder, self.packages, self.progress, self.stop = folder, packages, progress, stop
        self.free = free if free is not None else lambda: shutil.disk_usage(folder).free
        self.work = os.path.join(folder, ".build")
        self.content = os.path.join(folder, buildtarget.FOLDER, CONTENT)
        self.done, self.whole = 0, 1

    def _same(self, package, e, path):
        """The file is there already, whole and as in the package."""
        try:
            if os.path.getsize(path) != e["size"]:
                return False
            with open(path, "rb") as f:
                return all(f.read(len(block)) == block for block in package.blocks_of(e))
        except OSError:
            return False

    def _unpack(self, package, to, what, spelled=False, leave=lambda path: False):
        for e in package.files:
            if e["dir"] or leave(e["path"]):
                continue
            if self.stop():
                raise Stopped()
            path = os.path.join(to, *(_spelling(to, e["path"]) if spelled else e["path"]).split("/"))
            if not self._same(package, e, path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path + ".part", "wb") as f:
                    for block in package.blocks_of(e):
                        f.write(block)
                os.replace(path + ".part", path)
            self.done += e["size"]
            self.progress(self.done, self.whole, what)

    def needs(self):
        """Bytes this build still has to write."""
        whole = sum(info["bytes"] for info, _, _ in self.packages if not self._installed(info))
        there = 0
        for d, _, names in os.walk(self.work):
            there += sum(os.path.getsize(os.path.join(d, n)) for n in names)
        return max(whole - there, 0)

    def _installed(self, info):
        """This DLC is in place, whatever its file was called: known by its number, as everywhere here."""
        if info["kind"] != DLC:
            return False
        top = os.path.join(self.content, "00000002")
        try:
            packages = os.listdir(top)
        except OSError:
            return False
        for name in packages:
            for folder, _, files in os.walk(os.path.join(top, name)):
                inside = os.path.relpath(folder, os.path.join(top, name)).replace(os.sep, "/")
                hits = [DAT.match(n if inside == "." else inside + "/" + n) for n in files]
                if any(h and int(h.group(1)) == info["number"] for h in hits):
                    return True
        return False

    @staticmethod
    def _name(info):
        """The folder of an installed DLC package: the official one for its content whatever the file is called, else its file's
        name when it looks like one, else made from its content."""
        if info["root"] in officialdlc.BY_ROOT:   # (an online room compares the players' DLC; only 8 of the 13 have it in their header)
            return officialdlc.BY_ROOT[info["root"]].name
        name = info["name"].upper()
        return name if re.fullmatch(r"[0-9A-F]{42}", name) else info["root"].upper() + "58"

    def run(self):
        """-> what was done, in words. Raises PackageError with words for the player, or Stopped."""
        games = [p for p in self.packages if p[0]["kind"] == GAME]
        updates = [p for p in self.packages if p[0]["kind"] == UPDATE]
        dlc = [p for p in self.packages if p[0]["kind"] == DLC and not self._installed(p[0])]
        if bool(games) != bool(updates):
            raise PackageError("the game and its title update are needed together")
        need, free = self.needs() + SPARE, self.free()
        if free < need:
            raise PackageError("there isn't enough space on this device: %d MB more are needed" % ((need - free >> 20) + 1))
        self.whole = max(sum(info["bytes"] for info, _, _ in games + updates + dlc), 1)
        broken = []
        try:
            if games:
                self._game(games[0], updates[0])
            for one in dlc:
                try:
                    self._dlc(*one)
                except PackageError as e:   # (the game and the other DLC don't wait for it)
                    broken.append(str(e))
        except OSError as e:
            if e.errno == 28:   # (ENOSPC: something else filled the device meanwhile)
                raise PackageError("the device is full: free some space, then go on") from e
            raise PackageError("a file can't be read or written (%s): try again" % (e.strerror or "unknown reason")) from e
        shutil.rmtree(self.work, ignore_errors=True)
        good = len(dlc) - len(broken)
        return " ".join(["The game's files are in place%s." % (" with %d DLC package%s" % (good, "" if good == 1 else "s") if good else "")]
                        + ["%s." % b for b in broken])

    def _open(self, info, f, size):
        try:
            return Package(f, size)
        except PackageError as e:
            raise PackageError("%s %s" % (info["name"], e)) from e

    def _game(self, game, update):
        fresh, now, old = (os.path.join(*p) for p in ((self.work, "assets"), (self.folder, "assets"), (self.folder, ".assets_old")))
        base = self._open(*game)
        try:
            newer = self._open(*update)
            try:
                over = {e["path"].lower() for e in newer.files} - {"arcadeinfo.xml"}
                try:
                    # (a file the update replaces is not written twice, and a build that goes on doesn't undo the update)
                    self._unpack(base, fresh, "Unpacking the game", leave=lambda p: p.lower() in over)
                except PackageError as e:
                    raise PackageError("%s %s" % (game[0]["name"], e)) from e
                names = {e["path"].lower(): e["path"] for e in base.files}
                for e in newer.files:   # (the folders and files as the game spells them)
                    e["path"] = names.get(e["path"].lower(), e["path"])
                try:
                    self._unpack(newer, fresh, "Adding title update 2", True, lambda p: p.lower() == "arcadeinfo.xml")
                except PackageError as e:
                    raise PackageError("%s %s" % (update[0]["name"], e)) from e
            finally:
                newer.close()
        finally:
            base.close()
        if self.stop():
            raise Stopped()
        with open(os.path.join(fresh, STATE), "w", encoding="utf-8") as f:
            json.dump({GAME: game[0]["root"], UPDATE: update[0]["root"]}, f)
        shutil.rmtree(old, ignore_errors=True)   # (the old files go only once the new ones are in place)
        if os.path.isdir(now):
            os.rename(now, old)
        try:
            os.rename(fresh, now)
        except OSError:
            if os.path.isdir(old):
                os.rename(old, now)
            raise
        shutil.rmtree(old, ignore_errors=True)

    def _dlc(self, info, f, size):
        name = self._name(info)
        if os.path.lexists(os.path.join(self.content, "00000002", name)):   # (another package has this one's name: it stays)
            name = info["root"].upper() + "58"
        fresh = os.path.join(self.work, name)
        package = self._open(info, f, size)
        try:
            self._unpack(package, fresh, "Unpacking " + info["title"])
            header = header_file(name, package.display_name)
        except PackageError as e:
            raise PackageError("%s %s" % (info["name"], e)) from e
        finally:
            package.close()
        for kind in ("00000002", os.path.join("Headers", "00000002")):
            os.makedirs(os.path.join(self.content, kind), exist_ok=True)
        path = os.path.join(self.content, "Headers", "00000002", name + ".header")
        with open(path + ".part", "wb") as f:
            f.write(header)
        os.replace(path + ".part", path)
        os.rename(fresh, os.path.join(self.content, "00000002", name))   # (last: the folder means the package is installed)
