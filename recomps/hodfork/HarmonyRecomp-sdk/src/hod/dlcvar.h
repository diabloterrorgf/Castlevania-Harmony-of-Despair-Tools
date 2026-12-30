// OpenHoD: recoloured DLC variants draw from sprite files of their own (T-recomp-fork-dlc-variant-names; HoD Map
// Editor B-em-dlc-variant-colours, tools/hodproxy/dlcspr.h for the proxy's way).
//
// A DLC variant (a record of a level's package that runs an official enemy module under a case flip of its name) loads
// its main sprite file by the module's relative path under its package's mount ("DLC15:data/enemy/DLL_FCskl/
// p_FCskl.opd"). The resource manager keys files by their bare name, so whatever loads "p_FCskl.opd" first in a stage
// (an official soul shot, a stock copy of the enemy) is what the variant draws: its recolour never shows. The tools put
// a second copy of the recoloured set in the variant's folder under a name of the same length that nothing else uses,
// and list it in hodmods\baseclones.txt: "dlcopd <game name> <folder> <stock main .opd> <own main .opd>".
//
// In the fork this is source: the stand-in's first update (sub_822510C8, the DLC enemy vtable 0x821E1960's slot +8)
// is a copy-port (ports/standin_first.cpp) whose one edit asks OwnSpriteName before its sprite load (vt+0x34): when the
// stand-in's record name is listed and the path it built is "<drive>:data/enemy/<folder>/<stock>", the path names
// <own> instead (the same length, in the function's own string). Every other load, enemy and variant is unchanged.
// The rules of a line (dlcspr.h, a copy of the proxy's) are the proxy's, so one file serves both.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "clones.h"
#include "dlcspr.h"

namespace hod::dlcvar {

inline constexpr uint32_t kStandinVt = 0x821E1960;  // every DLC enemy's exe object
inline constexpr uint32_t kRecordAt = 0xC0;         // the stand-in's EnemyParam record
inline constexpr uint32_t kRecordNameAt = 0x50;     // the record's name, 16 bytes
inline constexpr uint32_t kPathMax = 0x100;         // a longer path is left alone

// The dlcopd lines of baseclones.txt's text (read at each stage enter with the clone settings, clones_game.cpp): an
// "engine <n>" line must come before them, as for every other line; a bad line is refused and logged, never used.
// Returns the lines for the log.
std::vector<std::string> SetText(const std::string& text);
size_t Count();

// The stand-in's sprite load is about to load `path` (a guest C string): a listed variant's main file by its own name.
// True when the path was rewritten (the name in *variant, for the log).
bool OwnSpriteName(clones::Mem& m, uint32_t standin, uint32_t path, std::string* variant = nullptr);

// The copy-port's call (ports/standin_first.inc): OwnSpriteName on the game's memory (base = the guest's), logging the
// first 16 rewrites.
void PortOwnSpriteName(uint8_t* base, uint32_t standin, uint32_t path);
void SetLog(void (*log)(const std::string& line));

void ResetForTest();

}  // namespace hod::dlcvar
