/**
 * @file        gpu/shader_precompile.cpp
 * @brief       What the shader pre-compile builds at launch (OpenHoD fork)
 */

#include <rex/gpu/shader_precompile.h>

#include <algorithm>
#include <memory>
#include <mutex>
#include <utility>

#include <rex/platform/thread.h>

namespace rex::gpu {

namespace {

struct Registry {
  std::mutex mutex;
  std::vector<PrecompileSource> pending;
  std::shared_ptr<MoveOnlyFunction<void()>> listener;
  u64 listener_id = 0;
  std::string label;
};

Registry& GetRegistry() {
  static Registry registry;
  return registry;
}

}  // namespace

void AddPrecompileSource(PrecompileSource source) {
  Registry& registry = GetRegistry();
  std::shared_ptr<MoveOnlyFunction<void()>> listener;
  {
    std::lock_guard lock(registry.mutex);
    registry.pending.push_back(std::move(source));
    listener = registry.listener;
  }
  if (listener && *listener) {
    (*listener)();
  }
}

std::vector<PrecompileSource> TakePrecompileSources() {
  Registry& registry = GetRegistry();
  std::lock_guard lock(registry.mutex);
  return std::exchange(registry.pending, {});
}

ScopeGuard SetPrecompileListener(MoveOnlyFunction<void()> listener) {
  Registry& registry = GetRegistry();
  u64 id;
  {
    std::lock_guard lock(registry.mutex);
    registry.listener =
        listener ? std::make_shared<MoveOnlyFunction<void()>>(std::move(listener)) : nullptr;
    id = ++registry.listener_id;
  }
  return ScopeGuard([id] {
    Registry& registry = GetRegistry();
    std::lock_guard lock(registry.mutex);
    if (registry.listener_id == id) {
      registry.listener = nullptr;
    }
  });
}

void SetPrecompileLabel(std::string label) {
  Registry& registry = GetRegistry();
  std::lock_guard lock(registry.mutex);
  registry.label = std::move(label);
}

std::string GetPrecompileLabel() {
  Registry& registry = GetRegistry();
  std::lock_guard lock(registry.mutex);
  return registry.label;
}

u32 PrecompileThreadCount(i32 setting, u32 logical) {
  logical = std::max<u32>(logical, 1);
  if (setting == -2) {
    // The game's own thread, the GPU command thread and the present thread stay busy.
    return logical > 3 ? logical - 3 : 1;
  }
  if (setting == -1) {
    return logical;
  }
  if (setting == 0) {
    return std::max<u32>(logical / 2, 1);
  }
  if (setting < 0) {
    return logical > 3 ? logical - 3 : 1;
  }
  return std::clamp<u32>(static_cast<u32>(setting), 1, logical);
}

i32 PrecompileThreadPriority(i32 setting) {
  using rex::platform::ThreadPriority;
  switch (std::clamp(setting, 0, 5)) {
    case 0:
    case 1:
      return ThreadPriority::kLowest;
    case 2:
      return ThreadPriority::kBelowNormal;
    case 4:
      return ThreadPriority::kAboveNormal;
    case 5:
      return ThreadPriority::kHighest;
    default:
      return ThreadPriority::kNormal;
  }
}

}  // namespace rex::gpu
