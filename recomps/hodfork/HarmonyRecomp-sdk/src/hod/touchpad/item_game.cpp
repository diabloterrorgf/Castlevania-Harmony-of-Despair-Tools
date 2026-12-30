// OpenHoD: the ITEM button in the game (item.h): the prompt it looks at, and the presses it makes.
#include <atomic>
#include <chrono>
#include <mutex>

#include <rex/logging/log_category.h>
#include <rex/ppc/hook.h>

#include "../bus.h"
#include "../levelrules/lr_mem.h"
#include "../ports/loading_page.h"
#include "item.h"
#include "touchpad.h"
#include "turns.h"

namespace hod::touchpad {
namespace {

namespace m = ::hod::levelrules::mem;

constexpr uint32_t kMap = m::kGameData + 4120;   // the save's nine bytes, action -> physical button (sub_824495E8)
constexpr uint32_t kPlayers = 0x8291D968;        // -> the character table, +0x14 the 6 players' handles (bossroom.cpp)
constexpr uint32_t kLocal = 0x930, kPrompt = 0xB98;
constexpr uint32_t kWindows = 0x8291D9D8;        // the window manager's word (sub_825A6AF8)
constexpr uint32_t kPromptVtable = 0x821F40E4;
constexpr uint8_t kClosing = 3;                  // (0 not there, 1 opening, 2 open; sub_8259F058)
constexpr float kAllThere = 0.2f;                // (0x82103D38, compared as the game does)

std::atomic<uint32_t> g_taps{0}, g_press{0};
ItemPress g_item;   // (the game's thread)

// sub_825A6AF8: two std::maps, handle -> window (heads +12, +24; node: left +0, parent +4, right +8, key +12, window +16, nil +21)
uint32_t WindowOf(uint8_t* b, uint32_t handle) {
  const uint32_t slot = m::L32(b, kWindows), manager = m::Ptr(slot) ? m::L32(b, slot) : 0;
  if (!m::Ptr(manager)) return 0;
  for (const uint32_t at : {12u, 24u}) {
    const uint32_t head = m::L32(b, manager + at);
    uint32_t node = m::Ptr(head) ? m::L32(b, head + 4) : 0;
    for (int i = 0; i < 64 && m::Ptr(node) && node != head && !m::L8(b, node + 21); ++i) {
      const uint32_t key = m::L32(b, node + 12);
      if (key == handle) return m::L32(b, node + 16);
      node = m::L32(b, node + (handle < key ? 0 : 8));
    }
  }
  return 0;
}

Prompt Look(uint8_t* b) {
  const uint32_t list = m::L32(b, kPlayers), handles = m::Ptr(list) ? m::L32(b, list + 0x14) : 0;
  for (uint32_t i = 0; m::Ptr(handles) && i < 6; ++i) {
    const uint32_t p = m::EntityOf(b, m::L32(b, handles + 4 * i));
    if (!m::Ptr(p) || m::L32(b, p + kLocal) != 1) continue;
    const uint32_t handle = m::L32(b, p + kPrompt), window = handle && handle != 0xFFFFFFFFu ? WindowOf(b, handle) : 0;
    if (!m::Ptr(window) || m::L32(b, window) != kPromptVtable) return Prompt::kNone;
    const uint32_t widget = m::L32(b, window + 12);
    if (!m::Ptr(widget)) return Prompt::kOpening;
    if (m::LF(b, widget + 128) != kAllThere) return Prompt::kOpening;
    return m::L8(b, widget + 393) == kClosing ? Prompt::kClosing : Prompt::kReady;   // (closing: its float stays at 0.2)
  }
  return Prompt::kNone;
}

uint32_t Button(uint8_t* b, uint32_t action) { return PadBits(m::L8(b, kMap + action)); }

// Every frame of a played stage, before the stage's update.
void Frame() {
  const uint32_t taps = g_taps.load();
  static uint32_t known = 0;
  static int64_t last = 0;
  const int64_t now = loadingpage::NowMs();
  if (now - last > loadingpage::kPlayingMs) {   // (a tap in a menu isn't for the stage, and one that a pause cut off is over)
    known = taps;
    g_item.Reset(taps);
    g_press.store(0);
  }
  last = now;
  if (taps == known && !g_item.Busy()) return;   // (nothing is read while nobody asks)
  known = taps;
  uint8_t* b = rex::ppc::GetBoundThread().base;
  if (!b) return;
  static bool pressed = false;
  const bool before = g_item.Busy();
  const Prompt prompt = Look(b);
  const auto out = g_item.Step(taps, prompt, static_cast<double>(now) / 1000);
  const uint32_t item = Button(b, kItemAction), confirm = Button(b, kConfirmAction);
  g_press.store((out.item ? item : 0) | (out.confirm ? confirm : 0));
  pressed = (before && pressed) || out.confirm;
  if (!before && g_item.Busy()) REXLOG_INFO("openhod: touch: ITEM: buttons {:05X}, then {:05X}", item, confirm);
  if (before && !g_item.Busy()) REXLOG_INFO("openhod: touch: ITEM: done ({})", g_item.Taken() ? "confirmed" : pressed ? "the game did not take the press" : prompt == Prompt::kNone ? "no prompt" : "the prompt did not get ready");
}

std::atomic<bool> g_turns{false};

// The game's main thread, once per frame on every screen.
bus::Result OnFrameEnd(bus::HookCall&, void*) {
  uint8_t* b = rex::ppc::GetBoundThread().base;
  const bool turns = b && PageTurns(b);
  if (g_turns.exchange(turns, std::memory_order_relaxed) != turns) REXLOG_INFO("openhod: touch: LT and RT turn pages here: {}", turns);
  return bus::Result::kContinue;
}

}  // namespace

void Item() { g_taps.fetch_add(1); }

bool MenuTurns() { return g_turns.load(std::memory_order_relaxed); }

void Arm() {
  loadingpage::g_on_play.store(&Frame);
  static std::once_flag once;
  std::call_once(once, [] { bus::Subscribe(HookId::ApiFrameEnd, bus::RegisterOwner("touch menus"), 60, &OnFrameEnd); });
}

void Filter(uint32_t user, bool state, uint16_t* buttons, uint8_t* lt, uint8_t* rt) {
  const uint32_t extra = g_press.load(std::memory_order_relaxed);
  if (extra && user == 0 && state && loadingpage::Playing()) Press(extra, buttons, lt, rt);
}

}  // namespace hod::touchpad
