"""Mechanic groups from other characters for the character builder (T-charmods-mix-mechanics option 1,
docs/research/charhost/CHARACTER_MIX_MECHANICS_DESIGN.md 4.2 and 4.3): a custom character takes a whole mechanic of
another one, such as Shanoa's Magnes, with the states it runs, its button and its capability bits.

A parts file's "mechanics" list:

    "mechanics": [{"from": "shanoa", "group": "magnes", "anims": {"250": 12}}]

"anims" picks the body animation for a motion id the group plays, as a native move's. The host entry gets "mechanics" and,
for each state the group runs, a "borrow" named mech-<from>-<state> with the remaps between them (template.place_groups;
behaviourmod.check_mechanics checks the result). The groups are the templates' own (tools/charhost/templates/*.json
"groups"); TEXT holds what the page says about the ones offered.

Groups that cast (souls, glyphs, spells, dark magic, Maria's skills, spirits, subweapons: the cast router, option 2 of
the design, docs/research/charhost/CAST_ROUTER_PLAN.md 8.1 step 5) take no script slot and no borrow, sit on no button
of their own (the character's skill button casts what is in the skill slots, equipment words 8-11) and need the OpenHoD
feature "char-casts" besides "char-mechanics". For them the Builder (CASTS): lets the character equip the castable items
of the group (not the Wrecking Ball, not the souls, glyph and beast of words 12 / 13), frees words 8-11 (Axe Armor),
fills the growth list (their power grows with it, and so does the weapon's attack: never emptied where the
frame had one, plan 4), and gives every motion they play an animation of the body
that lasts long enough for the shot ("plays" rows, "shot_at"; cast_motions). Not offered on the frames that cast that
class themselves ("not_on", and the donor's own frame).
Weapon skills and martial arts are "command" groups (plan 8.2, feature "char-arts"): the player types them as their own
character does (user decision: the typed input only), each is one borrowed state in a script slot. A weapon skill comes from
the weapon in the hand pressed; a martial art must be owned by the save, and is put in the character's equips so its Martial
Arts page lists it. Two arts typed the same, and one typed like an art the frame keeps, are refused.
kind() names a group's kind, and the page lists the kinds apart.

What the engine doesn't do, so it is done or refused here:
- every offered group but the shield sits on RB (0x100). The frame's own RB action must be off ("native_off");
- turning it off takes the press of RB away from the game's own code. The guardian souls and the second whip button are
  that code, so they can't work on a frame whose RB action is turned off that way (FRAME_PRESS);
- scripted moves on RB run beside the group: refused;
- guardian souls sit in the Special slot and shields in a hand, both fixed on most frames: the slot is freed and the items
  allowed (NEEDS).
check() is called by charbuild.check, the rest by charbuild.build; catalog() is what the page offers for a frame.
"""
import functools

from charhost import nativemoves

RB = 0x100
CAPS_AT = 528                                # (ctrl+528, the capability bits)
FRAME_PRESS = ("guardian", "whip_alt")       # (run by the exe from the pressed word: 824501D0, 82450860)

TEXT = {   # {(template, group): (name, what the player gets, a limit to know or None)}
    ("shanoa", "magnes"): ("Magnes", "Hold RB near a magnet to be pulled to it, let go to fly off. It can interrupt an "
                                     "attack, as it does for Shanoa.", None),
    ("charlotte", "charge"): ("Spell charge", "Hold RB for Charlotte's charge. It uses MP while you hold it.", None),
    ("alucard", "mist"): ("Mist form", "Press RB to turn into mist: fly freely for a short time and take no damage. Costs "
                                       "MP.", None),
    ("alucard", "shield"): ("Shield guard", "Hold the button of the hand that holds a shield to guard. The character may "
                                            "equip the game's shields, and its left hand is free for one.",
                            "The shield itself is not drawn."),
    ("soma", "guardian"): ("Guardian souls", "Press RB to call the guardian soul in the Special slot, such as Bat, Ghost "
                                             "or Death. The character may equip them.", None),
    ("maria", "beasts"): ("Beast summon", "Press RB for Maria's summon.",
                          "On another character it is only a pose of about 0.1 s: no beast comes."),
    ("jonathan", "mp_skill"): ("MP skill", "Press RB for Jonathan's MP skill.",
                               "On another character it is only a pose of about 0.1 s, without its effect."),
    ("julius", "whip_alt"): ("Second attack button", "RB also attacks, with the weapon in the X hand.", None),
}
# The groups that cast (CAST_ROUTER_PLAN.md 7), what the page says about them. No engine terms: the page shows these.
TEXT.update({
    ("soma", "souls"): ("Bullet souls", "Equip Soma's bullet souls in the skill slots and cast them as he does. His "
                                        "guardian, enchanted and ability souls stay his.", None),
    ("shanoa", "glyphs"): ("Glyphs", "Equip Shanoa's glyphs (all but Magnes) in the skill slots and cast them as she does. "
                                     "With her Magnes too, a glyph cast near a magnet pulls to it.", None),
    ("charlotte", "spells"): ("Spells", "Equip Charlotte's spells in the skill slots and cast them as she does.",
                              "Summon Gunman, Summon Skeleton and Delta Spark can't be cast in the air, as for her."),
    ("alucard", "dark_magic"): ("Dark magic", "Equip Alucard's dark magic in the skill slots and cast it as he does. Hold "
                                              "the button for the stronger Hellfire.",
                                "In the air only Summon Spirit and Tetra Spirit, as for him. The held Hellfire says a "
                                "wrong line of the character's voice, or nothing."),
    ("maria", "skills"): ("Skills", "Equip Maria's skills (all but Xuan Wu) in the skill slots and cast them as she does.",
                          "Hymn can't be cast in the air, as for her, and it says a wrong line of the character's voice, "
                          "or nothing."),
    ("yoko", "spirits"): ("Spirits", "Equip Yoko's spirits in the skill slots and cast them as she does.", None),
    ("simon", "subweapons"): ("Subweapons", "Equip Simon's subweapons (all but the Wrecking Ball) in the skill slots and "
                                            "throw them as he does.", None),
})
# Weapon skills and martial arts, by their typed input (CAST_ROUTER_PLAN.md 8.2)
TEXT.update({
    ("soma", "soma_skills"): ("Soma's weapon skills", "Down, down-forward, forward and the attack button does the skill of "
                              "the weapon in that hand, for the weapons whose skill is one of Soma's.", None),
    ("alucard", "alucard_skills"): ("Alucard's weapon skills", "Down, down-forward, forward and the attack button does the "
                                    "skill of the weapon in that hand, for the weapons whose skill is one of Alucard's.", None),
    ("simon", "simon_skills"): ("Simon's weapon skill", "Down, down-forward, forward and the attack button does the skill of "
                                "the weapon in that hand, for a weapon with Simon's skill.", None),
    ("jonathan", "jonathan_uppercut"): ("Uppercut", "Down, up, Y.", None),
    ("jonathan", "danger_knee"): ("Danger Knee", "Back, down, forward, Y.", None),
    ("jonathan", "sonic_strike"): ("Sonic Strike", "Up, back, down, forward, Y.", None),
    ("jonathan", "forward_roll"): ("Forward Roll", "Forward, down, back, forward, Y.", None),
    ("julius", "julius_uppercut"): ("Uppercut", "Down, up, Y.", None),
    ("julius", "omnia_vanitas"): ("Omnia Vanitas", "Forward, back, down, forward, Y.", None),
    ("richter", "richter_uppercut"): ("Uppercut", "Down, up, Y.", None),
    ("maria", "guardian_knuckle"): ("Guardian Knuckle", "Up, back, down, forward, Y.", None),
})
ART_LIMIT = "The save must own the art."
HIT_LIMIT = "It hits only with an animation that has an attack box of its own."   # (8244A450 hits with the body frame's box 1)
OWN_BOX = ("sonic_strike",)                 # (its state sets ctrl+0x27D itself: the game then adds a box of its own)
GROUND_LIMIT = "On the ground only."        # (Richter's air states look at a command too, but let only his own art 1 through)
TESTED = ()                                  # (the groups seen working in the game: none yet, C-charmods-mix-mechanics)

# The groups that cast: {(donor, group): (the item kind, the official indexes it casts)} (CAST_ROUTER_PLAN.md 5.1). Not:
# the Wrecking Ball (subweapon 10: only Jonathan's own cast holds it), glyph 4 (Magnes) and beast 3 (Xuan Wu), which go
# in the Special slot (word 12), and the souls of the other row types (5, 9, 10, 13, 14: word 12; 3, 4, 6, 7, 8, 11,
# 12: word 13; 8246EC70): the castable souls are the types 1 and 2. test_mechanics.py compares them with the game's
# table and the classes with the groups' own.
CAST_SOULS = (0, 1, 3, 4, 6, 7, 8, 9, 11, 13, 15, 16, 17, 20, 21, 22, 23, 24, 25, 26, 28, 29, 31, 32, 34, 39, 40, 44, 48,
              49, 50, 51, 53, 54, 55, 56, 58, 59, 60, 61, 65, 68, 69, 70, 71, 73, 74, 75, 76, 79) + tuple(range(80, 90))
CASTS = {("soma", "souls"): ("soul", CAST_SOULS),
         ("shanoa", "glyphs"): ("glyph", (0, 1, 2, 3, 5, 6, 7)),
         ("charlotte", "spells"): ("spell", tuple(range(26))),
         ("alucard", "dark_magic"): ("darkmagic", tuple(range(5))),
         ("maria", "skills"): ("beast", (0, 1, 2, 4)),
         ("yoko", "spirits"): ("spirit", (0, 1, 2)),
         ("simon", "subweapons"): ("subweapon", tuple(i for i in range(20) if i != 10))}
CAST_SLOTS = (8, 9, 10, 11)                  # (the skill slots: equipment words 8-11, which the casts are equipped in)
GROWS = ("soul", "darkmagic", "spell")       # (the kinds whose power grows with the def's growth list: 82451BA8)
DLC_ITEMS = ("soul", "glyph", "spell", "subweapon")   # (kinds with castable items from DLC, whose shots are in its files)
KINDS = ("button", "cast", "command")        # (a group's kind, kind())

# {group: (equipment slot it needs free, the official items it uses as (item kind, index))}
# The souls: the types the exe starts as a guardian (the soul row's u16 at +0x0C: 5, 9, 14; 824501D0), and 36 Final Guard and
# 47 Medusa Head and 67 R. Medusa, which go in the same slot and whose pose is the group's own states (67 since title
# update 2).
# The shields: weapon class 14 (the weapon row's u32 at +4). test_mechanics.py compares both with the game's tables.
NEEDS = {"guardian": (12, tuple(("soul", i) for i in (2, 5, 18, 33, 36, 37, 41, 43, 47, 57, 62, 64, 66, 67, 72, 78))),
         "shield": (1, tuple(("weapon", i) for i in range(92, 105)))}


class MechError(ValueError):
    pass


def _T():
    from charhost import template
    return template


def _B():
    from hodlib import behaviourmod
    return behaviourmod


def features(mech):
    """The OpenHoD features a checked "mechanics" list needs, sorted ([] for none)."""
    if not mech:
        return []
    out = {_B().MECHANICS_FEATURE}
    if any(kind(m["from"], m["group"]) == "cast" for m in mech):
        out.add(_B().CASTS_FEATURE)
    if any(kind(m["from"], m["group"]) == "command" for m in mech):
        out.add(_B().ARTS_FEATURE)
    return sorted(out)


def _names():
    from charhost import charbuild
    return charbuild.NAMES


@functools.lru_cache(maxsize=None)
def _groups(donor):
    T = _T()
    return T.groups(T.load(donor))


@functools.lru_cache(maxsize=None)
def _frame(name):
    """A frame's template, loaded once (each load checks it whole; nothing here changes it)."""
    return _T().load(name)


def title(donor, group):
    """The group's name on the page: "Magnes (Shanoa)"."""
    t = TEXT.get((donor, group))
    return "%s (%s)" % (t[0] if t else _groups(donor)[group]["title"], _names()[donor])


def kind(donor, group):
    """The group's kind: "cast" (it casts: CASTS), "command" (a weapon skill or martial art, typed) or "button" (its states
    start on a button, or it has none)."""
    g = _groups(donor)[group]
    return "cast" if "casts" in g else "command" if g["trigger"]["kind"] == "command" else "button"


def art(donor, group):
    """A martial-art group's art index, or None."""
    return _groups(donor)[group].get("trigger", {}).get("art")


def _item_title(k, i):
    from hodlib import gamenames, identity, itemslots
    return gamenames.by_uuid(identity.official("item", itemslots.KINDS[k].base + i)).title


# How much longer than "shot_at" an animation has to last: two frames at 30 FPS. The game looks whether the animation has
# ended before it looks whether the shot's time has come (sub_83011EC0), so one that ends in the frame the shot would leave
# in pays the MP and shoots nothing (B-tools-mix-shot-short-animation: 0.35 s for a shot at 0.3333 s).
SHOT_ROOM = 2 / 30


def _min_seconds(shot_at):
    """The seconds an animation must last for a shot at shot_at (to 0.01 s: 0.25 for 0.1835, 0.4 for 0.3333)."""
    return round(shot_at + SHOT_ROOM, 2)


def plays(donor, group):
    """A cast group's motions as the page shows them: [{"motion", "for": which items, "min": the seconds its animation
    must last for the shot (_min_seconds), or None}], one per motion (the group's "plays" rows of both states joined). A
    weapon-skill group's, only when its shot leaves later than its start (Simon's)."""
    g = _groups(donor)[group]
    c, late = g.get("casts"), g.get("trigger", {}).get("shot_at")
    if late:
        return [{"motion": m, "for": "all", "min": _min_seconds(late)} for s in g["states"] for m in s["motions"]]
    if not c:
        return []
    k, castable = CASTS[(donor, group)]
    out = {}
    for r in c["plays"]:
        o = out.setdefault(r["motion"], {"motion": r["motion"], "only": set(), "all": False, "min": None})
        if "only" in r:
            o["only"] |= set(r["only"]) & set(castable)
        else:
            o["all"] = True
        if r.get("shot_at"):
            o["min"] = max(o["min"] or 0, _min_seconds(r["shot_at"]))
    rows = []
    for m in sorted(out):
        o, other = out[m], [r for r in c["plays"] if r["motion"] != m and "only" in r]
        if not o["all"]:
            what = ", ".join(_item_title(k, i) for i in sorted(o["only"]))
        else:
            not_ = sorted({i for r in other for i in r["only"]} & set(castable))
            what = "all" + (" but " + ", ".join(_item_title(k, i) for i in not_) if not_ else "")
        rows.append({"motion": m, "for": what, "min": o["min"]})
    return rows


def button(donor, group):
    """The input bit that starts the group, or None (the shield guard: the attack buttons)."""
    return _groups(donor)[group].get("trigger", {}).get("button")


def on_rb(donor, group):
    """Whether this is one of the mechanics, and it starts on RB (any values)."""
    return isinstance(donor, str) and isinstance(group, str) and (donor, group) in TEXT and button(donor, group) == RB


def own_actions(t, bit=RB):
    """The frame's own actions on an input: [(native_off group, how it is turned off: "press" or "caps")]. A group the
    template always turns off, in OpenHoD too, is none."""
    T = _T()
    caps = [g["caps"] for g in T.groups(t).values() if g.get("caps") and g.get("trigger", {}).get("button") == bit]
    out = []
    for g in t["native_off"]:
        c = g.get("clear_bits") or {}
        if g.get("required") and not g.get("free_in_openhod"):
            continue
        if T.num(g.get("suppress_pressed", 0)) & bit:
            out.append((g["group"], "press"))
        elif c.get("object") == "ctrl" and c.get("offset") == CAPS_AT and T.num(c["bits"]) in caps:
            out.append((g["group"], "caps"))
    return out


def refusal(donor, group, frame):
    """Why the frame can't take this group (a sentence), or None."""
    T, names = _T(), _names()
    if donor not in names or group not in _groups(donor):
        return "mechanics: %s has no mechanic %r" % (names.get(donor, repr(donor)), group)
    g, what = _groups(donor)[group], title(donor, group)
    if (donor, group) not in TEXT:
        return "%s is not offered yet" % what
    if donor == frame:
        return "%s is already %s's own" % (what, names[frame])
    if frame in g.get("casts", {}).get("not_on", ()):
        return "%s casts its own %s: %s isn't needed" % (names[frame], g["title"].lower(), what)
    if art(donor, group) is not None and frame in T.NO_ART_HITS:
        return "%s hits nothing on %s's frame: the game takes the damage of that frame's moves from elsewhere" % (what, names[frame])
    for c in T.live_commands(_frame(frame)):
        if art(donor, group) is not None and c["kind"] == "martial_art" and c["input"] == g["trigger"]["input"]:
            return "%s is typed like a martial art %s's frame has of its own" % (what, names[frame])
    own = [n for n, how in own_actions(_frame(frame)) if how == "press"]
    if group in FRAME_PRESS and own:
        return ("%s doesn't work on %s's frame: its own RB action (%s) would have to be off, and that turns this one off too"
                % (what, names[frame], ", ".join(own)))
    return None


def catalog(frame):
    """What the page offers on a frame: [{"from", "group", "kind" (KINDS), "name", "what", "limit", "rb" (it sits on RB),
    "slots" (script slots), "motions", "plays" (a cast group's: plays()), "items" (how many items it casts),
    "turns_off": [the frame's native_off groups it needs off], "tested"}], in TEXT's order."""
    out = []
    for (d, g), (_n, what, limit) in TEXT.items():
        if refusal(d, g, frame):
            continue
        rb, st = button(d, g) == RB, _groups(d)[g]["states"]
        press = [n for n, how in own_actions(_frame(frame)) if how == "press"]
        if g == "mist" and press:   # (the mist's own code ends it on a press of RB, which the frame's off switch takes away)
            limit = "On this frame it lasts its full time: pressing RB again doesn't end it."
        cast = kind(d, g) == "cast"
        if kind(d, g) == "command":
            limit = " ".join([ART_LIMIT] * (art(d, g) is not None) + [HIT_LIMIT] * _by_body(d, g) + [GROUND_LIMIT])
        out.append({"from": d, "group": g, "kind": kind(d, g), "name": title(d, g), "what": what, "limit": limit, "rb": rb,
                    "slots": 0 if cast else len(st), "motions": sorted({m for s in st for m in s["motions"]}),
                    "plays": plays(d, g), "items": len(CASTS[(d, g)][1]) if cast else 0,
                    "turns_off": [n for n, _how in own_actions(_frame(frame))] if rb else [],
                    "tested": (d, g) in TESTED})
    return out


def script_slots(moves):
    """How many of the frame's script slots a checked "moves" list takes: (the scripts' states, the native moves)."""
    from charhost import movelib
    known = {h["id"]: h["states"] for h in movelib.catalog()}
    native = sum(1 for m in moves if "native" in m)
    return sum(len(m["custom"]["model"]["nodes"]) if "custom" in m else known[m["id"]] for m in moves
               if "native" not in m), native


def _rb_move(moves):
    """The name of the first move of the "moves" list that starts on RB, or None."""
    from hodlib import charmoves
    for m in moves:
        if "custom" in m:
            if any(key[0] == "rb" for key, _where in charmoves.entry_inputs(m["custom"]["model"])):
                return m["custom"]["name"]
        elif m.get("trigger") == "rb":
            return nativemoves.TABLE[(m["native"]["from"], m["native"]["state"])]["label"] if "native" in m else m["id"]
    return None


def off_for_mech(v, t):
    """The frame's groups that go off by themselves beside a mechanic on RB (the same ones): v, a parts file's "mechanics" (any
    value). A character made while Soma's frame had no guardian souls doesn't list them."""
    free = [g["group"] for g in t["native_off"] if g.get("free_in_openhod")]
    taken = free and isinstance(v, list) and any(isinstance(m, dict) and on_rb(m.get("from"), m.get("group")) for m in v)
    return [n for n, _how in own_actions(t) if n in free] if taken else []


def off_for_move(parts, t):
    """The frame's groups that go off by themselves because a move of the character starts on RB (Soma's guardian souls, which
    the frame never had before OpenHoD freed them). parts: a parts file, or what a mod keeps of it (any value: of a mod
    that can't be read, none)."""
    free = [g["group"] for g in t["native_off"] if g.get("free_in_openhod")]
    if not free:
        return []
    try:
        who = _rb_move(parts["moves"])
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        return []
    return [n for n, _how in own_actions(t) if n in free] if who else []


def check(v, frame, native_off=(), moves=(), record=None):
    """The parts' "mechanics", normalised: [{"from", "group"[, "anims": {"<motion id>": animation}]}]. native_off, moves and
    record: the parts' checked ones. Raises MechError."""
    from hodlib import behaviourmod
    T, names = _T(), _names()
    if v is None:
        return []
    if not isinstance(v, list):
        raise MechError("mechanics: a list")
    t, out = T.load(frame), []
    count = behaviourmod.host_motions(frame)[1] or 0
    for i, m in enumerate(v):
        if not isinstance(m, dict) or set(m) - {"from", "group", "anims"} or not isinstance(m.get("from"), str) or \
                not isinstance(m.get("group"), str):
            raise MechError("mechanics[%d]: {\"from\": a character, \"group\": one of its mechanics, \"anims\"}" % i)
        d, g = m["from"], m["group"]
        why = refusal(d, g, frame)
        if why:
            raise MechError(why)
        what = title(d, g)
        for o in out:
            if (o["from"], o["group"]) == (d, g):
                raise MechError("%s is picked twice" % what)
            if T.same_input(_groups(d)[g], _groups(o["from"])[o["group"]]):
                raise MechError("%s and %s are typed the same: pick one" % (title(o["from"], o["group"]), what))
            if button(d, g) and button(d, g) == button(o["from"], o["group"]):
                raise MechError("%s and %s both use RB: pick one" % (title(o["from"], o["group"]), what))
        if button(d, g) == RB:
            on = [n for n, _how in own_actions(t) if n not in native_off]
            if on:
                raise MechError("%s uses RB, which is %s's own %s: turn that off in the Frame part" % (
                    what, names[frame], ", ".join(on)))
            who = _rb_move(moves)
            if who:
                raise MechError("%s and the move %s both use RB: pick another input for the move" % (what, who))
        fixed = set((record or {}).get("fixed") or ())
        for n in sorted(fixed & set(_slots_needed(d, g))):
            from charhost import charbuild
            raise MechError("%s needs the slot %s: take its Fixed mark off under Starting equipment" % (
                what, charbuild.SLOT_NAMES.get(n, "of the left hand")))
        own = sorted({x for s in _groups(d)[g]["states"] for x in s["motions"]})
        if any(x >= count for x in own):   # (no frame today: every motion table has 268)
            raise MechError("%s plays motion %d, the %s frame's motion table has ids 0-%d" % (what, own[-1], frame, count - 1))
        anims = m.get("anims") or {}
        if not isinstance(anims, dict) or any(str(k) not in map(str, own) for k in anims) or any(
                isinstance(a, bool) or not isinstance(a, int) or not 0 <= a <= 254 for a in anims.values()):
            raise MechError("%s.anims: {%s: an animation 0-254}" % (what, ", ".join('"%d"' % x for x in own) or "none"))
        out.append(dict({"from": d, "group": g}, **({"anims": {str(int(k)): a for k, a in anims.items()}} if anims else {})))
    if not out:
        return []
    scripts, native = script_slots(moves)
    need = sum(len(_groups(m["from"])[m["group"]]["states"]) for m in out if kind(m["from"], m["group"]) != "cast")
    free = len(t["states"]["slots"])
    if scripts + native + need > free:
        raise MechError("the moves need %d script slots and the mechanics %d: the %s frame has %d" % (
            scripts + native, need, names[frame], free))
    if need and native + need > behaviourmod.MAX_BORROWS:
        raise MechError("%d native moves and %d states of the mechanics: a character can borrow at most %d" % (
            native, need, behaviourmod.MAX_BORROWS))
    try:   # (what is left: groups that conflict)
        T.place_groups(t, [(T.load(m["from"]), m["group"]) for m in out], scripts + native)
    except T.TemplateError as e:
        raise MechError("mechanics: %s" % e) from None
    return out


def _slots_needed(donor, group):
    """The equipment slots a group needs the player to be able to change."""
    if kind(donor, group) == "cast":
        return CAST_SLOTS
    return (NEEDS[group][0],) if group in NEEDS else ()


def borrow_name(donor, state):
    return "mech-%s-%d" % (donor, state)


def host_entry(mech, frame):
    """(the host entry's "mechanics" list, the borrows its groups need) for a checked list."""
    T = _T()
    placed = T.place_groups(T.load(frame), [(T.load(m["from"]), m["group"]) for m in mech])
    at = {p["slot"]: borrow_name(p["from"], p["state"]) for p in placed}   # (the mod format names states, not slots)
    out = []
    for p in placed:
        b = {"name": at[p["slot"]], "from": p["from"], "state": p["state"]}
        if p["remap"]:
            b["remap"] = {str(a): at[slot] for a, slot in sorted(p["remap"].items())}
        out.append(b)
    return [{"from": m["from"], "group": m["group"]} for m in mech], out


MIST, MIST_MOTION = ("alucard", "mist"), 258   # (the mist's code ripples the picture this motion shows: 82468008)


def fog(mech, rows, body, frame_motions, pick=None):
    """What the mist shows on this body (B-tools-mix-mist-no-cloud): None (no mist, Alucard's own body, or an animation picked
    for its motion: rows are motions()'s, pick the Looks part's), "add" (Alucard's fog, put into the body) or "none" (the
    body itself, distorted: the frame plays that motion itself, as Charlotte's, Shanoa's and Julius's do, and would show
    the fog there too)."""
    if not any((m["from"], m["group"]) == MIST for m in mech) or body == MIST[0] or rows[MIST_MOTION][1] == "picked" or \
            str(MIST_MOTION) in (pick or {}):
        return None
    return "none" if MIST_MOTION in frame_motions else "add"


def motions(mech, body_motions, rows=None):
    """({motion id: [animation, how]}, notes): nativemoves.motions' rows with the groups' motions added. body_motions: {motion
    id: animation} of the chosen body. Two picks with different animations for one motion are refused. (The mist's motion
    has no note here: fog, charbuild.build)"""
    from charhost import charbuild
    bm = {int(k): v for k, v in (body_motions or {}).items()}
    out, notes = dict(rows or {}), []
    for m in mech:
        for mid in sorted({x for s in _groups(m["from"])[m["group"]]["states"] for x in s["motions"]}):
            pick = (m.get("anims") or {}).get(str(mid))
            old = out.get(mid)
            if pick is not None:
                if old and old[1] == "picked" and old[0] != pick:
                    raise MechError("motion %d is picked twice with different animations (%d, %d)" % (mid, old[0], pick))
                out[mid] = [pick, "picked"]
            elif old is None:
                how = "same" if mid in bm else "stand-in"
                src = mid if mid in bm else charbuild._stand_in(mid, bm)
                out[mid] = [bm.get(src, 0), how]
                if how == "stand-in" and kind(m["from"], m["group"]) != "cast" and mid != MIST_MOTION:   # (a cast's:
                    #                                                                        cast_motions refuses it)
                    notes.append("%s: the body has no animation of its own for motion %d: it shows motion %d's (pick one)"
                                 % (title(m["from"], m["group"]), mid, src))
    return out, notes


def cast_motions(mech, rows, seconds=None, names=()):
    """Refuses a cast group's motion the body shows no animation of its own for (a stand-in: the old animation would
    keep playing and end the cast, CAST_ROUTER_PLAN.md 5.2), and one too short for the shot (plays' "min": the MP is paid
    and nothing comes out). rows: {motion id: [animation, how]} as the motions file gets them (how "stand-in": nothing
    picked and the body has none for that id). seconds: {animation: how long it lasts} of the body's own animations
    (None: not known, a ROM body). names: the body's animation names. Returns notes. Raises MechError."""
    notes = []
    for m in mech:
        if kind(m["from"], m["group"]) == "button":   # (a command's: only one whose shot leaves later has rows)
            continue
        what = title(m["from"], m["group"])
        for p in plays(m["from"], m["group"]):
            a, how = (rows.get(p["motion"]) or [None, "stand-in"])[:2]
            if how == "stand-in":
                raise MechError("%s plays motion %d (%s), and the body has no animation of its own for it: pick one, or "
                                "the cast ends before anything comes out" % (what, p["motion"], p["for"]))
            if not p["min"]:
                continue
            got = None if seconds is None else seconds.get(a)
            if got is None:
                notes.append("%s: how long animation %d (motion %d) lasts isn't known here: %s need%s one of at least "
                             "%.4g s for the shot" % (what, a, p["motion"], p["for"], "" if p["for"].startswith("all") else "s",
                                                       p["min"]))
            elif got < p["min"]:
                raise MechError("%s: motion %d plays animation %d%s, %.3f s long: %s need%s at least %.4g s, or the MP is "
                                "paid and no shot comes out. Pick a longer one" % (
                                    what, p["motion"], a, " (%s)" % names[a].strip() if a < len(names) and names[a].strip() else "", got,
                                    p["for"], "" if p["for"].startswith("all") else "s", p["min"]))
    return notes


def _by_body(donor, group):
    """A martial art that hits with the attack box of the body's own animation, and with nothing else."""
    return art(donor, group) is not None and group not in OWN_BOX


def strike_notes(mech, rows, strikes=None):
    """A note for each martial art whose animations (rows, as cast_motions) have no attack box: it costs its MP and hits
    nothing. strikes: charbuild.body_info's third (None: not known, a ROM body)."""
    out = []
    for m in mech:
        if not _by_body(m["from"], m["group"]) or strikes is None:
            continue
        own = {x: rows[x][0] for s in _groups(m["from"])[m["group"]]["states"] for x in s["motions"] if x in rows}
        if not set(own.values()) & set(strikes):
            some = sorted(strikes)
            out.append("%s hits nothing: animation %s has no attack box. Pick one that has (%s)" % (
                title(m["from"], m["group"]), ", ".join("%d (motion %d)" % (a, x) for x, a in sorted(own.items())),
                "this body's: %s" % ", ".join(map(str, some)) if some else "this body has none"))
    return out


def growth(rec, mech, t):
    """(the parts' checked record with the growth list the casts need, notes). One list feeds two things
    (DEF_RECORD_FIELDS.md 3): the slot-0 weapon's attack (8245D320: min + (max - min) x cur / (9 x count); count 0 or
    mode 0 holds it at its minimum) and the power of souls, dark magic and spells (82451BA8: one ratio for all of them,
    the sum of min(copies owned, 9) over the listed items / (9 x count), whatever the mode; count 0 is 1.0, full).
    A character that casts them and keeps the frame's list gets the items of those kinds it casts, the frame's own first,
    then the groups', cut at the record's room: never an empty list where the frame had one, so the weapon keeps
    growing (a soul, dark magic or spell counts its copies 0-9 in mode 1 and in mode 2, 823CA6D8), and the casts grow
    from 0 to full with the copies of the listed ones. Mode 2 becomes 1 (the stock game's mode 2 wants kinds with
    mastery); mode 0 stays (the frame's weapon didn't grow). A frame whose list is already of those kinds keeps it as it
    is (Charlotte, Soma, Alucard), and only a record with no room (Axe Armor) gets the empty list, full growth: its weapon
    had none. A list of the author's own is kept. (Keeping the frame's subweapons, glyphs, spirits or beasts in it would
    tie the casts' power to the copies owned of those, which 82451BA8 counts instead of their mastery.)"""
    from charhost import charbuild
    from hodlib import itemslots
    grow = [CASTS[(m["from"], m["group"])] for m in mech if (m["from"], m["group"]) in CASTS and
            CASTS[(m["from"], m["group"])][0] in GROWS]
    if not grow:
        return rec, []
    names = ", ".join(sorted({{"darkmagic": "dark magic", "soul": "souls", "spell": "spells"}[k] for k, _i in grow}))
    if (rec or {}).get("growth") is not None:
        return rec, ["its %s grow in power with the copies owned of the growth list's items (Starting equipment); an "
                     "empty list is full growth" % names]
    stock, room = charbuild.record_stock(t)["growth"], charbuild.record_room(t)
    items = [x for x in stock["items"] if charbuild.official_item(x) in GROWS]
    items += [x for k, idx in grow for x in (itemslots.KINDS[k].base + i for i in idx) if x not in items]
    by = "owned" if stock["by"] == "mastery" else stock["by"]
    if not room:
        return dict(rec or {}, growth={"by": by, "items": []}), [
            "its %s grow in power in full: the %s frame's record has no room for a growth list (its weapon's attack "
            "had none to grow with)" % (names, _names()[t["template"]])]
    frame = _names()[t["template"]]
    if items[:room] == stock["items"]:
        return dict(rec or {}, growth={"by": by, "items": items[:room]}), [
            "the %s frame's growth list is kept (its own %d %s): the power of the %s it casts grows with the copies "
            "owned of those, and the weapon's attack as before" % (
                frame, len(stock["items"]), ", ".join(sorted({{"darkmagic": "dark magic", "soul": "souls", "spell": "spells"}[
                    charbuild.official_item(x)] for x in stock["items"]})), names)]
    if len(items) <= room:
        note = "its growth list is the %s it casts: their power grows with the copies owned" % names
    else:
        note = "its growth list is the first %d of the %d %s it casts (the %s frame's record holds %d): the power of " \
               "all of them grows with the copies owned of those %d" % (room, len(items), names, frame, room, room)
        items = items[:room]
    if stock["by"] != "none":
        note += ", and so does the weapon's attack, instead of with the frame's list"
    return dict(rec or {}, growth={"by": by, "items": items}), [note]


def record(rec, mech, t):
    """The parts' checked record with the slots the groups need free (rec itself when none is needed or all are)."""
    from charhost import charbuild
    need = {n for m in mech for n in _slots_needed(m["from"], m["group"])}
    fixed = (rec or {}).get("fixed")
    fixed = charbuild.record_stock(t)["fixed"] if fixed is None else fixed
    if not need & set(fixed):
        return rec
    return dict(rec or {}, fixed=[n for n in fixed if n not in need])


def equips(eq, mech):
    """The parts' checked equips with the items the groups use allowed (eq itself when they need none): the guardian
    souls, the shields, the items a cast group casts, and the martial arts (its Martial Arts page lists those). Raises
    MechError."""
    from hodlib import charseats, itemslots
    kinds = set((eq or {}).get("kinds") or ())
    items = {itemslots.KINDS[k].base + i for m in mech if m["group"] in NEEDS for k, i in NEEDS[m["group"]][1]
             if k not in kinds}
    items |= {itemslots.KINDS[k].base + i for m in mech if (m["from"], m["group"]) in CASTS
              for k, idx in [CASTS[(m["from"], m["group"])]] if k not in kinds for i in idx}
    items |= {itemslots.KINDS["martial"].base + art(m["from"], m["group"]) for m in mech
              if art(m["from"], m["group"]) is not None and "martial" not in kinds}
    if not items:
        return eq
    eq = eq or {"like": True, "kinds": [], "items": []}
    nums = {x for x in eq["items"] if isinstance(x, int)} | items
    out = sorted(nums) + [x for x in eq["items"] if not isinstance(x, int)]
    if len(out) > charseats.MAX_EQUIPS_ITEMS:
        raise MechError("equips.items: at most %d with the mechanics' own" % charseats.MAX_EQUIPS_ITEMS)
    return dict(eq, items=out)


def notes(mech, frame):
    """What the author should know about a built character's mechanics."""
    import re
    T, names = _T(), _names()
    said = {(c["from"], c["group"]): c for c in catalog(frame)}
    out = []
    for m in mech:
        c = said[(m["from"], m["group"])]
        dlc = re.search(r"needs (.+'s DLC \(package \d+\))", T.load(m["from"])["module"].get("missing") or "") \
            if c["slots"] or c["kind"] == "cast" else None   # (a group without states needs none of the other
        #                                                         character's code; a cast's pose is its)
        out.append("%s: %s.%s%s" % (
            c["name"], "tested in the game" if c["tested"] else "not tested in the game yet",
            " " + c["limit"] if c["limit"] else "",
            " Every PC that plays this character needs %s." % dlc.group(1) if dlc else ""))
    casts = [m for m in mech if kind(m["from"], m["group"]) == "cast"]
    if casts:
        out.append("its casts (%s) play no voice line of the character's" % ", ".join(
            said[(m["from"], m["group"])]["name"] for m in casts))
        dl = [said[(m["from"], m["group"])]["name"] for m in casts if CASTS[(m["from"], m["group"])][0] in DLC_ITEMS]
        if dl:
            out.append("%s: an item from a DLC shoots only on a PC that has that DLC" % ", ".join(dl))
    if any(kind(m["from"], m["group"]) == "command" and art(m["from"], m["group"]) is None for m in mech):
        out.append("its weapon skills come from the weapon in the hand pressed: let it equip weapons that have one of them")
    if mech:
        out.append("its mechanics from other characters (%s) need OpenHoD, in a version that has them: the Mod Loader "
                   "keeps the mod off in any other game" % ", ".join(sorted({names[m["from"]] for m in mech})))
    return out
