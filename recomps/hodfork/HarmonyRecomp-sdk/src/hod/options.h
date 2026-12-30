// OpenHoD: per-copy and capacity options (RECOMP_FORK_PLAN.md §3 C/E, §3.2; phase F3).
//
// Each option is an environment variable (a launcher's per-copy start, the Mod Loader's start), else a "key value"
// line of <exe folder>\hodmods\copy.txt, the same file and rules as the HoD proxy's copyopts.h ('#' comments, a UTF-8
// BOM allowed, the variable wins). No game or SDK state here, so the unit test runs it.
//
//   HOD_GAME_PORT       game_port        0 (any free port) or 1024-65535: the game socket's port 49000 binds this
//   HOD_INSTANCE        instance         1-6: the window title ends with " - Instance <n>"
//   HOD_INSTANCE_DIR    (variable only)  a folder holding this copy's OpenHoD.toml (or harmonyrecomp.toml, its old name): the settings file used
//   HOD_SOUND_HEAP_MIB  sound_heap_mib   ignored since heap-grow (the heaps grow in source, src/hod/ports/): an old
//   HOD_OBJECT_HEAP_MIB object_heap_mib  copy.txt line or variable gives one log line and changes nothing
//   HOD_AUDIO_DEVICE    audio_device     an output device's MMDevice endpoint id, {0.0.0.00000000}.{guid} (the Mod
//                                        Loader lists them), or "default": this copy's sound goes there (the SDK
//                                        fork's apu.output_device; T-recomp-fork-sdk-copy-options)
//
// On ReXGlue v0.14 HOD_PAD is the SDK fork's hid.only_pad (phase P5, src/controller_remap.cpp); HOD_PAD_OWNER is not
// used there.
//
// "Stock with no mods" (§5.1): an option that is not set, or whose value is refused, leaves the game as it is.
#pragma once

#include <filesystem>
#include <string>
#include <vector>

#include "inputs.h"

namespace hod {

struct CopyOptions {
  int game_port = -1;                    // -1: off; 0: any free port; else the port 49000 binds
  int instance = 0;                      // 0: off; 1-6
  std::filesystem::path instance_settings;  // empty: off; else the settings file in HOD_INSTANCE_DIR
  std::string audio_device;              // an endpoint id (AudioEndpointId); empty: the player's own choice (apu.output_device)
  bool audio_default = false;            // "default": the system's default output, whatever the player chose
  std::vector<std::string> log;          // one line per option that is on, or refused, in the proxy's wording
};

// The value of one option: the variable if set (non-empty), else its copy.txt line; "" when neither. A value longer
// than 63 characters reads as "(too long)", as in the proxy.
std::string ReadCopyOption(const std::filesystem::path& exe_dir, const GetEnv& get_env, const char* env,
                           const char* key);

// A plain decimal of at most 5 digits, spaces around it allowed, or -1 (the HoD proxy's copyopts::number).
long CopyNumber(const std::string& s);

// Whether s is a render endpoint id as the Mod Loader writes it: "{0.0.0.00000000}.{" + a GUID's 36 characters + "}".
bool AudioEndpointId(const std::string& s);

// Reads every option above. instance_settings is set only when the file exists.
CopyOptions ReadCopyOptions(const std::filesystem::path& exe_dir, const GetEnv& get_env);

}  // namespace hod
