# A program outside the SDK that uses an installed Android package of it. tests/android_package/main.cpp
# says what it checks. Configure with the NDK's toolchain file, rexglue_DIR and SDL3_DIR.
cmake_minimum_required(VERSION 3.25)
project(RexAndroidPackage LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_EXTENSIONS OFF)
find_package(rexglue CONFIG REQUIRED)

add_executable(rex-android-package main.cpp)
target_compile_options(rex-android-package PRIVATE -Wall -Wextra -Werror)
rexglue_apply_target_settings(rex-android-package)
rexglue_link_host_allocator(rex-android-package)
# Shared libraries, and one static library.
target_link_libraries(rex-android-package PRIVATE rex::kernel rex::ppc rex::base rex::tlsf)
