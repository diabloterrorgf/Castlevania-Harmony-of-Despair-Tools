// OpenHoD: looks (looks.h).
#include "looks.h"

#include <algorithm>
#include <atomic>
#include <cstring>
#include <mutex>
#include <utility>

#include "../ids/json_min.h"

namespace hod::chars::looks {
namespace {

// The game takes 63 characters of a path in places and 15 + a zero of a name in an .opd; a drive ("package12:") goes in
// front of these.
constexpr size_t kMaxBody = 100;
constexpr size_t kMaxStem = 31;  // a sprite file's name without ".opd" (as items/weapon_files.h)

std::mutex g_mu;
std::shared_ptr<const List> g_list = std::make_shared<const List>();
std::map<Uuid, Choice> g_choices;
bool g_has_override = false;
Uuid g_override;
Uuid g_pending;
std::map<uint32_t, Uuid> g_members;
std::map<uint32_t, std::shared_ptr<const Look>> g_players;
std::map<uint32_t, std::string> g_player_files;  // the body file each slot's character answers (FileKey)

// A path inside the package as the game can open it: plain letters, '/', no step up, no drive, no "_arc" (the game cuts a
// name there).
bool GoodPath(const std::string& p) {
  if (p.empty() || p.size() > kMaxBody || p.front() == '/' || p.find("..") != std::string::npos ||
      p.find("_arc") != std::string::npos)
    return false;
  return std::all_of(p.begin(), p.end(), [](char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '/' || c == '.';
  });
}
// ... and a sprite's: the game (823D2280) takes the name after the last '/' without looking whether there is one, and
// copies it without ".opd" into 32 bytes of its stack, unchecked.
bool GoodOpd(const std::string& p) {
  const size_t slash = p.rfind('/');
  if (!GoodPath(p) || slash == std::string::npos || p.size() <= 4 || p.compare(p.size() - 4, 4, ".opd") != 0) return false;
  const size_t stem = p.size() - 4 - (slash + 1);
  return stem && stem <= kMaxStem;
}

// `exists`' answer, and why not.
bool ReadOne(const json::Value& e, const Exists& exists, Look* l, std::string* why) {
  if (!e.IsObject()) return *why = "is not an object", false;
  if (!ids::Parse(e.Str("uuid"), &l->uuid) || l->uuid.IsNil()) return *why = "has no valid \"uuid\"", false;
  if (!ids::Parse(e.Str("character"), &l->character) || l->character.IsNil())
    return *why = "has no valid \"character\" (a UUID)", false;
  if (const json::Value* n = e.Get("name")) {  // {"en": ..., "ja": ...}, or one text
    for (const auto& [k, v] : n->fields)
      if (v.IsString() && !v.text.empty()) l->names[k] = v.text;
    if (n->IsString() && !n->text.empty()) l->names["en"] = n->text;
  }
  l->name = !l->names.empty() && !l->names.count("en") ? l->names.begin()->second : l->names["en"];
  const json::Value* b = e.Get("base");
  if (b) {
    if (b->type != json::Value::Type::Number || !(b->number >= 0 && b->number < kColors) ||
        b->number != static_cast<double>(static_cast<int>(b->number)))
      return *why = "\"base\" is not 0 to 7", false;
    l->base = static_cast<uint8_t>(b->number);
  }
  l->sprite = e.Str("kind") == "sprite";
  if (const json::Value* o = e.Get("owner")) {
    Uuid u;
    if (ids::Parse(o->IsObject() ? o->Str("uuid") : o->text, &u)) l->owner = u;
  }
  l->body = e.Str("body");
  if (!GoodOpd(l->body)) {
    *why = l->body.empty() || l->body.find('/') != std::string::npos
               ? "\"body\" is not an .opd path the game can open"
               : "\"body\" has no folder: the game opens only a path with a '/', as data/opd/player/l/name.opd";
    return false;
  }
  if (!exists(l->body)) return *why = l->body + " is not in the package", false;
  if (const json::Value* f = e.Get("files")) {
    for (const auto& p : f->items) {
      if (!GoodPath(p.text)) return *why = "\"files\" has a path the game can't open", false;
      if (!exists(p.text)) return *why = p.text + " is not in the package", false;
    }
  }
  return true;
}

}  // namespace

const std::string& NameIn(const Look& l, const std::string& language) {
  const auto it = l.names.find(language);
  return it == l.names.end() || it->second.empty() ? l.name : it->second;
}

std::vector<Look> Read(const std::string& text, uint32_t package, const std::string& folder, const Exists& exists,
                       std::vector<std::string>* log) {
  std::vector<Look> out;
  const std::string who = folder + ": openhod_looks.json";
  json::Value root;
  std::string error;
  if (!json::Parse(text, &root, &error) || !root.IsObject()) {
    log->push_back(who + " can't be read (" + (error.empty() ? "not an object" : error) + "): none of its looks used");
    return out;
  }
  const json::Value* v = root.Get("version");
  if (!v || v->type != json::Value::Type::Number || v->number != 1) {
    log->push_back(who + " is of another version than 1: none of its looks used");
    return out;
  }
  const json::Value* a = root.Get("looks");
  if (!a || !a->IsArray()) {
    log->push_back(who + " has no list \"looks\"");
    return out;
  }
  for (size_t i = 0; i < a->items.size(); ++i) {
    const json::Value& e = a->items[i];
    Look l;
    l.package = package;
    std::string why;
    if (!ReadOne(e, exists, &l, &why)) {
      log->push_back(who + ": look " + std::to_string(i + 1) + (l.name.empty() ? " " : " \"" + l.name + "\" ") + why +
                     ": left out");
      continue;
    }
    if (const json::Value* fx = e.Get("effects")) {
      for (const auto& x : fx->items) {
        Effect f{x.Str("art"), x.Str("body")};
        for (char& c : f.art)
          if (c >= 'A' && c <= 'Z') c = char(c - 'A' + 'a');
        if (GoodOpd(f.art) && GoodOpd(f.body) && exists(f.body))
          l.effects.push_back(std::move(f));
        else
          log->push_back(who + ": look \"" + l.name + "\": the effect for \"" + f.art +
                         "\" can't be used: it keeps the base color");
      }
    }
    out.push_back(std::move(l));
  }
  return out;
}

List::List(std::vector<Look> looks, std::vector<std::string>* log) {
  for (auto& l : looks) {
    if (!by_uuid_.emplace(l.uuid, looks_.size()).second) {
      if (log) log->push_back("look \"" + l.name + "\" (" + ids::Format(l.uuid) + ") is installed twice: the first is used");
      continue;
    }
    if (!l.runtime) by_character_[l.character].push_back(looks_.size());
    looks_.push_back(std::move(l));
  }
}

std::vector<const Look*> List::Of(const Uuid& character) const {
  std::vector<const Look*> out;
  const auto it = by_character_.find(character);
  if (it != by_character_.end())
    for (size_t i : it->second) out.push_back(&looks_[i]);
  return out;
}

const Look* List::Find(const Uuid& look) const {
  const auto it = by_uuid_.find(look);
  return it == by_uuid_.end() ? nullptr : &looks_[it->second];
}

const Look* List::Find(const Uuid& character, const Uuid& look) const {
  const Look* l = Find(look);
  return l && l->character == character ? l : nullptr;
}

void Publish(std::shared_ptr<const List> list) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_list = list ? std::move(list) : std::make_shared<const List>();
}

std::shared_ptr<const List> Installed() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_list;
}

namespace {
// (the look kept alive by its list)
std::shared_ptr<const Look> Hold(const Uuid& character, const Uuid& look) {
  if (look.IsNil()) return nullptr;
  auto list = Installed();
  const Look* l = list->Find(character, look);
  return l ? std::shared_ptr<const Look>(list, l) : nullptr;
}
}  // namespace

namespace {
std::atomic<Uuid (*)(const Uuid&, const Uuid&)> g_translate{nullptr};

// The look of a saved choice: an installed mod's look, or what the saved palette with this UUID is now.
std::shared_ptr<const Look> OfChoice(const Uuid& character, const Uuid& chosen) {
  if (chosen.IsNil()) return nullptr;
  if (auto l = Hold(character, chosen); l && !l->runtime) return l;
  const auto fn = g_translate.load(std::memory_order_acquire);
  return fn ? Hold(character, fn(character, chosen)) : nullptr;
}
}  // namespace

void SetTranslate(Uuid (*fn)(const Uuid&, const Uuid&)) { g_translate.store(fn, std::memory_order_release); }

void Choose(const Uuid& character, const Uuid& look, uint8_t base) {
  if (character.IsNil()) return;
  std::lock_guard<std::mutex> lock(g_mu);
  if (look.IsNil())
    g_choices.erase(character);
  else
    g_choices[character] = {look, static_cast<uint8_t>(base & 7)};
}

void ChooseColor(const Uuid& character, uint8_t color) {
  const Uuid kept = Chosen(character, color);
  if (!kept.IsNil() && !OfChoice(character, kept)) return;
  Choose(character, Uuid{}, color);
}

Uuid Chosen(const Uuid& character, uint8_t color) {
  std::lock_guard<std::mutex> lock(g_mu);
  const auto it = g_choices.find(character);
  return it != g_choices.end() && it->second.base == color ? it->second.look : Uuid{};
}

bool HasChoices() {
  std::lock_guard<std::mutex> lock(g_mu);
  return !g_choices.empty();
}

std::vector<uint8_t> Encode() {
  std::lock_guard<std::mutex> lock(g_mu);
  const uint32_t n = static_cast<uint32_t>(g_choices.size());
  std::vector<uint8_t> out{uint8_t(n >> 24), uint8_t(n >> 16), uint8_t(n >> 8), uint8_t(n)};
  out.reserve(4 + n * kEntryBytes);
  for (const auto& [c, v] : g_choices) {
    out.insert(out.end(), c.b, c.b + 16);
    out.insert(out.end(), v.look.b, v.look.b + 16);
    out.push_back(v.base);
  }
  return out;
}

bool Decode(const uint8_t* data, size_t size) {
  std::map<Uuid, Choice> got;
  bool ok = size >= 4;
  if (ok) {
    const uint32_t n = uint32_t(data[0]) << 24 | uint32_t(data[1]) << 16 | uint32_t(data[2]) << 8 | data[3];
    ok = (size - 4) / kEntryBytes == n && (size - 4) % kEntryBytes == 0;
    for (uint32_t i = 0; ok && i < n; ++i) {
      const uint8_t* p = data + 4 + size_t(i) * kEntryBytes;
      Uuid c;
      Choice v;
      std::memcpy(c.b, p, 16);
      std::memcpy(v.look.b, p + 16, 16);
      v.base = p[32];
      ok = !c.IsNil() && !v.look.IsNil() && v.base < kColors;
      got.emplace(c, v);
    }
  }
  if (!ok) got.clear();
  std::lock_guard<std::mutex> lock(g_mu);
  g_choices = std::move(got);
  return ok;
}

void ClearChoices() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_choices.clear();
}

void SetOverride(const Uuid& look) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_has_override = true;
  g_override = look;
}

void ClearOverride() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_has_override = false;
  g_override = Uuid{};
}

bool HasOverride(Uuid* look) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (look) *look = g_override;
  return g_has_override;
}

std::shared_ptr<const Look> Local(const Uuid& character, uint8_t color) {
  Uuid u;
  if (HasOverride(&u)) return Hold(character, u);
  return OfChoice(character, Chosen(character, color));
}

void SetPending(const Uuid& look) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_pending = look;
}

Uuid Pending() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_pending;
}

void SetMember(uint32_t member, const Uuid& look) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (look.IsNil())
    g_members.erase(member);
  else
    g_members[member] = look;
}

Uuid MemberLook(uint32_t member) {
  std::lock_guard<std::mutex> lock(g_mu);
  const auto it = g_members.find(member);
  return it == g_members.end() ? Uuid{} : it->second;
}

void ForgetMember(uint32_t member) { SetMember(member, Uuid{}); }

void ClearMembers() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_members.clear();
}

std::shared_ptr<const Look> OfMember(uint32_t member, const Uuid& character) {
  return Hold(character, MemberLook(member));
}

void SetPlayer(uint32_t slot, std::shared_ptr<const Look> look) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (look)
    g_players[slot] = std::move(look);
  else
    g_players.erase(slot);
}

std::shared_ptr<const Look> PlayerLook(uint32_t slot) {
  std::lock_guard<std::mutex> lock(g_mu);
  const auto it = g_players.find(slot);
  return it == g_players.end() ? nullptr : it->second;
}

void SetPlayerFile(uint32_t slot, const std::string& file) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (file.empty())
    g_player_files.erase(slot);
  else
    g_player_files[slot] = file;
}

std::string PlayerFile(uint32_t slot) {
  std::lock_guard<std::mutex> lock(g_mu);
  const auto it = g_player_files.find(slot);
  return it == g_player_files.end() ? std::string() : it->second;
}

void ClearPlayers() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_players.clear();
  g_player_files.clear();
}

std::string FileKey(const std::string& path) {
  const size_t colon = path.find(':');
  std::string key = colon == std::string::npos ? path : path.substr(colon + 1);
  for (char& c : key) {
    if (c >= 'A' && c <= 'Z') c = char(c - 'A' + 'a');
    if (c == '\\') c = '/';
  }
  return key;
}

}  // namespace hod::chars::looks
