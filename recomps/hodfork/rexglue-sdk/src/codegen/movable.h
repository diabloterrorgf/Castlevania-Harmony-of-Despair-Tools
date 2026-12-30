/**
 * @file        codegen/movable.h
 * @brief       Where a module's image holds addresses of its own, for `movable = true`
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <optional>
#include <string>
#include <vector>

#include <rex/types.h>

namespace rex::codegen {

class BinaryView;

/**
 * Reports whether the immediate of a lis or addis is the high half of an address in the image, with
 * the carry a negative low half leaves. A module that moves changes exactly these immediates, in its
 * code and in its image.
 */
bool IsOwnHighHalf(const BinaryView& binary, u32 immediate);

/**
 * Finds the big endian halfwords that hold the high half of an address in the image. An image base is
 * 64 KiB aligned, so nothing else changes when the image moves. Executable sections give the
 * immediates of lis and addis, the others every aligned word with an address of the image. Resources
 * and import records are left out: they hold no pointers when the image moves.
 *
 * @param error Receives why the module can't move.
 * @return Offsets from the image base in ascending order, or nothing with error set.
 */
std::optional<std::vector<u32>> FindMovingHalves(const BinaryView& binary, std::string& error);

}  // namespace rex::codegen
