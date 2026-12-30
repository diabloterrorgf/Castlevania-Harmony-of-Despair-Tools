// openhod: the Online page, a book page of its own (type 66, page_types.h; HoD Tools OPENHOD_ONLINE_PAGE.md).
//
// Opened from Settings page 56's seventh row. How such a page is made is row_page.h's; what its rows do and what it says is
// online_page.h's model. Here: the settings and the running online game behind that model, the texts on the left page and
// under the rows, the letter picker's widgets in the rows' place, and the SDK's text box for a keyboard.
//
// The widgets beyond row_page.h's are kept here, not in the guest's data block: those of the left page live as long as the
// page, the picker's while it is open. The page runs on the book's thread; the text box answers on the UI thread.
#include "../../online_page.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include <rex/app/app.h>
#include <rex/input_keys.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/settings_registry.h>
#include <rex/ui/dialog.h>
#include <rex/ui/ui_event.h>
#include <rex/ui/ui_system.h>

#include "../../online/discord/discord_rpc.h"
#include "../../online/game/game.h"
#include "../../online/room/server.h"
#include "../../ui_overlays.h"
#include "../api/api_game.h"
#include "../bus.h"
#include "../test_keys.h"
#include "../textkeys.h"
#include "../texts.h"
#include "guest_ui.h"
#include "online_page_game.h"
#include "page_types.h"
#include "row_page.h"

namespace hod::onlinepage {

void CopyText(const std::string& text) {
  if (hod::TestKeysWanted()) {  // (a test on somebody's PC leaves the clipboard alone)
    REXLOG_INFO("[online] test: would copy {} characters", text.size());
    return;
  }
  if (auto* ui = REX_UI()) ui->SetClipboardText(text);
}

namespace {

namespace gui = hod::gui;
namespace model = harmony::onlinepage;
using model::RowId;
using rowpage::kShown;
using texts::Msg;

constexpr float kScaleY = 1.0f;
constexpr rowpage::Look kLook = {Msg::kOnlineTitle, model::kRowScale, kScaleY, 1516.0f, 346.0f};

// The left page and the lines under the rows (1920x1080 units; a text is drawn about 15 above its y). The title's scroll
// stands between y 420 and 715.
constexpr float kMiddleX = 816.0f;
constexpr float kLineY[model::kStatusLines] = {224.0f, 280.0f, 332.0f};
constexpr float kHeadScale = 0.9f, kHeadRoom = 650.0f;
constexpr float kRoomX = 540.0f, kRoomY = 766.0f, kMemberY = 810.0f, kMemberPitch = 39.0f;
constexpr float kWayX = 760.0f, kPingX = 935.0f, kWordX = 1045.0f, kSmallScale = 0.65f, kWayRoom = 165.0f, kWordRoom = 95.0f;
constexpr float kNoteY = 814.0f, kNoteGap = 46.0f, kNoteLowest = 1046.0f;
constexpr float kCodeX = 1240.0f, kStarY = 904.0f, kCodeY[model::kCodes] = {950.0f, 996.0f};  // what " *" means, the codes

// The letter picker, in the rows' frame: its text and how long that is (its letters, keys and hand: online_page.h).
constexpr float kFieldX = 1262.0f, kFieldY = 434.0f, kCountX = 1700.0f;

constexpr uint32_t kInk = 0x000000FFu, kChosen = 0xFF0000FFu;  // R, G, B, A, as page 56's texts and its highlight
constexpr uint32_t kGood = 0x0E5C14FFu, kFair = 0x8C5000FFu, kPoor = 0xBE0A0AFFu;

constexpr const char* kKeys[] = {"online.play", "online.name_from", "online.name", "online.who", "online.steam_direct",
                                 "online.direct_too",
                                 "online.router", "online.port", "harmony.discord_presence", "harmony.discord_mods",
                                 "harmony.discord_codes"};

std::string Text(const std::string& key) {
  auto s = rex::GetSettingsRegistry().Find(key);
  return s ? (*s)->GetText() : std::string();
}

std::mutex g_start_mu;
std::map<std::string, std::string> g_at_start;  // the settings as this launch read them
std::atomic<bool> g_in_stage{false};
std::atomic<bool> g_restarting{false};

class GameBackend final : public model::Backend {
 public:
  std::string Get(const std::string& key) override { return Text(key); }
  bool Set(const std::string& key, const std::string& value, std::string* why) override {
    if (auto r = rex::GetSettingsRegistry().SetText(key, value); !r) {
      if (why) *why = r.error().GetDescription();
      ONLINE_WARN("{} not changed: {}", key, r.error().GetDescription());
      return false;
    }
    ONLINE_LOG("page: {} = {}", key, value);
    return true;
  }
  std::string AtStart(const std::string& key) override {
    std::lock_guard lock(g_start_mu);
    const auto it = g_at_start.find(key);
    return it == g_at_start.end() ? std::string() : it->second;
  }
  model::Now Look() override { return online::game::Look(); }
  bool SetWho(model::LobbyKind who) override { return online::game::SetWho(who); }
  void Copy(const std::string& text) override { CopyText(text); }
  bool HasSteam() override {
#if defined(__ANDROID__) || defined(__APPLE__)
    return false;
#else
    return true;
#endif
  }
  bool HasCodes() override {
    return online::room::kRoomCodesReady;
  }
  bool HasRouter() override {
#if defined(__APPLE__)
    return false;
#else
    return true;
#endif
  }
  bool Phone() override {
#if defined(__ANDROID__)
    return true;
#else
    return false;
#endif
  }
  bool HasDiscord() override {
#ifdef _WIN32
    return online::discord::ValidAppId(online::discord::AppIdOf(Text("harmony.discord_app_id")));
#else
    return false;
#endif
  }
  // (a test start's token would outlive the restart, into an online game: hod/api/api_pipe.h)
  bool CanRestart() override { return !g_in_stage.load() && !api::TestStart(); }
};

GameBackend& Backend() {
  static GameBackend* b = new GameBackend();  // (never freed: a page may close during process exit)
  return *b;
}

int64_t NowMs() {
  using namespace std::chrono;
  return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

// ---- the keyboard: when it was last used, and the text box
std::atomic<int64_t> g_key_ms{-1'000'000};     // any key
std::atomic<int64_t> g_letter_ms{-1'000'000};  // a letter or digit

class Keys final : public rex::ui::IUIEventListener {
 public:
  void OnUIEvent(const rex::ui::UIEvent&) override {}
  void OnInputEvent(rex::InputEvent& e) override {
    if (e.type != rex::InputEvent::Type::kKeyDown || e.repeat) return;
    using rex::VirtualKey;
    const int64_t now = NowMs();
    g_key_ms.store(now);
    if ((e.key >= VirtualKey::kA && e.key <= VirtualKey::kZ) || (e.key >= VirtualKey::k0 && e.key <= VirtualKey::k9))
      g_letter_ms.store(now);
  }
};

Keys& Listener() {
  static Keys* k = new Keys();
  return *k;
}

struct Box {
  std::mutex mu;
  uint64_t open = 0;                  // the box that is up (0: none); an older one's answer is not taken
  uint64_t last = 0;
  bool answered = false;
  std::optional<std::string> text;    // empty when cancelled
};

Box& TheBox() {
  static Box* b = new Box();  // (never freed: the UI thread may answer during process exit)
  return *b;
}

bool OpenBox(RowId row, const std::string& text) {
  auto* ui = REX_UI();
  if (!ui || !ui->HasWindow()) return false;
  const bool port = row == RowId::kPort;
  Box& box = TheBox();
  uint64_t id;
  {
    std::lock_guard lock(box.mu);
    id = box.open = ++box.last;
    box.answered = false;
    box.text.reset();
  }
  rex::ui::PromptConfig config{
      .title = texts::Say(port ? Msg::kOlPort : Msg::kOlName),
      .body = texts::Say(port ? Msg::kOlBoxPort : Msg::kOlBoxText),
      .buttons = {texts::Say(Msg::kOlBoxOk), texts::Say(Msg::kOlBoxCancel)},
      .text_input = true,
      .default_text = text,
      .max_length = port ? 5u : static_cast<uint32_t>(model::kNameBytes),
  };
  ui->ShowPrompt(std::move(config), [id](rex::ui::PromptResult r) {
    Box& b = TheBox();
    std::lock_guard lock(b.mu);
    if (b.open != id) return;
    b.answered = true;
    if (!r.canceled) b.text = std::move(r.text);
  });
  return true;
}

// ---- the page

struct Label {
  uint32_t w = 0;
  std::string text;
  float scale = 0;    // its widest
  float room = 0;     // 0: whatever it takes
  uint32_t colour = kInk;
};

// The page open now (one book, one Online page at a time).
struct Open {
  uint32_t page = 0, data = 0;
  model::Model model{Backend()};
  RowId row = RowId::kNameFrom;
  int top = 0;
  int hand = -1;  // the shown row the hand is at (placing it starts its movement anew)
  rowpage::Texts texts;
  model::Status left;
  int64_t next_look = 0;
  Label lines[model::kStatusLines], room, notes[model::kNotes], codes[model::kCodes], star;
  Label members[model::kMemberRows][4];
  // the picker
  std::optional<model::Picker> picker;
  RowId picked = RowId::kName;
  std::vector<Label> cells;
  Label keys[model::Picker::kKeys], field, count;
  model::KeyLine key_line;
  bool box = false;  // the text box is up
  rex::ScopeGuard listening;

  template <class F>
  void Left(F f) {
    for (Label& l : lines) f(l);
    f(room);
    for (Label& l : notes) f(l);
    for (Label& l : codes) f(l);
    f(star);
    for (auto& m : members)
      for (Label& l : m) f(l);
  }
  template <class F>
  void Pick(F f) {
    for (Label& l : cells) f(l);
    for (Label& l : keys) f(l);
    f(field);
    f(count);
  }
};
std::mutex g_mu;
std::unique_ptr<Open> g_open;
rowpage::Vtable g_vtable{"online"};

Label MakeLabel(PPCContext& c, uint8_t* b, float x, float y, float scale, float room = 0, bool middle = false) {
  gui::TextStyle style = rowpage::Style(b, 2, scale, kScaleY * std::min(1.0f, scale / model::kRowScale + 0.05f));
  style.align = middle ? 1 : 0;
  return Label{gui::MakeTextStyled(c, b, style, x, y, ""), {}, scale, room, kInk};
}

// A new text, drawn narrower when it would not fit; a new color.
void Put(PPCContext& c, uint8_t* b, Label& l, const std::string& text, uint32_t colour = kInk) {
  if (!l.w) return;
  if (l.colour != colour) gui::Colour(c, b, l.w, l.colour = colour);
  if (l.text == text) return;
  l.text = text;
  if (l.room > 0) gui::ScaleX(b, l.w, model::Fit(text, l.scale, l.room));
  gui::SetText(c, b, l.w, text);
}

void ReleasePicker(PPCContext& c, uint8_t* b, Open& o) {
  o.Pick([&](Label& l) {
    gui::Release(c, b, l.w);
    l = {};
  });
  o.cells.clear();
  o.picker.reset();
}

void MakeLeft(PPCContext& c, uint8_t* b, Open& o) {
  for (size_t i = 0; i < model::kStatusLines; ++i)
    o.lines[i] = MakeLabel(c, b, kMiddleX, kLineY[i], i ? model::kLineScale : kHeadScale, i ? model::kLineRoom : kHeadRoom, true);
  o.room = MakeLabel(c, b, kRoomX, kRoomY, model::kLineScale, model::kLineRoom);
  for (size_t i = 0; i < model::kNotes; ++i)
    o.notes[i] = MakeLabel(c, b, kMiddleX, kNoteY + kNoteGap * static_cast<float>(i), model::kLineScale, model::kLineRoom, true);
  for (size_t i = 0; i < model::kCodes; ++i) o.codes[i] = MakeLabel(c, b, kCodeX, kCodeY[i], model::kCodeScale, model::kCodeRoom);
  o.star = MakeLabel(c, b, kCodeX, kStarY, model::kCodeScale, model::kCodeRoom);
  Put(c, b, o.star, texts::Say(Msg::kOlStar));
  for (size_t i = 0; i < model::kMemberRows; ++i) {
    const float y = kMemberY + kMemberPitch * static_cast<float>(i);
    o.members[i][0] = MakeLabel(c, b, kRoomX, y, model::kNameScale, model::kNameRoom);
    o.members[i][1] = MakeLabel(c, b, kWayX, y, kSmallScale, kWayRoom);
    o.members[i][2] = MakeLabel(c, b, kPingX, y, kSmallScale);
    o.members[i][3] = MakeLabel(c, b, kWordX, y, kSmallScale, kWordRoom);
  }
}

void RefreshLeft(PPCContext& c, uint8_t* b, Open& o, bool all) {
  o.next_look = NowMs() + 500;
  model::Status s = o.model.Left();
  if (!all && s == o.left) return;
  o.left = std::move(s);
  for (size_t i = 0; i < model::kStatusLines; ++i) Put(c, b, o.lines[i], o.left.lines[i]);
  Put(c, b, o.room, o.left.room);
  for (size_t i = 0; i < model::kMemberRows; ++i) {
    const model::MemberRow m = i < o.left.members.size() ? o.left.members[i] : model::MemberRow{};
    Put(c, b, o.members[i][0], m.name);
    Put(c, b, o.members[i][1], m.way);
    Put(c, b, o.members[i][2], m.ping);
    using model::Quality;
    Put(c, b, o.members[i][3], m.word,
        m.quality == Quality::kGood ? kGood : m.quality == Quality::kFair ? kFair : m.quality == Quality::kPoor ? kPoor : kInk);
  }
  // the notes under what is there; with a full room there is no place left for them
  float y = o.left.room.empty() ? kNoteY : kMemberY + kMemberPitch * static_cast<float>(o.left.members.size()) + 8.0f;
  for (size_t i = 0; i < model::kNotes; ++i) {
    const bool shown = !o.left.notes[i].empty() && y <= kNoteLowest;
    if (shown) {
      gui::Move(c, b, o.notes[i].w, kMiddleX, y);
      y += o.left.room.empty() ? kNoteGap : kMemberPitch;
    }
    Put(c, b, o.notes[i], shown ? o.left.notes[i] : std::string());
  }
  for (size_t i = 0; i < model::kCodes; ++i) Put(c, b, o.codes[i], o.left.codes[i]);
}

void RefreshRows(PPCContext& c, uint8_t* b, Open& o) {
  const std::vector<RowId> vis = o.model.Visible();
  const int n = static_cast<int>(vis.size());
  // (the chosen row is gone, as "Restart now" once nothing waits for it: the one before it)
  int cur = 0;
  for (int i = 0; i < n; ++i)
    if (vis[static_cast<size_t>(i)] <= o.row) cur = i;
  if (vis[static_cast<size_t>(cur)] != o.row) {
    o.row = vis[static_cast<size_t>(cur)];
    o.model.Moved();
  }
  o.top = rowpage::Top(o.top, cur, n);
  for (int j = 0; j < kShown; ++j) {
    const int i = o.top + j;
    const std::string label = i < n ? o.model.Label(vis[static_cast<size_t>(i)]) : std::string();
    const std::string value = i < n ? o.model.ValueText(vis[static_cast<size_t>(i)]) : std::string();
    o.texts.Set(c, b, o.data, rowpage::LabelSlot(j), label);
    o.texts.Set(c, b, o.data, rowpage::LabelCopySlot(j), label);
    for (const int slot : {rowpage::ValueSlot(j), rowpage::ValueCopySlot(j)}) {
      if (o.texts.Set(c, b, o.data, slot, value))  // (a name may be too wide)
        gui::ScaleX(b, rowpage::Widget(b, o.data, slot), model::Fit(value, model::kRowScale, model::kValueRoom));
    }
  }
  o.texts.SetHint(c, b, o.data, o.top > 0, o.top + kShown < n);
  o.texts.SetHelp(c, b, o.data, o.model.HelpText(o.row));
  if (o.hand != cur - o.top) rowpage::Choose(c, b, o.data, o.hand = cur - o.top);
}

std::string KeyText(const model::Picker& p, model::Picker::Key key) {
  using Key = model::Picker::Key;
  using textkeys::ForkString;
  using textkeys::ForkText;
  const int lang = texts::Language();
  switch (key) {
    case Key::kLetters: return texts::Say(p.NextPage() == 0 ? Msg::kOlUpper : p.NextPage() == 1 ? Msg::kOlLower : Msg::kOlSigns);
    case Key::kSpace: return ForkString(ForkText::kPaletteSpace, lang);
    case Key::kDelete: return ForkString(ForkText::kPaletteDelete, lang);
    case Key::kDone: return ForkString(ForkText::kPaletteDone, lang);
  }
  return {};
}

void RefreshPicker(PPCContext& c, uint8_t* b, Open& o) {
  const model::Picker& p = *o.picker;
  Put(c, b, o.field, p.Text() + "_");
  Put(c, b, o.count, std::to_string(p.Text().size()) + " / " + std::to_string(p.Most()));
  const std::string& cells = p.Cells();
  const int at = p.OnKeys() ? -1 : p.Row() * p.Columns() + p.Column();
  for (int i = 0; i < static_cast<int>(o.cells.size()); ++i)
    Put(c, b, o.cells[static_cast<size_t>(i)], i < static_cast<int>(cells.size()) ? std::string(1, cells[static_cast<size_t>(i)]) : std::string(),
        i == at ? kChosen : kInk);
  const auto& keys = p.Keys();
  for (size_t i = 0; i < model::Picker::kKeys; ++i)
    Put(c, b, o.keys[i], i < keys.size() ? KeyText(p, keys[i]) : std::string(),
        p.OnKeys() && static_cast<size_t>(p.Column()) == i ? kChosen : kInk);
  o.texts.SetHelp(c, b, o.data, texts::Say(Msg::kOlPickHelp));
  const model::Spot hand = model::HandSpot(p, o.key_line);
  o.hand = -1;
  gui::PlaceHand(c, b, gui::L32(b, o.data + 56), hand.x, hand.y);
}

void OpenPicker(PPCContext& c, uint8_t* b, Open& o) {
  const bool port = o.row == RowId::kPort;
  o.picked = o.row;
  o.picker.emplace(port ? model::Picker::Kind::kPort : model::Picker::Kind::kName, Text(port ? "online.port" : "online.name"));
  o.field = MakeLabel(c, b, kFieldX, kFieldY, 0.85f, kCountX - kFieldX - 12.0f);
  o.count = MakeLabel(c, b, kCountX, kFieldY, kSmallScale);
  for (int i = 0; i < static_cast<int>(o.picker->Cells().size()); ++i) {  // (it opens on a page with the most letters)
    const model::Spot s = model::CellSpot(*o.picker, i);
    o.cells.push_back(MakeLabel(c, b, s.x, s.y, model::kCellScale, 0, true));
  }
  std::vector<std::string> keys;
  for (const auto key : o.picker->Keys())
    keys.push_back(key == model::Picker::Key::kLetters ? texts::Say(Msg::kOlUpper) : KeyText(*o.picker, key));  // (its widest)
  o.key_line = model::LayKeys(keys);
  for (size_t i = 0; i < keys.size(); ++i) o.keys[i] = MakeLabel(c, b, o.key_line.x[i], o.key_line.y, o.key_line.scale);
  RefreshPicker(c, b, o);
}

void ClosePicker(PPCContext& c, uint8_t* b, Open& o) {
  ReleasePicker(c, b, o);
  RefreshRows(c, b, o);
}

// ---- the vtable's own slots
void PageDestroy(PPCContext& ctx, uint8_t* base);
void PageUpdate(PPCContext& ctx, uint8_t* base);
void PageDraw(PPCContext& ctx, uint8_t* base);

// The factory's builder for kOnlineType.
uint32_t Build(PPCContext& c, uint8_t* b, const hod::pages::BuildArgs& a) {
  uint32_t data = 0;
  const uint32_t page = rowpage::Make(c, b, a, g_vtable, kLook, &data);
  if (!data) return page;
  auto open = std::make_unique<Open>();
  open->page = page;
  open->data = data;
  if (auto* ui = REX_UI()) open->listening = ui->AddEventListener(Listener());
  MakeLeft(c, b, *open);
  open->row = open->model.Visible().front();
  RefreshRows(c, b, *open);
  RefreshLeft(c, b, *open, true);
  std::unique_ptr<Open> old;
  {
    std::lock_guard lock(g_mu);
    old = std::exchange(g_open, std::move(open));
  }
  REXLOG_INFO("[online] Online page opened");
  return page;
}

void ForgetBox() {
  std::lock_guard lock(TheBox().mu);
  TheBox().open = 0;
}

// Destructor (r3 page, r4 flags).
void PageDestroy(PPCContext& ctx, uint8_t* base) {
  const uint32_t page = ctx.r3.u32;
  const uint64_t flags = ctx.r4.u64;
  std::unique_ptr<Open> open;
  {
    std::lock_guard lock(g_mu);
    if (g_open && g_open->page == page) open = std::move(g_open);
  }
  if (open) {
    ForgetBox();
    ReleasePicker(ctx, base, *open);
    open->Left([&](Label& l) { gui::Release(ctx, base, l.w); });
    open.reset();  // (its listener: waits for an event being delivered, so not under g_mu)
  }
  rowpage::Destroy(ctx, base, page, flags);
}

// Draw (r3 page): with the letter picker open the rows stay hidden, and what is said about them.
void PageDraw(PPCContext& ctx, uint8_t* base) {
  const uint32_t data = gui::L32(base, ctx.r3.u32 + 156);
  if (!data) return;
  const bool shown = rowpage::Draw(ctx, base, data);
  std::lock_guard lock(g_mu);
  if (!g_open || g_open->data != data) return;
  Open& o = *g_open;
  o.Left([&](Label& l) { gui::Show(base, l.w, shown); });
  if (!o.picker) return;
  for (int j = 0; j < kShown; ++j)
    for (const int slot : {rowpage::LabelSlot(j), rowpage::LabelCopySlot(j), rowpage::ValueSlot(j), rowpage::ValueCopySlot(j)})
      gui::Show(base, rowpage::Widget(base, data, slot), false);
  gui::Show(base, rowpage::Widget(base, data, rowpage::kHintSlot), false);
  gui::Show(base, o.star.w, false);
  o.Pick([&](Label& l) { gui::Show(base, l.w, shown); });
}

// The text box: true while it is up or was just answered (the page takes no input then).
bool BoxTurn(PPCContext& ctx, uint8_t* base, Open& o) {
  if (!o.box) return false;
  std::optional<std::string> text;
  {
    Box& box = TheBox();
    std::lock_guard lock(box.mu);
    if (box.open && !box.answered) return true;
    text = std::move(box.text);
    box.open = 0;
  }
  o.box = false;
  if (text) {
    o.model.Typed(o.picked, *text);
    gui::Sound(ctx, base, gui::kSoundAccept);
    if (o.picker) ReleasePicker(ctx, base, o);
    RefreshRows(ctx, base, o);
  }
  return true;
}

void PickerInput(PPCContext& ctx, uint8_t* base, Open& o) {
  using Said = model::Picker::Said;
  // (a letter typed while the picker is open: the player has a keyboard at hand)
  if (NowMs() - g_letter_ms.load() < 300 && OpenBox(o.picked, o.picker->Text())) {
    g_letter_ms.store(0);
    o.box = true;
    return;
  }
  const uint32_t pad = gui::Pad(ctx, base);
  if (gui::Pressed(ctx, base, gui::kButtonB, pad)) {
    gui::Sound(ctx, base, gui::kSoundBack);
    return ClosePicker(ctx, base, o);
  }
  Said said;
  if (gui::Pressed(ctx, base, gui::kButtonA, pad)) {
    said = o.picker->Press();
  } else if (gui::Moved(ctx, base, gui::kUp)) {
    said = o.picker->Move(0, -1);
  } else if (gui::Moved(ctx, base, gui::kDown)) {
    said = o.picker->Move(0, +1);
  } else if (gui::Moved(ctx, base, gui::kLeft)) {
    said = o.picker->Move(-1, 0);
  } else if (gui::Moved(ctx, base, gui::kRight)) {
    said = o.picker->Move(+1, 0);
  } else {
    return;
  }
  gui::Sound(ctx, base, said == Said::kMoved ? gui::kSoundCursor : said == Said::kChanged ? gui::kSoundValue
                        : said == Said::kDone ? gui::kSoundAccept : gui::kSoundBack);
  if (said == Said::kDone) {
    o.model.Typed(o.picked, o.picker->Text());
    return ClosePicker(ctx, base, o);
  }
  RefreshPicker(ctx, base, o);
}

// The game starts again in this process, and the saved settings alone say how it goes online.
void Restart() {
  if (g_restarting.exchange(true)) return;
  REXLOG_INFO("[online] page: Restart now");
  harmony::ui::SaveSettings();
  online::game::UseSavedFromNow();
  auto* ui = REX_UI();
  if (!ui) return g_restarting.store(false);
  ui->PostTask([] {
    // (on the UI thread, where the restart runs as a task of its own after this one: as when the app stops, online lets go of
    // the guest's memory first, and of the guest threads that wait in a socket; a restart asks nobody else to)
    if (rex::app::RequestTitleRestart()) {
      online::game::TitleEnded();
    } else {
      REXLOG_WARN("[online] the restart was refused");
      g_restarting.store(false);
    }
  });
}

// Update (r3 page), as page 56's: no input under a message box; one action a frame.
void PageUpdate(PPCContext& ctx, uint8_t* base) {
  const uint32_t page = ctx.r3.u32;
  const uint32_t data = gui::L32(base, page + 156);
  std::lock_guard lock(g_mu);
  if (!data || !g_open || g_open->data != data) return;
  Open& o = *g_open;
  if (gui::ModalUp(ctx, base) || g_restarting.load()) return;
  if (BoxTurn(ctx, base, o)) return;
  if (NowMs() >= o.next_look) {
    RefreshLeft(ctx, base, o, false);
    if (!o.picker) RefreshRows(ctx, base, o);  // (a room opened or closed: other rows; a setting changed from outside)
  }
  if (o.picker) return PickerInput(ctx, base, o);

  const std::vector<RowId> vis = o.model.Visible();
  const int n = static_cast<int>(vis.size());
  int cur = 0;
  for (int i = 0; i < n; ++i)
    if (vis[static_cast<size_t>(i)] == o.row) cur = i;
  using Did = model::Model::Did;
  const auto act = [&](Did did) {
    if (did == Did::kRestart) {
      gui::Sound(ctx, base, gui::kSoundAccept);
      return Restart();
    }
    if (did == Did::kPick) {
      gui::Sound(ctx, base, gui::kSoundAccept);
      o.picked = o.row;
      if (NowMs() - g_key_ms.load() < 300 && OpenBox(o.row, Text(o.row == RowId::kPort ? "online.port" : "online.name"))) {
        o.box = true;
        return;
      }
      return OpenPicker(ctx, base, o);
    }
    if (did == Did::kChanged) gui::Sound(ctx, base, gui::kSoundValue);
    RefreshRows(ctx, base, o);
    RefreshLeft(ctx, base, o, false);
  };
  const uint32_t pad = gui::Pad(ctx, base);
  if (gui::Pressed(ctx, base, gui::kButtonA, pad)) {
    act(o.model.Press(o.row));
  } else if (gui::Pressed(ctx, base, gui::kButtonB, pad)) {
    if (o.model.Back()) {
      gui::Sound(ctx, base, gui::kSoundBack);
      RefreshRows(ctx, base, o);
      return;
    }
    harmony::ui::SaveSettings();
    rowpage::Close(ctx, base, page);
  } else if (const int step = gui::Moved(ctx, base, gui::kUp) ? n - 1 : gui::Moved(ctx, base, gui::kDown) ? 1 : 0) {
    o.row = vis[static_cast<size_t>((cur + step) % n)];
    o.model.Moved();
    gui::Sound(ctx, base, gui::kSoundCursor);
    RefreshRows(ctx, base, o);
  } else if (const int dir = gui::Moved(ctx, base, gui::kLeft) ? -1 : gui::Moved(ctx, base, gui::kRight) ? +1 : 0) {
    act(o.model.Step(o.row, dir));
  }
}

// The page is gone without its destructor.
void Drop() {
  ForgetBox();
  std::unique_ptr<Open> open;
  {
    // (try: a guest thread stopped inside the page's update would hold the lock for good)
    std::unique_lock lock(g_mu, std::try_to_lock);
    if (lock.owns_lock()) open = std::move(g_open);
  }
}

hod::bus::Result OnStage(hod::bus::HookCall&, void* in) {
  g_in_stage.store(in != nullptr);
  return hod::bus::Result::kContinue;
}

}  // namespace

void Shutdown() { Drop(); }

void Install(rex::kernel::TitleRuntime& title) {
  hod::pages::Register(hod::pages::kOnlineType, nullptr);  // (until this launch's thunks exist)
  Drop();
  g_restarting.store(false);
  g_in_stage.store(false);
  {
    std::lock_guard lock(g_start_mu);
    for (const char* key : kKeys) g_at_start[key] = Text(key);
  }
  static std::once_flag once;
  std::call_once(once, [] {
    static char in_stage;
    hod::bus::Owner* owner = hod::bus::RegisterOwner("online page");
    hod::bus::Subscribe(hod::HookId::StageEnter, owner, 9, &OnStage, &in_stage);
    hod::bus::Subscribe(hod::HookId::StageLeave, owner, 9, &OnStage, nullptr);
  });
  if (!g_vtable.Install(title, &PageDestroy, &PageUpdate, &PageDraw)) return;
  hod::pages::Register(hod::pages::kOnlineType, &Build);
}

}  // namespace hod::onlinepage
