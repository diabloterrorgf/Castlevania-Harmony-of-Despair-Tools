// Offline checks for audiodev.h (the audio device option) and instance.h (several instances from one game folder).
// Build and run:
//   clang++ -std=c++20 -O1 -fms-runtime-lib=dll tools/hodproxy/test_instance.cpp -lole32 -luser32 -o work/behaviour_dev/out/test_instance.exe
//   test_instance.exe
// (-fms-runtime-lib=dll as the game's exe: the settings-file part needs an _Fiopen import, msvcp140.dll's.)
// The audio part runs on this PC's real MMDeviceEnumerator: through the CoCreateInstance wrapper, the default render
// endpoint becomes the chosen one (an active endpoint that is not Windows' default, when this PC has two).
#include <windows.h>
#include <initguid.h>
#include <mmdeviceapi.h>
#include "audiodev.h"
#include "instance.h"
#include <cstdarg>
#include <cstdio>
#include <fstream>
#include <string>

static int g_fail = 0, g_n = 0;
#define CHECK(c)                                                                \
  do {                                                                          \
    g_n++;                                                                      \
    if (!(c)) g_fail++, std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); \
  } while (0)

static std::string g_last;
static void logv(const char* fmt, ...) {
  char b[1024];
  va_list a;
  va_start(a, fmt);
  vsnprintf(b, sizeof b, fmt, a);
  va_end(a);
  g_last = b;
  std::printf("  log: %s\n", b);
}

static void test_valid_id() {
  std::printf("audio: ids\n");
  CHECK(audiodev::valid_id("{0.0.0.00000000}.{8a1f2c3d-1234-4abc-9def-0123456789ab}"));
  CHECK(audiodev::valid_id("{0.0.0.00000000}.{8A1F2C3D-1234-4ABC-9DEF-0123456789AB}"));
  CHECK(!audiodev::valid_id("{0.0.1.00000000}.{8a1f2c3d-1234-4abc-9def-0123456789ab}"));   // (a capture endpoint)
  CHECK(!audiodev::valid_id("{0.0.0.00000000}.{8a1f2c3d-1234-4abc-9def-0123456789a}"));
  CHECK(!audiodev::valid_id("{0.0.0.00000000}.{8a1f2c3d-1234-4abc-9def-0123456789ag}"));
  CHECK(!audiodev::valid_id("{0.0.0.00000000}.{8a1f2c3d+1234-4abc-9def-0123456789ab}"));
  CHECK(!audiodev::valid_id("Speakers"));
  CHECK(!audiodev::valid_id(""));
}

static std::wstring id_of(IMMDevice* d) {
  LPWSTR s = nullptr;
  std::wstring r;
  if (d && SUCCEEDED(d->GetId(&s))) r = s, CoTaskMemFree(s);
  return r;
}

// A notification client that counts its calls.
struct Counter : IMMNotificationClient {
  LONG ref = 1;
  int defaults = 0, states = 0;
  HRESULT STDMETHODCALLTYPE QueryInterface(REFIID, void** p) override { *p = this; AddRef(); return S_OK; }
  ULONG STDMETHODCALLTYPE AddRef() override { return InterlockedIncrement(&ref); }
  ULONG STDMETHODCALLTYPE Release() override { return InterlockedDecrement(&ref); }
  HRESULT STDMETHODCALLTYPE OnDeviceStateChanged(LPCWSTR, DWORD) override { states++; return S_OK; }
  HRESULT STDMETHODCALLTYPE OnDeviceAdded(LPCWSTR) override { return S_OK; }
  HRESULT STDMETHODCALLTYPE OnDeviceRemoved(LPCWSTR) override { return S_OK; }
  HRESULT STDMETHODCALLTYPE OnDefaultDeviceChanged(EDataFlow, ERole, LPCWSTR) override { defaults++; return S_OK; }
  HRESULT STDMETHODCALLTYPE OnPropertyValueChanged(LPCWSTR, const PROPERTYKEY) override { return S_OK; }
};

static void test_audio_real() {
  std::printf("audio: the wrapper on this PC's enumerator\n");
  CoInitializeEx(nullptr, COINIT_MULTITHREADED);
  audiodev::g_log = &logv;
  audiodev::o_cci = (audiodev::CciFn)&CoCreateInstance;
  // the real default and another active render endpoint
  IMMDeviceEnumerator* real = nullptr;
  CHECK(SUCCEEDED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator), (void**)&real)));
  if (!real) return;
  IMMDevice* def = nullptr;
  std::wstring def_id;
  if (SUCCEEDED(real->GetDefaultAudioEndpoint(eRender, eConsole, &def))) def_id = id_of(def), def->Release();
  std::wstring other;
  IMMDeviceCollection* col = nullptr;
  UINT count = 0;
  if (SUCCEEDED(real->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, &col)) && SUCCEEDED(col->GetCount(&count)))
    for (UINT i = 0; i < count && other.empty(); i++) {
      IMMDevice* d = nullptr;
      if (SUCCEEDED(col->Item(i, &d))) {
        std::wstring s = id_of(d);
        if (s != def_id) other = s;
        d->Release();
      }
    }
  if (col) col->Release();
  std::printf("  default %ls, %u active, other: %ls\n", def_id.c_str(), count, other.empty() ? L"(none)" : other.c_str());
  std::wstring want = other.empty() ? def_id : other;
  if (want.empty()) {
    std::printf("  (no render endpoint on this PC: the real part is skipped)\n");
    real->Release();
    return;
  }
  wcsncpy(audiodev::g_id, want.c_str(), 127);
  // off: the real object comes back
  audiodev::g_on = false;
  IMMDeviceEnumerator* e = nullptr;
  CHECK(SUCCEEDED(audiodev::h_cci(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator), (void**)&e)));
  CHECK(e && *(void* const**)e != audiodev::kEnumVt);
  if (e) e->Release();
  // on: the wrapper
  audiodev::g_on = true;
  e = nullptr;
  CHECK(SUCCEEDED(audiodev::h_cci(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator), (void**)&e)));
  CHECK(e && *(void* const**)e == audiodev::kEnumVt);
  if (!e) return;
  IMMDevice* d = nullptr;
  CHECK(SUCCEEDED(e->GetDefaultAudioEndpoint(eRender, eConsole, &d)) && id_of(d) == want);
  if (d) d->Release();
  d = nullptr;
  CHECK(SUCCEEDED(e->GetDefaultAudioEndpoint(eRender, eMultimedia, &d)) && id_of(d) == want);
  if (d) d->Release();
  // capture is left alone; enumerating and GetDevice pass through
  IMMDevice* cap = nullptr;
  IMMDevice* cap_real = nullptr;
  HRESULT h1 = e->GetDefaultAudioEndpoint(eCapture, eConsole, &cap), h2 = real->GetDefaultAudioEndpoint(eCapture, eConsole, &cap_real);
  CHECK(h1 == h2 && id_of(cap) == id_of(cap_real));
  if (cap) cap->Release();
  if (cap_real) cap_real->Release();
  IMMDeviceCollection* c2 = nullptr;
  UINT n2 = 0;
  CHECK(SUCCEEDED(e->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, &c2)) && SUCCEEDED(c2->GetCount(&n2)) && n2 == count);
  if (c2) c2->Release();
  d = nullptr;
  CHECK(SUCCEEDED(e->GetDevice(def_id.c_str(), &d)) && id_of(d) == def_id);
  if (d) d->Release();
  // QueryInterface: IUnknown and the enumerator are the wrapper
  IUnknown* u = nullptr;
  CHECK(SUCCEEDED(e->QueryInterface(__uuidof(IUnknown), (void**)&u)) && (void*)u == (void*)e);
  if (u) u->Release();
  // notifications: registered wrapped, a default change for render dropped, the rest passed on; unregister unwraps
  Counter cnt;
  CHECK(SUCCEEDED(e->RegisterEndpointNotificationCallback(&cnt)));
  auto* w = (audiodev::Enum*)e;
  CHECK(w->wrap[0] && w->client[0] == &cnt && cnt.ref == 2);
  if (w->wrap[0]) {
    auto* nc = (IMMNotificationClient*)w->wrap[0];
    nc->OnDefaultDeviceChanged(eRender, eConsole, L"x");
    nc->OnDefaultDeviceChanged(eCapture, eConsole, L"x");
    nc->OnDeviceStateChanged(L"x", 1);
    CHECK(cnt.defaults == 1 && cnt.states == 1);
  }
  CHECK(SUCCEEDED(e->UnregisterEndpointNotificationCallback(&cnt)));
  CHECK(!w->wrap[0] && cnt.ref == 1);
  // a bad id: Windows' default
  wcsncpy(audiodev::g_id, L"{0.0.0.00000000}.{00000000-0000-0000-0000-000000000000}", 127);
  d = nullptr;
  CHECK(SUCCEEDED(e->GetDefaultAudioEndpoint(eRender, eConsole, &d)) && id_of(d) == def_id);
  if (d) d->Release();
  CHECK(g_last.find("can't be opened") != std::string::npos);
  // a known but inactive device (unplugged / disabled; GetDevice still opens it): Windows' default too
  IMMDeviceCollection* all = nullptr;
  std::wstring off;
  if (SUCCEEDED(real->EnumAudioEndpoints(eRender, DEVICE_STATE_DISABLED | DEVICE_STATE_UNPLUGGED | DEVICE_STATE_NOTPRESENT, &all))) {
    UINT n = 0;
    all->GetCount(&n);
    IMMDevice* x = nullptr;
    if (n && SUCCEEDED(all->Item(0, &x))) off = id_of(x), x->Release();
    all->Release();
  }
  if (!off.empty() && audiodev::valid_id(std::string(off.begin(), off.end()).c_str())) {
    wcsncpy(audiodev::g_id, off.c_str(), 127);
    d = nullptr;
    CHECK(SUCCEEDED(e->GetDefaultAudioEndpoint(eRender, eConsole, &d)) && id_of(d) == def_id);
    if (d) d->Release();
    CHECK(g_last.find("not active") != std::string::npos);
  } else {
    std::printf("  (no inactive output device on this PC: that check skipped)\n");
  }
  CHECK(e->Release() == 0);
  real->Release();
  audiodev::g_on = false;
}

static void test_audio_install() {
  std::printf("audio: install\n");
  wchar_t tmp[MAX_PATH];
  GetTempPathW(MAX_PATH, tmp);
  SetEnvironmentVariableW(L"HOD_AUDIO_DEVICE", nullptr);
  g_last.clear();
  audiodev::install(GetModuleHandleW(nullptr), tmp, &logv);
  CHECK(g_last.empty());
  SetEnvironmentVariableW(L"HOD_AUDIO_DEVICE", L"Speakers");
  audiodev::install(GetModuleHandleW(nullptr), tmp, &logv);
  CHECK(g_last.find("audio: off (bad device id") != std::string::npos && !audiodev::g_on);
  SetEnvironmentVariableW(L"HOD_AUDIO_DEVICE", L"default");
  audiodev::install(GetModuleHandleW(nullptr), tmp, &logv);
  CHECK(g_last.find("Windows' default output (as asked)") != std::string::npos && !audiodev::g_on);
  SetEnvironmentVariableW(L"HOD_AUDIO_DEVICE", L"{0.0.0.00000000}.{8a1f2c3d-1234-4abc-9def-0123456789ab}");
  audiodev::install(GetModuleHandleW(nullptr), tmp, &logv);   // (this exe imports CoCreateInstance from ole32)
  CHECK(g_last.find("audio: on") != std::string::npos && audiodev::g_on);
  IMMDeviceEnumerator* e = nullptr;
  CHECK(SUCCEEDED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator), (void**)&e)));
  CHECK(e && *(void* const**)e == audiodev::kEnumVt);   // (this exe's own call went through the slot)
  if (e) e->Release();
  SetEnvironmentVariableW(L"HOD_AUDIO_DEVICE", nullptr);
}

static void test_instance_pure() {
  std::printf("instance: pure\n");
  CHECK(instance::same_path_w(L"C:\\Games\\HoD\\harmonyrecomp.toml", L"c:/games/hod/HarmonyRecomp.toml"));
  CHECK(!instance::same_path_w(L"C:\\Games\\HoD\\harmonyrecomp.toml", L"C:\\Games\\HoD\\harmonyrecomp.toml.bak"));
  CHECK(!instance::same_path_w(L"C:\\Games\\HoD\\harmonyrecomp.tom", L"C:\\Games\\HoD\\harmonyrecomp.toml"));
  CHECK(instance::same_path_a("C:/x/harmonyrecomp.toml", "C:\\X\\HARMONYRECOMP.TOML"));
  wchar_t t[64];
  instance::titled(L"HoD", L" - Instance 2", t, 64);
  CHECK(!wcscmp(t, L"HoD - Instance 2"));
  instance::titled(L"HoD - Instance 2", L" - Instance 2", t, 64);
  CHECK(!wcscmp(t, L"HoD - Instance 2"));
  instance::titled(L"0123456789", L" - Instance 2", t, 12);   // (too long for the suffix: the title, cut)
  CHECK(!wcscmp(t, L"0123456789"));
  instance::titled(L"", L" - Instance 3", t, 64);
  CHECK(!wcscmp(t, L" - Instance 3"));
}

// install() on this exe's own import slots: _Fiopen (msvcp140, if this build imports it), CreateWindowExW, SetWindowTextW.
static void test_instance_install() {
  std::printf("instance: install\n");
  wchar_t tmp[MAX_PATH];
  GetTempPathW(MAX_PATH, tmp);
  std::wstring game = std::wstring(tmp) + L"test_instance_game\\", inst = std::wstring(tmp) + L"test_instance_2";
  CreateDirectoryW(game.c_str(), nullptr);
  CreateDirectoryW(inst.c_str(), nullptr);
  FILE* f = _wfopen((game + L"harmonyrecomp.toml").c_str(), L"wb");
  std::fputs("netplay_name = \"main\"\n", f);
  std::fclose(f);
  SetEnvironmentVariableW(L"HOD_INSTANCE", L"7");
  SetEnvironmentVariableW(L"HOD_INSTANCE_DIR", inst.c_str());
  g_last.clear();
  instance::install(GetModuleHandleW(nullptr), GetModuleHandleW(nullptr), game.c_str(), &logv);
  CHECK(g_last.find("settings file off (") != std::string::npos);   // (the instance's file is not there yet)
  CHECK(instance::g_n == 0);
  f = _wfopen((inst + L"\\harmonyrecomp.toml").c_str(), L"wb");
  std::fputs("netplay_name = \"two\"\n", f);
  std::fclose(f);
  CHECK(instance::log_folder(L"X:\\mods") == inst);
  SetEnvironmentVariableW(L"HOD_INSTANCE", L"2");
  instance::install(GetModuleHandleW(nullptr), GetModuleHandleW(nullptr), game.c_str(), &logv);
  CHECK(instance::g_n == 2);
  CHECK(g_last.find("settings file") != std::string::npos);
  CHECK(g_last.find("(3 of 3 slots)") != std::string::npos || g_last.find("(1 of 1 slots)") != std::string::npos ||
        g_last.find("(2 of 2 slots)") != std::string::npos);
  {   // (std::ifstream opens through this exe's msvcp140 _Fiopen slot: the main file's name reads the instance's)
    std::ifstream in(game + L"harmonyrecomp.toml");
    std::string line;
    std::getline(in, line);
    CHECK(line == "netplay_name = \"two\"");
    std::ofstream out(game + L"harmonyrecomp.toml", std::ios::app);   // (a write lands there too)
    out << "x = 1\n";
  }
  {
    FILE* g = _wfopen((game + L"harmonyrecomp.toml").c_str(), L"rb");   // (the main file itself: untouched)
    char b[64] = {};
    fread(b, 1, 63, g);
    fclose(g);
    CHECK(!strcmp(b, "netplay_name = \"main\"\n"));
  }
  CHECK(instance::swap_w((game + L"harmonyrecomp.toml").c_str()) == std::wstring(instance::g_to));
  std::wstring fwd = game + L"HarmonyRecomp.toml";
  for (auto& c : fwd) if (c == L'\\') c = L'/';
  CHECK(instance::swap_w(fwd.c_str()) == std::wstring(instance::g_to));
  std::wstring other = game + L"other.toml";
  CHECK(instance::swap_w(other.c_str()) == other.c_str());
  // the title: this exe's CreateWindowExW / SetWindowTextW calls go through the wrappers
  HWND w = CreateWindowExW(0, L"STATIC", L"HoD", WS_OVERLAPPEDWINDOW, 0, 0, 100, 100, nullptr, nullptr, nullptr, nullptr);
  CHECK(w != nullptr);
  wchar_t t[128] = {};
  GetWindowTextW(w, t, 128);
  CHECK(!wcscmp(t, L"HoD - Instance 2"));
  SetWindowTextW(w, L"HoD 60 FPS");
  GetWindowTextW(w, t, 128);
  CHECK(!wcscmp(t, L"HoD 60 FPS - Instance 2"));
  HWND child = CreateWindowExW(0, L"STATIC", L"child", WS_CHILD, 0, 0, 10, 10, w, nullptr, nullptr, nullptr);
  GetWindowTextW(child, t, 128);
  CHECK(!wcscmp(t, L"child"));
  DestroyWindow(child);
  DestroyWindow(w);
  SetEnvironmentVariableW(L"HOD_INSTANCE", nullptr);
  SetEnvironmentVariableW(L"HOD_INSTANCE_DIR", nullptr);
  DeleteFileW((game + L"harmonyrecomp.toml").c_str());
  DeleteFileW((inst + L"\\harmonyrecomp.toml").c_str());
  RemoveDirectoryW(game.c_str());
  RemoveDirectoryW(inst.c_str());
}

int main() {
  test_valid_id();
  test_audio_real();
  test_audio_install();
  test_instance_pure();
  test_instance_install();
  std::printf("%d checks, %d failed\n", g_n, g_fail);
  return g_fail ? 1 : 0;
}
