// openhod: level events from the game's own code (levelevents.h; HoD Tools OPENHOD_MODDING_GAPS.md §3a).
#include "levelevents.h"

#include <atomic>
#include <mutex>

#include "../api/api.h"
#include "../api/api_gives.h"
#include "../api/model/model.h"
#include "../api/model/model_gen.h"
#include "../api/model/model_game.h"
#include "../bus.h"
#include "../levelrules/levelrules.h"
#include "../levelrules/lr_mem.h"

namespace hod::levelevents {
namespace {

constexpr uint32_t kMsgTrigger = 521, kMsgOnOff = 522;   // (ENEMY_GATES.md §1: enemySwitch's step sub_8238F3C0)
constexpr int kSeats = 6;                                 // (the stage's player list, as players / api_reads.cpp)

std::atomic<void (*)(const Event&)> g_push{nullptr};
std::atomic<bool (*)(Kind)> g_wants{nullptr};

// The once-per-run state. StageTick and Clear run on the stage update's worker, one frame at a time; Enter / Leave on
// the stage task's. A small lock keeps them apart.
std::mutex g_mu;
int32_t g_room[kSeats];        // the last room read per seat (-1: none yet this run)
uint32_t g_room_obj[kSeats];   // the player object that room belongs to (a new object in a seat starts again)
bool g_boss_said = false, g_clear_said = false;

// The message hook: subscribed while someone wants the gimmick event
bus::Owner* g_msg_owner = nullptr;
std::atomic<bool> g_msg_on{false};
std::mutex g_msg_mu;

const api::model::Model& M() { return api::model::LiveFast(); }

bool Wants(Kind k) {
  if (api::Armed()) return true;   // (an API client or subscriber: the drain posts or drops them)
  auto w = g_wants.load(std::memory_order_acquire);
  return w && w(k);
}

void Emit(const Event& e) {
  if (api::Armed()) {
    api::json::Value d = api::json::Value::Object();
    switch (e.kind) {
      case Kind::kRoomChanged:
        d.Set("h", api::HandleText('p', e.handle));
        d.Set("seat", e.seat);
        d.Set("local", e.local < 0 ? api::json::Value() : api::json::Value(e.local == 1));
        d.Set("room", e.room);
        d.Set("from", e.from);
        api::PostEvent(api::Event::room_changed, std::move(d));
        break;
      case Kind::kBossDefeated:
        d.Set("h", api::HandleText('e', e.handle));
        api::PostEvent(api::Event::boss_defeated, std::move(d));
        break;
      case Kind::kStageCleared:
        d.Set("how", e.how == How::kBoss ? "boss" : e.how == How::kRules ? "rules" : "script");
        api::PostEvent(api::Event::stage_cleared, std::move(d));
        break;
      case Kind::kGimmick: {
        d.Set("h", api::HandleText('a', e.handle));
        d.Set("message", e.msg == Msg::kTrigger ? "trigger" : e.msg == Msg::kOn ? "on" : "off");
        api::json::Value from;
        if (e.from_handle) from = api::json::Value(api::HandleText(api::KindLetter(e.from_kind), e.from_handle));
        d.Set("from", std::move(from));
        api::PostEvent(api::Event::gimmick, std::move(d));
        break;
      }
      case Kind::kBossRoom:
        d.Set("room", e.room);
        d.Set("state", e.done ? "done" : "fight");
        api::PostEvent(api::Event::boss_room, std::move(d));
        break;
    }
  }
  if (auto p = g_push.load(std::memory_order_acquire)) p(e);
}

uint32_t ReadU32(const api::model::Model& m, uint32_t addr) {
  uint8_t b[4];
  if (!m.mem() || !api::model::IsGuestPtr(addr) || !m.mem()->Read(addr, b, 4)) return 0;
  return uint32_t(b[0]) << 24 | uint32_t(b[1]) << 16 | uint32_t(b[2]) << 8 | b[3];
}
uint8_t ReadU8(const api::model::Model& m, uint32_t addr) {
  uint8_t b = 0;
  if (!m.mem() || !api::model::IsGuestPtr(addr) || !m.mem()->Read(addr, &b, 1)) return 0;
  return b;
}

// The game's message post (sub_825BECC0, r3 the message): 521 / 522 to a live entity that is neither player nor enemy
bus::Result OnMessagePost(bus::HookCall& call, void*) {
  const uint32_t msg = call.reg(0).u32;
  const api::model::Model& m = M();
  const uint32_t id = ReadU32(m, msg + 4);
  if ((id & api::gives::kMessageMask) == api::gives::kMessage && api::Armed()) api::gives::NoteMessage(m, msg);   // (items.gives, items.chests)
  if (id != kMsgTrigger && id != kMsgOnOff) return bus::Result::kContinue;
  const uint32_t target = ReadU32(m, msg + 12);
  const uint32_t obj = target ? m.EntityOf(target) : 0;
  if (!obj) return bus::Result::kContinue;
  const auto kind = api::model::EntityView(m, obj).kind();
  if (!kind || (*kind & 0x6u)) return bus::Result::kContinue;   // (players 0x2, enemies 0x4: not gimmicks)
  Event e{Kind::kGimmick};
  e.handle = target;
  e.object = obj;
  e.msg = id == kMsgTrigger ? Msg::kTrigger : ReadU8(m, msg + 20) ? Msg::kOn : Msg::kOff;
  e.from_handle = ReadU32(m, msg + 8);
  e.from_object = e.from_handle ? m.EntityOf(e.from_handle) : 0;
  if (e.from_object) e.from_kind = api::model::EntityView(m, e.from_object).kind().value_or(0);
  Emit(e);
  return bus::Result::kContinue;
}

void MessageHook(bool want) {
  if (want == g_msg_on.load(std::memory_order_acquire)) return;
  std::lock_guard<std::mutex> lock(g_msg_mu);
  if (want == g_msg_on.load(std::memory_order_relaxed)) return;
  if (!g_msg_owner) g_msg_owner = bus::RegisterOwner("level events");
  if (want) {
    bus::Subscribe(HookId::MessagePost, g_msg_owner, 0, &OnMessagePost);
  } else {
    bus::Unsubscribe(g_msg_owner);
  }
  g_msg_on.store(want, std::memory_order_release);
}

void ResetRunLocked() {
  for (int s = 0; s < kSeats; s++) g_room[s] = -1, g_room_obj[s] = 0;
  g_boss_said = g_clear_said = false;
}

}  // namespace

void SetSink(Sink s) {
  g_wants.store(s.wants, std::memory_order_release);
  g_push.store(s.push, std::memory_order_release);
}

void StageTick(uint8_t* base) {
  // (Survival, the mode at GameData +0xFB8 == 2: the stage update takes its own branch before the clear test, so a
  //  clear request would never act: refused while it runs)
  SetClearBlocked(base && levelrules::mem::Survival(base));
  MessageHook(Wants(Kind::kGimmick));
  if (!Wants(Kind::kRoomChanged)) {
    std::lock_guard<std::mutex> lock(g_mu);
    for (int s = 0; s < kSeats; s++) g_room[s] = -1, g_room_obj[s] = 0;   // (a later subscriber starts from -1)
    return;
  }
  const api::model::Model& m = M();
  Event out[kSeats];
  int n = 0;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    for (int s = 0; s < kSeats; s++) {
      const api::model::PlayerView p = m.Player(static_cast<uint32_t>(s));
      if (!p) {
        g_room[s] = -1, g_room_obj[s] = 0;   // (an empty seat: a player who comes later starts from -1)
        continue;
      }
      const auto x = p.x(), y = p.y();
      if (!x || !y || !(*x >= 0) || !(*y >= 0)) continue;   // (off the map's top / left: the last room stays)
      const auto cell = m.Cell(static_cast<uint32_t>(*x / 16.0f), static_cast<uint32_t>(*y / 16.0f));
      if (!cell) continue;                                   // (off the map: the last room stays)
      const int32_t room = *cell >> 8;
      if (g_room_obj[s] != p.addr()) g_room[s] = -1, g_room_obj[s] = p.addr();
      if (room == g_room[s]) continue;
      const auto h = api::model::EntityView(m, p.addr()).handle();
      if (!h) continue;
      Event& e = out[n++];
      e = Event{Kind::kRoomChanged};
      e.player = p.addr();
      e.seat = s;
      const auto local = p.is_local();
      e.local = local ? (*local == 1 ? 1 : 0) : -1;
      e.room = room;
      e.from = g_room[s];
      e.handle = *h;
      g_room[s] = room;
    }
  }
  for (int i = 0; i < n; i++) Emit(out[i]);   // (outside the lock: a sink may wait for its own)
}

uint32_t Clear(uint8_t* base, uint32_t stock, uint32_t rules) {
  const bool requested = ClearRequested();
  const uint32_t result = (rules & 0xFF) ? rules : requested ? 1u : rules;
  const bool stock_boss = (stock & 0xFF) != 0;
  bool boss_open, clear_open;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    boss_open = !g_boss_said;
    clear_open = (result & 0xFF) && !g_clear_said;
  }
  // the boss rows (a boss a level's row made: its class may never set +467, so the stock result never sees it). Asked
  // only while an event may still come this run (the stage update runs this once a frame, on one worker)
  uint32_t row_handle = 0;
  const bool rows_down = ((boss_open && !stock_boss) || (clear_open && (rules & 0xFF))) &&
                         levelrules::StageBossDown(base, &row_handle);
  bool boss = false, clear = false;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if ((stock_boss || rows_down) && !g_boss_said) boss = g_boss_said = true;
    if ((result & 0xFF) && !g_clear_said) clear = g_clear_said = true;
  }
  if (clear) ClearStarted();
  if (boss) {
    const api::model::Model& m = M();
    Event e{Kind::kBossDefeated};
    e.handle = stock_boss ? api::model::EnemyManagerOf(m).boss_slot().value_or(0) : 0;
    if (!e.handle) e.handle = row_handle;
    e.object = e.handle ? m.EntityOf(e.handle) : 0;
    if (e.handle) Emit(e);
  }
  if (clear) {
    Event e{Kind::kStageCleared};
    e.how = ClearHow(stock, rules, rows_down);
    Emit(e);
  }
  return result;
}

void BossRoom(int32_t room, bool done) {
  if (!Wants(Kind::kBossRoom)) return;
  Event e{Kind::kBossRoom};
  e.room = room;
  e.done = done;
  Emit(e);
}

void StageEnter(uint8_t* base) {
  ResetClearRequest();
  // (the mode is set before the stage: a request before the first stage update must not read the last stage's answer)
  SetClearBlocked(base && levelrules::mem::Survival(base));
  api::gives::Get().StageEnter();
  std::lock_guard<std::mutex> lock(g_mu);
  ResetRunLocked();
}

void StageLeave() {
  ResetClearRequest();
  MessageHook(false);
  std::lock_guard<std::mutex> lock(g_mu);
  ResetRunLocked();
}

void ResetForTest() {
  SetSink({});
  MessageHook(false);
  ResetClearRequest();
  SetClearBlocked(false);
  std::lock_guard<std::mutex> lock(g_mu);
  ResetRunLocked();
}

}  // namespace hod::levelevents
