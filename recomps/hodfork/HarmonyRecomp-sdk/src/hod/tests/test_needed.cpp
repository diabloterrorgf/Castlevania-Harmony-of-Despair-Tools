// openhod: the enemies a stage needs to end (src/hod/levelrules/needed.cpp): counted in the stage file as its loader
// reads it, and made when they stand last in a level that is full (admit.cpp over faked memory and entity rows). The
// rows are faked by the placement's point; RowNeeds and BindsEnemy have their own tests (test_levelrules, test_bossroom).
#include "gen_harness.h"

#include <algorithm>
#include <cstring>
#include <string>
#include <vector>

#include "../bossroom/bossroom.h"
#include "../levelrules/admit.h"
#include "../levelrules/levelrules.h"
#include "../levelrules/needed.h"
#include "../ports/entitytable.h"
#include "../ports/objheap.h"
#include "../spawn/spawn.h"

namespace ad = hod::admit;
namespace nd = hod::needed;

namespace {
uint32_t g_live = 0;
uint64_t g_room = 0;
int g_asked = 0;
}  // namespace

namespace hod::entitytable {
uint32_t LiveRows() { return g_live; }
uint32_t FreeRows() { return kMaxRows - 1 - g_live; }
}  // namespace hod::entitytable
namespace hod::objheap {
bool HasRoom(PPCContext&, uint8_t*, uint32_t, uint32_t piece, uint64_t total) {
  ++g_asked;
  return g_room >= total && g_room >= piece;
}
}  // namespace hod::objheap
namespace hod::spawn {
bool IsBossName(const std::string& n) { return n == "brau" || n == "honeb" || n == "honeb.002" || n == "x1dr00" || n == "x1dr00.001"; }
}  // namespace hod::spawn
namespace hod::levelrules {
bool RowNeeds(uint8_t*, uint32_t, int32_t x, int32_t y) { return x == 700 && y == -5; }
}  // namespace hod::levelrules
namespace hod::bossroom {
bool BindsEnemy(uint8_t*, uint32_t, int32_t x, int32_t y) { return x == -3 && y == 90; }
}  // namespace hod::bossroom

namespace {

constexpr u32 kSet = 0x40000000;

struct Placed {
  const char* name;
  int x, y;
  u32 players = 0xC000;  // always; 0x4000 only in co-op, 0x8000 only alone
  bool right = false;
};

void W16(gen_harness::GuestMem& m, u32 at, u32 v) { m.W8(at, static_cast<u8>(v >> 8)), m.W8(at + 1, static_cast<u8>(v)); }
void Name(gen_harness::GuestMem& m, u32 at, const char* s) {
  for (u32 i = 0; i < 16; i++) m.W8(at + i, i < std::strlen(s) ? static_cast<u8>(s[i]) : 0);
}

// A stage file: +8 / +26 the pools (40 bytes), +12 / +28 the enemies (32 bytes), as sub_82594D80 reads them
void Write(gen_harness::GuestMem& m, const std::vector<std::pair<Placed, u32>>& pools, const std::vector<Placed>& list) {
  const u32 at = 0x40, after = at + static_cast<u32>(pools.size()) * 40;
  m.W32(kSet + 8, at), m.W32(kSet + 12, after);
  W16(m, kSet + 26, static_cast<u32>(pools.size())), W16(m, kSet + 28, static_cast<u32>(list.size()));
  for (size_t i = 0; i < pools.size(); i++) {
    const u32 p = kSet + at + static_cast<u32>(i) * 40;
    W16(m, p + 2, pools[i].first.players | (pools[i].first.y & 0x3FFF));
    m.W8(p + 9, static_cast<u8>(pools[i].second));
    Name(m, p + 16, pools[i].first.name);
  }
  for (size_t i = 0; i < list.size(); i++) {
    const u32 p = kSet + after + static_cast<u32>(i) * 32;
    W16(m, p + 4, static_cast<u32>(list[i].x * 2 + list[i].right));
    W16(m, p + 6, list[i].players | (static_cast<u32>(list[i].y) & 0x3FFF));
    Name(m, p + 8, list[i].name);
  }
}

// The loader over `list`: each enemy that is let in takes a row and `bytes`. The names it made.
std::vector<std::string> Load(gen_harness::GuestMem& m, const std::vector<Placed>& list, uint64_t bytes) {
  PPCContext c{};
  u8* b = m.base();
  ad::LoadBegin(nd::Count(b, kSet, false));
  std::vector<std::string> made;
  const u32 first = kSet + 0x40;
  for (size_t i = 0; i < list.size(); i++) {
    const u32 n = nd::Objects(b, first + static_cast<u32>(i) * 32 + 8, list[i].x, list[i].y);
    if (!ad::Enemies(c, b, 1, static_cast<u32>(made.size()), n)) continue;
    made.push_back(list[i].name);
    g_live += std::max(n, 1u), g_room -= bytes * std::max(n, 1u);
  }
  ad::LoadEnd();
  nd::Done();
  return made;
}

}  // namespace

int main() {
  gen_harness::GuestMem m;
  m.Map(kSet, 0x400000);
  u8* b = m.base();
  // ---- the count, with the file's own flags
  Write(m, {{{"bat", 0, 0}, 9}, {{"brau", 0, 0}, 2}, {{"brau", 0, 0, 0x4000}, 5}},
        {{"bat", 10, 10}, {"brau", 20, 10}, {"brau", 30, 10, 0x4000}, {"brau", 40, 10, 0x8000}, {"bat", 700, -5, 0xC000, true},
         {"bat", -3, 90}, {"x1dr00.001", 5, 5}, {"a_name_16_chars_", 1, 1}});
  nd::Need n = nd::Count(b, kSet, false);
  EXPECT(n.enemies == 2 + 5 + 2 && n.objects == 2 + 4 + 4 + 2, "alone: %u enemies, %u objects", n.enemies, n.objects);
  n = nd::Count(b, kSet, true);
  EXPECT(n.enemies == 7 + 5 + 2 && n.objects == 10 + 5 + 2, "co-op: %u enemies, %u objects", n.enemies, n.objects);
  EXPECT(nd::Count(b, 0, false).enemies == 0, "no stage file");
  // the digest: the same file, another place, another order of players; never the names
  const u32 was = nd::Count(b, kSet, false).digest;
  EXPECT(was == nd::Count(b, kSet, false).digest && was != nd::Count(b, kSet, true).digest, "the digest of what is made");
  {
    const u32 enemy = kSet + m.R32(kSet + 12), word = m.R32(enemy + 4);
    m.W32(enemy + 4, word + 0x20000);
    const u32 moved = nd::Count(b, kSet, false).digest;
    m.W32(enemy + 4, word);
    EXPECT(moved != was && nd::Count(b, kSet, false).digest == was, "an enemy moved");
  }
  // a wide table (wideplace.h): the places and the digest are its own. (RowNeeds above names 700, -5)
  {
    Write(m, {}, {{"bat", 10, 10}, {"bat", 20, 20}});
    const u32 at = 0x40 + 2 * 32, t = kSet + at;
    m.W32(kSet + 16, at), m.W32(kSet + 20, 0), W16(m, kSet + 24, 0);
    const nd::Need old = nd::Count(b, kSet, false);
    m.W32(kSet + 0x28, 0x57504C31), m.W32(kSet + 0x2C, at);
    const u32 words[] = {0x57504C31, 24 + 16, 0, 0, 2, 0, 50000, 60000, 700, static_cast<u32>(-5)};
    for (u32 i = 0; i < 10; i++) m.W32(t + 4 * i, words[i]);
    const nd::Need wide = nd::Count(b, kSet, false);
    m.W32(t + 24, 50001);
    const u32 moved = nd::Count(b, kSet, false).digest;
    EXPECT(old.objects == 1 && wide.objects == 2 && wide.digest != old.digest && moved != wide.digest, "a wide table: %u, %u objects", old.objects, wide.objects);
    m.W32(kSet + 0x28, 0), m.W32(kSet + 0x2C, 0);
  }
  EXPECT(!nd::IsBoss("honeb") && !nd::IsBoss("honeb.002") && nd::IsBoss("x1dr00.001"), "honeb is no boss");

  // ---- a full level: 30,000 ordinary enemies, then one enemy with a row and two bosses
  std::vector<Placed> list(30000, Placed{"bat", 10, 10});
  list.push_back({"bat", 700, -5});
  list.push_back({"DLL_NewBoss", 40, 40});  // (a kind no list knows: its first is made)
  list.push_back({"x1dr00", 50, 50});
  list.push_back({"brau", 60, 60});
  Write(m, {}, list);
  const uint64_t kBytes = 62u << 10;
  const auto last = [](const std::vector<std::string>& made) {
    return made.size() > 3 && made[made.size() - 3] == "DLL_NewBoss" && made[made.size() - 4] == "bat" && made[made.size() - 2] == "x1dr00" && made.back() == "brau";
  };
  ad::StageStart(true, false);
  g_room = 1000ull << 20, g_live = 0, g_asked = 0;
  std::vector<std::string> made = Load(m, list, kBytes);
  ad::Counts k = ad::StageCounts();
  EXPECT(last(made) && made.size() < 20000 && k.why == ad::Why::kMemory, "memory: the last bosses of %zu made", made.size());
  EXPECT(k.needed == 5 && k.needed_made == 5 && k.needed_refused == 0 && k.admitted + k.refused == list.size(), "  counted");
  EXPECT(g_room >= ad::kKeep / 2 + static_cast<uint64_t>(k.admitted) * ad::kOwed, "  what the rest owes is still there");
  EXPECT(g_asked < static_cast<int>(made.size()) + 10, "  a full memory is not measured again for each refusal (%d)", g_asked);

  std::vector<Placed> many(62000, Placed{"bat", 10, 10});
  many.insert(many.end(), list.end() - 4, list.end());
  Write(m, {}, many);
  ad::StageStart(true, false);
  g_room = 1ull << 40, g_live = 0;
  made = Load(m, many, kBytes);
  k = ad::StageCounts();
  EXPECT(last(made) && k.why == ad::Why::kRows && k.needed_made == 5, "rows: the last bosses of %zu made", made.size());
  EXPECT(hod::entitytable::FreeRows() >= ad::kRowsKept, "  rows left for shots and effects (%u)", hod::entitytable::FreeRows());

  // as many needed ones as the stage has, not a fixed number: 6,000 at the end
  std::vector<Placed> bosses(20000, Placed{"bat", 10, 10});
  bosses.insert(bosses.end(), 6000, Placed{"brau", 60, 60});
  Write(m, {}, bosses);
  ad::StageStart(true, false);
  g_room = 1200ull << 20, g_live = 0;
  made = Load(m, bosses, kBytes);
  k = ad::StageCounts();
  EXPECT(k.needed == 6001 && k.needed_made == 6001 && k.refused > 0, "6,000 bosses last: %u made, %u refused", k.needed_made, k.refused);

  // more needed ones than the memory holds: the refusal is counted and has its reason
  ad::StageStart(true, false);
  g_room = 100ull << 20, g_live = 0;
  made = Load(m, bosses, kBytes);
  k = ad::StageCounts();
  EXPECT(k.needed_made > 0 && k.needed_refused > 0 && k.needed_made + k.needed_refused == 6001, "too many: %u made, %u refused",
         k.needed_made, k.needed_refused);
  // after the load nothing is kept back
  PPCContext c{};
  ad::StageStart(true, false);
  g_room = ad::kKeep + (4u << 20), g_live = 0;
  ad::LoadBegin({40, 40});
  EXPECT(!ad::Enemies(c, b, 1, 0), "in the load 40 places are kept back");
  ad::LoadEnd();
  EXPECT(ad::Enemies(c, b, 1, 0), "after it they are free");

  // ---- online: places below the number the PCs settled, the same on every PC
  ad::StageStart(true, true);
  ad::SetListMax(500);
  g_room = 1ull << 40, g_live = 0;
  ad::LoadBegin({3, 6, 2});
  u32 let_in = 0;
  bool no_room = false;
  for (int i = 0; i < 600; i++) let_in += ad::Listed(c, b, 1, 0, 0, false, &no_room);
  EXPECT(let_in == 492, "online: ordinary ones stop at %u", let_in);
  for (int i = 0; i < 2; i++) EXPECT(ad::Listed(c, b, 1, 2, 1, false, &no_room), "a boss with what it makes later");
  EXPECT(ad::Entries() == 498 && !ad::Listed(c, b, 1, 0, 0, false, &no_room), "the last boss's places are still kept");
  EXPECT(ad::Listed(c, b, 1, 2, 0, false, &no_room) && ad::Entries() == 500, "online: the bosses have their places");
  k = ad::StageCounts();
  EXPECT(k.why == ad::Why::kList && k.refused == 109 && k.needed_made == 3, "online: counted (%u refused)", k.refused);
  ad::LoadEnd();
  {  // a bone pillar's segments come at its first update: the low 4 bits of its flags, 1 at least
    const u32 at = kSet;
    Name(m, at, "honeb");
    EXPECT(nd::LaterObjects(m.base(), at, 0x30) == 1 && nd::LaterObjects(m.base(), at, 0x3A) == 10, "a pillar's segments");
    Name(m, at, "honeb.001");
    EXPECT(nd::LaterObjects(m.base(), at, 15) == 15, "a copy's segments");
    Name(m, at, "x1dr00");
    EXPECT(nd::LaterObjects(m.base(), at, 0) == 6, "Dracula's forms and their effects");
    Name(m, at, "ya_skl");
    EXPECT(nd::LaterObjects(m.base(), at, 15) == 0, "no other enemy has any");
  }
  std::printf("%s: needed enemies (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
