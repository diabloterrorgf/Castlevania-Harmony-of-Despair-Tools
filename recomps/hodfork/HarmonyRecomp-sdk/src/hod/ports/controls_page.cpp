// openhod: Controller Settings page 23 with a tenth action row, "Next skill set" (page_types.h, controls.h; HoD Map
// Editor docs/research/OPENHOD_MOVE_SLOTS.md §4.1, row T-recomp-fork-ingame-controls-page).
//
// - The constructor sub_823E6AF8, update sub_823E6EB0 and draw sub_823E75A8 are copy-ports (gen_copyport.py: their
//   generated bodies with named edits). The row's cursor index is 12, drawn between row 8 and Vibration.
// - The builder, arrows, help and destructor are the game's own functions with the row added around them:
//   - the builder makes the row's label and highlight copy (styled as row 8's, one row pitch below it) and moves
//     Vibration (with its value) one pitch down and Reset / Done down to the bottom room;
//   - the arrows (Vibration's left/right) move down with Vibration;
//   - help places the hand and the help line for row 12 as for row 8 (the action rows share one help text), then one
//     pitch lower; for Vibration, Reset and Done the hand moves down with their labels;
//   - the destructor releases the two widgets before the stock one frees the block.
// Page 23 is reached from Settings (page 56) and from the gear menu (page 17); nothing here depends on which.
#include "page_types.h"

#include <algorithm>
#include <array>
#include <mutex>
#include <vector>

#include <rex/logging/log_category.h>
#include <rex/ppc/hook.h>

#include "../controls.h"
#include "../texts.h"
#include "guest_ui.h"
#include "harmonyrecomp_funcs.h"

#define PORT_FUNC(name) REX_HOOK_RAW(name)

namespace hod::controls_page {

namespace {

// Page 23 data blocks alive now (the grown ones: built by the copy-port). Only the book's thread touches pages.
std::mutex g_mu;
std::vector<uint32_t> g_blocks;

bool IsControlsData(uint32_t data) {
  std::lock_guard lock(g_mu);
  return std::find(g_blocks.begin(), g_blocks.end(), data) != g_blocks.end();
}

constexpr std::array<int32_t, 13> kOrder = {0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 9, 10, 11};

// Widgets of the stock tables (27): w2-w13 the labels of cursor rows 0-11, w14-w25 their highlight copies, w26
// Vibration's value.
constexpr int kRow8Label = 10, kRow8Copy = 22;
constexpr int kVibLabel = 11, kVibCopy = 23, kVibValue = 26;
constexpr int kResetLabel = 12, kResetCopy = 24;
constexpr int kDoneLabel = 13, kDoneCopy = 25;

// The rows' pitch (the 9 action rows are 56 apart). Row 12 sits one pitch below row 8 (y 840), where Vibration was;
// Vibration moves one pitch down (896); Reset and Done (928 / 992 stock) move to 952 / 1008, 56 apart.
constexpr float kPitch = 56.0f;
constexpr float kVibDy = kPitch, kResetDy = 24.0f, kDoneDy = 16.0f;
// The glyphs' y table (9 floats: rows 0-8; a copy of the label positions made at start-up by sub_82802AA0).
constexpr uint32_t kGlyphY = 0x82924C2C;

constexpr std::array<const char*, 9> kButtonNames = {"A", "B", "X", "Y", "LB", "RB", "LT", "RT", "BACK"};

const char* ButtonName(uint8_t button) { return button < kButtonNames.size() ? kButtonNames[button] : "none"; }

float PosX(uint8_t* b, int w) { return gui::LF(b, gui::kCtlTblPos + 8 * w); }
float PosY(uint8_t* b, int w) { return gui::LF(b, gui::kCtlTblPos + 8 * w + 4); }

void MoveDown(PPCContext& c, uint8_t* b, uint32_t data, int w, float dy) {
  gui::Move(c, b, gui::L32(b, data + 4 * w), PosX(b, w), PosY(b, w) + dy);
}

// How far the hand moves for a cursor row the stock help placed (rows 9-11 moved down; others stay).
float HandDy(int32_t row) {
  switch (row) {
    case 9: return kVibDy;
    case 10: return kResetDy;
    case 11: return kDoneDy;
    default: return 0.0f;
  }
}

// The hand object (+116) as the stock help left it, moved down by dy and restarted there.
void ShiftHand(PPCContext& c, uint8_t* b, uint32_t data, float dy) {
  const uint32_t hand = gui::L32(b, data + 116);
  if (!hand || dy == 0.0f) return;
  const uint32_t rec = gui::L32(b, hand);
  if (!rec) return;
  gui::SF(b, rec + 4, gui::LF(b, rec + 4) + dy);
  gui::Call(c, b, sub_823DC940, rec);
}

}  // namespace

int32_t Step(int32_t cursor, int dir) {
  const auto it = std::find(kOrder.begin(), kOrder.end(), cursor);
  const int n = static_cast<int>(kOrder.size());
  if (it == kOrder.end()) return dir < 0 ? kOrder[n - 1] : kOrder[0];
  const int i = static_cast<int>(it - kOrder.begin());
  return kOrder[((i + (dir < 0 ? -1 : 1)) % n + n) % n];
}

bool Remap(PPCContext& ctx, uint8_t* base, uint32_t data) {
  (void)data;
  const uint32_t pad = gui::Pad(ctx, base);
  for (uint8_t button = 0; button < controls::kButtons; ++button) {
    if (!gui::Pressed(ctx, base, controls::ButtonCode(button), pad)) continue;
    // The skill action's own button is not refused here: which of the 9 stock rows is the skill action is not proven
    // yet. The skill-set switch ignores a chord of the skill button with itself.
    if (!controls::SetBinding(controls::Action::kNextSkillSet, button)) return false;
    REXLOG_INFO("[controls] Next skill set = {}", ButtonName(button));
    return true;
  }
  return false;
}

void Reset() {
  controls::ResetDefaults();
  REXLOG_INFO("[controls] Next skill set = {} (reset to default)",
              ButtonName(controls::Binding(controls::Action::kNextSkillSet)));
}

bool Changed(uint8_t* base, uint32_t data) {
  if (!IsControlsData(data)) return false;
  return gui::L8(base, data + pages::kControlsSnapshot) != controls::Binding(controls::Action::kNextSkillSet);
}

int32_t PadRow(int32_t cursor) {
  if (cursor != pages::kControlsRow) return cursor;
  return controls::Binding(controls::Action::kNextSkillSet) < controls::kButtons ? 0 : 99;
}

uint32_t PadButton(uint8_t* base, uint32_t map, int32_t cursor) {
  if (cursor == pages::kControlsRow) return controls::Binding(controls::Action::kNextSkillSet);
  return gui::L8(base, map + static_cast<uint32_t>(cursor));
}

float GlyphY(uint8_t* base) { return gui::LF(base, kGlyphY + 4 * 8) + kPitch; }

void Forget() {
  std::lock_guard lock(g_mu);
  g_blocks.clear();
}

}  // namespace hod::controls_page

// ---- Controller Settings page 23
PORT_FUNC(sub_823E6AF8) {
#include "controls_page_ctor.inc"
}

PORT_FUNC(sub_823E6EB0) {
#include "controls_page_update.inc"
}

PORT_FUNC(sub_823E75A8) {
#include "controls_page_draw.inc"
}

REX_EXTERN(__imp__sub_823E77C0);
REX_EXTERN(__imp__sub_823E79F8);
REX_EXTERN(__imp__sub_823E7B28);
REX_EXTERN(__imp__sub_823E6C18);

// The builder (r3 = the data block): the game's 27 widgets, then row 12's label and highlight copy, and the rows below
// it moved down.
REX_HOOK_RAW(sub_823E77C0) {
  namespace gui = hod::gui;
  using namespace hod::controls_page;
  const uint32_t data = ctx.r3.u32;
  __imp__sub_823E77C0(ctx, base);
  {
    std::lock_guard lock(g_mu);
    if (std::find(g_blocks.begin(), g_blocks.end(), data) == g_blocks.end()) g_blocks.push_back(data);
  }
  const std::string text = hod::texts::Say(hod::texts::Msg::kNextSkillSet);
  const uint32_t label = gui::MakeTextStyled(ctx, base, gui::ControlsStyle(base, kRow8Label), PosX(base, kRow8Label),
                                             PosY(base, kRow8Label) + kPitch, text.c_str());
  const uint32_t copy = gui::MakeTextStyled(ctx, base, gui::ControlsStyle(base, kRow8Copy), PosX(base, kRow8Copy),
                                            PosY(base, kRow8Copy) + kPitch, text.c_str());
  gui::Colour(ctx, base, copy, 0xFF0000FFu);  // as the builder colours the 12 copies
  gui::S32(base, data + hod::pages::kControlsRowLabel, label);
  gui::S32(base, data + hod::pages::kControlsRowCopy, copy);
  for (int w : {kVibLabel, kVibCopy, kVibValue}) MoveDown(ctx, base, data, w, kVibDy);
  for (int w : {kResetLabel, kResetCopy}) MoveDown(ctx, base, data, w, kResetDy);
  for (int w : {kDoneLabel, kDoneCopy}) MoveDown(ctx, base, data, w, kDoneDy);
  REXLOG_INFO("[controls] Controller Settings page opened: Next skill set = {}{}",
              ButtonName(hod::controls::Binding(hod::controls::Action::kNextSkillSet)), label && copy ? "" : " (no label)");
}

// The arrows (r3 = the data block): the game's, beside Vibration's value, then moved down with it. The object at +112
// holds two entries; each entry's record has x, y at +0.
REX_HOOK_RAW(sub_823E79F8) {
  namespace gui = hod::gui;
  using namespace hod::controls_page;
  const uint32_t data = ctx.r3.u32;
  __imp__sub_823E79F8(ctx, base);
  if (!IsControlsData(data)) return;
  const uint32_t arrows = gui::L32(base, data + 112);
  if (!arrows) return;
  for (uint32_t k = 0; k < 2; ++k) {
    const uint32_t entry = gui::L32(base, arrows + 4 * k);
    if (!entry) continue;
    const uint32_t rec = gui::L32(base, entry);
    if (rec) gui::SF(base, rec + 4, gui::LF(base, rec + 4) + kVibDy);
  }
}

// Help (r3 = data, r4 = row): row 12 as row 8 (the action rows' help line, 0xC002D), the hand one pitch lower; rows
// 9-11 the game's, the hand moved down with their labels; rows 0-8 the game's.
REX_HOOK_RAW(sub_823E7B28) {
  using namespace hod::controls_page;
  const uint32_t data = ctx.r3.u32;
  const int32_t row = ctx.r4.s32;
  if (!IsControlsData(data)) return __imp__sub_823E7B28(ctx, base);
  const bool twelve = row == hod::pages::kControlsRow;
  if (twelve) ctx.r4.s64 = 8;
  __imp__sub_823E7B28(ctx, base);
  ShiftHand(ctx, base, data, twelve ? kPitch : HandDy(row));
}

// Destructor body (r3 = the page): row 12's widgets released before the game's releases the rest and frees the block.
REX_HOOK_RAW(sub_823E6C18) {
  namespace gui = hod::gui;
  using namespace hod::controls_page;
  const uint32_t page = ctx.r3.u32;
  const uint32_t data = gui::L32(base, page + 156);
  if (data && IsControlsData(data)) {
    for (uint32_t off : {hod::pages::kControlsRowLabel, hod::pages::kControlsRowCopy}) {
      gui::Release(ctx, base, gui::L32(base, data + off));
      gui::S32(base, data + off, 0);
    }
    std::lock_guard lock(g_mu);
    std::erase(g_blocks, data);
  }
  ctx.r3.u64 = page;
  __imp__sub_823E6C18(ctx, base);
}
