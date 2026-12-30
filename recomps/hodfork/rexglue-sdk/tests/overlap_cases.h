/**
 * @file        tests/overlap_cases.h
 * @brief       Overlapping copies that a plain forward or block wise copy gets wrong
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <algorithm>
#include <array>
#include <vector>

#include <rex/types.h>

namespace rex::test {

/** A copy inside one buffer. */
struct OverlapCase {
  u32 from;
  u32 to;
  u32 size;
};

/**
 * Copies forwards and backwards by 16 and 24 bytes, the distances title updates use, and by one
 * byte. 0x800 is the length of most steps of a title update; C libraries copy the other lengths
 * with other code.
 */
inline constexpr std::array<OverlapCase, 14> kOverlapCases = {{
    {0x100, 0x110, 0x800},
    {0x110, 0x100, 0x800},
    {0x100, 0x118, 0x800},
    {0x118, 0x100, 0x800},
    {0x100, 0x101, 0x800},
    {0x101, 0x100, 0x800},
    {0x107, 0x117, 0x7FD},
    {0x117, 0x107, 0x7FD},
    {0x100, 0x110, 0x60},
    {0x110, 0x100, 0x60},
    {0x100, 0x118, 0x1C},
    {0x118, 0x100, 0x1C},
    {0x100, 0x110, 0x6000},
    {0x110, 0x100, 0x6000},
}};

/** Size of a buffer every case fits in, with untouched bytes on both sides. */
inline constexpr u32 kOverlapBufferSize = 0x6200;

/** Bytes 1 to 255 without a period a shifted copy could hide in, and without a zero. */
inline std::vector<u8> OverlapPattern(u32 size = kOverlapBufferSize) {
  std::vector<u8> bytes(size);
  u32 state = 0x2545F491;
  for (u8& byte : bytes) {
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    byte = static_cast<u8>(state % 255 + 1);
  }
  return bytes;
}

/** The buffer after a copy of one case, made through a second buffer. */
inline std::vector<u8> OverlapExpected(const std::vector<u8>& before, const OverlapCase& c) {
  std::vector<u8> after = before;
  std::copy_n(before.begin() + c.from, c.size, after.begin() + c.to);
  return after;
}

}  // namespace rex::test
