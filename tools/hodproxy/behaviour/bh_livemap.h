// bh_livemap.h: a table of live game objects by guest address that grows with them (T-recomp-fork-nolimit-script-tables,
// OPENHOD_LIMITS.md 6.2 no. 5). Used by features.h for the declared enemies' module objects and the declared shots.
//
// Before: fixed tables of 512 enemies and 1,024 shots, 16 probes from the hash, then a LIVE entry was overwritten (its
// script state and death sequence lost); with the objects' allocation stride the hash reached only a few of the places.
// Now: open addressing with linear probes, a power-of-two size that doubles. Entries are never removed one by one: a put
// that would fill the table past half first rebuilds it, keeping only the pairs `live` still accepts (the dead ones are
// the stale entries of destroyed objects), at a size of at least four times what it keeps. So a put costs O(1) on
// average, and the table follows the stage's live objects, also down again.
//
// Threads: the map has no lock of its own. Its users hold one SRW lock (features.h g_bh_enemy_lk): shared for find
// and for reading or writing an entry's own fields, exclusive for put and clear. A rebuild moves the entries, so a
// pointer from find or put is good only until the lock is released; no caller keeps one past that (they look again).
// Real bound: memory (one State per place; 2^31 places).
#pragma once
#include <cstdint>
#include <cstdlib>
#include <new>

namespace bh {

// State: trivially copyable, all-zero = empty; Key: its member that holds the object's guest address (never 0)
template <class State, uint32_t State::*Key>
struct LiveMap {
  static constexpr uint32_t kFirst = 512;   // (the first table: the old fixed size, no rebuild for small stages)
  State* slot = nullptr;
  uint32_t cap = 0, used = 0;   // places, and places holding a key (live or not yet found dead)

  uint32_t home(uint32_t key) const { return (uint32_t)(((uint64_t)key * 0x9E3779B97F4A7C15ull) >> 32) & (cap - 1); }
  // the entry of key, or nullptr (a dead entry too: the caller checks the pair)
  State* find(uint32_t key) const {
    if (!slot || !key) return nullptr;
    for (uint32_t s = home(key);; s = (s + 1) & (cap - 1)) {
      if (slot[s].*Key == key) return &slot[s];
      if (!(slot[s].*Key)) return nullptr;
    }
  }
  // key's entry, made anew (all zero but the key) or the one it had (fresh: true when made); nullptr when out of memory
  // and the table is full. live(const State&): the pair still stands (dead ones are dropped at a rebuild)
  template <class Live>
  State* put(uint32_t key, Live&& live, bool* fresh = nullptr) {
    if (!key) return nullptr;
    if (State* e = find(key)) {
      if (fresh) *fresh = false;
      return e;
    }
    if ((uint64_t)(used + 1) * 2 > cap) rebuild(live);
    if (!slot || used + 1 >= cap) return nullptr;   // (no memory for a bigger table and this one is full)
    uint32_t s = home(key);
    while (slot[s].*Key) s = (s + 1) & (cap - 1);
    slot[s] = State{};
    slot[s].*Key = key;
    used++;
    if (fresh) *fresh = true;
    return &slot[s];
  }
  template <class Live>
  void rebuild(Live&& live) {
    uint32_t keep = 0;
    for (uint32_t s = 0; s < cap; s++)
      if (slot[s].*Key && live(slot[s])) keep++;
    uint32_t want = kFirst;
    while (want < 0x80000000u && want < (uint64_t)(keep + 1) * 4) want *= 2;
    State* n = static_cast<State*>(calloc(want, sizeof(State)));
    if (!n) return;   // (keeps the old table: the put still fits while it has a free place)
    State* old = slot;
    uint32_t old_cap = cap;
    slot = n, cap = want, used = 0;
    for (uint32_t s = 0; s < old_cap; s++)
      if (old[s].*Key && live(old[s])) {
        uint32_t t = home(old[s].*Key);
        while (slot[t].*Key) t = (t + 1) & (cap - 1);
        slot[t] = old[s];
        used++;
      }
    free(old);
  }
  void clear() {
    free(slot);
    slot = nullptr, cap = used = 0;
  }
  template <class Fn>
  void each(Fn&& fn) {   // (fn may change an entry's state, never its key)
    for (uint32_t s = 0; s < cap; s++)
      if (slot[s].*Key) fn(slot[s]);
  }
};

}  // namespace bh
