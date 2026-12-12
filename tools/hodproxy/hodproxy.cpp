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
#include "modlines.h"               // (modules.txt rules across lines: the shot-module pool, names, slots)
#include "collshapes.h"             // (the game mod Extended collision: half and quarter blocks)
#include "gameport.h"               // (HOD_GAME_PORT, copyopts.h: two copies of the game on one PC)
#include "padmap.h"                 // (HOD_PAD: each copy its own pad)
#include "audiodev.h"               // (HOD_AUDIO_DEVICE: each copy its own output device)
#include "instance.h"               // (HOD_INSTANCE / _DIR: several instances from one game folder)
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
// Any check failing at boot or at the first stage (no AllocateThunk, a thunk refused, the heap block, a class's
// vtable) leaves the clones data only, as before this existed.
// A class's vtable: the base class's 44 slots, then any virtuals of the class's own (called by its own code through
// obj+0). The copy takes the run of words from the vtable that are exe code addresses, at least the base's 44, at most
// kVtMax: that covers every real slot. Where the run is long (halfh, grasha, frdm, ... run to a few hundred words),
// that is not hundreds of own virtuals: other vtables sit right behind this one in .rdata with no non-code word
// between them, so the run goes on through them. That over-copy is harmless: those words are never called through the
// copy (an object of this class only reaches its own slots).
constexpr uint32_t kVtSlots = 44, kVtMax = 512, kCodeLo = 0x82220000, kCodeHi = 0x82220000 + 0x6AC8C8;
constexpr uint32_t kHeapHolder = 0x828F5778, kPkgTable = 0x8291D9D4, kSpriteVtable = 0x821E1408;
constexpr uint32_t kFnAlloc = 0x825FC4B0, kFnStrMake = 0x82249098, kFnStrAssign = 0x822490E8, kFnStrFree = 0x82371AF8,
                   kFnSprMake = 0x8223FA60, kFnVecInsert = 0x823916C0, kFnPkgEntry = 0x8259B9C0, kFnSetAnim = 0x8225CEC0,
                   kFnOnGround = 0x82240348, kFnLoadMain = 0x82240B88, kFnSprLoad = 0x8225BF80;
// the game's own online test (enemysync.h kFnOnline, read only; & 0xFF: a session with more than one member): the AI
// copies' seeds (hodai_exe.h Services::online, AI_ENGINE_SHARED_RULES.md §1)
constexpr uint32_t kFnNetOnline = 0x8243F6D0;
// the AI's collision probes (the stage-guarded services a DLC enemy gets: x, y [, slopes] -> push, read only) and the
// DLC shot path of a stand-in's queue drain sub_82252A68 (index, a 460-byte heap block, the full shot's constructor)
constexpr uint32_t kFnWallL = 0x8225B080, kFnWallR = 0x8225B0C8, kFnFloor = 0x8225B150, kFnShotIndex = 0x82486AB0,
                   kFnShotMake = 0x8248DB90, kShotSize = 0x1CC, kShotRoom = 0x4000;
// the cell type query sub_823C31D8(stage, x, y) (a leaf that only reads the stage's layers), the stage pointer the
// probe services load (lis r10,0x8292; lwz r10,-0x26E8(r10)), and the slope sets the wall loop asks (sub_82245998 /
// sub_82245A80, whose values hodai_exe.h's slope() holds)
constexpr uint32_t kFnCell = 0x823C31D8, kStageVar = 0x8291D918, kFnSlopeA = 0x82245998, kFnSlopeB = 0x82245A80;
// the floor query sub_823C2D80(x, y, out, fall through) itself (for a clone with +300 set: sub_82243EA8 passes that
// flag as r6, the service 0x8225B150 passes 0), and the sprite's flip store sub_8225C258 (vt+0x70: stw r4,0x30(r3);
// blr), called on the clone's own sprites when its AI turns it with its class's inline turn (hodai_exe.h flips;
// the face helpers and the classes' turn functions call it themselves)
constexpr uint32_t kFnFloorQ = 0x823C2D80, kFnSprFlip = 0x8225C258;
// format 2 (hodai_exe.h Services, ExeHost::ext), each checked at the first stage, fail closed: the game's positional
// sound sub_82250AD8(id, x, y); the sprite's vt+0x50 scale sub_8225C100; IsWaterAt sub_823C2340(x, y); the line test
// sub_8224E890(&a, &b) (f1 0.0 when clear); the particle of the Axe Knight's dust (its vt+0xB0 sub_822F5180: a 0x90-byte
// block from the heap holder's +0x30, sub_8222DD18(obj, f1 65535, &params), its vt+0x18(obj, &pos), sub_822328E8(&handle,
// obj), its vt+0(obj, 1) when the handle is -1); the game state's difficulty byte (sub_82223348 builds the state at
// 0x82933588 once; +0xFC4)
constexpr uint32_t kFnSound = 0x82250AD8, kFnSprScale = 0x8225C100, kFnWater = 0x823C2340, kFnSight = 0x8224E890,
                   kFnFxMake = 0x8222DD18, kFnFxReg = 0x822328E8, kFxVtable = 0x821E08C8, kFxSize = 0x90,
                   kHardVar = 0x82933588 + 0xFC4;
constexpr size_t kMaxClones = 64;
static const char* const kNoSprites[] = {"ent", "final", "buer", "troop",   // (no generic sprite path: not in v1)
                                         "fafni", "puppet", "last", "brau", "death", "asyu", "x1dr00"};   // (the bosses: data only)
// the base-game bosses: data only (no AI, sprites or gravity of their own), boss settings only ("poke" lines: their boss
// byte +0xEC cleared, a mini-boss; Gergoth's fall done +0xF3C1 set, he keeps the floor)
static const char* const kDataOnly[] = {"fafni", "puppet", "last", "brau", "death", "asyu", "x1dr00"};
// Dracula's controller (x1dr00): the spawn 0x8224C478 gives the placed "x1dr00" a block of three net ids by its name
// (0x8224C6D0..C6EC, 0x8224C810..C830: +0xF3A4 = the manager's counter +0x288, counter += 3; its first update hands
// +0xF3A4, +1, +2 to DRA3, x1dr01 and the fighter as their +0x228). A copy's name is not "x1dr00", so the spawn gives it
// one id at +0x228 and leaves +0xF3A4 at its constructor's 0: the three forms would get ids 0, 1 and 2 (0 is "none",
// 1 and 2 belong to other enemies), which breaks them online. bcx_factory gives a copy its block (the same writes, before
// the spawn's own: then the spawn gives the controller the next id), only on the spawn's call (its return address)
constexpr uint32_t kDraNetIds = 0xF3A4, kMgrNetCounter = 0x288, kSpawnFactoryRet = 0x8224C6AC;
// classes whose code registers no collision points or box of its own (a scan of the 43 classes' own code and inherited
// vt+104 for calls of sub_82243A78 / 82243AC0 / 82243B08 / 82243B90, ENEMY_AI.md 4.5): "walls" does nothing on them
static const char* const kNoCollision[] = {"majo", "spec00", "sf_bor", "imp", "maze", "frdm", "thdm", "sedm", "boosk",
                                           "oferia", "wdrag", "amala", "armc02", "fu_he", "harpy"};
// classes whose step (vt+0x74) is their own, without the game's 8 px a frame cap: frank's sub_82316CC8 (every other
// class has sub_82241F10, a scan of the 43 vtables): the engine neither caps its speed nor solves its jump with the cap
static const char* const kNoStepCap[] = {"frank"};
// How each class's own code turns it (ENEMY_AI.md 4.5 "Turning": each class's code read for the face helpers
// sub_82242A88 / sub_82242960, vt+0x70 calls on its sprites and +120/+124 stores, 2026-11-15; round 43 added the
// fields its turns write and the classes whose only turn code is their activation). The engine turns a clone with
// the same code (hodai_exe.h ExeHost::turn_to, ClassInfo::turn):
//   face   its own code turns through the face helpers: sub_82242A88 is called on the clone (cyupa then copies
//          +260's first flip onto +244's first, 0x822FE2C4..0x822FE2F8; mimi00's own face function 82336A30 makes the
//          same stores but -0.0 in +124 facing left; succ's own flips in 0x82355E58 also set +0xF40C = +-1.0 with
//          the flip, which the engine's turn writes too; maze's think re-derives its parts every frame: maze sync)
//   fn     a turn function of its own, side in f1 (frank sub_82316D90: +260's first two and +244's first, its side
//          +0xF3F0; frdm / thdm / sedm sub_8234EEB8: +260's and +244's first, its side +0xF3C0, the object at
//          +0xF3A8's +0x28 and +0x10 bit 0): that function is called on the clone
//   flips  an inline turn: the same sprites flipped through their own vt+0x70 and the fields that turn writes with
//          the flip (side: halfh's walking direction, sakyu's kept flip, ...; evil's speed negated, YA_SK7's
//          +0xF458 cleared; fm68's vx in its walk state); state numbers set in the same block are the class's state
//          machine's, not the turn's, and are not written. Also the classes whose only turn code is their activation
//          (nirus, syoku, wdrag, oferia: its flips of the lists from +120, and their side fields), buer, whose turn
//          (inline in its think) is copied (its own vector +0xF3A8, +0xF3BC, vx, its table in its states 2 / 3), and
//          pros, whose own turn 82346618 picks its target's side and so is copied store by store (EXTRA_PROS)
//   none   boosk and ent (TurnMore::no_turn): their own code never turns them after the activation (boosk's changes of
//          direction are rotations: its corners set +0xF3B4 and +0xF3D7, sub_822FB180 rotates +0xF3BC toward it and
//          sets the angle +0xF3D8 on its sprites through vt+0x64, its flip set once; ent's activation sets its side
//          and model mirror once), so as the DLC engine's NO_FLIP bases nothing of them is turned or written: the AI
//          keeps its own side (hodai_exe.h Enemy::side), read from the class at its start (their sites below)
//   base   no turn code of its own (its body is never turned by its code): the base class's face helper sub_82242A88
// A class's walk is part of its turn where its code ties them (the axe knight's +0xF3C0 and turn timer, fm68's vx and
// timers, pros's state-6 walk, evil's speed, buer's direction), so a class that faces its walk keeps the AI's side by
// itself (game items 58 / fm68); boosk, buer and ent have no face-helper fallback (it would flip a sprite they don't
// draw)
// Each class's sites are checked at the first stage (fail closed: a word that differs or can't be read turns that
// class back to the base face helper); `word` 0 = a bl to `fn`.
constexpr uint32_t kFnFaceTo = 0x82242A88, kFnFaceVel = 0x82242960, kFnSprGetFlip = hodexe::kFnSprGetFlip,
                   kFnSprPos = 0x822400E0, kFnSprPlace = 0x82271ED0, kFnSprOffSet = 0x82240070,
                   kFnFrankTurn = 0x82316D90, kFnDmTurn = 0x8234EEB8, kFnHandleObj = 0x82232BA0,
                   kFnSprOff = 0x82281500, kFnProsPart = 0x82250A78, kFnSprShow = hodexe::kFnSprShow;
constexpr uint32_t kLwzVt70 = 0x816B0070;   // lwz r11,0x70(r11): a sprite's vt+0x70 loaded for the call
static constexpr uint32_t bl_word(uint32_t pc, uint32_t target) { return 0x48000001u | ((target - pc) & 0x03FFFFFCu); }
struct TurnSite { uint32_t at, word; };
using CI = hodexe::ClassInfo;
enum { TF_COPY_B0 = 1, TF_AXE = 2, TF_MAZE = 4, TF_DM = 8 };   // (TF_DM: ClassInfo::dm_sync, with kDmSync's words)
// what a few classes need beyond the common fields (hodai_exe.h ClassInfo: its defaults when absent)
struct TurnMore {
  uint32_t face_list = 260, face_idx = 0, face_field = 0, right_byte = 0;
  int8_t pol120 = 1;
  bool no_helper = false, no_turn = false;
  uint32_t state_off = 0, busy_states = 0, pc_list = 0, pc = 0, pc_states = 0;
  uint32_t walk_off = 0, walk_states = 0;   // (hodai_exe.h ClassInfo::walk_off: evil's +0xF3C8 in its state 1)
};
struct TurnClass {
  const char* name;
  uint8_t kind;
  uint32_t pa, pb;      // the sprites its turn flips: bit i = sprite i of +260 / +244 (CI::kAll: the whole list)
  uint8_t extra, flags; // CI::EXTRA_*, TF_*
  uint32_t right;       // the flip value its art is drawn facing right with
  CI::Side side[CI::kSides];   // the fields its turn writes with the flip (hodai_exe.h ExeHost::side_stores)
  uint32_t fn;
  TurnSite site[28];
  const TurnMore* more;
};
constexpr uint32_t kA = CI::kAll;
constexpr uint8_t F32 = CI::SIDE_F32, FLIP = CI::SIDE_FLIP, SIGN = CI::SIDE_SIGN, NEG = CI::SIDE_NEG,
                  ZERO = CI::SIDE_ZERO, SET = CI::SIDE_SET, SUB = CI::SIDE_SUB;
constexpr uint32_t kState0 = 1u << 0, kState1 = 1u << 1;
// halfh: its +120 > 0 is left (its activation 0x8232E910..0x8232E9C0 flips every sprite to 2, its left, when +120 >=
// 0.0; its think starts +0xF58C = -(+120), 0x823243F0..0x82324448)
static const TurnMore kMoreHalfh = {.pol120 = -1};
// the axe knight and fm68: their state +0xF3A4 (their thinks' switches 0x822F35BC / 0x822E1144)
static const TurnMore kMoreF3A4 = {.state_off = 0xF3A4};
// evil: its state +0xF3A4 (its think's switch 0x822DD1D8..0x822DD1E8, state 1 = sub_822DD730 at 0x822DD234), whose wall
// bounce (its check sub_822DEA40 at 0x822DD750, at its box's edge on +0xF3C8's side, 0x822DEAA8..0x822DEAE0) negates vx
// and its speed +0xF3C8 (0x821F8A50's -1.0, 0x822DD770 / 0x822DD77C / 0x822DD7A8, stores 0x822DD7E8 / 0x822DD7EC) and
// draws nothing: in state 1 the side it goes is +0xF3C8's sign (> 0 right, as its check reads it)
static const TurnMore kMoreEvil = {.state_off = 0xF3A4, .walk_off = 0xF3C8, .walk_states = kState1};
// pros: its state +0x127DC (its think's switch 0x82343ACC, the offset at 0x8234392C)
static const TurnMore kMorePros = {.state_off = 0x127DC};
// dula00: its state +0xF3B8 (its think's switch 0x82305A7C, 21 states from the table 0x821DF330); 9 plays animation 6
// and goes to 10, which toggles the flip at animation 6's midpoint (0x82306D24..0x82306DF0) and goes to 7. An AI turn
// waits there; a held side is turned once dula00 is out of them (hodai_exe.h keep_hold)
static const TurnMore kMoreDula = {.state_off = 0xF3B8, .busy_states = (1u << 9) | (1u << 10)};
// boosk: its third sprite of +260 is the one its activation draws (0x822F74F4..0x822F7598: flip 2 when +0xF3B4 > 0.0
// and its placement byte +0xF3AC is 0, or +0xF3B4 < 0.0 and +0xF3AC is set; its vt+0x88 copies that flip onto +244's
// first, 0x822F97BC..0x822F9888); +260's first is never turned by its code. Never turned (no_turn): the third
// sprite's drawn side is only read, for the AI's side at its start
static const TurnMore kMoreBoosk = {.face_idx = 2, .right_byte = 0xF3AC, .no_helper = true, .no_turn = true};
// buer: its three sprites are in its own vector +0xF3A8 (its vt+8 0x822C970C..0x822C97C8), +260 is not used; its side
// is +0xF3BC (its activation 0x822C99C8..0x822C9A08: -1.0 when +120 < 0.0), which its turn negates and its second
// sprite follows in states 2 / 3 (+0xF3A4)
static const TurnMore kMoreBuer = {.face_field = 0xF3BC, .no_helper = true, .state_off = 0xF3A4, .pc_list = 0xF3A8,
                                   .pc = 1u << 1, .pc_states = (1u << 2) | (1u << 3)};
// ent: no sprite of its own; its side +0x13414 and its model object's mirror flags, set once by its activation
// 0x8230A950 and never by its think: never turned (no_turn), its side only read for the AI's side at its start
static const TurnMore kMoreEnt = {.face_field = 0x13414, .no_helper = true, .no_turn = true};
static const TurnClass kTurn[] = {
    // face: the call sites read in each class's own code
    {"zombi", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x8236EBD0, 0}, {0x8236F3E8, 0}}, nullptr},
    {"ya_skl", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x8236E2F4, 0}, {0x8236E4E4, 0}}, nullptr},
    // (the axe knight: its think's preamble re-derives side and shield from the flip every frame: TF_AXE. Its walk
    // state 1 (0x822F3648..): the preamble walks vx = +0xF3C0 * +0xF400 on the ground (0x822F338C, 0x822F33A4,
    // vmulfp128 0x822F33EC, std 0x822F34A4), state 1 faces by vx every frame (bl sub_82242960 0x822F37C4) and its wall
    // turn negates +0xF3C0 (0x822F3738 / vxor128 0x822F3760 / 0x822F376C): an AI turn in state 1 gives +0xF3C0 its
    // side, so it walks the way it is drawn and its own facing keeps it (game item 58's flick); the state +0xF3A4.
    // Both of its state-1 turns take 5.0 off its turn timer +0xF3FC (r30 = obj+0xF3FC 0x822F3650 / 0x822F365C; 5.0
    // from 0x821D8700 via r28 0x822F36C4 / 0x822F36CC / 0x822F36D0; the timer turn's fsubs 0x822F3728, the wall
    // turn's 0x822F3780, the store 0x822F3784): an AI turn there does too, so its timer turn does not follow it)
    {"axe_am", CI::TURN_FACE, 1, 0, 0, TF_AXE, 2, {{0xF3C0, SIGN, kState1}, {0xF3FC, SUB, kState1, 5.0f}}, kFnFaceTo,
     {{0x822F385C, 0}, {0x822F421C, 0}, {0x822F338C, 0x6157F3C0}, {0x822F33A4, 0x7DBFBC2E}, {0x822F33EC, 0x17FEF8B5},
      {0x822F34A4, 0xF97F0080}, {0x822F3738, 0x7DBFBC2E}, {0x822F3760, 0x17FEFB35}, {0x822F376C, 0x7DBFBD2E},
      {0x822F37C4, bl_word(0x822F37C4, kFnFaceVel)}, {0x822F35B8, 0x3AB5F3A4}, {0x822F35BC, 0x81750000},
      {0x822F3650, 0x3FDF0001}, {0x822F365C, 0x3BDEF3FC}, {0x822F36C4, 0x3D60821E}, {0x822F36CC, 0x3B8BDF30},
      {0x822F36D0, 0xC01CA7D0}, {0x822F3728, 0xEC0D0028}, {0x822F3780, 0xEC0C0028}, {0x822F3784, 0xD01E0000},
      {0x821D8700, 0x40A00000}},
     &kMoreF3A4},
    {"armc02", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceVel, {{0x822C8B8C, 0}}, nullptr},
    {"eye", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceVel, {{0x822CC858, 0}}, nullptr},
    {"harpy", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x822D396C, 0}, {0x822D3B10, 0}}, nullptr},
    {"grasha", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x823213F8, 0}}, nullptr},
    {"matan0", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x8232F5A4, 0}}, nullptr},
    // (maze: its face calls; its think's preamble 0x82332354..0x8233260C: the first sprite's vt+0x74, the side
    // factor +0xF4A8 from 1.0 / -1.0 (0x82102FDC / 0x821030C8 off r22 = 0x82103B00), 3.0 (0x821BE748 off r27), the
    // place call of +260's third sprite (li r6,0 / li r5,2, vsubfp128, bl sub_82271ED0), the four vt+0x70 loads of
    // its loops over +244 and +260 from the second on (mr r28,r19 = 1), 0.0 compared (0x821030C4))
    {"maze", CI::TURN_FACE, 1, 0, 0, TF_MAZE, 2, {}, kFnFaceTo,
     {{0x82333328, 0}, {0x823335D0, 0}, {0x82332380, 0x816B0074}, {0x82332394, 0x3ACB3B00}, {0x82332398, 0x3B5AF4A8},
      {0x823323A0, 0xC016F4DC}, {0x823323A4, 0xC3F6F5C8}, {0x823323EC, 0xC01BD508}, {0x82332440, 0x38C00000},
      {0x82332448, 0x38A00002}, {0x82332450, 0x17FFF075}, {0x82332478, bl_word(0x82332478, kFnSprPlace)},
      {0x823324D4, kLwzVt70}, {0x8233251C, kLwzVt70}, {0x823325E4, kLwzVt70}, {0x82332554, 0x7E7C9B78}}, nullptr},
    {"minoHD", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x823380A4, 0}}, nullptr},
    {"sf_bor", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x82352FD8, 0}}, nullptr},
    // (succ: its face calls; its own flips' +0xF40C store in 0x82355E58: r30 = 0x821030C8, lfs f0,-0xEC(r30) (1.0)
    // with flip 2, lfs f0,0(r30) (-1.0) with flip 0, ori r11,r11,0xF40C, stfsx f0,r31,r11, at both sites)
    {"succ", CI::TURN_FACE, 1, 0, 0, 0, 2, {{0xF40C, F32}}, kFnFaceTo,
     {{0x82356E6C, 0}, {0x82356FE4, 0}, {0x8235612C, 0x3BCB30C8}, {0x82356354, 0xC01EFF14}, {0x82356394, 0xC01E0000},
      {0x8235639C, 0x616BF40C}, {0x823563A0, 0x7C1F5D2E}, {0x82356600, 0x3BCB30C8}, {0x82356648, 0xC01EFF14},
      {0x82356688, 0xC01E0000}, {0x82356690, 0x616BF40C}, {0x82356694, 0x7C1F5D2E}}, nullptr},
    // (cyupa: its face call, then lwz r11,0x74(r11) on +260's first and lwz r11,0x70(r30) on +244's first)
    {"cyupa", CI::TURN_FACE, 1, 0, 0, TF_COPY_B0, 2, {}, kFnFaceTo,
     {{0x822FE2B8, 0}, {0x822FE2DC, 0x816B0074}, {0x822FE2E8, 0x817E0070}}, nullptr},
    // (mimi00: its own face function's flip and std r30,0x78(r31))
    {"mimi00", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, 0, {{0x82336B74, kLwzVt70}, {0x82336B80, 0xFBDF0078}}, nullptr},
    // fn: the call site of its own turn function in its code; the side field the function writes (written with the
    // flips alone when the function can't be called)
    {"frank", CI::TURN_FN, 3, 1, 0, 0, 2, {{0xF3F0, F32}}, kFnFrankTurn, {{0x82318080, 0}}, nullptr},
    {"frdm", CI::TURN_FN, 1, 1, CI::EXTRA_DM_PART, TF_DM, 2, {{0xF3C0, F32}}, kFnDmTurn, {{0x8231C688, 0}}, nullptr},
    {"thdm", CI::TURN_FN, 1, 1, CI::EXTRA_DM_PART, TF_DM, 2, {{0xF3C0, F32}}, kFnDmTurn, {{0x8235F2B0, 0}}, nullptr},
    {"sedm", CI::TURN_FN, 1, 1, CI::EXTRA_DM_PART, TF_DM, 2, {{0xF3C0, F32}}, kFnDmTurn, {{0x8234D8A8, 0}}, nullptr},
    // flips: the vt+0x70 loads of its inline turn and the stores made with it. halfh's think 0x82323EB0..0x82323F68:
    // +260's and +244's first; its walking direction +0xF58C (r30 = obj+0xF58C at 0x82323D98 / 0x82323DA4, r29 =
    // 0x821030C8 at 0x82323DC4 / 0x82323DCC): 1.0 (lfs f0,-0xEC(r29)) with flip 0, -1.0 (lfs f0,0(r29)) with flip 2,
    // stfs f0,0(r30) at 0x82323F5C; its walk vx = +0xF58C * 240 (0x82324104..0x82324134): flip 0 is going right. Its
    // +120 the other way (kMoreHalfh): the activation's +120 load and compare, the think's -(+120) (lfs f0,0x78(r31),
    // vxor128, stfs f0,0(r10) with r10 = +0xF58C)
    {"halfh", CI::TURN_FLIPS, 1, 1, 0, 0, 0, {{0xF58C, F32}}, 0,
     {{0x82323EC0, kLwzVt70}, {0x82323EF0, kLwzVt70}, {0x82323F18, kLwzVt70}, {0x82323F48, kLwzVt70},
      {0x82323D98, 0x3FDF0001}, {0x82323DA4, 0x3BDEF58C}, {0x82323DC4, 0x3D408210}, {0x82323DCC, 0x3BAA30C8},
      {0x82323EFC, 0xC01DFF14}, {0x82323F54, 0xC01D0000}, {0x82323F5C, 0xD01E0000}, {0x8232E920, 0xC0030078},
      {0x8232E958, 0x40980008}, {0x8232E9AC, 0x38800002}, {0x82324400, 0x394AF58C}, {0x82324424, 0xC01F0078},
      {0x8232443C, 0x17FEFB35}, {0x82324448, 0xD00A0000}}, &kMoreHalfh},
    // (evil 822DD9F0: both flips, ori r28,r10,0xF3C8 for its speed, negated with each turn)
    {"evil", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {{0xF3C8, NEG}}, 0,
     {{0x822DDAFC, kLwzVt70}, {0x822DDB5C, kLwzVt70}, {0x822DDAD4, 0x615CF3C8}, {0x822DD1D8, 0x616BF3A4},
      {0x822DD1E0, 0x2B0B0001}, {0x822DD1E8, 0x419A0044}, {0x822DD234, bl_word(0x822DD234, 0x822DD730)},
      {0x822DD750, bl_word(0x822DD750, 0x822DEA40)}, {0x822DD770, 0xC01F0080}, {0x822DD77C, 0x396B8A50},
      {0x822DD794, 0x3D1F0001}, {0x822DD7A8, 0x3908F3C8}, {0x822DD7E8, 0xD19F0080}, {0x822DD7EC, 0xD1A80000},
      {0x822DEAA8, 0x616BF3C8}, {0x822DEAB4, 0x7DBE5C2E}, {0x822DEADC, 0xFF0D0000}, {0x822DEAE0, 0x41980008},
      {0x821F8A50, 0xBF800000}},
     &kMoreEvil},
    {"majo", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0, {{0x822E87EC, kLwzVt70}}, nullptr},
    {"fu_sg", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0, {{0x822E3318, kLwzVt70}}, nullptr},
    {"snip0", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0, {{0x822E4B84, kLwzVt70}, {0x822E511C, kLwzVt70}}, nullptr},
    // (YA_SK7 822EBDD8: the flip, ori r30,r10,0xF458 and stbx r11,r31,r30)
    {"YA_SK7", CI::TURN_FLIPS, 1, 0, CI::EXTRA_CLR_PENDING, 0, 2, {}, 0,
     {{0x822EBEC0, kLwzVt70}, {0x822EBE7C, 0x615EF458}, {0x822EBED4, 0x7D7FF1AE}}, nullptr},
    // (imp: its inline flip, and sub_822428D8(obj, flip, 0, 0) at 0x8232D064 / 0x8232D224: +260's first too)
    {"imp", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0, {{0x8232B8A0, kLwzVt70}}, nullptr},
    // (dula00: its turn is states 9 / 10 (kMoreDula): the toggle 0x82306DC8, state 10 set after animation 6 starts
    // (li r11,10 0x82306D1C); its state switch: r24 = +0xF3B8 (0x82305A64), 20 the last state (0x82305AA0), the table
    // 0x821DF330 (0x82305AA8 / 0x82305AB0) of offsets from 0x82305AD0 (0x82305AB8 / 0x82305ABC), its entries 8..11.
    // An AI turn never plays animation 6: outside 9 / 10 it would cut that state's animation, and in 9 / 10 the AI
    // waits for its own turn; a side held then (mode 1) is turned once it is out of them, not dropped by its own
    // state change from 10 to 7)
    {"dula00", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0,
     {{0x82306DC8, kLwzVt70}, {0x82306D1C, 0x3960000A}, {0x82305A64, 0x3B18F3B8}, {0x82305AA0, 0x2B0B0014},
      {0x82305AA8, 0x3D80821E}, {0x82305AB0, 0x398CF330}, {0x82305AB8, 0x3D808230}, {0x82305ABC, 0x398C5AD0},
      {0x821DF340, 0x0E0C1220}, {0x821DF344, 0x12541328}}, &kMoreDula},
    // (sakyu: its think's turn 0x82348158 (li r10,2; ori r11,r11,0xF3CC; stwx r10,r31,r11 / stwx r29 with r29 = 0
    // from 0x82348068) and its activation's 0x823478E4 (stwx r28 with r28 = 0 from 0x82347794 / li r10,2 and stwx
    // r10): +0xF3CC = the flip drawn; its state handlers 82348600 / 823489B0 flip without it, and 82348600 compares
    // the flip with +0xF3CC to notice a turn it did not make (0x82348710..0x8234874C))
    {"sakyu", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {{0xF3CC, FLIP}}, 0,
     {{0x82348158, kLwzVt70}, {0x82348170, 0x39400002}, {0x82348174, 0x616BF3CC}, {0x82348178, 0x7D5F592E},
      {0x82348068, 0x3BA00000}, {0x8234818C, 0x616BF3CC}, {0x82348190, 0x7FBF592E}, {0x823478E4, kLwzVt70},
      {0x82347794, 0x3B800000}, {0x823478FC, 0x616BF3CC}, {0x82347900, 0x7F9F592E}, {0x82347914, 0x39400002},
      {0x82347918, 0x616BF3CC}, {0x8234791C, 0x7D5F592E}}, nullptr},
    {"disk00", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0, {{0x822DC12C, kLwzVt70}}, nullptr},
    // (fm68: its think flips +260's first by vx in states 0 / 1 every frame (0x822DF770 state, 0x822DF78C vx,
    // 0x822DF7FC vt+0x70); its walk state 1 (sub_822E0190, called at 0x822E1190 from its switch on +0xF3A4,
    // 0x822E1140) keeps walking at vx and turns at a wall with vx times (-1, ..) (0x822E0504, 0x821F8A50 at 0x822E051C,
    // vmulfp128 0x822E0530, 0x822E053C) and its re-aim timer +0xF3CC = 0.0 (r27 0x822E01EC, f30 from 0x821030C4 via
    // 0x822E01F0 / 0x822E0208, 0x822E0540): an AI turn in state 1 does the same, so its own flip keeps the side
    // (game item fm68's flicker); its other turn site 0x822E0740. Its think faces by vx in state 0 too (cmpwi 1 /
    // cmpwi 0, 0x822DF778 / 0x822DF780), and its state 0 (sub_822E0018, called at 0x822E1180) turns at a wall or when
    // its timer +0xF3BC (r30 0x822E0088 / 0x822E0094) runs out: vx times (-1, ..) (0x822E0134 0x821F8A50, vmulfp128
    // 0x822E0154, 0x822E0164) and +0xF3BC = 4.0 (0x821C070C via 0x822E0148 / 0x822E0160, 0x822E0168): an AI turn in
    // state 0 does the same, so it never walks one way drawn the other)
    {"fm68", CI::TURN_FLIPS, 1, 0, 0, 0, 2,
     {{128, SIGN, kState0 | kState1}, {0xF3CC, ZERO, kState1}, {0xF3BC, SET, kState0, 4.0f}}, 0,
     {{0x822E0740, kLwzVt70}, {0x822DF770, 0x616BF3A4}, {0x822DF78C, 0xC01F0080}, {0x822DF7FC, kLwzVt70},
      {0x822E1140, 0x616BF3A4}, {0x822E1190, bl_word(0x822E1190, 0x822E0190)}, {0x822E01EC, 0x3B7BF3CC},
      {0x822E01F0, 0x3BCB30C8}, {0x822E0208, 0xC3DEFFFC}, {0x822E0504, 0xC01F0080}, {0x822E051C, 0x396B8A50},
      {0x822E0530, 0x17FFF0B5}, {0x822E053C, 0xD01F0080}, {0x822E0540, 0xD3DB0000}, {0x821F8A50, 0xBF800000},
      {0x822DF778, 0x2F0B0001}, {0x822DF780, 0x2F0B0000}, {0x822E1180, bl_word(0x822E1180, 0x822E0018)},
      {0x822E0088, 0x3FDF0001}, {0x822E0094, 0x3BDEF3BC}, {0x822E0134, 0x396B8A50}, {0x822E0154, 0x17FFF0B5},
      {0x822E0164, 0xD1BF0080}, {0x822E0148, 0x3D00821C}, {0x822E0160, 0xC008070C}, {0x822E0168, 0xD01E0000},
      {0x821C070C, 0x40800000}},
     &kMoreF3A4},
    // flips, from the activation (their only turn code): nirus 8233E1E8 flips every sprite of +260, then of +244, to
    // 2 when +120 >= 0.0 (lfs f0,0x78(r3); 0.0 at 0x821030C4)
    {"nirus", CI::TURN_FLIPS, kA, kA, 0, 0, 2, {}, 0,
     {{0x8233E290, kLwzVt70}, {0x8233E304, kLwzVt70}, {0x8233E368, kLwzVt70}, {0x8233E3DC, kLwzVt70},
      {0x8233E1FC, 0xC0030078}, {0x8233E228, 0xC00930C4}}, nullptr},
    // (syoku 8235A178: +120 > 0.0: +260's first and +244's first nine (cmplwi r30,9) 0 and +0xF3B8 = 1.0 (lfs f0,
    // -0xEC(r29), r29 = 0x821030C8), else 2 and -1.0: flip 0 is facing right; its +120 > 0 is right, as the others')
    {"syoku", CI::TURN_FLIPS, 1, 0x1FF, 0, 0, 0, {{0xF3B8, F32}}, 0,
     {{0x8235A438, kLwzVt70}, {0x8235A464, kLwzVt70}, {0x8235A4A8, kLwzVt70}, {0x8235A478, 0x2B1E0009},
      {0x8235A4BC, 0x2B1E0009}, {0x8235A3D4, 0x3BAB30C8}, {0x8235A3F4, 0xC01F0078}, {0x8235A480, 0xC01DFF14},
      {0x8235A4C4, 0xC01D0000}, {0x8235A4D4, 0x616BF3B8}, {0x8235A4D8, 0x7C1F5D2E}}, nullptr},
    // (wdrag 823684B0: flip = +120 < 0.0 ? 0 : 2, kept in +0xF3AC (stw r4,0(r30), r30 = obj+0xF3AC), +260's first and
    // +244's first flipped to it)
    {"wdrag", CI::TURN_FLIPS, 1, 1, 0, 0, 2, {{0xF3AC, FLIP}}, 0,
     {{0x82368634, kLwzVt70}, {0x82368668, kLwzVt70}, {0x823685C4, 0xC01F0078}, {0x82368604, 0x3BDEF3AC},
      {0x82368610, 0x909E0000}, {0x8236865C, 0x809E0000}}, nullptr},
    // (oferia 823403B0: both whole lists as nirus; its think's preamble keeps +0xF57C = 1.0 / -1.0 from the first
    // sprite's flip (0x82340F18..0x82340F3C), toggles that sprite (0x823417C8) and copies the flip onto +244's first
    // (0x82341474) in its states)
    {"oferia", CI::TURN_FLIPS, kA, kA, 0, 0, 2, {{0xF57C, F32}}, 0,
     {{0x82340458, kLwzVt70}, {0x823404CC, kLwzVt70}, {0x82340530, kLwzVt70}, {0x823405A4, kLwzVt70},
      {0x823403C4, 0xC0030078}, {0x82340F20, 0x3B8B3BC8}, {0x82340F24, 0x3B5AF57C}, {0x82340F2C, 0xC3DCF414},
      {0x82340F30, 0xC3FCF500}, {0x82340F34, 0xD3DA0000}, {0x82340F3C, 0xD3FA0000}, {0x823417C8, kLwzVt70},
      {0x82341474, kLwzVt70}}, nullptr},
    // (pros 82346618, copied store by store (hodai_exe.h ExeHost::pros_turn): its loops' vt+0x70 loads and bounds
    // (+244 0..3, +260 0..4 without 3), the early-out (cmpw r3,r28; ori r27,r11,0x2808), the object's handle +0x1281C
    // and stb r28,0x6C(r3), +0x127E8 (stdx r25), li r6,4 and bl sub_82281500, the clear stbx r11,r31,r27, the
    // activation's store of the handle; the rest in bcx_check_turns (pros_ok). Its state 6's walk after a turn that
    // turned (bl sub_82346618 0x82344028, +0x127E8 / +0x127F0 0x8234403C / 0x8234404C, vmulfp128 0x823440A4, std
    // 0x823440C4), its state +0x127DC (0x8234392C) and its switch's table 0x821DEED8 (0x82343AE0, offsets from
    // 0x82343B00 0x82343AEC; entries 6 / 7 0x821DEEE4). Its side field is that facing vector +0x127E8 (F32 on its x,
    // as its turn stores it): its own turn toward its target in state 6 changes it, which ends a hold)
    {"pros", CI::TURN_FLIPS, 0x17, 0xF, CI::EXTRA_PROS, 0, 2, {{0x127E8, F32}}, 0,
     {{0x8234679C, kLwzVt70}, {0x823467F0, kLwzVt70}, {0x823467AC, 0x2F1E0004}, {0x823467B8, 0x2F1E0003},
      {0x82346800, 0x2F1E0005}, {0x82346744, 0x7F03E000}, {0x82346748, 0x617B2808}, {0x8234680C, 0x616B281C},
      {0x82346824, bl_word(0x82346824, kFnHandleObj)}, {0x82346830, 0x9B83006C}, {0x82346844, 0x616B27E8},
      {0x8234684C, 0x7F3F592A}, {0x8234683C, 0x38C00004}, {0x82346850, bl_word(0x82346850, kFnSprOff)},
      {0x8234685C, 0x7D7FD9AE}, {0x82343320, 0x916A0000}, {0x82344028, bl_word(0x82344028, 0x82346618)},
      {0x8234403C, 0x396B27E8}, {0x8234404C, 0x610827F0}, {0x823440A4, 0x17FEF8B5}, {0x823440C4, 0xF97F0080},
      {0x8234392C, 0x616B27DC}, {0x82343AE0, 0x398CEED8}, {0x82343AEC, 0x398C3B00}, {0x821DEEE4, 0x04E8066C}},
     &kMorePros},
    // (boosk, kMoreBoosk, never turned: the sites of what its AI side is read from at the AI's start. Its vt+8
    // (0x822F70C0) copies +120 / +124 to +0xF3B4 / +0xF3B8 (0x822F7140..0x822F7154); its activation: r26 = +0xF3AC
    // (0x822F7300), +0xF3B4 splat (0x822F74F4 / 0x822F7500), vcmpgtfp128. +0xF3B4 > 0 (0x822F7518) / 0 > +0xF3B4
    // (0x822F754C), the byte (0x822F7528 / 0x822F755C), more than 2 sprites (0x822F7578), li r4,2, the third sprite
    // (lwz r3,8(r11)) and its vt+0x70. Its think crawls along surfaces: its corners set +0xF3B4 to axis vectors and
    // +0xF3D7, and sub_822FB180 rotates +0xF3BC toward +0xF3B4, adding the angle to +0xF3D8 that its sprites take
    // through vt+0x64. Its placement sub_822FA258 (+0xF3BC = +0xF3B4, state 1 on a floor, 2 on a ceiling, 3 / 4 on
    // walls) would accept a crawl mirrored along a floor or ceiling, but only with its third sprite flipped, a flip
    // its own code never makes after the activation: so the AI turns nothing of it, as the DLC side's NO_FLIP bases)
    {"boosk", CI::TURN_FLIPS, 0, 0, 0, 0, 2, {}, 0,
     {{0x822F7140, 0x813F0078}, {0x822F714C, 0x394AF3B4}, {0x822F7150, 0x912A0000}, {0x822F7154, 0x910A0004},
      {0x822F7300, 0x3B5AF3AC}, {0x822F74F4, 0x614AF3B4}, {0x822F7500, 0x7C1F542E}, {0x822F7518, 0x1BDEF965},
      {0x822F754C, 0x1BFFF165}, {0x822F7528, 0x897A0000}, {0x822F755C, 0x897A0000}, {0x822F7578, 0x2B0B0002},
      {0x822F7584, 0x38800002}, {0x822F7588, 0x806B0008}, {0x822F7590, kLwzVt70}}, &kMoreBoosk},
    // (buer, kMoreBuer: its vt+8's vector +0xF3A8 (0x822C96F8); its activation's side (0x822C9A04 / 0x822C9A08); its
    // think's turn on a wall hit: r15 = +0xF3AC, r23 = +0xF3BC, r24 = +0xF3A4, r26 = +0xF3EC (0x822C9CAC..0x822C9CBC),
    // f30 -1.0 / f29 0.0 off r18 = 0x821037D8 (0x822C9C7C / 0x822C9C98 / 0x822C9CA0); +0xF3BC times f30 (0x822C9D6C /
    // 0x822C9D70 / 0x822C9E08); vx's sign flipped (vspltisw128 / vslw128 / vxor128, std 0x822C9E0C); in states 2 / 3
    // (0x822C9DA4 / 0x822C9E14) the second sprite (lwz r3,4(r11)) flipped to 2 (li r4,2) when +0xF3BC > 0.0, then
    // its table's five entries (0x822C9E44..0x822C9E58), both skipped outside them (beq 0x822C9E10, bne 0x822C9E18).
    // It is copied (the block is inline in its think, sub_822C9C58): its sparks and sound after it (0x822C9E60..
    // 0x822C9F28) are the wall's and are not made)
    {"buer", CI::TURN_FLIPS, 0, 0, CI::EXTRA_BUER, 0, 2, {{0xF3BC, SIGN}, {128, NEG}}, 0,
     {{0x822C96F8, 0x3BDEF3A8}, {0x822C9A04, 0x616BF3BC}, {0x822C9A08, 0x7C1F5D2E}, {0x822C9CAC, 0x610FF3AC},
      {0x822C9CB4, 0x60F7F3BC}, {0x822C9CB8, 0x60D8F3A4}, {0x822C9CBC, 0x609AF3EC}, {0x822C9C7C, 0x3A4B37D8},
      {0x822C9C98, 0xC3D2F8F0}, {0x822C9CA0, 0xC3B2F8EC}, {0x822C9D6C, 0x7C1FBC2E}, {0x822C9D70, 0xED8007B2},
      {0x822C9E08, 0x7D9FBD2E}, {0x822C9D64, 0x1BFF0774}, {0x822C9D80, 0x1BFFF8F5}, {0x822C9DB4, 0x17FEFB35},
      {0x822C9E0C, 0xF95F0080}, {0x822C9DA4, 0x2B0B0002}, {0x822C9E14, 0x2B0B0003}, {0x822C9E24, 0x38800002},
      {0x822C9E28, 0x806B0004}, {0x822C9E30, kLwzVt70}, {0x822C9E44, 0x39400005}, {0x822C9E50, 0xC00B000C},
      {0x822C9E54, 0xD00B0014}, {0x822C9E58, 0xD7AB0018}, {0x822C9E10, 0x419A000C}, {0x822C9E18, 0x409A0048}},
     &kMoreBuer},
    // (ent, kMoreEnt, never turned: the sites of what its AI side is read from at the AI's start, +0x13414. Its
    // activation 0x8230A950: +0x13414 = 1.0 (0x8230A95C / 0x8230A96C), -1.0 when +120 < 0.0
    // (0x8230A970 / 0x8230A9B0); facing right its model object +0x13454 (0x8230A9C8) +0x28 = 1 (0x8230A9D4) and +0x10
    // |= 1 (0x8230A9DC / 0x8230A9E0); its vt+8 builds that object: 0xE0 bytes (li r4,0xE0 0x8230A700), sub_823CECC0
    // (0x8230A718), stored at +0x13454 (0x8230A72C / 0x8230A734); sub_823CECC0's +0xC = 0x821F487C (0x823CECD0 /
    // 0x823CECE8 / 0x823CED04))
    {"ent", CI::TURN_FLIPS, 0, 0, 0, 0, 2, {}, 0,
     {{0x8230A95C, 0x394A3414}, {0x8230A96C, 0xD00A0000}, {0x8230A970, 0xC0030078}, {0x8230A9B0, 0xD1AA0000},
      {0x8230A9C8, 0x616B3454}, {0x8230A9D4, 0x912B0028}, {0x8230A9DC, 0x614A0001}, {0x8230A9E0, 0x914B0010},
      {0x8230A700, 0x388000E0}, {0x8230A718, bl_word(0x8230A718, 0x823CECC0)}, {0x8230A72C, 0x3BBD3454},
      {0x8230A734, 0x907D0000}, {0x823CECD0, 0x3D20821F}, {0x823CECE8, 0x3929487C}, {0x823CED04, 0x9123000C}},
     &kMoreEnt},
    // base (not listed): final, fu_he, spec00, amala, sf_une, troop (no turn of their body by their own code but the
    // face helper's: amala turns +260's first through sub_822428D8(obj, flip, 0, 0) at 0x822EFC88 / 0x822EFCAC /
    // 0x822F0310 / 0x822F033C, 2 while its aim byte +0xF7FC is 0, which it sets from its target's side before each use
    // (0x822EE3F4 / 0x822EFB9C): the face helper flips the same sprite the same way; spec00 copies a flip onto another
    // object in one state)
};
static const TurnClass* bcx_turn(int c) {
  for (auto& t : kTurn)
    if (!strcmp(t.name, kBaseClasses[c].name)) return &t;
  return nullptr;
}
// The classes whose own wall / ledge turns write a side field (hodai_exe.h ClassInfo::own_turns: only these, and only
// with collision of their own, have ExeHost::note_own look for their turns, so the block of target-relative facing,
// ExeHost::own_block, applies to them alone): fm68 (its states 0 / 1 negate vx at a wall or ledge, 0x822E0154 /
// 0x822E0530), the axe knight (its state 1 negates +0xF3C0, 0x822F3760), evil (its state-1 bounce negates +0xF3C8,
// 0x822DD7EC) and buer (its wall hit negates +0xF3BC, 0x822C9D70). Not halfh, whose turn (0x82323EB0..0x82323F68) is
// its timer +0xF598 running out (0x82323DB8..0x82323E44), nor the classes whose side fields follow their target. The
// Enemy Maker's note says the same list: hodlib/enemyai.BASE_GAME_OWN_TURN, a mirror that the base-clone tests compare
// with this array
static const char* const kOwnTurn[] = {"fm68", "axe_am", "evil", "buer"};
// Of those, the ones whose own check has no ledge probe (hodai_exe.h ClassInfo::own_wall_only): evil's sub_822DEA40
// asks only the wall queries at its hitbox's edge, so it never turns its walk in the air by itself, and its state-1
// walk is airborne all along (a hop, then a float about 7 px over the floor with gravity off: sub_822DD280 case 1,
// 0x822DD538..0x822DD668, and 0x822DD9D4): its walk, its own turns and the block are read in the air as on the ground.
// fm68's and the axe knight's checks have a ledge probe that finds no floor in the air (they turn every airborne frame)
static const char* const kOwnWallOnly[] = {"evil"};
// Of those, the states in which their own airborne checks are noise, no turns of theirs (hodai_exe.h
// ClassInfo::air_noise: ExeHost::air_side turns the walk back on landing only there, and only when the state did not
// change in the air): the axe knight's state 1 (its check sub_822F4EA8 at 0x822F36BC every frame, no airborne test; its
// face by vx at 0x822F37C4); fm68's states 0 and 1 (its check sub_822E18E0 at 0x822E010C / 0x822E04F8). The axe
// knight's state 2 (its cycle-end face 0x822F385C and re-aim of +0xF3C0 0x822F3A80) and state 3 sub-state 0 (its face
// 0x822F438C) turn it for real, also in the air
struct AirNoise { const char* name; uint32_t states; };
static const AirNoise kAirNoise[] = {{"axe_am", kState1}, {"fm68", kState0 | kState1}};
// Of those states, the timers whose own turn may come due on an airborne think (hodai_exe.h AirTimer, Services::air_tmr:
// ExeHost::air_timer_turn counts that frame's walk change as a real turn of its own, not undone on landing), with the
// words each depends on (checked at the first stage; any word off: no timer for that class, as before). The axe
// knight's state 1: dt (f29 = f1, 0x822F3310) added to +0xF3FC (0x822F365C, 0x822F3674..0x822F3684), past 5.0
// (0x821D8700 through r28 = 0x821DDF30, 0x822F36C4..0x822F36D8) with its speed field not above its limit (0x822F36E4 /
// 0x822F36E8) it turns once and takes 5.0 off (0x822F3728, stored 0x822F3784). fm68's state 0: dt (f30 = f1,
// 0x822E0038) taken off +0xF3BC (0x822E0094, 0x822E00B0 / 0x822E00B4), below 0.0 (f31 = 0x821030C4, 0x822E00AC;
// 0x822E0118..0x822E0120) it turns once and sets 4.0 (0x822E0160 / 0x822E0168). fm68's state 1 re-aim (1.0 s,
// +0xF3CC) is not here: its airborne check turns it again in the same think (hodai_exe.h air_timer_turn)
struct AirTimerClass { const char* name; hodexe::AirTimer t; TurnSite site[12]; };
static const AirTimerClass kAirTimer[] = {
    {"axe_am", {1, 0xF3FC, 5.0f, 1},
     {{0x822F3310, 0xFFA00890u}, {0x822F365C, 0x3BDEF3FCu}, {0x822F3674, 0xC1BE0000u}, {0x822F367C, 0xEDADE82Au},
      {0x822F3684, 0xD1BE0000u}, {0x822F36C4, 0x3D60821Eu}, {0x822F36CC, 0x3B8BDF30u}, {0x822F36D0, 0xC01CA7D0u},
      {0x822F36D4, 0xFF0D0000u}, {0x822F36D8, 0x40990058u}, {0x822F3728, 0xEC0D0028u}, {0x821D8700, 0x40A00000u}}},
    {"fm68", {0, 0xF3BC, 0.0f, -1},
     {{0x822E0038, 0xFFC00890u}, {0x822E0094, 0x3BDEF3BCu}, {0x822E00AC, 0xC3EAF698u}, {0x822E00B0, 0xEDADF028u},
      {0x822E00B4, 0xD1BE0000u}, {0x822E0118, 0xC01E0000u}, {0x822E011C, 0xFF00F800u}, {0x822E0120, 0x4098004Cu},
      {0x822E0160, 0xC008070Cu}, {0x822E0168, 0xD01E0000u}, {0x821030C4, 0x00000000u}, {0x821C070C, 0x40800000u}}},
};
// A class's own wall / ledge check (hodai_exe.h Services::own_check: ExeHost::note_own asks it on the side the class
// turned away from, to see whether it turned at a wall or a ledge, the user's rule: the game's own function, not a copy
// of its reach). Each is a read-only query when the object's +0x119 is 0 and the first sprite's vt+0x3C is
// sub_8223F8E0 (and, for fm68 and evil, its vt+0xE4 sub_8225D078), which ExeHost::own_check_at checks per call:
// round 47's audit of the whole call tree (every store goes to its own or its callers' stack frames; the stage pointer
// and two constants are read; no allocator, lock or system call), round 48's for evil's: ENEMY_AI.md 4.5. evil's own
// check also stands in for the fixed wall probe (it has no wall points). fm68's (and evil's) sub_823D4098 may clamp
// its first sprite's animation time (inner +0x14 / +0x68) as the class's own call would: own_check_at puts it back. The words:
// its calls and the loads its side and answer come from, of it and of each function under it that the audit relied
// on; any word not as known (or not readable): no own check for that class (the engine's probes, the last resort)
// the sprite world position (sub_822400E0) the checks call, with its index check and the loading-byte early-out
static const TurnSite kOwnPos[] = {
    {0x82240108, bl_word(0x82240108, 0x82240C18)}, {0x8224011C, 0x817E0108}, {0x8224012C, 0x81640000},
    {0x82240130, 0x816B003C}, {0x82240148, bl_word(0x82240148, 0x824D3CB8)}, {0x82240C24, 0x89630116},
    {0x82240C3C, bl_word(0x82240C3C, 0x82242798)}, {0x822427A4, 0x89630119}, {0x822427AC, 0x38600000},
    {0x822427B4, 0x4182011C}, {0x8223F8E8, 0x91630000}, {0x8223F8EC, 0x91430004}, {kSpriteVtable + 0x3C, 0x8223F8E0}};
// fm68's sub_822E18E0 (its states 0 and 1 call it, 0x822E010C / 0x822E04F8, and turn when it answers 1): the first
// sprite's frame (sub_823D4098, whose two stores into the sprite's inner object are the clamp), its world position
// twice, the frame's hitbox through the sprite's vt+0xE4 (sub_8225D078: its calls and its four stores into the out box
// on the caller's stack), vx's sign (lfs f0,0x80(r31) / fcmpu with 0.0), 8.0 (0x821C0328) past the box's right or left
// edge, the wall queries sub_823C2720 / sub_823C2468 there (any push: 1) and the cell under it (sub_823C31D8: 0 is a
// ledge, 1)
static const TurnSite kOwnFm68[] = {
    {0x822E010C, bl_word(0x822E010C, 0x822E18E0)}, {0x822E04F8, bl_word(0x822E04F8, 0x822E18E0)},
    {0x822E18F4, 0x81630108}, {0x822E1900, 0xA08B0008}, {0x822E1904, 0x806B0004},
    {0x822E1908, bl_word(0x822E1908, 0x823D4098)}, {0x822E1924, bl_word(0x822E1924, 0x822400E0)},
    {0x822E1940, bl_word(0x822E1940, 0x822400E0)}, {0x822E1964, 0x816B00E4}, {0x822E1974, 0xC01F0080},
    {0x822E19A4, 0xFF0D6000}, {0x822E19B4, 0x3D60821C}, {0x822E19B8, 0x396B0328}, {0x822E19BC, 0xC0AB0000},
    {0x822E19C4, 0xE941007A}, {0x822E19D8, 0xEDAD282A}, {0x822E19E0, 0xE9410072}, {0x822E19F4, 0xEDAD2828},
    {0x822E1A0C, 0xECCDF82A}, {0x822E1A70, bl_word(0x822E1A70, 0x823C2720)},
    {0x822E1A90, bl_word(0x822E1A90, 0x823C2468)}, {0x822E1ADC, bl_word(0x822E1ADC, 0x823C31D8)},
    {0x822E1A94, 0x2F030000}, {0x822E1A98, 0x409A0050}, {0x822E1AE0, 0x546B063F}, {0x822E1AE4, 0x40820008},
    {0x822E1AE8, 0x3BC00001}, {0x821C0328, 0x41000000}, {0x821030C4, 0},
    {0x823D4230, 0x91630014}, {0x823D424C, 0xD0030068},
    {0x8225D0A4, bl_word(0x8225D0A4, 0x8225B9F0)}, {0x8225D0D4, 0x816B003C},
    {0x8225D118, bl_word(0x8225D118, 0x823D3700)}, {0x8225D138, bl_word(0x8225D138, 0x823D34E0)},
    {0x8225D140, 0x917F0000}, {0x8225D148, 0x917F0004}, {0x8225D150, 0x917F0008}, {0x8225D15C, 0x917F000C},
    {kSpriteVtable + 0xE4, 0x8225D078}};
// the axe knight's sub_822F4EA8 (its state 1 calls it at 0x822F36C0 and turns when it answers 0): +0xF3C0's sign
// (< 0.0: -1.0), its first sprite's world position, the ledge probe sub_8224E7C0 at (x + side * 2.0, y + 25.0) 5 px
// down (mask 3 while +0xF3E9 is set, else 0x103), the wall sweep sub_8224EAF8 from (x, y) along (side, 0) for 15.0 px
// (r6 0: the start-in-solid floor query sub_823C2D80, then the cast sub_823C37D0 with mask 3), its answer 1 when no
// wall and a floor; under them the stage pointer loads and the casts' calls
static const TurnSite kOwnAxe[] = {
    {0x822F36C0, bl_word(0x822F36C0, 0x822F4EA8)},
    {0x822F4EBC, 0x3D600000}, {0x822F4EC4, 0x6169F3C0}, {0x822F4ED8, 0x7C034C2E}, {0x822F4ECC, 0x3D608210},
    {0x822F4ED4, 0x396B30C8}, {0x822F4EF8, 0xC00BFFFC}, {0x822F4F00, 0xC3EBFF14}, {0x822F4F04, 0xFF0D0000},
    {0x822F4F08, 0x41980008}, {0x822F4F18, 0xC3EB0000}, {0x822F4F30, 0x3D60821E}, {0x822F4F54, 0xC00B8F38},
    {0x822F4F5C, 0xEC1F0032}, {0x822F4FA4, 0x3D408220}, {0x822F4FCC, 0x394A89C0}, {0x822F4FD4, 0x38800005},
    {0x822F4FE4, 0x38A00001}, {0x822F4FF4, 0x3D400000}, {0x822F5004, 0x614AF3E9}, {0x822F5008, 0x7D5F50AE},
    {0x822F500C, 0x280A0000}, {0x822F5038, 0x40820008}, {0x822F503C, 0x38A00000}, {0x822F50D4, 0x3F40821C},
    {0x822F514C, 0xC03A4528}, {0x822F50DC, 0x38C00000}, {0x822F4F2C, bl_word(0x822F4F2C, 0x822400E0)},
    {0x822F4F8C, bl_word(0x822F4F8C, 0x822400E0)}, {0x822F5040, bl_word(0x822F5040, 0x8224E7C0)},
    {0x822F5058, bl_word(0x822F5058, 0x822400E0)}, {0x822F5074, bl_word(0x822F5074, 0x822400E0)},
    {0x822F5150, bl_word(0x822F5150, 0x8224EAF8)}, {0x822F5154, 0x546B063F}, {0x822F5158, 0x40820010},
    {0x822F515C, 0x57CB063F}, {0x822F5160, 0x38600001}, {0x822F5164, 0x41820008}, {0x822F5168, 0x38600000},
    {0x82102FDC, 0x3F800000}, {0x821030C4, 0}, {0x821030C8, 0xBF800000}, {0x821D8F38, 0x40000000},
    {0x821F89C0, 0x41C80000}, {0x821C4528, 0x41700000},
    {0x8224EB04, 0x3D60821C}, {0x8224EB0C, 0xC00B661C}, {0x8224EB20, 0x3D608292}, {0x8224EB38, 0x396BD918},
    {0x8224EB3C, 0x54DB063F}, {0x8224EB40, 0x83EB0000}, {0x8224EB6C, bl_word(0x8224EB6C, 0x823C2D80)},
    {0x8224EBB0, bl_word(0x8224EBB0, 0x82454930)}, {0x8224ECB8, bl_word(0x8224ECB8, 0x823C37D0)},
    {0x8224E7F4, 0x39000003}, {0x8224E7FC, 0x39000103}, {0x8224E81C, 0x3CE08292}, {0x8224E83C, 0x8127D918},
    {0x8224E868, bl_word(0x8224E868, 0x823C37D0)}, {0x823C2DB4, 0x91650000}, {0x823C30D8, 0x93BA0000}};
// evil's sub_822DEA40 (its state 1 sub_822DD730 calls it at 0x822DD750, in its kTurn sites, and bounces when it
// answers 1): the first sprite's frame (sub_823D4098) and world position, +0xF3C8's sign (lfsx at 0x822DEAB4, fcmpu with
// 0.0 from 0x821030C4: < 0.0 left), the frame's hitbox through the sprite's vt+0xE4 (bctrl 0x822DEB18) into its stack
// box, its left edge (+0x70) facing left else its right (+0x78), 6.0 (0x821BD5BC) inside its top (+0x74) and its
// bottom (+0x7C), the wall query on that side (sub_823C2468 left / sub_823C2720 right, each only with the stage pointer
// 0x8291D918 set) at the top and, when that found nothing, at the bottom: any push 1 (a wall), else 0. Round 48's audit
// of its whole call tree (the reviewer's audit.py): the same write set as fm68's check (its stack frames; the
// sprite position's +0x119 path, refused per call; sub_823D4098's animation time clamp, put back; the wall queries'
// out pointer passed as 0), 0x490 bytes of stack at most
static const TurnSite kOwnEvil[] = {
    {0x822DD750, bl_word(0x822DD750, 0x822DEA40)}, {0x822DD75C, 0x546A063F}, {0x822DD768, 0x41820088},
    {0x822DEA54, 0x81630108}, {0x822DEA5C, 0x816B0000}, {0x822DEA60, 0xA08B0008}, {0x822DEA64, 0x806B0004},
    {0x822DEA68, bl_word(0x822DEA68, 0x823D4098)}, {0x822DEA80, bl_word(0x822DEA80, 0x822400E0)},
    {0x822DEA9C, bl_word(0x822DEA9C, 0x822400E0)}, {0x822DEAA0, 0x3D600000}, {0x822DEAA8, 0x616BF3C8},
    {0x822DEAB0, 0x3D008210}, {0x822DEAB4, 0x7DBE5C2E}, {0x822DEAD4, 0xC00830C4}, {0x822DEADC, 0xFF0D0000},
    {0x822DEAE0, 0x41980008}, {0x822DEAE4, 0x39600000}, {0x822DEB10, 0x816B00E4}, {0x822DEB18, 0x4E800421},
    {0x822DEB1C, 0x81610070}, {0x822DEB20, 0x57FD063F}, {0x822DEB24, 0x40820008}, {0x822DEB28, 0x81610078},
    {0x822DEB54, bl_word(0x822DEB54, 0x822400E0)}, {0x822DEB58, 0xE9610076}, {0x822DEB5C, 0x3D40821C},
    {0x822DEB6C, 0xC3CAD5BC}, {0x822DEB74, 0x3D608292}, {0x822DEB88, 0x816BD918}, {0x822DEB8C, 0xEDADF02A},
    {0x822DEB94, 0x419A0034}, {0x822DEB9C, 0x419A0058}, {0x822DEBC0, bl_word(0x822DEBC0, 0x823C2468)},
    {0x822DEBCC, 0x419A0028}, {0x822DEBF0, bl_word(0x822DEBF0, 0x823C2720)}, {0x822DEBF4, 0x2F030000},
    {0x822DEBF8, 0x409A00B0}, {0x822DEC0C, bl_word(0x822DEC0C, 0x822400E0)}, {0x822DEC10, 0xE961007E},
    {0x822DEC28, 0x817F0000}, {0x822DEC34, 0xEDADF028}, {0x822DEC38, 0xEC0D002A}, {0x822DEC44, 0x419A0058},
    {0x822DEC68, bl_word(0x822DEC68, 0x823C2468)}, {0x822DEC74, 0x419A0028},
    {0x822DEC98, bl_word(0x822DEC98, 0x823C2720)}, {0x822DEC9C, 0x2F030000}, {0x822DECA0, 0x38600000},
    {0x822DECA4, 0x419A0008}, {0x822DECA8, 0x38600001}, {0x821BD5BC, 0x40C00000}, {0x821030C4, 0},
    {0x822DEBB8, 0x38A00000}, {0x822DEBE0, 0x38A00000}, {0x822DEC58, 0x38A00000}, {0x822DEC8C, 0x38A00000}};
// (and r5 0, the out pointer, before each of its four wall queries: 0x822DEBB8, 0x822DEBE0, 0x822DEC58, 0x822DEC8C)
// Disc Armor's sub_822DC6A8 (its walk sub_822DB318 calls it at 0x822DB448 and turns when it answers 1: the flip
// toggled, vx negated, 0x822DB454..0x822DB4D0): the first sprite's frame (sub_823D4098) and world position (twice),
// the frame's hitbox through the sprite's vt+0xE4 (bctrl 0x822DC760, box at r1+0x80, index 0) like evil's; its side
// from its state +0xF3A4 (0x822DC764..0x822DC80C): state 1 the first sprite's flip (vt+0x74, cntlzw: left when 0),
// state 2 the same (addic / subfe: left when not 0), else vx (+0x80 > 0.0 from 0x821030C4: right); its box's left edge
// +0x80 facing left else its right +0x88, the world y minus 40.0 (0x821F8910, vsubfp128 0x822DC748), the wall query
// on that side (sub_823C2468 / sub_823C2720, r5 r6 0, only with the stage pointer 0x8291D918 set): any push 1; else
// the cell query sub_823C31D8 at its x and y + 7.0 (0x821F8B80, vaddfp128 0x822DC924), + 7.0 (0x821D87BC) twice more:
// all three empty 1 (no floor under it), else 0 after the floor query sub_823C2D80 (r5 r6 0, its answer unused).
// Round 49's audit (scratchpad r46rev_maxudit.py 822DC6A8 with its vt+0xE4 / vt+0x74 / vt+0x3C calls resolved): the
// same write set as evil's (its stack frames; the sprite position's +0x119 path, refused per call; sub_823D4098's
// animation time clamp, put back; the queries' out pointer 0, so sub_823C2D80's stores 0x823C2DB4 / 0x823C30D8 are
// skipped), 0x590 bytes of stack at most
static const TurnSite kOwnDisk[] = {
    {0x822DB448, bl_word(0x822DB448, 0x822DC6A8)}, {0x822DB44C, 0x546B063F}, {0x822DB450, 0x41820094},
    {0x822DC6B8, 0x81630108}, {0x822DC6C0, 0x816B0000}, {0x822DC6C4, 0xA08B0008}, {0x822DC6C8, 0x806B0004},
    {0x822DC6CC, bl_word(0x822DC6CC, 0x823D4098)}, {0x822DC6E4, 0x3B800000},
    {0x822DC6E8, bl_word(0x822DC6E8, 0x822400E0)}, {0x822DC704, bl_word(0x822DC704, 0x822400E0)},
    {0x822DC71C, 0x394A8910}, {0x822DC734, 0x38E00001}, {0x822DC73C, 0x38C00000}, {0x822DC748, 0x17FFF075},
    {0x822DC74C, 0x38810080}, {0x822DC758, 0x816B00E4}, {0x822DC760, 0x4E800421}, {0x822DC768, 0x616BF3A4},
    {0x822DC76C, 0x7D7E582E}, {0x822DC770, 0x2F0B0001}, {0x822DC784, 0x816B0074}, {0x822DC790, 0x7C6B0034},
    {0x822DC798, 0x2F0B0002}, {0x822DC7AC, 0x816B0074}, {0x822DC7B8, 0x3163FFFF}, {0x822DC7BC, 0x7D6B1910},
    {0x822DC7C8, 0xC01E0080}, {0x822DC7F0, 0xC00930C4}, {0x822DC7FC, 0x41990008}, {0x822DC808, 0x7D6B0034},
    {0x822DC80C, 0x556BDFFE}, {0x822DC814, 0x81610080}, {0x822DC818, 0x40820008}, {0x822DC81C, 0x81610088},
    {0x822DC834, 0x3D608292}, {0x822DC83C, 0x3BEBD918}, {0x822DC840, 0x816BD918}, {0x822DC864, 0x38C00000},
    {0x822DC868, 0x38A00000}, {0x822DC87C, bl_word(0x822DC87C, 0x823C2468)}, {0x822DC8A0, 0x38C00000},
    {0x822DC8A4, 0x38A00000}, {0x822DC8B0, bl_word(0x822DC8B0, 0x823C2720)}, {0x822DC8B4, 0x2F030000},
    {0x822DC8B8, 0x409A00F8}, {0x822DC8CC, bl_word(0x822DC8CC, 0x822400E0)},
    {0x822DC8E8, bl_word(0x822DC8E8, 0x822400E0)}, {0x822DC8F8, 0x396B8B80}, {0x822DC924, 0x17FFF035},
    {0x822DC930, 0xC1AB87BC}, {0x822DC95C, bl_word(0x822DC95C, 0x823C31D8)}, {0x822DC960, 0x547E063F},
    {0x822DC970, 0x2F1D0003}, {0x822DC994, 0x38C00000}, {0x822DC998, 0x38A00000},
    {0x822DC9A4, bl_word(0x822DC9A4, 0x823C2D80)}, {0x822DC9B0, 0x3B800001}, {0x822DC9B4, 0x7F83E378},
    {0x821F8910, 0x42200000}, {0x821F8B80, 0x40E00000}, {0x821D87BC, 0x40E00000}, {0x821030C4, 0},
    {0x823C2DB4, 0x91650000}, {0x823C30D8, 0x93BA0000}};
// the frame's hitbox fm68's, evil's and Disc Armor's checks read (hodai_exe.h Services::box_frame / box_count): sub_8225D078 asks
// sub_8225B9F0(inner, frame) for the frame's hitbox count and, when it is not above the index asked (0), returns 0
// without writing the box (0x8225D0A8..0x8225D0BC), which both checks read all the same; ExeHost::own_check_at asks the
// frame (sub_823D4098, its two stores the animation time clamp it puts back) and that count first. sub_8225B9F0 is a
// leaf that only reads (inner +0xC, its +0x38 table's u16 size and +0x44 list, the entry's u16 at +0x27). Checked with
// the classes whose checks read a box (fm68, evil, disk00): any word not as known, none of them has an own check
static const TurnSite kOwnBox[] = {
    {0x8225D0A4, bl_word(0x8225D0A4, 0x8225B9F0)}, {0x8225D0A8, 0x546B043E}, {0x8225D0AC, 0x578A043E},
    {0x8225D0B0, 0x7F0B5040}, {0x8225D0B4, 0x4199000C}, {0x8225D0B8, 0x38600000}, {0x8225D140, 0x917F0000},
    {0x8225D148, 0x917F0004}, {0x8225D150, 0x917F0008}, {0x8225D15C, 0x917F000C},
    {0x8225B9F0, 0x8143000C}, {0x8225B9F4, 0x2B0A0000}, {0x8225B9F8, 0x419A0074}, {0x8225B9FC, 0x816A0038},
    {0x8225BA08, 0xA12B0000}, {0x8225BA10, 0x7F095840}, {0x8225BA18, 0x812A0044}, {0x8225BA20, 0x7D6B482E},
    {0x8225BA28, 0x39600000}, {0x8225BA34, 0x816A0038}, {0x8225BA40, 0xA12B0000}, {0x8225BA50, 0x814A0044},
    {0x8225BA58, 0x7D6B502E}, {0x8225BA60, 0x39600000}, {0x8225BA64, 0xA06B0027}, {0x8225BA68, 0x4E800020},
    {0x8225BA6C, 0x38600000}, {0x8225BA70, 0x4E800020}, {0x823D40A0, 0x83C3000C}, {0x823D4230, 0x91630014},
    {0x823D424C, 0xD0030068}, {kSpriteVtable + 0xE4, 0x8225D078},
    {0x8225D0D4, 0x816B003C}, {0x8225D118, bl_word(0x8225D118, 0x823D3700)},
    {0x8225D138, bl_word(0x8225D138, 0x823D34E0)}};
// (with sub_8225D078's own calls: the sprite's vt+0x3C load 0x8225D0D4, sub_823D3700 at 0x8225D118 and sub_823D34E0 at
// 0x8225D138, which read the inner object's +0x74 / +0x76; sub_823D4098 reads its +0xAC..+0xB7: hodai_exe.h kInnerBox)
constexpr uint32_t kFnBoxFrame = 0x823D4098, kFnBoxCount = 0x8225B9F0;
struct OwnCheck { const char* name; uint32_t fn; uint8_t kind; const TurnSite* site; size_t n; };
static const OwnCheck kOwnCheck[] = {
    {"fm68", 0x822E18E0, hodexe::OWN_FM68, kOwnFm68, sizeof kOwnFm68 / sizeof kOwnFm68[0]},
    {"axe_am", 0x822F4EA8, hodexe::OWN_AXE, kOwnAxe, sizeof kOwnAxe / sizeof kOwnAxe[0]},
    {"evil", 0x822DEA40, hodexe::OWN_EVIL, kOwnEvil, sizeof kOwnEvil / sizeof kOwnEvil[0]},
    {"disk00", 0x822DC6A8, hodexe::OWN_DISC, kOwnDisk, sizeof kOwnDisk / sizeof kOwnDisk[0]},
};
// The gravity a class's own think adds to vy while it is airborne (hodai_exe.h Services::air_g: a `jump` beside its
// own AI is solved with it, so it rises as high as asked): the constant (`at`, its bits) and the words of the add. The
// axe knight's preamble (every state, before its switch): sub_82240348(obj, -1, 0) (0x822F335C / 0x822F3364, +294
// while its collision is on), and while airborne vy += dt (f29 = f1, 0x822F3310) * 500.0 (lfs f30,0xB50(r27) with r27
// = 0x821DF630: 0x821E0180, fmuls 0x822F3448), the velocity stored at 0x822F34A4. Other classes' thinks with an add
// after an airborne query, read in round 49 (the user's go-ahead), each vy += g * dt on every airborne frame, in every
// state, its vx kept (mimi00: see below), before the collision as the axe knight's:
//   minoHD, its think's start (before its state switch): sub_82240348(obj, 1, 0) (li r4,1 0x82337A1C, bl 0x82337A24;
//     with collision on it answers +294 and leaves f1 = dt alone), when airborne (beq 0x82337A34) f12 = f1 * 50.0
//     (r20 = 0x821C3000, lfs 0x1524(r20) = 0x821C4524, fmuls 0x82337A40), vaddfp128 (0x82337A9C) onto vy, (vx, vy)
//     stored at 0x82337AEC;
//   succ, its think's end (every path of its state switch reaches 0x82358068; its only epilogue follows):
//     sub_82240348(obj, 1, 0) at 0x82358074, airborne: f28 (= dt, fmr f28,f1 at 0x82356B00, never written again) *
//     240.0 (r24 = 0x82103B00 from 0x82356B70, lfs 0x5C(r24) = 0x82103B5C, fmuls 0x82358088), vaddfp128 0x823580F4,
//     stored at 0x82358134;
//   mimi00, its think's end (every state branches to 0x82336404, its only epilogue follows): sub_82240348(obj, -1, 0)
//     at 0x82336410, airborne: f31 (= dt, 0x82335AD0) * 300.0 (r26 = 0x821DDF30 from 0x82335B78, lfs -0x4AC0(r26) =
//     0x821D9470, fmuls 0x82336428), vaddfp128 0x82336478, stored at 0x8233648C. Its vx there is the first float of
//     the vector at r25 = 0x821F8AD0 (lvx128 0x82336448), which is zero: it zeroes vx on every airborne frame. The
//     jump solver does not use it (the AI's move writes vx after its think), so nothing of it is applied (ENEMY_AI.md
//     4.5)
// With its collision off (the AI's `walls off`) sub_82240348 asks the floor at y + r4 under the POSITION (0x822403B0):
// axe_am and mimi00 1 px above it, minoHD and succ 1 px under it, inside their bodies (their positions sit above their
// feet): each reads "airborne" on solid ground and adds its gravity on every frame of its think (the axe knight with
// vx 0, 0x822F3434..0x822F346C). Beside its own AI, `walls off` sinks it through the floor whatever the AI's gravity
// says (game test, round 53: the Axe Knight fell from y 711 to 9432 and its `attack own` was refused); the Enemy
// Maker warns (enemyai.BASE_GAME_OWN_AIR_GRAVITY, which a test keeps the same as this list)
// More (round 55, review round 52): the axe knight's state 2 adds 500 * dt again on its airborne frames (its branch on
// sub_82240348(obj, -1, 0) at 0x822F3B60..0x822F3B68 to 0x822F3C60: fmuls f13,f29,f30 (dt * the preamble's 500.0)
// 0x822F3C68, stored 0x822F3CCC): add2_off / add2_st, the state the jump starts in counting for the whole jump.
// halfh and matan0 (their shared think end, every state: sub_82240348(obj, 1, 0) at 0x823244A4 / 0x8232F894, airborne:
// the vector of 5.0 at 0x821F8A10 (lis/addi 0x823244C4 / 0x823244D0, 0x8232F8A0 / 0x8232F8AC) added onto vy
// (0x82324510 / 0x8232F8EC), stored 0x82324550 / 0x8232F940): per_frame, 5.0 px/s every airborne frame whatever dt
// (about 300 px/s^2 at 60 frames a second). halfh's feet are 36 px under its position (its hitbox 0, -31..+37), so with
// walls off it reads airborne on solid ground and sinks, as the four above; matan0's position is at its feet (its
// hitbox 0 ends at 0: feet at -1), so the floor 1 px under it is solid ground: it stands, and only its jump is
// solved with the add
struct AirClass {
  const char* name; uint32_t at, bits; TurnSite site[16];
  bool per_frame = false;               // (bits: px/s added each airborne frame, not px/s^2)
  uint32_t add2_off = 0, add2_st = 0;   // (its state field and the state that adds the gravity again)
};
// halfh's skid / turn (state 2) writes the whole velocity (hodexe::Services::vy_keep, docs/research/ai_copies/halfh.md
// "Its skid writes vy"): its state field +0xF3A4, the skid's two velocity writes and their sources, +0xF590's only
// writer; checked at the first stage, fail closed (0: Services::vy_keep off, as before)
static const TurnSite kVyKeepHalfh[] = {
    {0x823237A4, 0x3AF7F3A4}, {0x823237B8, 0x81770000}, {0x823237D0, 0x2B0B0003}, {0x823237D4, 0x41980468},
    {0x82323C40, 0x3B7BF594}, {0x82323C44, 0x817B0000}, {0x82323C64, 0x3929F58C}, {0x82323C7C, 0x394AF598},
    {0x82323CFC, 0xF93F0080}, {0x82323DA4, 0x3BDEF58C}, {0x82323DB8, 0x396BF598}, {0x82323DE8, 0xC19E0004},
    {0x82323DFC, 0xC1BE0000}, {0x82323E40, 0xF95F0080}, {0x82323B08, 0x616BF590}};
static const AirClass kAirG[] = {
    {"axe_am", 0x821E0180, 0x43F9FFFFu,
     {{0x822F3310, 0xFFA00890}, {0x822F335C, 0x3880FFFF}, {0x822F3364, bl_word(0x822F3364, 0x82240348)},
      {0x822F3368, 0x3D60821E}, {0x822F3370, 0x3B6BF630}, {0x822F3384, 0xC3DB0B50}, {0x822F3388, 0x5468063F},
      {0x822F3394, 0x408200A0}, {0x822F3448, 0xEDBD07B2}, {0x822F34A4, 0xF97F0080},
      {0x822F3B38, 0x3880FFFF}, {0x822F3B60, bl_word(0x822F3B60, 0x82240348)}, {0x822F3B68, 0x408200F8},
      {0x822F3C68, 0xEDBD07B2}, {0x822F3CCC, 0xF97F0080}, {0x822F35B8, 0x3AB5F3A4}},
     false, 0xF3A4, 2},
    {"minoHD", 0x821C4524, 0x42480000u,
     {{0x82337A14, 0x38A00000}, {0x82337A1C, 0x38800001}, {0x82337A24, bl_word(0x82337A24, 0x82240348)},
      {0x82337A28, 0x3D60821C}, {0x82337A2C, 0x546A063F}, {0x82337A30, 0x3A8B3000}, {0x82337A34, 0x418200BC},
      {0x82337A3C, 0xC0141524}, {0x82337A40, 0xED810032}, {0x82337A9C, 0x17FEF835}, {0x82337AEC, 0xF97F0080}}},
    {"succ", 0x82103B5C, 0x43700000u,
     {{0x82356B00, 0xFF800890}, {0x82356B68, 0x3D608210}, {0x82356B70, 0x3B0B3B00}, {0x8235806C, 0x38800001},
      {0x82358074, bl_word(0x82358074, 0x82240348)}, {0x82358078, 0x546B063F}, {0x8235807C, 0x418200BC},
      {0x82358084, 0xC018005C}, {0x82358088, 0xEDBC0032}, {0x823580F4, 0x17FDF835}, {0x82358134, 0xF97F0080}}},
    {"mimi00", 0x821D9470, 0x43960000u,
     {{0x82335AD0, 0xFFE00890}, {0x82335B70, 0x3D60821E}, {0x82335B78, 0x3B4BDF30}, {0x82336408, 0x3880FFFF},
      {0x82336410, bl_word(0x82336410, 0x82240348)}, {0x82336414, 0x546B063F}, {0x82336418, 0x41820078},
      {0x82336420, 0xC01AB540}, {0x82336428, 0xEC1F0032}, {0x82336478, 0x17FEF835}, {0x8233648C, 0xF97F0080}}},
    {"halfh", 0x821F8A10, 0x40A00000u,
     {{0x8232449C, 0x38800001}, {0x823244A4, bl_word(0x823244A4, 0x82240348)}, {0x823244A8, 0x546B063F},
      {0x823244AC, 0x418200A8}, {0x823244C4, 0x3D008220}, {0x823244D0, 0x39088A10}, {0x82324510, 0x17FEF835},
      {0x82324550, 0xF97F0080}},
     true},
    {"matan0", 0x821F8A10, 0x40A00000u,
     {{0x8232F88C, 0x38800001}, {0x8232F894, bl_word(0x8232F894, 0x82240348)}, {0x8232F898, 0x546B063F},
      {0x8232F89C, 0x418200A8}, {0x8232F8A0, 0x3D208220}, {0x8232F8AC, 0x39298A10}, {0x8232F8EC, 0x17FEF835},
      {0x8232F940, 0xF97F0080}},
     true},
};
// "only my AI" (mode 2): the classes whose animations and attack box were read in their code (ENEMY_AI.md 4.5).
// loop: per animation number, the loop flag the class's own code plays it with (-1: not played by its code).
struct ReplaceClass { const char* name; bool flyer, show_at_start; int8_t loop[16]; };
static const ReplaceClass kReplace[] = {
    // zombie: 0 rising (one-shot), 1 walking (loop), 2 sinking (one-shot); its activation hides its body (state 4)
    {"zombi", false, true, {0, 1, 0, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // skeleton: 0, 1, 2 all looped
    {"ya_skl", false, false, {1, 1, 1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // axe knight: 0 / 5 / 8 looped, 1 / 2 / 4 one-shots (its shield follows its turns: kTurn, axe)
    {"axe_am", false, false, {1, 0, 0, -1, 0, 1, -1, -1, 1, -1, -1, -1, -1, -1, -1, -1}},
    // bat: 0 hanging, 1, 2 flying (all looped)
    {"armc02", true, false, {1, 1, 1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // imp: its code plays no animation on its body (its only SetAnimation call is animation 1 on its second sprite, the
    // catch: docs/research/ai_copies/imp.md), so its body keeps animation 0, looped; it flies (no collision of its own).
    // show_at_start: with "Idle" 0 / 2 (+0xF440 clear) its activation hides its body and only its think's fade
    // (sub_8232D750) shows it (imp.md "Fade"); with "Idle" 1 the activation already showed it (the show is then a no-op)
    {"imp", true, true, {1, 1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // Moldy Corpse: every call loops (0 buried, 1-5 its rise, 6 walk, 7 gas, 8 turn, 9 death; all on +260[0]); its
    // activation (0x8232E910, shared with halfh) leaves its body shown and its box from its sprite: it collides and
    // walks (docs/research/ai_copies/matan0_MODE2.md)
    {"matan0", false, false, {1, 1, 1, 1, 1, 1, 1, 1, 1, 1, -1, -1, -1, -1, -1, -1}},
    // Frozen Shade: 0 float, 1-3 its breath, 4 turn, all looped; shown by its activation; no collision of its own. Its
    // state needs kStartWrite (oferia_MODE2.md)
    {"oferia", true, false, {1, 1, 1, 1, 1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // Amalaric Sniper: 0 idle, 1 rise, 2 shot, 3 appear, 5 special (4 never played), all looped; its setup hides every
    // sprite; no collision of its own. Its touch box needs kStartWrite (amala_MODE2.md)
    {"amala", true, true, {1, 1, 1, 1, -1, 1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // Fire / Thunder / Sea Demon: their body is the jointed part +0xF3A8 (ClassInfo::dm_sync, kDmSync): `anim N` is a
    // part request, numbered as the part's: 0 hover, 1 climb, 2 close in, 6 death, 8 looped; 3 wind-up, 4 dive, 7, 9,
    // 10 (its strike steps) once (their handlers' +0x74, thdm 0x823617D8..; frdm's 0x8231DD00..0x8231F838 the same).
    // They fly (no collision of their own); a placement flag +0xF3A4 set hides them at their activation
    // (thdm_MODE2.md / sedm_MODE2.md "Build")
    {"frdm", true, true, {1, 1, 1, 0, 0, -1, 1, 0, 1, 0, 0, -1, -1, -1, -1, -1}},
    {"thdm", true, true, {1, 1, 1, 0, 0, -1, 1, 0, 1, 0, 0, -1, -1, -1, -1, -1}},
    {"sedm", true, true, {1, 1, 1, 0, 0, -1, 1, 0, 1, 0, 0, -1, -1, -1, -1, -1}},
};
// "only my AI": the kReplace classes whose show_at_start waits until a player is in their room (hodai_exe.h
// ClassInfo::hidden_start, AI_ENGINE_SHARED_RULES.md §4): the zombie, whose own think raises it when one is near, and
// the imp ("Idle" 0 / 2: shown 2 s after it notices a player in its room; imp.md "Only my AI"), and the Amalaric
// Sniper (its own appear waits for a player in its 400-px box, or none with "Hidden" 0: amala_MODE2.md), and the three
// demons (their own wait B waits for a player in the room before their appear; held, their joints' boxes stay
// harmless: the hold keeps their attack +0xA8 off, which those boxes use)
static const char* const kHiddenStart[] = {"zombi", "imp", "amala", "frdm", "thdm", "sedm"};

// "only my AI": a state its own think would leave at once, written by the proxy before each mode-2 think while the
// field still holds `from` (bcx_start_write). Checked at the first stage, each class fail closed (a word off: no write,
// and its mode-2 copies run its own AI instead, logged once). docs/research/ai_copies/*_MODE2.md
//   oferia: its vt+0x6C (0x82340788) makes a 0x1B0 breath object (sub_8249A4C8, stored at +0xF594 with no test of it)
//     on every call while its state +0xF3A4 is 0 (0x823407A8..0x823407B0 -> 0x82340E04..0x82340EB8); its think's state
//     0 (0x82340FC0..0x82340FCC -> 0x82341F2C) plays anim 0 and stores 1 (0x82341F4C / 0x82341F54) in the first frame.
//     Mode 2 never runs that think: without the write a new object every frame
//   amala: its touch box vt+0x9C (0x822F1918) returns while +0xF3A4 < 4 (0x822F1920..0x822F1930), else the base box
//     0x82245AF8; its state 5 is its aim, where vt+0x6C (states 8 / 9) and vt+0x84 (state 4) do nothing. Without the
//     write its copy never hurts by touch.
//     `wait` (amala 1): its set-target vt+0x48 (0x822EE1D0, called by the nearest-player pass sub_8224BB40 for every
//     enemy each frame) stores the player handle +0x2C only while +0xF3A4 is 1 or 4 (0x822EE1DC..0x822EE1EC), and
//     sub_822438F0 fills its target +96/+100 from that handle (or (0, 0) when the handle is dead). In state 5 it
//     never got a target: +96/+100 stayed (0, 0), so the hold (hodai_exe.h player_in_room) never let go (GTC 4:
//     unseen, attack 0, a player in its room) and every target sense read "none". So: `wait` until its target is
//     filled, then `to`; back to `wait` whenever it reads (0, 0) again (its player gone). In state 1 its touch box is
//     off too (< 4): only until the next pass, and the start hold keeps it harmless then anyway
struct StartWrite { const char* name; uint32_t off, from, to; TurnSite site[16]; uint32_t wait = 0; };
static const StartWrite kStartWrite[] = {
    {"oferia", 0xF3A4, 0, 1,
     {{0x823407A4, 0x3BBDF3A4u}, {0x823407A8, 0x817D0000u}, {0x823407AC, 0x2B0B0000u}, {0x823407B0, 0x419A0654u},
      {0x82340EB8, 0x7C7F592Eu}, {0x82340FC0, 0x3AB5F3A4u}, {0x82341F4C, 0x39600001u}, {0x82341F54, 0x91750000u}}},
    {"amala", 0xF3A4, 0, 5,
     {{0x822F1920, 0x616BF3A4u}, {0x822F1928, 0x7D63582Eu}, {0x822F192C, 0x2B0B0004u}, {0x822F1930, 0x4D980020u},
      {0x822F1934, 0x4BF541C4u},
      // (its set-target: vt+0x48 of 0x821E3A48, and its state test and store)
      {0x821E3A90, 0x822EE1D0u}, {0x822EE1D4, 0x616BF3A4u}, {0x822EE1D8, 0x7D63582Eu}, {0x822EE1DC, 0x2B0B0004u},
      {0x822EE1E0, 0x419A000Cu}, {0x822EE1E4, 0x2B0B0001u}, {0x822EE1E8, 0x4C9A0020u}, {0x822EE1EC, 0x9083002Cu}},
     1},
};

// "only my AI" for the demons (TF_DM, hodai_exe.h ExeHost::dm_sync / dm_request; thdm_MODE2.md "Build"): what
// dm_sync copies of each think, read in the image 2026-12-09. Per class: its vtable's think slot (vt+0x70), the think's
// two calls (bl sub_82360348 the touch latch, bl sub_823CEEA0 the part step), its placement code (addi r4,r31,0x58; the
// constants' base; addi r28,r28,-0xC2C (+0xF3D4, the bob); the second base) and its four constants (0, -40) / (0, -5).
// Checked at the first stage with kDmShared; any word off: its mode-2 copies run its own AI (bcx_dm_ok), logged once
constexpr uint32_t kFnDmLatch = 0x82360348, kFnDmStep = 0x823CEEA0;
struct DmClass { const char* name; TurnSite site[11]; };
static const DmClass kDmSync[] = {
    {"frdm",
     {{0x821E41F8, 0x8231CCE0u}, {0x8231CF50, bl_word(0x8231CF50, kFnDmLatch)}, {0x8231CF70, bl_word(0x8231CF70, kFnDmStep)},
      {0x8231CE18, 0x389F0058u}, {0x8231CE1C, 0x3B4B09B4u}, {0x8231CE34, 0x3B9CF3D4u}, {0x8231CE90, 0x38A509A4u},
      {0x829209B8, 0xC2200000u}, {0x829209A8, 0xC0A00000u}, {0x829209B4, 0}, {0x829209A4, 0}}},
    {"sedm",
     {{0x821E4EA0, 0x8234E1B0u}, {0x8234E420, bl_word(0x8234E420, kFnDmLatch)}, {0x8234E440, bl_word(0x8234E440, kFnDmStep)},
      {0x8234E2E8, 0x389F0058u}, {0x8234E2EC, 0x3B4B10F8u}, {0x8234E304, 0x3B9CF3D4u}, {0x8234E360, 0x38A510E8u},
      {0x829210FC, 0xC2200000u}, {0x829210EC, 0xC0A00000u}, {0x829210F8, 0}, {0x829210E8, 0}}},
    {"thdm",
     {{0x821E52A8, 0x8235F9F0u}, {0x8235FC60, bl_word(0x8235FC60, kFnDmLatch)}, {0x8235FC80, bl_word(0x8235FC80, kFnDmStep)},
      {0x8235FB28, 0x389F0058u}, {0x8235FB2C, 0x3B4B1310u}, {0x8235FB44, 0x3B9CF3D4u}, {0x8235FBA0, 0x38A51300u},
      {0x82921314, 0xC2200000u}, {0x82921304, 0xC0A00000u}, {0x82921310, 0}, {0x82921300, 0}}},
};
// the code all three share: the latch (its part load test, +0xF3E9, the box flags 0x40000003 and its store), the part
// step (its load test, +0x10, the pending bit's clear, bl sub_823D13F8), sub_823D13F8's count test (+0x8C, byte +0x2C),
// the draw hooks' +0x14 test, a handler's request form (+0x6C / +0x70 / +0x74 / byte +0x78: what dm_request writes), and
// the sprite offset store (what the +260[0] offset relies on, beside place_ok's offset_sprite check)
static const TurnSite kDmShared[] = {
    {0x82360364, 0x3F230001u}, {0x8236036C, 0x3B39F3E9u}, {0x8236045C, 0x3CA04000u}, {0x82360464, 0x60A50003u},
    {0x82360478, 0x99790000u}, {0x823CEEC4, 0x2F0B0003u}, {0x823CEECC, 0x817F0010u}, {0x823CEED0, 0x556AF7FFu},
    {0x823CEF00, bl_word(0x823CEF00, 0x823D13F8)}, {0x823D141C, 0x8123008Cu}, {0x823D1420, 0x8969002Cu},
    {0x8231D2A8, 0x89630014u}, {0x8234E778, 0x89630014u}, {0x823617D0, 0x912B006Cu}, {0x823617D4, 0x93CB0070u},
    {0x823617D8, 0x93CB0074u}, {0x823617DC, 0x9BCB0078u}, {0x8223F8C8, 0x81640000u}, {0x8223F8CC, 0x91630010u},
    {0x8223F8D0, 0x81640004u}, {0x8223F8D4, 0x91630014u}};
// the part's looks (hodai_exe.h kDmScale / kDmAngle / kDmJointColor, ExeHost::dm_looks; T-em-ai-dm-part-looks): the pose
// solve's angle reads of +0x30 (root, unlinked joint), its scale reads of +0x20 / +0x24, the draw's scale reads and its
// joint colour read, the joint vector +0xCC and its count (byte +0x26 of the data) as the pose solve reads them, and the
// key +0x58 / key count +0x88 as the step's wrap compares them. Checked with kDmShared; off: `opacity` / `scale` /
// `rotate` leave the part alone and `anim_frame` answers as for any class (dm_look_ok)
static const TurnSite kDmLook[] = {
    {0x823D0068, 0xA1660030u}, {0x823D0100, 0xA1460030u}, {0x823D00B8, 0xC0060020u}, {0x823D00D4, 0xC0060024u},
    {0x823D03CC, 0xC01E0020u}, {0x823D03D8, 0xC01E0024u}, {0x823D0444, 0x811F001Cu}, {0x823D0004, 0x816600CCu},
    {0x823D0118, 0x896B0026u}, {0x823D11C0, 0x817F0058u}, {0x823D11C4, 0x815F0088u}};

// Bodies of more than one sprite (hodai_exe.h ClassInfo::body_a / body_b / anim_idx, AI_ENGINE_SHARED_RULES.md §3):
// bit i = sprite i of +260 / +244, and the +260 sprite its own code plays its animations on. Read in TU2's image
// 2026-12-08 (sprite set-up in each vt+8, its sub_8225CEC0 calls and vt+0x20 swaps in its think). The +244 sprites
// here are pose sprites: the base sprite class (sub_82242C88 -> sub_8223F810), +8 a frame of the same opd (their vt+4
// 0x8225BA78 `sth r4,8(r3)` sets it), which its think shows instead of the animated one. Every other class: +260's
// first for both
struct BodyClass { const char* name; uint32_t body_a, body_b; uint8_t anim_idx; };
static const BodyClass kBody[] = {
    // Cave Troll: vt+8 0x822FD460 hides +260's first (animated), adds +260[1] (anim 6) and [2] (anim 7) hidden (its
    // flail's second part and an effect) and +244[0] (frame 0) shown; its think shows +244[0] with frames 0-5 / 11 /
    // 15 / 18 / 19 and swaps to +260[0] for its animations 2, 3, 4, 5 (0x822FEC2C, 0x822FF34C, 0x822FF838, 0x822FFA74)
    {"cyupa", 0x1, 0x1, 0},
    // Dead Warrior: vt+8 0x823236C0 adds +244[0] (frame 14) and [1..13] (frames 17-29, its 13 death pieces), all
    // hidden; it walks on +260[0] (animations 0-2) and shows +244[0] (frames 14 / 15 / 16) only in its leap
    // (0x8232398C..0x82323A40, back at 0x82323AA4)
    {"halfh", 0x1, 0x1, 0},
    // Aliorumnas: vt+8 0x823313E0 hides +260[0] (it only keeps the facing) and +260[1] (anim 0), shows +260[2] (anim 6,
    // alpha 0x66: its glow, placed by maze_sync) and +244[0]; +244[0..3] are its poses (frames 0, 2, 3, 4), [4..7] their
    // death copies (its death shows 4 + the pose shown, 0x82334540..0x82334674), [8] / [9] frames 5 / 40. Its
    // animations play on +260[1] (1-5: 0x823335FC, 0x823334EC, 0x823334BC, 0x8233331C, 0x82332C18), each after
    // +244 hidden and +260[1] shown
    {"maze", 0x2, 0xF, 1},
};

// `attack own` (hodai_exe.h AttackOwn, ENEMY_AI.md "attack own"; hodlib/enemyai.ATTACK_OWN says the same per class: a
// test compares them). Per class its vt+108 (the live vtable's slot +108 must hold it), its attacks, and the code words
// each depends on, read in TU2's image (2026-11-15): the gate in its vt+108 (the state compare, the request / flag
// offsets, the frame compare, the allocation's size and calls), and for mode 1 its think's own entry stores and the
// states they are made in, the animation calls. All checked at the first stage; one word off turns `attack own` off for
// that class only (logged once). The engine writes nothing but the fields named here, all in the clone's own block
using AW = hodexe::AtkWrite;
constexpr AW W8(uint32_t off, uint32_t v) { return AW{off, 1, v}; }
constexpr AW W32(uint32_t off, uint32_t v) { return AW{off, 4, v}; }
constexpr uint32_t B(int n) { return 1u << n; }
constexpr uint8_t AREQ = hodexe::ATK_REQ, ASTATE = hodexe::ATK_STATE, AENTER = hodexe::ATK_ENTER, M1 = hodexe::ATK_M1,
                  M2 = hodexe::ATK_M2;
struct AttackClass { const char* name; uint32_t vt108; uint8_t n; hodexe::AttackOwn atk[hodexe::kMaxOwnAttacks]; TurnSite site[112]; };
static const AttackClass kAttack[] = {
    // Skeleton, the bone: vt+108 sub_8236D030 throws when its state +0xF3A4 is 3, its once-flag +0xF3B9 is clear and
    // its first sprite's frame (inner +0x14) is past 30 (flag set, 0x194 bytes, the bone sub_8249DC40). Its think's
    // entry (sub_8236E140 from state 2, 0x8236D790): it faces the player (sub_82242A88, 0x8236E2F4), anim 1 (loop), its
    // timer +0xF3B0 0.0, state 3 (0x8236E2F8..0x8236E320); state 3 zeroes its velocity at frame 19 only (0x8236D6DC)
    // and ends at the anim's first run (+0x49, 0x8236D6E4) with the flag cleared (0x8236D734) and state 2. Mode 1: it
    // faces its target, anim 1, flag clear, +0xF3B0 0.0, state 3, from state 2 only (4 is airborne, 0x8236D300; 1
    // rising; 5 / 6 dying), standing still meanwhile. Mode 2: anim 1, flag clear, state 3, its state put back after the
    // anim's first run
    {"ya_skl", 0x8236D030, 1,
     {{.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3) | B(4) | B(5) | B(6),
       .idle = B(2), .anim = {1, 1}, .loop = {1, 1},
       .w = {{W8(0xF3B9, 0), W32(0xF3B0, 0), W32(0xF3A4, 3)}, {W8(0xF3B9, 0), W32(0xF3A4, 3)}}, .ground = true,
       .restore = true, .still = true, .face = true}},
     {{0x8236D044, 0x616BF3A4u}, {0x8236D04C, 0x2B0B0003u}, {0x8236D058, 0x394AF3B9u}, {0x8236D068, 0x81630108u},
      {0x8236D074, 0x81290014u}, {0x8236D078, 0x2B09001Eu}, {0x8236D084, 0x9BAA0000u}, {0x8236D100, 0x38800194u},
      {0x8236D14C, bl_word(0x8236D14C, kFnAlloc)}, {0x8236D164, bl_word(0x8236D164, 0x8249DC40)},
      {0x8236E30C, 0x38800001u}, {0x8236E314, bl_word(0x8236E314, kFnSetAnim)}, {0x8236E318, 0x39600003u},
      {0x8236E320, 0x91790000u}, {0x8236D6E4, 0x89630049u}, {0x8236D720, 0x614AF3B9u}, {0x8236D734, 0x7E9F51AEu},
      {0x8236D2A8, 0x3AB5F3A4u}, {0x8236D45C, 0x2B0B0003u}, {0x8236D460, 0x41980330u}, {0x8236D300, 0x39600004u},
      {0x8236E17C, 0x3BDEF3B0u}, {0x8236E300, 0xC03DFFFCu}, {0x8236E31C, 0xD03E0000u},
      {0x8236E2F4, bl_word(0x8236E2F4, kFnFaceTo)}, {0x8236D6DC, 0xF97F0080u}}},
    // Axe Knight, its three axe throws: vt+108 sub_822F3030 throws in state 3 by its sub-state +0xF3D4 when its once-flag
    // +0xF3EA is clear (the flag set, then sub_822F6DE0(obj, &place, sprite flip, kind), which builds the axe with its
    // constructor sub_82498EA8, 0x822F6E30): sub 1 at frame >= 0x2B, kind 2 (0x822F3204..0x822F32A8); sub 2 at frame
    // >= 0x14, kind 1, a straight throw at +-150 px/s (0x822F3158..0x822F31FC); sub 3 at frame >= 0x14, kind 0, a lob at
    // (+-70, -200) (0x822F30AC..0x822F3150). Its think's states (jump table 0x822F35D4..: 1 0x822F3648 its walk, 2
    // 0x822F3824 its approach, 3 0x822F3CD4 its attacks, 4 0x822F4448 its charge): state 2 enters 3 after 2-4 walk
    // cycles (0x822F3AA4..0x822F3AAC), zeroing its cycle count +0xF41C there (0x822F3AA8; +0xF418, the cycles it waits,
    // re-rolled by the game's random sub_825C08C8 at 0x822F3ADC, is left as its last roll: its activation rolled the
    // first, 0x822F2F58) and its speed +0xF400 0.0 at the cycle end (0x822F39E8 f31 0.0, 0x822F3B10; its preamble walks
    // vx = +0xF3C0 x +0xF400 on the ground, 0x822F33AC). State 3's sub-state 0 (0x822F4000) clears the flag and vx
    // (0x822F400C, 0x822F4010) and rolls rand(0, 5) every frame (0x822F403C): 0 with the player in sub_8224F0F8's box
    // plays anim 1 (one-shot, forced, from +0xF3F8, 0x822F40A8..0x822F40B4) and sets sub 1 (0x822F4194); 1 (0x822F40C0)
    // plays anim 2 and sets sub 2 (0x822F4114..0x822F4124); 2 (0x822F412C) plays anim 2 and sets sub 3
    // (0x822F4180..0x822F4190); then (or when its box fails) it faces the player (0x822F438C). Sub 1 (0x822F3EBC) waits
    // for its anim's cycle end at 0x822F3FDC and subs 2 / 3 (0x822F3E60, from 0x822F3CF0 / 0x822F3CF4) for theirs at
    // 0x822F3E7C (+0x4A), then state 2 (0x822F3EA8..0x822F3EB4). Anim 1 runs 0x2B+ frames, anim 2 55. Mode 1 (attack own N, N = its sub-state):
    // what sub-state 0 does when it throws, with the entry's stores: its anim (forced, from 0), it faces its target,
    // flag clear, +0xF3F8 0.0 (the anim's time), +0xF41C 0, +0xF400 0.0, sub N, state 3, from its walk or approach
    // (1 / 2), standing still meanwhile (sub 0 zeroed vx; subs 1-3 write none). Mode 2: its anim, flag clear, sub N,
    // state 3, its state put back after the anim's first run (one axe). Its wait mask is kOwnWait's (per class)
    {"axe_am", 0x822F3030, 3,
     {{.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(1) | B(2),
       .anim = {1, 1}, .loop = {0, 0},
       .w = {{W8(0xF3EA, 0), W32(0xF3F8, 0), W32(0xF41C, 0), W32(0xF400, 0), W32(0xF3D4, 1), W32(0xF3A4, 3)},
             {W8(0xF3EA, 0), W32(0xF3D4, 1), W32(0xF3A4, 3)}},
       .ground = true, .restore = true, .still = true, .face = true},
      {.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(1) | B(2),
       .anim = {2, 2}, .loop = {0, 0},
       .w = {{W8(0xF3EA, 0), W32(0xF3F8, 0), W32(0xF41C, 0), W32(0xF400, 0), W32(0xF3D4, 2), W32(0xF3A4, 3)},
             {W8(0xF3EA, 0), W32(0xF3D4, 2), W32(0xF3A4, 3)}},
       .ground = true, .restore = true, .still = true, .face = true},
      {.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(1) | B(2),
       .anim = {2, 2}, .loop = {0, 0},
       .w = {{W8(0xF3EA, 0), W32(0xF3F8, 0), W32(0xF41C, 0), W32(0xF400, 0), W32(0xF3D4, 3), W32(0xF3A4, 3)},
             {W8(0xF3EA, 0), W32(0xF3D4, 3), W32(0xF3A4, 3)}},
       .ground = true, .restore = true, .still = true, .face = true}},
     {{0x822F304C, 0x616BF3A4u}, {0x822F3054, 0x2B0B0003u}, {0x822F3080, 0x614AF3D4u}, {0x822F308C, 0x2F0B0001u},
      {0x822F3094, 0x814A0014u}, {0x822F3204, 0x2B0A002Bu}, {0x822F3210, 0x396BF3EAu}, {0x822F3264, 0x98EB0000u},
      {0x822F32A8, 0x38C00002u}, {0x822F32B8, bl_word(0x822F32B8, 0x822F6DE0)}, {0x822F35B8, 0x3AB5F3A4u},
      {0x822F35D4, 0x405A0074u}, {0x822F35D8, 0x405A024Cu}, {0x822F35DC, 0x405A06F8u}, {0x822F3AA4, 0x39400003u},
      {0x822F3AAC, 0x91550000u}, {0x822F3CD8, 0x3B18F3D4u}, {0x822F3CE4, 0x4198031Cu}, {0x822F3CE8, 0x419A01D4u},
      {0x822F4008, 0x616BF3EAu}, {0x822F400C, 0x7E9F59AEu}, {0x822F4010, 0xD3FF0080u}, {0x822F409C, 0x616BF3F8u},
      {0x822F40A4, 0x38A00000u}, {0x822F40A8, 0x38800001u}, {0x822F40B4, bl_word(0x822F40B4, kFnSetAnim)},
      {0x822F40B8, 0x39600001u}, {0x822F4194, 0x91780000u}, {0x822F438C, bl_word(0x822F438C, kFnFaceTo)},
      {0x822F3EA8, 0x39600002u}, {0x822F3EB4, 0x91750000u},
      // (subs 2 / 3: their throws in vt+108, the rolls in sub-state 0, their shared wait, the constructor; the entry's
      // +0xF41C and +0xF400 stores and the preamble's read of +0xF400)
      {0x822F309C, 0x2F0B0002u}, {0x822F30A0, 0x419A00B8u}, {0x822F30A4, 0x2F0B0003u}, {0x822F30A8, 0x409A0214u},
      {0x822F30AC, 0x2B0A0014u}, {0x822F30BC, 0x894B0000u}, {0x822F3104, 0x98AB0000u}, {0x822F3150, 0x38C00000u},
      {0x822F3158, 0x2B0A0014u}, {0x822F3168, 0x894B0000u}, {0x822F31AC, 0x98EB0000u}, {0x822F31FC, 0x38C00001u},
      {0x822F40C0, 0x2F1A0001u}, {0x822F4114, 0x38800002u}, {0x822F4120, bl_word(0x822F4120, kFnSetAnim)},
      {0x822F4124, 0x39600002u}, {0x822F412C, 0x2F1A0002u}, {0x822F4180, 0x38800002u},
      {0x822F418C, bl_word(0x822F418C, kFnSetAnim)}, {0x822F4190, 0x39600003u}, {0x822F3CF0, 0x41980170u},
      {0x822F3CF4, 0x419A016Cu}, {0x822F3E7C, 0x894A004Au}, {0x822F3E9C, 0x38800002u}, {0x822F3FDC, 0x8963004Au},
      // (round 54, the wait mask's lunge and charge: sub-state 0's rolls 3 / 4-5 with no shield (+0xF3E8 0, r18)
      // play anim 2 and set sub 4, or anim 4 and set sub 5; sub 5 waits on anim 4; sub 4 passes into state 4 (its
      // jump-table entry); state 4's sub-states 1 (anim 8's cycles), 2 (the dash, anim 4) and 3 (anim 4) wait)
      {0x822F34A0, 0x3A52F3E8u}, {0x822F419C, 0x2F1A0003u}, {0x822F41A0, 0x409A0084u}, {0x822F41A4, 0x89720000u},
      {0x822F41FC, 0x38800002u}, {0x822F4208, bl_word(0x822F4208, kFnSetAnim)}, {0x822F420C, 0x39600004u},
      {0x822F4214, 0x91780000u}, {0x822F4224, 0x2F1A0004u}, {0x822F4228, 0x4198015Cu}, {0x822F422C, 0x89720000u},
      {0x822F4284, 0x38800004u}, {0x822F4290, bl_word(0x822F4290, kFnSetAnim)}, {0x822F4294, 0x39600005u},
      {0x822F429C, 0x91780000u}, {0x822F3CF8, 0x2B0B0005u}, {0x822F3CFC, 0x41980114u}, {0x822F3D00, 0x409A110Cu},
      {0x822F3DD8, 0x894A004Au}, {0x822F3DE0, 0x4082102Cu}, {0x822F3E54, 0x39600004u}, {0x822F3E5C, 0x4BFFF9C0u},
      {0x822F381C, 0x91750000u}, {0x822F35E0, 0x405A0E68u}, {0x822F444C, 0x3B9CF3D4u}, {0x822F4454, 0x2B0B0001u},
      {0x822F4458, 0x41980310u}, {0x822F445C, 0x419A0274u}, {0x822F4460, 0x2B0B0003u}, {0x822F4464, 0x419800D8u},
      {0x822F4468, 0x409A09A4u}, {0x822F4518, 0x894A004Au}, {0x822F4520, 0x408208ECu}, {0x822F46A4, 0x894A004Au},
      {0x822F46AC, 0x40820760u}, {0x822F46F4, 0x8963004Au}, {0x822F46FC, 0x40820034u}, {0x822F4710, 0x38800008u},
      {0x822F6E30, bl_word(0x822F6E30, 0x82498EA8)}, {0x822F3834, 0x615DF41Cu}, {0x822F3AA8, 0x928B0000u},
      {0x822F337C, 0x613CF400u}, {0x822F33AC, 0x7D9FE42Eu}, {0x822F39E8, 0xC3F3F698u}, {0x822F3B10, 0xD3FC0000u}}},
    // Skeleton Gunman: vt+108 sub_822E2768 fires when its request byte +0xF3BD is set (cleared 0x822E2794, 0x180 bytes,
    // sub_824EF958); no state gate. Mode 1: the byte (its animation stays its think's)
    {"fu_sg", 0x822E2768, 1,
     {{.kind = AREQ, .modes = M1, .gate_off = 0xF3BD, .gate_size = 1, .gate_closed = 0, .w = {{W8(0xF3BD, 1)}}}},
     {{0x822E277C, 0x396BF3BDu}, {0x822E2780, 0x894B0000u}, {0x822E2794, 0x994B0000u}, {0x822E27D8, 0x38800180u},
      {0x822E27E4, bl_word(0x822E27E4, kFnAlloc)}, {0x822E27FC, bl_word(0x822E27FC, 0x824EF958)}}},
    // Merman: vt+108 sub_822DF678 fires on its request byte +0xF3FC (0x19C bytes, sub_824F6388). Its think applies a
    // "next state" +0xF3A8 when not -1 (0x822DF820..0x822DF834, sub_822DF850's table at 0x821DEF00: 2 plays anim 1 and
    // zeroes its velocity, 3 sets the request and backs it off at 100 px/s, 0x822DFB80..0x822DFBCC); its state 2 waits
    // for key 12 of anim 1 (0x822E11F4..0x822E1200, about 111 frames), state 3 slows for 0.8 s (0x822E124C), state 4 waits
    // for anim 2's end; its walk (state 1, sub_822E0190) asks for 2 (0x822E04EC). Mode 1: next state 2, from its states
    // 0 / 1 (its preamble's pair, 0x822DF770..0x822DF780), while 2..4 run its attack
    {"fm68", 0x822DF678, 1,
     {{.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 2, .busy = B(2) | B(3) | B(4),
       .idle = B(0) | B(1), .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 2)}}}},
     {{0x822DF68C, 0x396BF3FCu}, {0x822DF690, 0x894B0000u}, {0x822DF6A4, 0x994B0000u}, {0x822DF6E8, 0x3880019Cu},
      {0x822DF6F4, bl_word(0x822DF6F4, kFnAlloc)}, {0x822DF71C, bl_word(0x822DF71C, 0x824F6388)},
      {0x822DF820, 0x616BF3A8u}, {0x822DF828, 0x2F0BFFFFu}, {0x822DF834, bl_word(0x822DF834, 0x822DF850)},
      {0x822DF868, 0x3B5AF3A8u}, {0x821DEF04, 0x026C02D0u}, {0x822DFB34, 0x38800001u},
      {0x822DFB40, bl_word(0x822DFB40, kFnSetAnim)}, {0x822DFB88, 0x616BF3FCu}, {0x822DFB8C, 0x7F9F59AEu},
      {0x822E04EC, 0x39400002u}, {0x822E04F0, 0x914B0000u}, {0x822DF770, 0x616BF3A4u}, {0x822DF778, 0x2F0B0001u},
      {0x822DF780, 0x2F0B0000u}, {0x822E11FC, 0x2B0B000Cu},
      // (its waits: state 2 on key 12 of anim 1, state 4 on anim 2's first run)
      {0x822E11F4, bl_word(0x822E11F4, 0x823D4098)}, {0x822E12AC, 0x896B0049u}}},
    // Malachi: vt+108 sub_822DD060 fires on its request byte +0xF408 (sub_824C85C0). Its think applies its "next state"
    // +0xF3A8 (0x822DD1C0..0x822DD1D0, sub_822DD280: 3 at 0x822DD3D4); state 3's handler sub_822DDDB0 sets the request
    // on its timer (0x822DDEF8 / 0x822DDF10) and never writes its velocity, which its state 0's entry zeroed
    // (0x822DD694); state 0's picker asks for 3 (0x822DDCB8). Mode 1: next state 3, from 0, standing still meanwhile
    {"evil", 0x822DD060, 1,
     {{.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(0),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 3)}}, .still = true}},
     {{0x822DD07C, 0x396BF408u}, {0x822DD080, 0x894B0000u}, {0x822DD094, 0x994B0000u},
      {0x822DD15C, bl_word(0x822DD15C, kFnAlloc)}, {0x822DD184, bl_word(0x822DD184, 0x824C85C0)},
      {0x822DD1C0, 0x616BF3A8u}, {0x822DD1C8, 0x2F0BFFFFu}, {0x822DD1D0, bl_word(0x822DD1D0, 0x822DD280)},
      {0x822DD1D8, 0x616BF3A4u}, {0x822DD1E0, 0x2B0B0001u}, {0x822DD1E4, 0x41980058u}, {0x822DD298, 0x3B39F3A8u},
      {0x822DD2E4, 0x419A00F0u}, {0x822DDCB8, 0x39400003u}, {0x822DDCBC, 0x914B0000u}, {0x822DDEF8, 0x614AF408u},
      {0x822DDF10, 0x7D1F51AEu}, {0x822DD694, 0xF97F0080u},
      // (its waits: state 3's sub-state +0xF3AC, 4 from its entry, 0x822DD2C0 / 0x822DD3D8; 4 and 7 on their anim's
      // first run, 0x822DDF20 / 0x822DDDF8; 5 / 6 on timers)
      {0x822DD2C0, 0x3AE00004u}, {0x822DD3D8, 0x92FD0000u}, {0x822DDDC8, 0x3BBDF3ACu}, {0x822DDDD0, 0x2F0B0004u},
      {0x822DDDE8, 0x2F0B0007u}, {0x822DDDF8, 0x896B0049u}, {0x822DDF20, 0x894A0049u}}},
    // Nova Skeleton: vt+108 sub_822EA730 fires its beam on its request byte +0xF494 (cleared 0x822EA760, the factory
    // sub_8250C098); no state gate (its think sets it at 0x822EB318). Mode 1: the byte
    {"YA_SK7", 0x822EA730, 1,
     {{.kind = AREQ, .modes = M1, .gate_off = 0xF494, .gate_size = 1, .gate_closed = 0, .w = {{W8(0xF494, 1)}}}},
     {{0x822EA750, 0x396BF494u}, {0x822EA754, 0x894B0000u}, {0x822EA760, 0x9B8B0000u},
      {0x822EA890, bl_word(0x822EA890, 0x8250C098)}, {0x822EB310, 0x616BF494u}, {0x822EB318, 0x7F1F59AEu}}},
    // Man-eating Plant: vt+108 sub_8235A6A0 spits on its request byte +0xF3F5 (cleared 0x8235A824, 0x190 bytes,
    // sub_824FA768); no state gate. Mode 1: the byte
    // Attack 2: its second attack's object, on the request byte +0xF3F6 (vt+108 reaches its test when +0xF3F5 is 0,
    // 0x8235A820 -> 0x8235A9B8; cleared 0x8235A9CC, 0x178 bytes, sub_824F9D60); its think's attack 2 sets it
    // (0x8235C810 / 0x8235C81C). Mode 1: the byte
    {"syoku", 0x8235A6A0, 2,
     {{.kind = AREQ, .modes = M1, .gate_off = 0xF3F5, .gate_size = 1, .gate_closed = 0, .w = {{W8(0xF3F5, 1)}}},
      {.kind = AREQ, .modes = M1, .gate_off = 0xF3F6, .gate_size = 1, .gate_closed = 0, .w = {{W8(0xF3F6, 1)}}}},
     {{0x8235A804, 0x396BF3F5u}, {0x8235A818, 0x892B0000u}, {0x8235A824, 0x9B6B0000u}, {0x8235A958, 0x38800190u},
      {0x8235A95C, bl_word(0x8235A95C, kFnAlloc)}, {0x8235A974, bl_word(0x8235A974, 0x824FA768)},
      // (attack 2: vt+108's path to the +0xF3F6 test, its clear, the 0x178 allocation and sub_824F9D60; its think's
      // own request in its attack 2)
      {0x8235A820, 0x41820198u}, {0x8235A9BC, 0x396BF3F6u}, {0x8235A9C0, 0x894B0000u}, {0x8235A9C8, 0x41820174u},
      {0x8235A9CC, 0x9B6B0000u}, {0x8235AAF0, 0x38800178u}, {0x8235AAF4, bl_word(0x8235AAF4, kFnAlloc)},
      {0x8235AB14, bl_word(0x8235AB14, 0x824F9D60)}, {0x8235C810, 0x6129F3F6u}, {0x8235C81C, 0x7CFF49AEu}}},
    // Frozen Shade: vt+108 sub_82340788 fires in state 3 on its request byte +0xF599 (0x188 bytes, sub_824CFBA0). Its
    // think's states (0x82340FC4..: 1 0x82341894 its float, 2 0x82341770 its turn, 3 0x8234164C the shot, 4 its dash):
    // state 3 runs sub-state +0xF568: 0 slows its speed field to a stop (writing no velocity), 1 zeroes its velocity, 2
    // sets the request (0x82341680), 3 rests until its timer passes 5 s, then back to state 1 (0x823416D4); it plays no
    // animation until anim 0 at its end. State 1 enters 3 at an animation cycle's end with sub 0 (0x82341EEC..
    // 0x82341F18). Its vt+28 calls the base think caller (0x82342A30). Mode 1: the request cleared, sub 0, state 3,
    // from its float (1; 2 is its turn), standing still meanwhile. Attack 2, its frost breath: state 1's pick of 4
    // (0x82341EC0..0x82341F18) stores the wave timer +0xF56C 0.0, state 4, sub +0xF568 0; state 4's sub 0 slows to a stop
    // and plays anim 1, sub 1 waits for frame 187, subs 2 / 3 (vt+108, 0x823407C4..) aim its object +0xF594 for about 2 s
    // (sound 0x46), sub 4 waits for anim 3's cycle end and puts state 1 back (0x823414E8). Mode 1: those three stores,
    // from its float, standing still meanwhile (sub 0 writes no velocity), up to 540 frames
    {"oferia", 0x82340788, 2,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(1),
       .w = {{W8(0xF599, 0), W32(0xF568, 0), W32(0xF3A4, 3)}}, .still = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 4, .busy = B(4), .idle = B(1),
       .w = {{W32(0xF56C, 0), W32(0xF3A4, 4), W32(0xF568, 0)}}, .still = true, .frames = 540}},
     {{0x823407A4, 0x3BBDF3A4u}, {0x823407B4, 0x2B0B0003u}, {0x823407B8, 0x419A04A4u}, {0x82340C60, 0x396BF599u},
      {0x82340C78, 0x994B0000u}, {0x82340D3C, 0x38800188u}, {0x82340DB0, bl_word(0x82340DB0, kFnAlloc)},
      {0x82340DD8, bl_word(0x82340DD8, 0x824CFBA0)}, {0x82340FC0, 0x3AB5F3A4u}, {0x82341650, 0x3BDEF568u},
      {0x82341680, 0x616BF599u}, {0x82341688, 0x7F7F59AEu}, {0x823416D4, 0x93750000u}, {0x823416DC, 0x939E0000u},
      {0x82341EEC, 0x39400003u}, {0x82341F10, 0x91550000u}, {0x82341F14, 0x616BF568u}, {0x82341F18, 0x7D3F592Eu},
      {0x82342A30, bl_word(0x82342A30, 0x822417E0)},
      // (attack 2, its frost breath: vt+108's state-4 branch, subs 2 / 3, its object +0xF594 aimed, sound 0x46, sub 4;
      // the think's state 4 dispatch and its subs, sub 0's anim 1 and sub 1, sub 1's frame 187, sub 4's return; state
      // 1's pick of 4 with its timer +0xF56C (r25) 0.0)
      {0x823407BC, 0x2B0B0004u}, {0x823407C0, 0x409A06FCu}, {0x823407C8, 0x3B9CF568u}, {0x823407D0, 0x2F0B0002u},
      {0x823407D4, 0x419A020Cu}, {0x823407D8, 0x2F0B0003u}, {0x823409A0, 0x616BF594u}, {0x823409B4, 0x994B0170u},
      {0x823409D4, 0x39600004u}, {0x823409D8, 0x917C0000u}, {0x82340A1C, 0x38600046u},
      {0x82340A34, bl_word(0x82340A34, 0x82250AD8)}, {0x82340FE0, 0x2B0B0005u}, {0x82340FE4, 0x419804B0u},
      {0x82341498, 0x3BDEF568u}, {0x823414A0, 0x2B0B0001u}, {0x823414A4, 0x41980098u}, {0x823414A8, 0x419A004Cu},
      {0x823414AC, 0x2B0B0004u}, {0x823414B0, 0x409A0ABCu}, {0x823415A4, 0x38800001u},
      {0x823415B0, bl_word(0x823415B0, kFnSetAnim)}, {0x82341640, 0x39600001u}, {0x82341644, 0x917E0000u},
      {0x82341500, 0x816B0014u}, {0x82341504, 0x2F0B00BBu}, {0x8234151C, 0x913E0000u}, {0x823414BC, 0x8963004Au},
      {0x823414E0, 0x39600001u}, {0x823414E8, 0x91750000u}, {0x823414EC, 0x915E0000u}, {0x82341F00, 0x39400004u},
      {0x82341F08, 0xD3F90000u}, {0x823418C4, 0x3B39F56Cu}, {0x82341DD0, 0xC3FCF4FCu}}},
    // Harpy, the feathers: vt+108 sub_822D3090 fires three in state 5 on its request byte +0xF3DD (sub_824D6D88). Its
    // think's state 5 runs sub-state +0xF3A8: its approach, its wind-up, 3 sets the request (0x822D3950), 4 back to
    // state 2 (0x822D393C); state 2 enters 5 with sub 0 (0x822D4D44..0x822D4D4C). Mode 1: the request cleared, sub 0,
    // state 5, from 2 (not from its wander, state 1, before it has noticed a player)
    // Attack 2, its throw: state 2's pick (0x822D4CE8..0x822D4D18: a roll, then its carrying byte +0xF3D8 set) enters 4
    // with sub 0; state 4 approaches, winds up and spins, sub 4 sets the request +0xF3DE (0x822D3E18), vt+108 makes the
    // load on it (alloc 0x822D34E8, sub_82481D60) and clears +0xF3D8 (0x822D357C), sub 5 puts state 2 back. Mode 1: the
    // request cleared, sub 0, state 4, from 2, only while carrying (need +0xF3D8 set: start only, not tracked)
    {"harpy", 0x822D3090, 2,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 5, .busy = B(5), .idle = B(2),
       .w = {{W8(0xF3DD, 0), W32(0xF3A8, 0), W32(0xF3A4, 5)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 4, .busy = B(4), .idle = B(2),
       .need_off = 0xF3D8, .need_size = 1, .need_ne = true, .need_val = 0,
       .w = {{W8(0xF3DE, 0), W32(0xF3A8, 0), W32(0xF3A4, 4)}}, .frames = 360}},
     {{0x822D30AC, 0x616BF3A4u}, {0x822D30BC, 0x2B0B0005u}, {0x822D30C8, 0x396BF3DDu}, {0x822D30E0, 0x9BCB0000u},
      {0x822D3290, bl_word(0x822D3290, kFnAlloc)}, {0x822D32B4, bl_word(0x822D32B4, 0x824D6D88)},
      {0x822D35BC, 0x3A73F3A4u}, {0x822D38DC, 0x3BBDF3A8u}, {0x822D3950, 0x616BF3DDu}, {0x822D395C, 0x7D5F59AEu},
      {0x822D46CC, 0x3A94F3A8u}, {0x822D4D44, 0x39600005u}, {0x822D4D48, 0x91730000u}, {0x822D4D4C, 0x92B40000u},
      {0x822D393C, 0x91330000u},
      // (attack 2, its throw: vt+108's state-4 branch, its request +0xF3DE, the load's allocation and registration, the
      // carrying flag it clears; the think's state 4 dispatch and sub-states, sub 0's anim 3, sub 4's request, sub 5's
      // return; state 2's pick of 4 with its carrying test)
      {0x822D30B4, 0x2B0B0004u}, {0x822D30B8, 0x419A0210u}, {0x822D32CC, 0x396BF3DEu}, {0x822D32D0, 0x894B0000u},
      {0x822D32E4, 0x9BCB0000u}, {0x822D34E8, bl_word(0x822D34E8, kFnAlloc)},
      {0x822D3508, bl_word(0x822D3508, 0x82481D60)}, {0x822D3578, 0x614BF3D8u}, {0x822D357C, 0x7FDD59AEu},
      {0x822D35DC, 0x2B0B0005u}, {0x822D35E0, 0x419806DCu}, {0x822D3CC0, 0x3B9CF3A8u}, {0x822D3CC8, 0x2B0B0001u},
      {0x822D3CCC, 0x419803BCu}, {0x822D40B8, 0x38800003u}, {0x822D40CC, bl_word(0x822D40CC, kFnSetAnim)},
      {0x822D3E18, 0x616BF3DEu}, {0x822D3E30, 0x7D3F59AEu}, {0x822D3D2C, 0x39600002u}, {0x822D3D38, 0x91730000u},
      {0x822D4CB0, 0x616BF3D8u}, {0x822D4CE8, 0x2F030001u}, {0x822D4CF0, 0x7D7F58AEu}, {0x822D4CF8, 0x41820054u},
      {0x822D4D18, 0x39600004u}}},
    // Amalaric Sniper: vt+108 sub_822ED590 fires in state 8 when +0xF7E4 is 0, its once-flag +0xF825 is clear and its
    // first sprite's frame is past 0x34 (0x1A8 bytes, sub_82497A20). Its think's state 5 (its aim) enters 8: anim 2
    // (loop), its stand timer +0xF7F0 0.0, the timer +0xF7EC 0.0, +0xF7E4 0, state 8 (0x822EFB20..0x822EFB40); state 8
    // ends in 5 (0x822F057C); neither writes its velocity (it hovers without collision). Mode 1: anim 2, the flag clear,
    // those stores, from 5, standing still meanwhile (no airborne refusal: it has no collision, it hovers)
    // Attack 2, its special: state 5's pick of 9 (0x822EF9BC..0x822EFA24, a cycle end, a roll and a range test) stores
    // +0xF7F0 / +0xF7EC 0.0, +0xF7E4 0, state 9, its direction +0xF7C8 / +0xF7CC zero; state 9's sub 0 tips 5 frames,
    // sub 1 plays anim 5 and vt+108 makes its 16 shots (sub_822F0FC0), sub 4 waits 60 frames and puts state 5 back
    // (0x822F0710..0x822F0720). Mode 1: those stores, from 5, standing still meanwhile
    {"amala", 0x822ED590, 2,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 8, .busy = B(8), .idle = B(5), .anim = {2, -1},
       .loop = {1, 0}, .w = {{W8(0xF825, 0), W32(0xF7F0, 0), W32(0xF7EC, 0), W32(0xF7E4, 0), W32(0xF3A4, 8)}},
       .still = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 9, .busy = B(9), .idle = B(5),
       .w = {{W32(0xF7F0, 0), W32(0xF7EC, 0), W32(0xF7E4, 0), W32(0xF3A4, 9), W32(0xF7C8, 0), W32(0xF7CC, 0)}},
       .still = true}},
     {{0x822ED5D4, 0x614AF3A4u}, {0x822ED5F0, 0x2B0B0008u}, {0x822ED5F4, 0x814A0014u}, {0x822EDFFC, 0x616BF7E4u},
      {0x822EE010, 0x396BF825u}, {0x822EE020, 0x2F0A0034u}, {0x822EE028, 0x9A4B0000u}, {0x822EE0F8, 0x388001A8u},
      {0x822EE118, bl_word(0x822EE118, kFnAlloc)}, {0x822EE134, bl_word(0x822EE134, 0x82497A20)},
      {0x822EE260, 0x3A94F3A4u}, {0x822EF698, 0x617CF7E4u}, {0x822EF69C, 0x615BF7ECu}, {0x822EFB20, 0x38A00001u},
      {0x822EFB24, 0x38800002u}, {0x822EFB2C, bl_word(0x822EFB2C, kFnSetAnim)}, {0x822EFB30, 0x39600008u},
      {0x822EFB38, 0x7FFFDD2Eu}, {0x822EFB3C, 0x7EDFE12Eu}, {0x822EFB40, 0x91740000u}, {0x822F057C, 0x91740000u},
      {0x822EF978, 0x3BDEF7F0u}, {0x822EF998, 0x3BDEF7F0u}, {0x822EFB34, 0xD3FE0000u},
      // (its wait: state 8's sub-state +0xF7E4, 0 on anim 2's cycle end 0x822F0644, 1 on its timer)
      {0x822F053C, 0x3BBDF7E4u}, {0x822F0544, 0x2B0B0001u}, {0x822F0644, 0x8963004Au},
      // (attack 2, its special: vt+108's state-9 branch and sub tests, sub 1's 16 shots (sub_822F0FC0: 0x1A8,
      // sub_82497A20); the think's jump table (state 9's entry), state 9's sub tests, sub 1's anim 5, sub 4's return;
      // state 5's pick of 9 (its cycle-end and roll), its stores and their registers)
      {0x822ED5FC, 0x2B0B0009u}, {0x822ED600, 0x409A0B38u}, {0x822ED608, 0x3AD6F7E4u}, {0x822ED610, 0x2F0B0001u},
      {0x822ED614, 0x419A0924u}, {0x822EE268, 0x2B0B000Cu}, {0x822EE278, 0x398CF470u}, {0x822EE284, 0x398CE298u},
      {0x821DF480, 0x22A023F8u},
      {0x822EDFE4, bl_word(0x822EDFE4, 0x822F0FC0)}, {0x822EDFEC, 0x2F1D0010u}, {0x822F10B4, 0x388001A8u},
      {0x822F10D0, bl_word(0x822F10D0, kFnAlloc)}, {0x822F10EC, bl_word(0x822F10EC, 0x82497A20)},
      {0x822F0694, 0x3B5AF7E4u}, {0x822F069C, 0x2B0B0001u}, {0x822F06A0, 0x41980188u}, {0x822F06A4, 0x419A0084u},
      {0x822F06A8, 0x2B0B0004u}, {0x822F06AC, 0x409A0864u}, {0x822F0754, 0x38800005u},
      {0x822F075C, bl_word(0x822F075C, kFnSetAnim)}, {0x822F0710, 0x39600005u}, {0x822F071C, 0x91740000u},
      {0x822F0720, 0x915A0000u}, {0x822EF9BC, 0x896B004Au}, {0x822EF9C8, 0x3880003Cu}, {0x822EFA0C, 0x39600009u},
      {0x822EFA10, 0xD3FE0000u}, {0x822EFA14, 0x7FFFDD2Eu}, {0x822EFA18, 0x7EDFE12Eu}, {0x822EFA1C, 0x91740000u},
      {0x822EFA20, 0xE9791880u}, {0x822EFA24, 0xF97D0000u}, {0x822EF83C, 0x3BBDF7C8u}, {0x822EF914, 0x3F208293u},
      {0x822EF56C, 0xC3F5F8ECu}, {0x822EF520, 0x3AC00000u}}},
    // Moldy Corpse, the gas: vt+108 sub_8232EBD0 fires in state 6 on its request byte +0xF4FC (0x1AC bytes,
    // sub_824DAC28). Its think's state 6 runs sub-state +0xF4D8: 0 anim 7, 1 to frame 10, 2 sets the request
    // (0x8232F658), 3 back to state 4 (0x8232F640); its walk (state 4) enters 6 with its timers +0xF4E4 / +0xF4E0 0.0
    // and sub 0 (0x8232F470..0x8232F480). Mode 1: the request cleared, those timers, sub 0, state 6, from 4
    {"matan0", 0x8232EBD0, 1,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 6, .busy = B(6), .idle = B(4),
       .w = {{W8(0xF4FC, 0), W32(0xF4E4, 0), W32(0xF4E0, 0), W32(0xF4D8, 0), W32(0xF3A4, 6)}}, .ground = true}},
     {{0x8232EBE4, 0x616BF3A4u}, {0x8232EBEC, 0x2B0B0006u}, {0x8232EBF8, 0x396BF4FCu}, {0x8232EC10, 0x994B0000u},
      {0x8232ECD0, 0x388001ACu}, {0x8232ED44, bl_word(0x8232ED44, kFnAlloc)}, {0x8232ED60, bl_word(0x8232ED60, 0x824DAC28)},
      {0x8232EDF0, 0x3AF7F3A4u}, {0x8232F18C, 0x3B39F4D8u}, {0x8232F470, 0x39600006u}, {0x8232F47C, 0x92B90000u},
      {0x8232F480, 0x91770000u}, {0x8232F5F0, 0x3BDEF4D8u}, {0x8232F6A0, 0x38800007u}, {0x8232F658, 0x616BF4FCu},
      {0x8232F664, 0x7D5F59AEu}, {0x8232F640, 0x91370000u}, {0x8232F1F0, 0x3BBDF4E0u}, {0x8232F204, 0x3BBDF4E0u},
      {0x8232F394, 0x615EF4E4u}, {0x8232F474, 0xD3FE0000u}, {0x8232F478, 0xD3FD0000u},
      // (its waits: sub 1 on frame 10 of anim 7, 0x8232F678; sub 3 on its cycle end, 0x8232F618; 0 / 2 wait on nothing)
      {0x8232F604, 0x2B0B0003u}, {0x8232F618, 0x896B004Au}, {0x8232F678, 0x816B0014u}, {0x8232F67C, 0x2F0B000Au}}},
    // Imp: vt+108 sub_8232A8E8 fires in its state +0xF3B0 7 on its request byte +0xF44F (0x1BC bytes, sub_824DE900).
    // Its own picker sub_8232D668 (from state 4 once its timer +0xF41C passes, 0x8232BD84, which it zeroes after,
    // 0x8232BD88) writes state 5, 6 or 7 with its sub-state (+0xF3B4 / +0xF3B8 / +0xF3BC) 0 (0x8232D6DC..0x8232D734);
    // state 7 sets the request on its timer (0x8232D188 / 0x8232D1A8). docs/research/ai_copies/imp.md has the three
    // attacks: 1 its shot (state 7), 2 its swoop (5), 3 its grab (6; the catch is decided in vt+108, which runs in both
    // modes). Mode 1: the picker's writes (for the shot the request cleared too) and its timer, from 4. Mode 2 (only
    // its AI): the same writes and its target handle +0xF448 from the nearest player's +0x2C (as its states 1 / 2 set
    // it, 0x8232B600 / 0x8232B608: they never run in mode 2); its own think then runs the attack (AttackOwn::run) until
    // the attack's last sub-state sets state 4 itself
    {"imp", 0x8232A8E8, 3,
     {{.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3B0, .atk_state = 7, .busy = B(7), .idle = B(4),
       .w = {{W8(0xF44F, 0), W32(0xF41C, 0), W32(0xF3BC, 0), W32(0xF3B0, 7)},
             {W8(0xF44F, 0), AW{0xF448, hodexe::kAtkCopy, 0x2C}, W32(0xF41C, 0), W32(0xF3BC, 0), W32(0xF3B0, 7)}},
       .run = B(7)},
      {.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3B0, .atk_state = 5, .busy = B(5), .idle = B(4),
       .w = {{W32(0xF41C, 0), W32(0xF3B4, 0), W32(0xF3B0, 5)},
             {AW{0xF448, hodexe::kAtkCopy, 0x2C}, W32(0xF41C, 0), W32(0xF3B4, 0), W32(0xF3B0, 5)}},
       .run = B(5)},
      {.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3B0, .atk_state = 6, .busy = B(6), .idle = B(4),
       .w = {{W32(0xF41C, 0), W32(0xF3B8, 0), W32(0xF3B0, 6)},
             {AW{0xF448, hodexe::kAtkCopy, 0x2C}, W32(0xF41C, 0), W32(0xF3B8, 0), W32(0xF3B0, 6)}},
       .run = B(6), .frames = 720}},
     {{0x8232A904, 0x3AB5F3B0u}, {0x8232A920, 0x2F0B0007u}, {0x8232A92C, 0x396BF44Fu}, {0x8232A940, 0x9B8B0000u},
      {0x8232AA14, 0x388001BCu}, {0x8232AB08, bl_word(0x8232AB08, kFnAlloc)}, {0x8232AB48, bl_word(0x8232AB48, 0x824DE900)},
      {0x8232B1E0, 0x3B39F3B0u}, {0x8232BD84, bl_word(0x8232BD84, 0x8232D668)}, {0x8232D71C, 0x39200007u},
      {0x8232D720, 0x614AF3BCu}, {0x8232D72C, 0x616BF3B0u}, {0x8232D730, 0x7D1F512Eu}, {0x8232D734, 0x7D3F592Eu},
      {0x8232D188, 0x6147F44Fu}, {0x8232D1A8, 0x7E5F39AEu}, {0x8232B9EC, 0x3BDEF41Cu}, {0x8232BD88, 0xD2BE0000u},
      // (the picker's states 5 / 6 and their sub-states; the target handle its states 1 / 2 copy, at its preamble's
      // r27 = obj + 0xF448)
      {0x8232D6DC, 0x39200005u}, {0x8232D6E0, 0x614AF3B4u}, {0x8232D6FC, 0x39200006u}, {0x8232D700, 0x614AF3B8u},
      {0x8232B1E4, 0x617EF448u}, {0x8232B600, 0x815F002Cu}, {0x8232B608, 0x915B0000u}}},
    // Fire Demon: its state is the function in +0xF430 (entry byte +0xF434, timer +0xF3BC). vt+108 sub_8231C830 makes
    // its attack object on +0xF45C (0x19C bytes, sub_824CA6A0), set by its own attack state 0x8231F210. Its pick
    // sub_8231F9A0 (from its hover 0x8231E1B8) stores fn, 1, 0.0: close in 0x8231EE40 (-> F0B0 -> F210 -> F380 ->
    // F508 -> hover) or dive 0x8231E478 (-> E7B8 -> E8F0 -> EB50 -> hover). Mode 1: the pick's stores, only while it
    // hovers with hover's entry done (+0xF434 0); tracked until it hovers again
    {"frdm", 0x8231C830, 2,
     {{.kind = AENTER, .modes = M1, .gate_off = 0xF430, .gate_size = 4, .gate_closed = 0x8231E1B8u,
       .need_off = 0xF434, .need_size = 1, .need_val = 0,
       .w = {{W32(0xF430, 0x8231EE40u), W8(0xF434, 1), W32(0xF3BC, 0)}}},
      {.kind = AENTER, .modes = M1, .gate_off = 0xF430, .gate_size = 4, .gate_closed = 0x8231E1B8u,
       .need_off = 0xF434, .need_size = 1, .need_val = 0,
       .w = {{W32(0xF430, 0x8231E478u), W8(0xF434, 1), W32(0xF3BC, 0)}}}},
     {{0x8231C85C, 0x3929F45Cu}, {0x8231C870, 0x89090000u}, {0x8231C8D8, 0x9B490000u}, {0x8231C980, 0x3880019Cu},
      {0x8231C99C, bl_word(0x8231C99C, kFnAlloc)}, {0x8231C9FC, bl_word(0x8231C9FC, 0x824CA6A0)},
      {0x8231CD40, 0x3BBDF430u}, {0x8231CF58, 0x817D0000u},
      {0x8231E45C, bl_word(0x8231E45C, 0x8231F9A0)}, {0x8231F9F4, 0x396BF430u},
      {0x8231FA00, 0x3D408232u}, {0x8231FA04, 0x394AE478u}, {0x8231FA10, 0x3CE08232u}, {0x8231FA14, 0x38E7E478u},
      {0x8231FA20, 0x394AEE40u}, {0x8231FA2C, 0x3CE08232u}, {0x8231FA30, 0x38E7EE40u}, {0x8231FA38, 0x90EB0000u},
      {0x8231FA44, 0x6129F434u}, {0x8231FA48, 0x614AF3BCu}, {0x8231FA4C, 0x38C00001u}, {0x8231FA50, 0xC00830C4u},
      {0x8231FA54, 0x7CDF49AEu}, {0x8231FA58, 0x7C1F552Eu},
      // (the entry bytes: hover's and close in's; the chain to the attack's request and back to hover)
      {0x8231E1D8, 0x3BBDF434u}, {0x8231E1EC, 0x88FD0000u}, {0x8231EE60, 0x3B5AF434u}, {0x8231EE74, 0x88FA0000u},
      {0x8231EF18, 0x9BBA0000u}, {0x8231F06C, 0x394AF0B0u}, {0x8231F1C8, 0x3929F210u}, {0x8231F24C, 0x6124F45Cu},
      {0x8231F284, 0x7CE321AEu}, {0x8231F340, 0x38C6F380u}, {0x8231F630, 0x3CE08232u}, {0x8231F640, 0x3967E1B8u},
      {0x8231F648, 0x91690000u},
      // (the dive's chain back to hover)
      {0x8231E508, 0x394AE7B8u}, {0x8231E528, 0x3908E7B8u}, {0x8231EE00, 0x394AE1B8u}, {0x8231EE1C, 0x3929E1B8u}}},
    // Sea Demon: as the Fire Demon (+0xF430 / +0xF434 / +0xF3BC). vt+108 sub_8234D9F0 builds its jointed strike body on
    // +0xF45C (0x150C bytes, sub_82503558), set by its own strike state 0x823507E8. Its pick sub_82351028 (from its
    // hover 0x8234F7C0): strike 0x823503F0 (-> 688 -> 7E8 -> 958 -> AC0 -> hover). Mode 1: the pick's stores, only
    // while it hovers with hover's entry done (its dive 0x8234FA68 is left to its own code)
    {"sedm", 0x8234D9F0, 1,
     {{.kind = AENTER, .modes = M1, .gate_off = 0xF430, .gate_size = 4, .gate_closed = 0x8234F7C0u,
       .need_off = 0xF434, .need_size = 1, .need_val = 0,
       .w = {{W32(0xF430, 0x823503F0u), W8(0xF434, 1), W32(0xF3BC, 0)}}}},
     {{0x8234DA1C, 0x3908F45Cu}, {0x8234DA30, 0x88A80000u}, {0x8234DAAC, 0x9AC80000u}, {0x8234DB70, 0x3880150Cu},
      {0x8234DB8C, bl_word(0x8234DB8C, kFnAlloc)}, {0x8234DBA8, bl_word(0x8234DBA8, 0x82503558)},
      {0x8234E210, 0x3BBDF430u}, {0x8234E428, 0x817D0000u},
      {0x8234FA48, bl_word(0x8234FA48, 0x82351028)}, {0x8235107C, 0x396BF430u},
      {0x823510A4, 0x3D408235u}, {0x823510B4, 0x3CE08235u}, {0x823510B8, 0x38E703F0u}, {0x823510C0, 0x90EB0000u},
      {0x823510CC, 0x6129F434u}, {0x823510D0, 0x614AF3BCu}, {0x823510D4, 0x38C00001u}, {0x823510D8, 0xC00830C4u},
      {0x823510DC, 0x7CDF49AEu}, {0x823510E0, 0x7C1F552Eu},
      {0x8234F7E0, 0x3BBDF434u}, {0x8234F7F4, 0x88FD0000u}, {0x82350410, 0x3B5AF434u}, {0x82350424, 0x897A0000u},
      {0x823504C8, 0x9B9A0000u}, {0x82350824, 0x6124F45Cu}, {0x8235085C, 0x7CE321AEu},
      {0x82350BE8, 0x3CE08235u}, {0x82350BF8, 0x3967F7C0u}, {0x82350C00, 0x91690000u}}},
    // Succubus, her leap and bite: her state is the function in +0xF3A8, its sub-state +0xF3AC. Her approach's roll
    // sub_8234BA28 stores +0xF3AC 0 and +0xF3A8 = the leap 0x823498B8 (its sub 0 plays anim 4); its lunge's touch sets
    // the bite 0x82349DA8, during which her vt+108 sub_82347AA8 holds the player (sub_82449328) and lets go whenever her
    // state is no longer the bite (sub_824493F0). Mode 1: the roll's stores, from her walk 0x82348B10, turned to her
    // target first, not in the air; tracked until she walks again
    {"sakyu", 0x82347AA8, 1,
     {{.kind = AENTER, .modes = M1, .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0x82348B10u,
       .w = {{W32(0xF3AC, 0), W32(0xF3A8, 0x823498B8u)}}, .ground = true, .face = true}},
     {{0x82348258, 0x616BF3A8u}, {0x8234825C, 0x7D7F582Eu},
      {0x82348DD8, bl_word(0x82348DD8, 0x8234BA28)}, {0x8234BB00, 0x3D208235u}, {0x8234BB04, 0x392998B8u},
      {0x8234BB10, 0x614AF3ACu}, {0x8234BB14, 0x616BF3A8u}, {0x8234BB18, 0x39000000u}, {0x8234BB1C, 0x7D1F512Eu},
      {0x8234BB20, 0x7D3F592Eu},
      // (the leap: its sub-state, sub 0's anim 4, its return to walk, the bite)
      {0x823498D8, 0x3B7BF3ACu}, {0x823498DC, 0x817B0000u}, {0x82349D48, 0x38800004u},
      {0x82349D54, bl_word(0x82349D54, kFnSetAnim)}, {0x82349D90, 0x917B0000u}, {0x82349968, 0x3D408235u},
      {0x82349970, 0x616BF3A8u}, {0x82349974, 0x394A8B10u}, {0x82349978, 0x7D5F592Eu}, {0x82349AC0, 0x3D208235u},
      {0x82349AC4, 0x39299DA8u}, {0x82349AD0, 0x7D3F592Eu}, {0x82349AD4, 0x93DB0000u},
      // (vt+108's hold and its let-go; the bite's returns to walk)
      {0x82347B64, 0x615FF418u}, {0x82347BE8, 0x3D408235u}, {0x82347BEC, 0x616BF3A8u}, {0x82347BF0, 0x394A9DA8u},
      {0x82347BF8, 0x7F0B5040u}, {0x82347FDC, bl_word(0x82347FDC, 0x82449328)},
      {0x82348014, bl_word(0x82348014, 0x824493F0)}, {0x82349E48, 0x396A8B10u}, {0x8234A2CC, 0x3D408235u},
      {0x8234A2D4, 0x394A8B10u}}},
    // Gurkha Master: its state is the function in +0xF3C8, set by sub_82364788 (fn, its timer +0xF3B4 0.0, entry byte
    // +0xF3CC 1; then its blade re-attached when detached, never so in rest: every way into rest passes that setter).
    // Its decide (from rest) passes attack A 0x823651A8 (model animation 4) or B 0x82365880 (5); both end in rest
    // through the setter. Mode 1: the setter's three stores, only while it rests 0x82364CF0, on the ground; tracked
    // until it rests again. It has no sprite (no_sprite)
    {"troop", 0x82364338, 2,
     {{.kind = AENTER, .modes = M1, .gate_off = 0xF3C8, .gate_size = 4, .gate_closed = 0x82364CF0u,
       .w = {{W32(0xF3C8, 0x823651A8u), W32(0xF3B4, 0), W8(0xF3CC, 1)}}, .ground = true, .no_sprite = true},
      {.kind = AENTER, .modes = M1, .gate_off = 0xF3C8, .gate_size = 4, .gate_closed = 0x82364CF0u,
       .w = {{W32(0xF3C8, 0x82365880u), W32(0xF3B4, 0), W8(0xF3CC, 1)}}, .ground = true, .no_sprite = true}},
     {{0x82364518, 0x616BF3C8u}, {0x8236451C, 0x7D7F582Eu},
      // (the setter, whole: its compare, its three stores, the dying return, the blade test and its tail call)
      {0x8236478C, 0x396BF3C8u}, {0x82364794, 0x7F0A2040u}, {0x82364798, 0x4D9A0020u}, {0x823647A0, 0x908B0000u},
      {0x823647B0, 0x614AF3B4u}, {0x823647B4, 0x6108F3CCu}, {0x823647B8, 0x38E00001u}, {0x823647C0, 0xC00B30C4u},
      {0x823647C4, 0x7C03552Eu}, {0x823647C8, 0x7CE341AEu}, {0x823647CC, 0x4C820020u}, {0x823647E4, 0x816300CCu},
      {0x823647E8, 0x816B0060u}, {0x823647F4, 0x816B0000u}, {0x823647F8, 0x556B0739u}, {0x82364800, 0x4806AE38u},
      // (decide's attacks and its setter call; rest's call of decide)
      {0x82364B88, 0x3D608236u}, {0x82364B8C, 0x388B5880u}, {0x82364C00, 0x3D608236u}, {0x82364C04, 0x388B51A8u},
      {0x82364C3C, 0x3D608236u}, {0x82364C40, 0x388B5880u}, {0x82364C48, bl_word(0x82364C48, 0x82364788)},
      {0x82364DB4, bl_word(0x82364DB4, 0x82364808)},
      // (A's and B's entries and model animations, their returns to rest)
      {0x823651BC, 0x3908F3CCu}, {0x823651D4, 0x88A80000u}, {0x823651DC, 0x3BC00004u}, {0x82365208, 0x93CB006Cu},
      {0x82365898, 0x3908F3CCu}, {0x823658B0, 0x88A80000u}, {0x823658B8, 0x3B600005u}, {0x823658E4, 0x936B006Cu},
      {0x82365350, 0x3D608236u}, {0x82365358, 0x388B4CF0u}, {0x8236535C, bl_word(0x8236535C, 0x82364788)},
      {0x823659B8, 0x3D608236u}, {0x823659C0, 0x388B4CF0u}, {0x823659C4, bl_word(0x823659C4, 0x82364788)}}},
    // Spittle Bone, its head-shake spit: its think calls sub_822FCD58 (0x822F9780) while its gate +0xF43C is set (set
    // only by its preamble's timer while "Spit", +0xF3B0, is on; never cleared) and its state is not 7 / 8; its sub-
    // state +0xF3A8: 0 waits +0xF444, then sub 1 and the swing time +0xF448 2.0 (0x822FCF54..0x822FCF60); vt+108
    // sub_822F7658 makes the spit at sub 1 (0x1B0 bytes, sub_8249A4C8, handle +0xF438) and holds it at its mouth in
    // sub 2; sub 3 ends it and sets sub 0, +0xF444 5.0 (0x822FCE30..0x822FCE50). Mode 1: the gate, sub 1, +0xF448 2.0,
    // from sub 0, with its Spit box on
    {"boosk", 0x822F7658, 1,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A8, .atk_state = 1, .busy = B(1) | B(2) | B(3), .idle = B(0),
       .need_off = 0xF3B0, .need_size = 4, .need_ne = true, .need_val = 0,
       .w = {{W8(0xF43C, 1), W32(0xF3A8, 1), W32(0xF448, 0x40000000u)}}}},
     {{0x822F766C, 0x616BF43Cu}, {0x822F7670, 0x7D6358AEu}, {0x822F7678, 0x418202E4u}, {0x822F7680, 0x616BF3A4u},
      {0x822F7688, 0x2B0B0007u}, {0x822F7694, 0x616BF3A8u}, {0x822F769C, 0x2B0B0001u}, {0x822F76A0, 0x419A0178u},
      {0x822F76A4, 0x2B0B0002u}, {0x822F76A8, 0x409A02B4u}, {0x822F781C, 0x3B9CF438u}, {0x822F7828, 0x409A0134u},
      {0x822F7888, 0x388001B0u}, {0x822F78D0, bl_word(0x822F78D0, kFnAlloc)},
      {0x822F7930, bl_word(0x822F7930, 0x8249A4C8)}, {0x822F7950, 0x917C0000u}, {0x822F7984, 0x3A73F43Cu},
      {0x822F79A8, 0x616BF3B0u}, {0x822F79B0, 0x2B0B0000u}, {0x822F79B4, 0x419A0024u}, {0x822F79D4, 0x9AB30000u},
      {0x822F9758, 0x89730000u}, {0x822F9760, 0x41820024u}, {0x822F9768, 0x2B0B0007u}, {0x822F9770, 0x2B0B0008u},
      {0x822F9780, bl_word(0x822F9780, 0x822FCD58)}, {0x822FCD80, 0x2B0B0007u}, {0x822FCD90, 0x38E7F3A8u},
      {0x822FCD9C, 0x81670000u}, {0x822FCDA0, 0x2B0B0001u}, {0x822FCDA4, 0x41980154u}, {0x822FCDA8, 0x419A0144u},
      {0x822FCDAC, 0x2B0B0003u}, {0x822FCDB0, 0x419800ACu}, {0x822FCDB4, 0x409A01ECu}, {0x822FCDBC, 0x3908F438u},
      {0x822FCE00, 0x93C80000u}, {0x822FCE30, 0x93C70000u}, {0x822FCE40, 0x614AF444u}, {0x822FCE48, 0xC00B3394u},
      {0x822FCE50, 0x7C1F552Eu}, {0x822FCEE4, 0x39600003u}, {0x822FCEEC, 0x39600002u}, {0x822FCEF0, 0x91670000u},
      {0x822FCF00, 0x396BF444u}, {0x822FCF3C, 0xC1AA3BCCu}, {0x822FCF54, 0x39400001u}, {0x822FCF58, 0x616BF448u},
      {0x822FCF5C, 0x91470000u}, {0x822FCF60, 0x7C1F5D2Eu}}},
    // Lerajie: vt+108 sub_822E3EE8 makes its arrow when its flag +0xF3E8 is set (cleared 0x822E3F14, 0x1B4 bytes,
    // sub_824F1B00, handle +0xF3E4). Its think applies its "next state" +0xF3A8 at its end (0x822E4078..0x822E4090,
    // sub_822E40B0: state = pending 0x822E4658, pending -1 0x822E4650): 3 (0x822E427C) / 5 (0x822E42D4) zero its velocity
    // and set sub +0xF3AC 0, +0xF3B0 2.0 and animation 4|6 / 8|10. sub_822E46D0's sub 0 sets the flag (0x822E4944),
    // sub 1 holds 2 s and plays the release, sub 2 waits for its first run (0x822E4790), and sub 3 waits for the arrow,
    // then pending 0 (state 3) or 4 (state 5) (0x822E471C..0x822E4780). Its rest (0) asks for 3 and its wary state (4)
    // for 5. Mode 1: next state 3 from 0 (it faces its target first, as its rest does), next state 5 from 4
    {"snip0", 0x822E3EE8, 2,
     {{.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(0),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 3)}}, .ground = true,
       .face = true},
      {.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 5, .busy = B(5), .idle = B(4),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 5)}}, .ground = true}},
     {{0x822E3EFC, 0x396BF3E8u}, {0x822E3F00, 0x894B0000u}, {0x822E3F14, 0x994B0000u}, {0x822E3F60, 0x388001B4u},
      {0x822E3F6C, bl_word(0x822E3F6C, kFnAlloc)}, {0x822E3F88, bl_word(0x822E3F88, 0x824F1B00)},
      {0x822E3FA8, 0x614AF3E4u}, {0x822E3FAC, 0x7D7F512Eu},
      {0x822E3FDC, 0x616BF3A4u}, {0x822E3FE4, 0x2B0B0001u}, {0x822E3FE8, 0x41980084u}, {0x822E3FEC, 0x2B0B0003u},
      {0x822E3FF4, 0x419A0058u}, {0x822E3FF8, 0x2B0B0005u}, {0x822E3FFC, 0x41980020u}, {0x822E4000, 0x419A004Cu},
      {0x822E4044, bl_word(0x822E4044, 0x822E4C78)}, {0x822E4054, bl_word(0x822E4054, 0x822E46D0)},
      {0x822E4074, bl_word(0x822E4074, 0x822E4990)}, {0x822E407C, 0x616BF3A8u}, {0x822E4084, 0x2F0BFFFFu},
      {0x822E4090, bl_word(0x822E4090, 0x822E40B0)},
      // (the entry: its fields, its switch's cases 3 / 5, their stores, the state and pending stores, the animation)
      {0x822E40D4, 0x3B5AF3A8u}, {0x822E40E8, 0x394AF3ACu}, {0x822E40EC, 0x396BF3B0u}, {0x822E4118, 0x60D9F3A4u},
      {0x822E4124, 0x2B090007u}, {0x822E412C, 0x7D2903A6u}, {0x822E4130, 0x2F090000u}, {0x822E413C, 0x405A0140u},
      {0x822E4144, 0x405A0190u}, {0x822E429C, 0x938A0000u}, {0x822E42A4, 0xD00B0000u}, {0x822E42A8, 0xF93F0080u},
      {0x822E42CC, 0x617D0004u}, {0x822E42FC, 0x938A0000u}, {0x822E4300, 0xD00B0000u}, {0x822E4304, 0xF93F0080u},
      {0x822E4328, 0x617D0008u}, {0x822E4650, 0x92FA0000u}, {0x822E4658, 0x7D5FC92Eu},
      {0x822E46B8, bl_word(0x822E46B8, kFnSetAnim)},
      // (the shot: its sub-state field, sub 0's flag store, sub 2's wait, sub 3's pick and pending store)
      {0x822E46E4, 0x3BBDF3ACu}, {0x822E46EC, 0x2B0B0001u}, {0x822E46F8, 0x2B0B0003u}, {0x822E46FC, 0x4198008Cu},
      {0x822E492C, 0x614AF3E8u}, {0x822E4944, 0x7D7F51AEu}, {0x822E4790, 0x896B0049u}, {0x822E4714, 0x39200004u},
      {0x822E471C, 0x394BFFFDu}, {0x822E4770, 0x396BF3A8u}, {0x822E4778, 0x2F0AFFFFu}, {0x822E4780, 0x90EB0000u}}},
    // Yorick, the kick: its walk (state 1, on the ground, 0x823578E0) picks it (0x82357914..0x82357968): +0xF428 1.0,
    // +0xF440 0.5, sub +0xF414 0, +0xF420 0.0, state 3. State 3's sub 0 (0x82357568) zeroes vx, plays anim 1 (looped)
    // and faces the player (0x82357260). Sub 1 kicks its skull at frame > 5 (0x823572CC, sub_82358960, sound 0xAA) and
    // ends at anim 1's cycle end (0x8235740C): state 1. Mode 1: the walk's stores, from 1, on the ground
    {"succ", 0x82355E58, 1,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(1),
       .w = {{W32(0xF428, 0x3F800000u), W32(0xF440, 0x3F000000u), W32(0xF414, 0), W32(0xF420, 0), W32(0xF3A4, 3)}},
       .ground = true}},
     {{0x82356BE8, 0x3B39F3A4u}, {0x82356BF8, 0x2B0B0001u}, {0x82356C00, 0x419A0A28u}, {0x82356C04, 0x2B0B0003u},
      {0x82356C0C, 0x419A0688u}, {0x82356C10, 0x2B0B0005u}, {0x82356C14, 0x4198048Cu},
      // (the walk's pick: its ground test, its stores and the constants they load, its state store)
      {0x823578E0, bl_word(0x823578E0, 0x82240348)}, {0x8235762C, 0xC3D8F5C4u}, {0x82357864, 0x615BF440u},
      {0x823578F0, 0x7FDFDA14u}, {0x82357918, 0xC018F4DCu}, {0x82357924, 0x616BF428u}, {0x8235792C, 0x7C1F5D2Eu},
      {0x8235793C, 0xC018FD38u}, {0x82357944, 0xD01E0000u}, {0x82357940, 0x616BF414u}, {0x82357950, 0x7EFF592Eu},
      {0x82357948, 0x614AF420u}, {0x82357954, 0x7FDF552Eu}, {0x82357968, 0x39200003u}, {0x82357960, 0x91390000u},
      {0x82102FDC, 0x3F800000u}, {0x82103838, 0x3F000000u}, {0x821030C4, 0x00000000u},
      // (the kick: sub 0's velocity store, animation and turn; sub 1's frame test, the skull, its cycle-end wait, the
      // state 1 store)
      {0x82357298, 0x3B5AF414u}, {0x823572A0, 0x2B0B0001u}, {0x823572A4, 0x419802C4u}, {0x82357570, 0xD03F0080u},
      {0x82357580, 0x38A00001u}, {0x82357584, 0x38800001u}, {0x82357594, bl_word(0x82357594, kFnSetAnim)},
      {0x8235759C, 0x917A0000u}, {0x823575A0, 0x4BFFFCB8u}, {0x82357260, bl_word(0x82357260, kFnFaceTo)},
      {0x823572CC, 0x2F0B0005u}, {0x823573F4, bl_word(0x823573F4, 0x82358960)}, {0x8235740C, 0x896B004Au},
      {0x8235752C, 0x39600001u}, {0x82357538, 0x91790000u}}},
    // White Dragon: its watch (state 2, 0x82368C48) picks every 2 s (sub_8236BD68, 0x82368CC8): state 3 (its breath) or
    // 4 (its neck swing) (0x82368D28..0x82368D34), sub +0xF3A8 0 (0x82368D48), +0xFA70 0.0 (0x82368D54); its repeat
    // count / last pick (+0xFA6C, +0xFA68) only steer its own next pick: not written. Its breath object is made once by
    // vt+108 sub_823689C8 in state 0 (0x82368AC0, sub_8249A4C8, handle +0xFCE8). The breath's state (sub_823697A8) turns
    // it on after its 1 s aim (0x82369B10), off after 1.5 s (0x82369898), and is done. Both attacks end in state 2
    // (0x82368C10). Mode 1: those stores, from 2
    {"wdrag", 0x823689C8, 2,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(2),
       .w = {{W32(0xF3A8, 0), W32(0xFA70, 0), W32(0xF3A4, 3)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 4, .busy = B(4), .idle = B(2),
       .w = {{W32(0xF3A8, 0), W32(0xFA70, 0), W32(0xF3A4, 4)}}}},
     {{0x82368AB8, 0x616BF3A4u}, {0x82368AC0, 0x2B0B0000u}, {0x82368AC4, 0x409A0090u}, {0x82368AD4, 0x388001B0u},
      {0x82368ADC, bl_word(0x82368ADC, kFnAlloc)}, {0x82368B3C, bl_word(0x82368B3C, 0x8249A4C8)},
      {0x82368B4C, 0x616BFCE8u}, {0x82368B50, 0x7C7F592Eu},
      // (the think: its switch, states 3 / 4 and their return to 2 with +0xFA70 -1.0)
      {0x82368B7C, 0x3BBDF3A4u}, {0x82368B84, 0x2B0B0001u}, {0x82368B90, 0x2B0B0003u}, {0x82368B94, 0x419800B4u},
      {0x82368B98, 0x419A0084u}, {0x82368B9C, 0x2B0B0005u}, {0x82368BA0, 0x41980010u},
      {0x82368BCC, bl_word(0x82368BCC, 0x82369D90)}, {0x82368C38, bl_word(0x82368C38, 0x823697A8)},
      {0x82368C08, 0x39200002u}, {0x82368C10, 0x913D0000u}, {0x82368C14, 0xC00B0004u}, {0x82368D78, 0x614AFA70u},
      {0x82368D7C, 0x7C1F552Eu}, {0x82368C4C, 0x616BFCECu},
      // (the watch's pick: its stores)
      {0x82368CA8, 0x3BDEFA70u}, {0x82368CC8, bl_word(0x82368CC8, 0x8236BD68)}, {0x82368D28, 0x39600004u},
      {0x82368D30, 0x39600003u}, {0x82368D34, 0x917D0000u}, {0x82368D44, 0x616BF3A8u}, {0x82368D48, 0x7D5F592Eu},
      {0x82368D50, 0xC00B30C4u}, {0x82368D54, 0xD01E0000u}, {0x821030C4, 0x00000000u},
      // (the breath's sub-state 0 and its timer, the breath on / off; the swing's sub-state 0)
      {0x82369840, 0x3B9CF3A8u}, {0x82369848, 0x2B0B0001u}, {0x8236984C, 0x41980300u}, {0x82369D54, 0x616BFA74u},
      {0x82369D60, 0x7C3F5D2Eu}, {0x82369D78, 0x937C0000u}, {0x82369B10, 0x9B6B0170u}, {0x82369898, 0x9B6B0170u},
      {0x8236A024, 0x3B18F3A8u}, {0x8236A02C, 0x2B0B0001u}, {0x8236A030, 0x41980794u}}},
    // Disc Armor: vt+108 sub_822DAD70 makes its disc on its throw request +0xF3C4 (cleared 0x822DAD9C, 0x1EC bytes,
    // sub_824AE210, handle +0xF3C0). Its think applies its "next state" +0xF3A8 first (0x822DAE58..0x822DAE68,
    // sub_822DAEF0: velocity 0 0x822DAF94; state = request 0x822DB10C, request -1 0x822DB104); 3 (0x822DB090) sets sub
    // +0xF3AC 0, anim 2 and faces its target (0x822DB088). sub_822DB568: sub 0 sets the request at key 0x15
    // (0x822DB7C4..0x822DB7E4), sub 1 waits for the disc's return, catches it (anim 3, sound 0xC5), and sub 2 at the
    // anim's first run (0x822DB5A4) asks for 0 or 2 (0x822DB618). Its states 0 / 1 / 2 ask for 3. Mode 1: next
    // state 3, from 0 / 1 / 2
    {"disk00", 0x822DAD70, 1,
     {{.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(0) | B(1) | B(2),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 3)}}, .ground = true}},
     {{0x822DAD84, 0x396BF3C4u}, {0x822DAD88, 0x894B0000u}, {0x822DAD9C, 0x994B0000u}, {0x822DADE0, 0x388001ECu},
      {0x822DADEC, bl_word(0x822DADEC, kFnAlloc)}, {0x822DAE08, bl_word(0x822DAE08, 0x824AE210)},
      {0x822DAE28, 0x614AF3C0u}, {0x822DAE2C, 0x7D7F512Eu},
      {0x822DAE58, 0x616BF3A8u}, {0x822DAE60, 0x2F0BFFFFu}, {0x822DAE68, bl_word(0x822DAE68, 0x822DAEF0)},
      {0x822DAE78, 0x616BF3A4u}, {0x822DAE80, 0x2B0B0001u}, {0x822DAE84, 0x41980044u}, {0x822DAE88, 0x2B0B0003u},
      {0x822DAE8C, 0x4198002Cu}, {0x822DAE90, 0x419A001Cu}, {0x822DAEB0, bl_word(0x822DAEB0, 0x822DB568)},
      {0x822DAEC0, bl_word(0x822DAEC0, 0x822DB318)}, {0x822DAED0, bl_word(0x822DAED0, 0x822DB180)},
      // (the entry: its fields, its switch's case 3, its stores, the state and request stores, the animation)
      {0x822DAF08, 0x3B7BF3ACu}, {0x822DAF60, 0x3B39F3A8u}, {0x822DAF90, 0x2B0B0007u}, {0x822DAF94, 0xF95F0080u},
      {0x822DAF9C, 0x7D6903A6u}, {0x822DAFA0, 0x2F0B0000u}, {0x822DAFAC, 0x405A00E4u}, {0x822DB090, 0x935B0000u},
      {0x822DB094, 0x3BA00002u}, {0x822DB098, 0x4BFFFFECu}, {0x822DB088, bl_word(0x822DB088, 0x822DC058)},
      {0x822DB104, 0x92D90000u}, {0x822DB10C, 0x916A0000u}, {0x822DB168, bl_word(0x822DB168, kFnSetAnim)},
      // (the throw: its sub-state field, sub 0's key and request store, sub 2's wait and its request stores)
      {0x822DB580, 0x3BBDF3ACu}, {0x822DB588, 0x2B0B0001u}, {0x822DB58C, 0x41980214u}, {0x822DB594, 0x2B0B0003u},
      {0x822DB7C4, bl_word(0x822DB7C4, 0x823D4098)}, {0x822DB7CC, 0x2B0B0015u}, {0x822DB7DC, 0x614AF3C4u},
      {0x822DB7E4, 0x7D7F51AEu}, {0x822DB5A4, 0x896B0049u}, {0x822DB5D0, 0x2F0AFFFFu}, {0x822DB610, 0x2F09FFFFu},
      {0x822DB618, 0x914B0000u}}},
    // Cave Troll: its think's table (0x821DF038, base 0x822FE234): decide (3, 0x822FE6AC) picks at step 1 by distance
    // and stores state N (0x822FE8FC) and step +0xF3C8 0 (0x822FE900); each attack's step 0 faces it, stops it and plays
    // its animation itself (6 0x822FF418, 5 0x822FF1AC, 7 0x822FF90C). 6: vt+108 sub_822FDA28 makes its hit object
    // after 0.5 s (0x822FDC98, flag +0xF41C) and ends it in state 3 (0x822FDB94); 5: the leap ends at its landing
    // (0x822FEE14); 7: the flail ends at 0x822FF6BC. Mode 1: step 0, state N, from 3 once its step 0 has run (need:
    // +0xF3C8 != 0, its lists set up), on the ground
    {"cyupa", 0x822FDA28, 3,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 6, .busy = B(6), .idle = B(3),
       .need_off = 0xF3C8, .need_size = 4, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF3C8, 0), W32(0xF3A4, 6)}}, .ground = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 5, .busy = B(5), .idle = B(3),
       .need_off = 0xF3C8, .need_size = 4, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF3C8, 0), W32(0xF3A4, 5)}}, .ground = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 7, .busy = B(7), .idle = B(3),
       .need_off = 0xF3C8, .need_size = 4, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF3C8, 0), W32(0xF3A4, 7)}}, .ground = true}},
     {{0x822FE1F8, 0x3AF7F3A4u}, {0x822FE1FC, 0x6176F3C8u}, {0x822FE204, 0x2B0B000Au}, {0x822FE214, 0x398CF038u},
      {0x822FE21C, 0x3D808230u}, {0x822FE220, 0x398CE234u}, {0x821DF03C, 0x00CC0478u}, {0x821DF040, 0x07740A58u},
      {0x821DF044, 0x11801360u},
      // (decide: its step test, its picks' states and their stores, its step 0's step 1)
      {0x822FE6B4, 0x2B0B0001u}, {0x822FE6B8, 0x41980250u}, {0x822FE784, 0x39600007u}, {0x822FE798, 0x39600006u},
      {0x822FE7F0, 0x39600005u}, {0x822FE8F8, 0x39400000u}, {0x822FE8FC, 0x91770000u}, {0x822FE900, 0x915E0000u},
      {0x822FE994, 0x915E0000u}, {0x822FE99C, 0x616BF3DCu}, {0x822FE9A0, 0x7FDF5D2Eu},
      // (6: step 0's stores; vt+108's state / step tests, its hit object, its end in state 3)
      {0x822FF3B4, 0x7D7FB02Eu}, {0x822FF3BC, 0x2B0B0001u}, {0x822FF3C0, 0x41980058u}, {0x822FF558, 0xD3DF0080u},
      {0x822FF564, 0x915C0000u}, {0x822FF568, 0x38800003u}, {0x822FF56C, 0x7FDF5D2Eu}, {0x822FDA68, 0x3BBDF3A4u},
      {0x822FDA80, 0x2B0B0005u}, {0x822FDA84, 0x419A02A8u}, {0x822FDA88, 0x2B0B0006u}, {0x822FDA94, 0x3B7BF3C8u},
      {0x822FDA9C, 0x2F0B0001u}, {0x822FDAA4, 0x2F0B0002u}, {0x822FDC08, 0x610BF41Cu}, {0x822FDC90, 0x38800330u},
      {0x822FDC98, bl_word(0x822FDC98, kFnAlloc)}, {0x822FDB8C, 0x39600003u}, {0x822FDB90, 0x92FB0000u},
      {0x822FDB94, 0x917D0000u},
      // (5: step 0's stores and animation, its landing's end; vt+108's step tests and its hit object)
      {0x822FEC94, 0x2B0B0001u}, {0x822FEC98, 0x41980514u}, {0x822FF31C, 0xD3DF0080u},
      {0x822FF36C, bl_word(0x822FF36C, kFnSetAnim)}, {0x822FF3A8, 0x616BF3DCu}, {0x822FF3AC, 0x915C0000u},
      {0x822FEE0C, 0x39600003u}, {0x822FEE14, 0x91770000u}, {0x822FEE18, 0x915C0000u}, {0x822FDD30, 0x3B5AF3C8u},
      {0x822FDD38, 0x2F0B0003u}, {0x822FDD40, 0x2F0B0004u}, {0x822FE03C, 0x38800330u},
      {0x822FE044, bl_word(0x822FE044, kFnAlloc)},
      // (7: step 0's animation and step store, its end in state 3)
      {0x822FF59C, 0x2B0B0001u}, {0x822FF5A0, 0x4198036Cu}, {0x822FFA8C, 0x38800003u},
      {0x822FFA94, bl_word(0x822FFA94, kFnSetAnim)}, {0x822FFACC, 0x91590000u}, {0x822FFAD0, 0x4BFFEEC8u},
      {0x822FF6B0, 0x39400003u}, {0x822FF6BC, 0x91570000u}}},
    // Glasya Labolas, its beam: vt+108 sub_82320A40 runs state 6 (+0xF3A4) steps 3-4 (+0xF3D0): step 3 aims its beam
    // object +0xFEBC (made in its state 0, sub_824AB048) and switches it on, step 4 holds it 100/60 s (+0xF3DC += dt x 60
    // past 100.0, 0x82320B30), then anim 10, step 0, state 1 (0x82320B7C..0x82320B88). Its idle (state 1) enters 6:
    // +0xF3C8 = {+0xF3E0 (its facing, set each think 0x82320DDC), 0.0}, +0xF3DC 0.0, +0xF3D0 0, state 6
    // (0x82321304..0x82321340); state 6 step 0 zeroes vx (0x82321EF4) and plays anim 17. Mode 1: those stores, from 1
    {"grasha", 0x82320A40, 1,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 6, .busy = B(6), .idle = B(1),
       .w = {{AW{0xF3C8, hodexe::kAtkCopy, 0xF3E0}, W32(0xF3CC, 0), W32(0xF3DC, 0), W32(0xF3D0, 0), W32(0xF3A4, 6)}},
       .ground = true}},
     {{0x82320A5C, 0x3B39F3A4u}, {0x82320A60, 0x615BFEBCu}, {0x82320AE8, bl_word(0x82320AE8, 0x824AB048)},
      {0x82320AFC, 0x2B0B0006u}, {0x82320B00, 0x409A0264u}, {0x82320B08, 0x3BBDF3D0u}, {0x82320B10, 0x2F0B0003u},
      {0x82320B18, 0x2F0B0004u}, {0x82320B30, 0xC1AB4464u}, {0x82320B7C, 0x39600001u}, {0x82320B84, 0x931D0000u},
      {0x82320B88, 0x91790000u}, {0x82320DD0, 0x3A94F3E0u}, {0x82320DDC, 0xD0140000u}, {0x82320DF0, 0xC3F7F824u},
      {0x82320DF8, 0x3A73F3A4u}, {0x82320E10, 0x3A400000u}, {0x821DF324, 0x0FEC14B8u}, {0x82321304, 0x39000006u},
      {0x82321308, 0x616BF3DCu}, {0x8232130C, 0x91130000u}, {0x82321310, 0x7FFF5D2Eu}, {0x82321320, 0x60E9F3C8u},
      {0x82321328, 0x614AF3D0u}, {0x82321338, 0x7E5F512Eu}, {0x82321340, 0x7D7F492Au}, {0x82321E40, 0x3BBDF3D0u},
      {0x82321E48, 0x2B0B0001u}, {0x82321EF4, 0xD3FF0080u}, {0x82321F08, 0x38800011u},
      {0x82321F14, bl_word(0x82321F14, kFnSetAnim)}, {0x82321F1C, 0x915D0000u}}},
    // The Witch: vt+108 sub_822E7EB0 fires her floor spell on request byte +0xF3F8 (0x284 bytes, sub_825061F0, at
    // +0xF3F0) and her spell on +0xF3F9 (0x1BC bytes, sub_82507830(.., 8, 20)). Her think applies a pending state
    // +0xF3A8 when not -1 (sub_822E8028: state = it, pending -1, 0x822E8870..0x822E887C). 3: her flight to a spot near the
    // player, then the cast (sub_822E8E78 sub-states +0xF3AC 6-8: anim 1, the request at its picture 19, 0x822E8FCC; back
    // to state 0 through pending 0, 0x822E8F2C); 2: her floor spell (sub_822E8C18: the floor point and request
    // 0x822E8D68, 2 s, pending 0 0x822E8C80). Her decision (state 0) writes them (0x822E8DF8 / 0x822E8E60). Mode 1: 1 /
    // 2 pending 3 / 2 from 0; 3 her cast's sub 7 where she is (+0xF3B4 1, +0xF3E8 0, sub 7, state 3, anim 1 looped, as
    // sub 6's entry and end store; sub 6's 1.4 s hold on her sprite's +0x4C is skipped)
    {"majo", 0x822E7EB0, 3,
     {{.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(0),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 3)}}, .frames = 600},
      {.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 2, .busy = B(2), .idle = B(0),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 2)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(0),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .anim = {1, -1}, .loop = {1, 0},
       .w = {{W32(0xF3B4, 1), W32(0xF3E8, 0), W32(0xF3AC, 7), W32(0xF3A4, 3)}}}},
     {{0x822E7EC4, 0x396BF3F8u}, {0x822E7ED4, 0x894B0000u}, {0x822E7EE0, 0x9BCB0000u}, {0x822E7F00, 0x38800284u},
      {0x822E7F0C, bl_word(0x822E7F0C, kFnAlloc)}, {0x822E7F24, 0x38A5F3F0u}, {0x822E7F2C, bl_word(0x822E7F2C, 0x825061F0)},
      {0x822E7F34, 0x396BF3F9u}, {0x822E7F38, 0x894B0000u}, {0x822E7F44, 0x9BCB0000u}, {0x822E7F90, 0x388001BCu},
      {0x822E7F98, bl_word(0x822E7F98, kFnAlloc)}, {0x822E7FC4, bl_word(0x822E7FC4, 0x82507830)},
      {0x822E7FF0, 0x616BF3A8u}, {0x822E7FF8, 0x2F0BFFFFu}, {0x822E8000, bl_word(0x822E8000, 0x822E8028)},
      {0x822E8044, 0x3B18F3A8u}, {0x822E8050, 0x3BBDF3ACu}, {0x822E8074, 0x2B0B0001u}, {0x822E807C, 0x419A04A4u},
      {0x822E8080, 0x2B0B0003u}, {0x822E8084, 0x4198046Cu}, {0x822E8088, 0x419A0498u}, {0x822E8870, 0x396BF3A4u},
      {0x822E8874, 0x92F80000u}, {0x822E887C, 0x914B0000u}, {0x822E8924, 0x3BDEF3A4u}, {0x822E8944, 0x2B0B0003u},
      {0x822E894C, 0x419A0024u}, {0x822E8968, bl_word(0x822E8968, 0x822E8C18)},
      {0x822E8978, bl_word(0x822E8978, 0x822E8E78)}, {0x822E8E98, 0x3BDEF3ACu}, {0x822E8EC0, 0x611CF3B4u},
      {0x822E8EF0, 0x2F0B0007u}, {0x822E8EF4, 0x419A008Cu}, {0x822E8EF8, 0x2F0B0008u}, {0x822E8F08, 0x896B0049u},
      {0x822E8F20, 0x2F0AFFFFu}, {0x822E8F2C, 0x914B0000u}, {0x822E8F68, 0x614AF3E8u}, {0x822E8F6C, 0x39000007u},
      {0x822E8F78, 0x7D3F512Eu}, {0x822E8F7C, 0x911E0000u}, {0x822E8FA4, 0x616BF3B4u},
      {0x822E8FAC, bl_word(0x822E8FAC, 0x823D4098)}, {0x822E8FB4, 0x2B0B0013u}, {0x822E8FC4, 0x616BF3F9u},
      {0x822E8FCC, 0x7F5F59AEu}, {0x822E90E0, 0x7F5FE12Eu}, {0x822E90FC, 0x38800001u},
      {0x822E9104, bl_word(0x822E9104, kFnSetAnim)}, {0x822E8C2C, 0x3B9CF3ACu}, {0x822E8C6C, 0x396BF3A8u},
      {0x822E8C80, 0x914B0000u}, {0x822E8D54, 0x616BF3F8u}, {0x822E8D68, 0x7F7F59AEu}, {0x822E8DF8, 0x39400002u},
      {0x822E8E60, 0x39400003u}, {0x822E8E6C, 0x914B0000u}}},
    // Aliorumnas: its think's float (state +0xF470 1) starts its attack (0x823341F4..0x82334290): state 2, sub +0xF494 0,
    // the part +0xF4BC (sub_82334698: a random one of +0xF4B6..+0xF4B8 still set). State 2 (its windup) passes to 4
    // with any part left (0x823336A0..0x823336E8), 4 sends +0xF4BC's part when its byte is set (0x82332B38..) and clears
    // it (0x82332F50..), back to 1 (0x823329E4 / 0x823331C4). State 3 (its cast, sub 0 0x82333508: faces, stops, anim 1
    // on its second sprite) ends in 1 (0x8233338C); its vt+108 sub_82331BE8 makes the cast's effect (+0xF4CC 1) and
    // clears +0xF4CC every frame of state 3 (0x8233220C). Mode 1: 1-3 send part 0-2 (its byte must be set: need), from 1;
    // 4 its cast, state 3 sub 0 from 1 (its windup can't reach the cast while a part is left). The host's own start also
    // sends network message 0xF (sub_82335718): not sent here
    {"maze", 0x82331BE8, 4,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF470, .atk_state = 2, .busy = B(2) | B(4), .idle = B(1),
       .need_off = 0xF4B6, .need_size = 1, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF494, 0), W32(0xF4BC, 0), W32(0xF470, 2)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF470, .atk_state = 2, .busy = B(2) | B(4), .idle = B(1),
       .need_off = 0xF4B7, .need_size = 1, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF494, 0), W32(0xF4BC, 1), W32(0xF470, 2)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF470, .atk_state = 2, .busy = B(2) | B(4), .idle = B(1),
       .need_off = 0xF4B8, .need_size = 1, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF494, 0), W32(0xF4BC, 2), W32(0xF470, 2)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF470, .atk_state = 3, .busy = B(3), .idle = B(1),
       .w = {{W32(0xF494, 0), W32(0xF470, 3)}}}},
     {{0x82332484, 0x3A800000u}, {0x82332548, 0x3A600001u}, {0x8233260C, 0x3EFF0001u}, {0x82332610, 0x3AF7F470u},
      {0x82332618, 0x2B0B0001u}, {0x82332620, 0x419A15F0u}, {0x82332624, 0x2B0B0003u}, {0x82332628, 0x41980FE0u},
      {0x8233262C, 0x419A0D28u}, {0x82332630, 0x2B0B0005u}, {0x82332634, 0x41980338u}, {0x823341F8, 0x39400002u},
      {0x823341FC, 0x616BF494u}, {0x82334200, 0x91570000u}, {0x82334208, 0x7E9F592Eu},
      {0x8233420C, bl_word(0x8233420C, 0x82334698)}, {0x82334218, 0x616BF4BCu}, {0x82334224, 0x7D5F592Eu},
      {0x82334270, 0x39400002u}, {0x82334274, 0x616BF494u}, {0x82334278, 0x91570000u}, {0x82334280, 0x7E9F592Eu},
      {0x8233428C, 0x616BF4BCu}, {0x82334290, 0x7C7F592Eu}, {0x8233360C, 0x3B9CF494u}, {0x823336A4, 0x616BF4B6u},
      {0x823336B8, 0x616BF4B7u}, {0x823336CC, 0x616BF4B8u}, {0x823336DC, 0x91570000u}, {0x823336E4, 0x39600004u},
      {0x823336E8, 0x91770000u}, {0x82332970, 0x3AB5F494u}, {0x82332B28, 0x616BF4BCu}, {0x82332F44, 0x614BF4BCu},
      {0x82332F64, 0x7E9F51AEu}, {0x82332F78, 0x7E9F51AEu}, {0x82332F8C, 0x7E9F59AEu}, {0x823329E4, 0x92770000u},
      {0x823331C4, 0x92770000u}, {0x82333358, 0x3B7BF494u}, {0x82333518, 0x7FBF5D2Eu},
      {0x823335D0, bl_word(0x823335D0, kFnFaceTo)}, {0x82333600, 0x927B0000u}, {0x823333F4, 0x929B0000u},
      {0x8233338C, 0x92770000u}, {0x82331C08, 0x616BF470u}, {0x82331C10, 0x2B0B0003u}, {0x82332098, 0x3BBDF4CCu},
      {0x8233220C, 0x935D0000u}}},
    // The Minotaur: its walk (state +0xF3A4 2) faces its target (0x823380A4) and on walk frames 5-20 with +0xF404 clear
    // picks one of five (0x82338140..0x82338364): state 3-7, +0xF404 1, its walk speed +0xF3F0 0.0, sub +0xF3E8 0, timer
    // +0xF3F4 0.0; each attack's sub 0 zeroes vx and plays its animation, each ends in 2 itself (0x82338898, 0x82339018,
    // vt+108 0x823373F4). vt+108 sub_82337340 fires state 5's shots on its request byte +0xF409 (0x1B4 bytes,
    // sub_824EE250, six) and runs state 6's object +0xF40C (subs 1-3). Mode 1: 1 its leap (3), 2 its thrust (4), 3 its
    // volley (5, on the ground as its pick), 4 its breath (6), from 2, turned to its target first (state 7, its short
    // melee, is left out)
    {"minoHD", 0x82337340, 4,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(2),
       .w = {{W8(0xF404, 1), W32(0xF3F0, 0), W32(0xF3E8, 0), W32(0xF3F4, 0), W32(0xF3A4, 3)}}, .face = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 4, .busy = B(4), .idle = B(2),
       .w = {{W8(0xF404, 1), W32(0xF3F0, 0), W32(0xF3E8, 0), W32(0xF3F4, 0), W32(0xF3A4, 4)}}, .face = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 5, .busy = B(5), .idle = B(2),
       .w = {{W8(0xF404, 1), W32(0xF3F0, 0), W32(0xF3E8, 0), W32(0xF3F4, 0), W32(0xF3A4, 5)}}, .ground = true,
       .face = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 6, .busy = B(6), .idle = B(2),
       .w = {{W8(0xF404, 1), W32(0xF3F0, 0), W32(0xF3E8, 0), W32(0xF3F4, 0), W32(0xF3A4, 6)}}, .face = true}},
     {{0x82337360, 0x3BDEF3A4u}, {0x82337370, 0x2B0B0005u}, {0x82337378, 0x2B0B0006u}, {0x82337384, 0x3B5AF3E8u},
      {0x823373E8, 0x39400002u}, {0x823373F4, 0x915E0000u}, {0x82337710, 0x394AF409u}, {0x82337714, 0x896A0000u},
      {0x8233772C, 0x9B8A0000u}, {0x82337774, 0x388001B4u}, {0x8233777C, bl_word(0x8233777C, kFnAlloc)},
      {0x823377F8, bl_word(0x823377F8, 0x824EE250)}, {0x82337B4C, 0x3A52F3A4u}, {0x82337B54, 0x2B0B000Au},
      {0x821DF1D4, 0x011C080Cu}, {0x821DF1D8, 0x110414F4u}, {0x821DF1DC, 0x165C1704u}, {0x82337CB4, 0x3B800000u},
      {0x82337E2C, 0xC399F568u}, {0x82337E88, 0x615BF3F0u}, {0x82338074, 0x7EFFDA14u}, {0x82338078, 0x613EF404u},
      {0x823380A4, bl_word(0x823380A4, kFnFaceTo)}, {0x823380C4, 0x7F1FF214u}, {0x82338150, 0x3AA00003u},
      {0x82338174, 0x3B400005u}, {0x823381D4, 0x39200004u}, {0x823381D8, 0x39000001u}, {0x823381DC, 0x91320000u},
      {0x823381E0, 0x99180000u}, {0x823381F4, bl_word(0x823381F4, 0x82240348)}, {0x8233824C, 0x93520000u},
      {0x8233829C, 0x39200006u}, {0x82338340, 0x92B20000u}, {0x82338344, 0x39200001u}, {0x82338348, 0x99380000u},
      {0x82338350, 0xD3970000u}, {0x82338358, 0x616BF3E8u}, {0x8233835C, 0x614AF3F4u}, {0x82338360, 0x7F9F592Eu},
      {0x82338364, 0x7F9F552Eu}, {0x82338394, 0x3AF7F3E8u}, {0x82338C8C, 0x3AF7F3E8u}, {0x8233907C, 0x3B7BF3E8u},
      {0x823391E4, 0x3BDEF3E8u}, {0x82338C50, 0xD03F0080u}, {0x82339034, 0xD03F0080u}, {0x823391A8, 0xD03F0080u},
      {0x82339254, 0xD03F0080u}, {0x823391B8, 0x38800008u}, {0x82339268, 0x38800004u}, {0x8233914C, 0x616BF409u},
      {0x82339150, 0x7F1F59AEu}, {0x82338898, 0x91320000u}, {0x82339018, 0x91720000u}}},
};
static const AttackClass* bcx_attack(int c) {
  for (auto& a : kAttack)
    if (!strcmp(a.name, kBaseClasses[c].name)) return &a;
  return nullptr;
}

// Beside its own AI: the states of each class's own AI that wait on its own animation or move on only at its cycle ends
// (hodai_exe.h OwnWait, ExeHost::own_anim_busy: the AI's `anim` / `attack N` are ignored there), per class, read in TU2's
// image (2026-11-15, round 55: every state handler of the classes with an `attack own` entry was scanned for its reads
// of the first sprite's +0x49 (first run not over), +0x4A (cycle not over), its frame (inner +0x14) and its keys
// (sub_823D4098), each read in its context: a read that only syncs a timer, a sound or a speed is no wait). Per class its
// state field's switch, each wait site and its sub-state field's compares; checked at the first stage, one word off
// turns the mask off for that class only (logged once: its `anim` plays everywhere, as before round 51). fu_sg, syoku
// and the imp read none of them in their own code (syoku's frame reads are vtable calls): no entry. The other classes
// (no `attack own`) are not read yet: no entry. enemyai.OWN_WAITS says the same (a test compares them)
using OW = hodexe::OwnWait;
struct OwnWaitClass { const char* name; OW w; TurnSite site[40]; };
static const OwnWaitClass kOwnWait[] = {
    // Skeleton: state 3 (its throw) ends at anim 1's first run (0x8236D6E4)
    {"ya_skl", {.state_off = 0xF3A4, .wait = B(3)},
     {{0x8236D2A8, 0x3AB5F3A4u}, {0x8236D45C, 0x2B0B0003u}, {0x8236D464, 0x419A0238u}, {0x8236D6E4, 0x89630049u},
      {0x8236D6E8, 0x280B0000u}}},
    // Axe Knight: state 3 (sub-state +0xF3D4): sub 1 waits on its throw's cycle end (0x822F3FDC), subs 2 / 3 on theirs
    // (0x822F3E7C), sub 5 (its lunge) on anim 4 (0x822F3DD8); state 4 (its charge) subs 1-3 (anim 8's three cycles
    // 0x822F46F4, the dash until anim 4 ends 0x822F46A4, anim 4 0x822F4518); cycle: state 2 (its approach) counts its
    // walk's cycle ends (+0xF41C, 0x822F3848..0x822F3894) and enters state 3 after 2-4 (0x822F3AA4)
    {"axe_am", {.state_off = 0xF3A4, .wait = B(3) | B(4), .cycle = B(2), .sub_off = 0xF3D4,
                .sub = {{3, B(1) | B(2) | B(3) | B(5)}, {4, B(1) | B(2) | B(3)}}},
     {{0x822F35B8, 0x3AB5F3A4u}, {0x822F35D4, 0x405A0074u}, {0x822F35D8, 0x405A024Cu}, {0x822F35DC, 0x405A06F8u},
      {0x822F35E0, 0x405A0E68u}, {0x822F3848, 0x896B004Au}, {0x822F384C, 0x280B0000u}, {0x822F3850, 0x40820048u},
      {0x822F3888, 0x396B0001u}, {0x822F3894, 0x7D7FE92Eu}, {0x822F3AA4, 0x39400003u}, {0x822F3AAC, 0x91550000u},
      {0x822F3CD8, 0x3B18F3D4u}, {0x822F3CE8, 0x419A01D4u}, {0x822F3CF0, 0x41980170u}, {0x822F3CF4, 0x419A016Cu},
      {0x822F3CF8, 0x2B0B0005u}, {0x822F3CFC, 0x41980114u}, {0x822F3D00, 0x409A110Cu}, {0x822F3DD8, 0x894A004Au},
      {0x822F3E7C, 0x894A004Au}, {0x822F3FDC, 0x8963004Au}, {0x822F3FE4, 0x40820E28u}, {0x822F444C, 0x3B9CF3D4u},
      {0x822F4454, 0x2B0B0001u}, {0x822F4458, 0x41980310u}, {0x822F445C, 0x419A0274u}, {0x822F4460, 0x2B0B0003u},
      {0x822F4464, 0x419800D8u}, {0x822F4468, 0x409A09A4u}, {0x822F4518, 0x894A004Au}, {0x822F46A4, 0x894A004Au},
      {0x822F46F4, 0x8963004Au}}},
    // Merman: state 2 on key 12 of anim 1 (0x822E11F4), state 4 on anim 2's first run (0x822E12AC)
    {"fm68", {.state_off = 0xF3A4, .wait = B(2) | B(4)},
     {{0x822E1140, 0x616BF3A4u}, {0x822E1158, 0x405A0030u}, {0x822E115C, 0x405A003Cu}, {0x822E1160, 0x405A00C4u},
      {0x822E1164, 0x405A012Cu}, {0x822E11F4, bl_word(0x822E11F4, 0x823D4098)}, {0x822E11FC, 0x2B0B000Cu},
      {0x822E12AC, 0x896B0049u}}},
    // Malachi (sub-state +0xF3AC in states 1 and 3): state 1 sub 3 (its landing, sub_822DD730) on its first run
    // (0x822DD81C); state 2 (its melee, sub_822DDCC8) on anim 0's first run (0x822DDD70); state 3 (sub_822DDDB0) subs
    // 4 / 7 on theirs (0x822DDF20, 0x822DDDF8); its subs 5 / 6 run on timers
    {"evil", {.state_off = 0xF3A4, .wait = B(1) | B(2) | B(3), .sub_off = 0xF3AC, .sub = {{1, B(3)}, {3, B(4) | B(7)}}},
     {{0x822DD1D8, 0x616BF3A4u}, {0x822DD1E8, 0x419A0044u}, {0x822DD1F0, 0x41980030u}, {0x822DD1F4, 0x419A001Cu},
      {0x822DD218, bl_word(0x822DD218, 0x822DDDB0)}, {0x822DD224, bl_word(0x822DD224, 0x822DDCC8)},
      {0x822DD234, bl_word(0x822DD234, 0x822DD730)}, {0x822DD7F4, 0x3B7BF3ACu}, {0x822DD7FC, 0x2B0B0001u},
      {0x822DD808, 0x2B0B0003u}, {0x822DD810, 0x409A01C8u}, {0x822DD81C, 0x896B0049u}, {0x822DDD70, 0x896B0049u},
      {0x822DDD78, 0x40820020u}, {0x822DDDC8, 0x3BBDF3ACu}, {0x822DDDD0, 0x2F0B0004u}, {0x822DDDE8, 0x2F0B0007u},
      {0x822DDDF8, 0x896B0049u}, {0x822DDF20, 0x894A0049u}}},
    // Nova Skeleton (its state field +0xF444): states 4-6 (its beam) on first runs (0x822EAFEC, 0x822EB388, 0x822EB3C4);
    // cycle: states 1-3 act only at a cycle's end (0x822EAA54, 0x822EABF0, 0x822EADC8; state 3 starts the beam there,
    // state 4 at 0x822EAED0)
    {"YA_SK7", {.state_off = 0xF444, .wait = B(4) | B(5) | B(6), .cycle = B(1) | B(2) | B(3)},
     {{0x822EA9E4, 0x3AD6F444u}, {0x822EA9E8, 0x81760000u}, {0x822EA9FC, 0x405A0050u}, {0x822EAA00, 0x405A01E8u},
      {0x822EAA04, 0x405A02F0u}, {0x822EAA08, 0x405A05DCu}, {0x822EAA0C, 0x405A0974u}, {0x822EAA10, 0x405A09ACu},
      {0x822EAA54, 0x896B004Au}, {0x822EABF0, 0x896B004Au}, {0x822EADC8, 0x896B004Au}, {0x822EAED0, 0x39200004u},
      {0x822EAFEC, 0x89630049u}, {0x822EB388, 0x89630049u}, {0x822EB3C4, 0x896B0049u}}},
    // Frozen Shade: state 2 (its turn) on anim 4's cycle end (0x82341794); state 4 (its dash, sub-state +0xF568) sub 1
    // on frame 187 of anim 1 (0x82341500: another animation freezes it there) and sub 4 on a cycle end (0x823414BC);
    // cycle: state 1 (its float) picks its attack at a cycle's end (0x82341E80, state 3 / 4 at 0x82341EEC..)
    {"oferia", {.state_off = 0xF3A4, .wait = B(2) | B(4), .cycle = B(1), .sub_off = 0xF568, .sub = {{4, B(1) | B(4)}}},
     {{0x82340FC0, 0x3AB5F3A4u}, {0x82340FD0, 0x419A08C4u}, {0x82340FD8, 0x41980798u}, {0x82340FE4, 0x419804B0u},
      {0x82341794, 0x8963004Au}, {0x82341E80, 0x896B004Au}, {0x82341EEC, 0x39400003u}, {0x82341498, 0x3BDEF568u},
      {0x823414A8, 0x419A004Cu}, {0x823414AC, 0x2B0B0004u}, {0x823414BC, 0x8963004Au}, {0x82341500, 0x816B0014u},
      {0x82341504, 0x2F0B00BBu}}},
    // Harpy: cycle: state 2 picks its attack at a cycle's end (0x822D4C40, state 3 / 4 / 5 at 0x822D4D48)
    {"harpy", {.state_off = 0xF3A4, .cycle = B(2)},
     {{0x822D35BC, 0x3A73F3A4u}, {0x822D35D0, 0x2B0B0003u}, {0x822D35D4, 0x419810F4u}, {0x822D4C40, 0x896B004Au},
      {0x822D4C48, 0x408208F4u}, {0x822D4D48, 0x91730000u}}},
    // Amalaric Sniper (its jump table: 0x822EE298 + the halfwords at 0x821DF470; sub-state +0xF7E4 in states 8 and 9):
    // state 8 sub 0 on anim 2's cycle end (0x822F0644); state 9 sub 2 on anim 5's (its vt+108, 0x822EDE90); cycle:
    // states 3, 4, 5 (its aim) and 7 move on only at cycle ends (0x822EEC64, 0x822EF48C, 0x822EF730 / 0x822EF9BC,
    // 0x822F007C)
    {"amala", {.state_off = 0xF3A4, .wait = B(8) | B(9), .cycle = B(3) | B(4) | B(5) | B(7), .sub_off = 0xF7E4,
               .sub = {{8, B(0)}, {9, B(2)}}},
     {{0x822EE260, 0x3A94F3A4u}, {0x822EE268, 0x2B0B000Cu}, {0x822EE278, 0x398CF470u}, {0x822EE284, 0x398CE298u},
      {0x821DF470, 0x000000BCu}, {0x821DF474, 0x012C06B4u}, {0x821DF478, 0x0AB01284u}, {0x821DF47C, 0x18B81CB8u},
      {0x821DF480, 0x22A023F8u}, {0x822EEC64, 0x8963004Au}, {0x822EF48C, 0x896B004Au}, {0x822EF730, 0x896B004Au},
      {0x822EF9BC, 0x896B004Au}, {0x822F007C, 0x8963004Au}, {0x822F053C, 0x3BBDF7E4u}, {0x822F0544, 0x2B0B0001u},
      {0x822F0644, 0x8963004Au}, {0x822ED5F0, 0x2B0B0008u}, {0x822ED5FC, 0x2B0B0009u}, {0x822ED608, 0x3AD6F7E4u},
      {0x822ED618, 0x2F0B0002u}, {0x822ED61C, 0x419A03B8u}, {0x822EDE90, 0x8963004Au}}},
    // Moldy Corpse: state 2 (rising) on cycle ends in each sub-state (0x8232EF38..0x8232F07C), state 5 (its turn) on one
    // (0x8232F590), state 6 (sub-state +0xF4D8) sub 1 on frame 10 of anim 7 (0x8232F678: frozen there by another) and
    // sub 3 on its cycle end (0x8232F618); cycle: state 3 moves on at a cycle's end (0x8232F154)
    {"matan0", {.state_off = 0xF3A4, .wait = B(2) | B(5) | B(6), .cycle = B(3), .sub_off = 0xF4D8,
                .sub = {{6, B(1) | B(3)}}},
     {{0x8232EDF0, 0x3AF7F3A4u}, {0x8232EE44, 0x405A00C0u}, {0x8232EE48, 0x405A02C0u}, {0x8232EE50, 0x405A0694u},
      {0x8232EE54, 0x405A0798u}, {0x8232EF38, 0x8963004Au}, {0x8232EF8C, 0x8963004Au}, {0x8232EFC8, 0x894A004Au},
      {0x8232F07C, 0x8963004Au}, {0x8232F154, 0x896B004Au}, {0x8232F590, 0x896B004Au}, {0x8232F5F0, 0x3BDEF4D8u},
      {0x8232F604, 0x2B0B0003u}, {0x8232F618, 0x896B004Au}, {0x8232F678, 0x816B0014u}, {0x8232F67C, 0x2F0B000Au}}},
    // Lerajie (sub-state +0xF3AC in states 3 / 5): sub 2 waits for its release animation's first run (0x822E4790)
    {"snip0", {.state_off = 0xF3A4, .wait = B(3) | B(5), .sub_off = 0xF3AC, .sub = {{3, B(2)}, {5, B(2)}}},
     {{0x822E3FDC, 0x616BF3A4u}, {0x822E3FEC, 0x2B0B0003u}, {0x822E3FF4, 0x419A0058u}, {0x822E4000, 0x419A004Cu},
      {0x822E4054, bl_word(0x822E4054, 0x822E46D0)}, {0x822E46E4, 0x3BBDF3ACu}, {0x822E46EC, 0x2B0B0001u},
      {0x822E46F8, 0x2B0B0003u}, {0x822E46FC, 0x4198008Cu}, {0x822E4790, 0x896B0049u}}},
    // Yorick: states 3 (its kick) and 4 (its attack) wait for animation 1's cycle end (0x8235740C, 0x823570C0)
    {"succ", {.state_off = 0xF3A4, .wait = B(3) | B(4)},
     {{0x82356BE8, 0x3B39F3A4u}, {0x82356C04, 0x2B0B0003u}, {0x82356C0C, 0x419A0688u}, {0x82356C10, 0x2B0B0005u},
      {0x82356C14, 0x4198048Cu}, {0x8235740C, 0x896B004Au}, {0x823570C0, 0x896B004Au}}},
    // White Dragon (sub-state +0xF3A8 in state 4): its swing's sub 2 counts 3 first runs (0x8236A45C)
    {"wdrag", {.state_off = 0xF3A4, .wait = B(4), .sub_off = 0xF3A8, .sub = {{4, B(2)}}},
     {{0x82368B7C, 0x3BBDF3A4u}, {0x82368B9C, 0x2B0B0005u}, {0x82368BA0, 0x41980010u},
      {0x82368BCC, bl_word(0x82368BCC, 0x82369D90)}, {0x8236A024, 0x3B18F3A8u}, {0x8236A038, 0x2B0B0003u},
      {0x8236A03C, 0x41980418u}, {0x8236A45C, 0x896B0049u}}},
    // Disc Armor (sub-state +0xF3AC in state 3): sub 0 waits on key 0x15 of anim 2 (0x822DB7C4: another animation
    // freezes it), sub 2 on anim 3's first run (0x822DB5A4)
    {"disk00", {.state_off = 0xF3A4, .wait = B(3), .sub_off = 0xF3AC, .sub = {{3, B(0) | B(2)}}},
     {{0x822DAE78, 0x616BF3A4u}, {0x822DAE88, 0x2B0B0003u}, {0x822DAE90, 0x419A001Cu},
      {0x822DAEB0, bl_word(0x822DAEB0, 0x822DB568)}, {0x822DB580, 0x3BBDF3ACu}, {0x822DB588, 0x2B0B0001u},
      {0x822DB58C, 0x41980214u}, {0x822DB594, 0x2B0B0003u}, {0x822DB7C4, bl_word(0x822DB7C4, 0x823D4098)},
      {0x822DB7CC, 0x2B0B0015u}, {0x822DB5A4, 0x896B0049u}}},
    // Cave Troll (step +0xF3C8): its turn (4) waits for first-list anim 2's first run (0x822FE9CC); step 1 of the leap
    // (5) and the flail (7) for anim 5's and anim 3's (0x822FF03C, 0x822FF6F8)
    {"cyupa", {.state_off = 0xF3A4, .wait = B(4) | B(5) | B(7), .sub_off = 0xF3C8, .sub = {{5, B(1)}, {7, B(1)}}},
     {{0x822FE1F8, 0x3AF7F3A4u}, {0x822FE1FC, 0x6176F3C8u}, {0x822FE204, 0x2B0B000Au}, {0x822FE214, 0x398CF038u},
      {0x822FE21C, 0x3D808230u}, {0x822FE220, 0x398CE234u}, {0x821DF040, 0x07740A58u}, {0x821DF044, 0x11801360u},
      {0x822FE9B0, 0x2B0B0001u}, {0x822FE9CC, 0x896B0049u}, {0x822FEC94, 0x2B0B0001u}, {0x822FEC9C, 0x419A0384u},
      {0x822FF03C, 0x896B0049u}, {0x822FF59C, 0x2B0B0001u}, {0x822FF5A4, 0x419A0124u}, {0x822FF6F8, 0x896B0049u}}},
    // Glasya Labolas (step +0xF3D0): state 3 on anim 12's cycle end (0x82321368); states 4 / 5 count cycle ends
    // (0x82321858 / 0x82321CFC), wait for frame 10 (0x82321768 / 0x82321C88) and a cycle end (0x82321714 / 0x82321C3C);
    // state 6 steps 1-2 (0x82321EA0, 0x82321E64); cycle: state 1 decides at a cycle's end (0x82320F0C)
    {"grasha", {.state_off = 0xF3A4, .wait = B(3) | B(4) | B(5) | B(6), .cycle = B(1), .sub_off = 0xF3D0,
                .sub = {{6, B(1) | B(2)}}},
     {{0x82320DF8, 0x3A73F3A4u}, {0x821DF318, 0x0000002Cu}, {0x821DF31C, 0x061804F8u}, {0x821DF320, 0x06980B38u},
      {0x821DF324, 0x0FEC14B8u}, {0x82320F0C, 0x896B004Au}, {0x8232134C, 0x3BDEF3D0u}, {0x82321368, 0x896B004Au},
      {0x823214EC, 0x3B18F3D0u}, {0x82321714, 0x896B004Au}, {0x82321768, 0x816B0014u}, {0x8232176C, 0x2F0B000Au},
      {0x82321858, 0x896B004Au}, {0x8232198C, 0x3AD6F3D0u}, {0x82321C3C, 0x896B004Au}, {0x82321C88, 0x816B0014u},
      {0x82321C8C, 0x2F0B000Au}, {0x82321CFC, 0x894A004Au}, {0x82321E40, 0x3BBDF3D0u}, {0x82321E64, 0x8963004Au},
      {0x82321EA0, 0x896B004Au}}},
    // The Witch (sub-state +0xF3AC in states 1 / 3, sub_822E8E78): sub 2 on anim 2's first run (0x822E8FDC); state 3
    // sub 7 on picture 19 of her anim (0x822E8FAC..0x822E8FB4: frozen there by another), sub 8 on its first run
    // (0x822E8F08), sub 6 (the hold before it)
    {"majo", {.state_off = 0xF3A4, .wait = B(1) | B(3), .sub_off = 0xF3AC,
              .sub = {{1, B(2)}, {3, B(2) | B(6) | B(7) | B(8)}}},
     {{0x822E8924, 0x3BDEF3A4u}, {0x822E8938, 0x2B0B0001u}, {0x822E8940, 0x419A0030u}, {0x822E8944, 0x2B0B0003u},
      {0x822E894C, 0x419A0024u}, {0x822E8978, bl_word(0x822E8978, 0x822E8E78)}, {0x822E8E98, 0x3BDEF3ACu},
      {0x822E8EC8, 0x2F0B0002u}, {0x822E8ECC, 0x419A0108u}, {0x822E8EE8, 0x2F0B0006u}, {0x822E8EF0, 0x2F0B0007u},
      {0x822E8EF8, 0x2F0B0008u}, {0x822E8F08, 0x896B0049u}, {0x822E8FAC, bl_word(0x822E8FAC, 0x823D4098)},
      {0x822E8FB4, 0x2B0B0013u}, {0x822E8FDC, 0x894A0049u}}},
    // The Minotaur: states 3-7 (its attacks) on their animation's cycle ends and frames (0x8233884C, 0x823389B8, 0x82338A88;
    // 0x82338CCC, 0x82338FD4; 0x823390B0, 0x82339164; 0x8233921C; 0x823392B8); cycle: state 2 picks on frames 5-20 of
    // its walk (0x82338030) and clears its flag at the cycle end (0x8233807C)
    {"minoHD", {.state_off = 0xF3A4, .wait = B(3) | B(4) | B(5) | B(6) | B(7), .cycle = B(2)},
     {{0x82337B4C, 0x3A52F3A4u}, {0x82337B54, 0x2B0B000Au}, {0x821DF1D4, 0x011C080Cu}, {0x821DF1D8, 0x110414F4u},
      {0x821DF1DC, 0x165C1704u}, {0x82338030, 0x816B0014u}, {0x8233807C, 0x894A004Au}, {0x8233884C, 0x894A004Au},
      {0x823389B8, 0x8963004Au}, {0x82338A88, 0x816B0014u}, {0x82338CCC, 0xE96B0016u}, {0x82338FD4, 0x894A004Au},
      {0x823390B0, 0xE96B0016u}, {0x82339164, 0x894A004Au}, {0x8233921C, 0x814A0014u}, {0x823392B8, 0x814A0014u}}},
};
static const OwnWaitClass* bcx_own_wait(int c) {
  for (auto& w : kOwnWait)
    if (!strcmp(w.name, kBaseClasses[c].name)) return &w;
  return nullptr;
}

struct BcxCfg {
  uint32_t hash = 0;
  char name[17] = {};
  int cls = -1, mode = 0;
  bool sprites = false;
  float gravity = 1.0f;   // (its "gravity" line: the multiplier of the class's own gravity scale +232; 1 = none)
  char opd[24] = {};      // (its "opd" line: its folder's main sprite file under its own name; empty: p_<stem>.opd)
  int boss = -1;          // (its "poke <name> EC <00|01>" line: the boss byte written at our factory; -1: as its class)
  bool fall_done = false; // (its "poke <name> F3C1 01" line, Gergoth: his fall done from the start, no floor break)
  // (its "sound <name> <tag> <n>" line: its own sounds, bank VX_ENEMY_<tag> in its package, n cues; bcx_read_sound)
  char snd_tag[hodsnd::kTagMax + 1] = {};
  int snd_n = 0;
  char snd_path[128] = {};   // (this stage's bank path: "" not built yet)
  hodsnd::Bank snd_bank;
  std::unique_ptr<uint8_t[]> blob;
  std::unique_ptr<hodai::Program> prg;
};
struct BcxEnemy {
  uint32_t handle = 0, rec = 0;
  int cfg = -1;   // index into g_bcx.cfg; -1: no settings (the class's own, as data only)
  hodexe::Enemy ai;
  bool own_spr = false;   // its own sprites were made (bcx_own_sprite: obj+0x34 names its own .opd)
  // its own gravity (bcx_grav_*): the multiplier this think (0: none), the class's own +232 as its code last set it,
  // and the product last written (0: none)
  float g_mul = 0, g_own = 0, g_set = 0;
};
struct Bcx {
  bool thunks = false;          // the thunks were made at boot
  bool off = false;             // a check failed: clones stay data only this session
  bool tried = false;           // the copies were tried (first ready stage)
  uint32_t block = 0;           // the guest heap block of the copies
  uint32_t th_factory[kNumBase] = {}, th_think[kNumBase] = {}, th_vt8[kNumBase] = {};
  PPCFunc o_factory[kNumBase] = {}, o_think[kNumBase] = {}, o_vt8[kNumBase] = {};
  uint32_t copy[kNumBase] = {};   // guest address of class c's copied vtable (0: none)
  uint32_t copy_slots[kNumBase] = {};
  PPCFunc alloc = nullptr, str_make = nullptr, str_assign = nullptr, str_free = nullptr, spr_make = nullptr,
          vec_insert = nullptr, pkg_entry = nullptr, set_anim = nullptr, on_ground = nullptr,
          spr_load = nullptr;   // the sprite's load (vt+0x34 of kSpriteVtable = kFnSprLoad), resolved at the first stage
  PPCFunc online = nullptr;     // kFnNetOnline (hodexe::Services::online: the AI seeds' online test)
  PPCFunc wall_l = nullptr, wall_r = nullptr, floor_q = nullptr, shot_index = nullptr, shot_make = nullptr, cell = nullptr,
          floor_flag = nullptr;
  bool sprites_ok = false;      // the loader's strings, its call of the name and the sprite's load are as read
  bool axe_spr_ok = false;      // (bcx_axe_paths: the Axe Knight's thrown axe and its first update are as read)
  bool logged_axe[kNumBase] = {};
  bool probes_ok = false;       // the probe services call the queries the tools know (first stage)
  bool cells_ok = false;        // the cell type query and the wall loop's slope rules are the ones the tools know
  bool fall_ok = false;         // sub_823C2D80 takes the fall-through flag as sub_82243EA8 passes it (first stage)
  bool flip_ok = false;         // the sprite's flip store is the leaf the tools know (first stage)
  // turning with the game's own code (first stage, each fail closed): the flip read-back vt+0x74, the face helper,
  // each class's turn sites (kTurn), the two turn functions, the sprite place calls (place_ok), the axe knight's
  // preamble, the functions pros's turn calls (pros_ok) and the sprite's visibility store (show_ok)
  bool get_ok = false, face_ok = false, place_ok = false, axe_ok = false, frank_ok = false, dm_ok = false,
       pros_ok = false, show_ok = false;
  // format 2's services (first stage, each fail closed)
  PPCFunc sound = nullptr, spr_scale = nullptr, water = nullptr, sight = nullptr, fx_make = nullptr, fx_reg = nullptr,
          fx_pos = nullptr, fx_del = nullptr;
  PPCFunc snd_load = nullptr, snd_play = nullptr;   // (own sounds: sub_825912B8, sub_82239218, hodai_sound.h)
  bool snd_ok = false;
  bool voice_ok = false;   // (snd_ok and the sound table's address words: `voice "VX_NAME"`, Services::voice)
  bool sound_ok = false, scale_ok = false, water_ok = false, sight_ok = false, fx_ok = false, pic_ok = false,
       hard_ok = false;
  bool turn_ok[kNumBase] = {};
  PPCFunc own_fn[kNumBase] = {};    // (kOwnCheck: the class's own wall / ledge check when its words checked)
  uint8_t own_kind[kNumBase] = {};
  PPCFunc box_frame = nullptr, box_count = nullptr;   // (kOwnBox: the frame and its hitbox count, when checked)
  float air_g[kNumBase] = {};       // (kAirG: the gravity its think adds while airborne when its words checked; 0)
  float air_g2[kNumBase] = {};      // (kAirG add2: the gravity added again in one of its states; 0)
  float air_f[kNumBase] = {};       // (kAirG per_frame: px/s its think adds each airborne frame; 0)
  bool vy_keep_ok[kNumBase] = {};   // (kVyKeepHalfh: halfh's skid words checked)
  uint8_t start_wr[kNumBase] = {};  // (kStartWrite: its index + 1 when its words checked; 0 none or not checked yet)
  bool start_wr_logged[kNumBase] = {};
  bool start_tgt_logged[kNumBase] = {};   // (kStartWrite's `wait`: its first target logged)
  bool dm_sync_ok[kNumBase] = {};   // (kDmSync: its words and kDmShared checked, the latch and part step resolved)
  bool dm_sync_logged[kNumBase] = {};
  bool dm_look_ok = false;   // (kDmLook: the part's look reads as known)
  PPCFunc dm_latch = nullptr, dm_step = nullptr;   // (sub_82360348, sub_823CEEA0: ExeHost::dm_sync)
  bool wait_ok[kNumBase] = {};      // (kOwnWait: its wait mask's words checked)
  bool anim_keep = false;           // (SetAnimation's repeat rule as read: `anim` asks with force 0)
  bool air_tmr_ok[kNumBase] = {};   // (kAirTimer: its own timer turn in an air-noise state, when its words checked)
  bool atk_ok[kNumBase] = {};       // (kAttack: its `attack own` words checked, SetAnimation known: on for its clones)
  PPCFunc face_to = nullptr, spr_flip = nullptr, spr_pos = nullptr, spr_place = nullptr, frank_turn = nullptr,
          dm_turn = nullptr, handle_obj = nullptr, spr_off = nullptr, spr_show = nullptr;
  bool anim_ok = false, ground_ok = false;   // SetAnimation / the airborne query begin as the tools know (first stage)
  bool shots_ok = false;        // the DLC queue drain calls the shot functions the tools know (first stage)
  bool logged_shot[kNumBase] = {}, logged_noshot[kNumBase] = {}, logged_noroom[kNumBase] = {};
  std::vector<BcxCfg> cfg;
  uint64_t cfg_sig = 0;         // (the file as last read: re-parsed only when it changed)
  std::unordered_map<uint32_t, BcxEnemy> enemies;
  bool logged_factory[kNumBase] = {}, logged_think[kNumBase] = {}, logged_vt8[kNumBase] = {}, logged_draw[kNumBase] = {},
       logged_nograv[kNumBase] = {};
  // the "gravity scale" lines (bcx_grav_put): how many were written for the class (at most 3) and the class's own value
  // in the last one
  int logged_grav[kNumBase] = {};
  float logged_grav_own[kNumBase] = {};
  int says = 0;
};
static Bcx g_bcx;

static int bcx_class(const char* name) {
  for (int i = 0; i < kNumBase; i++)
    if (!strcmp(name, kBaseClasses[i].name)) return i;
  return -1;
}
static bool bcx_data_only(int c) {
  for (const char* n : kDataOnly)
    if (!strcmp(n, kBaseClasses[c].name)) return true;
  return false;
}
static bool bcx_sprite_class(int c) {
  for (const char* n : kNoSprites)
    if (!strcmp(n, kBaseClasses[c].name)) return false;
  return true;
}
static const ReplaceClass* bcx_replace(int c) {
  for (auto& r : kReplace)
    if (!strcmp(r.name, kBaseClasses[c].name)) return &r;
  return nullptr;
}
// what the engine knows of class c (hodai_exe.h ClassInfo): built once from kNoCollision, kNoStepCap, kTurn and
// kReplace
static const hodexe::ClassInfo& bcx_info(int c) {
  static const std::array<hodexe::ClassInfo, kNumBase> table = [] {
    std::array<hodexe::ClassInfo, kNumBase> t;
    for (int i = 0; i < kNumBase; i++) {
      for (const char* n : kNoCollision)
        if (!strcmp(n, kBaseClasses[i].name)) t[i].collides = false;
      for (const char* n : kNoStepCap)
        if (!strcmp(n, kBaseClasses[i].name)) t[i].step_cap = false;
      for (const char* n : kOwnTurn)
        if (!strcmp(n, kBaseClasses[i].name)) t[i].own_turns = t[i].collides;
      for (const char* n : kOwnWallOnly)
        if (!strcmp(n, kBaseClasses[i].name)) t[i].own_wall_only = true;
      for (const AirNoise& a : kAirNoise)
        if (!strcmp(a.name, kBaseClasses[i].name)) t[i].air_noise = a.states;
      if (const TurnClass* tc = bcx_turn(i)) {
        t[i].turn = tc->kind;
        t[i].pa = tc->pa;
        t[i].pb = tc->pb;
        t[i].extra = tc->extra;
        t[i].right = tc->right;
        for (int k = 0; k < CI::kSides; k++) t[i].side[k] = tc->side[k];
        if (const TurnMore* m = tc->more) {
          t[i].face_list = m->face_list;
          t[i].face_idx = m->face_idx;
          t[i].face_field = m->face_field;
          t[i].right_byte = m->right_byte;
          t[i].pol120 = m->pol120;
          t[i].no_helper = m->no_helper;
          t[i].no_turn = m->no_turn;
          t[i].state_off = m->state_off;
          t[i].busy_states = m->busy_states;
          t[i].pc_list = m->pc_list;
          t[i].pc = m->pc;
          t[i].pc_states = m->pc_states;
          t[i].walk_off = m->walk_off;
          t[i].walk_states = m->walk_states;
        }
        t[i].copy_b0 = (tc->flags & TF_COPY_B0) != 0;
        t[i].axe_sync = (tc->flags & TF_AXE) != 0;
        t[i].maze_sync = (tc->flags & TF_MAZE) != 0;
        t[i].dm_sync = (tc->flags & TF_DM) != 0;
      }
      if (const ReplaceClass* r = bcx_replace(i)) {
        t[i].flyer = r->flyer;
        t[i].show_at_start = r->show_at_start;
        for (const char* n : kHiddenStart)
          if (!strcmp(n, r->name)) t[i].hidden_start = r->show_at_start;
        memcpy(t[i].loop, r->loop, sizeof t[i].loop);
      }
      for (const BodyClass& b : kBody)
        if (!strcmp(b.name, kBaseClasses[i].name)) {
          t[i].body_a = b.body_a;
          t[i].body_b = b.body_b;
          t[i].anim_idx = b.anim_idx;
        }
    }
    return t;
  }();
  return table[c];
}

// A guest call from inside a guest function of ours (think, first update, factory, the stage enter): a frame of its
// own below the caller's r1 (nothing below r1 is in use at a function's entry), with 0x300 bytes of our data at
// sp+0x100..sp+0x400 that the callee never touches (it writes only below sp). Every register is put back afterwards
// except the cached FP control word (as guest_insert). False when the stack has no room (nothing ran).
constexpr uint32_t kFrame = 0x400, kFrameData = 0x100;
#ifdef HOD_FEATURE_HUB
// (hub builds: the frame's pages touched under SEH instead of a VirtualQuery, which costs about 250 us on the game's
// guest stack: the features call the game tens of times a frame; the guest stack is plain committed memory)
__declspec(noinline) static void bcx_touch(const volatile uint8_t* p) { (void)*p; }
static bool bcx_probe(uint8_t* base, uint32_t a, uint32_t n) {
  __try {
    for (uint32_t o = 0; o < n; o += 0x1000) bcx_touch(base + a + o);
    bcx_touch(base + a + n - 1);
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
  return true;
}
#endif
static bool bcx_frame(void* ctx, uint8_t* base, uint32_t* sp) {
  uint32_t sp0 = (uint32_t)reg(ctx, 1);
  *sp = (sp0 - kFrame) & ~15u;
#ifdef HOD_FEATURE_HUB
  return sp0 >= 0x3000 && sp0 <= 0xFFFF0000u && bcx_probe(base, *sp - 0x2000, 0x2000 + kFrame);
#else
  return sp0 >= 0x3000 && gok(base, *sp - 0x2000, 0x2000 + kFrame, 16);
#endif
}
static bool bcx_call(void* ctx, uint8_t* base, PPCFunc fn, const uint64_t* args, int n, const double* f1, uint64_t* r3,
                     const double* f2 = nullptr, double* f1_out = nullptr, const uint8_t (*frame)[2] = nullptr,
                     int nframe = 0) {
  uint32_t sp;
  if (!fn || n > 8 || !bcx_frame(ctx, base, &sp)) return false;
  uint8_t save[kCtxSaved];
  memcpy(save, ctx, kCtxSaved);
  st32(base, sp, (uint32_t)reg(ctx, 1));   // back chain
#ifdef HOD_FEATURE_HUB
  memset(base + sp + 4, 0, 0xFC);   // (the callee's stack arguments read as 0: 8244CA98 reads sp+0x5C..+0x6C)
#endif
  for (int i = 0; i < nframe; i++)   // (stack bytes the callee reads: hub::call_ex; 8244BF10's reaction byte at sp+87)
    if (frame[i][0] >= 4) base[sp + frame[i][0]] = frame[i][1];
  reg(ctx, 1) = sp;
  for (int i = 0; i < n; i++) reg(ctx, 3 + i) = args[i];
  if (f1) memcpy((uint8_t*)ctx + 0x158, f1, 8);
  if (f2) memcpy((uint8_t*)ctx + 0x160, f2, 8);   // (f2: f0-f31 at 0x150, 8 bytes each)
  fn(ctx, base);
  if (r3) *r3 = reg(ctx, 3);
  if (f1_out) memcpy(f1_out, (uint8_t*)ctx + 0x158, 8);   // (a float result: f1)
  uint8_t fpcache[4];
  memcpy(fpcache, (uint8_t*)ctx + 0x144, 4);
  memcpy(ctx, save, kCtxSaved);
  memcpy((uint8_t*)ctx + 0x144, fpcache, 4);
  return true;
}
// bcx_call with `len` bytes of data in our frame data (sp+0x100.., above the callee's r1: the callee writes there
// only through the address it is given): arguments equal to hodexe::kArgData become that address; the data is copied
// in before and back out after the call (hodexe::CallDataFn)
static bool bcx_call_data(void* ctx, uint8_t* base, PPCFunc fn, const uint64_t* args, int n, const double* f1,
                          uint8_t* data, uint32_t len, uint64_t* r3) {
  uint32_t sp;
  if (!fn || n > 8 || len > hodexe::kCallDataMax || !bcx_frame(ctx, base, &sp)) return false;
  uint32_t d = sp + kFrameData;   // (bcx_call makes its frame at the same sp: this lies above it)
  uint64_t a[8];
  for (int i = 0; i < n; i++) a[i] = args[i] == hodexe::kArgData ? d : args[i];
  memcpy(base + d, data, len);
  if (!bcx_call(ctx, base, fn, a, n, f1, r3)) return false;
  memcpy(data, base + d, len);
  return true;
}
// The engine's readability check (hodexe::Services::ok), called a few dozen times a think: during one think (bcx_think
// turns it on) the last region VirtualQuery found committed and readable is kept, and a range inside it needs no new
// query. Dropped after anything that runs game code that may free memory (the class's own think, a shot's
// constructor) and when the think ends; within a think the engine itself only reads and calls read-only queries
struct BcxOkCache { bool on = false; const uint8_t *lo = nullptr, *hi = nullptr; };
// (a plain static, never thread_local: static TLS makes Windows call DllMain for every new thread, and the game
// makes threads with small stacks; the thinks all run on the one game thread)
static BcxOkCache t_okc;
static void bcx_ok_drop() { t_okc.lo = t_okc.hi = nullptr; }
static bool bcx_ok(uint8_t* base, uint32_t a, uint32_t n, uint32_t align) {
  if (!a || (a & (align - 1)) || uint64_t(a) + n > 0x100000000ull) return false;
  const uint8_t* p = base + a;
  if (t_okc.on && t_okc.lo && p >= t_okc.lo && p + n <= t_okc.hi) return true;
  MEMORY_BASIC_INFORMATION mbi;
  if (!VirtualQuery(p, &mbi, sizeof mbi) || mbi.State != MEM_COMMIT || (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)))
    return false;
  const uint8_t* lo = (const uint8_t*)mbi.BaseAddress;
  const uint8_t* hi = lo + mbi.RegionSize;
  if (p + n > hi) return false;
  if (t_okc.on) { t_okc.lo = lo; t_okc.hi = hi; }
  return true;
}
static void bcx_say(uint32_t obj, const char* t) {
  if (g_bcx.says >= 200) return;   // (a "say" every frame must not fill the disk)
  if (++g_bcx.says == 200) logf("ai: more says are not logged");
  logf("ai %08X: %s", (unsigned)obj, t);
}
// The AI's "shoot": a full DLC shot made as a stand-in's queue drain sub_82252A68 makes one from a request
// (req+48 = 0): sub_82486AB0(type, id) (the registry index; -1: that DLC's shot DLL is not installed, nothing made),
// a 460-byte block of the game heap, sub_8248DB90(shot, owner handle, &request), which loads the shot DLL and
// preloads its own shots itself. The owner is the clone object (an exe enemy, as a stand-in is). The request sits in
// our frame data (the callee writes only below the frame); more stack is asked for than for the other calls (the
// constructor loads a module and calls into it). The VM's caps (hodai_vm.h: 3 a frame, 8 in 60 frames) apply before.
static bool bcx_shoot(void* ctx, uint8_t* base, uint32_t obj, const uint8_t* req) {
  if (!g_bcx.shots_ok || !g_bcx.shot_index || !g_bcx.shot_make || !g_bcx.alloc) return false;
  if (!gok(base, obj, hodexe::kObjRead)) return false;
  int c = -1;   // (its class, by its copied vtable: for the log only)
  uint32_t vt = ld32(base, obj);
  for (int i = 0; i < kNumBase && c < 0; i++)
    if (vt && vt == g_bcx.copy[i]) c = i;
  // no room on the guest stack (for the frame, or the shot's kShotRoom): nothing fired this time, the next shoot
  // tries again (logged once per class; never taken for a shot that is not installed)
  auto no_room = [&]() {
    if (c >= 0 && !g_bcx.logged_noroom[c]) {
      g_bcx.logged_noroom[c] = true;
      logf("bcx: a %s clone's shot found no room on the guest stack: nothing fired that time (not logged again for %s)",
           kBaseClasses[c].name, kBaseClasses[c].name);
    }
    return false;
  };
  uint32_t sp;
  if (!bcx_frame(ctx, base, &sp) || !gok(base, sp - kShotRoom, kShotRoom, 16)) return no_room();
  uint32_t rq = sp + kFrameData;
  memcpy(base + rq, req, 60);
  uint32_t type = ld32(base, rq + 16), id = ld32(base, rq + 20);
  uint64_t ai[2] = {type, id}, r = 0;
  if (!bcx_call(ctx, base, g_bcx.shot_index, ai, 2, nullptr, &r)) return no_room();
  if (int32_t(uint32_t(r)) < 0) {
    if (c >= 0 && !g_bcx.logged_noshot[c]) {
      g_bcx.logged_noshot[c] = true;
      logf("bcx: a %s clone's shot %u:%u is not installed (its DLC): nothing fired (not logged again for %s)",
           kBaseClasses[c].name, (unsigned)type, (unsigned)id, kBaseClasses[c].name);
    }
    return false;
  }
  uint32_t heap = gok(base, kHeapHolder, 0x30) ? ld32(base, kHeapHolder + 0x2C) : 0;
  uint64_t aa[3] = {heap, kShotSize, 0}, shot = 0;
  if (!heap || !bcx_call(ctx, base, g_bcx.alloc, aa, 3, nullptr, &shot) || !shot || !gok(base, (uint32_t)shot, kShotSize))
    return false;
  uint64_t am[3] = {shot, ld32(base, obj + hodexe::kHandle), rq};
  bcx_call(ctx, base, g_bcx.shot_make, am, 3, nullptr, &r);   // (the same frame as above: it has room)
  bcx_ok_drop();   // (the constructor loads a module and runs its code: the engine's region cache starts again)
  if (c >= 0 && !g_bcx.logged_shot[c]) {
    g_bcx.logged_shot[c] = true;
    logf("bcx: a %s clone fired shot %u:%u (%08X; further %s shots are not logged)", kBaseClasses[c].name,
         (unsigned)type, (unsigned)id, (unsigned)shot, kBaseClasses[c].name);
  }
  return true;
}

// class c's part of the turning services: its own turn code when its sites were checked, its turn function, the axe
// knight's sprite place calls (hodai_exe.h ExeHost::turn_to / axe_sync)
static void bcx_turn_services(hodexe::Services& s, int c) {
  const TurnClass* t = bcx_turn(c);
  s.turn_ok = t && g_bcx.turn_ok[c];
  if (s.turn_ok && t->fn == kFnFrankTurn && g_bcx.frank_ok) s.turn_fn = g_bcx.frank_turn;
  if (s.turn_ok && t->fn == kFnDmTurn && g_bcx.dm_ok) s.turn_fn = g_bcx.dm_turn;
  if (g_bcx.dm_sync_ok[c]) {   // (the demons' part: kDmSync checked; else nothing of dm_sync / dm_request)
    s.dm_ok = true;
    s.dm_look = g_bcx.dm_look_ok;
    s.dm_latch = g_bcx.dm_latch;
    s.dm_step = g_bcx.dm_step;
  }
  // (the axe knight's preamble: its words and the place calls; maze's: its words, in its kTurn sites, and the place
  // calls. Without them nothing of the preamble is done, its side factor included)
  if (s.turn_ok && (((t->flags & TF_AXE) && g_bcx.axe_ok) || ((t->flags & TF_MAZE) && g_bcx.place_ok))) {
    s.sync_ok = true;
    s.spr_pos = g_bcx.spr_pos;
    s.spr_place = g_bcx.spr_place;
  }
  if (s.turn_ok && (t->extra & CI::EXTRA_PROS)) {   // (its turn_ok includes pros_ok)
    s.handle_obj = g_bcx.handle_obj;
    s.spr_off = g_bcx.spr_off;
  }
  // (its own wall / ledge check, for ExeHost::note_own: only with its own turn code in use, as walk_side; the gravity
  // its think adds while airborne, for a jump beside its own AI)
  if (s.turn_ok && c >= 0 && c < kNumBase && g_bcx.own_fn[c]) {
    s.own_check = g_bcx.own_fn[c];
    s.own_kind = g_bcx.own_kind[c];
    s.box_frame = g_bcx.box_frame;   // (fm68's and evil's: a frame with no hitbox, no check)
    s.box_count = g_bcx.box_count;
  }
  if (c >= 0 && c < kNumBase) {
    s.air_g = g_bcx.air_g[c];
    s.air_f = g_bcx.air_f[c];
    s.air_g2 = g_bcx.air_g2[c];
    if (g_bcx.vy_keep_ok[c]) s.vy_keep_off = 0xF3A4, s.vy_keep_states = 1u << 2;   // (halfh only: its skid, state 2)
    for (const AirClass& ac : kAirG)
      if (ac.add2_off && !strcmp(ac.name, kBaseClasses[c].name)) { s.air_g2_off = ac.add2_off; s.air_g2_st = ac.add2_st; }
  }
  // (beside its own AI: its states that wait on its own animation, kOwnWait, when its words checked)
  if (c >= 0 && c < kNumBase && g_bcx.wait_ok[c])
    if (const OwnWaitClass* w = bcx_own_wait(c)) s.own_wait = &w->w;
  // (its own timer turns on airborne thinks of its air-noise states: kAirTimer, when its words checked)
  if (c >= 0 && c < kNumBase && g_bcx.air_tmr_ok[c])
    for (const AirTimerClass& at : kAirTimer)
      if (!strcmp(at.name, kBaseClasses[c].name) && s.air_tmr_n < hodexe::kAirTimers) s.air_tmr[s.air_tmr_n++] = at.t;
  // (`attack own`: its kAttack entry when its words checked at the first stage; else it does nothing on this class)
  if (c >= 0 && c < kNumBase && g_bcx.atk_ok[c])
    if (const AttackClass* ac = bcx_attack(c)) {
      s.own_atk = ac->atk;
      s.own_atk_n = ac->n;
    }
}
// `attack own` (kAttack), checked at the first stage, each class fail closed: its live vtable's slot +108 holds its
// vt+108, every site word is as read, and SetAnimation is the one the tools know when one of its attacks plays an
// animation (anim_ok, checked before). Any mismatch or unreadable word: off for that class only, logged once
template <typename CodeIs>
static void bcx_check_attacks(CodeIs code_is) {
  for (const AttackClass& ac : kAttack) {
    int c = bcx_class(ac.name);
    if (c < 0) continue;
    bool ok = ac.n >= 1 && ac.n <= hodexe::kMaxOwnAttacks && code_is(kBaseClasses[c].vtable + 108, ac.vt108);
    for (const TurnSite& st : ac.site)
      if (st.at) ok = ok && code_is(st.at, st.word);
    for (int k = 0; k < ac.n && k < hodexe::kMaxOwnAttacks; k++)
      if (ac.atk[k].anim[0] >= 0 || ac.atk[k].anim[1] >= 0) ok = ok && g_bcx.anim_ok;
    g_bcx.atk_ok[c] = ok;
    if (!ok) logf("bcx: %s's own attack is not as the tools know it (or its code can't be read): attack own does nothing on its clones", ac.name);
  }
}
// kOwnWait, checked at the first stage, each class fail closed: every site word as read; any mismatch or unreadable
// word: its mask off for that class only (its `anim` / `attack N` play in every state), logged once
template <typename CodeIs>
static void bcx_check_waits(CodeIs code_is) {
  for (const OwnWaitClass& ow : kOwnWait) {
    int c = bcx_class(ow.name);
    if (c < 0) continue;
    bool ok = ow.w.state_off != 0;
    for (const TurnSite& st : ow.site)
      if (st.at) ok = ok && code_is(st.at, st.word);
    g_bcx.wait_ok[c] = ok;
    if (!ok) logf("bcx: %s's own animation waits are not as the tools know them (or its code can't be read): beside its own AI its clones play anim / attack N in every state", ow.name);
  }
}
// format 2's `effect N`: the game's particle, as the Axe Knight's dust makes it (its vt+0xB0 sub_822F5180), with
// animation n of data/opd/common/p_com00.opd at (x, y): its params (+0 position, +8 0.5 (the dust's 0.2..0.8), +0xC
// 0.25 (0.1..0.4), +0x10 0.8 (0.6..1.0), +0x14 the colour (white), +0x18 0.0 (the dust's 16..24 rise), +0x1C n)
static bool bcx_effect(void* ctx, uint8_t* base, int anim, double x, double y) {
  if (!g_bcx.fx_ok || !g_bcx.alloc || !std::isfinite(x) || !std::isfinite(y)) return false;
  uint32_t sp;
  if (!bcx_frame(ctx, base, &sp)) return false;
  uint32_t d = sp + kFrameData;   // (params 0x20 bytes, the position at +0x20, the handle at +0x28)
  hodexe::stf(base, d, float(x));
  hodexe::stf(base, d + 4, float(y));
  hodexe::stf(base, d + 8, 0.5f);
  hodexe::stf(base, d + 0xC, 0.25f);
  hodexe::stf(base, d + 0x10, 0.8f);
  st32(base, d + 0x14, 0xFFFFFFFFu);
  hodexe::stf(base, d + 0x18, 0.0f);
  st32(base, d + 0x1C, uint32_t(anim));
  hodexe::stf(base, d + 0x20, float(x));
  hodexe::stf(base, d + 0x24, float(y));
  st32(base, d + 0x28, 0xFFFFFFFFu);
  uint32_t heap = gok(base, kHeapHolder, 0x34) ? ld32(base, kHeapHolder + 0x30) : 0;
  uint64_t aa[3] = {heap, kFxSize, 0}, o = 0, r = 0;
  if (!heap || !bcx_call(ctx, base, g_bcx.alloc, aa, 3, nullptr, &o) || !o || !gok(base, uint32_t(o), kFxSize)) return false;
  const double life = 65535.0;   // (the dust's f1, 0x821DF724)
  uint64_t am[2] = {o, d};
  bcx_call(ctx, base, g_bcx.fx_make, am, 2, &life, &r);
  bcx_ok_drop();
  uint64_t ap[2] = {o, d + 0x20};
  bcx_call(ctx, base, g_bcx.fx_pos, ap, 2, nullptr, &r);
  uint64_t ar[2] = {d + 0x28, o};
  bcx_call(ctx, base, g_bcx.fx_reg, ar, 2, nullptr, &r);
  if (ld32(base, d + 0x28) == 0xFFFFFFFFu) {   // (not registered: deleted, as the dust's code does)
    uint64_t ad[2] = {o, 1};
    bcx_call(ctx, base, g_bcx.fx_del, ad, 2, nullptr, &r);
  }
  bcx_ok_drop();
  return true;
}
// format 2's `sees_player`: the game's line test from a to b (sub_8224E890: f1 the distance to what it hit, 0.0 clear)
static bool bcx_sight(void* ctx, uint8_t* base, double ax, double ay, double bx, double by, bool* clear) {
  if (!g_bcx.sight_ok || !std::isfinite(ax) || !std::isfinite(ay) || !std::isfinite(bx) || !std::isfinite(by)) return false;
  uint32_t sp;
  if (!bcx_frame(ctx, base, &sp)) return false;
  uint32_t d = sp + kFrameData;
  hodexe::stf(base, d, float(ax));
  hodexe::stf(base, d + 4, float(ay));
  hodexe::stf(base, d + 8, float(bx));
  hodexe::stf(base, d + 0xC, float(by));
  uint64_t a[2] = {d, d + 8}, r = 0;
  double f = 1.0;
  if (!bcx_call(ctx, base, g_bcx.sight, a, 2, nullptr, &r, nullptr, &f)) return false;
  *clear = f == 0.0;
  return true;
}

static bool bcx_own_sound(void* ctx, uint8_t* base, uint32_t obj, int n, double x, double y);   // (below)
static hodexe::Services bcx_services() {
  hodexe::Services s;
  s.call = [](void* ctx, uint8_t* base, hodexe::GuestFn fn, const uint64_t* a, int n, const double* f1, uint64_t* r3) {
    return bcx_call(ctx, base, fn, a, n, f1, r3);
  };
  s.ok = bcx_ok;
  if (g_bcx.anim_ok) s.set_anim = g_bcx.set_anim;       // (else anim / attack play nothing)
  s.anim_keep = g_bcx.anim_ok && g_bcx.anim_keep;      // (else `anim` is forced, as before round 55)
  if (g_bcx.ground_ok) s.on_ground = g_bcx.on_ground;   // (else on_ground reads 0: no ledge, no jump)
  if (g_bcx.probes_ok) {   // (else wall_ahead / ledge_ahead read 0, +277 aside, and patrol does not turn, as before)
    s.wall_left = g_bcx.wall_l;
    s.wall_right = g_bcx.wall_r;
    s.floor_q = g_bcx.floor_q;
    if (g_bcx.cells_ok) {   // (else the probes use the fallback rules for slopes: hodai_exe.h)
      s.cell = g_bcx.cell;
      s.stage_var = kStageVar;
    }
    if (g_bcx.fall_ok) {   // (else a clone falling through platforms is probed as one that stands on them)
      s.floor_flag = g_bcx.floor_flag;
      s.stage_var = kStageVar;
    }
  }
  s.sprite_flip = g_bcx.flip_ok;   // (else turning leaves the drawn flip as the class set it)
  s.call_data = [](void* ctx, uint8_t* base, hodexe::GuestFn fn, const uint64_t* a, int n, const double* f1,
                   uint8_t* data, uint32_t len, uint64_t* r3) { return bcx_call_data(ctx, base, fn, a, n, f1, data, len, r3); };
  if (g_bcx.flip_ok) s.spr_flip = g_bcx.spr_flip;   // (turning: hodai_exe.h ExeHost::turn_to; the per-class part is
  s.spr_get = g_bcx.flip_ok && g_bcx.get_ok;        //  bcx_turn_services)
  if (g_bcx.face_ok && g_bcx.flip_ok) s.face_to = g_bcx.face_to;   // (it flips through vt+0x70 itself)
  if (g_bcx.shots_ok) s.shoot = bcx_shoot;
  s.say = bcx_say;
  s.path_step = g_ep_path_step;   // (enemy patrol paths: `move path`, null without a path file)
  s.path_has = g_ep_path_has;
  s.path_anim = g_ep_path_anim;
  s.online = g_bcx.online;   // (the AI seeds: null is taken as online, the shared seed)
  if (g_bcx.show_ok) s.spr_show = g_bcx.spr_show;   // (else the zombie's body is not shown at a mode-2 start)
  // format 2 (else each does nothing / answers 0)
  if (g_bcx.sound_ok) s.sound = g_bcx.sound;
  if (g_bcx.scale_ok) s.scale = g_bcx.spr_scale;
  if (g_bcx.water_ok) s.water = g_bcx.water;
  s.pic_ok = g_bcx.pic_ok;
  if (g_bcx.hard_ok) s.hard_var = kHardVar;
  if (g_bcx.fx_ok) s.effect = bcx_effect;
  if (g_bcx.sight_ok) s.sight = bcx_sight;
  if (g_bcx.snd_ok) s.own_sound = bcx_own_sound;
  if (g_bcx.voice_ok) s.voice = g_bcx.snd_play;   // (sub_82239218 with a sound-table entry: hodai_exe.h EXT 49)
  s.call2 = [](void* ctx, uint8_t* base, hodexe::GuestFn fn, const uint64_t* a, int n, double f1, double f2, uint64_t* r3) {
    return bcx_call(ctx, base, fn, a, n, &f1, r3, &f2);
  };
  return s;
}

// a C string of guest memory (at most n - 1 characters, all of them in `allowed`), or false
static bool bcx_cstr(uint8_t* base, uint32_t a, char* out, size_t n, const char* allowed_extra) {
  if (!gok(base, a, 1, 1)) return false;
  for (size_t i = 0; i < n; i++) {
    if (!gok(base, a + (uint32_t)i, 1, 1)) return false;
    char ch = (char)base[a + i];
    if (!ch) {
      out[i] = 0;
      return i > 0;
    }
    bool ok = (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') || (ch >= '0' && ch <= '9') || strchr(allowed_extra, ch);
    if (!ok || i == n - 1) return false;
    out[i] = ch;
  }
  return false;
}

// the clone settings of the record name `name` (index into g_bcx.cfg, or -1)
static int bcx_cfg_of(const char* name) {
  uint32_t h = fnv1(name);
  for (size_t i = 0; i < g_bcx.cfg.size(); i++)
    if (g_bcx.cfg[i].hash == h && !strcmp(g_bcx.cfg[i].name, name)) return (int)i;
  return -1;
}

// The AI state of clone objects, by object address. Whether a stage entry ends every enemy is not known (nothing read
// shows it either way; an owed game test: a second stage in one session), so a stage entry does not clear it all: an
// entry goes when a new object is made at its address (bcx_factory: every object that reaches our think was made
// there, so a new object never inherits an old state), and at a stage entry when its object no longer holds the
// handle and record it had (bcx_prune_enemies; bcx_enemy starts it again then too). New settings clear all
// (bcx_read_settings: the indices change), and so does a table past 4096 entries once its dead ones are gone
// (bcx_enemy); before either forgets a live clone, bcx_forget_enemies puts its own gravity back (bcx_grav_release).
//
// A clone's own gravity when its entry is forgotten (G1 review): the entry holds the class's own +232 (g_own) and the
// product written (g_set); a fresh entry takes whatever +232 holds as the class's own, so a live clone whose entry went
// while +232 held the product would multiply it again (k x k). So the class's own value goes back into the object
// first: only on a live clone (its object readable, still the handle and record of the entry) whose +232 still holds
// the product bit for bit (anything else was written by someone else, and is its own already). A dead entry is never
// written (its address may hold another object now).
static bool bcx_entry_live(uint8_t* base, uint32_t obj, const BcxEnemy& e) {
  return gok(base, obj, hodexe::kObjRead) && ld32(base, obj + hodexe::kHandle) == e.handle &&
         ld32(base, obj + hodexe::kRecord) == e.rec;
}
static void bcx_grav_release(uint8_t* base, uint32_t obj, const BcxEnemy& e) {
  if (e.g_set == 0 || !bcx_entry_live(base, obj, e) || !gok(base, obj + hodexe::kGravityK, 4)) return;
  float cur = hodexe::ldf(base, obj + hodexe::kGravityK);
  if (!memcmp(&cur, &e.g_set, 4)) hodexe::stf(base, obj + hodexe::kGravityK, e.g_own);
}
static void bcx_forget_enemies(uint8_t* base) {
  for (auto& kv : g_bcx.enemies) bcx_grav_release(base, kv.first, kv.second);
  g_bcx.enemies.clear();
}
static void bcx_prune_enemies(uint8_t* base) {
  for (auto it = g_bcx.enemies.begin(); it != g_bcx.enemies.end();) {
    it = bcx_entry_live(base, it->first, it->second) ? std::next(it) : g_bcx.enemies.erase(it);
  }
}

// the object's entry (its settings found once by its record's name, again when its handle or record changed)
static BcxEnemy* bcx_enemy(int c, uint32_t obj, uint8_t* base) {
  if (!gok(base, obj, hodexe::kObjRead)) return nullptr;
  uint32_t handle = ld32(base, obj + hodexe::kHandle), rec = ld32(base, obj + hodexe::kRecord);
  auto it = g_bcx.enemies.find(obj);
  if (it != g_bcx.enemies.end() && it->second.handle == handle && it->second.rec == rec) return &it->second;
  if (g_bcx.enemies.size() > 4096) {   // (never grows without end: the dead ones first, all only if that is not enough)
    bcx_prune_enemies(base);
    if (g_bcx.enemies.size() > 4096) bcx_forget_enemies(base);
  }
  BcxEnemy& e = g_bcx.enemies[obj];
  e = BcxEnemy();
  e.handle = handle;
  e.rec = rec;
  char name[17] = {};
  if (rec && gok(base, rec, 0x60)) {
    memcpy(name, base + rec + 0x50, 16);
    if (strnlen(name, 17) < 17) e.cfg = bcx_cfg_of(name);
  }
  if (e.cfg >= 0 && g_bcx.cfg[e.cfg].cls != c) e.cfg = -1;   // (another class's settings: never)
  return &e;
}

// A clone's own gravity (docs/research/ENEMY_AI.md 4.9): "gravity <name> <k>", after that clone's line, k written as
// the tools write it (hodlib/enemyproxy.base_clone_settings: "%.2f", customenemies.GRAVITY_MIN..GRAVITY_MAX): 1 digit,
// a point, 1 or 2 digits, 0.25 <= k <= 3. Refused (logged; the clone keeps the class's gravity): another shape or
// value, no clone line of that name before it, a second one, a class without collision of its own (the game's gravity
// never acts on it: kNoCollision). A proxy from before these lines refuses the line alone ("unknown"), not the clone.
static void bcx_read_gravity(const std::string& line, int lineno) {
  size_t a = 8, b = line.find(' ', a);
  if (b == std::string::npos || b == a || b - a > 16 || line.find(' ', b + 1) != std::string::npos) {
    logf("bcx: line %d refused: not 'gravity <name> <k>'", lineno);
    return;
  }
  char name[17] = {};
  memcpy(name, line.data() + a, b - a);
  const std::string k = line.substr(b + 1);
  bool shape = (k.size() == 3 || k.size() == 4) && k[0] >= '0' && k[0] <= '9' && k[1] == '.';
  for (size_t i = 2; shape && i < k.size(); i++) shape = k[i] >= '0' && k[i] <= '9';
  int hundredths = shape ? (k[0] - '0') * 100 + (k[2] - '0') * 10 + (k.size() == 4 ? k[3] - '0' : 0) : -1;
  int i = bcx_cfg_of(name);
  if (hundredths < 25 || hundredths > 300) {
    logf("bcx: line %d refused: %s: its gravity is not 0.25 to 3", lineno, name);
  } else if (i < 0) {
    logf("bcx: line %d refused: %s: no clone line before its gravity", lineno, name);
  } else if (g_bcx.cfg[i].gravity != 1.0f) {
    logf("bcx: line %d refused: %s: a second gravity", lineno, name);
  } else if (bcx_data_only(g_bcx.cfg[i].cls)) {
    logf("bcx: line %d refused: %s: a copy of %s is data only (no gravity of its own)", lineno, name,
         kBaseClasses[g_bcx.cfg[i].cls].name);
  } else if (!bcx_info(g_bcx.cfg[i].cls).collides) {
    logf("bcx: line %d refused: %s: %s has no collision of its own (the game's gravity never acts on it)", lineno, name,
         kBaseClasses[g_bcx.cfg[i].cls].name);
  } else {
    g_bcx.cfg[i].gravity = float(hundredths) / 100.0f;
    if (g_bcx.cfg[i].mode || g_bcx.cfg[i].sprites) logf("bcx: %s: gravity x%.2f", name, g_bcx.cfg[i].gravity);
  }
}

// A clone's own sprite file name (docs/research/ENEMY_DLLS.md "Per-copy sprite sets"): "opd <name> <file>", after that
// clone's line. The game keys every loaded file by its bare name (sub_825B5568 hashes only the text after the last
// '/'), so a copy whose folder kept the stock names would share the stock enemy's sprites, whichever loaded first; the
// tools (hodlib/customenemies.rename_copy_sprites) give the copy's files names of the same length that nothing else
// uses, and this line names its main .opd. Refused (logged; the clone asks for p_<stem>.opd, which a folder the
// tools renamed no longer has: game-tested 2026-11-16 with a proxy from before these lines, it draws with the stock
// set when a stock one of its class is in the stage, and is invisible when it is alone; the tools always put the
// current proxy in place, so only a hand-swapped dxgi.dll meets this):
// another shape
// (lower-case letters, digits and '_', one ".opd" at the end, 5 to 23 characters, never "_arc", which sub_823D2280
// treats apart), no clone line of that name before it, a clone without sprites, a second one. A proxy from before
// these lines refuses the line alone ("unknown"), not the clone.
// A clone's boss settings (hodlib/customenemies.BASE_GAME_BOSSES, enemyproxy.base_clone_settings): "poke <name> <hex
// offset> <hex byte>", after that clone's line; only these, each once (anything else is refused, logged):
//  * EC 00 on a base-game boss (fafni puppet last brau death): a mini-boss. The spawn 0x8224C478 makes the first enemy
//    whose +0xEC is set the stage's boss (manager +652, read at 0x8224C87C, after the factory returns; nothing in
//    between writes it): no intro, no stage clear, several per stage.
//  * EC 01 on any other class: the stage's boss when it is the first; on its death (+466) our think sets +467, which
//    the stage clear 0x825950B0 reads on the tracked boss (as the exe bosses' own defeat code does).
//  * F3C1 01 on fafni: "fall done" (his constructor 0x8228E608 stores 0): no stomp through his tower, no 50 % HP clamp.
static void bcx_read_poke(const std::string& line, int lineno) {
  char name[17] = {}, off[8] = {}, val[4] = {};
  size_t a = 5, b = line.find(' ', a), c2 = b == std::string::npos ? b : line.find(' ', b + 1);
  if (b == std::string::npos || c2 == std::string::npos || b == a || b - a > 16 || c2 - b - 1 == 0 || c2 - b - 1 > 6 ||
      line.size() - c2 - 1 != 2) {
    logf("bcx: line %d refused: not 'poke <name> <offset> <byte>'", lineno);
    return;
  }
  memcpy(name, line.data() + a, b - a);
  memcpy(off, line.data() + b + 1, c2 - b - 1);
  memcpy(val, line.data() + c2 + 1, 2);
  int i = bcx_cfg_of(name);
  if (i < 0) {
    logf("bcx: line %d refused: %s: no clone line before its poke", lineno, name);
    return;
  }
  BcxCfg& cf = g_bcx.cfg[i];
  const bool boss_class = bcx_data_only(cf.cls), fafni = !strcmp(kBaseClasses[cf.cls].name, "fafni");
  if (!strcmp(off, "EC") && ((!strcmp(val, "00") && boss_class) || (!strcmp(val, "01") && !boss_class))) {
    if (cf.boss >= 0) {
      logf("bcx: line %d refused: %s: a second boss poke", lineno, name);
      return;
    }
    cf.boss = val[1] - '0';
  } else if (!strcmp(off, "F3C1") && !strcmp(val, "01") && fafni) {
    if (cf.fall_done) {
      logf("bcx: line %d refused: %s: a second fall poke", lineno, name);
      return;
    }
    cf.fall_done = true;
  } else {
    logf("bcx: line %d refused: %s: poke %s %s is not allowed on %s", lineno, name, off, val, kBaseClasses[cf.cls].name);
  }
}

static void bcx_read_opd(const std::string& line, int lineno) {
  size_t a = 4, b = line.find(' ', a);
  if (b == std::string::npos || b == a || b - a > 16 || line.find(' ', b + 1) != std::string::npos) {
    logf("bcx: line %d refused: not 'opd <name> <file>'", lineno);
    return;
  }
  char name[17] = {};
  memcpy(name, line.data() + a, b - a);
  const std::string f = line.substr(b + 1);
  bool shape = f.size() >= 5 && f.size() < sizeof(BcxCfg::opd) && f.compare(f.size() - 4, 4, ".opd") == 0 &&
               f.find("_arc") == std::string::npos;
  for (size_t i = 0; shape && i + 4 < f.size(); i++)
    shape = (f[i] >= 'a' && f[i] <= 'z') || (f[i] >= '0' && f[i] <= '9') || f[i] == '_';
  int i = bcx_cfg_of(name);
  if (!shape) {
    logf("bcx: line %d refused: %s: not a sprite file name the tools write", lineno, name);
  } else if (i < 0) {
    logf("bcx: line %d refused: %s: no clone line before its opd", lineno, name);
  } else if (!g_bcx.cfg[i].sprites) {
    logf("bcx: line %d refused: %s: an opd without sprites of its own", lineno, name);
  } else if (g_bcx.cfg[i].opd[0]) {
    logf("bcx: line %d refused: %s: a second opd", lineno, name);
  } else {
    memcpy(g_bcx.cfg[i].opd, f.data(), f.size());
    g_bcx.cfg[i].opd[f.size()] = 0;
  }
}

// A copy's own sounds (hodlib/enemyproxy._sound_line): "sound <name> <tag> <n>", after its clone line, the tag as
// hodsnd::tag_ok (hodlib/enemysounds.copy_tag), n 1..16. Refused (logged; the copy plays no sounds of its own): another
// shape, no clone line of that name before it, a second one. A proxy from before it refuses the line alone.
static void bcx_read_sound(const std::string& line, int lineno) {
  size_t a = 6, b = line.find(' ', a), c2 = b == std::string::npos ? b : line.find(' ', b + 1);
  if (b == std::string::npos || c2 == std::string::npos || b == a || b - a > 16 || c2 - b - 1 == 0 ||
      c2 - b - 1 > hodsnd::kTagMax || line.size() - c2 - 1 == 0 || line.size() - c2 - 1 > 2 ||
      line.find(' ', c2 + 1) != std::string::npos) {
    logf("bcx: line %d refused: not 'sound <name> <tag> <n>'", lineno);
    return;
  }
  char name[17] = {}, tag[hodsnd::kTagMax + 1] = {};
  memcpy(name, line.data() + a, b - a);
  memcpy(tag, line.data() + b + 1, c2 - b - 1);
  const std::string ns = line.substr(c2 + 1);
  int n = 0;
  for (char ch : ns) n = ch >= '0' && ch <= '9' ? n * 10 + (ch - '0') : -100;
  int i = bcx_cfg_of(name);
  if (!hodsnd::tag_ok(tag) || n < 1 || n > hodsnd::kMaxSounds) {
    logf("bcx: line %d refused: %s: not a sound tag and count the tools write", lineno, name);
  } else if (i < 0) {
    logf("bcx: line %d refused: %s: no clone line before its sound line", lineno, name);
  } else if (g_bcx.cfg[i].snd_n) {
    logf("bcx: line %d refused: %s: a second sound line", lineno, name);
  } else {
    memcpy(g_bcx.cfg[i].snd_tag, tag, sizeof tag);
    g_bcx.cfg[i].snd_n = n;
  }
}

// The settings file, checked line by line. Returns false (and keeps nothing) when the file as a whole is unusable.
static void bcx_read_settings(uint8_t* base) {
  std::wstring path = std::wstring(g_dir) + L"hodmods\\baseclones.txt";
  FILE* f = _wfopen(path.c_str(), L"rb");
  std::string data;
  if (f) {
    static char buf[1 << 16];   // (static, not on the stack: only the stage enter on the game thread reads the file)
    size_t n;
    while ((n = fread(buf, 1, sizeof buf, f)) > 0 && data.size() < (8u << 20)) data.append(buf, n);
    fclose(f);
  }
  uint64_t sig = 1469598103934665603ull;
  for (unsigned char ch : data) sig = (sig ^ ch) * 1099511628211ull;
  sig ^= f ? 1 : 0;
  if (sig == g_bcx.cfg_sig) return;
  g_bcx.cfg_sig = sig;
  g_bcx.cfg.clear();
  bcx_forget_enemies(base);   // (the live clones' own gravity back first: a fresh entry takes +232 as the class's own)
  if (!f) {
    logf("bcx: no hodmods\\baseclones.txt (base clones are data only)");
    return;
  }
  if (data.size() >= (8u << 20)) {
    logf("bcx: hodmods\\baseclones.txt is too large: refused");
    return;
  }
  bool engine_ok = false;
  size_t pos = 0;
  int lineno = 0;
  while (pos < data.size()) {
    size_t e = data.find('\n', pos);
    if (e == std::string::npos) e = data.size();
    std::string line = data.substr(pos, e - pos);
    pos = e + 1;
    lineno++;
    while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
    if (line.empty() || line[0] == '#') continue;
    if (!line.compare(0, 7, "engine ")) {
      engine_ok = line == "engine " + std::to_string(hodexe::kEngine);
      if (!engine_ok) logf("bcx: the settings are for another AI engine (%s, this proxy: %d): refused (sync the tools)", line.c_str() + 7, hodexe::kEngine);
      continue;
    }
    if (!line.compare(0, 8, "gravity ")) {   // gravity <name> <k>: after its clone line (bcx_read_gravity)
      if (!engine_ok) logf("bcx: line %d refused: no matching engine line before it", lineno);
      else bcx_read_gravity(line, lineno);
      continue;
    }
    if (!line.compare(0, 4, "opd ")) {   // opd <name> <file>: after its clone line (bcx_read_opd)
      if (!engine_ok) logf("bcx: line %d refused: no matching engine line before it", lineno);
      else bcx_read_opd(line, lineno);
      continue;
    }
    if (!line.compare(0, 6, "sound ")) {   // sound <name> <tag> <n>: after its clone line (bcx_read_sound)
      if (!engine_ok) logf("bcx: line %d refused: no matching engine line before it", lineno);
      else bcx_read_sound(line, lineno);
      continue;
    }
    if (!line.compare(0, 5, "poke ")) {   // poke <name> <offset> <byte>: after its clone line (bcx_read_poke)
      if (!engine_ok) logf("bcx: line %d refused: no matching engine line before it", lineno);
      else bcx_read_poke(line, lineno);
      continue;
    }
    if (line.compare(0, 6, "clone ")) {
      logf("bcx: line %d refused: unknown", lineno);
      continue;
    }
    if (!engine_ok) {
      logf("bcx: line %d refused: no matching engine line before it", lineno);
      continue;
    }
    // clone <name> <mode> <sprites> <hex|->
    char name[32] = {}, mode[4] = {}, spr[4] = {};
    size_t a = 6, b = line.find(' ', a);
    auto field = [&](char* out, size_t cap) {
      if (b == std::string::npos || b - a == 0 || b - a >= cap) return false;
      memcpy(out, line.data() + a, b - a);
      a = b + 1;
      b = line.find(' ', a);
      return true;
    };
    if (!field(name, sizeof name) || !field(mode, sizeof mode) || !field(spr, sizeof spr) || b != std::string::npos) {
      logf("bcx: line %d refused: not 'clone <name> <mode> <sprites> <program>'", lineno);
      continue;
    }
    std::string hex = line.substr(a);
    // the name's shape (as base_clones_sync and hodlib/customenemies.basegame_name): <class>.<2 digits><digit>
    size_t nl = strlen(name);
    const char* dot = strrchr(name, '.');
    bool shape = nl <= 16 && dot && dot != name && dot - name <= 6 && nl - (dot - name) == 4;
    for (int i = 1; shape && i <= 3; i++) shape = dot[i] >= '0' && dot[i] <= '9';
    char cls[8] = {};
    if (shape) memcpy(cls, name, dot - name);
    int c = shape ? bcx_class(cls) : -1;
    if (c < 0) {
      logf("bcx: line %d refused: %.20s is not a base clone's name", lineno, name);
      continue;
    }
    BcxCfg cf;
    cf.hash = fnv1(name);
    memcpy(cf.name, name, nl);
    cf.cls = c;
    cf.mode = !strcmp(mode, "0") ? 0 : !strcmp(mode, "1") ? 1 : !strcmp(mode, "2") ? 2 : -1;
    cf.sprites = !strcmp(spr, "1");
    if (cf.mode < 0 || (!cf.sprites && strcmp(spr, "0"))) {
      logf("bcx: line %d refused: %s: bad mode or sprites flag", lineno, name);
      continue;
    }
    if (cf.mode == 2 && !bcx_replace(c)) {
      logf("bcx: line %d refused: %s: \"only my AI\" is not available for %s", lineno, name, cls);
      continue;
    }
    if (cf.sprites && !bcx_sprite_class(c)) {
      logf("bcx: line %d refused: %s: own sprites are not available for %s", lineno, name, cls);
      continue;
    }
    if (cf.mode && bcx_data_only(c)) {
      logf("bcx: line %d refused: %s: a copy of %s is data only (no AI of its own)", lineno, name, cls);
      continue;
    }
    if (cf.mode) {
      if (hex == "-" || hex.size() % 2 || hex.size() > 2 * 0xFFF4 || hex.size() < 24) {
        logf("bcx: line %d refused: %s: its program is missing or of a bad size", lineno, name);
        continue;
      }
      size_t len = hex.size() / 2;
      cf.blob.reset(new uint8_t[len]);
      bool hexok = true;
      for (size_t i = 0; i < len && hexok; i++) {
        int v = 0;
        for (int k = 0; k < 2; k++) {
          char ch = hex[2 * i + k];
          int d = ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : ch >= 'A' && ch <= 'F' ? ch - 'A' + 10 : -1;
          if (d < 0) hexok = false;
          v = v * 16 + d;
        }
        cf.blob[i] = (uint8_t)v;
      }
      cf.prg.reset(new hodai::Program());
      if (!hexok || !cf.prg->load(cf.blob.get(), (uint32_t)len)) {
        logf("bcx: line %d refused: %s: its program is damaged", lineno, name);
        continue;
      }
    } else if (hex != "-") {
      logf("bcx: line %d refused: %s: a program without a mode", lineno, name);
      continue;
    }
    // (nothing of its own: data only, unless a gravity line follows: kept until the end of the file, then dropped
    // without one)
    if (bcx_cfg_of(name) >= 0) {
      logf("bcx: line %d refused: %s twice", lineno, name);
      continue;
    }
    if (g_bcx.cfg.size() >= kMaxClones) {
      logf("bcx: line %d refused: more than %zu clones", lineno, kMaxClones);
      break;
    }
    if (cf.mode || cf.sprites)
      logf("bcx: %s: %s%s", name, cf.mode == 1 ? "AI beside its own" : cf.mode == 2 ? "only its AI" : "no AI",
           cf.sprites ? ", own sprites" : "");
    g_bcx.cfg.push_back(std::move(cf));
  }
  // the clones with nothing of their own (no AI, sprites, gravity, boss poke, sounds; bcxkeep.h): data only, as before
  // gravity lines existed
  for (size_t i = 0; i < g_bcx.cfg.size();) {
    const BcxCfg& cf = g_bcx.cfg[i];
    // (a Dracula copy is always kept: its net ids, bcx_factory)
    if (bcxkeep::kept(cf, !strcmp(kBaseClasses[cf.cls].name, "x1dr00"))) {
      if (!cf.mode && !cf.sprites && cf.gravity != 1.0f) logf("bcx: %s: no AI, gravity x%.2f", cf.name, cf.gravity);
      if (cf.snd_n) logf("bcx: %s: own sounds VX_ENEMY_%s (%d)%s", cf.name, cf.snd_tag, cf.snd_n,
                         cf.mode ? "" : " (no AI: its bank loads, nothing plays its cues)");
      if (cf.boss >= 0 || cf.fall_done)
        logf("bcx: %s:%s%s", cf.name, cf.boss == 0 ? " a mini-boss" : cf.boss == 1 ? " a boss" : "",
             cf.fall_done ? " (keeps the floor)" : "");
      if (cf.sprites) logf("bcx: %s: sprite file %s", cf.name, cf.opd[0] ? cf.opd : "p_<stem>.opd (shared with the stock enemy)");
      i++;
    } else {
      g_bcx.cfg.erase(g_bcx.cfg.begin() + (ptrdiff_t)i);
    }
  }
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

// A clone's own gravity (BcxCfg::gravity, its "gravity" line; ENEMY_AI.md 4.9), through the game's own gravity scale
// +232, which sub_82243EA8 (the collision, after the think) multiplies both gravity terms by: on the clone object only
// (our think runs only for objects made with the copied vtable), +232 = the class's own value x the user's.
// - bcx_grav_start, at the start of each think: the class's own value is what +232 holds when it is not the product
//   written last (the base constructor's 1.0, pros's first update x0.5 (vt+8, 0x82342F7C), ent's first update; before the first
//   write, whatever it holds); then the product.
// - bcx_grav_own / bcx_grav_after, around the class's own think (mode 0 and mode 1): its own value back before it runs,
//   so its code reads and writes its own (cyupa's first state sets 0.7, 0x822FE254); whatever it holds afterwards is
//   the class's own, and the product goes in again before the collision. So the AI's jump solver (hodai_exe.h
//   gravity_k reads +232) and the engine's walls-off gravity work with the scale the game applies.
// - the same around the class's first update (bcx_vt8) once a product was written (the game calls it before the first
//   think, so normally nothing to do there).
// - when the entry is forgotten (new settings, a full table: bcx_forget_enemies), the class's own value goes back into
//   the live clone first, so a fresh entry never takes the product as the class's own (bcx_grav_release).
// Fail closed: +232 unreadable, or a value or product not believable (hodgame::gravity_k's range: finite, 0 < k <=
// kGravityKMax), is left alone. Known limit: a class whose code outside its think and first update multiplies +232
// (none known) would multiply the product. (Not inlined: bcx_think's frame stays within the 4 KB the proxy's
// guest-thread functions keep to.)
static bool bcx_grav_ok(float k) { return std::isfinite(k) && k > 0 && k <= float(hodgame::kGravityKMax); }
// The log line says what applies: the class's own value is only known once its own code has had a say (its first think
// can set it: cyupa's 0.7), so the first write of a clone (from bcx_grav_start, before that think; settled = false) is
// not logged; the one after its own think is, or the next think's when its own think did not run. A class whose own value
// changes later gets a line again (up to 3 lines a class).
static __declspec(noinline) bool bcx_grav_put(int c, uint8_t* base, uint32_t obj, BcxEnemy& e, bool settled) {
  const float g = e.g_mul;
  settled = settled || e.g_set != 0;
  float want = e.g_own * g;
  if (!bcx_grav_ok(want)) {
    if (!g_bcx.logged_nograv[c]) {
      g_bcx.logged_nograv[c] = true;
      logf("bcx: %s's gravity scale %g x %.2f is out of range: left as its own", kBaseClasses[c].name, e.g_own, g);
    }
    e.g_set = 0;
    return false;
  }
  hodexe::stf(base, obj + hodexe::kGravityK, want);
  e.g_set = want;
  if (settled && g_bcx.logged_grav[c] < 3 &&
      (!g_bcx.logged_grav[c] || memcmp(&g_bcx.logged_grav_own[c], &e.g_own, 4))) {
    g_bcx.logged_grav[c]++;
    g_bcx.logged_grav_own[c] = e.g_own;
    logf("bcx: a %s clone's gravity scale: %g (x%.2f of its own %g; logged again only if its own value changes)",
         kBaseClasses[c].name, want, g, e.g_own);
  }
  return true;
}
static __declspec(noinline) void bcx_grav_start(int c, uint8_t* base, uint32_t obj, BcxEnemy& e) {
  if (!gok(base, obj + hodexe::kGravityK, 4)) return;
  float cur = hodexe::ldf(base, obj + hodexe::kGravityK);
  if (!bcx_grav_ok(cur)) {
    e.g_set = 0;
    return;
  }
  if (e.g_set == 0 || memcmp(&cur, &e.g_set, 4)) e.g_own = cur;   // (someone else wrote it: the class's own now)
  bcx_grav_put(c, base, obj, e, false);
}
static __declspec(noinline) void bcx_grav_own(uint8_t* base, uint32_t obj, BcxEnemy& e) {
  if (e.g_set != 0 && gok(base, obj + hodexe::kGravityK, 4)) hodexe::stf(base, obj + hodexe::kGravityK, e.g_own);
}
static __declspec(noinline) void bcx_grav_after(int c, uint8_t* base, uint32_t obj, BcxEnemy& e) {
  if (e.g_set == 0 || !gok(base, obj + hodexe::kGravityK, 4)) return;
  float cur = hodexe::ldf(base, obj + hodexe::kGravityK);
  if (!bcx_grav_ok(cur)) {
    e.g_set = 0;
    return;
  }
  e.g_own = cur;   // (its own value went in before its think: what it holds now is the class's)
  bcx_grav_put(c, base, obj, e, true);
}

// A copy's own sounds (its "sound" line; hodai_sound.h): its bank "<drive>:\\data\\sound\\VX_ENEMY_<tag>" asked for
// once a stage from its package's drive (as bcx_own_sprite finds it: its record name's package entry, else the package
// in its name), by the first of its copies to think with room for the call; own_sound N plays cue VX_<tag>_S<NN> at
// its position once both its banks are in the game's lists (sub_82239218, force 0). Fail closed throughout.
static auto bcx_snd_game(uint8_t* base) {
  auto ok = [base](uint32_t a, uint32_t n) { return gok(base, a, n, 1); };
  return hodsnd::Game<decltype(ok)>{base, ok};
}
static bool bcx_drive(void* ctx, uint8_t* base, const BcxCfg& cf, char* drive, size_t n) {
  uint32_t mgr = ld32(base, kMgrGlobal);
  if (!gok(base, kMgrGlobal, 4) || !gok(base, mgr, 0x80)) return false;
  int64_t node = tree_find(base, ld32(base, mgr + 0x60), cf.hash);
  const char* dot = strrchr(cf.name, '.');
  if (!dot || !dot[1] || !dot[2]) return false;
  uint32_t pkg = node > 0 ? ld32(base, (uint32_t)node + 0x10) : (uint32_t)((dot[1] - '0') * 10 + (dot[2] - '0'));
  uint32_t table = gok(base, kPkgTable, 4) ? ld32(base, kPkgTable) : 0;
  uint64_t r = 0, a2[2] = {table, pkg};
  return table && g_bcx.pkg_entry && bcx_call(ctx, base, g_bcx.pkg_entry, a2, 2, nullptr, &r) &&
         bcx_cstr(base, (uint32_t)r, drive, n, "");
}
static void bcx_snd_think(void* ctx, uint8_t* base, BcxCfg& cf) {
  auto g = bcx_snd_game(base);
  uint32_t m = 0;
  float el = 0;
  if (g.stage_running(&m, &el) && (m != cf.snd_bank.mgr || el < cf.snd_bank.elapsed)) cf.snd_path[0] = 0;
  if (!cf.snd_path[0]) {
    char drive[16];
    if (!bcx_drive(ctx, base, cf, drive, sizeof drive) ||
        !hodsnd::bank_path(cf.snd_path, sizeof cf.snd_path, drive, cf.snd_tag)) {
      cf.snd_path[0] = 0;
      return;
    }
  }
  bool was_ready = cf.snd_bank.ready;
  bool ask = hodsnd::want_load(cf.snd_bank, g, cf.snd_path);
  if (cf.snd_bank.ready && !was_ready) logf("bcx: %s: its own sounds' bank is ready", cf.name);
  if (!ask) return;
  uint32_t sp;
  if (!bcx_frame(ctx, base, &sp)) {
    cf.snd_bank.tried = false;   // (no room this think: the next one asks)
    return;
  }
  uint32_t d = sp + kFrameData;
  memcpy(base + d, cf.snd_path, strlen(cf.snd_path) + 1);
  uint64_t a[1] = {d}, r = 0;
  if (!bcx_call(ctx, base, g_bcx.snd_load, a, 1, nullptr, &r)) {
    cf.snd_bank.tried = false;
    return;
  }
  logf("bcx: %s: its own sounds' bank asked for (%s)", cf.name, cf.snd_path);
}
static bool bcx_own_sound(void* ctx, uint8_t* base, uint32_t obj, int n, double x, double y) {
  auto it = g_bcx.enemies.find(obj);
  if (!g_bcx.snd_ok || it == g_bcx.enemies.end() || it->second.cfg < 0 || it->second.cfg >= (int)g_bcx.cfg.size())
    return false;
  const BcxCfg& cf = g_bcx.cfg[it->second.cfg];
  char cue[48];
  if (!cf.snd_n || n < 0 || n >= cf.snd_n || !cf.snd_bank.ready || !std::isfinite(x) || !std::isfinite(y) ||
      std::fabs(x) > 1e6 || std::fabs(y) > 1e6 || !hodsnd::cue_name(cue, sizeof cue, cf.snd_tag, n))
    return false;
  uint32_t sp;
  if (!bcx_frame(ctx, base, &sp)) return false;
  uint32_t d = sp + kFrameData;
  memcpy(base + d, cue, strlen(cue) + 1);
  uint64_t a[4] = {d, uint64_t(int64_t(x)), uint64_t(int64_t(y)), 0}, r = 0;
  bool ok = bcx_call(ctx, base, g_bcx.snd_play, a, 4, nullptr, &r);
  static int logged = 0;   // (the first few plays, with the game's answer: a handle, or -1 refused / no free slot)
  if (logged < 8) {
    logged++;
    logf("bcx: %s: own sound %d (%s) played: %08X", cf.name, n, cue, ok ? (unsigned)r : 0xFFFFFFFFu);
  }
  return ok;
}

// An Axe Knight copy with its own sprites: the axes it throws draw from its own .opd too. The class's think makes
// each axe as its own object (sub_822F6DE0) whose shot base names +0x12C after the class's constant name (the stock
// folder) and whose first update loads +0x12C; so after each call of the class's own think, the axes this copy owns
// (the handle table 0x8291D9F0 +0xAC: vtable 0x821EA310, +0xA4 its handle, +0x192 set) whose first update has not run
// (+0x14 = 0, the object manager's test 0x825BF74C) and whose +0x12C still names the stock file get the copy's own
// path, obj+0x34 as bcx_own_sprite set it, with the exe's string assign. The cache key is the bare file name, so the
// knight and its axes share the copy's parsed .opd. Fail closed: any read that does not check leaves the axe stock.
static void bcx_axe_paths(void* ctx, uint8_t* base, int c, uint32_t obj, const BcxEnemy* e, const BcxCfg* cf) {
  if (!e || !e->own_spr || !cf || !g_bcx.axe_spr_ok || strcmp(kBaseClasses[c].name, "axe_am")) return;
  auto text = [&](uint32_t str, char* out, size_t n) {   // a std::string's text (0x1C bytes: +4 buf, +0x14 len, +0x18 cap)
    if (!bcx_ok(base, str, 0x1C, 4)) return false;
    uint32_t len = ld32(base, str + 0x14), p = ld32(base, str + 0x18) >= 0x10 ? ld32(base, str + 4) : str + 4;
    if (len >= n || !bcx_ok(base, p, len + 1, 1)) return false;
    memcpy(out, base + p, len);
    out[len] = 0;
    return strnlen(out, n) == len;
  };
  char own[160], cur[160];
  if (!text(obj + 0x34, own, sizeof own) || !strstr(own, ":data/opd/enemy/")) return;
  uint32_t mgr = ld32(base, 0x8291D9F0);
  if (!bcx_ok(base, mgr, 0xB4, 4)) return;
  uint32_t table = ld32(base, mgr + 0xAC), end = ld32(base, mgr + 0xB0), handle = ld32(base, obj + hodexe::kHandle);
  if (!table || !handle || end <= table || end - table > 65536u * 16 || (end - table) % 16 || !bcx_ok(base, table, end - table, 4))
    return;
  const bool was_on = t_okc.on;
  t_okc.on = true;   // (one region for the heap's objects: the scan's checks cost no query each)
  for (uint32_t at = table; at < end; at += 16) {
    uint32_t axe = ld32(base, at + 4);
    if (!axe || (axe & 3) || axe < 0x10000 || !bcx_ok(base, axe, 0x1B4, 4)) continue;
    if (ld32(base, axe) != 0x821EA310u || ld32(base, axe + 0xA4) != handle || base[axe + 0x14] || !base[axe + 0x192]) continue;
    if (ld32(base, at) != ld32(base, axe + hodexe::kHandle)) continue;   // (a live entry: the object's own handle)
    if (!text(axe + 0x12C, cur, sizeof cur) || !strcmp(cur, own)) continue;   // (already ours)
    if (strcmp(cur, "data/opd/enemy/axe_am/p_axe_am.opd")) {
      static volatile LONG odd;   // (its own axe, but not the path the tools know: left as it is; the game test reads this)
      if (InterlockedIncrement(&odd) <= 4) logf("bcx: an axe of %s names another path: left as it is", cf->name);
      continue;
    }
    uint64_t as[4] = {axe + 0x12C, obj + 0x34, 0, 0xFFFFFFFFull}, r = 0;
    bool done = bcx_call(ctx, base, g_bcx.str_assign, as, 4, nullptr, &r);
    bcx_ok_drop();   // (the assign may have freed the old buffer)
    if (done && !g_bcx.logged_axe[c]) {
      g_bcx.logged_axe[c] = true;
      logf("bcx: axe of %s draws from %s (further axes are not logged)", cf->name, own);
    }
  }
  t_okc.on = was_on;
  if (!was_on) bcx_ok_drop();
}

// (enemy patrol paths, hub builds: enemypaths.h sets it while it has recorded objects; an "extend" AI's first move
// hands its enemy back to that AI for good)
static void (*g_ep_ai_moved)(uint32_t obj) = nullptr;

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
static float bcx_ldf(uint8_t* base, uint32_t a) {
  uint32_t v = ld32(base, a);
  float f;
  memcpy(&f, &v, 4);
  return f;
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
// The AI view's record of a base clone the AI engine thought for (hodexe::Services::view, filled this think): what its
// senses read, as labelled shapes (src 1): "TARGET" (+96 / +100), the sight ray to it ("SIGHT" clear, "NO SIGHT"
// blocked) when the AI asked, each side's wall and ledge probe it asked ("WALL" / "NO WALL", "LEDGE" / "NO LEDGE" at
// the point asked) and patrol's side ("PATROL", a 24 px line). Nothing the AI did not ask this think
static void bcx_ai_view(uint8_t* base, uint32_t obj, int c, const hodexe::Senses& s) {
#ifdef HOD_FEATURE_BEHAVIOUR
  if (!s.filled) return;
  bhav::Rec v = {};
  v.obj = obj;
  v.src = 1;
  v.handle = gok(base, obj + hodexe::kHandle, 4) ? ld32(base, obj + hodexe::kHandle) : 0;
  strncpy(v.who, kBaseClasses[c].name, sizeof v.who - 1);
  v.x = (float)s.x, v.y = (float)s.y;
  if (s.target) {
    bhav::add(v, "TARGET", 2, (float)s.tx, (float)s.ty);
    if (s.sight >= 0) bhav::add(v, s.sight ? "SIGHT" : "NO SIGHT", 3, v.x, v.y, (float)s.tx, (float)s.ty);
  }
  for (int i = 0; i < 2; i++) {
    if (s.wall[i] >= 0) bhav::add(v, s.wall[i] ? "WALL" : "NO WALL", 2, (float)s.wp[i][0], (float)s.wp[i][1]);
    if (s.ledge[i] >= 0) bhav::add(v, s.ledge[i] ? "LEDGE" : "NO LEDGE", 2, (float)s.lp[i][0], (float)s.lp[i][1]);
  }
  if (s.pdir) bhav::add(v, "PATROL", 3, v.x, v.y, v.x + 24.0f * (s.pdir > 0 ? 1 : -1), v.y);
  bhav::record(bh::g_frame_no.load(std::memory_order_relaxed), v);
#else
  (void)base, (void)obj, (void)c, (void)s;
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

// "only my AI": kStartWrite's state for class c, written while the field still holds `from` (before each mode-2 think,
// so before the next vt+0x6C). False: c has a kStartWrite entry whose words are off or not checked (its mode-2 copy then
// runs its own AI); true otherwise (written, not needed, or the field not readable: nothing written)
static bool bcx_start_write(int c, uint8_t* base, uint32_t obj) {
  const uint8_t k = g_bcx.start_wr[c];
  if (!k) {
    for (const StartWrite& sw : kStartWrite)
      if (!strcmp(sw.name, kBaseClasses[c].name)) {
        if (!g_bcx.start_wr_logged[c]) {
          g_bcx.start_wr_logged[c] = true;
          logf("bcx: %s: \"only my AI\" refused (its start state's words were not checked as known): its own AI runs",
               kBaseClasses[c].name);
        }
        return false;
      }
    return true;
  }
  const StartWrite& sw = kStartWrite[k - 1];
  if (!gok(base, obj + sw.off, 4)) return true;
  const uint32_t s = ld32(base, obj + sw.off);
  if (sw.wait) {   // (`wait` until its target +96/+100 is filled: see kStartWrite)
    if (s != sw.from && s != sw.wait && s != sw.to) return true;
    const bool tgt = gok(base, obj + 96, 8) && (bcx_ldf(base, obj + 96) != 0 || bcx_ldf(base, obj + 100) != 0);
    const uint32_t want = tgt ? sw.to : sw.wait;
    if (s == want) return true;
    st32(base, obj + sw.off, want);
    if (want == sw.to && !g_bcx.start_tgt_logged[c]) {   // (its first target, once: the log below has its first write)
      g_bcx.start_tgt_logged[c] = true;
      logf("bcx: %s object %08X: only my AI: a target (%.0f, %.0f): its state +0x%X %u -> %u (kStartWrite)", sw.name,
           (unsigned)obj, bcx_ldf(base, obj + 96), bcx_ldf(base, obj + 100), (unsigned)sw.off, (unsigned)s,
           (unsigned)sw.to);
    }
  } else {
    if (s != sw.from) return true;
    st32(base, obj + sw.off, sw.to);
  }
  if (!g_bcx.start_wr_logged[c]) {
    g_bcx.start_wr_logged[c] = true;
    logf("bcx: %s object %08X: only my AI: its state +0x%X %u -> %u (kStartWrite)", sw.name, (unsigned)obj,
         (unsigned)sw.off, (unsigned)s, (unsigned)ld32(base, obj + sw.off));
  }
  return true;
}

// "only my AI" for a TF_DM class (the demons): false when its kDmSync words were off or not checked (its mode-2 copy
// then runs its own AI, logged once: without dm_sync its part would never be placed, stepped or posed)
static bool bcx_dm_ok(int c) {
  const TurnClass* t = bcx_turn(c);
  if (!t || !(t->flags & TF_DM) || g_bcx.dm_sync_ok[c]) return true;
  if (!g_bcx.dm_sync_logged[c]) {
    g_bcx.dm_sync_logged[c] = true;
    logf("bcx: %s: \"only my AI\" refused (its part's think words were not checked as known): its own AI runs",
         kBaseClasses[c].name);
  }
  return false;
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
static void bcx_think_in(int c, void* ctx, uint8_t* base, uint32_t obj) {
  // (a Dracula copy's later forms are adopted from its controller's update, dra_ctl_vt14: the controller never thinks.
  // The two hooks below never run for a Dracula copy either, and it needs neither: x1dr00 is data only, so its only boss
  // poke is EC 00 (a mini-boss, never +467; the stock update ends the stage on DRA3's death), and the tools give no boss
  // copy own sounds (customenemies.py: "not bosses"). B-proxy-dra-ctl-think-hooks, 2026-12-08)
  BcxEnemy* e = bcx_enemy(c, obj, base);
  const BcxCfg* cf = e && e->cfg >= 0 ? &g_bcx.cfg[e->cfg] : nullptr;
  if (cf && cf->snd_n && g_bcx.snd_ok) bcx_snd_think(ctx, base, g_bcx.cfg[e->cfg]);   // (its own sounds' bank)
  // made a boss (bcx_read_poke): its defeat, as the exe bosses' own code does: +467 once it is dying (+466)
  if (cf && cf->boss == 1 && gok(base, obj + 466, 2, 1) && base[obj + 466] && !base[obj + 467]) {
    base[obj + 467] = 1;
    logf("bcx: %s object %08X defeated (+467 set)", cf->name, (unsigned)obj);
  }
  // Gergoth that keeps the floor: "fall done" kept set (our factory sets it after his constructor 0x8228E608, its only
  // writer of 0; a second guard, should another path clear it)
  if (cf && cf->fall_done && gok(base, obj + 0xF3C1, 1, 1) && !base[obj + 0xF3C1]) base[obj + 0xF3C1] = 1;
  if (cf) e->g_mul = cf->gravity != 1.0f && bcx_info(c).collides ? cf->gravity : 0.0f;
  if (cf && e->g_mul != 0) bcx_grav_start(c, base, obj, *e);
  if (!cf || !cf->mode) {
    if (!cf || e->g_mul == 0) {
      g_bcx.o_think[c](ctx, base);
      return bcx_axe_paths(ctx, base, c, obj, e, cf);   // (no settings: e->own_spr is false, nothing done)
    }
    bcx_grav_own(base, obj, *e);
    g_bcx.o_think[c](ctx, base);
    bcx_ok_drop();   // (its own code may have freed memory: the check below reads again)
    bcx_grav_after(c, base, obj, *e);
    bcx_axe_paths(ctx, base, c, obj, e, cf);
    return;
  }
  if (cf->mode == 2 && (!bcx_dm_ok(c) || !bcx_start_write(c, base, obj))) {   // (its words not as known: its own AI)
    if (e->g_mul != 0) bcx_grav_own(base, obj, *e);
    g_bcx.o_think[c](ctx, base);
    bcx_ok_drop();
    if (e->g_mul != 0) bcx_grav_after(c, base, obj, *e);
    return bcx_axe_paths(ctx, base, c, obj, e, cf);
  }
  if (!g_bcx.logged_think[c]) {
    g_bcx.logged_think[c] = true;
    logf("bcx: %s's AI runs (%s, mode %d)", cf->name, kBaseClasses[c].name, cf->mode);
  }
  double dt;
  memcpy(&dt, (uint8_t*)ctx + 0x158, 8);
  uint8_t save[kCtxSaved];
  memcpy(save, ctx, kCtxSaved);
  auto own = [&]() {
    if (e->g_mul != 0) bcx_grav_own(base, obj, *e);
    g_bcx.o_think[c](ctx, base);
    bcx_ok_drop();   // (its own code may have freed memory)
    if (e->g_mul != 0) bcx_grav_after(c, base, obj, *e);
    uint8_t fpcache[4];
    memcpy(fpcache, (uint8_t*)ctx + 0x144, 4);
    memcpy(ctx, save, kCtxSaved);
    memcpy((uint8_t*)ctx + 0x144, fpcache, 4);
    bcx_axe_paths(ctx, base, c, obj, e, cf);   // (the axes this call threw: before their first update)
  };
  hodexe::Services sv = bcx_services();
  bcx_turn_services(sv, c);
  bcx_ok_drop();
  hodexe::Senses view;   // (the AI view: only while a script asks, bhav::armed)
#ifdef HOD_FEATURE_BEHAVIOUR
  if (bhav::armed(GetTickCount64())) sv.view = &view;
#endif
  t_okc.on = true;   // (the region cache for this think's checks)
  hodexe::think(ctx, base, obj, dt, cf->mode, *cf->prg, e->ai, sv, bcx_info(c), own);
  t_okc.on = false;
  if (sv.view) bcx_ai_view(base, obj, c, view);
  if (g_ep_ai_moved && e->ai.move >= 0) g_ep_ai_moved(obj);
  bcx_ok_drop();
  uint8_t fpcache[4];
  memcpy(fpcache, (uint8_t*)ctx + 0x144, 4);
  memcpy(ctx, save, kCtxSaved);
  memcpy((uint8_t*)ctx + 0x144, fpcache, 4);
}

// The clone's own main sprite, as sub_82242170 makes the class's (same exe functions, our path):
// "<drive>:data/opd/enemy/<name with _ for .>/p_<stem>.opd" (or that folder's file its "opd" line names: bcx_read_opd;
// the class's extra parts, sub_82242600 / sub_82242C88, load the same obj+0x34 path), the drive of the clone's package (its record name's +92
// entry, else the package in its name), the stem the class's constant name at obj+0x30 (the opd's own file names).
// All or nothing: when the sprite can't be made, loaded (no readable inner object at +4 afterwards) or listed,
// obj+0x34 gets its text from before back and nothing is listed, so the class draws its stock look, never half of
// our folder (its extra parts load from obj+0x34).
static bool bcx_own_sprite(void* ctx, uint8_t* base, uint32_t obj, const BcxCfg& cf) {
  uint32_t sp;
  if (!g_bcx.spr_load || !bcx_frame(ctx, base, &sp)) return false;
  char stem[16], drive[16];
  if (!bcx_cstr(base, ld32(base, obj + 0x30), stem, sizeof stem, "_")) return false;
  uint32_t mgr = ld32(base, kMgrGlobal);
  if (!gok(base, mgr, 0x80)) return false;
  int64_t node = tree_find(base, ld32(base, mgr + 0x60), cf.hash);
  const char* dot = strrchr(cf.name, '.');
  uint32_t pkg = node > 0 ? ld32(base, (uint32_t)node + 0x10) : (uint32_t)((dot[1] - '0') * 10 + (dot[2] - '0'));
  uint32_t table = ld32(base, kPkgTable);
  uint64_t r = 0;
  uint64_t a2[2] = {table, pkg};
  if (!table || !bcx_call(ctx, base, g_bcx.pkg_entry, a2, 2, nullptr, &r) || !bcx_cstr(base, (uint32_t)r, drive, sizeof drive, ""))
    return false;
  char folder[17] = {};
  memcpy(folder, cf.name, strlen(cf.name));
  folder[dot - cf.name] = '_';
  char path[160];
  // (its "opd" line: the file under the copy's own name, so the game's bare-name key is its own; else as before)
  int n = cf.opd[0] ? snprintf(path, sizeof path, "%s:data/opd/enemy/%s/%s", drive, folder, cf.opd)
                    : snprintf(path, sizeof path, "%s:data/opd/enemy/%s/p_%s.opd", drive, folder, stem);
  if (n <= 0 || n >= (int)sizeof path) return false;
  // obj+0x34 as it was (a std::string: its text, put back when this fails midway); not readable: no own sprite
  uint32_t s34 = obj + 0x34;
  if (!gok(base, s34, 0x1C)) return false;
  uint32_t old_len = ld32(base, s34 + 0x14), old_ptr = ld32(base, s34 + 0x18) >= 0x10 ? ld32(base, s34 + 4) : s34 + 4;
  if (old_len >= 0x100 || (old_len && !gok(base, old_ptr, old_len, 1))) return false;
  // our data in the frame: the temporary std::string at +0x100 (0x1C bytes), the sprite pointer at +0x120, the path at
  // +0x140 (up to 160 bytes), a second temporary std::string at +0x1E0, obj+0x34's old text at +0x200 (up to 0x100)
  uint32_t tmp = sp + kFrameData, slot = sp + kFrameData + 0x20, cpath = sp + kFrameData + 0x40,
           tmp2 = sp + kFrameData + 0xE0, cold = sp + kFrameData + 0x100;
  memcpy(base + cpath, path, n + 1);
  memmove(base + cold, base + old_ptr, old_len);
  base[cold + old_len] = 0;
  uint64_t a[4] = {tmp, cpath};
  if (!bcx_call(ctx, base, g_bcx.str_make, a, 2, nullptr, &r)) return false;
  uint64_t af[3] = {tmp, 1, 0};
  uint64_t as[4] = {s34, tmp, 0, 0xFFFFFFFFull};
  bcx_call(ctx, base, g_bcx.str_assign, as, 4, nullptr, &r);
  auto undo = [&]() {   // obj+0x34 back to its old text; the temporary freed
    uint64_t m2[2] = {tmp2, cold}, r2 = 0;
    if (bcx_call(ctx, base, g_bcx.str_make, m2, 2, nullptr, &r2)) {
      uint64_t as2[4] = {s34, tmp2, 0, 0xFFFFFFFFull}, af2[3] = {tmp2, 1, 0};
      bcx_call(ctx, base, g_bcx.str_assign, as2, 4, nullptr, &r2);
      bcx_call(ctx, base, g_bcx.str_free, af2, 3, nullptr, &r2);
    }
    bcx_call(ctx, base, g_bcx.str_free, af, 3, nullptr, &r);
    return false;
  };
  uint64_t aa[3] = {gok(base, kHeapHolder, 0x30) ? ld32(base, kHeapHolder + 0x2C) : 0, 0x54, 0};
  uint64_t spr = 0;
  bool made = aa[0] && bcx_call(ctx, base, g_bcx.alloc, aa, 3, nullptr, &spr) && spr && gok(base, (uint32_t)spr, 0x54);
  if (made) {
    uint64_t am[1] = {spr};
    made = bcx_call(ctx, base, g_bcx.spr_make, am, 1, nullptr, &spr) && spr && gok(base, (uint32_t)spr, 0x54) &&
           ld32(base, (uint32_t)spr) == kSpriteVtable;
  }
  if (!made) return undo();
  // its load (vt+0x34 = sub_8225BF80, resolved at the first stage) with the path as obj+0x34 holds it now
  uint32_t ptr = ld32(base, s34 + 0x18) >= 0x10 ? ld32(base, s34 + 4) : s34 + 4;
  uint64_t al[3] = {spr, ptr, 0};
  if (!bcx_call(ctx, base, g_bcx.spr_load, al, 3, nullptr, &r)) return undo();
  uint32_t inner = ld32(base, (uint32_t)spr + 4);   // (what a loaded sprite has: the opd's data)
  if (!inner || !gok(base, inner, hodexe::kInnerMin, 4)) return undo();
  // into the sprite list at +0x104 (push_back, or the exe's insert when full)
  uint32_t v = obj + 0x104, beg = ld32(base, v + 4), end = ld32(base, v + 8), cap = ld32(base, v + 0xC);
  if (beg && end >= beg && cap > end && gok(base, end, 4)) {
    st32(base, end, (uint32_t)spr);
    st32(base, v + 8, end + 4);
  } else {
    st32(base, slot, (uint32_t)spr);
    uint64_t ai[3] = {v, end, slot};
    if (!bcx_call(ctx, base, g_bcx.vec_insert, ai, 3, nullptr, &r)) return undo();
  }
  base[obj + 0x119] = 1;
  bcx_call(ctx, base, g_bcx.str_free, af, 3, nullptr, &r);
  if (!g_bcx.logged_draw[cf.cls]) {   // (once per class: every spawned clone would fill the log)
    g_bcx.logged_draw[cf.cls] = true;
    logf("bcx: %s draws from %s (further %s clones are not logged)", cf.name, path, kBaseClasses[cf.cls].name);
  }
  return true;
}

static void bcx_vt8_body(int c, void* ctx, uint8_t* base, uint32_t obj, BcxEnemy* e) {
  const BcxCfg* cf = e && e->cfg >= 0 ? &g_bcx.cfg[e->cfg] : nullptr;
  if (!cf || !cf->sprites || !g_bcx.sprites_ok || !bcx_sprite_class(c)) return g_bcx.o_vt8[c](ctx, base);
  uint8_t save[kCtxSaved];
  memcpy(save, ctx, kCtxSaved);
  uint32_t name = ld32(base, obj + 0x30);
  uint8_t b17 = base[obj + 0x17];
  if (e) e->own_spr = false;
  if (!bcx_own_sprite(ctx, base, obj, *cf)) {
    if (!g_bcx.logged_vt8[c]) {
      g_bcx.logged_vt8[c] = true;
      logf("bcx: %s: its own sprites could not be made: drawn as %s", cf->name, kBaseClasses[c].name);
    }
    return g_bcx.o_vt8[c](ctx, base);
  }
  if (e) e->own_spr = true;
  // the class's own first update with "no name": sub_82240B88 skips its main load (and marks +0x17, put back), the
  // extra parts load from obj+0x34, our path
  st32(base, obj + 0x30, 0);
  g_bcx.o_vt8[c](ctx, base);
  st32(base, obj + 0x30, name);
  base[obj + 0x17] = b17;
  uint8_t fpcache[4];
  memcpy(fpcache, (uint8_t*)ctx + 0x144, 4);
  memcpy(ctx, save, kCtxSaved);
  memcpy((uint8_t*)ctx + 0x144, fpcache, 4);
}
// The class's first update (vt+8; Persephone's multiplies +232 by 0.5, 0x82342F7C). The game calls it once, before the
// object's first think (G1 review, read in the binary: the object manager's step handler sub_825BF680 calls vt+8 on
// each object whose +0x14 is still 0 (0x825BF74C..0x825BF76C), on scheduler channel +0x20 (registered at
// 0x825BE184..0x825BE1A4); the think, vt+0x1C -> sub_822417E0 -> vt+0x70 at 0x82241978, runs from the object's handler
// sub_825BD7D0 on channel +0x24 (registered at 0x825BF308..0x825BF328); and the scheduler's setup sub_825C2280 orders
// channel +0x20 before +0x24, 0x825C2598..0x825C25B4). So our think finds her 0.5 already there. Should a first update
// ever run after a think wrote the product (g_set set), the class's own value goes back around it as around its think
// (bcx_grav_own / bcx_grav_after), so she still gets 0.5 x k, never 0.5 x k x k.
static void bcx_vt8(int c, void* ctx, uint8_t* base) {
  uint32_t obj = (uint32_t)reg(ctx, 3);
  BcxEnemy* e = bcx_enemy(c, obj, base);
  const bool grav = e && e->g_mul != 0 && e->g_set != 0;
  if (grav) bcx_grav_own(base, obj, *e);
  bcx_vt8_body(c, ctx, base, obj, e);
  if (grav) {
    bcx_ok_drop();   // (its own code may have freed memory: the check below reads again)
    bcx_grav_after(c, base, obj, *e);
  }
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
  g_bcx.alloc = g_get(g_disp, kFnAlloc);
  g_bcx.str_make = g_get(g_disp, kFnStrMake);
  g_bcx.str_assign = g_get(g_disp, kFnStrAssign);
  g_bcx.str_free = g_get(g_disp, kFnStrFree);
  g_bcx.spr_make = g_get(g_disp, kFnSprMake);
  g_bcx.vec_insert = g_get(g_disp, kFnVecInsert);
  g_bcx.pkg_entry = g_get(g_disp, kFnPkgEntry);
  g_bcx.set_anim = g_get(g_disp, kFnSetAnim);
  g_bcx.on_ground = g_get(g_disp, kFnOnGround);
  g_bcx.online = g_get(g_disp, kFnNetOnline);
  g_bcx.wall_l = g_get(g_disp, kFnWallL);
  g_bcx.wall_r = g_get(g_disp, kFnWallR);
  g_bcx.floor_q = g_get(g_disp, kFnFloor);
  g_bcx.cell = g_get(g_disp, kFnCell);
  g_bcx.floor_flag = g_get(g_disp, kFnFloorQ);
  g_bcx.face_to = g_get(g_disp, kFnFaceTo);
  g_bcx.spr_flip = g_get(g_disp, kFnSprFlip);
  g_bcx.spr_pos = g_get(g_disp, kFnSprPos);
  g_bcx.spr_place = g_get(g_disp, kFnSprPlace);
  g_bcx.frank_turn = g_get(g_disp, kFnFrankTurn);
  g_bcx.dm_turn = g_get(g_disp, kFnDmTurn);
  g_bcx.dm_latch = g_get(g_disp, kFnDmLatch);
  g_bcx.dm_step = g_get(g_disp, kFnDmStep);
  g_bcx.handle_obj = g_get(g_disp, kFnHandleObj);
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
  g_bcx.spr_off = g_get(g_disp, kFnSprOff);
  g_bcx.spr_show = g_get(g_disp, kFnSprShow);
  g_bcx.shot_index = g_get(g_disp, kFnShotIndex);
  g_bcx.shot_make = g_get(g_disp, kFnShotMake);
  g_bcx.sound = g_get(g_disp, kFnSound);
  g_bcx.snd_load = g_get(g_disp, hodsnd::kLoad);
  g_bcx.snd_play = g_get(g_disp, hodsnd::kPlay);
  g_bcx.spr_scale = g_get(g_disp, kFnSprScale);
  g_bcx.water = g_get(g_disp, kFnWater);
  g_bcx.sight = g_get(g_disp, kFnSight);
  g_bcx.fx_make = g_get(g_disp, kFnFxMake);
  g_bcx.fx_reg = g_get(g_disp, kFnFxReg);
  if (!g_bcx.alloc) {
    logf("bcx: the game's allocator is missing: base clones are data only");
    return;
  }
  g_bcx.thunks = true;
  logf("bcx: %d thunks made (%08X..%08X)", kNumBase * 3, (unsigned)g_bcx.th_factory[0], (unsigned)g_bcx.th_vt8[kNumBase - 1]);
}

// Turning with the game's own code (hodai_exe.h ExeHost::turn_to), checked at the first stage, each part fail closed:
// - the flip read-back: the sprite vtable's vt+0x74 holds sub_8223F9C8 (lwz r3,0x30(r3); blr)
// - the face helper sub_82242A88: lwz r11,0x10C(r3) / lwz r10,0x108(r3) (its +260 list), the vt+0x70 load
//   0x82242BBC and std r11,0x78(r31) 0x82242C70 (+120/+124), and the constants it compares with (+-1e-5); without it
//   every turn writes +120 alone (the last resort, nothing drawn differently)
// - each class's sites (kTurn); a class whose sites differ is turned with the face helper
// - frank's sub_82316D90 and the dm classes' sub_8234EEB8: their +260 / +244 loads, the field stores, the constants
//   (0.0 compared, 1.0 / -1.0 stored at 0x82102FDC / 0x821030C8); else their flips alone
// - the sprite place calls (place_ok): sub_822400E0's validity call (0x82240108), sub_82271ED0's call of
//   sub_82240070 (0x82271F8C) and the sprite vtable's vt+0x38 sub_8223F8C8 (its two stores); the axe knight's and
//   maze's preambles need them (else nothing of those preambles is done)
// - the axe knight's preamble (0x822F3324 vt+0x74, 0x822F333C its side +0xF3F0, 0x822F34A0 +0xF3E8, 0x822F34AC
//   +0xF3B8, 0x822F3580 bl sub_82271ED0, 0x822F35A8 vt+0x70; the constants 1.0 / -1.0 / 10.0 it reads)
// - pros's turn (pros_ok, part of its turn_ok; its own words are its kTurn sites): the angles 10.0 / -10.0 it reads
//   (lfs f31,0xA3C(r26) / lfs f31,0x123C(r7)) with li r28,0 / li r28,2, the vectors -1 / 1 / 0 (0x821F8A50 /
//   0x821F8AB0 / 0x821F8AD0) it builds +0x127E8 from; sub_82281500 (stfs f2 / f1 into its point, mr r5,r6, li r6,0,
//   bl sub_82240070) and sub_82240070's index check (bl sub_82240C18) and vt+0x38 call; sub_82232BA0's manager load
//   and result; the object its activation builds (bl sub_82250A78 0x823432E8, li r11,0x10 / stw r11,0x70(r30),
//   addi r10,r10,0x281C) and sub_82250A78's vtable stores (0x821E1A18 at +0, 0x821E1A54 at +0x3C)
// - the sprite's visibility store sub_8225BF70 (stb r4,0xC(r3); blr: show_ok)
// - a class whose turn writes a side field as +-1.0: the constants 1.0 / -1.0 / 0.0; maze: 3.0 (0x821BE748)
template <typename CodeIs>
static void bcx_check_turns(CodeIs code_is) {
  auto f32 = [&](uint32_t a, uint32_t bits) { return code_is(a, bits); };
  g_bcx.get_ok = code_is(kSpriteVtable + 0x74, kFnSprGetFlip) && code_is(kFnSprGetFlip, 0x80630030u) &&
                 code_is(kFnSprGetFlip + 4, 0x4E800020u);
  bool consts = f32(0x82102FDC, 0x3F800000u) && f32(0x821030C4, 0) && f32(0x821030C8, 0xBF800000u);
  g_bcx.face_ok = g_bcx.face_to && code_is(kFnFaceTo + 0x10, 0x8163010Cu) && code_is(kFnFaceTo + 0x18, 0x81430108u) &&
                  code_is(0x82242BBC, kLwzVt70) && code_is(0x82242C70, 0xF97F0078u) &&
                  f32(0x8210378C, 0x3727C5ACu) && f32(0x821DFAF4, 0xB727C5ACu);
  if (!g_bcx.face_ok) logf("bcx: the face helper is not the one the tools know (or its code can't be read): turning writes +120 only");
  g_bcx.frank_ok = g_bcx.frank_turn && consts && code_is(kFnFrankTurn + 0x1C, 0x3BCB2FDCu) &&
                   code_is(kFnFrankTurn + 0x20, 0x81630108u) && code_is(kFnFrankTurn + 0x64, 0x817F00F8u) &&
                   code_is(kFnFrankTurn + 0xD0, 0x616BF3F0u) && code_is(kFnFrankTurn + 0xD4, 0x7C1F5D2Eu);
  g_bcx.dm_ok = g_bcx.dm_turn && consts && code_is(kFnDmTurn + 0x1C, 0x3BCB2FDCu) && code_is(kFnDmTurn + 0x20, 0x81630108u) &&
                code_is(kFnDmTurn + 0x48, 0x817F00F8u) && code_is(kFnDmTurn + 0x70, 0x616BF3A8u) &&
                code_is(kFnDmTurn + 0x78, 0x6148F3C0u) && code_is(kFnDmTurn + 0x84, 0x912B0028u) &&
                code_is(kFnDmTurn + 0xE4, 0x914B0010u) && code_is(kFnDmTurn + 0xE8, 0x7C1F452Eu);
  g_bcx.place_ok = g_bcx.spr_pos && g_bcx.spr_place && code_is(kFnSprPos + 0x28, bl_word(kFnSprPos + 0x28, 0x82240C18)) &&
                   code_is(0x82271F8C, bl_word(0x82271F8C, kFnSprOffSet)) && code_is(kSpriteVtable + 0x38, hodexe::kFnSprOffBox) &&
                   code_is(0x8223F8C8, 0x81640000u) && code_is(0x8223F8CC, 0x91630010u);
  g_bcx.axe_ok = g_bcx.place_ok && consts && f32(0x82103B00, 0x41200000u) &&
                 code_is(0x822F3324, 0x816B0074u) && code_is(0x822F333C, 0x3B5AF3F0u) && code_is(0x822F34A0, 0x3A52F3E8u) &&
                 code_is(0x822F34AC, 0x617DF3B8u) && code_is(0x822F3580, bl_word(0x822F3580, kFnSprPlace)) &&
                 code_is(0x822F35A8, kLwzVt70);
  g_bcx.pros_ok = g_bcx.handle_obj && g_bcx.spr_off && consts && f32(0x82103B00, 0x41200000u) &&
                  f32(0x821C123C, 0xC1200000u) && f32(0x821F8A50, 0xBF800000u) && f32(0x821F8AB0, 0x3F800000u) &&
                  f32(0x821F8AD0, 0) && code_is(0x823466C8, 0xC3FA0A3Cu) && code_is(0x82346724, 0xC3E7123Cu) &&
                  code_is(0x823466D8, 0x3B800000u) && code_is(0x82346714, 0x3B800002u) &&
                  code_is(kFnSprOff + 0x14, 0xD0410060u) && code_is(kFnSprOff + 0x2C, 0x7CC53378u) &&
                  code_is(kFnSprOff + 0x34, 0x38C00000u) && code_is(kFnSprOff + 0x38, 0xD0210050u) &&
                  code_is(kFnSprOff + 0x68, bl_word(kFnSprOff + 0x68, kFnSprOffSet)) &&
                  code_is(kFnSprOffSet + 0x24, bl_word(kFnSprOffSet + 0x24, 0x82240C18)) && code_is(kFnSprOffSet + 0x5C, 0x816B0038u) &&
                  code_is(kFnHandleObj + 0x14, 0x816BD8F0u) && code_is(kFnHandleObj + 0xC8, 0x7FE3FB78u) &&
                  code_is(0x823432E8, bl_word(0x823432E8, kFnProsPart)) && code_is(0x82343300, 0x39600010u) &&
                  code_is(0x82343308, 0x917E0070u) && code_is(0x8234331C, 0x394A281Cu) &&
                  code_is(kFnProsPart + 0x28, 0x39291A18u) && code_is(kFnProsPart + 0x2C, 0x39081A54u) &&
                  code_is(kFnProsPart + 0x38, 0x913F0000u) && code_is(kFnProsPart + 0x3C, 0x911F003Cu);
  g_bcx.show_ok = g_bcx.spr_show && code_is(kFnSprShow, 0x9883000Cu) && code_is(kFnSprShow + 4, 0x4E800020u);
  int bad = 0;
  for (int c = 0; c < kNumBase; c++) {
    const TurnClass* t = bcx_turn(c);
    if (!t) continue;
    bool ok = t->kind == CI::TURN_FACE ? g_bcx.face_ok : true;
    for (const TurnSite& st : t->site) {
      if (!st.at) continue;
      ok = ok && code_is(st.at, st.word ? st.word : bl_word(st.at, t->fn));
    }
    for (const CI::Side& sd : t->side)
      if (sd.kind == CI::SIDE_F32) ok = ok && consts;
    if (t->extra & CI::EXTRA_PROS) ok = ok && g_bcx.pros_ok;
    if (t->flags & TF_MAZE) ok = ok && consts && f32(0x821BE748, 0x40400000u);
    g_bcx.turn_ok[c] = ok;
    if (!ok) {
      bad++;
      logf("bcx: %s's own turn code is not as the tools know it (or can't be read): its clones turn with the face helper", t->name);
    }
  }
  (void)bad;
  bool pos_ok = true;   // (each class's own wall / ledge check: the sprite position words, then its own)
  for (const TurnSite& st : kOwnPos) pos_ok = pos_ok && code_is(st.at, st.word);
  bool box_ok = true;   // (the frame's hitbox count, for the checks that read a box: fm68's, evil's)
  for (const TurnSite& st : kOwnBox) box_ok = box_ok && code_is(st.at, st.word);
  g_bcx.box_frame = box_ok && g_get ? g_get(g_disp, kFnBoxFrame) : nullptr;
  g_bcx.box_count = box_ok && g_get ? g_get(g_disp, kFnBoxCount) : nullptr;
  box_ok = box_ok && g_bcx.box_frame && g_bcx.box_count;
  for (const OwnCheck& oc : kOwnCheck) {
    int c = bcx_class(oc.name);
    if (c < 0) continue;
    bool ok = pos_ok && (oc.kind == hodexe::OWN_AXE || box_ok);
    for (size_t k = 0; k < oc.n; k++) ok = ok && code_is(oc.site[k].at, oc.site[k].word);
    g_bcx.own_fn[c] = ok && g_get ? g_get(g_disp, oc.fn) : nullptr;
    g_bcx.own_kind[c] = g_bcx.own_fn[c] ? oc.kind : uint8_t(hodexe::OWN_NONE);
    if (!g_bcx.own_fn[c])
      logf("bcx: %s's own wall / ledge check is not as the tools know it: its own turns are seen with the engine's probes", oc.name);
  }
  for (const AirClass& ac : kAirG) {   // (the gravity its think adds while airborne: its words, then the constant)
    int c = bcx_class(ac.name);
    if (c < 0) continue;
    bool ok = f32(ac.at, ac.bits);
    for (const TurnSite& st : ac.site) ok = ok && (!st.at || code_is(st.at, st.word));
    float g;
    memcpy(&g, &ac.bits, 4);
    if (ac.per_frame) g_bcx.air_f[c] = ok && g > 0 && g <= float(hodgame::kAirFMax) ? g : 0.0f;
    else g_bcx.air_g[c] = ok && g > 0 && g <= float(hodgame::kAirGMax) ? g : 0.0f;
    g_bcx.air_g2[c] = ok && ac.add2_off ? g_bcx.air_g[c] : 0.0f;   // (the same constant again: f30 at 0x822F3C68)
    if (!ok) logf("bcx: %s's airborne gravity is not as the tools know it: its jumps beside its own AI are solved without it", ac.name);
  }
  if (int c = bcx_class("halfh"); c >= 0) {   // (halfh's skid writes vy: kVyKeepHalfh's words)
    bool ok = true;
    for (const TurnSite& st : kVyKeepHalfh) ok = ok && code_is(st.at, st.word);
    g_bcx.vy_keep_ok[c] = ok;
    if (!ok) logf("bcx: halfh's skid is not as the tools know it: its AI jumps are not kept through the skid");
  }
  for (size_t i = 0; i < sizeof kStartWrite / sizeof kStartWrite[0]; i++) {   // ("only my AI"'s start state: its words)
    const StartWrite& sw = kStartWrite[i];
    int c = bcx_class(sw.name);
    if (c < 0) continue;
    bool ok = true;
    for (const TurnSite& st : sw.site) ok = ok && (!st.at || code_is(st.at, st.word));
    g_bcx.start_wr[c] = ok ? uint8_t(i + 1) : 0;
    if (!ok) logf("bcx: %s's start state is not as the tools know it: its \"only my AI\" copies run its own AI", sw.name);
  }
  bool dm_shared = g_bcx.dm_latch && g_bcx.dm_step;   // (the demons' part: kDmSync, kDmShared)
  for (const TurnSite& st : kDmShared) dm_shared = dm_shared && code_is(st.at, st.word);
  g_bcx.dm_look_ok = dm_shared;
  for (const TurnSite& st : kDmLook) g_bcx.dm_look_ok = g_bcx.dm_look_ok && code_is(st.at, st.word);
  if (dm_shared && !g_bcx.dm_look_ok) logf("bcx: the demons' part look code is not as the tools know it: opacity / scale / rotate leave their part alone");
  for (const DmClass& dc : kDmSync) {
    int c = bcx_class(dc.name);
    if (c < 0) continue;
    bool ok = dm_shared;
    for (const TurnSite& st : dc.site) ok = ok && code_is(st.at, st.word);
    g_bcx.dm_sync_ok[c] = ok;
    if (!ok) logf("bcx: %s's part code is not as the tools know it: its \"only my AI\" copies run its own AI", dc.name);
  }
  for (const AirTimerClass& at : kAirTimer) {   // (its own timer turn in an air-noise state: its words)
    int c = bcx_class(at.name);
    if (c < 0) continue;
    bool ok = true;
    for (const TurnSite& st : at.site) ok = ok && (!st.at || code_is(st.at, st.word));
    g_bcx.air_tmr_ok[c] = ok;
    if (!ok) logf("bcx: %s's own walk timer is not as the tools know it: a timer turn in the air is turned back on landing", at.name);
  }
}

// at the first ready stage (H5): the heap block and the copies of the classes that pass class_ok
static void bcx_make_copies(void* ctx, uint8_t* base, uint32_t head) {
  if (g_bcx.tried || !g_bcx.thunks || g_bcx.off) return;
  g_bcx.tried = true;
  // the sprite loader as read: its four strings, and sub_82240B88 passing obj+0x30 to it
  static const struct { uint32_t a; const char* s; } kStr[] = {
      {0x821DDF14, "data/opd/"}, {0x821E131C, "enemy/"}, {0x821E1324, "/p_"}, {0x821E1328, ".opd"}};
  bool strs = true;
  for (auto& k : kStr) strs = strs && gok(base, k.a, (uint32_t)strlen(k.s) + 1, 1) && !memcmp(base + k.a, k.s, strlen(k.s) + 1);
  bool code = !gok(base, kFnLoadMain + 0x10, 8) ||   // (the code where the guest image can be read: lwz r4,0x30(r3); mr r31,r3)
              (ld32(base, kFnLoadMain + 0x10) == 0x80830030 && ld32(base, kFnLoadMain + 0x14) == 0x7C7F1B78);
  // (the sprite's load: the slot vt+0x34 of the sprite vtable holds the function the tools know, and it is one here)
  bool slot = gok(base, kSpriteVtable, 0x38) && ld32(base, kSpriteVtable + 0x34) == kFnSprLoad;
  g_bcx.spr_load = slot ? g_get(g_disp, kFnSprLoad) : nullptr;
  g_bcx.sprites_ok = strs && code && g_bcx.str_make && g_bcx.str_assign && g_bcx.str_free && g_bcx.spr_make &&
                     g_bcx.vec_insert && g_bcx.pkg_entry && g_bcx.spr_load;
  if (!g_bcx.sprites_ok) logf("bcx: the sprite loader is not the one the tools know: own sprites off");
  {   // the Axe Knight's thrown axe (bcx_axe_paths; docs/research/ai_copies/axe_am.md "Its thrown axe"): its think's
      // throw calls sub_822F6DE0; the axe's constructor names it "axe_am" (0x821E1758) on the shot base, which builds
      // +0x12C's path (sub_82484C30); its vtable's first update (vt+8 0x824990F0) loads +0x12C (li r4,0x1F; bl
      // 0x824838C8) when +0x192 is set, else the fixed ub01 (0x821EA2EC); the object manager runs vt+8 once while +0x14 is 0
    auto ok_word = [&](uint32_t a, uint32_t w) { return gok(base, a, 4) && ld32(base, a) == w; };
    g_bcx.axe_spr_ok = g_bcx.sprites_ok && ok_word(0x822F32B8, bl_word(0x822F32B8, 0x822F6DE0)) &&
                       ok_word(0x82498EB8, 0x3D60821Eu) && ok_word(0x82498EC8, 0x388B1758u) &&
                       ok_word(0x82498EDC, bl_word(0x82498EDC, 0x82481D60)) && ok_word(0x82498EF0, 0x3929A310u) &&
                       ok_word(0x82498F00, 0x913F0000u) && ok_word(0x821EA318, 0x824990F0u) &&
                       ok_word(0x82499150, 0x897F0192u) && ok_word(0x82499160, 0x41820020u) &&
                       ok_word(0x82499164, 0x3880001Fu) && ok_word(0x8249916C, bl_word(0x8249916C, 0x824838C8)) &&
                       ok_word(0x82499180, 0x3D60821Fu) && ok_word(0x82499188, 0x388BA2ECu) &&
                       ok_word(0x82482060, bl_word(0x82482060, 0x82484C30)) && ok_word(0x825BF74C, 0x89630014u) &&
                       ok_word(0x825BF754, 0x4082001Cu) && ok_word(0x821E1758, 0x6178655Fu);   // ("axe_")
    if (g_bcx.sprites_ok && !g_bcx.axe_spr_ok)
      logf("bcx: the Axe Knight's thrown axe is not as the tools know it: copies' axes draw in the stock colours");
  }
  // the AI's probes: each service calls the query the tools know, after the stage pointer's load (where the guest
  // image can be read); and the shot path: the DLC queue drain's calls of the index, the heap (460 bytes) and the full
  // shot's constructor. A mismatch turns only that part off (wall_ahead / ledge_ahead read 0; shoot does nothing).
  // Fail closed: a code word that can't be read turns the part off too (these call into the game on every think;
  // phase 1's checks above, the loader's and the map insert's, keep passing where the image can't be read: shipped
  // and tested in the game that way, and each has other gates before anything is written)
  auto code_is = [&](uint32_t pc, uint32_t word) { return gok(base, pc, 4) && ld32(base, pc) == word; };
  const uint32_t kStageLoad = 0x814AD918;   // lwz r10,-0x26e8(r10): the stage pointer 0x8291D918
  g_bcx.probes_ok = g_bcx.wall_l && g_bcx.wall_r && g_bcx.floor_q &&
                    code_is(kFnWallL + 0x18, kStageLoad) && code_is(kFnWallL + 0x28, bl_word(kFnWallL + 0x28, 0x823C2468)) &&
                    code_is(kFnWallR + 0x18, kStageLoad) && code_is(kFnWallR + 0x28, bl_word(kFnWallR + 0x28, 0x823C2720)) &&
                    code_is(kFnFloor + 0x14, kStageLoad) && code_is(kFnFloor + 0x28, bl_word(kFnFloor + 0x28, 0x823C2D80));
  if (!g_bcx.probes_ok) logf("bcx: the collision probes are not the ones the tools know (or their code can't be read): wall_ahead / ledge_ahead read 0");
  // the cell type query: the stage pointer's high half in the left probe service (lis r10,0x8292 at +0xC: with the
  // load checked above, kStageVar), its head (std r31,-8(r1); lwz r6,20(r3); cmplwi cr6,r6,0), the wall loop of sub_82243EA8
  // calling it and the two slope sets at the places read (0x82244348 / 0x822443CC, 0x82244360 / 0x82244380), and
  // the sets' first words (clrlwi r11,r3,24; cmplwi cr6,r11,0x41 / 0x43)
  g_bcx.cells_ok = g_bcx.probes_ok && g_bcx.cell && code_is(kFnWallL + 0xC, 0x3D408292u) && code_is(kFnCell, 0xFBE1FFF8u) && code_is(kFnCell + 4, 0x80C30014u) &&
                   code_is(kFnCell + 8, 0x2B060000u) && code_is(0x82244348, bl_word(0x82244348, kFnCell)) &&
                   code_is(0x822443CC, bl_word(0x822443CC, kFnCell)) && code_is(0x82244360, bl_word(0x82244360, kFnSlopeA)) &&
                   code_is(0x82244380, bl_word(0x82244380, kFnSlopeB)) && code_is(kFnSlopeA, 0x546B063Eu) &&
                   code_is(kFnSlopeA + 4, 0x2B0B0041u) && code_is(kFnSlopeB, 0x546B063Eu) && code_is(kFnSlopeB + 4, 0x2B0B0043u);
  if (g_bcx.probes_ok && !g_bcx.cells_ok)
    logf("bcx: the cell type query is not the one the tools know (or its code can't be read): slopes use the fallback rules");
  // the floor query with the fall-through flag: its head keeps r6 (mr r25,r6 at +0x1C) and loads the stage pointer
  // itself (lwz r27,-0x26E8(r11) at +0x20), and sub_82243EA8 calls it with li r6,1 for an object with +300 set
  // (0x8224408C / 0x82244090; the feet loop's call at 0x82244A30)
  g_bcx.fall_ok = g_bcx.probes_ok && g_bcx.floor_flag && code_is(kFnFloorQ + 0x1C, 0x7CD93378u) &&
                  code_is(kFnFloorQ + 0x20, 0x836BD918u) && code_is(0x8224408C, 0x38C00001u) &&
                  code_is(0x82244090, bl_word(0x82244090, kFnFloorQ)) && code_is(0x82244A30, bl_word(0x82244A30, kFnFloorQ));
  if (g_bcx.probes_ok && !g_bcx.fall_ok)
    logf("bcx: the floor query's fall-through flag is not as the tools know it (or its code can't be read): clones that fall through platforms are probed as standing on them");
  // the sprite's flip store (stw r4,0x30(r3); blr) and the sprite vtable's slot vt+0x70 holding it
  g_bcx.flip_ok = code_is(kFnSprFlip, 0x90830030u) && code_is(kFnSprFlip + 4, 0x4E800020u) &&
                  code_is(kSpriteVtable + 0x70, kFnSprFlip);
  if (!g_bcx.flip_ok) logf("bcx: the sprite's flip store is not the one the tools know (or its code can't be read): turning does not mirror the drawn sprite");
  bcx_check_turns(code_is);
  // format 2: the picture's stores (vt+0x20 visible, vt+0x38 offset, vt+0x8C colour stw r4,0x38(r3), vt+0x64 rotation
  // stfs f1,0x28(r3) / stfs f1,0x38(r11)), the scale (vt+0x50, its first words), the sound's head (extsw r11,r4 /
  // extsw r10,r5), IsWaterAt's stage load and its collider call, the line test's head (lfs f0,0(r3) / lfs f13,4(r3)),
  // the dust's particle calls (0x822F5384 / 0x822F53BC), the particle's vtable store in its constructor (addi r11,r11,0x8C8
  // with lis r11,0x821E at +0x20) and that vtable's slots, the game state's address in sub_82223348 (lis r11,0x8293 /
  // addi r31,r11,0x3588)
  g_bcx.pic_ok = g_bcx.show_ok && code_is(kSpriteVtable + 0x20, kFnSprShow) && code_is(kSpriteVtable + 0x38, hodexe::kFnSprOffBox) &&
                 code_is(0x8223F8C8, 0x81640000u) && code_is(0x8223F8CC, 0x91630010u) &&
                 code_is(kSpriteVtable + 0x8C, 0x8225C498u) && code_is(0x8225C498, 0x90830038u) && code_is(0x8225C49C, 0x4E800020u) &&
                 code_is(kSpriteVtable + 0x64, 0x8225C238u) && code_is(0x8225C238, 0x81630004u) &&
                 code_is(0x8225C23C, 0xD0230028u) && code_is(0x8225C240, 0xD02B0038u) && code_is(0x8225C244, 0x4E800020u);
  g_bcx.scale_ok = g_bcx.spr_scale && code_is(kSpriteVtable + 0x50, kFnSprScale) && code_is(kFnSprScale, 0x3961FFE0u) &&
                   code_is(kFnSprScale + 4, 0xD021FFE0u);
  g_bcx.sound_ok = g_bcx.sound && code_is(kFnSound + 0xC, 0x7C8B07B4u) && code_is(kFnSound + 0x10, 0x7CAA07B4u);
  g_bcx.snd_ok = g_bcx.snd_load && g_bcx.snd_play && hodsnd::code_ok(code_is);
  if (!g_bcx.snd_ok) logf("bcx: the game's bank load / cue play are not as the tools know them: no own sounds");
  g_bcx.voice_ok = g_bcx.snd_ok && hodsnd::table_ok(code_is);   // (`voice "VX_NAME"`: the sound table's entry by name)
  g_bcx.water_ok = g_bcx.water && code_is(kFnWater + 0x20, 0x83EBD918u) && code_is(kFnWater + 0x34, bl_word(kFnWater + 0x34, 0x823C3F30));
  g_bcx.sight_ok = g_bcx.sight && code_is(kFnSight + 0xC, 0xC0030000u) && code_is(kFnSight + 0x14, 0xC1A30004u);
  g_bcx.hard_ok = code_is(0x82223358, 0x3D008294u) && code_is(0x8222335C, 0x3D608293u) && code_is(0x82223360, 0x3BEB3588u) &&
                  gok(base, kHardVar, 1);
  if (g_bcx.fx_make && g_bcx.fx_reg && code_is(0x822F5384, bl_word(0x822F5384, kFnFxMake)) &&
      code_is(0x822F53BC, bl_word(0x822F53BC, kFnFxReg)) && code_is(0x822F5340, 0x38800090u) &&
      code_is(kFnFxMake + 0x20, 0x3D60821Eu) && code_is(kFnFxMake + 0x28, 0x396B08C8u) && gok(base, kFxVtable, 0x1C)) {
    uint32_t pos = ld32(base, kFxVtable + 0x18), del = ld32(base, kFxVtable);
    if (pos >= kCodeLo && pos < kCodeHi && del >= kCodeLo && del < kCodeHi) {
      g_bcx.fx_pos = g_get(g_disp, pos);
      g_bcx.fx_del = g_get(g_disp, del);
    }
    g_bcx.fx_ok = g_bcx.fx_pos && g_bcx.fx_del;
  }
  logf("bcx: format 2: picture %d, scale %d, sound %d, water %d, sight %d, effect %d, hard %d", g_bcx.pic_ok,
       g_bcx.scale_ok, g_bcx.sound_ok, g_bcx.water_ok, g_bcx.sight_ok, g_bcx.fx_ok, g_bcx.hard_ok);
  // SetAnimation (lhz r10,8(r3); clrlwi r11,r4,16; fmr f13,f1; cmplw cr6,r10,r11) and the airborne query
  // sub_82240348 (clrlwi. r11,r5,24 at +0x10; lbz r3,0x126(r3) at +0x24)
  g_bcx.anim_ok = g_bcx.set_anim && code_is(kFnSetAnim, 0xA1430008u) && code_is(kFnSetAnim + 4, 0x548B043Eu) &&
                  code_is(kFnSetAnim + 8, 0xFDA00890u) && code_is(kFnSetAnim + 12, 0x7F0A5840u);
  if (!g_bcx.anim_ok) logf("bcx: SetAnimation is not the one the tools know (or its code can't be read): anim / attack play nothing");
  bcx_check_attacks(code_is);   // (after anim_ok: an attack that plays an animation needs it)
  // its repeat rule: the same animation with force 0 (clrlwi. r11,r6,24; bne) returns while it loops (+0x48) or its
  // first run is not over (+0x49), 0x8225CED0..0x8225CEF0
  g_bcx.anim_keep = g_bcx.anim_ok && code_is(kFnSetAnim + 0x10, 0x409A0024u) && code_is(kFnSetAnim + 0x14, 0x54CB063Fu) &&
                    code_is(kFnSetAnim + 0x18, 0x4082001Cu) && code_is(kFnSetAnim + 0x1C, 0x89630048u) &&
                    code_is(kFnSetAnim + 0x24, 0x4C820020u) && code_is(kFnSetAnim + 0x28, 0x89630049u) &&
                    code_is(kFnSetAnim + 0x30, 0x4C820020u);
  if (!g_bcx.anim_keep) logf("bcx: SetAnimation's repeat rule is not the one the tools know: anim restarts the animation it is playing");
  bcx_check_waits(code_is);
  g_bcx.ground_ok = g_bcx.on_ground && code_is(kFnOnGround + 0x10, 0x54AB063Fu) && code_is(kFnOnGround + 0x24, 0x88630126u);
  if (!g_bcx.ground_ok) logf("bcx: the airborne query is not the one the tools know (or its code can't be read): on_ground reads 0");
  g_bcx.shots_ok = g_bcx.shot_index && g_bcx.shot_make && g_bcx.alloc &&
                   code_is(0x82252C7C, bl_word(0x82252C7C, kFnShotIndex)) && code_is(0x82252C90, 0x38800000u | kShotSize) &&
                   code_is(0x82252C94, bl_word(0x82252C94, kFnAlloc)) && code_is(0x82252CA8, bl_word(0x82252CA8, kFnShotMake));
  if (!g_bcx.shots_ok) logf("bcx: the shot path is not the one the tools know (or its code can't be read): shoot does nothing");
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
  std::string add;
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
    arm_fastplay();
    patch_exe();
    gameport::install(GetModuleHandleW(nullptr), g_dir, &logf);   // (its own exe import slots; no feature hub)
    padmap::install(GetModuleHandleW(L"rexruntime.dll"), g_dir, &logf);   // (HOD_PAD: rexruntime's GetProcAddress slot)
    audiodev::install(GetModuleHandleW(L"rexruntime.dll"), g_dir, &logf);   // (HOD_AUDIO_DEVICE: its CoCreateInstance slot)
    instance::install(GetModuleHandleW(nullptr), GetModuleHandleW(L"rexruntime.dll"), g_dir, &logf);   // (after patch_exe: chains the redirects' _Fiopen)
  }
  return TRUE;
}
