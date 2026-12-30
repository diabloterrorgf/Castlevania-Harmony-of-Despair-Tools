// OpenHoD online: R1 step 1, the desync fingerprint (HoD Tools docs/research/R1_NETSYNC_DESIGN.md §2 kind 1 FP, §5).
//
// Every PC builds a fingerprint (FP) of the stage every kEveryFrames net frames (netframe.h), sends it to the other
// members on the side channel (side.h) and compares theirs with its own. It alerts only on outcomes that must agree
// (§5): the stage (seed, chapter, difficulty), the enemy roster at the stage start, an enemy dead on one PC and alive
// on another, enemy HP while neither PC has pending damage, and a player's HP on its own PC against our copy of it
// (only while that player's records keep arriving: PlayerRecord).
// Positions, facing, state, animation and projectiles are never compared. The game is never changed by the check.
//
// Wire (an R1 message: the side channel's kind 0 payload; little-endian): header u8 version (kVersion), u8 kind
// (kKindFp), u16 seq, u32 frame (the sender's net frame); then u32 stage_seed, u32 chapter, u8 difficulty,
// u64 roster_hash, u16 n_total (the stage's enemies), u8 form, u16 lo, u16 hi, u16 n_enemies, per enemy {u16 net_id,
// u32 class, u8 gen, u8 flags (1 alive, 2 active, 4 pending damage, 8 gone), f32 hp}; then u8 n_players, per player
// {u8 slot, u8 flags (1 alive, 2 local, 4 its HP moved by more than kHpTolerance in the last two seconds: HpMoves), f32 hp}.
// Any number of enemies (version 2): a stage of up to kPartEnemies goes out whole in one message (form kWhole). A
// bigger one goes out in parts, so a second's FP stays a few kB: one kWindow message a FP lists every enemy with a
// net id in lo..hi (one of them not listed is gone); the windows follow each other over all net ids, round and round.
// Before it, kChanges messages list the enemies outside that window that differ from what was last sent (flag 8: no
// longer listed). The lane is reliable and in order, so the receiver's merged list is the sender's whole list once
// the windows have gone round (Checker: `complete`), and stays it. roster_hash is over the whole list in every form.
// Changes from §2's table: class is the vtable address (u32: the same build on every PC, admission checks it, so
// equal classes have equal vtables), the pending-damage flag is added (the HP check needs both sides' pending
// state), owner and boss_phase are left out until step 4 (no owners yet; no per-boss phase table), and gen is 0
// until step 2 counts respawns. FPs go on the reliable lane, not the unreliable one: an FP is a few kB with many
// enemies, a lost fragment would lose all of it, and one a second costs little; a late FP is skipped (kStaleFrames).
// A stage that differs (seed, chapter, difficulty) is reported once and then nothing else is compared with that peer
// (every enemy would differ). A peer FP whose chapter number this PC cannot map yet (no chapter table from that peer:
// chsync_game.h, chapter_known false) leaves the stage unjudged and nothing compared until the table comes; past
// kChapterWait that wait is reported (key "stage-chapter").
//
// Checker is pure (frames passed in; unit-tested by src/online/tests/test_desync.cpp). desync_game.cpp reads the
// game, runs the Checker on the game thread, sends and logs.
#pragma once

#include <array>
#include <cstdint>
#include <functional>
#include <map>
#include <string>
#include <vector>

namespace online::game::desync {

constexpr uint8_t kVersion = 2;  // 2: an FP in parts (any number of enemies)
constexpr uint8_t kKindFp = 1;
constexpr uint32_t kEveryFrames = 60;      // one FP a second
constexpr uint32_t kAliveHold = 180;       // dead here, alive there for longer than this: alert (3 s)
constexpr uint32_t kMissingHold = 600;     // listed on one PC only (a spawn or removal not there yet): 10 s
constexpr uint32_t kHpQuiet = 120;         // HP compared once both sides had this long without pending damage (2 s)
constexpr uint32_t kPlayerHold = 120;      // a player's own HP against our copy, differing this long (2 s)
constexpr uint32_t kRecordAge = 30;        // ... compared only while that peer's player records (types 0/1) are this fresh
constexpr uint32_t kRepeatFrames = 3600;   // at most one alert per key a minute
constexpr uint32_t kStaleFrames = 180;     // a peer FP older than this (against our newest) is not compared
constexpr uint32_t kChapterWait = 600;     // a peer's chapter not known (no chapter table yet) this long: say so (10 s)
constexpr float kHpTolerance = 1.f;
constexpr size_t kPartEnemies = 512;       // enemies in one message (about 6 kB); more go in more messages
constexpr size_t kEnemyAlerts = 8;         // enemy alerts one Check gives a peer; the rest as one line with their number
constexpr size_t kMaxPlayers = 6;

struct Enemy {
  uint16_t net_id = 0;
  uint32_t cls = 0;  // vtable address
  uint8_t gen = 0;
  bool alive = false;
  bool active = false;
  bool pending = false;  // damage queued but not taken off HP yet (+0x240 != 0)
  float hp = 0.f;
};

struct Player {
  uint8_t slot = 0;
  bool alive = false;
  bool local = false;  // the sender's own player (its HP is the truth for it)
  float hp = 0.f;
  bool moved = false;  // its HP moved by more than kHpTolerance since the FP before the last one (HpMoves)
  float swing = 0.f;   // ... and by how much (not on the wire: only this PC's own view has it)
};

enum class Form : uint8_t { kWhole = 0, kWindow = 1, kChanges = 2 };

struct Fingerprint {
  uint32_t frame = 0;
  uint32_t seed = 0;
  uint32_t chapter = 0;
  bool chapter_known = true;  // not on the wire: false when the receiver has no chapter table from the sender yet
  uint8_t difficulty = 0;
  std::vector<Enemy> enemies;  // sorted by net id, unique
  std::vector<Player> players;
  uint64_t RosterHash() const;  // FNV-1a over (net id, class) of every enemy
  // A received part (Decode; a local or whole FP leaves these as they are):
  Form form = Form::kWhole;
  uint16_t lo = 0, hi = 0xFFFF;   // kWindow: the net ids it covers
  uint16_t total = 0;             // the sender's enemies in all
  uint64_t whole_hash = 0;        // the sender's RosterHash over all of them
  std::vector<uint16_t> gone;     // kChanges: net ids no longer listed, sorted
};

// One message holding all of `fp` (at most 65,535 enemies: the net id's width), whatever its size.
std::vector<uint8_t> Encode(const Fingerprint& fp, uint16_t seq);
// What a PC sends: the messages for this second's FP, whole or in parts (the wire note above).
class Sender {
 public:
  void Reset();  // a new stage
  std::vector<std::vector<uint8_t>> Messages(const Fingerprint& fp, uint16_t* seq);

 private:
  std::vector<Enemy> sent_;  // what the others have from us, sorted by net id (parts only)
  uint32_t next_lo_ = 0;     // where the next window starts
  bool round_done_ = false;  // the windows have gone round once: the others know every enemy
};
// False when it is not a well-formed FP of this version (another kind or version: ignore it).
bool Decode(const uint8_t* data, size_t size, Fingerprint* out, uint16_t* seq);

struct Alert {
  std::string key;   // what it is about ("hp 23"): one alert per key per kRepeatFrames
  uint32_t peer = 0;
  std::string text;
};

// How far each player's HP moved between the FPs, seen every stage frame: an FP holds one moment a second only. A copy
// that follows its player is a few frames behind, so with hits and heals all the time any number of FPs in a row can
// catch the two apart, even with the same two values each time. Pure; the game thread.
class HpMoves {
 public:
  void Reset() { slots_ = {}; }
  void See(const std::vector<Player>& players);  // every stage frame
  void Stamp(std::vector<Player>* players);      // an FP's players: `moved` and `swing` over the last two FP intervals
 private:
  struct Range {
    bool have = false;
    float lo = 0.f, hi = 0.f;
    void Add(float v);
  };
  struct Slot {
    Range now, last;
  };
  std::array<Slot, kMaxPlayers> slots_{};
};

// Compares our FPs with each peer's. Frames are our net frames (a peer's FP frame mapped to ours by the caller).
class Checker {
 public:
  void Reset();  // a new stage: forget everything
  void Local(const Fingerprint& fp);
  void Remote(uint32_t peer, const Fingerprint& fp);  // fp.frame already in our net frames
  void Forget(uint32_t peer);
  // Our frame of the newest player record (message type 0/1) from `peer`. Our copy of a peer's player follows only
  // those records: when they stop (a game over, a hitch) the copy freezes, so its HP is not compared then.
  void PlayerRecord(uint32_t peer, uint32_t frame);
  // (A difference counts from the last moment it could be the copy's delay: the HP on its own PC moved, and our copy
  // moved by at least the difference. A copy that stands still, or one that moves while its player's HP doesn't, is
  // reported as ever; one that follows wrongly is reported once the hits and heals pause.)
  // Our stage is in its play state (stage task state 11), the only one in which the game sends player records and
  // our copies follow them; outside it (a game over, the stage end) no player HP is compared. Default on.
  void PlayersInPlay(bool on) { players_in_play_ = on; }
  // New alerts at our frame `now` (each key at most once per kRepeatFrames per peer).
  std::vector<Alert> Check(uint32_t now);
  // Peers we have an FP from (diagnostics).
  size_t Peers() const { return peers_.size(); }

 private:
  struct Quiet {
    float hp = 0.f;
    uint32_t since = 0;  // first frame of the current run with no pending damage and this HP
    bool quiet = false;
  };
  struct Side {
    Fingerprint fp;  // the whole list (a peer's parts merged into it)
    bool have = false;
    bool complete = false;         // every net id heard of: a whole FP, or the windows have gone round once
    uint32_t covered = 0;          // ids the windows in a row so far have covered
    uint32_t next_lo = 0;          // where the next window must start (else one was lost: the round starts anew)
    uint64_t hash = 0;             // the roster's hash as its own PC computed it
    uint32_t total = 0;            // and its enemies in all
    std::vector<Quiet> quiet;      // by net id
    std::vector<uint8_t> seen;     // by net id: listed on this side at some time in this stage
  };
  struct Peer {
    Side side;
    bool stage_checked = false;
    bool stage_differs = false;
    bool roster_checked = false;
    std::map<std::string, uint32_t> differ_since;  // key -> our frame the difference was first seen
    std::map<uint16_t, uint32_t> alive_since;      // net id -> the same, for "alive <net id>"
    std::map<std::string, uint32_t> alerted;       // key -> our frame of its last alert
  };
  static void Track(Side* s, const Fingerprint& fp);
  static void Merge(Side* s, const Fingerprint& part);
  static void NoteQuiet(Side* s, const Enemy& e, uint32_t frame);
  bool Hold(Peer& p, const std::string& key, bool differs, uint32_t now, uint32_t hold);
  void Emit(Peer& p, uint32_t peer, const std::string& key, uint32_t now, std::string text, std::vector<Alert>* out);

  Side local_;
  std::map<uint32_t, Peer> peers_;
  std::map<uint32_t, uint32_t> records_;  // peer -> our frame of its newest player record
  bool players_in_play_ = true;
};

// desync_game.cpp: arm with the stage hooks once online is up (title update 2 builds only), disarm at shutdown. The
// check runs only while every member reports the "r1" capability at CapabilityVersion() (side.h H5).
void Arm(bool title_update);
void Disarm();
uint16_t CapabilityVersion();
// T-api-owner-not-host (the behaviour engine's hod.owns and its scripted-enemy record, enemysync.h g_owner_fn): who
// owns enemy `net_id` under R1 now: 1 this PC, 0 another PC, -1 not known (not armed, R1 or its host checks off this
// stage, before the stage's first answers, this PC's member not known yet). Any thread; a short lock.
int OwnsEnemy(uint16_t net_id);
// Who does (a member's address), as OwnsEnemy knows it; 0: not known
uint32_t OwnerNow(uint16_t net_id);

// ---- for the grabbed enemies (grabsync_game.cpp): the game thread, in a stage
// R1 is on, the net frame runs and the owner table is this stage's
bool Ready();
// The running stage's seed (the host's, new at every start; 0: not here yet)
uint32_t StageSeed();
// owners.h Info / Give (with the OWN to every member)
bool OwnerInfo(uint16_t net_id, uint8_t gen, uint32_t* owner, uint16_t* epoch);
bool GiveEnemy(uint16_t net_id, uint8_t gen, uint32_t member);
struct EnemyRef {
  uint32_t handle = 0, obj = 0;
  uint16_t net_id = 0xFFFF;
  uint8_t gen = 0;      // its life (guard.h Lives)
  bool alive = false;   // not dying
};
bool EnemyByNetId(uint16_t net_id, EnemyRef* out);    // false: no such enemy, or its life is not known yet
bool EnemyByHandle(uint32_t handle, EnemyRef* out);
// The entity handle of a member's player in the stage (0: none)
uint32_t PlayerHandleOf(uint32_t member);

}  // namespace online::game::desync
