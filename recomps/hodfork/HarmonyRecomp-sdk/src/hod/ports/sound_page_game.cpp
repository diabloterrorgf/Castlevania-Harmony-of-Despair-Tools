// openhod: the game's Sound Settings with the rows "Output device" and "Character voices" (sound_page.h, ../../sound_page.h).
//
// The left page: Music, SFX, Voices, Play All SFX, Output device, Character voices, a line
// each, 48 apart as the tracks on the right page; under them the chapters' music in its frame, Defaults and Done where they
// were. The game's rows stood 53 apart, with "Off" on a line of its own, and "Music Settings" above the frame: that text is
// gone, and its place in the cursor's order is the frame itself.
//
// The page's builder, help, draw, "Defaults" and release are the game's own functions with ours around them; the constructor and
// the update are copy-ports (make_ports.py) that ask Arrange, Step and Input. The page is the same one from the title, the gear menu
// and a stage. A row is written at once (the SDK goes over to the other device while the music plays; the next line a character
// says goes by the voices' choice) and saved with the settings file when the page closes. Android has no row for the device: the
// phone decides where its sound goes.
#include "sound_page.h"

#include <algorithm>
#include <map>
#include <mutex>
#include <string>

#include <rex/apu/audio_system.h>
#include <rex/logging/log_category.h>
#include <rex/platform.h>
#include <rex/ppc/hook.h>
#include <rex/settings_registry.h>

#include "../../sound_page.h"
#include "../texts.h"
#include "../../ui_overlays.h"
#include "../chars/looks_picker.h"
#include "guest_ui.h"
#include "harmonyrecomp_funcs.h"
#include "looks_label.h"

namespace hod::soundpage {

namespace {

namespace gui = hod::gui;
namespace pick = hod::chars::looks::picker;
using harmony::sound::Now;
using harmony::sound::State;
using harmony::sound::Texts;

constexpr const char* kKey = "apu.output_device", *kVoicesKey = "harmony.character_voices";
constexpr bool kHasDevice = !REX_PLATFORM_ANDROID;

// Places in the page tables' 1920x1080 units (the builder sub_823F1840: 43 places from 0x828F98E8).
constexpr float kX = 528.0f, kValueX = 912.0f;  // the labels; the middle between the arrows, as "Off" has it
constexpr float kFirstY = 262.0f, kPitch = 48.0f;
constexpr float RowY(int line) { return kFirstY + kPitch * static_cast<float>(line); }
constexpr float kHandDown = 8.0f;  // (this page's hand is 12 above its row, not 20)
constexpr float kChapterY = 610.0f, kChapterPitch = 100.0f;  // the first chapter in the frame, and the next
constexpr int kDeviceLine = 4, kVoicesLine = kHasDevice ? 5 : 4;

constexpr float kScale = 1.5f;  // the letters of every row here
// Of letters' widths, which the game draws about 0.87 as wide (its pictures): a label ends before the arrow at about 760, a
// value has 270 between the arrows, and keeps 9 free on each side. What is wider is drawn narrower, down to kNarrowest; a device's name is cut after that.
constexpr float kLabelRoom = 255.0f, kValueRoom = 270.0f, kNarrowest = 0.79f;
constexpr gui::TextStyle kLabelStyle{1, 0, kScale, kScale, -50, gui::kSizeFont1}, kValueStyle{1, 1, kScale, kScale, -50, gui::kSizeFont1};
constexpr uint32_t kInk = 0x000000FFu, kGrey = 0x606060FFu, kRed = 0xFF0000FFu;  // (as the game's own)

// The game's widgets that get another place: the index in the block, its line, x, and how far its place was from its row's.
struct Moved {
  int widget, line;
  float x, up;
};
constexpr Moved kMoved[] = {{4, 0, 528, 0},  {5, 1, 528, 0},  {6, 2, 528, 0},  {2, 3, 528, 0},      // the labels
                            {11, 0, 527, 1}, {12, 1, 527, 1}, {13, 2, 527, 1}, {9, 3, 527, 1},      // their red copies
                            {16, 0, 1120, 0}, {17, 1, 1120, 0}, {18, 2, 1120, 0}, {19, 3, 912, 0}};  // the numbers, On / Off
constexpr float kOldY[] = {270.0f, 323.0f, 376.0f, 468.0f};  // where the arrows of the sliders and of "Off" are made
constexpr uint32_t kSliderY = 0x82924FA0;  // three floats, set once at the game's start: the page makes its sliders and draws their marks by them
constexpr int kMusicLabel = 3, kMusicCopy = 10, kChapterCopy = 26;  // "Music Settings"; the red copy of the chosen chapter's track
constexpr int kSwitchLabel = 2, kSwitchCopy = 9;  // "Play All SFX" and its red copy
constexpr uint32_t kArrows = 188, kSwitchArrows = kArrows + 4 * 3;  // a pair of arrows for each slider and for "Off"

struct Row {
  int32_t cursor = 0;
  float y = 0;
  uint32_t label = 0, copy = 0, value = 0;  // widgets; the copy is the red one of the chosen row
  Texts shown;
};
struct Page {
  Row device{kRow, RowY(kDeviceLine)}, voices{kVoicesRow, RowY(kVoicesLine)};
  Now now;
  bool changed = false;  // the file is to be saved
  int hand_line = -1;    // the line of the chapters' frame that the options' hand was put at; -1: at none
  Row& At(int32_t cursor) { return cursor == kVoicesRow ? voices : device; }
};
std::mutex g_mu;  // (only the book's thread touches pages; Forget runs before a launch)
std::map<uint32_t, Page> g_pages;

std::map<uint64_t, int> g_widths;  // font << 32 | letter -> width; -1: the font has none

int Width(PPCContext& c, uint8_t* b, uint32_t font, uint32_t code) {
  const auto [it, fresh] = g_widths.try_emplace(uint64_t{font} << 32 | code, 0);
  if (fresh) it->second = code == ' ' ? 15 : pick::GlyphWidthIn(c, b, font, code);  // (a space is no letter: its width in font 1)
  return it->second;
}

harmony::sound::Fonts Fonts(PPCContext& c, uint8_t* b) {
  harmony::sound::Fonts f;
  f.has = [&c, b](char32_t code) { return code < 0x10000 && Width(c, b, 0, code) >= 0 && Width(c, b, 1, code) >= 0; };
  f.width = [&c, b](const std::string& s) {
    int w = 0;
    for (const uint32_t code : pick::Decode(s)) w += std::max(Width(c, b, 1, code), 0);
    return static_cast<int>(static_cast<float>(w) * kScale);
  };
  f.room = static_cast<int>(kValueRoom / kNarrowest);
  return f;
}

// A setting's text, and whether it was chosen outside the settings file.
struct Chosen {
  bool there = false, fixed = false;
  std::string text;
};
Chosen Setting(const char* key) {
  Chosen c;
  if (const auto setting = rex::GetSettingsRegistry().Find(key)) {
    const auto layer = (*setting)->GetLayer();
    c.there = true;
    c.fixed = layer == rex::SettingLayer::kEnvironment || layer == rex::SettingLayer::kCommandLine ||
              layer == rex::SettingLayer::kLock;
    c.text = (*setting)->GetText();
  }
  return c;
}

Now Read() {
  Now now;
  const Chosen setting = Setting(kKey);
  now.fixed = setting.fixed;
  if (rex::apu::IAudioSystem* audio = REX_AUDIO()) {
    const rex::apu::AudioOutput out = audio->GetOutput();
    for (const auto& d : out.devices) now.devices.push_back({d.id, d.name});
    now.chosen = {out.chosen.id, out.chosen.name};
    switch (out.state) {
      case rex::apu::AudioOutput::State::kDefault: now.state = State::kDefault; break;
      case rex::apu::AudioOutput::State::kChosen: now.state = State::kChosen; break;
      case rex::apu::AudioOutput::State::kMissing: now.state = State::kMissing; break;
      case rex::apu::AudioOutput::State::kFailed: now.state = State::kFailed; break;
    }
  }
  return setting.there ? harmony::sound::Asked(std::move(now), setting.text) : now;
}

void Help(PPCContext& c, uint8_t* b, uint32_t data, const std::string& text) {
  const uint32_t help = gui::L32(b, data + 0);
  gui::SetText(c, b, help, text);
  if (help) gui::Call(c, b, sub_823DC8B8, help);
}

bool Ours(int32_t cursor) { return cursor == kVoicesRow || (kHasDevice && cursor == kRow); }

// How wide a text is drawn so that it fits its room.
float ScaleOf(const harmony::sound::Fonts& fonts, const std::string& text, float room) {
  const float w = static_cast<float>(fonts.width(text));
  return w > room ? kScale * std::max(room / w, kNarrowest) : kScale;
}

// A row's texts, when they changed. The help line only while the cursor is on it.
void Write(PPCContext& c, uint8_t* b, uint32_t data, Row& row, const Texts& t, const harmony::sound::Fonts& fonts, bool force) {
  if (!force && t == row.shown) return;
  if (force || t.label != row.shown.label) {
    const float scale = ScaleOf(fonts, t.label, kLabelRoom);
    for (const uint32_t w : {row.label, row.copy}) {
      gui::SetText(c, b, w, t.label);
      gui::ScaleX(b, w, scale);
    }
  }
  if (force || t.value != row.shown.value) {
    gui::SetText(c, b, row.value, t.value);
    gui::ScaleX(b, row.value, ScaleOf(fonts, t.value, kValueRoom));
  }
  if (force || t.out != row.shown.out) gui::Colour(c, b, row.value, t.out ? kGrey : kInk);
  const bool help = t.help != row.shown.help && gui::L32(b, data + 248) == 0 &&
                    static_cast<int32_t>(gui::L32(b, data + 252)) == row.cursor;
  row.shown = t;
  if (help) Help(c, b, data, t.help);
}

void Refresh(PPCContext& c, uint8_t* b, uint32_t data, Page& p, bool force) {
  const harmony::sound::Fonts fonts = Fonts(c, b);
  const Chosen voices = Setting(kVoicesKey);
  Write(c, b, data, p.voices, harmony::sound::VoicesView(voices.text, voices.fixed), fonts, force);
  if (!kHasDevice) return;
  Now now = Read();
  if (!force && now == p.now) return;
  p.now = std::move(now);
  Write(c, b, data, p.device, harmony::sound::View(p.now, fonts), fonts, force);
}

// The game's rows on their new lines: the texts, and the arrows, each drawn at the place in its record (x, y).
void MoveRows(PPCContext& c, uint8_t* b, uint32_t data) {
  for (const Moved& m : kMoved) gui::Move(c, b, gui::L32(b, data + 4 * m.widget), m.x, RowY(m.line) - m.up);
  for (uint32_t i = 0; i < 4; ++i) {
    const uint32_t pair = gui::L32(b, data + kArrows + 4 * i);
    if (!pair) continue;
    for (const uint32_t side : {0u, 4u}) {
      const uint32_t icon = gui::L32(b, pair + side), rec = icon ? gui::L32(b, icon) : 0;
      if (rec) gui::SF(b, rec + 4, gui::LF(b, rec + 4) + RowY(static_cast<int>(i)) - kOldY[i]);
    }
  }
}

// The arrows of one of our rows: the ones of Play All SFX, drawn once more on its line.
void Arrows(PPCContext& c, uint8_t* b, uint32_t data, float y) {
  const uint32_t pair = gui::L32(b, data + kSwitchArrows);
  if (!pair) return;
  uint32_t rec[2] = {};
  float was[2] = {};
  for (int i = 0; i < 2; ++i) {
    const uint32_t icon = gui::L32(b, pair + 4 * i);
    rec[i] = icon ? gui::L32(b, icon) : 0;
    if (rec[i]) was[i] = gui::LF(b, rec[i] + 4), gui::SF(b, rec[i] + 4, was[i] + y - RowY(3));
  }
  gui::Call(c, b, sub_823DBAE8, pair);
  for (int i = 0; i < 2; ++i)
    if (rec[i]) gui::SF(b, rec[i] + 4, was[i]);
}

// The line of the frame that has the chosen chapter: 0 to 2.
int ChapterLine(uint8_t* b, uint32_t data) {
  return std::clamp(static_cast<int>(gui::L32(b, data + 256)) - static_cast<int>(gui::L32(b, data + 280)), 0, 2);
}

// The options' hand at that line.
void ChapterHand(PPCContext& c, uint8_t* b, uint32_t data, Page& p) {
  p.hand_line = ChapterLine(b, data);
  gui::PlaceHand(c, b, gui::L32(b, data + 212), kX, kChapterY + kChapterPitch * static_cast<float>(p.hand_line) + kHandDown);
}

void HandAway(uint8_t* b, uint32_t data, Page& p) {
  const uint32_t hand = gui::L32(b, data + 212), rec = hand ? gui::L32(b, hand) : 0;
  if (rec) gui::SF(b, rec + 4, -1000.0f);
  p.hand_line = -1;
}

bool Choose(Page& p, const char* key, const std::string& value) {
  if (auto r = rex::GetSettingsRegistry().SetText(key, value); !r) {
    REXLOG_WARN("[sound] {} = {} not applied: {}", key, value, r.error().GetDescription());
    return false;
  }
  REXLOG_INFO("[sound] {} = {}", key, value.empty() ? "(default)" : value);
  p.changed = true;
  return true;
}

Page* Find(uint32_t data) {
  const auto it = g_pages.find(data);
  return it == g_pages.end() ? nullptr : &it->second;
}

}  // namespace

void Forget() {
  // (try: a guest thread stopped inside the page would hold the lock for good)
  std::unique_lock lock(g_mu, std::try_to_lock);
  if (!lock.owns_lock()) return;
  g_pages.clear();
  g_widths.clear();  // (the language, and with it the fonts, may be another)
}

bool Step(uint8_t* base, uint32_t data, int dir) {
  std::lock_guard lock(g_mu);
  if (!Find(data)) return false;
  const int32_t cursor = static_cast<int32_t>(gui::L32(base, data + 252));
  const int32_t below = gui::L8(base, data + 291) ? 4 : 5;  // (Music Settings is passed over while there is none)
  const int32_t first = kHasDevice ? kRow : kVoicesRow;
  int32_t next = cursor;
  if (cursor == kVoicesRow) next = dir > 0 ? below : kHasDevice ? kRow : 3;
  else if (cursor == kRow) next = dir > 0 ? kVoicesRow : 3;
  else if (dir > 0 && cursor == 3) next = first;
  else if (dir < 0 && cursor == below) next = kVoicesRow;
  if (next == cursor) return false;
  gui::S32(base, data + 252, static_cast<uint32_t>(next));
  return true;
}

bool Input(PPCContext& ctx, uint8_t* base, uint32_t data) {
  std::lock_guard lock(g_mu);
  Page* p = Find(data);
  const int32_t row = static_cast<int32_t>(gui::L32(base, data + 252));
  if (!p || !Ours(row)) return false;
  const int dir = gui::Moved(ctx, base, gui::kLeft) ? -1 : gui::Moved(ctx, base, gui::kRight) ? +1 : 0;
  std::string value;
  bool changed;
  if (row == kVoicesRow) {
    const Chosen now = Setting(kVoicesKey);
    changed = now.there && harmony::sound::VoicesStep(now.text, now.fixed, dir, &value) && Choose(*p, kVoicesKey, value);
  } else {
    changed = harmony::sound::Step(p->now, dir, &value) && Choose(*p, kKey, value);
  }
  if (changed) gui::Sound(ctx, base, gui::kSoundValue);
  return true;
}

void Arrange(PPCContext& ctx, uint8_t* base, uint32_t data) {
  const uint64_t r3 = ctx.r3.u64;
  MoveRows(ctx, base, data);
  ctx.r3.u64 = r3;
}

}  // namespace hod::soundpage

REX_EXTERN(__imp__sub_823F1840);
REX_EXTERN(__imp__sub_823F24D0);
REX_EXTERN(__imp__sub_823F12D0);
REX_EXTERN(__imp__sub_823F28C8);
REX_EXTERN(__imp__sub_823EFF80);

// The builder (r3 = the data block): the game's 43 widgets, then our rows'. The page's constructor sub_823EF8F0 (chapters_gen.cpp,
// which calls Arrange at its end) calls it first, and makes the sliders by the three floats after it.
REX_HOOK_RAW(sub_823F1840) {
  using namespace hod::soundpage;
  const uint32_t data = ctx.r3.u32;
  for (int i = 0; i < 3; ++i) gui::SF(base, kSliderY + 4 * i, RowY(i));
  __imp__sub_823F1840(ctx, base);
  std::lock_guard lock(g_mu);
  Page& p = g_pages[data] = Page{};
  for (Row* row : {&p.device, &p.voices}) {
    if (!Ours(row->cursor)) continue;
    row->label = gui::MakeTextStyled(ctx, base, kLabelStyle, kX, row->y, "");
    row->copy = gui::MakeTextStyled(ctx, base, kLabelStyle, kX - 1.0f, row->y - 1.0f, "");
    row->value = gui::MakeTextStyled(ctx, base, kValueStyle, kValueX, row->y, "");
    gui::Colour(ctx, base, row->copy, kRed);
  }
  // The game's "Play All SFX": its label ends before the arrow, as ours do.
  const std::string all = hod::texts::Say(hod::texts::Msg::kPlayAllSfx);
  const float scale = ScaleOf(Fonts(ctx, base), all, kLabelRoom);
  for (const int i : {kSwitchLabel, kSwitchCopy}) {
    const uint32_t w = gui::L32(base, data + 4 * i);
    gui::SetText(ctx, base, w, all);
    gui::ScaleX(base, w, scale);
  }
  Refresh(ctx, base, data, p, true);
}

// Help (r3 = data, r4 = the option): the hand on the option's line, and the help line. Defaults and Done are the game's.
REX_HOOK_RAW(sub_823F24D0) {
  using namespace hod::soundpage;
  const uint32_t data = ctx.r3.u32;
  const int32_t row = ctx.r4.s32;
  std::lock_guard lock(g_mu);
  Page* p = Find(data);
  const uint32_t hand = gui::L32(base, data + 212);
  if (p && Ours(row)) {
    Refresh(ctx, base, data, *p, false);
    gui::PlaceHand(ctx, base, hand, kX, p->At(row).y + kHandDown);
    Help(ctx, base, data, p->At(row).shown.help);
    return;
  }
  __imp__sub_823F24D0(ctx, base);
  if (!p) return;
  if (row >= 0 && row <= 3) gui::PlaceHand(ctx, base, hand, kX, RowY(row) + kHandDown);
  if (row == 4) {  // the chapters' frame: at the line that A goes to
    ChapterHand(ctx, base, data, *p);
    Help(ctx, base, data, hod::texts::Say(hod::texts::Msg::kChapterMusicHelp));
  }
}

// Draw (r3 = data): our rows with the page's; the red copy only of the chosen one, and never "Music Settings".
REX_HOOK_RAW(sub_823F12D0) {
  using namespace hod::soundpage;
  const uint32_t data = ctx.r3.u32;
  std::lock_guard lock(g_mu);
  Page* p = Find(data);
  const bool shown = gui::L8(base, data + 288) != 0;
  const int32_t cursor = static_cast<int32_t>(gui::L32(base, data + 252));
  if (p) {
    const uint64_t r3 = ctx.r3.u64;
    Refresh(ctx, base, data, *p, false);
    // While the chapters or the tracks take the input, the game draws the options' hand dimmed where it was: at "Music
    // Settings", above the frame. Here it would stand in the frame beside the chapters' own hand: it leaves the page, and
    // comes back to the chosen line after B, for which there is no help call.
    if (gui::L32(base, data + 248) != 0) HandAway(base, data, *p);
    else if (cursor == 4 && p->hand_line != ChapterLine(base, data)) ChapterHand(ctx, base, data, *p);
    for (const Row* row : {&p->device, &p->voices}) {
      if (!Ours(row->cursor)) continue;
      gui::Show(base, row->label, shown);
      gui::Show(base, row->value, shown);
      gui::Show(base, row->copy, shown && cursor == row->cursor);
    }
    ctx.r3.u64 = r3;
  }
  __imp__sub_823F12D0(ctx, base);
  if (!p || !shown) return;
  gui::Show(base, gui::L32(base, data + 4 * kMusicLabel), false);
  gui::Show(base, gui::L32(base, data + 4 * kMusicCopy), false);
  // (the cursor on the frame: the chapter that A goes to is red, as it is after that)
  if (cursor == 4 && gui::L32(base, data + 248) == 0 && gui::L8(base, data + 291))
    gui::Show(base, gui::L32(base, data + 4 * kChapterCopy), true);
  for (const Row* row : {&p->device, &p->voices})
    if (Ours(row->cursor) && !row->shown.fixed) Arrows(ctx, base, data, row->y);
}

// "Defaults" (r3 = data): our rows' too.
REX_HOOK_RAW(sub_823F28C8) {
  using namespace hod::soundpage;
  const uint32_t data = ctx.r3.u32;
  __imp__sub_823F28C8(ctx, base);
  std::lock_guard lock(g_mu);
  Page* p = Find(data);
  if (!p) return;
  if (kHasDevice) {
    const Now device = Read();
    if (!device.fixed && !device.chosen.id.empty()) Choose(*p, kKey, "");
  }
  if (const Chosen now = Setting(kVoicesKey); now.there && !now.fixed && now.text != "default") Choose(*p, kVoicesKey, "default");
}

// The page's release (r3 = data): our rows' widgets before the game's, and the settings file saved.
REX_HOOK_RAW(sub_823EFF80) {
  using namespace hod::soundpage;
  const uint32_t data = ctx.r3.u32;
  {
    std::lock_guard lock(g_mu);
    if (Page* p = Find(data)) {
      const uint64_t r3 = ctx.r3.u64;
      for (const Row* row : {&p->device, &p->voices}) {
        if (!Ours(row->cursor)) continue;
        for (const uint32_t w : {row->label, row->copy, row->value}) gui::Release(ctx, base, w);
      }
      if (p->changed) harmony::ui::SaveSettings();
      g_pages.erase(data);
      ctx.r3.u64 = r3;
    }
  }
  __imp__sub_823EFF80(ctx, base);
}
