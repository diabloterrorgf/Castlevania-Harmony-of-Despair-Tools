// charhost_mech.h: mechanic groups of other templates on a host character (T-charmods-mix-mechanics;
// docs/research/charhost/CHARACTER_MIX_MECHANICS_DESIGN.md 4.2). OpenHoD only. Included by charhost.h after namespace
// chg; the groups are charhost_groups.h's kGroups (generated from tools/charhost/templates/*.json).
//
// A character's `mechanics` (bh::char_mechanics: kGroups indexes) need three things:
//   - the donor's states: ordinary borrowed moves (the entry's "borrow" list, borrow_setup). mech_setup finds the host
//     slot each one got; a group with a state that isn't borrowed, or whose borrow was refused, is off (one log line);
//   - its capability bits: charhost_caps, which the fork's answers of ctrl vtable entries 264 / 265 ask from the
//     player's creation on (src/hod/chars/modules_game.cpp). ctrl+528 is never written;
//   - (a cast group's states take no slot: charhost_cast.h)
//   - its trigger: mech_triggers, before the player's update, does what the donor's own Try function does (the checks in
//     its order; Charlotte rva 0x1B8A8, Shanoa 0x114D0, Soma 0x12F98). The base update then changes the state at once,
//     instead of running the host state's update. A command group (weapon skills, martial arts) has none: OpenHoD's port
//     of the game's command step asks charhost_commands for its typed input (CAST_ROUTER_PLAN.md 8.2).
// The triggers run for this machine's player only, as the donors' do (ctrl+556 = 1); copies get the state by PAMA.
#pragma once
#include "behaviour/bh_charcommand.h"

namespace chg {

static const uint32_t kGroundedAt = 308, kReadyAt = 596, kAtkAskedAt = 604, kMagnetIdAt = 532, kMagnetXAt = 536, kMagnetYAt = 540,
                      kMagnetTakenAt = 544, kRatioAt = 564, kSoulTypeAt = 756, kSoulAt = 760, kCostAt = 764, kBodyAt = 88,
                      kBodyXAt = 328, kBodyYAt = 332;
static const int kGetMp = 36, kAddMp = 37, kIsHurt = 39, kIsHeld = 42, kTakeMagnet = 138, kSetCost = 139, kAnchor = 164;
static const uint32_t kItemCostFn = 0x823CA298;     // exe: (item type, index) -> its MP cost (u16)
static const uint32_t kComponentFn = 0x82464870;    // exe: (the player's effect list, number, on, 0, 0)
static const uint32_t kComponentsAt = 2528;         // entity: that list
static const uint32_t kAnchorBytes = 16;            // (per player record: entry 164's four floats)

// ctrl's vtable entry e called with ctrl and up to 4 more words; false: it did not run
static bool mech_vcall(void* c, uint8_t* b, uint32_t ctrl, int e, std::initializer_list<uint32_t> more = {},
                       uint32_t* r3 = nullptr, const double* f1 = nullptr, double* f1_out = nullptr) {
  uint32_t vt = hubcore::rd(b, ctrl), fn = vt && hubcore::block_ok(b, vt + 4u * (uint32_t)e, 4) ? hubcore::rd(b, vt + 4u * (uint32_t)e) : 0;
  uint64_t args[5] = {ctrl}, out = 0;
  int n = 1;
  for (uint32_t v : more)
    if (n < 5) args[n++] = v;
  if (!fn || !hub::call(c, b, fn, args, n, &out, f1, f1_out)) return false;
  if (r3) *r3 = (uint32_t)out;
  return true;
}
// A yes / no entry (the low byte of its r3); `failed` when it did not run
static bool mech_ask(void* c, uint8_t* b, uint32_t ctrl, int e, bool failed) {
  uint32_t v = 0;
  return mech_vcall(c, b, ctrl, e, {}, &v) ? (v & 0xFF) != 0 : failed;
}

// The host slot that holds donor state `st` of group g (0: not borrowed, or its borrow was refused at this set-up)
static int mech_slot_of(const Template& t, const Group& g, int st, const bh::CharBorrow* bo, int n, uint32_t filled) {
  for (int i = 0; i < n; i++)
    if (bo[i].state == st && (filled >> bo[i].slot & 1) && !strcmp(kTemplates[bo[i].donor].name, g.donor)) return t.slots[bo[i].slot];
  return 0;
}
// A donor's `from` set as host states: 1-36 are the same states in every module, 37-52 the donor's own
static uint64_t mech_from(const Template& t, const Group& g, uint64_t from, const bh::CharBorrow* bo, int n, uint32_t filled) {
  uint64_t out = from & ((1ull << 37) - 1);
  for (int st = 37; st <= 52; st++)
    if (from >> st & 1)
      if (int s = mech_slot_of(t, g, st, bo, n, filled)) out |= 1ull << s;
  return out;
}
// The player record's groups at a set-up (filled: the slots borrow_setup filled). run[] has kMaxCharMech entries
static void mech_setup(int seat, const Template& t, uint32_t filled, MechRun* run) {
  uint8_t list[bh::kMaxCharMech];
  int nm = bh::char_mechanics(seat, list, bh::kMaxCharMech);
  bh::CharBorrow bo[bh::kMaxCharBorrows];
  int n = nm > 0 ? bh::char_borrows(seat, bo, bh::kMaxCharBorrows) : 0;
  for (int k = 0; k < nm; k++) {
    if (list[k] >= kNumGroups) continue;
    const Group& g = kGroups[list[k]];
    if (g.start == GroupStart::casts) continue;   // (no slot, no trigger: the game's own skill button, charhost_cast.h)
    MechRun r{};
    r.group1 = (uint8_t)(list[k] + 1);
    int missing = 0;
    for (int i = 0; i < g.nstates && !missing; i++)
      if (!mech_slot_of(t, g, g.states[i].state, bo, n, filled)) missing = g.states[i].state;
    if (missing) {
      logf("behaviour: mechanics: seat %d: %s %s off: %s state %d is in no slot", seat, g.donor, g.name, g.donor, missing);
      continue;
    }
    for (int i = 0; i < 3; i++)
      if (g.at[i].from) {
        r.from[i] = mech_from(t, g, g.at[i].from, bo, n, filled);
        r.to[i] = (uint8_t)(g.at[i].to > 0 ? mech_slot_of(t, g, g.at[i].to, bo, n, filled) : 0);
      }
    if (g.start == GroupStart::command) r.to[0] = (uint8_t)mech_slot_of(t, g, g.states[0].state, bo, n, filled);
    for (int i = 0; i < g.nsouls; i++) r.soul_to[i] = (uint8_t)mech_slot_of(t, g, g.souls[i].to, bo, n, filled);
    run[k] = r;
    logf("behaviour: mechanics: seat %d: %s %s on", seat, g.donor, g.name);
  }
}

// The running state's own reset (word 4 of its object's vtable), as the Try functions call it before setState
static void mech_reset(void* c, uint8_t* b, uint32_t ctrl, int st) {
  uint32_t obj = hubcore::rd(b, ctrl + kStatesAt + 4u * (uint32_t)st), vt = obj && hubcore::block_ok(b, obj, 4) ? hubcore::rd(b, obj) : 0,
           fn = vt && hubcore::block_ok(b, vt + 16, 4) ? hubcore::rd(b, vt + 16) : 0;
  uint64_t args[1] = {obj};
  if (fn) hub::call(c, b, fn, args, 1);
}
#ifdef CHARHOST_CAST
static void cast_reset_forced(void* c, uint8_t* b, uint32_t ctrl, int to);   // (charhost_cast.h)
#endif
static bool mech_start(void* c, uint8_t* b, uint32_t ctrl, int cur, int to, bool reset, double cost) {
  if (to <= 0) return false;
  if (reset) mech_reset(c, b, ctrl, cur);
#ifdef CHARHOST_CAST   // (no reset of its own, during a cast: the running state's reset first, CAST_ROUTER_PLAN.md 3.4)
  else cast_reset_forced(c, b, ctrl, to);
#endif
  if (!mech_vcall(c, b, ctrl, kSetStateEntry, {(uint32_t)to, 0})) return false;
  double pay = -cost;
  if (cost > 0) mech_vcall(c, b, ctrl, kAddMp, {}, nullptr, &pay);
  return true;
}

// `press` (Charlotte's charge, Alucard's mist, Maria's beasts, Jonathan's MP skill)
static bool mech_press(void* c, uint8_t* b, uint32_t ctrl, const Group& g, const MechRun& r, int st, int cur, uint32_t pressed) {
  if (!(pressed & g.button)) return false;
  int at = -1;
  for (int i = 0; i < 3 && at < 0; i++)
    if (r.to[i] && (r.from[i] >> st & 1)) at = i;
  if (at < 0 || mech_ask(c, b, ctrl, kIsHeld, true) || mech_ask(c, b, ctrl, kIsHurt, true)) return false;
  if (hubcore::rd(b, ctrl + kHurtKindAt)) return false;
  if (g.at[at].ready && !hubcore::rd8(b, ctrl + kReadyAt)) return false;
  if (g.entry_yes >= 0 && !mech_ask(c, b, ctrl, g.entry_yes, false)) return false;
  uint32_t cost = 0;
  if (g.cost_type >= 0) {
    uint64_t args[2] = {(uint32_t)g.cost_type, (uint32_t)g.cost_index}, out = 0;
    if (!hub::call(c, b, kItemCostFn, args, 2, &out)) return false;
    cost = (uint32_t)out & 0xFFFF;
  }
  double mp = 0;
  if (!mech_vcall(c, b, ctrl, kGetMp, {}, nullptr, nullptr, &mp) || mp < cost) return false;
  // (the donor's states read the cost at ctrl+764: the donor's creation sets it with this entry, so does this)
  if (g.cost_type >= 0)
    mech_vcall(c, b, ctrl, kSetCost, {(uint32_t)g.cost_type, (uint32_t)g.cost_index, cost, 0});
  return mech_start(c, b, ctrl, cur, r.to[at], true, cost);
}
// `guardian` (Soma): the pose of the equipped guardian soul; the exe starts the guardian itself (bit 0x80)
static bool mech_guardian(void* c, uint8_t* b, uint32_t ctrl, const Group& g, const MechRun& r, int st, int cur, uint32_t held) {
  if (!(held & g.button) || !(r.from[0] >> st & 1) || mech_ask(c, b, ctrl, kIsHeld, true)) return false;
  if (!hubcore::rd8(b, ctrl + kReadyAt) || hubcore::rd(b, ctrl + kSoulTypeAt) != 6) return false;
  uint32_t soul = hubcore::rd(b, ctrl + kSoulAt), mode = hubcore::rd(b, ctrl + kGroundedAt);
  for (int i = 0; i < g.nsouls; i++) {
    const GroupSoul& s = g.souls[i];
    if (s.soul != soul || !(s.air ? mode == 2 || mode == 3 : mode <= 1)) continue;
    double cost = (double)hubcore::rd(b, ctrl + kCostAt) * hubcore::rdf(b, ctrl + kRatioAt), mp = 0;
    if (!mech_vcall(c, b, ctrl, kGetMp, {}, nullptr, nullptr, &mp) || mp < (cost < 1.0 ? 1.0 : cost)) return false;
    bool reset = s.reset == SoulReset::yes ||
                 (s.reset == SoulReset::attack && hubcore::rd(b, ctrl + kAtkAskedAt) != kAtkKindNone &&
                  hubcore::rd(b, ctrl + kCtrlAtkKindAt) == kAtkKindNone);
    return mech_start(c, b, ctrl, cur, r.soul_to[i], reset, cost);
  }
  return false;
}
// `magnet` (Shanoa): the exe writes the nearest magnet point to ctrl+532-540 while bit 0x4 is answered
static bool mech_magnet(void* c, uint8_t* b, uint32_t p, uint32_t ctrl, const Group& g, MechRun& r, int rec, int st, int cur,
                        uint32_t held) {
  if (!(r.from[0] >> st & 1) || mech_ask(c, b, ctrl, kIsHeld, true) || mech_ask(c, b, ctrl, kIsHurt, true)) return false;
  if ((int)gc::get(b, gc::F::player_ctrl_next_state, ctrl)) return false;   // (entry 241)
  bool on = (held & g.button) != 0;
  uint32_t list = hubcore::rd(b, p + kComponentsAt);
  if (list && (on || r.component_on)) {
    uint64_t args[5] = {list, g.component, on ? 1u : 0u, 0, 0};
    hub::call(c, b, kComponentFn, args, 5);
    r.component_on = on;
  }
  if (!on) return false;
  uint32_t blk = hub::block("behaviour-charhost-mech", kAnchorBytes * (uint32_t)kMaxHostPlayers, c, b),
           body = hubcore::rd(b, ctrl + kBodyAt);
  if (!blk || blk == hub::kRefused || !body || !hubcore::block_ok(b, body + kBodyXAt, 8)) return false;
  uint32_t a = blk + kAnchorBytes * (uint32_t)rec;
  if (!mech_vcall(c, b, ctrl, kAnchor, {a, a + 4, a + 8, a + 12})) return false;   // (r8 = 0: a missing argument reads 0)
  float mx = hubcore::rdf(b, ctrl + kMagnetXAt), my = hubcore::rdf(b, ctrl + kMagnetYAt);
  float dx = mx - (hubcore::rdf(b, a) + hubcore::rdf(b, a + 8)) * 0.5f - hubcore::rdf(b, body + kBodyXAt),
        dy = my - (hubcore::rdf(b, a + 4) + hubcore::rdf(b, a + 12)) * 0.5f - hubcore::rdf(b, body + kBodyYAt);
  if (!(mx >= 0) || !(my >= 0) || !(dx * dx + dy * dy <= (float)g.radius * g.radius)) {
    hubcore::wr(b, ctrl + kMagnetTakenAt, 0xFFFFFFFFu);
    return false;
  }
  uint32_t fn = hubcore::rd(b, hubcore::rd(b, ctrl) + 4u * (uint32_t)kTakeMagnet);
  uint64_t args[2] = {ctrl, hubcore::rd(b, ctrl + kMagnetIdAt)};
  double f1 = mx, f2 = my;
  if (!hub::call_ex(c, b, fn, args, 2, nullptr, &f1, &f2, nullptr, 0)) return false;
  return mech_start(c, b, ctrl, cur, r.to[0], false, 0);
}

// The groups' triggers for this machine's player p, before its update. pressed / held: the pad's words as the game gave
// them (before native_off takes bits out). A next state already asked for counts as the state, as the update enters it
// first. At most one starts.
static void mech_triggers(void* c, uint8_t* b, uint32_t p, uint32_t ctrl, uint32_t held, uint32_t pressed) {
  MechRun run[bh::kMaxCharMech];
  int rec = -1;
  AcquireSRWLockShared(&g_lk);
  for (int i = 0; i < kMaxHostPlayers && rec < 0; i++)
    if (g_hp[i].entity == p && g_hp[i].ctrl == ctrl) rec = i, memcpy(run, g_hp[i].mech, sizeof run);
  ReleaseSRWLockShared(&g_lk);
  if (rec < 0) return;
  int cur = (int)gc::get(b, gc::F::player_ctrl_state, ctrl), next = (int)gc::get(b, gc::F::player_ctrl_next_state, ctrl),
      st = next ? next : cur;
  if (cur <= 0 || cur >= 54 || st <= 0 || st >= 54) return;
  for (int k = 0; k < bh::kMaxCharMech; k++) {
    if (!run[k].group1) continue;
    const Group& g = kGroups[run[k].group1 - 1];
    bool was = run[k].component_on, started = false;
    if (g.start == GroupStart::press) started = mech_press(c, b, ctrl, g, run[k], st, cur, pressed);
    else if (g.start == GroupStart::guardian) started = mech_guardian(c, b, ctrl, g, run[k], st, cur, held);
    else if (g.start == GroupStart::magnet) started = mech_magnet(c, b, p, ctrl, g, run[k], rec, st, cur, held);
    if (run[k].component_on != was) {
      AcquireSRWLockExclusive(&g_lk);
      if (g_hp[rec].entity == p && g_hp[rec].ctrl == ctrl) g_hp[rec].mech[k].component_on = run[k].component_on;
      ReleaseSRWLockExclusive(&g_lk);
    }
    if (started) return;
  }
}

}  // namespace chg

// The capability bits character `id` (a seat) adds and takes away: its groups' caps, and its native_off clear_bits groups
// at spawn (the same on every copy). Both come from the character's data alone, also after its mod fell: the exe builds
// the bits' effect objects at the player's creation, so the answer must not change during a stage.
// bh_charuuid.h g_char_caps; asked on the game's threads, at creation too.
static void charhost_caps(int id, uint32_t* set, uint32_t* clear) {
  *set = *clear = 0;
  const ::charhost::Template* t = bh::seat_ok(id) ? bh::char_seat_template(id) : nullptr;
  if (!t) return;
  uint8_t list[bh::kMaxCharMech];
  int n = bh::char_mechanics(id, list, bh::kMaxCharMech);
  for (int i = 0; i < n; i++)
    if (list[i] < ::charhost::kNumGroups) *set |= ::charhost::kGroups[list[i]].caps;
  const bh::HostChar* hc = bh::char_of_seat(id);
  uint32_t off = hc ? hc->off_start : 0;   // (not char_off_groups: that is 0 once the mod fell)
  for (int g = 0; g < t->noff; g++)
    if ((off >> g & 1) && t->off[g].kind == ::charhost::OK_CLEAR_BITS && t->off[g].at == 528) *clear |= t->off[g].mask;
}
// Whether character `id` (a seat) has group `name` of template `donor` (bh_charuuid.h g_char_group: the fork's item code
// asks it, the held Hellfire's level for `dark_magic`, CAST_ROUTER_PLAN.md 4). From its data alone, as charhost_caps
static bool charhost_has_group(int id, const char* donor, const char* name) {
  if (!donor || !name || !bh::seat_ok(id) || !bh::char_seat_template(id)) return false;
  uint8_t list[bh::kMaxCharMech];
  const int n = bh::char_mechanics(id, list, bh::kMaxCharMech);
  for (int i = 0; i < n; i++)
    if (list[i] < ::charhost::kNumGroups && !strcmp(::charhost::kGroups[list[i]].donor, donor) &&
        !strcmp(::charhost::kGroups[list[i]].name, name))
      return true;
  return false;
}
// The state a donor's code writes to ctrl+572 itself, past setState (Charlotte's 39 landing: 37), as the host's: the
// remap of the borrowed move the player is in. Any other ctrl: st. (bh_host.cpp openhod_borrow_state, the port's answer)
static int charhost_written_state(uint8_t* b, uint32_t ctrl, int st) {
  int seat = ctrl && hubcore::block_ok(b, ctrl + chg::kCtrlProbeAt, 4) ? chg::character_id(b, ctrl) : -1;
  return bh::seat_ok(seat) ? bh::char_borrow_remap(seat, (int)gc::get(b, gc::F::player_ctrl_state, ctrl), st) : st;
}
// The typed commands the player behind ctrl has from other templates, at most `max` rows; 0 for everybody else.
// bh_charuuid.h g_char_commands: OpenHoD's port of the command step (src/hod/chars/commands_game.cpp) asks it for every
// player with an input history, so it reads only what mech_setup kept.
static int charhost_commands(uint8_t* b, uint32_t ctrl, charcmd::Row* out, int max) {
  chg::MechRun run[bh::kMaxCharMech];
  bool have = false;
  int seat = -1;
  AcquireSRWLockShared(&chg::g_lk);
  if (const chg::HostPlayer* hp = ctrl ? chg::player_by_ctrl(b, ctrl) : nullptr) have = true, seat = hp->seat, memcpy(run, hp->mech, sizeof run);
  ReleaseSRWLockShared(&chg::g_lk);
  // (the record is found by address, and the game gives a new player an old one's: another character's, an official one
  //  too, must not get this one's commands. Its ctrl has no state object in the borrowed slot: it would stand still for good)
  if (have && chg::character_id(b, ctrl) != seat) return 0;
  if (have && bh::char_seat_off(seat)) return 0;   // (its mod fell: charhost_before ends its borrowed states and starts none)
  int n = 0;
  for (int k = 0; have && k < bh::kMaxCharMech && n < max; k++) {
    if (!run[k].group1 || !run[k].to[0]) continue;
    const ::charhost::Group& g = ::charhost::kGroups[run[k].group1 - 1];
    if (g.start != ::charhost::GroupStart::command) continue;
    charcmd::Row& r = out[n++];
    r = charcmd::Row{g.command_kind, run[k].to[0], g.art, {}, g.skills};
    static_assert(sizeof r.input == sizeof g.input);
    memcpy(r.input, g.input, sizeof r.input);
  }
  return n;
}
