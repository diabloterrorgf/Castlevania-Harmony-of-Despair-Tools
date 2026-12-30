// OpenHoD: which folder the saves go to (save_place.h).

#include "save_place.h"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <fstream>
#include <system_error>

namespace harmony::saveplace {
namespace {

namespace fs = std::filesystem;

constexpr const char* kTitle = "58410A7A";
constexpr const char* kNote = "openhod-saves-are-here.txt";
constexpr std::streamoff kStockSave = 15104;  // (a save of the old game is exactly this long: hod/ports/savefile.h)

std::string Utf8(const fs::path& path) {
  const std::u8string text = path.u8string();
  return std::string(text.begin(), text.end());
}

bool HoldsAnything(const fs::path& folder) {
  std::error_code ec;
  fs::directory_iterator it(folder, ec);
  return !ec && it != fs::directory_iterator();
}

// Whether nothing but installed packages (HoD Tools unpacks the DLC before the first start) and the cache is in `folder`: no saves yet.
bool OnlyDlc(const fs::path& folder) {
  constexpr const char* kPackages = "0000000000000000";  // (they belong to no player)
  std::error_code ec;
  for (fs::directory_iterator it(folder, ec), end; !ec && it != end; it.increment(ec)) {
    if (it->path().filename() != kPackages && it->path().filename() != "cache") return false;
  }
  for (fs::directory_iterator it(folder / kPackages, ec), end; !ec && it != end; it.increment(ec)) {
    if (it->path().filename() != kTitle) return false;
  }
  for (fs::directory_iterator it(folder / kPackages / kTitle, ec), end; !ec && it != end; it.increment(ec)) {
    if (it->path().filename() != "00000002" && it->path().filename() != "Headers") return false;
  }
  return true;
}

// Whether the game kept anything under `root`: a save, DLC, an installed level.
bool HasTitle(const fs::path& root) {
  std::error_code ec, there;
  for (fs::directory_iterator it(root, ec), end; !ec && it != end; it.increment(ec)) {
    if (fs::is_directory(it->path() / kTitle, there)) return true;
  }
  return false;
}

// "documents" and "install" count in any case: the page of HoD Tools shows the place as "Documents".
std::string Word(const std::string& value) {
  std::string low = value;
  std::transform(low.begin(), low.end(), low.begin(), [](char c) { return c >= 'A' && c <= 'Z' ? char(c + 32) : c; });
  return low == "documents" || low == "install" ? low : value;
}

// The folder beside a game that the note in Documents names, "" without one.
fs::path Noted(const fs::path& documents) {
  std::ifstream in(documents / kNote, std::ios::binary);
  std::string line;
  if (!std::getline(in, line) || !std::getline(in, line)) return {};
  return fs::path(std::u8string(line.begin(), line.end()));
}

// Whether the saves the note stands for are this copy's: the note is its own, or of a folder that still can't be written: this
// copy was made from that one (Explorer copies a folder dragged to another drive).
bool OwnNote(const fs::path& documents, const fs::path& beside) {
  const fs::path wanted = Noted(documents);
  return !wanted.empty() && (NoteIsOver(documents, beside) || !Writable(wanted));
}

// Whether `path` is `folder` or below it, by its text.
bool Below(const fs::path& path, const fs::path& folder) {
  const auto rel = path.lexically_normal().lexically_relative(folder.lexically_normal());
  return !rel.empty() && *rel.begin() != "..";
}

}  // namespace

bool IsWord(const std::string& value) {
  const std::string word = Word(value);
  return word == "documents" || word == "install";
}

fs::path Resolve(const std::string& text, const fs::path& exe_dir, const fs::path& in_documents, const fs::path& in_install) {
  const std::string value = Word(text);
  if (value == "documents") return in_documents.empty() ? in_install : in_documents;
  if (value == "install") return in_install;
  fs::path path(std::u8string(value.begin(), value.end()));
  if (path.is_absolute()) return path;
  // "\foo" or "D:foo": exe_dir / path would keep only part of exe_dir (its drive), not "next to the exe".
  if (path.has_root_name() || path.has_root_directory()) return {};
  return exe_dir / path;
}

bool Writable(const fs::path& folder) {
  std::error_code ec;
  fs::path at = folder;
  while (!fs::exists(at, ec)) {
    if (!at.has_relative_path()) return false;  // (the drive is not there)
    at = at.parent_path();
  }
  if (!fs::is_directory(at, ec)) return false;
  const auto now = std::chrono::steady_clock::now().time_since_epoch().count();
  const fs::path file = at / ("openhod-write-test-" + std::to_string(now) + ".tmp");
  bool ok = false;
  {
    std::ofstream out(file, std::ios::binary | std::ios::trunc);
    if (!out) return false;
    out << "test";
    out.close();
    ok = !out.fail();
  }
  fs::remove(file, ec);
  return ok;
}

bool HasOwnSave(const fs::path& root) {
  std::error_code ec;
  for (fs::directory_iterator it(root, ec), end; !ec && it != end; it.increment(ec)) {
    std::ifstream in(it->path() / kTitle / "00000001" / "dchd_savedata" / "savedata.dat", std::ios::binary);
    char magic[4];
    if (in && in.seekg(kStockSave) && in.read(magic, sizeof magic) && std::memcmp(magic, "OHSV", sizeof magic) == 0) return true;
  }
  return false;
}

bool NoteIsOver(const fs::path& root, const fs::path& beside) {
  const fs::path wanted = Noted(root);
  std::error_code ec;
  return !wanted.empty() &&
         (wanted.lexically_normal() == beside.lexically_normal() || !fs::exists(wanted.parent_path(), ec));
}

bool HasNote(const fs::path& root) {
  std::error_code ec;
  return fs::exists(root / kNote, ec);
}

void PutNote(const fs::path& root, const fs::path& wanted) {
  std::error_code ec;
  fs::create_directories(root, ec);
  std::ofstream out(root / kNote, std::ios::binary | std::ios::trunc);
  out << "OpenHoD keeps its saves in this folder, because it could not write in\n" << Utf8(wanted) << "\n";
}

void DropNote(const fs::path& root) {
  std::error_code ec;
  fs::remove(root / kNote, ec);
}

Place Choose(const Ask& ask) {
  const fs::path beside = ask.exe_dir / "user";
  Place place;
  std::string value = ask.named;
  if (!value.empty()) {
    place.root = Resolve(value, ask.exe_dir, ask.documents, beside);
    place.refused = place.root.empty();
  }
  if (place.root.empty()) {
    value = ask.fallback;
    place.root = Resolve(value, ask.exe_dir, ask.documents, beside);
    place.why = Why::kBeside;
    // This copy's own saves are in Documents and nothing is beside the game yet. Another build's saves there are no reason:
    // HoD Tools offers to copy them.
    // Without an OpenHoD save there it has to be a copy with nothing at all beside it: one that ran once and only unpacked its DLC would
    // get another build's progress.
    if (value == "install" && !ask.documents.empty() &&
        ((OnlyDlc(beside) && HasOwnSave(ask.documents)) || (!HoldsAnything(beside) && ask.ran_before && HasTitle(ask.documents)))) {
      place.root = ask.documents;
      place.why = Why::kKept;
    }
  }
  // Its saves went to Documents while nothing could be written beside it, and nothing is there yet: they are used on, also
  // when the file says "install" (HoD Tools writes that).
  if (!ask.documents.empty() && place.root == beside && OnlyDlc(beside) && OwnNote(ask.documents, beside) &&
      HasTitle(ask.documents) && Writable(beside)) {
    place.root = ask.documents;
    place.why = Why::kKept;
  }
  if (!ask.documents.empty() && place.root != ask.documents && Below(place.root, ask.exe_dir) && !Writable(place.root)) {
    place.wanted = place.root;
    place.root = ask.documents;
    place.why = Why::kNotWritable;
  }
  return place;
}

}  // namespace harmony::saveplace
