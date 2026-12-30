// OpenHoD: the Martial Arts page's window (martial.h).
#include "martial.h"

namespace hod::items::martial {

Window Scroll(uint32_t n, uint32_t top, uint32_t before, uint32_t after) {
  Window w{top, after};
  if (n <= kRows) return {0, after};
  const uint32_t last_top = n - kRows;
  if (w.top > last_top) w.top = last_top;
  if (before == 0 && after == kRows - 1) {  // up at row 0: the game wrapped to the last row
    if (w.top > 0) return {w.top - 1, 0};
    return {last_top, kRows - 1};
  }
  if (before == kRows - 1 && after == 0) {  // down at the last row: the game wrapped to row 0
    if (w.top < last_top) return {w.top + 1, kRows - 1};
    return {0, 0};
  }
  return w;
}

}  // namespace hod::items::martial
