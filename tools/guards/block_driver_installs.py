"""Claude Code PreToolUse hook: refuse any shell command that installs or triggers a driver or system installer.

User order, 2026-12-06: "Never ever allow that to happen again", after a session's `pip install vgamepad` launched
the ViGEmBus driver installer on the host. Exit code 2 blocks the tool call and shows the reason to the session.
Wired up in .claude/settings.json (PreToolUse, matcher "Bash|PowerShell").
"""
import json
import re
import sys

PATTERNS = [
    (r"\bpip3?(\.exe)?\b[^\n]*\binstall\b[^\n]*\bvgamepad\b", "pip-installing vgamepad runs the ViGEmBus driver installer"),
    (r"\bmsiexec(\.exe)?\b(?![^\n]*\s/a\s)", "msiexec (only /a administrative extracts are allowed)"),
    (r"\bpnputil\b", "pnputil installs drivers"),
    (r"\bdevcon(\.exe)?\b", "devcon installs drivers"),
    (r"\bnefconw?\b", "nefcon installs drivers"),
    (r"ViGEmBus\w*Setup", "ViGEmBus driver setup"),
    (r"HidHide\w*Setup", "HidHide driver setup"),
    (r"\bdism(\.exe)?\b[^\n]*/add-driver", "DISM driver install"),
    (r"\bsc(\.exe)?\s+create\b|\bNew-Service\b", "creating a Windows service"),
    (r"\brundll32(\.exe)?\b[^\n]*setupapi", "setupapi INF install"),
    (r"\b(winget|choco|scoop)\s+install\b", "system package installs"),
]

# Commands run only inside the Windows Sandbox box (`wsb exec`) don't touch the host.
SANDBOX_ONLY = re.compile(r"\bwsb(\.exe)?\s+exec\b", re.I)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not cmd or SANDBOX_ONLY.search(cmd):
        return 0
    for pat, why in PATTERNS:
        if re.search(pat, cmd, re.I):
            sys.stderr.write(
                "BLOCKED (user rule, 2026-12-06): no driver or system installer may run on this PC (%s). Never "
                "install, repair or trigger drivers (ViGEmBus, HidHide, any .inf/.msi setup) and never pip-install "
                "vgamepad. If a task seems to need one, stop and tell the coordinator; the user installs drivers "
                "themself.\n" % why)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
