// OpenHoD: the SDK's input driver "softpad" (driver.h).
#include "driver.h"

#include <array>
#include <cstdlib>
#include <memory>
#include <optional>
#include <span>

#include <rex/driver_module.h>
#include <rex/logging/log_category.h>
#include <rex/module.h>
#include <rex/settings_registry.h>

#include "../platform/platform.h"
#include "feed.h"
#include "feed_driver.h"

namespace hod::softpad {
namespace {

constexpr const char* kVariable = "HOD_SOFT_PAD";
constexpr int kFirstStateMs = 2000;

struct Handed {
  std::optional<platform::local::Address> address;
  bool wrong = false;
};

const Handed& TakeHanded() {
  static const Handed handed = [] {
    Handed h;
    const std::string text = platform::Env(kVariable);
    if (text.empty()) return h;
    platform::local::Address a;
    if (ParseAddress(text, &a)) h.address = std::move(a);
    else h.wrong = true;
    return h;
  }();
  return handed;
}

Feed& TheFeed() {
  static Feed* feed = new Feed();   // never destroyed (its thread may still be ending at process exit)
  return *feed;
}

class Driver final : public FeedDriver {
 public:
  Driver() : FeedDriver(TheFeed(), "softpad", "Software pad", true) {}

  rex::Result<void> Initialize(rex::IDriverContext&) override {
    const int instance = std::atoi(platform::Env("HOD_INSTANCE").c_str());
    TheFeed().Start(*TakeHanded().address, instance < 1 ? 1 : instance, [](const char* line) { REXLOG_INFO("openhod: {}", line); });
    // (the pads are in before the title's first read; no server: the game starts without a pad and goes on trying)
    if (!TheFeed().WaitFirst(kFirstStateMs)) REXLOG_WARN("openhod: software pads: no state yet, the game starts without a pad");
    return {};
  }
  void Shutdown() override { TheFeed().Stop(); }
};

std::unique_ptr<rex::IDriver> Create() { return std::make_unique<Driver>(); }

constexpr std::array<rex::DriverRegistration, 1> kDrivers = {
    rex::DriverRegistration{rex::DriverType::kInput, "softpad", {}, &Create}};

class Provider final : public rex::Module, public rex::IDriverModule {
 public:
  REX_MODULE_NAME("openhod-softpad")
  REX_SERVES(::rex::IDriverModule)

  std::span<const rex::DriverRegistration> GetDrivers() const override { return kDrivers; }
};

}  // namespace

bool On() { return TakeHanded().address.has_value(); }

void Register(std::vector<rex::IModule*>& modules) {
  static Provider provider;
  if (On()) modules.push_back(&provider);
}

void Configure(rex::SettingsRegistry& settings, std::vector<std::string>& notes) {
  if (TakeHanded().wrong) notes.push_back("software pads: off (HOD_SOFT_PAD is not a pad server's address)");
  if (!On()) return;
  const auto set = [&](rex::SettingLayer layer, const char* name, const char* value) {
    if (auto r = settings.SetText(layer, name, value); !r)
      notes.push_back(std::string(name) + " = " + value + " refused: " + r.error().GetDescription());
  };
  set(rex::SettingLayer::kLock, "hid.drivers", "softpad");
  set(rex::SettingLayer::kEnvironment, "hid.background_input", "true");
  notes.push_back("software pads: on (a test start by Game-sense; real controllers are not read)");
}

bool ButtonsOf(unsigned slot, uint16_t* buttons) {
  State s;
  if (!TheFeed().Read(slot + 1, &s)) return false;
  *buttons = s.buttons;
  return true;
}

}  // namespace hod::softpad
