"""Online play switches in a Wrexxial game COPY's harmonyrecomp.toml.

Wrexxial's HarmonyRecomp has online co-op off by default (netplay_enabled = false): the game then runs the SDK's offline
behaviour (no Live sign-in), so the Multiplayer menus can't start. A copy a test launches needs
    netplay_enabled = true, netplay_name = "<= 15 chars>", netplay_server = "" (LAN only) or a server address.
Only top-level keys are touched (a key after a [table] would belong to that table); line endings and a BOM stay.
Never for the player's install: set_netplay refuses the folders named in `protect`.
"""
import os
import re

NAME_MAX = 15


def _quote(s):
    return '"%s"' % str(s).replace("\\", "\\\\").replace('"', '\\"')


def clean_name(name):
    """At most NAME_MAX characters, no control characters; "" -> "Player"."""
    name = re.sub(r"[\x00-\x1f\x7f]", "", str(name or "")).strip() or "Player"
    return name[:NAME_MAX].rstrip()


def edit_text(text, values):
    """text with each {key: toml literal} set at the top level (first line replaced, repeats dropped, a missing key
    added before the first [table])."""
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    end = next((i for i, ln in enumerate(lines) if ln.lstrip().startswith("[")), len(lines))
    head, tail = lines[:end], lines[end:]
    for key, lit in values.items():
        pat = re.compile(r"\s*%s\s*=" % re.escape(key))
        at = [i for i, ln in enumerate(head) if pat.match(ln)]
        if at:
            head[at[0]] = "%s = %s" % (key, lit)
            head = [ln for i, ln in enumerate(head) if i not in at[1:]]
        else:
            head.append("%s = %s" % (key, lit))
    return nl.join(head + tail) + nl


def set_netplay(toml_path, enabled=True, name=None, server=None, protect=()):
    """Write netplay_enabled (and netplay_name / netplay_server when given; None leaves the key as it is) into the
    copy's settings file, created when missing. Refuses a file in any folder of `protect`. -> {key: literal} written."""
    folder = os.path.dirname(os.path.abspath(toml_path))
    for p in protect:
        if p:
            try:
                if os.path.samefile(folder, p if os.path.isdir(p) else os.path.dirname(p)):
                    raise ValueError("refusing to write the install's settings (%s)" % toml_path)
            except OSError:
                pass
    want = {"netplay_enabled": "true" if enabled else "false"}
    if name is not None:
        want["netplay_name"] = _quote(clean_name(name))
    if server is not None:
        want["netplay_server"] = _quote(server)
    raw = open(toml_path, "rb").read() if os.path.isfile(toml_path) else b""
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    out = edit_text(text, want)
    with open(toml_path, "wb") as f:
        f.write((b"\xef\xbb\xbf" if bom else b"") + out.encode("utf-8"))
    return want
