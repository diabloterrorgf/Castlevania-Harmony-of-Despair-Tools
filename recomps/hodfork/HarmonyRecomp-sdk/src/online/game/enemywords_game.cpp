// OpenHoD online: script enemies on the game (enemywords_game.h).
#include "enemywords_game.h"

#include <atomic>
#include <chrono>
#include <mutex>
#include <random>
#include <unordered_map>
#include <utility>

#include "desync.h"
#include "game.h"
#include "members.h"
#include "netframe.h"
#include "side.h"

namespace online::game::enemywords {
namespace {

using ::hod::scriptenemy::Heard;

struct State {
  std::atomic<bool> armed{false};
  std::mutex mu;
  Words words{std::random_device{}()};
  enemyblows::Blows blows;
  std::unordered_map<uint16_t, int> struck;   // enemy -> how often another PC's player struck it, not told to its brain yet
};
State& S() {
  static State* s = new State();   // never destroyed: a game thread may still call in at exit
  return *s;
}

uint64_t NowMs() {
  return static_cast<uint64_t>(
      std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
}

struct OnGame final : ::hod::scriptenemy::Wire {
  Heard Ask(uint16_t net_id, uint64_t instance, uint32_t script, uint32_t have) override {
    if (!S().armed.load(std::memory_order_relaxed)) return {};
    const uint32_t now = netframe::Now();
    std::lock_guard lock(S().mu);
    return S().words.Ask(net_id, instance, script, have, now);
  }
  void Took(uint16_t net_id, uint64_t instance, uint32_t id) override {
    std::lock_guard lock(S().mu);
    S().words.Took(net_id, instance, id);
  }
  uint32_t Tell(uint16_t net_id, uint64_t instance, bool first, double age, std::vector<uint8_t> body) override {
    if (!S().armed.load(std::memory_order_relaxed)) return ::hod::scriptenemy::kFirstWord;
    const uint32_t now = netframe::Now();
    std::lock_guard lock(S().mu);
    return S().words.Tell(net_id, instance, first, age, std::move(body), now);
  }
  void End(uint16_t net_id, uint64_t instance) override {
    std::lock_guard lock(S().mu);
    S().words.End(net_id, instance);
    S().blows.End(net_id, instance);
    S().struck.erase(net_id);
  }
  std::vector<float> Blows(uint16_t net_id, uint64_t instance, const std::vector<::hod::scriptenemy::Dealt>& mine) override {
    if (!S().armed.load(std::memory_order_relaxed)) return std::vector<float>(mine.size());
    std::lock_guard lock(S().mu);
    return S().blows.Count(net_id, instance, mine);
  }
  int Struck(uint16_t net_id) override {
    std::lock_guard lock(S().mu);
    const auto it = S().struck.find(net_id);
    if (it == S().struck.end()) return 0;
    const int n = it->second;
    S().struck.erase(it);
    return n;
  }
};

void Say(const char* when) {   // (the lock held)
  const Counts& n = S().words.Stats();
  if (n.told || n.got)
    ONLINE_LOG("script enemies: {}: so far {} state(s) began here, {} word(s) sent, {} received ({} taken), {} damaged, a link lost {} time(s)",
               when, n.told, n.sent, n.got, n.taken, n.bad, n.lost);
  const enemyblows::Counts& b = S().blows.Stats();
  if (b.sent || b.got) ONLINE_LOG("script enemies: {}: blows on parts: told {} time(s), heard {}, {} damaged, a link lost {} time(s)", when, b.sent, b.got, b.bad, b.lost);
}

}  // namespace

::hod::scriptenemy::Wire* Wire() {
  static OnGame wire;
  return &wire;
}

void Arm(bool title_update) {
  if (title_update) S().armed.store(true);   // (the stage hooks that carry the words are in title update 2 builds only)
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  std::lock_guard lock(S().mu);
  Say("at exit");
}

void Forget(uint32_t vaddr) {
  std::lock_guard lock(S().mu);
  S().words.Forget(vaddr);
  S().blows.Forget(vaddr);
}

void StageEnter() {
  std::lock_guard lock(S().mu);
  Say("stage ended");
  S().words.StageEnter();
  S().blows.StageEnter();
  S().struck.clear();
}

void Struck(uint16_t net_id) {
  if (!S().armed.load(std::memory_order_relaxed)) return;
  std::lock_guard lock(S().mu);
  if (int& n = S().struck[net_id]; n < 1000) ++n;
}

void OnMessage(uint32_t from, const uint8_t* data, size_t size) {
  if (!S().armed.load(std::memory_order_relaxed)) return;
  const uint64_t now = NowMs();
  std::lock_guard lock(S().mu);
  if (size > 1 && data[1] == enemyblows::kKindBlows) {
    const uint64_t was = S().blows.Stats().bad;
    if (!S().blows.Packet(from, data, size, now) && !was) ONLINE_LOG("script enemies: a damaged message of blows ({} bytes): ignored", size);
    return;
  }
  const uint64_t before = S().words.Stats().bad;
  if (!S().words.Packet(from, data, size, now) && !before)
    ONLINE_LOG("script enemies: a damaged message ({} bytes): ignored", size);
}

void Update(const std::vector<Row>& rows) {
  if (!S().armed.load(std::memory_order_relaxed)) return;
  members::Member self;
  const bool known = members::Local(&self) && self.vaddr != 0;
  struct Other {
    uint32_t vaddr;
    bool clock;
    int64_t us;
  };
  std::vector<Other> others;
  std::vector<uint32_t> to;
  if (known)
    for (const auto& m : members::All()) {
      if (!m.vaddr || m.vaddr == self.vaddr) continue;
      Other o{m.vaddr, false, 0};
      o.clock = netframe::Get().OffsetUs(m.vaddr, &o.us);
      others.push_back(o), to.push_back(m.vaddr);
    }
  const uint32_t seed = desync::StageSeed(), now = netframe::Now();
  const uint64_t ms = NowMs();
  std::lock_guard lock(S().mu);
  S().words.Update(seed, self.vaddr, now, rows);
  for (const Other& o : others) S().words.Clock(o.vaddr, o.clock, static_cast<int32_t>(o.us * 60 / 1000000));
  const auto send = [](uint32_t member, const std::vector<uint8_t>& payload) {
    return side::Send(side::Lane::kReliable, member, payload.data(), payload.size());
  };
  S().words.Flush(to, ms, send);
  std::unordered_map<uint16_t, uint8_t> lives;
  for (const Row& r : rows) lives.emplace(r.net_id, r.gen);
  S().blows.Update(seed, lives);
  S().blows.Flush(to, ms, send);
}

}  // namespace online::game::enemywords
