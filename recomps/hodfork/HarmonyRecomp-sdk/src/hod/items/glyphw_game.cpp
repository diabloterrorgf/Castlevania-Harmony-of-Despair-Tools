// OpenHoD: glyph or plain for a weapon in the running game (glyphw.h): the facts from the weapon's row, its art and
// this start's declarations. The ports in her own module's library (chars/shanoa/) ask through the executable's
// export; those of a template copy (chars/modules_ports_game.cpp) call As.
// HOD_PORT_TEST builds the file for src/hod/tests/test_glyphw.cpp.
#include "glyphw_game.h"
#include "../guestaddr.h"

#include <cstring>
#include <mutex>
#include <set>

#include <rex/ppc/recompiled_code.h>
#if defined(HOD_PORT_TEST)
#define REXLOG_INFO(...) ((void)0)
#else
#include <rex/logging/log_category.h>
#include <rex/ppc/hook.h>
#endif

#include "../ids/registry.h"
#include "glyphw.h"
#include "items.h"
#include "weapon_files.h"

REX_EXTERN(sub_8246D8E8);  // (the game's row lookup: r3 the base table, r4 the packages' tables, r5 index, r6 row size)

namespace hod::items::glyphw {
namespace {

constexpr uint32_t kWeaponType = 3;
constexpr uint32_t kWeaponTable = 0x8291D970;  // `lis r11,-32110; lwz r11,-9872(r11)` (sub_8246C700)
constexpr uint32_t kRowBytes = 150, kRowClass = 4, kRowShanoa = 0x64;

uint32_t L32(const uint8_t* base, uint32_t a) {
  uint32_t v;
  std::memcpy(&v, ::hod::GuestAt(base, a), 4);
  return __builtin_bswap32(v);
}

// Weapon `index`'s row, 0 when the game has none: the lookup sub_8246C700 makes, on a copy of the thread's context.
uint32_t RowOf(const PPCContext& ctx, uint8_t* base, uint32_t index) {
  const uint32_t t = L32(base, kWeaponTable);
  const uint32_t stock = t ? L32(base, t + 4) : 0;
  if (!stock) return 0;
  PPCContext c = ctx;
  c.r1.u64 = ctx.r1.u32 - 0x200u;
  c.r3.u64 = stock;
  c.r4.u64 = t + 12;
  c.r5.u64 = index;
  c.r6.u64 = kRowBytes;
  sub_8246D8E8(c, base);
  return c.r3.u32;
}

void LogOnce(uint32_t index, uint32_t id, const Facts& f, Class c) {
  static std::mutex mu;
  static std::set<uint32_t> said;
  {
    std::lock_guard<std::mutex> lock(mu);
    if (!said.insert(id).second) return;
  }
  REXLOG_INFO("openhod: Shanoa's weapons: weapon {} is {} ({})", index,
              c == Class::kGlyph ? "a glyph" : c == Class::kPlain ? "a plain weapon" : "left to her module",
              f.declared >= 0 ? "declared" : f.has_row ? "by its row" : "no row");
}

// The id of weapon `index`; false: no weapon.
bool WeaponId(const uint8_t* base, uint32_t index, uint32_t* id) {
  uint32_t types[17];
  for (uint32_t k = 0; k < 17; ++k) types[k] = L32(base, kTypeTable + 4 * k);
  return IdOf(types, kWeaponType, index, id);
}

// What the rule reads of weapon `index` (its id): its declaration, else its row and art.
Facts FactsOf(const PPCContext& ctx, uint8_t* base, uint32_t index, uint32_t id) {
  Facts f;
  f.official = false;
  f.declared = Declared(id);
  if (f.declared < 0) {
    if (const uint32_t row = RowOf(ctx, base, index)) {
      f.has_row = true;
      f.row_class = L32(base, row + kRowClass);
      f.has_files = weapon_files::HasFiles(base, index);
      const uint32_t art = weapon_files::ArtIndex(base, index);
      const uint32_t art_row = art == index ? row : RowOf(ctx, base, art);
      f.sprite = art_row ? L32(base, art_row + kRowShanoa) : kNoSprite;
    }
  }
  return f;
}

}  // namespace

uint32_t As(const PPCContext& ctx, uint8_t* base, uint32_t index, uint32_t plain) {
  uint32_t id = 0;
  if (!WeaponId(base, index, &id) || ids::IsOfficial(ids::Kind::Item, id)) return index;
  const Facts f = FactsOf(ctx, base, index, id);
  const Class c = ClassOf(f);
  LogOnce(index, id, f, c);
  return AsIndex(c, index, plain);
}

uint32_t PlainOf(const PPCContext& ctx, uint8_t* base, uint32_t own, uint32_t image) {
  uint32_t id = 0;
  if (own == image || !WeaponId(base, own, &id)) return own;
  // (an official glyph too: her module knows Lapiste by its index, which the compare with `own` would take first)
  return ClassOf(FactsOf(ctx, base, own, id)) == Class::kGlyph ? image : own;
}

}  // namespace hod::items::glyphw

// For the ports in her module's own library (chars/shanoa/shanoa_port.h), by name from the executable's exports.
#if defined(_WIN32)
#define GLYPHW_EXPORT __declspec(dllexport)
#else
#define GLYPHW_EXPORT __attribute__((visibility("default")))
#endif
extern "C" GLYPHW_EXPORT uint32_t openhod_shanoa_weapon_as(const PPCContext* ctx, uint8_t* base, uint32_t index) {
  return hod::items::glyphw::As(*ctx, base, index, hod::items::glyphw::kPlain);
}
