// hiddenwarp.h: the engine kind gimmick_tags (spec v0.28 A, D, F; plan §2.2): warpMirror options by a tag in the
// mirror's params word 3, merged by the Mod Loader from the mods' `behaviour.gimmick_tags` into
// HOD_FEATURE_DATA\kinds\gimmick_tags.txt. Hub builds (-DHOD_FEATURE_HUB=1) only. Hub feature "gimmick-tags" (named by
// the loader when the merged table has rows). The proxy holds no tags of its own (the old switch "hidden-warp" with
// one mod's three tags is gone: the Mod Loader turns it into this kind). Research: docs/research/GIMMICK_PARAMS.md
// (warpMirror), from the recompiled code (2026-11-29, 2026-11-30).
//
// How the game runs a warpMirror (vtable 821E7908): its parameter reader (slot 18, 823ADF68: r3 the object, r4/r5 its
// spot, r6 the words) reads words 0-2 only (the second end, the mode). Its update (823AE168) checks the player-in-box
// zones while idle (+0xE4 = 2), keeps the end the player is in at +0x1A4 (-1: none) and sends message 0x10C (sender
// word +8 = the mirror's +4) to the player. The player's handler checks that the player can act (82449450) and runs
// 82461BF8 (r3 the message, r4 = 0 for 0x10C): with no prompt up it makes one, 825A0E88 (r4 the text id 0x000C001A,
// group 12 line 26 of the game's text: "Enter mirror"; r5 267; r7 the sender word). RT on the prompt comes back as
// message 0x10D, and the player sends message 521 to the mirror, whose handler (823AF7D0) only sets byte +0x1A8; the
// mirror's step (823AE6C0) then, idle with +0x1A8 set and an end in +0x1A4, starts the warp to the other end. Its draw
// (slot 9, 823AEBF8) draws both ends' pictures on the background layer and writes nothing to the object.
//
// A tag is word 3 (big-endian, 4 printable ASCII characters), which the game never reads (an untagged or unknown tag:
// a normal mirror). Each row's options:
//   draw 0        the draw's handler skips the game's draw
//   touch         when the game would show the prompt for the mirror's own end (+0x1A4 = 0), 82461BF8's handler sets
//                 +0x1A8 itself, as message 521 does, and makes no prompt. The game's own checks still run (the player
//                 can act, the warp's own start check); only the first end ever warps (the second shows nothing)
//   prompt_text   825A0E88's handler swaps the text id (only 0x000C001A with reply 267 from a tagged mirror)
//   switched      (activation "switched"; a file with such a row starts "kinds 2"; ENEMY_GATES.md) the mirror is off
//                 until the gimmick it is linked under sends it on (message 522, byte +20 = 1; the mirror's own handler
//                 823AF7D0 ignores 522): while off it is not drawn, makes no prompt and drops message 521 (the use);
//                 off again on 522 with +20 = 0. Each mirror object starts off when its parameter reader runs (on,
//                 a normal mirror, when the hub left out the message hook: features.h part "switched")
// The parameter reader's handler records the object and its tag row. Every warpMirror runs the parameter reader when it
// is set up, so an object address reused by a later mirror is recorded or cleared again then; one reused by another
// kind of object never reaches the mirror's draw, and the message handlers check the object's vtable.
#pragma once

#include "hubcore.h"

namespace hiddenwarp {

constexpr uint32_t kVtable = 0x821E7908;   // (warpMirror's)
constexpr uint32_t kMirrorText = 0x000C001A, kEnterText = 0x000C001C;   // ("Enter mirror", "Enter")
constexpr uint32_t kPromptReply = 267;   // (825A0E88's r5 for the mirror's prompt)
struct Tag {
  uint32_t value;   // (word 3)
  bool draw, touch, switched;
  uint32_t text;    // (0: the game's own)
  char mod[65];
};
constexpr int kMaxTags = 255;   // (a record keeps row + 1 in a byte)
static Tag g_tags[kMaxTags];   // (immutable once g_ok is set; records hold index + 1)
static int g_ntags;
static bool g_loaded, g_ok;
static SRWLOCK g_boot_lock = SRWLOCK_INIT;
constexpr int kMax = 256;   // (tagged mirrors recorded at once; full: the oldest record gives way, logged once. Records
                            //  of mirrors gone with their stage stay until then: a stage holds a few tagged mirrors)
static uint32_t g_obj[kMax];
static uint8_t g_kind[kMax];   // (the tag row + 1)
static uint8_t g_on[kMax];     // (a switched mirror: its switch sent on)
static int g_n, g_next;
static SRWLOCK g_lock = SRWLOCK_INIT;
static volatile LONG g_full_logged, g_first_logged, g_auto_logged, g_door_logged, g_on_logged;

// Parses gimmick_tags.txt ("kinds 1" or "kinds 2", then "tag warpMirror <tag hex8> <draw 0|1>
// <prompt|touch|switched> <text hex8> <mod>");
// identical rows from two mods are one row; two different rows for one tag refuse the file
static bool parse_tags(const std::string& text, char* why, size_t whyn) {
  g_ntags = 0;
  size_t pos = 0;
  int line_no = 0;
  while (pos < text.size()) {
    size_t e = text.find('\n', pos);
    std::string ln = text.substr(pos, (e == std::string::npos ? text.size() : e) - pos);
    pos = e == std::string::npos ? text.size() : e + 1;
    line_no++;
    if (!ln.empty() && ln.back() == '\r') ln.pop_back();
    char a[16], g[32], act[16], mod[80];
    unsigned tag = 0, text_id = 0;
    int draw = -1, n = 0;
    auto fail = [&](const char* w) { return snprintf(why, whyn, "line %d: %s", line_no, w), g_ntags = 0, false; };
    if (line_no == 1) {
      if (ln != "kinds 1" && ln != "kinds 2") return fail("the file does not start with \"kinds 1\" or \"kinds 2\"");
      continue;
    }
    if (ln.find_first_not_of(' ') == std::string::npos) continue;
    if (sscanf(ln.c_str(), "%15s %31s %8x %d %15s %8x %79s %n", a, g, &tag, &draw, act, &text_id, mod, &n) != 7 ||
        strcmp(a, "tag") || (size_t)n != ln.size())
      return fail("not \"tag <gimmick> <tag> <draw> <activation> <text> <mod>\"");
    if (strcmp(g, "warpMirror")) return fail("an unknown gimmick (v1: warpMirror)");
    bool printable = true;
    for (int k = 0; k < 4; k++) printable = printable && ((tag >> (8 * k)) & 0xFF) >= 0x20 && ((tag >> (8 * k)) & 0xFF) <= 0x7E;
    if (!tag || !printable) return fail("a tag is 4 printable characters");
    if (draw != 0 && draw != 1) return fail("draw is 0 or 1");
    bool touch = !strcmp(act, "touch"), switched = !strcmp(act, "switched");
    if (!touch && !switched && strcmp(act, "prompt")) return fail("activation is prompt, touch or switched");
    Tag t{tag, draw == 1, touch, switched, text_id, {}};
    snprintf(t.mod, sizeof t.mod, "%s", mod);
    bool dup = false;
    for (int i = 0; i < g_ntags; i++)
      if (g_tags[i].value == tag) {
        if (g_tags[i].draw != t.draw || g_tags[i].touch != t.touch || g_tags[i].switched != t.switched ||
            g_tags[i].text != t.text)
          return fail("two different rows for one tag");
        dup = true;
      }
    if (dup) continue;
    if (g_ntags >= kMaxTags) return fail("more than 255 tags");
    g_tags[g_ntags++] = t;
  }
  if (!g_ntags) return snprintf(why, whyn, "the file has no tag rows"), false;
  return true;
}
// The table, once (the hub asks every row's `when` at boot): "gimmick-tags" named -> the kind file decides. False: no
// row is installed.
static bool ready() {
  AcquireSRWLockExclusive(&g_boot_lock);
  if (!g_loaded) {
    g_loaded = true;
    if (hub::named("gimmick-tags")) {
      std::string text;
      char why[200];
      int r = hub::kind_text("gimmick_tags.txt", text);
      if (r == 0) logf("kinds: gimmick_tags off (no gimmick_tags.txt)");
      else if (r < 0) logf("kinds: gimmick_tags off (gimmick_tags.txt can't be read or is over 1 MB)");
      else if (!parse_tags(text, why, sizeof why)) logf("kinds: gimmick_tags off (gimmick_tags.txt %s)", why);
      else {
        std::string mods;
        for (int i = 0; i < g_ntags; i++)
          if (mods.find(g_tags[i].mod) == std::string::npos) mods += (mods.empty() ? "" : ", ") + std::string(g_tags[i].mod);
        if (mods.size() > 200) mods = mods.substr(0, 197) + "...";
        logf("kinds: gimmick_tags on (%d tags from %s)", g_ntags, mods.c_str());
        g_ok = true;
      }
    }
  }
  bool ok = g_ok;
  ReleaseSRWLockExclusive(&g_boot_lock);
  return ok;
}
static bool boot_tags() { return ready(); }   // (hub Spec::when of every row)

static int tag_row(uint32_t w3) {   // (row + 1, 0 none)
  for (int i = 0; i < g_ntags; i++)
    if (g_tags[i].value == w3) return i + 1;
  return 0;
}
static const Tag* tag_of(uint32_t o, bool* on = nullptr) {   // the recorded mirror's row (and switched state), or null
  AcquireSRWLockShared(&g_lock);
  int k = 0;
  for (int i = 0; i < g_n; i++)
    if (g_obj[i] == o) {
      k = g_kind[i];
      if (on) *on = g_on[i] != 0;
      break;
    }
  ReleaseSRWLockShared(&g_lock);
  return k ? &g_tags[k - 1] : nullptr;
}
static void set_on(uint32_t o, bool on) {
  AcquireSRWLockExclusive(&g_lock);
  for (int i = 0; i < g_n; i++)
    if (g_obj[i] == o) g_on[i] = on;
  ReleaseSRWLockExclusive(&g_lock);
}
// a recorded switched mirror, still off, whose +4 is the sender word w (a live warpMirror only)
static bool off_mirror(uint8_t* b, uint32_t w) {
  if (!w) return false;
  AcquireSRWLockShared(&g_lock);
  bool found = false;
  for (int i = 0; i < g_n && !found; i++)
    found = g_kind[i] && g_tags[g_kind[i] - 1].switched && !g_on[i] && hubcore::rd(b, g_obj[i] + 4) == w &&
            hubcore::rd(b, g_obj[i]) == kVtable;
  ReleaseSRWLockShared(&g_lock);
  return found;
}
// the recorded mirror whose +4 is the sender word w (0: none) and whose row passes `want`; a live warpMirror only
template <class F>
static uint32_t mirror_of(uint8_t* b, uint32_t w, F want, const Tag** row = nullptr) {
  if (!w) return 0;
  AcquireSRWLockShared(&g_lock);
  uint32_t o = 0;
  for (int i = 0; i < g_n && !o; i++)
    if (g_kind[i] && want(g_tags[g_kind[i] - 1]) && hubcore::rd(b, g_obj[i] + 4) == w && hubcore::rd(b, g_obj[i]) == kVtable) {
      o = g_obj[i];
      if (row) *row = &g_tags[g_kind[i] - 1];
    }
  ReleaseSRWLockShared(&g_lock);
  return o;
}
static void record(uint32_t o, int k) {
  // (a switched mirror starts off; with the hub's part "switched" off, its message hook is not installed and no switch
  //  could turn it on: it starts on, a normal mirror, B-proxy-feature-id-sharing)
  const uint8_t on0 = hub::part_on("gimmick-tags", "switched") ? 0 : 1;
  AcquireSRWLockExclusive(&g_lock);
  int i = 0;
  while (i < g_n && g_obj[i] != o) i++;
  bool full = false;
  if (i < g_n) {
    if (k) g_kind[i] = (uint8_t)k, g_on[i] = on0;
    else --g_n, g_obj[i] = g_obj[g_n], g_kind[i] = g_kind[g_n], g_on[i] = g_on[g_n];   // (a normal mirror now: off the list)
  } else if (k) {
    if (g_n < kMax) g_obj[g_n] = o, g_kind[g_n] = (uint8_t)k, g_on[g_n] = on0, g_n++;
    else g_obj[g_next] = o, g_kind[g_next] = (uint8_t)k, g_on[g_next] = on0, g_next = (g_next + 1) % kMax, full = true;   // (the oldest first)
  }
  ReleaseSRWLockExclusive(&g_lock);
  if (full && !InterlockedExchange(&g_full_logged, 1))
    logf("gimmick-tags: %d tagged warp mirrors recorded: older records give way to new ones", kMax);
}

// 823ADF68 (warpMirror's parameter reader): the game's reader first, then the object recorded or cleared
static void params(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t o = (uint32_t)reg(ctx, 3), w = (uint32_t)reg(ctx, 6);
  next(ctx, b);
  if (!o || !g_ok) return;
  int k = w ? tag_row(hubcore::rd(b, w + 12)) : 0;
  record(o, k);
  if (k && !InterlockedExchange(&g_first_logged, 1)) logf("gimmick-tags: a tagged warp mirror was set up");
}
// 823AEBF8 (warpMirror's draw): not run for a mirror whose row says draw 0
static void draw(const hub::Next& next, void* ctx, uint8_t* b) {
  bool on = false;
  const Tag* t = tag_of((uint32_t)reg(ctx, 3), &on);
  if (t && (!t->draw || (t->switched && !on))) return;
  next(ctx, b);
}
// 82461BF8 (the player's mirror prompt, r3 the message, r4 = 0 for 0x10C "in the zone"): a touch mirror starts its warp
// instead (its first end only) and shows no prompt
static void prompt(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t m = (uint32_t)reg(ctx, 3);
  if ((reg(ctx, 4) & 0xFF) == 0 && m && (hubcore::rd(b, m + 4) & 0x7FFFFFFF) == 0x10C) {   // (the id's top bit: a flag)
    if (off_mirror(b, hubcore::rd(b, m + 8))) return;   // (a switched mirror still off: no prompt)
    uint32_t o = mirror_of(b, hubcore::rd(b, m + 8), [](const Tag& t) { return t.touch; });
    if (o) {
      if ((int32_t)reg(ctx, 7) < 1 && hubcore::rd(b, o + 0x1A4) == 0 && hubcore::rd(b, o + 0xE4) == 2) {
        // ((int)r7 >= 1: the game makes no prompt either, player +0x94C)
        hubcore::wr8(b, o + 0x1A8, 1);   // (what message 521, RT on the prompt, does)
        if (!InterlockedExchange(&g_auto_logged, 1)) logf("gimmick-tags: a touch warp mirror started a warp");
      }
      return;
    }
  }
  next(ctx, b);
}
// 825A0E88 (a button prompt's constructor, r4 its text id, r5 its reply message, r7 the sender word): a tagged
// mirror's prompt reads its row's text
static void prompt_text(const hub::Next& next, void* ctx, uint8_t* b) {
  const Tag* t = nullptr;
  if ((uint32_t)reg(ctx, 4) == kMirrorText && (uint32_t)reg(ctx, 5) == kPromptReply &&
      mirror_of(b, (uint32_t)reg(ctx, 7), [](const Tag& r) { return r.text != 0; }, &t) && t) {
    reg(ctx, 4) = t->text;
    if (!InterlockedExchange(&g_door_logged, 1)) logf("gimmick-tags: a tagged mirror's prompt reads text %08X", (unsigned)t->text);
  }
  next(ctx, b);
}

// 823AF7D0 (warpMirror's message handler: r3 the mirror, r4 the message; the game's own sets +0x1A8 on 521 and passes
// the rest to the base handler 82372518): a switched mirror turns on or off with 522 (byte +20) and drops 521 while off
static void message(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t o = (uint32_t)reg(ctx, 3), m = (uint32_t)reg(ctx, 4);
  bool on = false;
  const Tag* t = o >= 0x10000 && m >= 0x10000 && hubcore::rd(b, o) == kVtable ? tag_of(o, &on) : nullptr;
  if (t && t->switched) {
    uint32_t id = hubcore::rd(b, m + 4) & 0x7FFFFFFF;
    if (id == 522) {
      bool v = hubcore::rd8(b, m + 20) != 0;
      set_on(o, v);
      if (v && !InterlockedExchange(&g_on_logged, 1)) logf("gimmick-tags: a switched warp mirror was turned on");
    } else if (id == 521 && !on) {
      return;   // (off: no warp)
    }
  }
  next(ctx, b);
}

}  // namespace hiddenwarp
