// openhod: where each class of gimmick keeps its state in the game (HoD Tools docs/research/OPENHOD_SCRIPT_STAGE_CHANGES.md
// section 1). Header-only, on guest memory alone: test_stageorder_game.cpp runs the game's own updates and handlers against it.
#pragma once

#include <cstdint>
#include <string_view>

#include "../levelrules/lr_mem.h"
#include "stageorder.h"

namespace hod::stageorder {

// The object at `a`, of class c (gimmick: its placement's name), which is there
inline See LookAt(uint8_t* b, Class c, std::string_view gimmick, uint32_t a) {
  using namespace ::hod::levelrules::mem;
  See s;
  switch (c) {
    case Class::kBossDoor: s.state = (L8(b, a + 262) ^ L8(b, a + 260)) != 0; break;
    case Class::kShutter: {   // (823A55B0, 823BC700: +228 1 rests; told another thing than its state: one move more, noted)
      const bool v = gimmick == "shutterV";
      s.turns = L8(b, a + (v ? 268 : 260)) != 0;
      s.idle = L32(b, a + 228) == 1 && !s.turns;
      s.state = L8(b, a + (v ? 248 : 244)) != 0;
      break;
    }
    case Class::kLift:
      s.state = L8(b, a + 264) != 0;
      s.point = static_cast<int32_t>(L32(b, a + 308));
      break;
    case Class::kLight:   // (82395968: +276 1 rests, 2 turns, 3 holds; +228 to +236 are its pictures)
      s.state = L8(b, a + 304) != 0;
      s.turns = L8(b, a + 304) != L8(b, a + 305);
      s.idle = L32(b, a + 276) == 1 && !s.turns;
      break;
    case Class::kCeiling: s.idle = L32(b, a + 228) == 2 && !L8(b, a + 324); break;
    case Class::kEraseWall: s.state = L8(b, a + 276) || L8(b, a + 277); break;
    case Class::kLever:   // (823A7E18: +228 2 rests, 3 is pulled; +234 turns to +252 at the pull's end)
      s.idle = L32(b, a + 228) == 2;
      s.state = L8(b, a + 234) != 0;
      s.turns = (L8(b, a + 252) != 0) != s.state;
      s.dead = s.idle && L8(b, a + 233) && !(L32(b, a + 12) & 1);   // (for one use, and used)
      break;
    case Class::kPlate:
    case Class::kSearch: s.state = L8(b, a + 253) != 0; break;
    case Class::kEnemySwitch: s.state = L8(b, a + 260) != 0; break;
    default: break;
  }
  return s;
}

// The handles a lever's 522 goes to (823A82D0: from +212 to +216)
template <class Fn>
void EachWorked(uint8_t* b, uint32_t lever, Fn&& fn) {
  using namespace ::hod::levelrules::mem;
  const uint32_t lo = L32(b, lever + 212), hi = L32(b, lever + 216);
  if (!Ptr(lo) || hi < lo) return;
  for (uint32_t p = lo; p != hi && hi - p >= 4; p += 4) fn(L32(b, p));
}

}  // namespace hod::stageorder
