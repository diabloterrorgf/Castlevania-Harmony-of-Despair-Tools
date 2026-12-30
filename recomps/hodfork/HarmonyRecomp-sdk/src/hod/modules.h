// OpenHoD: extra game modules from hodmods\modules.txt (RECOMP_FORK_PLAN.md §3 B; phase F3).
//
// The Mod Loader builds enemy clones, shot modules and player seat modules on the player's PC (from their own game
// files) and lists them in <exe folder>\hodmods\modules.txt, the same file and rules as the HoD proxy
// (tools/hodproxy/hodproxy.cpp read_modules, vendor/modlines.h). The mod host registers each kept line with the
// runtime right after the game's own modules, through the SDK's IModuleRegistry::RegisterRecompiledModule. Packages
// still carry no dll: every library here was compiled on this PC by the Mod Loader.
//
// Line forms:
//   runtime <file> <TimeDateStamp hex> <SizeOfImage hex>   the SDK library build the modules were made for (Windows)
//   runtime <file> id:<hex>                                the same off Windows: the library's GNU build id
//   module <guest path>|<pe name>|<host lib>[|0x8XX00000]  one module (the slot only on a clone line)
//   module <guest path>|<pe name>|<host lib>|any           an enemy or shot module whose library runs at any address
//       (tools/hodlib/relocmodule.py): it names no slot, and the SDK takes free guest memory for it at each load. Any
//       number may be listed; how many can be loaded together depends on the free guest memory
//   module data/player/dllh<template>.dll|<pe name>|<host lib>|any   (and dllc<TAG>.dll) the same for a player module
//   module data/player/dllh<template>.dll|dllh<template>.dll|modules\harmonyrecomp_dllh<template>.dll|0x8XXX0000
//   module data/player/dllc<TAG>.dll|dllc<TAG>.dll|modules\harmonyrecomp_dllc<TAG>.dll|0x8XXX0000
//       a player module image (OPENHOD_CHAR_MODULES.md §3, F2): a template image shared by every template character of
//       that template (the 12 template names), or one character's own module (TAG: 8 hex digits). The player slot
//       field is required: one of the 11 player slot bases (slots.h). Two images may name one base (U-2 (b)): the
//       slot is claimed when the image loads in a stage, not here.
// Nothing is added unless a runtime line names the running SDK library: its file name and PE stamp. On ReXGlue v0.14
// that is rexkernel.dll (host.h kRuntimeLibrary; v0.8 builds named rexruntime.dll).
// <host lib> is named as the system names its libraries, which the SDK library's own name shows: where that is
// rexkernel.dll, modules\harmonyrecomp_<name>.dll; where it is librexkernel.so, modules/libharmonyrecomp_<name>.so.
// Guest paths and PE names are the game's own: ".dll" everywhere.
#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <string>
#include <vector>

#include "vendor/modlines.h"

namespace hod::modules {

// The marks the tools look for (the proxy logs them; tools/hodlib reads them from openhod.json "marks" too).
inline constexpr const char* kMarks[] = {
    "hodplayermodule dlltest12", "hodplayermodule dlltest12-15", "hodshotmodules 2", "hodshotmodules 3",
    "hodshotpool 64", "hodplayermodule dllh-dllc", "hodanymodule 1", "hodplayermodule any",
};

// The template images' names (data/player/dllh<name>.dll): tools/charhost/templates/<name>.json.
inline constexpr const char* kTemplates[] = {"alucard", "axearmor", "charlotte", "fuma",  "jonathan", "julius",
                                             "maria",   "richter",  "shanoa",    "simon", "soma",     "yoko"};

struct Module {
  std::string guest, pe;
  std::string lib;  // UTF-8 full path of the library without ".dll" (host.cpp makes it a loadable name)
  uint32_t slot = 0;
  bool shot = false;
  // A player module image (dllh / dllc lines): its player slot base and the owner name its slot claim uses
  // ("tmpl:<template>" or "own:<TAG>"); "" on every other line. The slot is 0 when the line says "any".
  uint32_t player_slot = 0;
  std::string player_owner;
  bool any = false;  // the library runs at any address (the line says "any")
  bool clone = false;  // an enemy or shot module of the Mod Loader's
};

struct List {
  bool present = false;      // the file exists
  bool runtime_ok = false;   // a runtime line names this rexruntime build
  std::vector<Module> modules;  // the lines kept (empty unless runtime_ok)
  std::vector<std::string> log;
};

// The running SDK library (host.h kRuntimeLibrary, platform/librarybuild.h): a runtime line must name this build.
struct Runtime {
  std::string name;
  uint32_t time_stamp = 0, image_size = 0;  // Windows: the PE header's
  std::string id;                           // off Windows: "id:<hex>", the library's build id
};

using Exists = std::function<bool(const std::filesystem::path&)>;
using ExeRegisters = std::function<bool(const std::string& guest)>;

// Reads <exe_dir>\hodmods\modules.txt. A runtime line must name the library and the build of `runtime`. exe_registers:
// whether the game already registers that guest path itself.
List Read(const std::filesystem::path& exe_dir, const Runtime& runtime, const ExeRegisters& exe_registers,
          const Exists& exists);

}  // namespace hod::modules
