/**
 * @file        tests/unit/gpu/frame_spacing_test.cpp
 * @brief       The times between title frames in parts of ten seconds (OpenHoD fork).
 */

#include "rex_test.h"

#include <chrono>

#include "gpu/frame_spacing.h"

using rex::gpu::FrameSpacing;
using std::chrono::milliseconds;

REX_TEST_CASE("frame spacing sums up ten seconds and counts late frames", "[gpu]") {
  FrameSpacing spacing;
  FrameSpacing::Clock::time_point now{};
  CHECK(!spacing.Count(now));
  // 497 frames of 20 ms, one of 40 and one of 20
  for (int i = 0; i < 497; ++i) {
    CHECK(!spacing.Count(now += milliseconds(20)));
  }
  CHECK(!spacing.Count(now += milliseconds(40)));
  const auto part = spacing.Count(now += milliseconds(20));
  REQUIRE(part.has_value());
  CHECK(part->frames == 499);
  CHECK(part->seconds == 10.0);
  CHECK(part->longest_ms == 40.0);
  CHECK(part->longer[0] == 1);
  CHECK(part->longer[1] == 1);
  CHECK(part->longer[2] == 0);

  // the next part holds nothing of the last
  CHECK(!spacing.Count(now += milliseconds(60)));
  const auto next = spacing.Count(now += milliseconds(9940));
  REQUIRE(next.has_value());
  CHECK(next->frames == 2);
  CHECK(next->longer[2] == 2);
  CHECK(next->longest_ms == 9940.0);

  // switched off and on again: the time between counts for nothing
  CHECK(!spacing.Count(now += milliseconds(20)));
  spacing.Stop();
  CHECK(!spacing.Count(now += milliseconds(60000)));
  CHECK(!spacing.Count(now += milliseconds(20)));
  const auto again = spacing.Count(now += milliseconds(9980));
  REQUIRE(again.has_value());
  CHECK(again->frames == 2);
}
