// openhod: a level's rules in source (levelrules.h). (a) Stock equivalence: the three hand ports (the warp mirror's
// parameter reader and message handler, the enemy switch's parameter reader) against the game's generated originals
// (gen/levelrules.inc) with no level rules on. The copy-ports (ports/lr_*.inc) are the generated bodies with the
// listed edits, which gen_copyport.py check holds to the codegen. (b) The kind files' parsers. (c) The rules on a fake
// guest memory: mirrors (tag row, on byte, hidden, prompt, text, 521 / 522), boss rules (the boss byte, the clear by
// the need rows, the intro's Target tags, a secret boss's sleep), enemy-switch groups, the stage enter.
#include "gen_harness.h"

#include <random>
#include <string>
#include <vector>

#include "../levelevents/levelevents.h"  // (ClearHow only: inline)
#include "../levelrules/levelrules.h"
#include "../levelrules/lr_mem.h"

extern "C" REX_FUNC(sub_82372518);  // (the base message handler the originals tail-call: a fake below)
#include "gen/levelrules.inc"

// the ports under test (levelrules_ports.cpp, built with HOD_LR_HAND_PORTS_ONLY)
extern "C" REX_FUNC(sub_823ADF68);
extern "C" REX_FUNC(sub_823AF7D0);
extern "C" REX_FUNC(sub_8238F070);

// the base message handler both message handlers tail-call: a fake that leaves a mark
static int g_base_calls = 0;
extern "C" REX_FUNC(sub_82372518) {
  ++g_base_calls;
  ctx.r3.u64 = 0x5151;
}
// the music manager's switch to the boss slot (levelrules.cpp's boss music)
static int g_music_calls = 0;
extern "C" REX_FUNC(sub_82599F08) { ++g_music_calls; }

// the patrol paths (paths.cpp, tested by test_paths.cpp): not in this build
namespace hod::levelrules {
bool PathsBoot() { return false; }
void PathsStageEnter(uint8_t*) {}
}  // namespace hod::levelrules
// a run-time spawn is going on (spawn.cpp, tested by test_spawn.cpp)
static bool g_run_time = false;
namespace hod::spawn {
bool RunTime() { return g_run_time; }
}  // namespace hod::spawn
namespace hod::levelrules::mirrors {
bool Parse(const std::string& text, char* why, size_t whyn);
size_t RowsForTest();
}
namespace hod::levelrules::boss {
bool Parse(const std::string& text, char* why, size_t whyn);
size_t RowsForTest();
}

namespace lr = hod::levelrules;
using gen_harness::GuestMem;

namespace {

constexpr u32 kObj = 0x40000000, kWords = 0x40010000, kStack = 0x70000800;
constexpr u32 kMirrorVt = 0x821E7908, kSwitchVt = 0x821E6118, kStandinVt = 0x821E1960;

void MapAll(GuestMem& m) {
  m.Map(0x40000000, 0x20000);  // objects, words, names
  m.Map(0x70000000, 0x1000);   // the stack
  m.Map(0x82102000, 0x1000);   // the mirror's float constants (0x82102FDC, +232)
  m.Map(0x82103000, 0x1000);
  m.Map(0x821E0000, 0x8000);   // vtables
  m.Map(0x8291D000, 0x1000);   // the managers
  m.Map(0x82933000, 0x2000);   // the game data (difficulty, mode)
}

void Fill(GuestMem& m, u32 a, u32 n, std::mt19937& rng) {
  for (u32 i = 0; i < n; i += 4) m.W32(a + i, rng());
}

// ---- (a) stock equivalence of the hand ports
template <class F1, class F2>
void Same(const char* what, int k, F1 gen, F2 port, const GuestMem& start, const PPCContext& c0, bool fregs) {
  GuestMem a, b;
  a.CopyFrom(start);
  b.CopyFrom(start);
  PPCContext ca = c0, cb = c0;
  g_base_calls = 0;
  gen(ca, a.base());
  const int base_a = g_base_calls;
  g_base_calls = 0;
  port(cb, b.base());
  const u32 d = GuestMem::FirstDiff(a, b, kObj, 0x20000);
  EXPECT(d == 0, "%s case %d: the object memory differs at %08X", what, k, d);
  EXPECT(ca.r3.u64 == cb.r3.u64 && ca.r11.u64 == cb.r11.u64, "%s case %d: r3/r11 differ", what, k);
  EXPECT(base_a == g_base_calls, "%s case %d: the base handler calls differ", what, k);
  if (fregs) EXPECT(ca.f0.u64 == cb.f0.u64 && ca.f13.u64 == cb.f13.u64, "%s case %d: f0/f13 differ", what, k);
}

void Equivalence() {
  std::mt19937 rng(1234);
  GuestMem m;
  MapAll(m);
  for (int k = 0; k < 400; k++) {
    Fill(m, kObj, 0x1000, rng);
    Fill(m, kWords, 0x100, rng);
    Fill(m, 0x82102FD0, 0x200, rng);
    const u32 modes[] = {0, 1, 2, 3, 4, 0xFFFFFFFF, 0x80000001, static_cast<u32>(rng())};
    m.W32(kWords + 8, modes[k % 8]);
    PPCContext c = gen_harness::NewContext(kStack);
    c.r3.u64 = kObj;
    c.r4.u64 = rng();
    c.r5.u64 = rng();
    c.r6.u64 = kWords;
    c.r11.u64 = rng();
    Same("mirror params sub_823ADF68", k, gen_sub_823ADF68, sub_823ADF68, m, c, true);
    // the message handler: 521 (the use), its high bit, 522, other ids
    const u32 ids[] = {521, 521 | 0x80000000u, 522, 0, 520, 0x7FFFFFFF, static_cast<u32>(rng()), 1};
    m.W32(kWords + 0x84, ids[k % 8]);
    c.r4.u64 = kWords + 0x80;
    Same("mirror message sub_823AF7D0", k, gen_sub_823AF7D0, sub_823AF7D0, m, c, false);
    // the switch's params: word 0 below and at / over 3
    const u32 w0[] = {0, 1, 2, 3, 7, 0xFFFFFFFF, static_cast<u32>(rng()), 2};
    m.W32(kWords, w0[k % 8]);
    c.r4.u64 = rng();
    c.r5.u64 = rng();
    c.r6.u64 = kWords;
    Same("switch params sub_8238F070", k, gen_sub_8238F070, sub_8238F070, m, c, false);
  }
}

// ---- (b) the parsers
void Parsers() {
  char why[200];
  EXPECT(lr::mirrors::Parse("kinds 2\ntag warpMirror 41424344 1 switched 000C0001 modA\n", why, sizeof why),
         "a switched row: %s", why);
  EXPECT(lr::mirrors::Parse("kinds 1\r\ntag warpMirror 41424344 0 prompt 00000000 m\r\n\r\n"
                            "tag warpMirror 41424344 0 prompt 00000000 n\r\n", why, sizeof why),
         "CRLF, a blank line, an identical row from a second mod: %s", why);
  EXPECT(!lr::mirrors::Parse("kinds 3\ntag warpMirror 41424344 1 prompt 0 m\n", why, sizeof why), "kinds 3 refused");
  EXPECT(lr::mirrors::Parse("kinds 1\ntag warpMirror 41424344 1 prompt 0 m\ntag warpMirror 41424344 0 prompt 0 n\n",
                            why, sizeof why) && lr::mirrors::RowsForTest() == 1,
         "two different rows for one tag: the first counts");
  EXPECT(!lr::mirrors::Parse("kinds 1\ntag candle 41424344 1 prompt 0 m\n", why, sizeof why), "an unknown gimmick");
  EXPECT(!lr::mirrors::Parse("kinds 1\ntag warpMirror 41420044 1 prompt 0 m\n", why, sizeof why), "a tag not printable");
  EXPECT(!lr::mirrors::Parse("kinds 1\ntag warpMirror 41424344 2 prompt 0 m\n", why, sizeof why), "draw 2");
  EXPECT(!lr::mirrors::Parse("kinds 1\ntag warpMirror 41424344 1 walk 0 m\n", why, sizeof why), "an activation");
  EXPECT(!lr::mirrors::Parse("kinds 1\n", why, sizeof why), "no rows");
  EXPECT(!lr::mirrors::Parse("kinds 1\ntag warpMirror 41424344 1 prompt 0 m x\n", why, sizeof why), "a field more");

  EXPECT(lr::boss::Parse("kinds 3\nneed stage99_00 200 100 zombie\nboss:h stage99_00 400 100 skel\n"
                         "tag:n stage99_00 600 100 bat\ngate stage99_00 800 100 * 7\n", why, sizeof why),
         "four kinds of row: %s", why);
  EXPECT(!lr::boss::Parse("kinds 4\nneed s 1 1 z\n", why, sizeof why), "kinds 4 refused");
  EXPECT(!lr::boss::Parse("kinds 1\nboss:x s 1 1 z\n", why, sizeof why), "a difficulty :x");
  EXPECT(!lr::boss::Parse("kinds 1\ngate s 1 1 z 0\n", why, sizeof why), "a gate id 0");
  EXPECT(!lr::boss::Parse("kinds 1\ngate s 1 1 z 65536\n", why, sizeof why), "a gate id 65536");
  EXPECT(lr::boss::Parse("kinds 3\nbossnopan s 1 1 z\nbossnopan:h s 1 1 z\nbossnopan:n s 1 1 z\n", why, sizeof why) &&
             lr::boss::RowsForTest() == 3, "stage bosses without a camera intro: %s", why);
  EXPECT(!lr::boss::Parse("kinds 3\nbossnopan:x s 1 1 z\nbossnopa s 1 1 z\nbossnopanxxxxxxxxxxx s 1 1 z\n", why, sizeof why), "not those");
  EXPECT(!lr::boss::Parse("kinds 1\nkill s 1 1 z\n", why, sizeof why), "a row kind");
  EXPECT(!lr::boss::Parse("kinds 1\nneed s 262144 1 z\n", why, sizeof why), "x over a placement's words");
  EXPECT(!lr::boss::Parse("kinds 1\nneed s 1 1 abcdefghijklmnopq\n", why, sizeof why), "a name of 17");
  EXPECT(!lr::boss::Parse("kinds 1\nneed s 1 1 z w\n", why, sizeof why), "a field more");
  EXPECT(!lr::boss::Parse("kinds 1\n\n", why, sizeof why), "no rows");
}

// ---- (c) the rules on a fake memory
struct World {
  GuestMem m;
  u8* b() { return m.base(); }
  u32 next_obj = kObj + 0x1000, next_handle = 0x00010001;
  u32 table = 0x40018000;  // the handle table (16-byte entries)
  World() {
    MapAll(m);
    // the handle table: entity manager +0xAC / +0xB0
    m.W32(0x8291D9F0, 0x40017000);
    m.W32(0x40017000 + 0xAC, table);
    m.W32(0x40017000 + 0xB0, table + 64 * 16);
    // the stage list: one entry, "stage99_00"
    m.W32(0x8291D9C8, 0x40016000);
    m.W32(0x40016000 + 12, 0);
    m.W32(0x40016000 + 0xCC, 0x40016100);
    m.W32(0x40016000 + 0xD0, 0x40016104);
    m.W32(0x40016100, 0x40016200);
    m.W32(0x40016200 + 0x10, 0x40016300);
    Name(0x40016300, "stage99_00");
    // the classes' first slots (a copy keeps slot +0: SameClass)
    m.W32(kStandinVt, 0x82000001);
    m.W32(0x821E3000, 0x82000002);  // an ordinary enemy class
  }
  void Name(u32 a, const char* s) {
    for (u32 i = 0; s[i] || (m.W8(a + i, 0), false); i++) m.W8(a + i, static_cast<u8>(s[i]));
  }
  // a live object with a handle
  u32 Obj(u32 vt, u32* handle) {
    const u32 o = next_obj;
    next_obj += 0x1000;
    const u32 h = next_handle++;
    m.W32(o, vt);
    m.W32(o + 4, h);
    m.W32(table + ((h & 0xFFFF) << 4), h);
    m.W32(table + ((h & 0xFFFF) << 4) + 4, o);
    *handle = h;
    return o;
  }
  void Kill(u32 h) { m.W32(table + ((h & 0xFFFF) << 4), 0); }
  u32 NameAt(const char* s) {
    static u32 at = 0x40019000;
    const u32 a = at;
    at += 32;
    Name(a, s);
    return a;
  }
};

void WriteKinds(const std::wstring& dir) {
  CreateDirectoryW(dir.c_str(), nullptr);
  CreateDirectoryW((dir + L"\\kinds").c_str(), nullptr);
  auto put = [&](const wchar_t* f, const char* text) {
    HANDLE h = CreateFileW((dir + L"\\kinds\\" + f).c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
    DWORD n = 0;
    WriteFile(h, text, static_cast<DWORD>(std::strlen(text)), &n, nullptr);
    CloseHandle(h);
  };
  put(L"gimmick_tags.txt",
      "kinds 2\n"
      "tag warpMirror 41424344 1 switched 000C0001 modA\n"  // ABCD: switched, drawn, own text
      "tag warpMirror 45464748 0 prompt 00000000 modA\n"    // EFGH: not drawn
      "tag warpMirror 494A4B4C 1 touch 00000000 modB\n");   // IJKL: touch
  put(L"boss_rules.txt",
      "kinds 3\n"
      "need stage99_00 200 100 zombie\n"   // (spawn x 100, y 100)
      "boss stage99_00 400 100 skel\n"     // (x 200)
      "tag stage99_00 600 100 bat\n"       // (x 300)
      "gate stage99_00 800 100 ghost 7\n"  // (x 400)
      "need stage99_00 1000 100 sleeper\n" // (x 500: a secret boss, no tag)
      "boss:h stage99_00 1200 100 hardy\n"  // (Hard only)
      // (stage bosses with their camera intro off: stage97 one of two, stage96 both, stage95 one on Hard only)
      "bossnopan stage97_00 200 100 quiet\n"
      "boss stage97_00 400 100 loud\n"
      "bossnopan stage96_00 200 100 quiet\n"
      "bossnopan stage96_00 400 100 quiet\n"
      "boss:n stage95_00 200 100 quiet\n"
      "bossnopan:h stage95_00 200 100 quiet\n"
      "need stage94_00 200 100 quiet\n"
      // (two required enemies of a kind on one point; the same for a switch group)
      "need stage92_00 200 100 twin\n"
      "gate stage92_00 400 100 ghost 7\n"
      "boss stage91_00 200 100 *\n");
}

void Mirrors(World& w) {
  u8* b = w.b();
  EXPECT(lr::MirrorsOn(), "gimmick_tags on");
  u32 h1, h2, h3, h4;
  const u32 sw = w.Obj(kMirrorVt, &h1), hid = w.Obj(kMirrorVt, &h2), touch = w.Obj(kMirrorVt, &h3),
            plain = w.Obj(kMirrorVt, &h4);
  // the params port with the tag in word 3
  auto setup = [&](u32 o, u32 tag) {
    w.m.W32(kWords + 8, 0);
    w.m.W32(kWords + 12, tag);
    PPCContext c = gen_harness::NewContext(kStack);
    c.r3.u64 = o, c.r6.u64 = kWords;
    sub_823ADF68(c, b);
  };
  w.m.W8(plain + lr::kMirrorTagged, 0x77);  // (padding the heap leaves: the port writes both bytes)
  w.m.W8(plain + lr::kMirrorOn, 0x00);
  setup(sw, 0x41424344), setup(hid, 0x45464748), setup(touch, 0x494A4B4C), setup(plain, 0x5A5A5A5A);
  EXPECT(w.m.R8(sw + lr::kMirrorTagged) == 1 && w.m.R8(sw + lr::kMirrorOn) == 0, "a switched mirror: row 1, off");
  EXPECT(w.m.R8(plain + lr::kMirrorTagged) == 0 && w.m.R8(plain + lr::kMirrorOn) == 1, "an untagged mirror: 0, on");
  EXPECT(lr::MirrorHidden(b, sw), "a switched mirror off is hidden");
  EXPECT(lr::MirrorHidden(b, hid), "draw 0 is hidden");
  EXPECT(!lr::MirrorHidden(b, touch) && !lr::MirrorHidden(b, plain), "touch and untagged are drawn");
  // the use (521) while off is dropped; 522 on lets it through
  auto message = [&](u32 o, u32 id, u8 on) {
    w.m.W32(kWords + 0x84, id);
    w.m.W8(kWords + 0x80 + 20, on);
    PPCContext c = gen_harness::NewContext(kStack);
    c.r3.u64 = o, c.r4.u64 = kWords + 0x80;
    g_base_calls = 0;
    sub_823AF7D0(c, b);
    return g_base_calls;
  };
  w.m.W8(sw + 424, 0);
  message(sw, 521, 0);
  EXPECT(w.m.R8(sw + 424) == 0, "521 while off: no warp");
  EXPECT(message(sw, 522, 1) == 1 && w.m.R8(sw + lr::kMirrorOn) == 1, "522 on: on, and the base handler runs");
  EXPECT(!lr::MirrorHidden(b, sw), "a switched mirror on is drawn");
  message(sw, 521, 0);
  EXPECT(w.m.R8(sw + 424) == 1, "521 while on: the warp");
  message(sw, 522, 0);
  EXPECT(w.m.R8(sw + lr::kMirrorOn) == 0 && lr::MirrorHidden(b, sw), "522 off: hidden again");
  // the prompt: by the sender word (the mirror's handle)
  EXPECT(lr::MirrorPrompt(b, h1), "a switched mirror off: no prompt");
  EXPECT(!lr::MirrorPrompt(b, h4) && !lr::MirrorPrompt(b, h2), "untagged / prompt mirrors: the prompt");
  w.m.W32(touch + 0x1A4, 0), w.m.W32(touch + 0xE4, 2), w.m.W8(touch + 0x1A8, 0);
  EXPECT(lr::MirrorPrompt(b, h3) && w.m.R8(touch + 0x1A8) == 1, "a touch mirror: no prompt, the warp starts");
  w.m.W32(touch + 0xE4, 3), w.m.W8(touch + 0x1A8, 0);
  EXPECT(lr::MirrorPrompt(b, h3) && w.m.R8(touch + 0x1A8) == 0, "a touch mirror not idle: nothing");
  EXPECT(lr::MirrorText(b, h1, 0x000C001A) == 0x000C0001, "the tag's text");
  EXPECT(lr::MirrorText(b, h2, 0x000C001A) == 0x000C001A, "no text: the game's");
  EXPECT(lr::MirrorText(b, 0x0001FFFF, 0x000C001A) == 0x000C001A, "a stale sender: the game's");
  // a non-mirror object with a tag byte is never read as a mirror
  u32 hx;
  const u32 other = w.Obj(0x821E3000, &hx);
  w.m.W8(other + lr::kMirrorTagged, 1), w.m.W8(other + lr::kMirrorOn, 0);
  EXPECT(!lr::MirrorHidden(b, other) && !lr::MirrorPrompt(b, hx), "not a warpMirror: stock");
}

void BossRules(World& w) {
  u8* b = w.b();
  // the placements the stage waits for are known before they spawn: need, boss and gate rows, no tag row
  for (const auto& [name, x, needs] : {std::tuple{"zombie", 100, true}, std::tuple{"skel", 200, true}, std::tuple{"bat", 300, false},
                                       std::tuple{"ghost", 400, true}, std::tuple{"zombie", 101, false}, std::tuple{"hardy", 600, false}})
    EXPECT(lr::RowNeeds(b, w.NameAt(name), x, 100) == needs, "RowNeeds %s %d", name, x);
  w.m.W8(0x82933588 + 4036, 1);
  EXPECT(lr::RowNeeds(b, w.NameAt("hardy"), 600, 100), "RowNeeds: Hard's own row on Hard");
  w.m.W8(0x82933588 + 4036, 0);
  EXPECT(lr::BossRulesOn(), "boss_rules on");
  const u32 nz = w.NameAt("zombie"), ns = w.NameAt("skel"), nb = w.NameAt("bat"), ng = w.NameAt("ghost"),
            nsl = w.NameAt("sleeper"), nh = w.NameAt("hardy");
  // the boss row's placement gets the boss byte before its HP; a need row's does not
  u32 hz, hs, hb, hg, hsl, hh;
  const u32 z = w.Obj(0x821E3000, &hz), s = w.Obj(0x821E3000, &hs),
            g = (w.Obj(0x821E3000, &hb), w.Obj(0x821E3000, &hg)), sl = w.Obj(0x821E3000, &hsl), hd = w.Obj(0x821E3000, &hh);
  lr::BeforeHpSetter(b, z, nz, 100, 100);
  lr::BeforeHpSetter(b, s, ns, 200, 100);
  lr::BeforeHpSetter(b, hd, nh, 600, 100);  // (Hard only; the game data says Normal)
  EXPECT(w.m.R8(z + 236) == 0, "a need row: no boss byte");
  EXPECT(w.m.R8(s + 236) == 1, "a boss row: the boss byte");
  EXPECT(w.m.R8(hd + 236) == 0, "a Hard boss row on Normal: no boss byte");
  EXPECT(lr::RuleBoss(b, s) && !lr::RuleBoss(b, z), "the rule boss takes its damage (before its spawn returned)");
  u32 hst;
  const u32 standin = w.Obj(kStandinVt, &hst);
  lr::BeforeHpSetter(b, standin, ns, 200, 100);
  EXPECT(w.m.R8(standin + 236) == 0 && !lr::RuleBoss(b, standin), "a DLC stand-in keeps its own byte");
  PPCContext c = gen_harness::NewContext(kStack);
  lr::Spawned(c, b, nz, 100, 100, hz);
  lr::Spawned(c, b, ns, 200, 100, hs);
  lr::Spawned(c, b, nb, 300, 100, hb);
  lr::Spawned(c, b, ng, 400, 100, hg);
  w.m.W8(sl + 236, 1);  // (a secret boss: a class with the boss byte, a need row without a tag)
  lr::Spawned(c, b, nsl, 500, 100, hsl);
  EXPECT(w.m.R8(sl + 544) == 1, "a secret boss sleeps from its spawn (no player in its area)");
  EXPECT(lr::RuleBoss(b, s), "the rule boss after its spawn");
  // the clear: every need row beaten (the boss row too); the game's own result is not asked
  EXPECT(lr::StageClear(b, 1) == 0, "nothing beaten: no clear");
  u32 bh = 0xDEAD;
  EXPECT(!lr::StageBossDown(b, &bh) && bh == 0, "the boss row alive: its boss not down");
  w.m.W8(z + 466, 1);
  w.m.W8(sl + 467, 1);
  EXPECT(lr::StageClear(b, 1) == 0, "the stage boss alive: no clear");
  w.Kill(hs);
  EXPECT(lr::StageClear(b, 1) == 0, "a stage boss gone without dying: not beaten");
  EXPECT(!lr::StageBossDown(b, nullptr), "a stage boss gone without dying: not down");
  // (a respawn of the boss row in this run)
  u32 hs2;
  const u32 s2 = w.Obj(0x821E3000, &hs2);
  lr::Spawned(c, b, ns, 200, 100, hs2);
  w.m.W8(s2 + 467, 1);
  EXPECT(lr::StageClear(b, 0) == 1, "every need row beaten: the clear");
  EXPECT(lr::StageBossDown(b, &bh) && bh == hs2, "the boss row's respawn defeated: down, its handle (%08X)", bh);
  namespace le = hod::levelevents;
  EXPECT(le::ClearHow(0, 1, true) == le::How::kBoss, "a boss row's boss decided the rows' clear: 'boss'");
  EXPECT(le::ClearHow(0, 1, false) == le::How::kRules, "need rows only: 'rules'");
  EXPECT(le::ClearHow(1, 1, false) == le::How::kBoss, "the game's own boss: 'boss' (unchanged)");
  EXPECT(le::ClearHow(0, 0, false) == le::How::kScript && le::ClearHow(1, 0, true) == le::How::kScript,
         "rules 0 (a script's request decided): 'script'");
  // the tick runs (no music manager: nothing to switch)
  lr::StageTick(c, b);
  EXPECT(g_music_calls == 0, "no music manager: no switch");
  // the intro: the tag rows' live placements, one pan each; untagged required enemies stay secret
  lr::IntroBegin(b);
  const u32 t0 = lr::IntroTarget(b, 0xDEAD);
  EXPECT(t0 == hs2 || t0 == hb, "the first Target is a tagged placement (%08X)", t0);
  EXPECT(lr::IntroNext(b), "a second Target");
  const u32 t1 = lr::IntroTarget(b, 0xDEAD);
  EXPECT(t1 != t0 && (t1 == hs2 || t1 == hb), "the second Target is the other tag (%08X)", t1);
  EXPECT(!lr::IntroNext(b), "no third Target");
  // enemy-switch groups
  u32 h_sw, h_sw9, h_sw0;
  const u32 swo = w.Obj(kSwitchVt, &h_sw), sw9 = w.Obj(kSwitchVt, &h_sw9), sw0 = w.Obj(kSwitchVt, &h_sw0);
  w.m.W32(kWords, 1), w.m.W32(kWords + 4, 0x45470007);
  c.r3.u64 = swo, c.r4.u64 = 0x11, c.r5.u64 = 0x22, c.r6.u64 = kWords;
  sub_8238F070(c, b);
  EXPECT(w.m.R32(swo + 232) == 1 && w.m.R32(swo + 236) == 0x11 && w.m.R32(swo + 240) == 0x22, "the switch's params");
  lr::SwitchSetup(b, sw9, 0x45470009);
  lr::SwitchSetup(b, sw0, 0x12345678);
  EXPECT(lr::SwitchGate(b, swo) == lr::kGateWait, "group 7: its ghost alive: wait");
  w.m.W8(g + 23, 1);
  EXPECT(lr::SwitchGate(b, swo) == lr::kGateOpen, "group 7: its ghost beaten: open");
  EXPECT(lr::SwitchGate(b, sw9) == lr::kGateStock, "group 9 has no rows here: the game's own switch");
  EXPECT(lr::SwitchGate(b, sw0) == lr::kGateStock, "no group: the game's own switch");
  // a stage with no need rows: the game's own clear
  w.Name(0x40016300, "stage98_00");
  EXPECT(lr::StageClear(b, 5) == 5 && lr::StageClear(b, 0) == 0, "no rows here: the game's result");
  EXPECT(!lr::StageBossDown(b, &bh) && bh == 0, "no boss row here: not down");
  w.Name(0x40016300, "stage99_00");
  // Survival: the rows stay out
  w.m.W32(0x82933588 + 0xFB8, 2);
  EXPECT(lr::SwitchGate(b, swo) == lr::kGateStock, "Survival: the game's switch");
  EXPECT(lr::StageClear(b, 0) == 0 && lr::StageClear(b, 1) == 1, "Survival: the game's clear");
  EXPECT(!lr::StageBossDown(b, nullptr), "Survival: the rows stay out");
  w.m.W32(0x82933588 + 0xFB8, 0);
  // the stage enter drops the rule bosses and the group switches, and what the rows saw in the run before: a restart of
  // the same stage clears only for its own enemies, before its intro too (B-fork-rule-rows-restart-stale)
  EXPECT(lr::StageClear(b, 0) == 1 && lr::StageBossDown(b, nullptr), "before the restart: cleared, the boss down");
  lr::StageEnter(b);
  EXPECT(lr::StageClear(b, 0) == 0 && !lr::StageBossDown(b, nullptr), "restarted, nothing spawned yet: no clear");
  u32 rz, rs, rb, rsl;
  const u32 z2 = w.Obj(0x821E3000, &rz), s3 = w.Obj(0x821E3000, &rs);
  w.Obj(0x821E3000, &rb);
  const u32 sl2 = w.Obj(0x821E3000, &rsl);
  lr::Spawned(c, b, nz, 100, 100, rz);
  lr::Spawned(c, b, ns, 200, 100, rs);
  lr::Spawned(c, b, nb, 300, 100, rb);
  lr::Spawned(c, b, nsl, 500, 100, rsl);
  EXPECT(lr::StageClear(b, 0) == 0 && !lr::StageBossDown(b, nullptr), "restarted, its enemies alive, no intro yet: no clear");
  w.m.W8(z2 + 466, 1), w.m.W8(s3 + 466, 1), w.m.W8(sl2 + 467, 1);
  EXPECT(lr::StageClear(b, 0) == 1 && lr::StageBossDown(b, &bh) && bh == rs, "this run's enemies beaten: the clear");
  lr::StageEnter(b);
  EXPECT(!lr::RuleBoss(b, s2) && !lr::RuleBoss(b, s), "after the stage enter: no rule bosses");
  // a respawn at the address of an earlier rule boss (its record's handle stale): still a rule boss, from before its
  // HP setter (the art loader and the base update ask RuleBoss)
  w.m.W8(s + 236, 0);
  lr::BeforeHpSetter(b, s, ns, 200, 100);
  w.m.W32(w.table + ((hs & 0xFFFF) << 4), hs);  // (alive again: w.Kill(hs) above cleared its table word)
  lr::Spawned(c, b, ns, 200, 100, hs);
  EXPECT(lr::RuleBoss(b, s), "a rule boss after its spawn (new stage)");
  w.m.W32(s + 4, hs + 0x10000);  // (the object freed, its address given to the respawn: a new handle word)
  EXPECT(!lr::RuleBoss(b, s), "a stale record is not a rule boss");
  w.m.W8(s + 236, 0);
  lr::BeforeHpSetter(b, s, ns, 200, 100);
  EXPECT(w.m.R8(s + 236) == 1 && lr::RuleBoss(b, s), "the respawn at the same address is a rule boss again");
  w.m.W32(s + 4, hs);
  EXPECT(lr::SwitchGate(b, swo) == lr::kGateStock, "after the stage enter: no group switches");
}

// ---- a stage boss with his camera intro off (bossnopan rows): no pan to him, and still a stage boss
void NoPan() {
  // the stage `st` with a live "quiet" at 100 and a second boss (`second`) at 200, at the intro's start
  struct Run {
    World w;
    u32 h1 = 0, h2 = 0, o1 = 0, o2 = 0;
    Run(const char* st, const char* second, u8 hard) {
      u8* b = w.b();
      w.Name(0x40016300, st);
      w.m.W8(0x82933588 + 4036, hard);
      lr::StageEnter(b);
      PPCContext c = gen_harness::NewContext(kStack);
      const u32 n1 = w.NameAt("quiet");
      o1 = w.Obj(0x821E3000, &h1);
      lr::BeforeHpSetter(b, o1, n1, 100, 100);
      lr::Spawned(c, b, n1, 100, 100, h1);
      if (second) {
        const u32 n2 = w.NameAt(second);
        o2 = w.Obj(0x821E3000, &h2);
        lr::BeforeHpSetter(b, o2, n2, 200, 100);
        lr::Spawned(c, b, n2, 200, 100, h2);
      }
      EXPECT(!lr::IntroNone(), "%s: before the intro: not decided", st);
      lr::IntroBegin(b);
    }
  };
  {
    Run r("stage97_00", "loud", 0);
    u8* b = r.w.b();
    EXPECT(!lr::IntroNone() && lr::IntroTarget(b, 0xDEAD) == r.h2, "one of two off: the pan visits the other");
    EXPECT(!lr::IntroNext(b), "... and only him");
    EXPECT(r.w.m.R8(r.o1 + 236) == 1 && r.w.m.R8(r.o2 + 236) == 1 && lr::RuleBoss(b, r.o1), "both have the boss byte");
    EXPECT(r.w.m.R8(r.o1 + 544) == 0, "he does not sleep as a secret boss does");
    EXPECT(lr::RowKindAt(b, r.w.NameAt("quiet"), 100, 100) == 2 && lr::RowNeeds(b, r.w.NameAt("quiet"), 100, 100),
           "boss rooms see a stage boss, the stage waits for him");
    r.w.m.W8(r.o2 + 466, 1);
    EXPECT(lr::StageClear(b, 1) == 0 && !lr::StageBossDown(b, nullptr), "he is left: no clear");
    r.w.m.W8(r.o1 + 466, 1);
    EXPECT(lr::StageClear(b, 0) == 1 && lr::StageBossDown(b, nullptr), "both beaten: the clear");
    r.w.m.W32(0x82933588 + 0xFB8, 2);
    lr::IntroBegin(b);
    EXPECT(!lr::IntroNone(), "Survival: the game's own intro");
  }
  {
    Run r("stage96_00", "quiet", 0);
    u8* b = r.w.b();
    EXPECT(lr::IntroNone() && lr::IntroTarget(b, 0xDEAD) == 0 && !lr::IntroNext(b), "all off: no pan");
    EXPECT(lr::StageClear(b, 1) == 0, "... and the stage still waits for them");
    lr::StageEnter(b);
    EXPECT(!lr::IntroNone(), "the stage enter drops it");
  }
  {
    Run r("stage95_00", nullptr, 0);
    EXPECT(!lr::IntroNone() && lr::IntroTarget(r.w.b(), 0xDEAD) == r.h1, "off on Hard only: Normal pans");
  }
  {
    Run r("stage95_00", nullptr, 1);
    EXPECT(lr::IntroNone(), "... and Hard does not");
  }
  {
    Run r("stage94_00", nullptr, 0);
    EXPECT(!lr::IntroNone() && lr::IntroTarget(r.w.b(), 0xDEAD) == 0, "no Stage boss, no Target: the pan to the player, as before");
  }
  {
    Run r("stage93_00", nullptr, 0);
    EXPECT(!lr::IntroNone() && lr::IntroTarget(r.w.b(), 0xDEAD) == 0xDEAD, "no rows: the game's intro");
  }
}

// ---- several stage bosses: the event's enemy is the one beaten last (the first may be gone: a mod's boss_defeated
// handler gets a live enemy or is not called); two enemies on one point count as two; a script's spawn is no boss
void SharedAndLast() {
  World w;
  u8* b = w.b();
  PPCContext c = gen_harness::NewContext(kStack);
  auto spawn = [&](const char* name, int x, u32* h) {
    const u32 n = w.NameAt(name), o = w.Obj(0x821E3000, h);
    lr::BeforeHpSetter(b, o, n, x, 100);
    if (!g_run_time) lr::Spawned(c, b, n, x, 100, *h);   // (the spawn port's own test: levelrules_ports.cpp)
    return o;
  };
  for (int last = 0; last < 2; last++) {
    w.Name(0x40016300, "stage97_00");
    lr::StageEnter(b);
    u32 h[2], bh = 0;
    const u32 o[2] = {spawn("quiet", 100, &h[0]), spawn("loud", 200, &h[1])};
    w.m.W8(o[!last] + 466, 1);
    lr::StageTick(c, b);
    w.Kill(h[!last]);
    EXPECT(!lr::StageBossDown(b, &bh) && bh == 0, "one of two left: not down");
    w.m.W8(o[last] + 466, 1);
    EXPECT(lr::StageBossDown(b, &bh) && bh == h[last], "both down: the last one's handle (%08X, not %08X)", bh, h[!last]);
  }
  for (int first = 0; first < 2; first++) {
    w.Name(0x40016300, "stage92_00");
    lr::StageEnter(b);
    u32 h[2], hg[2], h_sw;
    const u32 o[2] = {spawn("twin", 100, &h[0]), spawn("twin", 100, &h[1])};
    const u32 g[2] = {spawn("ghost", 200, &hg[0]), spawn("ghost", 200, &hg[1])};
    const u32 sw = w.Obj(kSwitchVt, &h_sw);
    lr::SwitchSetup(b, sw, 0x45470007);
    w.m.W8(o[first] + 466, 1), w.m.W8(g[first] + 466, 1);
    EXPECT(lr::StageClear(b, 1) == 0 && lr::SwitchGate(b, sw) == lr::kGateWait, "one of two on a point beaten: wait");
    w.Kill(h[first]), w.Kill(hg[first]);
    EXPECT(lr::StageClear(b, 1) == 0 && lr::SwitchGate(b, sw) == lr::kGateWait, "... and gone: wait");
    w.m.W8(o[!first] + 466, 1), w.m.W8(g[!first] + 466, 1);
    EXPECT(lr::StageClear(b, 0) == 1 && lr::SwitchGate(b, sw) == lr::kGateOpen, "both beaten: the clear, the switch");
    // a beaten enemy that comes back in this run changes nothing
    w.Kill(h[!first]);
    u32 h3;
    spawn("twin", 100, &h3);
    EXPECT(lr::StageClear(b, 0) == 1, "a respawn: still beaten");
  }
  {   // a Bone Pillar (its controller is told +62504 when its last skull is gone, and stays): need row and switch
    w.Name(0x40016300, "stage92_00");
    lr::StageEnter(b);
    w.m.Map(0x42000000, 0x40000);
    u32 h[2], h_sw;
    const u32 at = w.next_obj;
    u32 o[2];
    for (int i = 0; i < 2; i++) w.next_obj = 0x42000000 + 0x20000 * i, o[i] = w.Obj(0x821E4450, &h[i]);
    w.next_obj = at;
    lr::Spawned(c, b, w.NameAt("twin"), 100, 100, h[0]);
    lr::Spawned(c, b, w.NameAt("ghost"), 200, 100, h[1]);
    const u32 sw = w.Obj(kSwitchVt, &h_sw);
    lr::SwitchSetup(b, sw, 0x45470007);
    EXPECT(lr::StageClear(b, 1) == 0 && lr::SwitchGate(b, sw) == lr::kGateWait, "the pillars stand");
    for (u32 q : o) w.m.W8(q + 62504, 1);
    EXPECT(lr::StageClear(b, 0) == 1 && lr::SwitchGate(b, sw) == lr::kGateOpen, "their skulls gone: beaten");
  }
  w.Name(0x40016300, "stage91_00");
  lr::StageEnter(b);
  u32 hb, hs;
  const u32 boss = spawn("skel", 100, &hb);
  g_run_time = true;
  const u32 added = spawn("bat", 100, &hs);
  g_run_time = false;
  EXPECT(w.m.R8(boss + 236) == 1 && lr::RuleBoss(b, boss), "the placement is the stage boss");
  EXPECT(w.m.R8(added + 236) == 0 && !lr::RuleBoss(b, added), "a script's enemy on his point is no boss");
  lr::StageEnter(b);
}

// ---- a boss its first update has not placed yet (B-fork-rule-playernear-unset-pos): the spawn leaves the position
// floats +88/+92 at 0 and the point at +80/+84, so the boss is in the area of its spawn point, not in cell (0,0)'s
void Unplaced(World& w) {
  u8* b = w.b();
  auto F = [&](u32 a, float v) {
    u32 u;
    std::memcpy(&u, &v, 4);
    w.m.W32(a, u);
  };
  // the map: 60 x 10 cells, area 1 at cells 0-4 (so at cell (0,0)), area 2 from cell 5 on
  w.m.W32(0x8291D918, 0x40015000);
  w.m.W32(0x40015000 + 0x10, 0x40015100);
  w.m.W32(0x40015000 + 0x14, 0x40015200);
  w.m.W32(0x40015100 + 4, (60u << 16) | 10u);
  for (u32 cy = 0; cy < 10; cy++)
    for (u32 cx = 0; cx < 60; cx++) w.m.W8(0x40015200 + 2 * (cy * 60 + cx), cx < 5 ? 1 : 2);
  // one player, in area 1
  w.m.W32(0x8291D968, 0x40014000);
  w.m.W32(0x40014000 + 0x14, 0x40014100);
  w.next_handle = 0x00050020;  // (handles no earlier record has)
  u32 hp, hs, hsl;
  const u32 p = w.Obj(0x821E3000, &hp);
  w.m.W32(p + 8, 2);
  F(p + 0x8D4, 40), F(p + 0x8D8, 100);
  w.m.W32(0x40014100, hp);
  // the music manager, ready to switch
  w.m.W32(0x8291D9D0, 0x40013000);
  w.m.W32(0x40013000 + 4, 5);
  PPCContext c = gen_harness::NewContext(kStack);
  // a new run of the stage (another stage's spawn between)
  u32 hx;
  w.Obj(0x821E3000, &hx);
  w.Name(0x40016300, "stage98_00");
  lr::Spawned(c, b, w.NameAt("skel"), 200, 100, hx);
  w.Name(0x40016300, "stage99_00");
  const u32 s = w.Obj(0x821E3000, &hs), sl = w.Obj(0x821E3000, &hsl);
  F(s + 80, 200), F(s + 84, 100), F(sl + 80, 500), F(sl + 84, 100);
  lr::BeforeHpSetter(b, s, w.NameAt("skel"), 200, 100);
  lr::Spawned(c, b, w.NameAt("skel"), 200, 100, hs);
  w.m.W8(sl + 236, 1);
  lr::Spawned(c, b, w.NameAt("sleeper"), 500, 100, hsl);
  EXPECT(w.m.R8(sl + 544) == 1, "unplaced: the secret boss sleeps, the player is in cell (0,0)'s area, not its own");
  g_music_calls = 0;
  lr::StageTick(c, b);
  EXPECT(w.m.R8(sl + 544) == 1 && g_music_calls == 0, "unplaced: still asleep at the tick, no boss music");
  // the stage boss's first update places it; the secret boss, frozen from its spawn, stays unplaced
  F(s + 88, 200), F(s + 92, 100);
  lr::StageTick(c, b);
  EXPECT(g_music_calls == 0, "placed, the player still away: no boss music");
  F(p + 0x8D4, 300);
  lr::StageTick(c, b);
  EXPECT(w.m.R8(sl + 544) == 0, "the player in its area: the secret boss wakes, unplaced or not");
  EXPECT(g_music_calls == 1, "the player in the stage boss's area: the boss music");
  // placed elsewhere than it spawned: its position counts, not its spawn point
  float x, y;
  F(s + 88, 33), F(s + 92, 0);
  lr::mem::EnemyPoint(b, s, &x, &y);
  EXPECT(x == 33 && y == 0, "a placed enemy: its position, with one of the two 0 as well");
}

// ---- the enemy list cap (the spawn's compare, lr_spawn.inc): by the running stage's chapter (stage list entry +0)
void EnemyList(World& w) {
  u8* b = w.b();
  const u32 entry = 0x40016200;
  const u32 keep = w.m.R32(entry);
  for (u32 ch : {0u, 1u, 6u, 11u}) {
    w.m.W32(entry, ch);
    EXPECT(!lr::ModChapter(b), "an official chapter keeps the game's 200");
  }
  for (u32 ch : {12u, 32u, 33u, 99u}) {
    w.m.W32(entry, ch);
    EXPECT(lr::ModChapter(b), "a mod chapter has its own rule");
  }
  EXPECT(lr::kEnemyListStock == 200, "the stock cap is the game's compare value");
  w.m.W32(entry, keep);
  const u32 list = w.m.R32(0x8291D9C8);
  w.m.W32(0x8291D9C8, 0);
  EXPECT(!lr::ModChapter(b), "no stage list: the game's 200");
  w.m.W32(0x8291D9C8, list);
  w.m.W32(0x40016000 + 12, 5);
  EXPECT(!lr::ModChapter(b), "no running entry: the game's 200");
  w.m.W32(0x40016000 + 12, 0);
}

// ---- no fixed counts (T-recomp-fork-nolimit-level-tables): the rows of 100 full chapters, bad ones among them; a
// stage with 300 stage bosses, 300 enemy-switch groups and 300 tagged mirrors
void Many() {
  std::string text = "kinds 3\n";
  auto row = [&](const char* kind, const std::string& st, int x, const char* name, const std::string& more = "") {
    text += std::string(kind) + " " + st + " " + std::to_string(2 * x) + " 100 " + name + more + "\n";
  };
  for (int ch = 100; ch < 200; ch++)
    for (int i = 0; i < 400; i++) row(i % 2 ? "need" : "tag", "stage" + std::to_string(ch) + "_00", i, "zombie");
  text += "boss:x stage99_00 10 100 skel\nneed stage99_00 nonsense\n";   // (two bad rows: only they are left out)
  constexpr int kN = 300;
  for (int i = 0; i < kN; i++) row("boss", "stage99_00", i, "skel");
  for (int i = 0; i < kN; i++) row("gate", "stage99_00", 1000 + i, "ghost", " " + std::to_string(i + 1));
  char why[200] = "";
  EXPECT(lr::boss::Parse(text, why, sizeof why) && lr::boss::RowsForTest() == 100 * 400 + 2 * kN, "every good row: %s, %zu",
         why, lr::boss::RowsForTest());
  text = "kinds 2\ntag warpMirror 00000001 1 prompt 0 bad\n";
  auto tag_of = [](int i) { return 0x41410000u + ((0x21u + i / 90) << 8) + 0x21u + i % 90; };
  for (int i = 0; i < kN; i++) {
    char ln[96];
    std::snprintf(ln, sizeof ln, "tag warpMirror %08X 0 prompt 0 mod%d\n", tag_of(i), i);
    text += ln;
  }
  EXPECT(lr::mirrors::Parse(text, why, sizeof why) && lr::mirrors::RowsForTest() == kN, "every good tag: %s", why);

  World w;
  u8* b = w.b();
  w.m.Map(0x41000000, 0x200000);   // (room for the objects and a handle table that holds them)
  w.next_obj = 0x41000000;
  w.table = 0x41180000;
  w.m.W32(0x40017000 + 0xAC, w.table);
  w.m.W32(0x40017000 + 0xB0, w.table + 0x1000 * 16);
  auto small = [&](u32 vt, u32* h) {   // (an object every 0x400: their last field used is +544)
    const u32 o = w.Obj(vt, h);
    w.next_obj = o + 0x400;
    return o;
  };
  lr::StageEnter(b);
  PPCContext c = gen_harness::NewContext(kStack);
  const u32 ns = w.NameAt("skel"), ng = w.NameAt("ghost");
  std::vector<u32> boss(kN), hboss(kN), ghost(kN), hghost(kN), sw(kN), mirror(kN);
  for (int i = 0; i < kN; i++) {
    boss[i] = small(0x821E3000, &hboss[i]);
    lr::BeforeHpSetter(b, boss[i], ns, i, 100);
    lr::Spawned(c, b, ns, i, 100, hboss[i]);
    ghost[i] = small(0x821E3000, &hghost[i]);
    lr::Spawned(c, b, ng, 1000 + i, 100, hghost[i]);
    u32 h;
    sw[i] = small(kSwitchVt, &h);
    lr::SwitchSetup(b, sw[i], 0x45470000u | static_cast<u32>(i + 1));
    mirror[i] = small(kMirrorVt, &h);
    lr::MirrorSetup(b, mirror[i], tag_of(i));
  }
  int damaged = 0, hidden = 0, wait = 0;
  for (int i = 0; i < kN; i++) {
    damaged += w.m.R8(boss[i] + 236) == 1 && lr::RuleBoss(b, boss[i]);
    hidden += lr::MirrorHidden(b, mirror[i]);
    wait += lr::SwitchGate(b, sw[i]) == lr::kGateWait;
  }
  EXPECT(damaged == kN, "every stage boss takes its damage, the 65th too: %d", damaged);
  EXPECT(hidden == kN, "every tagged mirror is hidden: %d", hidden);
  EXPECT(wait == kN, "every switch waits for its own group: %d", wait);
  w.m.W8(ghost[299] + 466, 1);
  EXPECT(lr::SwitchGate(b, sw[299]) == lr::kGateOpen && lr::SwitchGate(b, sw[43]) == lr::kGateWait,
         "group 300 opens alone (its id's low byte is group 44's)");
  for (int i = 0; i < kN - 1; i++) w.m.W8(boss[i] + 466, 1);
  EXPECT(lr::StageClear(b, 1) == 0, "one stage boss of 300 left: no clear");
  w.m.W8(boss[kN - 1] + 466, 1);
  EXPECT(lr::StageClear(b, 0) == 1, "all 300 beaten: the clear");
  lr::StageEnter(b);
  EXPECT(!lr::RuleBoss(b, boss[0]) && !lr::RuleBoss(b, boss[299]), "after the stage enter: no rule bosses");
}

}  // namespace

int main() {
  Equivalence();
  Parsers();
  // the kind files in a folder under %TEMP%, then the module's boot
  wchar_t tmp[MAX_PATH];
  GetTempPathW(MAX_PATH, tmp);
  const std::wstring dir = std::wstring(tmp) + L"hod_test_levelrules_" + std::to_wstring(GetCurrentProcessId());
  WriteKinds(dir);
  SetEnvironmentVariableW(L"HOD_FEATURE_DATA", dir.c_str());
  SetEnvironmentVariableA("HOD_FEATURES", "behaviour, gimmick-tags,boss-rules ");
  lr::Boot();
  {
    World w;
    Mirrors(w);
    BossRules(w);
    EnemyList(w);
  }
  {
    World w;
    Unplaced(w);
  }
  NoPan();
  SharedAndLast();
  Many();   // (last: its tables take the files' place)
  DeleteFileW((dir + L"\\kinds\\gimmick_tags.txt").c_str());
  DeleteFileW((dir + L"\\kinds\\boss_rules.txt").c_str());
  RemoveDirectoryW((dir + L"\\kinds").c_str());
  RemoveDirectoryW(dir.c_str());
  if (g_fail) {
    std::printf("test_levelrules: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_levelrules: all passed\n");
  return 0;
}
