// charhost.h: host characters, the guest half (spec v0.23 C-F; CHARACTER_HOST_DESIGN.md §4, H5). Included by
// features.h in behaviour builds; the engine half is behaviour/bh_character.h, the templates charhost_tmpl.h.
//
// A host player is a player whose character id (its ctrl vtable entry 144, read through whatever `li r3,N; blr` stub
// the entry points to: Simon's patched id function, or Soma's private stub at rva 0x21468) is a seat 12-15 that a
// loaded mod's `character` line names. At its first update (before the game's), per player object:
//   1. the seat's clone is checked against its template: the ctrl vtable at image base + the template's rva (the base
//      64 KB aligned), and the fingerprints (code_sig, lis/addis immediates masked) of the state-object constructor,
//      TryHurt, the no-floor check and the martial query in the clone. Any miss: the character fails closed (one log
//      line), its mod's scripts never run for it, and the player plays the bare host;
//   2. state_replace (v0.23 C, decided here: a vtable copy, not SetFunction): the seat gets a 5-word state vtable in
//      the engine's guest block, words 0-2 the engine's thunks (enter, update, exit), words 3-4 copied from the
//      template's slot vtable (accepts no attack; resets the attack fields). Every slot gets an object with it: the
//      empty slots a new one (the clone's own allocator word, so teardown frees it; the clone's own constructor), a
//      slot with a native object (Simon's 37) has its object's vtable pointer replaced. No native state's functions or
//      vtable change, so a live native state (Soma's 39) is never touched;
//   3. the `command` kind: the clone's ctrl vtable word for the martial query points to the engine's thunk (only when
//      the mod has answers, or a native command's state is a script slot: Simon's weapon-skill command -> 37); it
//      answers from the mod's table, else "no command" for a command into a slot, else calls the stock function;
//   4. native_off clear_bits groups, move.* scales, the named motions (word 0 of the player's own motion table copy at
//      entity+0x74: the .opd animation index; word 1 = 2 for `"loop": true`, 0 for `"loop": false` or a new motion
//      without it, kept for a remap without it), then the engine's character_spawn.
// The voice cue (hod.mute_native_voice, per player object): each update, the clone's voice_cue vtable word points at
// the engine's voice thunk while any player of the seat is muted, else at its stock function (only when the word holds
// one of the two and the template's "silent" answer checks out); the thunk answers "no cue" for a muted player.
// A script state's enter writes its `motion` id to ctrl+584 before the handlers, on every copy.
// Every update after: native_off (pressed bits taken out of the input object before the game reads it; a next state
// a suppressed group would start, or a redirected one, becomes the template's target), the air-jump counter, the
// fallback (CH-2: a fallen mod's player in or entering a slot goes to the idle state), and state changes (exit of a
// script state the game left without calling exit, state_enter/state_exit/land).
// A remote copy's script-state enter runs its display handler with the owner's state record (bh_character.h): at
// once when the record came first (≤1 s before), else when it comes, or without args after 6 updates; never once the
// copy left that state. A record that comes after its display ran is dropped.
// The update thunk first runs the template's TryHurt and no-floor check, as every native state update does (spec
// question Q1): on either it zeroes body+336..348, calls the state's vt[4] and skips the script (TryHurt already
// called vt[2], the exit thunk). A script state with `air = true` skips only the no-floor check.
// vt[2] is also the game's motion-end call (ctrl entry 98, from the draw, every frame while ctrl+4 is set): the exit
// thunk runs the script's exit only inside the update thunk's own TryHurt call (the player marked with that thread's
// id under g_lk); any other call is a motion end: the state's optional motion_end(p), once per (state, motion) until
// ctrl+4 clears. Every other leave is the after-update's (ctrl+572 changed), or the enter thunk's (a script state
// entered over a script state the game left without the after-update seeing it: A -> B, or A -> A).
#pragma once
#include "charhost_tmpl.h"   // (already included by the engine: ::charhost)

namespace chg {   // (the guest half; inside features.h's namespace)
using namespace ::charhost;

// (the player's controller, its stats and state words: gcfacts.h's player_ctrl / player_ctrl_stats / player_ctrl_state,
//  _prev_state, _next_state)
static const uint32_t kJumpAt = 0x88, kLocalAt = 556, kNextArgAt = 588, kInputEntry = 271, kVelAt = 336;
static const uint32_t kHurtKindAt = 692;   // (ctrl: the hit's hurt kind 1-13, TryHurt's `lwz r11,692(r11)`; 0 no hit)
static const int kMaxHostPlayers = 16;

struct SeatClone {         // a seat's clone, checked once (under g_lk)
  uint32_t base;           // its image base (0: not checked yet)
  bool ok;
  uint32_t vt_copy;        // the slots' state vtable (guest block), 0 until made
  uint32_t input_off;      // ctrl entry 271's `lwz r3,N(r3)`: the input object's offset (0: unknown)
  bool command_said;       // the martial query word's refusal logged (each set-up checks the word again)
  volatile uint32_t id_vt; // base_id_sites: the ctrl vtable whose id word (entry 144) points at the char_id thunk (0:
                           // none); the id of a ctrl with this vtable is the seat (character_id, the thunk)
  bool id_said;            // the id word's install line logged (once per set-up that changed it)
  bool voice_ok;           // the voice cue word holds the stock function and the silent answer checks out
  bool start_ok;           // the template's start-motion function checks out in this clone (held rules call it)
  uint32_t setstate_stock; // the setState word's stock function, once checked (the word is re-checked each set-up:
                           //  a module image loaded again at the same base has the stock word back)
  int held_said;           // the set-up's held line: what was logged last (0 none, 1 installed, 2 refused, 3 none now)
  volatile LONG refusal_said[4];   // the thunk's first refusal per rule since the last install (bh::kMaxCharHeld)
  volatile LONG first_call_said;   // the thunk's first call since the last install was logged
  volatile LONG exit_said[3];      // the thunk's silent exits logged once each: 0 no stock, 1 not local, 2 no rules
  uint32_t word_said;      // the per-update check: the last foreign word value logged (0 none)
  uint32_t reinstalls;     // the per-update check: how often the word read stock again and was re-installed
  int nborrow;             // borrowed moves (spec v0.31) whose donor object the last set-up put in a slot
  volatile LONG remap_said;   // the setState thunk's first borrow remap logged
  volatile LONG hurt_said;    // the setState thunk's first TryHurt call since the last install logged (hurt_react)
  volatile LONG cmd_slot_said;   // the martial query thunk's first refusal of a native command into a slot logged
};
// ctrl vtable entry 86, setState(r3 ctrl, r4 state, r5 arg): both templates' stock code, word for word (no immediates
// that move with the base): `if (0 < r4 < 54) { ctrl+580 = r4; ctrl+588 = r5 }`
static const int kSetStateEntry = 86;
static const uint32_t kSetStateCode[7] = {0x2F040000, 0x4C990020, 0x2F040036, 0x4C980020, 0x90830244, 0x90A3024C, 0x4E800020};
static const uint32_t kCtrlProbeAt = 612;   // (a ctrl word the setState thunk checks is readable before it reads ctrl)
struct HostPlayer {
  uint32_t entity, ctrl;
  int seat;
  int index;
  bool spawned;
  int last_state;          // the state its last after-update saw (0: none yet)
  int in_slot;             // the script state's base id it entered (0: none)
  bool exit_done, need_enter;
  uint32_t hurt_tid;       // the thread inside the update thunk's TryHurt call (0: none): only that vt[2] call exits
  int me_state, me_motion; // the motion_end already run for (state, ctrl+584) while ctrl+4 stays set (0: none)
  int exit_pending, exit_to;   // (a script exit whose mod lock was busy: retried at the next after-update)
  int aj_count;            // air jumps since the last reset state (move.air_jumps_max)
  // the state record (remote copies, bh_character.h): the last one seen, and a display waiting for one
  bh::CharRecord rec;
  uint64_t rec_ms;         // when it came (0: none waiting)
  int await_base;          // a script state this remote copy entered with no record yet (0: none)
  int await_updates;       // after-updates since (6: display runs without args)
  // the held record (request 7c, bh_character.h char_held_send): this machine's player, what it sent
  int held_rule1;          // the rule (+1) its last held-1 record named (0: none, nothing to release)
  uint64_t held_sent_ms;   // that record's time (the keep-alive's base)
  uint8_t held_seq;        // the next record's sequence number
  uint64_t held_times[6];  // the last sends (at most kHeldPerSecond a second)
  // a remote copy: the last held record it took
  int got_rule;
  bool got_held;
  uint8_t got_seq;
  uint64_t got_ms;         // when it came (0: none)
  // a borrowed move (spec v0.31): the one whose fields are written now, and the host's values they replaced
  int borrow_on;           // its index + 1 (0: none)
  int borrow_state;        // its base state
  int nsaved;
  uint16_t saved_at[bh::kMaxBorrowFields];
  uint32_t saved_val[bh::kMaxBorrowFields];
};
static const uint64_t kRecFreshMs = 1000;   // a record older than this at the enter is not this enter's
static const int kRecWaitUpdates = 6;       // a display waits this many updates (~0.1 s) for its record
static const uint64_t kHeldKeepMs = 500;    // the held record's keep-alive while the hold lasts
static const uint64_t kHeldFreshMs = 1000;  // a copy keeps a held record this long (the fail-safe: the stock change after)
static const int kHeldPerSecond = 6;        // held records per player per second (a tap costs two: held 1, then 0)
static uint64_t g_ms_skew;                  // (the offline tests move the held record's clock with it)
static uint64_t held_ms() { return GetTickCount64() + g_ms_skew; }
static SRWLOCK g_lk = SRWLOCK_INIT;
static SeatClone g_seat[4];
static HostPlayer g_hp[kMaxHostPlayers];

static uint64_t code_sig(uint8_t* b, uint32_t a, int words) {   // (tools/charhost/template.py code_sig)
  uint64_t h = 0xCBF29CE484222325ull;
  for (int i = 0; i < words; i++) {
    uint32_t w = hubcore::rd(b, a + 4u * (uint32_t)i);
    if ((w >> 26) == 15) w &= 0xFFFF0000u;
    for (int s = 24; s >= 0; s -= 8) h = (h ^ ((w >> s) & 0xFF)) * 1099511628211ull;
  }
  return h;
}
static bool sig_ok(uint8_t* b, uint32_t base, const Sig& s) {
  return hubcore::block_ok(b, base + s.rva, (uint32_t)s.words * 4) && code_sig(b, base + s.rva, s.words) == s.sig;
}

// The seat whose id word was pointed at the char_id thunk, by its ctrl vtable (-1: none)
static int seat_of_id_vt(uint32_t vt) {
  for (int i = 0; vt && i < 4; i++)
    if (g_seat[i].id_vt == vt) return 12 + i;
  return -1;
}

// The character id: ctrl vtable entry 144's stub, `li r3,N; blr`, or the char_id thunk of a seat's clone (base_id_sites:
// the seat) (-1: neither)
static int character_id(uint8_t* b, uint32_t ctrl) {
  uint32_t vt = ctrl ? hubcore::rd(b, ctrl) : 0, fn = vt ? hubcore::rd(b, vt + 144 * 4) : 0;
  if (fn && fn == hub::thunk("behaviour", "char_id")) return seat_of_id_vt(vt);
  uint32_t w0 = fn ? hubcore::rd(b, fn) : 0, w1 = fn ? hubcore::rd(b, fn + 4) : 0;
  if ((w0 & 0xFFFF0000u) != 0x38600000u || w1 != 0x4E800020u) return -1;
  int id = (int16_t)(w0 & 0xFFFF);
  return id >= 0 && id < 64 ? id : -1;
}

// The template of an ordinary (base-game) player's module (the air_jumps modifier, features.h): the ctrl vtable sits
// at a template's vtable_rva in a 64 KB-aligned module whose state-object constructor and TryHurt match that
// template's fingerprints. nullptr for a host character's seat (ids 12-15; it has move.air_jumps_max) or a module no
// template matches. A small cache by vtable address (a module's base can change between stages: each new vtable is
// checked again; a full cache checks every time)
struct BaseTmplCache {
  uint32_t vt;
  const Template* t;   // (nullptr: checked, none matched)
};
static BaseTmplCache g_base_tmpl[16];
static SRWLOCK g_base_tmpl_lk = SRWLOCK_INIT;
static const Template* base_template(uint8_t* b, uint32_t ctrl) {
  uint32_t vt = ctrl && hubcore::block_ok(b, ctrl, 4) ? hubcore::rd(b, ctrl) : 0;
  if (!vt) return nullptr;
  int id = character_id(b, ctrl);
  if (id >= 12 && id <= 15) return nullptr;
  AcquireSRWLockShared(&g_base_tmpl_lk);
  const Template* hit = nullptr;
  bool seen = false;
  for (const auto& e : g_base_tmpl)
    if (e.vt == vt) hit = e.t, seen = true;
  ReleaseSRWLockShared(&g_base_tmpl_lk);
  if (seen) return hit;
  const char* code = "plain";
  for (int i = 0; i < kNumTemplates && !hit; i++) {
    const Template& t = kTemplates[i];
    uint32_t base = vt - t.vtable_rva;
    if (base & 0xFFFF) continue;
    if (sig_ok(b, base, t.ctor) && sig_ok(b, base, t.tryhurt)) {
      hit = &t;
      break;
    }
    // (the six modules the title update patches run their TU2 code: other rvas, the same data and vtable rva;
    //  kBaseTu2, gen_charhost.TU2. The plain fingerprints above stay for clones made from the plain module)
    for (int k = 0; k < kNumBaseTu2; k++)
      if (kBaseTu2[k].tmpl == i && sig_ok(b, base, kBaseTu2[k].ctor) && sig_ok(b, base, kBaseTu2[k].tryhurt)) {
        hit = &t, code = "TU2";
        break;
      }
  }
  bool stored = false;
  AcquireSRWLockExclusive(&g_base_tmpl_lk);
  for (auto& e : g_base_tmpl)
    if (!e.vt || e.vt == vt) {
      stored = !e.vt;
      e = {vt, hit};
      break;
    }
  ReleaseSRWLockExclusive(&g_base_tmpl_lk);
  if (stored) {   // (one line per new ctrl vtable; a full cache checks every time and says nothing)
    if (hit)
      logf("behaviour: player module (character %d, ctrl vtable %08X): base template %s (%s code)", id, (unsigned)vt,
           hit->name, code);
    else
      logf("behaviour: player module (character %d, ctrl vtable %08X): no base template matches: air_jumps, can_kick "
           "and air_backdash modifiers skip its players", id, (unsigned)vt);
  }
  return hit;
}

// The clone of seat s behind ctrl, checked against template t (under g_lk): false = fail closed
static bool seat_check(uint8_t* b, int s, uint32_t ctrl, const Template& t, char* why, size_t whyn) {
  SeatClone& sc = g_seat[s - 12];
  uint32_t vt = hubcore::rd(b, ctrl), base = vt - t.vtable_rva;
  if (sc.base == base) return sc.ok;
  sc = SeatClone{};
  sc.base = base;
  if (base & 0xFFFF) return snprintf(why, whyn, "its ctrl vtable %08X is not at the template's rva", (unsigned)vt), false;
  const Sig* sigs[] = {&t.ctor, &t.tryhurt, &t.nofloor, &t.command};
  static const char* const kNames[] = {"the state-object constructor", "TryHurt", "the no-floor check", "the martial query"};
  for (int i = 0; i < 4; i++)
    if (!sig_ok(b, base, *sigs[i]))
      return snprintf(why, whyn, "%s at %08X differs from host %s's", kNames[i], (unsigned)(base + sigs[i]->rva), t.name),
             false;
  if (!hubcore::block_ok(b, base + t.slot_vtable_rva, 20) || !hubcore::block_ok(b, base + t.alloc_word_rva, 4))
    return snprintf(why, whyn, "its slot vtable or allocator word can't be read"), false;
  uint32_t fn271 = hubcore::rd(b, vt + kInputEntry * 4), w0 = fn271 ? hubcore::rd(b, fn271) : 0;
  if ((w0 & 0xFFFF0000u) == 0x80630000u && hubcore::rd(b, fn271 + 4) == 0x4E800020u) sc.input_off = w0 & 0xFFFF;
  sc.voice_ok = t.voice_entry > 0 && t.voice_entry < t.vtable_entries &&
                hubcore::rd(b, vt + 4u * (uint32_t)t.voice_entry) == base + t.voice_stock_rva && sig_ok(b, base, t.voice_silent);
  sc.start_ok = t.start_motion.rva && sig_ok(b, base, t.start_motion);
  if (t.slot_accept.rva && !sig_ok(b, base, t.slot_accept))   // (else the script states would accept native attacks)
    return snprintf(why, whyn, "the slot accept answer at %08X differs from host %s's", (unsigned)(base + t.slot_accept.rva),
                    t.name), false;
  sc.ok = true;
  return true;
}

// `held` rules, borrow remaps and hurt_react: point the clone's setState word (ctrl vtable entry 86) at the thunk when
// the seat's character has any of them and the word holds the stock code (at every set-up); each outcome is logged
// once until it changes
static void held_install(uint8_t* b, int seat, const Template& t, SeatClone& sc) {
  bh::CharHeld hr[bh::kMaxCharHeld];
  int nh = bh::char_held(seat, hr, bh::kMaxCharHeld), declared = bh::char_held_declared(seat);
  int nr = bh::char_borrow_remaps(seat);   // (v0.31: a borrowed move's remap runs in the same thunk)
  bool hurt = bh::char_hurt_wanted(seat);   // (spec v0.44: TryHurt's reaction is chosen in the same thunk)
  uint32_t word = sc.base + t.vtable_rva + 4u * kSetStateEntry, fn = hubcore::rd(b, word),
           th = hub::thunk("behaviour", "char_setstate");
  if (nh <= 0 && nr <= 0 && !hurt) {
    if (declared && sc.held_said != 3)
      sc.held_said = 3, logf("behaviour: seat %d: setState rules: none now (the mod is off): setState word left", seat);
    return;
  }
  if (th && fn == th && sc.setstate_stock) return;   // (installed, and this image's stock function known)
  bool stock = fn && fn != th && hubcore::block_ok(b, fn, sizeof kSetStateCode);
  for (int k = 0; stock && k < 7; k++) stock = hubcore::rd(b, fn + 4u * (uint32_t)k) == kSetStateCode[k];
  if (stock && th) {
    sc.setstate_stock = fn;
    bool landed = hubcore::wr_image(b, word, th);   // (the image page is read-only: made writable for the store)
    uint32_t back = hubcore::rd(b, word);   // (the install line shows what is there)
    for (auto& r : sc.refusal_said) InterlockedExchange(&r, 0);
    InterlockedExchange(&sc.first_call_said, 0);
    InterlockedExchange(&sc.hurt_said, 0);
    sc.held_said = 1, sc.word_said = 0;
    logf("behaviour: seat %d: setState rules: %d held, hurt_react %s, setState word %08X -> thunk %08X (read back %08X, "
         "stock %08X)%s%s", seat, nh, hurt ? "on" : "off", (unsigned)word, (unsigned)th, (unsigned)back, (unsigned)fn,
         landed ? "" : ": the WRITE DID NOT LAND (page protection): setState rules can't run",
         sc.start_ok ? "" : ", no start-motion function: a bare motion write");
    if (nr > 0) logf("behaviour: borrow: seat %d: %d remap(s) through the setState thunk", seat, nr);
  } else if (sc.held_said != 2) {
    sc.held_said = 2;
    logf("behaviour: seat %d: the setState word is %08X, not host %s's%s: setState rules (held, remaps, hurt_react) off",
         seat, (unsigned)fn, t.name, th ? "" : " (no thunk)");
  }
}
// hurt_react (spec v0.44): is lr the return address of TryHurt's one setState call (TryHurt + kTryHurtRet) in template
// t's code? The recompiled bctrl sets ctx.lr to the module's own address (recomp_base: the id thunk relies on the same,
// gc::lr), and a clone at clone_base might report its own; TryHurt's plain or TU2 start (kBaseTu2) in either. Only the
// seat clones' setState words point at the thunk, so a base-game player's TryHurt never gets here
static bool tryhurt_call(const Template& t, uint32_t clone_base, uint32_t lr) {
  uint32_t rva[2] = {t.tryhurt.rva, 0};
  int ti = (int)(&t - ::charhost::kTemplates);
  for (int k = 0; k < ::charhost::kNumBaseTu2; k++)
    if (::charhost::kBaseTu2[k].tmpl == ti) rva[1] = ::charhost::kBaseTu2[k].tryhurt.rva;
  for (uint32_t r : rva)
    if (r && (lr == t.recomp_base + r + ::charhost::kTryHurtRet || (clone_base && lr == clone_base + r + ::charhost::kTryHurtRet)))
      return true;
  return false;
}

// The setState word points at the thunk (the release check and the thunk run only then). Checked at every update of
// the seat's local player, as the voice word is: a word that reads the stock function again (the module image written
// again after the set-up) while the seat has rules is re-installed and logged (the first time, then at each power of
// two of the count); any other value is logged once per value and the rules are off for that update.
static bool held_on(uint8_t* b, int seat, const Template& t) {
  SeatClone& sc = g_seat[seat - 12];
  if (!sc.setstate_stock || !sc.base) return false;
  uint32_t th = hub::thunk("behaviour", "char_setstate"), word = sc.base + t.vtable_rva + 4u * kSetStateEntry;
  if (!th) return false;
  uint32_t cur = hubcore::rd(b, word);
  if (cur == th) return true;
  bh::CharHeld hr[bh::kMaxCharHeld];
  if (bh::char_held(seat, hr, bh::kMaxCharHeld) <= 0 && bh::char_borrow_remaps(seat) <= 0 && !bh::char_hurt_wanted(seat))
    return false;   // (no rules now: the word is left as it is)
  if (cur == sc.setstate_stock) {
    hubcore::wr_image(b, word, th);
    uint32_t back = hubcore::rd(b, word);
    uint32_t n = ++sc.reinstalls;
    if (!(n & (n - 1))) {   // (the thunk's first-call and refusal lines anew only with a logged re-install: no per-frame lines)
      for (auto& r : sc.refusal_said) InterlockedExchange(&r, 0);
      InterlockedExchange(&sc.first_call_said, 0);
      InterlockedExchange(&sc.hurt_said, 0);
      logf("behaviour: seat %d: setState word %08X reads %08X (stock), not thunk %08X: re-installed (read back %08X; "
           "%u time(s) for this image)", seat, (unsigned)word, (unsigned)cur, (unsigned)th, (unsigned)back, (unsigned)n);
    }
    return back == th;
  }
  if (sc.word_said != cur) {
    sc.word_said = cur;
    logf("behaviour: seat %d: setState word %08X reads %08X, neither thunk %08X nor stock %08X: setState rules off", seat,
         (unsigned)word, (unsigned)cur, (unsigned)th, (unsigned)sc.setstate_stock);
  }
  return false;
}

// A record is live while its entity is still a player object holding its ctrl (player objects come and go per stage;
// a gone one's record is reused)
static bool rec_live(uint8_t* b, const HostPlayer& p) {
  return p.entity && gc::is_player(b, p.entity) && gc::get(b, gc::F::player_ctrl, p.entity) == p.ctrl;
}
static HostPlayer* player_rec(uint8_t* b, uint32_t entity, bool make) {
  HostPlayer *free_one = nullptr, *stale = nullptr;
  for (auto& p : g_hp) {
    if (p.entity == entity) return &p;
    if (!p.entity && !free_one) free_one = &p;
    if (p.entity && !stale && p.ctrl && !rec_live(b, p)) stale = &p;
  }
  if (!free_one) free_one = stale;
  if (!make || !free_one) return nullptr;
  *free_one = HostPlayer{};
  free_one->entity = entity;
  return free_one;
}
static HostPlayer* player_by_ctrl(uint8_t* b, uint32_t ctrl) {
  for (auto& p : g_hp)
    if (p.entity && p.ctrl == ctrl && rec_live(b, p)) return &p;
  return nullptr;
}
// A remote copy's fresh held record (held 1, at most kHeldFreshMs old): its rule index, else -1
static int held_got(uint8_t* b, uint32_t ctrl) {
  int k = -1;
  AcquireSRWLockShared(&g_lk);
  uint64_t now = held_ms();   // (read under the lock: a record stored meanwhile is never newer than now)
  if (HostPlayer* p = player_by_ctrl(b, ctrl))
    if (p->got_ms && p->got_held && now - p->got_ms <= kHeldFreshMs) k = p->got_rule;
  ReleaseSRWLockShared(&g_lk);
  return k;
}

// The engine's guest block "behaviour-charhost": the 4 seats' slot vtables (32 bytes each), then the borrowed moves'
// vtable copies (spec v0.31: kBorrowVtBytes per seat and borrow, borrow_one)
static const uint32_t kBorrowVtAt = 4 * 32, kBorrowVtBytes = 48, kBorrowVtWords = 10, kBorrowVtOrig = 40;
static const uint32_t kBlockBytes = kBorrowVtAt + 4u * (uint32_t)bh::kMaxCharBorrows * kBorrowVtBytes;

// The slots' objects and their vtable (the first update of a player object); false: the character fails closed. The
// slots in `skip` (a bit per slot index: the borrowed moves' objects, put there by borrow_setup) are left alone.
static bool make_slots(void* c, uint8_t* b, const Template& t, SeatClone& sc, uint32_t ctrl, uint32_t th_enter,
                       uint32_t th_update, uint32_t th_exit, uint32_t skip, char* why, size_t whyn) {
  if (!sc.vt_copy) {
    uint32_t blk = hub::block("behaviour-charhost", kBlockBytes, c, b);
    if (!blk || blk == hub::kRefused) return snprintf(why, whyn, "no guest memory for the slot vtable"), false;
    int s = (int)(&sc - g_seat);
    uint32_t v = blk + 32u * (uint32_t)s, tv = sc.base + t.slot_vtable_rva;
    hubcore::wr(b, v, th_enter);
    hubcore::wr(b, v + 4, th_update);
    hubcore::wr(b, v + 8, th_exit);
    hubcore::wr(b, v + 12, t.slot_accept.rva ? sc.base + t.slot_accept.rva : hubcore::rd(b, tv + 12));   // (accept)
    hubcore::wr(b, v + 16, hubcore::rd(b, tv + 16));
    sc.vt_copy = v;
  }
  uint32_t alloc = hubcore::rd(b, sc.base + t.alloc_word_rva);
  for (int i = 0; i < t.nslots; i++) {
    if (skip >> i & 1) continue;
    int st = t.slots[i];
    uint32_t at = ctrl + kStatesAt + 4u * (uint32_t)st, obj = hubcore::rd(b, at);
    if (obj) {   // (a native object: its vtable is the template's slot vtable, or ours already)
      uint32_t ov = hubcore::rd(b, obj);
      if (ov == sc.vt_copy) continue;
      if (ov != sc.base + t.slot_vtable_rva)
        return snprintf(why, whyn, "state %d's object has vtable %08X, not the template's", st, (unsigned)ov), false;
      hubcore::wr(b, obj, sc.vt_copy);
      continue;
    }
    if (!in_list(t.made, t.nmade, st)) continue;
    uint64_t args[2] = {t.slot_size, 0}, r3 = 0;
    if (!alloc || !hub::call(c, b, alloc, args, 1, &r3) || !(uint32_t)r3 ||
        !hubcore::block_ok(b, (uint32_t)r3, t.slot_size))
      return snprintf(why, whyn, "the clone's allocator gave no object for state %d", st), false;
    obj = (uint32_t)r3;
    args[0] = obj, args[1] = ctrl;
    if (!hub::call(c, b, sc.base + t.ctor.rva, args, 2)) return snprintf(why, whyn, "the constructor did not run"), false;
    hubcore::wr(b, obj, sc.vt_copy);
    hubcore::wr(b, at, obj);
  }
  return true;
}

// ---- borrowed moves (spec v0.31, CHARACTER_PARTS_DESIGN.md §9) ----------------------------------------------------------
// A borrow runs another player module's native state in one of the host's script slots: the donor module is loaded
// through the game's own loader, the donor's state object is built for the host's ctrl the way the donor's init builds
// it (charhost_borrow.h, read from the module's code: size, constructor, the init's own stores, vtable) and put in the
// slot. Its vtable is a per-seat copy of the donor's whose enter / exit words are the engine's thunks (the borrow's ctrl
// fields, then the donor's own function). Nothing per character is compiled in: the module, its state and the fields
// come from the mod's data and the generated tables.
// The game's loader, not per character (exe): the character table (808-byte records: +0 the id, +5 the module's path),
// XexLoadImage's wrapper (r3 path, r4 min version -> the handle, 0 failed), the export lookup (r3 handle, r4 ordinal;
// export 1 = a player module's factory), XexUnloadImage's wrapper (r3 handle), and the allocator / free pair every
// module's factory stores in its allocator words (stage start's 8245BD98 does the same).
// Unload: never at stage end. The donor's objects sit in the host's ctrl until the game's teardown frees them (the host
// clone's teardown, entry 5, frees all 54 slots through its free word: no donor code runs), and stage_end fires before
// the game's own leave, while the players may still update. So each donor module is loaded once per game session (its
// handle kept per template: later stages, seats and borrows reuse it; one reference, never a second load) and stays
// loaded; the unload wrapper only drops a reference that this code took when the image then fails its checks.
static const uint32_t kCharRecBytes = 808, kLoadImage = 0x826565F0, kGetExport = 0x82656568,
                      kUnloadImage = 0x82656530, kGameAlloc = 0x82441500, kGameFree = 0x8245BE70;
struct DonorModule {
  uint32_t handle;         // our reference's handle (0: not loaded by this code)
  uint32_t factory_obj;    // the ctrl the factory made when it ran here (kept: one per module per session)
  int tu2;                 // the kBaseTu2 row when the image runs the title update's code (-1: the plain code)
};
static DonorModule g_donor[kNumTemplates];
static SRWLOCK g_donor_lk = SRWLOCK_INIT;   // (one loader call at a time; only the set-up takes it)
static volatile uint32_t g_borrow_vt0;      // the guest block's first borrow vtable copy (0: none made yet)

// The donor image at base: -1 the template's plain code, k >= 0 the title update's code (kBaseTu2 row k: the six base
// modules the game loads with their .dllp applied, whose functions sit at other rvas; data and vtables keep theirs),
// -2 neither
static int donor_image_code(uint8_t* b, const Template& dt, uint32_t base) {
  if (!hubcore::block_ok(b, base + dt.alloc_word_rva, 8)) return -2;
  if (sig_ok(b, base, dt.ctor) && sig_ok(b, base, dt.tryhurt)) return -1;
  for (int k = 0; k < kNumBaseTu2; k++)
    if (&kTemplates[kBaseTu2[k].tmpl] == &dt && sig_ok(b, base, kBaseTu2[k].ctor) && sig_ok(b, base, kBaseTu2[k].tryhurt))
      return k;
  return -2;
}
// The donor state's constructor rva in the image's code (charhost_borrow.h reads the plain modules): the template's
// state-object constructor moves to its TU2 start; any other constructor's TU2 start isn't known (0: refuse)
static uint32_t donor_ctor_rva(const Template& dt, const BorrowState& bs, int tu2) {
  if (tu2 < 0) return bs.ctor_rva;
  return bs.ctor_rva == dt.ctor.rva ? kBaseTu2[tu2].ctor.rva : 0;
}
// The donor module loaded (or already loaded by this code), its image checked at the template's base; false and *why
static bool donor_load(void* c, uint8_t* b, int d, char* why, size_t whyn) {
  const Template& dt = kTemplates[d];
  const BorrowModule* bm = borrow_module(dt.name);
  if (!bm) return snprintf(why, whyn, "no module data for %s", dt.name), false;
  AcquireSRWLockExclusive(&g_donor_lk);
  DonorModule& dm = g_donor[d];
  bool ok = false;
  if (dm.handle) {   // (loaded earlier: the image is still ours, at its base)
    ok = donor_image_code(b, dt, bm->image_base) == dm.tu2 && hubcore::rd(b, bm->image_base + dt.alloc_word_rva);
    if (!ok) snprintf(why, whyn, "module %s (handle %08X) no longer checks out at %08X", dt.name, (unsigned)dm.handle,
                      (unsigned)bm->image_base);
    ReleaseSRWLockExclusive(&g_donor_lk);
    return ok;
  }
  uint32_t tab = gc::global(b, gc::G::char_table), path = 0;
  uint32_t rb = tab && hubcore::block_ok(b, tab, 12) ? hubcore::rd(b, tab + 4) : 0, re = rb ? hubcore::rd(b, tab + 8) : 0;
  for (uint32_t r = rb; r && r + kCharRecBytes <= re && r < rb + kCharRecBytes * 64 && !path; r += kCharRecBytes)
    if (hubcore::block_ok(b, r, kCharRecBytes) && hubcore::rd(b, r) == (uint32_t)dt.base_id) path = r + 5;
  char ps[64] = {};
  for (int i = 0; path && i < 63; i++)
    if (!(ps[i] = (char)hubcore::rd8(b, path + (uint32_t)i))) break;
  uint64_t a[2] = {path, 0}, h = 0, ex = 0, obj = 0;
  int code = -2;
  if (!path) {
    snprintf(why, whyn, "no character table record for %s (id %d)", dt.name, dt.base_id);
  } else if (!hub::call(c, b, kLoadImage, a, 2, &h) || !(uint32_t)h) {
    snprintf(why, whyn, "the game's loader did not load '%s' (is its DLC installed?)", ps);
  } else if ((code = donor_image_code(b, dt, bm->image_base)) == -2) {
    snprintf(why, whyn, "'%s' loaded (handle %08X), but its code at %08X is not template %s's (plain or TU2)", ps,
             (unsigned)h, (unsigned)bm->image_base, dt.name);
  } else {
    uint32_t aw = hubcore::rd(b, bm->image_base + dt.alloc_word_rva);
    if (!aw) {   // (no player of it in the game yet: its factory stores the allocator words, as at stage start)
      a[0] = (uint32_t)h, a[1] = 1;
      if (hub::call(c, b, kGetExport, a, 2, &ex) && (uint32_t)ex) {
        a[0] = kGameAlloc, a[1] = kGameFree;
        if (hub::call(c, b, (uint32_t)ex, a, 2, &obj)) dm.factory_obj = (uint32_t)obj;
      }
      aw = hubcore::rd(b, bm->image_base + dt.alloc_word_rva);
    }
    if (!aw) snprintf(why, whyn, "'%s': its factory (export 1 %08X) set no allocator word", ps, (unsigned)ex);
    else ok = true;
  }
  if (ok) {
    dm.handle = (uint32_t)h, dm.tu2 = code;
    logf("behaviour: borrow: loaded '%s' (%s, handle %08X, image %08X, %s code%s)", ps, dt.name, (unsigned)h,
         (unsigned)bm->image_base, code >= 0 ? "TU2" : "plain", dm.factory_obj ? ", its factory ran" : "");
  } else if ((uint32_t)h) {   // (our reference dropped: the image stays only if the game holds one)
    a[0] = (uint32_t)h;
    hub::call(c, b, kUnloadImage, a, 1);
  }
  ReleaseSRWLockExclusive(&g_donor_lk);
  return ok;
}
// One borrow (seat's borrow i, in host slot index bo.slot) built for ctrl; true: its object is in the slot (made now, or
// by an earlier set-up of the same ctrl). False and *why: refused (the slot is the engine's empty script state)
static bool borrow_one(void* c, uint8_t* b, int seat, const Template& t, SeatClone& sc, uint32_t ctrl, int i,
                       const bh::CharBorrow& bo, uint32_t blk, uint32_t th_enter, uint32_t th_exit, char* why, size_t whyn) {
  const Template& dt = kTemplates[bo.donor];
  const BorrowModule *hm = borrow_module(t.name), *dm = borrow_module(dt.name);
  const BorrowState* bs = dm ? borrow_state(*dm, bo.state) : nullptr;
  if (!th_enter || !th_exit) return snprintf(why, whyn, "the engine's borrow thunks were not made"), false;
  if (!blk || blk == hub::kRefused) return snprintf(why, whyn, "no guest memory for its vtable"), false;
  if (!hm || !bs) return snprintf(why, whyn, "no construction data for it"), false;
  if (bs->why) return snprintf(why, whyn, "its construction could not be read from the module (%s)", bs->why), false;
  if (bs->tail && strcmp(dt.name, t.name)) {   // (the ctrl past the common 840 bytes is each module's own)
    if (bs->tail + 1u > hm->ctrl_size)
      return snprintf(why, whyn, "its code uses ctrl+0x%X, past host %s's %u-byte ctrl", (unsigned)bs->tail, t.name,
                      (unsigned)hm->ctrl_size), false;
    return snprintf(why, whyn, "its code uses ctrl+0x%X, which is host %s's own private field", (unsigned)bs->tail,
                    t.name), false;
  }
  for (int k = 0; k < bo.nfields; k++)
    if (bo.field_at[k] + 4u > hm->ctrl_size)
      return snprintf(why, whyn, "field 0x%X is past host %s's %u-byte ctrl", (unsigned)bo.field_at[k], t.name,
                      (unsigned)hm->ctrl_size), false;
  int st = t.slots[bo.slot];
  uint32_t at = ctrl + kStatesAt + 4u * (uint32_t)st, cur = hubcore::rd(b, at),
           vtc = blk + kBorrowVtAt + ((uint32_t)(seat - 12) * (uint32_t)bh::kMaxCharBorrows + (uint32_t)i) * kBorrowVtBytes;
  if (cur && hubcore::block_ok(b, cur, 8) && hubcore::rd(b, cur) == vtc) return true;   // (this ctrl's earlier set-up)
  if (cur)
    return snprintf(why, whyn, "state %d's slot already holds an object (vtable %08X)", st,
                    (unsigned)(hubcore::block_ok(b, cur, 4) ? hubcore::rd(b, cur) : 0)), false;
  if (!donor_load(c, b, bo.donor, why, whyn)) return false;
  uint32_t dbase = dm->image_base, dvt = dbase + bs->vtable_rva, ctor = donor_ctor_rva(dt, *bs, g_donor[bo.donor].tu2);
  if (!ctor)
    return snprintf(why, whyn, "its constructor (plain rva %X) has no known address in %s's title-update code",
                    (unsigned)bs->ctor_rva, dt.name), false;
  if (!hubcore::block_ok(b, dvt, 4 * kBorrowVtWords)) return snprintf(why, whyn, "its vtable %08X is not readable", (unsigned)dvt), false;
  for (uint32_t j = 0; j < 3; j++) {
    uint32_t w = hubcore::rd(b, dvt + 4 * j);
    if (w < dbase + 0x10000 || w >= dbase + 0x100000)
      return snprintf(why, whyn, "its vtable %08X word %u (%08X) is not the module's code", (unsigned)dvt, (unsigned)j,
                      (unsigned)w), false;
  }
  uint32_t aw = hubcore::rd(b, dbase + dt.alloc_word_rva), hw = hubcore::rd(b, sc.base + t.alloc_word_rva);
  if (!aw || aw != hw)   // (the host's teardown frees every slot through the host clone's free word)
    return snprintf(why, whyn, "its allocator %08X is not the host clone's %08X", (unsigned)aw, (unsigned)hw), false;
  for (uint32_t j = 0; j < kBorrowVtWords; j++) hubcore::wr(b, vtc + 4 * j, hubcore::rd(b, dvt + 4 * j));
  hubcore::wr(b, vtc, th_enter);
  hubcore::wr(b, vtc + 8, th_exit);
  hubcore::wr(b, vtc + kBorrowVtOrig, dvt);   // (the thunks call the donor's own enter / exit through it)
  g_borrow_vt0 = blk + kBorrowVtAt;
  uint64_t args[2] = {bs->size, 0}, r3 = 0;
  if (!hub::call(c, b, aw, args, 1, &r3) || !(uint32_t)r3 || !hubcore::block_ok(b, (uint32_t)r3, bs->size))
    return snprintf(why, whyn, "the allocator gave no %u-byte object", (unsigned)bs->size), false;
  uint32_t obj = (uint32_t)r3;
  for (uint32_t k = 0; k < bs->size; k++) hubcore::wr8(b, obj + k, 0);   // (the game's heap doesn't zero)
  args[0] = obj, args[1] = ctrl;
  if (!hub::call(c, b, dbase + ctor, args, 2)) {
    args[0] = obj;
    hub::call(c, b, kGameFree, args, 1);
    return snprintf(why, whyn, "its constructor %08X did not run", (unsigned)(dbase + ctor)), false;
  }
  for (int k = 0; k < bs->nstores; k++) {   // (the donor init's own stores after the constructor)
    const BorrowStore& s = bs->stores[k];
    uint32_t v = s.kind == 1 ? ctrl : s.val;
    if (s.bytes == 4) hubcore::wr(b, obj + s.off, v);
    else if (s.bytes == 2) hubcore::wr16(b, obj + s.off, (uint16_t)v);
    else hubcore::wr8(b, obj + s.off, (uint8_t)v);
  }
  hubcore::wr(b, obj, vtc);
  hubcore::wr(b, at, obj);
  return true;
}
// The seat's borrowed moves at a set-up, before make_slots; returns the slot indices filled (make_slots leaves those
// alone; a refused borrow's slot gets the engine's empty script state, whose enter goes to idle). Logs each outcome.
static uint32_t borrow_setup(void* c, uint8_t* b, int seat, const Template& t, SeatClone& sc, uint32_t ctrl) {
  bh::CharBorrow bo[bh::kMaxCharBorrows];
  int n = bh::char_borrows(seat, bo, bh::kMaxCharBorrows);
  sc.nborrow = 0;
  if (n <= 0) return 0;
  uint32_t te = hub::thunk("behaviour", "char_borrow_enter"), tx = hub::thunk("behaviour", "char_borrow_exit"),
           blk = hub::block("behaviour-charhost", kBlockBytes, c, b), filled = 0;
  for (int i = 0; i < n; i++) {
    char why[200] = {};
    const char* dn = kTemplates[bo[i].donor].name;
    int st = t.slots[bo[i].slot];
    if (borrow_one(c, b, seat, t, sc, ctrl, i, bo[i], blk, te, tx, why, sizeof why)) {
      filled |= 1u << bo[i].slot, sc.nborrow++;
      logf("behaviour: borrow: seat %d: %s state %d in slot %d (fields %d, remaps %d)", seat, dn, (int)bo[i].state, st,
           bo[i].nfields, bo[i].nremap);
    } else {
      logf("behaviour: borrow: seat %d: '%s' (%s state %d in slot %d) refused: %s", seat, bo[i].name, dn,
           (int)bo[i].state, st, why);
    }
  }
  return filled;
}
// The borrowed move's ctrl fields: written at its enter (the host's values saved once, at the first enter since the
// last restore), put back once the player has left its state. Under g_lk.
static void borrow_fields_off(uint8_t* b, HostPlayer& hp) {
  for (int k = 0; k < hp.nsaved; k++) hubcore::wr(b, hp.ctrl + hp.saved_at[k], hp.saved_val[k]);
  hp.borrow_on = 0, hp.borrow_state = 0, hp.nsaved = 0;
}
static void borrow_fields_on(uint8_t* b, uint32_t ctrl, const bh::CharBorrow& bo, int i, int st) {
  if (bo.nfields <= 0) return;
  AcquireSRWLockExclusive(&g_lk);
  if (HostPlayer* hp = player_by_ctrl(b, ctrl)) {
    if (hp->borrow_on && hp->borrow_on != i + 1) borrow_fields_off(b, *hp);   // (another borrow's: its host values back)
    if (!hp->borrow_on) {
      hp->nsaved = bo.nfields;
      for (int k = 0; k < bo.nfields; k++)
        hp->saved_at[k] = bo.field_at[k], hp->saved_val[k] = hubcore::rd(b, ctrl + bo.field_at[k]);
    }
    hp->borrow_on = i + 1, hp->borrow_state = st;
    for (int k = 0; k < bo.nfields; k++) hubcore::wr(b, ctrl + bo.field_at[k], bo.field_val[k]);
  }
  ReleaseSRWLockExclusive(&g_lk);
}
// A borrowed weapon attack's enter on this machine's player (the borrow's "attack": kind 0 / 1): the exe's attack
// record started as its own attack input does once the ctrl took the attack (TryAttack 82450860, after ctrl entry 112):
// player+2476 = kind, the attack direction (82451610), +2736 = kind, +2728 = 1, +2496 = 0 (not a combo). The record
// is what the game's weapon swing runs from (82450FA8: the swing's hit record at +2480-2492 renewed at the state's
// phase 1, the weapon object; ended at phase 3 by the donor's own reset) and what keeps the attack from being cancelled
// (824470B8: the ctrl's lock, entry 113, set while +2476 is not 6). Without it the borrowed swing ends after a few
// frames and its hits count as the last real attack's (CHARACTER_PARTS_DESIGN.md §9.5). Remote copies get +2476 from
// the owner's PAMA record (824626F0), as for the game's own attacks.
static const uint32_t kAtkKindAt = 2476, kAtkComboAt = 2496, kAtkSentAt = 2728, kAtkKind2At = 2736,
                      kAtkDirFn = 0x82451610;
static void borrow_attack_start(void* c, uint8_t* b, uint32_t ctrl, int kind) {
  if (kind < 0 || kind > 1 || hubcore::rd(b, ctrl + kLocalAt) != 1) return;
  uint32_t p = 0;
  AcquireSRWLockShared(&g_lk);
  if (HostPlayer* hp = player_by_ctrl(b, ctrl)) p = hp->entity;
  ReleaseSRWLockShared(&g_lk);
  if (!p || !hubcore::block_ok(b, p + kAtkKind2At, 4) || gc::get(b, gc::F::player_ctrl, p) != ctrl) return;
  hubcore::wr(b, p + kAtkKindAt, (uint32_t)kind);
  uint64_t a[1] = {p};
  hub::call(c, b, kAtkDirFn, a, 1);
  hubcore::wr(b, p + kAtkKind2At, (uint32_t)kind);
  hubcore::wr(b, p + kAtkSentAt, 1);
  hubcore::wr(b, p + kAtkComboAt, 0);
}
// The player left the borrowed state (ctrl+572 is another state, or another one is asked for at ctrl+580): the host's
// values back. Under g_lk.
static void borrow_fields_left_locked(uint8_t* b, HostPlayer& hp) {
  if (!hp.borrow_on || !hubcore::block_ok(b, gc::addr_of(b, gc::F::player_ctrl_next_state, hp.ctrl), 4)) return;
  int cur = (int)gc::get(b, gc::F::player_ctrl_state, hp.ctrl), next = (int)gc::get(b, gc::F::player_ctrl_next_state, hp.ctrl);
  if (cur != hp.borrow_state || (next && next != hp.borrow_state)) borrow_fields_off(b, hp);
}
static void borrow_fields_left(uint8_t* b, uint32_t ctrl) {
  AcquireSRWLockExclusive(&g_lk);
  if (HostPlayer* hp = player_by_ctrl(b, ctrl)) borrow_fields_left_locked(b, *hp);
  ReleaseSRWLockExclusive(&g_lk);
}

// The state a native command starts, when that state is one of the template's script slots (T-api-script-only-states,
// 2026-12-07): the module's command list (ctrl+332, count ctrl+340, init's) and the state per command (ctrl+336, a u32
// table): ctrl entry 89 stores (ctrl+336)[command] as the request (ctrl+356) and the starter (Simon rva 0x1D610, in the
// neutral states' updates) enters it and pays the cost. Simon's one command (table rva 0x2648 = 37) is his weapon skill
// (the matcher's type 9 through 82451CB0: the equipped weapon's skill), so on a host seat it started the mod's first
// script state. 0: the command starts no slot (or the tables can't be read).
static int command_slot(uint8_t* b, const Template& t, uint32_t ctrl, int32_t cmd) {
  if (!ctrl || cmd < 0 || cmd >= 64 || !hubcore::block_ok(b, ctrl + 336, 8)) return 0;
  uint32_t table = hubcore::rd(b, ctrl + 336), count = hubcore::rd(b, ctrl + 340);
  if (!table || (uint32_t)cmd >= count || !hubcore::block_ok(b, table + 4u * (uint32_t)cmd, 4)) return 0;
  int st = (int)hubcore::rd(b, table + 4u * (uint32_t)cmd);
  return slot_index(t, st) >= 0 ? st : 0;
}
static bool commands_reach_slot(uint8_t* b, const Template& t, uint32_t ctrl) {
  for (int k = 0; k < 64; k++)
    if (command_slot(b, t, ctrl, k)) return true;
  return false;
}

}  // namespace chg

// ---- features.h's side: the bridge fields, the per-update work, the thunks ----------------------------------------------

// A host player's field object (FieldObj) from the player object
static uint32_t charhost_obj(uint8_t* b, uint32_t p, int obj) {
  uint32_t ctrl = gc::get(b, gc::F::player_ctrl, p);
  switch (obj) {
    case ::charhost::FO_ENTITY: return p;
    case ::charhost::FO_CTRL: return ctrl;
    case ::charhost::FO_BODY: return ctrl ? gc::get(b, gc::F::player_ctrl_stats, ctrl) : 0;
    case ::charhost::FO_JUMP: return ctrl ? gc::rd(b, ctrl + chg::kJumpAt) : 0;
    default: return 0;
  }
}
static bool behaviour_host_rd(uint8_t* b, uint32_t p, int obj, uint32_t off, int type, double* out) {
  uint32_t o = charhost_obj(b, p, obj), a = o + off;
  if (!o || !hubcore::block_ok(b, a & ~3u, 4)) return false;
  switch (type) {
    case ::charhost::FT_I32: return *out = (double)(int32_t)gc::rd(b, a), true;
    case ::charhost::FT_U32: return *out = (double)gc::rd(b, a), true;
    case ::charhost::FT_U8: return *out = (double)hubcore::rd8(b, a), true;
    case ::charhost::FT_F32: {
      float f = gc::rdf(b, a);
      return std::isfinite(f) && (*out = f, true);
    }
    default: return false;
  }
}
static bool behaviour_host_wr(uint8_t* b, uint32_t p, int obj, uint32_t off, int type, double v) {
  uint32_t o = charhost_obj(b, p, obj), a = o + off;
  if (!o || !hubcore::block_ok(b, a & ~3u, 4) || !std::isfinite(v)) return false;
  switch (type) {
    case ::charhost::FT_I32: gc::wr(b, a, (uint32_t)(int32_t)v); return true;
    case ::charhost::FT_U32: gc::wr(b, a, (uint32_t)v); return true;
    case ::charhost::FT_U8: hubcore::wr8(b, a, (uint8_t)v); return true;
    case ::charhost::FT_F32: gc::wrf(b, a, (float)v); return true;
    default: return false;
  }
}

static void charhost_idle(uint8_t* b, uint32_t ctrl, const ::charhost::Template& t) {
  gc::set(b, gc::F::player_ctrl_next_state, ctrl, 0, (uint32_t)t.idle);
  gc::wr(b, ctrl + chg::kNextArgAt, 0);
}
static bool charhost_local(uint8_t* b, uint32_t ctrl) { return gc::rd(b, ctrl + chg::kLocalAt) == 1; }

// The held record (request 7c), this machine's player p at its update: want = the rule whose hold it is in now (-1
// none). Held 1 when a hold starts (or moves to another rule) and every kHeldKeepMs while it lasts; held 0 once when
// it ends (retried each update while the pacing or the game call refuses, until the copies' own fail-safe has run).
static void charhost_held_out(void* c, uint8_t* b, uint32_t p, int seat, int want) {
  if (want < 0 && !bh::char_held_declared(seat)) return;   // (a character without held rules: nothing to send)
  AcquireSRWLockExclusive(&chg::g_lk);
  uint64_t now = chg::held_ms();
  chg::HostPlayer* hp = chg::player_rec(b, p, false);
  int was = hp ? hp->held_rule1 - 1 : -1, rule = -1, slot = 0;
  bool send = false, on = false;
  uint8_t seq = 0;
  if (hp) {
    if (want >= 0 && (want != was || now - hp->held_sent_ms >= chg::kHeldKeepMs)) send = on = true, rule = want;
    else if (want < 0 && was >= 0) {
      if (now - hp->held_sent_ms > chg::kHeldFreshMs) hp->held_rule1 = 0;   // (the copies have let go by themselves)
      else send = true, rule = was;
    }
    for (int i = 1; i < chg::kHeldPerSecond; i++)
      if (hp->held_times[i] < hp->held_times[slot]) slot = i;   // (the oldest of the last sends)
    if (send && hp->held_times[slot] && now - hp->held_times[slot] < 1000) send = false;
    seq = hp->held_seq;
  }
  ReleaseSRWLockExclusive(&chg::g_lk);
  if (!send) return;
  bool sent;
  {
    bh::GameScope scope(c, b);
    sent = bh::char_held_send(seat, p, rule, on, seq);
  }
  if (!sent) return;
  AcquireSRWLockExclusive(&chg::g_lk);
  if ((hp = chg::player_rec(b, p, false))) {
    hp->held_times[slot] = now ? now : 1, hp->held_seq = (uint8_t)(seq + 1);
    if (on) hp->held_rule1 = rule + 1, hp->held_sent_ms = now;
    else hp->held_rule1 = 0;
  }
  ReleaseSRWLockExclusive(&chg::g_lk);
}
// A remote copy at its update (request 7c): in a rule's state playing the rule's motion with nothing asked for, it keeps
// going while the owner's held record is fresh and lets go (the rule's release, as the owner's let-go) otherwise: a
// lost release or a stale record ends the spin, at worst early, never one that goes on for ever
static void charhost_held_copy(uint8_t* b, uint32_t ctrl, int seat) {
  bh::CharHeld hr[bh::kMaxCharHeld];
  int nh = bh::char_held(seat, hr, bh::kMaxCharHeld);
  if (nh <= 0 || !hubcore::block_ok(b, ctrl + chg::kNextArgAt, 4)) return;
  int next = (int)gc::get(b, gc::F::player_ctrl_next_state, ctrl), cur = (int)gc::get(b, gc::F::player_ctrl_state, ctrl),
      mo = (int)gc::rd(b, ctrl + ::charhost::kMotionAt), got = chg::held_got(b, ctrl);
  for (int k = 0; k < nh && !next; k++) {
    if (cur != hr[k].state || mo != hr[k].motion) continue;
    if (got == k) {
      if (hr[k].phase_at) gc::wr(b, ctrl + hr[k].phase_at, (uint32_t)hr[k].phase_held);
    } else {
      gc::set(b, gc::F::player_ctrl_next_state, ctrl, 0, (uint32_t)hr[k].release), gc::wr(b, ctrl + chg::kNextArgAt, 0);
      if (hr[k].phase_at) gc::wr(b, ctrl + hr[k].phase_at, (uint32_t)hr[k].phase_release);
      next = hr[k].release;
    }
  }
}
// The spawn-event hook saw an engine held record (kind 11 / sub 1, r9 0, r10 a mod tag) on player p: a remote host
// copy keeps it when it is newer than the last one (the sequence number; any record once the last is stale)
static void charhost_held_record(uint8_t* b, uint32_t p, uint32_t r4, uint32_t r7, uint32_t r8, uint32_t r10) {
  AcquireSRWLockShared(&chg::g_lk);
  chg::HostPlayer* q = chg::player_rec(b, p, false);
  chg::HostPlayer hp = q ? *q : chg::HostPlayer{};
  ReleaseSRWLockShared(&chg::g_lk);
  if (!hp.entity || !hp.ctrl || !hubcore::block_ok(b, gc::addr_of(b, gc::F::player_ctrl_state, hp.ctrl), 4) || charhost_local(b, hp.ctrl)) return;
  int rule = -1;
  if (!bh::char_held_check(hp.seat, r4, r10, &rule)) return;
  AcquireSRWLockExclusive(&chg::g_lk);
  uint64_t now = chg::held_ms();
  if ((q = chg::player_rec(b, p, false)) && q->ctrl == hp.ctrl) {
    uint8_t seq = (uint8_t)r8;
    if (!q->got_ms || now - q->got_ms > chg::kHeldFreshMs || (int8_t)(uint8_t)(seq - q->got_seq) > 0)
      q->got_rule = rule, q->got_held = (r7 & 1) != 0, q->got_seq = seq, q->got_ms = now ? now : 1;
  }
  ReleaseSRWLockExclusive(&chg::g_lk);
}

// Before the game's update (the player update hook, outside the engine's scope): the first update's set-up, then
// native_off and the fallback. Returns the host player's seat (-1: not a host player).
static void charhost_mmap_forget(uint32_t p);   // (hod.motion_map's record, below)
static int charhost_before(void* c, uint8_t* b, uint32_t p) {
  if (!p || !gc::is_player(b, p)) return -1;
  uint32_t ctrl = gc::get(b, gc::F::player_ctrl, p);
  int seat = ctrl ? chg::character_id(b, ctrl) : -1;
  const ::charhost::Template* t = seat >= 12 && seat <= 15 ? bh::char_seat_template(seat) : nullptr;
  if (!t) return -1;
  int32_t index = bh::owner_of_number(gc::number(b, p));   // (the engine's owner slot: online numbers are 32+)
  bool spawn = false, failed = false, setup = false;
  char why[160] = {};
  // (a player object rebuilt at the same entity and ctrl addresses, a new stage: its first made slot is empty again or
  //  not the engine's object, so the set-up runs again; one guest read per update)
  int m0 = 0, nb = bh::char_borrow_count(seat);   // (the first made slot that no borrowed move holds: v0.31)
  while (m0 < t->nmade && ::charhost::slot_index(*t, t->made[m0]) >= t->nslots - nb) m0++;
  uint32_t vt_copy = chg::g_seat[seat - 12].vt_copy,
           slot0 = m0 < t->nmade ? gc::rd(b, ctrl + ::charhost::kStatesAt + 4u * (uint32_t)t->made[m0]) : 0;
  bool rebuilt = vt_copy && m0 < t->nmade && (!slot0 || gc::rd(b, slot0) != vt_copy);
  AcquireSRWLockExclusive(&chg::g_lk);
  chg::HostPlayer* hp = chg::player_rec(b, p, true);
  if (hp && (hp->ctrl != ctrl || (rebuilt && hp->spawned))) {   // (a new player object, or the first look: set up below, unlocked)
    *hp = chg::HostPlayer{};
    hp->entity = p, hp->ctrl = ctrl, hp->seat = seat, hp->index = index;
    setup = true;
  }
  ReleaseSRWLockExclusive(&chg::g_lk);
  if (!hp) return -1;
  // (the set-up calls the game, so no lock is held; a seat is set up by one worker at a time: a seat is one character,
  //  and the game seats each character once)
  static volatile LONG busy[4];
  if (setup && InterlockedExchange(&busy[seat - 12], 1)) {
    AcquireSRWLockExclusive(&chg::g_lk);
    if ((hp = chg::player_rec(b, p, false)) && hp->ctrl == ctrl) hp->ctrl = 0;   // (another worker has the seat: next update)
    ReleaseSRWLockExclusive(&chg::g_lk);
    return -1;
  }
  if (setup) {
    chg::SeatClone& sc = chg::g_seat[seat - 12];
    uint32_t te = hub::thunk("behaviour", "char_enter"), tu = hub::thunk("behaviour", "char_update"),
             tx = hub::thunk("behaviour", "char_exit");
    if (!te || !tu || !tx) snprintf(why, sizeof why, "the engine's state thunks were not made"), failed = true;
    else if (!chg::seat_check(b, seat, ctrl, *t, why, sizeof why)) failed = true;
    else {   // (v0.31: the borrowed moves' donor objects first; make_slots leaves their slots alone)
      uint32_t borrowed = chg::borrow_setup(c, b, seat, *t, sc, ctrl);
      if (!chg::make_slots(c, b, *t, sc, ctrl, te, tu, tx, borrowed, why, sizeof why)) failed = true;
    }
    // (the clone's vtable words: checked at every set-up, not once: a module image loaded again at the same base has
    //  its stock words back, and the seat's cached check would otherwise never point them at the thunks again)
    if (!failed) {   // (the martial query: the clone's vtable word, when the mod answers any, or when a native command
                     //  starts a script slot: the thunk refuses those the mod doesn't answer, chg::command_slot)
      int32_t ty, art;
      bool any = chg::commands_reach_slot(b, *t, ctrl);
      for (int k = 0; k < 64 && !any; k++) any = bh::char_command(seat, k, &ty, &art);
      uint32_t word = sc.base + t->vtable_rva + 4u * (uint32_t)t->command_entry, th = hub::thunk("behaviour", "char_command"),
               cur = gc::rd(b, word);
      if (any && th && cur == sc.base + t->command.rva && hubcore::wr_image(b, word, th)) sc.command_said = false;
      else if (any && th && cur == sc.base + t->command.rva && !sc.command_said) {   // (an image page it could not write)
        sc.command_said = true;
        logf("behaviour: seat %d: the martial query word %08X could not be written (page protection): native answers", seat,
             (unsigned)word);
      } else if (any && cur != th && cur != sc.base + t->command.rva && !sc.command_said) {
        sc.command_said = true;
        logf("behaviour: seat %d: the martial query word is %08X, not host %s's: native answers", seat, (unsigned)cur, t->name);
      }
    }
    if (!failed && t->nid_sites > 0) {   // (base_id_sites: the id word answers the template's own id at its exe sites)
      uint32_t word = sc.base + t->vtable_rva + 4u * (uint32_t)::charhost::kIdEntry, th = hub::thunk("behaviour", "char_id"),
               cur = gc::rd(b, word), w0 = cur && cur != th ? gc::rd(b, cur) : 0, w1 = w0 ? gc::rd(b, cur + 4) : 0;
      if (th && cur == th) {
        sc.id_vt = sc.base + t->vtable_rva;   // (still installed: a set-up on the same image)
      } else if (th && w0 == (0x38600000u | (uint32_t)seat) && w1 == 0x4E800020u) {
        sc.id_vt = sc.base + t->vtable_rva;   // (before the word: character_id reads the seat through it at once)
        if (hubcore::wr_image(b, word, th)) {
          if (!sc.id_said) logf("behaviour: seat %d: the id word answers %d at %d exe sites (host %s), %d elsewhere", seat,
                                t->base_id, t->nid_sites, t->name, seat);
          sc.id_said = true;
        } else {
          sc.id_vt = 0;
          logf("behaviour: seat %d: the id word %08X could not be written (page protection): host %s keeps id %d at its "
               "exe sites", seat, (unsigned)word, t->name, seat);
        }
      } else if (!sc.id_said) {
        sc.id_said = true;
        logf("behaviour: seat %d: the id word is %08X, not li r3,%d: host %s keeps id %d at its exe sites", seat,
             (unsigned)cur, seat, t->name, seat);
      }
    }
    if (!failed) chg::held_install(b, seat, *t, sc);   // (`held` rules: the clone's setState word)
    if (!failed) {
      uint32_t off = bh::char_off_groups(seat, charhost_local(b, ctrl));   // (clear_bits groups: once, after init)
      for (int g = 0; g < t->noff; g++)
        if ((off >> g & 1) && t->off[g].kind == ::charhost::OK_CLEAR_BITS)
          gc::wr(b, ctrl + t->off[g].at, gc::rd(b, ctrl + t->off[g].at) & ~t->off[g].mask);
      float scale[bh::kCharMoveScales];
      static const char* const kScaled[bh::kCharMoveScales] = {"walk_base", "jump_vy", "jump_g"};
      if (charhost_local(b, ctrl) && bh::char_spawn_move(seat, scale))
        for (int k = 0; k < bh::kCharMoveScales; k++)
          if (const ::charhost::Field* f = scale[k] > 0 ? ::charhost::field_named(*t, kScaled[k], strlen(kScaled[k])) : nullptr)
            behaviour_host_wr(b, p, f->obj, f->off, f->type, f->def * scale[k]);
      charhost_mmap_forget(p);   // (hod.motion_map: an older object's record at p is not this table's)
      bh::CharMotionWrite mw[bh::kMaxCharMotions];   // (named motions: word 0 of the player's own table copy)
      int nmw = bh::char_motion_writes(seat, mw, bh::kMaxCharMotions);
      uint32_t tab = p + ::charhost::kMotionsAt;
      if (nmw && hubcore::block_ok(b, tab, 8u * (uint32_t)t->motion_count))
        for (int k = 0; k < nmw; k++)
          if (mw[k].id >= 0 && mw[k].id < t->motion_count) {
            gc::wr(b, tab + 8u * (uint32_t)mw[k].id, (uint32_t)mw[k].anim);
            if (mw[k].loop >= 0 || !mw[k].remap)   // (word 1: 2 loops (Dana's value), 0 plays once)
              gc::wr(b, tab + 8u * (uint32_t)mw[k].id + 4, mw[k].loop > 0 ? 2u : 0u);
          }
      spawn = true;
    }
    InterlockedExchange(&busy[seat - 12], 0);
    AcquireSRWLockExclusive(&chg::g_lk);
    if ((hp = chg::player_rec(b, p, false)) && hp->ctrl == ctrl) {
      if (failed) hp->entity = 0;   // (not a host player: the record is dropped; the seat's check is cached)
      else hp->spawned = true;
    }
    ReleaseSRWLockExclusive(&chg::g_lk);
    if (failed) {
      static volatile LONG said[4];
      if (!InterlockedExchange(&said[seat - 12], 1)) logf("behaviour: seat %d (host %s) off: %s", seat, t->name, why);
      return -1;
    }
    bh::GameScope scope(c, b);
    bh::char_spawn(p, index, seat);
  }
  (void)spawn;
  uint32_t th_voice = chg::g_seat[seat - 12].voice_ok ? hub::thunk("behaviour", "char_voice") : 0;
  if (th_voice) {   // (hod.mute_native_voice: the clone's voice cue word, every copy's update; the thunk asks which
                    //  player speaks, so one player's mute never silences another on the same seat)
    uint32_t base = chg::g_seat[seat - 12].base, word = base + t->vtable_rva + 4u * (uint32_t)t->voice_entry,
             stock = base + t->voice_stock_rva, cur = gc::rd(b, word);
    bool mute = bh::char_voice_muted(seat);
    bool ok = true;   // (image words: read-only pages)
    if (mute && cur == stock) ok = hubcore::wr_image(b, word, th_voice);
    else if (!mute && cur == th_voice) ok = hubcore::wr_image(b, word, stock);
    if (!ok) {   // (never retried each update: the slow path's cost)
      chg::g_seat[seat - 12].voice_ok = false;
      logf("behaviour: seat %d: the voice cue word %08X could not be written (page protection): native voice stays", seat,
           (unsigned)word);
    }
  }
  if (nb > 0) {   // (v0.31 borrowed moves, every copy: a next state the donor's code asked for through its own setState,
                  //  not the clone's vtable word, remapped; the host's field values back once the player left the state)
    int nx = (int)gc::get(b, gc::F::player_ctrl_next_state, ctrl);
    if (nx > 0) {
      int to = bh::char_borrow_remap(seat, (int)gc::get(b, gc::F::player_ctrl_state, ctrl), nx);
      if (to != nx) gc::set(b, gc::F::player_ctrl_next_state, ctrl, 0, (uint32_t)to);
    }
    if (hp && hp->borrow_on) chg::borrow_fields_left(b, ctrl);   // (an unlocked peek; the check itself is locked)
  }
  bool fallen = bh::char_seat_off(seat), local = charhost_local(b, ctrl);
  if (!local) {   // (request 7c: a remote copy's spin lasts while the owner's held record says so)
    if (!fallen && chg::held_on(b, seat, *t)) charhost_held_copy(b, ctrl, seat);
    return seat;
  }
  int next = (int)gc::get(b, gc::F::player_ctrl_next_state, ctrl), cur = (int)gc::get(b, gc::F::player_ctrl_state, ctrl);
  if (fallen) {   // (CH-2: out of the script states, to the template's idle state)
    if (::charhost::slot_index(*t, next) >= 0 || (!next && ::charhost::slot_index(*t, cur) >= 0)) charhost_idle(b, ctrl, *t);
    return seat;
  }
  uint32_t off = bh::char_off_groups(seat), mask = 0;
  uint32_t input = chg::g_seat[seat - 12].input_off ? gc::rd(b, ctrl + chg::g_seat[seat - 12].input_off) : 0;
  int hold = -1;   // (request 7c: the rule whose hold this player is in, for the held record)
  if (chg::held_on(b, seat, *t) && input && hubcore::block_ok(b, input, 8)) {   // (`held`: let go -> release)
    bh::CharHeld hr[bh::kMaxCharHeld];
    int nh = bh::char_held(seat, hr, bh::kMaxCharHeld), mo = (int)gc::rd(b, ctrl + ::charhost::kMotionAt);
    uint32_t held = gc::rd(b, input);
    for (int k = 0; k < nh && hold < 0; k++)
      if (cur == hr[k].state && (held & hr[k].mask) && (mo == hr[k].swing || mo == hr[k].motion)) hold = k;
    for (int k = 0; k < nh; k++)
      if (cur == hr[k].state && mo == hr[k].motion && !next) {
        if (held & hr[k].mask) {
          if (hr[k].phase_at) gc::wr(b, ctrl + hr[k].phase_at, (uint32_t)hr[k].phase_held);   // (A5: only when named)
        } else {
          gc::set(b, gc::F::player_ctrl_next_state, ctrl, 0, (uint32_t)hr[k].release), gc::wr(b, ctrl + chg::kNextArgAt, 0);
          if (hr[k].phase_at) gc::wr(b, ctrl + hr[k].phase_at, (uint32_t)hr[k].phase_release);
          next = hr[k].release;
        }
      }
  }
  charhost_held_out(c, b, p, seat, hold);
  for (int g = 0; g < t->noff; g++) {
    if (!(off >> g & 1)) continue;
    const ::charhost::NativeOffGroup& og = t->off[g];
    if (og.kind == ::charhost::OK_SUPPRESS) {
      mask |= og.mask;
      if (og.also_stops && next == og.also_stops) charhost_idle(b, ctrl, *t), next = t->idle;
    } else if (og.kind == ::charhost::OK_REDIRECT && next == og.from) {
      gc::set(b, gc::F::player_ctrl_next_state, ctrl, 0, (uint32_t)og.to), next = og.to;
    }
  }
  if (mask && input && hubcore::block_ok(b, input, 8)) gc::wr(b, input + 4, gc::rd(b, input + 4) & ~mask);
  return seat;
}

// hod.motion_map (K7 C4 prep; the engine half: bh_character_api.h api_motion_map): word 0 of the player's own motion
// table copy (entity+0x74) for each id in that player's map, written each update right after the engine's
// before_update (features.h), every copy (each has its own table). An id that leaves the map gets back the word it
// held before the first change (a named motion's, or the native one). One record per player object
// (B-proxy-motion-map-per-seat, 2026-12-07: two players on one host character each have their own map and record, as
// features.h's g_bmo_rec for base-game players); a record whose map is empty again is freed, a full table reuses the
// record seen longest ago (a gone object's). The set-up of a new or rebuilt player object drops its record (its table
// is a new copy). The record keeps the table's size, so a player whose mod went away still gets its words back.
struct CharhostMotionMap {
  uint32_t entity;   // (0: a free record)
  int count;         // (the template's motion_count when the first word changed)
  int n;
  int32_t id[bh::kMaxMotionMap];
  uint32_t orig[bh::kMaxMotionMap];
  uint64_t seen;     // (its last update's tick)
};
static const int kMmapRecs = 16;   // (chg::kMaxHostPlayers)
static CharhostMotionMap g_mmap[kMmapRecs];
static SRWLOCK g_mmap_lk = SRWLOCK_INIT;
static CharhostMotionMap* charhost_mmap_rec_locked(uint32_t p) {   // (g_mmap_lk held)
  for (CharhostMotionMap& r : g_mmap)
    if (r.entity == p) return &r;
  return nullptr;
}
static void charhost_mmap_forget(uint32_t p) {   // (a new player object at p: its table is a fresh copy)
  AcquireSRWLockExclusive(&g_mmap_lk);
  if (CharhostMotionMap* r = charhost_mmap_rec_locked(p)) *r = CharhostMotionMap{};
  ReleaseSRWLockExclusive(&g_mmap_lk);
}
static void charhost_motion_map(uint8_t* b, uint32_t p, int seat) {
  if (seat < 12 || seat > 15 || !p) return;
  int32_t id[bh::kMaxMotionMap], anim[bh::kMaxMotionMap];
  int n = bh::char_motion_map(seat, p, id, anim, bh::kMaxMotionMap);
  if (!n) {   // (the common case: nothing mapped and nothing to give back)
    AcquireSRWLockShared(&g_mmap_lk);
    CharhostMotionMap* r = charhost_mmap_rec_locked(p);
    bool owed = r && r->n;
    ReleaseSRWLockShared(&g_mmap_lk);
    if (!owed) return;
  }
  const ::charhost::Template* t = bh::char_seat_template(seat);
  AcquireSRWLockExclusive(&g_mmap_lk);
  CharhostMotionMap* r = charhost_mmap_rec_locked(p);
  if (!r && n) {   // (a free record, else the one seen longest ago)
    for (CharhostMotionMap& e : g_mmap)
      if (!r || (r->entity && (!e.entity || e.seen < r->seen))) r = &e;
    *r = CharhostMotionMap{}, r->entity = p;
  }
  if (r) {
    r->seen = GetTickCount64();
    if (!r->n && t) r->count = t->motion_count;
    uint32_t tab = p + ::charhost::kMotionsAt;
    if (r->count > 0 && hubcore::block_ok(b, tab, 8u * (uint32_t)r->count)) {
      for (int i = 0; i < r->n;) {   // (ids no longer mapped: their words back)
        bool keep = false;
        for (int j = 0; j < n && !keep; j++) keep = id[j] == r->id[i];
        if (keep) {
          i++;
          continue;
        }
        gc::wr(b, tab + 8u * (uint32_t)r->id[i], r->orig[i]);
        r->n--;
        r->id[i] = r->id[r->n], r->orig[i] = r->orig[r->n];
      }
      for (int j = 0; j < n; j++) {
        if (id[j] < 0 || id[j] >= r->count) continue;
        uint32_t word = tab + 8u * (uint32_t)id[j], cur = gc::rd(b, word);
        bool known = false;
        for (int i = 0; i < r->n && !known; i++) known = r->id[i] == id[j];
        if (!known) {
          if (r->n >= bh::kMaxMotionMap) continue;
          r->id[r->n] = id[j], r->orig[r->n] = cur, r->n++;
        }
        if (cur != (uint32_t)anim[j]) gc::wr(b, word, (uint32_t)anim[j]);
      }
    }
    if (!r->n && !n) *r = CharhostMotionMap{};   // (every word back: the record is free again)
  }
  ReleaseSRWLockExclusive(&g_mmap_lk);
}

static void charhost_exit_pending(uint8_t* b, uint32_t p, int st, int to) {
  AcquireSRWLockExclusive(&chg::g_lk);
  if (chg::HostPlayer* hp = chg::player_rec(b, p, false)) hp->exit_pending = st, hp->exit_to = to;
  ReleaseSRWLockExclusive(&chg::g_lk);
}
static void charhost_display(void* c, uint8_t* b, const chg::HostPlayer& hp, uint32_t ctrl, const bh::CharRecord& rec,
                             bool have);
// After the game's update: script-state exits the game skipped, the air-jump counter, the state events, a remote
// copy's display that waited for its state record
static bool behaviour_air_jumps_owned(uint32_t ctrl);   // (features.h: an air_jumps modifier counts for ctrl)
static void charhost_after(void* c, uint8_t* b, uint32_t p, int seat) {
  const ::charhost::Template* t = bh::char_seat_template(seat);
  if (!t) return;
  AcquireSRWLockExclusive(&chg::g_lk);
  chg::HostPlayer* hp = chg::player_rec(b, p, false);
  uint32_t ctrl = hp ? hp->ctrl : 0;
  int cur = ctrl ? (int)gc::get(b, gc::F::player_ctrl_state, ctrl) : 0, old = hp ? hp->last_state : 0;
  bool changed = hp && cur != old, run_exit = false;
  if (hp && ctrl && hubcore::block_ok(b, ctrl, 728) && bh::char_air_jumps(seat, charhost_local(b, ctrl)) >= 0)   // (every update: a landing that enters no
    bh::move_air_jumps_ground(gc::rd(b, ctrl + 308), hubcore::rd8(b, ctrl + 724) != 0, &hp->aj_count);   // state, e.g. from an air attack)
  int exited = 0;
  bool mirror_exit = false;
  if (hp && hp->borrow_on) chg::borrow_fields_left_locked(b, *hp);   // (v0.31: a borrowed state left in this update)
  if (changed) {
    hp->last_state = cur;
    if (hp->in_slot && cur != hp->in_slot) {
      run_exit = !hp->exit_done && charhost_local(b, ctrl), exited = hp->in_slot;
      mirror_exit = !charhost_local(b, ctrl);   // (v0.59: a remote copy's `mirror` state runs its exit as a replay)
      hp->in_slot = 0, hp->exit_done = true;
    }
    int aj = bh::char_air_jumps(seat);
    // (move.air_jumps_max: the engine counts the air-jump state's enters; while an air_jumps modifier is live for this
    //  player, features.h counts from this value instead and writes the byte, so this one stays out)
    if (aj >= 0 && charhost_local(b, ctrl) && !behaviour_air_jumps_owned(ctrl)) {
      if (cur == t->aj_reset[0] || cur == t->aj_reset[1]) hp->aj_count = 0;
      if (cur == t->aj_state && ++hp->aj_count < aj) hubcore::wr8(b, ctrl + 598, 0);
      if (aj == 0 && (cur == t->aj_takeoff[0] || cur == t->aj_takeoff[1])) hubcore::wr8(b, ctrl + 598, 1);
    }
  }
  int pending = 0, pending_to = 0;
  if (hp && hp->exit_pending && !run_exit) pending = hp->exit_pending, pending_to = hp->exit_to, hp->exit_pending = 0;
  bool remote = ctrl && !charhost_local(b, ctrl), late_display = false;
  if (hp && remote && hp->await_base) {   // (a display waiting for its record: given up after a few updates; never
    if (cur != hp->await_base) hp->await_base = 0;                   //  once the copy left that state)
    else if (++hp->await_updates >= chg::kRecWaitUpdates) hp->await_base = 0, late_display = true;
  }
  chg::HostPlayer snap = hp ? *hp : chg::HostPlayer{};
  int32_t index = hp ? hp->index : -1;
  ReleaseSRWLockExclusive(&chg::g_lk);
  if (late_display) charhost_display(c, b, snap, ctrl, bh::CharRecord{}, false);
  if (!changed && !pending) return;
  bh::GameScope scope(c, b);
  if (mirror_exit && bh::char_state_mirror(seat, exited))   // (once; a busy mod lock skips it: a replay keeps nothing)
    bh::char_state(p, index, seat, 6, exited, cur, 0);
  if (run_exit || pending) {   // (exit runs once: a busy mod lock keeps it pending for the next after-update)
    int st = run_exit ? exited : pending, to = run_exit ? cur : pending_to;
    if (bh::char_state(p, index, seat, 2, st, to, 0) == bh::CRUN_BUSY) charhost_exit_pending(b, p, st, to);
  }
  if (changed) bh::char_state_change(p, index, seat, old, cur, remote);
}

// The state thunks (r3 the state object; +4 its ctrl, +8 its body)
static bool charhost_thunk_player(uint8_t* b, uint32_t obj, uint32_t* ctrl, chg::HostPlayer* out,
                                  const ::charhost::Template** t) {
  *ctrl = hubcore::block_ok(b, obj, 16) ? gc::rd(b, obj + 4) : 0;
  AcquireSRWLockShared(&chg::g_lk);
  chg::HostPlayer* hp = *ctrl ? chg::player_by_ctrl(b, *ctrl) : nullptr;
  if (hp) *out = *hp;
  ReleaseSRWLockShared(&chg::g_lk);
  *t = hp ? bh::char_seat_template(out->seat) : nullptr;
  return hp && *t;
}
static void charhost_set(uint8_t* b, uint32_t ctrl, int in_slot, bool exit_done, bool need_enter) {
  AcquireSRWLockExclusive(&chg::g_lk);
  if (chg::HostPlayer* hp = chg::player_by_ctrl(b, ctrl)) hp->in_slot = in_slot, hp->exit_done = exit_done, hp->need_enter = need_enter;
  ReleaseSRWLockExclusive(&chg::g_lk);
}
static void charhost_mark_hurt(uint8_t* b, uint32_t ctrl, uint32_t tid) {
  AcquireSRWLockExclusive(&chg::g_lk);
  if (chg::HostPlayer* hp = chg::player_by_ctrl(b, ctrl)) hp->hurt_tid = tid;
  ReleaseSRWLockExclusive(&chg::g_lk);
}
static void charhost_enter_run(void* c, uint8_t* b, const chg::HostPlayer& hp, const ::charhost::Template& t, uint32_t ctrl,
                               int st) {
  bh::CharRun r;
  {
    bh::GameScope scope(c, b);
    r = bh::char_state(hp.entity, hp.index, hp.seat, 0, st, (int)gc::get(b, gc::F::player_ctrl_prev_state, ctrl), 0);
  }
  if (r == bh::CRUN_NONE) charhost_idle(b, ctrl, t);
  charhost_set(b, ctrl, st, false, r == bh::CRUN_BUSY);
  AcquireSRWLockExclusive(&chg::g_lk);   // (a new enter: its motion_end may run again)
  if (chg::HostPlayer* q = chg::player_by_ctrl(b, ctrl)) q->me_state = 0, q->me_motion = 0;
  ReleaseSRWLockExclusive(&chg::g_lk);
}
// A remote copy's display run: the record's motion (else the slot's default stays), then display(p, a, b)
static void charhost_display(void* c, uint8_t* b, const chg::HostPlayer& hp, uint32_t ctrl, const bh::CharRecord& rec,
                             bool have) {
  if (have && rec.motion >= 0) {
    gc::wr(b, ctrl + ::charhost::kMotionAt, (uint32_t)rec.motion);
    gc::wrf(b, ctrl + ::charhost::kRateAt, bh::char_motion_speed(hp.seat, rec.motion));   // (its speed, v0.26)
  }
  bh::GameScope scope(c, b);
  bh::char_state(hp.entity, hp.index, hp.seat, 3, have ? rec.base : (int)gc::get(b, gc::F::player_ctrl_state, ctrl),
                 have ? rec.a | rec.b << 8 : -1, 0);
}
// The spawn-event hook saw an engine state record (kind 11 / sub 1, r10 0) on player p: a remote host copy keeps it,
// or runs the display that waits for it
static void charhost_record(void* c, uint8_t* b, uint32_t p, uint32_t r4, uint32_t r7, uint32_t r8, uint32_t r9, double f1) {
  AcquireSRWLockShared(&chg::g_lk);
  chg::HostPlayer* q = chg::player_rec(b, p, false);
  chg::HostPlayer hp = q ? *q : chg::HostPlayer{};
  ReleaseSRWLockShared(&chg::g_lk);
  if (!hp.entity || !hp.ctrl || !hubcore::block_ok(b, gc::addr_of(b, gc::F::player_ctrl_state, hp.ctrl), 4) || charhost_local(b, hp.ctrl)) return;
  bh::CharRecord rec{};
  if (!bh::char_record_check(hp.seat, r4, r7, r8, r9, f1, &rec)) return;
  bool now_run = false, mirror_now = false;
  AcquireSRWLockExclusive(&chg::g_lk);
  if ((q = chg::player_rec(b, p, false)) && q->ctrl == hp.ctrl) {
    bool in_it = (int)gc::get(b, gc::F::player_ctrl_state, hp.ctrl) == rec.base;
    now_run = in_it && q->await_base == rec.base;
    if (now_run) q->await_base = 0, q->rec_ms = 0;
    else if (!in_it) q->rec = rec, q->rec_ms = GetTickCount64();   // (ahead of the state: kept for its enter)
    else q->rec_ms = 0, mirror_now = true;   // (its display already ran: not run again, never an older enter's
  }                                          //  for the next one; a `mirror` state takes its bytes, v0.59)
  ReleaseSRWLockExclusive(&chg::g_lk);
  if (now_run) charhost_display(c, b, hp, hp.ctrl, rec, true);
  else if (mirror_now && bh::char_state_mirror(hp.seat, rec.base)) bh::char_mirror_put(hp.entity, true, rec.a, rec.b, false);
}
// The spawn-event hook saw an engine stream record (kind 11 / sub 1, r9 0, r10 bh::kStreamTag) on player p: a remote
// host copy queues it for its updates (v0.68, bh_character.h char_stream_check)
static void charhost_stream_record(uint8_t* b, uint32_t p, uint32_t r4, uint32_t r7, uint32_t r8, double f1) {
  AcquireSRWLockShared(&chg::g_lk);
  chg::HostPlayer* q = chg::player_rec(b, p, false);
  chg::HostPlayer hp = q ? *q : chg::HostPlayer{};
  ReleaseSRWLockShared(&chg::g_lk);
  if (!hp.entity || !hp.ctrl || !hubcore::block_ok(b, gc::addr_of(b, gc::F::player_ctrl_state, hp.ctrl), 4) || charhost_local(b, hp.ctrl)) return;
  bh::char_stream_check(hp.seat, hp.entity, r4, r7, r8, f1);
}
static void charhost_thunk_enter(void* c, uint8_t* b) {
  uint32_t obj = (uint32_t)reg(c, 3), ctrl = 0;
  chg::HostPlayer hp{};
  const ::charhost::Template* t = nullptr;
  if (!charhost_thunk_player(b, obj, &ctrl, &hp, &t)) {   // (not a host player any more: the idle state)
    if (ctrl && hubcore::block_ok(b, gc::addr_of(b, gc::F::player_ctrl_next_state, ctrl), 12)) gc::set(b, gc::F::player_ctrl_next_state, ctrl, 0, 1);
    return;
  }
  int st = (int)gc::get(b, gc::F::player_ctrl_state, ctrl);
  int motion = bh::char_state_motion(hp.seat, st);   // (the state's `motion`, before its handlers: enter may change it)
  if (motion >= 0) {
    gc::wr(b, ctrl + ::charhost::kMotionAt, (uint32_t)motion);
    gc::wrf(b, ctrl + ::charhost::kRateAt, bh::char_motion_speed(hp.seat, motion));   // (its speed, v0.26)
  }
  if (!charhost_local(b, ctrl)) {   // (a remote copy: its display handler; PAMA brings its state changes)
    charhost_set(b, ctrl, st, true, false);   // (in_slot = st: the after-update sees no change, so a script state left
    if (hp.in_slot && hp.in_slot != st && bh::char_state_mirror(hp.seat, hp.in_slot)) {   //  for this one exits here)
      bh::GameScope scope(c, b);   // (v0.59: the old `mirror` state's exit as a replay, before its bytes go)
      bh::char_state(hp.entity, hp.index, hp.seat, 6, hp.in_slot, st, 0);
    }
    bh::char_mirror_put(hp.entity, false, 0, 0, false);   // (v0.59: the last state's bytes are not this one's)
    bh::char_stream_reset(hp.entity);                     // (v0.68: nor its stream word)
    bh::CharRecord rec{};
    bool have = false;
    uint64_t now = GetTickCount64();
    AcquireSRWLockExclusive(&chg::g_lk);
    if (chg::HostPlayer* p = chg::player_by_ctrl(b, ctrl)) {   // (its record came first: display now; else wait)
      have = p->rec_ms && now - p->rec_ms <= chg::kRecFreshMs && p->rec.base == st;
      if (have) rec = p->rec, p->rec_ms = 0, p->await_base = 0;
      else p->await_base = st, p->await_updates = 0;
    }
    ReleaseSRWLockExclusive(&chg::g_lk);
    if (have) charhost_display(c, b, hp, ctrl, rec, true);
    return;
  }
  if (hp.in_slot && !hp.exit_done && !hp.need_enter) {   // (a script state left for this one with no exit yet)
    charhost_set(b, ctrl, 0, true, false);
    bh::GameScope scope(c, b);
    if (bh::char_state(hp.entity, hp.index, hp.seat, 2, hp.in_slot, st, 0) == bh::CRUN_BUSY)
      charhost_exit_pending(b, hp.entity, hp.in_slot, st);
  }
  charhost_enter_run(c, b, hp, *t, ctrl, st);
}
static void charhost_thunk_update(void* c, uint8_t* b) {
  uint32_t obj = (uint32_t)reg(c, 3), ctrl = 0;
  chg::HostPlayer hp{};
  const ::charhost::Template* t = nullptr;
  if (!charhost_thunk_player(b, obj, &ctrl, &hp, &t)) {
    if (ctrl && hubcore::block_ok(b, gc::addr_of(b, gc::F::player_ctrl_next_state, ctrl), 12)) gc::set(b, gc::F::player_ctrl_next_state, ctrl, 0, 1);
    return;
  }
  uint32_t base = chg::g_seat[hp.seat - 12].base;
  int st = (int)gc::get(b, gc::F::player_ctrl_state, ctrl);
  // Q1: the native interrupts first (hurt, death; no floor), as every native state's update does
  uint64_t args[1] = {obj}, r3 = 0;
  charhost_mark_hurt(b, ctrl, GetCurrentThreadId());   // (its vt[2] call is the real exit)
  bool hit = hub::call(c, b, base + t->tryhurt.rva, args, 1, &r3) && (r3 & 0xFF);
  charhost_mark_hurt(b, ctrl, 0);
  if (!hit && !bh::char_state_air(hp.seat, st)) {
    r3 = 0;
    hit = hub::call(c, b, base + t->nofloor.rva, args, 1, &r3) && (r3 & 0xFF);
  }
  if (hit) {
    uint32_t body = gc::rd(b, obj + 8);
    if (body && hubcore::block_ok(b, body + chg::kVelAt, 16))
      for (uint32_t k = 0; k < 16; k += 4) gc::wrf(b, body + chg::kVelAt + k, 0.0f);
    uint32_t vt = gc::rd(b, obj), reset = vt ? gc::rd(b, vt + 16) : 0;
    if (reset) hub::call(c, b, reset, args, 1);
    return;
  }
  if (!charhost_local(b, ctrl)) {   // (a remote copy: no script update, but a `mirror` state's update as a replay)
    if (bh::char_state_mirror(hp.seat, st)) {
      double dt = gc::rdf(b, ctrl + ::charhost::kDtAt);
      if (!(dt > 0 && dt <= 0.25)) dt = 1.0 / 60;
      bh::GameScope scope(c, b);
      bh::char_stream_frame(hp.entity, hp.index, hp.seat, st);   // (v0.68: a stream state's frame record, input replay)
      bh::char_state(hp.entity, hp.index, hp.seat, 5, st, 0, dt);
    }
    return;
  }
  if (!hubcore::rd8(b, ctrl + ::charhost::kEndedAt) && hp.me_state) {   // (the motion end cleared: motion_end re-armed)
    AcquireSRWLockExclusive(&chg::g_lk);
    if (chg::HostPlayer* q = chg::player_by_ctrl(b, ctrl)) q->me_state = 0, q->me_motion = 0;
    ReleaseSRWLockExclusive(&chg::g_lk);
  }
  // a busy enter, retried (never after an exit: only the game's own change enters again, through the enter thunk)
  if (hp.need_enter || (!hp.exit_done && hp.in_slot != st)) charhost_enter_run(c, b, hp, *t, ctrl, st);
  double dt = gc::rdf(b, ctrl + ::charhost::kDtAt);
  if (!(dt > 0 && dt <= 0.25)) dt = 1.0 / 60;
  bh::CharRun r;
  {
    bh::GameScope scope(c, b);
    r = bh::char_state(hp.entity, hp.index, hp.seat, 1, st, 0, dt);
  }
  if (r == bh::CRUN_NONE) charhost_idle(b, ctrl, *t);
}
static void charhost_thunk_exit(void* c, uint8_t* b) {
  uint32_t obj = (uint32_t)reg(c, 3), ctrl = 0;
  chg::HostPlayer hp{};
  const ::charhost::Template* t = nullptr;
  if (!charhost_thunk_player(b, obj, &ctrl, &hp, &t) || !hp.in_slot || hp.exit_done) return;
  if (hp.hurt_tid != GetCurrentThreadId()) {   // (not TryHurt's call: the motion end, ctrl entry 98)
    int st = (int)gc::get(b, gc::F::player_ctrl_state, ctrl), mo = (int)gc::rd(b, ctrl + ::charhost::kMotionAt);
    if (hp.need_enter || st != hp.in_slot || !charhost_local(b, ctrl) || (hp.me_state == st && hp.me_motion == mo)) return;
    bh::CharRun r;
    {
      bh::GameScope scope(c, b);
      r = bh::char_state(hp.entity, hp.index, hp.seat, 4, st, mo, 0);
    }
    if (r == bh::CRUN_BUSY) return;   // (the next draw's call tries again)
    AcquireSRWLockExclusive(&chg::g_lk);
    if (chg::HostPlayer* q = chg::player_by_ctrl(b, ctrl)) q->me_state = st, q->me_motion = mo;
    ReleaseSRWLockExclusive(&chg::g_lk);
    return;
  }
  charhost_set(b, ctrl, 0, true, false);
  if (!charhost_local(b, ctrl)) return;   // (never a remote copy: its exit_done is set at its enter, so the first
                                          //  line returned; charhost_after runs a `mirror` state's exit, v0.59)
  bh::GameScope scope(c, b);   // (the game calls it before its own change: to = nil)
  if (bh::char_state(hp.entity, hp.index, hp.seat, 2, hp.in_slot, 0, 0) == bh::CRUN_BUSY)
    charhost_exit_pending(b, hp.entity, hp.in_slot, 0);
}
// A borrowed move's vtable copy (chg::borrow_one; r3 the donor's state object, +4 the host's ctrl): words 0 and 2 come
// here, word 10 is the donor's own vtable. Which seat and borrow, from the copy's place in the guest block.
static bool charhost_borrow_of(uint8_t* b, uint32_t obj, uint32_t* ctrl, uint32_t* dvt, int* seat, int* bi) {
  uint32_t vt = hubcore::block_ok(b, obj, 8) ? gc::rd(b, obj) : 0, v0 = chg::g_borrow_vt0;
  *ctrl = vt ? gc::rd(b, obj + 4) : 0;
  if (!v0 || vt < v0 || (vt - v0) % chg::kBorrowVtBytes || (vt - v0) / chg::kBorrowVtBytes >= 4u * bh::kMaxCharBorrows)
    return false;
  uint32_t k = (vt - v0) / chg::kBorrowVtBytes;
  *seat = 12 + (int)(k / bh::kMaxCharBorrows), *bi = (int)(k % bh::kMaxCharBorrows);
  *dvt = gc::rd(b, vt + chg::kBorrowVtOrig);
  return *dvt != 0;
}
// The donor's own enter / exit (word 0 / 2 of its vtable), r3-r5 passed on, its r3 back
static void charhost_borrow_call(void* c, uint8_t* b, uint32_t fn) {
  uint64_t args[3] = {(uint32_t)reg(c, 3), (uint32_t)reg(c, 4), (uint32_t)reg(c, 5)}, r3 = 0;
  if (fn && hub::call(c, b, fn, args, 3, &r3)) reg(c, 3) = r3;
}
// enter: the borrow's ctrl fields and, for an "attack" borrow on this machine's player, the game's attack record (when
// the object is still this seat's borrow i: the mod's data can change with a reload), then the donor's enter
static void charhost_thunk_borrow_enter(void* c, uint8_t* b) {
  uint32_t ctrl = 0, dvt = 0;
  int seat = 0, bi = 0;
  if (!charhost_borrow_of(b, (uint32_t)reg(c, 3), &ctrl, &dvt, &seat, &bi)) return;   // (cannot happen: only our copies)
  bh::CharBorrow bo[bh::kMaxCharBorrows];
  int n = bh::char_borrows(seat, bo, bh::kMaxCharBorrows);
  const ::charhost::Template* t = bh::char_seat_template(seat);
  if (bi < n && t && ctrl && hubcore::block_ok(b, ctrl, 840)) {   // (every module's ctrl has at least 840 bytes)
    const ::charhost::BorrowModule* dm = ::charhost::borrow_module(::charhost::kTemplates[bo[bi].donor].name);
    const ::charhost::BorrowState* bs = dm ? ::charhost::borrow_state(*dm, bo[bi].state) : nullptr;
    if (bs && dvt == dm->image_base + bs->vtable_rva) {
      chg::borrow_fields_on(b, ctrl, bo[bi], bi, t->slots[bo[bi].slot]);
      chg::borrow_attack_start(c, b, ctrl, bo[bi].attack);   // (v0.31 "attack": the game's attack record, local player)
    }
  }
  charhost_borrow_call(c, b, gc::rd(b, dvt));
}
// exit (TryHurt's call, or the motion end's, ctrl entry 98): the donor's exit, then the host's field values back if
// that left the state
static void charhost_thunk_borrow_exit(void* c, uint8_t* b) {
  uint32_t ctrl = 0, dvt = 0;
  int seat = 0, bi = 0;
  if (!charhost_borrow_of(b, (uint32_t)reg(c, 3), &ctrl, &dvt, &seat, &bi)) return;
  charhost_borrow_call(c, b, gc::rd(b, dvt + 8));
  if (ctrl) chg::borrow_fields_left(b, ctrl);
}
// setState (r3 ctrl, r4 state, r5 arg) on a seat with `held` rules: in a rule's state, with its button held, the
// state's own change to `release` is refused (the rule's phase field, if it names one, gets `held`) and the rule's
// motion starts if the swing still plays:
// through the state's own start-motion function (its vt[5], when it is the template's: ctrl+584, the restart flags
// ctrl+7/+8, the motion timers; as Dana's hook does), else a bare ctrl+584 write; then its speed, as hod.play_motion.
// Anything else is the stock function; the first refusal per rule since the install (in the rule's state, asked for its
// release) logs one line naming what did not match
// hurt_react (spec v0.44): TryHurt's own call (its return address, chg::tryhurt_call) with a reaction (26-30) on this
// machine's player asks the mod (bh::char_hurt_react: its hurt_react handlers, then its `hurt` rules); an answer
// replaces the state before the stock function stores it, and the held rules and borrow remaps are skipped for it.
// Death (31, the same call) and a remote copy's call (it takes the owner's state) pass through
static int charhost_hurt_react(void* c, uint8_t* b, uint32_t ctrl, int seat, int32_t st) {
  const ::charhost::Template* t = bh::char_seat_template(seat);
  chg::SeatClone& sc = chg::g_seat[seat - 12];
  uint32_t lr = (uint32_t)gc::lr(c);
  if (!t || !chg::tryhurt_call(*t, sc.base, lr) || !bh::char_hurt_wanted(seat)) return 0;
  chg::HostPlayer hp{};
  bool have = false;
  AcquireSRWLockShared(&chg::g_lk);
  if (chg::HostPlayer* p = chg::player_by_ctrl(b, ctrl)) hp = *p, have = true;
  ReleaseSRWLockShared(&chg::g_lk);
  int kind = (int)gc::rd(b, ctrl + chg::kHurtKindAt), from = (int)gc::get(b, gc::F::player_ctrl_state, ctrl), to = 0;
  if (have) {
    bh::GameScope scope(c, b);
    to = bh::char_hurt_react(hp.entity, hp.index, seat, kind, (int)st, from);
  }
  if (to <= 0 || to >= 54) to = 0;
  if (!InterlockedExchange(&sc.hurt_said, 1))   // (which lr a clone reports: the game check reads this line)
    logf("behaviour: seat %d: hurt_react: setState(%d) from TryHurt (lr %08X = %s + 0x%X), kind %d, from state %d -> %d%s",
         seat, (int)st, (unsigned)lr, lr - t->recomp_base < 0x100000 ? "module" : "clone",
         (unsigned)(lr - (lr - t->recomp_base < 0x100000 ? t->recomp_base : sc.base)), kind, from, to ? to : (int)st,
         have ? (to ? "" : " (no answer: the native reaction)") : " (no player record: the native reaction)");
  return to;
}
static void charhost_thunk_setstate(void* c, uint8_t* b) {
  uint32_t ctrl = (uint32_t)reg(c, 3);
  int32_t st = (int32_t)reg(c, 4);
  int seat = ctrl && hubcore::block_ok(b, ctrl + chg::kCtrlProbeAt, 4) ? chg::character_id(b, ctrl) : -1;
  uint32_t stock = seat >= 12 && seat <= 15 ? chg::g_seat[seat - 12].setstate_stock : 0;   // (kept per image check)
  int hurt_to = stock && st >= 26 && st <= 30 && charhost_local(b, ctrl) ? charhost_hurt_react(c, b, ctrl, seat, st) : 0;
  if (hurt_to > 0) {   // (the mod's reaction: straight to the stock function, as TryHurt's own call would be)
    uint64_t args[3] = {ctrl, (uint64_t)(uint32_t)hurt_to, (uint32_t)reg(c, 5)};
    hub::call(c, b, stock, args, 3);
    return;
  }
  int nremap = stock ? bh::char_borrow_remaps(seat) : 0;
  if (nremap > 0 && st > 0) {   // (v0.31: in a borrowed move's state, the donor's own state ids become the mod's targets)
    int cur = (int)gc::get(b, gc::F::player_ctrl_state, ctrl), to = bh::char_borrow_remap(seat, cur, st);
    if (to != st) {
      if (!InterlockedExchange(&chg::g_seat[seat - 12].remap_said, 1))
        logf("behaviour: borrow: seat %d: setState(%d) in state %d remapped to %d (logged once)", seat, (int)st, cur, to);
      st = to;
    }
  }
  bool local = stock && charhost_local(b, ctrl);
  int got = stock && !local ? chg::held_got(b, ctrl) : -1;   // (request 7c: a remote copy's fresh held record)
  bh::CharHeld hr[bh::kMaxCharHeld];
  int nh = local || got >= 0 ? bh::char_held(seat, hr, bh::kMaxCharHeld) : 0;
  if (seat >= 12 && seat <= 15) {   // (diagnostics: the first call since each install, and each silent exit once)
    chg::SeatClone& sc = chg::g_seat[seat - 12];
    if (!InterlockedExchange(&sc.first_call_said, 1)) {
      uint32_t off = sc.input_off, input = off ? gc::rd(b, ctrl + off) : 0;
      logf("behaviour: seat %d: setState thunk's first call since the install: ctrl %08X, state %d -> %d, motion %d, "
           "held %08X, local %d, rules %d, lr %08X (clone base %08X)", seat, (unsigned)ctrl,
           (int)gc::get(b, gc::F::player_ctrl_state, ctrl), (int)st, (int)gc::rd(b, ctrl + ::charhost::kMotionAt),
           (unsigned)(input && hubcore::block_ok(b, input, 4) ? gc::rd(b, input) : 0), local ? 1 : 0, nh,
           (unsigned)gc::lr(c), (unsigned)sc.base);
    }
    int ex = !stock ? 0 : !local && got < 0 ? 1 : nh <= 0 && nremap <= 0 && !bh::char_hurt_wanted(seat) ? 2 : -1;
    if (ex >= 0 && !InterlockedExchange(&sc.exit_said[ex], 1))
      logf("behaviour: seat %d: setState thunk: %s", seat,
           ex == 0 ? "no stock function known for this seat: a bare state write"
           : ex == 1 ? "not this machine's player (ctrl+556), no fresh held record: the stock function"
                     : "no held rules now: the stock function");
  } else {
    static volatile LONG s_noseat;
    if (!InterlockedExchange(&s_noseat, 1))
      logf("behaviour: setState thunk: ctrl %08X has no host seat (character id %d): a bare state write", (unsigned)ctrl, seat);
  }
  if ((local || got >= 0) && nh > 0) {
    int cur = (int)gc::get(b, gc::F::player_ctrl_state, ctrl), mo = (int)gc::rd(b, ctrl + ::charhost::kMotionAt);
    uint32_t off = chg::g_seat[seat - 12].input_off, input = off && local ? gc::rd(b, ctrl + off) : 0,
             pad = input && hubcore::block_ok(b, input, 4) ? gc::rd(b, input) : 0;
    for (int k = 0; k < nh; k++) {
      const bh::CharHeld& h = hr[k];
      if (cur != h.state || st != h.release) continue;
      uint32_t held = local ? pad : got == k ? h.mask : 0;   // (a copy: the owner's record stands for the button)
      if (!(held & h.mask) || (mo != h.swing && mo != h.motion)) {
        if (k < 4 && !InterlockedExchange(&chg::g_seat[seat - 12].refusal_said[k], 1))
          logf("behaviour: seat %d held rule %d: setState(%d) in state %d passed on: held %08X (mask %08X), motion %d "
               "(swing %d, spin %d)", seat, k + 1, (int)st, cur, (unsigned)held, (unsigned)h.mask, mo, h.swing, h.motion);
        continue;
      }
      if (mo == h.swing) {
        const ::charhost::Template* t = bh::char_seat_template(seat);
        uint32_t base = chg::g_seat[seat - 12].base, obj = gc::rd(b, ctrl + ::charhost::kStatesAt + 4u * (uint32_t)cur),
                 vt = obj && hubcore::block_ok(b, obj, 4) ? gc::rd(b, obj) : 0,
                 fn = vt && hubcore::block_ok(b, vt + 20, 4) ? gc::rd(b, vt + 20) : 0;
        uint64_t args[3] = {obj, (uint64_t)(uint32_t)h.motion, 0};
        bool started = t && chg::g_seat[seat - 12].start_ok && fn && fn == base + t->start_motion.rva &&
                       hub::call(c, b, fn, args, 3);
        if (!started) gc::wr(b, ctrl + ::charhost::kMotionAt, (uint32_t)h.motion);
        gc::wrf(b, ctrl + ::charhost::kRateAt, bh::char_motion_speed(seat, h.motion));
      }
      if (h.phase_at) gc::wr(b, ctrl + h.phase_at, (uint32_t)h.phase_held);   // (A5: the rule's phase, when named)
      return;
    }
  }
  if (!stock) {   // (cannot happen: the word points here only once the stock function checked out; do what it does)
    if (st > 0 && st < 54 && ctrl && hubcore::block_ok(b, ctrl + chg::kNextArgAt, 4))
      gc::set(b, gc::F::player_ctrl_next_state, ctrl, 0, (uint32_t)st), gc::wr(b, ctrl + chg::kNextArgAt, (uint32_t)reg(c, 5));
    return;
  }
  uint64_t args[3] = {ctrl, (uint64_t)(uint32_t)st, (uint32_t)reg(c, 5)};
  hub::call(c, b, stock, args, 3);
}
// The id word of a seat with base_id_sites (r3 ctrl; ctrl vtable entry 144, vt+576): the template's own character id
// when the call returns to one of its exe sites (gc::lr: the recompiled bctrl sets ctx.lr first), the seat elsewhere
static int charhost_seat_of_id_vt(uint32_t vt) { return chg::seat_of_id_vt(vt); }   // (features.h's p.character)
static void charhost_thunk_id(void* c, uint8_t* b) {
  uint32_t ctrl = (uint32_t)reg(c, 3), vt = ctrl ? gc::rd(b, ctrl) : 0, lr = (uint32_t)gc::lr(c);
  int seat = chg::seat_of_id_vt(vt), id = seat;
  const ::charhost::Template* t = seat >= 12 ? bh::char_seat_template(seat) : nullptr;
  for (int i = 0; t && i < t->nid_sites && i < 16; i++)
    if (t->id_sites[i] == lr) id = t->base_id;
  reg(c, 3) = (uint64_t)(int64_t)(id >= 0 ? id : 0);
}
// The martial query (r3 ctrl, r4 command, r5 &type, r6 &art): the mod's answer; else, for a command whose state is a
// script slot (chg::command_slot), "no command" (type 0, art -1: the matcher 82449A40 acts only on types 9 and 10, so
// no request, no state, no MP; the slot's object is the engine's, never the native state's); else the stock function
static void charhost_thunk_command(void* c, uint8_t* b) {
  uint32_t ctrl = (uint32_t)reg(c, 3), type_at = (uint32_t)reg(c, 5), art_at = (uint32_t)reg(c, 6);
  int32_t cmd = (int32_t)reg(c, 4), ty = 0, art = 0;
  int seat = ctrl ? chg::character_id(b, ctrl) : -1;
  const ::charhost::Template* t = seat >= 12 && seat <= 15 ? bh::char_seat_template(seat) : nullptr;
  bool out_ok = hubcore::block_ok(b, type_at, 4) && hubcore::block_ok(b, art_at, 4);
  if (t && bh::char_command(seat, cmd, &ty, &art) && out_ok) {
    gc::wr(b, type_at, (uint32_t)ty);
    gc::wr(b, art_at, (uint32_t)art);
    return;
  }
  if (int st = t && out_ok ? chg::command_slot(b, *t, ctrl, cmd) : 0) {
    gc::wr(b, type_at, 0u);
    gc::wr(b, art_at, 0xFFFFFFFFu);
    if (!InterlockedExchange(&chg::g_seat[seat - 12].cmd_slot_said, 1))
      logf("behaviour: seat %d: the host's command %d would start state %d, a script slot: no command (the mod's "
           "`commands` don't answer it)", seat, (int)cmd, st);
    return;
  }
  uint32_t base = t ? chg::g_seat[seat - 12].base : 0;
  if (!base) return;   // (cannot happen: the word points here only on a checked seat)
  uint64_t args[4] = {ctrl, (uint64_t)(uint32_t)cmd, type_at, art_at};
  hub::call(c, b, base + t->command.rva, args, 4);
}
// The voice cue (ctrl vtable entry 276, r3 ctrl, r4 the voice index 0-113 -> r3 the cue name, 0 none; every
// template's stock code reads only r4, `li r3,0; blr` is the "silent" answer): "no cue" while the player object whose
// ctrl this is has hod.mute_native_voice on (B-proxy-mute-voice-per-seat: one switch per player object, so two players
// on one host character never mute each other); any other player, or a ctrl with no host player record, gets the stock
// answer. The word points here only while some player of the seat is muted (charhost_before)
static void charhost_thunk_voice(void* c, uint8_t* b) {
  uint32_t ctrl = (uint32_t)reg(c, 3);
  int seat = ctrl && hubcore::block_ok(b, ctrl, 4) ? chg::character_id(b, ctrl) : -1;
  const ::charhost::Template* t = seat >= 12 && seat <= 15 ? bh::char_seat_template(seat) : nullptr;
  uint32_t base = t ? chg::g_seat[seat - 12].base : 0, entity = 0;
  if (t) {
    AcquireSRWLockShared(&chg::g_lk);
    if (chg::HostPlayer* hp = chg::player_by_ctrl(b, ctrl)) entity = hp->entity;
    ReleaseSRWLockShared(&chg::g_lk);
  }
  if (!base || (entity && bh::char_voice_muted(seat, entity))) {   // (no base: cannot happen, the word points here
    reg(c, 3) = 0;                                                 //  only on a checked seat: the silent answer)
    return;
  }
  uint64_t args[2] = {ctrl, (uint32_t)reg(c, 4)}, r3 = 0;
  if (!hub::call(c, b, base + t->voice_stock_rva, args, 2, &r3)) r3 = 0;
  reg(c, 3) = (uint64_t)(uint32_t)r3;
}
// The martial-art launcher's view of the same answer (features.h behaviour_martial_find): a host seat's `commands`
// entry for cmd, as charhost_thunk_command answers it; false: none (the stock query answers)
static bool behaviour_martial_host(uint8_t* b, uint32_t ctrl, int32_t cmd, int32_t* ty, int32_t* art) {
  int seat = ctrl ? chg::character_id(b, ctrl) : -1;
  return seat >= 12 && seat <= 15 && bh::char_seat_template(seat) && bh::char_command(seat, cmd, ty, art);
}
// Whether a host seat's stock command cmd starts one of its template's script slots (chg::command_slot): the launcher
// (features.h behaviour_martial_find) then skips it, as the martial query thunk answers "no command" for it, so
// hod.cast_skill can't start the mod's first script state through the stock answer (Maria: command 0 -> 37, type 10).
static bool behaviour_martial_slot(uint8_t* b, uint32_t ctrl, int32_t cmd) {
  int seat = ctrl ? chg::character_id(b, ctrl) : -1;
  const ::charhost::Template* t = seat >= 12 && seat <= 15 ? bh::char_seat_template(seat) : nullptr;
  return t && chg::command_slot(b, *t, ctrl, cmd) != 0;
}
