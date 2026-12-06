"""A host character's equipment (docs/research/CHARACTER_HOST_DESIGN.md §12g): what a mod with a character on a
character host writes so the character can use its template's weapons, sub-weapons, armour and souls. The game builds
a player's equipment for each stage only from items whose row mask holds the character's bit (1 << (id - 1)), and no
game row has the seat bits 12-15, so without these the host character has no weapon and can't attack.

For a template with an "equipment" block (tools/charhost/templates/<name>.json; template.equipment):
  package_make(t, seat, first, built, text)   the package's make entries: its weapon table (a table-row from the host:
                                              a copy of the template's starting weapon with the seat's bit and sprite
                                              slot, recipes._host_table_row) and its six text banks (the weapon's
                                              name and description at index 0 of groups 0 and 1); with the
                                              template's weapon "art", the folder data/opd/weapon/wp/ of a
                                              host-weapon-art run (the weapon's sprite, page and palette copied from
                                              the player's own game: the game loads a DLC row's sprite only from the
                                              package that owns the row); utility=[text, ...] adds utility rows after
                                              the weapon (an item that only fills a slot), named at index 1, 2, ...
  def_fields(t, first)                        the def-clone "fields" that name that weapon (0x33 + first)
  bits_overlays(t, character, seat, read)     table-bits overlays that add the character's bit, a character
                                              reference resolved at each start, to every row the template
                                              character's bit opens (one per table; a DLC's only while installed);
                                              on a weapon table marked "sprites" (Soma's) they also copy the
                                              template character's sprite ids into the seat's slot

All of it follows the start's seat: the package's weapon row through recipes.reseat, the overlays through their
character reference (hodmod check(seats=)). This is the author's side (make_test_character.py, later make_hodmods);
the Mod Loader only runs the recipes.
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
from charhost import template as T  # noqa: E402
from hodlib import hodmod, recipes, resrecipes  # noqa: E402

LANGS = ("de", "en", "es", "fr", "it", "ja")


class EquipmentError(ValueError):
    pass


def _equipment(t):
    e = T.equipment(t)
    if e is None:
        raise EquipmentError("character host %s's template lists no equipment" % t["template"])
    return e


def weapon_item(first):
    """The item id of weapon index `first` (what a def's weapon fields hold)."""
    return T.WEAPON_ITEM_BASE + first


def _texts(text, what):
    if not isinstance(text, dict) or "en" not in text or set(text) - set(LANGS):
        raise EquipmentError("%s: {lang: [name, description]}, en required (%s)" % (what, ", ".join(LANGS)))
    return {lang: text.get(lang, text["en"]) for lang in LANGS}


def package_make(t, seat, first, built, text=None, utility=(), sprites=None):
    """{path in the package: {"kind", "params"}}: the weapon table data/item/weaponset_dlc<built>.dat, the text
    banks data/text/textres<built>_<lang>.txrc and, when the template lists its weapon's art, the folder
    data/opd/weapon/wp/ (host-weapon-art: its files by name, which follow the sprite ids, not the seat). text: {lang:
    [name, description]} ("en" required, a language left out
    takes "en"); None takes the template's own (its weapon's text in the base game), which only some templates have.
    utility: [text, ...] (same form, one per row): utility rows after the weapon (indexes first + 1 ..., the table-row's
    "utility", recipes._host_table_row), the k-th named at index k of groups 0 and 1. sprites: None (the template
    character's sprite ids and art) or the weapon row's own sprite ids (a u32, the table-row's "sprites"): the
    template's weapon art is not copied, and the package must carry those sprites' files in data/opd/weapon/wp/ itself
    (the game looks for a DLC row's weapon sprites in the package that holds the row)."""
    e = _equipment(t)
    if text is None:
        tx = e["weapon"]["text"]
        if tx is None:
            raise EquipmentError("character host %s's weapon has no text of the base game's: give the weapon's name "
                                 "and description" % t["template"])
        names = {lang: [[{"game": tx[0]}, {"game": tx[1]}]] for lang in LANGS}
    else:
        tx = _texts(text, "text")
        names = {lang: [[{"text": tx[lang][0]}, {"text": tx[lang][1]}]] for lang in LANGS}
    if not isinstance(utility, (list, tuple)):
        raise EquipmentError("utility: a list of texts ({lang: [name, description]}, one per row)")
    for k, u in enumerate(utility):
        tx = _texts(u, "utility[%d]" % k)
        for lang in LANGS:
            names[lang].append([{"text": tx[lang][0]}, {"text": tx[lang][1]}])
    strings = {lang: [[0, n] for n, _d in names[lang]] + [[1, d] for _n, d in names[lang]] for lang in LANGS}
    row = {"from": {"host": t["template"]}, "seat": seat, "first": first}
    if utility:
        row["utility"] = len(utility)
    if sprites is not None:
        row["sprites"] = sprites
    make = {"data/item/weaponset_dlc%02d.dat" % built: {"kind": "table-row", "params": row}}
    for lang in LANGS:
        make["data/text/textres%02d_%s.txrc" % (built, lang)] = {"kind": "text-bank", "params": {
            "lang": lang, "groups": e["text_groups"], "strings": strings[lang]}}
    if T.weapon_art(t) and sprites is None:
        make[resrecipes.HOST_WEAPON] = {"kind": "host-weapon-art", "params": {"host": t["template"]}}
    for rel, r in make.items():   # (each checked here: a wrong param stops the author's build, not the player's)
        try:
            if r["kind"] in resrecipes.PACKAGE_KINDS:
                resrecipes.parse(r["kind"], r["params"])
            else:
                recipes.parse(r["kind"], r["params"])
        except (recipes.RecipeError, resrecipes.RecipeError) as err:
            raise EquipmentError("%s: %s" % (rel, err)) from None
    return make


def def_fields(t, first):
    """The host def-clone's "fields" that name the package's weapon: {field name: item id} (Simon: weapon; Soma: weapon
    and his second hand, equip_1)."""
    item = weapon_item(first)
    return {name: item for name in _equipment(t)["weapon"]["def_fields"]}


def bits_overlays(t, character, seat, read, prefix="equip-bits"):
    """[overlay]: one table-bits overlay per table of the template's equipment "bits", whose rows with the template
    character's bit get `character`'s bit ({"character": <uuid>, "as": "bit"}: this start's seat). Each pinned to the
    game's own table (expect_sha256) and to the file made with `seat`'s bit (the seat the mod is made with, the
    character entry's "seat"); a DLC table only while that DLC is installed. read(game path): the game's file."""
    out = []
    for b in _equipment(t)["bits"]:
        data = read(b["table"])
        if data is None:
            raise EquipmentError("the game's %s is not here" % b["table"])
        if hashlib.sha256(data).hexdigest() != b["sha256"]:
            raise EquipmentError("the game's %s is another version than character host %s's template names" % (
                b["table"], t["template"]))
        params = {"magic": b["magic"], "version": b["version"], "size": b["size"], "offset": b["offset"],
                  "type": "u32", "test": b["test"], "set": {"character": character, "as": "bit"},
                  "expect_rows": b["rows"]}
        if b.get("skip"):   # (rows the seat keeps closed: Shanoa's base Confodere, whose art a seat can't find, §12l)
            params["skip"] = list(b["skip"])
        tested = dict(params, set=T.seat_bit(seat))
        if b.get("sprites"):   # (a weapon table: the template character's sprite ids also in the seat's slot)
            cp = {"from": T.sprite_offset(_equipment(t)["weapon"]["slot"]), "base": T.WEAPON_ROW[4]}
            params["copy"] = dict(cp, index={"character": character, "as": "index"})
            tested["copy"] = dict(cp, index=seat - 1)
        made = recipes.run("table-bits", recipes.parse("table-bits", tested), read, data)
        name = b["table"].rsplit("/", 1)[1][:-4].replace("_", "-")
        o = {"id": "%s-%s" % (prefix, name), "target": b["table"], "build": {"kind": "table-bits", "params": params},
             "expect_sha256": b["sha256"], "sha256": hashlib.sha256(made).hexdigest()}
        d = hodmod.split_dlc(b["table"])
        if d:
            o["enabled_if"] = "dlc.%02d=installed" % d[0]
        out.append(o)
    return out
