"""What the tools' local web servers (Mod Loader, Level Editor) tell and ask the browser, so a web page of another site
can't use them: it can't show them in a frame, load anything from them (a picture's size already tells what is on the
disk), and a script that got into one of our own pages as text never runs.

POSTs are guarded by the servers themselves (same origin, and a header or content type another site can't send)."""

# script-src: only our own files, never a script or an on... attribute inside a page's HTML
POLICY = "script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'"
HEADERS = (("Content-Security-Policy", POLICY), ("X-Frame-Options", "SAMEORIGIN"), ("X-Content-Type-Options", "nosniff"),
           ("Cross-Origin-Resource-Policy", "same-origin"))


def foreign(headers, path):
    """Whether a GET comes out of another site's page (another port of this PC is another site too). A link or a typed
    address may still open our pages, never an /api/ address. Programs that aren't browsers send no such headers."""
    if headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin"):
        return False
    opened = headers.get("Sec-Fetch-Mode") == "navigate" and headers.get("Sec-Fetch-Dest") == "document"
    return not opened or path.lower().startswith("/api/")


class Guard:
    """Mixed into a request handler: every answer carries HEADERS."""

    def end_headers(self):
        for k, v in HEADERS:
            self.send_header(k, v)
        super().end_headers()
