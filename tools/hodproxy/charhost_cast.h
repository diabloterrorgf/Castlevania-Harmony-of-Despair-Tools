// charhost_cast.h: casts of other templates on a host character, the game half of behaviour/bh_castroute.h
// (T-charmods-mix-mechanics option 2; docs/research/charhost/CAST_ROUTER_PLAN.md 3). OpenHoD only. Included by charhost.h
// inside its namespace, after the borrowed moves and charhost_mech.h.
//
// A cast group (charhost_groups.h, GroupStart::casts) takes no script slot and no borrowed move. cast_setup builds the
// donor's state objects 23 and 25 for the host's ctrl in the engine's own guest memory, as borrow_one builds a borrowed
// move's, and answers the six functions of the host image's own 23 / 25 (bh_charports.h routes; no vtable word is
// written). charhost_thunk_cast_* then run the donor's function or the host's, on the same registers and under no lock:
// a cast's code changes the state, which comes back to the setState thunk.
#pragma once

namespace chg {

struct CastMem {
  uint8_t* b;
  uint32_t rd(uint32_t a) const { return hubcore::rd(b, a); }
  void wr(uint32_t a, uint32_t v) const { hubcore::wr(b, a, v); }
};
static const uint32_t kCastPlayerBytes = (uint32_t)bh::kMaxCharMech * castroute::kPlaces * castroute::kObjBytes;
static_assert(kCastPlayerBytes * (uint32_t)kMaxHostPlayers <= 0x10000, "hub::block's size");

// The engine's calls of a routed 23 / 25 function: the object sits in slot 23 or 25 of a checked host seat's ctrl
static bool fork_ours_cast(uint8_t* b, uint32_t obj, uint32_t fn) {
  uint32_t ctrl = obj && hubcore::block_ok(b, obj, castroute::kFieldsTo) ? hubcore::rd(b, obj + castroute::kObjCtrl) : 0;
  return ctrl && fork_ours_ctrl(b, ctrl, fn) && castroute::place_of(CastMem{b}, ctrl, obj) >= 0;
}

// The six functions of the host image's own 23 / 25 answered for its seats; false and *why: not
static bool cast_routes(uint8_t* b, const Template& t, const SeatClone& sc, uint32_t ctrl, char* why, size_t whyn) {
  static const char* const kName[3] = {"char_cast_enter", "char_cast_update", "char_cast_exit"};
  const BorrowModule* hm = borrow_module(t.name);
  for (int p = 0; p < castroute::kPlaces; p++) {
    int st = castroute::kStateOf[p];
    const BorrowState* hs = hm ? borrow_state(*hm, st) : nullptr;
    uint32_t obj = hubcore::rd(b, ctrl + kStatesAt + 4u * (uint32_t)st),
             vt = obj && hubcore::block_ok(b, obj, castroute::kFieldsTo) ? hubcore::rd(b, obj) : 0;
    if (!hs || !vt || vt != sc.base + hs->vtable_rva)
      return snprintf(why, whyn, "host %s's state %d object has vtable %08X, not its module's", t.name, st, (unsigned)vt), false;
    for (int w = 0; w < 3; w++) {
      uint32_t th = hub::thunk("behaviour", kName[w]);
      if (!th || !fork_word_wr(b, vt + 4u * (uint32_t)w, th, &fork_ours_cast))
        return snprintf(why, whyn, "host %s's state %d function %d could not be answered in source", t.name, st, w), false;
    }
  }
  return true;
}
// Group g's remaps (what its cast states ask setState for outside the group, plan 3.5) as host states: the slot of this
// set-up (filled) that holds the remap's donor state as a borrowed move. A remap into a state with no slot is left out
static int cast_remap_slots(const Template& t, const Group& g, const bh::CharBorrow* bo, int n, uint32_t filled,
                            castroute::Remap* out) {
  int k = 0;
  for (int p = 0; p < g.nstates && p < 3; p++)
    for (int i = 0; i < g.states[p].nremap && i < 4; i++) {
      const GroupRemap& r = g.states[p].remap[i];
      const int to = mech_slot_of(t, g, r.to, bo, n, filled);
      bool twice = false;
      for (int j = 0; j < k; j++) twice = twice || out[j].from == r.from;
      if (to > 0 && to < 54 && !twice && k < castroute::kMaxRemaps) out[k++] = {r.from, (uint8_t)to};
    }
  return k;
}
// The remaps the seat's cast groups declare into one of its borrowed moves (the data alone: held_install installs the
// setState thunk for them, before the set-up knows which borrows it built)
static int cast_remaps(int seat, const Template& t) {
  uint8_t list[bh::kMaxCharMech];
  const int nm = bh::char_mechanics(seat, list, bh::kMaxCharMech);
  bh::CharBorrow bo[bh::kMaxCharBorrows];
  const int n = nm > 0 ? bh::char_borrows(seat, bo, bh::kMaxCharBorrows) : 0;
  int k = 0;
  for (int m = 0; m < nm && n > 0; m++) {
    if (list[m] >= kNumGroups || kGroups[list[m]].start != GroupStart::casts || !strcmp(kGroups[list[m]].donor, t.name)) continue;
    castroute::Remap r[castroute::kMaxRemaps];
    k += cast_remap_slots(t, kGroups[list[m]], bo, n, ~0u, r);   // (every borrow as if built)
  }
  return k;
}

// Group g's donor objects for ctrl at guest address at; false and *why: that group is off
static bool cast_build(void* c, uint8_t* b, const Template& t, const SeatClone& sc, uint32_t ctrl, const Group& g, uint32_t at,
                       const bh::CharBorrow* bo, int nbo, uint32_t filled, castroute::Donor* out, char* why, size_t whyn) {
  int d = template_index(g.donor);
  const BorrowModule* dm = d >= 0 ? borrow_module(g.donor) : nullptr;
  if (!dm) return snprintf(why, whyn, "no construction data for %s", g.donor), false;
  castroute::Donor x{};
  const int states[castroute::kPlaces] = {g.cast_ground, g.cast_air};
  for (int p = 0; p < castroute::kPlaces; p++) {
    const BorrowState* bs = borrow_state(*dm, states[p]);
    if (!bs || bs->why || bs->tail || bs->size > castroute::kObjBytes || bs->size < castroute::kFieldsTo)
      return snprintf(why, whyn, "%s state %d can't cast for another character (%s)", g.donor, states[p],
                      !bs ? "no data" : bs->why ? bs->why : bs->tail ? "it uses its own module's ctrl fields" : "its object's size"),
             false;
    uint32_t ctor = 0;
    if (!donor_state(c, b, d, *dm, *bs, hubcore::rd(b, sc.base + t.alloc_word_rva), &x.vt[p], &ctor, why, whyn)) return false;
    x.obj[p] = at + (uint32_t)p * castroute::kObjBytes;
    if (!donor_object(c, b, x.obj[p], castroute::kObjBytes, ctrl, *bs, ctor))
      return snprintf(why, whyn, "the constructor %08X of %s state %d did not run", (unsigned)ctor, g.donor, states[p]), false;
    hubcore::wr(b, x.obj[p], x.vt[p]);
  }
  // (its own TryHurt, plain or the title update's: hurt in its update calls that, not the host's; hurt_react)
  const Template& dt = kTemplates[d];
  const int tu2 = g_donor[d].tu2;
  const uint32_t hurt = tu2 >= 0 && tu2 < kNumBaseTu2 ? kBaseTu2[tu2].tryhurt.rva : tu2 < 0 ? dt.tryhurt.rva : 0;
  x.base = dm->image_base;
  x.hurt_ret = hurt ? x.base + hurt + kTryHurtRet : 0;
  x.nremap = (uint8_t)cast_remap_slots(t, g, bo, nbo, filled, x.remap);
  x.cls = g.cast_class;
  *out = x;
  return true;
}
// The seat's cast groups at a set-up, for the player record rec: the donors that can cast, at their groups' indexes
// (filled: the slots borrow_setup filled, for the remaps)
static void cast_setup(void* c, uint8_t* b, int seat, const Template& t, const SeatClone& sc, uint32_t ctrl, int rec,
                       uint32_t filled, CharCasts* out) {
  uint8_t list[bh::kMaxCharMech];
  int nm = bh::char_mechanics(seat, list, bh::kMaxCharMech);
  bh::CharBorrow bo[bh::kMaxCharBorrows];
  const int nbo = nm > 0 ? bh::char_borrows(seat, bo, bh::kMaxCharBorrows) : 0;
  bool routed = false;
  for (int k = 0; k < nm; k++) {
    if (list[k] >= kNumGroups || kGroups[list[k]].start != GroupStart::casts) continue;
    const Group& g = kGroups[list[k]];
    char why[200] = {};
    uint32_t blk = hub::block("behaviour-charhost-cast", kCastPlayerBytes * (uint32_t)kMaxHostPlayers, c, b);
    uint32_t at = blk + kCastPlayerBytes * (uint32_t)rec + (uint32_t)(k * castroute::kPlaces) * castroute::kObjBytes;
    if (!strcmp(g.donor, t.name)) snprintf(why, sizeof why, "the character's own module casts them");
    else if (!blk || rec < 0) snprintf(why, sizeof why, "no guest memory for its state objects");
    else if (routed || (routed = cast_routes(b, t, sc, ctrl, why, sizeof why)))
      cast_build(c, b, t, sc, ctrl, g, at, bo, nbo, filled, &out->d[k], why, sizeof why);
    const castroute::Donor& x = out->d[k];
    if (x.cls) logf("behaviour: casts: seat %d: %s %s on (item class %d)", seat, g.donor, g.name, g.cast_class);
    else logf("behaviour: casts: seat %d: %s %s off: %s", seat, g.donor, g.name, why);
    for (int i = 0; x.cls && i < x.nremap; i++)
      logf("behaviour: casts: seat %d: %s's setState(%d) asks for state %d", seat, g.donor, x.remap[i].from, x.remap[i].to);
  }
}
// setState(st) asked from return address lr on ctrl (the setState thunk): what a cast donor's code asks for, as host
// states (castroute::request: st itself when it isn't a donor's call or has no remap; 0: already there, dropped)
static int cast_request(uint8_t* b, uint32_t ctrl, uint32_t lr, int st) {
  const int cur = (int)gc::get(b, gc::F::player_ctrl_state, ctrl);
  int to = st;
  AcquireSRWLockShared(&g_lk);
  if (const HostPlayer* hp = player_by_ctrl(b, ctrl)) to = castroute::request(hp->cast, lr, st, cur);
  ReleaseSRWLockShared(&g_lk);
  return to;
}
// Is lr the return of a cast donor's own TryHurt's setState call on ctrl (hurt during the donor's update; hurt_react)
static bool cast_hurt_call(uint8_t* b, uint32_t ctrl, uint32_t lr) {
  bool yes = false;
  AcquireSRWLockShared(&g_lk);
  if (const HostPlayer* hp = player_by_ctrl(b, ctrl)) yes = castroute::hurt_call(hp->cast, lr);
  ReleaseSRWLockShared(&g_lk);
  return yes;
}
// State `to` forced on ctrl by us (a mod's script, a group's trigger, a native_off redirect), which setState never follows
// with the old state's exit, while a cast runs (ctrl+608 2-5): the running state's reset (word 4) first, as the donors'
// own changes do (plan 3.4: else +608 keeps the cast's kind, entry 250 stays busy and no attack works; in the air too:
// states 1-16 and 22 share one reset that ends it, 23-25 have theirs). Only on a player with cast groups
static void cast_reset_forced(void* c, uint8_t* b, uint32_t ctrl, int to) {
  if (!ctrl || !hubcore::block_ok(b, ctrl + castroute::kRequest, 4) || !castroute::running(hubcore::rd(b, ctrl + castroute::kRequest)))
    return;
  const int cur = (int)gc::get(b, gc::F::player_ctrl_state, ctrl);
  if (cur <= 0 || cur >= 54 || to <= 0 || to == cur) return;
  bool any = false;
  int seat = -1;
  AcquireSRWLockShared(&g_lk);
  if (const HostPlayer* hp = player_by_ctrl(b, ctrl)) any = hp->cast.any(), seat = hp->seat;
  ReleaseSRWLockShared(&g_lk);
  if (!any) return;
  const uint32_t kind = hubcore::rd(b, ctrl + castroute::kRequest);
  mech_reset(c, b, ctrl, cur);
  static volatile LONG said;
  if (!InterlockedExchange(&said, 1))
    logf("behaviour: casts: seat %d: state %d forced during a cast (kind %u): state %d's reset first, kind now %u (logged once)",
         seat, to, (unsigned)kind, cur, (unsigned)hubcore::rd(b, ctrl + castroute::kRequest));
}

// The player object with this ctrl goes away (the player destructor): its donors and its groups with it. The ctrl's address may be
// another player's next
static void cast_player_gone(uint32_t ctrl) {
  AcquireSRWLockExclusive(&g_lk);
  for (auto& p : g_hp)
    if (p.ctrl == ctrl && ctrl) {
      p.cast = CharCasts{};
      for (auto& r : p.mech) r = MechRun{};
    }
  ReleaseSRWLockExclusive(&g_lk);
}

}  // namespace chg

// Entry 112's question about a request (bh_charuuid.h g_cast_ask; castroute::Ask): the group of the character behind ctrl
// that casts this class. A group of the host's own template is the module's own affair
static int charhost_cast_ask(uint8_t* b, uint32_t ctrl, uint32_t kind, uint32_t index, uint32_t cls, bool in_air) {
  if (!castroute::asks(kind, cls)) return castroute::kOwn;
  const int seat = chg::character_id(b, ctrl);
  const ::charhost::Template* t = bh::seat_ok(seat) ? bh::char_seat_template(seat) : nullptr;
  if (!t) return castroute::kOwn;
  uint8_t list[bh::kMaxCharMech];
  const int n = bh::char_mechanics(seat, list, bh::kMaxCharMech);
  for (int k = 0; k < n; k++) {
    if (list[k] >= ::charhost::kNumGroups) continue;
    const ::charhost::Group& g = ::charhost::kGroups[list[k]];
    if (g.start != ::charhost::GroupStart::casts || g.cast_class != cls) continue;
    if (!strcmp(g.donor, t->name)) return castroute::kOwn;
    castroute::Donor d{};
    AcquireSRWLockShared(&chg::g_lk);
    if (const chg::HostPlayer* hp = chg::player_by_ctrl(b, ctrl)) d = hp->cast.d[k];
    ReleaseSRWLockShared(&chg::g_lk);
    return castroute::ask(d, g.air_only, g.air, g.nair, index, in_air);
  }
  return castroute::kOwn;
}

static void charhost_player_gone(uint32_t ctrl) { chg::cast_player_gone(ctrl); }   // (bh_charuuid.h g_player_gone)

// Word w of the host's own 23 / 25 (r3 the state object): the cast's donor, else the function the word holds
// An enter's donor k is still a cast group of the character behind ctrl, with its class (the mod removed or changed after
// the set-up: entry 112 answers by the character's groups now, so the host casts its own)
static bool charhost_cast_listed(uint8_t* b, uint32_t ctrl, int k, uint8_t cls) {
  const int seat = chg::character_id(b, ctrl);
  const ::charhost::Template* t = bh::seat_ok(seat) ? bh::char_seat_template(seat) : nullptr;
  uint8_t list[bh::kMaxCharMech];
  const int n = t ? bh::char_mechanics(seat, list, bh::kMaxCharMech) : 0;
  if (k < 0 || k >= n || list[k] >= ::charhost::kNumGroups) return false;
  const ::charhost::Group& g = ::charhost::kGroups[list[k]];
  return g.start == ::charhost::GroupStart::casts && g.cast_class == cls && strcmp(g.donor, t->name) != 0;
}
static void charhost_cast_call(void* c, uint8_t* b, int w) {
  const uint32_t obj = (uint32_t)reg(c, 3), ctrl = gc::rd(b, obj + castroute::kObjCtrl);
  const chg::CastMem m{b};
  const int p = castroute::place_of(m, ctrl, obj);
  int k = -1, seat = -1;
  bool first = false;
  uint8_t enters = 0;
  castroute::Donor d{};
  int want = -1;   // (an enter: the donor its request picks, checked against the character's groups now, unlocked)
  uint8_t want_cls = 0;
  if (p >= 0 && w == castroute::kEnter) {
    AcquireSRWLockShared(&chg::g_lk);
    if (const chg::HostPlayer* hp = chg::player_by_ctrl(b, ctrl))
      if ((want = castroute::pick(hp->cast, gc::rd(b, ctrl + castroute::kRequest), gc::rd(b, ctrl + castroute::kClass))) >= 0)
        want_cls = hp->cast.d[want].cls;
    ReleaseSRWLockShared(&chg::g_lk);
  }
  const bool gone = want >= 0 && !charhost_cast_listed(b, ctrl, want, want_cls);
  AcquireSRWLockExclusive(&chg::g_lk);
  chg::HostPlayer* hp = p >= 0 ? chg::player_by_ctrl(b, ctrl) : nullptr;
  if (hp && gone) {
    hp->cast.on = -1, hp->cast.last = -1, hp->cast.enters++;
  } else if (hp && hp->cast.any() && (k = castroute::begin(m, hp->cast, ctrl, obj, p, w)) >= 0) {
    d = hp->cast.d[k], seat = hp->seat, enters = hp->cast.enters;
    if (const uint64_t bit = 1ull << (k * castroute::kPlaces + p); w == castroute::kEnter)   // (a landing reaches 23 with none)
      first = !(hp->cast_said & bit), hp->cast_said |= bit;
  }
  ReleaseSRWLockExclusive(&chg::g_lk);
  if (gone) {
    static volatile LONG said;
    if (!InterlockedExchange(&said, 1))
      logf("behaviour: casts: ctrl %08X: class %u's cast group is no longer the character's: its own cast (logged once)",
           (unsigned)ctrl, (unsigned)want_cls);
  }
  if (first) {   // (one line per player, donor and place: the game check reads it)
    uint8_t list[bh::kMaxCharMech];
    const int n = bh::char_mechanics(seat, list, bh::kMaxCharMech);
    const ::charhost::Group* g = k < n && list[k] < ::charhost::kNumGroups ? &::charhost::kGroups[list[k]] : nullptr;
    logf("behaviour: casts: seat %d: %s's %s cast runs: class %u index %u, kind %u, state %u", seat, g ? g->donor : "?",
         p == castroute::kAir ? "air" : "ground", (unsigned)gc::rd(b, ctrl + castroute::kClass), (unsigned)gc::rd(b, ctrl + 312),
         (unsigned)gc::rd(b, ctrl + castroute::kRequest), (unsigned)gc::rd(b, ctrl + 572));
  }
  const uint32_t fn = gc::rd(b, (k >= 0 ? d.vt[p] : gc::rd(b, obj)) + 4u * (uint32_t)w);
  auto run = reinterpret_cast<hub::Fn>(chg::fork_host_fn(fn));   // (its own code: never this answer again)
  if (!run) {   // (cannot happen: the host's was routed, so it has code; a donor's was read at the set-up)
    static volatile LONG said;
    if ((uint32_t)InterlockedExchange(&said, (LONG)fn) != fn) logf("behaviour: casts: no code at %08X: skipped", (unsigned)fn);
    return;
  }
  *(uint64_t*)((uint8_t*)c + HOD_CTX_CTR) = fn;   // (as the call of that function would have set it)
  if (k >= 0) reg(c, 3) = d.obj[p];
  run(c, b);
  if (k < 0) return;
  bool nested = false;   // (an enter inside the donor's function chose again: its end has filled the object)
  AcquireSRWLockShared(&chg::g_lk);
  if (const chg::HostPlayer* q = chg::player_by_ctrl(b, ctrl)) nested = castroute::nested(q->cast, enters);
  ReleaseSRWLockShared(&chg::g_lk);
  if (!nested) castroute::end(m, d, obj, p);
}
static void charhost_thunk_cast_enter(void* c, uint8_t* b) { charhost_cast_call(c, b, castroute::kEnter); }
static void charhost_thunk_cast_update(void* c, uint8_t* b) { charhost_cast_call(c, b, castroute::kUpdate); }
static void charhost_thunk_cast_exit(void* c, uint8_t* b) { charhost_cast_call(c, b, castroute::kExit); }
