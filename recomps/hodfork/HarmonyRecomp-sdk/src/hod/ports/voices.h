// openhod: the setting "Character voices" (harmony.character_voices; HoD Tools T-game-yoko-voice-distance,
// SOUND_DISTANCE_DESIGN.md): who hears the fighting lines of the playable characters, on this PC only.
//
//   default     as the game's own files have it: nothing here runs past one test (voices.cpp's two hooks)
//   local       every such line gets quieter with the distance
//   everywhere  every such line is as loud all over the map
//
// The game sets a sound's place once, at its start (sub_82591D70): left / right for all, and the distance, as one of five
// variables (one a camera zoom), which only a sound whose entry in its bank has the distance block goes by. Every line of a
// playable character in a stage, also of a mod's, is played by sub_82453960, which keeps the sound's handle and the
// character's place, through sub_82239218 (name, x, y). A script's line (hod.sound) goes through that one as well: it is a
// player's voice when the bank has it in the game's own group for those, Player_Voice. While the setting isn't "default":
// - everywhere: the line is started close to the listener, on the side it comes from (Beside). No order follows the game's own,
//   so there is no step of the engine between them in which the line could be faded;
// - local, for a line without the block: the sound's own volume (order 0x80000005, which the game has and never uses; the
//   sound engine takes it in any order), from the same curve a line with the block goes by. When the engine's 16 ms step falls
//   between the start and this order, that one step is as loud as before.
// Local leaves names, chat and call-outs alone, which the characters say to everybody, and a mod character's line without the
// block: its author wants everybody to hear it (the tools put the block in every other one).
#pragma once

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <iterator>
#include <string_view>

namespace hod::voices {

enum class Choice : int { kDefault, kLocal, kEverywhere };

inline Choice ChoiceOf(std::string_view text) {
  return text == "local" ? Choice::kLocal : text == "everywhere" ? Choice::kEverywhere : Choice::kDefault;
}

// A cue's name "VX_<tag>_<line>" or "VXJ_..."; both empty for another name.
struct Name {
  std::string_view tag, line;
};
inline Name Split(std::string_view cue) {
  const size_t pre = cue.substr(0, 4) == "VXJ_" ? 4 : cue.substr(0, 3) == "VX_" ? 3 : 0;
  const size_t bar = pre ? cue.find('_', pre) : std::string_view::npos;
  if (bar == std::string_view::npos || bar == pre || bar + 1 == cue.size()) return {};
  return {cue.substr(pre, bar - pre), cue.substr(bar + 1)};
}

inline bool Hex8(std::string_view s) {
  if (s.size() < 8) return false;
  for (size_t i = 0; i < 8; ++i)
    if (!((s[i] >= '0' && s[i] <= '9') || (s[i] >= 'A' && s[i] <= 'F'))) return false;
  return true;
}
// A mod character's voice: tag "C" + 8 hex digits, and the player's number (OPENHOD_CHAR_MODULES.md).
inline bool ModTag(std::string_view tag) {
  return tag.size() >= 9 && tag.size() <= 10 && tag[0] == 'C' && Hex8(tag.substr(1)) &&
         (tag.size() == 9 || (tag[9] >= '0' && tag[9] <= '9'));
}
// The bank of a mod character's own lines, which its script plays (HoD Tools hostparts.py: "K" + 8 hex digits).
inline bool ScriptTag(std::string_view tag) { return tag.size() == 9 && tag[0] == 'K' && Hex8(tag.substr(1)); }

// The lines said to everybody: without the distance block in the game's voice banks, but for a few of Soma, Richter and Julius
// (HoD Tools hostparts.py LOUD_RE), and the voice of Character Select.
inline bool ToEverybody(std::string_view line) {
  constexpr std::string_view kNames[] = {"ALCD", "CHAR", "CIMO", "HAMR", "MAHR", "JONA", "JULI",
                                         "MARI", "RICH", "SHAN", "SOMA", "YOKO", "SUBTITLE"};
  constexpr std::string_view kWhole[] = {"ANSWER_WAZA", "START_WAZA", "TITLE", "SELECT"};
  for (const auto w : kWhole)
    if (line == w) return true;
  if (line.size() == 7 && line.substr(0, 5) == "CHAT_") return true;
  if (!line.empty() && line.back() >= '0' && line.back() <= '9') line.remove_suffix(1);
  for (const auto n : kNames)
    if (line == n) return true;
  return false;
}

// The categories of DHD_Sound.xgs that make up Player_Voice: itself, Player1-6, Solo Player. (Enemies' voices: 20-22.)
inline bool PlayerVoice(int category) { return category >= 23 && category <= 30; }

// The volume in dB at a distance in pixels, against the one close by, for the game's zoom 7-11 (CameraMode_01_Small ...
// 05_All): the curves of DHD_Sound.xgs that the distance block names, straight lines between their points. The game goes along
// them by the distance to a listener who stands before the picture, as far as the zoom says (sub_82591D70).
inline float FadeDb(uint32_t zoom, float distance) {
  constexpr float kDepth[5] = {100, 500, 1000, 2000, 2000};
  struct Point {
    float at, db;
  };
  constexpr Point kCurves[5][3] = {{{220, 0}, {400, -5.87f}, {900, -95.87f}},     // (-0.13 at its first point)
                                   {{360, 0}, {650, -6}, {1600, -96}},
                                   {{1000, 0}, {1650, -7.14f}, {2500, -96}},
                                   {{2100, 0}, {3600, -4}, {4500, -96}},
                                   {{0, 0}, {2000, -1}, {3000, -4}}};            // (-4 at its first point)
  if (zoom < 7 || zoom > 11 || !(distance > 0)) return 0;
  const auto& c = kCurves[zoom - 7];
  const auto curve = [&c](float at) {
    if (at <= c[0].at) return 0.0f;
    for (size_t i = 1; i < std::size(c); ++i)
      if (at < c[i].at) return c[i - 1].db + (c[i].db - c[i - 1].db) * (at - c[i - 1].at) / (c[i].at - c[i - 1].at);
    return std::end(c)[-1].db;
  };
  const float depth = kDepth[zoom - 7];
  return curve(std::hypot(distance, depth)) - curve(depth);
}
inline float Gain(uint32_t zoom, float distance) {
  const float db = FadeDb(zoom, distance);
  return db <= -90 ? 0.0f : std::pow(10.0f, db / 20.0f);
}

// Where a line is started that everybody hears: at its own place while that is close to the listener, else as close, in the
// same direction. 200 px: less than 1 dB in every zoom.
struct Spot {
  int32_t x, y;
};
inline Spot Beside(int32_t x, int32_t y, float listener_x, float listener_y) {
  constexpr float kClose = 200;
  const float dx = static_cast<float>(x) - listener_x, dy = static_cast<float>(y) - listener_y, away = std::hypot(dx, dy);
  if (!(away > kClose) || !std::isfinite(away)) return {x, y};
  return {static_cast<int32_t>(listener_x + dx * kClose / away), static_cast<int32_t>(listener_y + dy * kClose / away)};
}

// A cue's sound, from the bank's .xsb as it stands in memory. byte(offset) reads it; only offsets the bank's own numbers give
// are read. has -1: the bank has no such cue (or isn't one that can be read).
struct Sound {
  int has = -1;       // 1: it has a curve (every one in the game's files that has any names the five of the distance); 0: none
  int category = -1;
};
template <typename Byte>
Sound FindSound(Byte byte, std::string_view cue) {
  const auto u16 = [&](uint32_t o) { return static_cast<uint32_t>(byte(o)) << 8 | byte(o + 1); };
  const auto u32 = [&](uint32_t o) { return u16(o) << 16 | u16(o + 2); };
  if (u32(0) != 0x4B424453) return {};  // "KBDS"
  const uint32_t simple = u16(0x13), complex = u16(0x15), count = simple + complex;
  const uint32_t simple_at = u32(0x22), complex_at = u32(0x26), index_at = u32(0x42);
  if (count == 0 || index_at == 0xFFFFFFFF) return {};
  for (uint32_t i = 0; i < count; ++i) {
    const uint32_t name = u32(index_at + 6 * i);
    size_t k = 0;
    while (k < cue.size() && byte(name + static_cast<uint32_t>(k)) == static_cast<uint8_t>(cue[k])) ++k;
    if (k != cue.size() || byte(name + static_cast<uint32_t>(k)) != 0) continue;
    const uint32_t at = i < simple ? simple_at + 5 * i : complex_at + 15 * (i - simple);
    if (i >= simple && !(byte(at) & 4)) return {};  // (a table of variations: no voice has one)
    const uint32_t sound = u32(at + 1);
    return {(byte(sound) & 0x0E) != 0, static_cast<int>(u16(sound + 1))};
  }
  return {};
}

// The setting as it is now (from any thread).
void SetChoice(std::string_view text);

}  // namespace hod::voices
