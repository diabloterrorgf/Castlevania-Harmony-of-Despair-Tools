// openhod: a guest's lobby on a level this PC hasn't got (src/hod/ports/room_level.cpp, the port of sub_82406C80): with none it
// shows this PC's chapter as the game does, with one the host's number and the level's name, and a name the game's font can't
// draw is left out.
#define _CRT_SECURE_NO_WARNINGS
#include "gen_harness.h"

#include <map>
#include <string>

#include "../ports/looks_label.h"
#include "../ports/room_level.h"

extern "C" REX_FUNC(sub_82406C80);
using gen_harness::GuestMem;

namespace {
constexpr u32 kPage = 0x70000000, kWidgets = 0x70008000, kList = 0x70002000, kNames = 0x70003000, kGm = 0x82933588;
constexpr u32 kStack = 0x7F000000, kStackSize = 0x10000, kSet = 0x90000000, kLines = 0x90000004, kScale = 0x90000008;
GuestMem* g_m = nullptr;
std::map<u32, std::string> g_shown;  // the text objects of the page -> what they were given
int g_fails = 0, g_asked = 0;
#define CHECK(c) \
  do { \
    if (!(c)) std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c), ++g_fails; \
  } while (0)
std::string Str(u8* base, u32 a) { return reinterpret_cast<const char*>(base + a); }
u32 Widget(u32 off) { return kWidgets + off * 0x100; }
void SetText(PPCContext& ctx, u8* base) { g_shown[ctx.r3.u32] = Str(base, ctx.r4.u32); }
void OneLine(PPCContext& ctx, u8*) { ctx.r3.u64 = 1; }
void Nothing(PPCContext&, u8*) {}
PPCFunc* Resolve(u32 a) { return a == kSet ? &SetText : a == kLines ? &OneLine : a == kScale ? &Nothing : nullptr; }
std::string Shown(u32 off) { return g_shown[Widget(off) + 0x80]; }
void Draw(u32 row) {
  g_shown.clear();
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x400);
  c.r3.u64 = kPage, c.r4.u64 = row;
  sub_82406C80(c, g_m->base());
}
}  // namespace

extern "C" REX_FUNC(__savegprlr_28) {}
extern "C" REX_FUNC(__restgprlr_28) {}
extern "C" REX_FUNC(sub_82223348) { ctx.r3.u64 = kGm; }
extern "C" REX_FUNC(sub_82592710) { ctx.r3.u64 = ctx.r3.u32 < 2 ? 7 + ctx.r3.u32 : 0; }
extern "C" REX_FUNC(sub_823DC188) { std::strcpy(reinterpret_cast<char*>(base + ctx.r3.u32), Str(base, ctx.r5.u32).c_str()); }
extern "C" REX_FUNC(sub_823DC200) { std::sprintf(reinterpret_cast<char*>(base + ctx.r3.u32), "%u", ctx.r5.u32); }
namespace hod::chars::looks::picker {
int GlyphWidth(PPCContext&, uint8_t*, uint32_t code) { return ++g_asked, code < 0x250 ? 10 : -1; }
}  // namespace hod::chars::looks::picker

int main() {
  GuestMem m;
  g_m = &m;
  gen_harness::g_resolve = &Resolve;
  m.Map(kPage, 0x10000), m.Map(kStack, kStackSize), m.Map(kGm, 0x2000), m.Map(0x820F0000, 0x110000), m.Map(0x828F0000, 0x30000);
  // the page's texts: +16 difficulty, +20 number, +24 name, each -> +16 -> the text object -> its functions
  for (u32 off : {16u, 20u, 24u}) {
    const u32 w = Widget(off);
    m.W32(kPage + off, w), m.W32(w + 16, w + 0x40), m.W32(w + 0x40, w + 0x80), m.W32(w + 0x80, w + 0xA0);
    m.W32(w, w + 0xA0), m.W32(w + 0xA0, kScale), m.W32(w + 0xA0 + 8, kSet), m.W32(w + 0xA0 + 36, kLines);
  }
  std::strcpy(reinterpret_cast<char*>(m.At(kNames)), "Beauty"), std::strcpy(reinterpret_cast<char*>(m.At(kNames + 0x40)), "Normal");
  // the stage list: two rows
  m.W32(0x8291D9C8, kList), m.W32(kList + 204, kList + 0x200), m.W32(kList + 208, kList + 0x208);
  m.W32(kList + 0x200, kList + 0x300), m.W32(kList + 0x204, kList + 0x300), m.W32(kList + 0x300 + 12, kNames);
  m.W32(0x821D0000 + 5468, kNames + 0x40), m.W32(0x821D0000 + 5472, kNames + 0x40);  // (lis -32227, +5468: the difficulties)

  namespace rl = hod::roomlevel;
  Draw(1);
  CHECK(Shown(20) == "8" && Shown(24) == "Beauty" && Shown(16) == "Normal" && g_asked == 0);
  rl::Set({40, "H\xC3\xB6hle 2"});
  Draw(1);
  CHECK(Shown(20) == "40" && Shown(24) == "H\xC3\xB6hle 2" && Shown(16) == "Normal" && g_asked == 6);
  Draw(1);
  CHECK(Shown(24) == "H\xC3\xB6hle 2" && g_asked == 6);  // (each frame: the font is asked once)
  rl::Set({41, "\xE6\xB4\x9E"});
  Draw(1);
  CHECK(Shown(20) == "41" && Shown(24).empty() && Shown(16) == "Normal");
  rl::Set({42, ""});
  Draw(0);
  CHECK(Shown(20) == "42" && Shown(24).empty());
  rl::Clear();
  Draw(0);
  CHECK(Shown(20) == "7" && Shown(24) == "Beauty");
  std::printf("%s: a level that isn't here, in the lobby (%d failures)\n", g_fails ? "FAIL" : "PASS", g_fails);
  return g_fails ? 1 : 0;
}
