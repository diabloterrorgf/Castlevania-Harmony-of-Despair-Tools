// OpenHoD direct play: the request's life and its checks (play.h). No game here.
#include "play.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <mutex>

namespace hod::play {

namespace {

std::mutex g_mu;
Status g_status;
std::atomic<bool> g_waiting{false};   // (g_status.phase is a waiting one; set under g_mu)

bool Waiting(Phase p) {
  return p == Phase::kPending || p == Phase::kEnding || p == Phase::kMenu || p == Phase::kStarting;
}

bool LooksLikeUuid(const std::string& t) {
  // 8-4-4-4-12 hex digits (the identity registry parses it; this only tells a UUID from a stage name)
  if (t.size() != 36) return false;
  for (size_t i = 0; i < t.size(); i++) {
    const char c = t[i];
    if (i == 8 || i == 13 || i == 18 || i == 23) {
      if (c != '-') return false;
    } else if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))) {
      return false;
    }
  }
  return true;
}

}  // namespace

const char* PhaseWord(Phase p) {
  switch (p) {
    case Phase::kNone: return "none";
    case Phase::kPending: return "pending";
    case Phase::kEnding: return "ending";
    case Phase::kMenu: return "menu";
    case Phase::kStarting: return "starting";
    case Phase::kStarted: return "started";
    case Phase::kRefused: return "refused";
  }
  return "?";
}

bool ParseCount(const std::string& text, uint32_t* out) {
  if (text.empty() || text.size() > 6) return false;
  uint32_t v = 0;
  for (const char c : text) {
    if (c < '0' || c > '9') return false;
    v = v * 10 + uint32_t(c - '0');
  }
  *out = v;
  return true;
}

std::string Check(const Request& r) {
  if (r.kind == Request::Kind::kPlay && r.chapter.empty()) return "no chapter";
  if (r.difficulty < -1 || r.difficulty > 1) return "difficulty is 0 (normal) or 1 (hard)";
  if (r.chapter.size() > 64) return "chapter text too long";
  if (r.character.size() > 64) return "character text too long";
  uint32_t n = 0;
  if (!r.character.empty() && !ParseCount(r.character, &n) && !LooksLikeUuid(r.character))
    return "character is an id or a UUID";
  // (a mod character's number is 0x120 or more: ResolveCharacter asks the character table)
  if (!r.character.empty() && ParseCount(r.character, &n) && n == 0) return "character id 1 or more";
  return {};
}

namespace {

std::atomic<DoneFn> g_on_done{nullptr};

void Done(uint64_t serial, bool ok, const std::string& detail) {
  if (const DoneFn fn = g_on_done.load(std::memory_order_acquire)) fn(serial, ok, detail);
}

}  // namespace

void SetOnDone(DoneFn fn) { g_on_done.store(fn, std::memory_order_release); }

uint64_t Post(const Request& r) {
  uint64_t replaced = 0;
  uint64_t serial = 0;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    // (a request not yet started is replaced: it never reaches the game)
    if (Waiting(g_status.phase)) replaced = g_status.serial;
    serial = g_status.serial + 1;
    g_status = Status{};
    g_status.serial = serial;
    g_status.phase = Phase::kPending;
    g_status.request = r;
    g_status.posted_ms = g_status.seen_ms = NowMs();
    g_waiting.store(true, std::memory_order_release);
  }
  if (replaced) Done(replaced, false, "replaced by request " + std::to_string(serial));
  return serial;
}

Status Current() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_status;
}

bool Advance(uint64_t serial, Phase to, const std::string& detail) {
  std::string done;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if (g_status.serial != serial || !Waiting(g_status.phase)) return false;
    g_status.phase = to;
    if (!detail.empty()) g_status.detail = detail;
    g_waiting.store(Waiting(to), std::memory_order_release);
    if (to == Phase::kStarted) done = g_status.detail;
  }
  if (to == Phase::kStarted) Done(serial, true, done);
  else if (to == Phase::kRefused) Done(serial, false, detail);
  return true;
}

bool Refuse(uint64_t serial, const std::string& why) {
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if (g_status.serial != serial || !Waiting(g_status.phase)) return false;
    g_status.phase = Phase::kRefused;
    g_status.detail = why;
    g_waiting.store(false, std::memory_order_release);
  }
  Done(serial, false, why);
  return true;
}

bool AnyWaiting() { return g_waiting.load(std::memory_order_acquire); }

uint64_t NowMs() {
  return uint64_t(std::chrono::duration_cast<std::chrono::milliseconds>(
                      std::chrono::steady_clock::now().time_since_epoch())
                      .count());
}

bool RefuseStale(uint64_t now_ms, uint64_t limit_ms) {
  if (!AnyWaiting()) return false;
  uint64_t serial = 0;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if (g_status.phase != Phase::kPending || g_status.request.launch) return false;
    if (now_ms <= g_status.seen_ms) return false;
    g_status.idle_ms += std::min(now_ms - g_status.seen_ms, kLongFrameMs);
    g_status.seen_ms = now_ms;
    if (g_status.idle_ms < limit_ms) return false;
    serial = g_status.serial;
  }
  return Refuse(serial, "no screen took the request within " + std::to_string(limit_ms / 1000) +
                            " s (the game is on a page direct play does not start from, such as the results or "
                            "options page: go back to the main menu, or end the stage)");
}

void StageLoads(uint64_t serial) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_status.serial == serial) g_status.idle_ms = 0;
}

uint32_t Patience(uint64_t serial) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_status.serial != serial || !Waiting(g_status.phase)) return 0;
  return ++g_status.waits;
}

bool Active(Status* out) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (!Waiting(g_status.phase)) return false;
  *out = g_status;
  return true;
}

int ResolveStage(const std::vector<Stage>& list, const std::string& chapter, const ChapterOfUuid& uuid,
                 std::string* why) {
  if (list.empty()) {
    *why = "the stage list is empty (the title's package job has not run)";
    return -1;
  }
  uint32_t number = 0;
  bool by_number = ParseCount(chapter, &number);
  if (!by_number && LooksLikeUuid(chapter)) {
    if (!uuid || !uuid(chapter, &number)) {
      *why = "chapter UUID " + chapter + " is not installed";
      return -1;
    }
    by_number = true;
  }
  if (by_number) {
    int found = -1;
    for (size_t i = 0; i < list.size(); i++) {
      if (list[i].chapter != number) continue;
      if (found >= 0) {
        *why = "chapter " + std::to_string(number) + " is shared by " + list[size_t(found)].name + " and " +
               list[i].name + ": name the stage";
        return -1;
      }
      found = int(i);
    }
    if (found < 0) *why = "chapter " + std::to_string(number) + " is not in the stage list";
    return found;
  }
  for (size_t i = 0; i < list.size(); i++) {
    if (list[i].name == chapter) return int(i);
  }
  *why = "no stage named " + chapter;
  return -1;
}

uint32_t ResolveCharacter(const std::vector<uint32_t>& ids, const std::string& character, const CharacterOfUuid& uuid,
                          std::string* why) {
  uint32_t id = 0;
  if (!ParseCount(character, &id)) {
    if (!uuid || !uuid(character, &id)) {
      *why = "character UUID " + character + " is not installed";
      return 0;
    }
  }
  for (const uint32_t v : ids) {
    if (v == id) return id;
  }
  *why = "character " + std::to_string(id) + " is not in the character table (its pack is not installed)";
  return 0;
}

void ResetForTest() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_status = Status{};
  g_waiting.store(false);
}

}  // namespace hod::play
