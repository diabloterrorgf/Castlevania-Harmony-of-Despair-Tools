// OpenHoD tests: the behaviour engine and the brain of script enemies (behaviour/bh_enemybrain.h) in a test program, with what
// bh_host.cpp gives them. After gen_harness.h; for one file of the program.
#pragma once

#include <atomic>
#include <cstdarg>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

// ---- what bh_host.cpp gives the engine
#define HOD_FORK_HOST 1
#define HOD_FEATURE_HUB 1
#define HOD_FEATURE_BEHAVIOUR 1
#define HOD_CTX_F0 0x160
static std::mutex g_log_mu;
static std::string g_log;
static void log_line(const char* line) {
  std::lock_guard<std::mutex> g(g_log_mu);
  g_log += line, g_log += "\n";
}
static void logf(const char* fmt, ...) {
  char line[2048];
  va_list a;
  va_start(a, fmt);
  vsnprintf(line, sizeof line, fmt, a);
  va_end(a);
  log_line(line);
}
static wchar_t g_dir[32768];
static int (*g_ep_path_step)(uint8_t*, uint32_t, double, bool, double*, double*) = nullptr;
static int (*g_ep_path_has)(uint8_t*, uint32_t) = nullptr;
static int (*g_ep_path_anim)(uint8_t*, uint32_t, int) = nullptr;
#define BH_ENEMY_PATH_STEP g_ep_path_step
static bool gok(uint8_t*, uint32_t a, uint32_t, uint32_t = 4) { return a != 0; }
static uint32_t ld32(uint8_t* base, uint32_t a) { return _byteswap_ulong(*(uint32_t*)(base + a)); }
#include "../behaviour/proxy/hodproxy/collshapes.h"
#include "../behaviour/bh_charuuid.h"
#include "../behaviour/bh_itemext.h"
#include "../behaviour/proxy/hodproxy/behaviour/bh_engine.h"
#include "../behaviour/proxy/hodproxy/behaviour/bh_boxes.h"
#include "../behaviour/bh_enemybrain.h"
// (the OpenHoD calls of other headers: not used here)
namespace bh {
static int api_clear_stage(lua_State*) { return 0; }
static int api_skeletons_go_on(lua_State*) { return 0; }
static int api_next_chapter(lua_State*) { return 0; }
static int api_pick_up_hint(lua_State*) { return 0; }
static int api_things(lua_State*) { return 0; }
static int api_break_thing(lua_State*) { return 0; }
static int api_end_survival(lua_State*) { return 0; }
static int api_enemy_info(lua_State*) { return 0; }
static int api_grab(lua_State*) { return 0; }
static int api_grab_offset(lua_State*) { return 0; }
static int api_held(lua_State*) { return 0; }
static int api_release(lua_State*) { return 0; }
static int api_spawn_enemy(lua_State*) { return 0; }
static int api_spawned(lua_State*) { return 0; }
static int api_switch(lua_State*) { return 0; }
static int api_switched(lua_State*) { return 0; }
static int api_copy_blocks(lua_State*) { return 0; }
static int api_clear_blocks(lua_State*) { return 0; }
static int api_restore_blocks(lua_State*) { return 0; }
static int api_throw(lua_State*) { return 0; }
static m3ApiRawFunction(wapi_enemy_info) { m3ApiSuccess(); }
static m3ApiRawFunction(wapi_grab) { m3ApiSuccess(); }
static m3ApiRawFunction(wapi_grab_offset) { m3ApiSuccess(); }
static m3ApiRawFunction(wapi_held) { m3ApiSuccess(); }
static m3ApiRawFunction(wapi_things) { m3ApiSuccess(); }
static m3ApiRawFunction(wapi_release_held) { m3ApiSuccess(); }
static m3ApiRawFunction(wapi_spawn_enemy) { m3ApiSuccess(); }
static m3ApiRawFunction(wapi_spawned) { m3ApiSuccess(); }
static m3ApiRawFunction(wapi_throw_held) { m3ApiSuccess(); }
static void spawn_lines_publish() {}
static void stage_objects_publish() {}
static void stage_objects_here(int32_t) {}
}  // namespace bh

