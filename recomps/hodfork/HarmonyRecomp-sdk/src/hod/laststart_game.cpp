// OpenHoD started without HoD Tools: the mods of its last start from there, the game's side (laststart.h).
#include "laststart.h"

#include <chrono>

#include <rex/logging/log_category.h>
#include <rex/platform/file.h>

#include "host.h"
#include "inputs.h"
#include "launcher.h"
#include "platform/platform.h"
#include "ports/save_record.h"
#include "texts.h"

namespace hod::laststart {
namespace {

// Shift is held (Windows: a double click or a shortcut can't say more).
bool ShiftHeld() {
#if defined(_WIN32)
  return (GetAsyncKeyState(VK_SHIFT) & 0x8000) != 0;
#else
  return false;
#endif
}

// Who else says what this start's mods are, or that it has none: then the record is not looked at. "": nobody.
const char* SaidElsewhere(const Start& start) {
#if defined(__ANDROID__)
  return "the app's own Mod Loader";  // (it hands every start its mods)
#else
  if (launcher::FromLauncher()) return "HoD Tools";
  for (const char* name : kVars)
    if (!platform::Env(name).empty()) return name;
  if (!platform::Env(kOptOut).empty()) return kOptOut;
  if (!host::WindowTitleSuffix().empty()) return "an instance";
  if (start.direct_play) return "a start into a chapter";
  if (start.test && platform::Env(kTestToo) != "1") return "a test";
  if (CheckProxy(rex::platform::GetExecutableFolder()) == ProxyState::kOurs) return "the HoD proxy";
  return "";
#endif
}

}  // namespace

bool Take(const Start& start,
          const std::function<int(const std::string&, const std::string&, const std::vector<std::string>&)>& ask,
          const std::function<void(const std::string&)>& tell,
          const std::function<void(const std::filesystem::path&, const std::filesystem::path&)>& set_roots) {
  if (const char* who = SaidElsewhere(start); *who) {
    REXLOG_INFO("[last start] not looked at: {}", who);
    return true;
  }
  const bool shift = !start.without && ShiftHeld();
  Record record;
  std::string why;
  const auto began = std::chrono::steady_clock::now();
  const Found found = Read(rex::platform::GetExecutableFolder() / "hodmods" / kFile, rex::platform::GetExecutableFolder(), &record, &why);
  if (found == Found::kNone || found == Found::kForeign) {
    REXLOG_INFO("[last start] none kept: no mods from HoD Tools{}{}", why.empty() ? "" : "; ", why);
    return true;
  }
  if (start.without || shift) {
    SetVar(kOptOut, "1");  // (a restart into a Discord room goes without them too)
    const texts::Line line = texts::Both(texts::Msg::kLastModsOff);
    REXLOG_INFO("[last start] {} ({})", line.log, shift ? "Shift held" : "--hod.mods=off");
    tell(line.text);
    return true;
  }
  texts::Msg text = texts::Msg::kLastModsChanged;
  bool fits = false;
  try {
    fits = found == Found::kRecord && Check(record, rex::platform::GetExecutableFolder(), start.save_root, start.game_root, &why);
    if (fits && !record.env.empty()) {
      if (const auto save = OldSave(start.save_root, &saverecord::HoldsMods); !save.empty()) {
        why = platform::PathUtf8(save) + " is a save of the old game with something of mods in it";
        text = texts::Msg::kLastModsSave;
        fits = false;
      }
    }
  } catch (const std::exception& e) {  // (a file system that throws: as changed)
    why = e.what();
    fits = false;
  }
  if (fits) {
    for (const auto& [name, value] : record.env) SetVar(name.c_str(), value);
    set_roots(record.game_root, record.update_root);
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - began).count();
    REXLOG_INFO("[last start] taken: {} variables, looked through in {} ms", record.env.size(), ms);
    if (record.mods > 0) {
      const texts::Line line = texts::Both(texts::Msg::kLastMods);
      REXLOG_INFO("[last start] {}", line.log);
      tell(line.text);
    }
    return true;
  }
  REXLOG_WARN("[last start] not taken: {}", why);
  if (record.mods == 0 && text == texts::Msg::kLastModsChanged) {  // (no game mods to miss, only what HoD Tools adds for chapters: a word, no question)
    SetVar(kOptOut, "1");
    const texts::Line line = texts::Both(texts::Msg::kLastModsNone);
    REXLOG_INFO("[last start] {}", line.log);
    tell(line.text);
    return true;
  }
  const bool tools = !launcher::ToolsLauncher().empty();
  std::vector<std::string> buttons;
  if (tools) buttons.push_back(texts::Say(texts::Msg::kOpenTools));
  buttons.push_back(texts::Say(texts::Msg::kStartWithout));
  buttons.push_back(texts::Say(texts::Msg::kCloseGame));
  const int chosen = ask(texts::Say(texts::Msg::kLastModsTitle), texts::Say(text), buttons);
  const int without = tools ? 1 : 0;
  if (tools && chosen == 0) {
    std::string error;
    if (launcher::OpenTools(&error)) return false;
    tell(error);
  } else if (chosen > without) {
    REXLOG_INFO("[last start] closed by the player");
    return false;
  }
  SetVar(kOptOut, "1");
  REXLOG_INFO("[last start] the game goes on without mods");
  return true;
}

}  // namespace hod::laststart
