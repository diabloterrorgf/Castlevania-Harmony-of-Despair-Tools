// openhod: the behaviour engine in the game (fork phase F5, RECOMP_FORK_PLAN.md §9).
//
// One engine: this file builds the HoD proxy's own behaviour engine and hub features (proxy/hodproxy: a byte-identical
// copy of HoD Tools' tools/hodproxy, written by tools/recompfork/sync_behaviour.py) into OpenHoD. It gives them what
// the proxy's hodproxy.cpp gives them, and nothing of the proxy's own (no dxgi forwarding, module registration, entry
// jumps or fingerprints):
//   - the hub (hub.h) with -DHOD_FORK_HOST=1: each hooked game function is a source hook (bh_hooks_gen.inc, written by
//     gen_bh_hooks.py: a strong sub_<address> that runs the game's own __imp__sub_<address> until boot arms its slot);
//   - the guest helpers features.h needs (reg, ld32, gok, logf ...), with the register file of ReXGlue v0.14
//     (HOD_CTX_F0: f0 at 0x160, checked below);
//   - the hub's services: guest calls on the handler's own context (as the proxy's bcx_call and F4's GameGuest), the
//     game's heap for feature blocks, thunks through TitleRuntime::AllocateThunk;
//   - the stage task's enter, leave and update as behaviour's own rows (the proxy hooks them through the dispatcher);
//   - boot at OnTitleLaunchEngines (host.h: the game is loaded, its main thread not started: the proxy's
//     first-registration moment; after the DLC install and the ids Arm, so hod.mod_characters has the declarations):
//     bh::boot (HOD_BEHAVIOUR's mods), then hub::boot with "behaviour" implied when mods loaded.
// Every log line is the proxy's, after "openhod: " (Game-sense and the Mod Loader read the same words).
// The proxy's overlay layer (the script debug panel and hod.overlay's present-time draws) is drawn by the SDK's native
// overlay through a layer provider (bh_overlay_layer.h, T-recomp-fork-f5-overlay). Not here yet: the AI view of boss copies, and a game module's own functions (late
// hooks: wide-maps). Base clones' own AI, sprites, gravity and sounds run here (bh_clonesai.h, plan §9g), and their
// AI modes reach the patrol paths in source (levelrules/paths.cpp: clonesai::CopyMode).
#include "bh_host.h"
#include "../guestaddr.h"
#include "../clonesai.h"
#include "../moduleof.h"        // (the module of an enemy's or a shot's handle)
#include "../files.h"           // (a game data file on the host: redirects::game_file below)
#include "bh_guestcall.h"
#include "../padlook.h"            // (the pads for hod.key where there is no XInput)
#include "../touchpad/keys.h"      // (a phone's keys on the screen, for hod.key)
#include "../windowkeys.h"         // (the window's keys on Linux, for hod.key)
#include "../softpad/driver.h"     // (a test start's pads: hod.key and the script panel read them, not XInput)

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include "../platform/guarded.h"   // (readable, off Windows)

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdarg>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <mutex>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "../chars/chars.h"     // (F5 char modules: the engine's host characters by UUID, bh_charuuid.h)
#include "../chars/current.h"    // (the current character and the character numbers the game knows)
#include "../chars/select.h"     // (Character Select's filtered list)
#include "../chars/rowblocks.h"  // (a mod character's save rows)
#include "../chars/modules.h"
#include "../items/hellfire.h"   // (the held Hellfire's level: a character's dark_magic group)
#include "../items/soul_drops.h"   // (the soul roll: a character's souls group)
#include "../ids/ids_game.h"     // (hod.mod_characters: the packages' character declarations)
#include "../levelrules/levelrules.h"
#include "../levelrules/paths_internal.h"  // (the patrol paths in source: hod.enemy_path)
#include "../levelrules/lr_mem.h"          // (OpenHoD level scripts: the running stage's chapter, bh_levelscript.h)
#include "../api/api_ext.h"              // (the game API's sound and mod-store sources: ApiSourcesOn)
#include "../ports/savefile.h"         // (mod stores: a refused save skips the game's writes)
#include "../../dlc.h"                 // (the folder of the installed packages: fork_content_dirs below)
#include "../../crash_context.h"       // (the crash log's last calls: bh::g_entry_notes, set at Boot)
#include "../api/model/model.h"         // (bh_itemext.h's resolvers: the item type table and the save model)
#include "../api/model/model_game.h"
#include "../items/items.h"
#include "../items/items_inv.h"
#include "../items/items_mastery.h"
#include "../scriptenemy/dlccopy.h"    // (copies of DLC enemies on the official modules)
#include "../scriptenemy/modshots.h"   // (a mod's own shot without a module)
#include "../items/items_shots.h"        // (hod.enemy_shot and spawn_shot of a mod's own shot by name)
#include "../slots.h"
#include "../test_keys.h"               // (HOD_TEST_KEYS=1: posted keys for hod.key and the debug panel)
#include "../../online/game/members.h"        // (whose player a remote copy is)
#include "../../online/game/room.h"           // (RoomRole: hod.is_host without a script mod)
#include "../../online/game/modmsg_game.h"    // (hod.net, hod.mirror, hod.stream: values of any kind)
#include "../../online/game/modsync_game.h"   // (hod.net: a mod's messages find the same mod on the other PCs)

#include <filesystem>
#include <system_error>

#include <rex/path_settings.h>

// ---- the proxy sources' build switches (tools/hodproxy/build.cmd's, plus the fork's)
#define HOD_FORK_HOST 1
#define HOD_FEATURE_HUB 1
#define HOD_FEATURE_BEHAVIOUR 1
#define HOD_RETIRED_NATHAN 1
#ifndef HOD_WASM_AOT   // (CMakeLists.txt sets 0 where WAMR is not built: macOS, iOS)
#define HOD_WASM_AOT 1
#endif
#define HOD_CTX_F0 0x160   // (ctxlayout.h: ReXGlue v0.14 has thread_state and detour_frame before f0)

// The register file the proxy sources address by offset (reg(), ctxlayout.h, gamecore.h's lr): checked here
static_assert(offsetof(PPCContext, r3) == 0 && offsetof(PPCContext, r0) == 8 && offsetof(PPCContext, r1) == 0x10 &&
                  offsetof(PPCContext, r2) == 0x18 && offsetof(PPCContext, r4) == 0x20 &&
                  offsetof(PPCContext, r31) == 0xF8,
              "reg(): r3 r0 r1 r2 r4..r31, 8 bytes each");
static_assert(offsetof(PPCContext, lr) == 0x100, "gamecore.h lr(): lr at 0x100");
static_assert(offsetof(PPCContext, ctr) == 0x108, "ctxlayout.h HOD_CTX_CTR");
static_assert(offsetof(PPCContext, f0) == HOD_CTX_F0 && offsetof(PPCContext, f1) == HOD_CTX_F0 + 8 &&
                  offsetof(PPCContext, f3) == HOD_CTX_F0 + 24,
              "ctxlayout.h: f0..f3 8 bytes apart from HOD_CTX_F0");
static_assert(offsetof(PPCContext, fpscr) == 0x144, "collshapes.h CSR(): fpscr at 0x144");

// ---- what hodproxy.cpp defines before its includes
static void logf(const char* fmt, ...) {
  char line[2048];
  va_list a;
  va_start(a, fmt);
  const int n = vsnprintf(line, sizeof line, fmt, a);
  va_end(a);
  if (n < 0) return;
  // (a pointer: the phone's std::format prints a char array to its end, whatever stands after the text)
  REXLOG_INFO("openhod: {}", static_cast<const char*>(line));
}
static wchar_t g_dir[32768];   // (the exe's folder with a trailing backslash: set by Boot)

// What the engine asks of the proxy's file redirects (tools/hodproxy/redirects.h). game_file: the host file the game
// opens for a game data path, a mod's where the mod file layer serves one (files.h): a script's sprites (bh_art.h: the
// hod.debug font too), the menu sprite's frame count (cardicon.h), a mod's sound bank. The rest is for the proxy's
// roster alone, which OpenHoD has no use for (every character is in its table): it stays off.
#define HOD_FEATURE_REDIRECTS 1
namespace redirects {
static bool game_file(const char* rel, std::wstring& host) {
  const std::filesystem::path p = rel ? ::hod::files::GameFile(rel) : std::filesystem::path();
  if (p.empty()) return false;
  host = p.wstring();
  return true;
}
static bool norm(const wchar_t*, std::wstring&) { return false; }
static bool final_of(const std::wstring&, std::wstring&) { return false; }
static bool set_alias(const wchar_t*, const wchar_t*, const char** why, bool = false) {
  if (why) *why = "not on OpenHoD";
  return false;
}
}  // namespace redirects
// The folder of the installed HoD packages, for features.h behaviour_content_dirs (a mod's sprites and sound banks in
// its own package): the runtime's content folder, wherever the save folder is.
static std::vector<std::wstring> fork_content_dirs() { return {harmony::DlcContentFolder().wstring()}; }

// PPCContext starts r3, r0, r1, r2, r4 ... r31 (8 bytes each): checked above
static uint64_t& reg(void* ctx, int n) {
  int i = n == 3 ? 0 : n == 0 ? 1 : n == 1 ? 2 : n == 2 ? 3 : n;
  return ((uint64_t*)ctx)[i];
}
static uint32_t ld32(uint8_t* base, uint32_t a) { return _byteswap_ulong(*(uint32_t*)(::hod::GuestAt(base, a))); }
[[maybe_unused]] static void st32(uint8_t* base, uint32_t a, uint32_t v) { *(uint32_t*)(::hod::GuestAt(base, a)) = _byteswap_ulong(v); }
static bool readable(const void* p, size_t n) {
#if !defined(_WIN32)
  // (the compatibility VirtualQuery reads the process's whole map: too slow here, asked for by every sound and think)
  return p && hod::platform::detail::PagesReadable(p, n);
#else
  MEMORY_BASIC_INFORMATION mbi;
  if (!p || !VirtualQuery(p, &mbi, sizeof mbi) || mbi.State != MEM_COMMIT) return false;
  if (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) return false;
  return (const BYTE*)p + n <= (const BYTE*)mbi.BaseAddress + mbi.RegionSize;
#endif
}
// guest memory the host may read: committed, inside one region (never an access the host would fault on)
static bool gok(uint8_t* base, uint32_t a, uint32_t n, uint32_t align = 4) {
  if (!a || (a & (align - 1)) || uint64_t(a) + n > 0x100000000ull) return false;
  return readable(::hod::GuestAt(base, a), n);
}

// (enemy patrol paths: the proxy's enemypaths.h sets these at its boot when its table is on; OpenHoD answers the
// paths in source (src/hod/levelrules/paths.cpp), so Boot points them there when levelrules::PathsOn())
static int (*g_ep_path_step)(uint8_t* b, uint32_t obj, double speed, bool fly, double* vx, double* vy) = nullptr;
static int (*g_ep_path_has)(uint8_t* b, uint32_t obj) = nullptr;
static int (*g_ep_path_anim)(uint8_t* b, uint32_t obj, int k) = nullptr;
#define BH_ENEMY_PATH_STEP g_ep_path_step   // (hod.enemy_path asks it: bh_game_api.h)

#include "proxy/enemyai/hodai_exe.h"     // (features.h: hodai::shot_arg)
#include "proxy/enemyai/hodai_sound.h"   // (features.h: hodsnd, custom enemies' sound banks)
#include "proxy/hodproxy/collshapes.h"   // (features.h, hub.h: collshapes helpers and fnv64)
#include "bh_charuuid.h"                 // (OpenHoD: host characters by UUID; the vendored HOD_FORK_HOST blocks use it)
#include "proxy/hodproxy/behaviour/bh_charcommand.h"   // (global before features.h takes it in: g_char_commands' rows)
#include "../guestfn.h"                  // (guestfn::Set: charhost's source answers)
#include "bh_charports.h"                // (OpenHoD: charhost's vtable words as source answers; charhost.h fork blocks)
// (its resolvers: the roster's run ids, and the player constructor's ctrl binding: chars/modules_game.cpp)
static int bh_run_of_uuid(const char* text) {
  ::hod::ids::Uuid u;
  uint32_t run = 0;
  return ::hod::ids::Parse(text, &u) && ::hod::chars::Global().Lookup(u, &run) ? (int)run : -1;
}
static int bh_run_of_ctrl(uint32_t ctrl) {
  uint32_t run = 0;
  return ::hod::chars::modules::GlobalHost().BoundOf(ctrl, &run) ? (int)run : -1;
}
static uint32_t bh_run_generation() { return ::hod::chars::Global().Generation(); }
static bool bh_uuid_at_run(int run) {   // (a non-official character holds the run id now, with or without a mod)
  ::hod::ids::Uuid u;
  return run > 0 && !::hod::chars::IsOfficialId((uint32_t)run) && ::hod::chars::Global().UuidOfRun((uint32_t)run, &u);
}
static uint8_t* bh_guest_base() {
  if (uint8_t* base = rex::ppc::GetBoundThread().base) return base;
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().GetVirtualMembase() : nullptr;
}
static bool bh_char_known(int id) {   // (a run id: the roster's, or a record of the table now)
  if (bh_uuid_at_run(id)) return true;
  uint8_t* base = bh_guest_base();
  return base && id > 16 && ::hod::chars::Known(base, (uint32_t)id);
}
static uint32_t bh_current(uint8_t* base) { return ::hod::chars::CurrentId(base); }
static uint32_t bh_select_table(uint8_t* base, uint32_t menu) { return ::hod::chars::select::RowTable(base, menu); }
static uint32_t bh_select_model(uint8_t* base, uint32_t menu, uint32_t row) { return ::hod::chars::select::Model(base, menu, row); }
static uint32_t bh_mastery_row(int run) {
  const uint32_t block = run > 16 ? ::hod::chars::RowBlock((uint32_t)run) : 0;
  return block ? block + ::hod::chars::kRowFieldAt[::hod::chars::kRowMastery].block_off : 0;
}
static size_t bh_mod_characters(bhfork::ModCharacter* out, size_t max) {   // (hod.mod_characters: ids' declarations)
  size_t n = 0;
  for (const auto& d : ::hod::ids::DeclaredCharacters()) {
    if (d.decl.module.kind != ::hod::ids::ModuleDecl::Kind::kTemplate) continue;
    if (n < max) {
      const std::string u = ::hod::ids::Format(d.decl.uuid);
      const std::string v = "C" + ::hod::chars::modules::Tag(d.decl.uuid);
      strncpy_s(out[n].uuid, u.c_str(), _TRUNCATE);
      strncpy_s(out[n].voice, v.c_str(), _TRUNCATE);
    }
    n++;
  }
  return n;
}
#include "bh_itemext.h"   // (OpenHoD: the engine's item calls take a mod's extension item ids; the vendored blocks use it)
#include "bh_drawroom.h"   // (OpenHoD: memory for a mod's next draw, features.h behaviour_art_one)
#include "../ports/solids.h"      // (the hit look goes past attacks that can't hit yet)
#include "../ports/listchain.h"   // (the frame's command lists: draw_room)
#include "../ports/guestroom.h"   // (what is free in the game's range: draw_room)
#include "bh_viewscroll.h"   // (OpenHoD: heldview's scroll for the screen route, features.h behaviour_screen_cam)
// (its resolvers: the live model's item type table and save model, src/hod/items' stores; T-recomp-fork-lua-item-ext)
static bool bh_item_table(uint32_t table[17]) {
  const ::hod::api::model::Model& m = ::hod::api::model::LiveFast();
  uint8_t raw[17 * 4];
  if (!m.mem() || !m.mem()->Read(::hod::items::kTypeTable, raw, sizeof raw)) return false;
  for (int i = 0; i < 17; i++)
    table[i] = uint32_t(raw[4 * i]) << 24 | uint32_t(raw[4 * i + 1]) << 16 | uint32_t(raw[4 * i + 2]) << 8 | raw[4 * i + 3];
  return true;
}
static int bh_item_ext_byte(uint32_t id) {
  const ::hod::api::model::Model& m = ::hod::api::model::LiveFast();
  const ::hod::api::model::SaveView s = ::hod::api::model::SaveOf(m);
  if (!s || !m.On(::hod::api::model::Field::save_inventory)) return -1;
  return ::hod::items::inv::Get(s.addr(), id);
}
static int64_t bh_item_ext_mastery(int character, uint32_t id) {
  const ::hod::api::model::Model& m = ::hod::api::model::LiveFast();
  const ::hod::api::model::SaveView s = ::hod::api::model::SaveOf(m);
  if (!s || !m.On(::hod::api::model::Field::save_mastery) || character < 1 ||
      (character > 16 && !bh_char_known(character)))
    return -1;
  return ::hod::items::mastery::Get(s.addr(), (uint32_t)character, id);
}
static bool bh_item_routed(uint32_t id, uint32_t index) { return ::hod::items::mastery::Routed(id, index); }
#include "bh_values.h"   // (OpenHoD: the item and character values of an api 2 mod)
// (its resolvers: the identity registry and the roster; the names are below features.h)
static bool bh_uuid_out(bool ok, const ::hod::ids::Uuid& u, char out[37]) {
  if (ok) memcpy(out, ::hod::ids::Format(u).c_str(), 37);
  return ok;
}
static bool bh_item_of_uuid(const char* text, uint32_t* id) {
  ::hod::ids::Uuid u;
  return ::hod::ids::Parse(text, &u) && ::hod::ids::IndexOf(::hod::ids::Kind::Item, u, id);
}
static bool bh_uuid_of_item(uint32_t id, char out[37]) {
  ::hod::ids::Uuid u;
  return bh_uuid_out(::hod::ids::UuidOf(::hod::ids::Kind::Item, id, &u), u, out);
}
static bool bh_item_official(uint32_t id) { return ::hod::ids::IsOfficial(::hod::ids::Kind::Item, id); }
static bool bh_uuid_of_char(int id, char out[37]) {
  ::hod::ids::Uuid u;
  if (::hod::chars::IsOfficialId((uint32_t)id))
    return bh_uuid_out(true, ::hod::ids::OfficialUuid(::hod::ids::Kind::Character, (uint32_t)id), out);
  return bh_uuid_out(id > 16 && ::hod::chars::Global().UuidOfRun((uint32_t)id, &u), u, out);
}
static int bh_char_official(const char* text) {
  static const auto* of = [] {   // (each official number's UUID, worked out once)
    auto* m = new std::unordered_map<std::string, int>;
    for (uint32_t i = 1; i <= 16; i++)
      if (::hod::chars::IsOfficialId(i))
        (*m)[::hod::ids::Format(::hod::ids::OfficialUuid(::hod::ids::Kind::Character, i))] = (int)i;
    return m;
  }();
  const auto it = of->find(text);
  return it == of->end() ? 0 : it->second;
}
static bool bh_char_installed(const char* text) {   // (the roster first: it has every character with a run id)
  if (bh_run_of_uuid(text) > 0) return true;
  ::hod::ids::Uuid u;
  if (!::hod::ids::Parse(text, &u)) return false;
  for (const auto& d : ::hod::ids::DeclaredCharacters())
    if (d.decl.uuid == u) return true;
  return false;
}
// hod.stage_uuid(): the UUID of the running stage's chapter, whatever number it has this start
static bool bh_stage_uuid(uint8_t* b, char out[37]) {
  uint32_t chapter = 0;
  ::hod::ids::Uuid u;
  return ::hod::levelrules::mem::StageChapter(b, &chapter) &&
         bh_uuid_out(::hod::ids::UuidOf(::hod::ids::Kind::Chapter, chapter, &u), u, out);
}
// {shot = "<name>"}: what to ask the game's shot list (items/items_shots.h) for a shot line's module by. A module line's: the
// type it is there under, and the key of its file (its built-in id names no one). A slot line's: its built-in type and id;
// the slot's owner is the module line that claimed it, "module <guest path>" (host.cpp RegisterModules)
static bool bh_shot_of(uint8_t* b, uint32_t slot, const char* module, uint32_t* category, uint32_t* id) {
  const int i = module[0] ? -1 : ::hod::slots::IndexOf(slot);
  const std::string owner = module[0] ? module : i < 0 ? "" : ::hod::slots::OwnerOf(i);
  const size_t cut = owner.find_last_of("/\\");
  if (cut == std::string::npos) return false;
  const std::string file = owner.substr(cut + 1);
  if (!::hod::items::shots::KeyOfFile(b, file, category, id)) return false;
  if (module[0]) *id = ::hod::items::shots::KeyFor(file);
  return *id != 0 || !module[0];
}
#include "proxy/hodproxy/behaviour/bh_engine.h"
// A mod's shot without a module (scriptenemy/modshots.h): the path its shot line names, and whose behaviour it has
static bool bh_own_shot(uint8_t* b, uint32_t obj, char* path, const char** tmpl) {
  std::string file;
  if (!::hod::scriptenemy::modshots::Is(b, obj, &file, tmpl)) return false;
  std::snprintf(path, sizeof(bh::EnemyDecl::module), "dll/shot/%s", file.c_str());
  return true;
}
#include "proxy/hodproxy/hub.h"

// ---- base clones' own AI, sprites, gravity and sounds (bh_clonesai.h: the proxy's bcx.h on this TU's helpers; its
// ep_copy_vtable / ep_copy_mode / g_ep_ai_moved are enemypaths.h's, and its g_ep_path_* the ones above)
#include "bh_clonesai.h"
static BcxPPCFunc cai_host_fn(uint32_t addr) {
  auto* rt = REX_RUNTIME();
  if (!rt) return nullptr;
  auto f = rt->FindFunction(addr);
  return f && *f ? reinterpret_cast<BcxPPCFunc>(*f) : nullptr;
}
static const wchar_t* cai_host_dir() { return g_dir; }
static uint32_t cai_stack_limit(void* ctx, uint8_t* base) {
  return rex::ppc::GetStackLimit(*static_cast<PPCContext*>(ctx), base);
}
#define ENEMYPATHS_HOST 1
#include "proxy/hodproxy/features.h"
// Whether a mod's shot is moved by its script in place of its base now (as behaviour_shot_think asks; modshots.h g_by_script)
static bool behaviour_shot_by_script(uint8_t* b, uint32_t obj) {
  AcquireSRWLockShared(&features::g_bh_enemy_lk);
  const int d = features::behaviour_enemy_copy_of(gc::rd(b, obj), nullptr);
  const features::BhShotState* s = d >= 0 ? features::behaviour_shot_map_find(b, obj) : nullptr;
  const bool instead = s && !s->end && (s->mode ? s->mode == 2 : bh::g_enemy_decls[d].instead);
  ReleaseSRWLockShared(&features::g_bh_enemy_lk);
  return instead && !features::behaviour_enemy_mod_off(d);
}

static rex::kernel::TitleRuntime* g_title;   // (set at Boot; the hub's services below use it too)
// ---- an item's and a character's name in the game's language (bh_values.h g_item_name, g_char_name) ----
// UTF-8 text of n bytes into out, cut before a character that doesn't fit. false: no text
static bool bh_name_copy(const char* s, size_t n, char* out, size_t cap) {
  if (!cap) return false;
  if (n >= cap) n = cap - 1;
  size_t i = n;
  while (i && (uint8_t(s[i - 1]) & 0xC0) == 0x80) i--;   // (the last character's first byte is s[i - 1])
  if (i) {
    const uint8_t c = uint8_t(s[i - 1]);
    const size_t need = c < 0x80 ? 1 : c >= 0xF0 ? 4 : c >= 0xE0 ? 3 : 2;
    if (n - (i - 1) < need) n = i - 1;
  }
  memcpy(out, s, n);
  out[n] = 0;
  return n != 0;
}
// The game's text: of an item (its name's text id from 823C8D50), or of a text id. Asked from a handler that may call the
// game now (bh::GameScope): none at a mod's load, or inside another game call. 823DC188 copies a text to a buffer, here
// on the guest stack. Both go through the game's own hooks, so a mod's item_name and text keys answer too.
static bool bh_text_call(bool item, uint32_t value, char* out, size_t cap) {
  bh::ThreadState* t = bh::ts();
  if (!g_title || !t || t->broken || !t->game_ctx || !t->game_base) return false;
  PPCContext& c = *static_cast<PPCContext*>(t->game_ctx);
  uint8_t* b = t->game_base;
  constexpr uint32_t kText = 512, kRoom = kText + 96;   // (the buffer, above a frame of the game's least size)
  const uint32_t r1 = c.r1.u32, limit = rex::ppc::GetStackLimit(c, b);
  if (r1 < 0x4000 || (limit && r1 < limit + 0x3000) || !::hod::behaviour::ProbeGuest(b, r1 - kRoom - 16, kRoom + 16)) return false;
  const DWORD err = GetLastError();
  void* ctx = t->game_ctx;
  t->game_ctx = nullptr;   // (as bh::game_call: no call inside this one)
  uint64_t id = value, r3 = 0;
  bool ok = true;
  if (item) {
    const uint64_t a[1] = {value};
    ok = hub::call(&c, b, 0x823C8D50, a, 1, &id);
  }
  if (ok && ((uint32_t)id & 0xFFFF) != 0xFFFF) {   // (no name: -1, or a table's bits over 0xFFFF)
    const uint64_t old = c.r1.u64;
    const uint32_t sp = (r1 - kRoom) & ~15u, buf = sp + 96;
    st32(b, sp, r1);   // (the back chain)
    c.r1.u64 = sp;
    b[buf] = 0;
    const uint64_t a[3] = {buf, kText, (uint32_t)id};
    ok = hub::call(&c, b, 0x823DC188, a, 3, &r3) && (r3 & 0xFF);
    if (ok) {
      const char* s = (const char*)b + buf;
      ok = bh_name_copy(s, strnlen(s, kText - 1), out, cap);
    }
    c.r1.u64 = old;
  } else {
    ok = false;
  }
  t->game_ctx = ctx;
  SetLastError(err);
  return ok;
}
// bh_drawroom.h: what the title's process heap can still give in small blocks. The game's own code (read 2026-12-23):
// 8265D608 the heap at 0x82939740; +48 its free memory in 16 byte units; +96 its 64 segments (8265B5F0), each with the
// 64 KiB pages it holds back and hasn't committed at +48 (8265B488, 8265B830: a free gives pages back to the segment, never
// to the system, so they don't show as free pages); and it takes new segments from the free pages. Of the free units half
// is counted: they may be in pieces. Read without the heap's lock: a number that is a moment old does no harm here.
static uint64_t bh_heap_room(uint8_t* b, uint64_t pages) {
  constexpr uint32_t kProcessHeap = 0x82939740;
  uint64_t n = pages;
  const uint32_t heap = ld32(b, kProcessHeap);
  if (!heap || !hubcore::block_ok(b, heap, 96 + 64 * 4)) return n;
  n += (uint64_t)ld32(b, heap + 48) * 16 / 2;
  for (uint32_t i = 0; i < 64; i++) {
    const uint32_t seg = ld32(b, heap + 96 + 4 * i);
    if (seg && hubcore::block_ok(b, seg, 52)) n += (uint64_t)ld32(b, seg + 48) << 16;
  }
  return n;
}
// The bytes of a frame's vertex buffers (all of the pool the renderer uses now, 8262CD80: [0x8291DEE4] +68, its buffers
// from +4 to +8, 20 bytes each, the size at +8; four of 2 MiB in the game). 0: not known
static uint64_t bh_vertex_room(uint8_t* b) {
  constexpr uint32_t kRenderer = 0x8291DEE4;
  const uint32_t r = ld32(b, kRenderer);
  const uint32_t pool = r && hubcore::block_ok(b, r, 72) ? ld32(b, r + 68) : 0;
  if (!pool || !hubcore::block_ok(b, pool, 32)) return 0;
  const uint32_t from = ld32(b, pool + 4), to = ld32(b, pool + 8);
  if (!from || to <= from || (to - from) % 20 || !hubcore::block_ok(b, from, to - from)) return 0;
  uint64_t n = 0;
  for (uint32_t at = from; at < to; at += 20) n += ld32(b, at + 8);
  return n;
}
// (the frames are the renderer's, not the scripts' g_frame_no: that is the stage task's and need not go on in a pause, while
//  the same lists are drawn again)
bool bhfork::draw_room(uint8_t* b, uint32_t at) {
  static DrawRoom room;   // (the caller's lock)
  static uint32_t told = ~0u;
  const uint32_t stage = bh::g_stage_gen.load(std::memory_order_relaxed);
  const bool ok = room.Ask(::hod::listchain::Frames(), at, [b] {
    namespace lc = ::hod::listchain;
    const uint64_t pages = ::hod::guestroom::Look().game_pieces;
    return FrameRoom{bh_heap_room(b, pages),
                     DrawRoom::FramePictures(bh_vertex_room(b), lc::ReadyBytes(), pages, lc::kLeavePages + DrawRoom::kFloor),
                     lc::LastVertexBytes()};
  });
  if (!ok && room.full && told != stage) {   // (the mod's own line follows, bh_drawlist.h kDrawsLow)
    told = stage;
    REXLOG_INFO("openhod: drawing: a mod's list ends early: {} mod pictures in this frame, a frame has room for {}, {} of "
                "them the game's own (once a stage)", room.drawn, room.most, room.own);
  }
  return ok;
}
static bool bh_item_name(uint32_t id, char* out, size_t cap) { return bh_text_call(true, id, out, cap); }
// A character's full name: its table record's text id (+668), or the copy of that text the record keeps at +581 (at most
// 62 bytes, its length at +580); a record with no text (the Axe Armor frame): the name its package declares.
static bool bh_char_name(int id, char* out, size_t cap) {
  uint8_t* b = bh_guest_base();
  const int p = b && id > 0 ? ::hod::chars::PositionOf(b, (uint32_t)id) : -1;
  if (p >= 0) {
    const uint32_t rec = ld32(b, ::hod::chars::TableObject(b) + 4) + (uint32_t)p * 808;
    if (!hubcore::block_ok(b, rec, 808)) return false;
    if (b[rec + 580] >= 62 && bh_text_call(false, ld32(b, rec + 668), out, cap)) return true;   // (it may be cut)
    const char* s = (const char*)b + rec + 581;
    if (bh_name_copy(s, strnlen(s, 62), out, cap)) return true;
  }
  ::hod::ids::Uuid u;
  const auto& src = ::hod::chars::select::Src();
  if (::hod::chars::IsOfficialId((uint32_t)id) || !::hod::chars::Global().UuidOfRun((uint32_t)id, &u) || !src.name) return false;
  const std::string n = src.name(u);
  return bh_name_copy(n.data(), n.size(), out, cap);
}
#include "../ports/framestep.h"          // (a script's ticks: exactly one a frame at the 60 setting)
#include "../../online/game/enemywords_game.h"   // (script enemies: what their owners decide)
#include "../../online/game/desync.h"   // (T-api-owner-not-host: R1's owner table, OwnsEnemy)
#include "../../online/game/seedwait_game.h"   // (whether the stage still loads: the mods' messages wait for it)
#include "../../online/game/game.h"     // (online::game)
#include "bh_overlay_layer.h"           // (the overlay layer through the SDK's native overlay: T-recomp-fork-f5-overlay)
#include "bh_levelevents.h"             // (OpenHoD level events for hod.on: room_changed .. gimmick, levelevents.h)
#include "../bossroom/bossroom.h"       // (a boss room's HP bar in the layer: T-recomp-fork-bossroom-bar)
#include "../textkeys.h"                // (the bar's label when it names a text key)
#include "../chars/mech/active.h"       // (mechanic groups: when each is at work)
#include "bh_spawn.h"                   // (OpenHoD hod.spawn_enemy / hod.spawned: src/hod/spawn, T-recomp-fork-spawn-enemy)
#include <rex/module.h>
#include <rex/ui/ui_system.h>

#include "bh_enemyinfo.h"               // (OpenHoD hod.enemy_info: src/hod/grab, T-recomp-fork-enemy-grab step 2)
#include "bh_things.h"                  // (OpenHoD hod.pick_up_hint / hod.break_thing: a level's own things)
#include "bh_stagestart.h"              // (OpenHoD: stage_start when the stage's chapter is known)
#include "bh_survivalend.h"             // (OpenHoD hod.end_survival: src/hod/quitstage)
#include "bh_stageorder.h"              // (OpenHoD hod.switch, hod.switched, hod.copy_blocks ..: src/hod/stageorder)
#include "bh_grab.h"                    // (OpenHoD hod.grab and its family: src/hod/grab, the same row, step 3)
#include "bh_enemybrain.h"              // (script enemies: their Lua and WebAssembly, T-em-script-enemies)
#include "bh_clonescript.h"             // (copies of base-game enemies: their AI in Lua, step 9)

// ---- script enemies (T-em-script-enemies): what their scripts ask the game for
// A sound's number by its name in the game's sound table (hodai_sound.h: the program image's own, never changed), -1: none
static int bh_enemy_sound_id(const char* name) {
  static std::mutex s_mu;
  static std::unordered_map<std::string, int> s_ids;
  std::lock_guard<std::mutex> g(s_mu);
  if (s_ids.empty()) {
    const uint8_t* b = bh_guest_base();
    if (!b) return -1;
    for (uint32_t i = 0; i < hodsnd::kSoundTableN; i++) {
      const char* s = (const char*)b + hodsnd::kSoundTable + i * hodsnd::kSoundTableRec;
      const size_t n = strnlen(s, hodsnd::kSoundTableRec);
      if (n && n < hodsnd::kSoundTableRec) s_ids.emplace(std::string(s, n), (int)i);   // (a name twice: its first)
    }
  }
  const auto it = s_ids.find(name);
  return it == s_ids.end() ? -1 : it->second;
}
// How an enemy's random numbers start (hodai_vm.h SeedSwitch): online from the host's stage seed, once the lobby has it
static int bh_enemy_net(uint8_t* base, uint32_t* stage) {
  if (!::online::game::InRoom()) return hodai::SEED_OFFLINE;
  const uint32_t lobby = ld32(base, hodai::kGameState + hodai::kGameLobby);
  if (!lobby || !hubcore::block_ok(base, lobby, hodai::kLobbySeed + 4) || !base[lobby + hodai::kLobbySeeded]) return hodai::SEED_ONLINE_WAIT;
  *stage = ld32(base, lobby + hodai::kLobbySeed);
  return hodai::SEED_ONLINE;
}
static void bh_enemy_brain_on() {
  bh::EnemyBrainEnv env;
  env.log = [](const char* line) { logf("%s", line); };
  env.read = [](uint32_t package, const std::string& path, std::string* out) { return ::hod::ids::ReadPackageFile(package, path, out); };
  env.sound_id = &bh_enemy_sound_id;
  env.net = &bh_enemy_net;
  env.seeds = &hodexe::seed_switch();
  env.wire = ::online::game::enemywords::Wire();
  env.role = &::online::game::RoomRole;
  ::hod::scriptenemy::SetBrain(new bh::EnemyBrain(env));   // (for the run: brain.h)
  bh::clone_scripts_on(&bh_enemy_sound_id, env.log);
  ::hod::scriptenemy::dlccopy::SetScriptLoader([](const char* record, const std::string& json, std::string* why) { return bh::clone_script_load(record, json, why); });
}

// ---- can_kick (T-recomp-fork-cankick-port): the player modules' TryJumpKick ports (src/hod/chars/cankick/, one in
// each module's own library) ask this after their stock call of ctrl vtable entry 150, by name from the executable's
// exports (cankick_port.h): the engine's answer for that player this update, 0 or 1; -1: none (the stub's stands).
extern "C" __declspec(dllexport) int openhod_can_kick_answer(uint32_t ctrl) {
  return features::behaviour_kick_live(ctrl);
}

// ---- mechanic groups (T-charmods-mix-mechanics): Charlotte's state 39 writes 37 to ctrl+572 itself when she lands. Her
// port (src/hod/chars/mech/, in her module's own library) asks this first: the host slot of a borrowed 37, else 37.
extern "C" __declspec(dllexport) int openhod_borrow_state(uint8_t* base, uint32_t ctrl, int st) {
  return features::charhost_written_state(base, ctrl, st);
}
// Ctrl vtable entry 266 for the character's groups (bhfork::g_char_active, asked by modules_game.cpp): the player's state
// as each group's donor numbers it. 1-36 are the same in every module; a script slot counts only when it holds a state
// borrowed from that donor.
static bool bh_char_active(int run, uint8_t* base, uint32_t ctrl, uint32_t bits) {
  const ::charhost::Template* t = bh::seat_ok(run) ? bh::char_seat_template(run) : nullptr;
  uint8_t groups[bh::kMaxCharMech];
  const int n = t ? bh::char_mechanics(run, groups, bh::kMaxCharMech) : 0;
  if (n <= 0) return false;
  bh::CharBorrow moves[bh::kMaxCharBorrows];
  const int nmoves = bh::char_borrows(run, moves, bh::kMaxCharBorrows);
  const int state = (int)gc::get(base, gc::F::player_ctrl_state, ctrl);
  for (int i = 0; i < n; i++) {
    if (groups[i] >= ::charhost::kNumGroups) continue;
    const ::charhost::Group& g = ::charhost::kGroups[groups[i]];
    int donor_state = state <= 36 ? state : 0;
    for (int k = 0; k < nmoves; k++)
      if (t->slots[moves[k].slot] == state && !strcmp(::charhost::kTemplates[moves[k].donor].name, g.donor))
        donor_state = moves[k].state;
    if (hod::chars::mech::GroupActive(g.donor, g.name, bits, donor_state)) return true;
  }
  return false;
}

// ---- the overlay layer (T-recomp-fork-f5-overlay): hod.overlay's list (ovl_list.h) and the script debug panel
// (bh_panel.h) drawn by the SDK's native overlay (IUISystem v9 SetLayerProvider) instead of the proxy's present hook.
// The snapshots are taken here (the engine's statics live in this unit); bh_overlay_layer.cpp makes the quads.
static bool overlay_cam_source(ovl::Cam* out) {   // (ovl_list.h present_cam's fallback, as the proxy's overlay_cam)
  return features::behaviour_overlay_cam(bh::g_game_base.load(std::memory_order_relaxed), out);
}
static void overlay_provide(rex::ui::LayerFrame& frame) {
  static_assert(sizeof(ovl::Text) == sizeof(bh::PanelText) && ovl::kLines == bh::kPanelLines &&
                    ovl::kCols == bh::kPanelCols, "the panel's text and the overlay's are the same layout");
  static ovl::List l;   // (UI thread only: one frame at a time)
  static ovl::Text t;
  ovl::g_layer_live.store(GetTickCount64(), std::memory_order_relaxed);   // (hod.overlay.ready: the layer draws)
  const bool layer = ovl::snapshot(&l);
  const bool panel = bh::panel_snapshot(reinterpret_cast<bh::PanelText*>(&t));
  ovl::Cam cam{};
  const bool have_cam = layer && ovl::present_cam(&cam);
  hod::behaviour::overlay::Input in;
  in.list = layer ? &l : nullptr;
  in.cam = have_cam ? &cam : nullptr;
  in.panel = panel ? &t : nullptr;
  in.styles = ovl::styles();
  // a boss room's HP bar (bossroom.h): its label a text key's English string (the layer's fonts are ASCII), else the
  // label as written; looked up again only when another room's bar shows
  hod::behaviour::overlay::Bar bar;
  hod::bossroom::Bar b{};
  static const char* bar_src;
  static std::string bar_text;
  if (hod::bossroom::BarNow(&b)) {
    if (b.label != bar_src) {
      bar_src = b.label;
      bar_text = b.literal || !b.label[0] ? std::string() : ::hod::textkeys::TextOfKey(b.label, ::hod::textkeys::kEn);
      if (bar_text.empty()) bar_text = b.label;
    }
    bar.frac = b.frac, bar.label = bar_text.c_str();
    in.bar = &bar;
  }
  const hod::behaviour::overlay::Output o = hod::behaviour::overlay::Build(in, frame);
  if (o.picture_w > 0 && o.picture_h > 0) ovl::g_bb_w.store(o.picture_w), ovl::g_bb_h.store(o.picture_h);
  static bool full_logged;
  if (o.atlas_full && !full_logged) {
    full_logged = true;
    logf("overlay: this frame's texts need more glyphs than the layer's atlas holds: not drawn (sizes too big?)");
  }
}
// Boot (behaviour mods loaded, or a boss room with the HP bar): the layer on unless HOD_OVERLAY=0, its text styles
// from HOD_OVERLAY_STYLE
static void overlay_boot() {
  wchar_t v[8];
  const DWORD n = GetEnvironmentVariableW(L"HOD_OVERLAY", v, 8);
  if (n == 1 && v[0] == L'0') {
    logf("overlay: off (HOD_OVERLAY=0)");
    return;
  }
  auto* ui = REX_INTERFACE(rex::ui::IUISystem);
  if (!ui) {
    logf("overlay: off (no UI system: headless)");
    return;
  }
  {
    static char sv[512];
    const DWORD k = GetEnvironmentVariableA("HOD_OVERLAY_STYLE", sv, sizeof sv);
    int bad = 0;
    ovl::set_styles(k && k < sizeof sv ? sv : "", &bad);
    const ovl::Style* st = ovl::styles();
    logf("overlay: text styles panel %s %d%%, collision %s %d%%, ai %s %d%%%s", st[0].face, st[0].pct, st[1].face,
         st[1].pct, st[2].face, st[2].pct, bad ? " (HOD_OVERLAY_STYLE: some parts not understood, left at their defaults)" : "");
  }
  ovl::g_cam_source.store(&overlay_cam_source);
  ui->SetLayerProvider(&overlay_provide);
  logf("overlay: on (the script debug panel, hod.overlay's draws and the boss rooms' HP bar are drawn by the SDK's "
       "native overlay)");
}
static void overlay_off() {
  if (auto* ui = REX_INTERFACE(rex::ui::IUISystem)) ui->SetLayerProvider(nullptr);
}

// T-api-owner-not-host: who decides for an enemy (enemysync.h g_owner_fn: hod.owns and the scripted-enemy position
// record), from R1's owner table; -1 (not known) leaves it to the session's host, as on the proxy
static int bh_owner_of(uint32_t id) { return id < 0xFFFF ? online::game::desync::OwnsEnemy((uint16_t)id) : -1; }

// ---- the source hooks (gen_bh_hooks.py) and the hub's lookup of them
#include "bh_hooks_gen.inc"

// the base classes' think and first-update hooks (clonesai_gen.inc, gen_clonesai.py) and their originals: the
// generated __imp__sub_<address>, or the port in source a class's think has (HOD_CAI_HOOK_PORT: openhod_fs_sub_*)
#define HOD_CAI_HOOK_AS(addr, role, orig)                                                                 \
  REX_EXTERN(orig);                                                                                       \
  REX_HOOK_RAW(sub_##addr) { cai_wrap(role, 0x##addr##u, &ctx, base, reinterpret_cast<BcxPPCFunc>(&orig)); }
#define HOD_CAI_HOOK(addr, role) HOD_CAI_HOOK_AS(addr, role, __imp__sub_##addr)
#define HOD_CAI_HOOK_PORT(addr, role) HOD_CAI_HOOK_AS(addr, role, openhod_fs_sub_##addr)
#include "clonesai_gen.inc"
#undef HOD_CAI_HOOK
#undef HOD_CAI_HOOK_PORT
struct CaiImp {
  uint32_t guest;
  BcxPPCFunc fn;
};
static const CaiImp kCaiImps[] = {
#define HOD_CAI_HOOK(addr, role) {0x##addr##u, reinterpret_cast<BcxPPCFunc>(&__imp__sub_##addr)},
#define HOD_CAI_HOOK_PORT(addr, role) {0x##addr##u, reinterpret_cast<BcxPPCFunc>(&openhod_fs_sub_##addr)},
#include "clonesai_gen.inc"
#undef HOD_CAI_HOOK
#undef HOD_CAI_HOOK_PORT
};
static BcxPPCFunc cai_imp(uint32_t addr) {
  for (const auto& i : kCaiImps)
    if (i.guest == addr) return i.fn;
  return nullptr;
}
namespace hub {
const ForkHook* fork_hook(uint32_t guest) {   // (declared static in hub.h)
  for (const auto& h : kBhForkHooks)
    if (h.guest == guest) return &h;
  return nullptr;
}
// The hub features OpenHoD answers in the game's own code (src/hod/levelrules: LEVEL_EDITOR_FORK_SOURCE.md §2c): the
// hub leaves them out of HOD_FEATURES and their rows out of its table (Boot)
bool fork_in_source(const char* id) {   // (declared static in hub.h)
  return !strcmp(id, "boss-rules") || !strcmp(id, "enemy-paths") || !strcmp(id, "gimmick-tags") ||
         !strcmp(id, "dlc-module-reuse") ||   // (the SDK's LoadUserModule shares the module: no proxy rewrite)
         !strcmp(id, "boss-rooms");           // (src/hod/bossroom: the proxy has no boss rooms)
}
}  // namespace hub

// ---- the stage task (stage vtable 0x821E9E34; FAST_PLAY.md: enter sub_82479490, leave 82479568, update 82479620):
// behaviour's first game events, as hodproxy.cpp h_stage_enter / h_stage_leave / h_stage_update. The game's own enter
// first (the stage loads in the task's next updates), the end before the game's leave (the stage's objects still
// there). Outermost (order -1000): the proxy ran them around the hub. OpenHoD's own stage hooks (bus: F4's base
// clones and boss rooms) are inside the game's function, so they run where the game's function runs.
// OpenHoD level scripts (bh_levelscript.h): the running stage's chapter, -1 when not readable
static int32_t bh_stage_chapter(uint8_t* b) {
  uint32_t ch = 0;
  return ::hod::levelrules::mem::StageChapter(b, &ch) && ch <= 0xFFFFFF ? static_cast<int32_t>(ch) : -1;
}
static void bh_stage_enter(const hub::Next& next, void* c, uint8_t* b) {
  bh::store_release();   // (a replay's stage that was never left)
  next(c, b);
  bhbox::sizes_clear();   // (hod.enemy_info: the last stage's handles may come again)
  bh::lev_clear();
  bh::switched_clear();
  bh::grab_clear();
  bh::stage_enter(b);
}
// The stage start sub_82593438: the stage manager's chapter is this stage's from here on (bh_stagestart.h)
static void bh_stage_chosen(const hub::Next& next, void* c, uint8_t* b) {
  next(c, b);
  features::behaviour_role_ask(c, b, true);   // (hod.is_host in stage_start and the loading stage's spawns: this stage's role)
  ::online::game::modmsg::StageBegan(::online::game::desync::StageSeed());   // (before the scripts' stage_start: they may send)
  bh::stage_chosen(bh_stage_chapter(b));
}
static void bh_stage_leave(const hub::Next& next, void* c, uint8_t* b) {
  bh::grab_stage_end();   // (grab_end "stage_end" if not told yet, before stage_end's handlers)
  bh::ev_stage_end();
  ::online::game::modmsg::StageLeft();
  bh::store_release();   // (after a replay: its stage_end handlers may write too)
  bh::lev_clear();
  bh::switched_clear();
  next(c, b);
}
static void bh_stage_update(const hub::Next& next, void* c, uint8_t* b) {
  static volatile LONG s_first = 0;
  if (!InterlockedExchange(&s_first, 1)) logf("behaviour: first stage task update (thread %lu)", (unsigned long)GetCurrentThreadId());
  bhbox::frame_mark();   // (hod.enemy_info: the shapes registered from here on are a new frame's)
  bh::ev_frame_mark();
  bh::grab_stage_closing(b, static_cast<PPCContext*>(c)->r3.u32);   // (grab_end "stage_end", while the objects are there)
  next(c, b);
  bh::lev_drain();   // (the level events this update raised: levelevents' StageTick / Clear run inside it)
  bh::switched_drain();   // (a named lever or plate changed: the stage orders' drain runs inside it)
  bh::grab_deliver();   // (hod.grab's events: its drain runs inside it too)
}
static const hub::Spec kStageSpecs[] = {
    {"behaviour", 0x82479490, 0, 0, -1000, &bh_stage_enter, "stage enter"},
    {"behaviour", 0x82479568, 0, 0, -1000, &bh_stage_leave, "stage leave"},
    {"behaviour", 0x82479620, 0, 0, -1000, &bh_stage_update, "stage update"},
    {"behaviour", 0x82593438, 0, 0, -1000, &bh_stage_chosen, "stage start"},
};

// ---- the hub's services
static hub::Fn bh_get(void*, uint32_t guest) {
  if (!g_title) return nullptr;
  auto f = g_title->FindFunction(guest);
  // (a function charhost answers in source, bh_charports.h: the engine's own call runs its code, as a call of the stock
  //  address did on the proxy, never the answer: a thunk's "run the stock function" must not come back to itself)
  void* fn = f && *f ? bhports::unwrap(guest, reinterpret_cast<void*>(*f)) : nullptr;
  return reinterpret_cast<hub::Fn>(fn);
}
// (modules lie anywhere: a function is one the title's table has)
static bool bh_hub_runs(uint32_t guest) { return guest && bh_get(nullptr, guest) != nullptr; }
// The module of a handle word (bh_enemies.h LoadedModule)
static bool bh_module_of(uint8_t* b, uint32_t hmodule, bh::LoadedModule* out) {
  ::hod::moduleof::Module m;
  // (the handle is a guest pointer to the loader's entry of the module, X_LDR_DATA_TABLE_ENTRY: 0x64 bytes)
  if (!hubcore::block_ok(b, hmodule, 0x64) ||
      !::hod::moduleof::OfHandle(b + hmodule, &m))
    return false;
  *out = {};
  out->base = m.base, out->size = m.size, out->fixed = m.fixed;
  if (m.path.size() < sizeof out->path) memcpy(out->path, m.path.data(), m.path.size());   // (a longer one no line names)
  return true;
}
// ---- charhost's source answers (bh_charports.h): the resolvers and the one answer every routed function gets
static void* bh_port_find(uint32_t fn) {
  if (!g_title) return nullptr;
  auto f = g_title->FindFunction(fn);
  return f && *f ? reinterpret_cast<void*>(*f) : nullptr;
}
static bool bh_port_set(uint32_t fn, void* f) {
  auto* runtime = REX_RUNTIME();
  if (!runtime || !f) return false;
  // (guestfn.h: for calls from the exe too, and so that bh_port_find sees it: bhports::routed)
  return hod::guestfn::Set(*runtime, fn, reinterpret_cast<::PPCFunc*>(f));
}
// The called address is ctx.ctr: the game reaches these functions through a vtable word (bctrl sets ctr), and the
// fork's host calls of a function found by its address set it too (bh_guestcall.h CallGuest's guest; the engine's own
// calls take the original through bh_get). The engine's calls (Ours) run its thunk, every other call the function's code.
extern "C" REX_FUNC(openhod_charport_answer) {
  const uint32_t fn = ctx.ctr.u32;
  if (void* run = bhports::pick(base, fn, ctx.r3.u32)) {
    reinterpret_cast<::PPCFunc*>(run)(ctx, base);
    return;
  }
  static std::atomic<uint32_t> s_said{0};   // (cannot happen: every routed address has its route; once per address)
  if (s_said.exchange(fn) != fn)
    REXLOG_ERROR("openhod: charhost answer reached with ctr {:08X}, no route there: the call returns at once", fn);
}
static uint32_t bh_alloc_thunk(void*, hub::Fn fn, uint32_t) {
  if (!g_title || !fn) return 0;
  auto g = g_title->AllocateThunk(reinterpret_cast<::PPCFunc*>(fn));
  return g ? *g : 0;
}

// A guest call from a handler, on its own thread and context (bh_guestcall.h)
static bool bh_call_guest(void* c, uint8_t* base, uint32_t guest, const uint64_t* args, int n, uint64_t* r3,
                          const double* f1_in, double* f1_out, const double* f2_in, const hub::FrameByte* frame,
                          int nframe) {
  static_assert(sizeof(hub::FrameByte) == sizeof(hod::behaviour::CallByte), "the same frame byte layout");
  return hod::behaviour::CallGuest(*static_cast<PPCContext*>(c), base, bh_get(nullptr, guest), args, n, r3, f1_in,
                                   f1_out, f2_in, reinterpret_cast<const hod::behaviour::CallByte*>(frame), nframe, guest);
}
static bool bh_hub_call(void* c, uint8_t* base, uint32_t guest, const uint64_t* args, int n, uint64_t* r3,
                        const double* f1_in, double* f1_out) {
  return bh_call_guest(c, base, guest, args, n, r3, f1_in, f1_out, nullptr, nullptr, 0);
}
static bool bh_hub_call_ex(void* c, uint8_t* base, uint32_t guest, const uint64_t* args, int n, uint64_t* r3,
                           const double* f1_in, const double* f2_in, const hub::FrameByte* frame, int nframe) {
  return bh_call_guest(c, base, guest, args, n, r3, f1_in, nullptr, f2_in, frame, nframe);
}
// The game's own heap (hodproxy.cpp hub_alloc: the heap at kHeapHolder +0x2C, allocator sub_825FC4B0; both from
// bcxclasses.h)
static_assert(kHeapHolder == 0x828F5778 && kFnAlloc == 0x825FC4B0, "the game's heap and allocator");
static uint32_t bh_hub_alloc(void* c, uint8_t* base, uint32_t bytes) {
  uint32_t heap = gok(base, kHeapHolder, 0x30) ? ld32(base, kHeapHolder + 0x2C) : 0;
  uint64_t a[3] = {heap, bytes, 0}, r = 0;
  if (!heap || !bh_hub_call(c, base, kFnAlloc, a, 3, &r, nullptr, nullptr) || !r) return 0;
  if (!gok(base, (uint32_t)r, bytes)) return hub::kRefused;   // (memory it can't use: not asked again)
  return (uint32_t)r;
}

namespace hod::behaviour {

namespace {
std::once_flag g_boot_once;
int g_mods = 0;

// The other PCs learn which mod each of our message tags is (online/game/modsync.h). A mod without a `mod_uuid` line goes by its
// id: a `uuid` line is there only with mod saves on. A mod that didn't load hears nothing, so it isn't listed;
// a level script is, though it sleeps until a stage of its chapter.
void TellOnlineOurMods() {
  std::vector<::online::game::modsync::Mod> mods;
  for (int i = 0; i < bh::g_nmods; i++) {
    const bh::LoadedMod* lm = bh::g_mods[i];
    if (!bh::mod_here(lm)) continue;
    ::online::game::modsync::Mod m;
    m.tag = static_cast<uint16_t>(bh::net_mod_tag(lm->mod));
    m.id = lm->mod.id;
    for (int k = 0; k < lm->mod.nchars; k++) m.layouts.push_back(lm->mod.chars[k].layout_full);
    if (::hod::ids::Uuid u; lm->mod.own_uuid && ::hod::ids::Parse(lm->mod.uuid, &u)) std::copy(u.b, u.b + 16, m.uuid.begin());
    mods.push_back(std::move(m));
  }
  ::online::game::modsync::SetOurMods(std::move(mods));
}

// --- what the mods send, of any size (online/game/modmsg.h) ---
constexpr uint32_t kPlayerMember = 2360, kPlayerNet = 2352;  // a player's member id and 1 local / 2 remote (members.h)
constexpr uint32_t kPlayerEvents = 2552;                     // its spawn events that wait for the next packet: begin, end

uint32_t MemberOf(uint32_t guest) {  // (the address of the member whose player this is; 0: not known)
  uint8_t* base = bh_guest_base();
  if (!base || !guest) return 0;
  const uint8_t id = static_cast<uint8_t>(ld32(base, guest + kPlayerMember));
  ::online::game::members::Member m;
  if (!::online::game::members::ById(id, &m) && !(::online::game::members::Refresh() && ::online::game::members::ById(id, &m)))
    return 0;
  return m.vaddr;
}

uint32_t PlayerOf(uint32_t vaddr) {  // (a member's player in this stage, as this PC has it; 0: none)
  ::online::game::members::Member m;
  uint8_t* base = bh_guest_base();
  if (!base || !::online::game::members::ByVaddr(vaddr, &m) || m.local) return 0;
  uint32_t guests[bh::kMaxPlayers];
  int n = 0;
  AcquireSRWLockShared(&bh::g_players_lk);
  for (const bh::PlayerSlot& p : bh::g_players)
    if (p.guest) guests[n++] = p.guest;
  ReleaseSRWLockShared(&bh::g_players_lk);
  for (int i = 0; i < n; i++)
    if (ld32(base, guests[i] + kPlayerNet) == 2 &&
        static_cast<uint8_t>(ld32(base, guests[i] + kPlayerMember)) == m.id)
      return guests[i];
  return 0;
}

void NetValuesOn() {
  namespace mm = ::online::game::modmsg;
  bh::g_net_data_send = [](uint32_t tag, const char* name, size_t n, const uint8_t* data, size_t size) {
    return mm::SendText(static_cast<uint16_t>(tag), name, n, data, size);
  };
  bh::g_net_value_send = [](uint32_t tag, uint32_t number, const uint8_t* data, size_t size) {
    return mm::SendValue(static_cast<uint16_t>(tag), number, data, size);
  };
  bh::g_net_back = [](uint32_t tag) { return mm::Back(static_cast<uint16_t>(tag)); };
  mm::SetValueReader([](const std::vector<uint8_t>& value) -> mm::Kept { return bh::nv_got(value); });
  bh::g_net_value_get = [](uint32_t guest, uint32_t number) {
    const uint32_t member = MemberOf(guest);
    return std::static_pointer_cast<const bh::NvGot>(member ? mm::Value(member, number) : nullptr);
  };
  bh::g_net_same_layout = [](uint32_t guest, uint32_t tag, uint64_t layout) {
    const uint32_t member = MemberOf(guest);
    return member && ::online::game::modsync::SameLayout(member, static_cast<uint16_t>(tag), layout);
  };
  bh::g_net_waiting = [](uint32_t guest) {
    uint8_t* base = bh_guest_base();
    if (!base || !guest) return 0;
    const uint32_t begin = ld32(base, guest + kPlayerEvents), end = ld32(base, guest + kPlayerEvents + 4);
    return end > begin ? static_cast<int>((end - begin) / 20) : 0;
  };
  bh::g_net_tick = [] { mm::Tick(::online::game::seedwait::LoaderState() == 11); };   // (11: play; before it the stage loads)
  bh::g_net_next = [] {
    return mm::Next([](uint32_t from, const mm::Message& m) {
      const uint32_t player = PlayerOf(from);
      if (!player) return mm::Taken::kLater;
      if (!bh::ev_net_data(player, m.tag, m.name.data(), m.name.size(), bh::NvBytes(m.value)))
        logf("behaviour: net: a damaged message '%s' from another PC: left out", m.name.c_str());
      return mm::Taken::kDone;
    });
  };
}
}  // namespace

int HookCount() { return static_cast<int>(sizeof kBhForkHooks / sizeof kBhForkHooks[0]); }
bool CollisionLockFor(double wait_ms) { return hubcore::lock_for(hubcore::g_collision, wait_ms); }
void CollisionUnlock() { hubcore::unlock(hubcore::g_collision); }
bool CollisionHeldHere() { return hubcore::g_collision.owner == GetCurrentThreadId(); }
int ModCount() { return g_mods; }
void HoldStores() { bh::store_hold(); }
void StoresOffForScratch() {
  // (bh_store.h's store_resolve: resolved + late_off is its "stores off" state, checked by every load, write and new-save
  // path; the lock worker's store.lock is only a lock, no save data)
  bh::g_store.resolved = true;
  bh::g_store.late_off = true;
  logf("store: --play.save=scratch: mod save data off for this start (the player's stores stay as they are)");
}

int FillPureShapes(collshapes::Set& kinds) {
  auto tops = [](const char* mod, const char* pure, int t[16]) -> const char* { return bh::pure_cell_tops(mod, pure, t); };
  return collshapes::fill_pure(kinds, tops, [](const char* line) { logf("%s", line); });
}

// Mod save data (bh_store.h) on OpenHoD: the proxy finds the game's save folder from --user_data_root or its folder in
// Documents, but this build's is the runtime's user root, which its settings choose (harmony.save_location,
// [app] user_root; harmonyrecomp_app.h ApplyStorageLocations) and which the Mod Loader does not pass on the command
// line. And a refused save (savefile.h) has the ported write skip the file while the game is told it was done: the
// stores' commit follows the game's write, so it is not made then (nor after a write that failed). An unknown or too long root leaves it empty:
// the stores go off at the first load ("the game's save folder is unknown"), never another folder.
static wchar_t g_save_root[1100];
static bool StoresSaveSkipped() { return ::hod::savefile::Refused() || ::hod::savefile::WriteFailed(); }
static void StoresHostOn() {
  std::error_code ec;
  const std::filesystem::path given = REX_PATHS().user_root.Get();
  std::filesystem::path root = given.empty() ? given : std::filesystem::absolute(given, ec);
  if (ec) root.clear();
  const std::wstring w = root.lexically_normal().wstring();
  g_save_root[0] = 0;
  if (!w.empty() && w.size() < sizeof g_save_root / sizeof g_save_root[0]) wcscpy_s(g_save_root, w.c_str());
  bh::g_store.host_save_root = g_save_root;
  bh::g_store.host_save_skipped = &StoresSaveSkipped;
}

void Boot(rex::kernel::TitleRuntime& title, const std::wstring& exe_dir) {
  bool again = true;
  std::call_once(g_boot_once, [&] {
    again = false;
    g_title = &title;
    wcsncpy_s(g_dir, exe_dir.c_str(), _TRUNCATE);
    const size_t len = wcslen(g_dir);
    if (len && g_dir[len - 1] != L'\\' && len + 1 < sizeof g_dir / sizeof g_dir[0]) wcscat_s(g_dir, L"\\");
    if (::hod::levelrules::PathsOn())   // (levelrules::Boot ran first: host.cpp)
      g_ep_path_step = &::hod::levelrules::PathStep, g_ep_path_has = &::hod::levelrules::PathHas,
      g_ep_path_anim = &::hod::levelrules::PathAnim, g_ep_ai_moved = &::hod::levelrules::PathAiMoved,
      ::hod::scriptenemy::dlccopy::SetPaths(&::hod::levelrules::DllPathStep, &::hod::levelrules::DllPathHas, &::hod::levelrules::DllPathAnim);
    bhfork::g_run_of_uuid = &bh_run_of_uuid, bhfork::g_run_of_ctrl = &bh_run_of_ctrl;   // (before the mods load)
    bhfork::g_run_generation = &bh_run_generation, bhfork::g_uuid_at_run = &bh_uuid_at_run;
    bhfork::g_char_known = &bh_char_known, bhfork::g_current = &bh_current, bhfork::g_mastery_row = &bh_mastery_row;
    bhfork::g_char_caps = &features::charhost_caps;   // (capability bits, answered by modules_game.cpp)
    bhfork::g_cast_ask = &features::charhost_cast_ask;   // (entry 112 of a character with casts of others: the same)
    bhfork::g_char_commands = &features::charhost_commands;   // (weapon skills and arts of others: commands_game.cpp)
    bhfork::g_player_gone = &features::charhost_player_gone;
    ::hod::items::hellfire::g_dark_magic = [](uint32_t id) { return features::charhost_has_group(static_cast<int>(id), "alucard", "dark_magic"); };
    ::hod::items::souldrop::g_souls = [](uint32_t id) { return features::charhost_has_group(static_cast<int>(id), "soma", "souls"); };
    bhfork::g_char_active = &bh_char_active;          // (which of them are at work now: the same)
    bhfork::g_char_kick = &openhod_can_kick_answer;   // (can_kick on a template image's TryJumpKick: the same)
    bhfork::g_select_table = &bh_select_table, bhfork::g_select_model = &bh_select_model;
    bhfork::g_mod_characters = &bh_mod_characters;   // (the ids Arm ran first: harmonyrecomp_app.h)
    bhports::g_find = &bh_port_find, bhports::g_set = &bh_port_set;   // (charhost's words as source answers)
    bhports::g_on_forget = &features::chg::fork_words_forget;
    bhports::g_answer = reinterpret_cast<void*>(&openhod_charport_answer);
    bh::g_entry_notes = {&harmony::crashctx::Begin, &harmony::crashctx::End};   // (each outermost mod entry, before the mods load)
    bhfork::g_item_table = &bh_item_table, bhfork::g_item_ext_byte = &bh_item_ext_byte;   // (bh_itemext.h)
    bhfork::g_item_ext_mastery = &bh_item_ext_mastery, bhfork::g_item_routed = &bh_item_routed;
    bhfork::g_item_of_uuid = &bh_item_of_uuid, bhfork::g_uuid_of_item = &bh_uuid_of_item;   // (bh_values.h)
    bhfork::g_item_official = &bh_item_official, bhfork::g_uuid_of_char = &bh_uuid_of_char;
    bhfork::g_char_official = &bh_char_official, bhfork::g_char_installed = &bh_char_installed;
    bhfork::g_item_name = &bh_item_name, bhfork::g_char_name = &bh_char_name;
    bhfork::g_stage_uuid = &bh_stage_uuid, bhfork::g_shot_of = &bh_shot_of;
    bh::g_module_of = &bh_module_of;   // (an enemy's or shot's module by its handle: moduleof.h)
    bh::g_own_shot = &bh_own_shot;
    ::hod::scriptenemy::modshots::g_by_script = &behaviour_shot_by_script;
    bh::g_copy_of = [](uint32_t object, char path[sizeof bh::EnemyDecl::module], uint32_t* vtable) {   // (scriptenemy/dlccopy.h)
      std::string at;
      if (!::hod::scriptenemy::dlccopy::Of(object, &at, vtable) || at.size() >= sizeof bh::EnemyDecl::module) return false;
      memset(path, 0, sizeof bh::EnemyDecl::module);
      memcpy(path, at.data(), at.size());
      return true;
    };
    bh::g_text_key_id = [](const char* mod, const char* key, size_t n) {   // (hod.text: bh_values_api.h)
      return ::hod::textkeys::IdOf(mod, std::string(key, n));
    };
    features::g_bh_no_target = &::hod::scriptenemy::IsObject;
    bh::g_text_of_mod = [](const char* mod, uint32_t id) { return ::hod::textkeys::IsOf(mod, id); };
    if (::hod::softpad::On()) {   // (before any script runs: the engine's own XInput look-up is then never made)
      bh::g_dv_pad = [](DWORD slot, bh::DvPadState* st) -> DWORD {
        return ::hod::softpad::ButtonsOf(slot, &st->buttons) ? 0u : 1167u;   // ERROR_DEVICE_NOT_CONNECTED
      };
      bh::g_dv_xinput.store(1, std::memory_order_release);
    }
#ifndef _WIN32
    else {   // (no XInput here: the pads the game itself reads, all of them for each slot; padlook.h)
      bh::g_dv_pad = [](DWORD, bh::DvPadState* st) -> DWORD {
        return ::hod::padlook::Pads().Buttons(::hod::padlook::Now(), &st->buttons) ? 0u : 1167u;
      };
      bh::g_dv_xinput.store(1, std::memory_order_release);
    }
#endif
#if defined(__ANDROID__)
    // (hod.key's keyboard: the keys on the phone's screen, touchpad/keys.h. The game is always "in front" here: the app lets go
    // of them when it no longer is)
    bh::g_dv_async = [](int vk) -> SHORT { return ::hod::touchpad::ScreenKeys().Look(vk); };
    bh::g_dv_fore = []() -> HWND { return reinterpret_cast<HWND>(&bh::g_dv_user32); };
    bh::g_dv_pid = [](HWND, LPDWORD pid) -> DWORD { *pid = GetCurrentProcessId(); return 1; };
    bh::g_dv_user32.store(1, std::memory_order_release);
    ::hod::touchpad::g_key_code.store(&bh::dv_key_code, std::memory_order_release);
#elif !defined(_WIN32)
    // (hod.key's keyboard on Linux: the keys of the game's own window, windowkeys.h. "In front" is always true here too: only the
    // window in front hears keys, and they are let go of when it no longer is)
    bh::g_dv_async = [](int vk) -> SHORT { return ::hod::windowkeys::Window().Look(vk); };
    bh::g_dv_fore = []() -> HWND { return reinterpret_cast<HWND>(&bh::g_dv_user32); };
    bh::g_dv_pid = [](HWND, LPDWORD pid) -> DWORD { *pid = GetCurrentProcessId(); return 1; };
    bh::g_dv_user32.store(1, std::memory_order_release);
#endif
    if (::hod::TestKeysWanted()) bh::g_dv_test_key.store(&::hod::TestKeyDown, std::memory_order_release);
    StoresHostOn();   // (mod stores: OpenHoD's save root and refused-save writes, before the mods and stores.txt load)
    bh::boot([](const char* line) { logf("%s", line); });   // (HOD_BEHAVIOUR unset: returns at once)
    g_mods = bh::g_nmods;
    bh_enemy_brain_on();   // (script enemies: with or without mods)
    TellOnlineOurMods();
    NetValuesOn();
    bh::g_net_sent = [](uint32_t tag) { ::online::game::modsync::OnModSend(static_cast<uint16_t>(tag)); };
    bh::g_frames_fn.store(&::hod::framestep::Frames, std::memory_order_release);   // (sequence_ticks, features.h)
    features::esync::g_owner_fn.store(&bh_owner_of, std::memory_order_release);   // (enemysync.h: the R1 owner)
    ::hod::solids::g_look_pass.store(&features::behaviour_look_pass, std::memory_order_release);
    // (the hub's table: features.h's rows, then the stage task's three)
    static std::vector<hub::Spec> specs;
    for (const hub::Spec& s : features::kSpecs)
      if (!s.feature || !hub::fork_in_source(s.feature)) specs.push_back(s);
    specs.insert(specs.end(), std::begin(kStageSpecs), std::end(kStageSpecs));
    hub::boot(&bh_get, nullptr, nullptr, specs.data(), (int)specs.size(),
              hub::Services{&bh_hub_call, &bh_hub_alloc, &bh_hub_call_ex, &bh_hub_runs}, features::kThunks,
              (int)(sizeof features::kThunks / sizeof features::kThunks[0]), &bh_alloc_thunk,
              bh::g_nmods ? "behaviour" : nullptr, features::kModSpecs,
              (int)(sizeof features::kModSpecs / sizeof features::kModSpecs[0]));
    if (bh::g_nmods || ::hod::bossroom::AnyBar()) overlay_boot();   // (the boss rooms' bar: no mods needed)
    if (bh::g_nmods) ::hod::levelevents::SetSink({&bh::lev_push, &bh::lev_wants});
    if (bh::g_nmods) ::hod::stageorder::SetSink(&bh::switched_push);
    if (bh::g_nmods) bh::grab_boot();
    ApiSourcesOn();   // (the game API's sound.* and store.get: api_ext.h)
  });
  if (again) {
    // (the SDK's "Restart" after the title exits: UnloadTitle + LaunchTitle make a new dispatcher and guest memory, so
    //  the hub's thunks and the guest blocks it was given name the old ones. Every source hook back to the game's own
    //  function: the game runs stock until this process ends)
    for (const auto& h : kBhForkHooks) h.slot->store(-1, std::memory_order_release);
    cai_off("a title restart");   // (base clones' hooks too: their copies run as their bases)
    ::hod::grab::SetScripts({});   // (hod.grab: no calls into the game any more)
    ::online::game::modsync::SetOurMods({});   // (the scripts stop with it: no mod here hears a message)
    ::hod::scriptenemy::SetBrain(nullptr);   // (script enemies stand)
    overlay_off();                // (the layer too: the engine's lists stop with it)
    g_title = nullptr;
    logf("behaviour: off after a title restart (the game launched again in this process: its mods and features stay "
         "off until the game is started again)");
  }
}

bool SpriteDrawHooked() { return g_bh_slot_823D2648.load(std::memory_order_acquire) >= 0; }

}  // namespace hod::behaviour

// ---- base clones' own settings (clonesai.h: called by F4's clone registry, clones_game.cpp)
namespace hod::clonesai {

void StageEnter() {
  const rex::ppc::BoundThread t = rex::ppc::GetBoundThread();
  if (!g_dir[0]) return;   // (behaviour::Boot has not run: no game folder)
  cai_stage_enter(t.base);
}
void StageLeave() { cai_stage_leave(); }
bool OnFactory(uint32_t obj, uint32_t hash, int cls) {
  const rex::ppc::BoundThread t = rex::ppc::GetBoundThread();
  return t.base && cai_factory(t.base, obj, hash, cls);
}
bool Reading() { return cai_reading(); }
bool Accepts(const char* name) { return cai_reading() && bcx_cfg_of(name) >= 0; }
int CopyMode(const char* name) { return ep_copy_mode(name); }
int RoutedMode(uint32_t obj) {
  if (!obj || !g_cai.live.load(std::memory_order_acquire)) return -1;   // (cai_is_routed's own first check)
  uint8_t* base = rex::ppc::GetBoundThread().base;
  if (!base) {
    auto* memory = REX_GUEST_MEMORY();
    base = memory ? memory->GetView().GetVirtualMembase() : nullptr;
  }
  return cai_routed_mode(base, obj);
}
bool IsRouted(uint32_t obj) { return RoutedMode(obj) >= 0; }
int HookCount() { return static_cast<int>(sizeof kCaiImps / sizeof kCaiImps[0]); }

}  // namespace hod::clonesai

// ---- the game API's sound and mod-store sources (API 10: T-recomp-fork-api-sound-play, T-recomp-fork-api-mod-store;
// api_ext.h SoundSource / StoreSource). Called on the drain's game thread under the API lock.
namespace hod::behaviour {

namespace {

// sound.play / sound.stop: the proxy's own calls behind hod.sound / hod.stop_sound / hod.sound_playing (features.h),
// on the drain thread's register file. -1: no call now (no game thread, or the behaviour engine off after a restart).
int ApiSoundPlay(const char* cue, double x, double y, uint32_t* gh) {
  *gh = 0xFFFFFFFFu;
  const rex::ppc::BoundThread t = rex::ppc::GetBoundThread();
  if (!g_title || !t.ctx || !t.base) return -1;
  return features::behaviour_game_sound_h(t.ctx, t.base, cue, x, y, gh);
}
int ApiSoundStop(uint32_t gh) {
  const rex::ppc::BoundThread t = rex::ppc::GetBoundThread();
  if (!g_title || !t.ctx || !t.base) return -1;
  return features::behaviour_game_stop_sound(t.ctx, t.base, gh);
}
int ApiSoundAlive(uint32_t gh) {
  const rex::ppc::BoundThread t = rex::ppc::GetBoundThread();
  if (!g_title || !t.ctx || !t.base) return -1;
  return features::behaviour_game_sound_alive(t.ctx, t.base, gh);
}
const ::hod::api::SoundSource kApiSound{&ApiSoundPlay, &ApiSoundStop, &ApiSoundAlive};

// player.hurt (API 31): hod.hurt_self's own call, features.h behaviour_hurt_self (the game's incoming damage
// 8244BF10 with no attacker; its checks: this machine's live player, opts, one self-hurt at a time, the clamp for a
// non-lethal reaction hit), on the drain thread's register file.
int ApiHurt(uint32_t player, double amount, uint32_t opts, int32_t* answer) {
  *answer = 0;
  const rex::ppc::BoundThread t = rex::ppc::GetBoundThread();
  if (!g_title || !t.ctx || !t.base) return -1;
  const uint64_t args[3] = {player, opts, 0};
  uint64_t r3 = 0;
  if (!features::behaviour_hurt_self(t.ctx, t.base, args, 3, &amount, &r3)) return 0;
  *answer = static_cast<int32_t>(static_cast<uint32_t>(r3));
  return 1;
}
bool ApiHurtClamp() { return bh::g_self_hp_on.load(); }
const ::hod::api::HurtSource kApiHurt{&ApiHurt, &ApiHurtClamp};

// entity.get's size and grab state (API 31, api_ext.h EnemyGrabSource): hod.enemy_info's answers (bh_enemyinfo.h: the
// grab's InfoOf, bh_boxes.h size_of) and the grab table's entry. Reads only.
bool ApiEnemyGrab(uint32_t obj, ::hod::api::EnemyGrabInfo* out) {
  namespace gr = ::hod::grab;
  gr::Info i;
  try {
    if (!gr::InfoOf(obj, &i)) return false;
  } catch (...) {   // (no memory for a name)
    return false;
  }
  const bhbox::Size s = bhbox::size_of(i.handle);
  out->has_size = s.has_size, out->w = s.w, out->h = s.h;
  out->has_box = s.has_box, out->l = s.box.l, out->t = s.box.t, out->r = s.box.r, out->b = s.box.b;
  out->grabbable = i.why == gr::Why::kOk;
  out->why = out->grabbable ? "" : gr::WhyText(i.why);
  out->allow = gr::AllowText(i.allow);
  gr::Entry e;
  if (gr::Copy(i.handle, obj, &e)) {
    out->held = e.state == gr::State::kHeld ? 1 : 2;
    out->holder = e.player, out->remote = e.remote;
  }
  return true;
}
const ::hod::api::EnemyGrabSource kApiEnemyGrab{&ApiEnemyGrab};

// store.get: a loaded behaviour mod by its id, or by its store's UUID (32 hex digits; dashes and case ignored). The
// mods table is fixed after bh::boot (a reload keeps each LoadedMod), so it is read without a lock.
bh::Mod* ApiStoreMod(const std::string& name) {
  std::string hex;
  for (char ch : name)
    if (ch != '-') hex += static_cast<char>(ch >= 'A' && ch <= 'F' ? ch - 'A' + 'a' : ch);
  for (int i = 0; i < bh::g_nmods; i++) {
    bh::LoadedMod* lm = bh::g_mods[i];
    if (!lm) continue;
    bh::Mod& m = lm->mod;
    if (name == m.id || (hex.size() == 32 && m.store && hex == m.store->uuid)) return &m;
  }
  return nullptr;
}
bool ApiStoreInfo(const std::string& name, ::hod::api::StoreInfo* out) {
  bh::Mod* m = ApiStoreMod(name);
  if (!m) return false;
  out->id = m->id;
  bh::ModStore* st = m->store;
  if (!st) {
    out->status = "none";
    return true;
  }
  out->uuid = st->uuid;
  AcquireSRWLockShared(&st->lk);
  out->status = bh::kStoreStatusNames[bh::store_status_of(*m)];
  out->ready = st->ready;
  out->writable = bh::store_writable(*m);
  if (st->ready) out->version = st->live.version, out->bytes = st->live.bytes, out->count = st->live.n;
  ReleaseSRWLockShared(&st->lk);
  return true;
}
bool ApiStoreValue(const std::string& name, const std::string& key, std::string* json) {
  bh::Mod* m = ApiStoreMod(name);
  if (!m || !m->store) return false;
  bh::ModStore* st = m->store;
  if (!bh::store_key_ok(key.data(), key.size())) return false;
  AcquireSRWLockShared(&st->lk);
  const int i = st->ready ? bh::smap_find(st->live, key.data(), key.size()) : -1;
  if (i >= 0) json->assign(st->live.e[i].v->b, st->live.e[i].v->len);
  ReleaseSRWLockShared(&st->lk);
  return i >= 0;
}
std::vector<std::string> ApiStoreKeys(const std::string& name) {
  std::vector<std::string> out;
  bh::Mod* m = ApiStoreMod(name);
  if (!m || !m->store) return out;
  bh::ModStore* st = m->store;
  AcquireSRWLockShared(&st->lk);
  if (st->ready)
    for (int i = 0; i < st->live.n; i++) out.emplace_back(st->live.e[i].key, st->live.e[i].klen);
  ReleaseSRWLockShared(&st->lk);
  return out;
}
const ::hod::api::StoreSource kApiStore{&ApiStoreInfo, &ApiStoreValue, &ApiStoreKeys};

}  // namespace

bool ScriptSelectVoice(const char* uuid, int32_t run, int* language) {
  char tag[10], cue[64];
  bhfork::voice_tag(uuid, tag);
  if (const int set = bh::voice_lang_of(tag, 9, false); set >= 0) *language = set;
  return run >= bh::kFirstHostSeat && bh::char_select_voice_cue(run, *language, cue);
}

void ApiSourcesOn() {
  ::hod::api::SetSoundSource(&kApiSound);
  ::hod::api::SetEnemyGrabSource(&kApiEnemyGrab);
  ::hod::api::SetStoreSource(&kApiStore);
  ::hod::api::SetHurtSource(&kApiHurt);
  // (player.hurt calls hod.hurt_self's code, whose guest block and game call go through the hub's services: hub::boot
  //  sets them only when a feature or a mod is on, so the API's own use gets the same services without them)
  if (!hub::g_svc.call_ex) hub::g_svc = hub::Services{&bh_hub_call, &bh_hub_alloc, &bh_hub_call_ex, &bh_hub_runs};
}

}  // namespace hod::behaviour
