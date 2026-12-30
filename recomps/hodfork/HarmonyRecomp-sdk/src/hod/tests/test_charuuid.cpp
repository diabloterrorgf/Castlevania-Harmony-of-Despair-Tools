// OpenHoD F5 offline test (T-recomp-fork-uuid-char-modules): the behaviour engine's host characters by UUID
// (behaviour/bh_charuuid.h, used by the vendored engine's HOD_FORK_HOST blocks). No game needed.
//   - `character <name> <uuid> <template>`: the UUID text check (36 characters, lower-cased) and that a seat token is
//     not one;
//   - two UUID characters on one template (simon) take the seats their run ids give (12, 13): each seat is its own
//     character's (distinct rules: the engine's char_of_seat finds each by its seat), and two players bound to them
//     answer distinct ids through their ctrls' bindings; an unbound ctrl falls back to the id stub (-2);
//   - old seat lines still work: a seat line keeps seat 14, a bench line keeps its bench id; a UUID character whose run
//     id is the seat line's seat takes it while it holds that id, and the seat line gets it back after;
//   - the sync is due only after a run id change or a (re)load;
//   - one image, several seats: the voice word muted while any seat on the image is muted; the setState stock function
//     known by any seat on the image; a seat on another image unaffected;
//   - review r1: a mod whose UUID character is not loaded (or whose seat line is displaced) keeps its claims to itself
//     (they reach no player), a mod without characters stays global; a working-set character no mod declares, on a
//     seat line's run id, displaces the seat line too (the line's rules don't follow another character);
//   - unlimited characters: 160 UUID characters of 40 mods on run ids from 0x120, a seat line on 12 beside them: each
//     its own seat and index, claims per mod, no match through an id's low byte, indexes stable over run id changes.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "../behaviour/bh_charuuid.h"

static int g_fail, g_pass;
#define CHECK(c, what)                               \
  do {                                               \
    if (c) {                                         \
      g_pass++;                                      \
    } else {                                         \
      g_fail++;                                      \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                \
  } while (0)

static std::map<std::string, int> g_runs;      // uuid -> run id (the roster)
static std::map<uint32_t, int> g_bound;        // ctrl -> run id (the player constructor's binding)
static uint32_t g_gen = 1;
static int run_of_uuid(const char* u) {
  auto it = g_runs.find(u);
  return it == g_runs.end() ? -1 : it->second;
}
static int run_of_ctrl(uint32_t c) {
  auto it = g_bound.find(c);
  return it == g_bound.end() ? -1 : it->second;
}
static uint32_t run_gen() { return g_gen; }
static bool uuid_at_run(int run) {   // (the roster: every character with a run id, a mod's or not)
  if (run < 12 || run > 15) return false;
  for (const auto& r : g_runs)
    if (r.second == run) return true;
  return false;
}

// The mod that player character c belongs to by the claim rule, -1 none; -2: more than one mod's claims reach it
static int claimed_by(const int* seat_mod, int nseats, int nmods, int c) {
  int by = -1;
  for (int m = 0; m < nmods; m++)
    if (!bhfork::claims_outside(seat_mod, nseats, m, c)) by = by == -1 ? m : -2;
  return by;
}

static const char* kA = "1a2b3c4d-0000-4000-8000-00000000000a";   // two characters on the simon template
static const char* kB = "5e6f7a8b-0000-4000-8000-00000000000b";
static const char* kC = "9c9c9c9c-0000-4000-8000-00000000000c";   // a third, on another template

// The run ids the roster gives: 0x120 up, never a low byte below 0x20
static int nth_run(int n) { return 0x100 * (1 + n / 0xE0) + 0x20 + n % 0xE0; }

static void unlimited() {
  const int kMods = 41, kPer = 4, kN = 160, kSeatN = 4 + kMods * kPer;   // (mods 0-39: 4 UUID characters; 40: seat line 12)
  std::vector<std::string> uuid(kN);
  g_runs.clear(), g_gen++;
  for (int i = 0; i < kN; i++) {
    char u[37];
    snprintf(u, sizeof u, "%08x-0000-4000-8000-%012x", 0xAB000000u + (unsigned)i, (unsigned)i);
    uuid[i] = u;
  }
  std::vector<bhfork::SyncChar> cs;
  for (int i = 0; i < kN; i++) cs.push_back({i / kPer, uuid[i].c_str(), 0, 0});
  cs.push_back({40, "", 12, 12});
  std::vector<int> sm(kSeatN, 77);
  auto sync = [&] { return bhfork::sync_seats(cs.data(), (int)cs.size(), sm.data(), kSeatN); };
  auto by = [&](int c) { return claimed_by(sm.data(), kSeatN, kMods, c); };
  sync();
  CHECK(by(nth_run(0)) == -1 && by(12) == 40 && bhfork::seat_count() == 4, "no run ids yet: the seat line only");

  // the first 100 characters have run ids, in an order that is not the mods'
  for (int i = 0; i < 100; i++) g_runs[uuid[(i * 37) % 100]] = nth_run(i);
  g_gen++;
  CHECK(sync() == 100 && bhfork::seat_count() == 104, "100 characters seated at once");
  std::set<int> seats, ixs;
  bool own = true, round = true, range = true;
  for (int i = 0; i < 100; i++) {
    int s = cs[i].seat, ix = bhfork::seat_ix(s);
    seats.insert(s), ixs.insert(ix);
    own = own && s == g_runs[uuid[i]] && by(s) == i / kPer && sm[ix] == i / kPer;
    round = round && bhfork::seat_at(ix) == s;
    range = range && ix >= 4 && ix < kSeatN;
  }
  CHECK(seats.size() == 100 && ixs.size() == 100 && range, "each its own seat and its own index past the seat lines'");
  CHECK(own, "a seat is the character's run id, and only its mod's claims reach it");
  CHECK(round, "seat_at is seat_ix's inverse");
  CHECK(cs[kN].seat == 12 && sm[0] == 40 && bhfork::seat_ix(12) == 0 && by(12) == 40, "the seat line keeps 12 beside them");
  CHECK(by(13) == -1 && by(1) == -1 && by(16) == -1 && by(-1) == -1, "no mod's: an empty seat, official ids, unreadable");
  CHECK(cs[100].seat == 0, "a character with no run id: no seat");

  // an id's low byte is never another seat: each run id below 0x1000 whose low byte a seated one has, not seated itself
  bool narrow = false;
  for (int r = 0; r < 0x1000; r++)
    if (!seats.count(r) && r != 12 && (by(r) != -1 || (bhfork::seat_ix(r) >= 4))) narrow = true;
  CHECK(!narrow, "no other number below 0x1000 reads as a seated character");
  CHECK(bhfork::seat_ix(0x20) == -1 && bhfork::seat_ix(0x220) == -1 && bhfork::seat_ix(0x10120) == -1,
        "0x120's low byte, 0x220 and 0x10120 are not 0x120");
  CHECK(!bhfork::is_run(0x10C) && !bhfork::is_run(0x21F) && !bhfork::is_run(0x11F) && !bhfork::is_run(0x10020) &&
            bhfork::is_run(0x120) && bhfork::is_run(0x1FF) && bhfork::is_run(0xFFFF),
        "run ids: 0x120 to 0xFFFF, no low byte below 0x20");

  // the rest get theirs (a new generation; past 0x1FF): every index given before stays
  std::map<int, int> before;
  for (int s : seats) before[s] = bhfork::seat_ix(s);
  for (int i = 100; i < kN; i++) g_runs[uuid[i]] = nth_run(i + 130);   // (from 0x226 up)
  g_gen++;
  CHECK(sync() == 60 && bhfork::seat_count() == 164, "60 more seated");
  bool stable = true;
  for (const auto& b : before) stable = stable && bhfork::seat_ix(b.first) == b.second;
  CHECK(stable, "the first 100 keep their indexes over the change");
  own = true;
  for (int i = 0; i < kN; i++) own = own && cs[i].seat == g_runs[uuid[i]] && by(cs[i].seat) == i / kPer;
  CHECK(own && by(12) == 40, "160 characters of 40 mods: each claim reaches its own mod's characters");
  CHECK(sync() == 0 && bhfork::seat_count() == 164, "a sync with nothing new changes nothing");

  // one goes and comes back with its run id: the same index; the mods' order of loading doesn't matter
  int gone = cs[5].seat, gone_ix = bhfork::seat_ix(gone);
  g_runs.erase(uuid[5]), g_gen++;
  CHECK(sync() == 1 && cs[5].seat == 0 && by(gone) == -1 && sm[gone_ix] == -1, "no run id now: no seat, no mod's claims there");
  g_runs[uuid[5]] = gone, g_gen++;
  CHECK(sync() == 1 && cs[5].seat == gone && bhfork::seat_ix(gone) == gone_ix && by(gone) == 1, "back: its own index");

  // every index in use: no seat, the others untouched
  g_runs["ffffffff-0000-4000-8000-0000000000ff"] = 0x900, g_gen++;
  CHECK(bhfork::seat_take(0x950, 164) == -1 && bhfork::seat_count() == 164, "all the indexes in use: none given");
  CHECK(bhfork::seat_take(0x905, kSeatN) == -1 && bhfork::seat_take(40, kSeatN) == -1, "not a run id: none given");

  // ctrl bindings: any run id as it is
  g_bound[0x40100000] = nth_run(0), g_bound[0x40100100] = 0xFFE0;
  CHECK(bhfork::character_of_ctrl(0x40100000) == 0x120 && bhfork::character_of_ctrl(0x40100100) == 0xFFE0,
        "a player's character id is its whole run id");

  // numbers a script may pass: the game's question past 16, and its rows
  CHECK(!bhfork::run_known(0x120) && !bhfork::run_has_rows(0x120), "no resolver: no run id is known");
  bhfork::g_char_known = [](int id) { return id == 0x120 || id == 0x121; };
  bhfork::g_mastery_row = [](int id) { return id == 0x120 ? 0x40200058u : 0u; };
  CHECK(bhfork::run_known(0x120) && bhfork::run_has_rows(0x120), "a mod character with its rows");
  CHECK(bhfork::run_known(0x121) && !bhfork::run_has_rows(0x121), "one without rows: no save reads or writes");
  CHECK(!bhfork::run_known(0x122) && !bhfork::run_known(17) && !bhfork::run_known(12) && !bhfork::run_known(0x100000120ll),
        "no character: refused (12 is not a question for it)");

  char tag[10];
  bhfork::voice_tag(kA, tag);
  CHECK(!strcmp(tag, "C1A2B3C4D"), "a UUID character's voice tag");
}

int main() {
  bhfork::g_run_of_uuid = &run_of_uuid;
  bhfork::g_run_of_ctrl = &run_of_ctrl;
  bhfork::g_run_generation = &run_gen;
  bhfork::g_uuid_at_run = &uuid_at_run;

  // ---- the line's second word
  char ut[37];
  CHECK(bhfork::uuid_text("1A2B3C4D-0000-4000-8000-00000000000A", 36, ut) && !strcmp(ut, kA), "uuid lower-cased");
  CHECK(!bhfork::uuid_text("12", 2, ut), "a seat token is no uuid");
  CHECK(!bhfork::uuid_text("1a2b3c4d00004000800000000000000a", 32, ut), "no dashes: refused");
  CHECK(!bhfork::uuid_text("1a2b3c4d-0000-4000-8000-00000000000g", 36, ut), "a non-hex digit: refused");
  CHECK(!bhfork::uuid_text("1a2b3c4d-0000-4000-8000_00000000000a", 36, ut), "a dash out of place: refused");

  // ---- the characters: mod 0 has A and B (UUID lines, simon), mod 1 an old seat line (14) and a bench line (17),
  //      mod 2 has C (UUID line)
  bhfork::SyncChar cs[] = {
      {0, kA, 0, 0}, {0, kB, 0, 0}, {1, "", 14, 14}, {1, nullptr, 17, 17}, {2, kC, 0, 0},
  };
  const int n = (int)(sizeof cs / sizeof cs[0]);
  int seat_mod[4];
  CHECK(bhfork::sync_due(), "the first sync is due (dirty at boot)");

  // nothing loaded yet: no UUID seats; the seat line keeps 14
  int ch = bhfork::sync_seats(cs, n, seat_mod, 4);
  CHECK(ch == 0 && cs[0].seat == 0 && cs[1].seat == 0 && cs[4].seat == 0, "no run ids: UUID characters have no seat");
  CHECK(cs[2].seat == 14 && cs[3].seat == 17, "seat line 14 and bench line 17 as written");
  CHECK(seat_mod[0] == -1 && seat_mod[1] == -1 && seat_mod[2] == 1 && seat_mod[3] == -1, "seat 14 is mod 1's");
  CHECK(claimed_by(seat_mod, 4, 3, 14) == 1 && claimed_by(seat_mod, 4, 3, 12) == -1, "mod 1's claims reach seat 14's players only");

  // the lobby loads A and B: run ids 12 and 13 (two players, one template image)
  g_runs[kA] = 12, g_runs[kB] = 13, g_gen++;
  bhfork::g_dirty.store(false), bhfork::g_uuid_chars.store(3), bhfork::g_synced_gen.store(1);
  CHECK(bhfork::sync_due(), "a run id change makes the sync due");
  ch = bhfork::sync_seats(cs, n, seat_mod, 4);
  bhfork::g_synced_gen.store(g_gen);
  CHECK(!bhfork::sync_due(), "synced: not due again until the next change");
  CHECK(ch == 2 && cs[0].seat == 12 && cs[1].seat == 13, "A sits on 12, B on 13");
  CHECK(cs[2].seat == 14 && cs[3].seat == 17, "the old seat and bench lines still work beside them");
  CHECK(seat_mod[0] == 0 && seat_mod[1] == 0 && seat_mod[2] == 1 && seat_mod[3] == -1, "seats 12, 13 are mod 0's");
  CHECK(claimed_by(seat_mod, 4, 3, 12) == 0 && claimed_by(seat_mod, 4, 3, 13) == 0 && claimed_by(seat_mod, 4, 3, 14) == 1,
        "each mod's claims reach its own seats");
  CHECK(cs[4].seat == 0, "C not loaded: no seat");
  // (the engine's char_of_seat: the character of seat s is the one whose seat is s: each player its own rules)
  auto char_at = [&](int s) {
    for (int i = 0; i < n; i++)
      if (cs[i].seat == s) return i;
    return -1;
  };
  CHECK(char_at(12) == 0 && char_at(13) == 1 && char_at(14) == 2 && char_at(15) == -1, "one character per seat");

  // two players on the one simon image: their ctrls are bound to their records' run ids
  const uint32_t ctrlA = 0x40001000, ctrlB = 0x40002000, ctrlOld = 0x40003000, ctrlBase = 0x40004000;
  g_bound[ctrlA] = 12, g_bound[ctrlB] = 13, g_bound[ctrlOld] = 14, g_bound[ctrlBase] = 1;
  CHECK(bhfork::character_of_ctrl(ctrlA) == 12 && bhfork::character_of_ctrl(ctrlB) == 13,
        "two players on one template image: distinct character ids");
  CHECK(bhfork::character_of_ctrl(ctrlOld) == 14, "the seat line's player: its seat");
  CHECK(bhfork::character_of_ctrl(ctrlBase) == 1, "an official character: its own id");
  CHECK(bhfork::character_of_ctrl(0x40009000) == -2 && bhfork::character_of_ctrl(0) == -2,
        "an unbound ctrl: the id stub answers (the proxy's read)");

  // ---- one image, several seats (seat indexes 0 and 1 and 4 on the simon image at 0x85700000; 2 its own module; 5 a
  //      character of another template whose module had that base before)
  const uint32_t bases[6] = {0x85700000, 0x85700000, 0x83400000, 0, 0x85700000, 0x85700000};
  const int tmpls[6] = {1, 1, 2, 0, 1, 3};
  auto same = [&](int ix) { return [&, ix](int k) { return bases[ix] && bases[k] == bases[ix] && tmpls[k] == tmpls[ix]; }; };
  bool muted[6] = {};
  auto is_muted = [&](int ix) { return bhfork::image_muted(6, same(ix), [&](int k) { return muted[k]; }); };
  muted[4] = true;
  CHECK(is_muted(0) && is_muted(1) && is_muted(4),
        "one muted: the shared voice word stays on the thunk for the others' updates too (the thunk asks per player)");
  CHECK(!is_muted(2) && !is_muted(3) && !is_muted(5), "another image, an unchecked seat, another template: not muted");
  muted[4] = false;
  CHECK(!is_muted(0), "none muted: the word goes back to stock");
  uint32_t stocks[6] = {0, 0, 0x8340B000, 0, 0x8571A000, 0x8571F000};
  auto stock = [&](int ix) { return bhfork::image_stock(6, ix, same(ix), [&](int k) { return stocks[k]; }); };
  CHECK(stock(0) == 0x8571A000 && stock(1) == 0x8571A000, "setState: the stock function another seat's set-up checked");
  CHECK(stock(2) == 0x8340B000 && stock(5) == 0x8571F000, "its own first");
  CHECK(stock(3) == 0 && bhfork::image_stock(6, -1, same(0), [&](int k) { return stocks[k]; }) == 0, "unchecked, no seat: none");

  // ---- the next lobby: B leaves, C takes run id 14 (the seat line's seat): C holds it, the seat line waits
  g_runs.erase(kB), g_runs[kC] = 14, g_gen++;
  CHECK(bhfork::sync_due(), "due after the change");
  ch = bhfork::sync_seats(cs, n, seat_mod, 4);
  CHECK(cs[0].seat == 12 && cs[1].seat == 0 && cs[4].seat == 14, "A stays on 12, B has none, C sits on 14");
  CHECK(cs[2].seat == 0 && cs[3].seat == 17, "the seat line leaves 14 while C holds it; the bench line stays");
  CHECK(seat_mod[0] == 0 && seat_mod[1] == -1 && seat_mod[2] == 2, "seat 14 is mod 2's now");
  CHECK(claimed_by(seat_mod, 4, 3, 12) == 0 && claimed_by(seat_mod, 4, 3, 14) == 2, "the claims follow");
  // C leaves: the seat line gets 14 back
  g_runs.erase(kC), g_gen++;
  ch = bhfork::sync_seats(cs, n, seat_mod, 4);
  CHECK(cs[4].seat == 0 && cs[2].seat == 14 && seat_mod[2] == 1, "seat line 14 back");
  // an official id for a UUID gives no seat
  g_runs[kB] = 3, g_gen++;
  bhfork::sync_seats(cs, n, seat_mod, 4);
  CHECK(cs[1].seat == 0, "an official id: no seat");
  // no resolver (the proxy's path never sets them): nothing seated by UUID, nothing bound
  bhfork::g_run_of_uuid = nullptr, bhfork::g_run_of_ctrl = nullptr, bhfork::g_uuid_at_run = nullptr;
  bhfork::sync_seats(cs, n, seat_mod, 4);
  CHECK(cs[0].seat == 0 && cs[2].seat == 14 && bhfork::character_of_ctrl(ctrlA) == -2, "no resolvers: seat lines only");

  // ---- review r1: claim scoping and mod-less working-set characters
  //      mod 0: an old seat line on 12; mod 1: UUID character A (not loaded); mod 2: no characters
  bhfork::g_run_of_uuid = &run_of_uuid, bhfork::g_run_of_ctrl = &run_of_ctrl, bhfork::g_uuid_at_run = &uuid_at_run;
  g_runs.clear(), g_gen++;
  bhfork::SyncChar rs[] = {{0, "", 12, 12}, {1, kA, 0, 0}};
  const int nr = 2, nchars[3] = {1, 1, 0};
  bhfork::sync_seats(rs, nr, seat_mod, 4);
  CHECK(rs[0].seat == 12 && rs[1].seat == 0 && seat_mod[0] == 0, "seat line on 12; A has no seat");
  // MAJOR 1: A's mod has a character but no seat: its claims (denials too) reach no player, not every player
  auto outside = [&](int mod, int c) { return bhfork::claims_outside(seat_mod, 4, mod, c); };
  CHECK(bhfork::claims_scoped(nchars[1]), "a mod whose UUID character is not loaded stays scoped");
  CHECK(outside(1, 12) && outside(1, 3) && outside(1, 13),
        "...and its claims reach no player (not the seat line's, not an official one, not another)");
  CHECK(outside(1, -1) && outside(0, -1), "an unreadable character id: outside (fail closed)");
  CHECK(!bhfork::claims_scoped(nchars[2]), "a mod without characters stays global");
  CHECK(bhfork::claims_scoped(nchars[0]) && !outside(0, 12) && outside(0, 13),
        "the seat line's mod: its claims reach seat 12's players only");
  // MAJOR 2: D, a character no behaviour mod declares (say another on the seat line's template), gets run id 12
  static const char* kD = "dddddddd-0000-4000-8000-00000000000d";
  bhfork::g_dirty.store(false), bhfork::g_uuid_chars.store(0), bhfork::g_seat_lines.store(1);
  bhfork::g_synced_gen.store(g_gen);
  CHECK(!bhfork::sync_due(), "seat lines loaded, synced: not due");
  g_runs[kD] = 12, g_gen++;
  CHECK(bhfork::sync_due(), "a seat line loaded and no UUID character: a run id change still makes the sync due");
  int rc = bhfork::sync_seats(rs, nr, seat_mod, 4);
  CHECK(rc == 1 && rs[0].seat == 0 && seat_mod[0] == -1, "D on run id 12 displaces the seat-12 line");
  CHECK(bhfork::claims_scoped(nchars[0]) && outside(0, 12),
        "...so the seat line's claims don't reach D's player (nor any other)");
  g_runs.erase(kD), g_gen++;
  bhfork::sync_seats(rs, nr, seat_mod, 4);
  CHECK(rs[0].seat == 12 && seat_mod[0] == 0, "D leaves: the seat line gets 12 back");
  bhfork::g_seat_lines.store(0), bhfork::g_dirty.store(false), bhfork::g_synced_gen.store(0);
  CHECK(!bhfork::sync_due(), "no characters at all: never due (the proxy's path)");

  unlimited();

  printf("charuuid: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
