// Title update 2 beside the game (B-fork-title-update-own-folder). The program is patched only when the loader finds default.xexp next to
// default.xex in game: (the SDK's ModuleObject::LoadFromFile), so in the game folder itself or in a folder laid over it
// (title.game_vfs_overlay). A folder that is only mounted as update: (title.update_root) patches nothing: the game would run at its first
// version under code made for the updated one.
#pragma once

#include <filesystem>
#include <system_error>

namespace harmony {

inline bool HoldsTitleUpdate(const std::filesystem::path& folder) {
  std::error_code ec;
  return !folder.empty() && std::filesystem::is_regular_file(folder / "default.xexp", ec);
}

// The program will be the updated one. over: title.game_vfs_overlay.
inline bool TitleUpdateApplied(const std::filesystem::path& game, const std::filesystem::path& over) {
  return !game.empty() && (HoldsTitleUpdate(game) || HoldsTitleUpdate(over));
}

// The update is in a folder of its own and nothing lies over the game yet: that folder has to.
inline bool LayUpdateOver(const std::filesystem::path& game, const std::filesystem::path& update, const std::filesystem::path& over) {
  return !game.empty() && over.empty() && !HoldsTitleUpdate(game) && HoldsTitleUpdate(update);
}

}  // namespace harmony
