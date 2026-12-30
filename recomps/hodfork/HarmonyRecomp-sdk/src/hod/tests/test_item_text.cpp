// openhod: the text ids of an item's name (sub_823C8D50) and description (sub_823C90C0) for every package number
// (B-fork-item-text-package-64-99; ports/textbank.h). The ports (src/hod/items/items_walks.cpp, copied by extract_ports.py at
// every run) against the game's originals (gen/item_text.inc) on the same fake memory, for an item of every kind. Packages
// 0-63: the original's id. Packages 64-255: the same id in the package's own bank, where the original names bank n - 64.
#include "gen_harness.h"

#include "../items/items.h"
#include "../items/walk_exit.h"
#include "../ports/textbank.h"

namespace tb = hod::textbank;
using gen_harness::GuestMem;
using gen_harness::NewContext;

namespace {
constexpr u32 kTypes[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
constexpr u32 kManager = 0x40200000, kFile = 0x40200100, kData = 0x40210000, kRow = 0x40240000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
u32 g_package = 0;
bool g_row = true;  // (false: no table has the item)
}  // namespace

extern "C" {
REX_FUNC(__savegprlr_29) {
  REX_STACK_STORE_U64(ctx.r1.u32 - 32, ctx.r29.u64);
  REX_STACK_STORE_U64(ctx.r1.u32 - 24, ctx.r30.u64);
  REX_STACK_STORE_U64(ctx.r1.u32 - 16, ctx.r31.u64);
}
REX_FUNC(__restgprlr_29) {
  ctx.r29.u64 = REX_STACK_LOAD_U64(ctx.r1.u32 - 32);
  ctx.r30.u64 = REX_STACK_LOAD_U64(ctx.r1.u32 - 24);
  ctx.r31.u64 = REX_STACK_LOAD_U64(ctx.r1.u32 - 16);
}
REX_FUNC(__savegprlr_28) {
  REX_STACK_STORE_U64(ctx.r1.u32 - 40, ctx.r28.u64);
  __savegprlr_29(ctx, base);
}
REX_FUNC(__restgprlr_28) {
  ctx.r28.u64 = REX_STACK_LOAD_U64(ctx.r1.u32 - 40);
  __restgprlr_29(ctx, base);
}
REX_FUNC(sub_823C8BE8) { (void)base; ctx.r3.u64 = 3; }                    // the index in the kind
REX_FUNC(sub_823C8C40) { (void)base; ctx.r3.s64 = g_row ? static_cast<int64_t>(g_package) : -1; }  // the package of the row
REX_FUNC(sub_8246D8E8) { (void)base; ctx.r3.u64 = kRow; }                 // the row, by kind
REX_FUNC(sub_8246E3B0) { (void)base; ctx.r3.u64 = kRow; }
REX_FUNC(sub_8246EDE0) { (void)base; ctx.r3.u64 = kRow; }
REX_FUNC(sub_8246E328) { (void)base; ctx.r3.u64 = kRow; }
REX_FUNC(sub_8246E8E8) { (void)base; ctx.r3.u64 = kRow; }
}

#include "gen/item_text.inc"
#include "item_text_ports.inc"

namespace {

u32 Ask(GuestMem& m, PPCFunc* fn, u32 id) {
  PPCContext ctx = NewContext(kStack + kStackSize - 0x1000);
  ctx.r3.u64 = id;
  fn(ctx, m.base());
  return ctx.r3.u32;
}

}  // namespace

int main() {
  GuestMem m;
  m.Map(0x821D0000, 0x10000);
  m.Map(0x8291D000, 0x1000);
  m.Map(kManager, 0x1000);
  m.Map(kData, 0x1000);
  m.Map(kRow, 0x1000);
  m.Map(kStack, kStackSize);
  for (u32 k = 0; k < 17; ++k) m.W32(hod::items::kTypeTable + 4 * k, kTypes[k]);
  for (u32 at = 0x8291D96C; at < 0x8291D9A8; at += 4) m.W32(at, kManager);  // (every kind's table manager)
  m.W32(kManager + 4, kFile);
  m.W32(kFile + 16, kData);
  for (u32 k = 0; k < 256; ++k) m.W8(kRow + k, 1), m.W8(kData + k, 1);  // (every text word of a row: index 0x0101)
  m.W32(kData + 8, 100);

  int fail = 0, named = 0, own = 0;
  const auto check = [&](bool ok, const char* what, u32 id, u32 package, u32 was, u32 is) {
    if (ok || ++fail > 10) return;
    std::printf("FAIL %s: item %u, package %u: original 0x%08X, port 0x%08X\n", what, id, package, was, is);
  };
  struct { PPCFunc *was, *is; const char* what; } const fns[] = {
      {&gen_sub_823C8D50, &port_openhod_items_sub_823C8D50, "name"},
      {&gen_sub_823C90C0, &port_openhod_items_sub_823C90C0, "description"}};
  for (const auto& f : fns)
    for (u32 t = 0; t < 16; ++t)
      for (u32 p = 0; p < 256; ++p) {
        g_package = p;
        g_row = true;
        const u32 was = Ask(m, f.was, kTypes[t]), is = Ask(m, f.is, kTypes[t]);
        if (was == 0xFFFFFFFF) {  // (a kind with no text)
          check(is == was, f.what, kTypes[t], p, was, is);
          continue;
        }
        ++named;
        check((was & 0xFFFF) == 0x0101, "the row's index", kTypes[t], p, was, is);
        check((was & 0x003FFFFF) == (is & 0x003FFFFF), "the category and index", kTypes[t], p, was, is);
        if (p < 64) check(is == was, f.what, kTypes[t], p, was, is);
        check(tb::BankOfWord(is >> 22) == p && tb::GroupOfWord(is >> 22) == 0, "the package's own bank", kTypes[t], p, was, is);
        if (p >= 64) {
          own += is != was;
          check(tb::BankOfWord(was >> 22) == (p & 63), "the original's bank is n - 64", kTypes[t], p, was, is);
        }
        g_row = false;
        check(Ask(m, f.is, kTypes[t]) == 0xFFFFFFFF, "no such row: no text", kTypes[t], p, was, is);
      }
  // the weapon of kit C-MP1 (package 99, the first string): its name is category 0, its description category 1
  g_row = true;
  g_package = 99;
  for (u32 k = 0; k < 256; ++k) m.W8(kRow + k, 0);
  check(Ask(m, fns[0].is, kTypes[3]) == 0x8D000000, "package 99's weapon name", kTypes[3], 99, 0, Ask(m, fns[0].is, kTypes[3]));
  check(Ask(m, fns[1].is, kTypes[3]) == 0x8D010000, "package 99's weapon description", kTypes[3], 99, 0, Ask(m, fns[1].is, kTypes[3]));
  g_package = 64;
  check(Ask(m, fns[0].is, kTypes[3]) == 0x01000000, "package 64's weapon name", kTypes[3], 64, 0, Ask(m, fns[0].is, kTypes[3]));
  if (named < 2 * 10 * 256 || own != named / 256 * 192) {
    std::printf("FAIL only %d ids named, %d of them past package 63 changed\n", named, own);
    ++fail;
  }
  if (fail) {
    std::printf("test_item_text: %d FAILED\n", fail);
    return 1;
  }
  std::printf("test_item_text: all passed (%d kinds' names and descriptions, packages 0-255)\n", named / 256);
  return 0;
}
