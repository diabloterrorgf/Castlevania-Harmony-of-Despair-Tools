// OpenHoD game API: the model's reads, the boot check and the list helpers (model.h). Game-free: guest memory comes
// through model.h's Mem, so the offline test (src/hod/tests/test_api_model.cpp) runs it on a fake guest image.
#include "model.h"

#include <cmath>
#include <cstdio>
#include <cstring>

#include "../../chars/current.h"
#include "../../chars/rowblocks.h"

#include <rex/types.h>   // (rex::BE: the SDK's big-endian value type, as the guest stores numbers)

namespace hod::api::model {

namespace {

template <class T>
std::optional<T> Load(const Model* m, uint32_t addr) {
  if (!m || !m->mem() || !addr) return std::nullopt;
  rex::BE<T> raw;
  static_assert(sizeof raw == sizeof(T));
  if (!m->mem()->Read(addr, &raw, sizeof raw)) return std::nullopt;
  return raw.Get();
}

template <class T>
bool Store(const Model* m, uint32_t addr, T v) {
  if (!m || !m->mem() || !addr) return false;
  const rex::BE<T> raw(v);
  return m->mem()->Write(addr, &raw, sizeof raw);
}

bool Readable(const Mem& mem, uint32_t addr, uint32_t n) {
  if (!addr || !n || uint64_t(addr) + n > 0x100000000ull) return false;
  uint8_t b;
  // (first and last byte, and every page between: the static objects span a few pages)
  for (uint64_t a = addr; a < uint64_t(addr) + n; a = (a | 0xFFF) + 1)
    if (!mem.Read(static_cast<uint32_t>(a), &b, 1)) return false;
  return mem.Read(addr + n - 1, &b, 1);
}

bool Usable(const Model* m, Field f) { return m && m->On(f); }

}  // namespace

std::optional<uint32_t> ReadU(const Model* m, Field f, uint32_t addr) {
  if (!Usable(m, f)) return std::nullopt;
  const FieldInfo& i = Info(f);
  std::optional<uint32_t> v;
  switch (i.type) {
    case Type::kU8:
      v = Load<uint8_t>(m, addr);
      break;
    case Type::kU16:
      v = Load<uint16_t>(m, addr);
      break;
    case Type::kU32:
    case Type::kPtr:
      v = Load<uint32_t>(m, addr);
      break;
    default:
      return std::nullopt;   // (another reader's type)
  }
  if (!v || double(*v) < i.lo || double(*v) > i.hi) return std::nullopt;
  return v;
}

std::optional<uint32_t> ReadWide(const Model* m, Field f, uint32_t addr, uint32_t gd) {
  const auto b = ReadU(m, f, addr);
  if (!b) return std::nullopt;
  const uint8_t byte = static_cast<uint8_t>(*b);
  return gd ? chars::CurrentIdOfByte(gd, byte) : chars::WideOfByte(addr, byte);
}

uint32_t CharRow(uint32_t save, uint32_t at, uint32_t stride, uint32_t character, int row) {
  if (!save || !character) return 0;
  if (character <= 16) return save + at + (character - 1) * stride;
  const uint32_t block = chars::RowBlock(character);
  return block ? block + chars::kRowFieldAt[row].block_off : 0;
}

std::optional<int32_t> ReadS(const Model* m, Field f, uint32_t addr) {
  if (!Usable(m, f) || Info(f).type != Type::kS32) return std::nullopt;
  const auto v = Load<int32_t>(m, addr);
  if (!v || double(*v) < Info(f).lo || double(*v) > Info(f).hi) return std::nullopt;
  return v;
}

std::optional<float> ReadF(const Model* m, Field f, uint32_t addr) {
  if (!Usable(m, f) || Info(f).type != Type::kF32) return std::nullopt;
  const auto v = Load<float>(m, addr);
  if (!v || !std::isfinite(*v) || *v < Info(f).lo || *v > Info(f).hi) return std::nullopt;
  return v;
}

std::optional<std::string> ReadStr(const Model* m, Field f, uint32_t addr) {
  if (!Usable(m, f) || Info(f).type != Type::kStr || !m->mem() || !addr) return std::nullopt;
  std::string s;
  for (uint32_t k = 0; k < Info(f).size; k++) {
    char c;
    if (!m->mem()->Read(addr + k, &c, 1)) return std::nullopt;
    if (!c) return s;
    s += c;
  }
  return s;   // (no terminator within the row's length: cut there)
}

bool WriteU(const Model* m, Field f, uint32_t addr, uint32_t v) {
  if (!Usable(m, f) || !Info(f).writable || double(v) < Info(f).wlo || double(v) > Info(f).whi) return false;
  switch (Info(f).type) {
    case Type::kU8:
      return Store<uint8_t>(m, addr, static_cast<uint8_t>(v));
    case Type::kU16:
      return Store<uint16_t>(m, addr, static_cast<uint16_t>(v));
    case Type::kU32:
      return Store<uint32_t>(m, addr, v);
    default:
      return false;
  }
}

bool WriteS(const Model* m, Field f, uint32_t addr, int32_t v) {
  if (!Usable(m, f) || !Info(f).writable || Info(f).type != Type::kS32 || double(v) < Info(f).wlo ||
      double(v) > Info(f).whi)
    return false;
  return Store<int32_t>(m, addr, v);
}

bool WriteF(const Model* m, Field f, uint32_t addr, float v) {
  if (!Usable(m, f) || !Info(f).writable || Info(f).type != Type::kF32 || !std::isfinite(v) || v < Info(f).wlo ||
      v > Info(f).whi)
    return false;
  return Store<float>(m, addr, v);
}

uint32_t GlobalObject(const Model& m, Global g) {
  if (!m.On(g)) return 0;
  const GlobalInfo& i = Info(g);
  if (!i.slot) return i.addr;
  const auto p = Load<uint32_t>(&m, i.addr);
  return p && IsGuestPtr(*p) ? *p : 0;
}

void Model::Reset() {
  checked_ = false;
  for (bool& b : field_on_) b = true;
  for (bool& b : global_on_) b = true;
}

int Model::FieldsOn() const {
  int n = 0;
  for (bool b : field_on_) n += b;
  return n;
}

std::vector<std::string> Model::Check(const Env& env) {
  Reset();
  std::vector<std::string> log;
  auto exists = [&](uint32_t fn) { return !fn || (env.function_exists && env.function_exists(fn)); };
  char buf[256];
  // globals (a global's dependency comes before it in the table: gen_model.py checks that)
  for (int g = 0; g < kGlobalCount; g++) {
    const GlobalInfo& i = kGlobals[g];
    const char* why = nullptr;
    uint32_t value = 0;
    if (!mem_ || !Readable(*mem_, i.addr, i.span)) {
      why = "its address is not readable guest memory";
    } else if (!exists(i.check_fn)) {
      why = "its source function is not in this build";
    } else if (i.depends >= 0 && !global_on_[i.depends]) {
      why = "the global it depends on is off";
    } else if (i.slot) {
      const auto v = Load<uint32_t>(this, i.addr);
      value = v ? *v : 0xFFFFFFFFu;
      if (!v || (value && !IsGuestPtr(value))) why = "its slot holds a value that is not a guest pointer";
    }
    if (why) {
      global_on_[g] = false;
      if (i.slot && value && !IsGuestPtr(value))
        snprintf(buf, sizeof buf, "api model: %s (0x%08X) off: %s (0x%08X)", i.name, i.addr, why, value);
      else if (i.check_fn && !exists(i.check_fn))
        snprintf(buf, sizeof buf, "api model: %s (0x%08X) off: %s (sub_%08X)", i.name, i.addr, why, i.check_fn);
      else
        snprintf(buf, sizeof buf, "api model: %s (0x%08X) off: %s", i.name, i.addr, why);
      log.emplace_back(buf);
    }
  }
  // fields, in table order; a field's reach and via fields may come later, so resolve by repeated passes
  enum : uint8_t { kUnknown, kOn, kOff };
  uint8_t state[kFieldCount] = {};
  bool own_fail[kFieldCount] = {};
  bool wrong_build[kFieldCount] = {};
  int wrong = 0;
  for (int f = 0; f < kFieldCount; f++) {
    own_fail[f] = !kFields[f].guess && !exists(kFields[f].check_fn);
    if (!env.build.empty()) {   // (builds: names separated by one space)
      const std::string list = std::string(" ") + kFields[f].builds + " ";
      wrong_build[f] = list.find(" " + env.build + " ") == std::string::npos;
      wrong += wrong_build[f];
      own_fail[f] = own_fail[f] || wrong_build[f];
    }
  }
  if (wrong) {
    snprintf(buf, sizeof buf, "api model: %d fields off: their facts are not known to hold for this build (%s)", wrong,
             env.build.c_str());
    log.emplace_back(buf);
  }
  for (bool progress = true; progress;) {
    progress = false;
    for (int f = 0; f < kFieldCount; f++) {
      if (state[f] != kUnknown) continue;
      const FieldInfo& i = kFields[f];
      const uint8_t parent = i.parent < 0 ? kOn : state[i.parent];
      const uint8_t via = i.via < 0 ? kOn : state[i.via];
      if (parent == kUnknown || via == kUnknown) continue;
      // (no root and no parent: a noted: object, whose address the fork's own code records; it still needs memory)
      const bool root_ok = i.root < 0 ? (i.parent >= 0 || mem_ != nullptr) : global_on_[i.root];
      state[f] = (!own_fail[f] && root_ok && parent == kOn && via == kOn) ? kOn : kOff;
      progress = true;
    }
  }
  std::string own_off, chained_off;
  for (int f = 0; f < kFieldCount; f++) {
    const FieldInfo& i = kFields[f];
    field_on_[f] = state[f] == kOn;
    if (field_on_[f]) continue;
    std::string name = std::string(i.object) + "." + i.name;
    if (wrong_build[f]) {
      continue;   // (counted above)
    } else if (own_fail[f]) {
      snprintf(buf, sizeof buf, "api model: %s off: its source function sub_%08X is not in this build", name.c_str(),
               i.check_fn);
      log.emplace_back(buf);
    } else {
      chained_off += (chained_off.empty() ? "" : " ") + name;
    }
  }
  if (!chained_off.empty()) log.push_back("api model: off with what they are reached through: " + chained_off);
  checked_ = true;
  const int on = FieldsOn();
  if (on == kFieldCount && log.empty()) {
    snprintf(buf, sizeof buf, "api model ok (%d fields)", kFieldCount);
  } else {
    snprintf(buf, sizeof buf, "api model: %d of %d fields on (the rest are unavailable; the game is not changed)", on,
             kFieldCount);
  }
  log.emplace_back(buf);
  return log;
}

uint32_t Model::EntityOf(uint32_t handle) const {
  if (!handle) return 0;
  const EntityManagerView em = EntityManagerOf(*this);
  const auto table = em.table_begin(), end = em.table_end();
  if (!table || !end || *end < *table) return 0;
  const uint32_t size = *end - *table, off = (handle & 0xFFFFu) << 4;
  if (size < 16 || size > 65536u * 16 || size % 16 || off > size - 16) return 0;
  const auto h = Load<uint32_t>(this, *table + off), obj = Load<uint32_t>(this, *table + off + 4);
  return h && obj && *h == handle && IsGuestPtr(*obj) ? *obj : 0;
}

PlayerView Model::Player(uint32_t seat) const {
  const auto h = PlayerListOf(*this).handle(seat);
  const uint32_t obj = h ? EntityOf(*h) : 0;
  const auto kind = obj ? ReadU(this, Field::entity_kind, obj + Info(Field::entity_kind).at) : std::nullopt;
  return kind && (*kind & 0x2u) ? PlayerView(*this, obj) : PlayerView();
}

std::vector<PlayerView> Model::Players() const {
  std::vector<PlayerView> out;
  for (uint32_t seat = 0; seat <= Info(Field::player_list_handle).index[0].last; seat++)
    if (const PlayerView p = Player(seat)) out.push_back(p);
  return out;
}

EnemyView Model::Enemy(uint32_t handle) const {
  const uint32_t obj = EntityOf(handle);
  const auto kind = obj ? ReadU(this, Field::entity_kind, obj + Info(Field::entity_kind).at) : std::nullopt;
  return kind && (*kind & 0x4u) ? EnemyView(*this, obj) : EnemyView();
}

std::vector<CollRecordView> Model::Records(const CollListView& list, int side, uint32_t max) const {
  std::vector<CollRecordView> out;
  std::optional<uint32_t> b, e;
  switch (side) {
    case 0:
      b = list.attack_begin(), e = list.attack_end();
      break;
    case 1:
      b = list.probe_begin(), e = list.probe_end();
      break;
    case 2:
      b = list.body_begin(), e = list.body_end();
      break;
    default:
      return out;
  }
  if (!b || !e || *e < *b || (*e - *b) % 4 || (*e - *b) / 4 > max) return out;
  for (uint32_t a = *b; a < *e; a += 4) {
    const auto r = Load<uint32_t>(this, a);
    if (!r) break;   // (past readable memory: no vector of the game's)
    if (IsGuestPtr(*r)) out.emplace_back(*this, *r);
  }
  return out;
}

std::vector<CollObjectView> Model::Objects(const CollListView& list, uint32_t max) const {
  std::vector<CollObjectView> out;
  const auto b = list.objects_begin(), e = list.objects_end();
  if (!b || !e || *e < *b || (*e - *b) % 4 || (*e - *b) / 4 > max) return out;
  for (uint32_t a = *b; a < *e; a += 4) {
    const auto o = Load<uint32_t>(this, a);
    if (!o) break;
    if (IsGuestPtr(*o)) out.emplace_back(*this, *o);
  }
  return out;
}

std::optional<Model::CellGrid> Model::Grid() const {
  const StageWorldView w = StageWorldOf(*this);
  const MapHeaderView h = w.map_view();
  const auto width = h.width(), height = h.height();
  const auto cells = w.cells();
  if (!width || !height || !cells) return std::nullopt;
  const auto ov = w.overlay();
  return CellGrid{*width, *height, *cells, ov && IsGuestPtr(*ov) ? *ov : 0};
}

std::optional<uint16_t> Model::Cell(uint32_t x, uint32_t y) const {
  const auto g = Grid();
  return g ? Cell(*g, x, y) : std::nullopt;
}

std::optional<uint16_t> Model::Cell(const CellGrid& g, uint32_t x, uint32_t y) const {
  if (x >= g.width || y >= g.height) return std::nullopt;
  const uint32_t i = y * g.width + x;
  const auto c = Load<uint16_t>(this, g.cells + 2 * i);
  if (!c) return std::nullopt;
  uint16_t v = *c;
  if (g.overlay) {
    const auto o = Load<uint8_t>(this, g.overlay + i);
    if (o && *o) v = static_cast<uint16_t>((v & 0xFF00u) | *o);
  }
  return v;
}

std::optional<float> Model::HpMax(const PlayerStatsView& s) const {
  const auto base = s.hp_max_base(), bonus = s.hp_max_bonus();
  if (!base || !bonus) return std::nullopt;
  return *base + *bonus;
}

}  // namespace hod::api::model
