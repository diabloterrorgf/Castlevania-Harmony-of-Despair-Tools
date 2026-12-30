// An equipped item whose mod is off this run stays with the skill set or slot group it was equipped in, through a switch,
// saves and loads (rows.h TakePending with sets.h Switch and groups.h Rotate; B-fork-equip-of-off-mod-moves).
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "chars/groups.h"
#include "chars/rowblocks.h"
#include "chars/rows.h"
#include "chars/sets.h"

using namespace hod::chars;
using hod::ids::Uuid;

namespace {

int g_fail = 0;
#define CHECK(x) \
  do { \
    if (!(x)) { \
      std::printf("FAILED line %d: %s (switches %d, other %d)\n", __LINE__, #x, g_switches, g_other); \
      ++g_fail; \
    } \
  } while (0)
int g_switches = 0, g_other = 0;

constexpr uint32_t kRun = 0x120, kBlock = 0x8000, kModel = 0x1000, kA = 5001, kB = 5002;
std::vector<uint8_t> g_mem(1 << 20);
uint8_t* const g_base = g_mem.data();
bool g_mod_on = true;  // item A's mod
bool g_row = true;     // item A's table is in the game (false: the game was started without the Mod Loader's files)

Uuid U(uint8_t n) {
  Uuid u;
  u.b[0] = 0x17;
  u.b[15] = n;
  return u;
}
const Uuid kCh = U(99);

bool ToUuid(uint32_t id, Uuid* out) {
  if (id == kA && g_mod_on) return *out = U(1), true;
  if (id == kB) return *out = U(2), true;
  return false;
}
bool ToId(const Uuid& u, uint32_t* out) {
  if (u == U(1) && g_mod_on) return *out = kA, true;
  if (u == U(2)) return *out = kB, true;
  return false;
}

uint32_t Word(uint32_t s) {
  const uint8_t* p = g_base + kBlock + 4 * s;
  return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
}
void Put(uint32_t s, uint32_t v) {
  uint8_t* p = g_base + kBlock + 4 * s;
  p[0] = uint8_t(v >> 24), p[1] = uint8_t(v >> 16), p[2] = uint8_t(v >> 8), p[3] = uint8_t(v);
}

template <class G>
G Guest() {
  G g;
  g.word = [](uint32_t s) { return Word(s); };
  g.clear = [](uint32_t s) { Put(s, 0); };
  g.check = [](uint32_t id, uint32_t) { return id != kA || g_row; };  // (the game's check refuses an item without a row)
  g.row = [](uint32_t id) { return id != kA || g_row; };
  g.set = [](uint32_t id, uint32_t s) { return Put(s, id), true; };
  g.pending = [](uint32_t s) { return rows::Global().TakePending(kCh, s); };
  g.keep = [](uint32_t s, const Uuid& item) { return rows::Global().PutPending(kCh, s, item); };
  return g;
}

struct File {
  std::vector<uint8_t> rows, sets, groups;
  uint16_t sets_v = 0, groups_v = 0;
};
File Save() {
  File f;
  f.rows = rows::Global().WriteChunk(g_base, kModel);
  f.sets = sets::Encode(&f.sets_v);
  f.groups = groups::Encode(&f.groups_v);
  return f;
}
void Load(const File& f) {
  rows::Global().Reset(false);
  sets::Clear();
  groups::Clear();
  std::map<Uuid, rows::Entry> entries;
  std::string why;
  if (!f.rows.empty()) CHECK(rows::Decode(f.rows.data(), f.rows.size(), &entries, &why));
  rows::Global().Put(std::move(entries));
  if (f.sets_v) sets::Decode(f.sets.data(), f.sets.size(), f.sets_v);
  if (f.groups_v) groups::Decode(f.groups.data(), f.groups.size(), f.groups_v);
  rows::Global().Sync(g_base, kModel, {{kRun, kCh}}, nullptr);
}

// The other set and the other place, then back again with the next call.
void Turn(uint16_t set) {
  sets::Switch(kCh, set, Guest<sets::Guest>());
  groups::Rotate(kCh, 6, 1, Guest<groups::Guest>());
}

// The game's clean-up at a menu's or a stage's start: an item without a row is kept for the character, its slot emptied.
void CleanUp() {
  for (uint32_t s : {6u, 8u}) {
    if (Word(s) != kA || g_row) continue;
    CHECK(rows::Global().PutPending(kCh, s, U(1)));
    Put(s, 0);
  }
}

// rowless: the item keeps its number, but its table is not in the game; else its mod is off.
void Run(int switches, int other, bool refill, bool rowless = false) {
  g_switches = switches, g_other = other;
  g_mod_on = true;
  std::memset(g_base + kBlock, 0, rows::kRowBytes);
  Load(File{});
  if (other) {  // the second set and place hold B
    Turn(1);
    Put(8, kB), Put(6, kB);
    Turn(0);
  }
  Put(8, kA), Put(6, kA);
  const File with = Save();
  (rowless ? g_row : g_mod_on) = false;
  Load(with);
  CleanUp();
  CHECK(Word(8) == 0 && Word(6) == 0);
  if (refill) Put(8, kB), Put(6, kB);  // the player fills the slots again: that is the choice from now on
  if (switches) Turn(1);
  CHECK(!switches || (Word(8) == (other ? kB : 0u) && Word(6) == (other ? kB : 0u)));
  File f = Save();
  Load(f);
  CleanUp();
  if (switches == 2) {
    Turn(0);
    f = Save();
  }
  g_mod_on = g_row = true;
  Load(f);
  if (switches == 1) {
    CHECK(Word(8) == (other ? kB : 0u) && Word(6) == (other ? kB : 0u));  // nothing lands in the wrong set
    Turn(0);
  }
  const uint32_t want = refill ? kB : kA;
  CHECK(Word(8) == want && Word(6) == want);
}

}  // namespace

int main() {
  SetRowBlock(kRun, kBlock);
  rows::Hooks h;
  h.item_uuid = ToUuid;
  h.item_id = ToId;
  rows::Global().SetHooks(h);
  sets::SetResolvers(ToUuid, ToId);
  groups::SetResolvers(ToUuid, ToId);
  sets::SetCounts({{kCh, 2}});
  groups::Group extra;
  extra.name = "extra";
  extra.host = 6;
  extra.title["en"] = "x";
  groups::SetLayouts({{kCh, {extra}}});
  for (int switches = 0; switches < 3; ++switches)
    for (int other = 0; other < 2; ++other)
      for (const bool refill : {false, true}) {
        Run(switches, other, refill);
        Run(switches, other, refill, true);
      }
  std::printf(g_fail ? "test_equip_kept: %d FAILED\n" : "test_equip_kept: all ok\n", g_fail);
  return g_fail != 0;
}
