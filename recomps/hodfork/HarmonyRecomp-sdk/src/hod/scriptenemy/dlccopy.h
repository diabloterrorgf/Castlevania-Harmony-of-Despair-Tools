// OpenHoD: copies of DLC enemies on the official module (HoD Tools docs/research/SCRIPT_ENEMIES_PLAN.md 5.5; T-em-script-enemies
// step 10).
//
// A copy in a custom chapter runs the code of the DLC enemy it is made from: the module the player's own DLC brings. What is the
// copy's own is told apart by its object, never by the module: right after the module made it, that one object gets a function table
// of its own (the module's, with six entries that are OpenHoD's) and its record's name. An official enemy in the same stage keeps
// the module's table and runs as ever.
//
//   think        the copy's script beside its base's AI, or in its place (proxy/enemyai/hodai_dlc.h); its gravity, sounds, boss events
//   boss flag    what the copy says, where it says something
//   picture      its own sprite file, where it has one
//   three ends   the object is forgotten when the game frees it
//
// The lines come in hodmods\baseclones.txt ("dlccopy <record name> <hex of a JSON object>"; HoD Tools hodlib/dlccopies.py), read at
// each stage start as the others there:
//   {"base": "DLL_FCbat", "dlc": 4,                    whose module, and the official package that brings it
//    "mode": 0 | 1 | 2,                                its base's AI alone, beside the script, the script alone
//    "id", "lua", "anims", "sounds", "settings", ...   the script, as a base-game copy's (behaviour/bh_clonescript.h)
//    "gravity": 1.5, "boss": true, "bank": ["Ab12C", 2], times its base's; the stage's boss or not; its sound bank's tag and sounds
//    "box": [l, t, r, b], "walk": [l, t, r, b],        at its size
//    "module": "DLL_Ab12C",                            the file name a mod's enemy line has for it (left out: the record's)
//    "paths": [["data/enemy/DLL_FCbat/p_FCbat.opd", "data/enemy/DLL_Ab12C/pab12c.opd"]]}   its own pictures
//
// Without the official DLC there is no module to run: the copy is left out of the stage, and the log says which DLC it needs.
#pragma once

#include <cstdint>
#include <functional>
#include <memory>
#include <set>
#include <string>
#include <vector>

#include <rex/ppc/context.h>

namespace hodexe {
struct Script;
}

namespace hod::scriptenemy::dlccopy {

// Makes the script of a line's JSON (bh_clonescript.h); null and why: it does not run. Set before the first stage.
using LoadScript = std::shared_ptr<hodexe::Script> (*)(const char* record, const std::string& json, std::string* why);
void SetScriptLoader(LoadScript load);
void SetLog(void (*sink)(const std::string& line));
// The patrol paths, by a copy's module object (levelrules' DllPathStep, DllPathHas, DllPathAnim); before the first stage
void SetPaths(int (*step)(uint8_t*, uint32_t, double, bool, double*, double*), int (*has)(uint8_t*, uint32_t), int (*anim)(uint8_t*, uint32_t, int));

// The dlccopy lines of baseclones.txt's text; a bad line is refused. Returns the lines for the log. An enemy that is there keeps
// what it was made with.
std::vector<std::string> SetText(const std::string& text);
size_t Count();
// The module files (lower case, "dll_ab12c.dll") the copies named in that text had from older tools, or a mod's enemy line has: the
// official module runs for them, so nothing has to be there for such a file in a package (dlc.cpp). Loads no script, keeps nothing.
std::set<std::string> ModuleFiles(const std::string& text);

// This launch's functions: thunk(f) gives a guest address that runs f, 0 when there is none left.
void Install(const std::function<uint32_t(PPCFunc*)>& thunk);

// The game loads a module (r3 its path, in guest memory): for a copy's record the official module's path is there while this lives.
// refused: the official DLC is not here.
class ModulePath {
 public:
  ModulePath(PPCContext& ctx, uint8_t* base);
  ~ModulePath();
  bool refused() const { return refused_; }
  ModulePath(const ModulePath&) = delete;
  ModulePath& operator=(const ModulePath&) = delete;

 private:
  PPCContext& ctx_;
  PPCRegister r1_;
  bool moved_ = false, refused_ = false;
};

// A module has made its object for a stand-in (the constructor sub_82250B78, before it asks the object anything): a copy's becomes
// one. path: the path of the record's name, mount: the name of its package. The registers are as before.
void Made(PPCContext& ctx, uint8_t* base, uint32_t standin, uint32_t path, uint32_t mount, uint32_t object);

// Of a copy's object: the path a mod's enemy line names it by ("dll/enemy/<module>.dll", lower case) and its module's own table.
// false: another object.
bool Of(uint32_t object, std::string* path, uint32_t* vtable);
size_t Alive();
// Whether a record is a copy that is the stage's boss: it says so, or its base is one and it says nothing
bool Boss(const std::string& record);

}  // namespace hod::scriptenemy::dlccopy
