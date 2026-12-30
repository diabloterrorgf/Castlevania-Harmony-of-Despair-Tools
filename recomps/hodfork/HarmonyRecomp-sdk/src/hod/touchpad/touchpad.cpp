// OpenHoD: the touch controls' pad (touchpad.h).
#include "touchpad.h"

#include "keys.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <memory>
#include <span>

#include <rex/driver_module.h>
#include <rex/module.h>
#include <rex/settings_registry.h>

#include "../ports/loading_page.h"
#include "../softpad/feed_driver.h"

#if defined(__ANDROID__)
#include <jni.h>
#endif

namespace hod::touchpad {
namespace {

// What the driver gave last, for each kind of read (OwnButtons)
struct Given {
  softpad::State state, extremes;
  uint16_t presses = 0;
};
Given g_given;

class Driver final : public softpad::FeedDriver {
 public:
  Driver() : FeedDriver(ThePad(), "touchpad", "Touch controls", false) {}
  rex::Result<void> Initialize(rex::IDriverContext&) override { return {}; }
  void Shutdown() override {}

  rex::Result<rex::hid::PadState> GetDeviceState(rex::hid::PadDeviceID id) override {
    auto r = FeedDriver::GetDeviceState(id);
    g_given.state = r ? softpad::State{r->buttons, r->left_trigger, r->right_trigger} : softpad::State{};
    return r;
  }
  rex::u16 TakeDevicePresses(rex::hid::PadDeviceID id) override { return g_given.presses = FeedDriver::TakeDevicePresses(id); }
  bool TakeDeviceExtremes(rex::hid::PadDeviceID id, rex::hid::PadState& out) override {
    const bool any = FeedDriver::TakeDeviceExtremes(id, out);
    g_given.extremes = any ? softpad::State{0, out.left_trigger, out.right_trigger} : softpad::State{};
    return any;
  }
};

std::unique_ptr<rex::IDriver> Create() { return std::make_unique<Driver>(); }

constexpr std::array<rex::DriverRegistration, 1> kRegistered = {
    rex::DriverRegistration{rex::DriverType::kInput, "touchpad", {}, &Create}};

class Provider final : public rex::Module, public rex::IDriverModule {
 public:
  REX_MODULE_NAME("openhod-touchpad")
  REX_SERVES(::rex::IDriverModule)

  std::span<const rex::DriverRegistration> GetDrivers() const override { return kRegistered; }
};

}  // namespace

softpad::Feed& ThePad() {
  static softpad::Feed* pad = new softpad::Feed();   // (never destroyed: the app's thread may still call at process exit)
  return *pad;
}

void Register(std::vector<rex::IModule*>& modules) {
  static Provider provider;
  modules.push_back(&provider);
}

void Configure(rex::SettingsRegistry& settings, std::vector<std::string>& notes) {
  if (auto r = settings.SetText(rex::SettingLayer::kTitle, "hid.drivers", kDrivers); !r)
    notes.push_back("touch controls: off (hid.drivers: " + r.error().GetDescription() + ")");
}

void Set(bool there, const softpad::State& state) {
  if (there) ThePad().Apply({{kPadId, state}});
  else ThePad().Apply({});
}

namespace {
std::atomic<int64_t> g_notice_until{0};   // (the steady clock's ms)
}

void Notice(double seconds) {
  const int64_t until = loadingpage::NowMs() + static_cast<int64_t>(seconds * 1000);
  int64_t old = g_notice_until.load();
  while (old < until && !g_notice_until.compare_exchange_weak(old, until)) {
  }
}

bool NoticeShows() { return loadingpage::NowMs() < g_notice_until.load(); }

bool OwnButtons(uint64_t device, Pass pass, uint16_t* buttons, uint8_t* lt, uint8_t* rt) {
  if ((device & 0x00FFFFFFFFFFFFFFull) != kPadId) return false;   // (the top byte is the driver's place in the SDK's list)
  const softpad::State s = pass == Pass::kState      ? g_given.state
                           : pass == Pass::kPresses  ? softpad::State{g_given.presses}
                                                     : g_given.extremes;
  *buttons = s.buttons, *lt = s.lt, *rt = s.rt;
  return true;
}

}  // namespace hod::touchpad

#if defined(__ANDROID__)
// HoD Tools' tools/recompfork/android/java/dev/openhod/app/GameActivity.java, on the app's own thread. buttons: the title's XINPUT
// bits (the d-pad's too: the stick sends directions).
extern "C" JNIEXPORT void JNICALL Java_dev_openhod_app_GameActivity_nativeTouch(JNIEnv*, jclass, jboolean there, jint buttons,
                                                                                jint lt, jint rt) {
  const auto trigger = [](jint v) { return static_cast<uint8_t>(std::clamp<jint>(v, 0, 255)); };
  hod::softpad::State s;
  s.buttons = static_cast<uint16_t>(buttons);
  s.lt = trigger(lt), s.rt = trigger(rt);
  hod::touchpad::Set(there != JNI_FALSE, s);
}

// A key of a keyboard went down or up on the screen, for mods' scripts (keys.h). name: as scripts call it. False: there is none.
extern "C" JNIEXPORT jboolean JNICALL Java_dev_openhod_app_GameActivity_nativeKey(JNIEnv* env, jclass, jstring name, jboolean down) {
  const char* text = name ? env->GetStringUTFChars(name, nullptr) : nullptr;
  if (!text) return JNI_FALSE;
  const bool known = hod::touchpad::PressKey(text, down != JNI_FALSE);
  env->ReleaseStringUTFChars(name, text);
  return known ? JNI_TRUE : JNI_FALSE;
}

// The ITEM button went down.
extern "C" JNIEXPORT void JNICALL Java_dev_openhod_app_GameActivity_nativeItem(JNIEnv*, jclass) { hod::touchpad::Item(); }

// A stage is played now (else the menus' layout).
extern "C" JNIEXPORT jboolean JNICALL Java_dev_openhod_app_GameActivity_nativeInStage(JNIEnv*, jclass) {
  return hod::loadingpage::Playing() ? JNI_TRUE : JNI_FALSE;
}

// The open menu page takes LT and RT.
extern "C" JNIEXPORT jboolean JNICALL Java_dev_openhod_app_GameActivity_nativeMenuTurns(JNIEnv*, jclass) {
  return hod::touchpad::MenuTurns() ? JNI_TRUE : JNI_FALSE;
}

// A notice shows at the bottom of the picture.
extern "C" JNIEXPORT jboolean JNICALL Java_dev_openhod_app_GameActivity_nativeNotice(JNIEnv*, jclass) {
  return hod::touchpad::NoticeShows() ? JNI_TRUE : JNI_FALSE;
}
#endif
