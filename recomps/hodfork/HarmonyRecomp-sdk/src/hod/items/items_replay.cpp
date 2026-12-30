// OpenHoD: extension-id inventory around replays (items_replay.h).
#include "items_replay.h"

#include <atomic>
#include <mutex>
#include <utility>
#include <vector>

#include "../chars/current.h"
#include "../ports/port_common.h"
#include "items.h"
#include "items_inv.h"
#include "items_mastery.h"

namespace hod::items::replay {
namespace {

std::mutex g_mu;
std::vector<std::pair<uint32_t, uint8_t>> g_recorded;  // the store when the header was recorded
std::vector<mastery::Entry> g_recorded_mastery;        // (mod items' mastery lives outside the header too)
uint64_t g_recorded_fp = 0;
bool g_has_recorded = false;
std::vector<std::pair<uint32_t, uint8_t>> g_backup;     // the live store during a replay
std::vector<mastery::Entry> g_backup_mastery;
bool g_backed = false;
std::atomic<Hook> g_after_record{nullptr}, g_before_playback{nullptr}, g_after_end{nullptr}, g_put_back_again{nullptr};

// The end of this stage's replay (KeepEnd): what its put-back took from.
struct End {
  uint32_t object = 0;  // 0: none
  uint32_t id = 0;      // the character it played as: the put-back writes that one's rows
  uint64_t backup = 0;  // BackupHash
  bool stores = false;  // the two below are the player's
  std::vector<std::pair<uint32_t, uint8_t>> inv;
  std::vector<mastery::Entry> mastery;
};
End g_end;  // (under g_mu)

// The player's data in the replay object (written by sub_82478148, read by sub_82478540; the bytes stay after it).
constexpr uint32_t kBackupAt = 184, kBackupEnd = 10036;
uint64_t BackupHash(uint8_t* base, uint32_t object) {
  uint64_t h = 1469598103934665603ull;
  for (uint32_t a = kBackupAt; a < kBackupEnd; ++a) h = (h ^ port::L8(base, object + a)) * 1099511628211ull;
  return h;
}

}  // namespace

uint64_t Fingerprint(uint8_t* base, uint32_t model) {
  uint64_t h = 1469598103934665603ull;
  for (uint32_t id = 0; id < kStockIdEnd; ++id) h = (h ^ port::L8(base, model + inv::kInvOffset + id)) * 1099511628211ull;
  return h;
}

bool WillRecord(uint8_t* base) {
  const uint32_t obj = port::L32(base, kReplayPtr);
  return obj != 0 && port::L32(base, obj + 28) != 0;
}

bool WillRestore(uint8_t* base, uint32_t object) {
  return object != 0 && port::L32(base, object + 28) != 0 && port::L32(base, object + 16) != 0;
}

void AfterRecord(uint8_t* base, uint32_t model) {
  auto snap = inv::Snapshot(model);
  auto ms = mastery::Snapshot(model);
  const uint64_t fp = Fingerprint(base, model);
  std::lock_guard<std::mutex> lock(g_mu);
  g_recorded = std::move(snap);
  g_recorded_mastery = std::move(ms);
  g_recorded_fp = fp;
  g_has_recorded = true;
}

void BeforePlayback(uint32_t model) {
  auto snap = inv::Snapshot(model);
  auto ms = mastery::Snapshot(model);
  std::lock_guard<std::mutex> lock(g_mu);
  // a second start with no restore between keeps the first backup: that one is the live store
  if (!g_backed) {
    g_backup = std::move(snap);
    g_backup_mastery = std::move(ms);
  }
  g_backed = true;
}

void AfterPlayback(uint8_t* base, uint32_t model) {
  const uint64_t fp = Fingerprint(base, model);
  std::vector<std::pair<uint32_t, uint8_t>> use;
  std::vector<mastery::Entry> use_mastery;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if (g_has_recorded && fp == g_recorded_fp) {
      use = g_recorded;
      use_mastery = g_recorded_mastery;
    }
  }
  inv::Restore(model, use);
  mastery::Restore(model, use_mastery);
}

void AfterRestore(uint32_t model) {
  std::vector<std::pair<uint32_t, uint8_t>> back;
  std::vector<mastery::Entry> back_mastery;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if (!g_backed) return;
    back = std::move(g_backup);
    back_mastery = std::move(g_backup_mastery);
    g_backup.clear();
    g_backup_mastery.clear();
    g_backed = false;
    g_end.stores = true;
    g_end.inv = back;  // (KeepEnd makes it count)
    g_end.mastery = back_mastery;
  }
  inv::Restore(model, back);
  mastery::Restore(model, back_mastery);
}

void KeepEnd(uint8_t* base, uint32_t object, uint32_t id) {
  const uint64_t hash = BackupHash(base, object);
  std::lock_guard<std::mutex> lock(g_mu);
  g_end.object = object;
  g_end.id = id;
  g_end.backup = hash;
}

void ForgetEnd() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_end = End{};
}

bool PutBackAgain(uint8_t* base, uint32_t model, const std::function<void(uint32_t object)>& put_back) {
  End end;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if (!g_end.object) return false;
    end = g_end;
  }
  const uint32_t obj = end.object;
  if (port::L32(base, kReplayPtr) != obj || !port::L32(base, obj + 28) || port::L32(base, obj + 16) ||
      BackupHash(base, obj) != end.backup) {
    ForgetEnd();
    PORT_LOG("%s", "openhod: replay: its backup is another one by the stage's end: not put back a second time");
    return false;
  }
  // The function also sets which character, chapter and difficulty the game is at, and the object's playback state: those
  // are as they should be since the first time, so they stay. It writes the rows of the character the game is at: the
  // one the replay played as.
  constexpr uint32_t kGame = chars::kGameData, kWord = 0x8291CB84, kByte = 0x8291CBA8;
  const uint32_t id = chars::CurrentId(base), position = chars::CurrentPosition(base);
  const uint32_t chapter = chars::GetWideByte(base, kGame + 4035);  // (whole: current.h)
  const uint8_t color = port::L8(base, kGame + 4034), hard = port::L8(base, kGame + 4036), byte = port::L8(base, kByte),
                b12 = port::L8(base, obj + 12), b13 = port::L8(base, obj + 13);
  const uint32_t word = port::L32(base, kWord), last = port::L32(base, obj + 20);
  chars::SetCurrentId(base, kGame, end.id);
  port::S32(base, obj + 16, 2);  // (it plays: else the function does nothing)
  put_back(obj);
  port::S32(base, obj + 16, 0);
  port::S32(base, obj + 20, last);
  port::S8(base, obj + 12, b12);
  port::S8(base, obj + 13, b13);
  chars::SetCurrentId(base, kGame, id);
  chars::SetCurrentPosition(base, kGame, position);
  port::S8(base, kGame + 4034, color);
  if (chars::GetWideByte(base, kGame + 4035) != chapter)
    chars::KeepWideByte(base, kGame + 4035, chapter, chars::Narrow::kStage);  // ("none" too, as it was)
  port::S8(base, kGame + 4036, hard);
  port::S8(base, kByte, byte);
  port::S32(base, kWord, word);
  if (end.stores) {
    inv::Restore(model, end.inv);
    mastery::Restore(model, end.mastery);
  }
  return true;
}

bool BackedUp() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_backed;
}

void SetHooks(Hook after_record, Hook before_playback, Hook after_end, Hook put_back_again) {
  g_after_record.store(after_record);
  g_before_playback.store(before_playback);
  g_after_end.store(after_end);
  g_put_back_again.store(put_back_again);
}

void SetRecorded(std::vector<std::pair<uint32_t, uint8_t>> inv, std::vector<mastery::Entry> ms, uint64_t fp) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_recorded = std::move(inv);
  g_recorded_mastery = std::move(ms);
  g_recorded_fp = fp;
  g_has_recorded = true;
}

bool Recorded(std::vector<std::pair<uint32_t, uint8_t>>* inv, std::vector<mastery::Entry>* ms) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (!g_has_recorded) return false;
  if (inv) *inv = g_recorded;
  if (ms) *ms = g_recorded_mastery;
  return true;
}

void Reset() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_recorded.clear();
  g_recorded_mastery.clear();
  g_recorded_fp = 0;
  g_has_recorded = false;
  g_backup.clear();
  g_backup_mastery.clear();
  g_backed = false;
  g_end = End{};
}

}  // namespace hod::items::replay

using namespace hod::items;

// The game's three functions: in the game their copy-ports with the wide character and its rows (chars_wide_gen.cpp,
// chars/wide_sites.py HOOKED); the test build (test_replay_ids) gives the generated originals' fakes.
#if defined(HOD_PORT_TEST)
#define REPLAY_ORIG(n) __imp__##n
#else
#define REPLAY_ORIG(n) openhod_wide_##n
#endif
extern "C" REX_FUNC(REPLAY_ORIG(sub_82477D00));
extern "C" REX_FUNC(REPLAY_ORIG(sub_82478148));
extern "C" REX_FUNC(REPLAY_ORIG(sub_82478540));
extern "C" REX_FUNC(__imp__sub_8247C4E0);

// sub_82477D00(): the replay header from the live model (a recorded stage's start). The game's code, then the store.
PORT_FUNC(sub_82477D00) {
  replay::ForgetEnd();
  const bool rec = replay::WillRecord(base);
  REPLAY_ORIG(sub_82477D00)(ctx, base);
  if (rec) {
    replay::AfterRecord(base, replay::kModel);
    if (const replay::Hook h = replay::g_after_record.load()) h(base);
  }
}

// sub_82478148(): the header into the live model, the live bytes backed up (a replay's start).
PORT_FUNC(sub_82478148) {
  replay::ForgetEnd();
  const bool play = replay::WillRecord(base);  // the same test: the object and its +28
  if (play) {
    if (const replay::Hook h = replay::g_before_playback.load()) h(base);  // (numbers to this run's first: replay_ids.h)
    replay::BeforePlayback(replay::kModel);
  }
  REPLAY_ORIG(sub_82478148)(ctx, base);
  if (play) replay::AfterPlayback(base, replay::kModel);
}

// sub_82478540(object): the backup into the live model (a replay's end).
PORT_FUNC(sub_82478540) {
  const uint32_t object = ctx.r3.u32, id = hod::chars::CurrentId(base);
  const bool restore = replay::WillRestore(base, object);
  REPLAY_ORIG(sub_82478540)(ctx, base);
  if (restore) {
    replay::AfterRestore(replay::kModel);
    // (only with the hooks: replay_ids_game.cpp also forgets it when the next stage begins)
    if (replay::g_put_back_again.load()) replay::KeepEnd(base, object, id);
  }
  if (const replay::Hook h = replay::g_after_end.load()) h(base);
}

// sub_8247C4E0(the stage's block): the stage's teardown, in its last state and at its leave (after the scripts' stage_end).
// A replay that ended in this stage: the player's data once more, without what the stage gave since.
PORT_FUNC(sub_8247C4E0) {
  const bool again = replay::PutBackAgain(base, replay::kModel, [&](uint32_t object) {
    PPCContext c = ctx;
    c.r3.u64 = object;
    REPLAY_ORIG(sub_82478540)(c, base);
  });
  if (again)
    if (const replay::Hook h = replay::g_put_back_again.load()) h(base);
  __imp__sub_8247C4E0(ctx, base);
}
