// OpenHoD: the custom palette page in the game (palette_page_game.h). Game thread only.
//
// Numbers of the game (title update 2), all read in the code (CUSTOM_PALETTE_RE_PAGE.md and _MEMORY.md in the notes):
// - sub_8223C9E0 (r3 primitive, r4 vertices, r5 texture 0 = none, r6 layer, r8 the origin, r9 filter, f1 depth) -> 40-byte
//   vertices: +0 x, +4 y relative to the origin, +8 z and +12 w as sub_8223D138 sets them, +28 the color R, G, B, A.
//   Primitive 13: quads, four corners each.
// - The yes/no window: 4 bytes from the game's heap, sub_823DDBA0 makes the window in them; its record [box]: +0 the text
//   id, +8 1, +12 the select object's +296, +24 the kind (2: A or B). sub_823DDC70: 0 no answer yet, 1 A, 2 B; sub_823DBB88
//   ends it. As Character Select's own "in use" window (82411980 at 82411D24), and at its place, [obj + 356]: only the
//   window there is updated (sub_823DDC08 from 82412420; no answer before 0.3 s of it) and drawn (sub_823DCD28 from
//   82412880), and the object's end frees it.
// - A body's palette: sprite +12 the resource, +36 its palette holder, holder +8 the palette record, record +40 its
//   material, material +4 the texture. sub_826163F0(texture, 1, 1, &{16384, 16384, texels}) writes all 4096 texels.
// - The sticks: sub_82445318(stick, pad) left to right, sub_82445380 down to up, -1 to 1 in f1; stick 1 is the right one.
// - Sprite: +40 / +44 the scale, +84 the palette row, +96 the depth.
#include "palette_page_game.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cstring>
#include <map>
#include <memory>
#include <optional>
#include <random>
#include <string>
#include <utility>
#include <vector>

#include "../chars/looks.h"
#include "../chars/looks_game.h"
#include "../chars/palette.h"
#include "../chars/palette_edit.h"
#include "../chars/palette_files.h"
#include "../chars/palette_game.h"
#include "../chars/palette_page.h"
#include "../chars/palette_name.h"
#include "../chars/palette_pixels.h"
#include "../chars/select.h"
#include "../guestaddr.h"
#include "../textkeys.h"
#include "char_select.h"
#include "looks_label.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include <rex/ppc/recompiled_code.h>
#endif

extern "C" REX_FUNC(sub_8223C9E0);  // a vertex packet
extern "C" REX_FUNC(sub_82222A60);  // a sprite: freed
extern "C" REX_FUNC(sub_82223348);  // the game's data
extern "C" REX_FUNC(sub_82445228);  // a button freshly pressed (code, pad)
extern "C" REX_FUNC(sub_82445318);  // a stick, left to right (stick, pad)
extern "C" REX_FUNC(sub_82445380);  // a stick, down to up
extern "C" REX_FUNC(sub_823D2520);  // a sprite: updated (it loads)
extern "C" REX_FUNC(sub_823D2648);  // a sprite's frame drawn
extern "C" REX_FUNC(sub_823DC270);  // a menu sound
extern "C" REX_FUNC(sub_823DC3F8);  // a direction freshly pressed
extern "C" REX_FUNC(sub_823DC490);  // a direction held
extern "C" REX_FUNC(sub_823DC528);  // a direction's step is due
extern "C" REX_FUNC(sub_825FC4B0);  // the game's allocator (heap, size, 0)
extern "C" REX_FUNC(sub_825FC588);  // and its free
extern "C" REX_FUNC(sub_823DDBA0);  // a message window: made
extern "C" REX_FUNC(sub_823DDC70);  // its answer
extern "C" REX_FUNC(sub_823DBB88);  // its end
extern "C" REX_FUNC(sub_826163F0);  // a texture's texels written

namespace hod::chars::palette::page {
namespace {

namespace pick = looks::picker;
using Dir = pick::Dir;
using ForkText = textkeys::ForkText;

constexpr uint32_t kLayer = 10;
constexpr uint32_t kHeapHolder = 0x828F5778;      // +4: the heap the menus allocate from
constexpr uint32_t kVertexZ = 0x821030C4, kVertexW = 0x82102FDC;  // what sub_8223D138 puts in +8 and +12
constexpr uint32_t kPrimitiveQuads = 13, kQuadsPerPacket = 64;
constexpr uint32_t kGamePad = 4, kBoxText = 296, kRow = 312, kObjBox = 356;
constexpr uint32_t kButtonA = 13, kButtonB = 14, kButtonX = 15, kButtonY = 16, kButtonLB = 7, kButtonRB = 8, kButtonStart = 5;
constexpr uint32_t kRightStick = 1;
constexpr uint32_t kSoundCursor = 1, kSoundValue = 2, kSoundRefused = 3, kSoundAccept = 4, kSoundBack = 0;
constexpr uint32_t kBoxKindAOrB = 2;
constexpr uint32_t kTexels = palette::kTexelBytes;  // 4096 x 4
// Depths in layer 10 (a higher one in front): the page lies over everything Character Select draws there.
constexpr float kQuadDepth = 6.0f, kLevelStep = 0.05f, kSpriteDepth = 6.6f, kTextDepth = 7.0f;
constexpr float kPointerDepth = 6.65f;  // over the sprite: its two levels stay under the texts
constexpr float kCustomDepth = 1.05f;  // the Custom entry's picture in the picker: over its panel (1.0), under its texts

// ---- guest memory and calls ----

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
  float f1 = 0;
};
// A game function called: r3 returned (and f1 in *f1), ctx as it came (the FPSCR kept, as generated code would leave it).
uint32_t Call(PPCContext& ctx, uint8_t* base, PPCFunc* fn, const Args& a, float* f1 = nullptr) {
  const PPCContext saved = ctx;
  ctx.r3.u64 = a.r3, ctx.r4.u64 = a.r4, ctx.r5.u64 = a.r5, ctx.r6.u64 = a.r6;
  ctx.r7.u64 = a.r7, ctx.r8.u64 = a.r8, ctx.r9.u64 = a.r9, ctx.r10.u64 = a.r10;
  ctx.f1.f64 = a.f1;
  fn(ctx, base);
  const uint32_t out = ctx.r3.u32;
  if (f1) *f1 = float(ctx.f1.f64);
  const auto fpscr = ctx.fpscr;
  ctx = saved;
  ctx.fpscr = fpscr;
  return out;
}
// Room on the guest stack below the caller's frame for the length of a scope (the back chain kept).
class Room {
 public:
  Room(PPCContext& ctx, uint8_t* base, uint32_t bytes) : ctx_(ctx), old_(ctx.r1.u32) {
    ctx.r1.u64 = old_ - ((bytes + 96 + 15) & ~15u);
    P32(base, ctx.r1.u32, old_);
    at_ = ctx.r1.u32 + 96;
  }
  ~Room() { ctx_.r1.u64 = old_; }
  Room(const Room&) = delete;
  Room& operator=(const Room&) = delete;
  uint32_t at() const { return at_; }

 private:
  PPCContext& ctx_;
  uint32_t old_, at_ = 0;
};

void Sound(PPCContext& ctx, uint8_t* base, uint32_t id) { Call(ctx, base, &sub_823DC270, {.r3 = id}); }
bool Says(PPCContext& ctx, uint8_t* base, PPCFunc* fn, Dir d) { return (Call(ctx, base, fn, {.r3 = uint32_t(d)}) & 0xFF) != 0; }
uint32_t Alloc(PPCContext& ctx, uint8_t* base, uint32_t bytes) {
  return Call(ctx, base, &sub_825FC4B0, {.r3 = L32(base, kHeapHolder + 4), .r4 = bytes});
}
void FreeGuest(PPCContext& ctx, uint8_t* base, uint32_t at) {
  if (at) Call(ctx, base, &sub_825FC588, {.r3 = at});
}
uint64_t NowMs() {
  return uint64_t(std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch())
                      .count());
}

// ---- drawing ----

// The quads, level by level, a packet of at most kQuadsPerPacket each.
void Quads(PPCContext& ctx, uint8_t* base, const std::vector<Quad>& quads, float depth) {
  Room room(ctx, base, 16);
  PF(base, room.at(), 0), PF(base, room.at() + 4, 0);  // (the origin: positions are the menu's own)
  const float z = LF(base, kVertexZ), w = LF(base, kVertexW);
  for (uint8_t level = 0; level < kLevels; ++level) {
    std::vector<const Quad*> these;
    for (const Quad& q : quads)
      if (q.level == level) these.push_back(&q);
    for (size_t first = 0; first < these.size(); first += kQuadsPerPacket) {
      const uint32_t n = uint32_t(std::min<size_t>(kQuadsPerPacket, these.size() - first));
      const uint32_t v = Call(ctx, base, &sub_8223C9E0,
                              {.r3 = kPrimitiveQuads, .r4 = 4 * n, .r5 = 0, .r6 = kLayer, .r8 = room.at(), .r9 = 0,
                               .f1 = depth + kLevelStep * level});
      if (!v) return;  // (no room in the frame's list: the rest is left out this frame)
      for (uint32_t i = 0; i < n; ++i)
        for (uint32_t c = 0; c < 4; ++c) {
          const uint32_t at = v + (4 * i + c) * 40;
          PF(base, at, these[first + i]->x[c]), PF(base, at + 4, these[first + i]->y[c]);
          PF(base, at + 8, z), PF(base, at + 12, w);
          P32(base, at + 28, these[first + i]->c[c]);
        }
    }
  }
}

std::map<uint32_t, int> g_widths;  // a code point's width in the title's font (-1: not in it); the font stays per launch

int Width(PPCContext& ctx, uint8_t* base, uint32_t code) {
  const auto it = g_widths.find(code);
  if (it != g_widths.end()) return it->second;
  return g_widths[code] = pick::GlyphWidth(ctx, base, code);
}

bool Drawable(PPCContext& ctx, uint8_t* base, const std::string& text) {
  for (const uint32_t c : pick::Decode(text))
    if (Width(ctx, base, c) < 0) return false;
  return true;
}

void Write(PPCContext& ctx, uint8_t* base, const Text& t) {
  if (t.text.empty()) return;
  const auto widths = [&](const std::vector<uint32_t>& points) {
    std::vector<int> w;
    for (const uint32_t c : points) w.push_back(Width(ctx, base, c));
    return w;
  };
  const std::vector<uint32_t> points = pick::Decode(t.text);
  const float room = t.room > 0 ? t.room / t.scale : 100000.0f;
  const pick::Fitted f = pick::Fit(points, widths(points), Width(ctx, base, '.'), room, pick::kLabelBytes);
  if (f.text.empty()) return;
  float w = 0;
  for (const int x : widths(pick::Decode(f.text))) w += float(std::max(x, 0));
  const float scale = t.scale * f.scale;
  w *= scale;
  const float x = t.align == Align::kLeft ? t.x + w / 2 : t.align == Align::kRight ? t.x - w / 2 : t.x;
  pick::DrawLabelAt(ctx, base, pick::kLabelTitle, kTextDepth, x, t.y, f.text, scale, t.color);
}

// ---- the page ----

struct Page {
  uint32_t obj = 0;  // 0: closed
  Uuid character, palette;  // palette nil: a new one
  uint8_t color = 0;        // its base color 0-7
  std::optional<Editor> editor;
  std::optional<NameGrid> typing;  // the letter grid is open
  std::vector<std::string> sources;  // "Start from"'s names
  std::array<std::string, size_t(Word::kWords)> words;
  std::vector<uint8_t> col;
  BodyInfo body;
  uint32_t sprite = 0, texels = 0;  // texels: the guest room {16384, 16384, at + 16} and the 16 KB after it
  uint32_t texture = 0;             // the one last written, and with what
  Row written{};
  Pointer pointer;
  uint32_t frame = 0xFFFFFFFFu;  // the frame drawn, and its pixels by color (empty: they can't be read)
  FramePixels pixels;
  bool show = false;  // LB: the chosen color blinks
  int repeats = 0;
};
Page g;

struct Asked {
  uint32_t at = 0, obj = 0;
  bool leave = false;  // else: delete `palette`
  Uuid palette;
};
Asked g_box;

struct Draft {
  Uuid character, palette;
  Row row{};
  size_t source = 0;
  std::string name;
};
std::optional<Draft> g_draft;  // the colors of a page the picker closed

ForkText Fork(Word w) {
  switch (w) {
    case Word::kTitle: return ForkText::kPaletteTitle;
    case Word::kColors: return ForkText::kPaletteColors;
    case Word::kHue: return ForkText::kPaletteHue;
    case Word::kSaturation: return ForkText::kPaletteSaturation;
    case Word::kBrightness: return ForkText::kPaletteBrightness;
    case Word::kBeforeNow: return ForkText::kPaletteBeforeNow;
    case Word::kStartFrom: return ForkText::kPaletteStartFrom;
    case Word::kName: return ForkText::kPaletteName;
    case Word::kHint: return ForkText::kPaletteHint;
    case Word::kChange: return ForkText::kPaletteChange;
    case Word::kBack: return ForkText::kPaletteBack;
    case Word::kUndo: return ForkText::kPaletteUndo;
    case Word::kReset: return ForkText::kPaletteReset;
    case Word::kShow: return ForkText::kPaletteShow;
    case Word::kSave: return ForkText::kPaletteSave;
    case Word::kEnter: return ForkText::kPaletteEnter;
    case Word::kDelete: return ForkText::kPaletteDelete;
    case Word::kSpace: return ForkText::kPaletteSpace;
    case Word::kLetters: return ForkText::kPaletteLetters;
    case Word::kDone: return ForkText::kPaletteDone;
    case Word::kWords: break;
  }
  return ForkText::kPaletteTitle;
}

int Lang(PPCContext& ctx, uint8_t* base) {
  const int l = textkeys::LangOf(pick::Language(ctx, base));
  return l < 0 ? textkeys::kEn : l;
}

// A fork text in the player's language; the English one when the game's font lacks a letter of it.
std::string Say(PPCContext& ctx, uint8_t* base, ForkText t) {
  const std::string& s = textkeys::ForkString(t, Lang(ctx, base));
  return Drawable(ctx, base, s) ? s : textkeys::ForkString(t, textkeys::kEn);
}

Uuid NewUuid() {
  static std::mt19937_64 rng{std::random_device{}() ^ (uint64_t(std::random_device{}()) << 32) ^ NowMs()};
  Uuid u;
  for (int i = 0; i < 16; i += 8) {
    const uint64_t r = rng();
    std::memcpy(u.b + i, &r, 8);
  }
  u.b[6] = uint8_t((u.b[6] & 0x0F) | 0x40);  // version 4
  u.b[8] = uint8_t((u.b[8] & 0x3F) | 0x80);
  return u;
}

uint32_t Pad(PPCContext& ctx, uint8_t* base) {
  const uint32_t game = Call(ctx, base, &sub_82223348, {});
  return game ? L32(base, game + kGamePad) : 0;
}
bool Pressed(PPCContext& ctx, uint8_t* base, uint32_t code, uint32_t pad) {
  return (Call(ctx, base, &sub_82445228, {.r3 = code, .r4 = pad}) & 0xFF) != 0;
}

void AskBox(PPCContext& ctx, uint8_t* base, uint32_t obj, ForkText text, bool leave, const Uuid& palette) {
  const uint32_t room = L32(base, obj + kObjBox) ? 0 : Alloc(ctx, base, 4);  // (the game's own window is up: refused)
  const uint32_t box = room ? Call(ctx, base, &sub_823DDBA0, {.r3 = room}) : 0;
  if (!box) {
    Sound(ctx, base, kSoundRefused);
    return;
  }
  const uint32_t rec = L32(base, box);
  P32(base, rec + 12, L32(base, obj + kBoxText));
  P32(base, rec + 0, textkeys::ForkId(text));
  P32(base, rec + 24, kBoxKindAOrB);
  base[rec + 8] = 1;
  P32(base, obj + kObjBox, box);
  g_box = {box, obj, leave, palette};
  Sound(ctx, base, kSoundAccept);
}

void EndBox(PPCContext& ctx, uint8_t* base) {
  // (the object's end may have freed it already: its place is empty then)
  if (g_box.at && L32(base, g_box.obj + kObjBox) == g_box.at) {
    Call(ctx, base, &sub_823DBB88, {.r3 = g_box.at});
    P32(base, g_box.obj + kObjBox, 0);
  }
  g_box = {};
}

// Frees what the page made; `draft`: its colors are kept for the next time (the picker closed it, not the player).
void Shut(PPCContext& ctx, uint8_t* base, bool draft) {
  if (!g.obj) return;
  if (draft && g.editor && g.editor->Dirty()) g_draft = Draft{g.character, g.palette, g.editor->Now(), g.editor->Source(), g.editor->Name()};
  if (g.sprite) Call(ctx, base, &sub_82222A60, {.r3 = g.sprite});
  FreeGuest(ctx, base, g.texels);
  g = {};
}

// The texture of the sprite's palette as the game loaded it; 0: not there yet.
uint32_t TextureOf(uint8_t* base, uint32_t sprite) {
  if (!sprite || base[sprite]) return 0;
  const uint32_t resource = L32(base, sprite + 12);
  const uint32_t holder = resource ? L32(base, resource + 36) : 0;
  const uint32_t record = holder ? L32(base, holder + 8) : 0;
  const uint32_t material = record ? L32(base, record + 40) : 0;
  return material ? L32(base, material + 4) : 0;
}

// The preview shows `row`: its palette's texels written when they or the texture changed (at most once a frame).
void Show(PPCContext& ctx, uint8_t* base, const Row& row) {
  const uint32_t texture = TextureOf(base, g.sprite);
  if (!texture || !g.texels || (texture == g.texture && row == g.written)) return;
  const std::vector<uint8_t> t = PreviewTexels(g.body, g.col, g.color, FromRow(row));
  if (t.size() != kTexels) return;
  P32(base, g.texels, kTexels), P32(base, g.texels + 4, kTexels), P32(base, g.texels + 8, g.texels + 16);
  std::memcpy(::hod::GuestAt(base, g.texels + 16), t.data(), kTexels);
  Call(ctx, base, &sub_826163F0, {.r3 = texture, .r4 = 1, .r5 = 1, .r6 = g.texels});
  g.texture = texture, g.written = row;
}

// The character record's frame and its y offset, as the picker draws the body (looks_picker_game.cpp Draw).
void Record(uint8_t* base, uint32_t obj, uint32_t* frame, float* offset) {
  *frame = 0, *offset = 0;
  const uint32_t row = L32(base, obj + kRow), table = select::RowTable(base, obj);
  if (!table) return;
  const uint32_t first = L32(base, table + 4);
  if (row >= (L32(base, table + 8) - first) / 808) return;
  const uint32_t rec = first + row * 808;
  *offset = LF(base, rec + 652), *frame = L16(base, rec + 656);
}

void Save(PPCContext& ctx, uint8_t* base) {
  palette::Palette p;
  bool known = false;
  if (!g.palette.IsNil())
    palette::Read([&](const palette::Set& s) {
      if (const palette::Palette* was = s.store.Find(g.palette)) p = *was, known = true;
    });
  if (!known) {
    p.uuid = g.palette.IsNil() ? NewUuid() : g.palette;
    p.character = g.character;
    p.base = g.color;
    p.made_rows = 256, p.made_colors = palette::kRowColors;
  }
  p.name = g.editor->Name();
  p.colors = FromRow(g.editor->Now());
  const uint32_t obj = g.obj;
  if (!pick::Save(ctx, base, obj, std::move(p))) {
    Sound(ctx, base, kSoundRefused);
    return;
  }
  Sound(ctx, base, kSoundAccept);
  Shut(ctx, base, false);
  if (g_draft) g_draft.reset();
}

// A on the name: the letter grid, with the letters the game's font has.
void Type(PPCContext& ctx, uint8_t* base) {
  g.typing.emplace(g.editor->Name(), NameLetters(Lang(ctx, base) == textkeys::kJa,
                                                 [&](uint32_t c) { return Width(ctx, base, c) >= 0; }));
  g.pointer.Hide();
}

void Typed(PPCContext& ctx, uint8_t* base, NameGrid::Said said) {
  switch (said) {
    case NameGrid::Said::None: break;
    case NameGrid::Said::Moved: Sound(ctx, base, kSoundCursor); break;
    case NameGrid::Said::Changed: Sound(ctx, base, kSoundValue); break;
    case NameGrid::Said::Refused: Sound(ctx, base, kSoundRefused); break;
    case NameGrid::Said::Cancel:
      Sound(ctx, base, kSoundBack);
      g.typing.reset();
      break;
    case NameGrid::Said::Done:
      Sound(ctx, base, kSoundAccept);
      g.editor->SetName(g.typing->Result());
      g.typing.reset();
      break;
  }
}

void Answered(PPCContext& ctx, uint8_t* base, Answer a) {
  switch (a) {
    case Answer::None: break;
    case Answer::Moved: Sound(ctx, base, kSoundCursor); break;
    case Answer::Changed: Sound(ctx, base, kSoundValue); break;
    case Answer::Refused: Sound(ctx, base, kSoundRefused); break;
    case Answer::Leave:
      Sound(ctx, base, kSoundBack);
      Shut(ctx, base, false);
      break;
    case Answer::AskLeave: AskBox(ctx, base, g.obj, ForkText::kPaletteLeaveAsk, true, {}); break;
    case Answer::Save: Save(ctx, base); break;
    case Answer::Rename:
      Sound(ctx, base, kSoundAccept);
      Type(ctx, base);
      break;
  }
}

// The right stick: the pointer over the sprite; the color it is on is chosen.
void PointAt(PPCContext& ctx, uint8_t* base, uint32_t pad, uint64_t now) {
  float right = 0, up = 0;
  Call(ctx, base, &sub_82445318, {.r3 = kRightStick, .r4 = pad}, &right);
  Call(ctx, base, &sub_82445380, {.r3 = kRightStick, .r4 = pad}, &up);
  if (!g.pointer.Move(right, up, g.pixels, g.editor->Color(), now)) return;
  const uint8_t c = g.pixels.At(g.pointer.X(), g.pointer.Y());
  if (c >= 1 && c < palette::kRowColors) Answered(ctx, base, g.editor->Point(c, now));
}

void Picture(PPCContext& ctx, uint8_t* base, int x, int y) { Quads(ctx, base, CustomPicture(x, y), kCustomDepth); }
std::string CustomName(PPCContext& ctx, uint8_t* base) { return Say(ctx, base, ForkText::kPaletteCustom); }

// Set once at start: the picker calls the page from then on.
const bool g_installed = [] {
  pick::SetOpener(&Open);
  pick::PageHooks h;
  h.open = [](uint32_t obj) { return IsOpen(obj) || (g_box.at && g_box.obj == obj); };
  h.update = &Update, h.draw = &Draw, h.tick = &Tick, h.close = &Close, h.reset = &Reset;
  h.custom_picture = &Picture, h.custom_name = &CustomName;
  pick::SetPage(h);
  return true;
}();

}  // namespace

void Open(PPCContext& ctx, uint8_t* base, uint32_t obj, const pick::Request& r) {
  if (g.obj || g_box.at) return;
  if (r.act == pick::Act::kDelete) {
    AskBox(ctx, base, obj, ForkText::kPaletteDeleteAsk, false, r.from.palette);
    return;
  }
  if (r.act != pick::Act::kNew && r.act != pick::Act::kEdit) return;
  Page p;
  std::vector<uint8_t> opd;
  if (!BodyFiles(base, r.character, &opd, &p.col) || !ReadBody(opd, &p.body)) {
    Sound(ctx, base, kSoundRefused);
    return;
  }
  // "Start from": the 8 colors, then the character's installed looks (not the saved palettes)
  std::vector<Row> rows(8);
  for (uint8_t c = 0; c < 8; ++c)
    if (!ReadRow(p.col, c, &rows[c])) {
      Sound(ctx, base, kSoundRefused);
      return;
    }
  const std::string color_word = Say(ctx, base, ForkText::kPaletteColor);
  for (uint8_t c = 0; c < 8; ++c) p.sources.push_back(color_word + " " + std::to_string(c + 1));
  const auto installed = looks::Installed();
  const std::string lang = pick::Language(ctx, base);
  size_t source = 0;
  for (const looks::Look* l : installed->Of(r.character)) {
    if (l->runtime) continue;
    const uint32_t at = looks::GuestPath(base, *l);
    std::vector<uint8_t> lopd, lcol;
    Row row;
    if (!at || !FilesAt(reinterpret_cast<const char*>(::hod::GuestAt(base, at)), &lopd, &lcol) ||
        !ReadRow(lcol, l->base, &row))
      continue;
    if (r.from.kind == pick::Kind::kLook && r.from.look == l->uuid) source = rows.size();
    rows.push_back(row);
    const std::string& n = looks::NameIn(*l, lang);
    p.sources.push_back(Drawable(ctx, base, n) ? n : l->name);
  }
  // where it starts
  std::string name;
  Row now = rows[r.from.base < 8 ? r.from.base : 0];
  p.color = r.from.base < 8 ? r.from.base : 0;
  if (r.from.kind == pick::Kind::kColor) source = p.color;
  if (r.from.kind == pick::Kind::kLook && source) now = rows[source];
  if (r.from.kind == pick::Kind::kSaved) {
    bool found = false;
    palette::Read([&](const palette::Set& s) {
      if (const palette::Palette* was = s.store.Find(r.from.palette)) {
        p.color = was->base;
        now = rows[was->base];
        Over(was->colors, 0, &now);
        if (r.act == pick::Act::kEdit) p.palette = was->uuid, name = was->name;
        found = true;
      }
    });
    if (!found) {
      Sound(ctx, base, kSoundRefused);
      return;
    }
    source = p.color;
  }
  if (p.palette.IsNil()) {
    const std::string word = Say(ctx, base, ForkText::kPaletteCustom);
    palette::Read([&](const palette::Set& s) { name = s.store.FreeName(r.character, word); });
  }
  p.obj = obj;
  p.character = r.character;
  const size_t sources = rows.size();
  p.editor.emplace(now, std::move(rows), source, std::move(name));
  if (g_draft && g_draft->character == r.character && g_draft->palette == p.palette)
    p.editor->Restore(g_draft->row, std::min(g_draft->source, sources - 1), g_draft->name);
  g_draft.reset();
  const uint32_t path = PreviewPath(base, r.character, p.color);
  p.sprite = path ? select::MakeBody(ctx, base, path) : 0;
  p.texels = Alloc(ctx, base, 16 + kTexels);
  g = std::move(p);
  Sound(ctx, base, kSoundAccept);
}

bool Update(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (g_box.at) {
    if (g_box.obj != obj) return false;
    if (L32(base, obj + kObjBox) != g_box.at) {  // (gone without an answer)
      g_box = {};
      return true;
    }
    const uint32_t answer = Call(ctx, base, &sub_823DDC70, {.r3 = g_box.at});
    if (!answer) return true;
    const Asked was = g_box;
    EndBox(ctx, base);
    if (answer != 1) {  // (B: back to the page or the picker)
      Sound(ctx, base, kSoundBack);
      return true;
    }
    if (was.leave) {
      Sound(ctx, base, kSoundBack);
      Shut(ctx, base, false);
    } else if (pick::Delete(ctx, base, obj, was.palette)) {
      Sound(ctx, base, kSoundAccept);
    } else {
      Sound(ctx, base, kSoundRefused);
    }
    return true;
  }
  if (!g.obj || g.obj != obj) return false;
  const uint64_t now = NowMs();
  const uint32_t pad = Pad(ctx, base);
  static const std::pair<uint32_t, Button> kButtons[] = {
      {kButtonA, Button::A}, {kButtonB, Button::B}, {kButtonX, Button::X}, {kButtonY, Button::Y}, {kButtonStart, Button::Start}};
  for (const auto& [code, button] : kButtons) {
    if (!Pressed(ctx, base, code, pad)) continue;
    if (g.typing) {
      Typed(ctx, base, g.typing->Press(button));
      return true;
    }
    Answer a = g.editor->Press(button, 0, now);
    if (button == Button::Y && a == Answer::Refused) a = g.editor->Press(Button::YHeld, 0, now);  // (again: all colors)
    Answered(ctx, base, a);
    return true;
  }
  if (g.typing) {
    for (const auto& [code, by] : {std::pair<uint32_t, int>{kButtonLB, 1}, {kButtonRB, -1}})
      if (Pressed(ctx, base, code, pad)) {
        Typed(ctx, base, g.typing->Turn(by));
        return true;
      }
  } else {
    PointAt(ctx, base, pad, now);
  }
  if (!g.typing && Pressed(ctx, base, kButtonLB, pad)) {
    g.show = !g.show;
    Sound(ctx, base, kSoundCursor);
    return true;
  }
  // (one direction a frame, as the picker reads them)
  for (const Dir d : {Dir::kLeft, Dir::kRight, Dir::kUp, Dir::kDown}) {
    if (!Says(ctx, base, &sub_823DC490, d)) continue;
    const bool fresh = Says(ctx, base, &sub_823DC3F8, d);
    if (!fresh && !Says(ctx, base, &sub_823DC528, d)) return true;
    g.repeats = fresh ? 0 : g.repeats + 1;
    const Button b = d == Dir::kLeft ? Button::Left : d == Dir::kRight ? Button::Right : d == Dir::kUp ? Button::Up : Button::Down;
    if (g.typing) {
      Typed(ctx, base, g.typing->Press(b));
      return true;
    }
    g.pointer.Hide();
    Answered(ctx, base, g.editor->Press(b, g.repeats, now));
    return true;
  }
  return true;
}

bool Draw(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (!g.obj || g.obj != obj) return false;
  const Editor& e = *g.editor;
  const uint64_t now = NowMs();
  Show(ctx, base, e.Drawn(now, g.show));
  for (size_t w = 0; w < g.words.size(); ++w)
    if (g.words[w].empty()) g.words[w] = Say(ctx, base, Fork(Word(w)));
  const std::string& source = e.Source() < g.sources.size() ? g.sources[e.Source()] : std::string();
  const Scene s = Build(e, [](Word w) { return g.words[size_t(w)]; }, source, g.typing ? &*g.typing : nullptr);
  Quads(ctx, base, s.quads, kQuadDepth);
  for (const Text& t : s.texts) Write(ctx, base, t);
  if (g.sprite && !base[g.sprite]) {
    uint32_t frame = 0;
    float offset = 0;
    Record(base, obj, &frame, &offset);
    const int k = SpriteScale(0);
    PF(base, g.sprite + 40, float(k)), PF(base, g.sprite + 44, float(k));
    P16(base, g.sprite + 84, g.color);
    PF(base, g.sprite + 96, kSpriteDepth);
    // (the picker's body stands (offset + 310) * 2 - 639 below its cursor's foot at scale 2: the same at scale k)
    const float x = OnPixel(kSpriteX, 0);
    const float y = OnPixel(kSpriteFoot + (offset * 2 + 620 - 639) * float(k) / 2, 0);
    Call(ctx, base, &sub_823D2648, {g.sprite, frame, uint32_t(int(x)), uint32_t(int(y)), 0, 0xFFFFFFFFu});
    if (frame != g.frame) {  // (once: the frame is the character's own and stays)
      g.frame = frame, g.pixels = {};
      g.pointer.Hide();
      FrameOf(base, g.character, frame, &g.pixels);
    }
    if (g.pointer.Shown()) Quads(ctx, base, PointerPicture(g.pointer.X(), g.pointer.Y(), x, float(int(y)), k), kPointerDepth - kLevelStep * float(kMark));
  }
  return true;
}

void Tick(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (g.obj == obj && g.sprite) Call(ctx, base, &sub_823D2520, {.r3 = g.sprite});
}

void Close(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (g_box.at && g_box.obj == obj) EndBox(ctx, base);
  if (g.obj == obj) Shut(ctx, base, true);
}

void Reset() {
  g = {};
  g_box = {};
  g_draft.reset();
  g_widths.clear();
}

bool IsOpen(uint32_t obj) { return obj && g.obj == obj; }

}  // namespace hod::chars::palette::page
