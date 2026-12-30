// When a stage's scripts start (behaviour/bh_stagestart.h, B-fork-level-script-stage-read-early): the whole behaviour
// engine with an ordinary mod and two level scripts (chapters 5 and 7), loaded by its own loader, over a fake stage
// list. A stage is run as the game runs it: the task's enter with the manager's +12 at -1 (direct play, a first start)
// or at the stage before's, updates while a guest waits, then sub_82593438 writes +12, then updates, then the leave.
// Checked: every mod that runs in the stage hears stage_start once and first, with this stage's UUID; a level script of
// another chapter hears nothing; a stage left before its chapter was known has neither stage_start nor stage_end.
// The engine gets the guest memory only as the game gives it: from the hooks' arguments. (The test once stored
// bh::g_game_base itself, so it passed while the first stage of a launch had no UUID in the game.)
#include "gen_harness.h"

#include <atomic>
#include <cstdarg>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include "../levelrules/lr_mem.h"

// ---- what bh_host.cpp gives the engine
#define HOD_FORK_HOST 1
#define HOD_FEATURE_HUB 1
#define HOD_FEATURE_BEHAVIOUR 1
#define HOD_CTX_F0 0x160
static std::vector<std::string> g_log;
static void logf(const char* fmt, ...) {
  char line[2048];
  va_list a;
  va_start(a, fmt);
  vsnprintf(line, sizeof line, fmt, a);
  va_end(a);
  g_log.push_back(line);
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
#include "../behaviour/bh_stagestart.h"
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

namespace {

using gen_harness::GuestMem;
namespace lm = hod::levelrules::mem;
constexpr u32 kMgr = 0x40000000, kList = 0x40001000, kEntries = 0x40002000;
constexpr u32 kChapters[] = {0, 5, 7};   // (the stage list's positions 0-2)
GuestMem* g_mem = nullptr;

int32_t Chapter() {
  u32 ch = 0;
  return lm::StageChapter(g_mem->base(), &ch) ? static_cast<int32_t>(ch) : -1;
}
std::string Uuid(int32_t ch) {
  char u[37];
  snprintf(u, sizeof u, "00000000-0000-4000-8000-%012d", ch);
  return u;
}
bool StageUuid(uint8_t* b, char out[37]) {
  u32 ch = 0;
  if (!lm::StageChapter(b, &ch)) return false;
  memcpy(out, Uuid(static_cast<int32_t>(ch)).c_str(), 37);
  return true;
}

constexpr const char* kScript = R"(
hod.on("stage_start", function() hod.log("info", "TOLD start " .. tostring(hod.stage_uuid())) end)
hod.on("stage_end", function() hod.log("info", "TOLD end") end)
)";

// What the mods logged since the last call: "<mod> start <uuid>", "<mod> end"
std::vector<std::string> Told() {
  std::vector<std::string> out;
  for (const std::string& l : g_log) {
    const size_t at = l.find("TOLD ");
    if (at == std::string::npos) continue;
    for (const char* id : {"any-level", "level-five", "level-seven"})
      if (l.find(id) != std::string::npos) out.push_back(std::string(id) + " " + l.substr(at + 5));
  }
  g_log.clear();
  return out;
}
std::string Join(const std::vector<std::string>& v) {
  std::string s;
  for (const auto& x : v) s += x + "; ";
  return s;
}
void Update(int n) {
  while (n-- > 0) bh::ev_frame_mark();
}
// before: what +12 holds at the enter (-1, or the last stage's position); waits: updates before the chapter is written
void Start(u32 before, u32 position, int waits) {
  g_mem->W32(kMgr + 12, before);
  bh::stage_enter(g_mem->base());
  EXPECT(Told().empty(), "nothing runs at the enter");
  Update(waits);
  EXPECT(Told().empty(), "nothing runs while the stage waits for its chapter");
  g_mem->W32(kMgr + 12, position);
  bh::stage_chosen(Chapter());
}

}  // namespace

int main(int, char** argv) {
  namespace fs = std::filesystem;
  GuestMem mem;
  g_mem = &mem;
  mem.Map(0x8291C000, 0x2000), mem.Map(kMgr, 0x10000);
  mem.W32(lm::kStageList, kMgr), mem.W32(kMgr + 0xCC, kList), mem.W32(kMgr + 0xD0, kList + 12);
  for (u32 i = 0; i < 3; i++) mem.W32(kList + 4 * i, kEntries + 0x20 * i), mem.W32(kEntries + 0x20 * i, kChapters[i]);
  const fs::path data = fs::absolute(argv[0]).parent_path() / "stagestart_data";
  const auto mod = [&](const char* id, const char* chapter) {
    const fs::path dir = data / "behaviour" / id;
    fs::create_directories(dir);
    std::ofstream(dir / "behaviour.txt", std::ios::binary) << "api 2\nlua main\n" << chapter;
    std::ofstream(dir / "main.lua", std::ios::binary) << kScript;
  };
  mod("any-level", ""), mod("level-five", "chapter 5\n"), mod("level-seven", "chapter 7\n");
  SetEnvironmentVariableW(L"HOD_BEHAVIOUR", L"any-level,level-five,level-seven");
  SetEnvironmentVariableW(L"HOD_FEATURE_DATA", data.c_str());
  bhfork::g_stage_uuid = &StageUuid;
  bh::boot([](const char* line) { g_log.push_back(line); });
  if (bh::g_nmods != 3) {
    for (const std::string& l : g_log) std::printf("%s\n", l.c_str());
    return std::printf("FAIL: the mods did not load\n"), 1;
  }
  EXPECT(!bh::game_read_base(), "before the first stage nothing has given the engine the guest memory");
  g_log.clear();
  const char* level[] = {"", "level-five", "level-seven"};
  // direct play / a first start (-1), the menu after another stage or a restart (a position), a guest that waits
  for (u32 before : {0xFFFFFFFFu, 0u, 1u, 2u})
    for (u32 position : {0u, 1u, 2u})
      for (int waits : {0, 5}) {
        Start(before, position, waits);
        Update(3);
        bh::stage_chosen(Chapter());   // (once a stage, however often it is asked)
        auto told = Told();
        std::string want = "any-level start " + Uuid(kChapters[position]) + "; ";
        if (position) want += std::string(level[position]) + " start " + Uuid(kChapters[position]) + "; ";
        EXPECT(Join(told) == want, "start %d -> %u (%d waits): %s", (int)before, position, waits, Join(told).c_str());
        bh::ev_stage_end();
        told = Told();
        EXPECT(told.size() == (position ? 2u : 1u), "its end: %s", Join(told).c_str());
      }
  // a stage left before its chapter was known, then a stage whose leave never came
  mem.W32(kMgr + 12, 1);
  bh::stage_enter(mem.base()), Update(2), bh::ev_stage_end();
  EXPECT(Told().empty(), "left before its start: no stage_start, no stage_end");
  bh::stage_chosen(5);
  EXPECT(Told().empty(), "no stage: no stage_start");
  Start(0xFFFFFFFF, 1, 0), Told();
  Start(1, 2, 0);
  EXPECT(Join(Told()) == "any-level start " + Uuid(7) + "; level-seven start " + Uuid(7) + "; ", "after a missed leave");
  bh::ev_stage_end();
  if (g_fail) return std::printf("%d FAILED\n", g_fail), 1;
  std::printf("stage start: all passed\n");
  return 0;
}
