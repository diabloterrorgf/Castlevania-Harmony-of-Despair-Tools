// harmonyrecomp: offline unit test of the controller remap logic and the per-copy pad option (pad_remap.h).
// Build and run: src\tests\run_tests.cmd (no game files, no SDK needed).
#include <cstdio>

#include "../pad_remap.h"

using namespace harmony::remap;

static int g_failures = 0;

#define CHECK(cond)                                                     \
  do {                                                                  \
    if (!(cond)) {                                                      \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);       \
      ++g_failures;                                                     \
    }                                                                   \
  } while (0)

// XInput bits.
constexpr uint16_t kUp = 0x0001, kDown = 0x0002, kLeft = 0x0004, kStart = 0x0010, kBack = 0x0020;
constexpr uint16_t kLB = 0x0100, kGuide = 0x0400, kA = 0x1000, kB = 0x2000, kX = 0x4000, kY = 0x8000;

static PadButtons Pad(uint16_t buttons, uint8_t lt = 0, uint8_t rt = 0) { return PadButtons{buttons, lt, rt}; }

static Table With(std::initializer_list<std::pair<const char*, const char*>> changes) {
  Table table = IdentityTable();
  for (const auto& [game, physical] : changes) {
    table[IndexOf(game)] = IndexOf(physical);
  }
  return table;
}

static void TestNames() {
  CHECK(Buttons().size() == kCount);
  CHECK(IndexOf("A") == 0);
  CHECK(IndexOf("a") == 0);
  CHECK(IndexOf(" Start ") == 9);
  CHECK(IndexOf("right") == 15);
  CHECK(IndexOf("None") == kNone);
  CHECK(IndexOf("none") == kNone);
  CHECK(IndexOf("") == kNone);
  CHECK(IndexOf("Guide") == kUnknown);
  CHECK(IndexOf("AB") == kUnknown);
  for (size_t i = 0; i < kCount; ++i) {
    CHECK(IndexOf(Buttons()[i].name) == i);
  }
  CHECK(IsIdentity(IdentityTable()));
  CHECK(!IsIdentity(With({{"A", "B"}})));
}

static void TestIdentity() {
  const Table id = IdentityTable();
  PadButtons pad = Pad(0xFFFF, 200, 40);
  Apply(id, pad);
  CHECK(pad.buttons == 0xFFFF);
  CHECK(pad.left_trigger == 200);
  CHECK(pad.right_trigger == 40);
  pad = Pad(kA | kUp | kGuide, 5, 0);
  Apply(id, pad);
  CHECK(pad.buttons == (kA | kUp | kGuide));
  CHECK(pad.left_trigger == 5);
}

static void TestSwap() {
  const Table swap = With({{"A", "B"}, {"B", "A"}});
  PadButtons pad = Pad(kA);
  Apply(swap, pad);
  CHECK(pad.buttons == kB);
  pad = Pad(kB | kX);
  Apply(swap, pad);
  CHECK(pad.buttons == (kA | kX));
  // A physical button pressing two game buttons.
  const Table both = With({{"Y", "A"}});
  pad = Pad(kA);
  Apply(both, pad);
  CHECK(pad.buttons == (kA | kY));
}

static void TestNone() {
  const Table none = With({{"Back", "None"}});
  PadButtons pad = Pad(kBack | kStart);
  Apply(none, pad);
  CHECK(pad.buttons == kStart);
}

static void TestTriggers() {
  // Game LT from physical RT keeps the analog value; game RT from LT the same.
  const Table swap = With({{"LT", "RT"}, {"RT", "LT"}});
  PadButtons pad = Pad(0, 10, 220);
  Apply(swap, pad);
  CHECK(pad.left_trigger == 220);
  CHECK(pad.right_trigger == 10);
  // Game A from physical RT: pressed past the threshold only.
  const Table a_from_rt = With({{"A", "RT"}});
  pad = Pad(0, 0, kTriggerThreshold);
  Apply(a_from_rt, pad);
  CHECK(pad.buttons == 0);
  pad = Pad(0, 0, kTriggerThreshold + 1);
  Apply(a_from_rt, pad);
  CHECK(pad.buttons == kA);
  CHECK(pad.right_trigger == kTriggerThreshold + 1);  // game RT still reads its own trigger
  // Game LT from physical LB: fully pulled or released.
  const Table lt_from_lb = With({{"LT", "LB"}});
  pad = Pad(kLB, 77, 0);
  Apply(lt_from_lb, pad);
  CHECK(pad.left_trigger == 0xFF);
  CHECK(pad.buttons == kLB);
  pad = Pad(0, 77, 0);
  Apply(lt_from_lb, pad);
  CHECK(pad.left_trigger == 0);
}

static void TestPassThrough() {
  // Guide and bit 0x0800 are not in the table and pass through any mapping.
  const Table swap = With({{"A", "B"}, {"B", "A"}});
  PadButtons pad = Pad(kGuide | 0x0800);
  Apply(swap, pad);
  CHECK(pad.buttons == (kGuide | 0x0800));
}

static void TestDiagonal() {
  // Remapped d-pad directions combine: a diagonal stays a diagonal.
  const Table flip = With({{"Up", "Down"}, {"Down", "Up"}});
  PadButtons pad = Pad(kUp | kLeft);
  Apply(flip, pad);
  CHECK(pad.buttons == (kDown | kLeft));
}

static void TestPressesOnly() {
  // The SDK passes the presses latched between two reads as a state holding only buttons (triggers 0).
  const Table swap = With({{"A", "B"}, {"B", "A"}, {"LT", "RT"}});
  PadButtons pad = Pad(kA);
  Apply(swap, pad);
  CHECK(pad.buttons == kB);
  CHECK(pad.left_trigger == 0);
}

static void TestPadOption() {
  PadOption o = ParsePadOption("2");
  CHECK(o.valid && o.pad == 2 && !o.focus);
  o = ParsePadOption("4f");
  CHECK(o.valid && o.pad == 4 && o.focus);
  o = ParsePadOption(" 1F ");
  CHECK(o.valid && o.pad == 1 && o.focus);
  CHECK(!ParsePadOption("").valid);
  CHECK(!ParsePadOption("0").valid);
  CHECK(!ParsePadOption("5").valid);
  CHECK(!ParsePadOption("9").valid);
  CHECK(!ParsePadOption("f").valid);
  CHECK(!ParsePadOption("12").valid);
  CHECK(!ParsePadOption("2x").valid);
}

int main() {
  TestNames();
  TestIdentity();
  TestSwap();
  TestNone();
  TestTriggers();
  TestPassThrough();
  TestDiagonal();
  TestPressesOnly();
  TestPadOption();
  if (g_failures == 0) {
    std::printf("pad remap: all passed\n");
    return 0;
  }
  std::printf("pad remap: %d failed\n", g_failures);
  return 1;
}
