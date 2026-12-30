// OpenHoD: a guest's lobby on a level this PC hasn't got (room_level.h). sub_82406C80 (r3 the page, r4 the room's stage list
// row: the chapter's number, name and difficulty) is the game's own code (room_level.inc, written by gen_copyport.py) with
// two edits: the number and the name can be the host's.
//
// HOD_PORT_TEST builds the file for src/hod/tests/test_room_level.cpp: a plain C function instead of the hook.
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
extern "C" REX_FUNC(__savegprlr_28);
extern "C" REX_FUNC(__restgprlr_28);
extern "C" REX_FUNC(sub_82223348);
extern "C" REX_FUNC(sub_82592710);
extern "C" REX_FUNC(sub_823DC188);
extern "C" REX_FUNC(sub_823DC200);
#else
#include "../../../generated/default/harmonyrecomp_pch.h"
#include "harmonyrecomp_funcs.h"
#endif

#include "room_level.h"

#include <cstring>

#include "looks_label.h"
#include "port_common.h"

namespace hod::roomlevel {
namespace {

constexpr uint32_t kBuffer = 256;  // the function's own text buffer on the stack

// The game's font has every letter of it. (Game thread; the same name is asked for each frame.)
bool Drawable(PPCContext& ctx, uint8_t* base, const std::string& s) {
  static std::string last;
  static bool good = false;
  if (s == last) return good;
  last = s, good = true;
  for (size_t i = 0; i < s.size() && good;) {
    const uint8_t c = uint8_t(s[i]);
    const size_t n = c < 0x80 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4;
    uint32_t code = n == 1 ? c : c & (0x7Fu >> n);
    for (size_t k = 1; k < n && i + k < s.size(); ++k) code = code << 6 | (uint8_t(s[i + k]) & 0x3F);
    good = code == ' ' || chars::looks::picker::GlyphWidth(ctx, base, code) >= 0;
    i += n;
  }
  return good;
}

}  // namespace

// The port's edits. `number`, `name`: what this PC's row gives; `buffer`: the function's text buffer, free at that point.
uint32_t Number(uint32_t number) {
  const Level l = Get();
  return l.number ? l.number : number;
}

uint32_t Name(PPCContext& ctx, uint8_t* base, uint32_t name, uint32_t buffer) {
  const Level l = Get();
  if (!l.number) return name;
  const bool show = l.name.size() < kBuffer && Drawable(ctx, base, l.name);
  const size_t n = show ? l.name.size() : 0;
  std::memcpy(base + buffer, l.name.data(), n);
  base[buffer + n] = 0;
  return buffer;
}

}  // namespace hod::roomlevel

PORT_FUNC(sub_82406C80) {
#include "room_level.inc"
}
