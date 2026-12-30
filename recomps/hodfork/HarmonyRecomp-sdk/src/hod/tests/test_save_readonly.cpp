// openhod: a read-only savedata.dat (copied from a CD or a backup) is replaced by the next save
// (B-fork-save-readonly-never-saves). Runs savefile_game.cpp itself on the runtime's own file system (rexfilesystem.dll, as
// the game uses it) and real files.
#include <process.h>
#include <windows.h>

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <memory>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>

#include <rex/filesystem/file_system.h>
#include <rex/filesystem/file_system_factory.h>
#include <rex/filesystem/mount.h>
#include <rex/logging/logger.h>
#include <rex/module.h>

#include "../../saves.h"
#include "../play/scratch.h"
#include "../ports/savefile.h"
#include "../ports/savefile_game.h"

namespace fs = std::filesystem;
namespace rfs = rex::filesystem;

static int g_failures = 0;
#define CHECK(cond, ...)                               \
  do {                                                 \
    if (!(cond)) {                                     \
      ++g_failures;                                    \
      std::printf("FAIL %s:%d: ", __FILE__, __LINE__); \
      std::printf(__VA_ARGS__);                        \
      std::printf("\n");                               \
    }                                                  \
  } while (0)

// ---- what savefile_game.cpp asks of the rest ----
static fs::path g_saves;
static hod::play::scratch::Mode g_mode = hod::play::scratch::Mode::kReal;
static hod::savefile::Disk g_disk;
namespace harmony::saves {
fs::path SaveFolder() { return g_saves; }
std::string Stamp() { return "now"; }
fs::path BackupFolder() { return g_saves.parent_path() / "save-backups"; }
}  // namespace harmony::saves
namespace hod::play::scratch {
Mode StartMode() { return g_mode; }
}  // namespace hod::play::scratch
namespace hod::savefile {
void SetDisk(const Disk& d) { g_disk = d; }
}  // namespace hod::savefile

// ---- the file system module, connected as the app connects it (as test_f3_vfs.cpp) ----
class Factory final : public rex::IInterfaceFactory {
 public:
  rex::IInterface* Find(std::string_view name, rex::u32 version) override {
    if (name == rex::ILogger::kInterface.name && version == rex::ILogger::kInterface.version)
      return static_cast<rex::ILogger*>(&rex::GetLogger());
    return nullptr;
  }
  std::vector<rex::IInterface*> FindAll(std::string_view name, rex::u32 version) override {
    auto* one = Find(name, version);
    return one ? std::vector<rex::IInterface*>{one} : std::vector<rex::IInterface*>{};
  }
};

static rfs::IFileSystemFactory* LoadFileSystem() {
  HMODULE lib = LoadLibraryW(L"rexfilesystem.dll");
  if (!lib) return nullptr;
  using CreateFn = rex::IInterface* (*)(const char*, rex::u32);
  auto create = reinterpret_cast<CreateFn>(GetProcAddress(lib, "ReXCreateInterface"));
  if (!create) return nullptr;
  auto* mod = static_cast<rex::IModule*>(
      create(std::string(rex::IModule::kInterface.name).c_str(), rex::IModule::kInterface.version));
  if (!mod) return nullptr;
  static Factory factory;
  if (!mod->Connect(factory) || !mod->Init()) return nullptr;
  return static_cast<rfs::IFileSystemFactory*>(mod->QueryInterface(rfs::IFileSystemFactory::kInterface.name,
                                                                   rfs::IFileSystemFactory::kInterface.version));
}

static std::string Slurp(const fs::path& p) {
  std::ifstream f(p, std::ios::binary);
  return std::string((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
}

int main() {
  rfs::IFileSystemFactory* factory = LoadFileSystem();
  if (!factory) {
    std::printf("FAIL: rexfilesystem.dll could not be loaded and connected\n");
    return 1;
  }
  const fs::path tmp = fs::temp_directory_path() / ("openhod_save_ro_" + std::to_string(::_getpid()));
  g_saves = tmp;
  const fs::path file = tmp / "dchd_savedata" / "savedata.dat";
  const std::string to = "game:\\dchd_savedata\\savedata.dat", from = "game:\\dchd_savedata\\savedata.new";
  const auto put = [&] {  // the player's save, read-only
    fs::create_directories(file.parent_path());
    SetFileAttributesW(file.c_str(), FILE_ATTRIBUTE_NORMAL);
    std::ofstream(file, std::ios::binary | std::ios::trunc) << "the old save";
    CHECK(SetFileAttributesW(file.c_str(), FILE_ATTRIBUTE_READONLY), "the test's file is not read-only");
  };
  put();
  {
    auto fsys = factory->Create();
    rfs::StandardMounts mounts;
    mounts.game_root = tmp;
    mounts.game_flags = rfs::MountFlags::kWritable;
    const auto r = fsys->ConfigureStandardMounts(mounts);
    CHECK(r.has_value(), "mounts (%s)", r ? "" : r.error().message.c_str());
    hod::savefile::Arm(*fsys, nullptr);
    if (!g_disk.publish || !g_disk.keep) {
      std::printf("FAIL: the disk side is not set\n");
      SetFileAttributesW(file.c_str(), FILE_ATTRIBUTE_NORMAL);
      return 1;
    }
    const auto save = [&](const std::string& text) {
      std::string why;
      if (!g_disk.keep(from, std::vector<uint8_t>(text.begin(), text.end()), &why)) {
        std::printf("the new file was not written: %s\n", why.c_str());
        return false;
      }
      const bool ok = g_disk.publish(from, to, &why);
      if (!ok) std::printf("(not put in place: %s)\n", why.c_str());
      return ok;
    };
    CHECK(save("the new save") && Slurp(file) == "the new save", "a read-only save is replaced (%s)", Slurp(file).c_str());
    CHECK(save("a third") && Slurp(file) == "a third", "and the next one (%s)", Slurp(file).c_str());

    // a start with a copy of the save (scratch): the player's own file is never made writable
    put();
    g_mode = hod::play::scratch::Mode::kScratch;
    save("not for this file");
    CHECK((GetFileAttributesW(file.c_str()) & FILE_ATTRIBUTE_READONLY) && Slurp(file) == "the old save",
          "a scratch start leaves the player's read-only save alone");
  }
  SetFileAttributesW(file.c_str(), FILE_ATTRIBUTE_NORMAL);
  std::error_code ec;
  fs::remove_all(tmp, ec);
  std::printf("test_save_readonly: %d failed\n", g_failures);
  return g_failures ? 1 : 0;
}
