// OpenHoD: the shots of mods (HoD Tools mod format 2, "shots"), without a compiled module (plan: HoD Tools
// docs/research/SCRIPT_ENEMIES_PLAN.md step 11). Read from the mods' package, openhod_shots.json, beside its openhod_ids.json:
//
//   {"v": 1, "shots": [
//     {"uuid": "...", "id": "small-worm", "file": "dllshot<name>.dll", "base": "legion-body" | "zombie-soul",
//      "type": 11, "sprite": "data/enemy/<folder>/<name>.opd", "attack": 16458}]}
//
// "file" is what everything else asks for a shot by (items.json's "shot", a script block's shot line, items/items_shots.h's
// keys); no such file is there. "base" is the official shot whose behaviour it has: until step 11 a mod's shot was a copy of
// that library. "type": the shot factory's (a soul's 0 ... a spell's 8), 11 for an enemy's. "attack" left out: the base's.
//
// The object is shot.cpp's (what every shot library answers alike) with the base's own entries; its fields lie where that
// library has them, so a mod's script reads and writes them as before (behaviour/.../bh_enemy_templates.h).
//
// The game asks its list of shot libraries for a place by (type, id), and every caller goes on with a place that is not below
// 0. Ours is one past any list (items_shots.h kOwnPlace + n): no entry is found there, and at that point the two constructors
// (items/gen_items_walks.py GATE) ask here for the object and the entry.
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

#include <rex/ppc/context.h>

#include "../ids/uuid.h"

namespace hod::scriptenemy::modshots {

inline constexpr const char* kFile = "openhod_shots.json";
inline constexpr int kFormat = 1;

enum class Base : uint8_t { kLegionBody, kZombieSoul };

struct Def {
  ids::Uuid uuid;
  std::string id, file, sprite;   // file: as items and scripts name it, in small letters
  std::string empty_sprite;       // (zombie-soul's second picture file, which no mod has: the official one's puff)
  Base base = Base::kLegionBody;
  uint32_t type = 11, attack = 0;
  uint32_t package = 0;           // its package's number
  std::string folder;
};

// One file's shots. What was refused, in *log.
std::vector<Def> Read(uint32_t package, const std::string& folder, const std::string& text, std::vector<std::string>* log);
// This launch's shots, before the game's main thread runs. The n-th is at place kOwnPlace + n: the same order has to go to
// items::shots::SetOwn (Files gives it). Two of one file: the first is kept.
void Set(std::vector<Def> defs, std::vector<std::string>* log);
struct FileType {
  std::string file;
  uint32_t type;
};
std::vector<FileType> Files();

// The entries' functions (shot.cpp InstallShots): shared are the ones of every shot object.
void Install(const std::function<uint32_t(PPCFunc*)>& thunk, const uint32_t* shared);

// From the constructors, for a wrapper that keeps one of our places (+364). 0: no memory, or no such shot.
uint32_t Make(PPCContext& ctx, uint8_t* base, uint32_t place);
uint32_t Entry(uint32_t place);   // the entry of the last one made there (no call into the game: its registers are in use)
// The game's preload of a shot library (sub_8248D998), for one of ours: its picture files.
void Preload(PPCContext& ctx, uint8_t* base, uint32_t place);

// Whether obj is one of ours that still has the function table it was made with; its file and its base then (static texts
// "legion_body" / "zombie_soul", as the script engine calls them).
bool Is(uint8_t* base, uint32_t obj, std::string* file, const char** template_name);

// Whether a script moves this shot in place of its base ("instead"): its speed is the script's then, in the floor too.
// The script engine's (bh_host.cpp); null: never
extern bool (*g_by_script)(uint8_t* base, uint32_t obj);

PPCFunc* SlotForTest(Base base, int slot);   // null: the shared one's

}  // namespace hod::scriptenemy::modshots
