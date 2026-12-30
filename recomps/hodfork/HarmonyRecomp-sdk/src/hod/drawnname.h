// openhod: a player's name as the game draws it (T-recomp-fork-drawn-names). Only for the screen: the name itself stays as
// it is in the room, the logs, the Mod Loader and wherever Windows draws it.
//
// - Letters that no menu font has are left out; when nothing readable is left, the player is called "Player N", N being the
//   place in the room, in this PC's language. A name the fonts can draw stays as it is.
// - A name has kDrawnBytes bytes at most (the game's buffers hold 16 with the end), cut at a whole letter.
// - The players' cards (the lobby, the menu book) and the list of rooms draw a name from a picture of 62 letters of their own,
//   0-9, A-Z and a-z (sub_823DAE98); every other letter is a gap there. Their names are put into those letters (OnCard).
//   Elsewhere ("... has left the room") the menus' fonts draw the name.
// The rules here are pure; what the fonts have, the place and the game's own calls: ports/drawnname_game.cpp.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>

namespace hod::drawnname {

inline constexpr size_t kDrawnBytes = 15;

// `s` cut to at most `bytes` bytes, never inside a letter.
inline std::string CutAt(std::string_view s, size_t bytes) {
  size_t end = s.size();
  if (end > bytes)
    for (end = bytes; end && (static_cast<uint8_t>(s[end]) & 0xC0) == 0x80;) --end;
  return std::string(s.substr(0, end));
}

// The letter at the start of `s`, which isn't empty: its bytes (1 when they make no letter) and its number (0 then).
struct Letter {
  size_t bytes = 1;
  uint32_t code = 0;
};
inline Letter FirstLetter(std::string_view s) {
  const uint8_t b = static_cast<uint8_t>(s[0]);
  if (b < 0x80) return {1, b};
  const size_t n = b >= 0xC2 && b < 0xE0 ? 2 : b >= 0xE0 && b < 0xF0 ? 3 : b >= 0xF0 && b < 0xF5 ? 4 : 0;
  if (n == 0 || n > s.size()) return {};
  uint32_t c = b & (0x7Fu >> n);
  for (size_t k = 1; k < n; ++k) {
    if ((static_cast<uint8_t>(s[k]) & 0xC0) != 0x80) return {};
    c = c << 6 | (static_cast<uint8_t>(s[k]) & 0x3Fu);
  }
  return {n, c};
}

// The name as drawn. has(code): whether the fonts have the letter; player(): "Player N", asked only when it is needed.
// An empty name stays empty: there is no player.
template <typename Has, typename Player>
std::string Drawn(std::string_view name, Has has, Player player) {
  if (name.empty()) return {};
  std::string out;
  bool left_out = false, readable = false, letter = false;
  for (size_t i = 0; i < name.size();) {
    const auto [n, c] = FirstLetter(name.substr(i));
    const bool space = c == ' ' || c == 0xA0 || c == 0x3000;
    if (c == ' ' || (c > 0x20 && has(c))) {
      out.append(name.substr(i, n));
      readable = readable || !space;
      letter = letter || (!space && (c >= 0x80 || (c >= '0' && c <= '9') || ((c | 0x20) >= 'a' && (c | 0x20) <= 'z')));
    } else {
      left_out = true;
    }
    i += n;
  }
  // (what is left of a name that lost letters has to have one: "()" says nothing about who it is)
  if (!readable || (left_out && !letter)) return CutAt(player(), kDrawnBytes);
  if (left_out) {  // the spaces around what went
    const size_t from = out.find_first_not_of(' ');
    out = out.substr(from, out.find_last_not_of(' ') + 1 - from);
  }
  return CutAt(out, kDrawnBytes);
}

constexpr bool CardLetter(uint32_t c) {
  return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z');
}

// A letter in the cards' letters: an accented Latin one is its plain letter, a wide one (U+FF21) the usual one; empty: it has none.
// Never more bytes than the letter itself.
inline std::string Plain(uint32_t c) {
  if (c >= 0xFF01 && c <= 0xFF5E) c -= 0xFEE0;
  if (c < 0x80) return CardLetter(c) ? std::string(1, static_cast<char>(c)) : std::string();
  switch (c) {
    case 0xC6: return "AE";
    case 0xDE: return "Th";
    case 0xDF: return "ss";
    case 0xE6: return "ae";
    case 0xFE: return "th";
    case 0x132: return "IJ";
    case 0x133: return "ij";
    case 0x152: return "OE";
    case 0x153: return "oe";
    case 0x218: return "S";
    case 0x219: return "s";
    case 0x21A: return "T";
    case 0x21B: return "t";
  }
  static constexpr std::string_view kFromC0 =  // U+00C0 to U+017F, 32 a line
      "AAAAAA.CEEEEIIIIDNOOOOO.OUUUUY.."
      "aaaaaa.ceeeeiiiidnooooo.ouuuuy.y"
      "AaAaAaCcCcCcCcDdDdEeEeEeEeEeGgGg"
      "GgGgHhHhIiIiIiIiIi..JjKkkLlLlLlL"
      "lLlNnNnNnnNnOoOoOo..RrRrRrSsSsSs"
      "SsTtTtTtUuUuUuUuUuUuWwYyYZzZzZzs";
  static_assert(kFromC0.size() == 0x180 - 0xC0);
  if (c < 0xC0 || c >= 0x180 || kFromC0[c - 0xC0] == '.') return {};
  return std::string(1, kFromC0[c - 0xC0]);
}

// The name as a player's card and the list of rooms draw it. ASCII stays as it is (its signs are gaps, as in the game); other
// letters are plain ones or left out. A name with no letter for the cards, or with only one after others were left out ("7" of a
// name of Japanese letters and a 7), is player().
template <typename Player>
std::string OnCard(std::string_view name, Player player) {
  if (name.empty()) return {};
  std::string out;
  bool left_out = false;
  size_t letters = 0;
  for (size_t i = 0; i < name.size();) {
    const auto [n, c] = FirstLetter(name.substr(i));
    const std::string plain = c > 0x20 && c < 0x7F ? std::string(1, static_cast<char>(c)) : Plain(c);
    if (c == ' ' || c == 0xA0 || c == 0x3000)
      out += ' ';
    else if (plain.empty())
      left_out = true;
    out += plain;
    for (const char l : plain) letters += CardLetter(static_cast<uint8_t>(l));
    i += n;
  }
  if (letters == 0 || (left_out && letters == 1)) return CutAt(player(), kDrawnBytes);
  if (left_out) {  // the gaps around what went
    size_t from = 0, to = out.size();
    while (!CardLetter(static_cast<uint8_t>(out[from]))) ++from;
    while (!CardLetter(static_cast<uint8_t>(out[to - 1]))) --to;
    out = out.substr(from, to - from);
  }
  return CutAt(out, kDrawnBytes);
}

// While one lives, the names this thread asks the game for (sub_82441CB0) are for the players' cards.
class CardNames {
 public:
  CardNames() { ++t_cards; }
  ~CardNames() { --t_cards; }
  CardNames(const CardNames&) = delete;
  CardNames& operator=(const CardNames&) = delete;
  static bool Now() { return t_cards != 0; }

 private:
  static inline thread_local int t_cards = 0;
};

// The name of the room's `place`-th player (from 1) as the list of rooms draws it (drawnname_game.cpp). Any thread.
std::string OfPlayer(std::string_view name, int place);

}  // namespace hod::drawnname
