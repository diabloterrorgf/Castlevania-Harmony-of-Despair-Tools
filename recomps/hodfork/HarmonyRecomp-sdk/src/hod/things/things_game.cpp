// openhod: the hint "Pick up" (things.h), made as the game makes a mirror's (sub_82461BF8).
#include "things.h"

#include <atomic>

#include <rex/ppc/hook.h>

#include "../scriptenemy/guestobj.h"
#include "../textkeys.h"

extern "C" REX_FUNC(sub_825FC4B0);   // the game's allocator (heap, size, 0)
extern "C" REX_FUNC(sub_825A0E88);   // a button prompt: r3 its window, r4 text id, r5 its reply, r6 the player, r7 the sender
extern "C" REX_FUNC(sub_825A6818);   // r3 out: its handle, r4 a window: into the window manager
extern "C" REX_FUNC(sub_825A8520);   // r3 a window: shown
extern "C" REX_FUNC(sub_825A6AF8);   // r3 a handle's place: its window, 0: gone
extern "C" REX_FUNC(sub_82449450);   // r3 a player, r4 1, r5 1, r6 0: it can act (the mirrors' question)

namespace hod::things {

namespace {

using namespace scriptenemy::guest;

constexpr uint32_t kLocal = 2352, kSeat = 2380, kPrompt = 2968, kEntity = 4;   // a player's
constexpr uint32_t kHeapHolder = 0x828F5778, kWindowHeap = 4, kWindowBytes = 24, kPromptVtable = 0x821F40E4;
constexpr uint32_t kWindowOwner = 8, kWindowAsk = 20;                          // a window's: the block that says whose it is, its question
constexpr uint32_t kAskTime = 8, kAskReply = 12, kAskKind = 16, kAskKeep = 20;
// Of kinds 5 and 6, the game's two that every other prompt takes the place of. Ours is told by its reply: a message number no player's
// code knows (sub_82460B38 leaves all above 517 alone); the press is read by the script itself
constexpr uint32_t kLowest = 6, kReply = 0x300;

struct Saved {
  PPCContext& ctx;
  const PPCContext was;
  explicit Saved(PPCContext& c) : ctx(c), was(c) {}
  ~Saved() {
    const auto fp = ctx.fpscr;   // (as rex::ppc::Call)
    ctx = was;
    ctx.fpscr = fp;
  }
};

std::atomic<bool> g_made{false};   // there was one of ours in this run

// The window of a prompt's handle (0: gone); at: room on the stack
uint32_t Window(PPCContext& ctx, uint8_t* b, uint32_t at, uint32_t handle) {
  S32(b, at, handle);
  ctx.r3.u64 = at;
  sub_825A6AF8(ctx, b);
  return ctx.r3.u32;
}
bool Ours(const uint8_t* b, uint32_t ask) { return ask && L32(b, ask + kAskKind) == kLowest && L32(b, ask + kAskReply) == kReply; }

}  // namespace

void MakeRoom(PPCContext& ctx, uint8_t* b) {
  if (!g_made.load(std::memory_order_relaxed)) return;
  const uint32_t at = ctx.r3.u32, have = L32(b, at);
  if (have == 0xFFFFFFFFu) return;
  Saved saved(ctx);
  Frame f(ctx, b);
  const uint32_t w = Window(ctx, b, f.at, have);
  if (w && Ours(b, L32(b, w + kWindowAsk))) S32(b, at, 0xFFFFFFFFu);
}

Prompt ShowPickUp(PPCContext& ctx, uint8_t* b, uint32_t p) {
  if (!p || L32(b, p + kLocal) != 1 || static_cast<int32_t>(L32(b, p + kSeat)) >= 1) return Prompt::kNo;
  Saved saved(ctx);
  Frame f(ctx, b);
  ctx.r3.u64 = p, ctx.r4.u64 = 1, ctx.r5.u64 = 1, ctx.r6.u64 = 0;
  sub_82449450(ctx, b);
  if (!(ctx.r3.u32 & 0xFF)) return Prompt::kNo;
  if (const uint32_t have = L32(b, p + kPrompt); have != 0xFFFFFFFFu) {
    const uint32_t w = Window(ctx, b, f.at, have);
    if (!w) return Prompt::kNo;   // (it has just gone. The game waits a frame then for its own; so do we)
    const uint32_t ask = L32(b, w + kWindowAsk);
    if (!Ours(b, ask)) return Prompt::kBusy;
    SF(b, ask + kAskTime, 0);
    S8(b, ask + kAskKeep, 1);
    return Prompt::kShown;
  }
  const uint32_t self = L32(b, p + kEntity);
  ctx.r3.u64 = L32(b, kHeapHolder + kWindowHeap), ctx.r4.u64 = kWindowBytes, ctx.r5.u64 = 0;
  sub_825FC4B0(ctx, b);
  const uint32_t w = ctx.r3.u32;
  if (!w) return Prompt::kNo;
  ctx.r3.u64 = w, ctx.r4.u64 = textkeys::ForkId(textkeys::ForkText::kPickUp), ctx.r5.u64 = kReply, ctx.r6.u64 = self, ctx.r7.u64 = self;
  sub_825A0E88(ctx, b);
  S32(b, w, kPromptVtable);
  if (const uint32_t ask = L32(b, w + kWindowAsk)) S32(b, ask + kAskKind, kLowest);
  ctx.r3.u64 = f.at, ctx.r4.u64 = w;
  sub_825A6818(ctx, b);
  S32(b, p + kPrompt, L32(b, ctx.r3.u32));
  S32(b, L32(b, w + kWindowOwner) + 20, self);
  ctx.r3.u64 = w;
  sub_825A8520(ctx, b);
  g_made.store(true, std::memory_order_relaxed);
  return Prompt::kShown;
}

}  // namespace hod::things

#if !defined(HOD_PORT_TEST)
REX_EXTERN(__imp__sub_82454750);
REX_EXTERN(__imp__sub_82454840);
REX_HOOK_RAW(sub_82454750) {
  ::hod::things::MakeRoom(ctx, base);
  __imp__sub_82454750(ctx, base);
}
REX_HOOK_RAW(sub_82454840) {
  ::hod::things::MakeRoom(ctx, base);
  __imp__sub_82454840(ctx, base);
}
#endif
