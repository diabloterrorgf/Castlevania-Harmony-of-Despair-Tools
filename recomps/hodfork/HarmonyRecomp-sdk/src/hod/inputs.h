// OpenHoD: what the Mod Loader hands the game, read the same way the HoD proxy reads it (RECOMP_FORK_PLAN.md §4.3:
// .hodmods and the Mod Loader keep working unchanged). No game or SDK state here, so the unit test runs it.
#pragma once

#include <filesystem>
#include <functional>
#include <string>
#include <vector>

namespace hod {

// The environment variables the Mod Loader, Play and Game-sense set for a start (the HoD proxy's names).
inline constexpr const char* kInputVars[] = {
    "HOD_FEATURES",     "HOD_FEATURE_DATA", "HOD_BEHAVIOUR",  "HOD_REDIRECTS",     "HOD_FASTPLAY",
    "HOD_GAME_PORT",    "HOD_PAD",          "HOD_PAD_OWNER",  "HOD_AUDIO_DEVICE",  "HOD_INSTANCE",
    "HOD_INSTANCE_DIR", "HOD_WASM_AOT_DIR", "HOD_SOUND_HEAP_MIB", "HOD_OBJECT_HEAP_MIB",
};

// The marker every build of the HoD proxy carries (tools/hodlib/enemyproxy.py PROXY_MARK).
inline constexpr const char kProxyMark[] = "dxgi.dll proxy for HarmonyRecomp enemy modules";

struct Inputs {
  std::vector<std::pair<std::string, std::string>> vars;  // the kInputVars that are set (non-empty), in that order
  std::vector<std::string> features;                      // HOD_FEATURES split at commas, trimmed, no empties
  bool hodmods_dir = false;                               // <exe folder>\hodmods exists
  std::vector<std::string> hodmods_files;                 // its files (not folders), sorted by name

  bool Empty() const { return vars.empty() && hodmods_files.empty(); }
  std::string Summary() const;  // one log line's worth: "HOD_FEATURES=a,b; hodmods: modules.txt, x.keep"
};

enum class ProxyState {
  kNone,    // no dxgi.dll next to the exe
  kOurs,    // the HoD proxy (it carries kProxyMark): the mod host refuses to run beside it
  kOther,   // another program's dxgi.dll: not ours to judge, only logged
};

using GetEnv = std::function<std::string(const char* name)>;

// Reads the inputs; get_env returns "" for an unset variable. A folder that can't be listed counts as empty.
Inputs ReadInputs(const std::filesystem::path& exe_dir, const GetEnv& get_env);

// Whether the HoD proxy is next to the exe (exe_dir\dxgi.dll with kProxyMark in it).
ProxyState CheckProxy(const std::filesystem::path& exe_dir);

// The process environment, as GetEnv wants it: UTF-8 (on Windows read from the wide environment).
std::string ProcessEnv(const char* name);

}  // namespace hod
