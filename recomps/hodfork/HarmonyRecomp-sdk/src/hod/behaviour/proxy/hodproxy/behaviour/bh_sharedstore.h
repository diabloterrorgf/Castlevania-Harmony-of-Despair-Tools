// bh_sharedstore.h: the hod.shared store's record, kept in the Mod (bh_mod.h); its functions are in bh_shared.h.
#pragma once
#include <cstddef>
#include <cstdint>

namespace bh {

#ifdef HOD_FORK_HOST   // (OpenHoD: the mod's 16 MB is the only bound: any number of keys, bytes and table entries)
static const int kSharedMaxKeys = INT32_MAX;
static const size_t kSharedMaxBytes = SIZE_MAX;
static const uint32_t kSharedTableMax = UINT32_MAX;
#else
static const int kSharedMaxKeys = 256;
static const size_t kSharedMaxBytes = 256u << 10;
static const uint32_t kSharedTableMax = 256;
#endif
static const size_t kSharedKeyMax = 64;
static const size_t kSharedStrMax = 4096;

// Value types in a blob: a scalar is one tagged value; a table is SV_TABLE, a uint32 count, then (key, value) pairs,
// each a tagged value (keys: SV_INT or SV_STR)
// SV_VALUE: an api 2 mod's item, character or text (OpenHoD: bh_values_api.h), its handle as it is: this store lives as long
// as the run, so do the numbers in it
enum SharedTag : uint8_t { SV_FALSE = 1, SV_TRUE, SV_INT, SV_NUM, SV_STR, SV_TABLE, SV_VALUE };

struct SharedSlot {
  char key[kSharedKeyMax];
  uint8_t klen;       // 0: free
  uint8_t* blob;
  uint32_t blen;
};

#ifdef HOD_FORK_HOST   // (what a key takes besides its bytes, so that many small ones count too: at most 4 places of the table
static const size_t kSharedKeyCost = 4 * sizeof(SharedSlot);   //  below, which doubles when half full, for each)
#else
static const size_t kSharedKeyCost = 0;
#endif

struct SharedStore {
  SharedSlot* s;      // [cap], a power of 2: found by the key's hash, then the next places (all zero: empty)
  int cap;
  size_t bytes;       // keys + blobs (+ kSharedKeyCost each)
  int nkeys;
};

}  // namespace bh
