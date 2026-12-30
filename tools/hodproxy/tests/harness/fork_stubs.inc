// The OpenHoD-only calls in a suite's build: each is there and answers "nothing" (the fork's own tests cover them).
namespace bh {
#define FORK_LUA_STUB(name) \
  static int name(lua_State* L) { lua_pushnil(L); return 1; }
#define FORK_WASM_STUB(name)     \
  m3ApiRawFunction(name) {       \
    (void)runtime; (void)_ctx; (void)_mem; \
    m3ApiReturnType(int32_t);    \
    m3ApiReturn(0);              \
  }
FORK_LUA_STUB(api_clear_stage)
FORK_LUA_STUB(api_skeletons_go_on)
FORK_LUA_STUB(api_next_chapter)
FORK_LUA_STUB(api_end_survival)
FORK_LUA_STUB(api_spawn_enemy)
FORK_LUA_STUB(api_spawned)
FORK_LUA_STUB(api_switch)
FORK_LUA_STUB(api_switched)
FORK_LUA_STUB(api_copy_blocks)
FORK_LUA_STUB(api_clear_blocks)
FORK_LUA_STUB(api_restore_blocks)
FORK_LUA_STUB(api_enemy_info)
FORK_LUA_STUB(api_pick_up_hint)
FORK_LUA_STUB(api_break_thing)
FORK_LUA_STUB(api_grab)
FORK_LUA_STUB(api_grab_offset)
FORK_LUA_STUB(api_throw)
FORK_LUA_STUB(api_release)
FORK_LUA_STUB(api_held)
FORK_LUA_STUB(api_things)
FORK_WASM_STUB(wapi_spawn_enemy)
FORK_WASM_STUB(wapi_spawned)
FORK_WASM_STUB(wapi_enemy_info)
FORK_WASM_STUB(wapi_grab)
FORK_WASM_STUB(wapi_grab_offset)
FORK_WASM_STUB(wapi_throw_held)
FORK_WASM_STUB(wapi_release_held)
FORK_WASM_STUB(wapi_held)
FORK_WASM_STUB(wapi_things)
static void spawn_lines_publish() {}
static void stage_objects_publish() {}
static void stage_objects_here(int32_t) {}
#ifdef HOD_SUITE_loader   // (the other suites reach bh_levelscript.h through bh_events.h)
static void level_boot(void (*)(const char*)) {}
#endif
}  // namespace bh
// The stock item type table (the image's u32[17] at 0x821D4878), which bh_host.cpp reads from the running game
static bool fork_item_table(uint32_t t[17]) {
  static const uint32_t k[17] = {0,    1,    41,   51,   551,  1551, 1651, 1851, 1861,
                                 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
  memcpy(t, k, sizeof k);
  return true;
}
static const bool g_fork_table_set = (bhfork::g_item_table = &fork_item_table, true);
