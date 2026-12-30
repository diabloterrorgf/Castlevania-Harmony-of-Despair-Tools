// openhod: mod text by name (textkeys.h): the table file's parser, answers by language with the English fallback,
// strings cut at a whole character, ids of mod + key, and the notes of ids with no string. The lookup's port itself
// (textkeys_game.cpp) is the game's function behind a range test; it is checked in game (C-fork-text-keys).
#include <cstdio>
#include <cstring>
#include <string>

#include "../textkeys.h"

namespace tk = hod::textkeys;

static int g_fail = 0;
#define CHECK(c, what)                                   \
  do {                                                   \
    if (!(c)) {                                          \
      std::printf("FAIL %s (line %d)\n", what, __LINE__); \
      ++g_fail;                                          \
    }                                                    \
  } while (0)

static bool P(const std::string& text, tk::Table& t, std::string* why = nullptr) {
  char w[200] = {};
  const bool ok = tk::Parse(text.data(), text.size(), t, w, sizeof w);
  if (why) *why = w;
  return ok;
}

static const char* kMod = "0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978";
static const char* kMod2 = "11111111-2222-4333-8444-555555555555";

int main() {
  // ---- the parser
  {
    tk::Table t;
    const std::string good = std::string("textkeys 1\r\n") +
                             "key 0000 " + kMod + " menu.help_1\n"
                             "text 0000 en Open the gate.\n"
                             "text 0000 ja \xE9\x96\x80\xE3\x82\x92\xE9\x96\x8B\xE3\x81\x91\xE3\x82\x8B\n"
                             "\n"
                             "key 0002 " + kMod + " two_lines\n"
                             "text 0002 de Zeile eins\\nZeile zwei \\\\ Ende\n"
                             "key 0001 " + kMod2 + " menu.help_1\n"
                             "text 0001 en Other mod, same key\n";
    std::string why;
    CHECK(P(good, t, &why), why.c_str());
    CHECK(t.count == 3 && t.rows.size() == 3, "three rows, n 0-2");
    CHECK(t.find(kMod, "menu.help_1") == 0 && t.find(kMod2, "menu.help_1") == 1, "a key is the mod's own");
    CHECK(t.find("0F8B8D7E-6A5C-4B3A-9E1F-2D3C4B5A6978", "menu.help_1") == 0, "the mod's UUID without case");
    CHECK(t.find(kMod, "nope") < 0, "an unknown key");
    CHECK(*t.text(0, tk::kJa) == "\xE9\x96\x80\xE3\x82\x92\xE9\x96\x8B\xE3\x81\x91\xE3\x82\x8B", "Japanese");
    CHECK(*t.text(0, tk::kFr) == "Open the gate.", "French falls back to English");
    CHECK(*t.text(2, tk::kEn) == "Zeile eins\nZeile zwei \\ Ende", "no English: the first set; escapes");
    CHECK(t.text(3, tk::kEn) == nullptr && t.text(70000, tk::kEn) == nullptr, "no such row");
  }
  struct Bad {
    const char* text;
    const char* what;
  } bad[] = {
      {"", "no header"},
      {"textkeys 2\n", "another version"},
      {"textkeys 1\nkey 000 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 k\ntext 0000 en x\n", "3 hex digits"},
      {"textkeys 1\nkey 000A 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 k\ntext 000A en x\n", "uppercase hex"},
      {"textkeys 1\nkey 0000 0F8B8D7E-6a5c-4b3a-9e1f-2d3c4b5a6978 k\ntext 0000 en x\n", "uppercase UUID"},
      {"textkeys 1\nkey 0000 not-a-uuid k\ntext 0000 en x\n", "not a UUID"},
      {"textkeys 1\nkey 0000 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 a b\ntext 0000 en x\n", "a key with a space"},
      {"textkeys 1\nkey 0000 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 k\n", "a key with no text"},
      {"textkeys 1\ntext 0000 en x\n", "text before its key"},
      {"textkeys 1\nkey 0000 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 k\ntext 0000 pt x\n", "a language not of the six"},
      {"textkeys 1\nkey 0000 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 k\ntext 0000 en x\ntext 0000 en y\n",
       "a language twice"},
      {"textkeys 1\nkey 0000 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 k\nkey 0000 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 j\n",
       "a row twice"},
      {"textkeys 1\nkey 0000 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 k\ntext 0000 en x\n"
       "key 0001 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 k\ntext 0001 en y\n",
       "a mod's key twice"},
      {"textkeys 1\nkey 0000 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 k\ntext 0000 en a\\tb\n", "an unknown escape"},
      {"textkeys 1\nkey 0000 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 k\ntext 0000 en a\tb\n", "a control byte"},
      {"textkeys 1\nkey 0000 0f8b8d7e-6a5c-4b3a-9e1f-2d3c4b5a6978 k\ntext 0000 en \xE9\x96\n", "broken UTF-8"},
      {"textkeys 1\nwhat 0000 en x\n", "an unknown line"},
  };
  for (const auto& b : bad) {
    tk::Table t;
    t.count = 99;
    std::string why;
    CHECK(!P(b.text, t, &why) && t.count == 0 && t.rows.empty(), b.what);
    CHECK(!why.empty(), "a reason");
  }
  {
    std::string big = std::string("textkeys 1\nkey 0000 ") + kMod + " k\ntext 0000 en " + std::string(1024, 'x') + "\n";
    tk::Table t;
    CHECK(!P(big, t), "a text of 1024 bytes");
    big = std::string("textkeys 1\nkey 0000 ") + kMod + " k\ntext 0000 en " + std::string(1023, 'x') + "\n";
    CHECK(P(big, t), "a text of 1023 bytes");
    std::string key(65, 'k');
    CHECK(!P(std::string("textkeys 1\nkey 0000 ") + kMod + " " + key + "\ntext 0000 en x\n", t), "a key of 65");
    key.pop_back();
    CHECK(P(std::string("textkeys 1\nkey ffff ") + kMod + " " + key + "\ntext ffff en x\n", t) && t.at(0xFFFF),
          "a key of 64 at row ffff");
  }

  // ---- answers (the port's half that has no game in it)
  {
    tk::Table t;
    CHECK(P(std::string("textkeys 1\nkey 0001 ") + kMod + " k\ntext 0001 en caf\xC3\xA9!\ntext 0001 fr le caf\xC3\xA9\n",
            t),
          "answers' table");
    tk::SetTableForTest(&t);
    char out[64];
    CHECK(tk::Answer(tk::kBase | 1, tk::kEn, out, sizeof out) == 0 && !std::strcmp(out, "caf\xC3\xA9!"), "English");
    CHECK(tk::Answer(tk::kBase | 1, tk::kFr, out, sizeof out) == 0 && !std::strcmp(out, "le caf\xC3\xA9"), "French");
    CHECK(tk::Answer(tk::kBase | 1, tk::kJa, out, sizeof out) == 0 && !std::strcmp(out, "caf\xC3\xA9!"), "ja -> en");
    // "caf" + 2-byte é + "!": room for 4 bytes + NUL (size 5) cuts before é's second byte -> "caf"
    CHECK(tk::Answer(tk::kBase | 1, tk::kEn, out, 5) == 1 && !std::strcmp(out, "caf"), "cut at a whole character");
    CHECK(tk::Answer(tk::kBase | 1, tk::kEn, out, 6) == 1 && !std::strcmp(out, "caf\xC3\xA9"), "cut after it");
    CHECK(tk::Answer(tk::kBase | 1, tk::kEn, out, 1) == 1 && out[0] == 0, "room for the NUL only");
    CHECK(tk::Answer(tk::kBase | 2, tk::kEn, out, sizeof out) == -1, "a row the table has not: the game's");
    CHECK(tk::Answer(0xFFFF0001u, tk::kEn, out, sizeof out) == -1, "the hub's item-name range is not the table's");
    CHECK(tk::Answer(0x040C0001u, tk::kEn, out, sizeof out) == -1, "a stock id");
    CHECK(tk::IdOf(kMod, "k") == (tk::kBase | 1) && tk::IdOf(kMod, "x") == 0 && tk::IdOf(kMod2, "k") == 0, "IdOf");
    CHECK(tk::TextOfKey("k", tk::kFr) == "le caf\xC3\xA9" && tk::TextOfKey("k", tk::kJa) == "caf\xC3\xA9!" &&
              tk::TextOfKey("x", tk::kEn).empty(),
          "TextOfKey: a key whatever its mod (a boss room's bar label)");
    tk::SetTableForTest(nullptr);
  }
  CHECK(tk::LangOfXLanguage(1) == tk::kEn && tk::LangOfXLanguage(2) == tk::kJa && tk::LangOfXLanguage(6) == tk::kIt &&
            tk::LangOfXLanguage(9) == tk::kEn && tk::LangOfXLanguage(0) == tk::kEn,
        "XLanguage");
  CHECK(tk::LangOf("es") == tk::kEs && tk::LangOf("EN") < 0 && std::string(tk::LangName(tk::kDe)) == "de", "names");
  CHECK((tk::kBase >> 22) == 0x3FF && ((tk::kBase >> 16) & 0x3F) == 0x3E, "bank 63, group 15, category 0x3E");

  // ---- the fork's own texts: every language, no table file needed
  for (uint32_t n = 0; n < static_cast<uint32_t>(tk::ForkText::kCount); ++n)
    for (int lang = 0; lang < tk::kLangs; ++lang) {
      char b[256] = {};
      CHECK(tk::Answer(tk::kForkBase | n, lang, b, sizeof b) == 0 && b[0], "a fork text in every language");
    }
  {
    char b[256] = {};
    CHECK(tk::Answer(tk::ForkId(tk::ForkText::kQuitStage), tk::kEn, b, sizeof b) == 0 && std::string(b) == "Quit Stage",
          "the English Quit Stage");
    CHECK(tk::Answer(tk::kForkBase | 0xFFFF, tk::kEn, b, sizeof b) == -1, "no such fork text: the game is asked");
  }
  // ---- ids with no string
  {
    tk::ResetMissesForTest();
    bool log = false;
    CHECK(tk::NoteMiss(0x040C0063u, 2, 0x823DC1D4u, 0x82429500u, &log) && log, "first: noted and logged");
    CHECK(!tk::NoteMiss(0x040C0063u, 2, 0x823DC1D4u, 0x82429500u, &log) && !log, "again: counted only");
    CHECK(tk::NoteMiss(0x8C0C0000u, 3, 0x825B35ECu, 0, &log) && log, "another id");
    auto m = tk::Misses();
    CHECK(m.size() == 2 && m[0].id == 0x040C0063u && m[0].count == 2 && m[0].caller2 == 0x82429500u &&
              m[1].code == 3 && m[1].count == 1,
          "the list, first seen first");
    for (uint32_t i = 0; i < tk::kMaxMissKept + 5; i++) tk::NoteMiss(0x10000000u + i, 2, 1, 2, &log);
    m = tk::Misses();
    CHECK(m.size() == tk::kMaxMissKept && tk::MissesDropped() == 7, "kept at most 1024 ids; later ones counted");
    tk::ResetMissesForTest();
    size_t logged = 0;
    for (uint32_t i = 0; i < 300; i++) {
      tk::NoteMiss(0x20000000u + i, 2, 1, 2, &log);
      logged += log;
    }
    CHECK(logged == tk::kMaxMissLogged, "logged for the first 256 ids only");
    tk::ResetMissesForTest();
  }

  if (g_fail) {
    std::printf("test_textkeys: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_textkeys: all passed\n");
  return 0;
}
