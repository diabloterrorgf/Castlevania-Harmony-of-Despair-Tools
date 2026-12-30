// openhod: other picture shapes (src/widescreen.h; HoD Map Editor docs/research/OPENHOD_ASPECT_RATIOS.md §3-4, row
// T-recomp-fork-aspect-ratios): copy-ports of the game's code that assumes a 16:9 picture, each its generated body with
// named edits (gen_copyport.py "ws_*"):
// - sub_825C7210 (ws_backbuffer): the back buffer size choice at start takes BackBufferSize's size;
// - sub_82471B10 (ws_scene_layers): the UI layers' orthographic scale and the UI perspective factor of the picture;
// - sub_82472F08 / sub_82473068 (ws_world_to_hud / ws_hud_to_world): world point to HUD point and back;
// - sub_825A71B8, sub_825A7560, sub_825ADA70 (ws_hud_scale_a / _b, ws_marker_scale): HUD scales of the camera zoom;
// - sub_825AE580 (ws_hud_pos_c): the off-screen arrow's offset from a screen offset (a HUD scale, no frame corner);
// - sub_825ADEF8 (ws_player_arrow): the off-screen player arrow in the visible HUD frame;
// - sub_82475180 (ws_effect_camera): the effect camera centred with the picture's width;
// - sub_825A2740 (ws_fade_quad): the full-screen fade quad's corners at the picture's corners (always);
// - sub_825A45A8, sub_825A9C00 (ws_hud_panel, ws_hud_members): the stage HUD's fixed places (the own player's panel,
//   the other players' gauges) at the picture's edges or in the middle 16:9 area (HUD position, harmony.hud_placement);
// - sub_824008A8 (ws_book_cards): the book's six player cards, parked left of the 16:9 picture while the book is shut,
//   stay past the visible frame's left edge;
// - sub_825C8DF8 (ws_text_view): the text widgets (the START window's text) in the UI layers' 16:9 area, not spread over
//   the picture; sub_825CA470 (ws_text_card): the full-screen cards of the same step (the game's fades) still cover it;
// - sub_823DA700 (ws_help_line): the book's help line cut to the page.
// On a 16:9 picture (and the HUD ones with Keep HUD shape off) every edit gives back the stock value: the bodies run
// as the game's code. The equivalence test (src/hod/tests/test_widescreen_ports.cpp) checks that against the
// generated originals.
//
// HOD_PORT_TEST builds the file for that test: plain C functions instead of the hooks.
#include "../../widescreen.h"
#include "../chars/current.h"  // (ws_hud_panel.inc: the wide current character, chars/wide_sites.py)
#include "../chars/looks_stage.h"  // (ws_hud_members.inc: the member's small body wears the member's look)

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
extern "C" REX_FUNC(sub_82472F08);
extern "C" REX_FUNC(sub_825C0408);
extern "C" REX_FUNC(sub_825B7440);
extern "C" REX_FUNC(__savegprlr_25);
extern "C" REX_FUNC(__restgprlr_25);
// (the HUD panel, the member gauges and the fade quad call these)
extern "C" REX_FUNC(sub_82223348);
extern "C" REX_FUNC(sub_823D2280);
extern "C" REX_FUNC(sub_825A4D58);
extern "C" REX_FUNC(sub_825FC4B0);
extern "C" REX_FUNC(sub_82441B70);
extern "C" REX_FUNC(sub_8245C6E8);
extern "C" REX_FUNC(sub_8245CDD8);
extern "C" REX_FUNC(sub_825AA2B8);
extern "C" REX_FUNC(sub_826151C0);
extern "C" REX_FUNC(sub_82615010);
extern "C" REX_FUNC(sub_82615080);
extern "C" REX_FUNC(rexshim_memcpy);
extern "C" REX_FUNC(__savegprlr_19);
extern "C" REX_FUNC(__restgprlr_19);
extern "C" REX_FUNC(__savegprlr_26);
extern "C" REX_FUNC(__restgprlr_26);
extern "C" REX_FUNC(__savegprlr_29);
extern "C" REX_FUNC(__restgprlr_29);
// (the book's card column calls these)
extern "C" REX_FUNC(sub_823FF2E8);
extern "C" REX_FUNC(sub_823D31C8);
// (the text step, its cards and the book's help line call these)
extern "C" REX_FUNC(sub_825C9368);
extern "C" REX_FUNC(sub_825C9608);
extern "C" REX_FUNC(sub_825FC588);
extern "C" REX_FUNC(sub_825B7BF8);
extern "C" REX_FUNC(sub_82755380);
extern "C" REX_FUNC(sub_82755460);
extern "C" REX_FUNC(sub_8223C9E0);
extern "C" REX_FUNC(sub_82632298);
extern "C" REX_FUNC(__savegprlr_17);
extern "C" REX_FUNC(__restgprlr_17);
extern "C" REX_FUNC(__savegprlr_21);
extern "C" REX_FUNC(__restgprlr_21);
extern "C" REX_FUNC(__savefpr_24);
extern "C" REX_FUNC(__restfpr_24);
#else
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "harmonyrecomp_funcs.h"
#define PORT_FUNC(name) REX_HOOK_RAW(name)

PORT_FUNC(sub_825C7210) {
#include "ws_backbuffer.inc"
}

PORT_FUNC(sub_82471B10) {
#include "ws_scene_layers.inc"
}

PORT_FUNC(sub_825A7560) {
#include "ws_hud_scale_b.inc"
}

PORT_FUNC(sub_825ADA70) {
#include "ws_marker_scale.inc"
}
#endif

namespace {

// The menu book is open: sub_82416FC8 sets the book's byte +925 and moves the text step from the screen's draw list to
// the open page's (sub_82417E48 moves it on with each page), sub_82417208 moves it back and clears the byte.
constexpr uint32_t kBookHolder = 0x8291D954;  // -> the holder -> the book
constexpr uint32_t kBookOpen = 925;

[[maybe_unused]] bool TextOnPage(uint8_t* base) {
  const uint32_t holder = REX_LOAD_U32(kBookHolder);
  const uint32_t book = holder ? REX_LOAD_U32(holder) : 0;
  return book && REX_LOAD_U8(book + kBookOpen) != 0;
}

float LoadF32(uint8_t* base, uint32_t at) {
  PPCRegister r{};
  r.u32 = REX_LOAD_U32(at);
  return r.f32;
}
void StoreF32(uint8_t* base, uint32_t at, float v) {
  PPCRegister r{};
  r.f32 = v;
  REX_STORE_U32(at, r.u32);
}

// sub_825CA470: the card's four corners at `at` (x, y each).
void PlaceCard(uint8_t* base, uint32_t at) {
  namespace ws = harmony::widescreen;
  if (!ws::Frame().active) return;
  const bool page = TextOnPage(base);
  for (uint32_t i = 0; i < 4; ++i, at += 8) {
    StoreF32(base, at, ws::TextCardX(page, LoadF32(base, at)));
    StoreF32(base, at + 4, ws::TextCardY(page, LoadF32(base, at + 4)));
  }
}

// sub_823DA700: the help line's four corners at `at`.
void CutHelpLine(uint8_t* base, uint32_t at) {
  namespace ws = harmony::widescreen;
  if (!ws::Frame().active) return;
  for (uint32_t i = 0; i < 4; ++i, at += 40) {
    float x = LoadF32(base, at), y = LoadF32(base, at + 4);
    float u = LoadF32(base, at + 32), v = LoadF32(base, at + 36);
    ws::CutToPage(&x, &y, &u, &v);
    StoreF32(base, at, x);
    StoreF32(base, at + 4, y);
    StoreF32(base, at + 32, u);
    StoreF32(base, at + 36, v);
  }
}

}  // namespace

// (the test runs these against the generated originals: plain arithmetic on memory, few calls)
PORT_FUNC(sub_825C8DF8) {
#include "ws_text_view.inc"
}

PORT_FUNC(sub_825CA470) {
#include "ws_text_card.inc"
}

PORT_FUNC(sub_823DA700) {
#include "ws_help_line.inc"
}

PORT_FUNC(sub_82472F08) {
#include "ws_world_to_hud.inc"
}

PORT_FUNC(sub_82473068) {
#include "ws_hud_to_world.inc"
}

PORT_FUNC(sub_825A71B8) {
#include "ws_hud_scale_a.inc"
}

PORT_FUNC(sub_825AE580) {
#include "ws_hud_pos_c.inc"
}

PORT_FUNC(sub_825ADEF8) {
#include "ws_player_arrow.inc"
}

PORT_FUNC(sub_82475180) {
#include "ws_effect_camera.inc"
}

PORT_FUNC(sub_825A2740) {
#include "ws_fade_quad.inc"
}

PORT_FUNC(sub_825A45A8) {
#include "ws_hud_panel.inc"
}

PORT_FUNC(sub_825A9C00) {
#include "ws_hud_members.inc"
}

PORT_FUNC(sub_824008A8) {
#include "ws_book_cards.inc"
}
