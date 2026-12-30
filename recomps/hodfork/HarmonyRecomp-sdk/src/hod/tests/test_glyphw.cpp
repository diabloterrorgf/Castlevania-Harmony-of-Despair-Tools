// openhod: is a mod's weapon a glyph or a plain weapon in Shanoa's hands (src/hod/items/glyphw.h;
// OPENHOD_SCRIPT_VALUES_PLAN.md section 5): the items.json key, the rule by the weapon's row, and the index compared.
// The five functions that compare it: test_charmod_ports.cpp. And glyphw_game.cpp on a fake guest memory: a weapon's
// facts from its row (As).
#include "gen_harness.h"

#include <string>
#include <vector>

#include "../items/glyphw.h"
#include "../items/glyphw_game.h"
#include "../items/weapon_files.h"

namespace w = hod::items::glyphw;

// ---- the game and the item table behind glyphw_game.cpp ----
static constexpr u32 kTypes = 0x821D4878, kWeapons = 0x8291D970, kTable = 0x60000000, kStock = 0x60000100;
static constexpr u32 kRow = 0x60001000;  // (row i at kRow + i * 150, i below kRows)
static constexpr u32 kRows = 512, kStackAt = 0x70000000;
static u32 g_files = 0, g_like = 0, g_like_as = 0;  // the weapon with art files; the one drawn as another, and as which
static u32 g_row_asked = 0;

namespace hod::items::weapon_files {
uint32_t ArtIndex(uint8_t*, uint32_t index) { return g_like && index == g_like ? g_like_as : index; }
bool HasFiles(uint8_t*, uint32_t index) { return g_files && index == g_files; }
}  // namespace hod::items::weapon_files

extern "C" REX_FUNC(sub_8246D8E8) {  // the row lookup
  EXPECT(ctx.r3.u32 == kStock && ctx.r4.u32 == kTable + 12 && ctx.r6.u32 == 150, "the row lookup's arguments");
  ++g_row_asked;
  ctx.r3.u64 = ctx.r5.u32 < kRows ? kRow + ctx.r5.u32 * 150 : 0;
}
extern "C" uint32_t openhod_shanoa_weapon_as(const PPCContext* ctx, uint8_t* base, uint32_t index);

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

constexpr uint32_t kExtWeapon = 0x10000 + (3u << 20) + 2;  // a mod weapon past the stock 500

std::string File(const std::string& body) { return "{\"version\": 1, " + body + "}"; }

void TestParse() {
  std::vector<std::string> log;
  w::Data d;
  CHECK(w::Declared(60) == -1);
  const std::string ext = std::to_string(kExtWeapon);
  CHECK(w::Parse(File("\"items\": [{\"id\": 60, \"kind\": \"weapon\", \"glyph\": true},"
                      "{\"id\": " + ext + ", \"kind\": \"weapon\", \"glyph\": false},"
                      "{\"id\": 61, \"kind\": \"weapon\"},"                       // no key
                      "{\"id\": 62, \"kind\": \"weapon\", \"glyph\": 1},"         // not a bool
                      "{\"id\": 600, \"kind\": \"armor\", \"glyph\": true},"      // not a weapon
                      "{\"id\": 600, \"kind\": \"weapon\", \"glyph\": true},"     // an armor's id
                      "{\"kind\": \"weapon\", \"glyph\": true},"                  // no id
                      "{\"id\": 1.5, \"kind\": \"weapon\", \"glyph\": true},"
                      "{\"id\": 60, \"kind\": \"weapon\", \"glyph\": false},"     // twice: the first is kept
                      "7]"),
                 &d, &log));
  CHECK(d.glyph.size() == 2);
  CHECK(log.size() == 6);
  w::Set(d);
  CHECK(w::Declared(60) == 1 && w::Declared(kExtWeapon) == 0 && w::Declared(61) == -1 && w::Declared(62) == -1 &&
        w::Declared(600) == -1);
  w::Data none;
  CHECK(w::Parse(File("\"other\": 1"), &none, &log) && none.Empty());
  CHECK(!w::Parse("not json", &none, &log) && none.Empty());
  CHECK(!w::Parse("{\"version\": 2, \"items\": [{\"id\": 60, \"kind\": \"weapon\", \"glyph\": true}]}", &none, &log) &&
        none.Empty());
  w::Set(w::Data());
  CHECK(w::Declared(60) == -1);
}

// A mod weapon's facts: a copy of a weapon with this class and Shanoa sprite word.
w::Facts Mod(uint32_t row_class, uint32_t sprite) {
  w::Facts f;
  f.official = false;
  f.has_row = true;
  f.row_class = row_class;
  f.sprite = sprite;
  return f;
}

void TestRule() {
  using C = w::Class;
  // copies of her six weapons (class, sprite word: SHANOA_GLYPH_WEAPON_FACTS.md)
  for (int glyph = 0; glyph < 4; ++glyph)  // Lapiste, Pneuma, Dextro Custos, Sinestro Custos: class 19, no art
    CHECK(w::ClassOf(Mod(19, w::kNoSprite)) == C::kGlyph);
  CHECK(w::ClassOf(Mod(19, 0x0F)) == C::kPlain);          // Confodere: class 19 with art for her
  CHECK(w::ClassOf(Mod(0, w::kNoSprite)) == C::kPlain);   // Bare Knuckles, any sword or a blank row: another class
  CHECK(w::ClassOf(Mod(5, w::kNoSprite)) == C::kPlain);
  CHECK(w::ClassOf(Mod(5, 3)) == C::kPlain);
  {  // art files of its own: no glyph, whatever the row's sprite word
    w::Facts f = Mod(19, w::kNoSprite);
    f.has_files = true;
    CHECK(w::ClassOf(f) == C::kPlain);
  }
  // the key wins over the row, both ways, and needs no row
  for (int declared : {0, 1}) {
    const C want = declared ? C::kGlyph : C::kPlain;
    w::Facts a = Mod(19, w::kNoSprite), b = Mod(5, 3), c;
    c.official = false;
    a.declared = b.declared = c.declared = declared;
    b.has_files = true;
    CHECK(w::ClassOf(a) == want && w::ClassOf(b) == want && w::ClassOf(c) == want);
  }
  {  // no row and no key: the module's own answer
    w::Facts f;
    f.official = false;
    CHECK(w::ClassOf(f) == C::kStock);
  }
  {  // an official weapon stays the game's, also with a key
    w::Facts f = Mod(19, w::kNoSprite);
    f.official = true, f.declared = 0;
    CHECK(w::ClassOf(f) == C::kStock);
  }
  CHECK(w::AsIndex(C::kStock, 137, 15) == 137);
  CHECK(w::AsIndex(C::kGlyph, 151, 15) == 133);
  CHECK(w::AsIndex(C::kPlain, 151, 15) == 15);
  CHECK(w::AsIndex(C::kPlain, 151, 160) == 160);  // (a template copy: the character's own weapon index)
}

void TestGame() {
  gen_harness::GuestMem m;
  m.Map(0x821D0000, 0x10000);
  m.Map(0x82910000, 0x10000);
  m.Map(kTable, 0x20000);
  const u32 types[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
  for (u32 i = 0; i < 17; ++i) m.W32(kTypes + 4 * i, types[i]);
  m.W32(kWeapons, kTable);
  m.W32(kTable + 4, kStock);
  const auto row = [&](u32 index, u32 row_class, u32 sprite) {
    m.W32(kRow + index * 150 + 4, row_class);
    m.W32(kRow + index * 150 + 0x64, sprite);
  };
  row(133, 19, w::kNoSprite);
  row(151, 19, w::kNoSprite);  // a copy of Lapiste
  row(152, 5, 3);              // a copy of a sword
  row(153, 19, w::kNoSprite);  // Lapiste's row with art files of its own
  row(154, 19, w::kNoSprite);  // Lapiste's row drawn as Confodere
  row(15, 19, 0x0F);
  row(502, 19, w::kNoSprite);  // an extension weapon
  g_files = 153, g_like = 154, g_like_as = 15;
  const PPCContext ctx = gen_harness::NewContext(kStackAt);
  const PPCContext was = ctx;
  const auto as = [&](u32 index, u32 plain) { return w::As(ctx, m.base(), index, plain); };
  w::Set(w::Data());
  for (u32 i = 0; i < 145; ++i) CHECK(as(i, 15) == i);  // every official weapon
  CHECK(g_row_asked == 0);
  CHECK(as(151, 15) == 133 && as(502, 15) == 133);
  CHECK(as(152, 15) == 15 && as(153, 15) == 15 && as(154, 15) == 15);
  CHECK(as(152, 160) == 160 && as(152, 152) == 152);  // a template copy's character, and its own weapon
  CHECK(as(151, 151) == 133 && as(502, 502) == 133);   // its own weapon is a glyph: it casts all the same
  CHECK(as(133, 133) == 133 && as(kRows, kRows) == kRows);
  // the rapier index of a character that declares its own weapon: the image's when that weapon is a glyph
  const auto plain_of = [&](u32 own) { return w::PlainOf(ctx, m.base(), own, 15); };
  CHECK(plain_of(15) == 15 && plain_of(152) == 152 && plain_of(153) == 153 && plain_of(154) == 154);
  CHECK(plain_of(151) == 15 && plain_of(502) == 15 && plain_of(133) == 15);
  CHECK(plain_of(kRows) == kRows);
  CHECK(as(152, plain_of(151)) == 15 && as(151, plain_of(151)) == 133);  // (and another mod's sword thrusts)
  CHECK(as(kRows, 15) == kRows);                      // no row: the module's own answer
  CHECK(openhod_shanoa_weapon_as(&ctx, m.base(), 151) == 133 && openhod_shanoa_weapon_as(&ctx, m.base(), 152) == 15);
  w::Data d;
  d.glyph = {{51 + 151, false}, {51 + 152, true}};
  w::Set(d);
  CHECK(as(151, 15) == 15 && as(152, 15) == 133);  // the key wins
  CHECK(as(152, 152) == 133 && as(151, 151) == 151 && plain_of(152) == 15 && plain_of(151) == 151);
  w::Set(w::Data());
  m.W32(kWeapons, 0);  // no weapon table yet
  CHECK(as(151, 15) == 151);
  CHECK(std::memcmp(&ctx, &was, sizeof ctx) == 0);  // the caller's context is left as it is
}

}  // namespace

int main() {
  TestParse();
  TestRule();
  TestGame();
  std::printf("test_glyphw: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
