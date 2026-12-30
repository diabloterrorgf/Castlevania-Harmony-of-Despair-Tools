// OpenHoD: no cap on the title's memory (B-fork-title-memory-cap).
//
// The SDK's 480 MiB (runtime.title_memory_mb) counts the game's heap and its textures together, a console's sum; the
// address space has 512 MiB for textures and 768 MiB for the heap. A stage the size of Chapter 1 takes 144 MiB of layer
// textures and 100 MiB to unpack them on top of OpenHoD's bigger lists: past the cap the game used a texture that was
// never made (crash 2026-12-16, kit work/ch1_200x).
#pragma once

#include <rex/result.h>
#include <rex/settings_registry.h>

namespace harmony {

// The title layer: the player's settings file and the command line still win. Called in OnConfigure, before the title's
// memory is made.
inline rex::Result<void> RemoveMemoryCap(rex::SettingsRegistry& settings) {
  return settings.SetText(rex::SettingLayer::kTitle, "runtime.title_memory_mb", "0");
}

}  // namespace harmony
