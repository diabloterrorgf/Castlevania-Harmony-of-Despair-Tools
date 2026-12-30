// harmonyrecomp - DLC packages the player provides.
//
// Harmony of Despair finds downloadable characters and chapters with
// XamContentCreateEnumerator (marketplace content, type 2), mounts each package
// with XamContentCreateEx and loads character modules from it with
// XexLoadImage. The SDK serves that from its content folder
// (<user data>/0000000000000000/58410A7A/00000002/<package>/), so every
// package from dlc/ is unpacked there once with the SDK's STFS reader, which
// also records the package license. The code modules in the packages are
// recompiled at build time (scripts/build.py, step_dlc).
//
// Every Harmony of Despair package is installed, and nothing installed is ever
// deleted. A package is only enabled when each code module in it (*.dll; not
// the HoD tools' host libraries in its hodmods/ folder) has its recompiled
// host library next to the exe (harmonyrecomp_<module>.dll), or the mod host
// registered it from hodmods/modules.txt:
// the SDK loads a module without one anyway and the game crashes on its first
// call into it. A package added after the build, one the recompiler could not
// handle (generated/dlc_skipped.txt) or DLC built without the title update is
// therefore installed but disabled, so the game does not see it; the next
// build that covers it enables it again. One exception: a mod package (never an
// official one) that only lacks some of its player module images stays enabled,
// and the characters on those images are left out (src/hod/chars/charpack.h).
// Without title update 2 (no default.xexp in the game data) every package is
// disabled: version 1.04 crashes at the title screen with DLC installed, code or
// not.

#include "dlc.h"
#include "title_update.h"

#include "hod/chars/charpack.h"
#include "hod/host.h"
#include "hod/ids/officialdlc.h"
#include "hod/ids/registry.h"

#if defined(__ANDROID__)
#include <dlfcn.h>
#endif

#include <array>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <map>
#include <set>
#include <string>
#include <system_error>
#include <vector>

#include <rex/kernel/title_paths.h>
#include <rex/kernel/title_runtime.h>
#include <rex/kernel/types/content.h>
#include <rex/logging/log_category.h>
#include <rex/path_settings.h>
#include <rex/platform/file.h>
#include <rex/xam/content_manager.h>
#include <rex/string/text.h>
#include <rex/xam/device.h>

namespace harmony {
namespace {

constexpr uint32_t kTitleId = 0x58410A7A;
constexpr uint32_t kMarketplaceContent = 0x00000002;
constexpr uint32_t kTitleUpdate = 0x000B0000;
// The CMake project name: codegen names each module's host library
// "<project>_<module file stem>" (ReXGlue DeriveTargetNameFromFilePath).
constexpr const char* kLibraryPrefix = "harmonyrecomp_";

struct PackageInfo {
  uint32_t title_id = 0;
  uint32_t content_type = 0;
  std::string root;  // its top hash, as hex: stands for its whole content (hod/ids/officialdlc.h)
};

uint32_t ReadBe32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}

bool ReadPackageInfo(const std::filesystem::path& path, PackageInfo* info) {
  std::ifstream file(path, std::ios::binary);
  std::array<uint8_t, 0x400> header{};
  if (!file.read(reinterpret_cast<char*>(header.data()), header.size())) return false;
  const bool stfs = (header[0] == 'L' && header[1] == 'I' && header[2] == 'V' && header[3] == 'E') ||
                    (header[0] == 'P' && header[1] == 'I' && header[2] == 'R' && header[3] == 'S') ||
                    (header[0] == 'C' && header[1] == 'O' && header[2] == 'N' && header[3] == ' ');
  if (!stfs) return false;
  info->content_type = ReadBe32(&header[0x344]);
  info->title_id = ReadBe32(&header[0x360]);
  info->root = hod::ids::HexOf(&header[hod::ids::kRootOffset], hod::ids::kRootBytes);
  return true;
}

std::string Lower(std::string text) {
  for (auto& c : text) {
    if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
  }
  return text;
}

std::vector<std::filesystem::path> DlcFolders(const std::filesystem::path& game_data_root) {
  std::vector<std::filesystem::path> folders;
  auto add = [&](const std::filesystem::path& dir) {
    std::error_code ec;
    if (dir.empty() || !std::filesystem::is_directory(dir, ec)) return;
    auto canonical = std::filesystem::weakly_canonical(dir, ec);
    for (const auto& known : folders) {
      if (known == canonical) return;
    }
    folders.push_back(canonical);
  };
  // dlc/ next to assets/ in the project, or next to the exe.
  if (!game_data_root.empty()) add(game_data_root.parent_path() / "dlc");
  add(rex::platform::GetExecutableFolder() / "dlc");
  return folders;
}

// Where the SDK unpacks marketplace content (ContentManager::ResolvePackageRoot:
// <user data>/<xuid>/<title>/<type>/, xuid 0 for marketplace content).
std::filesystem::path ContentFolder() {
  std::error_code ec;
  auto root = std::filesystem::absolute(REX_PATHS().user_root.Get(), ec);
  if (ec) root = REX_PATHS().user_root.Get();
  return root / "0000000000000000" / "58410A7A" / "00000002";
}

// The folder of the game's own library where it is not an exe (Android), else empty. An app that made the game's code on the device
// has it, and its modules' libraries beside it, in another folder than the SDK's (modloader/phone_code.py in the HoD Tools repo).
std::filesystem::path OwnLibraryFolder() {
#if defined(__ANDROID__)
  Dl_info own{};
  if (dladdr(reinterpret_cast<const void*>(&OwnLibraryFolder), &own) != 0 && own.dli_fname) {
    return std::filesystem::path(own.dli_fname).parent_path();
  }
#endif
  return {};
}

// Lower-case file names of the host libraries the SDK may load modules from
// (rex::detail::FindLibraryFile: the library folder, then the exe folder; and OwnLibraryFolder, by full name).
std::set<std::string> HostLibraries() {
  std::set<std::string> names;
  for (const auto& folder :
       {rex::platform::GetLibraryFolder(), rex::platform::GetExecutableFolder(), OwnLibraryFolder()}) {
    if (folder.empty()) continue;
    std::error_code ec;
    for (const auto& entry : std::filesystem::directory_iterator(folder, ec)) {
      std::error_code file_ec;
      if (entry.is_regular_file(file_ec)) names.insert(Lower(rex::string::PathToUTF8(entry.path().filename())));
    }
  }
  return names;
}

// The host library file a module needs (rex::detail::LibraryFileName).
std::string LibraryFileOf(const std::filesystem::path& module) {
  std::string target = rex::string::PathToUTF8(module.stem());
  for (auto& c : target) {
    if (c == '.' || c == ' ') c = '_';
  }
  const std::string name = kLibraryPrefix + target;
#if defined(_WIN32)
  return Lower(name + ".dll");
#elif defined(__APPLE__)
  return Lower("lib" + name + ".dylib");
#else
  return Lower("lib" + name + ".so");
#endif
}

// A package's hodmods/ folder holds the HoD tools' host libraries for the mod
// host (x64 builds of its clone, shot and player modules, one folder per
// runtime: hodmods/<profile>/harmonyrecomp_<module>.dll). They are not guest
// code: the game never loads them, and the mod host registers the one for this
// runtime from hodmods/modules.txt next to the exe. The module's guest file
// (dll/enemy/<name>.dll, ...) is still checked like any other.
constexpr const char* kToolsFolder = "hodmods";

// Whether an installed package is enabled: every code module in it has its
// recompiled host library, or the ones without are player images that can be
// left out alone (hod::chars::pack::Judge). Otherwise missing names the first
// module without one.
hod::chars::pack::Verdict CodeCovered(const std::filesystem::path& package_dir,
                                      const std::set<std::string>& libraries,
                                      const std::set<std::string>& host_modules, uint32_t* number) {
  std::vector<hod::chars::pack::CodeFile> files;
  std::error_code ec;
  for (std::filesystem::recursive_directory_iterator it(package_dir, ec), end; !ec && it != end;
       it.increment(ec)) {
    std::error_code file_ec;
    if (it.depth() == 0 && it->is_directory(file_ec) &&
        Lower(rex::string::PathToUTF8(it->path().filename())) == kToolsFolder) {
      it.disable_recursion_pending();  // (host libraries, not guest code: kToolsFolder)
      continue;
    }
    if (!it->is_regular_file(file_ec)) continue;
    const auto& path = it->path();
    if (Lower(rex::string::PathToUTF8(path.extension())) != ".dll") continue;
    const bool covered = libraries.count(LibraryFileOf(path)) != 0 ||
                         host_modules.count(Lower(rex::string::PathToUTF8(path.filename()))) != 0;
    const auto rel = std::filesystem::relative(path, package_dir, file_ec).generic_u8string();
    files.push_back({std::string(rel.begin(), rel.end()), covered});
  }
  if (ec) {
    hod::chars::pack::Verdict off;
    off.enabled = false;
    off.missing = "(package folder not readable: " + ec.message() + ")";
    return off;
  }
  // (beside the HoD proxy the game's own table builder runs, which can't leave
  // a character out: number 0 keeps the whole-package rule)
  if (hod::host::CurrentState() == hod::host::State::kOffProxy ||
      !hod::ids::PackageNumber(package_dir, number)) {
    *number = 0;
  }
  return hod::chars::pack::Judge(*number, files);
}

rex::kernel::XCONTENT_AGGREGATE_DATA ContentData(const std::string& name) {
  rex::kernel::XCONTENT_AGGREGATE_DATA data;
  data.device_id = static_cast<uint32_t>(rex::xam::DummyDeviceID::kHDD);
  data.content_type = rex::kernel::XContentType::kMarketplaceContent;
  data.title_id = kTitleId;
  data.xuid = 0;
  data.SetFileName(name);
  return data;
}

}  // namespace

namespace {
std::vector<uint32_t> g_enabled_official;  // set once by InstallDlcPackages, before the game runs
}  // namespace

std::vector<uint32_t> EnabledOfficialDlc() { return g_enabled_official; }

std::filesystem::path DlcContentFolder() { return ContentFolder(); }

void InstallDlcPackages(rex::kernel::TitleRuntime& title, const std::set<std::string>& host_modules) {
  g_enabled_official.clear();
  auto& content = title.GetContentManager();
  const auto content_folder = ContentFolder();
  const auto game_root = title.GetTitlePaths().game_root.Get();
  const bool title_update = TitleUpdateApplied(game_root, title.GetTitlePaths().game_vfs_overlay.Get());

  // 1. Install every Harmony of Despair DLC package found in the DLC folders, an official one under its own name whatever its
  // file is called, and only when that DLC isn't there yet under any name.
  auto have = hod::ids::OfficialFolders(content_folder);
  for (const auto& folder : DlcFolders(game_root)) {
    std::error_code ec;
    for (const auto& entry : std::filesystem::directory_iterator(folder, ec)) {
      if (!entry.is_regular_file(ec)) continue;
      const auto& path = entry.path();
      PackageInfo info;
      if (!ReadPackageInfo(path, &info)) continue;  // README or other files
      const auto name = rex::string::PathToUTF8(path.filename());
      if (info.title_id == kTitleId && info.content_type == kTitleUpdate) {
        continue;  // applied over the game data at build time
      }
      if (info.title_id != kTitleId || info.content_type != kMarketplaceContent) {
        REXLOG_WARN("[dlc] {} is not a Harmony of Despair DLC package (title {:08X}, type {:08X})",
                    name, info.title_id, info.content_type);
        continue;
      }
      // Installed already (HasContent is false for a disabled package, so
      // its folder is looked for instead).
      const std::string install_as = hod::ids::NameToInstall(content_folder, have, info.root, name);
      if (install_as.empty()) continue;
      // The title ID was checked above; the guest has not started yet.
      rex::xam::InstallOptions options;
      options.require_running_title = false;
      options.content_name = install_as;
      if (auto result = content.InstallContent(path, options)) {
        if (install_as == name) {
          REXLOG_INFO("[dlc] installed {}", name);
        } else {
          REXLOG_INFO("[dlc] installed {} as {}", name, install_as);
        }
        have = hod::ids::OfficialFolders(content_folder);  // (the same DLC may be in the folder twice, under two names)
      } else {
        REXLOG_WARN("[dlc] could not install {}: {}", name, result.error().GetDescription());
      }
    }
  }

  // 2. Enable each installed package whose code this build recompiled, and
  // disable the others (kept installed: a later build may cover them). Of an
  // official DLC that is there twice, one folder counts.
  std::map<std::string, uint32_t> official;  // folder -> number
  std::map<std::string, std::string> spare;  // folder -> the one that counts
  for (const auto& f : have) {
    official[f.folder] = f.number;
    for (const auto& s : f.spare) spare[s] = f.folder;
  }
  const auto libraries = HostLibraries();
  hod::chars::pack::ClearLeftOut();
  std::error_code ec;
  for (const auto& entry : std::filesystem::directory_iterator(content_folder, ec)) {
    std::error_code dir_ec;
    if (!entry.is_directory(dir_ec)) continue;
    const auto name = rex::string::PathToUTF8(entry.path().filename());
    // The runtime cuts a longer name: turning "<name of a DLC> - Copy" on or off would do it to the DLC itself.
    if (name.size() > hod::ids::kContentNameMax) {
      REXLOG_WARN("[dlc] {} is left alone: its name is over {} bytes", name, hod::ids::kContentNameMax);
      continue;
    }
    if (const auto it = spare.find(name); it != spare.end()) {
      if (auto set = content.SetContentEnabled(ContentData(name), false); !set) {
        REXLOG_WARN("[dlc] could not disable {}: {}", name, set.error().GetDescription());
      }
      REXLOG_WARN("[dlc] {} is turned off: {} is the same DLC", name, it->second);
      continue;
    }
    uint32_t number = 0;
    const auto code = CodeCovered(entry.path(), libraries, host_modules, &number);
    const bool covered = title_update && code.enabled;
    if (auto set = content.SetContentEnabled(ContentData(name), covered); !set) {
      REXLOG_WARN("[dlc] could not {} {}: {}", covered ? "enable" : "disable", name,
                  set.error().GetDescription());
    } else if (covered) {
      if (const auto it = official.find(name); it != official.end()) {
        g_enabled_official.push_back(it->second);
        REXLOG_INFO("[dlc] {} is installed ({})", name, hod::ids::OfficialDlcOfNumber(it->second)->title);
      } else {
        REXLOG_INFO("[dlc] {} is installed", name);
      }
      for (const auto& image : code.left_out) {
        hod::chars::pack::AddLeftOut(number, image);
        REXLOG_WARN("[dlc] {}: its player module {} was not recompiled by this build: the characters "
                    "on it are left out", name, image);
      }
    } else if (!title_update) {
      REXLOG_WARN("[dlc] {} is installed but turned off: DLC needs title update 2 (no "
                  "default.xexp in the game data)", name);
    } else {
      REXLOG_WARN("[dlc] {} is installed but turned off: its code module {} was not recompiled "
                  "by this build; run the build (or the setup) again with it in the DLC folder",
                  name, code.missing);
    }
  }
}

std::string DlcName(const std::string& id) {
  // The game's package numbers (000info/packageNN.dat of each DLC).
  static const std::map<std::string, std::string> kNames = {
      {"package01", "Pyramid stage"},        {"package02", "Legion stage"},
      {"package04", "Origins stage"},        {"package07", "Getsu Fuma stage"},
      {"package11", "Julius"},               {"package12", "Maria"},
      {"package13", "Richter"},              {"package14", "Yoko"},
      {"package15", "Simon (8-bit)"},        {"package16", "Getsu Fuma (8-bit)"},
      {"package28", "BGM pack 1"},           {"package29", "Music pack 2"},
  };
  auto it = kNames.find(id);
  if (it != kNames.end()) return it->second;
  if (id.rfind("package", 0) == 0) return "DLC " + id.substr(7);  // e.g. Lord of Flies
  return id.size() > 12 ? id.substr(0, 8) + "..." : id;  // file name of an older build
}

}  // namespace harmony
