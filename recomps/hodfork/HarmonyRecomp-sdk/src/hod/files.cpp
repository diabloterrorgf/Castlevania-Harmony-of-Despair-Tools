// OpenHoD: the mod file layer, the part with no SDK state (files.h).
#include "files.h"

#include <algorithm>
#include <cctype>
#include <fstream>
#include <iterator>
#include <memory>
#include <mutex>
#include <system_error>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

#include "platform/platform.h"

namespace hod::files {

namespace fs = std::filesystem;

namespace {

std::string U8(const fs::path& p) { return platform::PathUtf8(p); }

fs::path FromU8(const std::string& s) { return platform::Utf8Path(s); }  // (empty: not UTF-8; no absolute path, so refused)

// The path's parts after making it absolute and lexically normal (the root name and root folder count as parts).
std::vector<std::string> PartsOf(const fs::path& p) {
  std::error_code ec;
  fs::path a = p.is_absolute() ? p : fs::absolute(p, ec);
  std::vector<std::string> out;
  for (const auto& part : a.lexically_normal()) {
    std::string s = U8(part);
    if (s.empty() && !part.empty()) s = "?";  // (a name with no UTF-8 form still is a folder of the path; no real one is "?")
    if (s.empty() || s == "\\" || s == "/") {
      if (out.empty() && !s.empty()) out.push_back("\\");  // (the root folder, kept once so "c:x" != "c:\x")
      continue;
    }
    out.push_back(s);
  }
  return out;
}

struct Skips {
  int* count;
  std::vector<std::string>* log;
  void operator()(int line, const char* why, const std::string& text) const {
    if (++*count <= kMaxSkipLog) {
      log->push_back("redirects: line " + std::to_string(line) + " skipped (" + why + "): " + text.substr(0, 200));
    }
  }
};

void Scan(Node* dir) {
  std::error_code ec;
  for (fs::directory_iterator it(dir->host, ec), end; !ec && it != end; it.increment(ec)) {
    auto n = std::make_unique<Node>();
    n->name = U8(it->path().filename());
    if (n->name.empty()) continue;  // (no UTF-8 form: the game can't ask for it)
    n->host = it->path();
    std::error_code dec;
    n->dir = it->is_directory(dec);
    if (n->dir) Scan(n.get());
    dir->kids.push_back(std::move(n));
  }
}

}  // namespace

bool SameName(const std::string& a, const std::string& b) {
#ifdef _WIN32
  auto wide = [](const std::string& s) {
    std::wstring w;
    const int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n > 0) {
      w.resize(n);
      MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), w.data(), n);
    }
    return w;
  };
  const std::wstring wa = wide(a), wb = wide(b);
  return CompareStringOrdinal(wa.data(), static_cast<int>(wa.size()), wb.data(), static_cast<int>(wb.size()), TRUE) ==
         CSTR_EQUAL;
#else
  return a.size() == b.size() && std::equal(a.begin(), a.end(), b.begin(), [](char x, char y) {
           return std::tolower(static_cast<unsigned char>(x)) == std::tolower(static_cast<unsigned char>(y));
         });
#endif
}

bool PathWithin(const fs::path& a, const fs::path& b) {
  const auto pa = PartsOf(a), pb = PartsOf(b);
  if (pa.size() < pb.size()) return false;
  for (size_t i = 0; i < pb.size(); ++i) {
    if (!SameName(pa[i], pb[i])) return false;
  }
  return true;
}

Node* Node::Child(const std::string& n) const {
  for (const auto& k : kids) {
    if (SameName(k->name, n)) return k.get();
  }
  return nullptr;
}

const fs::path& RootOf(const Table& t, Root r) {
  switch (r) {
    case Root::kUpdate:
      return t.root_update.empty() ? t.root_game : t.root_update;
    case Root::kContent:
      return t.root_content;
    default:
      return t.root_game;
  }
}

Table ReadTable(const fs::path& table_path, const fs::path& guessed_game_root) {
  Table t;
  auto off = [&t](const char* why) {
    t.on = false;
    t.off_reason = why;
    t.rows.clear();
    return t;
  };
  std::error_code ec;
  if (!table_path.is_absolute() || table_path.lexically_normal() != table_path || !table_path.has_parent_path()) {
    return off("HOD_REDIRECTS is not an absolute path without . or ..");
  }
  std::ifstream f(table_path, std::ios::binary);
  if (!f) return off("the table file can't be opened");
  std::string data;
  {
    char buf[1 << 16];
    while (f.read(buf, sizeof buf) || f.gcount() > 0) {
      data.append(buf, static_cast<size_t>(f.gcount()));
      if (data.size() >= kMaxTableBytes) return off("the table is over 64 MB");
    }
  }
  if (data.size() >= 3 && data.compare(0, 3, "\xEF\xBB\xBF") == 0) data.erase(0, 3);

  const fs::path base = table_path.parent_path();
  const fs::path base_final = fs::canonical(base, ec);
  if (ec) return off("the table's folder can't be resolved");

  struct Raw {
    int line;
    std::string text, key, real;
  };
  std::vector<Raw> raws;
  bool header = false;
  bool have_game = false, have_update = false, have_content = false;
  int lineno = 0;
  const Skips skip{&t.skipped, &t.log};
  for (size_t pos = 0; pos < data.size();) {
    size_t e = data.find('\n', pos);
    if (e == std::string::npos) e = data.size();
    std::string line = data.substr(pos, e - pos);
    pos = e + 1;
    ++lineno;
    while (!line.empty() && line.back() == '\r') line.pop_back();
    if (line.empty() || line[0] == '#') continue;
    if (!header) {
      if (line != "hodredirects 1") return off("the first line is not \"hodredirects 1\"");
      header = true;
      continue;
    }
    if (const size_t tab = line.find('\t'); tab != std::string::npos) {  // (a file line: checked first)
      raws.push_back({lineno, line, line.substr(0, tab), line.substr(tab + 1)});
      continue;
    }
    if (line.compare(0, 5, "root ") == 0) {
      const std::string rest = line.substr(5);
      const size_t sp = rest.find(' ');
      if (sp == std::string::npos) return off("a root line without a folder");
      const std::string which = rest.substr(0, sp);
      const fs::path dir = FromU8(rest.substr(sp + 1));
      if (!dir.is_absolute() || dir.lexically_normal() != dir) {
        return off("a root folder is not an absolute path without . or ..");
      }
      if (!fs::is_directory(dir, ec)) return off("a root folder does not exist");
      bool* have = which == "game" ? &have_game : which == "update" ? &have_update : which == "content" ? &have_content
                                                                                                         : nullptr;
      if (!have) {
        skip(lineno, "a root other than game, update or content", line);
        continue;
      }
      if (*have) return off("a root line given twice");
      *have = true;
      (which == "game" ? t.root_game : which == "update" ? t.root_update : t.root_content) = dir;
      continue;
    }
    skip(lineno,
         line.compare(0, 5, "base ") ? "not a file line (no tab)"
                                     : "base lines are not used: the table's folder is the base",
         line);
  }
  if (!header) return off("the table is empty");
  if (t.root_game.empty()) {
    if (guessed_game_root.empty() || !fs::is_directory(guessed_game_root, ec)) {
      return off("no \"root game\" line, and the game data folder was not found");
    }
    t.root_game = guessed_game_root;
  }
  if (raws.size() > kMaxRows) return off("more than 200000 files");

  for (const Raw& r : raws) {
    std::string rel = r.key;
    Root root = Root::kGame;
    if (rel.compare(0, 7, "update:") == 0) {
      root = Root::kUpdate;
      rel.erase(0, 7);
    } else if (rel.compare(0, 8, "content:") == 0) {
      root = Root::kContent;
      rel.erase(0, 8);
    }
    if (RootOf(t, root).empty()) {
      skip(r.line, "its root has no root line", r.text);
      continue;
    }
    if (rel.empty() || rel[0] == '/' || rel[0] == '\\' || rel.find(':') != std::string::npos) {
      skip(r.line, "the game path is empty, absolute or has a ':'", r.text);
      continue;
    }
    Row row;
    row.line = r.line;
    row.root = root;
    row.text = r.text;
    bool bad = false;
    for (size_t a = 0; a <= rel.size();) {
      size_t z = rel.find_first_of("/\\", a);
      if (z == std::string::npos) z = rel.size();
      if (z > a) {
        const std::string p = rel.substr(a, z - a);
        if (p == "." || p == ".." || p.back() == '.' || p.back() == ' ') bad = true;
        row.parts.push_back(p);
      }
      a = z + 1;
    }
    if (bad || row.parts.empty()) {
      skip(r.line, "the game path has a . or .. part, or a part ending in '.' or ' '", r.text);
      continue;
    }
    const fs::path real = FromU8(r.real);
    const std::string real_text = U8(real);
    if (!real.is_absolute() || real.lexically_normal() != real || real_text.find(':', 2) != std::string::npos ||
        !PathWithin(real, base) || PartsOf(real).size() <= PartsOf(base).size()) {
      skip(r.line, "the replacement is not a file in the table's folder", r.text);
      continue;
    }
    if (!fs::is_regular_file(real, ec)) {
      skip(r.line, "the replacement file is missing: stock kept", r.text);
      continue;
    }
    const fs::path real_final = fs::canonical(real, ec);
    if (ec || !PathWithin(real_final, base_final)) {
      skip(r.line, "the replacement leads out of the table's folder (a link)", r.text);
      continue;
    }
    row.replacement = real;
    t.rows.push_back(std::move(row));
  }
  t.on = true;
  return t;
}

Tree BuildTree(const Table& t, const fs::path& device_root, bool content) {
  Tree tree;
  tree.root = std::make_unique<Node>();
  tree.root->dir = true;
  tree.root->host = device_root;
  Scan(tree.root.get());
  const auto dev_parts = PartsOf(device_root);
  const Skips skip{&tree.skipped, &tree.log};
  for (const Row& r : t.rows) {
    if ((r.root == Root::kContent) != content) continue;  // (content packages are their own devices)
    const fs::path& root = RootOf(t, r.root);
    std::vector<std::string> parts;
    if (!content) {
      // The row's path from this device's root: the table root's parts below the device root, then the row's.
      const auto root_parts = PartsOf(root);
      if (root_parts.size() < dev_parts.size() || !PathWithin(root, device_root)) continue;
      parts.assign(root_parts.begin() + static_cast<long>(dev_parts.size()), root_parts.end());
      parts.insert(parts.end(), r.parts.begin(), r.parts.end());
    } else {
      // A package's folder lies inside the content root ("content:<package folder>/<file>"): the row's whole path
      // (the content root's parts, then the row's), and of that the part below the package's folder.
      std::vector<std::string> whole = PartsOf(root);
      whole.insert(whole.end(), r.parts.begin(), r.parts.end());
      if (whole.size() <= dev_parts.size()) continue;
      bool below = true;
      for (size_t i = 0; below && i < dev_parts.size(); ++i) below = SameName(whole[i], dev_parts[i]);
      if (!below) continue;
      parts.assign(whole.begin() + static_cast<long>(dev_parts.size()), whole.end());
    }

    // Check first, so a refused row leaves no new folder behind.
    Node* cur = tree.root.get();
    const char* refuse = nullptr;
    size_t i = 0;
    for (; i + 1 < parts.size(); ++i) {
      Node* k = cur->Child(parts[i]);
      if (!k) break;  // (the rest are new folders)
      if (!k->dir) {
        refuse = k->from_table ? "a part of its folder is a new file of the table"
                               : "a part of its folder is a file in the game";
        break;
      }
      cur = k;
    }
    Node* existing = nullptr;
    if (!refuse && i + 1 == parts.size()) {
      existing = cur->Child(parts.back());
      if (existing && existing->dir) {
        refuse = existing->from_table ? "the table has a new folder at that path" : "the game has a folder at that path";
      } else if (existing && existing->from_table) {
        refuse = "a path listed twice: the first line kept";
      }
    }
    if (refuse) {
      skip(r.line, refuse, r.text);
      continue;
    }
    for (; i + 1 < parts.size(); ++i) {  // (the new folders, shallowest first)
      auto n = std::make_unique<Node>();
      n->name = parts[i];
      n->dir = true;
      n->from_table = true;
      n->host = cur->host;  // (the nearest real folder: its times)
      Node* made = n.get();
      cur->kids.push_back(std::move(n));
      cur = made;
      ++tree.folders;
    }
    if (existing) {
      existing->host = r.replacement;
      existing->from_table = true;
      ++tree.replaced;
    } else {
      auto n = std::make_unique<Node>();
      n->name = parts.back();
      n->host = r.replacement;
      n->from_table = true;
      cur->kids.push_back(std::move(n));
      ++tree.added;
    }
  }
  return tree;
}

namespace {
std::mutex g_game_mu;
fs::path g_game_root;
std::unique_ptr<Node> g_game_tree;
}  // namespace

void SetGameFiles(const fs::path& game_root, std::unique_ptr<Node> tree) {
  std::lock_guard<std::mutex> lock(g_game_mu);
  g_game_root = game_root;
  g_game_tree = std::move(tree);
}

fs::path GameFile(const std::string& rel) {
  std::vector<std::string> parts(1);
  for (char c : rel) {
    if (c == '/' || c == '\\') parts.emplace_back();
    else parts.back().push_back(c);
  }
  for (const auto& p : parts) {
    if (p.empty() || p == "." || p == ".." || p.find(':') != std::string::npos) return {};
  }
  std::lock_guard<std::mutex> lock(g_game_mu);
  if (g_game_root.empty()) return {};
  fs::path host;
  if (g_game_tree) {
    const Node* n = g_game_tree.get();
    for (size_t i = 0; n && i < parts.size(); ++i) n = n->dir ? n->Child(parts[i]) : nullptr;
    if (!n || n->dir) return {};
    host = n->host;
  } else {
    host = g_game_root;
    for (const auto& p : parts) {
      const fs::path part = FromU8(p);
      if (part.empty()) return {};
      std::error_code no;
      fs::path next = host / part;
      if (!fs::exists(next, no)) {  // (Android and Linux tell big and small letters apart, the game's names mix them)
        for (fs::directory_iterator it(host, no), end; !no && it != end; it.increment(no)) {
          if (SameName(U8(it->path().filename()), p)) {
            next = it->path();
            break;
          }
        }
      }
      host = std::move(next);
    }
  }
  std::error_code ec;
  return fs::is_regular_file(host, ec) ? host : fs::path();
}

}  // namespace hod::files
