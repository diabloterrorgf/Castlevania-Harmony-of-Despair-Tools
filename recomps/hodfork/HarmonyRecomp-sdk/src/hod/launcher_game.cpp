// OpenHoD started without HoD Tools: the game side (launcher.h; HoD Map Editor OPENHOD_LAUNCHER_SPEC.md §4).
#include "laststart.h"
#include "launcher.h"
#include "texts.h"

#include <atomic>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <mutex>
#include <sstream>
#include <system_error>

#include <rex/logging/log_category.h>
#include <rex/platform/file.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>
#include <rex/string/text.h>

#include "../online/game/game.h"
#include "../ui_overlays.h"
#include "platform/shell.h"


namespace hod::launcher {
namespace {

std::string ReadText(const std::filesystem::path& path) {
  std::ifstream in(path, std::ios::binary);
  if (!in) return {};
  std::ostringstream text;
  text << in.rdbuf();
  return text.str();
}

std::filesystem::path FindLauncher() {
  if (FromLauncher() || !platform::kOpensPrograms) return {};
  const auto exe_dir = rex::platform::GetExecutableFolder();
  for (const char* stamp : {"openhod.json", "hodfork.json"}) {  // (the old name still read, as the tools do)
    std::error_code ec;
    const auto path = exe_dir / stamp;
    if (!std::filesystem::is_regular_file(path, ec)) continue;
    const auto dir = ToolsDirFromStamp(ReadText(path));
    const auto launcher = PickLauncher(dir, [](const std::filesystem::path& p) {
      std::error_code e;
      return std::filesystem::is_regular_file(p, e);
    });
    if (launcher.empty()) {
      REXLOG_INFO("[launcher] {}: no HoD Tools folder named (tools_dir), or no launcher in it: F6 has no \"Open HoD "
                  "Tools\"", stamp);
    } else {
      REXLOG_INFO("[launcher] started without HoD Tools; F6 opens {}", rex::string::PathToUTF8(launcher));
    }
    return launcher;
  }
  return {};
}

std::atomic<bool> g_online_notice{false};

}  // namespace

bool FromLauncher() {
  static const bool from = platform::Env("HOD_LAUNCHER") == "1";
  return from;
}

const std::filesystem::path& ToolsLauncher() {
  static const std::filesystem::path launcher = FindLauncher();
  return launcher;
}

bool OpenTools(std::string* why) {
  const auto& launcher = ToolsLauncher();
  if (launcher.empty()) {
    if (why) *why = "no HoD Tools folder is known for this copy";
    return false;
  }
  std::error_code ec;
  if (!std::filesystem::is_regular_file(launcher, ec)) {
    if (why) *why = rex::string::PathToUTF8(launcher) + " is not there any more";
    return false;
  }
  std::string error;
  // (without the mods' variables and the word that this start goes without them: HoD Tools would hand them on)
  bool opened = false;
  laststart::WithoutVars([&] { opened = platform::OpenProgram(launcher, &error); });
  if (!opened) {
    if (why) *why = "could not open " + rex::string::PathToUTF8(launcher) + " (" + error + ")";
    REXLOG_WARN("[launcher] {}", why ? *why : std::string());
    return false;
  }
  REXLOG_INFO("[launcher] opened {}", rex::string::PathToUTF8(launcher));
  if (why) why->clear();
  return true;
}

void OnlineOpened() {
  if (FromLauncher() || online::game::Enabled()) return;
  if (g_online_notice.exchange(true)) return;
  const texts::Line line = texts::Both(texts::Msg::kStartOnline);
  REXLOG_INFO("[launcher] {}", line.log);
  harmony::ui::PostNotice(line.text, 6.0);
}

}  // namespace hod::launcher

// The main menu page's message box (sub_8243EFC8(page, text id, 3, state), called only from the main menu's update
// sub_8243DEE8). Text 0x10018D (397) is the game's own "not signed in to Xbox LIVE" box for its Live-only rows
// (Xbox LIVE play, row 2, the marketplace); 0x10018F (399) the missing multiplayer privilege. Offline (online not
// started) these are what opening online gives, so the notice goes with them; the game's own box still shows.
REX_EXTERN(__imp__sub_8243EFC8);
REX_HOOK_RAW(sub_8243EFC8) {
  const uint32_t text = ctx.r4.u32;
  if (text == 0x10018D || text == 0x10018F) hod::launcher::OnlineOpened();
  __imp__sub_8243EFC8(ctx, base);
}
