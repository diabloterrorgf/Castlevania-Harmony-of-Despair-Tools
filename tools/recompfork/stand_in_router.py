"""A stand-in for the router, to test how OpenHoD has its UDP port opened (PCP and NAT-PMP; docs/research/F7_ONLINE.md section 8). It
listens on 127.0.0.1 only and opens nothing: it answers as a router would and writes down what it was asked. Normal priority.

usage: py -3 -I tools/recompfork/stand_in_router.py [--port N] [--log FILE] [--orders FILE] [--set KEY=VALUE ...]

  A game asks it when HOD_TEST_GATEWAY=127.0.0.1:N is in its environment (a kit's setup.env; hs_net.py then allows "upnp": true).
  The game of an Android emulator asks its own gateway, 10.0.2.2, which is this PC's 127.0.0.1: run it with --port 5351, no variable.

  --port N       default 5351
  --log FILE     one JSON object a line, {"t", "ask": "pcp" | "map" | "address", "inside", "want", "lease", "result", "outside"}, and one
                 {"open": {"47661": 50001}} whenever that changes (our port: the outside one); default: the screen
  --orders FILE  a JSON object with the keys below, read again before every answer: what a kit changes while the game runs
  --set          the same keys at the start:
      ways      "pcp,natpmp" (default), "pcp", "natpmp": the one it doesn't know gets "unsupported version" from the other
      silent    true: hears everything, says nothing
      result    0 = yes; 2 = turned off on the router; 4 (NAT-PMP) and 8 (PCP) = no room
      outside   its outside address (default 203.0.113.7, an address nobody has); 100.64.0.9 = behind the provider's network
      shift     outside port = the asked one + this; asked again for the port it gave so, it gives the same one
      lease     at most so many seconds
      restarts  another number than before: it was started again (its clock at 0, nothing open)
It runs until it is stopped."""
import argparse
import ipaddress
import json
import os
import socket
import struct
import sys
import time

DEFAULTS = {"ways": "pcp,natpmp", "silent": False, "result": 0, "outside": "203.0.113.7", "shift": 0, "lease": 0, "restarts": 0}


class Router:
    def __init__(self, now=time.monotonic, write=lambda row: None):
        self.now, self.write = now, write
        self.set = dict(DEFAULTS)
        self.born = now() - 5000   # (on for a while: so a restart shows)
        self.open = {}   # {our port: (outside port, its end)}
        self.given = {}   # {our port: (the last outside port, the shift in it)}: a game asks for that one again

    def orders(self, new):
        """Take over what changed; ValueError for a key or value that means nothing."""
        for k, v in new.items():
            if k not in DEFAULTS:
                raise ValueError("no such key: %s" % k)
            if k == "outside":
                v = str(ipaddress.IPv4Address(v))
            elif k == "ways":
                if not set(v.split(",")) <= {"pcp", "natpmp"}:
                    raise ValueError("ways: %s" % v)
            elif k == "silent":
                v = v is True or str(v).lower() == "true"
            else:
                v = int(v)
            if k == "restarts" and v != self.set[k]:
                self.born, self.open = self.now(), {}
                self.tell()
            self.set[k] = v

    def tell(self):
        self.write({"open": {str(k): v[0] for k, v in sorted(self.open.items())}})

    def aged(self):
        gone = [k for k, v in self.open.items() if v[1] <= self.now()]
        for k in gone:
            del self.open[k]
        if gone:
            self.tell()

    def _map(self, ask, inside, want, lease):
        """-> (result, outside port, lease)"""
        s, result = self.set, self.set["result"]
        if not inside:   # ("all ports": OpenHoD never says that)
            self.write({"ask": ask, "inside": 0, "error": "all ports"})
            return 2, 0, 0
        lease = min(lease, s["lease"]) if s["lease"] else lease
        want = want or inside
        outside = 0 if not lease else want if self.given.get(inside) == (want, s["shift"]) else want + s["shift"]
        self.write({"ask": ask, "inside": inside, "want": want, "lease": lease, "result": result, "outside": outside})
        if result:
            return result, 0, 0
        before = {k: v[0] for k, v in self.open.items()}
        if lease:
            self.open[inside] = (outside, self.now() + lease)
            self.given[inside] = (outside, s["shift"])
        else:
            self.open.pop(inside, None)
        if before != {k: v[0] for k, v in self.open.items()}:
            self.tell()
        return 0, outside, lease

    def answer(self, q):
        """The answer to one message, None for none."""
        self.aged()
        s = self.set
        epoch, ways = max(0, int(self.now() - self.born)), s["ways"].split(",")
        if len(q) < 2 or q[1] & 0x80:
            return None
        a = None
        if q[0] == 0 and "natpmp" not in ways:
            a = struct.pack(">BBBBII12x", 2, q[1] | 0x80, 0, 1, 0, epoch)
        elif q[0] != 0 and "pcp" not in ways:
            a = struct.pack(">BBHI", 0, q[1] | 0x80, 1, epoch)
        elif q[0] == 0 and q[1] == 0:
            self.write({"ask": "address", "result": s["result"]})
            a = struct.pack(">BBHI", 0, 128, s["result"], epoch) + (b"" if s["result"] else ipaddress.IPv4Address(s["outside"]).packed)
        elif q[0] == 0 and q[1] == 1 and len(q) >= 12:
            inside, want, lease = struct.unpack(">HHI", q[4:12])
            result, outside, lease = self._map("map", inside, want, lease)
            a = struct.pack(">BBHIHHI", 0, 129, result, epoch, inside, outside, lease)
        elif q[0] == 2 and q[1] == 1 and len(q) >= 60 and q[36] == 17:
            inside, want = struct.unpack(">HH", q[40:44])
            result, outside, lease = self._map("pcp", inside, want, struct.unpack(">I", q[4:8])[0])
            a = (struct.pack(">BBBBII12x", 2, 0x81, 0, result, lease, epoch) + q[24:40] + struct.pack(">HH", inside, outside)
                 + ipaddress.IPv6Address("::ffff:" + s["outside"]).packed)
        return None if s["silent"] else a


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=5351)
    ap.add_argument("--log")
    ap.add_argument("--orders")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    args = ap.parse_args(argv)
    log = open(args.log, "a", encoding="utf-8", newline="\n") if args.log else sys.stdout

    def write(row):
        log.write(json.dumps(dict(t=round(time.time(), 3), **row)) + "\n")
        log.flush()

    r = Router(write=write)
    r.orders(dict(x.partition("=")[::2] for x in args.set))
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", args.port))
    write({"ready": s.getsockname()[1]})
    last = None
    while True:
        try:
            q, who = s.recvfrom(2048)
        except ConnectionResetError:   # (Windows: the last answer found nobody any more)
            continue
        if args.orders and os.path.exists(args.orders):
            try:
                with open(args.orders, encoding="utf-8") as f:
                    text = f.read()
                if text != last:
                    r.orders(json.loads(text))
                    last = text
            except (OSError, ValueError, AttributeError) as e:   # (half written: the next question reads it again)
                write({"error": "orders: %s" % e})
        a = r.answer(q)
        if a is not None:
            s.sendto(a, who)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
