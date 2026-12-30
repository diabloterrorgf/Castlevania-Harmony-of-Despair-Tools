// harmonyrecomp - controller button remapping logic (pad_remap.h).

#include "pad_remap.h"

#include <cctype>

namespace harmony::remap {
namespace {

constexpr std::array<ButtonInfo, kCount> kButtons = {{
    {"A", "a", "A"},
    {"B", "b", "B"},
    {"X", "x", "X"},
    {"Y", "y", "Y"},
    {"LB", "lb", "LB (left bumper)"},
    {"RB", "rb", "RB (right bumper)"},
    {"LT", "lt", "LT (left trigger)"},
    {"RT", "rt", "RT (right trigger)"},
    {"Back", "back", "Back"},
    {"Start", "start", "Start"},
    {"LS", "ls", "Left stick press"},
    {"RS", "rs", "Right stick press"},
    {"Up", "up", "D-pad up"},
    {"Down", "down", "D-pad down"},
    {"Left", "left", "D-pad left"},
    {"Right", "right", "D-pad right"},
}};
constexpr size_t kLT = 6;
constexpr size_t kRT = 7;
// XInput button bit of each entry (0 for the analog triggers).
constexpr std::array<uint16_t, kCount> kBits = {
    0x1000, 0x2000, 0x4000, 0x8000, 0x0100, 0x0200, 0, 0,
    0x0020, 0x0010, 0x0040, 0x0080, 0x0001, 0x0002, 0x0004, 0x0008,
};
// Every bit the table covers; the rest (guide 0x0400, 0x0800) passes through.
constexpr uint16_t kMapped = 0xF3FF;

std::string_view Trim(std::string_view text) {
  while (!text.empty() && std::isspace(static_cast<unsigned char>(text.front()))) text.remove_prefix(1);
  while (!text.empty() && std::isspace(static_cast<unsigned char>(text.back()))) text.remove_suffix(1);
  return text;
}

bool SameText(std::string_view a, std::string_view b) {
  if (a.size() != b.size()) return false;
  for (size_t i = 0; i < a.size(); ++i) {
    if (std::tolower(static_cast<unsigned char>(a[i])) != std::tolower(static_cast<unsigned char>(b[i]))) {
      return false;
    }
  }
  return true;
}

}  // namespace

const std::array<ButtonInfo, kCount>& Buttons() { return kButtons; }

uint8_t IndexOf(std::string_view name) {
  name = Trim(name);
  if (name.empty() || SameText(name, "None")) return kNone;
  for (size_t i = 0; i < kCount; ++i) {
    if (SameText(name, kButtons[i].name)) return static_cast<uint8_t>(i);
  }
  return kUnknown;
}

Table IdentityTable() {
  Table table{};
  for (size_t i = 0; i < kCount; ++i) table[i] = static_cast<uint8_t>(i);
  return table;
}

bool IsIdentity(const Table& table) { return table == IdentityTable(); }

void Apply(const Table& table, PadButtons& pad) {
  const uint16_t in_buttons = pad.buttons;
  const uint8_t in_lt = pad.left_trigger;
  const uint8_t in_rt = pad.right_trigger;
  auto analog = [&](uint8_t src) -> uint8_t { return src == kLT ? in_lt : in_rt; };
  auto pressed = [&](uint8_t src) -> bool {
    if (src == kLT || src == kRT) return analog(src) > kTriggerThreshold;
    return (in_buttons & kBits[src]) != 0;
  };
  uint16_t buttons = 0;
  uint8_t lt = 0;
  uint8_t rt = 0;
  for (size_t game = 0; game < kCount; ++game) {
    const uint8_t src = table[game];
    if (src >= kCount) continue;  // kNone (kUnknown never reaches a table: the caller keeps the own button)
    if (game == kLT || game == kRT) {
      const uint8_t value = (src == kLT || src == kRT) ? analog(src) : (pressed(src) ? 0xFF : 0);
      (game == kLT ? lt : rt) = value;
    } else if (pressed(src)) {
      buttons |= kBits[game];
    }
  }
  buttons |= static_cast<uint16_t>(in_buttons & ~kMapped);
  pad.buttons = buttons;
  pad.left_trigger = lt;
  pad.right_trigger = rt;
}

PadOption ParsePadOption(std::string_view text) {
  PadOption option;
  text = Trim(text);
  if (text.empty()) return option;
  if (text.size() == 2 && (text[1] == 'f' || text[1] == 'F')) {
    option.focus = true;
    text.remove_suffix(1);
  }
  if (text.size() != 1 || text[0] < '1' || text[0] > '4') return PadOption{};
  option.pad = static_cast<uint32_t>(text[0] - '0');
  option.valid = true;
  return option;
}

}  // namespace harmony::remap
