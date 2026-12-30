// openhod: the stage goes on when every player is a skeleton (skeletons.h).
#include "skeletons.h"

#include <atomic>
#include <cstdio>
#include <mutex>

#include "../levelrules/lr_mem.h"
#include "../platform/platform.h"
#include "../ports/port_common.h"
#include "../stagetime.h"

namespace hod::skeletons {

namespace {

std::mutex g_mu;
bool g_read = false;                       // (the file was looked at this process)
std::unordered_set<std::string> g_stages;  // (its stages)
const char* g_test = nullptr;

enum : uint8_t { kNoStage, kOff, kOn };
std::atomic<uint8_t> g_state{kNoStage};  // (kNoStage also in Survival: nothing to ask for)

bool NameOk(const std::string& s) {
  if (s.empty() || s.size() > stagetime::kMaxName) return false;
  for (char c : s)
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.'))
      return false;
  return true;
}

void ReadLocked() {
  g_read = true;
  g_stages.clear();
  std::string text;
  if (g_test) {
    text = g_test;
  } else {
    const platform::FileRead read = platform::ReadWholeFile(platform::KindFile("skeletons.txt"), kMaxFileBytes, &text);
    if (read == platform::FileRead::kMissing) return;
    if (read != platform::FileRead::kOk) {
      PORT_LOG("openhod: skeletons: skeletons.txt can't be read: every stage ends as the game's own");
      return;
    }
  }
  char why[160];
  if (!Parse(text.data(), text.size(), g_stages, why, sizeof why)) {
    PORT_LOG("openhod: skeletons: skeletons.txt is not used (%s): every stage ends as the game's own", why);
    return;
  }
  PORT_LOG("openhod: skeletons: %zu stages go on when every player is a skeleton", g_stages.size());
}

}  // namespace

bool Parse(const char* text, size_t n, std::unordered_set<std::string>& out, char* why, size_t why_n) {
  out.clear();
  std::unordered_set<std::string> t;
  size_t pos = 0, line = 0;
  bool head = false;
  while (pos < n) {
    size_t e = pos;
    while (e < n && text[e] != '\n') ++e;
    std::string ln(text + pos, e - pos);
    pos = e + 1;
    ++line;
    if (!ln.empty() && ln.back() == '\r') ln.pop_back();
    if (ln.empty()) continue;
    if (!head) {
      if (ln != "skeletons 1") break;
      head = true;
    } else if (!NameOk(ln)) {
      std::snprintf(why, why_n, "line %zu: a stage name of letters, digits, _ - . (1-31)", line);
      return false;
    } else {
      t.insert(std::move(ln));
    }
  }
  if (!head) {
    std::snprintf(why, why_n, "it does not start with \"skeletons 1\"");
    return false;
  }
  out = std::move(t);
  return true;
}

void StageStart(uint8_t* base) {
  g_state.store(kNoStage, std::memory_order_release);
  if (!base || levelrules::mem::Survival(base)) return;
  bool on;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if (!g_read) ReadLocked();
    on = !g_stages.empty() && g_stages.count(stagetime::StageName(base, port::L32(base, stagetime::kStageManager)));
  }
  if (on) PORT_LOG("openhod: skeletons: this stage goes on when every player is a skeleton");
  g_state.store(on ? kOn : kOff, std::memory_order_release);
}

void StageEnd() { g_state.store(kNoStage, std::memory_order_release); }

bool Ask(bool on) {
  const uint8_t to = on ? kOn : kOff;
  uint8_t was = g_state.load(std::memory_order_acquire);
  do {
    if (was == kNoStage) return false;
  } while (!g_state.compare_exchange_weak(was, to, std::memory_order_acq_rel));
  if (was != to)
    PORT_LOG("openhod: skeletons: the script says this stage %s when every player is a skeleton", on ? "goes on" : "ends");
  return true;
}

bool On() { return g_state.load(std::memory_order_acquire) == kOn; }

uint32_t AllDown(uint32_t stock) { return On() ? 0 : stock; }
uint32_t ComesBack(uint32_t online) { return On() ? 1 : online; }
bool Popup(uint32_t kind) { return kind != 5 || !On(); }

uint32_t NewSkeletonDeaths(uint8_t* base, uint32_t manager) {
  const uint32_t n = port::L32(base, manager + 84);
  if (!n || !On()) return n;
  port::S32(base, manager + 84, 0);
  return 0;
}

bool ChestWaits(uint8_t* base) {
  if (!On()) return false;
  const uint32_t manager = port::L32(base, stagetime::kStageManager);
  if (!manager) return false;
  const uint32_t flags = port::L32(base, manager + 8);
  return (flags & 0x80) && !(flags & 0xEF00);  // (0x80 cleared; 0x100 the chest is open; 0x400 the time is up; 0xEA00 over)
}

void SetTextForTest(const char* text) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_test = text;
  g_read = false;
}

}  // namespace hod::skeletons
