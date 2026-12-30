"""Make the PDF of a report in Markdown, beside it, with Edge (or Chrome) in headless mode.

  python tools/make_report_pdf.py docs/research/LUCK.md

It knows what those reports use: headings, bullets, numbered lists, tables, quotes, code blocks (also indented under a
bullet), rules, **bold**, *italic*, `code` and links. A first line <!-- landscape --> turns the pages."""
import html
import os
import re
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_changelog_pdfs as pdfs  # noqa: E402

CSS = pdfs.CSS + """
@page { size: A4; margin: 16mm 15mm; }
table { border-collapse: collapse; margin: 6pt 0; }
td, th { border: 1px solid #bbb; padding: 2pt 5pt; text-align: left; vertical-align: top; }
th { background: #eee; }
tr { break-inside: avoid; }
pre { font: 8.5pt/1.35 Consolas, monospace; background: #f3f3f3; padding: 5pt 7pt; white-space: pre-wrap; }
blockquote { margin: 5pt 0; padding: 1pt 9pt; border-left: 3px solid #999; background: #f6f6f6; }
hr { border: 0; border-top: 1px solid #ccc; margin: 12pt 0; }
a { color: #1a4d8f; }
"""


def inline(t):
    links = []

    def keep(m):
        links.append('<a href="%s">%s</a>' % (html.escape(m.group(2)), html.escape(m.group(1), quote=False)))
        return "\x00%d\x00" % (len(links) - 1)
    t = pdfs.inline(re.sub(r"(?<!\\)\[([^\]]+)\]\((https?://[^)\s]+)\)", keep, t).replace("\\*", "\x01").replace("\\|", "|"))
    return re.sub("\x00(\\d+)\x00", lambda m: links[int(m.group(1))], t).replace("\x01", "*")


def cells(ln):
    return [c.strip() for c in re.split(r"(?<!\\)\|", ln.strip()[1:-1])]


def blocks(lines):
    """The lines as HTML; what is indented under a list item is rendered inside it."""
    out, i = [], 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
        elif ln.startswith("```"):
            j = next((k for k in range(i + 1, len(lines)) if lines[k].startswith("```")), len(lines))
            out.append("<pre>%s</pre>" % html.escape("\n".join(lines[i + 1:j]), quote=False))
            i = j + 1
        elif re.match(r"#{1,6} ", ln):
            n = len(ln) - len(ln.lstrip("#"))
            out.append("<h%d>%s</h%d>" % (n, inline(ln[n + 1:]), n))
            i += 1
        elif re.fullmatch(r"-{3,}", ln.strip()):
            out.append("<hr>")
            i += 1
        elif ln.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|[\s:|-]+\|", lines[i + 1].strip()):
            out.append("<table><tr>%s</tr>" % "".join("<th>%s</th>" % inline(c) for c in cells(ln)))
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                out.append("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c) for c in cells(lines[i])))
                i += 1
            out.append("</table>")
        elif ln.startswith(">"):
            j = i
            while j < len(lines) and lines[j].startswith(">"):
                j += 1
            out.append("<blockquote>%s</blockquote>" % blocks([x[1:].removeprefix(" ") for x in lines[i:j]]))
            i = j
        elif re.match(r"(- |\d+\. )", ln):
            kind = "ul" if ln.startswith("- ") else "ol"
            out.append("<%s>" % kind)
            while i < len(lines) and (m := re.match(r"(- |\d+\. )(.*)", lines[i])) and (m.group(1) == "- ") == (kind == "ul"):
                j = i + 1
                while j < len(lines) and (lines[j].startswith("  ") or not lines[j].strip()):
                    j += 1
                sub = lines[i + 1:j]
                pad = min((len(x) - len(x.lstrip()) for x in sub if x.strip()), default=0)
                out.append("<li>%s%s</li>" % (inline(m.group(2)), blocks([x[pad:] for x in sub])))
                i = j
            out.append("</%s>" % kind)
        else:
            j = i
            while j < len(lines) and lines[j].strip() and (j == i or not re.match(r"(- |\d+\. |#|>|\||```)", lines[j])):
                j += 1
            out.append("<p>%s</p>" % inline(" ".join(x.strip() for x in lines[i:j])))
            i = j
    return "\n".join(out)


def main():
    src = os.path.abspath(sys.argv[1])
    out = os.path.splitext(src)[0] + ".pdf"
    with open(src, encoding="utf-8") as f:
        lines = f.read().split("\n")
    css = CSS.replace("size: A4;", "size: A4 landscape;") if lines[0].strip() == "<!-- landscape -->" else CSS
    lines = [ln for ln in lines if not ln.startswith("<!--")]
    title = next((ln[2:] for ln in lines if ln.startswith("# ")), os.path.basename(src))
    browser = next((b for b in pdfs.BROWSERS if os.path.isfile(b)), None)
    if not browser:
        raise SystemExit("needs Microsoft Edge or Google Chrome")
    tmp = tempfile.mkdtemp(prefix="hod-report-html-")
    try:
        page = os.path.join(tmp, "page.html")
        with open(page, "w", encoding="utf-8") as f:
            f.write("<!doctype html><html><head><meta charset='utf-8'><title>%s</title><style>%s</style></head><body>%s</body></html>" % (
                html.escape(title), css, blocks(lines)))
        print(out, os.path.getsize(out) if pdfs.to_pdf(browser, page, out) else "NOT WRITTEN")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
