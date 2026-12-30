// openhod: music zones in source (musiczones.h; HoD Tools LEVEL_EDITOR_FORK_SOURCE.md §2e). Checks:
// - the parser (good files, every kind of bad line, the limits) and the zone test (edges, overlap: the last wins);
// - CueKey and TrackOf against the generated sub_825992C0 and sub_82599228 (gen/musiczones.inc);
// - ZoneSwitchBody (the copy-port of sub_82599F08 with the zone's track) against the original called with slot 1
//   holding the same track: the same stores and calls, but +52 = 2;
// - the updater's copy-port (sub_825994D0) against the original for slots -1 / 0 / 1 in every state: bit-exact; and
//   for slot 2 the zone's track where the original with slot 1 holding it loads that;
// - StageTick on a fake stage: enter / stay / leave / enter another, overlap, not now, already playing, no such track,
//   another machine's player, a seat's new object, a new run.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "gen_harness.h"
#include "../musiczones.h"

namespace mz = hod::musiczones;
using gen_harness::GuestMem;

// ---- the functions the originals and the ports call: fakes that log their arguments and answer from a seed
struct Call {
  int id;
  u32 r3, r4, r5;
  bool operator==(const Call& o) const { return id == o.id && r3 == o.r3 && r4 == o.r4 && r5 == o.r5; }
};
static std::vector<Call> g_calls;
static u32 g_seed = 0;
static int g_ncall = 0;
static int g_answer[9] = {-1, -1, -1, -1, -1, -1, -1, -1, -1};  // (a fake's fixed answer by id; -1: from the seed)
static void Fake(PPCContext& ctx, int id) {
  g_calls.push_back(Call{id, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32});
  if (g_answer[id] >= 0) {
    g_ncall++;
    ctx.r3.u64 = static_cast<u32>(g_answer[id]);
    return;
  }
  ctx.r3.u64 = (g_seed >> ((id * 3 + g_ncall++) % 24)) & 1;  // (a different answer per call, the same in both runs)
}
#define FAKE(id, name) \
  extern "C" REX_FUNC(name) { Fake(ctx, id); }
FAKE(1, sub_825CCDE0)
FAKE(2, sub_825910F0)
FAKE(3, sub_825912B8)
FAKE(4, sub_82591728)
FAKE(5, sub_82591790)
FAKE(6, sub_82591818)
FAKE(7, sub_82591BF0)
FAKE(8, sub_82596E30)

#include "gen/musiczones.inc"

// the updater's copy-port (ports/musiczones_ports.cpp: a plain C function under HOD_PORT_TEST)
extern "C" REX_FUNC(sub_825994D0);

// ---- guest layout
constexpr u32 kImage = 0x82000000, kImageSize = 0xA00000;   // (the globals, constants and the jump table's bytes)
constexpr u32 kHeap = 0x40000000, kHeapSize = 0x40000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x20000, kSp = kStack + 0x18000;
constexpr u32 M = kHeap + 0x1000;                // the music manager
constexpr u32 kTracks = kHeap + 0x2000;          // its track vector (+12 / +16)
constexpr u32 kEntries = kHeap + 0x3000;         // the entries (0x80 each; +64 the bank name, an MSVC string)
constexpr u32 kMapHead = kHeap + 0x8000;         // the std::map's head node (+28)
constexpr u32 kNodes = kHeap + 0x8100;           // its nodes (0x20 each)
constexpr u32 kStrings = kHeap + 0xC000;         // cue names for the key test
constexpr u32 kStageMgr = kHeap + 0x10000, kStageEntries = kHeap + 0x10200, kStageNames = kHeap + 0x10400;
constexpr u32 kPlayers = kHeap + 0x11000, kHandles = kHeap + 0x11100;
constexpr u32 kEntMgr = kHeap + 0x12000, kEntTable = kHeap + 0x12100;
constexpr u32 kPlayerObj = kHeap + 0x20000;      // 6 player objects, 0x1000 each
constexpr int kNTracks = 24;

static void W32(GuestMem& g, u32 a, u32 v) { g.W32(a, v); }
static void WF(GuestMem& g, u32 a, float f) {
  u32 v;
  std::memcpy(&v, &f, 4);
  g.W32(a, v);
}
static void WStr(GuestMem& g, u32 a, const char* s) { std::memcpy(g.base() + a, s, std::strlen(s) + 1); }

static void MapAll(GuestMem& g) {
  g.Map(kImage, kImageSize);
  g.Map(kHeap, kHeapSize);
  g.Map(kStack, kStackSize);
}

// keys of the map, sorted with their track index (the map's node order)
struct KeyTrack {
  u32 key;
  u32 track;
};
static std::vector<KeyTrack> g_keys;

// builds a binary search tree of g_keys[lo, hi) at kNodes (node i at kNodes + 0x20 * i); the head when empty
static u32 Build(GuestMem& g, int lo, int hi) {
  if (lo >= hi) return kMapHead;
  const int mid = (lo + hi) / 2;
  const u32 n = kNodes + 0x20 * static_cast<u32>(mid);
  W32(g, n + 0, Build(g, lo, mid));
  W32(g, n + 8, Build(g, mid + 1, hi));
  W32(g, n + 12, g_keys[static_cast<size_t>(mid)].key);
  W32(g, n + 16, g_keys[static_cast<size_t>(mid)].track);
  g.W8(n + 21, 0);
  return n;
}

// The music manager, on (+80: the updater does nothing without it): state, +76, +68, +36, the slots and +52; the track
// vector and the map of g_keys
static void SetupManager(GuestMem& g, u32 state, i32 playing, i32 handle, u8 stop, i32 slot, i32 stage, i32 boss,
                         i32 extra) {
  std::memset(g.base() + kHeap, 0, 0x10000);
  W32(g, mz::kMusicManager, M);
  W32(g, M + 4, state);
  W32(g, M + 12, kTracks);
  W32(g, M + 16, kTracks + 4 * kNTracks);
  for (u32 i = 0; i < kNTracks; i++) {
    const u32 e = kEntries + 0x80 * i;
    W32(g, kTracks + 4 * i, e);
    char bank[16];
    std::snprintf(bank, sizeof bank, "bgm_bank%02u", i);
    WStr(g, e + 64 + 4, bank);  // (an MSVC std::string under 16 bytes: the text inline at +4, capacity 15 at +24)
    W32(g, e + 64 + 20, static_cast<u32>(std::strlen(bank)));
    W32(g, e + 64 + 24, 15);
  }
  W32(g, M + 24 + 4, kMapHead);
  g.W8(kMapHead + 21, 1);
  W32(g, kMapHead + 4, Build(g, 0, static_cast<int>(g_keys.size())));
  g.W8(M + 36, stop);
  W32(g, M + 40, static_cast<u32>(stage));
  W32(g, M + 44, static_cast<u32>(boss));
  W32(g, M + 48, static_cast<u32>(extra));
  W32(g, M + 52, static_cast<u32>(slot));
  W32(g, M + 68, static_cast<u32>(handle));
  W32(g, M + 76, static_cast<u32>(playing));
  g.W8(M + 80, 1);
}

static void ClearStack(GuestMem& g) { std::memset(g.base() + kStack, 0, kStackSize); }

// ---- the parser and the zone test
static std::string g_named;   // (the rows the parser left out, as it logs them)
static bool P(const std::string& text, mz::Table& t, std::string* why = nullptr) {
  char w[200] = {};
  g_named.clear();
  const bool ok = mz::Parse(text, t, w, sizeof w, [](const char* line) { g_named += std::string(line) + "\n"; });
  if (why) *why = w;
  return ok;
}

static void TestParse() {
  mz::Table t;
  EXPECT(P("musiczones 1\nstage31_99 256 192 512 384 BGM_DLC01_05\nstage31_99 0 0 16 16 A\nstage32_00 10 20 30 40 "
           "B_2\n",
           t),
         "a good file");
  EXPECT(t.stages.size() == 2 && t.zones() == 3, "two stages, three zones");
  const auto* z = t.find("stage31_99");
  EXPECT(z && z->size() == 2 && (*z)[0].x0 == 256 && (*z)[0].y0 == 192 && (*z)[0].x1 == 768 && (*z)[0].y1 == 576 &&
             (*z)[0].cue == "BGM_DLC01_05" && (*z)[1].cue == "A",
         "the first stage's zones in order, as [x, x + w) x [y, y + h)");
  EXPECT(!t.find("stage00_00"), "no zones elsewhere");
  EXPECT(P("musiczones 1\r\n\r\nstage-1.a 1 2 3 4 c\r\n", t) && t.zones() == 1, "CRLF, blank lines, - and . in names");
  EXPECT(P("musiczones 1\n", t) && t.stages.empty(), "header only");
  std::string why;
  EXPECT(!P("", t, &why) && why.find("musiczones 1") != std::string::npos, "an empty file is refused");
  const char* bad[] = {
      "musiczones 1\ns 1 1 1 c\n",               // five words
      "musiczones 1\ns 1 1 1 1 c d\n",           // seven words
      "musiczones 1\ns  1 1 1 1 c\n",            // two spaces
      "musiczones 1\ns 1 1 1 1 c \n",            // a trailing space
      "musiczones 1\ns -1 1 1 1 c\n",            // a sign
      "musiczones 1\ns 1.5 1 1 1 c\n",           // not whole
      "musiczones 1\ns 1 1 0 1 c\n",             // no width
      "musiczones 1\ns 1 1 1 0 c\n",             // no height
      "musiczones 1\ns 65536 1 1 1 c\n",         // x past the stage
      "musiczones 1\ns 65000 1 537 1 c\n",       // x + w past the stage
      "musiczones 1\ns 1 65000 1 537 c\n",       // y + h past the stage
      "musiczones 1\ns 1 1 1 1 BGM-1\n",         // a cue with -
      "musiczones 1\ns 1 1 1 1 ABCDEFGHIJKLMNOPQRSTUVWXYZ012345\n",  // a 32-character cue
      "musiczones 1\nstage/1 1 1 1 1 c\n",       // a bad stage name
  };
  for (const char* b : bad) {
    mz::Table u;
    EXPECT(P(std::string(b) + "good 1 2 3 4 c\n", u) && u.zones() == 1 && u.find("good") &&
               g_named.find("line 2 left out: ") != std::string::npos,
           "a bad line is named and left out alone: %s", b);
  }
  {
    mz::Table u;
    u.stages["x"];
    EXPECT(!P("stagetime 1\ns 1 1 1 1 c\n", u) && u.stages.empty(), "another file: refused, the table left empty");
    EXPECT(P("musiczones 1\na 1 1 1 1 c\nb 1 1 1 1 c\na 2 2 2 2 d\n", u) && u.find("a")->size() == 2 &&
               (*u.find("a"))[1].cue == "d" && g_named.empty(),
           "a stage's zones apart: one list in the file's order");
  }
  EXPECT(P("musiczones 1\ns 16383 16383 1 1 c\n", t), "the last pixel");
  EXPECT(P("musiczones 1\ns 0 0 65536 65536 c\n", t), "the whole stage");
  {   // (100 chapters of 99 stages; one stage past the 1024 zones and the file past the 4 MB a build before held)
    std::string many = "musiczones 1\n";
    for (int ch = 100; ch < 200; ch++)
      for (int st = 0; st < 99; st++)
        for (int i = 0; i < (ch == 150 && st == 7 ? 5000 : 20); i++)
          many += "stage" + std::to_string(ch) + "_" + std::to_string(st) + " " + std::to_string(i) + " 1 1 1 BGM_A\n";
    EXPECT(many.size() > (4u << 20) && P(many, t) && t.stages.size() == 9900 && t.zones() == 9899 * 20 + 5000 &&
               t.find("stage150_7")->size() == 5000 && t.find("stage199_98")->back().x0 == 19 && g_named.empty(),
           "every zone of 100 chapters");
  }

  // the zone test (music_zones.lua zone_at: r >= x0 and l < x1, b >= y0 and t < y1; the last listed first)
  std::vector<mz::Zone> zs = {{100, 100, 150, 150, "A"}, {300, 100, 350, 150, "B"}, {320, 100, 400, 150, "C"}};
  EXPECT(mz::ZoneAt(zs, 50, 110, 99.5, 120) == -1, "left of A");
  EXPECT(mz::ZoneAt(zs, 50, 110, 100, 120) == 0, "the box's right edge on A's left edge: in");
  EXPECT(mz::ZoneAt(zs, 150, 110, 160, 120) == -1, "the box's left edge on A's right edge (exclusive): out");
  EXPECT(mz::ZoneAt(zs, 149.9, 110, 160, 120) == 0, "just inside A's right edge");
  EXPECT(mz::ZoneAt(zs, 110, 60, 120, 100) == 0, "the feet on A's top edge: in");
  EXPECT(mz::ZoneAt(zs, 110, 150, 120, 170) == -1, "the head on A's bottom edge: out");
  EXPECT(mz::ZoneAt(zs, 120, 120, 130, 130) == 0, "inside A");
  EXPECT(mz::ZoneAt(zs, 305, 110, 310, 120) == 1, "B only");
  EXPECT(mz::ZoneAt(zs, 325, 110, 330, 120) == 2, "B and C overlap: C, listed last");
  EXPECT(mz::ZoneAt(zs, 140, 110, 310, 120) == 1, "a wide body touching A and B: B, listed after A");
  EXPECT(mz::ZoneAt({}, 0, 0, 10, 10) == -1, "no zones");
}

// ---- the key and the track lookup against the originals
static void TestLookups(GuestMem& g) {
  // the key, against sub_825992C0 (+ sub_825BFF28) on 2000 strings
  int bad = 0;
  u32 rng = 12345;
  for (int i = 0; i < 2000 && bad < 5; i++) {
    char s[40];
    const int n = i < 2 ? i : 1 + static_cast<int>((rng = rng * 1103515245u + 12345u) >> 16) % 31;
    for (int k = 0; k < n; k++) s[k] = static_cast<char>(1 + ((rng = rng * 1103515245u + 12345u) >> 16) % 255);
    s[n] = 0;
    WStr(g, kStrings, s);
    PPCContext c = gen_harness::NewContext(kSp);
    c.r3.u64 = kStrings;
    gen_sub_825992C0(c, g.base());
    if (c.r3.u32 != mz::CueKey(s)) ++bad, std::printf("key of a %d-byte name: %08X vs %08X\n", n, c.r3.u32, mz::CueKey(s));
  }
  EXPECT(!bad, "CueKey is the game's key");
  {
    PPCContext c = gen_harness::NewContext(kSp);
    c.r3.u64 = 0;
    gen_sub_825992C0(c, g.base());
    EXPECT(c.r3.u32 == 0 && mz::CueKey(nullptr) == 0 && mz::CueKey("") == 0, "a null or empty name is 0");
  }
  // the lookup, against sub_82599228, on maps of 0, 1, 2 and 23 keys: every key, keys between and around them
  for (int size : {0, 1, 2, 23}) {
    g_keys.clear();
    // (from below to above 0x80000000: the game's compare is unsigned)
    for (int i = 0; i < size; i++) g_keys.push_back({0x01000000u + 0x0B000000u * static_cast<u32>(i), static_cast<u32>(i)});
    SetupManager(g, 2, -1, -1, 0, -1, 0, 0, 0);
    std::vector<u32> probes = {0, 1, 0xFFFFFFFFu};
    for (const auto& k : g_keys) probes.insert(probes.end(), {k.key, k.key - 1, k.key + 1});
    for (u32 key : probes) {
      PPCContext c = gen_harness::NewContext(kSp);
      c.r3.u64 = key;
      gen_sub_82599228(c, g.base());
      EXPECT(static_cast<i32>(c.r3.u32) == mz::TrackOf(g.base(), M, key), "TrackOf(%08X) in a map of %d", key, size);
    }
  }
  // no manager: -1 (the original's own test of [0x8291D9D0])
  W32(g, mz::kMusicManager, 0);
  PPCContext c = gen_harness::NewContext(kSp);
  c.r3.u64 = 0x01000000u;
  gen_sub_82599228(c, g.base());
  EXPECT(static_cast<i32>(c.r3.u32) == -1 && mz::TrackOf(g.base(), 0, 0x01000000u) == -1, "no manager: -1");
}

// runs fn on g from a fresh context: the context after it and its calls
template <typename F>
static std::vector<Call> Run(GuestMem& g, F fn, u32 r3, u32 seed, PPCContext* out = nullptr) {
  g_calls.clear();
  g_seed = seed, g_ncall = 0;
  ClearStack(g);
  PPCContext c = gen_harness::NewContext(kSp);
  c.r3.u64 = r3;
  fn(c, g.base());
  if (out) *out = c;
  return g_calls;
}

// ---- the switch: the copy-port with the zone's track vs the original with slot 1 holding it
static void TestSwitch(GuestMem& a, GuestMem& b) {
  int n = 0;
  for (u32 state = 0; state <= 7; state++)
    for (i32 playing : {-1, 5, 9})
      for (i32 handle : {-1, 77})
        for (i32 track : {-1, 5, 9}) {
          // original: slot 1 (+48) holds the track
          SetupManager(a, state, playing, handle, 0, 0, 3, 4, track);
          const auto ca = Run(a, gen_sub_82599F08, 1, 0);
          // port: the stage's slots untouched, the zone's track
          SetupManager(b, state, playing, handle, 0, 0, 3, 4, 6);
          mz::SetSwitchTrackForTest(static_cast<u32>(track));  // (StageTick sets it just before its call)
          const auto cb = Run(b, [](PPCContext& c, u8* base) { mz::ZoneSwitchBody(c, base); }, 2, 0);
          // the same calls; the same manager but +52 (1 vs 2) and +48 (the borrowed track vs the stage's own 6)
          EXPECT(ca == cb, "switch calls (state %u, playing %d, handle %d, track %d)", state, playing, handle, track);
          const bool acted = (state == 2 || state == 5) && track >= 0;
          EXPECT(a.R32(M + 52) == (acted ? 1u : 0u) && b.R32(M + 52) == (acted ? 2u : 0u),
                 "+52 (state %u, track %d): %u / %u", state, track, a.R32(M + 52), b.R32(M + 52));
          EXPECT(a.R32(M + 4) == b.R32(M + 4) && a.R32(M + 76) == b.R32(M + 76) && a.R32(M + 68) == b.R32(M + 68),
                 "the manager's state (state %u, track %d)", state, track);
          EXPECT(b.R32(M + 40) == 3 && b.R32(M + 44) == 4 && b.R32(M + 48) == 6, "the stage's slots untouched");
          W32(a, M + 52, 0), W32(b, M + 52, 0), W32(a, M + 48, 0), W32(b, M + 48, 0);
          EXPECT(!GuestMem::FirstDiff(a, b, kHeap, kHeapSize), "the rest of the heap (state %u, track %d)", state, track);
          EXPECT(!GuestMem::FirstDiff(a, b, kStack, kStackSize), "the stack (state %u, track %d)", state, track);
          ++n;
        }
  std::printf("switch: %d cases\n", n);
}

// ---- the updater: bit-exact for slots -1 / 0 / 1; slot 2 the zone's track
static void TestUpdater(GuestMem& a, GuestMem& b) {
  int n = 0;
  u32 moved = 0;        // (bit s: state s went on to another state in some case)
  bool slots[3] = {};   // (slot - 1: its track became +76 in some case)
  for (u32 state = 0; state <= 16; state++)
    for (i32 slot : {-1, 0, 1})
      for (i32 handle : {-1, 77})
        for (u8 stop : {0, 1})
          for (u32 jingle : {0u, 1u, 2u, 3u, 4u})  // (+56 and +60: which jingle states 7, 8, 11 and 12 play)
            for (u32 seed : {0u, 0xFFFFFFu, 0x5A5A5Au, 0xA5A5A5u, 0x123456u}) {
              for (GuestMem* g : {&a, &b}) {
                SetupManager(*g, state, 6, handle, stop, slot, 3, 4, 5);
                W32(*g, M + 56, jingle), W32(*g, M + 60, jingle);
              }
              mz::SetSwitchTrackForTest(7);  // (a zone switch earlier: the stock slots still read the game's values)
              PPCContext xa, xb;
              const auto ca = Run(a, gen_sub_825994D0, 0, seed, &xa);
              const auto cb = Run(b, sub_825994D0, 0, seed, &xb);
              EXPECT(!ca.empty() && ca == cb, "updater calls (state %u, slot %d, handle %d, stop %u, +56 %u, seed %06X)",
                     state, slot, handle, stop, jingle, seed);
              const u32 d = GuestMem::FirstDiff(a, b, kHeap, kHeapSize) | GuestMem::FirstDiff(a, b, kStack, kStackSize);
              EXPECT(!d, "updater memory at %08X (state %u, slot %d, handle %d, stop %u, +56 %u, seed %06X)", d, state,
                     slot, handle, stop, jingle, seed);
              EXPECT(xa.r3.u64 == xb.r3.u64 && xa.r31.u64 == xb.r31.u64 && xa.r1.u64 == xb.r1.u64, "updater registers");
              if (a.R32(M + 4) != state) moved |= 1u << state;
              if (state == 3 && a.R32(M + 76) == 4u + static_cast<u32>(slot)) slots[slot + 1] = true;
              ++n;
            }
  // the cases ran the whole updater: every state it handles (1, 3-9, 11-13) went on, every slot's track was taken
  EXPECT(moved == 0x3BFAu, "the states that went on: %04X", moved);
  EXPECT(slots[0] && slots[1] && slots[2], "every slot's track was taken");
  // off (+80 0): nothing
  for (GuestMem* g : {&a, &b}) SetupManager(*g, 3, 6, 77, 0, 1, 3, 4, 5), g->W8(M + 80, 0);
  EXPECT(Run(a, gen_sub_825994D0, 0, 0).empty() && Run(b, sub_825994D0, 0, 0).empty(), "the manager off: no calls");
  EXPECT(!GuestMem::FirstDiff(a, b, kHeap, kHeapSize) && b.R32(M + 4) == 3, "the manager off: nothing written");
  // slot 2 (a zone switch): the original with slot 1 holding the track loads what the port loads for slot 2
  for (i32 handle : {-1, 77})
    for (u32 seed : {0u, 0xFFFFFFu, 0x5A5A5Au, 0xA5A5A5u})
      for (i32 track : {9, -1}) {
        SetupManager(a, 3, 3, handle, 0, 1, 3, 4, track);
        SetupManager(b, 3, 3, handle, 0, 2, 3, 4, 5);
        mz::SetSwitchTrackForTest(static_cast<u32>(track));
        const auto ca = Run(a, gen_sub_825994D0, 0, seed);
        const auto cb = Run(b, sub_825994D0, 0, seed);
        EXPECT(ca == cb, "slot 2 calls (handle %d, seed %06X, track %d)", handle, seed, track);
        EXPECT(a.R32(M + 76) == b.R32(M + 76) && a.R32(M + 4) == b.R32(M + 4), "slot 2: +76 %d / %d, state %u / %u",
               static_cast<i32>(a.R32(M + 76)), static_cast<i32>(b.R32(M + 76)), a.R32(M + 4), b.R32(M + 4));
        if (handle < 0) EXPECT(static_cast<i32>(b.R32(M + 76)) == track, "slot 2: track %d taken", track);
        EXPECT(b.R32(M + 48) == 5 && b.R32(M + 40) == 3 && b.R32(M + 44) == 4, "slot 2: the stage's slots untouched");
        W32(a, M + 52, 0), W32(b, M + 52, 0), W32(a, M + 48, 0), W32(b, M + 48, 0);
        EXPECT(!GuestMem::FirstDiff(a, b, kHeap, kHeapSize), "slot 2: the rest of the heap");
        ++n;
      }
  std::printf("updater: %d cases\n", n);
}

// ---- StageTick on a fake stage
static void SetStage(GuestMem& g, const char* name) {
  W32(g, 0x8291D9C8, kStageMgr);
  W32(g, kStageMgr + 12, 0);
  W32(g, kStageMgr + 0xCC, kStageEntries);
  W32(g, kStageMgr + 0xD0, kStageEntries + 4);
  W32(g, kStageEntries, kStageEntries + 0x40);
  W32(g, kStageEntries + 0x40 + 0x10, kStageNames);
  WStr(g, kStageNames, name);
}
// seat s holds object obj (0: empty), a player (kind 2), local or not, its box at l, t, r, b (position + edges)
static void SetPlayer(GuestMem& g, int s, int obj_no, bool local, float l, float t, float r, float b) {
  W32(g, 0x8291D968, kPlayers);
  W32(g, kPlayers + 0x14, kHandles);
  W32(g, 0x8291D9F0, kEntMgr);
  W32(g, kEntMgr + 0xAC, kEntTable);
  W32(g, kEntMgr + 0xB0, kEntTable + 16 * 16);
  const u32 handle = 0x00010000u + static_cast<u32>(s + 1);
  if (!obj_no) {
    W32(g, kHandles + 4 * static_cast<u32>(s), 0);
    return;
  }
  const u32 o = kPlayerObj + 0x1000 * static_cast<u32>(obj_no - 1);
  W32(g, kHandles + 4 * static_cast<u32>(s), handle);
  W32(g, kEntTable + 16 * (handle & 0xFFFF), handle);
  W32(g, kEntTable + 16 * (handle & 0xFFFF) + 4, o);
  W32(g, o + 8, 2);
  W32(g, o + 0x930, local ? 1 : 0);
  const float px = (l + r) / 2, py = b;
  WF(g, o + 0x8D4, px), WF(g, o + 0x8D8, py);
  WF(g, o + 0x980, l - px), WF(g, o + 0x984, t - py), WF(g, o + 0x988, r - px), WF(g, o + 0x98C, 0);
}

static int FadeCalls() {
  int n = 0;
  for (const auto& c : g_calls) n += c.id == 1;
  return n;
}
static void Tick(GuestMem& g) {
  g_calls.clear();
  g_seed = 0, g_ncall = 0;
  PPCContext c = gen_harness::NewContext(kSp);
  c.r3.u64 = 0x1234, c.r26.u64 = 0x5678;
  const PPCContext before = c;
  mz::StageTick(c, g.base());
  EXPECT(c.r3.u64 == before.r3.u64 && c.r26.u64 == before.r26.u64 && c.r1.u64 == before.r1.u64 && c.lr == before.lr,
         "StageTick keeps the caller's registers");
}
// the music manager as the stage plays: state, +76; the cues A-D are tracks 10-13 (E is not in the game)
static void Music(GuestMem& g, u32 state, i32 playing) {
  W32(g, M + 4, state);
  W32(g, M + 76, static_cast<u32>(playing));
  W32(g, M + 52, 0);
}

static void TestTick(GuestMem& g) {
  g_keys.clear();
  for (const char* cue : {"CUE_A", "CUE_B", "CUE_C", "CUE_D"}) g_keys.push_back({mz::CueKey(cue), 0});
  std::sort(g_keys.begin(), g_keys.end(), [](const KeyTrack& x, const KeyTrack& y) { return x.key < y.key; });
  for (auto& k : g_keys)
    k.track = k.key == mz::CueKey("CUE_A") ? 10 : k.key == mz::CueKey("CUE_B") ? 11 : k.key == mz::CueKey("CUE_C") ? 12 : 13;
  SetupManager(g, 2, 7, 77, 0, 0, 7, 8, 9);
  std::memset(g.base() + kHeap + 0x10000, 0, kHeapSize - 0x10000);
  SetStage(g, "stage31_99");
  mz::Table t;
  EXPECT(P("musiczones 1\nstage31_99 100 100 50 50 CUE_A\nstage31_99 300 100 50 50 CUE_B\n"
           "stage31_99 320 100 80 50 CUE_C\nstage31_99 500 100 50 50 CUE_E\nstage32_00 100 100 50 50 CUE_D\n",
           t),
         "the tick's table");
  mz::SetTableForTest(&t);
  EXPECT(mz::On(), "on with a table");

  SetPlayer(g, 0, 1, true, 20, 110, 40, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 2 && !FadeCalls(), "outside every zone: nothing");
  SetPlayer(g, 0, 1, true, 90, 110, 110, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 3 && g.R32(M + 52) == 2 && FadeCalls() == 1, "into A: the switch (state 3, slot 2, a fade)");
  EXPECT(mz::SlotTrack(2, 0) == 10 && mz::SwitchTrack() == 10 && mz::SlotTrack(1, 9) == 9 && mz::SlotTrack(0xFFFFFFFFu, 7) == 7,
         "slot 2 answers A's track; the stage's slots their own");
  EXPECT(g.R32(M + 40) == 7 && g.R32(M + 44) == 8 && g.R32(M + 48) == 9, "the stage's slots untouched");
  // the updater takes it: state 3 with the old cue ended (sub_82591BF0 0) loads track 10's bank, +76 = 10, and waits in
  // state 4 while the bank loads (sub_82591728 1)
  {
    g_answer[7] = 0, g_answer[4] = 1;
    std::vector<Call> calls = Run(g, sub_825994D0, 0, 0);
    g_answer[7] = g_answer[4] = -1;
    EXPECT(g.R32(M + 76) == 10 && g.R32(M + 4) == 4, "the updater took A's track (+76 %d, state %u)",
           static_cast<i32>(g.R32(M + 76)), g.R32(M + 4));
    bool bank = false;
    for (const auto& c : calls) bank |= c.id == 3 && c.r3 == kEntries + 0x80 * 10 + 64 + 4;
    EXPECT(bank, "the bank of track 10 loaded");
  }
  Music(g, 5, 10);
  Tick(g);
  EXPECT(g.R32(M + 4) == 5 && !FadeCalls(), "standing in A: nothing");
  SetPlayer(g, 0, 1, true, 20, 110, 40, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 5 && !FadeCalls(), "out of A: the music stays");
  SetPlayer(g, 0, 1, true, 90, 110, 110, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 5 && !FadeCalls(), "back into A, its track playing: nothing restarts");
  // into the B / C overlap: C (listed last)
  SetPlayer(g, 0, 1, true, 330, 110, 340, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 3 && mz::SwitchTrack() == 12, "into B and C: C's track (%u)", mz::SwitchTrack());
  // not now: a switch under way; then taken
  Music(g, 4, 12);
  SetPlayer(g, 0, 1, true, 305, 110, 310, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 4 && !FadeCalls(), "into B while loading: not now");
  Tick(g);
  EXPECT(g.R32(M + 4) == 4 && !FadeCalls(), "still not now");
  Music(g, 5, 12);
  Tick(g);
  EXPECT(g.R32(M + 4) == 3 && mz::SwitchTrack() == 11, "then taken: B's track");
  // the intro (state 2, +76 -1): not now
  Music(g, 2, -1);
  SetPlayer(g, 0, 1, true, 90, 110, 110, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 2 && !FadeCalls(), "the intro: not now");
  Music(g, 2, 7);
  Tick(g);
  EXPECT(g.R32(M + 4) == 3 && mz::SwitchTrack() == 10, "the stage's own music begun: A switches");
  // no such track: dropped, nothing asked again
  Music(g, 5, 10);
  SetPlayer(g, 0, 1, true, 510, 110, 520, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 5 && !FadeCalls(), "a cue the game doesn't have: nothing");
  {   // (the cue's key in the map now: an ask still pending would switch)
    std::vector<KeyTrack> keep = g_keys;
    for (auto& k : g_keys)
      if (k.key == mz::CueKey("CUE_D")) k.key = mz::CueKey("CUE_E");
    std::sort(g_keys.begin(), g_keys.end(), [](const KeyTrack& x, const KeyTrack& y) { return x.key < y.key; });
    W32(g, kMapHead + 4, Build(g, 0, static_cast<int>(g_keys.size())));
    EXPECT(mz::TrackOf(g.base(), M, mz::CueKey("CUE_E")) == 13, "E in the map now");
    Music(g, 5, 10);
    Tick(g);
    EXPECT(g.R32(M + 4) == 5 && !FadeCalls(), "and not asked again");
    g_keys = keep;
    W32(g, kMapHead + 4, Build(g, 0, static_cast<int>(g_keys.size())));
  }
  // another machine's player: never
  SetPlayer(g, 0, 0, true, 0, 0, 0, 0);
  SetPlayer(g, 1, 2, false, 330, 110, 340, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 5 && !FadeCalls(), "another machine's player in C: nothing");
  // a second local player: the last one to enter picks
  SetPlayer(g, 1, 0, true, 0, 0, 0, 0);
  SetPlayer(g, 2, 3, true, 305, 110, 310, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 3 && mz::SwitchTrack() == 11, "a second seat into B");
  // a seat's new object (a player re-made) in the same zone: entered again
  Music(g, 5, 11);
  SetPlayer(g, 2, 4, true, 305, 110, 310, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 5, "a new object in B whose track plays: nothing (already playing)");
  Music(g, 5, 12);
  SetPlayer(g, 2, 5, true, 305, 110, 310, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 3 && mz::SwitchTrack() == 11, "a new object in B: entered again");
  // a new run (the stage enter): standing in B again counts as entering
  Music(g, 5, 12);
  Tick(g);
  EXPECT(g.R32(M + 4) == 5, "standing in B: nothing");
  mz::StageEnter();
  Tick(g);
  EXPECT(g.R32(M + 4) == 3 && mz::SwitchTrack() == 11, "after the stage enter: B entered again");
  // another stage: its own zones
  Music(g, 5, 11);
  SetStage(g, "stage32_00");
  SetPlayer(g, 2, 5, true, 120, 110, 130, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 3 && mz::SwitchTrack() == 13, "stage32_00: its zone D");
  Music(g, 5, 13);
  SetStage(g, "stage00_00");
  SetPlayer(g, 2, 5, true, 90, 110, 110, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 5 && !FadeCalls(), "a stage without zones: nothing");
  // no stage name (between stages), no manager, an unreadable box: nothing, no crash
  W32(g, kStageMgr + 0xD0, kStageEntries);
  Tick(g);
  SetStage(g, "stage31_99");
  W32(g, mz::kMusicManager, 0);
  SetPlayer(g, 2, 6, true, 330, 110, 340, 140);
  Tick(g);
  EXPECT(!FadeCalls(), "no music manager: not now");
  W32(g, mz::kMusicManager, M);
  Music(g, 5, 10);
  Tick(g);
  EXPECT(g.R32(M + 4) == 3 && mz::SwitchTrack() == 12, "the manager back: the ask still pending, taken");
  Music(g, 5, 10);
  SetPlayer(g, 2, 6, true, 90, 110, 110, 140);   // (in A, whose track plays; then in C with one edge unreadable)
  Tick(g);
  SetPlayer(g, 2, 6, true, 330, 110, 340, 140);
  WF(g, kPlayerObj + 0x1000 * 5 + 0x984, NAN);
  Tick(g);
  EXPECT(g.R32(M + 4) == 5 && !FadeCalls(), "an unreadable box: nothing");
  // a new object before its first update (position 0, 0) on a zone at the stage's corner: not entered
  {
    mz::Table c;
    EXPECT(P("musiczones 1\nstage31_99 0 0 200 200 CUE_B\n", c), "a zone at the corner");
    mz::SetTableForTest(&c);
    SetPlayer(g, 2, 1, true, -5, -30, 5, 0);
    Tick(g);
    EXPECT(g.R32(M + 4) == 5 && !FadeCalls(), "a position not set yet: nothing");
    SetPlayer(g, 2, 1, true, 45, 70, 55, 100);
    Tick(g);
    EXPECT(g.R32(M + 4) == 3 && mz::SwitchTrack() == 11, "then in the zone: its track");
    Music(g, 5, 10);
  }
  // off: no table
  mz::SetTableForTest(nullptr);
  EXPECT(!mz::On(), "off without a table");
  SetPlayer(g, 2, 6, true, 90, 110, 110, 140);
  Tick(g);
  EXPECT(g.R32(M + 4) == 5 && !FadeCalls(), "off: nothing");
}

int main() {
  TestParse();
  GuestMem a, b;
  MapAll(a);
  MapAll(b);
  TestLookups(a);
  g_keys.clear();
  for (int i = 0; i < 12; i++) g_keys.push_back({0x02000000u + 0x01000000u * static_cast<u32>(i), static_cast<u32>(i)});
  TestSwitch(a, b);
  TestUpdater(a, b);
  TestTick(a);
  if (g_fail) {
    std::printf("test_musiczones: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_musiczones: all passed\n");
  return 0;
}
