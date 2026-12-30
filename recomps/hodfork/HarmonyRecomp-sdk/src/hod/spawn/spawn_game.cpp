// openhod: enemies spawned at run time, the game side (spawn.h; HoD Tools docs/research/OPENHOD_SPAWN_ENEMY.md §2).
//
// - The drain: the stage task's update entry (hook stage_update, the game's own thread, before the stage's objects
//   update this frame), only while the stage's state machine 82479998 is in state 11: state 10 runs the stage-start
//   pass 8247C3B0, which activates every listed enemy (8224CE60) and moves to 11, so an enemy made later is never
//   activated twice and none is made before the stage's own are active.
// - The call: the game's own spawn sub_8224C478 (the fork's copy-port, lr_spawn.inc) on the drain's register file, in
//   a frame of its own (bh_guestcall.h), r3 = the record name as bytes of that frame (the spawn copies it into a string
//   first), r4/r5 = x/y stage pixels, r6 = facing bit, r7 = parameter word, r8 = 1 (activate now: vt+0x54).
// - Online: the host sends SPN after each spawn that made something (its first net id: spawn.h BeginCall/EndCall);
//   the pump thread keeps a guest's SPNs in order, and its drain applies them (the host's id given to the first
//   store). An SPN for another chapter is dropped; the held ones go at the stage's enter and leave.
#include "spawn.h"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <format>
#include <memory>
#include <mutex>
#include <unordered_set>
#include <vector>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>

#include "../../online/game/chsync_game.h"
#include "../../online/game/game.h"
#include "../../online/game/room.h"
#include "../../online/game/side.h"
#include "../../online/game/vnet.h"
#include "../api/model/model.h"
#include "../api/model/model_game.h"
#include "../behaviour/bh_guestcall.h"
#include "../bus.h"
#include "../enemyrec.h"
#include "../ids/ids_game.h"
#include "../ids/registry.h"
#include "../levelrules/admit.h"
#include "../levelrules/levelrules.h"
#include "../levelrules/lr_mem.h"
#include "../scriptenemy/brain.h"
#include "../scriptenemy/dlccopy.h"
#include "../../online/game/desync.h"
#include "../../online/game/dlckinds.h"
#include "ended.h"
#include "letgo.h"
#include "spawn_game.h"

// (the official ranges: official.inc has no namespace of its own; registry.cpp includes it in hod::ids)
namespace hod::ids::official {
#include "../ids/official.inc"
}

namespace hod::spawn {
namespace {

namespace m = ::hod::api::model;

constexpr uint32_t kSpawn = 0x8224C478;        // the spawn (r3 name, r4 x, r5 y, r6 facing, r7 param, r8 activate)
constexpr uint32_t kTaskBlockAt = 72;          // the stage task's state block (netframe_game.cpp)
constexpr uint32_t kBlockStateAt = 32;         // its state word
constexpr uint32_t kStatePlaying = 11;         // after state 10's stage-start pass 8247C3B0 (8247A84C .. 8247A868)
constexpr uint32_t kEnemyMgr = 0x8291D8F4;     // the enemy manager: +20 / +24 the handle list
constexpr uint32_t kLobbyPtr = 0x82933588 + 19228;   // GameData's lobby: +240 the stage seed (type 4, or the host's own)
constexpr uint32_t kSeedAt = 240;
constexpr uint32_t kHandleAt = 4;             // an enemy's own handle
constexpr uint32_t kDeathToldAt = 554;         // its death was marked for the other PCs in this life (the kill handler)
constexpr uint32_t kSetUpAt = 278;            // its pictures are there and its class's start ran (the base update 82240CB0; DLC and script
                                               // enemies too: their stand-in's update 822527B0 calls it)
constexpr uint32_t kKillEntry = 0x5C;          // the class's death at HP 0 (api_commands.cpp entity.kill)
constexpr uint32_t kNetIdAt = 552;             // an enemy's net id (u16)
constexpr uint32_t kMadeAt = 80, kPlaceAt = 88;   // x, y: where it was made; where it is (0, 0 until its first update: 82243508)
constexpr uint8_t kNameAt = 0xC0;              // the name's bytes in the call's frame (sp + 0xC0 .. +0xCF)

// (an enemy's own handle still names its object, and it isn't dying)
constexpr uint32_t kDeadAt = 0x1D2;            // (dying or dead: desync_game.cpp)
bool ChildLives(uint32_t handle, uint32_t object);

struct Game {
  letgo::Core children{&ChildLives};
  bus::Owner* owner = nullptr;
  // (game thread: the stage hooks)
  bool in_stage = false;
  bool records_read = false;
  uint32_t frames = 0;
  // (pump thread -> game thread)
  std::mutex held_mu;
  HeldSpns held;
  // (the children that ended with their parent, by handle: the kill handler asks on the game's workers)
  std::mutex ended_mu;
  std::unordered_set<uint32_t> ended;
  // (game thread: the Medusa Heads that still get their real area)
  struct Area {
    uint32_t handle = 0, object = 0;
    std::vector<FieldWrite> then;
  };
  std::vector<Area> areas;
  // (game thread)
  uint32_t next_seq = 1;          // the host's SPN numbers
  uint32_t logged = 0, bad_logged = 0;
};

Game& G() {
  static Game* g = new Game();   // never destroyed: a game worker or the pump may still call in at exit
  return *g;
}

uint8_t* Base() {
  auto* memory = REX_GUEST_MEMORY();
  if (!memory) return nullptr;
  return memory->GetView().TranslateVirtual<uint8_t*>(0x82000000) - 0x82000000;
}

bool Be32(uint32_t address, uint32_t* out) {
  const m::Mem* mem = m::Live().mem();
  uint8_t b[4];
  if (!mem || !mem->Read(address, b, 4)) return false;
  *out = (uint32_t(b[0]) << 24) | (uint32_t(b[1]) << 16) | (uint32_t(b[2]) << 8) | b[3];
  return true;
}

bool Be16(uint32_t address, uint16_t* out) {
  const m::Mem* mem = m::Live().mem();
  uint8_t b[2];
  if (!mem || !mem->Read(address, b, 2)) return false;
  *out = static_cast<uint16_t>((b[0] << 8) | b[1]);
  return true;
}

void Log(const std::string& line) { REXLOG_INFO("openhod: spawn: {}", line); }

uint32_t ListSize() {
  uint32_t mgr = 0, b = 0, e = 0;
  if (!Be32(kEnemyMgr, &mgr) || !mgr || !Be32(mgr + 20, &b) || !Be32(mgr + 24, &e) || e < b) return 0;
  return (e - b) / 4;
}

// The stage's facts for the core (the game thread, each stage frame)
void UpdateFacts() {
  Facts f;
  f.in_stage = G().in_stage;
  uint8_t* base = Base();
  uint32_t ch = 0;
  if (base && ::hod::levelrules::mem::StageChapter(base, &ch) && ch <= 0xFFFFFF) {
    f.chapter = static_cast<int32_t>(ch);
    f.mod_chapter = ch > ::hod::ids::official::kOfficialChapterLast;
    // (asked again only for another chapter or a new ids table: this runs every frame, on the game thread)
    static uint32_t of = ~0u, package = 0;
    static std::weak_ptr<const ::hod::ids::Table> with;
    const auto table = ::hod::ids::Current();
    if (of != ch || with.lock() != table) of = ch, with = table, package = f.mod_chapter ? ::hod::ids::PackageOfChapter(ch) : 0;
    f.package = package;
  }
  const m::MapHeaderView h = m::StageWorldOf(m::Live()).map_view();
  if (const auto w = h.width(), hh = h.height(); w && hh) f.w_px = static_cast<int32_t>(*w * 16), f.h_px = static_cast<int32_t>(*hh * 16);
  f.online = ::online::game::InRoom();
  const uint32_t room_host = f.online ? ::online::game::RoomHost() : 0;
  f.host = room_host && room_host == ::online::vnet::SelfAddress();
  f.peers_ok = f.online && ::online::game::RoomHas(kCapability, kVersion);
  const bool agreed = ::hod::admit::Online();   // (the PCs' number counts what was ever asked for, not the list)
  f.list_used = agreed ? ::hod::admit::Entries() : ListSize();
  f.list_cap = agreed ? std::max(::hod::admit::ListMax(), 1u) - 1
               : base && !::hod::admit::Decides() ? ::hod::levelrules::kEnemyListStock : 0;
  SetFacts(f);
}

// The run's records (name, UUID) for the core, at the stage's enter and on its first playing frame (the record map is
// made at the start and on a package change, never in a stage)
void ReadRecords() {
  std::vector<::hod::ids::LoadedRecord> recs;
  std::string why;
  const auto read = [](uint32_t a, void* out, uint32_t n) {
    const m::Mem* mem = m::Live().mem();
    return mem && mem->Read(a, out, n);
  };
  if (!::hod::ids::ReadRecordMap(read, &recs, &why)) {
    Log("the record map could not be read (" + why + "): no run-time spawns this stage");
    return;
  }
  std::sort(recs.begin(), recs.end(), [](const auto& a, const auto& b) { return a.index < b.index; });
  const auto table = ::hod::ids::Current();
  std::vector<Record> out;
  out.reserve(recs.size());
  for (const auto& r : recs) {
    Record rec;
    rec.name = r.name;
    rec.official = ::hod::ids::IsOfficial(::hod::ids::Kind::Enemy, r.index);
    if (::hod::enemyrec::Owner o; ::hod::enemyrec::OwnerOf(r.index, &o)) rec.package = o.package;
    ::hod::ids::Uuid u;
    if (table && table->UuidOf(::hod::ids::Kind::Enemy, r.index, &u)) {
      std::memcpy(rec.uuid, u.b, 16);
      rec.has_uuid = true;
    }
    out.push_back(std::move(rec));
  }
  SetRecords(std::move(out));
}

// The stage task's state (its block's state word); false when it can't be read
bool TaskState(uint32_t task, uint32_t* state) {
  uint32_t block = 0;
  return Be32(task + kTaskBlockAt, &block) && Be32(block + kBlockStateAt, state);
}

struct Made {
  uint32_t handle = 0, obj = 0;
  uint16_t net_id = 0;   // the enemy's own (+552)
  uint16_t first = 0;    // the call's first net id (SPN)
  bool have_first = false;
};

void WriteFields(uint32_t object, const std::vector<FieldWrite>& writes) {
  const m::Mem* mem = m::Live().mem();
  for (const FieldWrite& w : writes) {
    const uint8_t b[4] = {uint8_t(w.value >> 24), uint8_t(w.value >> 16), uint8_t(w.value >> 8), uint8_t(w.value)};
    if (!mem || !mem->Write(object + w.at, b + 4 - w.bytes, w.bytes)) Log(std::format("{:08X}: +{} could not be written", object, w.at));
  }
}
// The Medusa Heads whose first state has run get their real area, before their next think (each playing frame, ahead of the stage's objects)
void Areas() {
  std::erase_if(G().areas, [](const Game::Area& a) {
    uint32_t state = 0;
    if (m::Live().EntityOf(a.handle) != a.object) return true;
    if (!Be32(a.object + kHeadStateAt, &state) || !state) return false;
    WriteFields(a.object, a.then);
    return true;
  });
}

// One call of the game's spawn on this thread's register file. False: not called (no game thread, no stack room).
bool CallSpawn(const std::string& name, int32_t x, int32_t y, uint8_t facing, uint32_t param, bool override_first,
               uint16_t first, Made* out) {
  auto* runtime = REX_RUNTIME();
  if (!runtime) return false;
  const auto found = runtime->FindFunction(kSpawn);
  if (!found || !*found) return false;
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (!bound.ctx || !bound.base) return false;
  // (the frame CallGuest builds: sp = (r1 - kCallFrame) & ~15; the name's bytes at sp + kNameAt, the rest read 0)
  const uint32_t sp = (bound.ctx->r1.u32 - ::hod::behaviour::kCallFrame) & ~15u;
  ::hod::behaviour::CallByte frame[16];
  int nb = 0;
  for (size_t i = 0; i < name.size() && i < kNameMax; i++)
    frame[nb++] = {static_cast<uint8_t>(kNameAt + i), static_cast<uint8_t>(name[i])};
  const uint64_t args[6] = {sp + kNameAt, static_cast<uint32_t>(x), static_cast<uint32_t>(y), facing, param, 1};
  uint64_t r3 = 0;
  BeginCall(override_first, first);
  const bool called = ::hod::behaviour::CallGuest(*bound.ctx, bound.base,
                                                  reinterpret_cast<void (*)(void*, uint8_t*)>(*found), args, 6, &r3,
                                                  nullptr, nullptr, nullptr, frame, nb);
  out->have_first = EndCall(&out->first);
  if (!called) return false;
  out->handle = static_cast<uint32_t>(r3);
  out->obj = out->handle ? m::Live().EntityOf(out->handle) : 0;
  if (out->obj) Be16(out->obj + kNetIdAt, &out->net_id);
  // (it thinks for the first time later in this update at the earliest, on every PC: the drain runs before the stage's objects)
  if (out->obj) {
    // (before that first update the game picks the player it goes for, the nearest to where it is: 8224BB40. From 0, 0 that was the one nearest to
    // the stage's top left corner, and its first state looked and shot at him; the other PCs eased their copies towards 0, 0, too)
    uint32_t at_x = 0, at_y = 0;
    if (Be32(out->obj + kMadeAt, &at_x) && Be32(out->obj + kMadeAt + 4, &at_y)) WriteFields(out->obj, {{kPlaceAt, at_x}, {kPlaceAt + 4, at_y}});
    AreaWrites area = AreaOf(BaseOf(name), x, y, facing, GetFacts().w_px);
    WriteFields(out->obj, area.now);
    if (!area.then.empty()) G().areas.push_back({out->handle, out->obj, std::move(area.then)});
  }
  return true;
}

bool ChildLives(uint32_t handle, uint32_t object) {
  uint8_t dead = 0;
  const m::Mem* mem = m::Live().mem();
  return mem && handle && object && m::Live().EntityOf(handle) == object && mem->Read(object + kDeadAt, &dead, 1) && !dead;
}
// A thing or a boss by its data is nobody's child
bool NoChild(const std::string& enemy, const std::string& record) {
  ::hod::ids::Uuid u;
  const bool by_uuid = ::hod::ids::Parse(enemy, &u);
  for (const auto& k : ::hod::scriptenemy::Kinds())
    if ((k->record == record || (by_uuid && k->uuid == u)) && (k->boss || k->object)) return true;
  const std::string base = BaseOf(record);
  for (const char* big : ::online::game::dlckinds::kBig)   // (the big DLC bosses and their copies: each would be the stage's boss)
    if (base == big) return true;
  return ::hod::scriptenemy::dlccopy::Boss(record);
}
// Who plays this stage. In no room this PC is alone, also while the group is connected (room.h KeepHost has read the list again)
letgo::Who Players(bool online) {
  letgo::Who w;
  w.me = online ? ::online::vnet::SelfAddress() : 1;
  w.host = !online || !::online::game::RoomRole() ? w.me : ::online::game::RoomHost();
  w.run = StageRun();
  return w;
}
// Who decides for an enemy: the owner table where there is one, else the host. 0: not known now
uint32_t DecidesFor(uint16_t net_id, const letgo::Who& w) {
  switch (::online::game::desync::OwnsEnemy(net_id)) {
    case 1: return w.me;
    case 0: return ::online::game::desync::OwnerNow(net_id);
    default: return w.host;
  }
}
void SendTo(uint32_t member, const std::vector<uint8_t>& data) {
  ::online::side::SendKind(kSideKind, member, data.data(), data.size(), ::online::side::Lane::kReliable);
}

bool Ended(uint32_t enemy) {   // (ended.h)
  uint32_t handle = 0;
  std::lock_guard lock(G().ended_mu);
  return !G().ended.empty() && Be32(enemy + kHandleAt, &handle) && G().ended.count(handle);
}
// Its class's own death, as at HP 0. False: not called
bool Die(const letgo::End& e, const m::EnemyView& enemy) {
  auto* runtime = REX_RUNTIME();
  const auto vt = enemy.vtable();
  uint32_t entry = 0;
  if (!runtime || !vt || !Be32(*vt + kKillEntry, &entry)) return false;
  const auto kill = runtime->FindFunction(entry);
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (!kill || !*kill || !bound.ctx || !bound.base || !enemy.set_hp(0.0f)) return false;
  const uint64_t args[1] = {e.object};
  uint64_t r3 = 0;
  return ::hod::behaviour::CallGuest(*bound.ctx, bound.base, reinterpret_cast<void (*)(void*, uint8_t*)>(*kill), args, 1, &r3, nullptr,
                                     nullptr, nullptr, nullptr, 0);
}
// A child whose parent is gone: every PC ends it for itself, so nobody tells the others
void EndChild(const letgo::End& e) {
  const m::EnemyView enemy(m::Live(), e.object);
  const m::Mem* mem = m::Live().mem();
  uint8_t set_up = 0;
  const auto hp = enemy.hp();
  const char* said = "could not be ended";
  if (mem && hp && mem->Read(e.object + kSetUpAt, &set_up, 1)) switch (HowEnds(set_up, *hp)) {
      case HowItEnds::kRemoved:   // (as the game's own sweep of minions 8224C2B0)
        if (enemy.set_dead(1)) said = "is taken away, not shown yet,";
        break;
      case HowItEnds::kBeaten:
        if (Die(e, enemy)) said = "was beaten and ends";
        break;
      case HowItEnds::kEnded: {
        const uint8_t told = 1;
        {
          std::lock_guard lock(G().ended_mu);
          G().ended.insert(e.handle);
        }
        if (mem->Write(e.object + kDeathToldAt, &told, 1) && Die(e, enemy)) {
          said = "ends";
          break;
        }
        std::lock_guard lock(G().ended_mu);   // (it lives on: its end is an ordinary one)
        G().ended.erase(e.handle);
      }
    }
  if (G().logged++ < 64) Log(std::format("enemy {:08X} {} with its parent {}", e.handle, said, e.parent));
}

// The children asked for on this PC and by the others, into `reqs` (the host or a PC alone), and what goes to the others
void Children(const Facts& f, std::vector<Request>* reqs) {
  const letgo::Who who = Players(f.online);
  std::vector<letgo::Make> make;
  std::vector<letgo::Send> send;
  std::vector<letgo::End> end;
  G().children.Update(who, [&](uint16_t id) { return DecidesFor(id, who); }, &make, &send, &end);
  for (const letgo::End& e : end) EndChild(e);
  for (const letgo::Make& c : make) {
    Request r;
    Why w = Why::kOfficial;
    if (!f.mod_chapter || !ChildRequest(c.enemy, c.at.x, c.at.y, c.at.facing, &r, &w) || (NoChild(c.enemy, r.name) && (w = Why::kBoss, true))) {
      G().children.Refused(c);
      if (G().logged++ < 64) Log(std::format("enemy {} can't let go {}: {}", c.parent, c.enemy, WhyText(w)));
      continue;
    }
    r.parent = c.parent, r.entry = c.entry, r.asker = c.asker, r.number = c.number;
    reqs->push_back(std::move(r));
  }
  for (const letgo::Send& s : send) SendTo(s.to, s.data);
}

// The host's (or an offline game's) queued requests
void DrainRequests(std::vector<Request> children) {
  std::vector<Request> reqs = Take();
  reqs.insert(reqs.end(), std::make_move_iterator(children.begin()), std::make_move_iterator(children.end()));
  if (reqs.empty()) return;
  const Facts f = GetFacts();
  const auto Refuse = [](const Request& r, Why w) {
    if (r.parent != kNoParent) G().children.Refused({r.parent, r.entry, r.asker, r.number, {}, {}});
    ::hod::spawn::Refuse(r.ticket, w);
  };
  for (const Request& r : reqs) {
    const bool child = r.parent != kNoParent;   // (this PC makes it: letgo.h)
    // (the facts may have changed since the request: checked again)
    if (!f.mod_chapter) { Refuse(r, Why::kOfficial); continue; }
    if (f.online && !f.host && !child) { Refuse(r, Why::kNotHost); continue; }
    if (f.online && !f.peers_ok && !child) { Refuse(r, Why::kNoPeerSupport); continue; }
    Spn asked;   // (as the guests judge it: the map's size may not have been known when it was asked for)
    asked.x = r.x, asked.y = r.y;
    if (const Why w = SpnAllowed(asked, r.name, true, f); w != Why::kOk) { Refuse(r, w); continue; }
    Made made;
    const uint32_t refused = ::hod::admit::StageCounts().refused;
    if (!CallSpawn(r.name, r.x, r.y, r.facing, r.param, false, 0, &made)) {
      Refuse(r, Why::kFailed);
      Log(std::format("{} at ({}, {}): the spawn could not be called", r.name, r.x, r.y));
      continue;
    }
    if (!made.handle) {
      const bool full = ::hod::admit::StageCounts().refused != refused;   // (only a mod chapter's stage comes here)
      const Why w = full ? Why::kListFull : Why::kFailed;
      Refuse(r, w);
      if (G().logged++ < 64) Log(std::format("{} at ({}, {}): {}", r.name, r.x, r.y, WhyText(w)));
      continue;
    }
    Done(r.ticket, made.handle, made.obj, made.net_id);
    if (child) G().children.Made(r.parent, r.entry, r.asker, r.number, made.handle, made.obj, made.net_id);
    if (G().logged++ < 64)
      Log(std::format("{} at ({}, {}) facing {} param {}: handle {:08X} net id {} (ticket {})", r.name, r.x, r.y,
                      r.facing, r.param, made.handle, made.net_id, r.ticket));
    if (f.online && made.have_first && (!child || ::online::game::RoomRole())) {
      Spn s;
      s.seq = G().next_seq++;
      s.chapter = f.chapter;
      s.net_id = made.first;
      std::memcpy(s.name, r.name.data(), std::min(r.name.size(), kNameMax));
      if (r.has_uuid) std::memcpy(s.uuid, r.uuid, 16);
      s.x = r.x;
      s.y = r.y;
      s.facing = r.facing;
      s.param = r.param;
      s.run = StageRun();
      s.parent = r.parent, s.entry = r.entry, s.asker = r.asker, s.number = r.number;
      const std::vector<uint8_t> wire = Encode(s);
      const uint32_t self = ::online::vnet::SelfAddress();
      int sent = 0, members = 0;
      for (const auto& mem : ::online::vnet::Members()) {   // (SendKind: one member at a time)
        if (!mem.online || !mem.vaddr || mem.vaddr == self) continue;
        members++;
        if (::online::side::SendKind(kSideKind, mem.vaddr, wire.data(), wire.size(), ::online::side::Lane::kReliable))
          sent++;
      }
      if (sent < members) Log(std::format("SPN {} ({}) reached {} of {} members", s.seq, r.name, sent, members));
    }
  }
}

std::vector<HeldSpn> TakeHeld() {
  uint64_t lost = 0;
  std::vector<HeldSpn> held;
  {
    std::lock_guard<std::mutex> lock(G().held_mu);
    held = G().held.Take(&lost);
  }
  if (lost) Log(std::format("{} SPN lost, no room to hold more: those enemies are missing on this PC", lost));
  return held;
}

// A guest: the host's spawns, in order
void ApplyHeld(const Facts& f) {
  std::vector<HeldSpn> held = TakeHeld();
  const uint32_t run = held.empty() ? 0 : StageRun();
  const uint32_t host = ::online::game::RoomHost();   // (as Facts::host)
  const uint64_t now_ms = static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
                              std::chrono::steady_clock::now().time_since_epoch()).count());
  std::vector<HeldSpn> waiting;
  for (HeldSpn& h : held) {
    const Spn& s = h.spn;
    // (the host's chapter number as ours: chsync maps it by UUID)
    uint32_t ours = 0;
    const bool mapped = s.chapter >= 0 &&
                        ::online::game::chsync::PeerToLocal(h.from, static_cast<uint32_t>(s.chapter), &ours) ==
                            ::online::game::chsync::PeerChapter::kMapped;
    const int32_t chapter = mapped ? static_cast<int32_t>(ours) : s.chapter;
    const Fit fit = SpnFits(s, chapter, f.chapter, run);
    if (fit == Fit::kOtherRun) {
      Log(std::format("SPN {} dropped: of the stage run before (seed {:08X}, here {:08X})", s.seq, s.run, run));
      continue;
    }
    if (fit != Fit::kYes) {
      Log(std::format("SPN {} dropped: the host's chapter {} is not this stage's ({})", s.seq, s.chapter, f.chapter));
      continue;
    }
    if (h.from != host) {
      const bool first = h.since == 0;
      if (h.MayWait(now_ms)) {
        if (first && G().bad_logged++ < 32) Log(std::format("SPN {} from {:08X} waits: it isn't the room's host here (yet)", s.seq, h.from));
        waiting.push_back(h);
        continue;
      }
    }
    std::string name(s.name, strnlen(s.name, 16));
    bool has_uuid = false;
    for (uint8_t b : s.uuid) has_uuid = has_uuid || b != 0;
    if (has_uuid) {   // (the UUID names the kind: this run's record of it)
      ::hod::ids::Uuid u;
      std::memcpy(u.b, s.uuid, 16);
      std::string local;
      uint8_t uu[16];
      bool hu = false;
      Why w = Why::kOk;
      if (Resolve(::hod::ids::Format(u), &local, uu, &hu, &w)) name = local;
      else Log(std::format("SPN {}: UUID {} has no record here: the host's name {} is used", s.seq, ::hod::ids::Format(u), name));
    }
    if (const Why w = SpnAllowed(s, name, h.from == host, f); w != Why::kOk) {
      if (G().bad_logged++ < 32)
        Log(std::format("SPN {} from {:08X} dropped: {} at ({}, {}), net id {}: {}", s.seq, h.from, name, s.x, s.y, s.net_id,
                        WhyText(w)));
      continue;
    }
    uint32_t counter = 0, mgr = 0;
    const bool have_counter = Be32(kEnemyMgr, &mgr) && mgr && Be32(mgr + 648, &counter);
    const bool fixed = have_counter && (counter & 0xFFFFu) != s.net_id;
    Made made;
    if (!CallSpawn(name, s.x, s.y, s.facing, s.param, true, s.net_id, &made) || !made.handle) {
      Log(std::format("SPN {}: {} at ({}, {}) made nothing here (the host's net id {}): the enemy is missing on this PC",
                      s.seq, name, s.x, s.y, s.net_id));
      Refuse(0, Why::kFailed);
      continue;
    }
    CountApplied(fixed);
    if (s.parent != kNoParent) G().children.Made(s.parent, s.entry, s.asker, s.number, made.handle, made.obj, made.net_id);
    Done(0, made.handle, made.obj, made.net_id);
    if (fixed || G().logged++ < 64)
      Log(std::format("SPN {}: {} at ({}, {}): handle {:08X} net id {}{}", s.seq, name, s.x, s.y, made.handle,
                      made.net_id,
                      fixed ? std::format(" (this PC's counter was {}: set to the host's)", counter & 0xFFFFu) : ""));
  }
  if (waiting.empty()) return;
  std::lock_guard<std::mutex> lock(G().held_mu);
  G().held.Return(std::move(waiting));
}

// The pump thread: a host's SPN
void OnSpn(uint32_t from, const uint8_t* data, size_t size) {
  if (letgo::Let l; letgo::DecodeLet(data, size, &l)) return G().children.Got(from, l);
  if (uint32_t run = 0, number = 0; letgo::DecodeNo(data, size, &run, &number)) return G().children.GotNo(run, number);
  Spn s;
  if (!Decode(data, size, &s)) {
    Log(std::format("a bad SPN from {:08X} ({} bytes): dropped", from, size));
    return;
  }
  std::lock_guard<std::mutex> lock(G().held_mu);
  G().held.Add(from, s);   // (one that found no room is named when the held ones are taken)
}

void DropHeld() {
  const std::vector<HeldSpn> held = TakeHeld();
  if (!held.empty()) Log(std::format("{} SPN not applied: the stage ended", held.size()));
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  G().in_stage = true;
  G().records_read = false;
  G().frames = 0;
  G().logged = 0;
  ResetStage();
  G().children.StageStart();
  G().areas.clear();
  {
    std::lock_guard lock(G().ended_mu);
    G().ended.clear();
  }
  // (no DropHeld here: a guest still loading may already hold the host's first SPNs of this stage; the old stage's
  // were dropped at its leave, and ApplyHeld drops another chapter's or another run's)
  UpdateFacts();
  // (the record map now, so a stage_start handler's spawn finds its record; read again on the first playing frame)
  ReadRecords();
  return bus::Result::kContinue;
}

bus::Result OnStageLeave(bus::HookCall&, void*) {
  const Counts c = StageCounts();
  if (c.made || c.refused || c.applied)
    Log(std::format("stage end: {} made, {} refused, {} applied from the host ({} with this PC's net id set)", c.made,
                    c.refused, c.applied, c.id_fixed));
  G().in_stage = false;
  ResetStage();
  DropHeld();
  UpdateFacts();
  return bus::Result::kContinue;
}

bus::Result OnStageUpdate(bus::HookCall& call, void*) {
  if (!G().in_stage) return bus::Result::kContinue;
  UpdateFacts();
  uint32_t state = 0;
  if (!TaskState(call.reg(0).u32, &state) || state != kStatePlaying) return bus::Result::kContinue;
  if (!G().records_read) {   // (the first playing frame: every placement is made, the record map is the run's)
    G().records_read = true;
    ReadRecords();
  }
  Areas();
  const Facts f = GetFacts();
  if (!::online::game::ApiInGroup() || f.host) DropHeld();   // (a host or an offline game takes no SPN)
  else if (::online::game::RoomRole()) ApplyHeld(f);   // (in no room, or not known at this moment: they wait, and go with the stage)
  std::vector<Request> children;
  Children(f, &children);
  if (!f.online || f.host || !children.empty()) DrainRequests(std::move(children));
  return bus::Result::kContinue;
}

}  // namespace

bool StagePlays(uint32_t task) {
  uint32_t state = 0;
  return G().in_stage && TaskState(task, &state) && state == kStatePlaying;
}

// The stage run's seed: the host draws one at every stage start and sends it (message type 4); a guest's stage waits for
// it before it loads, so in the play state every PC has the run's own. 0: not readable
uint32_t StageRun() {
  uint32_t lobby = 0, seed = 0;
  return Be32(kLobbyPtr, &lobby) && lobby && Be32(lobby + kSeedAt, &seed) ? seed : 0;
}

// brain.h: a script enemy's lets_go
static void ParentHere(uint16_t net_id, uint32_t handle, uint32_t object, const std::shared_ptr<const ::hod::scriptenemy::Kind>& kind) {
  auto rows = std::make_shared<letgo::Rows>();
  for (const auto& r : kind->lets_go) rows->push_back({r.record.empty() ? ::hod::ids::Format(r.enemy) : r.record, r.at_once, r.ends_with_parent});
  G().children.Parent(net_id, std::move(rows), handle, object);
}
static bool LetGo(uint16_t net_id, size_t row, int32_t x, int32_t y, bool left) {
  const letgo::Who who = Players(GetFacts().online);
  return G().children.Ask(net_id, static_cast<uint16_t>(row), {x, y, static_cast<uint8_t>(left ? 0 : 1)}, who.me && DecidesFor(net_id, who) == who.me);
}
static int LetGoAlive(uint16_t net_id, size_t row) { return G().children.Count(net_id, static_cast<uint16_t>(row)); }

void StageChosen() {
  if (G().in_stage) UpdateFacts();
}

void Arm(bool title_update) {
  static std::once_flag once;
  if (!title_update) return;   // (the hooks and the addresses are title update 2's)
  std::call_once(once, [] {
    Game& g = G();
    g.owner = bus::RegisterOwner("spawn");
    // (order 20: after the net frame's (0) and the desync check's (10) stage update)
    bus::Subscribe(HookId::StageEnter, g.owner, 20, &OnStageEnter);
    bus::Subscribe(HookId::StageLeave, g.owner, 20, &OnStageLeave);
    bus::Subscribe(HookId::StageUpdate, g.owner, 20, &OnStageUpdate);
    // (side.h: the kind handler runs on the pump thread; side's Disable keeps it, so once per process is enough)
    ::online::side::SetKindHandler(kSideKind, &OnSpn);
    g_ended_with_parent.store(&Ended, std::memory_order_release);
    ::hod::scriptenemy::SetLetGo({&ParentHere, &LetGo, &LetGoAlive});
    Log("armed (drain: the stage task's update in state 11)");
  });
}

}  // namespace hod::spawn
