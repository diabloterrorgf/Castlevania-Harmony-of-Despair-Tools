// bh_stable.h: an array that grows without moving its elements (T-recomp-fork-nolimit-script-tables c, d). For the
// tables the mods fill while they load and game threads read afterwards: the enemy and shot declarations (bh_enemies.h)
// and the sound banks (bh_sound.h), with the per-declaration and per-bank state features.h keeps beside them.
//
// Blocks that double in size (16, 32, 64, ... elements), found through a directory of 28 block pointers: 16 x (2^28 - 1)
// elements, past any 32-bit count, so the directory is no limit; memory is. A block is calloc'd (all zero: the element
// types are plain data, all-zero is their empty value) and never freed or moved while the program runs, so an element's
// address stays good forever and a reader needs no lock: it reads the count its table publishes (an atomic, release
// after the element is written), then the element. Only one writer adds at a time (the loading thread, or the table's
// own lock). A block is published by compare-and-swap, so threads that make elements of their own at once (features.h's
// per-declaration state, made by whichever game thread meets a declaration first) get the same block; get() reads one
// without making it. No constructor or destructor runs (static storage, constant-initialised: safe before main and in DllMain).
#pragma once
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>

namespace bh {

template <class T>
struct Stable {
  static constexpr uint32_t kFirst = 16, kBlocks = 28;
  std::atomic<T*> blk[kBlocks] = {};

  static void where(uint32_t i, uint32_t* k, uint32_t* off) {   // block k holds [kFirst * (2^k - 1), kFirst * (2^(k+1) - 1))
    uint32_t q = i / kFirst + 1, b = 0;
    while (q >> (b + 1)) b++;
    *k = b, *off = i - kFirst * ((1u << b) - 1);
  }
  // (readers) element i, whose block exists: i below the count the owner published
  T& operator[](size_t i) const {
    uint32_t k, off;
    where((uint32_t)i, &k, &off);
    return blk[k].load(std::memory_order_acquire)[off];
  }
  // (readers that may meet an element nobody made yet) element i, or nullptr when its block doesn't exist
  T* get(size_t i) const {
    if (i >= (size_t)kFirst * ((1ull << kBlocks) - 1)) return nullptr;
    uint32_t k, off;
    where((uint32_t)i, &k, &off);
    T* b = blk[k].load(std::memory_order_acquire);
    return b ? &b[off] : nullptr;
  }
  // (the writer) element i, its block made when missing (all zero); nullptr when out of memory or past the directory.
  // Two threads making the same block at once: one block wins, the other is freed before anyone saw it
  T* at(size_t i) {
    if (i >= (size_t)kFirst * ((1ull << kBlocks) - 1)) return nullptr;
    uint32_t k, off;
    where((uint32_t)i, &k, &off);
    T* b = blk[k].load(std::memory_order_acquire);
    if (!b) {
      T* n = static_cast<T*>(calloc((size_t)kFirst << k, sizeof(T)));
      if (!n) return nullptr;
      if (blk[k].compare_exchange_strong(b, n, std::memory_order_acq_rel, std::memory_order_acquire)) b = n;
      else free(n);   // (b: the block the other thread published)
    }
    return &b[off];
  }
  // (tests) every block freed; nothing may read it any more
  void reset() {
    for (auto& b : blk) free(b.exchange(nullptr));
  }
};

// Numbers found by a name, for the tables above (the sound banks by their xsb path: bh_sound.h sound_bank_add and
// features.h behaviour_bank_twin). Open addressing over the numbers only; the name of number k is read through
// name(k) at every look, so a number whose element was written over later (a test that takes its count back) is
// simply not matched. The table doubles at half full; one owner at a time (the caller's lock). Static storage: all zero
// is empty (constant-initialised, as Stable).
struct NameIndex {
  int32_t* slot = nullptr;   // (-1: empty)
  uint32_t cap = 0, n = 0;

  static uint32_t hash(const char* s) {
    uint32_t h = 2166136261u;
    for (; *s; s++) h = (h ^ (uint8_t)*s) * 16777619u;
    return h;
  }
  // number k under the name name(k); false when out of memory (then it is not found later)
  template <class Name>
  bool add(int32_t k, Name name) {
    if ((n + 1) * 2 > cap) {
      uint32_t nc = cap ? cap * 2 : 64;
      if (nc <= cap) return false;
      int32_t* ns = static_cast<int32_t*>(malloc((size_t)nc * sizeof(int32_t)));
      if (!ns) return false;
      memset(ns, 0xFF, (size_t)nc * sizeof(int32_t));
      for (uint32_t i = 0; i < cap; i++)
        if (slot[i] >= 0) put(ns, nc, slot[i], name(slot[i]));
      free(slot);
      slot = ns, cap = nc;
    }
    put(slot, cap, k, name(k));
    n++;
    return true;
  }
  // the first number added under key for which ok(k) holds (ok also says whether k is still good), else -1
  template <class Name, class Ok>
  int32_t find(const char* key, Name name, Ok ok) const {
    if (!cap) return -1;
    for (uint32_t i = hash(key) & (cap - 1);; i = (i + 1) & (cap - 1)) {
      if (slot[i] < 0) return -1;
      if (ok(slot[i]) && !strcmp(name(slot[i]), key)) return slot[i];
    }
  }
  void reset() {
    free(slot);
    slot = nullptr, cap = n = 0;
  }

 private:
  static void put(int32_t* t, uint32_t c, int32_t k, const char* key) {
    uint32_t i = hash(key) & (c - 1);
    while (t[i] >= 0) i = (i + 1) & (c - 1);
    t[i] = k;
  }
};

}  // namespace bh
