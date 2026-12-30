// OpenHoD: the item and character values of an api 2 behaviour mod (src/hod/behaviour/bh_values.h), against the identity
// registry's own UUIDs. The calls that take them are tested with the engine (HoD Tools tools/hodproxy/tests/harness,
// suite "values"). Native, no SDK: run by tests/run_tests.cmd.
#include "../behaviour/bh_values.h"

#include <cstdio>
#include <set>
#include <string>

#include "../ids/uuid.h"

static int g_pass = 0, g_fail = 0;
#define CHECK(c, what) ((c) ? (void)++g_pass : (void)(++g_fail, std::printf("FAIL %s (line %d)\n", what, __LINE__)))

using hod::ids::Kind;
static std::string Off(Kind k, uint32_t n) { return hod::ids::Format(hod::ids::OfficialUuid(k, n)); }
static bool Table(uint32_t t[17]) {   // (the image's, as test_itemext.cpp)
  static const uint32_t k[17] = {0,    1,    41,   51,   551,  1551, 1651, 1851, 1861,
                                 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
  std::memcpy(t, k, sizeof k);
  return true;
}
static const char kMod[] = "11111111-2222-3333-4444-555555555555";
static int g_run = 0;

int main() {
  using namespace bhfork;
  ItemArg a;
  CHECK(!item_arg_of(60, &a), "no type table: no item");
  g_item_table = &Table;
  bool all = true;
  for (uint32_t id = 1; id <= 8330; id++) {   // every stock id: the game's own decode says the same
    uint32_t t[17];
    Table(t);
    const auto d = hod::items::Decode(t, id);
    uint32_t back = 0;
    all = all && item_arg_of(id, &a) && a.type == (int)d.type && a.index == d.index && item_of_index(a.type, a.index, &back) && back == id;
  }
  CHECK(all, "every stock item id");
  for (int type = 3; type <= 15; type++)
    for (uint32_t off : {0u, 1u, 70000u, hod::items::kExtMask}) {
      const uint32_t id = hod::items::kExtBase + (uint32_t(type) << hod::items::kExtShift) + off;
      uint32_t back = 0;
      all = all && item_arg_of(id, &a) && a.type == type && item_of_index(type, a.index, &back) && back == id &&
            wasm_is_item(wasm_of_item(id)) && wasm_item_id(wasm_of_item(id)) == id && !wasm_is_char(wasm_of_item(id));
    }
  CHECK(all, "extension ids of every type, the last one too");
  for (int32_t v : {0, 1, 51, 8330, 0x60F, 12, 15, -1, 0x00F00001, 0x11000000})
    all = all && !wasm_is_item(v) && !wasm_is_char(v);
  CHECK(all, "a bare number is no WebAssembly value");

  g_uuid_of_char = [](int id, char out[37]) {
    const std::string u = id <= 16 ? Off(Kind::Character, (uint32_t)id) : g_run && id == g_run ? kMod : "";
    if (u.empty()) return false;
    return std::memcpy(out, u.c_str(), 37), true;
  };
  g_char_official = [](const char* u) {
    for (uint32_t n = 1; n <= 16; n++)
      if ((n <= 11 || n == 16) && Off(Kind::Character, n) == u) return (int)n;
    return 0;
  };
  g_run_of_uuid = [](const char* u) { return g_run && !std::strcmp(u, kMod) ? g_run : -1; };
  CHECK(char_place_of_uuid(Off(Kind::Character, 3).c_str()) == 3 && char_place_of_id(3) == 3 && char_id_of_place(3) == 3, "an official character");
  const int p = char_place_of_uuid(kMod);
  CHECK(p == 17 && char_place_of_uuid(kMod) == 17 && char_id_of_place(17) == 0 && char_place_ok(17) && !char_place_ok(18), "a dormant character has a place and no number");
  g_run = 0x120;
  CHECK(char_id_of_place(p) == 0x120 && char_place_of_id(0x120) == p, "the same place with a run id");
  CHECK(char_place_of_id(0x121) == 0 && char_place_of_id(0) == 0 && char_place_of_id(-1) == 0 && char_place_of_id(17) == 0, "numbers no character has");
  std::set<int> places;
  for (int i = 0; i < 5000; i++) {   // (no cap: more than any fixed table the engine ever had)
    char u[37];
    std::snprintf(u, sizeof u, "99999999-0000-0000-0000-%012x", i);
    places.insert(char_place_of_uuid(u));
  }
  char u[37];
  CHECK(places.size() == 5000 && *places.begin() == 18 && char_uuid_of_place(18 + 4999, u) && !std::strcmp(u, "99999999-0000-0000-0000-000000001387"), "5000 characters");

  std::string text = "gamenames 1\n", why;
  std::set<std::string> names;
  for (int i = 1; i < 3000; i++) names.insert("weapon/sword-" + std::to_string(i) + " " + Off(Kind::Item, 50 + (uint32_t)i % 500));
  for (const auto& n : names) text += n + "\n";
  CHECK(game_names_parse(text.c_str(), text.size(), &why) || (std::printf("%s\n", why.c_str()), false), "3000 names parse");
  for (int i = 1; i < 3000; i++)
    all = all && game_name_uuid("weapon/sword-" + std::to_string(i), u) && Off(Kind::Item, 50 + (uint32_t)i % 500) == u;
  CHECK(all && !game_name_uuid("weapon/sword-0", u) && !game_name_uuid("", u) && !game_name_uuid("z", u), "every name is found, no other");
  std::printf("test_values: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
