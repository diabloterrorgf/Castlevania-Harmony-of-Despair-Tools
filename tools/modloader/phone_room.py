"""The room of a running online game in OpenHoD's Android app (phone.py's command online_room; docs/research/F7_ONLINE.md section 5.6):
the PC's own room code (forkroom.py) beside the game, in the app's loader process, until the game ends.

The game's live link takes one client, which is the app's OnlineLink.java. It hands the lines on over a socket pair (OnlineRoom.java):
  in   the game's lines as they come ({"online": ...}, {"ctl": ...}, {"ctlfail": ...}), and the page's {"do": "fetch"}, {"do": "share", "on": bool}
  out  {"ctl": ...} for the game, and {"room": view()} whenever it changed
ARGUMENT is LoaderService's JSON, {"files": [{"fd"}]}: our end of the pair, closed here. Nothing is installed while the game runs: what the
host sends is kept as HOST_FILES for the page (phone_content.py add_host)."""
import json
import os
import queue
import socket
import sys
import threading
import time

from modloader import forkonline, forkroom
from phone_content import HOST_FILES

GAME = ("setup", "export_list", "check_list", "share_dir")   # (of what the PC's rooms use)
TICK = 1.0
HERE_NOW = "The host's files are on this device now. Close the game, open Play online again and add them there, then join again"


class _Given(forkonline._Sock):
    """PipeClient's calls on a socket that is connected already."""

    def __init__(self, sock):
        super().__init__()
        self.sock, self.over = sock, False
        sock.settimeout(self.WRITE_TIMEOUT)

    def open(self, name):
        s, self.sock = self.sock, None
        return s

    def close(self, s):
        self.over = True
        super().close(s)


class _Client(forkonline.PipeClient):
    def __init__(self, sock):
        win = _Given(sock)
        super().__init__(1, "", lambda: not win.over, name="the app", win=win)
        self.asked = queue.Queue()

    def handle(self, msg):
        if isinstance(msg, dict) and "do" in msg:
            self.asked.put(msg)
        else:
            super().handle(msg)

    def read_out(self):
        """Waits for the messages that came before the end."""
        done = threading.Event()
        self._ctlq.put((lambda _: done.set(), None))
        done.wait(10)


def _given(argument):
    return socket.socket(fileno=int(json.loads(argument)["files"][0]["fd"]))


def _size(n):
    return "%.1f MB" % (n / 1048576) if n < 10 << 20 else "%d MB" % (n >> 20)


def _names(titles, more=0):
    return ", ".join(titles) + (", ..." if more > len(titles) else "")


def _sentence(text):
    return text[:1].upper() + text[1:] + ("" if text.endswith((".", "...")) else ".") if text else ""


def ending(online):
    """When a room by code ends for want of a new pass, and why ("" when it goes on): the game's state, OPENHOD_ROOM_CODE_INTERFACE.md section 6."""
    at = online.get("ends")
    if online.get("ending") is not True or type(at) is not int or not 0 < at < 1 << 33:
        return ""
    why = {"limit": "the free amount for room codes is used up", "unreachable": "the room server can't be reached"}.get(online.get("word"), "room codes don't work right now")
    return "This room ends at %s: %s." % (time.strftime("%H:%M", time.localtime(at)), why)


def view(state, inside=True):
    """ForkRoom.state() as the app shows it: {"host", "share": what a host's switch says, "can_share": whether there is one (not with a room code), "players": [a line each], "text", "ask": the
    host's files can be asked for, "banner": what is said once over the game}. inside: the
    game is in a room now."""
    if not inside:
        return {"host": False, "share": False, "can_share": False, "players": [], "text": HERE_NOW + "." if state["files"] else "", "ask": False, "banner": ""}
    players = []
    for m in state["members"].values():
        who = m["name"] + (" (host)" if m["host"] else "")
        players.append("%s: %s" % (who, "their setup hasn't come yet" if not m["known"] else "the same chapters and game mods as you" if m["same"]
                                   else "; ".join(m["differences"])) + "".join("\n%s %s" % (m["name"], c) for c in m["chars"]))
    out = {"host": state["host"], "share": state["host"] and state["share_on"], "can_share": state["host"] and not state.get("no_files"), "players": players, "text": "", "ask": False, "banner": ""}
    if state.get("no_files"):   # (what is missing stands at the players)
        lacks = [d for m in state["members"].values() if m["host"] for d in m["differences"] if d.startswith("you don't have")]
        if any(m["known"] and not m["same"] for m in state["members"].values()):
            out["text"] = "Chapters and game mods are not sent in a room with a room code: get them from the host as a file. What you both have you can play together."
        if lacks:
            out["banner"] = _sentence("compared with the host, " + lacks[0]) + " Tap here to see more."
        return out
    if state["host"]:
        return out
    lines, rep = [], (state["list"] or {}).get("report")
    if not state["list"]:
        lines.append("Getting the host's list of chapters and game mods..." if state["list_progress"] else "")
    elif not rep:
        lines.append("Comparing your setup with the host's...")
    elif rep.get("error"):
        lines.append("The host's list could not be read: %s" % rep["error"])
    else:
        if rep["missing"]:
            what = "You're missing %d of the host's chapters and game mods (%s)" % (rep["missing"], _names(rep["titles"], rep["missing"]))
            lines.append(what)
            other = [t for t, kind in rep["rows"] if kind == "version"]
            if other:
                lines.append("You have another version of %s: the host's takes its place when you add the host's files" % _names(other[:5], len(other)))
            if state["files"]:
                lines.append(HERE_NOW)
                out["banner"] = "The host's files are here. When you have closed the game, add them on the page Play online."
            elif state["progress"]:
                lines.append("Getting them from the host: %s of %s" % tuple(_size(n) for n in state["progress"]))
            elif state["asked"]:
                lines.append("Asked the host for them: it packs its files, then they come. You can play on meanwhile")
            else:
                out["ask"] = state["share_on"]
                lines.append("The host lets you have them" if state["share_on"] else "The host hasn't allowed downloads. You can play the other chapters together")
                out["banner"] = what + ". Tap here to see more."
        elif not rep.get("out"):
            lines.append("You have everything the host plays with")
        if rep.get("out"):
            lines.append("The host plays with %s, which you have but not in the game: put it in under Mods before you join again" % _names(rep["out"][:5], len(rep["out"])))
    if state["msg"] and not state["asked"]:
        lines.append(state["msg"])
    out["text"] = "\n".join(_sentence(line) for line in lines if line)
    return out


def _do(room, msg):
    try:
        if msg["do"] == "fetch":
            room.fetch()
        elif msg["do"] == "share":
            room.set_share(msg.get("on") is True)
    except RuntimeError as e:
        room.msg = str(e)


def _log(text):
    print("room: %s" % text, file=sys.stderr, flush=True)


def run(ml, data, argument):
    """Beside the game until the app closes its end."""
    client = _Client(_given(argument))

    def keep(path):
        os.replace(path, os.path.join(data, HOST_FILES))
    game = dict({k: ml.ROOM_GAME[k] for k in GAME}, take_files=keep)
    room = forkroom.ForkRoom(client, game, _log)
    client.on_ctl, client.on_ctlfail = room.on_ctl, room.on_ctlfail
    client.start()
    told = None
    try:
        while not client.view()["ended"]:
            try:
                room.tick(time.monotonic())
                online = client.view()["online"]
                now = view(room.state(), online.get("state") in ("in", "listening"))
                now["text"] = "\n".join(t for t in (ending(online), now["text"]) if t)
                if now != told and client.send({"room": now}):
                    told = now
            except Exception as e:  # noqa: BLE001  (one bad tick never ends the room)
                _log("%s: %s" % (type(e).__name__, e))
            try:
                _do(room, client.asked.get(timeout=TICK))
            except queue.Empty:
                pass
        client.read_out()   # (a file whose last piece came with the end)
        room._events_run()
    finally:
        room.stop()
        client.stop()
    return {"text": ""}
