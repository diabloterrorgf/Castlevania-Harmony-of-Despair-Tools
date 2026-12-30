// OpenHoD: replays by UUID, the game side (replay_ids_game.h).
#include "replay_ids_game.h"

#include <atomic>
#include <mutex>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "../bestiary.h"
#include "../bus.h"
#include "../api/api_ext.h"
#include "../behaviour/bh_host.h"
#include "../chars/chars.h"
#include "../chars/chars_game.h"
#include "../chars/groups.h"
#include "../chars/looks_game.h"
#include "../chars/palette_game.h"
#include "../ids/registry.h"
#include "../items/items_mastery.h"
#include "../items/items_replay.h"
#include "../ports/chapter_unlocks.h"
#include "../ports/port_common.h"
#include "replay_ids.h"
#include "replay_job.h"
#include "replay_step.h"
#include "../texts.h"

extern "C" REX_FUNC(sub_82477BD0);  // (character id, 0: none) -> the installed packages 1 to 32 as bits, and the character's
extern "C" REX_FUNC(sub_823C8C40);  // (item id) -> 0 / the DLC package of its row, -1: no loaded table has it

namespace hod::replayids {
namespace {

using port::L32;
using port::S32;

std::atomic<bool> g_armed{false};
std::atomic<NoticeSink> g_notice{nullptr};

// A replay loaded from a file: its map, kept for the stream at the playback start (the game thread only: the replay
// menu and the stage task both run there).
std::mutex g_mu;
bool g_pending = false;
Map g_pending_map;

// What a replay lacks, for the player: "characters (1), items (2)" in the game's language (the log has DescribeMissing).
std::string SayMissing(const std::vector<Entry>& missing) {
  static constexpr std::pair<Kind, texts::Msg> kWhat[] = {{Kind::Character, texts::Msg::kReplayCharacters},
                                                          {Kind::Chapter, texts::Msg::kReplayChapters},
                                                          {Kind::Item, texts::Msg::kReplayItems},
                                                          {Kind::Enemy, texts::Msg::kReplayEnemies}};
  std::string s;
  for (const auto& [kind, msg] : kWhat) {
    size_t n = 0;
    for (const Entry& e : missing) n += e.kind == kind;
    if (n) s += (s.empty() ? "" : ", ") + texts::Say(msg, {std::to_string(n)});
  }
  return s;
}

void Notice(const std::string& text) {
  if (const NoticeSink n = g_notice.load()) n(text);
}

bool IsOfficial(Kind k, uint32_t n) {
  return k == Kind::Character ? chars::IsOfficialId(n) : ids::IsOfficial(k, n);
}
bool UuidOfRun(Kind k, uint32_t n, Uuid* out) {
  return k == Kind::Character ? chars::Global().UuidOfRun(n, out) : ids::UuidOf(k, n, out);
}

// The one installed character made for a Mod Loader seat (two made for the same one: neither is taken for the other).
bool CharacterOfSeat(uint32_t seat, uint32_t* out) {
  uint32_t found = 0;
  for (const auto& [run, u] : chars::Global().All())
    if (chars::Global().SeatOfRun(run) == seat) {
      if (found) return false;
      found = run;
    }
  if (found) *out = found;
  return found != 0;
}

// This run's numbers (every installed character is in the table: no side effects).
Resolver ThisRun() {
  Resolver r;
  r.official = &IsOfficial;
  r.uuid_of = &UuidOfRun;
  r.index_of = [](Kind k, const Uuid& u, uint32_t* out) {
    return k == Kind::Character ? chars::Global().Lookup(u, out) : ids::IndexOf(k, u, out);
  };
  r.of_seat = &CharacterOfSeat;
  r.table_hash = ids::TableHash();
  return r;
}

// The same for a load, which must not begin without what the replay needs: the item's row in a loaded table, the chapter in the
// stage list (an index past the list's end is what the stage start gets for one that isn't).
Resolver ThisRunLoaded(PPCContext& ctx, uint8_t* base) {
  Resolver r = ThisRun();
  r.loaded = [&ctx, base](Kind k, uint32_t n) {
    if (k == Kind::Item) {
      PPCContext c = ctx;
      c.r3.u64 = n;
      sub_823C8C40(c, base);
      return c.r3.s32 >= 0;
    }
    return k != Kind::Chapter || chapters::online::InStageList(base, n);
  };
  return r;
}

uint32_t ReplayObject(uint8_t* base) { return L32(base, kReplayPtr); }
uint32_t Header(uint8_t* base, uint32_t obj) { return L32(base, obj + 36); }  // H (= +28, the record buffer)

// The extension store the replay in memory plays with: (id, byte) and the recorded character's mastery.
void RecordedStore(uint8_t* base, uint32_t header, std::vector<std::pair<uint32_t, uint8_t>>* inv,
                   std::vector<std::pair<uint32_t, uint32_t>>* mastery) {
  std::vector<items::mastery::Entry> ms;
  if (!items::replay::Recorded(inv, &ms)) return;
  const uint32_t character = chars::GetWideByte(base, header + kProfile + kPCharacter);
  for (const auto& e : ms)
    if (e.character == character) mastery->push_back({e.id, e.points});
}

// Writes the chunk for what the header (and the stream, when stream_len) holds now, with this run's numbers.
// groups: the items in the character's extra slot groups (a recording's start); null: the ones the replay names already.
void WriteChunk(uint8_t* base, uint32_t header, uint32_t stream_len, const Resolver& r, const char* when,
                const std::vector<uint32_t>* groups = nullptr) {
  std::vector<uint32_t> named;
  if (!groups) {
    Chunk old;
    std::string bad;
    if (ReadAt(base, header, &old, &bad) == Read::kOk && GroupItems(old, r, &named)) groups = &named;
  }
  std::vector<std::pair<uint32_t, uint8_t>> inv;
  std::vector<std::pair<uint32_t, uint32_t>> mastery;
  RecordedStore(base, header, &inv, &mastery);
  std::vector<std::string> unnamed;
  Chunk c = Collect(base, header, header + kHeaderArea, stream_len, r, inv, mastery, &unnamed);
  if (groups) SetGroupItems(&c, *groups, r);
  for (const auto& u : unnamed) REXLOG_INFO("openhod: replay: {}: {} has no UUID (kept as its number)", when, u);
  if (c.Empty()) {
    WriteAt(base, header, {});
    return;
  }
  std::vector<uint8_t> bytes = Encode(c, ChunkRoom(base, header));
  Chunk back;
  std::string why;
  Decode(bytes.data(), bytes.size(), &back, &why);
  const auto required = [](const Chunk& k) {
    size_t n = 0;
    for (const Entry& e : k.numbers) n += (e.flags & kRequired) != 0;
    return n;
  };
  if (required(back) < required(c) && ChunkRoom(base, header) < kChunkRoom) {
    // (the numbers the replay needs come first: the custom palette's colors give way, it plays in its base color)
    WriteColors(base, header, {});
    REXLOG_WARN("openhod: replay: {}: no room for the custom palette's colors beside the UUID table: left out", when);
    bytes = Encode(c, ChunkRoom(base, header));
    Decode(bytes.data(), bytes.size(), &back, &why);
  }
  WriteAt(base, header, bytes);
  if (back.flags & kPartial)
    REXLOG_WARN("openhod: replay: {}: the UUID table is full; {} of {} numbers, {} of {} extension items, {} of {} "
                "mastery entries kept",
                when, back.numbers.size(), c.numbers.size(), back.inv.size(), c.inv.size(), back.mastery.size(),
                c.mastery.size());
  REXLOG_INFO("openhod: replay: {}: UUID table written ({} numbers, {} extension items, {} mastery, {} bytes)", when,
              back.numbers.size(), back.inv.size(), back.mastery.size(), bytes.size());
}

// The header and profile to this run's numbers, and the extension store to items::replay.
void ApplyAll(uint8_t* base, uint32_t header, const Chunk& c, const Map& m, const Resolver& r) {
  std::vector<std::pair<uint32_t, uint8_t>> to_ext;
  std::vector<std::pair<uint32_t, uint32_t>> mastery;
  ApplyProfile(base, header, c, m, r, &to_ext, &mastery);
  const uint32_t character = chars::GetWideByte(base, header + kProfile + kPCharacter);
  std::vector<items::mastery::Entry> ms;
  ms.reserve(mastery.size());
  for (const auto& [id, points] : mastery) ms.push_back({character, id, points});
  // (items::replay::Fingerprint reads model + 1000 + id; the profile's inventory is at P + kPInventory)
  const uint64_t fp = items::replay::Fingerprint(base, header + kProfile + kPInventory - 1000);
  items::replay::SetRecorded(std::move(to_ext), std::move(ms), fp);
}

void ClearPending() {
  std::lock_guard lock(g_mu);
  g_pending = false;
  g_pending_map = Map{};
}

// The playing replay's custom palette (chars/palette_set.h Set::replay), published as a run-time look; nullopt: none.
void SetReplayPalette(std::optional<chars::palette::Shared> s) {
  chars::palette::ChangeIf([&](chars::palette::Set& set) {
    if (!set.replay && !s) return false;
    set.replay = std::move(s);
    return true;
  });
}

// The colors of a custom palette worn at the record start, copied into the replay (a later edit or deletion doesn't change
// them); anything else: no block.
void RecordColors(uint8_t* base, uint32_t header, const Uuid& look) {
  std::optional<chars::palette::Shared> s;
  if (chars::looks::IsCustom(look)) chars::palette::Read([&](const chars::palette::Set& set) { s = set.Content(look); });
  WriteColors(base, header, s ? chars::palette::WriteWire(*s) : std::vector<uint8_t>{});
  if (chars::looks::IsCustom(look) && !s)
    REXLOG_WARN("openhod: replay: record: the custom palette {} has no colors here: it plays in its base color",
                ids::Format(look));
}

// items_replay's port of sub_82477D00, after the game's code: a recorded stage's start.
void AfterRecord(uint8_t* base) {
  ClearPending();
  chars::looks::ClearOverride();  // (a recorded stage is no replay)
  chars::groups::SetReplay(std::nullopt);
  SetReplayPalette(std::nullopt);
  const uint32_t obj = ReplayObject(base);
  if (!obj) return;
  const uint32_t header = Header(base, obj);
  if (!header) return;
  const Uuid look = chars::looks::LocalLookUuid(base);
  RecordColors(base, header, look);  // (first: the chunk goes into the room it leaves)
  std::vector<uint32_t> groups;
  Uuid character;
  if (chars::Global().UuidOfRun(chars::GetWideByte(base, header + kProfile + kPCharacter), &character))
    for (const auto& [host, id] : chars::groups::Live(character)) groups.push_back(id);
  WriteChunk(base, header, 0, ThisRun(), "record", &groups);
  WriteLook(base, header, look);
  if (!look.IsNil()) REXLOG_INFO("openhod: replay: record: the player's look is {}", ids::Format(look));
}

// The replay's look for the stage made next (chars/looks.h): its own, or none when it was recorded without one. A custom
// palette's colors come from the replay's block, never from this PC's saved palettes.
void PlayLook(uint8_t* base, uint32_t header) {
  Uuid look;
  std::optional<chars::palette::Shared> colors;
  const bool has = ReadLook(base, header, &look);
  if (has && chars::looks::IsCustom(look)) {
    std::vector<uint8_t> payload;
    chars::palette::Shared s;
    const char* why = "no colors in the replay";
    if (ReadColors(base, header, &payload) && chars::palette::ReadWire(payload.data(), payload.size(), &s, &why)) {
      if (s.content == look) colors = std::move(s);
      else why = "the colors are another palette's";
    }
    if (!colors)
      REXLOG_WARN("openhod: replay: playback: the custom palette {} plays in its base color: {}", ids::Format(look), why);
  }
  SetReplayPalette(std::move(colors));
  if (has)
    REXLOG_INFO("openhod: replay: playback: the player's look is {}{}", ids::Format(look),
                chars::looks::Installed()->Find(look) ? "" : ", not installed here: shown in its color");
  chars::looks::SetOverride(look);
}

// items_replay's port of sub_82478540, after the game's code: a replay's end (its stream's end, or the stage left before).
void AfterEnd(uint8_t*) {
  bestiary::Release();
  chars::groups::SetReplay(std::nullopt);
  chars::looks::ClearOverride();
  SetReplayPalette(std::nullopt);
}

// The stage's end after a replay's: the player's data came back a second time (items_replay.h PutBackAgain).
void AfterPutBackAgain(uint8_t*) {
  bestiary::ReleaseAgain();
  REXLOG_INFO("openhod: replay: what its stage gave after the replay's end is taken back");
}

// A stage begins: the last one's replay is over for good (what the player earns from here on stays).
bus::Result OnStageEnter(bus::HookCall&, void*) {
  items::replay::ForgetEnd();
  bestiary::ForgetReleased();
  return bus::Result::kContinue;
}

void NumbersToThisRun(uint8_t* base);

// The items in the extra slot groups when it was recorded, not the player's now (a replay that doesn't say: the player's).
void PlayGroups(uint8_t* base) {
  std::optional<std::vector<uint32_t>> items;
  const uint32_t obj = ReplayObject(base), header = obj ? Header(base, obj) : 0;
  Chunk c;
  std::string why;
  std::vector<uint32_t> ids;
  if (header && ReadAt(base, header, &c, &why) == Read::kOk && GroupItems(c, ThisRun(), &ids)) items = std::move(ids);
  chars::groups::SetReplay(std::move(items));
}

// items_replay's port of sub_82478148, before the game's code: a replay's start (the stream decompressed).
void BeforePlayback(uint8_t* base) {
  NumbersToThisRun(base);
  PlayGroups(base);
}

void NumbersToThisRun(uint8_t* base) {
  bestiary::Hold();  // (the game's code puts the recording's kill counts into the model next)
  behaviour::HoldStores();
  replaystep::PlaybackStart(base);
  const uint32_t obj = ReplayObject(base);
  if (!obj) return;
  const uint32_t header = Header(base, obj);
  if (!header) return;
  PlayLook(base, header);
  uint32_t len = L32(base, header + kHStreamLen);
  if (len > kStreamMax) len = kStreamMax;
  const uint32_t stream = header + kHeaderArea;
  const Resolver r = ThisRun();

  bool pending = false;
  Map map;
  {
    std::lock_guard lock(g_mu);
    if (g_pending) {
      pending = true;
      map = std::move(g_pending_map);
      g_pending = false;
      g_pending_map = Map{};
    }
  }
  if (pending) {
    const uint32_t n = ApplyStream(base, stream, len, map);
    REXLOG_INFO("openhod: replay: playback: {} equipped ids in the stream to this run's numbers", n);
    WriteChunk(base, header, len, r, "playback");
    return;
  }

  Chunk c;
  std::string why;
  const Read rd = ReadAt(base, header, &c, &why);
  if (rd == Read::kNone) return;  // a stock replay, or one with nothing non-official: its numbers are this run's
  if (rd == Read::kBad) {
    REXLOG_WARN("openhod: replay: playback: the UUID table is damaged ({}); the replay plays with its numbers", why);
    return;
  }
  const Map m = Resolve(c, r);
  if (m.identity) return;
  if (!m.missing_required.empty()) {
    const std::string what = DescribeMissing(m.missing_required);
    REXLOG_WARN("openhod: replay: playback: needs content no longer loaded ({}); it plays with its numbers", what);
    Notice(texts::Say(texts::Msg::kReplayGone, {SayMissing(m.missing_required)}));
    return;
  }
  ApplyAll(base, header, c, m, r);
  const uint32_t n = ApplyStream(base, stream, len, m);
  REXLOG_INFO("openhod: replay: playback: numbers moved this run; header and {} stream ids rewritten", n);
  WriteChunk(base, header, len, r, "playback");
}

}  // namespace

namespace {

// The game API's replay.state chunk (API 17, T-sense-replay-menu): the OHRP chunk in a header area, read through the
// API's guest reads (the drain's game thread), as the load reads it.
bool ApiChunk(const api::GuestRead& read, uint32_t header, api::ReplayChunkInfo* out) {
  const std::vector<uint8_t> room = header ? ReadRoom(read, header) : std::vector<uint8_t>();
  if (room.empty()) return false;
  Chunk c;
  std::string why;
  const Read r = Decode(room.data(), room.size(), &c, &why);
  out->state = r == Read::kOk ? 1 : r == Read::kBad ? -1 : 0;
  out->why = why;
  if (r != Read::kOk) return true;
  out->partial = (c.flags & kPartial) != 0;
  out->table_hash = c.table_hash;
  for (const Entry& e : c.numbers) {
    api::ReplayChunkNumber n;
    n.kind = static_cast<int>(e.kind);
    n.number = e.number;
    n.uuid = ids::Format(e.uuid);
    n.required = (e.flags & kRequired) != 0;
    out->numbers.push_back(std::move(n));
  }
  out->inventory = c.inv.size();
  out->mastery = c.mastery.size();
  return true;
}

std::string ApiLook(const api::GuestRead& read, uint32_t header) {
  std::vector<uint8_t> area(kHeaderArea);   // (ReadLook looks at the trailer only)
  Uuid look;
  if (!header || !read(header + kLookTrailerAt, area.data() + kLookTrailerAt, kLookTrailerBytes)) return {};
  return ReadLook(area.data(), 0, &look) ? ids::Format(look) : std::string();
}

const api::ReplaySource kApiSource{&ApiChunk, &ApiLook};

}  // namespace

void Arm(bool title_update, NoticeSink notice) {
  if (!title_update) {
    REXLOG_INFO("openhod: replay: off (the replay object's hooks are title update 2 addresses)");
    return;
  }
  if (g_armed.exchange(true)) return;
  g_notice.store(notice);
  items::replay::SetHooks(&AfterRecord, &BeforePlayback, &AfterEnd, &AfterPutBackAgain);
  static bus::Owner* owner = bus::RegisterOwner("replays");
  bus::Subscribe(HookId::StageEnter, owner, 0, &OnStageEnter);
  api::SetReplaySource(&kApiSource);
  REXLOG_INFO("openhod: replay: replays name mod content by UUID");
}

// ---- the ports

namespace {

// sub_82478928 (save): before the game copies the header area into the file buffer, the chunk again, with the
// stream's equipment blocks.
void BeforeSave(uint8_t* base) {
  const uint32_t obj = ReplayObject(base);
  if (!obj || L32(base, obj + kObjError) != 0) return;
  const uint32_t header = Header(base, obj);
  if (!header) return;
  uint32_t len = L32(base, header + kHStreamLen);
  if (len > kStreamMax) len = kStreamMax;
  WriteChunk(base, header, len, ThisRun(), "save");
}

// sub_82478AE8 (load), before the game's code. False: refused (the game's code is skipped; +10092 = -1, the menu's
// stock error).
bool BeforeLoad(PPCContext& ctx, uint8_t* base, Chunk* chunk, Map* map, bool* have) {
  *have = false;
  ClearPending();
  chars::looks::ClearOverride();  // (no replay plays while the menu loads one)
  chars::groups::SetReplay(std::nullopt);
  SetReplayPalette(std::nullopt);
  const uint32_t obj = ReplayObject(base);
  if (!obj) return true;
  const uint32_t file = L32(base, obj + kObjFile);
  if (!file) return true;
  std::string why;
  const Read rd = ReadAt(base, file, chunk, &why);
  auto refuse = [&](const std::string& log, const std::string& notice) {
    REXLOG_WARN("openhod: replay: load refused: {}", log);
    S32(base, obj + kObjLoadState, 0xFFFFFFFFu);
    Notice(notice);
    return false;
  };
  if (rd == Read::kBad)
    return refuse("the UUID table is damaged (" + why + ")", texts::Say(texts::Msg::kReplayDamaged));
  const Resolver r = ThisRunLoaded(ctx, base);
  if (rd == Read::kOk) *map = Resolve(*chunk, r);  // (kNone: an empty chunk and map)
  // (a buffer without the replay's magic is no replay: the game's own check refuses it)
  if (L32(base, file) == L32(base, kMagic) && !CharacterPlayable(base, file, *chunk, r, map)) {
    Entry e{Kind::Character, kRequired, port::L8(base, file + kProfile + kPCharacter), Uuid{}};
    map->missing_required.push_back(e);
  }
  if (L32(base, file) == L32(base, kMagic) && !ChapterPlayable(base, file, *chunk, r))
    map->missing_required.push_back(Entry{Kind::Chapter, kRequired, RecordedChapter(base, file), Uuid{}});
  if (L32(base, file) == L32(base, kMagic))
    for (const Entry& e : EquipGone(base, file, *chunk, r)) map->missing_required.push_back(e);
  if (!map->missing_required.empty()) {
    const std::string what = DescribeMissing(map->missing_required);
    return refuse("missing " + what,
                  texts::Say(texts::Msg::kReplayMissing, {SayMissing(map->missing_required)}));
  }
  if (rd == Read::kNone && map->to.empty()) return true;  // (a replay of official content: its numbers are this run's)
  if (!map->missing_optional.empty())
    REXLOG_INFO("openhod: replay: load: {} not installed (its inventory or kill counts are dropped)",
                DescribeMissing(map->missing_optional));
  *have = true;
  return true;
}

// sub_824766A0 (the replay list's verdict on a row: header, its 136-byte copy), after the game's code.
uint32_t AfterListCheck(PPCContext& ctx, uint8_t* base, uint32_t header, uint32_t status) {
  if (status != kListNoPackage) return status;
  PPCContext c = ctx;
  c.r3.u64 = 0;
  sub_82477BD0(c, base);
  return ListStatus(status, L32(base, header + kHPackages), c.r3.u32,
                    [](uint32_t package) { return ids::IsOfficial(Kind::Package, package); });
}

// sub_82478AE8 (load), after the game's code: the header area is in the record buffer when the load started.
void AfterLoad(uint8_t* base, bool have, const Chunk& c, const Map& m) {
  const uint32_t obj = ReplayObject(base);
  // (a load that failed set the state to -1 and left the record buffer as it was: the replay before it is still there,
  //  and what is kept for its character stays right)
  if (!obj || L32(base, obj + kObjLoadState) != 0) return;
  const uint32_t header = Header(base, obj);
  if (!header) return;
  ForgetProfile(header);
  if (!have) return;
  const Resolver r = ThisRun();
  ApplyAll(base, header, c, m, r);
  REXLOG_INFO("openhod: replay: load: {} numbers resolved by UUID{}", m.to.size(),
              m.identity ? " (unchanged)" : "; header rewritten to this run's numbers");
  std::lock_guard lock(g_mu);
  g_pending = true;
  g_pending_map = m;
}

}  // namespace
}  // namespace hod::replayids

extern "C" REX_FUNC(__imp__sub_824766A0);

// sub_824766A0(header copy) -> 0 playable, 1 bad, 2 a package not installed, 3 no header, 4 an old version: the replay list.
PORT_FUNC(sub_824766A0) {
  const uint32_t header = ctx.r3.u32;
  __imp__sub_824766A0(ctx, base);
  if (hod::replayids::g_armed.load())
    ctx.r3.u64 = hod::replayids::AfterListCheck(ctx, base, header, ctx.r3.u32);
}

// sub_82478928(): the replay save (the header area into the file buffer, the stream compressed behind it: replay_job.h).
PORT_FUNC(sub_82478928) {
  if (hod::replayids::g_armed.load()) hod::replayids::BeforeSave(base);
  hod::replayjob::Save(ctx, base);
}

// sub_82478AE8(): the replay load (sums checked, the header area into the record buffer, the decompress started: replay_job.h).
PORT_FUNC(sub_82478AE8) {
  using namespace hod::replayids;
  if (!g_armed.load()) {
    hod::replayjob::Load(ctx, base);
    return;
  }
  Chunk chunk;
  Map map;
  bool have = false;
  if (!BeforeLoad(ctx, base, &chunk, &map, &have)) return;  // (the menu ignores the return value: state 12, then 10092)
  hod::replayjob::Load(ctx, base);
  AfterLoad(base, have, chunk, map);
}
