// openhod: "Quit Stage", the request, Survival's clock and the wire (quitstage.h).
#include "quitstage.h"

#include <algorithm>
#include <atomic>
#include <bit>
#include <utility>

#include "../ports/port_common.h"

namespace hod::quitstage {
namespace {
enum : uint32_t { kNone = 0, kFromHost = 1, kHere = 2 };
std::atomic<uint32_t> g_asked{kNone};
std::atomic<void (*)()> g_hook{nullptr};
// the stage manager's clock, seconds (docs/research/TIME_LIMIT.md)
constexpr uint32_t kGameData = 0x82933588;
constexpr uint32_t kTableAt = 19408, kSeats = 6;   // (as 825950B0's compare and 82224158 read and write it)
constexpr uint32_t kOwnParts[] = {19288, 19324, 19396, 19400}, kOwnPickedUp = 19360;
PointList g_points;    // (game thread)
uint8_t g_self = 0;
std::mutex g_score_mu;
bool g_stand = false;   // (under g_score_mu) a script's points are the scores
PointList g_standing;
constexpr uint32_t kElapsed = 80, kPenalty = 92, kPenaltyShown = 96, kLimit = 100;

uint32_t PointsOf(const PointList& points, uint8_t member) {
  for (const Points& p : points)
    if (p.member == member) return p.points;
  return 0;
}

// An open request, ended by this call (its points stay for the hook, which tells the others).
bool Taken() {
  const uint32_t asked = g_asked.exchange(kNone);
  if (asked == kHere)
    if (auto* fn = g_hook.load()) fn();
  return asked != kNone;
}
float F32(uint8_t* base, uint32_t at) { return std::bit_cast<float>(port::L32(base, at)); }
}  // namespace

void Request(bool decided_here) { g_asked.store(decided_here ? kHere : kFromHost); }
bool Requested() { return g_asked.load() != kNone; }
void Reset() {
  g_asked.store(kNone);
  g_points.clear();
}
void SetFailHook(void (*fn)()) { g_hook.store(fn); }

uint32_t AllDead(uint32_t all_dead) {
  if (!Taken()) return all_dead;
  g_points.clear();   // (no Survival round: nothing goes by points)
  return 1;
}

void TimeUp(uint8_t* base, uint32_t manager) {
  if (!Taken()) return;
  if (!g_points.empty()) WritePoints(base, g_points, g_self);
  g_points.clear();
  // (the update tests elapsed + penalty against the limit, after this; the HUD counts with the shown penalty)
  const float elapsed = std::max(F32(base, manager + kElapsed), F32(base, manager + kLimit) - F32(base, manager + kPenalty));
  port::S32(base, manager + kElapsed, std::bit_cast<uint32_t>(elapsed));
  port::S32(base, manager + kPenaltyShown, port::L32(base, manager + kPenalty));
}

void SetPoints(PointList points, uint8_t self) {
  g_points = std::move(points);
  g_self = self;
}
const PointList& PointsAsked() { return g_points; }

bool AnyMember(uint8_t* base, const PointList& points) {
  bool rows = false;
  for (uint32_t i = 0; i < kSeats; ++i)
    if (const uint8_t member = port::L8(base, kGameData + kTableAt + 8 * i)) {
      rows = true;
      for (const Points& p : points)
        if (p.member == member) return true;
    }
  return !rows;
}

PointList Nobody(uint8_t* base) {
  PointList out;
  for (uint32_t i = 0; i < kSeats; ++i)
    if (const uint8_t member = port::L8(base, kGameData + kTableAt + 8 * i)) out.push_back({member, 0});
  return out;
}

void WritePoints(uint8_t* base, const PointList& points, uint8_t self) {
  std::lock_guard lock(g_score_mu);
  g_stand = true;
  g_standing = points;
  for (uint32_t i = 0; i < kSeats; ++i) {
    const uint32_t row = kGameData + kTableAt + 8 * i;
    if (const uint8_t member = port::L8(base, row)) port::S32(base, row + 4, PointsOf(points, member));
  }
  for (const uint32_t part : kOwnParts) port::S32(base, kGameData + part, 0);
  port::S32(base, kGameData + kOwnPickedUp, PointsOf(points, self));
}

std::mutex& ScoreLock() { return g_score_mu; }
uint32_t StandingScore(uint8_t member, uint32_t score) { return g_stand ? PointsOf(g_standing, member) : score; }
void NewRound() {
  std::lock_guard lock(g_score_mu);
  g_stand = false;
  g_standing.clear();
}

namespace {
void Put32(std::vector<uint8_t>& out, uint32_t v) {
  for (int s = 24; s >= 0; s -= 8) out.push_back(static_cast<uint8_t>(v >> s));
}
uint32_t Get32(const uint8_t* d) { return (uint32_t(d[0]) << 24) | (uint32_t(d[1]) << 16) | (uint32_t(d[2]) << 8) | d[3]; }
}  // namespace

std::vector<uint8_t> EncodeEnd(uint32_t run, const PointList& points) {
  std::vector<uint8_t> out{kEndVersion};
  Put32(out, run);
  out.push_back(static_cast<uint8_t>(points.size()));
  for (const Points& p : points) {
    out.push_back(p.member);
    Put32(out, p.points);
  }
  return out;
}

bool DecodeEnd(const uint8_t* d, size_t size, uint32_t* run, PointList* points) {
  if (!d || size < kEndBytes || d[0] != kEndVersion || size != kEndBytes + kPointBytes * d[5]) return false;
  PointList list;
  for (size_t at = kEndBytes; at < size; at += kPointBytes) {
    const Points p{d[at], Get32(d + at + 1)};
    if (!p.member || p.points > kMostPoints) return false;
    for (const Points& have : list)
      if (have.member == p.member) return false;
    list.push_back(p);
  }
  *run = Get32(d + 1);
  *points = std::move(list);
  return true;
}

Take Judge(uint32_t run, uint32_t run_here, bool from_host, bool we_decide) {
  if (we_decide) return Take::kWeDecide;
  if (run != run_here) return Take::kOtherRun;
  return from_host ? Take::kApply : Take::kNotFromHost;
}

int32_t TaskResult(bool survival, int32_t own) {
  if (!survival) return -2;
  return own ? own : -1;
}

}  // namespace hod::quitstage
