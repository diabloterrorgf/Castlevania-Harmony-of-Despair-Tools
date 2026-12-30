// OpenHoD: laying the mod file layer over the game's mounts (files.h has the rules).
//
// ReXGlue v0.14 (FORK_SDK_NEWEST.md phase P6): the overlay is a read-only rex::filesystem::IFileSystemProvider laid
// over the game's own mounts with IFileSystem::AddVFSOverlay. The provider holds only the table's files and the folders
// that lead to them; the file system merges it with the game's source below (a path the overlay holds wins, a folder
// lists both sides), so the links game:, d: and update: keep their stock targets.
// It is laid at OnTitleLaunch, right after TitleRuntime::Load: what Load itself reads (default.xex, its patch, the
// modules the executable imports) is always the game's own; every data file the game opens later sees the overlay.
#pragma once

#include <filesystem>
#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "files.h"

namespace rex::filesystem {
class IFileSystem;
class IFileSystemProvider;
struct MountEntry;
}  // namespace rex::filesystem

namespace hod::files {

// The links the overlays go on (each names a stock mount: game: and d: the game's, update: the title update's).
inline constexpr const char kGameLink[] = "game:";
inline constexpr const char kUpdateLink[] = "update:";

// Lines the content package overlays log in all (every package mount may log; the rest are not).
inline constexpr int kMaxContentLog = 64;

// A read-only file tree that serves the table's part of a merged tree (BuildTree): every replaced or new file and the
// folders on the way to them, with the game's spelling of each existing name. *dropped counts the files whose details
// could not be read (left out). Never null.
std::shared_ptr<rex::filesystem::IFileSystemProvider> MakeProvider(const Node& tree, int* dropped);

// Builds the merged trees of the game folder (game:, d:) and the update folder (update:) and lays an overlay over each
// mount the table changes. A folder the table doesn't change gets none. When the two folders are one (HarmonyRecomp's
// title update 2 builds), one overlay serves both mounts. Returns whether anything was laid or set up; log gets the
// lines for the game log (the proxy's wording, "redirects: ...").
// content: rows (official DLC packages, T-recomp-fork-content-files): a package is mounted only when the game opens it
// (rex::xam::ContentPackage, one mount per package and start), so Mount sets the file system's mount hook (SDK fork,
// IFileSystem::SetMountHook): each package folder mounted from inside the table's "root content" gets an overlay of
// its rows (MountContent). later_log gets those lines, on the thread that mounts the package.
// The game folder's merged tree goes to SetGameFiles (files.h) when its overlay was laid, else null: OpenHoD's own code
// then finds the same files as the game.
bool Mount(rex::filesystem::IFileSystem* fs, const std::filesystem::path& game_root,
           const std::filesystem::path& update_root, const Table& table, std::vector<std::string>* log,
           std::function<void(const std::string&)> later_log = {});

// The mount hook's work for one mount (tests call it): when entry mounts a package folder inside table's "root
// content" and some content: row lies in it, adds the overlay of those rows to entry.vfs_overlays (first, so it wins)
// and returns true. A package file (not a folder) inside the content root is not served (said in log).
bool MountContent(const Table& table, rex::filesystem::MountEntry* entry, std::vector<std::string>* log);

}  // namespace hod::files
