// openhod: a pad stops rumbling when the title ends (B-fork-rumble-after-title). Runs harmonyrecomp_app.h's own
// OnTitleExit and StopRumble (cut out by cut_text.py) in a class of the test's; that OnShutdown stops the motors too is
// read in its text (cut_text.py --calls, run_tests.cmd).
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

static std::vector<std::string> g_did;  // in order
namespace rex {
using u32 = uint32_t;
}
namespace rex::hid {
struct IInputSystem {
  static constexpr u32 kMaxUsers = 4;
};
struct Vibration {
  uint16_t left = 0, right = 0;
};
struct Input {
  Vibration motors[IInputSystem::kMaxUsers];
  int SetVibration(u32 user, const Vibration& v) {
    motors[user] = v;
    return 0;
  }
};
}  // namespace rex::hid
namespace rex::kernel {
enum class TitleExitReason { kExit };
}
namespace online::game {
static void TitleEnded() { g_did.push_back("online"); }
}  // namespace online::game
namespace hod::away {
static void Disarm() { g_did.push_back("away"); }
}  // namespace hod::away
static rex::hid::Input g_input;
static bool Quiet() {
  for (const auto& m : g_input.motors)
    if (m.left || m.right) return false;
  return true;
}
struct TitleApp {
  virtual ~TitleApp() = default;
  virtual void OnTitleExit(rex::kernel::TitleExitReason) { g_did.push_back(Quiet() ? "box, quiet" : "box, rumbling"); }
};
struct App : TitleApp {
  static rex::hid::Input& GetInput() { return g_input; }
#include "rumble_stop.inc"
};

int main() {
  int failures = 0;
  for (auto& m : g_input.motors) m = {40000, 20000};
  App app;
  static_cast<TitleApp&>(app).OnTitleExit(rex::kernel::TitleExitReason::kExit);
  // (quiet before the "Title exited" box is up)
  if (g_did.empty() || g_did.back() != "box, quiet") {
    std::printf("FAIL: the pads still rumble while the box is up\n");
    ++failures;
  }
  std::printf("test_rumble_stop: %d failed\n", failures);
  return failures ? 1 : 0;
}
