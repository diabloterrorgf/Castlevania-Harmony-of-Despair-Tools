"""The texts every download carries beside the program: the licenses, the notices, the Terms of Service and the Privacy Policy.

The packages (make_package.py, make_linux_package.py, make_github_release.py) copy PACKAGE_FILES, the phone's app gets the last two
from recompfork/app_licenses.py, publish_snapshot.py looks for all of them, and the Mod Loader shows the last two (Credits & License)."""
import os
import re
import shutil

from . import roomserver

# (the file in the source, its name in a package)
PACKAGE_FILES = (("LICENSE", "LICENSE.txt"), ("LICENSE-docs", "LICENSE-docs.txt"), ("NOTICE.md", "NOTICE.txt"),
                 ("TERMS.md", "TERMS.txt"), ("PRIVACY.md", "PRIVACY.txt"))
SHOWN = {"terms": ("Terms of Service", "TERMS"), "privacy": ("Privacy Policy", "PRIVACY")}
SETTLED = tuple(name + ".md" for _, name in SHOWN.values())   # (written anew by settle, also in the published source)


INSIDE = "licenses"   # (the folder of "HoD Editor Files" with the texts the tools show: a player may leave the outer ones behind)


def settle(text, codes=None):
    """The text as players get it. TERMS.md and PRIVACY.md hold what is said about room codes (Cloudflare) in comments that begin with
    "<!-- room codes:": it is part of the text exactly when the programs have the room server's address (roomserver.URL), and gone else."""
    codes = bool(roomserver.URL) if codes is None else codes
    keep = r"\1" if codes else ""
    text = re.sub(r"(?ms)^<!-- room codes:\r?\n(.*?)^-->\r?\n", keep, text)   # (whole lines)
    return re.sub(r"(?s)<!-- room codes:(.*?)-->", keep, text)              # (words in a line)


def write_settled(src, dst, codes=None):
    with open(src, encoding="utf-8", newline="") as f:
        text = f.read()
    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.write(settle(text, codes))


def copy(root, out):
    """Puts PACKAGE_FILES of the checkout root into the package folder out, and the texts the tools show into its "HoD Editor Files" too."""
    for src, dst in PACKAGE_FILES:
        put = write_settled if src in SETTLED else shutil.copyfile
        put(os.path.join(root, src), os.path.join(out, dst))
    inside = os.path.join(out, "HoD Editor Files", INSIDE)
    os.makedirs(inside, exist_ok=True)
    for _, name in SHOWN.values():
        write_settled(os.path.join(root, name + ".md"), os.path.join(inside, name + ".txt"))


def read(key, root):
    """The text SHOWN[key] as players get it. root: a checkout, or a package's "HoD Editor Files"."""
    name = SHOWN[key][1]
    for path in (os.path.join(root, name + ".md"), os.path.join(root, INSIDE, name + ".txt"), os.path.join(os.path.dirname(os.path.abspath(root)), name + ".txt")):
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                return settle(f.read())
    raise OSError("%s.txt is not beside the program: it comes with every download" % name)


def plain(text):
    """Markdown as plain text for a page of any width: no marks, and each paragraph, point and table row on one line."""
    out, open_line = [], False
    for line in text.replace("\r\n", "\n").split("\n"):
        s = line.strip()
        if re.fullmatch(r"\|[\s|:-]+\|", s):   # (the line under a table's head)
            continue
        starts = re.match(r"(#+|[-*]) |\|", s)
        if s.startswith("|"):
            s = " - ".join(c.strip() for c in s.strip("|").split("|") if c.strip())
        s = re.sub(r"^#+ ", "", s)
        s = re.sub(r"^[-*] ", "\u2022 ", s)
        s = re.sub(r"<(https?://[^>]+)>", r"\1", s.replace("**", "").replace("`", ""))
        s = re.sub(r"(?<!\w)\*([^*]+)\*(?!\w)", r"\1", s)
        if s and open_line and not starts:
            out[-1] += " " + s
        else:
            out.append(s)
        open_line = bool(s) and not line.startswith("#")
    return "\n".join(out).strip() + "\n"
