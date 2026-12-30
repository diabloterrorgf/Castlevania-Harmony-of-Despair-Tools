// OpenHoD online: what a game message from another PC must look like (netlimits.h). Run by src/online/tests/run_tests.cmd.
#include <bit>
#include <cstdio>
#include <limits>
#include <vector>

#include "../game/netlimits.h"
#include "../../hod/net/castfits.h"

using namespace online::game::netlimits;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

using Bytes = std::vector<uint8_t>;
static void Put(Bytes* b, uint32_t v) {
  for (int s = 24; s >= 0; s -= 8) b->push_back(static_cast<uint8_t>(v >> s));
}
static Bytes Gimmick(uint32_t index, uint32_t code, std::vector<uint32_t> args) {
  Bytes b;
  Put(&b, index), Put(&b, code), Put(&b, 1234), Put(&b, static_cast<uint32_t>(4 * args.size()));
  for (uint32_t a : args) Put(&b, a);
  return b;
}
static bool Ok(uint32_t type, const Bytes& b, const Who& who = {33, 32, false}) {
  return Refuse(type, b.data(), static_cast<uint32_t>(b.size()), who) == nullptr;
}

int main() {
  // Gimmicks: as the game sends them, for every number of arguments an event holds.
  for (uint32_t n = 0; n <= 60; ++n) CHECK(Ok(14, Gimmick(n, 9, std::vector<uint32_t>(n, 7))));
  CHECK(Ok(14, Gimmick(0x7FFFFFFF, 1, {5})));  // (past the list: the game itself finds nothing)
  CHECK(!Ok(14, Gimmick(0x80000000, 1, {5})) && !Ok(14, Gimmick(0xFFFFFFFF, 1, {5})));
  CHECK(!Ok(14, Gimmick(0, 9, std::vector<uint32_t>(61, 7))));
  {
    Bytes b = Gimmick(3, 6, {1, 2, 3, 4});
    for (size_t n = 0; n < b.size(); ++n) CHECK(!Ok(14, Bytes(b.begin(), b.begin() + n)));
    b[12] = 0xFF;
    CHECK(!Ok(14, b));
  }
  // A chest's item: the sender's own, or another player's, but never this PC's (32).
  CHECK(Ok(14, Gimmick(3, 10, {77, 1, 33})) && Ok(14, Gimmick(3, 10, {77, 1, 34})));
  CHECK(!Ok(14, Gimmick(3, 10, {77, 1, 32})) && !Ok(14, Gimmick(3, 10, {77, 1, 0x120})));  // (the game reads the low byte)
  CHECK(Ok(14, Gimmick(3, 10, {77, 1, 32}), {33, -1, false}) && Ok(14, Gimmick(3, 12, {77, 1, 32})));
  CHECK(!Ok(14, Gimmick(3, 10, {77, 1})));
  // The host's own messages.
  for (uint32_t type : {7u, 16u}) CHECK(Ok(type, {1, 2, 3, 4}) && !Ok(type, {1, 2, 3, 4}, {33, 32, true}));
  for (uint32_t type : {0u, 1u, 2u, 3u, 4u, 5u, 6u, 8u, 9u, 10u, 11u, 12u, 13u, 15u}) CHECK(Ok(type, {1, 2, 3, 4}, {33, 32, true}));
  // The menu after a stage.
  for (uint8_t c = 0; c <= 8; ++c) CHECK(Ok(17, {0, 0, 0, c, 33, 0, 0, 0}));
  CHECK(!Ok(17, {0, 0, 0, 9, 33, 0, 0, 0}) && !Ok(17, {0xFF, 0xFF, 0xFF, 0xFF, 33, 0, 0, 0}) && !Ok(17, {0, 0, 0, 1, 34, 0, 0, 0}) &&
        !Ok(17, {0, 0, 0, 1}));
  CHECK(Refuse(14, nullptr, 40, {}) && Refuse(17, nullptr, 8, {}) && !Refuse(5, nullptr, 0, {}));

  // Damage.
  {
    const float inf = std::numeric_limits<float>::infinity(), nan = std::numeric_limits<float>::quiet_NaN();
    const float sent[] = {25.f, 0.f, -3.f, nan, inf, -inf, kHighDamage};
    Bytes b = {7};
    for (float f : sent) {
      b.push_back(0), b.push_back(9);
      Put(&b, std::bit_cast<uint32_t>(f));
      b.push_back(3);
    }
    const Bytes was = b;
    bool high = true;
    CHECK(CleanDamage(b.data(), static_cast<uint32_t>(b.size()), &high) == 3 && !high);
    for (int i = 0; i < 7; ++i) {
      const bool bad = i >= 3 && i <= 5;
      for (int k = 0; k < 7; ++k) CHECK(b[1 + 7 * i + k] == (bad && k >= 2 ? 0 : was[1 + 7 * i + k]));
    }
    Bytes big = {1, 0, 9};
    Put(&big, std::bit_cast<uint32_t>(100001.f)), big.push_back(0);
    CHECK(CleanDamage(big.data(), static_cast<uint32_t>(big.size()), &high) == 0 && high);
    Bytes cut = {255, 0, 9, 0x7F, 0x80};  // (a count past its end)
    CHECK(CleanDamage(cut.data(), static_cast<uint32_t>(cut.size()), &high) == 0 && cut[3] == 0x7F && CleanDamage(nullptr, 0, &high) == 0);
  }

  // A cast in a player record: the slots the game has.
  for (int slot = 0; slot < 256; ++slot) CHECK(hod::net::CastFits(static_cast<uint8_t>(slot)) == (slot <= 4));

  std::printf(g_failures ? "test_netlimits: %d failure(s)\n" : "test_netlimits: all passed\n", g_failures);
  return g_failures ? 1 : 0;
}
