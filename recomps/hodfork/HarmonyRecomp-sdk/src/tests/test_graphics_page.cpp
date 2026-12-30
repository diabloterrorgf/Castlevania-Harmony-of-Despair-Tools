// harmonyrecomp: offline unit test of the in-game Graphics page's model (graphics_page.h) with a fake settings store.
// Build and run: src\tests\run_tests.cmd (no game files, no SDK needed).
#include <cctype>
#include <cstdio>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include "../graphics_page.h"

using namespace harmony::gfx;

static int g_failures = 0;

#define CHECK(cond)                                                     \
  do {                                                                  \
    if (!(cond)) {                                                      \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);       \
      ++g_failures;                                                     \
    }                                                                   \
  } while (0)

// The settings store: text values, a set of locked keys, a set of keys that refuse writes, and every write in order.
class FakeBackend final : public Backend {
 public:
  std::map<std::string, std::string> values;
  std::set<std::string> locked, refuse;
  std::string reason;  // after "refused"
  std::vector<std::pair<std::string, std::string>> writes;

  std::string Get(const std::string& key) override {
    auto it = values.find(key);
    return it == values.end() ? std::string() : it->second;
  }
  bool Set(const std::string& key, const std::string& value, std::string* why) override {
    if (refuse.count(key)) {
      if (why) *why = key + ": refused" + reason;
      return false;
    }
    values[key] = value;
    writes.emplace_back(key, value);
    return true;
  }
  bool Locked(const std::string& key) override { return locked.count(key) != 0; }
  bool camera = false;
  bool HasCamera() override { return camera; }
  bool window = true;
  bool HasWindow() override { return window; }

  bool choice = true, failed = false;  // the graphics drivers
  std::vector<std::string> chosen;
  bool HasDriverChoice() override { return choice; }
  bool DriverFailed() override { return failed; }
  void DriverChosen(const std::string& driver) override { chosen.push_back(driver); }
};

static FakeBackend Defaults() {
  FakeBackend b;
  b.values = {{"gpu.vblank_rate", "60"},
              {"gpu.vsync", "true"},
              {"gpu.xenos.present_filter", "bilinear"},
              {"gpu.xenos.present_sharpness", "0.2"},
              {"gpu.xenos.present_scaling", "fit"},
              {"gpu.texture_filter", "game"},
              {"harmony.aspect_ratio", "auto"},
              {"harmony.aspect_ratio_ui_fix", "true"},
              {"harmony.hud_placement", "edges"},
              {"harmony.camera_area", "bars"},
              {"gpu.resolution_scale_x", "1"},
              {"gpu.resolution_scale_y", "1"},
              {"gpu.xenos.swap_post_effect", "none"},
              {"gpu.xenos.block_colors", "auto"},
              {"gpu.driver", "any"},
              {"ui.fullscreen", "false"},
              {"ui.fullscreen_exclusive", "false"},
              {"ui.resolution", ""},
              {"harmony.skip_far_sprites", "false"},
              {"harmony.show_fps", "false"}};
  return b;
}

static bool Shows(const Model& m, RowId id) {
  for (RowId r : m.Visible())
    if (r == id) return true;
  return false;
}

static void TestRows() {
  CHECK(Rows().size() == static_cast<size_t>(RowId::kCount));
  for (size_t i = 0; i < Rows().size(); ++i) CHECK(static_cast<size_t>(Rows()[i].id) == i);
  CHECK(RowOf(RowId::kFrameRate).choices.size() == 3);  // 30 / 60 / 120
  CHECK(RowOf(RowId::kInternal).restart && RowOf(RowId::kAntiAlias).restart);
  CHECK(RowOf(RowId::kShape).restart);  // read once at the start
  CHECK(RowOf(RowId::kHudPlacement).restart && !RowOf(RowId::kHudPlacement).confirm);  // read with the picture shape
  CHECK(RowOf(RowId::kHudPlacement).label.Text() == "HUD position");
  CHECK(std::string(RowOf(RowId::kHudPlacement).key) == "harmony.hud_placement");
  CHECK(static_cast<size_t>(RowId::kHudPlacement) == static_cast<size_t>(RowId::kShape) + 1);  // after Picture shape
  CHECK(RowOf(RowId::kDisplay).confirm && RowOf(RowId::kWindowSize).confirm);
  CHECK(!RowOf(RowId::kFrameRate).confirm && !RowOf(RowId::kFrameRate).restart);
}

// Every row's help text fits the page's one line, also a locked row's, the question's and a long reason's
static void TestHelpFits() {
  for (const bool locked : {false, true}) {
    FakeBackend b = Defaults();
    b.values["gpu.xenos.present_filter"] = "fsr1";
    b.camera = true;
    for (const Row& row : Rows())
      if (locked) b.locked.insert(row.key);
    Model m(b);
    CHECK(m.Visible().size() == Rows().size());
    for (const Row& row : Rows()) {
      const std::string help = m.HelpText(row.id, 0.0);
      if (help.empty() || help.size() > kHelpChars) std::printf("  %s: %zu characters\n", row.label.Text().c_str(), help.size());
      CHECK(!help.empty() && help.size() <= kHelpChars);
    }
  }
  FakeBackend b = Defaults();
  Model m(b);
  CHECK(m.Step(RowId::kDisplay, +1, 0.0) && m.Confirming() && m.HelpText(RowId::kDisplay, 0.0).size() <= kHelpChars);
  m.Undo();
  b.refuse.insert("gpu.vsync");
  CHECK(!m.Step(RowId::kVsync, +1, 0.0) && m.HelpText(RowId::kVsync, 0.0) == "Not changed: gpu.vsync: refused");
  b.reason = std::string(90, '.');
  CHECK(!m.Step(RowId::kVsync, +1, 0.0) && m.HelpText(RowId::kVsync, 0.0).size() == kHelpChars);
}

static void TestFarSprites() {
  FakeBackend b = Defaults();
  Model m(b);
  const Row& row = RowOf(RowId::kFarSprites);
  CHECK(row.label.Text() == "Skip far sprites" && std::string(row.key) == "harmony.skip_far_sprites");
  CHECK(!row.restart && !row.confirm && Shows(m, RowId::kFarSprites));
  CHECK(m.ValueText(RowId::kFarSprites) == "< Off >");
  CHECK(m.Step(RowId::kFarSprites, +1, 0.0) && b.values["harmony.skip_far_sprites"] == "true");
  CHECK(m.ValueText(RowId::kFarSprites) == "< On >");
  CHECK(m.Step(RowId::kFarSprites, +1, 0.0) && b.values["harmony.skip_far_sprites"] == "false");
}

static void TestFrameRateCycle() {
  FakeBackend b = Defaults();
  Model m(b);
  CHECK(m.Current(RowId::kFrameRate) == 1);
  CHECK(m.ValueText(RowId::kFrameRate) == "< 60 FPS >");
  CHECK(m.Step(RowId::kFrameRate, +1, 0.0));
  CHECK(b.values["gpu.vblank_rate"] == "120");
  CHECK(m.Step(RowId::kFrameRate, +1, 0.0));  // wraps to 30
  CHECK(b.values["gpu.vblank_rate"] == "30");
  CHECK(m.Step(RowId::kFrameRate, -1, 0.0));  // back to 120
  CHECK(b.values["gpu.vblank_rate"] == "120");
  // Stored as the SDK prints a double
  b.values["gpu.vblank_rate"] = "60.000000";
  CHECK(m.Current(RowId::kFrameRate) == 1);
  // 0 = the title rate with vsync on (60), unlimited with it off (none of the choices)
  b.values["gpu.vblank_rate"] = "0";
  CHECK(m.Current(RowId::kFrameRate) == 1);
  b.values["gpu.vsync"] = "false";
  CHECK(m.Current(RowId::kFrameRate) == -1);
  CHECK(m.ValueText(RowId::kFrameRate) == "< Unlimited >");
  CHECK(m.Step(RowId::kFrameRate, +1, 0.0));  // from none of them: right picks the first
  CHECK(b.values["gpu.vblank_rate"] == "30");
  b.values["gpu.vblank_rate"] = "1000";
  CHECK(m.Step(RowId::kFrameRate, -1, 0.0));  // left picks the last
  CHECK(b.values["gpu.vblank_rate"] == "120");
}

static void TestFrameRateLocked() {
  FakeBackend b = Defaults();
  b.locked.insert("gpu.vblank_rate");
  Model m(b);
  CHECK(m.Locked(RowId::kFrameRate));
  CHECK(m.ValueText(RowId::kFrameRate) == "60 FPS (online)");
  CHECK(m.HelpText(RowId::kFrameRate, 0.0) == "Online play runs at 60 FPS.");
  const size_t before = b.writes.size();
  CHECK(!m.Step(RowId::kFrameRate, +1, 0.0));
  CHECK(b.writes.size() == before);
  CHECK(b.values["gpu.vblank_rate"] == "60");
  CHECK(!m.Locked(RowId::kVsync));
}

static void TestSharpnessOnlyWithFsr() {
  FakeBackend b = Defaults();
  b.camera = true;
  Model m(b);
  CHECK(!Shows(m, RowId::kSharpness));
  CHECK(m.Visible().size() == static_cast<size_t>(RowId::kCount) - 1);
  // bilinear -> nearest -> sharp_bilinear -> fsr1
  CHECK(m.Step(RowId::kUpscale, -1, 0.0));
  CHECK(b.values["gpu.xenos.present_filter"] == "fsr1");
  CHECK(Shows(m, RowId::kSharpness));
  CHECK(m.Visible().size() == static_cast<size_t>(RowId::kCount));
  // A phone has no window: neither what it fills nor its size is on the page, everything else is.
  b.window = false;
  CHECK(m.Visible().size() == static_cast<size_t>(RowId::kCount) - 2);
  for (RowId id : m.Visible()) CHECK(id != RowId::kDisplay && id != RowId::kWindowSize);
  b.window = true;
  // The SDK's 0.2 stops is the menu's 9; right goes to 10 (0 stops), then wraps to 0 (2 stops)
  CHECK(m.ValueText(RowId::kSharpness) == "< 9 >");
  CHECK(m.Step(RowId::kSharpness, +1, 0.0));
  CHECK(b.values["gpu.xenos.present_sharpness"] == "0");
  CHECK(m.Step(RowId::kSharpness, +1, 0.0));
  CHECK(b.values["gpu.xenos.present_sharpness"] == "2");
  b.values["gpu.xenos.present_sharpness"] = "0.200000";
  CHECK(m.Current(RowId::kSharpness) == 9);
}

static void TestTextureColors() {
  FakeBackend b = Defaults();
  Model m(b);
  const RowId id = RowId::kTextureColors;
  CHECK(Shows(m, id));
  CHECK(RowOf(id).restart && !RowOf(id).confirm);
  CHECK(m.ValueText(id) == "< Auto > *");
  CHECK(m.Step(id, +1, 0.0));
  CHECK(b.values["gpu.xenos.block_colors"] == "exact");
  CHECK(m.ValueText(id) == "< Exact > *");
  CHECK(m.Step(id, +1, 0.0));
  CHECK(b.values["gpu.xenos.block_colors"] == "packed");
  CHECK(m.ValueText(id) == "< Economy > *");
  CHECK(m.Step(id, +1, 0.0));
  CHECK(b.values["gpu.xenos.block_colors"] == "auto");
  CHECK(b.writes.size() == 3);
}

static void TestGraphicsApi() {
  FakeBackend b = Defaults();
  Model m(b);
  const RowId id = RowId::kGraphicsApi;
  CHECK(Shows(m, id));
  CHECK(RowOf(id).restart && !RowOf(id).confirm);
  CHECK(m.ValueText(id) == "< Direct3D 12 > *");  // the SDK's "any"
  CHECK(m.Step(id, +1, 0.0));
  CHECK(b.values["gpu.driver"] == "vulkan");
  CHECK(m.ValueText(id) == "< Vulkan > *");
  CHECK(m.Step(id, +1, 0.0));
  CHECK(b.values["gpu.driver"] == "d3d12");
  CHECK((b.chosen == std::vector<std::string>{"vulkan", "d3d12"}));

  // Vulkan failed: the row says so, and going to Direct3D 12 and back clears it
  b.values["gpu.driver"] = "vulkan";
  b.failed = true;
  b.chosen.clear();
  CHECK(m.ValueText(id) == "< Vulkan failed >");
  CHECK(m.HelpText(id, 0.0).find("Direct3D 12 is used") != std::string::npos);
  CHECK(m.HelpText(id, 0.0).size() <= kHelpChars);
  CHECK(m.Step(id, -1, 0.0));
  CHECK(m.ValueText(id) == "< Direct3D 12 > *");
  CHECK(m.Step(id, +1, 0.0));
  CHECK(b.chosen.back() == "vulkan");

  // a refused write forgets nothing
  b.chosen.clear();
  b.refuse.insert("gpu.driver");
  CHECK(!m.Step(id, +1, 0.0));
  CHECK(b.chosen.empty());

  b.choice = false;  // Linux and Android have Vulkan only
  CHECK(!Shows(m, id));
}

static void TestInternalWritesBoth() {
  FakeBackend b = Defaults();
  Model m(b);
  CHECK(m.ValueText(RowId::kInternal) == "< 1x > *");
  CHECK(m.HelpText(RowId::kInternal, 0.0).find("(* after restart)") != std::string::npos);
  CHECK(m.Step(RowId::kInternal, +1, 0.0));
  CHECK(b.values["gpu.resolution_scale_x"] == "2");
  CHECK(b.values["gpu.resolution_scale_y"] == "2");
  CHECK(!m.Confirming());
}

static void TestDisplayConfirm() {
  FakeBackend b = Defaults();
  Model m(b);
  CHECK(m.Current(RowId::kDisplay) == 0);  // window
  // Window -> borderless: applied at once, confirm pending
  CHECK(m.Step(RowId::kDisplay, +1, 100.0));
  CHECK(b.values["ui.fullscreen"] == "true" && b.values["ui.fullscreen_exclusive"] == "false");
  CHECK(m.Current(RowId::kDisplay) == 1);
  CHECK(m.Confirming());
  CHECK(m.SecondsLeft(100.0) == 10);
  CHECK(m.SecondsLeft(104.5) == 6);
  CHECK(m.HelpText(RowId::kDisplay, 104.5).find("Keep this display setting?") == 0);
  // B: undone
  m.Undo();
  CHECK(!m.Confirming());
  CHECK(b.values["ui.fullscreen"] == "false" && b.values["ui.fullscreen_exclusive"] == "false");

  // Window -> fullscreen (exclusive), kept with A
  CHECK(m.Step(RowId::kDisplay, -1, 200.0));
  CHECK(b.values["ui.fullscreen"] == "true" && b.values["ui.fullscreen_exclusive"] == "true");
  m.Keep();
  CHECK(!m.Confirming());
  CHECK(!m.Tick(1000.0));
  CHECK(m.Current(RowId::kDisplay) == 2);

  // Exclusive -> window: exclusive is cleared... and fullscreen first (leaving fullscreen)
  b.writes.clear();
  CHECK(m.Step(RowId::kDisplay, +1, 300.0));  // wraps to window
  CHECK(b.writes.size() == 2 && b.writes[0].first == "ui.fullscreen" && b.writes[0].second == "false");
  // Two steps of the same row while one confirm is pending: the undo goes back to the first old values
  CHECK(m.Step(RowId::kDisplay, +1, 305.0));  // borderless
  CHECK(m.Confirming());
  CHECK(!m.Tick(314.0));                      // the second change restarted the 10 s
  CHECK(m.Tick(315.0));                       // timeout: undone
  CHECK(!m.Confirming());
  CHECK(b.values["ui.fullscreen"] == "true" && b.values["ui.fullscreen_exclusive"] == "true");
  CHECK(m.Current(RowId::kDisplay) == 2);
}

static void TestWindowSizeConfirmAndOtherRowKeeps() {
  FakeBackend b = Defaults();
  Model m(b);
  CHECK(m.ValueText(RowId::kWindowSize) == "< Auto >");
  CHECK(m.Step(RowId::kWindowSize, +1, 0.0));
  CHECK(b.values["ui.resolution"] == "1280x720");
  CHECK(m.Confirming());
  // A change on the other display row while one is pending keeps the first
  CHECK(m.Step(RowId::kDisplay, +1, 1.0));
  CHECK(m.Confirming());
  m.Undo();  // undoes only the display mode
  CHECK(b.values["ui.resolution"] == "1280x720");
  CHECK(b.values["ui.fullscreen"] == "false");
  // Changing any other row while one is pending keeps it too (moving on means yes)
  CHECK(m.Step(RowId::kWindowSize, +1, 2.0));
  CHECK(m.Confirming());
  CHECK(m.Step(RowId::kVsync, +1, 3.0));
  CHECK(!m.Confirming());
  CHECK(!m.Tick(20.0));
  CHECK(b.values["ui.resolution"] == "1600x900");
  CHECK(b.values["gpu.vsync"] == "false");
}

// A window size from HoD Tools' settings page (ui.window_width / _height) wins over ui.resolution in the SDK: the row
// shows it, a choice of the player's takes its place, and undoing the choice brings it back.
static void TestWindowSizeOfTheToolsPage() {
  FakeBackend b = Defaults();
  b.values["ui.window_width"] = "1000";
  b.values["ui.window_height"] = "600";
  Model m(b);
  CHECK(m.ValueText(RowId::kWindowSize) == "< 1000x600 >");
  CHECK(m.Step(RowId::kWindowSize, -1, 0.0));
  CHECK(b.values["ui.resolution"] == "3840x2160");
  CHECK(b.values["ui.window_width"] == "0" && b.values["ui.window_height"] == "0");
  CHECK(m.ValueText(RowId::kWindowSize) == "< 3840x2160 >");
  CHECK(m.Step(RowId::kWindowSize, -1, 1.0));  // (the second change keeps the first values for the undo)
  CHECK(m.Tick(20.0));
  CHECK(b.values["ui.resolution"].empty());
  CHECK(b.values["ui.window_width"] == "1000" && b.values["ui.window_height"] == "600");
  // One of the row's own sizes; one alone counts for nothing, as in the SDK
  b.values["ui.window_width"] = "1920";
  b.values["ui.window_height"] = "1080";
  CHECK(m.ValueText(RowId::kWindowSize) == "< 1920x1080 >");
  b.values["ui.window_height"] = "0";
  CHECK(m.ValueText(RowId::kWindowSize) == "< Auto >");
}

static void TestHudPlacement() {
  FakeBackend b = Defaults();
  Model m(b);
  CHECK(Shows(m, RowId::kHudPlacement));
  CHECK(m.Current(RowId::kHudPlacement) == 0);
  CHECK(m.ValueText(RowId::kHudPlacement) == "< Edges > *");
  CHECK(m.HelpText(RowId::kHudPlacement, 0.0).find("Stage HUD on wide or tall pictures") == 0);
  CHECK(m.Step(RowId::kHudPlacement, +1, 0.0));
  CHECK(b.values["harmony.hud_placement"] == "middle");
  CHECK(m.ValueText(RowId::kHudPlacement) == "< Middle > *");
  CHECK(!m.Confirming());
  CHECK(m.Step(RowId::kHudPlacement, +1, 0.0));  // wraps back to edges
  CHECK(b.values["harmony.hud_placement"] == "edges");
  // the camera's row: only on a screen that has one
  CHECK(!Shows(m, RowId::kCamera));
  b.camera = true;
  CHECK(Shows(m, RowId::kCamera) && m.ValueText(RowId::kCamera) == "< Black bars > *");
  CHECK(m.Step(RowId::kCamera, 1, 0.0) && b.values["harmony.camera_area"] == "behind");
  b.camera = false;
}

static void TestRefusedWrite() {
  FakeBackend b = Defaults();
  b.refuse.insert("gpu.texture_filter");
  Model m(b);
  CHECK(!m.Step(RowId::kSprites, +1, 0.0));
  CHECK(b.values["gpu.texture_filter"] == "game");
  CHECK(m.Message() == "Not changed: gpu.texture_filter: refused");
  CHECK(m.HelpText(RowId::kSprites, 0.0) == m.Message());
  // A refused display write starts no confirm
  b.refuse.insert("ui.fullscreen_exclusive");
  CHECK(!m.Step(RowId::kDisplay, +1, 0.0));
  CHECK(!m.Confirming());
  // The next step clears the message
  CHECK(m.Step(RowId::kVsync, +1, 0.0));
  CHECK(m.Message().empty());
  // Internal resolution: x refused -> y never written
  b.refuse.insert("gpu.resolution_scale_x");
  CHECK(!m.Step(RowId::kInternal, +1, 0.0));
  CHECK(b.values["gpu.resolution_scale_y"] == "1");
}

static void TestUnknownValueText() {
  FakeBackend b = Defaults();
  b.values["gpu.xenos.present_scaling"] = "weird";
  b.values["ui.resolution"] = "1366x768";
  Model m(b);
  CHECK(m.Current(RowId::kScaling) == -1);
  CHECK(m.ValueText(RowId::kScaling) == "< weird >");
  CHECK(m.ValueText(RowId::kWindowSize) == "< 1366x768 >");
  b.values.erase("harmony.aspect_ratio");
  CHECK(m.ValueText(RowId::kShape) == "< - > *");  // (a restart row)
}

// Every row's words come from the table of texts; only names and numbers are the same in every language.
static void TestLanguages() {
  const std::set<std::string> names = {"FSR 1", "FXAA", "Direct3D 12", "Vulkan"};
  for (const Row& row : Rows()) {
    CHECK(!row.label.plain && !row.help.plain);
    for (const Choice& c : row.choices) {
      if (!c.text.plain) continue;
      const std::string t = c.text.plain;
      const bool number = !t.empty() && std::isdigit(static_cast<unsigned char>(t[0]));  // 60 FPS, 16:9, 2x, 1280x720
      if (!number && !names.count(t)) std::printf("  \"%s\" is English in every language\n", t.c_str());
      CHECK(number || names.count(t));
    }
  }
  FakeBackend b = Defaults();
  Model m(b);
  hod::texts::SetLanguage(hod::textkeys::kDe);
  CHECK(RowOf(RowId::kFrameRate).label.Text() == "Bildrate");
  CHECK(m.ValueText(RowId::kVsync) == "< Ein >");
  CHECK(m.HelpText(RowId::kAntiAlias, 0.0) == "Gl\xC3\xA4ttet Kanten (FXAA). (* nach Neustart)");
  b.refuse.insert("gpu.vsync");
  b.reason = " " + std::string(100, 'x');
  hod::texts::SetLanguage(hod::textkeys::kJa);
  CHECK(!m.Step(RowId::kVsync, +1, 0.0));  // (a long reason is cut between letters, not inside one)
  const std::string cut = m.HelpText(RowId::kVsync, 0.0);
  size_t chars = 0;
  for (const char c : cut) chars += (static_cast<unsigned char>(c) & 0xC0) != 0x80;
  CHECK(chars == kHelpChars && cut.ends_with("..."));
  hod::texts::SetLanguage(hod::textkeys::kEn);
}

// HoD Tools' game settings write ui.window_width / _height, which the SDK takes before ui.resolution: the row shows them,
// and a step clears them (B-fork-gfx-window-size-ignored).
static void TestWindowSizeOverWidthAndHeight() {
  FakeBackend b = Defaults();
  b.values["ui.window_width"] = "1600";
  b.values["ui.window_height"] = "900";
  Model m(b);
  CHECK(m.ValueText(RowId::kWindowSize) == "< 1600x900 >");
  CHECK(m.Step(RowId::kWindowSize, +1, 0.0));
  CHECK(b.values["ui.resolution"] == "1920x1080");
  CHECK(b.values["ui.window_width"] == "0" && b.values["ui.window_height"] == "0");
  CHECK(m.ValueText(RowId::kWindowSize) == "< 1920x1080 >");
  CHECK(m.Step(RowId::kWindowSize, +1, 1.0));
  m.Undo();  // back to what was there before the first step
  CHECK(b.values["ui.window_width"] == "1600" && b.values["ui.window_height"] == "900");
  CHECK(b.values["ui.resolution"] == "");
  // the same size in both places: the first step counts too
  b.values["ui.resolution"] = "1600x900";
  CHECK(m.Step(RowId::kWindowSize, +1, 1.5) && b.values["ui.window_width"] == "0");
  m.Undo();
  b.values["ui.resolution"] = "";
  // a refused width changes nothing
  b.refuse.insert("ui.window_width");
  CHECK(!m.Step(RowId::kWindowSize, +1, 2.0));
  CHECK(!m.Confirming() && b.values["ui.resolution"] == "" && b.values["ui.window_height"] == "900");
  // one of the two alone counts for nothing, as in the SDK
  b.values["ui.window_height"] = "0";
  CHECK(m.ValueText(RowId::kWindowSize) == "< Auto >");
}

// A setting changed behind the page (F11, F7): the shown rows are not what the settings say (B-fork-gfx-page-stale-values).
static void TestChanged() {
  FakeBackend b = Defaults();
  Model m(b);
  const std::vector<RowId> rows = {RowId::kFrameRate, RowId::kDisplay};
  const std::vector<std::string> shown = {m.ValueText(rows[0]), m.ValueText(rows[1])};
  CHECK(!m.Changed(rows, shown));
  b.values["ui.fullscreen"] = "true";
  CHECK(m.Changed(rows, shown));
  b.values["ui.fullscreen"] = "false";
  CHECK(!m.Changed(rows, shown));
  b.values["gpu.vblank_rate"] = "30";
  CHECK(m.Changed(rows, shown));
}

int main() {
  TestWindowSizeOverWidthAndHeight();
  TestChanged();
  TestRows();
  TestHelpFits();
  TestFarSprites();
  TestFrameRateCycle();
  TestFrameRateLocked();
  TestSharpnessOnlyWithFsr();
  TestInternalWritesBoth();
  TestLanguages();
  TestTextureColors();
  TestGraphicsApi();
  TestDisplayConfirm();
  TestWindowSizeConfirmAndOtherRowKeeps();
  TestWindowSizeOfTheToolsPage();
  TestHudPlacement();
  TestRefusedWrite();
  TestUnknownValueText();
  if (g_failures) {
    std::printf("%d check(s) failed\n", g_failures);
    return 1;
  }
  std::printf("graphics page model: all checks passed\n");
  return 0;
}
