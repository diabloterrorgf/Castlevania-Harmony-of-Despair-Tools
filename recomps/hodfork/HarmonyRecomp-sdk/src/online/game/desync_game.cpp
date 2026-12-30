// OpenHoD online: R1 step 1, the desync fingerprint in the game (desync.h): the stage hooks read the game's enemies
// and players every kEveryFrames net frames, send the FP to the other members, drain theirs (the side channel's one
// Drain point, on the game thread before the stage task) and log what the Checker finds.
//
// Where the game keeps it (title update 2; the same reads as the Mod Loader's tools/modloader/desync.py, HoD Tools
// docs/research/ONLINE_SYNC_AND_DESYNC.md §3 (2), and R1_NETSYNC_DESIGN.md §1.2, §5):
//   enemies   the enemy manager [0x8291D8F4]: begin/end of its handle vector at +20/+24 (read by 8224DCE8); a handle
//             resolves through the handle table [0x8291D9F0]+172 (16-byte entries: handle, object), as 8245CD58 does.
//             Per enemy: vtable [obj] (the class), HP f32 +0x98, net id u16 +0x228 (0xFFFF: none), pending damage
//             f32 +0x240 (the type-3 receiver 8224B5F0 adds to it; the update 82241300 takes it off HP), dead byte
//             +0x1D2 (the base death 822404D8 sets it once), active byte +0x117.
//   players   the character manager [0x8291D968]: its slot handles [+20] (6 slots, members.h). A handle resolves to
//             the character entity: a player only when [entity+8] & 2; [entity+2352] is 1 for this PC's player, 2
//             for a remote copy (REMOTE_COPY_RE); the player object [entity+0x924], its stats object [player+88],
//             HP f32 at stats+4 (as the proxy's gamecore.h player_of / stats_of / alive read them).
//   stage     chapter u32 (the chapter number of the stage list row gm+4035; a peer's is mapped to ours by chsync.h),
//             difficulty u8 gm+4036 (gm = 0x82933588), the stage seed u32 at lobby+240 (lobby =
//             [gm+19228]; the type-4 seed, ONLINE_SYNC_AND_DESYNC.md §3).
// A read may catch an object mid-update: only differences that last are reported (desync.h), so a torn read gives no
// alert. The game is only read, never written, with one exception: R1 step 4b part 2 (est.h) nudges a non-owned
// local-copy enemy's position +88/+92 at the enemy_ease hook, on the thread running that enemy's think, a few pixels a
// frame at most (HOD_R1_EASE=0 turns that off; the ESTs are still sent and logged).

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <format>
#include <limits>
#include <map>
#include <mutex>
#include <set>
#include <unordered_map>
#include <unordered_set>
#include <utility>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>

#include "../../hod/bus.h"
#include "../../hod/chars/current.h"
#include "../../hod/clonesai.h"
#include "../../hod/levelrules/levelrules.h"
#include "../../hod/scriptenemy/standins.h"
#include "chsync_game.h"
#include "desync.h"
#include "enemywords_game.h"
#include "dlckinds.h"
#include "est.h"
#include "grabsync.h"
#include "grabsync_game.h"
#include "guard.h"
#include "bossorders.h"
#include "hostctx.h"
#include "members.h"
#include "owners.h"
#include "reltypes.h"
#include "game.h"
#include "netframe.h"
#include "nettap.h"
#include "room.h"
#include "side.h"
#include "vnet.h"

namespace online::game::desync {
namespace {

// The "r1" capability (side.h H5): the FP exchange (step 1) and the guarded reliable types (step 2, guard.h) need
// every member at it. v2 = step 2 (reltypes kKindAnnotated). v3 = step 4b part 1 (owners.h: OWN in the R1 payload).
// v4 = step 4b part 2 (est.h: EST in the R1 payload, easing).
constexpr uint64_t kOwnerSendLogLimit = 10;  // R1 step 4c: "command sent as its owner" lines a stage
constexpr uint16_t kR1Version = 10;  // 5: step 4c part 1 (host checks per enemy, last_cmd in OWN); 6: part 2a (frdm/thdm/sedm);
                                    // 7: part 2b (bosses but Dracula's forms); 8: part 2c (Dracula group, OWN v2 phase);
                                    // 9: T-api-owner-not-host (module stand-ins per enemy; hod.owns);
                                    // 10: the FP in parts (desync.h kVersion 2)
// Part 2c: a new owner of Dracula's group waits until its own controller phase reaches the sender's (the forms' changes
// run on each PC's own clock: R1_4C_RE_PART2C.md A4 'Gap'), at most this long; then the usual 5b hold.
constexpr uint32_t kPhaseWaitFrames = 600;
constexpr uint32_t kGameState = 0x82933588, kChapterAt = 4035, kDifficultyAt = 4036, kLobbyAt = 19228,
                   kSeedAt = 240, kSeedHereAt = 235;
constexpr uint32_t kEnemyManager = 0x8291D8F4, kHandleTable = 0x8291D9F0, kCharManager = 0x8291D968;
constexpr uint32_t kHpAt = 0x98, kNetIdAt = 0x228, kPendingAt = 0x240, kDeadAt = 0x1D2, kActiveAt = 0x117;
constexpr uint32_t kTypeFlagsAt = 8, kPlayerFlag = 2, kPlayerAt = 0x924, kStatsAt = 88, kStatsHpAt = 4,
                   kLocalAt = 2352, kSlots = 6;
constexpr uint16_t kNoId = 0xFFFF;
// The stage task's state block [task+72] and its state word +32; state 11 = play, the only state that sends and
// replays player records (82479998 case 11, loc_8247A870).
constexpr uint32_t kTaskBlockAt = 72, kBlockStateAt = 32, kStatePlayRecords = 11;
// R1 step 4b (owners.h): an enemy's position +88/+92; a player's at its entity +0x8D4/+0x8D8; the map's areas
// (sub_823C3150, as the proxy's bossrules area_at reads them): stage = [0x8291D918], header [stage+0x10] (u16 width
// +4, height +6), layer [stage+0x14] (a big-endian u16 per 16 px cell; the area is its high byte).
constexpr uint32_t kEnemyXAt = 88, kEnemyYAt = 92, kPlayerXAt = 0x8D4, kPlayerYAt = 0x8D8, kStageMap = 0x8291D918;
constexpr int kBadLogLimit = 10;  // lines about bad messages per stage
constexpr size_t kEarlyOwns = 4096;  // OWNs kept until the owner table is ready
constexpr int kOwnerLogLimit = 40;  // OWN log lines per stage
// R1 step 4b part 2 (est.h; R1_NETSYNC_DESIGN.md §9 step 4b): velocity +128/+132 (px/s), facing +120 (f32, positive =
// right), active +279 (= kActiveAt), stoned +544 (skips think), collision step on +293 (clear: a flier), the think at
// vtable +112. The local-copy classes (ONLINE_SYNC_AND_DESYNC.md §1 "None" group) by their think: a data-only Enemy
// Maker clone (the base's vtable) counts as its base, and so does a clone with settings (clonesai.h; it keeps
// its class's vtable), eased as the kinds that joined later (KindOf). 31 of the 35 (the proxy's kBaseClasses table, checked against the
// image by the Opus max review 2026-12-12; mum and medusa 2026-12-21). Left out on purpose: boosk and wdrag, fixed
// turrets with no collision (a nudge would move them off their mount); LastBomb, Menace's shot from a pool (a waiting
// one stands at -100, -100); honeb, a controller whose think 825F4170 is an empty function that 60 others share (its
// segments go back to their own rest place).
// Classes that hide themselves for a while (kHidesThinks: zombi in the ground, medusa between two crossings) clear
// +0x15 meanwhile and stand at another place then: neither sent nor eased while it is clear.
constexpr uint32_t kEnemyVxAt = 128, kEnemyVyAt = 132, kFacingAt = 120, kStonedAt = 544, kCollideAt = 293,
                   kAirborneAt = 294, kThinkSlot = 112, kShownAt = 0x15;
// The place at the end of the last frame (+112/+116, written at 82241A5C after the collision step, which itself puts an enemy
// back there), and gravity (+285: the collision step pulls it down).
constexpr uint32_t kLastXAt = 112, kGravityAt = 285, kFeetAt = 400;
constexpr uint32_t kModuleObjectAt = 0xF3D8;  // a module stand-in's object (hostctx::kStandin)
constexpr uint32_t kThinkZombi = 0x8236E9E0, kThinkMedusa = 0x822D9000;
// The Zombie's own state (0 rises at its home, 1 is about to set out, 2 walks, 3 sinks, 4 in the ground, 5 and 6 die) and the
// seconds it has walked (past 10 it sinks); the x between which a medusa crosses.
constexpr uint32_t kZombiStateAt = 0xF3A4, kZombiClockAt = 0xF3B0, kZombiWalks = 2, kMedusaLeftAt = 0xF428, kMedusaRightAt = 0xF42C;
constexpr uint32_t kLocalCopyThinks[] = {
    0x822DD1A0 /*evil*/,   0x822E7FD0 /*majo*/,   0x822E2838 /*fu_sg*/,  0x822E6720 /*spec00*/,
    0x822DAE38 /*disk00*/, 0x822E3FB8 /*snip0*/,  0x822DF750 /*fm68*/,   0x8236D278 /*ya_skl*/,
    kThinkZombi,  0x822F32D8 /*axe_am*/, 0x82323778 /*halfh*/,  0x8233E558 /*nirus*/,
    0x82352AE8 /*sf_bor*/, 0x82337A00 /*minoHD*/, 0x8232ED70 /*matan0*/, 0x82320D70 /*grasha*/,
    0x82354E58 /*sf_une*/, 0x822FE178 /*cyupa*/,  0x8230AA28 /*ent*/,    0x8235AB50 /*syoku*/,
    0x82340EC8 /*oferia*/, 0x822EE1F8 /*amala*/,
    0x822C85C0 /*armc02*/, 0x822CC4A8 /*eye*/,    0x822CFF10 /*fu_he*/,  0x822D3590 /*harpy*/,
    0x822C9C58 /*buer*/,   0x823643D8 /*troop*/,  0x82335AB0 /*mimi00*/,
    0x8233C2B0 /*mum*/,    kThinkMedusa,
};
constexpr uint32_t kThinkBoosk = 0x822F7968, kThinkWdrag = 0x82368B60;  // (fixed turrets)
constexpr uint32_t kHidesThinks[] = {kThinkZombi, kThinkMedusa};
constexpr int kEaseLogLimit = 20;  // first-ease log lines per stage
constexpr int kSummaryEvery = 30;  // a summary log line every 30 FPs (30 s)

struct State {
  hod::bus::Owner* owner = nullptr;
  std::atomic<bool> armed{false};
  // (game thread only: the stage hooks)
  Checker checker;
  HpMoves hp_moves;  // the players' HP between the FPs (the stage update)
  Sender sender;
  uint16_t seq = 0;
  uint32_t next_frame = kEveryFrames;
  std::atomic<bool> r1_on{false};   // RoomHas("r1") at the last update (logged on change; Ready reads it on any thread)
  int fps = 0;          // FPs built in this stage
  uint64_t got = 0;     // FPs received in this stage
  uint64_t alerts = 0;  // alerts in this stage
  // R1 step 2 (guard.h): lives per net id from the per-frame scan; read by the send tap and the drain (game thread,
  // but the enemy manager's send pass may run elsewhere: under lives_mu).
  std::mutex lives_mu;
  guard::Lives lives;
  std::atomic<bool> guard_on{false};
  uint64_t saved_types = 0;          // reltypes' set before R1 took it (HOD_R1_TYPES), restored when R1 goes off
  std::atomic<uint64_t> guard_drops{0};
  std::atomic<uint64_t> guard_logged{0};
  // R1 step 4b part 1 (owners.h): the owner table, under owners_mu (the stage update and the leave hook).
  std::mutex owners_mu;
  owners::Owners owners;
  bool owners_ready = false;  // reset for this stage with the host known
  uint16_t own_seq = 0;
  Room room;                             // (game thread) who plays this stage with us (room.h)
  int bad_logged = 0;                    // (game thread)
  uint64_t full = 0;                     // side::DroppedFull() as last logged
  std::vector<owners::Own> own_early;    // (game thread) OWNs of this stage from before owners_ready
  std::vector<uint32_t> left_early;      // (owners_mu) members that left this stage before owners_ready
  std::set<uint32_t> left_tell;          // (owners_mu) members that left: what they said last is said again (owners.h From)
  owners::Given given;                   // (owners_mu) the handoffs this PC sent in this stage
  int owner_logged = 0;
  // R1 step 4b part 2 (est.h). The send schedule and the received ESTs: game thread (the stage update).
  est::Schedule est_sched;
  uint16_t est_seq = 0;
  struct Got {
    est::Est est;
    uint32_t frame = 0;  // mapped to our net frame
    uint32_t from = 0;
    float path_speed = 0.f;  // (in `ease`: this PC's copy walks a patrol path)
    bool path_held = false;  // (and catches up along it: not eased by position)
    uint32_t handle = 0;     // (that copy's)
    bool hops = false;       // (it hops along its path)
  };
  // This PC's copies on patrol paths that another PC owns (est.h Track): game thread, one per net id and life.
  struct OnPath {
    uint8_t gen = 0;
    uint32_t obj = 0, handle = 0;
    float speed = 0.f;
    est::Track track;
    uint32_t seen = 0;                       // the net frame of its last place
    bool any = false, held = false;          // an EST looked at; one compared
    uint32_t looked = 0, compared = 0;       // that EST's frame; the net frame of the last comparison
    bool behind = false;                     // making something up (logged when it starts)
  };
  std::unordered_map<uint16_t, OnPath> on_path;
  uint64_t path_compared = 0;
  int path_catchups = 0, path_turns = 0;
  float path_most = 0.f;  // the most px a copy was behind or ahead along its path
  std::map<uint16_t, Got> est_got;  // the newest EST per net id, before the owner check
  // What the enemy_ease hook eases toward, rebuilt each stage frame from est_got (only ESTs from the enemy's current
  // owner at its current life and epoch, for enemies this PC does not own); read on the enemies' think threads.
  std::mutex ease_mu;
  std::unordered_map<uint16_t, Got> ease;
  // This PC's copies of others' walkers (est.h Walk), one per net id and life, while there is an EST to ease them toward.
  struct Walker {
    uint8_t gen = 0;
    uint32_t handle = 0;
    uint32_t seen = 0;  // the net frame of its last place
    est::Walk walk;
    est::Trail trail;   // (a kind eased by it: KindOf)
    float left_at = 1e9f;  // (a Panther: where the frame before left it; far off: not known)
  };
  std::unordered_map<uint16_t, Walker> walkers;  // (under ease_mu)
  uint64_t held = 0;                             // (under ease_mu) frames one was held back in this stage
  std::atomic<size_t> ease_count{0};  // ease.size(), for the hook's gate
  std::atomic<uint32_t> ease_now{0};
  std::atomic<bool> ease_on{false};
  bool ease_allowed = true;  // HOD_R1_EASE=0: never ease (read at Arm)
  hod::bus::Owner* ease_owner = nullptr;
  // per stage
  uint64_t est_sent = 0, est_recv = 0, est_bad = 0;
  std::atomic<uint64_t> eased{0};
  std::atomic<int> ease_logged{0};
  float max_err = 0.f;  // (under ease_mu)
  // The kits' push of eased copies (faults.h knock=PX): one per enemy life and stage, and the way back.
  struct Knock {
    uint8_t gen = 0;
    uint32_t at = 0;        // the net frame of the push
    float max_step = 0.f;   // the longest easing step since
    uint32_t steps = 0;
    bool back = false;      // inside the dead zone again (logged)
  };
  std::map<uint16_t, Knock> knocks;  // (under ease_mu)
  std::atomic<int> knock_px{0};      // read at Arm
  // R1 step 4c part 1 (hostctx.h). Command counts: the send tap (game threads), the dispatch tap (net thread), the
  // stage update; under cmd_mu.
  std::mutex cmd_mu;
  hostctx::Commands cmds;
  // The host_check hook's answers, rebuilt each stage frame (net id -> "this PC owns it and may decide"; only
  // enemies whose owner is not the host); read on every thread that runs an enemy or a command.
  std::mutex answers_mu;
  std::unordered_map<uint16_t, bool> answers;
  std::atomic<size_t> answers_count{0};
  std::atomic<uint32_t> self_id{0x100};  // this PC's game member id (0x100: unknown)
  std::atomic<uint32_t> self_vaddr{0};    // this PC's member (virtual address; 0 unknown), for OwnsEnemy
  std::atomic<bool> hostctx_on{false};
  std::atomic<bool> self_host{false};       // this PC is the host (UpdateAnswers)
  std::atomic<bool> company{false};         // another player is in the room (UpdateAnswers): else the game is offline (8243F6D0)
  std::atomic<uint32_t> taken_over{0};      // OnTakeOver's writes this stage
  hod::bus::Owner* take_owner = nullptr;    // its hook
  bool hostctx_allowed = true;  // HOD_R1_HOSTCHECK=0: never answer per enemy (read at Arm)
  hod::bus::Owner* ctx_owner = nullptr;  // the context hooks (all work in their gates)
  hod::bus::Owner* hc_owner = nullptr;   // the host_check hook (its own lock: only host checks wait for it)
  // per stage
  std::atomic<uint64_t> overrides{0}, override_yes{0}, owner_sends{0};
  uint64_t holds = 0, hold_timeouts = 0;
  // The desync checker's player rule: our net frame of each member's newest player record (types 0/1), stamped by
  // the dispatch tap (the receiving game thread), handed to the checker on the stage update; under rec_mu. Cleared each stage.
  std::mutex rec_mu;
  std::unordered_map<uint32_t, uint32_t> rec_frames;  // member vaddr -> our net frame
  // R1 step 4c part 2c: Dracula's controller this stage (0: none seen; written by UpdateOwners, read by UpdateAnswers)
  // and, under cmd_mu, the group ids this PC took that wait for its controller phase.
  std::mutex dracula_mu;
  std::map<uint16_t, uint32_t> dracula;  // each Dracula's controller by his group's base net id (a stage may have two)
  struct PhaseWait {
    uint32_t phase = 0;  // the sender's controller phase
    uint32_t since = 0;
    uint32_t old_owner = 0;
    uint16_t last_cmd = 0;
  };
  std::map<uint16_t, PhaseWait> phase_wait;
  uint64_t phase_waits = 0, phase_wait_timeouts = 0;
  // Part 2c-2, the receive filter (the dispatch tap; never takes owners_mu): each enemy's owner when not the host (set
  // each stage frame by UpdateAnswers), the host, and the previous owner with its command count from the latest OWN
  // (ApplyOwn); under filter_mu. filter_on: R1 on with the host checks (UpdateAnswers ran this stage).
  std::mutex filter_mu;
  std::unordered_map<uint16_t, uint32_t> filter_owner;
  uint32_t filter_host = 0;
  struct Prev {
    uint32_t owner = 0;
    uint16_t last_cmd = 0;
  };
  std::unordered_map<uint16_t, Prev> filter_prev;
  std::atomic<bool> filter_on{false};
  std::atomic<uint64_t> filter_drops{0};
};

// R1 step 4c part 1: the enemy whose per-enemy call runs on this thread (0: none). Set and cleared by the
// enemy_ctx_* hooks (the fork's own code: thread_local is fine here, R1_NETSYNC_DESIGN.md §1.3).
thread_local uint32_t t_enemy = 0;
// Part 2a: the contexts the vt+0x30 pair saved (nested inside an enemy's think), innermost last.
constexpr int kCtxStack = 8;
thread_local uint32_t t_saved[kCtxStack] = {};
thread_local int t_depth = 0;

State& S() {
  static State* s = new State();  // never destroyed: a game thread may still call in at exit
  return *s;
}

// Host bytes of a guest range, or nullptr when any of it is not on a mapped, readable guest page. Every read here
// goes through this: a field read from the wrong object can hold any value, and a plain TranslateVirtual of an
// unmapped address crashes the game (game run 2026-12-12 18:23, game_f82: a "pointer" of 0x10000, read +4).
// Committed and readable: TryTranslateVirtual checks only the protect bits, which a page the title only reserved
// also has (the game's heap reserves PAGE_READWRITE, 8265B5F0) while the host has no memory behind it (Opus max
// review 2026-12-12).
bool Readable(rex::kernel::GuestAddressSpace& space, uint32_t address) {
  rex::kernel::BaseHeap* heap = space.LookupHeap(address);
  uint32_t protect = 0, state = 0;
  return heap && heap->QueryProtect(address, &protect, &state) && (state & rex::kernel::kMemoryAllocationCommit) &&
         (protect & rex::kernel::kMemoryProtectRead);
}

const uint8_t* Bytes(uint32_t address, uint32_t size) {
  if (address < 0x10000 || size == 0 || address > 0xFFFFFFFFu - (size - 1)) return nullptr;
  auto* runtime = REX_RUNTIME();
  if (!runtime) return nullptr;
  auto& space = static_cast<rex::kernel::GuestAddressSpace&>(runtime->GetGuestHeap());
  if (!Readable(space, address) || !Readable(space, address + (size - 1))) return nullptr;
  return space.TranslateVirtual<const uint8_t*>(address);
}

bool Be32(uint32_t address, uint32_t* out) {
  const uint8_t* b = Bytes(address, 4);
  if (!b) return false;
  *out = (uint32_t(b[0]) << 24) | (uint32_t(b[1]) << 16) | (uint32_t(b[2]) << 8) | b[3];
  return true;
}

bool Be16(uint32_t address, uint16_t* out) {
  const uint8_t* b = Bytes(address, 2);
  if (!b) return false;
  *out = static_cast<uint16_t>((b[0] << 8) | b[1]);
  return true;
}

bool U8(uint32_t address, uint8_t* out) {
  const uint8_t* b = Bytes(address, 1);
  if (!b) return false;
  *out = *b;
  return true;
}

bool F32(uint32_t address, float* out) {
  uint32_t v = 0;
  if (!Be32(address, &v)) return false;
  std::memcpy(out, &v, 4);
  return std::isfinite(*out) && std::fabs(*out) < 1e9f;  // (NaN or garbage: a torn read)
}

// The host's pointer to `size` committed, readable and writable guest bytes (null otherwise).
uint8_t* WritableAt(uint32_t address, uint32_t size) {
  if (address < 0x10000 || address > 0xFFFFFFFFu - (size - 1)) return nullptr;
  auto* runtime = REX_RUNTIME();
  if (!runtime) return nullptr;
  auto& space = static_cast<rex::kernel::GuestAddressSpace&>(runtime->GetGuestHeap());
  for (const uint32_t a : {address, address + size - 1}) {
    rex::kernel::BaseHeap* heap = space.LookupHeap(a);
    uint32_t protect = 0, state = 0;
    if (!heap || !heap->QueryProtect(a, &protect, &state) || !(state & rex::kernel::kMemoryAllocationCommit) ||
        !(protect & rex::kernel::kMemoryProtectRead) || !(protect & rex::kernel::kMemoryProtectWrite))
      return nullptr;
  }
  return space.TranslateVirtual<uint8_t*>(address);
}

bool PutU8(uint32_t address, uint8_t value) {
  uint8_t* p = WritableAt(address, 1);
  if (!p) return false;
  reinterpret_cast<std::atomic<uint8_t>*>(p)->store(value, std::memory_order_relaxed);
  return true;
}

// A big-endian u32: one aligned 32-bit store, so a reader on another thread never sees half of it.
bool PutU32(uint32_t address, uint32_t v) {
  if (address & 3) return false;
  uint8_t* p = WritableAt(address, 4);
  if (!p) return false;
  v = (v >> 24) | ((v >> 8) & 0xFF00u) | ((v << 8) & 0xFF0000u) | (v << 24);
  reinterpret_cast<std::atomic<uint32_t>*>(p)->store(v, std::memory_order_relaxed);
  return true;
}

// R1 step 4b part 2: a big-endian f32 (+88/+92 are 4-aligned).
bool PutF32(uint32_t address, float value) {
  uint32_t v = 0;
  std::memcpy(&v, &value, 4);
  return std::isfinite(value) && PutU32(address, v);
}

// The object of a handle (0 when stale or unreadable).
uint32_t Resolve(uint32_t table, uint32_t handle) {
  uint32_t check = 0, obj = 0;
  if (handle == 0) return 0;
  const uint32_t entry = table + ((handle << 4) & 0xFFFF0u);
  if (!Be32(entry, &check) || check != handle || !Be32(entry + 4, &obj)) return 0;
  return obj;
}

uint16_t Host16(const uint8_t* p) { return static_cast<uint16_t>((p[0] << 8) | p[1]); }
uint32_t Host32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}
bool HostF(const uint8_t* p, float* out) {  // (as F32)
  const uint32_t v = Host32(p);
  std::memcpy(out, &v, 4);
  return std::isfinite(*out) && std::fabs(*out) < 1e9f;
}

// Every enemy object the manager lists, in its order, however many: fn(object, handle, its first kEnemyHead bytes). Each object
// is checked readable once for all its fields (these loops run every frame). The list's and the handle table's pages
// are checked as the loop enters them. Returns false when the list could not be read.
constexpr uint32_t kEnemyHead = 0x250;  // (past the last field read: pending +0x240)
static_assert(kEnemyHead <= 0x1000);    // (Bytes checks the first and the last byte's pages: 4 KB at the least)
template <typename Fn>
bool ForEachEnemy(uint32_t table, Fn fn) {
  uint32_t manager = 0, begin = 0, end = 0;
  if (!Be32(kEnemyManager, &manager) || manager == 0 || !Be32(manager + 20, &begin) || !Be32(manager + 24, &end) ||
      end < begin)
    return false;
  uint32_t row_page = 0xFFFFFFFF, at_page = 0xFFFFFFFF;
  const uint8_t *rows = nullptr, *list = nullptr;  // the host bytes of those pages
  for (uint32_t at = begin; end - at >= 4; at += 4) {
    if ((at & ~0xFFFu) != at_page) {
      at_page = at & ~0xFFFu;
      if (!(list = Bytes(at_page, 0x1000))) return false;  // (a list that runs off the heap: garbage)
    }
    const uint32_t handle = Host32(list + (at - at_page));
    if (handle == 0) continue;
    const uint32_t row = table + ((handle << 4) & 0xFFFF0u);
    if ((row & ~0xFFFu) != row_page) {
      row_page = row & ~0xFFFu;
      rows = Bytes(row_page, 0x1000);
    }
    if (!rows || Host32(rows + (row - row_page)) != handle) continue;
    const uint32_t obj = Host32(rows + (row - row_page) + 4);
    if (const uint8_t* o = Bytes(obj, kEnemyHead)) fn(obj, handle, o);
  }
  return true;
}

// Every player in the stage with its HP (the handle table `table` resolved by the caller).
void ReadPlayers(uint32_t table, std::vector<Player>* players) {
  uint32_t chars = 0, handles = 0;
  if (!Be32(kCharManager, &chars) || chars == 0 || !Be32(chars + 20, &handles) || handles == 0) return;
  for (uint32_t s = 0; s < kSlots; ++s) {
    uint32_t handle = 0, flags = 0, local = 0, player = 0, stats = 0;
    if (!Be32(handles + 4 * s, &handle)) continue;
    const uint32_t entity = Resolve(table, handle);
    if (entity == 0 || !Be32(entity + kTypeFlagsAt, &flags) || !(flags & kPlayerFlag)) continue;
    if (!Be32(entity + kLocalAt, &local) || (local != 1 && local != 2)) continue;
    Player p;
    p.slot = static_cast<uint8_t>(s);
    p.local = local == 1;
    if (!Be32(entity + kPlayerAt, &player) || !Be32(player + kStatsAt, &stats) || !F32(stats + kStatsHpAt, &p.hp))
      continue;
    p.alive = p.hp > 0.f;
    players->push_back(p);
  }
}

// Each stage frame: the players' HP for HpMoves.
void SeePlayers() {
  uint32_t table_owner = 0, table = 0;
  if (!Be32(kHandleTable, &table_owner) || table_owner == 0 || !Be32(table_owner + 172, &table) || table == 0) return;
  std::vector<Player> players;
  ReadPlayers(table, &players);
  S().hp_moves.See(players);
}

bool ReadFingerprint(Fingerprint* fp) {
  uint32_t lobby = 0;
  uint8_t row = 0;
  if (!U8(kGameState + kChapterAt, &row) || !U8(kGameState + kDifficultyAt, &fp->difficulty)) return false;
  // (gm+4035 is the stage list row; the FP carries the chapter number, which the receiver maps to its own: chsync.h)
  if (!chsync::RowToNumber(hod::chars::WideOfByte(kGameState + kChapterAt, row), &fp->chapter)) fp->chapter = 0;
  if (Be32(kGameState + kLobbyAt, &lobby) && lobby != 0) Be32(lobby + kSeedAt, &fp->seed);
  uint32_t table_owner = 0, table = 0;
  if (!Be32(kHandleTable, &table_owner) || table_owner == 0 || !Be32(table_owner + 172, &table) || table == 0)
    return false;

  ForEachEnemy(table, [&](uint32_t, uint32_t, const uint8_t* o) {
    Enemy e;
    e.net_id = Host16(o + kNetIdAt);
    float pending = 0.f;
    if (e.net_id == kNoId || !HostF(o + kHpAt, &e.hp) || !HostF(o + kPendingAt, &pending)) return;
    e.cls = Host32(o);
    e.alive = o[kDeadAt] == 0;
    e.active = o[kActiveAt] != 0;
    e.pending = pending != 0.f;
    fp->enemies.push_back(e);
  });
  std::sort(fp->enemies.begin(), fp->enemies.end(),
            [](const Enemy& a, const Enemy& b) { return a.net_id < b.net_id; });
  // (a net id twice: keep the first; the game gives each enemy its own)
  fp->enemies.erase(std::unique(fp->enemies.begin(), fp->enemies.end(),
                                [](const Enemy& a, const Enemy& b) { return a.net_id == b.net_id; }),
                    fp->enemies.end());

  ReadPlayers(table, &fp->players);
  return true;
}

std::string NameOf(uint32_t vaddr);

// Every enemy's (net id, class, dead) for the lives count: once per stage frame.
void ScanLives() {
  uint32_t table_owner = 0, table = 0;
  if (!Be32(kHandleTable, &table_owner) || table_owner == 0 || !Be32(table_owner + 172, &table) || table == 0) return;
  std::lock_guard lock(S().lives_mu);
  ForEachEnemy(table, [](uint32_t, uint32_t, const uint8_t* o) {
    if (const uint16_t id = Host16(o + kNetIdAt); id != kNoId) S().lives.Observe(id, Host32(o), o[kDeadAt] != 0);
  });
}

guard::Local LookupLife(uint16_t id) {
  std::lock_guard lock(S().lives_mu);
  return S().lives.Get(id);
}

// The map area at a point (0: none, out of the map, or unreadable).
int AreaAt(float x, float y) {
  uint32_t stage = 0, header = 0, layer = 0;
  uint16_t w = 0, h = 0;
  uint8_t area = 0;
  if (!(x >= 0.f) || !(y >= 0.f) || x > 1e6f || y > 1e6f) return 0;
  if (!Be32(kStageMap, &stage) || !Be32(stage + 0x10, &header) || !Be32(stage + 0x14, &layer)) return 0;
  if (!Be16(header + 4, &w) || !Be16(header + 6, &h)) return 0;
  const uint32_t cx = static_cast<uint32_t>(x / 16.f), cy = static_cast<uint32_t>(y / 16.f);
  if (cx >= w || cy >= h) return 0;
  return U8(layer + 2 * (cy * w + cx), &area) ? area : 0;
}

// Whether the map has a floor (collision bit 1, as sub_823C31D8 answers it: the override layer, else the low byte) within a cell
// under a point. False on a moving platform, too: who stands there is not moved.
bool FloorUnder(float x, float y) {
  uint32_t stage = 0, header = 0, layer = 0, over = 0;
  uint16_t w = 0, h = 0;
  if (!(x >= 0.f) || !(y >= 0.f) || x > 1e6f || y > 1e6f) return false;
  if (!Be32(kStageMap, &stage) || !Be32(stage + 0x10, &header) || !Be32(stage + 0x14, &layer) || !Be32(stage + 0x18, &over) ||
      !Be16(header + 4, &w) || !Be16(header + 6, &h))
    return false;
  const uint32_t cx = static_cast<uint32_t>(x / 16.f), cy = static_cast<uint32_t>(y / 16.f);
  for (uint32_t row = cy; row <= cy + 1; ++row) {
    uint8_t code = 0;
    if (cx >= w || row >= h) return false;
    if (over && !U8(over + row * w + cx, &code)) return false;
    if (!code && !U8(layer + 2 * (row * w + cx) + 1, &code)) return false;
    if (code & 1) return true;
  }
  return false;
}
// The floor under an enemy's outer feet (points +400, x and y, count +432) kStepWalker further to each side.
void PitsBeside(uint32_t obj, float x, float y, bool* left, bool* right) {
  uint32_t n = 0;
  float l = 0.f, r = 0.f, down = 0.f;
  *left = *right = true;
  if (!Be32(obj + kFeetAt + 32, &n) || n == 0 || n > 3) return;
  for (uint32_t i = 0; i < n; ++i) {
    float fx = 0.f, fy = 0.f;
    if (!F32(obj + kFeetAt + 8 * i, &fx) || !F32(obj + kFeetAt + 8 * i + 4, &fy)) return;
    l = std::min(l, fx), r = std::max(r, fx), down = i ? std::max(down, fy) : fy;
  }
  *left = !FloorUnder(x + l - est::kStepWalker, y + down + 1.f);
  *right = !FloorUnder(x + r + est::kStepWalker, y + down + 1.f);
}

void ReadPlayerViews(uint32_t table, std::vector<owners::PlayerPos>* players);

// R1 step 4c part 2b: an enemy object's fields for hostctx::Movable.
struct ObjReader : hostctx::Reader {
  explicit ObjReader(uint32_t obj) : obj(obj) {}
  bool U8(uint32_t offset, uint8_t* out) const override { return desync::U8(obj + offset, out); }
  bool U32(uint32_t offset, uint32_t* out) const override { return Be32(obj + offset, out); }
  uint32_t obj;
};

// R1 step 4b: every listed enemy's position and life, and every living player's position and member.
// Part 2c: Dracula's group as this scan saw it.
struct DraculaView {
  std::map<uint16_t, uint32_t> ctrl;   // his controller object, by the group's base net id
  std::map<uint16_t, uint16_t> base;   // a listed form's net id -> its group's base
};

void ReadOwnerViews(std::vector<owners::EnemyPos>* enemies, std::vector<owners::PlayerPos>* players,
                    DraculaView* dracula) {
  uint32_t table_owner = 0, table = 0;
  if (!Be32(kHandleTable, &table_owner) || table_owner == 0 || !Be32(table_owner + 172, &table) || table == 0) return;
  ForEachEnemy(table, [&](uint32_t obj, uint32_t, const uint8_t* o) {
    const uint32_t vtable = Host32(o);
    if (vtable == hostctx::kDraculaController) {
      if (uint32_t base = 0; Be32(obj + hostctx::kControllerBaseAt, &base) && base < kNoId)
        dracula->ctrl[static_cast<uint16_t>(base)] = obj;  // (no net id of its own: not an owned enemy)
      return;
    }
    owners::EnemyPos e;
    e.net_id = Host16(o + kNetIdAt);
    if (e.net_id == kNoId || !HostF(o + kEnemyXAt, &e.x) || !HostF(o + kEnemyYAt, &e.y)) return;
    e.alive = o[kDeadAt] == 0;
    e.gen = LookupLife(e.net_id).gen;
    e.area = AreaAt(e.x, e.y);
    e.movable = vtable != 0 && hostctx::Movable(vtable, ObjReader(obj)) &&  // (R1 step 4c part 2b)
                !grabsync::Known(e.net_id);  // (its holder owns it until the grab ends)
    if (const int form = hostctx::DraculaForm(vtable); form >= 0 && e.net_id >= form)
      dracula->base[e.net_id] = static_cast<uint16_t>(e.net_id - form);  // (part 2c)
    enemies->push_back(e);
  });
  ReadPlayerViews(table, players);
}

// Every living player's position and member (the handle table `table` resolved by the caller).
void ReadPlayerViews(uint32_t table, std::vector<owners::PlayerPos>* players) {
  std::map<int, uint32_t> member_of_slot;
  for (const auto& m : members::All())
    if (m.slot >= 0 && m.vaddr != 0) member_of_slot[m.slot] = m.vaddr;
  uint32_t chars = 0, handles = 0;
  if (!Be32(kCharManager, &chars) || chars == 0 || !Be32(chars + 20, &handles) || handles == 0) return;
  for (uint32_t s = 0; s < kSlots; ++s) {
    const auto mo = member_of_slot.find(static_cast<int>(s));
    if (mo == member_of_slot.end()) continue;
    uint32_t handle = 0, flags = 0, player = 0, stats = 0;
    float hp = 0.f;
    if (!Be32(handles + 4 * s, &handle)) continue;
    const uint32_t entity = Resolve(table, handle);
    if (entity == 0 || !Be32(entity + kTypeFlagsAt, &flags) || !(flags & kPlayerFlag)) continue;
    if (!Be32(entity + kPlayerAt, &player) || !Be32(player + kStatsAt, &stats) || !F32(stats + kStatsHpAt, &hp) ||
        hp <= 0.f)
      continue;
    owners::PlayerPos p;
    p.member = mo->second;
    p.slot = static_cast<int>(s);
    if (!F32(entity + kPlayerXAt, &p.x) || !F32(entity + kPlayerYAt, &p.y)) continue;
    p.area = AreaAt(p.x, p.y);
    players->push_back(p);
  }
}

std::string NameOf(uint32_t vaddr);
void ApplyOwn(const owners::Own& o);

void LogOwn(const owners::Own& o, const char* how) {
  auto& s = S();
  if (s.owner_logged++ >= kOwnerLogLimit) return;
  static const char* const kReasons[] = {"?", "handoff", "fallback", "spawn"};
  ONLINE_LOG("R1 owner: enemy {} (life {}) -> {} ({}, epoch {}, {})", o.net_id, o.gen, NameOf(o.owner),
             kReasons[o.reason <= owners::kSpawn ? o.reason : 0], o.epoch, how);
}

// The links to the others now, and the handoffs again for whoever may have missed them (owners.h Given; owners_mu held).
void SendAgain(uint32_t now) {
  auto& s = S();
  const uint32_t self = vnet::SelfAddress();
  std::map<uint32_t, uint64_t> links;
  for (const auto& m : vnet::Members())
    if (m.online && m.vaddr != 0 && m.vaddr != self)
      if (const auto link = vnet::RouteOf(m.vaddr)) links[m.vaddr] = link;
  for (const uint32_t member : s.given.Again(links)) {
    size_t sent = 0;
    for (const owners::Own& o : s.given.Standing(s.owners)) {
      const std::vector<uint8_t> msg = owners::Encode(o, s.own_seq++, now);
      if (!side::Send(side::Lane::kReliable, member, msg.data(), msg.size())) {
        s.given.Missed(member);  // (the rest at the next evaluation)
        break;
      }
      ++sent;
    }
    if (sent) ONLINE_LOG("R1 owner: {} handoff(s) sent again to {}: its link is another one, or one didn't go out", sent, NameOf(member));
  }
}

// HOD_FAULTS cutlink=NAME (kits only): the link to the new owner breaks with this OWN on the way. True: it doesn't get it.
bool CutLink(const mesh::Member& to, const owners::Own& o) {
  if (!vnet::Faults().CutsLink(to.name)) return false;
  if (!vnet::DropDirect(to.vaddr)) {
    ONLINE_LOG("fault cutlink: enemy {} goes to {}, but there is no direct link to cut: not struck", o.net_id, to.name);
    return false;
  }
  vnet::Faults().UseCutLink();
  ONLINE_LOG("fault cutlink: struck: the direct link to {} is cut, its handoff of enemy {} (life {}, epoch {}) lost", to.name, o.net_id,
             o.gen, o.epoch);
  return true;
}

// An OWN to every member, again to whoever misses it (owners_mu held).
void ToEverybody(const owners::Own& o, uint32_t now) {
  auto& s = S();
  const std::vector<uint8_t> msg = owners::Encode(o, s.own_seq++, now);
  s.given.Sent(o);
  const uint32_t self = vnet::SelfAddress();
  for (const auto& m : vnet::Members()) {
    if (!m.online || m.vaddr == 0 || m.vaddr == self) continue;
    if (m.vaddr == o.owner && CutLink(m, o)) continue;
    if (!side::Send(side::Lane::kReliable, m.vaddr, msg.data(), msg.size())) s.given.Missed(m.vaddr);
  }
}

// An OWN of this PC's to every member (owners_mu held).
void SendOwn(owners::Own o, uint32_t now) {
  auto& s = S();
  SendAgain(now);  // (first: from here on a change of a link counts for this one too)
  {
    std::lock_guard cl(s.cmd_mu);  // (R1 step 4c: the commands this PC sent for it, §3.2 step 5b)
    o.last_cmd = s.cmds.SentCount(o.net_id);
    s.cmds.Drop(o.net_id);
    s.phase_wait.erase(o.net_id);
  }
  ToEverybody(o, now);
  LogOwn(o, "sent");
}

// Each stage frame while R1 is on: the owner table made ready for this stage, then this PC's handoffs every
// owners::kEvalEvery net frames, sent to every member on the reliable lane.
void UpdateOwners(uint32_t now) {
  auto& s = S();
  members::Member self, host;
  if (!members::Local(&self) || !members::Host(&host) || self.vaddr == 0 || host.vaddr == 0) return;
  bool fresh = false;
  {
    std::lock_guard lock(s.owners_mu);
    if (!s.owners_ready) {
      s.owners.Reset(host.vaddr);
      s.given.Reset();
      s.owners_ready = fresh = true;
      for (const uint32_t gone : s.left_early) s.owners.MemberLeft(gone);  // (what an OWN still gives them is the host's)
      s.left_early.clear();
    }
  }
  if (fresh)
    for (const auto& o : std::exchange(s.own_early, {})) ApplyOwn(o);
  std::lock_guard lock(s.owners_mu);
  // The host left and the stage goes on (only then: a list that names another one while he is here changes nothing).
  if (const uint32_t old = s.owners.Host(); old != host.vaddr && (s.owners.Left(old) || !members::ByVaddr(old, nullptr))) {
    const auto taken = s.owners.NewHost(host.vaddr);
    s.left_tell.insert(old);  // (his leave may not have been told here)
    ONLINE_LOG("R1 owner: {} is the host now: {} enemies of {} and every new one are {}", NameOf(host.vaddr), taken.size(), NameOf(old),
               host.vaddr == self.vaddr ? "this PC's" : "theirs");
  }
  if (!s.left_tell.empty()) {
    SendAgain(now);
    size_t again = 0;
    for (const uint32_t gone : std::exchange(s.left_tell, {}))
      for (const owners::Own& o : s.owners.From(gone)) {
        ToEverybody(o, now);
        ++again;
      }
    if (again) ONLINE_LOG("R1 owner: {} handoff(s) said again: who told them has left", again);
  }
  if (!s.owners.Due(now)) return;
  SendAgain(now);
  std::vector<owners::EnemyPos> enemies;
  std::vector<owners::PlayerPos> players;
  DraculaView dracula;
  ReadOwnerViews(&enemies, &players, &dracula);
  if (!dracula.ctrl.empty()) {
    std::lock_guard dl(s.dracula_mu);
    s.dracula = dracula.ctrl;
  }
  for (owners::Own o : s.owners.Evaluate(self.vaddr, now, enemies, players)) {
    // Part 2c: Dracula's active form moved: its two siblings go with it, all carrying this PC's controller phase.
    const auto of = dracula.base.find(o.net_id);
    const bool group = of != dracula.base.end();
    const auto ctrl = group ? dracula.ctrl.find(of->second) : dracula.ctrl.end();
    uint32_t phase = 0;
    if (ctrl != dracula.ctrl.end() && Be32(ctrl->second + hostctx::kControllerPhaseAt, &phase) && phase < 0xFF)
      o.phase = static_cast<uint8_t>(phase + 1);
    SendOwn(o, now);
    if (!group) continue;
    for (int i = 0; i < 3; ++i) {
      const uint16_t sib = static_cast<uint16_t>(of->second + i);
      owners::Own g;
      if (sib == o.net_id || !s.owners.Give(self.vaddr, sib, LookupLife(sib).gen, o.owner, &g)) continue;
      g.phase = o.phase;
      SendOwn(g, now);
    }
  }
}

// Part 2c: this PC's controller phase of the Dracula whose form has this net id (false when he has none known this stage).
bool ControllerPhase(uint16_t net_id, uint32_t* out) {
  uint32_t ctrl = 0;
  {
    std::lock_guard lock(S().dracula_mu);
    const auto next = S().dracula.upper_bound(net_id);  // (the last base at or below it)
    if (next == S().dracula.begin()) return false;
    if (const auto at = std::prev(next); net_id - at->first <= 2) ctrl = at->second;
  }
  uint32_t vtable = 0;
  return ctrl != 0 && Be32(ctrl, &vtable) && vtable == hostctx::kDraculaController &&
         Be32(ctrl + hostctx::kControllerPhaseAt, out);
}

// A peer's OWN (from the drain).
void ApplyOwn(const owners::Own& o) {
  auto& s = S();
  std::lock_guard lock(s.owners_mu);
  if (!s.owners_ready) {  // (the host is not known yet, or a member's R1: kept, it is sent only once)
    if (s.own_early.size() < kEarlyOwns) s.own_early.push_back(o);
    return;
  }
  const uint32_t before = s.owners.OwnerOf(o.net_id);
  if (!s.owners.Apply(o)) return;
  {
    std::lock_guard fl(s.filter_mu);  // (part 2c-2: the previous owner's commands still pass the filter)
    s.filter_prev[o.net_id] = State::Prev{before, o.last_cmd};
    // (and the new owner at once: its commands may come before the next UpdateAnswers refresh)
    if (const uint32_t now_owner = s.owners.OwnerOf(o.net_id); now_owner == s.owners.Host())
      s.filter_owner.erase(o.net_id);
    else
      s.filter_owner[o.net_id] = now_owner;
  }
  LogOwn(o, "received");
  if (s.owners.Left(o.from)) s.left_tell.insert(o.from);  // (it came after its sender's leave)
  // R1 step 4c (§3.2 step 5b): taking an enemy from another PC, decide only once its commands are in.
  members::Member self;
  std::lock_guard cl(s.cmd_mu);
  if (members::Local(&self) && self.vaddr != 0 && o.owner == self.vaddr && before != self.vaddr) {
    const uint32_t now = netframe::Now();
    s.cmds.Hold(o.net_id, before, o.last_cmd, now);
    ++s.holds;
    // Part 2c: a Dracula form: first wait for our controller to reach the sender's phase (UpdateAnswers).
    uint32_t phase = 0;
    if (o.phase > 0 && (!ControllerPhase(o.net_id, &phase) || phase < o.phase - 1u)) {
      s.phase_wait[o.net_id] = State::PhaseWait{o.phase - 1u, now, before, o.last_cmd};
      ++s.phase_waits;
    } else {
      s.phase_wait.erase(o.net_id);
    }
  } else {
    s.cmds.Drop(o.net_id);
    s.phase_wait.erase(o.net_id);
  }
}

// The leave hook (nettap H3): before the member map forgets the member.
void OnMemberLeave(uint32_t member_id) {
  members::Member m;
  if (!members::ById(static_cast<uint8_t>(member_id), &m) || m.vaddr == 0) return;
  auto& s = S();
  std::lock_guard lock(s.owners_mu);
  s.left_tell.insert(m.vaddr);
  if (!s.owners_ready) {
    s.left_early.push_back(m.vaddr);
    return;
  }
  const auto back = s.owners.MemberLeft(m.vaddr);
  for (const auto& o : back) LogOwn(o, "member left");
  if (!back.empty()) ONLINE_LOG("R1 owner: {} left; the host takes its {} enemies", NameOf(m.vaddr), back.size());
}

// R1 step 4b part 2: a local-copy class (or a clone of one), by its think.
// One that hides now is not (kHidesThinks). A script enemy is one: every PC runs its script, and the stand-in's place goes to its
// object before each think (82254F80) and comes back after it. So are the DLC enemies whose module never asks for the host
// (dlckinds.h), and the copies with settings of their own, of the game's enemies (clonesai.h) and of DLC ones (dlccopy.h): with the
// script alone (mode 2) of any base but those fixed in their place and the four big DLC bosses.
struct CopyKind {
  bool local = false;
  bool one_way = false;
  bool turns = false;  // to and fro (dlckinds.h)
  bool trail = false;  // eased by est.h Settle (the kinds that joined on 2026-12-24)
  bool still = false;  // sent, but this PC's is not moved now
  bool rounds = false;  // it sets out from its home again and again (est.h SameRound)
  uint32_t panther = 0;  // its module's object (LookFar)
  bool runs = false;     // ... and it runs
};
bool GoesToAndFro(uint32_t object, dlckinds::Turns turns) {
  uint8_t hard = 0;
  return turns == dlckinds::Turns::kYes || (turns == dlckinds::Turns::kOnHard && U8(object + dlckinds::kHardAt, &hard) && hard);
}
CopyKind KindOf(uint32_t obj) {
  CopyKind k;
  if (hod::scriptenemy::IsStandin(obj)) {
    k.local = true;
    return k;
  }
  uint32_t vtable = 0, think = 0;
  if (!Be32(obj, &vtable) || !Be32(vtable + kThinkSlot, &think)) return k;
  if (vtable == hostctx::kStandin) {
    uint32_t object = 0, table = 0, own = 0, state = 0;
    if (!Be32(obj + kModuleObjectAt, &object) || !object || !Be32(object, &table) || !Be32(table + dlckinds::kThinkSlot, &own)) return k;
    const char* base = nullptr;
    int mode = 0;
    if (hod::scriptenemy::DlcCopy(object, own, &base, &own, &mode) && mode == 2) {
      const auto is = [&](const char* name) { return std::strcmp(base, name) == 0; };
      k.local = k.trail = std::none_of(std::begin(dlckinds::kFixed), std::end(dlckinds::kFixed), is) &&
                          std::none_of(std::begin(dlckinds::kBig), std::end(dlckinds::kBig), is);
      k.turns = GoesToAndFro(object, dlckinds::TurnsOf(base));
      return k;
    }
    const dlckinds::Kind* d = dlckinds::ByThink(own);
    if (!d || !Be32(object + dlckinds::kStateAt, &state)) return k;
    const uint32_t bit = state < 32 ? 1u << state : 0u;
    k.trail = true, k.one_way = d->one_way, k.turns = GoesToAndFro(object, d->turns), k.still = (d->still & bit) != 0;
    k.local = (d->hidden & bit) == 0;
    if (own == dlckinds::kPanther) k.panther = object, k.runs = state == dlckinds::kPantherRun;
    return k;
  }
  const int routed = hod::clonesai::RoutedMode(obj);
  k.trail = routed >= 0;
  if (routed == 2) {
    k.local = think != kThinkBoosk && think != kThinkWdrag;
    return k;
  }
  if (std::find(std::begin(kLocalCopyThinks), std::end(kLocalCopyThinks), think) == std::end(kLocalCopyThinks)) return k;
  uint8_t shown = 1;
  if (std::find(std::begin(kHidesThinks), std::end(kHidesThinks), think) != std::end(kHidesThinks) &&
      (!U8(obj + kShownAt, &shown) || !shown))
    return k;
  k.local = true, k.one_way = think == kThinkMedusa;
  // (by the trail as the DLC Medusa Head: one ahead flies slower, and one in another crossing is left alone)
  if (k.one_way) k.trail = true;
  if (think == kThinkZombi) {
    uint32_t state = 0;
    k.rounds = true, k.still = !Be32(obj + kZombiStateAt, &state) || state != kZombiWalks;
  }
  return k;
}

// A peer's EST message (from the drain): kept per net id, the newest, until UpdateEst checks it against the owners.
void TakeEst(uint32_t from, const uint8_t* data, size_t size) {
  auto& s = S();
  std::vector<est::Est> got;
  uint32_t frame = 0, mapped = 0;
  if (!est::Decode(data, size, &got, &frame) || !netframe::Get().MapFrame(from, frame, &mapped)) {
    ++s.est_bad;
    return;
  }
  // (a frame far ahead of ours is a bad clock mapping: it would never go stale)
  if (static_cast<int32_t>(mapped - netframe::Now()) > static_cast<int32_t>(est::kExtrapCap) * 2) {
    ++s.est_bad;
    return;
  }
  for (const auto& e : got) {
    ++s.est_recv;
    auto it = s.est_got.find(e.net_id);
    if (it != s.est_got.end() && static_cast<int32_t>(mapped - it->second.frame) < 0)
      continue;  // (an older one, late on the unreliable lane: e.g. the previous owner's)
    s.est_got[e.net_id] = State::Got{e, mapped, from};
  }
}

// Each stage frame while R1 is on: this PC's ESTs for the local-copy enemies it owns (est.h schedule), then the ease
// table for the hook: the received ESTs that come from the enemy's current owner at its current life and epoch.
void LogPaths(const char* when) {
  auto& s = S();
  if (s.path_compared)
    ONLINE_LOG("R1 path: {}: {} place(s) of enemies on paths compared, at most {:.1f} px apart along the path, {} "
               "catch-up(s), {} turn(s)", when, s.path_compared, s.path_most, s.path_catchups, s.path_turns);
}

void LogHeld(const char* when) {  // (ease_mu held)
  if (S().held) ONLINE_LOG("R1 hold: {}: {} frame(s) a walker ahead of its owner's was held back", when, S().held);
}

void ClearEase() {
  auto& s = S();
  std::lock_guard lock(s.ease_mu);
  s.ease.clear();
  s.walkers.clear();
  s.ease_count.store(0, std::memory_order_relaxed);
}

// This frame's place of our copy of another PC's enemy on a patrol path.
void NotePlace(const est::Est& e, uint32_t obj, uint32_t handle, const hod::levelrules::PathMove& path, uint32_t now) {
  State::OnPath& p = S().on_path[e.net_id];
  if (p.gen != e.gen || p.handle != handle || p.obj != obj) p = State::OnPath{};
  p.gen = e.gen, p.obj = obj, p.handle = handle, p.speed = path.speed, p.seen = now;
  p.track.Add({now, e.x, e.y, path.vx, path.vy, path.made_up});
}

// The newest EST of such an enemy against our copy's place at that frame: it walks faster or slower until it is level.
void FollowPath(uint16_t id, State::Got* g, uint32_t now) {
  auto& s = S();
  const auto it = s.on_path.find(id);
  if (it == s.on_path.end() || it->second.gen != g->est.gen || it->second.seen != now) return;
  State::OnPath& p = it->second;
  if ((!p.any || p.looked != g->frame) && static_cast<int32_t>(now - g->frame) >= 0) {
    p.any = true, p.looked = g->frame;
    float behind = 0.f;
    bool apart = false;
    if (p.track.Behind(g->est, g->frame, p.speed, &behind, &apart)) {
      p.held = true, p.compared = now;
      ++s.path_compared;
      s.path_most = std::max(s.path_most, std::fabs(behind));
      if (s.ease_allowed) hod::levelrules::PathCatchUp(p.obj, p.handle, behind);
      if (behind != 0.f && !p.behind && s.path_catchups++ < kEaseLogLimit)
        ONLINE_LOG("R1 path: enemy {} (life {}) {:.1f} px {} the owner's on its path: it makes that up walking", id,
                   g->est.gen, std::fabs(behind), behind > 0.f ? "behind" : "ahead of");
      p.behind = behind != 0.f;
    } else if (apart) {  // (the PCs' records of the path differ: ours goes on along the owner's stretch of it)
      const int turned = s.ease_allowed ? hod::levelrules::PathTurn(p.obj, p.handle, g->est.x, g->est.y, g->est.vx, g->est.vy) : 0;
      if (turned == 0) p.held = false;
      if (turned == 2) {
        p.held = true, p.compared = now;
        if (s.path_turns++ < kEaseLogLimit)
          ONLINE_LOG("R1 path: enemy {} (life {}) walked its path another way than the owner's: turned", id, g->est.gen);
      }
    } else if (const float v = std::hypot(g->est.vx, g->est.vy); v > 0.5f && std::fabs(v - p.speed) > 0.02f * p.speed + 0.5f) {
      p.held = false;  // (the owner's left the path, e.g. awake: eased by position at once)
    }
  }
  g->path_speed = p.speed, g->handle = p.handle;
  g->path_held = p.held && now - p.compared <= est::kPathHold;
}

// The places of the walkers in `ease` against their owners' ESTs. (ease_mu held)
struct WalkPlace {
  uint16_t id = 0;
  uint8_t gen = 0;
  uint32_t handle = 0;
  float x = 0.f, y = 0.f, vx = 0.f, vy = 0.f;
  bool walks = false, trail = false;
};
void FollowWalkers(const std::vector<WalkPlace>& places, const std::unordered_map<uint16_t, State::Got>& ease, uint32_t now) {
  auto& s = S();
  for (const WalkPlace& p : places) {
    const auto g = ease.find(p.id);
    if (g == ease.end() || g->second.est.gen != p.gen) continue;
    State::Walker& w = s.walkers[p.id];
    if (w.gen != p.gen || w.handle != p.handle) w = State::Walker{};
    w.gen = p.gen, w.handle = p.handle, w.seen = now;
    if (p.walks) w.walk.Add(now, p.x, p.vx), w.walk.Compare(g->second.est, g->second.frame);
    if (p.trail) w.trail.Add(now, p.x, p.y, p.vx, p.vy), w.trail.Compare(g->second.est, g->second.frame);
  }
  std::erase_if(s.walkers, [&](const auto& w) { return w.second.seen != now; });
}

void UpdateEst(uint32_t now) {
  auto& s = S();
  members::Member self;
  uint32_t table_owner = 0, table = 0;
  if (!members::Local(&self) || self.vaddr == 0 || !Be32(kHandleTable, &table_owner) || table_owner == 0 ||
      !Be32(table_owner + 172, &table) || table == 0)
    return ClearEase();  // (no easing toward a target whose clock would stand still)
  std::vector<owners::PlayerPos> players;
  ReadPlayerViews(table, &players);

  // Owned, alive, active local-copy enemies.
  std::vector<est::Est> mine;
  std::vector<est::Candidate> cands;
  std::vector<WalkPlace> walking;  // (the others' walkers)
  std::unordered_set<uint16_t> hoppers;  // (that hop along a patrol path)
  {
    std::lock_guard lock(s.owners_mu);
    ForEachEnemy(table, [&](uint32_t obj, uint32_t handle, const uint8_t* o) {
      est::Est e;
      float facing = 0.f;
      e.net_id = Host16(o + kNetIdAt);
      if (e.net_id == kNoId || o[kDeadAt] != 0 || o[kActiveAt] == 0) return;
      CopyKind kind = KindOf(obj);
      hod::levelrules::PathMove path;
      bool led = hod::levelrules::PathMotion(obj, handle, &path);   // (a patrol path leads it: alike on every PC)
      if (!kind.local && !led) return;
      // (by hops of its own: eased while it sits, by the places of the two at one and the same frame: est.h Trail. Toward the
      // owner's last known place, up to half a second old, it would be pulled back from where both are)
      if (path.hops) led = false, kind.trail = true, hoppers.insert(e.net_id);
      if (!HostF(o + kEnemyXAt, &e.x) || !HostF(o + kEnemyYAt, &e.y) || !HostF(o + kEnemyVxAt, &e.vx) ||
          !HostF(o + kEnemyVyAt, &e.vy) || !HostF(o + kFacingAt, &facing) || !HostF(o + kHpAt, &e.hp))
        return;
      if (grabsync::Known(e.net_id)) return;  // (in a player's hand or thrown: every PC has its place from that)
      const guard::Local life = LookupLife(e.net_id);
      if (!life.found) return;
      e.gen = life.gen;
      e.facing = facing > 0.f ? 1 : 0;
      uint32_t owner = 0;
      if (!s.owners_ready || !s.owners.Info(e.net_id, e.gen, &owner, &e.epoch)) return;
      bool on_path = false;
      // (on a patrol path: its real velocity, which +128 / +132 do not hold; stoned it stands)
      uint8_t stoned = 0;
      if (led && U8(obj + kStonedAt, &stoned)) {
        on_path = true;
        if (stoned) path.vx = path.vy = 0.f;
        e.vx = path.vx;
        if (path.flyer) e.vy = path.vy;
        if (owner != self.vaddr) NotePlace(e, obj, handle, path, now);
        else if (path.owed != 0.f) hod::levelrules::PathCatchUp(obj, handle, 0.f);  // (ours now: the others follow it)
      }
      if (owner != self.vaddr && !on_path && (o[kCollideAt] != 0 || kind.trail) && est::Sendable(e))
        walking.push_back({e.net_id, e.gen, handle, e.x, e.y, e.vx, e.vy, o[kCollideAt] != 0, kind.trail});
      if (owner != self.vaddr || !est::Sendable(e)) return;
      est::Candidate c;
      c.net_id = e.net_id;
      c.near_dist = std::numeric_limits<float>::infinity();
      for (const auto& p : players) {
        if (p.member == self.vaddr) continue;
        const float dx = std::fabs(p.x - e.x), dy = std::fabs(p.y - e.y);
        c.near_dist = std::min(c.near_dist, std::hypot(dx, dy));
        if (dx <= est::kNearDx && dy <= est::kNearDy) c.near = true;
      }
      mine.push_back(e);
      cands.push_back(c);
    });
  }
  std::vector<est::Est> due;
  for (size_t i : s.est_sched.Due(now, cands)) due.push_back(mine[i]);
  for (const auto& msg : est::Encode(due, &s.est_seq, now))
    side::Send(side::Lane::kUnreliable, side::kAll, msg.data(), msg.size());
  s.est_sent += due.size();

  // (a copy that left its path, died or is ours now: nothing to compare)
  std::erase_if(s.on_path, [&](const auto& p) { return now - p.second.seen > est::kTrackMax; });

  // The ease table.
  std::unordered_map<uint16_t, State::Got> ease;
  {
    std::lock_guard lock(s.owners_mu);
    for (auto it = s.est_got.begin(); it != s.est_got.end();) {
      const State::Got& g = it->second;
      const guard::Local life = LookupLife(it->first);
      if (static_cast<int32_t>(now - g.frame) > static_cast<int32_t>(est::kStaleFrames) ||
          (life.found && g.est.gen != life.gen) || grabsync::Known(it->first)) {
        it = s.est_got.erase(it);  // (stale, another life's, or from before a player's grab)
        continue;
      }
      uint32_t owner = 0;
      uint16_t epoch = 0;
      if (life.found && s.owners_ready && s.owners.Info(it->first, g.est.gen, &owner, &epoch) &&
          owner != self.vaddr && owner == g.from && epoch == g.est.epoch) {
        State::Got& to = ease.emplace(it->first, g).first->second;
        FollowPath(it->first, &to, now);
        to.hops = hoppers.contains(it->first);
      }
      ++it;
    }
  }
  std::lock_guard lock(s.ease_mu);
  FollowWalkers(walking, ease, now);
  s.ease.swap(ease);
  s.ease_count.store(s.ease.size(), std::memory_order_relaxed);
  s.ease_now.store(now, std::memory_order_relaxed);
}

// The stage's script enemies as the owner table has them (enemywords.h), after the places.
void UpdateWords(bool r1) {
  auto& s = S();
  std::vector<enemywords::Row> rows;
  uint32_t table_owner = 0, table = 0;
  if (r1 && hod::scriptenemy::AnyStandin() && Be32(kHandleTable, &table_owner) && table_owner != 0 &&
      Be32(table_owner + 172, &table) && table != 0) {
    std::lock_guard lock(s.owners_mu);
    if (s.owners_ready)
      ForEachEnemy(table, [&](uint32_t obj, uint32_t, const uint8_t* o) {
        enemywords::Row row;
        row.net_id = Host16(o + kNetIdAt);
        if (row.net_id == kNoId || !hod::scriptenemy::IsStandin(obj)) return;
        const guard::Local life = LookupLife(row.net_id);
        if (!life.found || !s.owners.Info(row.net_id, life.gen, &row.owner, &row.epoch)) return;
        row.gen = life.gen;
        rows.push_back(row);
      });
    std::lock_guard ease(s.ease_mu);   // (its places are the current owner's, at this life and epoch)
    for (auto& row : rows) row.fresh = s.ease.count(row.net_id) != 0;
  }
  enemywords::Update(rows);
}

// The enemy_ease hook (enemy.think.post, 82241984): after an enemy's think, before its collision step. r31 = enemy.
// Runs on whichever thread runs that enemy's think.
// (the gate: nothing to ease toward on this PC, e.g. the host while it owns every enemy, skips the handler)
bool EaseGate(const hod::bus::HookCall&, void*) {
  return S().ease_on.load(std::memory_order_relaxed) && S().ease_count.load(std::memory_order_relaxed) > 0;
}

// HOD_FAULTS knock=PX (kits only): the first time this PC's copy of an enemy's life stands in the dead zone, push it PX
// sideways (true: nothing else this frame); then follow it until it is back there. The push may end in a wall: the
// kit's level leaves the room.
bool Knocked(uint32_t obj, uint16_t id, const est::EaseIn& in, const est::EaseOut& out, int px) {
  auto& s = S();
  std::lock_guard lock(s.ease_mu);
  auto it = s.knocks.find(id);
  if (it == s.knocks.end() || it->second.gen != in.est.gen) {
    if (out.err >= out.dead || (!in.flier && !in.on_ground)) return false;
    if (!PutF32(obj + kEnemyXAt, in.x + static_cast<float>(px))) return false;
    State::Knock k;
    k.gen = in.est.gen, k.at = in.now;
    s.knocks[id] = k;
    ONLINE_LOG("R1 knock: enemy {} (life {}) pushed {} px at net frame {}: x {:.1f} -> {:.1f}", id, in.est.gen, px,
               in.now, in.x, in.x + static_cast<float>(px));
    return true;
  }
  State::Knock& k = it->second;
  if (k.back) return false;
  if (out.move) ++k.steps, k.max_step = std::max(k.max_step, std::hypot(out.dx, out.dy));
  if (out.err < out.dead) {
    k.back = true;
    ONLINE_LOG("R1 knock: enemy {} (life {}) back {:.1f} px from the owner's after {} frames, {} easing step(s), the "
               "longest {:.2f} px", id, in.est.gen, out.err, in.now - k.at, k.steps, k.max_step);
  }
  return false;
}

// What the easing moved such an enemy by is a part of its round.
void CountRound(uint32_t obj, const CopyKind& kind, float dx, float vx) {
  float clock = 0.f;
  if (kind.rounds && dx != 0.f && F32(obj + kZombiClockAt, &clock)) PutF32(obj + kZombiClockAt, est::RoundClock(clock, dx, vx));
}

// A Panther's copy on the spot at a wall, its owner's not there: its own code sees the wall in the next frame, and turns.
void LookFar(uint32_t object, bool far) {
  for (const uint32_t at : {dlckinds::kProbeLeftAt, dlckinds::kProbeRightAt}) {
    const float to = far ? dlckinds::kProbeFar : dlckinds::kProbeNear, from = far ? dlckinds::kProbeNear : dlckinds::kProbeFar;
    float x = 0.f;
    if (F32(object + at, &x) && (x == from || x == -from)) PutF32(object + at, x < 0.f ? -to : to);
  }
}

// The kinds eased by the trail (est.h Settle).
hod::bus::Result SettleCopy(uint32_t obj, uint16_t id, const est::EaseIn& in, const CopyKind& kind) {
  auto& s = S();
  est::SettleIn to;
  float last_x = 0.f;
  uint8_t gravity = 1;
  if (!F32(obj + kLastXAt, &last_x) || !U8(obj + kGravityAt, &gravity)) return hod::bus::Result::kContinue;
  to.step = in.x - last_x, to.vx = in.vx_local, to.est_vx = in.est.vx;
  to.flier = in.flier, to.on_ground = in.on_ground, to.falls = gravity != 0, to.one_way = in.one_way, to.turns = kind.turns;
  to.pit_left = in.pit_left, to.pit_right = in.pit_right;
  if (kind.panther) {
    float before = 1e9f;
    {
      std::lock_guard lock(s.ease_mu);
      if (const auto w = s.walkers.find(id); w != s.walkers.end() && w->second.gen == in.est.gen)
        before = std::exchange(w->second.left_at, last_x);
    }
    LookFar(kind.panther, kind.runs && est::OnTheSpot(to, last_x - before));
  }
  if (uint32_t vtable = 0, object = 0; to.one_way && Be32(obj, &vtable)) {
    const bool dlc = vtable == hostctx::kStandin;
    float l = 0.f, r = 0.f;
    const bool got = dlc ? Be32(obj + kModuleObjectAt, &object) && F32(object + dlckinds::kLeftAt, &l) && F32(object + dlckinds::kRightAt, &r)
                         : F32(obj + kMedusaLeftAt, &l) && F32(obj + kMedusaRightAt, &r);
    if (got && r - l > 32.f && r - l < 1e5f) to.half_way = (r - l) / 2.f;
  }
  est::SettleOut out;
  {
    std::lock_guard lock(s.ease_mu);
    const auto w = s.walkers.find(id);
    if (w == s.walkers.end() || w->second.gen != in.est.gen) return hod::bus::Result::kContinue;
    out = est::Settle(to, &w->second.walk, &w->second.trail);
    if (!w->second.trail.known()) return hod::bus::Result::kContinue;
    s.max_err = std::max(s.max_err, out.err);
    if (out.dx * to.vx < 0.f && !to.flier) ++s.held;
  }
  if (const int knock = s.knock_px.load(std::memory_order_relaxed); knock) {
    est::EaseOut seen;
    seen.move = out.move, seen.dx = out.dx, seen.dy = out.dy, seen.err = out.err, seen.dead = est::kDeadZone;
    if (Knocked(obj, id, in, seen, knock)) return hod::bus::Result::kContinue;
  }
  if (!out.move) return hod::bus::Result::kContinue;
  if ((out.dx != 0.f && !PutF32(obj + kEnemyXAt, in.x + out.dx)) || (out.dy != 0.f && !PutF32(obj + kEnemyYAt, in.y + out.dy)))
    return hod::bus::Result::kContinue;
  CountRound(obj, kind, out.dx, in.vx_local);
  const uint64_t n = s.eased.fetch_add(1, std::memory_order_relaxed);
  if (n % 60 == 0 && s.ease_logged.fetch_add(1, std::memory_order_relaxed) < kEaseLogLimit)
    ONLINE_LOG("R1 ease: enemy {} (life {}) {:.1f} px from the owner's, moved ({:+.2f}, {:+.2f}){}", id, in.est.gen, out.err,
               out.dx, out.dy, in.flier ? " (flier)" : "");
  return hod::bus::Result::kContinue;
}

hod::bus::Result OnEase(hod::bus::HookCall& call, void*) {
  auto& s = S();
  const uint32_t obj = call.reg(0).u32;
  uint16_t id = 0;
  uint8_t dead = 0, active = 0, stoned = 0, collide = 0, airborne = 0;
  if (!Be16(obj + kNetIdAt, &id) || id == kNoId) return hod::bus::Result::kContinue;
  est::EaseIn in;
  bool path_held = false, hops = false;
  uint32_t handle = 0;
  {
    std::lock_guard lock(s.ease_mu);
    const auto it = s.ease.find(id);
    if (it == s.ease.end()) return hod::bus::Result::kContinue;
    in.est = it->second.est;
    in.est_frame = it->second.frame;
    in.path_speed = it->second.path_speed;
    path_held = it->second.path_held, handle = it->second.handle, hops = it->second.hops;
  }
  if (!U8(obj + kDeadAt, &dead) || dead || !U8(obj + kActiveAt, &active) || !active ||
      !U8(obj + kStonedAt, &stoned) || stoned || !U8(obj + kCollideAt, &collide) ||
      !U8(obj + kAirborneAt, &airborne))
    return hod::bus::Result::kContinue;
  CopyKind kind = KindOf(obj);
  // (a kind the host decides for that hops along a path: between two hops only)
  const bool sits = hops && collide != 0 && airborne == 0;
  if (sits) kind.trail = true;
  if ((!kind.local && !path_held && !sits) || !F32(obj + kEnemyXAt, &in.x) || !F32(obj + kEnemyYAt, &in.y) ||
      !F32(obj + kEnemyVxAt, &in.vx_local))
    return hod::bus::Result::kContinue;
  in.now = s.ease_now.load(std::memory_order_relaxed);
  in.flier = collide == 0;
  in.one_way = kind.one_way;
  in.on_ground = collide != 0 && airborne == 0;
  if (in.on_ground && !path_held) PitsBeside(obj, in.x, in.y, &in.pit_left, &in.pit_right);
  if (!path_held && (kind.still || (kind.rounds && in.path_speed == 0.f && !est::SameRound(in)))) return hod::bus::Result::kContinue;
  if (kind.trail && in.path_speed == 0.f) return SettleCopy(obj, id, in, kind);
  // A walker's copy ahead of its owner's gives back a part of the step it just took. Not while gravity pulls it in a jump or
  // fall: shorter, that would end somewhere else.
  float back = 0.f;
  if (!in.flier && !path_held) {
    uint8_t gravity = 1;
    float last_x = 0.f;
    const bool may = F32(obj + kLastXAt, &last_x) && (in.on_ground || (U8(obj + kGravityAt, &gravity) && !gravity));
    std::lock_guard lock(s.ease_mu);
    if (const auto w = s.walkers.find(id); w != s.walkers.end() && w->second.gen == in.est.gen) {
      if (may) back = w->second.walk.Hold(in.x - last_x, in.vx_local);
      if (back != 0.f) ++s.held;
      in.ahead = w->second.walk.ahead();
    }
  }
  float px = 0.f, py = 0.f;
  if (!est::Target(in, &px, &py)) {
    if (back != 0.f && PutF32(obj + kEnemyXAt, in.x + back)) CountRound(obj, kind, back, in.vx_local);
    return hod::bus::Result::kContinue;
  }
  const int here = AreaAt(in.x, in.y);
  in.same_area = here > 0 && here == AreaAt(px, py);
  const est::EaseOut out = est::Ease(in);
  if (const int knock = s.knock_px.load(std::memory_order_relaxed); knock && Knocked(obj, id, in, out, knock))
    return hod::bus::Result::kContinue;
  if (path_held) {  // (it catches up along its path: walking, and by steps when it is too far behind for that)
    float dx = 0.f, dy = 0.f;
    if (hod::levelrules::PathPull(obj, handle, in.x, in.y, in.flier ? est::kStepNear : est::kStepWalker, &dx, &dy)) {
      PutF32(obj + kEnemyXAt, in.x + dx);
      if (dy != 0.f) PutF32(obj + kEnemyYAt, in.y + dy);
    }
    return hod::bus::Result::kContinue;
  }
  if (!out.move) {
    if (back != 0.f && PutF32(obj + kEnemyXAt, in.x + back)) CountRound(obj, kind, back, in.vx_local);
    return hod::bus::Result::kContinue;
  }
  if (!PutF32(obj + kEnemyXAt, in.x + back + out.dx) || (out.dy != 0.f && !PutF32(obj + kEnemyYAt, in.y + out.dy)))
    return hod::bus::Result::kContinue;
  CountRound(obj, kind, back + out.dx, in.vx_local);
  const uint64_t n = s.eased.fetch_add(1, std::memory_order_relaxed);
  {
    std::lock_guard lock(s.ease_mu);
    s.max_err = std::max(s.max_err, out.err);
    if (const auto w = s.walkers.find(id); out.dx != 0.f && w != s.walkers.end()) w->second.walk.Pushed(out.dx, in.vx_local);
  }
  // (one line per 60 moves, kEaseLogLimit a stage)
  if (n % 60 == 0 && s.ease_logged.fetch_add(1, std::memory_order_relaxed) < kEaseLogLimit)
    ONLINE_LOG("R1 ease: enemy {} (life {}) {:.1f} px from the owner's, moved ({:+.2f}, {:+.2f}){}{}", id,
               in.est.gen, out.err, out.dx, out.dy, in.flier ? " (flier)" : "", in.same_area ? "" : " (other area)");
  return hod::bus::Result::kContinue;
}

// R1 step 4c part 1 (hostctx.h): the enemy context and the per-enemy host answer.
// The context is set and cleared in the hooks' gates, which run before any owner lock with nothing held (bus.h): a
// handler can be skipped when its owner's lock stays busy, a gate never is, so a context is always cleared and
// enemies on different threads never wait for each other. The gates return false: their handler never runs. (bus.h
// asks gates to only read; writing this thread's own t_enemy is the one, thread-private, exception.)
bool CtxSetGate(const hod::bus::HookCall& call, void*) {
  t_enemy = call.reg(0).u32;
  t_depth = 0;  // (top level: nothing nested is open)
  return false;
}

bool CtxClearGate(const hod::bus::HookCall&, void*) {
  t_enemy = 0;
  t_depth = 0;
  return false;
}

// The vt+0x30 pair (part 2a): nested inside an enemy's collision query, so it saves and restores the outer context.
bool CtxPushGate(const hod::bus::HookCall& call, void*) {
  if (t_depth < kCtxStack) t_saved[t_depth] = t_enemy;
  ++t_depth;
  t_enemy = call.reg(0).u32;
  return false;
}

bool CtxPopGate(const hod::bus::HookCall&, void*) {
  if (t_depth <= 0) return false;  // (a pre missed, the hooks armed between the pair: keep the outer context)
  --t_depth;
  t_enemy = t_depth < kCtxStack ? t_saved[t_depth] : 0;
  return false;
}

// Part 2b: the boss handler call in the session's receive callback (82613BE0: r3 = sender member id, r4 = the
// payload, r6 = the handler's object, r10 = the handler). Only a boss handler gets a context (its post is a join reached by the skip
// paths too: it restores only after its own pre). The pre's handler counts the received command.
thread_local bool t_boss_cmd = false;

bool BossCmdPreGate(const hod::bus::HookCall& call, void*) {
  if (!hostctx::IsBossHandler(call.reg(3).u32) || call.reg(2).u32 == 0) return false;
  t_enemy = call.reg(2).u32;
  t_depth = 0;
  t_boss_cmd = true;
  return true;
}

bool BossCmdPostGate(const hod::bus::HookCall&, void*) {
  if (t_boss_cmd) {
    t_enemy = 0;
    t_boss_cmd = false;
  }
  return false;
}

// A boss order from the member `sender` reached its boss: counted (hostctx::Commands).
void CountBossCmd(uint32_t sender, uint32_t payload, uint32_t boss) {
  uint32_t vtable = 0;
  uint16_t id = 0;
  members::Member m;
  if (!Be32(boss, &vtable) || !hostctx::IsBoss(vtable) || !Be16(boss + kNetIdAt, &id) || id == kNoId ||
      !members::ById(static_cast<uint8_t>(sender & 0xFF), &m) || m.vaddr == 0)
    return;
  // (asyu's catch and DRA3's grab are sent from a shot's code, outside the boss's context: the sender never counts them)
  if (hostctx::UncountedCommand(vtable, [&](uint32_t off, uint8_t* out) { return desync::U8(payload + off, out); })) return;
  std::lock_guard lock(S().cmd_mu);
  S().cmds.Received(m.vaddr, id);
}

hod::bus::Result OnBossCmd(hod::bus::HookCall& call, void*) {
  CountBossCmd(call.reg(0).u32, call.reg(1).u32, call.reg(2).u32);
  return hod::bus::Result::kContinue;
}

hod::bus::Result OnCtxNever(hod::bus::HookCall&, void*) { return hod::bus::Result::kContinue; }

// (the gate: no enemy is owned by anyone but the host, e.g. before the first handoff: every call runs stock)
bool HostCheckGate(const hod::bus::HookCall&, void*) {
  return t_enemy != 0 && S().hostctx_on.load(std::memory_order_relaxed) &&
         S().answers_count.load(std::memory_order_relaxed) > 0;
}

// sub_82441F48(member) at its first instruction: "member is the host". With an enemy context, r3 = this PC's member
// and the enemy a c1 class R1 lists (owner not the host), the answer is "this PC owns it and may decide now".
hod::bus::Result OnHostCheck(hod::bus::HookCall& call, void*) {
  auto& s = S();
  const uint32_t obj = t_enemy;
  if (obj == 0 || (call.reg(0).u32 & 0xFFu) != s.self_id.load(std::memory_order_relaxed))
    return hod::bus::Result::kContinue;
  uint32_t vtable = 0;
  uint16_t id = 0;
  if (!Be32(obj, &vtable) || !hostctx::IsAnswered(vtable) || !Be16(obj + kNetIdAt, &id) || id == kNoId)
    return hod::bus::Result::kContinue;
  bool yes = false;
  {
    std::lock_guard lock(s.answers_mu);
    const auto it = s.answers.find(id);
    if (it == s.answers.end()) return hod::bus::Result::kContinue;
    yes = it->second;
  }
  call.reg(0).u64 = yes ? 1 : 0;
  s.overrides.fetch_add(1, std::memory_order_relaxed);
  if (yes) s.override_yes.fetch_add(1, std::memory_order_relaxed);
  return hod::bus::Result::kConsume;
}

// Before the think of an enemy that waits for an order nobody will send: this PC decides for it now (hostctx.h TakeOver).
bool DecidesHere(uint16_t id) {
  auto& s = S();
  std::lock_guard lock(s.answers_mu);
  const auto it = s.answers.find(id);
  return it != s.answers.end() ? it->second : s.self_host.load(std::memory_order_relaxed);
}

bool TakeOverGate(const hod::bus::HookCall&, void*) { return S().hostctx_on.load(std::memory_order_relaxed); }

hod::bus::Result OnTakeOver(hod::bus::HookCall& call, void*) {
  const uint32_t obj = call.reg(0).u32;
  uint32_t vtable = 0;
  uint16_t id = 0;
  if (!Be32(obj, &vtable) || !hostctx::Parks(vtable)) return hod::bus::Result::kContinue;
  // (also where another PC decides: the game is alone as soon as that one is gone, before this PC owns him)
  for (const auto& w : hostctx::NoOrderYet(vtable, ObjReader(obj))) PutU32(obj + w.offset, w.value);
  if (!Be16(obj + kNetIdAt, &id) || id == kNoId || !DecidesHere(id)) return hod::bus::Result::kContinue;
  const auto writes = hostctx::TakeOver(vtable, ObjReader(obj), !S().company.load(std::memory_order_relaxed));
  for (const auto& w : writes)
    if (!(w.byte ? PutU8(obj + w.offset, static_cast<uint8_t>(w.value)) : PutU32(obj + w.offset, w.value)))
      return hod::bus::Result::kContinue;
  if (!writes.empty() && S().taken_over.fetch_add(1, std::memory_order_relaxed) < kOwnerSendLogLimit)
    ONLINE_LOG("R1 hostctx: enemy {} waited for its old owner: it decides here again", id);
  return hod::bus::Result::kContinue;
}

// The send tap (nettap H7): count this PC's type-15 commands per enemy. Never drops.
bool OnCmdSend(uint32_t type, uint32_t data, uint32_t len, uint32_t) {
  uint16_t id = 0;
  if (type == hostctx::kCmdType) {
    uint32_t first = 0;
    if (len < 4 || !Be32(data, &first)) return false;
    id = hostctx::NetIdOf(first);
  } else if (hostctx::IsBossType(type)) {
    // (boss payloads carry no net id: a boss sends inside its own context, R1_4C_RE_PART2B.md Q1)
    uint32_t vtable = 0;
    const uint32_t boss = t_enemy != 0 ? t_enemy : bossorders::Sending();  // (none: its death told by another PC, bossorders.h)
    if (boss == 0 || !Be32(boss, &vtable) || !hostctx::IsBoss(vtable) || !Be16(boss + kNetIdAt, &id) || id == kNoId)
      return false;
    // (what a shot's code sends is counted by neither side)
    if (t_enemy == 0 && hostctx::UncountedCommand(vtable, [&](uint32_t off, uint8_t* out) { return desync::U8(data + off, out); }))
      return false;
  } else {
    return false;
  }
  {
    std::lock_guard lock(S().cmd_mu);
    S().cmds.Sent(id);
  }
  // (a command for an enemy this PC decides for though it is not the host: the kit's evidence; 10 lines a stage)
  bool mine = false;
  {
    std::lock_guard lock(S().answers_mu);
    const auto it = S().answers.find(id);
    mine = it != S().answers.end() && it->second;
  }
  if (mine && S().owner_sends.fetch_add(1, std::memory_order_relaxed) < kOwnerSendLogLimit) {
    const guard::Local life = LookupLife(id);
    ONLINE_LOG("R1 hostctx: enemy {} (life {}): command sent as its owner ({} bytes)", id, life.found ? life.gen : 0, len);
  }
  return false;
}

// Part 2c-2 (§3.2 step 5a; R1_4C_RE_PART2C.md C): drop a boss command of an owner-only kind from a member that is not the
// boss's owner, unless it is the previous owner and the commands it sent before the handoff are not all in yet.
// A dropped command still counts as received from its sender (as the sender counted it), so later holds and allowances
// match the sender's count. Known limit (note C, open 4): with three or more PCs, a third PC may get the new owner's
// first command before the OWN and drop it (logged).
bool FilterBossCmd(uint32_t sender, uint32_t type, uint32_t data) {
  auto& s = S();
  if (!s.filter_on.load(std::memory_order_relaxed)) return false;
  // The handler's object: the boss the order names (bossorders.h), else the registrant of this type.
  uint32_t obj = 0, handler = 0;
  if (const bossorders::Route& to = bossorders::Incoming(); to.tagged) {
    obj = to.obj, handler = to.handler;
  } else {
    uint32_t regs = 0, count = 0;
    if (!Be32(hostctx::kRegistrants, &regs) || regs == 0) return false;
    regs += 8;
    if (!Be32(regs + hostctx::kRegistrantCountAt, &count) || count > hostctx::kRegistrantMax) return false;
    for (uint32_t i = 0; i < count; ++i) {
      uint16_t t = 0;
      if (Be16(regs + 12 * i, &t) && t == type) {
        if (!Be32(regs + 12 * i + 4, &handler) || !Be32(regs + 12 * i + 8, &obj)) return false;
        break;
      }
    }
  }
  uint32_t vtable = 0;
  uint16_t id = 0;
  if (obj == 0 || !hostctx::IsBossHandler(handler) || !Be32(obj, &vtable) || !hostctx::IsBoss(vtable) ||
      !Be16(obj + kNetIdAt, &id) || id == kNoId)
    return false;
  if (!hostctx::OwnerOnlyCommand(vtable, [&](uint32_t off, uint8_t* out) { return desync::U8(data + off, out); }))
    return false;
  members::Member m;
  if (!members::ById(static_cast<uint8_t>(sender & 0xFF), &m) || m.vaddr == 0) return false;
  uint32_t owner = 0;
  State::Prev prev;
  {
    std::lock_guard lock(s.filter_mu);
    const auto it = s.filter_owner.find(id);
    owner = it != s.filter_owner.end() ? it->second : s.filter_host;
    if (const auto p = s.filter_prev.find(id); p != s.filter_prev.end()) prev = p->second;
  }
  if (owner == 0 || m.vaddr == owner) return false;
  // (an owner that is no longer a member: its leave is being handled on this PC; the host takes its enemies)
  members::Member om;
  if (!members::ByVaddr(owner, &om)) return false;
  {
    std::lock_guard lock(s.cmd_mu);
    // (still in flight from before the handoff)
    if (m.vaddr == prev.owner && s.cmds.ReceivedCount(m.vaddr, id) < prev.last_cmd) return false;
    s.cmds.Received(m.vaddr, id);
  }
  if (s.filter_drops.fetch_add(1, std::memory_order_relaxed) < kOwnerSendLogLimit)
    ONLINE_LOG("R1 filter: dropped a type-{} owner-only command for enemy {} from {} (its owner is {})", type, id,
               NameOf(m.vaddr), NameOf(owner));
  return true;
}

// The dispatch tap: stamp each member's newest player record (types 0/1: the desync checker's player rule), filter
// boss commands (part 2c-2, FilterBossCmd) and count received type-15 commands per sender and enemy (never dropped:
// type-15 per-action rules are not written yet, hostctx.h).
bool OnCmdDispatch(uint32_t sender, uint32_t type, uint32_t data, uint32_t len) {
  members::Member m;
  if (type == 0 || type == 1) {
    const uint32_t now = netframe::Now();
    if (now != 0 && members::ById(static_cast<uint8_t>(sender & 0xFF), &m) && m.vaddr != 0) {
      std::lock_guard lock(S().rec_mu);
      S().rec_frames[m.vaddr] = now;
    }
    return false;
  }
  if (hostctx::IsBossType(type)) return FilterBossCmd(sender, type, data);
  uint32_t first = 0;
  if (!S().hostctx_allowed || type != hostctx::kCmdType || len < 4 || !Be32(data, &first) ||
      !members::ById(static_cast<uint8_t>(sender & 0xFF), &m) || m.vaddr == 0)
    return false;
  std::lock_guard lock(S().cmd_mu);
  S().cmds.Received(m.vaddr, hostctx::NetIdOf(first));
  return false;
}

// Each stage frame (after the owners): the answers for the host_check hook.
void UpdateAnswers(uint32_t now) {
  auto& s = S();
  members::Member self;
  const bool known = members::Local(&self) && self.vaddr != 0;
  s.company.store(known && members::All().size() > 1, std::memory_order_relaxed);
  if (!known) return;
  s.self_id.store(self.id, std::memory_order_relaxed);
  s.self_host.store(self.host, std::memory_order_relaxed);
  s.self_vaddr.store(self.vaddr, std::memory_order_relaxed);
  std::vector<hostctx::Row> rows;
  uint32_t host = 0;
  {
    std::lock_guard lock(s.owners_mu);
    if (!s.owners_ready) return;
    for (const auto& o : s.owners.NotHost()) rows.push_back({o.net_id, o.owner});
    host = s.owners.Host();
  }
  {
    std::lock_guard fl(s.filter_mu);  // (part 2c-2: the receive filter's view)
    s.filter_owner.clear();
    for (const auto& r : rows) s.filter_owner[r.net_id] = r.owner;
    s.filter_host = host;
  }
  s.filter_on.store(true, std::memory_order_relaxed);
  std::unordered_map<uint16_t, bool> answers;
  {
    std::lock_guard cl(s.cmd_mu);
    // (an enemy the host takes back is not "not the host's", but it holds like any other: list it while it holds)
    std::vector<uint16_t> held = s.cmds.HeldIds();
    for (const auto& [id, w] : s.phase_wait) held.push_back(id);
    for (const uint16_t id : held)
      if (self.host && std::none_of(rows.begin(), rows.end(), [&](const hostctx::Row& r) { return r.net_id == id; }))
        rows.push_back({id, self.vaddr});
    answers = hostctx::Answers(rows, self.vaddr, [&](uint16_t id) {
      // Part 2c: waiting for our controller phase; once there (or timed out), the 5b hold starts from now.
      if (const auto w = s.phase_wait.find(id); w != s.phase_wait.end()) {
        uint32_t phase = 0;
        const bool reached = ControllerPhase(id, &phase) && phase >= w->second.phase;
        const bool late = now < w->second.since || now - w->second.since >= kPhaseWaitFrames;  // (as Holding)
        if (!reached && !late) return true;
        if (late && !reached) ++s.phase_wait_timeouts;
        ONLINE_LOG("R1 hostctx: Dracula form {} reached phase {} at frame {} ({})", id, w->second.phase, now,
                   reached ? "our controller is there" : "timed out waiting for our controller");
        s.cmds.Hold(id, w->second.old_owner, w->second.last_cmd, now);
        s.phase_wait.erase(w);
      }
      bool ended = false, timed_out = false;
      const bool holding = s.cmds.Holding(id, now, &ended, &timed_out);
      if (ended) {
        if (timed_out) ++s.hold_timeouts;
        ONLINE_LOG("R1 hostctx: enemy {} decides here from frame {} ({})", id, now,
                   timed_out ? "timed out waiting for the old owner's commands" : "the old owner's commands are in");
      }
      return holding;
    });
  }
  std::lock_guard lock(s.answers_mu);
  s.answers.swap(answers);
  s.answers_count.store(s.answers.size(), std::memory_order_relaxed);
}

void ClearAnswers() {
  {
    std::lock_guard lock(S().answers_mu);
    S().answers.clear();
    S().answers_count.store(0, std::memory_order_relaxed);
  }
  S().filter_on.store(false, std::memory_order_relaxed);  // (part 2c-2: no filtering without the answers)
  std::lock_guard fl(S().filter_mu);
  S().filter_owner.clear();
  S().filter_prev.clear();
  S().filter_host = 0;
}

std::set<int> TypesOf(uint64_t bits) {
  std::set<int> out;
  for (int t = 0; t < 64; ++t)
    if ((bits >> t) & 1) out.insert(t);
  return out;
}

// R1 step 2: once every member has r1 (v2 or later), types 3, 9 and 16 go on the reliable lane (R1 step 3's H6) and 3/9 carry
// the guard's trailer; off again when a member lacks it. R1 step 3 (H8): with it, the remote player record queue keeps
// up to kR1QueueDepth records instead of the game's 10 (the drain replays the whole queue each frame, so a deeper queue
// adds no delay; it only keeps the records that arrive while the drain is skipped, a load or a hitch).
void SetGuard(bool on) {
  auto& s = S();
  if (s.guard_on.exchange(on) == on) return;
  if (on) {
    s.saved_types = reltypes::Types();
    reltypes::SetAnnotate([](uint8_t type, const uint8_t* payload, size_t len) {
      return payload ? guard::Trailer(type, payload, len, &LookupLife) : std::vector<uint8_t>{};
    });
    reltypes::SetFilter([](uint32_t from, uint8_t type, std::vector<uint8_t>* payload,
                           const std::vector<uint8_t>& trailer) {
      ScanLives();  // (the drain runs before this frame's own scan: lives as of now, not of the last frame)
      for (const auto& d : guard::Filter(type, payload, trailer, &LookupLife)) {
        S().guard_drops.fetch_add(1, std::memory_order_relaxed);
        if (S().guard_logged.fetch_add(1, std::memory_order_relaxed) < 20)
          ONLINE_LOG("R1 guard: dropped a type-{} record from {} for enemy {}: class {:08X} gen {} there, class "
                     "{:08X} gen {} here",
                     type, NameOf(from), d.net_id, d.their_cls, d.their_gen, d.our_cls, d.our_gen);
      }
      if (type == 3) guard::Struck(*payload, &enemywords::Struck);   // (what the game takes now: a script enemy's me:was_hit)
    });
    reltypes::SetTypes({3, 9, 16});
    nettap::SetQueueDepth(nettap::kR1QueueDepth);  // (R1 step 3, H8)
  } else {
    reltypes::SetAnnotate(nullptr);
    reltypes::SetFilter(nullptr);
    reltypes::SetTypes(TypesOf(s.saved_types));
    nettap::SetQueueDepth(nettap::kStockQueueDepth);
  }
  ONLINE_LOG("R1 guard {}", on ? "on: types 3, 9, 16 on the reliable lane, 3/9 with class + gen"
                               : "off: the game's own sends");
}

std::string NameOf(uint32_t vaddr) {
  for (const auto& m : vnet::Members())
    if (m.vaddr == vaddr) return m.name.empty() ? std::format("{:08X}", vaddr) : m.name;
  return std::format("{:08X}", vaddr);
}

hod::bus::Result OnStageEnter(hod::bus::HookCall&, void*) {
  auto& s = S();
  if (s.fps > 0)
    ONLINE_LOG("R1 desync: stage ended after {} FPs built, {} received, {} alert(s)", s.fps, s.got, s.alerts);
  s.checker.Reset();
  s.hp_moves.Reset();
  s.sender.Reset();
  grabsync::StageEnter();
  enemywords::StageEnter();
  {
    std::lock_guard lock(s.rec_mu);
    s.rec_frames.clear();
  }
  {
    std::lock_guard lock(s.lives_mu);
    s.lives.Reset();
  }
  if (s.guard_drops.load() > 0) ONLINE_LOG("R1 guard: {} record(s) dropped so far", s.guard_drops.load());
  s.guard_logged.store(0);
  {
    std::lock_guard lock(s.owners_mu);
    if (s.owners_ready) {
      members::Member self;
      const size_t mine = members::Local(&self) ? s.owners.Owned(self.vaddr) : 0;
      ONLINE_LOG("R1 owners: stage ended with {} handoff(s) sent from here; {} enemies owned here at the end",
                 s.owners.Handoffs(), mine);
    }
    s.owners_ready = false;  // (Reset at the first R1 frame of the next stage, with the host known)
    s.owner_logged = 0;
    s.left_early.clear();
    s.left_tell.clear();
  }
  s.room.Reset();
  s.bad_logged = 0;
  s.own_early.clear();
  // R1 step 4b part 2
  s.ease_on.store(false);
  if (s.est_sent || s.est_recv || s.eased.load()) {
    std::lock_guard lock(s.ease_mu);
    ONLINE_LOG("R1 est: stage ended with {} EST record(s) sent, {} received ({} bad message(s)); {} ease move(s), "
               "largest error {:.1f} px",
               s.est_sent, s.est_recv, s.est_bad, s.eased.load(), s.max_err);
    LogHeld("stage ended");
  }
  ClearEase();
  {
    std::lock_guard lock(s.ease_mu);
    s.max_err = 0.f;
    s.held = 0;
    s.knocks.clear();
  }
  s.est_sched.Reset();
  s.est_got.clear();
  LogPaths("stage ended");
  s.on_path.clear();
  s.path_compared = 0, s.path_catchups = 0, s.path_turns = 0, s.path_most = 0.f;
  s.est_sent = s.est_recv = s.est_bad = 0;
  s.eased.store(0);
  s.ease_logged.store(0);
  // R1 step 4c part 1
  s.hostctx_on.store(false);
  ClearAnswers();
  if (s.overrides.load() || s.holds)
    ONLINE_LOG("R1 hostctx: stage ended with {} host check(s) answered per enemy ({} yes); {} hold(s), {} timed out; "
               "{} command(s) sent as an owner",
               s.overrides.load(), s.override_yes.load(), s.holds, s.hold_timeouts, s.owner_sends.load());
  if (s.phase_waits)
    ONLINE_LOG("R1 hostctx: stage ended with {} Dracula phase wait(s), {} timed out", s.phase_waits,
               s.phase_wait_timeouts);
  if (const uint64_t drops = s.filter_drops.exchange(0))
    ONLINE_LOG("R1 filter: stage ended with {} owner-only boss command(s) dropped", drops);
  {
    std::lock_guard cl(s.cmd_mu);
    s.cmds.Reset();
    s.phase_wait.clear();
    s.phase_waits = s.phase_wait_timeouts = 0;
  }
  {
    std::lock_guard dl(s.dracula_mu);
    s.dracula.clear();
  }
  s.overrides.store(0);
  s.override_yes.store(0);
  s.owner_sends.store(0);
  s.taken_over.store(0);
  s.holds = s.hold_timeouts = 0;
  s.next_frame = kEveryFrames;
  s.fps = 0;
  s.got = 0;
  s.alerts = 0;
  return hod::bus::Result::kContinue;
}

void BadMessage(const side::Message& m, const char* why) {
  if (S().bad_logged++ < kBadLogLimit)
    ONLINE_LOG("R1: a message from {} ({} bytes) dropped: {}", NameOf(m.from), m.data.size(), why);
}

// Runs after the net frame's own update hook (order 10 vs 0): the clock has started at the countdown end first.
hod::bus::Result OnStageUpdate(hod::bus::HookCall& call, void*) {
  auto& s = S();
  netframe::Clock& clock = netframe::Get();
  const bool started = clock.Started();
  const bool r1 = RoomHas("r1", kR1Version);
  if (r1 != s.r1_on) {
    s.r1_on = r1;
    ONLINE_LOG("R1 desync check {} r1 v{})", r1 ? "on (every member has" : "off (a member lacks", kR1Version);
  }
  SetGuard(r1);
  ScanLives();
  bool fresh = false;
  if (started) {
    std::vector<uint32_t> room;
    for (const auto& m : members::All()) room.push_back(m.vaddr);
    s.room.See(netframe::Now(), room);
  }
  side::Drain([&](const side::Message& m) {
    const uint8_t kind = owners::KindOf(m.data.data(), m.data.size());
    if (kind == grabsync::kKindGrab || kind == grabsync::kKindThing)  // (kept until this stage plays here too: they name their stage)
      return grabsync::OnMessage(m.from, m.data.data(), m.data.size());
    if (kind == enemywords::kKindWords || kind == enemyblows::kKindBlows)  // (what is on the way is acknowledged in any stage state; they name their stage)
      return enemywords::OnMessage(m.from, m.data.data(), m.data.size());
    if (!s.room.Takes(kind, m.from, started, r1)) return;  // (between stages, of another room's stage, or R1 is off)
    if (kind == owners::kKindOwn) {
      owners::Own own;
      if (!owners::Decode(m.data.data(), m.data.size(), &own, nullptr)) return BadMessage(m, "malformed");
      if (!s.room.Knows(own.owner)) own.owner = owners::kGone;  // (it left before this PC's stage ran: the host has it, as everywhere)
      own.from = m.from;
      return ApplyOwn(own);
    }
    if (kind == est::kKindEst) return TakeEst(m.from, m.data.data(), m.data.size());
    Fingerprint fp;
    if (m.data.empty() || !Decode(m.data.data(), m.data.size(), &fp, nullptr)) return BadMessage(m, "malformed");
    uint32_t mapped = 0;
    if (clock.MapFrame(m.from, fp.frame, &mapped)) fp.frame = mapped;
    // (the peer's chapter number as ours; not installed here, or another version: one no PC has, so the stage differs; no table from it
    // yet: not known, the checker waits for the table before it judges the stage)
    uint32_t ours = 0;
    const chsync::PeerChapter pc = chsync::PeerToLocal(m.from, fp.chapter, &ours);
    fp.chapter = pc == chsync::PeerChapter::kMapped ? ours : 0xFFFFFFFFu;
    fp.chapter_known = pc != chsync::PeerChapter::kNoTable;
    s.checker.Remote(m.from, fp);
    ++s.got;
    fresh = true;
  });
  if (const uint64_t full = side::DroppedFull(); full != s.full) {
    if (s.bad_logged++ < kBadLogLimit)
      ONLINE_LOG("R1: {} message(s) dropped: more or longer ones than are kept for the stage", full - s.full);
    s.full = full;
  }
  if (!started || !r1) {
    if (s.ease_on.exchange(false)) ClearEase();
    if (s.hostctx_on.exchange(false)) ClearAnswers();
    if (started) grabsync::Update(false);
    UpdateWords(false);
    if (!started) return hod::bus::Result::kContinue;
  }
  const uint32_t now = netframe::Now();
  if (r1) {
    UpdateOwners(now);  // (R1 step 4b part 1: ownership)
    grabsync::Update(true);  // (grabbed enemies: after this frame's OWNs, before the places and the answers)
    UpdateEst(now);     // (R1 step 4b part 2: EST from the owner, the ease table for the others)
    UpdateWords(true);  // (script enemies: what their owners say)
    s.ease_on.store(s.ease_allowed);
    if (s.hostctx_allowed) {
      UpdateAnswers(now);  // (R1 step 4c part 1: host checks per enemy)
      s.hostctx_on.store(true);
    }
  }
  SeePlayers();
  if (now >= s.next_frame) {
    s.next_frame = (now / kEveryFrames + 1) * kEveryFrames;
    Fingerprint fp;
    if (ReadFingerprint(&fp)) {
      fp.frame = now;
      s.hp_moves.Stamp(&fp.players);
      s.checker.Local(fp);
      fresh = true;
      if (r1) {
        for (const auto& msg : s.sender.Messages(fp, &s.seq))
          side::Send(side::Lane::kReliable, side::kAll, msg.data(), msg.size());
      }
      if (s.fps++ % kSummaryEvery == 0) {
        size_t alive = 0;
        for (const auto& e : fp.enemies) alive += e.alive ? 1 : 0;
        ONLINE_LOG("R1 desync FP frame {}: {} enemies ({} alive), {} players, seed {:08X} chapter {} difficulty {}; "
                   "compared with {} peer(s), {} FPs received, {} alert(s)",
                   now, fp.enemies.size(), alive, fp.players.size(), fp.seed, fp.chapter, fp.difficulty,
                   s.checker.Peers(), s.got, s.alerts);
      }
    }
  }
  if (fresh && r1) {
    {
      std::lock_guard lock(s.rec_mu);
      for (const auto& [vaddr, frame] : s.rec_frames) s.checker.PlayerRecord(vaddr, frame);
    }
    // (our stage task's state, [task+72]+32 as netframe_game.cpp reads it: player records are sent and replayed only
    // in state 11; R1_K4C_BOSS_FAIL_REVIEW_2.md section 2)
    uint32_t block = 0, state = 0;
    const uint32_t task = call.reg(0).u32;
    s.checker.PlayersInPlay(task != 0 && Be32(task + kTaskBlockAt, &block) && Be32(block + kBlockStateAt, &state) &&
                            state == kStatePlayRecords);
    for (const Alert& a : s.checker.Check(now)) {
      ++s.alerts;
      const std::string text = "Desync with " + NameOf(a.peer) + ": " + a.text;
      ONLINE_LOG("R1 desync frame {}: {} [{}]", now, text, a.key);
      vnet::PostNotice(text);
    }
  }
  return hod::bus::Result::kContinue;
}

}  // namespace

void Arm(bool title_update) {
  if (S().armed.load()) return;
  if (!title_update) {
    ONLINE_LOG("R1 desync check not available: the stage hooks are compiled into title update 2 builds only");
    return;
  }
  using hod::bus::Subscribe;
  if (!S().owner) S().owner = hod::bus::RegisterOwner("F7 online (R1 desync check)");
  auto* o = S().owner;
  const bool ok = Subscribe(hod::HookId::StageEnter, o, 10, &OnStageEnter) &&
                  Subscribe(hod::HookId::StageUpdate, o, 10, &OnStageUpdate);
  if (!ok) {
    hod::bus::Unsubscribe(o);
    REXLOG_WARN("[online] the R1 desync check hooks could not be subscribed: no desync check this start");
    return;
  }
  nettap::SetLeaveHook(&OnMemberLeave);  // (R1 step 4b: the host takes a leaving member's enemies)
  // R1 step 4b part 2: the easing hook, its own owner (it runs on the enemies' think threads, not the stage update's).
  const char* ease_env = std::getenv("HOD_R1_EASE");
  S().ease_allowed = !(ease_env && ease_env[0] == '0');
  if (!S().ease_owner) S().ease_owner = hod::bus::RegisterOwner("F7 online (R1 easing)");
  if (!Subscribe(hod::HookId::EnemyEase, S().ease_owner, 0, &OnEase, nullptr, &EaseGate)) {
    hod::bus::Unsubscribe(S().ease_owner);
    S().ease_allowed = false;
    REXLOG_WARN("[online] the R1 easing hook could not be subscribed: no easing this start (ESTs are still sent)");
  }
  S().knock_px.store(vnet::Faults().KnockPx());
  if (!S().ease_allowed) ONLINE_LOG("R1 easing off (HOD_R1_EASE=0 or no hook): ESTs are sent and logged only");
  // R1 step 4c part 1: the enemy context, the per-enemy host answer and the command counts (their own owner: they run
  // on the enemies' and the net thread). The context is set and cleared in the context hooks' gates (never busy-skipped).
  const char* hc_env = std::getenv("HOD_R1_HOSTCHECK");
  S().hostctx_allowed = !(hc_env && hc_env[0] == '0');
  if (S().hostctx_allowed) {
    if (!S().ctx_owner) S().ctx_owner = hod::bus::RegisterOwner("F7 online (R1 host checks)");
    auto* c = S().ctx_owner;
    if (!S().hc_owner) S().hc_owner = hod::bus::RegisterOwner("F7 online (R1 host check answer)");
    const bool ctx_ok = Subscribe(hod::HookId::EnemyCtxPre10Pre, c, 0, &OnCtxNever, nullptr, &CtxSetGate) &&
                        Subscribe(hod::HookId::EnemyCtxPre10Post, c, 0, &OnCtxNever, nullptr, &CtxClearGate) &&
                        Subscribe(hod::HookId::EnemyCtxUpdatePre, c, 0, &OnCtxNever, nullptr, &CtxSetGate) &&
                        Subscribe(hod::HookId::EnemyCtxUpdatePost, c, 0, &OnCtxNever, nullptr, &CtxClearGate) &&
                        Subscribe(hod::HookId::EnemyCtxThinkPre, c, 0, &OnCtxNever, nullptr, &CtxSetGate) &&
                        Subscribe(hod::HookId::EnemyCtxThinkPost, c, 0, &OnCtxNever, nullptr, &CtxClearGate) &&
                        Subscribe(hod::HookId::EnemyCtxCmdPre, c, 0, &OnCtxNever, nullptr, &CtxSetGate) &&
                        Subscribe(hod::HookId::EnemyCtxCmdPost, c, 0, &OnCtxNever, nullptr, &CtxClearGate) &&
                        Subscribe(hod::HookId::EnemyCtxHitPre, c, 0, &OnCtxNever, nullptr, &CtxPushGate) &&
                        Subscribe(hod::HookId::EnemyCtxHitPost, c, 0, &OnCtxNever, nullptr, &CtxPopGate) &&
                        Subscribe(hod::HookId::BossCmdPre, c, 0, &OnBossCmd, nullptr, &BossCmdPreGate) &&
                        Subscribe(hod::HookId::BossCmdPost, c, 0, &OnCtxNever, nullptr, &BossCmdPostGate) &&
                        Subscribe(hod::HookId::HostCheck, S().hc_owner, 0, &OnHostCheck, nullptr, &HostCheckGate);
    if (!ctx_ok) {
      hod::bus::Unsubscribe(c);
      hod::bus::Unsubscribe(S().hc_owner);
      S().hostctx_allowed = false;
      REXLOG_WARN("[online] the R1 host check hooks could not be subscribed: the host decides for every enemy");
    } else {
      if (!S().take_owner) S().take_owner = hod::bus::RegisterOwner("F7 online (R1 new owner)");
      if (!Subscribe(hod::HookId::EnemyCtxThinkPre, S().take_owner, 1, &OnTakeOver, nullptr, &TakeOverGate))
        REXLOG_WARN("[online] the hook for enemies with a new owner could not be subscribed: Dullahan, the Final Guard and Death may stand still");
      nettap::SetSendTap(&OnCmdSend);
    }
  }
  // (the dispatch tap always: the desync checker's player rule needs the player record stamps; its type-15 counts
  // only with the host checks on, hostctx_allowed final here)
  nettap::SetDispatchTap(&OnCmdDispatch);
  bossorders::SetOn(true);
  if (!S().hostctx_allowed)
    ONLINE_LOG("R1 host checks per enemy off (HOD_R1_HOSTCHECK=0 or no hook): the host decides for type-15 enemies");
  S().armed.store(true);
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  nettap::SetLeaveHook(nullptr);
  S().ease_on.store(false);
  if (S().ease_owner) hod::bus::Unsubscribe(S().ease_owner);
  S().hostctx_on.store(false);
  nettap::SetSendTap(nullptr);
  bossorders::SetOn(false);
  nettap::SetDispatchTap(nullptr);
  if (S().take_owner) hod::bus::Unsubscribe(S().take_owner);
  if (S().ctx_owner) hod::bus::Unsubscribe(S().ctx_owner);
  if (S().hc_owner) hod::bus::Unsubscribe(S().hc_owner);
  ClearAnswers();
  if (S().overrides.load() || S().holds)
    ONLINE_LOG("R1 hostctx: at exit, {} host check(s) answered per enemy ({} yes); {} hold(s), {} timed out; {} "
               "command(s) sent as an owner",
               S().overrides.load(), S().override_yes.load(), S().holds, S().hold_timeouts, S().owner_sends.load());
  hod::bus::Unsubscribe(S().owner);
  SetGuard(false);
  ONLINE_LOG("R1 guard: {} record(s) dropped in all", S().guard_drops.load());
  // (the last stage's summaries: no later stage enter logs them)
  auto& s = S();
  {
    std::lock_guard lock(s.owners_mu);
    if (s.owners_ready)
      ONLINE_LOG("R1 owners: stage ended with {} handoff(s) sent from here (at exit)", s.owners.Handoffs());
  }
  std::lock_guard lock(s.ease_mu);
  if (s.est_sent || s.est_recv || s.eased.load())
    ONLINE_LOG("R1 est: at exit, {} EST record(s) sent, {} received ({} bad message(s)); {} ease move(s), largest "
               "error {:.1f} px",
               s.est_sent, s.est_recv, s.est_bad, s.eased.load(), s.max_err);
  LogHeld("at exit");
  LogPaths("at exit");
}

uint16_t CapabilityVersion() { return kR1Version; }

uint32_t OwnerNow(uint16_t net_id) {
  auto& s = S();
  if (OwnsEnemy(net_id) < 0) return 0;
  std::lock_guard fl(s.filter_mu);
  const auto it = s.filter_owner.find(net_id);
  return it != s.filter_owner.end() ? it->second : s.filter_host;
}

int OwnsEnemy(uint16_t net_id) {
  auto& s = S();
  const uint32_t self = s.self_vaddr.load(std::memory_order_relaxed);
  if (!s.armed.load(std::memory_order_relaxed) || self == 0 || net_id == kNoId) return -1;
  std::lock_guard fl(s.filter_mu);  // (the receive filter's view: each enemy's owner when not the host, and the host)
  if (!s.filter_on.load(std::memory_order_relaxed)) return -1;
  const auto it = s.filter_owner.find(net_id);
  const uint32_t owner = it != s.filter_owner.end() ? it->second : s.filter_host;
  return owner == 0 ? -1 : owner == self ? 1 : 0;
}

bool Ready() {
  auto& s = S();
  if (!s.armed.load(std::memory_order_relaxed) || !s.r1_on || !netframe::Get().Started()) return false;
  std::lock_guard lock(s.owners_mu);
  return s.owners_ready;
}

// The word stays after a stage; the flag beside it says it is this one's: the stage's teardown (8247C4E0) clears it, and
// the next loader (82479998) goes on only when the host's new number has set it again (8247CA48, type 4).
uint32_t StageSeed() {
  uint32_t lobby = 0, seed = 0;
  uint8_t here = 0;
  return Be32(kGameState + kLobbyAt, &lobby) && lobby != 0 && U8(lobby + kSeedHereAt, &here) && here != 0 &&
                 Be32(lobby + kSeedAt, &seed)
             ? seed
             : 0;
}

bool OwnerInfo(uint16_t net_id, uint8_t gen, uint32_t* owner, uint16_t* epoch) {
  std::lock_guard lock(S().owners_mu);
  return S().owners_ready && S().owners.Info(net_id, gen, owner, epoch);
}

bool GiveEnemy(uint16_t net_id, uint8_t gen, uint32_t member) {
  members::Member self;
  if (!members::Local(&self) || self.vaddr == 0) return false;
  std::lock_guard lock(S().owners_mu);
  owners::Own o;
  if (!S().owners_ready || !S().owners.Give(self.vaddr, net_id, gen, member, &o)) return false;
  SendOwn(o, netframe::Now());
  return true;
}

namespace {
bool HandleTable(uint32_t* table) {
  uint32_t owner = 0;
  return Be32(kHandleTable, &owner) && owner != 0 && Be32(owner + 172, table) && *table != 0;
}
bool RefOf(uint32_t table, uint32_t handle, EnemyRef* out) {
  EnemyRef r;
  uint8_t dead = 0;
  r.handle = handle;
  r.obj = Resolve(table, handle);
  if (r.obj == 0 || !Be16(r.obj + kNetIdAt, &r.net_id) || r.net_id == kNoId || !U8(r.obj + kDeadAt, &dead))
    return false;
  const guard::Local life = LookupLife(r.net_id);
  if (!life.found) return false;
  r.gen = life.gen;
  r.alive = dead == 0;
  *out = r;
  return true;
}
}  // namespace

bool EnemyByNetId(uint16_t net_id, EnemyRef* out) {
  uint32_t table = 0, found = 0;
  if (net_id == kNoId || !HandleTable(&table)) return false;
  ForEachEnemy(table, [&](uint32_t, uint32_t handle, const uint8_t* o) {
    if (found == 0 && Host16(o + kNetIdAt) == net_id) found = handle;
  });
  return found != 0 && RefOf(table, found, out);
}

// (handle: an enemy's, the caller knows)
bool EnemyByHandle(uint32_t handle, EnemyRef* out) {
  uint32_t table = 0;
  return HandleTable(&table) && RefOf(table, handle, out);
}

uint32_t PlayerHandleOf(uint32_t member) {
  members::Member m;
  uint32_t table = 0, chars = 0, handles = 0, handle = 0, flags = 0;
  if (!members::ByVaddr(member, &m) || m.slot < 0 || m.slot >= static_cast<int>(kSlots) || !HandleTable(&table) ||
      !Be32(kCharManager, &chars) || chars == 0 || !Be32(chars + 20, &handles) || handles == 0 ||
      !Be32(handles + 4 * static_cast<uint32_t>(m.slot), &handle))
    return 0;
  const uint32_t entity = Resolve(table, handle);
  return entity != 0 && Be32(entity + kTypeFlagsAt, &flags) && (flags & kPlayerFlag) ? handle : 0;
}

}  // namespace online::game::desync

// bossorders.h, the game's side.
namespace online::game::bossorders {

std::vector<Boss> Live(uint32_t type) {
  std::vector<Boss> out;
  uint32_t owner = 0, table = 0;
  if (!desync::Be32(desync::kHandleTable, &owner) || owner == 0 || !desync::Be32(owner + 172, &table) || table == 0) return out;
  desync::ForEachEnemy(table, [&](uint32_t obj, uint32_t, const uint8_t* o) {
    const uint32_t vtable = desync::Host32(o);
    uint32_t standin_type = 0;
    if (vtable == hostctx::kStandin && !desync::Be32(obj + hostctx::kStandinTypeAt, &standin_type)) return;
    if (ListensTo(vtable, standin_type) != type) return;
    uint16_t id = desync::Host16(o + desync::kNetIdAt);
    if (vtable == hostctx::kDraculaController) {  // (no net id of its own: his forms' first one)
      uint32_t base = 0;
      id = desync::Be32(obj + hostctx::kControllerBaseAt, &base) && base < Boss::kNone ? static_cast<uint16_t>(base) : Boss::kNone;
    }
    out.push_back({obj, vtable, id});
  });
  return out;
}

uint32_t Acting() { return desync::t_enemy; }

void HandOver(uint32_t sender, uint32_t payload, uint32_t obj, uint32_t handler, void (*call)(void*), void* arg) {
  const bool context = desync::S().hostctx_allowed && hostctx::IsBossHandler(handler);  // (as BossCmdPreGate)
  if (context) {
    desync::CountBossCmd(sender, payload, obj);
    desync::t_enemy = obj;
    desync::t_depth = 0;
  }
  call(arg);
  if (context) desync::t_enemy = 0;
}

}  // namespace online::game::bossorders
