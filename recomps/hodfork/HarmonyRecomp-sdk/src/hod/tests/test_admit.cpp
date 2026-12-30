// openhod: the enemies' admission (src/hod/levelrules/admit.cpp) over faked memory and entity rows.
#include <rex/ppc/context.h>

#include <cstdio>
#include <string>
#include <utility>
#include <vector>

#include "../levelrules/admit.h"
#include "../ports/entitytable.h"
#include "../ports/objheap.h"

namespace ad = hod::admit;

namespace {
uint32_t g_live = 0, g_piece = 0, g_slot = 0;
uint64_t g_room = 0, g_total = 0;
int g_fail = 0;
#define EXPECT(c, ...) ((c) ? (void)0 : (void)(++g_fail, std::printf("FAIL %d: ", __LINE__), std::printf(__VA_ARGS__), std::printf("\n")))
}  // namespace

namespace hod::entitytable {
uint32_t LiveRows() { return g_live; }
uint32_t FreeRows() { return kMaxRows - 1 - g_live; }
}  // namespace hod::entitytable
namespace hod::objheap {
bool HasRoom(PPCContext&, uint8_t*, uint32_t slot, uint32_t piece, uint64_t total) {
  g_slot = slot, g_piece = piece, g_total = total;
  return g_room >= total;
}
}  // namespace hod::objheap

static std::vector<std::pair<std::string, uint32_t>> g_lines;

int main() {
  PPCContext c{};
  // official and online stages: never asked
  for (const auto& [mod, online] : {std::pair{false, false}, std::pair{true, true}}) {
    ad::StageStart(mod, online);
    EXPECT(!ad::Decides() && ad::Enemies(c, nullptr, 1, 0xFFFF) && g_total == 0, "mod %d online %d asks", mod, online);
    EXPECT(ad::StageCounts().admitted == 0, "  nothing counted");
  }
  // memory: 1,000 MiB, each enemy 70 KB, paid for at the load
  ad::StageStart(true, false);
  g_room = 1000ull << 20;
  uint32_t n = 0;
  for (; n < 30000 && ad::Enemies(c, nullptr, 1, n); ++n) g_room -= 62u << 10, ++g_live;
  EXPECT(g_slot == hod::objheap::kHeapObjects && g_piece == ad::kPiece, "the enemies' heap, one whole piece");
  EXPECT(n > 12000 && g_room >= ad::kKeep + static_cast<uint64_t>(n) * ad::kOwed,
         "%u made; what they still owe and the reserve are left (%llu)", n, static_cast<unsigned long long>(g_room));
  EXPECT(!ad::Enemies(c, nullptr, 1, n) && ad::StageCounts().refused == 2 && ad::StageCounts().admitted == n &&
             ad::StageCounts().why == ad::Why::kMemory, "refusals counted with their reason");
  g_room -= static_cast<uint64_t>(n) * ad::kOwed;
  ad::Updated();
  g_room += 1u << 20;
  EXPECT(ad::Enemies(c, nullptr, 1, n), "after the first updates nothing is owed: room again");
  ad::StageEnd();
  // a pool: all its members or none
  ad::StageStart(true, false);
  g_room = ad::kKeep + 10ull * (ad::kPiece + ad::kOwed);
  g_live = 0;
  EXPECT(!ad::Enemies(c, nullptr, 11, 0) && ad::StageCounts().refused == 11, "a pool too big is refused whole");
  EXPECT(ad::Enemies(c, nullptr, 10, 0) && ad::StageCounts().admitted == 10, "one that fits is made whole");
  EXPECT(ad::Enemies(c, nullptr, 0, 0), "an empty pool asks nothing");
  // rows: the target of 18,616 fits, and the end is refused with rows left for everything else
  ad::StageStart(true, false);
  g_room = 1ull << 40;
  for (n = 0, g_live = 0; n < 70000 && ad::Enemies(c, nullptr, 1, 0); ++n) ++g_live;
  EXPECT(n > 18616 && ad::StageCounts().why == ad::Why::kRows, "%u enemies by rows", n);
  EXPECT(hod::entitytable::FreeRows() >= ad::kRowsKept, "rows left for shots and effects");
  // net ids
  ad::StageStart(true, false);
  g_live = 0;
  EXPECT(ad::Enemies(c, nullptr, 1, ad::kIdsEnd - 1) && !ad::Enemies(c, nullptr, 1, ad::kIdsEnd) &&
             ad::StageCounts().why == ad::Why::kIds, "the net ids end before 0xFFFF");
  // objects made at the first update (a bone pillar's segments): owed in full until then, rows and memory
  ad::StageStart(true, false);
  g_live = 0, g_room = ad::kKeep + 100ull * ad::kLater + (ad::kPiece + ad::kOwed);
  for (n = 0; n < 1000 && ad::Enemies(c, nullptr, 1, 0, 0, 10); ++n) {
  }
  EXPECT(n == 9 || n == 10, "%u pillars of 10 segments in room for 100 segments", n);
  ad::Updated();
  EXPECT(ad::Enemies(c, nullptr, 1, 0, 0, 10), "after the first updates nothing is owed");
  ad::StageStart(true, false);
  g_live = 0, g_room = 1ull << 40;
  for (n = 0; n < 70000 && ad::Enemies(c, nullptr, 1, 0, 0, 15); ++n) ++g_live;
  EXPECT(n * 16 <= hod::entitytable::kMaxRows - ad::kRowsKept && n > 3000, "%u pillars of 15 by rows", n);
  // in a load, a big request refused without a look does not hide that a smaller one was refused before it
  ad::StageStart(true, false);
  ad::LoadBegin({});
  g_live = 0, g_room = ad::kKeep + 4ull * (ad::kPiece + ad::kOwed);
  EXPECT(!ad::Enemies(c, nullptr, 5, 0) && !ad::Enemies(c, nullptr, 50, 0), "five and fifty are too many");
  g_room = 1ull << 40;
  EXPECT(!ad::Enemies(c, nullptr, 5, 0), "five again: known, no second look");
  EXPECT(ad::Enemies(c, nullptr, 4, 0), "four were never refused");
  ad::LoadEnd();
  // online: what this PC can hold, then the settled number alone decides
  ad::StageStart(true, true);
  g_live = 0, g_room = ad::kKeep + 9700 * ad::kEntry + 5;
  EXPECT(ad::Online() && !ad::Decides() && ad::ListMax() == ad::kListUnagreed, "nothing settled yet");
  EXPECT(ad::Offer(c, nullptr, 0) == 9700 && g_piece == ad::kPiece, "room for 9,700");
  EXPECT(ad::Offer(c, nullptr, ad::kIdsEnd - 100) == 100 && ad::Offer(c, nullptr, 0xFFFF) == 0, "the net ids left");
  g_room = 1ull << 40;
  EXPECT(ad::Offer(c, nullptr, 0) == hod::entitytable::FreeRows() / 2, "a row kept for each");
  g_live = hod::entitytable::kMaxRows - 1 - ad::kRowsKept - 7;
  EXPECT(ad::Offer(c, nullptr, 0) == 7, "the rows for shots and effects stay");
  g_room = 5;
  EXPECT(ad::Offer(c, nullptr, 0) == 0, "no room at all");
  static int shorts = 0;
  ad::SetShort([] { ++shorts; });
  bool no_room = false;
  const auto listed = [&](uint32_t count, uint32_t needed = 0, uint32_t later = 0, bool copy = false) {
    return ad::Listed(c, nullptr, count, needed, later, copy, &no_room);
  };
  g_live = 0, g_room = 1ull << 40;
  ad::SetListMax(20);
  ad::LoadBegin({2, 5, 3});   // two needed enemies: 5 objects and 3 made later
  for (n = 0; listed(1); ++n) {
  }
  EXPECT(n == 12 && ad::Entries() == 12 && !no_room, "%u ordinary ones: 8 entries are kept back", n);
  EXPECT(listed(1, 4, 3) && ad::Entries() == 19 && listed(1, 1) && ad::Entries() == 20, "the needed ones are let in");
  EXPECT(!listed(1) && ad::StageCounts().refused == 2 && ad::StageCounts().why == ad::Why::kList, "full");
  ad::LoadEnd();
  ad::Updated();
  EXPECT(!listed(1) && !listed(3) && listed(1, 0, 0, true) && ad::Entries() == 21, "in play: only the host's own copy");
  ad::StageStart(true, true);
  ad::SetListMax(20);
  EXPECT(!listed(6, 0, 15) && listed(5, 0, 15) && !listed(1), "a pool whole or not at all, with what its members make later");
  // the number allows it and the memory does not: told once, counted as if made
  ad::StageStart(true, true);
  ad::SetListMax(20);
  g_room = ad::kPiece + ad::kOwed;
  EXPECT(listed(1) && shorts == 0, "room for one");
  EXPECT(!listed(1) && no_room && shorts == 1 && ad::Entries() == 2, "no memory for the second");
  EXPECT(!listed(1, 1) && no_room && shorts == 1 && ad::StageCounts().needed_refused == 1, "told once a stage");
  EXPECT(ad::StageCounts().why == ad::Why::kMemory, "why");
  ad::StageEnd();
  EXPECT(listed(1000) && !ad::Online(), "no stage: not asked");
  ad::SetShort(nullptr);
  // the log of a filling stage: the start, before the first enemy, then every kLogEvery made (a pool may step over one)
  ad::SetRoomLog([](const char* when, uint32_t made) { g_lines.emplace_back(when, made); });
  ad::StageStart(true, false);
  g_room = 1ull << 40, g_live = 0;
  ad::LoadBegin({});
  EXPECT(g_lines.size() == 2 && g_lines[0].first == "stage start" && g_lines[1].first == "before the first enemy" &&
             g_lines[1].second == 0, "%zu lines before any enemy", g_lines.size());
  for (n = 0; n < 2 * ad::kLogEvery - 1; ++n) ad::Enemies(c, nullptr, 1, 0);
  EXPECT(g_lines.size() == 3 && g_lines[2].second == ad::kLogEvery, "one line at %u enemies", ad::kLogEvery);
  ad::Enemies(c, nullptr, 5, 0);
  EXPECT(g_lines.size() == 4 && g_lines[3].second == 2 * ad::kLogEvery + 4, "one line for a pool over the next step");
  ad::LoadEnd();
  ad::StageStart(false, false);
  EXPECT(g_lines.size() == 4, "no line in an official chapter");
  ad::SetRoomLog(nullptr);
  std::printf("%s: enemy admission (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail != 0;
}
