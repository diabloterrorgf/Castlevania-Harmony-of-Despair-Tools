"""`hodtools items`: prints the item catalog (hodlib/items.py catalog): type, row, id, name (T-loader-items-dump).

  hodtools items [--type weapon|3|...] [--find TEXT] [--package N] [--lang en] [--json]

The ability values (attack, defence, effects) are not in the catalog; they sit in each set's rows
(docs/research/ITEM_SLOTS_SPEC.md) and are not read here."""
import argparse
import json
import sys


def select(entries, type_=None, find=None, package=None):
    """The catalog entries of one type (number or kind name), whose name has `find`, from one package."""
    out = []
    for e in entries:
        if type_ is not None and str(type_).lower() not in (str(e["type"]), e["kind"].lower()):
            continue
        if find and find.lower() not in str(e["name"]).lower():
            continue
        if package is not None and e["package"] != package:
            continue
        out.append(e)
    return out


def table(entries):
    """Text lines: a header and one line per entry (type number and kind, row, id as hex, package, name)."""
    lines = ["%-4s %-12s %6s %-10s %3s  %s" % ("type", "kind", "row", "id", "pkg", "name")]
    for e in entries:
        lines.append("%-4d %-12s %6d 0x%08X %3d  %s" % (e["type"], e["kind"], e["index"], e["id"], e["package"], e["name"]))
    return lines


def main(argv=None, entries=None):
    ap = argparse.ArgumentParser(prog="hodtools items", description=__doc__.split("\n")[0])
    ap.add_argument("--type", help="only this item type: a number (3) or a kind (weapon, armor, soul, ...)")
    ap.add_argument("--find", help="only names containing this text (any case)")
    ap.add_argument("--package", type=int, help="only this package (0 = the base game)")
    ap.add_argument("--lang", default="en")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a table")
    a = ap.parse_args(argv)
    if entries is None:
        from . import items
        entries = items.catalog(a.lang)
    sel = select(entries, a.type, a.find, a.package)
    if a.json:
        print(json.dumps(sel, indent=1))
    else:
        print("\n".join(table(sel)))
    return 0 if sel else 1


if __name__ == "__main__":
    sys.exit(main())
