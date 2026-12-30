/**
 * @file        tests/unit/gpu/present_policy_test.cpp
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include <chrono>
#include <string_view>
#include <thread>
#include <tuple>

#include "gpu/xenos/host/present_policy.h"

using namespace rex::gpu;
using namespace std::chrono_literals;

namespace {

struct ParsedAspect {
  bool parsed;
  u32 width;
  u32 height;
};

ParsedAspect ParseAspect(std::string_view aspect) {
  ParsedAspect result{false, 2560, 1080};
  result.parsed = TryParsePresentAspect(aspect, result.width, result.height);
  return result;
}

}  // namespace

REX_TEST_CASE("A present aspect gives its ratio as the display size", "[gpu][present]") {
  for (const auto& [text, width, height] :
       {std::tuple{"16:9", 16u, 9u}, std::tuple{"4:3", 4u, 3u}, std::tuple{"1280:720", 1280u, 720u},
        std::tuple{"016:09", 16u, 9u}}) {
    INFO(text);
    const ParsedAspect aspect = ParseAspect(text);
    CHECK(aspect.parsed);
    CHECK(aspect.width == width);
    CHECK(aspect.height == height);
  }
}

REX_TEST_CASE("An empty or invalid present aspect keeps the display size", "[gpu][present]") {
  for (const char* text : {"", "16", "16x9", "16:", ":9", "0:9", "16:0", "16:9x", "16:9:1", "-16:9",
                           "+16:9", " 16:9", "16:9 ", "16: 9", "99999999999:1", "1:99999999999"}) {
    INFO(text);
    const ParsedAspect aspect = ParseAspect(text);
    CHECK_FALSE(aspect.parsed);
    CHECK(aspect.width == 2560);
    CHECK(aspect.height == 1080);
  }
}

REX_TEST_CASE("A present aspect stays within the video mode sizes and 16:1 to 1:16",
              "[gpu][present]") {
  CHECK(ParseAspect("4095:4095").parsed);
  CHECK_FALSE(ParseAspect("4096:4096").parsed);
  CHECK_FALSE(ParseAspect("1:4096").parsed);
  CHECK(ParseAspect("16:1").parsed);
  CHECK(ParseAspect("1:16").parsed);
  CHECK_FALSE(ParseAspect("17:1").parsed);
  CHECK_FALSE(ParseAspect("1:17").parsed);
  CHECK(ParseAspect("4080:255").parsed);
  CHECK(ParseAspect("4095:256").parsed);
  CHECK_FALSE(ParseAspect("4095:255").parsed);
  CHECK_FALSE(ParseAspect("1073741824:1080").parsed);
}

REX_TEST_CASE("A 4:3 present aspect pillarboxes a 16:9 output and none leaves it unchanged",
              "[gpu][present]") {
  u32 aspect_x = 16;
  u32 aspect_y = 9;
  const PresentRect unchanged =
      ComputePresentRect(1920, 1080, aspect_x, aspect_y, 100, 100, false, true);
  CHECK(unchanged.x == 0);
  CHECK(unchanged.y == 0);
  CHECK(unchanged.width == 1920);
  CHECK(unchanged.height == 1080);

  REQUIRE(TryParsePresentAspect("4:3", aspect_x, aspect_y));
  const PresentRect pillarbox =
      ComputePresentRect(1920, 1080, aspect_x, aspect_y, 100, 100, false, true);
  CHECK(pillarbox.x == 240);
  CHECK(pillarbox.y == 0);
  CHECK(pillarbox.width == 1440);
  CHECK(pillarbox.height == 1080);

  const PresentRect filled =
      ComputePresentRect(1920, 1080, aspect_x, aspect_y, 100, 100, false, false);
  CHECK(filled.x == 0);
  CHECK(filled.width == 1920);
}

REX_TEST_CASE("Vsync presents with sync interval 1 and never tears", "[gpu][present]") {
  const PresentSync with_tearing = ChoosePresentSync(true, true);
  CHECK(with_tearing.sync_interval == 1);
  CHECK_FALSE(with_tearing.allow_tearing);
  const PresentSync without_tearing = ChoosePresentSync(true, false);
  CHECK(without_tearing.sync_interval == 1);
  CHECK_FALSE(without_tearing.allow_tearing);
}

REX_TEST_CASE("No vsync presents with sync interval 0 and tears when the swap chain allows it",
              "[gpu][present]") {
  const PresentSync tearing = ChoosePresentSync(false, true);
  CHECK(tearing.sync_interval == 0);
  CHECK(tearing.allow_tearing);
  const PresentSync plain = ChoosePresentSync(false, false);
  CHECK(plain.sync_interval == 0);
  CHECK_FALSE(plain.allow_tearing);
}

REX_TEST_CASE("Vsync picks mailbox, then FIFO, never the tearing immediate", "[gpu][present]") {
  CHECK(ChooseVulkanPresentMode(true, {true, true, true}) == VulkanPresentMode::kMailbox);
  CHECK(ChooseVulkanPresentMode(true, {true, false, true}) == VulkanPresentMode::kFifo);
  CHECK(ChooseVulkanPresentMode(true, {false, false, true}) == VulkanPresentMode::kFifo);
  CHECK(ChooseVulkanPresentMode(true, {false, false, false}) == VulkanPresentMode::kFifo);
}

REX_TEST_CASE("No vsync picks the first allowed of immediate, mailbox and relaxed FIFO",
              "[gpu][present]") {
  CHECK(ChooseVulkanPresentMode(false, {true, true, true}) == VulkanPresentMode::kImmediate);
  CHECK(ChooseVulkanPresentMode(false, {false, true, true}) == VulkanPresentMode::kMailbox);
  CHECK(ChooseVulkanPresentMode(false, {false, false, true}) == VulkanPresentMode::kFifoRelaxed);
  CHECK(ChooseVulkanPresentMode(false, {false, false, false}) == VulkanPresentMode::kFifo);
}

REX_TEST_CASE("An overlay paint right after a paint waits for the rest of the interval",
              "[gpu][present]") {
  const auto start = std::chrono::steady_clock::time_point{} + 10s;
  CHECK(GetOverlayPaintDelay(start, start) == kOverlayPaintInterval);
  CHECK(GetOverlayPaintDelay(start + 5ms, start) == kOverlayPaintInterval - 5ms);
}

REX_TEST_CASE("An overlay paint after the interval does not wait", "[gpu][present]") {
  const auto start = std::chrono::steady_clock::time_point{} + 10s;
  CHECK(GetOverlayPaintDelay(start + kOverlayPaintInterval, start) == 0ns);
  CHECK(GetOverlayPaintDelay(start + 1s, start) == 0ns);
}

REX_TEST_CASE("Only a non zero sync interval makes the present vsync implicit", "[gpu][present]") {
  CHECK(IsVsyncImplicit(ChoosePresentSync(true, true)));
  CHECK(IsVsyncImplicit(ChoosePresentSync(true, false)));
  CHECK_FALSE(IsVsyncImplicit(ChoosePresentSync(false, true)));
  CHECK_FALSE(IsVsyncImplicit(ChoosePresentSync(false, false)));
}

REX_TEST_CASE("A paint connection is stale when the requested vsync differs", "[gpu][present]") {
  CHECK_FALSE(IsPaintConnectionVsyncStale(true, true));
  CHECK_FALSE(IsPaintConnectionVsyncStale(false, false));
  CHECK(IsPaintConnectionVsyncStale(true, false));
  CHECK(IsPaintConnectionVsyncStale(false, true));
}

REX_TEST_CASE("The pacer returns at once when a guest frame is ready", "[gpu][present]") {
  OverlayPaintPacer pacer(10s);
  pacer.SignalGuestOutput();
  const auto start = std::chrono::steady_clock::now();
  CHECK(pacer.Wait(start, false));
  CHECK(std::chrono::steady_clock::now() - start < 1s);
  CHECK_FALSE(pacer.Wait(start - 20s, false));
}

REX_TEST_CASE("The pacer skips the wait when forced and consumes the ready flag",
              "[gpu][present]") {
  OverlayPaintPacer pacer(10s);
  pacer.SignalGuestOutput();
  const auto start = std::chrono::steady_clock::now();
  CHECK(pacer.Wait(start, true));
  CHECK_FALSE(pacer.Wait(start, true));
  CHECK(std::chrono::steady_clock::now() - start < 1s);
}

REX_TEST_CASE("The pacer does not wait once the interval has passed", "[gpu][present]") {
  OverlayPaintPacer pacer(10s);
  const auto start = std::chrono::steady_clock::now();
  CHECK_FALSE(pacer.Wait(start - 11s, false));
  CHECK(std::chrono::steady_clock::now() - start < 1s);
}

REX_TEST_CASE("A guest frame wakes the pacer before the interval ends", "[gpu][present]") {
  OverlayPaintPacer pacer(10s);
  const auto start = std::chrono::steady_clock::now();
  std::thread signaler([&pacer] {
    std::this_thread::sleep_for(20ms);
    pacer.SignalGuestOutput();
  });
  const bool pending = pacer.Wait(start, false);
  signaler.join();
  CHECK(pending);
  CHECK(std::chrono::steady_clock::now() - start < 5s);
}

REX_TEST_CASE("The pacer waits out the interval when no guest frame arrives", "[gpu][present]") {
  OverlayPaintPacer pacer(50ms);
  const auto start = std::chrono::steady_clock::now();
  CHECK_FALSE(pacer.Wait(start, false));
  CHECK(std::chrono::steady_clock::now() - start >= 40ms);
}

REX_TEST_CASE("Present scaling reads fit, integer and stretch", "[gpu][present]") {
  CHECK(ParsePresentScaling("fit", true) == PresentScaling::kFit);
  CHECK(ParsePresentScaling("integer", true) == PresentScaling::kInteger);
  CHECK(ParsePresentScaling("stretch", true) == PresentScaling::kStretch);
  CHECK(ParsePresentScaling("", true) == PresentScaling::kFit);
  CHECK(ParsePresentScaling("Integer", true) == PresentScaling::kFit);
}

REX_TEST_CASE("Fit with present_letterbox off reads as stretch", "[gpu][present]") {
  CHECK(ParsePresentScaling("fit", false) == PresentScaling::kStretch);
  CHECK(ParsePresentScaling("integer", false) == PresentScaling::kInteger);
  CHECK(ParsePresentScaling("stretch", false) == PresentScaling::kStretch);
}

REX_TEST_CASE("Integer scaling takes the largest whole multiple that fits", "[gpu][present]") {
  PresentRect rect{};
  REQUIRE(ComputeIntegerPresentRect(3840, 2160, 720, 16, 9, rect));
  CHECK(rect.width == 3840);
  CHECK(rect.height == 2160);
  CHECK(rect.x == 0);
  CHECK(rect.y == 0);

  REQUIRE(ComputeIntegerPresentRect(2560, 1440, 720, 16, 9, rect));
  CHECK(rect.width == 2560);
  CHECK(rect.height == 1440);

  // 1080p holds 1x of 720p only, centred with bars on every side.
  REQUIRE(ComputeIntegerPresentRect(1920, 1080, 720, 16, 9, rect));
  CHECK(rect.width == 1280);
  CHECK(rect.height == 720);
  CHECK(rect.x == 320);
  CHECK(rect.y == 180);
}

REX_TEST_CASE("Integer scaling is limited by the narrower axis", "[gpu][present]") {
  PresentRect rect{};
  // A tall window: 3x fits the height, only 2x the width.
  REQUIRE(ComputeIntegerPresentRect(2600, 2200, 720, 16, 9, rect));
  CHECK(rect.width == 2560);
  CHECK(rect.height == 1440);
  CHECK(rect.x == 20);
  CHECK(rect.y == 380);
  // An odd remainder rounds the offset down.
  REQUIRE(ComputeIntegerPresentRect(2561, 1441, 720, 16, 9, rect));
  CHECK(rect.width == 2560);
  CHECK(rect.x == 0);
  CHECK(rect.y == 0);
}

REX_TEST_CASE("Integer scaling uses the display aspect for the width", "[gpu][present]") {
  PresentRect rect{};
  // 640x480 shown at 16:9: 2x height is 960, at 16:9 that is 1707 wide.
  REQUIRE(ComputeIntegerPresentRect(1920, 1080, 480, 16, 9, rect));
  CHECK(rect.height == 960);
  CHECK(rect.width == 1707);
}

REX_TEST_CASE("Scaled draws leave the size of an integer scaled picture alone", "[gpu][present]") {
  for (const u32 draw_scale : {1u, 2u, 3u}) {
    // 1080p packet, texture padded to 1088 lines.
    CHECK(ActiveSwapDimension(1080, 1088, 1088 * draw_scale) == 1080 * draw_scale);
    const u32 guest_height = ActiveSwapDimension(1080, 1088, 1088);
    REQUIRE(guest_height == 1080);
    PresentRect rect{};
    REQUIRE(ComputeIntegerPresentRect(2560, 1440, guest_height, 16, 9, rect));
    CHECK(rect.width == 1920);
    CHECK(rect.height == 1080);
    CHECK(rect.x == 320);
    CHECK(rect.y == 180);
  }
}

REX_TEST_CASE("The shown part of a swap texture", "[gpu][present]") {
  CHECK(ActiveSwapDimension(0, 720, 1440) == 1440);
  CHECK(ActiveSwapDimension(720, 0, 736) == 720);
  CHECK(ActiveSwapDimension(0, 0, 736) == 736);
  CHECK(ActiveSwapDimension(720, 736, 0) == 0);
  // A packet larger than the texture is cut to it.
  CHECK(ActiveSwapDimension(1080, 720, 1440) == 1440);
  CHECK(ActiveSwapDimension(0, 0, 0) == 0);
}

REX_TEST_CASE("Unscaled swaps are reported once, after a run of them", "[gpu][present]") {
  UnscaledSwapWatch watch;
  // The first picture of a start, then scaled ones.
  CHECK_FALSE(watch.Note(true));
  CHECK_FALSE(watch.Note(false));
  for (u32 i = 1; i < UnscaledSwapWatch::kSwapsBeforeWarning; ++i) {
    CHECK_FALSE(watch.Note(true));
  }
  CHECK(watch.Note(true));
  CHECK_FALSE(watch.Note(true));
  CHECK_FALSE(watch.Note(false));
  for (u32 i = 0; i < 2 * UnscaledSwapWatch::kSwapsBeforeWarning; ++i) {
    CHECK_FALSE(watch.Note(true));
  }
}

REX_TEST_CASE("Integer scaling fails when 1x does not fit", "[gpu][present]") {
  PresentRect rect{1, 2, 3, 4};
  CHECK_FALSE(ComputeIntegerPresentRect(1000, 600, 720, 16, 9, rect));
  CHECK_FALSE(ComputeIntegerPresentRect(1200, 720, 720, 16, 9, rect));
  CHECK(rect.x == 1);
  CHECK(rect.width == 3);
  CHECK_FALSE(ComputeIntegerPresentRect(1920, 1080, 0, 16, 9, rect));
}

REX_TEST_CASE("Present filter reads its four names", "[gpu][present]") {
  CHECK(ParsePresentFilter("bilinear") == PresentFilter::kBilinear);
  CHECK(ParsePresentFilter("nearest") == PresentFilter::kNearest);
  CHECK(ParsePresentFilter("sharp_bilinear") == PresentFilter::kSharpBilinear);
  CHECK(ParsePresentFilter("fsr1") == PresentFilter::kFsr1);
  CHECK(ParsePresentFilter("") == PresentFilter::kBilinear);
  CHECK(ParsePresentFilter("fsr") == PresentFilter::kBilinear);
}

namespace {

constexpr u32 kMaxRt = 16384;

void CheckPass(const PresentPassPlan& plan, u32 index, PresentPassKind kind, u32 width,
               u32 height) {
  REQUIRE(index < plan.count);
  CHECK(plan.passes[index].kind == kind);
  CHECK(plan.passes[index].width == width);
  CHECK(plan.passes[index].height == height);
}

}  // namespace

REX_TEST_CASE("Bilinear and nearest are one pass at the output size", "[gpu][present]") {
  const PresentPassPlan bilinear =
      PlanPresentPasses(PresentFilter::kBilinear, 1280, 720, 1920, 1080, kMaxRt, kMaxRt);
  REQUIRE(bilinear.count == 1);
  CheckPass(bilinear, 0, PresentPassKind::kBilinear, 1920, 1080);
  const PresentPassPlan nearest =
      PlanPresentPasses(PresentFilter::kNearest, 1280, 720, 1920, 1080, kMaxRt, kMaxRt);
  REQUIRE(nearest.count == 1);
  CheckPass(nearest, 0, PresentPassKind::kNearest, 1920, 1080);
}

REX_TEST_CASE("Sharp bilinear prescales by whole multiples, then stretches", "[gpu][present]") {
  // 1280x720 to 3000x1500: 2x on both axes, then bilinear.
  const PresentPassPlan plan =
      PlanPresentPasses(PresentFilter::kSharpBilinear, 1280, 720, 3000, 1500, kMaxRt, kMaxRt);
  REQUIRE(plan.count == 2);
  CheckPass(plan, 0, PresentPassKind::kNearest, 2560, 1440);
  CheckPass(plan, 1, PresentPassKind::kBilinear, 3000, 1500);
  // Different multiples per axis.
  const PresentPassPlan uneven =
      PlanPresentPasses(PresentFilter::kSharpBilinear, 1280, 720, 3900, 1500, kMaxRt, kMaxRt);
  REQUIRE(uneven.count == 2);
  CheckPass(uneven, 0, PresentPassKind::kNearest, 3840, 1440);
}

REX_TEST_CASE("Sharp bilinear at an exact multiple is nearest only", "[gpu][present]") {
  const PresentPassPlan plan =
      PlanPresentPasses(PresentFilter::kSharpBilinear, 1280, 720, 3840, 2160, kMaxRt, kMaxRt);
  REQUIRE(plan.count == 1);
  CheckPass(plan, 0, PresentPassKind::kNearest, 3840, 2160);
  const PresentPassPlan same =
      PlanPresentPasses(PresentFilter::kSharpBilinear, 1280, 720, 1280, 720, kMaxRt, kMaxRt);
  REQUIRE(same.count == 1);
  CheckPass(same, 0, PresentPassKind::kNearest, 1280, 720);
}

REX_TEST_CASE("Sharp bilinear below 2x is bilinear only", "[gpu][present]") {
  const PresentPassPlan plan =
      PlanPresentPasses(PresentFilter::kSharpBilinear, 1280, 720, 1920, 1080, kMaxRt, kMaxRt);
  REQUIRE(plan.count == 1);
  CheckPass(plan, 0, PresentPassKind::kBilinear, 1920, 1080);
  const PresentPassPlan smaller =
      PlanPresentPasses(PresentFilter::kSharpBilinear, 2560, 1440, 1920, 1080, kMaxRt, kMaxRt);
  REQUIRE(smaller.count == 1);
  CheckPass(smaller, 0, PresentPassKind::kBilinear, 1920, 1080);
}

REX_TEST_CASE("Sharp bilinear keeps the prescale within the image limit", "[gpu][present]") {
  const PresentPassPlan plan =
      PlanPresentPasses(PresentFilter::kSharpBilinear, 1280, 720, 5000, 3000, 4096, 4096);
  REQUIRE(plan.count == 2);
  CheckPass(plan, 0, PresentPassKind::kNearest, 3840, 2880);
  CheckPass(plan, 1, PresentPassKind::kBilinear, 5000, 3000);
}

REX_TEST_CASE("FSR 1 doubles per EASU pass, then sharpens", "[gpu][present]") {
  // 1280x720 to 4K: one 2x pass is not enough (2560x1440), the second reaches 3840x2160.
  const PresentPassPlan plan =
      PlanPresentPasses(PresentFilter::kFsr1, 1280, 720, 3840, 2160, kMaxRt, kMaxRt);
  REQUIRE(plan.count == 3);
  CheckPass(plan, 0, PresentPassKind::kFsrEasu, 2560, 1440);
  CheckPass(plan, 1, PresentPassKind::kFsrEasu, 3840, 2160);
  CheckPass(plan, 2, PresentPassKind::kFsrRcas, 3840, 2160);
}

REX_TEST_CASE("FSR 1 under 2x is one EASU pass", "[gpu][present]") {
  const PresentPassPlan plan =
      PlanPresentPasses(PresentFilter::kFsr1, 1280, 720, 1920, 1080, kMaxRt, kMaxRt);
  REQUIRE(plan.count == 2);
  CheckPass(plan, 0, PresentPassKind::kFsrEasu, 1920, 1080);
  CheckPass(plan, 1, PresentPassKind::kFsrRcas, 1920, 1080);
}

REX_TEST_CASE("FSR 1 never shrinks an axis that is already large enough", "[gpu][present]") {
  const PresentPassPlan plan =
      PlanPresentPasses(PresentFilter::kFsr1, 1280, 720, 1000, 1400, kMaxRt, kMaxRt);
  REQUIRE(plan.count == 3);
  CheckPass(plan, 0, PresentPassKind::kFsrEasu, 1280, 1400);
  CheckPass(plan, 1, PresentPassKind::kFsrRcas, 1280, 1400);
  CheckPass(plan, 2, PresentPassKind::kBilinear, 1000, 1400);
}

REX_TEST_CASE("FSR 1 without upscaling sharpens only", "[gpu][present]") {
  const PresentPassPlan same =
      PlanPresentPasses(PresentFilter::kFsr1, 1280, 720, 1280, 720, kMaxRt, kMaxRt);
  REQUIRE(same.count == 1);
  CheckPass(same, 0, PresentPassKind::kFsrRcas, 1280, 720);
  const PresentPassPlan smaller =
      PlanPresentPasses(PresentFilter::kFsr1, 2560, 1440, 1920, 1080, kMaxRt, kMaxRt);
  REQUIRE(smaller.count == 2);
  CheckPass(smaller, 0, PresentPassKind::kFsrRcas, 2560, 1440);
  CheckPass(smaller, 1, PresentPassKind::kBilinear, 1920, 1080);
}

REX_TEST_CASE("FSR 1 stops after four EASU passes and stretches the rest", "[gpu][present]") {
  const PresentPassPlan plan =
      PlanPresentPasses(PresentFilter::kFsr1, 320, 180, 7680, 4320, kMaxRt, kMaxRt);
  REQUIRE(plan.count == 6);
  CheckPass(plan, 3, PresentPassKind::kFsrEasu, 5120, 2880);
  CheckPass(plan, 4, PresentPassKind::kFsrRcas, 5120, 2880);
  CheckPass(plan, 5, PresentPassKind::kBilinear, 7680, 4320);
}

REX_TEST_CASE("FSR 1 keeps its images within the limit", "[gpu][present]") {
  // Overscan cutoff can make the output larger than the limit; the last pass still draws it.
  const PresentPassPlan plan =
      PlanPresentPasses(PresentFilter::kFsr1, 1280, 720, 5000, 3000, 4096, 2048);
  REQUIRE(plan.count == 4);
  CheckPass(plan, 0, PresentPassKind::kFsrEasu, 2560, 1440);
  CheckPass(plan, 1, PresentPassKind::kFsrEasu, 4096, 2048);
  CheckPass(plan, 2, PresentPassKind::kFsrRcas, 4096, 2048);
  CheckPass(plan, 3, PresentPassKind::kBilinear, 5000, 3000);
}

REX_TEST_CASE("Every plan ends at the output size", "[gpu][present]") {
  for (PresentFilter filter : {PresentFilter::kBilinear, PresentFilter::kNearest,
                               PresentFilter::kSharpBilinear, PresentFilter::kFsr1}) {
    for (const auto& [in_w, in_h, out_w, out_h] :
         {std::tuple<u32, u32, u32, u32>{1280, 720, 1281, 721},
          {1280, 720, 1, 1},
          {1, 1, 1920, 1080},
          {2560, 1440, 2560, 1440},
          {1280, 720, 20000, 11250}}) {
      const PresentPassPlan plan = PlanPresentPasses(filter, in_w, in_h, out_w, out_h, 16384, 16384);
      REQUIRE(plan.count >= 1);
      REQUIRE(plan.count <= kMaxPresentPasses);
      CHECK(plan.passes[plan.count - 1].width == out_w);
      CHECK(plan.passes[plan.count - 1].height == out_h);
      CHECK(plan.passes[plan.count - 1].kind != PresentPassKind::kFsrEasu);
      for (u32 i = 0; i + 1 < plan.count; ++i) {
        CHECK(plan.passes[i].width <= 16384);
        CHECK(plan.passes[i].height <= 16384);
        CHECK(plan.passes[i].kind != PresentPassKind::kBilinear);
      }
    }
  }
}
