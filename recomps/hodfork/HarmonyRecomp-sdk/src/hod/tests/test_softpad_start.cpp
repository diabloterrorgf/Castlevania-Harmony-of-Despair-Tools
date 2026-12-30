// openhod: src/hod/softpad/driver.h against the SDK's own settings registry: a normal start has no software pad and no way in
// for one (no module, no driver, no setting touched, no thread, no pipe), whatever the settings say; a test start has the
// software pads as its only input driver. Three starts of this program, since a start reads HOD_SOFT_PAD once.
// Build and run: src\hod\tests\run_tests.cmd (links the SDK's rexbase).
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#include <rex/driver_module.h>
#include <rex/module.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>

#include "../softpad/driver.h"

#if defined(_WIN32)
#include <windows.h>
#include <tlhelp32.h>
#endif

static int g_fail, g_pass;
#define CHECK(c)                                             \
  do {                                                       \
    if (c) {                                                 \
      g_pass++;                                              \
    } else {                                                 \
      g_fail++;                                              \
      std::printf("FAIL %s, line %d: %s\n", g_mode, __LINE__, #c); \
    }                                                        \
  } while (0)
static const char* g_mode = "";

// The settings the driver may touch, as the SDK's InputSettings has them (hid/input_system.h).
class Hid final : public rex::SettingOwner {
 public:
  Hid() : SettingOwner("hid") {}
  REX_SETTING(std::string, drivers, "sdl3", "", rex::kInitOnly);
  REX_SETTING(bool, background_input, false, "");
  REX_SETTING(rex::u32, only_pad, 0, "", rex::kInitOnly);
  REX_SETTING(bool, shared_pads, false, "", rex::kInitOnly);
};

#if defined(_WIN32)
static int Threads() {
  int n = 0;
  const HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
  THREADENTRY32 t{sizeof t};
  for (BOOL more = Thread32First(s, &t); more; more = Thread32Next(s, &t)) n += t.th32OwnerProcessID == GetCurrentProcessId();
  CloseHandle(s);
  return n;
}
// Pipes of this name on the PC (another test's may be there: only a change counts).
static int Pipes() {
  int n = 0;
  WIN32_FIND_DATAW f;
  const HANDLE h = FindFirstFileW(L"\\\\.\\pipe\\*", &f);
  if (h == INVALID_HANDLE_VALUE) return -1;
  do n += std::wstring(f.cFileName).find(L"openhod-pad") != std::wstring::npos;
  while (FindNextFileW(h, &f));
  FindClose(h);
  return n;
}
#else
static int Threads() { return 0; }
static int Pipes() { return 0; }
#endif

static int Start(const std::string& mode) {
  using rex::SettingLayer;
  const bool on = mode == "on";
  auto& settings = rex::GetSettingsRegistry();
  static Hid hid;
  CHECK(settings.Register(hid).has_value());
  // as the game's own defaults and a player's file set them
  CHECK(settings.SetText(SettingLayer::kTitle, "hid.background_input", "true").has_value());
  const int threads = Threads(), pipes = Pipes();
  std::vector<rex::IModule*> modules;
  std::vector<std::string> notes;
  hod::softpad::Register(modules);
  hod::softpad::Configure(settings, notes);
  CHECK(hod::softpad::On() == on);
  CHECK(modules.size() == (on ? 1u : 0u));
  // (what comes after: the game's defaults, the file, the environment, the command line; never through the driver)
  (void)settings.SetText(SettingLayer::kTitle, "hid.drivers", "xinput,sdl3");
  CHECK(hid.drivers.Get() == (on ? "softpad" : "xinput,sdl3"));
  (void)settings.SetText(SettingLayer::kFile, "hid.drivers", "xinput");
  CHECK(hid.drivers.Get() == (on ? "softpad" : "xinput"));
  (void)settings.SetText(SettingLayer::kFile, "hid.background_input", "false");
  CHECK(hid.background_input.Get() == on);   // (a normal start: the player's file decides, as before)
  (void)settings.SetText(SettingLayer::kCommandLine, "hid.drivers", on ? "xinput" : "softpad");
  CHECK(hid.drivers.Get() == "softpad");
  modules.clear();
  hod::softpad::Register(modules);   // (naming the driver doesn't bring it: there is no module that has it)
  CHECK(modules.size() == (on ? 1u : 0u));
  if (on) {
    auto* provider = static_cast<rex::IDriverModule*>(modules[0]->QueryInterface(rex::IDriverModule::kInterface.name, rex::IDriverModule::kInterface.version));
    CHECK(provider && provider->GetDrivers().size() == 1 && provider->GetDrivers()[0].name == "softpad");
    CHECK(notes.size() == 1);
  } else {
    CHECK(notes.size() == (mode == "wrong" ? 1u : 0u));
  }
  CHECK(Threads() <= threads && Pipes() <= pipes);   // (a test start too: the feed starts with the driver, not before)
  settings.Unregister(hid);
  return g_fail;
}

int main(int argc, char** argv) {
  if (argc > 1) {
    g_mode = argv[1];
    Start(argv[1]);
    std::printf("%s: %d passed, %d failed\n", g_mode, g_pass, g_fail);
    return g_fail ? 1 : 0;
  }
  const std::string self = std::string("\"") + argv[0] + "\"";
  struct { const char *mode, *value; } starts[] = {{"normal", ""}, {"wrong", "1"},
#if defined(_WIN32)
                                                   {"on", "pipe:\\\\.\\pipe\\openhod-pad-start"}};
#else
                                                   {"on", "socket:@openhod-pad-start"}};
#endif
  int bad = 0;
  for (const auto& s : starts) {
#if defined(_WIN32)
    _putenv_s("HOD_SOFT_PAD", s.value);
    const int rc = std::system(("\"" + self + " " + s.mode + "\"").c_str());
#else
    setenv("HOD_SOFT_PAD", s.value, 1);
    const int rc = std::system((self + " " + s.mode).c_str());
#endif
    bad += rc != 0;
  }
  std::printf("test_softpad_start: 3 starts, %d failed\n", bad);
  return bad ? 1 : 0;
}
