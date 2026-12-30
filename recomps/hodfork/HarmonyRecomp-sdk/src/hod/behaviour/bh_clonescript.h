// bh_clonescript.h: the AI in Lua of a copy of a base-game enemy (OpenHoD; T-em-script-enemies step 9, HoD Tools
// docs/research/SCRIPT_ENEMIES_PLAN.md 5.4). The copy runs in bcx.h on hodai_exe.h as before: its senses, moves and attacks are
// the game's own code. Only what decides each frame is an enemy's script (proxy/hodproxy/behaviour/bh_enemyscript.h) in place
// of bytecode. Base-game enemies themselves are never touched (bh_clonesai.h cai_wrap).
//
// The script comes in hodmods\baseclones.txt, in its copy's clone line: "lua:" and the bytes, as hex, of this JSON
// (hodlib/clonescript.py):
//   {"id": "skeleton", "lua": "local skeleton = hod.enemy('skeleton') ...",   id: what hod.enemy calls it
//    "anims": ["stand", ...], "sounds": ["clang"],                            names; a name's place is its number
//    "settings": [["Ledges", "field(512, u8)"], ...],                         me:setting: where its base's own code keeps them
//    "limits": {"shots_a_frame": 3}, "debug": false}                          as in openhod_enemies.json
// Included by bh_host.cpp behind bh_enemybrain.h; its test the same way.
#pragma once

#include <atomic>
#include <memory>
#include <string>

#include "bh_enemybrain.h"

namespace bh {

struct CloneScript final : hodexe::Script {
  std::shared_ptr<EnemyScript> es;
  struct Life {
    std::shared_ptr<EnemyScript> es;   // (the settings may be read anew while the enemy is still there)
    uint64_t id;
    ~Life() { enemy_script_gone(es.get(), id); }
  };
  std::shared_ptr<void> born() override {
    static std::atomic<uint64_t> next{1};
    auto l = std::make_shared<Life>();
    l->es = es, l->id = next.fetch_add(1, std::memory_order_relaxed);
    return l;
  }
  bool step(void* ctx, uint8_t* base, void* life, hodai::Host& h, bool hit, double dt, double* time, double* entered) override {
    const uint64_t id = static_cast<Life*>(life)->id;
    if (hit) enemy_script_hurt(es.get(), id);
    GameScope scope(ctx, base);   // (hod.wall and the other reads)
    // (the script's sums are the same whatever the game's last vector code left on)
    static_cast<PPCContext*>(ctx)->fpscr.DisableFlushMode();
    EnemyTurn turn;
    turn.time = time, turn.entered = entered;
    return enemy_script_think(es.get(), id, h, dt > 0 && dt < 1 ? dt : 1.0 / hodai::kFps, &turn) != EnemyThink::DEAD;
  }
  void pass(void* life, double dt) override { enemy_script_pass(es.get(), static_cast<Life*>(life)->id, dt > 0 && dt < 1 ? dt : 1.0 / hodai::kFps); }
};

static int (*g_clone_sound_id)(const char* name) = nullptr;
static void (*g_clone_log)(const char* line) = nullptr;

// bcx.h g_bcx_script
static std::shared_ptr<hodexe::Script> clone_script_load(const char* name, const std::string& text, std::string* why) {
  using ::hod::json::Value;
  Value v;
  const auto bad = [&](const std::string& what) { return *why = what, nullptr; };
  if (std::string error; !::hod::json::Parse(text, &v, &error) || !v.IsObject()) return bad("its description is damaged");
  EnemyScriptDef d;
  d.id = v.Str("id"), d.code = v.Str("lua");
  if (d.id.empty() || d.code.empty() || d.code.size() > (1u << 20)) return bad("its description has no script");
  for (const auto& [key, to] : {std::pair{"anims", &d.anims}, std::pair{"sounds", &d.sounds}}) {
    const Value* list = v.Get(key);
    if (!list) continue;
    if (!list->IsArray()) return bad(std::string("\"") + key + "\" must be a list of names");
    for (const Value& n : list->items) {
      if (!n.IsString()) return bad(std::string("\"") + key + "\" must be a list of names");
      to->push_back(n.text);
    }
  }
  if (const Value* list = v.Get("settings")) {
    if (!list->IsArray()) return bad("\"settings\" must be a list");
    for (const Value& n : list->items) {
      if (!n.IsArray() || n.items.size() != 2 || !n.items[0].IsString() || !n.items[1].IsString()) return bad("\"settings\": each is a name and an expression");
      d.settings.push_back({n.items[0].text, n.items[1].text});
    }
  }
  if (const std::string wrong = enemy_limits_read(v.Get("limits"), &d.guards); !wrong.empty()) return bad(wrong);
  d.debug = v.Bool("debug", false);
  d.sound_id = g_clone_sound_id;
  std::shared_ptr<EnemyScript> es = enemy_script_load(std::move(d), g_clone_log);
  if (!es->error.empty()) return bad(es->error);
  auto out = std::make_shared<CloneScript>();
  out->es = std::move(es);
  (void)name;
  return out;
}
static void clone_scripts_on(int (*sound_id)(const char*), void (*log)(const char*)) {
  g_clone_sound_id = sound_id, g_clone_log = log;
  g_bcx_script = &clone_script_load;
}

}  // namespace bh
