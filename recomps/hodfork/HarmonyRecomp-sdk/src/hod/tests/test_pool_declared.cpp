// openhod: a kind the stage has only in a spawner can be spawned by a script too (B-fork-spawn-pool-kind). Runs the port
// of the function that makes a spawner's pool (levelrules_ports.cpp sub_8224C8B8, cut out by cut_ports.py) over the real
// spawn.cpp; the game's own function and the admission are fakes here.
#include "gen_harness.h"

#include <string>

#include "../spawn/spawn.h"

#define PORT_FUNC(name) extern "C" REX_FUNC(name)
#ifndef REX_EXTERN
#define REX_EXTERN(name) extern "C" REX_FUNC(name)
#endif

namespace hod::port {
static u32 L32(u8* base, u32 at) { return REX_LOAD_U32(at); }
static void S32(u8* base, u32 at, u32 v) { REX_STORE_U32(at, v); }
}  // namespace hod::port
static bool g_decides = false, g_room = true;
namespace hod::admit {
static bool Decides() { return g_decides; }
static bool Online() { return false; }
}  // namespace hod::admit
namespace hod::needed {
static u32 PoolObjects(u8*, u32, u32) { return 0; }
static u32 LaterObjects(u8*, u32, u32) { return 0; }
}  // namespace hod::needed
static bool Admitted(PPCContext&, u8*, u32, u32, u32) { return g_room; }
constexpr u32 kEnemyMgr = 0x40000000, kNextGroupId = 680;

static int g_made = 0;
extern "C" REX_FUNC(__imp__sub_8224C8B8) {  // (as the original: r3 is another value after it)
  ++g_made;
  ctx.r3.u64 = 0;
}
#include "pool_declared.inc"

int main() {
  namespace sp = hod::spawn;
  gen_harness::GuestMem m;
  constexpr u32 kName = 0x40002000, kMgr = 0x40001000;
  m.Map(0x40000000, 0x10000);
  m.W32(kEnemyMgr, kMgr);
  std::vector<sp::Record> recs;
  for (const char* n : {"bat", "zombi"}) {
    sp::Record r;
    r.name = n;
    recs.push_back(r);
  }
  sp::SetRecords(recs);
  const auto pool = [&](const char* name) {
    for (u32 i = 0; i < 16; ++i) m.base()[kName + i] = i < std::strlen(name) ? static_cast<u8>(name[i]) : 0;
    PPCContext c{};
    c.r3.u64 = kName, c.r6.u64 = 3;
    sub_8224C8B8(c, m.base());
  };
  sp::ResetStage();
  EXPECT(!sp::Declared("bat"), "nothing placed yet");
  pool("bat");
  EXPECT(g_made == 1 && sp::Declared("bat"), "a spawner's kind is declared (%d pools made)", g_made);
  EXPECT(!sp::Declared("zombi"), "and no other one");
  // a pool there is no room for is not made: its kind is not in the stage, its group number is used up
  sp::ResetStage();
  g_decides = true, g_room = false;
  pool("bat");
  EXPECT(g_made == 1 && !sp::Declared("bat") && m.R32(kMgr + kNextGroupId) == 1, "no room: not made, not declared");
  std::printf("%s: kinds of spawners are declared (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
