"""Files between the Mod Loaders in a room: the host's mod list, and (when the host allows it) the list with its
files, so players can match the host's setup or get what they are missing.

It goes over the game's control channel (forkroom.py, reliable, in order). One file goes as an
offer (size and SHA-256), then chunks; the receiver acks each chunk and the sender keeps a few unacked (a window), so
the send buffer never overflows. The receiver takes files only from the peer it is told to (the room's host),
writes them to a temporary name, checks the size and SHA-256, and only then gives them their real name. What arrives
is used through the Mod Loader's own Import list (modlist.read validates it; native code still asks first).
"""
import hashlib
import os
import shutil
import struct
import threading
import time
import uuid

KIND = 0x53   # "S": the first byte of a room-share message on the control channel
OFFER, CHUNK, ACK, ASK, NO, CANCEL = 1, 2, 3, 4, 5, 6
LIST, BUNDLE = 1, 2          # purposes: the host's list alone; the list with its files
PURPOSES = (LIST, BUNDLE)
CHUNK_SIZE = 192 * 1024      # (Steam takes reliable messages up to 512 KB)
WINDOW = 2                   # chunks in flight (about 384 KB: under Steam's default 512 KB send buffer)
SEND_RETRY = 30.0            # s a chunk Steam won't take yet (its buffer full) is tried again
ACK_WAIT = 30.0              # s without an ack: the sender gives up
IDLE = 60.0                  # s without a chunk: the receiver gives up
WANT_FOR = 600.0             # s an ask for the files stays open (the host packs them first, which can take minutes)
MAX_SIZE = {LIST: 4 << 20, BUNDLE: 8 << 30}   # (a list with files: modlist.MAX_BUNDLE)
SPARE = 50 << 20             # left free on the disk beside a file that comes

_HEAD = struct.Struct(">BB")           # kind, op
_OFFER = struct.Struct(">IBQ32s")      # transfer id, purpose, size, sha256
_CHUNK = struct.Struct(">II")          # transfer id, index
_ASK = struct.Struct(">B")             # purpose


def _msg(op, body=b""):
    return _HEAD.pack(KIND, op) + body


def no_space(short):
    return "there is not enough space for the host's files: %d MB more are needed" % ((short >> 20) + 1)


class Share:
    """send(peer, data): a reliable control-channel message. out_dir: where received files go (as <token>.hodlist).
    on_file(peer, purpose, token, path): a file arrived whole. on_ask(peer, purpose): a player asks for a file.
    on_no(peer, purpose, why): the host said no. on_full(purpose, bytes): a file isn't taken, so much more space is needed."""

    def __init__(self, send, out_dir, on_file, on_ask, on_no=None, log=None, ext=".hodlist"):
        self.send, self.out_dir, self.ext = send, out_dir, ext
        self.on_file, self.on_ask, self.on_no = on_file, on_ask, on_no or (lambda *a: None)
        self.log = log or (lambda m: None)
        self.on_full = lambda purpose, short: None
        self.no_files = lambda: False   # (true in a room where only the list may go: files are neither sent nor taken)
        self.lock = threading.Lock()
        self.accept_from = None   # the one peer files are taken from (the room's host), or None
        self.expect = {}          # purpose -> until when it is taken (besides LIST): BUNDLE only after this player
        #                           asked for it, and not forever (a long pack on the host fits in WANT_FOR)
        self.kept = {}            # purpose -> the path of the last file of it that arrived (replaced, then removed)
        self._sha = {}            # (path, size, mtime) -> sha256: a file sent again isn't read twice for its hash
        self.incoming = {}        # (peer, tid) -> {"purpose", "size", "sha", "got", "next", "file", "tmp", "at"}
        self.outgoing = {}        # (peer, tid) -> {"acked", "cond", "cancel", "purpose", "at"}
        self._closed = False

    # -- sending
    def sending(self, peer, purpose, since=float("-inf")):
        """Whether a file of that kind is on its way to them (one begun at or after `since`)."""
        with self.lock:
            return any(k[0] == peer and st["purpose"] == purpose and st["at"] >= since for k, st in self.outgoing.items())

    def stop_sending(self, peer, purpose, before):
        """End the sending of that kind of file to a player when it began before `before` (their asking for it: they have
        nothing of it then)."""
        with self.lock:
            sts = [st for k, st in self.outgoing.items() if k[0] == peer and st["purpose"] == purpose and st["at"] < before]
        for st in sts:
            with st["cond"]:
                st["cancel"] = True
                st["cond"].notify_all()

    def offer(self, peer, purpose, path):
        """Send a file to a player in a thread of its own; returns at once (False: one of that kind is on its way
        to them already, or files don't go in this room)."""
        if purpose != LIST and self.no_files():
            return False
        tid = int.from_bytes(os.urandom(4), "big")
        st = {"acked": -1, "cond": threading.Condition(), "cancel": False, "purpose": purpose,
              "at": float("inf")}   # (when the offer went out; not yet: it comes after anything they asked so far)
        with self.lock:
            if any(k[0] == peer and v["purpose"] == purpose for k, v in self.outgoing.items()):
                return False
            self.outgoing[(peer, tid)] = st
        threading.Thread(target=self._send_file, args=(peer, tid, purpose, path, st), name="room-share-send",
                         daemon=True).start()
        return tid

    def _put(self, peer, msg, st):
        """Send, trying again while Steam's buffer is full; False when it never took it."""
        t0 = time.monotonic()
        while not self.send(peer, msg):
            if st["cancel"] or self._closed or time.monotonic() - t0 > SEND_RETRY:
                return False
            time.sleep(0.05)
        return True

    def _hash(self, path):
        stt = os.stat(path)
        key = (path, stt.st_size, stt.st_mtime_ns)
        sha = self._sha.get(key)
        if sha is None:
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
            sha = h.digest()
            self._sha = {key: sha}   # (one kept: the file sent last)
        return stt.st_size, sha

    def _send_file(self, peer, tid, purpose, path, st):
        try:
            size, sha = self._hash(path)
            st["at"] = time.monotonic()
            if not self._put(peer, _msg(OFFER, _OFFER.pack(tid, purpose, size, sha)), st):
                raise TimeoutError("Steam didn't take the file")
            n = (size + CHUNK_SIZE - 1) // CHUNK_SIZE
            with open(path, "rb") as f:
                for i in range(n):
                    with st["cond"]:
                        t0 = time.monotonic()
                        while i - st["acked"] > WINDOW and not st["cancel"] and not self._closed:
                            left = ACK_WAIT - (time.monotonic() - t0)
                            if left <= 0:
                                raise TimeoutError("no answer from the other player")
                            st["cond"].wait(min(left, 1.0))
                        if st["cancel"] or self._closed:
                            return
                    if not self._put(peer, _msg(CHUNK, _CHUNK.pack(tid, i) + f.read(CHUNK_SIZE)), st):
                        raise TimeoutError("Steam didn't take the file")
            with st["cond"]:   # (the last acks: then it is done)
                t0 = time.monotonic()
                while st["acked"] < n - 1 and not st["cancel"] and not self._closed:
                    if time.monotonic() - t0 > ACK_WAIT:
                        raise TimeoutError("no answer from the other player")
                    st["cond"].wait(1.0)
        except (OSError, TimeoutError) as e:
            self.log("room share: sending stopped: %s" % e)
            try:
                self.send(peer, _msg(CANCEL, struct.pack(">I", tid)))
            except Exception:  # noqa: BLE001
                pass
        finally:
            with self.lock:
                self.outgoing.pop((peer, tid), None)

    def want(self, purpose):
        with self.lock:
            self.expect[purpose] = time.monotonic() + WANT_FOR

    def unwant(self, purpose):
        with self.lock:
            self.expect.pop(purpose, None)

    def expecting(self, purpose):
        with self.lock:
            return self._expecting(purpose)

    def _expecting(self, purpose):
        return self.expect.get(purpose, 0.0) > time.monotonic()

    def set_source(self, peer):
        """The peer files are taken from (the room's host). A new one: nothing asked of the old one counts."""
        with self.lock:
            if peer != self.accept_from:
                self.expect = {}
                for k in [k for k in self.incoming if k[0] != peer]:
                    self._close_in(k)
            self.accept_from = peer

    def ask(self, peer, purpose):
        self.send(peer, _msg(ASK, _ASK.pack(purpose)))

    def refuse(self, peer, purpose, why):
        self.send(peer, _msg(NO, _ASK.pack(purpose) + why.encode("utf-8")[:300]))

    # -- receiving
    def handle(self, peer, data):
        """A room-share message from a player in the room (any thread). Never raises on bad input."""
        if len(data) < _HEAD.size or data[0] != KIND:
            return
        op, body = data[1], data[_HEAD.size:]
        try:
            if op == ACK and len(body) == _CHUNK.size:
                tid, i = _CHUNK.unpack(body)
                with self.lock:
                    st = self.outgoing.get((peer, tid))
                if st:
                    with st["cond"]:
                        st["acked"] = max(st["acked"], i)
                        st["cond"].notify_all()
            elif op == ASK and len(body) == _ASK.size and body[0] in PURPOSES:
                self.on_ask(peer, body[0])
            elif op == NO and len(body) >= _ASK.size and body[0] in PURPOSES:
                self.on_no(peer, body[0], " ".join(body[1:301].decode("utf-8", "replace").split()))
            elif op == CANCEL and len(body) == 4:
                tid = struct.unpack(">I", body)[0]
                self._drop(peer, tid)
                with self.lock:
                    st = self.outgoing.get((peer, tid))
                if st:
                    with st["cond"]:
                        st["cancel"] = True
                        st["cond"].notify_all()
            elif op == OFFER and len(body) == _OFFER.size:
                self._offered(peer, *_OFFER.unpack(body))
            elif op == CHUNK and len(body) >= _CHUNK.size:
                tid, i = _CHUNK.unpack_from(body)
                self._chunk(peer, tid, i, body[_CHUNK.size:])
        except (OSError, struct.error) as e:
            self.log("room share: %s" % e)

    def _offered(self, peer, tid, purpose, size, sha):
        short = 0
        if purpose != LIST and self.no_files():
            return
        with self.lock:
            if peer != self.accept_from or purpose not in PURPOSES or size > MAX_SIZE[purpose] or \
                    (purpose != LIST and not self._expecting(purpose)):   # (files only when this player asked)
                return
            for k in [k for k, v in self.incoming.items() if k[0] == peer and v["purpose"] == purpose]:
                self._close_in(k)   # (a newer offer of the same thing replaces an unfinished one)
            os.makedirs(self.out_dir, exist_ok=True)
            if purpose != LIST:   # (the list alone is small)
                short = size + SPARE - shutil.disk_usage(self.out_dir).free
            if short > 0:
                self.expect.pop(purpose, None)   # (the player can ask again)
            else:
                tok = uuid.uuid4().hex[:16]
                tmp = os.path.join(self.out_dir, tok + ".part")
                self.incoming[(peer, tid)] = {"purpose": purpose, "size": size, "sha": sha, "got": 0, "next": 0,
                                              "file": open(tmp, "wb"), "tmp": tmp, "token": tok, "h": hashlib.sha256(),
                                              "at": time.monotonic()}
        if short > 0:
            self.log("room share: no space for the file: %d MB more are needed" % ((short >> 20) + 1))
            self.send(peer, _msg(CANCEL, struct.pack(">I", tid)))
            self.on_full(purpose, short)
            return
        if size == 0:
            self._chunk(peer, tid, 0, b"")

    def _chunk(self, peer, tid, i, data):
        done = None
        with self.lock:
            st = self.incoming.get((peer, tid))
            if st is None:
                return
            if i != st["next"] or st["got"] + len(data) > st["size"]:   # (out of order or too much: not this file)
                self._close_in((peer, tid))
                return
            st["file"].write(data)
            st["h"].update(data)
            st["got"] += len(data)
            st["next"] += 1
            st["at"] = time.monotonic()
            if st["got"] == st["size"]:
                st["file"].close()
                del self.incoming[(peer, tid)]
                if st["h"].digest() != st["sha"]:
                    self._remove(st["tmp"])
                    self.log("room share: a file arrived damaged (its SHA-256 doesn't match)")
                    st = None
                else:
                    final = os.path.join(self.out_dir, st["token"] + self.ext)
                    os.replace(st["tmp"], final)
                    done = (st["purpose"], st["token"], final)
                    self.expect.pop(st["purpose"], None)
                    old = self.kept.get(st["purpose"])
                    self.kept[st["purpose"]] = final
                    if old and old != final:   # (one file of each kind is kept: the newest)
                        self._remove(old)
        if data or i == 0:
            self.send(peer, _msg(ACK, _CHUNK.pack(tid, i)))
        if done:
            self.on_file(peer, *done)

    def progress(self, purpose):
        """(bytes so far, size) of the file of that purpose on its way here, or None."""
        with self.lock:
            for st in self.incoming.values():
                if st["purpose"] == purpose:
                    return st["got"], st["size"]
        return None

    def tick(self):
        """Give up on files that stopped arriving."""
        now = time.monotonic()
        with self.lock:
            for k in [k for k, v in self.incoming.items() if now - v["at"] > IDLE]:
                self.log("room share: a file stopped arriving")
                self._close_in(k)

    def _drop(self, peer, tid):
        with self.lock:
            if (peer, tid) in self.incoming:
                self._close_in((peer, tid))

    def _close_in(self, k):
        st = self.incoming.pop(k, None)
        if st:
            self.expect.pop(st["purpose"], None)   # (it stopped: the player can ask again)
            try:
                st["file"].close()
            except OSError:
                pass
            self._remove(st["tmp"])

    @staticmethod
    def _remove(path):
        try:
            os.remove(path)
        except OSError:
            pass

    def stop(self, purpose):
        """Stop every transfer of that kind, both ways (the game is starting: big files never compete with it)."""
        with self.lock:
            self.expect.pop(purpose, None)
            for k in [k for k, v in self.incoming.items() if v["purpose"] == purpose]:
                self._close_in(k)
            outs = [(k, st) for k, st in self.outgoing.items() if st["purpose"] == purpose]
        for (peer, tid), st in outs:
            with st["cond"]:
                st["cancel"] = True
                st["cond"].notify_all()
            try:
                self.send(peer, _msg(CANCEL, struct.pack(">I", tid)))
            except Exception:  # noqa: BLE001
                pass

    def close(self):
        """Leaving the room: stop sending, drop what was arriving and the files that came (Import list keeps its own
        copy of what it adds)."""
        self._closed = True
        with self.lock:
            for k in list(self.incoming):
                self._close_in(k)
            for path in self.kept.values():
                self._remove(path)
            self.kept, self.expect = {}, {}
            outs = list(self.outgoing.values())
        for st in outs:
            with st["cond"]:
                st["cancel"] = True
                st["cond"].notify_all()
