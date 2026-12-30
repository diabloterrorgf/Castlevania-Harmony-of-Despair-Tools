// openhod: the wide current character's copy-ports against the generated originals (src/hod/ports/chars_wide_gen.cpp,
// src/hod/chars/wide_sites.py; HoD Tools OPENHOD_UUID_CONTENT.md §4c.2, row T-recomp-fork-chars-unlimited-wide-id).
//
// Phase 1 (run ids 12-15) must behave exactly as stock. Two fake guest memories start the same (GameData's id and
// position bytes set, with or without a character table, with or without a wide value kept by an earlier store); the
// generated original (gen/chars_wide*.inc) runs on one, the port on the other. Every function they call is a fake that
// logs its name and r3-r6 and answers 0 (sub_82223348 answers GameData), every indirect call a fake that logs the
// address. Both runs must leave the same bytes, the same registers and the same calls. One function per edit kind
// (id / position reads and writes, the id bound and the 1..16 clamp, the id kept through `clrlwi 24`, the replay
// start's task byte pair) and the large equipment and status screens' first instances; the rest of the bundle is
// covered by gen_copyport.py check (each edit by address, matched exactly) and check_port_redirects.py.
// The mastery add's `id - 1 < 16` (bound1, in items_walks.cpp) and the wide rules themselves are test_chars.cpp's.
// -online (row T-recomp-fork-chars-unlimited-online): the lobby member stores and readers (gen/chars_wide_lobby.inc)
// the same way, with the member vector's insert (82402E28) and the removal of a member that left (8247D450); and a pass
// past phase 1: run ids kept wide for the members' +1 while the vector is appended to, grown, shortened, cleared and
// used again (wb_put / wb_get / wb_copy). The member card's 8247D850 / 825A9F38 (one wb_get each, behind the lobby UI's
// and the session's global state) are left to the generator's asm match.
#include "gen_harness.h"

#include <cstring>
#include <string>
#include <vector>

#include "../chars/looks_net.h"
#include "../chars/rowblocks.h"
#include "../net/char_tail.h"

namespace ch = hod::chars;
using gen_harness::GuestMem;
using gen_harness::NewContext;

namespace {
std::vector<std::string>* g_log = nullptr;
u32 g_indirect = 0;

// What a fake answers in r3 other than 0, per function under test (its gates need a callee's yes or a pointer).
struct Answer {
  const char* name;
  u32 value;
};
const Answer* g_answers = nullptr;  // (ends at a null name)

void Fake(const char* name, PPCContext& ctx, u8* base) {
  (void)base;
  if (std::strncmp(name, "__save", 6) == 0 || std::strncmp(name, "__rest", 6) == 0) return;  // (register helpers)
  if (std::strcmp(name, "sub_82223348") == 0) {
    ctx.r3.u64 = ch::kGameData;
    return;
  }
  char buf[160];
  std::snprintf(buf, sizeof buf, "%s %08X %08X %08X %08X", name, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32);
  if (g_log) g_log->push_back(buf);
  ctx.r3.u64 = 0;
  for (const Answer* a = g_answers; a && a->name; ++a)
    if (std::strcmp(a->name, name) == 0) ctx.r3.u64 = a->value;
}
}  // namespace

#define CALLEE(n) \
  extern "C" REX_FUNC(n) { Fake(#n, ctx, base); }
#define PORTED(n) extern "C" REX_FUNC(n);  // (the bundle's ports: chars_wide_gen.cpp)
#include "gen/chars_wide_callees.h"
CALLEE(sub_82441518)  // (chapter_unlocks.cpp's send)
#undef CALLEE
#undef PORTED

static void HodHook_net_leave(PPCRegister&) {}  // (8247D450's mid-asm hook: part of its generated code)
#include "gen/chars_wide.inc"
#include "gen/chars_wide_small.inc"
#include "gen/chars_wide_lobby.inc"
#include "gen/chars_wide_panel.inc"

// the ports (chars_wide_gen.cpp built with HOD_PORT_TEST)
#define PORT(n) extern "C" REX_FUNC(n);
PORT(sub_822233D8) PORT(sub_822244B0) PORT(sub_823E43D0) PORT(sub_823E49A8) PORT(sub_823E60C8) PORT(sub_823E6340)
PORT(sub_823E8F50) PORT(sub_823EE6E0) PORT(sub_82419B78) PORT(sub_824334F8) PORT(sub_82439678) PORT(sub_8247F1A8)
PORT(sub_8247F750) PORT(sub_8247F938)
PORT(sub_82401F10) PORT(sub_824022D0) PORT(sub_824023A8) PORT(sub_82402E28) PORT(sub_8247D450)
PORT(sub_825A4D58) PORT(sub_825A4ED0)
#undef PORT

namespace {

extern "C" REX_FUNC(openhod_test_indirect) {
  char buf[96];
  std::snprintf(buf, sizeof buf, "indirect %08X %08X %08X", g_indirect, ctx.r3.u32, ctx.r4.u32);
  if (g_log) g_log->push_back(buf);
  ctx.r3.u64 = 0;
  (void)base;
}
// A fault in a run (an address outside the fake world): say where, then stop.
u8* g_fault_base = nullptr;
LONG CALLBACK OnFault(EXCEPTION_POINTERS* e) {
  if (e->ExceptionRecord->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && e->ExceptionRecord->NumberParameters >= 2) {
    const auto at = static_cast<uintptr_t>(e->ExceptionRecord->ExceptionInformation[1]);
    const auto b = reinterpret_cast<uintptr_t>(g_fault_base);
    std::printf("FAIL: guest access at %08llX (outside the fake world)\n",
                static_cast<unsigned long long>(at >= b ? at - b : at));
    std::exit(1);
  }
  return EXCEPTION_CONTINUE_SEARCH;
}

PPCFunc* Resolve(u32 guest) {
  g_indirect = guest;
  return &openhod_test_indirect;
}

// The fake world: a null page (code reads through null pointers the fakes answer), the image's data and globals with
// GameData, a stack, a zeroed object block for the functions' r3 / r4.
constexpr u32 kNull = 0, kNullSize = 0x100000;
constexpr u32 kImage = 0x82000000, kImageSize = 0xA00000;
constexpr u32 kStack = 0x7F000000, kStackSize = 0x100000;
constexpr u32 kObj = 0x70000000, kObjSize = 0x10000;
constexpr u32 kTableObj = 0x82800000, kRecords = 0x82810000;

struct World {
  GuestMem m;
  std::vector<std::string> log;
  World() {
    m.Map(kNull, kNullSize);
    m.Map(kImage, kImageSize);
    m.Map(kStack, kStackSize);
    m.Map(kObj, kObjSize);
  }
  void Clear() {
    std::memset(m.base() + kNull, 0, kNullSize);
    std::memset(m.base() + kImage, 0, kImageSize);
    std::memset(m.base() + kStack, 0, kStackSize);
    std::memset(m.base() + kObj, 0, kObjSize);
    log.clear();
  }
};

// the stock table: ids 1-11, a Mod Loader seat 12, Axe Armor 16 (sorted)
void StockTable(GuestMem& m) {
  const u32 ids[] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 16};
  const u32 n = sizeof ids / sizeof ids[0];
  m.W32(ch::kTableGlobal, kTableObj);
  m.W32(kTableObj + ch::kBegin, kRecords);
  m.W32(kTableObj + ch::kEnd, kRecords + n * ch::kRecBytes);
  m.W32(kTableObj + ch::kCapEnd, kRecords + n * ch::kRecBytes);
  for (u32 i = 0; i < n; ++i) m.W32(kRecords + i * ch::kRecBytes, ids[i]);
  m.W32(ch::kGameData + ch::kListedCount, n - 1);
}

struct Case {
  u32 id, pos;
  bool table, kept;
};

using Prep = void (*)(GuestMem&, const Case&);

void Setup(World& w, const Case& c, Prep prep) {
  w.Clear();
  if (c.table) StockTable(w.m);
  w.m.W8(ch::kGameData + ch::kCurId, u8(c.id));
  w.m.W8(ch::kGameData + ch::kCurPosition, u8(c.pos));
  w.m.W8(ch::kGameData + 4034, 3);  // (the colour)
  if (prep) prep(w.m, c);
}

// The state each function's gates need before it reaches its wide sites (read from the generated bodies' early exits).
// The online session chain: global 8291D954 -> A, *A = B (the session), B+832 = local member index 0, member slot
// B+(0+100)*8 = Q, Q+128 = the session state (34 = stage start, 35 = replay start).
constexpr u32 kSessionGlobal = 0x8291D954, kTaskGlobal = 0x8291D9C0;
void SessionChain(GuestMem& m, u32 state) {
  m.W32(kSessionGlobal, kObj + 0x1000);
  m.W32(kObj + 0x1000, kObj + 0x1100);
  m.W32(kObj + 0x1100 + 832, 0);
  m.W32(kObj + 0x1100 + 800, kObj + 0x1400);
  m.W32(kObj + 0x1400 + 128, state);
}
// 823E8F50: the screen is open (obj +436).
void PrepEquipScreen(GuestMem& m, const Case&) { m.W8(kObj + 436, 1); }
// 824334F8 / 82439678: the list is open (+428), has one entry (+404 begin, +408 end), not in its busy state (+448 = 0).
void PrepEquipList(GuestMem& m, const Case&) {
  m.W8(kObj + 428, 1);
  m.W32(kObj + 404, kObj + 0x3000);
  m.W32(kObj + 408, kObj + 0x3004);
}
// 8247F1A8: session state 34; 82441B00 says yes; 824021F8 answers the lobby member's record, whose byte +1 is the id.
void PrepStageStart(GuestMem& m, const Case& c) {
  SessionChain(m, 34);
  m.W8(kObj + 0x601, u8(c.id));
}
const Answer kStageStartAnswers[] = {{"sub_82441B00", 1}, {"sub_824021F8", kObj + 0x600}, {nullptr, 0}};
// 8247F750: the replay task (+72) holds a position (+21) and an id (+22); the id byte nonzero takes the restore path.
void PrepReplayEnd(GuestMem& m, const Case& c) {
  m.W32(kObj + 72, kObj + 0x400);
  m.W8(kObj + 0x400 + 21, u8(c.pos));
  m.W8(kObj + 0x400 + 22, u8(c.id));
}
// 8247F938: task state 3 (+8), already shown (+12), session state 35 (replay start); the replay's character comes from
// global 8291D9C0 -> R, R+36 -> S, S+1624.
void PrepReplayStart(GuestMem& m, const Case& c) {
  m.W32(kObj + 8, 3);
  m.W8(kObj + 12, 1);
  SessionChain(m, 35);
  m.W32(kTaskGlobal, kObj + 0x700);
  m.W32(kObj + 0x700 + 36, kObj + 0x800);
  m.W8(kObj + 0x800 + 1624, u8(c.id));
}

// The lobby object's member vector (+284 begin, +288 end, +292 capacity end) of 40-byte entries: +0 the member id, +1 the
// character.
constexpr u32 kMembersBegin = 284, kMembersEnd = 288, kMembersCap = 292, kMemberBytes = 40, kLobbyOff = 19228;

// The lobby (r3 = kObj): its lock object (+296; +28 = 0: no lock calls) and two 40-byte members (+284 / +288): member
// id 0 (r4's low byte: the store finds it when pos is 0, else no member matches and the new-member path runs) with
// character 5, and member 7 with the case's id byte.
void PrepLobby(GuestMem& m, const Case& c) {
  m.W32(kObj + 296, kObj + 0x900);
  m.W32(kObj + kMembersBegin, kObj + 0x600);
  m.W32(kObj + kMembersEnd, kObj + 0x600 + 2 * kMemberBytes);
  m.W8(kObj + 0x600, c.pos == 0 ? 0 : 0x44);
  m.W8(kObj + 0x601, 5);
  m.W8(kObj + 0x602, 3);
  m.W8(kObj + 0x628, 7);
  m.W8(kObj + 0x629, u8(c.id));
  m.W8(kObj + 0x62A, 1);
}
// The same vector with room for more, or full (the insert 82402E28: in place, or into a new block); GameData points at it
// (8247D450).
void PrepLobbyRoom(GuestMem& m, const Case& c) {
  PrepLobby(m, c);
  for (u32 k = 8; k < kMemberBytes; ++k) m.W8(kObj + 0x600 + k, u8(k)), m.W8(kObj + 0x628 + k, u8(0x80 + k));
  m.W32(kObj + kMembersCap, kObj + 0x600 + 10 * kMemberBytes);
  m.W32(ch::kGameData + kLobbyOff, kObj);
  m.W8(kObj + 0x200, 9);  // (the element to insert: member 9)
  m.W8(kObj + 0x201, u8(c.id));
}
void PrepLobbyFull(GuestMem& m, const Case& c) {
  PrepLobbyRoom(m, c);
  m.W32(kObj + kMembersCap, kObj + 0x600 + 2 * kMemberBytes);
}
const Answer kGrowAnswers[] = {{"sub_825FC4B0", kObj + 0x3000}, {nullptr, 0}};
const Answer kLeaveAnswers[] = {{"sub_824021F8", kObj + 0x600}, {nullptr, 0}};

// The stage HUD panel (the constructor is test_widescreen_ports.cpp's): its character byte +156 is the case's id. The
// refresh 825A4ED0 runs when the panel is armed (+157) and takes each of the six textures whose load is over (global
// 8291D9E8 -> T, T+8 -> the 52-byte entries, +24 the state: 0, 5 and 7 pass, any other waits for the next call; the panel's
// +4 + i * 4 the entry numbers, all 0 here).
constexpr u32 kPanelChar = 156, kPanelArmed = 157, kTextures = 0x8291D9E8;
void PrepPanel(GuestMem& m, const Case& c) {
  m.W8(kObj + kPanelChar, u8(c.id));
  m.W8(kObj + kPanelArmed, 1);
  m.W32(kTextures, kObj + 0x400);
  m.W32(kObj + 0x400 + 8, kObj + 0x500);
  m.W32(kObj + 0x500 + 24, 5);
}

using Fn = void (*)(PPCContext&, u8*);
int g_runs = 0;
uint32_t g_hits = 0;

uint32_t Hits() {
  const auto& c = ch::CurrentCounters();
  return c.id_reads + c.pos_reads + c.id_writes + c.pos_writes + c.bounds + c.keeps + c.byte_puts + c.byte_gets +
         c.byte_copies;
}

void Compare(const char* name, Fn gen, Fn port, u32 r3, Prep prep, const Case& c, World& a, World& b, u32 r4 = 0,
             u32 r5 = 0) {
  Setup(a, c, prep);
  Setup(b, c, prep);
  PPCContext ca = NewContext(kStack + kStackSize - 0x1000), cb = ca;
  ca.r3.u64 = cb.r3.u64 = r3;
  ca.r4.u64 = cb.r4.u64 = r4 ? r4 : kObj + 0x200;
  ca.r5.u64 = cb.r5.u64 = r5 ? r5 : c.id;
  ch::ResetCurrent();
  g_fault_base = a.m.base();
  g_log = &a.log;
  gen(ca, a.m.base());
  ch::ResetCurrent();
  if (c.kept) ch::SetCurrent(b.m.base(), c.id, c.pos);  // (a value kept by an earlier store: the same bytes)
  const uint32_t before = Hits();
  g_fault_base = b.m.base();
  g_log = &b.log;
  port(cb, b.m.base());
  g_log = nullptr;
  g_hits += Hits() - before;
  ++g_runs;
  const struct {
    u32 addr, size;
  } ranges[] = {{kNull, kNullSize}, {kImage, kImageSize}, {kStack, kStackSize}, {kObj, kObjSize}};
  for (const auto& r : ranges) {
    const u32 d = GuestMem::FirstDiff(a.m, b.m, r.addr, r.size);
    EXPECT(d == 0, "%s id %u pos %u table %d kept %d: memory differs at %08X (gen %02X, port %02X)", name, c.id, c.pos,
           c.table, c.kept, d, a.m.R8(d), b.m.R8(d));
  }
  EXPECT(std::memcmp(&ca, &cb, sizeof ca) == 0, "%s id %u pos %u table %d kept %d: registers differ (r3 %08X / %08X)",
         name, c.id, c.pos, c.table, c.kept, ca.r3.u32, cb.r3.u32);
  EXPECT(a.log == b.log, "%s id %u pos %u table %d kept %d: calls differ (%zu / %zu)", name, c.id, c.pos, c.table,
         c.kept, a.log.size(), b.log.size());
  if (a.log != b.log) {
    for (size_t i = 0; i < a.log.size() || i < b.log.size(); ++i) {
      const std::string x = i < a.log.size() ? a.log[i] : "-", y = i < b.log.size() ? b.log[i] : "-";
      if (x != y) {
        std::printf("  call %zu: gen %s / port %s\n", i, x.c_str(), y.c_str());
        break;
      }
    }
  }
}

}  // namespace

// A lobby with looks (chars/looks_net.h): the host's check of a pick. Member 0 and member 7 play character 5; this PC is
// member 0 (the host); member 7 or the host picks.
static void Looks(World& b) {
  namespace lk = ch::looks;
  namespace ct = hod::net::chartail;
  auto uuid = [](u8 n) {
    lk::Uuid u;
    if (n) u.b[0] = 0xC4, u.b[15] = n;
    return u;
  };
  static lk::Uuid own;
  static int self;
  lk::SetOwnLook([](u8*) { return own; });
  auto message = [&](u8 op, u32 len, u8 look) {
    std::vector<u8> m(len, 0);
    m[1] = op;
    const lk::Uuid u = uuid(look);
    std::memcpy(m.data() + len - 16, u.b, 16);
    return m;
  };
  struct Row {
    const char* what;
    bool host_picks;
    u8 host_color, host_look, guest_color, guest_look, pick_color, pick_look;
    bool taken;
  };
  const Row rows[] = {
      // no look: the game's rule
      {"a guest, the host's color", false, 3, 0, 1, 0, 3, 0, true},
      {"a guest, a free color", false, 3, 0, 1, 0, 4, 0, false},
      {"the host, the guest's color", true, 3, 0, 1, 0, 1, 0, true},
      {"the host, its own color again", true, 3, 0, 1, 0, 3, 0, false},
      // looks: the same one only, whatever its base color is
      {"a guest, the host's look", false, 3, 8, 1, 0, 3, 8, true},
      {"a guest, the host's look with another base", false, 3, 8, 1, 0, 5, 8, true},
      {"a guest, another look of the same base", false, 3, 8, 1, 0, 3, 9, false},
      {"a guest, the base color of the host's look", false, 3, 8, 1, 0, 3, 0, false},
      {"a guest, a look whose base the host has as a color", false, 3, 0, 1, 0, 3, 9, false},
      {"a guest, its own look again", false, 3, 0, 1, 9, 1, 9, false},
      {"the host, the guest's look", true, 3, 0, 1, 9, 1, 9, true},
      {"the host, another look", true, 3, 0, 1, 9, 1, 8, false},
      {"the host, the base color of the guest's look", true, 3, 0, 1, 9, 1, 0, false},
      {"the host, its own look again", true, 3, 8, 1, 9, 3, 8, false},
  };
  // (each row without the host's member id known, as before looksync gives it, then as member 0, the host)
  for (int pass = 0; pass < 2; ++pass)
  for (const Row& r : rows) {
    self = pass ? 0 : -1;
    lk::SetHostSelf(pass ? +[] { return self; } : nullptr);
    Setup(b, Case{5, 0, true, false}, PrepLobby);
    ch::ResetCurrent();
    u8* base = b.m.base();
    b.m.W8(kObj + 0x602, r.host_color);
    b.m.W8(kObj + 0x62A, r.guest_color);
    lk::LobbyOver();
    own = uuid(r.host_look);
    lk::SetPending(uuid(r.host_picks ? r.pick_look : 0x55));  // (the host's open picker says nothing about a guest's pick)
    lk::Uuid got;
    auto m = message(1, 13 + ct::kTailBytes, r.guest_look);
    EXPECT(lk::Receive(7, 5, m.data(), u32(m.size()), -1, &got) == lk::Heard::kMember, "%s: no member message", r.what);
    if (!r.host_picks) {
      m = message(2, ct::kPickBytes, r.pick_look);
      EXPECT(lk::Receive(7, 5, m.data(), u32(m.size()), 0, &got) == lk::Heard::kPick && got == uuid(r.pick_look),
             "%s: no pick", r.what);
    }
    PPCContext c = NewContext(kStack + kStackSize - 0x1000);
    c.r3.u64 = kObj;
    c.r4.u64 = r.host_picks ? 0 : 7;
    c.r5.u64 = 5;
    c.r6.u64 = r.pick_color;
    g_fault_base = base;
    sub_824022D0(c, base);
    const u32 rec = r.host_picks ? kObj + 0x600 : kObj + 0x628;
    const u8 before = r.host_picks ? r.host_color : r.guest_color;
    EXPECT((c.r3.u32 & 0xFF) == u32(r.taken), "%s: taken %u", r.what, c.r3.u32);
    EXPECT(b.m.R8(rec + 2) == (r.taken ? before : r.pick_color), "%s: the record's color is %u", r.what, b.m.R8(rec + 2));
    EXPECT(lk::MemberLook(7) == uuid(!r.host_picks && !r.taken ? r.pick_look : r.guest_look), "%s: the guest's look", r.what);
    EXPECT(lk::MemberLook(0).IsNil(), "%s: the host's own look is kept as a member's", r.what);
  }
  // The host's check right after a pick (T-recomp-fork-looks-rest): `picker` asks for `look` in `color`; taken?
  auto decide = [&](u32 picker, u8 color, u8 look) {
    u8* base = b.m.base();
    if (picker == u32(self)) {
      lk::SetPending(uuid(look));
    } else {
      lk::SetPending(uuid(0x55));  // (the host's open picker stands elsewhere)
      lk::Uuid got;
      const auto m = message(2, ct::kPickBytes, look);
      EXPECT(lk::Receive(picker, 5, m.data(), u32(m.size()), self, &got) == lk::Heard::kPick, "no pick");
    }
    PPCContext c = NewContext(kStack + kStackSize - 0x1000);
    c.r3.u64 = kObj;
    c.r4.u64 = picker;
    c.r5.u64 = 5;
    c.r6.u64 = color;
    g_fault_base = base;
    sub_824022D0(c, base);
    return (c.r3.u32 & 0xFF) != 0;
  };
  auto lobby = [&](u8 host_color, u8 guest_color) {
    Setup(b, Case{5, 0, true, false}, PrepLobby);
    ch::ResetCurrent();
    b.m.W8(kObj + 0x602, host_color);
    b.m.W8(kObj + 0x62A, guest_color);
    lk::LobbyOver();
  };
  lk::SetHostSelf([] { return self; });
  // the host (member 0) wears look 9 and picks look 8: until its commit changes OwnLook, look 8 is the host's
  self = 0;
  lobby(3, 1);
  own = uuid(9);
  EXPECT(!decide(0, 3, 8), "the host's own pick of look 8");
  EXPECT(decide(7, 5, 8), "right after the host's pick: a guest asks for the host's new look");
  EXPECT(!decide(7, 5, 9), "right after the host's pick: a guest asks for the host's old look");
  own = uuid(8);  // (the commit)
  EXPECT(decide(7, 4, 8), "after the commit: the host's look");
  own = uuid(10);  // (a later change without a pick here)
  EXPECT(!decide(7, 4, 8), "the grant is forgotten once OwnLook moved on");
  EXPECT(decide(7, 4, 10), "... and OwnLook counts");
  // ... also when nobody picks between the commit and the way back to the old look, in a later lobby (none tells looks of its
  // end): the commit's own message is enough. One before the commit leaves the grant.
  lobby(3, 1);
  own = uuid(9);
  EXPECT(!decide(0, 3, 8), "the host picks look 8 over look 9");
  EXPECT(lk::StateOwnLook(b.m.base()) == uuid(9), "a message before the commit states the old look");
  EXPECT(decide(7, 5, 8), "... and the granted look still stands for the host");
  own = uuid(8);
  EXPECT(lk::StateOwnLook(b.m.base()) == uuid(8), "the commit's message");
  own = uuid(9);  // (back to look 9 offline; then this PC hosts again)
  EXPECT(!decide(7, 5, 8), "a later lobby: look 8 is free");
  EXPECT(decide(7, 5, 9), "a later lobby: look 9 is the host's");
  // a guest's pick from an earlier lobby (member 7 picked look 9 while this PC was member 0, the host) is not this PC's
  // own when it hosts later as member 7
  lobby(3, 1);
  own = uuid(0);
  EXPECT(!decide(7, 2, 9), "lobby 1: member 7 picks look 9");
  {
    lk::Uuid got;
    const auto m = message(1, 13 + ct::kTailBytes, 8);
    lk::Receive(0, 5, m.data(), u32(m.size()), -1, &got);  // (lobby 2: member 0 wears look 8)
  }
  self = 7;
  EXPECT(decide(7, 1, 8), "lobby 2: the host (member 7) picks member 0's look 8");
  EXPECT(!decide(7, 1, 9), "lobby 2: the host picks look 9");
  // a guest's pick with no message heard asks for no look, never the host's open picker
  self = 0;
  lobby(3, 1);
  own = uuid(0);
  lk::SetMember(0, lk::Uuid{});
  {
    PPCContext c = NewContext(kStack + kStackSize - 0x1000);
    lk::SetPending(uuid(8));
    own = uuid(8);
    c.r3.u64 = kObj, c.r4.u64 = 7, c.r5.u64 = 5, c.r6.u64 = 5;
    g_fault_base = b.m.base();
    sub_824022D0(c, b.m.base());
    EXPECT((c.r3.u32 & 0xFF) == 0, "a guest's pick without its message: no look, the host's look 8 is free");
  }
  lk::SetHostSelf(nullptr);
  own = lk::Uuid{};
  std::printf("ok   -online: right after the host's own pick, a pick kept from another lobby\n");
  // what a message says replaces what was known; a pick is the host's only; a wrong length is no look; leaving forgets
  lk::LobbyOver();
  lk::Uuid got;
  auto hear = [&](u8 op, u32 len, u8 look, int host) {
    const auto m = message(op, len, look);
    return lk::Receive(7, 5, m.data(), len, host, &got);
  };
  EXPECT(hear(0, 14 + ct::kTailBytes, 8, -1) == lk::Heard::kMember && lk::MemberLook(7) == uuid(8), "sub-op 0");
  EXPECT(hear(4, 13 + ct::kTailBytes, 9, -1) == lk::Heard::kMember && lk::MemberLook(7) == uuid(9), "sub-op 4");
  EXPECT(hear(2, ct::kPickBytes, 8, -1) == lk::Heard::kNothing && lk::MemberLook(7) == uuid(9), "a pick, not the host");
  EXPECT(hear(5, 16 + 9, 8, 0) == lk::Heard::kNothing && lk::MemberLook(7) == uuid(9), "sub-op 5");
  EXPECT(hear(2, ct::kPickBytes + 1, 8, 0) == lk::Heard::kPick && got.IsNil(), "a pick of another length");
  EXPECT(hear(1, 13 + ct::kTailBytes, 0, -1) == lk::Heard::kMember && lk::MemberLook(7).IsNil(), "none");
  EXPECT(hear(1, 13 + ct::kTailBytes, 8, -1) == lk::Heard::kMember && lk::MemberLook(7) == uuid(8), "again");
  EXPECT(hear(1, 13 + ct::kTailBytes - 16, 8, -1) == lk::Heard::kMember && lk::MemberLook(7).IsNil(), "protocol 14's length");
  hear(1, 13 + ct::kTailBytes, 8, -1);
  lk::MemberLeft(7);
  EXPECT(lk::MemberLook(7).IsNil(), "a member that left");
  lk::SetPending(lk::Uuid{});
  lk::SetOwnLook(nullptr);
  std::printf("ok   -online: a look is taken only by the same look, a color only by a color\n");
}

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  gen_harness::g_resolve = &Resolve;
  AddVectoredExceptionHandler(1, &OnFault);
  World a, b;
  const struct {
    const char* name;
    Fn gen, port;
    u32 r3 = kObj;  // (the first argument: an object, or a small index)
    Prep prep = nullptr;
    const Answer* answers = nullptr;
    u32 r4 = 0, r5 = 0;  // (0: the object block + 0x200; the case's id)
  } fns[] = {
      {"sub_822233D8 (reset: id/pos writes)", gen_sub_822233D8, sub_822233D8},
      {"sub_822244B0 (save -> GameData: keep_id, id/pos writes)", gen_sub_822244B0, sub_822244B0},
      {"sub_823E43D0 (id read)", gen_sub_823E43D0, sub_823E43D0},
      {"sub_823E49A8 (pos read)", gen_sub_823E49A8, sub_823E49A8, 3},
      {"sub_823E60C8 (id reads, bounds)", gen_sub_823E60C8, sub_823E60C8},
      {"sub_823E6340 (id read, bound)", gen_sub_823E6340, sub_823E6340},
      {"sub_823E8F50 (equipment screen)", gen_sub_823E8F50, sub_823E8F50, kObj, PrepEquipScreen},
      {"sub_823EE6E0 (status screen: pos read, id reads)", gen_sub_823EE6E0, sub_823EE6E0},
      {"sub_82419B78 (the 1..16 clamp)", gen_sub_82419B78, sub_82419B78},
      {"sub_824334F8 (equipment list)", gen_sub_824334F8, sub_824334F8, kObj, PrepEquipList},
      {"sub_82439678 (equipment list, 2)", gen_sub_82439678, sub_82439678, kObj, PrepEquipList},
      {"sub_8247F1A8 (stage start: id from the lobby member, position)", gen_sub_8247F1A8, sub_8247F1A8, kObj,
       PrepStageStart, kStageStartAnswers},
      {"sub_8247F750 (replay end: task bytes back)", gen_sub_8247F750, sub_8247F750, kObj, PrepReplayEnd},
      {"sub_8247F938 (replay start: task bytes, lookup position)", gen_sub_8247F938, sub_8247F938, kObj,
       PrepReplayStart},
      {"sub_82401F10 (lobby: a member's record stored)", gen_sub_82401F10, sub_82401F10, kObj, PrepLobby},
      {"sub_824022D0 (lobby: a pick stored)", gen_sub_824022D0, sub_824022D0, kObj, PrepLobby},
      {"sub_824023A8 (lobby: a join stored)", gen_sub_824023A8, sub_824023A8, kObj, PrepLobby},
      {"sub_82402E28 (members: insert at the front)", gen_sub_82402E28, sub_82402E28, kObj + 280, PrepLobbyRoom, nullptr,
       kObj + 0x600, kObj + 0x200},
      {"sub_82402E28 (members: insert at the end)", gen_sub_82402E28, sub_82402E28, kObj + 280, PrepLobbyRoom, nullptr,
       kObj + 0x650, kObj + 0x200},
      {"sub_82402E28 (members: grow, insert in the middle)", gen_sub_82402E28, sub_82402E28, kObj + 280, PrepLobbyFull,
       kGrowAnswers, kObj + 0x628, kObj + 0x200},
      {"sub_8247D450 (a member left: the first)", gen_sub_8247D450, sub_8247D450, 0, PrepLobbyRoom, kLeaveAnswers},
      {"sub_825A4D58 (the HUD panel's art)", gen_sub_825A4D58, sub_825A4D58, kObj, PrepPanel},
      {"sub_825A4ED0 (the HUD panel's art, loaded)", gen_sub_825A4ED0, sub_825A4ED0, kObj, PrepPanel},
  };
  const u32 ids[] = {0, 1, 5, 11, 12, 15, 16, 0x20, 0xFF};
  const u32 poss[] = {0, 11, 0xFF};
  for (const auto& f : fns) {
    const int fail0 = g_fail;
    const uint32_t hits0 = g_hits;
    if (std::getenv("HOD_TEST_VERBOSE")) std::printf("... %s\n", f.name);
    g_answers = f.answers;
    for (bool table : {false, true})
      for (bool kept : {false, true})
        for (u32 id : ids)
          for (u32 pos : poss)
            Compare(f.name, f.gen, f.port, f.r3, f.prep, Case{id, pos, table, kept}, a, b, f.r4, f.r5);
    g_answers = nullptr;
    // every function reaches its edited sites on some case (else the comparison proves nothing about them)
    EXPECT(g_hits > hits0, "%s: no wide site was reached", f.name);
    std::printf("%s %s: %u wide calls\n", g_fail == fail0 ? "ok  " : "FAIL", f.name, g_hits - hits0);
  }
  std::printf("%d runs\n", g_runs);
  // Past phase 1 (rowblocks.h, -rows): the current character is run id 0x120 with a block of its own. Each port runs
  // with it; its row accesses must reach the block, and the stock address of id 0x120's rows (past the 16 stock rows,
  // inside other save fields) must stay untouched.
  {
    constexpr u32 kRun = 0x120, kBlock = kObj + 0x8000;
    ch::SetRunIdRule([](uint32_t id) { return id >= 0x120 && (id & 0xFF) >= 0x20; });
    uint32_t remaps = 0;
    for (const auto& f : fns) {
      Setup(b, Case{kRun, 13, true, false}, f.prep);
      g_answers = f.answers;
      // the table gets the run id's record, the block a pattern
      const u32 n = 14;
      b.m.W32(kTableObj + ch::kEnd, kRecords + n * ch::kRecBytes);
      b.m.W32(kTableObj + ch::kCapEnd, kRecords + n * ch::kRecBytes);
      b.m.W32(kRecords + 13 * ch::kRecBytes, kRun);
      for (u32 k = 0; k < ch::kRowBlockBytes; ++k) b.m.W8(kBlock + k, u8(k * 7 + 1));
      ch::ResetCurrent();
      ch::ClearRowBlocks();
      ch::SetRowBlock(kRun, kBlock);
      ch::SetCurrent(b.m.base(), kRun, 13);
      ch::ResetRowCounters();
      PPCContext c = NewContext(kStack + kStackSize - 0x1000);
      c.r3.u64 = f.r3;
      c.r4.u64 = f.r4 ? f.r4 : kObj + 0x200;
      c.r5.u64 = f.r5 ? f.r5 : kRun;
      g_fault_base = b.m.base();
      f.port(c, b.m.base());
      g_answers = nullptr;
      remaps += ch::RowRemaps();
      for (u32 fi = 0; fi < 9; ++fi) {
        const auto& at = ch::kRowFieldAt[fi];
        const u32 stock = ch::kSaveModel + at.model_off + (kRun - 1) * at.bytes;
        bool clean = true;
        for (u32 k = 0; k < at.bytes; ++k) clean = clean && b.m.R8(stock + k) == 0;
        EXPECT(clean, "%s: run id 0x120's stock row address of field %u was written", f.name, fi);
      }
      std::printf("ok   %s: run id 0x120: %u row accesses, %u to its block\n", f.name, ch::RowCalls(), ch::RowRemaps());
    }
    EXPECT(remaps > 0, "no port reached run id 0x120's block");
    // the save's selection into GameData (822244B0): a wide selection stays (its `id < 16` would pick the first record);
    // the unequip (82224A50: r3 the model, r4 the id, r5 the slot) reaches the block past its `id < 16`
    {
      Setup(b, Case{1, 0, true, false}, nullptr);
      u8* base = b.m.base();
      b.m.W32(kTableObj + ch::kEnd, kRecords + 14 * ch::kRecBytes);
      b.m.W32(kTableObj + ch::kCapEnd, kRecords + 14 * ch::kRecBytes);
      b.m.W32(kRecords + 13 * ch::kRecBytes, kRun);
      for (u32 k = 0; k < ch::kRowBlockBytes; ++k) b.m.W8(kBlock + k, u8(k * 7 + 1));
      ch::ResetCurrent();
      ch::SetRowBlock(kRun, kBlock);
      ch::PutWideByte(base, ch::kSaveModel + 0x32C8, kRun, ch::Narrow::kId);
      const Answer at13[] = {{"sub_8245C6E8", 13}, {nullptr, 0}};
      g_answers = at13;
      g_fault_base = base;
      PPCContext c = NewContext(kStack + kStackSize - 0x1000);
      sub_822244B0(c, base);
      EXPECT(ch::CurrentId(base) == kRun && ch::CurrentPosition(base) == 13 &&
                 ch::GetWideByte(base, ch::kSaveModel + 0x32C8) == kRun,
             "822244B0: current %X at %u, selected %X, not 0x120 at 13", ch::CurrentId(base), ch::CurrentPosition(base),
             ch::GetWideByte(base, ch::kSaveModel + 0x32C8));
      EXPECT(b.m.R8(ch::kGameData + 4034) == b.m.R8(kBlock + 289), "822244B0: the colour is not the block's");
      g_answers = nullptr;
      c = NewContext(kStack + kStackSize - 0x1000);
      c.r3.u64 = ch::kSaveModel;
      c.r4.u64 = kRun;
      c.r5.u64 = 3;
      sub_82224A50(c, base);
      EXPECT(b.m.R32(kBlock + 12) == 0 && b.m.R8(kBlock + 11) != 0 && b.m.R8(kBlock + 16) != 0,
             "82224A50: slot 3 of the block is %08X, not cleared alone", b.m.R32(kBlock + 12));
    }
    ch::ClearRowBlocks();
    ch::SetRunIdRule(nullptr);
    ch::ResetCurrent();
  }
  // Past phase 1, -online: run id 0x120 in a lobby member's +1.
  {
    constexpr u32 kRun = 0x120;
    ch::SetRunIdRule([](uint32_t id) { return id >= 0x120 && (id & 0xFF) >= 0x20; });
    Setup(b, Case{1, 0, true, false}, PrepLobby);
    const u32 n = 14;
    b.m.W32(kTableObj + ch::kEnd, kRecords + n * ch::kRecBytes);
    b.m.W32(kTableObj + ch::kCapEnd, kRecords + n * ch::kRecBytes);
    b.m.W32(kRecords + 13 * ch::kRecBytes, kRun);
    u8* base = b.m.base();
    ch::ResetCurrent();
    // an existing member's record (82401F10, member 0): +1 gets the narrow byte, the run id kept for it
    PPCContext c = NewContext(kStack + kStackSize - 0x1000);
    c.r3.u64 = kObj;
    c.r4.u64 = 0;
    c.r5.u64 = kRun;
    c.r6.u64 = 2;
    g_fault_base = base;
    sub_82401F10(c, base);
    EXPECT(b.m.R8(kObj + 0x601) == ch::kNarrowId && ch::GetWideByte(base, kObj + 0x601) == kRun,
           "82401F10: member +1 is %02X / %X, not the narrow byte / 0x120", b.m.R8(kObj + 0x601),
           ch::GetWideByte(base, kObj + 0x601));
    // The member vector over a lobby's life: six members join with run ids of their own (two in place, then the vector
    // is full and grows), each entry's character wide; the local player's pick; members leave from the front and the
    // middle; the vector cleared and used again by official characters and other run ids.
    {
      const u32 runs[] = {0x120, 0x121, 0x1FF, 0x220, 0x221, 0x33F};  // (low bytes 20, 21, FF, 20, 21, 3F)
      b.m.W32(kTableObj + ch::kEnd, kRecords + 19 * ch::kRecBytes);
      b.m.W32(kTableObj + ch::kCapEnd, kRecords + 19 * ch::kRecBytes);
      for (u32 i = 0; i < 6; ++i) b.m.W32(kRecords + (13 + i) * ch::kRecBytes, runs[i]);
      ch::ResetCurrent();
      b.m.W32(ch::kGameData + kLobbyOff, kObj);
      b.m.W32(kObj + kMembersEnd, kObj + 0x600);
      b.m.W32(kObj + kMembersCap, kObj + 0x600 + 2 * kMemberBytes);
      u32 next_block = kObj + 0x3000;
      auto call = [&](Fn fn, u32 r3, u32 r4, u32 r5, u32 r6) {
        const Answer answers[] = {{"sub_825FC4B0", next_block}, {"sub_824021F8", 0}, {nullptr, 0}};
        g_answers = answers;
        const u32 before = b.m.R32(kObj + kMembersBegin);
        PPCContext x = NewContext(kStack + kStackSize - 0x1000);
        x.r3.u64 = r3;
        x.r4.u64 = r4;
        x.r5.u64 = r5;
        x.r6.u64 = r6;
        fn(x, base);
        g_answers = nullptr;
        if (b.m.R32(kObj + kMembersBegin) != before) next_block += 0x400;  // (it grew)
      };
      auto members = [&] {
        std::string s;
        for (u32 m = b.m.R32(kObj + kMembersBegin); m < b.m.R32(kObj + kMembersEnd); m += kMemberBytes) {
          char t[32];
          std::snprintf(t, sizeof t, "%u:%X ", b.m.R8(m), ch::GetWideByte(base, m + 1));
          s += t;
        }
        return s;
      };
      auto expect = [&](const char* what, const std::string& want) {
        const std::string got = members();
        EXPECT(got == want, "%s: the members are %s, not %s", what, got.c_str(), want.c_str());
      };
      for (u32 i = 0; i < 6; ++i) call(i % 2 ? Fn(sub_824023A8) : Fn(sub_82401F10), kObj, 10 + i, runs[i], 0);
      expect("six joins", "10:120 11:121 12:1FF 13:220 14:221 15:33F ");
      EXPECT(next_block > kObj + 0x3000, "the vector never grew");
      call(sub_824022D0, kObj, 12, 0x121, 1);  // member 12 picks another character
      expect("a pick", "10:120 11:121 12:121 13:220 14:221 15:33F ");
      call(sub_8247D450, 10, 0, 0, 0);
      expect("the first left", "11:121 12:121 13:220 14:221 15:33F ");
      call(sub_8247D450, 13, 0, 0, 0);
      expect("one in the middle left", "11:121 12:121 14:221 15:33F ");
      call(sub_82401F10, kObj, 14, 3, 0);  // member 14 takes an official character
      expect("an official pick", "11:121 12:121 14:3 15:33F ");
      call(sub_8247D450, 15, 0, 0, 0);
      expect("the last left", "11:121 12:121 14:3 ");
      b.m.W32(kObj + kMembersEnd, b.m.R32(kObj + kMembersBegin));  // (82402278: the clear)
      call(sub_82401F10, kObj, 20, 5, 0);
      call(sub_824023A8, kObj, 21, 0x1FF, 0);
      call(sub_82401F10, kObj, 22, 0x444, 0);  // (no character here has it: its low byte, no character either)
      expect("used again", "20:5 21:1FF 22:44 ");
      // a byte the copy brought in raw (the same 0x20) has nothing kept: no character, never the one before it
      const u32 m0 = b.m.R32(kObj + kMembersBegin);
      ch::PutWideByte(base, m0 + 1, 0x120, ch::Narrow::kId);
      ch::ForgetWideByte(m0 + 1);
      EXPECT(ch::GetWideByte(base, m0 + 1) == ch::kNarrowId, "a forgotten byte is still %X", ch::GetWideByte(base, m0 + 1));
    }
    // the replay's stage start (8247F938): the recorded character is read wide from the header, the live one kept
    {
      Setup(b, Case{1, 0, true, false}, PrepReplayStart);
      b.m.W32(kTableObj + ch::kEnd, kRecords + 14 * ch::kRecBytes);
      b.m.W32(kTableObj + ch::kCapEnd, kRecords + 14 * ch::kRecBytes);
      b.m.W32(kRecords + 13 * ch::kRecBytes, kRun);
      ch::ResetCurrent();
      ch::SetCurrent(base, 1, 0);
      ch::PutWideByte(base, kObj + 0x800 + 1624, kRun, ch::Narrow::kId);
      const Answer at13[] = {{"sub_8245C6E8", 13}, {nullptr, 0}};
      g_answers = at13;
      PPCContext x = NewContext(kStack + kStackSize - 0x1000);
      x.r3.u64 = kObj;
      x.r4.u64 = kObj + 0x200;
      sub_8247F938(x, base);
      g_answers = nullptr;
      EXPECT(ch::CurrentId(base) == kRun && ch::CurrentPosition(base) == 13, "8247F938: the stage starts as %X at %u",
             ch::CurrentId(base), ch::CurrentPosition(base));
    }
    std::printf("ok   -online: run ids kept for the lobby members' +1 through every copy of the vector\n");
    Looks(b);
    ch::SetRunIdRule(nullptr);
    ch::ResetCurrent();
  }
  // Past phase 1, the stage HUD panel: both readers look the run id kept for +156 up, and give the string assign the path
  // of its record (a lookup of the byte alone finds none, and the assign reads guest address 0).
  {
    ch::SetRunIdRule([](uint32_t id) { return id >= 0x120 && (id & 0xFF) >= 0x20; });
    const struct {
      const char* name;
      Fn fn;
    } readers[] = {{"825A4D58", sub_825A4D58}, {"825A4ED0", sub_825A4ED0}};
    const int fail0 = g_fail;
    for (const auto& r : readers)
      for (const u32 run : {0x120u, 0x13Fu, 0x1FFu, 0x220u, 5u}) {
        Setup(b, Case{1, 0, true, false}, PrepPanel);
        b.m.W32(kTableObj + ch::kEnd, kRecords + 14 * ch::kRecBytes);
        b.m.W32(kRecords + 13 * ch::kRecBytes, run);
        u8* base = b.m.base();
        ch::ResetCurrent();
        ch::PutWideByte(base, kObj + kPanelChar, run, ch::Narrow::kId);
        constexpr u32 kPath = kRecords + 13 * ch::kRecBytes + 389;  // (8245CDD8's kind 3)
        const Answer answers[] = {{"sub_8245C6E8", 13}, {"sub_8245CDD8", kPath}, {nullptr, 0}};
        g_answers = answers;
        b.log.clear();
        g_log = &b.log;
        g_fault_base = base;
        PPCContext x = NewContext(kStack + kStackSize - 0x1000);
        x.r3.u64 = kObj;
        r.fn(x, base);
        g_log = nullptr;
        g_answers = nullptr;
        char lookup[48], path[48];
        std::snprintf(lookup, sizeof lookup, "sub_8245C6E8 %08X ", run);
        std::snprintf(path, sizeof path, " %08X ", kPath);
        int looked = 0, assigned = 0, others = 0;
        for (const std::string& l : b.log) {
          if (l.rfind("sub_8245C6E8 ", 0) == 0) ++(l.rfind(lookup, 0) == 0 ? looked : others);
          if (l.rfind("sub_822491D0 ", 0) == 0 && l.find(path) == 21) ++assigned;
        }
        EXPECT(looked == 1 && others == 0 && assigned == 1,
               "%s: character %X: %d lookups of it, %d of another id, its path assigned %d times", r.name, run, looked,
               others, assigned);
      }
    std::printf("%s the HUD panel's readers look up the run id kept for +156\n", g_fail == fail0 ? "ok  " : "FAIL");
    ch::SetRunIdRule(nullptr);
    ch::ResetCurrent();
  }
  if (g_fail) {
    std::printf("FAILED: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: the wide current character's copy-ports match the originals (phase 1)\n");
  return 0;
}
