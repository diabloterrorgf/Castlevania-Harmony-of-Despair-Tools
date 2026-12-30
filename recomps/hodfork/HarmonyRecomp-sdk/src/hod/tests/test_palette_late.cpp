// openhod: a custom palette's colors that come while the stage runs (src/hod/ports/palette_late_game.h): which texture is written,
// when and with what, against fakes of the game's functions and a small guest memory.
#include "gen_harness.h"

#include <map>
#include <string>
#include <utility>
#include <vector>

#include "../bus.h"
#include "../chars/looks.h"
#include "../chars/looks_stage.h"
#include "../chars/palette_game.h"
#include "../ports/palette_late_game.h"

namespace lk = hod::chars::looks;
namespace pal = hod::chars::palette;
using gen_harness::GuestMem;
using gen_harness::NewContext;

#define CHECK(c) EXPECT(c, "%s", #c)

namespace {

constexpr u32 kTable = 0x70000000, kList = 0x70000100, kChain = 0x70001000, kHeap = 0x71000000, kStack = 0x7F000000;
constexpr u32 kHandle = 0x00050001;
GuestMem* g_m = nullptr;
pal::Set g_set;
std::vector<lk::Late> g_lates;
std::vector<uint32_t> g_colored;
int g_allocated = 0;
bool g_no_heap = false;
struct Write {
  u32 texture;
  std::vector<uint8_t> texels;
};
std::vector<Write> g_writes;

pal::Uuid U(int n) {
  pal::Uuid u;
  u.b[15] = uint8_t(n), u.b[6] = 0x40, u.b[8] = 0x80;
  return u;
}
const std::string kStem = "v0123456789";

// player -> sprite -> resource -> holder -> record -> material, for a slot
u32 At(u32 slot, u32 part) { return kChain + slot * 0x1000 + part * 0x100; }
void Name(u32 slot, const char* s) { std::memcpy(g_m->base() + At(slot, 4) + 8, s, std::strlen(s) + 1); }
void Player(u32 slot, const char* name, u32 texture) {
  g_m->W32(kList + 4 * slot, kHandle + slot);
  g_m->W32(At(slot, 0) + 48, At(slot, 1));
  g_m->W32(At(slot, 1), 0);
  g_m->W32(At(slot, 1) + 12, At(slot, 2));
  g_m->W32(At(slot, 2) + 36, At(slot, 3));
  g_m->W32(At(slot, 3) + 8, At(slot, 4));
  g_m->W32(At(slot, 4) + 40, At(slot, 5));
  g_m->W32(At(slot, 5) + 4, texture);
  g_m->W32(At(slot, 5) + 8, 4096u << 16 | 1);
  Name(slot, name);
}
std::vector<uint8_t> TexelsFor(uint32_t slot, uint8_t base, const pal::Colors& c) {
  std::vector<uint8_t> t(4096 * 4, uint8_t(slot * 16 + base));
  size_t i = 0;
  for (const auto& [at, rgb] : c) t[i++] = at.second, t[i++] = rgb.r, t[i++] = rgb.g, t[i++] = rgb.b;
  return t;
}
void Step() {
  PPCContext c = NewContext(kStack + 0xF000);
  const PPCContext before = c;
  g_writes.clear();
  pal::late::Step(c, g_m->base());
  CHECK(std::memcmp(&before, &c, sizeof c) == 0 && g_allocated == 0);
}
void Arrive(const pal::Shared& s) {
  const auto wire = pal::WriteWire(s);
  static uint64_t now = 1000;
  CHECK(g_set.received.Put(7, wire.data(), wire.size(), now += 5000) == pal::Received::Take::Kept);
}

}  // namespace

extern "C" REX_FUNC(sub_8245CD58) {
  const u32 slot = ctx.r3.u32 - kHandle;
  ctx.r3.u64 = slot < 6 ? At(slot, 0) : 0;
}
extern "C" REX_FUNC(sub_825FC4B0) {
  CHECK(ctx.r3.u32 == 0x1234 && ctx.r4.u32 == 16400 && ctx.r5.u32 == 0);
  if (g_no_heap) { ctx.r3.u64 = 0; return; }
  ++g_allocated, ctx.r3.u64 = kHeap;
}
extern "C" REX_FUNC(sub_825FC588) {
  CHECK(ctx.r3.u32 == kHeap);
  --g_allocated;
}
extern "C" REX_FUNC(sub_826163F0) {
  const u32 d = ctx.r6.u32;
  CHECK(ctx.r4.u32 == 1 && ctx.r5.u32 == 1 && g_m->R32(d) == 16384 && g_m->R32(d + 4) == 16384 && g_m->R32(d + 8) == d + 16);
  const uint8_t* t = base + g_m->R32(d + 8);
  g_writes.push_back({ctx.r3.u32, std::vector<uint8_t>(t, t + 16384)});
  ctx.r3.u64 = 99;
}

namespace hod::chars::looks {
bool AnyLate() { return !g_lates.empty(); }
std::vector<Late> Lates() { return g_lates; }
void LateColored(const Late& l) { g_colored.push_back(l.slot); }
}  // namespace hod::chars::looks
namespace hod::chars::palette {
void Read(const std::function<void(const Set&)>& f) { f(g_set); }
std::string LateStem(uint32_t slot, const Uuid&, uint8_t) { return slot == 5 ? "" : slot ? "v012345678" + std::to_string(slot) : kStem; }
std::vector<uint8_t> LateTexels(uint32_t slot, const Uuid&, uint8_t base, const Colors& c) { return TexelsFor(slot, base, c); }
}  // namespace hod::chars::palette

int main() {
  GuestMem m;
  g_m = &m;
  m.Map(0, 0x1000);
  m.Map(0x8291D000, 0x1000), m.Map(0x828F5000, 0x1000);
  m.Map(kTable, 0x10000), m.Map(kHeap, 0x10000), m.Map(kStack, 0x10000);
  m.W32(0x828F577C, 0x1234);
  pal::Shared s;
  s.character = U(3), s.base = 5;
  s.colors[{uint8_t(0), uint8_t(2)}] = {10, 20, 30};
  s.content = pal::ContentUuid(s.character, s.base, s.colors);
  const lk::Late one{0, s.content, U(3), 5, 1};

  Step();
  CHECK(g_writes.empty());
  g_lates = {one};
  Step();  // no table
  CHECK(g_writes.empty());
  m.W32(0x8291D968, kTable);
  Step();  // no list
  m.W32(kTable + 20, kList);
  Step();  // no player
  CHECK(g_writes.empty());

  // the sprite loads: first the character's own colors, once
  Player(0, "V0123456789.COL", 0x801);
  m.W32(At(0, 1), 0x01000000);
  Step();
  CHECK(g_writes.empty());  // (not loaded yet)
  m.W32(At(0, 1), 0);
  Step();
  CHECK(g_writes.size() == 1 && g_writes[0].texture == 0x801 && g_writes[0].texels == TexelsFor(0, 5, {}) && g_colored.empty());
  Step();
  CHECK(g_writes.empty());
  // colors of another character or base don't count
  pal::Shared wrong = s;
  wrong.character = U(4);
  Arrive(wrong);
  Step();
  CHECK(g_writes.empty());
  // they come: written once, and the slot wears the look
  Arrive(s);
  Step();
  CHECK(g_writes.size() == 1 && g_writes[0].texels == TexelsFor(0, 5, s.colors) && g_colored == std::vector<uint32_t>{0});
  Step();
  CHECK(g_writes.empty());
  // the game loaded the palette anew; the sender is gone by then
  g_set.received.Clear();
  m.W32(At(0, 5) + 4, 0x802);
  Step();
  CHECK(g_writes.size() == 1 && g_writes[0].texture == 0x802 && g_writes[0].texels == TexelsFor(0, 5, s.colors));

  // any other palette is never written: the shared body's, a longer name, a picture of another width, broken links
  m.W32(At(0, 5) + 4, 0x803);
  for (const char* n : {"c_soma.col", "v01234567890.col", "v012345678", ""}) {
    Name(0, n);
    Step();
    CHECK(g_writes.empty());
  }
  Name(0, "v0123456789");
  m.W32(At(0, 5) + 8, 2048u << 16);
  Step();
  CHECK(g_writes.empty());
  m.W32(At(0, 5) + 8, 4096u << 16);
  for (const auto& [part, at] : {std::pair{0u, 48u}, {1u, 12u}, {2u, 36u}, {3u, 8u}, {4u, 40u}, {5u, 4u}}) {
    const u32 was = m.R32(At(0, part) + at);
    m.W32(At(0, part) + at, 0);
    Step();
    CHECK(g_writes.empty());
    m.W32(At(0, part) + at, was);
  }
  g_no_heap = true;
  Step();
  CHECK(g_writes.empty());
  g_no_heap = false;
  Step();  // (tried again)
  CHECK(g_writes.size() == 1 && g_writes[0].texture == 0x803);

  // the next stage, the same slot: the texture the game kept is written anew, without the last stage's colors
  g_lates[0].number = 2;
  Step();
  CHECK(g_writes.size() == 1 && g_writes[0].texels == TexelsFor(0, 5, {}));
  // another base than the lobby said: the character's own colors stay
  Arrive(s);
  g_lates[0].number = 3, g_lates[0].base = 4;
  Step();
  CHECK(g_writes.size() == 1 && g_writes[0].texels == TexelsFor(0, 4, {}));
  // two players at once, one of them with no files, a slot the list hasn't got
  Player(1, "v0123456781.col", 0x901), Player(5, "x", 0x905);
  g_lates = {{0, s.content, U(3), 5, 4}, {1, s.content, U(3), 5, 5}, {5, s.content, U(3), 5, 6}, {9, s.content, U(3), 5, 7}};
  Step();
  CHECK(g_writes.size() == 2 && g_writes[0].texture == 0x803 && g_writes[1].texture == 0x901 && g_writes[1].texels == TexelsFor(1, 5, s.colors));

  pal::late::Arm(), pal::late::Arm();
  CHECK(hod::bus::Armed(hod::HookId::StageUpdate));
  std::printf("test_palette_late: %s\n", g_fail ? "FAILED" : "PASS");
  return g_fail ? 1 : 0;
}
