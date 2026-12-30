// OpenHoD: the fork's controller actions (controls.h).
#include "controls.h"

#include <array>
#include <atomic>
#include <mutex>

namespace hod::controls {

namespace {

constexpr std::array<uint8_t, kButtons> kCodes = {13, 14, 15, 16, 7, 8, 9, 10, 6};
constexpr std::array<uint8_t, kActionCount> kDefaults = {kButtonA};

// one per action, in action order (kDefaults' values)
std::atomic<uint8_t> g_bind[kActionCount] = {kButtonA};
static_assert(kActionCount == 1, "g_bind's initialiser lists one default per action");
std::atomic<uint32_t> g_gen{0};

// Entries of actions this build does not know, kept from the last Decode for the next Encode.
std::mutex g_mu;
std::vector<std::array<uint8_t, 2>> g_unknown;

bool Known(uint8_t action) { return action >= 1 && action <= kActionCount; }
bool ValidButton(uint8_t button) { return button < kButtons || button == kUnbound; }

}  // namespace

uint8_t ButtonCode(uint8_t button) { return button < kButtons ? kCodes[button] : 0; }

uint8_t Default(Action a) {
  const auto i = static_cast<uint8_t>(a);
  return Known(i) ? kDefaults[i - 1] : kUnbound;
}

uint8_t Binding(Action a) {
  const auto i = static_cast<uint8_t>(a);
  return Known(i) ? g_bind[i - 1].load(std::memory_order_acquire) : kUnbound;
}

bool SetBinding(Action a, uint8_t button, uint8_t refuse) {
  const auto i = static_cast<uint8_t>(a);
  if (!Known(i) || !ValidButton(button)) return false;
  if (button != kUnbound && button == refuse) return false;
  if (g_bind[i - 1].exchange(button, std::memory_order_acq_rel) != button)
    g_gen.fetch_add(1, std::memory_order_acq_rel);
  return true;
}

void ResetDefaults() {
  bool changed = false;
  for (uint8_t i = 1; i <= kActionCount; ++i)
    changed |= g_bind[i - 1].exchange(kDefaults[i - 1], std::memory_order_acq_rel) != kDefaults[i - 1];
  if (changed) g_gen.fetch_add(1, std::memory_order_acq_rel);
}

void Clear() {
  {
    std::lock_guard lock(g_mu);
    g_unknown.clear();
  }
  ResetDefaults();
}

uint32_t Generation() { return g_gen.load(std::memory_order_acquire); }

std::vector<uint8_t> Encode() {
  std::lock_guard lock(g_mu);
  std::vector<uint8_t> out;
  const size_t n = kActionCount + g_unknown.size();
  out.reserve(1 + 2 * n);
  out.push_back(static_cast<uint8_t>(n > 255 ? 255 : n));
  size_t written = 0;
  for (uint8_t i = 1; i <= kActionCount && written < 255; ++i, ++written) {
    out.push_back(i);
    out.push_back(g_bind[i - 1].load(std::memory_order_acquire));
  }
  for (const auto& e : g_unknown) {
    if (written++ >= 255) break;
    out.push_back(e[0]);
    out.push_back(e[1]);
  }
  return out;
}

bool NeedsChunk() {
  std::lock_guard lock(g_mu);
  if (!g_unknown.empty()) return true;
  for (uint8_t i = 1; i <= kActionCount; ++i)
    if (g_bind[i - 1].load(std::memory_order_acquire) != kDefaults[i - 1]) return true;
  return false;
}

bool Decode(const uint8_t* p, size_t n) {
  std::lock_guard lock(g_mu);
  g_unknown.clear();
  std::array<uint8_t, kActionCount> next = kDefaults;
  bool ok = n >= 1;
  if (ok) {
    const size_t count = p[0];
    if (n < 1 + 2 * count) ok = false;
    const size_t whole = (n - 1) / 2 < count ? (n - 1) / 2 : count;
    for (size_t k = 0; k < whole; ++k) {
      const uint8_t action = p[1 + 2 * k], button = p[2 + 2 * k];
      if (action == 0) {
        ok = false;
      } else if (!Known(action)) {
        g_unknown.push_back({action, button});  // a newer build's: kept as it is
      } else if (!ValidButton(button)) {
        ok = false;
      } else {
        next[action - 1] = button;
      }
    }
  }
  bool changed = false;
  for (uint8_t i = 1; i <= kActionCount; ++i)
    changed |= g_bind[i - 1].exchange(next[i - 1], std::memory_order_acq_rel) != next[i - 1];
  if (changed) g_gen.fetch_add(1, std::memory_order_acq_rel);
  return ok;
}

}  // namespace hod::controls
