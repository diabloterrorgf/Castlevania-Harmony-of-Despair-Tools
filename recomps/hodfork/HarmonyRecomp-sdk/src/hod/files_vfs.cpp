// OpenHoD: the mod file layer's overlay (files_vfs.h), on ReXGlue v0.14's IFileSystemProvider.
//
// The provider is built once from the merged tree and never changes, so its calls (from any thread) need no lock. A
// file is read from the mod's file on disk at offsets; the file system makes every provider file read-only (its
// attributes say so, and it never writes through a provider). Writes to a path the overlay holds go to the game's own
// mount, which is read-only unless the player set title.game_writable, as for the stock game folder.
#include "files_vfs.h"

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <exception>
#include <span>
#include <string_view>
#include <system_error>
#include <utility>

#include <rex/filesystem/file_stat.h>
#include <rex/filesystem/file_system.h>
#include <rex/filesystem/file_system_error.h>
#include <rex/filesystem/file_system_provider.h>
#include <rex/filesystem/mount.h>
#include <rex/result.h>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

namespace hod::files {

namespace fs = std::filesystem;
namespace rfs = rex::filesystem;

namespace {

// Host details of a file or folder: FILETIME ticks, as the file system wants them.
bool HostStat(const fs::path& p, bool want_dir, rfs::FileStat* out) {
#ifdef _WIN32
  WIN32_FILE_ATTRIBUTE_DATA a{};
  if (!GetFileAttributesExW(p.c_str(), GetFileExInfoStandard, &a)) return false;
  const bool dir = (a.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
  if (dir != want_dir) return false;
  auto ticks = [](const FILETIME& t) { return (uint64_t(t.dwHighDateTime) << 32) | t.dwLowDateTime; };
  out->create_time = ticks(a.ftCreationTime);
  out->access_time = ticks(a.ftLastAccessTime);
  out->write_time = ticks(a.ftLastWriteTime);
  out->size = dir ? 0 : (uint64_t(a.nFileSizeHigh) << 32) | a.nFileSizeLow;
#else
  struct stat st {};
  if (::stat(p.c_str(), &st) != 0) return false;
  const bool dir = S_ISDIR(st.st_mode);
  if (dir != want_dir || (!dir && !S_ISREG(st.st_mode))) return false;
  // (Unix seconds to FILETIME ticks: 100 ns since 1601)
  auto ticks = [](const struct timespec& t) {
    return (uint64_t(t.tv_sec) + 11644473600ull) * 10000000ull + uint64_t(t.tv_nsec) / 100;
  };
  out->create_time = ticks(st.st_mtim);
  out->access_time = ticks(st.st_atim);
  out->write_time = ticks(st.st_mtim);
  out->size = dir ? 0 : uint64_t(st.st_size);
#endif
  out->attributes = dir ? rfs::FileAttributes::kDirectory : rfs::FileAttributes::kNormal | rfs::FileAttributes::kReadOnly;
  return true;
}

// One open mod file, read at offsets (no shared file position, so reads from several threads don't mix).
class HostReader final : public rfs::IFileReader {
 public:
#ifdef _WIN32
  explicit HostReader(HANDLE h, uint64_t size) : h_(h), size_(size) {}
  ~HostReader() override { CloseHandle(h_); }
#else
  explicit HostReader(int fd, uint64_t size) : fd_(fd), size_(size) {}
  ~HostReader() override { ::close(fd_); }
#endif

  uint64_t GetSize() const override { return size_; }

  rex::Result<size_t> Read(std::span<uint8_t> buffer, uint64_t offset) override {
    size_t done = 0;
    while (done < buffer.size()) {
      const uint64_t at = offset + done;
      const size_t want = std::min<size_t>(buffer.size() - done, 1u << 30);
#ifdef _WIN32
      OVERLAPPED ov{};
      ov.Offset = static_cast<DWORD>(at);
      ov.OffsetHigh = static_cast<DWORD>(at >> 32);
      DWORD got = 0;
      if (!ReadFile(h_, buffer.data() + done, static_cast<DWORD>(want), &got, &ov)) {
        if (GetLastError() == ERROR_HANDLE_EOF) break;
        return rex::Err<size_t>(rfs::BuildError(rfs::FileSystemError::kIO, "a mod file could not be read"));
      }
#else
      const ssize_t got = ::pread(fd_, buffer.data() + done, want, static_cast<off_t>(at));
      if (got < 0) return rex::Err<size_t>(rfs::BuildError(rfs::FileSystemError::kIO, "a mod file could not be read"));
#endif
      if (got == 0) break;  // (the end of the file)
      done += static_cast<size_t>(got);
    }
    return done;
  }

 private:
#ifdef _WIN32
  HANDLE h_;
#else
  int fd_;
#endif
  uint64_t size_;
};

// The provider's tree: a pruned copy of the merged tree with each entry's details read once.
struct PNode {
  rfs::FileStat stat;  // name in the tree's spelling, attributes, size, times
  fs::path host;       // a file: the mod's file
  std::vector<std::unique_ptr<PNode>> kids;

  bool Dir() const { return rex::HasFlags(stat.attributes, rfs::FileAttributes::kDirectory); }
  const PNode* Child(std::string_view n) const {
    for (const auto& k : kids) {
      if (SameName(k->stat.name, std::string(n))) return k.get();
    }
    return nullptr;
  }
};

// Copies the table's part of `node` (a folder) into `out`; false when nothing of the table lies below it.
bool Prune(const Node& node, const std::string& path, PNode* out, int* dropped) {
  bool any = false;
  for (const auto& k : node.kids) {
    auto p = std::make_unique<PNode>();
    const std::string kpath = path.empty() ? k->name : path + "\\" + k->name;
    p->stat.name = k->name;
    p->stat.path = kpath;
    if (k->dir) {
      // (a game folder is listed only to reach the table's files in it; its times are the real folder's)
      if (!Prune(*k, kpath, p.get(), dropped)) continue;
      if (!HostStat(k->host, true, &p->stat)) p->stat.attributes = rfs::FileAttributes::kDirectory;
    } else {
      if (!k->from_table) continue;
      if (!HostStat(k->host, false, &p->stat)) {
        ++*dropped;
        continue;
      }
      p->host = k->host;
    }
    out->kids.push_back(std::move(p));
    any = true;
  }
  return any;
}

class TableProvider final : public rfs::IFileSystemProvider {
 public:
  TableProvider(const Node& tree, int* dropped) {
    root_.stat.attributes = rfs::FileAttributes::kDirectory;
    HostStat(tree.host, true, &root_.stat);
    root_.stat.name.clear();
    Prune(tree, "", &root_, dropped);
  }

  rex::Result<rfs::FileStat> Stat(std::string_view path) override {
    const PNode* n = Find(path);
    if (!n) return rex::Err<rfs::FileStat>(NotFound(path));
    return n->stat;
  }

  rex::Result<std::vector<rfs::FileStat>> List(std::string_view path) override {
    const PNode* n = Find(path);
    if (!n) return rex::Err<std::vector<rfs::FileStat>>(NotFound(path));
    if (!n->Dir()) {
      return rex::Err<std::vector<rfs::FileStat>>(
          rfs::BuildError(rfs::FileSystemError::kNotDirectory, "not a folder: " + std::string(path)));
    }
    std::vector<rfs::FileStat> out;
    out.reserve(n->kids.size());
    for (const auto& k : n->kids) out.push_back(k->stat);
    return out;
  }

  rex::Result<std::unique_ptr<rfs::IFileReader>> Open(std::string_view path) override {
    const PNode* n = Find(path);
    if (!n) return rex::Err<std::unique_ptr<rfs::IFileReader>>(NotFound(path));
    if (n->Dir()) {
      return rex::Err<std::unique_ptr<rfs::IFileReader>>(
          rfs::BuildError(rfs::FileSystemError::kIsDirectory, "a folder: " + std::string(path)));
    }
#ifdef _WIN32
    HANDLE h = CreateFileW(n->host.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    LARGE_INTEGER size{};
    if (h == INVALID_HANDLE_VALUE || !GetFileSizeEx(h, &size)) {
      if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
      return rex::Err<std::unique_ptr<rfs::IFileReader>>(
          rfs::BuildError(rfs::FileSystemError::kNotFound, "the mod's file is gone: " + std::string(path)));
    }
    return std::unique_ptr<rfs::IFileReader>(std::make_unique<HostReader>(h, static_cast<uint64_t>(size.QuadPart)));
#else
    const int fd = ::open(n->host.c_str(), O_RDONLY | O_CLOEXEC);
    struct stat st {};
    if (fd < 0 || ::fstat(fd, &st) != 0) {
      if (fd >= 0) ::close(fd);
      return rex::Err<std::unique_ptr<rfs::IFileReader>>(
          rfs::BuildError(rfs::FileSystemError::kNotFound, "the mod's file is gone: " + std::string(path)));
    }
    return std::unique_ptr<rfs::IFileReader>(std::make_unique<HostReader>(fd, static_cast<uint64_t>(st.st_size)));
#endif
  }

 private:
  static rex::Error NotFound(std::string_view path) {
    return rfs::BuildError(rfs::FileSystemError::kNotFound, "not in the mods' files: " + std::string(path));
  }

  // Path relative to the root, backslash (or slash) separated, any letter case.
  const PNode* Find(std::string_view path) const {
    const PNode* cur = &root_;
    size_t i = 0;
    while (i < path.size()) {
      size_t j = path.find_first_of("\\/", i);
      if (j == std::string_view::npos) j = path.size();
      if (j > i) {
        if (!cur->Dir()) return nullptr;
        cur = cur->Child(path.substr(i, j - i));
        if (!cur) return nullptr;
      }
      i = j + 1;
    }
    return cur;
  }

  PNode root_;
};

}  // namespace

std::shared_ptr<rfs::IFileSystemProvider> MakeProvider(const Node& tree, int* dropped) {
  return std::make_shared<TableProvider>(tree, dropped);
}

bool MountContent(const Table& table, rfs::MountEntry* entry, std::vector<std::string>* log) {
  if (table.root_content.empty() || entry->source.empty()) return false;
  if (!PathWithin(entry->source, table.root_content) || PathWithin(table.root_content, entry->source)) return false;
  const std::string name = [&] {
    const auto s = entry->source.filename().u8string();
    return std::string(s.begin(), s.end());
  }();
  bool has_rows = false;
  for (const auto& r : table.rows) has_rows = has_rows || r.root == Root::kContent;
  if (!has_rows) return false;
  std::error_code ec;
  if (entry->type != rfs::ProviderType::kHostDirectory || !fs::is_directory(entry->source, ec)) {
    log->push_back("redirects: content package " + name + " is a package file, not a folder: its own files");
    return false;
  }
  Tree tree = BuildTree(table, entry->source, true);
  for (const auto& line : tree.log) log->push_back(line);
  if (!tree.Changed()) return false;
  int dropped = 0;
  rfs::MountSource source;
  source.provider = MakeProvider(*tree.root, &dropped);
  entry->vfs_overlays.insert(entry->vfs_overlays.begin(), std::move(source));
  log->push_back("redirects: content package " + name + " (" + entry->path + "): " +
                 std::to_string(tree.replaced + tree.added) + " files: " + std::to_string(tree.replaced) +
                 " replaced, " + std::to_string(tree.added) + " new, " + std::to_string(tree.folders) +
                 " new folders; " + std::to_string(tree.skipped) + " skipped" +
                 (dropped ? "; " + std::to_string(dropped) + " left out (their details could not be read)" : ""));
  return true;
}

bool Mount(rfs::IFileSystem* fs, const fs::path& game_root, const fs::path& update_root, const Table& table,
           std::vector<std::string>* log, std::function<void(const std::string&)> later_log) {
  int content_rows = 0;
  for (const auto& r : table.rows) content_rows += r.root == Root::kContent;
  int replaced = 0, added = 0, folders = 0, skipped = table.skipped, dropped = 0;
  for (const auto& line : table.log) log->push_back(line);

  // The overlay of one folder, or null when the table doesn't change it; *kept gets its merged tree.
  auto build = [&](const fs::path& root, std::unique_ptr<Node>* kept) -> std::shared_ptr<rfs::IFileSystemProvider> {
    std::error_code ec;
    if (root.empty() || !fs::is_directory(root, ec)) return nullptr;  // (a package or disc image game: not served)
    Tree tree = BuildTree(table, root);
    replaced += tree.replaced, added += tree.added, folders += tree.folders, skipped += tree.skipped;
    for (const auto& line : tree.log) log->push_back(line);
    if (!tree.Changed()) return nullptr;
    auto provider = MakeProvider(*tree.root, &dropped);
    if (kept) *kept = std::move(tree.root);
    return provider;
  };
  auto lay = [&](const char* link, std::shared_ptr<rfs::IFileSystemProvider> p) -> bool {
    rfs::MountSource source;
    source.provider = std::move(p);
    if (auto r = fs->AddVFSOverlay(link, std::move(source)); !r) {
      log->push_back(std::string("redirects: the overlay for ") + link + " could not be laid (" + r.error().message +
                     "): the game's own files");
      return false;
    }
    return true;
  };

  bool any = false;
  std::unique_ptr<Node> game_tree;
  auto game = build(game_root, &game_tree);
  if (game) {  // (d: links to the same mount)
    const bool laid = lay(kGameLink, game);
    any = any || laid;
    if (!laid) game_tree.reset();
  }
  SetGameFiles(game_root, std::move(game_tree));
  if (!update_root.empty()) {
    const bool same = !game_root.empty() && PathWithin(update_root, game_root) && PathWithin(game_root, update_root);
    if (same) {
      if (game) any = lay(kUpdateLink, game) || any;  // (one folder: one tree; its counts are the game's)
    } else if (auto update = build(update_root, nullptr)) {
      any = lay(kUpdateLink, update) || any;
    }
  }
  if (content_rows) {
    // (packages mount later, when the game opens them: the hook lays each one's rows then)
    auto shared = std::make_shared<const Table>(table);
    auto lines_left = std::make_shared<std::atomic<int>>(kMaxContentLog);
    fs->SetMountHook([shared, lines_left, later_log](rfs::MountEntry& entry) {
      std::vector<std::string> lines;
      try {
        MountContent(*shared, &entry, &lines);
      } catch (const std::exception& e) {  // (never a package that can't mount over the mods' files; MountContent
                                           // adds the overlay as its last step that can fail before the log)
        lines.push_back(std::string("redirects: content package overlay stopped by an error (") + e.what() +
                        "): the package's own files");
      }
      if (!later_log) return;
      for (const auto& line : lines) {
        const int left = lines_left->fetch_sub(1);
        if (left > 0) later_log(line);
        if (left == 1) later_log("redirects: further content package lines are not logged");
      }
    });
    log->push_back("redirects: " + std::to_string(content_rows) +
                   " content: rows, served at their DLC package's mount");
  }
  if (dropped) log->push_back("redirects: " + std::to_string(dropped) + " files left out (their details could not be read)");
 any = any || content_rows > 0;
  log->push_back(any ? "redirects: on (" + std::to_string(replaced + added) + " files: " + std::to_string(replaced) +
                           " replaced, " + std::to_string(added) + " new, " + std::to_string(folders) +
                           " new folders; " + std::to_string(skipped) + " skipped; hodredirects new-folders)"
                     : "redirects: off (no row of the table changes the game's folders; " +
                           std::to_string(skipped) + " skipped)");
  return any;
}

}  // namespace hod::files
