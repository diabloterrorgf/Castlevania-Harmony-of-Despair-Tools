"""hs_run.api_step: "@local_player" / "@remote_player" handles (T-sense-fork-api-items-lobby, game API 7).

    py -3 -I tools/hodsense/test_hs_api_step.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))

import hs_run  # noqa: E402


class FakeClient:
    def __init__(self):
        self.calls = []

    def call(self, name, args):
        self.calls.append((name, dict(args)))
        if name == "ids.lookup":
            return {"aaaaaaaa-2222-4333-8444-555555555555": 0x10000 + (9 << 20)}.get(args["uuid"])
        return {"slots": [0] * 15, "guardian": None, "h": args.get("h")}


class FakeSense:
    def __init__(self, players):
        self.players, self.client = players, FakeClient()

    def batch(self, calls):
        return [self.players]

    def _client(self):
        return self.client


def main():
    fails = 0

    def check(cond, what):
        nonlocal fails
        print(("ok   " if cond else "FAIL ") + what)
        fails += 0 if cond else 1

    two = [{"h": "p:3:1", "local": True}, {"h": "p:6:1", "local": False}]
    s = FakeSense(two)
    val, ok, _ = hs_run.api_step(s, "player.loadout", {"h": "@remote_player"})
    check(ok and s.client.calls[-1] == ("player.loadout", {"h": "p:6:1"}), "@remote_player is the other PC's player")
    val, ok, _ = hs_run.api_step(s, "player.loadout", {"h": "@local_player"})
    check(ok and s.client.calls[-1][1] == {"h": "p:3:1"}, "@local_player is this PC's")
    s = FakeSense([{"h": "p:3:1", "local": True}, {"h": "p:4:1", "local": None}])
    val, ok, txt = hs_run.api_step(s, "player.loadout", {"h": "@remote_player"})
    check(not ok and "no remote player" in txt and not s.client.calls, "local unknown (null) is not taken as remote")
    s = FakeSense([{"h": "p:3:1", "local": True}])
    val, ok, txt = hs_run.api_step(s, "player.loadout", {"h": "@remote_player"})
    check(not ok and not s.client.calls, "no remote player: the step fails before any call")
    s = FakeSense(two)
    val, ok, _ = hs_run.api_step(s, "player.equip", {"h": "@local_player", "slot": 8,
                                                     "item": "@item:aaaaaaaa-2222-4333-8444-555555555555"})
    check(ok and s.client.calls[-2] == ("ids.lookup", {"kind": "item", "uuid": "aaaaaaaa-2222-4333-8444-555555555555"})
          and s.client.calls[-1] == ("player.equip", {"h": "p:3:1", "slot": 8, "item": 0x10000 + (9 << 20)}),
          "@item:UUID is this PC's number (ids.lookup)")
    n = len(s.client.calls)
    val, ok, txt = hs_run.api_step(s, "player.equip", {"h": "@local_player", "slot": 8,
                                                       "item": "@item:bbbbbbbb-2222-4333-8444-555555555555"})
    check(not ok and "isn't installed" in txt and s.client.calls[-1][0] == "ids.lookup" and len(s.client.calls) == n + 1,
          "an item not installed here: the step fails, no equip call")
    # api_events (T-recomp-fork-room-events): subscribes once per name, keeps the lines across steps
    class EvClient:
        def __init__(self):
            self.subs, self.q, self.dropped = [], [], 0

        def subscribe(self, events, filter=None):
            self.subs.append(list(events))
            return len(self.subs)

        def next_event(self, timeout=None):
            return self.q.pop(0) if self.q else None

    c = EvClient()
    val, ok, txt, st = hs_run.api_events_step(c, None, ["room_changed", "gimmick"], 0)
    check(ok and c.subs == [["room_changed", "gimmick"]] and val["room_changed"] == [] and val["gimmick"] == [],
          "api_events: a first step subscribes, nothing seen yet")
    c.q += [{"event": "room_changed", "data": {"room": 1, "from": -1}}, {"event": "gimmick", "data": {"message": "on"}},
            {"event": "room_changed", "data": {"room": 2, "from": 1}}]
    slept = []
    val, ok, txt, st = hs_run.api_events_step(c, st, ["room_changed", "boss_defeated"], 2, sleep=slept.append)
    check(ok and c.subs[-1] == ["boss_defeated"] and slept == [2] and [d["room"] for d in val["room_changed"]] == [1, 2]
          and val["boss_defeated"] == [] and "gimmick" not in val, "api_events: only new names subscribed, waits, lines kept")
    val, ok, txt, st = hs_run.api_events_step(c, st, ["gimmick"], 0)
    check(ok and len(c.subs) == 2 and val["gimmick"] == [{"message": "on"}], "api_events: an earlier step's lines stay")
    c2 = EvClient()
    val, ok, txt, st = hs_run.api_events_step(c2, st, ["gimmick"], 0)
    check(ok and c2.subs == [["gimmick"]] and val["gimmick"] == [], "api_events: a new client starts empty")
    print("test_hs_api_step: %d failed" % fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
