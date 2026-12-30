"""Kit steps on OpenHoD game API 31's player.hurt, player.stats and menu.shop (T-sense-player-hp, T-sense-stat-totals,
T-sense-shop-rows). OpenHoD runs only (setup.api_access): there is no memory route for them.

  {"player_hp": N, "player": S, "as": "hp"}   player.hurt in steps (the poison form: no flinch, never lethal, never
        below 1 HP), re-reading HP after each, until HP <= N. The game applies DEF and armour, so a hit takes less
        than asked: the step asks for the rest each time and asks more when HP does not move. N >= 1. "player": the
        slot (default: this PC's live player; player.hurt hurts no other). The var: the final HP.
  {"read": "stats", "player": S, "as": "st"}   player.stats {str, int, lck, def, atk, weapon, weapon_uuid} of player S
        (the runner's player by default; "all": {slot: stats}).
  {"read": "shop", "as": "shop"}   menu.shop: null unless the shop's page 60 (buy) or 61 (sell) is the top page.
  {"shop_buy": ITEM, "as": "buy"}   on page 60: the cursor onto ITEM's row with D/U pad presses (menu.shop's cursor),
        A (the count prompt), A (count 1), then menu.shop again: gold must drop by the price and owned rise by 1.
        ITEM: an item number, a UUID, or a name as the kits' item() reads it. The item must be on the open tab.
"""
import math
import re
import time

API = 31   # (game API of player.hurt, player.stats, menu.shop)
STEP_VERBS = {"player_hp", "shop_buy"}
READS = {"stats", "shop"}
STEP_KEYS = {"max_hits"}   # (player_hp: hurt calls at most; default MAX_HITS)
MAX_HITS = 40
STILL_MAX = 10             # (player_hp: hits in a row that leave HP where it was before the step fails)
HURT_MAX = 1e6             # (player.hurt's amount bound)
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _on_api(sn, what):
    """None when sn is an OpenHoD sense serving API 31, else why the step can't run."""
    if not hasattr(sn, "api"):
        return "%s needs an OpenHoD run with setup.api_access (game API %d): there is no memory route" % (what, API)
    try:
        sn.need(API, what)
    except Exception as e:  # noqa: BLE001  (hs_api.ApiGap: an older build)
        return str(e)
    return None


def _call(sn, name, args):
    """(answer, "", "") of one call, or (None, why, the error's name) when the game refuses it."""
    from hodlib import openhodapi as oa
    try:
        return sn._client().call(name, args), "", ""
    except oa.ApiError as e:
        return None, "%s refused: %s" % (name, e), e.error


def _hp(sn, h):
    g = sn.batch([("player.get", {"h": h, "fields": ["hp", "hp_max"]})])[0] or {}
    hp = g.get("hp")
    return float(hp) if isinstance(hp, (int, float)) and math.isfinite(hp) else None


def _local_player(sn, slot):
    """(handle, slot, "") of this PC's live player (slot S when given), or (None, None, why)."""
    import hs_api
    ps = sn.batch([("players", None)])[0] or []
    if slot is not None:
        p = next((p for p in ps if p.get("h") and hs_api.slot_of(p.get("number")) == slot), None)
        if p is None:
            return None, None, "no player %s in the stage (players: %s)" % (slot, [
                (hs_api.slot_of(q.get("number")), q.get("local")) for q in ps])
        if not p.get("local"):
            return None, None, "player %s is not this PC's own player: player.hurt hurts only that one" % slot
        return p["h"], slot, ""
    p = next((p for p in ps if p.get("h") and p.get("local")), None)
    if p is None:
        return None, None, "no live player of this PC in the stage"
    return p["h"], hs_api.slot_of(p.get("number")), ""


def player_hp(sn, target, slot=None, max_hits=MAX_HITS, sleep=None):
    """(ok, text, final hp): player.hurt in steps until the player's HP <= target (see the module doc)."""
    sleep = sleep or time.sleep
    if isinstance(target, bool) or not isinstance(target, (int, float)) or not target >= 1:
        return False, "player_hp is the HP to reach (N >= 1: player.hurt never kills here)", None
    if (why := _on_api(sn, "player_hp")):
        return False, why, None
    h, slot, why = _local_player(sn, slot)
    if h is None:
        return False, why, None
    hp0 = hp = _hp(sn, h)
    if hp is None:
        return False, "player %s: HP unreadable (player.get)" % slot, None
    if hp <= target:
        return True, "player %s: HP %g already <= %g: no hit" % (slot, hp, target), hp
    hits = still = 0
    boost = 1.0
    while hp > target:
        if hits >= max_hits:
            return False, "player %s: HP %g -> %g after %d hits, still above %g" % (slot, hp0, hp, hits, target), hp
        amount = min(HURT_MAX, max(1.0, math.ceil(hp - target)) * boost)
        got, why, err = _call(sn, "player.hurt", {"h": h, "amount": amount})
        hits += 1
        if got is None and err != "refused":   # (bad target, unavailable, failed, bad args: no use asking again)
            return False, "player %s: %s (HP %g)" % (slot, why, hp), hp
        if got is not None and isinstance(got.get("answer"), int) and got["answer"] < 0:
            why = "the game refused the hit (answer %d)" % got["answer"]
        sleep(0.05)
        now = _hp(sn, h)
        if now is None:
            now = got.get("hp") if got and isinstance(got.get("hp"), (int, float)) else None
        if now is None:
            return False, "player %s: HP unreadable after a hit" % slot, None
        if now < hp:
            still, boost = 0, 1.0
        else:
            still += 1
            if still >= STILL_MAX or amount >= HURT_MAX:
                return False, "player %s: HP stays %g over %d hits (last asked %g; %s)" % (
                    slot, now, still, amount, why or "DEF / armour take it all, or the player can't be hurt now"), now
            if got is not None and not (isinstance(got.get("answer"), int) and got["answer"] < 0):   # (a hit that did
                boost *= 2   # nothing: DEF ate it; ask more. A refusal (i-frames, answer < 0): the same again)
        hp = now
    return True, "player %s: HP %g -> %g (<= %g) in %d hit%s" % (slot, hp0, hp, target, hits, "s"[hits == 1:]), hp


def stats(sn, pl):
    """player.stats of player pl (a slot, or "all": {slot: stats}); None when unreadable."""
    if (why := _on_api(sn, "read stats")):
        import hs_api
        raise hs_api.ApiGap(why) if hasattr(sn, "api") else RuntimeError(why)
    import hs_api
    if pl == "all":
        out = {}
        for p in sn.batch([("players", None)])[0] or []:
            s = hs_api.slot_of(p.get("number"))
            if s and p.get("h"):
                v = sn.batch([("player.stats", {"h": p["h"]})])[0]
                if v is not None:
                    out[s] = v
        return out or None
    for fresh in (False, True):
        hn = sn.player_handle(pl, fresh)
        if hn is None:
            return None
        v = sn.batch([("player.stats", {"h": hn[0]})])[0]
        if v is not None:
            return v
    return None


def shop(sn):
    """menu.shop's answer (None: no shop page on top)."""
    if (why := _on_api(sn, "read shop")):
        import hs_api
        raise hs_api.ApiGap(why) if hasattr(sn, "api") else RuntimeError(why)
    return sn.batch([("menu.shop", {})])[0]


def read(sn, kind, pl):
    return stats(sn, pl) if kind == "stats" else shop(sn)


def _item_key(sn, item):
    """(match(row) -> bool, what) for ITEM: a number, a UUID or a name."""
    if isinstance(item, int) and not isinstance(item, bool):
        return (lambda r: r.get("item") == item), "item %d" % item
    s = str(item).strip()
    if UUID_RE.match(s):
        idx = sn.lookup("item", s)
        return (lambda r: str(r.get("item_uuid") or "").lower() == s.lower() or (
            idx is not None and r.get("item") == idx)), "item %s" % s
    import hs_save
    try:
        n = int(hs_save.find_item(s))
    except SystemExit as e:
        raise KeyError(str(e))
    return (lambda r: r.get("item") == n), "item %r (%d)" % (s, n)


def _wait_shop(sn, cond, timeout, sleep, now):
    end = now() + timeout
    while True:
        s = sn.batch([("menu.shop", {})])[0]
        if cond(s) or now() >= end:
            return s
        sleep(0.05)


def _row(s, match):
    return next((r for r in (s or {}).get("rows") or [] if match(r)), None)


def shop_buy(sn, item, press, sleep=None, now=None, timeout=3.0):
    """(ok, text, value): buys one ITEM on the shop's buy page through pad presses (see the module doc). press(btn)
    is the runner's paced menu press."""
    sleep, now = sleep or time.sleep, now or time.monotonic
    if (why := _on_api(sn, "shop_buy")):
        return False, why, None
    s = sn.batch([("menu.shop", {})])[0]
    if not isinstance(s, dict):
        return False, "not on a shop page (menu.shop is null: the shop's buy page 60 must be the book's top page)", None
    if s.get("mode") != "buy":
        return False, "the shop is on its %s page (%s), not buy (60)" % (s.get("mode"), s.get("type")), None
    if s.get("dialog") != "list" or s.get("filter_open"):
        return False, "the shop's list is not in front (dialog %s, filter popup %s)" % (
            s.get("dialog"), s.get("filter_open")), None
    try:
        match, what = _item_key(sn, item)
    except KeyError as e:
        return False, "item %r: %s" % (item, e), None
    r = _row(s, match)
    if r is None:
        return False, "%s is not listed on shop tab %s (items there: %s)" % (
            what, s.get("tab"), [x.get("item") for x in s.get("rows") or []][:16]), None
    price, owned0, gold0 = r.get("price"), r.get("owned"), s.get("gold")
    if not all(isinstance(x, int) for x in (price, owned0, gold0)):
        return False, "%s: price %s, owned %s, gold %s unreadable (no guest calls?)" % (what, price, owned0, gold0), None
    if r.get("buyable") is not True:
        return False, "%s is not buyable: gold %d, price %d, owned %d (the page refuses gold < price or owned >= 9)" % (
            what, gold0, price, owned0), None
    # (the cursor onto its row: D/U, each press seen by menu.shop's cursor before the next)
    want, drops = r.get("row"), 0
    for _ in range(int(s.get("count") or len(s.get("rows") or [])) + 20):
        cur = s.get("cursor")
        if not isinstance(cur, int):
            return False, "menu.shop gives no cursor (tab %s)" % s.get("tab"), None
        if cur == want:
            break
        btn = "D" if want > cur else "U"
        press(btn)
        n = _wait_shop(sn, lambda x: not isinstance(x, dict) or x.get("cursor") != cur or x.get("dialog") != "list",
                       1.5, sleep, now)
        if not isinstance(n, dict) or n.get("dialog") != "list" or n.get("tab") != s.get("tab"):
            return False, "the shop list changed while moving the cursor (%s)" % (
                n and {k: n.get(k) for k in ("type", "tab", "dialog")}), None
        if n.get("cursor") == cur:
            drops += 1
            if drops >= 3:
                return False, "3 presses of %s dropped (cursor stays on row %s, %s wanted)" % (btn, cur, want), None
        else:
            drops = 0
        s = n
    else:
        return False, "row %s not reached (cursor %s)" % (want, s.get("cursor")), None
    # (A: the count prompt; a dropped A is pressed once more: on the list A only opens the prompt)
    for _ in range(2):
        press("A")
        s = _wait_shop(sn, lambda x: isinstance(x, dict) and x.get("dialog") == "count", timeout, sleep, now)
        if isinstance(s, dict) and s.get("dialog") == "count":
            break
    else:
        return False, "A on %s's row did not open the count prompt (dialog %s)" % (
            what, (s or {}).get("dialog")), None
    press("A")   # (the count prompt starts at 1 [guess, SHOP_RE.md section 3: n 1..9]: A buys one)
    s = _wait_shop(sn, lambda x: isinstance(x, dict) and x.get("dialog") == "list" and x.get("gold") != gold0,
                   timeout, sleep, now)
    r2 = _row(s, match)
    gold1, owned1 = (s or {}).get("gold"), (r2 or {}).get("owned")
    val = {"item": r.get("item"), "item_uuid": r.get("item_uuid"), "row": want, "price": price, "gold_before": gold0,
           "gold_after": gold1, "owned_before": owned0, "owned_after": owned1}
    if not isinstance(s, dict) or s.get("dialog") != "list":
        return False, "the count prompt did not close after A (dialog %s)" % (s or {}).get("dialog"), val
    if gold1 != gold0 - price or owned1 != owned0 + 1:
        return False, "%s: gold %s -> %s (price %d), owned %s -> %s: not one bought" % (
            what, gold0, gold1, price, owned0, owned1), val
    return True, "%s bought: gold %d -> %d, owned %d -> %d" % (what, gold0, gold1, owned0, owned1), val


def step(sn, verb, a, st, press):
    """(ok, text, value) of a player_hp / shop_buy step."""
    if verb == "player_hp":
        pl = st.get("player")
        return player_hp(sn, a, pl if isinstance(pl, int) else None, int(st.get("max_hits", MAX_HITS)))
    return shop_buy(sn, a, press)


def step_errs(st, v, where, needs_api, api_access):
    """run --check errors of a player_hp / shop_buy step or a read stats / shop step."""
    if v not in STEP_VERBS and not (v == "read" and st.get("read") in READS):
        return ["%s: max_hits goes only on a player_hp step" % where] if "max_hits" in st else []
    errs = []
    what = "read %s" % st["read"] if v == "read" else v
    if not api_access:
        errs.append("%s: %s runs only on an OpenHoD run with setup.api_access (game API %d)" % (where, what, API))
    if needs_api < API:
        errs.append("%s: %s needs \"needs_api\": %d on the case (older builds skip it)" % (where, what, API))
    if "on" in st:
        errs.append("%s: %s reads this PC's game: no \"on\"" % (where, what))
    if v == "player_hp":
        n = st["player_hp"]
        if isinstance(n, bool) or not isinstance(n, (int, float)) or not n >= 1:
            errs.append("%s: player_hp is the HP to reach (N >= 1)" % where)
        if "player" in st and (isinstance(st["player"], bool) or not isinstance(st["player"], int) or st["player"] < 1):
            errs.append("%s: player_hp's player is a slot (1 up)" % where)
        mh = st.get("max_hits", MAX_HITS)
        if isinstance(mh, bool) or not isinstance(mh, int) or not 1 <= mh <= 200:
            errs.append("%s: max_hits is 1-200" % where)
        lv = (api_access.get("levels") if isinstance(api_access, dict) else None) or []
        if api_access and "control" not in lv:
            errs.append("%s: player_hp calls player.hurt, a command: setup.api_access needs \"control\" in grants and "
                        "levels" % where)
    elif "max_hits" in st:
        errs.append("%s: max_hits goes only on a player_hp step" % where)
    if v == "shop_buy":
        x = st["shop_buy"]
        if isinstance(x, bool) or not (isinstance(x, int) and x >= 0 or isinstance(x, str) and x.strip()):
            errs.append("%s: shop_buy is an item number, UUID or name" % where)
    return errs
