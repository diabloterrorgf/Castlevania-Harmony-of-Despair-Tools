// bh_basemotions.h: base-module motions (spec "Base-module motions", 2026-12-05; v0.19 / v0.21 D's JSON "motions",
// follow-up 1 of v0.21 J). A mod's behaviour.txt `motion <template> <action> <anim>` lines name entries of a base-game
// character's motion table: word 0 of entry <action> becomes <anim> (the .opd animation index the game plays for that
// motion; word 1, the flags, is kept). Every player object holds its own copy of its module's table, inline at
// entity+0x74 (8 bytes per motion; charhost_tmpl.h kMotionsAt; copied from the module image when the player is made,
// sub_831C1290 for Charlotte), and the game reads that copy when a state starts a motion. So the engine writes the
// copy, not the image: features.h writes the words each player update, right after before_update (as hod.motion_map
// does for host characters), for every copy (local and remote: a remote copy plays the same animations here).
// Who: a player whose module is a base template (charhost.h base_template: the base game's own character of that
// module; host seats 12-15 have their own motions and are left alone), matched by template name. An entry whose mod is
// off is not written, and a word the engine changed goes back to what it held before the first change (only while it
// still holds the engine's value). Two mods may not name the same (template, action): the later one in load order is
// refused at load (the Mod Loader refuses it first). Nothing here names a character.
#pragma once
#include <windows.h>
#include <atomic>
#include <cstdint>
#include <cstring>
#include "../charhost_tmpl.h"
#include "bh_grow.h"
#include "bh_mod.h"

namespace bh {

static const int kMotionMaxAction = 1023, kMotionMaxAnim = 65535;
#ifdef HOD_FORK_HOST
static const int kMaxMotionLines = INT32_MAX;               // OpenHoD: no count of lines, per mod or in all
static const int kMotionWords = kMotionMaxAction + 1;       // (entries of one template: each action once)
#else
static const int kMaxMotionLines = 16;   // per mod (behaviour.txt `motion` lines)
static const int kMotionWords = 64;      // (of one template, every mod's: as many as there are in all)
#endif
static const int kMaxBaseMotions = 64;   // all mods together (the older proxy)
static const char kMotionsMark[] = "hodmotions 1";   // (the Mod Loader writes `motion` lines only for a proxy with this)

struct BaseMotion {
  const Mod* mod;
  const charhost::Template* t;
  int32_t action;
  uint32_t anim;
};
static Grow<BaseMotion, kMaxBaseMotions> g_bmo;
static SRWLOCK g_bmo_lk = SRWLOCK_INIT;
static std::atomic<int> g_bmo_count{0};   // (entries registered: 0 -> the player update does nothing)

// The mod that already names (t, action), or nullptr
static const Mod* base_motion_owner(const charhost::Template* t, int32_t action) {
  const Mod* m = nullptr;
  AcquireSRWLockShared(&g_bmo_lk);
  for (const BaseMotion& e : g_bmo)
    if (!m && e.t == t && e.action == action) m = e.mod;
  ReleaseSRWLockShared(&g_bmo_lk);
  return m;
}
// Registers one entry of mod m (load time). false: no room, or another mod names (t, action)
static bool base_motion_add(const Mod* m, const charhost::Template* t, int32_t action, uint32_t anim) {
  if (!m || !t || action < 0 || action > kMotionMaxAction || anim > (uint32_t)kMotionMaxAnim) return false;
  bool ok = false;
  AcquireSRWLockExclusive(&g_bmo_lk);
  bool clash = false;
  for (const BaseMotion& e : g_bmo) clash |= e.t == t && e.action == action;
  if (BaseMotion* e = clash ? nullptr : g_bmo.add()) *e = {m, t, action, anim}, ok = true;
  g_bmo_count.store((int)g_bmo.n, std::memory_order_relaxed);
  ReleaseSRWLockExclusive(&g_bmo_lk);
  return ok;
}
// Drops mod m's entries (its record goes: the tests' reset). The words go back at the next update of each player
static void base_motion_drop(const Mod* m) {
  AcquireSRWLockExclusive(&g_bmo_lk);
  uint32_t k = 0;
  for (uint32_t i = 0; i < g_bmo.n; i++)
    if (g_bmo[i].mod != m) g_bmo[k++] = g_bmo[i];
  g_bmo.n = k;
  g_bmo_count.store((int)k, std::memory_order_relaxed);
  ReleaseSRWLockExclusive(&g_bmo_lk);
}
// The live entries for template t (mods that are not off): ids and anims, at most max -> how many
static int base_motions_for(const charhost::Template* t, int32_t* id, uint32_t* anim, int max) {
  int n = 0;
  AcquireSRWLockShared(&g_bmo_lk);
  for (const BaseMotion& e : g_bmo)
    if (n < max && e.t == t && !e.mod->off.load(std::memory_order_relaxed)) id[n] = e.action, anim[n] = e.anim, n++;
  ReleaseSRWLockShared(&g_bmo_lk);
  return n;
}

// One player object's words: what each changed word held before the engine's first write (the game's, or a host
// mod's: never ours), and what the engine wrote. A new object (or a new module behind the same address) starts a new
// record: its table is a fresh copy.
struct BaseMotionRec {
  uint32_t entity, vt;   // (entity 0: a free record)
  uint64_t seen;         // (the last update's tick: a full table reuses the oldest record)
  int n;
  int32_t id[kMotionWords];
  uint32_t orig[kMotionWords], wrote[kMotionWords];
};
// The merge (pure: rd(index) / wr(index, value) reach word 0 of entry index of the player's table, count entries):
// entries no longer wanted get their old word back while they still hold ours; wanted ones are written when they
// differ. Ids outside the table are skipped. -> words written this call
template <class Rd, class Wr>
static int base_motion_apply(BaseMotionRec& r, int count, const int32_t* id, const uint32_t* anim, int n, Rd rd, Wr wr) {
  int w = 0;
  for (int i = 0; i < r.n;) {   // (ids no longer wanted: their words back)
    bool keep = false;
    for (int j = 0; j < n && !keep; j++) keep = id[j] == r.id[i];
    if (keep) {
      i++;
      continue;
    }
    if (rd(r.id[i]) == r.wrote[i]) wr(r.id[i], r.orig[i]), w++;   // (only over our own value)
    r.n--;
    r.id[i] = r.id[r.n], r.orig[i] = r.orig[r.n], r.wrote[i] = r.wrote[r.n];
  }
  for (int j = 0; j < n; j++) {
    if (id[j] < 0 || id[j] >= count) continue;
    uint32_t cur = rd(id[j]);
    int k = 0;
    while (k < r.n && r.id[k] != id[j]) k++;
    if (k == r.n) {
      if (r.n >= kMotionWords) continue;
      r.id[k] = id[j], r.orig[k] = cur, r.n++;
    }
    r.wrote[k] = anim[j];
    if (cur != anim[j]) wr(id[j], anim[j]), w++;
  }
  return w;
}
// The record for (entity, vt) among recs[nrec]: its own, else a free one or the oldest (reset). now: the tick
static BaseMotionRec* base_motion_rec(BaseMotionRec* recs, int nrec, uint32_t entity, uint32_t vt, uint64_t now) {
  BaseMotionRec* hit = nullptr;
  for (int i = 0; i < nrec && !hit; i++)
    if (recs[i].entity == entity) hit = &recs[i];
  if (hit && hit->vt != vt) *hit = {}, hit->entity = entity;   // (another module behind the address: a fresh copy)
  if (!hit) {
    for (int i = 0; i < nrec; i++)
      if (!hit || !recs[i].entity || (hit->entity && recs[i].seen < hit->seen)) hit = &recs[i];
    if (!hit) return nullptr;
    *hit = {}, hit->entity = entity;
  }
  hit->vt = vt, hit->seen = now;
  return hit;
}

}  // namespace bh
