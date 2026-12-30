// bh_afterimage.h: what a player's body last showed, for its after-images and the other copies of it
// (B-fork-after-image-ignores-body-override, B-fork-body-copies-ignore-body-override; features.h behaviour_copy_draw),
// included by bh_engine.h after bh_events.h. No Lua or WASM function of its own.
//
// The game's after-image (the trail object, vtable 0x821E1A18; its owner the player's component 82464C90) draws the
// player's own body sprite again. Each step of it is a 28-byte record made at the trail's draw 82234738: time, place, colour
// (+12, a multiplier 0xRRGGBBAA), angle, frame (+20 u16), palette (+22 u16, the sprite's +84: flags, row), a flag byte
// (+24) and three unused bytes. The frame and the palette are the game's own of the last body draw or the one before, so
// hod.body_override never reached them. features.h (behaviour_after_image) writes what the body showed into the new
// record: the frame, the row, the colour times the tint. Two things have no field there: "not drawn" (hide) and
// another resource's palette (palette_of). They stand as a mark in the three unused bytes (0: an ordinary step).
#pragma once
#include <iterator>
#include <vector>

namespace bh {

// One body draw as it was drawn: from the game's frame (from) the frame, row and tint used; pal_of 0: the body's own palette
struct BodyShown {
  int32_t from, frame, row, game_row;
  uint32_t pal_of, tint;   // tint 0xFFFFFF: none
  bool hide;
};
// A step names a frame the body drew at most a few draws ago (the component copies the clip and its time before the
// body's next draw; the sprite's clock moves in between), so the last few draws are enough
struct BodyShownPlayer {
  uint32_t sprite = 0, guest = 0;
  uint64_t h = 0;
  uint32_t at = 0, n = 0;
  BodyShown last[4];
};
static BodyShownPlayer g_body_shown[kMaxPlayers];
static std::vector<uint64_t> g_body_marks;   // palette_of marks: name hash << 8 | the game's row; mark = index + 1
static SRWLOCK g_body_shown_lk = SRWLOCK_INIT;
static const uint32_t kBodyMarkHidden = 0xFFFFFF;

// The body draw of the player in owner slot `index` (another object or sprite there: its draws are forgotten)
static void body_shown_put(int index, uint32_t guest, uint64_t h, uint32_t sprite, const BodyShown& s) {
  if (index < 0 || index >= kMaxPlayers) return;
  AcquireSRWLockExclusive(&g_body_shown_lk);
  BodyShownPlayer& p = g_body_shown[index];
  if (p.h != h || p.guest != guest || p.sprite != sprite) p.h = h, p.guest = guest, p.sprite = sprite, p.at = p.n = 0;
  for (BodyShownPlayer& o : g_body_shown)   // (a player who left: his sprite's address is another's now)
    if (&o != &p && o.sprite == sprite) o = {};
  p.last[p.at] = s;
  p.at = (p.at + 1) % std::size(p.last);
  if (p.n < std::size(p.last)) p.n++;
  ReleaseSRWLockExclusive(&g_body_shown_lk);
}
// The player whose body sprite this is, as its last draw said (false: none has been drawn with it)
static bool body_shown_player(uint32_t sprite, uint32_t* guest, uint64_t* h) {
  bool found = false;
  if (!sprite) return false;
  AcquireSRWLockShared(&g_body_shown_lk);
  for (const BodyShownPlayer& p : g_body_shown)
    if (p.h && p.sprite == sprite) *guest = p.guest, *h = p.h, found = true;
  ReleaseSRWLockShared(&g_body_shown_lk);
  return found;
}
// Player h's draws are forgotten (no mod changes a body now, so no draw is noted: the last ones would be out of date),
// not who he is: the steps he has may still have marks
static void body_shown_forget(uint64_t h) {
  AcquireSRWLockExclusive(&g_body_shown_lk);
  for (BodyShownPlayer& p : g_body_shown)
    if (p.h == h) p.at = p.n = 0;
  ReleaseSRWLockExclusive(&g_body_shown_lk);
}
// What player h's body showed for the game's frame `from`, the newest draw first (false: not among the last draws)
static bool body_shown_find(uint64_t h, int32_t from, BodyShown* out) {
  bool found = false;
  AcquireSRWLockShared(&g_body_shown_lk);
  for (const BodyShownPlayer& p : g_body_shown) {
    if (!p.n || p.h != h) continue;
    for (uint32_t k = 1; k <= p.n && !found; k++) {
      const BodyShown& s = p.last[(p.at + std::size(p.last) - k) % std::size(p.last)];
      if (s.from == from) *out = s, found = true;
    }
  }
  ReleaseSRWLockShared(&g_body_shown_lk);
  return found;
}
// The mark of a step that shows s (0: an ordinary one, all of s is in the record)
static uint32_t body_mark(const BodyShown& s) {
  if (s.hide) return kBodyMarkHidden;
  if (!s.pal_of) return 0;
  const uint64_t v = (uint64_t)s.pal_of << 8 | (uint32_t)(s.game_row & 0xFF);
  AcquireSRWLockExclusive(&g_body_shown_lk);
  size_t i = 0;
  while (i < g_body_marks.size() && g_body_marks[i] != v) i++;
  if (i == g_body_marks.size() && i + 1 < kBodyMarkHidden) g_body_marks.push_back(v);
  ReleaseSRWLockExclusive(&g_body_shown_lk);
  return i + 1 < kBodyMarkHidden ? (uint32_t)i + 1 : 0;   // (0: the mapped frame in the body's own palette)
}
// A palette_of mark's resource and the game's own row (false: not such a mark)
static bool body_mark_of(uint32_t mark, uint32_t* pal_of, int32_t* game_row) {
  bool found = false;
  AcquireSRWLockShared(&g_body_shown_lk);
  if (mark && mark <= g_body_marks.size()) {
    const uint64_t v = g_body_marks[mark - 1];
    *pal_of = (uint32_t)(v >> 8), *game_row = (int32_t)(v & 0xFF), found = true;
  }
  ReleaseSRWLockShared(&g_body_shown_lk);
  return found;
}
// A copy that keeps one moment of the body: the body's last draws then, by the copy's own sprite (each new moment writes
// it anew). n 0: no mod changed the body then
struct BodyPinned {
  uint32_t sprite;
  uint64_t h;
  uint32_t n;
  BodyShown last[4];   // (as BodyShownPlayer's)
};
static std::vector<BodyPinned> g_body_pinned;
static void body_pin(uint32_t sprite, uint64_t h) {
  AcquireSRWLockExclusive(&g_body_shown_lk);
  BodyPinned* at = nullptr;
  for (BodyPinned& p : g_body_pinned)
    if (p.sprite == sprite) at = &p;
  if (!at) g_body_pinned.push_back({}), at = &g_body_pinned.back();
  at->sprite = sprite, at->h = h, at->n = 0;
  for (const BodyShownPlayer& p : g_body_shown)
    if (p.n && p.h == h)
      for (uint32_t k = 1; k <= p.n; k++) at->last[at->n++] = p.last[(p.at + std::size(p.last) - k) % std::size(p.last)];
  ReleaseSRWLockExclusive(&g_body_shown_lk);
}
// What the copy with this sprite shows for the game's frame `from` (*out stays the game's own when no mod changed the
// body then); false: no such moment, or not this frame
static bool body_pinned(uint32_t sprite, uint64_t h, int32_t from, BodyShown* out) {
  bool found = false;
  AcquireSRWLockShared(&g_body_shown_lk);
  for (const BodyPinned& p : g_body_pinned) {
    if (p.sprite != sprite || p.h != h) continue;
    found = !p.n;
    for (uint32_t k = 0; k < p.n && !found; k++)
      if (p.last[k].from == from) *out = p.last[k], found = true;
  }
  ReleaseSRWLockShared(&g_body_shown_lk);
  return found;
}

}  // namespace bh
