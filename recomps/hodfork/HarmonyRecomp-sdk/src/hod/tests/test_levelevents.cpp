// openhod: the level events' stage run and the clear request (levelevents.cpp, clear_request.cpp) on a fake guest
// memory: whether the running mode has a clear test (Survival, the mode at GameData +0xFB8 == 2, has none) is known
// from the stage enter on, not from the first stage update; a new run drops the run before's request and its started
// clear; Clear's result and its stage_cleared event. The API, the bus and the boss rows are fakes here.
#include "gen_harness.h"

#include <string>
#include <vector>

#include "../api/api.h"
#include "../api/api_gives.h"
#include "../api/model/model_game.h"
#include "../bus.h"
#include "../levelevents/levelevents.h"
#include "../levelrules/levelrules.h"

// ---- fakes: no API client (Armed false), a model with no memory, a bus that takes nothing, no boss rows
namespace hod::api {
bool Armed() { return false; }
std::string HandleText(char, uint32_t) { return {}; }
char KindLetter(uint32_t) { return 'a'; }
void PostEvent(Event, json::Value) {}
}  // namespace hod::api
namespace hod::api::gives {
void NoteMessage(const model::Model&, uint32_t) {}
}  // namespace hod::api::gives
namespace hod::api::model {
const Model& LiveFast() {
  static const Model m;
  return m;
}
}  // namespace hod::api::model
namespace hod::bus {
Owner* RegisterOwner(const std::string&) { return nullptr; }
bool Subscribe(HookId, Owner*, int, Handler, void*, Gate) { return true; }
bool Unsubscribe(Owner*) { return true; }
}  // namespace hod::bus
namespace hod::levelrules {
bool StageBossDown(uint8_t*, uint32_t*) { return false; }
}  // namespace hod::levelrules

namespace le = hod::levelevents;
using gen_harness::GuestMem;

namespace {

constexpr u32 kMode = 0x82933588 + 0xFB8;   // (2: Survival)
std::vector<le::Event> g_events;

// a request between the stage enter and the first stage update must not read the last stage's mode
void TestClearKnowsTheMode(GuestMem& m) {
  uint8_t* b = m.base();
  le::ResetForTest();

  // a chapter, then Survival: refused before any StageTick
  m.W32(kMode, 0);
  le::StageEnter(b);
  le::StageTick(b);
  le::StageLeave();
  m.W32(kMode, 2);
  le::StageEnter(b);
  EXPECT(!le::RequestClear() && !le::ClearRequested(), "Survival after a chapter: refused before the first update");
  le::StageTick(b);
  EXPECT(!le::RequestClear() && !le::ClearRequested(), "Survival: refused after it too");
  le::StageLeave();

  // Survival, then a chapter: taken before any StageTick, and the first update keeps it
  m.W32(kMode, 0);
  le::StageEnter(b);
  EXPECT(le::RequestClear() && le::ClearRequested(), "a chapter after Survival: taken before the first update");
  EXPECT(!le::RequestClear(), "asked once");
  le::StageTick(b);
  EXPECT(le::ClearRequested(), "the first update keeps the request");
  EXPECT(le::Clear(b, 0, 0) == 1, "the clear test sees it");

  // no guest memory yet: not blocked (the first update says it)
  le::StageLeave();
  le::StageEnter(nullptr);
  EXPECT(le::RequestClear(), "no guest memory: not blocked");
  le::StageLeave();
}

void TestRunLatches(GuestMem& m) {
  uint8_t* b = m.base();
  le::ResetForTest();
  g_events.clear();
  le::SetSink({[](const le::Event& e) { g_events.push_back(e); }, [](le::Kind k) { return k == le::Kind::kStageCleared; }});
  m.W32(kMode, 0);
  le::StageEnter(b);
  EXPECT(le::Clear(b, 0, 0) == 0 && g_events.empty(), "nothing asked: the game's result");
  EXPECT(le::RequestClear() && le::Clear(b, 0, 0) == 1, "asked: the clear");
  EXPECT(g_events.size() == 1 && g_events[0].kind == le::Kind::kStageCleared && g_events[0].how == le::How::kScript,
         "stage_cleared 'script'");
  EXPECT(le::Clear(b, 0, 0) == 1 && g_events.size() == 1, "one event a run");
  // a restart without a leave: a new run, with nothing of the run before
  le::StageEnter(b);
  EXPECT(!le::ClearRequested() && le::Clear(b, 0, 0) == 0, "a new run: the request is gone");
  EXPECT(le::RequestClear() && le::Clear(b, 0, 0) == 1 && g_events.size() == 2, "a new run can be cleared again");
  le::ResetForTest();
}

}  // namespace

int main() {
  GuestMem m;
  m.Map(kMode, 4);
  TestClearKnowsTheMode(m);
  TestRunLatches(m);
  if (g_fail) {
    std::printf("test_levelevents: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_levelevents: all passed\n");
  return 0;
}
