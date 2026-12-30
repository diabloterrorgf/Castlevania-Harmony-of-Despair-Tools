// openhod: the Graphics page's model (graphics_page.h).
#include "graphics_page.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>

namespace harmony::gfx {

namespace {

using hod::texts::Say;

// Keys
constexpr const char* kRate = "gpu.vblank_rate";
constexpr const char* kVsyncKey = "gpu.vsync";
constexpr const char* kFilter = "gpu.xenos.present_filter";
constexpr const char* kSharp = "gpu.xenos.present_sharpness";
constexpr const char* kScale = "gpu.xenos.present_scaling";
constexpr const char* kTexFilter = "gpu.texture_filter";
constexpr const char* kAspect = "harmony.aspect_ratio";
constexpr const char* kHud = "harmony.hud_placement";
constexpr const char* kCameraArea = "harmony.camera_area";
constexpr const char* kResX = "gpu.resolution_scale_x";
constexpr const char* kResY = "gpu.resolution_scale_y";
constexpr const char* kPost = "gpu.xenos.swap_post_effect";
constexpr const char* kBlocks = "gpu.xenos.block_colors";
constexpr const char* kFull = "ui.fullscreen";
constexpr const char* kExcl = "ui.fullscreen_exclusive";
constexpr const char* kRes = "ui.resolution";
constexpr const char* kWinW = "ui.window_width";
constexpr const char* kWinH = "ui.window_height";
constexpr const char* kFar = "harmony.skip_far_sprites";
constexpr const char* kDriver = "gpu.driver";
constexpr const char* kFps = "harmony.show_fps";

// Picture shape is read once at the start (the back buffer size and the UI scene layers, widescreen.h), so it is a
// restart row. The HUD always keeps its shape (no Keep HUD shape row since 2026-12-14: off was a stretched HUD). HUD
// position is read at the same time (widescreen.h HudLeftX ...): a restart row too.
std::vector<Row> MakeRows() {
  // FSR sharpness: the menu's 0-10 (10 sharpest) is the SDK's 0-2 stops of sharpness reduction (0 sharpest).
  std::vector<Choice> sharp;
  static const char* kSharpText[] = {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"};
  static const char* kSharpValue[] = {"2", "1.8", "1.6", "1.4", "1.2", "1", "0.8", "0.6", "0.4", "0.2", "0"};
  for (int i = 0; i <= 10; ++i) sharp.push_back({kSharpText[i], kSharpValue[i]});
  return {
      {RowId::kFrameRate, Msg::kFrameRate, Msg::kFrameRateHelp,
       kRate, {{"30 FPS", "30"}, {"60 FPS", "60"}, {"120 FPS", "120"}}, false, false},
      {RowId::kVsync, Msg::kVsync, Msg::kVsyncHelp, kVsyncKey,
       {{Msg::kOff, "false"}, {Msg::kOn, "true"}}, false, false},
      {RowId::kUpscale, Msg::kUpscale, Msg::kUpscaleHelp,
       kFilter, {{Msg::kBilinear, "bilinear"}, {Msg::kNearest, "nearest"}, {Msg::kSharpBilinear, "sharp_bilinear"}, {"FSR 1", "fsr1"}},
       false, false},
      {RowId::kSharpness, Msg::kSharpness, Msg::kSharpnessHelp, kSharp, sharp,
       false, false},
      {RowId::kScaling, Msg::kScaling, Msg::kScalingHelp,
       kScale, {{Msg::kFit, "fit"}, {Msg::kInteger, "integer"}, {Msg::kStretch, "stretch"}}, false, false},
      {RowId::kSprites, Msg::kSprites, Msg::kSpritesHelp, kTexFilter,
       {{Msg::kGameFilter, "game"}, {Msg::kNearest, "nearest"}, {Msg::kBilinear, "bilinear"}}, false, false},
      {RowId::kShape, Msg::kShape, Msg::kShapeHelp,
       kAspect,
       {{Msg::kAuto, "auto"}, {"16:9", "16:9"}, {"16:10", "16:10"}, {"4:3", "4:3"}, {"21:9", "21:9"}, {"32:9", "32:9"}},
       true, false},
      {RowId::kHudPlacement, Msg::kHudPlacement, Msg::kHudPlacementHelp,
       kHud, {{Msg::kEdges, "edges"}, {Msg::kMiddle, "middle"}}, true, false},
      {RowId::kCamera, Msg::kCamera, Msg::kCameraHelp,
       kCameraArea, {{Msg::kCameraBars, "bars"}, {Msg::kCameraBehind, "behind"}}, true, false},
      {RowId::kInternal, Msg::kInternal, Msg::kInternalHelp,
       kResX, {{"1x", "1"}, {"2x", "2"}, {"3x", "3"}, {"4x", "4"}}, true, false},
      {RowId::kAntiAlias, Msg::kAntiAlias, Msg::kAntiAliasHelp, kPost,
       {{Msg::kOff, "none"}, {"FXAA", "fxaa"}}, true, false},
      // (read once at the start: textures loaded one way and the other never meet)
      {RowId::kTextureColors, Msg::kTextureColors, Msg::kTextureColorsHelp, kBlocks,
       {{Msg::kAuto, "auto"}, {Msg::kExact, "exact"}, {Msg::kEconomy, "packed"}}, true, false},
      {RowId::kGraphicsApi, Msg::kGraphicsApi, Msg::kGraphicsApiHelp, kDriver,
       {{"Direct3D 12", "d3d12"}, {"Vulkan", "vulkan"}}, true, false},
      {RowId::kDisplay, Msg::kDisplay, Msg::kDisplayHelp, kFull,
       {{Msg::kWindow, "window"}, {Msg::kBorderless, "borderless"}, {Msg::kFullscreen, "exclusive"}}, false, true},
      {RowId::kWindowSize, Msg::kWindowSize, Msg::kWindowSizeHelp,
       kRes,
       {{Msg::kAuto, ""}, {"1280x720", "1280x720"}, {"1600x900", "1600x900"}, {"1920x1080", "1920x1080"},
        {"2560x1440", "2560x1440"}, {"3840x2160", "3840x2160"}},
       false, true},
      {RowId::kFarSprites, Msg::kFarSprites, Msg::kFarSpritesHelp,
       kFar, {{Msg::kOff, "false"}, {Msg::kOn, "true"}}, false, false},
      {RowId::kShowFps, Msg::kShowFps, Msg::kShowFpsHelp, kFps,
       {{Msg::kOff, "false"}, {Msg::kOn, "true"}}, false, false},
  };
}

bool Number(const std::string& s, double& out) {
  if (s.empty()) return false;
  char* end = nullptr;
  out = std::strtod(s.c_str(), &end);
  return end && *end == '\0';
}

// Two stored values are the same: equal text, or equal numbers ("0.2" and "0.200000", "60" and "60.0").
bool Same(const std::string& a, const std::string& b) {
  if (a == b) return true;
  double x, y;
  return Number(a, x) && Number(b, y) && std::fabs(x - y) < 1e-6;
}

// At most `most` characters (UTF-8), the last three "..." when it is longer.
std::string Cut(const std::string& s, size_t most) {
  size_t chars = 0, keep = s.size();
  for (size_t i = 0; i < s.size(); ++i) {
    if ((static_cast<unsigned char>(s[i]) & 0xC0) == 0x80) continue;
    if (chars == most - 3) keep = i;
    ++chars;
  }
  return chars <= most ? s : s.substr(0, keep) + "...";
}

}  // namespace

const std::vector<Row>& Rows() {
  static const std::vector<Row> rows = MakeRows();
  return rows;
}

const Row& RowOf(RowId id) { return Rows()[static_cast<size_t>(id)]; }

std::vector<RowId> Model::Visible() const {
  std::vector<RowId> out;
  const bool fsr = Read(kFilter) == "fsr1";
  for (const Row& r : Rows()) {
    if (r.id == RowId::kSharpness && !fsr) continue;
    if (r.id == RowId::kCamera && !b_.HasCamera()) continue;
    if (r.id == RowId::kGraphicsApi && !b_.HasDriverChoice()) continue;
    if ((r.id == RowId::kDisplay || r.id == RowId::kWindowSize) && !b_.HasWindow()) continue;
    out.push_back(r.id);
  }
  return out;
}

bool Model::Locked(RowId id) const { return b_.Locked(RowOf(id).key); }

bool Model::WindowSizeSet(double* w, double* h) const {
  return Number(Read(kWinW), *w) && Number(Read(kWinH), *h) && *w > 0.0 && *h > 0.0;
}

std::string Model::Stored(const Row& row) const {
  if (row.id == RowId::kWindowSize) {
    double w = 0.0, h = 0.0;
    if (WindowSizeSet(&w, &h)) {
      char buf[48];
      std::snprintf(buf, sizeof buf, "%.0fx%.0f", w, h);
      return buf;
    }
  }
  return Read(row.key);
}

bool Model::Changed(const std::vector<RowId>& rows, const std::vector<std::string>& shown) const {
  for (size_t i = 0; i < rows.size() && i < shown.size(); ++i)
    if (ValueText(rows[i]) != shown[i]) return true;
  return false;
}

int Model::Current(RowId id) const {
  const Row& row = RowOf(id);
  std::string v;
  switch (id) {
    case RowId::kFrameRate: {
      double rate = 0.0;
      Number(Read(kRate), rate);
      // 0: the title's rate (60) with vsync on, unlimited with it off (as the SDK reads it).
      if (!(rate > 0.0)) rate = Read(kVsyncKey) == "true" ? 60.0 : 1000.0;
      char buf[32];
      std::snprintf(buf, sizeof buf, "%g", rate);
      v = buf;
      break;
    }
    case RowId::kDisplay:
      v = Read(kFull) != "true" ? "window" : Read(kExcl) == "true" ? "exclusive" : "borderless";
      break;
    case RowId::kGraphicsApi:
      v = Read(kDriver);
      if (v == "any") v = "d3d12";  // (the SDK's default on Windows, the only system that shows the row)
      break;
    default:
      v = Stored(row);
  }
  for (size_t i = 0; i < row.choices.size(); ++i) {
    if (Same(v, row.choices[i].value)) return static_cast<int>(i);
  }
  return -1;
}

std::string Model::ValueText(RowId id) const {
  const Row& row = RowOf(id);
  const int cur = Current(id);
  std::string text;
  if (cur >= 0) {
    text = row.choices[cur].text.Text();
  } else if (id == RowId::kFrameRate) {
    text = Say(Msg::kUnlimited);
  } else {
    text = Stored(row);
    if (text.empty()) text = "-";
  }
  if (id == RowId::kGraphicsApi && Failed()) text = Say(Msg::kVulkanFailed);
  if (Locked(id)) return text + " " + Say(id == RowId::kFrameRate ? Msg::kHeldOnline : Msg::kHeld);
  text = "< " + text + " >";
  if (row.restart && !(id == RowId::kGraphicsApi && Failed())) text += " *";  // ("Vulkan failed *" is too wide for the column)
  return text;
}

std::string Model::HelpText(RowId id, double now) const {
  if (confirm_.active) {
    return Say(Msg::kKeepDisplay, {std::to_string(SecondsLeft(now))});
  }
  if (!message_.empty())  // (a reason of the settings store may be longer than the line)
    return Cut(message_, kHelpChars);
  const Row& row = RowOf(id);
  if (Locked(id)) return Say(id == RowId::kFrameRate ? Msg::kOnlineRate : Msg::kHeldElsewhere);
  if (id == RowId::kGraphicsApi && Failed()) return Say(Msg::kVulkanFailedHelp);
  std::string help = row.help.Text();
  if (row.restart) help += " " + Say(Msg::kAfterRestart);
  return help;
}

bool Model::Failed() const { return b_.DriverFailed() && Read(kDriver) == "vulkan"; }

bool Model::Write(const Row& row, const Choice& c) {
  std::string why;
  auto set = [&](const char* key, const std::string& value) {
    if (b_.Set(key, value, &why)) return true;
    message_ = Say(Msg::kNotChanged, {why});
    return false;
  };
  switch (row.id) {
    case RowId::kInternal:
      return set(kResX, c.value) && set(kResY, c.value);
    case RowId::kDisplay: {
      const std::string mode = c.value;
      const bool full = mode != "window";
      // Fullscreen off first when leaving it, exclusive set first when entering it, so the window never passes
      // through a fullscreen mode not asked for.
      if (!full) return set(kFull, "false") && set(kExcl, "false");
      return set(kExcl, mode == "exclusive" ? "true" : "false") && set(kFull, "true");
    }
    case RowId::kWindowSize: {
      // (the SDK takes ui.window_width and _height before ui.resolution while both are set)
      double w = 0.0, h = 0.0;
      if (WindowSizeSet(&w, &h) && !(set(kWinW, "0") && set(kWinH, "0"))) return false;
      return set(row.key, c.value);
    }
    case RowId::kGraphicsApi:
      if (!set(kDriver, c.value)) return false;
      b_.DriverChosen(c.value);
      return true;
    default:
      return set(row.key, c.value);
  }
}

bool Model::Step(RowId id, int dir, double now) {
  message_.clear();
  const Row& row = RowOf(id);
  if (Locked(id) || row.choices.empty() || dir == 0) return false;
  // A display change while another is waiting for its answer: the first is kept (moving on means yes).
  if (confirm_.active && confirm_.row != id) Keep();
  const int n = static_cast<int>(row.choices.size());
  const int cur = Current(id);
  int next = cur < 0 ? (dir > 0 ? 0 : n - 1) : ((cur + (dir > 0 ? 1 : -1)) % n + n) % n;
  if (next == cur) return false;

  std::vector<Saved> old;
  if (row.confirm && !confirm_.active) {
    if (id == RowId::kDisplay) {
      old = {{kFull, Read(kFull)}, {kExcl, Read(kExcl)}};
    } else if (id == RowId::kWindowSize) {
      old = {{kWinW, Read(kWinW)}, {kWinH, Read(kWinH)}, {row.key, Read(row.key)}};
    } else {
      old = {{row.key, Read(row.key)}};
    }
  }
  if (!Write(row, row.choices[next])) return false;
  if (row.confirm) {
    if (!confirm_.active) {
      confirm_.active = true;
      confirm_.row = id;
      confirm_.old = std::move(old);
    }
    confirm_.started = now;  // (each further change of the same row restarts the 10 s)
  }
  return true;
}

void Model::Keep() {
  confirm_ = Confirm{};
}

void Model::Undo() {
  if (!confirm_.active) return;
  std::string why;
  // Back in the reverse order of the saved values (kDisplay: exclusive, then fullscreen).
  for (auto it = confirm_.old.rbegin(); it != confirm_.old.rend(); ++it) {
    if (!b_.Set(it->key, it->value, &why)) message_ = Say(Msg::kNotUndone, {why});
  }
  confirm_ = Confirm{};
}

bool Model::Tick(double now) {
  if (!confirm_.active || now - confirm_.started < kConfirmSeconds) return false;
  Undo();
  return true;
}

int Model::SecondsLeft(double now) const {
  if (!confirm_.active) return 0;
  const double left = kConfirmSeconds - (now - confirm_.started);
  return left <= 0.0 ? 0 : static_cast<int>(std::ceil(left));
}

}  // namespace harmony::gfx
