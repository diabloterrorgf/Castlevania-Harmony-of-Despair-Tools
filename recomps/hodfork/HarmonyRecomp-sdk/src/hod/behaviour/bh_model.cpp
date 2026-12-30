// OpenHoD: the behaviour engine's game facts through the game API model (T-recomp-fork-api-behaviour; HoD Map Editor
// docs/research/OPENHOD_GAME_API.md §3.1).
//
// The engine (behaviour/proxy/hodproxy, the HoD proxy's own code) reads every fact it shares with the model by name:
// gc::global / get / getf / setf / set / addr_of / entity_of over gcfacts.h's rows. Built with HOD_FORK_HOST those call
// the functions below, which answer through hod::api::model (fields.toml): the model's names, types, ranges, writable
// limits and its boot check (a fact that failed turns off only its names: here they read 0 and are not written, as an
// unreadable address does on the proxy). No offset of gcfacts.h is used here; the static_asserts below only prove the
// proxy's table names the same facts as fields.toml, so the two routes cannot drift apart.
//
// Speed: the engine reads hundreds of fields a frame on the game's threads, so it reads through model::LiveFast() (the
// live model's on/off names over model_game.h's FastGuestMem: one fault-guarded copy at the guest base, no heap
// question per read), not Live(). The reads with the hook's guest base at hand (get, getf, entity_of) don't go through the
// model's Mem at all: the same names, limits and refused addresses, without a virtual call and a question for the
// calling thread's base for each word (Fast*, below; test_bh_model.cpp compares the two routes).
#include "bh_model.h"

#include <atomic>
#include <bit>
#include <cmath>

#include "../api/model/model.h"
#include "../api/model/model_game.h"
#include "../chars/rowblocks.h"
#include "../items/items_inv.h"
#include "proxy/hodproxy/gcfacts.h"

namespace model = hod::api::model;

namespace {

// ---- gcfacts.h's rows are fields.toml's (name, kind, address / type, offset)
constexpr bool SameType(gc::FactType a, model::Type b) {
  switch (a) {
    case gc::FactType::U8: return b == model::Type::kU8;
    case gc::FactType::U16: return b == model::Type::kU16;
    case gc::FactType::U32: return b == model::Type::kU32;
    case gc::FactType::S32: return b == model::Type::kS32;
    case gc::FactType::F32: return b == model::Type::kF32;
    case gc::FactType::PTR: return b == model::Type::kPtr;
  }
  return false;
}
#define GC_X(n, k, a)                                                                                          \
  static_assert(model::kGlobals[static_cast<int>(model::Global::n)].addr == (a), "gcfacts.h " #n ": address"); \
  static_assert(model::kGlobals[static_cast<int>(model::Global::n)].slot == (#k[0] == 'S'), "gcfacts.h " #n ": kind");
GC_GLOBALS(GC_X)
#undef GC_X
#define GC_X(n, t, o)                                                                                          \
  static_assert(model::kFields[static_cast<int>(model::Field::n)].at == (o), "gcfacts.h " #n ": offset");      \
  static_assert(SameType(gc::FactType::t, model::kFields[static_cast<int>(model::Field::n)].type),             \
                "gcfacts.h " #n ": type");
GC_FIELDS(GC_X)
#undef GC_X

constexpr model::Global kGlobalOf[] = {
#define GC_X(n, k, a) model::Global::n,
    GC_GLOBALS(GC_X)
#undef GC_X
};
constexpr model::Field kFieldOf[] = {
#define GC_X(n, t, o) model::Field::n,
    GC_FIELDS(GC_X)
#undef GC_X
};
static_assert(sizeof kGlobalOf / sizeof kGlobalOf[0] == gc::kGlobalFactCount);
static_assert(sizeof kFieldOf / sizeof kFieldOf[0] == gc::kFieldFactCount);

std::atomic<const model::Model*> g_test_model{nullptr};   // (UseModelForTest)

const model::Model& Facts(uint8_t*) {
  const model::Model* t = g_test_model.load(std::memory_order_relaxed);
  return t ? *t : model::LiveFast();
}

// The byte offset of an array element: extra must name an element of the row's index ranges (0 for a plain field)
bool ElementOk(const model::FieldInfo& i, uint32_t extra) {
  if (!extra) return true;
  if (!i.nindex) return false;
  uint64_t rest = extra;
  for (int k = 0; k < i.nindex; k++) {   // (outermost first: each stride a multiple of the next one's span)
    const model::IndexInfo& x = i.index[k];
    const uint64_t n = rest / x.stride;
    if (n > uint64_t(x.last - x.first)) return false;
    rest -= n * x.stride;
  }
  return rest == 0;
}

// A character's save row past the model's 16 (extra = (character - 1) * the row's bytes + the offset in it): a mod
// character's run id has its rows in a block of its own (chars/rowblocks.h). False: not one (the model's own place);
// true: *at is the guest address, 0 when that character has no block.
bool RunRow(gc::F f, uint32_t extra, uint32_t* at) {
  hod::chars::RowField row;
  switch (f) {
    case gc::F::save_equip: row = hod::chars::kRowEquip; break;
    case gc::F::save_playtime: row = hod::chars::kRowPlay; break;
    case gc::F::save_mastery: row = hod::chars::kRowMastery; break;
    case gc::F::save_slot14_count: row = hod::chars::kRowQty; break;
    default: return false;
  }
  const hod::chars::RowFieldAt& w = hod::chars::kRowFieldAt[row];
  const uint32_t c = extra / w.bytes;
  if (c < 16 || c >= 0xFFFF) return false;
  const uint32_t block = hod::chars::RowBlock(c + 1);
  *at = block ? block + w.block_off + extra % w.bytes : 0;
  return true;
}

// ---- the fast route: model.cpp's ReadU / ReadS / ReadF / EntityOf over FastGuestMem, at the guest base b
bool UseFast(const uint8_t* b) { return b && !g_test_model.load(std::memory_order_relaxed); }

template <class T>
bool LoadAt(uint8_t* b, uint32_t a, T* v) {
  T raw;
  if (!model::FastGuestMem::Usable(a, sizeof(T)) || !hod::platform::GuardedLoad(&raw, hod::GuestAt(b, a))) return false;
  *v = std::byteswap(raw);
  return true;
}

uint32_t FastU(uint8_t* b, const model::FieldInfo& i, uint32_t a) {   // (its name is on)
  uint32_t v = 0;
  switch (i.type) {
    case model::Type::kU8: {
      uint8_t x;
      if (!LoadAt(b, a, &x)) return 0;
      v = x;
      break;
    }
    case model::Type::kU16: {
      uint16_t x;
      if (!LoadAt(b, a, &x)) return 0;
      v = x;
      break;
    }
    case model::Type::kU32:
    case model::Type::kPtr:
      if (!LoadAt(b, a, &v)) return 0;
      break;
    case model::Type::kS32: {
      if (!LoadAt(b, a, &v)) return 0;
      const double s = static_cast<int32_t>(v);
      return s < i.lo || s > i.hi ? 0 : v;
    }
    default:
      return 0;
  }
  return double(v) < i.lo || double(v) > i.hi ? 0 : v;
}

// A pointer field's or slot's value (0: refused)
uint32_t FastPtr(uint8_t* b, uint32_t a) {
  uint32_t v;
  return LoadAt(b, a, &v) && model::IsGuestPtr(v) ? v : 0;
}

constexpr model::Global kEm = model::Global::entity_manager;
constexpr model::Field kEmBegin = model::Field::entity_manager_table_begin, kEmEnd = model::Field::entity_manager_table_end;
static_assert(model::kGlobals[static_cast<int>(kEm)].slot);
// (a pointer field's limits are IsGuestPtr's)
static_assert(model::kFields[static_cast<int>(kEmBegin)].lo == 0x10000 && model::kFields[static_cast<int>(kEmBegin)].hi == 0xFFFEFFFF);
static_assert(model::kFields[static_cast<int>(kEmEnd)].lo == 0x10000 && model::kFields[static_cast<int>(kEmEnd)].hi == 0xFFFEFFFF);

uint32_t FastEntityOf(const model::Model& m, uint8_t* b, uint32_t handle) {
  if (!m.On(kEm) || !m.On(kEmBegin) || !m.On(kEmEnd)) return 0;
  const uint32_t em = FastPtr(b, model::Info(kEm).addr);
  if (!em) return 0;
  const uint32_t table = FastPtr(b, em + model::Info(kEmBegin).at), end = FastPtr(b, em + model::Info(kEmEnd).at);
  if (!table || !end || end < table) return 0;
  const uint32_t size = end - table, off = (handle & 0xFFFFu) << 4;
  if (size < 16 || size > 65536u * 16 || size % 16 || off > size - 16) return 0;
  uint32_t h;
  return LoadAt(b, table + off, &h) && h == handle ? FastPtr(b, table + off + 4) : 0;
}

}  // namespace

namespace gc {

uint32_t fork_fact_global(uint8_t* b, G g) { return model::GlobalObject(Facts(b), kGlobalOf[static_cast<int>(g)]); }

uint32_t fork_fact_get(uint8_t* b, F f, uint32_t obj, uint32_t extra) {
  const model::Model& m = Facts(b);
  const model::Field mf = kFieldOf[static_cast<int>(f)];
  const model::FieldInfo& i = model::Info(mf);
  // (an extension item id's inventory byte is the fork's store, keyed by the save model, as the game's ported accessors
  //  read it: T-recomp-fork-lua-item-ext, features.h behaviour_equip's slot-14 count)
  if (f == F::save_inventory && obj && hod::items::IsExt(extra))
    return m.On(mf) ? hod::items::inv::Get(obj, extra) : 0;
  if (uint32_t at = 0; obj && RunRow(f, extra, &at)) return at ? model::ReadU(&m, mf, at).value_or(0) : 0;
  if (!obj || !ElementOk(i, extra)) return 0;
  const uint32_t a = obj + i.at + extra;
  if (UseFast(b)) return m.On(mf) ? FastU(b, i, a) : 0;
  if (i.type == model::Type::kS32) return static_cast<uint32_t>(model::ReadS(&m, mf, a).value_or(0));
  return model::ReadU(&m, mf, a).value_or(0);
}

float fork_fact_getf(uint8_t* b, F f, uint32_t obj, uint32_t extra) {
  const model::Model& m = Facts(b);
  const model::Field mf = kFieldOf[static_cast<int>(f)];
  const model::FieldInfo& i = model::Info(mf);
  if (!obj || !ElementOk(i, extra)) return 0;
  if (UseFast(b)) {
    uint32_t v;
    if (i.type != model::Type::kF32 || !m.On(mf) || !LoadAt(b, obj + i.at + extra, &v)) return 0;
    const float x = std::bit_cast<float>(v);
    return std::isfinite(x) && x >= i.lo && x <= i.hi ? x : 0.0f;
  }
  return model::ReadF(&m, mf, obj + i.at + extra).value_or(0.0f);
}

bool fork_fact_setf(uint8_t* b, F f, uint32_t obj, float v) {
  const model::Field mf = kFieldOf[static_cast<int>(f)];
  return obj && model::WriteF(&Facts(b), mf, obj + model::Info(mf).at, v);
}

bool fork_fact_set(uint8_t* b, F f, uint32_t obj, uint32_t extra, uint32_t v) {
  const model::Model& m = Facts(b);
  const model::Field mf = kFieldOf[static_cast<int>(f)];
  const model::FieldInfo& i = model::Info(mf);
  if (uint32_t at = 0; obj && RunRow(f, extra, &at)) return at && model::WriteU(&m, mf, at, v);
  if (!obj || !ElementOk(i, extra)) return false;
  const uint32_t a = obj + i.at + extra;
  return i.type == model::Type::kS32 ? model::WriteS(&m, mf, a, static_cast<int32_t>(v)) : model::WriteU(&m, mf, a, v);
}

uint32_t fork_fact_addr(uint8_t* b, F f, uint32_t obj) {
  const model::Field mf = kFieldOf[static_cast<int>(f)];
  return obj && Facts(b).On(mf) ? obj + model::Info(mf).at : 0;
}

uint32_t fork_entity_of(uint8_t* b, uint32_t handle) {
  if (!handle) return 0;
  return UseFast(b) ? FastEntityOf(Facts(b), b, handle) : Facts(b).EntityOf(handle);
}

}  // namespace gc

namespace hod::behaviour {

void UseModelForTest(const model::Model* m) { g_test_model.store(m, std::memory_order_relaxed); }

}  // namespace hod::behaviour
