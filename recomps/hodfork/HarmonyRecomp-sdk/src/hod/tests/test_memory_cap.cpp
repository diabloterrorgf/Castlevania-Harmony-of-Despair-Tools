// OpenHoD: the title's memory has no cap (src/memory_cap.h), on the SDK's own setting.
#include <cstdio>

#include <rex/kernel/runtime_settings.h>
#include <rex/settings_registry.h>

#include "../../memory_cap.h"

static int g_fail = 0;
#define CHECK(c) ((c) ? (void)0 : (void)(++g_fail, std::printf("FAIL %d: %s\n", __LINE__, #c)))

int main() {
  rex::kernel::RuntimeSettings runtime;
  rex::SettingsRegistry& settings = rex::GetSettingsRegistry();
  CHECK(settings.Register(runtime).has_value());
  CHECK(runtime.title_memory_mb.Get() == 480);  // (the SDK's default: were it 0, the line would not be needed)
  CHECK(harmony::RemoveMemoryCap(settings).has_value());
  CHECK(runtime.title_memory_mb.Get() == 0);
  CHECK(settings.SetText(rex::SettingLayer::kFile, "runtime.title_memory_mb", "400").has_value());
  CHECK(runtime.title_memory_mb.Get() == 400);  // the player's file wins
  settings.Unregister(runtime);
  std::printf("test_memory_cap: %s\n", g_fail ? "FAILED" : "ok");
  return g_fail != 0;
}
