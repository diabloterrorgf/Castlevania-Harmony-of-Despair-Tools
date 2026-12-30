// The Enchanted row's icons and the equipment list's labels per character (the vendored cardicon.h: menu_icons.txt,
// menu_labels.txt) with any number of mod characters named by UUID (T-recomp-fork-chars-unlimited-table). No game, no
// exe code: the hub and the log are stand-ins.
//   - 400 characters' icon rows and 800 labels are read, each found by its character's run id, none for another id;
//   - a UUID in upper case is its character; a character not installed (no run id) matches nobody;
//   - a seat number row keeps working; two different rows for one character, or a frame past the sprite's, turn the kind
//     off with the reason in the log and leave no row behind.
#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#include <atomic>
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <utility>
#include <vector>

#define HOD_FORK_HOST 1
#define HOD_CTX_F0 0x160   // (offsetof(PPCContext, f0): the register file is not read here)
#include "../behaviour/bh_charuuid.h"

static uint64_t& reg(void* ctx, int n) { return ((uint64_t*)ctx)[n]; }
static std::string g_last_log;
static void logf(const char* f, ...) {
  char t[600];
  va_list a;
  va_start(a, f);
  vsnprintf(t, sizeof t, f, a);
  va_end(a);
  g_last_log = t;
}
static std::map<std::string, std::string> g_files;
namespace hub {
using Fn = void (*)(void* ctx, uint8_t* base);
struct Next {
  Fn fn;
  void operator()(void* c, uint8_t* b) const { fn(c, b); }
};
static int kind_text(const char* file, std::string& out) {
  auto it = g_files.find(file);
  return it == g_files.end() ? 0 : (out = it->second, 1);
}
static bool named(const char*) { return true; }
// The game behind the list header's hook: blocks at kBlocks, its context, its text of an id, the widget's set-text
constexpr uint32_t kBlocks = 0x50000, kGame = 0x51000, kSetText = 0x82000100;
static std::map<uint32_t, std::string> g_texts;
static std::string g_shown;
static uint32_t block(const char* id, uint32_t, void*, uint8_t*) { return !strcmp(id, "menu-headers") ? kBlocks + 0x400 : kBlocks; }
static bool call(void*, uint8_t* b, uint32_t fn, const uint64_t* a, int n, uint64_t* r3 = nullptr, const double* = nullptr,
                 double* = nullptr) {
  if (fn == 0x82223348) return *r3 = kGame, true;
  if (fn == 0x823DC188 && n == 3) {
    auto t = g_texts.find((uint32_t)a[2]);
    if (t != g_texts.end()) snprintf((char*)b + a[0], (size_t)a[1], "%s", t->second.c_str());
    return *r3 = t != g_texts.end(), true;
  }
  if (fn == kSetText && n == 3) return g_shown = (const char*)b + a[1], true;
  return false;
}
static std::wstring data_path(const char*) { return L""; }
}  // namespace hub
#include "../behaviour/proxy/hodproxy/hubcore.h"
#include "../behaviour/proxy/hodproxy/gamecore.h"
#include "../behaviour/proxy/hodproxy/cardicon.h"

static int g_fail;
#define CHECK(c)                                                                                              \
  do {                                                                                                        \
    if (!(c)) g_fail++, printf("FAIL line %d: %s (log: %s)\n", __LINE__, #c, g_last_log.c_str());             \
  } while (0)

static uint32_t g_now;
static uint32_t Now(uint8_t*) { return g_now; }
// What the equipment list shows as its header at a display slot, for the character `id`
static std::string Shown(uint8_t* b, uint32_t id, uint32_t ds) {
  constexpr uint32_t kScreen = 0x52000, kWidget = 0x53000, kHolder = 0x53100, kText = 0x53200, kTable = 0x53300;
  uint64_t regs[64] = {};
  auto put = [&](uint32_t at, uint32_t v) { v = _byteswap_ulong(v), memcpy(b + at, &v, 4); };
  put(kScreen + 348, ds), put(kScreen + 184, kWidget), put(kWidget + 0x10, kHolder), put(kHolder, kText), put(kText, kTable);
  put(kTable + 8, hub::kSetText);
  regs[3] = kScreen, g_now = id, hub::g_shown = "(the game's)";
  cardicon::g_labels_ok = !cardicon::g_labels.empty();
  cardicon::list_header(hub::Next{[](void*, uint8_t*) {}}, regs, b);
  return hub::g_shown;
}

static std::map<std::string, int> g_runs;
static int RunOfUuid(const char* u) {
  auto it = g_runs.find(u);
  return it == g_runs.end() ? -1 : it->second;
}
static std::string Uuid(int i, bool upper = false) {
  char t[40];
  snprintf(t, sizeof t, upper ? "%08X-ABCD-4000-8000-%012X" : "%08x-abcd-4000-8000-%012x", i * 7 + 1, i);
  return t;
}
static const cardicon::Icon* IconOf(uint32_t id) {
  for (const auto& r : cardicon::g_icons)
    if (cardicon::row_is(r, id)) return &r;
  return nullptr;
}
static std::string LabelOf(uint32_t id, int slot) {
  for (const auto& r : cardicon::g_labels)
    if (r.slot == slot && cardicon::row_is(r, id)) return r.text;
  return "";
}

int main() {
  bhfork::g_run_of_uuid = &RunOfUuid;
  constexpr int kMods = 400;
  std::string icons = "kinds 1\nicon enchanted 2 5 6 dana.familiars\n", labels = "kinds 1\n";
  for (int i = 0; i < kMods; ++i) {
    if (i != 7) g_runs[Uuid(i)] = 0x120 + i;   // (character 7 is not installed)
    const std::string n = std::to_string(i), u = Uuid(i, i % 2 == 1);
    icons += "icon enchanted " + u + " " + std::to_string(100 + i) + " " + std::to_string(600 + i) + " mod.m" + n + "\n";
    labels += "label rb " + u + " mod.m" + n + " Skill " + n + "\nlabel enchanted " + u + " mod.m" + n + " Soul " + n + "\n";
  }
  g_files["menu_icons.txt"] = icons;
  g_files["menu_labels.txt"] = labels;
  cardicon::read_menu_icons(1000);
  CHECK(cardicon::g_icons.size() == kMods + 1);
  cardicon::read_menu_labels();
  CHECK(cardicon::g_labels.size() == 2 * kMods);
  for (int i = 0; i < kMods; ++i) {
    const cardicon::Icon* r = IconOf(0x120 + i);
    const std::string n = std::to_string(i);
    if (i == 7) {
      CHECK(!r && LabelOf(0x120 + i, 0).empty());
      continue;
    }
    CHECK(r && r->frame == uint32_t(100 + i) && r->dim == uint32_t(600 + i));
    CHECK(LabelOf(0x120 + i, 0) == "Skill " + n && LabelOf(0x120 + i, 1) == "Soul " + n);
  }
  CHECK(IconOf(2) && IconOf(2)->frame == 5);
  CHECK(!IconOf(1) && !IconOf(12) && !IconOf(0x120 + kMods) && !IconOf(0x20));   // (0x20: a run id's narrow byte)

  cardicon::g_icons.clear();
  g_files["menu_icons.txt"] = icons + "icon enchanted " + Uuid(3) + " 1 2 mod.other\n";
  cardicon::read_menu_icons(1000);
  CHECK(cardicon::g_icons.empty() && g_last_log.find("two different rows for one character") != std::string::npos);
  g_files["menu_icons.txt"] = icons;
  cardicon::read_menu_icons(700);
  CHECK(cardicon::g_icons.empty() && g_last_log.find("are not in data/opd/menu/p_ui_equip0.opd") != std::string::npos);
  g_files["menu_labels.txt"] = labels + "label rb " + Uuid(3) + " mod.other Else\n";
  cardicon::read_menu_labels();
  CHECK(cardicon::g_labels.empty() && g_last_log.find("two different labels") != std::string::npos);

  // "kinds 2": a header of any slot by its text's id, beside the label rows
  g_files["menu_labels.txt"] = "kinds 2\nlabel rb " + Uuid(3) + " mod.m3 Card\nheader 13 " + Uuid(3) + " mod.m3 fffe0012\nheader 2 " +
                               Uuid(4) + " mod.m4 fffe0013\nheader 0 2 mod.m4 fffe0014\nheader 13 " + Uuid(3) + " mod.x fffe0012\n";
  cardicon::read_menu_labels();
  auto id_of = [](uint32_t id, int ds) -> uint32_t {
    for (const auto& r : cardicon::g_labels)
      if (r.slot == ds - 2 && cardicon::row_is(r, id)) return r.text_id;
    return 1;
  };
  CHECK(cardicon::g_labels.size() == 4 && LabelOf(0x123, 0) == "Card" && id_of(0x123, 2) == 0);
  CHECK(id_of(0x123, 3) == 0xFFFE0012u && id_of(0x124, 8) == 0xFFFE0013u && id_of(2, 0) == 0xFFFE0014u);   // (row 3 the enchanted slot, 8 the head)
  constexpr uint8_t kSlotOfRow[15] = {0, 1, 12, 13, 8, 9, 10, 11, 2, 3, 5, 4, 6, 7, 14};   // [code] the game's table 821D3C80
  for (int row = 0; row < 15; ++row) CHECK(cardicon::kRowOfSlot[kSlotOfRow[row]] == row);
  auto* guest = (uint8_t*)VirtualAlloc(nullptr, 1ull << 32, MEM_RESERVE, PAGE_NOACCESS);
  CHECK(guest && VirtualAlloc(guest + 0x50000, 0x10000, MEM_COMMIT, PAGE_READWRITE));
  bhfork::g_current = &Now;
  hub::g_texts = {{0xFFFE0012u, std::string(300, 'x')}, {0xFFFE0013u, "\xE5\xB8\xBD\xE5\xAD\x90"}};
  CHECK(Shown(guest, 0x123, 2) == "Card" && Shown(guest, 0x123, 3) == std::string(255, 'x'));
  CHECK(Shown(guest, 0x124, 8) == "\xE5\xB8\xBD\xE5\xAD\x90" && Shown(guest, 0x124, 9) == "(the game's)");
  CHECK(Shown(guest, 2, 0) == "(the game's)" && Shown(guest, 5, 2) == "(the game's)" && Shown(guest, 0x123, 15) == "(the game's)");   // (no such text; no row)
  const std::string head = "kinds 2\nheader ", tail = " " + Uuid(3) + " mod.m3 ";
  for (const std::string& bad : {"kinds 1\nheader 13" + tail + "fffe0012\n", head + "15" + tail + "fffe0012\n", head + "13" + tail + "0\n",
                                 head + "13" + tail + "fffe0012 x\n", head + "13 9 mod.m3 fffe0012\n",
                                 head + "13" + tail + "fffe0012\nheader 13" + tail + "fffe0013\n",
                                 head + "12" + tail + "fffe0012\nlabel rb" + tail + "Card\n"}) {
    g_files["menu_labels.txt"] = bad;
    cardicon::read_menu_labels();
    CHECK(cardicon::g_labels.empty() && g_last_log.find("menu_labels off") != std::string::npos);
  }

  if (g_fail) return 1;
  printf("test_cardicon: PASS\n");
  return 0;
}
