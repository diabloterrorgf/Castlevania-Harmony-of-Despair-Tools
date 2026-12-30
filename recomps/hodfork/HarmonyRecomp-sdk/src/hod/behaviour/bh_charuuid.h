// OpenHoD only: the behaviour engine's host characters keyed by UUID (HoD Tools docs/research/OPENHOD_CHAR_MODULES.md
// F5; row T-recomp-fork-uuid-char-modules). Not part of the vendored proxy copy (sync_behaviour.py never writes it).
//
// The vendored engine keys a host character by its seat 12-15 (`character <name> <seat> <template>`). On OpenHoD a
// character is its UUID, and src/hod/chars gives every installed one a run id for the session: 0x120 up, never with a
// low byte below 0x20, all below 0x10000 (docs/research/OPENHOD_UUID_CONTENT.md §4c.1). A UUID character's seat IS its
// run id, so any number of them have seats at once:
//   - `character <name> <uuid> <template>` (bh_loader.h, HOD_FORK_HOST block) declares one; it has no seat (0) until
//     its UUID has a run id;
//   - the seat lines (`character <name> <seat 12-15 | bench 17-31> <template>`) of old indexes keep working as on the
//     proxy (a table record no package declares by UUID keeps its stock id 12-15). Should a UUID character ever hold
//     one of those numbers (run ids start at 0x120), its seat line waits while it does, and gets its seat back after;
//   - a seat's place in the engine's per-seat arrays is its index (seat_ix): 0-3 for 12-15 as on the proxy, and the
//     next free one for each run id a loaded behaviour mod's character has, given when the sync first sees it and kept
//     for the session. The engine reaches both through bh_mod.h's seat_ok / seat_ix / seat_at / seat_count;
//   - a player's character id is its ctrl's binding (src/hod/chars/modules_game.cpp: the player constructor binds the
//     ctrl to the record's run id), before the vendored `li r3,N; blr` read: a template image is character-free, so
//     its id stub says nothing about which character plays it, and the char_id thunk (seat_of_id_vt) is never needed
//     for a UUID character (F4 answers ctrl vtable entries 143/144 in source);
//   - one template image can serve several seats, so what lives in the image (the voice cue and setState words of the
//     ctrl vtable) is decided per image (image_*), not per seat.
//
// Everything here is plain C++ on the engine's numbers (no engine or SDK headers), so src/hod/tests/test_charuuid.cpp
// runs it natively. bh_host.cpp sets the resolvers at boot.
#pragma once
#include <atomic>
#include <cstdint>
#include <cstring>

namespace charcmd {
struct Row;  // (proxy/hodproxy/behaviour/bh_charcommand.h)
}

namespace bhfork {

static const int kFirstSeat = 12, kSeats = 4;             // the seat lines' seats (indexes 0-3)
static const int kFirstRun = 0x120, kRunEnd = 0x10000;   // mod characters' run ids
static const int kSeatCap = kRunEnd;                     // (indexes: one per run id there can be, and the seat lines')

inline bool is_line_seat(int s) { return s >= kFirstSeat && s < kFirstSeat + kSeats; }
// A number a mod character's run id can be (§4c.1: a byte of it is never an official character's or a seat line's).
inline bool is_run(int r) { return r >= kFirstRun && r < kRunEnd && (r & 0xFF) >= 0x20; }

// ---- seat <-> index ----
// Entries are only ever added (by the sync, one thread at a time) and never change, so the lookups take no lock.
inline std::atomic<uint16_t> g_ix_of_run[kRunEnd];   // run id -> its index (0: none; indexes 0-3 are the seat lines')
inline std::atomic<uint16_t> g_run_at[kSeatCap];     // index -> its run id
inline std::atomic<int> g_seat_n{kSeats};            // the indexes in use

// A seat's index, -1: a number no seat has (a run id none of the loaded mods' characters had yet, or no run id).
inline int seat_ix(int s) {
  if (is_line_seat(s)) return s - kFirstSeat;
  if (!is_run(s)) return -1;
  int ix = g_ix_of_run[s].load(std::memory_order_acquire);
  return ix ? ix : -1;
}
inline int seat_at(int ix) {
  return ix < kSeats ? kFirstSeat + ix : (int)g_run_at[ix].load(std::memory_order_acquire);
}
inline int seat_count() { return g_seat_n.load(std::memory_order_acquire); }
// The index of run id `run`, given now if it has none yet (the sync only). -1: no run id, or nseats are in use.
inline int seat_take(int run, int nseats) {
  int ix = seat_ix(run);
  if (ix >= 0 || !is_run(run)) return ix;
  ix = g_seat_n.load(std::memory_order_relaxed);
  if (ix >= nseats || ix >= kSeatCap) return -1;
  g_run_at[ix].store((uint16_t)run, std::memory_order_release);
  g_ix_of_run[run].store((uint16_t)ix, std::memory_order_release);
  g_seat_n.store(ix + 1, std::memory_order_release);
  return ix;
}

// ---- the resolvers (bh_host.cpp: hod::chars; a test: its fakes) ----
// The run id of an installed character's UUID, -1: none. uuid: 36 characters, lower case.
inline int (*g_run_of_uuid)(const char* uuid) = nullptr;
// The run id a ctrl is bound to (the player constructor's record), -1: not bound.
inline int (*g_run_of_ctrl)(uint32_t ctrl) = nullptr;
// A number that changes whenever the run id -> UUID map changes (0: no resolver yet).
inline uint32_t (*g_run_generation)() = nullptr;
// Whether run id `run` is an installed non-official character's, whether or not
// any behaviour mod declares that character: the run id is that character in the game, not a seat line's.
inline bool (*g_uuid_at_run)(int run) = nullptr;
// Whether a number past 16 is a character of the game now (a mod character's run id).
inline bool (*g_char_known)(int id) = nullptr;
// The current character (GameData+0xFC1 is a byte: 0x20 while the character is a run id), and the guest address of a
// run id's 50 mastery words in its own save rows (0: it has no rows; ids 1-16 have the save model's, never asked).
inline uint32_t (*g_current)(uint8_t* base) = nullptr;
// Character Select's list as the menu shows it (chars/select.h): the table its cursor counts in, and a row's model
inline uint32_t (*g_select_table)(uint8_t* base, uint32_t menu) = nullptr;
inline uint32_t (*g_select_model)(uint8_t* base, uint32_t menu, uint32_t row) = nullptr;
inline uint32_t (*g_mastery_row)(int run) = nullptr;

// The capability bits (ctrl+528) the character with run id `run` adds and takes away: its mechanic groups' and its
// native_off groups' (charhost.h charhost_caps). src/hod/chars/modules_game.cpp answers ctrl vtable entries 264/265
// with them. nullptr: no engine.
inline void (*g_char_caps)(int run, uint32_t* set, uint32_t* clear) = nullptr;
// Whether one of the character's mechanic groups is at work in the player's state now, for the bits the exe asks of ctrl
// vtable entry 266 (bh_host.cpp, src/hod/chars/mech/active.h). nullptr: no engine.
inline bool (*g_char_active)(int run, uint8_t* base, uint32_t ctrl, uint32_t bits) = nullptr;
// The can_kick answer for a player's ctrl this update (0 / 1; -1: none, the module's own stands): bh_host.cpp's
// openhod_can_kick_answer, which the official modules' TryJumpKick ports ask by export. src/hod/chars/modules_game.cpp
// asks it for a template image's TryJumpKick (ctrl vtable entry 150; B-fork-template-dive-kick). nullptr: no engine.
inline int (*g_char_kick)(uint32_t ctrl) = nullptr;
// A ctrl's entry 112 is asked for a cast (kind, item index, item class; in the air): -1 no cast group of the character has the
// class, 0 refused (its donor is missing or doesn't cast it in the air), 1 another template casts it (charhost_cast.h).
inline int (*g_cast_ask)(uint8_t* base, uint32_t ctrl, uint32_t kind, uint32_t index, uint32_t cls, bool in_air) = nullptr;
// The typed commands (weapon skills, martial arts) the player behind a ctrl has from other templates, at most `max` rows;
// 0: none (charhost_mech.h charhost_commands). src/hod/chars/commands_game.cpp, the port of the game's command step.
inline int (*g_char_commands)(uint8_t* base, uint32_t ctrl, charcmd::Row* out, int max) = nullptr;
// The player destructor is about to take this ctrl down (charhost_cast.h: its casts' donors are forgotten).
inline void (*g_player_gone)(uint32_t ctrl) = nullptr;

// A run id that is a character now / one whose save rows can be read and written.
inline bool run_known(int64_t id) { return id > 16 && id < kRunEnd && g_char_known && g_char_known((int)id); }
inline bool run_has_rows(int64_t id) { return run_known(id) && g_mastery_row && g_mastery_row((int)id); }

// A UUID's text as the engine keeps it: 8-4-4-4-12 hex digits with '-', lower case, into out[37]. False: not one.
inline bool uuid_text(const char* s, size_t n, char out[37]) {
  if (n != 36) return false;
  for (size_t i = 0; i < 36; i++) {
    char c = s[i];
    if (i == 8 || i == 13 || i == 18 || i == 23) {
      if (c != '-') return false;
    } else if (c >= 'A' && c <= 'F') {
      c = (char)(c - 'A' + 'a');
    } else if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) {
      return false;
    }
    out[i] = c;
  }
  out[36] = 0;
  return true;
}

// ---- hod.mod_characters() (bh_sound.h, HOD_FORK_HOST block; T-recomp-fork-uuid-char-seatless T-10) ----
// The installed packages' characters on a template image (ids::DeclaredCharacters, module "template"): each one's
// UUID and its voice tag, "C" + chars::modules::Tag (its banks VX_C<TAG> / VXJ_C<TAG>, cues VX_C<TAG>_*), the tag
// hod.voice_language takes. Own-module characters stay refused (T-4) and have no such tag. The list is read at the
// ids Arm, which runs before the behaviour engine boots (harmonyrecomp_app.h), so a mod sees it while it loads.
struct ModCharacter {
  char uuid[37];   // lower case, 8-4-4-4-12
  char voice[16];  // "C1A2B3C4D"
};
// Fills at most max entries; returns how many there are in all (may be more than max). nullptr: none known.
inline size_t (*g_mod_characters)(ModCharacter* out, size_t max) = nullptr;

// A UUID character's voice tag, "C" + the UUID's first 8 hex digits in upper case (chars::modules::Tag), into out.
inline void voice_tag(const char* uuid, char out[10]) {
  out[0] = 'C';
  for (int i = 0; i < 8; i++) out[1 + i] = uuid[i] >= 'a' && uuid[i] <= 'f' ? (char)(uuid[i] - 'a' + 'A') : uuid[i];
  out[9] = 0;
}

// ---- claim scoping (bh_events.h ev_claims, HOD_FORK_HOST block) ----
// A mod with host characters has its claims reach only players of its seats. On OpenHoD such a mod can have no seat
// at all for a while (its UUID character has no run id, its seat line displaced): it is still scoped then (its claims,
// denials too, reach no player), where the proxy scoped on char_seats alone. A mod without characters stays global.
inline bool claims_scoped(int nchars) { return nchars > 0; }
// Mod `mod`'s claims miss this player: its character id unreadable (< 0), no seat, or another mod's seat. seat_mod:
// the mod index per seat index, nseats of them (the sync's answer).
inline bool claims_outside(const int* seat_mod, int nseats, int mod, int character) {
  int ix = seat_ix(character);
  return ix < 0 || ix >= nseats || seat_mod[ix] != mod;
}

// The seat a UUID character has now: its run id, else 0 (no seat: not installed, or an official id).
inline int seat_of_uuid(const char* uuid) {
  int r = g_run_of_uuid && uuid && uuid[0] ? g_run_of_uuid(uuid) : -1;
  return is_line_seat(r) || is_run(r) ? r : 0;
}

// A ctrl's character id through its binding (any run id), -2: not bound (the caller reads the id stub, as on the proxy).
inline int character_of_ctrl(uint32_t ctrl) {
  int r = g_run_of_ctrl && ctrl ? g_run_of_ctrl(ctrl) : -1;
  return r >= 0 ? r : -2;
}

// ---- the seat sync: the engine's characters' seats from the run ids (bh_loader.h char_uuid_sync marshals) ----
struct SyncChar {
  int mod;           // its mod's index (g_mods)
  const char* uuid;  // a UUID line's text; nullptr or "": a seat line
  int home;          // a seat line: the seat its line (or the roster's last swap) gave it; a UUID line: unused
  int seat;          // in: its seat now; out: its seat after the sync (0: none; a seat line may also be a bench id)
};
// Each UUID character takes the seat its run id gives (0: none). A seat line keeps its seat, or its home seat back,
// unless a UUID character holds that seat now (then 0 while it does): a mod's UUID character, or any working-set
// character g_uuid_at_run reports on that run id (one with no behaviour mod, e.g. another character on the seat
// line's template, must not play under the seat line's rules).
// (F3 follow-up: when legacy rows are adopted through legacy_seats.json, a seat line must instead apply only while
// the run id's UUID is the one legacy_seats.json gives that seat, and be displaced by any other.) A run id seen for the
// first time gets its index here (seat_take; nseats in use: no seat). seat_mod[nseats] (the mod index per seat index,
// -1 none) is rebuilt. Two UUID characters can't have one run id (each has its own). Returns how many characters'
// seats changed.
inline int sync_seats(SyncChar* cs, int n, int* seat_mod, int nseats) {
  int changed = 0;
  bool uuid_held[kSeats] = {};
  for (int k = 0; g_uuid_at_run && k < kSeats; k++) uuid_held[k] = g_uuid_at_run(kFirstSeat + k);
  for (int i = 0; i < n; i++) {
    if (!cs[i].uuid || !cs[i].uuid[0]) continue;
    int s = seat_of_uuid(cs[i].uuid);
    if (is_line_seat(s)) uuid_held[s - kFirstSeat] = true;
    else if (s && seat_take(s, nseats) < 0) s = 0;
    if (cs[i].seat != s) cs[i].seat = s, changed++;
  }
  for (int i = 0; i < n; i++) {
    if (cs[i].uuid && cs[i].uuid[0]) continue;
    bool home_seat = is_line_seat(cs[i].home);
    int s = cs[i].seat;
    if (is_line_seat(s) && uuid_held[s - kFirstSeat]) s = 0;   // (displaced)
    else if (!s && home_seat && !uuid_held[cs[i].home - kFirstSeat]) s = cs[i].home;    // (back home)
    if (cs[i].seat != s) cs[i].seat = s, changed++;
  }
  for (int k = 0; k < nseats && k < seat_count(); k++) seat_mod[k] = -1;   // (an index never given is nobody's)
  for (int i = 0; i < n; i++) {
    int ix = seat_ix(cs[i].seat);   // (-1: no seat, or a bench id)
    if (ix >= 0 && ix < nseats && seat_mod[ix] < 0) seat_mod[ix] = cs[i].mod;
  }
  return changed;
}

// The sync runs again when the run id map changed or the mods were (re)loaded: a cheap check for the engine's
// lookups (char_of_seat, p.character), which run every frame.
inline std::atomic<uint32_t> g_synced_gen{0};
inline std::atomic<bool> g_dirty{true};
inline std::atomic<int> g_uuid_chars{0};   // UUID characters loaded (0 with g_seat_lines 0: nothing to sync)
inline std::atomic<int> g_seat_lines{0};   // seat and bench lines loaded (a working-set character may displace one)
inline bool sync_due() {
  if (g_dirty.load(std::memory_order_acquire)) return true;
  if (!g_uuid_chars.load(std::memory_order_relaxed) && !g_seat_lines.load(std::memory_order_relaxed)) return false;
  uint32_t g = g_run_generation ? g_run_generation() : 0;
  return g != g_synced_gen.load(std::memory_order_acquire);
}

// ---- per image: seats whose clones share one template image (one ctrl vtable) ----
// n: the seat indexes in use; same(k): whether seat index k's clone is on the image of the seat asked for (its base and
// its template, charhost.h: a base another template's module had before is another image).
// The voice cue word is the image's: muted while any player of any seat on it is muted (muted(k)).
template <class Same, class Muted>
inline bool image_muted(int n, Same same, Muted muted) {
  for (int k = 0; k < n; k++)
    if (same(k) && muted(k)) return true;
  return false;
}
// The setState word's stock function, known by any seat on the image (stock(k); 0: none checked it yet); seat index
// ix's own first.
template <class Same, class Stock>
inline uint32_t image_stock(int n, int ix, Same same, Stock stock) {
  if (ix < 0) return 0;
  if (uint32_t own = stock(ix)) return own;
  for (int k = 0; k < n; k++)
    if (same(k))
      if (uint32_t s = stock(k)) return s;
  return 0;
}

}  // namespace bhfork
