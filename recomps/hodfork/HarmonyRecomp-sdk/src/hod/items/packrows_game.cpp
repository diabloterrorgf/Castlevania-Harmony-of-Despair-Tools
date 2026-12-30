// OpenHoD: the packages' dark magic, spirits and beasts in the running game (packrows.h): the three getters answer from
// the packages too, and the loader loads, checks and drops the packages' tables of these kinds as it does the others'.
// HOD_PORT_TEST builds the file for src/hod/tests/test_packrows.cpp.
#include "../ports/port_common.h"
#include "packrows.h"

REX_EXTERN(__imp__sub_823C85A0);
REX_EXTERN(__imp__sub_823C8AD0);
REX_EXTERN(__imp__sub_823C7FC8);
REX_EXTERN(sub_8246D160);
REX_EXTERN(sub_8246D3D0);
REX_EXTERN(sub_8246D530);

namespace packrows = hod::items::packrows;
using hod::port::L32;

// The row of the index r3, or 0.
PORT_FUNC(sub_8246E3B0) { ctx.r3.u64 = packrows::Row(base, packrows::kDarkMagic, ctx.r3.u32); }
PORT_FUNC(sub_8246EDE0) { ctx.r3.u64 = packrows::Row(base, packrows::kSpirit, ctx.r3.u32); }
PORT_FUNC(sub_8246E328) { ctx.r3.u64 = packrows::Row(base, packrows::kBeast, ctx.r3.u32); }

namespace {

struct Kind {
  uint32_t manager;
  const char* set;  // the table's name in a package: data\item\<set>_dlcNN.dat
  bool load;        // the game doesn't load it itself
};
constexpr Kind kKinds[] = {{packrows::kDarkMagic, "darkmagicset", true},
                           {packrows::kBeast, "beast4set", true},
                           {packrows::kSpirit, "spiritset", false}};
constexpr uint32_t kTableVersion = 1;  // of these three kinds' tables, as the game asks for of spiritset
constexpr uint32_t kFrame = 0xA0, kNameAt = 0x70;  // the port's stack frame: the callees' area, then the set's name

// The base table's data starts with the kind's four letters; they stay in guest memory as long as the manager's tables do.
// (The exe has no "DKMG" of its own.)
uint32_t MagicAt(uint8_t* base, uint32_t manager) {
  const uint32_t file = L32(base, manager + 4);
  return file ? L32(base, file + 16) : 0;
}

// sub_8246D160(list, name, magic, version, path, package): opens <path>:\data\item\<name>_dlcNN.dat and adds it to the list.
void Load(PPCContext& ctx, uint8_t* base, uint32_t manager, const char* set, uint32_t path, uint32_t package) {
  const uint32_t magic = MagicAt(base, manager);
  if (!magic) return;
  const uint32_t sp = ctx.r1.u32;
  hod::port::S32(base, sp - kFrame, sp);
  ctx.r1.u64 = sp - kFrame;
  uint32_t at = ctx.r1.u32 + kNameAt;
  ctx.r4.u64 = at;
  for (const char* c = set;; ++c) {
    hod::port::S8(base, at++, static_cast<uint8_t>(*c));
    if (!*c) break;
  }
  ctx.r3.u64 = manager + 12;
  ctx.r5.u64 = magic;
  ctx.r6.u64 = kTableVersion;
  ctx.r7.u64 = path;
  ctx.r8.u64 = package;
  sub_8246D160(ctx, base);
  ctx.r1.u64 = sp;
}

// Drops the packages' tables of the kinds the game never loads (it drops the spirits' itself, sub_8246EE38).
void Drop(PPCContext& ctx, uint8_t* base) {
  for (const Kind& k : kKinds)
    if (const uint32_t manager = k.load ? L32(base, k.manager) : 0) {
      ctx.r3.u64 = manager + 12;
      sub_8246D3D0(ctx, base);
    }
}

}  // namespace

// A package's item tables (r3 its path, r4 its number).
PORT_FUNC(sub_823C85A0) {
  const uint32_t path = ctx.r3.u32, package = ctx.r4.u32;
  __imp__sub_823C85A0(ctx, base);
  for (const Kind& k : kKinds) {
    const uint32_t manager = L32(base, k.manager);
    if (!manager) continue;
    if (k.load) Load(ctx, base, manager, k.set, path, package);
    // the check sub_823C8940 makes of the other kinds' tables: a bad one is dropped, the others get their index range
    ctx.r3.u64 = manager + 12;
    sub_8246D530(ctx, base);
    const uint32_t end = L32(base, manager + 20);
    if (end != L32(base, manager + 16) && L32(base, end - packrows::kEntryBytes) == package)
      PORT_LOG("openhod: package %u: %s rows %u-%u", package, k.set, L32(base, end - packrows::kEntryBytes + 32),
               L32(base, end - packrows::kEntryBytes + 36));
  }
}

// Every package's item tables, again from the start.
PORT_FUNC(sub_823C8AD0) {
  Drop(ctx, base);
  __imp__sub_823C8AD0(ctx, base);
}

// The end of the managers.
PORT_FUNC(sub_823C7FC8) {
  Drop(ctx, base);
  __imp__sub_823C7FC8(ctx, base);
}
