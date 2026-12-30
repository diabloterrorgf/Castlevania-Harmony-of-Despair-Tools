// OpenHoD: custom palettes in the game (palette_game.h).
#include "palette_game.h"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <map>
#include <mutex>
#include <set>
#include <span>
#include <string>
#include <tuple>
#include <vector>

#include <rex/filesystem/file.h>
#include <rex/filesystem/file_open.h>
#include <rex/filesystem/file_stat.h>
#include <rex/filesystem/file_system.h>
#include <rex/filesystem/file_system_error.h>
#include <rex/filesystem/file_system_provider.h>
#include <rex/filesystem/mount.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/result.h>

#include "../items/weapon_files.h"
#include "chars.h"
#include "current.h"
#include "looks_game.h"
#include "palette_files.h"

namespace rfs = rex::filesystem;

namespace hod::chars::palette {
namespace {

constexpr uint32_t kRecBody = 517;  // a table record's body path (select.h kRecSlotOffset[5])
constexpr uint64_t kMaxOpd = 64u << 20, kMaxPage = 4u << 20;

struct Made {
  std::string drive, path;  // "game:", "game:\data\...\u1.opd"
  rfs::MountSource overlay;
  uint32_t guest = 0;
  // guest 0: not made yet. A make that failed is tried again later, a few times (its character may not be in the table yet).
  Retry make{2000, 16000, 4};
  // guest set: files whose mount went are laid again later, at the end every 30 s; `said` that they went, once until back.
  Retry relay{1000, 30000, 0};
  bool said = false;
};
std::mutex g_made_mu;  // never taken while the set's lock (palette_hold.cpp) is held
rfs::IFileSystem* g_fs = nullptr;
std::map<Uuid, Made> g_made;  // by content UUID
std::map<std::pair<Uuid, std::string>, Made> g_weapons;       // by content UUID and the game's file
std::map<std::pair<Uuid, std::string>, bool> g_follows;       // (character, the game's file): drawn in the costume's color
Budget g_budget;                // the made ones that aren't this PC's own
bool g_said_full = false;       // that the budget is used up, once a launch
std::set<uint64_t> g_said_of;   // senders whose share is used up, said once each
int g_overlays = 0;

uint64_t NowMs() {
  return uint64_t(std::chrono::duration_cast<std::chrono::milliseconds>(
                      std::chrono::steady_clock::now().time_since_epoch())
                      .count());
}

// (g_made_mu held; m.guest set) Its files are there, or laid again when that is due. 0: not there now.
uint32_t StillThere(Made& m, uint64_t now) {
  if (g_fs && g_fs->Stat(m.path)) {
    m.said = false, m.relay.Reset();
    return m.guest;
  }
  if (!m.relay.Due(now)) return 0;
  // (a package that was closed and opened again lost the files laid over it)
  if (g_fs && g_fs->AddVFSOverlay(m.drive, m.overlay)) {
    if (g_fs->Stat(m.path)) {
      REXLOG_INFO("openhod: palettes: {} is there again", m.path);
      m.said = false, m.relay.Reset();
      return m.guest;
    }
    (void)g_fs->RemoveVFSOverlay(m.drive, m.overlay);  // (no use: not stacked again at every try)
  }
  if (!m.said) REXLOG_WARN("openhod: palettes: {} is not there any more: the base color is drawn until it is", m.path);
  m.said = true;
  m.relay.Fail(now);
  return 0;
}
std::map<std::pair<Uuid, uint8_t>, Made> g_previews;  // the page's preview pair by character and base; guest 0: failed

struct LatePair {
  Made made;
  std::string stem;
  BodyInfo body;
  Bytes col;
};
std::map<std::tuple<uint32_t, Uuid, uint8_t>, LatePair> g_late;  // (slot, character, base); guest 0: failed

// ---- files in memory ----

class FileReader final : public rfs::IFileReader {
 public:
  FileReader(std::shared_ptr<const Tree> tree, const Bytes* d) : tree_(std::move(tree)), d_(d) {}
  uint64_t GetSize() const override { return d_->size(); }
  rex::Result<size_t> Read(std::span<uint8_t> buf, uint64_t off) override {
    if (off >= d_->size()) return size_t(0);
    const size_t n = std::min<size_t>(buf.size(), d_->size() - size_t(off));
    std::memcpy(buf.data(), d_->data() + off, n);
    return n;
  }

 private:
  std::shared_ptr<const Tree> tree_;  // (keeps the bytes)
  const Bytes* d_;
};

class Provider final : public rfs::IFileSystemProvider {
 public:
  explicit Provider(std::shared_ptr<const Tree> tree) : tree_(std::move(tree)) {}

  rex::Result<rfs::FileStat> Stat(std::string_view path) override {
    const Tree::Entry e = tree_->Find(path);
    if (e.kind == Tree::Kind::None) return rex::Err<rfs::FileStat>(NotFound(path));
    return StatOf(e);
  }
  rex::Result<std::vector<rfs::FileStat>> List(std::string_view path) override {
    const Tree::Entry e = tree_->Find(path);
    if (e.kind == Tree::Kind::None) return rex::Err<std::vector<rfs::FileStat>>(NotFound(path));
    if (e.kind == Tree::Kind::File)
      return rex::Err<std::vector<rfs::FileStat>>(
          rfs::BuildError(rfs::FileSystemError::kNotDirectory, "not a folder: " + std::string(path)));
    std::vector<rfs::FileStat> out;
    for (const auto& c : tree_->Children(path)) out.push_back(StatOf(c));
    return out;
  }
  rex::Result<std::unique_ptr<rfs::IFileReader>> Open(std::string_view path) override {
    const Tree::Entry e = tree_->Find(path);
    if (e.kind == Tree::Kind::None) return rex::Err<std::unique_ptr<rfs::IFileReader>>(NotFound(path));
    if (e.kind == Tree::Kind::Folder)
      return rex::Err<std::unique_ptr<rfs::IFileReader>>(
          rfs::BuildError(rfs::FileSystemError::kIsDirectory, "a folder: " + std::string(path)));
    return std::unique_ptr<rfs::IFileReader>(std::make_unique<FileReader>(tree_, e.bytes));
  }

 private:
  static rfs::FileStat StatOf(const Tree::Entry& e) {
    rfs::FileStat s;
    s.name = e.name;
    s.path = e.path;
    s.attributes = e.kind == Tree::Kind::Folder ? rfs::FileAttributes::kDirectory
                                                : rfs::FileAttributes::kNormal | rfs::FileAttributes::kReadOnly;
    s.size = e.bytes ? e.bytes->size() : 0;
    return s;
  }
  static rex::Error NotFound(std::string_view path) {
    return rfs::BuildError(rfs::FileSystemError::kNotFound, "not a custom palette's file: " + std::string(path));
  }
  std::shared_ptr<const Tree> tree_;
};

bool ReadGameFile(const std::string& path, uint64_t max, Bytes* out) {
  auto opened = g_fs->Open(path, rfs::OpenOptions{});
  if (!opened || !opened->file) return false;
  const uint64_t size = opened->file->GetInfo().size;
  if (!size || size > max) return false;
  out->resize(size_t(size));
  for (size_t done = 0; done < out->size();) {
    auto r = opened->file->Read(std::span<uint8_t>(out->data() + done, out->size() - done), done);
    if (!r || *r == 0) return false;
    done += *r;
  }
  return true;
}

// The character's own body as the table names it, its drive in front when it is a package's.
std::string BodyOf(uint8_t* base, const Uuid& character) {
  const uint32_t t = TableObject(base);
  if (!t) return {};
  const uint32_t first = current_detail::L32(base, t + kBegin), end = current_detail::L32(base, t + kEnd);
  for (uint32_t rec = first; rec && rec + kRecBytes <= end; rec += kRecBytes) {
    Uuid u;
    if (!looks::CharacterUuid(current_detail::L32(base, rec), &u) || u != character) continue;
    const char* s = reinterpret_cast<const char*>(base + rec + kRecBody);
    return std::string(s, strnlen(s, items::weapon_files::kMaxPath + 1));
  }
  return {};
}

// (g_fs set) The body at `body` (a guest path: "package12:data/opd/...", without a drive the game's) and its palette file.
// nullptr, or what is wrong.
const char* ReadPair(const std::string& body, std::string* drive, std::string* folder, Bytes* opd, Bytes* col,
                     BodyInfo* info) {
  if (!g_fs) return "no file system";
  if (body.empty()) return "its character isn't here";
  if (!SplitBody(body, drive, folder)) return "its character's body has no usable path";
  std::string own = body.substr(body.find(':') == std::string::npos ? 0 : body.find(':') + 1);
  std::replace(own.begin(), own.end(), '/', '\\');
  if (!ReadGameFile(*drive + "\\" + own, kMaxOpd, opd)) return "its character's body can't be read";
  const char* why = nullptr;
  if (!ReadBody(*opd, info, &why)) return why;
  if (!ReadGameFile(*drive + "\\" + *folder + "\\" + info->col, kColSize, col)) return "its character's palette can't be read";
  return nullptr;
}

// (g_made_mu held) Lays `f` over the body's folder and puts its .opd's guest path in guest memory.
const char* Lay(uint8_t* base, const std::string& drive, const std::string& folder, Files f, Made* m) {
  m->drive = drive;
  m->path = drive + "\\" + folder + "\\" + f.opd_name;
  // The guest path keeps the body's own form: a package's drive in front, none for the game's own folder. "game:" is the
  // host's link only: the game's file manager knows no such drive (it knows D:, UPDATE: and the packages'), finds no device,
  // leaves its reader without a file and reads through null (sub_825B3FD8, 2026-12-22). Without a drive the game opens
  // D:, the same mount as game:, so the overlay is seen.
  std::string guest = (drive == "game:" ? std::string() : drive) + folder + "\\" + f.opd_name;
  std::replace(guest.begin(), guest.end(), '\\', '/');  // (the game takes a page's folder up to the last '/')
  if (guest.size() > items::weapon_files::kMaxPath) return "its path is too long";
  auto tree = std::make_shared<const Tree>(
      folder, std::vector<Tree::File>{{f.opd_name, std::make_shared<const Bytes>(std::move(f.opd))},
                                      {f.col_name, std::make_shared<const Bytes>(std::move(f.col))}});
  m->overlay.path = "openhod-palette-" + std::to_string(++g_overlays);
  m->overlay.provider = std::make_shared<Provider>(std::move(tree));
  if (auto r = g_fs->AddVFSOverlay(m->drive, m->overlay); !r) return "its files could not be laid over the game's";
  if (!g_fs->Stat(m->path)) return "the game can't see its files";
  auto* runtime = REX_RUNTIME();
  const uint32_t at = runtime ? runtime->GetGuestHeap().SystemHeapAlloc(uint32_t(guest.size() + 1)) : 0;
  if (!at) return "no guest memory for its path";
  std::memcpy(base + at, guest.c_str(), guest.size() + 1);
  m->guest = at;
  return nullptr;
}

// (g_made_mu held) Makes and lays the files; nullptr, or what is wrong.
const char* MakeFiles(uint8_t* base, const Shared& s, Made* m) {
  std::string drive, folder;
  Bytes opd, col;
  BodyInfo info;
  if (const char* why = ReadPair(BodyOf(base, s.character), &drive, &folder, &opd, &col, &info)) return why;
  Files f;
  const char* why = nullptr;
  if (!Make(opd, col, s.character, s.base, s.colors, &f, &why)) return why;
  return Lay(base, drive, folder, std::move(f), m);
}

// (g_made_mu held) The files of the weapon at `art`. *plain: it doesn't follow the costume (no failure).
const char* MakeWeaponFiles(uint8_t* base, const Shared& s, const std::string& art, Made* m, bool* plain) {
  std::string drive, folder;
  Bytes opd, col, body, body_col;
  BodyInfo info;
  if (const char* why = ReadPair(BodyOf(base, s.character), &drive, &folder, &body, &body_col, &info)) return why;
  if (const char* why = ReadPair(art, &drive, &folder, &opd, &col, &info)) return why;  // (tried again a few times)
  if (!FollowsCostume(info, col, body_col)) return *plain = true, nullptr;
  Files f;
  const char* why = nullptr;
  if (!MakeWeapon(opd, col, body_col, s.character, s.base, s.colors, &f, &why)) return why;
  return Lay(base, drive, folder, std::move(f), m);
}

// (g_made_mu held) Whether files may be made for a palette from `from`; a refusal is said once.
bool Allowed(const Set::Whence& from, const Uuid& content) {
  if (from.own) return true;
  const Budget::Say say = g_budget.Take(from.sender, content);
  if (say == Budget::Say::AllFull && !g_said_full) {
    g_said_full = true;
    REXLOG_WARN("openhod: palettes: {} other players' palettes have files this launch: more show their base color",
                Budget::kTotal);
  } else if (say == Budget::Say::SenderFull && g_said_of.insert(from.sender).second) {
    REXLOG_WARN("openhod: palettes: {} palettes of one player have files: more of theirs show their base color",
                Budget::kPerSender);
  }
  return say == Budget::Say::Ok;
}

}  // namespace

void SetFileSystem(rfs::IFileSystem* fs) {
  std::lock_guard<std::mutex> lock(g_made_mu);
  g_made.clear();  // (the last launch's overlays went with its file system, the paths with its guest memory)
  g_previews.clear();
  g_weapons.clear();
  g_late.clear();
  g_follows.clear();
  g_budget.Clear();
  g_said_full = false;
  g_said_of.clear();
  g_fs = fs;
}

uint32_t GuestPath(uint8_t* base, const Uuid& content) {
  const uint64_t now = NowMs();
  {  // what was made or tried before, without the set (per card per frame)
    std::lock_guard<std::mutex> lock(g_made_mu);
    if (const auto it = g_made.find(content); it != g_made.end()) {
      Made& m = it->second;
      if (m.guest) return StillThere(m, now);
      if (!m.make.Due(now)) return 0;
    }
  }
  std::optional<Shared> s;
  Set::Whence from;
  Read([&](const Set& set) { s = set.Content(content, &from); });  // (not under g_made_mu)
  if (!s) return 0;
  std::lock_guard<std::mutex> lock(g_made_mu);
  if (const auto it = g_made.find(content); it != g_made.end()) {  // (made or tried meanwhile)
    if (it->second.guest) return StillThere(it->second, now);
    if (!it->second.make.Due(now)) return 0;
  }
  if (!Allowed(from, content)) return 0;  // (nothing kept when refused: no entry per content a sender makes up)
  Made& m = g_made[content];
  Made made;
  if (const char* why = MakeFiles(base, *s, &made)) {
    if (made.overlay.provider && g_fs) (void)g_fs->RemoveVFSOverlay(made.drive, made.overlay);
    m.make.Fail(now);
    REXLOG_WARN("openhod: palettes: {} is not drawn: {}{}", ids::Format(content), why,
                m.make.GaveUp() ? " (not tried again this launch)" : " (tried again later)");
    return 0;
  }
  REXLOG_INFO("openhod: palettes: {} is {}", ids::Format(content), made.path);
  m = std::move(made);
  return m.guest;
}

uint32_t WeaponPath(uint8_t* base, const Uuid& content, const std::string& art) {
  const uint64_t now = NowMs();
  std::optional<Shared> s;
  Set::Whence from;
  Read([&](const Set& set) { s = set.Content(content, &from); });  // (not under g_made_mu)
  std::lock_guard<std::mutex> lock(g_made_mu);
  const auto key = std::make_pair(content, art);
  if (const auto it = g_weapons.find(key); it != g_weapons.end()) {
    if (it->second.guest) return StillThere(it->second, now);
    if (!it->second.make.Due(now)) return 0;
  }
  if (!s) return 0;
  const auto kind = std::make_pair(s->character, art);
  if (const auto it = g_follows.find(kind); it != g_follows.end() && !it->second) return 0;
  if (!Allowed(from, content)) return 0;
  Made made;
  bool plain = false;
  if (const char* why = MakeWeaponFiles(base, *s, art, &made, &plain)) {
    if (made.overlay.provider && g_fs) (void)g_fs->RemoveVFSOverlay(made.drive, made.overlay);
    Made& m = g_weapons[key];
    m.make.Fail(now);
    REXLOG_WARN("openhod: palettes: {} in the colors of {} is not drawn: {}", art, ids::Format(content), why);
    return 0;
  }
  g_follows[kind] = !plain;
  if (plain) return 0;
  REXLOG_INFO("openhod: palettes: {} in the colors of {} is {}", art, ids::Format(content), made.path);
  return (g_weapons[key] = std::move(made)).guest;
}

uint32_t LatePath(uint8_t* base, uint32_t slot, const Uuid& character, uint8_t base_color) {
  std::lock_guard<std::mutex> lock(g_made_mu);
  const auto key = std::make_tuple(slot, character, base_color);
  if (const auto it = g_late.find(key); it != g_late.end()) return it->second.made.guest ? StillThere(it->second.made, NowMs()) : 0;
  LatePair p;
  std::string drive, folder;
  Bytes opd;
  Files f;
  const char* why = ReadPair(BodyOf(base, character), &drive, &folder, &opd, &p.col, &p.body);
  if (!why && !MakeLate(opd, p.col, slot, base_color, &f, &why)) why = why ? why : "no files";
  if (!why) {
    p.stem = f.col_name.substr(0, f.col_name.rfind('.'));
    why = Lay(base, drive, folder, std::move(f), &p.made);
  }
  if (why) {
    REXLOG_WARN("openhod: palettes: the colors of player slot {} can't be shown when they come: {}", slot, why);
    if (p.made.overlay.provider && g_fs) (void)g_fs->RemoveVFSOverlay(p.made.drive, p.made.overlay);
    p = {};
  } else {
    REXLOG_INFO("openhod: palettes: the colors of player slot {} aren't here yet: its body is {}", slot, p.made.path);
  }
  return g_late.emplace(key, std::move(p)).first->second.made.guest;
}

std::string LateStem(uint32_t slot, const Uuid& character, uint8_t base_color) {
  std::lock_guard<std::mutex> lock(g_made_mu);
  const auto it = g_late.find(std::make_tuple(slot, character, base_color));
  return it == g_late.end() ? std::string() : it->second.stem;
}

Bytes LateTexels(uint32_t slot, const Uuid& character, uint8_t base_color, const Colors& colors) {
  std::lock_guard<std::mutex> lock(g_made_mu);
  const auto it = g_late.find(std::make_tuple(slot, character, base_color));
  return it == g_late.end() || !it->second.made.guest ? Bytes{} : PreviewTexels(it->second.body, it->second.col, base_color, colors);
}

bool BodyFiles(uint8_t* base, const Uuid& character, std::vector<uint8_t>* opd, std::vector<uint8_t>* col) {
  return FilesAt(BodyOf(base, character), opd, col);
}

bool FilesAt(const std::string& path, std::vector<uint8_t>* opd, std::vector<uint8_t>* col) {
  std::lock_guard<std::mutex> lock(g_made_mu);  // (g_fs)
  std::string drive, folder;
  BodyInfo info;
  if (const char* why = ReadPair(path, &drive, &folder, opd, col, &info)) {
    REXLOG_WARN("openhod: palettes: the page can't read {}: {}", path, why);
    return false;
  }
  return true;
}

bool FrameOf(uint8_t* base, const Uuid& character, uint32_t frame, FramePixels* out) {
  std::lock_guard<std::mutex> lock(g_made_mu);  // (g_fs)
  std::string drive, folder;
  Bytes opd, col;
  BodyInfo info;
  if (ReadPair(BodyOf(base, character), &drive, &folder, &opd, &col, &info)) return false;
  return Compose(opd, frame, [&](const std::string& page) {
    Bytes b;
    return ReadGameFile(drive + "\\" + folder + "\\" + page, kMaxPage, &b) ? b : Bytes{};
  }, out);
}

uint32_t PreviewPath(uint8_t* base, const Uuid& character, uint8_t base_color) {
  std::lock_guard<std::mutex> lock(g_made_mu);
  const auto key = std::make_pair(character, base_color);
  if (const auto it = g_previews.find(key); it != g_previews.end()) {
    Made& m = it->second;
    return m.guest ? StillThere(m, NowMs()) : 0;
  }
  Made m;
  const char* why = nullptr;
  std::string drive, folder;
  Bytes opd, col;
  BodyInfo info;
  Files f;
  why = ReadPair(BodyOf(base, character), &drive, &folder, &opd, &col, &info);
  if (!why && !MakePreview(opd, col, base_color, {}, &f, &why)) why = why ? why : "no preview";
  if (!why) {
    why = Lay(base, drive, folder, std::move(f), &m);
  }
  if (why) {
    REXLOG_WARN("openhod: palettes: the page's preview of {} is not drawn: {}", ids::Format(character), why);
    if (m.overlay.provider && g_fs) (void)g_fs->RemoveVFSOverlay(m.drive, m.overlay);
    m = {};
  }
  return g_previews.emplace(key, std::move(m)).first->second.guest;
}

}  // namespace hod::chars::palette
