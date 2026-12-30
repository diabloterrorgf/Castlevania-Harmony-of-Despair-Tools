// openhod: the enemies a stage needs to end (needed.h).
#include "needed.h"

#include <algorithm>
#include <set>

#include "../bossroom/bossroom.h"
#include "../spawn/spawn.h"
#include "levelrules.h"
#include "lr_mem.h"
#include "../wideplace/wideplace.h"

namespace hod::needed {

namespace {

using levelrules::mem::L16;
using levelrules::mem::L32;
using levelrules::mem::L8;

// The stage file's lists (sub_82594D80): pools of 40 bytes, enemies of 32, each with the flags of the player count
constexpr uint32_t kPools = 8, kEnemies = 12, kPoolCount = 26, kEnemyCount = 28;
constexpr uint32_t kPoolBytes = 40, kPoolFlags = 2, kPoolMembers = 9, kPoolName = 16;
constexpr uint32_t kEnemyBytes = 32, kEnemyX = 4, kEnemyY = 6, kEnemyName = 8;
constexpr uint32_t kOnlyCoop = 0x4000, kOnlySolo = 0x8000, kPlayers = 0xC000;

std::set<std::string> g_awaited;  // the kinds of the running load with none asked for yet (the loader's thread)

std::string NameAt(uint8_t* base, uint32_t at) {
  std::string s;
  for (uint32_t i = 0; i < 16; i++) {
    const char c = static_cast<char>(L8(base, at + i));
    if (!c) break;
    s += c;
  }
  return s;
}

// The objects of a placement a rule or its class makes needed, else 0
uint32_t ByRule(uint8_t* base, const std::string& nm, uint32_t name, int32_t x, int32_t y) {
  if (IsBoss(nm) || levelrules::RowNeeds(base, name, x, y) || bossroom::BindsEnemy(base, name, x, y)) return ObjectsOf(nm);
  return 0;
}

// FNV-1a over words
struct Digest {
  uint32_t h = 2166136261u;
  void Add(uint32_t v) {
    for (int i = 0; i < 4; i++) h = (h ^ (v >> (8 * i) & 0xFF)) * 16777619u;
  }
};

bool Here(uint32_t flags, bool coop) {
  const uint32_t players = flags & kPlayers;
  return players == kOnlyCoop ? coop : players == kOnlySolo ? !coop : true;
}

}  // namespace

bool IsBoss(const std::string& name) {
  // (spawn's list also has honeb, which run-time spawns leave out for its own net ids: an ordinary enemy of Chapter 1,
  // without the boss byte, as grab_game.cpp has it)
  return spawn::IsBossName(name) && name.substr(0, name.find('.')) != "honeb";
}

uint32_t ObjectsOf(const std::string& name) { return name.substr(0, name.find('.')) == "x1dr00" ? 4 : 1; }

uint32_t Objects(uint8_t* base, uint32_t name, int32_t x, int32_t y) {
  const std::string nm = NameAt(base, name);
  const bool first = g_awaited.erase(nm) != 0;
  if (const uint32_t n = ByRule(base, nm, name, x, y)) return n;
  return first ? 1 : 0;
}

void Done() { g_awaited.clear(); }

uint32_t PoolObjects(uint8_t* base, uint32_t name, uint32_t members) {
  const std::string nm = NameAt(base, name);
  return IsBoss(nm) ? members * ObjectsOf(nm) : 0;
}

uint32_t LaterObjects(uint8_t* base, uint32_t name, uint32_t flags) {
  const std::string nm = NameAt(base, name);
  const std::string stem = nm.substr(0, nm.find('.'));
  if (stem == "x1dr00") return 6;
  return stem == "honeb" ? std::max(flags & 15, 1u) : 0;
}

Need Count(uint8_t* base, uint32_t set, bool coop) {
  Need need;
  g_awaited.clear();
  if (!set) return need;
  Digest d;
  const wideplace::Table wide = wideplace::TableOf(base, set);  // (its positions are in the digest too)
  const uint32_t pools = set + L32(base, set + kPools), npools = L16(base, set + kPoolCount);
  for (uint32_t i = 0; i < npools; i++) {
    const uint32_t at = pools + i * kPoolBytes;
    if (!Here(L16(base, at + kPoolFlags), coop)) continue;
    const uint32_t members = L8(base, at + kPoolMembers);
    const uint32_t n = PoolObjects(base, at + kPoolName, members);
    const uint32_t later = members * LaterObjects(base, at + kPoolName, 15);  // (as sub_8224C8B8's gate counts them)
    if (n != 0) need.enemies += members, need.objects += n, need.later += later;
    for (uint32_t k = 0; k < kPoolName; k += 4) d.Add(L32(base, at + k));
    for (uint32_t f = 0; wide.on && f < 4; f++) d.Add(static_cast<uint32_t>(wide.Pool(base, i, f, 0)));
    d.Add(n), d.Add(later);
  }
  const uint32_t list = set + L32(base, set + kEnemies), count = L16(base, set + kEnemyCount);
  for (uint32_t i = 0; i < count; i++) {
    const uint32_t at = list + i * kEnemyBytes, word = L16(base, at + kEnemyY);
    if (!Here(word, coop)) continue;
    // (the spawn's x and y: the loader's own arithmetic)
    const int32_t x = wide.Enemy(base, i, 0, levelrules::mem::PlacementX(L16(base, at + kEnemyX)));
    const int32_t y = wide.Enemy(base, i, 1, levelrules::mem::PlacementY(word));
    const std::string nm = NameAt(base, at + kEnemyName);
    const bool first = g_awaited.insert(nm).second;
    uint32_t n = ByRule(base, nm, at + kEnemyName, x, y);
    if (n == 0 && first) n = 1;
    const uint32_t later = LaterObjects(base, at + kEnemyName, L32(base, at));
    if (n != 0) need.enemies++, need.objects += n, need.later += later;
    for (uint32_t k = 0; k < kEnemyName; k += 4) d.Add(L32(base, at + k));
    if (wide.on) d.Add(static_cast<uint32_t>(x)), d.Add(static_cast<uint32_t>(y));
    d.Add(n), d.Add(later);
  }
  need.digest = d.h;
  return need;
}

}  // namespace hod::needed
