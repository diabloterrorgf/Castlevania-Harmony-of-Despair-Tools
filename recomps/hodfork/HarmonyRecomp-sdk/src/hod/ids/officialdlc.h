// OpenHoD: the game's 13 DLC packages, known by what is in them and never by a file's or folder's name: a player may have
// renamed them (B-online-renamed-dlc-refused). The same table is in HoD Tools, tools/hodlib/officialdlc.py.
// Pure (the standard library only): the online mesh and its tests use it without the game. Tests: src/hod/tests/test_ids.cpp.
#pragma once

#include <algorithm>
#include <cstdint>
#include <iterator>
#include <string>
#include <string_view>
#include <vector>

namespace hod::ids {

struct OfficialDlc {
  uint32_t number;    // the game's package number (000info\package<number>.dat)
  const char* title;  // its name in the console's shop
  const char* root;   // the package file's top hash (20 bytes at 0x381 of its header): stands for the whole content
  const char* name;   // the package file's own name, and so its folder's
  const char* mark;   // a file that only this DLC has, in lower case: an unpacked package has no hash any more
};

inline constexpr OfficialDlc kOfficialDlc[] = {
    {1, "Pyramid Map Pack", "427aceafe18e303bce17861b4d3871094c505948", "36DA9EF296B35F21C2470D71D9A21F5F8DFC6DDE58",
     "data/arc/stage00_04_bg.arc"},
    {2, "One Who is Many", "d8a3ff0e4deaf4e5ce3a051bdbe7dbc883427398", "9CF520072EB8FA1F1BFFAE7F2C4CC375043CDA9658",
     "dll/enemy/dll_region.dll"},
    {3, "Lord of Flies", "c2bd493d0cb2b6a00d912d21b1079ff56bdf0336", "8DB70085912C5829AC27A086CB48D8B39E2744FA58",
     "dll/enemy/dll_psbeel.dll"},
    {4, "Origins", "3df76e6b7f7a85e3406a319b6e00d6ae74bd5ca6", "B7ED140B15B0633AF9A9CDC03BA3FCDCAE40188D58",
     "dll/enemy/dll_fcbigbat.dll"},
    {7, "Legend of Fuma", "dd7c6494e03d00387bc0a7b086e211f3915cb908", "E939382FFF0128B6E9FBA68C8F1BDB186EA8ABA758",
     "dll/enemy/dll_fudokugan.dll"},
    {11, "Julius Belmont", "5062861a510f5d5b0bdf855b44f8e0c7259a2ce9", "6B3288174B104C3F6DAB3745EFD926FAE1633C9158",
     "data/player/dlljulius.dll"},
    {12, "Maria Renard", "bd2cdbfeb4ea389e180981629651b3a9ba8d02ac", "7BCC4D1584357909C3590FD2CF556CB5C461841758",
     "data/player/dllmaria.dll"},
    {13, "Richter Belmont", "a4dd3376c535471655a9dfbd24f44ae5fb116a49", "790C6B622EF79C9F915DE7B07A9689061C04592858",
     "data/player/dllrichter.dll"},
    {14, "Yoko Belnades", "be4c5df18ccbc6b76e11423377f102af43078165", "8DCC2DA228A8A90B6779B50577552677467E899A58",
     "data/player/dllyoko.dll"},
    {15, "Simon Belmont", "b7c8d1097470476a73263bb7e17d66c09d819a8b", "2DFBA40020122B64483033DAAF9ABDCA3D88E1CB58",
     "data/player/dllsimon.dll"},
    {16, "Getsu Fuma", "9df73fe41c63edf9b8f9a0fc6484542d0939ec79", "4409D8560E8F59DEDB448006A29C59A848CD5EE358",
     "data/player/dllfuma.dll"},
    {28, "Music Pack 1", "5c9727f0ee8d266d608678d20475264e159fabb1", "F8DC444EBF6B95EF7B512EBEF08166CF19BE00C058",
     "data/sound/bgm_dlc01_05.xwb"},
    {29, "Music Pack 2", "0bec2129925475302d262a7bd0f111d40a2eb8bd", "EFF0D697C13160626B286CDB8845F984F0E3A8C558",
     "data/sound/bgm_dlc3_01.xwb"},
};

// The DLC that bring a character and nothing else: his module, pictures, voices, and the weapons, shots and subweapons he starts
// with (looked at file by file, 2026-12-24: no stage, no enemy, no enemy table). Two players may differ in these: whoever hasn't
// got one sees another character in its place (chars/notinstalled.h; user, 2026-12-24).
struct CharacterDlc {
  uint32_t number;        // the package
  uint32_t character;     // the character's id
  uint32_t items[4];      // the item ids that only its tables have (0: none)
};
inline constexpr CharacterDlc kCharacterDlc[] = {
    {11, 4, {}}, {12, 9, {}}, {13, 5, {}}, {14, 8, {}}, {15, 10, {194}}, {16, 11, {195, 1568, 1569, 1570}},
};
// The DLC that bring songs and nothing else (looked at file by file, 2026-12-25: ten songs with their titles; no official stage plays
// one). The game picks its music from each player's own save and sends no pick, and its music options put a saved pick that isn't
// here back to the stage's own song (823F27A8): two players may differ in these too (user, 2026-12-25).
inline constexpr uint32_t kMusicDlc[] = {28, 29};
inline const CharacterDlc* CharacterDlcOfNumber(uint32_t number) {
  for (const CharacterDlc& d : kCharacterDlc)
    if (d.number == number) return &d;
  return nullptr;
}
inline const CharacterDlc* CharacterDlcOf(uint32_t character) {
  for (const CharacterDlc& d : kCharacterDlc)
    if (d.character == character) return &d;
  return nullptr;
}
inline const CharacterDlc* CharacterDlcOfItem(uint32_t item) {
  for (const CharacterDlc& d : kCharacterDlc)
    for (const uint32_t i : d.items)
      if (i && i == item) return &d;
  return nullptr;
}

// The runtime keeps this many bytes of a package's name, and cuts the rest: a folder with a longer name can't be opened, and what
// is asked of it is done to the folder with the cut name.
inline constexpr size_t kContentNameMax = 42;

inline const OfficialDlc* OfficialDlcOfNumber(uint32_t number) {
  const auto* it = std::find_if(std::begin(kOfficialDlc), std::end(kOfficialDlc),
                                [&](const OfficialDlc& d) { return d.number == number; });
  return it == std::end(kOfficialDlc) ? nullptr : it;
}

// root: the 20 bytes at kRootOffset of a package file's header.
inline constexpr size_t kRootOffset = 0x381, kRootBytes = 20;
inline std::string HexOf(const uint8_t* bytes, size_t n) {
  std::string out;
  for (size_t i = 0; i < n; ++i) out += "0123456789abcdef"[bytes[i] >> 4], out += "0123456789abcdef"[bytes[i] & 15];
  return out;
}
inline const OfficialDlc* OfficialDlcOfRoot(std::string_view hex) {
  const auto* it = std::find_if(std::begin(kOfficialDlc), std::end(kOfficialDlc),
                                [&](const OfficialDlc& d) { return hex == d.root; });
  return it == std::end(kOfficialDlc) ? nullptr : it;
}

// A set of DLC as one text for the online join check: its numbers in order, each once ("1,2,11").
inline std::string DlcSetText(std::vector<uint32_t> numbers) {
  std::sort(numbers.begin(), numbers.end());
  numbers.erase(std::unique(numbers.begin(), numbers.end()), numbers.end());
  std::string out;
  for (const uint32_t n : numbers) out += (out.empty() ? "" : ",") + std::to_string(n);
  return out;
}

// What of a set (DlcSetText) must be the same for two players: all but the character and music DLC. What is no number stays as it is.
inline std::string DlcToMatch(std::string_view set) {
  std::string out;
  while (!set.empty()) {
    const size_t end = std::min(set.find(','), set.size());
    const std::string_view one = set.substr(0, end);
    const bool character = std::any_of(std::begin(kCharacterDlc), std::end(kCharacterDlc),
                                       [&](const CharacterDlc& d) { return one == std::to_string(d.number); });
    const bool music = std::any_of(std::begin(kMusicDlc), std::end(kMusicDlc), [&](uint32_t n) { return one == std::to_string(n); });
    if (!character && !music) out += (out.empty() ? "" : ",") + std::string(one);
    set.remove_prefix(std::min(end + 1, set.size()));
  }
  return out;
}

// The titles of what set `a` has and set `b` hasn't (both DlcSetText). A number that isn't in the table (what another PC sent
// can hold anything) is named by itself; what is no number is left out.
inline std::string DlcTitlesMissing(std::string_view a, std::string_view b) {
  const auto numbers = [](std::string_view s) {
    std::vector<uint32_t> out;
    while (!s.empty()) {
      const size_t end = std::min(s.find(','), s.size());
      uint32_t n = 0;
      bool good = end != 0 && end <= 9;
      for (const char c : s.substr(0, end)) good = good && c >= '0' && c <= '9', n = n * 10 + static_cast<uint32_t>(c - '0');
      if (good) out.push_back(n);
      s.remove_prefix(std::min(end + 1, s.size()));
    }
    return out;
  };
  const auto others = numbers(b);
  std::string out;
  for (const uint32_t n : numbers(a)) {
    if (std::find(others.begin(), others.end(), n) != others.end()) continue;
    const OfficialDlc* d = OfficialDlcOfNumber(n);
    out += (out.empty() ? "" : ", ") + (d ? std::string(d->title) : "DLC " + std::to_string(n));
  }
  return out;
}

}  // namespace hod::ids
