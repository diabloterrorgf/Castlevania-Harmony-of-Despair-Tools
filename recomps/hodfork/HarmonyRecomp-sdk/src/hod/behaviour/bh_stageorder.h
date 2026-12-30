// bh_stageorder.h: a level's script works the doors, levers and lifts its level names, and changes blocks (OpenHoD only; rows
// T-editor-idea-script-switches, T-editor-idea-script-tiles; HoD Tools docs/research/OPENHOD_SCRIPT_STAGE_CHANGES.md; what they do
// and how every PC gets the same: ../stageorder/stageorder.h). Lua only. Included by bh_host.cpp after features.h; bh_api.h
// declares and registers the functions under HOD_FORK_HOST.
//
//   behaviour.txt, a level script's:  object <x> <y> <class> <name>     a placement (its words, its gimmick) and its name for the script
//   hod.switch(name [, on]) -> true | nil, why
//   hod.switched(name) -> true | false | nil
//   hod.on("switched", fn(name, on))
//   hod.copy_blocks(x0, y0, x1, y1, x, y), hod.clear_blocks(x0, y0, x1, y1), hod.restore_blocks(x0, y0, x1, y1) -> true | nil, why
#pragma once

#include <map>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

#include "../levelrules/lr_mem.h"          // (RowGimmick: a placement's words in a row)
#include "../stageorder/stageorder_game.h"

namespace bh {

struct StageObject {
  std::string name;
  ::hod::stageorder::Key key;
};
// each level script's objects, by its mod: made once after the start's loads, only read after
static std::map<const Mod*, std::vector<StageObject>> g_stage_objects;

// The start's loads ended (bh_loader.h load_mods)
static void stage_objects_publish() {
  g_stage_objects.clear();
  for (int i = 0; i < g_nmods; i++) {
    const LoadedMod* lm = g_mods[i];
    if (!lm || !lm->declared || lm->level_chapter < 0 || !lm->nobjects) continue;
    auto& of = g_stage_objects[&lm->mod];
    for (int k = 0; k < lm->nobjects; k++) {
      const ObjectLine& o = lm->objects[k];
      of.push_back({o.name, {o.gimmick, ::hod::levelrules::mem::RowGimmick(o.x), ::hod::levelrules::mem::RowGimmick(o.y)}});
    }
  }
}

// A stage of this chapter starts (bh_levelscript.h level_stage_start): its level scripts' objects
static void stage_objects_here(int32_t chapter) {
  std::vector<::hod::stageorder::Key> keys;
  for (int i = 0; i < g_nmods; i++)
    if (g_mods[i] && g_mods[i]->level_awake && g_mods[i]->level_chapter == chapter)
      if (const auto it = g_stage_objects.find(&g_mods[i]->mod); it != g_stage_objects.end())
        for (const StageObject& o : it->second) keys.push_back(o.key);
  ::hod::stageorder::SetNamed(std::move(keys));
}

// ---- switched: from the stage orders' drain (the stage update's worker), its handlers after that update (as lev_drain)
static std::mutex g_switched_mu;
static std::vector<std::pair<::hod::stageorder::Key, bool>> g_switched;
static void switched_push(const ::hod::stageorder::Key& key, bool on) {
  if (!ev_ready() || !ev_has(EV_SWITCHED)) return;
  std::lock_guard<std::mutex> lock(g_switched_mu);
  g_switched.emplace_back(key, on);
}
static void switched_clear() {
  std::lock_guard<std::mutex> lock(g_switched_mu);
  g_switched.clear();
}
static EmitArg stage_text_arg(const std::string& s) {   // (as bh_net.h packs a text)
  NvBytes b;
  const uint32_t n = (uint32_t)s.size();
  b.reserve(5 + s.size()), b.push_back(SV_STR), nv_put(b, &n, 4), nv_put(b, s.data(), s.size());
  return nv_arg(nv_keep(std::move(b)));
}
static void switched_drain() {
  std::vector<std::pair<::hod::stageorder::Key, bool>> now;
  {
    std::lock_guard<std::mutex> lock(g_switched_mu);
    if (g_switched.empty()) return;
  }
  if (!TryAcquireSRWLockExclusive(&g_global_lk)) return;   // (another worker runs the global work: next frame)
  const DWORD err = GetLastError();
  {
    std::lock_guard<std::mutex> lock(g_switched_mu);
    now.swap(g_switched);
  }
  for (const auto& [key, on] : now) {
    std::vector<std::string> names;   // (one placement has one name; two level scripts are never awake together)
    for (int i = 0; i < g_nmods; i++)
      if (g_mods[i] && g_mods[i]->level_awake)
        if (const auto it = g_stage_objects.find(&g_mods[i]->mod); it != g_stage_objects.end())
          for (const StageObject& o : it->second)
            if (o.key == key) names.push_back(o.name);
    for (const std::string& name : names) {
      EmitArg a[2] = {stage_text_arg(name), {EmitArg::BOOL, {}}};
      a[1].b = on;
      ev_run(EV_SWITCHED, a, 2, 0);
    }
  }
  SetLastError(err);
  ReleaseSRWLockExclusive(&g_global_lk);
}

// ---- the calls. The keys of a name; raises for a name the level doesn't give
static int stage_keys_of(lua_State* L, const char* fn, std::vector<::hod::stageorder::Key>** out) {
  // (the vector lives in a userdata: a raise frees it with the state's garbage)
  size_t n = 0;
  const char* name = luaL_checklstring(L, 1, &n);
  lm_charge(L, kGetCost);
  using Keys = std::vector<::hod::stageorder::Key>;
  Keys* keys = static_cast<Keys*>(lua_newuserdatauv(L, sizeof(Keys), 0));
  new (keys) Keys();
  if (luaL_newmetatable(L, "hod.stagekeys")) {
    lua_pushcfunction(L, [](lua_State* S) -> int {
      static_cast<Keys*>(lua_touserdata(S, 1))->~Keys();
      return 0;
    });
    lua_setfield(L, -2, "__gc");
  }
  lua_setmetatable(L, -2);
  const auto it = g_stage_objects.find(lm_of(L)->mod);
  std::string all;
  if (it != g_stage_objects.end())
    for (const StageObject& o : it->second) {
      if (o.name.size() == n && !memcmp(o.name.data(), name, n)) keys->push_back(o.key);
      else if (all.find("\"" + o.name + "\"") == std::string::npos && all.size() < 300) all += (all.empty() ? "\"" : ", \"") + o.name + "\"";
    }
  if (!keys->empty()) {
    *out = keys;
    return 0;
  }
  lua_pushfstring(L, "%s: the level has no object \"%s\" (%s%s)", fn, name, all.empty() ? "it names none: give one a Name for the script in the Level Editor" : "it has ",
                  all.c_str());
  return 1;   // (the caller raises, after this frame's strings are gone)
}

static int stage_answer(lua_State* L, ::hod::stageorder::Why w) {
  if (w == ::hod::stageorder::Why::kOk) {
    lua_pushboolean(L, 1);
    return 1;
  }
  lua_pushnil(L);
  lua_pushstring(L, ::hod::stageorder::WhyText(w));
  return 2;
}

static int api_switch(lua_State* L) {
  namespace so = ::hod::stageorder;
  so::Ask ask = so::Ask::kFlip;
  if (!lua_isnoneornil(L, 2)) {
    luaL_checktype(L, 2, LUA_TBOOLEAN);
    ask = lua_toboolean(L, 2) ? so::Ask::kOn : so::Ask::kOff;
  }
  std::vector<so::Key>* keys = nullptr;
  if (stage_keys_of(L, "hod.switch", &keys)) return lua_error(L);
  bh_engine_enter(L);
  const so::Why w = so::Switch(*keys, ask);
  bh_engine_leave(L);
  return stage_answer(L, w);
}

static int api_switched(lua_State* L) {
  std::vector<::hod::stageorder::Key>* keys = nullptr;
  if (stage_keys_of(L, "hod.switched", &keys)) return lua_error(L);
  bh_engine_enter(L);
  const std::optional<bool> on = ::hod::stageorder::Switched(*keys);
  bh_engine_leave(L);
  if (on) lua_pushboolean(L, *on);
  else lua_pushnil(L);
  return 1;
}

static int stage_blocks(lua_State* L, ::hod::stageorder::Kind kind) {
  double v[6] = {};
  const int n = kind == ::hod::stageorder::Kind::kCopy ? 6 : 4;
  for (int i = 0; i < n; i++) v[i] = luaL_checknumber(L, i + 1);
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  const ::hod::stageorder::Why w = ::hod::stageorder::Blocks(kind, v[0], v[1], v[2], v[3], v[4], v[5]);
  bh_engine_leave(L);
  return stage_answer(L, w);
}
static int api_copy_blocks(lua_State* L) { return stage_blocks(L, ::hod::stageorder::Kind::kCopy); }
static int api_clear_blocks(lua_State* L) { return stage_blocks(L, ::hod::stageorder::Kind::kClear); }
static int api_restore_blocks(lua_State* L) { return stage_blocks(L, ::hod::stageorder::Kind::kRestore); }

}  // namespace bh
