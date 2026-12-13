// features.h: the game features the hub (hub.h) can run, and their hooks (builds with -DHOD_FEATURE_HUB=1: every
// release from 0.5.0). Each feature's hooks: guest address, the host function's size and FNV-1a 64 for Wrexxial v0.6.0
// (read from its exe and map: work/proxy_spike/static/phase0c.py prints them for the functions the CVHDmods ports hook),
// chain order and handler. Only features named in HOD_FEATURES run, and the proxy's implied collision-guard
// (hodproxy.cpp). The ports (Shield Rod, Familiars, ...) come in after each one's design review (CVHDmods plan: the
// proxy only where data, .hodmod patches or the game's own functions can't do it).
#pragma once

#include "hubcore.h"   // (handlers features share: the collision lock, the request guard; the SEH guest helpers)
#include "musicstate.h"   // (hod.music: the game's music manager states)
// K7 (the compiled ports' retirements, each after its side-by-side game check; PROXY_GENERIC_AUDIT C1-C4): Glyphs,
// Shield Rod and Familiars are retired (C1-C3, 2026-12-01: their built-in mods are behaviour mods now). Nathan's port
// (nathan.h, nathan-dss) and the legacy card-icon feature (cardicon.h's card-icon.txt, his last user) are left out by
// -DHOD_RETIRED_NATHAN: the release proxy (build.cmd) from the release after 0.5.5, whose nathan.hodmod is the
// host-only Nathan in Lua (user, 2026-12-01: no compiled Dana mods, nothing mod-specific in the proxy; checked by
// work/behaviour_dev/check_release_proxy.ps1 and tools/hodlib/proxyrelease.py). Dev builds keep them for now.
#include "gamecore.h"   // (the engine's own includes: never through a port, which K7 deletes)
#include "behaviour/bh_gamefacts.h"
#include "behaviour/bh_art.h"
#include "behaviour/bh_screenfit.h"   // (the owner draw's fitted sprites: space "screen" and snap)
#include "behaviour/bh_soundfind.h"   // (hod.sound_bank in a mod's package, hod.sound's cue check)
#ifndef HOD_RETIRED_NATHAN
#include "nathan.h"   // (nathan-dss: the Nathan port)
#endif
#include "cardicon.h"   // (menu-icons / card-icon: the Enchanted row's icon per character: the engine kind menu_icons)
#include "hiddenwarp.h"   // (gimmick-tags: warpMirror options by tag: the engine kind gimmick_tags)
#ifdef HOD_FEATURE_BEHAVIOUR
#include "roster.h"   // (roster: more host characters than seats, swapped in on Character Select: CHARACTER_ROSTER_DESIGN.md)
#include "chapters.h"   // (chapters: records of chapters 33-99 in single player: DLC_99_AND_HODPATCH.md §11)
#endif
#if HOD_ROSTER_PROBE
#include "roster_probe.h"   // (the roster's RE probe: dev builds only)
#endif
#if HOD_SAVE_LOG
#include "savelog.h"   // (log-only save hooks, MOD_SAVE_DATA_DESIGN §8b.9: dev builds only, never shipped)
#endif
#include "bossrules.h"   // (boss-rules: Target tags and required enemies by placement: the engine kind boss_rules)
#include "enemypaths.h"  // (enemy-paths: patrol paths for placed stock enemies while idle: the engine kind enemy_paths)
#include "behaviour/bh_boxes.h"   // (Familiars G3/G11: the enemy hurt-box table, filled at 823C4C40)
#include "dlcreuse.h"   // (dlc-module-reuse: one official DLC enemy module across drives, dlcmod below)
#include <cstdarg>

namespace features {

// hubtest: a no-op feature to try the hub in game. The player update passes through unchanged; the first call and
// every 3600th are logged, with the feature's data folder (HOD_FEATURE_DATA\hubtest) and whether hubtest.txt is there.
static volatile LONG g_hubtest_calls;
static void hubtest_player_update(const hub::Next& next, void* c, uint8_t* b) {
  LONG n = InterlockedIncrement(&g_hubtest_calls);
  if (n == 1) {
    std::wstring d = hub::data_path("hubtest");
    WIN32_FILE_ATTRIBUTE_DATA a;
    bool have = !d.empty() && GetFileAttributesExW((d + L"\\hubtest.txt").c_str(), GetFileExInfoStandard, &a);
    logf("hubtest: player update #1 passed through the hub (data folder %s; hubtest.txt %s)",
         d.empty() ? "not given" : "given", have ? "found" : "not found");
  } else if (n % 3600 == 0) {
    logf("hubtest: player update #%ld passed through the hub", (long)n);
  }
  next(c, b);
}

// hubtestcell: the same on the cell read sub_823C31D8, one of the functions Extended collision runs: without it the
// chain ends in a trampoline of the game's function, with it (a collision_shapes kind file) in the collision port
static volatile LONG g_hubtestcell_calls;
static void hubtestcell_cell_read(const hub::Next& next, void* c, uint8_t* b) {
  LONG n = InterlockedIncrement(&g_hubtestcell_calls);
  if (n == 1 || n == 100000) logf("hubtestcell: cell read #%ld passed through the hub", (long)n);
  next(c, b);
}

// a thunk for hubtest (made at boot, never called by the game: it checks the runtime's AllocateThunk path)
static void hubtest_thunk(void*, uint8_t*) {}

#ifdef HOD_THREAD_CENSUS
// Thread census (dev builds with -DHOD_THREAD_CENSUS=1 only; behaviour-API research, 2026-11-25): a pass-through on
// each listed game function, outermost (order 1), that logs every distinct thread calling it (up to 4 per function),
// next to the thread the hub booted on (the module registration's). Feature id "census" in HOD_FEATURES.
namespace census {
static volatile DWORD g_boot_thread;
static bool when_boot() {
  g_boot_thread = GetCurrentThreadId();
  return true;
}
template <uint32_t G>
static void at(const hub::Next& next, void* ctx, uint8_t* b) {
  static volatile LONG seen[4], n, calls;
  InterlockedIncrement(&calls);
  const LONG t = (LONG)GetCurrentThreadId();
  bool known = false;
  for (LONG i = 0; i < n && i < 4; i++) known = known || seen[i] == t;
  if (!known) {
    const LONG i = InterlockedIncrement(&n) - 1;
    if (i < 4) {
      seen[i] = t;
      logf("census: sub_%08X on thread %ld (%s; call %ld; distinct thread #%ld)", (unsigned)G, (long)t,
           (DWORD)t == g_boot_thread ? "the boot/registration thread" : "not the boot thread", (long)calls, (long)i + 1);
    }
  }
  next(ctx, b);
}
}  // namespace census
#endif

#ifdef HOD_NETPROBE
// Net probe (dev builds with -DHOD_NETPROBE=1 only, never shipped; C-online-remote-mirror-rate, charhost/
// REMOTE_COPY_RE.md): feature id "netprobe" in HOD_FEATURES. On every machine of an online stage:
// - send: after this machine's player's update (8244FFF8, +2352 == 1), one spawn-event record a frame through the
//   game's own 8244CA98 (kind 11 / sub 1, so no spawn): r4 = the sequence number (u16), r7 0xA5, r8 0x5A, r9 0x0001,
//   r10 0x7FFF (no mod's tag: mods use r9 >= 0x8000, the state record r10 0), f1 = the send frame. 8244CA98 queues it
//   only in a net game. Log: "NETPROBE send <seq> <frame>".
// - receive: 824638F8 (the net thread queues a remote player's packet; r3 the player, r4 the packet) before the game:
//   a PASH packet ("PASH", count = byte 4 & 31, 20-byte records from +20, big-endian) is scanned for probe records.
//   Log per record: "NETPROBE recv <seq> <frame> <depth>": frame = this machine's frame counter then, depth = the
//   packets already waiting for that player (+2764..+2768; 10 or more: the game drops the whole packet).
// The frame counter counts this machine's player's updates (one a frame). Logs through logf (the proxy log).
namespace netprobe {
static volatile LONG g_frame, g_seq;
static void send(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3);
  next(c, b);
  if (!p || !gc::local(b, p)) return;   // (this machine's player only)
  LONG f = InterlockedIncrement(&g_frame);   // (counted offline too: the receive side's clock)
  uint64_t net = 0;   // (8243F6D0: a net game, the same test 8244CA98 queues on; no record and no log offline)
  if (!hub::call(c, b, 0x8243F6D0, nullptr, 0, &net) || !(net & 0xFF)) return;
  LONG s = InterlockedIncrement(&g_seq) & 0xFFFF;
  uint64_t args[8] = {p, (uint64_t)s, 11, 1, 0xA5, 0x5A, 0x0001, 0x7FFF};
  double f1 = (double)f;
  if (hub::call(c, b, 0x8244CA98, args, 8, nullptr, &f1)) logf("NETPROBE send %ld %ld", (long)s, (long)f);
}
static void recv(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3), pk = (uint32_t)reg(c, 4);
  if (p && pk && hubcore::block_ok(b, p + 2764, 8) && hubcore::block_ok(b, pk, 20) && gc::rd(b, pk) == 0x50415348u) {
    uint32_t q0 = gc::rd(b, p + 2764), q1 = gc::rd(b, p + 2768);
    long depth = q1 >= q0 ? (long)((q1 - q0) / 4) : -1;
    uint32_t n = hubcore::rd8(b, pk + 4) & 31;
    if (n && hubcore::block_ok(b, pk + 20, 20 * n)) {
      for (uint32_t k = 0; k < n; k++) {
        uint32_t r = pk + 20 + 20 * k;
        if (hubcore::rd8(b, r + 6) != 11 || hubcore::rd8(b, r + 7) != 1 || hubcore::rd8(b, r + 8) != 0xA5 ||
            hubcore::rd8(b, r + 9) != 0x5A || hubcore::rd16(b, r + 2) != 0x0001 || hubcore::rd16(b, r + 4) != 0x7FFF)
          continue;
        logf("NETPROBE recv %u %ld %ld", (unsigned)hubcore::rd16(b, r), (long)g_frame, depth);
      }
    }
  }
  next(c, b);
}
}  // namespace netprobe
#endif

#ifdef HOD_HIT_CENSUS
// Hit-flags census (dev builds with -DHOD_HIT_CENSUS=1 only, never shipped: WASM_LOADTIME_COMPILE.md 15.2, the census
// hit_filter waits on). At 823C4EC8 (r3 the querying request = the attacker, r4 a listed entry = the target, r5 the
// mode), inside the request guard (order 11), each distinct tuple (both flags words +4, the mode, the game's answer,
// and for both sides the owner (+20) and source (+16) objects' vtable and +8 word, through the handle table) goes into
// a fixed lock-free table: no lock, no allocation, no log inside the collision lock. The player update (order 1,
// outside the lock) logs the new tuples every 2 s ("hitcensus: ..."). Feature id "hitcensus", implied in this build.
namespace hitcensus {
struct Rec {
  uint32_t w[12];   // qflags, eflags, mode, hit, qown vt, qown +8, qsrc vt, qsrc +8, eown vt, eown +8, esrc vt, esrc +8
};
constexpr int kSlots = 1024;
static Rec g_rec[kSlots];
static volatile LONG g_state[kSlots];   // 0 empty, 1 being written, 2 ready
static volatile LONG g_count[kSlots];
static volatile LONG g_logged[kSlots];
static volatile LONG g_full, g_calls;
// a handle's object: its vtable (+0) and +8 word; 0/0 for a zero handle, FFFFFFFF/handle for one the table doesn't hold
static void side(uint8_t* b, uint32_t handle, uint32_t* vt, uint32_t* w8) {
  *vt = 0, *w8 = 0;
  if (!handle) return;
  uint32_t o = gc::entity_of(b, handle);
  if (!o) {
    *vt = 0xFFFFFFFFu, *w8 = handle;
    return;
  }
  *vt = hubcore::rd(b, o), *w8 = hubcore::rd(b, o + 8);
}
static void at(const hub::Next& next, void* ctx, uint8_t* b) {
  const uint32_t q = (uint32_t)reg(ctx, 3), e = (uint32_t)reg(ctx, 4), mode = (uint32_t)reg(ctx, 5);
  Rec r{};
  const bool ok = hubcore::guest_object(q) && hubcore::guest_object(e) && hubcore::block_ok(b, q, 24) &&
                  hubcore::block_ok(b, e, 24);
  if (ok) {
    r.w[0] = hubcore::rd(b, q + 4), r.w[1] = hubcore::rd(b, e + 4), r.w[2] = mode;
    side(b, hubcore::rd(b, q + 20), &r.w[4], &r.w[5]);
    side(b, hubcore::rd(b, q + 16), &r.w[6], &r.w[7]);
    side(b, hubcore::rd(b, e + 20), &r.w[8], &r.w[9]);
    side(b, hubcore::rd(b, e + 16), &r.w[10], &r.w[11]);
  }
  next(ctx, b);
  if (!ok) return;
  InterlockedIncrement(&g_calls);
  r.w[3] = (uint32_t)reg(ctx, 3) ? 1u : 0u;
  uint32_t h = 2166136261u;
  for (uint32_t v : r.w) h = (h ^ v) * 16777619u;
  for (int k = 0; k < kSlots; k++) {
    const int i = (int)((h + (uint32_t)k) & (kSlots - 1));
    LONG s = g_state[i];
    if (s == 0 && InterlockedCompareExchange(&g_state[i], 1, 0) == 0) {
      g_rec[i] = r;
      InterlockedIncrement(&g_count[i]);
      InterlockedExchange(&g_state[i], 2);
      return;
    }
    s = g_state[i];
    if (s == 2 && !memcmp(&g_rec[i], &r, sizeof r)) {
      InterlockedIncrement(&g_count[i]);
      return;
    }
    // (1: another thread is writing this slot; a tuple equal to it may land twice: the log reader dedups)
  }
  InterlockedIncrement(&g_full);
}
// the player update (order 1): every 2 s, the tuples not logged yet, and the totals
static void tick(const hub::Next& next, void* ctx, uint8_t* b) {
  static volatile LONGLONG last;
  const LONGLONG now = (LONGLONG)GetTickCount64();
  const LONGLONG was = last;
  if (now - was >= 2000 && InterlockedCompareExchange64(&last, now, was) == was) {
    int fresh = 0, total = 0;
    for (int i = 0; i < kSlots; i++) {
      if (g_state[i] != 2) continue;
      total++;
      if (InterlockedCompareExchange(&g_logged[i], 1, 0) != 0) continue;
      const uint32_t* w = g_rec[i].w;
      fresh++;
      logf("hitcensus: q %08X e %08X mode %02X hit %u | q owner vt %08X +8 %08X src vt %08X +8 %08X | e owner vt %08X "
           "+8 %08X src vt %08X +8 %08X | first count %ld",
           w[0], w[1], w[2], w[3], w[4], w[5], w[6], w[7], w[8], w[9], w[10], w[11], (long)g_count[i]);
    }
    if (fresh) logf("hitcensus: %d new, %d distinct, %ld calls, %ld not recorded (table full)", fresh, total,
                    (long)g_calls, (long)g_full);
  }
  next(ctx, b);
}
static bool when_boot() {
  logf("hitcensus: on (dev build; tuples logged every 2 s from the player update)");
  return true;
}
}  // namespace hitcensus
#endif

#ifdef HOD_FEATURE_BEHAVIOUR
// Online: this machine's player's equipment and ability block, sent again after a script changed it mid-stage
// (B-online-midstage-abilities). The game's own sender 8245F528(player) builds message type 2 (the 15 equipment words,
// then 50 bytes from the status object's ability part, status vt+0x150: the 44 ability values as signed bytes, grants
// included) and sends it to every remote player (82441518, dest -1); the game itself calls it only at the start
// countdown (8247BE48) and when the menu book closes (82417208, gated by the net test 8243F6D0), so a mid-stage grant,
// hod.modify_item or hod.equip reached the others only at the next stage. Each receiver queues it and the stage task
// (82479998) applies it to its copy (8245F690: the equip setter per slot, an unchanged item a no-op; the block into the
// status object; 8245B008), as at the countdown. A change marks the player; behaviour_net_resend_flush sends at the
// player's update, at most once a second per player and not in a stage's first 2 s (the last change always goes,
// on a later frame), and only in a net game.
// [side effect, read in 8245B008: each receipt also scales the copy's own regen fields +0..+12 (x0.2, x0.33) again,
//  as the countdown's send already does once; a copy's HP and MP come from its owner's snapshots]
struct BehaviourNetResend {
  std::atomic<uint32_t> owner{0};   // (the player; 0 a free slot)
  std::atomic<uint32_t> gen{0};     // (the stage it belongs to: another stage's slot is free)
  std::atomic<bool> marked{false};  // (a change waits to be sent)
  std::atomic<uint64_t> last{0};    // (GetTickCount64 of this player's last send)
};
static BehaviourNetResend g_bh_net_resend[8];   // (one per local player: a mark never overwrites another's)
static std::atomic<uint32_t> g_bh_net_stage_gen{0};   // (the stage the first flush saw, and when: no resend in a
static std::atomic<uint64_t> g_bh_net_stage_t{0};     //  stage's first 2 s, while the countdown's own send lands)
static BehaviourNetResend* behaviour_net_resend_slot(uint32_t p, bool make) {
  uint32_t gen = bh::g_stage_gen.load();
  for (auto& x : g_bh_net_resend)
    if (x.owner.load() == p && x.gen.load() == gen) return &x;
  if (!make) return nullptr;
  for (auto& x : g_bh_net_resend) {
    uint32_t v = x.owner.load();
    if ((!v || x.gen.load() != gen) && x.owner.compare_exchange_strong(v, p)) {
      x.gen.store(gen), x.last.store(0), x.marked.store(false);
      return &x;
    }
  }
  return nullptr;   // (more than 8 local players: none here)
}
static void behaviour_net_resend_mark(uint8_t* b, uint32_t p) {
  if (!p || !hubcore::block_ok(b, p, 0x9CC) || !gc::is_player(b, p) || !gc::local(b, p)) return;
  if (BehaviourNetResend* x = behaviour_net_resend_slot(p, true)) x->marked.store(true);
}
static void behaviour_net_resend_flush(void* c, uint8_t* b, uint32_t p) {
  uint64_t now = GetTickCount64();
  uint32_t gen = bh::g_stage_gen.load(), seen = g_bh_net_stage_gen.load();
  if (seen != gen && g_bh_net_stage_gen.compare_exchange_strong(seen, gen)) g_bh_net_stage_t.store(now);
  BehaviourNetResend* x = p ? behaviour_net_resend_slot(p, false) : nullptr;
  if (!x || !x->marked.load(std::memory_order_relaxed)) return;
  if (now - g_bh_net_stage_t.load() < 2000 || now - x->last.load() < 1000) return;   // (a later frame sends it)
  x->marked.store(false);
  if (!hubcore::block_ok(b, p, 0x9CC) || !gc::is_player(b, p) || !gc::local(b, p) || !gc::rd(b, p + 0x9C8)) return;
  uint64_t net = 0;
  if (!hub::call(c, b, 0x8243F6D0, nullptr, 0, &net) || !(net & 0xFF)) return;   // (offline: nothing to send)
  x->last.store(now);
  uint64_t a[1] = {p};
  if (hub::call(c, b, 0x8245F528, a, 1)) {
    static std::atomic<uint64_t> s_log{0};
    uint64_t l = s_log.load();
    if (now - l >= 10000 && s_log.compare_exchange_strong(l, now))
      logf("behaviour: online: player %d's equipment and abilities sent again (type 2)",
           (int)gc::number(b, p));
  }
}
// The behaviour engine's game bridge (behaviour/bh_game.h): its fixed list of game functions (hub::call, with a copy of
// the scope's context) and player fields (glyphs.h's SEH reads). Set before any hook can run (a static constructor:
// two pointer stores, nothing else at DLL load).
// hod.equip (DSS G2, Card Swap's write): what the equip menu's commit 823EBCC8 does with p's own seat. Item 0 is the
// slot's default item (822248A8(character, slot): the menu's "remove", set unchecked as the menu does); any other item
// first passes 8245A000(character, item, slot) (owned in
// the save, the slot takes that item type, the character may use it: 823C98B0); then the setter 8245A400(equipment, item,
// slot) (the slot word, the skill preload, this machine's save-model loadout through 82224948, 8245ABE8's refresh; the
// stage-start loadout 82459E30 pairs the same two calls). character: the id the setter itself reads (player +0x924's
// vtable entry 144, bh PF_CHARACTER). r3: 1 equipped, 0 refused. This machine's player only (the setter writes this
// machine's save model).
static bool behaviour_equip(void* c, uint8_t* b, uint32_t p, uint32_t character, uint32_t slot, uint32_t item,
                            uint64_t* r3) {
  if (r3) *r3 = 0;
  if (!p || !gc::is_player(b, p) || !gc::local(b, p) || character < 1 || character > 15 || slot > 14 || item > 0x208A)
    return false;
  uint32_t eq = gc::rd(b, p + 0x9C8);
  if (!eq) return false;
  uint64_t got = 0;
  bool removing = !item;
  if (removing) {   // (the menu's remove: the default (172 for slots 0-1, else 0), set without the check, as the menu)
    uint64_t a[2] = {character, slot};
    if (!hub::call(c, b, 0x822248A8, a, 2, &got)) return false;
    item = (uint32_t)got;
    if (item > 0x208A) return false;
  } else {
    uint64_t q[3] = {character, item, slot};
    if (!hub::call(c, b, 0x8245A000, q, 3, &got)) return false;
    if (!(got & 0xFF)) return true;   // (refused: r3 0)
  }
  if (slot == 14) {   // (B-proxy-equip-consumable-no-count: the menu's commit writes the save's per-character slot-14
                      //  count byte, min(the item's count, 255), before the setter; the setter only copies that byte
                      //  into equipment +76 for a consumable, which the item button needs non-zero. 0 on a remove)
    uint32_t save = gc::save(b);
    if (!save) return false;
    uint8_t n = removing ? 0 : (uint8_t)(gc::get(b, gc::F::save_inventory, save, item) >> 4);
    gc::set(b, gc::F::save_slot14_count, save, character - 1, n);
  }
  uint64_t s[3] = {eq, item, slot};
  got = 0;
  if (!hub::call(c, b, 0x8245A400, s, 3, &got)) return false;
  if (r3) *r3 = got & 0xFF;
  behaviour_net_resend_mark(b, p);   // (online: the others' copy of p gets the new slot now, not next stage)
  return true;
}
// The martial-art launcher (bh::GF_MARTIAL; work/api_plans_1206/MARTIAL_LAUNCHER_PLAN.md; spec "v0.39: the martial-art
// launcher"). The game's own command path, read in the recompiled code: the think 82446AD8 builds the input
// (824495E8), asks ctrl entry 265 (ctrl+528 bit 1) and runs the matcher 82449A40. The matcher asks entry 267 for the
// command index, entry 268 (the martial query) for its type and art, and for type 10 takes the cost from the base
// martialartsset row (8246E8E8(art) -> row + 4, the u16 at +34; 0 without a row). Then it calls ctrl entry 89 (vtable
// +356: r4 command, r5 art, r6 -1, r7 0, r9, f1 cost), which, unless ctrl+356 is already set, stores the request:
// ctrl+352 = 1, ctrl+356 = (ctrl+336)[command] (the command's state), +364 art, +376 cost. The neutral states' starter
// later checks local, can-act, MP >= cost, then sets the state and pays the cost. Entry 267 also drops a command when
// the function pointer ctrl+836 (r3 12 = item kind martial, r4 art) answers 0 (the art not usable [unchecked: owned]).
// ctrl is the player object's +0x924 (the matcher's +2340).
constexpr uint32_t kBhMartialRow = 0x8246E8E8;   // (the base martialartsset row getter)
static bool behaviour_martial_host(uint8_t* b, uint32_t ctrl, int32_t cmd, int32_t* ty, int32_t* art);   // (charhost.h)
static bool behaviour_martial_slot(uint8_t* b, uint32_t ctrl, int32_t cmd);   // (charhost.h)
// The command of p's character that answers art (the martial query's answer: a host seat's `commands`, else the stock
// query's ctrl+344 type and (ctrl+348)[i] art), its cost and whether it may go now. 0 or more: the command index (cost
// in *cost); -1 the character asks no commands (ctrl+528 bit 1 off) or isn't readable; -2 no type-10 command answers
// art; -3 the art isn't usable (ctrl+836); -4 a request is pending (ctrl+356 set); -5 no call could be made.
static int behaviour_martial_find(void* c, uint8_t* b, uint32_t p, int32_t art, uint32_t* ctrl_out, double* cost) {
  uint32_t ctrl = p && gc::is_player(b, p) ? gc::get(b, gc::F::player_ctrl, p) : 0, vt = ctrl ? gc::rd(b, ctrl) : 0;
  if (!vt || !(gc::rd(b, ctrl + 528) & 1)) return -1;
  uint32_t count = gc::rd(b, ctrl + 340), table = gc::rd(b, ctrl + 348);
  int32_t stock_ty = (int32_t)gc::rd(b, ctrl + 344), cmd = -1;
  if (count > 64) count = 64;   // (the host data's command range: 0-63)
  for (uint32_t i = 0; i < count && cmd < 0; i++) {
    int32_t ty = 0, a = -1;
    if (!behaviour_martial_host(b, ctrl, (int32_t)i, &ty, &a)) {
      if (behaviour_martial_slot(b, ctrl, (int32_t)i)) continue;   // (a stock command into a script slot: never, as the
      ty = stock_ty, a = table ? (int32_t)gc::rd(b, table + 4 * i) : -1;   // martial query thunk; T-api-script-only-states)
    }
    if (ty == 10 && a == art) cmd = (int32_t)i;
  }
  if (cmd < 0) return -2;
  uint32_t usable = gc::rd(b, ctrl + 836);
  uint64_t got = 0, q[2] = {12, (uint64_t)(uint32_t)art};
  if (usable < 0x82000000u || usable >= 0x90000000u) return -3;   // (entry 267: a null pointer drops the command)
  if (!hub::call(c, b, usable, q, 2, &got)) return -5;
  if (!(uint32_t)got) return -3;
  uint64_t row = 0, a1[1] = {(uint64_t)(uint32_t)art};
  if (!hub::call(c, b, kBhMartialRow, a1, 1, &row)) return -5;
  *cost = (uint32_t)row ? (double)hubcore::rd16(b, (uint32_t)row + 34) : 0.0;   // (the matcher's own cost)
  if (gc::rd(b, ctrl + 356)) return -4;
  *ctrl_out = ctrl;
  return cmd;
}
// GF_MARTIAL (args: player, op, art): op 0 checks (r3 the find's answer, f1 the cost); op 1 also places the request
// through ctrl entry 89 (r3 1 placed, 0 refused). Op 1 runs only from the input hook (features.h behaviour_input): the
// point in the think right before the matcher, so the request lands as a pressed command's does.
static bool behaviour_martial(void* c, uint8_t* b, const uint64_t* args, int n, uint64_t* r3, double* f1_out) {
  if (n < 3 || args[1] > 1) return false;
  uint32_t p = (uint32_t)args[0], ctrl = 0;
  double cost = 0;
  int found = behaviour_martial_find(c, b, p, (int32_t)(uint32_t)args[2], &ctrl, &cost);
  if (found == -5) return false;
  if (f1_out) *f1_out = found >= 0 ? cost : 0.0;
  if (args[1] == 0 || found < 0) {
    if (r3) *r3 = args[1] == 0 ? (uint64_t)(int64_t)found : 0;
    return true;
  }
  uint32_t vt = gc::rd(b, ctrl), method = gc::rd(b, vt + 356);
  if (method < 0x82000000u || method >= 0x90000000u) return false;
  // (r6 -1 and r7 0: the matcher's stack words for a type-10 command; r9 1 [unchecked]: the matcher passes
  //  (entry 267's out word != 5), which no starter or martial state read so far looks at)
  uint64_t a[7] = {ctrl, (uint64_t)(uint32_t)found, args[2] & 0xFFFFFFFFu, 0xFFFFFFFFu, 0, 0, 1};
  if (!hub::call(c, b, method, a, 7, nullptr, &cost)) return false;
  if (r3) *r3 = gc::rd(b, ctrl + 356) && (int32_t)gc::rd(b, ctrl + 364) == (int32_t)(uint32_t)args[2] ? 1 : 0;
  return true;
}

// hod.modify_item (GRANT_ITEM_PLAN.md): the game's own inventory calls on p's own seat, at p's drain.
// - The count: the save byte at game +0x1018 +0x3E8 + item, >> 4 (hod.owned's read); the maximum 823C9800(item) (9;
//   1 for type 15; 0 for types 0-2 and a consumable the game never holds).
// - Give: the chest's give 82459050([p +0x9CC], item, n) with n = min(change, max - have) (its map insert takes n
//   unclamped: never more than the room), which adds the stage score (100 x n; 5000 x n for type 14; 0 for type 13),
//   the live inventory map 82459868 and the save byte through 82224B48 (bits 0 / 1: found, collected, as a chest).
//   Neither it nor the refresh below writes equipment +76 or the save's slot-14 count byte (read 2026-12-08,
//   B-proxy-modify-item-give-slot14): a give onto an equipped consumable leaves the item button's count as it was,
//   exactly as the game's own chest pickup (82460F40: the same 82459050 + 8245ABE8) does.
// - Take: the consumable's (and the shop sell's) take 82459188([p +0x9CC], item, n) with n = min(-change, have): the
//   map entry lowered or erased, then 82224B48(save, item, -n).
// - Then 8245ABE8([p +0x9C8]), the stats refresh (82460F40 after its give).
// - A take to 0 unequips the item from each of p's slots holding it: slot 14 by the consumable's own path
//   (behaviour_item_consume: equipment +76 = 0, the save's per-character slot-14 count byte and slot-14 word cleared,
//   then 8245A7D0(equipment, 14)); slots 0-13 by the menu's remove (behaviour_equip with item 0). A take that leaves
//   copies lowers +76 and the slot-14 count byte to at most the copies left. [unchecked: that +76 and the count byte
//   mirror the copies on a partial take; the game check reads them] Other characters' saved loadouts are left to the
//   game's own stage-start repair (82459E30 / 8245A000 / 82224A50).
// r3: 1 changed, 0 not (full, nothing to take, or a maximum of 0). This machine's player only.
static bool behaviour_modify_item(void* c, uint8_t* b, uint32_t p, uint32_t character, uint32_t item, int32_t change,
                                 uint64_t* r3) {
  if (r3) *r3 = 0;
  if (!p || !gc::is_player(b, p) || !gc::local(b, p) || character < 1 || character > 15 || !item || item > 0x208A ||
      !change || change < -9 || change > 9)
    return false;
  uint32_t inv = gc::rd(b, p + 0x9CC), eq = gc::rd(b, p + 0x9C8), save = gc::save(b);
  if (!inv || !eq || !save) return false;
  int have = (int)(gc::get(b, gc::F::save_inventory, save, item) >> 4);
  uint64_t q[1] = {item}, mx = 0;
  if (!hub::call(c, b, 0x823C9800, q, 1, &mx)) return false;
  int max = (int)(int32_t)(uint32_t)mx;
  uint64_t e[1] = {eq};
  if (change > 0) {
    int n = (std::min)(change, max - have);
    if (n <= 0) return true;   // (full, or the game holds none of it)
    uint64_t a[3] = {inv, item, (uint64_t)n};
    if (!hub::call(c, b, 0x82459050, a, 3)) return false;
    hub::call(c, b, 0x8245ABE8, e, 1);
    behaviour_net_resend_mark(b, p);
    if (r3) *r3 = 1;
    return true;
  }
  int n = (std::min)(-change, have);
  if (n <= 0) return true;   // (nothing to take)
  uint64_t a[3] = {inv, item, (uint64_t)n};
  if (!hub::call(c, b, 0x82459188, a, 3)) return false;
  hub::call(c, b, 0x8245ABE8, e, 1);
  behaviour_net_resend_mark(b, p);   // (after the unequips below too: sent at p's update)
  if (r3) *r3 = 1;
  uint32_t left = gc::get(b, gc::F::save_inventory, save, item) >> 4;   // (the game's own count after the take)
  uint32_t per_char = character - 1, slot14 = (character - 1) * 60 + 4 * 14;   // (save_slot14_count / save_equip)
  if (gc::rd(b, eq + 4 * 14) == item) {   // (slot 14: the consumable's own counts and remove)
    if (!left) {
      gc::wr(b, eq + 76, 0);
      gc::set(b, gc::F::save_slot14_count, save, per_char, 0);
      gc::set(b, gc::F::save_equip, save, slot14, 0);
      uint64_t s[2] = {eq, 14};
      hub::call(c, b, 0x8245A7D0, s, 2);
    } else {
      if (gc::rd(b, eq + 76) > left) gc::wr(b, eq + 76, left);
      if (gc::get(b, gc::F::save_slot14_count, save, per_char) > left) gc::set(b, gc::F::save_slot14_count, save, per_char, left);
    }
  }
  if (!left)
    for (uint32_t slot = 0; slot < 14; slot++)   // (slots 0-13: the menu's remove, as hod.equip(p, slot, 0))
      if (gc::rd(b, eq + 4 * slot) == item) behaviour_equip(c, b, p, character, slot, 0, nullptr);
  return true;
}

// hod.hurt_self (spec "v0.46: hod.hurt_self"): the game's incoming damage 8244BF10 with no attacker, as its own stage
// hazards (8244BB88: r5 = 0, r9 = 0, reaction byte 1, f2 = [0x82102FDC] 1.0) and poison tick (8244DF80: byte 0, f2 =
// [0x821030C4] 0.0) call it. Arguments as those callers give them: r3 the player, r4 a guest (x, y) hit point, r5 no
// request, r7 the element bits, r9 no attacker handle, r10 a second (x, y) pair; f1 the amount, f2 the shake; the
// byte at the caller's sp+87 (BF10's r1+423: its frame is 336 bytes) the reaction flag (r19). The hit point is our
// guest block's: 16 px on the named side of the player's position +0x8D4 / +0x8D8, 24 px up [unchecked: the side and
// the offsets need the game check K3]. The mark is set around the call: the hurt hook names the player as the source,
// the HP clamp keeps a non-lethal hit at 1 HP or more (behaviour_self_hp). args: player, opts, elements; f1 the amount
constexpr uint32_t kFnIncomingDamage = 0x8244BF10;
constexpr double kHazardShake = 1.0, kPoisonShake = 0.0;   // (the guest constants [0x82102FDC], [0x821030C4]: TU2 image)
constexpr float kSelfHurtSide = 16.0f, kSelfHurtUp = 24.0f;   // [unchecked] (game check K3)
static bool behaviour_hurt_self(void* c, uint8_t* b, const uint64_t* args, int n, const double* f1_in, uint64_t* r3) {
  uint32_t p = n >= 3 ? (uint32_t)args[0] : 0, opts = n >= 3 ? (uint32_t)args[1] : 0;
  uint32_t elements = n >= 3 ? (uint32_t)args[2] & 0x1FE0 : 0;
  if (!p || !f1_in || !(*f1_in > 0) || (opts & ~bh::kHurtOpts) || !gc::is_player(b, p) || !gc::local(b, p))
    return false;
  bool reaction = (opts & bh::kHurtReaction) != 0, lethal = reaction && (opts & bh::kHurtLethal);
  if (reaction && !lethal && !bh::g_self_hp_on.load()) return false;   // (no clamp: a non-lethal hit could kill)
  uint32_t s = gc::stats_of(b, p);
  if (!s) return false;
  float hp = gc::getf(b, gc::F::player_stats_hp, s);
  if (!(hp > 0) || !std::isfinite(hp)) return false;
  if (!reaction && hp <= 1) {   // (the poison form leaves 1 HP itself: nothing to do)
    if (r3) *r3 = 0;
    return true;
  }
  if (bh::g_self_hurt.tid) return false;   // (one at a time: a self-hurt never runs inside another)
  uint32_t blk = hub::block("hurt-self", 16, c, b);
  if (!blk) return false;   // (no guest block now: the next call tries again)
  float face = gc::facing_left(b, p) ? -1.0f : 1.0f, side = (opts & bh::kHurtFromBack) ? -face : face;
  float x = gc::getf(b, gc::F::player_x, p) + side * kSelfHurtSide, y = gc::getf(b, gc::F::player_y, p) - kSelfHurtUp;
  if (!std::isfinite(x) || !std::isfinite(y)) return false;
  gc::wrf(b, blk, x), gc::wrf(b, blk + 4, y), gc::wrf(b, blk + 8, x), gc::wrf(b, blk + 12, y);
  uint64_t a[8] = {p, blk, 0, 0, elements, 0, 0, blk + 8}, got = 0;
  double amount = *f1_in, shake = reaction ? kHazardShake : kPoisonShake;
  const hub::FrameByte fb[1] = {{87, (uint8_t)(reaction ? 1 : 0)}};
  bh::g_self_hurt.player = p, bh::g_self_hurt.lethal = lethal;
  bh::g_self_hurt.tid = GetCurrentThreadId();
  bool ran = hub::call_ex(c, b, kFnIncomingDamage, a, 8, &got, &amount, &shake, fb, 1);
  bh::g_self_hurt.tid = 0;
  bh::g_self_hurt.player = 0, bh::g_self_hurt.lethal = false;
  if (ran && r3) *r3 = got;
  return ran;
}
static bool behaviour_game_call(void* c, uint8_t* b, bh::GameFn fn, const uint64_t* args, int n, const double* f1_in,
                                uint64_t* r3, double* f1_out) {
  static const uint32_t kFns[bh::GF_COUNT] = {gc::kFnRecover,      gc::kFnAddMastery,  gc::kFnSpellPower,
                                              gc::kFnIntTotal,  gc::kFnHearts,   gc::kFnFloorPush,
                                              gc::kFnWallLeft,  gc::kFnWallRight,
                                              gc::kFnSpawnEvent, 0x823C29C8 /* GF_CEILING_PUSH */,
                                              0x823C8BE8 /* GF_ITEM_ROW */, 0x824519C8 /* GF_WEAPON_ATK */,
                                              0 /* GF_HAS_STATUS: below */, 0x8244DCA0 /* GF_CURE_STATUS */,
                                              0 /* GF_EQUIP: below */, 0 /* GF_WEAPON_BASE_ATK: below */,
                                              0 /* GF_DRAIN_HP: below */, 0 /* GF_CLEAR_SHOTS: below */,
                                              0 /* GF_MARTIAL: below */, 0 /* GF_MODIFY_ITEM: below */,
                                              0 /* GF_HURT_SELF: below */, 0x82452658 /* GF_STR_TOTAL */,
                                              0x82451AA8 /* GF_DEF_TOTAL */, 0x822300F0 /* GF_LCK_TOTAL */,
                                              0 /* GF_CON_TOTAL: below */, 0 /* GF_MND_TOTAL: below */};
  static_assert(bh::GF_CURE_STATUS == 13 && bh::GF_EQUIP == 14 && bh::GF_CLEAR_SHOTS == 17 && bh::GF_MARTIAL == 18 &&
                bh::GF_MODIFY_ITEM == 19 && bh::GF_HURT_SELF == 20 && bh::GF_LCK_TOTAL == 23 &&
                bh::GF_CON_TOTAL == 24 && bh::GF_MND_TOTAL == 25 && bh::GF_COUNT == 26,
                "kFns follows GameFn");
  if (fn >= bh::GF_COUNT) return false;
  if (fn == bh::GF_MARTIAL) return behaviour_martial(c, b, args, n, r3, f1_out);
  if (fn == bh::GF_HURT_SELF) return behaviour_hurt_self(c, b, args, n, f1_in, r3);
  if (fn == bh::GF_WEAPON_BASE_ATK) {   // (8245D178 takes the player's +0x92C, as nathan_uranus_guest.h WhipAttack)
    uint32_t p = n >= 2 ? (uint32_t)args[0] : 0;
    if (!p || !gc::is_player(b, p)) return false;
    uint32_t coll = gc::rd(b, p + 0x92C);
    if (!coll) return false;
    uint64_t a[2] = {coll, args[1]};
    return hub::call(c, b, 0x8245D178, a, 2, r3, nullptr, f1_out);
  }
  if (fn == bh::GF_DRAIN_HP) {   // (stats +4 down, at least 1: the compiled Jupiter + Black Dog's own write)
    uint32_t p = n >= 1 ? (uint32_t)args[0] : 0;
    uint32_t s = p && gc::is_player(b, p) ? gc::stats_of(b, p) : 0;
    if (!s || !f1_in || !(*f1_in > 0)) return false;
    float hp = gc::getf(b, gc::F::player_stats_hp, s);
    if (!(hp > 1) || !std::isfinite(hp)) return true;
    gc::setf(b, gc::F::player_stats_hp, s, (float)(std::max)(1.0, (double)hp - *f1_in));
    return true;
  }
  if (fn == bh::GF_CLEAR_SHOTS) {   // (the compiled HolyBarrier: the manager's active list, 16-byte rows {key, entity})
    uint32_t p = n >= 4 ? (uint32_t)args[0] : 0;
    if (!p || !gc::is_player(b, p)) return false;
    uint32_t m = gc::global(b, gc::G::entity_manager), first = m ? gc::get(b, gc::F::entity_manager_table_begin, m) : 0, end = m ? gc::get(b, gc::F::entity_manager_table_end, m) : 0;
    // (both ends of the table probed, not block_ok: a stage's table is far over its 4096 bytes; an unreadable row
    //  would still be a swallowed fault, which the game's crash logger records)
    if (!first || end < first + 16 || end - first > 65536 * 16 || hubcore::off_limits(first, end - first) ||
        !hubcore::readable4(b, first) || !hubcore::readable4(b, end - 4))
      return false;
    double r = (double)(int32_t)args[1], x = gc::getf(b, gc::F::player_x, p) + (double)(int32_t)args[2],
           y = gc::getf(b, gc::F::player_y, p) + (double)(int32_t)args[3];
    if (!std::isfinite(x) || !std::isfinite(y) || !(r > 0)) return false;
    uint32_t cleared = 0;
    for (uint32_t at = first; at + 16 <= end; at += 16) {
      uint32_t e = gc::rd(b, at + 4);
      if (!e || !hubcore::block_ok(b, e, 0x34)) continue;
      uint32_t f = gc::rd(b, e + 8);
      if (!(f & 0x10) || (f & 6) || hubcore::rd8(b, e + 0x17)) continue;
      double dx = gc::rdf(b, e + 0x2C) - x, dy = gc::rdf(b, e + 0x30) - y;
      if (std::isfinite(dx) && std::isfinite(dy) && dx * dx + dy * dy <= r * r) hubcore::wr8(b, e + 0x17, 1), cleared++;
    }
    if (r3) *r3 = cleared;
    return true;
  }
  if (fn == bh::GF_MODIFY_ITEM)
    return n >= 4 && behaviour_modify_item(c, b, (uint32_t)args[0], (uint32_t)args[1], (uint32_t)args[2],
                                          (int32_t)(uint32_t)args[3], r3);
  if (fn == bh::GF_EQUIP)
    return n >= 4 && behaviour_equip(c, b, (uint32_t)args[0], (uint32_t)args[1], (uint32_t)args[2], (uint32_t)args[3], r3);
  if (fn == bh::GF_HAS_STATUS) {   // (the player component's own query, vtable +328, as familiars.h's status_active)
    uint32_t p = n >= 2 ? (uint32_t)args[0] : 0;
    if (!p || !gc::is_player(b, p)) return false;
    uint32_t comp = gc::get(b, gc::F::player_ctrl, p), vt = comp ? gc::rd(b, comp) : 0, method = vt ? gc::rd(b, vt + 328) : 0;
    if (method < 0x82000000 || method >= 0x90000000) return false;
    uint64_t a[2] = {comp, args[1]};
    return hub::call(c, b, method, a, 2, r3);
  }
  if (fn == bh::GF_CON_TOTAL || fn == bh::GF_MND_TOTAL) {
    // (v0.60) no exe getter: the player component's base and bonus parts, each a virtual call (r3 = component -> f1),
    //  summed as the physical DEF 82451AA8 does inline (vt+788 then vt+716 for CON; vt+792 / vt+720 for MND). The
    //  vtable is the character DLL's own: each method read now and checked as GF_HAS_STATUS's
    uint32_t p = n >= 1 ? (uint32_t)args[0] : 0;
    if (!p || !gc::is_player(b, p) || !f1_out) return false;
    uint32_t comp = gc::get(b, gc::F::player_ctrl, p), vt = comp ? gc::rd(b, comp) : 0;
    if (!vt) return false;
    const uint32_t slots[2] = {fn == bh::GF_CON_TOTAL ? 788u : 792u, fn == bh::GF_CON_TOTAL ? 716u : 720u};
    double sum = 0;
    for (uint32_t slot : slots) {
      uint32_t method = gc::rd(b, vt + slot);
      if (method < 0x82000000 || method >= 0x90000000) return false;
      uint64_t a[1] = {comp};
      double part = 0;
      if (!hub::call(c, b, method, a, 1, nullptr, nullptr, &part) || !std::isfinite(part)) return false;
      sum += (double)(float)part;
    }
    *f1_out = (double)(float)sum;   // (fadds: a single-precision sum)
    return true;
  }
  if ((fn == bh::GF_STR_TOTAL || fn == bh::GF_DEF_TOTAL || fn == bh::GF_LCK_TOTAL) &&
      (n < 1 || !gc::is_player(b, (uint32_t)args[0])))
    return false;   // (a player object only: the getters read its component)
  if (fn == bh::GF_CURE_STATUS && (n < 1 || !gc::is_player(b, (uint32_t)args[0]))) return false;
  if ((fn == bh::GF_FLOOR_PUSH || fn == bh::GF_WALL_LEFT || fn == bh::GF_WALL_RIGHT || fn == bh::GF_CEILING_PUSH) &&
      !gc::global(b, gc::G::stage_world))
    return false;   // (the stage collision probes need a stage, as shieldrod.h's probe)
  return hub::call(c, b, kFns[fn], args, n, r3, f1_in, f1_out);
}
static int charhost_seat_of_id_vt(uint32_t vt);   // (charhost.h: the seat whose id word is on the char_id thunk)
static bool behaviour_game_field(uint8_t* b, uint32_t p, int field, double* out) {
  if (!gc::is_player(b, p)) return false;   // (not a player object any more)
  uint32_t s = gc::stats_of(b, p);
  switch (field) {
    case bh::PF_HP: return s && (*out = gc::getf(b, gc::F::player_stats_hp, s), true);
    case bh::PF_HP_MAX: return s && (*out = gc::max_hp(b, s), true);
    case bh::PF_MP: return s && (*out = gc::getf(b, gc::F::player_stats_mp, s), true);
    case bh::PF_MP_MAX: return s && (*out = gc::max_mp(b, s), true);   // (v0.58)
    case bh::PF_ALIVE: return s && (*out = gc::getf(b, gc::F::player_stats_hp, s) > 0 ? 1 : 0, true);
    case bh::PF_LOCAL: return *out = gc::local(b, p) ? 1 : 0, true;
    case bh::PF_NUMBER: return *out = (double)gc::number(b, p), true;
    case bh::PF_X: return *out = gc::getf(b, gc::F::player_centre_x, p), true;   // (NaN when unreadable: the engine answers nil)
    case bh::PF_Y: return *out = gc::getf(b, gc::F::player_centre_y, p), true;
    case bh::PF_FEET_X: return *out = gc::getf(b, gc::F::player_centre_x, p), true;   // (the box's bottom middle: bh_game.h)
    case bh::PF_FEET_Y: return *out = gc::getf(b, gc::F::player_y, p) + gc::getf(b, gc::F::player_hurt_y1, p), true;
    case bh::PF_BOX_LEFT: return *out = gc::getf(b, gc::F::player_x, p) + gc::getf(b, gc::F::player_hurt_x0, p), true;   // (the body box,
    case bh::PF_BOX_TOP: return *out = gc::getf(b, gc::F::player_y, p) + gc::getf(b, gc::F::player_hurt_y0, p), true;    //  world pixels:
    case bh::PF_BOX_RIGHT: return *out = gc::getf(b, gc::F::player_x, p) + gc::getf(b, gc::F::player_hurt_x1, p), true;  //  bh_game.h)
    case bh::PF_BOX_BOTTOM: return *out = gc::getf(b, gc::F::player_y, p) + gc::getf(b, gc::F::player_hurt_y1, p), true;
    case bh::PF_FACING: return gc::player_of(b, p) && (*out = gc::facing_left(b, p) ? -1 : 1, true);
    case bh::PF_SCALE_X:
    case bh::PF_SCALE_Y: {
      uint32_t body = gc::rd(b, p + 0x2C);
      float v = body ? fabsf(gc::rdf(b, body + (field == bh::PF_SCALE_X ? 0x28 : 0x2C))) : 0;
      return v > 0 && std::isfinite(v) && (*out = v, true);
    }
    case bh::PF_GUARD: {
      uint32_t pl = gc::player_of(b, p);
      return pl && (*out = (double)(int32_t)gc::rd(b, pl + 0x2F0), true);
    }
    case bh::PF_HELD: {   // (this machine's player only: remote copies' input blocks hold zeros)
      if (!gc::local(b, p)) return *out = 0, true;
      uint32_t pl = gc::player_of(b, p), blk = pl ? gc::rd(b, pl + 0x2C0) : 0;
      return blk && (*out = (double)gc::rd(b, blk), true);
    }
    case bh::PF_CHARACTER: {   // (its module's id function, vtable entry 144: `li r3,N; blr`, read, never called;
                               //  every official module and each host seat's clone has that shape, SIMON_TEMPLATE_RE R1)
      uint32_t pl = gc::player_of(b, p), vt = pl ? gc::rd(b, pl) : 0, fn = vt ? gc::rd(b, vt + 144 * 4) : 0;
      if (fn && fn == hub::thunk("behaviour", "char_id")) {   // (a host seat's id word on the char_id thunk: charhost.h)
        int seat = charhost_seat_of_id_vt(vt);
        return seat >= 0 && (*out = seat, true);
      }
      uint32_t w0 = fn ? gc::rd(b, fn) : 0, w1 = fn ? gc::rd(b, fn + 4) : 0;
      if ((w0 & 0xFFFF0000u) != 0x38600000u || w1 != 0x4E800020u) return false;
      int id = (int16_t)(w0 & 0xFFFF);
      return id >= 0 && id < 64 && (*out = id, true);
    }
    case bh::PF_BODY_FRAME: {   // (the body sprite's +86: the frame it was drawn with last, -1 after a restart; G1)
      uint32_t body = gc::rd(b, p + 0x2C);
      int v = body ? (int16_t)hubcore::rd16(b, body + 86) : -1;
      return v >= 0 && (*out = v, true);
    }
    case bh::PF_BODY_ANIM: {   // (v0.75: the body sprite's +100, the animation it plays: the anim event's clip)
      uint32_t body = gc::rd(b, p + 0x2C);
      return body && (*out = (double)gc::rd(b, body + 100), true);
    }
    case bh::PF_PLAYTIME: {   // (this machine's save: its own player only; save model +0x2474 + id x 4, u32 seconds,
                              //  SAVE_NUMBER_KEYED_FIELDS.md row 0x2478 + c*4; 0x2474 itself is the gold)
      double id = 0;
      uint32_t save = gc::save(b);
      if (!save || !gc::local(b, p) || !behaviour_game_field(b, p, bh::PF_CHARACTER, &id) || id < 1 || id > 15) return false;
      return *out = (double)gc::get(b, gc::F::save_playtime, save, 4 * ((uint32_t)id - 1)), true;
    }
    case bh::PF_HANDLE: {   // (the equipment object's +104: the player's entity handle, as the equip setter reads it)
      uint32_t eq = gc::rd(b, p + 0x9C8), h = eq ? gc::rd(b, eq + 104) : 0;
      return h && gc::entity_of(b, h) == p && (*out = (double)h, true);
    }
    default:
      if (field >= bh::PF_EQUIP0 && field < bh::PF_COUNT) {
        uint32_t eq = gc::rd(b, p + 0x9C8);
        return eq && (*out = (double)gc::rd(b, eq + 4 * (uint32_t)(field - bh::PF_EQUIP0)), true);
      }
      return false;
  }
}
static bool behaviour_game_set_mp(uint8_t* b, uint32_t p, double mp) {
  if (!gc::is_player(b, p) || !std::isfinite(mp)) return false;
  uint32_t s = gc::stats_of(b, p);
  return s && (gc::setf(b, gc::F::player_stats_mp, s, (float)mp), true);   // (the game has no MP spend for this: as shieldrod.h's cast)
}
// The stage's player list (*(0x8291D968) +0x14: 6 entity handles, shieldrod.h's share_buff) as live player objects
static int behaviour_game_players(uint8_t* b, uint32_t* out, int max) {
  uint32_t list = gc::global(b, gc::G::char_table), handles = list ? gc::get(b, gc::F::player_list_handles, list) : 0;
  int n = 0;
  for (uint32_t i = 0; handles && i < 6 && n < max; i++) {
    uint32_t o = gc::entity_of(b, gc::rd(b, handles + 4 * i));
    bool seen = false;
    for (int k = 0; k < n; k++) seen = seen || out[k] == o;
    if (o && gc::is_player(b, o) && !seen) out[n++] = o;
  }
  return n;
}
static bool behaviour_game_stage_size(uint8_t* b, double* w, double* h) {   // (shieldrod.h's stage_size)
  uint32_t m = gc::global(b, gc::G::stage_world), map = m >= 0x10000 ? gc::get(b, gc::F::stage_world_map, m) : 0;
  if (map < 0x10000) return false;
  *w = gc::get(b, gc::F::map_header_width, map) * 16.0, *h = gc::get(b, gc::F::map_header_height, map) * 16.0;
  return *w > 0 && *h > 0;
}
// hod.camera (Dana's request 7b; static reading of v0.6.0, 2026-12-02, not yet game-checked): the camera object
// [0x8291D9B8] (+664 the zoom, +736 / +740 the scroll, +744 / +748 a shake offset) and the back buffer's size, ints
// [0x8291CFB8] (width) and [0x8291CFAC] (height). The game's world-to-screen 824731F0 is sx = x * zoom - [+736],
// sy = y * zoom + [+740] (its projection 82472F08 adds the shake: [+744] / [+748], and divides x by the width int, y by
// the height int), so the view is x in [+736, +736 + width] / zoom, y in [-[+740], height - [+740]] / zoom (stage
// pixels, y down). r: x0, y0, x1, y1. false: no camera, or a value out of range (a view under 16 px or over 1e5 px).
static bool behaviour_game_camera(uint8_t* b, double* r) {
  uint32_t cam = gc::global(b, gc::G::camera);
  if (cam < 0x10000 || !hubcore::block_ok(b, cam, 752)) return false;
  double zoom = gc::getf(b, gc::F::camera_zoom, cam), sx = gc::getf(b, gc::F::camera_scroll_x, cam), sy = gc::getf(b, gc::F::camera_scroll_y, cam);
  uint32_t bb = gc::global(b, gc::G::backbuffer);
  double w = (double)(int32_t)gc::get(b, gc::F::backbuffer_width, bb), h = (double)(int32_t)gc::get(b, gc::F::backbuffer_height, bb);
  if (!(zoom > 1e-3 && zoom < 1e3) || !std::isfinite(sx) || !std::isfinite(sy) || !(w > 0) || !(h > 0)) return false;
  r[0] = sx / zoom, r[1] = -sy / zoom, r[2] = (sx + w) / zoom, r[3] = (h - sy) / zoom;
  double vw = r[2] - r[0], vh = r[3] - r[1];
  return vw >= 16 && vw <= 1e5 && vh >= 16 && vh <= 1e5 && std::fabs(r[0]) < 1e7 && std::fabs(r[1]) < 1e7;
}
// A draw's space "screen" (v0.66, bh_draw_api.h): the camera as it is now, in the owner draw (the one the game draws
// this frame with), to make 1280x720 screen pixels world ones. A screen pixel is k = width / 1280 back buffer pixels
// (both ways, as hod.debug's screen space); a point is put on a whole back buffer pixel, so it neither lags the scroll
// nor lands between pixels. The shake offset (+744 / +748, back buffer pixels the projection adds) is taken off again
// (v0.67), so a screen-space draw stays put while the view shakes, as the game's own HUD (game run 2026-12-08: the
// legend moved with the world by up to 10 px in a shake).
// A world draw's snap (v0.67, hod.draw's snap = true): its origin put on a whole back buffer pixel and its scale on a
// whole number of back buffer pixels a texel, with this same camera, so a point-sampled label keeps its shape while the
// view scrolls (game run 2026-12-08: a label's strokes widened and thinned by a pixel on alternate frames).
struct BhScreenCam {
  bool ok;
  double zoom, sx, sy, k, shx, shy;
};
static BhScreenCam behaviour_screen_cam(uint8_t* b) {
  BhScreenCam s = {};
  double r[4];
  if (!behaviour_game_camera(b, r)) return s;
  uint32_t cam = gc::global(b, gc::G::camera);
  s.zoom = gc::getf(b, gc::F::camera_zoom, cam), s.sx = gc::getf(b, gc::F::camera_scroll_x, cam), s.sy = gc::getf(b, gc::F::camera_scroll_y, cam);
  s.shx = gc::getf(b, gc::F::camera_shake_x, cam), s.shy = gc::getf(b, gc::F::camera_shake_y, cam);
  if (!std::isfinite(s.shx) || std::fabs(s.shx) > 4096) s.shx = 0;   // (a shake is a few pixels: anything else ignored)
  if (!std::isfinite(s.shy) || std::fabs(s.shy) > 4096) s.shy = 0;
  s.k = (double)(int32_t)gc::get(b, gc::F::backbuffer_width, gc::global(b, gc::G::backbuffer)) / 1280.0;
  s.ok = s.k > 0 && std::isfinite(s.k);
  return s;
}
// back buffer pixel px (x) / py (y) -> the world point the game's projection puts there (824731F0 and the shake)
static double behaviour_bb_to_world_x(const BhScreenCam& s, double px) { return (px + s.sx - s.shx) / s.zoom; }
static double behaviour_bb_to_world_y(const BhScreenCam& s, double py) { return (py - s.sy - s.shy) / s.zoom; }
static double behaviour_screen_x(const BhScreenCam& s, double x) { return behaviour_bb_to_world_x(s, std::round(x * s.k)); }
static double behaviour_screen_y(const BhScreenCam& s, double y) { return behaviour_bb_to_world_y(s, std::round(y * s.k)); }
static double behaviour_snap_x(const BhScreenCam& s, double x) {
  return behaviour_bb_to_world_x(s, std::round(x * s.zoom - s.sx + s.shx));
}
static double behaviour_snap_y(const BhScreenCam& s, double y) {
  return behaviour_bb_to_world_y(s, std::round(y * s.zoom + s.sy + s.shy));
}
static double behaviour_snap_scale(const BhScreenCam& s, double scale) {   // (world units a texel -> whole bb pixels)
  double n = std::round(scale * s.zoom);
  return (n < 1 ? 1 : n) / s.zoom;
}
// The proxy overlay layer's camera (ovl_list.h Cam, 2026-12-12): the projection above and the game's back buffer size
static bool behaviour_overlay_cam(uint8_t* b, ovl::Cam* c) {
  BhScreenCam s = b ? behaviour_screen_cam(b) : BhScreenCam{};
  if (!s.ok || !(s.zoom > 0) || !std::isfinite(s.zoom)) return false;
  uint32_t bb = gc::global(b, gc::G::backbuffer);
  double gw = (double)(int32_t)gc::get(b, gc::F::backbuffer_width, bb), gh = (double)(int32_t)gc::get(b, gc::F::backbuffer_height, bb);
  if (!(gw >= 16 && gw <= 16384 && gh >= 16 && gh <= 16384)) return false;
  *c = {s.zoom, s.sx, s.sy, s.shx, s.shy, gw, gh, true};
  return true;
}
// hod.music / hod.music_now / hod.stage (music zones, 2026-12-02; static reading of v0.6.0, not yet game-checked;
// docs/research/MUSIC_SWITCH.md). This machine's music manager M = [0x8291D9D0]: +4 its state (2 the stage's bank
// loaded, 3 fading the old cue out, 4 loading the new bank, 5 playing; others the clear / game-over jingles), +12 / +16
// the track table (a vector of entries: +36 the cue name, +64 the bank name, MSVC strings), +40 / +44 / +48 the stage /
// boss / extra slots' track numbers (sub_82599E00 at the stage start), +52 the slot being switched to, +68 the playing
// cue's handle, +76 the track playing (or being loaded). The game's switch sub_82599F08(slot) (the bosses call it with
// 0, Dracula's second form with 1) does nothing unless the state is 2 or 5, keeps playing when M+(44 + 4*slot) is the
// track at +76, else fades the cue out (state 3); the per-frame sub_825994D0 then loads that track's bank (which first
// unloads the music group's banks: one track in memory) and plays its cue. hod.music borrows the extra slot (+48) for
// the switch and puts the stage's own value back once the updater has taken the track (state 3 left); while it waits
// it answers "not now". Fixed 2026-12-04 (the sweep: stage music plays in state 2): the stage flow starts the stage's
// cue itself and leaves the state at 2, so a switch is taken in 5 or in 2 once +76 >= 0 (musicstate.h: the states).
constexpr uint32_t kFnMusicKey = 0x825992C0, kFnMusicTrack = 0x82599228, kFnMusicSwitch = 0x82599F08;
static SRWLOCK g_bh_music_lk = SRWLOCK_INIT;
static uint32_t g_bh_music_held, g_bh_music_saved;   // (M while the extra slot is borrowed, 0 none; its own value)
// An MSVC std::string's text at guest address s (capacity at +24: the text inline at +4 under 16, else at [+4])
static bool behaviour_guest_str(uint8_t* b, uint32_t s, char* out, size_t n) {
  out[0] = 0;
  if (!hubcore::block_ok(b, s, 28)) return false;
  uint32_t t = gc::rd(b, s + 24) < 16 ? s + 4 : gc::rd(b, s + 4);
  size_t i = 0;
  for (; i + 1 < n && t >= 0x10000 && hubcore::block_ok(b, t + (uint32_t)(i & ~3u), 4) && hubcore::rd8(b, t + (uint32_t)i); i++)
    out[i] = (char)hubcore::rd8(b, t + (uint32_t)i);
  out[i] = 0;
  return i > 0;
}
static uint32_t behaviour_music_entry(uint8_t* b, uint32_t m, int32_t track) {   // (track's table entry, 0 none)
  uint32_t lo = gc::rd(b, m + 12), hi = gc::rd(b, m + 16);
  if (track < 0 || lo < 0x10000 || hi < lo || (hi - lo) / 4 > 4096 || (uint32_t)track >= (hi - lo) / 4) return 0;
  uint32_t e = gc::rd(b, lo + 4 * (uint32_t)track);
  return e >= 0x10000 && hubcore::block_ok(b, e, 96) ? e : 0;
}
// (under the lock) the borrowed slot back once the updater has left state 3; true: nothing borrowed now
static bool behaviour_music_settle(uint8_t* b) {
  if (!g_bh_music_held) return true;
  uint32_t m = gc::global(b, gc::G::music_manager);
  if (m != g_bh_music_held) return g_bh_music_held = 0, true;   // (another stage's manager: nothing to put back)
  musicstate::Settle what = musicstate::settle(gc::rd(b, m + 4));
  if (what == musicstate::kWait) return false;
  if (what == musicstate::kPutBack) gc::wr(b, m + 48, g_bh_music_saved);   // (else 0-2: cleared or a stage (re)started
  g_bh_music_held = 0;                                                        // and set its own slots: keep them)
  return true;
}
// 1 switching to the cue's track, or it is already playing (nothing done); 0 no track of that name in the game;
// -1 not now (no music manager or stage music yet, a jingle, a switch still under way, another worker at it)
static int behaviour_game_music(void* c, uint8_t* b, const char* cue) {
  size_t n = strlen(cue);
  uint32_t s = n && n < 64 ? hub::block("behaviour-music", 64, c, b) : 0;
  if (!s || !TryAcquireSRWLockExclusive(&g_bh_music_lk)) return -1;
  int r = -1;
  uint32_t m = gc::global(b, gc::G::music_manager);
  if (m >= 0x10000 && hubcore::block_ok(b, m, 80) && behaviour_music_settle(b)) {
    memcpy(b + s, cue, n + 1);
    uint64_t a[1] = {s}, key = 0, track = 0;
    if (!hub::call(c, b, kFnMusicKey, a, 1, &key)) r = -1;
    else if (!(uint32_t)key) r = 0;
    else if (a[0] = (uint32_t)key, !hub::call(c, b, kFnMusicTrack, a, 1, &track)) r = -1;
    else if ((int32_t)(uint32_t)track < 0 || !behaviour_music_entry(b, m, (int32_t)(uint32_t)track)) r = 0;
    else if (!musicstate::can_switch(gc::rd(b, m + 4), (int32_t)gc::rd(b, m + 76))) r = -1;
    else if (gc::rd(b, m + 76) == (uint32_t)track) r = 1;   // (playing it already: the game's own test, ahead of it)
    else {
      uint32_t saved = gc::rd(b, m + 48);
      gc::wr(b, m + 48, (uint32_t)track);
      a[0] = 1;
      bool ok = hub::call(c, b, kFnMusicSwitch, a, 1);
      if (ok && gc::rd(b, m + 4) == 3) g_bh_music_held = m, g_bh_music_saved = saved;
      else gc::wr(b, m + 48, saved);
      r = ok ? 1 : -1;
      static volatile LONG said;
      if (ok && InterlockedIncrement(&said) <= 16) logf("behaviour: music switched to %s (track %u)", cue, (unsigned)track);
    }
  }
  ReleaseSRWLockExclusive(&g_bh_music_lk);
  return r;
}
// After a player's update: the borrowed slot back without waiting for the next hod.music (plain reads and a write)
static void behaviour_music_keep(uint8_t* b) {
  if (!g_bh_music_held || !TryAcquireSRWLockExclusive(&g_bh_music_lk)) return;
  behaviour_music_settle(b);
  ReleaseSRWLockExclusive(&g_bh_music_lk);
}
// The cue name of the track playing (2 once the stage's cue has begun, 5) or being switched to (3: +52's slot, the
// borrowed one included; 4: +76); false none (no manager, the intro, a jingle)
static bool behaviour_game_music_now(uint8_t* b, char* out, size_t n) {
  out[0] = 0;
  uint32_t m = gc::global(b, gc::G::music_manager);
  if (m < 0x10000 || !hubcore::block_ok(b, m, 80)) return false;
  int32_t track = musicstate::now_track(gc::rd(b, m + 4), (int32_t)gc::rd(b, m + 76), (int32_t)gc::rd(b, m + 52),
                                        (int32_t)gc::rd(b, m + 40), (int32_t)gc::rd(b, m + 44), (int32_t)gc::rd(b, m + 48));
  uint32_t e = behaviour_music_entry(b, m, track);
  return e && behaviour_guest_str(b, e + 36, out, n);
}
// The stage running: the stage list manager [0x8291D9C8] +12 (the index sub_82593438 writes at the stage start, -1
// between stages) into its list (+0xCC / +0xD0; entry +0x10 -> the name, e.g. "stage31_99"); false none
static bool behaviour_game_stage_name(uint8_t* b, char* out, size_t n) {
  out[0] = 0;
  uint32_t mgr = gc::global(b, gc::G::stage_manager);
  if (mgr < 0x10000 || !hubcore::block_ok(b, mgr, 0xD4)) return false;
  uint32_t idx = gc::get(b, gc::F::stage_manager_stage_index, mgr), lo = gc::rd(b, mgr + 0xCC), hi = gc::rd(b, mgr + 0xD0);
  if (lo < 0x10000 || hi < lo || (hi - lo) / 4 > 256 || idx >= (hi - lo) / 4) return false;
  uint32_t e = gc::rd(b, lo + 4 * idx), s = e >= 0x10000 && hubcore::block_ok(b, e, 0x14) ? gc::rd(b, e + 0x10) : 0;
  size_t i = 0;
  for (; s >= 0x10000 && i + 1 < n && hubcore::block_ok(b, s + (uint32_t)(i & ~3u), 4) && hubcore::rd8(b, s + (uint32_t)i); i++)
    out[i] = (char)hubcore::rd8(b, s + (uint32_t)i);
  out[i] = 0;
  return i > 0;
}
// The behaviour engine's solid cells (behaviour/bh_solid.h; bh_game.h GameBridge::cell): the stage map's overlay byte
// layer, which the cell read 823C31D8 answers before the grid (so every walker's terrain query sees it, also Extended
// collision's ports: collshapes.h cell_raw). The stage load 823C1DB8 allocates it with the grid (width x height bytes,
// zeroed) and 823C1FF0 frees it and stores 0 at +24; native terrain objects write 3 / 0 into it through 823C21A8.
static int behaviour_game_cell(uint8_t* b, int op, int32_t cx, int32_t cy, uint32_t* stamp) {
  uint8_t code = (uint8_t)(op >> 8);   // (the fill's byte: bh_solid.h kSolidCodes; 0 = 0x03, as before shapes)
  if (!code) code = 3;
  op &= 0xFF;
  uint32_t m = gc::global(b, gc::G::stage_world);
  if (m < 0x10000) return -1;
  uint32_t hdr = gc::get(b, gc::F::stage_world_map, m), grid = gc::get(b, gc::F::stage_world_cells, m),
           lay = gc::get(b, gc::F::stage_world_overlay, m);
  uint32_t w = hdr >= 0x10000 ? gc::get(b, gc::F::map_header_width, hdr) : 0,
           h = hdr >= 0x10000 ? gc::get(b, gc::F::map_header_height, hdr) : 0;
  bool on = cx >= 0 && cy >= 0 && (uint32_t)cx < w && (uint32_t)cy < h;
  uint32_t at = on ? (uint32_t)cy * w + (uint32_t)cx : 0;
  uint32_t main = on && grid >= 0x10000 ? hubcore::rd16(b, grid + at * 2) & 0xFF : 3;
  uint32_t ov = on && lay >= 0x10000 ? hubcore::rd8(b, lay + at) : 0;
  if (op == bh::SOLID_READ) return ov ? (int)ov : (int)main;
  if (op == bh::SOLID_ROOM) return on && grid >= 0x10000 ? (int)(hubcore::rd16(b, grid + at * 2) >> 8) : 0;
  if (lay < 0x10000) return -1;
  if (op == bh::SOLID_FILL) {
    if (!on || grid < 0x10000 || main || ov) return 0;
    hubcore::wr8(b, lay + at, code);
    *stamp = lay;
    return 1;
  }
  if (!on || lay != *stamp || ov != code) return 0;   // (SOLID_CLEAR / SOLID_HELD: still the fill's byte in this overlay)
  if (op == bh::SOLID_CLEAR) hubcore::wr8(b, lay + at, 0);
  return 1;
}
// The behaviour engine's sounds (behaviour/bh_sound.h), as shieldrod.h's sound_at / ensure_sounds: one guest block
// "behaviour-sound": 16 cue slots of 64 bytes (each call claims one: players update on several workers) and the bank
// path at 0x400 (under g_bh_bank_lk)
static volatile LONG g_bh_cue_slot[16];
static const uint32_t kBhFnPlayByName = 0x82591818;   // (cue name, 0) -> the cue's index, -1 only with no cue slot free (a missing cue still returns an index)
static uint32_t behaviour_sound_block(void* c, uint8_t* b) {
  uint32_t g = hub::block("behaviour-sound", 0x440, c, b);
  return g == hub::kRefused ? 0 : g;
}
// The game code hod.sound's check and the package banks call (behaviour/bh_soundfind.h), checked once: the package
// mount 8259B9C0(table *0x8291D9D4, package) -> its char[0x24] mount name ("DLC13") or 0; the loader mutex's wait
// 82657AA8(handle, ms) (0 taken) and release 82657AB0(handle); and the audio thread's cue lookup 825CDB84..825CDBB0
// (a sound-bank list entry's +0x100, its method 0 called with (bank, name), 0xFFFF none), which says method 0 is it
static const uint32_t kBhFnPkgEntry = 0x8259B9C0, kBhFnWait = 0x82657AA8, kBhFnRelease = 0x82657AB0,
                      kBhPkgTable = 0x8291D9D4, kBhCueLookupAt = 0x825CDB84;
static volatile LONG g_bh_snd_code;   // 0 not checked, 1 as the tools know it, 2 not (no check, no package banks)
static bool behaviour_snd_code_ok(uint8_t* b) {
  LONG v = InterlockedCompareExchange(&g_bh_snd_code, 0, 0);
  if (v) return v == 1;
  static const uint32_t kPkg[] = {0x7D8802A6u, 0x9181FFF8u, 0xFBE1FFF0u, 0x9421FF90u, 0x9081008Cu, 0x7C7F1B78u};
  static const uint32_t kWait[] = {0x38A00000u, 0x4800232Cu};
  static const uint32_t kRel[] = {0x7D8802A6u, 0x9181FFF8u, 0x9421FFA0u, 0x38800000u, 0x4821B2BDu};
  static const uint32_t kLook[] = {0x83EB0100u, 0x41820038u, 0x2B1F0000u, 0x419A0030u, 0x817F0000u, 0x7FE3FB78u,
                                   0x816B0000u, 0x7D6903A6u, 0x4E800421u, 0x546B043Eu, 0x2B0BFFFFu, 0x409A0008u};
  auto same = [b](uint32_t at, const uint32_t* w, uint32_t n) {
    for (uint32_t i = 0; i < n; i++)
      if (!gok(b, at + 4 * i, 4) || gc::rd(b, at + 4 * i) != w[i]) return false;
    return true;
  };
  bool ok = same(kBhFnPkgEntry, kPkg, 6) && same(kBhFnWait, kWait, 2) && same(kBhFnRelease, kRel, 5) &&
            same(kBhCueLookupAt, kLook, 12);
  InterlockedExchange(&g_bh_snd_code, ok ? 1 : 2);
  if (!ok)
    logf("behaviour: the game's cue lookup, loader lock or package mounts are not the code the tools know: hod.sound "
         "answers false (its cues still play) and no sound bank is looked for in a package");
  return ok;
}
// guest reads (the lists and the banks may live above 0xE0000000: hodsnd::host) and calls for bh_soundfind.h
struct BhSndGuest {
  void* c;
  uint8_t* b;
  bool rd32(uint32_t a, uint32_t* v) {
    uint32_t h = hodsnd::host(a);
    if (!h || !gok(b, h, 4)) return false;
    *v = hodsnd::be32(b, a);
    return true;
  }
  bool call(uint32_t fn, uint32_t a1, uint32_t a2, uint64_t* r3) {
    uint64_t args[2] = {a1, a2};
    return hub::call(c, b, fn, args, 2, r3);
  }
};
// hod.sound's answer: is the cue the game will look up (the language swaps on the way: bhsnd::cue_as_played) in a
// loaded bank? 1 yes, 0 no, -1 not known (the code not as known, the loader busy for 4 ms, memory unreadable). Writes
// the name as looked up into the cue slot `at` (the caller writes the cue back before it plays). Under the loader's
// mutex: banks are added and freed only under it (8258FED8), so none goes while its method runs.
static int behaviour_cue_known(void* c, uint8_t* b, uint32_t at, const char* cue, bool stage) {
  if (!behaviour_snd_code_ok(b)) return -1;
  int tag_lang = -1, pre = 0;
  size_t tn = 0;
  if (bh::g_vlang_on.load(std::memory_order_relaxed) && bh::voice_name_tag(cue, &pre, &tn))
    tag_lang = bh::voice_lang_of(cue + pre, tn);
  char name[64];
  if (!bhsnd::cue_as_played(cue, stage, gc::rd(b, hodsnd::kVoiceJp) != 0, tag_lang, name, sizeof name)) return -1;
  memcpy(b + at, name, strlen(name) + 1);
  uint32_t mx = gc::rd(b, gc::kAudioQueue);   // (the loader's mutex handle)
  uint64_t wa[2] = {mx, 4}, r3 = 1;
  if (!mx || !hub::call(c, b, kBhFnWait, wa, 2, &r3)) return -1;
  if ((uint32_t)r3 != 0 && (uint32_t)r3 != 0x80) return -1;   // (0 taken, 0x80 taken after its owner ended; else busy)
  BhSndGuest g{c, b};
  int r = bhsnd::cue_in_banks(g, at);
  uint64_t ra[1] = {mx};
  hub::call(c, b, kBhFnRelease, ra, 1);
  return r;
}
// gh: the game's cue handle when the cue was played (82239218's and 82591818's r3: (gen << 16) | slot), else 0xFFFFFFFF
static int behaviour_game_sound_h(void* c, uint8_t* b, const char* cue, double x, double y, uint32_t* gh) {
  *gh = 0xFFFFFFFFu;
  uint32_t s = behaviour_sound_block(c, b);
  size_t n = strlen(cue);
  if (!s || n >= 64 || !std::isfinite(x) || !std::isfinite(y) || fabs(x) > 2e9 || fabs(y) > 2e9) return -1;
  int slot = -1;
  for (int i = 0; i < 16 && slot < 0; i++)
    if (!InterlockedCompareExchange(&g_bh_cue_slot[i], 1, 0)) slot = i;
  if (slot < 0) return -1;
  uint32_t at = s + 64u * (uint32_t)slot;
  // (no stage running, e.g. the menu event on Character Select: the game's own play by name 82591818(name, 0), as its
  //  select voice 823DC320 plays, without a position; -1 only with no cue slot free: it never looks the cue up, so a missing cue plays nothing and returns an index)
  char stage[8];
  bool menu = !behaviour_game_stage_name(b, stage, sizeof stage);
  // (true only for a cue a loaded bank has; a cue no loaded bank has would play nothing: it isn't played. Not known:
  //  played as before, answered false)
  int known = behaviour_cue_known(c, b, at, cue, !menu);
  if (!known) {
    InterlockedExchange(&g_bh_cue_slot[slot], 0);
    static volatile LONG absent;
    if (InterlockedIncrement(&absent) <= 8) logf("behaviour: sound cue %s: in no loaded sound bank, not played", cue);
    return 0;
  }
  memcpy(b + at, cue, n + 1);
  uint64_t args[4] = {at, (uint64_t)(int64_t)(int32_t)x, (uint64_t)(int64_t)(int32_t)y, 1}, r3 = 0;
  if (menu) args[1] = 0;
  bool ok = hub::call(c, b, menu ? kBhFnPlayByName : gc::kFnSoundAt, args, menu ? 2 : 4, &r3);
  InterlockedExchange(&g_bh_cue_slot[slot], 0);
  if (!ok) return -1;
  if ((int32_t)r3 != -1) {
    *gh = (uint32_t)r3;
    return known == 1 ? 1 : 0;
  }
  static volatile LONG missing;
  if (InterlockedIncrement(&missing) <= 8) logf("behaviour: sound cue %s: no cue slot free", cue);
  return 0;
}
static int behaviour_game_sound(void* c, uint8_t* b, const char* cue, double x, double y) {
  uint32_t gh;
  return behaviour_game_sound_h(c, b, cue, x, y, &gh);
}
// hod.stop_sound / hod.sound_playing (v0.45): the game's stop by cue handle 82591AB8(handle, fade) (-1 returns at once;
// fade 0 posts the immediate stop 0x00800002 / 0x80000000|2 with the handle through the sound queue 825CCDE0; 62 game
// callers, all fade 0, with handles they may already have lost) and its state test 82591BF0(handle) (825CEB68 under the
// cue mutex [0x82931704]: entry [0x8291CCD4] + (handle & 0xFFFF) * 868, its state only when the entry's u16 +4 equals
// (handle >> 16) & 0x7FFF; true for state bits 0x08 / 0x10 / 0x40). Never called with -1: 82591BF0(-1) scans every
// cue instead. Their first words checked once (2 not as the tools know them: no call, the answer "no call now")
static const uint32_t kBhFnSoundStop = 0x82591AB8, kBhFnSoundAlive = 0x82591BF0, kBhFnCueState = 0x825CEB68;
static volatile LONG g_bh_snd_stop_code;   // 0 not checked, 1 as the tools know it, 2 not
static bool behaviour_words_ok(uint8_t* b, uint32_t at, const uint32_t* w, uint32_t n) {
  for (uint32_t i = 0; i < n; i++)
    if (!gok(b, at + 4 * i, 4) || gc::rd(b, at + 4 * i) != w[i]) return false;
  return true;
}
static bool behaviour_snd_stop_ok(uint8_t* b) {
  LONG v = InterlockedCompareExchange(&g_bh_snd_stop_code, 0, 0);
  if (v) return v == 1;
  static const uint32_t kStop[] = {0x7D8802A6u, 0x9181FFF8u, 0x9421FE10u, 0x2F03FFFFu, 0x409A000Cu, 0x3860FFFFu};
  static const uint32_t kAlive[] = {0x7D8802A6u, 0x481C4AC1u, 0x9421FF80u, 0x2F03FFFFu, 0x419A0030u, 0x4803CF65u};
  static const uint32_t kState[] = {0x7D8802A6u, 0x48187B4Du, 0x9421FF80u, 0x7C7F1B78u, 0x2F03FFFFu, 0x409A000Cu};
  bool ok = behaviour_words_ok(b, kBhFnSoundStop, kStop, 6) && behaviour_words_ok(b, kBhFnSoundAlive, kAlive, 6) &&
            behaviour_words_ok(b, kBhFnCueState, kState, 6);
  InterlockedExchange(&g_bh_snd_stop_code, ok ? 1 : 2);
  if (!ok) logf("behaviour: the game's cue stop / cue state are not the code the tools know: hod.stop_sound and "
                "hod.sound_playing make no call");
  return ok;
}
static int behaviour_game_stop_sound(void* c, uint8_t* b, uint32_t gh) {
  if (gh == 0xFFFFFFFFu || !behaviour_snd_stop_ok(b)) return -1;
  uint64_t args[2] = {gh, 0};
  return hub::call(c, b, kBhFnSoundStop, args, 2) ? 1 : -1;
}
static int behaviour_game_sound_alive(void* c, uint8_t* b, uint32_t gh) {
  if (gh == 0xFFFFFFFFu || !behaviour_snd_stop_ok(b)) return -1;   // (-1 would ask "any cue playing?")
  uint64_t args[1] = {gh}, r3 = 0;
  if (!hub::call(c, b, kBhFnSoundAlive, args, 1, &r3)) return -1;
  return (uint32_t)r3 ? 1 : 0;
}
// The folders the game's HoD packages are in (bh_soundfind.h content_dirs: its --user_data_root's, else the exe
// folder's user). Host files only
static std::vector<std::wstring> behaviour_content_dirs() {
  std::vector<wchar_t> exe(32768);   // (heap: no big stack buffers in the proxy)
  DWORD en = GetModuleFileNameW(nullptr, exe.data(), (DWORD)exe.size());
  return bhsnd::content_dirs(bhsnd::user_root(GetCommandLineW(), en && en < exe.size() ? exe.data() : nullptr));
}
// Where a mod's bank is (bh_soundfind.h): -1 the game's data (D:, a game file or one the Mod Loader serves), else the
// number of the one HoD package that holds both its files. Looked for once (host files only), logged.
static int behaviour_bank_where(int k) {
  char name[48], rel[80];
  if (!bhsnd::bank_name(bh::g_banks[k].xsb, name, sizeof name)) return -1;
  bool game = false;
  std::wstring host;
#ifdef HOD_FEATURE_REDIRECTS
  snprintf(rel, sizeof rel, "data/sound/%s.xsb", name);
  game = redirects::game_file(rel, host);
  snprintf(rel, sizeof rel, "data/sound/%s.xwb", name);
  game = game && redirects::game_file(rel, host);
#endif
  if (game) return -1;
  std::vector<int> pk = bhsnd::bank_packages(behaviour_content_dirs(), name);
  if (pk.size() == 1) {
    logf("behaviour: sound bank %s: from package %02d (not a game file)", name, pk[0]);
    return pk[0];
  }
  if (pk.empty())
    logf("behaviour: sound bank %s: not a game file and in no HoD package: queued as %s (it may not load)", name,
         bh::g_banks[k].xsb);
  else
    logf("behaviour: sound bank %s: in %d packages (%02d and %02d): queued as %s", name, (int)pk.size(), pk[0], pk[1],
         bh::g_banks[k].xsb);
  return -1;
}
// a package's mount name ("DLC13") by the game's 8259B9C0; false when it isn't mounted
static bool behaviour_pkg_mount(void* c, uint8_t* b, int pkg, char* out, size_t n) {
  uint32_t table = gc::rd(b, kBhPkgTable);
  uint64_t args[2] = {table, (uint64_t)(uint32_t)pkg}, r3 = 0;
  if (!table || !hub::call(c, b, kBhFnPkgEntry, args, 2, &r3) || !(uint32_t)r3) return false;
  uint32_t h = hodsnd::host((uint32_t)r3);
  if (!h || !gok(b, h, 0x24, 1)) return false;
  size_t i = 0;
  for (; i < 0x24 && i + 1 < n && b[h + i]; i++) {
    char ch = (char)b[h + i];
    if (!((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9'))) return false;
    out[i] = ch;
  }
  out[i] = 0;
  return i > 0 && i < 0x24 && !b[h + i];
}
// After a player's update (the proxy's own calls, outside the engine's scope): every bank the mods asked for, queued
// once per audio queue (a stage) with the game's bank queue 82590680 (kind 1 xsb, 2 xwb) and kicked by 82590878; a
// bank in a mod's package from its mount (behaviour_bank_where, behaviour_pkg_mount). A bank not in the game's lists
// 10 s of stage time after it was queued is logged once (its cues play nothing; hod.sound answers false for them).
static SRWLOCK g_bh_bank_lk = SRWLOCK_INIT;
struct BhBank {
  bool looked = false, told = false, checked = false;
  int where = -1;          // (behaviour_bank_where)
  char path[2][64] = {};   // (as queued this queue: xsb, xwb; empty: not this queue)
  uint32_t mgr = 0;        // (the stage manager and its elapsed seconds when both were queued)
  float asked = 0;
};
static BhBank g_bh_bank[bh::kMaxBanks];
static void behaviour_banks_keep(void* c, uint8_t* b) {
  int n = bh::g_nbanks.load(std::memory_order_relaxed);
  if (!n || !TryAcquireSRWLockExclusive(&g_bh_bank_lk)) return;   // (another worker is at it: next update)
  static uint32_t queue, queued[bh::kMaxBanks];
  uint32_t cur = gc::rd(b, gc::kAudioQueue), s = cur ? behaviour_sound_block(c, b) : 0;
  if (!cur) queue = 0;
  if (cur && queue != cur) {
    queue = cur;
    memset(queued, 0, sizeof queued);
    for (int k = 0; k < n; k++) g_bh_bank[k].path[0][0] = g_bh_bank[k].path[1][0] = 0;
  }
  auto ok = [b](uint32_t a, uint32_t len) { return gok(b, a, len, 1); };
  hodsnd::Game<decltype(ok)> g{b, ok};
  uint32_t mgr = 0;
  float el = 0;
  bool running = g.stage_running(&mgr, &el);
  bool changed = false;
  for (int k = 0; s && k < n; k++) {
    BhBank& w = g_bh_bank[k];
    if (!w.looked) w.looked = true, w.where = behaviour_snd_code_ok(b) ? behaviour_bank_where(k) : -1;
    if (queued[k] == 3) {
      if (!w.told && !w.checked && running && mgr == w.mgr && el - w.asked > 10.0f) {   // (did it load?)
        w.checked = true;
        if (!g.in_list(hodsnd::kSbCap, hodsnd::kSbPtr, w.path[0]) || !g.in_list(hodsnd::kWbCap, hodsnd::kWbPtr, w.path[1]))
          w.told = true, logf("behaviour: sound bank %s did not load (not in the game's lists 10 s after it was queued): "
                              "its cues play nothing", w.path[0]);
      }
      continue;
    }
    if (!w.path[0][0]) {
      char mount[0x24], name[48];
      if (w.where < 0) {
        snprintf(w.path[0], 64, "%s", bh::g_banks[k].xsb);
        snprintf(w.path[1], 64, "%s", bh::g_banks[k].xwb);
      } else if (!behaviour_pkg_mount(c, b, w.where, mount, sizeof mount) ||
                 !bhsnd::bank_name(bh::g_banks[k].xsb, name, sizeof name) ||
                 snprintf(w.path[0], 64, "%s:\\data\\sound\\%s.xsb", mount, name) >= 64 ||
                 snprintf(w.path[1], 64, "%s:\\data\\sound\\%s.xwb", mount, name) >= 64) {
        w.path[0][0] = 0;
        queued[k] = 3;   // (not this queue)
        if (!w.told)
          w.told = true, logf("behaviour: sound bank %s: package %02d is not mounted: not loaded (its cues play nothing)",
                              bh::g_banks[k].xsb, w.where);
        continue;
      }
    }
    for (unsigned i = 0; i < 2; i++)
      if (!(queued[k] & (1u << i))) {
        memcpy(b + s + 0x400, w.path[i], strlen(w.path[i]) + 1);
        uint64_t args[3] = {s + 0x400, i + 1, 0}, r3 = 0;
        if (hub::call(c, b, gc::kFnBankQueue, args, 3, &r3) && (uint32_t)r3) queued[k] |= 1u << i, changed = true;
      }
    if (queued[k] == 3) w.mgr = running ? mgr : 0, w.asked = el;
  }
  if (changed) {
    uint64_t args[1] = {0};
    hub::call(c, b, gc::kFnBankKick, args, 1);
    for (int k = 0; k < n; k++)
      logf("behaviour: sound bank %s queued (mask %u, 3 = both files)", g_bh_bank[k].path[0][0] ? g_bh_bank[k].path[0] :
           bh::g_banks[k].xsb, queued[k]);
  }
  ReleaseSRWLockExclusive(&g_bh_bank_lk);
}
// ---- the behaviour engine's strikes, guard boxes and enemy centres (behaviour/bh_strike.h; plan parts G, H)
// Strikes: shieldrod.h's hit/area_hit colliders (the game's alloc 825FC4B0, init 82481D60, its own vtable copy whose
// prepare +0x1C and attack +0x24 are the hub thunks "behaviour"/"strike_prepare" and "strike_attack", submit
// 82484180), tagged "BHSK" at +0x190 with the strike's slot/generation at +0x184, its owner at +0x194 and its life
// (seconds, float) at +0x198. The collision lock (hubcore.h) is implied with them (kSpecs: behaviour_strike_when).
// Familiars G11: a strike with a target keeps the target enemy's game handle at +0x19C and min_y (float) at +0x1B0 and
// is not submitted when made: its prepare re-centres it on the target's box (bh_boxes.h aim) and submits then, or
// waits (its life) while no box of the target meets it.
constexpr uint32_t kBhStrikeTag = 0x4248534B;   // "BHSK"
static uint32_t behaviour_strike_one(void* c, uint8_t* b, const bh::StrikeReq& q, float x, float y, int hw, int hh,
                                     bool submit) {
  if (!std::isfinite(x) || !std::isfinite(y) || fabsf(x) > 1e7f || fabsf(y) > 1e7f || hw <= 0 || hh <= 0 ||
      !(q.ally ? q.power < 0 && q.power >= -1e6f : q.power > 0) || !gc::in_stage(b, x, y))
    return 0;   // (G5: an ally strike's power is negative: the game's player heal record, Uranus+Unicorn's)
  uint32_t heap = gc::rd(b, gc::kColliderHeap), prepare = hub::thunk("behaviour", "strike_prepare"),
           attack = hub::thunk("behaviour", "strike_attack");
  if (!prepare || !attack) {
    static volatile LONG once;
    if (!InterlockedExchange(&once, 1)) logf("behaviour: the strike methods have no guest address: no strikes");
    return 0;
  }
  if (!heap || !hubcore::block_ok(b, gc::kColliderVtable, 0x90)) return 0;
  uint64_t aa[3] = {heap, gc::kColliderBytes, 0}, h = 0;
  if (!hub::call(c, b, gc::kFnColliderAlloc, aa, 3, &h) || !h ||
      !hubcore::gzero(b, (uint32_t)h, gc::kColliderBytes))
    return 0;
  uint32_t col = (uint32_t)h, tbl = col + gc::kColliderTable;
  uint64_t ai[4] = {col, 0, gc::rd(b, q.owner + 4), 12};
  hub::call(c, b, gc::kFnColliderInit, ai, 4);
  if (!hubcore::gcopy(b, tbl, gc::kColliderVtable, 0x90)) {
    hubcore::wr8(b, col + 0x17, 1);   // (initialised but not ours: marked dead)
    return 0;
  }
  gc::wr(b, col, tbl);
  gc::wr(b, tbl + 0x1C, prepare), gc::wr(b, tbl + 0x24, attack);
  gc::wr(b, tbl + 0x78, gc::kFnSlotFree), gc::wr(b, tbl + 0x80, gc::kFnSlotFree);
  gc::wrf(b, col + 0x2C, x), gc::wrf(b, col + 0x30, y), gc::wrf(b, col + 0x44, 0), gc::wrf(b, col + 0x48, 0);
  gc::wrf(b, col + 0x110, q.power);
  gc::wrf(b, col + 0x114, q.repeat);   // (the game's repeat-hit window; immunity keys owner/type/byte +0x9F)
  if (q.key >= 0 && q.key <= bh::kStrikeKeyMax) hubcore::wr8(b, col + 0x9F, bh::strike_key_byte(q.key));
  gc::wr(b, col + 0xB0, (gc::rd(b, col + 0xB0) & 0xC0000000u) | 2 | 0x40 | (q.elements & 0xFFE0));
  gc::wr(b, col + 0x180, 0xFF), gc::wr(b, col + 0x184, q.packed), gc::wr(b, col + 0x190, kBhStrikeTag);
  gc::wr(b, col + 0x194, q.owner), gc::wrf(b, col + 0x188, 0), gc::wr(b, col + 0x18C, 0);
  gc::wrf(b, col + 0x198, q.life);
  gc::wr(b, col + 0x1A0, (uint32_t)-hw), gc::wr(b, col + 0x1A4, (uint32_t)-hh);
  gc::wr(b, col + 0x1A8, (uint32_t)hw), gc::wr(b, col + 0x1AC, (uint32_t)hh);
  gc::wr(b, col + 0x19C, q.target ? gc::rd(b, q.target + 4) : 0), gc::wrf(b, col + 0x1B0, q.min_y);
  if (q.target) {   // (G11: its +0x10 step aims and submits, B-strike-submit-race; without that thunk, the prepare)
    if (uint32_t step = hub::thunk("behaviour", "strike_step")) {
      gc::wr(b, tbl + 0x10, step);
      static volatile LONG once;
      if (!InterlockedExchange(&once, 1)) logf("behaviour: target strikes submit in their +0x10 step (before the enemies' queries)");
    }
    return col;
  }
  if (submit) gc::submit_area(c, b, col);   // (now: enemies read the lists in their own update)
  return col;
}
static int behaviour_game_strike(void* c, uint8_t* b, const bh::StrikeReq& q) {
  if (!q.owner || !gc::is_player(b, q.owner)) return 0;
  if (q.target && (q.regions || !hubcore::guest_object(q.target) || !gc::rd(b, q.target + 4))) return 0;
  if (!q.regions) return behaviour_strike_one(c, b, q, q.x, q.y, q.hw, q.hh, true) ? 1 : 0;
  // (shieldrod.h's area_hit: clipped to the stage, one copy per collision region it touches)
  float width, height;
  if (!gc::stage_size(b, &width, &height)) return 0;
  float left = (std::max)(0.0f, q.x - q.hw), top = (std::max)(0.0f, q.y - q.hh);
  float right = (std::min)(width - 1, q.x + q.hw), bottom = (std::min)(height - 1, q.y + q.hh);
  if (!(right - left >= 2) || !(bottom - top >= 2)) return 0;
  int count = 0;
  uint32_t regions = gc::get(b, gc::F::stage_world_cells, gc::global(b, gc::G::stage_world));
  auto emit = [&](float x, float y) {
    uint32_t col = behaviour_strike_one(c, b, q, x, y, (std::max)(1, (int)((right - left) * .5f)),
                                        (std::max)(1, (int)((bottom - top) * .5f)), false);
    if (!col) return;
    gc::wr(b, col + 0x1A0, (uint32_t)(int32_t)std::ceil(left - x)), gc::wr(b, col + 0x1A4, (uint32_t)(int32_t)std::ceil(top - y));
    gc::wr(b, col + 0x1A8, (uint32_t)(int32_t)std::floor(right - x)), gc::wr(b, col + 0x1AC, (uint32_t)(int32_t)std::floor(bottom - y));
    gc::submit_area(c, b, col);
    count++;
  };
  if (regions < 0x10000) return emit((left + right) * .5f, (top + bottom) * .5f), count;
  bool seen[256] = {};
  unsigned columns = (unsigned)(width / 16);
  for (unsigned y = (unsigned)top / 16; y <= (unsigned)bottom / 16; y++)
    for (unsigned x = (unsigned)left / 16; x <= (unsigned)right / 16; x++) {
      unsigned region = hubcore::rd16(b, regions + 2 * (y * columns + x)) >> 8;
      if (seen[region]) continue;
      seen[region] = true;
      emit(std::clamp((float)(x * 16 + 8), left, right), std::clamp((float)(y * 16 + 8), top, bottom));
    }
  return count;
}
// Guard boxes: the held shield's guard rectangle at its registration (823C4C40 from the guard helper 8244B5B4,
// flags 0x80000010, vtable 0x821E10C0, as shieldrod.h's guard_shape), kept per player relative to its position with
// the facing it was seen at
struct BehaviourGuard {
  uint32_t owner, gen;
  float rel[4];
  int dir;
};
static BehaviourGuard g_bh_guard[16];
static SRWLOCK g_bh_guard_lk = SRWLOCK_INIT;
static void behaviour_guard_seen(uint8_t* b, uint32_t handle, const float bd[4]) {
  for (int i = 0; i < 4; i++)
    if (!std::isfinite(bd[i])) return;
  float w = bd[2] - bd[0], h = bd[3] - bd[1];
  uint32_t owner = gc::entity_of(b, handle), pl = owner && gc::is_player(b, owner) ? gc::player_of(b, owner) : 0;
  if (!pl || w <= 0 || h <= 0 || w > 256 || h > 256) return;
  float x = gc::getf(b, gc::F::player_centre_x, owner), y = gc::getf(b, gc::F::player_centre_y, owner);
  uint32_t gen = bh::g_stage_gen.load(std::memory_order_relaxed);
  AcquireSRWLockExclusive(&g_bh_guard_lk);
  BehaviourGuard* e = nullptr;
  for (BehaviourGuard& g : g_bh_guard)
    if (g.owner == owner || (!e && (!g.owner || g.gen != gen))) e = &g;
  if (e) *e = {owner, gen, {bd[0] - x, bd[1] - y, bd[2] - x, bd[3] - y}, gc::get(b, gc::F::player_ctrl_facing_left, pl) ? -1 : 1};
  ReleaseSRWLockExclusive(&g_bh_guard_lk);
}
static bool behaviour_game_guard_box(uint8_t* b, uint32_t p, double out[4]) {
  uint32_t pl = gc::is_player(b, p) ? gc::player_of(b, p) : 0;
  if (!pl || gc::rd(b, pl + 0x2F0) >= 2) return false;   // (no guard hand now)
  uint32_t gen = bh::g_stage_gen.load(std::memory_order_relaxed);
  BehaviourGuard g = {};
  AcquireSRWLockShared(&g_bh_guard_lk);
  for (const BehaviourGuard& e : g_bh_guard)
    if (e.owner == p && e.gen == gen) g = e;
  ReleaseSRWLockShared(&g_bh_guard_lk);
  if (!g.owner) return false;
  float r[4] = {g.rel[0], g.rel[1], g.rel[2], g.rel[3]};
  if ((gc::get(b, gc::F::player_ctrl_facing_left, pl) ? -1 : 1) != g.dir) {   // (turned since: mirrored, as held_shield_bounds)
    float l = r[0];
    r[0] = -r[2], r[2] = -l;
  }
  float x = gc::getf(b, gc::F::player_centre_x, p), y = gc::getf(b, gc::F::player_centre_y, p);
  if (!std::isfinite(x) || !std::isfinite(y)) return false;
  out[0] = r[0] + x, out[1] = r[1] + y, out[2] = r[2] + x, out[3] = r[3] + y;
  return true;
}
// Enemy centres: each enemy shape's own centre getter at its registration, inside the collision lock (shieldrod.h's
// target_shape / observe_target / closest_enemy), seen in the last 250 ms
struct BehaviourTarget {
  uint32_t handle;
  float x, y;
  uint64_t seen;
};
static BehaviourTarget g_bh_targets[512];
static SRWLOCK g_bh_target_lk = SRWLOCK_INIT;   // (a leaf lock: taken under the collision lock)
static void behaviour_target_seen(uint8_t* b, uint32_t handle, float x, float y) {
  uint32_t o = gc::entity_of(b, handle);
  if (!o || !gc::is_enemy(b, o) || (gc::get(b, gc::F::entity_kind, o) & 0x1A) || !std::isfinite(x) || !std::isfinite(y)) return;
  uint64_t now = GetTickCount64();
  AcquireSRWLockExclusive(&g_bh_target_lk);
  BehaviourTarget* oldest = &g_bh_targets[0];
  bool done = false;
  for (int i = 0; i < 512 && !done; i++) {
    BehaviourTarget& t = g_bh_targets[i];
    if (t.handle == handle || !t.handle) t = {handle, x, y, now}, done = true;
    else if (t.seen < oldest->seen) oldest = &t;
  }
  if (!done) *oldest = {handle, x, y, now};
  ReleaseSRWLockExclusive(&g_bh_target_lk);
}
static bool behaviour_game_nearest_enemy(uint8_t* b, double x, double y, double r, uint32_t* enemy, double* ex,
                                         double* ey) {
  uint64_t now = GetTickCount64();
  double best = r * r;
  bool found = false;
  AcquireSRWLockExclusive(&g_bh_target_lk);
  for (BehaviourTarget& t : g_bh_targets) {
    if (!t.handle || now - t.seen > 250) continue;
    uint32_t o = gc::entity_of(b, t.handle);
    if (!o || !gc::is_enemy(b, o) || gc::get(b, gc::F::enemy_dead, o)) {
      t = {};
      continue;
    }
    double d = (t.x - x) * (t.x - x) + (t.y - y) * (t.y - y);
    if (std::isfinite(d) && d <= best) best = d, *ex = t.x, *ey = t.y, *enemy = o, found = true;
  }
  ReleaseSRWLockExclusive(&g_bh_target_lk);
  return found;
}
// Familiars G3 (hod.enemy_boxes): bh_boxes.h's table, filled by behaviour_target_shape below; an enemy whose object is
// gone, is not an enemy now or is dead (+0x17) is left out
static bool behaviour_box_alive(uint8_t* b, uint32_t handle) {
  uint32_t o = gc::entity_of(b, handle);
  return o && gc::is_enemy(b, o) && !(gc::get(b, gc::F::entity_kind, o) & 0x1A) && !gc::get(b, gc::F::enemy_dead, o);
}
static int behaviour_game_enemy_boxes(uint8_t* b, double x, double y, double hw, double hh, uint32_t only,
                                      bh::EnemyBox* out, int max) {
  if (max <= 0 || !std::isfinite(x) || !std::isfinite(y) || !(hw >= 0) || !(hh >= 0)) return 0;
  uint32_t only_handle = 0;
  if (only) {
    if (!hubcore::guest_object(only) || !(only_handle = gc::rd(b, only + 4))) return 0;
  }
  bhbox::Box got[64];
  int n = bhbox::query((float)x, (float)y, (float)hw, (float)hh, only_handle, GetTickCount64(), got, (std::min)(max, 64),
                       [b](uint32_t h) { return behaviour_box_alive(b, h); });
  for (int i = 0; i < n; i++) {
    const bhbox::Box& s = got[i];
    out[i] = {gc::entity_of(b, s.handle), s.bd.x0, s.bd.y0, s.bd.x1, s.bd.y1, (uint8_t)s.bd.kind, (uint8_t)s.guard, s.part};
  }
  return n;
}
// ---- the behaviour mods' own enemies (behaviour/bh_enemies.h; plan COTM_ENEMIES_BEHAVIOUR_PLAN.md parts A, B, F)
// A declared enemy is a DLC module clone at a clone slot. Its exe stand-in's constructor 82250B78 (r3 the stand-in)
// loads the module, calls its factory and keeps the module object at stand-in +62424 (ENEMY_AI.md "Stand-in fields");
// every call into the module then goes through the module object's vtable (obj+0, 309 slots, ENEMY_DLLS layout).
// After the constructor, an object whose vtable lies in a declared slot gets a copy of that vtable (one per
// declaration, in the hub block "behaviour-enemies") whose s7 think (+28) is the hub thunk "behaviour"/"enemy_think";
// every other slot keeps the module's own function. The thunk runs the declaring mod's think handlers beside the
// template's think (after it) or instead of it; while the enemy is dying (stand-in +466) or the module asked to die
// (+64) the template's think always runs (its death). Nothing in the module or the exe is written but the object's
// own vtable pointer.
// Parts B + F, spec v0.30: the copy's other slots become thunks only where the declaration needs them: s2 setup +8,
// s3 activation +12, s32 died +128 (the moments setup, activate, died: when the declaration or its template has
// field lines there), s103 +412 (bank: the name sits in the same block, after the copies). The setup and activate
// lines run again at the object's first think (the constructor may call s2/s3 before the copy is given). Per object: the
// death sequence (at the first think after its death starts: the dying event's ticks, during which the template's
// think waits and the mod's think runs) and a hit absorb (the declaring mod's hurt answer: the template's hit flag
// cleared before its next think, so its hit reaction never starts). Template lines, recipes and reads apply only while
// the clone's think is the named template's (its rva and code words, checked when the copy is made). A mod that is
// off: the template's own code only.
// Parts C + D: preload lines are asked of the game (8248A690, the constructor's own preload of a request) right after
// the constructor, for each new object; hod.enemy_shot appends a request to the module object's list +0x1C8 as the
// templates do (cotm_common.h NewRequest / FillShot), which the exe fires at its next drain; shot lines: the shot
// constructor 8248DB90 (r3 the exe wrapper, module object at +0x180) gives a declared shot's module object a vtable
// copy (in the same block, at its declaration's place) whose s9 update (+36) is the thunk "behaviour"/"shot_think".
static double& behaviour_f1(void* c);   // (the f1 register of a context: below)
constexpr uint32_t kBhModuleObjAt = 62424, kBhVtSlots = 309, kBhVtBytes = 4 * kBhVtSlots, kBhThinkAt = 28;
constexpr uint32_t kBhSetupAt = 8, kBhActivateAt = 12, kBhDiedAt = 128, kBhBankAt = 412;
constexpr uint32_t kBhFnShotPreload = 0x8248A690;   // (category, id): one shot's resources (ENEMY_AI.md §2.2)
// The shot preload's first words, checked once (v0.45; the preload lines and hod.preload_shot): its category 0-11
// switch has the same numbers as the skill factory 82487EF8's kinds (the same index limits per kind, the same DLC
// registry fallback 82486AB0); an id a category lacks goes to the DLC registry 8248D998, else nothing is loaded
static volatile LONG g_bh_preload_code;   // 0 not checked, 1 as the tools know it, 2 not
static bool behaviour_preload_ok(uint8_t* b) {
  LONG v = InterlockedCompareExchange(&g_bh_preload_code, 0, 0);
  if (v) return v == 1;
  static const uint32_t kPre[] = {0x7D8802A6u, 0x482CC029u, 0x9421FF90u, 0x7C7D1B78u, 0x7C9E2378u, 0x38600000u};
  bool ok = behaviour_words_ok(b, kBhFnShotPreload, kPre, 6);
  InterlockedExchange(&g_bh_preload_code, ok ? 1 : 2);
  if (!ok) logf("behaviour: the game's shot preload is not the code the tools know: no shot preloads are asked");
  return ok;
}
constexpr int kBhEnemyCopies = 48;   // (48 x 1236 bytes of copies + 48 x 32 of bank names fit the hub's 64 KB block)
constexpr uint32_t kBhBankBytes = 32, kBhEnemyBlock = kBhEnemyCopies * (kBhVtBytes + kBhBankBytes);
static_assert(kBhEnemyCopies >= bh::kMaxEnemyDecls && kBhEnemyBlock <= 0x10000, "one copy and bank name per declaration");
static_assert(sizeof(bh::EnemyOptions::bank) == kBhBankBytes, "the bank name's room");
// Shot copies (2026-12-01, the scripted CotM crash): a shot module's vtable is longer than an enemy's (356 slots on the
// DLL shot modules; the game deletes a shot through slot 355, its deleting destructor, and the contact path calls 310
// and 351). The copy covers the template's whole vtable (vt_slots, template JSON; 356 for a shot without a template),
// at most kBhShotVtMax slots, in two blocks of their own (24 declarations each: 48 x 1536 bytes don't fit one 64 KB
// block). A vtable that looks longer than its copy (behaviour_vt_fits) gets no copy: the object keeps its own vtable.
constexpr uint32_t kBhShotVtDefault = 356, kBhShotVtMax = 384, kBhShotCopyBytes = 4 * kBhShotVtMax;   // (gen_enemy_templates VT_SLOTS_MAX)
constexpr int kBhShotsPerBlock = 24;
constexpr uint32_t kBhShotBlock = (uint32_t)kBhShotsPerBlock * kBhShotCopyBytes;
static_assert(2 * kBhShotsPerBlock >= bh::kMaxEnemyDecls && kBhShotBlock <= 0x10000, "one shot copy per declaration");
// A declaration's copy length in bytes: an enemy's fixed 309 slots, a shot's template vt_slots (0: none known)
static uint32_t behaviour_vt_bytes(const bh::EnemyDecl& decl) {
  if (!decl.shot) return kBhVtBytes;
  uint32_t n = decl.o.tmpl ? bhtmpl::kTemplates[decl.o.tmpl].vt_slots : kBhShotVtDefault;
  return n && n <= kBhShotVtMax ? 4 * n : 0;
}
// Whether the vtable at vt ends within `bytes`: false when the word just past it points into the same module image at
// or above the lowest of the vtable's own in-image function pointers (code: one more slot the copy would lack). The
// vtables measured end with a word that is no code pointer; a template whose vt_slots is too small becomes a log line.
static bool behaviour_vt_fits(uint8_t* b, uint32_t vt, uint32_t bytes) {
  if (!hubcore::block_ok(b, vt, bytes + 4)) return false;
  uint32_t img = vt & 0xFFF00000u, low = 0xFFFFFFFFu;
  for (uint32_t k = 0; k < bytes; k += 4) {
    uint32_t w = gc::rd(b, vt + k);
    if ((w & 0xFFF00000u) == img && w > vt && w < low) low = w;   // (the image's code lies after its vtables)
  }
  uint32_t next = gc::rd(b, vt + bytes);
  return low == 0xFFFFFFFFu || (next & 0xFFF00000u) != img || next < low;
}
static void behaviour_vt_short_log(const bh::EnemyDecl& decl, int d, uint32_t vt, uint32_t bytes) {
  static volatile LONG said[bh::kMaxEnemyDecls];
  if (d >= 0 && d < bh::kMaxEnemyDecls && !InterlockedExchange(&said[d], 1))
    logf("behaviour: %s %s (slot %08X): its vtable %08X looks longer than the %u slots copied: no copy (the module's own "
         "code; the template's vt_slots is wrong)", decl.shot ? "shot" : "enemy", decl.id, (unsigned)decl.slot,
         (unsigned)vt, (unsigned)(bytes / 4));
}
struct BhEnemyCopy {
  uint32_t orig_vt, copy, orig_think;   // (copy 0: none yet)
  uint32_t orig_setup, orig_activate, orig_died;   // (the module's own s2, s3, s32)
  bool tmpl_ok;   // no template named, or the clone's think is the named template's: its template lines apply
  uint32_t orig_end_now;   // (shots whose template has an end_now slot: the module's own; 0 none)
};
static BhEnemyCopy g_bh_enemy_copy[bh::kMaxEnemyDecls];
static SRWLOCK g_bh_enemy_lk = SRWLOCK_INIT;   // (g_bh_enemy_copy and g_bh_enemy_map)
// module object -> stand-in and its per-object state (written by the constructor hook; each use checks stand-in
// +62424 still names the object)
constexpr int kBhEnemyMap = 512;
struct BhEnemyState {
  uint32_t obj, standin;
  int32_t death_left;   // ticks left of its death sequence
  bool death_asked;     // the dying event ran (once per object)
  bool setup_done;      // the setup / activate lines ran at its first think
  bool absorb;          // the next think clears the template's hit flag first
  bool death_beside;    // (part E, B1) the dying answer's template = "beside"
};
static BhEnemyState g_bh_enemy_map[kBhEnemyMap];
static bool behaviour_enemy_pair_ok(uint8_t* b, uint32_t obj, uint32_t standin) {
  return obj && standin && hubcore::block_ok(b, standin + kBhModuleObjAt, 4) && gc::rd(b, standin + kBhModuleObjAt) == obj &&
         gc::is_enemy(b, standin);
}
static void behaviour_enemy_map_put(uint8_t* b, uint32_t obj, uint32_t standin) {   // (under g_bh_enemy_lk)
  uint32_t h = (obj >> 2) * 2654435761u % kBhEnemyMap;
  int pick = -1;
  for (int i = 0; i < 16; i++) {
    int s = (int)((h + (uint32_t)i) % kBhEnemyMap);
    if (g_bh_enemy_map[s].obj == obj) {
      pick = s;
      break;
    }
    if (pick < 0 && (!g_bh_enemy_map[s].obj || !behaviour_enemy_pair_ok(b, g_bh_enemy_map[s].obj, g_bh_enemy_map[s].standin)))
      pick = s;
  }
  if (pick < 0) pick = (int)(h % kBhEnemyMap);   // (16 live pairs in one run: the oldest guess is dropped)
  g_bh_enemy_map[pick] = {obj, standin, 0, false, false, false};   // (a constructor: a new enemy, its state anew)
}
// The live entry of obj, or -1 (under g_bh_enemy_lk, shared or exclusive)
static int behaviour_enemy_map_find(uint8_t* b, uint32_t obj) {
  uint32_t h = (obj >> 2) * 2654435761u % kBhEnemyMap;
  for (int i = 0; i < 16; i++) {
    int s = (int)((h + (uint32_t)i) % kBhEnemyMap);
    if (g_bh_enemy_map[s].obj == obj) return behaviour_enemy_pair_ok(b, obj, g_bh_enemy_map[s].standin) ? s : -1;
  }
  return -1;
}
// The declaration whose vtable copy is vt (a module object's obj+0), or -1; its copy entry in *out (under g_bh_enemy_lk)
static int behaviour_enemy_copy_of(uint32_t vt, BhEnemyCopy* out) {
  for (int d = 0; d < bh::g_nenemy_decls && d < bh::kMaxEnemyDecls; d++)
    if (g_bh_enemy_copy[d].copy && g_bh_enemy_copy[d].copy == vt) {
      if (out) *out = g_bh_enemy_copy[d];
      return d;
    }
  return -1;
}
static bool behaviour_enemy_mod_off(int d) {
  return bh::g_enemy_decls[d].mod >= bh::g_nmods || bh::g_mods[bh::g_enemy_decls[d].mod]->mod.off.load();
}
// --- spec v0.30: field lines, the template match and the catalogued reads ------------------------------------------
// A small access's own bytes (1-64): the aligned words at its two ends readable (one SEH read each). Not
// hubcore::block_ok, which refuses fewer than 4 or more than 4096 bytes (the old floor_walker's 0x44A8-byte and the
// 1-byte checks went through it and never wrote).
static bool behaviour_field_ok(uint8_t* b, uint32_t a, uint32_t n) {
  return n >= 1 && n <= 64 && !hubcore::off_limits(a, n) && hubcore::readable4(b, a & ~3u) &&
         hubcore::readable4(b, (a + n - 1) & ~3u);
}
// Where field f's elements start in module object obj: obj, or the guest pointer at obj + f.pointer (read now; false
// when it is 0 or can't be read)
static bool behaviour_field_base(uint8_t* b, uint32_t obj, const bhtmpl::EnemyFieldGen& f, uint32_t* base) {
  *base = obj;
  if (f.pointer < 0) return true;
  if (!behaviour_field_ok(b, obj + (uint32_t)f.pointer, 4)) return false;
  *base = gc::rd(b, obj + (uint32_t)f.pointer);
  return *base != 0;
}
static uint32_t behaviour_field_at(const bhtmpl::EnemyFieldGen& f, uint32_t base, int i) {
  return f.array_count ? base + (uint32_t)i * f.stride + f.at : base + f.at + (uint32_t)i * bhtmpl::kTypeSize[f.type];
}
// An integer element's raw bits (zero-extended) and its value as its type reads it (signed types sign-extended)
static uint32_t behaviour_field_raw(uint8_t* b, uint32_t a, uint8_t ty) {
  uint32_t sz = bhtmpl::kTypeSize[ty];
  return sz == 1 ? hubcore::rd8(b, a) : sz == 2 ? hubcore::rd16(b, a) : gc::rd(b, a);
}
static int64_t behaviour_field_int(uint32_t raw, uint8_t ty) {
  switch (ty) {
    case bhtmpl::FT_I8: return (int8_t)raw;
    case bhtmpl::FT_I16: return (int16_t)raw;
    case bhtmpl::FT_I32: return (int32_t)raw;
    default: return raw;
  }
}
static void behaviour_field_put(uint8_t* b, uint32_t a, uint8_t ty, uint32_t raw) {
  uint32_t sz = bhtmpl::kTypeSize[ty];
  if (sz == 1) hubcore::wr8(b, a, (uint8_t)raw);
  else if (sz == 2) hubcore::wr16(b, a, (uint16_t)raw);
  else gc::wr(b, a, raw);
}
// One line on module object obj (a template's, a recipe's or the mod's): set / or / clear one element at a time, a
// byte copy as one write of the whole run, copy + k as one scalar write. An element whose bytes are refused skips the
// rest of that line.
static void behaviour_field_line(uint8_t* b, uint32_t obj, const bh::FieldLine& l) {
  const bhtmpl::EnemyFieldGen& f = bhtmpl::kFields[l.field];
  uint32_t base = 0, sz = bhtmpl::kTypeSize[f.type];
  if (!behaviour_field_base(b, obj, f, &base)) return;
  if (l.op == bhtmpl::FOP_COPY) {   // (whole non-array fields of the same type and count: the parser's rule)
    const bhtmpl::EnemyFieldGen& s = bhtmpl::kFields[l.src];
    uint32_t sbase = 0;
    if (l.src >= bhtmpl::kNumFields || !behaviour_field_base(b, obj, s, &sbase)) return;
    uint32_t da = base + f.at, sa = sbase + s.at, n = sz * f.count;
    if (!l.nvals) {
      if (behaviour_field_ok(b, da, n) && behaviour_field_ok(b, sa, n)) hubcore::gcopy(b, da, sa, n);
      return;
    }
    if (!behaviour_field_ok(b, da, sz) || !behaviour_field_ok(b, sa, sz)) return;
    if (f.type == bhtmpl::FT_F32) gc::wrf(b, da, (float)((double)gc::rdf(b, sa) + l.vals[0]));
    else behaviour_field_put(b, da, f.type, (uint32_t)(behaviour_field_int(behaviour_field_raw(b, sa, s.type), s.type) + (int64_t)l.vals[0]));
    return;
  }
  for (int i = l.first; i <= l.last; i++) {
    uint32_t a = behaviour_field_at(f, base, i);
    if (!behaviour_field_ok(b, a, sz)) return;
    double v = l.nvals > 1 ? l.vals[i - l.first] : l.vals[0];
    if (f.type == bhtmpl::FT_F32) {
      gc::wrf(b, a, (float)v);
      continue;
    }
    uint32_t x = (uint32_t)(int64_t)v;
    if (l.op == bhtmpl::FOP_OR) x = behaviour_field_raw(b, a, f.type) | x;
    else if (l.op == bhtmpl::FOP_CLEAR) x = behaviour_field_raw(b, a, f.type) & ~x;
    behaviour_field_put(b, a, f.type, x);
  }
}
static bool behaviour_field_runs(const bh::FieldLine& l, uint8_t moment, uint8_t side) {
  return l.moment == moment && (side == bhtmpl::FS_BOTH || l.side == bhtmpl::FS_BOTH || l.side == side);
}
// Whether declaration d has lines at moment (its template's own lines included): the thunk choice
static bool behaviour_fields_have(const bh::EnemyDecl& d, uint8_t moment) {
  if (d.o.tmpl) {
    const bhtmpl::EnemyTemplateGen& T = bhtmpl::kTemplates[d.o.tmpl];
    for (int i = T.first_line; i < T.first_line + T.nlines; i++)
      if (bhtmpl::kLines[i].moment == moment) return true;
  }
  for (int i = 0; i < d.nfields && i < bh::kMaxFieldLines; i++)
    if (d.fields[i].moment == moment) return true;
  return false;
}
// apply_fields (spec v0.30 C): the lines of one moment (and side) on declaration d's module object obj: the template's
// own lines first (only while it matches), then the mod's in markup order (a template field's only while it matches;
// base-catalogue lines always). Nothing while the mod is off. Lock-free: the lines are fixed after load.
static void behaviour_apply_fields(uint8_t* b, uint32_t obj, int d, bool tmpl_ok, uint8_t moment, uint8_t side) {
  if (d < 0 || d >= bh::g_nenemy_decls || behaviour_enemy_mod_off(d)) return;
  const bh::EnemyDecl& decl = bh::g_enemy_decls[d];
  if (decl.o.tmpl && tmpl_ok) {
    const bhtmpl::EnemyTemplateGen& T = bhtmpl::kTemplates[decl.o.tmpl];
    for (int i = T.first_line; i < T.first_line + T.nlines; i++)
      if (behaviour_field_runs(bhtmpl::kLines[i], moment, side)) behaviour_field_line(b, obj, bhtmpl::kLines[i]);
  }
  for (int i = 0; i < decl.nfields && i < bh::kMaxFieldLines; i++) {
    const bh::FieldLine& l = decl.fields[i];
    if (!behaviour_field_runs(l, moment, side)) continue;
    if (!tmpl_ok && (!bh::field_is_base(l.field) || (l.op == bhtmpl::FOP_COPY && !bh::field_is_base(l.src)))) continue;
    behaviour_field_line(b, obj, l);
  }
}
// A shot's recipe (spec v0.30 E): its lines on module object obj, in order
static void behaviour_run_recipe(uint8_t* b, uint32_t obj, int r) {
  if (r < 0 || r >= bhtmpl::kNumRecipes) return;
  const bhtmpl::EnemyRecipeGen& R = bhtmpl::kRecipes[r];
  for (int i = R.first_line; i < R.first_line + R.nlines && i < bhtmpl::kNumLines; i++) behaviour_field_line(b, obj, bhtmpl::kLines[i]);
}
// Template t matches a clone at slot whose think (s7; a shot's s9 update) is at guest address think: the think at the
// template's rva and its first 8 code words the template's (each lis/addis, opcode 15, compared without its
// immediate: the loader relocates those). *why: 1 another rva, 2 other words.
static bool behaviour_tmpl_match(uint8_t* b, uint32_t slot, uint32_t think, int t, int* why) {
  const bhtmpl::EnemyTemplateGen& T = bhtmpl::kTemplates[t];
  *why = 1;
  if (think - slot != T.think) return false;
  *why = 2;
  if (!hubcore::block_ok(b, think, 32)) return false;
  for (int i = 0; i < 8; i++) {
    uint32_t want = T.words[i], m = (want >> 26) == 15 ? 0xFFFF0000u : 0xFFFFFFFFu;
    if ((gc::rd(b, think + 4u * (uint32_t)i) & m) != (want & m)) return false;
  }
  *why = 0;
  return true;
}
static void behaviour_tmpl_mismatch_log(const char* what, const bh::EnemyDecl& decl, uint32_t think, int why) {
  const bhtmpl::EnemyTemplateGen& T = bhtmpl::kTemplates[decl.o.tmpl];
  if (why == 1)
    logf("behaviour: %s %s: its think is at +%X, not template %s's (+%X): its template lines, recipes and reads are off",
         what, decl.id, (unsigned)(think - decl.slot), T.name, (unsigned)T.think);
  else
    logf("behaviour: %s %s: its think's code is not template %s's: its template lines, recipes and reads are off", what,
         decl.id, T.name);
}
// A catalogued read (spec v0.30 D, bh_fields.h tmpl_field_code) on declaration d's module object obj: a field of its
// template (while it matches) or base (a shot's: only while its template matches), or a sign. false: nil.
static bool behaviour_tmpl_field_read(uint8_t* b, uint32_t obj, int d, bool tmpl_ok, int code, double* out) {
  if (!bh::tmpl_field_code_ok(code) || d < 0 || d >= bh::g_nenemy_decls) return false;
  const bh::EnemyDecl& decl = bh::g_enemy_decls[d];
  int row = (code - bh::kTmplFieldCode) / 64, elem = (code - bh::kTmplFieldCode) % 64, r = -1;
  bool sign = row >= bhtmpl::kNumFields;
  if (sign) {
    const bhtmpl::EnemySignGen& S = bhtmpl::kSigns[row - bhtmpl::kNumFields];
    if (!decl.o.tmpl || S.tmpl != decl.o.tmpl || !tmpl_ok) return false;
    r = S.field;
  } else {
    const char* name = bhtmpl::kFields[row].name;
    r = bh::field_row_in(decl.o.tmpl, decl.shot ? bhtmpl::kBaseShot : bhtmpl::kBaseEnemy, name, strlen(name));
    if (r < 0 || ((decl.shot || !bh::field_is_base(r)) && (!decl.o.tmpl || !tmpl_ok))) return false;
  }
  const bhtmpl::EnemyFieldGen& f = bhtmpl::kFields[r];
  if (elem >= (f.array_count ? f.array_count : f.count)) return false;
  uint32_t base = 0, sz = bhtmpl::kTypeSize[f.type];
  if (!behaviour_field_base(b, obj, f, &base)) return false;
  uint32_t a = behaviour_field_at(f, base, elem);
  if (!behaviour_field_ok(b, a, sz)) return false;
  double v = f.type == bhtmpl::FT_F32 ? (double)gc::rdf(b, a) : (double)behaviour_field_int(behaviour_field_raw(b, a, f.type), f.type);
  *out = sign ? (v < 0 ? -1 : 1) : v;
  return true;
}
static bool behaviour_enemies_when() { return bh::g_nenemy_decls > 0; }
// 82250B78 after: the stand-in's module object gets the declaration's vtable copy (made or checked here)
static void behaviour_standin_made(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t standin = (uint32_t)reg(c, 3);
  next(c, b);
  if (!standin || !hubcore::block_ok(b, standin + kBhModuleObjAt, 4)) return;
  uint32_t obj = gc::rd(b, standin + kBhModuleObjAt);
  if (!obj || !hubcore::block_ok(b, obj, 0x44)) return;
  uint32_t vt = gc::rd(b, obj);
  int d = bh::enemy_decl_of_addr(vt);
  if (d < 0 || d >= kBhEnemyCopies || bh::g_enemy_decls[d].shot) return;
  const bh::EnemyDecl& decl = bh::g_enemy_decls[d];
  uint16_t opts = decl.o.opts;
  bool want_setup = behaviour_fields_have(decl, bhtmpl::FM_SETUP), want_activate = behaviour_fields_have(decl, bhtmpl::FM_ACTIVATE),
       want_died = behaviour_fields_have(decl, bhtmpl::FM_DIED);
  uint32_t think = hub::thunk("behaviour", "enemy_think");
  uint32_t setup = want_setup ? hub::thunk("behaviour", "enemy_setup") : 0;
  uint32_t activate = want_activate ? hub::thunk("behaviour", "enemy_activate") : 0;
  uint32_t died = want_died ? hub::thunk("behaviour", "enemy_died") : 0;
  uint32_t bank = (opts & bh::EOPT_BANK) ? hub::thunk("behaviour", "enemy_bank") : 0;
  if (!think || !hubcore::block_ok(b, vt, kBhVtBytes)) return;
  if ((want_setup && !setup) || (want_activate && !activate) || (want_died && !died) || ((opts & bh::EOPT_BANK) && !bank))
    return;   // (a thunk a moment needs is missing: no copy, the template's own code)
  if (!behaviour_vt_fits(b, vt, kBhVtBytes)) return behaviour_vt_short_log(decl, d, vt, kBhVtBytes);
  uint32_t block = hub::block("behaviour-enemies", kBhEnemyBlock, c, b);
  if (!block || block == hub::kRefused) return;
  uint32_t copy = block + (uint32_t)d * kBhVtBytes, orig_think = gc::rd(b, vt + kBhThinkAt);
  AcquireSRWLockExclusive(&g_bh_enemy_lk);
  BhEnemyCopy& e = g_bh_enemy_copy[d];
  bool ok = true;
  // (made at the first object; made again when the module's vtable changed, e.g. another module in that slot)
  if (!e.copy || e.orig_vt != vt || e.orig_think != orig_think || gc::rd(b, copy) != gc::rd(b, vt)) {
    ok = orig_think && orig_think != think && hubcore::gcopy(b, copy, vt, kBhVtBytes);
    if (ok) {
      BhEnemyCopy n = {vt, copy, orig_think, gc::rd(b, vt + kBhSetupAt), gc::rd(b, vt + kBhActivateAt),
                       gc::rd(b, vt + kBhDiedAt), true};
      int why = 0;
      if (decl.o.tmpl) n.tmpl_ok = behaviour_tmpl_match(b, decl.slot, orig_think, decl.o.tmpl, &why);
      gc::wr(b, copy + kBhThinkAt, think);
      if (setup) gc::wr(b, copy + kBhSetupAt, setup);
      if (activate) gc::wr(b, copy + kBhActivateAt, activate);
      if (died) gc::wr(b, copy + kBhDiedAt, died);
      if (bank) {   // (the name, NUL-padded, in the block after the copies)
        uint32_t name = block + (uint32_t)kBhEnemyCopies * kBhVtBytes + (uint32_t)d * kBhBankBytes;
        for (uint32_t i = 0; i < kBhBankBytes; i++) hubcore::wr8(b, name + i, (uint8_t)decl.o.bank[i]);
        gc::wr(b, copy + kBhBankAt, bank);
      }
      bool first = !e.copy;
      e = n;
      if (first) {
        logf("behaviour: enemy %s (slot %08X) gets the think thunk (vtable %08X copied to %08X; options %04X, %d field "
             "lines)", decl.id, (unsigned)decl.slot, (unsigned)vt, (unsigned)copy, (unsigned)opts, decl.nfields);
        if (!n.tmpl_ok) behaviour_tmpl_mismatch_log("enemy", decl, orig_think, why);
      }
    }   // (a failed rebuild keeps the last good copy: objects already given it keep a think)
  }
  if (ok) {
    behaviour_enemy_map_put(b, obj, standin);
    gc::wr(b, obj, copy);
  }
  ReleaseSRWLockExclusive(&g_bh_enemy_lk);
  // the preload lines (part C): the game's own per-request preload (the constructor's drain calls it for the
  // template's requests after s1, before this hook; ours follow at once, on the same worker, for each new enemy)
  if (ok && decl.npreload && !behaviour_enemy_mod_off(d) && behaviour_preload_ok(b)) {
    static volatile LONG s_logged[bh::kMaxEnemyDecls];
    int done = 0;
    for (int k = 0; k < decl.npreload && k < bh::kMaxPreloads; k++) {
      uint64_t a[2] = {decl.preload[k].category, decl.preload[k].id};
      done += hub::call(c, b, kBhFnShotPreload, a, 2) ? 1 : 0;
    }
    if (!InterlockedExchange(&s_logged[d], 1))
      logf("behaviour: enemy %s: %d of %d shot preloads asked", decl.id, done, decl.npreload);
  }
}
// A copy thunk's object (r3): its declaration and copy entry, or -1
static int behaviour_enemy_thunk_of(uint8_t* b, uint32_t obj, BhEnemyCopy* cp) {
  if (!obj || !hubcore::block_ok(b, obj, 0x44)) return -1;
  AcquireSRWLockShared(&g_bh_enemy_lk);
  int d = behaviour_enemy_copy_of(gc::rd(b, obj), cp);
  ReleaseSRWLockShared(&g_bh_enemy_lk);
  return d;
}
// The module's own function of a copied slot, with the caller's r3-r6 and f1 (r3 back)
static void behaviour_enemy_pass(void* c, uint8_t* b, uint32_t fn) {
  uint64_t args[4] = {reg(c, 3), reg(c, 4), reg(c, 5), reg(c, 6)}, r3 = 0;
  double f1 = behaviour_f1(c);
  if (fn && hub::call(c, b, fn, args, 4, &r3, &f1)) reg(c, 3) = r3;
}
// s2 setup (r3 module object): the module's own, then the setup lines
static void behaviour_enemy_setup(void* c, uint8_t* b) {
  uint32_t obj = (uint32_t)reg(c, 3);
  BhEnemyCopy cp{};
  int d = behaviour_enemy_thunk_of(b, obj, &cp);
  if (d < 0) return;
  behaviour_enemy_pass(c, b, cp.orig_setup);
  behaviour_apply_fields(b, obj, d, cp.tmpl_ok, bhtmpl::FM_SETUP, bhtmpl::FS_BOTH);
}
// s3 activation (r3 module object): the module's own, then the activate lines
static void behaviour_enemy_activate(void* c, uint8_t* b) {
  uint32_t obj = (uint32_t)reg(c, 3);
  BhEnemyCopy cp{};
  int d = behaviour_enemy_thunk_of(b, obj, &cp);
  if (d < 0) return;
  behaviour_enemy_pass(c, b, cp.orig_activate);
  behaviour_apply_fields(b, obj, d, cp.tmpl_ok, bhtmpl::FM_ACTIVATE, bhtmpl::FS_BOTH);
}
// s32 died (r3 module object, r4 the box): the died lines before and after the module's own
static void behaviour_enemy_died(void* c, uint8_t* b) {
  uint32_t obj = (uint32_t)reg(c, 3);
  BhEnemyCopy cp{};
  int d = behaviour_enemy_thunk_of(b, obj, &cp);
  if (d < 0) return;
  behaviour_apply_fields(b, obj, d, cp.tmpl_ok, bhtmpl::FM_DIED, bhtmpl::FS_BEFORE);
  behaviour_enemy_pass(c, b, cp.orig_died);
  behaviour_apply_fields(b, obj, d, cp.tmpl_ok, bhtmpl::FM_DIED, bhtmpl::FS_AFTER);
}
// s103 (r3 module object) -> r3 the sound bank's name (a guest string in the block)
static void behaviour_enemy_bank(void* c, uint8_t* b) {
  uint32_t obj = (uint32_t)reg(c, 3);
  BhEnemyCopy cp{};
  int d = behaviour_enemy_thunk_of(b, obj, &cp);
  uint32_t block = d >= 0 ? cp.copy - (uint32_t)d * kBhVtBytes : 0;   // (the copies sit at the block's start)
  reg(c, 3) = d >= 0 ? block + (uint32_t)kBhEnemyCopies * kBhVtBytes + (uint32_t)d * kBhBankBytes : 0;
}
// The think thunk (r3 module object, f1 dt): the template's think (beside, or while dying), the mod's handlers; the
// death sequence and the hit absorb (parts B, F)
// Spec v0.30: the after_think lines (the Bat template's sprite position sync is bat.json's own line) run after the
// mod's think when the template's think didn't run that frame (instead, or a death sequence)
// Part E (B1): a death sequence with the template beside: its think (its death: gauge, chest, clear) each frame, as the
// compiled Cerberus runs Legion's update from its death on (cerbs_module.cpp slot 7): the death_beside lines before
// and after it, then its requests cut to the enemy's preload lines' shots (own_shots_only); the mod's think then runs
// after it (its velocity wins: the enemy stays where the script holds it)
static void behaviour_enemy_death_beside(void* c, uint8_t* b, uint32_t obj, int di, const BhEnemyCopy& cp) {
  const bh::EnemyDecl& d = bh::g_enemy_decls[di];
  behaviour_apply_fields(b, obj, di, cp.tmpl_ok, bhtmpl::FM_DEATH_BESIDE, bhtmpl::FS_BEFORE);
  uint64_t args[1] = {obj};
  double f1 = behaviour_f1(c);
  hub::call(c, b, cp.orig_think, args, 1, nullptr, &f1);
  behaviour_apply_fields(b, obj, di, cp.tmpl_ok, bhtmpl::FM_DEATH_BESIDE, bhtmpl::FS_AFTER);
  if (!(d.o.opts & bh::EOPT_OWN_SHOTS_ONLY) || !d.o.tmpl || !cp.tmpl_ok || !hubcore::block_ok(b, obj + 0x1C8, 16)) return;
  uint32_t rb = gc::rd(b, obj + 0x1CC), re = gc::rd(b, obj + 0x1D0);
  constexpr uint32_t kReq = 0x3C;
  if (!rb || re <= rb || re - rb > 256 * kReq || (re - rb) % kReq || !hubcore::block_ok(b, rb, re - rb)) return;
  uint32_t keep = rb;
  for (uint32_t r = rb; r < re; r += kReq) {
    uint32_t cat = gc::rd(b, r + 0x10), id = gc::rd(b, r + 0x14);
    bool own = false;
    for (int i = 0; i < d.npreload && !own; i++) own = d.preload[i].category == cat && d.preload[i].id == id;
    if (!own) continue;
    if (keep != r) hubcore::gcopy(b, keep, r, kReq);
    keep += kReq;
  }
  if (keep != re) gc::wr(b, obj + 0x1D0, keep);
}
#include "enemysync.h"   // (scripted enemies online: the position record)
// Scripted enemies online (enemysync.h; spec "Scripted enemies online", v0.74): after an `instead` enemy's script think,
// its owner (the host: esync::owns) notes its position for the record and every
// other machine steers its copy to the owner's record through the module's velocity (+0xAC/+0xB0, what hod.move
// writes). Offline (or before the role is known): nothing.
static void behaviour_enemy_sync(uint8_t* b, uint32_t obj, uint32_t standin, double dt) {
  int role = esync::g_role.load(std::memory_order_relaxed);
  if (role == esync::ROLE_OFFLINE || !hubcore::block_ok(b, standin, 556) || !hubcore::block_ok(b, obj, 0xB4)) return;
  uint32_t id = gc::get(b, gc::F::enemy_net_id, standin), gen = bh::g_stage_gen.load(std::memory_order_relaxed);
  if (!esync::id_ok(id)) {   // (0 is a real net id: a stage's first enemy; esync::id_ok)
    static volatile LONG s_said = 0;
    if (!InterlockedExchange(&s_said, 1)) logf("behaviour: enemy net id %u is above %d: not kept in step online", id, esync::kMaxId - 1);
    return;
  }
  float x = gc::getf(b, gc::F::enemy_x, standin), y = gc::getf(b, gc::F::enemy_y, standin);
  uint64_t now = GetTickCount64();
  if (esync::owns(id, role)) return esync::note(id, gen, x, y, now);
  esync::forget(id);   // (owned here before a handoff: no more records from this machine)
  double vx = 0, vy = 0;
  if (!esync::steer(id, gen, x, y, now, dt, &vx, &vy)) return;
  gc::wrf(b, obj + 0xAC, (float)vx), gc::wrf(b, obj + 0xB0, (float)vy);
  static volatile LONG s_first = 0;
  if (!InterlockedExchange(&s_first, 1))
    logf("behaviour: first enemy following the %s record (net id %u)", esync::g_owner_fn.load() ? "owner's" : "host's", id);
}
// Any declared enemy line with think "instead" (shot lines aside): the records' work is skipped without one
static bool behaviour_enemy_any_instead() {
  for (int i = 0; i < bh::g_nenemy_decls; i++)
    if (bh::g_enemy_decls[i].instead && !bh::g_enemy_decls[i].shot) return true;
  return false;
}
// A local player's update, after the game's (r3 was owner): ask the role every 500 ms (esync::role_of, the game's own
// check: 8243F6D0, 82441B00, 82441F48; read-only calls, for hod.is_host too); online, while a declared `instead` enemy
// line exists, send up to 2 due records (of the enemies this machine owns: only those are noted) on this player's
// spawn-event channel
static void behaviour_enemy_sync_send(void* c, uint8_t* b, uint32_t owner) {
  if (!owner || !gc::local(b, owner)) return;
  uint64_t now = GetTickCount64(), asked = esync::g_role_asked.load(std::memory_order_relaxed);
  if (!asked || now - asked >= 500) {
    esync::g_role_asked.store(now ? now : 1, std::memory_order_relaxed);
    int role = esync::role_of([&](uint32_t fn, uint64_t arg, uint64_t* ret) {
      uint64_t a[1] = {arg};
      return hub::call(c, b, fn, a, 1, ret);
    });
    int was = esync::g_role.exchange(role, std::memory_order_relaxed);
    bh::g_net_role.store(role, std::memory_order_relaxed);   // (hod.is_host, bh_net.h)
    if (was != role)
      logf("behaviour: online role %s (scripted enemies: %s)", role == esync::ROLE_HOST ? "host" : role == esync::ROLE_GUEST ? "guest" : "offline",
           role == esync::ROLE_HOST ? "this machine sends their positions" : role == esync::ROLE_GUEST ? "following the host's positions" : "not synced");
  }
  int role = esync::g_role.load(std::memory_order_relaxed);
  if (role == esync::ROLE_OFFLINE || (role != esync::ROLE_HOST && !esync::g_owner_fn.load()) || !behaviour_enemy_any_instead())
    return;
  esync::Out out[2];
  int n = esync::pick(bh::g_stage_gen.load(std::memory_order_relaxed), now, out, 2);
  for (int i = 0; i < n; i++) {
    esync::Packed p = esync::pack(out[i].id, out[i].x, out[i].y, out[i].still);
    uint64_t args[8] = {owner, p.r4, 11, 1, p.r7, p.r8, 0, esync::kRecordTag};
    hub::call(c, b, gc::kFnSpawnEvent, args, 8, nullptr, &p.f1);
  }
}

// --- v0.73 hod.strike's status_seconds: a timed enemy stone (enemystone.h; spec v0.73) --------------------------------
#include "enemystone.h"
// Enemy fields (base enemy class; 82246DF0 the take, 82241300 the base update, 82257160 the cure-all): +544 the stone
// byte (frozen: no update, no think), +466 dying, +552 the net id (u16), +264/+268 and +248/+252 the two part vectors
// (begin / end of part pointers; part +0 its method table, +4 its sprite, +76 the animate word)
constexpr uint32_t kEnStone = 544, kEnDying = 466, kEnNetId = 552, kEnPartsA = 264, kEnPartsB = 248;
// The parts of one part vector of enemy e (valid pointers only; at most cap)
static int behaviour_enemy_parts(uint8_t* b, uint32_t e, uint32_t at, uint32_t* out, int cap) {
  uint32_t beg = gc::rd(b, e + at), end = gc::rd(b, e + at + 4);
  if (beg < 0x10000 || end <= beg || end - beg > 4u * 256 || ((end - beg) & 3) || !hubcore::block_ok(b, beg, end - beg))
    return 0;
  int n = 0;
  for (uint32_t a = beg; a < end && n < cap; a += 4) {
    uint32_t p = gc::rd(b, a);
    if (p >= 0x10000 && hubcore::block_ok(b, p, 80)) out[n++] = p;
  }
  return n;
}
// A part's virtual call (vt +off; r4 when two): the game's own function, through hub::call. False: not made
static bool behaviour_part_call(void* c, uint8_t* b, uint32_t part, uint32_t off, uint64_t r4, int n, uint64_t* ret) {
  uint32_t vt = gc::rd(b, part);
  if (vt < 0x10000 || !hubcore::block_ok(b, vt + off, 4)) return false;
  uint32_t fn = gc::rd(b, vt + off);
  uint64_t a[2] = {part, r4};
  return fn && hub::call(c, b, fn, a, n, ret);
}
// The stone part of the game's cure-all 82257160, copied (recomp.29.cpp, sub_82257160; its poison / curse part and the
// +548 effect left alone): +544 = 0; each +264-vector part whose vt+36 answers true gets +76 = 1 (animates again) and
// vt+148(part, 0) (8225C4A0: the sprite's shader +92 back to 0, as the take's vt+148(1) made it grayscale); each
// +248-vector part whose vt+36 answers true gets vt+148(part, 0). (The design read the second loop as ungated: the code
// gates it by vt+36 too.) False: the enemy is not stoned (nothing done)
static bool behaviour_stone_end(void* c, uint8_t* b, uint32_t e) {
  if (!hubcore::block_ok(b, e, 0x234) || !hubcore::rd8(b, e + kEnStone)) return false;
  hubcore::wr8(b, e + kEnStone, 0);
  uint32_t parts[256];
  int n = behaviour_enemy_parts(b, e, kEnPartsA, parts, 256);
  for (int i = 0; i < n; i++) {
    uint64_t r = 0;
    if (!behaviour_part_call(c, b, parts[i], 36, 0, 1, &r) || !(r & 0xFF)) continue;
    gc::wr(b, parts[i] + 76, 1);
    behaviour_part_call(c, b, parts[i], 148, 0, 2, nullptr);
  }
  n = behaviour_enemy_parts(b, e, kEnPartsB, parts, 256);
  for (int i = 0; i < n; i++) {
    uint64_t r = 0;
    if (behaviour_part_call(c, b, parts[i], 36, 0, 1, &r) && (r & 0xFF)) behaviour_part_call(c, b, parts[i], 148, 0, 2, nullptr);
  }
  return true;
}
// The take (behaviour_enemy_hp, around 82246DF0 on the attacker's machine): `src` the hit's collider. A collider of a
// mod's strike with status_seconds that turned e to stone now (was 0, is 1), or hit e while its timer runs (the strike
// carried stone and e is still stoned): armed or extended; online, the record queued for the other machines
static void behaviour_stone_take(uint8_t* b, uint32_t e, uint32_t src, uint8_t was, uint32_t elements) {
  if (!src || !(elements & 0x8000) || gc::rd(b, src + 0x190) != kBhStrikeTag || gc::rd(b, src) != src + gc::kColliderTable)
    return;
  uint8_t now_st = hubcore::rd8(b, e + kEnStone);
  if (now_st != 1) return;
  uint32_t gen = bh::g_stage_gen.load(std::memory_order_relaxed), handle = gc::rd(b, e + 4);
  bool take = was == 0;
  if (!take && !estone::armed(gen, e, handle)) return;   // (stoned some other way: left alone)
  float s = 0;
  const bh::Mod* mod = nullptr;
  if (!bh::strike_status_of(gc::rd(b, src + 0x184), &s, &mod) || !(s > 0)) return;
  uint32_t id = hubcore::rd16(b, e + kEnNetId), ds = estone::tenths(s);
  uint64_t now = GetTickCount64();
  if (!estone::arm_local(gen, e, handle, id, mod, now + (uint64_t)ds * 100, take)) {
    static volatile LONG s_full = 0;
    if (take && !InterlockedExchange(&s_full, 1)) logf("behaviour: status_seconds: %d timed stones at once: a later one lasts", estone::kMaxArms);
    return;
  }
  static volatile LONG s_first = 0;
  if (!InterlockedExchange(&s_first, 1)) logf("behaviour: first timed enemy stone (%u.%u s, net id %u)", ds / 10, ds % 10, id);
  if (esync::g_role.load(std::memory_order_relaxed) != esync::ROLE_OFFLINE && id < 0x1000) estone::queue(gen, id, ds);
}
// A local player's update (after the game's): the queued records sent on this player's spawn-event channel (r4 = net id,
// r7 / r8 = the tenths, r10 = estone::kRecordTag), then the timers' tick: a receiver's timer finds its copy (an enemy
// with that net id, stoned), a timer whose enemy is gone, dying, no longer stoned or whose mod is off goes, and a due one
// ends its stone (behaviour_stone_end)
static void behaviour_stone_tick(void* c, uint8_t* b, uint32_t owner) {
  if (!owner || !gc::local(b, owner)) return;
  if (!estone::g_n.load(std::memory_order_relaxed) && !estone::g_nout_any.load(std::memory_order_relaxed)) return;
  uint32_t gen = bh::g_stage_gen.load(std::memory_order_relaxed);
  estone::Out out[estone::kSendPerUpdate];
  int n = estone::take_out(gen, out, estone::kSendPerUpdate);
  if (esync::g_role.load(std::memory_order_relaxed) == esync::ROLE_OFFLINE) n = 0;   // (offline: nobody to tell)
  for (int i = 0; i < n; i++) {
    estone::Packed p = estone::pack(out[i].id, out[i].ds);
    uint64_t args[8] = {owner, p.r4, 11, 1, p.r7, p.r8, 0, estone::kRecordTag};
    double f1 = 0;
    hub::call(c, b, gc::kFnSpawnEvent, args, 8, nullptr, &f1);
  }
  struct Ops {
    void* c;
    uint8_t* b;
    bool find(uint32_t id, uint32_t* obj, uint32_t* handle) {   // (the entity table, as bossrules.h's carrier walks it)
      uint32_t m = gc::global(b, gc::G::entity_manager), t = m ? gc::get(b, gc::F::entity_manager_table_begin, m) : 0, e = m ? gc::get(b, gc::F::entity_manager_table_end, m) : 0;
      if (!t || e < t || e - t > 65536 * 16) return false;
      for (uint32_t a = t; a + 16 <= e; a += 16) {
        uint32_t h = gc::rd(b, a), o = gc::rd(b, a + 4);
        if (!h || o < 0x10000 || !hubcore::block_ok(b, o, 0x234) || !gc::is_enemy(b, o)) continue;
        if (hubcore::rd16(b, o + kEnNetId) != id || hubcore::rd8(b, o + kEnStone) != 1 || hubcore::rd8(b, o + kEnDying)) continue;
        if (gc::entity_of(b, h) != o) continue;
        *obj = o, *handle = h;
        return true;
      }
      return false;
    }
    int state(uint32_t obj, uint32_t handle) {
      if (!handle || gc::entity_of(b, handle) != obj || !hubcore::block_ok(b, obj, 0x234)) return 0;
      return hubcore::rd8(b, obj + kEnStone) == 1 && !hubcore::rd8(b, obj + kEnDying) ? 1 : 0;
    }
    bool mod_on(const void* mod) { return !((const bh::Mod*)mod)->off.load(std::memory_order_relaxed); }
    bool end(uint32_t obj) { return behaviour_stone_end(c, b, obj); }
  } ops = {c, b};
  int ended = estone::tick(gen, GetTickCount64(), ops);
  static volatile LONG s_first = 0;
  if (ended && !InterlockedExchange(&s_first, 1)) logf("behaviour: first timed enemy stone ended");
}

// --- v0.72 hod.enemy_fill: the filled enemies' part sprites (bh_fill.h; spec v0.72) ----------------------------------
// Gathered at each local player's update (after the game's): every live fill's enemy, both part vectors (+264, +248),
// each part's sprite (part +4), sorted by address for the draw hook's binary search (behaviour_frame_draw). The draw
// hook reads the set under the shared lock only while it is not empty.
struct BhFillSprite {
  uint32_t sprite, rgb;
};
constexpr int kBhFillSprites = 1024, kBhFillPartsPerEnemy = 64;
static BhFillSprite g_bh_fill_spr[kBhFillSprites];
static int g_bh_fill_nspr = 0;              // (under g_bh_fill_lk)
static std::atomic<int> g_bh_fill_any{0};   // (the draw hook's quick skip)
static SRWLOCK g_bh_fill_lk = SRWLOCK_INIT;
static void behaviour_fill_gather(uint8_t* b, uint32_t owner) {
  if (!owner || !gc::local(b, owner) || !bh::g_wants_fill.load(std::memory_order_relaxed)) return;
  bh::FillLive live[bh::kMaxFills];
  int nl = bh::fill_live(live, bh::kMaxFills, bh::now_ms());
  if (!nl && !g_bh_fill_any.load(std::memory_order_relaxed)) return;
  BhFillSprite set[kBhFillSprites];
  int n = 0;
  uint32_t parts[kBhFillPartsPerEnemy];
  for (int i = 0; i < nl && n < kBhFillSprites; i++) {
    uint32_t e = live[i].guest;
    if (!hubcore::block_ok(b, e, 0x234) || !gc::is_enemy(b, e)) continue;
    for (uint32_t at : {kEnPartsA, kEnPartsB}) {
      int np = behaviour_enemy_parts(b, e, at, parts, kBhFillPartsPerEnemy);
      for (int k = 0; k < np && n < kBhFillSprites; k++) {
        uint32_t s = gc::rd(b, parts[k] + 4);
        if (s >= 0x10000 && hubcore::block_ok(b, s, 0xA8)) set[n++] = {s, live[i].rgb};
      }
    }
  }
  std::sort(set, set + n, [](const BhFillSprite& x, const BhFillSprite& y) { return x.sprite < y.sprite; });
  AcquireSRWLockExclusive(&g_bh_fill_lk);
  memcpy(g_bh_fill_spr, set, sizeof(BhFillSprite) * (size_t)n);
  g_bh_fill_nspr = n;
  g_bh_fill_any.store(n, std::memory_order_relaxed);
  ReleaseSRWLockExclusive(&g_bh_fill_lk);
}
// The fill colour of a sprite about to be drawn (the draw hook); false: not a filled enemy's
static bool behaviour_fill_of(uint32_t sprite, uint32_t* rgb) {
  // (no live fill, as fill_clear leaves it at stage start / end and mod off: the gathered set may name sprites already
  //  freed, and only a local player's update gathers again, so it is not trusted then)
  if (!g_bh_fill_any.load(std::memory_order_relaxed) || !bh::g_fill_n.load(std::memory_order_relaxed)) return false;
  bool hit = false;
  AcquireSRWLockShared(&g_bh_fill_lk);
  int lo = 0, hi = g_bh_fill_nspr - 1;
  while (lo <= hi) {
    int mid = (lo + hi) / 2;
    uint32_t s = g_bh_fill_spr[mid].sprite;
    if (s == sprite) {
      *rgb = g_bh_fill_spr[mid].rgb, hit = true;
      break;
    }
    if (s < sprite) lo = mid + 1;
    else hi = mid - 1;
  }
  ReleaseSRWLockShared(&g_bh_fill_lk);
  return hit;
}
// 823D2648 for a filled enemy's sprite: the game's constant-colour pixel shader (+92 = 3, 823D1938 reads +92 at every
// draw, after the packet cache) and the fill colour in the vertex colour (0xRRGGBBAA; the game's alpha kept) for
// this draw only; +92 put back after it. Shaders 5-7 (optcam, mask, edge: not a body's look) are left as they are.
// colour_reg: the draw's vertex-colour register, r8 for 823D2648, r10 for the one-cell draws (behaviour_fill_cell_draw)
static void behaviour_fill_draw(const hub::Next& next, void* c, uint8_t* b, uint32_t sprite, uint32_t rgb, int colour_reg = 8) {
  uint16_t was = hubcore::rd16(b, sprite + 92);
  if (was >= 5 && was <= 7) return next(c, b);
  hubcore::wr16(b, sprite + 92, 3);
  reg(c, colour_reg) = (uint64_t)(((rgb & 0xFFFFFF) << 8) | ((uint32_t)reg(c, colour_reg) & 0xFF));
  next(c, b);
  if (hubcore::block_ok(b, sprite, 0xA8)) hubcore::wr16(b, sprite + 92, was);
}
// The one-cell sprite draws (B-api-enemy-fill-death, read 2026-12-13): 823D5008 (r3 sprite, r5 the cell, r10 the vertex
// colour 0xRRGGBBAA; a part's vt+0x18 8225BD48, the animated part's vt+0xD4 8225CA18 through 823D5A80) and 823D5BE8 (the
// same registers; the animated part's vt+0xD8 8225CB20 through 823D6208). Both read +92 and call 823D1938 as 823D2648
// does. They draw an enemy's frame cell by cell, each with its own place and alpha, where its own code moves the cells
// apart. The Skeleton's death (ya_skl state 5 from its vt+0x88 8236DA80, which sets enemy +0x24C = 1 at 8236E0EC): its
// +248 [0] death sprite's cells fly apart and fade by 82247F68's per-cell alpha, then state 6 ends it. With +0x24C set
// the base enemy draw 82241BA0 (its vt+0x24 82316718) skips the parts' vt+0xC draws and calls the class's vt+0xA8
// 822483F8, a per-cell loop over the +248 parts through part vt+0x18 (82248648). (8225A480 is the same kind of loop for
// another class, vtable 821E1960, via 82253D50.) A filled enemy's sprite gets the same fill there.
static void behaviour_fill_cell_draw(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t sprite = (uint32_t)reg(c, 3), rgb = 0;
  if (sprite && behaviour_fill_of(sprite, &rgb)) return behaviour_fill_draw(next, c, b, sprite, rgb, 10);
  next(c, b);
}
static bool behaviour_fill_cell_when() { return bh::g_wants_fill.load(); }
// A declared enemy's death start: a log line the first time each enemy line starts dying in a stage run, then at each
// power of two of its count in that run (test evidence that this enemy died and how often; the "first dying" / "first
// death" lines are once per process for every kind of object). Stage runs are bh::g_stage_gen's (bumped at stage start
// and end), so every stage of a launch logs again.
static void behaviour_enemy_death_note(uint8_t* b, uint32_t standin, int d) {
  static std::atomic<uint64_t> s_seen[bh::kMaxEnemyDecls];   // (stage run << 32 | deaths in it)
  if (d < 0 || d >= bh::kMaxEnemyDecls) return;
  uint64_t gen = bh::g_stage_gen.load(std::memory_order_relaxed), v = s_seen[d].load(std::memory_order_relaxed), nv;
  do nv = (v >> 32) == gen ? v + 1 : gen << 32 | 1;
  while (!s_seen[d].compare_exchange_weak(v, nv, std::memory_order_relaxed));
  uint32_t n = (uint32_t)nv;
  if (n & (n - 1)) return;
  logf("behaviour: enemy %s dying (%u this stage run; x %.0f, y %.0f)", bh::g_enemy_decls[d].id, n,
       gc::getf(b, gc::F::enemy_x, standin), gc::getf(b, gc::F::enemy_y, standin));
}
static void behaviour_enemy_think(void* c, uint8_t* b) {
  uint32_t obj = (uint32_t)reg(c, 3), standin = 0;
  if (!obj || !hubcore::block_ok(b, obj, 0x44)) return;
  BhEnemyCopy cp{};
  AcquireSRWLockShared(&g_bh_enemy_lk);
  int d = behaviour_enemy_copy_of(gc::rd(b, obj), &cp), s = d >= 0 ? behaviour_enemy_map_find(b, obj) : -1;
  if (s >= 0) standin = g_bh_enemy_map[s].standin;
  ReleaseSRWLockShared(&g_bh_enemy_lk);
  if (d < 0 || !cp.orig_think) return;   // (not one of ours: cannot happen, the copy is only ever given with its entry)
  const bh::EnemyDecl& decl = bh::g_enemy_decls[d];
  double dt = behaviour_f1(c);
  bool dying = !standin || hubcore::rd8(b, standin + 466) || hubcore::rd8(b, obj + 64);
  bool off = behaviour_enemy_mod_off(d);
  bool first = false, absorb = false, ask = false, beside = false;
  int32_t left = 0;
  if (standin && !off) {
    AcquireSRWLockExclusive(&g_bh_enemy_lk);
    if ((s = behaviour_enemy_map_find(b, obj)) >= 0) {
      BhEnemyState& st = g_bh_enemy_map[s];
      first = !st.setup_done, st.setup_done = true;
      absorb = st.absorb, st.absorb = false;
      if (dying) ask = !st.death_asked, st.death_asked = true, left = st.death_left, beside = st.death_beside;
    }
    ReleaseSRWLockExclusive(&g_bh_enemy_lk);
  }
  if (first) {
    behaviour_apply_fields(b, obj, d, cp.tmpl_ok, bhtmpl::FM_SETUP, bhtmpl::FS_BOTH);
    behaviour_apply_fields(b, obj, d, cp.tmpl_ok, bhtmpl::FM_ACTIVATE, bhtmpl::FS_BOTH);
  }
  uint32_t hit_flag = decl.o.tmpl ? bhtmpl::kTemplates[decl.o.tmpl].hit_flag : 0;
  if (absorb && !dying && cp.tmpl_ok && hit_flag && behaviour_field_ok(b, obj + hit_flag, 1)) hubcore::wr8(b, obj + hit_flag, 0);
  if (!(dt > 0 && dt <= .25)) dt = 1.0 / 60;   // (the handlers' dt; the template gets the game's own f1)
  if (ask) {   // (its death just started: the death_start lines, then the mod's answer)
    behaviour_enemy_death_note(b, standin, d);
    behaviour_apply_fields(b, obj, d, cp.tmpl_ok, bhtmpl::FM_DEATH_START, bhtmpl::FS_BOTH);
    int n;
    bool bs = false;
    {
      bh::GameScope scope(c, b);
      n = bh::ev_enemy_dying(standin, d, &bs);
    }
    AcquireSRWLockExclusive(&g_bh_enemy_lk);
    if ((s = behaviour_enemy_map_find(b, obj)) >= 0) g_bh_enemy_map[s].death_left = n, g_bh_enemy_map[s].death_beside = bs;
    ReleaseSRWLockExclusive(&g_bh_enemy_lk);
    left = n;
    beside = bs;
  }
  if (dying && left > 0 && !off) {   // (the sequence: the mod's think, not the template's (unless beside), `left` frames)
    if (beside) behaviour_enemy_death_beside(c, b, obj, d, cp);
    {
      bh::GameScope scope(c, b);
      bh::ev_enemy_think(standin, d, dt);
    }
    if (decl.instead || !beside) behaviour_apply_fields(b, obj, d, cp.tmpl_ok, bhtmpl::FM_AFTER_THINK, bhtmpl::FS_BOTH);
    AcquireSRWLockExclusive(&g_bh_enemy_lk);
    if ((s = behaviour_enemy_map_find(b, obj)) >= 0 && g_bh_enemy_map[s].death_left > 0) g_bh_enemy_map[s].death_left--;
    ReleaseSRWLockExclusive(&g_bh_enemy_lk);
    return;
  }
  if (dying && beside && !off) {   // (after a beside sequence: the template's death stays wrapped while it runs, as the
                                   //  compiled boss keeps hiding the layers and cutting the requests while dead)
    behaviour_enemy_death_beside(c, b, obj, d, cp);
  } else if (dying || off || !decl.instead) {
    uint64_t args[1] = {obj};
    double f1 = behaviour_f1(c);
    hub::call(c, b, cp.orig_think, args, 1, nullptr, &f1);
  }
  if (dying || off) return;
  {
    bh::GameScope scope(c, b);   // (its handlers may probe the stage and play sounds)
    bh::ev_enemy_think(standin, d, dt);
  }
  if (decl.instead) {
    behaviour_enemy_sync(b, obj, standin, dt);   // (online: the host's position record, before the after_think lines)
    behaviour_apply_fields(b, obj, d, cp.tmpl_ok, bhtmpl::FM_AFTER_THINK, bhtmpl::FS_BOTH);
  }
}
// The module object of a stand-in the constructor hook gave a vtable copy (a map entry names the pair, and the
// stand-in's +62424 still names that object), else 0 (under g_bh_enemy_lk). The gate before any read of that word: on
// an object that is no stand-in (a base-game enemy hurt, or read through hod's enemy fields, while a mod declares
// enemies) it lies 62 KB past the object, some other object's bytes (a player's 0.7.1 crash files: 1.0f, 0x00100000),
// and probing those as a pointer faults. The fault is caught, but the game's vectored crash logger writes a
// crash_*.txt for it (as wr_image's). Only a known stand-in's word is read, and only an entry's own object is probed.
static uint32_t behaviour_enemy_obj_of(uint8_t* b, uint32_t standin) {
  if (!standin) return 0;
  uint32_t word = 0;
  bool read = false;
  for (int s = 0; s < kBhEnemyMap; s++) {
    const BhEnemyState& e = g_bh_enemy_map[s];
    if (e.standin != standin || !e.obj) continue;
    if (!read) {
      if (!hubcore::block_ok(b, standin + kBhModuleObjAt, 4)) return 0;
      word = gc::rd(b, standin + kBhModuleObjAt), read = true;
    }
    if (word == e.obj) return word;   // (stale entries of a reused stand-in address name another object)
  }
  return 0;
}
// A declared enemy's state for the hurt hook and the fields: its map entry's (under g_bh_enemy_lk)
static int behaviour_enemy_state_of(uint8_t* b, uint32_t standin) {
  uint32_t obj = behaviour_enemy_obj_of(b, standin);
  return obj ? behaviour_enemy_map_find(b, obj) : -1;
}
// The hurt answer's absorb (the declaring mod's, ev_hurt): the next think clears the template's hit flag first
static void behaviour_enemy_absorb(uint8_t* b, uint32_t standin) {
  AcquireSRWLockExclusive(&g_bh_enemy_lk);
  int s = behaviour_enemy_state_of(b, standin);
  if (s >= 0) g_bh_enemy_map[s].absorb = true;
  ReleaseSRWLockExclusive(&g_bh_enemy_lk);
}
// The bridge's enemy reads and writes (bh_game.h EnemyField / EnemyOp): the stand-in's base-class fields
static int behaviour_game_enemy_decl(uint8_t* b, uint32_t standin) {
  AcquireSRWLockShared(&g_bh_enemy_lk);
  uint32_t obj = behaviour_enemy_obj_of(b, standin);   // (no read of a base enemy's +62424: see there)
  int d = obj && gc::is_enemy(b, standin) && hubcore::block_ok(b, obj, 4) ? behaviour_enemy_copy_of(gc::rd(b, obj), nullptr) : -1;
  ReleaseSRWLockShared(&g_bh_enemy_lk);
  return d >= 0 && !bh::g_enemy_decls[d].shot ? d : -1;
}
// hod.owns (v0.74, T-api-owner-not-host; bh_net.h): who decides for enemy e (esync::owns: offline this machine, the
// host online); an enemy without a net id (0xFFFF: never shared) is this machine's
static int behaviour_game_enemy_owned(uint8_t* b, uint32_t e) {
  if (!hubcore::block_ok(b, e, 556) || !gc::is_enemy(b, e)) return -1;   // (not an enemy object any more)
  uint32_t id = gc::get(b, gc::F::enemy_net_id, e);
  return id == 0xFFFF || esync::owns(id, esync::g_role.load(std::memory_order_relaxed)) ? 1 : 0;
}
static bool behaviour_game_enemy_field(uint8_t* b, uint32_t e, int field, double* out) {
  if (!hubcore::block_ok(b, e, 0x1D4) || !gc::is_enemy(b, e)) return false;   // (not an enemy object any more)
  if (field >= bh::kTmplFieldCode) {   // (spec v0.30 D: a catalogued field of a declared enemy)
    int d = behaviour_game_enemy_decl(b, e);
    uint32_t obj = d >= 0 ? gc::rd(b, e + kBhModuleObjAt) : 0;
    BhEnemyCopy cp{};
    AcquireSRWLockShared(&g_bh_enemy_lk);
    bool mine = obj && behaviour_enemy_copy_of(gc::rd(b, obj), &cp) == d;
    ReleaseSRWLockShared(&g_bh_enemy_lk);
    return mine && behaviour_tmpl_field_read(b, obj, d, cp.tmpl_ok, field, out);
  }
  switch (field) {
    case bh::EF_X: return *out = gc::getf(b, gc::F::enemy_x, e), true;
    case bh::EF_Y: return *out = gc::getf(b, gc::F::enemy_y, e), true;
    case bh::EF_VX: return *out = gc::getf(b, gc::F::enemy_vx, e), true;
    case bh::EF_VY: return *out = gc::getf(b, gc::F::enemy_vy, e), true;
    case bh::EF_FACING: return *out = gc::getf(b, gc::F::enemy_facing, e) < 0 ? -1 : 1, true;
    case bh::EF_HP: return *out = gc::getf(b, gc::F::enemy_hp, e), true;
    case bh::EF_HP_MAX: return *out = gc::getf(b, gc::F::enemy_hp_max, e), true;
    case bh::EF_ALIVE: return *out = !gc::get(b, gc::F::enemy_dying, e) && gc::getf(b, gc::F::enemy_hp, e) > 0 ? 1 : 0, true;
    case bh::EF_TARGET_X: return *out = gc::getf(b, gc::F::enemy_target_x, e), true;
    case bh::EF_TARGET_Y: return *out = gc::getf(b, gc::F::enemy_target_y, e), true;
    case bh::EF_DEATH_TICKS: {
      AcquireSRWLockShared(&g_bh_enemy_lk);
      int s = behaviour_enemy_state_of(b, e);
      *out = s >= 0 ? g_bh_enemy_map[s].death_left : 0;
      ReleaseSRWLockShared(&g_bh_enemy_lk);
      return true;
    }
    case bh::EF_ON_FLOOR:
    case bh::EF_WALL_LEFT:
    case bh::EF_WALL_RIGHT: {   // (part E, F2: the module object's probe results)
      if (behaviour_game_enemy_decl(b, e) < 0) return false;
      uint32_t obj = gc::rd(b, e + kBhModuleObjAt), at = field == bh::EF_ON_FLOOR ? 0x258 : field == bh::EF_WALL_LEFT ? 0x260 : 0x264;
      if (!hubcore::block_ok(b, obj + at, 4)) return false;
      return *out = (double)(int32_t)gc::rd(b, obj + at), true;
    }
    default: return false;
  }
}
static bool behaviour_game_enemy_op(uint8_t* b, uint32_t standin, int op, double x, double y) {
  if (behaviour_game_enemy_decl(b, standin) < 0) return false;   // (declared enemies' module objects only)
  uint32_t obj = gc::rd(b, standin + kBhModuleObjAt);
  if (!hubcore::block_ok(b, obj, 0xB4)) return false;
  switch (op) {
    case bh::EO_MOVE: gc::wrf(b, obj + 0xAC, (float)x), gc::wrf(b, obj + 0xB0, (float)y); return true;
    case bh::EO_KILL: hubcore::wr8(b, obj + 64, 1); return true;
    case bh::EO_BOSS_START: hubcore::wr8(b, standin + 62, 1); return true;   // (part E, F1)
    default: return false;
  }
}

// hod.enemy_shot (part C): one 60-byte request at the end of the module object's list +0x1C8 (+0x1CC begin, +0x1D0
// end, +0x1D4 capacity end), grown with the allocator and free the game writes into the template's module globals,
// filled as the templates fill their own (tools/cotmmodule/src/cotm_common.h NewRequest, FillShot): the exe's drain
// (82252A68, the stand-in's own update) fires it from the shot registry. Only from the enemy's own think (bh_game.h:
// the engine checks the worker's `thinking`), so no other writer races the list.
constexpr uint32_t kBhRequest = 0x3C, kBhRequestMax = 4096;
static bool behaviour_game_enemy_shot(void* c, uint8_t* b, uint32_t standin, const bh::EnemyShotReq& r) {
  int d = behaviour_game_enemy_decl(b, standin);
  if (d < 0) return false;
  const bh::EnemyDecl& decl = bh::g_enemy_decls[d];
  uint32_t alloc_at = decl.o.tmpl ? bhtmpl::kTemplates[decl.o.tmpl].alloc : 0;
  uint32_t obj = gc::rd(b, standin + kBhModuleObjAt);
  BhEnemyCopy cp{};
  AcquireSRWLockShared(&g_bh_enemy_lk);
  bool mine = behaviour_enemy_copy_of(gc::rd(b, obj), &cp) == d;
  ReleaseSRWLockShared(&g_bh_enemy_lk);
  if (!mine || !cp.tmpl_ok || !alloc_at || !hubcore::block_ok(b, obj, 0x2CC) || !hubcore::block_ok(b, decl.slot + alloc_at, 8))
    return false;   // (no template named, or the clone isn't its template: its allocator globals are unknown)
  const uint32_t v = obj + 0x1C8;
  uint32_t begin = gc::rd(b, v + 4), end = gc::rd(b, v + 8), cap = gc::rd(b, v + 0xC), at = 0;
  if (begin && end >= begin && cap >= end + kBhRequest && hubcore::block_ok(b, end, kBhRequest)) {
    at = end;
  } else {
    uint32_t size = begin && end > begin ? (end - begin) / kBhRequest : 0, count = size * 2 > 8 ? size * 2 : 8;
    uint32_t alloc = gc::rd(b, decl.slot + alloc_at), release = gc::rd(b, decl.slot + alloc_at + 4);
    if (!alloc || size > kBhRequestMax || (size && !hubcore::block_ok(b, begin, size * kBhRequest))) return false;
    uint64_t a[1] = {count * kBhRequest}, r3 = 0;
    if (!hub::call(c, b, alloc, a, 1, &r3)) return false;
    uint32_t fresh = (uint32_t)r3;
    if (!fresh || !hubcore::block_ok(b, fresh, count * kBhRequest)) return false;
    if (size && !hubcore::gcopy(b, fresh, begin, size * kBhRequest)) return false;
    if (begin && release) {
      a[0] = begin;
      hub::call(c, b, release, a, 1);
    }
    gc::wr(b, v + 4, fresh);
    gc::wr(b, v + 0xC, fresh + count * kBhRequest);
    at = fresh + size * kBhRequest;
  }
  for (uint32_t i = 0; i < kBhRequest; i += 4) gc::wr(b, at + i, 0);
  gc::wrf(b, at + 0x00, (float)r.x);
  gc::wrf(b, at + 0x04, (float)r.y);
  gc::wr(b, at + 0x10, r.category);
  gc::wr(b, at + 0x14, r.id);
  gc::wr(b, at + 0x18, r.marker);
  // (its argument +0x20, as the shot's own base passes it: the bone (8, 24) needs 1, the thrown bone; 0 makes a bone
  // spawner that sends a second bone itself; the Decapiclops shot (0, 86) gets 1, its aimed eye shot, as no name says
  // "dokugan bomb" here. hodai_vm.h shot_arg, the AI engines' rule; B-api-shot-bone-spawner)
  gc::wr(b, at + 0x20, hodai::shot_arg((int)r.category, (int)r.id));
  gc::wrf(b, at + 0x24, gc::rdf(b, obj + 0x1F0) * (float)r.power);
  gc::wr(b, at + 0x28, r.attributes);
  gc::wrf(b, at + 0x2C, gc::rdf(b, obj + 0x1E0));
  hubcore::wr8(b, at + 0x30, 0);   // (the registry path: 8248DB90 with velocity and attack)
  gc::wrf(b, at + 0x34, 65.536f * 18.0f);
  uint32_t owner = gc::rd(b, obj + 0x2C8);
  gc::wr(b, at + 0x38, owner && hubcore::block_ok(b, owner + 0x18, 4) ? gc::rd(b, owner + 0x18) : 0xFFFFFFFFu);
  gc::wr(b, v + 8, at + kBhRequest);
  return true;
}

// ---- the behaviour mods' own shots (plan part D): DLL shot module clones at a clone slot (shot lines). The shot
// constructor 8248DB90 (r3 the exe wrapper, 0x1CC bytes) loads the shot module and keeps its module object at wrapper
// +0x180 (ENEMY_AI.md §2.2, cotm_orb_spell.h); after it, a module object whose vtable lies in a declared shot slot gets
// that declaration's vtable copy (the enemies' block and table, at its declaration's place) whose s9 update (+36) is
// the thunk "behaviour"/"shot_think": the template's update beside (before the handlers) or not at all (instead; the
// exe still moves the shot by its velocity), the mod's shot_think handlers. hod.shot_end: at its next think the
// template's own end (legion_body: velocity 0, state +0x324 = 4, then its update, which destroys it).
// Part D2: the skill factory's shots (82487EF8 -> the simple constructor 8248E1C8: same r3, same +0x180; the souls'
// and the Lightning Orb's) get the same copy from a hub row after 8248E1C8. Template zombie_soul (the R. Zombie soul):
// its end is velocity 0 and its timer +0x320 past its limit +0x32C at every think from then on (the template's update
// ends and destroys it, cotm_orb_spell.h End); its "end now" s16 (+64) is the thunk "behaviour"/"shot_end_now", which
// hod.shot_keep makes swallow the call (counted: the shot's `ends`, the compiled bomb's hit-while-flying).
// hod.spawn_shot: the skill factory with the shot's owner handle (wrapper +0xA4), as the compiled orb's SpawnPiece.
constexpr uint32_t kBhShotModuleAt = 0x180, kBhShotUpdateAt = 36, kBhShotWrapperBytes = 0x1CC;
constexpr uint32_t kBhFnSkillFactory = 0x82487EF8;
constexpr int kBhShotMap = 1024;
struct BhShotState {
  uint32_t obj, wrapper;
  uint8_t end;   // 0 none, 1 asked (hod.shot_end), 2 done (the template's update only from then on)
  bool keep;     // hod.shot_keep: the template's "end now" (s16) is swallowed
  uint32_t ends; // how many it swallowed
  uint8_t mode;  // (part E, S4) hod.shot_mode: 0 its line's, 1 beside, 2 instead
  bool die;      // (part E, S3) hod.shot_end(s, "die"): legion_body's death spray (state 2)
  // (shot_path, WASM_LOADTIME_COMPILE.md 15.4: set at the first think of a shot whose line has option path)
  bool path_on;     // its origin is taken
  int8_t mirror;    // -1: it started moving left (velocity +0x64 < 0): the x answer is mirrored
  float ox, oy;     // where it started (the module object's +0x5C/+0x60 before its first think)
  double age;       // seconds, summed from the think's dt
};
static BhShotState g_bh_shot_map[kBhShotMap];   // (under g_bh_enemy_lk)
static bool behaviour_shot_pair_ok(uint8_t* b, uint32_t obj, uint32_t wrapper) {
  return obj && wrapper && hubcore::block_ok(b, wrapper, kBhShotWrapperBytes) &&
         gc::rd(b, wrapper + kBhShotModuleAt) == obj && (gc::rd(b, wrapper + 8) & 0x38);
}
static void behaviour_shot_map_put(uint8_t* b, uint32_t obj, uint32_t wrapper) {   // (under g_bh_enemy_lk)
  uint32_t h = (obj >> 2) * 2654435761u % kBhShotMap;
  int pick = -1;
  for (int i = 0; i < 16; i++) {
    int s = (int)((h + (uint32_t)i) % kBhShotMap);
    if (g_bh_shot_map[s].obj == obj) {
      pick = s;
      break;
    }
    if (pick < 0 && (!g_bh_shot_map[s].obj || !behaviour_shot_pair_ok(b, g_bh_shot_map[s].obj, g_bh_shot_map[s].wrapper)))
      pick = s;
  }
  if (pick < 0) pick = (int)(h % kBhShotMap);
  g_bh_shot_map[pick] = {obj, wrapper, 0};
}
static int behaviour_shot_map_find(uint8_t* b, uint32_t obj) {   // (under g_bh_enemy_lk)
  uint32_t h = (obj >> 2) * 2654435761u % kBhShotMap;
  for (int i = 0; i < 16; i++) {
    int s = (int)((h + (uint32_t)i) % kBhShotMap);
    if (g_bh_shot_map[s].obj == obj) return behaviour_shot_pair_ok(b, obj, g_bh_shot_map[s].wrapper) ? s : -1;
  }
  return -1;
}
static bool behaviour_shots_when() {
  for (int i = 0; i < bh::g_nenemy_decls; i++)
    if (bh::g_enemy_decls[i].shot) return true;
  return false;
}
// 8248DB90 after: the wrapper's module object gets its declaration's vtable copy
static void behaviour_shot_made(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t wrapper = (uint32_t)reg(c, 3);
  next(c, b);
  if (!wrapper || !hubcore::block_ok(b, wrapper, kBhShotWrapperBytes)) return;
  uint32_t obj = gc::rd(b, wrapper + kBhShotModuleAt);
  if (!obj || !hubcore::block_ok(b, obj, 0x44)) return;
  uint32_t vt = gc::rd(b, obj);
  int d = bh::enemy_decl_of_addr(vt);
  if (d < 0 || d >= kBhEnemyCopies || !bh::g_enemy_decls[d].shot) return;
  const bh::EnemyDecl& decl = bh::g_enemy_decls[d];
  uint32_t think = hub::thunk("behaviour", "shot_think"), end_now = hub::thunk("behaviour", "shot_end_now");
  uint32_t bytes = behaviour_vt_bytes(decl);
  if (!think || !bytes || !hubcore::block_ok(b, vt, bytes)) return;
  if (!behaviour_vt_fits(b, vt, bytes)) return behaviour_vt_short_log(decl, d, vt, bytes);
  uint32_t block = hub::block(d < kBhShotsPerBlock ? "behaviour-shots" : "behaviour-shots-2", kBhShotBlock, c, b);
  if (!block || block == hub::kRefused) return;
  uint32_t copy = block + (uint32_t)(d % kBhShotsPerBlock) * kBhShotCopyBytes, orig = gc::rd(b, vt + kBhShotUpdateAt);
  AcquireSRWLockExclusive(&g_bh_enemy_lk);
  BhEnemyCopy& e = g_bh_enemy_copy[d];
  bool ok = true;
  if (!e.copy || e.orig_vt != vt || e.orig_think != orig || gc::rd(b, copy) != gc::rd(b, vt)) {
    ok = orig && orig != think && hubcore::gcopy(b, copy, vt, bytes);
    if (ok) {
      BhEnemyCopy n = {vt, copy, orig, 0, 0, 0, true, 0};   // (orig_think: the module's own s9 update)
      int why = 0;
      if (decl.o.tmpl) n.tmpl_ok = behaviour_tmpl_match(b, decl.slot, orig, decl.o.tmpl, &why);
      gc::wr(b, copy + kBhShotUpdateAt, think);
      uint32_t en_at = decl.o.tmpl ? 4u * bhtmpl::kTemplates[decl.o.tmpl].end_now : 0;
      if (en_at && en_at != kBhShotUpdateAt && en_at < bytes && n.tmpl_ok && end_now) {   // (its "end now": hod.shot_keep)
        n.orig_end_now = gc::rd(b, vt + en_at);
        if (n.orig_end_now && n.orig_end_now != end_now) gc::wr(b, copy + en_at, end_now);
        else n.orig_end_now = 0;
      }
      bool first = !e.copy;
      e = n;
      if (first) {
        logf("behaviour: shot %s (slot %08X) gets the shot think thunk (vtable %08X, %u slots, copied to %08X)", decl.id,
             (unsigned)decl.slot, (unsigned)vt, (unsigned)(bytes / 4), (unsigned)copy);
        if (!n.tmpl_ok) behaviour_tmpl_mismatch_log("shot", decl, orig, why);
      }
    }
  }
  if (ok) {
    behaviour_shot_map_put(b, obj, wrapper);
    gc::wr(b, obj, copy);
  }
  ReleaseSRWLockExclusive(&g_bh_enemy_lk);
}
// shot_path (WASM_LOADTIME_COMPILE.md 15.4), after the shot's own update and before its shot_think handlers: the
// position = where it started + the function's (dx, dy) at its age (x mirrored for a shot that started moving left),
// and the velocity the step from the position before this update (the path's last point), so a frame with no answer
// (the function off or failed) goes on along the path's tangent with the game's own movement. px/py/pvx: the position and x velocity read before
// this think's update (the origin and facing at the first one). No answer: nothing written (the shot's own path).
// Position +0x5C/+0x60 and velocity +0x64/+0x68 are the MODULE OBJECT's (as hod.shot's x/y/vx/vy, SF_X..SF_VY below):
// the wrapper's own +0x5C..+0x68 are other fields (writing the path there crashed the game, 7d 2026-12-03).
static void behaviour_shot_path(uint8_t* b, uint32_t obj, uint32_t wrapper, int d, double dt, float px, float py,
                                float pvx) {
  double age = 0;
  float ox = 0, oy = 0;
  int8_t mirror = 1;
  AcquireSRWLockExclusive(&g_bh_enemy_lk);
  int s = behaviour_shot_map_find(b, obj);
  bool ok = s >= 0 && g_bh_shot_map[s].wrapper == wrapper;
  if (ok) {
    BhShotState& st = g_bh_shot_map[s];
    if (!st.path_on) st.path_on = true, st.ox = px, st.oy = py, st.mirror = pvx < 0 ? -1 : 1, st.age = 0;
    st.age += dt;
    age = st.age, ox = st.ox, oy = st.oy, mirror = st.mirror;
  }
  ReleaseSRWLockExclusive(&g_bh_enemy_lk);
  double dx = 0, dy = 0;
  if (!ok || !std::isfinite(ox) || !std::isfinite(oy) || !bh::ev_pure_path(d, age, &dx, &dy)) return;
  const double x = ox + mirror * dx, y = oy + dy;
  if (!std::isfinite(x) || !std::isfinite(y) || !hubcore::block_ok(b, obj, 0x6C)) return;
  if (std::isfinite(px) && std::isfinite(py))   // (px/py: the path's last point from the 2nd frame on, so the step)
    gc::wrf(b, obj + 0x64, (float)((x - px) / dt)), gc::wrf(b, obj + 0x68, (float)((y - py) / dt));
  gc::wrf(b, obj + 0x5C, (float)x), gc::wrf(b, obj + 0x60, (float)y);
}
// The shot think thunk (r3 module object, f1 dt)
static void behaviour_shot_think(void* c, uint8_t* b) {
  uint32_t obj = (uint32_t)reg(c, 3), wrapper = 0;
  if (!obj || !hubcore::block_ok(b, obj, 0x44)) return;
  BhEnemyCopy cp{};
  uint8_t end = 0, mode = 0;
  bool die = false;
  AcquireSRWLockExclusive(&g_bh_enemy_lk);
  int d = behaviour_enemy_copy_of(gc::rd(b, obj), &cp), s = d >= 0 ? behaviour_shot_map_find(b, obj) : -1;
  if (s >= 0) {
    wrapper = g_bh_shot_map[s].wrapper, end = g_bh_shot_map[s].end, mode = g_bh_shot_map[s].mode, die = g_bh_shot_map[s].die;
    if (end == 1) g_bh_shot_map[s].end = 2;
  }
  ReleaseSRWLockExclusive(&g_bh_enemy_lk);
  if (d < 0 || !cp.orig_think) return;
  const bh::EnemyDecl& decl = bh::g_enemy_decls[d];
  uint64_t args[1] = {obj};
  double f1 = behaviour_f1(c), dt = f1;
  // (shot_path, 15.4: the origin and facing before the shot's first update; read here, kept in the map below)
  bool path = decl.o.path[0] && wrapper && !end && !bh::ts()->spawning;
  float px = 0, py = 0, pvx = 0;
  if (path && !hubcore::block_ok(b, obj, 0x6C)) path = false;   // (the module object's position / velocity, below)
  if (path) px = gc::rdf(b, obj + 0x5C), py = gc::rdf(b, obj + 0x60), pvx = gc::rdf(b, obj + 0x64);
  if (end && decl.o.tmpl && cp.tmpl_ok) {   // (spec v0.30 E: the template's end / die recipe: once, or each think)
    const bhtmpl::EnemyTemplateGen& T = bhtmpl::kTemplates[decl.o.tmpl];
    int r = die ? T.recipe_die : T.recipe_end;
    if (r >= 0 && (end == 1 || bhtmpl::kRecipes[r].each_think)) behaviour_run_recipe(b, obj, r);
  }
  bool off = behaviour_enemy_mod_off(d), spawning = bh::ts()->spawning;
  // (while a hod.spawn_shot runs on this worker, the factory may run a new shot's update: no handlers then, and an
  //  instead shot's template doesn't run either, as the compiled orb's pieces wait for their link)
  bool instead = mode ? mode == 2 : decl.instead;
  if (!wrapper || off || end || !instead) hub::call(c, b, cp.orig_think, args, 1, nullptr, &f1);
  if (!wrapper || off || end || spawning) return;
  if (!(dt > 0 && dt <= .25)) dt = 1.0 / 60;
  if (path) behaviour_shot_path(b, obj, wrapper, d, dt, px, py, pvx);
  bh::GameScope scope(c, b);
  bh::ev_shot_think(wrapper, d, dt);
}
// The "end now" thunk (the template's end_now slot, zombie_soul's s16; r3 module object): swallowed while hod.shot_keep is on and the shot
// is not ending, else the module's own
static void behaviour_shot_end_now(void* c, uint8_t* b) {
  uint32_t obj = (uint32_t)reg(c, 3);
  if (!obj || !hubcore::block_ok(b, obj, 0x44)) return;
  BhEnemyCopy cp{};
  bool swallow = false;
  AcquireSRWLockExclusive(&g_bh_enemy_lk);
  int d = behaviour_enemy_copy_of(gc::rd(b, obj), &cp), s = d >= 0 ? behaviour_shot_map_find(b, obj) : -1;
  if (s >= 0 && g_bh_shot_map[s].keep && !g_bh_shot_map[s].end && !behaviour_enemy_mod_off(d)) {
    swallow = true;
    g_bh_shot_map[s].ends++;
  }
  ReleaseSRWLockExclusive(&g_bh_enemy_lk);
  if (swallow || d < 0 || !cp.orig_end_now) return;
  uint64_t args[4] = {obj, reg(c, 4), reg(c, 5), reg(c, 6)};
  double f1 = behaviour_f1(c);
  hub::call(c, b, cp.orig_end_now, args, 4, nullptr, &f1);
}
// The bridge's shot reads and writes (bh_game.h ShotField / ShotOp): a declared shot's module object
static uint32_t behaviour_shot_obj(uint8_t* b, uint32_t wrapper, int* d, BhEnemyCopy* cp) {
  if (!hubcore::block_ok(b, wrapper, kBhShotWrapperBytes) || !(gc::rd(b, wrapper + 8) & 0x38)) return 0;
  uint32_t obj = gc::rd(b, wrapper + kBhShotModuleAt);
  if (!obj || !hubcore::block_ok(b, obj, 0x220)) return 0;
  AcquireSRWLockShared(&g_bh_enemy_lk);
  *d = behaviour_enemy_copy_of(gc::rd(b, obj), cp);
  ReleaseSRWLockShared(&g_bh_enemy_lk);
  return *d >= 0 && bh::g_enemy_decls[*d].shot ? obj : 0;
}
static int behaviour_game_shot_decl(uint8_t* b, uint32_t wrapper) {
  int d = -1;
  return behaviour_shot_obj(b, wrapper, &d, nullptr) ? d : -1;
}
static bool behaviour_game_shot_field(uint8_t* b, uint32_t wrapper, int field, double* out) {
  int d = -1;
  uint32_t obj = behaviour_shot_obj(b, wrapper, &d, nullptr);
  if (!obj) return false;
  switch (field) {
    case bh::SF_X: return *out = gc::rdf(b, obj + 0x5C), true;
    case bh::SF_Y: return *out = gc::rdf(b, obj + 0x60), true;
    case bh::SF_VX: return *out = gc::rdf(b, obj + 0x64), true;
    case bh::SF_VY: return *out = gc::rdf(b, obj + 0x68), true;
    case bh::SF_MARKER: {   // (the wrapper's, which 8248DB90 writes from request +0x18 for every registry shot, the one
                            //  the compiled Cerberus's orbs read, cotm_orb_spell.h EnemyRow; else the module's copy
                            //  +0x21C: what a template's object keeps there is its own, never read first)
      uint32_t m = gc::rd(b, wrapper + 0x170);
      return *out = (double)(m ? m : gc::rd(b, obj + 0x21C)), true;
    }
    case bh::SF_OWNER: {
      uint32_t e = gc::entity_of(b, gc::rd(b, wrapper + 0xA4));
      *out = e && hubcore::block_ok(b, e, 0x1D4) && gc::is_enemy(b, e) ? (double)e : 0;
      return true;
    }
    case bh::SF_CASTER: {
      uint32_t e = gc::entity_of(b, gc::rd(b, wrapper + 0xA4));
      return *out = e && hubcore::block_ok(b, e, 0x10) ? (double)e : 0, true;
    }
    case bh::SF_LEVEL: {   // (block_ok needs 4 bytes or more: the byte's own word)
      // The module's +0x204 is a copy: the skill factory 82487EF8 hands its level (r9) to the registry constructor
      // 8248E1C8 as r10, which stores it at wrapper +0x9E (`stb r18,158(r31)`, also its skill-power argument), and the
      // wrapper's per-frame push 82491D08 (bit 0x8: s92 <- wrapper +0x9E) writes it to the module at the shot's first
      // update [code]. Until then the module reads 0 (cast_skill's return, the spawn event: B-proxy-shot-level-zero-
      // before-update, game-seen 2026-12-07 07:23). A 0 there takes the wrapper's byte (the full constructor 8248DB90
      // writes 0 to it, so its shots read as before); after the first push both hold the same value.
      if (!hubcore::block_ok(b, obj + 0x204, 4)) return false;
      uint8_t v = hubcore::rd8(b, obj + 0x204);
      if (!v) v = hubcore::rd8(b, wrapper + 0x9E);   // (the wrapper: block_ok'd whole by behaviour_shot_obj)
      return *out = v, true;
    }
    case bh::SF_STRUCK: {
      uint32_t lo = gc::rd(b, wrapper + 0xB8), hi = gc::rd(b, wrapper + 0xBC), v = (lo * 0x9E3779B1u) ^ hi;
      return *out = (!lo && !hi) ? 0 : (v ? v : 1), true;
    }
    case bh::SF_ENDS: {   // (a template with an end_now slot)
      BhEnemyCopy cp{};
      int dd = -1;
      if (!behaviour_shot_obj(b, wrapper, &dd, &cp) || !cp.tmpl_ok || !cp.orig_end_now) return false;
      AcquireSRWLockShared(&g_bh_enemy_lk);
      int s = behaviour_shot_map_find(b, obj);
      uint32_t n = s >= 0 && g_bh_shot_map[s].wrapper == wrapper ? g_bh_shot_map[s].ends : 0;
      ReleaseSRWLockShared(&g_bh_enemy_lk);
      return s >= 0 ? (*out = n, true) : false;
    }
    default: {   // (spec v0.30 D: a catalogued field or sign of the shot's template and base)
      BhEnemyCopy cp{};
      int dd = -1;
      if (field < bh::kTmplFieldCode || !behaviour_shot_obj(b, wrapper, &dd, &cp)) return false;
      return behaviour_tmpl_field_read(b, obj, dd, cp.tmpl_ok, field, out);
    }
  }
}
static bool behaviour_game_shot_op(uint8_t* b, uint32_t wrapper, int op, double x, double y) {
  int d = -1;
  BhEnemyCopy cp{};
  uint32_t obj = behaviour_shot_obj(b, wrapper, &d, &cp);
  if (!obj) return false;
  switch (op) {
    case bh::SO_MOVE: gc::wrf(b, obj + 0x64, (float)x), gc::wrf(b, obj + 0x68, (float)y); return true;
    case bh::SO_PLACE: gc::wrf(b, obj + 0x5C, (float)x), gc::wrf(b, obj + 0x60, (float)y); return true;
    case bh::SO_KEEP: {
      if (!cp.tmpl_ok || !cp.orig_end_now) return false;   // (a template with an end_now slot)
      AcquireSRWLockExclusive(&g_bh_enemy_lk);
      int s = behaviour_shot_map_find(b, obj);
      bool ok = s >= 0 && g_bh_shot_map[s].wrapper == wrapper;
      if (ok) g_bh_shot_map[s].keep = x != 0;
      ReleaseSRWLockExclusive(&g_bh_enemy_lk);
      return ok;
    }
    case bh::SO_END: {
      uint8_t t = bh::g_enemy_decls[d].o.tmpl;   // (its template's end or die recipe only)
      if (!t || !cp.tmpl_ok || (x != 0 ? bhtmpl::kTemplates[t].recipe_die : bhtmpl::kTemplates[t].recipe_end) < 0) return false;
      AcquireSRWLockExclusive(&g_bh_enemy_lk);
      int s = behaviour_shot_map_find(b, obj);
      bool ok = s >= 0 && g_bh_shot_map[s].wrapper == wrapper && g_bh_shot_map[s].end == 0;
      if (ok) g_bh_shot_map[s].end = 1, g_bh_shot_map[s].die = x != 0;
      ReleaseSRWLockExclusive(&g_bh_enemy_lk);
      return ok;
    }
    case bh::SO_MODE: {   // (part E, S4)
      if (!(x >= 0 && x <= 2)) return false;
      AcquireSRWLockExclusive(&g_bh_enemy_lk);
      int s = behaviour_shot_map_find(b, obj);
      bool ok = s >= 0 && g_bh_shot_map[s].wrapper == wrapper;
      if (ok) g_bh_shot_map[s].mode = (uint8_t)x;
      ReleaseSRWLockExclusive(&g_bh_enemy_lk);
      return ok;
    }
    default: return false;
  }
}

// Part E (E1, E3): sprites. A layer (0x84 bytes): +0x00 animation, +0x10 speed, +0x1C apply, +0x28/+0x2B request
// bytes, +0x29 shown, +0x30 2 = mirrored (u32), +0x38/+0x3C scale, +0x50 rotation, +0x54 time, +0x5C palette (u16)
// (cotm_common.h SpriteRequest, cerbs_module.cpp, cotm_puppet_shot.h Draw).
static void behaviour_layer_set(uint8_t* b, uint32_t l, const bh::SpriteSet& s, bool request) {
  if (s.has & bh::SS_ANIM) {
    if (request) {   // (the enemies' animation request, as the Bat's flight start)
      gc::wr(b, l + 0x00, s.anim);
      gc::wrf(b, l + 0x54, 0.0f);
      hubcore::wr8(b, l + 0x2B, 1);
      hubcore::wr8(b, l + 0x28, 0);
      hubcore::wr8(b, l + 0x1C, 1);
      gc::wrf(b, l + 0x10, 1.0f);
    } else if (gc::rd(b, l + 0x00) != s.anim) {   // (the shots': only a change)
      gc::wr(b, l + 0x00, s.anim);
      hubcore::wr8(b, l + 0x1C, 1);
      gc::wrf(b, l + 0x10, 1.0f);
    }
  }
  if (s.has & bh::SS_SHOWN) hubcore::wr8(b, l + 0x29, s.shown ? 1 : 0);
  if (s.has & bh::SS_FLIP) gc::wr(b, l + 0x30, s.flip ? 2 : 0);
  if (s.has & bh::SS_PALETTE) hubcore::wr16(b, l + 0x5C, s.palette);
  if (s.has & bh::SS_ROT) gc::wrf(b, l + 0x50, s.rot);
  if (s.has & bh::SS_SX) gc::wrf(b, l + 0x38, s.sx);
  if (s.has & bh::SS_SY) gc::wrf(b, l + 0x3C, s.sy);
}
static bool behaviour_game_enemy_sprite(uint8_t* b, uint32_t standin, const bh::SpriteSet& s) {
  int d = behaviour_game_enemy_decl(b, standin);
  if (d < 0) return false;
  uint32_t obj = gc::rd(b, standin + kBhModuleObjAt);
  BhEnemyCopy cp{};
  AcquireSRWLockShared(&g_bh_enemy_lk);
  bool mine = behaviour_enemy_copy_of(gc::rd(b, obj), &cp) == d;
  ReleaseSRWLockShared(&g_bh_enemy_lk);
  uint8_t t = bh::g_enemy_decls[d].o.tmpl;
  int32_t sp = t ? bhtmpl::kTemplates[t].sprite : -1;   // (the template's sprite pointer: the Bat's sprite, Legion's layer 0)
  if (!mine || !cp.tmpl_ok || sp < 0) return false;
  uint32_t at = (uint32_t)sp;
  if (!hubcore::block_ok(b, obj + at, 4)) return false;
  uint32_t l = gc::rd(b, obj + at);
  if (!l || !hubcore::block_ok(b, l, 0x84)) return false;
  behaviour_layer_set(b, l, s, true);
  return true;
}
static bool behaviour_game_shot_sprite(uint8_t* b, uint32_t wrapper, const bh::SpriteSet& s) {
  int d = -1;
  BhEnemyCopy cp{};
  uint32_t obj = behaviour_shot_obj(b, wrapper, &d, &cp);
  uint8_t t = obj ? bh::g_enemy_decls[d].o.tmpl : 0;
  int32_t sp = t ? bhtmpl::kTemplates[t].sprite : -1;   // (the template's layer pointer, and its extra layers' list)
  uint32_t xl = t ? bhtmpl::kTemplates[t].extra_layers : 0;
  if (!obj || !cp.tmpl_ok || sp < 0 || !hubcore::block_ok(b, obj + (uint32_t)sp, 4)) return false;
  uint32_t l = gc::rd(b, obj + (uint32_t)sp);
  if (l && hubcore::block_ok(b, l, 0x84)) behaviour_layer_set(b, l, s, false);
  if ((s.has & bh::SS_HIDE_LAYERS) && xl && hubcore::block_ok(b, obj + xl, 8)) {   // (the setup's extra layers, at most 8)
    uint32_t lb = gc::rd(b, obj + xl), le = gc::rd(b, obj + xl + 4);
    if (lb && le > lb && le - lb <= 8 * 0x84 && hubcore::block_ok(b, lb, le - lb))
      for (uint32_t x = lb; x < le; x += 0x84) hubcore::wr8(b, x + 0x29, 0);
  }
  return l != 0;
}

// hod.spawn_shot (part D2): the skill factory 82487EF8 (kind, id, owner handle, &xy, dir, 0, level, 0), as the
// compiled orb's SpawnPiece, the owner being the shot `from`'s (its wrapper +0xA4); xy in a small guest block of 64
// rotating 16-byte slots (several workers may spawn at once). The new shot's wrapper, or 0.
static std::atomic<uint32_t> g_bh_spawn_slot{0};
static uint32_t behaviour_game_spawn_shot(void* c, uint8_t* b, uint32_t from, const bh::ShotSpawn& r) {
  if (!hubcore::block_ok(b, from, kBhShotWrapperBytes) || !(gc::rd(b, from + 8) & 0x38)) return 0;
  uint32_t owner = gc::rd(b, from + 0xA4);
  if (!owner || owner == 0xFFFFFFFFu || !gc::entity_of(b, owner)) return 0;
  uint32_t block = hub::block("behaviour-spawn", 64 * 16, c, b);
  if (!block || block == hub::kRefused) return 0;
  uint32_t pos = block + (g_bh_spawn_slot.fetch_add(1) % 64) * 16;
  gc::wrf(b, pos, (float)r.x);
  gc::wrf(b, pos + 4, (float)r.y);
  uint64_t args[8] = {r.kind, r.id, owner, pos, (uint64_t)(int64_t)r.dir, 0, r.level, 0}, r3 = 0;
  if (!hub::call(c, b, kBhFnSkillFactory, args, 8, &r3)) return 0;
  uint32_t w = (uint32_t)r3 ? gc::entity_of(b, (uint32_t)r3) : 0;
  return w && hubcore::block_ok(b, w, kBhShotWrapperBytes) ? w : 0;
}

// Familiars G7: the skill factory's object for a player (its own entity handle, +4, as the owner: familiars.h's Faerie
// heal), xy in the spawn slots; the new object (entity_of the handle the factory answers), or 0
static uint32_t behaviour_game_cast_skill(void* c, uint8_t* b, uint32_t player, const bh::ShotSpawn& r) {
  if (!player || !gc::is_player(b, player)) return 0;
  uint32_t owner = gc::rd(b, player + 4);
  if (!owner || owner == 0xFFFFFFFFu || gc::entity_of(b, owner) != player) return 0;
  uint32_t block = hub::block("behaviour-spawn", 64 * 16, c, b);
  if (!block || block == hub::kRefused) return 0;
  uint32_t pos = block + (g_bh_spawn_slot.fetch_add(1) % 64) * 16;
  gc::wrf(b, pos, (float)r.x);
  gc::wrf(b, pos + 4, (float)r.y);
  // The factory's direction is the game's facing word, not a sign: the native cast (8244CA98) stores the character's
  // vt+648 answer at launcher +88 and 8246FB18 hands it to the factory as r7 (0 right, 1 left); the spawners test it
  // as non-zero = left (sub-weapons: 8248B820's flag 2 when it is 0, 82529F28 +380 / 8250E3B0 +388 = (dir != 0)).
  // r.dir is the API's 1 right / -1 left: passed as it was, every cast faced left (Dana's report, 2026-12-04: Nathan's
  // Pluto + Serpent second sub-weapon flew left whenever he faced right).
  uint64_t facing = r.dir < 0 ? 1 : 0;
  uint64_t args[8] = {r.kind, r.id, owner, pos, facing, 0, r.level, 0}, r3 = 0;
  if (!hub::call(c, b, kBhFnSkillFactory, args, 8, &r3)) return 0;
  return (uint32_t)r3 && (uint32_t)r3 != 0xFFFFFFFFu ? gc::entity_of(b, (uint32_t)r3) : 0;
}
// Familiars G8: the game's soul-steal orb 8253D6D0 (enemy handle, player handle, &xy, 1, 0), as familiars.h's
// soul_steal; and a game object's liveness: its own handle (+4) still names it in the game's handle table
static uint32_t behaviour_game_soul_orb(void* c, uint8_t* b, uint32_t enemy, uint32_t player, double x, double y) {
  if (!enemy || !player || !gc::is_player(b, player) || !gc::is_enemy(b, enemy)) return 0;
  uint32_t eh = gc::rd(b, enemy + 4), ph = gc::rd(b, player + 4);
  if (!eh || !ph || gc::entity_of(b, eh) != enemy || gc::entity_of(b, ph) != player) return 0;
  uint32_t block = hub::block("behaviour-spawn", 64 * 16, c, b);
  if (!block || block == hub::kRefused) return 0;
  uint32_t pos = block + (g_bh_spawn_slot.fetch_add(1) % 64) * 16;
  gc::wrf(b, pos, (float)x);
  gc::wrf(b, pos + 4, (float)y);
  uint64_t args[5] = {eh, ph, pos, 1, 0}, r3 = 0;
  if (!hub::call(c, b, 0x8253D6D0, args, 5, &r3)) return 0;
  return (uint32_t)r3 && (uint32_t)r3 != 0xFFFFFFFFu ? gc::entity_of(b, (uint32_t)r3) : 0;
}
static bh::Kind behaviour_kind(uint8_t* b, uint32_t obj);   // (the object events' kinds: below)
static int behaviour_game_object_kind(uint8_t* b, uint32_t object) {
  if (!object || !hubcore::block_ok(b, object, 12)) return -1;
  uint32_t h = gc::rd(b, object + 4);
  return h && h != 0xFFFFFFFFu && gc::entity_of(b, h) == object ? (int)behaviour_kind(b, object) : -1;
}
// hod.actors (v0.45): the game's own object handle table (the entity manager [0x8291D9F0] +0xAC begin / +0xB0 end,
// 16-byte entries {handle, object, ...} indexed by handle & 0xFFFF; gamecore.h entity_of) walked with plain reads. An
// entry counts only when its handle is not 0 / -1, the handle's low 16 bits are the entry's index and the object's own
// +4 is that handle (a freed or torn entry fails one of them: how the game marks a freed entry is not read [unchecked]).
// The kind is the object events' (behaviour_kind, +8 flags). -1: no stage
static int behaviour_game_actors(uint8_t* b, int kind, uint32_t* out, int max, uint32_t* walked) {
  char stage[8];
  *walked = 0;
  if (!behaviour_game_stage_name(b, stage, sizeof stage)) return -1;
  uint32_t m = gc::global(b, gc::G::entity_manager);
  if (!m || !hubcore::block_ok(b, m, 0xB4)) return 0;
  uint32_t table = gc::get(b, gc::F::entity_manager_table_begin, m), end = gc::get(b, gc::F::entity_manager_table_end, m);
  if (!table || end < table || end - table > 65536 * 16 || end - table < 16) return 0;
  uint32_t n = (end - table) / 16, i = 0;
  int got = 0;
  for (; i < n && got < max; i++) {
    uint32_t e = table + i * 16;
    if (!(i & 255) && !hubcore::block_ok(b, e, (n - i) * 16 < 4096 ? (n - i) * 16 : 4096)) break;   // (4 KB at a time)
    uint32_t h = gc::rd(b, e), o = gc::rd(b, e + 4);
    if (!h || h == 0xFFFFFFFFu || (h & 0xFFFF) != i || !o || !hubcore::block_ok(b, o, 12) || gc::rd(b, o + 4) != h)
      continue;
    if ((int)behaviour_kind(b, o) == kind) out[got++] = o;
  }
  *walked = i;
  return got;
}
// hod.preload_shot (v0.45): the game's per-request shot preload (kBhFnShotPreload, behaviour_preload_ok above)
static int behaviour_game_shot_preload(void* c, uint8_t* b, uint32_t category, uint32_t id) {
  if (category > 11 || id > 0xFFFF || !behaviour_preload_ok(b)) return -1;
  uint64_t a[2] = {category, id};
  return hub::call(c, b, kBhFnShotPreload, a, 2) ? 1 : -1;
}

// Host characters (spec v0.23, H5): the guest half (charhost.h) of the engine's bh_character.h
#include "charhost.h"

static int behaviour_game_owned(uint8_t* b, int type, int index);   // (G5: beside the item events below)
static bool behaviour_player_tmpl(uint8_t* b, uint32_t player, const char* name, size_t n, double* out, int* type);
static int behaviour_hooks(uint8_t* b, int tmpl, int8_t* st, int n);   // (hod.debug.hooks: beside player_tmpl)
static int64_t behaviour_game_saved_equip(uint8_t* b, int character, int slot);   // (beside behaviour_game_owned)
static bool behaviour_game_hurtbox_site(uint8_t* b);   // (hod.hurtbox: beside its row, behaviour_hurtbox_shape)
static int64_t behaviour_game_saved_mastery(uint8_t* b, int character, int index);   // (beside saved_equip)
static struct BehaviourGameInit {
  BehaviourGameInit() {
    bh::g_game = {&behaviour_game_call, &behaviour_game_field, &behaviour_game_set_mp, &behaviour_game_players,
                  &behaviour_game_stage_size, &behaviour_game_sound, &behaviour_game_strike,
                  &behaviour_game_guard_box, &behaviour_game_nearest_enemy, &behaviour_game_enemy_decl,
                  &behaviour_game_enemy_field, &behaviour_game_enemy_op, &behaviour_game_enemy_shot,
                  &behaviour_game_shot_decl, &behaviour_game_shot_field, &behaviour_game_shot_op,
                  &behaviour_host_rd, &behaviour_host_wr, &behaviour_game_spawn_shot,
                  &behaviour_game_enemy_sprite, &behaviour_game_shot_sprite, &behaviour_game_enemy_boxes,
                  &behaviour_game_owned, &behaviour_game_cast_skill, &behaviour_game_soul_orb,
                  &behaviour_game_object_kind, &behaviour_game_cell, &behaviour_game_camera,
                  &behaviour_game_music, &behaviour_game_music_now, &behaviour_game_stage_name,
                  &behaviour_player_tmpl, &behaviour_hooks,
                  &behaviour_game_saved_equip,
                  &behaviour_game_sound_h, &behaviour_game_stop_sound, &behaviour_game_sound_alive,   // (v0.45)
                  &behaviour_game_actors, &behaviour_game_shot_preload, &behaviour_game_hurtbox_site,
                  &behaviour_game_saved_mastery,   // (v0.69)
                  &behaviour_game_enemy_owned};    // (v0.74 hod.owns)
  }
} g_behaviour_game_init;

// The behaviour engine's cast art (behaviour/bh_draw_api.h): the mods' sprites loaded as glyphs.h loads the compiled
// glyphs' art (its Art helpers: the game's skill-resource preload by game path with the stage, the sprite lookup, the
// sprite draw on a scratch copy of the player's body sprite), all sharing one guest scratch block ("behaviour-art")
// under one lock. The files are checked at boot (the owner-draw hook's when: after the redirects are installed): a game
// file or one the Mod Loader serves, else the one HoD package that holds it (loaded from its device: bh_art.h).
static gc::Art* g_bh_art;                     // one per engine sprite (made at boot: behaviour_art_init)
static std::vector<uint32_t> g_bh_art_res;    // (an art pass's lookups, g_bh_nart of them: g_bh_art_lk held)
static SRWLOCK g_bh_art_lk = SRWLOCK_INIT;   // (every use of g_bh_art and the scratch block; then an Art's own lock)
// (held across game calls: every wait for it is bounded, srwwait.h; a timed-out draw is drawn without the mod's art)
static srwwait::Wait g_bh_art_wait = {"behaviour-art", srwwait::kDrawMs, 0};
static int g_bh_nart;                         // the sprites checked at boot (set once, before any hook runs)
static std::atomic<bool> g_bh_art_on{false};  // any of them is there
// a sprite that is not a game file: the one HoD package that holds it (bh_soundfind.h file_packages), else -1
static int behaviour_art_package(const char* rel, std::wstring& host) {
  std::vector<int> pk = bhsnd::file_packages(behaviour_content_dirs(), rel, &host);
  if (pk.size() > 1)
    logf("behaviour-art: %s is in %d packages (%02d and %02d): not drawn", rel, (int)pk.size(), pk[0], pk[1]);
  return pk.size() == 1 ? pk[0] : -1;
}
// its package's mount name (behaviour_pkg_mount), once the game code that call uses is as known (the sound check's)
static bool behaviour_art_mount(void* c, uint8_t* b, int pkg, char* out, size_t n) {
  return behaviour_snd_code_ok(b) && behaviour_pkg_mount(c, b, pkg, out, n);
}
static void behaviour_art_init() {
  static bool done;
  if (done) return;
  done = true;
  int n = bh::g_nsprites.load();
  bool any = false;
  if (n) {
    g_bh_art = new (std::nothrow) gc::Art[n]();
    try {
      g_bh_art_res.assign((size_t)n, 0);
    } catch (...) {
      delete[] g_bh_art, g_bh_art = nullptr;
    }
    if (!g_bh_art) {
      logf("behaviour-art: no memory for %d sprites: mod sprites are not drawn", n);
      n = 0;
    }
  }
  for (int i = 0; i < n; i++) {
    bh::SpriteAsset& s = bh::sprite_at(i);
    gc::Art& a = g_bh_art[i];
    a.id = "behaviour-art";
    a.rel = s.path;
    for (int k = 0; k < 4; k++) a.names[k] = s.names[k < s.nnames ? k : 0];   // (the lookup tries all 4: repeats)
    a.find_pkg = &behaviour_art_package;   // (a sprite in the mod's own package: GT-1b)
    a.mount = &behaviour_art_mount;
    bool on = gc::art_check(a, 0, true);
    bh::sprite_set_state(i, on, a.frames);
    any = any || on;
  }
  g_bh_nart = n;
  g_bh_art_on = any;
}
// After a player's update (before the engine's game scope opens: these are the proxy's own game calls): every sprite
// that is there loaded with the stage, and the engine told which ones the game has found
static void behaviour_art_keep(void* c, uint8_t* b, uint32_t owner, double dt) {
  if (!g_bh_art_on.load(std::memory_order_relaxed) || !owner || !gc::is_player(b, owner) || !(dt > 0)) return;
  if (!srwwait::srw_for(&g_bh_art_lk, false, g_bh_art_wait, "this update's art loads skipped (the next one retries)")) return;
  uint32_t manager = gc::rd(b, gc::kResourceManager), stage = bh::g_stage_gen.load(std::memory_order_relaxed);
  for (int i = 0; i < g_bh_nart; i++) {
    gc::Art& a = g_bh_art[i];
    if (!a.on.load(std::memory_order_relaxed)) continue;
    gc::art_keep(a, c, b, gc::rd(b, owner + 0x2C), (float)dt, stage);   // (a new stage: requested again, Gabriel Belmont report 2026-12-06)
    bh::sprite_set_ready(i, manager && a.found_for == manager);
  }
  ReleaseSRWLockExclusive(&g_bh_art_lk);
}
// One pass of a player's queued draws (g_bh_art_lk held)
struct BehaviourArtPass {
  void* c;
  uint8_t* b;
  uint32_t body;
  int index;                       // the drawing player's number
  uint32_t* res;                   // (this pass's lookups, g_bh_art_res: 0 not yet, 1 not found)
  int npal;                        // (this pass's palette_of lookups, found or not: never kept past the pass, as res)
  uint32_t pal_hash[8], pal_val[8];
  int cam_state;                   // (screen-space draws: 0 the camera not read yet this pass, 1 read, -1 none)
  BhScreenCam cam;
};
// palette_of (bh_draw_api.h): another loaded resource's palette table on a copy of the drawn resource, as the compiled
// Nathan's effect_palette (Dana's EffectPalette): the resource copied with its palette pointer +0x24 changed, nothing
// shared mutated. Guest block "behaviour-pal": a lookup sprite, then kBhPalSlots resource copies, one per (resource,
// palette) pair; a slot is rewritten with the same bytes at each use (as nathan.h's per-player copy), so a draw made
// earlier in the frame never sees it change (g_bh_art_lk). A name's palette is looked up again every pass (a pointer
// into a resource the game may unload is never kept), at most once per pass per name.
static const uint32_t kBhPalLookup = 0, kBhPalCopy = 192, kBhPalResBytes = 112;
static const int kBhPalSlots = 16;
static const uint32_t kBhPalBlock = kBhPalCopy + kBhPalSlots * kBhPalResBytes;
struct BhPalSlot { uint32_t manager, res, pal; };
static BhPalSlot g_bh_pal_slot[kBhPalSlots];
static int g_bh_pal_next;   // (round robin)
// The palette table of the resource named by FNV-1 hash (the game's sprite lookup on a copy of the instance body), or 0
static uint32_t behaviour_pal_of(BehaviourArtPass& p, uint32_t blk, uint32_t hash) {
  for (int i = 0; i < p.npal; i++)
    if (p.pal_hash[i] == hash) return p.pal_val[i];
  uint32_t lookup = blk + kBhPalLookup, res = 0;
  if (hubcore::gcopy(p.b, lookup, p.body, gc::kSpriteBytes)) {
    p.b[lookup] = 1;   // (our own guest memory)
    gc::wr(p.b, lookup + 8, hash);
    gc::wr(p.b, lookup + 12, 0);
    gc::wr(p.b, lookup + 0xA0, 0);
    uint64_t a[1] = {lookup}, busy = 1;   // (a resource still loading answers 1: bh_art.h, above art_resource)
    if (hub::call(p.c, p.b, gc::kFnSpriteLookup, a, 1, &busy) && !(uint32_t)busy) res = gc::rd(p.b, lookup + 12);
  }
  uint32_t pal = res ? gc::rd(p.b, res + 0x24) : 0;
  if (p.npal < 8) p.pal_hash[p.npal] = hash, p.pal_val[p.npal++] = pal;
  return pal;
}
// A copy of resource res with palette table pal, or 0
static uint32_t behaviour_pal_res(uint8_t* b, uint32_t blk, uint32_t res, uint32_t pal, uint32_t manager) {
  int at = -1;
  for (int i = 0; i < kBhPalSlots && at < 0; i++)
    if (g_bh_pal_slot[i].manager == manager && g_bh_pal_slot[i].res == res && g_bh_pal_slot[i].pal == pal) at = i;
  if (at < 0) {
    at = g_bh_pal_next;
    g_bh_pal_next = (at + 1) % kBhPalSlots;
    g_bh_pal_slot[at] = {manager, res, pal};
  }
  uint32_t copy = blk + kBhPalCopy + (uint32_t)at * kBhPalResBytes;
  if (!hubcore::gcopy(b, copy, res, kBhPalResBytes)) return 0;
  gc::wr(b, copy + 0x24, pal);
  return copy;
}
// The packet's 4 vertices (v) as the frame's rectangle (frame pixels, y down)
static void behaviour_art_rect(uint8_t* b, uint32_t v, float r[4]) {
  float x0 = 1e30f, x1 = -1e30f, y0 = 1e30f, y1 = -1e30f;
  for (uint32_t i = 0; i < 4; i++) {
    float x = gc::rdf(b, v + 40 * i), y = gc::rdf(b, v + 40 * i + 4);
    x0 = (std::min)(x0, x), x1 = (std::max)(x1, x), y0 = (std::min)(y0, y), y1 = (std::max)(y1, y);
  }
  r[0] = x0, r[1] = -y1, r[2] = x1 - x0, r[3] = y1 - y0;   // (the packet's y is up: the frame's top is its highest)
}
// The body sprite *(player +0x2C) of the stage's player in that owner slot (bh::owner_of_number of its number:
// hod.body_sprite's values, G1), or 0
static uint32_t behaviour_body_of(uint8_t* b, int number) {
  uint32_t list = gc::global(b, gc::G::char_table), handles = list ? gc::get(b, gc::F::player_list_handles, list) : 0;
  for (uint32_t i = 0; handles && i < 6; i++) {
    uint32_t o = gc::entity_of(b, gc::rd(b, handles + 4 * i));
    if (o && gc::is_player(b, o) && bh::owner_of_number(gc::number(b, o)) == number) return gc::rd(b, o + 0x2C);
  }
  return 0;
}
// A hod.draw palette_of draw made with the sprite's own palette (that resource not loaded yet): logged once
static void behaviour_draw_unloaded(int sprite, uint32_t name_hash) {
  static volatile LONG once;
  if (!InterlockedExchange(&once, 1))
    logf("behaviour: a draw of sprite %d used its own palette: its palette_of resource (name hash %08x) is not loaded "
         "yet (logged once)", sprite, name_hash);
}
static void behaviour_art_one(void* ud, const bh::DrawCmd& d, const bh::QuadVert* q) {
  BehaviourArtPass& p = *(BehaviourArtPass*)ud;
  int g = (int)d.sprite;
  gc::Art* a = nullptr;
  uint32_t src = p.body, res = 0, scr = 0;
  int body_no = -1;
  if (bh::sprite_is_body(g)) {   // (G1: that player's body sprite instance with its own resource, no swap)
    body_no = g - bh::kBodyAsset;
    src = body_no == p.index ? p.body : behaviour_body_of(p.b, body_no);
    res = src ? gc::rd(p.b, src + 12) : 0;
    scr = res ? hub::block("behaviour-art", gc::kScrBytes, p.c, p.b) : 0;   // (the mods' sprites' block, same lock)
    if (!res || !scr) return;
  } else {
    if (g < 0 || g >= g_bh_nart || !g_bh_art[g].on.load(std::memory_order_relaxed)) return;
    a = &g_bh_art[g];
    if (!p.res[g]) {
      // (only once the art keeper found it, bh_art.h art_resource_found: a draw made earlier left the texture invisible
      //  for the rest of the stage: the W3b observer drawing from the stage's first frame, game runs 2026-12-13 05:04
      //  and 17:32, while the same draws made once hod.sprite_ready was true showed, w3d_split 17:27)
      uint32_t r = gc::art_resource_found(*a, p.c, p.b, p.body, bh::g_stage_gen.load(std::memory_order_relaxed));
      p.res[g] = r ? r : 1;
    }
    res = p.res[g];
    if (res == 1 || d.frame >= a->frames) return;
  }
  uint32_t draw_res = a ? res : 0;   // (0: the body sprite's own)
  int row = d.palette >= 0 && d.palette <= 255 ? d.palette : -1;
  if (d.palette_of) {   // (palette_of: that resource's palette; until it is loaded, the sprite's own at row 0, logged once)
    uint32_t blk = hub::block("behaviour-pal", kBhPalBlock, p.c, p.b), manager = gc::rd(p.b, gc::kResourceManager);
    uint32_t base = a ? res : gc::rd(p.b, src + 12);
    uint32_t pal = blk && base && manager ? behaviour_pal_of(p, blk, d.palette_of) : 0;
    uint32_t copy = pal ? behaviour_pal_res(p.b, blk, base, pal, manager) : 0;
    bh::DrawPalPick pick = bh::draw_pal_pick(d.palette, copy != 0);
    if (pick.use_copy) draw_res = copy;
    else behaviour_draw_unloaded(g, d.palette_of);
    row = pick.row;
  }
  if ((d.screen || d.snap) && !p.cam_state) p.cam = behaviour_screen_cam(p.b), p.cam_state = p.cam.ok ? 1 : -1;
  if (d.screen && p.cam_state < 0) return;   // (no camera now: a screen-space draw has nowhere to go)
  bool add = d.blend == 1;
  uint32_t list = d.list <= bh::kMaxDrawList ? d.list | (d.layer_abs ? gc::kListAbsolute : 0) : 0xFF;   // (layer: v0.47)
  auto draw = [&](float x, float y, float sx, float sy, float op, float angle, bool flip, uint32_t rgb, int16_t px,
                  int16_t py) -> uint32_t {
    if (a)
      return gc::art_draw(*a, p.c, p.b, p.body, draw_res, d.frame, x, y, sx, sy, op, add, angle, flip, rgb, px, py, d.depth,
                          list, row);
    return gc::copy_draw(p.c, p.b, scr, src, draw_res, d.frame, x, y, sx, sy, op, add, angle, flip, rgb, px, py, d.depth,
                         list, row);
  };
  auto learn = [&](uint32_t v) {
    float r[4];
    behaviour_art_rect(p.b, v, r);
    if (a) bh::sprite_learn(g, d.frame, r[0], r[1], r[2], r[3]);
    else bh::body_learn(body_no, res, d.frame, r[0], r[1], r[2], r[3]);
  };
  if (d.kind == 0) {
    float x = d.x, y = d.y, sx = d.scale_x, sy = d.scale_y;
    if (d.screen) {   // (v0.66: screen pixels -> world ones now, on a whole back buffer pixel; texels per screen pixel)
      double ws = p.cam.k / p.cam.zoom;
      x = (float)behaviour_screen_x(p.cam, d.x), y = (float)behaviour_screen_y(p.cam, d.y);
      sx = (float)(d.scale_x * ws), sy = (float)(d.scale_y * ws);
    } else if (d.snap && p.cam_state > 0) {   // (v0.67: a world draw on whole back buffer pixels of the camera now)
      x = (float)behaviour_snap_x(p.cam, d.x), y = (float)behaviour_snap_y(p.cam, d.y);
      sx = (float)behaviour_snap_scale(p.cam, d.scale_x), sy = (float)behaviour_snap_scale(p.cam, d.scale_y);
    }
    if ((d.screen || (d.snap && p.cam_state > 0)) && d.angle == 0 && !d.flip) {
      // (v0.67: the game's sprite draw takes whole world pixels (copy_draw rounds x / y), about two back buffer pixels
      //  each, so the exact point above was lost: drawn unscaled at the rounded point, its 4 vertices (the frame's
      //  rectangle in frame pixels, y up, as the quads' route writes them) are then scaled and moved by what the
      //  rounding left, pivot included, so the draw lands where it was put, on whole back buffer pixels)
      //  The draw is given the scale the frame lands at (bh_screenfit.h, 2026-12-12): the game moves a frame's u / v
      //  by half a pixel of the size it expects, and at scale 1 a zoomed-out view garbled small letters.
      double rx = std::round((double)x), ry = std::round((double)y);
      if (!std::isfinite(sx) || !std::isfinite(sy)) return;   // (nothing to land: no stray frame at the point)
      bh::ScreenFit fit = bh::screen_fit(sx, sy);
      uint32_t packet = draw((float)rx, (float)ry, (float)fit.draw_sx, (float)fit.draw_sy, d.opacity, 0, false,
                             d.tint & 0xFFFFFF, 0, 0);
      uint32_t v = packet ? gc::rd(p.b, packet + 424) : 0;
      if (!v || !hubcore::block_ok(p.b, v, 160)) return;
      double dx = x - rx, dy = -(y - ry), px = d.pivot_x, py = d.pivot_y;
      for (uint32_t i = 0; i < 4; i++) {
        uint32_t at = v + 40 * i;
        float ox, oy;
        if (!bh::screen_fit_vertex(fit, gc::rdf(p.b, at), gc::rdf(p.b, at + 4), px, py, sx, sy, dx, dy, &ox, &oy)) continue;
        gc::wrf(p.b, at, ox);
        gc::wrf(p.b, at + 4, oy);
      }
      return;
    }
    uint32_t packet = draw(x, y, sx, sy, d.opacity, d.angle, d.flip != 0, d.tint & 0xFFFFFF,
                           (int16_t)d.pivot_x, (int16_t)d.pivot_y);
    uint32_t v = packet ? gc::rd(p.b, packet + 424) : 0;
    // (learned only from an unscaled, unrotated, unflipped draw: the packet's vertices are the frame's rectangle and
    //  the matrix carries the scale (823D2648 / 823D69E0, read 2026-12-12), but a scaled first draw once taught a wrong
    //  size: game test 2026-11-29, a flat plume)
    if (v && !d.screen && !d.snap && d.angle == 0 && !d.flip && d.scale_x == 1 && d.scale_y == 1 && d.pivot_x == 0 && d.pivot_y == 0 &&
        hubcore::block_ok(p.b, v, 160))
      learn(v);
    return;
  }
  // quads: the frame drawn at the quad's first vertex, its 4 vertices then moved (Shield Rod's route, shieldrod.h
  // draw_quad: x +0, y +4 (up), RGBA +28, u +32, v +36; the game's vertex order TL, BL, BR, TR)
  static const int kCorner[4] = {0, 3, 2, 1};   // (from the mod's TL, TR, BR, BL)
  for (uint32_t k = 0; k + 4 <= d.quad_count; k += 4) {
    const bh::QuadVert* m = q + k;
    bh::QuadVert sq[4];
    if (d.screen) {   // (v0.66: the quad's corners as world pixels of the camera now, each on a whole back buffer pixel)
      for (int i = 0; i < 4; i++)
        sq[i] = q[k + i], sq[i].x = (float)behaviour_screen_x(p.cam, q[k + i].x),
        sq[i].y = (float)behaviour_screen_y(p.cam, q[k + i].y);
      m = sq;
    }
    double rx = std::round((double)m[0].x), ry = std::round((double)m[0].y);
    uint32_t packet = draw((float)rx, (float)ry, 1, 1, 1, 0, false, 0xFFFFFF, 0, 0);
    uint32_t v = packet ? gc::rd(p.b, packet + 424) : 0;
    if (!v || !hubcore::block_ok(p.b, v, 160)) continue;
    learn(v);
    float u0 = gc::rdf(p.b, v + 32), u1 = u0, v0 = gc::rdf(p.b, v + 36), v1 = v0;
    float fx0 = gc::rdf(p.b, v), fx1 = fx0, fy0 = gc::rdf(p.b, v + 4), fy1 = fy0;   // (the frame at scale 1: its size)
    for (uint32_t i = 1; i < 4; i++) {
      u0 = (std::min)(u0, gc::rdf(p.b, v + 40 * i + 32)), u1 = (std::max)(u1, gc::rdf(p.b, v + 40 * i + 32));
      v0 = (std::min)(v0, gc::rdf(p.b, v + 40 * i + 36)), v1 = (std::max)(v1, gc::rdf(p.b, v + 40 * i + 36));
      fx0 = (std::min)(fx0, gc::rdf(p.b, v + 40 * i)), fx1 = (std::max)(fx1, gc::rdf(p.b, v + 40 * i));
      fy0 = (std::min)(fy0, gc::rdf(p.b, v + 40 * i + 4)), fy1 = (std::max)(fy1, gc::rdf(p.b, v + 40 * i + 4));
    }
    // (B-api-screen-quads-uv-zoom, 2026-12-13: the packet's u / v carry the game's half-pixel move for the frame at
    //  scale 1 (bh_screenfit.h quad_uv_game_move); the quad spans 0..1 and gets that move at the size it lands:
    //  per axis the edge (top or left) where the u / v changes most per world pixel)
    double ub = u0, us = u1 - u0, vb = v0, vs = v1 - v0, gmu = 0, gmv = 0;
    if (bh::quad_uv_game_move(u0, u1, v0, v1, &gmu, &gmv)) {
      auto len = [](const bh::QuadVert& e0, const bh::QuadVert& e1) { return std::hypot((double)e1.x - e0.x, (double)e1.y - e0.y); };
      double top = len(m[0], m[1]), left = len(m[0], m[3]), fw = (double)fx1 - fx0, fh = (double)fy1 - fy0;
      ub = (std::max)(bh::quad_uv_move(gmu, fw, top, (double)m[1].u - m[0].u), bh::quad_uv_move(gmu, fw, left, (double)m[3].u - m[0].u));
      vb = (std::max)(bh::quad_uv_move(gmv, fh, top, (double)m[1].v - m[0].v), bh::quad_uv_move(gmv, fh, left, (double)m[3].v - m[0].v));
      us = vs = 1;
    }
    for (uint32_t i = 0; i < 4; i++) {
      const bh::QuadVert& s = m[kCorner[i]];
      uint32_t at = v + 40 * i;
      gc::wrf(p.b, at, (float)(s.x - rx));
      gc::wrf(p.b, at + 4, (float)-(s.y - ry));
      gc::wr(p.b, at + 28, s.color << 8 | s.color >> 24);   // (0xAARRGGBB -> the vertex's RRGGBBAA)
      gc::wrf(p.b, at + 32, (float)(ub + us * s.u));
      gc::wrf(p.b, at + 36, (float)(vb + vs * s.v));
    }
  }
}
// pass 0 before the game's drawing of the player, 1 after
static void behaviour_art_pass(void* c, uint8_t* b, uint32_t player, int index, int pass) {
  BehaviourArtPass p = {c, b, gc::rd(b, player + 0x2C), index, nullptr, 0, {}, {}};
  if (!p.body) return;
  if (!srwwait::srw_for(&g_bh_art_lk, false, g_bh_art_wait, "this frame's mod art pass not drawn")) return;
  std::fill(g_bh_art_res.begin(), g_bh_art_res.end(), 0u);   // (the shared lookups: g_bh_art_lk held from here)
  p.res = g_bh_art_res.data();
  bh::ev_owner_draws(index, pass, &behaviour_art_one, &p);
  ReleaseSRWLockExclusive(&g_bh_art_lk);
}

// speed and jump modifiers (bh_move.h): the player's ctrl = [player +0x924], body = [ctrl +0x58]. Before the module
// update (82447D40: behaviour_module_update) +388 gets the speed chain's field (put back after, unless the game changed it meanwhile: Nathan's DssSpeedScope
// saves and restores the field inside the update and so keeps ours); after it a jump take-off from the current state
// object (ctrl +92 + 4 x state, its +4 the ctrl) gets the jump chain's k, only when the update entered a state (the
// state number +572 changed or its time +568 went back: a re-entry), so a later frame of the same jump never matches. Every machine, every player's copy: remote
// copies run the same module update with the same rules.
// attack_speed (v0.26): the chain's k for a player entity (1: none or no rules)
static double behaviour_attack_k(uint32_t entity) {
  if (!entity || bh::g_rules_live[bh::RT_MODIFIER].load(std::memory_order_relaxed) <= 0) return 1;
  bh::Kind kind = bh::K_NONE;
  uint64_t h = bh::obj_find(entity, &kind);
  double v = 100;
  if (!h || kind != bh::K_PLAYER || !bh::ev_modifiers(bh::MS_ATTACK_SPEED, h, -1, &v)) return 1;
  return bh::move_attack_k(v);
}
// a player's module template as the movement modifiers find it, without their log lines: a native player's by its ctrl
// vtable fingerprint (chg::base_template, cached per vtable), a host seat's clone only once charhost checked it
// (nullptr: none)
static const ::charhost::Template* behaviour_tmpl_quiet(uint8_t* b, uint32_t ctrl) {
  uint32_t vt = ctrl && hubcore::block_ok(b, ctrl, 4) ? gc::rd(b, ctrl) : 0;
  if (!vt) return nullptr;
  int id = chg::character_id(b, ctrl);
  if (id < 12 || id > 15) return chg::base_template(b, ctrl);
  const ::charhost::Template* t = bh::char_seat_template(id);
  AcquireSRWLockShared(&chg::g_lk);
  const chg::SeatClone& sc = chg::g_seat[id - 12];
  bool ok = t && sc.base && sc.ok && vt - t->vtable_rva == sc.base;
  ReleaseSRWLockShared(&chg::g_lk);
  return ok ? t : nullptr;
}
// a player attacking (ATTACK_SPEED_RE.md §5.1): the attack kind ctrl+608 in 0-5 (6: none), the busy byte ctrl+597, or
// the state ctrl+572 is its template's X / Y action state (53, the co-op skeleton form's throw: ctrl+608 stays 6 there
// and the throw is queued by time in state; B-proxy-attack-speed-state53). The template is looked up only in state 53,
// every template's action state (test_charhost checks the table), so other frames cost no lookup
static bool behaviour_attacking(uint8_t* b, uint32_t ctrl) {
  if (!ctrl || !hubcore::block_ok(b, ctrl, 612)) return false;
  if (gc::rd(b, ctrl + 608) <= 5 || hubcore::rd8(b, ctrl + 597) != 0) return true;
  uint32_t st = gc::rd(b, ctrl + 572);
  if (st != 53) return false;
  const ::charhost::Template* t = behaviour_tmpl_quiet(b, ctrl);
  return t && ::charhost::action_state(*t) == (int)st;
}
struct BehaviourMove {
  uint32_t ctrl = 0, body = 0;
  bool speed = false;
  float old388 = 0, new388 = 0;
  double k = 1;
  float vy = 0, time = 0;
  uint32_t state = 0;
  uint32_t jfield = 0;          // a take-off field scaled for this update (0: none)
  float jold = 0, jnew = 0;
  bool dash = false;            // backdash: body+400 written for this update (put back after)
  float old400 = 0, new400 = 0;
  double kk = 1;                // kick: the dive kick's k (1: none)
  int aj = -1;                  // air_jumps: the chain's count for a base-game player (-1: none)
  const ::charhost::Template* ajt = nullptr;   // (its module's template: the air-jump, take-off and reset states)
  int abd = 0;                  // air_backdash: the chain's count for a base-game player
  const ::charhost::Template* abt = nullptr;   // (its module's template, the hurt states; null: none)
  bool kgate = false;           // air_jumps: ctrl+598 written 1 before the update for a Down + Jump kick
};
// air_jumps (bh_move.h): per player ctrl, the state its last module update ended in and the air jumps counted since
// the last reset state. A state change between two updates (outside the module update) is seen at the next one
static const int kAirJumpRecs = 8;
struct BehaviourAirJumps {
  uint32_t ctrl;
  int last_state, count;
  uint64_t seen_ms;   // (its last update: a record unseen for kAirJumpsStaleMs starts again from 0, e.g. a new stage
};                    //  or the modifier made again; a full table takes the record seen longest ago)
static const uint64_t kAirJumpsStaleMs = 1000;   // (a pause in the air longer than this gives the count back: minor)
static BehaviourAirJumps g_air_jumps[kAirJumpRecs];
static SRWLOCK g_air_jumps_lk = SRWLOCK_INIT;
// After the module update: what to write to the air-jump byte ctrl+598 (-1 nothing); entered: the update entered a
// state (the number changed or its time went back)
static int behaviour_air_jumps_rec(uint32_t ctrl, int cur, bool entered, int n, const ::charhost::Template& t,
                                   uint32_t mode, bool in_water) {
  AcquireSRWLockExclusive(&g_air_jumps_lk);
  uint64_t now = GetTickCount64();
  BehaviourAirJumps *r = nullptr, *oldest = &g_air_jumps[0];
  for (auto& e : g_air_jumps) {
    if (e.ctrl == ctrl) r = &e;
    if (e.seen_ms < oldest->seen_ms) oldest = &e;   // (a free record has seen_ms 0: taken first)
  }
  if (r && now - r->seen_ms > kAirJumpsStaleMs) r->count = 0, r->last_state = cur, entered = false;
  if (!r) r = oldest, *r = {ctrl, cur, 0, now}, entered = false;   // (a new record: this update sets the baseline)
  r->seen_ms = now;
  if (cur != r->last_state) entered = true;
  r->last_state = cur;
  bh::move_air_jumps_ground(mode, in_water, &r->count);   // (every landing, not only states 17/18)
  int w = entered ? bh::move_air_jumps_step(cur, n, t.aj_state, t.aj_takeoff, t.aj_reset, &r->count) : -1;
  ReleaseSRWLockExclusive(&g_air_jumps_lk);
  return w;
}
// A host character's player whose air jumps an air_jumps modifier counts (its record seen in the last 250 ms: this
// update's): charhost_after's move.air_jumps_max counter leaves the byte to it
static bool behaviour_air_jumps_owned(uint32_t ctrl) {
  bool own = false;
  AcquireSRWLockShared(&g_air_jumps_lk);
  uint64_t now = GetTickCount64();
  for (auto& e : g_air_jumps)
    if (e.ctrl == ctrl && now - e.seen_ms <= 250) own = true;
  ReleaseSRWLockShared(&g_air_jumps_lk);
  return own;
}
// kick (bh_move.h move_kick_follow): per player ctrl, the speed its kick was given on the update that entered it, so
// the later updates of that kick can put it back after the game's fall cap (w 0: no kick of ours). Same table rules
// as the air jumps' (a full table takes the record seen longest ago)
struct BehaviourKick {
  uint32_t ctrl;
  float w;
  uint64_t seen_ms;
};
static BehaviourKick g_kicks[kAirJumpRecs];
static SRWLOCK g_kicks_lk = SRWLOCK_INIT;
// set: the kick of ctrl entered with speed w (0: ended); else: the speed to keep (0: none)
static float behaviour_kick_rec(uint32_t ctrl, bool set, float w) {
  AcquireSRWLockExclusive(&g_kicks_lk);
  uint64_t now = GetTickCount64();
  BehaviourKick *r = nullptr, *oldest = &g_kicks[0];
  for (auto& e : g_kicks) {
    if (e.ctrl == ctrl) r = &e;
    if (e.seen_ms < oldest->seen_ms) oldest = &e;
  }
  float out = 0;
  if (set) {
    if (!r && w != 0) r = oldest;
    if (r) *r = {ctrl, w, now};
  } else if (r && now - r->seen_ms <= kAirJumpsStaleMs) {   // (an old record: a kick we never saw end)
    r->seen_ms = now, out = r->w;
  }
  ReleaseSRWLockExclusive(&g_kicks_lk);
  return out;
}
// The module template the movement modifiers (air_jumps, can_kick, air_backdash) read their states from (null: none,
// logged). A base-game player: its module's (charhost.h base_template, which logs a module no template matches). A
// host character (ids 12-15; FAIL #299 2026-12-04, the Axe Armor host: all three skipped it without a word): its
// seat's template once charhost's seat check passed for the clone behind this ctrl (the same ctrl vtable at the
// template's rva and the template's fingerprints: the clone runs the template module's code, so its air-jump, landing
// and hurt states and its entry-150 word are the template's). *seat: the host seat, else -1. Each refusal is logged
// once per (ctrl vtable, stat) while the table has room.
static const int kMoveSaidRecs = 16;
struct BehaviourMoveSaid {
  uint32_t vt;
  uint32_t stats;   // (bit per bh stat id said)
};
static BehaviourMoveSaid g_move_said[kMoveSaidRecs];
static SRWLOCK g_move_said_lk = SRWLOCK_INIT;
static void behaviour_move_say(uint32_t vt, int stat, const char* fmt, ...) {
  bool say = false;
  AcquireSRWLockExclusive(&g_move_said_lk);
  BehaviourMoveSaid* r = nullptr;
  for (auto& e : g_move_said)
    if (e.vt == vt || (!r && !e.vt)) r = &e;
  if (r && !(r->vt == vt && (r->stats >> stat) & 1)) {
    if (r->vt != vt) *r = {vt, 0};
    r->stats |= 1u << stat, say = true;
  }
  ReleaseSRWLockExclusive(&g_move_said_lk);
  if (!say) return;
  char msg[256];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(msg, sizeof msg, fmt, ap);
  va_end(ap);
  logf("%s", msg);
}
static const char* behaviour_stat_name(int stat) {
  return stat == bh::MS_AIR_JUMPS ? "air_jumps" : stat == bh::MS_CAN_KICK ? "can_kick" : "air_backdash";
}
static const ::charhost::Template* behaviour_move_tmpl(uint8_t* b, uint32_t ctrl, int stat, int* seat) {
  *seat = -1;
  uint32_t vt = hubcore::block_ok(b, ctrl, 4) ? gc::rd(b, ctrl) : 0;
  int id = vt ? chg::character_id(b, ctrl) : -1;
  if (id < 12 || id > 15) return chg::base_template(b, ctrl);
  const ::charhost::Template* t = bh::char_seat_template(id);
  AcquireSRWLockShared(&chg::g_lk);
  const chg::SeatClone& sc = chg::g_seat[id - 12];
  bool ok = t && sc.base && sc.ok && vt - t->vtable_rva == sc.base;
  bool unchecked = t && vt - t->vtable_rva != sc.base;   // (charhost's set-up hasn't checked this clone yet: no line)
  ReleaseSRWLockShared(&chg::g_lk);
  if (!ok && unchecked) return nullptr;
  if (!ok) {
    behaviour_move_say(vt, stat, "behaviour: %s modifier: host character seat %d (ctrl vtable %08X): %s: no effect on "
                       "its players", behaviour_stat_name(stat), id, (unsigned)vt,
                       !t ? "no loaded mod names this seat" : "its clone did not pass charhost's check");
    return nullptr;
  }
  *seat = id;
  return t;
}
// hod.trace's template fields (follow-up B, bh_game.h player_tmpl): the player's module template as the movement
// modifiers find it (a native player's by its ctrl vtable fingerprint; a host seat's clone only once charhost checked
// it), without their log lines; then a field of it by name, or "grounded" (as hod.grounded: air_mode in the
// template's grounded list). Plain guest reads.
static bool behaviour_player_tmpl(uint8_t* b, uint32_t player, const char* name, size_t n, double* out, int* type) {
  uint32_t ctrl = player && hubcore::block_ok(b, player, 0x928) ? gc::get(b, gc::F::player_ctrl, player) : 0;
  const ::charhost::Template* t = behaviour_tmpl_quiet(b, ctrl);
  if (!t) return false;
  bool grounded = n == 8 && !memcmp(name, "grounded", 8);
  const ::charhost::Field* f = grounded ? ::charhost::field_named(*t, "air_mode", 8) : ::charhost::field_named(*t, name, n);
  double v = 0;
  if (!f || !behaviour_host_rd(b, player, f->obj, f->off, f->type, &v)) return false;
  if (grounded) *out = ::charhost::in_list(t->grounded, t->ngrounded, (int)v) ? 1 : 0, *type = 1;
  else *out = v, *type = f->type == ::charhost::FT_F32 ? 0 : 2;
  return true;
}
// hod.debug.hooks (follow-up B part 7, bh_game.h hooks): host template tmpl's fingerprinted functions, checked in a
// module of it in memory: a host seat's clone of it first (its image base once charhost met it, checked or not), else
// a base player module this start met (chg::base_template's cache: filled by an air_jumps / can_kick / air_backdash
// modifier, a template field read (hod.trace, hod.input.hold_for's `when`) or base-module motions on such a player).
// A title-update module (the plain constructor fingerprint fails, the TU2 one holds) is checked by its TU2 constructor
// and TryHurt; its other functions have no TU2 fingerprint and are -2 (unchecked), not missing. -1: the template has
// no such function. A module no longer mapped reads as missing. Plain guest reads.
static int behaviour_hooks(uint8_t* b, int tmpl, int8_t* st, int n) {
  if (tmpl < 0 || tmpl >= ::charhost::kNumTemplates || n < 7) return 0;
  const ::charhost::Template& t = ::charhost::kTemplates[tmpl];
  uint32_t base = 0;
  int where = 0, tu2 = -1;
  for (int s = 12; s <= 15 && !base; s++) {
    if (bh::char_seat_template(s) != &t) continue;
    AcquireSRWLockShared(&chg::g_lk);
    base = chg::g_seat[s - 12].base;
    ReleaseSRWLockShared(&chg::g_lk);
    if (base) where = s;
  }
  if (!base) {
    AcquireSRWLockShared(&chg::g_base_tmpl_lk);
    for (const auto& e : chg::g_base_tmpl)
      if (e.vt && e.t == &t) {
        base = e.vt - t.vtable_rva, where = 1;
        break;
      }
    ReleaseSRWLockShared(&chg::g_base_tmpl_lk);
    for (int k = 0; base && k < ::charhost::kNumBaseTu2; k++)
      if (::charhost::kBaseTu2[k].tmpl == tmpl) tu2 = k;
  }
  if (!base) return 0;
  const ::charhost::Sig* sigs[7] = {&t.ctor, &t.tryhurt, &t.nofloor, &t.command, &t.voice_silent, &t.start_motion,
                                    &t.slot_accept};
  bool tu2_module = tu2 >= 0 && !chg::sig_ok(b, base, t.ctor) && chg::sig_ok(b, base, ::charhost::kBaseTu2[tu2].ctor);
  for (int i = 0; i < 7; i++) {
    if (!sigs[i]->rva) {
      st[i] = -1;
      continue;
    }
    if (tu2_module && i >= 2) {   // (no TU2 fingerprint for it: its plain rva is not where the TU2 code has it)
      st[i] = -2;
      continue;
    }
    bool ok = chg::sig_ok(b, base, *sigs[i]);
    if (!ok && tu2 >= 0 && i < 2) ok = chg::sig_ok(b, base, i ? ::charhost::kBaseTu2[tu2].tryhurt : ::charhost::kBaseTu2[tu2].ctor);
    st[i] = ok ? 1 : 0;
  }
  return where;
}
// can_kick (bh_move.h): the base modules' ctrl vtable word 150 points at the thunk below once a can_kick modifier
// is live for one of its players (when the word holds a stock `li r3,0|1; blr`; the image page through wr_image, as
// the `held` rules' setState word). The module is shared by every player of that character, so the thunk answers per
// ctrl: the answer the before-update hook worked out for that player (kept kKickAnsStaleMs, refreshed each update),
// else the module's own N. Words stay pointed at the thunk (it answers N with no modifier); a module loaded again
// holds its stock word, which is checked and pointed again.
static const uint32_t kCanKickEntry = 150;
static const int kKickWords = 16, kKickAnsRecs = 8;
static const uint64_t kKickAnsStaleMs = 500;
struct BehaviourKickWord {
  uint32_t word;   // (the vtable word's guest address)
  int native;      // (its stock function's N)
};
struct BehaviourKickAns {
  uint32_t ctrl;
  int ans;
  uint64_t seen_ms;
};
static BehaviourKickWord g_kick_words[kKickWords];
static BehaviourKickAns g_kick_ans[kKickAnsRecs];
static std::atomic<int> g_kick_ans_n{0};   // (records in use: no lock taken while there are none)
static SRWLOCK g_kick_lk = SRWLOCK_INIT;
// The module's own answer for ctrl (-1: unknown, or the word is not stock and not ours): the word pointed at the
// thunk first when it holds the stock shape
static int behaviour_kick_native(uint8_t* b, uint32_t ctrl) {
  uint32_t vt = hubcore::block_ok(b, ctrl, 4) ? gc::rd(b, ctrl) : 0, word = vt + 4 * kCanKickEntry;
  uint32_t th = hub::thunk("behaviour", "can_kick");
  if (!vt || !th || !hubcore::block_ok(b, word, 4)) return -1;
  uint32_t fn = gc::rd(b, word);
  int n = -1, said = 0;   // (said: 1 pointed, 2 the write did not land, 3 not stock, 4 the table full)
  AcquireSRWLockExclusive(&g_kick_lk);
  BehaviourKickWord* r = nullptr;
  for (auto& e : g_kick_words)
    if (e.word == word) r = &e;
  if (fn == th) {
    n = r ? r->native : -1;
  } else if (fn && hubcore::block_ok(b, fn, 8) && (gc::rd(b, fn) & 0xFFFFFFFEu) == 0x38600000u &&
             gc::rd(b, fn + 4) == 0x4E800020u) {
    if (!r)   // (a free slot, else one whose word no longer points at the thunk: a module gone)
      for (auto& e : g_kick_words)
        if (!r && (!e.word || !hubcore::block_ok(b, e.word, 4) || gc::rd(b, e.word) != th)) r = &e;
    if (!r) said = 4;
    if (r) {
      int nat = (int)(gc::rd(b, fn) & 1);
      if (hubcore::wr_image(b, word, th) && gc::rd(b, word) == th) r->word = word, r->native = nat, n = nat, said = 1;
      else said = 2;
    }
  } else {
    said = 3;
  }
  ReleaseSRWLockExclusive(&g_kick_lk);
  static std::atomic<uint32_t> s_refused;   // (a word that isn't stock: said once until another one, and at most
  static std::atomic<uint64_t> s_refused_ms;   //  every 10 s when two alternate)
  if (said >= 3) {
    uint64_t now = GetTickCount64(), last = s_refused_ms.load(std::memory_order_relaxed);
    if (s_refused.load(std::memory_order_relaxed) != word && now - last < 10000) said = 0;
    else if (s_refused.load(std::memory_order_relaxed) != word) s_refused_ms.store(now, std::memory_order_relaxed);
  }
  if (said == 1 || said == 2)
    logf("behaviour: can_kick: ctrl vtable word %08X (stock %08X, answers %d) -> thunk %08X%s", (unsigned)word,
         (unsigned)fn, (int)(gc::rd(b, fn) & 1), (unsigned)th, said == 2 ? ": the WRITE DID NOT LAND" : "");
  else if (said == 4 && s_refused.exchange(word) != word)
    logf("behaviour: can_kick: no free record for ctrl vtable word %08X: can_kick off for that character",
         (unsigned)word);
  else if (said == 3 && s_refused.exchange(word) != word)
    logf("behaviour: can_kick: ctrl vtable word %08X holds %08X, not a stock answer: can_kick off for that character",
         (unsigned)word, (unsigned)fn);
  return n;
}
static void behaviour_kick_ans_set(uint32_t ctrl, int ans) {   // (ans -1: the record goes)
  if (!ctrl || (ans < 0 && g_kick_ans_n.load(std::memory_order_relaxed) == 0)) return;
  uint64_t now = GetTickCount64();
  AcquireSRWLockExclusive(&g_kick_lk);
  BehaviourKickAns *r = nullptr, *oldest = &g_kick_ans[0];
  for (auto& e : g_kick_ans) {
    if (e.ctrl == ctrl) r = &e;
    if (e.seen_ms < oldest->seen_ms) oldest = &e;   // (a free record has seen_ms 0)
  }
  if (ans < 0) {
    if (r) *r = {}, g_kick_ans_n.fetch_sub(1);
  } else {
    if (!r) {
      r = oldest;
      if (!r->ctrl) g_kick_ans_n.fetch_add(1);
    }
    *r = {ctrl, ans, now};
  }
  ReleaseSRWLockExclusive(&g_kick_lk);
}
// The thunk on the word (r3 the ctrl; answers in r3)
static void behaviour_thunk_can_kick(void* c, uint8_t* b) {
  uint32_t ctrl = (uint32_t)reg(c, 3);
  uint32_t vt = ctrl && hubcore::block_ok(b, ctrl, 4) ? gc::rd(b, ctrl) : 0, word = vt + 4 * kCanKickEntry;
  uint64_t now = GetTickCount64();
  int ans = 0;
  bool found = false;
  AcquireSRWLockShared(&g_kick_lk);
  for (auto& e : g_kick_ans)
    if (ctrl && e.ctrl == ctrl && now - e.seen_ms <= kKickAnsStaleMs) ans = e.ans, found = true;
  for (auto& e : g_kick_words)
    if (!found && vt && e.word == word) ans = e.native;
  ReleaseSRWLockShared(&g_kick_lk);
  reg(c, 3) = (uint64_t)ans;
}
// air_backdash (bh_move.h): per player ctrl, the backdashes in the air since it was last on the ground
static const int kAirDashRecs = 8;
struct BehaviourAirDash {
  uint32_t ctrl;
  int used;
  bool was;           // (the button's bit at its last update: a press counts once, on its first update)
  uint64_t seen_ms;   // (unseen for kAirJumpsStaleMs: starts again from 0)
};
static BehaviourAirDash g_air_dash[kAirDashRecs];
static SRWLOCK g_air_dash_lk = SRWLOCK_INIT;
static bool behaviour_air_dash_rec(uint32_t ctrl, bool grounded, bool bit, bool ok, int n) {
  AcquireSRWLockExclusive(&g_air_dash_lk);
  uint64_t now = GetTickCount64();
  BehaviourAirDash *r = nullptr, *oldest = &g_air_dash[0];
  for (auto& e : g_air_dash) {
    if (e.ctrl == ctrl) r = &e;
    if (e.seen_ms < oldest->seen_ms) oldest = &e;
  }
  if (r && now - r->seen_ms > kAirJumpsStaleMs) r->used = 0, r->was = false;
  if (!r) r = oldest, *r = {ctrl, 0, false, now};
  r->seen_ms = now;
  bool press = bit && !r->was && ok;
  r->was = bit;
  bool fire = bh::move_air_backdash_step(grounded, press, n, &r->used);
  ReleaseSRWLockExclusive(&g_air_dash_lk);
  return fire;
}
// The buttons pressed this frame (the input object's +4, as TryBackdash reads it: bit 0x200 the backdash; the input
// object from ctrl entry 271's `lwz r3,N(r3); blr`, as charhost.h reads it); 0 when unknown
static uint32_t behaviour_pressed(uint8_t* b, uint32_t ctrl) {
  uint32_t vt = hubcore::block_ok(b, ctrl, 4) ? gc::rd(b, ctrl) : 0;
  uint32_t fn = vt && hubcore::block_ok(b, vt + 4 * 271, 4) ? gc::rd(b, vt + 4 * 271) : 0;
  uint32_t w0 = fn && hubcore::block_ok(b, fn, 8) ? gc::rd(b, fn) : 0;
  if ((w0 & 0xFFFF0000u) != 0x80630000u || gc::rd(b, fn + 4) != 0x4E800020u ||
      !hubcore::block_ok(b, ctrl, (w0 & 0xFFFF) + 4))
    return 0;
  uint32_t in = gc::rd(b, ctrl + (w0 & 0xFFFF));
  return in && hubcore::block_ok(b, in, 8) ? gc::rd(b, in + 4) : 0;
}
static const uint32_t kBackdashButton = 0x200;
// Down + Jump with an air jump left (air_jumps > the native count; FAIL #299's side effect on Alucard: the extra air
// jump was taken instead of the dive kick). Every caller of TryJumpKick tries it before TryDoubleJump, and both read
// the air-jump byte ctrl+598: the kick needs it set ("the double jump was used"), the air jump needs it clear. The
// engine writes 0 after an air jump while more are allowed, so the kick could never start before the last one. Decided
// 2026-12-04 (Opus, copy the engine): the stock rule stands for the gate, "after an air jump, Down + Jump kicks", for
// as many air jumps as the character has; Jump without Down takes the next air jump. So on an update where the local
// player has used at least one air jump since its last reset state, the byte is 0, Down is held and Jump pressed, the
// kick isn't blocked (+724, the infinite-double-jump / water flag), it isn't attacking (+608 6, as the callers check)
// and its character may kick (entry 150's answer, the can_kick modifier's included), the byte is set to 1 for this
// update; after it, 0 again unless the kick started (state 22). No air jump used yet: the byte stays 0 and Down +
// Jump air jumps, as stock before the double jump. A character that can't kick: nothing changes.
static const uint32_t kHeldDown = 8, kPressedJump = 0x10;
static int behaviour_air_jumps_count(uint32_t ctrl) {   // (the air jumps counted since the last reset, -1: no record)
  int n = -1;
  AcquireSRWLockShared(&g_air_jumps_lk);
  uint64_t now = GetTickCount64();
  for (auto& e : g_air_jumps)
    if (e.ctrl == ctrl && now - e.seen_ms <= kAirJumpsStaleMs) n = e.count;
  ReleaseSRWLockShared(&g_air_jumps_lk);
  return n;
}
static int behaviour_kick_answer(uint8_t* b, uint32_t ctrl) {   // (entry 150's answer for ctrl, -1 unknown)
  uint32_t vt = hubcore::block_ok(b, ctrl, 4) ? gc::rd(b, ctrl) : 0, word = vt + 4 * kCanKickEntry;
  uint32_t fn = vt && hubcore::block_ok(b, word, 4) ? gc::rd(b, word) : 0, th = hub::thunk("behaviour", "can_kick");
  if (!fn) return -1;
  if (th && fn == th) {
    uint64_t now = GetTickCount64();
    int ans = -1;
    AcquireSRWLockShared(&g_kick_lk);
    for (auto& e : g_kick_ans)
      if (e.ctrl == ctrl && now - e.seen_ms <= kKickAnsStaleMs) ans = e.ans;
    for (auto& e : g_kick_words)
      if (ans < 0 && e.word == word) ans = e.native;
    ReleaseSRWLockShared(&g_kick_lk);
    return ans;
  }
  if (hubcore::block_ok(b, fn, 8) && (gc::rd(b, fn) & 0xFFFFFFFEu) == 0x38600000u && gc::rd(b, fn + 4) == 0x4E800020u)
    return (int)(gc::rd(b, fn) & 1);
  return -1;   // (not a stock answer: the air jump, as before)
}
static void behaviour_kick_gate(uint8_t* b, uint32_t ctrl, BehaviourMove* m) {
  if (!hubcore::block_ok(b, ctrl, 728) || gc::rd(b, ctrl + 556) != 1 || gc::rd(b, ctrl + 608) != 6 ||
      hubcore::rd8(b, ctrl + 724) != 0 || hubcore::rd8(b, ctrl + 598) != 0)
    return;
  uint32_t vt = gc::rd(b, ctrl), fn = vt && hubcore::block_ok(b, vt + 4 * 271, 4) ? gc::rd(b, vt + 4 * 271) : 0;
  uint32_t w0 = fn && hubcore::block_ok(b, fn, 8) ? gc::rd(b, fn) : 0;
  if ((w0 & 0xFFFF0000u) != 0x80630000u || gc::rd(b, fn + 4) != 0x4E800020u || !hubcore::block_ok(b, ctrl, (w0 & 0xFFFF) + 4))
    return;
  uint32_t in = gc::rd(b, ctrl + (w0 & 0xFFFF));
  if (!in || !hubcore::block_ok(b, in, 8) || !(gc::rd(b, in) & kHeldDown) || !(gc::rd(b, in + 4) & kPressedJump)) return;
  if (behaviour_air_jumps_count(ctrl) < 1 || behaviour_kick_answer(b, ctrl) != 1) return;
  hubcore::wr8(b, ctrl + 598, 1);
  m->kgate = true;
}
// The take-off fields seen per player (state object + 28 / +36 that a take-off came from): while the player stays in
// that state, the field holds k x its value during each module update, since the state's own update may load it into
// vy again (Simon's air jump: every update while jump is held and the time is under +24, exe 835B970C), which would
// undo the scaled take-off (game test runner 5: the double jump not scaled). A small table under its own lock.
struct BehaviourJumpSrc {
  uint32_t ctrl, field;   // (field: the guest address of the state object's float)
};
static BehaviourJumpSrc g_jump_src[8];
static SRWLOCK g_jump_src_lk = SRWLOCK_INIT;
static uint32_t behaviour_jump_src(uint32_t ctrl) {
  uint32_t f = 0;
  AcquireSRWLockShared(&g_jump_src_lk);
  for (auto& e : g_jump_src)
    if (e.ctrl == ctrl) f = e.field;
  ReleaseSRWLockShared(&g_jump_src_lk);
  return f;
}
static void behaviour_jump_src_set(uint32_t ctrl, uint32_t field) {
  AcquireSRWLockExclusive(&g_jump_src_lk);
  BehaviourJumpSrc* slot = nullptr;
  for (auto& e : g_jump_src)
    if (e.ctrl == ctrl || (!slot && !e.ctrl)) slot = &e;
  if (!slot) slot = &g_jump_src[(ctrl >> 4) & 7];   // (a full table: one entry replaced)
  slot->ctrl = ctrl, slot->field = field;
  ReleaseSRWLockExclusive(&g_jump_src_lk);
}
static void behaviour_move_before(uint8_t* b, uint32_t owner, double dt, BehaviourMove* m) {
  if (bh::g_rules_live[bh::RT_MODIFIER].load(std::memory_order_relaxed) <= 0) return;
  bh::Kind kind = bh::K_NONE;
  uint64_t h = bh::obj_find(owner, &kind);
  uint32_t ctrl = h && kind == bh::K_PLAYER ? gc::player_of(b, owner) : 0;
  uint32_t body = ctrl && hubcore::block_ok(b, ctrl, 712) ? gc::get(b, gc::F::player_ctrl_stats, ctrl) : 0;
  if (!body || !hubcore::block_ok(b, body, 396)) return;
  float b388 = gc::rdf(b, body + 388), b392 = gc::rdf(b, body + 392);
  double v = 100.0 + b388 + b392, j = 100;
  if (std::isfinite(v) && bh::ev_modifiers(bh::MS_SPEED, h, -1, &v)) {
    float f = bh::move_speed_field(b392, v);
    if (std::isfinite(f) && bh::move_bits(f) != bh::move_bits(b388)) {
      gc::wrf(b, body + 388, f);
      m->speed = true, m->old388 = b388, m->new388 = f;
    }
  }
  if (bh::ev_modifiers(bh::MS_JUMP, h, -1, &j)) m->k = bh::move_jump_k(j);
  if (hubcore::block_ok(b, body, 404)) {   // (backdash: body+400, the backdash's own percent field, as speed's +388)
    float b400 = gc::rdf(b, body + 400);
    double dv = 100.0 + b400;
    if (std::isfinite(dv) && bh::ev_modifiers(bh::MS_BACKDASH, h, -1, &dv)) {
      float f = bh::move_backdash_field(dv);
      if (std::isfinite(f) && bh::move_bits(f) != bh::move_bits(b400))
        gc::wrf(b, body + 400, f), m->dash = true, m->old400 = b400, m->new400 = f;
    }
  }
  double kv = 100;
  if (bh::ev_modifiers(bh::MS_KICK, h, -1, &kv)) m->kk = bh::move_kick_k(kv);
  double a = 1;   // (air_jumps: every player's copy, as speed and jump, so a copy that runs the same update counts the
  if (bh::ev_modifiers(bh::MS_AIR_JUMPS, h, -1, &a)) {   //  same; a probe first, then the chain from the native count)
    int seat = -1;
    const ::charhost::Template* t = behaviour_move_tmpl(b, ctrl, bh::MS_AIR_JUMPS, &seat);
    int own = seat >= 0 ? bh::char_air_jumps(seat, charhost_local(b, ctrl)) : -1;   // (a host's move.air_jumps_max: the
                                                                                    //  chain starts there; a remote copy: the load's)
    if (t && t->aj_state <= 0) {
      behaviour_move_say(gc::rd(b, ctrl), bh::MS_AIR_JUMPS, "behaviour: air_jumps modifier: character %d (template %s) "
                         "has no air-jump state in its code: no effect", chg::character_id(b, ctrl), t->name);
      t = nullptr;
    }
    a = own >= 0 ? own : t ? t->aj_native : 1;   // (the chain from the character's own count)
    if (t && bh::ev_modifiers(bh::MS_AIR_JUMPS, h, -1, &a)) {
      m->aj = bh::move_air_jumps_n(a, t->aj_max), m->ajt = t;
    }
  }
  double ck = 0;   // (can_kick: a probe, then the chain from the module's own answer; the thunk reads the result)
  if (bh::ev_modifiers(bh::MS_CAN_KICK, h, -1, &ck)) {
    int seat = -1;
    int nat = behaviour_move_tmpl(b, ctrl, bh::MS_CAN_KICK, &seat) ? behaviour_kick_native(b, ctrl) : -1;
    ck = nat;
    if (nat >= 0 && bh::ev_modifiers(bh::MS_CAN_KICK, h, -1, &ck))
      behaviour_kick_ans_set(ctrl, bh::move_can_kick(ck) ? 1 : 0);
    else
      behaviour_kick_ans_set(ctrl, -1);
  } else {
    behaviour_kick_ans_set(ctrl, -1);
  }
  if (m->ajt && m->aj > 0) behaviour_kick_gate(b, ctrl, m);   // (Down + Jump with air jumps left: the dive kick
                                                             //  first; after can_kick's answer for this update)
  double ab = 0;   // (air_backdash: from 0; base-game characters and checked host clones)
  if (bh::ev_modifiers(bh::MS_AIR_BACKDASH, h, -1, &ab)) {
    int seat = -1;
    if (const ::charhost::Template* t = behaviour_move_tmpl(b, ctrl, bh::MS_AIR_BACKDASH, &seat))
      m->abd = bh::move_air_jumps_n(ab, 3), m->abt = t;
  }
  double ka = behaviour_attack_k(owner);   // (attack_speed A3: time in state runs k x faster while attacking)
  if (ka != 1 && behaviour_attacking(b, ctrl)) {
    float t = gc::rdf(b, ctrl + 568);   // (dt: the module's own ctrl+564, read around 82447D40)
    if (std::isfinite(t) && dt > 0 && dt < 0.25) gc::wrf(b, ctrl + 568, (float)(t + (ka - 1) * dt));
  }
  if (m->speed || m->dash || m->k != 1 || m->kk != 1 || m->ajt || m->abt) {
    m->ctrl = ctrl, m->body = body, m->vy = gc::rdf(b, body + 340);
    m->state = gc::rd(b, ctrl + 572), m->time = gc::rdf(b, ctrl + 568);
  }
  if (m->k != 1) {   // (a take-off field of the current state: k x it during the update)
    uint32_t f = behaviour_jump_src(ctrl), obj = m->state < 128 ? gc::rd(b, ctrl + 92 + 4 * m->state) : 0;
    float old = f && obj && (f == obj + 28 || f == obj + 36) && hubcore::block_ok(b, f, 4) ? gc::rdf(b, f) : 0;
    float scaled = (float)(m->k * old);
    if (old < -1.0f && std::isfinite(scaled)) gc::wrf(b, f, scaled), m->jfield = f, m->jold = old, m->jnew = scaled;
  }
}
static void behaviour_move_after(uint8_t* b, uint32_t owner, double dt, const BehaviourMove& m) {
  // (+388 back on the body we wrote, even when the update moved the player to a new body: never left behind)
  if (m.speed && hubcore::block_ok(b, m.body, 396) && bh::move_bits(gc::rdf(b, m.body + 388)) == bh::move_bits(m.new388))
    gc::wrf(b, m.body + 388, m.old388);
  if (m.jfield && hubcore::block_ok(b, m.jfield, 4) && bh::move_bits(gc::rdf(b, m.jfield)) == bh::move_bits(m.jnew))
    gc::wrf(b, m.jfield, m.jold);   // (the take-off field back, before the take-off check reads it)
  if (m.dash && hubcore::block_ok(b, m.body, 404) && bh::move_bits(gc::rdf(b, m.body + 400)) == bh::move_bits(m.new400))
    gc::wrf(b, m.body + 400, m.old400);   // (backdash: +400 back, as +388)
  if (m.kk != 1 && gc::player_of(b, owner) == m.ctrl && hubcore::block_ok(b, m.ctrl, 712) &&
      gc::get(b, gc::F::player_ctrl_stats, m.ctrl) == m.body && hubcore::block_ok(b, m.body, 396)) {   // (kick: on the update that entered it)
    uint32_t st = gc::rd(b, m.ctrl + 572);
    bool kicking = st == 22 && gc::rd(b, m.ctrl + 308) == 3;
    if (kicking && !(st != m.state || gc::rdf(b, m.ctrl + 568) < m.time)) {   // (a later update of the same kick:
      float w = behaviour_kick_rec(m.ctrl, false, 0), vy = gc::rdf(b, m.body + 340), nv = 0;   // the fall cap's 480
      if (w != 0 && bh::move_kick_follow(w, vy, &nv)) gc::wrf(b, m.body + 340, nv);            // back to w, bh_move.h)
      else if (w != 0 && !(vy > 0)) behaviour_kick_rec(m.ctrl, true, 0);   // (the bounce: ours ends)
    } else if (!kicking) {
      behaviour_kick_rec(m.ctrl, true, 0);
    }
    if (kicking && (st != m.state || gc::rdf(b, m.ctrl + 568) < m.time)) {
      float vx = gc::rdf(b, m.body + 336), vy = gc::rdf(b, m.body + 340);
      behaviour_kick_rec(m.ctrl, true, 0);
      if (std::isfinite(vx) && vy > 0 && std::isfinite(vy)) {   // (the dive: downward; anything else is left alone)
        gc::wrf(b, m.body + 336, (float)(m.kk * vx));
        gc::wrf(b, m.body + 340, (float)(m.kk * vy));
        behaviour_kick_rec(m.ctrl, true, (float)(m.kk * vy));
        static std::atomic<uint64_t> s_kick;   // (dev check, at most every 3 s)
        uint64_t now = GetTickCount64(), last = s_kick.load(std::memory_order_relaxed);
        if (now - last >= 3000 && s_kick.compare_exchange_strong(last, now))
          logf("behaviour: dive kick of player %d: vx %.1f vy %.1f (k %.2f)", (int)gc::number(b, owner), vx,
               vy, m.kk);
      }
    }
  }
  if (m.kgate && hubcore::block_ok(b, m.ctrl, 712) && gc::rd(b, m.ctrl + 572) != 22 &&
      hubcore::rd8(b, m.ctrl + 598) == 1)
    hubcore::wr8(b, m.ctrl + 598, 0);   // (the gate's byte back: no kick started, the air jumps left stay)
  if (m.ajt && gc::player_of(b, owner) == m.ctrl && hubcore::block_ok(b, m.ctrl, 728)) {   // (air_jumps)
    int cur = (int)gc::rd(b, m.ctrl + 572);
    bool entered = (uint32_t)cur != m.state || gc::rdf(b, m.ctrl + 568) < m.time;
    int w = behaviour_air_jumps_rec(m.ctrl, cur, entered, m.aj, *m.ajt, gc::rd(b, m.ctrl + 308),
                                    hubcore::rd8(b, m.ctrl + 724) != 0);
    if (w >= 0) hubcore::wr8(b, m.ctrl + 598, (uint8_t)w);
  }
  if (m.abt && gc::player_of(b, owner) == m.ctrl && hubcore::block_ok(b, m.ctrl, 728) &&
      gc::get(b, gc::F::player_ctrl_stats, m.ctrl) == m.body && hubcore::block_ok(b, m.body, 404)) {   // (air_backdash)
    int cur = (int)gc::rd(b, m.ctrl + 572);
    uint32_t mode = gc::rd(b, m.ctrl + 308);
    // A press in an air state (mode 2 rising, 3 falling: FAIL EM13, a press while falling never counted; 0/1 ground,
    // as the landing reset) the update did not leave or enter again (a native use of the button wins), on the local
    // player (a remote copy gets the position from its owner), not attacking (+608 6, as the kick's callers), not in
    // the dive kick (state 22, mode 3: its +608 is 6 too, and its vx is the kick's), out of water, not hurt or dead
    bool ok = bh::move_air_backdash_air(mode, cur) && (uint32_t)cur == m.state && !(gc::rdf(b, m.ctrl + 568) < m.time) &&
              gc::rd(b, m.ctrl + 556) == 1 && gc::rd(b, m.ctrl + 608) == 6 && hubcore::rd8(b, m.ctrl + 724) == 0 &&
              cur != m.abt->death && !::charhost::in_list(m.abt->hurt, m.abt->nhurt, cur);
    bool bit = (behaviour_pressed(b, m.ctrl) & kBackdashButton) != 0;
    float vx = 0, ax = 0;
    float b400 = m.dash ? m.new400 : gc::rdf(b, m.body + 400);   // (the backdash modifier's percent, as the native)
    if (behaviour_air_dash_rec(m.ctrl, mode <= 1, bit, ok, m.abd) &&
        bh::move_air_backdash_v(gc::rdf(b, m.body + 316), b400, gc::rd(b, m.ctrl + 592), &vx, &ax)) {
      gc::wrf(b, m.body + 336, vx);
      gc::wrf(b, m.body + 344, ax);
      static std::atomic<uint64_t> s_dash;   // (dev check, at most every 3 s)
      uint64_t now = GetTickCount64(), last = s_dash.load(std::memory_order_relaxed);
      if (now - last >= 3000 && s_dash.compare_exchange_strong(last, now))
        logf("behaviour: air backdash of player %d (state %d): vx %.1f ax %.1f", (int)gc::number(b, owner),
             cur, vx, ax);
    }
  }
  if (m.k == 1 || gc::player_of(b, owner) != m.ctrl || !hubcore::block_ok(b, m.ctrl, 712) ||
      gc::get(b, gc::F::player_ctrl_stats, m.ctrl) != m.body || !hubcore::block_ok(b, m.body, 396))
    return;   // (a new body or ctrl inside the update: no take-off of ours to read)
  uint32_t state = gc::rd(b, m.ctrl + 572), obj = state < 128 ? gc::rd(b, m.ctrl + 92 + 4 * state) : 0;
  if (state == m.state && !(gc::rdf(b, m.ctrl + 568) < m.time)) return;   // (no state entered in this update)
  if (!obj || !hubcore::block_ok(b, obj, 40) || gc::rd(b, obj + 4) != m.ctrl) return;
  float vy = gc::rdf(b, m.body + 340), g = gc::rdf(b, m.body + 348), nvy = 0, dy = 0;
  for (uint32_t off : {28u, 36u})   // (the ground jump's field, the air jump's)
    if (bh::move_jump_takeoff(m.vy, vy, gc::rdf(b, obj + off), g, dt, m.k, &nvy, &dy)) {
      gc::wrf(b, m.body + 340, nvy);
      behaviour_jump_src_set(m.ctrl, obj + off);
      if (dy != 0) gc::wrf(b, m.body + 332, gc::rdf(b, m.body + 332) + dy);
      static std::atomic<uint64_t> s_last[2];   // (dev check, at most every 3 s for each field: a ground jump's line
      std::atomic<uint64_t>& sl = s_last[off == 36];   //  never hides the double jump's right after it)
      uint64_t now = GetTickCount64(), last = sl.load(std::memory_order_relaxed);
      if (now - last >= 3000 && sl.compare_exchange_strong(last, now))
        logf("behaviour: jump of player %d (state %u, +%u): vy %.1f -> %.1f (k %.2f)", (int)gc::number(b, owner),
             (unsigned)state, (unsigned)off, vy, nvy, m.k);
      break;
    }
}

// Speed, jump and attack_speed A3 (v0.25/v0.26): around 82447D40 (r3 the player entity, as 8244FFF8's), the call of
// the module's base update (ctrl vt+12: the walk speed from body+388/+392, the jump enter, physics) from the entity
// update 824470B8. Game test 2026-11-30 (runner 4): around 8244FFF8, a pre-update that only does input, +388 was
// written and restored before the module read it and vy never changed inside (speed_jump_fail_diagnosis.md). dt: the
// module's own, ctrl+564 (set by the pre-update before this call).
static void behaviour_module_update(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t owner = (uint32_t)reg(c, 3);
  BehaviourMove mv;
  if (owner && bh::g_rules_live[bh::RT_MODIFIER].load(std::memory_order_relaxed) > 0) {
    uint32_t ctrl = gc::player_of(b, owner);
    double dt = ctrl && hubcore::block_ok(b, ctrl, 712) ? gc::rdf(b, ctrl + 564) : 0;
    if (!(dt > 0 && dt < 0.25)) dt = 1.0 / 60;
    behaviour_move_before(b, owner, dt, &mv);
    next(c, b);
    if (mv.ctrl) behaviour_move_after(b, owner, dt, mv);
    return;
  }
  next(c, b);
}

// attack_speed A1 (v0.26): 82449C30 (r3 the player entity; from the player draw) sets the body sprite's rate
// *(entity+44)+32 on every call (1, 0 to freeze, or ctrl+12): times k after it while the player attacks (a frozen 0
// stays 0, nothing accumulates)
static void behaviour_body_rate(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t e = (uint32_t)reg(c, 3);
  next(c, b);
  double k = behaviour_attack_k(e);
  if (k == 1) return;
  uint32_t ctrl = gc::player_of(b, e), spr = ctrl ? gc::rd(b, e + 44) : 0;
  if (!spr || !behaviour_attacking(b, ctrl) || !hubcore::block_ok(b, spr, 36)) return;
  float r = gc::rdf(b, spr + 32);
  if (r > 0 && std::isfinite(r)) gc::wrf(b, spr + 32, (float)(r * k));
}
// attack_speed A2 (v0.26): the weapon object's frame 824699B8 (r3 a component: +72 the weapon's handle, whose +0x2C is
// its owner's, as nathan.h's weapon scope reads) advances the weapon sprite with one 823D31C8 call (r3 the sprite):
// while the owner's k is not 1, that call runs with the sprite's rate times k, put back after (the game never writes a
// weapon sprite's rate). The swing's picture, its hit clips and the busy hold (8244D340) follow.
// weapon_clip (bh_weaponclip.h): the same scope (and the collision query 82469D18's, r3 the same component) carries the
// owner's clip for its weapon of kind 1 (weapon +0x8C, as nathan.h's E6); 823D31C8 / 823D4098 (r4 the animation)
// then play that clip for the native animation 0 or 1.
struct BehaviourWeaponScope {
  DWORD thread;
  float k;      // (1: no attack speed change)
  int32_t clip; // (-1: native)
};
static BehaviourWeaponScope g_bh_weapon;   // (the game thread's; another thread's 823D31C8 sees a different id)
static void behaviour_weapon_scope(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t comp = (uint32_t)reg(c, 3);
  uint32_t weapon = comp && hubcore::block_ok(b, comp + 72, 4) ? gc::entity_of(b, gc::rd(b, comp + 72)) : 0;
  uint32_t owner = weapon && hubcore::block_ok(b, weapon + 0x2C, 4) ? gc::entity_of(b, gc::rd(b, weapon + 0x2C)) : 0;
  bool player = owner && gc::player_of(b, owner);
  double k = player ? behaviour_attack_k(owner) : 1;
  int32_t clip = player && hubcore::block_ok(b, weapon + 0x88, 8) && gc::rd(b, weapon + 0x8C) == 1
                     ? bh::wclip_for(owner, gc::rd(b, weapon + 0x88)) : -1;
  if (k == 1 && clip < 0) return next(c, b);
  BehaviourWeaponScope prev = g_bh_weapon;
  g_bh_weapon = {GetCurrentThreadId(), (float)k, clip};
  next(c, b);
  g_bh_weapon = prev;
}
static void behaviour_weapon_rate(const hub::Next& next, void* c, uint8_t* b) {
  BehaviourWeaponScope w = g_bh_weapon;   // (one read)
  uint32_t spr = (uint32_t)reg(c, 3);
  if (!w.thread || w.thread != GetCurrentThreadId() || !spr || !hubcore::block_ok(b, spr, 36)) return next(c, b);
  if (w.clip >= 0 && (uint32_t)reg(c, 4) <= 1) reg(c, 4) = (uint64_t)w.clip;   // (weapon_clip)
  float r = gc::rdf(b, spr + 32), f = (float)(r * w.k);
  bool set = w.k != 1 && r > 0 && std::isfinite(f);
  if (set) gc::wrf(b, spr + 32, f);
  next(c, b);
  if (set && bh::move_bits(gc::rdf(b, spr + 32)) == bh::move_bits(f)) gc::wrf(b, spr + 32, r);
}
// 823D4098 (sprite r3, animation r4): the frame for the time, read by the collision query for the hit clips
static void behaviour_weapon_clip_query(const hub::Next& next, void* c, uint8_t* b) {
  BehaviourWeaponScope w = g_bh_weapon;   // (one read)
  if (w.clip >= 0 && w.thread == GetCurrentThreadId() && (uint32_t)reg(c, 4) <= 1) reg(c, 4) = (uint64_t)w.clip;
  next(c, b);
}
static bool behaviour_wclip_when() { return bh::g_wants_wclip.load(); }

// mp_regen (K7 C4 prep; the arithmetic and the record rules: behaviour/bh_move.h regen_commit): stats +0x2C held once
// per player update, before the game's (every copy: the field is each copy's own). A record's player is live while it
// is still a player object with that stats block.
static bh::RegenTable g_regen;
static SRWLOCK g_regen_lk = SRWLOCK_INIT;
static std::atomic<int> g_regen_n{0};   // (records in use: none and no modifier live -> nothing to do)
static void behaviour_mp_regen(uint8_t* b, uint32_t owner) {
  bool live = bh::g_rules_live[bh::RT_MODIFIER].load(std::memory_order_relaxed) > 0;
  if (!live && g_regen_n.load(std::memory_order_relaxed) <= 0) return;
  uint32_t s = gc::stats_of(b, owner);
  if (!s || !hubcore::block_ok(b, s, 0x30)) return;
  float cur = gc::rdf(b, s + 0x2C);
  if (!std::isfinite(cur)) return;
  AcquireSRWLockShared(&g_regen_lk);
  float base = bh::regen_base(bh::regen_find(g_regen, s), cur);
  ReleaseSRWLockShared(&g_regen_lk);
  double v = base;
  bh::Kind k = bh::K_NONE;
  uint64_t h = live ? bh::obj_find(owner, &k) : 0;
  bool applies = h && k == bh::K_PLAYER && bh::ev_modifiers(bh::MS_MP_REGEN, h, -1, &v);
  auto alive = [b](uint32_t o, uint32_t st) { return o && gc::stats_of(b, o) == st; };
  float out = 0;
  AcquireSRWLockExclusive(&g_regen_lk);
  bool w = bh::regen_commit(g_regen, s, owner, cur, base, applies, v, alive, &out);
  g_regen_n.store(g_regen.n, std::memory_order_relaxed);
  ReleaseSRWLockExclusive(&g_regen_lk);
  if (w) gc::wrf(b, s + 0x2C, out);
}

// gravity (v0.34, GRAVITY_PLAN): ctrl+708 (f32, stock 580) is the player's gravity; every state enter that starts an air
// arc copies it into body+348 (the body's y acceleration). The same hold as mp_regen, keyed by the ctrl: the chain runs
// on percent of stock, the held value is base x k (0.25-3) within 145-1740. A change shows mid-air too when body+348
// still holds exactly the old value (an arc that copied it); any other body+348 (0 on the ground, the kick's) is left.
static bh::RegenTable g_grav;
static SRWLOCK g_grav_lk = SRWLOCK_INIT;
static std::atomic<int> g_grav_n{0};
static void behaviour_gravity(uint8_t* b, uint32_t owner) {
  bool live = bh::g_rules_live[bh::RT_MODIFIER].load(std::memory_order_relaxed) > 0;
  if (!live && g_grav_n.load(std::memory_order_relaxed) <= 0) return;
  uint32_t ctrl = gc::player_of(b, owner);
  if (!ctrl || !hubcore::block_ok(b, ctrl, 712)) return;
  uint32_t body = ctrl + 0x58;
  if (!hubcore::block_ok(b, body, 352)) return;
  float cur = gc::rdf(b, ctrl + 708);
  if (!std::isfinite(cur) || !(cur > 0)) return;
  AcquireSRWLockShared(&g_grav_lk);
  float base = bh::regen_base(bh::regen_find(g_grav, ctrl), cur);
  ReleaseSRWLockShared(&g_grav_lk);
  double v = 100;
  bh::Kind k = bh::K_NONE;
  uint64_t h = live ? bh::obj_find(owner, &k) : 0;
  bool applies = h && k == bh::K_PLAYER && bh::ev_modifiers(bh::MS_GRAVITY, h, -1, &v);
  double out_v = (double)base * bh::move_gravity_k(v);
  auto alive = [b](uint32_t o, uint32_t c) { return o && gc::player_of(b, o) == c; };
  float out = 0;
  AcquireSRWLockExclusive(&g_grav_lk);
  bool w = bh::regen_commit(g_grav, ctrl, owner, cur, base, applies, out_v, alive, &out, bh::grav_clamp);
  g_grav_n.store(g_grav.n, std::memory_order_relaxed);
  ReleaseSRWLockExclusive(&g_grav_lk);
  if (!w) return;
  if (bh::move_bits(gc::rdf(b, body + 348)) == bh::move_bits(cur)) gc::wrf(b, body + 348, out);
  gc::wrf(b, ctrl + 708, out);
}

// hod.anchor (bh_anchor.h): the held position written back after the native update, as Dana's AnchorSummon (x: player
// +0x8D4, +0x8DC, +0x8EC; y: +0x8D8, +0x8E0, +0x8F0), before after_update and the body history read it
static void behaviour_anchor(uint8_t* b, uint32_t owner, double dt) {
  float x = 0, y = 0;
  if (!bh::anchor_take(owner, dt, &x, &y) || !hubcore::block_ok(b, gc::addr_of(b, gc::F::player_x, owner), 0x20)) return;
  for (gc::F f : {gc::F::player_x, gc::F::player_x_mid, gc::F::player_centre_x}) gc::setf(b, f, owner, x);
  for (gc::F f : {gc::F::player_y, gc::F::player_y_mid, gc::F::player_centre_y}) gc::setf(b, f, owner, y);
}
// behaviour: the behaviour engine's global frame (behaviour/bh_events.h), after each player update (f1 = the frame's
// seconds, read before the game's update clobbers it). Implied when behaviour mods loaded (hodproxy.cpp): the hub's
// entry patch also catches the update's direct callers, which a dispatcher hook does not (game test 2026-11-29: the
// SetFunction hook on 8244FFF8 never ran). Order 5: outside the ports' handlers (Familiars 10, Glyphs 60/61), so their update work is done first.
static void behaviour_ability_keep(void* c, uint8_t* b, uint32_t owner);   // (equipment abilities, below)
// Base-module motions (behaviour/bh_basemotions.h; behaviour.txt `motion` lines): word 0 of the named entries of a
// base-game player's own motion table copy (entity+0x74), written each update right after before_update, every copy
// (local and remote), as charhost_motion_map does for host seats. The player's module is matched to a template by
// charhost.h base_template (host seats 12-15: nullptr, left alone). One record per player object (8: HoD has at most
// 6 players), so a word whose mod went off gets back what it held.
static bh::BaseMotionRec g_bmo_rec[8];
static SRWLOCK g_bmo_rec_lk = SRWLOCK_INIT;
static void behaviour_base_motions(uint8_t* b, uint32_t owner) {
  if (bh::g_bmo_count.load(std::memory_order_relaxed) <= 0) return;
  uint32_t ctrl = gc::player_of(b, owner);
  const ::charhost::Template* t = ctrl ? chg::base_template(b, ctrl) : nullptr;
  if (!t || t->motion_count <= 0) return;
  int32_t id[bh::kMaxMotionLines];
  uint32_t anim[bh::kMaxMotionLines];
  int n = bh::base_motions_for(t, id, anim, bh::kMaxMotionLines);
  uint32_t tab = owner + ::charhost::kMotionsAt, vt = gc::rd(b, ctrl);
  if (!hubcore::block_ok(b, tab, 8u * (uint32_t)t->motion_count)) return;
  auto rd = [b, tab](int32_t i) { return gc::rd(b, tab + 8u * (uint32_t)i); };
  auto wr = [b, tab](int32_t i, uint32_t v) { gc::wr(b, tab + 8u * (uint32_t)i, v); };
  AcquireSRWLockExclusive(&g_bmo_rec_lk);
  bh::BaseMotionRec* r = nullptr;
  for (auto& e : g_bmo_rec)
    if (e.entity == owner) r = &e;
  if (n || (r && r->n)) {   // (nothing wanted and nothing to give back: no record taken)
    r = bh::base_motion_rec(g_bmo_rec, 8, owner, vt, GetTickCount64());
    int w = r ? bh::base_motion_apply(*r, t->motion_count, id, anim, n, rd, wr) : 0;
    static std::atomic<uint64_t> s_said;   // (dev check, at most every 3 s)
    uint64_t now = GetTickCount64(), last = s_said.load(std::memory_order_relaxed);
    if (w && now - last >= 3000 && s_said.compare_exchange_strong(last, now))
      logf("behaviour: base motions: %d word(s) of player %d's motion table (template %s) written", w,
           (int)gc::number(b, owner), t->name);
  }
  ReleaseSRWLockExclusive(&g_bmo_rec_lk);
}
static void behaviour_player_update(const hub::Next& next, void* c, uint8_t* b) {
  // (game scopes, bh_game.h: only around the engine's calls, never across next(): a hook nested in the game's update
  //  must not call the game with this entry's context, whose stack frames are live below it)
  double dt = *(double*)((uint8_t*)c + HOD_CTX_F1);
  uint32_t owner = (uint32_t)reg(c, 3);   // (the player object: read before the game's update clobbers r3)
  int host_seat = owner ? charhost_before(c, b, owner) : -1;   // (a host character's player: charhost.h)
  if (owner) {
    bh::GameScope scope(c, b);
    bh::ev_before_update(dt, owner, bh::owner_of_number(gc::number(b, owner)));
  }
  if (owner) behaviour_mp_regen(b, owner);   // (after before_update: a modifier made there holds this frame)
  if (owner) behaviour_gravity(b, owner);   // (the same: this update's state enters copy the held ctrl+708)
  if (host_seat >= 0) charhost_motion_map(b, owner, host_seat);   // (hod.motion_map: the same)
  else if (owner) behaviour_base_motions(b, owner);   // (behaviour.txt motion lines: base-game players)
  next(c, b);   // (speed and jump modifiers: behaviour_module_update below, around the module update itself)
  if (host_seat >= 0) charhost_after(c, b, owner, host_seat);   // (its state changes: outside any scope)
  if (owner) behaviour_anchor(b, owner, dt);   // (hod.anchor: after the native update moved it)
  behaviour_art_keep(c, b, owner, dt);   // (the mods' sprites with the stage: the proxy's own calls, outside the scope)
  if (owner && gc::is_player(b, owner)) behaviour_banks_keep(c, b);   // (the mods' sound banks: the same)
  if (owner) behaviour_music_keep(b);   // (hod.music's borrowed music slot back once the switch has begun)
  behaviour_enemy_sync_send(c, b, owner);   // (scripted enemies online: the role, and the host's position records)
  behaviour_stone_tick(c, b, owner);   // (v0.73 status_seconds: timed stones' records and ends; after the role)
  behaviour_fill_gather(b, owner);   // (v0.72 hod.enemy_fill: the filled enemies' part sprites for the draw hook)
  bh::GameScope scope(c, b);   // (its handlers, timers and drains may call the game: heal, mastery, skill power)
  bh::sound_stops_drain();   // (a failed or reloaded mod's live cues, stopped here: bh_sound.h)
  // HP after the update (player +0x924 -> stats +88 -> HP float +4, glyphs.h; NaN when unreadable): the engine
  // turns its >0 -> <=0 and <=0 -> >0 changes into death and revive (no game function marks either, research
  // 2026-11-29)
  uint32_t s = owner ? gc::stats_of(b, owner) : 0;
  float hp = s ? gc::getf(b, gc::F::player_stats_hp, s) : std::nanf("");
  // the equipment (15 item words at *(player +0x9C8)) and the body sprite *(player +0x2C) (+100 clip, +86 the drawn
  // frame, +88 its change counter; player +56 the motion): the engine's equip and anim are their changes
  bh::PlayerReads rd = {};
  if (uint32_t eq = owner ? gc::rd(b, owner + 0x9C8) : 0) {
    rd.has_equip = true;
    for (int i = 0; i < bh::kEquipSlots; i++) rd.equip[i] = gc::rd(b, eq + 4 * i);
  }
  if (uint32_t body = owner ? gc::rd(b, owner + 0x2C) : 0) {
    rd.has_anim = true;
    rd.clip = gc::rd(b, body + 100), rd.anim_count = gc::rd(b, body + 88);
    rd.frame = (int16_t)hubcore::rd16(b, body + 86), rd.motion = (int32_t)gc::rd(b, owner + 56);
  }
  bh::ev_player_update(dt, owner, owner ? bh::owner_of_number(gc::number(b, owner)) : -1, hp, &rd);   // (+0x938: the player number)
  behaviour_ability_keep(c, b, owner);   // (equipment abilities: after the handlers, so a grant made there sums now)
  behaviour_net_resend_flush(c, b, owner);   // (online: a changed loadout or grant sent again, B-online-midstage-abilities)
}

// 824495E8: the player's input builder (r3 = the player object; research 2026-11-29): after it, the character's input
// block *(player +0x924 -> +0x2C0) holds this frame's game-button masks (+0 held, +4 pressed, +8 released, +0xC a
// fourth, +0x10..+0x1C the sticks), which the player update reads later. Local players only (+0x930 == 1; remote
// copies get zeros, their actions come in packets). The engine's input handlers may consume (all zero, sticks too)
// or replace held/pressed/released.
static void behaviour_input(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3);   // (read before the builder's own work clobbers r3)
  next(c, b);
  if (!p || !gc::local(b, p)) return;
  uint32_t ch = gc::get(b, gc::F::player_ctrl, p), blk = ch ? gc::rd(b, ch + 0x2C0) : 0;
  if (!blk) return;
  uint32_t held = gc::rd(b, blk), pressed = gc::rd(b, blk + 4), released = gc::rd(b, blk + 8);
  bool consume = false;
  // (its handlers may call the game: hod.net.send, hod.sound, the stage and item lookups. After next(), in the player's
  //  own think 82446AD8 before it acts on the buttons; heal, cure, equip and the like only queue for the update's
  //  drain. Missing until 2026-12-05: every game call from an input handler failed, "the game call can't be made now")
  bh::GameScope scope(c, b);
  bool answered = bh::ev_input(p, bh::owner_of_number(gc::number(b, p)), &held, &pressed, &released, &consume);
  uint32_t mask = bh::isup_take(p);   // (hod.input.suppress: after the handlers, one read used)
  if (consume) held = pressed = released = 0;
  else held &= ~mask, pressed &= ~mask, released &= ~mask;
  // (hod.input.inject after suppress, then the read as the game gets it recorded for hod.input.history)
  bool injected = bh::iinj_apply_record(p, &held, &pressed, &released);
  bh::char_stream_input(p, held);   // (v0.68: the held buttons the game takes, a mirror = "buttons" state's word)
  // (hod.cast_skill{kind = "martial_art"}: a pending request goes in now, after the input handlers (one made there
  //  lands this frame) and right before the think's own matcher 82449A40, where a pressed command's goes; the scope
  //  above is open, the matcher's entry-89 call then finds ctrl+356 set and leaves it)
  bh::martial_take(p, bh::owner_of_number(gc::number(b, p)));
  if (!answered && !mask && !injected) return;
  if (consume) {
    for (uint32_t o = 0xC; o < 0x10; o += 4) gc::wr(b, blk + o, 0);
    for (uint32_t o = 0x10; o < 0x20; o += 4) gc::wrf(b, blk + o, 0.0f);
  }
  gc::wr(b, blk, held);
  gc::wr(b, blk + 4, pressed);
  gc::wr(b, blk + 8, released);
}

// ---- blocking events and hit (research 2026-11-29, static reading of v0.6.0)
static double& behaviour_f1(void* c) { return *(double*)((uint8_t*)c + HOD_CTX_F1); }
static bh::Kind behaviour_kind(uint8_t* b, uint32_t obj);
static bool behaviour_cancelled_hit(uint8_t* b, uint32_t src);   // (an attack answer's cancel: behaviour_attack)
// The hurt event's `by` (request 7a): the player behind a hurt's source: the source when it is a player, else the
// player named by the owner handle (+0xA4) of a source that is neither a player nor an enemy (a shot wrapper, a
// game collider: a native sub-weapon's or a whip's hit; the strikes' and the skill factory's shots keep it there)
static uint32_t behaviour_hurt_by(uint8_t* b, uint32_t src) {
  if (!src || !hubcore::block_ok(b, src, 0xA8)) return 0;
  uint32_t f = gc::rd(b, src + 8);
  if (f & 2) return src;
  if (f & 4) return 0;
  uint32_t o = gc::entity_of(b, gc::rd(b, src + 0xA4));
  return o && o != src && hubcore::block_ok(b, o, 12) && gc::is_player(b, o) ? o : 0;
}

// A damage rule's absorb must not turn a hit from a compiled Nathan collider into a heal (its E13 hook, later on this
// chain, takes one heal per (player, source)): such a hit is refused instead. The release proxy has no Nathan.
#ifndef HOD_RETIRED_NATHAN
static bool behaviour_nathan_collider(uint8_t* b, uint32_t src) { return nathan::own_collider(b, src); }
#else
static bool behaviour_nathan_collider(uint8_t*, uint32_t) { return false; }
#endif
// A heal's size through the damage rules with heals (v0.47): false when the heal is refused (cancelled, or nothing left)
static bool behaviour_heal_rules(uint32_t p, double* amount) {
  bool cancel = false;
  if (!(*amount > 0) || !bh::ev_heal_rules(p, amount, &cancel)) return true;
  return !cancel && *amount > 0;
}

// 8244BF10 incoming damage to a player (r3 = player, f1 = power (< 0: a heal), r7 = damage-type and status bits, r9 =
// the attacker's game handle; r3 = -1 out = refused, as Shield Rod and Nathan answer it): hurt before, hit after.
// A negative power (v0.47: heal colliders, ally strikes) goes through the damage rules with heals: the game's heal
// branch (+0x930 == 1: the recovery 8244E268, its green number and sync; else nothing) gets the new size, a refused heal
// returns 0 without it (the heal branch's own result, as Nathan's E13 skips a repeated heal). A damage rule's absorb
// turns the hit into a heal of the amount reached (then the heal rules), its status bits cleared.
// hod.hurt_self's own call (the mark names p on this thread): the source and `by` are p itself, kind player, so
// handlers see source == target
static void behaviour_player_hurt(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3);
  if (p && behaviour_f1(c) < 0) {
    double heal = -behaviour_f1(c);
    if (!behaviour_heal_rules(p, &heal)) {
      reg(c, 3) = 0;
      return;
    }
    if (heal != -behaviour_f1(c)) behaviour_f1(c) = -heal;
    return next(c, b);
  }
  if (!p || behaviour_f1(c) <= 0) return next(c, b);
  const bool self = bh::self_hurt_on(p);
  uint32_t src = self ? p : gc::entity_of(b, (uint32_t)reg(c, 9));
  if (!self && behaviour_cancelled_hit(b, src)) {   // (a whip hit an attack answer cancelled: refused, request 7a)
    reg(c, 3) = (uint64_t)-1;
    return;
  }
  bh::Kind sk = self ? bh::K_PLAYER : src ? behaviour_kind(b, src) : bh::K_NONE;
  double amount = behaviour_f1(c);
  uint32_t bits = (uint32_t)reg(c, 7);
  bool cancel = false, absorb = false;
  if (bh::ev_hurt(p, bh::K_PLAYER, src, sk, &amount, &bits, &cancel, nullptr,
                   !bh::ev_wants(bh::EV_HURT) ? 0 : self ? p : behaviour_hurt_by(b, src), &absorb)) {
    if (absorb) {   // (v0.47: the game's own heal branch heals; no hit event, HP rises. ev_hurt gives an absorb of
                    //  nothing as a cancel)
      if (behaviour_nathan_collider(b, src) || !behaviour_heal_rules(p, &amount)) {
        reg(c, 3) = (uint64_t)-1;
        return;
      }
      behaviour_f1(c) = -amount;
      reg(c, 7) = reg(c, 7) & ~(uint64_t)bh::kStatusMask;
      return next(c, b);
    }
    if (cancel) {
      reg(c, 3) = (uint64_t)-1;
      return;
    }
    behaviour_f1(c) = amount;
    reg(c, 7) = (reg(c, 7) & ~(uint64_t)0xFFFFFFFF) | bits;
  }
  uint32_t s = gc::stats_of(b, p);
  float before = s ? gc::getf(b, gc::F::player_stats_hp, s) : 0;
  next(c, b);
  float after = s ? gc::getf(b, gc::F::player_stats_hp, s) : 0;
  if (s && after < before) {
    bh::ev_note_hurt(p, bh::K_PLAYER);   // (damage rules' after_hit_seconds: before the hit event's handlers)
    bh::ev_obj_hit(src, sk, p, bh::K_PLAYER, before - after, bits & 0xFFE0);
  }
}

// hod.hurt_self's HP clamp: 8244E268 the HP change (r3 = player, f1 = the change, < 0 damage; it applies
// -int(change) through the component's vt+132 on the local player and shows the number, 82454000). Only BF10's damage
// step (its call returns to 0x8244C5B0) during a non-lethal self-hurt of that player on this thread: the change is
// cut so that 1 HP is left; at 1 HP (nothing left to take) the call is consumed: no HP change and no number, and BF10
// sees no death and still runs the flinch. DEF, Ancient Armor and Berserker change the damage after the hurt hook,
// so this is the one exact place. The HP is the stats' +4 (what drain_hp writes); the game truncates the change
constexpr uint32_t kSelfHurtHpRet = 0x8244C5B0;
static void behaviour_self_hp(const hub::Next& next, void* c, uint8_t* b) {
  const uint32_t p = (uint32_t)reg(c, 3), ret = (uint32_t)*(uint64_t*)((uint8_t*)c + 0x100);
  if (ret != kSelfHurtHpRet || !bh::self_hurt_on(p) || bh::g_self_hurt.lethal || !(behaviour_f1(c) < 0))
    return next(c, b);
  const uint32_t s = gc::stats_of(b, p);
  const float hp = s ? gc::getf(b, gc::F::player_stats_hp, s) : 0;
  if (!std::isfinite(hp)) return next(c, b);
  const double room = std::floor((double)hp) - 1;   // (the most this hit may take and leave 1 HP)
  if (!(room >= 1)) return;   // (consumed)
  if (-behaviour_f1(c) > room) behaviour_f1(c) = -room;
  next(c, b);
}

// Enemy hurt: 82246DF0 (the enemy HP transaction: r3 = enemy, r4 bit 0 = a hit, r5 = pair, *pair = the attack
// descriptor: +4 bits, +0x10 the attacker's handle) computes the damage through 8245F478 (the attacker's scale, f1 in
// and out). The descriptor is shared by every target of the attack, so the amount is changed at 8245F478's return,
// for the thread inside an enemy's transaction (a small table by thread id; no thread_local). hit after, from HP +152.
struct BehaviourHurtCtx {
  DWORD tid;
  uint32_t enemy, desc;
  bool done;
};
static BehaviourHurtCtx g_bh_hurt[32];
static SRWLOCK g_bh_hurt_lk = SRWLOCK_INIT;
static int behaviour_hurt_find(DWORD tid) {
  int at = -1;
  AcquireSRWLockShared(&g_bh_hurt_lk);
  for (int i = 0; i < 32 && at < 0; i++)
    if (g_bh_hurt[i].tid == tid) at = i;
  ReleaseSRWLockShared(&g_bh_hurt_lk);
  return at;
}
static void behaviour_enemy_hp(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t e = (uint32_t)reg(c, 3), pair = (uint32_t)reg(c, 5);
  uint32_t desc = pair ? gc::rd(b, pair) : 0;
  if (!e || !desc || !gc::is_enemy(b, e)) return next(c, b);
  if (!((uint32_t)reg(c, 4) & 1)) {   // (no HP transaction; v0.73: a timed stone's take is still watched)
    uint8_t was = hubcore::rd8(b, e + kEnStone);
    next(c, b);
    if (bh::g_wants_strikes.load(std::memory_order_relaxed) && hubcore::rd8(b, e + kEnStone) == 1)
      behaviour_stone_take(b, e, gc::entity_of(b, gc::rd(b, desc + 0x10)), was, gc::rd(b, desc + 4));
    return;
  }
  DWORD tid = GetCurrentThreadId();
  int slot = -1;
  if (behaviour_hurt_find(tid) < 0) {   // (the outermost transaction of this thread only)
    AcquireSRWLockExclusive(&g_bh_hurt_lk);
    for (int i = 0; i < 32 && slot < 0; i++)
      if (!g_bh_hurt[i].tid) {
        g_bh_hurt[i] = {tid, e, desc, false};
        slot = i;
      }
    ReleaseSRWLockExclusive(&g_bh_hurt_lk);
  }
  float before = gc::getf(b, gc::F::enemy_hp, e);
  uint8_t stone_was = hubcore::rd8(b, e + kEnStone);   // (v0.73: the take of a timed stone, behaviour_stone_take)
  next(c, b);
  float after = gc::getf(b, gc::F::enemy_hp, e);
  if (slot >= 0) {
    AcquireSRWLockExclusive(&g_bh_hurt_lk);
    g_bh_hurt[slot] = {};
    ReleaseSRWLockExclusive(&g_bh_hurt_lk);
  }
  if (bh::g_wants_strikes.load(std::memory_order_relaxed) && hubcore::rd8(b, e + kEnStone) == 1)   // (taken or held:
    behaviour_stone_take(b, e, gc::entity_of(b, gc::rd(b, desc + 0x10)), stone_was, gc::rd(b, desc + 4));   //  no HP needed)
  if (after < before) {
    uint32_t src = gc::entity_of(b, gc::rd(b, desc + 0x10)), strike = 0;
    bh::Kind sk = src ? behaviour_kind(b, src) : bh::K_NONE;
    if (src && gc::rd(b, src + 0x190) == kBhStrikeTag && gc::rd(b, src) == src + gc::kColliderTable) {
      uint32_t owner = gc::rd(b, src + 0x194);   // (a mod's strike: its owner is the attacker)
      if (owner && gc::entity_of(b, gc::rd(b, src + 0xA4)) == owner && gc::is_player(b, owner))
        strike = gc::rd(b, src + 0x184), src = owner, sk = bh::K_PLAYER;
    if (strike) bh::strike_touch(strike);   // (its hit took HP: touched, as the hit event's strike says)
    }
    bh::ev_note_hurt(e, bh::K_ENEMY);   // (damage rules' after_hit_seconds on a mod's own enemy, v0.47)
    bh::ev_obj_hit(src, sk, e, bh::K_ENEMY, before - after, gc::rd(b, desc + 4) & 0xFFE0, strike);
  }
}
// 8245F478 the attacker's damage scale (r4 = the attacker's handle, f1 = damage in and out): inside an enemy's
// transaction on this thread, its first call is the enemy's hurt
static void behaviour_damage_scale(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t ah = (uint32_t)reg(c, 4);
  next(c, b);
  int i = behaviour_hurt_find(GetCurrentThreadId());
  if (i < 0 || g_bh_hurt[i].done) return;
  g_bh_hurt[i].done = true;
  uint32_t e = g_bh_hurt[i].enemy, desc = g_bh_hurt[i].desc;
  uint32_t src = gc::entity_of(b, ah);
  if (behaviour_cancelled_hit(b, src)) {   // (an attack answer's cancel: request 7a)
    behaviour_f1(c) = 0.0;
    return;
  }
  double amount = behaviour_f1(c);
  uint32_t bits = gc::rd(b, desc + 4);
  bool cancel = false, absorb = false;
  if (amount > 0 && bh::ev_hurt(e, bh::K_ENEMY, src, src ? behaviour_kind(b, src) : bh::K_NONE, &amount, &bits, &cancel,
                                &absorb, bh::ev_wants(bh::EV_HURT) ? behaviour_hurt_by(b, src) : 0)) {
    behaviour_f1(c) = cancel ? 0.0 : amount;
    if (absorb) behaviour_enemy_absorb(b, e);   // (the declaring mod's own enemy: plan part B)
  }
}

// 8244E3C8 MP gain (r3 = player, f1 = amount (truncated by the game; < 0 drains), r5 popup, r6 mute; the caller's
// return address names the source)
static void behaviour_mp_gain(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3);
  if (p && behaviour_f1(c) != 0 && behaviour_f1(c) == behaviour_f1(c)) {
    uint32_t ret = (uint32_t)*(uint64_t*)((uint8_t*)c + 0x100);
    int src = ret == 0x8244C6BC ? bh::MPS_HIT : ret == 0x8244E138 ? bh::MPS_CURSE : ret == 0x8245BA38 ? bh::MPS_ITEM
            : ret == 0x8245BD64 ? bh::MPS_HEARTS : bh::MPS_OTHER;
    double amount = behaviour_f1(c);
    if (bh::ev_mp_gain(p, bh::owner_of_number(gc::number(b, p)), src, &amount)) behaviour_f1(c) = amount;
  }
  next(c, b);
}

// 8246C408 a weapon's attack flags (a leaf: r3 = the weapon object, +0x2C its owner's handle; r3 out = flags): the
// player's attack event ORs the handlers' added element bits into the flags. Its scale (DSS gaps 2) goes on the
// damage by the caller (the return address; the exe's only two, recomp 2026-12-01): the whip hit setup 8246F5C0 stored
// the weapon's +0x6C into its hit's +0x110 (float) just before the call, the hit in r30 (callee-saved; the leaf
// touches neither r30 nor r8); the weapon collision query 82469D18 passes the integer damage in r8 to the shape
// registration 823C4C40 right after. Each call sets the damage again from the native value, so scaling it once per
// call never compounds.
//
// cancel (Dana's request 7a): the weapon collision query's shape is not registered (behaviour_attack_shape below: its
// registration 823C4C40 returns to 8246A0BC, straight after the flags call with nothing between, on this thread); the
// whip hit (a game collider, as the strikes: an enemy's hurt descriptor +0x10 names it, the attacker's handle 8245F478
// is given) is marked for its swing: its damage to an enemy is 0 (the hurt event's enemy cancel: behaviour_damage_scale)
// and a player hurt by it refuses the hit (only that damage: the hit still touches breakables and gimmicks, and an
// enemy may still react; a full drop needs the collider's target flags, not read yet). Each whip setup decides again
// (the mark is cleared first, also when no mod wants the event any more); the mark names the collider's handle too, so a freed and reused collider never matches.
static const uint32_t kBhRetWhipSetup = 0x8246F7F4, kBhRetWeaponQuery = 0x8246A0A0, kBhRetQueryShape = 0x8246A0BC;
struct BhCancelHit { uint32_t hit, handle; };
static BhCancelHit g_bh_cancel_hit[16];
static int g_bh_cancel_next;
static std::atomic<int> g_bh_cancel_n{0};   // (marks live: the hot paths' fast check)
static SRWLOCK g_bh_cancel_lk = SRWLOCK_INIT;
static void behaviour_cancel_mark(uint8_t* b, uint32_t hit, bool on) {
  if (!on && g_bh_cancel_n.load(std::memory_order_relaxed) <= 0) return;
  uint32_t handle = gc::rd(b, hit + 4);
  AcquireSRWLockExclusive(&g_bh_cancel_lk);
  int at = -1;
  for (int i = 0; i < 16 && at < 0; i++)
    if (g_bh_cancel_hit[i].hit == hit) at = i;
  if (on) {
    if (at < 0) {
      for (int i = 0; i < 16 && at < 0; i++)
        if (!g_bh_cancel_hit[i].hit) at = i;
      if (at < 0) at = g_bh_cancel_next, g_bh_cancel_next = (g_bh_cancel_next + 1) % 16;   // (full: the oldest goes)
      else g_bh_cancel_n.fetch_add(1);
    }
    g_bh_cancel_hit[at] = {hit, handle};
  } else if (at >= 0) {
    g_bh_cancel_hit[at] = {};
    g_bh_cancel_n.fetch_sub(1);
  }
  ReleaseSRWLockExclusive(&g_bh_cancel_lk);
}
static bool behaviour_cancelled_hit(uint8_t* b, uint32_t src) {
  if (!src || g_bh_cancel_n.load(std::memory_order_relaxed) <= 0) return false;
  uint32_t handle = gc::rd(b, src + 4);
  bool hit = false;
  AcquireSRWLockShared(&g_bh_cancel_lk);
  for (int i = 0; i < 16 && !hit; i++) hit = g_bh_cancel_hit[i].hit == src && g_bh_cancel_hit[i].handle == handle;
  ReleaseSRWLockShared(&g_bh_cancel_lk);
  return hit;
}
// the weapon query's cancelled shape: this thread's id, armed by the flags call, taken by the registration after it
static volatile LONG g_bh_cancel_query[32];
static std::atomic<int> g_bh_cancel_armed{0};
static bool behaviour_query_take(DWORD tid) {   // (true: this thread was armed; now disarmed)
  if (g_bh_cancel_armed.load(std::memory_order_relaxed) <= 0) return false;
  for (int i = 0; i < 32; i++)
    if (InterlockedCompareExchange(&g_bh_cancel_query[i], 0, (LONG)tid) == (LONG)tid) {
      g_bh_cancel_armed.fetch_sub(1);
      return true;
    }
  return false;
}
static void behaviour_query_arm(DWORD tid) {
  for (int i = 0; i < 32; i++)
    if (InterlockedCompareExchange(&g_bh_cancel_query[i], (LONG)tid, 0) == 0) {
      g_bh_cancel_armed.fetch_add(1);
      return;
    }   // (32 threads armed at once: this hit is not cancelled)
}
static void behaviour_attack(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t w = (uint32_t)reg(c, 3), ret = (uint32_t)*(uint64_t*)((uint8_t*)c + 0x100);
  next(c, b);
  uint32_t hit = ret == kBhRetWhipSetup ? (uint32_t)reg(c, 30) : 0;
  if (hit && !hubcore::block_ok(b, hit, 0x114)) hit = 0;
  if (hit) behaviour_cancel_mark(b, hit, false);   // (each swing decides again)
  if (ret == kBhRetWeaponQuery) behaviour_query_take(GetCurrentThreadId());   // (a stale arm never outlives a call)
  uint32_t owner = w ? gc::entity_of(b, gc::rd(b, w + 0x2C)) : 0;
  if (!owner || !gc::is_player(b, owner)) return;
  uint32_t add = 0;
  double k = 1;
  bool cancel = false;
  if (!(uint32_t)reg(c, 3) || !bh::ev_attack(owner, w, &add, &k, &cancel)) return;   // (0: no attack)
  if (cancel) {
    if (hit) behaviour_cancel_mark(b, hit, true);
    else if (ret == kBhRetWeaponQuery) behaviour_query_arm(GetCurrentThreadId());
    return;
  }
  reg(c, 3) = reg(c, 3) | add;
  if (k == 1) return;
  if (ret == kBhRetWhipSetup) {
    if (!hit) return;
    float d = gc::rdf(b, hit + 0x110);
    double v = bh::ev_attack_scaled(d, k);
    if (v != d) gc::wrf(b, hit + 0x110, (float)v);
  } else if (ret == kBhRetWeaponQuery) {
    int32_t d = (int32_t)(uint32_t)reg(c, 8);
    double v = bh::ev_attack_scaled(d, k);
    if (v != d) reg(c, 8) = (uint64_t)(int64_t)(int32_t)v;
  }
}

// 8245D008 a mastery award (r3 the player's handle, r4 the game's skill kind 1/3/6/7, r5 the skill's index; RE of
// v0.6.0, recomp.21 2026-12-01): for this machine's player (+0x930 == 1) the game computes points = int(int(stat 12 +
// c) x a mode factor 825928D0), at least 1, turns (kind, index) into the item id and, through 823C8BE8 with the
// character (vt+576), into one word of the save's mastery block (82223348 + 0x1018 + 0x98E x 4: 16 characters x 50
// words), which it raises by the points, capped at 99999. The mastery event replaces the points: the block is copied
// before the native call and compared after it; the one word it raised is set to the word before + the answer
// (0-99999). Two words changed, or none (already at the cap): no event.
static const uint32_t kBhMasteryWords = 16 * 50;
static void behaviour_mastery(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t h = (uint32_t)reg(c, 3), kind = (uint32_t)reg(c, 4), index = (uint32_t)reg(c, 5);
  uint32_t owner = bh::ev_mastery_wanted() && bh::ev_mastery_cast_kind((int)kind) && index < 0x10000
                       ? gc::entity_of(b, h) : 0;
  uint32_t block = 0;
  if (owner && gc::is_player(b, owner) && gc::local(b, owner)) {
    uint64_t none[1] = {0}, g = 0;
    if (hub::call(c, b, 0x82223348, none, 0, &g) && (uint32_t)g) block = gc::addr_of(b, gc::F::save_mastery, gc::save(b));
    if (block && !hubcore::block_ok(b, block, kBhMasteryWords * 4)) block = 0;
  }
  static_assert(kBhMasteryWords * 4 <= 4096, "the copy is on the stack");
  uint32_t before[kBhMasteryWords];
  if (block) memcpy(before, b + block, sizeof before);
  next(c, b);
  if (!block) return;
  int at = -1;
  for (uint32_t i = 0; i < kBhMasteryWords; i++) {
    if (!memcmp(&before[i], b + block + i * 4, 4)) continue;
    if (at >= 0) return;   // (two words: not this call's alone)
    at = (int)i;
  }
  if (at < 0) return;
  uint32_t a = block + (uint32_t)at * 4, old = _byteswap_ulong(before[at]), now = gc::rd(b, a);
  if (now <= old || now > 99999) return;
  int32_t points = (int32_t)(now - old);
  if (bh::ev_mastery(owner, (int)kind, (int32_t)index, &points))
    gc::wr(b, a, (std::min)(99999u, old + (uint32_t)points));
}

// The object events (behaviour/bh_objects.h; research 2026-11-29, static reading of v0.6.0): each handler only
// queues (these run inside the object manager's critical section, or in its delete sweep); the engine drains the
// queue at its next frame point. Kind from the base entity's flags at +8 (set by each base constructor): 2 player,
// 4 enemy, 8 / 0x10 / 0x20 shots and player skill objects, 1 gimmicks (actors); other objects make no events.
static bh::Kind behaviour_kind(uint8_t* b, uint32_t obj) {
  uint32_t f = gc::rd(b, obj + 8);
  return f & 2 ? bh::K_PLAYER : f & 4 ? bh::K_ENEMY : f & 0x38 ? bh::K_SHOT : f & 1 ? bh::K_ACTOR : bh::K_NONE;
}
// 825BDD98 (a map insert): the object manager's active-tree insert when r4 = manager +0xC4; r7 -> {key, handle},
// once per object after its whole constructor chain
static void behaviour_obj_insert(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t m = gc::global(b, gc::G::entity_manager);
  uint32_t r4 = (uint32_t)reg(c, 4), r7 = (uint32_t)reg(c, 7);
  if (m && r4 == m + 0xC4 && r7) {
    uint32_t obj = gc::entity_of(b, gc::rd(b, r7 + 4));
    bh::Kind k = obj ? behaviour_kind(b, obj) : bh::K_NONE;
    if (k != bh::K_NONE) bh::ev_obj_spawn(obj, k);
  }
  next(c, b);
}
// 825BD700: the base entity destructor (r3 = the object, still readable, its +8 flags too; once per object). Only the
// kinds that make events are queued (the rest would only fill the queue in a teardown burst)
static void behaviour_obj_destroy(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t obj = (uint32_t)reg(c, 3);
  if (obj && behaviour_kind(b, obj) != bh::K_NONE) bh::ev_obj_remove(obj);
  next(c, b);
}
// 82247990: an enemy's kill handling (drops, kill count, score; r3 = the enemy): once per kill on the machine that
// counts it
static void behaviour_enemy_kill(const hub::Next& next, void* c, uint8_t* b) {
  bh::ev_obj_death((uint32_t)reg(c, 3), bh::K_ENEMY);
  next(c, b);
}

// ---- cast, cast_preload, equip, anim, draw_body, menu (research 2026-11-29, static reading of v0.6.0; the session
// notes' CAST_EQUIP_ANIM_DRAW_MENU_RESEARCH)
// A cast: the character's update (inside the player's late update 824474D8) spends the MP and queues the request;
// 824474D8 drains the queue through 8244CE88 into 8244CA98 (r3 player, r4 index in its item type, r5 spawn kind, r6
// sub, r7 cast slot 1..4, the level at the caller's r1+100), which makes the launcher (kept at player +(641+slot)*4)
// and, for a local player online, the network record; a remote player's replay comes through the packet drain into the
// same function. The launcher fires the skill factory 82487EF8 at once, inside 8244CA98: 8246C4B0 makes it (for every
// kind, r4 = 0: the class with vtable 0x821E9B18), 8244CA98 calls its vtable +88 = 8246FB18, which calls 824881C8
// (the kind table) -> tail call 82487EF8 (so the factory's lr is kLauncherReturn, r6 = launcher +0x48), stores the
// result handle at +0x98 (8244CA98 copies that into the player's slot word +(641+slot)*4) and sets its fired byte +0x9C
// when the factory made something. (Re-read 2026-12-04, owed #300: the factory call was taken to come later, so
// "handled" marked the slot after 8244CA98 and never skipped anything; Simon's Bible and Cross still flew.)
//   refuse = 8244CA98 not called (no launcher, no packet); a local player gets back the MP of this late update
//   (the difference to the MP saved before it: two spends in one update share it);
//   handled = 8244CA98 runs (the launcher and the packet stay, so other machines see the cast and ask their own mods);
//   the factory call its launcher makes inside it, on this thread, for this player, is skipped with r3 = 0 and
//   fired = 1 (as the glyph ports end DLC indexes), and cast_fire is queued there. The MP the game spent stays spent
//   (spec: "MP and throw pose kept"; a claim's own cost comes on top).
// Not covered: held items (824501D0 / 824504F0) and enemy casts (82252A68).
static uint64_t lr_of(void* c) { return *(uint64_t*)((uint8_t*)c + 0x100); }
struct BehaviourMp {
  uint32_t player;
  float mp;
};
static BehaviourMp g_bh_mp[16];
static SRWLOCK g_bh_mp_lk = SRWLOCK_INIT;
static BehaviourMp* behaviour_mp_slot(uint32_t p, bool make) {
  BehaviourMp* at = nullptr;
  AcquireSRWLockShared(&g_bh_mp_lk);
  for (auto& x : g_bh_mp)
    if (x.player == p) at = &x;
  ReleaseSRWLockShared(&g_bh_mp_lk);
  if (at || !make) return at;
  AcquireSRWLockExclusive(&g_bh_mp_lk);
  for (auto& x : g_bh_mp)
    if (!at && x.player == p) at = &x;
  for (auto& x : g_bh_mp)
    if (!at && !x.player) (at = &x)->player = p;
  if (!at) (at = &g_bh_mp[p >> 4 & 15])->player = p;   // (full: a stale player's slot is taken)
  ReleaseSRWLockExclusive(&g_bh_mp_lk);
  return at;
}
// 824474D8 the player's late update (r3 = the player; before): the MP before the character's update spends any
static void behaviour_late_update(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3);
  if (p && bh::ev_wants(bh::EV_CAST))
    if (uint32_t s = gc::stats_of(b, p))
      if (BehaviourMp* m = behaviour_mp_slot(p, true)) m->mp = gc::getf(b, gc::F::player_stats_mp, s);
  next(c, b);
}

// The "handled" casts running 8244CA98 right now: {thread, player}. Its launcher's factory call comes inside that call
// on the same thread, so the factory skips a launcher's call only while its thread is in a handled cast of the
// launcher's owner (+0x2C: the handle 8246FB18 resolves for the point and the player component, i.e. the player
// object 8244CA98 got). No thread_local (proxy rule): a small table of thread ids.
struct BehaviourHandling {
  std::atomic<DWORD> tid;
  uint32_t player;
};
static BehaviourHandling g_bh_handling[16];
static std::atomic<int> g_bh_handling_n{0}, g_bh_handled_logged{0};
static BehaviourHandling* behaviour_handling_begin(uint32_t p) {
  DWORD me = GetCurrentThreadId();
  for (auto& x : g_bh_handling) {
    DWORD free_ = 0;
    if (x.tid.compare_exchange_strong(free_, me)) {
      x.player = p;
      g_bh_handling_n.fetch_add(1);
      return &x;
    }
  }
  return nullptr;   // (16 threads in handled casts at once: never; this one then fires natively)
}
static void behaviour_handling_end(BehaviourHandling* x) {
  if (!x) return;
  x->player = 0;
  x->tid.store(0);
  g_bh_handling_n.fetch_sub(1);
}
// The player whose handled cast this thread is in, if the launcher is that player's (0: none)
static uint32_t behaviour_handling_player(uint8_t* b, uint32_t launcher) {
  DWORD me = GetCurrentThreadId();
  uint32_t owner = gc::entity_of(b, gc::rd(b, launcher + 0x2C));
  for (auto& x : g_bh_handling)
    if (x.tid.load() == me && x.player && owner == x.player) return x.player;
  return 0;
}
static void behaviour_cast(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3), index = (uint32_t)reg(c, 4), kind = (uint32_t)reg(c, 5), sub = (uint32_t)reg(c, 6),
           slot = (uint32_t)reg(c, 7);
  if (kind == 11 && sub == 1 && p && !((uint32_t)reg(c, 9) & 0xFFFF) && ((uint32_t)reg(c, 10) & 0xFFFF) == esync::kRecordTag) {
    uint32_t id = 0;   // (an enemy position record, enemysync.h: kept from a remote player's copy; the game's own
    float x = 0, y = 0;   //  call queues it for sending on the sender's machine)
    bool still = false;
    if (gc::is_player(b, p) && !gc::local(b, p) &&
        esync::unpack(index, (uint32_t)reg(c, 7), (uint32_t)reg(c, 8), behaviour_f1(c), &id, &x, &y, &still))
      esync::receive(id, bh::g_stage_gen.load(std::memory_order_relaxed), x, y, still, GetTickCount64());
    return next(c, b);
  }
  if (kind == 11 && sub == 1 && p && !((uint32_t)reg(c, 9) & 0xFFFF) && ((uint32_t)reg(c, 10) & 0xFFFF) == estone::kRecordTag) {
    uint32_t id = 0, ds = 0;   // (v0.73 a timed stone's record, enemystone.h: from a remote player's copy only)
    if (gc::is_player(b, p) && !gc::local(b, p) &&
        estone::unpack(index, (uint32_t)reg(c, 7), (uint32_t)reg(c, 8), &id, &ds))
      estone::receive(bh::g_stage_gen.load(std::memory_order_relaxed), id, ds, GetTickCount64());
    return next(c, b);
  }
  if (kind == 11 && sub == 1 && p && bh::ev_wants(bh::EV_NET) && gc::is_player(b, p))   // (a mod message,
    bh::ev_net_seen(p, index & 0xFFFF, (uint32_t)reg(c, 9) & 0xFFFF, (uint32_t)reg(c, 10) & 0xFFFF);   //  bh_net.h)
  if (kind == 11 && sub == 1 && p && !((uint32_t)reg(c, 10) & 0xFFFF) && ((uint32_t)reg(c, 9) & 0x8000) &&
      gc::is_player(b, p))   // (an engine state record, bh_character.h: a remote host copy's display)
    charhost_record(c, b, p, index & 0xFFFF, (uint32_t)reg(c, 7) & 0xFF, (uint32_t)reg(c, 8) & 0xFF,
                    (uint32_t)reg(c, 9) & 0xFFFF, behaviour_f1(c));
  if (kind == 11 && sub == 1 && p && !((uint32_t)reg(c, 9) & 0xFFFF) && ((uint32_t)reg(c, 10) & 0xFFFF) == bh::kStreamTag &&
      gc::is_player(b, p))   // (an engine stream record, v0.68: a remote host copy's frame record)
    charhost_stream_record(b, p, index & 0xFFFF, (uint32_t)reg(c, 7) & 0xFF, (uint32_t)reg(c, 8) & 0xFF, behaviour_f1(c));
  if (kind == 11 && sub == 1 && p && !((uint32_t)reg(c, 9) & 0xFFFF) && ((uint32_t)reg(c, 10) & 0x8000) &&
      gc::is_player(b, p))   // (an engine held record, request 7c: a remote host copy's held attack)
    charhost_held_record(b, p, index & 0xFFFF, (uint32_t)reg(c, 7) & 0xFF, (uint32_t)reg(c, 8) & 0xFF,
                         (uint32_t)reg(c, 10) & 0xFFFF);
  if (!p || kind < 1 || kind > 11 || (kind == 11 && sub == 1) || !bh::ev_wants(bh::EV_CAST) || !gc::is_player(b, p))
    return next(c, b);
  // (the low byte is the skill's level from 1: game test 2026-11-29, Refectio at level 1 read 1 here while the
  //  factory's r9 is 0 and its power -64.1 is skill_power's level 0; the event's level is 0-based, as r9)
  int32_t level = (int32_t)(gc::rd(b, (uint32_t)reg(c, 1) + 100) & 0xFF);
  level = level > 0 ? level - 1 : 0;
  float cost = 0;
  uint8_t ans;
  {
    bh::GameScope scope(c, b);   // (cast handlers may ask the game for a skill's power)
    ans = bh::ev_cast(p, bh::owner_of_number(gc::number(b, p)), (int32_t)kind, (int32_t)index, level, &cost);
  }
  if (ans != bh::CAST_REFUSE && cost > 0 && gc::local(b, p)) {   // (a claim's MP cost: checked and spent
    uint32_t s = gc::stats_of(b, p);                                        //  on the owner's machine only, v0.9;
    float now = s ? gc::getf(b, gc::F::player_stats_mp, s) : 0;                                  //  short of it, the cast is refused)
    if (!s || !(now >= cost)) ans = bh::CAST_REFUSE;
    else gc::setf(b, gc::F::player_stats_mp, s, now - cost);
  }
  if (cost > 0 && ans != bh::CAST_REFUSE)   // (the claim's cast went ahead: its handlers are told; paid = MP spent here)
    bh::ev_cast_paid(p, bh::owner_of_number(gc::number(b, p)), (int32_t)kind, (int32_t)index, level, gc::local(b, p));
  if (ans == bh::CAST_REFUSE) {
    if (gc::local(b, p))   // (local: give back what this late update spent)
      if (BehaviourMp* m = behaviour_mp_slot(p, false))
        if (uint32_t s = gc::stats_of(b, p)) {
          float now = gc::getf(b, gc::F::player_stats_mp, s);
          if (m->mp == m->mp && now < m->mp) gc::setf(b, gc::F::player_stats_mp, s, m->mp);
        }
    return;   // (r3 out is not used by its callers)
  }
  (void)slot;
  if (ans != bh::CAST_HANDLED) return next(c, b);
  BehaviourHandling* h = behaviour_handling_begin(p);   // (the launcher fires inside: behaviour_factory skips it)
  next(c, b);
  behaviour_handling_end(h);
}
// 82487EF8 the skill factory (before): the factory call of a handled cast's launcher, made inside its 8244CA98 on this
// thread, makes nothing (r3 = 0, so the launcher's +0x98 and the player's slot word get 0: 8244CE88's and the reset's
// later vtable +88 calls through 82487E90 go to the slot words' objects and skip a 0 word). The fired byte +0x9C is set
// as the game sets it for a made object (no reader of it was found; kept from the earlier code).
static void behaviour_factory(const hub::Next& next, void* c, uint8_t* b) {
  if (g_bh_handling_n.load(std::memory_order_relaxed) && (uint32_t)lr_of(c) == gc::kLauncherReturn) {
    uint32_t launcher = (uint32_t)reg(c, 6) - 0x48;
    uint32_t player = behaviour_handling_player(b, launcher);
    if (player) {
      // cast_fire: the launcher's (8246FB18) own record of the call: +0x8C cast kind, +0x88 index (its r3 / r4 into
      // 824881C8), +0x48 / +0x4C the point (r6; from 82448730), +0x58 the facing flag (r7; 8244CA98 stores the
      // player ctrl's vt+648: 0 right, 1 left; game-tested 2026-12-04, cast_fire's dir 1 / -1), +0x94 level from 1
      // (r9 = max(it - 1, 0))
      int32_t lv = (int32_t)gc::rd(b, launcher + 0x94) - 1;
      uint32_t flip = gc::rd(b, launcher + 0x58);
      bh::ev_cast_fire(player, bh::owner_of_number(gc::number(b, player)), (int32_t)gc::rd(b, launcher + 0x8C),
                       (int32_t)gc::rd(b, launcher + 0x88), lv > 0 ? lv : 0, gc::rdf(b, launcher + 0x48),
                       gc::rdf(b, launcher + 0x4C), flip ? -1 : 1);
      hubcore::wr8(b, launcher + 0x9C, 1);
      reg(c, 3) = 0;
      if (g_bh_handled_logged.fetch_add(1) < 8)
        logf("cast handled: the launcher's skill object not made (player %d, kind %d, index %d, at %.1f, %.1f, flip %u)",
             (int)gc::number(b, player), (int)gc::rd(b, launcher + 0x8C), (int)gc::rd(b, launcher + 0x88),
             (double)gc::rdf(b, launcher + 0x48), (double)gc::rdf(b, launcher + 0x4C), flip);
      return;
    }
  }
  next(c, b);
}

// cast_preload: the equip setter 8245A400 (r3 the equipment object, +104 its player's handle; r4 the item id, r5 the
// slot; before) preloads the item's skill resources (at stage start for every slot, on every change, for remote
// players' equipment). A handled/refused answer skips 8248D998 inside it on this thread (r3 factory kind, r4 index: the
// loader of skills the game has no preload of its own, i.e. mod rows; native skills load as before).
static std::atomic<DWORD> g_bh_noload[16];
static int behaviour_item_kind(uint32_t item, int32_t* index) {   // (the item types' first ids -> spawn kinds)
  static const struct {
    uint32_t first, end;
    int kind;
  } kTypes[] = {{0x33, 0x227, 1},   {0x60F, 0x673, 2}, {0x673, 0x73B, 3}, {0x73B, 0x745, 4}, {0x745, 0x80D, 5},
                {0x80D, 0x871, 6},  {0x871, 0x8A3, 7}, {0x8A3, 0x8AD, 8}, {0x8AD, 0x911, 10}};
  for (const auto& t : kTypes)
    if (item >= t.first && item < t.end) {
      *index = (int32_t)(item - t.first);
      return t.kind;
    }
  return 0;
}
static void behaviour_equip_set(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t eq = (uint32_t)reg(c, 3), item = (uint32_t)reg(c, 4);
  int32_t index = 0;
  int kind = eq && bh::ev_wants(bh::EV_CAST_PRELOAD) ? behaviour_item_kind(item, &index) : 0;
  uint32_t p = kind ? gc::entity_of(b, gc::rd(b, eq + 104)) : 0;
  if (!p || !gc::is_player(b, p) || !bh::ev_cast_preload(p, bh::owner_of_number(gc::number(b, p)), kind, index)) return next(c, b);
  DWORD tid = GetCurrentThreadId();
  std::atomic<DWORD>* mine = nullptr;
  for (auto& x : g_bh_noload) {
    DWORD v = 0;
    if (!mine && x.compare_exchange_strong(v, tid)) mine = &x;
  }
  next(c, b);
  if (mine) mine->store(0);
}
static void behaviour_skill_load(const hub::Next& next, void* c, uint8_t* b) {
  DWORD tid = GetCurrentThreadId();
  for (auto& x : g_bh_noload)
    if (x.load(std::memory_order_relaxed) == tid) return;   // (a handled preload: nothing loaded)
  next(c, b);
}

// item_use / pickup (docs/research/ITEM_EVENTS_RE.md, static reading of v0.6.0). 8245B100 (r3 the equipment object,
// +104 its player's handle; r4 the item id; r5 from_use: 1 the item button 82448F08, 0 an instant pickup from 82460F40)
// applies hearts, consumables and specials and, for a use, consumes. 82460F40 (r3 the player, r4 the message) gives a
// message-260 item on the owner's machine (player +4 == 8245CCE8(), the first local player): an instant item through
// 8245B100, else money, consumable 22's one-shot flag, or the inventory add 82459050 (r3 player +2508, r4 the item).
//   item_use fires for consumables (type 13) but index 62 (the cast hook sees it as (spell, 2)), local, able players.
//     refuse = 8245B100 skipped (r3 = 0): nothing applied, nothing consumed;
//     handled = 8245B100 skipped, and the game's own consume and feedback done here (copy the engine, RE §5.3).
//   pickup fires for message 260 on the owner's machine, the player able.
//     refuse = 82460F40 skipped: no give, no popup, no found bit;
//     handled = 82460F40 runs with its give skipped on this thread (8245B100 and 82459050: r3 = 0), so the popup and
//     the found bit stay; money and consumable 22 (which give without those calls) skip 82460F40 entirely.
static const uint32_t kBhItemTypes = 0x821D4878;   // the id decoder's type bounds (823C8BE8): 16 + 1 words
// An item id's type (the first t with id < bounds[t + 1]; 0 past them, as 823C8BE8) and index (id - bounds[t])
static int behaviour_item_type(uint8_t* b, uint32_t item, int32_t* index) {
  *index = -1;
  if (!item) return 0;
  for (int t = 0; t < 16; t++)
    if (item < gc::rd(b, kBhItemTypes + 4 * (uint32_t)(t + 1))) {
      *index = (int32_t)(item - gc::rd(b, kBhItemTypes + 4 * (uint32_t)t));
      return t;
    }
  return 0;
}
// Familiars G5 (hod.owned): the save inventory byte >> 4 of an item (type 1..15 + index, or type -1 + the item id),
// plain reads (the game object without a call: gc::game_object); -1 no such item or no game object yet
static int behaviour_game_owned(uint8_t* b, int type, int index) {
  uint32_t game = gc::game_object(b), item = 0;
  if (!game || index < 0) return -1;
  if (type == -1) {
    if (!index || (uint32_t)index >= gc::rd(b, kBhItemTypes + 4 * 16)) return -1;
    item = (uint32_t)index;
  } else {
    if (type < 1 || type > 15) return -1;
    uint32_t lo = gc::rd(b, kBhItemTypes + 4 * (uint32_t)type), hi = gc::rd(b, kBhItemTypes + 4 * (uint32_t)(type + 1));
    if (lo > hi || (uint32_t)index >= hi - lo) return -1;
    item = lo + (uint32_t)index;
  }
  if (item >= 0x208B) return -1;   // (82224B48, the game's own count: a byte per id below 0x208B)
  return gc::get(b, gc::F::save_inventory, gc::save(b), item) >> 4;
}
// hod.saved_equip (Dana's request, 2026-12-04): character 1..16's slot 0..14 in this machine's save model, a plain read
// as behaviour_game_owned's: the loadout word 82224948 writes (save + 0x28 + (character - 1) x 60 + 4 x slot; the
// equipment screens' commit 823EBCC8 and the setter 8245A400 both go through it, so a change on the menus before a
// stage reads back at once). The compiled nathan-dss feature's E7/E8 read the same words (nathan.h save_equipment).
// -1 no game object yet.
static int64_t behaviour_game_saved_equip(uint8_t* b, int character, int slot) {
  uint32_t game = gc::game_object(b);
  if (!game || character < 1 || character > 16 || slot < 0 || slot > 14) return -1;
  return gc::get(b, gc::F::save_equip, gc::save(b), 60u * (uint32_t)(character - 1) + 4u * (uint32_t)slot);
}
// hod.mastery (v0.69): character 1..16's mastery word for index 0..49, a plain read of the block behaviour_mastery
// copies (82223348's game object + 0x1018 + 0x98E x 4: 16 characters x 50 words; 8245D008 raises the word
// (character - 1) x 50 + the skill's index within its item kind, 823C8BE8 = id minus the kind's base; nathan.h E11
// reads the same word). -1 no game object yet.
static int64_t behaviour_game_saved_mastery(uint8_t* b, int character, int index) {
  uint32_t game = gc::game_object(b);
  if (!game || character < 1 || character > 16 || index < 0 || index >= 50) return -1;
  return gc::get(b, gc::F::save_mastery, gc::save(b), 200u * (uint32_t)(character - 1) + 4u * (uint32_t)index);
}
// The character's vt+156 / vt+168 checks (dead / unable: every item path tests both first). A call that fails counts
// as unable (the event is skipped; the game runs as before)
static bool behaviour_item_unable(void* c, uint8_t* b, uint32_t p) {
  uint32_t ch = gc::get(b, gc::F::player_ctrl, p), vt = ch ? gc::rd(b, ch) : 0;
  if (!vt) return true;
  for (uint32_t off : {156u, 168u}) {
    uint32_t fn = gc::rd(b, vt + off);
    uint64_t a[1] = {ch}, r = 0;
    if (!fn || !hub::call(c, b, fn, a, 1, &r) || (r & 0xFF)) return true;
  }
  return false;
}
// A "handled" item_use: the game's own consume (a button use only) and feedback, as 8245B100 does them after it
// applied something (0x8245BB78-0x8245BC8C): the save's count byte and slot-14 word (local player), equipment +76 and
// the unequip at 0, the inventory remove, the use voice 183 and the use motion (not 824490C8: its effect object is
// tied to base indexes)
static void behaviour_item_consume(void* c, uint8_t* b, uint32_t p, uint32_t item, int32_t index, bool button) {
  uint32_t ch = gc::get(b, gc::F::player_ctrl, p);
  if (button) {
    uint64_t id = 0, save = 0;
    if (ch) {   // (the character id, char vt+576; 0 without a character object, as the game's r25)
      uint64_t a[1] = {ch};
      uint32_t fn = gc::rd(b, gc::rd(b, ch) + 576);
      if (!fn || !hub::call(c, b, fn, a, 1, &id)) id = 0;
    }
    uint64_t none[1] = {0};
    if (gc::local(b, p) && hub::call(c, b, 0x82223348, none, 0, &save) && (uint32_t)save) {
      uint32_t sv = gc::save(b), k = (uint32_t)id - 1;
      uint8_t n = sv ? (uint8_t)gc::get(b, gc::F::save_slot14_count, sv, k) : 0;
      if (n) {
        if (--n == 0) gc::set(b, gc::F::save_equip, sv, k * 60 + 4 * 14, 0);
        gc::set(b, gc::F::save_slot14_count, sv, k, n);
      }
    }
    uint32_t eq = gc::rd(b, p + 0x9C8);
    if (eq) {
      uint32_t cnt = gc::rd(b, eq + 76) - 1;
      gc::wr(b, eq + 76, cnt);
      uint64_t a[2] = {eq, 14};
      if (cnt == 0) hub::call(c, b, 0x8245A7D0, a, 2);
    }
    uint64_t r[3] = {gc::rd(b, p + 0x9CC), item, 1};
    hub::call(c, b, 0x82459188, r, 3);
  }
  uint64_t v[2] = {p, 183};
  hub::call(c, b, 0x82453918, v, 2);
  uint32_t fn = ch ? gc::rd(b, gc::rd(b, ch) + 1120) : 0;
  uint64_t a[2] = {ch, (uint64_t)(uint32_t)index}, motion = 0;
  if (fn && hub::call(c, b, fn, a, 2, &motion)) {
    uint64_t m[2] = {p, (uint32_t)motion};
    hub::call(c, b, 0x82453960, m, 2);
  }
}
// The threads inside a "handled" pickup's 82460F40 (no thread_local: a small table of thread ids, as the preload's)
static std::atomic<DWORD> g_bh_nogive[16];
static std::atomic<int> g_bh_nogive_n{0};
static bool behaviour_nogive_here() {
  if (!g_bh_nogive_n.load(std::memory_order_relaxed)) return false;
  DWORD tid = GetCurrentThreadId();
  for (auto& x : g_bh_nogive)
    if (x.load(std::memory_order_relaxed) == tid) return true;
  return false;
}
// 8245B100 (before): a handled pickup's give is skipped; else item_use for a consumable
static void behaviour_item_apply(const hub::Next& next, void* c, uint8_t* b) {
  if (behaviour_nogive_here()) {
    reg(c, 3) = 0;
    return;
  }
  uint32_t eq = (uint32_t)reg(c, 3), item = (uint32_t)reg(c, 4);
  bool button = ((uint32_t)reg(c, 5) & 0xFF) != 0;
  int32_t index = -1;
  if (!eq || behaviour_item_type(b, item, &index) != 13 || index < 0 || index == 62) return next(c, b);
  uint32_t p = gc::entity_of(b, gc::rd(b, eq + 104));
  if (!p || !gc::is_player(b, p) || !gc::local(b, p) || behaviour_item_unable(c, b, p)) return next(c, b);
  uint8_t ans;
  {
    bh::GameScope scope(c, b);
    ans = bh::ev_item_use(p, bh::owner_of_number(gc::number(b, p)), 13, index, button);
  }
  if (ans == bh::CAST_NATIVE) return next(c, b);
  if (ans == bh::CAST_HANDLED) behaviour_item_consume(c, b, p, item, index, button);
  reg(c, 3) = ans == bh::CAST_HANDLED ? 1 : 0;   // (its callers don't read it)
}
// 82460F40 (before): pickup for message 260 on the owner's machine
static void behaviour_item_message(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3), msg = (uint32_t)reg(c, 4);
  if (!p || !msg || (gc::rd(b, msg + 4) & 0x7FFFFFFF) != 260 || !gc::is_player(b, p)) return next(c, b);
  uint64_t none[1] = {0}, first = 0;
  if (!hub::call(c, b, 0x8245CCE8, none, 0, &first) || gc::rd(b, p + 4) != (uint32_t)first ||
      behaviour_item_unable(c, b, p))
    return next(c, b);
  uint32_t item = gc::rd(b, msg + 20);
  int32_t index = -1;
  int type = behaviour_item_type(b, item, &index);
  if (!type || index < 0) return next(c, b);
  uint32_t src = gc::entity_of(b, gc::rd(b, msg + 8));
  uint8_t ans;
  {
    bh::GameScope scope(c, b);
    ans = bh::ev_pickup(p, bh::owner_of_number(gc::number(b, p)), type, index, gc::getf(b, gc::F::player_centre_x, p), gc::getf(b, gc::F::player_centre_y, p),
                        src);
  }
  if (ans == bh::CAST_NATIVE) return next(c, b);
  bool instant = hubcore::rd8(b, msg + 24) != 0;
  if (ans == bh::CAST_REFUSE || type == 1 || (type == 13 && index == 22 && !instant)) return;   // (r3: not used)
  DWORD tid = GetCurrentThreadId();
  std::atomic<DWORD>* mine = nullptr;
  for (auto& x : g_bh_nogive) {
    DWORD v = 0;
    if (!mine && x.compare_exchange_strong(v, tid)) mine = &x;
  }
  if (!mine) return;   // (no free entry: skipping the whole message is the safe side of "handled")
  g_bh_nogive_n.fetch_add(1);
  next(c, b);
  mine->store(0);
  g_bh_nogive_n.fetch_sub(1);
}
// 82459050 the inventory add (before): skipped inside a handled pickup
static void behaviour_inventory_add(const hub::Next& next, void* c, uint8_t* b) {
  if (behaviour_nogive_here()) {
    reg(c, 3) = 0;
    return;
  }
  next(c, b);
}
static bool behaviour_items_when() { return bh::g_wants_items.load(); }

// draw_body: the owner draw 824476B8 draws the player's body with one call of 823D31C8 (from 0x82447ABC; r3 = the body
// sprite *(player +0x2C), as Nathan's port), which calls the sprite frame draw 823D2648 once (r3 the sprite, r4 the frame; the
// palette row is the sprite's byte +0x55). frame= writes r4, palette= the byte around the call, hide = 823D2648 not
// called (r3 = 0): the clip clock and the frame counters still run in 823D31C8, and the weapons and effects (the
// attached children, the character's extra layer) draw after it. Frames are checked against the body resource's own
// frame count, as the game's frame lookup 823D1660 checks them (body_override_frame_counts_re.md, reserve 11,
// 2026-12-01); palettes may be any row 0-255 (a player's .col bank has 256 rows).
// Installed only when a mod registered draw_body at load (823D2648 is the game's hottest function). Not covered: the
// body drawn by 825AE580 (when player +2964 is set).
struct BehaviourBody {
  std::atomic<DWORD> tid;
  uint32_t sprite, player;
};
static BehaviourBody g_bh_body_scope[16];
// The body resource's frames as 823D1660 reads them (r3 the sprite): resource = sprite +0x0C, its frames section
// +0x38 (u16 count first: the .opd's 4th section, gamecore.h opd_frames), the entry table +0x44 (u32 per frame), an
// entry's part count at +41 (odd: byte reads; 0 = an empty frame, which the game never draws). 0 = no resource yet.
static uint32_t behaviour_body_frames(uint8_t* b, uint32_t res) {
  if (!res || !hubcore::block_ok(b, res, 0x48)) return 0;
  uint32_t sec = gc::rd(b, res + 0x38);
  return sec && hubcore::block_ok(b, sec, 4) ? hubcore::rd16(b, sec) : 0;   // (block_ok takes 4 or more)
}
static bool behaviour_body_frame_drawn(uint8_t* b, uint32_t res, uint32_t f) {
  uint32_t tab = gc::rd(b, res + 0x44), e = tab && hubcore::block_ok(b, tab + 4 * f, 4) ? gc::rd(b, tab + 4 * f) : 0;
  return e && hubcore::block_ok(b, e + 40, 4) && (hubcore::rd8(b, e + 41) << 8 | hubcore::rd8(b, e + 42)) != 0;
}
static bool behaviour_draw_when() { return bh::ev_draw_body_wanted() || bh::g_wants_fill.load(); }   // (v0.72 fills)
// A body_override value the draw could not use (a frame past that body's count or an empty one, a palette outside 0-255):
// logged the first time and then at each power of two of the count, per kind (no per-frame lines)
static void behaviour_body_refused(const char* what, int32_t v, uint32_t limit) {
  static volatile LONG counts[2];
  LONG n = InterlockedIncrement(&counts[what[0] == 'f' ? 0 : 1]);
  if (n & (n - 1)) return;
  if (what[0] == 'f' && !limit)
    logf("behaviour: body_override frame %d not used: the body has no frames loaded yet (%ld time(s))", (int)v, (long)n);
  else if (what[0] == 'f')
    logf("behaviour: body_override frame %d not used: this body has frames 0-%d (an empty frame is never drawn) "
         "(%ld time(s))", (int)v, (int)limit - 1, (long)n);
  else
    logf("behaviour: body_override palette %d not used: rows are 0-255 (%ld time(s))", (int)v, (long)n);
}
// A body_override palette_of frame drawn with the body's own palette (that resource not loaded yet): logged once
static void behaviour_body_unloaded(int32_t frame) {
  static volatile LONG once;
  if (!InterlockedExchange(&once, 1))
    logf("behaviour: body_override frame %d drawn with the body's own palette: its palette_of resource is not loaded "
         "yet (logged once)", (int)frame);
}
// The owner draw's: draw_body, or the mods' sprites (checked here, at boot, once the redirects are installed)
static bool behaviour_owner_draw_when() {
  behaviour_art_init();
  return bh::ev_draw_body_wanted() || g_bh_art_on.load() || bh::g_wants_body_art.load();
}
// 824476B8 the owner draw (r3 = the player): the mods' queued draws for this player (bh_draw_api.h; before_body ones
// before the game's drawing, the rest after it), and around it the draw_body scope {this thread, its body sprite
// *(player +0x2C)}
static void behaviour_owner_draw(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3);
  bool player = p && gc::is_player(b, p);
  bool art = g_bh_art_on.load(std::memory_order_relaxed) || bh::g_wants_body_art.load(std::memory_order_relaxed);
  if (player && ovl::g_list_have.load(std::memory_order_relaxed)) {   // (the overlay layer's world draws: this camera)
    ovl::Cam oc;
    if (behaviour_overlay_cam(b, &oc)) ovl::cam_capture(oc);
  }
  int index = player && art ? bh::owner_of_number(gc::number(b, p)) : -1;
  if (index >= 0) behaviour_art_pass(c, b, p, index, 0);
  uint32_t sprite = player && bh::ev_wants(bh::EV_DRAW_BODY) ? gc::rd(b, p + 0x2C) : 0;
  if (!sprite) {
    next(c, b);
    if (index >= 0) behaviour_art_pass(c, b, p, index, 1);
    return;
  }
  DWORD tid = GetCurrentThreadId();
  BehaviourBody* mine = nullptr;
  for (auto& x : g_bh_body_scope) {
    DWORD v = 0;
    if (!mine && x.tid.compare_exchange_strong(v, tid)) mine = &x;
  }
  if (mine) mine->sprite = sprite, mine->player = p;
  next(c, b);
  if (mine) mine->sprite = 0, mine->tid.store(0);
  if (index >= 0) behaviour_art_pass(c, b, p, index, 1);
}
static void behaviour_frame_draw(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t sprite = (uint32_t)reg(c, 3);
  BehaviourBody* sc = nullptr;
  if (sprite) {
    DWORD tid = GetCurrentThreadId();
    for (auto& x : g_bh_body_scope)
      if (x.tid.load(std::memory_order_relaxed) == tid && x.sprite == sprite) sc = &x;
  }
  if (!sc) {
    uint32_t rgb = 0;   // (v0.72: a filled enemy's sprite)
    if (sprite && behaviour_fill_of(sprite, &rgb)) return behaviour_fill_draw(next, c, b, sprite, rgb);
    return next(c, b);
  }
  sc->sprite = 0;   // (once per body draw)
  uint32_t res = gc::rd(b, sprite + 12);
  int32_t frame = (int32_t)(uint32_t)reg(c, 4), pal = hubcore::rd8(b, sprite + 0x55);
  int32_t nf = frame, np = pal;
  bool hide = false;
  uint32_t pal_of = 0, tint = 0xFFFFFF;
  if (!bh::ev_draw_body(sc->player, &nf, &np, &hide, &pal_of, &tint)) return next(c, b);
  if (hide) {
    reg(c, 3) = 0;
    return;
  }
  // tint (equipment effects 2026-12-03): 823D2648 copies r8 (0xRRGGBBAA) to each vertex, as bh_art.h copy_draw sets it
  // for hod.draw's tint; the game's colour times the tint per channel, its alpha kept (every path below draws with it)
  if (tint != 0xFFFFFF) reg(c, 8) = bh::body_tint_apply((uint32_t)reg(c, 8), tint);
  // (frames: the body's own count (823D1660 masks the frame to 16 bits, checks it against the count and skips an
  //  empty entry: such a frame draws nothing, so a remap there would only hide the body). 0-0xFFFF first: 65536 + N
  //  would draw frame N. Palettes: every player's .col holds 256 rows (c_soma.col 16416 bytes = 0x20 + 256 x 16
  //  colours; Shanoa's and Alucard's too), so any row 0-255 is drawn (rows past a character's costumes may be black).
  //  Runner 7 / diagnosis 2026-12-01: the old "largest drawn" bound dropped every palette above the costume row.)
  bool mapped = true;
  if (nf != frame) {
    uint32_t frames = behaviour_body_frames(b, res);
    if (nf >= 0 && nf <= 0xFFFF && (uint32_t)nf < frames && behaviour_body_frame_drawn(b, res, (uint32_t)nf))
      reg(c, 4) = (uint32_t)nf;
    else behaviour_body_refused("frame", nf, frames), mapped = false;
  }
  // palette_of (a frame frame_map names: nathan.h E3's transformed body): the body's resource swapped for a copy with
  // that resource's palette table (behaviour_pal_of / _res, under g_bh_art_lk: their lookup sprite and slots are
  // shared) and its packet cache reset (+0xA0 the 432-byte packet the draw reuses while +0xA4 is 0; the palette comes
  // from +12 / +0x55 at every draw: 823D2648, reserve 25's review), as layer_sprite; the resource and row are put back
  // after the draw, +0xA0 / +0xA4 left at 0 / 1 (as nathan.h's E3, game-tested: the body then draws with fresh
  // packets). A mapped frame
  // the body can't draw: the game's whole draw. That resource not loaded yet: the mapped frame with the body's own
  // resource and the game's row (bh::body_pal_pick: the transform stays, its palette waits; nathan.h drew the game's
  // frame there).
  if (pal_of) {
    if (!mapped || !res) return next(c, b);
    uint32_t copy = 0;   // (lock timed out: no copy, as a palette not loaded yet: the mapped frame in the game's row)
    bool got = srwwait::srw_for(&g_bh_art_lk, false, g_bh_art_wait, "this frame's palette_of drawn with the body's own palette");
    if (got) {
      uint32_t blk = hub::block("behaviour-pal", kBhPalBlock, c, b), manager = gc::rd(b, gc::kResourceManager);
      std::fill(g_bh_art_res.begin(), g_bh_art_res.end(), 0u);
      BehaviourArtPass pp = {c, b, sprite, -1, g_bh_art_res.data(), 0, {}, {}};
      uint32_t pv = blk && manager ? behaviour_pal_of(pp, blk, pal_of) : 0;
      copy = pv ? behaviour_pal_res(b, blk, res, pv, manager) : 0;
      ReleaseSRWLockExclusive(&g_bh_art_lk);
    }
    bh::BodyPalPick pick = bh::body_pal_pick(nf, np, pal, copy != 0);
    if (!pick.use_copy) {
      if (got) behaviour_body_unloaded(nf);   // (a timeout is logged by srw_for, not as "not loaded yet")
      return next(c, b);   // (reg 4 already the mapped frame; the row is the game's own)
    }
    if (np < 0 || np > 255) behaviour_body_refused("palette", np, 256);
    gc::wr(b, sprite + 12, copy);
    hubcore::wr8(b, sprite + 0x55, (uint8_t)pick.row);
    gc::wr(b, sprite + 0xA0, 0);
    hubcore::wr8(b, sprite + 0xA4, 1);
    next(c, b);
    gc::wr(b, sprite + 12, res);
    hubcore::wr8(b, sprite + 0x55, (uint8_t)pal);
    return;
  }
  bool repal = np != pal && np >= 0 && np <= 255;
  if (np != pal && !repal) behaviour_body_refused("palette", np, 256);
  if (repal) hubcore::wr8(b, sprite + 0x55, (uint8_t)np);
  next(c, b);
  if (repal) hubcore::wr8(b, sprite + 0x55, (uint8_t)pal);
}

// str modifiers (bh_rules.h MS_STR): 82452658 the STR total (r3 = the player object; f1 out, which physical attacks use;
// glyphs.h's arma-custos adds to it inside this chain) gets the chain of every live str modifier of that player
// (value * scale + add, in chain order); only for a player the engine has seen this stage (its handle).
// The stat getters' shared tail (after the game's own total, f1): every live modifier of that stat for this player
// (r3 = the player object), in chain order; dev check, at most every 3 s per stat: the game's total and the one it
// gets back (the game test of 2026-11-29 read STR 5.00 -> 25.00 this way). Pure stat_curve functions run first, on
// the game's total (bh_events.h ev_stat_chain; WASM_LOADTIME_COMPILE.md §15)
static void behaviour_stat_after(uint8_t stat, void* c, uint8_t* b, uint32_t p, int32_t weapon = -1) {
  if (!p || !bh::ev_stats_live()) return;
  bh::Kind k = bh::K_NONE;
  uint64_t h = bh::obj_find(p, &k);
  double v = behaviour_f1(c), game = v;
  if (!h || k != bh::K_PLAYER || !std::isfinite(v) || !bh::ev_stat_chain(stat, h, &v, weapon)) return;
  behaviour_f1(c) = v;
  static std::atomic<uint64_t> s_last[bh::MS_LAST + 1];
  static const char* const kName[bh::MS_LAST + 1] = {"?", "MP gain", "STR", "INT", "DEF", "LCK", "ATK", "speed",
                                                                "jump", "attack speed", "MP regen", "air jumps",
                                                                "backdash", "kick", "can kick", "air backdash",
                                                                "ability", "gravity"};
  uint64_t now = GetTickCount64(), last = s_last[stat].load(std::memory_order_relaxed);
  if (now - last >= 3000 && s_last[stat].compare_exchange_strong(last, now))
    logf("behaviour: %s total of player %d: game %.2f, with modifiers %.2f", kName[stat],
         (int)gc::number(b, p), game, v);
}
static void behaviour_str_total(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3);
  next(c, b);
  behaviour_stat_after(bh::MS_STR, c, b, p);
}
// 824526D0 INT, 82451AA8 physical DEF, 822300F0 LCK (r3 = the player, f1 out, as STR's; LCK's vtable offsets +0x31C /
// +0x2D4 mirror STR's +0x30C / +0x2C4), 824519C8 a weapon's physical attack value (r3 player, r4 weapon; it already
// holds STR's share, so an atk modifier adds on top of a str one)
template <uint8_t S> static void behaviour_stat_total(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3);
  int32_t weapon = S == bh::MS_ATK ? (int32_t)(uint32_t)reg(c, 4) : -1;   // (ATK: the global weapon index it reads)
  next(c, b);
  if (S == bh::MS_LCK && p && bh::g_rules_live[bh::RT_MODIFIER].load(std::memory_order_relaxed) > 0 &&
      !gc::is_player(b, p)) {   // (dev check: r3 is expected to be a player object)
    static std::atomic<bool> s_told{false};
    if (!s_told.exchange(true)) logf("behaviour: the LCK getter's r3 %08X is not a player object", (unsigned)p);
    return;
  }
  behaviour_stat_after(S, c, b, p, weapon);
}
// 8245D9A0 (r3 character, r4 out): the status screen's summary, for this machine's player (8245CCE8) when the engine
// has seen it this stage and r3 is 0 (the live player's; each other r3 seen is logged once, to check in game): STR at out +0x1C gets the same chain, and each hand's ATK (+0x10/+0x14) what that STR change
// adds to it, (W/64 + 0.25) x the change, W recovered from the shown ATK and STR (as glyphs.h's arma-custos, Dana's).
// The chain runs on the shown STR (the summary's), so a scale differs slightly from the STR total's where the two
// values differ (to check in game). Each chain is ev_stat_chain's: the pure stat_curve functions, then the modifiers.
static void behaviour_status_modifiers(void* c, uint8_t* b, uint32_t character, uint32_t out) {
  if (out && bh::ev_stats_live()) {   // (dev log: which characters
    static std::atomic<uint32_t> s_seen[4];                                                //  the screen asks for)
    bool known = false;
    for (auto& x : s_seen) known = known || x.load() == character + 1;
    for (auto& x : s_seen) {
      uint32_t v = 0;
      if (known) break;
      if (x.compare_exchange_strong(v, character + 1)) {
        logf("behaviour: status summary asked for character %u", (unsigned)character);
        known = true;
      } else if (v == character + 1) {
        known = true;   // (another worker logged it meanwhile)
      }
    }
  }
  if (character != 0) return;   // (0: the live player's own summary; other values name a character, which this build
                                //  can't match to a player: glyphs.h's arma-custos also takes 6, its own character)
  if (!out || !bh::ev_stats_live() || !gok(b, out + 0x10, 0x14)) return;
  uint64_t none[1] = {0}, eh = 0;
  if (!hub::call(c, b, gc::kFnLocalPlayer, none, 0, &eh)) return;
  uint32_t p = gc::entity_of(b, (uint32_t)eh);
  bh::Kind k = bh::K_NONE;
  uint64_t h = p ? bh::obj_find(p, &k) : 0;
  if (!h || k != bh::K_PLAYER) return;
  float str = gc::rdf(b, out + 0x1C);
  double v = str;
  if (std::isfinite(str) && bh::ev_stat_chain(bh::MS_STR, h, &v)) {
    double d = v - str;
    if (std::isfinite(d) && d != 0) {
      gc::wrf(b, out + 0x1C, (float)v);
      for (int hand = 0; hand < 2; hand++) {
        uint32_t at = out + 0x10 + 4 * hand;
        float atk = gc::rdf(b, at);
        if (!(atk > 0) || !std::isfinite(atk)) continue;
        double weapon = (std::max)(0.0, (atk - 0.25 * str) / (1 + str / 64.0));
        double now = atk + (weapon / 64 + 0.25) * d;
        gc::wrf(b, at, (float)(std::max)(0.0, now));
      }
    }
  }
  // the other stats' chains on the shown values (Shield Rod's offsets: each hand's ATK +0x10/+0x14, DEF +0x18, INT
  // +0x20; LCK is +0x2C (the status page's last stat, the getter 823E4588) but no modifier chain is shown there yet)
  struct Shown {
    uint8_t stat;
    uint32_t at;
  };
  static const Shown kShown[] = {{bh::MS_ATK, 0x10}, {bh::MS_ATK, 0x14}, {bh::MS_DEF, 0x18}, {bh::MS_INT, 0x20}};
  for (const Shown& s : kShown) {
    float was = gc::rdf(b, out + s.at);
    double now = was;
    if (std::isfinite(was) && bh::ev_stat_chain(s.stat, h, &now) && std::isfinite(now) && now != was)
      gc::wrf(b, out + s.at, (float)now);
  }
}
// hod.menu_value (bh_menuitems.h, spec v0.38): the mod rows, last of all (after the modifiers above and the compiled
// features at orders 10-61, which run inside next()). The character as 8245D9A0 itself reads it: r3, or for r3 0 the
// live local player's (8245CCE8 -> the object; its component at +0x924 (2340); that component's vtable +576, the id
// 8245D9A0 then reads the save with). No local player: 8245D9A0 returned at once and the block was never written, so
// nothing is touched; no component: 8245D9A0 used id 0 (not a character), skipped too. 8245D9A0 is called only by menu
// code (the status pages, the equipment screens): nothing here reaches a stage, the save or the net.
static void behaviour_menu_values(void* c, uint8_t* b, uint32_t character, uint32_t out) {
  if (!out || !bh::g_mitems_n.load(std::memory_order_relaxed) || !gok(b, out, 0x60)) return;
  uint32_t ch = character;
  if (ch == 0) {
    uint64_t none[1] = {0}, eh = 0, id = 0;
    if (!hub::call(c, b, gc::kFnLocalPlayer, none, 0, &eh)) return;
    uint32_t p = gc::entity_of(b, (uint32_t)eh);
    uint32_t comp = p && gok(b, p + 0x924, 4) ? gc::get(b, gc::F::player_ctrl, p) : 0;
    uint32_t vt = comp && gok(b, comp, 4) ? gc::rd(b, comp) : 0;
    uint32_t fn = vt && gok(b, vt + 576, 4) ? gc::rd(b, vt + 576) : 0;
    uint64_t self[1] = {comp};
    if (!fn || !hub::call(c, b, fn, self, 1, &id)) return;
    ch = (uint32_t)id;
  }
  float w[bh::kMenuValueWords];
  for (int i = 0; i < bh::kMenuValueWords; i++) w[i] = gc::rdf(b, out + 4 * i);
  uint32_t touched = 0;
  if (!bh::menu_value_apply(ch, w, &touched)) return;
  for (int i = 0; i < bh::kMenuValueWords; i++)
    if (touched >> i & 1) gc::wrf(b, out + 4 * i, w[i]);
}
static void behaviour_status_summary(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t character = (uint32_t)reg(c, 3), out = (uint32_t)reg(c, 4);
  next(c, b);
  behaviour_status_modifiers(c, b, character, out);
  behaviour_menu_values(c, b, character, out);
}

// ---- Equipment abilities (bh_ability.h; docs/research/EQUIPMENT_ABILITIES.md; spec "Equipment abilities")
// A local player's granted abilities go into the game's own equipment sum: 8245ABE8 (r3 = the equipment object, player
// +0x9C8) sums the worn armour into a record on its stack and hands it to 8245AD10 (r3 the same object, +104 its
// player's handle; r4 the record), which applies the stats and copies the ability part (+96, 220 bytes) into the
// status object (8245B008 -> vt+332), where every reader finds it. behaviour_ability_sum adds each grant there first,
// by 8245E2B0's rule for that id; behaviour_ability_keep has the game sum again when the grants change. The chests and
// the heart pickups count worn rings themselves (823AAC68 / 823AAD18 / 82382AF8 / 82382BA0): behaviour_ability_count.
static const uint32_t kBhEquipSum = 0x8245ABE8, kBhDayNight = 0x8245ECE8;
struct BehaviourAbilityApplied {
  std::atomic<uint32_t> owner;
  std::atomic<uint32_t> gen;   // the stage generation it was noted in (another stage's counts as nothing applied)
  std::atomic<uint64_t> sig;   // the grants' signature the last sum used (0: none)
};
static BehaviourAbilityApplied g_bh_ability[8];
static std::atomic<bool> g_bh_ability_any{false};   // (a grant was ever summed: the sum hook then always looks)
static uint64_t behaviour_ability_applied(uint32_t owner) {
  uint32_t gen = bh::g_stage_gen.load();
  for (auto& x : g_bh_ability)
    if (x.owner.load() == owner) return x.gen.load() == gen ? x.sig.load() : 0;
  return 0;
}
static void behaviour_ability_note(uint32_t owner, uint64_t sig) {
  uint32_t gen = bh::g_stage_gen.load();
  for (auto& x : g_bh_ability)
    if (x.owner.load() == owner) return x.gen.store(gen), x.sig.store(sig);
  if (!sig) return;
  g_bh_ability_any.store(true);
  for (auto& x : g_bh_ability) {   // (a free slot, else one from another stage: its player object is gone)
    uint32_t v = x.owner.load();
    if ((!v || x.gen.load() != gen) && x.owner.compare_exchange_strong(v, owner)) return x.gen.store(gen), x.sig.store(sig);
  }
  BehaviourAbilityApplied& x = g_bh_ability[owner >> 4 & 7];   // (full: a slot is reused; at worst one extra sum later)
  x.owner.store(owner), x.gen.store(gen), x.sig.store(sig);
}
// The status object's special state (vt+168, the flag 8245ABE8 checks before summing: then no armour counts, and no
// grant either); true when it can't be asked
static bool behaviour_ability_special(void* c, uint8_t* b, uint32_t p) {
  uint32_t st = gc::get(b, gc::F::player_ctrl, p), vt = st && hubcore::block_ok(b, st, 4) ? gc::rd(b, st) : 0;
  if (!vt || !hubcore::block_ok(b, vt + 168, 4)) return true;
  uint64_t a[1] = {st}, r3 = 0;
  if (!hub::call(c, b, gc::rd(b, vt + 168), a, 1, &r3)) return true;
  return (r3 & 0xFF) != 0;
}
// The local player behind an equipment object, and its engine handle (0: none)
static uint64_t behaviour_ability_player(uint8_t* b, uint32_t eq, uint32_t* owner) {
  *owner = 0;
  if (!eq || !hubcore::block_ok(b, eq, 108)) return 0;
  uint32_t p = gc::entity_of(b, gc::rd(b, eq + 104));
  if (!p || !hubcore::block_ok(b, p, 0x9CC) || !gc::is_player(b, p) || !gc::local(b, p) || gc::rd(b, p + 0x9C8) != eq)
    return 0;
  *owner = p;
  bh::Kind k = bh::K_NONE;
  uint64_t h = bh::obj_find(p, &k);
  return h && k == bh::K_PLAYER ? h : 0;
}
static void behaviour_ability_sum(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t eq = (uint32_t)reg(c, 3), rec = (uint32_t)reg(c, 4), owner = 0;
  if (bh::g_rules_live[bh::RT_MODIFIER].load(std::memory_order_relaxed) <= 0 && !g_bh_ability_any.load())
    return next(c, b);   // (no modifier, nothing ever granted: the common case)
  uint64_t h = behaviour_ability_player(b, eq, &owner);
  if (!owner) return next(c, b);
  double v[bh::kAbilities] = {};
  uint64_t mask = h ? bh::ev_ability_grants(h, v) : 0;
  uint64_t sig = bh::ability_signature(v, mask);
  if (mask && rec && hubcore::block_ok(b, rec, 96 + bh::kAbilityRecord) && !behaviour_ability_special(c, b, owner)) {
    int told = 0;
    for (int id = 1; id < bh::kAbilities; id++) {
      if (!(mask >> id & 1)) continue;
      bh::AbilitySlot s = bh::ability_slot(id);
      if (s.rule == bh::AR_DAYNIGHT) {   // (8245E2B0's call for a worn stone: r3/r4 the hours, r6 1, r7 the record)
        double dv = 0;
        uint64_t a[5] = {id == 24 ? 6u : 18u, id == 24 ? 18u : 6u, 0, 1, rec};
        if (bh::ability_daynight_value(v[id], &dv)) hub::call(c, b, kBhDayNight, a, 5, nullptr, &dv);
        told++;
        continue;
      }
      uint32_t at = rec + 96 + s.at;
      float out = 0, cur = gc::rdf(b, at);
      if (bh::ability_apply(s, v[id], cur, &out)) gc::wrf(b, at, out), told++;
    }
    static std::atomic<uint64_t> s_last{0};
    uint64_t now = GetTickCount64(), last = s_last.load();
    if (told && now - last >= 3000 && s_last.compare_exchange_strong(last, now))
      logf("behaviour: equipment abilities: %d granted to player %d (object %08X) in the equipment sum", told,
           (int)gc::number(b, owner), (unsigned)owner);
  }
  behaviour_ability_note(owner, sig);
  next(c, b);
}
// After a local player's update: the grants changed since the last sum (made, changed, withdrawn, expired, or dropped
// with the stage): the game sums the equipment again, as after an equip change
static void behaviour_ability_keep(void* c, uint8_t* b, uint32_t owner) {
  if (!owner || !hubcore::block_ok(b, owner, 0x9CC) || !gc::is_player(b, owner) || !gc::local(b, owner)) return;
  bool live = bh::g_rules_live[bh::RT_MODIFIER].load(std::memory_order_relaxed) > 0;
  uint64_t applied = behaviour_ability_applied(owner), sig = 0;
  if (!live && !applied) return;
  if (live) {
    bh::Kind k = bh::K_NONE;
    uint64_t h = bh::obj_find(owner, &k);
    double v[bh::kAbilities] = {};
    if (h && k == bh::K_PLAYER) sig = bh::ability_signature(v, bh::ev_ability_grants(h, v));
  }
  if (sig == applied) return;
  uint32_t eq = gc::rd(b, owner + 0x9C8);
  uint64_t a[1] = {eq};
  if (!eq || !hub::call(c, b, kBhEquipSum, a, 1)) return;
  behaviour_net_resend_mark(b, owner);   // (online: the others see the grant now, not next stage)
  if (behaviour_ability_applied(owner) != sig) behaviour_ability_note(owner, sig);   // (no sum hook: once, not every frame)
}
// The worn-ring counters (r3 the player; the count out in r3): 823AAC68 Thief Rings and 823AAD18 Soul Eater Rings for
// a chest's loot weights (the game holds them at 2), 82382AF8 Heart Brooches and 82382BA0 Gold Rings for a heart
// pickup (no cap): a grant of that ability adds its count
template <int Id, int Cap> static void behaviour_ability_count(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3);
  next(c, b);
  if (!p || bh::g_rules_live[bh::RT_MODIFIER].load(std::memory_order_relaxed) <= 0) return;
  bh::Kind k = bh::K_NONE;
  uint64_t h = bh::obj_find(p, &k);
  double v = 0;
  if (h && k == bh::K_PLAYER && bh::ev_modifiers(bh::MS_ABILITY, h, Id, &v))
    reg(c, 3) = bh::ability_count_answer((uint32_t)reg(c, 3), v, Cap);
}

// menu: the menu footer 823E4AB0 is drawn once per frame by each menu screen; its return address names the screen
// (the equipment screen 823EA0C8's; the others by their caller until a game run labels them). Character Select:
// 82412880 (its draw): the second argument is the character under the cursor (behaviour_select_character); nil on the
// other screens. "select-confirm": the select voice 823DC320's (behaviour_select_voice). Every menu emit opens a game
// scope, so hod.sound works there (without a stage: positionless, behaviour_game_sound).
// hod.menu_footer (bh_menuitems.h): the footer 823E4AB0 (item r3, left / right value u32* r4 / r5, show left / right
// u8* r6 / r7; it answers the layout in r3): after it, the mod's row as the game's layout 1 ("LV. n" left, "MP n"
// right; a hidden side's show byte 0), as nathan.h's E8
static void behaviour_footer_row(void* c, uint8_t* b, uint32_t item, uint32_t left, uint32_t right, uint32_t show_l,
                                 uint32_t show_r) {
  int32_t lv = -1, mp = -1;
  if (!bh::menu_item_get(bh::MI_FOOTER, item, &lv, &mp)) return;
  if (!hubcore::block_ok(b, left, 4) || !hubcore::block_ok(b, right, 4) || !hubcore::block_ok(b, show_l & ~3u, 4) ||
      !hubcore::block_ok(b, show_r & ~3u, 4))
    return;
  gc::wr(b, left, lv < 0 ? 0 : (uint32_t)lv);
  hubcore::wr8(b, show_l, lv >= 0);
  gc::wr(b, right, mp < 0 ? 0 : (uint32_t)mp);
  hubcore::wr8(b, show_r, mp >= 0);
  reg(c, 3) = 1;
}
// The equipment screen's character (menu event, v0.37): the game context's byte +0xFC1 (GameData+4033, the current
// character's id: set at Character Select, read by the equipment list 823EAC40); -1 (nil) without a game object or
// outside 1-63. Plain reads, no call.
static int32_t behaviour_equip_character(uint8_t* b) {
  uint32_t game = gc::game_object(b);
  if (!game || !hubcore::block_ok(b, game + 0xFC0, 4)) return -1;   // (block_ok needs 4 bytes or more)
  uint32_t id = hubcore::rd8(b, game + 0xFC1);
  return id >= 1 && id < 64 ? (int32_t)id : -1;
}
static void behaviour_menu_footer(const hub::Next& next, void* c, uint8_t* b) {
  if (bh::ev_has(bh::EV_MENU)) {
    uint32_t ret = (uint32_t)lr_of(c);
    int s = ret == 0x823EA31C ? bh::MS_EQUIP : ret == 0x823E6560 ? bh::MS_823E6340 : ret == 0x823F42B0 ? bh::MS_823F4090
          : ret == 0x824347FC ? bh::MS_82434480 : ret == 0x8243A924 ? bh::MS_8243A600 : -1;
    if (s >= 0) {
      bh::GameScope scope(c, b);   // (its handlers may play sounds: hod.sound)
      bh::ev_menu((uint8_t)s, s == bh::MS_EQUIP ? behaviour_equip_character(b) : -1);
    }
  }
  uint32_t item = (uint32_t)reg(c, 3), left = (uint32_t)reg(c, 4), right = (uint32_t)reg(c, 5),
           show_l = (uint32_t)reg(c, 6), show_r = (uint32_t)reg(c, 7);
  next(c, b);
  behaviour_footer_row(c, b, item, left, right, show_l, show_r);
}
// hod.solid_box's "bottom" cells (bh_solid.h, GT-1a D3 2026-12-05): the cell read 823C31D8 (stage r3, x r4, y r5 ->
// r3 code). A body standing on a bottom half has its lowest rows inside that cell, and the player's walk check
// (82455AD0 at 82455F74 -> 82455FB8) stops on any plain cell with 0x01 and 0x02 in those rows, whatever its half bits:
// so on the stock 0x33 a player can stand but not take a step (found in game: stuck until the cells went). Like
// Extended collision's stand-in for a bottom quarter (COLLISION_SHAPES.md §5 3, game-tested), a script's 0x33 answers
// 0x00 in its rows 0-7 to every caller except the four probes 823C2468 / 823C2720 / 823C29C8 / 823C2D80 (lr in
// [823C2468, 823C3150)), which keep the real byte: the floor probe still lands bodies on row 8, the walls still stop
// at rows 9-15 and the head still bumps, but the walk, ground and step checks see air above the surface. Only the
// overlay's 0x33 (only bh_solid.h writes 0x33 there; a level's own 0x33 in the grid stays stock), only while script
// cells exist (one relaxed load otherwise). r3 only: r4 / r5 stay as the game's function leaves them.
// The walk check itself (lr 82455F74) gets the air only while the body stands on that cell: its sample rows run from
// the body's top to Ybot (r28 at the call, the row above the feet) 16 px apart, and on a bottom half the feet are on
// row 8, so Ybot is row 7 of the same cell. A body passing the cell's side with a mid-body sample in rows 0-7 keeps
// the stock block (the wall probes free rows 0-8 of a bottom half, so that block is all that stops it: review round 2).
static void behaviour_cell_read(const hub::Next& next, void* c, uint8_t* b) {
  if (!bh::g_solid_n.load(std::memory_order_relaxed)) return next(c, b);
  const uint32_t stage = (uint32_t)reg(c, 3), lr = (uint32_t)lr_of(c);
  const uint64_t x = reg(c, 4), y = reg(c, 5), ybot = reg(c, 28);   // (r28: the walk check's Ybot, non-volatile)
  next(c, b);
  if ((reg(c, 3) & 0xFF) != 0x33 || ((uint32_t)y & 15) >= 8 || (lr >= 0x823C2468 && lr < 0x823C3150) || stage < 0x10000)
    return;
  const int32_t cy = collshapes::cell_div(y);
  if (lr == 0x82455F74 && (collshapes::cell_div(ybot) != cy || ((uint32_t)ybot & 15) != 7)) return;
  const uint32_t hdr = collshapes::L32(b, stage + 16), lay = collshapes::L32(b, stage + 24);
  if (hdr < 0x10000 || lay < 0x10000) return;
  const int32_t cx = collshapes::cell_div(x);
  const uint32_t w = collshapes::L16(b, hdr + 4), h = collshapes::L16(b, hdr + 6);
  if (cx < 0 || cy < 0 || (uint32_t)cx >= w || (uint32_t)cy >= h) return;
  if (collshapes::L8(b, lay + (uint32_t)cy * w + (uint32_t)cx) == 0x33) reg(c, 3) = 0;
}
// hod.item_text (bh_menuitems.h): the item description 823C90C0 (item r3 -> text id r3, -1 none): the mod's text id
static void behaviour_item_text(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t item = (uint32_t)reg(c, 3);
  next(c, b);
  int32_t id = -1, unused = 0;
  if (bh::menu_item_get(bh::MI_TEXT, item, &id, &unused)) reg(c, 3) = (uint64_t)(uint32_t)id;
}
// hod.item_name (bh_menuitems.h, spec v0.33): the item name 823C8D50 (item r3 -> text id r3, -1 none; its 51 call
// sites hand the id to the text copy 823DC188, the text widgets 823DE440 or the pickup popup, or test it for -1:
// shown text only, never saved or sent): the mod's text id, or a name string's kNameTextBase | row
static void behaviour_item_name(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t item = (uint32_t)reg(c, 3);
  next(c, b);
  uint32_t id = 0;
  if (bh::menu_item_name(item, &id)) reg(c, 3) = (uint64_t)id;
}
// subweapon_cost (v0.35, SUBWEAPON_COST_PLAN): 823CA298 (item type r3, index r4 -> the u16 MP cost in r3) has four exe
// callers; only the throw's, in 82450C88 (return 0x82450ED8), is changed: there r26 is the player entity and r31 the
// item id (both callee-saved there and unchanged here, read BEFORE the call), and the same register feeds the MP check
// and the spend, so a new cost is both needed and paid. The menus (823E4AB0, 823ED1C8) and the player's construction
// (82445D78) go straight on. Local players only (the cost is the owner's own MP); nothing is written but r3.
static void behaviour_subweapon_cost(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t ret = (uint32_t)lr_of(c);
  uint32_t p = (uint32_t)reg(c, 26), item = (uint32_t)reg(c, 31);
  if (ret != 0x82450ED8) return next(c, b);
  DWORD err = GetLastError();
  next(c, b);
  if (item < 1 || item > 8331 || !p || !bh::ev_wants(bh::EV_SUBWEAPON_COST) || !hubcore::block_ok(b, p, 0x940) ||
      !gc::is_player(b, p) || !gc::local(b, p)) {
    SetLastError(err);
    return;
  }
  uint32_t cost = (uint32_t)reg(c, 3) & 0xFFFF;
  {
    bh::GameScope scope(c, b);   // (its handlers may ask the game for values)
    if (bh::ev_subweapon_cost(p, bh::owner_of_number(gc::number(b, p)), (int32_t)item, &cost))
      reg(c, 3) = (uint64_t)cost;
  }
  SetLastError(err);
}
// The text lookup 825B3890 (manager r3, buffer r4, size r5, category r6, table r7, index r8 -> r3 0 found, 1 too long,
// 2 no such string, 3 no such file; the buffer gets the NUL-terminated UTF-8 text, "" when not found): the one place
// every text read ends (823DC188 into the caller's buffer, 825B3598 into the manager's own, the widget 82481CD0). A
// name string's id (category 0x3FF, table 0x3F, index its row) is answered from the row into that buffer; every
// other id goes on to the game's own lookup.
static_assert(bh::kNameTextBase == (0x3FFu << 22 | 0x3Fu << 16), "behaviour_text_lookup's category / table test");
static void behaviour_text_lookup(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t row = (uint32_t)reg(c, 8) & 0xFFFF;
  if (((uint32_t)reg(c, 6) & 0x3FF) != (bh::kNameTextBase >> 22) || ((uint32_t)reg(c, 7) & 0xFF) != 0x3F ||
      row >= (uint32_t)bh::kMenuItemMax)
    return next(c, b);
  uint32_t buf = (uint32_t)reg(c, 4), size = (uint32_t)reg(c, 5);
  char text[bh::kItemNameBytes + 1];
  size_t n = bh::menu_name_text(row, text, size < sizeof text ? size : sizeof text);
  if (size >= 4 && hubcore::block_ok(b, buf, (uint32_t)(n + 1 < 4 ? 4 : n + 1)))
    for (size_t i = 0; i <= n; i++) hubcore::wr8(b, buf + (uint32_t)i, (uint8_t)text[i]);
  else
    hubcore::wr8(b, buf, 0);
  reg(c, 3) = n ? 0 : 2;
}
// Character Select's record list (the manager [0x8291D968] +4 / +8, records of 0x328 bytes; word 0 the character
// number, 1-15) and the select menu's cursor (menu +0x138), as nathan.h's E4 and the game's confirm (82411B40)
static int32_t behaviour_select_character(uint8_t* b, uint32_t menu) {
  uint32_t manager = gc::global(b, gc::G::char_table);
  if (!hubcore::block_ok(b, menu + 0x138, 4) || manager < 0x10000 || !hubcore::block_ok(b, manager + 4, 8)) return -1;
  uint32_t index = gc::rd(b, menu + 0x138), first = gc::rd(b, manager + 4), end = gc::rd(b, manager + 8);
  if (first < 0x10000 || end < first || index >= (end - first) / 0x328 || !hubcore::block_ok(b, first + index * 0x328, 4))
    return -1;
  uint32_t id = gc::rd(b, first + index * 0x328);
  return id < 64 ? (int32_t)id : -1;
}
// hod.menu_draw (bh_menudraw.h, spec v0.42): a screen's retained rows drawn by the proxy right after that screen's own
// draw, each a copy of the menu's own sprite instance (the template: its UI render list kept as it is, never raised or
// lowered) with the mod's resource, frame and options, by the game's sprite draw 823D2648 (bh_art.h copy_draw), as
// the menu itself draws (Character Select's 82412880 calls it on its instances with integer x / y). The sprites with a
// row on the screen are loaded with the game's resource preload, as the stage pass loads them (behaviour_art_keep),
// the lookup made on the template instead of a body. [unchecked: game check G3] whether the resource manager
// [0x8291D920] and the registry [0x8291D9C4] are set on Character Select; when not, nothing is drawn, sprite_ready
// stays false and one line is logged. [unchecked: G1] the menu's pixel space (1920 x 1080, top left, y down).
// Character Select's template: the instance at menu +212 (82412880 draws it with frame 4 at (x, 639) on the cursor's
// portrait), drawn only while the menu's own draw runs (its byte +334 set, as 82412880's first test) [code]
static uint32_t behaviour_select_template(uint8_t* b, uint32_t menu) {
  if (menu < 0x10000 || !hubcore::block_ok(b, menu + 212, 4) || !hubcore::block_ok(b, menu + 332, 4) ||
      !hubcore::rd8(b, menu + 334))
    return 0;
  uint32_t t = gc::rd(b, menu + 212);
  return t >= 0x10000 && hubcore::block_ok(b, t, gc::kSpriteBytes) ? t : 0;
}
static const uint32_t kBhMenuTmpl = gc::kScrBytes, kBhMenuBlock = gc::kScrBytes + gc::kSpriteBytes;
static void behaviour_menu_draw(void* c, uint8_t* b, int screen, uint32_t tmpl) {
  // (the game thread's last copy, reused for a frame in which a mod holds the table: the menu draws run on the game
  //  thread only, one screen at a time)
  static bh::MenuDrawRow rows[bh::kMenuDrawMax];
  static int nrows, last_screen = -1;
  if (!bh::g_mdraw_n.load(std::memory_order_relaxed)) return (void)(nrows = 0);
  int n = bh::menu_draw_snapshot(screen, rows, bh::kMenuDrawMax);
  if (n >= 0) nrows = n;
  else if (screen != last_screen) nrows = 0;   // (another screen's copy is never drawn here)
  last_screen = screen;
  if (!nrows || !tmpl || !g_bh_art_on.load(std::memory_order_relaxed)) return;
  uint32_t gen = bh::g_stage_gen.load(std::memory_order_relaxed);
  if (!srwwait::srw_for(&g_bh_art_lk, false, g_bh_art_wait, "this frame's menu_draw sprites not drawn")) return;
  uint32_t* res = g_bh_art_res.data();   // (here: 0 not wanted or not found; a row's sprite wanted: 1 until looked up)
  std::fill(g_bh_art_res.begin(), g_bh_art_res.end(), 0u);
  for (int i = 0; i < nrows; i++)
    if (rows[i].sprite >= 0 && rows[i].sprite < g_bh_nart) res[rows[i].sprite] = 1;
  uint32_t manager = gc::rd(b, gc::kResourceManager);
  if (!manager || !gc::rd(b, gc::kResourceRegistry)) {
    static volatile LONG told;
    if (!InterlockedExchange(&told, 1))
      logf("behaviour: menu_draw: no resource manager on this menu: its sprites are not loaded or drawn (logged once)");
  }
  for (int i = 0; i < g_bh_nart; i++) {   // (the sprites with a row here: loaded, found, told)
    gc::Art& a = g_bh_art[i];
    if (!res[i] || !a.on.load(std::memory_order_relaxed)) {
      res[i] = 0;
      continue;
    }
    gc::art_keep(a, c, b, tmpl, 0, gen);
    res[i] = gc::art_resource_found(a, c, b, tmpl, gen);
    bh::sprite_set_ready(i, res[i] != 0);
  }
  uint32_t scr = hub::block("behaviour-menu", kBhMenuBlock, c, b);
  for (int i = 0; scr && i < nrows; i++) {
    const bh::MenuDrawRow& r = rows[i];
    if (r.sprite < 0 || r.sprite >= g_bh_nart || !res[r.sprite] || r.frame >= g_bh_art[r.sprite].frames) continue;
    // (the template copied with its depth moved by the row's: copy_draw only raises a depth, a menu row may go below)
    uint32_t t = scr + kBhMenuTmpl;
    if (!hubcore::gcopy(b, t, tmpl, gc::kSpriteBytes)) break;
    float d = gc::rdf(b, t + 0x60) + r.depth;
    if (std::isfinite(d)) gc::wrf(b, t + 0x60, d);
    gc::copy_draw(c, b, scr, t, res[r.sprite], r.frame, r.x, r.y, r.scale_x, r.scale_y, r.opacity, r.blend == 1, r.angle,
                  r.flip != 0, r.tint, r.pivot_x, r.pivot_y, NAN, 0xFF, r.palette);
  }
  ReleaseSRWLockExclusive(&g_bh_art_lk);
}
// hod.menu_palette (bh_menupal.h): Character Select's preview sprite of the record under the cursor (menu +
// (index + 0x38) * 4, as nathan.h's E4) when its character is a host seat with rows, held while the select draw runs
// (its frame draws reach the palette lookup 823D7170 inside it [unchecked]), for behaviour_palette_lookup; matched
// by pointer, so it works whatever name hash the preview sprite carries
struct MenuPalPreview {
  std::atomic<uint32_t> sprite{0}, thread{0};
  std::atomic<int32_t> seat{-1};
};
static MenuPalPreview g_menupal_preview;
struct MenuPalPreviewScope {
  uint32_t sprite = 0, thread = 0;
  int32_t seat = -1;
  bool set = false;
  MenuPalPreviewScope(uint8_t* b, uint32_t menu) {
    if (!bh::menu_palette_on()) return;
    int32_t id = behaviour_select_character(b, menu);
    if (!bh::menu_palette_seat_set(id) || !hubcore::block_ok(b, menu + 0x138, 4)) return;
    uint32_t index = gc::rd(b, menu + 0x138), at = menu + (index + 0x38) * 4;
    if (index >= 32 || !hubcore::block_ok(b, at, 4)) return;
    sprite = g_menupal_preview.sprite.load(), thread = g_menupal_preview.thread.load(), seat = g_menupal_preview.seat.load();
    g_menupal_preview.seat.store(id), g_menupal_preview.thread.store(GetCurrentThreadId());
    g_menupal_preview.sprite.store(gc::rd(b, at));
    set = true;
  }
  ~MenuPalPreviewScope() {
    if (!set) return;
    g_menupal_preview.sprite.store(sprite), g_menupal_preview.seat.store(seat), g_menupal_preview.thread.store(thread);
  }
};
// Character Select's draw (r3 the menu), each frame: the mods' sound banks queued here too (a host character's
// select_voice bank must be loaded before its confirm; hod.sound in the menu event), then the menu event with the
// character under the cursor
static void behaviour_select_draw(const hub::Next& next, void* c, uint8_t* b) {
  behaviour_banks_keep(c, b);
  uint32_t menu = (uint32_t)reg(c, 3);
  if (bh::ev_has(bh::EV_MENU)) {
    bh::GameScope scope(c, b);
    bh::ev_menu(bh::MS_SELECT, behaviour_select_character(b, menu));
  }
  MenuPalPreviewScope menupal(b, (uint32_t)reg(c, 3));   // (hod.menu_palette's preview sprite while it draws)
  next(c, b);
  behaviour_menu_draw(c, b, bh::MS_SELECT, behaviour_select_template(b, menu));   // (hod.menu_draw, after the game's)
}
// hod.menu_draw part 2 (spec v0.51 "menu_draw part 2"): the five footer screens and the Martial Arts page. Each is
// a book page whose vtable (TU2 image: 821E83E8 equip, 821E839C, 821E84A8, 821E90F8, 821E9130, 821E8404 martial) holds
// [dtor, 823D9F48, 823D8B20, update +12, +16, +20, draw +24] [data]; the UI draw pass 82417CF8 calls +20 then +24 on
// each page slot (UI manager +800 + 8i) [code], between the frame's render-list clear (82222C08 -> 82472688, all 11
// lists) and its submit (82472C88) [code], so a packet queued after the page's draw is drawn this frame (one queued
// in the update, where the footer and martial hooks run, would be freed by the clear first). Each draw tests its page
// data's (page +156) shown byte, then draws its layout 823DA700 [code]; the rows follow the same test, after it.
// The template: the lobby UI object's sprite instance (*(*(0x8291D950)) +56: built by the sprite constructor 823D2280
// in 823FFFE0, which sets its render list +0x78 to 10, the UI list [code]; the object comes from 824802F8 and serves
// every lobby page through 82401300 [code]), read in the hook each frame, used only while its list is still 10.
static uint32_t behaviour_lobby_template(uint8_t* b) {
  uint32_t ui = gc::rd(b, 0x8291D950);
  uint32_t obj = ui >= 0x10000 && hubcore::block_ok(b, ui, 4) ? gc::rd(b, ui) : 0;
  uint32_t t = obj >= 0x10000 && hubcore::block_ok(b, obj + 56, 4) ? gc::rd(b, obj + 56) : 0;
  return t >= 0x10000 && hubcore::block_ok(b, t, gc::kSpriteBytes) && gc::rd(b, t + 0x78) == 10 ? t : 0;
}
// The page data's shown byte each draw tests first [code: 823E7F18 +437, 823E56C8 +197, 823F3478 +205, 82432640 +429,
// 824384D0 +429, 823EC780 +189]; 0: not a part 2 screen
static uint32_t behaviour_page_gate(int screen) {
  switch (screen) {
    case bh::MS_EQUIP: return 437;
    case bh::MS_823E6340: return 197;
    case bh::MS_823F4090: return 205;
    case bh::MS_82434480: return 429;
    case bh::MS_8243A600: return 429;
    case bh::MS_MARTIAL: return 189;
  }
  return 0;
}
static void behaviour_page_menu_draw(void* c, uint8_t* b, uint32_t page, int screen) {
  uint32_t gate = behaviour_page_gate(screen), tmpl = 0;
  if (gate && bh::g_mdraw_n.load(std::memory_order_relaxed) && page >= 0x10000 && hubcore::block_ok(b, page + 156, 4)) {
    uint32_t data = gc::rd(b, page + 156);
    if (data >= 0x10000 && hubcore::block_ok(b, data + (gate & ~3u), 4) && hubcore::rd8(b, data + gate))
      tmpl = behaviour_lobby_template(b);
  }
  behaviour_menu_draw(c, b, screen, tmpl);
}
// The page draws (r3 the page; vtable entry 6): the game's draw, then the screen's rows
template <uint8_t S> static void behaviour_page_draw(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t page = (uint32_t)reg(c, 3);
  next(c, b);
  behaviour_page_menu_draw(c, b, page, S);
}
// hod.menu_palette (bh_menupal.h): the palette lookup 823D7170 (sprite r3, float* r4 -> r3 the palette texture, 0
// none; *r4 = float(float(row) * f[0x821BDD38]) * f[0x821DF924], row the byte sprite+0x55: the V coordinate of the
// row in the 256-row palette texture), called by every sprite draw (the packet builder 823D1938 and others). After the
// game's lookup, while no stage runs: a host seat's body sprite (name hash +8) or the captured Character Select
// preview, in a costume with a row, gets that row's V instead. Nothing written to the sprite; r3 0 (no palette) kept.
static void behaviour_palette_lookup(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t sprite = (uint32_t)reg(c, 3), out = (uint32_t)reg(c, 4);
  next(c, b);
  if (!bh::menu_palette_live() || !sprite || !(uint32_t)reg(c, 3) || !hubcore::block_ok(b, sprite + 8, 0x50) ||
      !hubcore::block_ok(b, out, 4))
    return;
  int32_t preview = g_menupal_preview.sprite.load() == sprite &&
                    g_menupal_preview.thread.load() == GetCurrentThreadId() ? g_menupal_preview.seat.load() : -1;
  int row = 0;
  if (!bh::menu_palette_answer(gc::rd(b, sprite + 8), preview, hubcore::rd8(b, sprite + 0x55), &row)) return;
  float v = (float)row * gc::rdf(b, 0x821BDD38);   // (the game's two fmuls, each rounded to single)
  v = v * gc::rdf(b, 0x821DF924);
  gc::wrf(b, out, v);
}
static bool behaviour_menupal_when() { return bh::g_wants_menupal.load(); }
// The game's select voice 823DC320 (r3 the confirmed character's number; both its callers: Character Select's confirm
// 82411BA8 and 823F12C4): the game's own voice (characters 1-9; nothing for the others), then a host seat's
// select_voice cue played the way the game plays its own, by name with 82591818(name, 0) (bh_character.h
// char_select_voice_cue; its bank queued on Character Select by behaviour_select_draw), then the menu event
// "select-confirm" with that number. Characters other than a host seat with a select_voice keep the game's own voice.
static void behaviour_select_voice(const hub::Next& next, void* c, uint8_t* b) {
  int32_t id = (int32_t)(uint32_t)reg(c, 3);
  next(c, b);
  char cue[64];
  // (the language: hod.voice_language's for the seat's cue tag "C<seat>" (the host template's cues VX_C<seat>_...),
  //  else the game's own table index, word [0x8291CB84] 0 English / 1 Japanese, as 823DC320 reads it)
  char seat[8];
  int sn = snprintf(seat, sizeof seat, "C%d", id), lang = sn > 0 && sn < (int)sizeof seat ? bh::voice_lang_of(seat, (size_t)sn) : -1;
  if (lang < 0) lang = (int)gc::rd(b, 0x8291CB84);
  if (id >= bh::kFirstHostSeat && bh::char_select_voice_cue(id, lang, cue)) {
    behaviour_banks_keep(c, b);
    uint32_t s = behaviour_sound_block(c, b);
    int slot = -1;
    for (int i = 0; i < 16 && s && slot < 0; i++)
      if (!InterlockedCompareExchange(&g_bh_cue_slot[i], 1, 0)) slot = i;
    if (slot >= 0) {
      uint32_t at = s + 64u * (uint32_t)slot;
      memcpy(b + at, cue, strlen(cue) + 1);
      uint64_t args[2] = {at, 0}, r3 = 0;
      bool ok = hub::call(c, b, kBhFnPlayByName, args, 2, &r3);
      InterlockedExchange(&g_bh_cue_slot[slot], 0);
      static volatile LONG told;
      if (InterlockedIncrement(&told) <= 8)
        logf("behaviour: select voice of character %d: %s %s", id, cue,
             !ok ? "(call refused)" : (int32_t)r3 == -1 ? "not played (no cue slot free)" : "played (nothing plays if its bank isn't loaded yet)");
    }
  }
  if (bh::ev_has(bh::EV_MENU) && id >= 0 && id < 64) {
    bh::GameScope scope(c, b);
    bh::ev_menu(bh::MS_SELECT_CONFIRM, id);
  }
}
// A host character's menu_column {as_character = base} (spec v0.50 "menu_column"; bh_character.h char_menu_as).
// The equipment screens' icon columns (823E6958, 823EA810, 823ED418, 823F46A8, 823F47C8; screen r3) loop over the
// display slots and draw slot 3 (Enchanted) only while one byte of their screen is set (+216, +456, +224); that byte is
// the only character-dependent read of a column [code]: each screen sets it at its open to "the current character is
// Soma" (823EC468: GameData+0xFC1 == 1 -> +216). Two screens' draws (823E5950, 823ECAE0) show the slot-3 name widget
// on the same byte (cardicon.h). While the current character (GameData+0xFC1) is a host seat whose entry names
// menu_column, the byte is (base == 1) for the call only, then put back: base 1 (Soma) draws the Enchanted slot with
// its native icon and name, any other base leaves it out (as every base but Soma). A menu_icons row (cardicon.h, order
// 50, inside this one) still sets the byte for its character. Base characters and seats without the key: native.
static void behaviour_menu_column(const hub::Next& next, void* c, uint8_t* b, uint32_t flag) {
  uint32_t screen = (uint32_t)reg(c, 3);
  if (!bh::g_menucol_any.load(std::memory_order_relaxed) || !screen || !hubcore::block_ok(b, screen + flag, 4))
    return next(c, b);
  int32_t id = behaviour_equip_character(b);
  int base = id >= bh::kFirstHostSeat && id < bh::kFirstHostSeat + bh::kMaxHostChars ? bh::char_menu_as(id) : 0;
  if (!base) return next(c, b);
  uint8_t old = hubcore::rd8(b, screen + flag);
  hubcore::wr8(b, screen + flag, base == 1);
  next(c, b);
  hubcore::wr8(b, screen + flag, old);
}
static void behaviour_menu_column_216(const hub::Next& n, void* c, uint8_t* b) { behaviour_menu_column(n, c, b, 216); }
static void behaviour_menu_column_456(const hub::Next& n, void* c, uint8_t* b) { behaviour_menu_column(n, c, b, 456); }
static void behaviour_menu_column_224(const hub::Next& n, void* c, uint8_t* b) { behaviour_menu_column(n, c, b, 224); }
// The voice language by name (hod.voice_language, bh_sound.h; the voice-language mod, 2026-12-05). The game has one
// switch, the word [0x8291CB84] (0 English, 1 Japanese, set from the profile at the Character Select confirm 82411E2C,
// the title 8247B908 and boot 822217F8); it is read where a voice is chosen: the bank queue by path 825912B8 (a path
// whose file name begins "VX_" / "VXJ_" becomes the switch's twin), the bank queue by id 825910F0 (a voice bank of the
// id table 0x828F5190, rows {id, group, xsb index, xwb index}, group 2: ids 10-29 in pairs, even English, odd
// Japanese), the play by name with the switch's prefix 825919B0 (its "VX_" <-> "VXJ_" swap, then 82591818), the
// select voice 823DC320 (its id pairs), the player's bank 824537B8 (into its module's bank path, which 825912B8 then
// swaps) and the online profile 82477D00 / 82478148. Here, only for voices whose name's tag has a language set:
//   - 825912B8 and 825910F0 run with the switch set to that language for the call only (one call at a time under
//     g_vl_lk; a nested call on the same thread sets it again), so the game queues that twin itself;
//   - 82591818 (every play by name: 825919B0's, the select voice's 82591790, the proxy's own) plays the name with its
//     "VX_" / "VXJ_" prefix swapped to that language, as 825919B0 does by the switch. 82591818 only claims a cue slot
//     and queues the play (825CE970 / 825CEA80: a handle even for a cue no bank has), so a twin that isn't there is
//     silent, as with the game's own setting; with no scratch slot free the name as asked plays.
// The table bank's name: its xsb index k names "<k>" of the loader's table at 0x82105BE0 + k * 0x80 (8258FED8:
// "VX_SOMA.xsb"). Other readers of the switch are left alone (824537B8's module path is swapped by 825912B8 anyway;
// 82477D00 may copy a set language into the online profile while a call runs: one call's length).
static SRWLOCK g_vl_lk = SRWLOCK_INIT;
static volatile DWORD g_vl_owner;
// (held across the game's bank queue: the outer wait is bounded, srwwait.h; on a timeout the bank is queued without the
//  switch, in whatever language the switch says then: never skipped, a missing bank would be silence)
static srwwait::Wait g_vl_wait = {"voice language", srwwait::kDrawMs, 0};
static volatile LONG g_vl_slot[16];
static const uint32_t kVlSwitch = 0x8291CB84, kVlIdTable = 0x828F5190, kVlXsbNames = 0x82105BE0;
// The language set for the voice name at guest address `at` (-1 none); pre: its prefix length (3 "VX_", 4 "VXJ_");
// path: `at` is a path (its file name is looked at), else a cue name (anything not beginning "VX" is skipped at once)
static int vl_lang_at(uint8_t* b, uint32_t at, int* pre, bool path, char* name = nullptr) {
  if (!bh::g_vlang_on.load(std::memory_order_relaxed) || !at) return -1;
  if (!path && (hubcore::rd8(b, at) != 'V' || hubcore::rd8(b, at + 1) != 'X')) return -1;
  char s[0x80];
  int n = 0;
  for (; n < (int)sizeof s - 1; n++) {
    uint8_t ch = hubcore::rd8(b, at + (uint32_t)n);
    if (!ch) break;
    s[n] = (char)ch;
  }
  if (n == (int)sizeof s - 1) return -1;   // (too long: not a voice name)
  s[n] = 0;
  const char* f = s;   // (a path: its file name)
  for (const char* q = s; *q; q++)
    if (*q == '\\' || *q == '/' || *q == ':') f = q + 1;
  size_t tn = 0;
  if (!bh::voice_name_tag(f, pre, &tn)) return -1;
  if (name) memcpy(name, s, (size_t)n + 1);
  return bh::voice_lang_of(f + *pre, tn);
}
// Runs next with the switch set to lang (0 / 1) for this call (name: the bank's, for the log's first 16)
static void vl_with_switch(const hub::Next& next, void* c, uint8_t* b, int lang, const char* name) {
  static volatile LONG told;
  if (InterlockedIncrement(&told) <= 16) logf("voice language: bank %s queued in %s", name, lang ? "Japanese" : "English");
  DWORD me = GetCurrentThreadId();
  bool outer = g_vl_owner != me;
  if (outer) {
    if (!srwwait::srw_for(&g_vl_lk, false, g_vl_wait, "a bank queued without the language switch")) return next(c, b);
    g_vl_owner = me;
  }
  uint32_t old = hubcore::rd(b, kVlSwitch);
  hubcore::wr(b, kVlSwitch, (uint32_t)lang);
  next(c, b);
  hubcore::wr(b, kVlSwitch, old);
  if (outer) {
    g_vl_owner = 0;
    ReleaseSRWLockExclusive(&g_vl_lk);
  }
}
// 825912B8(path): the bank queue by path
static void behaviour_vl_bank_path(const hub::Next& next, void* c, uint8_t* b) {
  int pre = 0;
  char name[0x80];
  int lang = vl_lang_at(b, (uint32_t)reg(c, 3), &pre, true, name);
  if (lang < 0) return next(c, b);
  vl_with_switch(next, c, b, lang, name);
}
// 825910F0(id): the bank queue by id (0: the stage's banks unloaded); a voice row's English twin (id & ~1) names it
static void behaviour_vl_bank_id(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t id = (uint32_t)reg(c, 3);
  int lang = -1;
  char name[0x80];
  if (id && bh::g_vlang_on.load(std::memory_order_relaxed)) {
    for (uint32_t i = 0; i < 64; i++) {
      uint32_t row = kVlIdTable + 16 * i;
      if (hubcore::rd(b, row) != (id & ~1u)) continue;
      int32_t k = (int32_t)hubcore::rd(b, row + 8);
      int pre = 0;
      if (hubcore::rd(b, row + 4) == 2 && k >= 0 && k < 64)
        lang = vl_lang_at(b, kVlXsbNames + 0x80u * (uint32_t)k, &pre, true, name);
      break;
    }
  }
  if (lang < 0) return next(c, b);
  vl_with_switch(next, c, b, lang, name);
}
// 82591818(name, r4): the play by name -> a cue handle (-1 only with no cue slot free; it doesn't look the cue up)
static void behaviour_vl_play(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t at = (uint32_t)reg(c, 3);
  int pre = 0;
  char name[0x80];
  int lang = vl_lang_at(b, at, &pre, false, name);
  if (lang < 0 || (pre == 4) == (lang == 1)) return next(c, b);   // (none set, or already that language)
  uint32_t s = hub::block("voice-language", 16 * 0x80, c, b);
  int slot = -1;
  for (int i = 0; i < 16 && s && s != hub::kRefused && slot < 0; i++)
    if (!InterlockedCompareExchange(&g_vl_slot[i], 1, 0)) slot = i;
  if (slot < 0) return next(c, b);
  uint32_t to = s + 0x80u * (uint32_t)slot;
  char swapped[0x80];
  int m = snprintf(swapped, sizeof swapped, "%s%s", lang == 1 ? "VXJ" : "VX", name + pre - 1);   // (from its '_')
  if (m <= 0 || m >= (int)sizeof swapped) {
    InterlockedExchange(&g_vl_slot[slot], 0);
    return next(c, b);
  }
  memcpy(b + to, swapped, (size_t)m + 1);
  reg(c, 3) = to;
  next(c, b);   // (82591818 copies the name into its cue slot: the scratch slot is free again after it)
  InterlockedExchange(&g_vl_slot[slot], 0);
  static volatile LONG told;
  if (InterlockedIncrement(&told) <= 16) logf("voice language: cue %s played as %s", name, swapped);
}
// DSS G7: the Martial Arts page's update 823ED2E0 (r3 the page; it sets its rows' widgets, then returns): the `menu`
// event (screen "martial"), then the mods' retained rows (bh_menutext.h, hod.menu_text("martial.<art>")): each of its
// rows k < min(page+0xB8, 5) whose item word page+0xC4+4k is 0x8AD + art (0-63) gets that text on its two text widgets
// through their own set-text (label, text, 1): vtable entry 2 of the label *(*(page + 4 * *(table + 4k)) + 0x10), tables
// 821D34B4 / 821D356C, as nathan.h's E9 (the exe's own table covers the 11 base arts). "{attack}": the attack button's
// glyph by the save's byte 0 (game 82223348 + 0x1018; 2 without a save), as the compiled row.
static const uint32_t kBhMartialWidgets[2] = {0x821D34B4u, 0x821D356Cu};
static const uint8_t kBhButtonGlyph[9] = {0x41, 0x42, 0x58, 0x59, 0x5F, 0x60, 0x5D, 0x5E, 0x3C};
static const uint32_t kBhMartialItem0 = 0x8AD, kBhFnGameCtx = 0x82223348;
static void behaviour_martial_rows(void* c, uint8_t* b, uint32_t page) {
  if (!page || !hubcore::block_ok(b, page + 0xB8, 0x20)) return;
  uint32_t count = gc::rd(b, page + 0xB8), s = 0;
  int glyph = -1;
  for (uint32_t k = 0; k < count && k < 5; k++) {
    uint32_t item = gc::rd(b, page + 0xC4 + 4 * k);
    if (item < kBhMartialItem0 || item >= kBhMartialItem0 + (uint32_t)bh::kMartialArts) continue;
    char text[bh::kMenuTextBytes + 1];   // ("{attack}" comes as 1: the glyph read only for a row that has it)
    if (!bh::menu_martial_text((int)(item - kBhMartialItem0), 1, text)) continue;
    for (int i = 0; text[i]; i++) {
      if (text[i] != 1) continue;
      if (glyph < 0) {
        uint64_t a[1] = {0}, g = 0;
        uint32_t save = hub::call(c, b, kBhFnGameCtx, a, 1, &g) && (uint32_t)g ? gc::save(b) : 0;
        uint8_t button = save && hubcore::block_ok(b, save, 4) ? (uint8_t)gc::get(b, gc::F::save_button_layout, save) : 2;
        glyph = button <= 8 ? kBhButtonGlyph[button] : ' ';
      }
      text[i] = (char)glyph;
    }
    if (!s && !(s = hub::block("behaviour-menu", 0x100, c, b))) return;
    uint32_t at = s + 0x20 * k;   // (a row of its own: the widget may keep the pointer)
    for (int i = 0; i <= bh::kMenuTextBytes; i++) {
      hubcore::wr8(b, at + i, (uint8_t)text[i]);
      if (!text[i]) break;
    }
    for (uint32_t table : kBhMartialWidgets) {
      uint32_t slot = page + gc::rd(b, table + 4 * k) * 4;
      uint32_t widget = hubcore::block_ok(b, slot, 4) ? gc::rd(b, slot) : 0;
      uint32_t holder = widget && hubcore::block_ok(b, widget + 0x10, 4) ? gc::rd(b, widget + 0x10) : 0;
      uint32_t label = holder && hubcore::block_ok(b, holder, 4) ? gc::rd(b, holder) : 0;
      uint32_t vt = label && hubcore::block_ok(b, label, 4) ? gc::rd(b, label) : 0;
      uint32_t fn = vt && hubcore::block_ok(b, vt + 8, 4) ? gc::rd(b, vt + 8) : 0;
      if (!fn) continue;
      uint64_t a[3] = {label, at, 1};
      hub::call(c, b, fn, a, 3);
    }
  }
}
static void behaviour_martial_page(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t page = (uint32_t)reg(c, 3);
  next(c, b);
  if (bh::ev_has(bh::EV_MENU)) {
    bh::GameScope scope(c, b);
    bh::ev_menu(bh::MS_MARTIAL, -1);
  }
  behaviour_martial_rows(c, b, page);
}
// hod.menu_footer on the Martial Arts page (Gabriel Belmont report, 2026-12-06). That page never calls the footer
// 823E4AB0 (its callers are the five footer screens only). Its cursor detail 823ED1C8 (r3 the page; run when the page
// is built and by the page's update 823EC8C8 when the cursor moves) sets the cursor art's description on the widget at
// page+0x58 and its cost line on page+0x5C: "%s %d" of text 0x100263 ("MP") and the art's cost (823CA298). An art
// with a footer row gets that line as the footer's layout 1 reads it, on one widget: "<text 0x100269> <lv>  <text
// 0x100263> <mp>" (the labels the footer screens use, the game's text lookup 823DC188 (buf, 0x100, id); a hidden side
// left out). The cursor art: page+0xC4 + 4 * cursor (page+0xB4), cursor below min(page+0xB8, 5). The update hook also
// fires the `menu` event for screen "martial" every frame before the page's own update, and after it writes the line
// again when the art's row changed since the last write (a handler's row shows the same frame, the cursor still);
// a row withdrawn: the page's own 823ED1C8 called again to put the game's line back.
static const uint32_t kBhFnMartialDetail = 0x823ED1C8, kBhFnTextGet = 0x823DC188, kBhTextLv = 0x100269,
                      kBhTextMp = 0x100263;
struct BhMartialCost {
  uint32_t page, item;   // the page and cursor art the line was last written for (0: none of ours shown)
  int32_t lv, mp;
};
static BhMartialCost g_bh_mcost;
static SRWLOCK g_bh_mcost_lk = SRWLOCK_INIT;
// (held across 823DC188 and the set-line call: every wait is bounded, srwwait.h; a timed-out frame shows the game's line.
//  g_bh_mcost_stale: a detail call timed out after 823ED1C8 wrote the game's line, so g_bh_mcost no longer says what is
//  shown: the next holder forgets it and writes ours again)
static srwwait::Wait g_bh_mcost_wait = {"behaviour-mcost", srwwait::kDrawMs, 0};
static volatile LONG g_bh_mcost_stale;
static uint32_t behaviour_martial_cursor_item(uint8_t* b, uint32_t page) {
  if (!page || !hubcore::block_ok(b, page + 0x58, 0x80)) return 0;
  uint32_t count = gc::rd(b, page + 0xB8), cur = gc::rd(b, page + 0xB4);
  return cur < count && cur < 5 ? gc::rd(b, page + 0xC4 + 4 * cur) : 0;
}
// the cost line widget's set-text (label, text, 1), as 823ED1C8's own (vtable entry 2 of *(*(widget + 0x10)))
static bool behaviour_martial_set_line(void* c, uint8_t* b, uint32_t page, uint32_t text) {
  uint32_t widget = gc::rd(b, page + 0x5C);
  uint32_t holder = widget && hubcore::block_ok(b, widget + 0x10, 4) ? gc::rd(b, widget + 0x10) : 0;
  uint32_t label = holder && hubcore::block_ok(b, holder, 4) ? gc::rd(b, holder) : 0;
  uint32_t vt = label && hubcore::block_ok(b, label, 4) ? gc::rd(b, label) : 0;
  uint32_t fn = vt && hubcore::block_ok(b, vt + 8, 4) ? gc::rd(b, vt + 8) : 0;
  if (!fn) return false;
  uint64_t a[3] = {label, text, 1};
  return hub::call(c, b, fn, a, 3);
}
// a game text into the guest buffer at (0x100 bytes; empty when the lookup fails); its bytes, at most 0xFF
static std::string behaviour_game_text(void* c, uint8_t* b, uint32_t at, uint32_t id) {
  hubcore::wr8(b, at, 0);
  uint64_t a[3] = {at, 0x100, id};
  hub::call(c, b, kBhFnTextGet, a, 3);
  std::string s;
  for (uint32_t i = 0; i < 0xFF; i++) {
    uint8_t ch = hubcore::rd8(b, at + i);
    if (!ch) break;
    s += (char)ch;
  }
  return s;
}
// write the cursor art's footer line on the page (g_bh_mcost_lk held). detail: 823ED1C8 has just written the game's
// line (always written then); else only when the art's row differs from the last write. True: the game's own line is
// owed back (the caller calls 823ED1C8 after releasing the lock: that call runs this file's hook on it again)
static bool behaviour_martial_cost(void* c, uint8_t* b, uint32_t page, bool detail) {
  uint32_t item = behaviour_martial_cursor_item(b, page);
  int32_t lv = -1, mp = -1;
  bool row = item && bh::menu_item_get(bh::MI_FOOTER, item, &lv, &mp) && (lv >= 0 || mp >= 0);
  BhMartialCost& last = g_bh_mcost;
  if (InterlockedExchange(&g_bh_mcost_stale, 0)) last = {};   // (the game's line is shown: a timed-out detail call)
  if (!row) {
    if (detail) {
      if (last.page == page) last = {};
    } else if (last.page == page && last.item) {   // (withdrawn, or the cursor art has none: the game's own line)
      last = {};
      return true;
    }
    return false;
  }
  if (!detail && last.page == page && last.item == item && last.lv == lv && last.mp == mp) return false;
  uint32_t s = hub::block("behaviour-mcost", 0x300, c, b);
  if (!s || s == hub::kRefused) return false;
  char line[0x100];
  int n = 0;
  if (lv >= 0) n = snprintf(line, sizeof line, "%s %d", behaviour_game_text(c, b, s, kBhTextLv).c_str(), (int)lv);
  if (mp >= 0 && n >= 0 && n < (int)sizeof line)
    n += snprintf(line + n, sizeof line - n, "%s%s %d", n ? "  " : "", behaviour_game_text(c, b, s + 0x100, kBhTextMp).c_str(),
                  (int)mp);
  if (n <= 0) return false;
  if (n >= (int)sizeof line) n = (int)sizeof line - 1;
  for (int i = 0; i < n; i++) hubcore::wr8(b, s + 0x200 + i, (uint8_t)line[i]);
  hubcore::wr8(b, s + 0x200 + n, 0);
  if (behaviour_martial_set_line(c, b, page, s + 0x200)) last = {page, item, lv, mp};
  return false;
}
static void behaviour_martial_detail(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t page = (uint32_t)reg(c, 3);
  next(c, b);
  if (!bh::g_mitems_n.load(std::memory_order_relaxed) && !g_bh_mcost.page) return;
  if (!srwwait::srw_for(&g_bh_mcost_lk, false, g_bh_mcost_wait, "the game's Martial Arts line shown this frame"))
    return (void)InterlockedExchange(&g_bh_mcost_stale, 1);
  behaviour_martial_cost(c, b, page, true);
  ReleaseSRWLockExclusive(&g_bh_mcost_lk);
}
static void behaviour_martial_update(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t page = (uint32_t)reg(c, 3);
  if (bh::ev_has(bh::EV_MENU)) {
    bh::GameScope scope(c, b);
    bh::ev_menu(bh::MS_MARTIAL, -1);
  }
  next(c, b);
  if (!bh::g_mitems_n.load(std::memory_order_relaxed) && !g_bh_mcost.page) return;
  if (!srwwait::srw_for(&g_bh_mcost_lk, false, g_bh_mcost_wait, "the Martial Arts line left as it is this frame")) return;
  bool restore = behaviour_martial_cost(c, b, page, false);
  ReleaseSRWLockExclusive(&g_bh_mcost_lk);
  if (restore) {
    uint64_t a[1] = {page};
    hub::call(c, b, kBhFnMartialDetail, a, 1);
  }
}
// The strikes' collider methods (hub thunks in each strike's vtable copy; shieldrod.h's thunk_prepare/attack)
static bool behaviour_strike_ours(uint8_t* b, uint32_t col) {
  return hubcore::block_ok(b, col, gc::kColliderBytes) && gc::rd(b, col + 0x190) == kBhStrikeTag &&
         gc::rd(b, col) == col + gc::kColliderTable;
}
static bool behaviour_strike_live(uint8_t* b, uint32_t col, float* life) {
  uint32_t owner = gc::entity_of(b, gc::rd(b, col + 0xA4));   // (its handle: +0x194 alone may be stale)
  if (!owner || owner != gc::rd(b, col + 0x194) || !gc::is_player(b, owner) || !gc::alive(b, owner))
    return false;
  return bh::strike_live(gc::rd(b, col + 0x184), owner, life);
}
// A target strike (G11): re-centred on the target's box and submitted, or false (it waits: no box of the target meets
// it, or the target is gone); the caller marks it submitted
static bool behaviour_strike_aim_submit(void* c, uint8_t* b, uint32_t col, uint32_t target) {
  float x = gc::rdf(b, col + 0x2C), y = gc::rdf(b, col + 0x30), ax, ay;
  int hw = (int)gc::rd(b, col + 0x1A8), hh = (int)gc::rd(b, col + 0x1AC);
  if (!behaviour_box_alive(b, target) ||
      !bhbox::aim(target, x, y, (float)hw, (float)hh, gc::rdf(b, col + 0x1B0), GetTickCount64(), &ax, &ay) ||
      !gc::in_stage(b, ax, ay))
    return false;
  gc::wrf(b, col + 0x2C, ax), gc::wrf(b, col + 0x30, ay);
  uint64_t args[2] = {col, col + 0x1A0};
  hub::call(c, b, gc::kFnColliderSubmit, args, 2);
  return true;
}
// +0x10 step of a target strike (r3 collider, f1 seconds; B-strike-submit-race, 2026-12-13): the game's own step
// (the collider class's +0x10, 82482128: its first call sets the collider up, every call resets the area id +0xAC),
// then the aim and the submit. The object manager runs every object's +0x10 one by one on scheduler channel +0x20
// (825BF680 -> 825BEF78), and the enemies' collision queries (823C5098, at the end of their +0x1C think) run later in
// the parallel channel +0x24 (825BD7D0; 825C2280 chains +0x20 before +0x24; SHOT_MODULE_CONTRACT.md §7 q1,
// ENEMY_AI.md). The prepare (+0x1C) runs in that same parallel channel, so a submit there was a race with each
// enemy's query: an enemy whose query ran first never saw the strike's one contact frame (fill_stone, GTC 12:
// ~35-45% landed per try). The game's own colliders submit in +0x10 too (vt+0x78 from 82482128), as here. The aim
// reads the box table of the enemies' last registrations (last frame's boxes, as the game's own shots use).
static void behaviour_strike_step(void* c, uint8_t* b) {
  uint32_t col = (uint32_t)reg(c, 3);
  uint32_t native = hubcore::block_ok(b, gc::kColliderVtable, 0x14) ? gc::rd(b, gc::kColliderVtable + 0x10) : 0;
  if (native) {
    double f1 = behaviour_f1(c);
    uint64_t a[1] = {col};
    hub::call(c, b, native, a, 1, nullptr, &f1);
  }
  if (!behaviour_strike_ours(b, col) || hubcore::rd8(b, col + 0x17) || (gc::rd(b, col + 0x18C) & 3)) return;
  uint32_t target = gc::rd(b, col + 0x19C);
  float life = .12f;
  if (!target || !behaviour_strike_live(b, col, &life) || gc::rdf(b, col + 0x188) > life) return;
  if (!gc::in_stage(b, gc::rdf(b, col + 0x2C), gc::rdf(b, col + 0x30))) return;
  if (behaviour_strike_aim_submit(c, b, col, target)) gc::wr(b, col + 0x18C, 1);
}
// +0x1C prepare (r3 collider, f1 seconds): age it (its life), submit if not yet
static void behaviour_strike_prepare(void* c, uint8_t* b) {
  uint32_t col = (uint32_t)reg(c, 3);
  if (!behaviour_strike_ours(b, col)) return;
  float life = .12f;
  if (!behaviour_strike_live(b, col, &life)) return hubcore::wr8(b, col + 0x17, 1);
  uint32_t status = gc::rd(b, col + 0x18C);
  if (status & 2) return hubcore::wr8(b, col + 0x17, 1);
  float dt = (float)behaviour_f1(c);
  if (!(dt > 0 && dt <= .1f)) dt = 1.0f / 60;
  float age = gc::rdf(b, col + 0x188) + dt;
  gc::wrf(b, col + 0x188, age);
  if (age > life || !gc::in_stage(b, gc::rdf(b, col + 0x2C), gc::rdf(b, col + 0x30)))
    return hubcore::wr8(b, col + 0x17, 1);
  if (status & 1) return;   // (submitted when made, or by its +0x10 step)
  if (uint32_t target = gc::rd(b, col + 0x19C)) {   // (G11: re-centred on the target's box, or wait)
    uint32_t step = hub::thunk("behaviour", "strike_step");
    if (step && gc::rd(b, col + gc::kColliderTable + 0x10) == step) return;   // (its +0x10 step submits: no race)
    if (!behaviour_strike_aim_submit(c, b, col, target)) return;
  } else {
    uint64_t args[2] = {col, col + 0x1A0};
    hub::call(c, b, gc::kFnColliderSubmit, args, 2);
  }
  gc::wr(b, col + 0x18C, 1);
}
// +0x24 attack (r3 collider): the game's resolve 823C4E00 once; an enemy hurt record met = strike_touched. In the
// game this marks nothing for a strike made at once (game-tested 2026-12-04): the collider's +0x10 step 82482128
// sets the registration id +0xAC back to -1 each frame, before this thunk, and a resolve made right after the
// submit met nothing either. strike_touched comes from behaviour_enemy_hp (an enemy's HP taken by its collider).
static void behaviour_strike_attack(void* c, uint8_t* b) {
  uint32_t col = (uint32_t)reg(c, 3);
  if (!behaviour_strike_ours(b, col)) return;
  if (!behaviour_strike_live(b, col, nullptr)) return hubcore::wr8(b, col + 0x17, 1);
  uint32_t status = gc::rd(b, col + 0x18C);
  if (!(status & 1) || (status & 2)) return;
  gc::wr(b, col + 0x18C, status | 2);
  uint32_t request = gc::rd(b, col + 0xAC);
  if (request == 0xFFFFFFFFu) return;
  uint32_t mask = 0x40000000u, flags = gc::rd(b, col + 0xB0);
  if (flags & 0x80000000u) {
    uint32_t game = gc::call1(c, b, gc::kFnGame, 0);
    mask = game && gc::rd(b, game + 0xFB8) == 2 ? 15 : 12;
  } else if (flags & 0x40000000u) {
    mask = 3;
  }
  if (!hubcore::gzero(b, col + 0x1C0, 16)) return;
  uint64_t a1[3] = {col + 0x1C0, request, mask}, r3 = 0;
  hub::call(c, b, gc::kFnResolve, a1, 3, &r3);
  if (!hubcore::gzero(b, col + 0x1D0, 16)) return;
  uint64_t a2[3] = {col + 0x1D0, request, 0x40000000u | 0x20u | 2u};
  r3 = 0;
  hub::call(c, b, gc::kFnResolve, a2, 3, &r3);
  uint32_t struck = gc::rd(b, col + 0x1D0), sf = struck ? gc::rd(b, struck + 4) : 0;
  if ((uint32_t)r3 && struck && (sf & 0x18) && !(sf & 2) && !(gc::rdf(b, col + 0x110) < 0))   // (a hurt record; G5:
    bh::strike_touch(gc::rd(b, col + 0x184));                                               //  never an ally strike)
}
// 823C4C40 shape registration (order 5, outermost of the behaviour rows): the weapon collision query's shape whose
// attack answer cancelled it (request 7a: armed by behaviour_attack on this thread) is not registered. Its caller
// returns right after (8246A0BC: the register's r3 is not read).
static void behaviour_attack_shape(const hub::Next& next, void* c, uint8_t* b) {
  if ((uint32_t)lr_of(c) == kBhRetQueryShape && behaviour_query_take(GetCurrentThreadId())) return;
  next(c, b);
}
// hod.hurtbox (bh_hurtbox.h, spec v0.48; plan HURTBOX_PLAN.md §1.1): box 0, a player's hurt box, is registered by the
// box builder 8244A450 (every player on this machine, remote copies too) at 8244ADF0 `bl 823C4C40` (returning to
// 8244ADF4), its rect shape on the caller's stack (`addi r3,r1,480` at 8244ADEC; kind 1, corners at +8..+20), flags
// 0x80000008 | +0xB38, r6 the player's own handle (+4). Spiked Mail's second record (8244AE68) reuses that shape, so it
// follows the box. The guest words are checked once (the game's TU2 image: 0x386101E0, 0x4BF79E51); anything else and
// the row never writes (the call gives nil).
static const uint32_t kBhHurtSiteAddi = 0x8244ADEC, kBhHurtSiteCall = 0x8244ADF0, kBhRetHurtShape = 0x8244ADF4;
static std::atomic<int> g_bh_hurt_site{0};   // (0 unchecked, 1 the known code, -1 not)
static bool behaviour_game_hurtbox_site(uint8_t* b) {
  int s = g_bh_hurt_site.load(std::memory_order_relaxed);
  if (s) return s > 0;
  bool ok = hubcore::block_ok(b, kBhHurtSiteAddi, 8) && gc::rd(b, kBhHurtSiteAddi) == 0x386101E0u &&
            gc::rd(b, kBhHurtSiteCall) == 0x4BF79E51u;
  g_bh_hurt_site.store(ok ? 1 : -1, std::memory_order_relaxed);
  if (!ok) logf("behaviour: hod.hurtbox: 8244ADEC/8244ADF0 are not the known hurt box registration: box 0 left alone");
  return ok;
}
// 823C4C40 shape registration (order 6, after attack_shape, before the capture rows 95 / 96 so the overlay and
// enemy_boxes see the modded box): box 0's corners rewritten from the player's live hurtbox. replace: the feet point
// (+0x8D4 / +0x8D8) plus the box; grow: the game's own rect plus the deltas; both mirrored in x while the player faces
// left (ctrl +0x250 == 1, gc::facing_left), the crouch box while its posture (ctrl +0x134, i.e. ctrl+308) is 1. Each
// axis keeps the game's corner order. No game call, no allocation; only the caller's 16 bytes of shape are written.
static void behaviour_hurtbox_shape(const hub::Next& next, void* c, uint8_t* b) {
  if (!bh::g_hurtbox_live.load(std::memory_order_relaxed) || (uint32_t)lr_of(c) != kBhRetHurtShape ||
      !behaviour_game_hurtbox_site(b))
    return next(c, b);
  uint32_t shape = (uint32_t)reg(c, 3), e = gc::entity_of(b, (uint32_t)reg(c, 6));
  bh::HurtboxPick pk;
  if (!e || !hubcore::guest_object(shape) || !hubcore::block_ok(b, shape, 24) || gc::rd(b, shape + 4) != 1 ||
      !hubcore::block_ok(b, e, 12) || !gc::is_player(b, e) || !hubcore::block_ok(b, gc::addr_of(b, gc::F::player_x, e), 8) ||
      !bh::hurtbox_for(e, &pk))
    return next(c, b);
  uint32_t ctrl = gc::player_of(b, e);
  bool left = gc::facing_left(b, e),
       crouched = ctrl && hubcore::block_ok(b, ctrl + 0x134, 4) && gc::rd(b, ctrl + 0x134) == 1;   // (ctrl+308)
  const float* d = crouched && pk.has_crouch ? pk.crouch : pk.box;
  float dl = left ? -d[2] : d[0], dr = left ? -d[0] : d[2];
  float ax = gc::rdf(b, shape + 8), ay = gc::rdf(b, shape + 12), bx = gc::rdf(b, shape + 16), by = gc::rdf(b, shape + 20);
  float l, t, r, bt;
  if (pk.mode == bh::HB_GROW) {
    l = (std::min)(ax, bx) + dl, r = (std::max)(ax, bx) + dr;
    t = (std::min)(ay, by) + d[1], bt = (std::max)(ay, by) + d[3];
  } else {
    float fx = gc::getf(b, gc::F::player_x, e), fy = gc::getf(b, gc::F::player_y, e);
    l = fx + dl, r = fx + dr, t = fy + d[1], bt = fy + d[3];
  }
  if (!(l < r) || !(t < bt) || !std::isfinite(l) || !std::isfinite(r) || !std::isfinite(t) || !std::isfinite(bt) ||
      !std::isfinite(ax) || !std::isfinite(ay) || !std::isfinite(bx) || !std::isfinite(by))
    return next(c, b);   // (an inverted grow, a feet point or game box not finite: the game's own box)
  gc::wrf(b, shape + 8, ax <= bx ? l : r), gc::wrf(b, shape + 16, ax <= bx ? r : l);
  gc::wrf(b, shape + 12, ay <= by ? t : bt), gc::wrf(b, shape + 20, ay <= by ? bt : t);
  next(c, b);
}
static bool behaviour_hurtbox_when() { return bh::g_wants_hurtbox.load(); }
// 823C4C40 shape registration, outside the collision lock (order 10): the held shield's guard rectangle
static void behaviour_guard_shape(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t shape = (uint32_t)reg(c, 3), flags = (uint32_t)reg(c, 4), source = (uint32_t)reg(c, 6), owner = (uint32_t)reg(c, 7);
  bool shield = (uint32_t)lr_of(c) == gc::kGuardShapeCaller && flags == 0x80000010u && source == owner &&
                hubcore::guest_object(shape) && gc::rd(b, shape) == gc::kGuardShapeVtable;
  float bd[4] = {};
  for (int i = 0; shield && i < 4; i++) bd[i] = gc::rdf(b, shape + 8 + i * 4);
  next(c, b);
  if (shield && (uint32_t)reg(c, 3) != 0xFFFFFFFFu) behaviour_guard_seen(b, owner, bd);
}
// 823C4C40 inside the collision lock (order 95): enemy shape centres from each shape's own getter (vtable +12), for
// nearest_enemy; and (Familiars G3/G11) every enemy hurt record's bounds into bh_boxes.h's table (records with flag 0x8,
// not 0x2: the compiled familiars.h filter; no game call, the bounds read from the shape)
static void behaviour_target_shape(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t shape = (uint32_t)reg(c, 3), flags = (uint32_t)reg(c, 4), source = (uint32_t)reg(c, 6), owner = (uint32_t)reg(c, 7);
  uint32_t caller = (uint32_t)lr_of(c);
  next(c, b);
  if ((uint32_t)reg(c, 3) == 0xFFFFFFFFu || !(flags & 0x1D) || (flags & 2)) return;
  uint32_t oe = gc::entity_of(b, owner), handle = oe && gc::is_enemy(b, oe) ? owner : source;
  uint32_t o = gc::entity_of(b, handle);
  if (!o || !gc::is_enemy(b, o) || (gc::get(b, gc::F::entity_kind, o) & 0x1A) || !hubcore::guest_object(shape)) return;
  if ((flags & 8) && bh::g_wants_boxes.load(std::memory_order_relaxed)) {
    float v[6];
    if (int kind = gc::shape_bounds(b, shape, v)) {
      bhbox::Bounds bd;
      bd.kind = kind, bd.x0 = v[0], bd.y0 = v[1], bd.x1 = v[2], bd.y1 = v[3], bd.cx = v[4], bd.cy = v[5];
      bhbox::record(handle, caller, flags, bd, GetTickCount64());
    }
  }
  if (!bh::g_wants_targets.load(std::memory_order_relaxed)) return;
  uint32_t vt = gc::rd(b, shape), getter = hubcore::guest_object(vt) ? gc::rd(b, vt + 12) : 0;
  uint32_t s = hub::block("behaviour-target", 16, c, b);
  if (getter < 0x82000000 || getter >= 0x90000000 || !s || s == hub::kRefused) return;
  gc::wrf(b, s, NAN), gc::wrf(b, s + 4, NAN);
  uint64_t args[2] = {s, shape};
  if (hub::call(c, b, getter, args, 2)) behaviour_target_seen(b, handle, gc::rdf(b, s), gc::rdf(b, s + 4));
}
// Mod save data (behaviour/bh_store.h, spec v0.22 D; design MOD_SAVE_DATA_DESIGN.md §8b.1/§8b.8): the save manager is
// the global 0x82931EB8 (+0x20 the last job's Win32 result, +0xE8 the cached XCONTENT_DATA of dchd_savedata, 0 when
// no save is known). Installed only when the start's stores.txt is good (Spec::when).
static constexpr uint32_t kSaveMgr = 0x82931EB8;
// 8259E7B8(mgr, op, arg): queues a save job (direct calls, the game thread); op 2 = write the save
static void behaviour_save_request(const hub::Next& next, void* c, uint8_t* b) {
  if ((uint32_t)reg(c, 4) == 2) bh::store_on_request();
  next(c, b);
}
// 8259CC08: op 2's run method (the job pool's worker): the game's write; the stores follow it
static void behaviour_save_write(const hub::Next& next, void* c, uint8_t* b) {
  bool fresh = ld32(b, kSaveMgr + 0xE8) == 0;   // (a write with no save known makes a new save, §8b.1)
  next(c, b);
  bh::store_on_written(ld32(b, kSaveMgr + 0x20) == 0, fresh);
}
// 8259CF98: op 3's run method (the worker): the game's load; the stores load after a good one
static void behaviour_save_load(const hub::Next& next, void* c, uint8_t* b) {
  next(c, b);
  if (ld32(b, kSaveMgr + 0x20) == 0) bh::store_on_loaded();
}
// 8247FE00: the title's constructor (it resets the save model): unwritten store changes go, not ready
static void behaviour_title_made(const hub::Next& next, void* c, uint8_t* b) {
  bh::store_on_title();
  next(c, b);
}
static bool behaviour_store_when() { return bh::store_wanted(); }
// (installed at boot only for mods that use them: their Lua names them, or their WASM imports them)
// hit_filter (WASM_LOADTIME_COMPILE.md §18): after the game's own 823C4EC8 (order 12, inside the request guard: the
// records were probed there), a hit the game found is taken away when the mode names an attacking side and some on
// mod's baked hit_filter answers 0 for (attacker class, target class, how) (bh_events.h hit_attacker_side, hit_class,
// hit_how, ev_pure_hit_keep). It never adds a hit. A table read; returns at once with no hit_filter loaded.
static int behaviour_hit_class(uint8_t* b, uint32_t handle) {
  if (!handle) return bh::hit_class(false, false, 0);
  const uint32_t o = gc::entity_of(b, handle);
  if (!hubcore::guest_object(o) || !hubcore::block_ok(b, o, 12)) return bh::hit_class(true, false, 0);
  return bh::hit_class(true, true, hubcore::rd(b, o + 8));
}
static void behaviour_hit_filter(const hub::Next& next, void* ctx, uint8_t* b) {
  const uint32_t q = (uint32_t)reg(ctx, 3), e = (uint32_t)reg(ctx, 4), mode = (uint32_t)reg(ctx, 5);
  next(ctx, b);
  if (!(uint32_t)reg(ctx, 3) || bh::g_pure_hit.load(std::memory_order_relaxed) <= 0) return;
  const int side = bh::hit_attacker_side(mode);
  if (side < 0) return;
  const uint32_t a = side ? e : q, t = side ? q : e;
  if (!hubcore::guest_object(a) || !hubcore::guest_object(t) || !hubcore::block_ok(b, a, 24) ||
      !hubcore::block_ok(b, t, 24))
    return;
  const int ac = behaviour_hit_class(b, hubcore::rd(b, a + 16)), tc = behaviour_hit_class(b, hubcore::rd(b, t + 16));
  if (!bh::ev_pure_hit_keep(ac, tc, bh::hit_how(hubcore::rd(b, a + 4)))) reg(ctx, 3) = 0;
}
static bool behaviour_hit_when() { return bh::g_pure_hit.load() > 0; }
// (hod.hurt_self: a mod names or imports it; the answer is kept, so GF_HURT_SELF knows the clamp is there)
static bool behaviour_self_hurt_when() {
  const bool on = bh::g_wants_self_hurt.load();
  bh::g_self_hp_on.store(on);
  return on;
}
static bool behaviour_strike_when() { return bh::g_wants_strikes.load(); }
static bool behaviour_request_when() { return behaviour_strike_when() || behaviour_hit_when(); }
static bool behaviour_guard_when() { return bh::g_wants_guard.load(); }
static bool behaviour_target_when() { return bh::g_wants_targets.load() || bh::g_wants_boxes.load(); }
static bool behaviour_lock_when() {
  return bh::g_wants_strikes.load() || bh::g_wants_targets.load() || bh::g_wants_boxes.load() ||
         bh::g_wants_colview.load();
}
#include "colview.h"   // (the debug view's capture rows and shape-mask bridge: hod.collision_boxes, hod.cell_mask)
#endif

// ---- One-way walls on the player's walk (implied feature "oneway-walls": the proxy names it when the kind file
// holds a one-way wall; ONE_WAY_COLLISION.md §6, the 2026-12-03 game check). A one-way wall's cells read as air
// (stand-in 0x00), and the walk/step check 82455AD0 (the player's: what stops a walking body; COLLISION_SHAPES.md
// §7.1) reads raw cells, so the wall probes alone let the player walk through. After the game's own answer, the same
// leading-edge column it samples is looked up in the stage's shapes. The game's column (sub_82455AD0, 82455C00..
// 82455D40): x = f1, step = f3, side = r6 low byte, v = [player +2340]'s vt+648 (its r3 low word == 1); with
// v == (side != 0): floor(x + ([+2440] + f3)), else floor(x + ([+2432] - f3)), in float; rows floor(f2 + [+2436]) by
// 16 to floor(f2 + [+2444]) (before a ground step's shift). (§6 took the direction from the edge's own move; that
// rule never fired, see below.)
// Re-run 2026-12-03 (walls never blocked) [code, 2026-12-04]: the player's horizontal move (sub_824571B0, 82457A48)
// walks 1 px at a time and asks this check with f1 = the next position and f3 = 0.0 (0x821030C4), so the column never
// differed from floor(x + edge) and the hook returned before looking. So now: the edge the game samples is the moving
// side (+2440 exactly when the body moves right: 82457A00..82457A48 picks r6 from the move's sign and the vt+648
// answer), and the columns from floor(x + edge) to the sampled one (one column with f3 = 0; the lookahead callers
// 824470B8 / 82456EF8 pass f3 > 0) are searched for an entry column: a body pixel of a wall that stops this
// direction whose neighbour behind it (left of it going right) is not one. The walk moves at most 1 px a step, so the
// edge meets the entry column before any other column of the wall; an edge past it (a body that came in from the open
// side and turns) is not stopped.
static void oneway_walk_check(const hub::Next& next, void* c, uint8_t* b) {
  using namespace collshapes;
  const uint32_t self = (uint32_t)reg(c, 3);
  const bool side = (reg(c, 6) & 0xFF) != 0;
  const float fx = (float)*(double*)((uint8_t*)c + HOD_CTX_F1), fy = (float)*(double*)((uint8_t*)c + HOD_CTX_F2),
              fs = (float)*(double*)((uint8_t*)c + HOD_CTX_F3);   // f1 x, f2 y, f3 step
  next(c, b);
  if ((uint32_t)reg(c, 3) == 1) return;   // (already blocked)
  const Table* t = g_table;
  const uint32_t stage = hubcore::rd(b, collshapes::kStageVar);
  if (!t || !stage || !self || !hubcore::guest_object(self) || !hubcore::block_ok(b, self, 2448)) return;
  const uint32_t ctrl = hubcore::rd(b, self + 2340), vt = ctrl ? hubcore::rd(b, ctrl) : 0,
                 m = vt && hubcore::block_ok(b, vt, 652) ? hubcore::rd(b, vt + 648) : 0;
  if (m < 0x82000000 || m >= 0x90000000) return;
  uint64_t a[1] = {ctrl}, v = 0;
  if (!hub::call(c, b, m, a, 1, &v)) return;   // (the game's own getter, as the walk check calls it; context kept)
  const bool right = ((uint32_t)v == 1) == side;   // (edge +2440 and + step: the body moves right; else +2432, - step)
  const float edge = hubcore::rdf(b, self + (right ? 2440 : 2432));
  const int64_t X = (int64_t)std::floor(fx + (right ? edge + fs : edge - fs)), X0 = (int64_t)std::floor(fx + edge);
  const int64_t y0 = (int64_t)std::floor(fy + hubcore::rdf(b, self + 2436)),
                y1 = (int64_t)std::floor(fy + hubcore::rdf(b, self + 2444));
  int64_t px = 0, py = 0;
  if (walk_wall_blocks(t, b, stage, X0, X, y0, y1, right, &px, &py)) {
    if (g_trace) g_trace(right ? "walk check (one-way wall, going right)" : "walk check (one-way wall, going left)",
                         right ? kWallRight : kWallLeft, (uint64_t)px, (uint64_t)py, 1, LR(c));
    reg(c, 3) = 1;
  }
}

// ---- Menace copies' player rects on an online host (lastrects.h; implied by the proxy for a start with base clones):
// his target pick's four calls of the rect test 822ABC00 run with the copy's rects; every other call as it is
#include "lastrects.h"
static void menace_rects(const hub::Next& next, void* c, uint8_t* b) { lastr::hook(next, c, b); }

// Wide and tall stages online (widemap.h; B-online-wide-map-x-wrap, ONLINE_SYNC_AND_DESYNC.md §1.7): feature
// "wide-maps", implied on every hub start (hodproxy.cpp hub_implied). Each hook first asks the stage's size
// (gc::stage_size) and leaves everything as it was unless an axis is longer than 6553.6 px.
#include "widemap.h"
namespace wmap {
constexpr uint32_t kPama = 0x50414D41u, kPash = 0x50415348u;   // ("PAMA" / "PASH": the records' first word)
constexpr uint32_t kHistDefault = 0x82931AC0;   // (82440B70's answer when it has no sample: this pair, unchanged)
static std::atomic<uint32_t> g_local{0}, g_member{0};   // this machine's player object and session member id
static widemap::TxState g_tx{};                         // (the local player's update only)
static double g_prev_x, g_prev_y;
// One log line for each kind of fix and player object (a new one each stage; the kits' expects), the first 32 of each
struct LogSet {
  std::atomic<uint32_t> seen[32];
};
static LogSet g_log_replay, g_log_hint, g_log_hist;
static void log_once(LogSet& set, uint32_t p, const char* what, double from, double to) {
  for (auto& k : set.seen) {
    uint32_t v = k.load(std::memory_order_relaxed);
    if (v == p) return;
    if (!v && k.compare_exchange_strong(v, p)) {
      logf("wide-maps: %s %.1f -> %.1f", what, from, to);
      return;
    }
    if (v == p) return;   // (another thread noted this same object first)
  }
}
static bool axes(uint8_t* b, int* kx, int* ky) {
  float w = 0, h = 0;
  if (!gc::stage_size(b, &w, &h)) return false;
  *kx = widemap::max_k(w), *ky = widemap::max_k(h);
  return *kx > 0 || *ky > 0;
}
// A wrapped pair at a (x) / a + 4 (y) to the period nearest (rx, ry); the result in (ox, oy)
static void fix_pair(uint8_t* b, uint32_t a, double rx, double ry, int kx, int ky, double* ox, double* oy) {
  double x = gc::rdf(b, a), y = gc::rdf(b, a + 4);
  double nx = widemap::unwrap(x, rx, kx), ny = widemap::unwrap(y, ry, ky);
  if (nx != x) gc::wrf(b, a, (float)nx);
  if (ny != y) gc::wrf(b, a + 4, (float)ny);
  *ox = nx, *oy = ny;
}
// 82440108 (the player record parser, net thread; r3 the sender's member id, r4 its remote copy): note the pair
static void parse(const hub::Next& next, void* c, uint8_t* b) {
  widemap::note((uint32_t)reg(c, 3) & 0xFFFF, (uint32_t)reg(c, 4));
  next(c, b);
}
// 824626F0 (a remote copy's record replay, game thread; r3 the copy, r4 the record) before the game
static void replay(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3), pk = (uint32_t)reg(c, 4);
  int kx = 0, ky = 0;
  if (p >= 0x10000 && pk >= 0x10000 && gc::get(b, gc::F::player_is_local, p) == 2 && axes(b, &kx, &ky) && hubcore::block_ok(b, pk, 64)) {
    widemap::Rx* r = widemap::rx_of(p);
    double rx = gc::rdf(b, p + 2260), ry = gc::rdf(b, p + 2264);
    if (r && r->hint == p) rx = r->hx, ry = r->hy;
    uint32_t magic = gc::rd(b, pk);
    double fx, fy;
    if (magic == kPama) {
      double wx = gc::rdf(b, pk + 4), wy = gc::rdf(b, pk + 8);
      fix_pair(b, pk + 4, rx, ry, kx, ky, &fx, &fy);
      if (fx != wx || fy != wy) log_once(g_log_replay, p, fx != wx ? "remote copy x" : "remote copy y", fx != wx ? wx : wy, fx != wx ? fx : fy);
      double mx, my;   // (+56/+60: the magnet Shanoa holds, ctrl+548/+552, within a grab's reach of the player;
      // the others send (-1,-1), which arrives as 6552.6 on both axes: left as it is)
      if (std::fabs(gc::rdf(b, pk + 56) - 6552.6) > 0.05 || std::fabs(gc::rdf(b, pk + 60) - 6552.6) > 0.05)
        fix_pair(b, pk + 56, fx, fy, kx, ky, &mx, &my);
      if (r) r->hint = 0;
    } else if (magic == kPash) {
      fix_pair(b, pk + 12, rx, ry, kx, ky, &fx, &fy);   // (the hint inside this packet counts from its records on)
    }
  }
  next(c, b);
}
// 8244CA98 (spawn event) on a remote copy: the sender's hint (kind 11 / sub 1, r9 0, r10 kHintTag, f1 x, r7/r8 y)
static void hint(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3);
  if ((reg(c, 5) & 0xFF) == 11 && (reg(c, 6) & 0xFF) == 1 && !(reg(c, 9) & 0xFFFF) &&
      (reg(c, 10) & 0xFFFF) == widemap::kHintTag && p >= 0x10000 && gc::get(b, gc::F::player_is_local, p) == 2) {
    double x = gc::f1(c), y = widemap::unpack_y((uint32_t)reg(c, 7), (uint32_t)reg(c, 8));
    if (widemap::Rx* r = widemap::rx_of(p); r && std::isfinite(x) && std::fabs(x) < 1e6)
      r->hx = x, r->hy = y, r->hint = p;
  }
  next(c, b);
}
// 8244FFF8 (a player's update) after the game: this machine's player notes itself, and in a net game on a wide stage
// sends a hint when widemap::want_send says so
static void send(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t p = (uint32_t)reg(c, 3);
  next(c, b);
  if (p < 0x10000 || !gc::local(b, p)) return;
  if (g_local.exchange(p) != p) g_tx = {}, g_prev_x = g_prev_y = 0;   // (a new stage's player: start over)
  int kx = 0, ky = 0;
  if (!axes(b, &kx, &ky)) return;
  uint64_t net = 0, me = 0;
  if (!hub::call(c, b, 0x8243F6D0, nullptr, 0, &net) || !(net & 0xFF)) return;   // (a net game: as esync's role)
  if (hub::call(c, b, 0x82441B00, nullptr, 0, &me)) g_member.store((uint32_t)me & 0xFF);   // (82440B70's own test: & 0xFF)
  double x = gc::rdf(b, p + 2260), y = gc::rdf(b, p + 2264);
  if (!std::isfinite(x) || !std::isfinite(y)) return;
  bool go = widemap::want_send(g_tx, x, y, g_prev_x, g_prev_y);
  g_prev_x = x, g_prev_y = y;
  g_tx.frames++;
  if (!go) return;
  uint32_t r7 = 0, r8 = 0;
  widemap::pack_y(y, &r7, &r8);
  uint64_t args[8] = {p, 0, 11, 1, r7, r8, 0, widemap::kHintTag};
  double f1 = x;
  if (hub::call(c, b, gc::kFnSpawnEvent, args, 8, nullptr, &f1)) {
    g_tx = {true, x, y, widemap::period_of(x), widemap::period_of(y), 0};
    log_once(g_log_hint, p, "hint sent, x", x, y);   // (the line's "->" value is y here)
  }
}
// 82440B70(out, member, time) (the enemy AI's position history, u16 samples) after the game: the answer to the period
// nearest that member's player now (this machine's live player, or the remote copy the parser named)
static void history(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t out = (uint32_t)reg(c, 3), member = (uint32_t)reg(c, 4) & 0xFFFF;
  next(c, b);
  int kx = 0, ky = 0;
  if (out < 0x10000 || !member || !axes(b, &kx, &ky)) return;
  if (gc::rd(b, out) == gc::rd(b, kHistDefault) && gc::rd(b, out + 4) == gc::rd(b, kHistDefault + 4)) return;
  uint32_t p = g_member.load() == member ? g_local.load() : widemap::player_of_member(member);
  if (p < 0x10000) return;
  double wx = gc::rdf(b, out), wy = gc::rdf(b, out + 4), fx, fy;
  fix_pair(b, out, gc::rdf(b, p + 2260), gc::rdf(b, p + 2264), kx, ky, &fx, &fy);
  if (fx != wx || fy != wy) log_once(g_log_hist, p, fx != wx ? "AI history x" : "AI history y", fx != wx ? wx : wy, fx != wx ? fx : fy);
}
// The host's boss and enemy commands (widemap::Site; the receivers of ONLINE_SYNC_AND_DESYNC.md §1.7's table, each
// unpacking the host's point on a guest): each hook snapshots the fields, runs the game, then unwraps what it wrote
using widemap::Site;
static const Site kSites[] = {
    // type 10, the exe bosses (the first one registered gets every type-10 message: 82613B68)
    {0x82260908, 3, widemap::kOwn, 0, {88}, 0, 0},                        // asyu: decoder, snaps its own +88/+92
    {0x82270958, 3, widemap::kOwn, 0, {62816, 62764}, 0, 0},              // brau: decoder (own position, AI point)
    {0x8229C698, 6, widemap::kOwn, 0, {65892}, 0, 0},                     // fafni (Gergoth): handler
    {0x822AAA68, 3, widemap::kOwn, 0, {62484}, 0, 0},                     // last (Menace): decoder (AI point)
    {0x822B8958, 6, widemap::kOwn, 0, {64624, 64636, 64800, 64924}, 0, 0},  // puppet: handler (by action)
    {0x822C5AC8, 6, widemap::kBlock, 64596, {24}, 0, 0},                  // death: handler -> [obj+64596]+24/+28
    // types 11-13, Dracula's forms
    {0x82279878, 6, widemap::kOwn, 0, {0xF434, 0xF43C, 0xF444, 0xF44C, 0xF454, 0xF45C}, 0, 0},  // 11: pillar targets
    {0x822804A0, 6, widemap::kOwn, 0, {0xF460, 88}, 0xF460, 0xF458},      // 12: kind 1 point (+ ease vector), kind 3 +88
    {0x8228CAC0, 6, widemap::kOwn, 0, {0xF784}, 0xF784, 0xF77C},          // 13: kind 1 (x only; y is its own)
    // type 15, enemy AI commands: the decoders the think calls for the mailbox the vt+0x80 receiver filled
    {0x82359910, 3, widemap::kOwn, 0, {0xF4F8, 0xF500}, 0, 0},            // succ: acts 1 and 2
    {0x8230EBE0, 3, widemap::kOwn, 0, {0xF434}, 0, 0},                    // final
    {0x823162D0, 3, widemap::kOwn, 0, {0xF454, 0xF43C}, 0, 0},            // frank: own point / target (nibble 7)
    {0x82302000, 3, widemap::kOwn, 0, {0xF4E8}, 0, 0},                    // dula00
    // type 16, a spawner's respawn point (vt+0x4C of the two spawner classes, from 8224B730)
    {0x82249C80, 3, widemap::kSpawner, 0, {12}, 0, 0},
    {0x822C7760, 3, widemap::kSpawner, 0, {12}, 0, 0},
};
constexpr int kNSites = (int)(sizeof(kSites) / sizeof(kSites[0]));
static LogSet g_log_cmd[kNSites];
// The fields' base (0: none) and the reference, at entry
// (block_ok probes at most 4096 bytes: each field is probed on its own)
static uint32_t site_base(uint8_t* b, const Site& s, uint32_t obj, void* c, double* rx, double* ry) {
  uint32_t base = 0;
  if (s.mode == widemap::kSpawner) {   // (the spawn box: +196 left, +200 top, +204 right, +208 bottom; the slots +240)
    uint32_t a5 = (uint32_t)reg(c, 5);
    if (!hubcore::block_ok(b, obj + 196, 48) || a5 < 0x10000 || !hubcore::block_ok(b, a5, 8)) return 0;
    uint32_t arr = gc::rd(b, obj + 240), idx = hubcore::rd8(b, a5 + 4);
    if (arr < 0x10000 || !hubcore::block_ok(b, arr + 4 * idx, 4)) return 0;
    base = gc::rd(b, arr + 4 * idx);
    *rx = (gc::rdf(b, obj + 196) + gc::rdf(b, obj + 204)) * 0.5, *ry = (gc::rdf(b, obj + 200) + gc::rdf(b, obj + 208)) * 0.5;
  } else {
    if (!hubcore::block_ok(b, obj + 88, 8)) return 0;
    *rx = gc::rdf(b, obj + 88), *ry = gc::rdf(b, obj + 92);
    if (s.mode == widemap::kOwn) base = obj;
    else if (hubcore::block_ok(b, obj + s.ind, 4)) base = gc::rd(b, obj + s.ind);
  }
  if (base < 0x10000) return 0;
  for (int k = 0; k < widemap::kSitePairs && s.pairs[k]; k++)
    if (!hubcore::block_ok(b, base + s.pairs[k], 8)) return 0;
  if (s.diff_to && !hubcore::block_ok(b, base + s.diff_to, 8)) return 0;
  return base;
}
static void site_hook(int i, const hub::Next& next, void* c, uint8_t* b) {
  const Site& s = kSites[i];
  uint32_t obj = (uint32_t)reg(c, s.self);
  int kx = 0, ky = 0;
  double rx = 0, ry = 0;
  uint32_t base = obj >= 0x10000 && axes(b, &kx, &ky) ? site_base(b, s, obj, c, &rx, &ry) : 0;
  if (!base || !std::isfinite(rx) || !std::isfinite(ry)) return next(c, b);
  uint32_t before[widemap::kSitePairs][2] = {};
  int n = 0;
  while (n < widemap::kSitePairs && s.pairs[n]) {
    before[n][0] = gc::rd(b, base + s.pairs[n]), before[n][1] = gc::rd(b, base + s.pairs[n] + 4);
    n++;
  }
  next(c, b);
  for (int k = 0; k < n; k++) {
    uint32_t a = base + s.pairs[k];
    for (int ax = 0; ax < 2; ax++) {
      double v;
      uint32_t after = gc::rd(b, a + 4 * ax);
      if (widemap::fix_written(before[k][ax], after, gc::rdf(b, a + 4 * ax), ax ? ry : rx, ax ? ky : kx, &v)) {
        log_once(g_log_cmd[i], obj, ax ? "command y" : "command x", gc::rdf(b, a + 4 * ax), v);
        gc::wrf(b, a + 4 * ax, (float)v);
        // (the "point - own position" the game stored from the wrong one: only the axis fixed here; DRA3 writes x only)
        if (s.diff_of == s.pairs[k] && s.diff_to)
          gc::wrf(b, base + s.diff_to + 4 * ax, (float)(v - gc::rdf(b, obj + (ax ? 92 : 88))));
      }
    }
  }
}
template <int I>
static void site(const hub::Next& next, void* c, uint8_t* b) {
  static_assert(I < kNSites);
  site_hook(I, next, c, b);
}
// The official DLC bosses' own unpacks (enemyclone.WIDE_POINTS, the clone engine's HODAI_WIDE_SPOT / HODAI_WIDE_MOVE in
// hodai_engine.cpp): their functions are in each module's own host library, hooked when the module loads (hub late
// hooks, kModSpecs below). r3 is the module object; the reference is its own +164/+168 before the call.
//   spot: r4 holds the point (x the high word, y the low one, float bits): unwrapped before the call;
//   move: the call writes the point to +at (x) / +at+4 (y): each axis it changed is unwrapped after it.
enum ModKind : uint8_t { kModSpot, kModMove };
struct ModSite {
  uint32_t guest;
  ModKind kind;
  uint32_t at;
};
static const ModSite kModSites[] = {
    {0x88393018, kModSpot, 0},      // fcdeath sickle shot request: r4 = spot; every machine (host and offline too)
    {0x883923E8, kModMove, 17768},  // fcdeath decide state: a guest's received hop
    {0x89192C68, kModMove, 17896},  // fudokugan wait state: a received move, and the host's own through 89193070
    {0x88A922B0, kModMove, 17728},  // fcbigbat decide (a guest's hop)
    {0x88B12088, kModMove, 17712},  // fcmedusa
    {0x88B922F0, kModMove, 17708},  // fcmummy
    {0x888933D0, kModMove, 17744},  // fcnomi
    {0x88A12350, kModMove, 17704},  // fcfranc
    {0x8BF11800, kModMove, 164},    // ryukotsu record consumer: his own +164/+168
};
constexpr int kNModSites = (int)(sizeof(kModSites) / sizeof(kModSites[0]));
static LogSet g_log_mod[kNModSites];
static void mod_site_hook(int i, const hub::Next& next, void* c, uint8_t* b) {
  const ModSite& s = kModSites[i];
  uint32_t obj = (uint32_t)reg(c, 3);
  int kx = 0, ky = 0;
  if (obj < 0x10000 || !hubcore::block_ok(b, obj + 164, 8) || !axes(b, &kx, &ky)) return next(c, b);
  const double rx = gc::rdf(b, obj + 164), ry = gc::rdf(b, obj + 168);
  if (!std::isfinite(rx) || !std::isfinite(ry)) return next(c, b);
  if (s.kind == kModSpot) {
    uint64_t xy = reg(c, 4), nxy = widemap::pair(xy, rx, ry, kx, ky);
    if (nxy != xy) {
      bool xs = (nxy >> 32) != (xy >> 32);
      uint32_t wb = xs ? uint32_t(xy >> 32) : uint32_t(xy), nb = xs ? uint32_t(nxy >> 32) : uint32_t(nxy);
      float wf, nf;
      memcpy(&wf, &wb, 4);
      memcpy(&nf, &nb, 4);
      log_once(g_log_mod[i], obj, xs ? "DLC spot x" : "DLC spot y", wf, nf);
      reg(c, 4) = nxy;
    }
    return next(c, b);
  }
  const uint32_t a = obj + s.at;
  if (!hubcore::block_ok(b, a, 8)) return next(c, b);
  const uint32_t before[2] = {gc::rd(b, a), gc::rd(b, a + 4)};
  next(c, b);
  for (int ax = 0; ax < 2; ax++) {
    double v;
    uint32_t after = gc::rd(b, a + 4 * ax);
    if (widemap::fix_written(before[ax], after, gc::rdf(b, a + 4 * ax), ax ? ry : rx, ax ? ky : kx, &v)) {
      log_once(g_log_mod[i], obj, ax ? "DLC move y" : "DLC move x", gc::rdf(b, a + 4 * ax), v);
      gc::wrf(b, a + 4 * ax, (float)v);
    }
  }
}
template <int I>
static void mod_site(const hub::Next& next, void* c, uint8_t* b) {
  static_assert(I < kNModSites);
  mod_site_hook(I, next, c, b);
}
// 826565F0 / 826565A8 (XexLoadImage's wrappers: r3 the guest path -> r3 the handle, 0 failed; every module load, the
// DLC stand-in's 82250B78 among them): the late hooks of the loaded file's functions, installed right after the load
// that registered them (one registered before this call is never patched: a thread may be running it)
static void module_load(const hub::Next& next, void* c, uint8_t* b) {
  const uint32_t p = (uint32_t)reg(c, 3);
  char path[261];
  int len = 0;
  if (p >= 0x10000)
    for (; len < 260; len++) {
      if ((len == 0 || ((p + len) & 0xFFF) == 0) && !readable(b + p + len, 1)) break;
      char ch = (char)b[p + len];
      if (!ch) break;
      path[len] = ch;
    }
  path[len] = 0;
  const char* f = path;
  for (const char* q = path; *q; q++)
    if (*q == '\\' || *q == '/' || *q == ':') f = q + 1;
  char file[64];
  size_t fl = strlen(f);
  int ks[8], n = 0;
  bool was[8] = {};
  if (fl && fl < sizeof file) {
    for (size_t i = 0; i <= fl; i++) file[i] = (char)tolower((unsigned char)f[i]);
    n = hub::late_for(file, ks, 8);
    for (int j = 0; j < n; j++) was[j] = hub::late_registered(ks[j]);
  }
  next(c, b);
  if (!n || !(uint32_t)reg(c, 3)) return;
  for (int j = 0; j < n; j++)
    if (!was[j]) hub::late_install(ks[j], b);
}
}  // namespace wmap

// dlc-module-reuse (dlcreuse.h, DLC_MODULE_REUSE_DESIGN.md; B-em-dlc-stock-beside-variant): a second drive's load of an
// official enemy module that is already loaded goes to the loaded path, so the runtime reuses it instead of writing the
// image over the live one. On without HOD_FEATURES (hodproxy.cpp hub_implied); off when the three wrappers' guest code
// is not Wrexxial v0.6.0's (TU2): "dlc modules: reuse off (code check)".
namespace dlcmod {
static dlcreuse::Table g_t;   // (zero-initialised; the two pointers set at the code check)
static volatile LONG g_gate;  // 0 not checked, 1 on, 2 off
static volatile LONG g_nsaid;
static void log_line(const char* fmt, ...) {
  char m[512];
  va_list a;
  va_start(a, fmt);
  vsnprintf(m, sizeof m, fmt, a);
  va_end(a);
  logf("%s", m);
}
static bool has_host_lib(const char* name) {   // harmonyrecomp_<name>.dll next to the exe (case-insensitive file system)
  wchar_t p[MAX_PATH + 64];
  DWORD n = GetModuleFileNameW(nullptr, p, MAX_PATH);
  if (!n || n >= MAX_PATH) return false;
  while (n && p[n - 1] != L'\\' && p[n - 1] != L'/') n--;
  p[n] = 0;
  wcscat_s(p, L"harmonyrecomp_");
  size_t k = wcslen(p);
  for (const char* q = name; *q && k < MAX_PATH + 40; q++) p[k++] = (wchar_t)(unsigned char)*q;
  p[k] = 0;
  wcscat_s(p, L".dll");
  const DWORD at = GetFileAttributesW(p);
  return at != INVALID_FILE_ATTRIBUTES && !(at & FILE_ATTRIBUTE_DIRECTORY);
}
static const uint32_t kWrappers[] = {0x826565F0, 0x826565A8, 0x82656530};
static bool on(uint8_t* b) {
  const LONG g = g_gate;
  if (g) return g == 1;
  bool ok = b != nullptr;
  for (uint32_t w : kWrappers) {
    const hubmasks::Entry* e = hubmasks::find(w);
    ok = ok && e && e->gsize && readable(b + w, e->gsize) && collshapes::fnv64(b + w, e->gsize) == e->gfnv;
  }
  g_t.log = &log_line;
  g_t.has_host_lib = &has_host_lib;
  if (InterlockedCompareExchange(&g_gate, ok ? 1 : 2, 0) == 0)
    logf(ok ? "dlc modules: reuse on (one official enemy module per name across DLC drives)"
            : "dlc modules: reuse off (code check: the module load wrappers are not Wrexxial v0.6.0's)");
  return g_gate == 1;
}
// 826565F0 / 826565A8 (r3 the guest path -> r3 the handle, 0 failed)
static void load(const hub::Next& next, void* c, uint8_t* b) {
  if (!on(b)) return next(c, b);
  const uint32_t p = (uint32_t)reg(c, 3);
  char path[dlcreuse::kMaxPath];
  int len = 0;
  bool term = false;
  if (p >= 0x10000)
    for (; len < dlcreuse::kMaxPath; len++) {
      if ((len == 0 || ((p + len) & 0xFFF) == 0) && !readable(b + p + len, 1)) break;
      if (!(path[len] = (char)b[p + len])) {
        term = true;
        break;
      }
    }
  if (!term || len == 0) return next(c, b);   // (unreadable or no terminator within 64 bytes: as is)
  dlcreuse::around_load(
      g_t, b + p, path, [&] { return next(c, b), (uint32_t)reg(c, 3); },
      [](const char* was, int n, const char* to) {   // (the name: after "DLCnn:\dll\enemy\", before ".dll")
        if (InterlockedIncrement(&g_nsaid) <= 32) logf("dlc modules: %.*s reuses %.*s", n - 21, was + 17, n, to);
      });
}
// 82656530 (r3 the handle -> r3 1 unloaded, 0 failed): one reference per stand-in (its destructor 82251008)
static void unload(const hub::Next& next, void* c, uint8_t* b) {
  if (!on(b)) return next(c, b);
  const uint32_t h = (uint32_t)reg(c, 3);
  next(c, b);
  dlcreuse::unloaded(g_t, h);
}
}  // namespace dlcmod

static const hub::Spec kSpecs[] = {
#ifdef HOD_FEATURE_BEHAVIOUR
    {"behaviour", 0x8244FFF8, 0xB60, 0x9C97FCE4040584BCull, 5, &behaviour_player_update, "player update"},
    {"behaviour", 0x82447D40, 0x1C00, 0x42131F583BB779C4ull, 5, &behaviour_module_update, "module update (speed, jump)"},
    {"behaviour", 0x82449C30, 0x1C60, 0xECB6F6AF6C240C89ull, 5, &behaviour_body_rate, "body rate (attack_speed)"},
    {"behaviour", 0x824699B8, 0x8E0, 0x1FF6CE0A0D6738B0ull, 5, &behaviour_weapon_scope, "weapon frame (attack_speed)"},
    {"behaviour", 0x823D31C8, 0x6F0, 0xD445ECC6435AF97Cull, 5, &behaviour_weapon_rate, "sprite advance (attack_speed)"},
    {"behaviour", 0x82469D18, 0x1B70, 0xDC0FC6DD351804C0ull, 5, &behaviour_weapon_scope, "weapon collision query (weapon_clip)",
     &behaviour_wclip_when},
    {"behaviour", 0x823D4098, 0xAF0, 0x4042D0DBE628C5A9ull, 5, &behaviour_weapon_clip_query, "frame for time (weapon_clip)",
     &behaviour_wclip_when},
    {"behaviour", 0x825BDD98, 0xDB0, 0x9E45D4BD3F7A1C5Eull, 5, &behaviour_obj_insert, "object tree insert"},
    {"behaviour", 0x824495E8, 0x1B40, 0xD88E260317CC8857ull, 5, &behaviour_input, "player input builder"},
    {"behaviour", 0x8244BF10, 0x3590, 0x7B211E618DEE2AC8ull, 5, &behaviour_player_hurt, "incoming damage"},
    {"behaviour", 0x8244E268, 0xB50, 0xABC669BF451F0F0Dull, 5, &behaviour_self_hp, "HP change (hurt_self clamp)",
     &behaviour_self_hurt_when},
    {"behaviour", 0x82246DF0, 0x4E40, 0x26A72C5CDB30B829ull, 5, &behaviour_enemy_hp, "enemy HP"},
    {"behaviour", 0x8245F478, 0x500, 0x782680435A405C53ull, 5, &behaviour_damage_scale, "damage scale"},
    {"behaviour", 0x8244E3C8, 0x560, 0xA361B421CCD8DE99ull, 5, &behaviour_mp_gain, "MP gain"},
    {"behaviour", 0x8246C408, 0x2B0, 0x5BD5D93A97B09442ull, 5, &behaviour_attack, "attack flags"},
    {"behaviour", 0x8245D008, 0x730, 0xFA9CF4DDD817E879ull, 5, &behaviour_mastery, "mastery award"},
    {"behaviour", 0x825BD700, 0x250, 0x6F46FAD681492A4Cull, 5, &behaviour_obj_destroy, "base entity destructor"},
    {"behaviour", 0x82247990, 0x1600, 0x42CCEF783F5775E1ull, 5, &behaviour_enemy_kill, "enemy kill"},
    {"behaviour", 0x824474D8, 0xE20, 0x05EDCEBE35584136ull, 5, &behaviour_late_update, "player late update"},
    {"behaviour", 0x8244CA98, 0x1D10, 0x664AC13DAE06C0F1ull, 5, &behaviour_cast, "spawn event (cast)"},
    {"behaviour", 0x82487EF8, 0x950, 0x50C81F3FEC986804ull, 5, &behaviour_factory, "skill factory"},
    {"behaviour", 0x8245A400, 0x11C0, 0xB22713893704894Dull, 5, &behaviour_equip_set, "equip setter"},
    {"behaviour", 0x8248D998, 0x9E0, 0x9B76F749D780B7CFull, 5, &behaviour_skill_load, "skill module preload"},
    {"behaviour", 0x8245B100, 0x43D0, 0xF86C38C637168322ull, 5, &behaviour_item_apply, "item apply (item_use)",
     &behaviour_items_when},
    {"behaviour", 0x82460F40, 0x1B30, 0x9F49DF6B3979797Cull, 5, &behaviour_item_message, "item message 260 (pickup)",
     &behaviour_items_when},
    {"behaviour", 0x82459050, 0x460, 0xEF05D2A7FD1579EBull, 5, &behaviour_inventory_add, "inventory add (pickup)",
     &behaviour_items_when},
    {"behaviour", 0x824476B8, 0x2F80, 0xB36FFF222A9B2629ull, 5, &behaviour_owner_draw, "owner draw (body scope, art)",
     &behaviour_owner_draw_when},
    {"behaviour", 0x823D2648, 0x32F0, 0x22EE0E6D69576403ull, 5, &behaviour_frame_draw, "sprite frame draw",
     &behaviour_draw_when},
    {"behaviour", 0x823D5008, 0x28C0, 0x471E2E4C7EC13D9Bull, 5, &behaviour_fill_cell_draw, "sprite cell draw (enemy_fill)",
     &behaviour_fill_cell_when},
    {"behaviour", 0x823D5BE8, 0x2AC0, 0x5FA8E90CD3F4BD8Full, 5, &behaviour_fill_cell_draw, "sprite cell draw 2 (enemy_fill)",
     &behaviour_fill_cell_when},
    {"behaviour", 0x82452658, 0x420, 0xAC47593A9EAD8AB1ull, 5, &behaviour_str_total, "STR total"},
    {"behaviour", 0x824526D0, 0x420, 0x6CC4C5E01F68B257ull, 5, &behaviour_stat_total<bh::MS_INT>, "INT total"},
    {"behaviour", 0x82451AA8, 0x860, 0xA265E2F0B19EE1B2ull, 5, &behaviour_stat_total<bh::MS_DEF>, "physical DEF"},
    {"behaviour", 0x822300F0, 0x360, 0x5CDC7B28D1C971CCull, 5, &behaviour_stat_total<bh::MS_LCK>, "LCK total"},
    {"behaviour", 0x824519C8, 0x6C0, 0x5CFAB0E6778996FAull, 5, &behaviour_stat_total<bh::MS_ATK>, "weapon attack value"},
    {"behaviour", 0x8245D9A0, 0x2B00, 0x51BAB8A207D70602ull, 5, &behaviour_status_summary, "status summary"},
    // (equipment abilities: the equipment sum's apply, the worn-ring counters; bh_ability.h)
    {"behaviour", 0x8245AD10, 0x1D10, 0x878ABF74B80967DFull, 5, &behaviour_ability_sum, "equipment sum apply (abilities)"},
    {"behaviour", 0x823AAC68, 0x390, 0xF9E1EA85CE5AEE84ull, 5, &behaviour_ability_count<14, 2>, "chest Thief Rings (abilities)"},
    {"behaviour", 0x823AAD18, 0x390, 0x0BB3881FA5197D89ull, 5, &behaviour_ability_count<10, 2>, "chest Soul Eater Rings (abilities)"},
    {"behaviour", 0x82382AF8, 0x350, 0xC5283797BA1C4FA4ull, 5, &behaviour_ability_count<18, -1>, "heart Heart Brooches (abilities)"},
    {"behaviour", 0x82382BA0, 0x350, 0x7C801685470CF37Dull, 5, &behaviour_ability_count<11, -1>, "heart Gold Rings (abilities)"},
    {"behaviour", 0x823E4AB0, 0x10B0, 0x66507802B263956Aull, 5, &behaviour_menu_footer, "menu footer"},
    {"behaviour", 0x82412880, 0x15E0, 0x1A1E62DAD576B48Dull, 5, &behaviour_select_draw, "Character Select draw"},
    // (hod.menu_draw part 2: the page draws, vtable entry 6)
    {"behaviour", 0x823E7F18, 0x420, 0x2F9FC435E7098656ull, 5, &behaviour_page_draw<bh::MS_EQUIP>, "equipment page draw"},
    {"behaviour", 0x823E56C8, 0xD0, 0x62C69DF0C76B3A66ull, 5, &behaviour_page_draw<bh::MS_823E6340>,
     "page draw (menu-823E6340)"},
    {"behaviour", 0x823F3478, 0xD0, 0x15448CC7A52AC9C1ull, 5, &behaviour_page_draw<bh::MS_823F4090>,
     "page draw (menu-823F4090)"},
    {"behaviour", 0x82432640, 0x420, 0x06EAC071671B4D3Aull, 5, &behaviour_page_draw<bh::MS_82434480>,
     "page draw (menu-82434480)"},
    {"behaviour", 0x824384D0, 0x420, 0x369BAEFEE09E2CDFull, 5, &behaviour_page_draw<bh::MS_8243A600>,
     "page draw (menu-8243A600)"},
    {"behaviour", 0x823EC780, 0xD0, 0xBEEC89B4CCE2AD20ull, 5, &behaviour_page_draw<bh::MS_MARTIAL>, "Martial Arts page draw"},
    {"behaviour", 0x823DC320, 0x420, 0x9EF61E4D140F7DCAull, 5, &behaviour_select_voice, "select voice (host select_voice)"},
    {"behaviour", 0x823E6958, 0x860, 0xF45038F63D5BF635ull, 5, &behaviour_menu_column_216, "menu_column"},
    {"behaviour", 0x823E5950, 0x1E00, 0xC32B9E9474A82FA4ull, 5, &behaviour_menu_column_216, "menu_column name"},
    {"behaviour", 0x823ECAE0, 0xF90, 0x1457117A12EC7B12ull, 5, &behaviour_menu_column_216, "menu_column name"},
    {"behaviour", 0x823EA810, 0xB50, 0xB5E13D40F1392C5Full, 5, &behaviour_menu_column_456, "menu_column"},
    {"behaviour", 0x823ED418, 0x8B0, 0x9E10DDBB86314B7Dull, 5, &behaviour_menu_column_216, "menu_column"},
    {"behaviour", 0x823F46A8, 0x860, 0xD37FEE722C2F9688ull, 5, &behaviour_menu_column_224, "menu_column"},
    {"behaviour", 0x823F47C8, 0x860, 0xC6F2B43F5B5D4EA5ull, 5, &behaviour_menu_column_224, "menu_column"},
    {"behaviour", 0x825912B8, 0x12F0, 0x941A7ECE9417E26Cull, 5, &behaviour_vl_bank_path, "bank by path (voice_language)"},
    {"behaviour", 0x825910F0, 0x850, 0xC690767EA803893Eull, 5, &behaviour_vl_bank_id, "bank by id (voice_language)"},
    {"behaviour", 0x82591818, 0x710, 0x564BC379791A2757ull, 5, &behaviour_vl_play, "play by name (voice_language)"},
    {"behaviour", 0x823C90C0, 0xC20, 0xC49E480E91A38729ull, 5, &behaviour_item_text, "item description (item_text)"},
    {"behaviour", 0x823C8D50, 0xBE0, 0xC3477B51847D6353ull, 5, &behaviour_item_name, "item name (item_name)"},
    {"behaviour", 0x823CA298, 0x720, 0xE226BC64E5504925ull, 5, &behaviour_subweapon_cost, "sub-weapon cost (subweapon_cost)"},
    {"behaviour", 0x825B3890, 0x990, 0xD43D99914357649Full, 5, &behaviour_text_lookup, "text lookup (item_name strings)"},
    {"behaviour", 0x823D7170, 0x370, 0x36ADFC73C0A2553Eull, 5, &behaviour_palette_lookup, "palette lookup (menu_palette)",
     &behaviour_menupal_when},
    {"behaviour", 0x823C31D8, 0x5C0, 0xFA9F7C194CD06211ull, 5, &behaviour_cell_read, "cell read (solid_box bottom)"},
    {"behaviour", 0x823ED2E0, 0x700, 0x1B1176073E7525C9ull, 5, &behaviour_martial_page, "Martial Arts page (G7)"},
    {"behaviour", 0x823ED1C8, 0x530, 0x3F6CD9476EEA1428ull, 5, &behaviour_martial_detail, "Martial Arts cursor detail"},
    {"behaviour", 0x823EC8C8, 0xB70, 0x6A89142BE4038348ull, 5, &behaviour_martial_update, "Martial Arts page update"},
    // (strikes, guard boxes, enemy centres: bh_strike.h; with hubcore.h's collision lock and request guard, as the
    //  ports that make colliders; a handler shared at one order runs once)
    {"behaviour", 0x823C4C40, 0x8D0, 0x47B6892A5C21A373ull, 5, &behaviour_attack_shape, "shape register (attack cancel)"},
    {"behaviour", 0x823C4C40, 0x8D0, 0x47B6892A5C21A373ull, 6, &behaviour_hurtbox_shape, "shape register (hurtbox)",
     &behaviour_hurtbox_when},
    {"behaviour", 0x823C4C40, 0x8D0, 0x47B6892A5C21A373ull, 10, &behaviour_guard_shape, "shape register (guard box)",
     &behaviour_guard_when},
    {"behaviour", 0x823C4C40, 0x8D0, 0x47B6892A5C21A373ull, 90, &hubcore::collision_locked, "shape register (lock)",
     &behaviour_lock_when},
    {"behaviour", 0x823C4C40, 0x8D0, 0x47B6892A5C21A373ull, 95, &behaviour_target_shape, "shape register (targets, boxes)",
     &behaviour_target_when},
    {"behaviour", 0x82250B78, 0x1B20, 0x72F1156FB2DE7336ull, 50, &behaviour_standin_made, "DLC stand-in made (enemies)",
     &behaviour_enemies_when},
    {"behaviour", 0x8248E1C8, 0x2280, 0x450B011CD7088814ull, 50, &behaviour_shot_made, "skill shot made (shots, D2)",
     &behaviour_shots_when},
    {"behaviour", 0x8248DB90, 0x2650, 0x0D68523B433C24ADull, 50, &behaviour_shot_made, "DLL shot made (shots)",
     &behaviour_shots_when},
    {"behaviour", 0x823C5098, 0x19B0, 0xBFC70FABED9E472Eull, 90, &hubcore::collision_locked, "collision lists (lock)",
     &behaviour_lock_when},
    {"behaviour", 0x823C4C40, 0x8D0, 0x47B6892A5C21A373ull, 96, &colview_shape, "shape register (debug view)",
     &colview_when},
    {"behaviour", 0x823C5098, 0x19B0, 0xBFC70FABED9E472Eull, 96, &colview_query, "collision lists (debug view)",
     &colview_when},
    {"behaviour", 0x823C4EC8, 0x9C0, 0xF1B7571623851CBDull, 10, &hubcore::request_guard, "request guard",
     &behaviour_request_when},
    {"behaviour", 0x823C4EC8, 0x9C0, 0xF1B7571623851CBDull, 12, &behaviour_hit_filter, "hit filter (hit_filter, WASM 18)",
     &behaviour_hit_when},
    // (mod save data, bh_store.h: only with a good stores.txt)
    {"behaviour", 0x8259E7B8, 0xD00, 0x2FE277DD53CA6D1Aull, 50, &behaviour_save_request, "save request (stores)",
     &behaviour_store_when},
    {"behaviour", 0x8259CC08, 0x15E0, 0xA50FDD17E28A573Full, 50, &behaviour_save_write, "save write (stores)",
     &behaviour_store_when},
    {"behaviour", 0x8259CF98, 0x1CC0, 0x07111B719C157D68ull, 50, &behaviour_save_load, "save load (stores)",
     &behaviour_store_when},
    {"behaviour", 0x8247FE00, 0x9C0, 0xD281C4BDDDCA5498ull, 50, &behaviour_title_made, "title made (stores)",
     &behaviour_store_when},
    // roster (roster.h: only with a good roster.txt)
    {"roster", 0x8245BFA8, 0x2290, 0x127F0D1FC18AE699ull, 55, &roster::table_built, "character table built (roster)",
     &roster::ready},
    {"roster", 0x82411980, 0x38D0, 0x38A9FE3798C2E8EBull, 55, &roster::select_run, "Character Select run (roster)",
     &roster::ready},
    {"roster", 0x8259E7B8, 0xD00, 0x2FE277DD53CA6D1Aull, 55, &roster::save_request, "save request (roster)",
     &roster::ready},
    {"roster", 0x8259CC08, 0x15E0, 0xA50FDD17E28A573Full, 55, &roster::save_write, "save write (roster)",
     &roster::ready},
    {"roster", 0x8259CF98, 0x1CC0, 0x07111B719C157D68ull, 55, &roster::save_load, "save load (roster)",
     &roster::ready},
    {"roster", 0x824172F8, 0x2330, 0xD749A4F5A30A8525ull, 55, &roster::menu_update, "menu book update (roster online)",
     &roster::ready},
    {"roster", 0x82613B68, 0x2A0, 0xA2DE56AE3B5F84D9ull, 55, &roster::net_received, "game message received (roster online)",
     &roster::ready},
    {"roster", 0x8245C6E8, 0x1A0, 0xCA566B3C418374BFull, 55, &roster::id_lookup,
     "character id lookup (roster online: Axe Armor for a character this PC can't show)", &roster::ready},
    // chapters (chapters.h, DLC_99_AND_HODPATCH.md §11): records of chapters 33-99 in single player, kept beside the save
    {"chapters", 0x822251E0, 0x130, 0x1579985AB6252163ull, 50, &chapters::cleared, "chapter cleared (33-99)"},
    {"chapters", 0x82225238, 0x1E0, 0x0B024291DDEFD235ull, 50, &chapters::unlocked, "chapter unlocked (33-99)"},
    {"chapters", 0x82479998, 0xB210, 0x57DEC369C96F9A07ull, 60, &chapters::task, "stage task results (33-99 records)"},
    {"chapters", 0x82593438, 0x8A0, 0x522F591CE75E277Dull, 50, &chapters::stage_start, "stage start (33-99 default music)"},
    {"chapters", 0x82415780, 0xB00, 0x8BFDDC7664563AA3ull, 50, &chapters::panel, "score panel (33-99 records)"},
    {"chapters", 0x8259E7B8, 0xD00, 0x2FE277DD53CA6D1Aull, 56, &chapters::save_request, "save request (chapters)"},
    {"chapters", 0x8259CC08, 0x15E0, 0xA50FDD17E28A573Full, 56, &chapters::save_write, "save write (chapters)"},
    {"chapters", 0x8259CF98, 0x1CC0, 0x07111B719C157D68ull, 56, &chapters::save_load, "save load (chapters)"},
    {"chapters", 0x8247FE00, 0x9C0, 0xD281C4BDDDCA5498ull, 56, &chapters::title_made, "title made (chapters)"},
    {"chapters", 0x824073A0, 0x1500, 0x0DE40BEA93ACB15Dull, 50, &chapters::lobby, "lobby stepping (watched)", nullptr,
     "lobby-watch"},
    {"chapters", 0x8240B700, 0x26F0, 0xE28DC1633F940735ull, 50, &chapters::lobby, "lobby messages (watched)", nullptr,
     "lobby-watch"},
#if HOD_ROSTER_PROBE
    // (the roster probe: HOD_ROSTER_PROBE="<seat> <seat>" in the environment; dev builds only)
    {"behaviour", 0x8245BFA8, 0x2290, 0x127F0D1FC18AE699ull, 50, &roster_probe::table_built,
     "character table built (roster probe)", &roster_probe::probe_ready},
    {"behaviour", 0x82411980, 0x38D0, 0x38A9FE3798C2E8EBull, 50, &roster_probe::select_run,
     "Character Select run (roster probe)", &roster_probe::probe_ready},
#endif
#endif
#if HOD_SAVE_LOG
    // (log-only save hooks, savelog.h: -DHOD_SAVE_LOG=1 dev builds only; order 40: around the stores' and roster's)
    {"behaviour", 0x824172F8, 0x2330, 0xD749A4F5A30A8525ull, 40, &savelog::menu_update, "menu book update (save log)",
     &savelog::on},
    {"behaviour", 0x8259E7B8, 0xD00, 0x2FE277DD53CA6D1Aull, 40, &savelog::request, "save request (save log)",
     &savelog::on},
    {"behaviour", 0x8259CC08, 0x15E0, 0xA50FDD17E28A573Full, 40, &savelog::write_job, "save write (save log)",
     &savelog::on},
    {"behaviour", 0x8259CF98, 0x1CC0, 0x07111B719C157D68ull, 40, &savelog::load_job, "save load (save log)",
     &savelog::on},
#endif
#ifdef HOD_THREAD_CENSUS
    {"census", 0x8244BF10, 0x3590, 0x7B211E618DEE2AC8ull, 1, &census::at<0x8244BF10>, "census incoming damage", &census::when_boot},
    {"census", 0x82246DF0, 0x4E40, 0x26A72C5CDB30B829ull, 1, &census::at<0x82246DF0>, "census enemy HP"},
    {"census", 0x824519C8, 0x6C0, 0x5CFAB0E6778996FAull, 1, &census::at<0x824519C8>, "census stat getter 824519C8"},
    {"census", 0x82451AA8, 0x860, 0xA265E2F0B19EE1B2ull, 1, &census::at<0x82451AA8>, "census physical DEF"},
    {"census", 0x82452658, 0x420, 0xAC47593A9EAD8AB1ull, 1, &census::at<0x82452658>, "census attack/STR"},
    {"census", 0x8246C408, 0x2B0, 0x5BD5D93A97B09442ull, 1, &census::at<0x8246C408>, "census attack build"},
    {"census", 0x8244E3C8, 0x560, 0xA361B421CCD8DE99ull, 1, &census::at<0x8244E3C8>, "census MP gain"},
    {"census", 0x8245D008, 0x730, 0xFA9CF4DDD817E879ull, 1, &census::at<0x8245D008>, "census mastery"},
    {"census", 0x8246D8E8, 0x430, 0xD475C1667A30C4C4ull, 1, &census::at<0x8246D8E8>, "census subweapon cost"},
    {"census", 0x823C4C40, 0x8D0, 0x47B6892A5C21A373ull, 1, &census::at<0x823C4C40>, "census shape register"},
    {"census", 0x823C5098, 0x19B0, 0xBFC70FABED9E472Eull, 1, &census::at<0x823C5098>, "census collision lists"},
    {"census", 0x824823A0, 0x2220, 0x2CD18B7197A443DEull, 1, &census::at<0x824823A0>, "census collider prepare"},
    {"census", 0x824827F0, 0x1530, 0x0A8EA83661C757C6ull, 1, &census::at<0x824827F0>, "census collider attack"},
    {"census", 0x8244CA98, 0x1D10, 0x664AC13DAE06C0F1ull, 1, &census::at<0x8244CA98>, "census spawn event"},
    {"census", 0x8244FFF8, 0xB60, 0x9C97FCE4040584BCull, 1, &census::at<0x8244FFF8>, "census player update"},
    {"census", 0x824476B8, 0x2F80, 0xB36FFF222A9B2629ull, 1, &census::at<0x824476B8>, "census owner draw"},
#endif
#ifdef HOD_NETPROBE
    {"netprobe", 0x8244FFF8, 0xB60, 0x9C97FCE4040584BCull, 90, &netprobe::send, "net probe send (player update)"},
    {"netprobe", 0x824638F8, 0x6D0, 0xE338C370D2AF4E8Cull, 1, &netprobe::recv, "net probe receive (packet queue)"},
#endif
#ifdef HOD_HIT_CENSUS
    {"hitcensus", 0x823C4EC8, 0x9C0, 0xF1B7571623851CBDull, 11, &hitcensus::at, "hit-flags census", &hitcensus::when_boot},
    {"hitcensus", 0x8244FFF8, 0xB60, 0x9C97FCE4040584BCull, 1, &hitcensus::tick, "hit-flags census log"},
#endif
    {"hubtest", 0x8244FFF8, 0xB60, 0x9C97FCE4040584BCull, 50, &hubtest_player_update, "player update"},
    {"hubtestcell", 0x823C31D8, 0x5C0, 0xFA9F7C194CD06211ull, 50, &hubtestcell_cell_read, "cell read"},
    // wide and tall stages online (wmap above, widemap.h): named by the Mod Loader when Enhanced Level Editor Features is
    // on (modloader._kinds_tables); each hook does nothing unless the stage is longer than 6553.6 px on an axis
    {"wide-maps", 0x82440108, 0x3AD0, 0x3930ADD4A0FF42CEull, 50, &wmap::parse, "player record parser (wide maps)"},
    {"wide-maps", 0x824626F0, 0x7770, 0xA277C86B6224AD03ull, 50, &wmap::replay, "remote record replay (wide maps)"},
    {"wide-maps", 0x8244CA98, 0x1D10, 0x664AC13DAE06C0F1ull, 4, &wmap::hint, "spawn event (wide maps hint)"},
    {"wide-maps", 0x8244FFF8, 0xB60, 0x9C97FCE4040584BCull, 90, &wmap::send, "player update (wide maps hint)"},
    {"wide-maps", 0x82440B70, 0x1270, 0x75B2F7ED2AC3D855ull, 50, &wmap::history, "AI position history (wide maps)"},
    // (the host's boss and enemy commands: wmap::kSites, in the same order)
    {"wide-maps", 0x82260908, 0x1120, 0x67B85A011BAF0B24ull, 50, &wmap::site<0>, "asyu point decoder (wide maps)"},
    {"wide-maps", 0x82270958, 0xBB0, 0x1F9A6081009D6794ull, 50, &wmap::site<1>, "brau point decoder (wide maps)"},
    {"wide-maps", 0x8229C698, 0x1910, 0x072491F7D3AFD8C8ull, 50, &wmap::site<2>, "fafni type-10 handler (wide maps)"},
    {"wide-maps", 0x822AAA68, 0xA50, 0x041E7B3217F668CBull, 50, &wmap::site<3>, "last point decoder (wide maps)"},
    {"wide-maps", 0x822B8958, 0x1870, 0xC103E23513313F31ull, 50, &wmap::site<4>, "puppet type-10 handler (wide maps)"},
    {"wide-maps", 0x822C5AC8, 0x1590, 0x721AB0B4F1C17A8Aull, 50, &wmap::site<5>, "death type-10 handler (wide maps)"},
    {"wide-maps", 0x82279878, 0x1070, 0xDC4F204BFEFACC4Full, 50, &wmap::site<6>, "x1dr00 type-11 handler (wide maps)"},
    {"wide-maps", 0x822804A0, 0xD90, 0xDD6D947907D0D768ull, 50, &wmap::site<7>, "x1dr01 type-12 handler (wide maps)"},
    {"wide-maps", 0x8228CAC0, 0x1810, 0xE590DF10AA59794Bull, 50, &wmap::site<8>, "DRA3 type-13 handler (wide maps)"},
    {"wide-maps", 0x82359910, 0xF30, 0x673F50A39EB9592Dull, 50, &wmap::site<9>, "succ command decoder (wide maps)"},
    {"wide-maps", 0x8230EBE0, 0xA50, 0xC86FBE78EB4D98DAull, 50, &wmap::site<10>, "final command decoder (wide maps)"},
    {"wide-maps", 0x823162D0, 0xEF0, 0x07DCE630A05EABAEull, 50, &wmap::site<11>, "frank command decoder (wide maps)"},
    {"wide-maps", 0x82302000, 0x7D0, 0xE597D5A42472D7F1ull, 50, &wmap::site<12>, "dula00 command decoder (wide maps)"},
    {"wide-maps", 0x82249C80, 0xE10, 0xD000A0D62B0E8AB7ull, 50, &wmap::site<13>, "spawner type-16 receiver (wide maps)"},
    {"wide-maps", 0x822C7760, 0x1080, 0x08461E543A6D2EE4ull, 50, &wmap::site<14>, "spawner 2 type-16 receiver (wide maps)"},
    // (the official DLC bosses' unpacks: their module functions, kModSpecs below, are hooked when their module loads,
    // from these two; part "dlc-modules": a refusal here turns off only those)
    {"wide-maps", 0x826565F0, 0x130, 0xAC4D7500B6DD9028ull, 50, &wmap::module_load, "module load (wide maps: DLC rows)", nullptr, "dlc-modules"},
    {"wide-maps", 0x826565A8, 0x130, 0x0D52C89524A4A8A8ull, 50, &wmap::module_load, "module load 2 (wide maps: DLC rows)", nullptr, "dlc-modules"},
    // one official DLC enemy module across drives (dlcmod above; implied by the proxy: a crash fix, nothing mod-specific;
    // order 5: outermost, so wmap::module_load sees the path the runtime loads)
    {"dlc-module-reuse", 0x826565F0, 0x130, 0xAC4D7500B6DD9028ull, 5, &dlcmod::load, "module load (DLC module reuse)"},
    {"dlc-module-reuse", 0x826565A8, 0x130, 0x0D52C89524A4A8A8ull, 5, &dlcmod::load, "module load 2 (DLC module reuse)"},
    {"dlc-module-reuse", 0x82656530, 0x100, 0x927FC2A3E3C03611ull, 5, &dlcmod::unload, "module unload (DLC module reuse)"},
    // the collision guard on its own (hubcore.h): booted by the proxy without HOD_FEATURES whenever it registered a game
    // mod's module (Nathan's player module, the CotM shot modules), as Dana's core keeps it on for every mod: a game
    // started without the Mod Loader's Start (Steam, a shortcut) still has those modules' colliders (release review)
    {"collision-guard", 0x823C4C40, 0x8D0, 0x47B6892A5C21A373ull, 90, &hubcore::collision_locked, "shape register (lock)"},
    {"collision-guard", 0x823C5098, 0x19B0, 0xBFC70FABED9E472Eull, 90, &hubcore::collision_locked, "collision lists (lock)"},
    {"collision-guard", 0x823C4EC8, 0x9C0, 0xF1B7571623851CBDull, 10, &hubcore::request_guard, "request guard"},
    // the Nathan port (nathan.h; orders as Dana's hub: outermost on the shared chains); its settings are read at boot
#ifndef HOD_RETIRED_NATHAN
    {"nathan-dss", 0x8244CA98, 0x1D10, 0x664AC13DAE06C0F1ull, 10, &nathan::spawn_event, "spawn event", &nathan::boot_settings},
    {"nathan-dss", 0x8245BCA8, 0x720, 0x766F7EDDFCBA485Aull, 50, &nathan::heart_pickup, "heart pickup"},
    {"nathan-dss", 0x823C90C0, 0xC20, 0xC49E480E91A38729ull, 50, &nathan::item_text, "item description"},
    {"nathan-dss", 0x823E4AB0, 0x10B0, 0x66507802B263956Aull, 50, &nathan::menu_footer, "menu footer"},
    {"nathan-dss", 0x823ED2E0, 0x700, 0x1B1176073E7525C9ull, 50, &nathan::martial_page, "Martial Arts page"},
    {"nathan-dss", 0x8245D008, 0x730, 0xFA9CF4DDD817E879ull, 50, &nathan::mastery, "mastery award"},
    {"nathan-dss", 0x8245D9A0, 0x2B00, 0x51BAB8A207D70602ull, 10, &nathan::status_summary, "status summary"},
    {"nathan-dss", 0x8244BF10, 0x3590, 0x7B211E618DEE2AC8ull, 20, &nathan::incoming, "incoming damage"},
    {"nathan-dss", 0x82451AA8, 0x860, 0xA265E2F0B19EE1B2ull, 10, &nathan::physical_defense, "physical DEF"},
    {"nathan-dss", 0x82452658, 0x420, 0xAC47593A9EAD8AB1ull, 62, &nathan::attack_value, "attack value"},   // (after Arma Custos's 61, Dana's relative order)
#endif  // HOD_RETIRED_NATHAN
    // (Dana's core puts these on for every mod: his DSS colliders go through the same collision lists. Without them a
    //  Nathan-only start crashed in 823C4EC8 reading a stale request, release test 2026-11-24)
#ifndef HOD_RETIRED_NATHAN
    {"nathan-dss", 0x823C4C40, 0x8D0, 0x47B6892A5C21A373ull, 90, &hubcore::collision_locked, "shape register (lock)"},
    {"nathan-dss", 0x823C5098, 0x19B0, 0xBFC70FABED9E472Eull, 90, &hubcore::collision_locked, "collision lists (lock)"},
    {"nathan-dss", 0x823C4EC8, 0x9C0, 0xF1B7571623851CBDull, 10, &hubcore::request_guard, "request guard"},
#endif  // HOD_RETIRED_NATHAN
    // (batch 2: the DSS art's frame remap, layers and whip clips (the clips 2..32 come with the art build's whip
    // sprite), installed only with the art sections of nathan-dss.dat; the contact callback runs without the art,
    // except Black Dog's aura contacts)
#ifndef HOD_RETIRED_NATHAN
    {"nathan-dss", 0x824476B8, 0x2F80, 0xB36FFF222A9B2629ull, 10, &nathan::owner_draw, "owner draw (draw scope)",
     &nathan::art_when},
    {"nathan-dss", 0x823D2648, 0x32F0, 0x22EE0E6D69576403ull, 50, &nathan::frame_draw, "sprite frame draw", &nathan::art_when},
    {"nathan-dss", 0x824699B8, 0x8E0, 0x1FF6CE0A0D6738B0ull, 50, &nathan::weapon_scope, "weapon animation start", &nathan::art_when},
    {"nathan-dss", 0x82469D18, 0x1B70, 0xDC0FC6DD351804C0ull, 50, &nathan::weapon_scope, "weapon collision query", &nathan::art_when},
    {"nathan-dss", 0x823D31C8, 0x6F0, 0xD445ECC6435AF97Cull, 50, &nathan::whip_clip, "clip start", &nathan::art_when},
    {"nathan-dss", 0x823D4098, 0xAF0, 0x4042D0DBE628C5A9ull, 50, &nathan::whip_clip, "clip query", &nathan::art_when},
    {"nathan-dss", 0x82412880, 0x15E0, 0x1A1E62DAD576B48Dull, 50, &nathan::select_draw, "Character Select draw", &nathan::art_when},
    {"nathan-dss", 0x823D7170, 0x370, 0x36ADFC73C0A2553Eull, 50, &nathan::palette_lookup, "palette lookup", &nathan::art_when},
    {"nathan-dss", 0x82484918, 0x1610, 0x8FF1A3F59FE02683ull, 50, &nathan::contact, "contact callback"},
#endif  // HOD_RETIRED_NATHAN
    // the card icon (cardicon.h; legacy card-icon.txt, Nathan only since K7 C3: the Mod Loader writes its settings; Familiars uses menu-icons below)
#ifndef HOD_RETIRED_NATHAN
    {"card-icon", 0x823E0410, 0x390, 0x23E7C1BC5B945B49ull, 50, &cardicon::slot_frame, "icon frame", &cardicon::boot_settings},
    {"card-icon", 0x823E6958, 0x860, 0xF45038F63D5BF635ull, 50, &cardicon::column_216, "icon column", &cardicon::boot_settings},
    {"card-icon", 0x823E5950, 0x1E00, 0xC32B9E9474A82FA4ull, 50, &cardicon::name_216, "Enchanted name", &cardicon::boot_settings},
    {"card-icon", 0x823ECAE0, 0xF90, 0x1457117A12EC7B12ull, 50, &cardicon::name_216, "Enchanted name", &cardicon::boot_settings},
    {"card-icon", 0x823EA810, 0xB50, 0xB5E13D40F1392C5Full, 50, &cardicon::column_456, "icon column", &cardicon::boot_settings},
    {"card-icon", 0x823ED418, 0x8B0, 0x9E10DDBB86314B7Dull, 50, &cardicon::column_216, "icon column", &cardicon::boot_settings},
    {"card-icon", 0x823F46A8, 0x860, 0xD37FEE722C2F9688ull, 50, &cardicon::column_224, "icon column", &cardicon::boot_settings},
    {"card-icon", 0x823F47C8, 0x860, 0xC6F2B43F5B5D4EA5ull, 50, &cardicon::column_224, "icon column", &cardicon::boot_settings},
#endif  // HOD_RETIRED_NATHAN
    // the engine kind menu_icons (spec v0.28 D; the same handlers: one chain entry when both are named)
    {"menu-icons", 0x823E0410, 0x390, 0x23E7C1BC5B945B49ull, 50, &cardicon::slot_frame, "icon frame", &cardicon::boot_settings},
    {"menu-icons", 0x823E6958, 0x860, 0xF45038F63D5BF635ull, 50, &cardicon::column_216, "icon column", &cardicon::boot_settings},
    {"menu-icons", 0x823E5950, 0x1E00, 0xC32B9E9474A82FA4ull, 50, &cardicon::name_216, "Enchanted name", &cardicon::boot_settings},
    {"menu-icons", 0x823ECAE0, 0xF90, 0x1457117A12EC7B12ull, 50, &cardicon::name_216, "Enchanted name", &cardicon::boot_settings},
    {"menu-icons", 0x823EA810, 0xB50, 0xB5E13D40F1392C5Full, 50, &cardicon::column_456, "icon column", &cardicon::boot_settings},
    {"menu-icons", 0x823ED418, 0x8B0, 0x9E10DDBB86314B7Dull, 50, &cardicon::column_216, "icon column", &cardicon::boot_settings},
    {"menu-icons", 0x823F46A8, 0x860, 0xD37FEE722C2F9688ull, 50, &cardicon::column_224, "icon column", &cardicon::boot_settings},
    {"menu-icons", 0x823F47C8, 0x860, 0xC6F2B43F5B5D4EA5ull, 50, &cardicon::column_224, "icon column", &cardicon::boot_settings},
    // the engine kind menu_labels (the equipment list's header per character; read with menu_icons, cardicon.h)
    {"menu-icons", 0x823EAC40, 0x1940, 0x0D256F8FB818900Full, 50, &cardicon::list_header, "list header", &cardicon::boot_labels},
    // the engine kind gimmick_tags (spec v0.28 D; hiddenwarp.h: warp mirrors by tag, from the mods' kind file)
    {"gimmick-tags", 0x823ADF68, 0x2A0, 0x52B787C7B2AF72C7ull, 50, &hiddenwarp::params, "warp mirror parameters", &hiddenwarp::boot_tags},
    {"gimmick-tags", 0x823AEBF8, 0x5B30, 0xE243D7A787734FF2ull, 50, &hiddenwarp::draw, "warp mirror draw", &hiddenwarp::boot_tags},
    {"gimmick-tags", 0x82461BF8, 0x6F0, 0x6A8FBD997589DC29ull, 50, &hiddenwarp::prompt, "warp mirror prompt", &hiddenwarp::boot_tags},
    {"gimmick-tags", 0x825A0E88, 0x3F0, 0xE1455B417D1AC985ull, 50, &hiddenwarp::prompt_text, "button prompt text", &hiddenwarp::boot_tags},
    {"gimmick-tags", 0x823AF7D0, 0x90, 0x1C91E909276A8C4Bull, 50, &hiddenwarp::message, "warp mirror messages (switched)", &hiddenwarp::boot_tags, "switched"},
    // the engine kind boss_rules (bossrules.h, MULTI_BOSS.md §5): Target tags and required enemies by placement
    {"boss-rules", 0x8224C478, 0x13F0, 0x5FB2612296D9556Bull, 50, &bossrules::spawn, "enemy spawn (placements)", &bossrules::boot},
    {"boss-rules", 0x825950B0, 0x1C50, 0x594A5F9465CED50Aull, 50, &bossrules::stage_update, "stage update (clear)", &bossrules::boot},
    {"boss-rules", 0x82479998, 0xB210, 0x57DEC369C96F9A07ull, 50, &bossrules::hud, "HUD flow (intro tags)", &bossrules::boot},
    {"boss-rules", 0x8238F070, 0x100, 0xDF83BD9375A8AC2Eull, 50, &bossrules::switch_params, "enemy switch parameters (groups)", &bossrules::boot, "switch-groups"},
    {"boss-rules", 0x8238F0A8, 0xBF0, 0x07409B515ED56232ull, 50, &bossrules::switch_update, "enemy switch update (groups)", &bossrules::boot, "switch-groups"},
    {"boss-rules", 0x82240538, 0x1EB0, 0x3A6B90832B66D35Cull, 50, &bossrules::hp_setter, "enemy HP setter (stage boss byte)", &bossrules::boot_boss},
    // the engine kind enemy_paths (enemypaths.h, ENEMY_PATROL_PATHS.md): patrol paths while the class is idle; no rows,
    // no hook (enemypaths::boot)
    {"enemy-paths", 0x8224C478, 0x13F0, 0x5FB2612296D9556Bull, 51, &enemypaths::spawn, "enemy spawn (path placements)", &enemypaths::boot},
    {"enemy-paths", 0x82241F10, 0x1380, 0x496D7C6F2A810A84ull, 50, &enemypaths::integrate, "enemy integrate (patrol paths)", &enemypaths::boot},
    // one-way walls on the player's walk (oneway_walk_check above; implied by the proxy when the kind file has one)
    {"oneway-walls", 0x82455AD0, 0x2A70, 0xE55C2DB405AD438Aull, 50, &oneway_walk_check, "walk check (one-way walls)"},
    // Menace copies' player rects on an online host (menace_rects above; implied with base clones)
    {"menace-rects", 0x822ABC00, 0x7C0, 0x4FB8026099D185BAull, 50, &menace_rects, "rect test (Menace copies online)"},
};

// Game module functions (hub::ModSpec: hooked when their module loads, by a feature's module-load handler). gwords /
// gsig: the guest check over the function's words to the next function start (tools/hodproxy/gen_modsites.py prints
// these rows from the user's DLC images). 0x8BF00000 is shared by dll_ryukotsu, dll_region, dll_psbeel and
// dll_fcdracula (one per stage; 8BF11800 is a function only in Ryukotsu's): the file name and the guest check tell them
// apart.
static const hub::ModSpec kModSpecs[] = {
    // wide-maps (wmap::kModSites, in the same order)
    {"wide-maps", "dll_fcdeath.dll", 0x88393018, 48, 0x0D03153AA638E744ull, 50, &wmap::mod_site<0>, "Grim Reaper sickle spot (wide maps)", "dlc-modules"},
    {"wide-maps", "dll_fcdeath.dll", 0x883923E8, 356, 0xA52EE7B20F1DC735ull, 50, &wmap::mod_site<1>, "Grim Reaper hop (wide maps)", "dlc-modules"},
    {"wide-maps", "dll_fudokugan.dll", 0x89192C68, 258, 0xC271490C68FBD4FDull, 50, &wmap::mod_site<2>, "Decapiclops move (wide maps)", "dlc-modules"},
    {"wide-maps", "dll_fcbigbat.dll", 0x88A922B0, 316, 0x22B7FCFA851AC846ull, 50, &wmap::mod_site<3>, "Phantom Bat hop (wide maps)", "dlc-modules"},
    {"wide-maps", "dll_fcmedusa.dll", 0x88B12088, 372, 0x2D275E3649FA55F8ull, 50, &wmap::mod_site<4>, "Queen Medusa hop (wide maps)", "dlc-modules"},
    {"wide-maps", "dll_fcmummy.dll", 0x88B922F0, 314, 0x11DAC86B69A1C425ull, 50, &wmap::mod_site<5>, "Mummy Man hop (wide maps)", "dlc-modules"},
    {"wide-maps", "dll_fcnomi.dll", 0x888933D0, 246, 0x8E1028DA84E6603Dull, 50, &wmap::mod_site<6>, "Hunchback hop (wide maps)", "dlc-modules"},
    {"wide-maps", "dll_fcfranc.dll", 0x88A12350, 350, 0x71D1583EEFBD2300ull, 50, &wmap::mod_site<7>, "The Creature hop (wide maps)", "dlc-modules"},
    {"wide-maps", "dll_ryukotsu.dll", 0x8BF11800, 124, 0xA232F1E7AA9FFF0Dull, 50, &wmap::mod_site<8>, "Ryukotsuki record (wide maps)", "dlc-modules"},
};

static const hub::ThunkSpec kThunks[] = {
    {"hubtest", "probe", &hubtest_thunk},
#ifdef HOD_FEATURE_BEHAVIOUR
    {"behaviour", "strike_prepare", &behaviour_strike_prepare},   // (the behaviour mods' strikes: +0x1C)
    {"behaviour", "strike_attack", &behaviour_strike_attack},     // (and +0x24)
    {"behaviour", "strike_step", &behaviour_strike_step},         // (a target strike's +0x10: B-strike-submit-race)
    {"behaviour", "enemy_think", &behaviour_enemy_think},   // (the declared enemies' module vtable copies: s7 +28)
    {"behaviour", "enemy_setup", &behaviour_enemy_setup},         // (s2 +8: setup field lines)
    {"behaviour", "enemy_activate", &behaviour_enemy_activate},   // (s3 +12: activate field lines)
    {"behaviour", "enemy_died", &behaviour_enemy_died},           // (s32 +128: died field lines)
    {"behaviour", "enemy_bank", &behaviour_enemy_bank},           // (s103 +412: bank)
    {"behaviour", "shot_think", &behaviour_shot_think},           // (the declared shots' copies: s9 +36)
    {"behaviour", "shot_end_now", &behaviour_shot_end_now},       // (template zombie_soul's copies: s16 +64)
    {"behaviour", "char_enter", &charhost_thunk_enter},     // (host characters' script-state slots: vt 0)
    {"behaviour", "char_update", &charhost_thunk_update},   // (vt 1)
    {"behaviour", "char_exit", &charhost_thunk_exit},       // (vt 2)
    {"behaviour", "char_command", &charhost_thunk_command},   // (the martial query's ctrl vtable word)
    {"behaviour", "char_id", &charhost_thunk_id},   // (a host seat's id word: base_id_sites, charhost.h)
    {"behaviour", "char_voice", &charhost_thunk_voice},   // (the voice cue's ctrl vtable word: hod.mute_native_voice)
    {"behaviour", "char_setstate", &charhost_thunk_setstate},   // (setState's ctrl vtable word: `held` rules)
    {"behaviour", "char_borrow_enter", &charhost_thunk_borrow_enter},   // (a borrowed move's vtable copy: vt 0, v0.31)
    {"behaviour", "char_borrow_exit", &charhost_thunk_borrow_exit},     // (and vt 2)
    {"behaviour", "can_kick", &behaviour_thunk_can_kick},   // (base modules' ctrl vtable word 150: can_kick)
#endif
};

}  // namespace features
