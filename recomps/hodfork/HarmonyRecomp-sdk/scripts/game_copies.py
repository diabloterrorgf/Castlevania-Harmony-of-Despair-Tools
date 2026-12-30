#!/usr/bin/env python3
"""The public source holds none of the game's code: this takes it out, and puts it back from your own copy of the game.

Many files under src/hod are copies of the game's functions, as codegen translates them, with our changes between them. In the
public source every stretch of such lines is one line

    //@game MODULE FUNCTION FIRST COUNT

(COUNT lines of FUNCTION in generated/MODULE, from its line FIRST on; line 0 is the one that names the function), and the file's
first line is //@game-copies SHA256 of the whole file. After codegen has translated YOUR game, build.py writes the lines back; the
sum says that the file is the one we built with.

A few of our functions follow the game's statement by statement in other words. They stand between two comments

    // game-like: MODULE FUNCTION {
    // } game-like

and in the public source as //@game-like lines: packed and locked with FUNCTION's own text, so that only the game opens them.
Whole files that quote the game's lines or hold a table of its numbers stand in game_copies_locked.txt: their public copy is locked
the same way. A comment that quotes the line our edit replaces names that line instead: //@game-line MODULE FUNCTION NUMBER

  game_copies.py strip TREE GENERATED   takes the game's lines out of TREE (an export, never a checkout you work in)
  game_copies.py fill  TREE GENERATED   puts them back, in place
  game_copies.py check TREE             lists files with translated lines left in them; exit code 1 when there are any
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
import sys
import zlib
from array import array
from pathlib import Path

HEAD = "//@game-copies "
MARK = "//@game "
MARK_RE = re.compile(r"^//@game (\w+) (\w+) (\d+) (\d+)$")
QUOTE = "//@game-line "
QUOTE_RE = re.compile(r"//@game-line (\w+) (\w+) (\d+)$")
QUOTING = re.compile(r"^(.*// openhod: (?:wide: |lit |was ))(\S.*)$")   # (our edits' comments: what stood there before)
WHOLE = "//@game-file "
WHOLE_RE = re.compile(r"^//@game-file (\w+) (\w+)$")
LOCKED = "scripts/game_copies_locked.txt"
LIKE = "//@game-like "
LIKE_OPEN = re.compile(r"^\s*// game-like: (\w+) (\w+) \{$")
LIKE_CLOSE = re.compile(r"^\s*// \} game-like$")
ENDINGS = (".cpp", ".h", ".inc", ".c")
DEFINE = re.compile(rb"^DEFINE_REX_FUNC\((\w+)\)", re.M)

# What only a translated line looks like: a comment with one PowerPC instruction, a label, a statement on the guest's registers.
ASM = re.compile(r"^\s*// (?:[a-z][a-z0-9_]*[.+-]{0,2})(?: [-\w.,()]+)? ?$")
LABEL = re.compile(r"^\s*loc_[0-9A-F]{4,8}:\s*;?$")
STATEMENT = re.compile(
    r"^\s*(?:(?:ctx\.(?:r|f|v|cr|ctr|lr|xer|fpscr|reserved)\w*[.\s]|--ctx\.ctr|ea = |temp\.\w+ = |REX_(?:STACK_)?STORE_\w+\(|"
    r"(?:REX_CALL_INDIRECT_FUNC|__(?:save|rest)\w+)\(|simde_mm_store|if \(!?ctx\.|goto loc_|\w*sub_[0-9A-F]{8}\(ctx, base\);)).*$")


def translated(line: str) -> bool:
    """Whether a line looks like codegen's."""
    return bool(LABEL.match(line) or STATEMENT.match(line) or (ASM.match(line) and re.search(r"\b(?:[rfv]\d+|cr\d|0x[0-9a-f]{8})\b", line)))


def source_files(tree: Path) -> list[Path]:
    out = []
    for base, dirs, files in os.walk(tree / "src"):
        dirs.sort()
        out += [Path(base) / f for f in sorted(files) if f.endswith(ENDINGS)]
    return out


def read(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def locked_files(tree: Path) -> dict[Path, tuple[str, str]]:
    """The files of game_copies_locked.txt: {file: (module, function that locks it)}."""
    out, path = {}, tree / LOCKED
    for line in read(path).splitlines() if path.is_file() else []:
        if line.strip() and not line.startswith("#"):
            name, module, function, *_ = line.split()
            if not (tree / name).is_file():
                raise SystemExit(f"error: {LOCKED} names {name}, which isn't there")
            out[tree / name] = module, function
    return out


def recomp_files(generated: Path) -> list[tuple[str, Path]]:
    return [(d.name, f) for d in sorted(generated.iterdir()) if d.is_dir()
            for f in sorted(d.glob("*_recomp*.cpp"))]


# ---------------------------------------------------------------- functions of ours that follow the game's
def blocks(lines: list[str]) -> list[tuple[int, int, str, str]]:
    """[(line of the opening comment, line of the closing one, module, function)]"""
    out, start = [], None
    for i, line in enumerate(lines):
        m = LIKE_OPEN.match(line)
        if m and start is None:
            start = (i, m)
        elif LIKE_CLOSE.match(line) and start:
            out.append((start[0], i, start[1][1], start[1][2]))
            start = None
        elif m or LIKE_CLOSE.match(line):
            raise SystemExit(f"error: game-like comments that don't pair up: {line.strip()}")
    if start:
        raise SystemExit("error: a game-like comment without its end")
    return out


def dictionary(function: list[str]) -> bytes:
    return "\n".join(x.strip() for x in function if not x.lstrip().startswith("//")).encode()[-32768:]


def locked(data: bytes, function: list[str], salt: bytes) -> bytes:
    """data and the function's text mixed (the same again opens it): without the game nothing of it can be read. salt: another for each
    text, so that two texts with the same function don't tell anything about each other."""
    key = hashlib.shake_256("\n".join(function).encode() + b"\0" + salt).digest(len(data))
    return bytes(a ^ b for a, b in zip(data, key))


def pack(lines: list[str], function: list[str]) -> list[str]:
    z = zlib.compressobj(9, zlib.DEFLATED, -15, 9, zlib.Z_DEFAULT_STRATEGY, dictionary(function))
    data = z.compress("\n".join(lines).encode()) + z.flush()
    salt = hashlib.sha256("\n".join(function).encode() + b"\0" + data).digest()[:12]
    text = base64.b64encode(salt + locked(data, function, salt)).decode()
    return [f"// ({len(lines)} lines that follow the game's function closely: packed, your own game opens them)"] + \
        [LIKE + text[i:i + 120] for i in range(0, len(text), 120)]


def unpack(lines: list[str], function: list[str]) -> list[str]:
    z = zlib.decompressobj(-15, dictionary(function))
    raw = base64.b64decode("".join(x[len(LIKE):] for x in lines if x.startswith(LIKE)))
    data = locked(raw[12:], function, raw[:12])
    try:
        return (z.decompress(data) + z.flush()).decode("utf-8").split("\n")
    except (zlib.error, UnicodeDecodeError):
        raise SystemExit("error: a part of the source doesn't open with this game's code: another game, title update or SDK") from None


def comment(path: Path) -> str:
    """What stands before our marks in a file whose comments begin with #."""
    return "#" if path.suffix == ".py" else ""


def lock_file(path: Path, module: str, name: str, function: list[str]) -> int:
    raw = path.read_bytes()
    crlf = b"\r\n" in raw and raw.count(b"\r\n") == raw.count(b"\n")
    if b"\r\n" in raw and not crlf:
        raise SystemExit(f"error: {path} has two kinds of line ends")
    lines = raw.replace(b"\r\n", b"\n").decode("utf-8").split("\n")
    if lines[0].startswith(comment(path) + HEAD):
        raise SystemExit(f"error: {path} is stripped already")
    out = [HEAD + hashlib.sha256("\n".join(lines).encode()).hexdigest(), f"{WHOLE}{module} {name}", *pack(lines, function), ""]
    path.write_bytes(("\r\n" if crlf else "\n").join(comment(path) + x if x else x for x in out).encode())
    return len(lines)


def quoted(out: list[str], bodies: dict[tuple[str, str], list[str]]) -> int:
    """A line of ours that says which line of the game it replaces names it instead -> how many did. The place is known: such a line
    stands behind a mark, on the lines after the stretch the mark names."""
    module = function = ""
    at = many = 0
    for i, x in enumerate(out):
        if m := MARK_RE.match(x):
            module, function, at = m[1], m[2], int(m[3]) + int(m[4])
        elif (m := QUOTING.match(x)) and function:
            body = bodies[module, function]
            for k in range(at, min(at + 40, len(body))):
                if body[k].strip() == m[2]:
                    out[i], at, many = f"{m[1]}{QUOTE}{module} {function} {k}", k, many + 1
                    break
    return many


# ---------------------------------------------------------------- strip
class Game:
    """Every line of the translated game, as numbers: those of the lines our files have too, 0 for all others."""

    def __init__(self, generated: Path, wanted: dict[bytes, int]):
        self.ids = array("I")
        self.functions: list[tuple[int, str, str]] = []   # (first line, module, function), by line
        for module, path in recomp_files(generated):
            for line in path.read_bytes().replace(b"\r\n", b"\n").split(b"\n"):
                if line.startswith(b"DEFINE_REX_FUNC("):
                    self.functions.append((len(self.ids), module, line[16:line.index(b")")].decode()))
                    self.ids.append(0)
                else:
                    self.ids.append(wanted.get(line, 0))
            self.functions.append((len(self.ids), "", ""))
            self.ids.append(0)
        self.modules = {f[1] for f in self.functions if f[1]}
        self.starts = [f[0] for f in self.functions]
        self.pairs: dict[tuple[int, int], array] = {}

    def index(self, needed: set[tuple[int, int]]) -> None:
        ids, pairs, last = self.ids, self.pairs, 0
        for i, x in enumerate(ids):
            if x and last and (last, x) in needed:
                pairs.setdefault((last, x), array("I")).append(i - 1)
            last = x

    def starts_at(self, line: int) -> bool:
        return self.place(line)[0] == line

    def place(self, line: int) -> tuple[int, str, str]:
        from bisect import bisect_right
        return self.functions[bisect_right(self.starts, line) - 1]


# Every game has these; the other modules come with DLC. The same lines are in many modules: a file is given those of a module here or
# of one it names itself, so that it needs no DLC it has nothing to do with.
ALWAYS = {"default", "dllalucard", "dllsoma", "dlljonathan", "dllcharlotte", "dllshanoa", "dllaxearmor"}


def runs(lines: list[int], real: list[bool], game: Game, named: set[str]) -> list[tuple[int, int, int]]:
    """[(first line here, count, line in the game)]: the stretches to take out, each inside one function. real: lines that look
    translated; a stretch without one stays."""
    ids, out, i, n, near, used = game.ids, [], 0, len(lines), -1, ALWAYS | named

    def length(at: int, p: int) -> int:
        k = 0
        while at + k < n and lines[at + k] and p + k < len(ids) and ids[p + k] == lines[at + k]:
            k += 1
        return k
    while i < n:
        if not lines[i]:
            i += 1
            continue
        best, where = 0, -1
        if near >= 0:   # (the next lines of the same function, over what our change replaced)
            home = game.place(near - 1)
            for p in range(max(near - 40, home[0] + 1), min(near + 400, len(ids))):
                if game.starts_at(p):
                    break
                if ids[p] == lines[i]:
                    k = length(i, p)
                    if k > best:
                        best, where = k, p
        if best < 12:
            rare = None
            for k in range(0, 60):   # (the rarest pair of lines ahead finds the place)
                if i + k + 1 >= n or not lines[i + k] or not lines[i + k + 1]:
                    break
                found = game.pairs.get((lines[i + k], lines[i + k + 1]))
                if found is None:
                    break
                if rare is None or len(found) < len(rare[1]):
                    rare = (k, found)
                    if len(found) == 1:
                        break
            if rare:
                for p in rare[1][:4000]:
                    if p >= rare[0]:
                        k = length(i, p - rare[0])
                        if k > best or (k == best and k and game.place(where)[1] not in used and game.place(p - rare[0])[1] in used):
                            best, where = k, p - rare[0]
        if best and any(real[i:i + best]):
            out.append((i, best, where))
            near = where + best
            used.add(game.place(where)[1])
            i += best
        else:
            i += 1
    return out


def strip(tree: Path, generated: Path) -> dict[str, int]:
    """Takes the game's lines out of the tree's files -> {file: lines taken out}."""
    texts, wanted, ends, taken = {}, {}, {}, {}
    whole = locked_files(tree)
    keys = functions(generated, set(whole.values()))
    for path, key in whole.items():
        if key not in keys:
            raise SystemExit(f"error: {path}: {' '.join(key)} is no function of codegen's output")
        taken[path.relative_to(tree).as_posix()] = lock_file(path, *key, keys[key])
    for path in source_files(tree):
        if path in whole:
            continue
        raw = path.read_bytes()
        if raw.startswith(HEAD.encode()):
            raise SystemExit(f"error: {path} is stripped already")
        crlf = b"\r\n" in raw and raw.count(b"\r\n") == raw.count(b"\n")
        lines = raw.split(b"\r\n" if crlf else b"\n")
        if b"// game-like: " in raw and not crlf and b"\r\n" in raw:
            raise SystemExit(f"error: {path} has two kinds of line ends")
        if b"// game-like: " in raw or any(translated(x.decode("utf-8", "replace").rstrip("\r")) for x in lines):
            if MARK.encode() in raw or QUOTE.encode() in raw:
                raise SystemExit(f"error: {path} has a line that begins like a mark of ours")
            texts[path], ends[path] = lines, "\r\n" if crlf else "\n"
    for lines in texts.values():
        for x in lines:
            if x.strip() and x.strip() not in (b"{", b"}"):
                wanted.setdefault(x, len(wanted) + 1)
    game = Game(generated, wanted)
    numbers = {p: [wanted.get(x, 0) for x in lines] for p, lines in texts.items()}
    like = {p: blocks([x.decode("utf-8") for x in lines]) for p, lines in texts.items()}
    bodies = functions(generated, {(m, f) for v in like.values() for _, _, m, f in v})
    for p, v in like.items():
        for a, b, *_ in v:
            numbers[p][a:b + 1] = [0] * (b + 1 - a)
    game.index({(a, b) for v in numbers.values() for a, b in zip(v, v[1:]) if a and b})
    results = []
    for path, lines in texts.items():
        real = [translated(x.decode("utf-8", "replace")) for x in lines]
        out, at, count = [HEAD + hashlib.sha256(b"\n".join(lines)).hexdigest()], 0, 0
        said = (path.name + b"\n".join(lines).decode("utf-8")).lower()
        parts = [(first, many, where, None) for first, many, where in runs(numbers[path], real, game, {m for m in game.modules if m in said})]
        parts += [(a + 1, b - a - 1, 0, (m, f)) for a, b, m, f in like[path]]
        for first, many, where, block in sorted(parts, key=lambda p: p[0]):
            out += [x.decode("utf-8") for x in lines[at:first]]
            if block:
                if block not in bodies:
                    raise SystemExit(f"error: {path}: {' '.join(block)} is no function of codegen's output")
                out += pack([x.decode("utf-8") for x in lines[first:first + many]], bodies[block])
            else:
                start, module, function = game.place(where)
                out.append(f"{MARK}{module} {function} {where - start} {many}")
            at, count = first + many, count + many
        if count:
            out += [x.decode("utf-8") for x in lines[at:]]
            results.append((path, out, count))
    named = {(m[1], m[2]) for _, out, _ in results if any(QUOTING.match(x) for x in out) for x in out if (m := MARK_RE.match(x))}
    bodies = functions(generated, named)
    for path, out, count in results:
        if any(QUOTING.match(x) for x in out):
            count += quoted(out, bodies)
        path.write_bytes(ends[path].join(out).encode("utf-8"))
        taken[path.relative_to(tree).as_posix()] = count
    return taken


# ---------------------------------------------------------------- fill
def functions(generated: Path, names: set[tuple[str, str]]) -> dict[tuple[str, str], list[str]]:
    """The translated lines of the functions named: {(module, function): lines, the one that names it first}."""
    out = {}
    modules = {m for m, _ in names}
    for module, path in recomp_files(generated):
        if module not in modules:
            continue
        data = path.read_bytes().replace(b"\r\n", b"\n")
        heads = list(DEFINE.finditer(data))
        for i, h in enumerate(heads):
            key = (module, h[1].decode())
            if key in names:
                out[key] = data[h.start():heads[i + 1].start() if i + 1 < len(heads) else len(data)].decode("utf-8").split("\n")
    return out


def stripped_files(tree: Path) -> list[Path]:
    out = []
    for p in dict.fromkeys([*source_files(tree), *locked_files(tree)]):
        head = (comment(p) + HEAD).encode()
        with p.open("rb") as f:
            if f.read(len(head)) == head:
                out.append(p)
    return out


def fill(tree: Path, generated: Path) -> tuple[int, list[str]]:
    """Writes the game's lines back -> (files complete now, [file: the modules missing]). Lines of a module this game doesn't have (DLC)
    stay named: only that DLC's own code needs them, and a later run with the DLC puts them in. A sum that differs stops
    everything: then codegen's output isn't the one the file was made from."""
    files = {p: read(p).split("\n") for p in stripped_files(tree)}
    ends = {p: "\r\n" if lines[0].endswith("\r") else "\n" for p, lines in files.items()}
    files = {p: [x.removesuffix("\r") for x in lines] if ends[p] == "\r\n" else lines for p, lines in files.items()}
    files = {p: [x.removeprefix(comment(p)) for x in lines] if comment(p) else lines for p, lines in files.items()}
    needed = {(m[1], m[2]) for lines in files.values() for x in lines
              for m in (MARK_RE.match(x), LIKE_OPEN.match(x), WHOLE_RE.match(x), QUOTE_RE.search(x)) if m}
    have = functions(generated, needed)
    modules = {d.name for d in generated.iterdir() if d.is_dir()} if generated.is_dir() else set()
    missing, ready = [], []
    for path, lines in files.items():
        name, out, lack = path.relative_to(tree).as_posix(), [], set()
        if m := WHOLE_RE.match(lines[1]):
            if (m[1], m[2]) not in have:
                raise SystemExit(f"error: {name} needs {m[2]} of {m[1]}, which codegen's output doesn't have")
            lines = [lines[0], *unpack(lines[2:], have[m[1], m[2]])]
        for a, b, module, function in reversed(blocks(lines)):   # (from the end: the line numbers before stay)
            if not any(x.startswith(LIKE) for x in lines[a:b]):
                continue   # (open already)
            if (module, function) in have:
                lines[a + 1:b] = unpack(lines[a + 1:b], have[module, function])
            else:
                lack.add(module)
        for line in lines[1:]:
            m = MARK_RE.match(line)
            q = None if m else QUOTE_RE.search(line)
            if q and (q[1], q[2]) in have:
                out.append(line[:q.start()] + have[q[1], q[2]][int(q[3])].strip())
            elif not m:
                out.append(line)
            elif (m[1], m[2]) in have:
                out += have[m[1], m[2]][int(m[3]):int(m[3]) + int(m[4])]
            elif m[1] in modules:
                raise SystemExit(f"error: {name} needs {m[2]} of {m[1]}, which codegen's output doesn't have")
            else:
                lack.add(m[1])
                out.append(line)
        if lack:
            missing.append(f"{name}: {', '.join(sorted(lack))}")
            ready.append((path, ends[path].join([lines[0]] + out).encode("utf-8")))
            continue
        data = ends[path].join(out).encode("utf-8")   # (the sum is over Unix line ends: git may have changed them)
        if hashlib.sha256("\n".join(out).encode("utf-8")).hexdigest() != lines[0][len(HEAD):].strip():
            raise SystemExit(f"error: {name} doesn't come out as it was made. The game, the title update (2 is needed), the SDK or "
                             "the harmonyrecomp_*.toml files are not the ones of this version")
        ready.append((path, data))
    for path, data in ready:   # (all or nothing)
        path.write_bytes(data)
    return len(ready) - len(missing), missing


# ---------------------------------------------------------------- check
def left(tree: Path, limit: int = 3) -> list[tuple[str, int, int]]:
    """Files with more than `limit` translated lines one after the other: [(file, longest such stretch, all such lines)]."""
    out = []
    for path in source_files(tree):
        longest = now = total = 0
        for line in path.read_bytes().decode("utf-8", "replace").split("\n"):
            if translated(line.rstrip("\r")):
                now, total = now + 1, total + 1
                longest = max(longest, now)
            elif line.strip() and (line.startswith(MARK) or not line.lstrip().startswith("//")):
                now = 0
        if longest > limit:
            out.append((path.relative_to(tree).as_posix(), longest, total))
    return out


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "strip":
        tree = Path(argv[1])
        if (tree / ".git").exists():
            raise SystemExit("error: strip works on an export, not on a checkout")
        taken = strip(tree, Path(argv[2]))
        print(f"{sum(taken.values())} lines of the game taken out of {len(taken)} files")
        return 0
    if len(argv) == 3 and argv[0] == "fill":
        many, missing = fill(Path(argv[1]), Path(argv[2]))
        print(f"{many} files have the game's lines again")
        for m in missing:
            print(f"needs a DLC this game doesn't have: {m}")
        return 0
    if len(argv) == 2 and argv[0] == "check":
        found = left(Path(argv[1]))
        for name, longest, total in found:
            print(f"{name}: {total} translated lines, up to {longest} in a row")
        return 1 if found else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
