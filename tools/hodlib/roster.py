"""The character roster's file for the HoD proxy: HOD_FEATURE_DATA\\roster.txt (docs/research/CHARACTER_ROSTER_DESIGN.md
§2 R-a, §7: the contract with the proxy's roster.h).

More than four new characters: four sit on the seats 12-15, the rest wait on the bench with parking ids 17-31
(charseats rule step 4), and the proxy swaps a benched character onto a seat of its template on the character-select
screen. The Mod Loader's Start writes, only when a character is benched and the placed proxy carries `hodroster 1`:

    roster 1
    root game <absolute game data root>          (optional: what alias paths without content: are relative to)
    root content <absolute packages folder>      (what content: alias paths are relative to)
    seat <seat 12-15> <template> <character uuid> <mod uuid>
    bench <parking id 17-31> <template> <character uuid> <mod uuid>
    alias <seat 12-15> <character uuid> <game path>\\t<absolute replacement>
    rows <character uuid> <hex of 290 bytes>

`seat` lines: the seated characters on a character host (a seat whose holder has its own module has no template and
can take no swap, so it has no line). A benched character's package is built once (modpackage.bench, at bench names
b<parking>), and its files are aliased onto every seat holding its template (the proxy writes the seat's module
name at the swap). What the game's file system allows (the proxy's reading of the
runtime, 2026-12-05): a path the proxy re-points must exist when the game starts, and every file it is re-pointed to
must have the size the game listed then. So, per seat with benched characters:
  - the per-seat FILES (the template's per-seat names: the body .opd, the voice banks) the holder's package carries:
    every candidate (the holder's and each benched character's) is padded with zero bytes to the largest one's size;
    the holder's padded copy is served from the start (a redirect-table line, `extra` below), and an `alias` line per
    candidate (the holder's too, so a swap back restores it) names a padded copy in roster\\<seat or parking id>\\.
    A benched character's file whose name the holder's package lacks can't be swapped in: left out, with a note;
  - the other files of a benched character's per-seat FOLDER (its body pages and palette, renamed for it by
    modpackage.bench_body so they never clash with the holder's): served from the start in the seat's folder under
    their own names (redirect-table lines, no alias).
Game paths: `content:<package folder>/<path>` of the seat holder's installed package (as redirects.txt names package
files). `rows`: a benched character's save rows for this start (charsave.mover's bench output, already in this
start's item numbers); none: zeros (default equipment).
"""
import os
import shutil

from . import charseats, identity

FILE = "roster.txt"
FOLDER = "roster"
HEADER = "roster 1"


class RosterError(ValueError):
    pass


def _patterns(template):
    """([per-seat file pattern with {seat}], [per-seat folder pattern with {seat}, ending in /]) of a host template."""
    from . import behaviourmod, modpackage
    t = behaviourmod.host_template(template)
    files = sorted({v for _n, v in modpackage.seat_placeholders(t).values()})
    folders = sorted(set(modpackage.seat_folders(t).values()))
    return files, folders


def _listing(folder):
    """{lower-case path in the package: (path as spelled on disk with /, absolute file)}."""
    low = {}
    for root, _dirs, names in os.walk(folder):
        for n in names:
            full = os.path.join(root, n)
            rel = os.path.relpath(full, folder).replace(os.sep, "/")
            low[rel.lower()] = (rel, full)
    return low


def _per_seat(folder, template, token):
    """({file pattern: (path, absolute file)}, {path: absolute file}) of an installed package `folder`: its per-seat
    files and the other files of its per-seat folders, under the names `token` gives "{seat}" (a seat's number, or a
    bench token b<parking>)."""
    files, folders = _patterns(template)
    low = _listing(folder)
    named = {}
    for f in files:
        hit = low.get(f.replace("{seat}", token).lower())
        if hit:
            named[f] = hit
    taken = {v[0].lower() for v in named.values()}
    rest = {}
    for d in folders:
        head = d.replace("{seat}", token).lower()
        for k, (rel, full) in low.items():
            if k.startswith(head) and "/" not in k[len(head):] and k not in taken:
                rest[rel] = full
    return named, rest


def _copy(src, dst, size=None):
    """dst a copy of src, padded with zero bytes to `size` (left as it is when it already is that)."""
    with open(src, "rb") as f:
        b = f.read()
    if size is not None:
        if len(b) > size:
            raise RosterError("%s is bigger than %d bytes" % (src, size))
        b += bytes(size - len(b))
    try:
        if os.path.getsize(dst) == len(b):
            with open(dst, "rb") as f:
                if f.read() == b:
                    return
    except OSError:
        pass
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".tmp"
    with open(tmp, "wb") as f:
        f.write(b)
    os.replace(tmp, dst)


def clear(feature_root):
    """No roster this start: roster.txt and its copies go (the proxy reads none)."""
    try:
        os.remove(os.path.join(feature_root, FILE))
    except OSError:
        pass
    shutil.rmtree(os.path.join(feature_root, FOLDER), ignore_errors=True)


def prepare(feature_root, seats, where, packages_root, game_root=None, out=()):
    """roster.txt's lines without rows, with the alias copies made in <feature_root>\\roster\\ (older copies there
    that this start doesn't use go). seats: this start's charseats.Seats (bench not empty); where: {character uuid:
    (mod uuid, the installed package's folder or None)}; packages_root: the folder the packages are in (content:
    paths are relative to it); out: the characters whose mod doesn't run this start (dropped after the seats were
    given: a seat it holds takes no swap, a benched one stays out, with a note). -> {"lines": [line] (only HEADER
    when nobody is left to swap in), "extra": {redirect-table game path: (absolute file, size to pad to or None)}, "notes": [text]}.
    Raises RosterError (OSError for a copy that can't be made)."""
    if not seats.bench:
        raise RosterError("no character is benched")
    base = os.path.join(feature_root, FOLDER)
    lines, used, extra, notes = [HEADER], set(), {}, []
    if game_root:
        lines.append("root game %s" % os.path.abspath(game_root))
    lines.append("root content %s" % os.path.abspath(packages_root))
    out = {identity.parse(u) for u in out}
    temps = {s: t for s, t in seats.seat_templates().items() if seats.holder(s) not in out}
    bench = {}
    for u, pid in sorted(seats.bench.items(), key=lambda kv: kv[1]):
        if u in out:
            notes.append("%s stays off the bench this start: its mod doesn't run" % identity.short(u))
        elif seats.templates.get(u) not in temps.values():
            notes.append("%s stays off the bench this start: no running character holds its template's seat"
                         % identity.short(u))
        else:
            bench[u] = pid
    if not bench:   # (nobody left to swap in: roster.txt only "roster 1", so the proxy still takes the benched
        # packages' records (ids 17-31) out of the game's table, and swaps nothing; no copies)
        shutil.rmtree(base, ignore_errors=True)
        return {"lines": [HEADER], "extra": {}, "notes": notes}

    def mod_of(u):
        m = (where.get(u) or (None, None))[0] or seats.owner.get(u)
        if not m:
            raise RosterError("the character %s has no mod" % identity.short(u))
        return identity.parse(m)

    def folder_of(u, what):
        f = (where.get(u) or (None, None))[1]
        if not f or not os.path.isdir(f):
            raise RosterError("%s %s has no installed package" % (what, identity.short(u)))
        return f

    for u, s in sorted(seats.at.items(), key=lambda kv: kv[1]):
        if s in temps:
            lines.append("seat %d %s %s %s" % (s, temps[s], u, mod_of(u)))
    for u, pid in sorted(bench.items(), key=lambda kv: kv[1]):
        if pid not in charseats.PARKING:
            raise RosterError("bench id %r is not 17-31" % pid)
        lines.append("bench %d %s %s %s" % (pid, seats.templates[u], u, mod_of(u)))
    for u, s in sorted(seats.at.items(), key=lambda kv: kv[1]):
        if s not in temps:
            continue
        here = [(b, pid) for b, pid in sorted(bench.items(), key=lambda kv: kv[1])
                if seats.templates.get(b) == temps[s]]   # (every seat of its template: it can swap onto each)
        if not here:   # (no benched character can swap onto this seat: nothing to serve or re-point)
            continue
        holder = folder_of(u, "seat %d's holder" % s)
        pkg = os.path.relpath(holder, packages_root).replace(os.sep, "/")
        if pkg.startswith("../") or pkg == "..":
            raise RosterError("%s is not in the packages folder" % holder)
        own, _rest = _per_seat(holder, temps[s], str(s))
        cands = {f: [(u, s, own[f][1])] for f in own}
        for b, pid in here:
            named, rest = _per_seat(folder_of(b, "the benched character"), temps[s], "b%d" % pid)
            for f, (_rel, full) in named.items():
                if f in cands:
                    cands[f].append((b, pid, full))
                else:
                    notes.append("%s: its %s can't be swapped in on seat %d (seat %d's character has no such file)"
                                 % (identity.short(b), f.replace("{seat}", "b%d" % pid), s, s))
            for rel, full in rest.items():   # (its pages and palette, named for it: served from the start)
                head = next(d for d in _patterns(temps[s])[1]
                            if rel.lower().startswith(d.replace("{seat}", "b%d" % pid).lower()))
                game = "content:%s/%s%s" % (pkg, head.replace("{seat}", str(s)), rel.rpartition("/")[2])
                if game.lower() in {k.lower() for k in extra}:
                    raise RosterError("%s is named twice on seat %d" % (game, s))
                extra[game] = (full, None)
        for f, cs in sorted(cands.items()):
            if len(cs) < 2:
                continue
            size = max(os.path.getsize(c[2]) for c in cs)
            seat_path = own[f][0]
            game = "content:%s/%s" % (pkg, seat_path)
            extra[game] = (own[f][1], size)
            for who, sub, src in cs:
                dst = os.path.join(base, str(sub), *seat_path.split("/"))
                _copy(src, dst, size)
                used.add(os.path.normcase(os.path.abspath(dst)))
                lines.append("alias %d %s %s\t%s" % (s, who, game, os.path.abspath(dst)))
    for root, _dirs, names in os.walk(base) if os.path.isdir(base) else ():   # (copies of an earlier start)
        for n in names:
            p = os.path.join(root, n)
            if os.path.normcase(os.path.abspath(p)) not in used:
                try:
                    os.remove(p)
                except OSError:
                    pass
    return {"lines": lines, "extra": extra, "notes": notes}


def write(feature_root, lines, rows=None):
    """roster.txt = lines plus a rows line per benched character with rows ({character uuid: 290 bytes}) -> its
    path. UTF-8, LF, written whole (temp + replace)."""
    from . import charsave
    out = list(lines)
    benched = {ln.split()[3] for ln in lines if ln.startswith("bench ")}
    for u, r in sorted((rows or {}).items()):
        if u in benched and len(r) == charsave.ROW_SIZE:
            out.append("rows %s %s" % (u, bytes(r).hex()))
    path = os.path.join(feature_root, FILE)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    os.replace(tmp, path)
    return path
