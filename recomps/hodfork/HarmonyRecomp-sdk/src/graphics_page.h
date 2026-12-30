// openhod: the Graphics page's model (OPENHOD_GRAPHICS_MENU.md §6.3): the rows, their values and the settings keys they
// write, shared by the game's page (src/hod/ports/graphics_page_game.cpp) and the tests (src/tests/test_graphics_page.cpp).
//
// The model never touches the SDK itself: it reads and writes through a Backend, which the game page implements over
// rex::GetSettingsRegistry() (runtime layer, saved by harmony::ui::SaveSettings when the page closes) and the tests fake.
// Left / right on a row writes the next / previous value at once (live); rows marked "after restart" say so in their
// value text. Display rows (display mode, window size) apply at once and then ask "Keep this display setting?" for
// 10 seconds: A keeps it, B or the time running out puts the old values back (§6.4).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "hod/texts.h"

namespace harmony::gfx {

using hod::texts::Msg;

// A word of the page: a text in the player's language, or one that is the same in every language ("60 FPS", "16:9").
struct Word {
  Word(Msg m) : msg(m) {}
  Word(const char* p) : plain(p) {}
  std::string Text() const { return plain ? std::string(plain) : hod::texts::Say(msg); }
  Msg msg = Msg::kCount;
  const char* plain = nullptr;
};

// The settings store the model reads and writes. Text values, as the SDK's GetText / SetText use them.
class Backend {
 public:
  virtual ~Backend() = default;
  virtual std::string Get(const std::string& key) = 0;
  // Writes at the runtime layer. False with the reason in `why` when the store refuses it.
  virtual bool Set(const std::string& key, const std::string& value, std::string* why) = 0;
  // True when a layer above the runtime one (the project's lock) holds the key: online play locks the frame rate.
  virtual bool Locked(const std::string& key) = 0;
  // True on a phone whose screen has a camera hole, notch or island: only there the page has the row for it.
  virtual bool HasCamera() { return false; }
  // The Graphics API row: whether this system has more than one driver to choose from (Windows), whether the chosen
  // one failed so that this run uses the other (rex/gpu/driver_fallback.h), and the player chose `driver`: what is
  // remembered of its failures goes.
  virtual bool HasDriverChoice() { return false; }
  // Whether the game has a window that can have a size, or fill the screen: never on a phone.
  virtual bool HasWindow() { return true; }
  virtual bool DriverFailed() { return false; }
  virtual void DriverChosen(const std::string& driver) { (void)driver; }
};

enum class RowId : uint8_t {
  kFrameRate,
  kVsync,
  kUpscale,
  kSharpness,
  kScaling,
  kSprites,
  kShape,
  kHudPlacement,
  kCamera,
  kInternal,
  kAntiAlias,
  kTextureColors,
  kGraphicsApi,
  kDisplay,
  kWindowSize,
  kFarSprites,
  kShowFps,
  kCount
};

struct Choice {
  Word text;          // shown
  const char* value;  // written to the row's key (kDisplay: "window" / "borderless" / "exclusive")
};

struct Row {
  RowId id;
  Word label;
  Word help;
  const char* key;  // the setting the row writes (kInternal: gpu.resolution_scale_x, and _y with it; kDisplay: ui.fullscreen
                    // and ui.fullscreen_exclusive)
  std::vector<Choice> choices;
  bool restart;  // applies at the next start
  bool confirm;  // a display change: kept only when the player says so within 10 s
};

// The page's rows, in order (all of them; Visible() says which show now).
const std::vector<Row>& Rows();
const Row& RowOf(RowId id);

inline constexpr double kConfirmSeconds = 10.0;

// The most characters a refused setting's reason may have on the help line, in one centred line: what is longer is cut off at
// both sides of the screen. 76 of them took 1660 of the 1920 pixels (the frame rate's text in the game). The page's own
// texts are measured with the game's font (src/hod/tests/test_texts.cpp).
inline constexpr size_t kHelpChars = 76;

class Model {
 public:
  explicit Model(Backend& backend) : b_(backend) {}

  // The rows shown now, in order (FSR sharpness only with the FSR 1 filter, the graphics API only with a choice).
  std::vector<RowId> Visible() const;
  // The index of the row's current value in its choices; -1 when the stored value is none of them.
  int Current(RowId id) const;
  // The value text the page shows for the row: "< 60 FPS >", "60 FPS (online)" when locked, "+ (after restart)".
  std::string ValueText(RowId id) const;
  // Whether a value text of these rows is not the one shown: a setting changed behind the page (F11, F7, F2, the console).
  bool Changed(const std::vector<RowId>& rows, const std::vector<std::string>& shown) const;
  // The help line for the row (the confirm question while one is pending).
  std::string HelpText(RowId id, double now) const;
  bool Locked(RowId id) const;

  // Left (dir -1) / right (+1) on a row: the next value, wrapping. Returns true when a setting changed. A refused write
  // leaves the row as it was and puts the reason in Message(). A display row starts the confirm (now = seconds, any
  // monotonic clock); a change on any other row while one is pending keeps it (moving on means yes).
  bool Step(RowId id, int dir, double now);

  // The pending display confirm, if any.
  bool Confirming() const { return confirm_.active; }
  // A: keep the display change. B / timeout: undo it. Tick undoes it once 10 s have passed; true when it undid one.
  void Keep();
  void Undo();
  bool Tick(double now);
  int SecondsLeft(double now) const;

  const std::string& Message() const { return message_; }

 private:
  bool Write(const Row& row, const Choice& c);
  bool Failed() const;  // Vulkan is chosen and failed
  std::string Read(const std::string& key) const { return b_.Get(key); }
  // The row's stored value. kWindowSize: ui.window_width x ui.window_height while both are set (HoD Tools' game settings
  // write them), as the SDK takes them before ui.resolution.
  std::string Stored(const Row& row) const;
  bool WindowSizeSet(double* w, double* h) const;  // both set

  struct Saved {
    std::string key, value;
  };
  struct Confirm {
    bool active = false;
    RowId row = RowId::kCount;
    double started = 0.0;
    std::vector<Saved> old;
  };
  Backend& b_;
  Confirm confirm_;
  std::string message_;
};

}  // namespace harmony::gfx
