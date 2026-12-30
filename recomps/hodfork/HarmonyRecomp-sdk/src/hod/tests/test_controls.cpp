// openhod: the fork's controller bindings, offline (src/hod/controls.h; src/hod/ports/controls_save.cpp).
//
// The model: defaults, SetBinding's refusals, the generation counter, Clear. The OHCB codec: a round trip, a newer
// build's actions kept and written back, malformed chunks (short, bad button, action 0) keep the defaults for what
// could not be read. Through the save's extension area (savefile.h) with fake guest ReadFile / WriteFile, as the
// ported load and write run it: a changed binding survives a write and a load; all defaults write no chunk (the file
// stays stock); a stock save and the game's reset put the defaults back; a malformed chunk does not refuse the save.
#include "gen_harness.h"

#include <cstring>
#include <vector>

#include "../controls.h"
#include "../ports/savefile.h"

using namespace hod;
namespace hc = hod::controls;
using hc::Action;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

u8* g_base = nullptr;

constexpr u32 kModel = 0x829345A0;
constexpr u32 kStack = 0x70100000;
constexpr u32 kHandle = 0x1234;

std::vector<u8> g_file;
size_t g_pos = 0;

void Put32(u32 a, u32 v) { *reinterpret_cast<u32*>(g_base + a) = __builtin_bswap32(v); }

}  // namespace

// ReadFile(handle, buffer, bytes, &read, 0)
extern "C" REX_FUNC(sub_82657128) {
  if (ctx.r3.u32 != kHandle) {
    ctx.r3.u64 = 0;
    return;
  }
  const size_t n = std::min<size_t>(ctx.r5.u32, g_file.size() - g_pos);
  std::memcpy(base + ctx.r4.u32, g_file.data() + g_pos, n);
  g_pos += n;
  Put32(ctx.r6.u32, u32(n));
  ctx.r3.u64 = 1;
}
// WriteFile(handle, buffer, bytes, &written, 0)
extern "C" REX_FUNC(sub_826573F0) {
  if (ctx.r3.u32 != kHandle) {
    ctx.r3.u64 = 0;
    return;
  }
  g_file.insert(g_file.end(), base + ctx.r4.u32, base + ctx.r4.u32 + ctx.r5.u32);
  Put32(ctx.r6.u32, ctx.r5.u32);
  ctx.r3.u64 = 1;
}

namespace {

std::vector<u8> Write(PPCContext& ctx) {
  const u32 n = savefile::PrepareWrite(g_base, kModel);
  g_file.assign(g_base + kModel, g_base + kModel + savefile::kStockSize);
  ctx.r1.u64 = kStack;
  if (n) CHECK(savefile::WriteArea(ctx, g_base, kHandle));
  CHECK(g_file.size() == savefile::kStockSize + n);
  return g_file;
}

void Load(PPCContext& ctx, const std::vector<u8>& f) {
  g_file = f;
  std::memcpy(g_base + kModel, f.data(), savefile::kStockSize);
  g_pos = savefile::kStockSize;
  ctx.r1.u64 = kStack;
  savefile::AfterStockRead(ctx, g_base, kHandle, kModel, true);
}

const savefile::Chunk* FindOhcb(const std::vector<u8>& f, savefile::Area* a) {
  if (f.size() <= savefile::kStockSize) return nullptr;
  std::string why;
  if (!savefile::Parse(f.data() + savefile::kStockSize, f.size() - savefile::kStockSize, a, &why)) return nullptr;
  for (const auto& c : a->chunks)
    if (c.tag == savefile::Tag("OHCB")) return &c;
  return nullptr;
}

void TestModel() {
  hc::Clear();
  CHECK(hc::Default(Action::kNextSkillSet) == hc::kButtonA);
  CHECK(hc::Binding(Action::kNextSkillSet) == 0);
  CHECK(hc::Binding(static_cast<Action>(0)) == hc::kUnbound);
  CHECK(hc::Binding(static_cast<Action>(2)) == hc::kUnbound);
  CHECK(hc::ButtonCode(0) == 13 && hc::ButtonCode(1) == 14 && hc::ButtonCode(4) == 7 && hc::ButtonCode(8) == 6);
  CHECK(hc::ButtonCode(9) == 0 && hc::ButtonCode(hc::kUnbound) == 0);

  const u32 g0 = hc::Generation();
  CHECK(hc::SetBinding(Action::kNextSkillSet, 0));  // already A: true, no change
  CHECK(hc::Generation() == g0);
  CHECK(hc::SetBinding(Action::kNextSkillSet, 5));  // RB
  CHECK(hc::Binding(Action::kNextSkillSet) == 5);
  CHECK(hc::Generation() != g0);
  const u32 g1 = hc::Generation();
  CHECK(!hc::SetBinding(Action::kNextSkillSet, 9));   // no such button
  CHECK(!hc::SetBinding(Action::kNextSkillSet, 3, 3));  // the skill button itself
  CHECK(!hc::SetBinding(static_cast<Action>(0), 2));
  CHECK(!hc::SetBinding(static_cast<Action>(7), 2));
  CHECK(hc::Binding(Action::kNextSkillSet) == 5 && hc::Generation() == g1);
  CHECK(hc::SetBinding(Action::kNextSkillSet, 3, 1));  // refuse names another button
  CHECK(hc::SetBinding(Action::kNextSkillSet, hc::kUnbound, hc::kUnbound));  // unbinding is never refused
  CHECK(hc::Binding(Action::kNextSkillSet) == hc::kUnbound);
  CHECK(hc::NeedsChunk());
  hc::ResetDefaults();
  CHECK(hc::Binding(Action::kNextSkillSet) == 0);
  CHECK(!hc::NeedsChunk());
}

void TestCodec() {
  hc::Clear();
  hc::SetBinding(Action::kNextSkillSet, 2);
  std::vector<u8> e = hc::Encode();
  CHECK(e.size() == 3 && e[0] == 1 && e[1] == 1 && e[2] == 2);
  hc::Clear();
  CHECK(hc::Decode(e.data(), e.size()));
  CHECK(hc::Binding(Action::kNextSkillSet) == 2);

  // a newer build's action 9 is kept and written back; its own entry order follows ours
  const u8 newer[] = {2, 9, 4, 1, 7};
  CHECK(hc::Decode(newer, sizeof newer));
  CHECK(hc::Binding(Action::kNextSkillSet) == 7);
  CHECK(hc::NeedsChunk());
  e = hc::Encode();
  CHECK(e.size() == 5 && e[0] == 2 && e[1] == 1 && e[2] == 7 && e[3] == 9 && e[4] == 4);
  hc::ResetDefaults();  // the page's reset keeps the newer build's entry
  CHECK(hc::NeedsChunk());
  hc::Clear();  // a load forgets it
  CHECK(!hc::NeedsChunk());

  // malformed: what could not be read stays at the default
  const u8 short1[] = {2, 1, 4};
  CHECK(!hc::Decode(short1, sizeof short1));
  CHECK(hc::Binding(Action::kNextSkillSet) == 4);
  const u8 short2[] = {2, 1};
  CHECK(!hc::Decode(short2, sizeof short2));
  CHECK(hc::Binding(Action::kNextSkillSet) == 0);
  const u8 bad_button[] = {1, 1, 9};
  CHECK(!hc::Decode(bad_button, sizeof bad_button));
  CHECK(hc::Binding(Action::kNextSkillSet) == 0);
  const u8 action0[] = {2, 0, 3, 1, 6};
  CHECK(!hc::Decode(action0, sizeof action0));
  CHECK(hc::Binding(Action::kNextSkillSet) == 6);
  CHECK(!hc::Decode(nullptr, 0));
  CHECK(hc::Binding(Action::kNextSkillSet) == 0);
  const u8 unbound[] = {1, 1, 0xFF};
  CHECK(hc::Decode(unbound, sizeof unbound));
  CHECK(hc::Binding(Action::kNextSkillSet) == hc::kUnbound);
}

void TestSave() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  savefile::ResetForTest();
  savefile::AfterReset(g_base, kModel);
  CHECK(hc::Binding(Action::kNextSkillSet) == 0);

  // all defaults: no chunk, a stock-size file
  std::vector<u8> f = Write(ctx);
  CHECK(f.size() == savefile::kStockSize);

  // a changed binding: the chunk, version 1, not required; a load gives it back
  hc::SetBinding(Action::kNextSkillSet, 4);
  f = Write(ctx);
  savefile::Area a;
  const savefile::Chunk* c = FindOhcb(f, &a);
  CHECK(c != nullptr);
  if (c) CHECK(c->version == hc::kChunkVersion && !(c->flags & savefile::kFlagRequired));
  hc::SetBinding(Action::kNextSkillSet, 1);
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(hc::Binding(Action::kNextSkillSet) == 4);

  // a stock save: the defaults
  hc::SetBinding(Action::kNextSkillSet, 4);
  Load(ctx, std::vector<u8>(savefile::kStockSize, 0));
  CHECK(hc::Binding(Action::kNextSkillSet) == 0);

  // the game's reset of the model: the defaults
  hc::SetBinding(Action::kNextSkillSet, 4);
  savefile::AfterReset(g_base, kModel);
  CHECK(hc::Binding(Action::kNextSkillSet) == 0);

  // a malformed chunk: the save loads, the binding stays at the default
  savefile::ResetForTest();
  savefile::Area bad;
  savefile::Chunk ch;
  ch.tag = savefile::Tag("OHCB");
  ch.version = hc::kChunkVersion;
  ch.data = {1, 1, 0x42};
  bad.chunks.push_back(ch);
  std::vector<u8> fb(savefile::kStockSize, 0);
  const std::vector<u8> area = savefile::Serialize(bad);
  fb.insert(fb.end(), area.begin(), area.end());
  hc::SetBinding(Action::kNextSkillSet, 4);
  Load(ctx, fb);
  CHECK(!savefile::Refused());
  CHECK(hc::Binding(Action::kNextSkillSet) == 0);
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_base = mem.base();
  mem.Map(0x82930000, 0x10000);
  mem.Map(0x70000000, 0x110000);
  TestModel();
  TestCodec();
  TestSave();
  if (g_fail) {
    std::printf("test_controls: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_controls: PASS\n");
  return 0;
}
