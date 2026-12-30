// OpenHoD: extra game modules from hodmods\modules.txt (modules.h). The rules are the proxy's read_modules.
#include "modules.h"

#include <cstdio>
#include <fstream>
#include <map>
#include <sstream>

#include "platform/longpaths.h"
#include "slots.h"

namespace hod::modules {

namespace fs = std::filesystem;

namespace {

bool EqualNoCase(const std::string& a, const std::string& b) {
  if (a.size() != b.size()) return false;
  for (size_t i = 0; i < a.size(); ++i) {
    char x = a[i], y = b[i];
    if (x >= 'A' && x <= 'Z') x = static_cast<char>(x + 32);
    if (y >= 'A' && y <= 'Z') y = static_cast<char>(y + 32);
    if (x != y) return false;
  }
  return true;
}

std::string Hex8(uint32_t v) {
  char b[16];
  std::snprintf(b, sizeof b, "%08X", v);
  return b;
}

// A player module image's line (dllh<template> / dllc<TAG>): *pe_name and *owner set when `g` is one.
bool PlayerImage(const std::string& g, std::string* pe_name, std::string* owner) {
  static const std::string kDir = "data/player/";
  if (g.size() < kDir.size() + 9 || g.compare(0, kDir.size(), kDir) || g.compare(g.size() - 4, 4, ".dll")) return false;
  const std::string file = g.substr(kDir.size());  // dllh<name>.dll / dllc<TAG>.dll
  const std::string mid = file.substr(4, file.size() - 8);
  if (!file.compare(0, 4, "dllh")) {
    for (const char* t : kTemplates) {
      if (mid == t) {
        *pe_name = file, *owner = "tmpl:" + mid;
        return true;
      }
    }
    return false;
  }
  if (!file.compare(0, 4, "dllc") && mid.size() == 8) {
    for (char c : mid) {
      if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))) return false;
    }
    std::string tag = mid;
    for (char& c : tag) {
      if (c >= 'a' && c <= 'f') c = static_cast<char>(c - 32);
    }
    *pe_name = file, *owner = "own:" + tag;
    return true;
  }
  return false;
}

// "0x" + 8 hex digits naming one of the player slot bases.
bool ParsePlayerSlot(const std::string& s, uint32_t* out) {
  if (s.size() != 10 || s[0] != '0' || (s[1] != 'x' && s[1] != 'X')) return false;
  uint32_t v = 0;
  for (size_t i = 2; i < 10; ++i) {
    const char c = s[i];
    const int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
    if (d < 0) return false;
    v = v << 4 | static_cast<uint32_t>(d);
  }
  if (slots::PlayerIndexOf(v) < 0) return false;
  *out = v;
  return true;
}

// How the host libraries are named, from the SDK library's own name: "rexkernel.dll" or "librexkernel.so".
struct LibraryNames {
  std::string prefix, suffix;
  char slash = '\\';

  explicit LibraryNames(const std::string& runtime) {
    const size_t dot = runtime.find_last_of('.');
    if (dot != std::string::npos) suffix = runtime.substr(dot);
    if (EqualNoCase(suffix, ".dll")) return;
    if (!runtime.compare(0, 3, "lib")) prefix = "lib";
    slash = '/';
  }
  // The library of the module whose PE name is `pe` (<name>.dll), as its line names it.
  std::string File(const std::string& pe) const {
    return std::string("modules") + slash + prefix + "harmonyrecomp_" + pe.substr(0, pe.size() - 4) + suffix;
  }
  // `path` as the SDK loads it: it adds the prefix and the suffix itself.
  std::string Loadable(std::string path) const {
    if (path.size() > suffix.size() && EqualNoCase(path.substr(path.size() - suffix.size()), suffix)) {
      path.resize(path.size() - suffix.size());
    }
    const size_t at = path.find_last_of("/\\") + 1;  // (none: 0)
    if (!path.compare(at, prefix.size(), prefix)) path.erase(at, prefix.size());
    return path;
  }
};

}  // namespace

List Read(const fs::path& exe_dir, const Runtime& runtime, const ExeRegisters& exe_registers, const Exists& exists) {
  List out;
  const LibraryNames names(runtime.name);
  std::ifstream f(exe_dir / "hodmods" / "modules.txt", std::ios::binary);
  if (!f) {
    out.log.push_back("modules: no hodmods\\modules.txt (nothing to add)");
    return out;
  }
  out.present = true;
  {
    std::string marks;
    for (const char* m : kMarks) marks += (marks.empty() ? "" : ", ") + std::string(m);
    out.log.push_back("modules: extra lists: " + marks);
  }
  const std::string running =
      runtime.name + " " +
      (runtime.id.empty() ? Hex8(runtime.time_stamp) + " " + Hex8(runtime.image_size) : runtime.id);
  bool runtime_seen = false;
  std::vector<Module> mods;
  std::string line;
  while (std::getline(f, line)) {
    while (!line.empty() && (line.back() == '\n' || line.back() == '\r' || line.back() == ' ')) line.pop_back();
    if (line.empty() || line[0] == '#') continue;
    if (line.compare(0, 8, "runtime ") == 0) {
      runtime_seen = true;
      std::istringstream in(line.substr(8));
      std::string name;
      unsigned long t = 0, s = 0;
      std::string id;
      if (std::istringstream ids(line.substr(8)); ids >> name >> id && !id.compare(0, 3, "id:")) {
        out.runtime_ok = EqualNoCase(name, runtime.name) && !runtime.id.empty() && EqualNoCase(id, runtime.id);
        out.log.push_back("modules: built for " + name + " " + id + "; running " + running + ": " +
                          (out.runtime_ok ? "match" : "MISMATCH (rebuild the modules)"));
      } else if (in >> name >> std::hex >> t >> s) {
        // (the library's name too: a list made for another SDK's library, rexruntime.dll of v0.8, never matches)
        out.runtime_ok = EqualNoCase(name, runtime.name) && runtime.image_size && t == runtime.time_stamp &&
                         s == runtime.image_size;
        out.log.push_back("modules: built for " + name + " " + Hex8(static_cast<uint32_t>(t)) + " " +
                          Hex8(static_cast<uint32_t>(s)) + "; running " + running + ": " +
                          (out.runtime_ok ? "match" : "MISMATCH (rebuild the modules)"));
      }
      continue;
    }
    if (line.compare(0, 7, "module ") != 0) continue;
    Module m;
    std::string slot_text;
    if (!modlines::split_fields(line.substr(7), &m.guest, &m.pe, &m.lib, &slot_text)) {
      out.log.push_back("modules: bad line: " + line);
      continue;
    }
    const std::string& g = m.guest;
    bool shape = g.size() == 23 && !g.compare(0, 14, "dll/enemy/dll_") && !g.compare(19, 4, ".dll");
    for (size_t i = 14; shape && i < 19; i++) shape = (g[i] >= 'a' && g[i] <= 'z') || (g[i] >= '0' && g[i] <= '9');
    for (const char* o : {"dll/enemy/dll_fcaxe.dll", "dll/enemy/dll_fcbat.dll", "dll/enemy/dll_fcskl.dll"}) {
      shape = shape && g != o;
    }
    std::string want_pe = shape ? g.substr(10) : "", want_lib = names.File(want_pe);
    bool clone = shape;
    bool exe_own = false;
    if (!shape) {
      static const char* const kExtra[][2] = {
          {"data/player/dlltest12.dll", "dlltest12"},
          {"data/player/dlltest13.dll", "dlltest13"},
          {"data/player/dlltest14.dll", "dlltest14"},
          {"data/player/dlltest15.dll", "dlltest15"},
      };
      for (const auto& x : kExtra) {
        if (g != x[0]) continue;
        if (exe_registers(g)) {
          out.log.push_back("modules: the exe registers " + g + " itself: its own is kept");
          exe_own = true;
          break;
        }
        shape = true, want_pe = std::string(x[1]) + ".dll", want_lib = names.File(want_pe);
        break;
      }
    }
    if (!shape && !exe_own) {
      bool shot = modlines::shot_path_ok(g);
      if (shot && exe_registers(g)) {
        out.log.push_back("modules: the exe registers " + g + " itself: its own is kept");
        shot = false, exe_own = true;
      }
      if (shot) shape = true, clone = true, m.shot = true, want_pe = g.substr(9), want_lib = names.File(want_pe);
    }
    if (exe_own) continue;
    if (!shape) {  // a player module image: its player slot is required
      std::string pe_name, owner;
      if (PlayerImage(g, &pe_name, &owner)) {
        m.any = slot_text == "any";  // (the SDK takes memory for it at each load, as for an enemy module)
        if (!m.any && !ParsePlayerSlot(slot_text, &m.player_slot)) {
          out.log.push_back("modules: refused line (its player slot: \"any\" or one of the 11 player slot bases is "
                            "required): " + line);
          continue;
        }
        shape = true, want_pe = pe_name, want_lib = names.File(pe_name), m.player_owner = owner;
        slot_text.clear();
      } else if (!g.compare(0, 16, "data/player/dllh") || !g.compare(0, 16, "data/player/dllc")) {
        out.log.push_back("modules: refused line (not a player module name: dllh<one of the 12 templates> or "
                          "dllc<8 hex digits>): " + line);
        continue;
      }
    }
    if (clone && slot_text == "any") {
      m.any = true;
      slot_text.clear();
    }
    m.clone = clone;
    if (!slot_text.empty() && (!clone || !modlines::parse_slot(slot_text, &m.slot))) {
      out.log.push_back("modules: refused line (its clone slot): " + line);
      continue;
    }
    if (!shape || m.pe != want_pe || !EqualNoCase(m.lib, want_lib)) {
      out.log.push_back("modules: refused line: " + line);
      continue;
    }
    const fs::path full = exe_dir / "hodmods" / fs::path(std::u8string(m.lib.begin(), m.lib.end()));
    if (!exists(full)) {
      out.log.push_back("modules: " + m.guest + ": host library missing" + platform::LongPathNote(full));
      continue;
    }
    const auto u8 = full.u8string();
    m.lib = names.Loadable(std::string(u8.begin(), u8.end()));
    mods.push_back(std::move(m));
  }
  {  // (a player image named twice with two player slots: neither line stands; one base for two images is fine)
    std::map<std::string, uint32_t> first;
    std::map<std::string, bool> clash;
    for (const auto& m : mods) {
      if (m.player_owner.empty()) continue;  // (an "any" line's slot is 0: also not the same line as one with a slot)
      const auto [it, added] = first.emplace(m.guest, m.player_slot);
      if (!added && it->second != m.player_slot) clash[m.guest] = true;
    }
    std::vector<Module> keep;
    for (auto& m : mods) {
      if (clash.count(m.guest)) {
        if (clash[m.guest]) {
          out.log.push_back("modules: " + m.guest + " is offered at two player slots: none registered");
          clash[m.guest] = false;
        }
        continue;
      }
      keep.push_back(std::move(m));
    }
    mods = std::move(keep);
  }
  {  // (across lines: one name or slot offered twice)
    std::vector<modlines::Entry> in;
    std::map<std::string, std::pair<uint32_t, std::string>> player;
    std::map<std::string, bool> clones;
    for (auto& m : mods) {
      in.push_back({m.guest, m.pe, m.lib, m.slot, m.shot, m.any});
      clones[m.guest] = m.clone;
      if (!m.player_owner.empty()) player[m.guest] = {m.player_slot, m.player_owner};
    }
    auto kept = modlines::resolve(in, [&out](const char* s) { out.log.emplace_back(s); });
    mods.clear();
    for (auto& e : kept) {
      Module m{e.guest, e.pe, e.lib, e.slot, e.shot};
      if (const auto it = player.find(e.guest); it != player.end()) m.player_slot = it->second.first, m.player_owner = it->second.second;
      m.any = e.any;
      m.clone = clones[m.guest];
      mods.push_back(std::move(m));
    }
  }
  if (!runtime_seen || !out.runtime_ok) {
    out.runtime_ok = false;
    out.log.push_back("modules: " + std::to_string(mods.size()) +
                      " listed, none added (the list must name this build of " + runtime.name + ")");
    return out;
  }
  out.modules = std::move(mods);
  return out;
}

}  // namespace hod::modules
