// openhod: the Survival arena, in source (survivalarena.h).
#include "survivalarena.h"

#include <cstdio>
#include <cstring>
#include <filesystem>
#include <map>
#include <mutex>
#include <system_error>
#include <vector>

#include "chars/current.h"
#include "platform/platform.h"
#include "ports/port_common.h"

namespace hod::survivalarena {

namespace {

std::mutex g_mu;
Reader g_reader = nullptr;
bool g_read = false;          // (the old choice was looked at this process)
std::string g_choice;         // the stage chosen last for Survival (empty: the game's own)
bool g_test_on = false;       // (ResetForTest)
std::string g_test;
std::string g_logged;         // (the last line logged about the stage: one line per change, not per start)
std::map<std::string, bool> g_plays;  // by "<drive>:<stage name>", of the list g_known counts
uint32_t g_known = 0;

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

// The Mod Loader's old choice, once: the file goes with it.
void TakeOldLocked() {
  if (g_read) return;
  g_read = true;
  if (g_test_on) {
    g_choice = g_test;
    return;
  }
  std::string text;
  const auto path = platform::KindFile("survival_arena.txt");
  const platform::FileRead read = platform::ReadWholeFile(path, kMaxFileBytes, &text);
  if (read == platform::FileRead::kMissing) return;  // (no file: nothing was chosen there)
  char why[200] = "can't be read or is over 4 KB";
  std::string stage;
  if (read != platform::FileRead::kOk || !Parse(text.data(), text.size(), &stage, why, sizeof why)) {
    PORT_LOG("openhod: survival: survival_arena.txt %s: Survival starts with the game's own stage", why);
    return;
  }
  std::error_code ec;
  std::filesystem::remove(path, ec);
  g_choice = std::move(stage);
  PORT_LOG("openhod: survival: the Survival arena chosen in HoD Tools, %s, is the first choice", g_choice.c_str());
}

// The name of list entry i (empty when it can't be read).
std::string NameAt(uint8_t* base, uint32_t begin, uint32_t i) {
  using port::L32;
  using port::L8;
  const uint32_t entry = begin ? L32(base, begin + 4 * i) : 0;  // (0: no list)
  if (!entry) return {};
  const uint32_t p = L32(base, entry + kEntryName);
  if (!p) return {};
  std::string s;
  for (uint32_t k = 0; k <= kMaxName; ++k) {
    const uint8_t c = L8(base, p + k);
    if (!c) return s;
    s.push_back(static_cast<char>(c));
  }
  return {};  // (no NUL within the longest name: not a stage name)
}

struct List {
  uint32_t begin = 0, count = 0;
};
List ListOf(uint8_t* base, uint32_t mgr) {
  using port::L32;
  if (!mgr) return {};
  const uint32_t begin = L32(base, mgr + kOffList), end = L32(base, mgr + kOffListEnd);
  if (!begin || end < begin || (end - begin) % 4 || (end - begin) / 4 > kMaxList) return {};
  return {begin, (end - begin) / 4};
}
List Stages(uint8_t* base) { return ListOf(base, port::L32(base, kStageManager)); }

// The drive of an entry's package ("DLC20"); empty for the game's own stages, and when it can't be read.
std::string DriveOf(uint8_t* base, uint32_t entry) {
  using port::L32;
  const uint32_t at = L32(base, entry + kEntryPackage), list = L32(base, kPackageList);
  if (static_cast<int32_t>(at) < 0 || !list) return {};
  const uint32_t begin = L32(base, list + 4), end = L32(base, list + 8);
  if (!begin || end < begin || at >= (end - begin) / kPackageBytes) return {};
  std::string s;
  for (uint32_t i = 0; i < kDriveRoom; ++i) {
    const uint8_t c = port::L8(base, begin + at * kPackageBytes + i);
    if (!c) return s;
    s.push_back(static_cast<char>(c));
  }
  return {};
}

bool PlaysLocked(uint8_t* base, const List& l, uint32_t row) {
  if (row >= l.count) return false;
  if (row == 0) return true;
  const uint32_t entry = g_reader ? port::L32(base, l.begin + 4 * row) : 0;
  const std::string drive = entry ? DriveOf(base, entry) : std::string();
  if (drive.empty()) return false;  // (the game's own other stages have no layout)
  if (const uint32_t now = g_lists.load(); now != g_known) {
    g_known = now;
    g_plays.clear();
  }
  const std::string key = drive + ":" + NameAt(base, l.begin, row);
  if (const auto it = g_plays.find(key); it != g_plays.end()) return it->second;
  bool all = true;
  for (const char* f : {"survival_set.dat", "survival_set_hard.dat"}) {
    uint8_t head[kSetHead] = {};
    size_t got = 0;
    uint64_t size = 0;
    all = all && g_reader(drive + ":\\data\\stage\\" + f, head, sizeof head, &got, &size) && HasStart(head, got, size);
  }
  return g_plays[key] = all;
}

uint32_t NumberAt(uint8_t* base, const List& l, uint32_t row) {
  const uint32_t entry = row < l.count ? port::L32(base, l.begin + 4 * row) : 0;
  return entry ? port::L32(base, entry) : 0;
}

// The position of chapter `number`; -1: none.
int RowOf(uint8_t* base, const List& l, uint32_t number) {
  for (uint32_t i = 0; number && i < l.count; ++i)
    if (NumberAt(base, l, i) == number) return static_cast<int>(i);
  return -1;
}

uint32_t RoomNumber(uint8_t* base, uint32_t room) { return chars::GetWideByte(base, room + kRoomNumber); }

}  // namespace

bool Parse(const char* text, size_t n, std::string* stage, char* why, size_t why_n) {
  stage->clear();
  size_t pos = 0, line = 0;
  bool head = false;
  std::string got;
  while (pos < n) {
    size_t e = pos;
    while (e < n && text[e] != '\n') ++e;
    std::string ln(text + pos, e - pos);
    pos = e + 1;
    ++line;
    if (!ln.empty() && ln.back() == '\r') ln.pop_back();
    if (ln.empty()) continue;
    if (!head) {
      if (ln != "survivalarena 1")
        return Fail(why, why_n, "line %zu: the file does not start with \"survivalarena 1\"", line);
      head = true;
      continue;
    }
    if (!got.empty()) return Fail(why, why_n, "line %zu: more than one arena", line);
    if (!NameOk(ln)) return Fail(why, why_n, "line %zu: a stage name of letters, digits, _ - . (1-31)", line);
    got = ln;
  }
  if (!head) return Fail(why, why_n, "line %zu: the file does not start with \"survivalarena 1\"", line ? line : 1);
  if (got.empty()) return Fail(why, why_n, "line %zu: no arena stage", line);
  *stage = std::move(got);
  return true;
}

int Find(uint8_t* base, uint32_t mgr, const std::string& stage) {
  if (stage.empty()) return -1;
  const List l = ListOf(base, mgr);
  for (uint32_t i = 0; i < l.count; ++i)
    if (NameAt(base, l.begin, i) == stage) return static_cast<int>(i);
  return -1;
}

bool HasStart(const uint8_t* head, size_t n, uint64_t size) {
  if (n < 0x1A || std::memcmp(head, "SSD*", 4)) return false;
  const uint64_t starts = uint64_t(head[4]) << 24 | uint64_t(head[5]) << 16 | uint64_t(head[6]) << 8 | head[7];
  const uint64_t count = uint64_t(head[0x18]) << 8 | head[0x19];
  return count && starts >= 0x1A && starts + 4 * count <= size;
}

void SetReader(Reader read) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_reader = read;
  g_plays.clear();
}

bool Plays(uint8_t* base, uint32_t row) {
  std::lock_guard<std::mutex> lock(g_mu);
  return PlaysLocked(base, Stages(base), row);
}

bool PlaysChapter(uint8_t* base, uint32_t number) {
  std::lock_guard<std::mutex> lock(g_mu);
  const List l = Stages(base);
  const int at = RowOf(base, l, number);
  return at >= 0 && PlaysLocked(base, l, static_cast<uint32_t>(at));
}

bool InRoom(uint8_t* base, uint32_t* number) {
  if (number) *number = 0;
  const uint32_t room = port::L32(base, kGameState + kOffRoom);
  if (!room || port::L8(base, room + kRoomCoop)) return false;
  if (number && RoomPlays(base, room)) *number = RoomNumber(base, room);
  return true;
}

bool Any(uint8_t* base) {
  std::lock_guard<std::mutex> lock(g_mu);
  const List l = Stages(base);
  for (uint32_t i = 1; i < l.count; ++i)
    if (PlaysLocked(base, l, i)) return true;
  return false;
}

uint32_t Index(uint8_t* base, uint32_t mgr, bool quiet) {
  std::lock_guard<std::mutex> lock(g_mu);
  const uint32_t row = chars::GetWideByte(base, kGameState + kOffChosen);
  const List l = ListOf(base, mgr);
  const bool plays = row && PlaysLocked(base, l, row);
  if (!quiet && (row || !g_logged.empty())) {
    char line[160];
    const std::string name = NameAt(base, l.begin, plays ? row : 0);
    if (row && !plays)
      std::snprintf(line, sizeof line, "openhod: survival: list position %u has no Survival layout: Survival plays %s", row, name.c_str());
    else
      std::snprintf(line, sizeof line, "openhod: survival: Survival plays %s (list position %u)", name.c_str(), row);
    if (g_logged != line) {
      g_logged = line;
      PORT_LOG("%s", line);
    }
  }
  return plays ? row : 0;
}

uint32_t FormNumber(uint8_t* base, uint32_t room, uint32_t number) {
  if (port::L8(base, room + kRoomCoop) || !Any(base)) return number;
  std::lock_guard<std::mutex> lock(g_mu);
  TakeOldLocked();
  const List l = Stages(base);
  const int at = Find(base, port::L32(base, kStageManager), g_choice);
  return NumberAt(base, l, at > 0 && PlaysLocked(base, l, static_cast<uint32_t>(at)) ? static_cast<uint32_t>(at) : 0);
}

bool FormTakes(uint8_t* base, uint32_t row) {
  const uint32_t room = port::L32(base, kGameState + kOffRoom);
  return !room || port::L8(base, room + kRoomCoop) || Plays(base, row) || !Any(base);  // (no such level: as the game)
}

bool RoomPlays(uint8_t* base, uint32_t room) {
  std::lock_guard<std::mutex> lock(g_mu);
  const List l = Stages(base);
  const int at = RowOf(base, l, RoomNumber(base, room));
  return at > 0 && PlaysLocked(base, l, static_cast<uint32_t>(at));
}

uint32_t KeptNumber(uint8_t* base, uint32_t room) { return RoomPlays(base, room) ? RoomNumber(base, room) : 1; }

void NewRoom(uint8_t* base, uint32_t room) {
  // (also with no such level installed: the last room's row, a co-op chapter's, stayed until the host left the team's page, and a
  // guest was told of a different version of that stage)
  // Co-op likewise: a guest who joins hears of this position (sub_8247CB18), and the game sets it only at Finalize Team (sub_8240B700), to the
  // same value. Until then it was the last team's level
  std::lock_guard<std::mutex> lock(g_mu);
  const List l = Stages(base);
  const int at = RowOf(base, l, RoomNumber(base, room));
  const bool plays = at > 0 && (port::L8(base, room + kRoomCoop) || PlaysLocked(base, l, static_cast<uint32_t>(at)));
  port::S32(base, room + kRoomRow, plays ? static_cast<uint32_t>(at) : 0);
}

void RoomIs(uint8_t* base, uint32_t room, uint32_t row) {
  if (port::L8(base, room + kRoomCoop) || !Any(base)) return;
  std::lock_guard<std::mutex> lock(g_mu);
  const List l = Stages(base);
  chars::PutWideByte(base, room + kRoomNumber, PlaysLocked(base, l, row) ? NumberAt(base, l, row) : 1, chars::Narrow::kChapter);
}

bool Chose(uint8_t* base, uint32_t row) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_read = true;  // (the player's own choice is newer than the old one)
  const List l = Stages(base);
  const bool plays = row && PlaysLocked(base, l, row);
  g_choice = plays ? NameAt(base, l.begin, row) : std::string();
  return plays;
}

void ResetForTest(const std::string* old_choice) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_test_on = old_choice != nullptr;
  g_test = old_choice ? *old_choice : std::string();
  g_read = false;
  g_choice.clear();
  g_logged.clear();
  g_plays.clear();
}

}  // namespace hod::survivalarena
