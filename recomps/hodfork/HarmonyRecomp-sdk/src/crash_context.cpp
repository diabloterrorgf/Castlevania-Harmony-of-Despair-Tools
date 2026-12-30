// harmonyrecomp - what the game was doing, for the crash log (crash_context.h; T-recomp-fork-crash-context).

#include "crash_context.h"

#include <atomic>
#include <cstring>
#include <string>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#elif defined(__linux__)
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#endif

namespace harmony::crashctx {
namespace {

static_assert((kSlots & (kSlots - 1)) == 0, "kSlots must be a power of two");

struct Slot {
  std::atomic<uint32_t> seq{0};     // token (index + 1) when the record is whole; 0 while it is written
  std::atomic<uint8_t> open{0};     // 1 from Begin until End
  std::atomic<uint32_t> repeat{0};  // calls counted on this record past the first
  std::atomic<uint64_t> tick{0};    // ms (GetTickCount64) of the latest Begin
  uint32_t thread = 0;
  char source = 0;
  char mod[kModLen] = {};
  char label[kLabelLen] = {};
};

Slot g_slots[kSlots];
std::atomic<uint32_t> g_next{0};  // records ever taken

// This start's lists, made once at boot: a report only reads them
std::string g_mods;
bool g_have_mods = false;
int64_t g_mods_age = 0;  // seconds the file was written before the game started
std::string g_behaviour;
std::string g_features;

uint32_t ThreadNow() {
#if defined(_WIN32)
  return GetCurrentThreadId();
#elif defined(__linux__)
  static thread_local const uint32_t id = static_cast<uint32_t>(syscall(SYS_gettid));
  return id;
#else
  return 0;
#endif
}

uint64_t TickNow() {
#if defined(_WIN32)
  return GetTickCount64();
#elif defined(__linux__)
  timespec t{};
  clock_gettime(CLOCK_MONOTONIC, &t);
  return static_cast<uint64_t>(t.tv_sec) * 1000 + static_cast<uint64_t>(t.tv_nsec) / 1000000;
#else
  return 0;
#endif
}

void CopyCut(char* dst, size_t size, const char* src) {
  size_t n = 0;
  if (src) {
    while (n + 1 < size && src[n]) {
      const char ch = src[n];
      dst[n] = (ch == '\r' || ch == '\n' || ch == '\t') ? ' ' : ch;  // one line per record
      ++n;
    }
  }
  dst[n] = 0;
}

/** A list on one line; "" for null. */
std::string OneLine(const char* src) {
  std::string out = src ? src : "";
  for (char& ch : out) {
    if (ch == '\r' || ch == '\n' || ch == '\t') ch = ' ';
  }
  return out;
}

/** True when a record's text equals src as CopyCut would store it. */
bool SameCut(const char* stored, size_t size, const char* src) {
  if (!src) src = "";
  size_t n = 0;
  for (; n + 1 < size && src[n]; ++n) {
    const char ch = (src[n] == '\r' || src[n] == '\n' || src[n] == '\t') ? ' ' : src[n];
    if (stored[n] != ch) return false;
  }
  return stored[n] == 0;
}

struct Copy {
  uint32_t thread;
  uint32_t repeat;
  uint64_t tick;
  bool open;
  char source;
  char mod[kModLen];
  char label[kLabelLen];
};

/** Reads record `token` whole; false when it was being written or has been reused. */
bool Read(uint32_t token, Copy* out) {
  const Slot& s = g_slots[(token - 1) & (kSlots - 1)];
  if (s.seq.load(std::memory_order_acquire) != token) return false;
  out->thread = s.thread;
  out->source = s.source;
  std::memcpy(out->mod, s.mod, sizeof(out->mod));
  std::memcpy(out->label, s.label, sizeof(out->label));
  out->mod[kModLen - 1] = 0;
  out->label[kLabelLen - 1] = 0;
  out->repeat = s.repeat.load(std::memory_order_relaxed);
  out->tick = s.tick.load(std::memory_order_relaxed);
  out->open = s.open.load(std::memory_order_relaxed) != 0;
  std::atomic_thread_fence(std::memory_order_acquire);
  return s.seq.load(std::memory_order_relaxed) == token;
}

const char* SourceName(char source) {
  switch (source) {
    case kApi:
      return "api ";
    case kLua:
      return "lua ";
    case kWasm:
      return "wasm";
    default:
      return "?   ";
  }
}

/** Writes text line by line, each indented; '#' lines and empty ones are left out. */
void WriteLines(std::FILE* f, const char* text, size_t len) {
  size_t at = 0;
  while (at < len) {
    size_t end = at;
    while (end < len && text[end] != '\n') ++end;
    size_t stop = end;
    while (stop > at && (text[stop - 1] == '\r' || text[stop - 1] == ' ')) --stop;
    if (stop > at && text[at] != '#') {
      std::fprintf(f, "  %.*s\n", static_cast<int>(stop - at), text + at);
    }
    at = end + 1;
  }
}

}  // namespace

uint32_t Begin(char source, const char* mod, const char* label) {
  const uint32_t thread = ThreadNow();
  const uint64_t now = TickNow();
  // The same call again on this thread, just finished: count it on that record.
  const uint32_t head = g_next.load(std::memory_order_acquire);
  if (head) {
    Slot& p = g_slots[(head - 1) & (kSlots - 1)];
    if (p.seq.load(std::memory_order_acquire) == head && p.thread == thread && p.source == source &&
        !p.open.load(std::memory_order_relaxed) && SameCut(p.mod, sizeof(p.mod), mod) &&
        SameCut(p.label, sizeof(p.label), label)) {
      p.repeat.fetch_add(1, std::memory_order_relaxed);
      p.tick.store(now, std::memory_order_relaxed);
      p.open.store(1, std::memory_order_release);
      return head;
    }
  }
  uint32_t index = g_next.fetch_add(1, std::memory_order_acq_rel);
  if (index + 1 == 0) index = g_next.fetch_add(1, std::memory_order_acq_rel);  // (token 0 means none)
  const uint32_t token = index + 1;
  Slot& s = g_slots[index & (kSlots - 1)];
  s.seq.store(0, std::memory_order_relaxed);
  std::atomic_thread_fence(std::memory_order_release);
  s.thread = thread;
  s.source = source;
  CopyCut(s.mod, sizeof(s.mod), mod);
  CopyCut(s.label, sizeof(s.label), label);
  s.repeat.store(0, std::memory_order_relaxed);
  s.tick.store(now, std::memory_order_relaxed);
  s.open.store(1, std::memory_order_relaxed);
  s.seq.store(token, std::memory_order_release);
  return token;
}

void End(uint32_t token) {
  if (!token) return;
  Slot& s = g_slots[(token - 1) & (kSlots - 1)];
  if (s.seq.load(std::memory_order_acquire) == token) s.open.store(0, std::memory_order_release);
}

void SetMods(const char* active_mods, size_t len, const char* behaviour_env, const char* features_env,
             int64_t age_seconds) {
  g_mods_age = age_seconds;
  g_have_mods = active_mods != nullptr;
  g_mods.assign(active_mods ? active_mods : "", active_mods ? len : 0);
  g_behaviour = OneLine(behaviour_env);
  g_features = OneLine(features_env);
}

void Write(std::FILE* f, uint32_t crash_thread, int max_calls) {
  if (g_have_mods && g_mods_age > kStaleModsSeconds) {
    std::fprintf(f,
                 "mods (hodmods\\active_mods.txt, written %lld min before this game started: maybe an earlier "
                 "start's, this one not from the Mod Loader):\n",
                 static_cast<long long>(g_mods_age / 60));
    WriteLines(f, g_mods.data(), g_mods.size());
  } else if (g_have_mods) {
    std::fprintf(f, "mods (hodmods\\active_mods.txt, written by the Mod Loader at this start):\n");
    WriteLines(f, g_mods.data(), g_mods.size());
  } else {
    std::fprintf(f, "mods: no hodmods\\active_mods.txt (not started from the Mod Loader)\n");
  }
  std::fprintf(f, "  behaviour engine (HOD_BEHAVIOUR, load order): %s\n",
               g_behaviour.empty() ? "(none)" : g_behaviour.c_str());
  std::fprintf(f, "  features (HOD_FEATURES): %s\n", g_features.empty() ? "(none)" : g_features.c_str());

  const uint32_t head = g_next.load(std::memory_order_acquire);
  uint32_t n = head < static_cast<uint32_t>(kSlots) ? head : static_cast<uint32_t>(kSlots);
  if (max_calls >= 0 && n > static_cast<uint32_t>(max_calls)) n = static_cast<uint32_t>(max_calls);
  std::fprintf(f,
               "last calls into mod code and the game API (oldest first; open = had not returned; the same call "
               "again on its thread is counted, xN):\n");
  if (!n) {
    std::fprintf(f, "  (none)\n");
    return;
  }
  const uint64_t now = TickNow();
  for (uint32_t k = n; k > 0; --k) {
    const uint32_t token = head - k + 1;
    Copy c{};
    if (!token || !Read(token, &c)) {
      std::fprintf(f, "  (a record being written)\n");
      continue;
    }
    const double ago = now >= c.tick ? static_cast<double>(now - c.tick) / 1000.0 : 0.0;
    std::fprintf(f, "  %8.3f s ago  thread %-6u %s  %-24s %s", ago, c.thread, SourceName(c.source),
                 c.mod[0] ? c.mod : "-", c.label[0] ? c.label : "-");
    if (c.repeat) std::fprintf(f, "  (x%u)", c.repeat + 1);
    if (c.open) std::fprintf(f, c.thread == crash_thread ? "  OPEN on the crashing thread" : "  open");
    std::fprintf(f, "\n");
  }
}

void ResetForTest() {
  for (Slot& s : g_slots) {
    s.seq.store(0);
    s.open.store(0);
    s.repeat.store(0);
    s.tick.store(0);
    s.thread = 0;
    s.source = 0;
    s.mod[0] = 0;
    s.label[0] = 0;
  }
  g_next.store(0);
  SetMods(nullptr, 0, nullptr, nullptr);
}

}  // namespace harmony::crashctx
