// openhod: the custom palette page's game side (src/hod/ports/palette_page_game.cpp) in a fake guest memory: the hooks it
// sets, opening on a color and on a saved palette, the quads and texts it draws, the preview texture written only when the
// colors change, input through the editor, START saving through the picker, Y's yes/no window then the delete, B's window
// with changes, the draft kept when the picker closes it, the Custom entry's picture and name, English when the font lacks
// a letter. Every game function is a fake that records what it is given.
#include "gen_harness.h"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "../chars/looks.h"
#include "../chars/looks_game.h"
#include "../chars/palette.h"
#include "../chars/palette_files.h"
#include "../chars/palette_game.h"
#include "../chars/palette_page.h"
#include "../chars/select.h"
#include "../ports/char_select.h"
#include "../ports/looks_label.h"
#include "../ports/looks_picker_game.h"
#include "../ports/palette_page_game.h"
#include "../textkeys.h"

using namespace hod;
using namespace hod::chars::palette;
namespace pick = hod::chars::looks::picker;
namespace page = hod::chars::palette::page;
using gen_harness::GuestMem;
using ids::Uuid;

#define CHECK(c) EXPECT(c, "%s", #c)

namespace {

constexpr u32 kImage = 0x82100000, kGame = 0x82930000;
constexpr u32 kObj = 0x71000000, kHeap = 0x72000000, kHeapSize = 0x800000, kStack = 0x7F000000, kStackSize = 0x40000;
constexpr u32 kTexture = 0x1234;

GuestMem* g_m = nullptr;
u32 g_next = kHeap;
u32 Alloc(u32 size) {
  const u32 a = g_next;
  g_next += (size + 15) & ~15u;
  std::memset(g_m->base() + a, 0, size);
  return a;
}
u32 Text(const std::string& s) {
  const u32 a = Alloc(u32(s.size() + 1));
  std::memcpy(g_m->base() + a, s.c_str(), s.size() + 1);
  return a;
}
float F(u32 a) {
  const u32 u = g_m->R32(a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
void WF(u32 a, float f) {
  u32 u;
  std::memcpy(&u, &f, 4);
  g_m->W32(a, u);
}

Uuid U(int n) {
  Uuid u;
  u.b[15] = uint8_t(n), u.b[6] = 0x40, u.b[8] = 0x80;
  return u;
}
const Uuid kChar = U(1), kLook = U(2);

void W16(std::vector<uint8_t>& b, size_t at, uint32_t v) { b[at] = uint8_t(v >> 8), b[at + 1] = uint8_t(v); }
void W32(std::vector<uint8_t>& b, size_t at, uint32_t v) { W16(b, at, v >> 16), W16(b, at + 2, v & 0xFFFF); }
// A small body (as test_palette_files.cpp's): one frame, two parts on palette 0.
std::vector<uint8_t> Opd() {
  std::vector<uint8_t> b(0x50, 0);
  const size_t sizes[5] = {16, 232, 16 + 38, 16 + 45 + 8 + 44, 16};
  size_t at = b.size();
  b[8] = 0x0F;
  W16(b, 0x18, 5);
  for (size_t i = 0; i < 5; ++i) W32(b, 0x24 + 8 * i, uint32_t(at)), W32(b, 0x28 + 8 * i, uint32_t(sizes[i])), at += sizes[i];
  b.resize(at, 0x11);
  W32(b, 0x20, uint32_t(at));
  const size_t s1 = 0x50 + 16;
  std::memcpy(&b[s1 + 5], "\x0a" "p_test.col", 11);
  const size_t s3 = s1 + 232 + 54;
  W16(b, s3, 1);
  W16(b, s3 + 16 + 39, 1), W16(b, s3 + 16 + 41, 2);
  b[s3 + 16 + 45 + 8 + 14] = 0, b[s3 + 16 + 45 + 8 + 22 + 14] = 0;
  return b;
}
std::vector<uint8_t> Col(int seed) {
  std::vector<uint8_t> c(kColSize, 0);
  for (size_t i = 0; i < 4096; ++i) {
    for (size_t k = 0; k < 3; ++k) c[kColHead + i * 4 + k] = uint8_t((i * 7 + k * 31 + seed * 13) & 0xFF);
    c[kColHead + i * 4 + 3] = uint8_t(i % 16 ? 0 : 15);
  }
  return c;
}

// ---- what the fakes saw ----
struct Packet {
  u32 at, vertices;
  float depth;
};
std::vector<Packet> g_packets;
struct Label {
  std::string text;
  float x, y, z;
};
std::vector<Label> g_labels;
std::vector<u32> g_sounds, g_freed, g_frames, g_box_ended;
struct Write {
  u32 texture, desc;
  std::vector<uint8_t> texels;
};
std::vector<Write> g_writes;
int g_btn = 0, g_dir = 0, g_fresh = 0, g_composed = 0;
double g_right = 0, g_up = 0;
u32 g_answer = 0;
std::string g_lang = "en";
std::vector<Palette> g_saved;
std::vector<Uuid> g_deleted;
pick::Opener g_opener = nullptr;
pick::PageHooks g_hooks;
u32 g_sprites = 0;

}  // namespace

// ---- the game's functions ----
#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(sub_8223C9E0) {
  CHECK(ctx.r3.u32 == 13 && ctx.r5.u32 == 0 && ctx.r6.u32 == 10 && ctx.r4.u32 % 4 == 0 && ctx.r4.u32 <= 256);
  CHECK(F(ctx.r8.u32) == 0 && F(ctx.r8.u32 + 4) == 0);
  const u32 v = Alloc(40 * ctx.r4.u32);
  g_packets.push_back({v, ctx.r4.u32, float(ctx.f1.f64)});
  ctx.r3.u64 = v;
}
FAKE(sub_82222A60) { g_freed.push_back(ctx.r3.u32); }
FAKE(sub_82223348) { ctx.r3.u64 = kGame; }
FAKE(sub_82445228) { ctx.r3.u64 = int(ctx.r3.u32) == g_btn; }
FAKE(sub_82445318) {
  CHECK(ctx.r3.u32 == 1);
  ctx.f1.f64 = g_right;
}
FAKE(sub_82445380) {
  CHECK(ctx.r3.u32 == 1);
  ctx.f1.f64 = g_up;
}
FAKE(sub_823D2520) {}
FAKE(sub_823D2648) { g_frames.push_back(ctx.r3.u32); }
FAKE(sub_823DC270) { g_sounds.push_back(ctx.r3.u32); }
FAKE(sub_823DC3F8) { ctx.r3.u64 = int(ctx.r3.u32) == g_dir && g_fresh; }
FAKE(sub_823DC490) { ctx.r3.u64 = int(ctx.r3.u32) == g_dir; }
FAKE(sub_823DC528) { ctx.r3.u64 = int(ctx.r3.u32) == g_dir; }
FAKE(sub_825FC4B0) {
  CHECK(ctx.r3.u32 == g_m->R32(0x828F5778 + 4));
  ctx.r3.u64 = Alloc(ctx.r4.u32);
}
FAKE(sub_825FC588) {}
FAKE(sub_823DDBA0) { g_m->W32(ctx.r3.u32, Alloc(64)); }
// As the game's: no answer before the window was updated for 0.3 s; ended: its record gone.
FAKE(sub_823DDC70) { ctx.r3.u64 = F(g_m->R32(ctx.r3.u32) + 28) >= 0.3f ? g_answer : 0; }
FAKE(sub_823DBB88) {
  CHECK(g_m->R32(ctx.r3.u32) != 0);  // (never twice)
  g_m->W32(ctx.r3.u32, 0);
  g_box_ended.push_back(ctx.r3.u32);
}
FAKE(sub_826163F0) {
  CHECK(ctx.r4.u32 == 1 && ctx.r5.u32 == 1);
  const u32 d = ctx.r6.u32;
  Write w{ctx.r3.u32, d, {}};
  CHECK(g_m->R32(d) == 16384 && g_m->R32(d + 4) == 16384);
  w.texels.assign(g_m->base() + g_m->R32(d + 8), g_m->base() + g_m->R32(d + 8) + 16384);
  g_writes.push_back(std::move(w));
}

// ---- the fork's functions the page calls ----
namespace hod::chars::looks::picker {
int GlyphWidth(PPCContext&, uint8_t*, uint32_t code) { return code < 0x80 ? 10 : -1; }
std::string Language(PPCContext&, uint8_t*) { return g_lang; }
void DrawLabelAt(PPCContext&, uint8_t*, uint32_t which, float z, float x, float y, const std::string& text, float, uint32_t color) {
  CHECK(which == kLabelTitle);
  // (the scene's color, not the label's own black; a button's letter alone is black, on its picture)
  CHECK((color & 0xFF) == 0xFF && (color == kLabelBlack) == (y > 1000 && y < 1014));
  g_labels.push_back({text, x, y, z});
}
void SetOpener(Opener fn) { g_opener = fn; }
void SetPage(const PageHooks& h) { g_hooks = h; }
bool Save(PPCContext&, uint8_t*, uint32_t obj, palette::Palette p) {
  CHECK(obj == kObj);
  g_saved.push_back(p);
  return palette::Save(std::move(p));
}
bool Delete(PPCContext&, uint8_t*, uint32_t, const Uuid& palette) {
  g_deleted.push_back(palette);
  return palette::Delete(palette);
}
}  // namespace hod::chars::looks::picker
namespace hod::chars::select {
uint32_t MakeBody(PPCContext&, uint8_t*, uint32_t path) {
  CHECK(std::string(reinterpret_cast<const char*>(g_m->base() + path)) == "data/opd/player/c/upreview.opd");
  ++g_sprites;
  // a body that is loaded: byte 0 clear, its palette's texture at the end of the chain (+12, +36, +8, +40, +4)
  const u32 s = Alloc(256), resource = Alloc(64), holder = Alloc(16), record = Alloc(64), material = Alloc(16);
  g_m->W32(s + 12, resource), g_m->W32(resource + 36, holder), g_m->W32(holder + 8, record);
  g_m->W32(record + 40, material), g_m->W32(material + 4, kTexture);
  return s;
}
uint32_t RowTable(uint8_t*, uint32_t) { return 0; }
}  // namespace hod::chars::select
namespace hod::chars::looks {
uint32_t GuestPath(uint8_t*, const Look& l) { return Text("package3:data/opd/player/l/" + l.name + ".opd"); }
}  // namespace hod::chars::looks
namespace hod::chars::palette {
bool BodyFiles(uint8_t*, const Uuid& character, std::vector<uint8_t>* opd, std::vector<uint8_t>* col) {
  if (character != kChar) return false;
  *opd = Opd(), *col = Col(0);
  return true;
}
bool FilesAt(const std::string& path, std::vector<uint8_t>* opd, std::vector<uint8_t>* col) {
  CHECK(path == "package3:data/opd/player/l/Blue.opd");
  *opd = Opd(), *col = Col(5);
  return true;
}
// Two pixels: color 5 on the left, color 9 on the right.
bool FrameOf(uint8_t*, const Uuid& character, uint32_t, FramePixels* out) {
  CHECK(character == kChar);
  ++g_composed;
  out->x = -1, out->y = -1, out->w = 2, out->h = 1, out->colors = {5, 9};
  return true;
}
uint32_t PreviewPath(uint8_t*, const Uuid& character, uint8_t) {
  CHECK(character == kChar);
  return Text("data/opd/player/c/upreview.opd");
}
}  // namespace hod::chars::palette

namespace {

PPCContext Ctx() { return gen_harness::NewContext(kStack + kStackSize - 0x100); }
void Clear() {
  g_packets.clear(), g_labels.clear(), g_sounds.clear(), g_freed.clear(), g_frames.clear(), g_writes.clear();
  g_box_ended.clear();
}
bool Heard(u32 id) { return std::find(g_sounds.begin(), g_sounds.end(), id) != g_sounds.end(); }
bool Labeled(const std::string& s) {
  return std::any_of(g_labels.begin(), g_labels.end(), [&](const Label& l) { return l.text == s; });
}
Row RowOf(const std::vector<uint8_t>& col, uint32_t r) {
  Row row;
  ReadRow(col, r, &row);
  return row;
}
std::vector<uint8_t> Expect(const Row& row, uint8_t color) {
  BodyInfo info;
  ReadBody(Opd(), &info);
  return PreviewTexels(info, Col(0), color, FromRow(row));
}
pick::Request Req(pick::Act act, pick::Kind kind, uint8_t color, Uuid look = {}, Uuid palette = {}) {
  pick::Request r;
  r.act = act, r.character = kChar;
  r.from.kind = kind, r.from.base = color, r.from.look = look, r.from.palette = palette;
  return r;
}
// Character Select's frames: the window at [obj + 356] alone is updated.
void Frames(int n) {
  const u32 box = g_m->R32(kObj + 356), rec = box ? g_m->R32(box) : 0;
  if (rec) WF(rec + 28, F(rec + 28) + float(n) / 60);
}
void Press(int button) {
  PPCContext c = Ctx();
  g_btn = button;
  CHECK(g_hooks.update(c, g_m->base(), kObj));
  g_btn = 0;
}
void Step(int dir, bool fresh) {
  PPCContext c = Ctx();
  g_dir = dir, g_fresh = fresh;
  CHECK(g_hooks.update(c, g_m->base(), kObj));
  g_dir = 0, g_fresh = 0;
}
void DrawPage() {
  PPCContext c = Ctx();
  CHECK(g_hooks.draw(c, g_m->base(), kObj));
}

void Hooks() {
  CHECK(g_opener == &page::Open && g_hooks.update == &page::Update && g_hooks.draw == &page::Draw &&
        g_hooks.tick == &page::Tick && g_hooks.close == &page::Close && g_hooks.reset == &page::Reset &&
        g_hooks.custom_picture && g_hooks.custom_name && g_hooks.open && !g_hooks.open(kObj));
  PPCContext c = Ctx();
  CHECK(!g_hooks.update(c, g_m->base(), kObj) && !g_hooks.draw(c, g_m->base(), kObj));  // (nothing open)
  CHECK(g_hooks.custom_name(c, g_m->base()) == "Custom");
  g_hooks.custom_picture(c, g_m->base(), 800, 639);
  size_t quads = 0;
  for (const Packet& p : g_packets) {
    quads += p.vertices / 4;
    CHECK(p.depth > 1.0f && p.depth < 1.5f);
  }
  CHECK(quads == page::CustomPicture(800, 639).size());
  Clear();
}

void NewFromColor() {
  PPCContext c = Ctx();
  g_opener(c, g_m->base(), kObj, Req(pick::Act::kNew, pick::Kind::kColor, 3));
  CHECK(page::IsOpen(kObj) && g_sprites == 1 && Heard(4));
  CHECK(g_hooks.open(kObj) && !g_hooks.open(kObj + 4) && !g_hooks.open(0));
  Clear();
  DrawPage();
  // the preview's texture gets color 3's row, once
  CHECK(g_writes.size() == 1 && g_writes[0].texture == kTexture && g_writes[0].texels == Expect(RowOf(Col(0), 3), 3));
  // the scene's quads, each vertex as sub_8223D138 fills them
  const Editor e(RowOf(Col(0), 3), {}, 0);
  const page::Scene s = page::Build(e, [](page::Word) { return std::string("x"); }, "");
  size_t quads = 0;
  for (const Packet& p : g_packets) {
    quads += p.vertices / 4;
    CHECK(p.depth >= 6.0f && p.depth < 6.6f);
  }
  CHECK(quads == s.quads.size());
  const Packet& dim = g_packets[0];
  CHECK(F(dim.at) == -1000 && F(dim.at + 4) == -500 && F(dim.at + 8) == F(0x821030C4) && F(dim.at + 12) == F(0x82102FDC) &&
        g_m->R32(dim.at + 28) == s.quads[0].c[0]);
  // the texts: the title in the middle, the name, the start entry, all in front of the quads
  CHECK(Labeled("Custom palette") && Labeled("Custom 1") && Labeled("Color 4") && Labeled(page::Hex(e.Now()[1])));
  for (const Label& l : g_labels) CHECK(l.z > 6.6f);
  for (const Label& l : g_labels)
    if (l.text == "Custom palette") CHECK(l.x == 960);
  // the left-aligned "Colors": its middle half its width (6 letters of 10 at 0.8) right of the labels' edge
  for (const Label& l : g_labels)
    if (l.text == "Colors") CHECK(l.x == page::kLabelX + 6 * 10 * 0.8f / 2);
  // the large sprite at scale 6 with color 3's row
  CHECK(g_frames.size() == 1);
  const u32 sprite = g_frames[0];
  CHECK(F(sprite + 40) == 6 && F(sprite + 44) == 6 && g_m->R8(sprite + 85) == 3 && F(sprite + 96) == 6.6f);
  Clear();
  DrawPage();
  CHECK(g_writes.empty());  // (nothing changed: no write)

  // A: to the sliders; right: more hue; the next draw writes the new row
  Press(13);
  CHECK(g_sounds == std::vector<u32>{1});
  Step(4, true);
  CHECK(g_sounds.back() == 2);
  Clear();
  DrawPage();
  CHECK(g_writes.size() == 1 && g_writes[0].texels != Expect(RowOf(Col(0), 3), 3));
  // START: saved through the picker, with the colors now, its base and its name; the page closes and frees its sprite
  Press(5);
  CHECK(g_saved.size() == 1 && !page::IsOpen(kObj) && g_freed == std::vector<u32>{sprite});
  const Palette& p = g_saved[0];
  CHECK(p.character == kChar && p.base == 3 && p.name == "Custom 1" && !p.uuid.IsNil() && (p.uuid.b[6] >> 4) == 4 &&
        p.colors.size() == 15 && p.colors.at({0, 1}) != RowOf(Col(0), 3)[1]);
  CHECK(Heard(4));
  Clear();
}

void EditDelete() {
  const Uuid saved = g_saved[0].uuid;
  PPCContext c = Ctx();
  // X on it: the page on the saved palette, its name, its colors
  g_opener(c, g_m->base(), kObj, Req(pick::Act::kEdit, pick::Kind::kSaved, 3, {}, saved));
  CHECK(page::IsOpen(kObj));
  DrawPage();
  Row row = RowOf(Col(0), 3);
  Over(g_saved[0].colors, 0, &row);
  CHECK(g_writes.size() == 1 && g_writes[0].texels == Expect(row, 3) && Labeled("Custom 1"));
  // a change, then B: the yes/no window; B in it: back on the page; A: left without saving
  Press(16);  // (Y: this color as it opened: nothing to change, so all of them: refused, they are as opened)
  Press(15);  // (X: nothing to undo)
  CHECK(std::count(g_sounds.begin(), g_sounds.end(), 3u) == 2);
  Step(4, true);  // (the next color)
  Press(13);
  Step(4, true);
  Press(13);
  Press(14);
  CHECK(page::IsOpen(kObj));
  const u32 box_text = textkeys::ForkId(textkeys::ForkText::kPaletteLeaveAsk);
  bool asked = false;
  for (u32 a = kHeap; a < g_next; a += 4)
    if (g_m->R32(a) == box_text && g_m->R32(a + 24) == 2 && g_m->R8(a + 8) == 1 && g_m->R32(a + 12) == 0x5A5A) asked = true;
  CHECK(asked);
  g_answer = 2;
  Press(0);
  CHECK(page::IsOpen(kObj) && g_box_ended.empty());  // (just opened)
  Frames(20);
  g_answer = 0;
  Press(0);
  CHECK(page::IsOpen(kObj) && g_box_ended.empty());
  g_answer = 2;
  Press(0);
  CHECK(g_m->R32(kObj + 356) == 0);
  CHECK(page::IsOpen(kObj) && g_box_ended.size() == 1);
  Press(14);
  Frames(20);
  g_answer = 1;
  Press(0);
  CHECK(!page::IsOpen(kObj) && g_saved.size() == 1 && g_box_ended.size() == 2);
  g_answer = 0;
  Clear();
  // Y on it in the picker: the delete window, then the delete
  g_opener(c, g_m->base(), kObj, Req(pick::Act::kDelete, pick::Kind::kSaved, 3, {}, saved));
  CHECK(!page::IsOpen(kObj) && g_hooks.open(kObj));  // (the window counts: the lobby's panel stays shut behind it)
  const u32 ask = textkeys::ForkId(textkeys::ForkText::kPaletteDeleteAsk);
  asked = false;
  for (u32 a = kHeap; a < g_next; a += 4)
    if (g_m->R32(a) == ask && g_m->R32(a + 24) == 2) asked = true;
  CHECK(asked);
  PPCContext d = Ctx();
  CHECK(!g_hooks.draw(d, g_m->base(), kObj));  // (the picker draws under the window)
  Press(0);
  CHECK(g_deleted.empty());
  Frames(20);
  g_answer = 1;
  Press(0);
  g_answer = 0;
  CHECK(g_deleted.size() == 1 && g_deleted[0] == saved && g_box_ended.size() == 1);
  hod::chars::palette::Read([](const hod::chars::palette::Set& s) { CHECK(s.store.All().empty()); });
  PPCContext e = Ctx();
  CHECK(!g_hooks.open(kObj) && !g_hooks.update(e, g_m->base(), kObj));  // (all closed: the picker reads its buttons again)
  Clear();
  // the picker closes under the window: ended once; the object's end freed it first: left alone
  const auto ask_delete = [&] { g_opener(c, g_m->base(), kObj, Req(pick::Act::kDelete, pick::Kind::kSaved, 3, {}, saved)); };
  ask_delete();
  CHECK(g_m->R32(kObj + 356) != 0);
  g_hooks.close(c, g_m->base(), kObj);
  CHECK(g_box_ended.size() == 1 && g_m->R32(kObj + 356) == 0 && !g_hooks.open(kObj));
  ask_delete();
  g_m->W32(kObj + 356, 0);
  g_hooks.close(c, g_m->base(), kObj);
  CHECK(g_box_ended.size() == 1 && !g_hooks.open(kObj));
  // the game's own window is up: no second one
  g_m->W32(kObj + 356, 0x1234);
  ask_delete();
  CHECK(!g_hooks.open(kObj) && g_m->R32(kObj + 356) == 0x1234 && Heard(3));
  g_m->W32(kObj + 356, 0);
  Clear();
}

void FromLookAndDraft() {
  PPCContext c = Ctx();
  // X on the installed look: it starts from the look's row; "Start from" names it
  g_opener(c, g_m->base(), kObj, Req(pick::Act::kNew, pick::Kind::kLook, 2, kLook));
  CHECK(page::IsOpen(kObj));
  DrawPage();
  CHECK(g_writes.size() == 1 && g_writes[0].texels == Expect(RowOf(Col(5), 2), 2) && Labeled("Blue"));
  // a change, then the picker closes (the lobby): the sprite goes, the colors stay as a draft for the next time
  Press(13);
  Step(3, true);
  Clear();
  DrawPage();
  const std::vector<uint8_t> changed = g_writes.at(0).texels;
  g_hooks.close(c, g_m->base(), kObj);
  CHECK(!page::IsOpen(kObj) && g_freed.size() == 1);
  Clear();
  g_opener(c, g_m->base(), kObj, Req(pick::Act::kNew, pick::Kind::kLook, 2, kLook));
  DrawPage();
  CHECK(g_writes.size() == 1 && g_writes[0].texels == changed);
  g_hooks.close(c, g_m->base(), kObj);
  g_hooks.reset();
  Clear();
}

void PointAndName() {
  g_saved.clear();
  PPCContext c = Ctx();
  g_opener(c, g_m->base(), kObj, Req(pick::Act::kNew, pick::Kind::kColor, 3));
  g_composed = 0;
  DrawPage();
  DrawPage();
  CHECK(g_composed == 1);  // (once for the frame)
  const auto marks = [] {
    return std::count_if(g_packets.begin(), g_packets.end(), [](const Packet& p) { return p.depth > 6.6f; });
  };
  CHECK(marks() == 0);
  const Row row = RowOf(Col(0), 3);
  // the right stick: the pointer comes up (color 1 isn't in the frame: in its middle), then color 5 to the left of it
  g_right = -1;
  Press(0);
  Clear();
  DrawPage();
  CHECK(marks() == 2 && Labeled(page::Hex(row[9])));
  for (const Packet& p : g_packets) CHECK(p.depth < 7.0f);
  for (int i = 0; i < 400 && !Labeled(page::Hex(row[5])); ++i) {
    Press(0);
    Clear();
    const auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(2);
    while (std::chrono::steady_clock::now() < until) {}
    DrawPage();
  }
  CHECK(Labeled(page::Hex(row[5])));
  g_right = 0;
  // the d-pad hides it
  Step(2, true);
  Clear();
  DrawPage();
  CHECK(marks() == 0);
  // down to the name, A: the letter grid; the stick does nothing there
  Step(2, true), Step(2, true);
  Clear();
  Press(13);
  CHECK(Heard(4));
  g_right = 1;
  Press(0);
  g_right = 0;
  Clear();
  DrawPage();
  CHECK(Labeled("Custom 1_") && Labeled("Q") && !Labeled("Hue") && Labeled("1/2") && marks() == 0);
  Press(15);  // (X: the last letter away)
  Press(13);  // A
  Press(7);   // LB: small letters
  Press(13);  // a
  Clear();
  DrawPage();
  CHECK(Labeled("Custom Aa_") && Labeled("q") && Labeled("2/2"));
  Press(14);  // B: as it was
  Clear();
  DrawPage();
  CHECK(Labeled("Custom 1") && Labeled("Hue") && page::IsOpen(kObj));
  Press(13);
  Press(15);
  Press(13);
  Press(5);  // START: done, the page stays open
  CHECK(page::IsOpen(kObj) && g_saved.empty());
  Clear();
  DrawPage();
  CHECK(Labeled("Custom A") && g_writes.empty());
  // the picker closes: the name is in the draft too; START saves it
  g_hooks.close(c, g_m->base(), kObj);
  g_opener(c, g_m->base(), kObj, Req(pick::Act::kNew, pick::Kind::kColor, 3));
  Clear();
  DrawPage();
  CHECK(Labeled("Custom A"));
  Press(5);
  CHECK(!page::IsOpen(kObj) && g_saved.size() == 1 && g_saved[0].name == "Custom A" && g_saved[0].colors == FromRow(row));
  // only the name of a saved one changed: saved under the same UUID, its colors as they were
  const Uuid id = g_saved[0].uuid;
  g_opener(c, g_m->base(), kObj, Req(pick::Act::kEdit, pick::Kind::kSaved, 3, {}, id));
  for (int i = 0; i < 3; ++i) Step(2, true);
  Press(13);
  Press(13);
  Press(5);
  Press(5);
  CHECK(g_saved.size() == 2 && g_saved[1].uuid == id && g_saved[1].name == "Custom AA" && g_saved[1].colors == g_saved[0].colors);
  Clear();
}

void Japanese() {
  g_lang = "ja";  // (the fake font has no letter above 0x7F: every word in English)
  PPCContext c = Ctx();
  g_opener(c, g_m->base(), kObj, Req(pick::Act::kNew, pick::Kind::kColor, 0));
  DrawPage();
  CHECK(Labeled("Custom palette") && Labeled("Color 1") && Labeled("Custom 1"));
  g_hooks.close(c, g_m->base(), kObj);
  g_lang = "en";
  Clear();
}

}  // namespace

int main() {
  GuestMem m;
  g_m = &m;
  m.Map(kImage, 0x10000);
  WF(0x821030C4, 0.5f), WF(0x82102FDC, 1.0f);
  m.Map(0x828F5000, 0x1000);
  m.W32(0x828F5778 + 4, 0x4E4E);
  m.Map(kGame, 0x1000);
  m.Map(kObj, 0x1000);
  m.W32(kObj + 296, 0x5A5A);
  m.Map(kHeap, kHeapSize);
  m.Map(kStack, kStackSize);
  // the character's installed look "Blue" on base 2
  chars::looks::Look l;
  l.uuid = kLook, l.character = kChar, l.name = "Blue", l.base = 2, l.package = 3, l.body = "data/opd/player/l/Blue.opd";
  hod::chars::palette::Arm(std::make_shared<const chars::looks::List>(std::vector<chars::looks::Look>{l}, nullptr));

  Hooks();
  NewFromColor();
  EditDelete();
  FromLookAndDraft();
  PointAndName();
  Japanese();
  if (g_fail) {
    std::printf("test_palette_page_game: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_palette_page_game: all passed\n");
  return 0;
}
