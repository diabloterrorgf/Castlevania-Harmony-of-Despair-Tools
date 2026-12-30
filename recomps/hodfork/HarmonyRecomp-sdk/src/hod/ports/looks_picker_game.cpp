// OpenHoD: the color picker with looks, the game's side (looks_picker_game.h). The numbers of the select object: +212 the
// cursor's sprite, +216 / +220 the left and right arrows', +288 the list's up and down arrows, +304 the panel's picture,
// +312 the row, +328 the color, +332 "the pressed animation is over", +348 the state (0 the list, 1 the picker, 2 the host is
// asked, 3 its "in use" window, 4 and 5 the commit).
//
// obj+328 is always the entry's base color, so the game's own commit, its check of a taken color and its message carry 0-7.
// Every character's picker is this one (the 8 colors, its looks, its saved palettes and Custom: looks_picker.h).
#include "looks_picker_game.h"

#include <algorithm>
#include <cstring>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "../chars/looks.h"
#include "../chars/looks_game.h"
#include "../chars/looks_picker.h"
#include "../chars/palette_game.h"
#include "../chars/select.h"
#include "char_select.h"
#include "looks_label.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include <rex/ppc/recompiled_code.h>
#endif

extern "C" REX_FUNC(sub_82222A60);  // a sprite: freed
extern "C" REX_FUNC(sub_82223348);  // the game's data
extern "C" REX_FUNC(sub_82445228);  // a button freshly pressed (code, pad)
extern "C" REX_FUNC(sub_8247D6C8);  // online: this PC's member record sent (type 5 sub-op 0)
extern "C" REX_FUNC(sub_823D2520);  // a sprite: updated (it loads)
extern "C" REX_FUNC(sub_823D2648);  // a sprite's frame drawn
extern "C" REX_FUNC(sub_823D31C8);  // a sprite's animation drawn
extern "C" REX_FUNC(sub_823DA4F8);  // a part of a picture drawn
extern "C" REX_FUNC(sub_823DC3F8);  // a direction freshly pressed
extern "C" REX_FUNC(sub_823DC490);  // a direction held
extern "C" REX_FUNC(sub_823DC528);  // a direction's step is due

namespace hod::chars::looks::picker {
namespace {

constexpr uint32_t kCursor = 212, kLeftArrow = 216, kRightArrow = 220, kListArrows = 288, kPanel = 304, kRow = 312;
constexpr uint32_t kColor = 328, kPressedOver = 332, kState = 348;
constexpr uint32_t kStateList = 0, kStatePicker = 1, kStatePressed = 5;
constexpr uint32_t kMenuRoot = 0x8291D954, kButtonsPicture = 428;  // [[root]] + 428: the A and B pictures' texture
constexpr uint32_t kLayer = 10;         // every draw of the picker is in this scene layer; in it a higher depth is in front
constexpr float kPanelDepth = 1.0f, kButtonDepth = 1.1f, kTitleDepth = 1.5f, kTextDepth = 2.0f;
constexpr uint32_t kSpriteDepth = 96, kSpriteLayer = 120;  // a sprite's own depth (float) and scene layer, read by each draw
constexpr float kListArrowDepth = 1.5f;
constexpr int kSpriteBase = 310;        // a body's y: (the record's +652 + 310) * 2
constexpr uint32_t kGamePad = 4;        // the game's data: the pad the menus read
constexpr uint32_t kGameNoSession = 4038;  // the game's data: set while there is no online session

struct Sprite {
  uint32_t at = 0;      // the guest object
  bool failed = false;  // no file or no memory: not tried again while this picker is open
};

struct State {
  uint32_t obj = 0;  // 0: none open
  Uuid character;
  std::shared_ptr<const List> list;  // keeps `looks` alive
  std::vector<Entry> entries;
  std::vector<const Look*> looks;      // per entry: the look drawn (nullptr: a color, Custom, or a look not there)
  uint32_t worn = 0;                   // the entry the picker opened on: Custom stands for it (its color, its look)
  uint32_t color = 0;                  // the saved color the picker opened with
  uint32_t at = 0, first = 0;
  std::map<uint32_t, Sprite> sprites;  // by entry
  uint32_t named = 0xFFFFFFFFu;        // the entry `name` was made for
  Fitted name;

  uint32_t Count() const { return uint32_t(entries.size()); }
  const Look* At(uint32_t entry) const { return entry < looks.size() ? looks[entry] : nullptr; }
  // What A picks on an entry: the game's color and the look beside it (nil: a color).
  const Entry& Picks(uint32_t entry) const {
    return entries[entries[entry].kind == Kind::kCustom && worn < entries.size() ? worn : entry];
  }
};
State g;  // (game thread)
Opener g_opener = nullptr;
PageHooks g_page;
WornSender g_worn_sender = nullptr;

uint32_t L32(const uint8_t* b, uint32_t a) {
  uint32_t v;
  std::memcpy(&v, ::hod::GuestAt(b, a), 4);
  return __builtin_bswap32(v);
}
uint32_t L16(const uint8_t* b, uint32_t a) { return uint32_t(b[a]) << 8 | b[a + 1]; }
float LF(const uint8_t* b, uint32_t a) {
  const uint32_t u = L32(b, a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
void P32(uint8_t* b, uint32_t a, uint32_t v) {
  v = __builtin_bswap32(v);
  std::memcpy(::hod::GuestAt(b, a), &v, 4);
}
void P16(uint8_t* b, uint32_t a, uint32_t v) { b[a] = uint8_t(v >> 8), b[a + 1] = uint8_t(v); }
void PF(uint8_t* b, uint32_t a, float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  P32(b, a, u);
}

struct Args {
  uint32_t r3 = 0, r4 = 0, r5 = 0, r6 = 0, r7 = 0, r8 = 0, r9 = 0, r10 = 0;
  float f1 = 0, f2 = 0, f3 = 0;
};
// A game function called: r3 returned, ctx as it came (the FPSCR kept, as generated code would leave it).
uint32_t Call(PPCContext& ctx, uint8_t* base, PPCFunc* fn, const Args& a) {
  const PPCContext saved = ctx;
  ctx.r3.u64 = a.r3, ctx.r4.u64 = a.r4, ctx.r5.u64 = a.r5, ctx.r6.u64 = a.r6;
  ctx.r7.u64 = a.r7, ctx.r8.u64 = a.r8, ctx.r9.u64 = a.r9, ctx.r10.u64 = a.r10;
  ctx.f1.f64 = a.f1, ctx.f2.f64 = a.f2, ctx.f3.f64 = a.f3;
  fn(ctx, base);
  const uint32_t out = ctx.r3.u32;
  const auto fpscr = ctx.fpscr;
  ctx = saved;
  ctx.fpscr = fpscr;
  return out;
}
bool Says(PPCContext& ctx, uint8_t* base, PPCFunc* fn, Dir d) {
  return (Call(ctx, base, fn, {.r3 = uint32_t(d)}) & 0xFF) != 0;
}

void Free(PPCContext& ctx, uint8_t* base, const Sprite& s) {
  if (s.at) Call(ctx, base, &sub_82222A60, {.r3 = s.at});
}

void Leave() {
  g = {};
  SetPending({});
  SetCurrent({});
}

// The cursor on an entry: the color the game sees, and the look beside it (Custom: those of the entry worn, so a commit
// on it changes nothing).
void Stand(uint8_t* base, uint32_t entry) {
  g.at = entry;
  g.first = Scroll(g.Count(), entry, g.first);
  const Entry& e = g.Picks(entry);
  P32(base, g.obj + kColor, e.base);
  SetPending(e.look);
  MoveCurrent(entry);
}

// The entries of the character's picker, made anew; the cursor on `entry` (past the end: where the saved choice is).
// Sprites made before are freed by the next Tick (their entries may be others now).
void Fill(uint8_t* base, uint32_t obj, Uuid character, uint32_t color, uint32_t entry) {  // (copies: g is emptied)
  auto sprites = std::move(g.sprites);
  const uint32_t first = g.obj == obj ? g.first : 0;
  g = {};
  for (auto& [e, sprite] : sprites) g.sprites.emplace(0xFFFFFFFFu - e, sprite);
  auto list = Installed();
  std::vector<std::pair<Uuid, uint8_t>> looks;
  for (const Look* l : list->Of(character)) looks.emplace_back(l->uuid, l->base);
  std::vector<Saved> saved;
  palette::Read([&](const palette::Set& s) {
    for (const palette::Palette* p : s.store.Of(character)) saved.push_back({p->uuid, p->Content(), p->base, p->name});
  });
  g.obj = obj;
  g.character = character;
  g.color = color;
  g.entries = Entries(looks, saved);
  g.looks.reserve(g.entries.size());
  for (const Entry& e : g.entries) g.looks.push_back(e.look.IsNil() ? nullptr : list->Find(character, e.look));
  g.list = std::move(list);
  g.first = first;
  const auto chosen = Local(character, uint8_t(color));
  g.worn = Opening(g.entries, Chosen(character, uint8_t(color)), chosen ? chosen->uuid : Uuid{}, color);
  View v;
  v.open = true;
  for (const Entry& e : g.entries) v.entries.push_back(e.look);
  SetCurrent(std::move(v));
  Stand(base, entry < g.Count() ? entry : g.worn);
}

// What this PC's player wears changed: in a session the others are told, the colors first (the online work's), then this
// PC's member record, as the game's commit sends it (82411980 at 82411AFC).
void Restate(PPCContext& ctx, uint8_t* base, const Uuid& before) {
  const Uuid after = LocalLookUuid(base);
  if (after == before) return;
  const uint32_t game = Call(ctx, base, &sub_82223348, {});
  if (!game || base[game + kGameNoSession]) return;
  if (g_worn_sender) g_worn_sender(ctx, base, after);
  Call(ctx, base, &sub_8247D6C8, {.r3 = 0, .r4 = 0xFFFFFFFFu});
}

void Frame(PPCContext& ctx, uint8_t* base, uint32_t sprite, uint32_t frame, int x, int y) {
  if (sprite && !base[sprite]) Call(ctx, base, &sub_823D2648, {sprite, frame, uint32_t(x), uint32_t(y), 0, 0xFFFFFFFFu});
}

// (the ninth argument, a byte at r1+87: the animation starts again when it wasn't the sprite's)
uint32_t Clip(PPCContext& ctx, uint8_t* base, uint32_t sprite, uint32_t clip, int x, int y, uint32_t loop) {
  if (!sprite || base[sprite]) return 0;
  base[ctx.r1.u32 + 87] = 1;
  return Call(ctx, base, &sub_823D31C8, {sprite, clip, uint32_t(x), uint32_t(y), 0, loop, 0xFFFFFFFFu});
}

void Part(PPCContext& ctx, uint8_t* base, uint32_t room, uint32_t picture, float x, float y, float w, float h, float u0,
          float v0, float u1, float v1, float depth) {
  const float v[8] = {x, y, u0, v0, u1, v1, w, h};
  for (uint32_t i = 0; i < 8; ++i) PF(base, room + 4 * i, v[i]);
  Call(ctx, base, &sub_823DA4F8,
       {.r3 = picture, .r5 = kLayer, .r6 = room, .r7 = room + 8, .r8 = room + 16, .r9 = room + 24, .r10 = 1, .f1 = depth});
}

// The look's name as it fits under the rows (made once per entry).
const Fitted& Name(PPCContext& ctx, uint8_t* base) {
  if (g.named == g.at) return g.name;
  g.named = g.at;
  g.name = {};
  const auto fit = [&](const std::string& text) {
    const std::vector<uint32_t> points = Decode(text);
    std::vector<int> widths;
    widths.reserve(points.size());
    for (const uint32_t c : points) widths.push_back(GlyphWidth(ctx, base, c));
    return Fit(points, widths, GlyphWidth(ctx, base, '.'), float(kNameWidth), kLabelBytes);
  };
  const Entry& e = g.entries[g.at];
  if (e.kind == Kind::kSaved) {  // (its own name: an equal palette's look has the first one's)
    g.name = fit(e.name);
    return g.name;
  }
  if (e.kind == Kind::kCustom) {  // (the page's text, in the player's language)
    if (g_page.custom_name) g.name = fit(g_page.custom_name(ctx, base));
    return g.name;
  }
  const Look* const l = e.kind == Kind::kLook ? g.At(g.at) : nullptr;
  if (!l) return g.name;
  g.name = fit(NameIn(*l, Language(ctx, base)));
  if (g.name.text.empty()) g.name = fit(l->name);  // (no letter of it is in the game's font: the English one)
  return g.name;
}

}  // namespace

void Open(uint8_t* base, uint32_t obj) {
  SetPending({});
  SetCurrent({});
  const uint32_t color = L32(base, obj + kColor);
  const select::Session* const s = select::Find(obj);
  const uint32_t row = L32(base, obj + kRow);
  if (!s || row >= s->rows.size() || s->rows[row].uuid.IsNil()) return;
  // (g is empty here: Tick or Close emptied it when the last picker closed. Sprites still in it are Tick's to free)
  Fill(base, obj, s->rows[row].uuid, color, 0xFFFFFFFFu);
}

bool Active(uint32_t obj) { return obj && g.obj == obj && !g.entries.empty(); }

bool Buttons(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (!Active(obj)) return false;
  if (g_page.update && g_page.update(ctx, base, obj)) return true;
  const uint32_t game = Call(ctx, base, &sub_82223348, {});
  const uint32_t pad = game ? L32(base, game + kGamePad) : 0;
  for (const Button b : {Button::kA, Button::kX, Button::kY}) {
    if (!(Call(ctx, base, &sub_82445228, {.r3 = uint32_t(b), .r4 = pad}) & 0xFF)) continue;
    const Act act = ActOf(g.entries[g.at].kind, b);
    if (act == Act::kGame || act == Act::kNone) return false;  // (the game reads A itself, and nothing else here)
    Request r;
    r.act = act;
    r.character = g.character;
    r.from = g.Picks(g.at);  // (Custom: the entry worn)
    if (g_opener) g_opener(ctx, base, obj, r);  // (none yet: the page isn't there, the press does nothing)
    return true;
  }
  return false;
}

namespace {
// (panel +36: 0 closed, 1 the Gamer Cards, 2 the kick list. Only in state 1 are the page's and the picker's buttons read)
bool PanelWaits(uint8_t* base, uint32_t obj, uint32_t panel) {
  return Active(obj) && L32(base, obj + kState) == kStatePicker && L32(base, panel + 36) == 0;
}
bool PageOpen(uint32_t obj) { return g_page.open && g_page.open(obj); }
bool TakesY() { return g_opener && ActOf(g.entries[g.at].kind, Button::kY) != Act::kNone; }
}  // namespace

bool KeepsPanelShut(PPCContext& ctx, uint8_t* base, uint32_t obj, uint32_t panel) {
  if (!PanelWaits(base, obj, panel)) return false;
  if (PageOpen(obj)) return true;
  if (!TakesY()) return false;
  const uint32_t game = Call(ctx, base, &sub_82223348, {});
  const uint32_t pad = game ? L32(base, game + kGamePad) : 0;
  return (Call(ctx, base, &sub_82445228, {.r3 = uint32_t(Button::kY), .r4 = pad}) & 0xFF) != 0;
}

bool KickNotTrue(uint8_t* base, uint32_t panel) {
  if (!panel || !g.obj || !PanelWaits(base, g.obj, panel)) return false;
  return PageOpen(g.obj) || TakesY();
}

void SetOpener(Opener fn) { g_opener = fn; }
void SetPage(const PageHooks& hooks) { g_page = hooks; }
void SetWornSender(WornSender fn) { g_worn_sender = fn; }

bool Save(PPCContext& ctx, uint8_t* base, uint32_t obj, palette::Palette p) {
  const Uuid before = LocalLookUuid(base), uuid = p.uuid;
  if (!palette::Save(std::move(p))) return false;
  if (Active(obj)) {
    Fill(base, obj, g.character, g.color, g.at);
    if (const uint32_t at = IndexOf(g.entries, uuid); at < g.Count()) Stand(base, at);
  }
  Restate(ctx, base, before);
  return true;
}

bool Delete(PPCContext& ctx, uint8_t* base, uint32_t obj, const Uuid& palette) {
  const Uuid before = LocalLookUuid(base);
  uint32_t color = 0xFFFFFFFFu;  // (its base: the cursor goes there)
  palette::Read([&](const palette::Set& s) {
    if (const palette::Palette* p = s.store.Find(palette)) color = p->base;
  });
  if (!palette::Delete(palette)) return false;
  if (Active(obj)) Fill(base, obj, g.character, g.color, color);
  Restate(ctx, base, before);
  return true;
}

bool Input(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (!Active(obj)) return false;
  // (one direction a frame, the first one held, left and right first as the game asks them)
  for (const Dir d : {Dir::kLeft, Dir::kRight, Dir::kUp, Dir::kDown}) {
    if (!Says(ctx, base, &sub_823DC490, d)) continue;
    if (!Says(ctx, base, &sub_823DC528, d)) return false;
    uint32_t to = Step(g.Count(), g.at, d, false);
    if (to == g.at && Says(ctx, base, &sub_823DC3F8, d)) to = Step(g.Count(), g.at, d, true);
    if (to == g.at) return false;
    Stand(base, to);
    return true;
  }
  return false;
}

void Commit(uint8_t* base, uint32_t obj) {
  if (!Active(obj)) return;
  const Entry& e = g.entries[g.at];
  const uint8_t color = uint8_t(L32(base, obj + kColor));
  switch (e.kind) {
    case Kind::kColor:
      ChooseColor(g.character, color);
      break;
    case Kind::kLook:
      Choose(g.character, e.look, color);
      break;
    case Kind::kSaved:  // (by its own UUID, which stays through edits; the lobby had its content UUID: Pending)
      Choose(g.character, e.palette, color);
      break;
    case Kind::kCustom:  // (A opens the editor; a commit here keeps what is chosen)
      break;
  }
}

void Tick(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (g.obj != obj) return;
  if (L32(base, obj + kState) == kStateList) {
    Close(ctx, base, obj);
    return;
  }
  if (g_page.tick) g_page.tick(ctx, base, obj);
  const Span want = g.entries.empty() ? Span{} : Kept(g.Count(), g.first);
  for (auto it = g.sprites.begin(); it != g.sprites.end();) {
    if (want.Has(it->first)) {
      ++it;
      continue;
    }
    Free(ctx, base, it->second);
    it = g.sprites.erase(it);
  }
  for (uint32_t e = std::max(want.lo, kColors); e < want.hi; ++e) {
    if (!g.At(e)) continue;
    Sprite& s = g.sprites[e];
    if (!s.at && !s.failed) {
      const uint32_t path = GuestPath(base, *g.At(e));
      s.at = path ? select::MakeBody(ctx, base, path) : 0;
      s.failed = !s.at;
    }
    if (s.at) Call(ctx, base, &sub_823D2520, {.r3 = s.at});
  }
}

bool Draw(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (!Active(obj)) return false;
  if (g_page.draw && g_page.draw(ctx, base, obj)) return true;
  const PPCContext saved = ctx;
  ctx.r1.u64 = saved.r1.u32 - 160;  // (room for the calls' points: r1+96 on)
  P32(base, ctx.r1.u32, saved.r1.u32);
  const uint32_t room = ctx.r1.u32 + 96;
  const uint32_t count = g.Count();
  const Layout l = Place(count);

  const uint32_t panel = L32(base, obj + kPanel);
  for (const Piece& p : Panel(l.extra))
    Part(ctx, base, room, panel, float(kPanelX + p.x), float(l.top + p.y), float(p.w), float(p.h), float(p.u0),
         float(p.v0), float(p.u1), float(p.v1), kPanelDepth);
  DrawLabel(ctx, base, kLabelTitle, kTitleDepth, float(l.HeadMove()));

  // the character's record: where its body stands, its frame, its animation when picked
  const uint32_t row = L32(base, obj + kRow), table = select::RowTable(base, obj);
  uint32_t frame = 0, clip = 0;
  float offset = 0;
  if (table) {
    const uint32_t first = L32(base, table + 4);
    if (row < (L32(base, table + 8) - first) / 808) {
      const uint32_t rec = first + row * 808;
      offset = LF(base, rec + 652), frame = L16(base, rec + 656), clip = L16(base, rec + 658);
    }
  }
  const int body_y = (int(offset) + kSpriteBase) * 2;
  const uint32_t own = select::Model(base, obj, row);
  const bool pressed = L32(base, obj + kState) == kStatePressed;
  const Span shown = Shown(count, g.first);
  for (uint32_t e = shown.lo; e < shown.hi; ++e) {
    const int x = kFirstX + int(e % kColumns) * kCellStep;
    const int foot = l.RowY(e / kColumns - g.first), y = body_y + foot - kCursorY;
    const Entry& entry = g.entries[e];
    uint32_t sprite = entry.kind == Kind::kColor ? own : 0;  // (Custom: no body, the page's picture)
    if (entry.kind == Kind::kCustom && g_page.custom_picture) g_page.custom_picture(ctx, base, x, foot);
    if (g.At(e)) {
      const auto it = g.sprites.find(e);
      sprite = it == g.sprites.end() ? 0 : it->second.at;
    }
    if (sprite && !base[sprite]) {
      P16(base, sprite + 84, entry.base);
      if (pressed && e == g.at) {
        const bool over = (Clip(ctx, base, sprite, clip, x, y, base[obj + kPressedOver] == 0) & 0xFF) == 0;
        if (!base[obj + kPressedOver]) base[obj + kPressedOver] = over;
      } else {
        Frame(ctx, base, sprite, frame, x, y);
      }
    }
    if (e != g.at) continue;
    Frame(ctx, base, L32(base, obj + kCursor), 4, x, foot);
    if (e) Clip(ctx, base, L32(base, obj + kLeftArrow), 5, x, foot, 1);
    if (e + 1 < count) Clip(ctx, base, L32(base, obj + kRightArrow), 6, x, foot, 1);
  }

  // the list's own up and down arrows, as they stand still in it
  if (const uint32_t arrows = l.scrolls ? L32(base, obj + kListArrows) : 0) {
    const auto arrow = [&](uint32_t which, uint32_t clip, int y) {
      const uint32_t holder = L32(base, arrows + 4 * which), rec = holder ? L32(base, holder) : 0;
      const uint32_t sprite = rec ? L32(base, rec + 28) : 0;
      if (!sprite || base[sprite]) return;
      // The game draws them (sub_823DBAE8) into one of the menus' own 4 layers (rec + 8), which reach the screen as one
      // picture in scene layer 9: behind this panel. Here they are sprites of the picker's layer, for this draw only: their
      // pictures (data/opd/menu/ui_obj00.opd, clips 13 and 15) have their origin in the top left corner. Layer 10 crashed
      // only on the game's way: sub_82222C08 hands the menus' pictures to sub_8261BE98 with the list at [menus + 32 + 4 *
      // layer], and there are 4. This way never joins the menus' pictures: sub_82472478 appends to the scene's list at
      // [0x8291D9B8] + 136 + 48 * layer, part of the renderer itself for each of its layers 0-10, as for every sprite here.
      const uint32_t layer = L32(base, sprite + kSpriteLayer), depth = L32(base, sprite + kSpriteDepth);
      P32(base, sprite + kSpriteLayer, kLayer);
      PF(base, sprite + kSpriteDepth, kListArrowDepth);
      Clip(ctx, base, sprite, clip, kMiddleX - kArrow / 2, y, 1);
      P32(base, sprite + kSpriteLayer, layer);
      P32(base, sprite + kSpriteDepth, depth);
    };
    if (g.first) arrow(0, 13, l.UpY());
    if (g.first + l.rows < Rows(count)) arrow(1, 15, l.DownY());
  }

  if (const Fitted& name = Name(ctx, base); !name.text.empty())
    DrawLabel(ctx, base, kLabelTitle, kTextDepth, float(l.NameY() - kPanelY - kTitleY), &name.text, name.scale);

  // "OK" and "Back" with their buttons (48x48, the game's places: 54 left of and 37 above their texts)
  const float foot = float(l.FootMove());
  const uint32_t root = L32(base, kMenuRoot), menu = root ? L32(base, root) : 0;
  if (const uint32_t buttons = menu ? L32(base, menu + kButtonsPicture) : 0) {
    DrawLabel(ctx, base, kLabelOk, kTextDepth, foot);
    DrawLabel(ctx, base, kLabelBack, kTextDepth, foot);
    Part(ctx, base, room, buttons, 933, 693 + foot, 48, 48, 0, 32, 48, 80, kButtonDepth);
    Part(ctx, base, room, buttons, 1272, 693 + foot, 48, 48, 48, 32, 96, 80, kButtonDepth);
  }
  const auto fpscr = ctx.fpscr;
  ctx = saved;
  ctx.fpscr = fpscr;
  return true;
}

void Close(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (g.obj != obj || !obj) return;
  if (g_page.close) g_page.close(ctx, base, obj);
  for (const auto& [entry, sprite] : g.sprites) Free(ctx, base, sprite);
  Leave();
}

void Reset() {
  if (g_page.reset) g_page.reset();
  Leave();
}

}  // namespace hod::chars::looks::picker
