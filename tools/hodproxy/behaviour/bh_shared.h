// bh_shared.h: a mod's hod.shared store (spec §2, §5.10, v0.3 B caps): values copied in and out between the mod's
// scripts (its Lua state and its WASM modules), never shared references.
//   - keys and values are counted in the mod's 16 MB, which is the only bound on OpenHoD; the older proxy also has at
//     most 256 keys and 256 KB per mod, and 256 entries in a table; keys are strings of 1-64 bytes;
//   - a value is a boolean, a number (integers kept as integers), a string of at most 4 KB, or a flat table: its
//     keys strings (≤64 bytes) or integers, values booleans, numbers or strings (≤4 KB); OpenHoD, api 2:
//     also an item, a character or a text (hod.item, hod.character, hod.text), as a value or in a table;
//   - each value is one malloc'd blob in a table by the key's hash; a set replaces the whole value (copy in), a get copies
//     it out; a set of nil deletes.
// Plain C. The store is touched only inside the mod's own entries, which run under its lock (bh_modlock.h, v0.6 A):
// it needs no lock of its own.
#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include "bh_mod.h"
#include "bh_sharedstore.h"

namespace bh {

static inline uint32_t shared_home(int cap, const char* k, size_t kn) {   // (FNV-1a, its high bits mixed in)
  uint32_t h = 2166136261u;
  for (size_t i = 0; i < kn; i++) h = (h ^ (uint8_t)k[i]) * 16777619u;
  return (h ^ h >> 15) & (uint32_t)(cap - 1);
}
static inline int shared_find(const SharedStore& st, const char* k, size_t kn) {
  if (!kn || kn > kSharedKeyMax || !st.cap) return -1;
  for (uint32_t i = shared_home(st.cap, k, kn);; i = (i + 1) & (uint32_t)(st.cap - 1)) {
    if (!st.s[i].klen) return -1;
    if (st.s[i].klen == kn && !memcmp(st.s[i].key, k, kn)) return (int)i;
  }
}
// The first free place for key k (the table is never full)
static inline int shared_place(const SharedSlot* s, int cap, const char* k, size_t kn) {
  uint32_t i = shared_home(cap, k, kn);
  while (s[i].klen) i = (i + 1) & (uint32_t)(cap - 1);
  return (int)i;
}
// Room for one more key: at most half full; false when out of memory (nothing changed)
static inline bool shared_room(SharedStore& st) {
  if ((int64_t)(st.nkeys + 1) * 2 <= st.cap) return true;
  if (st.cap > INT32_MAX / 2) return false;
  int cap = st.cap ? st.cap * 2 : 16;
  SharedSlot* s = (SharedSlot*)calloc((size_t)cap, sizeof(SharedSlot));
  if (!s) return false;
  for (int i = 0; i < st.cap; i++)
    if (st.s[i].klen) s[shared_place(s, cap, st.s[i].key, st.s[i].klen)] = st.s[i];
  free(st.s);
  st.s = s, st.cap = cap;
  return true;
}

static inline void shared_drop(SharedStore& st, Mod& m, int i) {
  SharedSlot& s = st.s[i];
  if (!s.klen) return;
  size_t b = s.klen + s.blen + kSharedKeyCost;
  st.bytes -= b;
  m.mem.total.fetch_sub(b);
  free(s.blob);
  s = {};
  st.nkeys--;
  // the ones behind it move up, so that each is still found from its home place
  const uint32_t mask = (uint32_t)(st.cap - 1);
  uint32_t hole = (uint32_t)i;
  for (uint32_t j = (hole + 1) & mask; st.s[j].klen; j = (j + 1) & mask) {
    const uint32_t home = shared_home(st.cap, st.s[j].key, st.s[j].klen);
    if (((j - home) & mask) < ((j - hole) & mask)) continue;   // (its home lies behind the hole: it stays)
    st.s[hole] = st.s[j];
    st.s[j] = {};
    hole = j;
  }
}

static inline void shared_free(SharedStore& st, Mod& m) {
  for (int i = 0; i < st.cap; i++) free(st.s[i].blob);
  free(st.s);
  m.mem.total.fetch_sub(st.bytes);
  st = {};
}

// Puts key = blob (already built, malloc'd; taken over on success). why: the refusal.
static bool shared_put(SharedStore& st, Mod& m, const char* k, size_t kn, uint8_t* blob, uint32_t blen,
                       const char** why) {
  if (!kn || kn > kSharedKeyMax) {
    *why = "keys are 1-64 bytes";
    return false;
  }
  int i = shared_find(st, k, kn);
  size_t old = i >= 0 ? st.s[i].klen + st.s[i].blen + kSharedKeyCost : 0, add = kn + blen + kSharedKeyCost;
  if (i < 0 && st.nkeys >= kSharedMaxKeys) {
    *why = "more than 256 keys";
    return false;
  }
  if (st.bytes - old + add > kSharedMaxBytes) {
    *why = "over 256 KB";
    return false;
  }
#ifdef HOD_FORK_HOST
  const bool full = add > old && !mem_list_room(m.mem, add - old);
#else
  const bool full = add > old && m.mem.total.load() + (add - old) > m.mem.cap;
#endif
  if (full) {
    *why = "the mod's 16 MB is full";
    return false;
  }
  if (i < 0) {
    if (!shared_room(st)) {
      *why = "no memory";
      return false;
    }
    i = shared_place(st.s, st.cap, k, kn);
    memcpy(st.s[i].key, k, kn);
    st.s[i].klen = (uint8_t)kn;
    st.nkeys++;
  } else {
    free(st.s[i].blob);
  }
  st.s[i].blob = blob;
  st.s[i].blen = blen;
  st.bytes += add - old;   // (both unsigned: a smaller value takes away)
  m.mem.total.fetch_add(add - old);
  return true;
}

// --- blob building (bounded: the caller checks sizes before) -------------------------------------------------------
struct SBuf {
  uint8_t* p;
  uint32_t n, cap;
  bool ok;
};
static inline void sb_put(SBuf& b, const void* d, size_t k) {
  if (!b.ok || b.n + k > b.cap) {
    b.ok = false;
    return;
  }
  memcpy(b.p + b.n, d, k);
  b.n += (uint32_t)k;
}
static inline void sb_tag(SBuf& b, SharedTag t) { sb_put(b, &t, 1); }
static inline void sb_int(SBuf& b, int64_t v) {
  sb_tag(b, SV_INT);
  sb_put(b, &v, 8);
}
static inline void sb_value(SBuf& b, uint64_t h) {
  sb_tag(b, SV_VALUE);
  sb_put(b, &h, 8);
}
static inline void sb_num(SBuf& b, double v) {
  sb_tag(b, SV_NUM);
  sb_put(b, &v, 8);
}
static inline void sb_str(SBuf& b, const char* s, uint32_t n) {
  sb_tag(b, SV_STR);
  sb_put(b, &n, 4);
  sb_put(b, s, n);
}

// Reading a blob back: one tagged value at *at (bounds-checked against the blob's length)
struct SVal {
  SharedTag t;
  int64_t i;
  double d;
  const char* s;
  uint32_t n;   // a string's length, a table's count
};
static inline bool sv_read(const uint8_t* b, uint32_t len, uint32_t* at, SVal* v) {
  if (*at >= len) return false;
  v->t = (SharedTag)b[(*at)++];
  switch (v->t) {
    case SV_FALSE:
    case SV_TRUE: return true;
    case SV_INT:
    case SV_VALUE:
      if (len - *at < 8) return false;
      memcpy(&v->i, b + *at, 8);
      *at += 8;
      return true;
    case SV_NUM:
      if (len - *at < 8) return false;
      memcpy(&v->d, b + *at, 8);
      *at += 8;
      return true;
    case SV_STR:
    case SV_TABLE:
      if (len - *at < 4) return false;
      memcpy(&v->n, b + *at, 4);
      *at += 4;
      if (v->t == SV_STR) {
        if (len - *at < v->n) return false;
        v->s = (const char*)b + *at;
        *at += v->n;
      }
      return true;
    default: return false;
  }
}

}  // namespace bh
