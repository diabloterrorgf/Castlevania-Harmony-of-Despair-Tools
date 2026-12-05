"""Native moves from another character for the character builder (spec v0.31 "borrow", CHARACTER_PARTS_DESIGN.md §9,
CHARACTER_PARTS_LATER_STEPS.md §4): a donor module's own state run in one of the frame's script slots.

A parts file's "moves" list takes them beside the library moves:

    "moves": [{"native": {"from": "simon", "state": 23}, "trigger": "up-x", "anims": {"187": 12}}]

Only "native" is required. "anims" picks the body animation for each motion id the donor's state plays (keys are motion
ids); a motion left out takes the body's own animation for that id (the donor's exact one when the body is the
donor's), else the closest id the body has (a stand-in, noted).

Only the moves in TABLE are offered: each needs the ctrl fields its enter reads that the donor's own way into the state
sets (the attack request fills ctrl+0x260, the attack kind; the borrowed state is entered by hod.set_state, so the
host's value would be there), and must not use the ctrl tail the host can't hold (TAIL; the proxy refuses those too).
check_one() is called by movelib.check; host_borrow() and motions() by movelib.make.
"""

# (ground triggers that leave no Down or sideways direction held: a donor's attack reads the held direction and turns
#  into its crouch or walk at once. Game checks 2026-12-05: Yoko's 23 on Down+Jump left after 12 ms, Axe Armor's 23 on
#  forward tapped twice after 11-20 ms; Up+X and RB play)
TRIGGERS = ("up-x", "rb")
MAX_BORROWS = 4                                          # (bh_mod.h kMaxCharBorrows)
CTRL_STATES = (0x5C, 0x134)                              # (the state slots: no field there; bh_character_api.h)
CTRL_STATE_WORDS = (556, 596)                            # (the state machine's words: no field there either)

# The donor states known to work, read from the modules' code (tools/charhost/scan_charview.py's state vtables and a
# deps-style walk of each enter: all four enters read ctrl+0x260 first, skip the state at 6 (the value a host holds
# after its own attack), and play the weapon motion at 0; kinds 2-5 are sub-weapons or spells, which need the donor's
# own data). "attack": the game's weapon-attack kind the borrowed enter starts (the exe's attack record, as the game's
# own attack input starts it: without it the swing is cut after a few frames and its hits count as the last real
# attack's, CHARACTER_PARTS_DESIGN.md section 9.5). "tested": seen working in the game. "not_working": why a move is
# not offered yet (catalog() leaves it out, check_one refuses it; none today: Charlotte's and Axe Armor's dealt no damage
# until the "attack" record, GT-1b; with it all four hit, GT-1c B8 and runner 5's Yoko check, 2026-12-05).
TABLE = {
    ("simon", 23): {"label": "Whip attack (Simon)", "fields": {"0x260": 0}, "attack": 0, "motions": [187, 239],
                    "tested": True,
                    "note": "the plain whip (motion 187); 239 is his sub-weapon throw. Tested in the game on a Soma "
                            "frame (2026-12-05 probe, 0.33 s swing, back to idle)."},
    ("charlotte", 23): {"label": "Book attack (Charlotte)", "fields": {"0x260": 0}, "attack": 0, "motions": [73, 77],
                        "tested": True, "note": "kind 0: the book swing, motion 73, recovery 77. Tested in the game on a "
                                               "Soma frame (2026-12-05, GT-1c: a 0.35 s swing that hits as hard as "
                                               "plain X, back to idle)."},
    ("yoko", 23): {"label": "Staff attack (Yoko)", "fields": {"0x260": 0}, "attack": 0, "motions": [73, 77],
                   "tested": True,
                   "note": "kind 0: the staff swing, motion 73, recovery 77. Tested in the game on a Soma frame "
                           "(2026-12-05, runner 5: a 0.33 s swing that hits as hard as plain X, back to idle)."},
    ("axearmor", 23): {"label": "Axe attack (Axe Armor)", "fields": {"0x260": 0}, "attack": 0, "motions": [73],
                       "tested": True,
                       "note": "kind 0: the axe swing, motion 73. Tested in the game on a Soma frame (2026-12-05, "
                               "GT-1c: a 0.35 s swing that hits as hard as plain X, back to idle)."},
}

# The donor states whose code uses the ctrl past the common 840 bytes (tools/hodproxy/charhost_borrow.h "tail", the
# highest offset): the proxy refuses them on a host of another template (test_nativemoves checks this copy).
TAIL = {("jonathan", 23): 840, ("jonathan", 24): 840, ("jonathan", 25): 840,
        ("julius", 23): 840, ("julius", 24): 840, ("julius", 25): 840,
        ("richter", 1): 841, ("richter", 23): 840, ("richter", 24): 840, ("richter", 25): 840,
        ("richter", 37): 841, ("richter", 38): 842, ("richter", 39): 842}
# Each module's ctrl size (charhost_borrow.h kBorrowModules: its factory's allocation)
CTRL_SIZE = {"simon": 844, "soma": 840, "maria": 840, "charlotte": 840, "shanoa": 840, "julius": 844, "jonathan": 844,
             "richter": 844, "alucard": 840, "axearmor": 840, "fuma": 848, "yoko": 840}


class NativeError(ValueError):
    pass


def borrow_name(donor, state):
    """The borrowed move's script-state id (hod.set_state takes it)."""
    return "borrow-%s-%d" % (donor, state)


def lib_id(donor, state):
    """The runner's LIB key and moves.json id for a native move."""
    return "native-%s-%d" % (donor, state)


def catalog():
    """The moves the page offers: [{"from", "state", "label", "fields", "motions", "tested", "note", "triggers",
    "trigger"}] in TABLE order."""
    return [dict(v, **{"from": d, "state": s, "triggers": list(TRIGGERS), "trigger": TRIGGERS[0]})
            for (d, s), v in TABLE.items() if not v.get("not_working")]


def _off(k):
    return int(k, 16) if k.lower().startswith("0x") else int(k)


def refusal(donor, state, frame):
    """Why the frame can't take this donor state (text), or None. The proxy's own refusals first (the ctrl tail, fields
    past the frame's ctrl), then the builder's list."""
    from charhost import charbuild
    if donor not in charbuild.CHARACTERS:
        return "from: one of %s" % ", ".join(charbuild.CHARACTERS)
    if isinstance(state, bool) or not isinstance(state, int) or not 1 <= state <= 53:
        return "state: a native state 1-53"
    who = "%s's state %d" % (charbuild.NAMES[donor], state)
    tail = TAIL.get((donor, state))
    if tail and donor != frame:
        return ("%s uses ctrl+0x%X, past the common 840-byte ctrl: only a %s frame holds it (the proxy refuses it on "
                "a %s frame)" % (who, tail, charbuild.NAMES[donor], charbuild.NAMES[frame]))
    e = TABLE.get((donor, state))
    if e is None:
        return "%s is not one of the native moves known to work (%s)" % (
            who, ", ".join("%s %d" % (d, s) for d, s in TABLE))
    if e.get("not_working"):
        return "%s is not offered yet: %s" % (who, e["not_working"])
    for k in e["fields"]:
        o = _off(k)
        if o + 4 > CTRL_SIZE[frame] or CTRL_STATES[0] <= o < CTRL_STATES[1] or \
                CTRL_STATE_WORDS[0] <= o < CTRL_STATE_WORDS[1]:
            return "%s needs ctrl field %s, which the %s frame's ctrl can't give" % (who, k, charbuild.NAMES[frame])
    return None


def check_one(m, i, frame):
    """A "moves" entry with "native", normalised: {"native": {"from", "state"}, "trigger", "anims": {"<motion id>":
    animation}}. Raises NativeError."""
    from hodlib import behaviourmod
    if not isinstance(m, dict) or set(m) - {"native", "trigger", "anims"}:
        raise NativeError("moves[%d]: {\"native\": {\"from\", \"state\"}, \"trigger\", \"anims\"}" % i)
    n = m.get("native")
    if not isinstance(n, dict) or set(n) != {"from", "state"}:
        raise NativeError("moves[%d].native: {\"from\": a character, \"state\": its native state}" % i)
    why = refusal(n["from"], n["state"], frame)
    if why:
        raise NativeError("moves[%d]: %s" % (i, why))
    e = TABLE[(n["from"], n["state"])]
    trig = m.get("trigger", TRIGGERS[0])
    if trig not in TRIGGERS:
        raise NativeError("%s: trigger one of %s" % (e["label"], ", ".join(TRIGGERS)))
    count = behaviourmod.host_motions(frame)[1] or 0
    bad = [x for x in e["motions"] if x >= count]
    if bad:
        raise NativeError("%s plays motion %d, the %s frame's motion table has ids 0-%d" % (
            e["label"], bad[0], frame, count - 1))
    anims = m.get("anims") or {}
    if not isinstance(anims, dict) or any(str(k) not in map(str, e["motions"]) for k in anims) or any(
            isinstance(a, bool) or not isinstance(a, int) or not 0 <= a <= 254 for a in anims.values()):
        raise NativeError("%s.anims: {%s: an animation 0-254}" % (
            e["label"], ", ".join('"%d"' % x for x in e["motions"])))
    return {"native": {"from": n["from"], "state": n["state"]}, "trigger": trig,
            "anims": {str(int(k)): v for k, v in anims.items()}}


def host_borrow(natives):
    """The host entry's "borrow" list (spec v0.31) for checked native entries, in their order ("attack" for the
    weapon attacks)."""
    out = []
    for n in natives:
        e = TABLE[(n["native"]["from"], n["native"]["state"])]
        b = {"name": borrow_name(n["native"]["from"], n["native"]["state"]), "from": n["native"]["from"],
             "state": n["native"]["state"], "fields": dict(e["fields"])}
        if e.get("attack") is not None:
            b["attack"] = e["attack"]
        out.append(b)
    return out


def motions(natives, body_motions):
    """{motion id: [animation, how]} the frame's motion table must show for the native moves' motions, and notes. how:
    "picked" (the entry's anims), "same" (the body's own animation for that id) or "stand-in" (the closest id the body
    has, charbuild's rule). body_motions: {motion id: animation} of the chosen body. Two moves picking different
    animations for one motion are refused."""
    from charhost import charbuild
    bm = {int(k): v for k, v in (body_motions or {}).items()}
    out, notes = {}, []
    for n in natives:
        e = TABLE[(n["native"]["from"], n["native"]["state"])]
        for mid in e["motions"]:
            if str(mid) in n["anims"]:
                row = [n["anims"][str(mid)], "picked"]
            elif mid in bm:
                row = [bm[mid], "same"]
            else:
                row = [bm.get(charbuild._stand_in(mid, bm), 0), "stand-in"]
                notes.append("%s: the body has no animation of its own for motion %d: it shows motion %d's (pick one)"
                             % (e["label"], mid, charbuild._stand_in(mid, bm)))
            old = out.get(mid)
            if old and old[0] != row[0] and "picked" in (old[1], row[1]):
                if old[1] == "picked" and row[1] == "picked":
                    raise NativeError("motion %d is picked twice with different animations (%d, %d)" % (
                        mid, old[0], row[0]))
                row = old if old[1] == "picked" else row
            out[mid] = row
    return out, notes


def lua_part(n):
    """The runner's LIB entry for one native move: its trigger enters the borrowed state by name."""
    return ("-- %s: %s's native state %d, borrowed (spec v0.31)\nreturn function(M)\n"
            "  return {start = function(p, v) return M.params.state end}\nend" % (
                lib_id(n["native"]["from"], n["native"]["state"]), n["native"]["from"], n["native"]["state"]))
