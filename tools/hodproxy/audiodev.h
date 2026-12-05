// Audio device option (2026-12-05; design: docs/research/LOCAL_COOP.md section 5). HOD_AUDIO_DEVICE=<endpoint id>
// (or "audio_device <id>" in the copy's hodmods\copy.txt: copyopts.h) plays this copy's sound on that output device
// instead of Windows' default one. The id is the endpoint's MMDevice id, "{0.0.0.00000000}.{guid}" (the subkey of
// HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render that the Mod Loader lists).
//
// The runtime has no device setting: its SDL3 audio driver (rexglue-sdk src/audio/sdl/sdl_audio_driver.cpp) opens
// SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, and SDL's WASAPI backend (thirdparty/sdl3 src/core/windows/SDL_immdevice.c) finds
// the default through an IMMDeviceEnumerator made with CoCreateInstance(CLSID_MMDeviceEnumerator), asking
// GetDefaultAudioEndpoint(eRender) and listening for OnDefaultDeviceChanged. SDL is linked into rexruntime.dll, so
// the proxy points rexruntime's CoCreateInstance import slot at a wrapper: an MMDeviceEnumerator made there is handed
// out inside a small wrapper object whose GetDefaultAudioEndpoint(eRender) answers GetDevice(<id>) (the real default
// when that device can't be opened), and whose notification registrations drop OnDefaultDeviceChanged for eRender
// (else SDL would move the sound to Windows' new default). Everything else is passed to the real objects.
//
// Fail-closed: unset changes nothing; a bad id or a slot that can't be found or written logs "audio: off (why)".
// No new imports: CoCreateInstance and the COM methods are called through the slot's value and the vtables.
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstring>
#include <new>
#include "copyopts.h"

namespace audiodev {

static const GUID kClsidEnum = {0xBCDE0395, 0xE52F, 0x467C, {0x8E, 0x3D, 0xC4, 0x57, 0x92, 0x91, 0x69, 0x2E}};
static const GUID kIidEnum = {0xA95664D2, 0x9614, 0x4F35, {0xA7, 0x46, 0xDE, 0x8D, 0xB6, 0x36, 0x17, 0xE6}};
static const GUID kIidUnknown = {0x00000000, 0x0000, 0x0000, {0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}};
static const GUID kIidNotify = {0x7991EEC9, 0x7E89, 0x4D85, {0x83, 0x90, 0x6C, 0x70, 0x3C, 0xEC, 0x60, 0xC0}};
constexpr int kRender = 0;   // (EDataFlow eRender)

static wchar_t g_id[128];
static bool g_on = false;
static void (*g_log)(const char*, ...) = nullptr;
static volatile LONG g_logged = 0;

// ---- the pure part (offline-tested: test_gameport.cpp)
// An endpoint id as the Mod Loader writes it: "{0.0.0.00000000}.{xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx}" (render
// endpoints start with {0.0.0.; capture ones with {0.0.1.). -> true when it has that shape.
static bool valid_id(const char* s) {
  static const char kHead[] = "{0.0.0.00000000}.{";
  size_t n = strlen(s);
  if (n != 18 + 36 + 1 || strncmp(s, kHead, 18)) return false;
  for (size_t i = 0; i < 36; i++) {
    char c = s[18 + i];
    bool dash = i == 8 || i == 13 || i == 18 || i == 23;
    if (dash ? c != '-' : !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))) return false;
  }
  return s[n - 1] == '}';
}

// ---- COM by hand (x64: one calling convention; vtables as arrays of function pointers)
using QiFn = HRESULT (*)(void*, const GUID&, void**);
using RefFn = ULONG (*)(void*);
static void** vt(void* p) { return *(void***)p; }
static HRESULT qi(void* p, const GUID& g, void** out) { return ((QiFn)vt(p)[0])(p, g, out); }
static ULONG add_ref(void* p) { return ((RefFn)vt(p)[1])(p); }
static ULONG release(void* p) { return ((RefFn)vt(p)[2])(p); }

// The notification client wrapper: forwards all but OnDefaultDeviceChanged(eRender, ...).
struct Notify {
  void* const* vtbl;
  void* inner;   // (the caller's IMMNotificationClient, one reference held)
  volatile LONG ref;
};
static HRESULT n_qi(Notify* s, const GUID& g, void** out) {
  if (!out) return E_POINTER;
  if (!memcmp(&g, &kIidUnknown, sizeof g) || !memcmp(&g, &kIidNotify, sizeof g)) {
    InterlockedIncrement(&s->ref);
    *out = s;
    return S_OK;
  }
  *out = nullptr;
  return E_NOINTERFACE;
}
static ULONG n_add(Notify* s) { return (ULONG)InterlockedIncrement(&s->ref); }
static ULONG n_rel(Notify* s) {
  LONG r = InterlockedDecrement(&s->ref);
  if (!r) {
    release(s->inner);
    delete s;
  }
  return (ULONG)r;
}
static HRESULT n_state(Notify* s, LPCWSTR id, DWORD st) { return ((HRESULT(*)(void*, LPCWSTR, DWORD))vt(s->inner)[3])(s->inner, id, st); }
static HRESULT n_added(Notify* s, LPCWSTR id) { return ((HRESULT(*)(void*, LPCWSTR))vt(s->inner)[4])(s->inner, id); }
static HRESULT n_removed(Notify* s, LPCWSTR id) { return ((HRESULT(*)(void*, LPCWSTR))vt(s->inner)[5])(s->inner, id); }
static HRESULT n_default(Notify* s, int flow, int role, LPCWSTR id) {
  if (flow == kRender) return S_OK;   // (this copy stays on its own device)
  return ((HRESULT(*)(void*, int, int, LPCWSTR))vt(s->inner)[6])(s->inner, flow, role, id);
}
static HRESULT n_prop(Notify* s, LPCWSTR id, const void* key) {   // (PROPERTYKEY passed by value: 20 bytes -> by pointer on x64)
  return ((HRESULT(*)(void*, LPCWSTR, const void*))vt(s->inner)[7])(s->inner, id, key);
}
static void* const kNotifyVt[] = {(void*)&n_qi,    (void*)&n_add,     (void*)&n_rel,     (void*)&n_state,
                                  (void*)&n_added, (void*)&n_removed, (void*)&n_default, (void*)&n_prop};

// The enumerator wrapper.
constexpr int kRegs = 8;
struct Enum {
  void* const* vtbl;
  void* inner;   // (the real IMMDeviceEnumerator, one reference held)
  volatile LONG ref;
  SRWLOCK lock;
  void* client[kRegs];   // (the caller's notification clients and our wrappers of them)
  Notify* wrap[kRegs];
};
static HRESULT e_qi(Enum* s, const GUID& g, void** out) {
  if (!out) return E_POINTER;
  if (!memcmp(&g, &kIidUnknown, sizeof g) || !memcmp(&g, &kIidEnum, sizeof g)) {
    InterlockedIncrement(&s->ref);
    *out = s;
    return S_OK;
  }
  return qi(s->inner, g, out);   // (another interface of the real object: handed out as it is)
}
static ULONG e_add(Enum* s) { return (ULONG)InterlockedIncrement(&s->ref); }
static ULONG e_rel(Enum* s) {
  LONG r = InterlockedDecrement(&s->ref);
  if (!r) {
    for (int i = 0; i < kRegs; i++)
      if (s->wrap[i]) n_rel(s->wrap[i]);
    release(s->inner);
    delete s;
  }
  return (ULONG)r;
}
static HRESULT e_enum(Enum* s, int flow, DWORD mask, void** out) {
  return ((HRESULT(*)(void*, int, DWORD, void**))vt(s->inner)[3])(s->inner, flow, mask, out);
}
static HRESULT e_get(Enum* s, LPCWSTR id, void** out) { return ((HRESULT(*)(void*, LPCWSTR, void**))vt(s->inner)[5])(s->inner, id, out); }
static HRESULT e_default(Enum* s, int flow, int role, void** out) {
  if (flow == kRender && g_on && out) {
    HRESULT h = e_get(s, g_id, out);
    if (SUCCEEDED(h)) {
      // GetDevice also hands out unplugged / disabled endpoints; SDL lists active ones only, so such a "default"
      // would match nothing and SDL would take its first listed device: fall back to Windows' default instead
      DWORD st = 0;
      HRESULT hs = *out ? ((HRESULT(*)(void*, DWORD*))vt(*out)[6])(*out, &st) : E_POINTER;   // IMMDevice::GetState
      if (SUCCEEDED(hs) && st == 1) {   // DEVICE_STATE_ACTIVE
        if (g_log && InterlockedIncrement(&g_logged) <= 4) g_log("audio: default output -> %ls", g_id);
        return h;
      }
      if (*out) release(*out);
      *out = nullptr;
      if (g_log && InterlockedIncrement(&g_logged) <= 4) g_log("audio: device %ls not active (state %lu): Windows' default", g_id, (unsigned long)st);
      return ((HRESULT(*)(void*, int, int, void**))vt(s->inner)[4])(s->inner, flow, role, out);
    }
    if (g_log && InterlockedIncrement(&g_logged) <= 4) g_log("audio: device %ls can't be opened (0x%08lX): Windows' default", g_id, (unsigned long)h);
  }
  return ((HRESULT(*)(void*, int, int, void**))vt(s->inner)[4])(s->inner, flow, role, out);
}
static HRESULT e_reg(Enum* s, void* client) {
  if (!client) return E_POINTER;
  Notify* w = new (std::nothrow) Notify{kNotifyVt, client, 1};
  if (!w) return E_OUTOFMEMORY;
  add_ref(client);
  HRESULT h = ((HRESULT(*)(void*, void*))vt(s->inner)[6])(s->inner, w);
  if (FAILED(h)) {
    n_rel(w);
    return h;
  }
  AcquireSRWLockExclusive(&s->lock);
  int at = -1;
  for (int i = 0; i < kRegs && at < 0; i++)
    if (!s->wrap[i]) at = i;
  if (at >= 0) s->client[at] = client, s->wrap[at] = w;
  ReleaseSRWLockExclusive(&s->lock);
  if (at < 0) {   // (no room to remember it: registered unwrapped instead)
    ((HRESULT(*)(void*, void*))vt(s->inner)[7])(s->inner, w);
    n_rel(w);
    return ((HRESULT(*)(void*, void*))vt(s->inner)[6])(s->inner, client);
  }
  return h;
}
static HRESULT e_unreg(Enum* s, void* client) {
  Notify* w = nullptr;
  AcquireSRWLockExclusive(&s->lock);
  for (int i = 0; i < kRegs && !w; i++)
    if (s->wrap[i] && s->client[i] == client) w = s->wrap[i], s->wrap[i] = nullptr, s->client[i] = nullptr;
  ReleaseSRWLockExclusive(&s->lock);
  if (!w) return ((HRESULT(*)(void*, void*))vt(s->inner)[7])(s->inner, client);
  HRESULT h = ((HRESULT(*)(void*, void*))vt(s->inner)[7])(s->inner, w);
  n_rel(w);
  return h;
}
static void* const kEnumVt[] = {(void*)&e_qi,      (void*)&e_add, (void*)&e_rel, (void*)&e_enum,
                                (void*)&e_default, (void*)&e_get, (void*)&e_reg, (void*)&e_unreg};

// ---- CoCreateInstance
using CciFn = HRESULT(WINAPI*)(const GUID&, void*, DWORD, const GUID&, void**);
static CciFn o_cci = nullptr;
static HRESULT WINAPI h_cci(const GUID& clsid, void* outer, DWORD ctx, const GUID& iid, void** out) {
  HRESULT h = o_cci(clsid, outer, ctx, iid, out);
  if (FAILED(h) || !g_on || !out || !*out || outer || memcmp(&clsid, &kClsidEnum, sizeof clsid) ||
      (memcmp(&iid, &kIidEnum, sizeof iid) && memcmp(&iid, &kIidUnknown, sizeof iid)))
    return h;
  void* inner = *out;
  if (!memcmp(&iid, &kIidUnknown, sizeof iid)) {   // (asked as IUnknown: the enumerator interface of it)
    void* e = nullptr;
    if (FAILED(qi(inner, kIidEnum, &e)) || !e) return h;
    release(inner);
    inner = e;
  }
  Enum* w = new (std::nothrow) Enum{kEnumVt, inner, 1, SRWLOCK_INIT, {}, {}};
  if (!w) return h;   // (the real one, unwrapped)
  *out = w;
  return h;
}

// rexruntime.dll's CoCreateInstance import slot -> h_cci. dir: the exe's folder with a trailing backslash.
static void install(HMODULE runtime, const wchar_t* dir, void (*log)(const char*, ...)) {
  g_log = log;
  char shown[160];
  if (!copyopts::read(dir, L"HOD_AUDIO_DEVICE", "audio_device", shown, sizeof shown)) return;   // (not asked for)
  if (!shown[0] || !_stricmp(shown, "default")) return log("audio: Windows' default output (as asked)");
  if (!valid_id(shown)) return log("audio: off (bad device id \"%s\": {0.0.0.00000000}.{guid} of an output device)", shown);
  if (!runtime) return log("audio: off (rexruntime.dll is not loaded)");
  void** slot = copyopts::import_slot(runtime, "ole32", "CoCreateInstance");
  if (!slot) return log("audio: off (rexruntime.dll's CoCreateInstance import slot not found)");
  MultiByteToWideChar(CP_UTF8, 0, shown, -1, g_id, 128);
  o_cci = (CciFn)*slot;
  g_on = true;
  if (!copyopts::set_slot(slot, (void*)&h_cci)) {
    g_on = false;
    return log("audio: off (rexruntime.dll's CoCreateInstance import slot could not be written)");
  }
  log("audio: on (this copy's sound goes to %s; Windows' default if that device can't be opened)", shown);
}

}  // namespace audiodev
