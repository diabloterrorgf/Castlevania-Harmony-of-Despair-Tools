// chapters.h: chapters 33-99 in single player (docs/research/DLC_99_AND_HODPATCH.md §11; T-proxy-chapters-over-32).
// Hub feature "chapters", named in HOD_FEATURES by the Mod Loader's Start only when a chapter above 32 is installed and
// the placed proxy carries the mark "hodchapters 1". Generic: no mod's ids, numbers or files.
//
// The game keeps a chapter's records in fixed save arrays sized for chapters 1-32 (the save block 0x829345A0: high
// score +13020, best time +13276, BGM keys +13520, clear flags +14012). For 33-99 the proxy keeps them itself and
// shields every 32-sized place single player reaches (§11.2):
//   A 822251E0(save, ch, hard, table) "cleared": for 33-99 answered from the store (the game's own says "not cleared");
//   B 82225238(save, ch, hard, table) "unlocked": for 33-99 the game's own rule for a chapter above 6 with no table
//     (normal open; hard needs chapter 6 cleared on normal: A's no-table read of save +14012 + 2*5);
//   A and B with a table (the online lobby's, r6 != 0) are the game's own: 0 above 32, so no lobby lists 33-99;
//   so are A and B called from the online forms with no table (Create Team, page 6, session search: kOnlineLr);
//   E 82479998 (the stage task): when it enters state 18 (the results' record writes, which have no bound) on a chapter
//     33-99 (stage manager +16), c's four high-score / best-time slots are saved, given the stored records, the game's
//     own code runs and decides, a changed slot is a new record for the store, and the slots get their bytes back.
//     A result 1 with the game's record gates (game state +4040 = 0, +4024 != 2) marks c cleared on the difficulty;
//   F 82593438 (stage start: the BGM keys at save +13520 + 12c, no bound): for 33-99 the 12 bytes read as the music
//     picks during the call and get their bytes back. Picks: <content root>\hodmods\_chapters\music.json, written by
//     the Mod Loader only (read here at the title and the first stage start); none, or a cue the game's BGM table
//     doesn't hold (sub_82599228 -1), is 0: the level's own music (§11.7);
//   I 82415780 (Select a Chapter's score panel, up to 2 rows, no bound): each row of 33-99 shows its stored records
//     (or -1 / 600000: "no record") during the call. A slot another visible row reads as its own (the high score of c
//     is the best time of c-32) is left to the lower chapter.
//   The lobby (824073A0, 8240B700: part "lobby-watch") is only watched: a warning the first time it runs, since its
//   loops have no bound for 33+ (online is refused by the Mod Loader while such a chapter is installed).
// Nothing is changed in the install or the exe; a borrowed save slot is given back in the same call, and the save is
// never committed inside a stage (+0xFC7), so savedata.dat never holds a 33+ record.
//
// The store follows the game's save (as roster.h / bh_store.h): a save request (8259E7B8 op 2) snapshots the live
// records; after that write succeeds (8259CC08, save manager +0x20 = 0) the snapshot is committed and written (temp +
// replace) to <content root>\hodmods\_chapters\<XUID>\chapters.json (user decision 2026-11-30: beside the game save,
// outside the install). A write that made a new save (save manager +0xE8 = 0 before it) first sets the old folder
// aside as <XUID>.old-<yyyymmdd-hhmmss> (never deleted: MOD_SAVE_DATA_DESIGN §1.4). After a good load (8259CF98) the
// file is read into the committed and live records; a failed load leaves them empty; the title (8247FE00) drops what
// was never written. The profile: the SDK's offline profile when it has a save, else the one profile with a save, else
// none (records kept in memory only, one log line). A file that can't be read is set aside as chapters.json.bad-<stamp>
// at the next write, never overwritten.
// Log lines start "chapters:".
#pragma once

#include <string>

#include "hubcore.h"
#include "selectgrow.h"   // (Select a Chapter's fields moved by stage-list-99: the panel hook's list offsets)

#ifndef CHAPTERS_ROOT
#define CHAPTERS_ROOT bh::store_game_root   // (the game's content root: --user_data_root, else Documents\harmonyrecomp)
#endif

namespace chapters {

static const char kMark[] = "hodchapters 1";   // (the Mod Loader looks for these bytes: hodmods.CHAPTERS_MARK)
static const char kId[] = "chapters";

constexpr uint32_t kStageMgrPtr = 0x8291D9C8;   // ([ptr]: the stage manager; +12 list position, +16 the chapter)
constexpr uint32_t kGameData = 0x82933588;      // (sub_82223348's answer; +4024 mode, +4036 hard, +4040 replay)
constexpr uint32_t kSave = kGameData + 4120;    // (the save block, 15,104 bytes)
constexpr uint32_t kSaveMgr = 0x82931EB8;       // (+0x20 the last job's result, +0xE8 the known save's data: 0 none)
constexpr uint32_t kHighScore = 13020, kBestTime = 13276, kBgmKeys = 13520, kClear = 14012;
constexpr int kFirst = 33, kLast = 99, kCount = kLast - kFirst + 1;
constexpr int32_t kNoScore = -1, kNoTime = 600000;
constexpr uint32_t kResultsState = 18;          // (the stage task's state with the record writes)
constexpr uint32_t kMusicMgrPtr = 0x8291D9D0;   // ([ptr]: the music manager, made at boot by sub_82592A28)
constexpr uint32_t kFnBgmIndex = 0x82599228;    // (key -> BGM table index, -1 when absent; pure lookup: §11.7)

struct Rec {
  uint8_t cleared[2];
  int32_t hs[2], bt[2];
};
struct Table {
  Rec r[kCount];
};
static void reset(Table& t) {
  for (Rec& x : t.r) {
    x.cleared[0] = x.cleared[1] = 0;
    x.hs[0] = x.hs[1] = kNoScore;
    x.bt[0] = x.bt[1] = kNoTime;
  }
}
static bool ours(uint32_t c) { return c >= (uint32_t)kFirst && c <= (uint32_t)kLast; }
static uint32_t hs_at(uint32_t c, int d) { return kSave + kHighScore + 8 * (c - 1) + 4 * d; }
static uint32_t bt_at(uint32_t c, int d) { return kSave + kBestTime + 8 * (c - 1) + 4 * d; }

struct State {
  SRWLOCK lk;           // (live, requested, committed; zero = SRWLOCK_INIT)
  Table live, requested, committed;
  bool have_requested, bad_file;
  bool no_write;        // (the file was there but could not be opened at the last load: never written over)
  bool ready;           // (reset() done)
};
static State g;
// The save slots' borrow (E, F, I: one call on the game thread) against the save's write and load (8259CC08 /
// 8259CF98 on a pool worker, which copy or fill the whole save block): a borrow is only made under a shared hold taken
// with a try by F and I, which only read (the game thread never waits: no hold, no borrow, the call runs as the game's
// own), and taken with a wait by E, whose game code writes without a bound; the write and
// load run under the exclusive hold, so they never see a borrowed slot and a restore never undoes a load.
static SRWLOCK g_borrow;
static volatile LONG g_said[8];   // (first-call lines, one per hook)
static void say_once(int i, const char* fmt, uint32_t c) {
  if (InterlockedExchange(&g_said[i], 1) == 0) logf(fmt, (unsigned)c);
}
static void ensure() {   // (under g.lk exclusive)
  if (g.ready) return;
  reset(g.live), reset(g.requested), reset(g.committed);
  g.ready = true;
  logf("chapters: on (%s: records of chapters %d-%d kept in <content root>\\hodmods\\_chapters\\<XUID>\\chapters.json)",
       kMark, kFirst, kLast);
}

// ---- A 822251E0(save, ch, hard, table): cleared
// (a table in r6: the online lobby's (Select a Chapter in lobby mode, sub_82415AF8 at game state +4038 == 0). The game's
// own answer, 0 above 32, keeps 33-99 out of every lobby list: the lobby's per-chapter table holds 32 entries.
// CHAPTERS99_REVIEW_1208 F2)
static bool lobby_table(void* c) { return (uint32_t)reg(c, 6) != 0; }
// The online forms call B with no table (r6 = 0) too: their return addresses (ctx.lr, set by the recompiled bl before
// the call) get the game's own answer, so no online form steps onto 33-99 (GTC 3 batch 3: the host's Create Team
// Chapter field reached chapter 33). From the generated code (DLC_99_AND_HODPATCH.md §11.8): 824034CC sub_824033C8 and
// 82404438 sub_824043D8 (Create Team, page 7: its set-up and its Chapter stepping), 8240561C sub_824055B8 (page 6's
// input), 8241060C / 824107F4 sub_82410388 (lobby/session search under sub_8240FDA8). Single player's only caller is
// the list builder sub_82415AF8 (LR 82415CCC). Every A call outside B passes chapter 6, so A only sees 33+ through the
// list builder; it takes the same list anyway.
static constexpr uint32_t kOnlineLr[] = {0x824034CCu, 0x82404438u, 0x8240561Cu, 0x8241060Cu, 0x824107F4u};
static uint32_t lr_of(void* c) { return (uint32_t)*(uint64_t*)((uint8_t*)c + 0x100); }
static volatile LONG g_said_lr[sizeof kOnlineLr / sizeof kOnlineLr[0]];
static bool online_form(void* c, uint32_t ch) {
  uint32_t lr = lr_of(c);
  for (size_t i = 0; i < sizeof kOnlineLr / sizeof kOnlineLr[0]; i++)
    if (lr == kOnlineLr[i]) {
      if (InterlockedExchange(&g_said_lr[i], 1) == 0)
        logf("chapters: an online form asked for chapter %u (return address %08X): the game's own answer",
             (unsigned)ch, (unsigned)lr);
      return true;
    }
  return false;
}
static void cleared(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t ch = (uint32_t)reg(c, 4);
  if (!ours(ch) || lobby_table(c) || online_form(c, ch)) return next(c, b);
  int d = (reg(c, 5) & 0xFF) != 0;
  AcquireSRWLockExclusive(&g.lk);
  ensure();
  reg(c, 3) = g.live.r[ch - kFirst].cleared[d] ? 1 : 0;
  ReleaseSRWLockExclusive(&g.lk);
  say_once(0, "chapters: cleared answered from the store (first: chapter %u)", ch);
}

// ---- B 82225238(save, ch, hard, table): unlocked
static void unlocked(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t ch = (uint32_t)reg(c, 4);
  if (!ours(ch) || lobby_table(c) || online_form(c, ch)) return next(c, b);
  bool hard = (reg(c, 5) & 0xFF) != 0;
  // (the game's rule above chapter 6 with no table: normal open; hard = A(save, 6, 0, 0), chapter 6 cleared on normal)
  reg(c, 3) = hard ? (hubcore::rd8(b, (uint32_t)reg(c, 3) + kClear + 2 * 5) != 0 ? 1 : 0) : 1;
  say_once(1, "chapters: unlocked answered by the rule above chapter 6 (first: chapter %u)", ch);
}

// ---- E 82479998 (the stage task, r3): state 18 on a chapter 33-99
static void task(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t t = (uint32_t)reg(c, 3);
  if (!t || hubcore::rd(b, t + 32) != kResultsState) return next(c, b);
  uint32_t mgr = hubcore::rd(b, kStageMgrPtr), ch = mgr ? hubcore::rd(b, mgr + 16) : 0;
  if (!ours(ch)) return next(c, b);
  // (waits for a save write or load: the game's own code here WRITES without a bound, so it never runs unborrowed for
  // 33-99. The save is never written inside a stage (+0xFC7), so this wait is not expected to happen)
  AcquireSRWLockShared(&g_borrow);
  int32_t result = (int32_t)hubcore::rd(b, t + 148);
  bool gates = hubcore::rd8(b, kGameData + 4040) == 0 && hubcore::rd(b, kGameData + 4024) != 2;
  int d = hubcore::rd8(b, kGameData + 4036) != 0;
  AcquireSRWLockExclusive(&g.lk);
  ensure();
  Rec& r = g.live.r[ch - kFirst];
  uint32_t at[4] = {hs_at(ch, 0), hs_at(ch, 1), bt_at(ch, 0), bt_at(ch, 1)}, old[4], put[4];
  put[0] = (uint32_t)r.hs[0], put[1] = (uint32_t)r.hs[1], put[2] = (uint32_t)r.bt[0], put[3] = (uint32_t)r.bt[1];
  for (int i = 0; i < 4; i++) old[i] = hubcore::rd(b, at[i]), hubcore::wr(b, at[i], put[i]);
  ReleaseSRWLockExclusive(&g.lk);   // (the game's code runs unlocked: it may call A or B)
  next(c, b);
  uint32_t now[4];
  for (int i = 0; i < 4; i++) now[i] = hubcore::rd(b, at[i]), hubcore::wr(b, at[i], old[i]);
  ReleaseSRWLockShared(&g_borrow);
  AcquireSRWLockExclusive(&g.lk);
  for (int k = 0; k < 2; k++) {
    if (now[k] != put[k]) {
      r.hs[k] = (int32_t)now[k];
      logf("chapters: chapter %u %s: high score %d taken", (unsigned)ch, k ? "hard" : "normal", (int)r.hs[k]);
    }
    if (now[2 + k] != put[2 + k]) {
      r.bt[k] = (int32_t)now[2 + k];
      logf("chapters: chapter %u %s: best time %d taken", (unsigned)ch, k ? "hard" : "normal", (int)r.bt[k]);
    }
  }
  if (result == 1 && gates && !r.cleared[d]) {
    r.cleared[d] = 1;
    logf("chapters: chapter %u %s: cleared taken", (unsigned)ch, d ? "hard" : "normal");
  }
  ReleaseSRWLockExclusive(&g.lk);
  say_once(2, "chapters: results of chapter %u kept in the store (the save's slots given back)", ch);
}

// ---- music picks of 33-99 (§11.7): <content root>\hodmods\_chapters\music.json, written by the Mod Loader only (this
// proxy only reads it). {"format": 1, "chapters": {"33": {"stage": "BGM_3_1", "boss": "", "extra": ""}}}; "" or a
// missing slot: the level's own music (key 0).
struct Music {
  char name[kCount][3][32];   // ("" = the level's own)
  uint32_t key[kCount][3];
  bool loaded;
};
static Music g_music;
static SRWLOCK g_music_lk;
static const char* const kSlotName[3] = {"stage", "boss", "extra"};
// the game's key of a cue name (sub_825992C0 / sub_825BFF28): FNV-1 32, 0 for "" (savemusic.cue_key)
static uint32_t cue_key(const char* s) {
  if (!*s) return 0;
  uint32_t h = 0x811C9DC5u;
  for (; *s; s++) h = (h * 0x01000193u) ^ (uint8_t)*s;
  return h;
}
// a cue name the Mod Loader may write (chaptermusic.valid_cue): 1-31 of A-Z a-z 0-9 _ - .
static bool cue_ok(const std::string& s) {
  if (s.empty() || s.size() > 31) return false;
  for (char ch : s)
    if (!((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || ch == '_' || ch == '-' ||
          ch == '.'))
      return false;
  return true;
}

static void music_load();   // (below, with the store file)

// ---- F 82593438(position, ...): stage start, the BGM keys of 33-99 are the picks (0: the level's own music)
static void stage_start(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t mgr = hubcore::rd(b, kStageMgrPtr);
  if (!mgr || hubcore::rd(b, mgr + 12) != 0xFFFFFFFFu) return next(c, b);
  int32_t pos = hubcore::rd(b, kGameData + 4024) == 2 ? 0 : (int32_t)(uint32_t)reg(c, 3);
  uint32_t lo = hubcore::rd(b, mgr + 204), hi = hubcore::rd(b, mgr + 208), ch = 0;   // (sub_82592710's lookup)
  if (pos >= 0 && pos < ((int32_t)(hi - lo) >> 2)) {
    uint32_t e = hubcore::rd(b, lo + 4 * (uint32_t)pos);
    ch = e ? hubcore::rd(b, e) : 0;
  }
  if (!ours(ch)) return next(c, b);
  AcquireSRWLockShared(&g_music_lk);
  bool loaded = g_music.loaded;
  ReleaseSRWLockShared(&g_music_lk);
  if (!loaded) music_load();
  uint32_t key[3];
  char name[3][32];
  AcquireSRWLockShared(&g_music_lk);
  for (int i = 0; i < 3; i++) key[i] = g_music.key[ch - kFirst][i], memcpy(name[i], g_music.name[ch - kFirst][i], 32);
  ReleaseSRWLockShared(&g_music_lk);
  // A key the game's BGM table doesn't hold plays nothing (sub_82599228 -1: no fallback, §11.7 step 1), so a picked
  // cue that isn't in the game (its pack removed) becomes 0: the level's own music. sub_82599228(key) is a pure lookup
  // the original makes a moment later through sub_82599E00; with no music manager it answers -1 and F starts no
  // music, so the keys stay as picked.
  if (hubcore::rd(b, kMusicMgrPtr)) {
    uint64_t saved[8];
    for (int r = 0; r < 8; r++) saved[r] = reg(c, 3 + r);
    for (int i = 0; i < 3; i++) {
      if (!key[i]) continue;
      uint64_t a[1] = {key[i]}, r3 = 0;
      if (hub::call(c, b, kFnBgmIndex, a, 1, &r3) && (int32_t)(uint32_t)r3 < 0) {
        logf("chapters: chapter %u's %s music %s is not in the game: the level's own music", (unsigned)ch, kSlotName[i],
             name[i]);
        key[i] = 0, name[i][0] = 0;
      }
    }
    for (int r = 0; r < 8; r++) reg(c, 3 + r) = saved[r];
  }
  if (!TryAcquireSRWLockShared(&g_borrow)) {
    logf("chapters: stage start of chapter %u during a save write or load: its keys were not set", (unsigned)ch);
    return next(c, b);
  }
  uint32_t at = kSave + kBgmKeys + 12 * ch, old[3];
  for (int i = 0; i < 3; i++) old[i] = hubcore::rd(b, at + 4 * i), hubcore::wr(b, at + 4 * i, key[i]);
  next(c, b);
  for (int i = 0; i < 3; i++) hubcore::wr(b, at + 4 * i, old[i]);
  ReleaseSRWLockShared(&g_borrow);
  if (!key[0] && !key[1] && !key[2])
    logf("chapters: stage start of chapter %u: the level's own music (no picks)", (unsigned)ch);
  else
    logf("chapters: stage start of chapter %u: music picks stage %s, boss %s, extra %s", (unsigned)ch,
         *name[0] ? name[0] : "(own)", *name[1] ? name[1] : "(own)", *name[2] ? name[2] : "(own)");
}

// ---- I 82415780(screen, first row): the score panel, up to 2 rows
static void panel(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t s = (uint32_t)reg(c, 3);
  int32_t first = (int32_t)(uint32_t)reg(c, 4), tab = (int32_t)hubcore::rd(b, s + 96);
  // (the tab's list: +892/+896, moved by stage-list-99's growth when it is on: selectgrow.h)
  const uint32_t lists = s + 16 * (uint32_t)tab + selectgrow::g_grow;
  uint32_t lo = hubcore::rd(b, lists + 892), hi = hubcore::rd(b, lists + 896);
  int32_t n = (int32_t)(hi - lo) >> 3, rows = n > 2 ? 2 : n;
  int d = (tab < 0 || tab >= 2) ? (hubcore::rd8(b, kGameData + 4036) != 0) : tab;
  uint32_t chs[2] = {0, 0};
  for (int k = 0; k < rows; k++) chs[k] = hubcore::rd(b, lo + 8 * (uint32_t)(first + k));
  bool any = false;
  for (int k = 0; k < rows; k++) any = any || ours(chs[k]);
  if (!any || !TryAcquireSRWLockShared(&g_borrow)) return next(c, b);   // (a save write or load now: shown as is)
  uint32_t at[4], old[4], claimed[4];
  int nat = 0, ncl = 0;
  for (int k = 0; k < rows; k++)   // (a row of 1-32 reads its own slots: those stay as they are)
    if (chs[k] >= 1 && chs[k] <= 32) claimed[ncl++] = hs_at(chs[k], d), claimed[ncl++] = bt_at(chs[k], d);
  int order[2] = {0, 1};
  if (rows == 2 && chs[1] < chs[0]) order[0] = 1, order[1] = 0;   // (the lower chapter first: it wins a shared slot)
  AcquireSRWLockExclusive(&g.lk);
  ensure();
  for (int oi = 0; oi < rows; oi++) {
    uint32_t ch = chs[order[oi]];
    if (!ours(ch)) continue;
    const Rec& r = g.live.r[ch - kFirst];
    uint32_t want[2][2] = {{hs_at(ch, d), (uint32_t)r.hs[d]}, {bt_at(ch, d), (uint32_t)r.bt[d]}};
    for (auto& w : want) {
      bool taken = false;
      for (int i = 0; i < ncl; i++) taken = taken || claimed[i] == w[0];
      if (taken || nat >= 4) continue;
      claimed[ncl++] = w[0];
      at[nat] = w[0];
      old[nat] = hubcore::rd(b, w[0]);
      hubcore::wr(b, w[0], w[1]);
      nat++;
    }
  }
  ReleaseSRWLockExclusive(&g.lk);
  next(c, b);
  while (nat-- > 0) hubcore::wr(b, at[nat], old[nat]);
  ReleaseSRWLockShared(&g_borrow);
  say_once(3, "chapters: score panel shows the store's records (first: chapter %u)", chs[ours(chs[0]) ? 0 : 1]);
}

// ---- the lobby's loops (no bound for 33+): watched only
static void lobby(const hub::Next& next, void* c, uint8_t* b) {
  if (InterlockedExchange(&g_said[4], 1) == 0)
    logf("chapters: warning: the online lobby code ran while a chapter above 32 is installed (its loops have no bound "
         "for chapters above 32)");
  next(c, b);
}

// ---- the store file
static bool root_dir(std::wstring& dir) {
  wchar_t r[1100];
  if (!CHAPTERS_ROOT(r, _countof(r))) return false;
  dir = r;
  return true;
}
static bool xuid_name(const wchar_t* s) {
  if (wcslen(s) != 16) return false;
  bool nz = false;
  for (int i = 0; i < 16; i++) {
    wchar_t x = s[i];
    if (!((x >= L'0' && x <= L'9') || (x >= L'a' && x <= L'f') || (x >= L'A' && x <= L'F'))) return false;
    nz |= x != L'0';
  }
  return nz;
}
// the profile the save belongs to: the SDK's offline profile when it has a save, else the one profile with a save
static bool profile(const std::wstring& root, std::wstring& xuid) {
  WIN32_FIND_DATAW fd;
  HANDLE f = FindFirstFileW((root + L"\\*").c_str(), &fd);
  if (f == INVALID_HANDLE_VALUE) return false;
  int found = 0;
  bool sdk = false;
  std::wstring one;
  do {
    if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || !xuid_name(fd.cFileName)) continue;
    std::wstring p = root + L"\\" + fd.cFileName + L"\\58410A7A\\00000001\\dchd_savedata\\savedata.dat";
    if (GetFileAttributesW(p.c_str()) == INVALID_FILE_ATTRIBUTES) continue;
    std::wstring up = fd.cFileName;
    for (wchar_t& ch : up) ch = ch >= L'a' && ch <= L'f' ? ch - 32 : ch;
    if (up == L"B13EBABEBABEBABE") sdk = true;
    else one = up, found++;
  } while (FindNextFileW(f, &fd));
  FindClose(f);
  if (sdk) xuid = L"B13EBABEBABEBABE";
  else if (found == 1) xuid = one;
  else return false;
  return true;
}
static bool not_link(const std::wstring& p) {
  DWORD a = GetFileAttributesW(p.c_str());
  return a == INVALID_FILE_ATTRIBUTES || !(a & FILE_ATTRIBUTE_REPARSE_POINT);
}
static std::wstring stamp() {
  SYSTEMTIME t;
  GetLocalTime(&t);
  wchar_t s[32];
  _snwprintf_s(s, _countof(s), _TRUNCATE, L"%04u%02u%02u-%02u%02u%02u", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute,
               t.wSecond);
  return s;
}
static std::string to_json(const Table& t, const std::wstring& xuid) {
  std::string x(xuid.begin(), xuid.end()), o = "{\n  \"format\": 1,\n  \"xuid\": \"" + x + "\",\n  \"chapters\": {";
  bool firstc = true;
  for (int i = 0; i < kCount; i++) {
    const Rec& r = t.r[i];
    bool any = false;
    for (int d = 0; d < 2; d++) any = any || r.cleared[d] || r.hs[d] != kNoScore || r.bt[d] != kNoTime;
    if (!any) continue;
    char one[400];
    snprintf(one, sizeof one,
             "%s\n    \"%d\": {\"normal\": {\"cleared\": %s, \"high_score\": %d, \"best_time\": %d}, "
             "\"hard\": {\"cleared\": %s, \"high_score\": %d, \"best_time\": %d}}",
             firstc ? "" : ",", kFirst + i, r.cleared[0] ? "true" : "false", (int)r.hs[0], (int)r.bt[0],
             r.cleared[1] ? "true" : "false", (int)r.hs[1], (int)r.bt[1]);
    o += one;
    firstc = false;
  }
  return o + (firstc ? "}\n}\n" : "\n  }\n}\n");
}

// A small reader for that JSON (objects, strings, integers, true/false/null; anything else refuses the file)
struct Json {
  const char *p, *e;
  void ws() {
    while (p < e && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')) p++;
  }
  bool lit(const char* s) {
    size_t n = strlen(s);
    if ((size_t)(e - p) < n || memcmp(p, s, n)) return false;
    p += n;
    return true;
  }
  bool str(std::string& out) {
    ws();
    if (p >= e || *p != '"') return false;
    out.clear();
    for (p++; p < e && *p != '"'; p++) {
      if (*p == '\\') return false;   // (never written: refused)
      if ((unsigned char)*p < 0x20) return false;
      out += *p;
    }
    if (p >= e) return false;
    p++;
    return true;
  }
  bool num(int64_t& v) {
    ws();
    bool neg = p < e && *p == '-';
    if (neg) p++;
    if (p >= e || *p < '0' || *p > '9') return false;
    v = 0;
    while (p < e && *p >= '0' && *p <= '9') {
      v = v * 10 + (*p++ - '0');
      if (v > 0x7FFFFFFFll) return false;
    }
    if (p < e && (*p == '.' || *p == 'e' || *p == 'E')) return false;
    if (neg) v = -v;
    return true;
  }
  // skip one value of any of the kinds above (depth-limited)
  bool skip(int depth = 0) {
    ws();
    if (p >= e || depth > 8) return false;
    std::string s;
    int64_t v;
    if (*p == '"') return str(s);
    if (*p == '{') {
      p++;
      ws();
      if (p < e && *p == '}') return p++, true;
      for (;;) {
        if (!str(s)) return false;
        ws();
        if (p >= e || *p++ != ':' || !skip(depth + 1)) return false;
        ws();
        if (p < e && *p == ',') { p++; continue; }
        if (p < e && *p == '}') return p++, true;
        return false;
      }
    }
    if (*p == 't') return lit("true");
    if (*p == 'f') return lit("false");
    if (*p == 'n') return lit("null");
    return num(v);
  }
};
// one difficulty's object: {"cleared": b, "high_score": n, "best_time": n}
static bool read_diff(Json& j, Rec& r, int d) {
  j.ws();
  if (j.p >= j.e || *j.p++ != '{') return false;
  j.ws();
  if (j.p < j.e && *j.p == '}') return j.p++, true;
  for (;;) {
    std::string k;
    if (!j.str(k)) return false;
    j.ws();
    if (j.p >= j.e || *j.p++ != ':') return false;
    j.ws();
    int64_t v;
    if (k == "cleared") {
      if (j.lit("true")) r.cleared[d] = 1;
      else if (j.lit("false")) r.cleared[d] = 0;
      else return false;
    } else if (k == "high_score" || k == "best_time") {
      if (!j.num(v)) return false;
      (k == "high_score" ? r.hs[d] : r.bt[d]) = (int32_t)v;
    } else if (!j.skip()) {
      return false;
    }
    j.ws();
    if (j.p < j.e && *j.p == ',') { j.p++; continue; }
    if (j.p < j.e && *j.p == '}') return j.p++, true;
    return false;
  }
}
// the whole file into t (reset first); false: not a chapters.json this proxy reads
static bool from_json(const char* s, size_t n, Table& t) {
  reset(t);
  Json j{s, s + n};
  j.ws();
  if (j.p >= j.e || *j.p++ != '{') return false;
  bool format = false;
  for (;;) {
    std::string k;
    if (!j.str(k)) return false;
    j.ws();
    if (j.p >= j.e || *j.p++ != ':') return false;
    if (k == "format") {
      int64_t v;
      if (!j.num(v) || v != 1) return false;
      format = true;
    } else if (k == "chapters") {
      j.ws();
      if (j.p >= j.e || *j.p++ != '{') return false;
      j.ws();
      if (j.p < j.e && *j.p == '}') {
        j.p++;
      } else {
        for (;;) {
          std::string cn;
          if (!j.str(cn) || cn.empty() || cn.size() > 2) return false;
          int c = 0;
          for (char ch : cn) {
            if (ch < '0' || ch > '9') return false;
            c = c * 10 + (ch - '0');
          }
          if (!ours((uint32_t)c)) return false;
          j.ws();
          if (j.p >= j.e || *j.p++ != ':') return false;
          j.ws();
          if (j.p >= j.e || *j.p++ != '{') return false;
          j.ws();
          if (j.p < j.e && *j.p == '}') {
            j.p++;
          } else {
            for (;;) {
              std::string dk;
              if (!j.str(dk)) return false;
              j.ws();
              if (j.p >= j.e || *j.p++ != ':') return false;
              if (dk == "normal" || dk == "hard") {
                if (!read_diff(j, t.r[c - kFirst], dk == "hard")) return false;
              } else if (!j.skip()) {
                return false;
              }
              j.ws();
              if (j.p < j.e && *j.p == ',') { j.p++; continue; }
              if (j.p < j.e && *j.p == '}') { j.p++; break; }
              return false;
            }
          }
          j.ws();
          if (j.p < j.e && *j.p == ',') { j.p++; continue; }
          if (j.p < j.e && *j.p == '}') { j.p++; break; }
          return false;
        }
      }
    } else if (!j.skip()) {
      return false;
    }
    j.ws();
    if (j.p < j.e && *j.p == ',') { j.p++; continue; }
    if (j.p < j.e && *j.p == '}') { j.p++; break; }
    return false;
  }
  j.ws();
  return format && j.p == j.e;
}

// the profile's folder (made when make), or false with one log line
static bool folder(std::wstring& dir, std::wstring& xuid, bool make, const char* what) {
  std::wstring root;
  if (!root_dir(root)) return logf("chapters: %s (the save's folder is unknown)", what), false;
  if (!profile(root, xuid)) return logf("chapters: %s (no single profile with a save)", what), false;
  dir = root + L"\\hodmods";
  if (!not_link(dir)) return logf("chapters: %s (hodmods is a junction or link)", what), false;
  if (make) CreateDirectoryW(dir.c_str(), nullptr);
  dir += L"\\_chapters";
  if (!not_link(dir)) return logf("chapters: %s (_chapters is a junction or link)", what), false;
  if (make) CreateDirectoryW(dir.c_str(), nullptr);
  dir += L"\\" + xuid;
  if (!not_link(dir)) return logf("chapters: %s (the profile's folder is a junction or link)", what), false;
  return true;
}
static void write_file(const Table& t, bool fresh) {
  if (g.no_write)
    return logf("chapters: chapters.json not written (it could not be opened at the last load: the records in it are "
                "kept as they are)");
  std::wstring dir, xuid;
  if (!folder(dir, xuid, true, "chapters.json not written")) return;
  if (fresh && GetFileAttributesW(dir.c_str()) != INVALID_FILE_ATTRIBUTES) {   // (a new game save: the old records aside)
    std::wstring aside = dir + L".old-" + stamp();
    if (!MoveFileExW(dir.c_str(), aside.c_str(), 0))
      return logf("chapters: chapters.json not written (a new save, and the old records could not be set aside: error %lu)",
                  (unsigned long)GetLastError());
    logf("chapters: a new game save: the old chapter records were set aside (.old-<date>)");
  }
  CreateDirectoryW(dir.c_str(), nullptr);
  std::wstring p = dir + L"\\chapters.json", tmp = p + L".tmp";
  if (g.bad_file && GetFileAttributesW(p.c_str()) != INVALID_FILE_ATTRIBUTES) {   // (unreadable: kept, never overwritten)
    std::wstring bad = p + L".bad-" + stamp();
    if (!MoveFileExW(p.c_str(), bad.c_str(), 0))
      return logf("chapters: chapters.json not written (the unreadable one could not be set aside: error %lu)", (unsigned long)GetLastError());
    logf("chapters: the unreadable chapters.json was set aside (.bad-<date>)");
  }
  g.bad_file = false;
  std::string text = to_json(t, xuid);
  HANDLE w = CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
  if (w == INVALID_HANDLE_VALUE) return logf("chapters: chapters.json not written (error %lu)", (unsigned long)GetLastError());
  DWORD put = 0;
  bool ok = WriteFile(w, text.data(), (DWORD)text.size(), &put, nullptr) && put == text.size() && FlushFileBuffers(w);
  CloseHandle(w);
  if (!ok || !MoveFileExW(tmp.c_str(), p.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
    DeleteFileW(tmp.c_str());
    return logf("chapters: chapters.json not written (error %lu)", (unsigned long)GetLastError());
  }
  logf("chapters: chapters.json written");
}
// the profile's chapters.json into t: 1 read, 0 none (t empty), -1 unreadable (t empty, the file set aside at the next
// write), -2 there but not opened (in use, no access, a cloud file offline: t empty, and no write until a later load
// reads it, so this start's records never replace the file's: CHAPTERS99_REVIEW_1208 "one soft spot")
static int read_file(Table& t) {
  reset(t);
  std::wstring dir, xuid;
  if (!folder(dir, xuid, false, "chapters.json not read")) return 0;
  std::wstring p = dir + L"\\chapters.json";
  HANDLE f = INVALID_HANDLE_VALUE;
  DWORD err = 0;
  for (int i = 0; i < 3; i++) {   // (a scanner or a sync holding it for a moment: a short retry)
    f = CreateFileW(p.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
    if (f != INVALID_HANDLE_VALUE) break;
    err = GetLastError();
    if (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND) return 0;
    Sleep(50);
  }
  if (f == INVALID_HANDLE_VALUE) {
    logf("chapters: chapters.json could not be opened (error %lu): no records this start, and it is not written over",
         err);
    return -2;
  }
  std::string s;
  char buf[8192];
  DWORD got = 0;
  while (ReadFile(f, buf, sizeof buf, &got, nullptr) && got && s.size() <= (1u << 20)) s.append(buf, got);
  CloseHandle(f);
  if (s.size() > (1u << 20) || !from_json(s.data(), s.size(), t)) {
    reset(t);
    logf("chapters: chapters.json can't be read: no records this start (it is set aside at the next save)");
    return -1;
  }
  return 1;
}

// music.json's text into m (cleared first): false when it isn't a music.json this proxy reads (m left empty). A slot
// whose cue name the Mod Loader could not have written is dropped (counted in *dropped), the rest kept.
static bool music_from_json(const char* s, size_t n, Music& m, int* dropped) {
  memset(m.name, 0, sizeof m.name), memset(m.key, 0, sizeof m.key);
  Json j{s, s + n};
  j.ws();
  if (j.p >= j.e || *j.p++ != '{') return false;
  bool format = false;
  for (;;) {
    std::string k;
    if (!j.str(k)) return false;
    j.ws();
    if (j.p >= j.e || *j.p++ != ':') return false;
    if (k == "format") {
      int64_t v;
      if (!j.num(v) || v != 1) return false;
      format = true;
    } else if (k == "chapters") {
      j.ws();
      if (j.p >= j.e || *j.p++ != '{') return false;
      j.ws();
      if (j.p < j.e && *j.p == '}') {
        j.p++;
      } else {
        for (;;) {
          std::string cn;
          if (!j.str(cn) || cn.empty() || cn.size() > 2) return false;
          int c = 0;
          for (char ch : cn) {
            if (ch < '0' || ch > '9') return false;
            c = c * 10 + (ch - '0');
          }
          if (!ours((uint32_t)c)) return false;
          j.ws();
          if (j.p >= j.e || *j.p++ != ':') return false;
          j.ws();
          if (j.p >= j.e || *j.p++ != '{') return false;
          j.ws();
          if (j.p < j.e && *j.p == '}') {
            j.p++;
          } else {
            for (;;) {
              std::string sk, cue;
              if (!j.str(sk)) return false;
              j.ws();
              if (j.p >= j.e || *j.p++ != ':') return false;
              int slot = sk == "stage" ? 0 : sk == "boss" ? 1 : sk == "extra" ? 2 : -1;
              if (slot < 0) {
                if (!j.skip()) return false;
              } else {
                if (!j.str(cue)) return false;
                if (!cue.empty() && !cue_ok(cue)) {
                  if (dropped) ++*dropped;
                } else {
                  memcpy(m.name[c - kFirst][slot], cue.c_str(), cue.size() + 1);
                  m.key[c - kFirst][slot] = cue_key(cue.c_str());
                }
              }
              j.ws();
              if (j.p < j.e && *j.p == ',') { j.p++; continue; }
              if (j.p < j.e && *j.p == '}') { j.p++; break; }
              return false;
            }
          }
          j.ws();
          if (j.p < j.e && *j.p == ',') { j.p++; continue; }
          if (j.p < j.e && *j.p == '}') { j.p++; break; }
          return false;
        }
      }
    } else if (!j.skip()) {
      return false;
    }
    j.ws();
    if (j.p < j.e && *j.p == ',') { j.p++; continue; }
    if (j.p < j.e && *j.p == '}') { j.p++; break; }
    return false;
  }
  j.ws();
  if (!(format && j.p == j.e)) {
    memset(m.name, 0, sizeof m.name), memset(m.key, 0, sizeof m.key);
    return false;
  }
  return true;
}
// <content root>\hodmods\_chapters\music.json into g_music (read only: the Mod Loader writes it while the game is off)
static void music_load() {
  Music m;   // (about 7 KB on the stack; published to g_music under its lock)
  int dropped = 0, picks = 0;
  bool ok = true, there = false;
  memset(&m, 0, sizeof m);
  std::wstring root;
  if (root_dir(root)) {
    std::wstring d = root + L"\\hodmods", d2 = d + L"\\_chapters", p = d2 + L"\\music.json";
    if (!not_link(d) || !not_link(d2) || !not_link(p)) {
      ok = false;
    } else {
      HANDLE f = CreateFileW(p.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
      if (f != INVALID_HANDLE_VALUE) {
        there = true;
        std::string s;
        char buf[8192];
        DWORD got = 0;
        while (ReadFile(f, buf, sizeof buf, &got, nullptr) && got && s.size() <= (1u << 20)) s.append(buf, got);
        CloseHandle(f);
        ok = s.size() <= (1u << 20) && music_from_json(s.data(), s.size(), m, &dropped);
      } else {
        DWORD e = GetLastError();
        ok = e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND;
        there = !ok;
      }
    }
  }
  if (!ok) memset(&m, 0, sizeof m);
  for (int i = 0; i < kCount; i++)
    for (int s = 0; s < 3; s++) picks += m.key[i][s] != 0;
  m.loaded = true;
  AcquireSRWLockExclusive(&g_music_lk);
  g_music = m;
  ReleaseSRWLockExclusive(&g_music_lk);
  if (!ok)
    logf("chapters: music.json can't be read: chapters above 32 play their levels' own music");
  else if (there)
    logf("chapters: music.json read: %d music pick%s for chapters above 32%s", picks, picks == 1 ? "" : "s",
         dropped ? " (some names dropped: not a cue name)" : "");
}

// ---- the save's points
// 8259E7B8(mgr, op, arg): a save job queued (op 2 = write): the records it will hold
static void save_request(const hub::Next& next, void* c, uint8_t* b) {
  if ((uint32_t)reg(c, 4) == 2) {
    AcquireSRWLockExclusive(&g.lk);
    ensure();
    g.requested = g.live;
    g.have_requested = true;
    ReleaseSRWLockExclusive(&g.lk);
  }
  next(c, b);
}
// 8259CC08: the game's write (the job pool's worker)
static void save_write(const hub::Next& next, void* c, uint8_t* b) {
  bool fresh = hubcore::rd(b, kSaveMgr + 0xE8) == 0;   // (a write with no save known makes a new save)
  AcquireSRWLockExclusive(&g_borrow);   // (no borrowed slot while the game copies its save)
  next(c, b);
  ReleaseSRWLockExclusive(&g_borrow);
  AcquireSRWLockExclusive(&g.lk);
  ensure();
  if (hubcore::rd(b, kSaveMgr + 0x20) != 0) {   // (failed: the snapshot goes; the next request takes a new one)
    g.have_requested = false;
    ReleaseSRWLockExclusive(&g.lk);
    return;
  }
  g.committed = g.have_requested ? g.requested : g.live;
  g.have_requested = false;
  Table snap = g.committed;
  write_file(snap, fresh);   // (under the lock: a load on another worker waits for it)
  ReleaseSRWLockExclusive(&g.lk);
}
// 8259CF98: the game's load (the worker): after a good one the file's records are the live ones
static void save_load(const hub::Next& next, void* c, uint8_t* b) {
  AcquireSRWLockExclusive(&g_borrow);   // (a restore never undoes the load)
  next(c, b);
  ReleaseSRWLockExclusive(&g_borrow);
  bool good = hubcore::rd(b, kSaveMgr + 0x20) == 0;
  AcquireSRWLockExclusive(&g.lk);
  ensure();
  int r = good ? read_file(g.committed) : (reset(g.committed), 0);
  g.bad_file = r == -1;
  g.no_write = r == -2;
  g.live = g.committed;
  g.have_requested = false;
  ReleaseSRWLockExclusive(&g.lk);
  int n = 0;
  for (const Rec& x : g.committed.r) n += x.cleared[0] || x.cleared[1] || x.hs[0] != kNoScore || x.hs[1] != kNoScore ||
                                         x.bt[0] != kNoTime || x.bt[1] != kNoTime;
  logf("chapters: the save was %s: %d chapter%s above 32 with records", good ? "loaded" : "not loaded", n, n == 1 ? "" : "s");
}
// 8247FE00: the title's constructor (it resets the save model): what was never written goes
static void title_made(const hub::Next& next, void* c, uint8_t* b) {
  AcquireSRWLockExclusive(&g.lk);
  ensure();
  g.live = g.committed;
  g.have_requested = false;
  ReleaseSRWLockExclusive(&g.lk);
  music_load();   // (the picks again: the Mod Loader may have changed them before this start)
  next(c, b);
}

}  // namespace chapters
