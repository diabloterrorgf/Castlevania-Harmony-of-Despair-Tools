/**
 * @file        memory/copy.h
 * @brief       Copy between ranges that may overlap
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <cstddef>
#include <cstring>

namespace rex::memory {

/**
 * Copies size bytes as if through a buffer of its own, so the ranges may overlap.
 *
 * Use it wherever a title or a title update picks both addresses. The result of std::memcpy on
 * overlapping ranges depends on the C library: on Windows it is the right one, on some Android
 * versions long copies come out damaged, with no error.
 */
inline void CopyOverlapping(void* dest, const void* src, size_t size) {
  std::memmove(dest, src, size);
}

}  // namespace rex::memory
