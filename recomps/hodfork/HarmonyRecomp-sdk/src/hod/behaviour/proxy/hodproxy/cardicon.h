// cardicon.h: the Enchanted row's icon per character: the engine kind menu_icons (spec v0.28 A, D, F; plan §2.3; hub
// feature "menu-icons", named by the Mod Loader when the merged table has rows) and the older "card-icon" feature (its
// settings file was the compiled Nathan's last; left out with him by -DHOD_RETIRED_NATHAN: the release proxy from the
// release after 0.5.5, whose host Nathan names his icon as a menu_icons row). Ported from DanaCrysalis's CVHDmods
// core/runtime/equip_card_icon.cpp (with Dana's permission; the user chose Dana's own card drawing over Soma's icon,
// FAMILIARS_PORT Q6). Hub builds (-DHOD_FEATURE_HUB=1) only. The drawings themselves are data: frames the Mod Loader
// appends to data/opd/menu/p_ui_equip0.opd.
//
// How the game draws the icon column: five small functions (823E6958, 823EA810, 823ED418, 823F46A8, 823F47C8), one
// per equipment screen, loop over the display slots (0 X, 1 Y, 2 RB, 3 Enchanted, 4 B, 5-7 Up/Right/Down+B, 8-14
// armour) and ask 823E0410(slot, dim) for p_ui_equip0's frame. Slot 3 answers frame 14 (65 dimmed), but each loop draws
// slot 3 only while a byte of its screen object is set, and every screen sets that byte to "the current character is
// Soma" when it opens (so it is never changed for good). For a listed character: the byte is set only while the column
// draws, and slot 3 answers that character's frames. Everyone else: native.
//
// The Enchanted row's name: two of those screens' draw functions (823E5950, whose column is 823E6958; 823ECAE0, whose
// column is 823ED418) also show the screen's slot-3 name text only while that byte is set (823E5950: widget +116, the
// name 823E60C8 writes for slot 13; 823ECAE0: widget +112, the name 823ED0A0 writes for slot 13). With the byte set
// only around the column, a listed character's card icon drew but its name stayed blank there (seen in the game on
// the Defensive Gear page's right-hand column; the third screen's draw, 823F36F8, shows every name widget). Both
// draws now take the same hook: the byte is set while the whole draw runs (its column's own hook nests inside it).
//
// The table (read once at boot; a character listed by both sources takes the kind's row, with a warning):
//   menu-icons: <HOD_FEATURE_DATA>\kinds\menu_icons.txt (kinds.py): "kinds 1", then
//               "icon enchanted <character> <frame> <dim_frame> <mod id>" (characters 2, 12-15; 1 Soma refused)
//   card-icon:  <HOD_FEATURE_DATA>\card-icon\card-icon.txt (the glyphs.h format, decimal), read when card-icon is named
//               (or menu-icons is not, as before):
//     card_frame        the card icon's frame in p_ui_equip0.opd (Dana: 180)           required, 1..65535 whole
//     card_dim_frame    its dimmed frame (Dana: 181)                                   required, 1..65535 whole
//     character_1 .. character_5   the characters whose Enchanted row shows it: 2 Alucard (Familiars), 12 Nathan (his
//                       character_id), 13-15 another seat's card character; 0 none (1, Soma: ignored); any subset of
//                       the five keys (older Mod Loaders write only the first two)              0..31 whole, default 0
// Every frame is checked against the frame count of the p_ui_equip0.opd the game will open; a bad kind file or a frame
// outside it turns that source off (one log line).
//
// The engine kind menu_labels (hub feature "menu-icons" too; kinds.py): the equipment list's header per character.
//   <HOD_FEATURE_DATA>\kinds\menu_labels.txt: "kinds 1", then "label <slot> <character> <mod id> <text>" (slot rb or
//   enchanted; characters 2, 12-15; text: the rest of the line, 1-24 bytes 0x20-0x7E). The list's header is set once by
//   823EAC40 (r3 the list screen; at the list's open, 823E8100, and at each LB/RB page turn, 823E8500): it picks text
//   0x100000 + n by the screen's display slot +348 (2 RB: 224 "Personal Skill"; 3 Enchanted: 25 "Enchantment Soul") and
//   sets it on the header widget +184 through the widget's own set-text (vtable entry 2 of *(*(widget + 0x10)), as the
//   Martial Arts rows in features.h). For a listed character, after the game's function, that call is made again with
//   the label (in a hub block of its own, one 32-byte row per slot: the widget may keep the pointer). Everyone else, and
//   the other slots: native.
//   OpenHoD ("slot-headers"): the file may begin with "kinds 2" and then has rows "header <slot number 0-14> <character>
//   <mod id> <text id: 8 hex digits>" too: any slot of the equipment list, and a text of any length in the player's language
//   (a mod's text key, src/hod/textkeys.h), read by the game's own 823DC188 (buffer, size, id).
#pragma once

#include <atomic>
#include <vector>

#include "hubcore.h"
#include "gamecore.h"   // (the settings reader, the guest helpers: audit A1)

namespace cardicon {

using hubcore::rd8;
using hubcore::wr8;

constexpr uint32_t kFnGame = 0x82223348, kCharacterOffset = 0xFC1, kEnchantedSlot = 3;
constexpr int kChars = 5;   // (Alucard + the four character seats)
const char* const kKeys[] = {"card_frame", "card_dim_frame", "character_1", "character_2", "character_3",
                             "character_4", "character_5"};
#ifdef HOD_FORK_HOST
// OpenHoD: a row may name a mod character by its UUID ("icon enchanted <uuid> <frame> <dim_frame> <mod id>", "label <slot>
// <uuid> <mod id> <text>"): its character id is a run id, which no file can know. Any number of rows (the file: 1 MB)
struct Icon { uint32_t character, frame, dim; char uuid[37]; };
#else
struct Icon { uint32_t character, frame, dim; };
#endif
static gc::Settings g_set;
static SRWLOCK g_set_lock = SRWLOCK_INIT;
static uint32_t g_frame, g_dim, g_char[kChars];   // (card-icon.txt's values)
static std::vector<Icon> g_icons;   // (the merged table: immutable once g_ok is set)
// menu_labels: the list header per (slot, character)
constexpr int kLabelSlots = 2, kLabelBytes = 24;
constexpr uint32_t kListSlot = 348, kListHeader = 184, kLabelSlot0 = 2;   // (display slots 2 RB, 3 Enchanted)
const char* const kLabelSlotNames[kLabelSlots] = {"rb", "enchanted"};
#ifdef HOD_FORK_HOST
// (slot: the list's display slot - kLabelSlot0, so 0 and 1 for the label rows' two; text_id: a header row's, 0 a label row)
struct Label { uint32_t character; int slot; char text[kLabelBytes + 1]; char uuid[37]; uint32_t text_id; };
// The display slot (the list screen's row, 823EAC40's table at 821D3C80 the other way round) of each equipment slot
constexpr int kEquipSlots = 15;
constexpr uint8_t kRowOfSlot[kEquipSlots] = {0, 1, 8, 9, 11, 10, 12, 13, 4, 5, 6, 7, 2, 3, 14};
constexpr uint32_t kFnText = 0x823DC188, kHeaderBytes = 256;
#else
struct Label { uint32_t character; int slot; char text[kLabelBytes + 1]; };
#endif
static std::vector<Label> g_labels;   // (immutable once g_labels_ok is set)
static std::atomic<bool> g_labels_ok;
// The Mod Loader looks for this text in the DLL before it writes menu_labels.txt (kinds.LABELS_MARK); it is logged too
static const char kLabelsMark[] = "hodlabels 1";
static std::atomic<bool> g_ok;   // (set last, after the values)

static uint32_t menu_frames() {   // the frame count of the menu sprite the game will open (0: not found)
  std::wstring host;
  bool have = false;
#ifdef HOD_FEATURE_REDIRECTS
  have = redirects::game_file("data/opd/menu/p_ui_equip0.opd", host);
#endif
  return have ? gc::opd_frames(host) : 0;
}
static bool icon_character(uint32_t c) { return c == 2 || (c >= 12 && c <= 15); }
// A row's character token into r.character (OpenHoD: or r.uuid, character 0); false: neither
template <class Row> static bool row_character(const char* s, Row& r) {
#ifdef HOD_FORK_HOST
  if (bhfork::uuid_text(s, strlen(s), r.uuid)) return r.character = 0, true;
  r.uuid[0] = 0;
#endif
  int used = 0;
  unsigned c = 0;
  if (sscanf(s, "%u%n", &c, &used) != 1 || s[used] || !icon_character(c)) return false;
  return r.character = c, true;
}
template <class Row> static bool same_character(const Row& a, const Row& b) {
#ifdef HOD_FORK_HOST
  if (strcmp(a.uuid, b.uuid)) return false;
#endif
  return a.character == b.character;
}
// Whether row r is character id's (id: the current character)
template <class Row> static bool row_is(const Row& r, uint32_t id) {
#ifdef HOD_FORK_HOST
  if (r.uuid[0]) return bhfork::g_run_of_uuid && bhfork::g_run_of_uuid(r.uuid) == (int)id;
#endif
  return r.character == id;
}
// The current character's id: the game context's byte +0xFC1 (OpenHoD: the kept id, which may not fit the byte)
static uint32_t current_id(uint8_t* b, uint32_t game) {
#ifdef HOD_FORK_HOST
  if (bhfork::g_current) return bhfork::g_current(b);
#endif
  return rd8(b, game + kCharacterOffset);
}

// menu_icons.txt -> rows (false with the reason; nothing added)
static bool parse_icons(const std::string& text, std::vector<Icon>& out, std::string& mods, char* why, size_t whyn) {
  out.clear();
  size_t pos = 0;
  int line_no = 0;
  while (pos < text.size()) {
    size_t e = text.find('\n', pos);
    std::string ln = text.substr(pos, (e == std::string::npos ? text.size() : e) - pos);
    pos = e == std::string::npos ? text.size() : e + 1;
    line_no++;
    if (!ln.empty() && ln.back() == '\r') ln.pop_back();
    auto fail = [&](const char* w) { return snprintf(why, whyn, "line %d: %s", line_no, w), out.clear(), false; };
    if (line_no == 1) {
      if (ln != "kinds 1") return fail("the file does not start with \"kinds 1\"");
      continue;
    }
    if (ln.find_first_not_of(' ') == std::string::npos) continue;
    char a[16], slot[32], mod[80], c[40];
    unsigned f = 0, d = 0;
    int used = 0;
    if (sscanf(ln.c_str(), "%15s %31s %39s %u %u %79s %n", a, slot, c, &f, &d, mod, &used) != 6 || strcmp(a, "icon") ||
        (size_t)used != ln.size())
      return fail("not \"icon <slot> <character> <frame> <dim_frame> <mod>\"");
    if (strcmp(slot, "enchanted")) return fail("an unknown slot (v1: enchanted)");
    Icon row{};
    if (!row_character(c, row)) return fail("a character outside 2, 12-15");
    if (!f || !d || f > 65535 || d > 65535) return fail("a frame outside 1-65535");
    bool dup = false;
    for (const Icon& o : out)
      if (same_character(o, row)) {
        if (o.frame != f || o.dim != d) return fail("two different rows for one character");
        dup = true;
      }
    if (dup) continue;
    row.frame = f, row.dim = d;
    out.push_back(row);
    if (mods.find(mod) == std::string::npos) mods += (mods.empty() ? "" : ", ") + std::string(mod);
  }
  if (out.empty()) return snprintf(why, whyn, "the file has no icon rows"), false;
  return true;
}

static void read_menu_icons(uint32_t frames) {
  std::string text, mods;
  char why[200];
  std::vector<Icon> rows;
  int r = hub::kind_text("menu_icons.txt", text);
  if (r == 0) return logf("kinds: menu_icons off (no menu_icons.txt)");
  if (r < 0) return logf("kinds: menu_icons off (menu_icons.txt can't be read or is over 1 MB)");
  if (!parse_icons(text, rows, mods, why, sizeof why)) return logf("kinds: menu_icons off (menu_icons.txt %s)", why);
  for (const Icon& row : rows)
    if (!frames || row.frame >= frames || row.dim >= frames)
      return logf("kinds: menu_icons off (frames %u/%u are not in data/opd/menu/p_ui_equip0.opd (%u frames))",
                  (unsigned)row.frame, (unsigned)row.dim, (unsigned)frames);
  g_icons = std::move(rows);
  if (mods.size() > 200) mods = mods.substr(0, 197) + "...";
  logf("kinds: menu_icons on (%d icons from %s)", (int)g_icons.size(), mods.c_str());
}

// menu_labels.txt -> rows (false with the reason; nothing added)
static bool parse_labels(const std::string& text, std::vector<Label>& out, std::string& mods, char* why, size_t whyn) {
  out.clear();
  size_t pos = 0;
  int line_no = 0;
#ifdef HOD_FORK_HOST
  bool headers = false;   // ("kinds 2")
#endif
  while (pos < text.size()) {
    size_t e = text.find('\n', pos);
    std::string ln = text.substr(pos, (e == std::string::npos ? text.size() : e) - pos);
    pos = e == std::string::npos ? text.size() : e + 1;
    line_no++;
    if (!ln.empty() && ln.back() == '\r') ln.pop_back();
    auto fail = [&](const char* w) { return snprintf(why, whyn, "line %d: %s", line_no, w), out.clear(), false; };
    if (line_no == 1) {
#ifdef HOD_FORK_HOST
      if ((headers = ln == "kinds 2")) continue;
#endif
      if (ln != "kinds 1") return fail("the file does not start with \"kinds 1\"");
      continue;
    }
    if (ln.find_first_not_of(' ') == std::string::npos) continue;
    char a[16], slot[32], mod[80], c[40];
    int used = 0;
#ifdef HOD_FORK_HOST
    unsigned n = 0, id = 0;
    if (headers && sscanf(ln.c_str(), "header %u %39s %79s %8x%n", &n, c, mod, &id, &used) == 4) {
      Label row{};
      if (n >= (unsigned)kEquipSlots || !id || used != (int)ln.size()) return fail("not \"header <0-14> <character> <mod> <text id>\"");
      if (!row_character(c, row)) return fail("a character outside 2, 12-15");
      row.slot = (int)kRowOfSlot[n] - (int)kLabelSlot0, row.text_id = id;
      bool dup = false;
      for (const Label& o : out)
        if (same_character(o, row) && o.slot == row.slot) {
          if (o.text_id != id) return fail("two different labels for one slot and character");
          dup = true;
        }
      if (dup) continue;
      out.push_back(row);
      if (mods.find(mod) == std::string::npos) mods += (mods.empty() ? "" : ", ") + std::string(mod);
      continue;
    }
    used = 0;
#endif
    if (sscanf(ln.c_str(), "%15s %31s %39s %79s %n", a, slot, c, mod, &used) != 4 || strcmp(a, "label"))
      return fail("not \"label <slot> <character> <mod> <text>\"");
    int s = -1;
    for (int i = 0; i < kLabelSlots; i++)
      if (!strcmp(slot, kLabelSlotNames[i])) s = i;
    if (s < 0) return fail("an unknown slot (v1: rb, enchanted)");
    Label row{};
    if (!row_character(c, row)) return fail("a character outside 2, 12-15");
    std::string t = ln.substr((size_t)used);
    if (t.empty() || t.size() > (size_t)kLabelBytes || t.front() == ' ' || t.back() == ' ') return fail("a text of 1-24 bytes");
    for (char ch : t)
      if ((uint8_t)ch < 0x20 || (uint8_t)ch > 0x7E) return fail("a text byte outside 0x20-0x7E");
    bool dup = false;
    for (const Label& o : out)
      if (same_character(o, row) && o.slot == s) {
        if (t != o.text) return fail("two different labels for one slot and character");
        dup = true;
      }
    if (dup) continue;
    row.slot = s;
    memcpy(row.text, t.c_str(), t.size() + 1);
    out.push_back(row);
    if (mods.find(mod) == std::string::npos) mods += (mods.empty() ? "" : ", ") + std::string(mod);
  }
  return true;   // (no rows: nothing to show, not an error)
}

static void read_menu_labels() {
  std::string text, mods;
  char why[200];
  int r = hub::kind_text("menu_labels.txt", text);
  if (r == 0) return;   // (no labels in this start: nothing to say)
  if (r < 0) return logf("kinds: menu_labels off (menu_labels.txt can't be read or is over 1 MB)");
  if (!parse_labels(text, g_labels, mods, why, sizeof why)) {
    g_labels.clear();
    return logf("kinds: menu_labels off (menu_labels.txt %s)", why);
  }
  if (mods.size() > 200) mods = mods.substr(0, 197) + "...";
  if (!g_labels.empty())
    logf("kinds: menu_labels on (%d labels from %s; %s)", (int)g_labels.size(), mods.c_str(), kLabelsMark);
}

#ifndef HOD_RETIRED_NATHAN
static void read_card_icon(uint32_t frames) {
  const char* id = "card-icon";
  const gc::Settings& s = g_set;
  if (!(gc::read_settings(id, kKeys, 2 + kChars, g_set) && gc::need(id, s, kKeys, 0, 1, 65535, true) &&
        gc::need(id, s, kKeys, 1, 1, 65535, true)))
    return;
  g_frame = (uint32_t)s.v[0];
  g_dim = (uint32_t)s.v[1];
  bool any = false;
  for (int i = 0; i < kChars; i++) {
    uint32_t& c = g_char[i] = (uint32_t)gc::opt(id, s, kKeys, 2 + i, 0, 31, 0, true);
    if (c == 1) logf("card-icon: character 1 is Soma, whose Enchanted row is his own: ignored"), c = 0;
    any = any || c;
  }
  if (!any) return logf("card-icon: no card character (character_1 .. character_5 all 0): the feature does nothing");
  // (the frames must be in the menu sprite the game will open: the Mod Loader's appended ones)
  if (!frames || g_frame >= frames || g_dim >= frames)
    return logf("card-icon: frames %u/%u are not in data/opd/menu/p_ui_equip0.opd (%u frames): the feature does nothing",
                (unsigned)g_frame, (unsigned)g_dim, (unsigned)frames);
  logf("card-icon: frames %u/%u for characters %u, %u, %u, %u, %u", (unsigned)g_frame, (unsigned)g_dim,
       (unsigned)g_char[0], (unsigned)g_char[1], (unsigned)g_char[2], (unsigned)g_char[3], (unsigned)g_char[4]);
  g_set.ok = true;
  for (int i = 0; i < kChars; i++) {
    if (!g_char[i]) continue;
    bool have = false;
    for (const Icon& o : g_icons)
      if (o.character == g_char[i]) {
        have = true;
        if (o.frame != g_frame || o.dim != g_dim)
          logf("kinds: warning: menu_icons: character %u is in menu_icons.txt and card-icon.txt: the kind's frames %u/%u "
               "are used", (unsigned)g_char[i], (unsigned)o.frame, (unsigned)o.dim);
      }
    if (!have) g_icons.push_back(Icon{g_char[i], g_frame, g_dim});
  }
}
#endif  // HOD_RETIRED_NATHAN

static bool ready() {
  AcquireSRWLockExclusive(&g_set_lock);
  if (!g_set.loaded) {
    g_set.loaded = true;
    g_icons.clear();
    g_labels.clear();
    bool menu = hub::named("menu-icons");
    uint32_t frames = menu_frames();
    if (menu) read_menu_icons(frames);
    if (menu) read_menu_labels();
#ifndef HOD_RETIRED_NATHAN
    if (!menu || hub::named("card-icon")) read_card_icon(frames);
#endif
    g_labels_ok = !g_labels.empty();
    g_ok = !g_icons.empty();
  }
  bool ok = g_ok.load();
  ReleaseSRWLockExclusive(&g_set_lock);
  return ok;
}
// hub Spec::when of all six hooks (of both features): the table read at boot; nothing to show: no hook at all
static bool boot_settings() { return ready(); }
// Spec::when of the list header hook: menu_labels has rows
static bool boot_labels() {
  ready();
  return g_labels_ok.load();
}

// the current character's (the game context's byte +0xFC1) row, or null
static const Icon* card_character(void* ctx, uint8_t* b) {
  if (!g_ok.load(std::memory_order_acquire)) return nullptr;
  uint64_t a[1] = {0}, game = 0;
  if (!hub::call(ctx, b, kFnGame, a, 1, &game) || !(uint32_t)game) return nullptr;
  uint32_t id = current_id(b, (uint32_t)game);
  if (!id) return nullptr;
  for (const Icon& o : g_icons)
    if (row_is(o, id)) return &o;
  return nullptr;
}

// 823E0410 (display slot r3, dim r4) -> p_ui_equip0's frame in r3: slot 3 of a listed character answers its frames
static void slot_frame(const hub::Next& next, void* ctx, uint8_t* b) {
  const Icon* ic = (uint32_t)reg(ctx, 3) == kEnchantedSlot ? card_character(ctx, b) : nullptr;
  if (ic) {
    reg(ctx, 3) = (uint32_t)reg(ctx, 4) ? ic->dim : ic->frame;
    return;   // (the game's function does not run: its answer is the character's frame)
  }
  next(ctx, b);
}
// an icon column (screen r3): its "Soma" byte set only while it draws, for a listed character
static void column(const hub::Next& next, void* ctx, uint8_t* b, uint32_t flag) {
  uint32_t screen = (uint32_t)reg(ctx, 3);
  if (!screen || !card_character(ctx, b)) return next(ctx, b);
  uint8_t old = rd8(b, screen + flag);
  wr8(b, screen + flag, 1);
  next(ctx, b);
  wr8(b, screen + flag, old);
}
static void column_216(const hub::Next& next, void* ctx, uint8_t* b) { column(next, ctx, b, 216); }
static void column_456(const hub::Next& next, void* ctx, uint8_t* b) { column(next, ctx, b, 456); }
static void column_224(const hub::Next& next, void* ctx, uint8_t* b) { column(next, ctx, b, 224); }
// a screen's draw (screen r3) that shows the Enchanted name only while the byte is set: the same scope as a column
static void name_216(const hub::Next& next, void* ctx, uint8_t* b) { column(next, ctx, b, 216); }

// 823EAC40 (the list screen r3): its header, then a listed character's label for display slot 2 / 3
static void list_header(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t screen = (uint32_t)reg(ctx, 3);
  next(ctx, b);
  if (!screen || !g_labels_ok.load(std::memory_order_acquire) || !hubcore::block_ok(b, screen + kListSlot, 4)) return;
  uint32_t ds = gc::rd(b, screen + kListSlot);
#ifdef HOD_FORK_HOST
  if (ds >= (uint32_t)kEquipSlots) return;
#else
  if (ds < kLabelSlot0 || ds >= kLabelSlot0 + kLabelSlots) return;
#endif
  int slot = (int)ds - (int)kLabelSlot0;
  uint64_t a[1] = {0}, game = 0;
  if (!hub::call(ctx, b, kFnGame, a, 1, &game) || !(uint32_t)game) return;
  uint32_t id = current_id(b, (uint32_t)game);
  const Label* l = nullptr;
  for (const Label& o : g_labels)
    if (o.slot == slot && row_is(o, id)) {
      l = &o;
      break;
    }
  if (!l) return;
  uint32_t at = 0;
#ifdef HOD_FORK_HOST
  if (l->text_id) {   // (one list is open at a time: one buffer. A text the game doesn't have leaves its own header)
    uint64_t ask[3] = {hub::block("menu-headers", kHeaderBytes, ctx, b), kHeaderBytes, l->text_id}, got = 0;
    if (!ask[0]) return;
    wr8(b, (uint32_t)ask[0], 0);
    if (!hub::call(ctx, b, kFnText, ask, 3, &got) || !rd8(b, (uint32_t)ask[0])) return;
    at = (uint32_t)ask[0];
  }
#endif
  if (!at) {
    uint32_t s = hub::block("menu-labels", 32 * kLabelSlots, ctx, b);
    if (!s) return;
    at = s + 32u * (uint32_t)slot;
    for (int i = 0; i <= kLabelBytes; i++) {
      wr8(b, at + i, (uint8_t)l->text[i]);
      if (!l->text[i]) break;
    }
  }
  uint32_t widget = hubcore::block_ok(b, screen + kListHeader, 4) ? gc::rd(b, screen + kListHeader) : 0;
  uint32_t holder = widget && hubcore::block_ok(b, widget + 0x10, 4) ? gc::rd(b, widget + 0x10) : 0;
  uint32_t label = holder && hubcore::block_ok(b, holder, 4) ? gc::rd(b, holder) : 0;
  uint32_t vt = label && hubcore::block_ok(b, label, 4) ? gc::rd(b, label) : 0;
  uint32_t fn = vt && hubcore::block_ok(b, vt + 8, 4) ? gc::rd(b, vt + 8) : 0;
  if (!fn) return;
  uint64_t args[3] = {label, at, 1};
  hub::call(ctx, b, fn, args, 3);
}

}  // namespace cardicon
