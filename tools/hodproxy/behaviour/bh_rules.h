// bh_rules.h: the lock-free declared tables (spec v0.6 A, v0.7 A, v0.8, v0.9, v0.10, v0.12; item 7): skill claims,
// damage rules, attack rules, modifiers and body overrides. Each mod keeps an authoring copy of each table (changed
// only by its own entries, under its lock) and publishes it as one immutable snapshot (bh_snapshot.h) that hooks on any
// worker read with no mod lock and no script:
//   - claims: (kind, index[, player]) -> handled / refuse / native, with an MP cost the owner's machine checks and spends
//     (v0.8/v0.9); a mod's added rows (`row` lines in behaviour.txt) are pre-claimed at load (refuse, or native) before
//     any script runs, can be changed but never removed, and answer their default once the mod is off (v0.9/v0.10/
//     v0.12). A claim that matches a cast decides it (the first non-native in chain order) and makes the cast handlers
//     notifications (queued to the player, v0.8);
//   - damage rules: on a player's incoming damage, before the hurt chain: cancel / set / scale / absorb / strip_status,
//     filtered by elements and statuses (v0.6 A, v0.9); with heals (v0.47) on the heals that reach the damage hook too
//     (heal colliders, ally strikes; not potions, blood or hod.heal); a mod's own enemies as targets (v0.47);
//   - attack rules: elements added to a player's attack builds, for n swings or s seconds (v0.8, v0.10: a swing is a
//     new weapon object; its coverage is fixed at its start);
//   - modifiers: mp_gain (add and scale, a source filter; v0.7 A/E) and str (the STR total and the status screen's
//     summary, features.h); other stats need their hooks;
//   - body overrides: per player, a frame map, a palette and hide, read by the body draw (v0.7 A).
// Rules have stable ids; their counters (swings, hits) live beside the snapshots in fixed slots (v0.9). A reader that
// sees the mod's off flag answers as withdrawn (v0.10): its added rows give their default, everything else is ignored.
// Rules and claims made outside the load are stage rules (dropped at the stage clear; a load claim changed outside the
// load returns to its load answer); a publish that can't go out yet stays pending and is retried at the drain points
// (rules_flush, v0.9). Plain C (no Lua, no game call); the authoring copies are touched only under the mod's lock.
#pragma once
#include <new>
#include <vector>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <cmath>
#include "bh_snapshot.h"
#include "bh_livemap.h"
#include "bh_stable.h"
#include "bh_clock.h"
#include "bh_objects.h"
#include "bh_ability.h"

namespace bh {

#ifdef HOD_FORK_HOST   // (OpenHoD: any number of each in one mod: the tables grow, their memory counts in its 16 MB)
static const int kMaxClaims = INT32_MAX, kMaxRows = INT32_MAX;
static const int kMaxDamageRules = INT32_MAX, kMaxAttackRules = INT32_MAX, kMaxModifiers = INT32_MAX;
static const int kMaxBodyOverrides = INT32_MAX;
#else
static const int kMaxClaims = 64, kMaxRows = 64;
static const int kMaxDamageRules = 64, kMaxAttackRules = 64, kMaxModifiers = 64;
static const int kMaxBodyOverrides = 16;
#endif
#ifdef HOD_FORK_HOST
static const int kMaxBodyMap = 65536, kMaxBodyTint = INT32_MAX;   // (one entry for each frame number there is; any number of colours)
#else
static const int kMaxBodyMap = 32, kMaxBodyTint = 8;
#endif
static const int kFreeBodyWords = 16 * (2 * 32 + 8);   // (the older proxy's most: not counted, as kFreeBodies)
static const int kFreeRules = 64, kFreeBodies = 16;   // (so many of a table don't count in the mod's 16 MB: mem_list_bytes)
static const int kRulesPurgeAt = 64;   // (a table this long first drops its expired rules: rules_make_room)

enum RuleTable : uint8_t { RT_CLAIM = 0, RT_DAMAGE, RT_ATTACK, RT_MODIFIER, RT_BODY, RT_COUNT };
enum ClaimResult : uint8_t { CR_NATIVE = 0, CR_HANDLED = 1, CR_REFUSE = 2 };   // (bh_api.h's CastAnswer values)
enum DamageOp : uint8_t { DO_NONE = 0, DO_CANCEL, DO_SCALE, DO_SET, DO_ABSORB };   // (absorb: v0.47, players)
enum DamageHeals : uint8_t { DH_DAMAGE = 0, DH_BOTH, DH_ONLY };   // (heals, v0.47: which a rule acts on)
enum ModStat : uint8_t { MS_MP_GAIN = 1, MS_STR, MS_INT, MS_DEF, MS_LCK, MS_ATK, MS_SPEED, MS_JUMP,
                       MS_ATTACK_SPEED, MS_MP_REGEN, MS_AIR_JUMPS, MS_BACKDASH, MS_KICK, MS_CAN_KICK,
                       MS_AIR_BACKDASH, MS_ABILITY, MS_GRAVITY, MS_SUBWEAPON_COST, MS_LAST = MS_SUBWEAPON_COST };
// (ability: an equipment ability granted, its id 1-43 in the modifier's source; the chain starts from 0 and its result
// is added to the equipment sum by the game's own rule for that id: bh_ability.h, features.h behaviour_ability_sum)
// (air_jumps: the air jumps before landing, from the native count; backdash: the ground backdash's speed in percent
// (body+400); kick: the dive kick's speed in percent; can_kick: may the player dive kick (0/1, from the module's own
// answer); air_backdash: backdashes in the air before landing (from 0); features.h behaviour_move_*, bh_move.h)
// (mp_regen: stats +0x2C, held by features.h behaviour_mp_regen each player update, K7 C4 prep)
// (the game's totals, any source: STR 82452658, INT 824526D0, physical DEF 82451AA8, LCK 822300F0, a weapon's physical attack
// value 824519C8 (which already holds STR's share); features.h hooks each. speed, jump and attack_speed: bh_move.h,
// applied around each player update and in the draws, features.h)
static const uint8_t kAnySource = 0xFF;
// A modifier's round (v0.47): applied to its value * scale + add, before its at_least / at_most
enum RoundMode : uint8_t { RM_NONE = 0, RM_FLOOR, RM_CEIL, RM_NEAREST };
static double rule_round(double v, uint8_t mode) {
  if (!std::isfinite(v)) return v;
  switch (mode) {
    case RM_FLOOR: return std::floor(v);
    case RM_CEIL: return std::ceil(v);
    case RM_NEAREST: return v < 0 ? -std::floor(-v + 0.5) : std::floor(v + 0.5);   // (half away from zero)
    default: return v;
  }
}

// When a hit last took HP from a player (damage rules' after_hit_seconds, v0.47): by handle, written by the damage hooks
// after the game applied the hit and read by ev_damage_rules. As many as were hit within the longest time a rule can ask
// for (kHurtKeepMs): older ones, and those whose handle is gone, are dropped when the table needs room.
// g_hurt_lk is a leaf lock; the table's memory is the bound (without it a hit isn't remembered).
struct HurtStamp {
  uint32_t slot, gen;   // the handle's slot (never 0) and generation: at most one live handle a slot
  uint64_t ms;
};
static const uint64_t kHurtKeepMs = 60000;   // (after_hit_seconds is at most 60)
static LiveMap<HurtStamp, &HurtStamp::slot> g_hurt_stamps;
static SRWLOCK g_hurt_lk = SRWLOCK_INIT;
static std::atomic<int> g_hurt_any{0};   // (0: nobody was hit since the last clear)
static void rules_note_hurt(uint64_t h, uint64_t now) {
  if (!h) return;
  AcquireSRWLockExclusive(&g_hurt_lk);
  if (HurtStamp* s = g_hurt_stamps.put(handle_index(h), [now](const HurtStamp& e) { return e.ms + kHurtKeepMs >= now; })) {
    s->gen = handle_gen(h), s->ms = now;
    g_hurt_any.store(1, std::memory_order_relaxed);
  }
  ReleaseSRWLockExclusive(&g_hurt_lk);
}
// The PC clock (ms) of h's last hit that took HP, 0 none known
static uint64_t rules_last_hurt(uint64_t h) {
  if (!h || !g_hurt_any.load(std::memory_order_relaxed)) return 0;
  AcquireSRWLockShared(&g_hurt_lk);
  const HurtStamp* s = g_hurt_stamps.find(handle_index(h));
  const uint64_t ms = s && s->gen == handle_gen(h) ? s->ms : 0;
  ReleaseSRWLockShared(&g_hurt_lk);
  return ms;
}
static void rules_hurt_stamps_clear() {
  AcquireSRWLockExclusive(&g_hurt_lk);
  g_hurt_stamps.clear();
  g_hurt_any.store(0, std::memory_order_relaxed);
  ReleaseSRWLockExclusive(&g_hurt_lk);
}

struct Claim {
  uint64_t h;          // its handle (0: none given yet, e.g. a row no script claimed)
  uint32_t id;
  int32_t order;
  int32_t kind, index;
  uint64_t player;     // 0: every player
  uint16_t char1;      // character: the index + 1 of the mod's host character whose seat it reaches only (0: any; v0.47)
  uint8_t result;
  uint8_t row_default; // an added row's answer while its mod is off
  bool added_row;
  bool at_load;        // made while the mod loaded (kept for the start); else a stage claim
  bool changed;        // a load claim changed outside the load (restored at the stage clear)
  float mp_cost;
  uint8_t load_result; // the load answer, cost and order (restored)
  float load_mp;
  int32_t load_order;
};
struct DamageRule {
  uint64_t h;
  uint32_t id;
  int32_t order;
  uint64_t target;     // a player handle, or one of the mod's own enemies (v0.47)
  uint32_t elements, status;   // when: any of these bits (0: every hit); both given: both
  uint8_t op;
  int32_t slot;        // its counter
  bool stage;
  double value;
  uint32_t strip;
  uint64_t expires_ms; // 0: no lifetime
  uint32_t after_hit_ms;   // only this long after a hit that took the target's HP (0: always; v0.47)
  uint8_t heals;       // DamageHeals (v0.47)
};
struct AttackRule {
  uint64_t h;
  uint32_t id;
  int32_t order;
  uint64_t player;
  uint32_t add;
  int32_t hits;        // swings (0: no count)
  int32_t slot;
  bool stage;
  uint64_t expires_ms;
  double scale;        // the covered swings' damage factor (1: none; v0.47: the attack answer's scale, 0-1000)
};
struct Modifier {
  uint64_t h;
  uint32_t id;
  int32_t order;
  uint64_t player;     // 0: every player
  uint8_t stat, source;
  bool stage;
  double add, scale;
  uint64_t expires_ms;
  int32_t weapon1;     // atk: the global weapon index + 1 the getter must be reading (0: every weapon)
  uint8_t lim;         // at_least / at_most set: bit 0 lo, bit 1 hi (DSS gaps 2: after value * scale + add)
  double lo, hi;
  uint8_t round;       // RM_*: after value * scale + add, before the limits (v0.47)
};
struct BodyOverride {
  uint64_t player;
  int32_t palette;     // -1: the game's
  uint32_t palette_of; // FNV-1 of a resource name whose palette table a frame_map frame draws with (0: none)
  bool hide;
  int32_t words;       // where its numbers start in the table's w: nmap pairs (from, to), then the ntint colours
  int32_t nmap;
  int32_t ntint;       // the body tint's colours (0: none; equipment effects 2026-12-03): 0xRRGGBB, blended in a loop
  uint32_t tint_ms;    // the loop's length (ntint 2 or more)
};

// The body tint at time ms (0xRRGGBB; 0xFFFFFF none): with one colour that colour, with more a blend from each to the
// next (the last back to the first) over tint_ms, each colour holding tint_ms / ntint of the loop
static uint32_t body_tint_at(const BodyOverride& b, const uint32_t* tint, uint64_t ms) {
  if (!b.ntint) return 0xFFFFFF;
  if (b.ntint == 1 || !b.tint_ms) return tint[0] & 0xFFFFFF;
  uint64_t t = (ms % b.tint_ms) * (uint64_t)b.ntint;   // (in units of tint_ms / ntint)
  int i = (int)(t / b.tint_ms), j = (i + 1) % b.ntint;
  uint32_t f = (uint32_t)((t % b.tint_ms) * 256 / b.tint_ms);   // 0-255 toward colour j
  uint32_t out = 0;
  for (int sh = 0; sh <= 16; sh += 8) {
    uint32_t a = (tint[i] >> sh) & 0xFF, c = (tint[j] >> sh) & 0xFF;
    out |= ((a * (256 - f) + c * f) >> 8) << sh;
  }
  return out;
}
// The body draw's vertex colour (823D2648's r8: 0xRRGGBBAA) with a tint: each of R, G, B times the tint's channel /
// 255 (rounded), the game's alpha kept
static uint32_t body_tint_apply(uint32_t rgba, uint32_t tint) {
  if ((tint & 0xFFFFFF) == 0xFFFFFF) return rgba;
  uint32_t out = rgba & 0xFF;
  for (int sh = 8; sh <= 24; sh += 8) {
    uint32_t g = (rgba >> sh) & 0xFF, t = (tint >> (sh - 8)) & 0xFF;
    out |= ((g * t + 127) / 255) << sh;
  }
  return out;
}

// One table's entries: as many as the mod makes, so an array that doubles
template <class T>
struct RuleSnap {
  int n = 0, cap = 0;
  T* r = nullptr;
  int wn = 0, wcap = 0;    // (the body overrides' frame maps and colours: of any length, so beside the entries)
  uint32_t* w = nullptr;
  RuleSnap() = default;
  RuleSnap(const RuleSnap&) = delete;
  RuleSnap& operator=(const RuleSnap&) = delete;
  ~RuleSnap() { free(r), free(w); }
};
template <class T>
static bool snap_room(RuleSnap<T>& s, int want) {   // (false: out of memory, nothing changed)
  if (want <= s.cap) return true;
  int c = s.cap ? s.cap : 16;
  while (c < want) {
    if (c > INT32_MAX / 2) return false;
    c *= 2;
  }
  T* q = static_cast<T*>(realloc(static_cast<void*>(s.r), sizeof(T) * (size_t)c));
  if (!q) return false;
  s.r = q, s.cap = c;
  return true;
}
template <class T>
static bool snap_words(RuleSnap<T>& s, int want) {   // (the same for w)
  if (want <= s.wcap) return true;
  uint32_t* q = static_cast<uint32_t*>(realloc(s.w, sizeof(uint32_t) * (size_t)want));
  if (!q) return false;
  s.w = q, s.wcap = want;
  return true;
}
typedef RuleSnap<Claim> ClaimSnap;
typedef RuleSnap<DamageRule> DamageSnap;
typedef RuleSnap<AttackRule> AttackSnap;
typedef RuleSnap<Modifier> ModifierSnap;
typedef RuleSnap<BodyOverride> BodySnap;

// A rule's counters, kept across republishes (by slot; a new rule in the slot resets them before it is published)
struct RuleCounter {
  std::atomic<uint32_t> uses;        // damage: hits it changed; attack: swings it covered
  std::atomic<uint64_t> last_weapon; // attack: the weapon object of the last build seen
  std::atomic<uint64_t> covered;     // attack: the weapon object whose swing it covers
  bool taken;                        // some rule has this slot (the mod's lock)
};
// A table's counters: hooks count in them with no lock, so they never move
struct RuleCounters {
  Stable<RuleCounter> c;
  int n = 0;   // made so far
};

// Live entries of every mod per table (a hook's fast path: none, nothing to read)
static std::atomic<int> g_rules_live[RT_COUNT];

struct ModRules {
  ClaimSnap claims;         // authoring copies (the mod's lock)
  DamageSnap damage;
  AttackSnap attack;
  ModifierSnap mods;
  BodySnap body;
  uint32_t next_id;
  int purge_at[RT_COUNT];   // the length at which a table drops its expired rules next (rules_make_room)
  int live[RT_COUNT];       // counted in g_rules_live
  uint8_t dirty;            // tables whose publish failed (out of memory): retried at the drain points
  SnapTable<ClaimSnap> t_claims;
  SnapTable<DamageSnap> t_damage;
  SnapTable<AttackSnap> t_attack;
  SnapTable<ModifierSnap> t_mods;
  SnapTable<BodySnap> t_body;
  RuleCounters ctr_damage, ctr_attack;
  bool wants_body;          // the mod may override the body (the draw hooks are installed only for such mods)
  std::atomic<bool> needs_flush;   // a publish is pending or failed: the next drain point retries (rules_flush)
};

static void rules_init(ModRules& r) {
  r.claims.n = r.damage.n = r.attack.n = r.mods.n = r.body.n = r.body.wn = 0;
  r.next_id = 1;
  for (int i = 0; i < RT_COUNT; i++) r.live[i] = 0, r.purge_at[i] = kRulesPurgeAt;
  r.dirty = 0;
  snap_init<ClaimSnap>(r.t_claims, nullptr);
  snap_init<DamageSnap>(r.t_damage, nullptr);
  snap_init<AttackSnap>(r.t_attack, nullptr);
  snap_init<ModifierSnap>(r.t_mods, nullptr);
  snap_init<BodySnap>(r.t_body, nullptr);
  r.ctr_damage.n = r.ctr_attack.n = 0;   // (rules_slot clears a counter when a rule takes it)
  r.wants_body = false;
  r.needs_flush.store(false);
}

// A copy of src as a new snapshot (empty ones too: readers then see n = 0); false when it couldn't go out now (out of
// memory, or pending behind a snapshot still read)
template <class S>
static bool rules_pub(SnapTable<S>& t, const S& src) {
  S* s = new (std::nothrow) S;
  if (!s) return false;
  if (!snap_room(*s, src.n) || !snap_words(*s, src.wn)) return delete s, false;
  s->wn = src.wn;
  if (src.wn) memcpy(s->w, src.w, sizeof(uint32_t) * (size_t)src.wn);
  s->n = src.n;
  if (src.n) memcpy(static_cast<void*>(s->r), src.r, sizeof(src.r[0]) * (size_t)src.n);
  return snap_publish(t, s);   // (false: pending, the retired one is still read; rules_flush sends it at a drain point)
}

static int rules_count(const ModRules& r, RuleTable t) {
  return t == RT_CLAIM ? r.claims.n : t == RT_DAMAGE ? r.damage.n : t == RT_ATTACK ? r.attack.n
       : t == RT_MODIFIER ? r.mods.n : r.body.n;
}

// Publishes table t of r (after a change); a failure leaves it dirty for the next flush. Keeps g_rules_live in step.
static void rules_publish(ModRules& r, RuleTable t) {
  int n = rules_count(r, t);
  g_rules_live[t].fetch_add(n - r.live[t]);
  r.live[t] = n;
  bool ok = t == RT_CLAIM      ? rules_pub(r.t_claims, r.claims)
            : t == RT_DAMAGE   ? rules_pub(r.t_damage, r.damage)
            : t == RT_ATTACK   ? rules_pub(r.t_attack, r.attack)
            : t == RT_MODIFIER ? rules_pub(r.t_mods, r.mods)
                               : rules_pub(r.t_body, r.body);
  if (ok) {
    r.dirty &= (uint8_t)~(1u << t);
  } else {
    r.dirty |= (uint8_t)(1u << t);   // (out of memory or pending: republished at the next drain point)
    r.needs_flush.store(true);
  }
}

// A drain point: dirty tables are published again, pending publishes go out (the mod's lock, or no entry running)
static void rules_flush(ModRules& r) {
  r.needs_flush.store(false);
  uint8_t d = r.dirty;
  for (int t = 0; t < RT_COUNT; t++)
    if (d & (1u << t)) rules_publish(r, (RuleTable)t);   // (sets needs_flush again if it still can't go out)
}

static void rules_release(uint64_t h) {
  if (h) handle_release(g_handles, h, now_ms());
}

// The stage rules of s go (their handles released); returns how many
template <class S>
static int rules_drop_stage(S& s) {
  int k = 0;
  for (int i = 0; i < s.n; i++)
    if (!s.r[i].stage) s.r[k++] = s.r[i];
    else rules_release(s.r[i].h);
  int gone = s.n - k;
  s.n = k;
  return gone;
}
// The counters after rules went: only the ones left keep theirs
template <class S>
static void rules_slots_sync(RuleCounters& c, const S& s) {
  for (int i = 0; i < c.n; i++) c.c[i].taken = false;
  for (int i = 0; i < s.n; i++) c.c[s.r[i].slot].taken = true;
}

// The stage clear: stage claims and rules go, load claims changed since return to their load answer, body overrides
// all go (they name the stage's players)
static void rules_stage_clear(ModRules& r) {
  bool c = false;
  int k = 0;
  for (int i = 0; i < r.claims.n; i++) {
    Claim& x = r.claims.r[i];
    if (!x.at_load) {
      rules_release(x.h);
      c = true;
      continue;
    }
    if (x.changed) {
      x.result = x.load_result, x.mp_cost = x.load_mp, x.order = x.load_order, x.changed = false;
      c = true;
    }
    r.claims.r[k++] = x;
  }
  r.claims.n = k;
  if (c) rules_publish(r, RT_CLAIM);
  if (rules_drop_stage(r.damage)) {
    rules_slots_sync(r.ctr_damage, r.damage);
    rules_publish(r, RT_DAMAGE);
  }
  if (rules_drop_stage(r.attack)) {
    rules_slots_sync(r.ctr_attack, r.attack);
    rules_publish(r, RT_ATTACK);
  }
  if (rules_drop_stage(r.mods)) rules_publish(r, RT_MODIFIER);
  for (int& at : r.purge_at) at = kRulesPurgeAt;
  if (r.body.n) {
    r.body.n = r.body.wn = 0;
    rules_publish(r, RT_BODY);
  }
}

// The fail-closed undo of the tables (v0.7 E, v0.9, v0.10): everything withdrawn but the added rows, which go back to
// their default and stay (their handles go with the mod's other handles). Returns how many entries went.
static int rules_undo(ModRules& r) {
  int gone = r.damage.n + r.attack.n + r.mods.n + r.body.n, k = 0;
  for (int i = 0; i < r.claims.n; i++) {
    Claim c = r.claims.r[i];
    if (!c.added_row) {
      gone++;
      continue;
    }
    c.result = c.load_result = c.row_default;
    c.mp_cost = c.load_mp = 0;
    c.changed = false;
    c.h = 0;
    r.claims.r[k++] = c;
  }
  r.claims.n = k;
  r.damage.n = r.attack.n = r.mods.n = r.body.n = r.body.wn = 0;
  rules_slots_sync(r.ctr_damage, r.damage);
  rules_slots_sync(r.ctr_attack, r.attack);
  for (int t = 0; t < RT_COUNT; t++) rules_publish(r, (RuleTable)t);
  return gone;
}

// The mod's tables go for good (its close; nothing reads them any more): every snapshot freed
template <class S>
static void rules_free_table(SnapTable<S>& t) {
  AcquireSRWLockExclusive(&t.wlk);
  delete t.pending;
  delete t.retired;
  delete t.cur.exchange(nullptr);
  t.pending = nullptr;
  t.retired = nullptr;
  ReleaseSRWLockExclusive(&t.wlk);
}
template <class T>
static void rules_free_copy(RuleSnap<T>& s) {
  free(s.r);
  s.r = nullptr, s.n = s.cap = 0;
  free(s.w);
  s.w = nullptr, s.wn = s.wcap = 0;
}
static void rules_free(ModRules& r) {
  for (int t = 0; t < RT_COUNT; t++) {
    g_rules_live[t].fetch_sub(r.live[t]);
    r.live[t] = 0;
  }
  rules_free_copy(r.claims);
  rules_free_copy(r.damage);
  rules_free_copy(r.attack);
  rules_free_copy(r.mods);
  rules_free_copy(r.body);
  rules_free_table(r.t_claims);
  rules_free_table(r.t_damage);
  rules_free_table(r.t_attack);
  rules_free_table(r.t_mods);
  rules_free_table(r.t_body);
  r.ctr_damage.c.reset(), r.ctr_attack.c.reset();
  r.ctr_damage.n = r.ctr_attack.n = 0;
}

// A free counter, its counts at 0 (taken once the caller sets it), or -1 when out of memory
static int rules_slot(RuleCounters& c) {
  int i = 0;
  while (i < c.n && c.c[i].taken) i++;
  RuleCounter* k = c.c.at((size_t)i);
  if (!k) return -1;
  k->taken = false;
  k->uses.store(0);
  k->last_weapon.store(0);
  k->covered.store(0);
  if (i == c.n) c.n++;
  return i;
}

template <class S>
static int rules_find(const S& s, uint32_t id) {
  for (int i = 0; i < s.n; i++)
    if (s.r[i].id == id) return i;
  return -1;
}

// Reader: f(const S*) between snap_read_begin and snap_read_end (f must not block or call scripts)
template <class S, class F>
static void rules_read(SnapTable<S>& t, F f) {
  SnapRead<S> rd;
  const S* s = snap_read_begin(t, rd);
  if (s) f(s);
  snap_read_end(rd);
}

// The added rows of every mod this start (the loader fills it, one thread, before any script runs): a mod may claim
// only its own added rows and the game's rows (v0.12)
struct RowReg {
  int32_t kind, index;
  uint16_t mod;
};
static std::vector<RowReg> g_rows;
// The mod (load index) that added row (kind, index), or -1
static int rules_row_owner(int32_t kind, int32_t index) {
  for (const RowReg& r : g_rows)
    if (r.kind == kind && r.index == index) return r.mod;
  return -1;
}

// The added item rows of no cast kind (behaviour.txt `item <type> <index>`, consumables; the loader fills it, one
// thread, before any script runs; read lock-free by the item hooks after): item_use / pickup answer "refuse" for one
// unless a registration of its mod answers (ITEM_EVENTS_RE.md §5.4)
struct ItemRowReg {
  int32_t type, index;
  uint16_t mod;
};
static std::vector<ItemRowReg> g_item_rows;
// Whether the item hooks are installed at boot (features.h): a mod has item rows, or its Lua / WASM names item_use or
// pickup (a plain search, as the strike hooks)
static std::atomic<bool> g_wants_items{false};
static int item_row_owner(int32_t type, int32_t index) {
  for (const ItemRowReg& r : g_item_rows)
    if (r.type == type && r.index == index) return r.mod;
  return -1;
}
static bool item_row_add(uint16_t mod, int32_t type, int32_t index) {
  try {
    g_item_rows.push_back({type, index, mod});
  } catch (...) {   // (no memory)
    return false;
  }
  return true;
}

// An added row of mod m pre-claimed at load (before its scripts): false when the mod's claims are full
static bool rules_add_row(ModRules& r, uint16_t mod, int32_t kind, int32_t index, bool native) {
  if (r.claims.n >= kMaxClaims || !snap_room(r.claims, r.claims.n + 1)) return false;
  try {
    g_rows.push_back({kind, index, mod});
  } catch (...) {   // (no memory)
    return false;
  }
  Claim c = {};
  c.id = r.next_id++;
  c.kind = kind, c.index = index;
  c.result = c.row_default = c.load_result = native ? CR_NATIVE : CR_REFUSE;
  c.added_row = c.at_load = true;
  r.claims.r[r.claims.n++] = c;
  rules_publish(r, RT_CLAIM);
  return true;
}

}  // namespace bh
