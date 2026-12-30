// OpenHoD online: which boss an order is for (game/bossorders.h, B-fork-boss-orders-mixed-up). Run by
// src/online/tests/run_tests.cmd.
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "../game/bossorders.h"
#include "../game/hostctx.h"

using namespace online::game;
namespace bo = online::game::bossorders;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

constexpr uint32_t kAsyu = 0x821E1CD8u, kDeath = 0x821E2C68u, kFafni = 0x821E2658u;

static void TestTail() {
  uint8_t msg[8 + bo::kTailBytes] = {0, 0, 0, 13, 0, 0, 0, 7};
  bo::Tag tag;
  CHECK(!bo::ReadTail(msg, 8, &tag) && !bo::ReadTail(nullptr, 40, &tag) && !bo::ReadTail(msg, 0, &tag));
  for (const uint32_t id : {0u, 1u, 300u, 0xFFFEu, 0xFFFFu}) {
    bo::WriteTail({hostctx::kStandin, uint16_t(id)}, msg + 8);
    CHECK(bo::ReadTail(msg, sizeof msg, &tag) && tag.vtable == hostctx::kStandin && tag.net_id == id);
    CHECK(!bo::ReadTail(msg, sizeof msg - 1, &tag) && msg[3] == 13 && msg[7] == 7);
  }
  msg[8 + 11] ^= 1;  // (a payload that only looks like one)
  CHECK(!bo::ReadTail(msg, sizeof msg, &tag));
}

static void TestClasses() {
  CHECK(bo::ListensTo(hostctx::kStandin, 10) == 10 && bo::ListensTo(hostctx::kStandin, 15) == 0 && bo::ListensTo(hostctx::kStandin, 0) == 0);
  CHECK(bo::ListensTo(kAsyu, 0) == 10 && bo::ListensTo(kDeath, 0) == 10 && bo::ListensTo(hostctx::kDraculaController, 0) == 10);
  CHECK(bo::ListensTo(0x821E21A0u, 0) == 11 && bo::ListensTo(0x821E22E0u, 0) == 12 && bo::ListensTo(0x821E2478u, 0) == 13);
  CHECK(bo::ListensTo(0x821E40A8u, 0) == 0 && bo::ListensTo(0, 0) == 0);
  for (const auto& b : hostctx::kBosses) CHECK(bo::ListensTo(b.vtable, 0) >= 10 && bo::HandlerOf(b.vtable) == b.handler);
  CHECK(bo::HandlerOf(hostctx::kStandin) == 0x822546D8u && bo::HandlerOf(hostctx::kDraculaController) == 0x8225DFA0u && bo::HandlerOf(0x821E40A8u) == 0);
}

// One PC's bosses, and what each has been told. Objects lie elsewhere on each PC; the net ids are the same.
struct Pc {
  std::vector<bo::Boss> bosses;
  std::map<uint16_t, std::vector<std::string>> heard;
  int dropped = 0;
};

static std::vector<uint8_t> Send(const Pc& pc, uint32_t acting, const std::string& text) {
  std::vector<uint8_t> m(text.begin(), text.end());
  if (const bo::Boss* b = bo::Sender(acting, pc.bosses, m.data(), uint32_t(m.size()))) {
    m.resize(m.size() + bo::kTailBytes);
    bo::WriteTail({b->vtable, b->net_id}, m.data() + text.size());
  }
  return m;
}
static void Receive(Pc& pc, const std::vector<uint8_t>& m) {
  bo::Tag tag;
  CHECK(bo::ReadTail(m.data(), uint32_t(m.size()), &tag));
  if (const bo::Boss* b = bo::Receiver(tag, pc.bosses))
    pc.heard[b->net_id].push_back(std::string(m.begin(), m.end() - bo::kTailBytes));
  else
    ++pc.dropped;
}

static void TestTwoBosses(uint32_t cls_a, uint32_t cls_b) {
  for (const bool other_order : {false, true}) {
    Pc host, guest;
    host.bosses = {{0x1000, cls_a, 7}, {0x2000, cls_b, 9}};
    guest.bosses = {{0x9000, cls_a, 7}, {0x5000, cls_b, 9}};
    if (other_order) std::swap(guest.bosses[0], guest.bosses[1]);
    Receive(guest, Send(host, 0x2000, "count: dash"));     // (N1: Legion took this for his own defeat)
    Receive(guest, Send(host, 0x1000, "legion: laser"));
    Receive(host, Send(guest, 0x9000, "legion: hit"));      // (a guest's orders, too)
    using V = std::vector<std::string>;
    CHECK(guest.heard[7] == V{"legion: laser"} && guest.heard[9] == V{"count: dash"} && host.heard[7] == V{"legion: hit"} && host.heard[9].empty());
    // one of them is gone here: the other still hears its own, and nobody hears the gone one's
    guest.bosses.erase(guest.bosses.begin());
    const uint16_t left = guest.bosses[0].net_id;
    const size_t before = guest.heard[left].size();
    Receive(guest, Send(host, 0x1000, "a")), Receive(guest, Send(host, 0x2000, "b"));
    CHECK(guest.dropped == 1 && guest.heard[left].size() == before + 1 && guest.heard[left].back() == (left == 7 ? "a" : "b"));
  }
}

static void TestSender() {
  const std::vector<bo::Boss> two = {{0x1000, hostctx::kStandin, 7}, {0x2000, kAsyu, 9}};
  const uint8_t other[4] = {0, 0, 0, 0}, grab[4] = {1, 0, 0, 0};
  CHECK(bo::Sender(0x1000, two, grab, 4) == &two[0] && bo::Sender(0x2000, two, other, 4) == &two[1]);
  CHECK(!bo::Sender(0, two, other, 4) && !bo::Sender(0x7777, two, other, 4));   // nobody it can be told from
  CHECK(bo::Sender(0, two, grab, 4) == &two[1]);                                // asyu's catch, from her shot's code
  const std::vector<bo::Boss> asyus = {{0x1000, kAsyu, 7}, {0x2000, kAsyu, 9}}, one = {{0x1000, kFafni, 3}};
  CHECK(!bo::Sender(0, asyus, grab, 4) && bo::Sender(0x2000, asyus, grab, 4) == &asyus[1]);
  CHECK(bo::Sender(0, one, other, 4) == &one[0] && bo::Sender(0x7777, one, nullptr, 0) == &one[0]);
  CHECK(!bo::Sender(0x1000, {}, other, 4));
  // Dracula's controllers go by their forms' first net id
  const std::vector<bo::Boss> dracula = {{0x1000, hostctx::kStandin, 7}, {0x3000, hostctx::kDraculaController, 20}, {0x4000, hostctx::kDraculaController, 30}};
  CHECK(bo::Receiver({hostctx::kDraculaController, 30}, dracula) == &dracula[2] && bo::Receiver({hostctx::kDraculaController, 20}, dracula) == &dracula[1]);
  CHECK(!bo::Receiver({hostctx::kStandin, bo::Boss::kNone}, dracula) && !bo::Receiver({kDeath, 7}, dracula));   // (the id, but another class: not him)
}

int main() {
  TestTail();
  TestClasses();
  TestTwoBosses(hostctx::kStandin, hostctx::kStandin);   // two DLC bosses, or a copy beside the official one
  TestTwoBosses(kDeath, hostctx::kStandin);              // one of the game's own beside a DLC boss
  TestTwoBosses(kFafni, kFafni);                         // two of the same
  TestSender();
  CHECK(!bo::On() && bo::Sending() == 0 && !bo::Incoming().tagged);
  if (g_failures) return std::printf("test_bossorders: %d failure(s)\n", g_failures), 1;
  return std::printf("test_bossorders: all passed\n"), 0;
}
