// OpenHoD: per-copy and capacity options (options.h).
#include "options.h"

#include "../names.h"

#include <cstdio>
#include <fstream>
#include <system_error>

namespace hod {

namespace {

std::string U8(const std::filesystem::path& p) {
  const auto s = p.u8string();
  return std::string(s.begin(), s.end());
}

std::string Clip(const std::string& v) { return v.size() > 63 ? std::string("(too long)") : v; }

std::string TrimEnds(std::string s) {
  const auto b = s.find_first_not_of(" \t\r\n");
  if (b == std::string::npos) return {};
  const auto e = s.find_last_not_of(" \t\r\n");
  return s.substr(b, e - b + 1);
}

// F3's heap-size options, gone since heap-grow (the heaps grow in source): an old line or variable is accepted and
// ignored, with one log line.
void IgnoredHeapOption(const std::filesystem::path& exe_dir, const GetEnv& get_env, const char* env, const char* key,
                       const char* what, std::vector<std::string>* log) {
  if (ReadCopyOption(exe_dir, get_env, env, key).empty()) return;
  log->push_back(std::string(what) + ": " + key + " ignored (the heap grows by itself on this build)");
}

}  // namespace

std::string ReadCopyOption(const std::filesystem::path& exe_dir, const GetEnv& get_env, const char* env,
                           const char* key) {
  std::string v = get_env(env);
  if (!v.empty()) return Clip(v);
  std::ifstream f(exe_dir / "hodmods" / "copy.txt", std::ios::binary);
  if (!f) return {};
  std::string line;
  const std::string k(key);
  bool first = true;
  while (std::getline(f, line)) {
    if (first && line.size() >= 3 && static_cast<unsigned char>(line[0]) == 0xEF &&
        static_cast<unsigned char>(line[1]) == 0xBB && static_cast<unsigned char>(line[2]) == 0xBF) {
      line.erase(0, 3);
    }
    first = false;
    if (const auto hash = line.find('#'); hash != std::string::npos) line.erase(hash);
    size_t p = line.find_first_not_of(" \t");
    if (p == std::string::npos) continue;
    if (line.compare(p, k.size(), k) != 0) continue;
    p += k.size();
    if (p >= line.size() || (line[p] != ' ' && line[p] != '\t')) continue;
    return Clip(TrimEnds(line.substr(p)));
  }
  return {};
}

long CopyNumber(const std::string& s) {
  size_t i = 0;
  while (i < s.size() && (s[i] == ' ' || s[i] == '\t')) ++i;
  long v = 0;
  int digits = 0;
  for (; i < s.size() && s[i] >= '0' && s[i] <= '9'; ++i) {
    v = v * 10 + (s[i] - '0');
    if (++digits > 5) return -1;
  }
  while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\r' || s[i] == '\n')) ++i;
  return (i < s.size() || !digits) ? -1 : v;
}

bool AudioEndpointId(const std::string& s) {
  static const std::string kHead = "{0.0.0.00000000}.{";
  if (s.size() != kHead.size() + 37 || s.compare(0, kHead.size(), kHead) != 0 || s.back() != '}') return false;
  for (size_t i = 0; i < 36; ++i) {
    const char c = s[kHead.size() + i];
    const bool dash = i == 8 || i == 13 || i == 18 || i == 23;
    const bool hex = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
    if (dash ? c != '-' : !hex) return false;
  }
  return true;
}

CopyOptions ReadCopyOptions(const std::filesystem::path& exe_dir, const GetEnv& get_env) {
  CopyOptions o;
  if (std::string t = ReadCopyOption(exe_dir, get_env, "HOD_GAME_PORT", "game_port"); !t.empty()) {
    const long v = CopyNumber(t);
    if (v == 0 || (v >= 1024 && v <= 65535)) {
      o.game_port = static_cast<int>(v);
      o.log.push_back(v ? "gameport: on (the game socket's port 49000 binds " + std::to_string(v) +
                              "; online rooms only, LAN play can't reach this copy)"
                        : std::string("gameport: on (the game socket's port 49000 binds any free port; online rooms "
                                      "only, LAN play can't reach this copy)"));
    } else {
      o.log.push_back("gameport: off (bad value \"" + t + "\": a port 1024-65535, or 0 for any free port)");
    }
  }
  if (std::string t = ReadCopyOption(exe_dir, get_env, "HOD_INSTANCE", "instance"); !t.empty()) {
    const long v = CopyNumber(t);
    if (v >= 1 && v <= 6) {
      o.instance = static_cast<int>(v);
      o.log.push_back("instance: " + std::to_string(v) + " (the window title ends with \" - Instance " +
                      std::to_string(v) + "\")");
    } else {
      o.log.push_back("instance: title off (bad value \"" + t + "\": 1-6)");
    }
  }
  if (std::string t = get_env("HOD_INSTANCE_DIR"); !t.empty()) {
    const std::filesystem::path dir(std::u8string(t.begin(), t.end()));  // (GetEnv gives UTF-8)
    std::error_code ec;
    const std::filesystem::path file = harmony::names::SettingsIn(dir);
    if (std::filesystem::is_regular_file(file, ec)) {
      o.instance_settings = file;
      o.log.push_back("instance: settings file -> " + U8(file));
    } else {
      o.log.push_back("instance: settings file off (" + U8(file) +
                      " is not there: the launcher writes it)");
    }
  }
  IgnoredHeapOption(exe_dir, get_env, "HOD_SOUND_HEAP_MIB", "sound_heap_mib", "sound heap", &o.log);
  IgnoredHeapOption(exe_dir, get_env, "HOD_OBJECT_HEAP_MIB", "object_heap_mib", "object heap", &o.log);
  if (std::string t = ReadCopyOption(exe_dir, get_env, "HOD_AUDIO_DEVICE", "audio_device"); !t.empty()) {
    if (t == "default" || t == "Default" || t == "DEFAULT") {
      o.audio_default = true;
      o.log.push_back("audio: the system's default output (as asked)");
    } else if (AudioEndpointId(t)) {
      o.audio_device = t;
      o.log.push_back("audio: on (this copy's sound goes to " + t +
                      "; the system's default output if that device is not there)");
    } else {
      o.log.push_back("audio: off (bad device id \"" + t + "\": {0.0.0.00000000}.{guid} of an output device)");
    }
  }
  return o;
}

}  // namespace hod
