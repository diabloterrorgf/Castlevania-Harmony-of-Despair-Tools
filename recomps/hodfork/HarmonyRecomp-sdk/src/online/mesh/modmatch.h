// OpenHoD online: the game mods every player of a room must have (user, 2026-12-23: characters are free, every other mod that
// changes what others experience must be the same). The Mod Loader decides which those are and writes them at each start
// (HoD Tools tools/hodlib/modmatch.py, kinds\mod_match.txt); a joining player sends its list and the host compares.
//
// The file and what goes over the wire, UTF-8 with LF:
//   modmatch 1
//   <mod UUID, lower case> <16 hex digits>TAB<title>TAB<version>TAB<options JSON or nothing>      sorted by UUID, each once
// No mod that must match: no file, an empty text. The digits are a fingerprint of the mod's restricting parts and its options.
//
// It is each PC's own word: a changed client can send any list. Pure; unit-tested by src/online/tests/test_mesh.cpp.
#pragma once

#include <cstddef>
#include <map>
#include <string>
#include <string_view>
#include <vector>

#include "clean.h"

namespace online::mesh::modmatch {

// Of a whole list. A link takes messages up to 512 KB; the Mod Loader leaves options out before it gets here (MAX_TEXT there).
constexpr size_t kMaxText = 256 * 1024;
// A list the other PC sent that isn't one, or a hello without one: refused with this. Both under a close reason's 128 bytes.
inline constexpr char kBadList[] = "the list of your game mods could not be read";
inline constexpr char kDiffer[] = "your game mods are not the host's";

struct Mod {
  std::string print;  // 16 hex digits
  std::string title;  // cleaned, 60 characters at most; the UUID when nothing of it can be shown
};
using List = std::map<std::string, Mod>;  // by UUID

// False: not such a text (*out is empty then).
bool Parse(std::string_view text, List* out);

// Titles, each list in the order of the UUIDs.
struct Diff {
  std::vector<std::string> missing;  // the host has it on, the joiner hasn't
  std::vector<std::string> extra;    // the joiner has it on, the host hasn't
  std::vector<std::string> other;    // both have it, in another version or with other settings
  bool empty() const { return missing.empty() && extra.empty() && other.empty(); }
};
Diff Compare(const List& host, const List& joiner);

// "A, B, C (+4)": the first `most` titles.
std::string Names(const std::vector<std::string>& titles, size_t most = 4);

// The refusal in English, for the host's player or the joiner (Config::mods_text gives it in the player's language).
std::string English(const Diff& diff, bool for_host);

namespace detail {

inline constexpr std::string_view kHeader = "modmatch 1\n";
constexpr size_t kUuid = 36, kPrint = 16, kTitleChars = 60;

inline bool Hex(char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'); }

inline bool IsUuid(std::string_view s) {
  if (s.size() != kUuid) return false;
  for (size_t i = 0; i < s.size(); ++i) {
    const bool dash = i == 8 || i == 13 || i == 18 || i == 23;
    if (dash ? s[i] != '-' : !Hex(s[i])) return false;
  }
  return true;
}

inline bool ParseLine(std::string_view line, std::string* uuid, Mod* mod) {
  if (line.size() < kUuid + 1 + kPrint + 1 || line[kUuid] != ' ' || line[kUuid + 1 + kPrint] != '\t') return false;
  const std::string_view id = line.substr(0, kUuid), print = line.substr(kUuid + 1, kPrint);
  if (!IsUuid(id)) return false;
  for (char c : print)
    if (!Hex(c)) return false;
  const std::string_view rest = line.substr(kUuid + 1 + kPrint + 1);
  const size_t a = rest.find('\t'), b = a == rest.npos ? a : rest.find('\t', a + 1);
  if (b == rest.npos || rest.find('\t', b + 1) != rest.npos) return false;
  const std::string_view version = rest.substr(a + 1, b - a - 1);
  if (version.empty() || version.size() > 9) return false;
  for (char c : version)
    if (c < '0' || c > '9') return false;
  *uuid = std::string(id);
  mod->print = std::string(print);
  mod->title = CleanText(rest.substr(0, a), kTitleChars);
  if (mod->title.empty()) mod->title = *uuid;
  return true;
}

}  // namespace detail

inline bool Parse(std::string_view text, List* out) {
  out->clear();
  if (text.empty()) return true;
  if (text.size() > kMaxText || !text.starts_with(detail::kHeader) || text.back() != '\n') return false;
  text.remove_prefix(detail::kHeader.size());
  List list;
  while (!text.empty()) {
    const size_t end = text.find('\n');
    std::string uuid;
    Mod mod;
    if (!detail::ParseLine(text.substr(0, end), &uuid, &mod) || !list.emplace(std::move(uuid), std::move(mod)).second) return false;
    text.remove_prefix(end + 1);
  }
  *out = std::move(list);
  return true;
}

inline Diff Compare(const List& host, const List& joiner) {
  Diff d;
  for (const auto& [uuid, mod] : host) {
    const auto it = joiner.find(uuid);
    if (it == joiner.end()) d.missing.push_back(mod.title);
    else if (it->second.print != mod.print) d.other.push_back(mod.title);
  }
  for (const auto& [uuid, mod] : joiner)
    if (!host.count(uuid)) d.extra.push_back(mod.title);
  return d;
}

inline std::string Names(const std::vector<std::string>& titles, size_t most) {
  std::string out;
  for (size_t i = 0; i < titles.size() && i < most; ++i) out += (i ? ", " : "") + titles[i];
  if (titles.size() > most) out += " (+" + std::to_string(titles.size() - most) + ")";
  return out;
}

inline std::string English(const Diff& diff, bool for_host) {
  std::string out = for_host ? "their game mods are not yours." : "Your game mods are not the host's.";
  const auto add = [&](const char* what, const std::vector<std::string>& titles) {
    if (!titles.empty()) out += std::string(" ") + what + ": " + Names(titles) + ".";
  };
  add(for_host ? "They need" : "Turn on", diff.missing);
  add(for_host ? "They must turn off" : "Turn off", diff.extra);
  add("Another version or other settings", diff.other);
  return out;
}

}  // namespace online::mesh::modmatch
