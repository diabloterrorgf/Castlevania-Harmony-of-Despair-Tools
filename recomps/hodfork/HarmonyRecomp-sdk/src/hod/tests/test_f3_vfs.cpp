// OpenHoD F3 offline test of the file layer in the runtime's own file system, ReXGlue v0.14 (rexfilesystem.dll, as
// the game uses it): the stock mounts are made as TitleRuntime::Load makes them (IFileSystem::ConfigureStandardMounts),
// then files::Mount lays the overlay over them. Checks: replaced and new files read as the mod's, listings merge, every
// write is refused and the disk untouched, update: gets the overlay too when the folders are one, and with no row the
// game's own mounts stay as they are. Run by run_tests.cmd (FORK_SDK_NEWEST.md phase P6).
#include <process.h>
#include <windows.h>

#include <algorithm>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

#include <rex/filesystem/directory.h>
#include <rex/filesystem/file.h>
#include <rex/filesystem/file_open.h>
#include <rex/filesystem/file_system.h>
#include <rex/filesystem/file_system_factory.h>
#include <rex/filesystem/mount.h>
#include <rex/logging/logger.h>
#include <rex/module.h>

#include "../files.h"
#include "../files_vfs.h"

namespace fs = std::filesystem;
namespace rfs = rex::filesystem;

static int g_failures = 0;
static int g_checks = 0;

#define CHECK(cond, ...)                               \
  do {                                                 \
    ++g_checks;                                        \
    if (!(cond)) {                                     \
      ++g_failures;                                    \
      std::printf("FAIL %s:%d: ", __FILE__, __LINE__); \
      std::printf(__VA_ARGS__);                        \
      std::printf("\n");                               \
    }                                                  \
  } while (0)

static void Put(const fs::path& p, const std::string& text) {
  fs::create_directories(p.parent_path());
  std::ofstream(p, std::ios::binary) << text;
}

static std::string Slurp(const fs::path& p) {
  std::ifstream f(p, std::ios::binary);
  return std::string((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
}

static std::string U8(const fs::path& p) {
  const auto s = p.u8string();
  return std::string(s.begin(), s.end());
}

// ---- the file system module, connected as the app connects it (only the logger is required) ----

class Factory final : public rex::IInterfaceFactory {
 public:
  rex::IInterface* Find(std::string_view name, rex::u32 version) override {
    if (name == rex::ILogger::kInterface.name && version == rex::ILogger::kInterface.version) {
      return static_cast<rex::ILogger*>(&rex::GetLogger());
    }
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

static constexpr char kStock[] = "\\Device\\Harddisk0\\Partition1";
static constexpr char kStockUpdate[] = "\\Device\\Harddisk0\\PartitionUpdate";

// The stock mounts of TitleRuntime::Load: the game folder read-only (title.game_writable is off by default), the
// update folder read-only, no write folder for the game.
static std::unique_ptr<rfs::IFileSystem> StockFs(rfs::IFileSystemFactory* f, const fs::path& game, const fs::path& update) {
  auto fsys = f->Create();
  rfs::StandardMounts m;
  m.game_root = game;
  m.update_root = update;
  auto r = fsys->ConfigureStandardMounts(m);
  CHECK(r.has_value(), "stock mounts (%s)", r ? "" : r.error().message.c_str());
  return fsys;
}

static std::string Read(rfs::IFileSystem* fsys, const std::string& path) {
  auto opened = fsys->Open(path, {});
  if (!opened) return "<open failed: " + opened.error().message + ">";
  std::string out(static_cast<size_t>(opened->file->GetInfo().size), '\0');
  if (out.empty()) return out;
  auto got = opened->file->Read(std::span<rex::u8>(reinterpret_cast<rex::u8*>(out.data()), out.size()), 0);
  if (!got) return "<read failed>";
  out.resize(*got);
  return out;
}

static std::vector<std::string> List(rfs::IFileSystem* fsys, const std::string& dir) {
  std::vector<std::string> out;
  auto walk = fsys->List(dir, "");
  if (!walk) return out;
  while (auto e = (*walk)->Next()) out.push_back(e->name);
  std::sort(out.begin(), out.end());
  return out;
}

static bool Logged(const std::vector<std::string>& log, const std::string& part) {
  for (const auto& l : log) {
    if (l.find(part) != std::string::npos) return true;
  }
  return false;
}

int main() {
  rfs::IFileSystemFactory* factory = LoadFileSystem();
  if (!factory) {
    std::printf("FAIL: rexfilesystem.dll could not be loaded and connected\n");
    return 1;
  }
  const fs::path tmp = fs::temp_directory_path() / ("hodfork_f3_vfs_" + std::to_string(::_getpid()));
  std::error_code ec;
  fs::remove_all(tmp, ec);
  const fs::path game = tmp / "game", mods = tmp / "mods";
  Put(game / "data" / "Enemy" / "a.bin", "stock a");
  Put(game / "data" / "Enemy" / "b.bin", "stock b");
  Put(game / "default.xex", "xex");
  Put(mods / "r" / "a.bin", "mod a, longer");
  Put(mods / "r" / "new.bin", "mod new");
  Put(mods / "r" / "deep.bin", "mod deep");
  const std::string r = U8(mods / "r") + "\\";
  Put(mods / "redirects.txt", "hodredirects 1\nroot game " + U8(game) +
                                  "\ndata/enemy/a.bin\t" + r + "a.bin\ndata/Enemy/New.bin\t" + r +
                                  "new.bin\ndata/NewDir/deep.bin\t" + r + "deep.bin\n");
  const hod::files::Table table = hod::files::ReadTable(mods / "redirects.txt", game);
  CHECK(table.on, "table: %s", table.off_reason.c_str());

  // One folder for game: and update: (HarmonyRecomp's title update 2 builds)
  {
    auto fsys = StockFs(factory, game, game);
    std::vector<std::string> log;
    const bool mounted = hod::files::Mount(fsys.get(), game, game, table, &log);
    CHECK(mounted, "mounted");
    CHECK(Logged(log, "redirects: on (3 files: 1 replaced, 2 new, 1 new folders; 0 skipped; hodredirects new-folders)"),
          "the on line (%s)", log.empty() ? "" : log.back().c_str());
    CHECK(!Logged(log, "could not be laid"), "both overlays laid");
    // the links keep their stock targets (the overlay sits on the mounts)
    CHECK(fsys->FindLink("game:") == std::optional<std::string>(kStock), "game: -> the stock mount");
    CHECK(fsys->FindLink("d:") == std::optional<std::string>(kStock), "d: -> the stock mount");
    CHECK(fsys->FindLink("update:") == std::optional<std::string>(kStockUpdate), "update: -> the stock mount");

    CHECK(Read(fsys.get(), "game:\\data\\enemy\\A.BIN") == "mod a, longer", "replaced file reads as the mod's");
    CHECK(Read(fsys.get(), "game:\\data\\Enemy\\b.bin") == "stock b", "stock file reads as stock");
    CHECK(Read(fsys.get(), "update:\\data\\Enemy\\new.bin") == "mod new", "new file through update:");
    CHECK(Read(fsys.get(), "update:\\data\\enemy\\a.bin") == "mod a, longer", "replaced file through update:");
    CHECK(Read(fsys.get(), "d:\\data\\newdir\\deep.bin") == "mod deep", "new folder's file");
    CHECK(Read(fsys.get(), "game:\\default.xex") == "xex", "root file");
    // the same files for OpenHoD's own code (GameFile; B-fork-script-game-art-not-found)
    using hod::files::GameFile;
    CHECK(Slurp(GameFile("data/enemy/A.BIN")) == "mod a, longer", "GameFile: a replaced file is the mod's");
    CHECK(Slurp(GameFile("data\\Enemy\\b.bin")) == "stock b", "GameFile: the game's own file");
    CHECK(Slurp(GameFile("data/newdir/deep.bin")) == "mod deep", "GameFile: a new file in a new folder");
    for (const char* bad : {"", "data", "data/Enemy", "data/none.bin", "data/Enemy/a.bin/x", "data/../default.xex", "/data/Enemy/a.bin",
                            "C:/Windows/win.ini", "data//Enemy/a.bin", "data/./Enemy/a.bin"})
      CHECK(GameFile(bad).empty(), "GameFile: nothing for '%s'", bad);
    if (auto st = fsys->Stat("game:\\data\\enemy\\a.bin")) {
      CHECK(st->size == std::string("mod a, longer").size(), "the listed size is the mod file's");
      CHECK(st->name == "a.bin", "the listed name is the game's (%s)", st->name.c_str());
    } else {
      CHECK(false, "a.bin has details (%s)", st.error().message.c_str());
    }
    const auto listing = List(fsys.get(), "game:\\data\\Enemy");
    CHECK((listing == std::vector<std::string>{"New.bin", "a.bin", "b.bin"}), "listing merges, each name once (%zu)",
          listing.size());
    const auto top = List(fsys.get(), "game:\\data");
    CHECK((top == std::vector<std::string>{"Enemy", "NewDir"}), "a new folder lists beside the game's (%zu)", top.size());

    // writes: never reach the disk
    {
      auto w = fsys->Open("game:\\data\\Enemy\\a.bin",
                          {.disposition = rfs::Disposition::kOpen,
                           .access = rfs::Access::kReadAccess | rfs::Access::kWriteAccess | rfs::Access::kWriteData});
      CHECK(w.has_value(), "a write open of a replaced file opens");
      if (w) {
        CHECK(!rex::HasFlags(w->file->GetAccess(), rfs::Access::kWriteData) &&
                  !rex::HasFlags(w->file->GetAccess(), rfs::Access::kWriteAccess),
              "... with read access only");
        const rex::u8 junk[4] = {1, 2, 3, 4};
        CHECK(!w->file->Write(std::span<const rex::u8>(junk, 4), 0).has_value(), "a write is refused");
      }
    }
    CHECK(Slurp(mods / "r" / "a.bin") == "mod a, longer" && Slurp(game / "data" / "Enemy" / "a.bin") == "stock a",
          "no file changed");
    auto made = fsys->Open("game:\\data\\Enemy\\made.bin",
                           {.disposition = rfs::Disposition::kCreate, .access = rfs::Access::kWriteAccess});
    CHECK(!made && !fs::exists(game / "data" / "Enemy" / "made.bin"), "create refused");
    made = fsys->Open("game:\\data\\NewDir\\made.bin",
                      {.disposition = rfs::Disposition::kOverwriteIf, .access = rfs::Access::kWriteAccess});
    CHECK(!made, "create in a new folder refused");
    made = fsys->Open("game:\\data\\Enemy\\a.bin",
                      {.disposition = rfs::Disposition::kOverwrite, .access = rfs::Access::kWriteAccess});
    CHECK(!made && Slurp(mods / "r" / "a.bin") == "mod a, longer", "truncate refused");
    CHECK(!fsys->Remove("game:\\data\\Enemy\\a.bin") && fs::exists(mods / "r" / "a.bin") &&
              fs::exists(game / "data" / "Enemy" / "a.bin"),
          "delete refused");
    CHECK(!fsys->Remove("game:\\data\\NewDir") && !fsys->CreateDirectories("game:\\data\\x\\y"),
          "folder delete and create refused");
    CHECK(!fs::exists(game / "data" / "x") && !fs::exists(game / "data" / "NewDir"), "nothing made on disk");
    // a new folder opens (a listing handle) and has no bytes
    auto folder = fsys->Open("game:\\data\\NewDir", {});
    CHECK(folder.has_value(), "a new folder opens");
    if (folder) {
      rex::u8 b[4];
      CHECK(!folder->file->Read(std::span<rex::u8>(b, 4), 0).has_value(), "a folder has no bytes");
    }
  }

  // Two folders: the update rows go to the update mount only
  {
    const fs::path upd = tmp / "upd";
    Put(upd / "data" / "u.bin", "stock u");
    Put(mods / "r" / "u.bin", "mod u");
    Put(mods / "two.txt", "hodredirects 1\nroot game " + U8(game) + "\nroot update " + U8(upd) +
                              "\nupdate:data/u.bin\t" + r + "u.bin\n");
    const auto t2 = hod::files::ReadTable(mods / "two.txt", game);
    auto f2 = StockFs(factory, game, upd);
    std::vector<std::string> l2;
    CHECK(hod::files::Mount(f2.get(), game, upd, t2, &l2), "update overlay laid");
    CHECK(Logged(l2, "redirects: on (1 files: 1 replaced, 0 new"), "update counts (%s)", l2.empty() ? "" : l2.back().c_str());
    CHECK(Read(f2.get(), "update:\\data\\u.bin") == "mod u" && Read(f2.get(), "game:\\data\\Enemy\\a.bin") == "stock a",
          "update overlay reads, game: stock");
    CHECK(Read(f2.get(), "game:\\data\\u.bin").starts_with("<open failed"), "the update row is not on game:");
  }

  // No row of the table changes anything: nothing laid, the game's own files
  {
    Put(mods / "none.txt", "hodredirects 1\nroot game " + U8(game) + "\nupdate:data/none.bin\t" + r + "gone.bin\n");
    const auto t3 = hod::files::ReadTable(mods / "none.txt", game);
    auto f3 = StockFs(factory, game, game);
    std::vector<std::string> l3;
    CHECK(!hod::files::Mount(f3.get(), game, game, t3, &l3), "nothing laid");
    CHECK(Logged(l3, "redirects: off (no row of the table changes the game's folders"), "the off line");
    CHECK(Read(f3.get(), "game:\\data\\Enemy\\a.bin") == "stock a", "game: unchanged");
    CHECK(Slurp(hod::files::GameFile("data/enemy/a.bin")) == "stock a" && hod::files::GameFile("data/newdir/deep.bin").empty(),
          "GameFile: no overlay laid, the last launch's mod files are gone");
    hod::files::SetGameFiles({}, nullptr);
    CHECK(hod::files::GameFile("data/enemy/a.bin").empty(), "GameFile: no game folder");
  }

  // content: rows (T-recomp-fork-content-files): laid on each DLC package's mount as the game makes it
  // (rex::xam::ContentPackage: \\Device\\Content\\N\\, a writable host folder, then a link such as dlc0:)
  {
    const fs::path dlc = tmp / "user" / "0000000000000000" / "58410A7A" / "00000002";
    const fs::path pkg = dlc / "PkgA";
    Put(pkg / "data" / "x.dat", "stock x");
    Put(pkg / "data" / "keep.dat", "stock keep");
    Put(dlc / "PkgB" / "y.dat", "stock y");
    Put(dlc / "PKGFILE", "CON not really");
    Put(mods / "r" / "cx.bin", "mod x");
    Put(mods / "r" / "cnew.bin", "mod new");
    Put(mods / "content.txt", "hodredirects 1\nroot game " + U8(game) + "\nroot content " + U8(dlc) +
                                  "\ncontent:pkga/DATA/x.dat\t" + r + "cx.bin\ncontent:PkgA/data/sub/new.dat\t" + r +
                                  "cnew.bin\ncontent:pkgfile/a.dat\t" + r + "cx.bin\n");
    const auto t4 = hod::files::ReadTable(mods / "content.txt", game);
    CHECK(t4.on, "content table: %s", t4.off_reason.c_str());
    auto f4 = StockFs(factory, game, game);
    std::vector<std::string> l4, later;
    CHECK(hod::files::Mount(f4.get(), game, game, t4, &l4, [&later](const std::string& l) { later.push_back(l); }),
          "content rows set up");
    CHECK(Logged(l4, "3 content: rows, served at their DLC package's mount"), "content rows said");
    CHECK(Read(f4.get(), "game:\\data\\Enemy\\a.bin") == "stock a", "game: unchanged");

    auto pkg_entry = [](const std::string& path, const fs::path& source) {
      rfs::MountEntry e;
      e.path = path;
      e.type = rfs::ProviderType::kHostDirectory;
      e.source = source;
      e.flags = rfs::MountFlags::kSTFS | rfs::MountFlags::kWritable;
      return e;
    };
    auto mounted = f4->Mount(pkg_entry("\\Device\\Content\\0\\", pkg));
    CHECK(mounted.has_value(), "package A mounts (%s)", mounted ? "" : mounted.error().message.c_str());
    CHECK(f4->Link("dlc0:", "\\Device\\Content\\0\\").has_value(), "dlc0: linked");
    CHECK(Read(f4.get(), "dlc0:\\data\\x.dat") == "mod x", "a package file reads as the mod's");
    CHECK(Read(f4.get(), "dlc0:\\data\\keep.dat") == "stock keep", "the package's other file is its own");
    CHECK(Read(f4.get(), "dlc0:\\Data\\Sub\\New.dat") == "mod new", "a new file in a new folder of the package");
    const auto plist = List(f4.get(), "dlc0:\\data");
    CHECK((plist == std::vector<std::string>{"keep.dat", "sub", "x.dat"}), "the package listing merges (%zu)",
          plist.size());
    CHECK(Logged(later, "content package PkgA (\\Device\\Content\\0\\): 2 files: 1 replaced, 1 new, 1 new folders"),
          "the package line (%s)", later.empty() ? "" : later.back().c_str());
    // the package's own saves still go to its folder; a mod's file is never written
    {
      auto made = f4->Open("dlc0:\\save.bin", {.disposition = rfs::Disposition::kCreate, .access = rfs::Access::kWriteAccess});
      CHECK(made.has_value() && fs::exists(pkg / "save.bin"), "a new file of the package goes to its folder");
      auto w = f4->Open("dlc0:\\data\\x.dat",
                        {.disposition = rfs::Disposition::kOpen, .access = rfs::Access::kReadAccess | rfs::Access::kWriteData});
      if (w) {
        const rex::u8 junk[4] = {1, 2, 3, 4};
        (void)w->file->Write(std::span<const rex::u8>(junk, 4), 0);
      }
    }
    CHECK(Slurp(mods / "r" / "cx.bin") == "mod x", "the mod's file is never written");
    // the same package mounted again (the next start of the package): the rows again
    CHECK(f4->Unlink("dlc0:").has_value() && f4->Unmount("\\Device\\Content\\0\\").has_value(), "unmounted");
    CHECK(f4->Mount(pkg_entry("\\Device\\Content\\1\\", pkg)).has_value(), "mounted again");
    CHECK(f4->Link("dlc1:", "\\Device\\Content\\1\\").has_value(), "dlc1: linked");
    CHECK(Read(f4.get(), "dlc1:\\DATA\\X.DAT") == "mod x", "the overlay again");
    // a package with no row, and a mount outside the content root: no overlay
    CHECK(f4->Mount(pkg_entry("\\Device\\Content\\2\\", dlc / "PkgB")).has_value(), "package B mounts");
    CHECK(f4->Link("dlc2:", "\\Device\\Content\\2\\").has_value(), "dlc2: linked");
    CHECK(Read(f4.get(), "dlc2:\\y.dat") == "stock y", "package B is its own");
    CHECK(f4->Mount(pkg_entry("\\Device\\Elsewhere", game)).has_value(), "another mount");
    for (const auto& m : f4->GetMounts()) {
      if (m.path == "\\Device\\Content\\2\\" || m.path == "\\Device\\Elsewhere") {
        CHECK(m.vfs_overlays.empty(), "no overlay on %s", m.path.c_str());
      }
    }
    // a package file (not a folder) inside the content root: said, not served
    {
      rfs::MountEntry e = pkg_entry("\\Device\\Content\\3\\", dlc / "PKGFILE");
      e.type = rfs::ProviderType::kSTFS;
      std::vector<std::string> l5;
      CHECK(!hod::files::MountContent(t4, &e, &l5) && e.vfs_overlays.empty(), "a package file gets no overlay");
      CHECK(Logged(l5, "content package PKGFILE is a package file, not a folder"), "the package file line");
    }
    // the content root itself is no package
    {
      rfs::MountEntry e = pkg_entry("\\Device\\Content\\4\\", dlc);
      std::vector<std::string> l6;
      CHECK(!hod::files::MountContent(t4, &e, &l6) && e.vfs_overlays.empty() && l6.empty(), "the content root: nothing");
    }
    CHECK(Slurp(pkg / "data" / "x.dat") == "stock x" && Read(f4.get(), "dlc1:\\data\\x.dat") == "mod x",
          "a write to a file the overlay serves changes neither the package's file nor what the game reads");
    f4->SetMountHook({});
  }

  // The provider alone: lookups in any letter case, a mod file gone after the mount
  {
    hod::files::Tree tree = hod::files::BuildTree(table, game);
    int dropped = 0;
    auto p = hod::files::MakeProvider(*tree.root, &dropped);
    CHECK(dropped == 0, "nothing dropped");
    auto root = p->Stat("");
    CHECK(root && rex::HasFlags(root->attributes, rfs::FileAttributes::kDirectory), "the root is a folder");
    auto kids = p->List("");
    CHECK(kids && kids->size() == 1 && (*kids)[0].name == "data", "the root lists only the way to the files");
    auto enemy = p->List("DATA\\enemy");
    CHECK(enemy && enemy->size() == 2, "a game folder lists only the table's files (%zu)", enemy ? enemy->size() : 0);
    CHECK(!p->Stat("data\\Enemy\\b.bin"), "a stock file is not the overlay's");
    auto reader = p->Open("data\\enemy\\a.bin");
    CHECK(reader && (*reader)->GetSize() == 13, "a reader has the mod file's size");
    if (reader) {
      std::string buf(5, '\0');
      auto got = (*reader)->Read(std::span<rex::u8>(reinterpret_cast<rex::u8*>(buf.data()), 5), 4);
      CHECK(got && *got == 5 && buf == "a, lo", "a read at an offset");
      got = (*reader)->Read(std::span<rex::u8>(reinterpret_cast<rex::u8*>(buf.data()), 5), 13);
      CHECK(got && *got == 0, "a read at the end gives nothing");
    }
    fs::remove(mods / "r" / "deep.bin", ec);
    CHECK(!p->Open("data\\NewDir\\deep.bin"), "a mod file gone after the mount: not found");
  }

  fs::remove_all(tmp, ec);
  std::printf("%s: %d checks, %d failed\n", g_failures ? "FAIL" : "PASS", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
