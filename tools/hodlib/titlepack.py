"""The Mod Loader's titles package: the names of chapters (and their music) installed in packages 64-99.

A text id names its bank in 6 bits (docs/research/DLC_99_AND_HODPATCH.md §3.1 P5): id = bank[31:26] | group[25:22] |
category[21:16] | index[15:0], and the game stores each package's text (data/text/textresNN_<lang>.txrc) under its own
package number, so a package of 64-99 cannot name its own text: its ids land on package (n - 64)'s, and Select a
Chapter shows another chapter's title, or none (B-proxy-sl99-row-titles). The game still loads that text, and loads
any package's text whatever else it holds (music packs show their track names from a package with no stage).

So, data only: one package the loader owns, numbered below 64 (<content>/HoDTitles_NN), holds the strings those ids
name, and the stage and music definitions of packages 64-99 (data/stage/stageNN_def.dat +0x24 of each 0x98-byte record,
data/sound/bgmNN_def.dat +0 of each 36-byte record) get ids in its bank: group 0, category 12, one index per string.
A package's original ids are kept beside it (hodtitles.json: what it had, what was written), so a later sync (another
titles number, a package added or gone) starts from them again, and a package installed again (new definitions) is
seen as new. With no package of 64-99 left, the ids are put back and the titles package goes.

An OpenHoD build that lists "wide-text-banks" reads a bank above 63 (chapterpack.wide_bank): there sync(wide=True) gives
those definitions ids of their own package's text instead, and the titles package goes. The sidecar is the same, so a
start of an older build on the same content folder puts the titles package back.

Nothing here touches the install's own files or the game: only package folders in the content folder (as Install does).
"""
import json
import os
import re
import shutil
import struct
import tempfile
import uuid

from . import chapterpack, pkgnum, saveio, txrc

PREFIX = "HoDTitles_"
FOLDER_RE = re.compile(r"^HoDTitles_%s\Z" % pkgnum.NUM)
TITLE = "HoD Mod Loader: chapter titles of packages 64-99"
FIRST_HIGH = chapterpack.NAMED_PACKAGES + 1   # (64: the first package that can't name its own text)
LANGS = ("de", "en", "es", "fr", "it", "ja")
SIDECAR = "hodtitles.json"
WIDE_FEATURE = "wide-text-banks"   # (the OpenHoD stamp feature of a build whose text ids name banks above 63)
CATEGORY = 12                                 # (the category the editor and Install give titles: build_package)
STAGE_REC, STAGE_ID_AT = 0x98, 0x24
BGM_REC = 36
MAX_STRINGS = 0xFFFF


class TitlesError(Exception):
    pass


def bank_byte(pkg):
    """The top byte of a package's own text ids (chapterpack.text_bank)."""
    return chapterpack.text_bank(pkg) >> 24


def number_of(name):
    """The package number of a content folder name: HoDMod_NN / HoDEditor_NN / HoDMusic_NN / HoDTitles_NN, else None
    (HoDGameMod_NN too: a game mod's package gets a number above 63 only on a game that reads those banks, and its ids
    are made for that number, chapterpack.wide_bank)."""
    m = re.fullmatch(r"(HoDMod_|HoDEditor_|HoDMusic_|HoDTitles_)(%s)" % pkgnum.NUM, name)
    return int(m.group(2)) if m else None


def installed(content_dir):
    """{package number: folder} of the titles package(s) in the content folder."""
    out = {}
    for d in sorted(os.listdir(content_dir)) if os.path.isdir(content_dir) else []:
        if FOLDER_RE.match(d) and os.path.isdir(os.path.join(content_dir, d)):
            out[int(d[len(PREFIX):])] = os.path.join(content_dir, d)
    return out


def _ids(blob, rec, at):
    return [struct.unpack_from(">I", blob, o + at)[0] for o in range(0, len(blob) - rec + 1, rec)]


def _put_ids(blob, rec, at, ids):
    b = bytearray(blob)
    for i, o in enumerate(range(0, len(b) - rec + 1, rec)):
        struct.pack_into(">I", b, o + at, ids[i])
    return bytes(b)


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


def _write(path, data):
    saveio.write_whole(path, data)


def _defs(folder, pkg):
    """[(kind, path, record size, id offset)] of a package's definitions that carry text ids."""
    return [("stage", os.path.join(folder, "data", "stage", "stage%02d_def.dat" % pkg), STAGE_REC, STAGE_ID_AT),
            ("bgm", os.path.join(folder, "data", "sound", "bgm%02d_def.dat" % pkg), BGM_REC, 0)]


def _side(folder):
    try:
        with open(os.path.join(folder, SIDECAR), encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def originals(folder, pkg):
    """{kind: [the ids as installed]} of a package: the sidecar's "had" for a definition that still holds what a sync
    wrote, else what the file holds now (installed again since, or never rewritten)."""
    side = _side(folder)
    out = {}
    for kind, path, rec, at in _defs(folder, pkg):
        blob = _read(path)
        if blob is None:
            continue
        now = _ids(blob, rec, at)
        s = side.get(kind) if isinstance(side.get(kind), dict) else {}
        had, wrote = s.get("had"), s.get("wrote")
        ok = isinstance(had, list) and isinstance(wrote, list) and len(had) == len(now) and wrote == now and \
            all(isinstance(x, int) and 0 <= x <= 0xFFFFFFFF for x in had)
        out[kind] = list(had) if ok else now
    return out


def as_installed(folder, rel):
    """The bytes a package file had when installed, for a definition a sync rewrote (rel: its path inside the folder,
    with /), else None (the file is as installed). A pack made from the folder, and the content hashes of mod lists,
    use these, so the titles package's number never leaks into them (another PC numbers it otherwise)."""
    name = os.path.basename(folder.rstrip("\\/"))
    pkg = number_of(name)
    if pkg is None or FOLDER_RE.match(name) or not os.path.isfile(os.path.join(folder, SIDECAR)):
        return None
    side = _side(folder)
    for kind, path, rec, at in _defs(folder, pkg):
        if os.path.relpath(path, folder).replace("\\", "/") != rel or not isinstance(side.get(kind), dict):
            continue
        blob = _read(path)
        had = originals(folder, pkg).get(kind)
        if blob is None or had is None or had == _ids(blob, rec, at):
            return None
        return _put_ids(blob, rec, at, had)
    return None


def _strings(folder, pkg):
    """{lang: TXRC files} of a package's own text (a missing language: the English one, else any)."""
    out = {}
    for lang in LANGS:
        blob = _read(os.path.join(folder, "data", "text", "textres%02d_%s.txrc" % (pkg, lang)))
        if blob is not None:
            try:
                out[lang] = txrc.read(blob)[1]
            except (ValueError, struct.error):
                pass
    if not out:
        return {}
    fall = out.get("en") or next(iter(out.values()))
    return {lang: out.get(lang, fall) for lang in LANGS}


def _string_of(files, tid):
    g, c, i = (tid >> 22) & 0xF, (tid >> 16) & 0x3F, tid & 0xFFFF
    try:
        return files[g][c][i]
    except (IndexError, TypeError):
        return None


def plan(content_dir, titles_pkg):
    """What a sync writes: {"text": {lang: [str]}, "defs": {path: (rec, at, new ids, had ids, kind, folder)}} for every
    package of 64-99 in the content folder whose definitions name its own (aliased) bank. titles_pkg: the titles
    package's number (below 64)."""
    if not 1 <= titles_pkg < FIRST_HIGH:
        raise TitlesError("the titles package needs a number below %d (got %d)" % (FIRST_HIGH, titles_pkg))
    text = {lang: [] for lang in LANGS}
    defs = {}
    by_folder = {}
    for name in sorted(os.listdir(content_dir)) if os.path.isdir(content_dir) else []:
        pkg = number_of(name)
        folder = os.path.join(content_dir, name)
        if pkg is None or pkg < FIRST_HIGH or FOLDER_RE.match(name) or not os.path.isdir(folder):
            continue
        by_folder[folder] = pkg
    for folder, pkg in sorted(by_folder.items(), key=lambda kv: (kv[1], kv[0])):
        had = originals(folder, pkg)
        if not had:
            continue
        strings = _strings(folder, pkg)
        own = bank_byte(pkg)
        for kind, path, rec, at in _defs(folder, pkg):
            if kind not in had:
                continue
            new = []
            for tid in had[kind]:
                if (tid >> 24) != own or not strings:
                    new.append(tid)   # (not this package's own text, or it has none: left as it is)
                    continue
                idx = len(text["en"])
                if idx > MAX_STRINGS:
                    raise TitlesError("more than %d titles in packages 64-99" % MAX_STRINGS)
                for lang in LANGS:
                    s = _string_of(strings[lang], tid)
                    text[lang].append(s if s is not None else (_string_of(strings["en"], tid) or ""))
                new.append(chapterpack.text_bank(titles_pkg) | CATEGORY << 16 | idx)
            defs[path] = (rec, at, new, had[kind], kind, folder)
    return {"text": text, "defs": defs}


def package_files(titles_pkg, text):
    """The titles package's own files: {relative path: bytes}."""
    out = {"000info/package%02d.dat" % titles_pkg: b"PackageInfo\r\n"}
    for lang in LANGS:
        files = [[[] for _ in range(17)]]
        files[0][CATEGORY] = list(text[lang])
        out["data/text/textres%02d_%s.txrc" % (titles_pkg, lang)] = txrc.write(files)
    return out


def _install_package(content_dir, headers_dir, titles_pkg, files, header_template, info):
    content_id = "%s%02d" % (PREFIX, titles_pkg)
    final = os.path.join(content_dir, content_id)
    work = tempfile.mkdtemp(prefix="hodmod_", dir=content_dir)   # (the loader's sweep knows hodmod_ folders)
    try:
        dst = os.path.join(work, content_id)
        for rel, data in files.items():
            p = os.path.join(dst, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
        with open(os.path.join(dst, "mod.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, indent=1, ensure_ascii=False)
        hdr = bytearray(open(header_template, "rb").read())
        if len(hdr) != chapterpack.HEADER_SIZE:
            raise TitlesError("the DLC header used as a base is not a content header")
        hdr[8:8 + 256] = TITLE.encode("utf-16-be")[:254].ljust(256, b"\0")
        hdr[0x108:0x108 + 42] = content_id.encode().ljust(42, b"\0")
        os.makedirs(headers_dir, exist_ok=True)
        saveio.write_whole(os.path.join(headers_dir, content_id + ".header"), hdr)
        if os.path.exists(final):
            gone = "%s.%s.old" % (final, uuid.uuid4().hex[:6])
            try:
                chapterpack.retry(os.rename, final, gone)
            except OSError as e:
                raise TitlesError("%s can't be replaced (%s): close the game first" % (content_id, e)) from None
            shutil.rmtree(gone, ignore_errors=True)
        chapterpack.retry(os.rename, dst, final)
        return final
    finally:
        shutil.rmtree(work, ignore_errors=True)


def remove_package(content_dir, headers_dir, titles_pkg):
    content_id = "%s%02d" % (PREFIX, titles_pkg)
    final = os.path.join(content_dir, content_id)
    if os.path.isdir(final):
        gone = "%s.%s.old" % (final, uuid.uuid4().hex[:6])
        try:
            chapterpack.retry(os.rename, final, gone)
        except OSError as e:
            raise TitlesError("%s can't be taken out (%s): close the game first" % (content_id, e)) from None
        shutil.rmtree(gone, ignore_errors=True)
    header = os.path.join(headers_dir, content_id + ".header")
    if os.path.exists(header):
        os.remove(header)


def _rewrite(path, rec, at, new, had, kind, folder):
    """A definition's ids set to `new`; its sidecar records what it had and what was written."""
    blob = _read(path)
    if blob is None:
        return False
    changed = _ids(blob, rec, at) != new
    side = _side(folder)
    if new == had:
        side.pop(kind, None)
    else:
        side[kind] = {"had": had, "wrote": new}
    sp = os.path.join(folder, SIDECAR)
    if new != had:   # (the sidecar first: a definition is never rewritten without its originals kept beside it)
        _write(sp, json.dumps(side, indent=1).encode("utf-8"))
    if changed:
        _write(path, _put_ids(blob, rec, at, new))
    if new == had:   # (back to its own ids: the sidecar's entry goes only after)
        if side:
            _write(sp, json.dumps(side, indent=1).encode("utf-8"))
        elif os.path.exists(sp):
            os.remove(sp)
    return changed


def restore(content_dir):
    """Every package's definitions back to the ids it was installed with (no titles package any more)."""
    n = 0
    for name in sorted(os.listdir(content_dir)) if os.path.isdir(content_dir) else []:
        folder = os.path.join(content_dir, name)
        pkg = number_of(name)
        if pkg is None or FOLDER_RE.match(name) or not os.path.isfile(os.path.join(folder, SIDECAR)):
            continue
        had = originals(folder, pkg)
        for kind, path, rec, at in _defs(folder, pkg):
            if kind in had:
                n += _rewrite(path, rec, at, had[kind], had[kind], kind, folder)
        sp = os.path.join(folder, SIDECAR)
        if os.path.exists(sp):
            os.remove(sp)
    return n


def high_packages(content_dir):
    """The package numbers of 64-99 in the content folder that have a stage or music definition."""
    out = set()
    for name in os.listdir(content_dir) if os.path.isdir(content_dir) else []:
        pkg = number_of(name)
        if pkg is None or pkg < FIRST_HIGH or FOLDER_RE.match(name):
            continue
        if any(os.path.isfile(p) for _k, p, _r, _a in _defs(os.path.join(content_dir, name), pkg)):
            out.add(pkg)
    return sorted(out)


def _owner(folder, name):
    """The UUID the titles of a package are kept under: the level's or pack's own, else one made from the folder's name."""
    for file in ("mod.json", "editor_project.json"):
        try:
            with open(os.path.join(folder, file), encoding="utf-8") as f:
                u = json.load(f).get("uuid")
            return str(uuid.UUID(u))
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return str(uuid.uuid5(uuid.NAMESPACE_OID, "hodtitles/" + name))


def _title_key(tid):
    return "hodtitle.%06x" % (tid & 0xFFFFFF)


def named_texts(content_dir):
    """[(uuid, {key: {lang: text}})] (textkeys.assign's form) of the titles no text bank can hold: a text id has no number for
    a package above chapterpack.TEXT_PACKAGES, so its stages' and tracks' titles are texts by name (hodlib/textkeys.py)."""
    out = []
    for name in sorted(os.listdir(content_dir)) if os.path.isdir(content_dir) else []:
        pkg, folder = number_of(name), os.path.join(content_dir, name)
        if pkg is None or pkg <= chapterpack.TEXT_PACKAGES or FOLDER_RE.match(name) or not os.path.isdir(folder):
            continue
        texts, own, keys = _strings(folder, pkg), bank_byte(pkg), {}
        for ids in originals(folder, pkg).values():
            for t in ids:
                langs = {lang: s for lang, s in ((la, _string_of(f, t)) for la, f in texts.items()) if s} if t >> 24 == own else {}
                if langs:
                    keys[_title_key(t)] = langs
        if keys:
            out.append((_owner(folder, name), keys))
    return out


def _wide_sync(content_dir, pins=None):
    """Every package above 63: its own ids in the wide form (an id of another package's bank stays); above
    chapterpack.TEXT_PACKAGES the ids of its texts by name (named_texts), whose rows are taken from pins, a new one put there.
    -> definitions rewritten."""
    changed = 0
    from . import textkeys
    rows, new_pins = textkeys.assign(named_texts(content_dir), pins)
    if pins is not None:
        pins.clear()
        pins.update(new_pins)
    row_of = {(u, k): n for n, (u, k, _t) in rows.items()}
    for name in sorted(os.listdir(content_dir)) if os.path.isdir(content_dir) else []:
        pkg, folder = number_of(name), os.path.join(content_dir, name)
        if pkg is None or pkg < FIRST_HIGH or FOLDER_RE.match(name) or not os.path.isdir(folder):
            continue
        had, own = originals(folder, pkg), bank_byte(pkg)
        for kind, path, rec, at in _defs(folder, pkg):
            if kind in had:
                if pkg > chapterpack.TEXT_PACKAGES:
                    who = _owner(folder, name)
                    new = [textkeys.text_id(row_of[who, _title_key(t)]) if (who, _title_key(t)) in row_of else t
                           for t in had[kind]]
                else:
                    new = [chapterpack.wide_bank(pkg) | (t & 0xFFFFFF) if t >> 24 == own else t for t in had[kind]]
                changed += _rewrite(path, rec, at, new, had[kind], kind, folder)
    return changed


def sync(content_dir, headers_dir, free_low, header_template, wide=False, pins=None):
    """Puts the titles package and the ids of packages 64-99 right. free_low: free package numbers below 64 the
    titles package may take (best first), used only when it has none yet (or its own went above 63). wide: the game
    reads banks above 63 (WIDE_FEATURE), so no titles package is needed. pins: _wide_sync's. Returns
    {"package": its number or None, "titles": strings, "changed": definitions rewritten, "note": "" or why the titles
    of 64-99 can't show}."""
    have = installed(content_dir)
    high = high_packages(content_dir)
    if not high:
        changed = restore(content_dir)
        for n in list(have):
            remove_package(content_dir, headers_dir, n)
        return {"package": None, "titles": 0, "changed": changed, "note": ""}
    if wide:   # (the ids first: until then they name the titles package's text)
        changed = _wide_sync(content_dir, pins)
        for n in list(have):
            remove_package(content_dir, headers_dir, n)
        return {"package": None, "titles": 0, "changed": changed, "note": ""}
    keep = sorted(n for n in have if n < FIRST_HIGH)
    pkg = keep[0] if keep else next((n for n in free_low if 1 <= n < FIRST_HIGH), None)
    for n in list(have):
        if n != pkg:
            remove_package(content_dir, headers_dir, n)
    if pkg is None:
        changed = restore(content_dir)
        return {"package": None, "titles": 0, "changed": changed,
                "note": "the chapters in packages %s show another chapter's title in Select a Chapter: no package "
                        "number below 64 is free for the Mod Loader's titles package" % ", ".join(map(str, high))}
    p = plan(content_dir, pkg)
    files = package_files(pkg, p["text"])
    folder = os.path.join(content_dir, "%s%02d" % (PREFIX, pkg))
    same = all(_read(os.path.join(folder, *rel.split("/"))) == data for rel, data in files.items())
    own_header = os.path.join(headers_dir, "%s%02d.header" % (PREFIX, pkg))
    whole = chapterpack.header_whole(headers_dir, "%s%02d" % (PREFIX, pkg))
    if not same or not whole:
        header_template = header_template or (own_header if whole else None)
        if not header_template:
            changed = restore(content_dir)
            return {"package": None, "titles": 0, "changed": changed,
                    "note": "the chapters in packages %s show another chapter's title in Select a Chapter: no DLC "
                            "header to base the titles package on" % ", ".join(map(str, high))}
        _install_package(content_dir, headers_dir, pkg, files, header_template,
                         {"kind": "titles", "title": TITLE, "installed_package": pkg, "for_packages": high})
    changed = 0
    for path, (rec, at, new, had, kind, owner) in sorted(p["defs"].items()):
        changed += _rewrite(path, rec, at, new, had, kind, owner)
    return {"package": pkg, "titles": len(p["text"]["en"]), "changed": changed, "note": ""}
