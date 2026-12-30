// openhod: a chapter's own stage time limit, in source (stagetime.h).
#include "stagetime.h"

#include <cstdio>
#include <cstring>
#include <mutex>
#include <unordered_set>

#include "platform/platform.h"
#include "ports/port_common.h"

namespace hod::stagetime {

namespace {

std::mutex g_mu;
bool g_read = false;    // (the file was looked at this process)
Table g_table;          // (the file's rows; empty: stock for every stage)
const Table* g_test = nullptr;

bool Fail(char* why, size_t n, const char* f, size_t line) {
  std::snprintf(why, n, f, line);
  return false;
}

bool NameOk(const std::string& s) {
  if (s.empty() || s.size() > kMaxName) return false;
  for (char c : s)
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' ||
          c == '.'))
      return false;
  return true;
}

void ReadLocked() {
  g_read = true;
  g_table.rows.clear();
  std::string text;
  const platform::FileRead read = platform::ReadWholeFile(platform::KindFile("stage_time.txt"), kMaxFileBytes, &text);
  if (read == platform::FileRead::kMissing) return;  // (no file: stock)
  if (read == platform::FileRead::kUnreadable) {
    PORT_LOG("openhod: stagetime: off (stage_time.txt can't be read or is over 64 MB): every stage keeps the game's limit");
    return;
  }
  if (read != platform::FileRead::kOk) {
    PORT_LOG("openhod: stagetime: off (stage_time.txt can't be read): every stage keeps the game's limit");
    return;
  }
  char why[200];
  if (!Parse(text.data(), text.size(), g_table, why, sizeof why)) {
    PORT_LOG("openhod: stagetime: off (stage_time.txt %s): every stage keeps the game's limit", why);
    return;
  }
  PORT_LOG("openhod: stagetime: on (%zu stages with their own time limit)", g_table.rows.size());
}

}  // namespace

int Table::find(const char* name) const {
  for (const auto& r : rows)
    if (r.first == name) return r.second;
  return 0;
}

bool Parse(const char* text, size_t n, Table& out, char* why, size_t why_n) {
  out.rows.clear();
  size_t pos = 0, line = 0;
  bool head = false;
  Table t;
  std::unordered_set<std::string> named;
  while (pos < n) {
    size_t e = pos;
    while (e < n && text[e] != '\n') ++e;
    std::string ln(text + pos, e - pos);
    pos = e + 1;
    ++line;
    if (!ln.empty() && ln.back() == '\r') ln.pop_back();
    if (ln.empty()) continue;
    if (!head) {
      if (ln != "stagetime 1") return Fail(why, why_n, "line %zu: the file does not start with \"stagetime 1\"", line);
      head = true;
      continue;
    }
    const size_t sp = ln.find(' ');
    if (sp == std::string::npos || ln.find(' ', sp + 1) != std::string::npos)
      return Fail(why, why_n, "line %zu: not \"<stage> <seconds>\"", line);
    std::string name = ln.substr(0, sp), secs = ln.substr(sp + 1);
    if (!NameOk(name)) return Fail(why, why_n, "line %zu: a stage name of letters, digits, _ - . (1-31)", line);
    if (secs.empty() || secs.size() > 5) return Fail(why, why_n, "line %zu: seconds 180-5940, whole minutes", line);
    int s = 0;
    for (char c : secs) {
      if (c < '0' || c > '9') return Fail(why, why_n, "line %zu: seconds 180-5940, whole minutes", line);
      s = s * 10 + (c - '0');
    }
    if (s < kMinSeconds || s > kMaxSeconds || s % 60)
      return Fail(why, why_n, "line %zu: seconds 180-5940, whole minutes", line);
    if (!named.insert(name).second) return Fail(why, why_n, "line %zu: a stage named twice", line);
    t.rows.emplace_back(std::move(name), s);
  }
  if (!head) return Fail(why, why_n, "line %zu: the file does not start with \"stagetime 1\"", line ? line : 1);
  out = std::move(t);
  return true;
}

std::string StageName(uint8_t* base, uint32_t mgr) {
  using port::L32;
  using port::L8;
  if (!mgr) return {};
  const uint32_t idx = L32(base, mgr + kOffIndex);
  const uint32_t begin = L32(base, mgr + kOffList), end = L32(base, mgr + kOffListEnd);
  if (!begin || end < begin || (end - begin) / 4 > kMaxList || idx >= (end - begin) / 4) return {};
  const uint32_t entry = L32(base, begin + 4 * idx);
  if (!entry) return {};
  const uint32_t p = L32(base, entry + kEntryName);
  if (!p) return {};
  std::string s;
  for (uint32_t i = 0; i <= kMaxName; ++i) {
    const uint8_t c = L8(base, p + i);
    if (!c) return s;
    s.push_back(static_cast<char>(c));
  }
  return {};  // (no NUL within the longest name: not a stage name)
}

float Limit(uint8_t* base, uint32_t mgr, float stock) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (!g_test && !g_read) ReadLocked();
  const Table& t = g_test ? *g_test : g_table;
  if (t.rows.empty()) return stock;
  const std::string name = StageName(base, mgr);
  const int secs = name.empty() ? 0 : t.find(name.c_str());
  if (!secs) return stock;
  PORT_LOG("openhod: stagetime: stage %s starts with its chapter's limit, %d:00", name.c_str(), secs / 60);
  return static_cast<float>(secs);
}

void SetTableForTest(const Table* t) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_test = t;
  g_read = false;
}

}  // namespace hod::stagetime
