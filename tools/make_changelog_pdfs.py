"""Make the two changelog PDFs from CHANGELOG.md with Edge (or Chrome) in headless mode.

  python tools/make_changelog_pdfs.py

  docs/HoD Editor Changelog.pdf                  the latest release plus "Unreleased"
  docs/HoD Editor Changelog - All Versions.pdf   every version

CHANGELOG.md uses only headings, "- " bullets (some nested by indentation), paragraphs, **bold**, *italic* and `code`,
so a small converter is enough (no Markdown library needed).
"""
import html
import os
import re
import shutil
import subprocess
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "CHANGELOG.md")
OUT_CURRENT = os.path.join(ROOT, "docs", "HoD Editor Changelog.pdf")
OUT_ALL = os.path.join(ROOT, "docs", "HoD Editor Changelog - All Versions.pdf")
BROWSERS = [os.path.join(os.environ.get(v, ""), *p) for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
            for p in (("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe"))]

CSS = """
body { font: 10pt/1.4 "Segoe UI", Arial, sans-serif; color: #111; margin: 0; }
h1 { font-size: 20pt; margin: 0 0 6pt; }
h2 { font-size: 14pt; margin: 18pt 0 4pt; border-bottom: 1px solid #999; padding-bottom: 2pt; break-after: avoid; }
h3 { font-size: 11pt; margin: 10pt 0 3pt; break-after: avoid; }
ul { margin: 3pt 0 3pt 0; padding-left: 16pt; }
li { margin: 0 0 3pt; }
p { margin: 4pt 0; }
code { font: 9pt Consolas, monospace; background: #eee; padding: 0 2px; overflow-wrap: anywhere; }
"""


def inline(text):
    t = html.escape(text, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])", r"<i>\1</i>", t)
    return t


def sections(lines):
    """(heading line, [body lines]) for each '## ' section, and the text before the first one."""
    head, secs = [], []
    for ln in lines:
        if ln.startswith("## "):
            secs.append((ln[3:].strip(), []))
        elif secs:
            secs[-1][1].append(ln)
        else:
            head.append(ln)
    return head, secs


def render(lines):
    """Headings, bullets (nested by indent, wrapped lines joined) and paragraphs to HTML."""
    out, stack, cur = [], [], None   # stack: indents of the open <ul>s; cur: the open bullet or paragraph [kind, indent, text]

    def flush():
        nonlocal cur
        if cur:
            if cur[0] == "p":
                out.append("<p>%s</p>" % inline(cur[2]))
            else:
                out.append("<li>%s" % inline(cur[2]))   # (closed when the next bullet or the list ends)
        cur = None

    def close_to(indent):
        while stack and stack[-1] > indent:
            stack.pop()
            out.append("</li></ul>")

    for raw in lines:
        ln = raw.rstrip()
        if not ln.strip():
            flush()
            continue
        m = re.match(r"^(\s*)- (.*)$", ln)
        if m:
            flush()
            ind = len(m.group(1))
            close_to(ind)
            if stack and stack[-1] == ind:
                out.append("</li>")
            else:
                stack.append(ind)
                out.append("<ul>")
            cur = ["li", ind, m.group(2).strip()]
            continue
        h = re.match(r"^(#{1,6}) (.*)$", ln)
        if h:
            flush()
            close_to(-1)
            n = len(h.group(1))
            out.append("<h%d>%s</h%d>" % (n, inline(h.group(2)), n))
            continue
        if cur:
            cur[2] += " " + ln.strip()   # a wrapped line of the bullet or paragraph
        else:
            close_to(-1)
            cur = ["p", 0, ln.strip()]
    flush()
    close_to(-1)
    return "\n".join(out)


def build(title, intro, secs):
    body = ["<h1>%s</h1>" % html.escape(title), render(intro)]
    for name, lines in secs:
        body.append("<h2>%s</h2>" % inline(name))
        body.append(render(lines))
    return "<!doctype html><html><head><meta charset='utf-8'><title>%s</title><style>%s</style></head><body>%s</body></html>" % (
        html.escape(title), CSS, "\n".join(body))


def to_pdf(browser, page, out):
    """Print an HTML file to a PDF; headless Edge sometimes exits without writing, so up to three tries."""
    if os.path.exists(out):
        os.remove(out)
    for _ in range(3):
        profile = tempfile.mkdtemp(prefix="hod-changelog-pdf-")
        try:
            subprocess.run([browser, "--headless=new", "--disable-gpu", "--user-data-dir=" + profile, "--no-pdf-header-footer",
                            "--print-to-pdf=" + out, "file:///" + page.replace(os.sep, "/")], capture_output=True, timeout=180)
            for _ in range(60):
                if os.path.exists(out) and os.path.getsize(out) > 0:
                    return True
                time.sleep(0.5)
        finally:
            for _ in range(40):
                shutil.rmtree(profile, ignore_errors=True)
                if not os.path.exists(profile):
                    break
                time.sleep(0.5)
    return False


def main():
    with open(SRC, encoding="utf-8") as f:
        lines = f.read().replace("\r\n", "\n").split("\n")
    head, secs = sections(lines)
    intro = [ln for ln in head if not ln.startswith("# ")]
    release = next(i for i, (n, _) in enumerate(secs) if n != "Unreleased")   # the newest release
    jobs = [
        ("HoD Tools and OpenHoD: Changelog", secs[:release + 1], OUT_CURRENT),
        ("HoD Tools and OpenHoD: Changelog, All Versions", secs, OUT_ALL),
    ]
    browser = next((b for b in BROWSERS if os.path.isfile(b)), None)
    if not browser:
        raise SystemExit("needs Microsoft Edge or Google Chrome")
    tmp = tempfile.mkdtemp(prefix="hod-changelog-html-")
    try:
        for n, (title, part, out) in enumerate(jobs):
            page = os.path.join(tmp, "page%d.html" % n)
            with open(page, "w", encoding="utf-8") as f:
                f.write(build(title, intro, part))
            ok = to_pdf(browser, page, out)
            print(out, os.path.getsize(out) if ok else "NOT WRITTEN")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
