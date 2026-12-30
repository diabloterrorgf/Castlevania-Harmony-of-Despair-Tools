// openhod: the stand-ins of other players' characters that this PC hasn't got (chars/notinstalled.h).
#include <cstdio>
#include <cstring>
#include <set>
#include <vector>

#include "../behaviour/proxy/hodproxy/charhost_tmpl.h"
#include "../chars/chars.h"
#include "../chars/notinstalled.h"

namespace ch = hod::chars;
namespace ni = hod::chars::notinstalled;

static int g_fails = 0;
#define EXPECT(c)                                              \
  do {                                                         \
    if (!(c)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); \
      ++g_fails;                                               \
    }                                                          \
  } while (0)

static std::vector<uint8_t> g_mem;
static void Put(uint32_t a, uint32_t v) {
  v = __builtin_bswap32(v);
  std::memcpy(hod::GuestAt(g_mem.data() - 0x82800000ull, a), &v, 4);
}
static uint8_t* Base() { return g_mem.data() - 0x82800000ull; }
static void Table(const std::vector<uint32_t>& ids) {  // the game's character table with these ids
  constexpr uint32_t kT = 0x82A00000, kRecs = 0x82A01000;
  Put(ch::kTableGlobal, kT);
  Put(kT + ch::kBegin, kRecs);
  Put(kT + ch::kEnd, kRecs + uint32_t(ids.size()) * ch::kRecBytes);
  for (uint32_t i = 0; i < ids.size(); ++i) Put(kRecs + i * ch::kRecBytes, ids[i]);
}
static hod::ids::Uuid U(uint32_t n) {
  hod::ids::Uuid u;
  u.b[0] = 0xC4, u.b[14] = uint8_t(n >> 8), u.b[15] = uint8_t(n);
  return u;
}

int main() {
  g_mem.resize(0x400000);
  Table({1, 2, 3, 4, 6, 7, 16, 0x120});  // (no 8, a DLC character: this PC hasn't got her)
  uint8_t* b = Base();

  // Any number of them, each with a number of its own that is no run id, no byte and no build id; asked again it is the same.
  std::set<uint32_t> all;
  for (uint32_t n = 0; n < 1000; ++n) {
    const uint32_t id = ni::NumberFor(U(n));
    hod::ids::Uuid u;
    EXPECT(all.insert(id).second && ch::IsStandInId(id) && ch::IsRunId(id) && id > 0xFFFF && (id & 0xFF) >= 0x20 &&
           id < ch::kBuildIdFirst && ch::NarrowId(id) == ch::kNarrowId);
    EXPECT(ni::UuidOf(id, &u) && u == U(n) && ni::NumberFor(U(n)) == id);
    EXPECT(!ch::Global().UuidOfRun(id, &u) && !ch::Global().Lookup(U(n), nullptr));  // (never an installed one)
  }

  // The lookups give Axe Armor's record, a mod's character and a DLC's alike; the lobby may keep the number whole.
  const auto at = [&](uint32_t id) { return ch::PositionOf(b, id); };
  const uint32_t mod = ni::NumberFor(U(1)), mod2 = ni::NumberFor(U(2)),
                 yoko = ni::NumberFor(hod::ids::OfficialUuid(hod::ids::Kind::Character, 8));
  EXPECT(ni::ShownAs(b, 1) == 0 && ni::ShownAs(b, 16) == 0 && ni::ShownAs(b, 0x120) == 0);
  for (uint32_t id : {mod, mod2, yoko}) {
    EXPECT(ni::ShownAs(b, id) == 16 && at(id) == 6);
    EXPECT(ch::TablePositionOf(b, id) == at(id) && ch::Known(b, id) && ch::KeepId(b, id) == id);
    ch::PutWideByte(b, 0x82B00001, id, ch::Narrow::kId);
    EXPECT(ch::GetWideByte(b, 0x82B00001) == id);
  }
  EXPECT(at(0x120) == 7 && at(1) == 0 && at(8) == -1);
  const uint32_t unknown = ch::StandInIdAt(5000);  // (one nobody has)
  EXPECT(at(unknown) == -1 && !ch::Known(b, unknown) && ni::ShownAs(b, unknown) == 0);

  EXPECT(ni::TemplateId("soma") == 1 && ni::TemplateId("axearmor") == 16 && ni::TemplateId("fuma") == 11 && !ni::TemplateId("x"));

  // The stage: by member, forgotten with the next one
  ni::StageMember(b, 0x1205, mod);
  ni::StageMember(b, 6, 1);
  ni::StageMember(b, 7, 0x120);
  EXPECT(ni::StageShownAs(5) == 16 && ni::StageShownAs(0x3305) == 16 && !ni::StageShownAs(6) && !ni::StageShownAs(7));
  ni::StageMember(b, 5, 2);
  EXPECT(!ni::StageShownAs(5));
  ni::StageMember(b, 5, yoko);
  EXPECT(ni::StageShownAs(5) == 16);
  ni::StageBegin();
  EXPECT(!ni::StageShownAs(5));
  const uint32_t julius = ni::NumberFor(hod::ids::OfficialUuid(hod::ids::Kind::Character, 4));
  EXPECT(ch::IsStandInId(julius) && ni::PairId(julius) == 4 && ni::PairId(mod) == mod && ni::PairId(7) == 7 && ni::PairId(0x120) == 0x120);

  // The states: each of a template's own stays with its argument; any other of the 256 stands or falls, which it has itself
  for (int i = 0; i < charhost::kNumTemplates; ++i) {
    const charhost::Template& t = charhost::kTemplates[i];
    int changed = 0;
    for (uint32_t s = 0; s < 256; ++s)
      for (bool air : {false, true}) {
        uint32_t arg = 77;
        const uint32_t to = ni::FitState(uint32_t(t.base_id), s, air, &arg);
        EXPECT(charhost::own_state(t, int(to)));
        if (to == s && arg == 77) continue;
        ++changed;
        EXPECT(!charhost::own_state(t, int(s)) && arg == 0 && to == uint32_t(air ? t.fall : t.idle));
      }
    EXPECT(changed >= 2 * (256 - t.count));
    for (uint32_t s : {1u, 2u, 15u, 23u, 26u, 31u}) {  // stand, walk, fall, attack, hurt, death
      uint32_t arg = 3;
      EXPECT(ni::FitState(uint32_t(t.base_id), s, true, &arg) == s && arg == 3);
    }
    uint32_t arg = 1;
    if (t.nslots) EXPECT(ni::FitState(uint32_t(t.base_id), uint32_t(t.slots[0]), false, &arg) == uint32_t(t.idle));
  }

  // Axe Armor: 37 to 52, every module's special moves, are never his; all the others up to 53 are
  for (uint32_t s = 1; s < 256; ++s)
    for (bool air : {false, true}) {
      uint32_t arg = 5;
      const uint32_t to = ni::FitState(ni::kAxeArmor, s, air, &arg);
      const bool his = s <= 36 || s == 53;
      EXPECT(his ? to == s && arg == 5 : to == (air ? 15u : 1u) && arg == 0);
    }

  if (g_fails) {
    std::printf("test_notinstalled: %d failed\n", g_fails);
    return 1;
  }
  std::printf("test_notinstalled: OK\n");
  return 0;
}
