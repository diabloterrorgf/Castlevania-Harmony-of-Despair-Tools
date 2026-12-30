// openhod: the Graphics page, a book page of its own (type 64, page_types.h; OPENHOD_GRAPHICS_MENU.md §6.2-6.4).
//
// Opened from Settings page 56's sixth row (the title: Help & Options -> Settings; in a stage: START -> Help & Options
// -> Settings). How such a page is made is row_page.h's.
//
// The rows and what they write are graphics_page.h's model; values apply at once (the SDK watches its settings) and the
// file is saved when the page closes (B). Up / down choose a row (the list scrolls through six shown rows), left /
// right change the value, A steps it forward or keeps a display change, B undoes a display change or goes back.
#include "../../graphics_page.h"

#include <chrono>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include <rex/gpu/driver_fallback.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/settings_registry.h>

#include "../../driver_notice.h"
#include "../../ui_overlays.h"
#include "../../widescreen.h"
#include "guest_ui.h"
#include "page_types.h"
#include "row_page.h"
#include "sound_page.h"
#include "../texts.h"

namespace hod::gfxpage {

namespace {

namespace gui = hod::gui;
using harmony::gfx::RowId;

using rowpage::kShown;

// At 0.8 the longest label ("Internal resolution", about 362 units wide at 1.2) and value ("< Sharp bilinear >", about 345)
// take about 241 and 230, so they fit side by side between x 1300 and the frame's inner line at about 1810. The scroll hint
// is centred under the title scroll on the left page (the title widget sits at 816, 570).
constexpr rowpage::Look kLook = {texts::Msg::kGraphicsTitle, 0.8f, 1.05f, 816.0f, 760.0f};

// The SDK settings, at the runtime layer (saved by harmony::ui::SaveSettings).
class SdkBackend final : public harmony::gfx::Backend {
 public:
  std::string Get(const std::string& key) override {
    auto s = rex::GetSettingsRegistry().Find(key);
    return s ? (*s)->GetText() : std::string();
  }
  bool Set(const std::string& key, const std::string& value, std::string* why) override {
    auto r = rex::GetSettingsRegistry().SetText(key, value);
    if (!r) {
      if (why) *why = r.error().GetDescription();
      REXLOG_WARN("[graphics] {} = {} not applied: {}", key, value, r.error().GetDescription());
      return false;
    }
    REXLOG_INFO("[graphics] {} = {}", key, value);
    return true;
  }
  bool Locked(const std::string& key) override {
    auto s = rex::GetSettingsRegistry().Find(key);
    return s && (*s)->GetLayer() == rex::SettingLayer::kLock;
  }
  bool HasCamera() override { return harmony::widescreen::HasCamera(); }
#if defined(__ANDROID__)
  bool HasWindow() override { return false; }
#endif
  bool HasDriverChoice() override {
#ifdef _WIN32
    return true;
#else
    return false;
#endif
  }
  bool DriverFailed() override {
    return harmony::DriverFailed(rex::gpu::GetDriverFallback());
  }
  void DriverChosen(const std::string& driver) override { rex::gpu::ForgetDriverFailures(driver); }
};

SdkBackend& Backend() {
  static SdkBackend* b = new SdkBackend();  // (never freed: a page may close during process exit)
  return *b;
}

double Now() {
  using namespace std::chrono;
  return duration<double>(steady_clock::now().time_since_epoch()).count();
}

// The page open now (one book, one Graphics page at a time). Pages run on the book's thread only.
struct Open {
  uint32_t page = 0, data = 0;
  harmony::gfx::Model model{Backend()};
  RowId row = RowId::kFrameRate;  // the chosen row
  int top = 0;                    // the first shown row's index in Visible()
  int seconds = -1;               // the confirm countdown last shown
  rowpage::Texts texts;
};
std::mutex g_mu;
std::unique_ptr<Open> g_open;

rowpage::Vtable g_vtable{"graphics"};

// Texts, scroll, cursor row and hand from the model.
void Refresh(PPCContext& c, uint8_t* b, Open& o) {
  const std::vector<RowId> vis = o.model.Visible();
  const int n = static_cast<int>(vis.size());
  int cur = 0;
  for (int i = 0; i < n; ++i)
    if (vis[i] == o.row) cur = i;
  o.row = vis[cur];
  o.top = rowpage::Top(o.top, cur, n);
  for (int j = 0; j < kShown; ++j) {
    const int i = o.top + j;
    const std::string label = i < n ? harmony::gfx::RowOf(vis[i]).label.Text() : std::string();
    const std::string value = i < n ? o.model.ValueText(vis[i]) : std::string();
    o.texts.Set(c, b, o.data, rowpage::LabelSlot(j), label);
    o.texts.Set(c, b, o.data, rowpage::LabelCopySlot(j), label);
    o.texts.Set(c, b, o.data, rowpage::ValueSlot(j), value);
    o.texts.Set(c, b, o.data, rowpage::ValueCopySlot(j), value);
  }
  o.texts.SetHint(c, b, o.data, o.top > 0, o.top + kShown < n);
  const double now = Now();
  o.seconds = o.model.Confirming() ? o.model.SecondsLeft(now) : -1;
  o.texts.SetHelp(c, b, o.data, o.model.HelpText(o.row, now));
  rowpage::Choose(c, b, o.data, cur - o.top);
}

// ---- the vtable's own slots
void PageDestroy(PPCContext& ctx, uint8_t* base);
void PageUpdate(PPCContext& ctx, uint8_t* base);
void PageDraw(PPCContext& ctx, uint8_t* base);

// The factory's builder for kGraphicsType.
uint32_t Build(PPCContext& c, uint8_t* b, const hod::pages::BuildArgs& a) {
  uint32_t data = 0;
  const uint32_t page = rowpage::Make(c, b, a, g_vtable, kLook, &data);
  if (!data) return page;
  {
    std::lock_guard lock(g_mu);
    g_open = std::make_unique<Open>();
    g_open->page = page;
    g_open->data = data;
    Refresh(c, b, *g_open);
  }
  REXLOG_INFO("[graphics] Graphics page opened");
  return page;
}

// Destructor (r3 page, r4 flags).
void PageDestroy(PPCContext& ctx, uint8_t* base) {
  const uint32_t page = ctx.r3.u32;
  const uint64_t flags = ctx.r4.u64;
  {
    std::lock_guard lock(g_mu);
    if (g_open && g_open->page == page) {
      // The book closed under a display change still waiting for its A: no answer means undo (§6.4).
      if (g_open->model.Confirming()) {
        g_open->model.Undo();
        harmony::ui::SaveSettings();
      }
      g_open.reset();
    }
  }
  rowpage::Destroy(ctx, base, page, flags);
}

// Draw (r3 page).
void PageDraw(PPCContext& ctx, uint8_t* base) {
  if (const uint32_t data = gui::L32(base, ctx.r3.u32 + 156)) rowpage::Draw(ctx, base, data);
}

// Update (r3 page), as page 56's: no input under a message box; one action a frame.
void PageUpdate(PPCContext& ctx, uint8_t* base) {
  const uint32_t page = ctx.r3.u32;
  const uint32_t data = gui::L32(base, page + 156);
  std::lock_guard lock(g_mu);
  if (!data || !g_open || g_open->data != data) return;
  Open& o = *g_open;
  if (gui::ModalUp(ctx, base)) return;
  const double now = Now();
  bool dirty = false;
  {  // a setting changed behind the page: F11, F7, F2, the console, online play's frame rate
    const std::vector<RowId> all = o.model.Visible();
    std::vector<RowId> rows;
    std::vector<std::string> shown;
    for (int j = 0; j < kShown && o.top + j < static_cast<int>(all.size()); ++j) {
      rows.push_back(all[o.top + j]);
      shown.push_back(o.texts.shown[rowpage::ValueSlot(j)]);
    }
    dirty = o.model.Changed(rows, shown);
  }
  if (o.model.Tick(now)) {
    gui::Sound(ctx, base, gui::kSoundBack);
    dirty = true;
  }
  const std::vector<RowId> vis = o.model.Visible();
  const int n = static_cast<int>(vis.size());
  int cur = 0;
  for (int i = 0; i < n; ++i)
    if (vis[i] == o.row) cur = i;
  const uint32_t pad = gui::Pad(ctx, base);
  if (gui::Pressed(ctx, base, gui::kButtonA, pad)) {
    if (o.model.Confirming()) {
      o.model.Keep();
      gui::Sound(ctx, base, gui::kSoundAccept);
    } else if (o.model.Step(o.row, +1, now)) {
      gui::Sound(ctx, base, gui::kSoundValue);
    }
    dirty = true;
  } else if (gui::Pressed(ctx, base, gui::kButtonB, pad)) {
    if (o.model.Confirming()) {
      o.model.Undo();
      gui::Sound(ctx, base, gui::kSoundBack);
      dirty = true;
    } else {
      // back to Settings (page 56 puts its cursor on the Graphics row), the file saved
      harmony::ui::SaveSettings();
      rowpage::Close(ctx, base, page);
      return;
    }
  } else if (gui::Moved(ctx, base, gui::kUp)) {
    o.row = vis[(cur + n - 1) % n];
    gui::Sound(ctx, base, gui::kSoundCursor);
    dirty = true;
  } else if (gui::Moved(ctx, base, gui::kDown)) {
    o.row = vis[(cur + 1) % n];
    gui::Sound(ctx, base, gui::kSoundCursor);
    dirty = true;
  } else {
    const int dir = gui::Moved(ctx, base, gui::kLeft) ? -1 : gui::Moved(ctx, base, gui::kRight) ? +1 : 0;
    if (dir) {
      if (o.model.Step(o.row, dir, now)) gui::Sound(ctx, base, gui::kSoundValue);
      dirty = true;
    }
  }
  if (o.model.Confirming() && o.model.SecondsLeft(now) != o.seconds) dirty = true;
  if (dirty) {
    if (o.row == RowId::kShowFps) harmony::ui::SettingsChangedInGame();
    Refresh(ctx, base, o);
  }
}

// The page is gone without its destructor: no answer to a display change means undo (§6.4). True when it undid one.
bool Drop() {
  // (try: a guest thread stopped inside the page's update would hold the lock for good)
  std::unique_lock lock(g_mu, std::try_to_lock);
  if (!lock.owns_lock() || !g_open) return false;
  const bool undo = g_open->model.Confirming();
  if (undo) g_open->model.Undo();
  g_open.reset();
  return undo;
}

}  // namespace

void Shutdown() { Drop(); }

void Install(rex::kernel::TitleRuntime& title) {
  // A new launch (the SDK's Restart makes a new dispatcher and guest memory)
  hod::pages::Register(hod::pages::kGraphicsType, nullptr);  // (until this launch's thunks exist)
  hod::pages::ForgetSettingsBlocks();
  hod::controls_page::Forget();
  hod::soundpage::Forget();
  if (Drop()) harmony::ui::SaveSettings();
  if (!g_vtable.Install(title, &PageDestroy, &PageUpdate, &PageDraw)) return;
  hod::pages::Register(hod::pages::kGraphicsType, &Build);
}

}  // namespace hod::gfxpage
