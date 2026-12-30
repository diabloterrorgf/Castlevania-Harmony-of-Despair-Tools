// What the player reads about the graphics driver (driver_notice.h), in every language.
#include <cstdio>
#include <string>

#include "../../driver_notice.h"

using rex::gpu::DriverFallback;
using Reason = rex::gpu::DriverFallbackReason;

static int g_fail = 0;
#define CHECK(x)                                              \
  do {                                                        \
    if (!(x)) {                                               \
      ++g_fail;                                               \
      std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #x); \
    }                                                         \
  } while (0)

static DriverFallback Choice(Reason reason, const char* wanted, const char* used) {
  DriverFallback c;
  c.reason = reason;
  c.wanted = wanted;
  c.used = used;
  return c;
}

int main() {
  using hod::texts::Msg;
  using hod::texts::Say;
  for (int lang = 0; lang < hod::textkeys::kLangs; ++lang) {
    hod::texts::SetLanguage(lang);
    CHECK(harmony::DriverNotice(Choice(Reason::kNone, "d3d12", "d3d12")).empty());
    CHECK(harmony::DriverNotice(Choice(Reason::kCannotStart, "vulkan", "d3d12")) == Say(Msg::kVulkanCannotStart));
    // Direct3D 12 chosen (or never changed) and it can't start
    CHECK(harmony::DriverNotice(Choice(Reason::kCannotStart, "d3d12", "vulkan")) == Say(Msg::kD3D12CannotStart));
    // Vulkan failed once, Direct3D 12 can't start: Vulkan again
    CHECK(harmony::DriverNotice(Choice(Reason::kOnlyOneLeft, "vulkan", "vulkan")) == Say(Msg::kD3D12CannotStart));
    CHECK(harmony::DriverNotice(Choice(Reason::kDeviceLost, "vulkan", "d3d12")).find("{") == std::string::npos);
    CHECK(harmony::DriverNotice(Choice(Reason::kFailedStarts, "vulkan", "d3d12")).find("{") == std::string::npos);
    DriverFallback none = Choice(Reason::kCannotStart, "d3d12", "vulkan");
    CHECK(harmony::NoDriverMessage(none).empty());
    none.none_starts = true;
    none.detail = "d3d12: no adapter. vulkan: no device";
    CHECK(harmony::NoDriverMessage(none) == Say(Msg::kNoDriverStarts) + "\n\n" + none.detail);
  }
  CHECK(!harmony::DriverFailed(Choice(Reason::kNone, "vulkan", "vulkan")));
  CHECK(harmony::DriverFailed(Choice(Reason::kDeviceLost, "vulkan", "d3d12")));
  CHECK(!harmony::DriverFailed(Choice(Reason::kOnlyOneLeft, "vulkan", "vulkan")));  // it runs: "Vulkan failed" would be wrong
  CHECK(!harmony::DriverFailed(Choice(Reason::kCannotStart, "d3d12", "vulkan")));  // Vulkan runs, whatever is picked now
  if (g_fail) return 1;
  std::printf("PASS: driver_notice\n");
  return 0;
}
