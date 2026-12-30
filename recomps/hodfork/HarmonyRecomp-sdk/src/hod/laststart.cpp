// OpenHoD started without HoD Tools: the record of the last start (laststart.h).
#include "laststart.h"

#include <algorithm>
#include <array>
#include <cstdlib>
#include <system_error>

#include "api/json.h"
#include "platform/platform.h"
#include "ports/sha256.h"

namespace hod::laststart {
namespace {

namespace fs = std::filesystem;
using api::json::Value;

constexpr uint64_t kMaxRecord = 1ull << 20;
constexpr uint64_t kMaxText = 1ull << 30;  // (a file read by its content)

std::string Utf8(const fs::path& p) { return platform::PathUtf8(p); }

// A whole path on this PC, "" for anything else.
fs::path LocalPath(const Value* v) {
  if (!v || !v->is_string() || v->as_string().empty()) return {};
  fs::path p = platform::Utf8Path(v->as_string());
#if defined(_WIN32)
  p.make_preferred();
  const std::wstring& w = p.native();
  if (w.size() < 3 || w[1] != L':' || w[2] != L'\\') return {};  // (no \\server, no \\?\ and no device name)
#endif
  return p.is_absolute() ? p : fs::path();
}

std::string Text(const Value& o, const char* key) {
  const Value* v = o.Find(key);
  return v && v->is_string() ? v->as_string() : std::string();
}

bool Number(const Value& o, const char* key, int64_t* out) {
  const Value* v = o.Find(key);
  if (!v || !v->is_integer()) return false;
  *out = v->as_int();
  return true;
}

const std::vector<Value>* List(const Value& o, const char* key) {
  const Value* v = o.Find(key);
  return v && v->is_array() ? &v->items() : nullptr;
}

bool IsPathVar(std::string_view name) {
  return name == "HOD_FEATURE_DATA" || name == "HOD_REDIRECTS" || name == "HOD_WASM_AOT_DIR";
}

// The file's size and time as the tools write them; false: no such file.
bool Mark(const fs::path& p, int64_t* size, std::string* time) {
#if defined(_WIN32)
  std::error_code ec;
  const auto bytes = fs::is_regular_file(p, ec) ? fs::file_size(p, ec) : static_cast<uintmax_t>(-1);
  if (ec || bytes == static_cast<uintmax_t>(-1)) return false;
  const auto at = fs::last_write_time(p, ec);  // (100 ns since 1601)
  if (ec) return false;
  *size = static_cast<int64_t>(bytes);
  *time = std::to_string(at.time_since_epoch().count());
#else
  struct stat st {};
  if (stat(p.c_str(), &st) != 0 || !S_ISREG(st.st_mode)) return false;
  *size = static_cast<int64_t>(st.st_size);
#if defined(__APPLE__)
  const auto& at = st.st_mtimespec;
#else
  const auto& at = st.st_mtim;
#endif
  *time = std::to_string(static_cast<int64_t>(at.tv_sec) * 1000000000ll + at.tv_nsec);
#endif
  return true;
}

bool ShaOf(const fs::path& p, std::string* out) {
  std::string text;
  if (platform::ReadWholeFile(p, kMaxText, &text, platform::Share::kAnyone) != platform::FileRead::kOk) return false;
  *out = saverecord::Sha256Hex(reinterpret_cast<const uint8_t*>(text.data()), text.size());
  return true;
}

bool TreeSame(const TreeMark& t, std::string* why) {
  std::vector<std::pair<std::string, std::string>> lines;
  std::error_code ec;
  if (fs::is_directory(t.path, ec)) {
    fs::recursive_directory_iterator it(t.path, ec), end;
    for (; !ec && it != end; it.increment(ec)) {
      std::error_code e;
      if (!it->is_regular_file(e)) continue;
      const std::string name = Utf8(it->path().filename());
      if (std::any_of(t.skip.begin(), t.skip.end(), [&](const std::string& s) { return name.rfind(s, 0) == 0; })) continue;
      const fs::path below = it->path().lexically_relative(t.path);
      std::string rel = Utf8(below);
      std::replace(rel.begin(), rel.end(), static_cast<char>(fs::path::preferred_separator), '/');
      int64_t size = 0;
      std::string at;
      if (rel.empty() || !Mark(it->path(), &size, &at) || (t.content && !ShaOf(it->path(), &at))) {
        *why = "a file in " + Utf8(t.path) + " can't be read";
        return false;
      }
      lines.emplace_back(rel, rel + "|" + std::to_string(size) + "|" + at + "\n");
    }
    if (ec) {
      *why = Utf8(t.path) + " can't be read (" + std::to_string(ec.value()) + ")";
      return false;
    }
  }
  if (lines.size() == t.count) {
    std::sort(lines.begin(), lines.end());
    std::string all;
    for (const auto& line : lines) all += line.second;
    if (saverecord::Sha256Hex(reinterpret_cast<const uint8_t*>(all.data()), all.size()) == t.sha256) return true;
  }
  *why = "the files in " + Utf8(t.path) + " are others now (" + std::to_string(lines.size()) + ", were " +
         std::to_string(t.count) + ")";
  return false;
}

// The same folder, however it is written (a link, a short name); the text when one of them is not there.
bool SamePlace(const fs::path& a, const fs::path& b) {
  std::error_code ec;
  const bool same = fs::equivalent(a, b, ec);
  return ec ? a.lexically_normal() == b.lexically_normal() : same;
}

// Written the same way (Windows: capitals don't count).
bool SameText(const fs::path& a, const fs::path& b) {
#if defined(_WIN32)
  return _wcsicmp(a.lexically_normal().c_str(), b.lexically_normal().c_str()) == 0;
#else
  return a.lexically_normal() == b.lexically_normal();
#endif
}

bool Below(const fs::path& p, const fs::path& dir) {
  const fs::path rel = p.lexically_normal().lexically_relative(dir.lexically_normal());
  return !rel.empty() && *rel.begin() != "..";
}

}  // namespace

Found Read(const fs::path& file, const fs::path& exe_dir, Record* out, std::string* why) {
  *out = {};
  out->mods = 1;
  std::string text;
  switch (platform::ReadWholeFile(file, kMaxRecord, &text, platform::Share::kAnyone)) {
    case platform::FileRead::kMissing: return Found::kNone;
    case platform::FileRead::kOk: break;
    default: *why = "the record can't be read"; return Found::kChanged;
  }
  Value doc;
  std::string error;
  int64_t format = 0;
  if (!api::json::Parse(text, &doc, &error, 32, kMaxRecord) || !doc.is_object() || !Number(doc, "format", &format)) {
    *why = "the record is damaged";
    return Found::kChanged;
  }
  if (format != 1) {
    *why = "the record is of other HoD Tools";
    return Found::kChanged;
  }
  const bool counted = Number(doc, "mods", &out->mods);
  if (const Value* changed = doc.Find("changed"); changed && changed->as_bool()) {
    *why = "a start from HoD Tools or the editor's Play has changed the mods since";
    return Found::kChanged;
  }
  *why = "the record is not complete";
  const auto env = doc.Find("env");
  const auto absent = List(doc, "absent"), texts = List(doc, "texts"), files = List(doc, "files"), trees = List(doc, "trees");
  out->id = Text(doc, "id");
  if (!counted) return Found::kChanged;
  out->save_root = LocalPath(doc.Find("save_root"));
  out->id_file = LocalPath(doc.Find("id_file"));
  if (!env || !env->is_object() || !absent || !texts || !files || files->empty() || !trees || out->id.empty() ||
      out->save_root.empty() || out->id_file.empty())
    return Found::kChanged;
  if (!Text(doc, "game_root").empty() && (out->game_root = LocalPath(doc.Find("game_root"))).empty()) return Found::kChanged;
  if (!Text(doc, "update_root").empty() && (out->update_root = LocalPath(doc.Find("update_root"))).empty()) return Found::kChanged;
  for (size_t i = 0; i < env->size(); ++i) {
    const std::string& name = env->keys()[i];
    const Value& value = (*env)[i];
    if (std::none_of(std::begin(kVars), std::end(kVars), [&](const char* v) { return name == v; }) || !value.is_string() ||
        value.as_string().empty() || value.as_string().find('\0') != std::string::npos ||
        (IsPathVar(name) && LocalPath(&value).empty())) {
      *why = "the record sets something it may not";
      return Found::kChanged;
    }
    out->env.emplace_back(name, value.as_string());
  }
  for (const Value& v : *absent) {
    if ((out->absent.emplace_back(LocalPath(&v))).empty()) return Found::kChanged;
  }
  for (const Value& v : *texts) {
    TextMark m{LocalPath(v.Find("path")), Text(v, "sha256")};
    if (m.path.empty()) return Found::kChanged;
    out->texts.push_back(std::move(m));
  }
  for (const Value& v : *files) {
    FileMark m{LocalPath(v.Find("path")), -1, Text(v, "time")};
    if (m.path.empty() || !Number(v, "size", &m.size)) return Found::kChanged;
    out->files.push_back(std::move(m));
  }
  for (const Value& v : *trees) {
    TreeMark m;
    m.path = LocalPath(v.Find("path"));
    m.sha256 = Text(v, "sha256");
    const Value* content = v.Find("content");
    int64_t count = -1;
    const auto skip = List(v, "skip");
    if (m.path.empty() || m.sha256.empty() || !content || !content->is_bool() || !Number(v, "count", &count) || count < 0 || !skip)
      return Found::kChanged;
    m.content = content->as_bool();
    m.count = static_cast<uint64_t>(count);
    for (const Value& s : *skip) {
      if (!s.is_string() || s.as_string().empty()) return Found::kChanged;
      m.skip.push_back(s.as_string());
    }
    out->trees.push_back(std::move(m));
  }
  std::error_code ec;  // (the first file is the exe; one that is gone: the folder was moved, which Check finds changed)
  if (fs::exists(out->files.front().path, ec) && !SamePlace(out->files.front().path.parent_path(), exe_dir)) {
    *why = "the record is of the copy in " + Utf8(out->files.front().path.parent_path());
    return Found::kForeign;
  }
  why->clear();
  return Found::kRecord;
}

bool Check(const Record& r, const fs::path& exe_dir, const fs::path& save_root, const fs::path& game_root, std::string* why) {
  std::string id;
  if (platform::ReadWholeFile(r.id_file, 1024, &id, platform::Share::kAnyone) != platform::FileRead::kOk ||
      id.substr(0, id.find_first_of("\r\n")) != r.id) {
    *why = "another start has used " + Utf8(r.id_file.parent_path()) + " since, or it is gone";
    return false;
  }
  if (!SamePlace(r.save_root, save_root)) {
    *why = "the saves are in " + Utf8(save_root) + " now, not in " + Utf8(r.save_root);
    return false;
  }
  // (a save folder beside the exe is named after the exe's: a mod's own save data is off under another way to write it)
  if (!SameText(r.files.front().path.parent_path(), exe_dir) && Below(save_root, exe_dir)) {
    *why = "the game was started by another name of its folder, " + Utf8(exe_dir) + ", and has its saves there";
    return false;
  }
  if (!r.game_root.empty() && !SamePlace(r.game_root, game_root)) {
    *why = "the game's data are in " + Utf8(game_root) + " now, not in " + Utf8(r.game_root);
    return false;
  }
  std::error_code ec;
  for (const auto& p : r.absent) {
    if (fs::exists(p, ec) || ec) {
      *why = Utf8(p) + " is there: the editor's Play has not put the save back yet";
      return false;
    }
  }
  for (const auto& f : r.files) {
    int64_t size = -1;
    std::string time = "0";
    if (!Mark(f.path, &size, &time)) size = -1;
    if (size != f.size || (size >= 0 && time != f.time)) {
      *why = Utf8(f.path) + " is another one now";
      return false;
    }
  }
  for (const auto& t : r.texts) {
    std::string sha;
    if (fs::exists(t.path, ec) && !ShaOf(t.path, &sha)) sha = "?";
    if (sha != t.sha256) {
      *why = Utf8(t.path) + " has changed";
      return false;
    }
  }
  for (const auto& t : r.trees) {
    if (!TreeSame(t, why)) return false;
  }
  return true;
}

fs::path OldSave(const fs::path& save_root, const std::function<bool(const uint8_t*)>& holds_mods) {
  constexpr uint64_t kStock = 15104;  // (savefile.h: a save of the old game is exactly this long)
  std::error_code ec;
  for (fs::directory_iterator it(save_root, ec), end; !ec && it != end; it.increment(ec)) {
    const std::string name = Utf8(it->path().filename());
    if (name.size() != 16 || name.find_first_not_of("0123456789abcdefABCDEF") != std::string::npos) continue;
    const auto file = it->path() / "58410A7A" / "00000001" / "dchd_savedata" / "savedata.dat";
    std::string save;
    if (platform::ReadWholeFile(file, kStock, &save, platform::Share::kAnyone) != platform::FileRead::kOk) continue;
    if (save.size() == kStock && holds_mods(reinterpret_cast<const uint8_t*>(save.data()))) return file;
  }
  return {};
}

void SetVar(const char* name, const std::string& value) {
#if defined(_WIN32)
  // (_wputenv_s sets the C library's variable and the system's)
  const std::wstring w = platform::Utf8Path(value).native();
  _wputenv_s(std::wstring(name, name + std::string_view(name).size()).c_str(), w.c_str());
#else
  if (value.empty()) unsetenv(name);
  else setenv(name, value.c_str(), 1);
#endif
}

void WithoutVars(const std::function<void()>& start) {
  std::vector<std::pair<const char*, std::string>> had;
  const auto take = [&](const char* name) {
    if (std::string value = platform::Env(name); !value.empty()) {
      had.emplace_back(name, std::move(value));
      SetVar(name, "");
    }
  };
  for (const char* name : kVars) take(name);
  take(kOptOut);
  start();
  for (const auto& [name, value] : had) SetVar(name, value);
}

}  // namespace hod::laststart
