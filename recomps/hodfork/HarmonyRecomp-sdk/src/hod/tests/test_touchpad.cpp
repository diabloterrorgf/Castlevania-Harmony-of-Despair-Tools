// openhod: a phone's touch controls as a pad (src/hod/touchpad/touchpad.h), against the SDK's own settings registry and driver
// interfaces; and when a stage counts as played (ports/loading_page.h).
// Build and run: src\hod\tests\run_tests.cmd (links the SDK's rexbase).
#include <cstdio>
#include <memory>
#include <string>
#include <vector>

#include <rex/driver_module.h>
#include <rex/hid/input_driver.h>
#include <rex/module.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>

#include "../../pad_remap.h"
#include "../ports/loading_page.h"
#include "../touchpad/item.h"
#include "../touchpad/keys.h"
#include "../touchpad/touchpad.h"
#include "../touchpad/turns.h"
#include "gen_harness.h"

// (g_fail: gen_harness.h)
static int g_pass;
#define CHECK(c)                                             \
  do {                                                       \
    if (c) {                                                 \
      g_pass++;                                              \
    } else {                                                 \
      g_fail++;                                              \
      std::printf("FAIL line %d: %s\n", __LINE__, #c);       \
    }                                                        \
  } while (0)

class Hid final : public rex::SettingOwner {
 public:
  Hid() : SettingOwner("hid") {}
  REX_SETTING(std::string, drivers, "sdl3", "", rex::kInitOnly);
};

int main() {
  using namespace hod;
  // the settings: beside SDL's; the player's own choice stays
  {
    auto& settings = rex::GetSettingsRegistry();
    Hid hid;
    CHECK(settings.Register(hid));
    std::vector<std::string> notes;
    touchpad::Configure(settings, notes);
    CHECK(notes.empty() && hid.drivers.Get() == touchpad::kDrivers);
    CHECK(settings.SetText(rex::SettingLayer::kFile, "hid.drivers", "sdl3") && hid.drivers.Get() == "sdl3");
    settings.Unregister(hid);
  }
  std::vector<rex::IModule*> modules;
  touchpad::Register(modules);
  CHECK(modules.size() == 1);
  auto* module = modules.empty() ? nullptr : static_cast<rex::IDriverModule*>(modules[0]->QueryInterface(rex::IDriverModule::kInterface.name, rex::IDriverModule::kInterface.version));
  CHECK(module && module->GetDrivers().size() == 1 && module->GetDrivers()[0].name == "touchpad");
  if (!module) return 1;
  const std::unique_ptr<rex::IDriver> made = module->GetDrivers()[0].create();
  auto& pad = static_cast<rex::hid::IInputDriver&>(*made);
  std::vector<rex::hid::PadDevice> pads;
  const auto count = [&] { return pad.EnumerateDevices(pads), pads.size(); };
  const rex::hid::PadDeviceID id{touchpad::kPadId};

  // no controls on the screen: no pad
  CHECK(count() == 0 && !pad.GetDeviceState(id));
  const auto before = pad.GetDeviceRevision();
  touchpad::Set(true, {});
  CHECK(count() == 1 && pad.GetDeviceRevision() != before && pads[0].identity.xinput_slot < 0);   // (never taken for a real pad)
  CHECK(pad.GetDeviceState(id) && pad.GetDeviceState(id)->buttons == 0);
  // held, and a tap between two reads
  touchpad::Set(true, {.buttons = 0x1008, .lt = 255});
  auto now = pad.GetDeviceState(id);
  CHECK(now && now->buttons == 0x1008 && now->left_trigger == 255 && now->right_trigger == 0);
  (void)pad.TakeDevicePresses(id);
  touchpad::Set(true, {.buttons = 0x5008});
  touchpad::Set(true, {.buttons = 0x1008});
  CHECK(pad.GetDeviceState(id)->buttons == 0x1008 && pad.TakeDevicePresses(id) == 0x4000 && pad.TakeDevicePresses(id) == 0);
  CHECK(pad.SetDeviceVibration(id, {}));   // (it has no motors, which is no failure)
  // hidden while a button is held: gone, and nothing held when they are back
  touchpad::Set(false, {.buttons = 0x1008});
  CHECK(count() == 0 && !pad.GetDeviceState(id));
  touchpad::Set(true, {});
  CHECK(count() == 1 && pad.GetDeviceState(id)->buttons == 0 && pad.TakeDevicePresses(id) == 0);
  touchpad::Set(false, {});

  // the player's changed controller buttons leave the ones on the screen alone: a read as the SDK makes it, each kind first
  // through the changing filter, then through the pass filter
  {
    using harmony::remap::Table;
    namespace remap = harmony::remap;
    const auto at = [](const char* name) { return remap::IndexOf(name); };
    Table swapped = remap::IdentityTable(), twice = swapped, none = swapped, crossed = swapped;
    swapped[at("A")] = at("B"), swapped[at("B")] = at("A");
    twice[at("A")] = at("B");                                   // (B does both, A nothing)
    none[at("A")] = none[at("LT")] = remap::kNone;
    crossed[at("LT")] = at("A"), crossed[at("A")] = at("LT"), crossed[at("Up")] = at("RT");
    const uint64_t device = (uint64_t{3} << 56) ^ touchpad::kPadId;
    for (const Table& table : {remap::IdentityTable(), swapped, twice, none, crossed}) {
      const auto filtered = [&](touchpad::Pass pass, uint16_t buttons, uint8_t lt, uint8_t rt) {
        remap::PadButtons p{buttons, lt, rt};
        remap::Apply(table, p);
        CHECK(touchpad::OwnButtons(device, pass, &p.buttons, &p.left_trigger, &p.right_trigger));
        return p;
      };
      touchpad::Set(true, {});
      (void)pad.TakeDevicePresses(id);
      rex::hid::PadState e;
      (void)pad.TakeDeviceExtremes(id, e);
      touchpad::Set(true, {.buttons = 0xF30F, .lt = 255, .rt = 255});   // (tapped)
      touchpad::Set(true, {.buttons = 0x1001, .lt = 255});              // A, up and LT held
      const auto s = *pad.GetDeviceState(id);
      auto p = filtered(touchpad::Pass::kState, s.buttons, s.left_trigger, s.right_trigger);
      CHECK(p.buttons == 0x1001 && p.left_trigger == 255 && p.right_trigger == 0);
      p = filtered(touchpad::Pass::kPresses, pad.TakeDevicePresses(id), 0, 0);
      CHECK(p.buttons == 0xF30F && p.left_trigger == 0 && p.right_trigger == 0);
      CHECK(pad.TakeDeviceExtremes(id, e));
      p = filtered(touchpad::Pass::kExtremes, 0, e.left_trigger, e.right_trigger);
      CHECK(p.buttons == 0 && p.left_trigger == 255 && p.right_trigger == 255);
    }
    // a controller's state is nobody's but the table's
    uint16_t b = 0x2000;
    uint8_t lt = 1, rt = 2;
    CHECK(!touchpad::OwnButtons((uint64_t{3} << 56) ^ 1, touchpad::Pass::kState, &b, &lt, &rt) && b == 0x2000 && lt == 1 && rt == 2);
    touchpad::Set(false, {});
  }

  // a notice shows for its time; a shorter one after it takes nothing away
  CHECK(!touchpad::NoticeShows());
  touchpad::Notice(60), touchpad::Notice(0);
  CHECK(touchpad::NoticeShows());

  // a stage is played: its task runs, loaded
  CHECK(!loadingpage::Playing());
  loadingpage::Task(3);
  CHECK(!loadingpage::Playing());
  loadingpage::Task(6);
  const int64_t at = loadingpage::NowMs();
  CHECK(loadingpage::Playing(at) && !loadingpage::Playing(at + loadingpage::kPlayingMs + 1));

  // the ITEM button: the item button held, the confirm button in the first frame that takes it, both let go
  {
    using touchpad::ItemPress;
    using touchpad::Prompt;
    using Out = ItemPress::Out;
    ItemPress item;
    double t = 10;
    const auto step = [&](uint32_t taps, Prompt p) { return t += 1.0 / 60, item.Step(taps, p, t); };
    CHECK(step(0, Prompt::kNone) == Out{} && !item.Busy());
    for (int i = 0; i < 3; ++i) CHECK((step(1, Prompt::kNone) == Out{true, false}));      // (one tap, already over)
    for (int i = 0; i < 12; ++i) CHECK((step(1, Prompt::kOpening) == Out{true, false}));
    CHECK((step(2, Prompt::kReady) == Out{true, true}));                                  // (a second tap on the way: the same wish)
    for (int i = 1; i < ItemPress::kPressFrames; ++i) CHECK((step(2, Prompt::kReady) == Out{true, true}));
    for (int i = 0; i < ItemPress::kAfterFrames; ++i) CHECK((step(2, Prompt::kReady) == Out{true, false}));
    CHECK(step(2, Prompt::kReady) == Out{} && !item.Busy());
    CHECK(!item.Taken());                                                                  // (it never closed: no new press)
    CHECK(step(2, Prompt::kNone) == Out{} && (step(3, Prompt::kNone) == Out{true, false}));   // the next one
    int frames = 1;
    while (step(3, Prompt::kNone).item) ++frames;                                          // no item: let go soon
    CHECK(frames >= 35 && frames <= 37 && !item.Busy());
    frames = 0;
    while (step(4, Prompt::kOpening).item) ++frames;                                       // one that never gets ready
    CHECK(frames >= 118 && frames <= 121);
    // the prompt closes after the press: taken. A tap while it still closes is pressed as on a pad, the game ignores it, and
    // nothing is kept for later
    CHECK((step(5, Prompt::kReady) == Out{true, true}) && !item.Taken());
    for (int i = 1; i < ItemPress::kPressFrames + ItemPress::kAfterFrames; ++i) CHECK(step(5, Prompt::kClosing).item);
    CHECK(step(5, Prompt::kClosing) == Out{} && !item.Busy() && item.Taken());
    CHECK((step(6, Prompt::kClosing) == Out{true, true}));
    for (int i = 1; i < ItemPress::kPressFrames + ItemPress::kAfterFrames; ++i) CHECK(step(6, i < 4 ? Prompt::kClosing : Prompt::kOpening).item);
    CHECK(step(6, Prompt::kOpening) == Out{} && !item.Busy() && !item.Taken());
    CHECK(step(6, Prompt::kReady) == Out{} && !item.Busy());
    item.Reset(9);
    CHECK(step(9, Prompt::kReady) == Out{});                                               // taps from a menu
    uint16_t b = 0x0008;
    uint8_t lt = 0, rt = 7;
    touchpad::Press(touchpad::PadBits(6) | touchpad::PadBits(0), &b, &lt, &rt);
    CHECK(b == 0x1008 && lt == 255 && rt == 7 && touchpad::PadBits(7) == 0x20000 && touchpad::PadBits(8) == 0x20 && !touchpad::PadBits(9));
  }

  {   // the menu pages that take LT and RT
    using namespace hod::touchpad;
    static gen_harness::GuestMem m;
    m.Map(kBookHolder, 4), m.Map(0x40010000, 0x21000), m.Map(0x821E8000, 0x1000);
    constexpr u32 kHolder = 0x40010000, kBook = 0x40020000, kPage = 0x40030000, kTable = 0x821E8798;
    m.W32(kBookHolder, 0);
    CHECK(!PageTurns(m.base()));   // turns: no book yet
    m.W32(kBookHolder, kHolder), m.W32(kHolder, kBook), m.W32(kBook + 832, 2), m.W32(kBook + 800 + 8 * 2, kPage);
    m.W32(kPage, kTable), m.W32(kTable + 12, 0x82414178), m.W32(kBook + 924, 0);
    CHECK(!PageTurns(m.base()));   // turns: closed
    m.W32(kBook + 924, 0x00010000);
    CHECK(PageTurns(m.base()));    // turns: chapter select
    m.W32(kTable + 12, 0x8243DB80);
    CHECK(!PageTurns(m.base()));   // turns: the main menu has no use for them
    m.W32(kTable + 12, 0x82438468), m.W32(kBook + 832, 0xFFFFFFFF);
    CHECK(!PageTurns(m.base()));   // turns: no page
  }

  {   // the keys on the screen for mods' scripts
    using namespace hod::touchpad;
    CHECK(!PressKey("F5", true) && ScreenKeys().Look(0x74) == 0);   // keys: nothing before the script engine is there
    g_key_code.store([](const char* n) { return std::string(n) == "F5" ? 0x74 : std::string(n) == "PAD_A" ? 0x11000 : -1; });
    CHECK(PressKey("F5", true) && ScreenKeys().Look(0x74) == static_cast<int16_t>(0x8001));   // keys: down, and new
    CHECK(ScreenKeys().Look(0x74) == static_cast<int16_t>(0x8000));   // keys: still held
    PressKey("F5", false);
    CHECK(ScreenKeys().Look(0x74) == 0);   // keys: let go
    PressKey("F5", true), PressKey("F5", false);
    CHECK(ScreenKeys().Look(0x74) == 1 && ScreenKeys().Look(0x74) == 0);   // keys: a tap between two looks is seen once
    CHECK(ScreenKeys().Look(0x75) == 0);   // keys: its neighbour is not
    CHECK(!PressKey("PAD_A", true) && !PressKey("F99", true));   // keys: a pad's button and an unknown name are none
    ScreenKeys().Set(-1, true), ScreenKeys().Set(256, true);
    CHECK(ScreenKeys().Look(-1) == 0 && ScreenKeys().Look(256) == 0);   // keys: a code that is none does nothing
  }

  std::printf("touchpad: %d checks, %d failed\n", g_pass + g_fail, g_fail);
  return g_fail != 0;
}
