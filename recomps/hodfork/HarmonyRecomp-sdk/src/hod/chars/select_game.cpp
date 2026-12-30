// OpenHoD: Character Select by UUID, the game side (select_game.h): what the list is built from.
#include "select_game.h"
#include "../texts.h"

#include <map>
#include <memory>
#include <string>
#include <system_error>

#include <rex/kernel/heap.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>

#include "../api/api_ext.h"
#include "../ids/ids_game.h"
#include "../ids/registry.h"
#include "../net/pick_answer.h"
#include "../platform/platform.h"
#include "chars.h"
#include "select.h"

namespace hod::chars::select {

namespace {

void LogLine(const char* line) { REXLOG_INFO("openhod: {}", line); }

// The game API's view of the select (API 9 menu.char_select; api_ext.h MenuSource). Official characters by stock id
// (the names the select shows for ids 1-11).
constexpr const char* kOfficialNames[] = {"Soma", "Alucard", "Jonathan", "Julius", "Richter", "Shanoa", "Charlotte",
                                          "Yoko", "Maria", "Simon", "Getsu Fuma"};

bool ApiRows(uint32_t obj, std::vector<api::SelectRowInfo>* out, bool* identity) {
  const Session* s = Find(obj);
  if (!s) return false;
  const Sources& src = Src();
  out->clear();
  out->reserve(s->rows.size());
  for (const Row& r : s->rows) {
    api::SelectRowInfo i;
    i.official = r.official;
    uint32_t run = 0;
    if (r.uuid.IsNil()) {
      run = r.table_id;
    } else {
      i.uuid = ids::Format(r.uuid);
      if (!(src.lookup && src.lookup(r.uuid, &run))) run = 0;  // (every row's character is in the table: never 0)
      if (src.name) i.name = src.name(r.uuid);
    }
    i.loaded = run != 0;
    i.run = run;
    if (i.name.empty() && r.official && r.table_id >= 1 && r.table_id <= 11) i.name = kOfficialNames[r.table_id - 1];
    out->push_back(std::move(i));
  }
  *identity = s->identity;
  return true;
}

uint32_t ApiNotice(std::string* text) {
  const LastNotice n = Notice();
  *text = n.text;
  return n.seq;
}

const api::MenuSource kMenuSource{&ApiRows, &ApiNotice};

}  // namespace

void Arm(const std::filesystem::path& exe_dir, const std::filesystem::path& content,
         void (*notice)(const std::string& text)) {
  SetLogSink(&LogLine);
  Sources s;
  s.uuid_of_run = [](uint32_t run, Uuid* out) { return Global().UuidOfRun(run, out); };
  s.hidden = [](const Uuid& u) { return Global().Hidden(u); };
  s.lookup = [](const Uuid& u, uint32_t* run) { return Global().Lookup(u, run); };
  // names and package folders from the packages' declarations
  auto names = std::make_shared<std::map<Uuid, std::string>>();
  auto folders = std::make_shared<std::map<Uuid, std::string>>();
  for (const auto& d : ids::DeclaredCharacters()) {
    (*names)[d.decl.uuid] = d.decl.name;
    (*folders)[d.decl.uuid] = d.folder;
  }
  s.name = [names](const Uuid& u) {
    auto it = names->find(u);
    return it == names->end() ? std::string() : it->second;
  };
  s.art_exists = [folders, content](const Uuid& u, const std::string& file) {
    auto it = folders->find(u);
    if (it == folders->end() || content.empty()) return false;
    std::error_code ec;
    const auto p = content / platform::Utf8Path(it->second) / "data" / "menu" / "chara" / platform::Utf8Path(file);
    return std::filesystem::is_regular_file(p, ec);
  };
  if (notice) s.notice = notice;
  s.guest_alloc = [](uint32_t bytes) -> uint32_t {
    auto* runtime = REX_RUNTIME();
    return runtime ? runtime->GetGuestHeap().SystemHeapAlloc(bytes) : 0;
  };
  s.guest_free = [](uint32_t address) {
    if (auto* runtime = REX_RUNTIME()) runtime->GetGuestHeap().SystemHeapFree(address);
  };
  // the player's order (the Mod Loader's Settings > OpenHoD page: hodmods\characters.json)
  std::string text, why;
  if (ids::ReadTextFile(exe_dir / "hodmods" / "characters.json", &text)) {
    if (!ParseOrder(text, &s.saved_order, &why))
      REXLOG_WARN("openhod: chars: hodmods\\characters.json refused ({}): the game's own order", why);
    else
      REXLOG_INFO("openhod: chars: hodmods\\characters.json: {} character(s) first{}{}", s.saved_order.size(),
                  why.empty() ? "" : "; ", why);
  }
  SetSources(std::move(s));
  net::pickanswer::g_join_notice = [] {
    Notify(texts::Say(texts::Msg::kHostLacksYours));
  };
  api::SetMenuSource(&kMenuSource);
}

}  // namespace hod::chars::select
