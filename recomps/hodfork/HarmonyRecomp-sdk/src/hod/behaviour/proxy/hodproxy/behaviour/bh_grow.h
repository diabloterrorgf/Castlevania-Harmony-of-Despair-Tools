// bh_grow.h: an array that doubles, for the small tables every script mod shares (menu texts and pictures, fills, touch
// and hurt boxes, base motions). They were fixed (64 or 256 rows for all mods together), so with many mods one mod's
// rows used up another's. In OpenHoD they grow (the bound is memory); the older proxy keeps its counts (Max).
// Rows move when the array grows: every use is under the table's own lock, and nobody keeps a pointer to a row past it.
// Plain data, all zero at start: no constructor or destructor runs (game threads may outlive main).
#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>

namespace bh {

template <class T, uint32_t Max>   // (T: trivially copyable, and all zero is an empty row)
struct Grow {
  T* p;
  uint32_t n, cap;

  T* begin() { return p; }
  T* end() { return p + n; }
  const T* begin() const { return p; }
  const T* end() const { return p + n; }
  T& operator[](size_t i) { return p[i]; }
  const T& operator[](size_t i) const { return p[i]; }
  // Room for want rows; false when out of memory (the array stays as it was)
  bool reserve(uint32_t want) {
    if (want <= cap) return true;
    uint32_t c = cap ? cap : 16;
    while (c < want) {
      if (c > 0x7FFFFFFFu) return false;
      c *= 2;
    }
    T* q = static_cast<T*>(calloc(c, sizeof(T)));
    if (!q) return false;
    if (n) memcpy(static_cast<void*>(q), p, sizeof(T) * (size_t)n);
    free(p);
    p = q, cap = c;
    return true;
  }
  // A new row behind the others, all zero; nullptr when out of memory (the older proxy: past Max)
  T* add() {
#ifndef HOD_FORK_HOST
    if (n >= Max) return nullptr;
#endif
    if (!reserve(n + 1)) return nullptr;
    T* q = &p[n++];
    memset(static_cast<void*>(q), 0, sizeof(T));
    return q;
  }
  void release() {
    free(p);
    p = nullptr, n = cap = 0;
  }
};

// The same doubling for a plain array and its capacity: room for want elements, the new ones all zero; false when out of
// memory (the array stays as it was). Elements move: only for arrays read under their mod's lock.
template <class T>
static bool array_room(T*& p, int& cap, int want) {
  if (want <= cap) return true;
  int c = cap ? cap : 16;
  while (c < want) {
    if (c > INT32_MAX / 2) return false;
    c *= 2;
  }
  T* q = static_cast<T*>(realloc(static_cast<void*>(p), sizeof(T) * (size_t)c));
  if (!q) return false;
  memset(static_cast<void*>(q + cap), 0, sizeof(T) * (size_t)(c - cap));
  p = q, cap = c;
  return true;
}

}  // namespace bh
