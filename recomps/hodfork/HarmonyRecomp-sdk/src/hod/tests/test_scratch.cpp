// openhod: the frame's scratch memory (src/hod/ports/scratch.cpp) against the game's originals (gen/scratch.inc): the
// same places and bytes while it has room, blocks of their own past its end, and no write without memory.
#include "gen_harness.h"

#include <vector>

#include "../ports/guestroom.h"
#include "../ports/leftout.h"
#include "../ports/scratch.h"

#define X(n) extern "C" REX_FUNC(n);
X(sub_82615138) X(sub_826151C0) X(sub_82615228) X(sub_8262B020) X(sub_82226B70) X(sub_822269F0) X(sub_82227110)
X(sub_82227048) X(sub_82371AF8) X(sub_826152A0) X(sub_8262AF28) X(sub_8261AF78) X(sub_82628DD8)
#undef X
#include "gen/scratch.inc"

namespace {
gen_harness::GuestMem* g_m = nullptr;
u32 g_next = 0, g_calls = 0;
bool g_heap = true, g_room = true;
std::vector<u32> g_freed, g_given;
constexpr u32 kArena = 0x40000000, kArenaSize = 0x1000, kVec = 0x41000000, kSrc = 0x41000100, kData = 0x41001000;
constexpr u32 kPic = 0x41100000, kBlocks = 0x42000000, kRoom = 0x43000000, kStack = 0x44010000;
}  // namespace
extern "C" REX_FUNC(sub_82615138) {}  // the spin lock
extern "C" REX_FUNC(sub_826151C0) { ctx.r3.u64 = g_heap ? kBlocks + 0x10000 * g_next++ : 0; }
extern "C" REX_FUNC(sub_82615228) { g_freed.push_back(ctx.r3.u32); }
extern "C" REX_FUNC(sub_8262B020) { EXPECT(false, "the copy never grows"); }
extern "C" REX_FUNC(sub_82226B70) {}
extern "C" REX_FUNC(sub_822269F0) {}
extern "C" REX_FUNC(sub_82227110) {}
extern "C" REX_FUNC(sub_82227048) {}
extern "C" REX_FUNC(sub_82371AF8) {}
extern "C" REX_FUNC(__imp__sub_826152A0) { gen_sub_826152A0(ctx, base); }
extern "C" REX_FUNC(__imp__sub_8262AF28) { gen_sub_8262AF28(ctx, base); }
extern "C" REX_FUNC(__imp__sub_8261AF78) { gen_sub_8261AF78(ctx, base); }
extern "C" REX_FUNC(__imp__sub_82628DD8) { ++g_calls; }
namespace hod::guestroom {
uint32_t Take(uint32_t) { return g_room ? kRoom : 0; }
void Give(uint32_t a) { g_given.push_back(a); }
}  // namespace hod::guestroom

int main() {
  gen_harness::GuestMem a, b;
  for (auto* m : {&a, &b}) {
    m->Map(0x8291C000, 0x2000), m->Map(kArena, 0x2000), m->Map(kVec, 0x200000), m->Map(kBlocks, 0x200000);
    m->Map(kRoom, 0x10000), m->Map(kStack - 0x10000, 0x10000);
    m->W32(0x8291CF54, kArena), m->W32(0x8291CF58, kArena + kArenaSize), m->W32(0x8291CF5C, kArena);
    for (u32 i = 0; i < 1000; i++) {
      m->W32(kData + 4 * i, kPic + 0x200 * i);
      m->W32(kPic + 0x200 * i + 416, i % 7 ? 4 : 0);  // (one without vertices is passed over)
    }
  }
  const auto call = [&](gen_harness::GuestMem& m, PPCFunc* f, u32 r3, u32 r4) {
    g_m = &m;
    PPCContext c = gen_harness::NewContext(kStack - 0x400);
    c.r3.u64 = r3, c.r4.u64 = r4;
    f(c, m.base());
    return c.r3.u32;
  };
  // a layer's copy of n pictures, as sub_8261AE30 makes it
  const auto copy = [&](gen_harness::GuestMem& m, bool port, u32 n) {
    m.W32(kSrc + 4, kData), m.W32(kSrc + 8, kData + 4 * n), m.W32(kSrc + 12, kData + 4 * n);
    call(m, port ? sub_8262AF28 : gen_sub_8262AF28, kVec, n);
    call(m, port ? sub_8261AF78 : gen_sub_8261AF78, kVec, kSrc);
  };
  for (const u32 n : {0u, 5u, 300u, 700u, 19u}) {  // 1,024 in all: exactly full
    copy(a, true, n), copy(b, false, n);
    EXPECT(std::memcmp(a.base() + kArena, b.base() + kArena, 0x2000) == 0 &&
               std::memcmp(a.base() + kVec, b.base() + kVec, 16) == 0 && a.R32(0x8291CF5C) == b.R32(0x8291CF5C),
           "%u pictures: the game's bytes", n);
  }
  EXPECT(a.R32(0x8291CF5C) == kArena + kArenaSize && hod::scratch::Blocks() == 0, "exactly full, no block");
  copy(a, true, 70);
  EXPECT(a.R32(kVec + 4) == kBlocks && a.R32(kVec + 8) == kBlocks + 4 * 60 && hod::scratch::Blocks() == 1,
         "past the end: a block of its own (%08X)", a.R32(kVec + 4));
  EXPECT(a.R32(kBlocks) == kPic + 0x200 && a.R32(kArena + kArenaSize) == 0, "  with the copy, nothing behind the end");
  g_heap = false;
  copy(a, true, 70);
  EXPECT(a.R32(kVec + 4) == kRoom && hod::scratch::Blocks() == 2, "the heap full: the memory the game never uses");
  g_room = false;
  copy(a, true, 70);
  EXPECT(a.R32(kVec + 4) == 0 && a.R32(kVec + 8) == 0 && hod::leftout::FrameEnd() == 70,
         "no memory: an empty copy, 70 pictures counted");
  call(a, sub_82628DD8, kVec, kSrc);
  EXPECT(g_calls == 0 && hod::leftout::FrameEnd() == 70, "  the other layer kind too");
  PPCContext c = gen_harness::NewContext(kStack - 0x400);
  hod::scratch::FrameBegin(c, a.base());
  EXPECT(g_freed == std::vector<u32>{kBlocks} && g_given == std::vector<u32>{kRoom} && hod::scratch::Blocks() == 0,
         "the next frame frees both");
  std::printf("%s: frame scratch (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
