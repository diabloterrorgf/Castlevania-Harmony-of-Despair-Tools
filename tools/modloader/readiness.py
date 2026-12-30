"""What a player lacks of a host's setup (the chapters and game mods of its mod list), for the player's own messages: missing, here but
not ready to be turned on, or here in another version. Information only; which game mods must match is modrules.py's.

A game mod can be installed and still not be ready: it needs files from the player's own games (a disc or ROM they own) that they
haven't chosen or don't have, it needs a library this PC can't build, or it can't run in their game.
"""
TITLE_CUT = 48


def _cut(s, n):
    return " ".join(str(s or "").split())[:n]


def cant_from_report(report):
    """[{id, title, kind, detail}]: the game mods of a mod list's check (modloader.check_list) this player has but
    can't turn on (kind files / no-files / unusable), and the chapters whose art can't be made here: from a DLC
    they lack (dlc), or another reason (art), with why."""
    out = [{"id": c.get("id") or c.get("title"), "title": c.get("title"), "kind": "dlc" if c.get("lacks_dlc") else "art",
            "detail": " and ".join(c.get("lacks_dlc") or []) or c["no_art"]} for c in report.get("chapters") or [] if c.get("no_art")]
    for g in report.get("game_mods") or []:
        if g.get("status") == "needs-files":
            out.append({"id": g.get("local") or g.get("id"), "title": g.get("title") or g.get("id"),
                        "kind": "no-files" if g.get("declined") else "files",
                        "detail": " and ".join(g.get("sources") or []) or "games"})
        elif g.get("status") == "unusable":
            out.append({"id": g.get("local") or g.get("id"), "title": g.get("title") or g.get("id"),
                        "kind": "unusable", "detail": g.get("why") or ""})
    return out


def player_line(c):
    """What the player sees of one entry of cant_from_report()."""
    if c["kind"] == "files":
        return "%s needs files from your own %s, not chosen yet: choose them in its settings (the gear)" % (c["title"], c["detail"])
    if c["kind"] == "dlc":
        return "%s needs your own %s DLC, which is not installed" % (c["title"], c["detail"])
    if c["kind"] == "no-files":
        return "%s needs files from your own %s, which you said you don't have: it stays off" % (c["title"], c["detail"])
    return "%s: %s" % (c["title"], c["detail"])   # (detail: "it can't be on in your game: ...")


def rows_from_report(report):
    """[[title, kind]] of a check of the host's list: what the player is missing, has but not fully configured for
    play, or has in another version."""
    out = []
    for x in (report.get("chapters") or []) + (report.get("game_mods") or []):
        st = x.get("status")
        kind = "setup" if x.get("no_art") else "missing" if st in ("missing", "in-file") else "setup" if st in ("needs-files", "unusable") else \
            "version" if st == "other-version" else None
        if kind:
            out.append([_cut(x.get("title") or x.get("id"), TITLE_CUT) or "?", kind])
    return out
