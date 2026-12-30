// OpenHoD: a weapon's own art from the item table of format 2 mods (weapon_files.h).
#include "weapon_files.h"
#include "../guestaddr.h"

#include <atomic>
#include <cstring>
#include <mutex>
#include <set>

#include "items.h"
#include "itemtable.h"

namespace hod::items::weapon_files {

namespace {

constexpr uint32_t kWeaponType = 3;
// The game's package table: [kPackages] -> +4 begin, +8 end of 36-byte entries: the drive's name (8 bytes with its
// NUL; sub_8246D160 makes a weapon table's prefix from it), +32 the package's number.
constexpr uint32_t kPackages = 0x8291D9D4, kPackageBytes = 36, kPackageNumber = 32, kDriveBytes = 8;
constexpr char kFolder[] = "data/opd/weapon/";

std::atomic<void (*)(const std::string&)> g_log{nullptr};

void LogOnce(const std::string& line) {
  static std::mutex mu;
  static std::set<std::string> said;
  {
    std::lock_guard<std::mutex> lock(mu);
    if (said.size() >= 256 || !said.insert(line).second) return;
  }
  if (auto* log = g_log.load(std::memory_order_acquire)) log(line);
}

uint32_t L32(const uint8_t* base, uint32_t a) {
  uint32_t v;
  std::memcpy(&v, ::hod::GuestAt(base, a), 4);
  return __builtin_bswap32(v);
}

void Types(const uint8_t* base, uint32_t out[17]) {
  for (uint32_t k = 0; k < 17; ++k) out[k] = L32(base, kTypeTable + 4 * k);
}

ArtAnswer ArtOfIndex(uint8_t* base, uint32_t index) {
  const auto table = Current();
  if (!table->ItemCount()) return {};
  uint32_t types[17], id = 0;
  Types(base, types);
  return IdOf(types, kWeaponType, index, &id) ? table->WeaponArtOf(id) : ArtAnswer{};
}

bool GamePath(const uint8_t* base, const ArtAnswer& a, uint32_t part, std::string* path) {
  if (a.kind != ArtAnswer::Kind::kFiles || part >= a.files.size()) return false;
  const std::string who = "package " + std::to_string(a.package) + ": " + kFolder + a.files[part];
  std::string drive, why;
  if (!DriveOf(base, a.package, &drive))
    why = "the game has no such package open";
  else if (PathOf(drive, a.files[part], path, &why))
    return true;
  LogOnce(who + " is not drawn: " + why);
  return false;
}

uint32_t U16At(const std::string& d, size_t at) {
  return (uint32_t(uint8_t(d[at])) << 8) | uint8_t(d[at + 1]);
}

}  // namespace

bool DriveOf(const uint8_t* base, uint32_t package, std::string* drive) {
  const uint32_t t = L32(base, kPackages);
  if (!t) return false;
  const uint32_t begin = L32(base, t + 4), end = L32(base, t + 8);
  for (uint32_t e = begin; e && e + kPackageBytes <= end; e += kPackageBytes) {
    if (L32(base, e + kPackageNumber) != package) continue;
    const char* name = reinterpret_cast<const char*>(base + e);
    drive->assign(name, strnlen(name, kDriveBytes));
    return !drive->empty();
  }
  return false;
}

bool PackageAt(const uint8_t* base, uint32_t row, uint32_t* package) {
  const uint32_t t = L32(base, kPackages);
  if (!t) return false;
  const uint32_t begin = L32(base, t + 4), end = L32(base, t + 8);
  if (!begin || end < begin || row >= (end - begin) / kPackageBytes) return false;
  *package = L32(base, begin + row * kPackageBytes + kPackageNumber);
  return true;
}

void SetLog(void (*fn)(const std::string&)) { g_log.store(fn, std::memory_order_release); }

bool PathOf(const std::string& drive, const std::string& file, std::string* path, std::string* why) {
  const size_t slash = file.rfind('/');
  const std::string folder = slash == std::string::npos ? "" : file.substr(0, slash + 1);
  const std::string name = file.substr(folder.size());
  const size_t dot = name.rfind('.');
  const size_t stem = dot == std::string::npos ? name.size() : dot;
  std::string p = drive + ":" + kFolder + file;
  if (!stem || stem > kMaxStem) {
    *why = "its name is longer than " + std::to_string(kMaxStem) + " characters (without .opd)";
  } else if (folder.find("_arc") != std::string::npos || name.compare(0, 4, "_arc") == 0) {
    // (the game takes the name's length from the path's first "_arc", so one before the name gives a negative length)
    *why = "\"_arc\" can't be in its folder's name or start its own";
  } else if (p.size() > kMaxPath) {
    *why = "its path is longer than " + std::to_string(kMaxPath) + " characters";
  } else {
    *path = std::move(p);
    return true;
  }
  return false;
}

uint32_t ArtIndex(uint8_t* base, uint32_t index) {
  const ArtAnswer a = ArtOfIndex(base, index);
  if (a.kind != ArtAnswer::Kind::kLike) return index;
  uint32_t types[17];
  Types(base, types);
  const Decoded d = Decode(types, a.like_id);
  if (d.type == kWeaponType) return d.index;
  LogOnce("weapon " + std::to_string(index) + ": its art's \"like\" (item " + std::to_string(a.like_id) +
          ") is not a weapon: not used");
  return index;
}

uint32_t Parts(uint8_t* base, uint32_t index, uint32_t stock) {
  const ArtAnswer a = ArtOfIndex(base, index);
  return a.kind == ArtAnswer::Kind::kFiles ? static_cast<uint32_t>(a.files.size()) : stock;
}

bool HasFiles(uint8_t* base, uint32_t index) {
  return ArtOfIndex(base, index).kind == ArtAnswer::Kind::kFiles;
}

uint32_t PutPath(uint8_t* base, uint32_t index, uint32_t part, uint32_t to) {
  std::string path;
  if (!GamePath(base, ArtOfIndex(base, index), part, &path)) return 0;
  std::memcpy(base + to, path.c_str(), path.size() + 1);
  return static_cast<uint32_t>(path.size());
}

bool FirstFile(uint8_t* base, uint32_t item_id, uint32_t* package, std::string* in_package, std::string* path) {
  const ArtAnswer a = WeaponArtOf(item_id);
  if (!GamePath(base, a, 0, path)) return false;
  *package = a.package;
  *in_package = kFolder + a.files[0];
  return true;
}

bool DrawsAsWhip(const std::string& opd) {
  // (+24 the section count, +36 the sections' {offset, size}; 3 the frames, 4 the animations, each starting with its
  //  u16 count: tools/hodlib/opd.py)
  constexpr size_t kCount = 24, kSections = 36;
  if (opd.size() < kSections + 5 * 8 || U16At(opd, kCount) < 5) return false;
  const auto records = [&opd](size_t section) -> uint32_t {
    const size_t at = kSections + 8 * section;
    const size_t offset = (size_t(U16At(opd, at)) << 16) | U16At(opd, at + 2);
    return offset + 2 <= opd.size() ? U16At(opd, offset) : 0;
  };
  return records(3) >= 2 && records(4) >= 9;
}

}  // namespace hod::items::weapon_files
