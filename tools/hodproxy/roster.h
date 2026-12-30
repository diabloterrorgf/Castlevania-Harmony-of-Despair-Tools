// roster.h: the character roster (docs/research/CHARACTER_ROSTER_DESIGN.md §2 R-b, §2a, §3, §7). Hub builds with the
// behaviour engine; hub feature "roster", named by the Mod Loader's Start when a character is benched (more host
// characters than the four seats 12-15) and the placed proxy carries the mark "hodroster 1".
//
// Input: HOD_FEATURE_DATA\roster.txt (roster_core.h has its format). Every alias replacement must lie in roster.txt's
// own folder (also after links are followed) and pass redirects.h's alias check (a path the runtime listed at boot, the
// same size): a character with a refused alias can't take a seat this start (one log line); a bad line turns the
// roster off.
//
// What it does (all on the game thread, except the save write's characters.json on the save job's worker):
//   - after each build of the character table (8245BFA8: the title, at every visit), the benched characters' records
//     (ids 17-31: their def-clones' parking ids, sorted after Axe Armor) are copied into host buffers and cut off the
//     table's vector (its end pointer: nothing else counts them; the select list's count GameData+0x3C follows), the
//     id mask's bits 17-31 cleared, and each seat's record brought back to the character holding it (below);
//   - on Character Select (82411980), the swap button on a seat's row cycles that seat through the characters of its
//     template that no other seat holds: the seat's record bytes +0x104..end are EXCHANGED with the incoming one's
//     (never copied: the model object and the start-items container each stay owned once; +0x00 the seat id and +0x04
//     the seat's module path stay), the seat's 290 save bytes in the live save model go to the outgoing character's
//     bench rows and the incoming one's come in (zeros: the game gives default equipment), the seat's alias paths
//     serve the incoming character's files (redirects::set_alias), the behaviour engine rebinds the seat to the
//     incoming character's mod (bh::char_swap), and the row's art is loaded again;
//   - at a game save request (8259E7B8 op 2) the state is snapshotted; after that write succeeds (8259CC08) it is the
//     committed state, and <content root>\hodmods\_profiles\<XUID>\characters.json is written (temp + replace) with
//     the sha256 of the savedata.dat just written; a write that made a new save (no save known before) clears every
//     bench row first (a new save has no progress for anyone);
//   - after a good save load (8259CF98) the live state goes back to the committed one (the loaded save holds the
//     committed holders' rows) and the records, aliases and engine follow.
//   - online (design §2b; roster_core.h's "online" section has the rules): a swap here is told to the room as the
//     game's message type 63 (82441518, to every member; again every 2 s while there is anything to say, so a late
//     joiner learns the holders). Every received one (82613B68, any thread) updates the seats' versions; a seat whose
//     version names a character this PC has is brought to it on this PC's Character Select run or at the stage task's
//     enter (hodproxy.cpp h_stage_enter: before the stage loads), never during a stage, never on the seat this PC's
//     player is on (GameData+0xFC1; that seat's authority answers the room instead), and RB on a seat another PC's
//     player is on does nothing. A seat whose room character this PC doesn't have (or can't seat) keeps its record,
//     and a room member on it is shown as Axe Armor through the game's own path for an unowned DLC character
//     (8245C6E8 answers -1 at the four exe sites that then take id 16: id_lookup). The sends and the online check (a session with 2+ members: kNetSession) run on
//     the menu book's update (824172F8: every frame, from the main loop 82222C08) and Character Select's run.
// Log lines start "roster:".
#pragma once

#include <array>
#include "hubcore.h"
#include "roster_core.h"

namespace roster {

static const char kMark[] = "hodroster 1";   // (the Mod Loader looks for these bytes: ROSTER_MARK)

constexpr uint32_t kTablePtr = 0x8291D968;   // (the character table object; +4 begin, +8 end, +0x10 the id mask)
constexpr uint32_t kRec = 0x328;             // (808 bytes a record)
constexpr uint32_t kSwapFrom = 0x104;        // (from the menu art paths to the end)
constexpr uint32_t kWords = (kRec - kSwapFrom) / 4;
constexpr uint32_t kModel = 0x829345A0;      // (the save model, GameData + 4120: SAVE_NUMBER_KEYED_FIELDS §1)
constexpr uint32_t kFnLoadArt = 0x825B5568;  // (the select fill's row art load: r3 a path, returns a handle)
constexpr uint32_t kFnGameData = 0x82223348; // (returns GameData; +4 the active user, +0x3C the listed count)
constexpr uint32_t kFnPressed = 0x82445228;  // (button, user): pressed this frame
constexpr uint32_t kSaveMgr = 0x82931EB8;    // (+0x20 the last job's result, +0xE8 the known save's data: 0 none)
constexpr uint32_t kSwapButton = 8;          // (a logical button the select screen doesn't read: RB on the 360 pad,
                                             // game-tested 2026-12-05)
constexpr uint32_t kCursorAt = 0x138;        // (the select screen's cursor: the fill 82411668 sets it from the user's
                                             // character, clamped to the count at +0x13C = GameData+0x3C; game-tested)
constexpr uint32_t kGdCharId = 0xFC1;        // (GameData+4033: the local player's character id, CHARACTER_SLOTS §1)
// In a room: (1) the game's own send 82441518 sends only when [82613970()] + 4 (the session's interface) is non-zero;
// 82613970 returns the static object 0x82931CE4 (made on its first call: zero before). Once a lobby was made it stays
// set for the whole game (its only writers 8240F958 / 8240FF44 / 824417E0 set it again at once), so (2) the session's
// member count: [0x829034E0 + 0x20] (the member object; 0: none) through its vtable +0x34, more than 1: a room with
// another player. Leaving the room, or being alone in it, is off line: the versions start over (a room's own history).
// (Not 8243F6D0, the enemies' online test, which is (2) behind [0x8291D95C]: GT-2a 2026-12-05 read it as off line in
// the lobby and on Character Select, on from the stage start to its end, so nothing was sent before a stage.)
constexpr uint32_t kNetSession = 0x82931CE4 + 4, kNetMembers = 0x829034E0 + 0x20, kNetCountSlot = 0x34;
constexpr uint32_t kFnNetSend = 0x82441518;  // (type, data, len, dest -1 = every other member; nothing without a session)
constexpr uint64_t kOnlineAskMs = 500;

struct Saved {   // the part of the state a save holds: who sits where, the engine's numbers, the bench rows
  int holder[kSeats];
  std::vector<int> eng;
  std::vector<std::array<uint8_t, kRowBytes>> rows;
};
struct Live {
  SRWLOCK lk;
  State st;
  Saved committed, requested;
  bool have_requested;
  std::vector<std::vector<uint32_t>> copy;   // per character: its record's words +0x104..end while on no seat (empty: none)
  int rec_in_seat[kSeats];                   // whose bytes each seat's record holds (-1: no table, or no seat line)
  bool table_ok;
  volatile LONG logged_no_next, logged_no_cursor;
  Net net;                                   // the online part (roster_core.h)
  uint32_t gd;                               // GameData (asked with the online state; 0: not yet)
  uint64_t asked_at;                         // (when the online state was last asked)
  int logged_stands, logged_not_ready;       // (RB on a seat another PC's player is on; a swap that can't run: a few)
  volatile LONG logged_bad;                  // (messages dropped: a few)
  volatile LONG64 logged_fallback[kSeats];   // (the seat version last logged by id_lookup: once per version)
  // bounded waits (srwwait.h): what a timed-out site leaves for the next tick that gets lk
  volatile LONG owe_dirty;                   // (a failed send whose dirty mark couldn't be set: set it then)
  SRWLOCK pend_lk;                           // (a leaf: the pending copies only; taken after lk, or alone)
  int npend;                                 // (received messages kept while lk was held too long: applied then)
  uint32_t pend_from[4], pend_len[4];
  uint8_t pend[4][kNetMax];
};
static Live* g;                // (heap; null: off)
// g->lk is held across game calls (82223348, 825B5568). The per-frame and network sites wait for it at most kRosterMs
// (srwwait.h) and skip that tick (or answer as the game would) on a timeout; the table build and the save sites still
// wait unbounded: a missed pull or save write loses data, and they run with no game section held (FINDINGS.md §3).
static srwwait::Wait g_wait = {"roster", srwwait::kRosterMs, 0};
static volatile LONG g_reload; // (a save was loaded: reload_now on the game thread)
static void reload_now(uint8_t* b);
static bool g_loaded;
static SRWLOCK g_boot_lock = SRWLOCK_INIT;

static Saved save_of(const State& s) {
  Saved v;
  for (int i = 0; i < kSeats; i++) v.holder[i] = s.holder[i];
  for (const Char& c : s.ch) {
    v.eng.push_back(c.eng);
    std::array<uint8_t, kRowBytes> r;
    memcpy(r.data(), c.rows, kRowBytes);
    v.rows.push_back(r);
  }
  return v;
}

// ----------------------------------------------------------------------------------------------------------- boot
// whether p lies in folder (both resolved: links followed)
static bool inside(const std::wstring& folder_final, const std::wstring& p) {
#ifdef HOD_FEATURE_REDIRECTS
  std::wstring f;
  if (!redirects::final_of(p, f)) return false;
  std::wstring pre = folder_final.back() == L'\\' ? folder_final : folder_final + L"\\";
  return f.size() > pre.size() && !f.compare(0, pre.size(), pre);
#else
  (void)folder_final, (void)p;
  return false;
#endif
}

static bool load() {
  auto off = [](const char* why) {
    logf("roster: off (%s)", why);
    return false;
  };
#ifndef HOD_FEATURE_REDIRECTS
  return off("this build has no file redirects");
#else
  if (!hub::g_data) return off("HOD_FEATURE_DATA not given");
  std::wstring folder(hub::g_data), path = folder + L"\\roster.txt";
  HANDLE f = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  if (f == INVALID_HANDLE_VALUE) return off("no roster.txt");
  std::string data;
  char buf[65536];
  DWORD got = 0;
  while (ReadFile(f, buf, sizeof buf, &got, nullptr) && got && data.size() <= (4u << 20)) data.append(buf, got);
  CloseHandle(f);
  State s;
  char why[300];
  if (!parse(data.data(), data.size(), s, why, sizeof why)) return off(why);
  std::wstring ff;
  std::wstring nf;
  if (!redirects::norm(folder.c_str(), nf) || !redirects::final_of(nf, ff)) return off("roster.txt's folder can't be resolved");
  int seated = 0, benched = 0;
  for (const Char& c : s.ch) (c.home < kFirstBench ? seated : benched)++;
  // every alias: in the folder, and the runtime's check (listed at boot, the same size); a refused line is dropped and
  // blocks (roster_core.h drop_refused)
  drop_refused(
      s,
      [&](const Alias& a) -> const char* {
        const char* w = nullptr;
        std::wstring game = alias_game_path(s, a);
        if (!inside(ff, a.real)) return "its replacement is not in roster.txt's folder";
        if (!redirects::set_alias(game.c_str(), a.real.c_str(), &w, true)) return w ? w : "refused";
        return nullptr;
      },
      [](const char* t) { logf("%s", t); });
  Live* l = new Live();
  InitializeSRWLock(&l->lk);
  InitializeSRWLock(&l->pend_lk);
  l->st = std::move(s);
  l->committed = save_of(l->st);
  l->have_requested = false;
  l->copy.assign(l->st.ch.size(), {});
  for (int i = 0; i < kSeats; i++) l->rec_in_seat[i] = -1;
  l->table_ok = false;
  LARGE_INTEGER q;
  QueryPerformanceCounter(&q);   // (this PC's nonce: the race's tie-break, random enough per game start)
  uint64_t r = (uint64_t)q.QuadPart * 0x9E3779B97F4A7C15ull ^ (uint64_t)GetCurrentProcessId() * 0xC2B2AE3D27D4EB4Full;
  l->net.nonce = (uint32_t)(r ^ (r >> 32)) | 1u;
  g = l;
  logf("roster: on (%s: %d seated, %d benched, %d aliases)", kMark, seated, benched, (int)l->st.alias.size());
  return true;
#endif
}
// Spec::when (asked once at boot)
static bool ready() {
  AcquireSRWLockExclusive(&g_boot_lock);
  if (!g_loaded) g_loaded = true, load();
  bool ok = g != nullptr;
  ReleaseSRWLockExclusive(&g_boot_lock);
  return ok;
}

// ----------------------------------------------------------------------------------------------- game memory parts
static void rec_read(uint8_t* b, uint32_t rec, std::vector<uint32_t>& out) {
  out.resize(kWords);
  for (uint32_t i = 0; i < kWords; i++) out[i] = hubcore::rd(b, rec + kSwapFrom + 4 * i);
}
static void rec_exchange(uint8_t* b, uint32_t rec, std::vector<uint32_t>& host) {
  for (uint32_t i = 0; i < kWords; i++) {
    uint32_t v = hubcore::rd(b, rec + kSwapFrom + 4 * i);
    hubcore::wr(b, rec + kSwapFrom + 4 * i, host[i]);
    host[i] = v;
  }
}
static uint32_t record_of(uint8_t* b, uint32_t id, uint32_t* pos = nullptr) {
  uint32_t t = hubcore::rd(b, kTablePtr);
  if (!t) return 0;
  uint32_t begin = hubcore::rd(b, t + 4), end = hubcore::rd(b, t + 8);
  for (uint32_t i = 0, r = begin; r + kRec <= end && i < 64; i++, r += kRec)
    if (hubcore::rd(b, r) == id) {
      if (pos) *pos = i;
      return r;
    }
  return 0;
}
static void rows_read(uint8_t* b, int seat, uint8_t* out) {
  uint32_t k = 0;
  for (const auto& f : kRows)
    for (uint32_t j = 0; j < f[1]; j++) out[k++] = hubcore::rd8(b, kModel + f[0] + f[1] * (uint32_t)(seat - 1) + j);
}
static void rows_write(uint8_t* b, int seat, const uint8_t* in) {
  uint32_t k = 0;
  for (const auto& f : kRows)
    for (uint32_t j = 0; j < f[1]; j++) hubcore::wr8(b, kModel + f[0] + f[1] * (uint32_t)(seat - 1) + j, in[k++]);
}
// the seat's alias paths serve character k's files (a path k has no line for: what it served at boot)
static void aliases_for(int seat, int k) {
#ifdef HOD_FEATURE_REDIRECTS
  const State& s = g->st;
  for (size_t i = 0; i < s.alias.size(); i++) {
    const Alias& a = s.alias[i];
    if (a.seat != seat) continue;
    bool done = false;   // (each game path once: the first line naming it)
    for (size_t j = 0; j < i && !done; j++) done = s.alias[j].seat == seat && !_stricmp(s.alias[j].game.c_str(), a.game.c_str());
    if (done) continue;
    const wchar_t* real = nullptr;
    for (const Alias& o : s.alias)
      if (o.seat == seat && o.ch == k && !_stricmp(o.game.c_str(), a.game.c_str())) real = o.real.c_str();
    const char* why = "";
    std::wstring game = alias_game_path(s, a);
    if (!redirects::set_alias(game.c_str(), real, &why)) logf("roster: seat %d: alias %s not switched (%s)", seat, a.game.c_str(), why);
  }
#else
  (void)seat, (void)k;
#endif
}
// the behaviour engine's numbers follow: k's number becomes the seat (the seat's old character takes k's old number)
static bool engine_to(int seat, int k, char* why, size_t whyn) {
  State& s = g->st;
  int from = s.ch[k].eng;
  if (from == seat) return true;
  if (!bh::char_swap(seat, from, why, whyn)) return false;
  for (Char& c : s.ch)
    if (c.eng == seat) c.eng = from;
  s.ch[k].eng = seat;
  return true;
}
// each seat's record and aliases brought to its holder (after a table build, or a save load); under g->lk. In passes:
// a character whose bytes sit in another seat's record is free only once that seat took its own holder's.
static void apply(uint8_t* b) {
  State& s = g->st;
  for (int pass = 0; pass < kSeats && g->table_ok; pass++) {
    bool moved = false;
    for (int si = 0; si < kSeats; si++) {
      int want = s.holder[si], have = g->rec_in_seat[si];
      if (want < 0 || have < 0 || have == want || g->copy[want].size() != kWords) continue;
      uint32_t rec = record_of(b, (uint32_t)(kFirstSeat + si));
      if (!rec) continue;
      rec_exchange(b, rec, g->copy[want]);
      g->copy[have].swap(g->copy[want]);   // (the host buffer now holds have's bytes)
      g->copy[want].clear();
      g->rec_in_seat[si] = want;
      moved = true;
    }
    if (!moved) {   // (a cycle between seats: exchange two seats' records directly, bytes for bytes)
      for (int si = 0; si < kSeats && !moved; si++) {
        int want = s.holder[si], have = g->rec_in_seat[si];
        if (want < 0 || have < 0 || have == want) continue;
        for (int sj = 0; sj < kSeats && !moved; sj++) {
          if (sj == si || g->rec_in_seat[sj] != want) continue;
          uint32_t ra = record_of(b, (uint32_t)(kFirstSeat + si)), rb = record_of(b, (uint32_t)(kFirstSeat + sj));
          if (!ra || !rb) continue;
          std::vector<uint32_t> tmp;
          rec_read(b, rb, tmp);
          rec_exchange(b, ra, tmp);   // (seat si now holds want's bytes; tmp holds have's)
          for (uint32_t i = 0; i < kWords; i++) hubcore::wr(b, rb + kSwapFrom + 4 * i, tmp[i]);
          g->rec_in_seat[si] = want, g->rec_in_seat[sj] = have;
          moved = true;
        }
      }
      if (!moved) break;
    }
  }
  for (int si = 0; si < kSeats; si++) {
    int want = s.holder[si];
    if (want < 0) continue;
    if (g->table_ok && g->rec_in_seat[si] >= 0 && g->rec_in_seat[si] != want)
      logf("roster: seat %d: the record of %s is missing: the seat shows %s", kFirstSeat + si, s.ch[want].uuid,
           s.ch[g->rec_in_seat[si]].uuid);
    aliases_for(kFirstSeat + si, want);
  }
}

// ------------------------------------------------------------------------------------------------------------ hooks
// 8245BFA8: the character table's build (after it)
static void table_built(const hub::Next& next, void* c, uint8_t* b) {
  next(c, b);
  if (!g) return;
  AcquireSRWLockExclusive(&g->lk);
  State& s = g->st;
  for (auto& v : g->copy) v.clear();   // (the old table's: their objects stay as they are, a leak per title visit)
  for (int i = 0; i < kSeats; i++) g->rec_in_seat[i] = -1;
  g->table_ok = false;
  uint32_t t = hubcore::rd(b, kTablePtr);
  uint32_t begin = t ? hubcore::rd(b, t + 4) : 0, end = t ? hubcore::rd(b, t + 8) : 0;
  uint32_t n = t && end > begin && (end - begin) % kRec == 0 ? (end - begin) / kRec : 0;
  uint32_t cut = n;
  bool order_ok = n > 0 && n <= 64;
  for (uint32_t i = 0; i < n && order_ok; i++) {
    uint32_t id = hubcore::rd(b, begin + i * kRec);
    if (id >= (uint32_t)kFirstBench && cut == n) cut = i;
    if (id < (uint32_t)kFirstBench && cut < n) order_ok = false;   // (a seat or stock record after a bench one)
  }
  if (!order_ok) {
    logf("roster: the character table (%u records) is not as expected: no swaps until the next build", n);
    ReleaseSRWLockExclusive(&g->lk);
    return;
  }
  int pulled = 0;
  for (uint32_t i = cut; i < n; i++) {
    uint32_t rec = begin + i * kRec, id = hubcore::rd(b, rec);
    int k = -1;
    for (size_t j = 0; j < s.ch.size(); j++)
      if (s.ch[j].home == (int)id) k = (int)j;
    if (k < 0) {
      logf("roster: a record with bench id %u that roster.txt doesn't list: left out of the list", id);
      continue;
    }
    rec_read(b, rec, g->copy[k]);
    pulled++;
  }
  if (cut < n) {
    hubcore::wr(b, t + 8, begin + cut * kRec);
    hubcore::wr(b, t + 0x10, hubcore::rd(b, t + 0x10) & ((1u << kFirstBench) - 1));
    uint64_t gd = 0;
    if (hub::call(c, b, kFnGameData, nullptr, 0, &gd) && gd) {
      uint32_t listed = hubcore::rd(b, (uint32_t)gd + 0x3C);
      if (listed == n - 1) hubcore::wr(b, (uint32_t)gd + 0x3C, cut - 1);
      else logf("roster: GameData+0x3C is %u with %u records: left as it is", listed, n);
    }
  }
  for (int si = 0; si < kSeats; si++)
    if (s.home_of_seat[si] >= 0 && record_of(b, (uint32_t)(kFirstSeat + si))) g->rec_in_seat[si] = s.home_of_seat[si];
  g->table_ok = true;
  for (size_t k = 0; k < s.ch.size(); k++)
    if (s.ch[k].home >= kFirstBench && g->copy[k].empty() && !s.ch[k].blocked) {
      // (8245BFA8 makes a package's record only for a def entry whose name is in one of that package's
      //  data\player\*.dll file names: a bench package carries a placeholder dll for it, game-tested 2026-12-05)
      logf("roster: %s (bench id %d) has no record in the table (its package's def or its data\\player\\ dll is "
           "missing): it can't take a seat this start", s.ch[k].uuid, s.ch[k].home);
      s.ch[k].blocked = true;
    }
  if (g_reload) reload_now(b);   // (applies too)
  else apply(b);
  logf("roster: table built: %u records, %d benched ones taken out", n, pulled);
  ReleaseSRWLockExclusive(&g->lk);
}

// the seat (0-3) whose row the active user's cursor is on, or -1
static int cursor_seat(uint8_t* b, uint32_t screen, uint32_t* row) {
  if (!kCursorAt) {
    if (!InterlockedExchange(&g->logged_no_cursor, 1)) logf("roster: this build doesn't know the select cursor: no swaps");
    return -1;
  }
  uint32_t pos = hubcore::rd(b, screen + kCursorAt);
  uint32_t t = hubcore::rd(b, kTablePtr);
  if (!t || pos >= 16) return -1;
  uint32_t rec = hubcore::rd(b, t + 4) + pos * kRec;
  if (rec + kRec > hubcore::rd(b, t + 8)) return -1;
  uint32_t id = hubcore::rd(b, rec);
  *row = pos;
  return id >= (uint32_t)kFirstSeat && id < (uint32_t)(kFirstSeat + kSeats) ? (int)id - kFirstSeat : -1;
}

// seat si (0-3) to character `in` (a swap here, or the room's): the seat's record bytes exchanged, its save rows (the
// outgoing holder's go to its bench rows, the incoming one's come in), its aliases, the engine; with a screen (Character
// Select) the row's art is loaded again. Under g->lk, on the game thread, no stage running. false: nothing changed.
static bool take_seat(void* c, uint8_t* b, uint32_t screen, int si, int in) {
  State& s = g->st;
  int seat = kFirstSeat + si, out = s.holder[si];
  uint32_t row = 0, rec = record_of(b, (uint32_t)seat, &row);
  if (out < 0 || in == out || !g->table_ok || !rec || g->rec_in_seat[si] != out || g->copy[in].size() != kWords) {
    if (++g->logged_not_ready <= 5) logf("roster: seat %d: the records are not ready: no swap", seat);   // (a room swap
    return false;                                                                                        //  retries)
  }
  char why[200];
  if (!engine_to(seat, in, why, sizeof why)) {   // (kept off every seat this start: the next press tries the next one)
    s.ch[in].blocked = true;
    logf("roster: seat %d: %s can't take a seat this start (%s)", seat, s.ch[in].uuid, why);
    return false;
  }
  rec_exchange(b, rec, g->copy[in]);
  g->copy[out].swap(g->copy[in]);
  g->copy[in].clear();
  g->rec_in_seat[si] = in;
  rows_read(b, seat, s.ch[out].rows);
  rows_write(b, seat, s.ch[in].rows);
  memset(s.ch[in].rows, 0, kRowBytes);   // (its rows are the save model's now)
  s.holder[si] = in;
  aliases_for(seat, in);
  uint64_t args[1] = {rec + 0x1C5}, h = 0;   // (the row's art, as the fill 82411668 loads it)
  if (screen && row < 16 && hub::call(c, b, kFnLoadArt, args, 1, &h)) hubcore::wr(b, screen + 0x54 + 4 * row, (uint32_t)h);
  logf("roster: seat %d: %s -> %s", seat, s.ch[out].uuid, s.ch[in].uuid);
  return true;
}

// RB on a seat's row: the seat's next character (a seat another PC's player is on: nothing); told to the room
static void swap_seat(void* c, uint8_t* b, uint32_t screen, int si) {
  State& s = g->st;
  int seat = kFirstSeat + si, in = next_for_seat(s, si);
  if (g->net.online && net_remote_stands(g->net, si, GetTickCount64())) {
    if (++g->logged_stands <= 5) logf("roster: seat %d: another player in the room is on it: no swap", seat);
    return;
  }
  if (in < 0) {
    if (InterlockedIncrement(&g->logged_no_next) <= 5) logf("roster: seat %d: no other character of its template is free", seat);
    return;
  }
  if (take_seat(c, b, screen, si, in)) net_claim(s, g->net, si, g->net.ver[si].seq);
}

// ----------------------------------------------------------------------------------------------------------- online
// the room's holders brought in (roster_core.h net_apply), on the game thread with no stage running; under g->lk
static void net_bring(void* c, uint8_t* b, uint32_t screen) {
  if (!g->net.online || !g->table_ok) return;
  net_apply(g->st, g->net, [&](int si, int k) { return take_seat(c, b, screen, si, k); }, [](const char* t) { logf("%s", t); });
}
// the online state and this PC's player's seat (every 500 ms), then a due send; the game thread (menu book update,
// Character Select run)
// (Its game calls run outside g->lk: the receive hook takes g->lk on whatever thread the game dispatches messages on,
// maybe holding the game's own network locks.)
// the messages net_received kept while lk was held too long, and a send's owed dirty mark (under g->lk)
static void net_catch_up() {
  if (InterlockedExchange(&g->owe_dirty, 0)) g->net.dirty = g->net.online;
  int n;
  uint32_t from[4], len[4];
  uint8_t msg[4][kNetMax];
  AcquireSRWLockExclusive(&g->pend_lk);   // (copied out: pend_lk stays a leaf)
  n = g->npend;
  memcpy(from, g->pend_from, sizeof from), memcpy(len, g->pend_len, sizeof len), memcpy(msg, g->pend, sizeof msg);
  g->npend = 0;
  ReleaseSRWLockExclusive(&g->pend_lk);
  for (int i = 0; i < n; i++)
    if (!net_receive(g->st, g->net, from[i], msg[i], len[i], GetTickCount64(), [](const char* t) { logf("%s", t); }) &&
        InterlockedIncrement(&g->logged_bad) <= 5)
      logf("roster: online: a message from member %u is not a roster message this proxy reads (%u bytes): dropped",
           from[i], len[i]);
}
static void net_tick(void* c, uint8_t* b) {
  uint64_t now = GetTickCount64();
  if (now - g->asked_at >= kOnlineAskMs || !g->asked_at) {   // (asked_at, gd: this game thread only)
    g->asked_at = now ? now : 1;
    uint64_t gd = 0;
    if (!g->gd && hub::call(c, b, kFnGameData, nullptr, 0, &gd)) g->gd = (uint32_t)gd;
    uint32_t obj = hubcore::rd(b, kNetSession) ? hubcore::rd(b, kNetMembers) : 0, vt = obj ? hubcore::rd(b, obj) : 0;
    uint32_t fn = vt ? hubcore::rd(b, vt + kNetCountSlot) : 0;
    uint64_t args[1] = {obj}, members = 0;
    bool asked = !fn || hub::call(c, b, fn, args, 1, &members);   // (a call that couldn't be made: no change)
    members = fn ? members & 0xFFFFFFFF : 0;
    if (!srwwait::srw_for(&g->lk, false, g_wait, "the online check skipped (asked again in 500 ms)")) return;
    bool online = asked ? members > 1 : g->net.online;
    if (net_set_online(g->st, g->net, online))
      logf("roster: online: %s (%u members)", online ? "in a room: swaps are told to it" : "off line", (unsigned)members);
    if (g->gd) net_set_stand(g->st, g->net, hubcore::rd8(b, g->gd + kGdCharId), now);
    ReleaseSRWLockExclusive(&g->lk);
  }
  uint8_t msg[kNetMax];
  if (!srwwait::srw_for(&g->lk, false, g_wait, "the send skipped this tick (still due)")) return;
  net_catch_up();
  size_t n = net_due(g->net, now) ? net_encode(g->net, msg) : 0;
  if (n) net_sent(g->net, now);   // (now, with the bytes: a change the receive hook makes after this stays due)
  ReleaseSRWLockExclusive(&g->lk);
  if (!n) return;
  uint32_t buf = hub::block("roster", 128, c, b);
  for (size_t i = 0; buf && i < n; i++) hubcore::wr8(b, buf + (uint32_t)i, msg[i]);
  uint64_t args[4] = {kNetType, buf, n, ~0ull};
  if (buf && hub::call(c, b, kFnNetSend, args, 4, nullptr)) return;
  // (not sent: no guest memory yet, or the call failed: the next tick tries again)
  if (!srwwait::srw_for(&g->lk, false, g_wait, "a failed send marked for the next tick")) {
    InterlockedExchange(&g->owe_dirty, 1);
    return;
  }
  g->net.dirty = g->net.online;
  ReleaseSRWLockExclusive(&g->lk);
}

// 824172F8: the menu book's update (every frame, the main loop), before it: the online part's clock
static void menu_update(const hub::Next& next, void* c, uint8_t* b) {
  if (g) net_tick(c, b);
  next(c, b);
}

// 8245C6E8(id) -> the id's position in the character table, or -1. Four exe sites read a room member's character and,
// on -1, take id 16 instead: the game's own stand-in (Axe Armor) for a character this PC doesn't have, as for an
// official DLC character it doesn't own. For a seat whose room character this PC can't show (net_fallback) the lookup
// answers -1 at those sites only, so the game's own code puts Axe Armor there; everywhere else (this PC's Character
// Select rows, its own player) it answers as always. Read in generated/default (2026-12-05):
//   824004BC  82400140, the lobby's member panel (the member's profile record 824021F8, byte +1)
//   8247A0DC  82479998, the stage start: each member's table position for its module (8245C740)
//   8247A3A0  82479998, the stage start: each member's player (8247B9D0 takes a -1 position as id 16's)
//   825A9CAC  825A9C00, a player's character byte (+121 = 16 on -1)
constexpr uint32_t kFallbackSites[] = {0x824004BC, 0x8247A0DC, 0x8247A3A0, 0x825A9CAC};
static void id_lookup(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t lr = (uint32_t)gc::lr(c);
  int si = (int)(uint32_t)reg(c, 3) - kFirstSeat;
  bool site = false;
  for (uint32_t s : kFallbackSites) site = site || s == lr;
  if (!g || !site || si < 0 || si >= kSeats) return next(c, b);
  if (!srwwait::srw_for(&g->lk, true, g_wait, "the id looked up as the game does (no fallback this call)")) return next(c, b);
  // (this PC's own player's seat as GameData says now, not the 500 ms copy in n.stand: never Axe Armor for it)
  bool own = g->gd && hubcore::rd8(b, g->gd + kGdCharId) == (uint8_t)(kFirstSeat + si);
  bool fb = !own && net_fallback(g->st, g->net, si);
  LONG64 key = fb ? (LONG64)((uint64_t)g->net.ver[si].seq << 32 | g->net.ver[si].nonce) : 0;
  ReleaseSRWLockShared(&g->lk);
  if (!fb) return next(c, b);
  if (InterlockedExchange64(&g->logged_fallback[si], key) != key)
    logf("roster: online: seat %d: the room's character there is not one this PC can show: a player on it is shown as "
         "Axe Armor (id %d), the game's own stand-in for a character it doesn't have (site %08X)", kFirstSeat + si,
         kFallbackId, lr);
  reg(c, 3) = (uint64_t)(int64_t)-1;
}

// 82613B68(sender, type, data, len): every received game message, before the game's handlers; type 63 is the roster's
// (consumed: the game has no handler for it)
static void net_received(const hub::Next& next, void* c, uint8_t* b) {
  if (!g || (uint32_t)reg(c, 4) != kNetType) return next(c, b);
  uint32_t sender = (uint32_t)reg(c, 3), data = (uint32_t)reg(c, 5), len = (uint32_t)reg(c, 6);
  if (!data || len > kNetMax) {
    if (InterlockedIncrement(&g->logged_bad) <= 5) logf("roster: online: a type 63 message of %u bytes from member %u: dropped", len, sender);
    return;
  }
  uint8_t msg[kNetMax];
  for (uint32_t i = 0; i < len; i++) msg[i] = hubcore::rd8(b, data + i);
  if (!srwwait::srw_for(&g->lk, false, g_wait, "the message kept for the next tick")) {
    AcquireSRWLockExclusive(&g->pend_lk);   // (a leaf: copies only)
    bool kept = g->npend < 4;
    if (kept) {
      int i = g->npend++;
      g->pend_from[i] = sender, g->pend_len[i] = len;
      memcpy(g->pend[i], msg, len);
    }
    ReleaseSRWLockExclusive(&g->pend_lk);
    if (!kept && InterlockedIncrement(&g->logged_bad) <= 5)
      logf("roster: online: a message from member %u dropped: 4 are already kept for the next tick", sender);
    return;
  }
  bool ok = net_receive(g->st, g->net, sender, msg, len, GetTickCount64(), [](const char* t) { logf("%s", t); });
  ReleaseSRWLockExclusive(&g->lk);
  if (!ok && InterlockedIncrement(&g->logged_bad) <= 5)
    logf("roster: online: a message from member %u is not a roster message this proxy reads (%u bytes): dropped", sender,
         len);
}

// hodproxy.cpp h_stage_enter, before the game's enter (the stage loads in the task's next updates): the room's holders
// come in now (this PC's player's seat as GameData says at the start)
static void stage_enter(void* c, uint8_t* b) {
  if (!g) return;
  if (!srwwait::srw_for(&g->lk, false, g_wait, "the room's holders not brought in at this stage start")) return;
  if (g->gd) net_set_stand(g->st, g->net, hubcore::rd8(b, g->gd + kGdCharId), GetTickCount64());
  net_bring(c, b, 0);
  ReleaseSRWLockExclusive(&g->lk);
}

// 82411980: Character Select's run (r3 the screen), before it
static void select_run(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t screen = (uint32_t)reg(c, 3);
  uint64_t gd = 0;
  if (g && g_reload && srwwait::srw_for(&g->lk, false, g_wait, "the save's reload left for the next run (still owed)")) {
    reload_now(b);
    ReleaseSRWLockExclusive(&g->lk);
  }
  if (g) {
    net_tick(c, b);
    if (srwwait::srw_for(&g->lk, false, g_wait, "the room's holders brought in next run")) {
      net_bring(c, b, screen);
      ReleaseSRWLockExclusive(&g->lk);
    }
  }
  if (g && hub::call(c, b, kFnGameData, nullptr, 0, &gd) && gd) {
    uint64_t args[2] = {kSwapButton, hubcore::rd(b, (uint32_t)gd + 4)}, pressed = 0;
    if (hub::call(c, b, kFnPressed, args, 2, &pressed) && (uint32_t)pressed &&
        srwwait::srw_for(&g->lk, false, g_wait, "this swap press ignored (press again)")) {
      uint32_t row = 0;
      int si = cursor_seat(b, screen, &row);
      if (si >= 0) swap_seat(c, b, screen, si);
      ReleaseSRWLockExclusive(&g->lk);
    }
  }
  next(c, b);
}

// 8259E7B8(mgr, op, arg): a save job queued (op 2 = write the save): the state it will hold
static void save_request(const hub::Next& next, void* c, uint8_t* b) {
  if (g && (uint32_t)reg(c, 4) == 2) {
    AcquireSRWLockExclusive(&g->lk);
    g->requested = save_of(g->st);
    g->have_requested = true;
    ReleaseSRWLockExclusive(&g->lk);
  }
  next(c, b);
}

// --- characters.json
static bool content_root(std::wstring& out) {
  wchar_t r[1100];
  if (!bh::store_game_root(r, _countof(r))) return false;
  out = r;
  return true;
}
// the profile whose savedata.dat was written last (the save just written): its XUID folder name
static bool newest_profile(const std::wstring& root, std::wstring& xuid, std::wstring& save) {
  WIN32_FIND_DATAW fd;
  HANDLE f = FindFirstFileW((root + L"\\*").c_str(), &fd);
  if (f == INVALID_HANDLE_VALUE) return false;
  uint64_t best = 0;
  do {
    if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || !bh::store_xuid_name(fd.cFileName)) continue;
    std::wstring p = root + L"\\" + fd.cFileName + L"\\58410A7A\\00000001\\dchd_savedata\\savedata.dat";
    WIN32_FILE_ATTRIBUTE_DATA a;
    if (!GetFileAttributesExW(p.c_str(), GetFileExInfoStandard, &a)) continue;
    uint64_t t = (uint64_t)a.ftLastWriteTime.dwHighDateTime << 32 | a.ftLastWriteTime.dwLowDateTime;
    if (t > best) best = t, xuid = fd.cFileName, save = p;   // (a 64-bit compare: no CompareFileTime import)
  } while (FindNextFileW(f, &fd));
  FindClose(f);
  for (wchar_t& ch : xuid) ch = ch >= L'a' && ch <= L'f' ? ch - 32 : ch;
  return !xuid.empty();
}
static bool not_link(const std::wstring& p) {
  DWORD a = GetFileAttributesW(p.c_str());
  return a == INVALID_FILE_ATTRIBUTES || !(a & FILE_ATTRIBUTE_REPARSE_POINT);
}
static void write_characters(const State& snap) {
  std::wstring root, xuid, save;
  if (!content_root(root)) return logf("roster: characters.json not written (the save's folder is unknown)");
  if (!newest_profile(root, xuid, save)) return logf("roster: characters.json not written (no profile has a save)");
  HANDLE f = CreateFileW(save.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  if (f == INVALID_HANDLE_VALUE) return logf("roster: characters.json not written (the save can't be read)");
  Sha256 h;
  uint8_t buf[16384];
  DWORD got = 0;
  while (ReadFile(f, buf, sizeof buf, &got, nullptr) && got) h.add(buf, got);
  CloseHandle(f);
  char sha[65], when[32];
  h.hex(sha);
  SYSTEMTIME t;
  GetSystemTime(&t);
  snprintf(when, sizeof when, "%04u-%02u-%02uT%02u:%02u:%02uZ", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond);
  std::string text = characters_json(snap, when, sha);
  std::wstring dir = root + L"\\hodmods";
  if (!not_link(dir)) return logf("roster: characters.json not written (hodmods is a junction or link)");
  CreateDirectoryW(dir.c_str(), nullptr);
  dir += L"\\_profiles";
  if (!not_link(dir)) return logf("roster: characters.json not written (_profiles is a junction or link)");
  CreateDirectoryW(dir.c_str(), nullptr);
  dir += L"\\" + xuid;
  if (!not_link(dir)) return logf("roster: characters.json not written (the profile's folder is a junction or link)");
  CreateDirectoryW(dir.c_str(), nullptr);
  std::wstring p = dir + L"\\characters.json", tmp = p + L".tmp";
  HANDLE w = CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
  if (w == INVALID_HANDLE_VALUE) return logf("roster: characters.json not written (error %lu)", (unsigned long)GetLastError());
  DWORD put = 0;
  bool ok = WriteFile(w, text.data(), (DWORD)text.size(), &put, nullptr) && put == text.size() && FlushFileBuffers(w);
  CloseHandle(w);
  if (!ok || !MoveFileExW(tmp.c_str(), p.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
    DeleteFileW(tmp.c_str());
    return logf("roster: characters.json not written (error %lu)", (unsigned long)GetLastError());
  }
  logf("roster: characters.json written (save %.12s...)", sha);
}

// 8259CC08: the game's save write (the job pool's worker)
static void save_write(const hub::Next& next, void* c, uint8_t* b) {
  bool fresh = ld32(b, kSaveMgr + 0xE8) == 0;   // (a write with no save known makes a new save)
  next(c, b);
  if (!g) return;
  if (ld32(b, kSaveMgr + 0x20) != 0) {   // (failed: its snapshot goes; the next request takes a new one)
    AcquireSRWLockExclusive(&g->lk);
    g->have_requested = false;
    ReleaseSRWLockExclusive(&g->lk);
    return;
  }
  AcquireSRWLockExclusive(&g->lk);
  State& s = g->st;
  Saved v = g->have_requested ? g->requested : save_of(s);
  g->have_requested = false;
  if (fresh) {   // (a new save: no progress for anyone on the bench)
    for (auto& r : v.rows) r.fill(0);
    for (size_t k = 0; k < s.ch.size(); k++)
      if (seat_of(s, (int)k) < 0) memset(s.ch[k].rows, 0, kRowBytes);
  }
  g->committed = v;
  State snap = s;   // (the committed state, as characters.json describes it)
  for (int i = 0; i < kSeats; i++) snap.holder[i] = v.holder[i];
  for (size_t k = 0; k < snap.ch.size() && k < v.rows.size(); k++) memcpy(snap.ch[k].rows, v.rows[k].data(), kRowBytes);
  ReleaseSRWLockExclusive(&g->lk);
  if (fresh) logf("roster: a new game save: the bench rows are cleared");
  write_characters(snap);
}

// 8259CF98: the game's save load (the worker): after a good one, the committed state is the live one again. The
// records, aliases and engine follow on the game thread at the next select run or table build (g_reload).
static void save_load(const hub::Next& next, void* c, uint8_t* b) {
  next(c, b);
  if (g && ld32(b, kSaveMgr + 0x20) == 0) InterlockedExchange(&g_reload, 1);
}
static void reload_now(uint8_t* b) {   // (the game thread; under g->lk)
  if (!InterlockedExchange(&g_reload, 0)) return;
  State& s = g->st;
  const Saved& v = g->committed;
  char why[200];
  for (int si = 0; si < kSeats; si++) s.holder[si] = v.holder[si];
  for (int pass = 0; pass < kSeats; pass++) {   // (in passes: a character on another seat's number frees up first)
    bool moved = false;
    for (int si = 0; si < kSeats; si++) {
      int want = s.holder[si];
      if (want < 0 || s.ch[want].eng == kFirstSeat + si || s.ch[want].eng < kFirstBench) continue;
      if (engine_to(kFirstSeat + si, want, why, sizeof why)) moved = true;
      else logf("roster: seat %d: the engine can't go back to %s (%s)", kFirstSeat + si, s.ch[want].uuid, why);
    }
    if (!moved) {   // (a cycle: a wanted character holds another seat's number; move some benched one onto that
      for (int si = 0; si < kSeats && !moved; si++) {   //  seat first, which frees the wanted one to a bench number)
        int want = s.holder[si];
        if (want < 0 || s.ch[want].eng == kFirstSeat + si || s.ch[want].eng >= kFirstBench) continue;
        int other = s.ch[want].eng;
        for (size_t z = 0; z < s.ch.size() && !moved; z++)
          if (s.ch[z].eng >= kFirstBench && engine_to(other, (int)z, why, sizeof why)) moved = true;
      }
      if (!moved) break;
    }
  }
  for (size_t k = 0; k < s.ch.size() && k < v.rows.size(); k++) memcpy(s.ch[k].rows, v.rows[k].data(), kRowBytes);
  apply(b);
  logf("roster: the save was loaded: the seats are back to its holders");
}

}  // namespace roster
