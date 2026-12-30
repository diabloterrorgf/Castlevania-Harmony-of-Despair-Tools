// OpenHoD online: idsync's characters on this PC (idsync.h; HoD Tools docs/research/OPENHOD_UUID_CONTENT.md §4c.2
// "Online", row T-recomp-fork-chars-unlimited-table): the roster (hod/chars/chars.h) as a Local and as our table, and
// the character of a received type 5 message in guest memory.
//
// A mod character's number is its run id: a u32 from 0x120 up that is this PC's own. Our table lists every installed
// one; a received UUID is a Lookup, never a load. A received message keeps the character as the game's u8 at +2 (0x20
// for every mod character) with the run id kept wide for that address (hod/chars/current.h PutWideByte), which the
// ported receivers read (hod/chars/wide_sites.py, the -online sites).
//
// Header only, no SDK headers: unit-tested natively (src/hod/tests/test_chars_unlimited.cpp).
#pragma once

#include <cstdint>
#include <cstring>
#include <vector>

#include "../../hod/chars/chars.h"
#include "../../hod/chars/current.h"
#include "../../hod/ids/officialdlc.h"
#include "../../hod/ids/registry.h"
#include "../../hod/net/char_tail.h"
#include "idsync.h"

namespace online::game::idsync {

inline Uuid ToUuid(const hod::ids::Uuid& id) {
  Uuid u;
  std::memcpy(u.data(), id.b, 16);
  return u;
}
inline hod::ids::Uuid FromUuid(const Uuid& u) {
  hod::ids::Uuid id;
  std::memcpy(id.b, u.data(), 16);
  return id;
}

// Character `id` of a DLC that this PC hasn't got: the game's table, once it is built, has no record of it.
inline bool LacksCharacter(uint8_t* base, uint32_t id) {
  return base && hod::ids::CharacterDlcOf(id) && hod::chars::TableCount(base) && hod::chars::current_detail::RecordOf(base, id) < 0;
}

// `roster` must outlive the result. `base`: guest memory (null: none yet).
inline Local CharacterLocal(const hod::chars::Roster& roster, uint8_t* base) {
  Local l;
  // (a DLC character is official on every PC, but only here when its DLC is: hod/ids/officialdlc.h kCharacterDlc)
  l.number_of = [&roster, base](const Uuid& u, uint32_t* out) { return roster.Lookup(FromUuid(u), out) && !LacksCharacter(base, *out); };
  l.not_everywhere = [](uint32_t n) { return hod::ids::CharacterDlcOf(n) != nullptr; };
  l.uuid_of = [&roster](uint32_t n, Uuid* out) {
    hod::ids::Uuid id;
    if (!roster.UuidOfRun(n, &id)) return false;
    *out = ToUuid(id);
    return true;
  };
  l.official_uuid_of = [](uint32_t n, Uuid* out) {
    if (!hod::chars::IsOfficialId(n)) return false;
    *out = ToUuid(hod::ids::OfficialUuid(hod::ids::Kind::Character, n));
    return true;
  };
  // (a Mod Loader seat's 12-15 that no package declares, on both PCs: the number is all there is, as in stock)
  l.holds = [base](uint32_t n) {
    return base && n >= hod::chars::kSeatFirst && n <= hod::chars::kSeatLast && hod::chars::PositionOf(base, n) >= 0;
  };
  return l;
}

inline constexpr uint32_t kBuiltMark = 1;
// Member `vaddr`'s whole character table is here, and its game's own was built when it was sent.
inline bool SaysWhatIsThere(const Tables& tables, uint32_t vaddr) {
  const Uuid mark = ToUuid(hod::ids::OfficialUuid(hod::ids::Kind::Character, kBuiltMark));
  return tables.Complete(vaddr, Content::kCharacter) && tables.Find(vaddr, Content::kCharacter, mark).number == kBuiltMark;
}

// Our table: every installed non-official character, by run id, and the DLC characters that are here (their numbers are the same
// everywhere: it says that we have them). Soma, whom every PC has, says that the game's table is built: a list without him was sent
// while its game was starting, and says nothing of what is there (SaysWhatIsThere).
inline std::vector<Entry> CharacterTable(const hod::chars::Roster& roster, uint8_t* base) {
  std::vector<Entry> t;
  if (base && hod::chars::TableCount(base)) {
    t.push_back({kBuiltMark, ToUuid(hod::ids::OfficialUuid(hod::ids::Kind::Character, kBuiltMark))});
    for (const auto& d : hod::ids::kCharacterDlc)
      if (!LacksCharacter(base, d.character))
        t.push_back({d.character, ToUuid(hod::ids::OfficialUuid(hod::ids::Kind::Character, d.character))});
  }
  for (const auto& [run, u] : roster.All()) t.push_back({run, ToUuid(u)});
  return t;
}

// A message arrived at `guest`: a wide id kept for its +2 byte is an earlier message's (the buffers are used again, and
// every mod character's byte is the same 0x20).
inline void ForgetReceived(uint32_t type, uint32_t len, uint32_t guest) {
  if (type == 5 && guest && len > hod::net::chartail::kIdOffset)
    hod::chars::ForgetWideByte(guest + hod::net::chartail::kIdOffset);
}

// A type 5 sub-op 0/1/4 whose tail holds our own number now: the +2 byte is that number's, narrowed, and the number is
// kept wide for it. `data` is the guest's own buffer at `guest`; otherwise only the byte is written (no character).
inline void KeepReceived(uint8_t* base, uint32_t type, uint8_t* data, uint32_t len, uint32_t guest) {
  namespace ct = hod::net::chartail;
  const int at = ct::Offset(type, data, len);
  if (at < 0) return;
  const uint32_t id = ct::Read(data + at);
  if (base && guest && base + guest == data)
    hod::chars::PutWideByte(base, guest + ct::kIdOffset, id, hod::chars::Narrow::kId);
  else
    data[ct::kIdOffset] = hod::chars::NarrowId(id);
}

// No id sync here (not armed, or ending): a sender's number can't be mapped. True = the message names a character whose
// number isn't the same on every PC (nor a seat's, as `local.holds`): it must not reach the game. With a tail the game
// still reads the byte at +2, so a message whose byte is not its tail's number narrowed is refused too.
inline bool Unmappable(uint32_t type, const uint8_t* data, uint32_t len, const Local& local) {
  namespace ct = hod::net::chartail;
  if (const int at = ct::Offset(type, data, len);
      at >= 0 && data[ct::kIdOffset] != hod::chars::NarrowId(ct::Read(data + at)))
    return true;
  for (const Field& f : Fields(type, data, len)) {
    if (f.content != Content::kCharacter) continue;
    const uint32_t n = ReadField(data, f);
    Uuid u;
    if (n && !local.official_uuid_of(n, &u) && !local.holds(n)) return true;
  }
  return false;
}

}  // namespace online::game::idsync
