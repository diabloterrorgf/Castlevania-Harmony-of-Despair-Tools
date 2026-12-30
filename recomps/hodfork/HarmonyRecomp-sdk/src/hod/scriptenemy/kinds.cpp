// OpenHoD: the kinds of script enemies (kinds.h).
#include "kinds.h"

#ifndef HOD_FORK_HOST
#define HOD_FORK_HOST 1   // (hodai_sound.h: the game loads any number of banks here)
#endif
#include "../behaviour/proxy/enemyai/hodai_sound.h"   // (what a bank's name may be)

#include <cmath>
#include <mutex>
#include <shared_mutex>
#include <map>
#include <unordered_map>
#include <unordered_set>

namespace hod::scriptenemy {

namespace {

struct Named {
  uint32_t package;
  std::shared_ptr<const Kind> kind;  // null: no script enemy
};
struct Known {
  std::shared_mutex mu;
  std::vector<std::shared_ptr<const Kind>> all;
  std::unordered_map<std::string, std::vector<Named>> by_record;  // every record of the name
};
Known& K() {
  static Known* k = new Known();  // never destroyed: a game worker may still ask at exit
  return *k;
}

using Type = json::Value::Type;

bool Name(const std::string& s, bool dash) {
  if (s.empty() || s[0] < 'a' || s[0] > 'z') return false;
  for (char c : s)
    if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || (dash && c == '-'))) return false;
  return true;
}

// "data/enemy/<folder>/p_<stem>.opd": the game takes the pages' and palette's names from it
bool SpritePath(const std::string& s) {
  const std::string head = "data/enemy/", tail = ".opd";
  if (s.size() <= head.size() + tail.size() || s.compare(0, head.size(), head) || s.compare(s.size() - 4, 4, tail)) return false;
  const size_t slash = s.find('/', head.size());
  if (slash == std::string::npos || slash == head.size() || s.find('/', slash + 1) != std::string::npos) return false;
  if (s.compare(slash + 1, 2, "p_") || s.size() <= slash + 3 + tail.size()) return false;
  for (size_t i = head.size(); i < s.size() - tail.size(); ++i) {
    const char c = s[i];
    if (i != slash && !((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_')) return false;
  }
  return true;
}

bool Whole(const json::Value& v, int32_t* out) {
  if (v.type != Type::Number || std::floor(v.number) != v.number || std::fabs(v.number) > 32767) return false;
  *out = static_cast<int32_t>(v.number);
  return true;
}

// A bool key: absent keeps *out. False: something else is there.
bool Flag(const json::Value& e, const char* key, bool* out) {
  const json::Value* v = e.Get(key);
  if (!v) return true;
  if (v->type != Type::Bool) return false;
  *out = v->boolean;
  return true;
}

// A number between two others; absent keeps *out
bool Number(const json::Value& e, const char* key, double least, double most, float* out) {
  const json::Value* v = e.Get(key);
  if (!v) return true;
  if (v->type != Type::Number || !(v->number >= least && v->number <= most)) return false;
  *out = static_cast<float>(v->number);
  return true;
}
bool BoxOf(const json::Value* b, Box* out) {
  int32_t v[4];
  bool ok = b && b->IsArray() && b->items.size() == 4;
  for (size_t i = 0; ok && i < 4; ++i) ok = Whole(b->items[i], &v[i]);
  if (!ok || v[0] >= v[2] || v[1] >= v[3]) return false;
  *out = {v[0], v[1], v[2], v[3]};
  return true;
}
// "end" / "pass"; absent keeps *ends
bool Ends(const json::Value& e, const char* key, bool* ends) {
  const json::Value* v = e.Get(key);
  if (!v) return true;
  if (!v->IsString() || (v->text != "end" && v->text != "pass")) return false;
  *ends = v->text == "end";
  return true;
}
// What kinds of harm there are, as bits of the word the game gives every attack (kElementBits in bh_api.h, for hurt events)
constexpr struct {
  const char* name;
  uint32_t bit;
} kElements[] = {{"slash", 0x20}, {"strike", 0x40}, {"pierce", 0x80}, {"fire", 0x100}, {"ice", 0x200}, {"lightning", 0x400},
                 {"holy", 0x800}, {"dark", 0x1000}, {"curse", 0x2000}, {"poison", 0x4000}, {"stone", 0x8000}};
constexpr const char* kElementsAre = "\" has to be a list of: slash, strike, pierce, fire, ice, lightning, holy, dark, curse, poison, stone";
// A list of their names, [] is none of them; absent keeps *bits
bool Elements(const json::Value& e, const char* key, uint32_t* bits) {
  const json::Value* v = e.Get(key);
  if (!v || v->type == Type::Null) return true;
  if (!v->IsArray()) return false;
  uint32_t all = 0;
  for (const auto& n : v->items) {
    uint32_t bit = 0;
    for (const auto& k : kElements)
      if (n.IsString() && n.text == k.name) bit = k.bit;
    if (!bit) return false;
    all |= bit;
  }
  *bits = all;
  return true;
}
// One of its own sounds by name, or one of the game's by number; absent: none
bool SoundOf(const json::Value& e, const char* key, const Kind& k, Sound* out) {
  const json::Value* v = e.Get(key);
  if (!v || v->type == Type::Null) return true;
  int32_t n = 0;
  if (Whole(*v, &n) && n >= 0) return out->game = n, true;
  if (!v->IsString()) return false;
  for (size_t i = 0; i < k.sounds.size(); ++i)
    if (k.sounds[i] == v->text) return out->own = static_cast<int>(i), true;
  return false;
}

std::string ReadSounds(const json::Value& e, Kind* k) {
  const json::Value* s = e.Get("sounds");
  if (!s || s->type == Type::Null) return {};
  if (!s->IsObject()) return "\"sounds\" has to be an object";
  if (const json::Value* names = s->Get("names")) {
    if (!names->IsArray()) return "\"sounds\": \"names\" has to be a list of names";
    std::unordered_set<std::string> seen;
    for (const auto& n : names->items) {
      if (!n.IsString() || n.text.empty() || n.text.size() > 63 || !seen.insert(n.text).second)
        return "\"sounds\": a name is a text of 1 to 63 bytes, each once";
      k->sounds.push_back(n.text);
    }
  }
  k->sound_bank = s->Str("bank");
  if (!k->sounds.empty() && !hodsnd::tag_ok(k->sound_bank.c_str())) return "\"sounds\": \"bank\" has to name its sound bank (letters, digits and _)";
  if (k->sounds.size() > static_cast<size_t>(hodsnd::kMaxSounds)) return "\"sounds\": a bank holds at most " + std::to_string(hodsnd::kMaxSounds) + " sounds";
  if (!SoundOf(*s, "hurt", *k, &k->hurt) || !SoundOf(*s, "death", *k, &k->death))
    return "\"sounds\": \"hurt\" and \"death\" have to be one of its names or the number of a sound of the game";
  return {};
}

std::string ReadShots(const json::Value& e, Kind* k) {
  const json::Value* list = e.Get("shots");
  if (!list || list->type == Type::Null) return {};
  if (!list->IsArray()) return "\"shots\" has to be a list";
  std::unordered_set<std::string> seen;
  for (const auto& v : list->items) {
    Shot s;
    if (!v.IsObject()) return "a shot has to be an object";
    s.name = v.Str("name");
    if (s.name.empty() || s.name.size() > 63 || s.name.find_first_of("@~") != std::string::npos) return "a shot's \"name\" has to be a text of 1 to 63 bytes without @ and ~";
    const std::string who = "shot " + s.name + ": ";
    if (!seen.insert(s.name).second) return "two shots are called " + s.name;
    s.anim = AnimIndex(*k, v.Str("anim"));
    if (s.anim < 0) return who + "\"anim\" has to be one of its animations";
    if (const json::Value* at = v.Get("at")) {
      int32_t x = 0, y = 0;
      if (!at->IsArray() || at->items.size() != 2 || !Whole(at->items[0], &x) || !Whole(at->items[1], &y))
        return who + "\"at\" has to be [ahead, down] in whole pixels";
      s.x = static_cast<float>(x), s.y = static_cast<float>(y);
    }
    if (!Number(v, "life", 0.01, 3600, &s.life)) return who + "\"life\" has to be a number of seconds";
    if (!Number(v, "gravity", -36000, 36000, &s.gravity)) return who + "\"gravity\" has to be a number: pixels a second, each second";
    if (!Number(v, "power", 0, 1000, &s.power)) return who + "\"power\" has to be a number: how many times its enemy's attack";
    if (!Number(v, "slower", 0, 36000, &s.slower)) return who + "\"slower\" has to be a number: pixels a second, each second";
    if (!Number(v, "keeps_ahead", 0, 1, &s.keeps_ahead)) return who + "\"keeps_ahead\" has to be a number from 0 to 1: the part of its speed ahead left after a second";
    if (!Number(v, "harmless", 0, 3600, &s.harmless)) return who + "\"harmless\" has to be a number of seconds";
    if (const json::Value* c = v.Get("chase"); c && c->type != Type::Null) {
      s.chases = true;
      if (!c->IsObject() || !Number(*c, "after", 0, 3600, &s.chase_after) || !Number(*c, "speed", 1, 600, &s.chase_speed) || !c->Get("speed") ||
          !Number(*c, "faster", 0, 36000, &s.chase_faster) || !Number(*c, "turn", 0, 36000, &s.chase_turn) || !Number(*c, "turn_for", 0, 3600, &s.chase_turn_for) ||
          !Number(*c, "aside", -180, 180, &s.chase_aside))
        return who + "\"chase\" has to be {\"after\": seconds, \"speed\": pixels a second (up to 600), \"faster\", \"turn\": degrees a second, \"turn_for\": seconds, \"aside\": degrees}";
      if (s.gravity) return who + "it can't have both \"gravity\" and \"chase\"";
    }
    if (!Ends(v, "walls", &s.ends_at_walls) || !Ends(v, "hit", &s.ends_at_hit)) return who + "\"walls\" and \"hit\" have to be \"end\" or \"pass\"";
    s.ends_when_struck = s.ends_at_hit;
    if (!Ends(v, "struck", &s.ends_when_struck)) return who + "\"struck\" has to be \"end\" or \"pass\"";
    if (!Flag(v, "ends_with_enemy", &s.ends_with_enemy)) return who + "\"ends_with_enemy\" has to be true or false";
    s.box = {-4, -4, 4, 4};
    if (const json::Value* b = v.Get("box"); b && b->type != Type::Null && !BoxOf(b, &s.box)) return who + "\"box\" has to be [left, top, right, bottom]";
    if (!SoundOf(v, "sound", *k, &s.sound)) return who + "\"sound\" has to be one of its sounds or the number of a sound of the game";
    if (!Elements(v, "element", &s.element)) return who + "\"element" + kElementsAre;
    k->shots.push_back(std::move(s));
  }
  return {};
}

std::string ReadLetsGo(const json::Value& e, Kind* k) {
  const json::Value* list = e.Get("lets_go");
  if (!list || list->type == Type::Null) return {};
  if (!list->IsArray()) return "\"lets_go\" has to be a list";
  std::unordered_set<std::string> seen;
  for (const auto& v : list->items) {
    LetsGo r;
    if (!v.IsObject()) return "an entry of \"lets_go\" has to be an object";
    if (!Name(r.name = v.Str("name"), false)) return "\"lets_go\": a \"name\" has to be small letters, digits and _, and start with a letter";
    const std::string who = "lets_go " + r.name + ": ";
    if (!seen.insert(r.name).second) return "\"lets_go\" has two called " + r.name;
    if (!ids::Parse(v.Str("enemy"), &r.enemy) || r.enemy.IsNil()) return who + "\"enemy\" is missing or not a UUID";
    if (const json::Value* at = v.Get("at")) {
      int32_t x = 0, y = 0;
      if (!at->IsArray() || at->items.size() != 2 || !Whole(at->items[0], &x) || !Whole(at->items[1], &y))
        return who + "\"at\" has to be [ahead, down] in whole pixels";
      r.x = static_cast<float>(x), r.y = static_cast<float>(y);
    }
    if (const json::Value* rec = v.Get("record"); rec && (!rec->IsString() || rec->text.empty() || rec->text.size() > 15)) return who + "\"record\" has to be the name of an enemy record";
    r.record = v.Str("record");
    const json::Value* most = v.Get("at_once");
    if (!most || most->type != Type::Number || std::floor(most->number) != most->number || !(most->number >= 1 && most->number <= 2147483647)) return who + "\"at_once\" has to be a whole number, 1 or more: how many live at a time";
    r.at_once = static_cast<int>(most->number);
    if (!Flag(v, "ends_with_parent", &r.ends_with_parent)) return who + "\"ends_with_parent\" has to be true or false";
    k->lets_go.push_back(std::move(r));
  }
  if (k->lets_go.size() > 0xFFFF) return "\"lets_go\" is too long";
  return {};
}

std::string ReadParts(const json::Value& e, Kind* k) {
  const json::Value* list = e.Get("parts");
  if (!list || list->type == Type::Null) return {};
  if (!list->IsArray()) return "\"parts\" has to be a list";
  std::unordered_set<std::string> seen;
  for (const auto& v : list->items) {
    Parts p;
    if (!v.IsObject()) return "an entry of \"parts\" has to be an object";
    if (!Name(p.name = v.Str("name"), false)) return "\"parts\": a \"name\" has to be small letters, digits and _, and start with a letter";
    const std::string who = "part " + p.name + ": ";
    if (!seen.insert(p.name).second) return "\"parts\" has two called " + p.name;
    const json::Value *count = v.Get("count"), *turned = v.Get("turned");
    if (!count || !Whole(*count, &p.count) || p.count < 1) return who + "\"count\" has to be a whole number, 1 or more";
    if (turned && (!Whole(*turned, &p.turned) || p.turned < 1)) return who + "\"turned\" has to be a whole number, 1 or more";
    p.anim = AnimIndex(*k, v.Str("anim"));
    if (p.anim < 0) return who + "\"anim\" has to be one of its animations";
    if (static_cast<size_t>(p.turned) > k->anims.size() - static_cast<size_t>(p.anim)) return who + "it has not so many animations for its turns";
    if (k->death_anim >= p.anim && k->death_anim < p.anim + p.turned) return who + "it can't be drawn with the enemy's \"death_anim\"";
    if (!v.Get("hp") || !Number(v, "hp", 0.001, 1e6, &p.hp)) return who + "\"hp\" has to be a number above 0, up to 1000000";
    if (!Flag(v, "hurts", &p.hurts) || !Flag(v, "hittable", &p.hittable)) return who + "\"hurts\" and \"hittable\" have to be true or false";
    k->part_count += static_cast<size_t>(p.count);
    k->parts.push_back(std::move(p));
  }
  return {};
}

// Empty: fine; else why the entry is refused.
std::string ReadOne(const json::Value& e, Kind* k) {
  if (!e.IsObject()) return "it is not an object";
  if (!ids::Parse(e.Str("uuid"), &k->uuid) || k->uuid.IsNil()) return "\"uuid\" is missing or not a UUID";
  k->id = e.Str("id");
  if (!Name(k->id, true)) return "\"id\" has to be a name of small letters, digits, _ and - that starts with a letter";
  k->name = e.Str("name", k->id);
  if (const json::Value* r = e.Get("record"); r && (!r->IsString() || r->text.empty() || r->text.size() > 63))
    return "\"record\" has to be the name of its enemy record";
  k->record = e.Str("record");
  k->sprite = e.Str("sprite");
  if (!SpritePath(k->sprite)) return "\"sprite\" has to look like data/enemy/<folder>/p_<name>.opd";
  const json::Value* anims = e.Get("anims");
  if (!anims || !anims->IsArray() || anims->items.empty()) return "\"anims\" has to list at least one animation";
  std::unordered_set<std::string> names;
  for (const auto& a : anims->items) {
    Anim an;
    if (!a.IsObject() || !Name(an.name = a.Str("name"), false))
      return "an animation's \"name\" has to be small letters, digits and _, and start with a letter";
    if (!Flag(a, "loop", &an.loop)) return "animation " + an.name + ": \"loop\" has to be true or false";
    if (!names.insert(an.name).second) return "two animations are called " + an.name;
    k->anims.push_back(std::move(an));
  }
  if (k->anims.size() > 0xFFFF) return "it has more animations than a sprite file can number";
  if (const json::Value* b = e.Get("box"); b && b->type != Type::Null) {
    if (!BoxOf(b, &k->box)) return "\"box\" has to be [left, top, right, bottom] in whole pixels from the feet";
    k->has_box = true;
  }
  if (!Flag(e, "gravity", &k->gravity)) return "\"gravity\" has to be true or false";
  if (k->gravity && !k->has_box) return "\"gravity\" needs a \"box\" to stand on the floor with";
  if (!Flag(e, "hangs", &k->hangs)) return "\"hangs\" has to be true or false";
  if (!Flag(e, "touch", &k->touch)) return "\"touch\" has to be true or false";
  if (const json::Value* f = e.Get("faces")) {
    if (!f->IsString() || (f->text != "left" && f->text != "right")) return "\"faces\" has to be \"left\" or \"right\"";
    k->faces_right = f->text == "right";
  }
  for (const auto& [key, bits] : {std::pair{"touch_element", &k->touch_element}, std::pair{"attack_element", &k->attack_element}})
    if (!Elements(e, key, bits)) return std::string("\"") + key + kElementsAre;
  if (!Flag(e, "attack_box", &k->attack_box)) return "\"attack_box\" has to be true or false";
  if (!Flag(e, "boss", &k->boss)) return "\"boss\" has to be true or false";
  if (const json::Value* o = e.Get("object"); o && o->IsObject()) k->object = true;
  else if (!Flag(e, "object", &k->object)) return "\"object\" has to be true, false or an object";
  if (k->object && k->boss) return "a thing (\"object\") can't be a boss";
  if (const json::Value* d = e.Get("death_anim"); d && d->type != Type::Null) {
    k->death_anim = d->IsString() ? AnimIndex(*k, d->text) : -1;
    if (k->death_anim < 0) return "\"death_anim\" has to be one of its animations";
    if (k->boss || !k->death_anim) return "\"death_anim\" is not for a boss, and not its first animation";
    k->anims[static_cast<size_t>(k->death_anim)].loop = false;   // (it has to end)
  }
  if (std::string why = ReadSounds(e, k); !why.empty()) return why;
  if (std::string why = ReadShots(e, k); !why.empty()) return why;
  if (std::string why = ReadLetsGo(e, k); !why.empty()) return why;
  if (std::string why = ReadParts(e, k); !why.empty()) return why;
  if (const json::Value* s = e.Get("script"); s && s->type != Type::Null) {
    if (!s->IsObject()) return "\"script\" has to be an object";
    k->has_script = true;
    k->script = *s;
  }
  return {};
}

constexpr const char* kKeys[] = {"uuid", "id", "name", "sprite", "anims", "box", "gravity", "hangs", "touch", "faces", "script", "record",
                                    "touch_element", "attack_element", "attack_box", "boss", "sounds", "shots", "object", "death_anim", "lets_go", "parts"};

}  // namespace

int AnimIndex(const Kind& kind, std::string_view name) {
  for (size_t i = 0; i < kind.anims.size(); ++i)
    if (kind.anims[i].name == name) return static_cast<int>(i);
  return -1;
}

std::vector<std::shared_ptr<const Kind>> Kinds() {
  std::shared_lock lock(K().mu);
  return K().all;
}

std::vector<std::shared_ptr<const Kind>> ReadKinds(uint32_t package, const std::string& folder, const std::string& text,
                                                   std::vector<std::string>* log) {
  std::vector<std::shared_ptr<const Kind>> out;
  const std::string where = folder + ": " + kFile + ": ";
  json::Value top;
  std::string error;
  if (!json::Parse(text, &top, &error)) {
    log->push_back(where + "not used: " + error);
    return out;
  }
  const json::Value* v = top.Get("v");
  if (!v || v->type != Type::Number || v->number != kFormat) {
    log->push_back(where + "not used: it is made for another version of OpenHoD");
    return out;
  }
  const json::Value* list = top.Get("enemies");
  if (!list || !list->IsArray()) {
    log->push_back(where + "not used: it has no \"enemies\" list");
    return out;
  }
  for (size_t i = 0; i < list->items.size(); ++i) {
    const json::Value& e = list->items[i];
    auto k = std::make_shared<Kind>();
    k->package = package;
    k->folder = folder;
    std::string why = ReadOne(e, k.get());
    const std::string who = k->id.empty() ? "enemy " + std::to_string(i + 1) : k->id;
    if (!why.empty()) {
      log->push_back(where + who + " is left out: " + why);
      continue;
    }
    for (const auto& f : e.fields) {
      bool known = false;
      for (const char* key : kKeys) known = known || f.first == key;
      if (!known) log->push_back(where + who + ": \"" + f.first + "\" is not known here and does nothing");
    }
    out.push_back(std::move(k));
  }
  return out;
}

void SetKinds(std::vector<std::shared_ptr<const Kind>> kinds, std::vector<std::string>* log) {
  std::vector<std::shared_ptr<const Kind>> keep;
  std::map<std::pair<uint32_t, ids::Uuid>, bool> seen;
  // the game keeps a picture file by its bare name: two enemies' files of one name may show as either
  std::unordered_map<std::string, std::shared_ptr<const Kind>> files;
  for (auto& k : kinds) {
    if (!seen.emplace(std::pair{k->package, k->uuid}, true).second) {
      log->push_back(k->folder + ": " + kFile + ": " + k->id + " is left out: its package has this enemy already");
      continue;
    }
    std::string file = k->sprite.substr(k->sprite.rfind('/') + 1);
    for (char& c : file) c = c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c;
    const auto [it, first] = files.emplace(file, k);
    if (!first && it->second->uuid != k->uuid)
      log->push_back(k->folder + ": " + kFile + ": " + k->id + " has a picture file of the same name as " + it->second->id + " of " + it->second->folder + " (" +
                     file + "): in one stage they may look alike");
    keep.push_back(std::move(k));
  }
  std::unique_lock lock(K().mu);
  K().all = std::move(keep);
  K().by_record.clear();
}

void SetRecords(const std::vector<ids::LoadedRecord>& records, const std::vector<ids::PackageDecl>& packages, std::vector<std::string>* log) {
  std::unique_lock lock(K().mu);
  auto& k = K();
  k.by_record.clear();
  if (k.all.empty() || records.empty()) return;
  // (all inside one package: the same enemy may be in several, and each has its own)
  std::map<std::pair<uint32_t, std::string>, ids::Uuid> declared;
  for (const auto& p : packages)
    for (const auto& e : p.enemies) declared.emplace(std::pair{p.number, e.key}, e.uuid);
  const auto kind_in = [&](uint32_t package, const std::string& record) -> std::shared_ptr<const Kind> {
    for (const auto& kind : k.all)
      if (kind->package == package && !kind->record.empty() && kind->record == record) return kind;
    const auto d = declared.find({package, record});
    if (d == declared.end()) return nullptr;
    for (const auto& kind : k.all)
      if (kind->package == package && kind->uuid == d->second) return kind;
    return nullptr;
  };
  std::unordered_set<const Kind*> met;
  for (const auto& r : records) {
    std::shared_ptr<const Kind> kind;
    uint32_t package = r.package;
    if (!ids::IsOfficial(ids::Kind::Enemy, r.index)) {
      if (package) {
        kind = kind_in(package, r.name);
      } else {   // (the loader didn't say: the one package that has such a kind, if it is only one)
        std::unordered_set<uint32_t> tried;
        for (const auto& one : k.all) {
          if (!tried.insert(one->package).second) continue;
          const auto found = kind_in(one->package, r.name);
          if (!found) continue;
          package = kind ? 0 : one->package;
          kind = kind ? nullptr : found;
          if (!kind) break;
        }
      }
    }
    if (kind) met.insert(kind.get());
    k.by_record[r.name].push_back({package, kind});
  }
  for (const auto& [name, same] : k.by_record) {
    const Kind* first = nullptr;
    for (const Named& n : same) {
      if (!n.kind) continue;
      if (!first) first = n.kind.get();
      else if (n.kind->uuid != first->uuid)
        log->push_back(n.kind->folder + ": " + kFile + ": " + n.kind->id + " has the record name " + name + " of another enemy, " + first->id + " of " +
                       first->folder + ": levels of both may show the same one");
    }
  }
  for (const auto& kind : k.all)
    if (!met.count(kind.get()))
      log->push_back(kind->folder + ": " + kFile + ": " + kind->id + " has no enemy record in its package, so it can't appear (" +
                     (kind->record.empty() ? "no record has its UUID" : "there is no record " + kind->record + ", and none has its UUID") + ")");
}

std::shared_ptr<const Kind> KindOf(const std::string& record_name, const std::function<bool(uint32_t package)>& is_it) {
  std::vector<Named> same;
  {
    std::shared_lock lock(K().mu);
    const auto it = K().by_record.find(record_name);
    if (it == K().by_record.end()) return nullptr;
    same = it->second;
  }
  if (same.size() == 1) return same[0].kind;
  for (const Named& n : same)
    if (n.package && is_it && is_it(n.package)) return n.kind;
  return nullptr;
}

std::string RecordOfPath(const std::string& path) {
  const size_t at = path.find_last_of("\\/:");
  std::string name = at == std::string::npos ? path : path.substr(at + 1);
  if (name.size() < 4) return {};
  std::string ext = name.substr(name.size() - 4);
  for (char& c : ext) c = c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c;
  if (ext != ".dll") return {};
  name.resize(name.size() - 4);
  return name;
}

}  // namespace hod::scriptenemy
