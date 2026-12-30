"""The Enemy Maker's Timeline tab: an AI laid out as blocks on lanes, turned into HoD Script (and read back).

docs/research/EM_TIMELINE_EDITOR_PLAN.md is the design. A timeline is only another way to write HoD Script, as the
Rules and State machine tabs are (enemyai.rules_to_script / graph_to_script): enemyai.to_script calls
timeline_to_script for ai = {"level": "timeline", "timeline": {...}}, and everything after that (the compiler, the
bytecode, both engines, the proxy, builds) is unchanged.

    timeline = {"phases": [{"name", "when"?: cond, "lanes": [{"name", "blocks": [block], "end": end}]}]}

Each lane is one state named after it; its blocks run in order (waits hold the state between them), then its end:
{"to": "loop"} (the state starts over), {"to": "lane", "lane": NAME} or {"to": "random", "choices": [{"lane",
"weight"}]}. Phases switch between blocks: every lane checks the later phases' conditions (latest first) before each
block and before its end. Conditions are the Rules tab's ({"what", "op", "value"}: enemyai._cond_text).

The script has one fixed shape with marker comments (# timeline 1, # phase NAME [when COND], # block KIND[: LABEL],
# end KIND), which read_back() reads into a timeline again; it then compiles what it read and compares that with the
script, so a script opens in the timeline only when nothing in it would be lost (else read-only, with the line).
"""
import re

from .enemyai import FACES, MAX_STATES, MOVES, ScriptError, _cond_text, _ident, _num, _q, _tokens

FORMAT = 1
HEADER = "# timeline %d" % FORMAT
MAX_PHASES = 8
MAX_BLOCKS = 64          # (per lane)
MAX_EVENTS = 8           # (per attack)
MAX_CHOICES = 6          # (a random end's ways)
MAX_SECONDS = 600.0      # (a block's own time)
MAX_UNTIL = 60.0         # (the longest an "until" block waits for its condition)
DEFAULT_MAX = 5.0
VAR_T, VAR_R = "tl_t", "tl_r"
NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,30}\Z")
LABEL_RE = re.compile(r"[A-Za-z0-9 _.,!?'\-]{0,40}\Z")
SAY_RE = re.compile(r"[A-Za-z0-9 _.,!?'\-:;()/+=%]{1,63}\Z")
VOICE_RE = re.compile(r"VX_[A-Z0-9_]{1,40}\Z")
OWN_SOUND_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_ \-]{0,23}\Z")   # (enemyai.SOUND_NAME_RE)
# (the Rules tab's conditions: enemyai._cond_text's table)
WHATS = ("player_distance", "home_distance", "player_dx", "player_dy", "hp_percent", "time_in_state", "on_ground",
         "wall_ahead", "ledge_ahead", "anim_done", "facing_player", "players")
OPS = ("<", "<=", ">", ">=", "==", "!=")
MOVE_MODES = tuple(MOVES) + ("path",)
TIMED = ("move", "wait", "windup", "attack", "cooldown", "jump")   # (kinds that can take time)
EVENTS = ("shoot", "sound", "voice", "effect", "say")
KINDS = TIMED + ("face", "turn", "set", "goto_if", "goto_chance") + EVENTS
SETS = ("gravity", "walls", "harmless", "leash", "attack_own", "own_state")
I1, I2 = "    ", "        "


class TimelineError(ScriptError):
    """A timeline that can't be made into a script; .where = (phase, lane, block) indexes (block "end": the lane end,
    None: the lane or phase itself)."""

    def __init__(self, msg, where=None):
        super().__init__(msg)
        self.where = where


# ------------------------------------------------------------------------------------------------ timeline -> script
def _fnum(v, what, lo=None, hi=None, where=None, whole=False):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        try:
            v = float(v)
        except (TypeError, ValueError, OverflowError):
            raise TimelineError("%s is not a number" % what, where)
    v = float(v)
    if v != v or v in (float("inf"), float("-inf")):
        raise TimelineError("%s is not a number" % what, where)
    if lo is not None and v < lo or hi is not None and v > hi:
        raise TimelineError("%s must be %s to %s" % (what, _num(lo), _num(hi)) if hi is not None
                            else "%s must be at least %s" % (what, _num(lo)), where)
    if whole and v != int(v):
        raise TimelineError("%s must be a whole number" % what, where)
    return round(v, 6)


def _cond(c, where):
    if not isinstance(c, dict):
        raise TimelineError("a condition is missing", where)
    if c.get("what") != "always" and (c.get("what") not in WHATS or c.get("op", "<") not in OPS):
        raise TimelineError("unknown condition %r" % (c.get("what"),), where)
    try:
        return _cond_text(c)
    except ScriptError as e:
        raise TimelineError(str(e), where)


def _event_line(b, where):
    """One instant action (a block or an attack's event) as its line."""
    d = b.get("kind") or b.get("do")
    if d == "shoot":
        try:
            name = _q(b.get("name", ""))
        except ScriptError as e:
            raise TimelineError(str(e), where)
        s = "shoot %s speed %s angle %s" % (name, _num(_fnum(b.get("speed", 3), "the shot's speed", 0, 64, where)),
                                            _num(_fnum(b.get("angle", 0), "the shot's angle", -360, 360, where)))
        frm = b.get("from")
        if frm is not None:
            if not isinstance(frm, (list, tuple)) or len(frm) != 2:
                raise TimelineError("a shot's 'from' is two numbers (px ahead, px down)", where)
            s += " from %s, %s" % (_num(_fnum(frm[0], "from x", -512, 512, where)),
                                   _num(_fnum(frm[1], "from y", -512, 512, where)))
        return s
    if d == "sound":
        if b.get("name"):   # (one of its own sounds, by name)
            n = str(b["name"])
            if not OWN_SOUND_RE.match(n):
                raise TimelineError("bad sound name %r" % n[:24], where)
            return 'sound "%s"' % n
        return "sound %s" % _num(_fnum(b.get("n", 0), "the sound number", 0, 65535, where, whole=True))
    if d == "voice":
        n = str(b.get("name") or "")
        if not VOICE_RE.match(n):
            raise TimelineError("a voice is a VX_ name (e.g. VX_PROS_ATK)", where)
        return 'voice "%s"' % n
    if d == "effect":
        s = "effect %s" % _num(_fnum(b.get("n", 0), "the effect number", 0, 65535, where, whole=True))
        at = b.get("pos")   # (where: px ahead, px down; an attack's event "at" is its time)
        if at is not None:
            if not isinstance(at, (list, tuple)) or len(at) != 2:
                raise TimelineError("an effect's place is two numbers (px ahead, px down)", where)
            s += " at %s, %s" % (_num(_fnum(at[0], "at x", -512, 512, where)), _num(_fnum(at[1], "at y", -512, 512, where)))
        return s
    if d == "say":
        t = str(b.get("text") or "")
        if not SAY_RE.match(t):
            raise TimelineError("say: 1 to 63 letters, digits and plain punctuation (no quotes or #)", where)
        return 'say "%s"' % t
    raise TimelineError("unknown action %r" % (d,), where)


def _until(cond_text, mx, where, frame_first=False, paren=True):
    """The lines that wait until cond_text holds, at most mx seconds from here."""
    out = [I1 + "%s = time_in_state + %s" % (VAR_T, _num(_fnum(mx, "its longest time", 0.05, MAX_UNTIL, where)))]
    if frame_first:
        out.append(I1 + "wait 0")
    out += [I1 + "while not %s and time_in_state < %s:" % ("(%s)" % cond_text if paren else cond_text, VAR_T),
            I2 + "wait 0"]
    return out


def _secs(b, where, what="its time"):
    return _num(_fnum(b.get("seconds", 1), what, 0, MAX_SECONDS, where))


def _block_lines(b, lanes, where):
    if not isinstance(b, dict):
        raise TimelineError("a block is damaged", where)
    k = b.get("kind")
    out = []
    if k == "move":
        m = b.get("mode", "toward")
        if m not in MOVE_MODES:
            raise TimelineError("unknown move %r" % (m,), where)
        if m == "stop":
            out.append(I1 + "move stop")
        elif m == "path":
            sp = _fnum(b.get("speed", 0), "the speed", 0, 64, where)
            out.append(I1 + "move path" + (" %s" % _num(sp) if sp else ""))
        else:
            pre = {"toward": "toward player", "away": "away player", "fly": "fly toward player"}.get(m, m)
            out.append(I1 + "move %s %s" % (pre, _num(_fnum(b.get("speed", 1), "the speed", 0, 64, where))))
        if b.get("until") is not None:
            out += _until(_cond(b["until"], where), b.get("max", DEFAULT_MAX), where)
        elif b.get("seconds") is not None:
            out.append(I1 + "wait %s" % _secs(b, where))
        return out
    if k == "wait":
        s = _fnum(b.get("seconds", 1), "its time", 0, MAX_SECONDS, where)
        if b.get("to") is not None:
            t = _fnum(b["to"], "its longest time", 0, MAX_SECONDS, where)
            if t <= s:
                raise TimelineError("a random wait's longest time must be above its shortest", where)
            return [I1 + "wait random(%s, %s)" % (_num(s), _num(t))]
        return [I1 + "wait %s" % _num(s)]
    if k in ("windup", "attack"):
        if b.get("face"):
            out.append(I1 + "face player")
        out.append(I1 + "%s %s" % ("anim" if k == "windup" else "attack",
                                   _num(_fnum(b.get("anim", 1), "the animation", 0, 255, where, whole=True))))
        done = bool(b.get("until_done"))
        if done:
            mx = _fnum(b.get("max", DEFAULT_MAX), "its longest time", 0.05, MAX_UNTIL, where)
            out.append(I1 + "%s = time_in_state + %s" % (VAR_T, _num(mx)))
        else:
            secs = _fnum(b.get("seconds", 1), "its time", 0, MAX_SECONDS, where)
        evs = b.get("events") or [] if k == "attack" else []
        if not isinstance(evs, list) or len(evs) > MAX_EVENTS:
            raise TimelineError("an attack has at most %d timed actions" % MAX_EVENTS, where)
        at = 0.0
        for e in sorted(evs, key=lambda e: _fnum((e or {}).get("at", 0), "a timed action's time", 0, MAX_SECONDS, where)):
            t = _fnum(e.get("at", 0), "a timed action's time", 0, MAX_SECONDS, where)
            if t > (mx if done else secs):
                raise TimelineError("a timed action at %s s lies after the attack's end (%s s)"
                                    % (_num(t), _num(mx if done else secs)), where)
            if round(t - at, 6) > 0:
                out.append(I1 + "wait %s" % _num(round(t - at, 6)))
            at = t
            out.append(I1 + _event_line(e, where))
        if done:
            out += [I1 + "wait 0", I1 + "while not anim_done and time_in_state < %s:" % VAR_T, I2 + "wait 0"]
        elif round(secs - at, 6) > 0:
            out.append(I1 + "wait %s" % _num(round(secs - at, 6)))
        return out
    if k == "cooldown":
        if b.get("stop", True):
            out.append(I1 + "move stop")
        return out + [I1 + "wait %s" % _secs(b, where)]
    if k == "face":
        if b.get("to", "player") not in FACES:
            raise TimelineError("unknown facing %r" % (b.get("to"),), where)
        return [I1 + "face %s" % b.get("to", "player")]
    if k == "turn":
        return [I1 + "turn"]
    if k == "jump":
        out.append(I1 + "jump %s" % _num(_fnum(b.get("height", 48), "the jump's height", 0, 1700, where)))
        if b.get("land"):
            out += _until("on_ground", b.get("max", DEFAULT_MAX), where, frame_first=True, paren=False)
        return out
    if k in EVENTS:
        return [I1 + _event_line(b, where)]
    if k == "set":
        w = b.get("what")
        if w in ("gravity", "walls", "harmless"):
            return [I1 + "%s %s" % (w, "on" if b.get("on", True) else "off")]
        if w == "leash":
            return [I1 + "leash %s" % _num(_fnum(b.get("value", 0), "the range", 0, 100000, where))]
        if w == "attack_own":
            return [I1 + "attack own %s" % _num(_fnum(b.get("n", 1), "its own attack's number", 1, 4, where, whole=True))]
        if w == "own_state":
            s = I1 + "own state %s" % _num(_fnum(b.get("n", 1), "the state number", 0, 255, where, whole=True))
            if b.get("column") is not None:
                s += ", %s" % _num(_fnum(b["column"], "the column", 0, 255, where, whole=True))
            return [s]
        raise TimelineError("unknown setting %r" % (w,), where)
    if k == "goto_if":
        return [I1 + "if %s:" % _cond(b.get("when"), where), I2 + "goto %s" % _lane_ref(b.get("lane"), lanes, where)]
    if k == "goto_chance":
        p = _fnum(b.get("percent", 50), "the chance", 0, 100, where)
        return [I1 + "if chance(%s):" % _num(p), I2 + "goto %s" % _lane_ref(b.get("lane"), lanes, where)]
    raise TimelineError("unknown block %r" % (k,), where)


def _lane_ref(n, lanes, where):
    if n not in lanes:
        raise TimelineError("it goes to lane %r, which does not exist" % (n,), where)
    if where and lanes[n][0] != where[0]:   # (phases are left only by their checks, and never for an earlier one)
        raise TimelineError("it goes to lane %s of another phase: a lane goes only to lanes of its own phase (a later "
                            "phase starts by its condition)" % n, where)
    return n


def _end_lines(end, lanes, where):
    end = end if isinstance(end, dict) else {"to": "loop"}
    to = end.get("to", "loop")
    if to == "loop":
        return "loop", []
    if to == "lane":
        return "lane", [I1 + "goto %s" % _lane_ref(end.get("lane"), lanes, where)]
    if to == "random":
        ch = end.get("choices")
        if not isinstance(ch, list) or not 2 <= len(ch) <= MAX_CHOICES:
            raise TimelineError("a random end picks between 2 and %d lanes" % MAX_CHOICES, where)
        ws = [_fnum((c or {}).get("weight", 1), "a weight", 0.001, 100000, where) for c in ch]
        names = [_lane_ref((c or {}).get("lane"), lanes, where) for c in ch]
        out, cum = [I1 + "%s = random(0, %s)" % (VAR_R, _num(round(sum(ws), 6)))], 0.0
        for i, (w, n) in enumerate(zip(ws, names)):
            cum = round(cum + w, 6)
            if i == len(ch) - 1:
                out.append(I1 + "else:")
            else:
                out.append(I1 + "%s %s < %s:" % ("if" if i == 0 else "elif", VAR_R, _num(cum)))
            out.append(I2 + "goto %s" % n)
        return "random", out
    raise TimelineError("unknown lane end %r" % (to,), where)


def _shape(tl):
    """Checks the outline: -> (phases, {lane name: (phase, lane)})."""
    if not isinstance(tl, dict) or not isinstance(tl.get("phases"), list) or not tl["phases"]:
        raise TimelineError("the timeline has no phase")
    phases = tl["phases"]
    if len(phases) > MAX_PHASES:
        raise TimelineError("at most %d phases" % MAX_PHASES)
    lanes, pnames = {}, set()
    for i, p in enumerate(phases):
        if not isinstance(p, dict) or not isinstance(p.get("lanes"), list) or not p["lanes"]:
            raise TimelineError("phase %d has no lane" % (i + 1), (i, None, None))
        pn = str(p.get("name") or "")
        if not NAME_RE.match(pn) or pn in pnames:
            raise TimelineError("phase names: letters, digits and _, each once (%r)" % pn[:30], (i, None, None))
        pnames.add(pn)
        if i and p.get("when") is None:
            raise TimelineError("phase %s needs a condition (when it starts)" % pn, (i, None, None))
        if i and isinstance(p.get("when"), dict) and p["when"].get("what") in ("time_in_state", "always"):
            raise TimelineError("phase %s: a phase can't start on %s (seconds in a state start again at every lane)"
                                % (pn, "always" if p["when"].get("what") == "always" else "seconds in this state"),
                                (i, None, None))
        for j, ln in enumerate(p["lanes"]):
            if not isinstance(ln, dict):
                raise TimelineError("a lane is damaged", (i, j, None))
            n = str(ln.get("name") or "")
            try:
                _ident(n)
            except ScriptError:
                raise TimelineError("lane names: letters, digits and _, not a command or sensor name (%r)" % n[:30],
                                    (i, j, None))
            if n in lanes or n in (VAR_T, VAR_R):
                raise TimelineError("two lanes are called %s" % n if n in lanes else "%s is the timeline's own name" % n,
                                    (i, j, None))
            if not isinstance(ln.get("blocks", []), list) or len(ln.get("blocks") or []) > MAX_BLOCKS:
                raise TimelineError("a lane holds at most %d blocks" % MAX_BLOCKS, (i, j, None))
            lanes[n] = (i, j)
    if len(lanes) > MAX_STATES:
        raise TimelineError("at most %d lanes (the AI's state limit)" % MAX_STATES)
    return phases, lanes


def _checks(phases, i):
    """The phase checks of a lane in phase i: the later phases', latest first."""
    out = []
    for p in reversed(phases[i + 1:]):
        out += [I1 + "if %s:" % _cond(p["when"], (phases.index(p), None, None)), I2 + "goto %s" % p["lanes"][0]["name"]]
    return out


def compile_timeline(tl):
    """A timeline -> (HoD Script, block map). The map: [{"phase", "lane", "block" (index, or "end"), "state", "first",
    "last"}] with the script lines (1 first) each block made, marker line included. A TimelineError's text starts
    with where it is ("lane NAME, block N (KIND): ..."), as the tab marks that block."""
    try:
        return _compile(tl)
    except TimelineError as e:
        w = e.where
        if not w or not isinstance(tl, dict):
            raise
        try:
            p = tl["phases"][w[0]]
            if w[1] is None:
                pre = "phase %s: " % p.get("name")
            else:
                ln = p["lanes"][w[1]]
                pre = "lane %s, " % ln.get("name") + ("its end: " if w[2] == "end" else "" if w[2] is None else
                                                      "block %d (%s): " % (w[2] + 1, ln["blocks"][w[2]].get("kind")))
                pre = pre.rstrip(", ") + ": " if w[2] is None else pre
        except (KeyError, IndexError, TypeError, AttributeError):
            raise e
        raise TimelineError(pre + e.args[0], w)


def _compile(tl):
    phases, lanes = _shape(tl)
    out, bmap = [HEADER], []

    def add(lines):
        out.extend(lines)
        return len(out)
    for i, p in enumerate(phases):
        out.append("# phase %s" % p["name"] + (" when %s" % _cond(p["when"], (i, None, None)) if i else ""))
        checks = _checks(phases, i)
        for j, ln in enumerate(p["lanes"]):
            out.append("state %s:" % ln["name"])
            add(checks)
            for k, b in enumerate(ln.get("blocks") or []):
                where = (i, j, k)
                label = str((b or {}).get("label") or "").strip() if isinstance(b, dict) else ""
                if not LABEL_RE.match(label):
                    raise TimelineError("a block's label: letters, digits, spaces and . , ! ? ' - (at most 40)", where)
                first = add([I1 + "# block %s" % (b.get("kind") if isinstance(b, dict) else "?") +
                             (": %s" % label if label else "")])
                last = add(_block_lines(b, lanes, where))
                bmap.append({"phase": i, "lane": j, "block": k, "state": ln["name"], "first": first, "last": last})
                add(checks)
            kind, lines = _end_lines(ln.get("end"), lanes, (i, j, "end"))
            if not checks and not lines and not ln.get("blocks"):
                lines = [I1 + "stop"]   # (an empty lane: a state needs a line)
            first = add([I1 + "# end %s" % kind])
            last = add(lines)
            bmap.append({"phase": i, "lane": j, "block": "end", "state": ln["name"], "first": first, "last": last})
    return "\n".join(out) + "\n", bmap


def timeline_to_script(tl):
    """A timeline -> HoD Script (enemyai.to_script's "timeline" level)."""
    return compile_timeline(tl)[0]


def canonical(tl):
    """A timeline as read_back gives it again: the same script, default fields left out (face / land false, stop
    true, no events, an empty label), numbers as the script writes them. For comparing timelines."""
    import json
    out = json.loads(json.dumps(tl))
    for p in out.get("phases") or []:
        if not p.get("when"):
            p.pop("when", None)
        for ln in p.get("lanes") or []:
            ln.setdefault("end", {"to": "loop"})
            ln.setdefault("blocks", [])
            for b in ln["blocks"]:
                for k, dflt in (("face", False), ("land", False), ("stop", True), ("events", []), ("label", "")):
                    if k in b and b[k] == dflt:
                        del b[k]
                if b.get("kind") == "jump" and not b.get("land"):
                    b.pop("max", None)
    return json.loads(json.dumps(out), parse_float=lambda x: (lambda v: int(v) if v == int(v) else v)(float(x)),
                      parse_int=int)


def pc_line(lines, pc):
    """The script line of the statement the AI stands in (enemyai compile meta "lines", a preview row's "pc"): the
    last statement that starts before pc (pc is past the op that paused it)."""
    best = 0
    for off, ln in lines:
        if off < pc:
            best = ln
        else:
            break
    return best


def block_at(bmap, line):
    """The block map entry whose lines hold script line `line`, or None."""
    for e in bmap:
        if e["first"] <= line <= e["last"]:
            return e
    return None


# ------------------------------------------------------------------------------------------------ script -> timeline
class _Unreadable(Exception):
    def __init__(self, line, why):
        super().__init__(why)
        self.line, self.why = line, why


def _norm(code, ln):
    """A code line's tokens as one canonical text: tokens split by one space, numbers as enemyai._num writes them."""
    out = []
    for k, v in _tokens(code, ln):
        out.append(_num(v) if k == "num" else '"%s"' % v if k == "str" else v)
    return " ".join(out)


def _items(script):
    """[(line, indent, code text normalised or "", comment)] of the lines that are not blank."""
    out = []
    for i, raw in enumerate(script.replace("\t", "    ").split("\n"), 1):
        code, hash_, comment = raw.partition("#")
        if not code.strip() and not hash_:
            continue
        try:
            norm = _norm(code, i) if code.strip() else ""
        except ScriptError:
            raise _Unreadable(i, "a line the AI language can't read")
        indent = len(code) - len(code.lstrip(" ")) if code.strip() else len(raw) - len(raw.lstrip(" "))
        out.append((i, indent, norm, comment.strip() if hash_ else None))
    return out


NUM = r"-? ?\d+(?:\.\d+)?"
_COND_RE = re.compile(r"(.+?) (<=|>=|==|!=|<|>) (%s)\Z" % NUM)


def _cond_texts():
    return {_norm(_cond_text({"what": w, "op": "<", "value": 0}).rsplit(" < ", 1)[0], 0): w for w in WHATS}


def _fl(s):
    v = float(s.replace(" ", ""))
    return int(v) if v == int(v) else v


_FLAGS = ("on_ground", "wall_ahead", "ledge_ahead", "anim_done", "facing_player")
_BARE_RE = re.compile(r"\b(%s) == ([01])(?![\d.])" % "|".join(_FLAGS))


def _bare(text):
    """A line with its yes / no questions as a script in Lua asks them (enemypages.py): `on_ground`, `not on_ground`, `players`."""
    return _BARE_RE.sub(lambda m: m.group(1) if m.group(2) == "1" else "not " + m.group(1), text).replace("players > 0 :", "players :")


def _read_cond(text, ln):
    if text == "1":
        return {"what": "always"}
    m = re.fullmatch(r"(not )?(%s|players)" % "|".join(_FLAGS), text)   # (from a script in Lua: _bare)
    if m:
        return {"what": m.group(2), "op": ">", "value": 0} if m.group(2) == "players" and not m.group(1) else {"what": m.group(2), "op": "==", "value": 0 if m.group(1) else 1}
    m = _COND_RE.match(text)
    what = m and _cond_texts().get(m.group(1))
    if not what:
        raise _Unreadable(ln, "a condition the timeline has no box for")
    return {"what": what, "op": m.group(2), "value": _fl(m.group(3))}


class _Lines:
    """A block's code lines, read one by one: (indent, text) patterns."""

    def __init__(self, items, ln):
        self.items, self.i, self.ln = items, 0, ln

    def peek(self, indent, rx):
        if self.i < len(self.items):
            ln, ind, text, _ = self.items[self.i]
            m = ind == indent and re.fullmatch(rx, text)
            return m or None
        return None

    def take(self, indent, rx, why="a line the timeline does not make here"):
        m = self.peek(indent, rx)
        if not m:
            raise _Unreadable(self.items[self.i][0] if self.i < len(self.items) else self.ln, why)
        self.i += 1
        return m

    def opt(self, indent, rx):
        m = self.peek(indent, rx)
        if m:
            self.i += 1
        return m

    def done(self):
        if self.i < len(self.items):
            raise _Unreadable(self.items[self.i][0], "a line the timeline does not make here")


_MOVE_RE = r"move (stop|path(?: (%s))?|toward player (%s)|away player (%s)|fly toward player (%s)|(forward|home|patrol|hover) (%s))" % ((NUM,) * 5)
_SHOOT_RE = r'shoot "([^"]*)" speed (%s) angle (%s)(?: from (%s) , (%s))?' % ((NUM,) * 4)


def _read_event(text, ln):
    m = re.fullmatch(_SHOOT_RE, text)
    if m:
        e = {"kind": "shoot", "name": m.group(1), "speed": _fl(m.group(2)), "angle": _fl(m.group(3))}
        if m.group(4) is not None:
            e["from"] = [_fl(m.group(4)), _fl(m.group(5))]
        return e
    m = re.fullmatch(r'sound (?:"([^"]*)"|(%s))' % NUM, text)
    if m:
        return {"kind": "sound", "name": m.group(1)} if m.group(1) is not None else {"kind": "sound", "n": _fl(m.group(2))}
    m = re.fullmatch(r'voice "([^"]*)"', text)
    if m:
        return {"kind": "voice", "name": m.group(1)}
    m = re.fullmatch(r"effect (%s)(?: at (%s) , (%s))?" % ((NUM,) * 3), text)
    if m:
        e = {"kind": "effect", "n": _fl(m.group(1))}
        if m.group(2) is not None:
            e["pos"] = [_fl(m.group(2)), _fl(m.group(3))]
        return e
    m = re.fullmatch(r'say "([^"]*)"', text)
    if m:
        return {"kind": "say", "text": m.group(1)}
    raise _Unreadable(ln, "an action the timeline has no block for")


def _read_until(r):
    """`tl_t = time_in_state + MAX` -> MAX."""
    return _fl(r.take(4, r"%s = time_in_state \+ (%s)" % (VAR_T, NUM)).group(1))


def _read_block(kind, items, ln):
    r, b = _Lines(items, ln), {"kind": kind}
    if kind == "move":
        m = r.take(4, _MOVE_RE)
        w = m.group(1)
        if w == "stop":
            b["mode"] = "stop"
        elif w.startswith("path"):
            b["mode"] = "path"
            if m.group(2):
                b["speed"] = _fl(m.group(2))
        else:
            mode, sp = next((md, m.group(g)) for md, g in (("toward", 3), ("away", 4), ("fly", 5), (m.group(6), 7))
                            if m.group(g) is not None)
            b.update(mode=mode, speed=_fl(sp))
        if r.peek(4, r"%s = .*" % VAR_T):
            b["max"] = _read_until(r)
            m = r.take(4, r"while (?:not \( (.+) \)|not (\w+)|(\w+)) and time_in_state < %s :" % VAR_T)
            b["until"] = _read_cond(m.group(1) or m.group(2) or "not " + m.group(3), r.items[r.i - 1][0])
            r.take(8, r"wait 0")
        else:
            m = r.opt(4, r"wait (%s)" % NUM)
            if m:
                b["seconds"] = _fl(m.group(1))
    elif kind == "wait":
        m = r.take(4, r"wait (?:(%s)|random \( (%s) , (%s) \))" % ((NUM,) * 3))
        if m.group(1) is not None:
            b["seconds"] = _fl(m.group(1))
        else:
            b.update(seconds=_fl(m.group(2)), to=_fl(m.group(3)))
    elif kind in ("windup", "attack"):
        if r.opt(4, r"face player"):
            b["face"] = True
        b["anim"] = _fl(r.take(4, r"%s (%s)" % ("anim" if kind == "windup" else "attack", NUM)).group(1))
        done = bool(r.peek(4, r"%s = .*" % VAR_T))
        if done:
            b["until_done"], b["max"] = True, _read_until(r)
        at, evs = 0.0, []
        while r.i < len(r.items):
            if done and r.peek(4, r"wait 0") and r.i + 1 < len(r.items) and r.items[r.i + 1][2].startswith("while"):
                break
            m = r.opt(4, r"wait (%s)" % NUM)
            if m:
                at = round(at + float(m.group(1).replace(" ", "")), 6)
                continue
            if kind == "windup":
                break
            ln2, ind, text, _ = r.items[r.i]
            if ind != 4:
                break
            e = _read_event(text, ln2)
            e.pop("kind")
            e = dict({"at": int(at) if at == int(at) else at, "do": _read_event(text, ln2)["kind"]}, **e)
            evs.append(e)
            r.i += 1
        if evs:
            b["events"] = evs
        if done:
            r.take(4, r"wait 0")
            r.take(4, r"while not anim_done and time_in_state < %s :" % VAR_T)
            r.take(8, r"wait 0")
        else:
            b["seconds"] = int(at) if at == int(at) else at
    elif kind == "cooldown":
        if not r.opt(4, r"move stop"):
            b["stop"] = False
        b["seconds"] = _fl(r.take(4, r"wait (%s)" % NUM).group(1))
    elif kind == "face":
        b["to"] = r.take(4, r"face (%s)" % "|".join(FACES)).group(1)
    elif kind == "turn":
        r.take(4, r"turn")
    elif kind == "jump":
        b["height"] = _fl(r.take(4, r"jump (%s)" % NUM).group(1))
        if r.peek(4, r"%s = .*" % VAR_T):
            b["land"], b["max"] = True, _read_until(r)
            r.take(4, r"wait 0")
            r.take(4, r"while not on_ground and time_in_state < %s :" % VAR_T)
            r.take(8, r"wait 0")
    elif kind in EVENTS:
        ln2, ind, text, _ = r.items[0] if r.items else (ln, 0, "", None)
        if ind != 4:
            raise _Unreadable(ln2, "a line the timeline does not make here")
        e = _read_event(text, ln2)
        if e["kind"] != kind:
            raise _Unreadable(ln2, "this block's line is another action")
        b, r.i = e, 1
    elif kind == "set":
        m = r.take(4, r"(gravity|walls|harmless) (on|off)|leash (%s)|attack own (%s)|own state (%s)(?: , (%s))?"
                   % ((NUM,) * 4))
        if m.group(1):
            b.update(what=m.group(1), on=m.group(2) == "on")
        elif m.group(3) is not None:
            b.update(what="leash", value=_fl(m.group(3)))
        elif m.group(4) is not None:
            b.update(what="attack_own", n=_fl(m.group(4)))
        else:
            b.update(what="own_state", n=_fl(m.group(5)))
            if m.group(6) is not None:
                b["column"] = _fl(m.group(6))
    elif kind == "goto_if":
        m = r.take(4, r"if (.+) :")
        b["when"] = _read_cond(m.group(1), r.items[r.i - 1][0])
        b["lane"] = r.take(8, r"goto (\w+)").group(1)
    elif kind == "goto_chance":
        b["percent"] = _fl(r.take(4, r"if chance \( (%s) \) :" % NUM).group(1))
        b["lane"] = r.take(8, r"goto (\w+)").group(1)
    else:
        raise _Unreadable(ln, "a block kind the timeline does not have (%s)" % kind)
    r.done()
    return b


def _read_end(kind, items, ln):
    r = _Lines(items, ln)
    if kind == "loop":
        end = {"to": "loop"}
        r.opt(4, r"stop")   # (an empty lane's one line; the compare after reading says whether it belongs)
    elif kind == "lane":
        end = {"to": "lane", "lane": r.take(4, r"goto (\w+)").group(1)}
    elif kind == "random":
        r.take(4, r"%s = random \( 0 , (%s) \)" % (VAR_R, NUM))
        choices, cum = [], 0.0
        while True:
            m = r.opt(4, r"(?:if|elif) %s < (%s) :" % (VAR_R, NUM))
            if not m:
                r.take(4, r"else :")
                choices.append({"lane": r.take(8, r"goto (\w+)").group(1), "weight": None})
                break
            c = float(m.group(1).replace(" ", ""))
            w = round(c - cum, 6)
            cum = c
            choices.append({"lane": r.take(8, r"goto (\w+)").group(1), "weight": int(w) if w == int(w) else w})
        total = r.items[0][2].rsplit(" ", 2)[-2]
        last = round(float(total.replace(" ", "")) - cum, 6)
        choices[-1]["weight"] = int(last) if last == int(last) else last
        end = {"to": "random", "choices": choices}
    else:
        raise _Unreadable(ln, "a lane end the timeline does not have (%s)" % kind)
    r.done()
    return end


def script_to_timeline(script):
    """HoD Script in the timeline's own shape -> a timeline (raises _Unreadable(line, why) when it is not)."""
    items = _items(str(script or ""))
    if not items or items[0][2] or items[0][3] != HEADER[2:]:
        raise _Unreadable(items[0][0] if items else 1, "it was not made by the timeline (no '%s' first line)" % HEADER)
    phases, cur_p, cur_l = [], None, None
    for it in items[1:]:
        ln, ind, code, com = it
        if not code and ind == 0 and com is not None and com.startswith("phase "):
            m = re.fullmatch(r"phase (\w+)(?: when (.+))?", com)
            if not m:
                raise _Unreadable(ln, "a damaged phase line")
            cur_p = {"name": m.group(1), "lanes": [], "_when": (m.group(2), ln)}
            phases.append(cur_p)
            cur_l = None
            continue
        if ind == 0 and code:
            m = re.fullmatch(r"state (\w+) :", code)
            if not m or cur_p is None:
                raise _Unreadable(ln, "a line the timeline does not make here")
            cur_l = {"name": m.group(1), "_items": [], "_ln": ln}
            cur_p["lanes"].append(cur_l)
            continue
        if cur_l is None:
            raise _Unreadable(ln, "a line the timeline does not make here")
        cur_l["_items"].append(it)
    if not phases:
        raise _Unreadable(items[0][0], "it has no phase")
    for i, p in enumerate(phases):
        w, ln = p.pop("_when")
        if i:
            if w is None:
                raise _Unreadable(ln, "a later phase needs its condition")
            try:
                p["when"] = _read_cond(_norm(w, ln), ln)
            except ScriptError:
                raise _Unreadable(ln, "a damaged phase condition")
        elif w is not None:
            raise _Unreadable(ln, "the first phase has no condition")
    # (the phase checks each lane must hold, as the compiler writes them)
    shaped = {"phases": [{"name": p["name"], "when": p.get("when"), "lanes": [{"name": l["name"]} for l in p["lanes"]]}
                         for p in phases]}
    for i, p in enumerate(phases):
        try:
            want = [(len(x) - len(x.lstrip(" ")), _norm(x, 0)) for x in _checks(shaped["phases"], i)]
        except ScriptError as e:
            raise _Unreadable(p["lanes"][0]["_ln"] if p["lanes"] else 1, str(e))
        for lane in p["lanes"]:
            its, ln0 = lane.pop("_items"), lane.pop("_ln")
            segs, cur = [("top", None, ln0, [])], None   # (code lines between markers)
            for it in its:
                ln, ind, code, com = it
                if not code:
                    m = re.fullmatch(r"(block|end) (\w+)(?:: (.*))?", com or "")
                    if not m or ind != 4 or (m.group(1) == "end" and m.group(3) is not None):
                        raise _Unreadable(ln, "a comment the timeline does not make")
                    segs.append((m.group(1), (m.group(2), m.group(3)), ln, []))
                    continue
                segs[-1][3].append(it)
            if segs[-1][0] != "end" or [s[0] for s in segs].count("end") != 1:
                raise _Unreadable(ln0, "a lane without its '# end' line")
            blocks = []
            for n, (what, kl, ln, lines) in enumerate(segs):
                if what != "end":   # (blocks and the top end with the phase checks)
                    tail = [(x[1], x[2]) for x in lines[len(lines) - len(want):]] if want else []
                    if len(lines) < len(want) or [(i, _bare(t)) for i, t in tail] != [(i, _bare(t)) for i, t in want]:
                        raise _Unreadable(lines[-1][0] if lines else ln, "the phase checks are not as the timeline makes them")
                    lines = lines[:len(lines) - len(want)]
                if what == "top":
                    if lines:
                        raise _Unreadable(lines[0][0], "a line the timeline does not make here")
                elif what == "block":
                    b = _read_block(kl[0], lines, ln)
                    if kl[1]:
                        b["label"] = kl[1]
                    blocks.append(b)
                else:
                    lane["end"] = _read_end(kl[0], lines, ln)
            lane["blocks"] = blocks
    return {"phases": phases}


def _keys(script):
    """The script's meaningful lines as comparable keys: (line, (indent, normalised code, comment))."""
    out = []
    for i, raw in enumerate(str(script).replace("\t", "    ").split("\n"), 1):
        code, hash_, com = raw.partition("#")
        if not code.strip() and not hash_:
            continue
        try:
            norm = _norm(code, i) if code.strip() else ""
        except ScriptError:
            norm = "\0" + code.strip()
        ind = len(code) - len(code.lstrip(" ")) if code.strip() else len(raw) - len(raw.lstrip(" "))
        out.append((i, (ind, norm, com.strip() if hash_ else None)))
    return out


READONLY_NOTE = ("This script has lines the timeline can't show (line %d: %s). Edit it as a script, or go back to the "
                 "timeline you had (your script changes are dropped).")


def read_back(script):
    """A script -> {"timeline": ...} when the timeline can show all of it (the timeline read from it makes the same
    script again), else {"readonly": a note, "line": the first line it can't show}."""
    script = str(script or "")
    lines = script.replace("\t", "    ").split("\n")

    def ro(ln, why):
        text = lines[ln - 1].strip() if 0 < ln <= len(lines) else ""
        return {"readonly": READONLY_NOTE % (ln, "`%s`, %s" % (text[:60], why) if text else why), "line": ln}
    try:
        tl = script_to_timeline(script)
    except _Unreadable as e:
        return ro(e.line, e.why)
    try:
        made = timeline_to_script(tl)
    except ScriptError as e:
        return ro(1, "a value out of range: %s" % e)
    a, b = _keys(script), _keys(made)
    for (ln, ka), (_, kb) in zip(a, b):
        if ka != kb:
            return ro(ln, "the timeline would write it differently")
    if len(a) != len(b):
        return ro(a[len(b)][0] if len(a) > len(b) else (a[-1][0] if a else 1), "a line more or less than the timeline makes")
    return {"timeline": tl}
