// hodproxy: a dxgi.dll put next to harmonyrecomp.exe (Dojutsu's and Wrexxial's HarmonyRecomp) that lets content
// packages bring enemy DLLs of their own, without rebuilding the exe.
//
// HarmonyRecomp runs only recompiled code: the exe fills a table "guest DLL path -> host library" at start, calling
// rex::system::KernelState::RegisterRecompiledModule (exported by rexruntime.dll, imported by name by the exe) once
// per module it was built with. A guest DLL whose path is not in that table loads as data and its first call traps.
// This proxy patches the exe's import slot for that function: after the exe's own first registration it registers the
// modules listed in <exe folder>\hodmods\modules.txt (written by the HoD editor / mod loader), whose host libraries
// were built against the same rexruntime.dll (the list names its time stamp and size; on a mismatch nothing is added,
// as a module built for another SDK would crash).
//
// Everything else is the real dxgi.dll: <exe folder>\dxgi.chain.dll when present (another dxgi mod, such as ReShade,
// renamed), else the system's. All 20 exports are forwarded by ordinal-preserving jump stubs.
//
// modules.txt:
//   # comments
//   runtime <file name> <TimeDateStamp hex> <SizeOfImage hex>
//   module <guest path>|<pe name>|<host library, relative to hodmods\ or absolute>
//
// It also lets custom enemies made from base-game (exe) enemies exist ("baseclones", below): at each stage start it
// adds their names to the exe's class map, pointing at their base class's own factory (data only), or, for one with an
// AI or sprites of its own (hodmods\baseclones.txt), at a factory of ours that gives the new object a copy of its
// class's vtable whose think and first-update slots are ours ("bcx", below). The original classes, their vtables and
// their objects are never changed.
//
// And it runs the engine kind collision_shapes (mods' own collision shapes) when a start's kind file names any
// ("extended collision", below; collshapes.h): Wrexxial v0.6.0 only, after a boot self-check.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdarg>
#include <memory>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "../enemyai/hodai_exe.h"   // (the AI of base clones: hodai_vm.h's VM on exe objects)
#include "../enemyai/hodai_sound.h" // (custom enemies' own sounds: their banks, loaded once a stage, cues by name)
#include "bcxkeep.h"                // (which base-game copies keep their settings: bcx_read_settings)
#include "dlcspr.h"                 // (recoloured DLC variants' own sprite names: ds_read, h_ds_first, h_ds_load)
#include "modlines.h"               // (modules.txt rules across lines: the shot-module pool, names, slots)
#include "collshapes.h"             // (the game mod Extended collision: half and quarter blocks)
#include "gameport.h"               // (HOD_GAME_PORT, copyopts.h: two copies of the game on one PC)
#include "padmap.h"                 // (HOD_PAD: each copy its own pad)
#include "audiodev.h"               // (HOD_AUDIO_DEVICE: each copy its own output device)
#include "instance.h"               // (HOD_INSTANCE / _DIR: several instances from one game folder)
#include "powerqos.h"               // (opts out of Windows 11's background throttling: B-game-slow-unfocused)
#include "hubmasks.h"               // (AOB-style fingerprints of the checked game functions, 0.5.1)
// (enemy patrol paths, enemypaths.h: set once its file loads with rows; an AI's `move path` (hodai_exe.h move 9, through
// bcx_services) and the behaviour API's hod.enemy_path ask them. path_step: one frame along the path of a recorded
// object, its velocity (px/s) in vx / vy: 1 moving, 0 waiting at a point, 2 a "once" path ended, -1 no path)
static int (*g_ep_path_step)(uint8_t* b, uint32_t obj, double speed, bool fly, double* vx, double* vy) = nullptr;
static int (*g_ep_path_has)(uint8_t* b, uint32_t obj) = nullptr;
static int (*g_ep_path_anim)(uint8_t* b, uint32_t obj, int k) = nullptr;   // (path_step's picture: hodai_exe.h)
#define BH_ENEMY_PATH_STEP g_ep_path_step   // (hod.enemy_path asks it: bh_game_api.h)
#ifdef HOD_FEATURE_BEHAVIOUR
#include "behaviour/bh_engine.h"    // (the behaviour engine: Lua + WebAssembly mods; runs only with HOD_BEHAVIOUR set)
#endif
#ifdef HOD_FEATURE_BEHAVIOUR
#include "ovl_d3d12.h"   // (the proxy's own overlay layer: the script debug panel drawn at present time)
#endif

// ---------------------------------------------------------------------------------------------------- forwarding
#define DXGI_EXPORTS(X)                                                                                      \
  X(ApplyCompatResolutionQuirking) X(CompatString) X(CompatValue) X(CreateDXGIFactory) X(CreateDXGIFactory1) \
  X(CreateDXGIFactory2) X(DXGID3D10CreateDevice) X(DXGID3D10CreateLayeredDevice)                             \
  X(DXGID3D10GetLayeredDeviceSize) X(DXGID3D10RegisterLayers) X(DXGIDeclareAdapterRemovalSupport)            \
  X(DXGIDisableVBlankVirtualization) X(DXGIDumpJournal) X(DXGIGetDebugInterface1)                            \
  X(DXGIReportAdapterConfiguration) X(PIXBeginCapture) X(PIXEndCapture) X(PIXGetCaptureState)                \
  X(SetAppCompatStringPointer) X(UpdateHMDEmulationStatus)

extern "C" {
#define DECLARE_PTR(n) void* hod_real_##n = nullptr;
DXGI_EXPORTS(DECLARE_PTR)
#undef DECLARE_PTR
}

// Each export jumps through its pointer (arguments untouched). A missing export in an old dxgi returns E_NOTIMPL.
extern "C" long hod_missing() { return 0x80004001L; }
#define DEFINE_STUB(n)                                                          \
  extern "C" __attribute__((naked)) void hod_stub_##n() {                       \
    __asm__ volatile("movq hod_real_" #n "(%rip), %rax\n\t"                     \
                     "testq %rax, %rax\n\t"                                     \
                     "jz 1f\n\t"                                                \
                     "jmpq *%rax\n"                                             \
                     "1:\n\t"                                                   \
                     "jmp hod_missing\n\t");                                    \
  }
DXGI_EXPORTS(DEFINE_STUB)
#undef DEFINE_STUB

static HMODULE g_self, g_real;
static wchar_t g_dir[32768];           // the exe's folder, with a trailing backslash (long paths too)
static FILE* g_log;
// one line at a time: the game logs from more than one thread (two lines were seen glued together in hodproxy.log).
// A slim reader/writer lock initialised statically (SRWLOCK_INIT: no DllMain work, no thread-local storage)
static SRWLOCK g_log_lock = SRWLOCK_INIT;

static void logf(const char* fmt, ...) {
  if (!g_log) return;
  AcquireSRWLockExclusive(&g_log_lock);
  va_list a;
  va_start(a, fmt);
  vfprintf(g_log, fmt, a);
  va_end(a);
  fputc('\n', g_log);
  fflush(g_log);
  ReleaseSRWLockExclusive(&g_log_lock);
}

static const char kMark[] = "dxgi.dll proxy for HarmonyRecomp enemy modules";   // (also how the tools know us)

// (the read buffer on the heap: this runs under DllMain's proxy_attach, whose frame stays small)
static bool file_has_mark(const std::wstring& path) {
  FILE* f = _wfopen(path.c_str(), L"rb");
  if (!f) return false;
  std::string data;
  std::vector<char> buf(1 << 16);
  size_t n;
  while ((n = fread(buf.data(), 1, buf.size(), f)) > 0) data.append(buf.data(), n);
  fclose(f);
  return data.find(kMark) != std::string::npos;
}

static bool load_real() {
  std::wstring chain = std::wstring(g_dir) + L"dxgi.chain.dll";
  if (GetFileAttributesW(chain.c_str()) != INVALID_FILE_ATTRIBUTES) {
    if (file_has_mark(chain)) {   // (another copy of this proxy: forwarding to it would loop forever)
      logf("dxgi: dxgi.chain.dll is a HoD proxy too: ignored");
    } else {
      g_real = LoadLibraryW(chain.c_str());
      if (g_real == g_self) g_real = nullptr;
      logf("dxgi: chain %s", g_real ? "loaded" : "FAILED to load");
    }
  }
  if (!g_real) {
    wchar_t sys[MAX_PATH];
    UINT n = GetSystemDirectoryW(sys, MAX_PATH);
    if (!n || n >= MAX_PATH - 12) return false;
    wcscat_s(sys, L"\\dxgi.dll");
    g_real = LoadLibraryW(sys);
  }
  if (!g_real) return false;
#define RESOLVE(n) hod_real_##n = (void*)GetProcAddress(g_real, #n);
  DXGI_EXPORTS(RESOLVE)
#undef RESOLVE
  return true;
}

// ---------------------------------------------------------------------------------------------------- modules
struct Module {
  std::string guest, pe, lib;
  uint32_t slot = 0;   // (a clone line's fourth field, its clone slot; 0 when the line names none: modlines.h)
  bool shot = false;   // (a mod's own shot module: counts against the pool)
};
using RegisterFn = void (*)(void* kernel_state, const char* pe, const char* guest, const char* lib);
static RegisterFn g_orig_register;
static std::vector<Module> g_modules;
static bool g_mod_modules;   // (one of the hub builds' extra lines was registered: a game mod's own module)
static volatile LONG g_added;
static const char kRegisterName[] = "?RegisterRecompiledModule@KernelState@system@rex@@QEAAXPEBD00@Z";

static bool pe_stamp(HMODULE m, DWORD* ts, DWORD* size) {
  auto* dos = (IMAGE_DOS_HEADER*)m;
  if (!m || dos->e_magic != IMAGE_DOS_SIGNATURE) return false;
  auto* nt = (IMAGE_NT_HEADERS*)((BYTE*)m + dos->e_lfanew);
  *ts = nt->FileHeader.TimeDateStamp;
  *size = nt->OptionalHeader.SizeOfImage;
  return true;
}

static std::string narrow_path(const std::wstring& w) {
  // The runtime turns the library name (a char string) into a path with the system code page: a path that code
  // page cannot spell goes as its 8.3 short form.
  BOOL lossy = FALSE;
  static char buf[32768 * 4];
  if (GetACP() == CP_UTF8) {   // ("Use Unicode UTF-8" systems: no best-fit flags allowed, and every path can be spelled)
    int u = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), -1, buf, sizeof buf, nullptr, nullptr);
    return u > 0 ? std::string(buf) : std::string();
  }
  int n = WideCharToMultiByte(CP_ACP, WC_NO_BEST_FIT_CHARS, w.c_str(), -1, buf, sizeof buf, nullptr, &lossy);
  if (n > 0 && !lossy) return buf;
  static wchar_t sh[32768];
  DWORD sn = GetShortPathNameW(w.c_str(), sh, 32768);
  if (sn && sn < 32768) {   // (8.3 names may be off: then the short form is lossy too)
    lossy = FALSE;
    n = WideCharToMultiByte(CP_ACP, WC_NO_BEST_FIT_CHARS, sh, -1, buf, sizeof buf, nullptr, &lossy);
    if (n > 0 && !lossy) return buf;
  }
  return std::string();
}

// The tools' list (modules.txt) names the rexruntime build it was written for; base clones run only when it names the
// running one (set below). That proves the tools synced since the last game update, NOT that this build lays out the
// PPCContext as the builds the tools were made with: base clones (guest_insert's register save, fpscr at 0x144) assume
// that layout, as the other hooks and the AI engine in the cloned modules do.
static bool g_runtime_match;

#ifdef HOD_FEATURE_HUB
// Marks for the tools (as redirects.h's "hodredirects 1"): a hub build that accepts the fixed modules.txt lines below
// holds these bytes whole (hodlib/playerhost and cotmkit look for them). Logged once at start, so they stay linked.
// Both player marks stay: the first tells older tools that seat 12 is accepted, the second that all four
// character seats are (data/player/dlltest12.dll .. dlltest15.dll, CHARACTER_SLOTS_DESIGN §4).
static const char kMarkPlayerModule[] = "hodplayermodule dlltest12";        // (seat 12's player module line)
static const char kMarkPlayerSeats[] = "hodplayermodule dlltest12-15";      // (the four seats' player module lines)
static const char kMarkShotModules2[] = "hodshotmodules 2";            // (any dll/shot/dllshot<3-12 of a-z 0-9>.dll line)
// The shot-module pool (modlines.h): dll/shot/dllshot<1-24 of a-z 0-9>.dll, a clone line's optional fourth field (its
// clone slot), one name or slot offered twice refused, at most this many shot modules (keep it modlines::kShotPool).
static const char kMarkShotModules3[] = "hodshotmodules 3";
static const char kMarkShotPool[] = "hodshotpool 64";   // (64: the 64 clone slots too, 2026-12-08; 32 before)

// Whether the exe registers this guest module path itself: its readable, non-exec, non-discardable sections hold the
// path (any case, NUL-terminated: the string itself, or the tail of a folded one; the registry's strings are data, so
// the 46 MB of code is not searched).
static bool exe_registers(const std::string& g) {
  HMODULE exe = GetModuleHandleW(nullptr);
  auto* nt = (IMAGE_NT_HEADERS*)((BYTE*)exe + ((IMAGE_DOS_HEADER*)exe)->e_lfanew);
  auto* sec = IMAGE_FIRST_SECTION(nt);
  for (WORD i = 0; i < nt->FileHeader.NumberOfSections; i++, sec++) {
    if (!(sec->Characteristics & IMAGE_SCN_MEM_READ) || (sec->Characteristics & (IMAGE_SCN_MEM_DISCARDABLE | IMAGE_SCN_MEM_EXECUTE)))
      continue;
    const char* p = (const char*)exe + sec->VirtualAddress;
    size_t n = (std::min)((size_t)sec->Misc.VirtualSize, (size_t)sec->SizeOfRawData), m = g.size() + 1;
    char first = (char)(g[0] | 0x20);
    for (size_t k = 0; n >= m && k <= n - m; k++)
      if ((p[k] | 0x20) == first && !_memicmp(p + k, g.c_str(), g.size()) && !p[k + g.size()]) return true;
  }
  return false;
}
#endif

static void read_modules(HMODULE runtime, const char* runtime_name) {
  std::wstring list = std::wstring(g_dir) + L"hodmods\\modules.txt";
  FILE* f = _wfopen(list.c_str(), L"r");
  if (!f) {
    logf("modules: no hodmods\\modules.txt (nothing to add)");
    return;
  }
  DWORD ts = 0, size = 0;
  pe_stamp(runtime, &ts, &size);
  bool runtime_ok = false, runtime_seen = false;
  std::vector<char> line_buf(2048);   // (on the heap: this runs under DllMain's proxy_attach, whose frame stays small)
  char* line = line_buf.data();
  std::vector<Module> mods;
#ifdef HOD_FEATURE_HUB
  logf("modules: extra lists: %s, %s, %s, %s, %s", kMarkPlayerModule, kMarkPlayerSeats, kMarkShotModules2, kMarkShotModules3,
       kMarkShotPool);
#endif
  while (fgets(line, (int)line_buf.size(), f)) {
    size_t l = strlen(line);
    while (l && (line[l - 1] == '\n' || line[l - 1] == '\r' || line[l - 1] == ' ')) line[--l] = 0;
    if (!l || line[0] == '#') continue;
    if (!strncmp(line, "runtime ", 8)) {
      char name[260] = {};
      unsigned long t = 0, s = 0;
      runtime_seen = true;
      if (sscanf_s(line + 8, "%259s %lx %lx", name, (unsigned)sizeof name, &t, &s) == 3) {
        runtime_ok = t == ts && s == size;
        logf("modules: built for %s %08lX %08lX; running %s %08lX %08lX: %s", name, t, s, runtime_name,
             (unsigned long)ts, (unsigned long)size, runtime_ok ? "match" : "MISMATCH (rebuild the modules)");
      }
      continue;
    }
    if (!strncmp(line, "module ", 7)) {
      Module m;
      std::string slot_text;
      if (!modlines::split_fields(line + 7, &m.guest, &m.pe, &m.lib, &slot_text)) {
        logf("modules: bad line: %s", line);
        continue;
      }
      // Only cloned enemies' modules, named the way the tools name them: dll/enemy/dll_xxxxx.dll (5 letters or
      // digits, never one of the official DLLs: this list is registered after the exe's first module, so a name the
      // exe registers later would otherwise be ours), and a library in hodmods\modules named after it.
      const std::string& g = m.guest;
      bool shape = g.size() == 23 && !g.compare(0, 14, "dll/enemy/dll_") && !g.compare(19, 4, ".dll");
      for (size_t i = 14; shape && i < 19; i++) shape = (g[i] >= 'a' && g[i] <= 'z') || (g[i] >= '0' && g[i] <= '9');
      static const char* const kOfficial[] = {"dll/enemy/dll_fcaxe.dll", "dll/enemy/dll_fcbat.dll", "dll/enemy/dll_fcskl.dll"};
      for (const char* o : kOfficial) shape = shape && g != o;
      std::string want_pe = shape ? g.substr(10) : "", want_lib = "modules\\harmonyrecomp_" + want_pe;   // (shape first)
      bool clone = shape;   // (an enemy or shot clone line: the only ones that may name a clone slot)
#ifdef HOD_FEATURE_HUB
      // (hub builds: a fixed list of other modules, each exactly this line, never an official module's name:
      //  - the character seats' player modules, one per seat 12-15 (data/player/dlltest12.dll .. dlltest15.dll):
      //    seat 12 is the Nathan port's (Simon's dllSimon.dll rebased to 0x836C0000 with Dana's patches), seats 13-15
      //    clones in the pool 0x85700000-0x85D00000, all built by the clone kit; the game loads only the party's, and
      //    the runtime itself refuses overlapping images, so no address is checked here.)
      //  (Shot modules take the generic shot rule below; no mod's module names are listed here: audit A3.)
      // An exe that registers that path itself (a build with it compiled in) keeps its own: ours would come first and
      // the runtime keeps the first registration, so the line is refused when the exe's readable sections hold the path.
      if (!shape) {
        static const char* const kExtra[][2] = {
            {"data/player/dlltest12.dll", "dlltest12"},
            {"data/player/dlltest13.dll", "dlltest13"},
            {"data/player/dlltest14.dll", "dlltest14"},
            {"data/player/dlltest15.dll", "dlltest15"},
        };
        for (auto& x : kExtra) {
          if (g != x[0]) continue;
          if (exe_registers(g)) {
            logf("modules: the exe registers %s itself: its own is kept", g.c_str());
            break;
          }
          std::string lower = x[1];
          for (char& c : lower) c = c >= 'A' && c <= 'Z' ? (char)(c + 32) : c;
          shape = true, want_pe = lower + ".dll", want_lib = std::string("modules\\harmonyrecomp_") + x[1] + ".dll";
          break;
        }
      }
      // (hub builds: a mod's own shot module (Enemy Maker M5's from-scratch enemies, the CotM kit's shot/soul/spell
      //  clones; each at its own clone slot): dll/shot/dllshot<1-24 of a-z 0-9>.dll, PE dllshot<name>.dll, library
      //  modules\harmonyrecomp_dllshot<name>.dll in any case, as the enemy clones' rule; never the official
      //  dllshotfcaxe, nor a path the exe registers itself. Marks "hodshotmodules 2" (3-12), "hodshotmodules 3"
      //  (1-24, the pool: modlines.h); audit A3)
      if (!shape) {
        bool shot = modlines::shot_path_ok(g);
        if (shot && exe_registers(g)) {
          logf("modules: the exe registers %s itself: its own is kept", g.c_str());
          shot = false;
        }
        if (shot) shape = true, clone = true, m.shot = true, want_pe = g.substr(9), want_lib = "modules\\harmonyrecomp_" + want_pe;
      }
#endif
      if (!slot_text.empty() && (!clone || !modlines::parse_slot(slot_text, &m.slot))) {
        logf("modules: refused line (its clone slot): %s", line);
        continue;
      }
      if (!shape || m.pe != want_pe || _stricmp(m.lib.c_str(), want_lib.c_str())) {
        logf("modules: refused line: %s", line);
        continue;
      }
      int wn = MultiByteToWideChar(CP_UTF8, 0, m.lib.c_str(), -1, nullptr, 0);
      std::wstring wlib(wn ? wn - 1 : 0, L'\0');
      if (wn) MultiByteToWideChar(CP_UTF8, 0, m.lib.c_str(), -1, wlib.data(), wn);
      std::wstring full = std::wstring(g_dir) + L"hodmods\\" + wlib;
      if (GetFileAttributesW(full.c_str()) == INVALID_FILE_ATTRIBUTES) {
        logf("modules: %s: host library missing", m.guest.c_str());
        continue;
      }
      m.lib = narrow_path(full);
      if (m.lib.empty()) {
        logf("modules: %s: the library path cannot be passed to the runtime", m.guest.c_str());
        continue;
      }
      // The runtime names libraries without their extension (Wrexxial's SDK adds ".dll"; LoadLibrary adds it to a
      // name that has none), so the path goes without it.
      if (m.lib.size() > 4 && !_stricmp(m.lib.c_str() + m.lib.size() - 4, ".dll")) m.lib.resize(m.lib.size() - 4);
      mods.push_back(m);
    }
  }
  fclose(f);
  {   // (across lines: one name or slot offered twice, the shot pool)
    std::vector<modlines::Entry> in;
    for (auto& m : mods) in.push_back({m.guest, m.pe, m.lib, m.slot, m.shot});
    std::vector<modlines::Entry> kept = modlines::resolve(in, [](const char* s) { logf("%s", s); });
    std::vector<Module> left;
    for (auto& e : kept) left.push_back(Module{e.guest, e.pe, e.lib, e.slot, e.shot});
    mods.swap(left);
  }
  g_runtime_match = runtime_seen && runtime_ok;
  if (!runtime_seen || !runtime_ok) {
    logf("modules: %zu listed, none added (the list must name this rexruntime build)", mods.size());
    return;
  }
  g_modules = mods;
  for (auto& m : mods) g_mod_modules = g_mod_modules || m.guest.compare(0, 10, "dll/enemy/") != 0;
}

// ---------------------------------------------------------------------------------------------------- fast play
// Play (tools/play_chapter.py) can ask the proxy to get the game to the main menu fast: no logos, and Start pressed on
// the title for the player. Armed only when Play launches the game: the environment variable HOD_FASTPLAY holds a
// nonce that hodmods\fastplay.json also holds (the file is renamed fastplay.used once the nonce matched, so it
// serves one start, and only the start it was made for).
// Guest functions are redirected through the runtime's FunctionDispatcher (both SDKs: SetFunction writes the host map
// and the guest table), before any guest thread runs. Facts: docs/research/FAST_PLAY.md.
using PPCFunc = void (*)(void* ctx, uint8_t* base);
using GetFn = PPCFunc (*)(void* disp, uint32_t addr);
using SetFn = bool (*)(void* disp, uint32_t addr, PPCFunc fn);
static HMODULE g_runtime;
static bool g_fast;
static void* g_disp;
static GetFn g_get;
static PPCFunc o_seq_child, o_title_update;
static int g_title_calls;
static bool g_title_done;

// PPCContext starts r3, r0, r1, r2, r4 ... r31 (8 bytes each) in both SDKs
static uint64_t& reg(void* ctx, int n) {
  int i = n == 3 ? 0 : n == 0 ? 1 : n == 1 ? 2 : n == 2 ? 3 : n;
  return ((uint64_t*)ctx)[i];
}
static uint32_t ld32(uint8_t* base, uint32_t a) { return _byteswap_ulong(*(uint32_t*)(base + a)); }
static void st32(uint8_t* base, uint32_t a, uint32_t v) { *(uint32_t*)(base + a) = _byteswap_ulong(v); }

constexpr uint32_t kSeqEnter = 0x8247F370, kSeqChild = 0x8247F3D8, kTitleUpdate = 0x824802F8;
constexpr uint32_t kInput = 0x8291DA20, kBoxes = 0x8291D8EC;

// H0, the boot sequencer's enter: instead of making the logo scene, go on as if the logos had finished (-1)
static void h_seq_enter(void* ctx, uint8_t* base) {
  logf("fastplay: logos skipped");
  reg(ctx, 4) = 0xFFFFFFFFFFFFFFFFull;
  o_seq_child(ctx, base);
}

// H1, the title's update: while it waits for Start (state 2) and no message box is open, Start is pressed on port 0
// for this one call (OR'd into the frame's pressed mask, put back afterwards)
static void h_title_update(void* ctx, uint8_t* base) {
  uint32_t self = (uint32_t)reg(ctx, 3);
  uint32_t state = ld32(base, self + 72);
  uint32_t im = ld32(base, kInput), boxes = ld32(base, kBoxes);
  bool box = boxes && (int32_t)ld32(base, boxes + 40) == -2;
  bool press = !g_title_done && state == 2 && im && !box && g_title_calls < 1800;
  uint32_t mask_at = 0, old = 0;
  if (press) {
    uint32_t c = ld32(base, im + 736);
    if (c < 8) {
      uint32_t bind = ld32(base, im + 16 + 180 * c + 4 * 5);   // (logical button 5: Start)
      mask_at = im + 752 + 144 * c;
      old = ld32(base, mask_at);
      st32(base, mask_at, old | bind);
    }
  }
  if (!g_title_done) g_title_calls++;
  o_title_update(ctx, base);
  if (mask_at) st32(base, mask_at, old);
  if (!g_title_done && state == 2 && ld32(base, self + 72) != 2) {
    g_title_done = true;
    logf("fastplay: Start pressed on the title (after %d updates)", g_title_calls);
  } else if (!g_title_done && g_title_calls >= 1800) {
    g_title_done = true;
    logf("fastplay: the title did not take Start: left to the player");
  }
}

// Step 2, the menus (FAST_PLAY.md section 7): Play writes the lobby (stage, difficulty, character) from outside, then
// hodmods\fastplay.menu; the main menu page (type 39, vtable 0x821E9168 +12) then gets A on its default row, Single
// Player. On the Single Player page (type 40, vtable 0x821E914C +12; its data at page +156, cursor u32 at data +80)
// Play writes the lobby again, then hodmods\fastplay.start; the cursor goes to Start the Game (row 4) and A is
// pressed. A is OR'd into the active user's pressed mask (*(*0x8291D964), binding at +4*(22+13), as sub_82445228
// reads it) for that one handler call. Each step presses at most 3 times, 60 handler calls apart; no box open.
constexpr uint32_t kMainPage = 0x8243DB80, kSpPage = 0x8243CCF8, kUser = 0x8291D964, kStageEnter = 0x82479490;
static PPCFunc o_main_page, o_sp_page, o_stage_enter;
static bool g_menus_done;   // (the stage started once: no menu step presses again in this game session)
struct MenuStep {
  const wchar_t* file;   // the signal Play writes
  bool seen = false;     // the file was there
  int calls = 0, presses = 0, wait = 0;
};
static MenuStep g_menu{L"hodmods\\fastplay.menu"}, g_start{L"hodmods\\fastplay.start"};

static bool signal_there(const MenuStep& s) {
  return GetFileAttributesW((std::wstring(g_dir) + s.file).c_str()) != INVALID_FILE_ATTRIBUTES;
}

// A step presses only while Play's signal file is there (Play removes it once the next screen shows, or when it
// takes over with keys), at most 3 times, and never after the stage started.
static bool menu_step_due(MenuStep& s, uint8_t* base) {
  if (g_menus_done || s.presses >= 3) return false;
  if (!s.seen) {
    if (s.calls++ % 15) return false;   // (the file is looked for every 15 calls)
    s.seen = signal_there(s);
    if (!s.seen) return false;
    s.wait = 10;   // (a few frames after the signal: the page is settled)
  }
  if (s.wait > 0) { s.wait--; return false; }
  if (!signal_there(s)) {   // (Play saw the next screen, or took over: this step is over)
    s.presses = 3;
    return false;
  }
  uint32_t boxes = ld32(base, kBoxes);
  if (boxes && (int32_t)ld32(base, boxes + 40) == -2) return false;
  s.wait = 60;
  s.presses++;
  return true;
}

static void base_clones_sync(void* ctx, uint8_t* base);
static void cs_stage_enter(uint8_t* base);   // (the engine kind collision_shapes: this stage's code table)
static void room_values_reset(uint8_t* base, const char* when);   // (boss copies' room words back to stock: RoomScope)
static void ds_stage(uint8_t* base);   // (recoloured DLC variants' sprite names: baseclones.txt's dlcopd lines again)
#if defined(HOD_FEATURE_HUB) && defined(HOD_FEATURE_BEHAVIOUR)
namespace roster {
static void stage_enter(void* ctx, uint8_t* base);   // (roster.h: the room's holders come in before the stage loads)
}
#endif

// H5, the stage task's enter: the menus are done for this game session; the base-game clones' class names are added
// (always installed, also without fast play: the fast-play part is gated by g_fast as before)
static void h_stage_enter(void* ctx, uint8_t* base) {
  if (g_fast && !g_menus_done) logf("fastplay: the stage started: menu steps off");
  g_menus_done = true;
  room_values_reset(base, "stage start");
#if defined(HOD_FEATURE_HUB) && defined(HOD_FEATURE_BEHAVIOUR)
  roster::stage_enter(ctx, base);   // (online: a swap the room made, before the stage loads its modules and files)
#endif
  cs_stage_enter(base);   // (before the game's enter: the stage loads in the task's next updates)
  ds_stage(base);
  base_clones_sync(ctx, base);
  o_stage_enter(ctx, base);
#ifdef HOD_FEATURE_BEHAVIOUR
  bh::ev_stage_start();   // (after the game's enter: the stage loads in the task's next updates)
#endif
}

// The stage task's leave (stage vtable 0x821E9E34, FAST_PLAY.md: leave sub_82479568): always hooked, for the boss
// copies' room words (put back at each stage end); the behaviour engine's stage end when behaviour mods loaded
constexpr uint32_t kStageLeave = 0x82479568;
static PPCFunc o_stage_leave;
static void h_stage_leave(void* ctx, uint8_t* base) {
  room_values_reset(base, "stage end");
#ifdef HOD_FEATURE_BEHAVIOUR
  bh::ev_stage_end();   // (before the game's leave: the stage's objects are still there)
#endif
  o_stage_leave(ctx, base);
}
#ifdef HOD_FEATURE_BEHAVIOUR
// The behaviour engine's first game events (behaviour/bh_events.h), hooked only when behaviour mods loaded: the
// stage task's leave (above) and update (FAST_PLAY.md: update sub_82479620).
// The player update sub_8244FFF8 is the hub's implied feature "behaviour" (features.h): a dispatcher hook there
// never ran in the game (its callers reach it directly).
constexpr uint32_t kStageUpdate = 0x82479620;
static PPCFunc o_stage_update;
static void h_stage_update(void* ctx, uint8_t* base) {
  static volatile LONG s_first = 0;
  if (!InterlockedExchange(&s_first, 1)) logf("behaviour: first stage task update (thread %lu)", GetCurrentThreadId());
  bh::ev_frame_mark();
  o_stage_update(ctx, base);
}
#endif

static void call_with_a(PPCFunc f, void* ctx, uint8_t* base) {
  uint32_t p = ld32(base, kUser), mask_at = 0, old = 0;
  if (p) {
    uint32_t bind = ld32(base, p + 4 * (22 + 13));   // (logical button 13: A)
    mask_at = p;
    old = ld32(base, mask_at);
    st32(base, mask_at, old | bind);
  }
  f(ctx, base);
  if (mask_at) st32(base, mask_at, old);
}

static void h_main_page(void* ctx, uint8_t* base) {
  if (g_fast && menu_step_due(g_menu, base)) {
    logf("fastplay: A on the main menu (Single Player), press %d", g_menu.presses);
    call_with_a(o_main_page, ctx, base);
    return;
  }
  o_main_page(ctx, base);
}

static int64_t g_sp_cursor = -1;   // the Single Player cursor before the step moved it (-1: not moved)

static void h_sp_page(void* ctx, uint8_t* base) {
  if (g_menu.seen) g_menu.presses = 3;   // (the Single Player page is up after Play's signal: that step is over)
  uint32_t data = ld32(base, (uint32_t)reg(ctx, 3) + 156);
  if (data && g_sp_cursor >= 0 && !g_menus_done && !signal_there(g_start)) {
    // (the step ended without a stage: Play takes over with keys and follows the cursor from where the page had it)
    st32(base, data + 80, (uint32_t)g_sp_cursor);
    logf("fastplay: the step ended without a stage: the cursor back on row %d", (int)g_sp_cursor);
    g_sp_cursor = -1;
  }
  if (g_fast && data && menu_step_due(g_start, base)) {
    if (g_sp_cursor < 0) g_sp_cursor = ld32(base, data + 80);
    st32(base, data + 80, 4);   // (the cursor on Start the Game)
    logf("fastplay: Start the Game on the Single Player page, press %d", g_start.presses);
    call_with_a(o_sp_page, ctx, base);
    return;
  }
  o_sp_page(ctx, base);
}

static bool readable(const void* p, size_t n) {
  MEMORY_BASIC_INFORMATION mbi;
  if (!p || !VirtualQuery(p, &mbi, sizeof mbi) || mbi.State != MEM_COMMIT) return false;
  if (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) return false;
  return (const BYTE*)p + n <= (const BYTE*)mbi.BaseAddress + mbi.RegionSize;
}

// ---------------------------------------------------------------------------------------------------- base clones
// Custom enemies made from base-game (exe) enemies, data only (docs/research/ENEMY_DLLS.md section 7). The game finds
// a placed enemy's class by the FNV-1 hash of its name in the exe's class map, std::map<u32 hash, u32 factory> at
// manager +0x20 (head +0x24, size +0x28; node: +0 left, +4 parent, +8 right, +0xC key, +0x10 value, +0x15 isnil),
// filled once at boot with the 56 classes of the table at 0x821DDC40. The record (stats, drops, bestiary, kill count)
// is found by the placed name as for DLC-based custom enemies. So at each stage start (H5, before the stage loads)
// this adds "hash(<class>.<pp><k>) -> the class's own factory" for every installed record of that shape, with the
// game's own insert sub_82378958 (it allocates and rebalances; an existing key is kept). Nothing else is hooked: the
// enemy runs and draws exactly as its base (no AI or look of its own, by the user's choice).
// Before acting, live memory must match the exe this was read from (map size, the class table, the base's factory
// in the live map, two vtable slots per class); on any mismatch it logs and does nothing.
struct BaseClass {
  const char* name;
  uint32_t factory, vtable, think, vt8;   // (think = vtable +112, vt8 = vtable +8: read only, as a version check)
};
static const BaseClass kBaseClasses[] = {   // the bases the tools offer (hodlib/customenemies.py BASE_GAME)
    {"evil", 0x822DCE98, 0x821E3408, 0x822DD1A0, 0x82347750},
    {"majo", 0x822E7DA0, 0x821E38A0, 0x822E7FD0, 0x82347750},
    {"fu_sg", 0x822E2498, 0x821E35A8, 0x822E2838, 0x82347750},
    {"spec00", 0x822E6188, 0x821E37B0, 0x822E6720, 0x822E61D8},
    {"disk00", 0x822DAB78, 0x821E3338, 0x822DAE38, 0x82347750},
    {"snip0", 0x822E3CD8, 0x821E36F0, 0x822E3FB8, 0x822E3D28},
    {"fm68", 0x822DF310, 0x821E34F8, 0x822DF750, 0x822DF360},
    {"ya_skl", 0x8236CD68, 0x821E54F8, 0x8236D278, 0x8236CDB8},
    {"zombi", 0x8236E708, 0x821E55F0, 0x8236E9E0, 0x8236E758},
    {"axe_am", 0x822F2820, 0x821E3B00, 0x822F32D8, 0x822E3D28},
    {"halfh", 0x82323670, 0x821E42E8, 0x82323778, 0x823236C0},
    {"nirus", 0x8233E130, 0x821E4A08, 0x8233E558, 0x8233E180},
    {"sf_bor", 0x82352698, 0x821E4F28, 0x82352AE8, 0x82347750},
    {"minoHD", 0x82336E78, 0x821E4800, 0x82337A00, 0x82336F00},
    {"matan0", 0x8232E730, 0x821E45C8, 0x8232ED70, 0x8232E780},
    {"succ", 0x823559B0, 0x821E5090, 0x82356AE0, 0x82355A00},
    {"grasha", 0x82320448, 0x821E4238, 0x82320D70, 0x82320498},
    {"sf_une", 0x82354A40, 0x821E4FE0, 0x82354E58, 0x82354B00},
    {"imp", 0x8232A068, 0x821E4500, 0x8232B1C0, 0x8232A0B8},
    {"pros", 0x82342E08, 0x821E4BE0, 0x82343830, 0x82342E78},
    {"maze", 0x82331300, 0x821E4698, 0x82332338, 0x823313E0},
    {"cyupa", 0x822FD410, 0x821E3CA8, 0x822FE178, 0x822FD460},
    {"sakyu", 0x823476A0, 0x821E4CF0, 0x82348210, 0x82347750},
    {"YA_SK7", 0x822EA428, 0x821E3998, 0x822EA9C0, 0x822EA478},
    {"ent", 0x8230A690, 0x821E3ED8, 0x8230AA28, 0x8230A6E0},
    {"final", 0x8230E6E0, 0x821E3FB0, 0x8230EE50, 0x8230E730},
    {"dula00", 0x82301470, 0x821E3DC0, 0x823023F8, 0x823014C0},
    {"syoku", 0x8235A028, 0x821E5158, 0x8235AB50, 0x8235A078},
    {"frank", 0x82314D60, 0x821E40A8, 0x82316600, 0x82314EC0},
    {"frdm", 0x8231C198, 0x821E4188, 0x8231CCE0, 0x8231C1E8},
    {"thdm", 0x8235ED38, 0x821E5238, 0x8235F9F0, 0x8235ED88},
    {"sedm", 0x8234D340, 0x821E4E30, 0x8234E1B0, 0x8234D390},
    {"boosk", 0x822F7070, 0x821E3BD0, 0x822F7968, 0x822F70C0},
    {"oferia", 0x823402A8, 0x821E4AE0, 0x82340EC8, 0x823402F8},
    {"wdrag", 0x82368228, 0x821E5418, 0x82368B60, 0x82368428},
    {"amala", 0x822ED1F8, 0x821E3A48, 0x822EE1F8, 0x822ED248},
    {"armc02", 0x822C7F90, 0x821E2D68, 0x822C85C0, 0x82240B88},
    {"eye", 0x822CBEB8, 0x821E2F20, 0x822CC4A8, 0x822CBF08},
    {"fu_he", 0x822CF958, 0x821E2FF8, 0x822CFF10, 0x822CF9A8},
    {"harpy", 0x822D2AF0, 0x821E30E0, 0x822D3590, 0x82347750},
    {"buer", 0x822C9678, 0x821E2E70, 0x822C9C58, 0x822C96C8},
    {"troop", 0x82363FE0, 0x821E5368, 0x823643D8, 0x82364030},
    {"mimi00", 0x823358C0, 0x821E4748, 0x82335AB0, 0x82347750},
    // the base-game bosses (hodlib/customenemies.BASE_GAME_BOSSES): data only, with their boss settings ("poke" lines)
    {"fafni", 0x8228ECD8, 0x821E2658, 0x8228FE90, 0x8228ED28},
    {"puppet", 0x822ACCC0, 0x821E29E0, 0x822ADEE8, 0x822ACD10},
    {"last", 0x8229DD60, 0x821E2748, 0x8229F598, 0x8229DF28},
    {"brau", 0x82268C30, 0x821E1F38, 0x8226A990, 0x82268C80},
    {"death", 0x822BA248, 0x821E2C68, 0x822BA9A0, 0x822BA298},
    // Astarte (its record is DLC package 1's, the tools copy it; its art is the base game's) and Dracula's controller
    // (x1dr00: invisible, its first update vt+8 builds the three forms; think vt+112 is a stub many classes share)
    {"asyu", 0x8225FAB0, 0x821E1CD8, 0x82260CC8, 0x8225FD98},
    {"x1dr00", 0x8225D2B0, 0x821E1AE8, 0x825F4170, 0x8225D300},
};
constexpr int kNumBase = sizeof kBaseClasses / sizeof kBaseClasses[0];
constexpr uint32_t kMgrGlobal = 0x8291D8F4, kClassTable = 0x821DDC40, kMapInsert = 0x82378958;
constexpr uint32_t kClassCount = 56, kFirstDlcIndex = 56;
// PPCContext (both SDKs, no REX_CONFIG_*_AS_LOCAL in either exe): r3 r0 r1 r2 r4..r31 (0x000-0x0FF), lr 0x100,
// ctr 0x108, xer 0x110, reserved 0x118, msr 0x120, cr0-cr7 0x124, fpscr 0x144, vscr_sat 0x148, last indirect target
// 0x14C, f0-f31 0x150-0x24F, then the vector registers. A guest call from a hook saves all of 0x000-0x24F and puts it
// back afterwards: every integer, link, count, condition, float register and flag the callee may change (the vector
// registers it does not use; the caller treats the volatile ones as clobbered across H5 anyway).
constexpr size_t kCtxSaved = 0x250;
static PPCFunc g_insert;           // sub_82378958, resolved before any guest thread runs
static bool g_bc_off;              // a check failed: nothing more this game session
static bool g_bc_ready;            // the global checks passed (first H5)
static uint32_t g_bc_added;        // entries this proxy added (the map's size must be 56 + this)
static int8_t g_bc_class_ok[kNumBase];   // 0 unchecked, 1 matches, -1 mismatch (logged once)
struct BcLogged { std::string name; int what; };
static std::vector<BcLogged> g_bc_logged;   // (each name's outcome is logged once, again only when it changes)

static bool readable(const void* p, size_t n);

// guest memory the host may read: committed, inside one region (never an access the host would fault on)
static bool gok(uint8_t* base, uint32_t a, uint32_t n, uint32_t align = 4) {
  if (!a || (a & (align - 1)) || uint64_t(a) + n > 0x100000000ull) return false;
  return readable(base + a, n);
}

static uint32_t fnv1(const char* s) {   // the game's name hash (sub_825BFF28)
  uint32_t h = 0x811C9DC5u;
  for (; *s; s++) h = (h * 0x01000193u) ^ (uint8_t)*s;
  return h;
}

// lower_bound of `h` in the tree whose head is `head`: the node holding key h, 0 when there is none, -1 when the tree
// does not look like one (a pointer the host can't read, too deep)
static int64_t tree_find(uint8_t* base, uint32_t head, uint32_t h) {
  if (!gok(base, head, 0x18) || !base[head + 0x15]) return -1;
  uint32_t best = head, node = ld32(base, head + 4);
  for (int depth = 0;; depth++) {
    if (depth > 64 || !gok(base, node, 0x18)) return -1;
    if (base[node + 0x15]) break;
    if (ld32(base, node + 0xC) < h) {
      node = ld32(base, node + 8);
    } else {
      best = node;
      node = ld32(base, node + 0);
    }
  }
  return best != head && ld32(base, best + 0xC) == h ? int64_t(best) : 0;
}

// one call of the game's insert, sub_82378958(r3 = out {iterator, inserted}, r4 = map object, r5 = &{key, value}),
// on a frame of our own below the caller's (H5 runs at the stage enter's entry: nothing below r1 is in use)
static bool guest_insert(void* ctx, uint8_t* base, uint32_t map, uint32_t key, uint32_t value, bool* inserted) {
  uint32_t sp0 = (uint32_t)reg(ctx, 1);
  uint32_t sp = (sp0 - 0x200) & ~15u;
  // (our frame and room for the callee's: it saves registers just below sp and makes frames of its own below that)
  if (sp0 < 0x3000 || !gok(base, sp - 0x2000, 0x2000 + 0x200, 16)) return false;
  uint8_t save[kCtxSaved];
  memcpy(save, ctx, kCtxSaved);
  st32(base, sp, sp0);              // back chain
  st32(base, sp + 0x100, key);      // the pair (far above the callee's linkage and parameter area)
  st32(base, sp + 0x104, value);
  st32(base, sp + 0x110, 0);        // out: iterator, inserted
  st32(base, sp + 0x114, 0);
  reg(ctx, 1) = sp;
  reg(ctx, 3) = sp + 0x110;
  reg(ctx, 4) = map;
  reg(ctx, 5) = sp + 0x100;
  g_insert(ctx, base);
  *inserted = base[sp + 0x114] != 0;
  uint8_t fpcache[4];               // (the cached FP control word follows the host's real FP mode: kept as the call left
  memcpy(fpcache, (uint8_t*)ctx + 0x144, 4);   //  it, as hodai_engine.cpp does)
  memcpy(ctx, save, kCtxSaved);     // (r1, the argument registers for the stage enter, lr, ctr, cr, ...: as before)
  memcpy((uint8_t*)ctx + 0x144, fpcache, 4);
  return true;
}

// (under g_log_lock as a whole, as logf: its line and its record of what was logged, one thread at a time)
static void bc_log(const char* key, int what, const char* fmt, ...) {
  AcquireSRWLockExclusive(&g_log_lock);
  bool seen = false, same = false;
  for (auto& l : g_bc_logged) {
    if (l.name == key) {
      seen = true;
      same = l.what == what;
      l.what = what;
      break;
    }
  }
  if (!seen && g_bc_logged.size() < 4096) g_bc_logged.push_back({key, what});
  if (!same && g_log) {
    va_list a;
    va_start(a, fmt);
    vfprintf(g_log, fmt, a);
    va_end(a);
    fputc('\n', g_log);
    fflush(g_log);
  }
  ReleaseSRWLockExclusive(&g_log_lock);
}

static void bc_off(const char* why) {
  g_bc_off = true;
  logf("baseclones: off (%s): enemies made from base-game enemies will not appear", why);
}

// the class `c`: its static table entry, live map entry and vtable slots match what the tools were made for
static bool class_ok(uint8_t* base, int c, uint32_t head) {
  if (g_bc_class_ok[c]) return g_bc_class_ok[c] > 0;
  const BaseClass& k = kBaseClasses[c];
  const char* why = nullptr;
  bool in_table = false;
  for (uint32_t i = 0; i < kClassCount && !in_table; i++) {
    uint32_t e = kClassTable + 8 * i, np = ld32(base, e);
    if (!gok(base, np, 16, 1)) continue;
    char nm[16];
    memcpy(nm, base + np, 15);
    nm[15] = 0;
    if (!strcmp(nm, k.name)) {
      in_table = true;
      if (ld32(base, e + 4) != k.factory) why = "its factory in the class table differs";
    }
  }
  if (!in_table && !why) why = "it is not in the class table";
  int64_t node = why ? 0 : tree_find(base, head, fnv1(k.name));
  if (!why && node <= 0) why = "it is not in the live class map";
  if (!why && ld32(base, (uint32_t)node + 0x10) != k.factory) why = "its factory in the live class map differs";
  if (!why && !gok(base, k.vtable, 0x74)) why = "its vtable can't be read";
  if (!why && (ld32(base, k.vtable + 112) != k.think || ld32(base, k.vtable + 8) != k.vt8)) why = "its vtable differs";
  g_bc_class_ok[c] = why ? -1 : 1;
  if (why) logf("baseclones: class %s left alone: %s (another exe version?)", k.name, why);
  return !why;
}

// ---------------------------------------------------------------------------------------------------- bcx
// Base clones with an AI or sprites of their own (docs/research/ENEMY_DLLS.md section 7.5). For such a clone the class
// map entry is our factory (one per class, a host function given a guest address by the runtime's
// FunctionDispatcher::AllocateThunk at boot): it calls the class's own factory, then points the new object's vtable
// (obj+0) at a copy of the class's vtable, made at the first stage start from the live one in guest memory (read only),
// in which slot +8 (first update) and slot +112 (think) are ours; every other slot keeps the original's pointer. Our
// think runs the AI (hodai_exe.h) beside the class's own think (mode 1) or instead of it (mode 2, the classes of
// kReplace only); our first update loads the clone's own sprite folder from its package (the "empty name" technique:
// the class's own loader is told there is no name, after we made the sprite with our path, so its extra parts load
// from our path too). Objects of the original class keep the original vtable; nothing original is written or hooked.
// The AI's services on the clone object (all read-only exe calls on borrowed frames, or writes to the clone object):
// the collision probes 0x8225B080 / 0x8225B0C8 / 0x8225B150 and the cell type query sub_823C31D8 (the wall loop's
// slope rules) for wall_ahead, ledge_ahead and patrol turns (the floor query sub_823C2D80 itself for a clone that falls
// through platforms, +300); the DLC shot path for shoot (bcx_shoot); the class's own SetAnimation and the airborne
// query sub_82240348; the drawn flip of the clone's own sprites when its AI turns it (the store of sub_8225C258,
// vt+0x70, on its sprite objects only); each checked at the first stage against the code the tools know (a mismatch
// turns only that service off).
// What each clone has comes from hodmods\baseclones.txt (written by the tools: hodlib/enemyproxy.py), read again at
// each stage start and checked line by line (untrusted: a bad line is refused and logged, never run):
//   engine <n>                                         (hodai_exe.h kEngine: another number refuses the whole file)
//   clone <name> <mode 0|1|2> <sprites 0|1> <hex of the HAI1 program, or ->
//   gravity <name> <k>                                 (after its clone line: its own gravity, 0.25..3; bcx_read_gravity;
//                                                       a clone line with nothing else of its own is kept for it)
//   opd <name> <file>                                  (after its clone line: its main sprite file under its own name,
//                                                       so it never shares the stock enemy's sprite set; bcx_read_opd)
//   dlcopd <name> <folder> <stock .opd> <own .opd>    (not a base clone: a recoloured DLC variant's main sprite file
//                                                       under its own name; ds_read, dlcspr.h)
// Any check failing at boot or at the first stage (no AllocateThunk, a thunk refused, the heap block, a class's
// vtable) leaves the clones data only, as before this existed.
// A class's vtable: the base class's 44 slots, then any virtuals of the class's own (called by its own code through
// obj+0). The copy takes the run of words from the vtable that are exe code addresses, at least the base's 44, at most
// kVtMax: that covers every real slot. Where the run is long (halfh, grasha, frdm, ... run to a few hundred words),
// that is not hundreds of own virtuals: other vtables sit right behind this one in .rdata with no non-code word
// between them, so the run goes on through them. That over-copy is harmless: those words are never called through the
// copy (an object of this class only reaches its own slots).
// ---- the host interface of bcxclasses.h and bcx.h (bcx.h's head)
static const char* bcx_base_name(int c) { return kBaseClasses[c].name; }
static uint32_t bcx_base_vtable(int c) { return kBaseClasses[c].vtable; }
static PPCFunc bcx_host_fn(uint32_t addr) { return g_get ? g_get(g_disp, addr) : nullptr; }
static const wchar_t* bcx_host_dir() { return g_dir; }
static int bcx_host_class_of(uint8_t* base, uint32_t obj);   // (below: by our copied vtable)
#include "bcxclasses.h"
#include "bcx.h"
// Dracula's controller (x1dr00): the spawn 0x8224C478 gives the placed "x1dr00" a block of three net ids by its name
// (0x8224C6D0..C6EC, 0x8224C810..C830: +0xF3A4 = the manager's counter +0x288, counter += 3; its first update hands
// +0xF3A4, +1, +2 to DRA3, x1dr01 and the fighter as their +0x228). A copy's name is not "x1dr00", so the spawn gives it
// one id at +0x228 and leaves +0xF3A4 at its constructor's 0: the three forms would get ids 0, 1 and 2 (0 is "none",
// 1 and 2 belong to other enemies), which breaks them online. bcx_factory gives a copy its block (the same writes, before
// the spawn's own: then the spawn gives the controller the next id), only on the spawn's call (its return address)
constexpr uint32_t kDraNetIds = 0xF3A4, kMgrNetCounter = 0x288, kSpawnFactoryRet = 0x8224C6AC;

// ---- Recoloured DLC variants' own sprite names (dlcspr.h, B-em-dlc-variant-colours): "dlcopd" lines of
// hodmods\baseclones.txt (after its engine line), read at boot and again at each stage enter (only when the file
// changed). Hooked only when the file has such lines at start: the stand-in's first update and the sprite load, both
// reached through vtables (dispatcher hooks), both passing straight through for anything else.
constexpr uint32_t kDsFirst = 0x822510C8, kDsLoad = 0x8225BF80, kDsStandinVt = 0x821E1960;
static PPCFunc o_ds_first, o_ds_load;
static SRWLOCK g_ds_lk = SRWLOCK_INIT;   // (g_ds and g_ds_sig: read at a stage enter, looked up at first updates)
static std::vector<dlcspr::Entry> g_ds;
static uint64_t g_ds_sig;
static bool g_ds_read_once;
// the stand-in whose first update runs now (one game thread; no thread_local in the proxy: the thread's id instead)
static volatile DWORD g_ds_thread;
static bool g_ds_cur;                   // (g_ds_hit holds its entry; false: an unlisted one, nothing is rewritten)
static dlcspr::Entry g_ds_hit;          // (copied out of g_ds; each hook call keeps the one before on its stack)
static volatile LONG g_ds_logged;
static volatile bool g_ds_off, g_ds_checked;   // (the code check at the first stage: failed -> both hooks pass through)

static void ds_read() {
  std::wstring path = std::wstring(g_dir) + L"hodmods\\baseclones.txt";
  FILE* f = _wfopen(path.c_str(), L"rb");
  std::string data;
  if (f) {
    char buf[4096];
    size_t n;
    while ((n = fread(buf, 1, sizeof buf, f)) > 0 && data.size() < (8u << 20)) data.append(buf, n);
    fclose(f);
  }
  uint64_t sig = 1469598103934665603ull;
  for (unsigned char ch : data) sig = (sig ^ ch) * 1099511628211ull;
  sig ^= f ? 1 : 0;
  if (g_ds_read_once && sig == g_ds_sig) return;
  std::vector<dlcspr::Entry> got;
  bool engine_ok = false;
  size_t pos = 0;
  int lineno = 0;
  while (f && pos < data.size() && data.size() < (8u << 20)) {
    size_t e = data.find('\n', pos);
    if (e == std::string::npos) e = data.size();
    std::string line = data.substr(pos, e - pos);
    pos = e + 1;
    lineno++;
    while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
    if (!line.compare(0, 7, "engine ")) engine_ok = line == "engine " + std::to_string(hodexe::kEngine);
    if (line.compare(0, 7, "dlcopd ")) continue;
    dlcspr::Entry en;
    const char* why = !engine_ok ? "no matching engine line before it"
                      : (int)got.size() >= dlcspr::kMax ? "too many dlcopd lines"
                                                        : dlcspr::parse(line.c_str(), en);
    if (why) {
      logf("dlc sprites: line %d refused: %s", lineno, why);
      continue;
    }
    got.push_back(en);
  }
  AcquireSRWLockExclusive(&g_ds_lk);
  g_ds.swap(got);
  g_ds_sig = sig;
  g_ds_read_once = true;
  size_t n = g_ds.size();
  ReleaseSRWLockExclusive(&g_ds_lk);
  logf("dlc sprites: %zu recoloured DLC variant%s with sprite names of their own", n, n == 1 ? "" : "s");
}

// the stand-in's first update (r3 the stand-in): the sprite loads it makes are this variant's while it runs
static void h_ds_first(void* ctx, uint8_t* base) {
  uint32_t o = (uint32_t)reg(ctx, 3);
  dlcspr::Entry hit;
  bool found = false;
  if (gok(base, o, 0xC4) && ld32(base, o) == kDsStandinVt) {
    uint32_t rec = ld32(base, o + 0xC0);
    if (gok(base, rec, 0x60)) {
      char name[17] = {};
      memcpy(name, base + rec + 0x50, 16);
      AcquireSRWLockShared(&g_ds_lk);
      for (const dlcspr::Entry& en : g_ds)
        if (!strcmp(en.name, name)) {
          hit = en;
          found = true;
          break;
        }
      ReleaseSRWLockShared(&g_ds_lk);
    }
  }
  const DWORD me = GetCurrentThreadId();
  if ((!found || g_ds_off) && g_ds_thread != me) return o_ds_first(ctx, base);   // (the common case: nothing to set or put back)
  // (a first update nested in another on this thread: its own state, the outer one's back after it)
  const DWORD prev_thread = g_ds_thread;
  const bool prev = g_ds_thread == me && g_ds_cur;
  const dlcspr::Entry prev_hit = g_ds_hit;
  found = found && !g_ds_off;
  if (found) g_ds_hit = hit;
  g_ds_cur = found;
  g_ds_thread = me;
  o_ds_first(ctx, base);
  g_ds_hit = prev_hit;
  g_ds_cur = prev;
  g_ds_thread = prev_thread;
}

// the sprite load (r3 the sprite, r4 its path): a listed variant's main .opd by its own name (the same length, in place)
static void h_ds_load(void* ctx, uint8_t* base) {
  if (g_ds_thread == GetCurrentThreadId() && g_ds_cur) {
    const dlcspr::Entry& en = g_ds_hit;
    uint32_t p = (uint32_t)reg(ctx, 4);
    char s[0x100] = {};
    size_t n = 0;
    bool ended = false;   // (the terminator read: a string stopped at an unreadable byte is left alone)
    while (n < sizeof s && gok(base, p + (uint32_t)n, 1, 1)) {
      if ((s[n] = (char)base[p + n]) == 0) {
        ended = true;
        break;
      }
      n++;
    }
    if (ended && n && dlcspr::rewrite(s, n, en)) {
      memcpy(base + p, s, n);   // (the caller's own string: freed after the load copied it, sub_823D2280)
      if (InterlockedIncrement(&g_ds_logged) <= 16) logf("dlc sprites: %s draws from %s", en.name, s);
    }
  }
  o_ds_load(ctx, base);
}

// at boot (install_hooks): the hooks, only when the file lists recoloured DLC variants now
static void ds_boot(SetFn set) {
  ds_read();
  if (g_ds.empty()) return;
  o_ds_first = g_get(g_disp, kDsFirst);
  o_ds_load = g_get(g_disp, kDsLoad);
  if (!o_ds_first || !o_ds_load) {
    logf("dlc sprites: the stand-in's first update or the sprite load is not a function here: off (recoloured DLC "
         "variants draw from the stock-named files)");
    o_ds_first = o_ds_load = nullptr;
    return;
  }
  bool a = set(g_disp, kDsLoad, &h_ds_load), b = a && set(g_disp, kDsFirst, &h_ds_first);
  logf("dlc sprites: hooks %s", a && b ? "in place" : "NOT all in place: off");
}
// each stage enter (H5): the file again when the hooks are in; at the first, the code they rest on: the stand-in's
// vtable slot +8 is the first update, the sprite's vt+0x34 the load, and both functions begin as traced (their
// prologue words, the bl to the register save skipped)
static void ds_stage(uint8_t* base) {
  if (!o_ds_first) return;
  if (!g_ds_checked) {
    g_ds_checked = true;
    static const uint32_t kFirstHead[] = {0x7D8802A6, 0, 0xDBC1FF88, 0xDBE1FF90, 0x9421FE00, 0x3FE30001};
    static const uint32_t kLoadHead[] = {0x7D8802A6, 0, 0x9421FF80, 0x3D60828F, 0x7C9E2378, 0x396B5778};
    bool ok = gok(base, kDsStandinVt + 8, 4) && ld32(base, kDsStandinVt + 8) == kDsFirst &&
              gok(base, kSpriteVtable + 0x34, 4) && ld32(base, kSpriteVtable + 0x34) == kDsLoad &&
              gok(base, kDsFirst, 24) && gok(base, kDsLoad, 24);
    for (int i = 0; ok && i < 6; i++)
      ok = (!kFirstHead[i] || ld32(base, kDsFirst + 4 * i) == kFirstHead[i]) &&
           (!kLoadHead[i] || ld32(base, kDsLoad + 4 * i) == kLoadHead[i]);
    if (!ok) {
      g_ds_off = true;
      logf("dlc sprites: the stand-in's first update or the sprite load is not the code the tools know: off "
           "(recoloured DLC variants draw from the stock-named files)");
    }
  }
  ds_read();
}

// bcx.h's host: the class of a live copy object, by its copied vtable (bcx_factory points obj+0 at g_bcx.copy[c])
static int bcx_host_class_of(uint8_t* base, uint32_t obj) {
  int c = -1;   // (its class, by its copied vtable: for the log only)
  uint32_t vt = ld32(base, obj);
  for (int i = 0; i < kNumBase && c < 0; i++)
    if (vt && vt == g_bcx.copy[i]) c = i;
  return c;
}

// ---- the three wrappers, one host function per class and role (the runtime caches thunks per function on Wrexxial:
// each thunk needs a function of its own)
static void bcx_factory(int c, void* ctx, uint8_t* base) {
  // its boss settings (bcx_read_poke): the record is not attached yet, but at the spawn's factory call (0x8224C6A0) r28
  // holds the placed name's FNV-1 hash, the class map's key (0x8224C61C..0x8224C690), kept across the call
  const uint32_t h = (uint32_t)reg(ctx, 28);
  int ci = -1;
  for (size_t i = 0; i < g_bcx.cfg.size() && ci < 0; i++)
    if (g_bcx.cfg[i].hash == h && g_bcx.cfg[i].cls == c && (g_bcx.cfg[i].boss >= 0 || g_bcx.cfg[i].fall_done)) ci = (int)i;
  // Dracula's net ids (kDraNetIds): only for a copy (a configured name, never "x1dr00" itself), on the spawn's call; the
  // return address and the manager the spawn passes in r29 are read before the call changes them
  const bool dra = !strcmp(kBaseClasses[c].name, "x1dr00");
  bool dra_copy = false;
  for (size_t i = 0; dra && i < g_bcx.cfg.size() && !dra_copy; i++) dra_copy = g_bcx.cfg[i].hash == h && g_bcx.cfg[i].cls == c;
  const uint32_t ret = (uint32_t)*(uint64_t*)((uint8_t*)ctx + 0x100), spawn_mgr = (uint32_t)reg(ctx, 29);
  g_bcx.o_factory[c](ctx, base);
  uint32_t obj = (uint32_t)reg(ctx, 3);
  if (obj && g_bcx.copy[c] && gok(base, obj, 4) && ld32(base, obj) == kBaseClasses[c].vtable) {
    g_bcx.enemies.erase(obj);   // (a new object: never the AI state of one that had this address before)
    st32(base, obj, g_bcx.copy[c]);
    if (dra_copy) {
      const uint32_t mgr = ld32(base, kMgrGlobal);
      if (ret == kSpawnFactoryRet && mgr && mgr == spawn_mgr && gok(base, mgr + kMgrNetCounter, 4) &&
          gok(base, obj + kDraNetIds, 4) && ld32(base, obj + kDraNetIds) == 0) {
        const uint32_t n = ld32(base, mgr + kMgrNetCounter);
        st32(base, obj + kDraNetIds, n);
        st32(base, mgr + kMgrNetCounter, n + 3);
        logf("bcx: x1dr00 copy object %08X: forms' net ids %u..%u", (unsigned)obj, (unsigned)n, (unsigned)n + 2);
      } else {
        logf("bcx: x1dr00 copy object %08X: not made by the spawn the tools know: its forms' net ids are left as they are", (unsigned)obj);
      }
    }
    if (ci >= 0) {   // (before the spawn reads +0xEC; fafni's +0xF3C1 after his constructor stored 0)
      const BcxCfg& cf = g_bcx.cfg[ci];
      if (cf.boss >= 0 && gok(base, obj + 0xEC, 1, 1)) base[obj + 0xEC] = (uint8_t)cf.boss;
      if (cf.fall_done && gok(base, obj + 0xF3C1, 1, 1)) base[obj + 0xF3C1] = 1;
      logf("bcx: %s object %08X: boss byte %u%s", cf.name, (unsigned)obj, (unsigned)base[obj + 0xEC],
           cf.fall_done ? (base[obj + 0xF3C1] ? ", fall done" : ", fall done NOT set") : "");
    }
    if (!g_bcx.logged_factory[c]) {
      g_bcx.logged_factory[c] = true;
      logf("bcx: %s object %08X made with the copied vtable %08X", kBaseClasses[c].name, (unsigned)obj, (unsigned)g_bcx.copy[c]);
    }
  }
}

// ---- Boss copies: their stock fight room's fixed x / y values made relative to the copy's own room
// (BOSS_STAGE_DEPENDENCIES.md §4, §6.1-6.2; T-proxy-gergoth-room-x, T-proxy-boss-room-consts)
// Gergoth, Menace, Brauner and Dracula's later forms compare positions with floats of their stock stage [code,
// 2026-12-06]: Gergoth's attack axis 3280/3360 and charge stops 3100/3530 (no attacks away from Ch1's tower), Menace's
// arena bands, clamps, aim points and target rects, Brauner's intro rect (his fight never starts), Dracula's 2nd form's
// side test and DRA3's walk to x 320 (his three big attacks never fire). For a copy only (the stock bosses never come
// here: the copies' think wrapper and their vt+0x6C / vt+0x1C), each word of its class's table is written for the
// length of the copy's own code and put back right after: `copy room edge + (stock value - stock room edge)` on the
// row's axis and anchor (centre: from the room's centre). A copy in a room of the stock size gets the stock behaviour;
// a copy in the stock room maps onto the stock values. No room found (no stage, room 0): the stock values stay.
// Only words no other code reads are written (review F1, 2026-12-07): a word some other class's function also reads
// (whole-exe scan of lfs / lvx loads built from lis/addi, work/live_checks_1206/menace_analysis: scan_reads.py, the
// readers list reads_all.txt) would be seen at the copy's values by that code on another worker thread, or through a
// virtual call, for as long as the scope is live. Those exe-wide literals are left stock; where the boss's own code
// only turns them into a field of its object, the field is worked out again after the call with the copy's room
// values, as the code does (copy the engine). What a copy loses (stock world values where its code reads them):
//   - Menace: his decision's two `x > 700` tests of his position. His think's edge bands (+0xF4E8: x 700 / 3000 and
//     1400 against his body points) are made again offline by running his decision after the think in the stock
//     frame (last_band_run, lastband.h). His target pick 822AB0C0 tests player rects (floor 570,1800-2930,2000, left
//     ledge 550,1250-900,1800, rooms above 2189,270-2625,450 and 1460,270-1615,450) only on an online host [code,
//     2026-12-07: offline it returns the position of his target handle +44]: there 2000, 550, 1250, 900, 270, 450 and
//     1460 stay stock (shared; 2189 / 2625 / 1615 stay with them), and the four rect tests get the copy's rects from
//     the hub hook "menace-rects" on 822ABC00 (lastrects.h; the game's code decides flags, rolls and mode). Made
//     again: the floor flag +0xF762 (vt+0x1C) and, offline, the ledge flag +0xF763 and the target clamp 1050..2650
//     (vt+0x6C; last_vt6c). Online the clamp words are the table's (they follow the room).
//   - Brauner: his intro rect (3169, 464)-(3808, 624) is tested again after his think (brau_gate): the gate's step is
//     run as his code runs it. A copy whose intro point stands inside the stock rect starts there as well. His falling
//     children (class 821EA800, made by vt+0x6C) get the shared 624 as their landing y (+404): they land at the stock
//     height (not his position; left stock).
//   - Dracula's 2nd form (200, 450, vector 320) and DRA3 (vector 320, also read by 823BBD48): every word is shared, so
//     their tables write nothing. Made again for the copy's room centre: the 2nd form's move pick after vt+0x6C when
//     the copy's band differs (dra2_pick), DRA3's brain slide before its think (dra3_brain; both drapick.h, offline
//     only), and DRA3's walk to x 320 before its big attacks (states 7, 8 and 10) after its think and vt+0x6C
//     (dra3walk.h).
// Locking (roomscope.h): one group per set of tables that share a word, one recursive lock each with a bounded wait;
// a call that times out runs without its own values (counted and logged). Each stage start and end puts every word
// back (room_values_reset) and logs the groups' calls and overlaps.
#include "roomscope.h"
#include "dra3walk.h"   // (Dracula copies' 3rd form: its walks aim at its room's centre)
#include "drapick.h"    // (Dracula copies' 2nd-form pick and 3rd-form brain slide: their room's centre)
#include "lastband.h"   // (Menace copies' edge bands: his room's)
#include "lastrects.h"  // (Menace copies' player rects on an online host: his room's)
using RoomWord = roomx::Word;     // anchor 'L' 'C' 'R' / 'T' 'C' 'B'
using RoomTable = roomx::Table;
constinit static roomx::Group g_rg_fafni{"Gergoth", {"bcx: Gergoth room values", roomx::kWaitMs, 0}};
constinit static roomx::Group g_rg_last{"Menace", {"bcx: Menace room values", roomx::kWaitMs, 0}};
constinit static roomx::Group g_rg_brau{"Brauner", {"bcx: Brauner room values", roomx::kWaitMs, 0}};
// Gergoth: stage00_00 room 4 (x 3056-3568, y 64-400); the vector 3320 steers his fall (floor-breaking copies). Every
// word is read by his functions only (82295D68, 82297470, 82298E38, 82299608).
static const RoomWord kFafniW[] = {
    {0x821DCFE0, 3280, 1, 'x', 'C'}, {0x821DCFE4, 3360, 1, 'x', 'C'}, {0x821DCFE8, 3320, 1, 'x', 'C'},
    {0x821E0138, 3100, 1, 'x', 'L'}, {0x821E013C, 3530, 1, 'x', 'R'}, {0x821F9930, 3320, 4, 'x', 'C'}};
// Menace: stage00_02 room 16 (x 560-3152, y 656-1984); x from the left edge, y from the bottom (his floor). One table
// for his think, vt+0x6C (the target pick 8229EBA8 -> 822AB0C0) and vt+0x1C (8229E898, the floor flag): words read by
// his functions only (8229E898, 8229EBA8, 822A53D8, 822A5AF8, 822A67D0, 822A7700, 822A9770, 822AB0C0). Left stock,
// read elsewhere too: 700 821EFA70, 1400 821DC7C4, 3000 821EE0B8, 2000 82103664, 450 82103C28, 900 821BD808, 550
// 821DC908, 1250 821DC910, 270 821DC8F0, 1460 821DC8E8 (and with them 2189 821DC8F8, 2625 821DC8FC, 1615 821DC8EC).
static const RoomWord kLastW[] = {
    {0x821DC928, 1050, 1, 'x', 'L'}, {0x821DC7CC, 2350, 1, 'x', 'L'}, {0x821DC7D0, 2650, 1, 'x', 'L'},
    {0x821DC7D8, 1875, 1, 'x', 'L'}, {0x821DFEF0, 1170, 1, 'x', 'L'}, {0x821F9600, 1050, 4, 'x', 'L'},
    {0x821F9610, 1020, 4, 'x', 'L'}, {0x821F9620, 1360, 4, 'y', 'B'}, {0x821F95C0, 2410, 4, 'x', 'L'},
    {0x821F95D0, 430, 4, 'y', 'B'},  {0x821F95F0, 1540, 4, 'x', 'L'}, {0x821F95E0, 415, 4, 'y', 'B'},
    {0x821DC918, 570, 1, 'x', 'L'},  {0x821DC920, 1800, 1, 'y', 'B'}, {0x821DC91C, 2930, 1, 'x', 'L'},
    {0x821DFA74, 1987, 1, 'y', 'B'}, {0x821DF9A8, 1937, 1, 'y', 'B'}};
// Brauner: stage00_05 room 26 (x 3152-3824, y 448-640); x from the left edge, y from the bottom. 8226B498's words
// (594, vector 464); his intro rect's words (3169 821DD554, 464 821DD55C and 624 821DD560 are read elsewhere; 3808
// 821DD558 stays stock with them) are tested by brau_gate. And his arena's centres (B-proxy-brauner-copy-leaves-room,
// [code, 2026-12-07]): four .bss floats the exe's static initialisers make once at boot from those rect words
// (827D33B8..827D3430: centre = size * 0.5 + corner, sizes 828F6084..90 = 480 160 639 160 from 821DD544 3328 / 821DD54C
// 464 and 821DD554 3169 / 821DD55C 464): 8291F514 3568 and 8291F518 544 (his paintings' draw point, vt+0x24 82269628;
// 82271420 from his think), 8291F51C 3488.5 and 8291F520 544 (his moves' and float's centre: 8226B498 goes to
// 3488.5 +- 639 * k (x 3285 / 3692 live) and 464..624; the target clamp of vt+0x6C 82269CC0; 8226AD30). Nothing
// else reads them (whole-exe scan of lis/addi loads; only the static initialisers write them), so they are written
// for his calls like the rest: think, vt+0x24 and vt+0x6C (brau_vt24, brau_vt6c). And his two perches (second live
// FAIL, 11:43: every think mapped, yet state 2 flew him to x 3276): .bss point pairs 8291F54C (3696, 550) and 8291F554
// (3281, 550), made at boot by 827D3570 / 827D35B8 from the vectors 821F9B20 / 821F9B30 / 821F9B10. 8226AD30 (from
// his think) copies one of them with an `ld` into his target +0xF52C (the side away from 8291F51C), and state 2's
// steps 3-4 fly him there (82534650 smooths +0xF4DC toward it). Read only by 8226AD30 (whole-exe scan, all load ops).
static const RoomWord kBrauW[] = {{0x821E01F4, 594, 1, 'y', 'B'},    {0x821F8BC0, 464, 4, 'y', 'B'},
                                  {0x8291F514, 3568, 1, 'x', 'L'},   {0x8291F518, 544, 1, 'y', 'B'},
                                  {0x8291F51C, 3488.5f, 1, 'x', 'L'}, {0x8291F520, 544, 1, 'y', 'B'},
                                  {0x8291F54C, 3696, 1, 'x', 'L'},   {0x8291F550, 550, 1, 'y', 'B'},
                                  {0x8291F554, 3281, 1, 'x', 'L'},   {0x8291F558, 550, 1, 'y', 'B'}};
static RoomTable g_rt_fafni{"Gergoth", &g_rg_fafni, 3056, 64, 3568, 400, kFafniW, (int)std::size(kFafniW), 0, false, 3088, 3536, true};
static RoomTable g_rt_last{"Menace", &g_rg_last, 560, 656, 3152, 1984, kLastW, (int)std::size(kLastW)};
static RoomTable g_rt_brau{"Brauner", &g_rg_brau, 3152, 448, 3824, 640, kBrauW, (int)std::size(kBrauW),
                           0, false, 0, 0, false, 0, true};   // (home: copy_home)
// Dracula: stage00_08 room 2 (x 64-576, y 208-512), x from the room's centre (320). Empty: the 2nd form's 200 821D7AA4,
// 450 82103C28 and vector 320 821F90C0 and DRA3's vector 320 are all read by other code (823BBD48 reads the 320).
static RoomTable g_rt_dra2{"Dracula (2nd form)", &g_rg_last, 64, 208, 576, 512, nullptr, 0};
static RoomTable g_rt_dra3{"Dracula (3rd form)", &g_rg_last, 64, 208, 576, 512, nullptr, 0};
static_assert(4 * std::size(kLastW) <= roomx::kMaxPut, "a scope's write stack holds every lane of a table");
// The AI view (hod.ai_view, AI_VIEW_OVERLAY_DESIGN.md §2): the shapes each table's copies decide with, labelled. Each
// coordinate is a word of the table (w >= 0: its value as the call reads it, lane 0), a stock value mapped as the proxy
// maps it (w == -1: v, by the spec's anchors; the rects the proxy tests again itself) or the copy's room edge (w == -2:
// left / top for coordinates 0 / 1, right / bottom for 2 / 3). Read only while a script asked (bhav::armed).
struct AiShapeSpec { const char* label; uint8_t kind; int8_t w[4]; float v[4]; };   // (kind as bhav::Shape)
struct AiSpec { const RoomTable* t; char ax, ay; const AiShapeSpec* s; int n; };
static const AiShapeSpec kLastAi[] = {
    {"FLOOR", 1, {12, 13, 14, -1}, {0, 0, 0, 2000}},   {"LEDGE", 1, {-1, -1, -1, -1}, {550, 1250, 900, 1800}},
    {"UP-R", 1, {-1, -1, -1, -1}, {2189, 270, 2625, 450}}, {"UP-L", 1, {-1, -1, -1, -1}, {1460, 270, 1615, 450}},
    {"CLAMP", 1, {0, -2, 2, -2}, {}},                   {"LEDGE PT", 2, {5, 7, 5, 7}, {}},
    {"UP-R PT", 2, {8, 9, 8, 9}, {}},                    {"UP-L PT", 2, {10, 11, 10, 11}, {}}};
static const AiShapeSpec kFafniAi[] = {{"ATTACK", 1, {0, -2, 1, -2}, {}}, {"FALL", 3, {2, -2, 2, -2}, {}},
                                       {"WALL L", 3, {3, -2, 3, -2}, {}}, {"WALL R", 3, {4, -2, 4, -2}, {}}};
static const AiShapeSpec kBrauAi[] = {{"INTRO", 1, {-1, -1, -1, -1}, {3169, 464, 3808, 624}},
                                      {"CENTRE", 2, {4, 5, 4, 5}, {}}, {"PAINT", 2, {2, 3, 2, 3}, {}},
                                      {"PERCH R", 2, {6, 7, 6, 7}, {}}, {"PERCH L", 2, {8, 9, 8, 9}, {}}};
static const AiSpec kAiSpecs[] = {{&g_rt_last, 'L', 'B', kLastAi, (int)std::size(kLastAi)},
                                  {&g_rt_fafni, 'C', 'C', kFafniAi, (int)std::size(kFafniAi)},
                                  {&g_rt_brau, 'L', 'B', kBrauAi, (int)std::size(kBrauAi)}};
static const AiSpec* ai_spec(const RoomTable* t) {
  for (const AiSpec& a : kAiSpecs)
    if (a.t == t) return &a;
  return nullptr;
}
static RoomTable* room_table_of(int c) {
  const char* n = kBaseClasses[c].name;
  return !strcmp(n, "fafni") ? &g_rt_fafni : !strcmp(n, "last") ? &g_rt_last : !strcmp(n, "brau") ? &g_rt_brau : nullptr;
}
static void bcx_stf(uint8_t* base, uint32_t a, float f) {
  uint32_t v;
  memcpy(&v, &f, 4);
  st32(base, a, v);
}
static bool room_table_check(uint8_t* base, RoomTable& t) {
  if (t.ok) return t.ok > 0;
  t.ok = -1;
  for (int i = 0; i < t.n; i++)
    for (int k = 0; k < t.w[i].lanes; k++)
      if (!gok(base, t.w[i].a + 4 * k, 4) || bcx_ldf(base, t.w[i].a + 4 * k) != t.w[i].v) {
        logf("bcx: %s copies' room values: off (word %08X is not %.0f: another exe version?)", t.who,
             (unsigned)(t.w[i].a + 4 * k), t.w[i].v);
        return false;
      }
  // (the image's data pages may be mapped read-only: each page holding a word is made writable once and kept so)
  for (int i = 0; i < t.n; i++)
    for (uint32_t pg = t.w[i].a & ~0xFFFu; pg <= ((t.w[i].a + 4u * t.w[i].lanes - 1) & ~0xFFFu); pg += 0x1000) {
      MEMORY_BASIC_INFORMATION mi = {};
      const DWORD writable = PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
      DWORD old = 0;
      if (!VirtualQuery(base + pg, &mi, sizeof mi) || mi.State != MEM_COMMIT) {
        logf("bcx: %s copies' room values: off (page %08X not committed)", t.who, (unsigned)pg);
        return false;
      }
      if (!(mi.Protect & writable) && !VirtualProtect(base + pg, 0x1000, PAGE_READWRITE, &old)) {
        logf("bcx: %s copies' room values: off (page %08X stays read-only)", t.who, (unsigned)pg);
        return false;
      }
    }
  t.ok = 1;
  logf("bcx: %s copies' room values: ready (%d words)", t.who, t.n);
  return true;
}
// The room at (x, y) (the stage cell word's high byte, as sub_823C3150): its x extent [*l, *r) along that cell row and
// its y extent [*t, *b) along that cell column.
static bool stage_room_rect(uint8_t* base, float x, float y, float* l, float* t, float* r, float* b) {
  const uint32_t st = ld32(base, kStageVar);
  if (!st || !gok(base, st, 24)) return false;
  const uint32_t hdr = ld32(base, st + 16), cells = ld32(base, st + 20);
  if (!hdr || !cells || !gok(base, hdr + 4, 4)) return false;
  const int w = _byteswap_ushort(*(uint16_t*)(base + hdr + 4)), h = _byteswap_ushort(*(uint16_t*)(base + hdr + 6));
  if (!(x >= 0 && y >= 0 && x < 1048576.0f && y < 1048576.0f)) return false;   // (also NaN)
  const int cx = (int)(x / 16.0f), cy = (int)(y / 16.0f);
  if (w <= 0 || h <= 0 || cx >= w || cy >= h || !gok(base, cells, (uint32_t)(w * h * 2), 2)) return false;
  // (big-endian u16 cells: the room, the high byte, comes first)
  auto room = [&](int i, int j) { return base[cells + (uint32_t)(j * w + i) * 2]; };
  const uint8_t rm = room(cx, cy);
  if (!rm) return false;
  int a = cx, c = cx, u = cy, d = cy;
  while (a > 0 && room(a - 1, cy) == rm) a--;
  while (c < w - 1 && room(c + 1, cy) == rm) c++;
  while (u > 0 && room(cx, u - 1) == rm) u--;
  while (d < h - 1 && room(cx, d + 1) == rm) d++;
  *l = a * 16.0f;
  *r = (c + 1) * 16.0f;
  *t = u * 16.0f;
  *b = (d + 1) * 16.0f;
  return true;
}
// A span table's x anchors (Gergoth): the free span along his feet rows between the nearest walls or room ends. His
// moves walk toward the side with more room (82298E38's mode 1: wall distances from 8224E890, a collision ray), so he
// paces around his span's centre, not the room's: a 3-cell step inside a wide room splits it (live, 2026-12-06: room
// 1600-3584, step at 3040, he paced around 2320 and never reached a room-centred window at 2560-2640). The rows 8, 24,
// 40 and 56 px above his feet (a row through his own cell's wall is skipped); the tightest walls win. Stock Chapter 1
// room 4: walls at x 3088 and 3536 [stage cells, projects/ch1_remake.json].
static bool stage_x_span(uint8_t* base, float x, float y, float rl, float rr, float* l, float* r) {
  const uint32_t st = ld32(base, kStageVar);
  if (!st || !gok(base, st, 24)) return false;
  const uint32_t hdr = ld32(base, st + 16), cells = ld32(base, st + 20);
  if (!hdr || !cells || !gok(base, hdr + 4, 4)) return false;
  const int w = _byteswap_ushort(*(uint16_t*)(base + hdr + 4)), h = _byteswap_ushort(*(uint16_t*)(base + hdr + 6));
  if (!(x >= 0 && y >= 0 && x < 1048576.0f && y < 1048576.0f)) return false;
  if (w <= 0 || h <= 0 || !gok(base, cells, (uint32_t)(w * h * 2), 2)) return false;
  const int cx = (int)(x / 16.0f);
  if (cx >= w) return false;
  // (the cell word: room byte, then the collision byte; a wall: bit 0x02 on a non-slope code, below 0x40)
  auto room = [&](int i, int j) { return base[cells + (uint32_t)(j * w + i) * 2]; };
  auto wall = [&](int i, int j) {
    const uint8_t k = base[cells + (uint32_t)(j * w + i) * 2 + 1];
    return (k & 0x02) && k < 0x40;
  };
  float bl = rl, br = rr;
  bool any = false;
  for (int up = 8; up <= 56; up += 16) {
    const int cy = (int)((y - up) / 16.0f);
    if (y - up < 0 || cy >= h || wall(cx, cy)) continue;
    const uint8_t rm = room(cx, cy);
    int a = cx, c = cx;
    while (a > 0 && room(a - 1, cy) == rm && !wall(a - 1, cy)) a--;
    while (c < w - 1 && room(c + 1, cy) == rm && !wall(c + 1, cy)) c++;
    bl = (std::max)(bl, a * 16.0f);
    br = (std::min)(br, (c + 1) * 16.0f);
    any = true;
  }
  if (!any || br - bl < 64) return false;
  *l = bl;
  *r = br;
  return true;
}
// A copy's room: the room at its position, found again at each wrapped call (no cache: an object address the heap gives
// a new boss, or a new level at the same stage address, can never reuse an old room; a few hundred cell reads). A copy
// still parked at (0, 0) (not yet placed: its draw and think run there first) has no room: the room at the map origin
// is not its own (BRC-M 2026-12-07: the first log line named room x 0-1600; T-proxy-copy-room-parked-origin).
static bool copy_parked(uint8_t* base, uint32_t obj) {
  return bcx_ldf(base, obj + 0x58) == 0.0f && bcx_ldf(base, obj + 0x5C) == 0.0f;
}
static bool copy_room(uint8_t* base, uint32_t obj, float* l, float* t, float* r, float* b) {
  if (!gok(base, obj + 0x58, 8) || copy_parked(base, obj)) return false;
  const float x = bcx_ldf(base, obj + 0x58), y = bcx_ldf(base, obj + 0x5C);
  return stage_room_rect(base, x, y, l, t, r, b) || stage_room_rect(base, x, y + 32, l, t, r, b) ||
         stage_room_rect(base, x, y - 32, l, t, r, b);
}
// A home-room table's copies (Brauner, B-proxy-brauner-copy-leaves-room, live 2026-12-07 11:18): the room a copy is
// first found in, kept for its life. Found again at each call from his position, one call with no room (his position
// outside the stage's cells, or not yet placed: his draw runs at (0, 0) first) writes no values, so his moves aim at
// the STOCK centre (x 3488.5); once he has crossed the stage's last cell (x 1600 in BRC-B) no later call finds a room
// and he stays in the stock arena (live: x 3276..3692 from t 60 s on). The entry belongs to the object (its handle) on
// this stage (the stage and cell pointers); stage start and end clear the list (room_values_reset).
struct HomeRoom { uint32_t obj, handle, stage, cells; float l, t, r, b; };
static SRWLOCK g_home_lk = SRWLOCK_INIT;
static HomeRoom g_home[8] = {};
static uint32_t g_home_next = 0;
static volatile LONG g_home_logs = 0;
static void home_rooms_clear() {
  AcquireSRWLockExclusive(&g_home_lk);
  memset(g_home, 0, sizeof g_home);
  g_home_next = 0;
  ReleaseSRWLockExclusive(&g_home_lk);
}
// found: the room at its position now (*l..*b); answers the copy's home room in *l..*b, or false (no home yet and none
// found: the stock values stay for this call)
static bool copy_home(uint8_t* base, uint32_t obj, const char* who, bool found, float* l, float* t, float* r, float* b) {
  if (!gok(base, obj + hodexe::kHandle, 4) || !gok(base, kStageVar, 4) || !gok(base, obj + 0x58, 8)) return false;
  const uint32_t h = ld32(base, obj + hodexe::kHandle), st = ld32(base, kStageVar);
  const uint32_t cells = st && gok(base, st + 20, 4) ? ld32(base, st + 20) : 0;
  const float px = bcx_ldf(base, obj + 0x58), py = bcx_ldf(base, obj + 0x5C);
  AcquireSRWLockExclusive(&g_home_lk);
  HomeRoom* e = nullptr;
  for (HomeRoom& x : g_home)
    if (x.obj == obj && x.handle == h && x.stage == st && x.cells == cells) e = &x;
  bool ok = false, moved = false, fresh = false;
  float ol = 0, or_ = 0;
  if (e) {
    moved = !found || *l != e->l || *r != e->r || *t != e->t || *b != e->b;
    ol = found ? *l : -1, or_ = found ? *r : -1;
    *l = e->l, *t = e->t, *r = e->r, *b = e->b;
    ok = true;
  } else if (found) {   // (not yet placed, (0, 0): copy_room finds no room there)
    HomeRoom& n = g_home[g_home_next++ % std::size(g_home)];
    n = {obj, h, st, cells, *l, *t, *r, *b};
    ok = fresh = true;
  }
  ReleaseSRWLockExclusive(&g_home_lk);
  // (his draw runs at (0, 0) for a while before he is placed: that case is logged once; live 11:43 it used all 16)
  static volatile LONG unplaced_logs = 0;
  const bool unplaced = !ok && px == 0 && py == 0;
  if ((fresh || moved || !ok) && (!unplaced || InterlockedIncrement(&unplaced_logs) == 1) &&
      (unplaced || InterlockedIncrement(&g_home_logs) <= 16)) {
    if (fresh)
      logf("bcx: a %s copy %08X at (%.0f, %.0f): its home room x %.0f-%.0f y %.0f-%.0f", who, (unsigned)obj, px, py, *l,
           *r, *t, *b);
    else if (moved)
      logf("bcx: a %s copy %08X at (%.0f, %.0f) %s (room there %s%.0f-%.0f): its home room x %.0f-%.0f kept", who,
           (unsigned)obj, px, py, found ? "is in another room" : "is in no room", found ? "x " : "", ol, or_, *l, *r);
    else
      logf("bcx: a %s copy %08X at (%.0f, %.0f): no home room yet (%s): stock values for this call", who,
           (unsigned)obj, px, py, unplaced ? "not placed" : "no room there");
  }
  return ok;
}
// Gergoth's body x as 82298E38 builds it: his position x + the root bone x of his model (*(*(*(obj+0xF418)+0xCC)+0x14)+4).
static bool gergoth_body_x(uint8_t* b, uint32_t obj, float* bx, float* bone) {
  if (!gok(b, obj + 0xF418, 4)) return false;
  const uint32_t m = ld32(b, obj + 0xF418);
  if (!m || !gok(b, m + 0xCC, 4)) return false;
  const uint32_t sk = ld32(b, m + 0xCC);
  if (!sk || !gok(b, sk + 0x14, 4)) return false;
  const uint32_t q = ld32(b, sk + 0x14);
  if (!q || !gok(b, q + 4, 4)) return false;
  const float off = bcx_ldf(b, q + 4), px = bcx_ldf(b, obj + 0x58);
  if (!(std::fabs(off) < 4096.0f && std::fabs(px) < 1048576.0f)) return false;   // (also NaN)
  *bone = off;
  *bx = px + off;
  return true;
}
struct RoomScope {   // writes a copy's mapped values for one wrapped call, puts the values back when it ends
  uint8_t* base = nullptr;
  const RoomTable* tab = nullptr;
  roomx::Lease lease;
  bool room = false;     // the copy's room was found: map() gives its values
  bool mapped = false;   // the table's words hold this copy's values (written by this call or by an outer one)
  float xl = 0, xr = 0, kl = 0, kr = 0, rt = 0, rb = 0;   // (x anchors: the room or the span, and the stock ones)
  // decide: Gergoth only, the call may reach his mode-0 attack gate (fafni_vt6c); the window then follows his body x
  RoomScope(uint8_t* b, uint32_t obj, RoomTable* t, bool decide = false) : base(b), tab(t) {
    if (!t || !t->n || t->ok < 0) return;
    struct { float l, tp, r, b; } rc = {};
    const bool found = copy_room(b, obj, &rc.l, &rc.tp, &rc.r, &rc.b);
    if (t->home ? !copy_home(b, obj, t->who, found, &rc.l, &rc.tp, &rc.r, &rc.b) : !found) return;
    // (x anchors: the room's x extent, or for a span table his floor span and the stock span; no span found: the room)
    xl = rc.l, xr = rc.r, kl = t->l, kr = t->r, rt = rc.tp, rb = rc.b;
    bool span = false;
    if (t->sr > t->sl && stage_x_span(b, bcx_ldf(b, obj + 0x58), bcx_ldf(b, obj + 0x5C), rc.l, rc.r, &xl, &xr)) {
      kl = t->sl;
      kr = t->sr;
      span = true;
    }
    room = true;
    if (!roomx::open(lease, *t->g)) return;   // (another thread kept the group past the wait: counted and logged)
    if (!room_table_check(b, *t)) return;     // (under the group's lock: ok, logged and follow_logs too)
    if (roomx::in_place(lease, t, obj)) {     // (a nested call of the same copy: the outer call's values stay)
      mapped = true;
      return;
    }
    const float cx = (xl + xr) * 0.5f, sx = (kl + kr) * 0.5f;
    bool all = true;
    for (int i = 0; i < t->n; i++) {
      const RoomWord& k = t->w[i];
      const float v = map(k.v, k.axis, k.anchor);
      for (int j = 0; j < k.lanes; j++) all = roomx::put(lease, b, k.a + 4 * j, v, k.v) && all;
    }
    // (Gergoth: the mode-0 gate of 82298E38 lets him attack (mode 2) only when his BODY x (position + the model's root
    // bone x, +0xF418 -> +0xCC -> +0x14 -> +4) lies inside the window 3280-3360 after a move (+0xF3B4 = 1). Mapped to his
    // span's centre the window still never caught him live (2026-12-06 22:30: floor span 1600-3040, window 2288-2368,
    // modes 0/1/3 only): his body x is not his position, and where he settles depends on the room. So for a copy
    // that is not in the stock tower the window follows his body: centred on it for each call that can reach the gate
    // (vt+0x6C with mode 0, a pause running, or a state-14 end; fafni_vt6c). Walks (mode 3, which ends on the same
    // words against his position x) and the think keep the span-mapped window. A copy in the stock room keeps the
    // stock window.)
    bool follow_on = false;
    float body_x = 0, bone_x = 0;
    if (decide && t->follow && t->n >= 2 && !(std::fabs(cx - sx) < 0.5f && std::fabs((xr - xl) - (kr - kl)) < 0.5f) &&
        gergoth_body_x(b, obj, &body_x, &bone_x)) {
      const float half = (t->w[1].v - t->w[0].v) * 0.5f;
      all = roomx::put(lease, b, t->w[0].a, body_x - half, t->w[0].v) && all;
      all = roomx::put(lease, b, t->w[1].a, body_x + half, t->w[1].v) && all;
      follow_on = true;
    }
    roomx::mark(lease, t, obj);
    mapped = all;
    if (mapped) ai_view(obj);
    if (follow_on && t->follow_logs < 4) {
      t->follow_logs++;
      logf("bcx: a %s copy: body x %.1f (position %.1f + bone %.1f): attack window %.0f-%.0f follows it", t->who,
           body_x, bcx_ldf(b, obj + 0x58), bone_x, body_x - (t->w[1].v - t->w[0].v) * 0.5f,
           body_x + (t->w[1].v - t->w[0].v) * 0.5f);
    }
    if (!t->logged) {
      t->logged = true;
      logf("bcx: a %s copy at (%.0f, %.0f): room x %.0f-%.0f y %.0f-%.0f (stock room x %.0f-%.0f y %.0f-%.0f)%s; first word %.0f -> %.0f",
           t->who, bcx_ldf(b, obj + 0x58), bcx_ldf(b, obj + 0x5C), rc.l, rc.r, rc.tp, rc.b, t->l, t->r, t->t,
           t->b, span ? (" floor span " + std::to_string((int)xl) + "-" + std::to_string((int)xr)).c_str() : "",
           t->w[0].v, bcx_ldf(b, t->w[0].a));
    }
  }
  // A stock value of this table's stock room in the copy's room (room must be true): words the table can't write (read
  // by other code too) are worked out with this after the call
  float map(float v, char axis, char anchor) const {
    if (axis == 'x') {
      const float cx = (xl + xr) * 0.5f, sx = (kl + kr) * 0.5f;
      return anchor == 'L' ? xl + (v - kl) : anchor == 'R' ? xr - (kr - v) : cx + (v - sx);
    }
    const float cy = (rt + rb) * 0.5f, sy = (tab->t + tab->b) * 0.5f;
    return anchor == 'T' ? rt + (v - tab->t) : anchor == 'B' ? rb - (tab->b - v) : cy + (v - sy);
  }
  // The AI view's record of this copy (a mapped scope, a script asking): its room, the stock room and its table's
  // shapes as this call reads them (hod.ai_view)
  void ai_view(uint32_t obj) const {
#ifdef HOD_FEATURE_BEHAVIOUR
    if (!bhav::armed(GetTickCount64())) return;
    const AiSpec* sp = ai_spec(tab);
    if (!sp || !gok(base, obj + 0x58, 8)) return;
    bhav::Rec r = {};
    r.obj = obj;
    r.handle = gok(base, obj + hodexe::kHandle, 4) ? ld32(base, obj + hodexe::kHandle) : 0;
    strncpy(r.who, tab->who, sizeof r.who - 1);
    r.x = bcx_ldf(base, obj + 0x58), r.y = bcx_ldf(base, obj + 0x5C);
    // (room / stock x: the x anchors the values are mapped by: the room's, or a span table's floor span and stock span)
    r.has_room = 1, r.room[0] = xl, r.room[1] = rt, r.room[2] = xr, r.room[3] = rb;
    r.has_stock = 1, r.stock[0] = kl, r.stock[1] = tab->t, r.stock[2] = kr, r.stock[3] = tab->b;   // (x: the anchors)
    for (int i = 0; i < sp->n; i++) {
      const AiShapeSpec& q = sp->s[i];
      float c[4];
      for (int k = 0; k < 4; k++) {
        const bool x = (k & 1) == 0;
        const int w = q.w[k];
        c[k] = w >= 0 && w < tab->n   ? bcx_ldf(base, tab->w[w].a)
               : w == -2              ? (x ? (k == 0 ? xl : xr) : (k == 1 ? rt : rb))
                                      : map(q.v[k], x ? 'x' : 'y', x ? sp->ax : sp->ay);
      }
      bhav::add(r, q.label, q.kind, c[0], c[1], c[2], c[3]);
    }
    bhav::record(bh::g_frame_no.load(std::memory_order_relaxed), r);
#else
    (void)obj;
#endif
  }
  // One more word for this call only (a mapped scope; the stock value comes back at the end)
  bool put(uint32_t a, float v, float stock) { return mapped && roomx::put(lease, base, a, v, stock); }
  // Ends the call's hold early (its values put back, the lock let go); map() still answers
  void end() {
    roomx::close(lease, base);
    mapped = false;
  }
  ~RoomScope() { roomx::close(lease, base); }
  RoomScope(const RoomScope&) = delete;
  RoomScope& operator=(const RoomScope&) = delete;
};
// Each stage start and end (h_stage_enter, h_stage_leave): each group's calls and overlaps since the last one logged,
// and every checked word back to its stock value when no call holds the group (a live call puts its own back)
static void room_values_reset(uint8_t* base, const char* when) {
  struct G { roomx::Group* g; RoomTable* t[3]; int n; };
  static const G kGroups[] = {{&g_rg_fafni, {&g_rt_fafni}, 1},
                              {&g_rg_last, {&g_rt_last, &g_rt_dra2, &g_rt_dra3}, 3},
                              {&g_rg_brau, {&g_rt_brau}, 1}};
  if (!base) return;
  home_rooms_clear();   // (copies' home rooms belong to one stage)
  for (const G& x : kGroups) {
    roomx::report(*x.g, when);
    const int n = roomx::reset(*x.g, base, x.t, x.n);
    if (n == -1) logf("bcx: %s room values at %s: a call of this thread holds them (it puts them back)", x.g->name, when);
  }
}

// Dracula's later forms: the copy controller (x1dr00, a base class) builds them with the stock vtables. Each update
// (vt+0x14, dra_ctl_vt14; the controller never thinks) of a copy controller looks up its 2nd and 3rd forms through its handles (+0xF3BC x1dr01, +0xF3C0 DRA3: the forms of
// this copy only) and gives each our copy of its vtable, whose vt+0x6C (and DRA3's think, vt+0x70) run the form's
// own function inside a RoomScope. The stock Dracula's forms keep the stock vtables.
// (walk: DRA3's walks are made again after its calls (dra3_walk); pick: x1dr01's band pick is made again after its
// vt+0x6C (dra2_pick). Either gives the form our vtable even with no room words; B-proxy-dra2-pick-unhooked)
struct DraForm { uint32_t vt, slot_a, slot_b; RoomTable* t; bool walk, pick; };
static const DraForm kDraForms[2] = {{0x821E22E0, 0x6C, 0, &g_rt_dra2, false, true},
                                     {0x821E2478, 0x6C, 0x70, &g_rt_dra3, true, false}};
struct DraFormState {
  uint32_t th[2][2] = {};       // thunks: [form][0 vt+0x6C, 1 think]
  PPCFunc o[2][2] = {};         // the stock functions
  uint32_t copy[2] = {};        // our vtable copies (0: none)
  uint32_t slots[2] = {};
  bool logged_swap[2] = {};
  uint32_t done[16] = {};       // handles of forms already given our vtable (a ring)
  uint32_t next = 0;
} g_dra;
// DRA3's walks (dra3walk.h): after its think (states 7, 8) or vt+0x6C (state 10), a walk that started aims at the
// copy's room centre, and one that reached it runs the arrival branch there (8228D3D0; state 7's Hard-mode byte from
// 82223348) [code, 2026-12-07]. Its room is looked up only while a walk step runs.
struct Dra3Walk { PPCFunc walk = nullptr, hard = nullptr; bool logged[2] = {}; } g_d3w;
static constexpr uint32_t kFnDra3Walk = 0x8228D3D0, kFnDra3Hard = 0x82223348;
static constexpr uint32_t kDra3Zero = 0x821030C4, kDra3One = 0x82102FDC, kDra3Five = 0x821D8700;   // (0.0, 1.0, 5.0)
static constexpr uint32_t kDra3Size = 0xF740;   // (its fields up to the Hard-mode byte +0xF737)
static void dra3_walk(void* ctx, uint8_t* base, uint32_t obj, bool think, const dra3w::Snap& before) {
  if (!gok(base, obj, kDra3Size)) return;
  const dra3w::Snap now = dra3w::snap(base, obj);
  if (!dra3w::walk_state(think, now.state) || now.step != 1) return;
  float l, t, r, b;
  if (!copy_room(base, obj, &l, &t, &r, &b)) return;
  const float mc = (l + r) * 0.5f, x = bcx_ldf(base, obj + dra3w::kX);
  const dra3w::Act a = dra3w::decide(think, before, now, x, mc);
  if (a == dra3w::Act::start) {
    dra3w::start(base, obj, mc);
    if (!g_d3w.logged[0]) {
      g_d3w.logged[0] = true;
      logf("bcx: a Dracula copy's 3rd form (state %u) walks from x %.0f to its room's centre %.0f (room x %.0f-%.0f)",
           (unsigned)now.state, x, mc, l, r);
    }
    return;
  }
  if (a != dra3w::Act::arrive || !g_d3w.walk || !gok(base, kDra3One, 4) || !gok(base, kDra3Zero, 4) ||
      !gok(base, kDra3Five, 4))
    return;
  const dra3w::Consts c{bcx_ldf(base, kDra3Zero), bcx_ldf(base, kDra3One), bcx_ldf(base, kDra3Five)};
  auto walk = [&](int k, float f) {
    uint8_t minus1[4] = {0xFF, 0xFF, 0xFF, 0xFF};   // (the int -1 it is given by address)
    const uint64_t args[5] = {obj, obj + 0x58, 0, (uint64_t)k, hodexe::kArgData};
    const double f1 = f;
    const bool ok = bcx_call_data(ctx, base, g_d3w.walk, args, 5, &f1, minus1, 4, nullptr);
    bcx_ok_drop();
    return ok;
  };
  auto hard = [&]() {
    uint64_t p = 0;
    if (!g_d3w.hard || !bcx_call(ctx, base, g_d3w.hard, nullptr, 0, nullptr, &p)) return false;
    return p && p < 0x100000000ull && gok(base, (uint32_t)p + 4036, 1, 1) && base[(uint32_t)p + 4036] != 0;
  };
  const bool ok = dra3w::arrive(base, obj, c, walk, hard);
  if (!g_d3w.logged[1]) {
    g_d3w.logged[1] = true;
    logf("bcx: a Dracula copy's 3rd form (state %u) reached its room's centre %.0f at x %.0f: its attack starts%s",
         (unsigned)now.state, mc, x, ok ? "" : " (the call found no stack room)");
  }
}
// Dracula copies' 2nd-form pick and 3rd-form brain slide (drapick.h; T-proxy-dra2-pick, T-proxy-dra3-brain-slide):
// the game's functions they use, offline only (online the host sends the picked state to the other players inside the
// game's call: those stay stock).
struct DraPick {
  PPCFunc ray = nullptr, wall_r = nullptr, wall_l = nullptr, roll = nullptr, tpos = nullptr, set2 = nullptr,
          set3 = nullptr;
  bool logged[2] = {};
} g_dpk;
static constexpr uint32_t kFnDraRay = 0x823C37D0, kFnDraWallR = 0x823C2720, kFnDraWallL = 0x823C2468,
                          kFnDraRoll = 0x825C08C8, kFnDraTpos = 0x8224F358, kFnDra2Set = 0x82279FF0,
                          kFnDra3Set = 0x82281D60;
static constexpr uint32_t kDraRayOn = 0x8291D918, kDraRayInit = 0x82931AC0, kDraRayOne = 0x828F5D90,
                          kDraEyeX = 0x821F8AD0, kDraEyeY = 0x821F8ED0;
static constexpr uint32_t kDra2Size = 0xF4C0;   // (its fields up to the pick history +0xF4B4)
static constexpr uint32_t kDraSession = 0x8291D95C;   // (the session object 8243F6D0 reads: 0 offline)
static bool dra_offline(uint8_t* base) { return gok(base, kDraSession, 4) && !ld32(base, kDraSession); }
// The room to the right and left wall as 822808F8 / 82285360 measure it: rays of 2048 px from (x, y - 64) (823C37D0
// on a 48-byte probe: 0, 0, 8 bytes of [82931AC0], the vector [828F5D90] with its signs flipped, 0), then the wall
// cell's edge (823C2720 right / 823C2468 left) from the hit; the distance from the point to it. Only while [8291D918]
// (the stage's collision) is set; nothing hit: 2048.
static void dra_rays(void* ctx, uint8_t* base, uint32_t obj, float* R, float* L) {
  *R = *L = 2048.0f;
  if (!g_dpk.ray || !g_dpk.wall_r || !g_dpk.wall_l || !gok(base, kDraRayOn, 4) || !ld32(base, kDraRayOn) ||
      !gok(base, kDraRayInit, 8) || !gok(base, kDraRayOne, 16) || !gok(base, kDraEyeX, 4) || !gok(base, kDraEyeY, 4))
    return;
  const float px = bcx_ldf(base, obj + 0x58) + bcx_ldf(base, kDraEyeX),
              py = bcx_ldf(base, obj + 0x5C) + bcx_ldf(base, kDraEyeY);
  if (!(std::fabs(px) < 1048576.0f && std::fabs(py) < 1048576.0f)) return;
  const uint32_t ix = (uint32_t)(int32_t)px, iy = (uint32_t)(int32_t)py;
  uint8_t probe[48] = {};
  memcpy(probe + 8, base + kDraRayInit, 8);
  memcpy(probe + 16, base + kDraRayOne, 16);
  for (int i = 0; i < 4; i++) probe[16 + 4 * i] ^= 0x80;   // (big-endian words: the sign bit leads)
  for (int side = 0; side < 2; side++) {
    const uint64_t a[6] = {hodexe::kArgData, ix, iy, (uint32_t)(ix + (side ? -2048 : 2048)), iy, 3};
    uint64_t hit = 0;
    if (!bcx_call_data(ctx, base, g_dpk.ray, a, 6, nullptr, probe, sizeof probe, &hit)) return;
    bcx_ok_drop();
    if (!(hit & 0xFF)) continue;
    float hxf, hyf;
    uint32_t w;
    memcpy(&w, probe + 8, 4), w = _byteswap_ulong(w), memcpy(&hxf, &w, 4);
    memcpy(&w, probe + 12, 4), w = _byteswap_ulong(w), memcpy(&hyf, &w, 4);
    if (!(std::fabs(hxf) < 1048576.0f && std::fabs(hyf) < 1048576.0f)) continue;
    const int32_t hx = (int32_t)hxf, hy = (int32_t)hyf;
    const uint64_t wa[4] = {(uint32_t)hx, (uint32_t)hy, 0, 0};
    uint64_t dx = 0;
    if (!bcx_call(ctx, base, side ? g_dpk.wall_l : g_dpk.wall_r, wa, 4, nullptr, &dx)) return;
    const float qx = (float)(int32_t)((uint32_t)dx + (uint32_t)hx) - px, qy = (float)hy - py;
    (side ? *L : *R) = std::sqrt(qx * qx + qy * qy);
  }
}
// r = the game's random(0, 10000) % 10, as both picks roll it (825C08C8 with [obj+4])
static uint32_t dra_roll(void* ctx, uint8_t* base, uint32_t obj) {
  uint64_t r = 0;
  const uint64_t a[3] = {0, 10000, ld32(base, obj + 4)};
  if (!g_dpk.roll || !bcx_call(ctx, base, g_dpk.roll, a, 3, nullptr, &r)) return 0;
  return (uint32_t)r % 10u;
}
// After the 2nd form's vt+0x6C: its pick made again for the copy's band (drapick.h)
static void dra2_pick(void* ctx, uint8_t* base, uint32_t obj, const drapk::PickSnap& before) {
  if (!drapk::pick_ran(before, base, obj) || !g_dpk.set2 || !gok(base, kDra3One, 4)) return;
  float l, t, r, b;
  if (!copy_room(base, obj, &l, &t, &r, &b)) return;
  const float mc = (l + r) * 0.5f, x = bcx_ldf(base, obj + drapk::kX);
  if (!drapk::pick_redo(x, mc)) return;
  const uint32_t stock = ld32(base, obj + drapk::kState);
  const drapk::Band bd = drapk::band(x, mc);
  float d = 0;
  if (bd == drapk::Band::side && g_dpk.tpos && gok(base, obj + 0xF3F8, 4)) {   // (d: the decision's distance)
    uint8_t tp[16] = {};
    const uint64_t a[2] = {hodexe::kArgData, ld32(base, obj + 0xF3F8)};
    if (bcx_call_data(ctx, base, g_dpk.tpos, a, 2, nullptr, tp, sizeof tp, nullptr)) {
      float tx, ty;
      uint32_t w;
      memcpy(&w, tp, 4), w = _byteswap_ulong(w), memcpy(&tx, &w, 4);
      memcpy(&w, tp + 4, 4), w = _byteswap_ulong(w), memcpy(&ty, &w, 4);
      const float dx = tx - x, dy = ty - bcx_ldf(base, obj + drapk::kY);
      d = std::sqrt(dx * dx + dy * dy);
    }
    bcx_ok_drop();
  }
  auto roll = [&]() { return dra_roll(ctx, base, obj); };
  auto rays = [&](float* R, float* L) { dra_rays(ctx, base, obj, R, L); };
  drapk::pick_undo(base, obj, before);
  const uint32_t raw = drapk::pick_raw(bd, std::fabs(x - mc), bcx_ldf(base, obj + drapk::kFacing), d, roll, rays);
  const uint32_t p = drapk::keep(base, obj, raw, roll);
  const uint64_t a[4] = {obj, p, 0, 0};
  const double one = bcx_ldf(base, kDra3One);
  const bool ok = bcx_call(ctx, base, g_dpk.set2, a, 4, &one, nullptr);
  bcx_ok_drop();
  if (!ok) st32(base, obj + drapk::kState, stock);   // (no stack room: the game's pick stands)
  if (!g_dpk.logged[0]) {
    g_dpk.logged[0] = true;
    logf("bcx: a Dracula copy's 2nd form at x %.0f (room centre %.0f, band %d) picks %u (the game's: %u)%s", x, mc,
         (int)bd, (unsigned)p, (unsigned)stock, ok ? "" : " (no stack room: the game's pick kept)");
  }
}
// Before the 3rd form's think: its brain's mode 1 with the copy's room centre, when that decides otherwise
// (drapick.h); answers the sub-state to put back after the think (or ~0u: nothing done)
static uint32_t dra3_brain(void* ctx, uint8_t* base, uint32_t obj) {
  if (!g_dpk.set3 || !gok(base, kDra3Zero, 4) || !gok(base, kDra3One, 4) || !dra_offline(base)) return ~0u;
  if (!base[obj + drapk::kBrainOn] || ld32(base, obj + drapk::kSub) != 1) return ~0u;   // (cheap tests first)
  float l, t, r, b;
  if (!copy_room(base, obj, &l, &t, &r, &b)) return ~0u;
  const float mc = (l + r) * 0.5f;
  const drapk::BrainPlan p = drapk::brain_plan(base, obj, mc);
  if (!p.run) return ~0u;
  double dt = 0;
  memcpy(&dt, (uint8_t*)ctx + 0x158, 8);   // (the think's f1, which it passes on to its brain)
  auto rays = [&](float* R, float* L) { dra_rays(ctx, base, obj, R, L); };
  bool ok = true;
  auto slide = [&](uint32_t st) {
    const uint64_t a[4] = {obj, st, 0, 0};
    const double one = bcx_ldf(base, kDra3One);
    ok = bcx_call(ctx, base, g_dpk.set3, a, 4, &one, nullptr);
    bcx_ok_drop();
  };
  const uint32_t sub = drapk::brain_run(base, obj, p, (float)dt, bcx_ldf(base, kDra3Zero), rays, slide);
  st32(base, obj + drapk::kSub, drapk::kParked);
  if (!g_dpk.logged[1]) {
    g_dpk.logged[1] = true;
    logf("bcx: a Dracula copy's 3rd form at x %.0f (room centre %.0f): its brain %s (the game's would %s)%s",
         bcx_ldf(base, obj + drapk::kX), mc, p.slide ? "slides" : "stays", p.slide ? "stay" : "slide",
         ok ? "" : " (no stack room for the slide)");
  }
  return sub;
}
// The AI view's record of a Dracula copy (its table has no words, so RoomScope records none): its room and the room's
// centre x, which its pick, brain slide and walks aim at (drapick.h, dra3walk.h)
static void dra_ai_view(uint8_t* base, uint32_t obj, const RoomTable* t) {
#ifdef HOD_FEATURE_BEHAVIOUR
  float l, tp, r, b;
  if (!bhav::armed(GetTickCount64()) || !copy_room(base, obj, &l, &tp, &r, &b)) return;
  bhav::Rec v = {};
  v.obj = obj;
  v.handle = gok(base, obj + hodexe::kHandle, 4) ? ld32(base, obj + hodexe::kHandle) : 0;
  strncpy(v.who, t->who, sizeof v.who - 1);
  v.x = bcx_ldf(base, obj + 0x58), v.y = bcx_ldf(base, obj + 0x5C);
  v.has_room = 1, v.room[0] = l, v.room[1] = tp, v.room[2] = r, v.room[3] = b;
  v.has_stock = 1, v.stock[0] = t->l, v.stock[1] = t->t, v.stock[2] = t->r, v.stock[3] = t->b;
  bhav::add(v, "CENTRE", 3, (l + r) * 0.5f, tp, (l + r) * 0.5f, b);
  bhav::record(bh::g_frame_no.load(std::memory_order_relaxed), v);
#else
  (void)base, (void)obj, (void)t;
#endif
}
static void dra_form_call(int f, int k, void* ctx, uint8_t* base) {
  const uint32_t obj = (uint32_t)reg(ctx, 3);
  const bool walk = kDraForms[f].walk && gok(base, obj, kDra3Size);
  const dra3w::Snap before = walk ? dra3w::snap(base, obj) : dra3w::Snap{};
  const bool pick = kDraForms[f].pick && k == 0 && gok(base, obj, kDra2Size) && dra_offline(base);
  const drapk::PickSnap pb = pick ? drapk::pick_snap(base, obj) : drapk::PickSnap{};
  const uint32_t sub = walk && k == 1 ? dra3_brain(ctx, base, obj) : ~0u;
  {
    RoomScope s(base, obj, kDraForms[f].t);
    g_dra.o[f][k](ctx, base);
  }
  if (sub != ~0u && gok(base, obj, kDra3Size) && ld32(base, obj + drapk::kSub) == drapk::kParked)
    st32(base, obj + drapk::kSub, sub);
  if (pick && gok(base, obj, kDra2Size)) dra2_pick(ctx, base, obj, pb);
  if (walk) dra3_walk(ctx, base, obj, k == 1, before);
  dra_ai_view(base, obj, kDraForms[f].t);
}
static void dra2_vt6c(void* ctx, uint8_t* base) { dra_form_call(0, 0, ctx, base); }
static void dra3_vt6c(void* ctx, uint8_t* base) { dra_form_call(1, 0, ctx, base); }
static void dra3_think(void* ctx, uint8_t* base) { dra_form_call(1, 1, ctx, base); }

// Gergoth copies' move decision. His per-frame decision 82298E38 (modes 0-3: the mode-0 attack gate and mode 3's walk
// end read 821DCFE0/E4) and through it the attack chooser 82299608 run from his vt+0x6C, 8228F3B8 (bl at 8228FACC),
// NOT from his think (vt+0x70, 8228FE90, which reaches the other two readers 82295D68 / 82297470) [code, 2026-12-06].
// A RoomScope around the think alone left the stock 3280/3360 in place when the gate read them: three live runs saw no
// mode 2. Our copy of his vtable runs vt+0x6C inside a RoomScope too; `decide` (the window follows his body x) when this
// call can reach the gate: mode 0, the pause +0xF3C8 running (which forces mode 0), or mode 3 in state 14 (ends at once).
struct FafniVt6c { uint32_t th = 0; PPCFunc o = nullptr; bool logged = false; } g_fv6c;
static constexpr uint32_t kFafniVt6c = 0x8228F3B8;   // the stock vt+0x6C (calls 82298E38)
static void fafni_vt6c(void* ctx, uint8_t* base) {
  const uint32_t obj = (uint32_t)reg(ctx, 3);
  bool decide = false;
  if (gok(base, obj + 0xF3A4, 0x28)) {
    const uint32_t st = ld32(base, obj + 0xF3A4), mode = ld32(base, obj + 0xF3B0);
    const float pause = bcx_ldf(base, obj + 0xF3C8);
    decide = mode == 0 || pause > 0.0f || (mode == 3 && st == 14);
  }
  RoomScope s(base, obj, &g_rt_fafni, decide);
  if (!g_fv6c.logged) {
    g_fv6c.logged = true;
    logf("bcx: a Gergoth copy's decision (vt+0x6C %08X -> 82298E38) runs in its room too", (unsigned)kFafniVt6c);
  }
  g_fv6c.o(ctx, base);
}
// Menace copies: his target pick (vt+0x6C) and floor flag update (vt+0x1C) run in the copy's room too; without them the
// target clamp, the ledge rects and +0xF762/+0xF763 stay stock and he walks out of his room (BRC-M run 4)
struct LastVt { uint32_t th = 0; PPCFunc o = nullptr; bool logged = false; };
static LastVt g_lv6c, g_lv1c;
static constexpr uint32_t kLastVt6c = 0x8229EBA8, kLastVt1c = 0x8229E898;
// (the session object 8243F6D0 reads first: 0, and it answers 0 without a call: an offline game)
static constexpr uint32_t kSessionObj = 0x8291D95C;
static constexpr uint32_t kLastClampLo = 0x821DC928, kLastClampHi = 0x821DC7D0;   // (1050, 2650: kLastW words)
static constexpr float kOpen = 3.0e38f;   // (no clamp: every finite x is inside)
// vt+0x6C, offline (8229EBA8 at 8229F03C; reached while +0xF3F8 is set, else it makes that object and returns): target
// (+0xF414, +0xF418) = 822AB0C0(), ledge flag +0xF763 = the target inside (550,1250)-(900,1800) (822ABC00: inclusive
// edges), then tx clamped to 1050..2650. 550, 1250 and 900 are exe-wide literals: the clamp words are opened for the
// call (its only readers there [code, the vt+0x6C closure]), and flag and clamp are done again here on the unclamped
// target with the copy's values. Online (a session object) the pick's player loop makes the flag itself: the copy's
// four rects are published for the call, for the hub hook on the rect test 822ABC00 (lastrects.h).
static bool g_lr_logged;
static void last_vt6c(void* ctx, uint8_t* base) {
  const uint32_t obj = (uint32_t)reg(ctx, 3);
  RoomScope s(base, obj, &g_rt_last);
  const bool session = gok(base, kSessionObj, 4) && ld32(base, kSessionObj);
  const bool fix = s.mapped && gok(base, kSessionObj, 4) && !session && gok(base, obj + 0xF3F8, 4) &&
                   ld32(base, obj + 0xF3F8) && gok(base, obj + 0xF414, 8) && gok(base, obj + 0xF763, 1, 1) &&
                   s.put(kLastClampLo, -kOpen, 1050) && s.put(kLastClampHi, kOpen, 2650);
  const uint32_t hits = lastr::g_hits.load();
  const int slot = s.mapped && session ? lastr::publish(obj, [&](float v, char a) { return s.map(v, a, a == 'x' ? 'L' : 'B'); }) : -1;
  g_lv6c.o(ctx, base);
  lastr::clear(slot);
  if (slot >= 0 && !g_lr_logged && lastr::g_hits.load() != hits) {
    g_lr_logged = true;
    logf("bcx: a Menace copy's online target rects follow its room (ledge %.0f,%.0f-%.0f,%.0f)", s.map(550, 'x', 'L'),
         s.map(1250, 'y', 'B'), s.map(900, 'x', 'L'), s.map(1800, 'y', 'B'));
  }
  if (!fix) return;
  const float tx = bcx_ldf(base, obj + 0xF414), ty = bcx_ldf(base, obj + 0xF418);
  base[obj + 0xF763] = tx >= s.map(550, 'x', 'L') && tx <= s.map(900, 'x', 'L') && ty >= s.map(1250, 'y', 'B') &&
                       ty <= s.map(1800, 'y', 'B');
  const float lo = s.map(1050, 'x', 'L'), hi = s.map(2650, 'x', 'L');
  if (tx < lo) bcx_stf(base, obj + 0xF414, lo);
  else if (tx > hi) bcx_stf(base, obj + 0xF414, hi);
  if (!g_lv6c.logged) {
    g_lv6c.logged = true;
    logf("bcx: a Menace copy's target (%.0f, %.0f): ledge flag %d, clamp %.0f-%.0f (its room's)", tx, ty,
         (int)base[obj + 0xF763], lo, hi);
  }
}
// vt+0x1C (8229E898): when +0x116 is set and the object at +0xF3F8 has +8 == 3, floor flag +0xF762 = the target inside
// (570,1800)-(2930,2000). 2000 is an exe-wide literal: the flag is made again here with the copy's values. (The game
// skips the update while 82242798 answers true; the flag is still refreshed then, to what the next update writes.)
static void last_vt1c(void* ctx, uint8_t* base) {
  const uint32_t obj = (uint32_t)reg(ctx, 3);
  RoomScope s(base, obj, &g_rt_last);
  g_lv1c.o(ctx, base);
  if (!s.room || g_rt_last.ok <= 0 || !gok(base, obj + 0x116, 1, 1) || !base[obj + 0x116] || !gok(base, obj + 0xF3F8, 4) ||
      !gok(base, obj + 0xF414, 8) || !gok(base, obj + 0xF762, 1, 1))
    return;
  const uint32_t p = ld32(base, obj + 0xF3F8);
  if (!p || !gok(base, p + 8, 4) || ld32(base, p + 8) != 3) return;
  const float tx = bcx_ldf(base, obj + 0xF414), ty = bcx_ldf(base, obj + 0xF418);
  base[obj + 0xF762] = tx >= s.map(570, 'x', 'L') && tx <= s.map(2930, 'x', 'L') && ty >= s.map(1800, 'y', 'B') &&
                       ty <= s.map(2000, 'y', 'B');
  if (!g_lv1c.logged) {
    g_lv1c.logged = true;
    logf("bcx: a Menace copy's floor flag %d (target %.0f, %.0f; its room's floor rect)", (int)base[obj + 0xF762], tx, ty);
  }
}
// Brauner copies' intro gate (8226B0B0, think state +0xF3A4 == 0, intro step +0xF3A8 == 2): once [[obj+264]+0]'s vt+8
// answers 0 (low 16 bits) and the point at obj+96 stands inside (3169,464)-(3808,624), the step goes to 3, 82599F08(0)
// runs when [8291D9D0] is set, then 82224210(5, 0) starts the fight. 3169, 464 and 624 are exe-wide literals, so his
// code tests the stock rect; when that step stayed at 2, it is run again here with the copy's rect, as his code runs it.
struct BrauGate { PPCFunc bgm = nullptr, start = nullptr; bool logged = false; } g_bg;
static constexpr uint32_t kBrauBgmFlag = 0x8291D9D0, kFnBrauBgm = 0x82599F08, kFnBrauStart = 0x82224210;
static bool brau_gate_armed(uint8_t* base, uint32_t obj) {
  return gok(base, obj + 0xF3A4, 8) && ld32(base, obj + 0xF3A4) == 0 && ld32(base, obj + 0xF3A8) == 2;
}
static void brau_gate(void* ctx, uint8_t* base, uint32_t obj, const RoomScope& s) {
  if (!s.room || g_rt_brau.ok <= 0 || !g_bg.start || !brau_gate_armed(base, obj) || !gok(base, obj + 96, 8) ||
      !gok(base, obj + 264, 4))
    return;
  const float px = bcx_ldf(base, obj + 96), py = bcx_ldf(base, obj + 100);
  if (!(px >= s.map(3169, 'x', 'L') && px <= s.map(3808, 'x', 'L') && py >= s.map(464, 'y', 'B') &&
        py <= s.map(624, 'y', 'B')))
    return;
  const uint32_t holder = ld32(base, obj + 264);
  if (!holder || !gok(base, holder, 4)) return;
  const uint32_t o = ld32(base, holder);
  if (!o || !gok(base, o, 4) || !gok(base, ld32(base, o) + 8, 4)) return;
  const PPCFunc done = g_get(g_disp, ld32(base, ld32(base, o) + 8));
  uint64_t a1[1] = {o}, r = 1;
  if (!done || !bcx_call(ctx, base, done, a1, 1, nullptr, &r) || (r & 0xFFFF)) return;
  bcx_ok_drop();
  if (!brau_gate_armed(base, obj)) return;
  st32(base, obj + 0xF3A8, 3);
  if (gok(base, kBrauBgmFlag, 4) && ld32(base, kBrauBgmFlag) && g_bg.bgm) {
    uint64_t a0[1] = {0};
    bcx_call(ctx, base, g_bg.bgm, a0, 1, nullptr, nullptr);
  }
  uint64_t a2[2] = {5, 0};
  const bool ok = bcx_call(ctx, base, g_bg.start, a2, 2, nullptr, nullptr);
  bcx_ok_drop();
  if (!g_bg.logged) {
    g_bg.logged = true;
    logf("bcx: a Brauner copy's intro point (%.0f, %.0f) is inside its room's rect: his fight starts%s", px, py,
         ok ? "" : " (the start call found no stack room)");
  }
}
// Brauner copies' draw (vt+0x24 82269628: his paintings at 8291F514/18) and update (vt+0x6C 82269CC0: a clamp to
// 8291F51C +- 639 * 0.35, his children) run in the copy's room too: the engine calls them apart from his think, and with
// the stock centres his paintings stay at the stock place (B-proxy-brauner-copy-leaves-room)
struct BrauVt { uint32_t th = 0; PPCFunc o = nullptr; bool logged = false; };
static BrauVt g_bv24, g_bv6c;
static constexpr uint32_t kBrauVt24 = 0x82269628, kBrauVt6c = 0x82269CC0;
static void brau_vt_call(BrauVt& v, const char* what, void* ctx, uint8_t* base) {
  RoomScope s(base, (uint32_t)reg(ctx, 3), &g_rt_brau);
  if (!v.logged && s.mapped) {
    v.logged = true;
    logf("bcx: a Brauner copy's %s runs in its room too (centre x %.1f)", what, bcx_ldf(base, 0x8291F51C));
  }
  v.o(ctx, base);
}
static void brau_vt24(void* ctx, uint8_t* base) { brau_vt_call(g_bv24, "draw (vt+0x24)", ctx, base); }
static void brau_vt6c(void* ctx, uint8_t* base) { brau_vt_call(g_bv6c, "update (vt+0x6C)", ctx, base); }
// The forms' handles (+0xF3B8..+0xF3C0: each form's own +4, 8225D300) are object-table handles, resolved as the
// controller's update does it inline (8225DB38..8225DB84): entry = table + (h & 0xFFFF) * 16 with the table at
// *(*(0x8291D9F0) + 0xAC); entry +0 == h: the object is entry +4. (Not 82232BA0: that resolves another registry,
// *(0x8291D8F0)'s map, and found none of them: the 10:11 and 10:20 runs, B-proxy-dra2-pick-unhooked.) [code, 2026-12-08]
static constexpr uint32_t kObjTableRoot = 0x8291D9F0;
static uint32_t dra_handle_obj(uint8_t* base, uint32_t h) {
  if (!gok(base, kObjTableRoot, 4)) return 0;
  const uint32_t g = ld32(base, kObjTableRoot);
  if (!g || !gok(base, g + 0xAC, 4)) return 0;
  const uint32_t tab = ld32(base, g + 0xAC);
  const uint32_t e = tab + ((h << 4) & 0x000FFFF0u);
  if (!tab || !gok(base, e, 8) || ld32(base, e) != h) return 0;
  return ld32(base, e + 4);
}
static void dra_forms_adopt(void* ctx, uint8_t* base, uint32_t ctl) {
  (void)ctx;
  static const uint32_t kHandle[2] = {0xF3BC, 0xF3C0};
  for (int f = 0; f < 2; f++) {
    if (!g_dra.copy[f] || !gok(base, ctl + kHandle[f], 4)) continue;
    const uint32_t h = ld32(base, ctl + kHandle[f]);
    if (h == 0xFFFFFFFFu || !h) continue;
    // (a handle already given our vtable is skipped; a handle names one object's life, so a new form gets a new handle
    // and is looked up)
    bool done = false;
    for (uint32_t d : g_dra.done) done = done || d == h;
    if (done) continue;
    const uint32_t form = dra_handle_obj(base, h);
    if (!form || !gok(base, form, 4)) continue;
    if (ld32(base, form) == g_dra.copy[f]) {   // (already ours)
      g_dra.done[g_dra.next++ % std::size(g_dra.done)] = h;
      continue;
    }
    if (ld32(base, form) != kDraForms[f].vt) continue;   // (not that form)
    st32(base, form, g_dra.copy[f]);
    g_dra.done[g_dra.next++ % std::size(g_dra.done)] = h;
    if (!g_dra.logged_swap[f]) {
      g_dra.logged_swap[f] = true;
      logf("bcx: a Dracula copy's %s form %08X runs in its own room (vtable %08X)", f ? "3rd" : "2nd", (unsigned)form,
           (unsigned)g_dra.copy[f]);
    }
  }
}
// Dracula's controller never thinks: its vt+0x10 is its own start (8225D988), not the base activation 82240CB0 that sets
// "active" +0x116, and the think dispatcher 822417E0 (vt+0x1C) returns at once while +0x116 is 0 (0x822417F4), so its
// vt+0x70 never runs [code, 2026-12-08]. Its update vt+0x14 (8225DAE8: the phase changes, x1dr00.md) runs every frame,
// so a copy's forms are adopted after it (B-proxy-dra2-pick-unhooked: before, from the think, they never were).
struct DraCtl { uint32_t th = 0; PPCFunc o = nullptr; bool logged = false; } g_dctl;
static constexpr uint32_t kDraCtlVt14 = 0x8225DAE8;
static void dra_ctl_vt14(void* ctx, uint8_t* base) {
  const uint32_t obj = (uint32_t)reg(ctx, 3);
  g_dctl.o(ctx, base);
  if (!g_dctl.logged) {
    g_dctl.logged = true;
    logf("bcx: a Dracula copy's controller %08X updates through our vtable: its forms are adopted there", (unsigned)obj);
  }
  dra_forms_adopt(ctx, base, obj);
}

// Menace copies' edge bands (lastband.h; T-proxy-menace-edge-bands), offline: when the copy's band differs from the
// one his decision would work out, his think's state-0 decision is parked (step kPark) and run here after the think
// with his body points in the stock room's frame and his table's three band words at their stock values.
struct LastBand { PPCFunc decide = nullptr; bool logged = false; } g_lb;
static constexpr uint32_t kFnLastDecide = 0x822A67D0;
static constexpr uint32_t kLastBandW[3] = {0x821DC928, 0x821DC7D0, 0x821DC7CC};   // (1050, 2650, 2350: kLastW)
static constexpr float kLastBandV[3] = {1050, 2650, 2350};
static bool last_band_park(uint8_t* base, uint32_t obj, const RoomScope& s) {
  using namespace lastb;
  if (s.tab != &g_rt_last || !s.mapped || !g_lb.decide || !dra_offline(base) || !gok(base, obj + kState, 8) ||
      !gok(base, obj + kL, 12) || ld32(base, obj + kState) != 0 || ld32(base, obj + kStep) != 1)
    return false;
  if (!differs(bcx_ldf(base, obj + kL), bcx_ldf(base, obj + kR), s.xl - s.kl)) return false;
  st32(base, obj + kStep, kPark);
  return true;
}
static void last_band_run(void* ctx, uint8_t* base, uint32_t obj, RoomScope& s) {
  using namespace lastb;
  if (!gok(base, obj + kState, 8) || ld32(base, obj + kState) != 0 || ld32(base, obj + kStep) != kPark) return;
  st32(base, obj + kStep, 1);   // (the think left the parked step: put back, then the case's own test)
  const uint32_t anim = gok(base, obj + kAnim, 4) ? ld32(base, obj + kAnim) : 0;
  if (!anim || !gok(base, anim + 72, 4) || !(ld32(base, anim + 72) & 4) || !gok(base, obj + kL, 12)) return;
  const float shift = s.xl - s.kl, l = bcx_ldf(base, obj + kL), r = bcx_ldf(base, obj + kR);
  const uint32_t lw = ld32(base, obj + kL), rw = ld32(base, obj + kR);
  bool stock = s.mapped;
  for (int i = 0; i < 3; i++) stock = stock && s.put(kLastBandW[i], kLastBandV[i], kLastBandV[i]);
  if (stock) {
    bcx_stf(base, obj + kL, l - shift);
    bcx_stf(base, obj + kR, r - shift);
  }
  const uint64_t a[1] = {obj};
  const bool ok = bcx_call(ctx, base, g_lb.decide, a, 1, nullptr, nullptr);
  bcx_ok_drop();
  if (stock && gok(base, obj + kL, 12)) {
    st32(base, obj + kL, lw);
    st32(base, obj + kR, rw);
  }
  for (int i = 0; i < 3 && s.mapped; i++) s.put(kLastBandW[i], s.map(kLastBandV[i], 'x', 'L'), kLastBandV[i]);
  if (!g_lb.logged) {
    g_lb.logged = true;
    logf("bcx: a Menace copy's edge band (body x %.0f-%.0f, room shift %.0f): %u, not the game's %u%s", l, r, shift,
         gok(base, obj + kBand, 4) ? (unsigned)ld32(base, obj + kBand) : 99u, band(l, r, game(shift)),
         !ok ? " (no stack room: decided next frame)" : stock ? "" : " (its words could not be set: game's band)");
  }
}

static void bcx_think_in(int c, void* ctx, uint8_t* base, uint32_t obj);
static void bcx_think(int c, void* ctx, uint8_t* base) {
  const uint32_t obj = (uint32_t)reg(ctx, 3);
  RoomScope room_x(base, obj, room_table_of(c));   // (Gergoth, Menace, Brauner copies: their stock room values follow their own room)
  const bool brau = room_x.tab == &g_rt_brau && brau_gate_armed(base, obj);   // (his intro gate this call: brau_gate)
  const bool lpark = last_band_park(base, obj, room_x);   // (Menace copies' edge bands: lastband.h)
  bcx_think_in(c, ctx, base, obj);
  if (lpark) last_band_run(ctx, base, obj, room_x);
  if (room_x.tab == &g_rt_brau) {   // (live check aid, B-proxy-brauner-copy-leaves-room: every 240th think, 24 lines)
    static volatile LONG n_think = 0, n_logged = 0;
    const LONG k = InterlockedIncrement(&n_think);
    // (+ his flight target +0xF52C (set by 8226AD30 from a perch 8291F54C / 8291F554) and the smoothed point +0xF4DC)
    if ((k == 1 || k % 240 == 0) && gok(base, obj + 0xF3A8, 4) && gok(base, obj + 0xF4DC, 8) &&
        gok(base, obj + 0xF52C, 8) && InterlockedIncrement(&n_logged) <= 24)
      logf("bcx: Brauner copy %08X think %ld: at (%.1f, %.1f) state %u step %u, room %d mapped %d, centre (%.1f, %.1f), "
           "perches %.1f / %.1f, target (%.1f, %.1f), path point (%.1f, %.1f)",
           (unsigned)obj, (long)k, bcx_ldf(base, obj + 0x58), bcx_ldf(base, obj + 0x5C), ld32(base, obj + 0xF3A4),
           ld32(base, obj + 0xF3A8), (int)room_x.room, (int)room_x.mapped, bcx_ldf(base, 0x8291F51C),
           bcx_ldf(base, 0x8291F520), bcx_ldf(base, 0x8291F54C), bcx_ldf(base, 0x8291F554), bcx_ldf(base, obj + 0xF52C),
           bcx_ldf(base, obj + 0xF530), bcx_ldf(base, obj + 0xF4DC), bcx_ldf(base, obj + 0xF4E0));
  }
  room_x.end();   // (the gate's game calls run with the stock values and without the lock)
  if (brau) brau_gate(ctx, base, obj, room_x);
}
template <int C> static void bcx_factory_t(void* ctx, uint8_t* base) { bcx_factory(C, ctx, base); }
template <int C> static void bcx_think_t(void* ctx, uint8_t* base) { bcx_think(C, ctx, base); }
template <int C> static void bcx_vt8_t(void* ctx, uint8_t* base) { bcx_vt8(C, ctx, base); }
template <size_t... I> static constexpr std::array<PPCFunc, sizeof...(I)> bcx_table(int role, std::index_sequence<I...>) {
  return role == 0 ? std::array<PPCFunc, sizeof...(I)>{&bcx_factory_t<(int)I>...}
       : role == 1 ? std::array<PPCFunc, sizeof...(I)>{&bcx_think_t<(int)I>...}
                   : std::array<PPCFunc, sizeof...(I)>{&bcx_vt8_t<(int)I>...};
}
static const std::array<PPCFunc, kNumBase> kBcxFactory = bcx_table(0, std::make_index_sequence<kNumBase>{});
static const std::array<PPCFunc, kNumBase> kBcxThink = bcx_table(1, std::make_index_sequence<kNumBase>{});
static const std::array<PPCFunc, kNumBase> kBcxVt8 = bcx_table(2, std::make_index_sequence<kNumBase>{});

using AllocThunkFn = uint32_t (*)(void* disp, PPCFunc fn, uint32_t caller);

// at boot (install_hooks, before any guest thread): the thunks and the exe functions the wrappers call
static void bcx_boot(AllocThunkFn alloc) {
  // (only for a game start that has such clones: the tools write the file before the game starts, and remove it when
  // none is installed; a start without it runs none of this)
  if (GetFileAttributesW((std::wstring(g_dir) + L"hodmods\\baseclones.txt").c_str()) == INVALID_FILE_ATTRIBUTES) {
    logf("bcx: no hodmods\\baseclones.txt at start: base clones are data only this session");
    return;
  }
  if (!alloc) {
    logf("bcx: the runtime lacks FunctionDispatcher::AllocateThunk: base clones are data only");
    return;
  }
  std::vector<PPCFunc> fns;
  for (int c = 0; c < kNumBase; c++) {
    fns.push_back(kBcxFactory[c]);
    fns.push_back(kBcxThink[c]);
    fns.push_back(kBcxVt8[c]);
  }
  for (size_t i = 0; i < fns.size(); i++)
    for (size_t j = i + 1; j < fns.size(); j++)
      if (fns[i] == fns[j]) {   // (the linker folded two: one thunk would serve two roles)
        logf("bcx: two wrappers share one function: base clones are data only");
        return;
      }
  for (int c = 0; c < kNumBase; c++) {
    g_bcx.o_factory[c] = g_get(g_disp, kBaseClasses[c].factory);
    if (!g_bcx.o_factory[c]) {
      logf("bcx: %s's factory is not a function here: base clones are data only", kBaseClasses[c].name);
      return;
    }
  }
  std::vector<uint32_t> seen;
  for (int c = 0; c < kNumBase; c++) {
    uint32_t a = alloc(g_disp, kBcxFactory[c], 0), b = alloc(g_disp, kBcxThink[c], 0), d = alloc(g_disp, kBcxVt8[c], 0);
    for (uint32_t t : {a, b, d}) {
      bool dup = false;
      for (uint32_t s : seen) dup = dup || s == t;
      // (a guest address the exe can reach: nonzero, 4-aligned, distinct, and the dispatcher answers it with ours)
      if (!t || (t & 3) || dup) {
        logf("bcx: thunk %08X refused (%s): base clones are data only", (unsigned)t, kBaseClasses[c].name);
        return;
      }
      seen.push_back(t);
    }
    if (g_get(g_disp, a) != kBcxFactory[c] || g_get(g_disp, b) != kBcxThink[c] || g_get(g_disp, d) != kBcxVt8[c]) {
      logf("bcx: the dispatcher does not answer the thunks of %s with ours: base clones are data only", kBaseClasses[c].name);
      return;
    }
    g_bcx.th_factory[c] = a;
    g_bcx.th_think[c] = b;
    g_bcx.th_vt8[c] = d;
  }
  // Dracula copies' later forms (dra_forms_adopt): three more thunks; without them the forms keep the stock vtables
  {
    const PPCFunc want[3] = {&dra2_vt6c, &dra3_vt6c, &dra3_think};
    uint32_t t3[3] = {};
    bool ok = want[0] != want[1] && want[1] != want[2] && want[0] != want[2];
    for (PPCFunc fn : fns) ok = ok && fn != want[0] && fn != want[1] && fn != want[2];
    for (int i = 0; ok && i < 3; i++) {
      t3[i] = alloc(g_disp, want[i], 0);
      bool dup = false;
      for (uint32_t s : seen) dup = dup || s == t3[i];
      ok = t3[i] && !(t3[i] & 3) && !dup && g_get(g_disp, t3[i]) == want[i];
      seen.push_back(t3[i]);
    }
    if (ok) {
      g_dra.th[0][0] = t3[0];
      g_dra.th[1][0] = t3[1];
      g_dra.th[1][1] = t3[2];
    } else {
      logf("bcx: the Dracula form thunks were refused: a Dracula copy's later forms use the stock room values");
    }
  }
  // Gergoth copies' vt+0x6C (fafni_vt6c): one more thunk; without it their decision reads the stock attack window
  {
    const PPCFunc want = &fafni_vt6c;
    bool ok = want != &dra2_vt6c && want != &dra3_vt6c && want != &dra3_think;
    for (PPCFunc fn : fns) ok = ok && fn != want;
    uint32_t t = ok ? alloc(g_disp, want, 0) : 0;
    for (uint32_t s : seen) ok = ok && s != t;
    ok = ok && t && !(t & 3) && g_get(g_disp, t) == want;
    if (ok) {
      seen.push_back(t);
      g_fv6c.th = t;
    } else {
      logf("bcx: the Gergoth decision thunk was refused: Gergoth copies away from Chapter 1's tower never attack");
    }
  }
  // Menace copies' vt+0x6C and vt+0x1C (last_vt6c, last_vt1c): two more thunks
  for (int w = 0; w < 2; w++) {
    const PPCFunc want = w ? &last_vt1c : &last_vt6c;
    bool ok = want != &fafni_vt6c && want != &dra2_vt6c && want != &dra3_vt6c && want != &dra3_think;
    for (PPCFunc fn : fns) ok = ok && fn != want;
    if (w) ok = ok && want != &last_vt6c;
    uint32_t t = ok ? alloc(g_disp, want, 0) : 0;
    for (uint32_t sn : seen) ok = ok && sn != t;
    ok = ok && t && !(t & 3) && g_get(g_disp, t) == want;
    if (ok) {
      seen.push_back(t);
      (w ? g_lv1c : g_lv6c).th = t;
    } else {
      logf("bcx: a Menace thunk (%s) was refused: Menace copies away from room 16 keep the stock target clamp",
           w ? "vt+0x1C" : "vt+0x6C");
    }
  }
  // Brauner copies' vt+0x24 and vt+0x6C (brau_vt24, brau_vt6c): two more thunks
  for (int w = 0; w < 2; w++) {
    const PPCFunc want = w ? &brau_vt6c : &brau_vt24;
    bool ok = want != &fafni_vt6c && want != &last_vt6c && want != &last_vt1c && want != &dra2_vt6c &&
              want != &dra3_vt6c && want != &dra3_think;
    for (PPCFunc fn : fns) ok = ok && fn != want;
    if (w) ok = ok && want != &brau_vt24;
    uint32_t t = ok ? alloc(g_disp, want, 0) : 0;
    for (uint32_t sn : seen) ok = ok && sn != t;
    ok = ok && t && !(t & 3) && g_get(g_disp, t) == want;
    if (ok) {
      seen.push_back(t);
      (w ? g_bv6c : g_bv24).th = t;
    } else {
      logf("bcx: a Brauner thunk (%s) was refused: Brauner copies there use his stock arena centre",
           w ? "vt+0x6C" : "vt+0x24");
    }
  }
  // Dracula copies' controller update vt+0x14 (dra_ctl_vt14): one more thunk; without it the forms keep the stock vtables
  {
    const PPCFunc want = &dra_ctl_vt14;
    bool ok = want != &fafni_vt6c && want != &last_vt6c && want != &last_vt1c && want != &brau_vt24 &&
              want != &brau_vt6c && want != &dra2_vt6c && want != &dra3_vt6c && want != &dra3_think;
    for (PPCFunc fn : fns) ok = ok && fn != want;
    uint32_t t = ok ? alloc(g_disp, want, 0) : 0;
    for (uint32_t sn : seen) ok = ok && sn != t;
    ok = ok && t && !(t & 3) && g_get(g_disp, t) == want;
    if (ok) {
      seen.push_back(t);
      g_dctl.th = t;
    } else {
      logf("bcx: the Dracula controller thunk was refused: a Dracula copy's later forms use the stock room values");
    }
  }
  bcx_resolve_fns();   // (the exe functions bcx.h's code calls: bcx_resolve_fns)
  g_bg.bgm = g_get(g_disp, kFnBrauBgm);       // (Brauner copies' intro gate: brau_gate)
  g_bg.start = g_get(g_disp, kFnBrauStart);
  g_d3w.walk = g_get(g_disp, kFnDra3Walk);    // (Dracula copies' 3rd form: dra3_walk)
  g_d3w.hard = g_get(g_disp, kFnDra3Hard);
  g_dpk.ray = g_get(g_disp, kFnDraRay);       // (Dracula copies' 2nd-form pick and 3rd-form brain: drapick.h)
  g_dpk.wall_r = g_get(g_disp, kFnDraWallR);
  g_dpk.wall_l = g_get(g_disp, kFnDraWallL);
  g_dpk.roll = g_get(g_disp, kFnDraRoll);
  g_dpk.tpos = g_get(g_disp, kFnDraTpos);
  g_dpk.set2 = g_get(g_disp, kFnDra2Set);
  g_dpk.set3 = g_get(g_disp, kFnDra3Set);
  g_lb.decide = g_get(g_disp, kFnLastDecide);   // (Menace copies' edge bands: lastband.h)
  if (!g_bcx.alloc) {
    logf("bcx: the game's allocator is missing: base clones are data only");
    return;
  }
  g_bcx.thunks = true;
  logf("bcx: %d thunks made (%08X..%08X)", kNumBase * 3, (unsigned)g_bcx.th_factory[0], (unsigned)g_bcx.th_vt8[kNumBase - 1]);
}

// at the first ready stage (H5): the heap block and the copies of the classes that pass class_ok
static void bcx_make_copies(void* ctx, uint8_t* base, uint32_t head) {
  if (g_bcx.tried || !g_bcx.thunks || g_bcx.off) return;
  g_bcx.tried = true;
  bcx_first_checks(base);   // (bcx.h: the code checks of the exe functions bcx's code calls)
  // each class's slot count (live), then one block for all copies
  uint32_t slots[kNumBase] = {}, total = 0;
  for (int c = 0; c < kNumBase; c++) {
    const BaseClass& k = kBaseClasses[c];
    if (!class_ok(base, c, head)) continue;
    uint32_t n = 0;
    while (n < kVtMax && gok(base, k.vtable + 4 * n, 4)) {
      uint32_t w = ld32(base, k.vtable + 4 * n);
      if (w < kCodeLo || w >= kCodeHi) break;
      n++;
    }
    if (n < kVtSlots || n >= kVtMax) {
      logf("bcx: class %s: its vtable has %u code slots (not 44..%u): data only", k.name, (unsigned)n, (unsigned)kVtMax - 1);
      continue;
    }
    slots[c] = n;
    total += 4 * n;
  }
  // (Dracula copies' 2nd and 3rd forms: their vtables copied too, when the controller's class was and the thunks were made)
  int dra_c = -1;
  for (int c = 0; c < kNumBase; c++)
    if (!strcmp(kBaseClasses[c].name, "x1dr00")) dra_c = c;
  for (int f = 0; f < 2; f++) {
    g_dra.slots[f] = 0;
    if (dra_c < 0 || !slots[dra_c] || !g_dra.th[f][0]) continue;
    if (!drapk::form_hooked(kDraForms[f].t->n, kDraForms[f].walk, kDraForms[f].pick)) {   // (nothing to map or redo)
      logf("bcx: Dracula's %s form: its room words are exe-wide literals: its copies keep the stock room values",
           f ? "3rd" : "2nd");
      continue;
    }
    uint32_t n = 0, vt = kDraForms[f].vt;
    while (n < kVtMax && gok(base, vt + 4 * n, 4)) {
      uint32_t w = ld32(base, vt + 4 * n);
      if (w < kCodeLo || w >= kCodeHi) break;
      n++;
    }
    if (n * 4 <= 0x70 || n >= kVtMax) {
      logf("bcx: Dracula's %s form's vtable has %u code slots: its copies use the stock room values", f ? "3rd" : "2nd", (unsigned)n);
      continue;
    }
    g_dra.slots[f] = n;
    total += 4 * n;
  }
  uint32_t heap = gok(base, kHeapHolder, 0x30) ? ld32(base, kHeapHolder + 0x2C) : 0;
  uint64_t a[3] = {heap, total, 0}, r = 0;
  if (!total || !heap || !bcx_call(ctx, base, g_bcx.alloc, a, 3, nullptr, &r) || !r || !gok(base, (uint32_t)r, total)) {
    g_bcx.off = true;
    logf("bcx: no guest block for the vtable copies: base clones are data only");
    return;
  }
  g_bcx.block = (uint32_t)r;
  int made = 0;
  uint32_t at = g_bcx.block;
  for (int c = 0; c < kNumBase; c++) {
    const BaseClass& k = kBaseClasses[c];
    if (!slots[c]) continue;
    uint32_t cp = at, bytes = 4 * slots[c];
    at += bytes;
    uint32_t live_vt8 = ld32(base, k.vtable + 8), live_think = ld32(base, k.vtable + 112);
    PPCFunc ov8 = g_get(g_disp, live_vt8), oth = g_get(g_disp, live_think);
    if (!ov8 || !oth) {
      logf("bcx: class %s: its think or first update is not a function here: data only", k.name);
      continue;
    }
    memcpy(base + cp, base + k.vtable, bytes);   // (read only from the original)
    st32(base, cp + 8, g_bcx.th_vt8[c]);
    st32(base, cp + 112, g_bcx.th_think[c]);
    g_bcx.o_vt8[c] = ov8;
    g_bcx.o_think[c] = oth;
    if (!strcmp(k.name, "fafni") && g_fv6c.th) {   // (Gergoth: his decision at vt+0x6C in his room too, fafni_vt6c)
      const uint32_t live6c = ld32(base, k.vtable + 0x6C);
      const PPCFunc o6 = live6c == kFafniVt6c ? g_get(g_disp, live6c) : nullptr;
      if (o6 && slots[c] * 4 > 0x6C) {
        st32(base, cp + 0x6C, g_fv6c.th);
        g_fv6c.o = o6;
      } else {
        logf("bcx: Gergoth's vt+0x6C is %08X, not %08X: his copies' decision reads the stock attack window",
             (unsigned)live6c, (unsigned)kFafniVt6c);
      }
    }
    if (!strcmp(k.name, "last")) {   // (Menace: his target pick and floor flag in his room too)
      for (int w = 0; w < 2; w++) {
        LastVt& lv = w ? g_lv1c : g_lv6c;
        const uint32_t off = w ? 0x1C : 0x6C, want = w ? kLastVt1c : kLastVt6c;
        const uint32_t live = ld32(base, k.vtable + off);
        const PPCFunc o = live == want ? g_get(g_disp, live) : nullptr;
        if (lv.th && o && slots[c] * 4 > off) {
          st32(base, cp + off, lv.th);
          lv.o = o;
        } else {
          logf("bcx: Menace's vt+0x%X is %08X, not %08X: his copies keep the stock room values there", (unsigned)off,
               (unsigned)live, (unsigned)want);
        }
      }
    }
    if (!strcmp(k.name, "brau")) {   // (Brauner: his draw and update in his room too, brau_vt_call)
      for (int w = 0; w < 2; w++) {
        BrauVt& bv = w ? g_bv6c : g_bv24;
        const uint32_t off = w ? 0x6C : 0x24, want = w ? kBrauVt6c : kBrauVt24;
        const uint32_t live = ld32(base, k.vtable + off);
        const PPCFunc o = live == want ? g_get(g_disp, live) : nullptr;
        if (bv.th && o && slots[c] * 4 > off) {
          st32(base, cp + off, bv.th);
          bv.o = o;
        } else {
          logf("bcx: Brauner's vt+0x%X is %08X, not %08X: his copies keep the stock arena centre there", (unsigned)off,
               (unsigned)live, (unsigned)want);
        }
      }
    }
    if (!strcmp(k.name, "x1dr00")) {   // (Dracula: his controller's update adopts the copy's forms, dra_ctl_vt14)
      const uint32_t live = ld32(base, k.vtable + 0x14);
      const PPCFunc o = live == kDraCtlVt14 ? g_get(g_disp, live) : nullptr;
      if (g_dctl.th && o && slots[c] * 4 > 0x14) {
        st32(base, cp + 0x14, g_dctl.th);
        g_dctl.o = o;
      } else {
        logf("bcx: Dracula's controller vt+0x14 is %08X, not %08X: his copies' later forms use the stock room values",
             (unsigned)live, (unsigned)kDraCtlVt14);
      }
    }
    g_bcx.copy[c] = cp;
    g_bcx.copy_slots[c] = slots[c];
    made++;
  }
  for (int f = 0; f < 2; f++) {
    g_dra.copy[f] = 0;
    if (!g_dra.slots[f]) continue;
    const DraForm& k = kDraForms[f];
    const uint32_t cp = at, bytes = 4 * g_dra.slots[f];
    at += bytes;
    PPCFunc oa = g_get(g_disp, ld32(base, k.vt + k.slot_a)), ob = k.slot_b ? g_get(g_disp, ld32(base, k.vt + k.slot_b)) : nullptr;
    if (!oa || (k.slot_b && !ob)) {
      logf("bcx: Dracula's %s form: its update is not a function here: its copies use the stock room values", f ? "3rd" : "2nd");
      continue;
    }
    memcpy(base + cp, base + k.vt, bytes);   // (read only from the original)
    st32(base, cp + k.slot_a, g_dra.th[f][0]);
    g_dra.o[f][0] = oa;
    if (k.slot_b) {
      st32(base, cp + k.slot_b, g_dra.th[f][1]);
      g_dra.o[f][1] = ob;
    }
    g_dra.copy[f] = cp;
    made++;
  }
  logf("bcx: %d vtables copied into %08X (%u bytes)", made, (unsigned)g_bcx.block, (unsigned)total);
}

// the class map value a clone of class c with settings `cfg` (-1: none) should have
static uint32_t bcx_want(int c, int cfg) {
  // (a copy of a class with a room table (Gergoth, Menace, Brauner) gets our factory without any settings line: the tools
  // write a clone line only for a copy with settings, and our vtable copy is what runs its RoomScope in its own room)
  if (g_bcx.off || !g_bcx.thunks || (cfg < 0 && !room_table_of(c)) || !g_bcx.copy[c]) return kBaseClasses[c].factory;
  return g_bcx.th_factory[c];
}

static void base_clones_sync(void* ctx, uint8_t* base) {
  if (g_bc_off || !g_insert) return;
  if (!g_runtime_match)   // (the tools have not synced since this runtime came: wait for them, as modules do)
    return bc_off("the tools' list does not name this rexruntime build (open the editor or the Mod Loader once)");
  uint32_t mgr = ld32(base, kMgrGlobal);
  if (!mgr) return;   // (no enemy manager yet: next stage)
  if (!gok(base, mgr, 0x80)) return bc_off("the enemy manager can't be read");
  uint32_t head = ld32(base, mgr + 0x24), size = ld32(base, mgr + 0x28);
  if (!g_bc_ready) {
    if (!gok(base, kClassTable, 8 * kClassCount)) return bc_off("the class table can't be read");
    // (the map insert is the function the tools know: its first instructions, where the guest image can be read)
    static const uint32_t kInsertHead[4] = {0x7D8802A6, 0x9181FFF8, 0xFBC1FFE8, 0xFBE1FFF0};
    if (gok(base, kMapInsert, 16))
      for (int i = 0; i < 4; i++)
        if (ld32(base, kMapInsert + 4 * i) != kInsertHead[i]) return bc_off("the map insert is not the function expected");
    uint32_t z = kClassTable + 8 * 9, zn = ld32(base, z);
    if (ld32(base, z + 4) != 0x8236E708 || !gok(base, zn, 6, 1) || memcmp(base + zn, "zombi", 6))
      return bc_off("the class table is not the one the tools know");
    if (size != kClassCount) return bc_off("the class map does not hold the 56 classes");
    if (tree_find(base, head, fnv1("zombi")) <= 0) return bc_off("the class map does not look like one");
    g_bc_ready = true;
    logf("baseclones: ready (class map of %u classes)", (unsigned)size);
  } else if (size != kClassCount + g_bc_added) {
    return bc_off("the class map changed size without us");
  }
  // (bcx: the settings again, the copies once; a failure there leaves the clones data only)
  if (g_bcx.thunks && !g_bcx.off) {
    bcx_read_settings(base);
    bcx_prune_enemies(base);   // (not all: a clone object alive across the stage entry keeps its AI state)
    bcx_make_copies(ctx, base, head);
  }
  // the records past the base game's (+0x2C map: key = record index, value = record; head at mgr +0x30)
  uint32_t rhead = ld32(base, mgr + 0x30);
  if (!gok(base, rhead, 0x18) || !base[rhead + 0x15]) return bc_off("the record map does not look like one");
  uint32_t stack[128];
  int sp = 0, seen = 0;
  stack[sp++] = ld32(base, rhead + 4);
  while (sp > 0) {
    uint32_t node = stack[--sp];
    if (!gok(base, node, 0x18) || ++seen > 4096) return bc_off("the record map can't be walked");
    if (base[node + 0x15]) continue;   // (a leaf's nil child: the head)
    if (sp + 2 > 128) return bc_off("the record map is too deep");
    stack[sp++] = ld32(base, node + 0);
    stack[sp++] = ld32(base, node + 8);
    uint32_t index = ld32(base, node + 0xC), rec = ld32(base, node + 0x10);
    if (index < kFirstDlcIndex || !gok(base, rec, 0x60)) continue;
    char name[17];
    memcpy(name, base + rec + 0x50, 16);
    name[16] = 0;
    // the shape the tools give these names: <class>.<package, 2 digits><slot>, as hodlib/customenemies.basegame_name
    size_t n = strnlen(name, 16);
    const char* dot = strrchr(name, '.');
    if (!dot || n - (dot - name) != 4 || dot == name || dot - name > 6) continue;
    bool digits = true;
    for (int i = 1; i <= 3; i++) digits = digits && dot[i] >= '0' && dot[i] <= '9';
    if (!digits) continue;
    char cls[8] = {};
    memcpy(cls, name, dot - name);
    uint32_t h = fnv1(name);
    int c = -1;
    for (int i = 0; i < kNumBase && c < 0; i++)
      if (!strcmp(cls, kBaseClasses[i].name)) c = i;
    if (c < 0) {
      bc_log(name, 1, "baseclones: %s -> %s skipped: not a base the tools offer", name, cls);
      continue;
    }
    uint32_t pkg = (dot[1] - '0') * 10 + (dot[2] - '0'), slot = dot[3] - '0';
    if (!pkg || index != kFirstDlcIndex + (pkg - 1) * 10 + slot) {
      bc_log(name, 2, "baseclones: %s -> %s skipped: its record is not at its own package's place (index %u)", name, cls,
             (unsigned)index);
      continue;
    }
    if (!class_ok(base, c, head)) {
      bc_log(name, 3, "baseclones: %s -> %s skipped: the class did not pass the checks", name, cls);
      continue;
    }
    const BaseClass& k = kBaseClasses[c];
    uint32_t want = bcx_want(c, bcx_cfg_of(name));   // (the class's factory, or ours for a clone with settings)
    int64_t have = tree_find(base, head, h);
    if (have < 0) return bc_off("the class map can't be read");
    if (have > 0) {
      uint32_t v = ld32(base, (uint32_t)have + 0x10);
      if (v == k.factory || (g_bcx.thunks && v == g_bcx.th_factory[c])) {
        if (v != want) {   // (our own entry, from an earlier stage of this session: its settings changed)
          st32(base, (uint32_t)have + 0x10, want);
          bc_log(name, 9 + (want != k.factory), "baseclones: %s -> %s (%08X) now %s", name, cls, (unsigned)want,
                 want == k.factory ? "data only" : "with its own settings");
        } else {
          bc_log(name, 4, "baseclones: %s -> %s (%08X) present", name, cls, (unsigned)v);
        }
      } else {
        bc_log(name, 5, "baseclones: %s -> %s skipped: its hash is another class's", name, cls);
      }
      continue;
    }
    bool inserted = false;
    if (!guest_insert(ctx, base, mgr + 0x20, h, want, &inserted)) {
      bc_log(name, 6, "baseclones: %s -> %s skipped: no room on the guest stack", name, cls);
      continue;
    }
    if (inserted) g_bc_added++;
    int64_t now = tree_find(base, head, h);
    uint32_t size_now = ld32(base, mgr + 0x28);
    if (!inserted || now <= 0 || ld32(base, (uint32_t)now + 0x10) != want || size_now != kClassCount + g_bc_added) {
      bc_log(name, 7, "baseclones: %s -> %s skipped: the map did not take it as expected", name, cls);
      return bc_off("the class map did not change as expected");
    }
    bc_log(name, 8, "baseclones: %s -> %s (%08X) added%s", name, cls, (unsigned)want,
           want == k.factory ? "" : " (our factory: its own settings)");
  }
}

// ---------------------------------------------------------------------------------------------------- extended collision
// The engine kind collision_shapes (mods' own cell shapes; docs/research/COLLISION_SHAPES.md), only when the start's
// kind file kinds\collision_shapes.txt is there (the Mod Loader writes it from the mods that declare shapes; without
// it nothing here runs and nothing is logged). At boot (install_hooks, before any guest thread runs): the host functions of the
// cell read and the four probes, and the three game functions the ports call, are fingerprinted (size and FNV-1a 64,
// raw or AOB-style: hubmasks.h; a differing build logs "collshapes: warning: ..." and goes on, 0.5.1); the ports must
// equal them for every code and in-cell position (collshapes::selfcheck, on scratch memory of its own; this decides);
// only then does each of the five get a 14-byte jump to its port at its entry (they are reached by direct calls, which
// the dispatcher's SetFunction does not redirect). One line in hodproxy.log: "collshapes: on (...)" or
// "collshapes: off (why)".
struct CsFunc {
  uint32_t guest, size;
  uint64_t fnv;
};
static const CsFunc kCsFuncs[8] = {
    {0x823C31D8, 0x5C0, 0xFA9F7C194CD06211ull},    // the cell read      -> collshapes::cell
    {0x823C2D80, 0x15D0, 0x14E30368A83E1C44ull},   // the floor probe    -> floor_probe
    {0x823C29C8, 0x1510, 0xAFE7E2D6A1FFC0C8ull},   // the ceiling probe  -> ceil_probe
    {0x823C2468, 0xD60, 0xD9D949B94959C23Bull},    // the left wall      -> wall_probe
    {0x823C2720, 0xD20, 0xA39B550268A4ECB3ull},    // the right wall     -> wall_probe
    {0x823C3F30, 0x1C0, 0x41E5294E03C11697ull},    // (called by the ports: the collision object lookup)
    {0x823C44D0, 0xAC0, 0x0CE7C66223EC1FC1ull},    // (circle depth)
    {0x823C4708, 0x1710, 0xF7A8443CC490E47Eull},   // (quad depth)
};

// ---- the engine kind collision_shapes (spec v0.28 B, C, F; plan §8): HOD_FEATURE_DATA\kinds\collision_shapes.txt,
// read in the collision boot (cs_prepare, before the self-check and the patch), whether or not HOD_BEHAVIOUR lists a
// mod. A good file turns the ports on with one code table per stage of the start's chapters; the stage enter publishes
// that stage's table (or none: stock). Without the file nothing runs (the proxy holds no shapes of its own; the old
// switch HOD_COLLSHAPES=1 is gone: the Mod Loader turns a manifest's old feature into kinds). A bad file: the kind
// off (one log line).
// The mark below tells the Mod Loader this build runs kinds (kinds.PROXY_MARK); it is also logged, so it stays.
static const char kKindsMark[] = "hodkinds 1";
static const char kKindsMark2[] = "hodkinds 2";   // (v2 bodies, free heights: COLLISION_SHAPES.md §7; kinds.PROXY_MARK2)
static const char kKindsMark3[] = "hodkinds 3";   // (pure: shapes, made by a cell_height function: kinds.PROXY_MARK3)
static const char kKindsMark4[] = "hodkinds 4";   // (one-way walls and ceilings: ONE_WAY_COLLISION.md §2; kinds.PROXY_MARK4)
static collshapes::Set g_kinds;   // (immutable once the ports are on; its tables live for the whole start)
static int g_cs_mode;             // 0 off, 2 the kind file (1 was the retired legacy switch)
static bool g_cs_on;   // (the collision ports' jumps are in: the hub ends those functions' chains in its ports)

static std::wstring kinds_file(const wchar_t* name) {   // <HOD_FEATURE_DATA>\kinds\<name>, or empty
  std::vector<wchar_t> d(32768);
  DWORD n = GetEnvironmentVariableW(L"HOD_FEATURE_DATA", d.data(), (DWORD)d.size());
  if (!n || n >= d.size()) return std::wstring();
  std::wstring p(d.data(), n);
  while (p.size() > 3 && (p.back() == L'\\' || p.back() == L'/')) p.pop_back();
  return p + L"\\kinds\\" + name;
}
static bool cs_file_there() {
  std::wstring p = kinds_file(L"collision_shapes.txt");
  return !p.empty() && GetFileAttributesW(p.c_str()) != INVALID_FILE_ATTRIBUTES;
}
static bool cs_wanted() { return cs_file_there(); }

// Reads the kind file into g_kinds; sets g_cs_mode. Logs a refused file.
static void cs_prepare() {
  g_cs_mode = 0;
  std::wstring p = kinds_file(L"collision_shapes.txt");
  if (p.empty() || GetFileAttributesW(p.c_str()) == INVALID_FILE_ATTRIBUTES) return;
  HANDLE h = CreateFileW(p.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  LARGE_INTEGER sz{};
  if (h == INVALID_HANDLE_VALUE || !GetFileSizeEx(h, &sz) || sz.QuadPart > (16 << 20)) {
    if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
    return logf("kinds: collision_shapes off (collision_shapes.txt can't be read or is over 16 MB)");
  }
  std::string text((size_t)sz.QuadPart, '\0');
  DWORD got = 0;
  bool ok = text.empty() || (ReadFile(h, text.data(), (DWORD)text.size(), &got, nullptr) && got == text.size());
  CloseHandle(h);
  if (!ok) return logf("kinds: collision_shapes off (collision_shapes.txt can't be read)");
  static char why[300];
  if (!collshapes::parse_kinds(text.data(), text.size(), g_kinds, why, sizeof why))
    return logf("kinds: collision_shapes off (collision_shapes.txt %s)", why);
  g_cs_mode = 2;
}

// The stage being started (the stage task's enter, before the game's): its name as sub_82593438 will pick it in the
// task's next update (static, 2026-11-30: sub_82479998 calls it with the game state's byte +0xFC3, the lobby's list
// position; Survival (+0xFB8 == 2) forces index 0), from the stage manager's list (+0xCC / +0xD0; entry +0x10 -> the
// name). The manager's own index +0x0C is written only by that call, after the enter, so it is not read here. The new
// stage's collision runs only after the load that call starts, so the table is in place before its first probe.
constexpr uint32_t kGameState = 0x82933588, kStageMgr = 0x8291D9C8;
static bool stage_name_at_enter(uint8_t* base, char* out, size_t n) {
  out[0] = 0;
  if (!gok(base, kGameState + 0xFB8, 4) || !gok(base, kGameState + 0xFC3, 1, 1) || !gok(base, kStageMgr, 4)) return false;
  uint32_t idx = ld32(base, kGameState + 0xFB8) == 2 ? 0 : base[kGameState + 0xFC3];
  uint32_t mgr = ld32(base, kStageMgr);
  if (!gok(base, mgr + 0xCC, 8)) return false;
  uint32_t lo = ld32(base, mgr + 0xCC), hi = ld32(base, mgr + 0xD0);
  if (!lo || hi < lo || (hi - lo) / 4 > 256 || idx >= (hi - lo) / 4 || !gok(base, lo + 4 * idx, 4)) return false;
  uint32_t e = ld32(base, lo + 4 * idx);
  if (!gok(base, e + 0x10, 4)) return false;
  uint32_t s = ld32(base, e + 0x10);
  if (!gok(base, s, 1, 1)) return false;
  size_t i = 0;
  for (; i + 1 < n && gok(base, s + (uint32_t)i, 1, 1) && base[s + i]; i++) out[i] = (char)base[s + i];
  out[i] = 0;
  return i > 0;
}
static void cs_stage_enter(uint8_t* base) {
  if (g_cs_mode != 2 || !g_cs_on) return;   // (off)
  char name[40];
  bool named = stage_name_at_enter(base, name, sizeof name);
  const collshapes::Table* t = named ? g_kinds.find(name) : nullptr;
  collshapes::g_table = t;   // (immutable tables: a worker still reading the old pointer for a moment is harmless)
  if (t)
    logf("kinds: collision_shapes on (stage %s: %d shapes from %s)", t->name, t->nshapes, t->mods);
  else if (!named)
    logf("kinds: warning: collision_shapes: the stage being started could not be read: stock collision for it");
}

static void cs_cell(void* c, uint8_t* b) { collshapes::cell(c, b, true); }
static void cs_floor(void* c, uint8_t* b) { collshapes::floor_probe(c, b, true); }
static void cs_ceil(void* c, uint8_t* b) { collshapes::ceil_probe(c, b, true); }
static void cs_wall_l(void* c, uint8_t* b) { collshapes::wall_probe(c, b, true, true); }
static void cs_wall_r(void* c, uint8_t* b) { collshapes::wall_probe(c, b, true, false); }

// HOD_COLLSHAPES_TRACE=1 as well (a diagnostic for in-game tests): the first 20000 times a port meets one of the six
// codes, one line each in hodproxy.log (what, code, point, result, the caller's guest address)
static volatile LONG g_cs_traced;
static void cs_trace(const char* what, uint32_t code, uint64_t x, uint64_t y, int64_t r, uint64_t lr) {
  if (g_cs_traced >= 20000) return;   // (no more counting once full: the counter never wraps)
  LONG n = InterlockedIncrement(&g_cs_traced);
  if (n > 20000) return;
  // (the result in decimal and hex: a cell read's stand-in 0x23 is 35)
  logf("collshapes trace %ld: %s code %02X at (%d, %d) -> %lld (0x%X), called from %08X%s", n, what, (unsigned)code,
       (int)(int32_t)(uint32_t)x, (int)(int32_t)(uint32_t)y, (long long)(int32_t)(uint32_t)r, (unsigned)(uint32_t)r,
       (unsigned)lr, n == 20000 ? " (trace full: no more lines)" : "");
}

static void collshapes_boot() {
  HMODULE exe = GetModuleHandleW(nullptr);
  DWORD ts = 0, size = 0;
  if (!pe_stamp(exe, &ts, &size)) return logf("collshapes: off (the exe's headers can't be read)");
  void* fn[8];
  for (int i = 0; i < 8; i++) {
    const CsFunc& k = kCsFuncs[i];
    BYTE* p = (BYTE*)g_get(g_disp, k.guest);
    if (!p || p < (BYTE*)exe || p + 16 > (BYTE*)exe + size || !readable(p, 16))
      return logf("collshapes: off (sub_%08X is not a function of the exe here)", (unsigned)k.guest);
    // (0.5.1: the raw fingerprint, else the AOB-style one (hubmasks.h); a differing build warns and goes on: the
    //  self-check below compares the ports with the game's own functions and still decides)
    const hubmasks::Entry* e = hubmasks::find(k.guest);
    bool full = p + k.size <= (BYTE*)exe + size && readable(p, k.size);
    if (!full || (collshapes::fnv64(p, k.size) != k.fnv && !(e && e->size == k.size && hubmasks::masked_fnv(p, *e) == e->fnv)))
      logf(i < 5 ? "collshapes: warning: sub_%08X differs from Wrexxial v0.6.0's (compiled differently from the tools' reference build: expected with Wrexxial's Setup, which compiles the game on each PC): the self-check decides"
                 : "collshapes: warning: sub_%08X differs from Wrexxial v0.6.0's (compiled differently from the tools' reference build: expected with Wrexxial's Setup, which compiles the game on each PC): not checked itself (the ports call it on both sides of the self-check), used anyway",
           (unsigned)k.guest);   // (5..7: the object lookup and the circle/quad depths the ports call; the self-check's
                                 //  object pass runs them on both sides, so it checks the ports around them, not them)
    fn[i] = p;
  }
  collshapes::g_call.findobj = (collshapes::Fn)fn[5];
  collshapes::g_call.circ = (collshapes::Fn)fn[6];
  collshapes::g_call.quad = (collshapes::Fn)fn[7];
  collshapes::Originals o{(collshapes::Fn)fn[0], (collshapes::Fn)fn[1], (collshapes::Fn)fn[2], (collshapes::Fn)fn[3],
                          (collshapes::Fn)fn[4]};
  static char why[512];
  uint64_t n = 0;
  int objs = 0;
  ULONGLONG t0 = GetTickCount64();
  if (!collshapes::selfcheck(o, why, sizeof why, &n, false, false, &objs))
    return logf("collshapes: off (the self-check failed: %s)", why);
  unsigned ms = (unsigned)(GetTickCount64() - t0);
  void* to[5] = {(void*)&cs_cell, (void*)&cs_floor, (void*)&cs_ceil, (void*)&cs_wall_l, (void*)&cs_wall_r};
  int spans = 0, unrestored = 0;
  if (!collshapes::patch_entries(fn, to, 5, &spans, &unrestored))
    return logf("collshapes: off (the game's code could not be made writable)");
  if (unrestored) logf("collshapes: warning: %d code page(s) stay writable (their protection could not be put back)", unrestored);
  g_cs_on = true;
  logf("collshapes: on (self-check: %llu comparisons equal in %u ms, %d of them on collision objects; the cell read and "
       "the four probes run the ports; %d of the 5 jumps span two pages)", (unsigned long long)n, ms, objs, spans);
  {
    int used = 0;
    for (const auto& st : g_kinds.stages) used += st->t.nshapes;
    logf("kinds: collision_shapes on (%zu shapes, %zu stage tables, %d stage shapes; %s, %s, %s, %s; each table at "
         "its stage's start)", g_kinds.shapes.size(), g_kinds.stages.size(), used, kKindsMark, kKindsMark2, kKindsMark3,
         kKindsMark4);
  }
  wchar_t tv[8];
  DWORD tn = GetEnvironmentVariableW(L"HOD_COLLSHAPES_TRACE", tv, 8);
  if (tn == 1 && tv[0] == L'1') {
    collshapes::g_trace = &cs_trace;
    logf("collshapes: trace on (HOD_COLLSHAPES_TRACE=1: the first 20000 meetings with a shape's cell)");
  }
}

#ifdef HOD_FEATURE_REDIRECTS
// ---------------------------------------------------------------------------------------------------- redirects
// Game files served from the Mod Loader's files at run time (CVHDmods plan M1; builds with redirects: redirects.h)
#include "redirects.h"
#endif

#ifdef HOD_FEATURE_HUB
// ---------------------------------------------------------------------------------------------------- features hub
// Game features as ordered hook chains on the game's functions (CVHDmods plan M4; hub builds: hub.h, features.h)
#include "hub.h"
#include "padbox.h"   // (pad-message-box: a host-side feature of the runtime's message box, no guest hook)
// (enemy patrol paths, enemypaths.h: a base-game class's copied vtable, the Enemy Maker copies' with settings; 0: none)
static uint32_t ep_copy_vtable(const char* cls) {
  for (int c = 0; c < kNumBase; c++)
    if (!strcmp(kBaseClasses[c].name, cls)) return g_bcx.copy[c];
  return 0;
}
// (enemy patrol paths: an Enemy Maker copy's AI mode by its installed record name: 0 none, 1 beside its own AI
// ("extend"), 2 instead of it ("replace"); -1 not a copy with settings)
static int ep_copy_mode(const char* name) {
  int i = bcx_cfg_of(name);
  return i >= 0 ? g_bcx.cfg[i].mode : -1;
}
#define ENEMYPATHS_HOST 1
#include "features.h"
#include "stagelist.h"   // (stage-list-99: Select a Chapter holds 99 entries, DLC_99_AND_HODPATCH.md §7.2)
// stage-list-99 is wanted: named in HOD_FEATURES (the Mod Loader's Start), or hodmods\stagelist.keep next to the game
// (the Mod Loader writes it while more than 32 stages are installed, so a start from Steam, the exe or another launcher,
// with no HOD_FEATURES, still gets the grown screen: CHAPTERS99_REVIEW_1208 F3)
static bool stagelist_wanted(const char** why = nullptr) {
  if (hub::named(stagelist::kId)) return why && (*why = "named"), true;
  if (GetFileAttributesW((std::wstring(g_dir) + L"hodmods\\stagelist.keep").c_str()) != INVALID_FILE_ATTRIBUTES)
    return why && (*why = "hodmods\\stagelist.keep"), true;
  return false;
}
// The hub never booted (why): its "features: off" line; and stage-list-99, when wanted, never ran either, so the game
// is stopped (more than 32 stages installed: the unpatched screen would write past its object)
static void hub_off_asked(const char* why, bool implied) {
  hub::off_if_asked(why, implied);
  if (stagelist_wanted()) stagelist::stop(why);
}
// The same from DllMain (patch_exe): no message box or TerminateProcess under the loader lock. The reason is kept and
// the stop runs at the first CreateDXGIFactory* call (the runtime's graphics start, before any guest code runs): their
// export pointers are swapped for the stopping wrappers below, the real ones kept for a build without the stop.
static char g_sl_pending[200];
static void* g_sl_real[3];
static volatile LONG g_sl_stopping;
static void stagelist_pending_stop() {
  if (InterlockedExchange(&g_sl_stopping, 1)) {   // (a second caller waits for the first one's stop)
#ifndef STAGELIST_NO_STOP
    Sleep(INFINITE);
#endif
    return;
  }
  stagelist::stop(g_sl_pending);
}
static long WINAPI sl_factory(const GUID& riid, void** out) {
  stagelist_pending_stop();
  auto f = (long(WINAPI*)(const GUID&, void**))g_sl_real[0];
  return f ? f(riid, out) : hod_missing();
}
static long WINAPI sl_factory1(const GUID& riid, void** out) {
  stagelist_pending_stop();
  auto f = (long(WINAPI*)(const GUID&, void**))g_sl_real[1];
  return f ? f(riid, out) : hod_missing();
}
static long WINAPI sl_factory2(UINT flags, const GUID& riid, void** out) {
  stagelist_pending_stop();
  auto f = (long(WINAPI*)(UINT, const GUID&, void**))g_sl_real[2];
  return f ? f(flags, riid, out) : hod_missing();
}
static void hub_off_asked_attach(const char* why, bool implied) {
  hub::off_if_asked(why, implied);
  if (!stagelist_wanted() || g_sl_pending[0]) return;
  snprintf(g_sl_pending, sizeof g_sl_pending, "%s", why);
  logf("stage-list-99: off (%s): the game is stopped at its first CreateDXGIFactory call (not from DllMain)", why);
  g_sl_real[0] = hod_real_CreateDXGIFactory, hod_real_CreateDXGIFactory = (void*)&sl_factory;
  g_sl_real[1] = hod_real_CreateDXGIFactory1, hod_real_CreateDXGIFactory1 = (void*)&sl_factory1;
  g_sl_real[2] = hod_real_CreateDXGIFactory2, hod_real_CreateDXGIFactory2 = (void*)&sl_factory2;
}
static hub::Fn cs_port_of(uint32_t guest) {   // (the Extended collision port running at that function, when it is on)
  if (!g_cs_on) return nullptr;
  const hub::Fn ports[5] = {&cs_cell, &cs_floor, &cs_ceil, &cs_wall_l, &cs_wall_r};
  for (int i = 0; i < 5; i++)
    if (kCsFuncs[i].guest == guest) return ports[i];
  return nullptr;
}
// the services the features' handlers get (hub::call, hub::block): the base clones' guest calls
static bool hub_call(void* ctx, uint8_t* base, uint32_t guest, const uint64_t* args, int n, uint64_t* r3,
                     const double* f1_in, double* f1_out) {
  PPCFunc fn = g_get && g_disp ? g_get(g_disp, guest) : nullptr;
  return fn && bcx_call(ctx, base, fn, args, n, f1_in, r3, nullptr, f1_out);
}
// hub::call_ex: f2 and the frame's stack bytes too (hod.hurt_self's 8244BF10 call: its reaction byte at sp+87)
static bool hub_call_ex(void* ctx, uint8_t* base, uint32_t guest, const uint64_t* args, int n, uint64_t* r3,
                        const double* f1_in, const double* f2_in, const hub::FrameByte* frame, int nframe) {
  PPCFunc fn = g_get && g_disp ? g_get(g_disp, guest) : nullptr;
  uint8_t fb[8][2];
  if (!fn || nframe < 0 || nframe > 8) return false;
  for (int i = 0; i < nframe; i++) {
    if (frame[i].off < 4) return false;   // (sp+0 is the back chain)
    fb[i][0] = frame[i].off, fb[i][1] = frame[i].value;
  }
  return bcx_call(ctx, base, fn, args, n, f1_in, r3, f2_in, nullptr, fb, nframe);
}
static uint32_t hub_alloc(void* ctx, uint8_t* base, uint32_t bytes) {   // (the game's own heap, as the base clones do)
  PPCFunc alloc = g_get && g_disp ? g_get(g_disp, kFnAlloc) : nullptr;
  uint32_t heap = gok(base, kHeapHolder, 0x30) ? ld32(base, kHeapHolder + 0x2C) : 0;
  uint64_t a[3] = {heap, bytes, 0}, r = 0;
  if (!alloc || !heap || !bcx_call(ctx, base, alloc, a, 3, nullptr, &r) || !r) return 0;
  if (!gok(base, (uint32_t)r, bytes)) return hub::kRefused;   // (memory it can't use: not asked again, so not leaked again)
  return (uint32_t)r;
}
#endif

// ---------------------------------------------------------------------------------------------------- hooks
// The function dispatcher (both SDKs): found and used only here, in hook_register, before any guest thread runs. H5
// (the stage enter) is always hooked, for the base clones; the logos, title and menu hooks only when Play armed fast
// play (g_fast), with the same log lines as before (Play reads them).
static const char kAllocThunkName[] = "?AllocateThunk@FunctionDispatcher@runtime@rex@@QEAAIP6AXAEAUPPCContext@@PEAE@ZI@Z";
#ifdef HOD_FEATURE_HUB
// The hub's implied features: the collision guard when a game mod's module registered (its colliders need the lock),
// "behaviour" when behaviour mods loaded (bh::boot runs first in install_hooks)
// "oneway-walls" (features.h oneway_walk_check): the collision ports on and a one-way wall in the kind file
// "menace-rects" (lastrects.h): a start with base clones (hodmods\baseclones.txt, bcx_boot's own test)
static bool cs_oneway_walls() {
  if (!g_cs_on || g_cs_mode != 2) return false;
  for (const auto& s : g_kinds.shapes)
    if (s.kind == collshapes::kWallLeft || s.kind == collshapes::kWallRight) return true;
  return false;
}
static const char* hub_implied_base();
static const char* hub_implied() {
  static std::string s;
  const char* base = hub_implied_base();
  // ("wide-maps", features.h wmap: not implied since 2026-12-12; Enhanced Level Editor Features names it, the Mod
  // Loader's _kinds_tables, as for its other parts)
  // ("dlc-module-reuse", features.h dlcmod: always, a crash fix for a stock official DLC enemy beside its plain
  // variant, B-em-dlc-stock-beside-variant; it touches only official dll\enemy loads from a second drive)
  std::string add = ",dlc-module-reuse";
  if (cs_oneway_walls()) add += ",oneway-walls";
  if (GetFileAttributesW((std::wstring(g_dir) + L"hodmods\\baseclones.txt").c_str()) != INVALID_FILE_ATTRIBUTES)
    add += ",menace-rects";
  if (add.empty()) return base;
  s = base ? std::string(base) + add : add.substr(1);
  return s.c_str();
}
static const char* hub_implied_base() {
#ifdef HOD_HIT_CENSUS
  // (the dev hit-flags census build: always on, so a runner's ordinary start records it; never in a release)
#ifdef HOD_FEATURE_BEHAVIOUR
  if (bh::g_nmods) return g_mod_modules ? "hitcensus,collision-guard,behaviour" : "hitcensus,behaviour";
#endif
  return g_mod_modules ? "hitcensus,collision-guard" : "hitcensus";
#endif
#ifdef HOD_FEATURE_BEHAVIOUR
  if (bh::g_nmods) return g_mod_modules ? "collision-guard,behaviour" : "behaviour";
#endif
  return g_mod_modules ? "collision-guard" : nullptr;
}
#endif

static void install_hooks() {
  const char* who = g_fast ? "fastplay" : "baseclones";
  cs_prepare();   // (the kind file collision_shapes.txt)
  const bool cs = g_cs_mode != 0;
#ifdef HOD_FEATURE_BEHAVIOUR
  bh::boot([](const char* line) { logf("%s", line); });   // (HOD_BEHAVIOUR unset: returns at once)
#endif
  if (g_cs_mode == 2 && !g_kinds.pure.empty()) {   // (kinds 3: the cell_height shapes, from the mods' baked tables, §17)
    auto tops = [](const char* mod, const char* pure, int t[16]) -> const char* {
#ifdef HOD_FEATURE_BEHAVIOUR
      return bh::pure_cell_tops(mod, pure, t);
#else
      (void)mod, (void)pure, (void)t;
      return "this HoD proxy has no behaviour engine";
#endif
    };
    int built = collshapes::fill_pure(g_kinds, tops, [](const char* line) { logf("%s", line); });
    logf("kinds: collision_shapes: %d of %zu shapes made by cell_height functions built", built, g_kinds.pure.size());
  }
  auto instance = (void* (*)())GetProcAddress(g_runtime, "?instance@Runtime@rex@@SAPEAV12@XZ");
  g_get = (GetFn)GetProcAddress(g_runtime, "?GetFunction@FunctionDispatcher@runtime@rex@@QEAAP6AXAEAUPPCContext@@PEAE@ZI@Z");
  auto set = (SetFn)GetProcAddress(g_runtime, "?SetFunction@FunctionDispatcher@runtime@rex@@UEAA_NIP6AXAEAUPPCContext@@PEAE@Z@Z");
  if (!instance || !g_get || !set) {
    logf("%s: the runtime lacks Runtime::instance / GetFunction / SetFunction: off", who);
    if (cs) logf("collshapes: off (the runtime lacks the function dispatcher's exports)");
#ifdef HOD_FEATURE_HUB
    hub_off_asked("the runtime lacks the function dispatcher's exports", g_mod_modules);
#endif
    return;
  }
  uint8_t* rt = (uint8_t*)instance();
  if (!rt || !readable(rt, 0x400)) {
    logf("%s: no runtime instance yet: off", who);
    if (cs) logf("collshapes: off (no runtime instance yet)");
#ifdef HOD_FEATURE_HUB
    hub_off_asked("no runtime instance yet", g_mod_modules);
#endif
    return;
  }
  // the dispatcher: a pointer in the runtime object whose vtable[0] is SetFunction (its only virtual), answering
  // GetFunction for an exe function
  for (int off = 0; off < 0x400 && !g_disp; off += 8) {
    void* p = *(void**)(rt + off);
    if (!readable(p, 8)) continue;
    void** vt = *(void***)p;
    if (!readable(vt, 8) || vt[0] != (void*)set) continue;
    // (the answer must be a function inside the exe, where the recompiled exe code lives)
    HMODULE exe = GetModuleHandleW(nullptr);
    DWORD ts = 0, size = 0;
    void* fn = (void*)g_get(p, kSeqChild);
    if (fn && pe_stamp(exe, &ts, &size) && (BYTE*)fn >= (BYTE*)exe && (BYTE*)fn < (BYTE*)exe + size) g_disp = p;
  }
  if (!g_disp) {
    logf("%s: the function dispatcher was not found: off", who);
    if (cs) logf("collshapes: off (the function dispatcher was not found)");
#ifdef HOD_FEATURE_HUB
    hub_off_asked("the function dispatcher was not found", g_mod_modules);
#endif
    return;
  }
  if (cs) collshapes_boot();   // (first: its check runs on scratch memory, its jumps go in before any guest thread)
  if (g_cs_mode == 2 && !g_cs_on) logf("kinds: collision_shapes off (the collision ports are off: see the collshapes line)");
#ifdef HOD_FEATURE_HUB
  // (host code immediates, before the hub's jumps and before any guest thread: the screen is never built unpatched)
  const char* sl_why = nullptr;
  if (stagelist_wanted(&sl_why)) {
    if (strcmp(sl_why, "named")) logf("stage-list-99: asked by %s (no HOD_FEATURES naming it: a direct start)", sl_why);
    stagelist::boot(g_get, g_disp);
  }
  hub::boot((hub::GetFn)g_get, g_disp, &cs_port_of, features::kSpecs,
            (int)(sizeof features::kSpecs / sizeof features::kSpecs[0]),
            hub::Services{&hub_call, &hub_alloc, &hub_call_ex}, features::kThunks,
            (int)(sizeof features::kThunks / sizeof features::kThunks[0]),
            (hub::AllocThunkFn)GetProcAddress(g_runtime, kAllocThunkName),   // (HOD_FEATURES set: after collision)
            hub_implied(),   // (the collision guard: a game mod's module registered; behaviour: its mods loaded)
            features::kModSpecs, (int)(sizeof features::kModSpecs / sizeof features::kModSpecs[0]));
#endif
  // H5 first (the menu steps must be able to end; the base clones need it), with the game's map insert
  o_stage_enter = g_get(g_disp, kStageEnter);
  PPCFunc insert = g_get(g_disp, kMapInsert);
  bool h5 = o_stage_enter && set(g_disp, kStageEnter, &h_stage_enter);
  g_insert = h5 ? insert : nullptr;
  // the stage leave (after the hub, so its chains stay inside): the boss copies' room words, and behaviour's stage end
  o_stage_leave = g_get(g_disp, kStageLeave);
  const bool leave_ok = o_stage_leave && set(g_disp, kStageLeave, &h_stage_leave);
  if (!leave_ok) logf("bcx: the stage leave hook is not in place: boss copies' room values are put back at stage start only");
#ifdef HOD_FEATURE_BEHAVIOUR
  if (bh::g_nmods) {   // (behaviour mods loaded: the event hooks; after the hub, so its chains stay inside)
    o_stage_update = g_get(g_disp, kStageUpdate);
    bool b = o_stage_update && set(g_disp, kStageUpdate, &h_stage_update);
    logf("behaviour: event hooks: stage enter %s, leave %s, update %s (the player update: the hub's \"behaviour\")",
         h5 ? "ok" : "MISSING", leave_ok ? "ok" : "MISSING", b ? "ok" : "MISSING");
  }
#endif
  logf("baseclones: %s", g_insert ? "stage hook in place" : h5 ? "the map insert is missing: off" : "the stage hook is NOT in place: off");
  if (h5) ds_boot(set);   // (recoloured DLC variants' sprite names; re-read at each stage enter by H5)
  // the thunks of base clones with settings of their own (new guest addresses only: nothing existing is redirected)
  if (g_insert) bcx_boot((AllocThunkFn)GetProcAddress(g_runtime, kAllocThunkName));
  if (!g_fast) return;
  PPCFunc seq_enter = g_get(g_disp, kSeqEnter);
  o_seq_child = g_get(g_disp, kSeqChild);
  o_title_update = g_get(g_disp, kTitleUpdate);
  if (!seq_enter || !o_seq_child || !o_title_update) {
    logf("fastplay: a guest function is missing (%p %p %p): off", (void*)seq_enter, (void*)o_seq_child, (void*)o_title_update);
    return;
  }
  bool a = set(g_disp, kSeqEnter, &h_seq_enter), b = set(g_disp, kTitleUpdate, &h_title_update);
  logf("fastplay: hooks %s (logos, title)", a && b ? "in place" : "NOT all in place");
  o_main_page = g_get(g_disp, kMainPage);
  o_sp_page = g_get(g_disp, kSpPage);
  if (o_main_page && o_sp_page && h5) {
    bool c = set(g_disp, kMainPage, &h_main_page), d = set(g_disp, kSpPage, &h_sp_page);
    logf("fastplay: hooks %s (menus)", c && d ? "in place" : "NOT all in place");
  } else {
    logf("fastplay: a menu page function is missing: the menus are left to Play");
  }
}

static void arm_fastplay() {   // (DllMain: HOD_FASTPLAY and hodmods\fastplay.json must hold the same nonce)
  wchar_t env[128];
  DWORD n = GetEnvironmentVariableW(L"HOD_FASTPLAY", env, 128);
  if (!n || n >= 128) return;
  std::wstring file = std::wstring(g_dir) + L"hodmods\\fastplay.json", used = std::wstring(g_dir) + L"hodmods\\fastplay.used";
  FILE* f = _wfopen(file.c_str(), L"rb");
  if (!f) {
    logf("fastplay: HOD_FASTPLAY set but no hodmods\\fastplay.json: off");
    return;
  }
  std::vector<char> buf(4096, 0);   // (on the heap: this runs under DllMain's proxy_attach, whose frame stays small)
  fread(buf.data(), 1, buf.size() - 1, f);
  fclose(f);
  char nonce[128] = {};
  WideCharToMultiByte(CP_UTF8, 0, env, -1, nonce, sizeof nonce, nullptr, nullptr);
  std::string want = std::string("\"nonce\": \"") + nonce + "\"";
  g_fast = strlen(nonce) >= 16 && strstr(buf.data(), want.c_str()) != nullptr;
  // (one start only, and only the start it was meant for: a game started with an older nonce leaves it to Play's)
  if (g_fast) MoveFileExW(file.c_str(), used.c_str(), MOVEFILE_REPLACE_EXISTING);
  logf("fastplay: %s", g_fast ? "armed by Play" : "the nonce does not match: off");
}

static void hook_register(void* ks, const char* pe, const char* guest, const char* lib) {
  g_orig_register(ks, pe, guest, lib);
  if (InterlockedExchange(&g_added, 1)) return;
  install_hooks();   // (the exe's functions are registered by now; no guest thread runs yet)
  for (auto& m : g_modules) {   // (the runtime refuses and logs a guest path it has already)
    g_orig_register(ks, m.pe.c_str(), m.guest.c_str(), m.lib.c_str());
    logf("modules: registered %s -> %s", m.guest.c_str(), m.lib.c_str());
  }
}

static void patch_exe() {
  HMODULE exe = GetModuleHandleW(nullptr);
  auto* dos = (IMAGE_DOS_HEADER*)exe;
  auto* nt = (IMAGE_NT_HEADERS*)((BYTE*)exe + dos->e_lfanew);
  auto& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
  if (!dir.VirtualAddress) return;
  for (auto* d = (IMAGE_IMPORT_DESCRIPTOR*)((BYTE*)exe + dir.VirtualAddress); d->Name; d++) {
    const char* name = (const char*)exe + d->Name;
    if (_strnicmp(name, "rexruntime", 10)) continue;
    HMODULE runtime = GetModuleHandleA(name);
    if (!d->OriginalFirstThunk) continue;
    auto* names = (IMAGE_THUNK_DATA*)((BYTE*)exe + d->OriginalFirstThunk);
    auto* slots = (IMAGE_THUNK_DATA*)((BYTE*)exe + d->FirstThunk);
    for (; names->u1.AddressOfData; names++, slots++) {
      if (IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal)) continue;
      auto* ibn = (IMAGE_IMPORT_BY_NAME*)((BYTE*)exe + names->u1.AddressOfData);
      if (strcmp((const char*)ibn->Name, kRegisterName)) continue;
      void* target = (void*)GetProcAddress(runtime, kRegisterName);
      if (!target || (void*)slots->u1.Function != target) {
        logf("hook: %s import slot not bound yet (%p vs %p): no modules added", name, (void*)slots->u1.Function, target);
        if (cs_wanted()) logf("collshapes: off (proxy hooks not installed)");
#ifdef HOD_FEATURE_HUB
        hub_off_asked_attach("proxy hooks not installed", g_mod_modules);
#endif
#ifdef HOD_FEATURE_REDIRECTS
        redirects::off_if_asked("proxy hooks not installed");
#endif
        return;
      }
      read_modules(runtime, name);
      g_runtime = runtime;
#ifdef HOD_FEATURE_HUB
      if (hub::named(padbox::kId)) padbox::install(runtime, &logf);   // (the runtime's message box answers the pad)
#endif
#ifdef HOD_FEATURE_REDIRECTS
      redirects::install(runtime);   // (HOD_REDIRECTS set: its import slots now; the table on the first call)
#endif
      g_orig_register = (RegisterFn)target;
      DWORD old;
      if (VirtualProtect(&slots->u1.Function, sizeof(void*), PAGE_READWRITE, &old)) {
        slots->u1.Function = (ULONG_PTR)&hook_register;
        VirtualProtect(&slots->u1.Function, sizeof(void*), old, &old);
        logf("hook: %s!RegisterRecompiledModule hooked (%zu module(s) to add)", name, g_modules.size());
      } else {
        logf("hook: %s import slot could not be made writable: no modules added", name);
        if (cs_wanted()) logf("collshapes: off (proxy hooks not installed)");
#ifdef HOD_FEATURE_HUB
        hub_off_asked_attach("proxy hooks not installed", g_mod_modules);
#endif
        // (no redirects::off_if_asked here: redirects::install already ran above, on its own import slots, so the
        //  redirects are on; only the module registration hook failed)
      }
      return;
    }
  }
  logf("hook: the exe does not import RegisterRecompiledModule (not a HarmonyRecomp exe?): nothing done");
  if (cs_wanted()) logf("collshapes: off (proxy hooks not installed)");
#ifdef HOD_FEATURE_HUB
  hub_off_asked_attach("proxy hooks not installed", g_mod_modules);
#endif
#ifdef HOD_FEATURE_REDIRECTS
  redirects::off_if_asked("proxy hooks not installed");
#endif
}

#ifdef HOD_FEATURE_BEHAVIOUR
// The script debug panel's text for the overlay layer (ovl_d3d12.h, at present time)
static bool overlay_source(ovl::Text* out) {
  static_assert(sizeof(ovl::Text) == sizeof(bh::PanelText) && ovl::kLines == bh::kPanelLines &&
                    ovl::kCols == bh::kPanelCols, "the panel's text and the overlay's are the same layout");
  return bh::panel_snapshot((bh::PanelText*)out);
}
// The overlay layer's camera at present time (when the owner draw gave none lately: ovl_list.h present_cam)
static bool overlay_cam(ovl::Cam* out) {
  return features::behaviour_overlay_cam(bh::g_game_base.load(std::memory_order_relaxed), out);
}
#endif
// The overlay layer's factory wrap (DllMain: three pointer swaps): only with the behaviour engine asked for
// (HOD_BEHAVIOUR set; the debug panel is its only user) and not turned off by HOD_OVERLAY=0
static void overlay_attach() {
#ifdef HOD_FEATURE_BEHAVIOUR
  wchar_t v[8];
  if (!GetEnvironmentVariableW(L"HOD_BEHAVIOUR", v, 8)) return;   // (unset or empty: no behaviour mods this start)
  DWORD n = GetEnvironmentVariableW(L"HOD_OVERLAY", v, 8);
  if (n == 1 && v[0] == L'0') {
    logf("overlay: off (HOD_OVERLAY=0)");
    return;
  }
  ovl::set_source(&overlay_source);
  ovl::g_cam_source.store(&overlay_cam);
  ovl::wrap(&hod_real_CreateDXGIFactory, &hod_real_CreateDXGIFactory1, &hod_real_CreateDXGIFactory2, &logf);
  logf("overlay: on (the script debug panel and hod.overlay's draws are drawn into the back buffer at present time)");
  {   // (HOD_OVERLAY_STYLE: the Mod Loader's Settings, Overlay text; ovl_font.h. Parsing only: fonts are made later)
    static char sv[512];
    DWORD k = GetEnvironmentVariableA("HOD_OVERLAY_STYLE", sv, sizeof sv);
    int bad = 0;
    ovl::set_styles(k && k < sizeof sv ? sv : "", &bad);
    const ovl::Style* st = ovl::styles();
    logf("overlay: text styles panel %s %d%%, collision %s %d%%, ai %s %d%%%s", st[0].face, st[0].pct, st[1].face,
         st[1].pct, st[2].face, st[2].pct, bad ? " (HOD_OVERLAY_STYLE: some parts not understood, left at their defaults)" : "");
  }
#endif
}

// The attach work lives in its own function, so DllMain itself has a tiny stack frame: DllMain may also be called
// on threads the game starts with small stacks.
static __declspec(noinline) BOOL proxy_attach(HINSTANCE h);
BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID) {
  if (reason != DLL_PROCESS_ATTACH) return TRUE;
  return proxy_attach(h);
}

static __declspec(noinline) BOOL proxy_attach(HINSTANCE h) {
  g_self = h;
  DisableThreadLibraryCalls(h);
  DWORD n = GetModuleFileNameW(nullptr, g_dir, 32768);
  if (!n || n >= 32768) return FALSE;
  const wchar_t* exe_name = g_dir;
  for (wchar_t* p = g_dir + n; p > g_dir; p--) {
    if (p[-1] == L'\\' || p[-1] == L'/') {
      exe_name = p;
      break;
    }
  }
  // Only the game itself is hooked and logs (other programs that load dxgi.dll from this folder, such as a launcher,
  // just get the real dxgi).
  bool game = !_wcsicmp(exe_name, L"harmonyrecomp.exe");
  if (exe_name != g_dir) g_dir[exe_name - g_dir] = 0;
  std::wstring mods = std::wstring(g_dir) + L"hodmods";
  if (game) mods = instance::log_folder(mods);   // (HOD_INSTANCE_DIR: this instance's own log)
  if (game && GetFileAttributesW(mods.c_str()) != INVALID_FILE_ATTRIBUTES) {
    // the last 5 starts' logs are kept (v0.20 A): hodproxy.log is this start's, hodproxy.1.log the one before, up to
    // hodproxy.4.log (four renames; a failed one only loses the oldest). Without a hodproxy.log nothing moves: Play's
    // fast start (enemyproxy.py rotate_proxy_logs) has already shifted them the same way.
    bool have = GetFileAttributesW((mods + L"\\hodproxy.log").c_str()) != INVALID_FILE_ATTRIBUTES;
    for (int k = 3; have && k >= 0; k--) {
      std::wstring from = mods + (k ? std::wstring(L"\\hodproxy.") + wchar_t(L'0' + k) + L".log" : L"\\hodproxy.log");
      std::wstring to = mods + L"\\hodproxy." + wchar_t(L'0' + k + 1) + L".log";
      MoveFileExW(from.c_str(), to.c_str(), MOVEFILE_REPLACE_EXISTING);
    }
    g_log = _wfopen((mods + L"\\hodproxy.log").c_str(), L"w");
  }
  logf("hodproxy 2 (dxgi.dll proxy for HarmonyRecomp enemy modules; base clones with AI engine %d)", hodexe::kEngine);
  if (!load_real()) {
    logf("dxgi: the real dxgi.dll could not be loaded");
    return FALSE;
  }
  if (game) overlay_attach();
  if (game) {
    powerqos::install(&logf);   // (full speed and 1 ms timers without window focus: B-game-slow-unfocused)
    arm_fastplay();
    patch_exe();
    gameport::install(GetModuleHandleW(nullptr), g_dir, &logf);   // (its own exe import slots; no feature hub)
    padmap::install(GetModuleHandleW(L"rexruntime.dll"), g_dir, &logf);   // (HOD_PAD: rexruntime's GetProcAddress slot)
    audiodev::install(GetModuleHandleW(L"rexruntime.dll"), g_dir, &logf);   // (HOD_AUDIO_DEVICE: its CoCreateInstance slot)
    instance::install(GetModuleHandleW(nullptr), GetModuleHandleW(L"rexruntime.dll"), g_dir, &logf);   // (after patch_exe: chains the redirects' _Fiopen)
  }
  return TRUE;
}
