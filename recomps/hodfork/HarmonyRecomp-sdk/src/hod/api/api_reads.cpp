// OpenHoD game API: the handlers of api.toml's functions (api_gen.h declares one Api_<name> per row). Each reads the
// game through the model's views (model/model.h) under the API lock, at the drain point or in ReadNow; a value whose
// fact is off or unreadable is null. Game-free (the offline test runs them on a fake guest image).
#include <cctype>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <map>
#include <optional>
#include <string>

#include "../chars/rowblocks.h"
#include "../items/items.h"
#include "../items/items_inv.h"
#include "../items/items_mastery.h"
#include "../capacity.h"
#include "../spawn/spawn.h"
#include "api.h"
#include "api_ext.h"
#include "api_gives.h"
#include "api_list.h"
#include "api_sense.h"

namespace hod::api {

namespace {

template <class T>
json::Value Opt(const std::optional<T>& v) {
  return v ? json::Value(*v) : json::Value();
}

// The entity behind a handle argument: its object, or an error (stale: freed, reused or not in the table).
struct Target {
  uint32_t handle = 0, obj = 0, kind = 0;
};

constexpr uint32_t kSoulType = 6;  // items.h: the soul kind (guardian souls are souls)
std::optional<Result> Resolve(Ctx& c, const json::Value& args, Target* t) {
  if (!ParseHandle(*args.Find("h"), &t->handle)) return Result::Err("bad args", "h");
  if (c.handles && c.handles->Stale(t->handle)) return Result::Err("stale", args.Find("h")->as_string());
  t->obj = c.m->EntityOf(t->handle);
  if (!t->obj) return Result::Err("stale", args.Find("h")->as_string());
  const auto kind = model::EntityView(*c.m, t->obj).kind();
  if (!kind) return Result::Err("unavailable", "entity.kind");
  t->kind = *kind;
  return std::nullopt;
}

// Keeps only the asked-for keys of an object (args "fields": an array of names); all of them with no "fields".
json::Value Only(json::Value all, const json::Value& args) {
  const json::Value* want = args.Find("fields");
  if (!want || !want->is_array()) return all;
  json::Value out = json::Value::Object();
  for (const json::Value& w : want->items()) {
    if (!w.is_string()) continue;
    if (const json::Value* v = all.Find(w.as_string())) out.Set(w.as_string(), *v);
  }
  return out;
}

// Whether a player's controller is Jonathan's module's, the one with a skill cost field: Jonathan himself, or a mod
// character made from him. The ctrl's id function (its vtable's entry 144) is `li r3,<id>; blr` in every module's image,
// a mod character's too: its code names the character the module was made for.
bool OnJonathan(Ctx& c, const model::PlayerView& p, const model::PlayerCtrlView& ctrl) {
  constexpr uint32_t kJonathan = 3, kIdEntry = 144 * 4;
  if (p.character() == static_cast<int>(kJonathan)) return true;
  const auto word = [&c](uint32_t at) -> uint32_t {
    uint8_t b[4];
    if (!model::IsGuestPtr(at) || !c.m->mem() || !c.m->mem()->Read(at, b, 4)) return 0;
    return uint32_t(b[0]) << 24 | uint32_t(b[1]) << 16 | uint32_t(b[2]) << 8 | b[3];
  };
  const uint32_t vt = ctrl ? word(ctrl.addr()) : 0, fn = vt ? word(vt + kIdEntry) : 0;
  return fn && word(fn) == (0x38600000u | kJonathan) && word(fn + 4) == 0x4E800020u;
}

// "<drive>:<path>" of the file a sprite was made from, as the game's file manager keeps it.
std::optional<std::string> SpriteFile(Ctx& c, const model::FileSpriteView& sprite) {
  constexpr uint32_t kNameBytes = 144;
  const auto file = sprite ? sprite.file() : std::nullopt;
  const model::FileManagerView files = model::FileManagerOf(*c.m);
  const auto names = files.names();
  // (a number can be far above the count: ports/filetable.h)
  if (!file || *file < 0 || !names) return std::nullopt;
  const model::FileNameView name(*c.m, *names + static_cast<uint32_t>(*file) * kNameBytes);
  const auto drive = name.drive(), path = name.path();
  if (!drive || !path || path->empty()) return std::nullopt;
  return *drive + ":" + *path;
}

// Whether `file` ("<drive>:<path>") is the package file `path`, as the game compares names: without case.
bool IsFile(const std::string& file, const std::string& path) {
  const size_t colon = file.find(':');
  if (colon == std::string::npos || file.size() - colon - 1 != path.size()) return false;
  for (size_t i = 0; i < path.size(); ++i)
    if (std::tolower(static_cast<unsigned char>(file[colon + 1 + i])) != std::tolower(static_cast<unsigned char>(path[i])))
      return false;
  return true;
}

// A custom palette's body, made in memory beside the character's own (chars/palette_files.h): ".../u<10 hex digits>.opd".
bool IsCustomFile(const std::string& file) {
  const size_t slash = file.find_last_of("/\\:");
  const std::string name = file.substr(slash == std::string::npos ? 0 : slash + 1);
  if (name.size() != 15 || (name[0] != 'u' && name[0] != 'U')) return false;
  for (size_t i = 1; i < 11; ++i)
    if (!std::isxdigit(static_cast<unsigned char>(name[i]))) return false;
  return name.compare(11, 4, ".opd") == 0 || name.compare(11, 4, ".OPD") == 0;
}

// What a player's body is drawn with (API 29).
void SetBody(Ctx& c, uint32_t obj, json::Value* o) {
  const model::PlayerView p(*c.m, obj);
  const model::FileSpriteView sprite = p.body_sprite_view();
  const auto file = SpriteFile(c, sprite);
  o->Set("colour", Opt(p.colour())).Set("palette_row", sprite ? Opt(sprite.palette_row()) : json::Value());
  o->Set("body_file", Opt(file));
  json::Value look;
  if (const LooksSource* s = GetLooksSource(); s && s->player)
    for (uint32_t slot = 0; slot <= 5; slot++) {
      if (c.m->Player(slot).addr() != obj) continue;
      LookInfo l;
      if (s->player(slot, &l) && (!file || (l.custom ? IsCustomFile(*file) : IsFile(*file, l.body)))) look = json::Value(l.uuid);
      break;
    }
  o->Set("look_uuid", std::move(look));
}

// The sounds a player's module queued in its last update (hs_audio.sound_queue's read): a vector of u32 ids that the
// next update empties. Null when it can't be one (a module not up yet, a torn read).
json::Value SoundQueue(Ctx& c, const model::PlayerCtrlView& ctrl) {
  constexpr uint32_t kMost = 32;   // (hs_audio.SQ_MOST: more is no queue of one update)
  const auto b = ctrl.sound_queue_begin(), e = ctrl.sound_queue_end();
  if (!b || !e || *e < *b || (*e - *b) % 4 || (*e - *b) / 4 > kMost) return json::Value();
  json::Value ids = json::Value::Array();
  for (uint32_t at = *b; at < *e; at += 4) {
    const auto id = model::SoundIdView(*c.m, at).id();
    if (!id) return json::Value();
    ids.Push(*id);
  }
  return ids;
}

json::Value PlayerFields(Ctx& c, uint32_t obj) {
  const model::PlayerView p(*c.m, obj);
  const model::PlayerCtrlView ctrl = p.ctrl_view();
  const model::PlayerStatsView stats = ctrl.stats_view();
  json::Value o = json::Value::Object();
  o.Set("x", Opt(p.x()));
  o.Set("y", Opt(p.y()));
  o.Set("centre_x", Opt(p.centre_x()));
  o.Set("centre_y", Opt(p.centre_y()));
  o.Set("state", Opt(ctrl.state()));
  o.Set("prev_state", Opt(ctrl.prev_state()));
  const auto left = ctrl.facing_left();
  o.Set("facing_left", left ? json::Value(*left != 0) : json::Value());
  o.Set("hp", Opt(stats.hp()));
  o.Set("hp_max", Opt(c.m->HpMax(stats)));
  o.Set("mp", Opt(stats.mp()));
  const auto mp_base = stats.mp_max_base(), mp_bonus = stats.mp_max_bonus();
  o.Set("mp_max", mp_base && mp_bonus ? json::Value(*mp_base + *mp_bonus) : json::Value());
  o.Set("body_x", Opt(stats.body_x()));
  const auto character = PlayerCharacterRead(c, obj);   // (its UUID beside it: API 21)
  o.Set("character", Opt(character));
  o.Set("character_uuid", character ? UuidOrNull(3, *character) : json::Value());
  const model::LoadoutView lo = p.equipment_view();
  o.Set("item", lo ? Opt(lo.slot(14)) : json::Value()).Set("item_count", lo ? Opt(lo.item_count()) : json::Value());
  o.Set("item_lock", Opt(p.item_lock()));
  const auto flags = p.message_flags(), soul = p.guardian_object();
  o.Set("item_message", flags ? json::Value((*flags & 4u) != 0) : json::Value());
  o.Set("guardian_out", soul ? json::Value(*soul != 0) : json::Value());
  o.Set("skill_cost", OnJonathan(c, p, ctrl) ? Opt(ctrl.skill_cost()) : json::Value());
  const auto held = p.held_by(), prompt = p.use_prompt();
  o.Set("held", held ? json::Value(*held != 0) : json::Value());
  o.Set("use_prompt", prompt ? json::Value(*prompt != 0 && *prompt != 0xFFFFFFFFu) : json::Value());
  o.Set("hit_lock", Opt(p.hit_lock()));
  o.Set("invulnerable", Opt(p.invulnerable()));
  const auto x0 = p.hurt_x0(), y0 = p.hurt_y0(), x1 = p.hurt_x1(), y1 = p.hurt_y1();
  if (x0 && y0 && x1 && y1) {
    json::Value hurt = json::Value::Array();
    hurt.Push(*x0).Push(*y0).Push(*x1).Push(*y1);
    o.Set("hurt", std::move(hurt));
  } else {
    o.Set("hurt", json::Value());
  }
  o.Set("hurt_kind", Opt(ctrl.hurt_kind()));
  SetBody(c, obj, &o);
  // API 31: the controller's and the body block's motion words, and every equipment slot
  o.Set("next_state", Opt(ctrl.next_state())).Set("motion", Opt(ctrl.motion())).Set("gravity", Opt(ctrl.gravity()));
  o.Set("ma_on", Opt(ctrl.ma_on())).Set("ma_state", Opt(ctrl.ma_state())).Set("ma_art", Opt(ctrl.ma_art()));
  o.Set("ma_cost", Opt(ctrl.ma_cost()));
  o.Set("attack_kind", Opt(ctrl.attack_kind())).Set("attack_request", Opt(ctrl.attack_request()));
  o.Set("attack_phase", Opt(ctrl.attack_phase())).Set("can_act", Opt(ctrl.can_act()));
  o.Set("attack_attrs", Opt(p.attack_attrs())).Set("guard_slot", Opt(p.guard_slot()));
  o.Set("vx", Opt(stats.vx())).Set("vy", Opt(stats.vy())).Set("body_ax", Opt(stats.ax())).Set("body_g", Opt(stats.g()));
  json::Value equipment;
  if (lo) {
    equipment = json::Value::Array();
    for (uint32_t s = 0; s < 15; s++) equipment.Push(Opt(lo.slot(s)));   // (the loadout's 15 slots, fields.toml)
  }
  o.Set("equipment", std::move(equipment));
  // API 33: the animation its motion table gives for the motion running, and the sounds its last update queued
  const auto motion = ctrl.motion();
  o.Set("motion_anim", motion && *motion >= 0 && *motion < 268 ? Opt(p.motion_anim(*motion)) : json::Value());
  o.Set("sound_queue", SoundQueue(c, ctrl));
  return o;
}

json::Value EnemyFields(Ctx& c, uint32_t obj, RecordIds* ids) {
  const model::EnemyView e(*c.m, obj);
  json::Value o = json::Value::Object();
  o.Set("x", Opt(e.x()));
  o.Set("y", Opt(e.y()));
  o.Set("vx", Opt(e.vx()));
  o.Set("vy", Opt(e.vy()));
  o.Set("facing", Opt(e.facing()));
  o.Set("hp", Opt(e.hp()));
  o.Set("hp_max", Opt(e.hp_max()));
  const auto dead = e.dead(), dying = e.dying();
  o.Set("dead", dead ? json::Value(*dead != 0) : json::Value());
  o.Set("dying", dying ? json::Value(*dying != 0) : json::Value());
  const auto name = e.record_view().name();
  o.Set("kind_name", Opt(name));
  if (ids) ids->Set(&o, name);
  o.Set("net_id", Opt(e.net_id()));
  o.Set("pending_damage", Opt(e.pending_damage()));
  const auto boss = e.boss();
  o.Set("boss", boss ? json::Value(*boss == 1) : json::Value());
  return o;
}

}  // namespace

json::Value PlayerFieldsOf(Ctx& c, uint32_t obj) { return PlayerFields(c, obj); }
json::Value EnemyFieldsOf(Ctx& c, uint32_t obj, RecordIds* ids) { return EnemyFields(c, obj, ids); }

void RecordIds::Set(json::Value* o, const std::optional<std::string>& name) {
  const IdsSource* ids = GetIdsSource();
  if (!ids || !name) {
    o->Set("record", json::Value()).Set("uuid", json::Value());
    return;
  }
  if (!built_) {
    built_ = true;
    if (ids->records) {
      const model::Model* m = c_.m;
      for (auto& [index, n] : ids->records([m](uint32_t a, void* out, uint32_t len) {
             return m && m->mem() && m->mem()->Read(a, out, len);
           }))
        index_of_.emplace(std::move(n), index);
    }
  }
  const auto it = index_of_.find(*name);
  if (it == index_of_.end()) {
    o->Set("record", json::Value()).Set("uuid", json::Value());
    return;
  }
  std::string u;
  o->Set("record", it->second);
  o->Set("uuid", ids->uuid_of && ids->uuid_of(0, it->second, &u) ? json::Value(u) : json::Value());
}

// ---- api, game

Result Api_api_describe(Ctx&, const json::Value&) {
  json::Value v;
  std::string err;
  if (!json::Parse(kDescribeJson, &v, &err, 64, std::string_view(kDescribeJson).size())) return Result::Err("internal", "the schema: " + err);
  return Result::Ok(std::move(v));
}

Result Api_game_version(Ctx& c, const json::Value&) {
  json::Value o = json::Value::Object();
  o.Set("openhod", c.id->openhod);
  json::Value range = json::Value::Array();
  range.Push(kApiOldest).Push(kApiNewest);
  o.Set("game_api", std::move(range));
  o.Set("mod_host_api", c.id->mod_host_api);
  return Result::Ok(std::move(o));
}

Result Api_game_build(Ctx& c, const json::Value&) {
  json::Value o = json::Value::Object();
  o.Set("build", c.id->build);
  json::Value f = json::Value::Array();
  for (const std::string& s : c.id->features) f.Push(s);
  o.Set("features", std::move(f));
  o.Set("model_fields", model::kFieldCount);
  o.Set("model_fields_on", c.m->FieldsOn());
  o.Set("save", c.id->save ? c.id->save() : std::string("real"));
  return Result::Ok(std::move(o));
}

Result Api_game_scene(Ctx& c, const json::Value&) {
  json::Value s = json::Value::Object();
  const auto presence = model::GameOf(*c.m).presence();
  json::Value book;
  if (const model::MenuBookView b = model::UiOf(*c.m).book_view()) {
    book = json::Value::Object();
    book.Set("state", Opt(b.state()));
    const auto slot = b.slot();
    std::optional<uint32_t> type;
    if (slot && *slot <= 3) type = b.page_view(*slot).type();
    book.Set("page_type", Opt(type));
  }
  const bool menu = book.is_object() && !book.Find("page_type")->is_null();
  s.Set("name", c.in_stage ? "stage" : menu ? "menu" : "other");
  s.Set("in_stage", c.in_stage);
  s.Set("presence", Opt(presence));
  s.Set("book", std::move(book));
  s.Set("msgbox", Opt(MsgboxState(*c.m)));
  s.Set("difficulty", Opt(model::GameOf(*c.m).difficulty()));
  return Result::Ok(std::move(s));
}

Result Api_game_frame(Ctx& c, const json::Value&) {
  json::Value o = json::Value::Object();
  o.Set("frame", c.frame);
  o.Set("dt", c.dt);
  return Result::Ok(std::move(o));
}

Result Api_game_mark(Ctx& c, const json::Value& args) {
  std::string text = args.Find("text")->as_string();
  if (text.size() > 200) text.resize(200);
  for (char& ch : text)
    if (static_cast<unsigned char>(ch) < 0x20) ch = ' ';
  if (c.log) c.log(("openhod: api mark " + text).c_str());
  return Result::Ok(true);
}

// ---- stage: direct play (src/hod/play)

namespace {
std::atomic<PlayPoster> g_play_poster{nullptr};

Result PostPlay(const PlayArgs& a) {
  const PlayPoster post = g_play_poster.load(std::memory_order_acquire);
  if (!post) return Result::Err("unavailable", "direct play");
  uint64_t serial = 0;
  if (std::string why = post(a, &serial); !why.empty()) return Result::Err("refused", why);
  json::Value v = json::Value::Object();
  v.Set("queued", true);
  v.Set("play", serial);
  return Result::Ok(std::move(v));
}

std::string StringArg(const json::Value& args, const char* name) {
  const json::Value* v = args.Find(name);
  return v ? v->as_string() : std::string();
}
}  // namespace

void SetPlayPoster(PlayPoster fn) { g_play_poster.store(fn, std::memory_order_release); }
PlayPoster GetPlayPoster() { return g_play_poster.load(std::memory_order_acquire); }

Result Api_stage_play(Ctx&, const json::Value& args) {
  PlayArgs a;
  a.chapter = StringArg(args, "chapter");
  a.character = StringArg(args, "character");
  a.difficulty = StringArg(args, "difficulty");
  a.save = StringArg(args, "save");
  return PostPlay(a);
}

Result Api_stage_restart(Ctx&, const json::Value&) {
  PlayArgs a;
  a.kind = PlayArgs::Kind::kRestart;
  return PostPlay(a);
}

Result Api_stage_reload(Ctx&, const json::Value&) {
  PlayArgs a;
  a.kind = PlayArgs::Kind::kReload;
  return PostPlay(a);
}

// ---- stage

static json::Value StageManagerFields(const model::StageManagerView& s) {
  json::Value o = json::Value::Object();
  o.Set("state", Opt(s.state()));
  o.Set("stage_index", Opt(s.stage_index()));
  o.Set("result", Opt(s.result()));
  o.Set("elapsed", Opt(s.elapsed()));
  o.Set("penalty", Opt(s.penalty()));
  o.Set("limit", Opt(s.limit()));
  return o;
}

// The manager's stage_index as the chapter it plays (API 21): the number and its UUID, null when the list is unreadable.
static void SetStageChapter(Ctx& c, json::Value& o, const model::StageManagerView& s) {
  const auto index = s.stage_index();
  const auto chapter = index && *index >= 0 ? StageChapterAt(c, static_cast<uint32_t>(*index)) : std::nullopt;
  o.Set("chapter", chapter ? json::Value(static_cast<int64_t>(*chapter)) : json::Value());
  o.Set("chapter_uuid", chapter ? UuidOrNull(2, *chapter) : json::Value());
}

Result Api_stage_manager(Ctx& c, const json::Value&) {
  // (not stage-only: with no manager every field is null, as Game-sense's hs_scene reads no manager)
  const model::StageManagerView s = model::StageManagerOf(*c.m);
  if (!s) {
    json::Value o = json::Value::Object();
    for (const char* k : {"state", "stage_index", "result", "elapsed", "penalty", "limit", "chapter", "chapter_uuid"})
      o.Set(k, json::Value());
    return Result::Ok(std::move(o));
  }
  json::Value o = StageManagerFields(s);
  SetStageChapter(c, o, s);
  return Result::Ok(std::move(o));
}

Result Api_stage_current(Ctx& c, const json::Value&) {
  const model::StageManagerView s = model::StageManagerOf(*c.m);
  if (!s) return Result::Err("unavailable", "stage manager");
  json::Value o = json::Value::Object();
  o.Set("state", Opt(s.state()));
  o.Set("stage_index", Opt(s.stage_index()));
  o.Set("result", Opt(s.result()));
  o.Set("elapsed", Opt(s.elapsed()));
  o.Set("penalty", Opt(s.penalty()));
  o.Set("limit", Opt(s.limit()));
  SetStageChapter(c, o, s);
  return Result::Ok(std::move(o));
}

Result Api_stage_size(Ctx& c, const json::Value&) {
  const model::MapHeaderView h = model::StageWorldOf(*c.m).map_view();
  const auto w = h.width(), hh = h.height();
  if (!w || !hh) return Result::Err("unavailable", "map header");
  json::Value o = json::Value::Object();
  o.Set("w", *w).Set("h", *hh).Set("w_px", *w * 16).Set("h_px", *hh * 16);
  return Result::Ok(std::move(o));
}

// entity.spawned (API 14): a spawn ticket's answer (spawn.h Query)
Result Api_entity_spawned(Ctx&, const json::Value& args) {
  const int64_t t = args.Find("ticket")->as_int();
  json::Value o = json::Value::Object();
  const ::hod::spawn::Answer a =
      t > 0 && t <= 0x7FFFFFFF ? ::hod::spawn::Query(static_cast<uint32_t>(t)) : ::hod::spawn::Answer{};
  switch (a.state) {
    case ::hod::spawn::State::kUnknown: o.Set("state", "unknown"); break;
    case ::hod::spawn::State::kPending: o.Set("state", "pending"); break;
    case ::hod::spawn::State::kDone:
      o.Set("state", "done").Set("h", HandleText('e', a.handle)).Set("net_id", static_cast<int64_t>(a.net_id));
      break;
    case ::hod::spawn::State::kRefused:
      o.Set("state", "refused").Set("why", ::hod::spawn::WhyText(a.why));
      break;
  }
  return Result::Ok(std::move(o));
}

// stage.spawn_room (API 14): the stage's enemy list and its run-time spawns (spawn.h Facts and StageCounts)
Result Api_stage_spawn_room(Ctx&, const json::Value&) {
  const ::hod::spawn::Facts f = ::hod::spawn::GetFacts();
  const ::hod::spawn::Counts n = ::hod::spawn::StageCounts();
  json::Value o = json::Value::Object();
  o.Set("used", static_cast<int64_t>(f.list_used)).Set("cap", static_cast<int64_t>(f.list_cap))
      .Set("made", static_cast<int64_t>(n.made)).Set("refused", static_cast<int64_t>(n.refused))
      .Set("applied", static_cast<int64_t>(n.applied));
  return Result::Ok(std::move(o));
}

// stage.capacity (API 25): what the stage holds and what is free (capacity.h); sizes in KiB
Result Api_stage_capacity(Ctx&, const json::Value&) {
  ::hod::capacity::Stage s;
  if (!::hod::capacity::g_look || !::hod::capacity::g_look(&s)) return Result::Err("unavailable", "capacity");
  const auto kib = [](uint64_t bytes) { return static_cast<int64_t>(bytes >> 10); };
  json::Value enemies = json::Value::Object(), rows = json::Value::Object(), memory = json::Value::Object(),
              drawing = json::Value::Object(), o = json::Value::Object();
  enemies.Set("by_room", s.by_room).Set("made", static_cast<int64_t>(s.made)).Set("refused", static_cast<int64_t>(s.refused))
      .Set("why", s.why).Set("needed", static_cast<int64_t>(s.needed))
      .Set("needed_made", static_cast<int64_t>(s.needed_made)).Set("needed_refused", static_cast<int64_t>(s.needed_refused));
  rows.Set("live", static_cast<int64_t>(s.rows_live)).Set("free", static_cast<int64_t>(s.rows_free));
  memory.Set("heap", kib(s.heap)).Set("heap_blocks", static_cast<int64_t>(s.heap_blocks))
      .Set("heap_objects", static_cast<int64_t>(s.heap_objects)).Set("outside", kib(s.outside)).Set("game", kib(s.game))
      .Set("game_pieces", kib(s.game_pieces)).Set("floor", kib(s.floor))
      .Set("budget", s.budget == UINT32_MAX ? int64_t{-1} : kib(s.budget));
  drawing.Set("pictures", static_cast<int64_t>(s.pictures)).Set("commands", kib(s.commands))
      .Set("lists", static_cast<int64_t>(std::max(s.lists[0], s.lists[1]))).Set("list_memory", kib(s.list_bytes))
      .Set("left_out", static_cast<int64_t>(s.left_out));
  o.Set("enemies", std::move(enemies)).Set("rows", std::move(rows)).Set("memory", std::move(memory))
      .Set("drawing", std::move(drawing));
  return Result::Ok(std::move(o));
}

Result Api_stage_cell(Ctx& c, const json::Value& args) {
  const int64_t x = args.Find("x")->as_int(), y = args.Find("y")->as_int();
  if (x < 0 || y < 0 || x > 0xFFFF || y > 0xFFFF) return Result::Err("range", "x, y");
  const auto cell = c.m->Cell(static_cast<uint32_t>(x), static_cast<uint32_t>(y));
  if (!cell) return Result::Err("range", "off the map");
  json::Value o = json::Value::Object();
  o.Set("code", *cell & 0xFF).Set("room", *cell >> 8);
  return Result::Ok(std::move(o));
}

Result Api_stage_room_at(Ctx& c, const json::Value& args) {
  const double px = args.Find("x")->as_number(), py = args.Find("y")->as_number();
  const double fx = std::floor(px / 16.0), fy = std::floor(py / 16.0);   // (cells are 16 px)
  if (fx < 0 || fy < 0 || fx > 0xFFFF || fy > 0xFFFF) return Result::Err("range", "off the map");
  const auto cell = c.m->Cell(static_cast<uint32_t>(fx), static_cast<uint32_t>(fy));
  if (!cell) return Result::Err("range", "off the map");
  json::Value o = json::Value::Object();
  o.Set("room", *cell >> 8).Set("cx", fx).Set("cy", fy);
  return Result::Ok(std::move(o));
}

// stage.cells (API 18): runs of (room << 8 | code), whole rows, a page of them
// (a row that alone has more runs than fit is still whole: 4,096 cells are at most 4,096 runs, under 48 KiB)
constexpr size_t kCellRuns = 4096;

Result Api_stage_cells(Ctx& c, const json::Value& args) {
  const model::MapHeaderView h = model::StageWorldOf(*c.m).map_view();
  const auto w = h.width(), hh = h.height();
  if (!w || !hh || !*w || !*hh || *w > 4096 || *hh > 4096) return Result::Err("unavailable", "map header");
  const json::Value* from = args.Find("y");
  const int64_t y0 = from ? from->as_int() : 0;
  if (y0 < 0 || y0 >= *hh) return Result::Err("range", "y");
  json::Value runs = json::Value::Array();
  size_t pairs = 0;
  int32_t value = -1;
  uint32_t count = 0, y = static_cast<uint32_t>(y0);
  for (; y < *hh; y++) {
    std::vector<uint16_t> row(*w);
    size_t changes = 0;
    int32_t last = value;
    for (uint32_t x = 0; x < *w; x++) {
      const auto cell = c.m->Cell(x, y);
      if (!cell) return Result::Err("unavailable", "map cells");
      row[x] = *cell;
      changes += *cell != last;
      last = *cell;
    }
    if (y > static_cast<uint32_t>(y0) && pairs + changes > kCellRuns) break;
    for (const uint16_t v : row) {
      if (v == value) {
        count++;
        continue;
      }
      if (count) runs.Push(value).Push(count), pairs++;
      value = v, count = 1;
    }
    if (y == static_cast<uint32_t>(y0)) pairs++;   // (the open run)
  }
  if (count) runs.Push(value).Push(count);
  json::Value o = json::Value::Object();
  o.Set("w", *w).Set("h", *hh).Set("y", y0).Set("rows", static_cast<int64_t>(y) - y0);
  o.Set("runs", std::move(runs)).Set("next", y < *hh ? json::Value(y) : json::Value());
  return Result::Ok(std::move(o));
}

// ---- items in the stage, chests, gives (API 18)

namespace {
constexpr uint32_t kFieldItemVt = 0x821E57A0, kChestVt = 0x821E7700;
constexpr uint32_t kBossChest = 4;   // (chest.style)
constexpr size_t kMaxThings = 200;   // (an answer without `from`, from before API 28)

// The entity table's objects of one class as one answer, each `row`(handle, object) with its "h". With `from` (API 28)
// an object {name: [...], next}; without it the plain array of before, its first kMaxThings.
template <class Row>
Result ThingsOfClass(Ctx& c, const json::Value& args, uint32_t vtable, const char* name, Row row) {
  const auto from = From(args);
  if (!from) return Result::Err("range", "from");
  const bool paged = args.Find("from") != nullptr;
  List list;
  json::Value plain = json::Value::Array(), next;
  EachEntity(c, *from, [&](uint32_t i, uint32_t h, uint32_t obj) {
    if (model::EntityView(*c.m, obj).vtable() != vtable) return true;
    json::Value o = row(h, obj);
    if (!paged) {
      plain.Push(std::move(o));
      return plain.size() < kMaxThings;
    }
    if (list.Add(std::move(o))) return true;
    next = json::Value(i);
    return false;
  });
  if (!paged) return Result::Ok(std::move(plain));
  json::Value o = json::Value::Object();
  o.Set(name, list.Take()).Set("next", std::move(next));
  return Result::Ok(std::move(o));
}

json::Value Flag(const std::optional<uint8_t>& v) { return v ? json::Value(*v != 0) : json::Value(); }

json::Value ItemUuid(uint32_t item) {
  const IdsSource* ids = GetIdsSource();
  std::string u;
  return ids && ids->uuid_of && ids->uuid_of(1, item, &u) ? json::Value(u) : json::Value();
}

// A player's or a thing's handle as text; one that is gone keeps its number, as another entity.
json::Value GiveHandle(Ctx& c, uint32_t h) {
  if (!h) return json::Value();
  const uint32_t obj = c.m->EntityOf(h);
  const auto kind = obj ? model::EntityView(*c.m, obj).kind() : std::nullopt;
  return json::Value(HandleText(kind ? KindLetter(*kind) : 'a', h));
}
}  // namespace

void gives::NoteMessage(const model::Model& m, uint32_t msg) {
  if (!m.mem() || !model::IsGuestPtr(msg)) return;
  uint8_t b[25];
  if (!m.mem()->Read(msg, b, sizeof b)) return;
  auto word = [&b](uint32_t at) {
    return uint32_t(b[at]) << 24 | uint32_t(b[at + 1]) << 16 | uint32_t(b[at + 2]) << 8 | b[at + 3];
  };
  if ((word(4) & kMessageMask) != kMessage) return;
  Give g;
  g.source = word(kOffSource), g.target = word(kOffTarget), g.item = word(kOffItem);
  g.instant = b[kOffInstant] != 0;
  const uint32_t obj = m.EntityOf(g.source);
  g.chest = obj && model::EntityView(m, obj).vtable() == kChestVt;
  Get().Note(g);
}

Result Api_items_field_items(Ctx& c, const json::Value& args) {
  uint32_t table[17];
  uint8_t raw[sizeof table];
  const bool types = c.m->mem() && c.m->mem()->Read(items::kTypeTable, raw, sizeof raw);
  for (int i = 0; types && i < 17; i++)
    table[i] = uint32_t(raw[4 * i]) << 24 | uint32_t(raw[4 * i + 1]) << 16 | uint32_t(raw[4 * i + 2]) << 8 | raw[4 * i + 3];
  return ThingsOfClass(c, args, kFieldItemVt, "items", [&](uint32_t h, uint32_t obj) {
    const model::FieldItemView f(*c.m, obj);
    const auto id = f.item();
    json::Value o = json::Value::Object();
    o.Set("h", HandleText('a', h)).Set("item", Opt(id)).Set("uuid", id ? ItemUuid(*id) : json::Value());
    json::Value type, index;
    if (id && types) {
      const items::Decoded d = items::Decode(table, *id);
      type = json::Value(d.type), index = json::Value(d.index);
    }
    o.Set("type", std::move(type)).Set("index", std::move(index));
    o.Set("x", Opt(f.x())).Set("y", Opt(f.y())).Set("armed", Flag(f.armed())).Set("done", Flag(f.done()));
    return o;
  });
}

Result Api_items_chests(Ctx& c, const json::Value& args) {
  return ThingsOfClass(c, args, kChestVt, "chests", [&](uint32_t h, uint32_t obj) {
    const model::ChestView t(*c.m, obj);
    const auto style = t.style();
    const auto opener = t.opener();
    json::Value o = json::Value::Object();
    o.Set("h", HandleText('a', h)).Set("x", Opt(t.x())).Set("y", Opt(t.y())).Set("style", Opt(style));
    o.Set("boss", style ? json::Value(*style == static_cast<int32_t>(kBossChest)) : json::Value());
    o.Set("state", Opt(t.state())).Set("shown", Flag(t.shown())).Set("opened", Flag(t.opened()));
    o.Set("opener", opener ? GiveHandle(c, *opener) : json::Value());
    json::Value gave;
    if (const auto g = gives::Get().OfChest(h)) {
      gave = json::Value::Object();
      gave.Set("seq", static_cast<int64_t>(g->seq)).Set("item", g->item).Set("uuid", ItemUuid(g->item));
      gave.Set("to", GiveHandle(c, g->target));
    }
    o.Set("gave", std::move(gave));
    return o;
  });
}

Result Api_items_gives(Ctx& c, const json::Value& args) {
  const json::Value* s = args.Find("since");
  const int64_t since = s ? s->as_int() : 0;
  if (since < 0) return Result::Err("range", "since");
  uint64_t seq = 0;
  json::Value list = json::Value::Array();
  for (const gives::Give& g : gives::Get().Since(static_cast<uint64_t>(since), &seq)) {
    json::Value o = json::Value::Object();
    o.Set("seq", static_cast<int64_t>(g.seq)).Set("from", GiveHandle(c, g.source)).Set("chest", g.chest);
    o.Set("to", GiveHandle(c, g.target)).Set("item", g.item).Set("uuid", ItemUuid(g.item)).Set("instant", g.instant);
    list.Push(std::move(o));
  }
  json::Value o = json::Value::Object();
  o.Set("seq", static_cast<int64_t>(seq)).Set("gives", std::move(list));
  return Result::Ok(std::move(o));
}

// ---- players and entities

Result Api_players(Ctx& c, const json::Value&) {
  json::Value list = json::Value::Array();
  for (uint32_t seat = 0; seat <= 5; seat++) {
    const model::PlayerView p = c.m->Player(seat);
    if (!p) continue;
    const auto h = p.addr() ? model::EntityView(*c.m, p.addr()).handle() : std::nullopt;
    if (!h) continue;
    json::Value o = json::Value::Object();
    o.Set("h", HandleText('p', *h));
    o.Set("seat", seat);
    const auto local = p.is_local();
    o.Set("local", local ? json::Value(*local == 1) : json::Value());   // (1 this machine's, 2 a remote copy)
    o.Set("number", Opt(p.number()));
    list.Push(std::move(o));
  }
  return Result::Ok(std::move(list));
}

Result Api_player_get(Ctx& c, const json::Value& args) {
  Target t;
  if (auto err = Resolve(c, args, &t)) return *err;
  if (!(t.kind & 0x2u)) return Result::Err("kind", "not a player");
  return Result::Ok(Only(PlayerFields(c, t.obj), args));
}

// player.loadout (API 7): any player's Loadout and guardian soul as this PC holds them. A remote player's copy has
// the loadout the port applied (ids in this PC's numbering) and the guardian the PAMA replay made.
Result Api_player_loadout(Ctx& c, const json::Value& args) {
  Target t;
  if (auto err = Resolve(c, args, &t)) return *err;
  if (!(t.kind & 0x2u)) return Result::Err("kind", "not a player");
  const model::PlayerView p(*c.m, t.obj);
  const model::LoadoutView lo = p.equipment_view();
  if (!lo) return Result::Err("unavailable", "player.equipment");
  json::Value slots = json::Value::Array();
  json::Value slot_uuids = json::Value::Array();
  for (uint32_t s = 0; s < 15; s++) {
    const auto id = lo.slot(s);
    slots.Push(Opt(id));
    slot_uuids.Push(id ? UuidOrNull(1, static_cast<int64_t>(*id)) : json::Value());  // (API 21)
  }
  json::Value o = json::Value::Object();
  o.Set("slots", std::move(slots));
  o.Set("slot_uuids", std::move(slot_uuids));
  json::Value guardian;
  const auto index = p.guardian();
  if (index && *index >= 0) {
    guardian = json::Value::Object();
    guardian.Set("index", *index);
    guardian.Set("level", Opt(p.guardian_level()));
    // (the soul kind, type 6: the PAMA replay hands the index to sub_824504F0, whose shot is sub_82487EF8(0, index))
    json::Value item;
    uint8_t raw[17 * 4];
    if (c.m->mem() && c.m->mem()->Read(items::kTypeTable, raw, sizeof raw)) {
      uint32_t table[17];
      for (int i = 0; i < 17; i++)
        table[i] = uint32_t(raw[4 * i]) << 24 | uint32_t(raw[4 * i + 1]) << 16 | uint32_t(raw[4 * i + 2]) << 8 | raw[4 * i + 3];
      uint32_t id = 0;
      if (items::IdOf(table, kSoulType, static_cast<uint32_t>(*index), &id)) item = json::Value(double(id));
    }
    guardian.Set("item_uuid", item.is_integer() ? UuidOrNull(1, item.as_int()) : json::Value());
    guardian.Set("item", std::move(item));
  }
  o.Set("guardian", std::move(guardian));
  return Result::Ok(std::move(o));
}

// With `from` (API 28) an object {enemies, next}: every enemy, over as many answers as it takes; `max` ends an answer
// earlier. Without it the plain array of before: the first 64, or max.
Result Api_enemies(Ctx& c, const json::Value& args) {
  constexpr int64_t kPlain = 64;
  const json::Value* alive_arg = args.Find("alive");
  const json::Value* max_arg = args.Find("max");
  const bool alive = alive_arg && alive_arg->as_bool(), paged = args.Find("from") != nullptr;
  const auto from = From(args);
  if (!from) return Result::Err("range", "from");
  int64_t max = max_arg ? std::max<int64_t>(max_arg->as_int(), 0) : paged ? kMaxRows : kPlain;
  if (!paged) max = std::min(max, kPlain);
  if (paged && max < 1) return Result::Err("range", "max");
  List list;
  json::Value plain = json::Value::Array(), next;
  int64_t count = 0;
  RecordIds rids(c);
  if (max > 0)
    EachEntity(c, *from, [&](uint32_t i, uint32_t h, uint32_t obj) {
      const auto kind = model::EntityView(*c.m, obj).kind();
      if (!kind || !(*kind & 0x4u) || (*kind & 0x2u)) return true;
      const model::EnemyView en(*c.m, obj);
      const auto dead = en.dead(), dying = en.dying();
      if (alive && ((dead && *dead) || (dying && *dying))) return true;
      if (count >= max) {   // (paged: one more is there)
        next = json::Value(i);
        return false;
      }
      json::Value o = json::Value::Object();
      o.Set("h", HandleText('e', h));
      const auto name = en.record_view().name();
      o.Set("kind_name", Opt(name));
      rids.Set(&o, name);
      o.Set("x", Opt(en.x())).Set("y", Opt(en.y())).Set("hp", Opt(en.hp()));
      o.Set("dead", dead ? json::Value(*dead != 0) : json::Value());
      count++;
      if (!paged) {
        plain.Push(std::move(o));
        return count < max;
      }
      if (list.Add(std::move(o))) return true;
      next = json::Value(i);
      return false;
    });
  if (!paged) return Result::Ok(std::move(plain));
  json::Value o = json::Value::Object();
  o.Set("enemies", list.Take()).Set("next", std::move(next));
  return Result::Ok(std::move(o));
}

std::optional<Result> ResolveEntity(Ctx& c, const json::Value& args, uint32_t* kind, uint32_t* obj) {
  Target t;
  if (auto err = Resolve(c, args, &t)) return err;
  *kind = t.kind;
  *obj = t.obj;
  return std::nullopt;
}

Result Api_entity_get(Ctx& c, const json::Value& args) {
  Target t;
  if (auto err = Resolve(c, args, &t)) return *err;
  if (t.kind & 0x2u) return Result::Ok(Only(PlayerFields(c, t.obj), args));
  if (t.kind & 0x4u) {
    RecordIds ids(c);
    json::Value o = EnemyFields(c, t.obj, &ids);
    // API 31: its size and grab state (api_ext.h EnemyGrabSource; null without one)
    EnemyGrabInfo g;
    const EnemyGrabSource* src = GetEnemyGrabSource();
    const bool known = src && src->of && src->of(t.obj, &g);
    json::Value size, box;
    if (known && g.has_size) size = json::Value::Array(), size.Push(g.w).Push(g.h);
    if (known && g.has_box) box = json::Value::Array(), box.Push(g.l).Push(g.t).Push(g.r).Push(g.b);
    o.Set("size", std::move(size));
    o.Set("box", std::move(box));
    o.Set("grabbable", known ? json::Value(g.grabbable) : json::Value());
    o.Set("grab_why", known && !g.grabbable ? json::Value(g.why) : json::Value());
    o.Set("grab_allow", known ? json::Value(g.allow) : json::Value());
    o.Set("held", known && g.held ? json::Value(g.held == 1 ? "held" : "thrown") : json::Value());
    o.Set("holder", known && g.held && g.holder ? json::Value(HandleText('p', g.holder)) : json::Value());
    o.Set("held_remote", known && g.held ? json::Value(g.remote) : json::Value());
    return Result::Ok(Only(std::move(o), args));
  }
  json::Value o = json::Value::Object();
  o.Set("kind", t.kind);
  return Result::Ok(Only(std::move(o), args));
}

Result Api_shapes(Ctx& c, const json::Value& args) {
  Target t;
  if (auto err = Resolve(c, args, &t)) return *err;
  // Lock order: the API lock is held; the collision lock is taken inside it, with a bounded wait. Without it the
  // records are read as they are ("consistent": false): a worker may be refilling them.
  // The wait is bounded per drain, not per call: once the budget is spent, later shapes calls only try the lock.
  const CollisionLock lock(c);
  const auto from = From(args);
  if (!from) return Result::Err("range", "from");
  List shapes;
  json::Value next;
  uint32_t n = 0;   // (the owner's own shapes, in list order: what `from` counts)
  static const char* const kRoles[3] = {"attack", "probe", "body"};
  EachArea(c, [&](uint32_t, const model::CollListView& list) {
    for (int side = 0; side < 3; side++) {
      for (const model::CollRecordView& r : c.m->Records(list, side)) {
        const auto owner = r.owner();
        if (!owner || *owner != t.handle || n++ < *from) continue;
        json::Value s = json::Value::Object();
        s.Set("role", kRoles[side]);
        s.Set("area", Opt(r.area()));
        s.Set("id", Opt(r.id()));
        s.Set("flags", Opt(r.flags()));
        const model::ShapeView sh = r.shape_view();
        s.Set("kind", Opt(sh.kind()));
        json::Value p = json::Value::Array();
        for (uint32_t i = 0; i < 8; i++) p.Push(Opt(sh.p(i)));
        s.Set("p", std::move(p));
        if (!shapes.Add(std::move(s))) {
          next = json::Value(n - 1);
          return false;
        }
      }
    }
    return true;
  });
  json::Value o = json::Value::Object();
  o.Set("consistent", lock.on());
  o.Set("shapes", shapes.Take()).Set("next", std::move(next));
  return Result::Ok(std::move(o));
}

// A record's source / owner handle as handle text (its entity's kind letter), or null when 0 or not in the table.
static json::Value RecordHandle(Ctx& c, const std::optional<uint32_t>& h, std::optional<uint32_t>* type_word) {
  if (!h || !*h) return json::Value();
  const uint32_t obj = c.m->EntityOf(*h);
  if (!obj) return json::Value();
  const model::EntityView e(*c.m, obj);
  if (type_word) *type_word = e.type_word();
  const auto kind = e.kind();
  return json::Value(HandleText(kind ? KindLetter(*kind) : 'a', *h));
}

// stage.records: every record of the frame (until API 32 at most 512, or what the pipe's 64 KiB line held; "truncated"
// said so and is always false now).
Result Api_stage_records(Ctx& c, const json::Value&) {
  const CollisionLock lock(c);   // (as shapes takes it: the same per-drain wait budget)
  json::Value records = json::Value::Array();
  const model::StageWorldView w = model::StageWorldOf(*c.m);
  const auto lb = w.area_lists(), le = w.area_lists_end();
  if (lb && le && *le >= *lb && (*le - *lb) % 4 == 0) {
    const uint32_t areas = (*le - *lb) / 4 <= model::Model::kMaxListed ? (*le - *lb) / 4 : 0;   // (more: a torn vector)
    static const char* const kRoles[3] = {"attack", "probe", "body"};
    for (uint32_t a = 0; a < areas; a++) {
      const auto list_addr = w.area_list(a);
      if (!list_addr) break;   // (a torn vector)
      if (!model::IsGuestPtr(*list_addr)) continue;
      const model::CollListView list(*c.m, *list_addr);
      for (int side = 0; side < 3; side++) {
        for (const model::CollRecordView& r : c.m->Records(list, side)) {
          json::Value s = json::Value::Object();
          s.Set("list", static_cast<int>(a));
          s.Set("role", kRoles[side]);
          s.Set("area", Opt(r.area()));
          s.Set("id", Opt(r.id()));
          s.Set("flags", Opt(r.flags()));
          s.Set("source", RecordHandle(c, r.source(), nullptr));
          std::optional<uint32_t> type_word;
          s.Set("owner", RecordHandle(c, r.owner(), &type_word));
          s.Set("owner_type", Opt(type_word));
          const model::ShapeView sh = r.shape_view();
          s.Set("kind", Opt(sh.kind()));
          json::Value p = json::Value::Array();
          for (uint32_t i = 0; i < 8; i++) p.Push(Opt(sh.p(i)));
          s.Set("p", std::move(p));
          records.Push(std::move(s));
        }
      }
    }
  }
  json::Value o = json::Value::Object();
  o.Set("consistent", lock.on());
  o.Set("truncated", false);
  o.Set("records", std::move(records));
  return Result::Ok(std::move(o));
}

// ---- save

// A character with save rows: ids 1-16 (the stock rows), or an installed mod character's number (its own row block).
constexpr const char* kCharacterRange = "character 1-16 or an installed mod character's number";
static bool HasRows(int64_t ch) {
  return (ch >= 1 && ch <= 16) || (ch > 16 && ch <= 0xFFFFFFFFll && chars::RowBlock(static_cast<uint32_t>(ch)) != 0);
}

Result Api_save_equipment(Ctx& c, const json::Value& args) {
  int64_t ch = 0;
  std::string err, detail;
  if (!ResolveIdArg(3, *args.Find("character"), &ch, &err, &detail)) return Result::Err(err, detail);
  if (!HasRows(ch)) return Result::Err("range", kCharacterRange);
  const model::SaveView s = model::SaveOf(*c.m);
  json::Value slots = json::Value::Array();
  const json::Value* want = args.Find("uuids");
  const bool uuids = want && want->as_bool();
  for (uint32_t k = 0; k < 15; k++) {
    const auto item = s.equip(static_cast<uint32_t>(ch), k);
    if (!uuids) {
      slots.Push(Opt(item));
    } else {  // (API 21: each slot as {item, item_uuid})
      json::Value slot = json::Value::Object();
      SetWithUuid(slot, "item", 1, Opt(item));
      slots.Push(std::move(slot));
    }
  }
  return Result::Ok(std::move(slots));
}

Result Api_save_inventory(Ctx& c, const json::Value& args) {
  const json::Value* f = args.Find("from");
  const json::Value* n = args.Find("count");
  const int64_t from = f ? f->as_int() : 0;
  if (from < 0 || from > 8330) return Result::Err("range", "from 0-8330");
  const int64_t count = n ? n->as_int() : 8331 - from;
  if (count < 0 || count > 8331 - from) return Result::Err("range", "count 0 to the end (8331 - from)");
  const model::SaveView s = model::SaveOf(*c.m);
  json::Value list = json::Value::Array();
  for (int64_t i = from; i < from + count; i++) {
    const auto b = s.inventory(static_cast<uint32_t>(i));
    if (!b) return Result::Err("unavailable", "the save model's inventory");
    list.Push(json::Value(static_cast<int>(*b)));
  }
  return Result::Ok(std::move(list));
}

// save.cleared (T-recomp-fork-api-save-cleared, API 16): the cleared bytes save.set_cleared writes (+0x36BC +
// (chapter - 1) * 2 + difficulty). One chapter and difficulty: the byte; one chapter: [normal, hard]; one difficulty:
// chapters 1-32; neither: 32 [normal, hard] pairs. A byte the save model can't give is null. Chapters past the game's 32
// are in the fork's own section (ChapterClears): one by its number, or all of them with `from` (API 28).
Result Api_save_cleared(Ctx& c, const json::Value& args) {
  const json::Value* ch = args.Find("chapter");
  const json::Value* df = args.Find("difficulty");
  int64_t chapter = 0;
  if (ch) {
    if (auto r = IdArgOf(2, args, "chapter", &chapter)) return *r;  // (API 21: a chapter's UUID too)
  }
  const int64_t difficulty = df ? df->as_int() : 0;
  const int64_t last = LastClearChapter();
  if (ch && (chapter < 1 || chapter > last)) return Result::Err("range", "chapter 1-" + std::to_string(last));
  if (df && (difficulty < 0 || difficulty > 1)) return Result::Err("range", "difficulty 0 (Normal) or 1 (Hard)");
  auto byte = [&](int64_t cp, int64_t d) { return Opt(ClearedRead(c, static_cast<uint32_t>(cp), static_cast<uint32_t>(d))); };
  auto pair = [&](int64_t cp) {
    json::Value p = json::Value::Array();
    p.Push(byte(cp, 0));
    p.Push(byte(cp, 1));
    return p;
  };
  if (ch && df) return Result::Ok(byte(chapter, difficulty));
  if (ch) return Result::Ok(pair(chapter));
  if (args.Find("from")) {
    const auto from = From(args);
    if (!from) return Result::Err("range", "from");
    List list;
    json::Value next;
    for (int64_t cp = std::max<int64_t>(*from, 1); cp <= last; cp++) {
      json::Value row = json::Value::Object();
      SetWithUuid(row, "chapter", 2, json::Value(cp));
      row.Set("cleared", df ? byte(cp, difficulty) : pair(cp));
      if (!list.Add(std::move(row))) {
        next = json::Value(cp);
        break;
      }
    }
    json::Value o = json::Value::Object();
    o.Set("chapters", list.Take()).Set("next", std::move(next));
    return Result::Ok(std::move(o));
  }
  json::Value list = json::Value::Array();
  for (int64_t cp = 1; cp <= 32; cp++) list.Push(df ? byte(cp, difficulty) : pair(cp));
  return Result::Ok(std::move(list));
}

Result Api_save_characters(Ctx& c, const json::Value&) {
  json::Value o = json::Value::Object();
  o.Set("local_character", Opt(model::GameOf(*c.m).local_character()));
  o.Set("selected_character", Opt(model::SaveOf(*c.m).selected_character()));
  o.Set("local_character_uuid", o.Find("local_character")->is_integer() ? UuidOrNull(3, o.Find("local_character")->as_int()) : json::Value());
  o.Set("selected_character_uuid",
        o.Find("selected_character")->is_integer() ? UuidOrNull(3, o.Find("selected_character")->as_int()) : json::Value());
  const auto colour = model::GameOf(*c.m).local_colour();
  const json::Value* who = o.Find("local_character_uuid");
  const std::string character = who->is_string() ? who->as_string() : std::string();
  const LooksSource* s = GetLooksSource();
  const std::string look = s && s->chosen && colour && !character.empty() ? s->chosen(character, *colour) : std::string();
  o.Set("colour", Opt(colour));
  SetLook(o, look, character);
  return Result::Ok(std::move(o));
}

// (an item id the save reads take: IsItemId in api_ext.cpp; an extension id's byte and mastery are in the fork's stores
// (items_inv.h, items_mastery.h), which answer 0 for an id no mod has: no game function sees the id)
static bool ReadItem(int64_t item) { return IsItemId(item); }

Result Api_save_owned(Ctx& c, const json::Value& args) {
  int64_t item = 0;
  std::string err, detail;
  if (!ResolveIdArg(1, *args.Find("item"), &item, &err, &detail)) return Result::Err(err, detail);
  if (!ReadItem(item)) return Result::Err("range", "item 0-8330 or an extension id");
  const model::SaveView s = model::SaveOf(*c.m);
  const uint32_t id = static_cast<uint32_t>(item);
  if (items::IsExt(id)) {
    if (!s || !c.m->On(model::Field::save_inventory)) return Result::Err("unavailable", "save.inventory");
    return Result::Ok(static_cast<int>(items::inv::Get(s.addr(), id)));
  }
  const auto n = s.inventory(id);
  if (!n) return Result::Err("unavailable", "save.inventory");
  return Result::Ok(*n);
}

// save.mastery (T-recomp-fork-api-item-ext): a character's points on an item, as the game's read sub_823CA6D8 gives
// them through the fork's port: the save's word at +0x2638 + (c - 1) * 200 + index * 4 (a mod character's: the same
// word of its own row block) for a stock id whose index
// within its kind is below 50 (words are by index: items of two kinds at one index share a word, as in the game), else
// the fork's store (items::mastery::Routed: an extension id, or an index of 50 or more).
Result Api_save_mastery(Ctx& c, const json::Value& args) {
  int64_t ch = 0, item = 0;
  if (auto r = IdArgOf(3, args, "character", &ch)) return *r;
  const bool whole = !args.Find("item");
  if (!whole)
    if (auto r = IdArgOf(1, args, "item", &item)) return *r;
  if (!HasRows(ch)) return Result::Err("range", kCharacterRange);
  if (whole) {   // (API 22: the character's 50 words as the save holds them, by the item's index within its kind)
    const model::SaveView sv = model::SaveOf(*c.m);
    if (!sv || !c.m->On(model::Field::save_mastery)) return Result::Err("unavailable", "save.mastery");
    json::Value list = json::Value::Array();
    for (uint32_t i = 0; i < 50; i++) {
      const auto v = sv.mastery(static_cast<uint32_t>(ch), i);
      list.Push(v ? json::Value(static_cast<double>(*v)) : json::Value());
    }
    return Result::Ok(std::move(list));
  }
  if (item < 1 || !ReadItem(item)) return Result::Err("range", "item 1-8330 or an extension id");
  const model::SaveView s = model::SaveOf(*c.m);
  if (!s || !c.m->On(model::Field::save_mastery)) return Result::Err("unavailable", "save.mastery");
  const uint32_t id = static_cast<uint32_t>(item);
  uint32_t index = 0;
  if (!items::IsExt(id)) {
    uint8_t raw[17 * 4];
    if (!c.m->mem() || !c.m->mem()->Read(items::kTypeTable, raw, sizeof raw))
      return Result::Err("unavailable", "the item type table");
    uint32_t table[17];
    for (int i = 0; i < 17; i++)
      table[i] = uint32_t(raw[4 * i]) << 24 | uint32_t(raw[4 * i + 1]) << 16 | uint32_t(raw[4 * i + 2]) << 8 | raw[4 * i + 3];
    index = items::Decode(table, id).index;
  }
  if (items::IsExt(id) || items::mastery::Routed(id, index))
    return Result::Ok(static_cast<double>(items::mastery::Get(s.addr(), static_cast<uint32_t>(ch), id)));
  const auto w = s.mastery(static_cast<uint32_t>(ch), index);
  if (!w) return Result::Err("unavailable", "save.mastery");
  return Result::Ok(static_cast<double>(*w));
}

Result Api_save_gold(Ctx& c, const json::Value&) {
  const auto g = model::SaveOf(*c.m).gold();
  if (!g) return Result::Err("unavailable", "save.gold");
  return Result::Ok(*g);
}

// ---- camera

Result Api_camera_get(Ctx& c, const json::Value&) {
  const model::CameraView cam = model::CameraOf(*c.m);
  const model::BackbufferView bb = model::BackbufferOf(*c.m);
  json::Value o = json::Value::Object();
  o.Set("zoom", Opt(cam.zoom()));
  o.Set("scroll_x", Opt(cam.scroll_x())).Set("scroll_y", Opt(cam.scroll_y()));
  o.Set("shake_x", Opt(cam.shake_x())).Set("shake_y", Opt(cam.shake_y()));
  o.Set("back_w", Opt(bb.width())).Set("back_h", Opt(bb.height()));
  return Result::Ok(std::move(o));
}

}  // namespace hod::api
