# The test app's library. android_app.py configures it with the NDK's toolchain file, rexglue_DIR and SDL3_DIR.
cmake_minimum_required(VERSION 3.25)
project(OpenHodTestApp LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_EXTENSIONS OFF)
find_package(SDL3 CONFIG REQUIRED)
find_package(rexglue CONFIG REQUIRED)

add_library(openhodtest SHARED main.cpp)
target_compile_options(openhodtest PRIVATE -Wall -Wextra -Werror)
rexglue_apply_target_settings(openhodtest)
rexglue_link_host_allocator(openhodtest)
target_link_libraries(openhodtest PRIVATE rex::app rex::kernel rex::base SDL3::SDL3 log)
