// What the ports under test say when a run meets something the original has no answer for (port_fuzz.py NOTES puts these
// in the calls' place): the port's own work is done, and the run is counted as "ext" instead of compared.
#pragma once

#include "port_fuzz.h"

#include "../../bestiary.h"
#include "../../chars/current.h"
#include "../../enemyrec.h"
#include "../../items/items.h"
#include "../../items/items_shots.h"
#include "../../items/packrows.h"
#include "../../net/records_wide.h"
#include "../../ports/bestiary_ports.h"
#include "../../ports/chapter_unlocks.h"
#include "../../ports/chapters.h"
#include "../../ports/invite.h"
#include "../../ports/port_common.h"
#include "../../ports/stagelist.h"
#include "../../ports/textbank.h"

extern "C" REX_FUNC(sub_826564D8);  // the console's friends window
extern "C" REX_FUNC(sub_827548B8);  // its party window

namespace pf {
// An id the port built: an extension id only when the index is past the kind's stock range, looked up here by itself (a
// port that makes one for a stock item is compared, and differs).
inline u64 NoteBuild(const u32 table[17], u64 base_word, u64 index, u64 id) {
  for (u32 t = 3; t < 16; ++t)
    if (table[t] == u32(base_word) && u32(index) >= table[t + 1] - table[t] && hod::items::IsExt(u32(id))) g_ext = true;
  return id;
}
inline bool IsExt(u32 id) {
  const bool ext = hod::items::IsExt(id);
  g_ext |= ext;
  return ext;
}
inline u64 NoteExt(u64 id) {
  IsExt(static_cast<u32>(id));
  return id;
}
// (the wide character id's stores are host code: their byte goes into the memory's state number too)
template <class F>
inline void Kept(u8* b, u32 at, F store) {
  const u8 was = b[at];
  store();
  g_state += ByteHash(at, b[at]) - ByteHash(at, was);
}
inline void SetCurrentId(u8* b, u32 gd, u32 id) {
  Kept(b, gd + hod::chars::kCurId, [&] { hod::chars::SetCurrentId(b, gd, id); });
}
inline void SetCurrentPosition(u8* b, u32 gd, u32 pos) {
  Kept(b, gd + hod::chars::kCurPosition, [&] { hod::chars::SetCurrentPosition(b, gd, pos); });
}
inline void PutWideByte(u8* b, u32 at, u32 v, hod::chars::Narrow kind) {
  Kept(b, at, [&] { hod::chars::PutWideByte(b, at, v, kind); });
}
inline u32 Bounded(u32 id) { return IsExt(id) ? 0 : id; }
// (a shot module that teaches a spell but has no number of its own: a mod's; the game keeps -1 + 1861)
inline u32 TaughtSpell(u8* b, u32 entry, const u32 table[17]) {
  g_ext |= hod::port::L8(b, entry + 412) != 0 && hod::port::L32(b, entry + 416) == 0xFFFFFFFFu;
  return static_cast<u32>(NoteExt(hod::items::shots::TaughtSpell(b, entry, table)));
}
// (Hard left on by a direct start while the save has it locked: the port shows Normal, the game an empty list)
inline u32 OpenDifficulty(u8* b, u32 object, u32 game) {
  const u32 was = hod::port::L8(b, game + 4036), now = hod::stagelist::OpenDifficulty(b, object, game);
  g_ext |= was != now;
  return now;
}
// (the enemy records of packages: a record past a package's ten places gets an index of the fork's)
inline void BeginRecords(u32 base_count) {
  g_ext |= base_count > 56;
  hod::enemyrec::Begin(base_count > 56 ? 56 : base_count);
}
inline u32 AssignRecord(u32 package, u32 pos) {
  const u32 index = hod::enemyrec::Assign(package, pos);
  g_ext |= index != 56 + (package - 1) * 10 + pos;
  return index;
}
// (a player's record with something in the bits the game leaves 0: net/records_wide.h)
inline u32 Soul(u8* b, u32 rec) {
  g_ext |= hod::port::L32(b, rec + 32) > 1;
  return hod::net::wide::Soul(b, rec);
}
inline i32 Spot(u8* b, u32 rec, int i) {
  g_ext |= (hod::port::L32(b, rec + 24) & 0x7FFFFF) != 0 || hod::port::L32(b, rec + 28) != 0;
  return hod::net::wide::Spot(b, rec, i);
}
inline u32 PackCount(u8* base, u32 manager) {  // (a package's table in the manager's vector: its rows count too)
  const u32 m = REX_LOAD_U32(manager);
  const u32 file = m ? REX_LOAD_U32(m + 4) : 0;
  if (m && REX_LOAD_U32(m + 16) != REX_LOAD_U32(m + 20)) g_ext = true;
  if (file && !REX_LOAD_U32(file + 16)) g_ext = true;  // (a table that did not load: the game reads address 8)
  return g_ext ? 0 : hod::items::packrows::Count(base, manager);
}
// (the chapters section: 33 and up, past the game's arrays)
inline u32 ChapterBound(u32 v) {
  g_ext |= v >= 32 && v < hod::chapters::kMax;
  return hod::chapters::kMax;
}
inline void NoteChapter(hod::chapters::Field f, u32 off) { g_ext |= hod::chapters::Locate(f, off, nullptr, nullptr); }
inline u32 ChLoad32(u8* b, u32 m, hod::chapters::Field f, u32 o) { return NoteChapter(f, o), hod::chapters::Load32(b, m, f, o); }
inline u8 ChLoad8(u8* b, u32 m, hod::chapters::Field f, u32 o) { return NoteChapter(f, o), hod::chapters::Load8(b, m, f, o); }
inline void ChStore32(u8* b, u32 m, hod::chapters::Field f, u32 o, u32 v) { NoteChapter(f, o), hod::chapters::Store32(b, m, f, o, v); }
inline void ChStore8(u8* b, u32 m, hod::chapters::Field f, u32 o, u8 v) { NoteChapter(f, o), hod::chapters::Store8(b, m, f, o, v); }
// (without a music.json: test_chapters.cpp has the choices)
inline u32 StageKey(u8* b, u32 m, u32 o) { return ChLoad32(b, m, hod::chapters::Field::Bgm, o); }
inline u8 Pair(u8* b, u32 table, u32 index, u32 which) {
  g_ext |= index >= 32;
  return hod::chapters::online::Pair(b, table, index, which);
}
// (a kill count past the game's 999999, which no save has: the port ends at the cap, the game's sum may wrap first)
inline void CountKill(u8* b, u32 kills, u32 index, bool hard) {
  g_ext |= index >= 256 || hod::port::L32(b, kills + 4 * index) > 999999;
  hod::bestiary::CountKill(b, kills, index, hard);
}
inline u32 KillsOf(u8* b, u32 kills, u32 index) {
  g_ext |= index >= 256 || hod::port::L32(b, kills + 4 * index) > 999999;
  return hod::bestiary::KillsOf(b, kills, index);
}
// (a list entry whose whole index isn't its byte's: a record past 255, which the game's byte can't name)
inline u32 EntryIndex(u8* b, u32 entry) {
  const u32 index = hod::bestiary_ports::EntryIndex(b, entry);
  g_ext |= index != hod::port::L8(b, entry + 4);
  return index;
}
inline void Opened(PPCContext&, u8*, u32) {}  // (the mods' drops on the page: nothing without a mod)
inline u64 WordOfPackage(u32 package) {  // (a package past 63: the upper bits of its text ids)
  g_ext |= package > 63;
  return hod::textbank::WordOfPackage(package);
}
// (the lobby pages' invite list, ports/invite.h: no window of the fork's is up, the list stands on its first row, and a
// press asks for the console's window the original asks for; the fork's own work there is test_invite_game.cpp's)
inline u32 InviteStateForBar(u8* b, u32 page, const hod::invite::Lobby& l) {
  const u32 state = hod::port::L32(b, page + l.state);
  g_ext |= state == 1 && hod::port::L32(b, page + l.window) != 0;
  return state;
}
inline bool InviteWindow(PPCContext&, u8* b, u32 page, const hod::invite::Lobby& l) {
  g_ext |= hod::port::L32(b, page + l.window) != 0;
  return false;
}
inline void InviteOnlyRow(u8* b, u32 page, const hod::invite::Lobby& l) {
  g_ext |= hod::port::L32(b, page + l.state - 4) != 0;
}
inline void InvitePress(PPCContext& ctx, u8* b, u32, const hod::invite::Lobby&) {
  const bool party = ctx.lr == 0x8240BBF0 || ctx.lr == 0x8240A5A8;
  (party ? sub_827548B8 : sub_826564D8)(ctx, b);
}
}  // namespace pf
