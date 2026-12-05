// Gamepad on the runtime's message box (hub feature "pad-message-box", the built-in game mod "Gamepad on message
// boxes"; 2026-12-05). The recomp runtime answers the game's XamShowMessageBoxUI (the pause menu's Exit Game "Any
// unsaved data will be lost. Are you sure?") with an ImGui popup in rexruntime.dll that only a mouse click answers.
// With the feature on, a pad does: A picks the first button (Yes), B the last one (No; the only one of a one-button
// box).
//
// How: rexruntime.dll exports the dialog's vtable (??_7MessageBoxDialog@xam@kernel@rex@@6B@), its OnDraw and
// ImGuiDialog::Close. Slot 4 (OnDraw) is pointed at a wrapper. Each time the box is drawn (the UI thread, about 60
// times a second while it is open), the wrapper reads the XInput pads 0-3. A or B newly pressed once the box is on
// screen writes the chosen button into the dialog and calls the runtime's own Close, the same as a click on that
// button does (a click: chosen_button_ = i, Close()), and skips that frame's drawing; the runtime then answers the
// game with that button. Buttons already held when the box opens (the A that picked Exit Game) count only after they
// are let go. Nothing of the game's code is touched; the exe and the runtime files stay as they are.
//
// The dialog's fields (rexglue-sdk src/kernel/xam/xam_ui.cpp MessageBoxDialog, MSVC x64): has_opened_ +0x70, shown_ +0x71, buttons_
// (std::vector<std::string>) begin +0xB8 / end +0xC0, 32-byte strings, chosen_button_ +0xD4; ImGuiDialog's
// has_close_pending_ +0x10. install() checks them against the OnDraw code first (the loads and stores that use them);
// another runtime build that moved them leaves the feature off with a log line ("features: pad-message-box off
// (why)", the line the Mod Loader shows under the mod).
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstring>
#include "padmap.h"   // (padmap::reads: a copy with HOD_PAD answers only with its own pad)

namespace padbox {

constexpr const char* kId = "pad-message-box";
constexpr size_t kOpened = 0x70, kShown = 0x71, kBegin = 0xB8, kEnd = 0xC0, kChosen = 0xD4, kClosePending = 0x10, kStr = 32;
constexpr uint32_t kMaxButtons = 3;   // (XamShowMessageBoxUI's limit)
constexpr uint16_t kA = 0x1000, kB = 0x2000;   // (XINPUT_GAMEPAD_A / _B)
constexpr int kSlot = 4;                       // (OnDraw's vtable slot: ~dtor, WantsMouse, OnShow, OnClose, OnDraw)

// ---- the decision (offline-tested: test_padbox.cpp)
struct Gate {
  const void* box = nullptr;
  uint16_t mask = 0;   // (buttons held since the box opened: not counted until let go)
  uint16_t prev = 0;
};
// box: the dialog being drawn; fresh: it has not opened its popup yet (a new box, even at a freed one's address);
// buttons: the pads' buttons now (OR of 0-3); count: its buttons; shown: on screen. -> the button to choose, or -1.
static int decide(Gate& g, const void* box, bool fresh, uint16_t buttons, uint32_t count, bool shown) {
  if (box != g.box || fresh) g.box = box, g.mask = buttons, g.prev = buttons;
  g.mask &= buttons;
  uint16_t down = buttons & (uint16_t)~g.prev & (uint16_t)~g.mask;
  g.prev = buttons;
  if (!shown || count == 0 || count > kMaxButtons) return -1;
  if (down & kA) return 0;
  if (down & kB) return (int)count - 1;
  return -1;
}

// ---- the runtime's code: the checks install() makes on OnDraw's first bytes (rexruntime.dll of Wrexxial's v0.6.0)
struct Pat {
  const char* what;
  uint8_t b[10];
  int n;
};
static const Pat kPats[] = {
    {"has_opened_ = true", {0xC6, 0x46, 0x70, 0x01}, 4},                                         // mov byte [rsi+70h], 1
    {"shown_ = true", {0xC6, 0x46, 0x71, 0x01}, 4},                                              // mov byte [rsi+71h], 1
    {"buttons_ begin", {0x48, 0x8B, 0x8E, 0xB8, 0x00, 0x00, 0x00}, 7},                           // mov rcx, [rsi+0B8h]
    {"buttons_ end", {0x48, 0x8B, 0x86, 0xC0, 0x00, 0x00, 0x00}, 7},                             // mov rax, [rsi+0C0h]
    {"chosen_button_ = 0", {0xC7, 0x86, 0xD4, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00}, 10},   // mov [rsi+0D4h], 0
};
static const uint8_t kCloseCode[] = {0xC6, 0x41, 0x10, 0x01, 0xC3};   // Close: mov byte [rcx+10h], 1; ret
static bool has(const uint8_t* p, size_t n, const uint8_t* b, int bn) {
  for (size_t i = 0; i + bn <= n; i++)
    if (!memcmp(p + i, b, bn)) return true;
  return false;
}
// The code checks: null if every pattern is in the first n bytes of OnDraw and Close is the expected setter, else
// what is missing.
static const char* check_code(const uint8_t* ondraw, size_t n, const uint8_t* close) {
  for (const Pat& t : kPats)
    if (!has(ondraw, n, t.b, t.n)) return t.what;
  return memcmp(close, kCloseCode, sizeof kCloseCode) ? "Close" : nullptr;
}

// ---- the wrapper
using DrawFn = void(__fastcall*)(void* self, void* io);
using CloseFn = void(__fastcall*)(void* self);
using PadFn = uint16_t (*)();
static DrawFn g_draw;
static CloseFn g_close;
static Gate g_gate;
static int g_answers;
static void (*g_log)(const char* fmt, ...);

using XInputGetStateFn = DWORD(WINAPI*)(DWORD, void*);
static XInputGetStateFn g_xget;
static bool g_xtried;
static uint16_t pads() {   // (the UI thread only: no locking)
  if (!g_xtried) {
    g_xtried = true;
    const wchar_t* names[] = {L"xinput1_4.dll", L"xinput1_3.dll", L"xinput9_1_0.dll"};
    for (const wchar_t* n : names) {
      HMODULE x = GetModuleHandleW(n);
      if (!x) x = LoadLibraryW(n);
      if (x && (g_xget = (XInputGetStateFn)GetProcAddress(x, "XInputGetState"))) break;
    }
    if (!g_xget && g_log) g_log("features: pad-message-box off (no XInput: the pad can't answer message boxes)");
  }
  uint16_t b = 0;
  for (DWORD u = 0; g_xget && u < 4; u++) {
    struct {
      DWORD packet;
      WORD buttons;
      BYTE lt, rt;
      SHORT lx, ly, rx, ry;
    } s = {};
    if (padmap::reads(u) && g_xget(u, &s) == 0) b |= s.buttons;   // (HOD_PAD: only this copy's pad)
  }
  return b;
}
static PadFn g_pads = &pads;   // (tests put their own pads here)

static void __fastcall on_draw(void* self, void* io) {
  uint8_t* d = (uint8_t*)self;
  uint64_t begin, end;
  memcpy(&begin, d + kBegin, 8);
  memcpy(&end, d + kEnd, 8);
  uint32_t count = end >= begin && (end - begin) % kStr == 0 ? (uint32_t)((end - begin) / kStr) : 0;
  int pick = decide(g_gate, self, d[kOpened] == 0, g_pads(), count, d[kShown] != 0);
  if (pick >= 0 && !d[kClosePending]) {
    uint32_t c = (uint32_t)pick;
    memcpy(d + kChosen, &c, 4);   // (as a click on button `pick`)
    g_close(self);
    if (g_log && g_answers++ < 8) g_log("pad-message-box: answered button %d of %u with the pad", pick, count);
    return;   // (closing: the runtime deletes it after this call, as after a click)
  }
  g_draw(self, io);
}

// rt: rexruntime.dll. On: OnDraw's slot points at the wrapper. -> whether it is on (logs why not).
static bool install(HMODULE rt, void (*log)(const char*, ...)) {
  g_log = log;
  if (!rt) return log("features: pad-message-box off (rexruntime.dll is not loaded)"), false;
  void** vt = (void**)GetProcAddress(rt, "??_7MessageBoxDialog@xam@kernel@rex@@6B@");
  void* draw = (void*)GetProcAddress(rt, "?OnDraw@MessageBoxDialog@xam@kernel@rex@@UEAAXAEAUImGuiIO@@@Z");
  void* close = (void*)GetProcAddress(rt, "?Close@ImGuiDialog@ui@rex@@IEAAXXZ");
  if (!vt || !draw || !close)
    return log("features: pad-message-box off (this runtime has no ImGui message box exports)"), false;
  if (vt[kSlot] == (void*)&on_draw) return true;   // (already on)
  if (vt[kSlot] != draw) return log("features: pad-message-box off (the message box's draw slot is not its OnDraw)"), false;
  if (const char* miss = check_code((const uint8_t*)draw, 0x400, (const uint8_t*)close))
    return log("features: pad-message-box off (this runtime's message box differs: %s not found)", miss), false;
  g_draw = (DrawFn)draw;
  g_close = (CloseFn)close;
  DWORD old;
  if (!VirtualProtect(&vt[kSlot], sizeof(void*), PAGE_READWRITE, &old))
    return log("features: pad-message-box off (the vtable can't be written)"), false;
  InterlockedExchangePointer(&vt[kSlot], (void*)&on_draw);
  VirtualProtect(&vt[kSlot], sizeof(void*), old, &old);
  log("pad-message-box: on (A picks the first button, B the last)");
  return true;
}

}  // namespace padbox
