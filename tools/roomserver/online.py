"""Puts the room server on the Cloudflare account, turns it off and on, or takes it away (our own notes section 7).

  py -3 -I tools/roomserver/online.py put [--trial]   uploads worker.mjs with its secrets; then its address, its clock.
                                              --trial: for our own tests, 5 open rooms and 40 passes an hour
  py -3 -I tools/roomserver/online.py off|on      no new rooms and no new passes: running games end within a quarter of an hour | back again (limits stay)
  py -3 -I tools/roomserver/online.py status      what stands there, and what players are told
  py -3 -I tools/roomserver/online.py count       the days' rooms, passes, GB and refusals, without addresses or names; exit code 2 with a warning
                                              (what to do then: our own notes)
  py -3 -I tools/roomserver/online.py delete --yes

Talks to Cloudflare's API itself, so the upload token goes to nobody else. Reads from work/relay_trial (git-ignored): turn_key.txt (KEY_ID,
SECRET), server_token.txt (ACCOUNT_ID, API_TOKEN), usage_token.txt (USAGE_TOKEN: may only read the figures, and is the one that the server gets).
Shows none of them. It changes this one Worker and nothing else on the account."""
import argparse
import hashlib
import json
import os
import secrets
import sys
import urllib.error
import urllib.request
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
NAME, CLASSES, CRON, DATE = "openhod-rooms", ["Room", "Gate"], "* * * * *", "2026-12-01"
TRIAL = {"ROOMS_OPEN": "5", "ALL_PASSES_AN_HOUR": "40"}
API = "https://api.cloudflare.com/client/v4"


class Failed(Exception):
    pass


def secrets_folder():
    top = HERE
    while not os.path.isdir(os.path.join(top, "work", "relay_trial")):   # (a worktree lies inside the main folder)
        if os.path.dirname(top) == top:
            raise Failed("no work/relay_trial folder")
        top = os.path.dirname(top)
    return os.path.join(top, "work", "relay_trial")


def read_secrets(folder):
    out = {}
    for name, keys in (("turn_key.txt", ("KEY_ID", "SECRET")), ("server_token.txt", ("ACCOUNT_ID", "API_TOKEN")), ("usage_token.txt", ("USAGE_TOKEN",))):
        with open(os.path.join(folder, name), encoding="utf-8-sig") as f:
            found = {k.strip(): v.strip() for k, _, v in (x.partition("=") for x in f) if v.strip()}
        for k in keys:
            if not found.get(k):
                raise Failed("%s has no %s" % (name, k))
            out[k] = found[k]
    # (a word of our own, made at the first use: it opens the count)
    path = os.path.join(folder, "count_word.txt")
    if not os.path.isfile(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write("COUNT_WORD=%s\n" % secrets.token_hex(24))
    with open(path, encoding="utf-8") as f:
        out["COUNT_WORD"] = f.read().partition("=")[2].strip()
    return out


class Cloudflare:
    def __init__(self, secrets, api=API):
        self.s, self.api = secrets, api + "/accounts/" + secrets["ACCOUNT_ID"]

    def clean(self, text):
        for k, v in self.s.items():
            text = text.replace(v, "<%s>" % k)
        return text

    def ask(self, method, path, body=None, kind="application/json", missing_ok=False):
        r = urllib.request.Request(self.api + path, body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None, method=method,
                                   headers={"Authorization": "Bearer " + self.s["API_TOKEN"], "Content-Type": kind, "User-Agent": "openhod-rooms-setup"})
        try:
            with urllib.request.urlopen(r, timeout=30) as a:
                return json.loads(a.read()).get("result")
        except urllib.error.HTTPError as e:
            if e.code == 404 and missing_ok:
                return None
            try:
                why = "; ".join("%s %s" % (x.get("code"), x.get("message")) for x in json.loads(e.read())["errors"])
            except (ValueError, KeyError, TypeError):
                why = ""
            raise Failed(self.clean("%s %s: HTTP %d %s" % (method, path, e.code, why))) from None
        except OSError as e:
            raise Failed(self.clean("%s %s: %s" % (method, path, e))) from None

    def script(self):
        return next((x for x in self.ask("GET", "/workers/scripts") or [] if x.get("id") == NAME), None)

    def address(self):
        sub = (self.ask("GET", "/workers/subdomain") or {}).get("subdomain")
        if not sub:
            raise Failed("the account has no workers.dev name yet")
        return "https://%s.%s.workers.dev" % (NAME, sub)

    def plain(self):
        there = self.ask("GET", "/workers/scripts/%s/settings" % NAME) or {}
        return {b["name"]: b["text"] for b in there.get("bindings") or [] if b.get("type") == "plain_text"}

    def limits(self):
        """The limits that were set when the server was put there, other than worker.mjs's own."""
        return {k: v for k, v in self.plain().items() if k not in ("OFF", "CODE")}

    def address_open(self, on):
        self.ask("POST", "/workers/scripts/%s/subdomain" % NAME, {"enabled": on, "previews_enabled": False})

    def put(self, off, limits):
        there = self.script()
        if there and there.get("migration_tag") not in (None, "v1"):
            raise Failed("the server there has another store (%s)" % there["migration_tag"])
        plain = {"OFF": "1" if off else "", "CODE": fingerprint(), **limits}
        secret = {"TURN_KEY_ID": self.s["KEY_ID"], "TURN_KEY_SECRET": self.s["SECRET"], "ACCOUNT_ID": self.s["ACCOUNT_ID"], "ANALYTICS_TOKEN": self.s["USAGE_TOKEN"], "COUNT_WORD": self.s["COUNT_WORD"]}
        meta = {"main_module": "worker.mjs", "compatibility_date": DATE, "observability": {"enabled": False}, "logpush": False,
                "usage_model": "standard",
                "bindings": [{"type": "durable_object_namespace", "name": c.upper(), "class_name": c} for c in CLASSES]
                + [{"type": "ratelimit", "name": "BURST", "namespace_id": "1001", "simple": {"limit": 60, "period": 60}}]
                + [{"type": "plain_text", "name": k, "text": v} for k, v in plain.items()]
                + [{"type": "secret_text", "name": k, "text": v} for k, v in secret.items()]}
        if not (there and there.get("migration_tag")):
            meta["migrations"] = {"new_tag": "v1", "new_sqlite_classes": CLASSES}
        with open(os.path.join(HERE, "worker.mjs"), "rb") as f:
            code = f.read()
        line = uuid.uuid4().hex
        body = b"".join([("--%s\r\nContent-Disposition: form-data; name=\"metadata\"\r\nContent-Type: application/json\r\n\r\n%s\r\n" % (line, json.dumps(meta))).encode(),
                         ("--%s\r\nContent-Disposition: form-data; name=\"worker.mjs\"; filename=\"worker.mjs\"\r\nContent-Type: application/javascript+module\r\n\r\n" % line).encode(),
                         code, ("\r\n--%s--\r\n" % line).encode()])
        self.ask("PUT", "/workers/scripts/" + NAME, body, "multipart/form-data; boundary=" + line)
        self.ask("PUT", "/workers/scripts/%s/schedules" % NAME, [{"cron": CRON}])
        self.address_open(True)


def fingerprint():
    """Which worker.mjs lies here: off and on never bring back another one from an old folder."""
    with open(os.path.join(HERE, "worker.mjs"), "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def players_see(address):
    try:
        with urllib.request.urlopen(urllib.request.Request(address + "/v1/status", headers={"User-Agent": "openhod-rooms-setup"}), timeout=10) as r:
            return r.read(300).decode()
    except urllib.error.HTTPError as e:
        return "HTTP %d %s" % (e.code, e.headers.get("X-HoD-Error", ""))
    except OSError as e:
        return "no answer (%s)" % e


def count(c):
    r = urllib.request.Request(c.address() + "/v1/count", headers={"X-HoD-Count": c.s["COUNT_WORD"], "User-Agent": "openhod-rooms-setup"})
    try:
        with urllib.request.urlopen(r, timeout=20) as a:
            q = json.loads(a.read())
    except (OSError, ValueError) as e:
        raise Failed(c.clean("the server doesn't count: %s" % e)) from None
    print("now: %s, %d rooms open; this month %.2f GB of 1,000 free (figure %d s old)" % (q["state"], q["open_rooms"], q["month_gb"], q["figure_seconds_old"]))
    for d in q["days"][-14:]:
        print("%s  %4d rooms  %5d passes  %8.2f GB  refused: %s" % (d["date"], d["rooms"], d["passes"], d["gb"], ", ".join("%s %d" % x for x in sorted(d["refused"].items())) or "none"))
    warnings = [(d["date"], w) for d in q["days"][-2:] for w in d["warnings"]]
    for w in warnings:
        print("WARNING %s: %s (our own notes)" % w)
    return 2 if warnings else 0


def main(argv=None):
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("what", choices=("put", "off", "on", "status", "count", "delete"))
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--trial", action="store_true")
    ap.add_argument("--folder", help="another folder with the three files (tests)")
    ap.add_argument("--api", default=API, help="tests")
    a = ap.parse_args(argv)
    try:
        c = Cloudflare(read_secrets(a.folder or secrets_folder()), a.api)
        if a.what == "delete":
            if not a.yes:
                raise Failed("deleting ends every room; say --yes")
            c.ask("DELETE", "/workers/scripts/%s?force=true" % NAME, missing_ok=True)
            print("deleted")
            return 0
        if a.what == "count":
            return count(c)
        if a.what in ("off", "on") and not c.script():
            raise Failed("no server there")
        if a.what in ("off", "on") and c.plain().get("CODE") != fingerprint():
            if a.what == "on":
                raise Failed("the server there is another one than the worker.mjs of this folder: use the folder it came from, or put")
            c.address_open(False)
            print("off: this folder holds another worker.mjs, so the server's address is closed instead. `put` or `on` from the right folder opens it")
            return 0
        if a.what in ("put", "off", "on"):
            c.put(a.what == "off", (TRIAL if a.trial else {}) if a.what == "put" else c.limits())
        there = c.script()
        print("server: %s" % ("stands, changed %s" % there.get("modified_on") if there else "none there"))
        if there:
            address = c.address()
            print("limits set: %s" % (c.limits() or "worker.mjs's own"))
            print("address: %s\nplayers are told: %s" % (address, players_see(address) if a.api == API else "-"))
    except (Failed, OSError) as e:
        print("online: " + str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
