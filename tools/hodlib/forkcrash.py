"""OpenHoD crash context, the Mod Loader's side (T-recomp-fork-crash-context; the fork's src/crash_context.h).

write_active_mods(exe, act, pkgs): <exe folder>\\hodmods\\active_mods.txt, written at each start of an OpenHoD build.
The game copies it at boot and every crash report (<exe folder>\\logs\\crash_*.txt) lists it, so a report says which
mods were on. One line per thing, '#' comments:
  mod <id> <version> <title>          each game mod that goes in, in the Mod Loader's order
  package <number> <kind> <title>     each content package installed (chapters, music, characters, ...)
A title is kept on one line (tabs and line breaks become spaces). The game keeps the first 8 KB.

crash_summary(logs_dir, since): the newest crash report written at or after `since` (time.time()), cut down for the
Game settings page after a game ends with an error: the exception, the map note, the guest line, the first frame and
the top guest frames, the mods and the last calls into mod code and the game API. None when there is none.
crash_text(summary): that summary as a few lines of text.
"""
import glob
import os

FOLDER = "hodmods"
FILE = "active_mods.txt"
HEADER = ("# OpenHoD: the mods of this start (written by the Mod Loader at each start; the game lists them in its crash\n"
          "# reports, logs\\crash_*.txt). mod <id> <version> <title> / package <number> <kind> <title>\n")
TOP_GUEST_FRAMES = 5
LAST_CALLS = 8


def path_for(exe):
    return os.path.join(os.path.dirname(os.path.abspath(exe)), FOLDER, FILE)


def _one_line(text):
    return " ".join(str(text if text is not None else "").split())


def active_mods_text(act, pkgs):
    """The file's text. act: the start's mods ({"id", "version", "title"}); pkgs: packages(cfg)."""
    lines = [HEADER.rstrip("\n")]
    for m in act or []:
        lines.append("mod %s %s %s" % (_one_line(m.get("id")) or "-", _one_line(m.get("version")) or "-",
                                       _one_line(m.get("title"))))
    for p in pkgs or []:
        lines.append("package %s %s %s" % (_one_line(p.get("package")) or "-", _one_line(p.get("kind")) or "-",
                                           _one_line(p.get("title") or p.get("name"))))
    return "\n".join(line.rstrip() for line in lines) + "\n"


def write_active_mods(exe, act, pkgs):
    """Writes <exe folder>\\hodmods\\active_mods.txt (atomically). Raises OSError."""
    path = path_for(exe)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", errors="replace", newline="\n") as f:
        f.write(active_mods_text(act, pkgs))
    os.replace(tmp, path)


def remove_active_mods(exe):
    """Takes a stale list away (a start whose list could not be written must not show another start's)."""
    try:
        os.remove(path_for(exe))
    except OSError:
        pass


def newest_report(logs_dir, since):
    """The newest logs_dir\\crash_*.txt modified at or after `since`; None when none."""
    best, best_t = None, None
    for p in glob.glob(os.path.join(glob.escape(logs_dir), "crash_*.txt")):
        try:
            t = os.path.getmtime(p)
        except OSError:
            continue
        if t >= since and (best_t is None or t > best_t):
            best, best_t = p, t
    return best


def parse_report(text):
    """A crash report's text -> {exception, map, guest, frames, mods, calls}."""
    out = {"exception": "", "map": "", "guest": "", "frames": [], "mods": [], "calls": []}
    section = None
    first_frame = None
    guest_frames = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("exception "):
            out["exception"] = line
            section = None
        elif line.startswith("map: "):
            out["map"] = line
            section = None
        elif line.startswith("mods"):
            section = "mods"
            if line.startswith("mods: "):   # ("mods: no hodmods\active_mods.txt ...")
                out["mods"].append(line[len("mods: "):])
        elif line.startswith("last calls"):
            section = "calls"
        elif line.startswith("guest: "):
            out["guest"] = line
            section = None
        elif line.startswith("stack"):
            section = "stack"
        elif section == "mods" and line.startswith("  "):
            out["mods"].append(line.strip())
        elif section == "calls" and line.startswith("  "):
            out["calls"].append(line.strip())
        elif section == "stack" and line.startswith("  #"):
            frame = line.strip()
            if first_frame is None:
                first_frame = frame
            if "[guest " in frame and len(guest_frames) < TOP_GUEST_FRAMES:
                guest_frames.append(frame)
        elif not line.startswith("  "):
            section = None if section in ("mods", "calls") else section
    if first_frame and first_frame not in guest_frames:
        out["frames"].append(first_frame)
    out["frames"].extend(guest_frames)
    out["calls"] = out["calls"][-LAST_CALLS:]
    return out


def crash_summary(logs_dir, since):
    path = newest_report(logs_dir, since)
    if not path:
        return None
    try:
        with open(path, "rb") as f:
            text = f.read(256 * 1024).decode("utf-8", "replace")
    except OSError:
        return None
    out = parse_report(text)
    out["file"] = path
    return out


def crash_text(summary):
    """The summary as text lines (the Game settings page)."""
    if not summary:
        return ""
    lines = ["Crash report: %s" % summary.get("file", "")]
    for key in ("exception", "map", "guest"):
        if summary.get(key):
            lines.append(summary[key])
    if summary.get("frames"):
        lines.append("Frames (first, then guest functions):")
        lines += ["  " + f for f in summary["frames"]]
    if summary.get("calls"):
        lines.append("Last calls into mods and the game API (newest last):")
        lines += ["  " + c for c in summary["calls"]]
    if summary.get("mods"):
        lines.append("Mods:")
        lines += ["  " + m for m in summary["mods"]]
    return "\n".join(lines)
