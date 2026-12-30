// OpenHoD game API: the reads Game-sense's autoplay needs each frame or each map (T-sense-openhod-api): every player and
// every enemy with all fields in one call, the collision objects the probes test before the cells, and the gimmicks a
// route has to know. Reads only, through the model's views; game-free like api_reads.cpp (the offline test runs them).
//
// Every list comes in pages (api_list.h) and says where to go
// on ("next"), so no list has a fixed limit on how many things a stage may hold.
#include "api_sense.h"

#include "api_list.h"

#include <algorithm>
#include <atomic>
#include <cctype>
#include <optional>
#include <string>
#include <unordered_set>
#include <utility>

namespace hod::api {

namespace {

constexpr uint32_t kBreakWallVt = 0x821E58A0, kEraseWallVt = 0x821E61C8, kWarpMirrorVt = 0x821E7908,
                   kIronMaidenVt = 0x821E6698, kDlcEnemyVt = 0x821E1960;
constexpr uint32_t kCurseShotVt = 0x821EA8B8, kPoisonShotVt = 0x821EA970, kPoisonDropVt = 0x821EAA08,
                   kThirdShotVt = 0x821EAAA0, kCreatureVt = 0x821EA800, kHarpyShotVt = 0x821EC378;

constexpr uint32_t kDlcPart = 0x84, kBankEntry = 0x10C;   // (the stock game's own struct sizes)

template <class T>
json::Value Opt(const std::optional<T>& v) {
  return v ? json::Value(*v) : json::Value();
}

template <class T>
json::Value Flag(const std::optional<T>& v) {
  return v ? json::Value(*v != 0) : json::Value();
}


json::Value Point(const json::Value& x, const json::Value& y) {
  json::Value p = json::Value::Array();
  p.Push(x).Push(y);
  return p;
}

// One gimmick's fields by its class; null for a class stage.gimmicks does not name.
json::Value Gimmick(Ctx& c, uint32_t obj) {
  const auto vt = model::EntityView(*c.m, obj).vtable();
  if (!vt) return json::Value();
  json::Value o = json::Value::Object();
  switch (*vt) {
    case kBreakWallVt: {
      const model::BreakWallView g(*c.m, obj);
      o.Set("kind", "break_wall").Set("state", Opt(g.state())).Set("x", Opt(g.x())).Set("y", Opt(g.y()));
      o.Set("w_px", Opt(g.w())).Set("h_px", Opt(g.h())).Set("hits", Opt(g.hits())).Set("broken", Flag(g.broken()));
      return o;
    }
    case kEraseWallVt: {
      const model::EraseWallView g(*c.m, obj);
      o.Set("kind", "erase_wall").Set("state", Opt(g.state())).Set("x", Opt(g.x())).Set("y", Opt(g.y()));
      o.Set("triggered", Flag(g.triggered()));
      return o;
    }
    case kWarpMirrorVt: {
      const model::WarpMirrorView g(*c.m, obj);
      o.Set("kind", "warp_mirror").Set("state", Opt(g.state())).Set("mode", Opt(g.mode()));
      o.Set("a", Point(Opt(g.ax()), Opt(g.ay()))).Set("b", Point(Opt(g.bx()), Opt(g.by())));
      o.Set("player_end", Opt(g.player_end())).Set("warping", Opt(g.warping()));
      return o;
    }
    case kIronMaidenVt: {
      const model::IronMaidenView g(*c.m, obj);
      o.Set("kind", "iron_maiden").Set("state", Opt(g.state())).Set("x", Opt(g.x())).Set("y", Opt(g.y()));
      const auto trap = g.kind();
      o.Set("trap", trap ? json::Value(*trap == 0) : json::Value());
      json::Value box = json::Value::Array();
      for (uint32_t i = 0; i < 4; i++) box.Push(Opt(g.box(i)));
      o.Set("box", std::move(box));
      const auto held = g.held();
      o.Set("holds", held && *held ? json::Value(HandleText('p', *held)) : json::Value());
      o.Set("fired", Flag(g.fired()));
      return o;
    }
    default:
      return json::Value();
  }
}

// API 33: the game's own name of an enemy whose object has no record, by class: Menace's bombs. No EnemyParam file has
// a LastBomb record, so the setter leaves the object's record pointer (+0xC0) at 0.
constexpr uint32_t kLastBombVt = 0x821E31D8;   // (vt+0x70 = its think 822D7050)

const char* RecordlessName(Ctx& c, uint32_t obj) {
  return model::EntityView(*c.m, obj).vtable().value_or(0) == kLastBombVt ? "LastBomb" : nullptr;
}

// The state words of the base-game enemies tools ask for, by the record name's base ("fafni", "fafni.x"); null
// for every other enemy: the offsets are those classes' own.
json::Value BossWords(Ctx& c, uint32_t obj) {
  auto name = model::EnemyView(*c.m, obj).record_view().name();
  if (!name || name->empty()) {
    const char* own = RecordlessName(c, obj);
    if (!own) return json::Value();
    name = own;
  }
  std::string base = name->substr(0, name->find('.'));
  for (char& ch : base) ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
  const model::BossWordsView b(*c.m, obj);
  json::Value o = json::Value::Object();
  if (base == "fafni" || base == "dra3") {
    o.Set("state", Opt(b.state())).Set("mode", Opt(b.mode()));
  } else if (base == "brau") {
    o.Set("state", Opt(b.state())).Set("mode", Opt(b.sub_step()));
  } else if (base == "last") {
    o.Set("state", Opt(b.state())).Set("mode", Opt(b.pick()));
    o.Set("sub_state", Opt(b.sub_step()));   // (API 33, with part_vx, part_vy)
    o.Set("part_vx", Opt(b.part_vx())).Set("part_vy", Opt(b.part_vy()));
    o.Set("target_x", Opt(b.target_x())).Set("target_y", Opt(b.target_y()));
    o.Set("intro_done", Opt(b.intro_done())).Set("intro_step", Opt(b.intro_step()));
    o.Set("default_target", Opt(b.default_target()));
    o.Set("on_floor", Opt(b.on_floor())).Set("on_ledge", Opt(b.on_ledge()));
  } else if (base == "lastbomb") {   // (API 33)
    o.Set("state", Opt(b.state())).Set("timer", Opt(model::LastBombWordsView(*c.m, obj).timer()));
  } else if (base == "harpy") {   // (API 33)
    const model::HarpyWordsView h(*c.m, obj);
    o.Set("state", Opt(b.state())).Set("sub_state", Opt(b.sub_step())).Set("timer", Opt(h.timer()));
    o.Set("windup_speed", Opt(h.windup_speed())).Set("carries", Flag(h.carries()));
  } else if (base == "puppet") {
    const model::PuppetWordsView p(*c.m, obj);
    o.Set("state", Opt(p.state())).Set("attack", Opt(p.attack())).Set("attack_ready", Flag(p.attack_ready()));
    const auto maiden = p.maiden();
    o.Set("maiden", maiden && *maiden ? json::Value(HandleText('a', *maiden)) : json::Value());
    o.Set("fight", Flag(p.fight())).Set("low_health", Flag(p.low_health()));
  } else if (base == "ya_sk7") {
    const model::NovaWordsView n(*c.m, obj);
    o.Set("state", Opt(n.state())).Set("charge_taken", Flag(n.charge_taken()));
  } else {
    return json::Value();
  }
  return o;
}

// API 33: the name and state words of the enemy shots tools ask for, by class; both null for every other class.
struct ShotInfo {
  json::Value name, words;
};

ShotInfo ShotWords(Ctx& c, uint32_t obj, const std::optional<uint32_t>& vt) {
  const model::ShotWordsView s(*c.m, obj);
  const char* name = nullptr;
  std::optional<float> timer;
  switch (vt.value_or(0)) {
    case kCurseShotVt: name = "brauner_curse"; break;
    case kPoisonShotVt: name = "brauner_poison", timer = s.poison_timer(); break;
    case kPoisonDropVt: name = "brauner_poison_drop"; break;
    case kThirdShotVt: name = "brauner_third"; break;
    case kCreatureVt: name = "brauner_creature", timer = s.creature_timer(); break;
    case kHarpyShotVt: name = "harpy_shot", timer = s.harpy_timer(); break;
    default: return {};
  }
  json::Value w = json::Value::Object();
  w.Set("state", Opt(s.state())).Set("timer", Opt(timer));
  return {json::Value(name), std::move(w)};
}

}  // namespace

// Every player with player.get's fields, so a frame needs no second drain to turn handles into fields.
Result Api_stage_players(Ctx& c, const json::Value&) {
  json::Value list = json::Value::Array();
  for (uint32_t seat = 0; seat <= 5; seat++) {
    const model::PlayerView p = c.m->Player(seat);
    if (!p) continue;
    const auto h = model::EntityView(*c.m, p.addr()).handle();
    if (!h) continue;
    json::Value o = PlayerFieldsOf(c, p.addr());
    o.Set("h", HandleText('p', *h)).Set("seat", seat);
    const auto local = p.is_local();   // (1 this machine's, 2 a remote copy)
    o.Set("local", local ? json::Value(*local == 1) : json::Value()).Set("number", Opt(p.number()));
    list.Push(std::move(o));
  }
  return Result::Ok(std::move(list));
}

Result Api_stage_enemies(Ctx& c, const json::Value& args) {
  const auto from = From(args);
  if (!from) return Result::Err("range", "from");
  const json::Value* ids = args.Find("ids");
  const bool with_ids = ids && ids->as_bool();
  RecordIds rids(c);
  List list;
  json::Value next;
  EachEntity(c, *from, [&](uint32_t i, uint32_t h, uint32_t obj) {
    const auto kind = model::EntityView(*c.m, obj).kind();
    if (!kind || !(*kind & 0x4u) || (*kind & 0x2u)) return true;
    json::Value o = EnemyFieldsOf(c, obj, with_ids ? &rids : nullptr);
    o.Set("h", HandleText('e', h));
    if (const json::Value* k = o.Find("kind_name"); !k || !k->is_string() || k->as_string().empty())
      if (const char* own = RecordlessName(c, obj)) o.Set("name", own);   // (API 33)
    if (json::Value w = BossWords(c, obj); !w.is_null()) o.Set("words", std::move(w));
    if (list.Add(std::move(o))) return true;
    next = json::Value(i);
    return false;
  });
  json::Value o = json::Value::Object();
  o.Set("enemies", list.Take()).Set("next", std::move(next));
  return Result::Ok(std::move(o));
}

Result Api_stage_gimmicks(Ctx& c, const json::Value& args) {
  const auto from = From(args);
  if (!from) return Result::Err("range", "from");
  List list;
  json::Value next;
  EachEntity(c, *from, [&](uint32_t i, uint32_t h, uint32_t obj) {
    json::Value o = Gimmick(c, obj);
    if (o.is_null()) return true;
    o.Set("h", HandleText('a', h));
    if (list.Add(std::move(o))) return true;
    next = json::Value(i);
    return false;
  });
  json::Value o = json::Value::Object();
  o.Set("gimmicks", list.Take()).Set("next", std::move(next));
  return Result::Ok(std::move(o));
}

// The collision objects of every area list, each once (an object can be in several areas' lists). `from` counts the
// distinct objects in list order.
Result Api_stage_solids(Ctx& c, const json::Value& args) {
  const auto from = From(args);
  if (!from) return Result::Err("range", "from");
  const CollisionLock lock(c);
  List list;
  json::Value next;
  std::unordered_set<uint32_t> seen;
  uint32_t n = 0;
  EachArea(c, [&](uint32_t a, const model::CollListView& area) {
    for (const model::CollObjectView& s : c.m->Objects(area)) {
      if (!seen.insert(s.addr()).second || n++ < *from) continue;
      const auto shape = s.shape();
      const model::SolidShapeView sh = shape && model::IsGuestPtr(*shape) ? s.shape_view() : model::SolidShapeView();
      const auto kind = sh ? sh.kind() : std::nullopt;
      json::Value p = json::Value::Array();
      const uint32_t used = !kind ? 0 : *kind == 1 ? 4 : *kind == 2 ? 3 : 8;
      for (uint32_t i = 0; i < used; i++) p.Push(Opt(sh.p(i)));
      json::Value o = json::Value::Object();
      o.Set("key", s.addr()).Set("id", Opt(s.id())).Set("flags", Opt(s.flags())).Set("area", a);
      o.Set("kind", Opt(kind)).Set("p", std::move(p));
      if (!list.Add(std::move(o))) {
        next = json::Value(n - 1);
        return false;
      }
    }
    return true;
  });
  json::Value o = json::Value::Object();
  o.Set("consistent", lock.on()).Set("solids", list.Take()).Set("next", std::move(next));
  return Result::Ok(std::move(o));
}

// The animations an enemy shows. The lists are the game's own vectors; List's size is the only stop, so a list caught
// half-written ends there too.
Result Api_entity_anims(Ctx& c, const json::Value& args) {
  uint32_t kind = 0, obj = 0;
  if (auto err = ResolveEntity(c, args, &kind, &obj)) return *err;
  if (!(kind & 0x4u) || (kind & 0x2u)) return Result::Err("kind", "not an enemy");
  bool complete = true;
  const model::EnemyView e(*c.m, obj);
  List sprites;
  const auto sb = e.sprites_begin(), se = e.sprites_end();
  if (sb && se && *se >= *sb && (*se - *sb) % 4 == 0)
    for (uint32_t at = *sb; at < *se && complete; at += 4) {
      const auto p = model::SpriteSlotView(*c.m, at).sprite();
      json::Value o = json::Value::Object();
      const model::SpriteView s = p ? model::SpriteView(*c.m, *p) : model::SpriteView();
      o.Set("anim", s ? Opt(s.anim()) : json::Value()).Set("flip", s ? Opt(s.flip()) : json::Value());
      o.Set("visible", s ? Flag(s.visible()) : json::Value()).Set("playing", s ? Flag(s.playing()) : json::Value());
      complete = sprites.Add(std::move(o));
    }
  const auto vt = model::EntityView(*c.m, obj).vtable();
  const bool dlc = vt && *vt == kDlcEnemyVt;
  List parts(sprites.bytes());   // (one answer, one line: both lists share its size)
  if (dlc)
    if (const model::DlcModuleView d = model::DlcEnemyView(*c.m, obj).module_view()) {
      const auto pb = d.parts_begin(), pe = d.parts_end();
      if (pb && pe && *pe >= *pb && (*pe - *pb) % kDlcPart == 0)
        for (uint32_t at = *pb; at < *pe && complete; at += kDlcPart) {
          const model::DlcPartView p(*c.m, at);
          json::Value o = json::Value::Object();
          o.Set("anim", Opt(p.anim())).Set("flip", Opt(p.flip()));
          o.Set("visible", Flag(p.visible())).Set("done", Flag(p.done()));
          complete = parts.Add(std::move(o));
        }
    }
  json::Value o = json::Value::Object();
  o.Set("sprites", sprites.Take()).Set("parts", dlc ? parts.Take() : json::Value()).Set("complete", complete);
  return Result::Ok(std::move(o));
}

// The loaded banks of one list. The loader's own thread adds and frees entries: an entry whose handle is 0 is free. A
// name is written before its handle and cleared before it, so a name read while its bank goes can be empty.
Result Api_sound_banks(Ctx& c, const json::Value& args) {
  const std::string kind = args.Find("kind")->as_string();
  if (kind != "sound" && kind != "wave") return Result::Err("range", "kind: sound or wave");
  const auto from = From(args);
  if (!from) return Result::Err("range", "from");
  const bool wave = kind == "wave";
  const model::SoundListsView l = model::SoundListsOf(*c.m);
  const auto capacity = wave ? l.wave_capacity() : l.sound_capacity();
  const auto banks = wave ? l.wave_banks() : l.sound_banks();
  List list;
  json::Value next;
  if (capacity && banks)
    for (uint32_t i = *from; i < *capacity; i++) {
      const uint64_t at = uint64_t(*banks) + uint64_t(i) * kBankEntry;
      if (at + kBankEntry > 0x100000000ull) break;
      const model::SoundBankView b(*c.m, static_cast<uint32_t>(at));
      const auto handle = b.handle();
      if (!handle) break;   // (past readable memory)
      if (!*handle) continue;
      json::Value o = json::Value::Object();
      o.Set("index", i).Set("name", Opt(b.name()));
      if (!list.Add(std::move(o))) {
        next = json::Value(i);
        break;
      }
    }
  json::Value o = json::Value::Object();
  o.Set("loaded", Opt(wave ? l.wave_count() : l.sound_count())).Set("capacity", Opt(capacity));
  o.Set("banks", list.Take()).Set("next", std::move(next));
  return Result::Ok(std::move(o));
}

// The count includes the requests that wait outside the game's ring (ports/soundlists.h), so there is no size to give.
Result Api_sound_requests(Ctx& c, const json::Value&) {
  json::Value o = json::Value::Object();
  o.Set("waiting", Opt(model::SoundLoaderOf(*c.m).live_requests())).Set("capacity", json::Value());
  return Result::Ok(std::move(o));
}

// API 31: the game's cue slots, as Game-sense's memory read (hs_sound.cues) takes them. A slot whose state and name are
// both empty was never claimed and is left out. A name is the raw field: a shorter name written over a longer one keeps
// the old tail (the game copies no NUL), so a cue is matched by its name as a prefix.
Result Api_sound_cues(Ctx& c, const json::Value& args) {
  constexpr uint32_t kCueSlot = 0x364;   // (sub_825CE970 mulli 868)
  const auto from = From(args);
  if (!from) return Result::Err("range", "from");
  const model::CueTableView t = model::CueTableOf(*c.m);
  constexpr uint32_t kCueMax = 0xFFFF;   // (soundcues.h kMostSlots: a larger count is no table, not slots to walk)
  auto count = t.count();
  if (count && *count > kCueMax) count.reset();
  std::atomic_thread_fence(std::memory_order_acquire);   // (the table grows: its count is written last, so read first)
  const auto slots = t.slots();
  List list;
  json::Value next;
  if (count && slots)
    for (uint32_t i = *from; i < *count; i++) {
      const uint64_t at = uint64_t(*slots) + uint64_t(i) * kCueSlot;
      if (at + kCueSlot > 0x100000000ull) break;
      const model::CueSlotView s(*c.m, static_cast<uint32_t>(at));
      const auto state = s.state();
      if (!state) break;   // (past readable memory)
      auto name = s.name();
      if (name)
        for (char& ch : *name)   // (a torn or stale tail: only printable text goes into the answer)
          if (static_cast<unsigned char>(ch) < 0x20 || static_cast<unsigned char>(ch) > 0x7E) ch = '?';
      if (!*state && (!name || name->empty())) continue;
      json::Value o = json::Value::Object();
      o.Set("index", i).Set("state", *state).Set("start", Opt(s.start())).Set("name", Opt(name));
      if (!list.Add(std::move(o))) {
        next = json::Value(i);
        break;
      }
    }
  const auto jp = model::VoiceLanguageOf(*c.m).jp();
  json::Value o = json::Value::Object();
  o.Set("counter", Opt(t.counter())).Set("count", Opt(count)).Set("voice_jp", Flag(jp));
  o.Set("slots", list.Take()).Set("next", std::move(next));
  return Result::Ok(std::move(o));
}

// API 31: the entity table's objects that are neither players nor enemies, as Game-sense's memory reads see them
// (hs_clone.shots: a shot is type word 0x30000 with its owner's handle at +0xA4). x, y and owner are the collider's
// (sub_82481D60, type word 0x30000) and null for any other class; module (+0x180) for every collider, as the memory walk reads it.
Result Api_stage_objects(Ctx& c, const json::Value& args) {
  constexpr uint32_t kColliderType = 0x30000;
  const auto from = From(args);
  if (!from) return Result::Err("range", "from");
  std::optional<uint32_t> want;
  if (const json::Value* tw = args.Find("type_word")) {
    const int64_t n = tw->as_int();
    if (n < 0 || n > 0xFFFFFFFFll) return Result::Err("range", "type_word");
    want = static_cast<uint32_t>(n);
  }
  List list;
  json::Value next;
  EachEntity(c, *from, [&](uint32_t i, uint32_t h, uint32_t obj) {
    const model::EntityView e(*c.m, obj);
    const auto kind = e.kind();
    // (players 0x2, enemies 0x4: the kind bits stage.players / stage.enemies and the handle letters go by; a shot's
    //  wrapper is 0x18, its constructor sets 0x8 | 0x10)
    if (!kind || (*kind & 0x6u)) return true;
    const auto type = e.type_word();
    if (want && (!type || *type != *want)) return true;
    const auto vt = e.vtable();
    json::Value o = json::Value::Object();
    o.Set("h", HandleText('a', h)).Set("kind", *kind).Set("type_word", Opt(type)).Set("vtable", Opt(vt));
    json::Value owner, x, y, vx, vy, module, module_vt;
    ShotInfo shot;
    if (type && *type == kColliderType) {
      const model::ColliderView col(*c.m, obj);
      x = Opt(col.x()), y = Opt(col.y());
      vx = Opt(col.vx()), vy = Opt(col.vy());   // (API 33, with name and words)
      shot = ShotWords(c, obj, vt);
      if (const auto oh = col.owner(); oh && *oh) {
        const uint32_t oo = c.m->EntityOf(*oh);
        const auto ok = oo ? model::EntityView(*c.m, oo).kind() : std::nullopt;
        owner = json::Value(HandleText(ok ? KindLetter(*ok) : 'a', *oh));
      }
      {   // (+0x180 of every collider, as hs_clone.shots reads it: a shot module's wrapper (vtable 0x821EA188) holds
          //  its module there; another class gives whatever word sits there)
        const model::ShotWrapperView w(*c.m, obj);
        const auto mo = w.module();
        if (mo && *mo) module = json::Value(*mo), module_vt = Opt(w.module_view().vtable());
      }
    }
    o.Set("owner", std::move(owner)).Set("x", std::move(x)).Set("y", std::move(y));
    o.Set("module", std::move(module)).Set("module_vtable", std::move(module_vt));
    o.Set("vx", std::move(vx)).Set("vy", std::move(vy));
    o.Set("name", std::move(shot.name)).Set("words", std::move(shot.words));
    if (list.Add(std::move(o))) return true;
    next = json::Value(i);
    return false;
  });
  json::Value o = json::Value::Object();
  o.Set("objects", list.Take()).Set("next", std::move(next));
  return Result::Ok(std::move(o));
}

}  // namespace hod::api
