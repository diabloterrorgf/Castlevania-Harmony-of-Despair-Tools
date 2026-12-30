// OpenHoD: reading the Mod Loader's inputs (inputs.h).
#include "inputs.h"

#include <algorithm>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <system_error>

#include "platform/platform.h"

namespace hod {

namespace {

std::string Trim(const std::string& s) {
  const auto b = s.find_first_not_of(" \t\r\n");
  if (b == std::string::npos) return {};
  const auto e = s.find_last_not_of(" \t\r\n");
  return s.substr(b, e - b + 1);
}

}  // namespace

std::string ProcessEnv(const char* name) { return platform::Env(name); }

Inputs ReadInputs(const std::filesystem::path& exe_dir, const GetEnv& get_env) {
  Inputs in;
  for (const char* name : kInputVars) {
    std::string value = Trim(get_env(name));
    if (value.empty()) continue;
    if (std::string(name) == "HOD_FEATURES") {
      size_t start = 0;
      while (start <= value.size()) {
        size_t comma = value.find(',', start);
        if (comma == std::string::npos) comma = value.size();
        std::string id = Trim(value.substr(start, comma - start));
        if (!id.empty() && std::find(in.features.begin(), in.features.end(), id) == in.features.end()) {
          in.features.push_back(id);
        }
        start = comma + 1;
      }
    }
    in.vars.emplace_back(name, std::move(value));
  }
  std::error_code ec;
  const auto dir = exe_dir / "hodmods";
  in.hodmods_dir = std::filesystem::is_directory(dir, ec);
  if (in.hodmods_dir) {
    for (std::filesystem::directory_iterator it(dir, ec), end; !ec && it != end; it.increment(ec)) {
      std::error_code fec;
      if (!it->is_regular_file(fec)) continue;
      // (UTF-8, never the ANSI code page: a name it can't map would throw at startup)
      // (nor may a name UTF-8 has no form for: left out)
      if (std::string name = platform::PathUtf8(it->path().filename()); !name.empty())
        in.hodmods_files.push_back(std::move(name));
    }
    std::sort(in.hodmods_files.begin(), in.hodmods_files.end());
  }
  return in;
}

std::string Inputs::Summary() const {
  std::string out;
  for (const auto& [name, value] : vars) {
    if (!out.empty()) out += "; ";
    out += name + "=" + (value.size() > 120 ? value.substr(0, 117) + "..." : value);
  }
  if (!hodmods_files.empty()) {
    if (!out.empty()) out += "; ";
    out += "hodmods: ";
    for (size_t i = 0; i < hodmods_files.size(); ++i) {
      if (i == 12) {
        out += ", ... (" + std::to_string(hodmods_files.size()) + " files)";
        break;
      }
      out += (i ? ", " : "") + hodmods_files[i];
    }
  }
  return out.empty() ? "none" : out;
}

ProxyState CheckProxy(const std::filesystem::path& exe_dir) {
  std::error_code ec;
  const auto dll = exe_dir / "dxgi.dll";
  if (!std::filesystem::is_regular_file(dll, ec)) return ProxyState::kNone;
  std::ifstream f(dll, std::ios::binary);
  if (!f) return ProxyState::kOther;
  const std::string data((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
  return data.find(kProxyMark) != std::string::npos ? ProxyState::kOurs : ProxyState::kOther;
}

}  // namespace hod
