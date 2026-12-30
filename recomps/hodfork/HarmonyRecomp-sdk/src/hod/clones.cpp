// hodfork: the clone-class registry (clones.h).
#include "clones.h"

#include "ids/pkgname.h"

#include "enemyrec.h"

#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <string_view>
#include <unordered_set>

namespace hod::clones {

// The bases the tools offer (HoD Map Editor tools/hodlib/customenemies.py BASE_GAME and BASE_GAME_BOSSES), with each
// class's factory and vtable in title update 2 (tools/hodproxy/hodproxy.cpp kBaseClasses).
const BaseClass kBaseClasses[] = {
    {"evil", 0x822DCE98, 0x821E3408},   {"majo", 0x822E7DA0, 0x821E38A0},   {"fu_sg", 0x822E2498, 0x821E35A8},
    {"spec00", 0x822E6188, 0x821E37B0}, {"disk00", 0x822DAB78, 0x821E3338}, {"snip0", 0x822E3CD8, 0x821E36F0},
    {"fm68", 0x822DF310, 0x821E34F8},   {"ya_skl", 0x8236CD68, 0x821E54F8}, {"zombi", 0x8236E708, 0x821E55F0},
    {"axe_am", 0x822F2820, 0x821E3B00}, {"halfh", 0x82323670, 0x821E42E8},  {"nirus", 0x8233E130, 0x821E4A08},
    {"sf_bor", 0x82352698, 0x821E4F28}, {"minoHD", 0x82336E78, 0x821E4800}, {"matan0", 0x8232E730, 0x821E45C8},
    {"succ", 0x823559B0, 0x821E5090},   {"grasha", 0x82320448, 0x821E4238}, {"sf_une", 0x82354A40, 0x821E4FE0},
    {"imp", 0x8232A068, 0x821E4500},    {"pros", 0x82342E08, 0x821E4BE0},   {"maze", 0x82331300, 0x821E4698},
    {"cyupa", 0x822FD410, 0x821E3CA8},  {"sakyu", 0x823476A0, 0x821E4CF0},  {"YA_SK7", 0x822EA428, 0x821E3998},
    {"ent", 0x8230A690, 0x821E3ED8},    {"final", 0x8230E6E0, 0x821E3FB0},  {"dula00", 0x82301470, 0x821E3DC0},
    {"syoku", 0x8235A028, 0x821E5158},  {"frank", 0x82314D60, 0x821E40A8},  {"frdm", 0x8231C198, 0x821E4188},
    {"thdm", 0x8235ED38, 0x821E5238},   {"sedm", 0x8234D340, 0x821E4E30},   {"boosk", 0x822F7070, 0x821E3BD0},
    {"oferia", 0x823402A8, 0x821E4AE0}, {"wdrag", 0x82368228, 0x821E5418},  {"amala", 0x822ED1F8, 0x821E3A48},
    {"armc02", 0x822C7F90, 0x821E2D68}, {"eye", 0x822CBEB8, 0x821E2F20},    {"fu_he", 0x822CF958, 0x821E2FF8},
    {"harpy", 0x822D2AF0, 0x821E30E0},  {"buer", 0x822C9678, 0x821E2E70},   {"troop", 0x82363FE0, 0x821E5368},
    {"mimi00", 0x823358C0, 0x821E4748},
    // the base-game bosses: data only, with their boss settings ("poke" lines)
    {"fafni", 0x8228ECD8, 0x821E2658},  {"puppet", 0x822ACCC0, 0x821E29E0}, {"last", 0x8229DD60, 0x821E2748},
    {"brau", 0x82268C30, 0x821E1F38},   {"death", 0x822BA248, 0x821E2C68},
    // Astarte (DLC package 1's record, the base game's art) and Dracula's controller
    {"asyu", 0x8225FAB0, 0x821E1CD8},   {"x1dr00", 0x8225D2B0, 0x821E1AE8},
};
const int kNumBase = static_cast<int>(sizeof kBaseClasses / sizeof kBaseClasses[0]);

namespace {

// the base bosses (a boss byte of their own): "poke EC 00" makes a copy a mini-boss (bossbyte.h kAllow's exe bosses)
const char* const kBossClasses[] = {"fafni", "puppet", "last", "brau", "death", "asyu", "x1dr00"};

std::string Fmt(const char* fmt, ...) {
  char buf[512];
  va_list ap;
  va_start(ap, fmt);
  std::vsnprintf(buf, sizeof buf, fmt, ap);
  va_end(ap);
  return buf;
}

// a copy's name (CopyName) of a class the tools offer: the class index, or -1
int CloneNameClass(const std::string& name) {
  std::string cls;
  return CopyName(name, &cls, nullptr, nullptr) ? ClassIndex(cls.c_str()) : -1;
}

std::vector<std::string> Words(const std::string& line) {
  std::vector<std::string> w;
  size_t a = 0;
  while (a < line.size()) {
    size_t b = line.find(' ', a);
    if (b == std::string::npos) b = line.size();
    w.push_back(line.substr(a, b - a));  // (an empty word for two spaces: the line is refused)
    a = b + 1;
  }
  return w;
}

}  // namespace

int ClassIndex(const char* name) {
  for (int i = 0; i < kNumBase; ++i) {
    if (!std::strcmp(name, kBaseClasses[i].name)) return i;
  }
  return -1;
}

// (hodlib/customenemies.basegame_name)
bool CopyName(const std::string& name, std::string* cls, uint32_t* pkg, uint32_t* pos) {
  const size_t dot = name.rfind('.');
  if (name.size() > 16 || dot == std::string::npos || dot == 0 || dot > 6) return false;
  const std::string_view rest = std::string_view(name).substr(dot + 1);
  // below 100: two digits, then the place; from 100 on the two need a mark between them (package 101's first would read
  // as package 10's eleventh)
  const size_t x = rest.find('x');
  const std::string_view p = x == std::string_view::npos ? rest.substr(0, 2) : rest.substr(0, x);
  const std::string_view k = x == std::string_view::npos ? rest.substr(p.size()) : rest.substr(x + 1);
  if (p.empty() || k.empty() || (k.size() > 1 && k[0] == '0')) return false;  // (one name per place)
  uint64_t package = 0, place = 0;  // (at most 14 digits)
  for (const char c : p) {
    if (c < '0' || c > '9') return false;
    package = package * 10 + static_cast<uint64_t>(c - '0');
  }
  for (const char c : k) {
    if (c < '0' || c > '9') return false;
    place = place * 10 + static_cast<uint64_t>(c - '0');
  }
  if (x != std::string_view::npos && ids::NumberOfDigits(p) < 100) return false;
  if (package > UINT32_MAX || place > UINT32_MAX) return false;
  if (cls) *cls = name.substr(0, dot);
  if (pkg) *pkg = static_cast<uint32_t>(package);
  if (pos) *pos = static_cast<uint32_t>(place);
  return true;
}

bool IsBossClass(int cls) {
  if (cls < 0 || cls >= kNumBase) return false;
  for (const char* b : kBossClasses) {
    if (!std::strcmp(kBaseClasses[cls].name, b)) return true;
  }
  return false;
}

uint32_t Fnv1(const char* s) {
  uint32_t h = 0x811C9DC5u;
  for (; *s; s++) h = (h * 0x01000193u) ^ static_cast<uint8_t>(*s);
  return h;
}

bool Mem::Ld32(uint32_t a, uint32_t* v) {
  uint8_t b[4];
  if (!Read(a, b, 4)) return false;
  *v = (uint32_t(b[0]) << 24) | (uint32_t(b[1]) << 16) | (uint32_t(b[2]) << 8) | b[3];
  return true;
}

bool Mem::St32(uint32_t a, uint32_t v) {
  const uint8_t b[4] = {uint8_t(v >> 24), uint8_t(v >> 16), uint8_t(v >> 8), uint8_t(v)};
  return Write(a, b, 4);
}

bool Mem::Ld8(uint32_t a, uint8_t* v) { return Read(a, v, 1); }
bool Mem::St8(uint32_t a, uint8_t v) { return Write(a, &v, 1); }

int64_t TreeFind(Mem& m, uint32_t head, uint32_t h) {
  uint8_t isnil = 0;
  uint32_t node = 0;
  if (!head || !m.Ld8(head + 0x15, &isnil) || !isnil || !m.Ld32(head + 4, &node)) return -1;
  uint32_t best = head;
  for (int depth = 0;; depth++) {
    uint8_t nil = 0;
    uint32_t key = 0;
    if (depth > 64 || !node || !m.Ld8(node + 0x15, &nil)) return -1;
    if (nil) break;
    if (!m.Ld32(node + 0xC, &key)) return -1;
    if (key < h) {
      if (!m.Ld32(node + 8, &node)) return -1;
    } else {
      best = node;
      if (!m.Ld32(node + 0, &node)) return -1;
    }
  }
  uint32_t key = 0;
  if (best == head) return 0;
  if (!m.Ld32(best + 0xC, &key)) return -1;
  return key == h ? int64_t(best) : 0;
}

const Setting* Settings::Find(uint32_t hash) const {
  for (const auto& s : items) {
    if (s.hash == hash) return &s;
  }
  return nullptr;
}

const Setting* Settings::FindByUuid(
    const ids::Uuid& u, const std::function<bool(const std::string& name, ids::Uuid* out)>& record_uuid) const {
  if (u.IsNil()) return nullptr;
  for (const auto& s : items)
    if (s.has_uuid && s.uuid == u) return &s;
  if (!record_uuid) return nullptr;
  for (const auto& s : items) {
    ids::Uuid r;
    if (!s.has_uuid && record_uuid(s.name, &r) && r == u) return &s;
  }
  return nullptr;
}

void Settings::KeepOnly(const std::function<bool(const std::string& name)>& taken) {
  std::erase_if(items, [&](const Setting& s) {
    if (taken(s.name)) return false;
    if (s.boss >= 0 || s.fall_done)
      log.push_back(Fmt("clones: %s: its clone line was not taken (the bcx lines say why): its boss settings do not "
                        "apply", s.name.c_str()));
    return true;
  });
}

Settings ParseSettings(const std::string& text) {
  Settings out;
  std::unordered_map<std::string, size_t> at;              // name -> its index in out.items
  std::unordered_map<ids::Uuid, size_t, ids::UuidHash> by_uuid;
  bool engine = false;
  int lineno = 0;
  size_t pos = 0;
  auto find = [&](const std::string& name) -> Setting* {
    const auto it = at.find(name);
    return it == at.end() ? nullptr : &out.items[it->second];
  };
  while (pos < text.size()) {
    size_t e = text.find('\n', pos);
    if (e == std::string::npos) e = text.size();
    std::string line = text.substr(pos, e - pos);
    pos = e + 1;
    lineno++;
    while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
    if (line.empty() || line[0] == '#') continue;
    const auto w = Words(line);
    const std::string& kind = w[0];
    if (kind == "dlccopy") continue;  // (a copy of a DLC enemy: scriptenemy/dlccopy.h)
    if (kind == "runs") continue;  // (which module a DLC-style record runs: enemyruns.h)
    if (kind == "wallturn") continue;  // (an enlarged DLC enemy copy: wallturn.h)
    if (kind == "dlcopd") continue;  // (a recoloured DLC variant's sprite names: not a clone's, as bcx_read_settings)
    if (kind == "engine") {
      // (the AI engine's number: its programs run in F5; F4 reads only the boss settings, for any engine)
      engine = w.size() == 2 && !w[1].empty();
      if (!engine) out.log.push_back(Fmt("clones: line %d refused: not 'engine <n>'", lineno));
      continue;
    }
    if (!engine) {
      out.log.push_back(Fmt("clones: line %d refused: no engine line before it", lineno));
      continue;
    }
    if (kind == "clone") {  // clone <name> <mode 0|1|2> <sprites 0|1> <hex|->
      if (w.size() != 5 || w[1].empty() || (w[2] != "0" && w[2] != "1" && w[2] != "2") ||
          (w[3] != "0" && w[3] != "1") || w[4].empty()) {
        out.log.push_back(Fmt("clones: line %d refused: not 'clone <name> <mode> <sprites> <program>'", lineno));
        continue;
      }
      const int c = CloneNameClass(w[1]);
      if (c < 0) {
        out.log.push_back(Fmt("clones: line %d refused: %.20s is not a base clone's name", lineno, w[1].c_str()));
        continue;
      }
      if (find(w[1])) {
        out.log.push_back(Fmt("clones: line %d refused: %s: a second clone line", lineno, w[1].c_str()));
        continue;
      }
      Setting s;
      s.name = w[1];
      s.hash = Fnv1(s.name.c_str());
      s.cls = c;
      s.mode = w[2][0] - '0';
      s.sprites = w[3] == "1";
      // (a program with mode 0 is the tools' "keep the class's own AI": nothing of the engine's)
      at[s.name] = out.items.size();
      out.items.push_back(std::move(s));
      continue;
    }
    if (kind == "uuid") {  // uuid <name> <uuid>: after its clone line (the tools' clone-uuids feature)
      Setting* s = w.size() >= 2 ? find(w[1]) : nullptr;
      ids::Uuid u;
      if (!s) {
        out.log.push_back(Fmt("clones: line %d refused: %s: no clone line before its uuid line", lineno,
                              w.size() >= 2 ? w[1].c_str() : "?"));
      } else if (w.size() != 3 || !ids::Parse(w[2], &u) || u.IsNil()) {
        out.log.push_back(Fmt("clones: line %d refused: not 'uuid <name> <uuid>'", lineno));
      } else if (s->has_uuid) {
        out.log.push_back(Fmt("clones: line %d refused: %s: a second uuid line", lineno, s->name.c_str()));
      } else {
        const auto [other, fresh] = by_uuid.emplace(u, static_cast<size_t>(s - out.items.data()));
        if (!fresh) {
          out.log.push_back(Fmt("clones: line %d refused: %s: its UUID is %s's", lineno, s->name.c_str(),
                                out.items[other->second].name.c_str()));
        } else {
          s->has_uuid = true;
          s->uuid = u;
        }
      }
      continue;
    }
    if (kind == "gravity" || kind == "opd" || kind == "sound" || kind == "poke") {
      Setting* s = w.size() >= 2 ? find(w[1]) : nullptr;
      if (!s) {
        out.log.push_back(Fmt("clones: line %d refused: %s: no clone line before its %s line", lineno,
                              w.size() >= 2 ? w[1].c_str() : "?", kind.c_str()));
        continue;
      }
      if (kind == "gravity") {
        s->gravity = w.size() == 3;
      } else if (kind == "opd") {
        s->opd = w.size() == 3;
      } else if (kind == "sound") {
        s->sound = w.size() == 4;
      } else {  // poke <name> <hex offset> <hex byte>: only the proxy's three (bcx_read_poke)
        const bool boss_class = IsBossClass(s->cls), fafni = !std::strcmp(kBaseClasses[s->cls].name, "fafni");
        if (w.size() != 4 || w[3].size() != 2) {
          out.log.push_back(Fmt("clones: line %d refused: not 'poke <name> <offset> <byte>'", lineno));
        } else if (w[2] == "EC" && ((w[3] == "00" && boss_class) || (w[3] == "01" && !boss_class))) {
          if (s->boss >= 0) {
            out.log.push_back(Fmt("clones: line %d refused: %s: a second boss poke", lineno, s->name.c_str()));
          } else {
            s->boss = w[3][1] - '0';
          }
        } else if (w[2] == "F3C1" && w[3] == "01" && fafni) {
          if (s->fall_done) {
            out.log.push_back(Fmt("clones: line %d refused: %s: a second fall poke", lineno, s->name.c_str()));
          } else {
            s->fall_done = true;
          }
        } else {
          out.log.push_back(Fmt("clones: line %d refused: %s: poke %s %s is not allowed on %s", lineno,
                                s->name.c_str(), w[2].c_str(), w[3].c_str(), kBaseClasses[s->cls].name));
        }
      }
      continue;
    }
    out.log.push_back(Fmt("clones: line %d refused: unknown", lineno));
  }
  // (its own AI, sprites, gravity, opd and sounds: the proxy's reader in the behaviour host decides and runs them,
  // bh_clonesai.h; clones_game.cpp keeps only the clone lines it took)
  return out;
}

void Registry::SetSettings(Settings s) {
  std::lock_guard<std::mutex> lock(mu_);
  settings_ = std::move(s);
  settings_.log.clear();
  setting_of_.clear();
  for (size_t i = 0; i < settings_.items.size(); ++i) setting_of_[settings_.items[i].hash] = static_cast<int>(i);
}

bool Registry::Off() const {
  std::lock_guard<std::mutex> lock(mu_);
  return off_;
}

uint32_t Registry::Added() const {
  std::lock_guard<std::mutex> lock(mu_);
  return added_;
}

size_t Registry::CopyCount() const {
  std::lock_guard<std::mutex> lock(mu_);
  return copies_.size();
}

void Registry::OffLocked(const char* why, std::vector<std::string>* log) {
  off_ = true;
  copies_.clear();
  if (log) log->push_back(Fmt("clones: off (%s): enemies made from base-game enemies will not appear", why));
}

void Registry::LogOnce(const std::string& name, int what, std::string line, std::vector<std::string>* log) {
  auto it = logged_.find(name);
  if (it != logged_.end() && it->second == what) return;
  logged_[name] = what;  // (one entry per installed copy)
  if (log) log->push_back(std::move(line));
}

void Registry::Sync(Mem& m, const InsertFn& insert, std::vector<std::string>* log) {
  std::lock_guard<std::mutex> lock(mu_);
  copies_.clear();  // (objects belong to one stage)
  if (off_) return;
  uint32_t mgr = 0, head = 0, size = 0;
  if (!m.Ld32(kMgrGlobal, &mgr) || !mgr) return;  // (no enemy manager yet: next stage)
  if (!m.Ld32(mgr + 0x24, &head) || !m.Ld32(mgr + 0x28, &size)) return OffLocked("the enemy manager can't be read", log);
  if (!ready_) {
    // (title update 2's class table and map: a check that the guest data is the one this build was made from)
    uint32_t zn = 0, zf = 0;
    char z[6] = {};
    if (!m.Ld32(kClassTable + 8 * 9, &zn) || !m.Ld32(kClassTable + 8 * 9 + 4, &zf) || zf != 0x8236E708 ||
        !m.Read(zn, z, 6) || std::memcmp(z, "zombi", 6))
      return OffLocked("the class table is not title update 2's", log);
    if (size != kClassCount) return OffLocked("the class map does not hold the 56 classes", log);
    if (TreeFind(m, head, Fnv1("zombi")) <= 0) return OffLocked("the class map does not look like one", log);
    ready_ = true;
    if (log) log->push_back(Fmt("clones: ready (class map of %u classes)", size));
  } else if (size != kClassCount + added_) {
    return OffLocked("the class map changed size without us", log);
  }
  // the records past the base game's (+0x2C map: key = record index, value = record; head at mgr +0x30)
  uint32_t rhead = 0, root = 0;
  uint8_t rnil = 0;
  if (!m.Ld32(mgr + 0x30, &rhead) || !rhead || !m.Ld8(rhead + 0x15, &rnil) || !rnil || !m.Ld32(rhead + 4, &root))
    return OffLocked("the record map does not look like one", log);
  std::vector<uint32_t> stack{root};
  std::unordered_set<uint32_t> seen;  // (a node met twice: not a tree. Any number of records)
  while (!stack.empty()) {
    const uint32_t node = stack.back();
    stack.pop_back();
    uint8_t nil = 0;
    if (!node || !m.Ld8(node + 0x15, &nil)) return OffLocked("the record map can't be walked", log);
    if (nil) continue;
    if (!seen.insert(node).second) return OffLocked("the record map can't be walked", log);
    if (stack.size() > 128) return OffLocked("the record map is too deep", log);
    uint32_t left = 0, right = 0, index = 0, rec = 0;
    if (!m.Ld32(node, &left) || !m.Ld32(node + 8, &right) || !m.Ld32(node + 0xC, &index) || !m.Ld32(node + 0x10, &rec))
      return OffLocked("the record map can't be walked", log);
    stack.push_back(left);
    stack.push_back(right);
    char nm[17] = {};
    if (index < kFirstDlcIndex || !rec || !m.Read(rec + 0x50, nm, 16)) continue;
    const std::string name(nm);
    uint32_t pkg = 0, slot = 0;
    std::string cls;
    if (!CopyName(name, &cls, &pkg, &slot)) continue;  // (not this shape: a DLC enemy's own record)
    const int c = ClassIndex(cls.c_str());
    if (c < 0) {
      LogOnce(name, 1, Fmt("clones: %s -> %s skipped: not a base the tools offer", name.c_str(), cls.c_str()), log);
      continue;
    }
    // (its package's place: the record loader's owner of the index (enemyrec.h), else the stock stride)
    enemyrec::Owner own;
    const bool placed = enemyrec::OwnerOf(index, &own) ? own.package == pkg && own.pos == slot
                                                       : index == kFirstDlcIndex + (pkg - 1) * 10 + slot;
    if (!pkg || !placed) {
      LogOnce(name, 2,
              Fmt("clones: %s -> %s skipped: its record is not at its own package's place (index %u)", name.c_str(),
                  cls.c_str(), index),
              log);
      continue;
    }
    const BaseClass& k = kBaseClasses[c];
    const uint32_t h = Fnv1(name.c_str());
    const int64_t have = TreeFind(m, head, h);
    if (have < 0) return OffLocked("the class map can't be read", log);
    if (have > 0) {
      uint32_t v = 0;
      m.Ld32(static_cast<uint32_t>(have) + 0x10, &v);
      if (v == k.factory) {
        clone_class_[h] = c;
        LogOnce(name, 4, Fmt("clones: %s -> %s (%08X) present", name.c_str(), cls.c_str(), v), log);
      } else {
        LogOnce(name, 5, Fmt("clones: %s -> %s skipped: its hash is another class's", name.c_str(), cls.c_str()), log);
      }
      continue;
    }
    bool inserted = false;
    if (!insert(mgr + 0x20, h, k.factory, &inserted)) {
      LogOnce(name, 6, Fmt("clones: %s -> %s skipped: the game's insert could not be called", name.c_str(), cls.c_str()),
              log);
      continue;
    }
    if (inserted) added_++;
    const int64_t now = TreeFind(m, head, h);
    uint32_t v = 0, size_now = 0;
    if (!inserted || now <= 0 || !m.Ld32(static_cast<uint32_t>(now) + 0x10, &v) || v != k.factory ||
        !m.Ld32(mgr + 0x28, &size_now) || size_now != kClassCount + added_) {
      LogOnce(name, 7, Fmt("clones: %s -> %s skipped: the map did not take it as expected", name.c_str(), cls.c_str()),
              log);
      return OffLocked("the class map did not change as expected", log);
    }
    clone_class_[h] = c;
    const Setting* s = settings_.Find(h);
    LogOnce(name, 8,
            Fmt("clones: %s -> %s (%08X) added%s", name.c_str(), cls.c_str(), k.factory,
                s && (s->boss >= 0 || s->fall_done) ? " (with its boss settings)" : ""),
            log);
  }
}

void Registry::OnFactory(Mem& m, uint32_t obj, uint32_t hash, uint32_t spawn_mgr, std::vector<std::string>* log) {
  std::lock_guard<std::mutex> lock(mu_);
  if (off_ || !obj) return;
  copies_.erase(obj);  // (a new object at an address an old one had)
  const auto it = clone_class_.find(hash);
  if (it == clone_class_.end()) return;
  const int c = it->second;
  const BaseClass& k = kBaseClasses[c];
  uint32_t vt = 0, handle = 0;
  if (!m.Ld32(obj, &vt) || vt != k.vtable) {  // (the factory made something else: leave it)
    if (log) log->push_back(Fmt("clones: %s object %08X: not the class's own object (vtable %08X): left alone", k.name, obj, vt));
    return;
  }
  m.Ld32(obj + kHandle, &handle);
  const auto set = setting_of_.find(hash);
  const int si = set != setting_of_.end() && settings_.items[set->second].cls == c ? set->second : -1;
  copies_[obj] = {handle, c, si};
  // Dracula's controller: the spawn gives the placed "x1dr00" a block of three net ids for its forms (+0xF3A4 = the
  // manager's counter +0x288, counter += 3) by its name; a copy's name is not "x1dr00", so the same writes are made
  // here, before the spawn's own (then the spawn gives the controller the next id) [tools/hodproxy bcx_factory]
  if (!std::strcmp(k.name, "x1dr00")) {
    uint32_t mgr = 0, ids = 1, n = 0;
    if (m.Ld32(kMgrGlobal, &mgr) && mgr && mgr == spawn_mgr && m.Ld32(obj + kDraNetIds, &ids) && ids == 0 &&
        m.Ld32(mgr + kMgrNetCounter, &n) && m.St32(obj + kDraNetIds, n) && m.St32(mgr + kMgrNetCounter, n + 3)) {
      if (log) log->push_back(Fmt("clones: x1dr00 copy object %08X: forms' net ids %u..%u", obj, n, n + 2));
    } else if (log) {
      log->push_back(Fmt("clones: x1dr00 copy object %08X: not made by the spawn this build knows: its forms' net ids "
                         "are left as they are",
                         obj));
    }
  }
  if (si >= 0) {
    const Setting& s = settings_.items[si];
    // (before the spawn reads +0xEC, 0x8224C87C; Gergoth's +0xF3C1 after his constructor stored 0)
    if (s.boss >= 0) m.St8(obj + kBossByte, static_cast<uint8_t>(s.boss));
    if (s.fall_done) m.St8(obj + kFallDone, 1);
    uint8_t b = 0, f = 0;
    m.Ld8(obj + kBossByte, &b);
    m.Ld8(obj + kFallDone, &f);
    if (log && (s.boss >= 0 || s.fall_done))
      log->push_back(Fmt("clones: %s object %08X: boss byte %u%s", s.name.c_str(), obj, b,
                         s.fall_done ? (f ? ", fall done" : ", fall done NOT set") : ""));
  }
}

void Registry::OnStageUpdate(Mem& m, std::vector<std::string>* log) {
  std::lock_guard<std::mutex> lock(mu_);
  if (off_) return;
  for (auto it = copies_.begin(); it != copies_.end();) {
    const uint32_t obj = it->first;
    const Copy& cp = it->second;
    uint32_t vt = 0, handle = 0;
    if (!m.Ld32(obj, &vt) || vt != kBaseClasses[cp.cls].vtable || !m.Ld32(obj + kHandle, &handle) ||
        handle != cp.handle) {
      it = copies_.erase(it);  // (gone: freed, or the heap gave the address to another object)
      continue;
    }
    if (cp.setting >= 0) {
      const Setting& s = settings_.items[cp.setting];
      uint8_t dying = 0, defeated = 0, fall = 0;
      // made a boss: its defeat, as the exe bosses' own code does: +467 once it is dying (+466)
      if (s.boss == 1 && m.Ld8(obj + kDying, &dying) && dying && m.Ld8(obj + kDefeated, &defeated) && !defeated) {
        m.St8(obj + kDefeated, 1);
        if (log) log->push_back(Fmt("clones: %s object %08X defeated (+467 set)", s.name.c_str(), obj));
      }
      // Gergoth that keeps the floor: "fall done" kept set (a second guard, should another path clear it)
      if (s.fall_done && m.Ld8(obj + kFallDone, &fall) && !fall) m.St8(obj + kFallDone, 1);
    }
    ++it;
  }
}

void Registry::StageEnd() {
  std::lock_guard<std::mutex> lock(mu_);
  copies_.clear();
}

void Registry::NewLaunch() {
  std::lock_guard<std::mutex> lock(mu_);
  off_ = ready_ = false;
  added_ = 0;
  clone_class_.clear();
  copies_.clear();
  logged_.clear();
}

int Registry::ClassOfCopy(Mem& m, uint32_t obj) {
  std::lock_guard<std::mutex> lock(mu_);
  const auto it = copies_.find(obj);
  if (it == copies_.end()) return -1;
  uint32_t handle = 0;
  if (!m.Ld32(obj + kHandle, &handle) || handle != it->second.handle) return -1;
  return it->second.cls;
}

}  // namespace hod::clones
