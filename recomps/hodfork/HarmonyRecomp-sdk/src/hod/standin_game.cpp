// OpenHoD: an enemy whose module can't load is left out of the stage (standin.h).
#include "standin.h"

#include <cstring>
#include <mutex>
#include <set>
#include <string>

#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>

#include "bus.h"
#include "spawn/spawn.h"

namespace hod::standin {

namespace {

std::mutex g_mu;
std::set<std::string> g_told;  // the names logged in this stage (under g_mu)

// r3 = the new stand-in, then the enemy's name; a placement also gives the enemy manager
bus::Result OnMade(bus::HookCall& call, void*) {
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (!bound.ctx || !bound.base) return bus::Result::kContinue;
  const uint32_t standin = call.reg(0).u32;
  const auto load = [&bound](uint32_t at, uint32_t* out) {
    const uint8_t* p = bound.base + at;
    *out = uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
    return true;
  };
  if (!IsEmpty(standin, load)) return bus::Result::kContinue;
  std::string name;
  if (const uint32_t at = call.reg(1).u32) {
    const char* s = reinterpret_cast<const char*>(bound.base + at);
    name.assign(s, strnlen(s, 64));
  }
  auto* runtime = REX_RUNTIME();
  if (!runtime) return bus::Result::kContinue;
  const auto destroy = runtime->FindFunction(kDestroy);
  if (!destroy || !*destroy) return bus::Result::kContinue;  // (never: a function of the game itself)
  // (right after the game's own call: only r3 is live of the registers a call may change)
  rex::ppc::Call<void>(*bound.ctx, bound.base, **destroy, standin, uint32_t{1});
  call.reg(0).u64 = 0;
  if (call.reg_count > 2 && !spawn::RunTime()) {  // (a run-time spawn's ids come from the host's message)
    uint8_t* next = bound.base + call.reg(2).u32 + kNextNetId;
    uint32_t id = 0;
    load(call.reg(2).u32 + kNextNetId, &id);
    ++id;
    for (int i = 0; i < 4; ++i) next[i] = static_cast<uint8_t>(id >> (24 - 8 * i));
  }
  bool tell;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    tell = g_told.insert(name).second;
  }
  if (tell) {
    REXLOG_WARN("openhod: enemies: {} is left out of this stage: its module could not be loaded (the reason is in the "
                "lines above)", name);
  }
  return bus::Result::kContinue;
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_told.clear();
  return bus::Result::kContinue;
}

}  // namespace

void Arm() {
  bus::Owner* owner = bus::RegisterOwner("enemy modules");
  bus::Subscribe(HookId::StageEnter, owner, 0, &OnStageEnter);
  bus::Subscribe(HookId::StandinSpawned, owner, 0, &OnMade);
  bus::Subscribe(HookId::StandinCreated, owner, 0, &OnMade);
}

}  // namespace hod::standin
