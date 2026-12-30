// harmonyrecomp - controller button remapping on the SDK's pad filter (controller_remap.h).

#include "controller_remap.h"

#include <array>
#include <atomic>
#include <cstdlib>
#include <mutex>
#include <optional>
#include <string>
#include <vector>

#include <rex/hid/input_system.h>
#include <rex/hid/pad.h>
#include <rex/logging/log_category.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>
#include <rex/utility.h>

#include "hod/api/api_input.h"
#include "hod/chars/sets.h"
#include "hod/controls.h"
#include "hod/padlook.h"
#include "hod/touchpad/touchpad.h"
#include "pad_remap.h"
#include "settings.h"

namespace harmony {
namespace {

// The table the filter reads. The filter runs under the input lock on any thread, so it reads atomics only and
// never calls back into the settings or the input system.
std::array<std::atomic<uint8_t>, remap::kCount> g_source;
std::atomic<bool> g_identity{true};

std::mutex g_mutex;  // install, remove and reload
rex::hid::IInputSystem* g_input = nullptr;
RemapSettings* g_settings = nullptr;
std::vector<rex::ScopeGuard> g_watches;
std::optional<std::string> g_logged;  // the last table logged, so a reload logs only a change; none yet at start

std::array<rex::Setting<std::string>*, remap::kCount> Members(RemapSettings& s) {
  // Same order as remap::Buttons().
  return {&s.a,  &s.b,  &s.x,    &s.y,     &s.lb, &s.rb, &s.lt, &s.rt,
          &s.back, &s.start, &s.ls, &s.rs, &s.up, &s.down, &s.left, &s.right};
}

#ifndef _WIN32
// The buttons as the pad itself gave them, from Filter to PassFilter, which runs right after it in the same call of a read.
thread_local uint16_t t_given = 0;
#endif

void Filter(rex::u32 user, rex::hid::PadState& state) {
#ifndef _WIN32
  t_given = state.buttons;
#endif
  if (!g_identity.load(std::memory_order_acquire)) {
    remap::Table table;
    for (size_t i = 0; i < remap::kCount; ++i) table[i] = g_source[i].load(std::memory_order_relaxed);
    remap::PadButtons pad{state.buttons, state.left_trigger, state.right_trigger};
    remap::Apply(table, pad);
    state.buttons = pad.buttons;
    state.left_trigger = pad.left_trigger;
    state.right_trigger = pad.right_trigger;
  }
  // (the game API's input.inject / input.suppress, after the remap: game buttons, as a test asks for them; atomics only)
  hod::api::input::Apply(user, state.buttons, state.left_trigger, state.right_trigger);
}

// The skill sets' chord (src/hod/chars/sets.h): while skill is held, a new press of the "Next skill set" button counts
// a switch and is masked from the game until it is released. On the SDK's pass filter, after Filter: it is told which
// call of a read it sees (the chord keeps state between reads) and it sees the keyboard pad too. Atomics only.
void PassFilter(const rex::hid::IInputSystem::PadFilterCall& call, rex::hid::PadState& state) {
  using SdkPass = rex::hid::IInputSystem::PadFilterPass;
  namespace sets = hod::chars::sets;
  const sets::Pass pass = call.pass == SdkPass::kState     ? sets::Pass::kState
                          : call.pass == SdkPass::kPresses ? sets::Pass::kPresses
                                                           : sets::Pass::kExtremes;
  uint16_t buttons = state.buttons;
#ifndef _WIN32
  if (pass == sets::Pass::kState && !call.keyboard_mouse)   // (for mods' scripts)
    hod::padlook::Pads().Saw(call.device, t_given, hod::padlook::Now());
#endif
  // (the buttons on a phone's screen are not the controller's: what Filter made of them goes, but for the API's own presses)
  const auto touch = pass == sets::Pass::kState     ? hod::touchpad::Pass::kState
                     : pass == sets::Pass::kPresses ? hod::touchpad::Pass::kPresses
                                                    : hod::touchpad::Pass::kExtremes;
  if (hod::touchpad::OwnButtons(call.device, touch, &buttons, &state.left_trigger, &state.right_trigger))
    hod::api::input::Apply(call.user, buttons, state.left_trigger, state.right_trigger);
  sets::FilterPad(call.user, call.device, pass, &buttons,
                  &state.left_trigger, &state.right_trigger,
                  hod::controls::Binding(hod::controls::Action::kNextSkillSet));
  state.buttons = buttons;
  // (a phone's ITEM button, on the buttons the game's own map names)
  hod::touchpad::Filter(call.user, pass == sets::Pass::kState, &state.buttons, &state.left_trigger, &state.right_trigger);
}

// Reads the settings into the table. Called with g_mutex held.
void ReloadLocked() {
  if (!g_settings) return;
  const auto members = Members(*g_settings);
  const auto& buttons = remap::Buttons();
  remap::Table table = remap::IdentityTable();
  std::string summary;
  for (size_t i = 0; i < remap::kCount; ++i) {
    const std::string value = members[i]->Get();
    const uint8_t src = remap::IndexOf(value);
    if (src == remap::kUnknown) {
      REXLOG_WARN("[remap] remap.{} = \"{}\" names no button (A B X Y LB RB LT RT Back Start LS RS Up Down Left "
                  "Right None); the game's {} stays on its own button",
                  buttons[i].key, value, buttons[i].name);
      continue;
    }
    table[i] = src;
    if (src != i) {
      summary += std::string(summary.empty() ? "" : ", ") + buttons[i].name + " <- " +
                 (src == remap::kNone ? "None" : buttons[src].name);
    }
  }
  // Publish the sources before the flag that lets the filter read them.
  g_identity.store(true, std::memory_order_release);
  for (size_t i = 0; i < remap::kCount; ++i) g_source[i].store(table[i], std::memory_order_relaxed);
  g_identity.store(remap::IsIdentity(table), std::memory_order_release);
  if (summary != g_logged) {
    g_logged = summary;
    if (summary.empty()) {
      REXLOG_INFO("[remap] controller buttons: as on the pad");
    } else {
      REXLOG_INFO("[remap] controller buttons (game <- pad): {}", summary);
    }
  }
}

void SetOrNote(rex::SettingsRegistry& settings, rex::SettingLayer layer, const char* name, const std::string& value,
               std::vector<std::string>& notes) {
  if (auto r = settings.SetText(layer, name, value); !r) {
    notes.push_back(std::string(name) + " = " + value + " refused: " + r.error().GetDescription());
  }
}

}  // namespace

void ApplyInputDefaults(rex::SettingsRegistry& settings, std::vector<std::string>& notes) {
  using rex::SettingLayer;
#ifdef _WIN32
  SetOrNote(settings, SettingLayer::kTitle, "hid.drivers", "xinput,sdl3", notes);
#endif
  SetOrNote(settings, SettingLayer::kTitle, "hid.shared_pads", "true", notes);
  if (const char* pad = std::getenv("HOD_PAD"); pad != nullptr) {
    ApplyPadOption(settings, pad, "HOD_PAD", notes);
  }
}

void ApplyPadOption(rex::SettingsRegistry& settings, std::string_view text, std::string_view source,
                    std::vector<std::string>& notes) {
  if (text.empty()) return;
  const remap::PadOption option = remap::ParsePadOption(text);
  const std::string where(source);
  if (!option.valid) {
    notes.push_back("pad: off (" + where + " = \"" + std::string(text) + "\" is not 1-4 or <n>f)");
    return;
  }
  SetOrNote(settings, rex::SettingLayer::kEnvironment, "hid.only_pad", std::to_string(option.pad), notes);
  if (option.focus) {
    SetOrNote(settings, rex::SettingLayer::kEnvironment, "hid.background_input", "false", notes);
  }
  notes.push_back("pad: on (" + where + ": pad " + std::to_string(option.pad) + " is this copy's only pad" +
                  (option.focus ? ", read only while this copy's window is in front)" : ")"));
}

void InstallControllerRemap(rex::hid::IInputSystem& input, RemapSettings& settings) {
  std::lock_guard lock(g_mutex);
  g_input = &input;
  g_settings = &settings;
  g_logged.reset();  // the first load always logs, the default table too
  ReloadLocked();
  // One constant filter for the whole run: a change of the settings only rewrites the table (SetPadFilter takes
  // the input lock, which a settings change function must not wait for).
  input.SetPadFilter(&Filter);
  input.SetPadPassFilter(&PassFilter);
  g_watches.clear();
  for (auto* member : Members(settings)) {
    g_watches.push_back(member->OnChange([](const std::string&) {
      std::lock_guard reload_lock(g_mutex);
      ReloadLocked();
    }));
  }
}

void RemoveControllerRemap() {
  std::vector<rex::ScopeGuard> watches;
  {
    std::lock_guard lock(g_mutex);
    watches = std::move(g_watches);
    g_watches.clear();
  }
  // Destroying a guard waits for a change call in progress, which takes g_mutex: drop them unlocked.
  watches.clear();
  std::lock_guard lock(g_mutex);
  if (g_input) {
    g_input->SetPadFilter({});
    g_input->SetPadPassFilter({});
  }
  g_identity.store(true, std::memory_order_release);
  g_input = nullptr;
  g_settings = nullptr;
}

}  // namespace harmony
