"""Steam accounts out of the text Game-sense writes into tracked files (user 2026-12-22): "<steam id 1>", "<steam lobby 1>",
"<steam name 1>" instead. Every writer into such a file goes through a Masker, one per written section, so that the same
account keeps its number there. A run's own folder (not in git) keeps the raw text.

Ids: SteamID64 as decimal and as the game's 16-hex peer id, [U:1:N], STEAM_0:Y:N; lobbies as decimal, 16-hex, [L:1:N] and
the room code of an older Mod Loader (up to 2026-12-26: the lobby id as 13 base-32 characters).
Names: the words of publish/private_words.txt (local, not in git).
publish/publish_snapshot.py refuses to publish what found() finds: the patterns are only here."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
USER, LOBBY = 0x0110000100000000, 0x0186000000000000   # (an account's / a lobby's 64-bit id with account number 0)
KINDS = ("id", "lobby", "name")
CROCK = {c: i for i, c in enumerate("0123456789abcdefghjkmnpqrstvwxyz")}
CROCK.update(o=0, i=1, l=1)   # (as they were read there)

# An id that an evidence line cut short is masked too (dec / hex with fewer digits), except in a UUID's last part.
IDS = re.compile(r"""
    (?<![0-9]) (?P<dec> 7656119[0-9]{4,10} ) (?![0-9])
  | (?<![0-9]) (?P<ldec> 10977524[0-9]{10} ) (?![0-9])
  | (?<![0-9a-f]) (?:0x)? (?P<hex> 0?1100001[0-9a-f]{8} ) (?![0-9a-f])
  | (?<![0-9a-f]) (?:0x)? (?P<lhex> 0?1860000[0-9a-f]{8} ) (?![0-9a-f])
  | (?<![0-9a-f-]) (?:0x)? (?P<cut> 01100001[0-9a-f]{1,7} ) (?![0-9a-f-])
  | \[ U:1:(?P<id3> [0-9]+ ) (?: :[0-9]+ )? \]
  | \b (?-i:U):1:(?P<id3b> [0-9]+ )
  | \b STEAM_[0-5]:(?P<y> [01] ):(?P<id2> [0-9]+ )
  | \[ L:1:(?P<l3> [0-9]+ ) (?: :[0-9]+ )? \]
  | (?: (?<![0-9a-z]) | (?<=\\[nrt]) )   # (a line start inside a repr)
    (?P<code> [0o] [-_.\ ]? 3 [-_.\ ]? [1il] [-_.\ ]? g (?: [-_.\ ]? [0o] ){2} [-_.\ ]? [0-3oil]
      (?: [-_.\ ]? [0-9a-tv-z] ){6} ) (?![0-9a-z])
""", re.X | re.I)


def words_file(root=ROOT):
    """publish/private_words.txt of this checkout; in a git worktree (which has none), the main checkout's."""
    p = os.path.join(root, "publish", "private_words.txt")
    if not os.path.isfile(p) and os.path.isfile(os.path.join(root, ".git")):
        with open(os.path.join(root, ".git"), encoding="utf-8") as f:
            m = re.match(r"gitdir: (.*)[/\\]\.git[/\\]worktrees[/\\]", f.read())
        if m:
            p = os.path.join(m.group(1), "publish", "private_words.txt")
    return p


def private_words(path=None):
    """The words of that file; none without it."""
    try:
        with open(path or words_file(), encoding="utf-8-sig") as f:
            return [w.strip() for w in f if w.strip() and not w.startswith("#")]
    except FileNotFoundError:
        return []


def _word(w):
    """A pattern for the word as it is and as repr() / JSON write its non-ASCII letters."""
    out = []
    for ch in w:
        u = ch.encode("utf-16-be").hex()
        esc = "".join(r"\\+u" + u[i:i + 4] for i in range(0, len(u), 4))
        out.append(re.escape(ch) if ch.isascii() else "(?:%s|%s%s)" % (
            re.escape(ch), esc, r"|\\+x" + u[2:] if ord(ch) < 256 else r"|\\+U%08x" % ord(ch) if ord(ch) > 0xffff else ""))
    return "".join(out)


class Masker:
    """text(s) -> s with accounts, lobbies and names masked; one Masker = one numbering."""

    def __init__(self, words=None):
        ws = sorted(set(private_words() if words is None else words), key=len, reverse=True)
        # (a mark first: never a name inside one, as the word "steam")
        self.names = re.compile("|".join([r"<steam (?:id|lobby|name) \d+>"] + ["(%s)" % _word(w) for w in ws]), re.I)
        self.seen = {k: {} for k in KINDS}   # {kind: {account: number}}
        self.top = dict.fromkeys(KINDS, 0)   # (the highest number used, in text masked earlier too)

    def _tag(self, kind, key):
        if key not in self.seen[kind]:
            self.top[kind] += 1
            self.seen[kind][key] = self.top[kind]
        return "<steam %s %d>" % (kind, self.seen[kind][key])

    @staticmethod
    def _key(m):
        """(kind, account number) of a match; the text itself for a cut id; None for a row of 0/1 digits."""
        g = m.groupdict()
        if g["dec"]:
            return "id", int(g["dec"]) - USER if len(g["dec"]) == 17 else g["dec"]
        if g["ldec"]:
            return "lobby", int(g["ldec"]) - LOBBY
        id3 = g["id3"] or g["id3b"]
        if id3 or g["id2"]:
            return "id", int(id3) if id3 else 2 * int(g["id2"]) + int(g["y"])
        if g["l3"]:
            return "lobby", int(g["l3"])
        if g["code"]:
            n = 0
            for c in re.sub(r"[-_. ]", "", g["code"].lower()):
                n = n << 5 | CROCK[c]
            return "lobby", n - LOBBY
        h = g["hex"] or g["lhex"] or g["cut"]
        if not h.strip("01"):
            return None
        if g["cut"]:
            return "id", h.lower()
        return "lobby" if g["lhex"] else "id", int(h, 16) - (LOBBY if g["lhex"] else USER)

    def _whole(self, key):
        """The one account seen that a cut id is the start of, else the cut text."""
        hits = [k for k in self.seen["id"] if isinstance(k, int) and
                (str(USER + k).startswith(key) or ("%016x" % (USER + k)).startswith(key))]
        return hits[0] if len(hits) == 1 else key

    def found(self, s):
        """The ids and names in s, as they stand there (what text() would mask)."""
        return [m.group() for m in IDS.finditer(s) if self._key(m)] + \
            [m.group() for m in self.names.finditer(s) if m.lastindex]

    def text(self, s):
        s = str(s)
        for kind, n in re.findall(r"<steam (id|lobby|name) (\d+)>", s):
            self.top[kind] = max(self.top[kind], int(n))
        for m in IDS.finditer(s):   # (whole ids first: a cut one before its whole one gets the same number)
            k = self._key(m)
            if k and isinstance(k[1], int):
                self._tag(*k)

        def one(m):
            k = self._key(m)
            if k is None:
                return m.group()
            return self._tag(k[0], k[1] if isinstance(k[1], int) else self._whole(k[1]))
        return self.names.sub(lambda m: self._tag("name", m.lastindex) if m.lastindex else m.group(), IDS.sub(one, s))
