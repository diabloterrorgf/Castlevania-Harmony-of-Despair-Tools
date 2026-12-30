// openhod: text banks for every package number (ports/textbank.h, ports/textbank_ports.cpp): the text lookup's and the
// Compendium list's copy-ports against the game's generated originals (gen/textbanks.inc) on the same fake memory.
// Banks 0-63: every answer and every byte as the original's. Packages 64-255: their own strings, where the original
// gives package (n - 64)'s.
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "../ports/textbank.h"
#include "gen_harness.h"

#define DECL(n) extern "C" REX_FUNC(n);
DECL(sub_8224BA18) DECL(sub_823DC188) DECL(__savegprlr_26) DECL(__restgprlr_26) DECL(__savegprlr_27)
DECL(__restgprlr_27) DECL(fake_set_text)
#undef DECL
#include "gen/textbanks.inc"
extern "C" REX_FUNC(openhod_text_lookup);
extern "C" REX_FUNC(sub_823FA4B8);

namespace tb = hod::textbank;
using gen_harness::GuestMem;
using gen_harness::NewContext;

namespace {

#define CHECK(c, what)                                    \
  do {                                                    \
    if (!(c)) {                                           \
      std::printf("FAIL %s (line %d)\n", what, __LINE__); \
      ++g_fail;                                           \
    }                                                     \
  } while (0)

constexpr u32 kGlob = 0x8291D000;            // 0x8291D9E8: the file manager (lis -32110, -9752)
constexpr u32 kFiles = 0x40000000;           // it, and at +0x1000 its table of 52-byte records
constexpr u32 kMgr = 0x41000000;             // the text manager; +0x1000 the bank pointers, +0x2000 the banks
constexpr u32 kText = 0x42000000;            // the TXRC files, 0x400 apart
constexpr u32 kBuf = 0x43000000;
constexpr u32 kList = 0x44000000;            // the Compendium list and what it reads
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kBanks = 302;  // (packages above 255 too: their banks have no number in an id)

std::string Str(u32 bank, u32 cat, u32 idx) {
  return "bank " + std::to_string(bank) + " cat " + std::to_string(cat) + " text " + std::to_string(idx);
}

// A TXRC file: one group, kCats categories of 2 strings, plain (key bytes 0).
constexpr u32 kCats = 10;
void MakeText(GuestMem& m, u32 at, u32 bank) {
  m.W32(at + 8, 1);
  m.W32(at + 12, 0x20);
  m.W32(at + 16, 0x40);
  m.W32(at + 20, 0x80);
  m.W32(at + 24, 0x100);
  m.W32(at + 0x20, kCats << 16);
  u32 off = 0;
  for (u32 c = 0; c < kCats; ++c) {
    m.W32(at + 0x40 + 4 * c, 2u << 16 | 2 * c);
    for (u32 i = 0; i < 2; ++i) {
      const std::string s = Str(bank, c, i);
      m.W32(at + 0x80 + 4 * (2 * c + i), static_cast<u32>(s.size()) << 22 | off);
      for (char ch : s) m.W8(at + 0x100 + off++, static_cast<u8>(ch));
    }
  }
}

u32 g_package = 0;
u32 g_record = 60;           // the list entries' record index
std::vector<u32> g_asked;    // the indexes sub_8224BA18 was asked for
std::vector<u32> g_ids;          // the ids the list asked for
std::vector<std::string> g_set;  // the texts its lines got
bool g_port = false;             // which lookup sub_823DC188 ends in

struct World {
  GuestMem m;
  World() {
    m.Map(kGlob, 0x1000);
    m.Map(kFiles, 0x8000);
    m.Map(kMgr, 0x8000);
    m.Map(kText, kBanks * 0x400);
    m.Map(kBuf, 0x1000);
    m.Map(kList, 0x4000);
    m.Map(kStack, kStackSize);
    m.W32(0x8291D9E8, kFiles);
    m.W32(kFiles + 8, kFiles + 0x1000);
    m.W32(kMgr + 4, kMgr + 0x1000);
    m.W32(kMgr + 8, kMgr + 0x1000 + 4 * kBanks);
    for (u32 b = 0; b < kBanks; ++b) {
      if (b == 5 || b == 70) continue;  // (no such package: no bank)
      const u32 e = kMgr + 0x2000 + 24 * b, f = kFiles + 0x1000 + 52 * b;
      m.W32(kMgr + 0x1000 + 4 * b, e);
      m.W32(e, b);
      m.W32(e + 20, 1);
      m.W32(f + 4, kText + 0x400 * b);
      m.W32(f + 24, 7);  // (loaded)
      MakeText(m, kText + 0x400 * b, b);
    }
  }
};

struct Answer {
  u32 code;
  std::string text;
  bool operator==(const Answer& o) const { return code == o.code && text == o.text; }
};

Answer Look(World& w, PPCFunc* fn, u32 id, u32 size = 256) {
  std::memset(w.m.base() + kBuf, 0xCC, 0x400);
  PPCContext ctx = NewContext(kStack + kStackSize - 0x1000);
  ctx.r3.u64 = kMgr;
  ctx.r4.u64 = kBuf;
  ctx.r5.u64 = size;
  ctx.r6.u64 = id >> 22;
  ctx.r7.u64 = id >> 16 & 0x3F;
  ctx.r8.u64 = id & 0xFFFF;
  fn(ctx, w.m.base());
  return {ctx.r3.u32, std::string(reinterpret_cast<char*>(w.m.base() + kBuf), 0x200)};
}
bool Says(const Answer& a, const std::string& s) { return a.code == 0 && a.text.compare(0, s.size() + 1, s + '\0') == 0; }

void List(World& w, PPCFunc* fn) {
  // the page: +8.. 11 lines, +96 how many, +100 the first shown, +108 the list (+16: its entries); a line's +16 holds
  // its text widget, whose class has the set-text function at +8
  const u32 page = kList, list = kList + 0x200, ents = kList + 0x300, rec = kList + 0x400, entry = kList + 0x500;
  for (u32 i = 0; i < 11; ++i) {
    const u32 line = kList + 0x1000 + 0x40 * i, wid = kList + 0x2000 + 0x40 * i;
    w.m.W32(page + 8 + 4 * i, line);
    w.m.W32(line + 16, wid);
    w.m.W32(wid, wid + 0x10);
    w.m.W32(wid + 0x10, kList + 0x3000);
    w.m.W32(kList + 0x3000 + 8, 0x82001000);
    w.m.W32(ents + 4 * i, entry + 0x10 * i);
    w.m.W32(entry + 0x10 * i, rec);
    // (+4: the record's index, one byte; +5: 0, a known enemy; +8: the whole index, bestiary_ports.h)
    w.m.W32(entry + 0x10 * i + 4, (g_record & 0xFF) << 24 | 0u << 16);
    w.m.W32(entry + 0x10 * i + 8, g_record);
  }
  w.m.W32(rec + 40, 1);  // (the name's text index)
  w.m.W32(page + 96, 2);
  w.m.W32(page + 108, list);
  w.m.W32(list + 16, ents);
  g_ids.clear();
  g_set.clear();
  PPCContext ctx = NewContext(kStack + kStackSize - 0x1000);
  ctx.r3.u64 = page;
  ctx.r4.u64 = 0;
  fn(ctx, w.m.base());
}

}  // namespace

#define FAKE(n) extern "C" REX_FUNC(n)
FAKE(__savegprlr_26) { gen___savegprlr_26(ctx, base); }
FAKE(__restgprlr_26) { gen___restgprlr_26(ctx, base); }
FAKE(__savegprlr_27) { gen___savegprlr_27(ctx, base); }
FAKE(__restgprlr_27) { gen___restgprlr_27(ctx, base); }
FAKE(sub_8224BA18) {  // the package a record came from
  g_asked.push_back(ctx.r3.u32);
  ctx.r3.u64 = g_package;
}
FAKE(sub_823DC188) {                            // text id -> buffer: the id split as the game's
  const u32 id = ctx.r5.u32;
  g_ids.push_back(id);
  PPCContext c = ctx;
  c.r1.u64 = ctx.r1.u64 - 112;
  c.r5.u64 = ctx.r4.u64;
  c.r4.u64 = ctx.r3.u64;
  c.r3.u64 = kMgr;
  c.r6.u64 = id >> 22;
  c.r7.u64 = id >> 16 & 0x3F;
  c.r8.u64 = id & 0xFFFF;
  (g_port ? &openhod_text_lookup : &gen_sub_825B3890)(c, base);
  ctx.r3.u64 = c.r3.u32 == 0;
}
FAKE(fake_set_text) { g_set.push_back(reinterpret_cast<char*>(base + ctx.r4.u32)); }

int main() {
  gen_harness::g_resolve = [](u32 a) -> PPCFunc* { return a == 0x82001000 ? &fake_set_text : nullptr; };
  World w;
  // ---- the numbers
  for (u32 p = 0; p < 256; ++p) {
    const u32 id = tb::IdBaseOfPackage(p);
    CHECK(tb::BankOfWord(id >> 22) == p && tb::GroupOfWord(id >> 22) == 0 && tb::WordOfPackage(p) == id >> 22,
          "a package's ids name its own bank");
    if (p < 64) CHECK(id == p << 26 && tb::WordOfPackage(p) == p << 4, "below 64: the game's ids");
  }
  CHECK(tb::IdBaseOfPackage(77) == 0x35000000u, "package 77's ids: 0x35...... (HoD Tools chapterpack.wide_bank)");
  // ---- the lookup, banks 0-63 and groups 0-3: the original's answer and buffer
  size_t found = 0;
  for (u32 b = 0; b < 64; ++b)
    for (u32 g = 0; g < 4; ++g)
      for (u32 c : {0u, 9u, 10u})
        for (u32 i : {0u, 1u, 2u})
          for (u32 size : {256u, 8u}) {
            const u32 id = b << 26 | g << 22 | c << 16 | i;
            const Answer a = Look(w, &gen_sub_825B3890, id, size), p = Look(w, &openhod_text_lookup, id, size);
            CHECK(a == p, "banks 0-63: as the game's lookup");
            found += a.code == 0;
          }
  CHECK(found == 63 * 4, "the strings were there to find");
  // ---- the lookup, packages 64-255
  for (u32 p = 64; p < 256; ++p) {
    const u32 id = tb::IdBaseOfPackage(p) | 9u << 16 | 1;
    const Answer a = Look(w, &openhod_text_lookup, id);
    if (p == 70)
      CHECK(a.code == 3, "no such package: no such file");
    else
      CHECK(Says(a, Str(p, 9, 1)), "packages 64-255: their own string");
    CHECK(Look(w, &gen_sub_825B3890, id).code != 0, "the original has none for such an id");
    if (g_fail > 20) break;
  }
  // ---- packages above 255: a word of their own while the game runs
  for (u32 p : {256u, 300u, 301u}) {
    const u32 id = tb::IdBaseOfPackage(p) | 9u << 16 | 1;
    CHECK(Says(Look(w, &openhod_text_lookup, id), Str(p, 9, 1)), "above 255: their own string");
  }
  CHECK(Look(w, &openhod_text_lookup, tb::IdBaseOfPackage(900) | 9u << 16 | 1).code == 3, "above 255, not there: no such file");
  // ---- the Compendium's list
  for (u32 p : {0u, 3u, 63u, 64u, 77u, 99u, 300u}) {
    g_package = p;
    g_port = false;
    List(w, &gen_sub_823FA4B8);
    const auto ids = g_ids;
    const auto texts = g_set;
    CHECK(ids.size() == 2 && texts.size() == 2 && texts[0] == Str(p & 63, 9, 1), "the original: bank package & 63");
    g_port = true;
    List(w, &sub_823FA4B8);
    CHECK(g_set.size() == 2 && g_set[0] == Str(p, 9, 1) && g_set[1] == g_set[0], "the port: the package's own name");
    if (p < 64) CHECK(g_ids == ids && g_set == texts, "below 64: as the original");
  }
  // a record past 255: its package is asked for with the whole index (the original: with its last byte, another enemy's)
  for (const bool port : {false, true}) {
    g_record = 1046, g_package = 3, g_port = port;
    g_asked.clear();
    List(w, port ? &sub_823FA4B8 : &gen_sub_823FA4B8);
    CHECK(g_asked == std::vector<u32>(2, port ? 1046 : 22), "a record past 255: the package of the whole index");
  }
  if (g_fail) {
    std::printf("test_textbanks: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_textbanks: all passed\n");
  return 0;
}
