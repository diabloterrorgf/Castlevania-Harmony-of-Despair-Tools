// openhod: a player's name as the game draws it (src/hod/drawnname.h, ports/drawnname_game.cpp).
#include "gen_harness.h"

#include <cstring>
#include <string>
#include <vector>

#include "../drawnname.h"
#include "../ports/mixedtext.h"
#include "../texts.h"

namespace dn = hod::drawnname;
using gen_harness::GuestMem;
using gen_harness::NewContext;

#define CHECK(c) EXPECT(c, "%s", #c)

static GuestMem g_mem;
static bool Fonts(uint32_t c) { return c < 0x7F || (c >= 0xC0 && c < 0x100) || (c >= 0x3040 && c < 0x3100) || (c >= 0x4E00 && c < 0x9FA0); }
bool hod::mixedtext::MenuFontsHave(uint8_t*, uint32_t code) { return Fonts(code); }

// a room: the container's and the members' virtual calls
constexpr u32 kContainer = 0x40000000, kMember = 0x40001000, kVt = 0x40002000, kOut = 0x40003000, kStack = 0x70000000;
static std::vector<u8> g_ids;
static std::string g_name;  // what the game gives for a member
extern "C" REX_FUNC(__imp__sub_82441CB0) { std::memcpy(base + ctx.r4.u32, g_name.c_str(), g_name.size() + 1); }
static REX_FUNC(Count) { ctx.r3.u64 = g_ids.size(); }
static REX_FUNC(At) { ctx.r3.u64 = kMember + 16 * ctx.r4.u32; }
static REX_FUNC(Id) { ctx.r3.u64 = g_ids[(ctx.r3.u32 - kMember) / 16]; }
extern "C" REX_FUNC(sub_82441CB0);
extern "C" REX_FUNC(sub_8241EF18);
static bool g_cards;
extern "C" REX_FUNC(__imp__sub_8241EF18) { g_cards = dn::CardNames::Now(); }

static std::string Card(u8 id, const std::string& name) {
  g_name = name;
  std::memset(g_mem.At(kOut), 0x55, 32);
  PPCContext c = NewContext(kStack + 0x8000);
  c.r3.u64 = id, c.r4.u64 = kOut;
  sub_82441CB0(c, g_mem.base());
  const char* s = reinterpret_cast<const char*>(g_mem.At(kOut));
  CHECK(std::strlen(s) <= 15 && g_mem.R8(kOut + 16) == 0x55);  // never past the game's 16 bytes
  return s;
}

int main() {
  const std::string korean = "\xED\x95\x9C\xEA\xB8\x80", kanji = "\xE6\x9C\x88\xE4\xB8\x8B", emoji = "\xF0\x9F\xA6\x87";
  int asked = 0;
  const auto drawn = [&](std::string_view s) { return dn::Drawn(s, Fonts, [&] { ++asked; return std::string("Player 2"); }); };

  // names the fonts can draw stay as they are, whatever they are made of
  for (const std::string& s : {std::string("Hector"), kanji, std::string("Jos\xC3\xA9"), "A " + kanji + " b", std::string("()"), std::string("???"), std::string("-x-")})
    EXPECT(drawn(s) == s, "%s", s.c_str());
  CHECK(asked == 0 && drawn("").empty());
  // letters no font has go, the rest stays
  CHECK(drawn("Kim " + korean) == "Kim" && drawn(korean + "77") == "77" && drawn("a" + korean + "b") == "ab");
  CHECK(drawn(emoji + kanji) == kanji && drawn("\xD0\x98van") == "van");
  CHECK(asked == 0);
  // nothing readable left: the place
  for (const std::string& s : {korean, "(" + korean + ")", korean + " " + korean, emoji, std::string("  "), std::string("\xE3\x80\x80"), std::string("\xFF\xC0")})
    EXPECT(drawn(s) == "Player 2", "%s -> %s", s.c_str(), drawn(s).c_str());
  // the cut: never inside a letter
  CHECK(dn::CutAt("abc", 15) == "abc" && dn::CutAt("a" + kanji, 6) == "a\xE6\x9C\x88" && dn::CutAt("a" + kanji, 7) == "a" + kanji);
  CHECK(dn::CutAt(kanji, 2).empty() && dn::CutAt("", 0).empty() && dn::CutAt("12345678901234\xC3\xA9", 15) == "12345678901234");
  CHECK(drawn(kanji + kanji + kanji) == kanji + kanji + kanji.substr(0, 3));

  // the game's call: the place by the ids, however the PC's own list is ordered
  g_mem.Map(kContainer, 0x4000), g_mem.Map(kStack, 0x10000), g_mem.Map(0x82903000, 0x1000);
  g_mem.W32(kContainer, kVt);
  for (u32 i = 0; i < 6; i++) g_mem.W32(kMember + 16 * i, kVt);
  g_mem.W32(kVt + 52, 1), g_mem.W32(kVt + 56, 2), g_mem.W32(kVt + 120, 3);
  gen_harness::g_resolve = [](u32 f) -> PPCFunc* { return f == 1 ? Count : f == 2 ? At : f == 3 ? Id : nullptr; };
  hod::texts::SetLanguage(hod::textkeys::kEn);
  CHECK(Card(32, korean) == hod::texts::Say(hod::texts::Msg::kPlayerPlace, {"1"}));  // no session
  g_mem.W32(0x829034E0 + 32, kContainer);
  for (const std::vector<u8>& ids : {std::vector<u8>{32, 33, 35}, {35, 32, 33}, {33, 35, 32}}) {
    g_ids = ids;
    CHECK(Card(32, korean) == hod::texts::Say(hod::texts::Msg::kPlayerPlace, {"1"}));
    CHECK(Card(33, korean) == hod::texts::Say(hod::texts::Msg::kPlayerPlace, {"2"}));
    CHECK(Card(35, korean) == hod::texts::Say(hod::texts::Msg::kPlayerPlace, {"3"}));
    CHECK(Card(33, kanji) == kanji && Card(33, "Kim " + korean) == "Kim" && Card(33, "").empty());
  }
  // every language's word fits the game's 16 bytes, and the fonts have its letters
  std::vector<std::string> words;
  for (int l = 0; l < hod::textkeys::kLangs; l++) {
    hod::texts::SetLanguage(l);
    const std::string w = hod::texts::Say(hod::texts::Msg::kPlayerPlace, {"16"});
    CHECK(w.size() <= dn::kDrawnBytes && w.find("16") != std::string::npos && drawn(w) == w);
    words.push_back(w);
  }
  CHECK(words[hod::textkeys::kEn] == "Player 16");

  // the cards' and the room list's 62 letters
  const auto card = [&](std::string_view s) { return dn::OnCard(s, [] { return std::string("Player 2"); }); };
  for (const char* s : {"Hector", "Shin_ki 77", "-x-", " a", "7"}) EXPECT(card(s) == s, "%s -> %s", s, card(s).c_str());
  CHECK(card("").empty());
  CHECK(card(kanji + "Jos\xC3\xA9") == "Jose" && card("\xC3\x89ric") == "Eric" && card("Stra\xC3\x9F" "e") == "Strasse");
  CHECK(card("\xC5\x81ukasz \xC5\xBB\xC3\xB3\xC5\x82w") == "Lukasz Zolw" && card("\xC4\xB0\xC4\xB1\xC5\x9F\xC4\x9F\xC8\x9B") == "Iisgt");
  CHECK(card("\xEF\xBC\xA1\xEF\xBD\x82\xEF\xBC\x91") == "Ab1" && card("A\xE3\x80\x80" "b") == "A b");
  CHECK(card("Kim (" + korean + ")") == "Kim" && card(kanji + " 77") == "77");
  for (const std::string& s : {kanji, korean, emoji, kanji + "7", "(" + kanji + ")", std::string("()"), std::string("  "), std::string("\xFF\xC0"), std::string("\xC3")})
    EXPECT(card(s) == "Player 2", "%s -> %s", s.c_str(), card(s).c_str());
  const std::string from = "\xC5\xBE\xC5\xBF";  // (the table's last two)
  CHECK(card(from) == "zs" && dn::Plain(0xD7).empty() && dn::Plain(0xF7).empty() && dn::Plain(0x100) == "A" && dn::Plain(0x138) == "k" &&
        dn::Plain(0x149) == "n" && dn::Plain(0x178) == "Y" && dn::Plain(0x180).empty() && dn::Plain(0xBF).empty());
  for (uint32_t c = 0x80; c < 0x250; c++)
    for (const char l : dn::Plain(c)) EXPECT(dn::CardLetter(static_cast<uint8_t>(l)) && dn::Plain(c).size() <= 2, "%X", c);
  for (const std::string& w : words) EXPECT(card(w) == w, "%s", w.c_str());
  // the game's call: the cards' letters only while the cards ask
  g_ids = {32, 33};
  hod::texts::SetLanguage(hod::textkeys::kJa);
  {
    const dn::CardNames cards;
    CHECK(Card(33, kanji + "Jos\xC3\xA9") == "Jose" && Card(33, kanji) == "Player 2" && Card(33, "Hector") == "Hector");
  }
  CHECK(Card(33, kanji) == kanji && !dn::CardNames::Now());
  PPCContext c = NewContext(kStack + 0x8000);
  sub_8241EF18(c, g_mem.base());
  CHECK(g_cards && !dn::CardNames::Now());
  CHECK(dn::OfPlayer(kanji, 1) == "Player 1" && dn::OfPlayer("Jos\xC3\xA9", 1) == "Jose");
  std::printf("drawn names: %d failed\n%s\n", g_fail, g_fail ? "FAILED" : "PASS test_drawnname");
  return g_fail ? 1 : 0;
}
