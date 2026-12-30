// OpenHoD: the 16-byte UUID, name-based (v5) UUIDs and the well-known UUIDs of official content
// (HoD Map Editor docs/research/OPENHOD_UUID_CONTENT.md §2.1; the tools' rules: UUID_IDENTITY_DESIGN.md §2 and
// tools/hodlib/identity.py, which this must match: tools/hodlib/data/uuid_vectors.json proves it in both test suites).
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>
#include <string_view>

namespace hod::ids {

// Raw bytes in RFC 4122 order (big-endian), as save chunks store them.
struct Uuid {
  uint8_t b[16] = {};
  bool IsNil() const {
    for (uint8_t x : b)
      if (x) return false;
    return true;
  }
  friend bool operator==(const Uuid& a, const Uuid& c) { return std::memcmp(a.b, c.b, 16) == 0; }
  friend bool operator!=(const Uuid& a, const Uuid& c) { return !(a == c); }
  friend bool operator<(const Uuid& a, const Uuid& c) { return std::memcmp(a.b, c.b, 16) < 0; }
};

struct UuidHash {
  size_t operator()(const Uuid& u) const {
    uint64_t h = 1469598103934665603ull;
    for (uint8_t x : u.b) h = (h ^ x) * 1099511628211ull;
    return static_cast<size_t>(h);
  }
};

// The canonical 36-character form ("e3aba805-1edb-410a-894d-fca76d81b2ad", any case) or the 32 hex digits without
// dashes (identity.py's compact form). Nothing else: no braces, no spaces.
bool Parse(std::string_view text, Uuid* out);
// Lower-case canonical form.
std::string Format(const Uuid& u);

// SHA-1 (FIPS 180-4), for v5 only.
void Sha1(const void* data, size_t n, uint8_t out[20]);

// v5(ns, name): RFC 4122 §4.3 with SHA-1, as Python's uuid.uuid5 (name as UTF-8 bytes).
Uuid V5(const Uuid& ns, std::string_view name);

// The project namespace NS_HOD = e3aba805-1edb-410a-894d-fca76d81b2ad (identity.py; fixed for ever).
inline constexpr Uuid kNsHod = {{0xe3, 0xab, 0xa8, 0x05, 0x1e, 0xdb, 0x41, 0x0a, 0x89, 0x4d, 0xfc, 0xa7, 0x6d, 0x81,
                                 0xb2, 0xad}};

// The kinds of content the registry maps (OPENHOD_UUID_CONTENT.md §2.4). The word is the one in official UUIDs and
// in hodmods\identity.txt lines.
enum class Kind : uint8_t { Enemy, Item, Chapter, Character, Package, CloneClass };
inline constexpr int kKindCount = 6;
const char* KindWord(Kind k);
bool KindFromWord(std::string_view w, Kind* out);

// official(kind, number) = v5(NS_HOD, "official/<kind>/<number>") (identity.py official()). Computed, never written
// into a file. Whether a number IS official is the registry's table (official.inc), not this function.
Uuid OfficialUuid(Kind k, uint32_t number);

}  // namespace hod::ids
