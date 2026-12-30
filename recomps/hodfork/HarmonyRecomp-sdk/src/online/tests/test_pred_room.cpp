// OpenHoD online: the player prediction goes by the room, not the group (pred_game.cpp itself; B-fork-online-join-pauses-
// prediction): somebody who joins the group and has not told yet what it can do doesn't switch it off in a running stage.
// The side channel, the bus and the net clock are the test's; the room is the real one.
#include <cstdio>
#include <set>
#include <string>
#include <vector>

#include "../game/pred_game.cpp"

using namespace online;
using namespace online::game;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

constexpr uint32_t A = 0x0A000001, B = 0x0A000002, C = 0x0A000003;
static std::set<uint32_t> g_group, g_can;  // online in the group; those that told us "r1p"
static int64_t g_us = 1000000;

namespace online::side {
bool AllHave(const std::string&, uint16_t) {
  for (uint32_t v : g_group)
    if (!g_can.count(v)) return false;
  return true;
}
bool TheyHave(const std::vector<uint32_t>& members, const std::string&, uint16_t) {
  for (uint32_t v : members)
    if (g_group.count(v) && !g_can.count(v)) return false;
  return true;
}
}  // namespace online::side
namespace online::vnet {
std::vector<mesh::Member> Members() { return {}; }
}  // namespace online::vnet
namespace online::game::members {
bool Refresh() { return true; }
}  // namespace online::game::members
namespace online::game::netframe {
int64_t NowUs() { return g_us; }
Clock& Get() {
  static Clock c;
  return c;
}
}  // namespace online::game::netframe
namespace hod::bus {
Owner* RegisterOwner(const std::string&) { return nullptr; }
bool Subscribe(HookId, Owner*, int, Handler, void*, Gate) { return true; }
bool Unsubscribe(Owner*) { return true; }
}  // namespace hod::bus

// One frame of the stage: is the prediction on, and do our records carry the block?
static bool On() {
  g_us += 16667;
  PPCRegister r3;
  PPCRegister* regs[] = {&r3};
  hod::bus::HookCall call{hod::HookId::StageUpdate, regs, 1};
  pred::OnStageUpdate(call, nullptr);
  hod::net::pred::Block block;
  const bool sends = pred::SendBlock(0x1000, &block);
  CHECK(sends == pred::S().on.load());
  return sends;
}

int main() {
  members::Member me, host, other;
  me.id = 2, me.vaddr = B, me.local = true;
  host.id = 1, host.vaddr = A, host.host = true;
  other.id = 3, other.vaddr = C;
  members::Set({host, me});
  g_group = {A}, g_can = {};
  CHECK(!On());  // (the host has not told us yet)
  g_can = {A};
  CHECK(On());
  g_group = {A, C};  // C joins the group: it is in no room of ours and has said nothing yet
  CHECK(On());
  members::Set({host, me, other});  // C comes into the room: its word is needed
  CHECK(!On());
  g_can = {A, C};
  CHECK(On());
  std::printf("test_pred_room: %d failed\n", g_failures);
  return g_failures ? 1 : 0;
}
