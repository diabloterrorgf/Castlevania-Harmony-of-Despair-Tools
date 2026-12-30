// openhod: the save file's disk side (savefile.h Disk): the game's own file system, so its tree and the disk agree.
#include "savefile_game.h"

#include <chrono>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <span>
#include <thread>

#include <rex/filesystem/file_system.h>

#include "../../saves.h"
#include "../play/scratch.h"
#include "../ids/json_min.h"
#include "savefile.h"

namespace hod::savefile {

namespace {

namespace fs = rex::filesystem;
fs::IFileSystem* g_fs = nullptr;
void (*g_notice)(const std::string&) = nullptr;

bool Flush(const std::string& path, std::string* why) {
  fs::OpenOptions o;
  o.access = fs::Access::kReadAccess | fs::Access::kWriteAccess;
  o.require_file = true;
  auto opened = g_fs->Open(path, o);
  if (!opened) {
    *why = opened.error().GetDescription();
    return false;
  }
  if (auto r = opened->file->Flush(); !r) {
    *why = r.error().GetDescription();
    return false;
  }
  return true;
}

// The save on the disk (saves.h's folder; the game's content name).
std::filesystem::path HostFolder() { return harmony::saves::SaveFolder() / "dchd_savedata"; }

// A read-only save (one copied from a CD or a backup) can't be renamed over on Windows. The game used to delete it with its
// folder, so the attribute is no wish to keep the file as it is. (The SDK's own SetAttributes changes only its tree. A
// scratch start saves elsewhere: the player's own file is left alone.)
void ClearReadOnly() {
  if (play::scratch::StartMode() == play::scratch::Mode::kScratch) return;
  using std::filesystem::perms;
  std::error_code ec;
  const auto file = HostFolder() / "savedata.dat";
  const auto was = std::filesystem::status(file, ec).permissions();
  if (ec || was == perms::unknown || (was & perms::owner_write) != perms::none) return;
  std::filesystem::permissions(file, perms::owner_write, std::filesystem::perm_options::add, ec);
}

// The new file's bytes on the disk before its name replaces the save: a power cut finds the one or the other, whole.
bool Publish(const std::string& from, const std::string& to, std::string* why) {
  if (!Flush(from, why)) return false;
  // (a scanner or a sync client may hold the save for a moment)
  for (int attempt = 0; attempt < 10; ++attempt) {
    if (attempt) std::this_thread::sleep_for(std::chrono::milliseconds(50));
    auto r = g_fs->Rename(from, to, true);
    if (r) return true;
    *why = r.error().GetDescription();
    ClearReadOnly();
  }
  return false;
}

void Discard(const std::string& path) { (void)g_fs->Remove(path); }

bool Keep(const std::string& path, const std::vector<uint8_t>& bytes, std::string* why) {
  fs::OpenOptions o;
  o.disposition = fs::Disposition::kOverwriteIf;
  o.access = fs::Access::kReadAccess | fs::Access::kWriteAccess;
  bool ok = false;
  {
    auto opened = g_fs->Open(path, o);
    if (!opened) {
      *why = opened.error().GetDescription();
      return false;
    }
    auto put = opened->file->Write(std::span<const uint8_t>(bytes), 0);
    if (!put) {
      *why = put.error().GetDescription();
    } else if (*put != bytes.size()) {
      *why = "the disk is full";
    } else if (auto r = opened->file->Flush(); !r) {
      *why = r.error().GetDescription();
    } else {
      ok = true;
    }
  }
  if (!ok) Discard(path);
  return ok;
}

bool Exists(const std::string& path) { return g_fs->Stat(path).has_value(); }

bool Packed() {
  std::error_code ec;
  return std::filesystem::is_regular_file(HostFolder(), ec);
}

// (read past the game's file system: its tree would not know of another program's write)
int Current(std::vector<uint8_t>* bytes) {
  if (play::scratch::StartMode() == play::scratch::Mode::kScratch || Packed()) return 0;
  const auto file = HostFolder() / "savedata.dat";
  for (int attempt = 0; attempt < 10; ++attempt) {
    if (attempt) std::this_thread::sleep_for(std::chrono::milliseconds(50));
    std::error_code ec;
    if (!std::filesystem::exists(file, ec) && !ec) return 0;
    std::ifstream in(file, std::ios::binary);
    if (!in) continue;
    bytes->assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    const auto size = std::filesystem::file_size(file, ec);
    if (!in.bad() && !ec && bytes->size() == size) return 1;  // (a read that broke off looks like the file's end)
  }
  return -1;
}

// A small file whole; "" when it is not there or can't be read (*held: it is there).
std::string TextOf(const std::filesystem::path& file, bool* held = nullptr) {
  for (int attempt = 0; attempt < 10; ++attempt) {
    if (attempt) std::this_thread::sleep_for(std::chrono::milliseconds(50));
    std::error_code ec;
    if (!std::filesystem::exists(file, ec) && !ec) return {};
    const auto size = std::filesystem::file_size(file, ec);
    if (ec) continue;
    if (size > json::kMaxBytes) return {};  // (no record of numbers: its reader takes no more)
    std::ifstream in(file, std::ios::binary);
    std::string text(size_t(size), '\0');
    if (in && in.read(text.data(), std::streamsize(text.size())) && in.peek() == std::ifstream::traits_type::eof()) return text;
  }
  if (held) *held = true;
  return {};
}

// <save root>/hodmods/_profiles/<profile>/ (HoD Tools: saveremap.py snapshot_path, charsave.py characters_path). A scratch start plays on
// a copy of the player's save, so it is the player's files there too.
void OldBeside(Beside* out) {
  const auto profile = harmony::saves::SaveFolder().parent_path().parent_path();
  const auto dir = profile.parent_path() / "hodmods" / "_profiles" / profile.filename();
  out->numbers = TextOf(dir / "numbers.json", &out->numbers_held);
  out->characters = TextOf(dir / "characters.json", &out->characters_held);
  std::error_code a, b;
  const auto listed = std::filesystem::last_write_time(dir / "characters.json", a), numbered = std::filesystem::last_write_time(dir / "numbers.json", b);
  out->characters_newer = !a && !b && listed > numbered;
}

// <user data>/save-backups/<date time>-old-save/savedata.dat and savedata.dat.numbers.json: HoD Tools' Import save takes the two.
bool KeepOld(const std::vector<uint8_t>& bytes, const std::string& numbers, std::string* where, std::string* why) {
  if (play::scratch::StartMode() == play::scratch::Mode::kScratch) return true;  // (the player's own file is not written)
  std::error_code ec;
  std::string stamp = harmony::saves::Stamp() + "-old-save";
  auto dir = harmony::saves::BackupFolder() / stamp;
  for (int n = 2; std::filesystem::exists(dir, ec) && n < 1000; ++n) dir = harmony::saves::BackupFolder() / (stamp + "-" + std::to_string(n));
  std::filesystem::create_directories(dir, ec);
  if (ec) {
    *why = ec.message();
    return false;
  }
  const auto put = [&](const char* name, const char* p, size_t n) {
    std::ofstream out(dir / name, std::ios::binary);
    out.write(p, std::streamsize(n));
    out.close();
    if (out) return true;
    *why = "the copy can't be written";
    return false;
  };
  if (!put("savedata.dat.numbers.json", numbers.data(), numbers.size()) ||
      !put("savedata.dat", reinterpret_cast<const char*>(bytes.data()), bytes.size())) {
    std::filesystem::remove_all(dir, ec);
    return false;
  }
  const auto text = dir.u8string();
  where->assign(text.begin(), text.end());
  return true;
}

}  // namespace

void Arm(rex::filesystem::IFileSystem& file_system, void (*notice)(const std::string&)) {
  g_fs = &file_system;
  g_notice = notice;
  SetDisk(Disk{&Publish, &Discard, &Keep, [](const std::string& t) { if (g_notice) g_notice(t); }, &Exists, &Packed, &Current, &OldBeside, &KeepOld});
}

}  // namespace hod::savefile
