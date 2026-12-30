// openhod: boss rooms in the game (bossroom.h): the gimmick make's port (doors are recorded where every gimmick is
// made) and the game's own calls the module makes (a gimmick's 522, the boss chest). HoD Tools OPENHOD_MODDING_GAPS.md
// §4b. Not in the tests' build (test_bossroom.cpp links fakes of the two calls).
#include "bossroom.h"

#include "../../widescreen_math.h"
#include "../items/loot_game.h"
#include "../levelevents/gimmick_msg.h"
#include "../levelrules/lr_mem.h"
#include "../stageorder/stageorder_game.h"
#include "harmonyrecomp_funcs.h"

using namespace ::hod::levelrules::mem;

// the gimmick make (sub_82377770: r3 name, r4 x, r5 y as the stage record's words, r6 words, r7 length): the game's
// own body (ports/br_gimmick_make.inc, which sets made to the new gimmick after its params call), then the doors and the mods' chests (loot_game.h)
static void br_gimmick_make_body(PPCContext& __restrict ctx, u8* base, u32& made) {
#include "../ports/br_gimmick_make.inc"
}
REX_HOOK_RAW(sub_82377770) {
  const u32 name = ctx.r3.u32;
  const i32 x = ctx.r4.s32, y = ctx.r5.s32;
  const u32 words = ctx.r6.u32;
  u32 made = 0;
  br_gimmick_make_body(ctx, base, made);
  if (made && ::hod::bossroom::On()) ::hod::bossroom::GimmickMade(base, made, name, x, y);
  if (made) ::hod::items::loot::GimmickMade(base, made, x, y, words);
  if (made) ::hod::stageorder::GimmickMade(base, made, name, x, y);   // (what a level's script may work)
}

// the scroll setter (sub_82598150: r3 -> {x, y} the scroll, y down): the game's own body (ports/br_scroll_set.inc),
// which hands the scroll to ClampScroll before it stores it (the camera lock: bossroom.h)
static void br_scroll_set_body(PPCContext& __restrict ctx, u8* base) {
#include "../ports/br_scroll_set.inc"
}
REX_HOOK_RAW(sub_82598150) { br_scroll_set_body(ctx, base); }

// the scroll clamp (sub_82598780: r3 -> {x, y} out, r4 -> the scroll, f1 the zoom): the game's own, then an axis on which
// the stage is smaller than the view (a small level on a picture wider or taller than 16:9) is centred. The game's test
// there gave the min and the max in turn, each frame the other: the picture jumped (B-fork-camera-small-level)
REX_EXTERN(__imp__sub_82598780);
REX_HOOK_RAW(sub_82598780) {
  const double zoom = ctx.f1.f64;
  __imp__sub_82598780(ctx, base);
  const PPCContext keep = ctx;
  u32 size[2] = {};
  ::hod::bossroom::game::StageSize(ctx, base, size[0], size[1]);
  ctx = keep;
  constexpr u32 kView[2] = {0x8291CFB8, 0x8291CFAC}, kMin = 0x82931AC0;   // (the back buffer's size; the clamp's min)
  for (u32 i = 0; i < 2; i++) {
    if (!size[i]) continue;   // (no stage map yet: the game's own)
    const double lo = LF(base, kMin + 4 * i), hi = double(size[i]) * zoom - static_cast<i32>(L32(base, kView[i]));
    if (hi < lo) {
      const float v = static_cast<float>(::harmony::widescreen::math::SmallStageScroll(lo, hi));
      u32 w;
      std::memcpy(&w, &v, 4);
      S32(base, ctx.r3.u32 + 4 * i, w);
    }
  }
}

namespace hod::bossroom::game {

void StageSize(PPCContext& ctx, uint8_t* base, uint32_t& w, uint32_t& h) {
  const PPCContext saved = ctx;
  sub_82592800(ctx, base);
  w = ctx.r3.u32 & 0xFFFF;   // (the clamp's clrlwi r11,r3,16)
  ctx = saved;
  sub_82592868(ctx, base);
  h = ctx.r3.u32 & 0xFFFF;
  ctx = saved;
}

bool SendOnOff(PPCContext& ctx, uint8_t* base, uint32_t handle, bool on) {
  namespace gm = ::hod::gimmickmsg;
  const uint32_t heap = L32(base, gm::kHeapHolder + gm::kHeapAt);
  if (!Ptr(heap) || !handle) return false;
  const PPCContext saved = ctx;
  ctx.r3.u64 = heap;
  ctx.r4.u64 = gm::kSizeOnOff;
  ctx.r5.u64 = 0;
  sub_825FC4B0(ctx, base);   // (the game's message heap: the message)
  const uint32_t msg = ctx.r3.u32;
  if (!Ptr(msg)) {
    ctx = saved;
    return false;
  }
  gm::Fill([&](uint32_t off, uint32_t v) { return S32(base, msg + off, v), true; },
           [&](uint32_t off, uint8_t v) { return S8(base, msg + off, v), true; }, handle, true, on);
  ctx.r3.u64 = msg;
  sub_825BECC0(ctx, base);   // (the game's message post: the door's own handler decides)
  ctx = saved;
  return true;
}

void BossChest(PPCContext& ctx, uint8_t* base) {
  const PPCContext saved = ctx;
  sub_823773D0(ctx, base);   // (533 to the stage's boss chest, as the stock clear sends it: §4b)
  ctx = saved;
}

}  // namespace hod::bossroom::game
