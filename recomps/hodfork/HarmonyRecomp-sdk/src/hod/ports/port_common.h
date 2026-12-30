// openhod: what the source ports share (FORK_HEAP_AND_CHAPTERS_DESIGN.md §0): PORT_FUNC defines a replaced game
// function (a strong REX_HOOK_RAW definition in the game build; a plain C function under HOD_PORT_TEST, for the
// equivalence tests), PORT_LOG writes one log line (printf in the tests), and big-endian guest loads and stores.
#pragma once

#include "../guestaddr.h"

#include <cstdint>
#include <cstdio>
#include <string>

#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

#if defined(HOD_PORT_TEST)
#ifndef PORT_FUNC
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
#endif
#define PORT_LOG(...) (std::printf("log: "), std::printf(__VA_ARGS__), std::printf("\n"))
#else
#include <rex/logging/log_category.h>
#include <rex/ppc/hook.h>
#ifndef PORT_FUNC
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif
#define PORT_LOG(...) REXLOG_INFO("{}", ::hod::port::Fmt(__VA_ARGS__))
#endif

namespace hod::port {

template <typename... A>
std::string Fmt(const char* f, A... a) {
  char buf[512];
  std::snprintf(buf, sizeof buf, f, a...);
  return buf;
}

inline uint32_t L32(uint8_t* b, uint32_t a) { return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(b, a))); }
inline void S32(uint8_t* b, uint32_t a, uint32_t v) {
  *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(b, a)) = __builtin_bswap32(v);
}
inline uint8_t L8(uint8_t* b, uint32_t a) { return *reinterpret_cast<volatile uint8_t*>(::hod::GuestAt(b, a)); }
inline void S8(uint8_t* b, uint32_t a, uint8_t v) { *reinterpret_cast<volatile uint8_t*>(::hod::GuestAt(b, a)) = v; }

// Big-endian fields in a host byte buffer.
inline uint16_t Get16(const uint8_t* p) { return uint16_t((p[0] << 8) | p[1]); }
inline uint32_t Get32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | uint32_t(p[3]);
}
inline void Put16(uint8_t* p, uint16_t v) {
  p[0] = uint8_t(v >> 8);
  p[1] = uint8_t(v);
}
inline void Put32(uint8_t* p, uint32_t v) {
  p[0] = uint8_t(v >> 24);
  p[1] = uint8_t(v >> 16);
  p[2] = uint8_t(v >> 8);
  p[3] = uint8_t(v);
}

}  // namespace hod::port
