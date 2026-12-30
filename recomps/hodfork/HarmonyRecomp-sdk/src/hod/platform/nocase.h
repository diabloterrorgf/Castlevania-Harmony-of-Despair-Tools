// openhod: a file found by a path in any case, as Windows and the Xbox 360 find it. The game and mod authors spell one
// file's path in several ways ("data/enemy/P_Wpa9.opd", "p_wpa9.opd"); Linux and Android keep the two apart.
#pragma once

#include <filesystem>
#include <string>
#include <system_error>
#include <vector>

namespace hod::platform {

// `path` (UTF-8, with / or \ between its parts) under `root`, each part as it is spelled when `exists` says so, else in
// the case `names` (folder -> the names in it) has it; of several, the first in byte order. A part that isn't there in
// any case stays as it is spelled. ASCII letters only, as the game's own names are.
template <class Exists, class Names>
std::filesystem::path FindNoCase(std::filesystem::path root, const std::string& path, const Exists& exists,
                                 const Names& names) {
  const auto lower = [](std::string s) {
    for (char& c : s) {
      if (c >= 'A' && c <= 'Z') c = static_cast<char>(c + 32);
    }
    return s;
  };
  const auto utf8 = [](const std::string& s) { return std::u8string(s.begin(), s.end()); };
  for (size_t at = 0; at <= path.size();) {
    size_t end = path.find_first_of("/\\", at);
    if (end == std::string::npos) end = path.size();
    std::string part = path.substr(at, end - at);
    at = end + 1;
    if (part.empty()) continue;
    if (part != "." && part != ".." && !exists(root / utf8(part))) {
      const std::string want = lower(part);
      std::string best;
      for (const std::string& n : names(root)) {
        if (lower(n) == want && (best.empty() || n < best)) best = n;
      }
      if (!best.empty()) part = best;
    }
    root /= utf8(part);
  }
  return root;
}

// The same on this system's files. On Windows the system ignores case itself: the path as it is spelled.
inline std::filesystem::path FindFileNoCase(const std::filesystem::path& root, const std::string& path) {
#if defined(_WIN32)
  return root / std::u8string(path.begin(), path.end());
#else
  return FindNoCase(
      root, path,
      [](const std::filesystem::path& p) {
        std::error_code ec;
        return std::filesystem::exists(p, ec);
      },
      [](const std::filesystem::path& dir) {
        std::vector<std::string> out;
        std::error_code ec;
        for (std::filesystem::directory_iterator it(dir, ec), end; !ec && it != end; it.increment(ec)) {
          const auto n = it->path().filename().u8string();
          out.emplace_back(n.begin(), n.end());
        }
        return out;
      });
#endif
}

}  // namespace hod::platform
