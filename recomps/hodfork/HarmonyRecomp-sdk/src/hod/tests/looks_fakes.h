// The game side of the looks (src/hod/chars/looks_game.h) for the tests of the ports that draw them: characters have the
// UUID Uuid100(id), this PC's look is g_local, and the guest path of a look's body is written at g_path_at once per file.
// Include once in a test that links chars/looks.cpp, chars/looks_stage.cpp, ids/uuid.cpp and ids/json_min.cpp.
#pragma once

#include <cstdio>
#include <cstring>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "../chars/looks_game.h"
#include "../chars/looks_stage.h"
#include "../chars/palette_game.h"

namespace looks_fakes {

namespace lk = hod::chars::looks;

inline std::shared_ptr<const lk::Look> g_local;  // what LocalLook answers
inline uint32_t g_path_at = 0;                    // guest memory for the paths (0: no path can be made)
inline std::map<std::pair<uint8_t*, std::string>, uint32_t> g_paths;

inline lk::Uuid UuidN(uint32_t n) {
  lk::Uuid u{};
  u.b[0] = 1;
  for (int i = 0; i < 4; ++i) u.b[12 + i] = uint8_t(n >> (24 - 8 * i));
  return u;
}
inline lk::Uuid Uuid100(uint32_t character) { return UuidN(100 + character); }

// Look n (1 and up) of a character
inline lk::Look Make(uint32_t n, uint32_t character, uint8_t color) {
  lk::Look l;
  l.uuid = UuidN(0x10000 + n);
  l.character = Uuid100(character);
  l.name = "look " + std::to_string(n);
  l.base = color;
  l.package = 3;
  l.body = "data/opd/player/l/look" + std::to_string(n) + ".opd";
  return l;
}
inline std::string PathOf(const lk::Look& l) { return "package03:" + l.body; }

// The memory the paths are written to, for a new guest memory
inline void PathsAt(uint32_t at) {
  g_paths.clear();
  g_path_at = at;
}

inline void Install(std::vector<lk::Look> v) {
  std::vector<std::string> log;
  lk::Publish(std::make_shared<const lk::List>(std::move(v), &log));
}
// A custom palette's look (palette_game.h): its weapons' copies are "weapons/<file>", its body by LatePath "late/<slot>".
inline std::string g_follows = "p_wp39.opd";  // the only weapon file that follows the costume
inline lk::Uuid CustomN(uint32_t n) {
  lk::Uuid u = UuidN(n);
  u.b[6] = 0x80, u.b[8] = 0x80;
  return u;
}

// Nothing installed, nobody wears anything
inline void Reset() {
  lk::Publish(nullptr);
  lk::ClearMembers();
  lk::ClearPlayers();
  g_local = nullptr;
}

}  // namespace looks_fakes

namespace hod::chars::looks {

bool CharacterUuid(uint32_t id, Uuid* out) {
  *out = looks_fakes::Uuid100(id);
  return true;
}
std::shared_ptr<const Look> LocalLook(uint8_t*) { return looks_fakes::g_local; }
uint32_t GuestPath(uint8_t* base, uint32_t package, const std::string& file) {
  using namespace looks_fakes;
  if (!g_path_at) return 0;
  uint32_t& at = g_paths[{base, file}];
  if (!at) {
    char drive[24];
    std::snprintf(drive, sizeof drive, "package%02u:", package);
    const std::string path = drive + file;
    at = g_path_at;
    g_path_at += uint32_t(path.size() + 16) & ~15u;
    std::memcpy(base + at, path.c_str(), path.size() + 1);
  }
  return at;
}
uint32_t GuestPath(uint8_t* base, const Look& l) { return GuestPath(base, l.package, l.body); }

}  // namespace hod::chars::looks

namespace hod::chars::palette {

uint32_t WeaponPath(uint8_t* base, const Uuid&, const std::string& art) {
  const std::string file = art.substr(art.rfind('/') + 1);
  return file == looks_fakes::g_follows ? looks::GuestPath(base, 1, "weapons/" + file) : 0;
}
uint32_t LatePath(uint8_t* base, uint32_t slot, const Uuid&, uint8_t) {
  return looks::GuestPath(base, 2, "late/" + std::to_string(slot));
}

}  // namespace hod::chars::palette
