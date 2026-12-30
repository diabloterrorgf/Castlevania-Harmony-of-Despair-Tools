// bh_repeat.h: whether an attack will be refused because its repeat time on this target isn't over: the game's own test
// 8224E4E8 (r3 the hit's pair, r4 lists, r5 handles; r3 out 0 = refused) without what it writes. The hit look asks it before
// it takes any mod's lock (bh_hitlocks.h). M reads the game: u32(a), u8(a), ok(a, n) readable, entity(handle), and
// online() 1 / 0, -1 not known. OpenHoD's test_solids compares it with the game's code.
//   lists: 7 pointers to vectors (+4 begin, +8 end) of 12-byte entries (+0 the key, +4 a byte: still waiting). The first is this
//   machine's player's, and everyone's offline; the next five the other players' online, by their place in handles (5); the last
//   the attacks' that belong to no player
#pragma once
#include <cstdint>

namespace bh {

// true: refused. Unsure (memory that can't be read): false, it may hit
template <class M>
static bool repeat_refuses(const M& m, uint32_t rec, uint32_t lists, uint32_t handles) {
  if (!m.ok(rec, 0x2C) || !m.ok(lists, 28) || !m.ok(handles, 20)) return false;
  uint32_t who = m.u32(rec + 0x10);   // (the attacker: a player, or the owner its object names)
  const uint32_t o = m.entity(who);
  if (!o || !m.ok(o, 0xA8)) who = 0;
  else if (const uint32_t kind = m.u32(o + 8); !(kind & 2)) who = kind & 0x28 ? m.u32(o + 0xA4) : 0;
  int at = 6;
  if (who) {
    at = 0;
    const uint32_t p = m.entity(who);
    const bool here = p && m.ok(p + 0x930, 4) && m.u32(p + 0x930) == 1;
    const int net = here ? 0 : m.online();
    if (net < 0) return false;
    if (net) {
      int i = 0;
      while (i < 5 && m.u32(handles + i * 4) != who) i++;
      if (i == 5) {   // (no place yet: the game gives it the first free one; none free: refused)
        for (i = 0; i < 5 && m.u32(handles + i * 4); i++) {}
        if (i == 5) return true;
      }
      at = i + 1;
    }
  }
  const uint32_t list = m.u32(lists + at * 4);
  if (!list || !m.ok(list, 12)) return false;
  const uint32_t bits = m.u32(rec + 4), first = m.u32(list + 4), end = m.u32(list + 8);
  const uint32_t key = (m.u32(rec + 0x28) & 0xFFFF) |
                       (bits & 1 ? 0x80000000u : bits & 2 ? 0x40000000u : bits & 4 ? 0x20000000u : 0);
  if (!first || end <= first || !m.ok(first, end - first)) return false;
  for (uint32_t e = first; end - e >= 12; e += 12)
    if (m.u32(e) == key) return m.u8(e + 4) != 0;
  return false;
}

}  // namespace bh
