"""Whether room codes (online play over Cloudflare, docs/research/OPENHOD_ROOM_CODE_INTERFACE.md) can be used right now, for the Online
window and the phone app. The game asks the room server by itself; this is only so that a player hears it before the start.

look() never waits: it asks in a thread, at most once a minute. Until there is an answer nothing is said against room codes; then the
game says it."""
import threading
import time

from hodlib import roomserver

EVERY = 60.0   # (seconds)
OLD_BUILD = {"word": "too_old", "until": 0}   # (the player's OpenHoD has no room codes)
NOT_READY = {"word": "not_ready", "until": 0}   # (the server isn't online yet: the pages' own word)


class Status:
    def __init__(self, ask=roomserver.status, url=roomserver.url, now=time.monotonic):
        self.ask, self.url, self.now = ask, url, now
        self.lock = threading.Lock()
        self.last, self.at, self.busy = {"word": "", "until": 0}, None, None

    def look(self):
        """{"word": "" when they can be used, "until"}: the last answer; asks anew in the background when it is old."""
        if not self.url():
            return dict(NOT_READY)
        with self.lock:
            if (self.at is None or self.now() - self.at >= EVERY) and not (self.busy and self.busy.is_alive()):
                self.at = self.now()
                self.busy = threading.Thread(target=self._run, name="room-codes", daemon=True)
                self.busy.start()
            return dict(self.last)

    def ask_now(self):
        """The answer now, for the phone app: each look there is a run of its own, with nobody to ask again later."""
        if self.url():
            self._run()
        return self.look()

    def _run(self):
        v = self.ask()
        with self.lock:
            self.last, self.at = v, self.now()
