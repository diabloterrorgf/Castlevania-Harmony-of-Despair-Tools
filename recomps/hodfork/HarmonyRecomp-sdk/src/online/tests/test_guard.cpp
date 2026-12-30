// OpenHoD online: R1 step 2 guard (game/guard.h) and reltypes' annotated wire (game/reltypes.h). Run by
// src/online/tests/run_tests.cmd.
#include <cstdio>
#include <map>
#include <vector>

#include "../game/guard.h"
#include "../game/reltypes.h"

using namespace online::game;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

// A type-3 payload: count, then {u16 id BE, f32 damage BE, u8 flags}.
static std::vector<uint8_t> Type3(const std::vector<uint16_t>& ids) {
  std::vector<uint8_t> p{static_cast<uint8_t>(ids.size())};
  for (uint16_t id : ids) {
    p.push_back(static_cast<uint8_t>(id >> 8));
    p.push_back(static_cast<uint8_t>(id));
    p.insert(p.end(), {0x41, 0x20, 0x00, 0x00, 0x01});  // 10.0f, flags 1
  }
  return p;
}

int main() {
  std::map<uint16_t, guard::Local> here = {{1, {true, 0xA, 0}}, {2, {true, 0xB, 1}}, {3, {true, 0xC, 0}}};
  auto lookup_here = [&](uint16_t id) {
    auto it = here.find(id);
    return it == here.end() ? guard::Local{} : it->second;
  };

  // What may come over the reliable lane: R1's types, or one this PC carries itself; never fewer records than the count.
  {
    auto p = Type3({1, 2, 3});
    CHECK(guard::Carried(3, p.data(), p.size(), 0) && guard::Carried(16, p.data(), 1, 0) && guard::Carried(16, nullptr, 0, 0));
    for (int t = 0; t < 256; ++t)
      if (t != 3 && t != 9 && t != 16) CHECK(!guard::Carried(static_cast<uint8_t>(t), p.data(), p.size(), 0));
    CHECK(guard::Carried(5, p.data(), p.size(), 1u << 5) && !guard::Carried(69, p.data(), p.size(), 1u << 5));
    CHECK(!guard::Carried(3, p.data(), p.size() - 1, 0) && !guard::Carried(3, nullptr, 0, 0));
    p[0] = 255;
    CHECK(!guard::Carried(3, p.data(), p.size(), 0) && !guard::Carried(9, p.data(), p.size(), 0));
  }

  // Whose HP a payload takes: every record that does, no flag alone, no healing, no value that is no number.
  {
    std::vector<uint16_t> got;
    const auto each = [&](uint16_t id) { got.push_back(id); };
    auto p = Type3({1, 2, 0x1234, 4});
    p[1 + 7 + 2] = 0, p[1 + 7 + 3] = 0;                                   // enemy 2: 0
    p[1 + 3 * 7 + 2] = 0xC1;                                              // enemy 4: -10
    guard::Struck(p, each);
    CHECK((got == std::vector<uint16_t>{1, 0x1234}));
    got.clear();
    p[1 + 2] = 0x7F, p[1 + 3] = 0xC0;                                     // enemy 1: no number
    guard::Struck(p, each);
    CHECK((got == std::vector<uint16_t>{0x1234}));
    got.clear();
    p.pop_back();
    guard::Struck(p, each), guard::Struck({}, each), guard::Struck({0}, each);
    CHECK(got.empty());
  }

  // Same enemies on both PCs: nothing dropped, payload unchanged.
  {
    auto p = Type3({1, 2, 3});
    const auto t = guard::Trailer(3, p.data(), p.size(), lookup_here);
    CHECK(t.size() == 1 + 3 * 6 && t[0] == 3);
    auto q = p;
    CHECK(guard::Filter(3, &q, t, lookup_here).empty());
    CHECK(q == p);
  }

  // The sender's enemy 2 is another class, its enemy 3 an older life: both dropped, enemy 1 kept, count rewritten.
  {
    std::map<uint16_t, guard::Local> there = {{1, {true, 0xA, 0}}, {2, {true, 0xD, 1}}, {3, {true, 0xC, 1}}};
    auto p = Type3({1, 2, 3});
    const auto t = guard::Trailer(3, p.data(), p.size(), [&](uint16_t id) { return there[id]; });
    auto q = p;
    const auto d = guard::Filter(3, &q, t, lookup_here);
    CHECK(d.size() == 2 && d[0].net_id == 2 && d[0].their_cls == 0xD && d[0].our_cls == 0xB);
    CHECK(d[1].net_id == 3 && d[1].their_gen == 1 && d[1].our_gen == 0);
    CHECK(q.size() == 1 + 7 && q[0] == 1 && q[1] == 0 && q[2] == 1);
  }

  // A net id unknown on either side is kept (the game ignores it, as before).
  {
    auto p = Type3({7});
    const auto t = guard::Trailer(3, p.data(), p.size(), [](uint16_t) { return guard::Local{}; });
    auto q = p;
    CHECK(guard::Filter(3, &q, t, lookup_here).empty() && q == p);
    std::map<uint16_t, guard::Local> there = {{7, {true, 0x1, 0}}};
    const auto t2 = guard::Trailer(3, p.data(), p.size(), [&](uint16_t id) { return there[id]; });
    CHECK(guard::Filter(3, &q, t2, lookup_here).empty() && q == p);
  }

  // Type 9 (10-byte records), a malformed payload or a trailer that does not fit: nothing dropped.
  {
    std::vector<uint8_t> p9{1, 0, 2, 0, 0, 0, 1, 0, 0, 0, 2};
    std::map<uint16_t, guard::Local> there = {{2, {true, 0xB, 0}}};
    const auto t = guard::Trailer(9, p9.data(), p9.size(), [&](uint16_t id) { return there[id]; });
    auto q = p9;
    const auto d = guard::Filter(9, &q, t, lookup_here);
    CHECK(d.size() == 1 && d[0].net_id == 2 && q.size() == 1 && q[0] == 0);
    auto bad = Type3({1, 2});
    bad.pop_back();
    CHECK(guard::Trailer(3, bad.data(), bad.size(), lookup_here).empty());
    auto p = Type3({1, 2});
    auto q2 = p;
    CHECK(guard::Filter(3, &q2, std::vector<uint8_t>{3, 0, 0}, lookup_here).empty() && q2 == p);
    CHECK(guard::Trailer(16, p.data(), p.size(), lookup_here).empty());  // type 16 is not guarded
  }

  // Lives: a dead -> alive change is a new life; the first sighting is life 0.
  {
    guard::Lives l;
    l.Observe(5, 0xA, false);
    CHECK(l.Get(5).found && l.Get(5).gen == 0);
    l.Observe(5, 0xA, true);
    CHECK(l.Get(5).gen == 0);
    l.Observe(5, 0xA, false);
    CHECK(l.Get(5).gen == 1);
    l.Observe(6, 0xB, true);  // first seen dead (waiting for its first spawn): its first life is still 0
    l.Observe(6, 0xB, false);
    CHECK(l.Get(6).gen == 0);
    l.Observe(6, 0xB, true);
    l.Observe(6, 0xB, false);
    CHECK(l.Get(6).gen == 1);
    CHECK(!l.Get(9).found);
    l.Reset();
    CHECK(!l.Get(5).found);
  }

  // reltypes' annotated wire round trip.
  {
    const std::vector<uint8_t> payload{3, 1, 2, 3}, trailer{9, 8};
    const auto w = reltypes::EncodeAnnotated(3, payload.data(), payload.size(), trailer);
    uint8_t type = 0;
    std::vector<uint8_t> p, t;
    CHECK(reltypes::DecodeAnnotated(w.data(), w.size(), &type, &p, &t) && type == 3 && p == payload && t == trailer);
    CHECK(!reltypes::DecodeAnnotated(w.data(), 4, &type, &p, &t));
  }

  if (g_failures) {
    std::printf("test_guard: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_guard: all passed\n");
  return 0;
}
