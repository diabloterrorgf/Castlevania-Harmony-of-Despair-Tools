// openhod: patrol paths (paths.cpp), what the rest of levelrules and the behaviour host call besides levelrules.h
#pragma once

#include <cstdint>
#include <string>

#include "paths_core.h"

namespace hod::levelrules {

// Reads <HOD_FEATURE_DATA>\kinds\enemy_paths.txt once when HOD_FEATURES names "enemy-paths" (the proxy's boot: one
// "kinds: enemy_paths on/off (...)" line). True: the table is on (PathsOn)
bool PathsBoot();
// The stage task's enter: the records of the stage before are dropped
void PathsStageEnter(uint8_t* base);

// For the behaviour host's hod.enemy_path and an AI's `move path` (bh_host.cpp g_ep_path_step / g_ep_path_has /
// g_ep_path_anim / g_ep_ai_moved: the proxy's enemypaths.h path_step / path_has / path_anim / note_ai_moved)
// (the same three for a DLC enemy, by its module's object: its AI and its scripts know only that one)
int DllPathStep(uint8_t* b, uint32_t module, double speed, bool fly, double* vx, double* vy);
int DllPathHas(uint8_t* b, uint32_t module);
int DllPathAnim(uint8_t* b, uint32_t module, int k);
int PathStep(uint8_t* b, uint32_t obj, double speed, bool fly, double* vx, double* vy);
int PathHas(uint8_t* b, uint32_t obj);
int PathAnim(uint8_t* b, uint32_t obj, int k);
void PathAiMoved(uint32_t obj);

#if defined(HOD_PATHS_TEST)
// (test_paths.cpp: a table from text in place of the file, and the records)
bool PathsLoadForTest(const std::string& text);
void PathsResetBootForTest();
int PathsRecCountForTest();
paths::Rec& PathsRecForTest(int i);
#endif

}  // namespace hod::levelrules
