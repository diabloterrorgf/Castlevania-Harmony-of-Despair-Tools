// OpenHoD direct play in the running game (play_game.h; the study: HoD Map Editor
// docs/research/OPENHOD_DIRECT_PLAY_RE.md §1-§2).
//
// Each entry is a strong definition of the generated sub_<address> (REX_HOOK_RAW, as bosscopy_game.cpp): every call
// of it, direct or through a vtable, comes here, and __imp__sub_<address> stays the original. With no request waiting
// (one atomic load) an entry calls the original and does nothing else. With one, it runs the branch the game itself
// would run for a press (title Start, a menu row's A), on the game thread, inside that state machine's own update:
// the same calls and the same fields the branch sets, no injected input and no walk through the screens.
//
// Addresses are title update 2's (harmonyrecomp_config_tu2.toml): a base build refuses every request (Arm).
#include "play_game.h"
#include "../chars/current.h"
#include "../guestaddr.h"
#include "scratch.h"

#include <atomic>
#include <cstring>
#include <initializer_list>

#include <rex/ppc/call.h>
#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

// HOD_PORT_TEST builds the file for src/hod/tests/test_play.cpp: plain C functions instead of hooks, log lines to a
// test sink.
#if defined(HOD_PORT_TEST)
#define PLAY_ENTRY(name) extern "C" REX_FUNC(name)
#define PLAY_TASK_ENTRY extern "C" REX_FUNC(sub_82479998)
#define PLAY_TASK_NEXT __imp__sub_82479998
#define PLAY_TITLE_NEXT __imp__sub_824802F8
#define PLAY_SP_NEXT __imp__sub_8247F938
namespace hod::play {
void TestLogSink(const std::string& line);
}
#define PLAY_LOG_INFO(...) ::hod::play::TestLogSink(std::format(__VA_ARGS__))
#define PLAY_LOG_WARN(...) ::hod::play::TestLogSink(std::format(__VA_ARGS__))
#include <format>
#else
#include <rex/logging/log_category.h>
#include <rex/ppc/hook.h>

#include "../api/api.h"
#include "../bus.h"
#include "../hooks_gen.h"
#define PLAY_ENTRY(name) REX_HOOK_RAW(name)
// The stage task's hook is this entry; it runs the fork's port of the stage task (chapters_gen.cpp, make_ports.py
// HUB_HOOKED: chapters 33-99, the loadout length, the level rules' intro) as the stock update.
#define PLAY_TASK_ENTRY REX_HOOK_RAW(sub_82479998)
#define PLAY_TASK_NEXT openhod_port_sub_82479998
// The title's update and the Single Player controller: their hooks are these entries too; each runs the fork's port
// (chars_wide_gen.cpp, chars/wide_sites.py HOOKED: the current character's id and position wide) as the stock one.
#define PLAY_TITLE_NEXT openhod_wide_sub_824802F8
#define PLAY_SP_NEXT openhod_wide_sub_8247F938
#define PLAY_LOG_INFO(...) REXLOG_INFO(__VA_ARGS__)
#define PLAY_LOG_WARN(...) REXLOG_WARN(__VA_ARGS__)
#endif

#include <utility>

#include "../behaviour/bh_guestcall.h"
#include "../chars/chars.h"
#include "../chars/rowblocks.h"
#include "../ids/ids_game.h"
#include "../ids/registry.h"
#include "../ports/loading_page.h"
#include "../ids/uuid.h"
#include "../nextchapter/nextchapter.h"

namespace hod::play {

namespace {

std::atomic<bool> g_title_update{false};
std::atomic<uint32_t> g_signin_delay{0};   // (SetTestSignInDelay: kits only)
std::atomic<bool> g_online{false};   // this start asked for online (Arm): every request is refused

// ---- the game's objects (title update 2)
constexpr uint32_t kGameState = 0x82933588;     // sub_82223348 returns it
constexpr uint32_t kGsUserKnown = 159;          // u8: the title's Start already has a player (re-entered title)
constexpr uint32_t kGsMode = 4024;              // u32: 0 story, 1 co-op, 2 Survival (the menus write 0 for Single Player)
// (+4032 / +4033, the character's table position and id: kept wide by chars/current.h, the bytes are its business)
constexpr uint32_t kGsColour = 4034;            // u8: the character's colour (the select and the save load write it)
constexpr uint32_t kGsStagePos = 4035;          // u8: the stage's position in the stage list
constexpr uint32_t kGsDifficulty = 4036;        // u8: 0 normal, 1 hard
constexpr uint32_t kGsBusy65 = 65;              // u8: the main menu's handler waits while set (a sign-in change)
constexpr uint32_t kGsBusy19279 = 19279;        // u8: the main menu's handler shows a notice while set
constexpr uint32_t kGsOnline = 19280;           // u8: the title's Start goes the online way (an invite)
constexpr uint32_t kGsBusy19281 = 19281;        // u8: the main menu's handler is sent back while set
constexpr uint32_t kGsReplay = 4040;            // u8: the stage is a replay
constexpr uint32_t kGsLocal = 4038;             // u8: a local single-player game (sub_82223E18)

constexpr uint32_t kSlotStageManager = 0x8291D9C8;   // +204 / +208: the stage list (pointers; entry +0 chapter, +0x10 name)
constexpr uint32_t kSlotCharTable = 0x8291D968;      // +4 / +8: 808-byte character records, +0 the id
constexpr uint32_t kSlotBook = 0x8291D954;           // **: the menu book; +917 open request, +920 its page type
constexpr uint32_t kSlotMessageBox = 0x8291D8EC;   // *: the message box manager; +40 == -2 while a box is open
constexpr uint32_t kSlotMenuBg = 0x8291D950;         // *: the menus' background holder (sub_82400CF0 busy test)
constexpr uint32_t kMenuChooseSpeed = 0x821030C8;    // f32: the row animation's speed both handlers pass (lfs 12488)

constexpr uint32_t kCharRecord = 808;
constexpr uint32_t kPageMainMenu = 39, kPageSinglePlayer = 40, kPageStart = 34, kPagePrepareHost = 12;
constexpr int kEndHoldMax = 600;                      // controller frames to wait for the old stage's unload (~10 s)
constexpr uint32_t kSignInFrames = 180;               // title state-2 frames to wait for player 1's sign-in (~3 s)

// The stage manager: +8 flags (0x40 running; 0xEE00 an end is set), +12 the loaded list position (-1: none, written
// by its unload), +76 the end reason (0: none)
constexpr uint32_t kMgrFlags = 8, kMgrLoaded = 12, kMgrReason = 76;
// The stage task's state block (task + 72): +32 state, +140 "ended" flag, +148 the end reason it acts on
constexpr uint32_t kStState = 32, kStEnded = 140, kStReason = 148;
constexpr uint32_t kStRunning = 11, kStEnd = 12;
constexpr uint32_t kButtonBack = 14;             // (sub_82445228: 13 A, 14 B, 15 X)
constexpr float kResultsTimeUp = 1.0e6f;         // (+348 of the results page, seconds: past any limit of its own)
constexpr uint32_t kPlayerCtrl = 2340, kCtrlStats = 0x58, kStatHp = 4, kStatMp = 8;   // (f32 both; api/model/fields.toml player_stats)
constexpr uint32_t kReasonCleared = 1;   // (the only end that sets the clear flag; a guest gets it from the host)

// ---- guest memory (big-endian)
uint32_t U32(uint8_t* b, uint32_t a) {
  uint32_t v;
  std::memcpy(&v, ::hod::GuestAt(b, a), 4);
  return __builtin_bswap32(v);
}
uint8_t U8(uint8_t* b, uint32_t a) { return *::hod::GuestAt(b, a); }
void Put32(uint8_t* b, uint32_t a, uint32_t v) {
  v = __builtin_bswap32(v);
  std::memcpy(::hod::GuestAt(b, a), &v, 4);
}
void Put8(uint8_t* b, uint32_t a, uint8_t v) { *::hod::GuestAt(b, a) = v; }
float F32(uint8_t* b, uint32_t a) {
  const uint32_t u = U32(b, a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
// A guest pointer this code may read (the game's heaps and statics; null and the low pages are not)
bool Ptr(uint32_t a, uint32_t n = 4) { return a >= 0x10000u && uint64_t(a) + n <= 0xF0000000ull; }

std::string CString(uint8_t* b, uint32_t a, size_t max = 64) {
  std::string s;
  if (!Ptr(a, 1)) return s;
  for (size_t i = 0; i < max && *::hod::GuestAt(b, a + uint32_t(i)); i++) s.push_back(char(*::hod::GuestAt(b, a + uint32_t(i))));
  return s;
}

// ---- a guest call from inside an entry (a frame of its own below the caller's r1, as hod::behaviour::CallGuest;
// every register put back but r3's answer). False when the stack has no room (nothing ran).
bool Call(PPCContext& ctx, uint8_t* base, PPCFunc* fn, std::initializer_list<uint64_t> args, uint64_t* r3 = nullptr,
          const double* f1 = nullptr) {
  if (!fn || args.size() > 8) return false;
  const uint32_t sp0 = ctx.r1.u32;
  const uint32_t sp = (sp0 - behaviour::kCallFrame) & ~15u;
  if (sp0 < 0x3000 || sp0 > 0xFFFF0000u || !behaviour::ProbeGuest(base, sp - 0x2000, 0x2000 + behaviour::kCallFrame))
    return false;
  const uint32_t limit = rex::ppc::GetStackLimit(ctx, base);
  if (limit && sp0 > limit && sp - 0x2000 <= limit) return false;
  const PPCContext saved = ctx;
  const uint32_t chain = __builtin_bswap32(sp0);
  std::memcpy(base + sp, &chain, 4);
  std::memset(base + sp + 4, 0, 0xFC);
  ctx.r1.u64 = sp;
  ctx.lr = rex::ppc::kHostReturnAddress;
  PPCRegister* const regs[8] = {&ctx.r3, &ctx.r4, &ctx.r5, &ctx.r6, &ctx.r7, &ctx.r8, &ctx.r9, &ctx.r10};
  int i = 0;
  for (const uint64_t a : args) regs[i++]->u64 = a;
  if (f1) ctx.f1.f64 = *f1;
  fn(ctx, base);
  if (r3) *r3 = ctx.r3.u64;
  const PPCFPSCRRegister fpscr = ctx.fpscr;
  ctx = saved;
  ctx.fpscr = fpscr;
  return true;
}

}  // namespace
}  // namespace hod::play

// The game functions the entries call (generated; a call of a wrapped one comes back through its entry)
REX_EXTERN(__imp__sub_8247F3D8);   // boot sequencer: child done (this, result), the stock one
REX_EXTERN(sub_8247F528);   // scene factory (n): 3 = the Single Player scene
REX_EXTERN(sub_825CBC20);   // attach a child task (parent, child)
REX_EXTERN(sub_82223E18);   // GS+4038 = (x != 0): a local single-player game
REX_EXTERN(sub_82655E68);   // the port's player is signed in (port)
REX_EXTERN(sub_82223C30);   // the active player = port (GS+4 and the per-player state)
REX_EXTERN(sub_8245C6E8);   // a character id's position in the character table
REX_EXTERN(sub_823DCA50);   // a menu row's chosen animation (animator, f1 speed)
REX_EXTERN(sub_823DC270);   // a menu sound (n)
REX_EXTERN(sub_82400CF0);   // the menus' background is busy (holder)
REX_EXTERN(sub_8245CFA0);   // the stage task's state 11, before its state 12: every player's end-of-stage flags
REX_EXTERN(sub_8259E438);   // the save manager is at work
REX_EXTERN(sub_82445228);   // a menu button is pressed (button, port); only reads
REX_EXTERN(sub_8245CD58);   // a player handle's object
REX_EXTERN(sub_82401300);   // the menus' background mode (1: Single Player, as the controller's state 5 passes)

namespace hod::play {

namespace {

void Log(const std::string& line) { PLAY_LOG_INFO("openhod: play: {}", line); }

// The stage list and the character table as the game holds them now
std::vector<Stage> ReadStages(uint8_t* b) {
  std::vector<Stage> out;
  const uint32_t sm = U32(b, kSlotStageManager);
  if (!Ptr(sm, 212)) return out;
  const uint32_t first = U32(b, sm + 204), last = U32(b, sm + 208);
  if (!Ptr(first) || last < first || (last - first) / 4 > 65536) return out;   // (a guard: a torn list)
  for (uint32_t p = first; p < last; p += 4) {
    const uint32_t e = U32(b, p);
    Stage s;
    if (Ptr(e, 20)) {
      s.chapter = U32(b, e);
      s.name = CString(b, U32(b, e + 0x10));
    }
    out.push_back(std::move(s));
  }
  return out;
}

std::vector<uint32_t> ReadCharacterIds(uint8_t* b) {
  std::vector<uint32_t> out;
  const uint32_t t = U32(b, kSlotCharTable);
  if (!Ptr(t, 12)) return out;
  const uint32_t first = U32(b, t + 4), last = U32(b, t + 8);
  if (!Ptr(first) || last < first || (last - first) / kCharRecord > 0x10000) return out;
  for (uint32_t p = first; p + kCharRecord <= last; p += kCharRecord) out.push_back(U32(b, p));
  return out;
}

bool ChapterOfUuid(const std::string& text, uint32_t* chapter) {
  ids::Uuid u;
  return ids::Parse(text, &u) && ids::IndexOf(ids::Kind::Chapter, u, chapter);
}
bool CharacterOfUuid(const std::string& text, uint32_t* id) {
  ids::Uuid u;
  return ids::Parse(text, &u) && chars::Global().Lookup(u, id);  // (a mod character's run id: chars.h)
}

// The lobby the menus would have set (title state 14, the main menu's Single Player row, the Single Player page):
// stage position, difficulty, character (id and table position, wide), a local single-player game in story mode.
// False with *why (nothing written) when the chapter or the character is not there.
bool ApplyLobby(PPCContext& ctx, uint8_t* b, const Request& r, std::string* what, std::string* why) {
  const uint32_t gs = kGameState;
  const std::vector<Stage> stages = ReadStages(b);
  int pos = -1;
  if (r.chapter.empty()) {
    pos = int(chars::GetWideByte(b, gs + kGsStagePos));   // (restart: the lobby's stage)
    if (size_t(pos) >= stages.size()) {
      *why = "the lobby's stage position " + std::to_string(pos) + " is not in the stage list";
      return false;
    }
  } else {
    pos = ResolveStage(stages, r.chapter, &ChapterOfUuid, why);
    if (pos < 0) return false;
  }
  const std::vector<uint32_t> ids = ReadCharacterIds(b);
  uint32_t id = chars::CurrentId(b, gs);
  if (!r.character.empty()) {
    id = ResolveCharacter(ids, r.character, &CharacterOfUuid, why);
    if (!id) {
      // (a package has it, but the build took no record for it: a name tag or def path clash)
      ids::Uuid u;
      uint32_t run = 0;
      if (ids::Parse(r.character, &u) && !CharacterOfUuid(r.character, &run))
        for (const ids::DeclaredCharacter& d : ids::DeclaredCharacters())
          if (d.decl.uuid == u) {
            *why = "character UUID " + r.character + " is in an installed package, but the character table took no record "
                   "for it (the log's \"chars:\" lines say why)";
            break;
          }
      return false;
    }
  } else {
    std::string unused;
    if (!ResolveCharacter(ids, std::to_string(id), nullptr, &unused)) {
      *why = "the lobby's character " + std::to_string(id) + " is not in the character table";
      return false;
    }
  }
  uint64_t answer = 0;
  const bool asked = Call(ctx, b, &sub_8245C6E8, {id}, &answer);
  const uint32_t char_pos = uint32_t(answer);  // (-1: no record)
  if (!asked || char_pos >= ids.size()) {
    *why = "the character's table position could not be read";
    return false;
  }
  chars::PutWideByte(b, gs + kGsStagePos, uint32_t(pos), chars::Narrow::kStage);
  if (r.difficulty >= 0) Put8(b, gs + kGsDifficulty, uint8_t(r.difficulty));
  chars::SetCurrentId(b, gs, id);
  chars::SetCurrentPosition(b, gs, char_pos);
  if (!r.character.empty())   // (else the lobby's colour goes with the lobby's character)
    Put8(b, gs + kGsColour, U8(b, chars::RowEA(b, chars::kSaveModel + 0x32C8 + id, chars::kRowColour)));
  Call(ctx, b, &sub_82223E18, {1});
  Put32(b, gs + kGsMode, 0);
  *what = "chapter " + std::to_string(stages[size_t(pos)].chapter) + " (" + stages[size_t(pos)].name + ") position " +
          std::to_string(pos) + ", character " + std::to_string(id) + ", " +
          (U8(b, gs + kGsDifficulty) ? "hard" : "normal");
  return true;
}

// The game has that chapter (a request's word for it).
bool Installed(uint8_t* b, const std::string& chapter) {
  std::string unused;
  return ResolveStage(ReadStages(b), chapter, &ChapterOfUuid, &unused) >= 0;
}

bool Online(uint8_t* b) { return U8(b, kGameState + kGsOnline) != 0; }

int g_end_hold = 0;   // (game thread only: the controller entry)
// The stage task entry ended the running stage for a request (game thread only). The controller's state 5 then
// starts whatever request is waiting, also one posted again (kPending, a new serial) while the stage was ending.
bool g_we_ended = false;

// The waiting request (false: none, or not in one of the phases given)
bool Waiting(Status* st, std::initializer_list<Phase> phases) {
  if (!AnyWaiting() || !g_title_update.load(std::memory_order_relaxed) || !Active(st)) return false;
  for (const Phase p : phases)
    if (st->phase == p) return true;
  return false;
}

}  // namespace

void RegisterWithApi();   // (below: the game API side)
void WatchStale();        // (below: RefuseStale once per frame, from the first game API request on)

static int DifficultyOf(const std::string& text) {
  if (text.empty()) return -1;
  if (text == "normal" || text == "0") return 0;
  if (text == "hard" || text == "1") return 1;
  return -2;   // (Check refuses it)
}

static ::hod::nextchapter::Rules g_next_rules = ::hod::nextchapter::kRules;
void SetNextChapterRulesForTest(bool straight_on, bool full_hp) { g_next_rules = {straight_on, full_hp}; }

// A single player's HP and MP as they were at the clear, for the next chapter's first frame (Rules::full_hp off; game thread only)
static struct {
  uint32_t hp = 0, mp = 0;    // (the f32s' bits)
  uint32_t stage = 0;         // (kPut) the next chapter's position in the stage list: no other stage gets them
  enum : uint8_t { kNone, kRead, kPut } step = kNone;
} g_vitals;

static uint32_t LocalStats(PPCContext& ctx, uint8_t* b) {
  const uint32_t table = U32(b, kSlotCharTable);
  const uint32_t handles = Ptr(table, 24) ? U32(b, table + 20) : 0;
  uint64_t player = 0;
  if (!Ptr(handles) || !U32(b, handles) || !Call(ctx, b, &sub_8245CD58, {U32(b, handles)}, &player) || !Ptr(uint32_t(player), 3000)) return 0;
  const uint32_t ctrl = U32(b, uint32_t(player) + kPlayerCtrl), stats = Ptr(ctrl, 96) ? U32(b, ctrl + kCtrlStats) : 0;
  return Ptr(stats, 16) ? stats : 0;
}

static void (*g_next_online)(const ::hod::ids::Uuid&, uint8_t*) = nullptr;
void SetNextChapterOnline(void (*fn)(const ::hod::ids::Uuid&, uint8_t*)) { g_next_online = fn; }

static void (*g_next_hint)(PPCContext&, uint8_t*, uint32_t) = nullptr;
// What goes before a next chapter: a replay's stage, an accepted invite, a Play that waits for the menus. The menus open then.
static bool OthersFirst(uint8_t* base) { return U8(base, kGameState + kGsReplay) != 0 || Online(base) || AnyWaiting(); }
static uint32_t g_hint_on = 0;   // the results page whose help line shows it (its data; game thread only)
void SetNextChapterHint(void (*fn)(PPCContext&, uint8_t*, uint32_t)) { g_next_hint = fn; }

static void (*g_next_missing)() = nullptr;
void SetNextChapterMissing(void (*fn)()) { g_next_missing = fn; }

void SetTestSignInDelay(uint32_t frames) { g_signin_delay.store(frames); }

void Arm(bool title_update, bool online, const LaunchArgs& launch, bool restarted) {
  g_title_update.store(title_update);
  g_online.store(online);
  RegisterWithApi();
  if (restarted) {
    if (Status last; Active(&last)) Refuse(last.serial, "the game was started again");
    if (!launch.chapter.empty()) Log("the game was started again: no launch request this time, it goes to the title");
    return;
  }
  if (launch.chapter.empty()) {
    if (!launch.character.empty() || !launch.difficulty.empty())
      PLAY_LOG_WARN("openhod: play: play.character / play.difficulty given without play.chapter: no launch request");
    return;
  }
  if (online) {
    PLAY_LOG_WARN("openhod: play: launch request for chapter {} refused: this start is online", launch.chapter);
    return;
  }
  Request r;
  r.chapter = launch.chapter;
  r.character = launch.character;
  r.launch = true;
  r.difficulty = DifficultyOf(launch.difficulty);
  if (!title_update) {
    PLAY_LOG_WARN("openhod: play: launch request for chapter {} refused: direct play needs a title update 2 build",
                launch.chapter);
    return;
  }
  if (const std::string bad = Check(r); !bad.empty()) {
    PLAY_LOG_WARN("openhod: play: launch request refused: {}", bad);
    return;
  }
  const uint64_t serial = Post(r);
  Log("launch request " + std::to_string(serial) + ": chapter " + r.chapter +
      (r.character.empty() ? "" : ", character " + r.character) + " (no logos, title Start for player 1, then the "
      "stage start page)");
}

std::string PostFromApi(const Request& r, uint64_t* serial) {
  if (!g_title_update.load()) return "direct play needs a title update 2 build";
  if (g_online.load()) return "direct play is single player only: this start is online";
  if (std::string bad = Check(r); !bad.empty()) return bad;
  Request q = r;
  q.launch = false;
  *serial = Post(q);
  WatchStale();
  Log("request " + std::to_string(*serial) + " from the game API");
  return {};
}

// ---- the game API's side (OPENHOD_GAME_API.md §4.4): stage.play / restart / reload post here; play_done reports
// every request's end. The offline test (HOD_PORT_TEST) has no API: there RegisterWithApi does nothing.
#if defined(HOD_PORT_TEST)
void RegisterWithApi() {}
void WatchStale() {}
#else
namespace {
std::string ApiPost(const ::hod::api::PlayArgs& a, uint64_t* serial) {
  // (stage.play {save}: a cold scratch start only, scratch.h; a warm switch is not built)
  if (std::string bad = scratch::CheckSaveArg(a.save, scratch::StartMode()); !bad.empty()) return bad;
  Request r;
  r.chapter = a.chapter;
  r.character = a.character;
  r.difficulty = DifficultyOf(a.difficulty);
  r.kind = a.kind == ::hod::api::PlayArgs::Kind::kRestart  ? Request::Kind::kRestart
           : a.kind == ::hod::api::PlayArgs::Kind::kReload ? Request::Kind::kReload
                                                           : Request::Kind::kPlay;
  return PostFromApi(r, serial);
}

void ApiDone(uint64_t serial, bool ok, const std::string& detail) {
  if (!::hod::api::Armed()) return;   // (no client: nobody to tell)
  namespace json = ::hod::api::json;
  json::Value v = json::Value::Object();
  v.Set("play", serial);
  v.Set(ok ? "ok" : "error", detail);
  ::hod::api::PostEvent(::hod::api::Event::play_done, std::move(v));
}
}  // namespace

// Once per game frame (the api_frame_end hook): a game API request no screen took in time is refused (RefuseStale).
static ::hod::bus::Result OnFrameEnd(::hod::bus::HookCall&, void*) {
  if (AnyWaiting()) RefuseStale(NowMs());
  return ::hod::bus::Result::kContinue;
}

void RegisterWithApi() {
  ::hod::api::SetPlayPoster(&ApiPost);
  SetOnDone(&ApiDone);
}

// (subscribed at the first game API request, never at boot: a stock start with no client keeps the hook unarmed,
// OPENHOD_GAME_API.md §6; the launch request is never stale, so it needs no watch)
void WatchStale() {
  static std::atomic<bool> subscribed{false};
  if (!subscribed.exchange(true))
    ::hod::bus::Subscribe(::hod::HookId::ApiFrameEnd, ::hod::bus::RegisterOwner("play"), 60, &OnFrameEnd);
}
#endif

}  // namespace hod::play

// ---- the entries
using hod::play::Phase;
using hod::play::Status;

// The boot sequencer's enter (vt 0x821E9EF4): stock makes the logos (state 0). With a launch request: the title at
// once, as the sequencer's own "logos done" (child done with result -1).
REX_EXTERN(__imp__sub_8247F370);
PLAY_ENTRY(sub_8247F370) {
  Status st;
  if (!hod::play::Waiting(&st, {Phase::kPending}) || !st.request.launch) return __imp__sub_8247F370(ctx, base);
  const uint32_t self = ctx.r3.u32;
  if (!hod::play::Call(ctx, base, &__imp__sub_8247F3D8, {self, uint64_t(int64_t(-1))})) return __imp__sub_8247F370(ctx, base);
  PLAY_LOG_INFO("openhod: play: request {}: logos skipped", st.serial);
}

// The title's update (vt 0x821E9FE4 +24; state at +72). Stock state 2 waits for Start or A on ports 0-3, then for a
// signed-in port: the active player (sub_82223C30), state 3, next 7 (the save load). With a request, after the stock
// update, still in state 2 and not online: that branch for port 0. Every other state is the game's.
extern "C" REX_FUNC(PLAY_TITLE_NEXT);
PLAY_ENTRY(sub_824802F8) {
  const uint32_t title = ctx.r3.u32;
  PLAY_TITLE_NEXT(ctx, base);
  Status st;
  if (!hod::play::Waiting(&st, {Phase::kPending})) return;
  using namespace hod::play;
  if (U32(base, title + 72) != 2 || U8(base, kGameState + kGsUserKnown) != 0) return;
  // A message box is open (no save, a corrupt save, no device: FAST_PLAY.md): the title waits for its answer first.
  if (const uint32_t box = U32(base, kSlotMessageBox); Ptr(box, 44) && U32(base, box + 40) == 0xFFFFFFFEu) return;
  const uint64_t r3 = ctx.r3.u64;
  if (Online(base)) {
    Refuse(st.serial, "the title is starting an online game");
  } else {
    uint64_t signed_in = 0;
    if (Call(ctx, base, &sub_82655E68, {0}, &signed_in)) {
      if (uint32_t(signed_in) == 0 || st.waits < g_signin_delay.load(std::memory_order_relaxed)) {
        // (a sign-in may settle a few frames after state 2 shows: wait kSignInFrames before refusing)
        if (Patience(st.serial) >= kSignInFrames)
          Refuse(st.serial, "player 1 is not signed in (the title waits for a press)");
      } else if (Call(ctx, base, &sub_82223C30, {0})) {
        Put32(base, title + 72, 3);
        Put32(base, title + 76, 7);
        Log("request " + std::to_string(st.serial) + ": title Start for player 1" +
            (st.waits ? " (signed in after " + std::to_string(st.waits) + " frames)" : ""));
      }
    }
  }
  ctx.r3.u64 = r3;
}

// The boot sequencer's child done (this, result; state at +72). Stock: the title done (state 1, result 0) makes the
// main menu (scene 2), and the title's last state asked the book to open the main menu page (39). With a request:
// the lobby, then the Single Player scene (3, state 3) and the book's open request turned to the stage start page
// (34); the Single Player controller then starts the stage from page 34 as for "Start the Game".
REX_EXTERN(__imp__sub_8247F3D8);
PLAY_ENTRY(sub_8247F3D8) {
  using namespace hod::play;
  Status st;
  const uint32_t self = ctx.r3.u32;
  if (!Waiting(&st, {Phase::kPending}) || int32_t(ctx.r4.u32) != 0 || U32(base, self + 72) != 1)
    return __imp__sub_8247F3D8(ctx, base);
  const uint32_t book = Ptr(U32(base, kSlotBook)) ? U32(base, U32(base, kSlotBook)) : 0;
  if (!Ptr(book, 924) || U8(base, book + 917) != 1 || U32(base, book + 920) != kPageMainMenu) {
    // (not the title's own ending: leave it to the menus)
    return __imp__sub_8247F3D8(ctx, base);
  }
  if (Online(base)) {
    Refuse(st.serial, "the title is starting an online game");
    return __imp__sub_8247F3D8(ctx, base);
  }
  std::string what, why;
  if (!ApplyLobby(ctx, base, st.request, &what, &why)) {
    Refuse(st.serial, why);
    Log("request " + std::to_string(st.serial) + " refused: " + why + " (the main menu opens)");
    return __imp__sub_8247F3D8(ctx, base);
  }
  uint64_t scene = 0;
  if (!Call(ctx, base, &sub_8247F528, {3}, &scene) || !Ptr(uint32_t(scene))) {
    Refuse(st.serial, "the Single Player scene could not be made");
    return __imp__sub_8247F3D8(ctx, base);
  }
  Call(ctx, base, &sub_825CBC20, {self, uint32_t(scene)});
  Put32(base, self + 72, 3);
  Put32(base, book + 920, kPageStart);
  Advance(st.serial, Phase::kStarting, what);
  Log("request " + std::to_string(st.serial) + ": " + what + ": Single Player scene, stage start page");
}

// The main menu page's handler (page 39; thunk sub_8243DB80; handler +96 cursor, +100 state, +106 chosen, +84 the
// row animator, [+136] the page). Stock, in state 0 with A on row 0 (Single Player): chosen, the row's animation, next
// page 40, sound 4, a local single-player game, story mode. With a request: that action, then the stock update.
REX_EXTERN(__imp__sub_8243DEE8);
PLAY_ENTRY(sub_8243DEE8) {
  using namespace hod::play;
  Status st;
  const uint32_t h = ctx.r3.u32;
  if (Waiting(&st, {Phase::kPending}) && Ptr(U32(base, h + 136), 160)) {
    const uint32_t page = U32(base, h + 136);
    const uint32_t gs = kGameState;
    if (U32(base, page + 128) == kPageMainMenu && U8(base, h + 106) == 0 && U32(base, h + 100) == 0 &&
        U8(base, gs + kGsBusy65) == 0 && U8(base, gs + kGsBusy19281) == 0 && U8(base, gs + kGsBusy19279) == 0) {
      if (Online(base)) {
        Refuse(st.serial, "an online game is starting");
      } else {
        const double speed = F32(base, kMenuChooseSpeed);
        Put8(base, h + 106, 1);
        Call(ctx, base, &sub_823DCA50, {U32(base, h + 84)}, nullptr, &speed);
        Put32(base, page + 136, kPageSinglePlayer);
        Put32(base, page + 140, 0);
        Call(ctx, base, &sub_823DC270, {4});
        Call(ctx, base, &sub_82223E18, {1});
        Put32(base, gs + kGsMode, 0);
        Advance(st.serial, Phase::kMenu);
        Log("request " + std::to_string(st.serial) + ": main menu, Single Player");
      }
    }
  }
  __imp__sub_8243DEE8(ctx, base);
}

// The Single Player page's handler (page 40; thunk sub_8243CCF8; handler +80 cursor, +86 chosen, +96 state, +68 the
// row animator, [+88] the page). Stock, in state 0 with the menus' background idle and A on row 4 ("Start the Game"):
// chosen, the row's animation, next page 34, sound 5. With a request: the lobby, then that action, then the stock
// update.
REX_EXTERN(__imp__sub_8243CE40);
PLAY_ENTRY(sub_8243CE40) {
  using namespace hod::play;
  Status st;
  const uint32_t h = ctx.r3.u32;
  if (Waiting(&st, {Phase::kPending, Phase::kMenu}) && Ptr(U32(base, h + 88), 160)) {
    const uint32_t page = U32(base, h + 88);
    bool idle = U32(base, page + 128) == kPageSinglePlayer && U8(base, h + 86) == 0 && U32(base, h + 96) == 0;
    const uint32_t bg = Ptr(U32(base, kSlotMenuBg)) ? U32(base, U32(base, kSlotMenuBg)) : 0;
    if (idle && bg) {
      uint64_t busy = 1;
      idle = Call(ctx, base, &sub_82400CF0, {bg}, &busy) && uint32_t(busy) == 0;
    }
    if (idle) {
      std::string what, why;
      if (Online(base)) {
        Refuse(st.serial, "an online game is starting");
      } else if (!ApplyLobby(ctx, base, st.request, &what, &why)) {
        Refuse(st.serial, why);
        Log("request " + std::to_string(st.serial) + " refused: " + why);
      } else {
        const double speed = F32(base, kMenuChooseSpeed);
        Put8(base, h + 86, 1);
        Call(ctx, base, &sub_823DCA50, {U32(base, h + 68)}, nullptr, &speed);
        Put32(base, page + 136, kPageStart);
        Put32(base, page + 140, 0);
        Call(ctx, base, &sub_823DC270, {5});
        Advance(st.serial, Phase::kStarting, what);
        Log("request " + std::to_string(st.serial) + ": " + what + ": Single Player, Start the Game");
      }
    }
  }
  __imp__sub_8243CE40(ctx, base);
}

// The Single Player controller (scene 3's 24-byte controller; state at +8). State 3 on page 34 makes the stage task
// and goes to state 4: that is the request's start.
extern "C" REX_FUNC(PLAY_SP_NEXT);
PLAY_ENTRY(sub_8247F938) {
  using namespace hod::play;
  const uint32_t c = ctx.r3.u32;
  Status st;
  // (the flag lives from our stage end through the controller's state 4 and the teardown; state 5 uses it up)
  const bool at_end = U32(base, c + 8) == 5;
  const bool ended_by_us = at_end && std::exchange(g_we_ended, false);
  if (at_end && (Waiting(&st, {Phase::kEnding}) || (ended_by_us && Waiting(&st, {Phase::kPending})))) {
    // Stock state 5 (the stage ended with result 8): the book opens the results page (37), state 2. With a request:
    // once the old stage is unloaded (manager +12 back to -1), the lobby and the book opening on the stage start page
    // (34) instead; state 2 -> 3 starts it as for "Start the Game".
    const uint32_t mgr = U32(base, kSlotStageManager);
    const uint32_t book = Ptr(U32(base, kSlotBook)) ? U32(base, U32(base, kSlotBook)) : 0;
    if (Ptr(mgr, 16) && int32_t(U32(base, mgr + kMgrLoaded)) != -1 && ++g_end_hold < kEndHoldMax) {
      g_we_ended = ended_by_us;   // (still ours next frame)
      ctx.r3.u64 = 1;   // (the controller's "still running"; state 5 again next frame)
      return;
    }
    std::string what, why;
    if (!Ptr(book, 924) || (Ptr(mgr, 16) && int32_t(U32(base, mgr + kMgrLoaded)) != -1)) {
      Refuse(st.serial, "the old stage did not unload (the results page opens)");
    } else if (!ApplyLobby(ctx, base, st.request, &what, &why)) {
      Refuse(st.serial, why);
      Log("request " + std::to_string(st.serial) + " refused: " + why + " (the results page opens)");
    } else {
      Put8(base, book + 917, 1);
      Put32(base, book + 920, kPageStart);
      Call(ctx, base, &sub_82401300, {1});
      Put32(base, c + 8, 2);
      Advance(st.serial, Phase::kStarting, what);
      Log("request " + std::to_string(st.serial) + ": " + what + ": stage start page");
      ctx.r3.u64 = 1;
      return;
    }
    return PLAY_SP_NEXT(ctx, base);
  }
  if (!Waiting(&st, {Phase::kStarting})) return PLAY_SP_NEXT(ctx, base);
  const uint32_t before = U32(base, c + 8);
  PLAY_SP_NEXT(ctx, base);
  if (before == 3 && U32(base, c + 8) == 4) {
    Advance(st.serial, Phase::kStarted);
    Log("request " + std::to_string(st.serial) + " started: " + st.detail);
  }
}

// The stage task's update (sub_82479998; r3 = the task's state block, task + 72). Stock state 11 (the stage running),
// when the stage manager has an end reason: the reason, the players' end flags (sub_8245CFA0), state 12; reason 0
// there gives result 8 (the controller opens the results page 37) and records nothing (no clear, no best time;
// DIRECT_PLAY_RESTART_RE.md §1.3). With a request in a single-player stage, after the stock update, still in state 11
// and no reason set: that transition with reason 0. The controller entry then starts the request instead of page 37.
REX_EXTERN(PLAY_TASK_NEXT);
PLAY_TASK_ENTRY {
  using namespace hod::play;
  const uint32_t st_block = ctx.r3.u32;
  // (state 12 acts on the end reason: a clear may lead into another chapter, nextchapter.h)
  if (U32(base, st_block + kStState) == kStEnd && U32(base, st_block + kStReason) == kReasonCleared) {
    ::hod::nextchapter::Cleared();
    if (!g_next_rules.full_hp && U8(base, kGameState + kGsLocal)) {
      const uint64_t r3 = ctx.r3.u64;
      g_vitals.step = g_vitals.kNone;
      if (const uint32_t s = LocalStats(ctx, base)) g_vitals = {U32(base, s + kStatHp), U32(base, s + kStatMp), 0, g_vitals.kRead};
      ctx.r3.u64 = r3;
    }
  } else if (g_vitals.step == g_vitals.kPut && U32(base, st_block + kStState) == kStRunning) {
    const uint64_t r3 = ctx.r3.u64;
    const bool here = U8(base, kGameState + kGsLocal) && hod::chars::GetWideByte(base, kGameState + kGsStagePos) == g_vitals.stage;
    if (const uint32_t s = here ? LocalStats(ctx, base) : 0) Put32(base, s + kStatHp, g_vitals.hp), Put32(base, s + kStatMp, g_vitals.mp);
    g_vitals.step = g_vitals.kNone;
    ctx.r3.u64 = r3;
  }
  Status sts;
  if (!Waiting(&sts, {Phase::kPending})) return PLAY_TASK_NEXT(ctx, base);
  if (const uint32_t state = U32(base, st_block + kStState);
      state >= ::hod::loadingpage::kLoadFirst && state <= ::hod::loadingpage::kLoadLast)
    StageLoads(sts.serial);
  PLAY_TASK_NEXT(ctx, base);
  const uint32_t mgr = U32(base, kSlotStageManager);
  if (!Ptr(mgr, 160) || U32(base, st_block + kStState) != kStRunning) return;
  const uint32_t flags = U32(base, mgr + kMgrFlags);
  if (!(flags & 0x40) || (flags & 0xEE00) || U32(base, mgr + kMgrReason) != 0) return;
  const uint64_t r3 = ctx.r3.u64;
  if (U8(base, kGameState + kGsLocal) == 0) {
    Refuse(sts.serial, "an online stage is running (direct play is single player only)");
  } else if (Call(ctx, base, &sub_8245CFA0, {})) {
    Put32(base, st_block + kStReason, 0);
    Put8(base, st_block + kStEnded, 1);
    Put32(base, st_block + kStState, kStEnd);
    g_end_hold = 0;
    g_we_ended = true;
    Advance(sts.serial, Phase::kEnding);
    Log("request " + std::to_string(sts.serial) + ": the stage ends (no records)");
  }
  ctx.r3.u64 = r3;
}

// The results page's update (page 38; r3 its data: +336 the page, +352 the state). Stock state 7 is the way out, after the
// save: it writes the next page (+136 / +140: 40, the Single Player page; 62 the credits) and starts the switch (+153), once,
// though the state is seen for more updates than that one. With a chapter that follows the cleared one (nextchapter.h), in a single-player
// game: the lobby with that chapter and the stage start page (34) instead, from which the controller starts it as for
// "Start the Game". Online the preparation page comes first, and from there the room goes on (online/game/chain.h).
REX_EXTERN(__imp__sub_8241E600);
PLAY_ENTRY(sub_8241E600) {
  using namespace hod::play;
  if (!g_title_update.load(std::memory_order_relaxed)) return __imp__sub_8241E600(ctx, base);
  const uint32_t data = ctx.r3.u32;
  const uint32_t page = U32(base, data + 336);
  const bool leaving = Ptr(page, 160) && U32(base, data + 352) == 7 && U8(base, page + 153) == 0;
  // B while the results show: they close as with A, and the menus open instead of the next chapter. The page has no B of its own;
  // its time for the results, which only online games count, is up then.
  const bool leads = U32(base, data + 352) == 0 && U8(base, kGameState + kGsLocal) && !OthersFirst(base) && ::hod::nextchapter::Leads();
  if (!leads) g_hint_on = 0;
  if (leads) {
    const uint64_t was = ctx.r3.u64;
    if (const uint32_t help = U32(base, data); g_next_hint && g_hint_on != data && Ptr(help, 20)) {
      const PPCContext saved = ctx;
      g_next_hint(ctx, base, help);
      ctx = saved;
      g_hint_on = data;
    }
    uint64_t back = 0;
    if (Call(ctx, base, &sub_82445228, {kButtonBack, U32(base, kGameState + 4)}, &back) && (back & 0xFF)) {
      ::hod::nextchapter::Stay();
      g_hint_on = 0;
      uint32_t up;
      std::memcpy(&up, &kResultsTimeUp, 4);
      Put32(base, data + 348, up);
      PLAY_LOG_INFO("openhod: next chapter: the player goes back to the menus");
    }
    ctx.r3.u64 = was;
  }
  __imp__sub_8241E600(ctx, base);
  if (!leaving || U8(base, page + 153) == 0) return;
  const bool vitals = std::exchange(g_vitals.step, g_vitals.kNone) == g_vitals.kRead;
  const uint32_t gs = kGameState;
  hod::nextchapter::Next next;
  if (!hod::nextchapter::Take(&next)) return;
  if (U8(base, gs + kGsLocal) == 0) {   // (online: the host decides; a guest's own choice counts for nothing)
    if (g_next_online && !Online(base) && U32(base, page + 136) == kPagePrepareHost) g_next_online(next.chapter, base);
    return;
  }
  if (OthersFirst(base)) return;
  const uint64_t r3 = ctx.r3.u64;
  const uint32_t mgr = U32(base, kSlotStageManager);
  uint64_t saving = 1;
  if (!Call(ctx, base, &sub_8259E438, {}, &saving) || (saving & 0xFF) || !Ptr(mgr, 16) ||
      int32_t(U32(base, mgr + kMgrLoaded)) != -1) {
    PLAY_LOG_WARN("openhod: next chapter: not started: the save or the old stage isn't done (the menus open)");
  } else {
    Request r;
    if (!next.again) r.chapter = hod::ids::Format(next.chapter);   // (else the lobby's stage, as a restart)
    std::string what, why;
    if (ApplyLobby(ctx, base, r, &what, &why)) {
      Put32(base, page + 136, g_next_rules.straight_on ? kPageStart : kPageSinglePlayer);
      Put32(base, page + 140, 0);
      if (vitals) g_vitals.step = g_vitals.kPut, g_vitals.stage = hod::chars::GetWideByte(base, gs + kGsStagePos);
      PLAY_LOG_INFO("openhod: next chapter: {}", what);
    } else {
      PLAY_LOG_WARN("openhod: next chapter: not started: {} (the menus open)", why);
      // (an official chapter has its number also where its DLC isn't installed: the stage list says)
      if (g_next_missing && !next.again && !Installed(base, r.chapter)) g_next_missing();
    }
  }
  ctx.r3.u64 = r3;
}

// The same page's draw (r3 its data: widget 0 the help line, +332 the page's texts show). Stock hides the help line on every draw; it has
// no text there. With the hint in it, it shows as long as the results wait for a button.
REX_EXTERN(__imp__sub_8241EAF8);
PLAY_ENTRY(sub_8241EAF8) {
  using namespace hod::play;
  const uint32_t data = ctx.r3.u32;
  __imp__sub_8241EAF8(ctx, base);
  if (!g_hint_on || g_hint_on != data) return;
  if (const uint32_t help = U32(base, data); Ptr(help, 20) && U8(base, data + 332)) Put8(base, help + 14, 1);
}
