// OpenHoD: the identity registry (registry.h).
#include "registry.h"

#include "officialdlc.h"
#include "pkgname.h"

#include <algorithm>
#include <atomic>
#include <filesystem>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <string_view>
#include <utility>

#include "../platform/atomic_shared.h"
#include "json_min.h"

namespace hod::ids {

#include "official.inc"

namespace {

std::string Num(uint32_t n) { return std::to_string(n); }

std::string What(Kind k, uint32_t n) { return std::string(KindWord(k)) + " " + Num(n); }

// An entry's optional "owner" (a character's or an item's mod): what is wrong is logged, and the package's stands.
void ReadOwner(const json::Value& v, const std::string& who, Declared* d, std::vector<std::string>* log) {
  const json::Value* o = v.Get("owner");
  if (!o) return;
  Uuid u;
  if (o->IsString() && Parse(o->text, &u) && !u.IsNil())
    d->owner = u;
  else
    log->push_back(who + ": \"owner\" is not a UUID: the package's own used");
}

// One "name"/"uuid" entry of an openhod_ids.json list.
bool ReadDeclared(const json::Value& v, const char* key_field, Declared* out, std::string* why) {
  if (!v.IsObject()) {
    *why = "not an object";
    return false;
  }
  const json::Value* k = v.Get(key_field);
  if (!k || !k->IsString() || k->text.empty()) {
    *why = std::string("no \"") + key_field + "\"";
    return false;
  }
  const json::Value* u = v.Get("uuid");
  if (!u || !u->IsString() || !Parse(u->text, &out->uuid) || out->uuid.IsNil()) {
    *why = "no valid \"uuid\"";
    return false;
  }
  out->key = k->text;
  out->name = v.Str("name");
  out->hidden = v.Bool("hidden", false);
  return true;
}

// An "equips" object (equip.h) read into *out; what is wrong is logged and left out (the rest still holds). `who`
// names the owner in messages. False: not an object.
bool ReadEquipsObject(const json::Value* e, const std::string& who, EquipsDecl* out, std::vector<std::string>* log) {
  if (!e->IsObject()) {
    log->push_back(who + " is not an object: none used");
    return false;
  }
  for (const auto& [k, f] : e->fields)
    if (k != "like" && k != "items" && k != "kinds" && k != "rows")  // (rows: game_characters only; read there)
      log->push_back(who + ": unknown field \"" + k + "\" ignored");
  if (const json::Value* l = e->Get("like")) {
    Uuid u;
    if (l->IsString() && Parse(l->text, &u) && !u.IsNil()) {
      out->has_like = true;
      out->like = u;
    } else {
      log->push_back(who + ": \"like\" is not a UUID: ignored");
    }
  }
  if (const json::Value* a = e->Get("items")) {
    if (!a->IsArray()) {
      log->push_back(who + ": \"items\" is not a list: ignored");
    } else {
      for (size_t i = 0; i < a->items.size(); ++i) {
        Uuid u;
        if (a->items[i].IsString() && Parse(a->items[i].text, &u) && !u.IsNil())
          out->items.push_back(u);
        else
          log->push_back(who + ": items entry " + Num(uint32_t(i + 1)) + " is not a UUID: ignored");
      }
    }
  }
  if (const json::Value* a = e->Get("kinds")) {
    if (!a->IsArray()) {
      log->push_back(who + ": \"kinds\" is not a list: ignored");
    } else {
      for (size_t i = 0; i < a->items.size(); ++i) {
        uint32_t t;
        if (a->items[i].IsString() && EquipKindType(a->items[i].text, &t))
          out->kinds |= 1u << t;
        else
          log->push_back(who + ": kinds entry " + Num(uint32_t(i + 1)) + " is not a kind word: ignored");
      }
    }
  }
  return true;
}

// A character's "equips" (equip.h): read into d->equips.
void ReadEquips(const json::Value& v, Declared* d, std::vector<std::string>* log) {
  const json::Value* e = v.Get("equips");
  if (!e) return;
  const std::string who = "openhod_ids.json: characters \"" + d->key + "\" equips";
  if (ReadEquipsObject(e, who, &d->equips, log)) d->has_equips = true;
}

// "game_characters": [{"uuid", "equips": {...,"rows": [...]}}]: an entry without a valid uuid is refused, a repeated
// uuid keeps the first; what is wrong inside "equips" is logged and left out.
void ReadGameCharacters(const json::Value& root, std::vector<GameCharacterDecl>* out, std::vector<std::string>* log) {
  const json::Value* a = root.Get("game_characters");
  if (!a) return;
  if (!a->IsArray()) {
    log->push_back("openhod_ids.json: \"game_characters\" is not a list: none used");
    return;
  }
  for (size_t i = 0; i < a->items.size(); ++i) {
    const json::Value& e = a->items[i];
    const std::string at = "openhod_ids.json: game_characters entry " + Num(uint32_t(i + 1));
    GameCharacterDecl g;
    const json::Value* u = e.IsObject() ? e.Get("uuid") : nullptr;
    if (!u || !u->IsString() || !Parse(u->text, &g.uuid) || g.uuid.IsNil()) {
      log->push_back(at + " refused (no valid \"uuid\")");
      continue;
    }
    bool dup = false;
    for (const auto& o : *out) dup = dup || o.uuid == g.uuid;
    if (dup) {
      log->push_back(at + " refused (its uuid is declared twice: the first kept)");
      continue;
    }
    for (const auto& [k, f] : e.fields)
      if (k != "uuid" && k != "equips" && k != "name") log->push_back(at + ": unknown field \"" + k + "\" ignored");
    if (const json::Value* q = e.Get("equips")) {
      const std::string who = at + " equips";
      if (ReadEquipsObject(q, who, &g.equips, log)) {
        if (const json::Value* rows = q->Get("rows")) {
          if (!rows->IsArray()) {
            log->push_back(who + ": \"rows\" is not a list: ignored");
          } else {
            for (size_t k = 0; k < rows->items.size(); ++k) {
              if (rows->items[k].IsString() && !rows->items[k].text.empty())
                g.rows.push_back(rows->items[k].text);
              else
                log->push_back(who + ": rows entry " + Num(uint32_t(k + 1)) + " is not a name: ignored");
            }
          }
        }
      }
    }
    out->push_back(std::move(g));
  }
}

// A character's "weapon_sprites" (wsprites.h): read into d->weapon_sprites; what is wrong is logged and left out. Whether
// "like" is an official character is the game side's check (wsprites::OfficialIdOf in chars_game.cpp).
void ReadWeaponSprites(const json::Value& v, Declared* d, std::vector<std::string>* log) {
  const json::Value* e = v.Get("weapon_sprites");
  if (!e) return;
  const std::string who = "openhod_ids.json: characters \"" + d->key + "\" weapon_sprites";
  if (!e->IsObject()) {
    log->push_back(who + " is not an object: none used");
    return;
  }
  d->has_weapon_sprites = true;
  for (const auto& [k, f] : e->fields)
    if (k != "like") log->push_back(who + ": unknown field \"" + k + "\" ignored");
  const json::Value* l = e->Get("like");
  Uuid u;
  if (l && l->IsString() && Parse(l->text, &u) && !u.IsNil()) {
    d->weapon_sprites.has_like = true;
    d->weapon_sprites.like = u;
  } else {
    log->push_back(who + (l ? ": \"like\" is not a UUID: ignored" : ": no \"like\": ignored"));
  }
}

// A u32 given as a JSON number (a whole number) or a "0x" hex string.
bool U32Of(const json::Value& v, uint32_t* out) {
  if (v.type == json::Value::Type::Number) {
    if (v.number < 0 || v.number > 4294967295.0 || v.number != static_cast<double>(static_cast<uint64_t>(v.number)))
      return false;
    *out = static_cast<uint32_t>(v.number);
    return true;
  }
  if (!v.IsString() || v.text.size() < 3 || v.text.size() > 10 || v.text[0] != '0' ||
      (v.text[1] != 'x' && v.text[1] != 'X'))
    return false;
  uint32_t n = 0;
  for (size_t i = 2; i < v.text.size(); ++i) {
    const char c = v.text[i];
    const int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
    if (d < 0) return false;
    n = n << 4 | static_cast<uint32_t>(d);
  }
  *out = n;
  return true;
}

// A character's "module" and "host_values" (OPENHOD_CHAR_MODULES.md F3): what is wrong is logged and left out.
void ReadModule(const json::Value& v, Declared* d, std::vector<std::string>* log) {
  const std::string who = "openhod_ids.json: characters \"" + d->key + "\"";
  if (const json::Value* m = v.Get("module")) {
    static const char* const kTemplates[] = {"alucard", "axearmor", "charlotte", "fuma",  "jonathan", "julius",
                                             "maria",   "richter",  "shanoa",    "simon", "soma",     "yoko"};
    const json::Value* t = m->IsObject() ? m->Get("template") : nullptr;
    const json::Value* o = m->IsObject() ? m->Get("own") : nullptr;
    if (!m->IsObject() || (t != nullptr) == (o != nullptr)) {
      log->push_back(who + " module: one of \"template\" or \"own\" is needed: none used");
    } else if (t) {
      bool known = false;
      for (const char* n : kTemplates) known = known || (t->IsString() && t->text == n);
      if (known) {
        d->module.kind = ModuleDecl::Kind::kTemplate;
        d->module.tmpl = t->text;
      } else {
        log->push_back(who + " module: \"template\" is not one of the 12 template names: none used");
      }
    } else {
      const json::Value* b = m->Get("base");
      const json::Value* r = m->Get("id_rva");
      uint32_t base = 0, rva = 0;
      if (!o->IsString() || o->text.empty() || (b && !U32Of(*b, &base)) || !r || !U32Of(*r, &rva)) {
        log->push_back(who + " module: \"own\" needs a guest path and \"id_rva\" (\"base\" may be left out): none used");
      } else {
        d->module.kind = ModuleDecl::Kind::kOwn;
        d->module.guest = o->text;
        d->module.base = base;
        d->module.id_rva = rva;
      }
    }
  }
  if (const json::Value* h = v.Get("host_values")) {
    if (!h->IsObject()) {
      log->push_back(who + " host_values is not an object: none used");
      return;
    }
    for (const auto& [k, f] : h->fields) {
      uint32_t n = 0;
      if (U32Of(f, &n))
        d->host_values[k] = n;
      else
        log->push_back(who + " host_values \"" + k + "\" is not a number: ignored");
    }
  }
}

// "items": [{"id": <item id: a number or "0x" hex>, "uuid", "name"}]: the item ids this package's own tables hold
// with no UUID elsewhere (a host character's weapon rows, T-9). An official id, a repeated id or uuid is refused.
void ReadItems(const json::Value& root, std::vector<Declared>* out, std::vector<std::string>* log) {
  const json::Value* a = root.Get("items");
  if (!a) return;
  if (!a->IsArray()) {
    log->push_back("openhod_ids.json: \"items\" is not a list: none used");
    return;
  }
  std::set<uint32_t> ids;
  std::set<Uuid> uuids;
  for (size_t i = 0; i < a->items.size(); ++i) {
    const json::Value& e = a->items[i];
    const std::string at = "openhod_ids.json: items entry " + Num(uint32_t(i + 1));
    Declared d;
    uint32_t id = 0;
    const json::Value* k = e.IsObject() ? e.Get("id") : nullptr;
    const json::Value* u = e.IsObject() ? e.Get("uuid") : nullptr;
    if (!k || !U32Of(*k, &id) || id == 0) {
      log->push_back(at + " refused (no item \"id\")");
      continue;
    }
    if (!u || !u->IsString() || !Parse(u->text, &d.uuid) || d.uuid.IsNil()) {
      log->push_back(at + " refused (no valid \"uuid\")");
      continue;
    }
    if (IsOfficial(Kind::Item, id)) {
      log->push_back(at + " refused (item " + Num(id) + " is an official item: it keeps its own UUID)");
      continue;
    }
    if (!ids.insert(id).second || !uuids.insert(d.uuid).second) {
      log->push_back(at + " refused (its id or uuid is declared twice: the first kept)");
      continue;
    }
    d.key = Num(id);
    d.name = e.Str("name");
    ReadOwner(e, at, &d, log);
    out->push_back(std::move(d));
  }
}

void ReadList(const json::Value& root, const char* list, const char* key_field, std::vector<Declared>* out,
              std::vector<std::string>* log) {
  const json::Value* a = root.Get(list);
  if (!a) return;
  if (!a->IsArray()) {
    log->push_back(std::string("openhod_ids.json: \"") + list + "\" is not a list: none used");
    return;
  }
  std::set<std::string> keys;
  std::set<Uuid> uuids;
  for (size_t i = 0; i < a->items.size(); ++i) {
    Declared d;
    std::string why;
    if (!ReadDeclared(a->items[i], key_field, &d, &why)) {
      log->push_back(std::string("openhod_ids.json: ") + list + " entry " + Num(uint32_t(i + 1)) + " refused (" + why +
                     ")");
      continue;
    }
    if (std::string_view(list) == "characters") {
      ReadEquips(a->items[i], &d, log);
      ReadWeaponSprites(a->items[i], &d, log);
      ReadModule(a->items[i], &d, log);
      ReadOwner(a->items[i], "openhod_ids.json: characters \"" + d.key + "\"", &d, log);
      d.mod_title = a->items[i].Str("mod_title");
    }
    if (!keys.insert(d.key).second) {
      log->push_back(std::string("openhod_ids.json: ") + list + " \"" + d.key + "\" declared twice: the first kept");
      continue;
    }
    if (!uuids.insert(d.uuid).second) {
      log->push_back(std::string("openhod_ids.json: ") + list + " uuid " + Format(d.uuid) +
                     " declared twice: the first kept");
      continue;
    }
    out->push_back(std::move(d));
  }
}

}  // namespace

bool EquipKindType(std::string_view word, uint32_t* type) {
  static constexpr std::pair<std::string_view, uint32_t> kWords[] = {
      {"weapon", 3}, {"armor", 4},  {"subweapon", 5}, {"soul", 6},     {"darkmagic", 7},   {"spell", 8},
      {"glyph", 9},  {"spirit", 10}, {"beast", 11},    {"martial", 12}, {"consumable", 13},
      {"special", 14}};  // (special: everyone may use it anyway)
  for (const auto& [w, t] : kWords)
    if (w == word) {
      *type = t;
      return true;
    }
  return false;
}

// ---- the official table ----

bool IsOfficial(Kind k, uint32_t n) {
  switch (k) {
    case Kind::Enemy:
      for (const auto& r : kOfficialEnemies)
        if (n >= r.first && n <= r.last) return true;
      return false;
    case Kind::Item:
      for (const auto& r : kOfficialItems)
        if (n >= r.first && n - r.first < r.count) return true;
      return false;
    case Kind::Chapter:
      return n >= 1 && n <= kOfficialChapterLast;
    case Kind::Character:
      for (uint8_t c : kOfficialCharacters)
        if (c == n) return true;
      return false;
    case Kind::Package:
      for (uint8_t o : kOfficialPackages)
        if (o == n) return true;
      return false;
    case Kind::CloneClass:
      return false;
  }
  return false;
}

uint32_t EnemyPackage(uint32_t r) { return r < kEnemyFirstDlc ? 0 : (r - kEnemyFirstDlc) / kEnemyPerPackage + 1; }

// ---- inputs ----

namespace {

// 1 to `max` characters of A-Z a-z 0-9 _ (a cue or bank name: it goes into game paths and cue slots as it is).
bool PlainName(std::string_view s, size_t max) {
  if (s.empty() || s.size() > max) return false;
  for (const char c : s)
    if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_')) return false;
  return true;
}

// mod.json "select_voice": a wrong entry is left out and logged.
void ReadSelectVoices(const json::Value& mod, std::map<Uuid, SelectVoiceDecl>* out, std::vector<std::string>* log) {
  const json::Value* list = mod.Get("select_voice");
  if (!list) return;
  if (!list->IsObject()) {
    log->push_back("mod.json \"select_voice\" is not an object: not used");
    return;
  }
  constexpr std::string_view kDir = "data/sound/", kExt = ".xsb";
  for (const auto& [key, v] : list->fields) {
    const auto no = [&](const char* why) { log->push_back("mod.json select_voice " + key + ": " + why + ": not used"); };
    Uuid u;
    if (!Parse(key, &u) || u.IsNil()) {
      no("not a UUID");
      continue;
    }
    if (!v.IsObject()) {
      no("not an object");
      continue;
    }
    SelectVoiceDecl d;
    const std::string bank = v.Str("bank");
    if (bank.size() <= kDir.size() + kExt.size() || bank.compare(0, kDir.size(), kDir) != 0 ||
        bank.compare(bank.size() - kExt.size(), kExt.size(), kExt) != 0 ||
        !PlainName(d.bank = bank.substr(kDir.size(), bank.size() - kDir.size() - kExt.size()), 40)) {
      no("\"bank\" is not data/sound/<name>.xsb");
      continue;
    }
    d.cue = v.Str("cue");
    if (!PlainName(d.cue, 63)) {
      no("\"cue\" is not a cue name");
      continue;
    }
    if (const json::Value* ja = v.Get("cue_ja"); ja && ja->type != json::Value::Type::Null) {
      if (ja->IsString() && PlainName(ja->text, 63)) {
        d.cue_ja = ja->text;
        const bool twin = d.cue_ja.starts_with("VXJ_") && d.bank.starts_with("VX_");
        d.bank_ja = twin ? "VXJ_" + d.bank.substr(3) : d.bank;
      } else
        log->push_back("mod.json select_voice " + key + ": \"cue_ja\" is not a cue name: the English cue is used");
    }
    if (!out->emplace(u, std::move(d)).second) no("given twice");
  }
}

}  // namespace

PackageDecl ReadPackage(uint32_t number, const std::string& folder, const std::string* mod_json,
                        const std::string* openhod_ids) {
  PackageDecl p;
  p.number = number;
  p.folder = folder;
  if (mod_json) {
    p.has_mod_json = true;
    json::Value v;
    std::string err;
    if (!json::Parse(*mod_json, &v, &err) || !v.IsObject()) {
      p.log.push_back("mod.json can't be read (" + (err.empty() ? std::string("not an object") : err) + ")");
    } else {
      if (const json::Value* u = v.Get("uuid")) {
        if (u->IsString() && Parse(u->text, &p.uuid) && !p.uuid.IsNil()) {
          p.has_uuid = true;
        } else {
          p.log.push_back("mod.json \"uuid\" is not a UUID");
        }
      }
      ReadSelectVoices(v, &p.select_voice, &p.log);
    }
  }
  if (openhod_ids) {
    json::Value v;
    std::string err;
    if (!json::Parse(*openhod_ids, &v, &err) || !v.IsObject()) {
      p.log.push_back("openhod_ids.json can't be read (" + (err.empty() ? std::string("not an object") : err) +
                      "): not used");
      return p;
    }
    const json::Value* ver = v.Get("version");
    if (!ver || ver->type != json::Value::Type::Number || ver->number != 1) {
      p.log.push_back("openhod_ids.json is not version 1: not used");
      return p;
    }
    p.has_ids = true;
    if (const json::Value* pk = v.Get("package"); pk && pk->IsObject()) {
      Uuid u;
      const std::string t = pk->Str("uuid");
      if (!t.empty()) {
        if (!Parse(t, &u) || u.IsNil()) {
          p.log.push_back("openhod_ids.json: package uuid is not a UUID");
        } else if (!p.has_uuid) {
          p.uuid = u;
          p.has_uuid = true;
        } else if (u != p.uuid) {
          p.log.push_back("openhod_ids.json: package uuid " + Format(u) + " is not mod.json's " + Format(p.uuid) +
                          ": mod.json's kept");
        }
      }
    }
    ReadList(v, "enemies", "record", &p.enemies, &p.log);
    ReadList(v, "chapters", "stage_dir", &p.chapters, &p.log);
    ReadList(v, "characters", "def", &p.characters, &p.log);
    ReadItems(v, &p.items, &p.log);
    ReadGameCharacters(v, &p.game_characters, &p.log);
  }
  return p;
}

std::vector<IdentityLine> ParseIdentity(const std::string& text, std::vector<std::string>* log) {
  std::vector<IdentityLine> out;
  std::istringstream in(text);
  std::string line;
  int no = 0;
  while (std::getline(in, line)) {
    ++no;
    while (!line.empty() && (line.back() == '\r' || line.back() == ' ' || line.back() == '\t')) line.pop_back();
    size_t s = line.find_first_not_of(" \t");
    if (s == std::string::npos || line[s] == '#') continue;
    // kind, number, uuid separated by spaces; the name is the rest (after one space)
    std::string f[3];
    size_t pos = s;
    bool ok = true;
    for (int i = 0; i < 3 && ok; ++i) {
      pos = line.find_first_not_of(" \t", pos);
      if (pos == std::string::npos) {
        ok = false;
        break;
      }
      const size_t e = line.find_first_of(" \t", pos);
      f[i] = line.substr(pos, e == std::string::npos ? std::string::npos : e - pos);
      pos = e == std::string::npos ? line.size() : e;
    }
    IdentityLine l{};
    const char* why = nullptr;
    if (!ok) {
      why = "fewer than three fields";
    } else if (!KindFromWord(f[0], &l.kind)) {
      why = "unknown kind";
    } else if (f[1].empty() || f[1].size() > 9 || f[1].find_first_not_of("0123456789") != std::string::npos) {
      why = "the number is not a whole number";
    } else if (!Parse(f[2], &l.uuid) || l.uuid.IsNil()) {
      why = "not a UUID";
    }
    if (why) {
      if (log) log->push_back("identity.txt line " + Num(uint32_t(no)) + " refused (" + why + ")");
      continue;
    }
    l.number = static_cast<uint32_t>(std::stoul(f[1]));
    const size_t name_at = line.find_first_not_of(" \t", pos);
    if (name_at != std::string::npos) l.name = line.substr(name_at);
    out.push_back(std::move(l));
  }
  return out;
}

bool ReadRecordMap(const ReadFn& read, std::vector<LoadedRecord>* out, std::string* why) {
  auto ld32 = [&read](uint32_t a, uint32_t* v) {
    uint8_t b[4];
    if (!read(a, b, 4)) return false;
    *v = uint32_t(b[0]) << 24 | uint32_t(b[1]) << 16 | uint32_t(b[2]) << 8 | b[3];
    return true;
  };
  auto fail = [why](const char* w) {
    if (why) *why = w;
    return false;
  };
  out->clear();
  uint32_t mgr = 0, head = 0, size = 0, root = 0;
  uint8_t nil = 0;
  if (!ld32(kEnemyMgrGlobal, &mgr) || !mgr) return fail("no enemy manager yet");
  if (!ld32(mgr + kRecordMapHead, &head) || !head || !ld32(mgr + kRecordMapSize, &size) || !read(head + 0x15, &nil, 1) ||
      !nil || !ld32(head + 4, &root))
    return fail("the record map does not look like one");
  if (size > 1u << 20) return fail("the record map is too large");   // (a guard: more than memory holds records for)
  std::vector<std::pair<uint32_t, int>> stack{{root, 0}};
  uint32_t seen = 0;
  while (!stack.empty()) {
    const auto [node, depth] = stack.back();
    stack.pop_back();
    if (!node || !read(node + 0x15, &nil, 1)) return fail("the record map can't be walked");
    if (nil) continue;
    if (++seen > size || depth > 64) return fail("the record map can't be walked");
    uint32_t left = 0, right = 0, index = 0, rec = 0;
    if (!ld32(node, &left) || !ld32(node + 8, &right) || !ld32(node + 0xC, &index) || !ld32(node + 0x10, &rec))
      return fail("the record map can't be walked");
    stack.push_back({left, depth + 1});
    stack.push_back({right, depth + 1});
    char nm[17] = {};
    if (!rec || !read(rec + kRecordName, nm, 16)) return fail("a record's name can't be read");
    out->push_back(LoadedRecord{index, std::string(nm)});
  }
  if (seen != size) return fail("the record map's size is not its node count");
  return true;
}

// ---- the package folders ----

namespace fs = std::filesystem;

namespace {
constexpr uintmax_t kMaxFile = 16u << 20;

}  // namespace

bool ReadTextFile(const fs::path& p, std::string* out) {
  std::error_code ec;
  if (!fs::is_regular_file(p, ec)) return false;
  const auto size = fs::file_size(p, ec);
  if (ec || size > kMaxFile) return false;
  std::ifstream f(p, std::ios::binary);
  if (!f) return false;
  std::ostringstream ss;
  ss << f.rdbuf();
  *out = ss.str();
  return true;
}

namespace {

std::string U8(const fs::path& p) {
  const auto s = p.u8string();
  return std::string(s.begin(), s.end());
}

}  // namespace

// (the game's own package file; DLC_99_AND_HODPATCH.md P4)
bool PackageNumber(const fs::path& dir, uint32_t* n) {
  std::error_code ec;
  for (fs::directory_iterator it(dir / "000info", ec), end; !ec && it != end; it.increment(ec)) {
    if (const uint32_t number = PackageOfFileName(U8(it->path().filename()))) {
      *n = number;
      return true;
    }
  }
  return false;
}

namespace {

std::string LowerName(const fs::path& p) {
  std::string name = U8(p.filename());
  for (char& c : name) c = (c >= 'A' && c <= 'Z') ? static_cast<char>(c + 32) : c;
  return name;
}

// `rel` (lower case, '/') below dir, in any spelling: a console's package and a disk may write its letters differently.
bool HasFile(fs::path dir, std::string_view rel) {
  for (;;) {
    const size_t end = rel.find('/');
    const std::string_view part = rel.substr(0, end);
    std::error_code ec;
    bool found = false;
    for (fs::directory_iterator it(dir, ec), stop; !ec && it != stop; it.increment(ec)) {
      if (LowerName(it->path()) != part) continue;
      dir = it->path();
      found = true;
      break;
    }
    if (!found) return false;
    if (end == std::string_view::npos) return fs::is_regular_file(dir, ec);
    rel.remove_prefix(end + 1);
  }
}

bool EndsWith(const std::string& s, std::string_view tail) {
  return s.size() >= tail.size() && s.compare(s.size() - tail.size(), tail.size(), tail) == 0;
}

}  // namespace

bool IsOfficialPackage(const fs::path& dir, uint32_t* number) {
  const std::string name = LowerName(dir);
  // (a longer name is cut by the runtime, to another folder's; ".installing": the SDK's unpacking that was stopped)
  if (name.size() > kContentNameMax) return false;
  for (const char* left : {".installing", ".old", ".tmp"})
    if (EndsWith(name, left)) return false;
  // (tools/hodlib/gamepaths.py CUSTOM_PREFIXES)
  for (const char* tools : {"hodmod_", "hodgamemod_", "hodeditor", "hodmusic_", "hodtitles_"})
    if (name.rfind(tools, 0) == 0) return false;
  uint32_t n = 0;
  if (!PackageNumber(dir, &n)) return false;
  const OfficialDlc* d = OfficialDlcOfNumber(n);
  std::error_code ec;
  if (!d || fs::exists(dir / "mod.json", ec) || !HasFile(dir, d->mark)) return false;
  if (number) *number = n;
  return true;
}

std::vector<OfficialFolder> OfficialFolders(const fs::path& content) {
  std::map<uint32_t, std::vector<std::string>> by;
  std::error_code ec;
  for (fs::directory_iterator it(content, ec), end; !ec && it != end; it.increment(ec)) {
    uint32_t n = 0;
    std::error_code dir_ec;
    if (it->is_directory(dir_ec) && IsOfficialPackage(it->path(), &n)) by[n].push_back(U8(it->path().filename()));
  }
  std::vector<OfficialFolder> out;
  for (auto& [n, names] : by) {
    std::string own = OfficialDlcOfNumber(n)->name;
    for (char& c : own) c = (c >= 'A' && c <= 'Z') ? static_cast<char>(c + 32) : c;
    const auto rank = [&](const std::string& name) {
      const std::string low = LowerName(fs::path(std::u8string(name.begin(), name.end())));
      return low == own ? 0 : 1;
    };
    std::sort(names.begin(), names.end(), [&](const std::string& a, const std::string& b) {
      return std::pair(rank(a), a) < std::pair(rank(b), b);
    });
    out.push_back({n, names.front(), {names.begin() + 1, names.end()}});
  }
  return out;
}

std::string NameToInstall(const fs::path& content, const std::vector<OfficialFolder>& have, const std::string& root,
                          const std::string& file_name) {
  const auto taken = [&](const std::string& name) {
    std::error_code ec;
    size_t end = std::min(name.size(), kContentNameMax);
    while (end && end < name.size() && (static_cast<uint8_t>(name[end]) & 0xC0) == 0x80) --end;  // (whole letters)
    const std::string cut = name.substr(0, end);
    return fs::is_directory(content / fs::path(std::u8string(cut.begin(), cut.end())), ec);
  };
  const OfficialDlc* d = OfficialDlcOfRoot(root);
  if (!d) return taken(file_name) ? "" : file_name;
  for (const auto& f : have)
    if (f.number == d->number) return "";
  if (!taken(d->name)) return d->name;
  uint32_t there = 0;
  if (PackageNumber(content / d->name, &there) && there == d->number) return "";  // (damaged, as far as seen: left as it is)
  // Another package lies under this DLC's name (two files with swapped names): it stays.
  std::string other = root + "58";
  for (char& c : other) c = (c >= 'a' && c <= 'z') ? static_cast<char>(c - 32) : c;
  return taken(other) ? "" : other;
}

std::vector<PackageDecl> ScanPackages(const fs::path& content) {
  std::vector<PackageDecl> out;
  std::error_code ec;
  for (fs::directory_iterator it(content, ec), end; !ec && it != end; it.increment(ec)) {
    std::error_code dec;
    if (!it->is_directory(dec)) continue;
    uint32_t n = 0;
    if (!PackageNumber(it->path(), &n)) continue;
    std::string mod, ids;
    const bool has_mod = ReadTextFile(it->path() / "mod.json", &mod);
    const bool has_ids = ReadTextFile(it->path() / "openhod_ids.json", &ids);
    out.push_back(ReadPackage(n, U8(it->path().filename()), has_mod ? &mod : nullptr, has_ids ? &ids : nullptr));
    out.back().has_enemy_folder = fs::is_directory(it->path() / "data" / "enemy", dec);
  }
  return out;
}


// ---- the table ----

namespace {
std::string Lower(std::string s) {
  for (char& c : s)
    if (c >= 'A' && c <= 'Z') c = static_cast<char>(c + 32);
  return s;
}
}  // namespace

bool Table::Insert(Kind k, uint32_t n, const Uuid& u, bool official, bool unstable, const std::string& source,
                   const Uuid& owner, uint32_t package, const std::string& title) {
  const int ki = static_cast<int>(k);
  auto at = by_index_[ki].find(n);
  if (at != by_index_[ki].end()) {
    if (at->second.uuid == u) return true;
    log_.push_back("hodids: two UUIDs on " + What(k, n) + ": " + Format(at->second.uuid) + " kept, " + Format(u) +
                   " (" + source + ") not used");
    conflicts_.push_back("ID conflict: " + What(k, n) + " has two UUIDs: " + at->second.source + " kept, " + source +
                         " not used");
    conflict_pairs_.emplace_back(at->second.source, source);
    return false;
  }
  auto other = by_uuid_[ki].find(u);
  // the same enemy in another package (every record that has the UUID is asked: three packages may hold it)
  bool shared = k == Kind::Enemy && other != by_uuid_[ki].end() && !official && package;
  const Slot* unlike = nullptr;
  if (shared)
    for (const auto& [m, s] : by_index_[ki]) {
      if (!(s.uuid == u)) continue;
      if (s.official || !s.package || s.package == package) shared = false;
      if (!unlike && !s.title.empty() && !title.empty() && Lower(s.title) != Lower(title)) unlike = &s;
    }
  if (shared && unlike) {
    // (two names: perhaps two enemies with one UUID, so the player is told. Both keep it all the same: a new version of an
    // enemy may have another name, and a count for both does less harm than none for one)
    conflicts_.push_back("ID conflict: one enemy UUID with two names: " + unlike->title + " (" + unlike->source + "), " + title +
                         " (" + source + ")");
    both_used_.insert(conflict_pairs_.size());
    conflict_pairs_.emplace_back(unlike->title + ", " + unlike->source, title + ", " + source);
  }
  if (shared) {
    log_.push_back("hodids: enemy " + Format(u) + " is in several packages: " + Num(n) + " (" + source + ") is the same as " +
                   Num(other->second) + " (" + by_index_[ki][other->second].source + ")");
    by_index_[ki][n] = Slot{u, official, unstable, owner, source, package, title};
    return true;
  }
  if (other != by_uuid_[ki].end()) {
    log_.push_back("hodids: " + std::string(KindWord(k)) + " " + Format(u) + " on two numbers: " +
                   Num(other->second) + " kept, " + Num(n) + " (" + source + ") not used");
    // (a derived UUID colliding follows from two packages sharing one UUID, which has its own notice: log only)
    if (!source.ends_with("(derived)")) {
      conflict_pairs_.emplace_back(by_index_[ki][other->second].source, source);
      conflicts_.push_back("ID conflict: one " + std::string(KindWord(k)) + " UUID declared twice: " +
                           by_index_[ki][other->second].source + " (" + Num(other->second) + ") kept, " + source +
                           " (" + Num(n) + ") not used");
    }
    return false;
  }
  by_index_[ki][n] = Slot{u, official, unstable, owner, source, package, title};
  by_uuid_[ki][u] = n;
  if (unstable) {
    log_.push_back("hodids: " + What(k, n) + " has no declared UUID and its package none either: " + Format(u) +
                   " (unstable: it changes if the package moves; the Mod Loader writes openhod_ids.json)");
  }
  return true;
}

bool Table::IndexOf(Kind k, const Uuid& u, uint32_t* index) const {
  const auto& m = by_uuid_[static_cast<int>(k)];
  auto it = m.find(u);
  if (it == m.end()) return false;
  if (index) *index = it->second;
  return true;
}

bool Table::UuidOf(Kind k, uint32_t index, Uuid* out) const {
  const auto& m = by_index_[static_cast<int>(k)];
  auto it = m.find(index);
  if (it == m.end()) return false;
  if (out) *out = it->second.uuid;
  return true;
}

bool Table::IsUnstable(Kind k, uint32_t index) const {
  const auto& m = by_index_[static_cast<int>(k)];
  auto it = m.find(index);
  return it != m.end() && it->second.unstable;
}

bool Table::OwnerOf(Kind k, uint32_t index, Uuid* out) const {
  const auto& m = by_index_[static_cast<int>(k)];
  auto it = m.find(index);
  if (it == m.end() || it->second.owner.IsNil()) return false;
  if (out) *out = it->second.owner;
  return true;
}

std::vector<Entry> Table::NonOfficial() const {
  std::vector<Entry> out;
  for (int ki = 0; ki < kKindCount; ++ki)
    for (const auto& [n, s] : by_index_[ki])
      if (!s.official) out.push_back(Entry{static_cast<Kind>(ki), n, s.uuid, false, s.unstable});
  return out;
}

std::vector<uint32_t> Table::Numbers(Kind k) const {
  std::vector<uint32_t> out;
  for (const auto& [n, slot] : by_index_[static_cast<size_t>(k)]) out.push_back(n);
  return out;
}

size_t Table::Count(Kind k) const { return by_index_[static_cast<int>(k)].size(); }

Names NamesOf(const Inputs& in) {
  Names out;
  auto add = [&out](Kind k, const Uuid& u, const std::string& name) {
    if (!name.empty() && !u.IsNil()) out.try_emplace({k, u}, name);
  };
  for (const auto& p : in.packages) {
    for (const auto& d : p.chapters) add(Kind::Chapter, d.uuid, d.name);
    for (const auto& d : p.items) add(Kind::Item, d.uuid, d.name);
    for (const auto& d : p.characters) add(Kind::Character, d.uuid, d.name);
  }
  for (const auto& l : in.identity) add(l.kind, l.uuid, l.name);
  return out;
}

std::shared_ptr<const Table> Build(const Inputs& in) {
  auto t = std::make_shared<Table>();
  t->records_known_ = in.records_known;
  // 1. the official table
  auto official = [&](Kind k, uint32_t n) { t->Insert(k, n, OfficialUuid(k, n), true, false, "official"); };
  for (const auto& r : kOfficialEnemies)
    for (uint32_t i = r.first; i <= r.last; ++i) official(Kind::Enemy, i);
  for (const auto& r : kOfficialItems)
    for (uint32_t i = 0; i < r.count; ++i) official(Kind::Item, r.first + i);
  for (uint32_t c = 1; c <= kOfficialChapterLast; ++c) official(Kind::Chapter, c);
  for (uint8_t c : kOfficialCharacters) official(Kind::Character, c);
  for (uint8_t p : kOfficialPackages) official(Kind::Package, p);

  // 2. the packages
  std::vector<const PackageDecl*> pk;
  for (const auto& p : in.packages) pk.push_back(&p);
  std::stable_sort(pk.begin(), pk.end(), [](auto* a, auto* b) { return a->number < b->number; });
  std::map<uint32_t, const PackageDecl*> by_number;
  for (const PackageDecl* p : pk) {
    for (const auto& l : p->log) t->log_.push_back("hodids: package " + Num(p->number) + " (" + p->folder + "): " + l);
    if (!by_number.emplace(p->number, p).second) {
      t->log_.push_back("hodids: package " + Num(p->number) + " is in two folders (" + by_number[p->number]->folder +
                        ", " + p->folder + "): the first one's declarations are used");
      t->conflicts_.push_back("ID conflict: package " + Num(p->number) + " is in two folders: " +
                              by_number[p->number]->folder + " kept, " + p->folder + " not used");
      t->conflict_pairs_.emplace_back(by_number[p->number]->folder, p->folder);
      continue;
    }
    if (IsOfficial(Kind::Package, p->number)) {
      if (p->has_ids || p->has_uuid) {
        t->log_.push_back("hodids: package " + Num(p->number) + " (" + p->folder +
                          ") is at an official DLC number: its declarations are not used");
      }
      continue;
    }
    if (p->has_uuid) t->Insert(Kind::Package, p->number, p->uuid, false, false, "package folder " + p->folder, p->uuid);
    for (const auto& d : p->items)   // (its own tables' items: T-9; ReadItems kept non-official ids only)
      t->Insert(Kind::Item, static_cast<uint32_t>(std::stoul(d.key)), d.uuid, false, false,
                "package folder " + p->folder + " item " + d.key +
                    (d.owner.IsNil() ? std::string() : " of mod " + Format(d.owner)),
                OwnerOf(*p, d));
  }
  // A record's package: the installed package with enemies whose first index is the nearest at or below it (a
  // package with more than 10 records runs on into the next numbers' places, as Origins and Legend of Fuma do; the
  // tools never put another package there). With none, the stride's own package.
  auto owner = [&by_number](uint32_t index) {
    uint32_t best = 0;
    for (const auto& [n, p] : by_number)
      if ((p->has_enemy_folder || !p->enemies.empty()) && n && kEnemyFirstDlc + (n - 1) * kEnemyPerPackage <= index)
        best = n;
    return best ? best : EnemyPackage(index);
  };
  if (in.records_known) {
    std::vector<LoadedRecord> recs = in.records;
    std::sort(recs.begin(), recs.end(), [](const auto& a, const auto& b) { return a.index < b.index; });
    std::map<uint32_t, std::set<std::string>> loaded;  // package -> record names loaded from it
    std::map<const PackageDecl*, std::map<std::string_view, const Declared*>> by_key;  // (a key twice: the last)
    for (const auto& r : recs) {
      if (IsOfficial(Kind::Enemy, r.index)) continue;
      const uint32_t pn = r.package ? r.package : owner(r.index);
      loaded[pn].insert(r.name);
      auto it = by_number.find(pn);
      const PackageDecl* p = it == by_number.end() || IsOfficial(Kind::Package, pn) ? nullptr : it->second;
      const Declared* d = nullptr;
      if (p) {
        const auto [at, fresh] = by_key.try_emplace(p);
        if (fresh)
          for (const auto& e : p->enemies) at->second[e.key] = &e;
        if (const auto hit = at->second.find(r.name); hit != at->second.end()) d = hit->second;
      }
      const std::string src = "record " + r.name + " of package " + Num(pn);
      const auto k = in.known_names.find(r.name);
      const std::string& known = k == in.known_names.end() ? r.name : k->second;
      if (d) {
        t->Insert(Kind::Enemy, r.index, d->uuid, false, false, src, OwnerOf(*p, *d), pn, d->name);
      } else if (p && p->has_uuid) {
        t->Insert(Kind::Enemy, r.index, V5(p->uuid, "enemy/" + known), false, false, src + " (derived)", p->uuid);
        // (no package given: two packages with one UUID are a conflict themselves, so nothing says their enemies are the same)
      } else {
        t->Insert(Kind::Enemy, r.index, V5(kNsHod, "unowned/" + Num(pn) + "/enemy/" + known), false, true, src);
      }
    }
    for (const auto& [n, p] : by_number) {
      if (IsOfficial(Kind::Package, n)) continue;
      for (const auto& e : p->enemies)
        if (!loaded[n].count(e.key))
          t->log_.push_back("hodids: package " + Num(n) + " (" + p->folder + ") declares record " + e.key +
                            ", which the game did not load: " + Format(e.uuid) + " is dormant");
    }
  }

  // 3. identity.txt
  for (const auto& l : in.identity) {
    if (l.kind == Kind::Enemy || l.kind == Kind::Character || l.kind == Kind::CloneClass) {
      t->log_.push_back("hodids: identity.txt names " + What(l.kind, l.number) +
                        ": not used (enemy numbers are the game's, character run ids the registry's)");
      continue;
    }
    if (IsOfficial(l.kind, l.number)) {
      if (l.uuid != OfficialUuid(l.kind, l.number))
        t->log_.push_back("hodids: identity.txt gives official " + What(l.kind, l.number) + " the UUID " +
                          Format(l.uuid) + ": not used (official numbers keep their own)");
      continue;
    }
    t->Insert(l.kind, l.number, l.uuid, false, false, "identity.txt " + l.name);
  }

  // the hash
  uint64_t h = 1469598103934665603ull;
  auto mix = [&h](uint8_t b) { h = (h ^ b) * 1099511628211ull; };
  for (const Entry& e : t->NonOfficial()) {
    mix(static_cast<uint8_t>(e.kind));
    for (int s = 24; s >= 0; s -= 8) mix(static_cast<uint8_t>(e.number >> s));
    for (uint8_t b : e.uuid.b) mix(b);
  }
  t->hash_ = h;
  return t;
}

// ---- the running game's table ----

namespace {
platform::AtomicShared<const Table> g_current;
}

void Publish(std::shared_ptr<const Table> t) { g_current.store(std::move(t), std::memory_order_release); }

std::shared_ptr<const Table> Current() {
  auto t = g_current.load(std::memory_order_acquire);
  if (t) return t;
  static const std::shared_ptr<const Table> official_only = Build(Inputs{});
  return official_only;
}

}  // namespace hod::ids
