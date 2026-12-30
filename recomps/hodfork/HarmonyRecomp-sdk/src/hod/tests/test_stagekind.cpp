// openhod: when a stage's rules for a mod chapter start (src/hod/levelrules/stagekind.cpp), in the game's own order: the
// enter hook with the stage manager's +12 at -1 or at the stage before, then sub_82593438 writes +12, then the enemies
// spawn. The admission is the real one (admit.cpp) over fake memory; the object heaps are recorded.
#include "gen_harness.h"

#include <string>

#include "../levelrules/admit.h"
#include "../levelrules/levelrules.h"
#include "../levelrules/lr_mem.h"
#include "../levelrules/stagekind.h"
#include "../ports/entitytable.h"
#include "../ports/objheap.h"

namespace sk = hod::stagekind;
namespace ad = hod::admit;

namespace {
std::string g_log;  // the object heaps' calls: B1 / B0 a stage begins (mod or not), E it ends
bool g_online = false;
constexpr u32 kMgr = 0x40000000, kList = 0x40001000, kEntries = 0x40002000;
}  // namespace

namespace hod::entitytable {
uint32_t LiveRows() { return 0; }
uint32_t FreeRows() { return kMaxRows - 1; }
}  // namespace hod::entitytable
namespace hod::objheap {
bool HasRoom(PPCContext&, uint8_t*, uint32_t, uint32_t, uint64_t) { return true; }
void BeginStage(bool mod) { g_log += mod ? "B1 " : "B0 "; }
void EndStage(PPCContext&, uint8_t*) { g_log += "E "; }
}  // namespace hod::objheap
namespace hod::levelrules {
bool ModChapter(uint8_t* base) {  // (as levelrules.cpp; 11: official.inc kOfficialChapterLast)
  uint32_t chapter = 0;
  return mem::StageChapter(base, &chapter) && chapter > 11;
}
}  // namespace hod::levelrules

int main() {
  gen_harness::GuestMem m;
  m.Map(0x8291C000, 0x2000);
  m.Map(kMgr, 0x10000);
  uint8_t* b = m.base();
  // the stage list: positions 0..3 are the chapters 0, 11 (official), 12 and 47 (mod chapters)
  const u32 chapters[] = {0, 11, 12, 47};
  m.W32(hod::levelrules::mem::kStageList, kMgr);
  m.W32(kMgr + 0xCC, kList);
  m.W32(kMgr + 0xD0, kList + 16);
  for (u32 i = 0; i < 4; i++) m.W32(kList + 4 * i, kEntries + 0x20 * i), m.W32(kEntries + 0x20 * i, chapters[i]);
  PPCContext c{};
  sk::SetOnline([] { return g_online; });
  // one start as the game makes it. unload: +12 is -1 at the enter, else still the stage before
  static int after = 0;
  static u32 after_chapter = 0;
  static uint8_t* after_base = b;
  sk::SetAfterChosen([] { after += hod::levelrules::mem::StageChapter(after_base, &after_chapter); });
  const auto start = [&](u32 position, bool unload) {
    const int had = after;
    if (unload) m.W32(kMgr + 12, 0xFFFFFFFF);
    sk::Enter(&c, b);
    EXPECT(!ad::Decides(), "no rules between the enter and the stage start");
    EXPECT(after == had, "nothing is told the chapter at the enter");
    m.W32(kMgr + 12, position);
    sk::Chosen(c, b);
    EXPECT(position >= 4 || (after == had + 1 && after_chapter == chapters[position]), "told once, with this stage's chapter");
  };
  const auto first_enemies = [&] {  // 600 placements: more than the online limit and the game's 201
    u32 n = 0;
    while (n < 600 && ad::Enemies(c, b, 1, n)) ++n;
    return ad::StageCounts().admitted;
  };
  for (const bool unload : {true, false}) {
    g_log.clear();
    start(2, unload);  // the first stage of all is a mod chapter's
    EXPECT(ad::Decides() && g_log == "B1 " && first_enemies() == 600, "first start (%d): %s", unload, g_log.c_str());
    sk::Chosen(c, b);  // (the same chapter started again without a leave: the counts start again)
    EXPECT(g_log == "B1 E B1 " && ad::Decides() && ad::StageCounts().admitted == 0, "started again: %s", g_log.c_str());
    sk::Leave(&c, b);
    EXPECT(g_log == "B1 E B1 E " && !ad::Decides(), "its leave: %s", g_log.c_str());
    start(2, unload);  // a restart: a new count
    EXPECT(ad::Decides() && ad::StageCounts().admitted == 0 && first_enemies() == 600, "a restart");
    sk::Leave(&c, b);
    g_log.clear();
    start(1, unload);  // mod -> official (the last official chapter)
    EXPECT(!ad::Decides() && g_log == "B0 " && first_enemies() == 0, "mod -> official: %s", g_log.c_str());
    sk::Leave(&c, b);
    g_log.clear();
    start(3, unload);  // official -> mod
    EXPECT(ad::Decides() && g_log == "B1 ", "official -> mod: %s", g_log.c_str());
    g_log.clear();
    start(0, unload);  // a missed leave: the stage before is ended first
    EXPECT(!ad::Decides() && g_log == "E B0 ", "a missed leave: %s", g_log.c_str());
    sk::Leave(&c, b);
    g_online = true;  // a guest or a host
    g_log.clear();
    start(2, unload);
    EXPECT(!ad::Decides() && g_log == "B1 ", "online: the online limit decides (%s)", g_log.c_str());
    sk::Leave(&c, b);
    g_online = false;
  }
  // an index outside the list is no mod chapter
  start(9, true);
  EXPECT(!ad::Decides(), "a position not in the list");
  sk::Leave(&c, b);
  g_log.clear();
  sk::Leave(&c, b);
  EXPECT(g_log.empty(), "a second leave does nothing");
  // the title launched again in the middle of a mod stage: its stage is forgotten, not left (its memory is gone)
  start(2, true);
  EXPECT(ad::Decides(), "a mod stage runs");
  g_log.clear();
  sk::NewLaunch();
  sk::Leave(&c, b);
  EXPECT(g_log.empty() && !ad::Decides(), "a new launch forgets the stage (%s)", g_log.c_str());
  std::printf("%s: stage kind (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
