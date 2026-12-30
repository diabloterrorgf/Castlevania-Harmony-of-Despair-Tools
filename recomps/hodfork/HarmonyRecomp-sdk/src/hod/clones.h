// hodfork: the clone-class registry (RECOMP_FORK_PLAN.md §3 B; phase F4).
//
// Enemies the tools make from the game's own exe classes ("base clones", HoD Map Editor docs/research/ENEMY_DLLS.md
// §7) are data: an EnemyParam record named "<class>.<pp><k>" (pp = the DLC package, 2 digits; k = its place among the
// package's records, as many digits as it has: zombi.190, zombi.1912) in a package of the level. The game finds a placed enemy's class by the FNV-1 hash of its name in the exe's class map (std::map<u32 hash,
// u32 factory> at enemy manager +0x20), filled once at boot with the 56 classes of the table at 0x821DDC40. The record
// (stats, drops, bestiary) is found by the placed name as for any DLC enemy. So at each stage start (before the stage
// loads) the registry adds "hash(<class>.<pp><k>) -> the class's own factory" for every installed record of that shape,
// with the game's own insert sub_82378958 (it allocates and rebalances; an existing key is kept), as the HoD proxy does
// (tools/hodproxy/hodproxy.cpp base_clones_sync). The clone runs and draws as its base.
//
// Per-clone settings come from <exe folder>\hodmods\baseclones.txt, written by the Mod Loader (tools/hodlib/
// enemyproxy.py base_clone_settings), the proxy's file and line forms. F4 runs the boss settings ("poke" lines): the
// boss byte +0xEC (EC 00 a mini-boss on a base boss class, EC 01 the stage's boss on any other) and Gergoth's "fall
// done" +0xF3C1, written right after the class's factory made the object, at the spawn sub_8224C478 (hook
// spawn_factory_done, hooks.toml); a copy made a boss gets its defeat flag +467 once it is dying (+466), as the exe
// bosses' own code does (stage_update). Dracula copies (x1dr00) get their forms' block of three net ids there too.
// The settings that need the behaviour engine (an own AI program, own sprites, gravity, opd, sounds) are the proxy's
// own reader's and code's (bcx.h in behaviour/bh_clonesai.h, plan §9g): it reads the same file at the same stage
// enter first, and the game keeps only the clone lines that reader took (clones_game.cpp), so the two never disagree
// on a line: a boss poke after a clone line it refused (a damaged program, another engine) is not applied either.
//
// The registry also knows which live objects are copies of which class (ClassOfCopy), for the boss-copy room values
// (bosscopy.h).
//
// The core works on a Mem (guest memory reads and writes) and an insert callback, so the tests run it on a fake guest;
// clones_game.cpp wires it to the game.
#pragma once

#include <cstdint>
#include <functional>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

#include "ids/uuid.h"

namespace hod::clones {

struct BaseClass {
  const char* name;
  uint32_t factory, vtable;
};
extern const BaseClass kBaseClasses[];
extern const int kNumBase;
int ClassIndex(const char* name);  // -1 when not a base the tools offer
// A copy's record name "<class>.<pp><k>" (at most 16 letters, the class at most 6; k from the 11th record on has two
// digits or more, never a leading 0), from package 100 on "<class>.<package>x<place>" (zombi.101x0). False: not of that shape. cls, pkg and pos may be null.
bool CopyName(const std::string& name, std::string* cls, uint32_t* pkg, uint32_t* pos);

// The game's name hash (sub_825BFF28).
uint32_t Fnv1(const char* s);

inline constexpr uint32_t kMgrGlobal = 0x8291D8F4, kClassTable = 0x821DDC40, kMapInsert = 0x82378958;
inline constexpr uint32_t kClassCount = 56, kFirstDlcIndex = 56;
inline constexpr uint32_t kBossByte = 0xEC, kFallDone = 0xF3C1, kDying = 466, kDefeated = 467, kHandle = 4;
inline constexpr uint32_t kDraNetIds = 0xF3A4, kMgrNetCounter = 0x288;

// Guest memory, big-endian as the guest sees it. Read/Write answer false for an address the host can't reach.
struct Mem {
  virtual ~Mem() = default;
  virtual bool Read(uint32_t addr, void* out, uint32_t n) = 0;
  virtual bool Write(uint32_t addr, const void* in, uint32_t n) = 0;
  bool Ld32(uint32_t a, uint32_t* v);
  bool St32(uint32_t a, uint32_t v);
  bool Ld8(uint32_t a, uint8_t* v);
  bool St8(uint32_t a, uint8_t v);
};

// One call of the game's map insert sub_82378958 on `map` with {key, value}; *inserted from its result.
using InsertFn = std::function<bool(uint32_t map, uint32_t key, uint32_t value, bool* inserted)>;

struct Setting {
  std::string name;
  uint32_t hash = 0;
  int cls = -1;
  int mode = 0;
  bool sprites = false, gravity = false, opd = false, sound = false;
  int boss = -1;  // the boss byte written at the factory; -1: as its class
  bool fall_done = false;
  // its UUID (a "uuid <name> <uuid>" line after its clone line, written by the tools when the build's stamp lists
  // clone-uuids: OPENHOD_UUID_CONTENT.md §2.4, §6.5); none: the registry's UUID for its record, as before
  bool has_uuid = false;
  ids::Uuid uuid;
  bool NeedsEngine() const { return mode != 0 || sprites || gravity || opd || sound; }
};

struct Settings {
  std::vector<Setting> items;
  std::vector<std::string> log;
  const Setting* Find(uint32_t hash) const;
  // A clone's settings by its UUID: the one whose uuid line gives it; else the one whose record the registry gives
  // that UUID (derived, a clone with no uuid line: record_uuid answers the registry's UUID for a clone name; may be
  // null). Null: no such clone.
  const Setting* FindByUuid(const ids::Uuid& u,
                            const std::function<bool(const std::string& name, ids::Uuid* out)>& record_uuid) const;
  // Keeps only the clone lines `taken` names (the behaviour host's reader of the same file, clonesai::Accepts): a
  // dropped one with boss settings is logged.
  void KeepOnly(const std::function<bool(const std::string& name)>& taken);
};

// Reads baseclones.txt's text (the proxy's rules: a bad line is refused and logged, never used). A "uuid <name> <uuid>"
// line gives the clone line before it its UUID; one with no clone line before it, a bad UUID, a second uuid line for
// a clone and a UUID another clone already has are refused.
Settings ParseSettings(const std::string& text);

// Whether a base class is one of the base bosses (a "poke EC 00" class).
bool IsBossClass(int cls);

class Registry {
 public:
  // The settings for the next stages (from ParseSettings).
  void SetSettings(Settings s);
  // At a stage start: adds the class map entries for the installed base-clone records; forgets the last stage's
  // copies. Lines for the log go to *log (each name's outcome once, again only when it changes).
  void Sync(Mem& m, const InsertFn& insert, std::vector<std::string>* log);
  // Right after the spawn's factory call: obj (r3; 0 = none), the placed name's hash (r28), the manager the spawn
  // passed (r29).
  void OnFactory(Mem& m, uint32_t obj, uint32_t hash, uint32_t spawn_mgr, std::vector<std::string>* log);
  // Once a frame in a stage: the defeat flag of copies made bosses.
  void OnStageUpdate(Mem& m, std::vector<std::string>* log);
  // At a stage end.
  void StageEnd();
  // The title is started again in this process (new guest memory, its class map without our entries): the settings stay.
  void NewLaunch();
  // The base class index of a live copy object (made by the spawn from a clone name), else -1.
  int ClassOfCopy(Mem& m, uint32_t obj);

  bool Off() const;
  uint32_t Added() const;
  size_t CopyCount() const;

 private:
  struct Copy {
    uint32_t handle;
    int cls;
    int setting;  // index into settings_.items, -1: none
  };
  void OffLocked(const char* why, std::vector<std::string>* log);
  void LogOnce(const std::string& name, int what, std::string line, std::vector<std::string>* log);

  mutable std::mutex mu_;
  Settings settings_;
  std::unordered_map<uint32_t, int> setting_of_;  // name hash -> its index in settings_.items
  bool off_ = false, ready_ = false;
  uint32_t added_ = 0;
  std::unordered_map<uint32_t, int> clone_class_;  // hash of a clone name in the class map -> its base class
  std::unordered_map<uint32_t, Copy> copies_;      // object -> copy
  std::unordered_map<std::string, int> logged_;
};

// The game's tree: the node holding key h under the map whose head is `head`; 0 none, -1 not readable as a tree.
int64_t TreeFind(Mem& m, uint32_t head, uint32_t h);

}  // namespace hod::clones
