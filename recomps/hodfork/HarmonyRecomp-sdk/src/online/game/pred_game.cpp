// OpenHoD online: R1 step 6 on the game (pred_game.h). Guest fields (coordinator-39 notes R1_PREDICT_RE.md):
//   player +2352 kind (1 local, 2 remote copy), +2260/+2264 position (authoritative between frames), +2340 ctrl,
//   ctrl +88 body, body +328/+332 position (the frame's working copy), body +336/+340 velocity (px/s, vt+624),
//   +2384 special mode (the drain takes only state 31 then), +2748 carrier handle (the replay's carrier-relative path),
//   +2764/+2768 the record queue's begin/end (4-byte entries).
#include "pred_game.h"

#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <format>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>
#include <rex/apu/audio_system.h>
#include <rex/kernel/guest_memory.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include "../../hod/bus.h"
#include "../../hod/net/records_pred.h"
#include "game.h"
#include "measure.h"
#include "members.h"
#include "netframe.h"
#include "pred.h"
#include "room.h"
#include "side.h"

namespace online::game::pred {
namespace {

namespace hp = hod::net::pred;

constexpr uint32_t kKindAt = 2352, kPosXAt = 2260, kPosYAt = 2264, kCtrlAt = 2340, kBodyAt = 88;
constexpr uint32_t kBodyXAt = 328, kBodyYAt = 332, kBodyVxAt = 336, kBodyVyAt = 340;
constexpr uint32_t kSpecialAt = 2384, kCarrierAt = 2748, kQueueBeginAt = 2764, kQueueEndAt = 2768;
constexpr uint32_t kRemoteCopy = 2;
constexpr int64_t kWindowUs = 30000000;  // a measurement line per member every 30 s of play

struct CopyState {
  std::deque<Stamp> stamps;  // stamped PAMA records not yet applied (parse thread pushes, the copy's update matches)
  uint32_t member = 0;       // the sender's vaddr (members.h), for the apply delay
  Copy ease;
  float bx = 0.f, by = 0.f;  // before the drain (player_net_pre)
  uint32_t carrier = 0;
  bool have_before = false;
  bool queued = false;       // the drain had records to replay
  size_t known = 0;          // stamps kept at player_net_pre: only those can be the drain's (a later parse waits)
};

struct State {
  std::atomic<bool> armed{false};
  hod::bus::Owner* owner = nullptr;
  bool allowed = true;           // HOD_R1_PREDICT=0: never move a copy
  std::atomic<bool> on{false};   // every member has "r1p" (stage update)
  std::atomic<rex::apu::IAudioSystem*> audio{nullptr};
  std::mutex mu;  // everything below
  std::unordered_map<uint32_t, CopyState> copies;          // player object -> state
  std::unordered_map<uint32_t, measure::LinkStats> links;  // member vaddr -> stats
  measure::AudioWatch audio_watch;
  int64_t window_start_us = -1, last_now_us = -1;
  bool clock_started = false;
  bool logged_on = false;
  uint64_t applied = 0, applied_stamped = 0, eased = 0, snapped = 0, nudged = 0;
  float max_err = 0.f;
  // the correction jump (K6): how far a copy is moved by the network in one frame, beyond its own motion. With a record
  // applied: stock |record - before|, ours |where we put it - before|; with an ease step only: ours |step|.
  std::vector<int64_t> jump_stock, jump_ours;  // in 1/1000 px (measure::Of works in integer units)
};

State& S() {
  static State* s = new State();  // never destroyed: a game or net thread may still call in at exit
  return *s;
}

bool Readable(rex::kernel::GuestAddressSpace& space, uint32_t address) {
  rex::kernel::BaseHeap* heap = space.LookupHeap(address);
  uint32_t protect = 0, state = 0;
  return heap && heap->QueryProtect(address, &protect, &state) && (state & rex::kernel::kMemoryAllocationCommit) &&
         (protect & rex::kernel::kMemoryProtectRead);
}

// Host bytes of a 4-byte aligned guest word on a committed, readable (and, with write, writable) page.
uint8_t* Word(uint32_t address, bool write) {
  if (address < 0x10000 || address > 0xFFFFFFFCu || (address & 3)) return nullptr;
  auto* runtime = REX_RUNTIME();
  if (!runtime) return nullptr;
  auto& space = static_cast<rex::kernel::GuestAddressSpace&>(runtime->GetGuestHeap());
  rex::kernel::BaseHeap* heap = space.LookupHeap(address);
  uint32_t protect = 0, state = 0;
  if (!heap || !heap->QueryProtect(address, &protect, &state) || !(state & rex::kernel::kMemoryAllocationCommit) ||
      !(protect & rex::kernel::kMemoryProtectRead) || (write && !(protect & rex::kernel::kMemoryProtectWrite)))
    return nullptr;
  return space.TranslateVirtual<uint8_t*>(address);
}

bool Be32(uint32_t address, uint32_t* out) {
  const uint8_t* b = Word(address, false);
  if (!b) return false;
  *out = (uint32_t(b[0]) << 24) | (uint32_t(b[1]) << 16) | (uint32_t(b[2]) << 8) | b[3];
  return true;
}

bool F32(uint32_t address, float* out) {
  uint32_t v = 0;
  if (!Be32(address, &v)) return false;
  std::memcpy(out, &v, 4);
  return std::isfinite(*out) && std::fabs(*out) < 1e7f;
}

// One aligned 32-bit store (a reader on another thread never sees half of it).
bool PutF32(uint32_t address, float value) {
  if (!std::isfinite(value)) return false;
  uint8_t* b = Word(address, true);
  if (!b) return false;
  uint32_t v = 0;
  std::memcpy(&v, &value, 4);
  v = (v >> 24) | ((v >> 8) & 0xFF00u) | ((v << 8) & 0xFF0000u) | (v << 24);
  reinterpret_cast<std::atomic<uint32_t>*>(b)->store(v, std::memory_order_relaxed);
  return true;
}

uint32_t Body(uint32_t player) {
  uint32_t ctrl = 0, body = 0;
  if (!Be32(player + kCtrlAt, &ctrl) || ctrl == 0 || !Be32(ctrl + kBodyAt, &body)) return 0;
  return body;
}

bool IsCopy(uint32_t player) {
  uint32_t kind = 0;
  // (+2352 is a word: lwz in 824470B8, 82463A68)
  return Be32(player + kKindAt, &kind) && kind == kRemoteCopy;
}

uint64_t Underruns() {
  rex::apu::IAudioSystem* a = S().audio.load(std::memory_order_acquire);
  return a ? a->GetStats().underruns : 0;
}

std::string Who(uint32_t vaddr) {
  members::Member m;
  if (members::ByVaddr(vaddr, &m)) return std::format("member {}{}", m.id, m.host ? " (host)" : "");
  return std::format("member {:08X}", vaddr);
}

// ---- the record seam (records_pred.h)

// The sender (the record send, game thread): our net time and our player's velocity.
bool SendBlock(uint32_t player, hp::Block* out) {
  // (asked at every send, not the stage update's copy: a member without "r1p" that joined since must never get bit 7,
  // which an older parser would read as part of the trail count)
  // (the room's members: nobody else gets our records)
  if (!RoomHas(kCapability, kVersion)) return false;
  const int64_t now = netframe::NowUs();
  if (now < 0) return false;
  out->tick = static_cast<uint32_t>(now / kTickUs);
  out->vx = out->vy = 0.f;
  if (const uint32_t body = Body(player)) {
    float vx = 0.f, vy = 0.f;
    if (F32(body + kBodyVxAt, &vx) && F32(body + kBodyVyAt, &vy)) {
      out->vx = vx;
      out->vy = vy;
    }
  }
  return true;
}

// The receiver (the record parse): measurements for every record, a stamp for each PAMA.
void OnRecord(uint32_t member, uint32_t player, uint8_t type, const hp::Block* block, float x, float y) {
  const int64_t now = netframe::NowUs();
  if (now < 0) return;
  members::Member m;
  if (!members::ById(static_cast<uint8_t>(member & 0xFF), &m) || m.vaddr == 0) return;
  Stamp s;
  s.x = x;
  s.y = y;
  int64_t off = 0;
  if (block && netframe::Get().OffsetUs(m.vaddr, &off)) {
    s.sent_us = static_cast<int64_t>(block->tick) * kTickUs - off;  // (their net time minus their offset: ours)
    s.vx = block->vx;
    s.vy = block->vy;
    s.stamped = true;
  }
  auto& st = S();
  std::lock_guard lock(st.mu);
  st.links[m.vaddr].OnRecord(type, now, s.stamped, s.sent_us);
  if (type == 0) {
    CopyState& c = st.copies[player];
    c.member = m.vaddr;
    Push(&c.stamps, s);
  }
}

// ---- hooks

bool OnGate(const hod::bus::HookCall&, void*) { return S().on.load(std::memory_order_relaxed); }

// player_net_pre (0x8244714C): a copy's position before its records replay.
hod::bus::Result OnPre(hod::bus::HookCall& call, void*) {
  const uint32_t player = call.reg(0).u32;
  if (!IsCopy(player)) return hod::bus::Result::kContinue;
  float x = 0.f, y = 0.f;
  uint32_t carrier = 0, qb = 0, qe = 0;
  if (!F32(player + kPosXAt, &x) || !F32(player + kPosYAt, &y) || !Be32(player + kCarrierAt, &carrier))
    return hod::bus::Result::kContinue;
  const bool queued = Be32(player + kQueueBeginAt, &qb) && Be32(player + kQueueEndAt, &qe) && qe != qb;
  auto& st = S();
  std::lock_guard lock(st.mu);
  CopyState& c = st.copies[player];
  if (c.have_before) Clear(&c.ease);  // (last frame's nudge point was skipped: a ride, hold or warp; nothing left over)
  c.bx = x;
  c.by = y;
  c.carrier = carrier;
  c.queued = queued;
  c.known = c.stamps.size();
  c.have_before = true;
  return hod::bus::Result::kContinue;
}

// player_net_nudge (0x82447354): ease a copy toward where its sender is now.
hod::bus::Result OnNudge(hod::bus::HookCall& call, void*) {
  const uint32_t player = call.reg(0).u32;
  if (!IsCopy(player)) return hod::bus::Result::kContinue;
  auto& st = S();
  float nx = 0.f, ny = 0.f;
  uint32_t special = 0, carrier = 0;
  if (!F32(player + kPosXAt, &nx) || !F32(player + kPosYAt, &ny) || !Be32(player + kSpecialAt, &special) ||
      !Be32(player + kCarrierAt, &carrier))
    return hod::bus::Result::kContinue;
  const int64_t now = netframe::NowUs();
  Step step;
  {
    std::lock_guard lock(st.mu);
    const auto it = st.copies.find(player);
    if (it == st.copies.end() || !it->second.have_before) return hod::bus::Result::kContinue;
    CopyState& c = it->second;
    c.have_before = false;
    if ((special >> 24) != 0 || carrier != c.carrier) {  // (+2384 is a byte: lbz/stb)  // (special mode, or the carrier changed: leave it to stock)
      Clear(&c.ease);
      return hod::bus::Result::kContinue;
    }
    if (c.queued && (nx != c.bx || ny != c.by)) {
      // the drain applied a record (the replay set the position): its stamp, the target, and the ease
      Stamp s;
      const bool matched = Match(&c.stamps, c.known, nx, ny, &s);
      if (matched && s.stamped && now >= 0) st.links[c.member].OnApply(now, s.sent_us);
      float tx = nx, ty = ny;
      if (matched && now >= 0) Target(s, nx, ny, now, &tx, &ty);
      step = OnApplied(&c.ease, c.bx, c.by, nx, ny, tx, ty);
      if (!st.allowed) step.dx = step.dy = 0.f;
      // a record that moved the copy by a few float ulps only (a stopped sender) is not counted (pred.h point 3)
      if (!Settled(nx, ny, c.bx, c.by)) {
        ++st.applied;
        if (matched && s.stamped) ++st.applied_stamped;
        st.jump_stock.push_back(static_cast<int64_t>(std::hypot(nx - c.bx, ny - c.by) * 1000.f));
        st.jump_ours.push_back(static_cast<int64_t>(std::hypot(nx + step.dx - c.bx, ny + step.dy - c.by) * 1000.f));
        if (step.eased) ++st.eased;
        else ++st.snapped;
        if (step.err > st.max_err && step.eased) st.max_err = step.err;
      }
    } else {
      step = OnFrame(&c.ease);
      if (!st.allowed) step.dx = step.dy = 0.f;
      if (step.dx != 0.f || step.dy != 0.f)
        st.jump_ours.push_back(static_cast<int64_t>(std::hypot(step.dx, step.dy) * 1000.f));
    }
    if (step.dx == 0.f && step.dy == 0.f) return hod::bus::Result::kContinue;
    ++st.nudged;
  }
  // the authoritative position and the body's working copy (the entity update sweeps from prev to it)
  const uint32_t body = Body(player);
  float bx = 0.f, by = 0.f;
  if (body == 0 || !F32(body + kBodyXAt, &bx) || !F32(body + kBodyYAt, &by)) return hod::bus::Result::kContinue;
  PutF32(player + kPosXAt, nx + step.dx);
  PutF32(player + kPosYAt, ny + step.dy);
  PutF32(body + kBodyXAt, bx + step.dx);
  PutF32(body + kBodyYAt, by + step.dy);
  return hod::bus::Result::kContinue;
}

// The measurement lines (mu held).
void LogWindow(State& st, int64_t now, const char* when) {
  for (auto& [vaddr, link] : st.links) {
    if (link.Empty()) continue;
    std::string who = Who(vaddr);
    int64_t rtt = 0;
    if (netframe::Get().RttUs(vaddr, &rtt)) who += std::format(", clock rtt {:.2f} ms", rtt / 1000.0);
    ONLINE_LOG("{}{}", measure::Line(who, link.Take(now)), when);
  }
}

hod::bus::Result OnStageEnter(hod::bus::HookCall&, void*) {
  auto& st = S();
  std::lock_guard lock(st.mu);
  st.copies.clear();
  st.links.clear();
  st.audio_watch.OnStageEnter(Underruns(), std::chrono::duration_cast<std::chrono::microseconds>(
                                               std::chrono::steady_clock::now().time_since_epoch())
                                               .count());
  st.window_start_us = st.last_now_us = -1;
  st.clock_started = false;
  st.applied = st.applied_stamped = st.eased = st.snapped = st.nudged = 0;
  st.max_err = 0.f;
  st.jump_stock.clear();
  st.jump_ours.clear();
  return hod::bus::Result::kContinue;
}

hod::bus::Result OnStageUpdate(hod::bus::HookCall&, void*) {
  auto& st = S();
  const bool on = RoomHas(kCapability, kVersion);
  if (on != st.on.load(std::memory_order_relaxed) || !st.logged_on) {
    st.on.store(on, std::memory_order_relaxed);
    st.logged_on = true;
    ONLINE_LOG("R1 prediction {} r1p v{}){}", on ? "on (every member has" : "off (a member lacks", kVersion,
               on && !st.allowed ? ": HOD_R1_PREDICT=0, stamps and measurements only" : "");
  }
  const int64_t now = netframe::NowUs();
  if (now < 0) return hod::bus::Result::kContinue;
  std::lock_guard lock(st.mu);
  st.last_now_us = now;
  if (!st.clock_started) {
    st.clock_started = true;
    st.window_start_us = now;
    const std::string line = st.audio_watch.OnPlayStart(
        Underruns(), std::chrono::duration_cast<std::chrono::microseconds>(
                         std::chrono::steady_clock::now().time_since_epoch())
                         .count());
    if (!line.empty()) ONLINE_LOG("{}", line);
  }
  if (now - st.window_start_us >= kWindowUs) {
    st.window_start_us = now;
    LogWindow(st, now, "");
    const std::string line = st.audio_watch.OnWindow(
        Underruns(),
        std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now().time_since_epoch())
            .count(),
        true);
    if (!line.empty()) ONLINE_LOG("{}", line);
  }
  return hod::bus::Result::kContinue;
}

// The stage-end lines (mu held): at the stage leave, or at exit while a stage runs.
void Flush(State& st, const char* when) {
  if (st.last_now_us >= 0) {
    const std::string tag = std::format(" ({})", when);
    LogWindow(st, st.last_now_us, tag.c_str());
    const std::string line = st.audio_watch.OnWindow(
        Underruns(),
        std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now().time_since_epoch())
            .count(),
        true);
    if (!line.empty()) ONLINE_LOG("{}{}", line, tag);
    ONLINE_LOG("R1 predict: {}: {} record(s) applied to copies ({} stamped), eased {}, snapped {}, {} nudge "
               "frame(s), largest eased error {:.1f} px{}",
               when, st.applied, st.applied_stamped, st.eased, st.snapped, st.nudged, st.max_err,
               st.allowed ? "" : " (HOD_R1_PREDICT=0: nothing moved)");
    const auto over = [](const std::vector<int64_t>& v) {
      size_t n = 0;
      for (int64_t x : v) n += x > static_cast<int64_t>(kEaseMax * 1000.f);
      return n;
    };
    const size_t stock_over = over(st.jump_stock), ours_over = over(st.jump_ours);
    // (measure::Of reports "ms" for us / 1000: here px for 1/1000 px)
    const measure::Dist js = measure::Of(st.jump_stock), jo = measure::Of(st.jump_ours);
    ONLINE_LOG("R1 predict: {}: correction jumps per frame (px): stock would be p50 {:.2f} p95 {:.2f} max {:.2f} over {} "
               "px {}; ours p50 {:.2f} p95 {:.2f} max {:.2f} over {} px {} ({} and {} frame(s))",
               when, js.p50_ms, js.p95_ms, js.max_ms, kEaseMax, stock_over, jo.p50_ms, jo.p95_ms, jo.max_ms, kEaseMax,
               ours_over, js.n, jo.n);
  }
  st.jump_stock.clear();
  st.jump_ours.clear();
  st.copies.clear();
  st.links.clear();
  st.last_now_us = -1;
}

hod::bus::Result OnStageLeave(hod::bus::HookCall&, void*) {
  auto& st = S();
  std::lock_guard lock(st.mu);
  Flush(st, "stage end");
  return hod::bus::Result::kContinue;
}

}  // namespace

void SetAudio(rex::apu::IAudioSystem* audio) { S().audio.store(audio, std::memory_order_release); }

void Arm(bool title_update) {
  auto& st = S();
  if (st.armed.load()) return;
  if (!title_update) {
    ONLINE_LOG("R1 prediction not available: its hooks are compiled into title update 2 builds only");
    return;
  }
  const char* env = std::getenv("HOD_R1_PREDICT");
  st.allowed = !(env && env[0] == '0');
  using hod::bus::Subscribe;
  if (!st.owner) st.owner = hod::bus::RegisterOwner("F7 online (R1 step 6 prediction)");
  hod::bus::Owner* o = st.owner;
  const bool ok = Subscribe(hod::HookId::StageEnter, o, 0, &OnStageEnter) &&
                  Subscribe(hod::HookId::StageLeave, o, 0, &OnStageLeave) &&
                  Subscribe(hod::HookId::StageUpdate, o, 0, &OnStageUpdate) &&
                  Subscribe(hod::HookId::PlayerNetPre, o, 0, &OnPre, nullptr, &OnGate) &&
                  Subscribe(hod::HookId::PlayerNetNudge, o, 0, &OnNudge, nullptr, &OnGate);
  if (!ok) {
    hod::bus::Unsubscribe(o);
    ONLINE_LOG("R1 prediction: a hook subscription failed: off");
    return;
  }
  hp::Set(&SendBlock, &OnRecord);
  st.armed.store(true);
  ONLINE_LOG("R1 prediction armed (r1p v{}; ease up to {:.0f} px over {} frames, lead up to {:.0f} px / {} ms){}",
             kVersion, kEaseMax, kEaseFrames, kMaxLead, kMaxAgeUs / 1000,
             st.allowed ? "" : "; HOD_R1_PREDICT=0: copies are never moved");
}

void Disarm() {
  auto& st = S();
  if (!st.armed.exchange(false)) return;
  hp::Set(nullptr, nullptr);
  hod::bus::Unsubscribe(st.owner);
  st.on.store(false);
  std::lock_guard lock(st.mu);
  Flush(st, "at exit");
}

}  // namespace online::game::pred
