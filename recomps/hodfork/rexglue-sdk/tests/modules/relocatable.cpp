/**
 * @file        tests/modules/relocatable.cpp
 * @brief       Recompiled library that runs at any image base, copied once per module the tests
 * load
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include <rex/types.h>
#include <rex/memory.h>
#include <rex/ppc/image.h>
#include <rex/platform.h>
#include <rex/ppc/recompiled_code.h>
#include <rex/kernel/function_dispatcher.h>

#include "relocatable.h"

namespace {

using namespace rex::test::relocatable;

rex::u32 g_base = kBuiltBase;
rex::u32 g_table = kBuiltBase + kImageSize;

/** Reads the module's own value through the pointer its image holds. */
void ReadValue(PPCContext& ctx, rex::u8* base) {
  const rex::u32 pointer = rex::memory::load_and_swap<rex::u32>(base + g_base + kPointerOffset);
  ctx.r3.u64 = rex::memory::load_and_swap<rex::u32>(base + pointer);
}

/** Calls ReadValue through the function table, as generated code makes an indirect call. */
void Function(PPCContext& ctx, rex::u8* base) {
  auto* function = *reinterpret_cast<PPCFunc**>(base + g_table + rex::u64{kReadValueOffset} * 2);
  function(ctx, base);
}

rex::ppc::PPCImage g_image;

void MoveWords(rex::u8* bytes, rex::u64 size, rex::u32 image_base) {
  for (rex::u64 at = 0; at + 4 <= size; at += 4) {
    const rex::u32 value = rex::memory::load_and_swap<rex::u32>(bytes + at);
    if (value >= kBuiltBase && value < kBuiltBase + kImageSize) {
      rex::memory::store_and_swap<rex::u32>(bytes + at, value - kBuiltBase + image_base);
    }
  }
}

#ifdef REX_TEST_MOVABLE
bool MoveImage(rex::u8* image, rex::u64 size, rex::u32 image_base) {
  if (size != kImageSize) {
    return false;
  }
  MoveWords(image, size, image_base);
  return true;
}
#else
bool MoveFile(rex::u8* file, rex::u64 size, rex::u32 image_base) {
  if (size != kImageSize + kHeaderBytes) {
    return false;
  }
  MoveWords(file, size, image_base);
  return true;
}
#endif

bool Place(rex::u32 image_base, rex::u32 table_base) {
  g_base = image_base;
  g_table = table_base;
  return true;
}

#ifdef REX_TEST_MOVABLE
const rex::ppc::PPCMovableImage kMovable = {
    .image_bytes = kImageSize,
    .image_base = kBuiltBase,
    .table_base = kBuiltBase + kImageSize,
    .move_image = MoveImage,
    .place = Place,
};
#else
const rex::ppc::PPCRelocatableImage kRelocatable = {
    .image_bytes = kImageSize,
    .move_file = MoveFile,
    .place = Place,
};
#endif

}  // namespace

extern "C" REX_DETAIL_EXPORT void ReXRegisterModule(rex::kernel::IFunctionRegistrar* registrar) {
  registrar->SetFunction(g_base + kFunctionOffset, Function);
  registrar->SetFunction(g_base + kReadValueOffset, ReadValue);
}

extern "C" REX_DETAIL_EXPORT const rex::ppc::PPCImage* ReXGetModuleImage() {
  g_image = {
      .code_base = g_base,
      .code_size = kImageSize,
      .image_base = g_base,
      .image_size = kImageSize,
      .function_table_base = g_table,
      .func_mappings = nullptr,
  };
  return &g_image;
}

#ifdef REX_TEST_MOVABLE
extern "C" REX_DETAIL_EXPORT const rex::ppc::PPCMovableImage* ReXGetMovableImage() {
  return &kMovable;
}
#else
extern "C" REX_DETAIL_EXPORT const rex::ppc::PPCRelocatableImage* ReXGetRelocatableImage() {
  return &kRelocatable;
}
#endif
