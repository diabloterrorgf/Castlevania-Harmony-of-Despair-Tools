// openhod: the START menu's rows (sysmenu.h) and its functions as copy-ports (gen_copyport.py "sm_*": their generated
// bodies with their edits).
#include "sysmenu.h"

#include <vector>

#include "../quitstage/quitstage_game.h"
#include "../textkeys.h"
#include "port_common.h"
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
// the functions the copies call (the test defines them)
#define SM_DECL(n) extern "C" REX_FUNC(n);
SM_DECL(__savegprlr_23) SM_DECL(__restgprlr_23) SM_DECL(__savegprlr_24) SM_DECL(__restgprlr_24)
SM_DECL(__savegprlr_27) SM_DECL(__restgprlr_27) SM_DECL(__savegprlr_28) SM_DECL(__restgprlr_28)
SM_DECL(__savegprlr_29) SM_DECL(__restgprlr_29) SM_DECL(__savefpr_21) SM_DECL(__restfpr_21)
SM_DECL(__savefpr_24) SM_DECL(__restfpr_24)
SM_DECL(sub_82222A60) SM_DECL(sub_82223348) SM_DECL(sub_822290B8) SM_DECL(sub_8223CFE8) SM_DECL(sub_8223D228)
SM_DECL(sub_82370628) SM_DECL(sub_823D31C8) SM_DECL(sub_823DC188) SM_DECL(sub_82419DC0) SM_DECL(sub_82419F88)
SM_DECL(sub_8243F6D0) SM_DECL(sub_824420F0) SM_DECL(sub_82445228) SM_DECL(sub_824452A0) SM_DECL(sub_824760C0)
SM_DECL(sub_82476198) SM_DECL(sub_82476250) SM_DECL(sub_824768E8) SM_DECL(sub_825A83C8) SM_DECL(sub_825A8498)
SM_DECL(sub_825AC420) SM_DECL(sub_825AC4C0) SM_DECL(sub_825AC890) SM_DECL(sub_826564E8) SM_DECL(sub_826564F0)
SM_DECL(sub_825ABCA0) SM_DECL(sub_825ABE70) SM_DECL(sub_825AC0F8) SM_DECL(sub_825ACA38) SM_DECL(sub_825AB230)
#undef SM_DECL
#else
#include "harmonyrecomp_funcs.h"
#endif

extern "C" REX_FUNC(sub_82370798);  // text widget: release
extern "C" REX_FUNC(sub_823DC270);  // menu sound

namespace hod::sysmenu {
#if defined(HOD_PORT_TEST)
const std::vector<Action>* g_test_rows = nullptr;   // (a test's own rows, e.g. the game's six)
#endif
namespace {

using hod::port::L32;
using hod::port::L8;
using hod::port::S32;
using hod::port::S8;

constexpr uint32_t kGameData = 0x82933588;
constexpr uint32_t kReplayAt = 4040;
constexpr uint32_t kTextSystem = 0x8291D8F8;
constexpr uint32_t kStockRows = 6;
constexpr float kRowPitch = 48.0f;   // 1920x1080 units
constexpr uint32_t kSoundRefused = 3;
constexpr uint32_t kColourAt = 12;   // the widget's vtable slot: colour (r4: R, G, B, A)
constexpr uint32_t kWhite = 0xFFFFFFFFu, kGrey = 0x707070FFu;

// Every row there is, in the menu's order. No Download Content: there is no Xbox LIVE Marketplace to open
// (T-recomp-fork-hide-download-content; the main menu's: mainmenu.h). No Leaderboards: there are none either
// (T-recomp-fork-leaderboards-row).
const std::vector<Action>& All() {
#if defined(HOD_PORT_TEST)
  if (g_test_rows) return *g_test_rows;
#endif
  static const std::vector<Action> rows = {kResume, kHelp, kAchievements, kQuitStage, kExit};
  return rows;
}

bool Shown(uint8_t* base, Action a) {
  return a != kQuitStage || !L8(base, kGameData + kReplayAt);
}

uint32_t Actions(uint8_t* base, uint32_t obj) { return obj + kTailAt + 8 * Room(base, obj); }

bool Usable(PPCContext& ctx, uint8_t* base, uint32_t action) {
  return action != kQuitStage || quitstage::MayQuit(ctx, base);
}

}  // namespace

uint32_t Bytes() { return kTailAt + 12 * static_cast<uint32_t>(All().size()); }

void Init(uint8_t* base, uint32_t obj) {
  const uint32_t room = static_cast<uint32_t>(All().size());
  S32(base, obj + kRoomAt, room);
  for (uint32_t i = 0; i < 3 * room; ++i) S32(base, obj + kTailAt + 4 * i, 0);
  uint32_t n = 0;
  for (const Action a : All())
    if (Shown(base, a)) S32(base, Actions(base, obj) + 4 * n++, a);
  S32(base, obj + kRowsAt, n);
}

uint32_t Room(uint8_t* base, uint32_t obj) { return L32(base, obj + kRoomAt); }
uint32_t Labels(uint8_t*, uint32_t obj) { return obj + kTailAt; }
uint32_t Copies(uint8_t* base, uint32_t obj) { return obj + kTailAt + 4 * Room(base, obj); }
int32_t LabelBack(uint8_t* base, uint32_t obj) { return 4 - 4 * static_cast<int32_t>(Room(base, obj)); }

uint32_t ActionAt(uint8_t* base, uint32_t obj, uint32_t row) {
  if (L8(base, obj + kTwoRowAt) || row >= Room(base, obj)) return row;
  return L32(base, Actions(base, obj) + 4 * row);
}
uint32_t CursorAction(uint8_t* base, uint32_t obj) { return ActionAt(base, obj, L32(base, obj + kCursorAt)); }

uint32_t TextId(uint8_t* base, uint32_t obj, uint32_t row, uint32_t table) {
  const uint32_t action = ActionAt(base, obj, row);
  if (!L8(base, obj + kTwoRowAt)) {
    if (action == kExit) return textkeys::ForkId(textkeys::ForkText::kReturnToTitle);
    if (action == kQuitStage) return textkeys::ForkId(textkeys::ForkText::kQuitStage);
  }
  return L32(base, table + 4 * action);
}

float CentreShift(uint8_t* base, uint32_t obj) {
  if (L8(base, obj + kTwoRowAt)) return 0.0f;
  // (a row is 3 of the game's 16-unit steps: half of them an added row)
  return 1.5f * static_cast<float>(static_cast<int32_t>(L32(base, obj + kRowsAt)) - static_cast<int32_t>(kStockRows));
}
float HalfGrowth(uint8_t* base, uint32_t obj) { return CentreShift(base, obj) * (kRowPitch / 3.0f); }

void Release(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  for (uint32_t i = 0; i < 2 * Room(base, obj); ++i) {
    const uint32_t at = obj + kTailAt + 4 * i, w = L32(base, at);
    if (!w) continue;
    if (L32(base, kTextSystem)) {
      ctx.r3.u64 = w;
      sub_82370798(ctx, base);
    }
    S32(base, at, 0);
  }
}

void Colour(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (L8(base, obj + kTwoRowAt)) return;
  const uint32_t rows = L32(base, obj + kRowsAt);
  for (uint32_t i = 0; i < rows; ++i) {
    if (ActionAt(base, obj, i) != kQuitStage) continue;   // (the others are always usable)
    const uint32_t w = L32(base, Labels(base, obj) + 4 * i);
    if (!w) continue;
    const uint32_t colour = Usable(ctx, base, kQuitStage) ? kWhite : kGrey;
    const uint64_t sp = ctx.r1.u64;
    ctx.r1.u64 = sp - 144;   // (a frame: the back chain, the callee's save area and the four bytes)
    S32(base, ctx.r1.u32, static_cast<uint32_t>(sp));
    S32(base, ctx.r1.u32 + 128, colour);
    ctx.r3.u64 = w;
    ctx.r4.u64 = ctx.r1.u32 + 128;
    ctx.ctr.u64 = L32(base, L32(base, w) + kColourAt);
    REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);
    ctx.r1.u64 = sp;
  }
}

void PassOver(PPCContext& ctx, uint8_t* base, uint32_t obj, int32_t step) {
  const int32_t rows = static_cast<int32_t>(L32(base, obj + kRowsAt));
  for (int32_t i = 0; i < rows && !Usable(ctx, base, CursorAction(base, obj)); ++i) {
    const int32_t at = static_cast<int32_t>(L32(base, obj + kCursorAt)) + (step < 0 ? -1 : 1);
    S32(base, obj + kCursorAt, static_cast<uint32_t>(at < 0 ? rows - 1 : at >= rows ? 0 : at));
  }
}

uint32_t Press(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  const uint32_t action = CursorAction(base, obj);
  if (L8(base, obj + kTwoRowAt) || action != kQuitStage) return action;
  if (quitstage::Quit(ctx, base)) return kResume;
  ctx.r3.u64 = kSoundRefused;
  sub_823DC270(ctx, base);
  return kNothing;
}

}  // namespace hod::sysmenu

// the constructor: the tail and this stage's rows in place of the count 6
PORT_FUNC(sub_825AB0B0) {
#include "sm_ctor.inc"
}
// the destructor: the tail's widgets
PORT_FUNC(sub_825AB230) {
#include "sm_dtor.inc"
}
// makes the widgets: the tail's arrays, each row's own text
PORT_FUNC(sub_825AC4C0) {
#include "sm_make.inc"
}
// the draw: the tail's arrays, the panel's height, a grey row
PORT_FUNC(sub_825AB540) {
#include "sm_draw.inc"
}
// the panel's edges and the cursor's place
PORT_FUNC(sub_825ABCA0) {
#include "sm_panel.inc"
}
// the rows' and prompts' places
PORT_FUNC(sub_825ABE70) {
#include "sm_layout.inc"
}
// the prompts' button pictures
PORT_FUNC(sub_825AC0F8) {
#include "sm_buttons.inc"
}
// up and down
PORT_FUNC(sub_825ACA38) {
#include "sm_cursor.inc"
}
// a press
PORT_FUNC(sub_825AB6A8) {
#include "sm_press.inc"
}
// the boxes after a press (Return to Titlescreen's question; not signed in)
PORT_FUNC(sub_825AB918) {
#include "sm_exit.inc"
}
