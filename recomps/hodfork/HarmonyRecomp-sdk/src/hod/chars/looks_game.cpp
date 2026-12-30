// OpenHoD: looks in the game (looks_game.h).
#include "looks_game.h"

#include <cstring>
#include <map>
#include <mutex>
#include <set>
#include <utility>

#include <rex/kernel/heap.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>

#include "../ids/ids_game.h"
#include "../items/weapon_files.h"
#include "../platform/nocase.h"
#include "chars.h"
#include "../ports/looks_picker_game.h"
#include "../ports/palette_late_game.h"
#include "current.h"
#include "looks_api.h"
#include "looks_net.h"
#include "palette_game.h"

namespace hod::chars::looks {
namespace {

constexpr uint32_t kCurColor = 4034;  // GameData: the local player's color

std::mutex g_path_mu;
std::map<std::pair<uint32_t, std::string>, uint32_t> g_paths;  // (package, file) -> the guest string
std::set<std::pair<uint32_t, std::string>> g_path_failed;      // logged once

}  // namespace

void Arm(bool title_update) {
  {
    std::lock_guard<std::mutex> lock(g_path_mu);
    g_paths.clear();
    g_path_failed.clear();
  }
  picker::Reset();
  ClearOverride();
  LobbyOver();
  SetOwnLook(&LocalLookUuid);
  ArmApi();
  ClearPlayers();
  if (!title_update) {
    palette::Arm(nullptr);
    return;
  }
  palette::late::Arm();
  std::vector<Look> all;
  std::vector<std::string> log;
  for (const auto& p : ids::InstalledPackages()) {
    std::string text;
    if (!ids::ReadPackageFile(p.number, "openhod_looks.json", &text)) continue;
    const auto exists = [&p](const std::string& file) {
      std::error_code ec;
      return std::filesystem::is_regular_file(platform::FindFileNoCase(p.path, file), ec);
    };
    for (auto& l : Read(text, p.number, p.folder, exists, &log)) all.push_back(std::move(l));
  }
  auto list = std::make_shared<const List>(std::move(all), &log);
  for (const auto& l : log) REXLOG_WARN("openhod: looks: {}", l);
  REXLOG_INFO("openhod: looks: {} installed", list->All().size());
  palette::Arm(std::move(list));
}

bool CharacterUuid(uint32_t id, Uuid* out) {
  if (chars::Global().UuidOfRun(id, out)) return true;
  if (!IsOfficialId(id)) return false;
  *out = ids::OfficialUuid(ids::Kind::Character, id);
  return true;
}

uint32_t GuestPath(uint8_t* base, uint32_t package, const std::string& file) {
  std::lock_guard<std::mutex> lock(g_path_mu);
  const std::pair<uint32_t, std::string> key{package, file};
  if (const auto it = g_paths.find(key); it != g_paths.end()) return it->second;
  std::string drive;
  const char* why = nullptr;
  uint32_t at = 0;
  if (!items::weapon_files::DriveOf(base, package, &drive)) {
    why = "the game has no such package open";
  } else {
    const std::string path = drive + ":" + file;
    auto* runtime = REX_RUNTIME();
    if (path.size() > items::weapon_files::kMaxPath)
      why = "its path is too long";
    else if (!runtime || !(at = runtime->GetGuestHeap().SystemHeapAlloc(uint32_t(path.size() + 1))))
      why = "no guest memory for its path";
    else
      std::memcpy(base + at, path.c_str(), path.size() + 1);
  }
  if (at) {
    g_paths.emplace(key, at);
  } else if (g_path_failed.insert(key).second) {
    REXLOG_WARN("openhod: looks: package {}: {} is not drawn: {}", package, file, why);
  }
  return at;
}

uint32_t GuestPath(uint8_t* base, const Look& l) {
  return l.runtime ? palette::GuestPath(base, l.uuid) : GuestPath(base, l.package, l.body);
}

std::shared_ptr<const Look> LocalLook(uint8_t* base) {
  Uuid u;
  if (!CharacterUuid(CurrentId(base), &u)) return nullptr;
  return Local(u, base[kGameData + kCurColor]);
}

Uuid LocalLookUuid(uint8_t* base) {
  const auto l = LocalLook(base);
  return l ? l->uuid : Uuid{};
}

}  // namespace hod::chars::looks
