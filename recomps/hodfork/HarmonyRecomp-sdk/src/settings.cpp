// harmonyrecomp - the app's own settings (settings.h).

#include "settings.h"

#include <atomic>
#include <string>

namespace harmony {
namespace {

std::atomic<AppSettings*> g_settings{nullptr};

}  // namespace

AppSettings* Settings() { return g_settings.load(std::memory_order_acquire); }

void SetSettings(AppSettings* settings) { g_settings.store(settings, std::memory_order_release); }

void AddAliases(rex::SettingsRegistry& registry) {
  for (const char* name : {"show_fps", "check_for_updates", "aspect_ratio", "aspect_ratio_ui_fix"}) {
    registry.AddAlias(name, std::string("harmony.") + name);
  }
  for (const char* name : {"a", "b", "x", "y", "lb", "rb", "lt", "rt", "back", "start", "ls", "rs", "up", "down",
                           "left", "right"}) {
    registry.AddAlias(std::string("remap_") + name, std::string("remap.") + name);
  }
  for (const char* name :
       {"enabled", "name", "ip", "peers", "port", "remote_port", "search_ms", "server", "public_rooms"}) {
    registry.AddAlias(std::string("netplay_") + name, std::string("netplay.") + name);
  }
}

}  // namespace harmony
