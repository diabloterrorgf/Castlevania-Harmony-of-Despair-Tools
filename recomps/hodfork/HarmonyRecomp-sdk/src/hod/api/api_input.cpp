// OpenHoD game API: pad buttons held or masked per seat (api_input.h).
#include "api_input.h"

#include <atomic>
#include <cctype>

namespace hod::api::input {

namespace {

struct Name {
  const char* name;
  uint32_t bit;
};
constexpr Name kNames[] = {
    {"up", 0x0001},    {"down", 0x0002}, {"left", 0x0004}, {"right", 0x0008}, {"start", 0x0010}, {"back", 0x0020},
    {"ls", 0x0040},    {"rs", 0x0080},   {"lb", 0x0100},   {"rb", 0x0200},    {"a", 0x1000},     {"b", 0x2000},
    {"x", 0x4000},     {"y", 0x8000},    {"lt", kLT},      {"rt", kRT},
};
constexpr uint32_t kAll = 0x03FFu | 0xF000u | kLT | kRT;   // (the named bits; the guide button is never injected)

// Per seat and kind (0 held, 1 masked): the bits and the frames left. Written on the drain's thread only; the filter
// reads them. A count of 0 means off whatever the bits say.
std::atomic<uint32_t> g_bits[kSeats][2];
std::atomic<int> g_left[kSeats][2];

}  // namespace

bool Parse(const json::Value& names, uint32_t* bits, std::string* bad) {
  *bits = 0;
  if (!names.is_array()) {
    *bad = "buttons must be an array of names";
    return false;
  }
  for (const json::Value& v : names.items()) {
    if (!v.is_string()) {
      *bad = "a button name must be a string";
      return false;
    }
    std::string n;
    for (char ch : v.as_string()) n.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(ch))));
    bool found = false;
    for (const Name& k : kNames) {
      if (n == k.name) {
        *bits |= k.bit;
        found = true;
      }
    }
    if (!found) {
      *bad = "unknown button '" + v.as_string() + "'";
      return false;
    }
  }
  return true;
}

bool Set(int seat, uint32_t bits, int ticks, bool suppress) {
  if (seat < 0 || seat >= kSeats || ticks < 0 || ticks > kMaxTicks) return false;
  const int k = suppress ? 1 : 0;
  g_left[seat][k].store(0, std::memory_order_release);   // (off while the bits change)
  g_bits[seat][k].store(bits & kAll, std::memory_order_release);
  g_left[seat][k].store(bits ? ticks : 0, std::memory_order_release);
  return true;
}

void Tick() {
  for (int s = 0; s < kSeats; s++)
    for (int k = 0; k < 2; k++) {
      const int left = g_left[s][k].load(std::memory_order_acquire);
      if (left > 0) g_left[s][k].store(left - 1, std::memory_order_release);
    }
}

bool Active() {
  for (int s = 0; s < kSeats; s++)
    for (int k = 0; k < 2; k++)
      if (g_left[s][k].load(std::memory_order_acquire) > 0) return true;
  return false;
}

void Apply(uint32_t user, uint16_t& buttons, uint8_t& left_trigger, uint8_t& right_trigger) {
  if (user >= static_cast<uint32_t>(kSeats)) return;
  if (g_left[user][0].load(std::memory_order_acquire) > 0) {
    const uint32_t held = g_bits[user][0].load(std::memory_order_acquire);
    buttons = static_cast<uint16_t>(buttons | (held & 0xFFFF));
    if (held & kLT) left_trigger = 255;
    if (held & kRT) right_trigger = 255;
  }
  if (g_left[user][1].load(std::memory_order_acquire) > 0) {
    const uint32_t masked = g_bits[user][1].load(std::memory_order_acquire);
    buttons = static_cast<uint16_t>(buttons & ~(masked & 0xFFFF));
    if (masked & kLT) left_trigger = 0;
    if (masked & kRT) right_trigger = 0;
  }
}

void Clear() {
  for (int s = 0; s < kSeats; s++)
    for (int k = 0; k < 2; k++) {
      g_left[s][k].store(0, std::memory_order_release);
      g_bits[s][k].store(0, std::memory_order_release);
    }
}

}  // namespace hod::api::input
