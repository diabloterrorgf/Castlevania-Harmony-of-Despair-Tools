// openhod: the stage's part of a chapter that leads into another (nextchapter_game.h).
#include "nextchapter_game.h"

#include <rex/logging/log_category.h>

#include "../levelrules/lr_mem.h"
#include "../platform/platform.h"
#include "../ports/guest_ui.h"
#include "../stagetime.h"
#include "../texts.h"
#include "nextchapter.h"

namespace hod::nextchapter {

namespace {

Table Read() {
  Table t;
  std::string text, why;
  const platform::FileRead read = platform::ReadWholeFile(platform::KindFile("next_chapter.txt"), kMaxFileBytes, &text);
  if (read == platform::FileRead::kMissing) return t;
  if (read != platform::FileRead::kOk)
    REXLOG_WARN("openhod: next chapter: next_chapter.txt can't be read: no level leads into another");
  else if (!Parse(text, &t, &why))
    REXLOG_WARN("openhod: next chapter: next_chapter.txt is not used ({}): no level leads into another", why);
  else
    REXLOG_INFO("openhod: next chapter: {} stages lead into another chapter", t.size());
  return t;
}

}  // namespace

void StageChosen(uint8_t* base) {
  if (!base || levelrules::mem::Survival(base)) return StageStart(nullptr, false);
  static const Table levels = Read();   // (once a process, as the other kind files)
  const auto it = levels.find(stagetime::StageName(base, levelrules::mem::L32(base, stagetime::kStageManager)));
  StageStart(it == levels.end() ? nullptr : &it->second, true);
}

void WriteHint(PPCContext& ctx, uint8_t* base, uint32_t widget) {
  gui::SetText(ctx, base, widget, texts::Say(texts::Msg::kNextChapterHint));
  gui::Call(ctx, base, sub_823DC8B8, widget);
}

}  // namespace hod::nextchapter
