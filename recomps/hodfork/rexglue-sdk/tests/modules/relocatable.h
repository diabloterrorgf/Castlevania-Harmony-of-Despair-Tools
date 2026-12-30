/**
 * @file        tests/modules/relocatable.h
 * @brief       Layout the relocatable test library and its module files share
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <rex/types.h>

namespace rex::test::relocatable {

inline constexpr u32 kBuiltBase = 0x8E000000;
inline constexpr u32 kImageSize = 0x10000;
inline constexpr u32 kHeaderBytes = 0x1EC; /**< XEX header size of the file the tests build. */
inline constexpr u32 kFunctionOffset = 0x100;
inline constexpr u32 kReadValueOffset = 0x200;
inline constexpr u32 kPointerOffset = 0x1020; /**< Holds the guest address of the value. */
inline constexpr u32 kValueOffset = 0x1030;

}  // namespace rex::test::relocatable
