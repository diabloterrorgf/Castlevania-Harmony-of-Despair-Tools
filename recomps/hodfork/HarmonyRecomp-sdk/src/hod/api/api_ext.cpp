// OpenHoD game API 6: ids.*, save.bestiary / kills / dormant, mods.loaded, settings.get / set (api_ext.h).
// Game-free: everything comes through the sources the game glue gives (the offline tests give fakes).
#include "api_ext.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <deque>
#include <map>
#include <mutex>
#include <optional>

#include "../items/items.h"
#include "../uiwin.h"
#include "api.h"
#include "api_list.h"

namespace hod::api {

namespace {

std::atomic<const IdsSource*> g_ids{nullptr};
std::atomic<ModsInfo (*)()> g_mods{nullptr};
std::atomic<const SettingsSource*> g_settings{nullptr};
std::atomic<const MenuSource*> g_menu{nullptr};
std::atomic<const TextSource*> g_text{nullptr};
std::atomic<const LooksSource*> g_looks{nullptr};

// The stock kill array in the save model (bestiary.h kKillsOffset; u32[256] by record index).
constexpr uint32_t kKillsOffset = 0x3700, kStockSlots = 256;

json::Value Strings(const std::vector<std::string>& v) {
  json::Value a = json::Value::Array();
  for (const auto& s : v) a.Push(json::Value(s));
  return a;
}

std::optional<Result> NeedIds(const IdsSource** out) {
  *out = g_ids.load(std::memory_order_acquire);
  if (!*out) return Result::Err("unavailable", "the identity registry");
  return std::nullopt;
}

std::optional<Result> KindArg(const json::Value& args, int* kind) {
  const json::Value* k = args.Find("kind");
  *kind = k ? IdKindOf(k->as_string()) : -1;
  if (*kind < 0) return Result::Err("bad args", "kind: enemy, item, chapter, character, package or clone_class");
  return std::nullopt;
}

GuestRead ReaderOf(const Ctx& c) {
  const model::Model* m = c.m;
  return [m](uint32_t addr, void* out, uint32_t n) { return m && m->mem() && m->mem()->Read(addr, out, n); };
}

// The stock array's count for record r (< 256), from the save model; nullopt when unreadable.
std::optional<uint32_t> StockKills(const Ctx& c, uint32_t record) {
  if (record >= kStockSlots) return 0u;
  const model::SaveView s = model::SaveOf(*c.m);
  if (!s || !c.m->mem()) return std::nullopt;
  uint8_t b[4];
  if (!c.m->mem()->Read(s.addr() + kKillsOffset + record * 4, b, 4)) return std::nullopt;
  return uint32_t(b[0]) << 24 | uint32_t(b[1]) << 16 | uint32_t(b[2]) << 8 | b[3];
}

}  // namespace

int IdKindOf(const std::string& name) {
  for (int i = 0; i < kIdKindCount; i++)
    if (name == kIdKinds[i]) return i;
  return -1;
}

void SetIdsSource(const IdsSource* s) { g_ids.store(s, std::memory_order_release); }
const IdsSource* GetIdsSource() { return g_ids.load(std::memory_order_acquire); }
void SetModsSource(ModsInfo (*mods)()) { g_mods.store(mods, std::memory_order_release); }
void SetSettingsSource(const SettingsSource* s) { g_settings.store(s, std::memory_order_release); }

bool ResolveIdArg(int kind, const json::Value& v, int64_t* out, std::string* error, std::string* detail) {
  if (v.is_integer()) {
    *out = v.as_int();
    return true;
  }
  const IdsSource* ids = g_ids.load(std::memory_order_acquire);
  if (!ids || !ids->lookup) {
    *error = "unavailable";
    *detail = "the identity registry (a UUID argument)";
    return false;
  }
  uint32_t index = 0;
  const int got = ids->lookup(kind, v.as_string(), &index);
  if (got < 0) {
    *error = "bad args";
    *detail = "not a number or a UUID: " + v.as_string();
    return false;
  }
  if (got == 0) {
    *error = "dormant";
    *detail = std::string(kIdKinds[kind]) + " " + v.as_string() + " is not installed this run";
    return false;
  }
  *out = index;
  return true;
}

std::optional<Result> IdArgOf(int kind, const json::Value& args, const char* name, int64_t* out) {
  const json::Value* v = args.Find(name);
  if (!v) return Result::Err("bad args", std::string(name) + " is missing");
  std::string err, detail;
  if (!ResolveIdArg(kind, *v, out, &err, &detail)) return Result::Err(err, std::string(name) + ": " + detail);
  return std::nullopt;
}

json::Value UuidOrNull(int kind, int64_t index) {
  const IdsSource* ids = g_ids.load(std::memory_order_acquire);
  std::string u;
  if (!ids || !ids->uuid_of || index < 0 || index > 0xFFFFFFFFll || kind < 0 || kind >= kIdKindCount) return json::Value();
  if (!ids->uuid_of(kind, static_cast<uint32_t>(index), &u)) return json::Value();
  return json::Value(u);
}

void SetWithUuid(json::Value& o, const char* name, int kind, const json::Value& number) {
  o.Set(name, number);
  o.Set(std::string(name) + "_uuid", number.is_integer() ? UuidOrNull(kind, number.as_int()) : json::Value());
}

std::optional<int> PlayerCharacterRead(const Ctx& c, uint32_t player) {
  const auto id = model::PlayerView(*c.m, player).character();
  if (!id || *id < 0) return std::nullopt;
  return static_cast<int>(*id);
}

namespace {
constexpr uint32_t kStockChapters = 32;   // (the save model's arrays)
std::atomic<const ChapterClears*> g_clears{nullptr};
}  // namespace

void SetChapterClears(const ChapterClears* s) { g_clears.store(s, std::memory_order_release); }

uint32_t LastClearChapter() {
  const ChapterClears* s = g_clears.load(std::memory_order_acquire);
  return s ? std::max(s->last(), kStockChapters) : kStockChapters;
}

std::optional<uint8_t> ClearedRead(const Ctx& c, uint32_t chapter, uint32_t difficulty) {
  if (chapter <= kStockChapters) return model::SaveOf(*c.m).cleared(chapter, difficulty);
  // (any number: the callers check the range once, not for each of a list's rows)
  const ChapterClears* s = g_clears.load(std::memory_order_acquire);
  if (!s || difficulty > 1) return std::nullopt;
  return s->get(chapter, difficulty);
}

bool ClearedWrite(const Ctx& c, uint32_t chapter, uint32_t difficulty, uint8_t v) {
  if (chapter <= kStockChapters) return model::SaveOf(*c.m).set_cleared(chapter, difficulty, v);
  const ChapterClears* s = g_clears.load(std::memory_order_acquire);
  if (!s || difficulty > 1) return false;
  s->set(chapter, difficulty, v);
  return true;
}

bool IsItemId(int64_t item) {
  if (item >= 0 && item <= 8330) return true;
  return item > 8330 && item <= 0xFFFFFFFFll && items::IsExt(static_cast<uint32_t>(item));
}

// ---- ids

Result Api_ids_lookup(Ctx&, const json::Value& args) {
  const IdsSource* ids;
  if (auto e = NeedIds(&ids)) return *e;
  int kind;
  if (auto e = KindArg(args, &kind)) return *e;
  uint32_t index = 0;
  const int got = ids->lookup ? ids->lookup(kind, args.Find("uuid")->as_string(), &index) : -1;
  if (got < 0) return Result::Err("bad args", "uuid: not a UUID's text");
  return Result::Ok(got ? json::Value(index) : json::Value());
}

Result Api_ids_uuid(Ctx&, const json::Value& args) {
  const IdsSource* ids;
  if (auto e = NeedIds(&ids)) return *e;
  int kind;
  if (auto e = KindArg(args, &kind)) return *e;
  const int64_t index = args.Find("index")->as_int();
  if (index < 0 || index > 0xFFFFFFFFll) return Result::Err("range", "index 0-4294967295");
  std::string u;
  if (!ids->uuid_of || !ids->uuid_of(kind, static_cast<uint32_t>(index), &u)) return Result::Ok(json::Value());
  return Result::Ok(json::Value(u));
}

Result Api_ids_list(Ctx&, const json::Value& args) {
  const IdsSource* ids;
  if (auto e = NeedIds(&ids)) return *e;
  int only = -1;
  if (args.Find("kind")) {
    if (auto e = KindArg(args, &only)) return *e;
  }
  json::Value list = json::Value::Array();
  if (ids->list) {
    for (const IdEntry& e : ids->list()) {
      if (only >= 0 && e.kind != only) continue;
      if (e.kind < 0 || e.kind >= kIdKindCount) continue;
      json::Value o = json::Value::Object();
      o.Set("kind", kIdKinds[e.kind]).Set("index", e.index).Set("uuid", e.uuid).Set("unstable", e.unstable);
      list.Push(std::move(o));
    }
  }
  return Result::Ok(std::move(list));
}

Result Api_ids_table_hash(Ctx&, const json::Value&) {
  const IdsSource* ids;
  if (auto e = NeedIds(&ids)) return *e;
  char hex[17];
  std::snprintf(hex, sizeof hex, "%016llx", static_cast<unsigned long long>(ids->hash ? ids->hash() : 0));
  json::Value o = json::Value::Object();
  o.Set("hash", hex).Set("records_known", ids->records_known && ids->records_known());
  return Result::Ok(std::move(o));
}

Result Api_ids_conflicts(Ctx&, const json::Value&) {
  const IdsSource* ids;
  if (auto e = NeedIds(&ids)) return *e;
  return Result::Ok(Strings(ids->conflicts ? ids->conflicts() : std::vector<std::string>{}));
}

// ---- save: the Compendium by UUID

Result Api_save_bestiary(Ctx& c, const json::Value&) {
  const IdsSource* ids;
  if (auto e = NeedIds(&ids)) return *e;
  std::map<uint32_t, std::string> names;
  if (ids->records)
    for (auto& [index, name] : ids->records(ReaderOf(c))) names.emplace(index, std::move(name));
  json::Value list = json::Value::Array();
  if (ids->bestiary) {
    for (const BestiaryEntry& b : ids->bestiary()) {
      json::Value o = json::Value::Object();
      o.Set("uuid", b.uuid);
      o.Set("record", b.resolved ? json::Value(b.record) : json::Value());
      const auto n = b.resolved ? names.find(b.record) : names.end();
      o.Set("name", n != names.end() ? json::Value(n->second) : json::Value());
      o.Set("kills", b.kills);
      o.Set("seen", (b.flags & kBestiarySeen) != 0);
      o.Set("hard", (b.flags & kBestiaryHard) != 0);
      o.Set("first_kill_time", b.first_kill_time);
      o.Set("dormant", !b.resolved);
      list.Push(std::move(o));
    }
  }
  return Result::Ok(std::move(list));
}

Result Api_save_kills(Ctx& c, const json::Value& args) {
  const IdsSource* ids;
  if (auto e = NeedIds(&ids)) return *e;
  const json::Value& v = *args.Find("enemy");
  std::string uuid;
  int64_t record = -1;
  if (v.is_integer()) {
    record = v.as_int();
    if (record < 0 || record > 0xFFFFFFFFll) return Result::Err("range", "enemy: a record index or a UUID");
    if (ids->uuid_of) ids->uuid_of(0, static_cast<uint32_t>(record), &uuid);
  } else {
    uint32_t index = 0;
    const int got = ids->lookup ? ids->lookup(0, v.as_string(), &index) : -1;
    if (got < 0) return Result::Err("bad args", "enemy: not a number or a UUID: " + v.as_string());
    if (!ids->canon || !ids->canon(v.as_string(), &uuid)) uuid = v.as_string();
    if (got) record = index;
  }
  if (!uuid.empty() && ids->bestiary) {
    for (const BestiaryEntry& b : ids->bestiary()) {
      if (b.uuid == uuid || (record >= 0 && b.resolved && b.record == record)) return Result::Ok(b.kills);
    }
  }
  // No table entry: a record with a stock slot counts there (the table not seeded yet, or no UUID this run)
  if (record >= 0) {
    const auto k = StockKills(c, static_cast<uint32_t>(record));
    if (!k) return Result::Err("unavailable", "the save model's kill array");
    return Result::Ok(*k);
  }
  return Result::Ok(0);
}

Result Api_save_dormant(Ctx&, const json::Value&) {
  const IdsSource* ids;
  if (auto e = NeedIds(&ids)) return *e;
  json::Value enemies = json::Value::Array();
  if (ids->bestiary) {
    for (const BestiaryEntry& b : ids->bestiary()) {
      if (b.resolved) continue;
      json::Value o = json::Value::Object();
      o.Set("uuid", b.uuid).Set("kills", b.kills).Set("seen", (b.flags & kBestiarySeen) != 0);
      enemies.Push(std::move(o));
    }
  }
  json::Value o = json::Value::Object();
  o.Set("enemies", std::move(enemies));
  o.Set("items", static_cast<unsigned long long>(ids->dormant_items ? ids->dormant_items() : 0));
  o.Set("equips", static_cast<unsigned long long>(ids->dormant_equips ? ids->dormant_equips() : 0));
  return Result::Ok(std::move(o));
}

// ---- mods

Result Api_mods_loaded(Ctx& c, const json::Value&) {
  ModsInfo (*mods)() = g_mods.load(std::memory_order_acquire);
  if (!mods) return Result::Err("unavailable", "the mod host's state");
  const ModsInfo info = mods();
  json::Value o = json::Value::Object();
  o.Set("state", info.state);
  o.Set("features", Strings(info.features));
  o.Set("vars", Strings(info.vars));
  o.Set("hodmods_files", Strings(info.hodmods_files));
  o.Set("modules", Strings(info.modules));
  o.Set("feature_data", info.feature_data.empty() ? json::Value() : json::Value(info.feature_data));
  o.Set("game_features", Strings(c.id ? c.id->features : std::vector<std::string>{}));
  json::Value packages = json::Value::Array();
  if (const IdsSource* ids = g_ids.load(std::memory_order_acquire); ids && ids->list) {
    for (const IdEntry& e : ids->list()) {
      if (e.kind != 4) continue;  // (package)
      json::Value p = json::Value::Object();
      p.Set("number", e.index).Set("uuid", e.uuid);
      packages.Push(std::move(p));
    }
  }
  o.Set("packages", std::move(packages));
  return Result::Ok(std::move(o));
}

// ---- settings

namespace {

json::Value SettingJson(const SettingInfo& s) {
  json::Value o = json::Value::Object();
  o.Set("name", s.name).Set("value", s.value).Set("default", s.default_value).Set("layer", s.layer);
  o.Set("mode", s.mode).Set("restart_pending", s.restart_pending).Set("frozen", s.frozen).Set("no_save", s.no_save);
  return o;
}

}  // namespace

Result Api_settings_get(Ctx&, const json::Value& args) {
  const SettingsSource* s = g_settings.load(std::memory_order_acquire);
  if (!s || !s->get) return Result::Err("unavailable", "the settings registry");
  const json::Value* n = args.Find("name");
  json::Value list = json::Value::Array();
  for (const SettingInfo& i : s->get(n ? n->as_string() : std::string())) list.Push(SettingJson(i));
  return Result::Ok(std::move(list));
}

Result Api_settings_set(Ctx&, const json::Value& args) {
  const SettingsSource* s = g_settings.load(std::memory_order_acquire);
  if (!s || !s->set || !s->get) return Result::Err("unavailable", "the settings registry");
  const std::string name = args.Find("name")->as_string(), value = args.Find("value")->as_string();
  if (name.empty() || name.find('.') == std::string::npos) return Result::Err("bad args", "name: a full name (scope.name)");
  std::string why;
  if (!s->set(name, value, &why)) return Result::Err(why == "not found" ? "not found" : "refused", why);
  if (s->changed) s->changed();
  // (an alias set its new name: the answer names what the registry has under the name asked, when it is one)
  const auto now = s->get(name);
  json::Value o = json::Value::Object();
  o.Set("name", name);
  o.Set("value", now.size() == 1 ? json::Value(now[0].value) : json::Value(value));
  o.Set("restart_pending", now.size() == 1 && now[0].restart_pending);
  return Result::Ok(std::move(o));
}

}  // namespace hod::api

// ---- stage.list (API 6): the chapter list the menus show, as the Mod Loader's start check reads it

namespace hod::api {

namespace {

std::optional<uint32_t> U32At(const Ctx& c, uint32_t a) {
  uint8_t b[4];
  if (!c.m || !c.m->mem() || !c.m->mem()->Read(a, b, 4)) return std::nullopt;
  return uint32_t(b[0]) << 24 | uint32_t(b[1]) << 16 | uint32_t(b[2]) << 8 | b[3];
}

}  // namespace

// The stage manager (global 0x8291D9C8) holds the list as a vector of entry pointers at +0xCC / +0xD0 (begin, end); an
// entry's +0 is its chapter number and +0x10 a pointer to its stage name (tools/dev_unlock_lib.py stage_list; filled
// by the chapter scan at the title and again as DLC packages are added, so the list can grow for a moment).
void SetMenuSource(const MenuSource* s) { g_menu.store(s, std::memory_order_release); }

// ---- API 9: menus (T-sense-fork-char-select-menu)

namespace {

template <class T>
json::Value OptV(const std::optional<T>& v) {
  return v ? json::Value(*v) : json::Value();
}

constexpr uint32_t kPageCharSelect = 30;
constexpr uint32_t kPageTeamForm = 7, kPageTeamLobby = 14;   // (Create Team; the team lobby before Finalize)
// (API 17) the results page that offers the replay's save, and the replay pages (sub_82417E48: 45 the Replay list,
// 46 / 47 the save pages; one data layout, fields.toml replay_page)
constexpr uint32_t kPageResults = 38, kPageReplayList = 45, kPageReplaySaveLast = 47;
bool IsReplayPage(uint32_t type) { return type >= kPageReplayList && type <= kPageReplaySaveLast; }
constexpr int32_t kMsgboxOpen = -2;   // (msgbox +40 while a message box is up; hs_menu MSGBOX)
constexpr uint32_t kPageMainMenu = 39;
constexpr int32_t kMainBoxUp = 3;     // (its state while its own box is up)

// The main menu's page data while its own message box is up (an empty view: no main menu, or no box). That box lives in
// the page, not in the msgbox global.
model::PageDataView MainMenuWithBox(const model::Model& m) {
  const auto book = model::UiOf(m).book_view();
  const auto slot = book ? book.slot() : std::nullopt;
  if (!slot || *slot > 3) return {};
  const auto page = book.page_view(*slot);
  const auto type = page ? page.type() : std::nullopt, data = page ? page.data() : std::nullopt;
  if (!type || *type != kPageMainMenu || !data || !*data) return {};
  const model::PageDataView d(m, *data);
  const auto state = d.main_state();
  const auto box = d.main_box();
  return state && *state == kMainBoxUp && box && *box ? d : model::PageDataView();
}

const char* BookState(uint8_t s) {
  switch (s) {
    case 3: return "closed";
    case 4: return "opening";
    case 5: return "open";
    case 6: return "closing";
    default: return "other";
  }
}

// The page on top of the book (an empty view: none).
model::MenuPageView TopPage(const Ctx& c, model::MenuBookView* book) {
  *book = model::UiOf(*c.m).book_view();
  if (!*book) return {};
  const auto slot = book->slot();
  if (!slot || *slot > 3) return {};
  return book->page_view(*slot);
}

// The page's data object as one of the model's data views (empty: no data yet).
template <class V>
V DataAs(const Ctx& c, const model::MenuPageView& page) {
  const auto d = page.data();
  return d && *d ? V(*c.m, *d) : V();
}

// The cursor row of a page whose cursor word the model knows (null: not known for this page type).
std::optional<int32_t> PageCursor(const Ctx& c, const model::MenuPageView& page, uint32_t type) {
  if (type == kPageCharSelect) {
    const auto sel = DataAs<model::CharSelectView>(c, page);
    return sel ? sel.cursor() : std::nullopt;
  }
  if (IsReplayPage(type)) {   // (API 17: the shown list's row)
    const auto rp = DataAs<model::ReplayPageView>(c, page);
    const auto list = rp ? rp.list() : std::nullopt;
    return list ? rp.cursor(static_cast<uint32_t>(*list)) : std::nullopt;
  }
  if (type == 60 || type == 61) {   // (API 31: the shop catalogue's row in the list of its tab; menu.shop)
    const auto sp = DataAs<model::ShopPageView>(c, page);
    const auto tab = sp ? sp.tab() : std::nullopt;
    return tab ? sp.cursor(static_cast<uint32_t>(*tab)) : std::nullopt;
  }
  const auto d = DataAs<model::PageDataView>(c, page);
  if (!d) return std::nullopt;
  switch (type) {
    case 39: return d.cursor_main();
    case 40: return d.cursor_single();
    case 17: return d.cursor_gear();
    case 32: return d.cursor_chapter();
    case 59: return d.cursor_shop_entry();
    case 20: return d.cursor_martial();
    case 12:
    case 13: return d.cursor_lobby();
    case 2: return d.cursor_multiplayer();   // (API 22 from here on)
    case 3: return d.cursor_online_setup();
    case kPageTeamForm: return d.cursor_team_form();
    case kPageTeamLobby:   // (its question has a cursor of its own: page.state is 1 then)
      return d.team_lobby_state().value_or(-1) == 0 ? d.cursor_team_lobby() : std::nullopt;
    case 6: return d.cursor_page6();
    case 48: return d.cursor_page48();
    case 52:
    case 56: return d.cursor_page52();
    default: return std::nullopt;
  }
}

// The stage manager's chapter list (a vector of entry pointers at +0xCC / +0xD0, begin and end): its first entry's
// address and its length, as the game's vector holds them (T-recomp-fork-nolimit-script-tables f: no count of ours, it
// was 256). nullopt: a torn or unreadable vector (end before begin, not whole words, its last word not readable).
// Every entry and name is read checked, so the bound is the guest memory the list lies in.
struct StageList {
  uint32_t begin, count;
};
std::optional<StageList> StageListAt(const Ctx& c, uint32_t mgr) {
  constexpr uint32_t kListBegin = 0xCC, kListEnd = 0xD0;
  const auto b = U32At(c, mgr + kListBegin), e = U32At(c, mgr + kListEnd);
  if (!b || !e || *e < *b || (*e - *b) % 4 || (*e > *b && !U32At(c, *e - 4))) return std::nullopt;
  return StageList{*b, (*e - *b) / 4};
}

// The chapter at a stage list position (the stage manager's list, as stage.list gives it), or null.
std::optional<uint32_t> ChapterAt(const Ctx& c, int32_t pos) {
  const auto mgr = U32At(c, model::Info(model::Global::stage_manager).addr);
  if (pos < 0 || !mgr || !*mgr) return std::nullopt;
  const auto list = StageListAt(c, *mgr);
  if (!list || static_cast<uint32_t>(pos) >= list->count) return std::nullopt;
  const auto entry = U32At(c, list->begin + 4 * static_cast<uint32_t>(pos));
  return entry && *entry ? U32At(c, *entry) : std::nullopt;
}

// The window behind a UI window handle, as the game's lookup sub_825A6AF8 finds it: the window manager's two
// std::maps (heads +12 and +24; node: left +0, parent +4, right +8, key +12, window +16, nil byte +21). 0: none.
uint32_t WindowOf(const Ctx& c, uint32_t handle) {
  constexpr uint32_t kManagerSlot = 0x8291D9D8;   // (lis -32110, lwz -9768; the manager is the word it points to)
  constexpr int kMaxDepth = 64;                   // (a balanced tree is far shallower: a torn one ends here)
  const auto slot = handle ? U32At(c, kManagerSlot) : std::nullopt;
  const auto mgr = slot && *slot ? U32At(c, *slot) : std::nullopt;
  if (!mgr || !*mgr) return 0;
  for (const uint32_t head_at : {12u, 24u}) {
    const auto head = U32At(c, *mgr + head_at);
    auto node = head && *head ? U32At(c, *head + 4) : std::nullopt;
    for (int i = 0; i < kMaxDepth && node && *node && *node != *head; i++) {
      uint8_t nil = 1;
      const auto key = U32At(c, *node + 12);
      if (!c.m->mem()->Read(*node + 21, &nil, 1) || nil || !key) break;
      if (*key == handle) return U32At(c, *node + 16).value_or(0);
      node = U32At(c, *node + (handle < *key ? 0 : 8));
    }
  }
  return 0;
}

// The chat wheel of this machine's player: {open, selection (null while closed), closing}; null: no wheel to read.
json::Value WheelOf(const Ctx& c) {
  constexpr uint32_t kWheelVtable = 0x821F44E0;
  for (uint32_t seat = 0; seat <= 5; seat++) {
    const model::PlayerView p = c.m->Player(seat);
    if (!p || p.is_local().value_or(0) != 1) continue;
    const uint32_t w = WindowOf(c, p.chat_wheel_window().value_or(0));
    const auto vt = w ? U32At(c, w) : std::nullopt;
    const auto data = w ? U32At(c, w + 12) : std::nullopt;
    if (!vt || *vt != kWheelVtable || !data || !*data) return json::Value();
    const model::ChatWheelView v(*c.m, *data);
    const auto t = v.open_time();
    if (!t) return json::Value();
    const bool open = *t >= 0;
    json::Value o = json::Value::Object();
    o.Set("open", open).Set("selection", open ? OptV(v.selection()) : json::Value());
    const auto chosen = v.chosen();
    o.Set("closing", chosen ? json::Value(open && *chosen != 0) : json::Value());
    return o;
  }
  return json::Value();
}

// The Create Team form (page 7): its rows' own values (the lobby takes them when Create is pressed).
json::Value TeamForm(const Ctx& c, const model::MenuPageView& page) {
  const auto d = DataAs<model::PageDataView>(c, page);
  if (!d) return json::Value();
  json::Value o = json::Value::Object();
  const auto players = d.form_players(), hard = d.form_difficulty(), pos = d.form_chapter_pos();
  const auto offered = d.form_hard_offered();
  const auto chapter = pos ? ChapterAt(c, *pos) : std::nullopt;
  o.Set("players", players ? json::Value(*players + 2) : json::Value());
  o.Set("hard", hard ? json::Value(*hard == 1) : json::Value());
  o.Set("hard_offered", offered ? json::Value(*offered != 0) : json::Value());
  o.Set("chapter_pos", OptV(pos)).Set("chapter", chapter ? json::Value(*chapter) : json::Value());
  o.Set("chapter_uuid", chapter ? UuidOrNull(2, *chapter) : json::Value());
  return o;
}

}  // namespace

std::optional<int32_t> MsgboxState(const model::Model& m) {
  const auto state = model::MsgboxOf(m).state();
  return MainMenuWithBox(m) ? std::optional<int32_t>(kMsgboxOpen) : state;
}

Result Api_menu_screen(Ctx& c, const json::Value&) {
  json::Value s = json::Value::Object();
  s.Set("presence", OptV(model::GameOf(*c.m).presence()));
  s.Set("in_stage", c.in_stage);
  const auto box = MsgboxState(*c.m);
  s.Set("msgbox", box ? json::Value(*box == kMsgboxOpen) : json::Value());
  model::MenuBookView book;
  const model::MenuPageView page = TopPage(c, &book);
  if (!book) {
    s.Set("book", json::Value());
  } else {
    const auto st = book.state();
    s.Set("book", st ? json::Value(BookState(*st)) : json::Value());
  }
  json::Value p;
  if (page) {
    p = json::Value::Object();
    const auto type = page.type();
    p.Set("type", OptV(type)).Set("next", OptV(page.next())).Set("done", OptV(page.done()));
    p.Set("cursor", type ? OptV(PageCursor(c, page, *type)) : json::Value());
    // the lobby's right column (pages 12/13: Preparations, A): open state and its cursor; null on other pages
    json::Value col;
    if (type && (*type == 12 || *type == 13)) {
      if (const auto d = DataAs<model::PageDataView>(c, page)) {
        col = json::Value::Object();
        col.Set("state", OptV(d.lobby_column_state())).Set("cursor", OptV(d.lobby_column_cursor()));
      }
    }
    p.Set("column", std::move(col));
    json::Value st;   // (API 17: the page's state word where the model knows one)
    if (type && *type == kPageResults) {
      const auto d = DataAs<model::PageDataView>(c, page);
      if (d) st = OptV(d.result_state());
    } else if (type && IsReplayPage(*type)) {
      const auto rp = DataAs<model::ReplayPageView>(c, page);
      if (rp) st = OptV(rp.state());
    } else if (type && *type == kPageTeamLobby) {
      const auto d = DataAs<model::PageDataView>(c, page);
      if (d) st = OptV(d.team_lobby_state());
    } else if (type && *type == kPageMainMenu) {   // (API 32)
      const auto d = DataAs<model::PageDataView>(c, page);
      if (d) st = OptV(d.main_state());
    }
    p.Set("state", std::move(st));
    p.Set("form", type && *type == kPageTeamForm ? TeamForm(c, page) : json::Value());
    json::Value own;   // (API 32: the main menu's own message box)
    if (const model::PageDataView d = MainMenuWithBox(*c.m)) {
      const model::MainMenuBoxWordsView words = d.main_box_view().words_view();
      own = json::Value::Object();
      own.Set("text", words ? OptV(words.text()) : json::Value()).Set("kind", words ? OptV(words.kind()) : json::Value());
      own.Set("next", OptV(d.main_box_next()));
    }
    p.Set("box", std::move(own));
  }
  s.Set("page", std::move(p));
  // the START system menu: a stage's window, not a book page (the book stays closed and the stage clock runs)
  json::Value sys;
  const uint32_t w = uiwin::StartWindow();
  if (c.in_stage && w) {
    const model::StartWindowView v(*c.m, w);
    const auto vt = v.vtable(), open = v.open();
    const auto cur = v.cursor(), rows = v.rows();
    // (a freed object can keep its vtable word: its state and row count must make sense too, as hs_menu checks)
    if (vt && *vt == uiwin::kStartWindowVtable && open && (*open == 2 || *open == 3) && rows && *rows > 0) {
      sys = json::Value::Object();
      sys.Set("open", *open == 3).Set("cursor", OptV(cur)).Set("rows", *rows);
    }
  }
  s.Set("sysmenu", std::move(sys));
  s.Set("wheel", c.in_stage ? WheelOf(c) : json::Value());
  json::Value lob;   // (the online lobby's settings: what page 2 and the Create Team form chose)
  if (const model::LobbyView l = model::GameOf(*c.m).lobby_view()) {
    const auto mode = l.mode(), diff = l.difficulty();
    lob = json::Value::Object();
    lob.Set("mode", mode && *mode <= 1 ? json::Value(*mode ? "coop" : "survival") : json::Value());
    lob.Set("hard", diff && (*diff == 1 || *diff == 2) ? json::Value(*diff == 2) : json::Value());
  }
  s.Set("lobby", std::move(lob));
  return Result::Ok(std::move(s));
}

// ---- menu.shop (API 31, T-sense-shop-rows): the shop catalogue pages 60 (buy) and 61 (sell), fields.toml shop_page.
// The row list holds item ids only; each row's price and owned count are the game's own calls, as the pages' updates
// make them: sub_823C9C98(item) -> r3 the price (page 61 pays price >> 2: sub_82438A78's rlwinm 30,2,31) and
// sub_82459238(page +444, item) -> r3 the owned count. buyable is page 60's own refusal test (sub_82432928: the A press
// opens the count prompt unless gold < price or owned >= 9), with the gold it reads (the save's, GameData+13452).
namespace {

constexpr uint32_t kPageShopBuy = 60, kPageShopSell = 61;
constexpr uint32_t kFnShopPrice = 0x823C9C98, kFnShopOwned = 0x82459238;
constexpr uint32_t kShopMostOwned = 9;   // (sub_82432928: cmplwi r3,9 after the owned call)

std::optional<uint32_t> ShopCall(const Ctx& c, uint32_t fn, uint32_t a0, uint32_t a1, int n) {
  if (!c.guest || !c.guest->call) return std::nullopt;
  const uint64_t args[2] = {a0, a1};
  uint64_t r3 = 0;
  if (!c.guest->call(fn, args, n, nullptr, &r3, nullptr)) return std::nullopt;
  return static_cast<uint32_t>(r3);
}

}  // namespace

Result Api_menu_shop(Ctx& c, const json::Value&) {
  model::MenuBookView book;
  const model::MenuPageView page = TopPage(c, &book);
  const auto type = page ? page.type() : std::nullopt;
  if (!type || (*type != kPageShopBuy && *type != kPageShopSell)) return Result::Ok(json::Value());
  const auto s = DataAs<model::ShopPageView>(c, page);
  if (!s) return Result::Ok(json::Value());
  const bool sell = *type == kPageShopSell;
  const auto tab = s.tab();
  const auto count = s.count();
  const auto rows = s.rows();
  const auto rows_end = s.rows_end();
  const auto inv = s.inventory();
  const auto dialog = s.dialog();
  const auto filter = s.filter_open();
  const auto gold = model::SaveOf(*c.m).gold();
  json::Value o = json::Value::Object();
  o.Set("type", *type).Set("mode", sell ? "sell" : "buy").Set("tab", OptV(tab));
  o.Set("cursor", tab ? OptV(s.cursor(static_cast<uint32_t>(*tab))) : json::Value());
  o.Set("top", OptV(s.top())).Set("count", OptV(count));
  o.Set("dialog", dialog ? json::Value(*dialog == 1 ? "count" : "list") : json::Value());
  o.Set("filter_open", filter ? json::Value(*filter != 0) : json::Value());
  o.Set("gold", OptV(gold));
  json::Value list = json::Value::Array();
  // (the rows the vector holds, at most count: a page still being built, or a stale one, gives none)
  uint32_t n = 0;
  if (count && *count > 0 && rows && *rows && rows_end && *rows_end >= *rows && (*rows_end - *rows) % 4 == 0)
    n = std::min<uint32_t>(static_cast<uint32_t>(*count), (*rows_end - *rows) / 4);
  for (uint32_t i = 0; i < n; i++) {
    const auto id = U32At(c, *rows + 4u * i);
    if (!id) break;   // (the list's memory ended: what was read stays)
    json::Value r = json::Value::Object();
    r.Set("row", i);
    SetWithUuid(r, "item", 1, json::Value(*id));
    const bool item = IsItemId(*id);   // (only an item id reaches the game's calls)
    const auto price = item ? ShopCall(c, kFnShopPrice, *id, 0, 1) : std::nullopt;
    const auto owned = item && inv && *inv ? ShopCall(c, kFnShopOwned, *inv, *id, 2) : std::nullopt;
    r.Set("price", price ? json::Value(sell ? (*price >> 2) : *price) : json::Value());
    r.Set("owned", OptV(owned));
    json::Value buyable;
    if (!sell && price && owned && gold) buyable = json::Value(*gold >= *price && *owned < kShopMostOwned);
    r.Set("buyable", std::move(buyable));
    list.Push(std::move(r));
  }
  o.Set("rows", std::move(list));
  return Result::Ok(std::move(o));
}

// The open color picker's entries (API 29): those of looks_picker.h, or the game's own 8 colors for a character without
// looks (its picker is the game's own code: the color is its cursor).
static void SetPicker(json::Value* o, bool open, const std::optional<int32_t>& colour) {
  const LooksSource* s = GetLooksSource();
  json::Value entry, entries, look;
  if (open && s && s->picker && s->find) {
    uint32_t at = 0;
    std::vector<std::string> list;
    if (!s->picker(&at, &list)) {
      list.assign(8, "");
      at = colour && *colour >= 0 && *colour < 8 ? static_cast<uint32_t>(*colour) : 8;
    }
    entries = json::Value::Array();
    for (size_t i = 0; i < list.size(); ++i) {
      json::Value e = json::Value::Object();
      LookInfo l;
      if (list[i].empty()) {
        e.Set("colour", static_cast<uint32_t>(i));
      } else if (list[i] == "custom") {  // (A there makes a palette: no look of its own)
        e.Set("custom", true);
      } else {
        const bool known = s->find(list[i], &l);
        e.Set("look", list[i]).Set("name", known ? json::Value(l.name) : json::Value());
        if (known && l.custom) e.Set("palette_uuid", l.palette.empty() ? json::Value() : json::Value(l.palette));
      }
      entries.Push(std::move(e));
    }
    if (at < list.size()) {
      entry = json::Value(at);
      if (!list[at].empty() && list[at] != "custom") look = json::Value(list[at]);
    }
  }
  o->Set("entry", std::move(entry)).Set("entries", std::move(entries)).Set("look", std::move(look));
}

Result Api_menu_char_select(Ctx& c, const json::Value&) {
  model::MenuBookView book;
  const model::MenuPageView page = TopPage(c, &book);
  const auto type = page ? page.type() : std::nullopt;
  if (!type || *type != kPageCharSelect) return Result::Ok(json::Value());   // (not on Character Select)
  const auto sel = DataAs<model::CharSelectView>(c, page);
  if (!sel) return Result::Ok(json::Value());
  json::Value o = json::Value::Object();
  const auto cursor = sel.cursor(), top = sel.top(), count = sel.count();
  const auto state = sel.state();
  o.Set("cursor", OptV(cursor)).Set("top", OptV(top)).Set("count", OptV(count)).Set("colour", OptV(sel.colour()));
  static const char* const kStates[] = {"list", "colour", "online", "online", "commit", "commit"};
  o.Set("state", state && *state < 6 ? json::Value(kStates[*state]) : json::Value());
  o.Set("state_raw", OptV(state));
  const MenuSource* src = g_menu.load(std::memory_order_acquire);
  std::vector<SelectRowInfo> rows;
  bool identity = true;
  json::Value list, visible;
  if (src && src->select_rows && src->select_rows(sel.addr(), &rows, &identity)) {
    list = json::Value::Array();
    for (size_t i = 0; i < rows.size(); ++i) {
      json::Value r = json::Value::Object();
      r.Set("row", static_cast<uint32_t>(i));
      r.Set("uuid", rows[i].uuid.empty() ? json::Value() : json::Value(rows[i].uuid));
      r.Set("name", rows[i].name).Set("official", rows[i].official).Set("loaded", rows[i].loaded);
      r.Set("run", rows[i].run ? json::Value(rows[i].run) : json::Value());
      list.Push(std::move(r));
    }
    if (top && *top >= 0) {   // (sub_824132B0 draws three rows from the top, wrapping as the list does)
      visible = json::Value::Array();
      const size_t n = rows.size();
      for (size_t k = 0; k < 3 && k < n; ++k) visible.Push(static_cast<uint32_t>((static_cast<size_t>(*top) + k) % n));
    }
  }
  o.Set("identity", identity);
  o.Set("rows", std::move(list));
  o.Set("visible", std::move(visible));
  json::Value note;
  std::string text;
  if (src && src->select_notice) {
    const uint32_t seq = src->select_notice(&text);
    if (seq) {
      note = json::Value::Object();
      note.Set("seq", seq).Set("text", text);
    }
  }
  o.Set("notice", std::move(note));
  SetPicker(&o, state && *state != 0, sel.colour());
  return Result::Ok(std::move(o));
}

std::optional<uint32_t> StageChapterAt(Ctx& c, uint32_t stage_index) {
  const auto mgr = U32At(c, model::Info(model::Global::stage_manager).addr);
  if (!mgr || !*mgr) return std::nullopt;
  const auto list = StageListAt(c, *mgr);
  if (!list || stage_index >= list->count) return std::nullopt;
  const auto entry = U32At(c, list->begin + stage_index * 4);
  return entry ? U32At(c, *entry) : std::nullopt;
}

Result Api_stage_list(Ctx& c, const json::Value&) {
  constexpr uint32_t kEntryName = 0x10, kNameBytes = 32;
  json::Value list = json::Value::Array();
  const auto mgr = U32At(c, model::Info(model::Global::stage_manager).addr);
  if (!mgr || !*mgr) return Result::Ok(std::move(list));  // (not made yet: the title's first frames)
  const auto span = StageListAt(c, *mgr);
  if (!span) return Result::Err("unavailable", "the stage manager's chapter list");
  for (uint32_t i = 0; i < span->count; i++) {
    const uint32_t a = span->begin + 4 * i;
    const auto entry = U32At(c, a);
    const auto chapter = entry ? U32At(c, *entry) : std::nullopt;
    const auto name_at = entry ? U32At(c, *entry + kEntryName) : std::nullopt;
    char name[kNameBytes + 1] = {};
    if (!chapter || !name_at || !c.m->mem()->Read(*name_at, name, kNameBytes))
      return Result::Err("unavailable", "a chapter list entry");
    json::Value o = json::Value::Object();
    o.Set("chapter", *chapter).Set("stage", std::string(name));
    o.Set("chapter_uuid", UuidOrNull(2, *chapter));
    list.Push(std::move(o));
  }
  return Result::Ok(std::move(list));
}

// ---- sound (API 10, T-recomp-fork-api-sound-play)

namespace {

std::atomic<const SoundSource*> g_sound{nullptr};
std::atomic<const StoreSource*> g_store{nullptr};

// The cue handles sound.play gave (the newest kSoundBook; under the API lock: every handler runs under it), so that
// sound.stop stops only cues the API started, never one the game or a mod owns.
constexpr int kSoundBook = 64, kSoundsPerFrame = 16;
uint32_t g_sound_book[kSoundBook];
int g_sound_book_n = 0, g_sound_book_next = 0;
uint64_t g_sound_frame = ~0ull;
int g_sound_frame_n = 0;

bool CueNameOk(const std::string& s) {
  if (s.empty() || s.size() > 63) return false;
  for (char ch : s)
    if (!((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || ch == '_')) return false;
  return true;
}

int SoundBookFind(uint32_t gh) {
  for (int i = 0; i < g_sound_book_n; i++)
    if (g_sound_book[i] == gh) return i;
  return -1;
}

}  // namespace

void SetSoundSource(const SoundSource* s) { g_sound.store(s, std::memory_order_release); }
namespace {
std::atomic<const EnemyGrabSource*> g_enemy_grab{nullptr};
}
void SetEnemyGrabSource(const EnemyGrabSource* s) { g_enemy_grab.store(s, std::memory_order_release); }
const EnemyGrabSource* GetEnemyGrabSource() { return g_enemy_grab.load(std::memory_order_acquire); }
void SetStoreSource(const StoreSource* s) { g_store.store(s, std::memory_order_release); }

// ---- player.hurt's source (API 31, T-sense-player-hp; api_commands.cpp)

namespace {
std::atomic<const HurtSource*> g_hurt{nullptr};
}  // namespace

void SetHurtSource(const HurtSource* s) { g_hurt.store(s, std::memory_order_release); }
const HurtSource* GetHurtSource() { return g_hurt.load(std::memory_order_acquire); }

Result Api_sound_play(Ctx& c, const json::Value& args) {
  const SoundSource* s = g_sound.load(std::memory_order_acquire);
  if (!s || !s->play) return Result::Err("unavailable", "sound");
  const std::string cue = args.Find("cue")->as_string();
  if (!CueNameOk(cue)) return Result::Err("bad args", "cue: [A-Za-z0-9_], 1-63 characters");
  const json::Value* xv = args.Find("x");
  const json::Value* yv = args.Find("y");
  double x = 0, y = 0;
  if (c.in_stage) {
    if (!xv || !yv) return Result::Err("bad args", "x and y: a cue in a stage plays at a world position");
    x = xv->as_number(), y = yv->as_number();
    if (!std::isfinite(x) || !std::isfinite(y) || std::fabs(x) > 2e9 || std::fabs(y) > 2e9)
      return Result::Err("bad args", "x and y: finite, within 2e9");
  }
  if (g_sound_frame != c.frame) g_sound_frame = c.frame, g_sound_frame_n = 0;
  if (g_sound_frame_n >= kSoundsPerFrame) return Result::Err("limit", "16 cues a frame: ask again next frame");
  uint32_t gh = 0xFFFFFFFFu;
  const int r = s->play(cue.c_str(), x, y, &gh);
  if (r < 0) return Result::Err("unavailable", "no game call could be made now");
  g_sound_frame_n++;
  const bool played = gh != 0xFFFFFFFFu;
  json::Value o = json::Value::Object();
  o.Set("played", played);
  o.Set("known", r == 1 ? json::Value(true) : played ? json::Value() : json::Value(false));
  if (played) {
    if (SoundBookFind(gh) < 0) {
      g_sound_book[g_sound_book_next] = gh;
      g_sound_book_next = (g_sound_book_next + 1) % kSoundBook;
      if (g_sound_book_n < kSoundBook) g_sound_book_n++;
    }
    o.Set("handle", static_cast<unsigned long long>(gh));
  } else {
    o.Set("handle", json::Value());
  }
  return Result::Ok(std::move(o));
}

Result Api_sound_stop(Ctx&, const json::Value& args) {
  const SoundSource* s = g_sound.load(std::memory_order_acquire);
  if (!s || !s->stop || !s->alive) return Result::Err("unavailable", "sound");
  const int64_t h = args.Find("handle")->as_int();
  if (h < 0 || h >= 0xFFFFFFFFll) return Result::Err("not found", "not a handle sound.play gave");
  const uint32_t gh = static_cast<uint32_t>(h);
  const int i = SoundBookFind(gh);
  if (i < 0) return Result::Err("not found", "not a handle sound.play gave");
  json::Value o = json::Value::Object();
  const int alive = s->alive(gh);
  if (alive < 0) {
    o.Set("stopped", false).Set("was_playing", json::Value());
    return Result::Ok(std::move(o));
  }
  bool stopped = false;
  if (alive == 1) stopped = s->stop(gh) == 1;
  if (alive == 0 || stopped) g_sound_book[i] = 0xFFFFFFFFu;   // (spent: a second stop answers "not found")
  o.Set("stopped", stopped).Set("was_playing", alive == 1);
  return Result::Ok(std::move(o));
}

// ---- mods' save data (API 10, T-recomp-fork-api-mod-store)

Result Api_store_get(Ctx&, const json::Value& args) {
  const StoreSource* s = g_store.load(std::memory_order_acquire);
  if (!s || !s->info || !s->value || !s->keys) return Result::Err("unavailable", "mod stores");
  const std::string mod = args.Find("mod")->as_string();
  StoreInfo info;
  if (mod.empty() || !s->info(mod, &info)) return Result::Err("not found", "no loaded behaviour mod " + mod);
  json::Value o = json::Value::Object();
  o.Set("mod", info.id);
  o.Set("uuid", info.uuid.empty() ? json::Value() : json::Value(info.uuid));
  o.Set("status", info.status).Set("ready", info.ready).Set("writable", info.writable);
  o.Set("version", static_cast<long long>(info.version)).Set("bytes", static_cast<unsigned long long>(info.bytes));
  o.Set("count", info.count);
  if (const json::Value* k = args.Find("key")) {
    const std::string key = k->as_string();
    if (key.empty() || key.size() > 64) return Result::Err("bad args", "key: 1-64 bytes");
    std::string text;
    if (!s->value(mod, key, &text)) {
      o.Set("value", json::Value());
      return Result::Ok(std::move(o));
    }
    json::Value v;
    std::string error;
    if (!json::Parse(text, &v, &error, 64, text.size())) return Result::Err("unavailable", "the stored value did not parse: " + error);
    o.Set("value", std::move(v));
  } else {
    o.Set("keys", Strings(s->keys(mod)));
  }
  return Result::Ok(std::move(o));
}

// ---- text (API 12)

void SetTextSource(const TextSource* s) { g_text.store(s, std::memory_order_release); }

namespace {
std::string Hex32(uint32_t v) {
  char b[12];
  std::snprintf(b, sizeof b, "0x%08X", v);
  return b;
}
}  // namespace

Result Api_text_key(Ctx&, const json::Value& args) {
  const TextSource* t = g_text.load(std::memory_order_acquire);
  if (!t || !t->id_of) return Result::Err("unavailable", "the mod text table");
  const uint32_t id = t->id_of(args.Find("mod")->as_string(), args.Find("key")->as_string());
  return Result::Ok(id ? json::Value(id) : json::Value());
}

Result Api_text_missing(Ctx&, const json::Value&) {
  const TextSource* t = g_text.load(std::memory_order_acquire);
  if (!t || !t->misses) return Result::Err("unavailable", "the text lookup's port");
  json::Value ids = json::Value::Array();
  for (const TextMissInfo& m : t->misses()) {
    json::Value o = json::Value::Object();
    o.Set("id", m.id).Set("hex", Hex32(m.id)).Set("code", m.code).Set("caller", Hex32(m.caller));
    o.Set("caller2", Hex32(m.caller2)).Set("count", static_cast<unsigned long long>(m.count));
    ids.Push(std::move(o));
  }
  json::Value o = json::Value::Object();
  o.Set("ids", std::move(ids));
  o.Set("dropped", static_cast<unsigned long long>(t->dropped ? t->dropped() : 0));
  return Result::Ok(std::move(o));
}

// ---- looks (API 29, T-recomp-fork-looks)

void SetLooksSource(const LooksSource* s) { g_looks.store(s, std::memory_order_release); }
const LooksSource* GetLooksSource() { return g_looks.load(std::memory_order_acquire); }

// A custom palette's colors: [{row, index, rgb}].
static json::Value Colors(const std::vector<LookColor>& colors) {
  json::Value a = json::Value::Array();
  for (const LookColor& c : colors)
    a.Push(json::Value::Object().Set("row", c.row).Set("index", c.index).Set("rgb", c.rgb));
  return a;
}

void SetLook(json::Value& o, const std::string& look, const std::string& character) {
  const LooksSource* s = GetLooksSource();
  LookInfo l;
  const bool known = !look.empty() && s && s->find && s->find(look, &l);
  o.Set("look_uuid", look.empty() ? json::Value() : json::Value(look));
  o.Set("look_installed", look.empty() || !s || !s->find ? json::Value() : json::Value(known && l.character == character));
  const bool custom = known && l.custom;
  o.Set("palette_uuid", custom && !l.palette.empty() ? json::Value(l.palette) : json::Value());
  o.Set("colors", custom ? Colors(l.colors) : json::Value());
}

Result Api_looks_list(Ctx&, const json::Value& args) {
  const LooksSource* s = GetLooksSource();
  if (!s || !s->list) return Result::Err("unavailable", "looks");
  const auto from = From(args);
  if (!from) return Result::Err("range", "from");
  std::string character;
  const bool one = args.Find("character") != nullptr;
  if (one) {
    int64_t id = 0;
    if (auto r = IdArgOf(3, args, "character", &id)) return *r;
    const json::Value u = UuidOrNull(3, id);
    if (!u.is_string()) return Result::Err("range", "character: no such character");
    character = u.as_string();
  }
  List list;
  json::Value next;
  uint32_t i = 0;   // (counts the asked-for ones)
  for (const LookInfo& l : s->list()) {
    if (one && l.character != character) continue;
    if (i++ < *from) continue;
    json::Value o = json::Value::Object(), names = json::Value::Object();
    for (const auto& [language, name] : l.names) names.Set(language, name);
    o.Set("uuid", l.uuid).Set("character_uuid", l.character).Set("name", l.name).Set("names", std::move(names));
    o.Set("kind", l.custom ? "custom" : l.sprite ? "sprite" : "color").Set("base", l.base).Set("package", l.package);
    o.Set("owner", l.owner.empty() ? json::Value() : json::Value(l.owner));
    if (l.custom) {  // (a palette made in the game: package 0, no owner)
      o.Set("palette_uuid", l.palette.empty() ? json::Value() : json::Value(l.palette));
      o.Set("colors", Colors(l.colors));
    }
    if (!list.Add(std::move(o))) {
      next = json::Value(i - 1);
      break;
    }
  }
  if (!args.Find("from")) return Result::Ok(list.Take());
  json::Value o = json::Value::Object();
  o.Set("looks", list.Take()).Set("next", std::move(next));
  return Result::Ok(std::move(o));
}

// ---- replays and notices (API 17, T-sense-replay-menu)

namespace {

std::atomic<const ReplaySource*> g_replay{nullptr};

// The last notices posted (any thread), numbered from 1 this run.
struct KeptNotice {
  uint32_t seq;
  std::string text;
  std::chrono::steady_clock::time_point at;
};
constexpr size_t kKeptNotices = 32;
std::mutex g_notice_mu;
std::deque<KeptNotice> g_notices;
uint32_t g_notice_seq = 0;

// sub_82430328's states by what the page is doing (OPENHOD_GAME_API.md menu.replays)
const char* ReplayStateName(uint32_t s) {
  static const char* const kNames[] = {
      "start", "list", "scan", "scan", "scan", "scan", "deleting", "deleting", "writing", "writing",
      "reading", "reading", "loading", "ask_load", "ask_load", "closing", "ask_leave", "ask_leave", "closing",
      "ask_save", "ask_save", "closing", "ask_overwrite", "ask_overwrite", "closing", "ask_delete", "ask_delete",
      "closing", "error", "error", "error", "play", "leave", "leave"};
  return s < sizeof kNames / sizeof kNames[0] ? kNames[s] : "other";
}

std::string Hex64(uint64_t v) {
  char b[20];
  std::snprintf(b, sizeof b, "%016llX", static_cast<unsigned long long>(v));
  return b;
}

}  // namespace

void SetReplaySource(const ReplaySource* s) { g_replay.store(s, std::memory_order_release); }

void NoteNotice(const std::string& text) {
  std::lock_guard lock(g_notice_mu);
  if (g_notices.size() >= kKeptNotices) g_notices.pop_front();
  g_notices.push_back({++g_notice_seq, text, std::chrono::steady_clock::now()});
}

Result Api_replay_state(Ctx& c, const json::Value&) {
  const model::ReplayView r = model::ReplayOf(*c.m);
  if (!r) return Result::Ok(json::Value());   // (no replay object: before the game makes it)
  json::Value o = json::Value::Object();
  const auto end = r.stream_end(), pos = r.stream_pos();
  o.Set("mode", OptV(r.mode())).Set("errors", OptV(r.errors())).Set("stream_end", OptV(end));
  o.Set("stream_pos", OptV(pos));
  o.Set("finished", end && pos ? json::Value(*end == *pos) : json::Value());   // (sub_82476868's test)
  o.Set("save_state", OptV(r.save_state())).Set("load_state", OptV(r.load_state()));
  const model::ReplayHeaderView h = r.record_view();
  json::Value hv, chunk;
  if (h) {
    hv = json::Value::Object();
    hv.Set("stream_len", OptV(h.stream_len())).Set("version", OptV(h.version())).Set("chapter", OptV(h.chapter()));
    hv.Set("hard", OptV(h.hard())).Set("character", OptV(h.character()));
    hv.Set("chapter_uuid", UuidOrNull(2, h.chapter() ? int64_t(*h.chapter()) : -1));
    hv.Set("character_uuid", UuidOrNull(3, h.character() ? int64_t(*h.character()) : -1));
    json::Value p = json::Value::Object();
    p.Set("character", OptV(h.p_character())).Set("chapter", OptV(h.p_chapter())).Set("hard", OptV(h.p_hard()));
    p.Set("character_uuid", UuidOrNull(3, h.p_character() ? int64_t(*h.p_character()) : -1));
    p.Set("chapter_uuid", UuidOrNull(2, h.p_chapter() ? int64_t(*h.p_chapter()) : -1));
    json::Value eq = json::Value::Array();
    json::Value equ = json::Value::Array();
    for (uint32_t k = 0; k < 15; ++k) {
      eq.Push(OptV(h.p_equip(k)));
      equ.Push(UuidOrNull(1, h.p_equip(k) ? int64_t(*h.p_equip(k)) : -1));
    }
    p.Set("equip", std::move(eq));
    p.Set("equip_uuid", std::move(equ));
    hv.Set("profile", std::move(p));
    const ReplaySource* src = g_replay.load(std::memory_order_acquire);
    const json::Value* who = hv.Find("character_uuid");
    const std::string character = who->is_string() ? who->as_string() : std::string();
    SetLook(hv, src && src->look ? src->look(ReaderOf(c), h.addr()) : std::string(), character);
    ReplayChunkInfo ci;
    if (src && src->chunk && src->chunk(ReaderOf(c), h.addr(), &ci)) {
      static const char* const kStates[] = {"bad", "none", "ok"};
      chunk = json::Value::Object();
      chunk.Set("state", kStates[ci.state < 0 ? 0 : ci.state > 0 ? 2 : 1]);
      chunk.Set("why", ci.why.empty() ? json::Value() : json::Value(ci.why));
      chunk.Set("partial", ci.partial).Set("table_hash", Hex64(ci.table_hash));
      json::Value nums = json::Value::Array();
      for (const ReplayChunkNumber& n : ci.numbers) {
        json::Value e = json::Value::Object();
        e.Set("kind", n.kind >= 0 && n.kind < kIdKindCount ? json::Value(kIdKinds[n.kind]) : json::Value(n.kind));
        e.Set("number", n.number).Set("uuid", n.uuid).Set("required", n.required);
        nums.Push(std::move(e));
      }
      chunk.Set("numbers", std::move(nums));
      chunk.Set("inventory", static_cast<unsigned long long>(ci.inventory));
      chunk.Set("mastery", static_cast<unsigned long long>(ci.mastery));
    }
  }
  o.Set("header", std::move(hv));
  o.Set("chunk", std::move(chunk));
  return Result::Ok(std::move(o));
}

Result Api_menu_replays(Ctx& c, const json::Value&) {
  model::MenuBookView book;
  const model::MenuPageView page = TopPage(c, &book);
  const auto type = page ? page.type() : std::nullopt;
  if (!type || !IsReplayPage(*type)) return Result::Ok(json::Value());   // (no replay page on top)
  const auto rp = DataAs<model::ReplayPageView>(c, page);
  if (!rp) return Result::Ok(json::Value());
  json::Value o = json::Value::Object();
  const auto state = rp.state();
  const auto list = rp.list();
  o.Set("type", *type).Set("variant", OptV(rp.variant())).Set("state", OptV(state));
  o.Set("state_name", state ? json::Value(ReplayStateName(*state)) : json::Value());
  o.Set("list", OptV(list));
  const uint32_t l = list ? static_cast<uint32_t>(*list) : 0;
  const auto cursor = list ? rp.cursor(l) : std::nullopt;
  o.Set("top", list ? OptV(rp.top(l)) : json::Value()).Set("cursor", OptV(cursor));
  o.Set("slot", list && cursor ? json::Value(l * 100 + static_cast<uint32_t>(*cursor) + 1) : json::Value());
  const auto saved = rp.saved();
  o.Set("saved", saved ? json::Value(*saved != 0) : json::Value());
  o.Set("answer", OptV(rp.answer())).Set("error_code", OptV(rp.error_code()));
  o.Set("error_message", OptV(rp.error_message()));
  json::Value dlg;
  const model::ReplayDialogView d = rp.dialog_view();
  const model::ReplayDialogBoxView box = d ? d.box_view() : model::ReplayDialogBoxView();
  if (box) {
    dlg = json::Value::Object();
    dlg.Set("message", OptV(box.message())).Set("kind", OptV(box.kind()));
  }
  o.Set("dialog", std::move(dlg));
  json::Value rows;
  if (list) {
    rows = json::Value::Array();
    for (uint32_t row = 0; row < 20; ++row) {
      json::Value e = json::Value::Object();
      const auto present = rp.present(l, row);
      const auto hard = rp.hard(l, row);
      e.Set("row", row).Set("slot", l * 100 + row + 1);
      e.Set("present", present ? json::Value(*present != 0) : json::Value());
      e.Set("status", OptV(rp.status(l, row))).Set("chapter", OptV(rp.chapter(l, row)));
      e.Set("character", OptV(rp.character(l, row))).Set("hard", hard ? json::Value(*hard != 0) : json::Value());
      e.Set("chapter_uuid", UuidOrNull(2, rp.chapter(l, row) ? int64_t(*rp.chapter(l, row)) : -1));
      e.Set("character_uuid", UuidOrNull(3, rp.character(l, row) ? int64_t(*rp.character(l, row)) : -1));
      e.Set("time", OptV(rp.time(l, row)));
      rows.Push(std::move(e));
    }
  }
  o.Set("rows", std::move(rows));
  return Result::Ok(std::move(o));
}

Result Api_ui_notices(Ctx&, const json::Value& args) {
  const json::Value* sv = args.Find("since");
  const int64_t since = sv && !sv->is_null() ? sv->as_int() : 0;
  const auto now = std::chrono::steady_clock::now();
  json::Value list = json::Value::Array();
  uint32_t seq;
  {
    std::lock_guard lock(g_notice_mu);
    seq = g_notice_seq;
    for (const KeptNotice& n : g_notices) {
      if (static_cast<int64_t>(n.seq) <= since) continue;
      json::Value e = json::Value::Object();
      e.Set("seq", n.seq).Set("text", n.text);
      e.Set("age", std::chrono::duration<double>(now - n.at).count());
      list.Push(std::move(e));
    }
  }
  json::Value o = json::Value::Object();
  o.Set("seq", seq);
  o.Set("notices", std::move(list));
  return Result::Ok(std::move(o));
}

}  // namespace hod::api
