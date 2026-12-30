// openhod: the hint "Pick up" beside a level's own thing (things/things.h), on a fake guest memory. The game's functions it
// calls are fakes that note what they get; what a mirror's prompt gets is read in sub_82461BF8.
#include "gen_harness.h"

#include <string>
#include <vector>

#include "../scriptenemy/guestobj.h"
#include "../textkeys.h"
#include "../things/things.h"

using gen_harness::GuestMem;
namespace th = hod::things;

namespace {


constexpr u32 kStack = 0x70000000, kPlayer = 0x40000000, kHeap = 0x41000000, kSelf = 0x00020005;
struct World {
  GuestMem m;
  u32 next = kHeap;
  bool acts = true, memory = true;
  u32 known = 0, window = 0;     // the one handle the manager knows, and its window
  int made = 0, shown = 0;
  u32 text = 0, reply = 0, whose = 0, sender = 0;
  World() {
    m.Map(0x82000000, 0x980000), m.Map(kStack, 0x10000), m.Map(kPlayer, 0x1000), m.Map(kHeap, 0x10000);
    m.W32(kPlayer + 4, kSelf), m.W32(kPlayer + 2352, 1), m.W32(kPlayer + 2380, 0), m.W32(kPlayer + 2968, 0xFFFFFFFF);
  }
  u32 Alloc(u32 n) { const u32 a = next; next += (n + 15) & ~15u; return a; }
  u32 Window(u32 kind, u32 its_reply) {   // another prompt the player has
    const u32 w = Alloc(24), ask = Alloc(24);
    m.W32(w + 20, ask), m.W32(ask + 12, its_reply), m.W32(ask + 16, kind);
    known = 0x55, window = w;
    m.W32(kPlayer + 2968, known);
    return ask;
  }
};
World* g_w = nullptr;

th::Prompt Ask() {
  PPCContext c = gen_harness::NewContext(kStack + 0x8000);
  c.r3.u64 = 0x1234, c.r11.u64 = 0x77, c.lr = 0x99;
  const th::Prompt p = th::ShowPickUp(c, g_w->m.base(), kPlayer);
  EXPECT(c.r1.u32 == kStack + 0x8000 && c.r3.u32 == 0x1234 && c.r11.u32 == 0x77 && c.lr == 0x99, "the caller's registers are lost");
  return p;
}

}  // namespace

extern "C" REX_FUNC(sub_825FC4B0) { ctx.r3.u64 = g_w->memory && ctx.r4.u32 == 24 ? g_w->Alloc(24) : 0; }
extern "C" REX_FUNC(sub_82441500) { ctx.r3.u64 = 0; }
extern "C" REX_FUNC(sub_8245BE70) {}
extern "C" REX_FUNC(sub_82449450) {
  EXPECT(ctx.r3.u32 == kPlayer && ctx.r4.u32 == 1 && ctx.r5.u32 == 1 && !ctx.r6.u32, "whether it can act, asked as for a mirror");
  ctx.r3.u64 = g_w->acts;
}
extern "C" REX_FUNC(sub_825A6AF8) { ctx.r3.u64 = g_w->known && g_w->m.R32(ctx.r3.u32) == g_w->known ? g_w->window : 0; }
extern "C" REX_FUNC(sub_825A0E88) {
  World& w = *g_w;
  ++w.made, w.text = ctx.r4.u32, w.reply = ctx.r5.u32, w.whose = ctx.r6.u32, w.sender = ctx.r7.u32;
  const u32 at = ctx.r3.u32, ask = w.Alloc(24), owner = w.Alloc(32);
  w.m.W32(at + 8, owner), w.m.W32(at + 20, ask), w.m.W32(ask + 12, w.reply), w.m.W8(ask + 20, 1);
}
extern "C" REX_FUNC(sub_825A6818) {
  g_w->known = 0x66, g_w->window = ctx.r4.u32;
  g_w->m.W32(ctx.r3.u32, g_w->known);
}
extern "C" REX_FUNC(sub_825A8520) { g_w->shown += ctx.r3.u32 == g_w->window; }

int main() {
  {
    World w;
    g_w = &w;
    EXPECT(Ask() == th::Prompt::kShown && w.made == 1 && w.shown == 1, "a prompt");
    EXPECT(w.text == hod::textkeys::ForkId(hod::textkeys::ForkText::kPickUp) && w.reply > 517 && w.whose == kSelf && w.sender == kSelf, "with our text and a reply no player's code knows");
    const u32 ask = w.m.R32(w.window + 20);
    EXPECT(w.m.R32(kPlayer + 2968) == 0x66 && w.m.R32(w.window) == 0x821F40E4 && w.m.R32(ask + 16) == 6 && w.m.R32(w.m.R32(w.window + 8) + 20) == kSelf, "the player's, and a mirror's takes its place");
    w.m.W8(ask + 20, 0), w.m.W32(ask + 8, 0x3F800000);
    EXPECT(Ask() == th::Prompt::kShown && w.made == 1 && w.m.R8(ask + 20) == 1 && !w.m.R32(ask + 8), "asked again it stays");
    w.known = 0;
    EXPECT(Ask() == th::Prompt::kNo && w.made == 1, "one that is just going is waited for");
    w.m.W32(kPlayer + 2968, 0xFFFFFFFF);
    EXPECT(Ask() == th::Prompt::kShown && w.made == 2, "then there is a new one");
  }
  for (const u32 kind : {0u, 1u, 2u, 3u, 4u, 5u, 6u, 7u}) {   // (5, 6: a potion for a player who is down)
    World w;
    g_w = &w;
    const u32 ask = w.Window(kind, 265);
    w.m.W8(ask + 20, 0);
    EXPECT(Ask() == th::Prompt::kBusy && !w.made && !w.m.R8(ask + 20), "a prompt of kind %u stands and is let alone", kind);
  }
  {   // the potion's prompt comes while ours stands
    World w;
    g_w = &w;
    const auto room = [&] {
      PPCContext c = gen_harness::NewContext(kStack + 0x8000);
      c.r3.u64 = kPlayer + 2968, c.r4.u64 = kSelf;
      th::MakeRoom(c, w.m.base());
      EXPECT(c.r3.u32 == kPlayer + 2968 && c.r4.u32 == kSelf && c.r1.u32 == kStack + 0x8000, "what the game's function gets is as it was");
    };
    EXPECT(Ask() == th::Prompt::kShown, "ours");
    room();
    EXPECT(w.m.R32(kPlayer + 2968) == 0xFFFFFFFF, "it goes for the game's");
    (void)w.Window(6, 273);
    room();
    EXPECT(w.m.R32(kPlayer + 2968) == w.known && Ask() == th::Prompt::kBusy, "the game's own stays, and ours waits");
  }
  World w;
  g_w = &w;
  w.acts = false;
  EXPECT(Ask() == th::Prompt::kNo && !w.made, "a player who can't act");
  w.acts = true, w.memory = false;
  EXPECT(Ask() == th::Prompt::kNo && !w.made, "no memory");
  w.memory = true, w.m.W32(kPlayer + 2352, 0);
  EXPECT(Ask() == th::Prompt::kNo && !w.made, "another PC's player");
  w.m.W32(kPlayer + 2352, 1), w.m.W32(kPlayer + 2380, 1);
  EXPECT(Ask() == th::Prompt::kNo && !w.made, "a player who is no longer in the game's hands");
  std::printf("test_things: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
