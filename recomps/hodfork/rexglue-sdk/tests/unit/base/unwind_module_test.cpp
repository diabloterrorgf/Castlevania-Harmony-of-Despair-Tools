/**
 * @file        tests/unit/base/unwind_module_test.cpp
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include <rex/platform/dynlib.h>
#include <rex/platform/file.h>
#include <rex/platform/thread.h>

#include "base/library_name.h"

REX_TEST_CASE("An exception thrown in a loaded module reaches a catch in the executable",
              "[base][module]") {
  rex::platform::DynamicLibrary library;
  const auto path =
      rex::platform::GetExecutableFolder() / rex::detail::ModuleFileName("rexmod-test-unwind");
  REQUIRE(library.Load(path, rex::platform::SymbolResolution::kImmediate));
  const auto thrower = library.GetSymbol<void (*)(int)>("ReXUnwindThrow");
  REQUIRE(thrower != nullptr);
  int caught = 0;
  try {
    thrower(7);
  } catch (const rex::ThreadStop& stop) {
    caught = stop.exit_code;
  }
  CHECK(caught == 7);
}
