// openhod: what the script-mod engine reads from a mod's folder and from the players' stores, damaged (fuzz.py): the manifest,
// the JSON data files and what the engine takes from them, stores.txt and store.json, the debug feed, kinds.txt and
// WebAssembly modules. The whole vendored engine is in this program, as in test_stagestart.cpp.
#include "fuzz_common.h"

#include "../gen_harness.h"

#include <atomic>
#include <cstdarg>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

// ---- what bh_host.cpp gives the engine
#define HOD_FORK_HOST 1
#define HOD_FEATURE_HUB 1
#define HOD_FEATURE_BEHAVIOUR 1
#define HOD_CTX_F0 0x160
static void logf(const char* fmt, ...) {
  char line[2048];
  va_list a;
  va_start(a, fmt);
  vsnprintf(line, sizeof line, fmt, a);
  va_end(a);
  (void)line;
}
static wchar_t g_dir[32768];
static int (*g_ep_path_step)(uint8_t*, uint32_t, double, bool, double*, double*) = nullptr;
static int (*g_ep_path_has)(uint8_t*, uint32_t) = nullptr;
static int (*g_ep_path_anim)(uint8_t*, uint32_t, int) = nullptr;
#define BH_ENEMY_PATH_STEP g_ep_path_step
static bool gok(uint8_t*, uint32_t a, uint32_t, uint32_t = 4) { return a != 0; }
static uint32_t ld32(uint8_t* base, uint32_t a) { return _byteswap_ulong(*(uint32_t*)(base + a)); }
#include "../../behaviour/proxy/hodproxy/collshapes.h"
#include "../../behaviour/bh_charuuid.h"
#include "../../behaviour/bh_itemext.h"
#include "../../behaviour/proxy/hodproxy/behaviour/bh_engine.h"
#include "../../behaviour/proxy/hodproxy/behaviour/bh_boxes.h"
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

// A mod of its own for one input, as load_one makes it (calloc'd: the struct is large and plain)
struct OneMod {
  bh::Mod* m = static_cast<bh::Mod*>(std::calloc(1, sizeof(bh::Mod)));
  OneMod() { bh::mod_init(*m, "fuzz", 0, nullptr), m->loading = true, m->api = 2; }
  ~OneMod() { bh::data_free(m->data), std::free(m); }
};

void Walk(const bh::DataSet* ds, uint32_t x) {
  static char out[1 << 16];
  size_t n = sizeof out;
  bh::ds_json(ds, x, out, &n, nullptr, nullptr);
}

const Target kTargets[] = {
    {"manifest", [](In in) {
       static bh::Manifest* m = new bh::Manifest;
       char why[300];
       bh::manifest_parse(reinterpret_cast<const char*>(in.p), in.n, bh::kApiVersion, m, why, sizeof why);
       bh::manifest_free(m);
     }},
    {"mod_data", [](In in) {
       OneMod o;
       o.m->data = bh::data_new(o.m);
       char why[300];
       if (!bh::data_add(o.m->data, "d", in.p, in.n, why, sizeof why)) return;
       Walk(o.m->data, o.m->data->files[0].root);
     }},
    {"mod_json_path", [](In in) {
       OneMod o;
       o.m->data = bh::data_new(o.m);
       char why[300];
       const Bytes path = in.Vec();
       static const char kDoc[] = R"({"a": [1, 2, {"b/c": "x", "~": null}], "": {"0": [[]]}})";
       bh::data_add(o.m->data, "d", reinterpret_cast<const uint8_t*>(kDoc), sizeof kDoc - 1, why, sizeof why);
       bh::ds_pointer(o.m->data, o.m->data->files[0].root, reinterpret_cast<const char*>(path.data()), path.size());
     }},
    {"mod_items", [](In in) {
       OneMod o;
       o.m->data = bh::data_new(o.m);
       char why[300];
       if (bh::data_add(o.m->data, "items", in.p, in.n, why, sizeof why)) bh::grants_config(*o.m, why, sizeof why);
     }},
    {"mod_textures", [](In in) {
       OneMod o;
       o.m->data = bh::data_new(o.m);
       char why[300];
       if (bh::data_add(o.m->data, "assets", in.p, in.n, why, sizeof why)) bh::texture_config(*o.m, why, sizeof why);
       bh::g_nsprites.store(0);
     }},
    {"mod_characters", [](In in) {
       OneMod o;
       const int count = int(sizeof charhost::kTemplates / sizeof charhost::kTemplates[0]);
       o.m->data = bh::data_new(o.m);
       char why[300];
       o.m->nchars = 1;
       bh::HostChar& c = o.m->chars[0];
       std::strcpy(c.name, "ann"), c.seat = 12;
       snprintf(c.tmpl, sizeof c.tmpl, "%s", charhost::kTemplates[in.U8() % count].name);
       CHECK(bh::char_line_init(c, why, sizeof why));
       // (one file: the characters' entry; the commands' and motions' files it names are the same one)
       if (bh::data_add(o.m->data, "characters", in.p, in.n, why, sizeof why)) bh::char_config(*o.m, why, sizeof why);
       bh::menu_palette_drop(o.m);
     }},
    {"stores_txt", [](In in) {
       char why[300];
       bh::store_parse_txt(in.p, in.n, why, sizeof why);
     }},
    // store.json: once as it is, once with the right header for the data
    {"store", [](In in) {
       const auto read = [](const uint8_t* p, size_t n) {
         bh::StoreMap m = {};
         m.bytes = 2;
         char why[300];
         int32_t stamp = 0;
         const auto r = bh::store_decode(p, n, m, why, sizeof why, &stamp);
         bh::smap_free(m);
         return r;
       };
       if (in.U8() & 1) return void(read(in.p, in.n));
       uint32_t n = 0;
       uint8_t* b = bh::store_encode("fuzz", 1, in.U8(), reinterpret_cast<const char*>(in.p), uint32_t(in.n), &n);
       if (!b) return;
       read(b, n);
       std::free(b);
     }},
    {"feed", [](In in) {
       static bhfeed::Shape s[256];
       bhfeed::parse(reinterpret_cast<const char*>(in.p), in.n, s, 256);
     }},
    {"kinds", [](In in) {
       static collshapes::Set* s = new collshapes::Set;
       char why[300];
       collshapes::parse_kinds(reinterpret_cast<const char*>(in.p), in.n, *s, why, sizeof why, [](const char*) {});
     }},
    {"wasm_check", [](In in) {
       char why[96];
       const char* w = nullptr;
       if (!bh::wasm_precheck(in.p, uint32_t(in.n), why, sizeof why)) return;
       uint32_t n = 0;
       std::free(bh::wasm_inject_gas(in.p, uint32_t(in.n), &n, &w));
       std::free(bh::wasm_inject_pure(in.p, uint32_t(in.n), &n, &w));
     }},
    // The module loaded and its hod_init run, at the engine's own budget
    {"wasm_run", [](In in) {
       OneMod o;
       bh::WasmMod* w = bh::wm_load(o.m, in.p, uint32_t(in.n), bh::api_link_wasm, nullptr, false);
       if (!w) return;
       if (!o.m->off.load()) {
         const void* args[1] = {};
         bh::wm_call(w, "hod_init", 0, args, 2000000, 50, nullptr);
       }
       bh::wm_close(w);
     }},
};

}  // namespace

FUZZ_MAIN
