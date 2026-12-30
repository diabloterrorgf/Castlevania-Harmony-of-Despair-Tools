// OpenHoD: every custom palette this PC knows, as looks (palette_set.h).
#include "palette_set.h"

#include <cctype>
#include <set>

namespace hod::chars::palette {
namespace {

bool SameText(std::string_view a, std::string_view b) {
  if (a.size() != b.size()) return false;
  for (size_t i = 0; i < a.size(); ++i)
    if (std::tolower(uint8_t(a[i])) != std::tolower(uint8_t(b[i]))) return false;
  return true;
}

std::vector<std::string> Parts(std::string_view path) {
  std::vector<std::string> out;
  for (size_t i = 0; i <= path.size();) {
    size_t j = path.find_first_of("\\/", i);
    if (j == std::string_view::npos) j = path.size();
    if (j > i) out.emplace_back(path.substr(i, j - i));
    i = j + 1;
  }
  return out;
}

std::string Join(const std::vector<std::string>& parts, size_t n) {
  std::string out;
  for (size_t i = 0; i < n; ++i) out += (i ? "\\" : "") + parts[i];
  return out;
}

}  // namespace

std::optional<Shared> Set::Content(const Uuid& content, Whence* from) const {
  if (!IsContentUuid(content)) return std::nullopt;
  Whence w;
  std::optional<Shared> out;
  const std::vector<Uuid>& contents = store.Contents();
  for (size_t i = 0; i < contents.size() && !out; ++i)
    if (contents[i] == content) {
      const Palette& p = store.All()[i];
      out = Shared{content, p.character, p.base, p.colors}, w.own = true;
    }
  if (!out && replay && replay->content == content) out = replay, w.own = true;
  if (const Shared* s = out ? nullptr : received.Find(content, &w.sender)) out = *s;
  if (out && from) *from = w;
  return out;
}

Budget::Say Budget::Take(uint64_t sender, const Uuid& content) {
  if (taken_.count(content)) return Say::Ok;
  if (taken_.size() >= kTotal) return Say::AllFull;
  size_t& n = per_[sender];
  if (n >= kPerSender) return Say::SenderFull;
  ++n, taken_.insert(content);
  return Say::Ok;
}

Uuid Set::ContentOf(const Uuid& character, const Uuid& palette) const {
  const Palette* p = store.Find(palette);
  return p && p->character == character ? p->Content() : Uuid{};
}

looks::List Set::Looks(const looks::List& installed) const {
  std::vector<looks::Look> all = installed.All();
  std::set<Uuid> have;
  const auto add = [&](const Uuid& content, const Uuid& character, uint8_t base, const std::string& name) {
    if (!have.insert(content).second) return;
    looks::Look l;
    l.uuid = content, l.character = character, l.base = base, l.runtime = true;
    l.name = name;
    all.push_back(std::move(l));
  };
  for (const Palette& p : store.All()) add(p.Content(), p.character, p.base, p.name);
  for (const Shared& s : received.All()) add(s.content, s.character, s.base, "Custom");
  if (replay) add(replay->content, replay->character, replay->base, "Custom");
  return looks::List(std::move(all), nullptr);
}

bool Save(Set& set, Palette p) {
  if (const Palette* had = set.store.Find(p.uuid)) {
    if (had->character != p.character) return false;  // (a palette never moves to another character)
    p.base = had->base;
  }
  return set.store.Put(std::move(p));
}

bool Delete(Set& set, const Uuid& palette) {
  const Palette* p = set.store.Find(palette);
  if (!p) return false;
  const Uuid character = p->character;
  for (uint8_t color = 0; color < looks::kColors; ++color)
    if (looks::Chosen(character, color) == palette) looks::Choose(character, Uuid{}, color);
  return set.store.Erase(palette);
}

bool SplitBody(const std::string& path, std::string* drive, std::string* folder) {
  const size_t colon = path.find(':');
  if (colon == 0) return false;
  const std::string d = colon == std::string::npos ? "game:" : path.substr(0, colon + 1);
  const std::vector<std::string> parts = Parts(std::string_view(path).substr(colon == std::string::npos ? 0 : colon + 1));
  if (parts.size() < 2) return false;
  for (const auto& p : parts)
    if (p == "." || p == ".." || p.find(':') != std::string::npos) return false;
  *drive = d;
  *folder = Join(parts, parts.size() - 1);
  return true;
}

Tree::Tree(const std::string& folder, std::vector<File> files) : folder_(Parts(folder)), files_(std::move(files)) {}

Tree::Entry Tree::Find(std::string_view path) const {
  const std::vector<std::string> p = Parts(path);
  const size_t depth = folder_.size();
  if (p.size() > depth + 1) return {};
  for (size_t i = 0; i < p.size() && i < depth; ++i)
    if (!SameText(p[i], folder_[i])) return {};
  if (p.size() <= depth) return {Kind::Folder, p.empty() ? "" : folder_[p.size() - 1], Join(folder_, p.size()), nullptr};
  for (const File& f : files_)
    if (SameText(p.back(), f.first)) return {Kind::File, f.first, Join(folder_, depth) + "\\" + f.first, f.second.get()};
  return {};
}

std::vector<Tree::Entry> Tree::Children(std::string_view path) const {
  if (Find(path).kind != Kind::Folder) return {};
  const size_t at = Parts(path).size();
  if (at < folder_.size()) return {{Kind::Folder, folder_[at], Join(folder_, at + 1), nullptr}};
  std::vector<Entry> out;
  for (const File& f : files_) out.push_back({Kind::File, f.first, Join(folder_, at) + "\\" + f.first, f.second.get()});
  return out;
}

}  // namespace hod::chars::palette
