// OpenHoD game API: the game-facts model (HoD Map Editor docs/research/OPENHOD_GAME_API.md §4.1-4.2; row
// T-recomp-fork-api-model).
//
// The one place that knows where the game keeps a value. fields.toml lists every fact (object kind, name, type, offset,
// limits, source, builds); gen_model.py writes model_gen.h from it: the ids, the fact tables and one typed view per
// object (PlayerView, EnemyView, StageManagerView, SaveView ...). A getter returns std::nullopt when its name is off
// (its fact failed at boot), the object is null, the guest memory can't be read, or the value is outside the row's
// range; it never faults.
//
// Reading only. Model::Check (run once at boot by model_game.cpp) reads and asks the build whether functions exist; it
// turns off only the names whose fact failed and never changes the game. Nothing here is armed or hooked: with no
// client nothing calls a view (OPENHOD_GAME_API.md §1.6, stock stays stock). The set_ functions of writable rows are
// called only by the API's command handlers at the drain point (api_commands.cpp, T-recomp-fork-api-commands): a
// value outside the row's limits is refused and nothing is written.
//
// Not here yet: the drain point (reads at a defined point in the frame: T-recomp-fork-api-core) and the behaviour
// engine's gc:: helpers moving onto these views (T-recomp-fork-api-behaviour).
#pragma once

#include <cstdint>
#include <functional>
#include <optional>
#include <string>
#include <vector>

namespace hod::api::model {

enum class Field : uint16_t;
enum class Global : uint8_t;
enum class Type : uint8_t { kU8, kU16, kU32, kS32, kF32, kPtr, kStr };

struct GlobalInfo {
  const char* name;
  bool slot;           // true: a pointer stored at addr; false: the object itself is at addr
  uint32_t addr;
  uint32_t span;       // bytes checked readable at boot (a static object: as far as its fields read)
  uint32_t check_fn;   // the game function the fact was read from (0: none)
  int depends;         // another global this one needs (-1: none)
  const char* source;
};

struct IndexInfo {
  uint32_t first, last, stride;
};

struct FieldInfo {
  const char* object;
  const char* name;
  Type type;
  uint32_t at;         // offset from the object (or from the via pointer)
  uint32_t size;       // bytes (a string: its most bytes)
  double lo, hi;       // a read outside is refused (a pointer: the guest pointer range)
  bool writable;
  double wlo, whi;     // the limits of a write
  bool guess;          // [guess]: not in the boot-check set
  uint32_t check_fn;   // the game function the fact was read from (0: none)
  int root;            // the global the object is reached from (-1: through a field)
  int parent;          // the pointer field the object is reached through (-1: a global)
  int via;             // the pointer field this one reads through (-1: the object itself)
  IndexInfo index[2];
  int nindex;
  const char* source;
  const char* builds;
};

// Guest memory, read (and, for the commands later, written) by guest address. false: not readable (no fault).
struct Mem {
  virtual ~Mem() = default;
  virtual bool Read(uint32_t addr, void* out, uint32_t n) const = 0;
  virtual bool Write(uint32_t addr, const void* in, uint32_t n) const = 0;
};

class Model;

// The views' reads (model.cpp): the field's name must be on, the bytes readable, the value in the row's range.
std::optional<uint32_t> ReadU(const Model* m, Field f, uint32_t addr);
std::optional<int32_t> ReadS(const Model* m, Field f, uint32_t addr);
std::optional<float> ReadF(const Model* m, Field f, uint32_t addr);
std::optional<std::string> ReadStr(const Model* m, Field f, uint32_t addr);
// A character id the game keeps in a byte and the fork keeps whole (fields.toml wide; chars/current.h): the byte as
// ReadU reads it, then the mod character's run id when it stands for one. gd: the GameData (the current character's
// byte), 0: a copy kept by its address.
std::optional<uint32_t> ReadWide(const Model* m, Field f, uint32_t addr, uint32_t gd);
// A character's save row (fields.toml rows; chars/rowblocks.h): the stock row of ids 1-16 (save + at + (id - 1) *
// stride), a mod character's own block; 0: no such row. row: chars::RowField.
uint32_t CharRow(uint32_t save, uint32_t at, uint32_t stride, uint32_t character, int row);
bool WriteU(const Model* m, Field f, uint32_t addr, uint32_t v);
bool WriteS(const Model* m, Field f, uint32_t addr, int32_t v);
bool WriteF(const Model* m, Field f, uint32_t addr, float v);
// A global's object: a slot's pointer (0: none yet, or not a guest pointer), or a static object's address; 0 when off.
uint32_t GlobalObject(const Model& m, Global g);

template <class T>
std::optional<T> Narrow(std::optional<uint32_t> v) {
  if (!v) return std::nullopt;
  return static_cast<T>(*v);
}

}  // namespace hod::api::model

#include "model_gen.h"

namespace hod::api::model {

inline const GlobalInfo& Info(Global g) { return kGlobals[static_cast<int>(g)]; }
inline const FieldInfo& Info(Field f) { return kFields[static_cast<int>(f)]; }
inline bool IsGuestPtr(uint32_t a) { return a >= 0x10000u && a < 0xFFFF0000u; }

class Model {
 public:
  explicit Model(const Mem* mem = nullptr) : mem_(mem) { Reset(); }

  void SetMem(const Mem* mem) { mem_ = mem; }
  const Mem* mem() const { return mem_; }

  // Every name on, no fact checked (Check decides).
  void Reset();

  // What the boot check needs from the running build: whether a game function is in it.
  struct Env {
    std::function<bool(uint32_t)> function_exists;
    // The running build (fields.toml builds: "tu2"); a row that does not list it is off. Empty: not checked.
    std::string build;
  };
  // The boot check: reads only. A global is on when its address is readable guest memory, a slot holds 0 or a guest
  // pointer (before the game's main thread runs, every slot is still 0), its source function is in the build and the
  // global it depends on is on. A field is on when its own source function is in the build ([guess] rows: not
  // checked) and everything it is reached through is on. Returns the log lines (without "openhod: ").
  std::vector<std::string> Check(const Env& env);

  bool On(Field f) const { return field_on_[static_cast<int>(f)]; }
  bool On(Global g) const { return global_on_[static_cast<int>(g)]; }
  int FieldsOn() const;
  bool Checked() const { return checked_; }

  // ---- lists through the game's own containers (OPENHOD_GAME_API.md §4.2)
  // The object of an entity handle through the entity table (0: no such live entity), as the game's own lookup
  // (sub_82285038: table +0xAC, entry (handle & 0xFFFF) * 16 = {handle, object}).
  uint32_t EntityOf(uint32_t handle) const;
  // A player entity (kind bit 0x2) of the stage's player list, seat 0..5.
  PlayerView Player(uint32_t seat) const;
  // The players in the list (empty outside a stage).
  std::vector<PlayerView> Players() const;
  // An enemy entity (kind bit 0x4) by handle.
  EnemyView Enemy(uint32_t handle) const;
  // No limit on a stage: a vector that claims more (4 MB of pointers) was caught half-written.
  static constexpr uint32_t kMaxListed = 1u << 20;
  // A collision list's records on one side: 0 attack (side 0x80000000), 1 probe (0x40000000), 2 body (0), at most max.
  std::vector<CollRecordView> Records(const CollListView& list, int side, uint32_t max = kMaxListed) const;
  // An area list's collision objects (moving floors, gates ...; empty when the list is unreadable or longer than max).
  std::vector<CollObjectView> Objects(const CollListView& list, uint32_t max = kMaxListed) const;
  // The map cell at (x, y) in cells: low byte the code (the overlay byte wins when non-zero), high byte the room;
  // nullopt off the map (sub_823C31D8).
  std::optional<uint16_t> Cell(uint32_t x, uint32_t y) const;
  // For many cells at once: the map as it is now (nullopt: none), then Cell with it answers as Cell(x, y) does.
  struct CellGrid {
    uint32_t width, height, cells, overlay;   // (overlay 0: none)
  };
  std::optional<CellGrid> Grid() const;
  std::optional<uint16_t> Cell(const CellGrid& g, uint32_t x, uint32_t y) const;
  // A player's maximum HP: base + bonus (gc::max_hp).
  std::optional<float> HpMax(const PlayerStatsView& s) const;

 private:
  const Mem* mem_;
  bool checked_ = false;
  bool field_on_[kFieldCount];
  bool global_on_[kGlobalCount];
};

}  // namespace hod::api::model
