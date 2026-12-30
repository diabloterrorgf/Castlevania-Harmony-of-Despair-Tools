// Offline checks for padbox.h (pad-message-box). Build and run:
//   clang++ -std=c++20 -O1 tools/hodproxy/test_padbox.cpp -o work/behaviour_dev/out/test_padbox.exe
//   test_padbox.exe [rexruntime.dll]   (with the runtime: install() on its real code, mapped without running it)
#include "padbox.h"
#include <cstdarg>
#include <cstdio>
#include <string>

static int g_fail = 0, g_n = 0;
#define CHECK(c)                                                                \
  do {                                                                          \
    g_n++;                                                                      \
    if (!(c)) g_fail++, std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); \
  } while (0)

static std::string g_last;
static void logv(const char* fmt, ...) {
  char b[512];
  va_list a;
  va_start(a, fmt);
  vsnprintf(b, sizeof b, fmt, a);
  va_end(a);
  g_last = b;
  std::printf("  log: %s\n", b);
}

using padbox::kA;
using padbox::kB;

static void test_decide() {
  int x = 0, y = 0;
  padbox::Gate g;
  // A held from the menu when the box opens: nothing until it is let go and pressed again
  CHECK(padbox::decide(g, &x, true, kA, 2, false) == -1);
  CHECK(padbox::decide(g, &x, false, kA, 2, true) == -1);
  CHECK(padbox::decide(g, &x, false, kA, 2, true) == -1);
  CHECK(padbox::decide(g, &x, false, 0, 2, true) == -1);
  CHECK(padbox::decide(g, &x, false, kA, 2, true) == 0);
  // held on: once only
  CHECK(padbox::decide(g, &x, false, kA, 2, true) == -1);
  // B: the last button; of a one-button box, that one; of three, the third
  padbox::Gate h;
  CHECK(padbox::decide(h, &y, true, 0, 2, false) == -1);
  CHECK(padbox::decide(h, &y, false, kB, 2, true) == 1);
  padbox::Gate h1;
  CHECK(padbox::decide(h1, &y, true, 0, 1, true) == -1);
  CHECK(padbox::decide(h1, &y, false, kB, 1, true) == 0);
  padbox::Gate h3;
  CHECK(padbox::decide(h3, &y, true, 0, 3, true) == -1);
  CHECK(padbox::decide(h3, &y, false, kB, 3, true) == 2);
  CHECK(padbox::decide(h3, &y, false, 0, 3, true) == -1);
  CHECK(padbox::decide(h3, &y, false, kA, 3, true) == 0);
  // a press before the box is on screen is not kept for later
  padbox::Gate s;
  CHECK(padbox::decide(s, &y, true, 0, 2, false) == -1);
  CHECK(padbox::decide(s, &y, false, kA, 2, false) == -1);
  CHECK(padbox::decide(s, &y, false, kA, 2, true) == -1);
  // other buttons, no buttons, too many: nothing
  padbox::Gate o;
  CHECK(padbox::decide(o, &y, true, 0, 2, true) == -1);
  CHECK(padbox::decide(o, &y, false, 0x0010 | 0x4000, 2, true) == -1);
  padbox::Gate z;
  CHECK(padbox::decide(z, &y, true, 0, 0, true) == -1);
  CHECK(padbox::decide(z, &y, false, kA, 0, true) == -1);
  padbox::Gate m;
  CHECK(padbox::decide(m, &y, true, 0, 4, true) == -1);
  CHECK(padbox::decide(m, &y, false, kA, 4, true) == -1);
  // A and B in one poll: A wins
  padbox::Gate ab;
  CHECK(padbox::decide(ab, &y, true, 0, 2, true) == -1);
  CHECK(padbox::decide(ab, &y, false, kA | kB, 2, true) == 0);
  // a new box at a freed one's address (fresh): A still held from the last answer or the menu is masked again
  padbox::Gate r;
  CHECK(padbox::decide(r, &x, true, 0, 2, true) == -1);
  CHECK(padbox::decide(r, &x, false, kB, 2, true) == 1);
  CHECK(padbox::decide(r, &x, true, kA, 2, false) == -1);   // (same address, fresh, A held from the menu)
  CHECK(padbox::decide(r, &x, false, kA, 2, true) == -1);
  // a different box: masked as well
  CHECK(padbox::decide(r, &y, false, kA | kB, 2, true) == -1);
  // a_picks false (the hodfork build): A is left to the runtime's navigation, B still picks the last button
  padbox::Gate fa;
  CHECK(padbox::decide(fa, &x, true, 0, 2, true, false) == -1);
  CHECK(padbox::decide(fa, &x, false, kA, 2, true, false) == -1);
  CHECK(padbox::decide(fa, &x, false, 0, 2, true, false) == -1);
  CHECK(padbox::decide(fa, &x, false, kB, 2, true, false) == 1);
  padbox::Gate fb;   // (A and B in one poll: B answers, A stays the runtime's)
  CHECK(padbox::decide(fb, &x, true, 0, 3, true, false) == -1);
  CHECK(padbox::decide(fb, &x, false, kA | kB, 3, true, false) == 2);
  padbox::Gate fc;   // (B held from before the box: masked until let go)
  CHECK(padbox::decide(fc, &x, true, kB, 2, false, false) == -1);
  CHECK(padbox::decide(fc, &x, false, kB, 2, true, false) == -1);
  CHECK(padbox::decide(fc, &x, false, 0, 2, true, false) == -1);
  CHECK(padbox::decide(fc, &x, false, kB, 2, true, false) == 1);
}

static void test_check_code() {
  uint8_t code[64] = {};
  const uint8_t close[] = {0xC6, 0x41, 0x10, 0x01, 0xC3};
  CHECK(padbox::check_code(code, sizeof code, close) != nullptr);
  size_t at = 0;
  for (const auto& p : padbox::kPats) memcpy(code + at, p.b, p.n), at += p.n + 1;
  CHECK(padbox::check_code(code, sizeof code, close) == nullptr);
  const uint8_t bad[] = {0xC6, 0x41, 0x18, 0x01, 0xC3};
  CHECK(padbox::check_code(code, sizeof code, bad) && !strcmp(padbox::check_code(code, sizeof code, bad), "Close"));
  code[3] = 0x02;   // (has_opened_'s store changed)
  CHECK(padbox::check_code(code, sizeof code, close) != nullptr);
}

static uint16_t g_pad_now;
static uint16_t fake_pads() { return g_pad_now; }
static int g_drawn;
static void __fastcall fake_draw(void*, void*) { g_drawn++; }
static int g_navshown;   // (fake ImGui::SetNavCursorVisible(true) calls)
static void fake_navvis(bool v) { g_navshown += v ? 1 : 0; }

struct alignas(8) Box {
  uint8_t b[0xD8];
};
static void set_buttons(Box& d, uint32_t n) {
  static char strings[3][32];
  uint64_t begin = (uint64_t)(uintptr_t)strings, end = begin + 32ull * n;
  memcpy(d.b + padbox::kBegin, &begin, 8);
  memcpy(d.b + padbox::kEnd, &end, 8);
}
static uint32_t chosen(const Box& d) {
  uint32_t c;
  memcpy(&c, d.b + padbox::kChosen, 4);
  return c;
}

static void test_runtime(const char* path) {
  wchar_t w[MAX_PATH];
  MultiByteToWideChar(CP_UTF8, 0, path, -1, w, MAX_PATH);
  HMODULE rt = LoadLibraryExW(w, nullptr, DONT_RESOLVE_DLL_REFERENCES);
  CHECK(rt != nullptr);
  if (!rt) return;
  CHECK(padbox::install(rt, &logv));
  CHECK(g_last.find(": on") != std::string::npos);
  void** vt = (void**)GetProcAddress(rt, "??_7MessageBoxDialog@xam@kernel@rex@@6B@");
  CHECK(vt && vt[padbox::kSlot] == (void*)&padbox::on_draw);
  CHECK(padbox::install(rt, &logv));   // (twice: stays on, no second wrap)
  CHECK(padbox::g_draw != (padbox::DrawFn)&padbox::on_draw);
  // the wrapper on a fake dialog; the runtime's real Close sets has_close_pending_
  padbox::g_draw = &fake_draw;
  padbox::g_pads = &fake_pads;
  using DrawFn = void(__fastcall*)(void*, void*);
  DrawFn slot = (DrawFn)vt[padbox::kSlot];
  Box d = {};
  set_buttons(d, 2);
  g_pad_now = kA;   // (held from the menu)
  slot(&d, nullptr);   // (first draw: not opened yet)
  d.b[padbox::kOpened] = d.b[padbox::kShown] = 1;
  slot(&d, nullptr);
  CHECK(g_drawn == 2 && !d.b[padbox::kClosePending]);
  g_pad_now = 0;
  slot(&d, nullptr);
  g_pad_now = kB;
  slot(&d, nullptr);
  CHECK(g_drawn == 3 && d.b[padbox::kClosePending] == 1 && chosen(d) == 1);
  // a new box at the same address, B still held, then A
  Box e = d;
  memset(e.b, 0, sizeof e.b);
  set_buttons(e, 2);
  uint32_t seven = 7;
  memcpy(e.b + padbox::kChosen, &seven, 4);
  g_drawn = 0;
  slot(&e, nullptr);
  e.b[padbox::kOpened] = e.b[padbox::kShown] = 1;
  g_pad_now = kB;
  slot(&e, nullptr);
  CHECK(g_drawn == 2 && !e.b[padbox::kClosePending] && chosen(e) == 7);
  g_pad_now = kB | kA;
  slot(&e, nullptr);
  CHECK(g_drawn == 2 && e.b[padbox::kClosePending] == 1 && chosen(e) == 0);
  // already closing (a click this frame): left alone
  Box f = {};
  set_buttons(f, 2);
  g_pad_now = 0;
  slot(&f, nullptr);
  f.b[padbox::kOpened] = f.b[padbox::kShown] = 1;
  f.b[padbox::kClosePending] = 1;
  memcpy(f.b + padbox::kChosen, &seven, 4);
  g_pad_now = kA;
  slot(&f, nullptr);
  CHECK(chosen(f) == 7);
  // B only (the hodfork build's install): A is drawn (the runtime's navigation presses it), B answers the last
  CHECK(padbox::install(rt, &logv, false));
  CHECK(!padbox::g_a_picks);   // (already on: no second line, only the mode changes)
  CHECK(vt[padbox::kSlot] == (void*)&padbox::on_draw && padbox::g_draw == &fake_draw);
  // the nav cursor (change 16's A presses the focused button only while it shows): the runtime's export is found,
  // then a fake stands in (the mapped runtime has no ImGui context)
  CHECK(padbox::g_navvis != nullptr);
  padbox::g_navvis = &fake_navvis;
  Box k = {};
  set_buttons(k, 2);
  g_pad_now = 0;
  g_drawn = 0;
  slot(&k, nullptr);
  CHECK(g_navshown == 0);   // (not on screen yet: left alone)
  k.b[padbox::kOpened] = k.b[padbox::kShown] = 1;
  g_pad_now = kA;
  slot(&k, nullptr);
  CHECK(g_drawn == 2 && !k.b[padbox::kClosePending] && g_navshown == 1);
  g_pad_now = 0;
  slot(&k, nullptr);
  CHECK(g_navshown == 2);   // (each frame on screen)
  g_pad_now = kB;
  slot(&k, nullptr);
  CHECK(g_drawn == 3 && k.b[padbox::kClosePending] == 1 && chosen(k) == 1 && g_navshown == 2);
  // closing after a click this frame: not drawn by us with the cursor forced
  Box c = {};
  set_buttons(c, 2);
  g_pad_now = 0;
  slot(&c, nullptr);
  c.b[padbox::kOpened] = c.b[padbox::kShown] = 1;
  c.b[padbox::kClosePending] = 1;
  int before = g_navshown;
  slot(&c, nullptr);
  CHECK(g_navshown == before);
  CHECK(padbox::install(rt, &logv) && padbox::g_a_picks);   // (back to the proxy's A and B for the checks below)
  before = g_navshown;
  Box pa = {};
  set_buttons(pa, 2);
  g_pad_now = 0;
  slot(&pa, nullptr);
  pa.b[padbox::kOpened] = pa.b[padbox::kShown] = 1;
  slot(&pa, nullptr);
  CHECK(g_navshown == before);   // (the proxy's mode never touches the nav cursor)
  // broken button list (end before begin): drawn, not answered
  Box q = {};
  uint64_t b0 = 0x1000, e0 = 0x800;
  memcpy(q.b + padbox::kBegin, &b0, 8);
  memcpy(q.b + padbox::kEnd, &e0, 8);
  g_pad_now = 0;
  g_drawn = 0;
  slot(&q, nullptr);
  q.b[padbox::kOpened] = q.b[padbox::kShown] = 1;
  g_pad_now = kA;
  slot(&q, nullptr);
  CHECK(g_drawn == 2 && !q.b[padbox::kClosePending]);
}

int main(int argc, char** argv) {
  test_decide();
  test_check_code();
  if (argc > 1) test_runtime(argv[1]);
  // a module without the exports: off with a line
  CHECK(!padbox::install(GetModuleHandleW(L"kernel32.dll"), &logv));
  CHECK(g_last.find("off") != std::string::npos);
  CHECK(!padbox::install(nullptr, &logv));
  std::printf("test_padbox: %d checks, %d failed%s\n", g_n, g_fail, argc > 1 ? "" : " (no runtime given)");
  return g_fail ? 1 : 0;
}
