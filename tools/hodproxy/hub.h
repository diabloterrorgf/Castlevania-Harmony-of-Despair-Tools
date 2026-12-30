// hub.h: the CVHDmods plan's M4 base (docs/research/CVHDMODS_PLAN.md section 3): game features as hooks on the game's
// own (recompiled) functions, several features sharing one function in an ordered chain. Compiled only with
// -DHOD_FEATURE_HUB=1 (tools/hodproxy/build.cmd has it from 0.5.0-SUPERALPHA). It runs the features the Mod Loader's
// Start names in HOD_FEATURES, and the proxy's own implied ones (the collision guard when a mod's module is registered).
//
// Asked for per start: HOD_FEATURES=<id>[,<id>...] in the game's environment (the Mod Loader sets it); a feature not
// named writes nothing. HOD_FEATURE_DATA=<absolute folder>: each feature's own data lives in <folder>\<id>\
// (data_path()). Without HOD_FEATURES only the proxy's implied features run (the collision guard when a mod's module
// is registered); with neither, nothing here runs and nothing is logged.
//
// How (at the proxy's first-registration hook, after Extended collision, before any guest thread runs):
//   - each feature lists its hooks in kSpecs (guest address, the host function's size and FNV-1a 64 for the older PC build
//     v0.6.0, chain order, handler). A hook's host function comes from the runtime's dispatcher (GetFunction); it must
//     lie in the exe and its prologue must be movable, else that feature is off (the others go on; a hook that names
//     a part, Spec::part, turns off only that part's hooks: "features: warning: <id>: part <p> off (why) ..."). Its fingerprint
//     (raw, else AOB-style: hubmasks.h) is only counted when it differs: one info line "features: N of M checked game
//     functions are compiled differently ..." (a Setup build compiles the game on each PC with that PC's compiler, so
//     its host code differs while the game's code is the same: PLAYER_LOG_2026-12-02.md 1.7);
//   - the game's own code decides the warnings: at the first call of any hooked function (the game image is loaded by
//     then: the runtime registers modules, where the hub boots, before it loads default.xex), every hooked function's
//     guest (PowerPC) code is hashed once and compared with the title update 2 image's (hubmasks.h gsize/gfnv). One
//     line "features: game code: all M hooked functions are HarmonyRecomp v0.6.0's (title update 2)", or per feature and
//     function that differs "features: warning: <id>: sub_X: the game's own code is not HarmonyRecomp v0.6.0's with title
//     update 2 (another game version?): hooked anyway" (warn, never block: the user chose a warning, 0.5.1);
//   - a hooked function's entry gets a 14-byte jump (jmp [rip]; it is also reached by direct calls) to a stub of the
//     hub, which runs the function's chain: handlers in order (lowest first); each calls next(ctx, base) where the
//     rest of the chain, ending in the game's own function, should run (before, after, around, or not at all to
//     consume the call);
//   - the game's own function is reached through a trampoline: its first instructions (at least 14 bytes, decoded by
//     a whitelist of position-independent prologue instructions: anything else refuses the hook) copied to executable
//     memory and followed by a jump back. No direct branch in the exe targets bytes 1..13 of any function
//     (CVHDmods Phase 0c; on a differing build only the prologue decoder vouches for the moved bytes);
//   - a function Extended collision already runs (its ports, collshapes.h) is not trampolined: its chain ends in the
//     port, and the hub's jump replaces the collision jump. (Its ports read cells inside the four probes without
//     calling the cell read's entry, so with the collision mod on a cell-read chain sees only the game's other
//     callers, not the probes' reads; a feature that changes cells for the probes must hook the probes too.)
//   - handlers may call game functions (call(): guest convention, on their own context) and have one block of guest
//     memory each (block()); a handler that calls its own hooked function goes through its chain again;
//   - features may also list thunks (kThunks: a host function each): guest addresses made at boot through the
//     runtime's FunctionDispatcher::AllocateThunk, for slots of vtables a feature copies (thunk()), as the base clones
//     do; a thunk that can't be made turns its feature off;
//   - a game module's own functions (ModSpec: a DLC enemy's host library, loaded only with its module) are hooked the
//     same way when their module loads ("late hooks": late_install from a feature's module-load handler; boot only
//     reserves their slots); a refused one logs "features: warning: <id>: <name> not hooked (<why>): the game's own
//     code runs", a hooked one "features: <id>: <name> hooked in <module> (sub_X)";
//   - before any game function is touched, a self-check hooks a synthetic function in scratch memory and checks the
//     trampoline, the chain order, pass-through and consume, and a late hook's install, keep and re-install. Fails:
//     every feature off.
// Log lines in hodproxy.log: "features: on (<id>: N hooks, ...; self-check passed)" (then "features: rows of <id>:
// <row name> <guest>, ..." per feature) or "features: off (why)", one
// "features: <id> off (why)" per refused feature.
#pragma once

#include <algorithm>
#include <atomic>
#include <utility>
#include <vector>

#include "hubmasks.h"   // (the AOB-style fingerprints: generated by gen_hubmasks.py)

namespace hub {

using Fn = void (*)(void* ctx, uint8_t* base);
struct Next {   // (what a handler calls where the rest of the chain should run)
  int hook, pos;
  void operator()(void* c, uint8_t* b) const;
};
using Handler = void (*)(const Next& next, void* ctx, uint8_t* base);
struct Spec {
  const char* feature;   // its HOD_FEATURES id
  uint32_t guest;        // the game function
  uint32_t size;         // its host function's size (to the next symbol in the exe's map) and FNV-1a 64 over it
  uint64_t fnv;
  int order;             // chain position: lowest runs first (outermost)
  Handler fn;
  const char* name;
  bool (*when)() = nullptr;   // optional: asked once at boot, after the fingerprint checks; false = this one hook is
                              // not installed (its feature stays on), e.g. a draw hook for art that isn't there
  const char* part = nullptr;   // optional: the part of its feature this hook belongs to. A part's hook that can't be
                                // installed here (not a function of the exe, a prologue the hub does not move) turns
                                // off that part's hooks only, not the whole feature; the feature asks part_on() and
                                // leaves the game's own behaviour in place (B-proxy-feature-id-sharing)
};
// A function of a game module's own host library (a DLC enemy's harmonyrecomp_DLL_<name>.dll): the runtime loads and
// registers it only when the game loads the module (rexglue kernel_state.cpp LoadUserModule), so boot can't hook it.
// Boot reserves a hook slot and a trampoline slot for it ("late hooks"); a feature's handler on the game's module load
// calls late_install right after the load that registered it (features.h wmap::module_load). Module image bases are
// fixed (recompiled code can't move), so the guest address names the function; the host one is asked at install.
struct ModSpec {
  const char* feature;
  const char* module;   // guest file name, lower case ("dll_fcdeath.dll"): only a load of that file installs it
  uint32_t guest;       // the function
  uint32_t gwords;      // guest check: code_sig over gwords words from guest (FNV-1a 64 over the big-endian words,
  uint64_t gsig;        //   opcode-15 immediates masked: hodai_engine.cpp code_sig); mismatch -> not hooked; 0 words: none
  int order;
  Handler fn;
  const char* name;
  const char* part = nullptr;   // as Spec::part: a part boot turned off reserves none of its rows
};

// kMaxHooks: hooked game functions at once (2026-11-30: 64 -> 256; every spec in features.h names 64 distinct
// functions, and only the named features' hooks whose `when` agrees are installed). The cost per slot is one HookRt
// (~240 bytes of static data), one entry<N> function and, when used, one trampoline (<= 48 bytes of the 64 KB block).
constexpr int kMaxHooks = 256, kMaxChain = 16, kMaxFeatures = 32;
static_assert(kMaxHooks * 48 + 64 <= (1 << 16), "every hook's trampoline fits the executable block");
struct HookRt {
  uint32_t guest;
  uint8_t* host;
  uint32_t size;         // its host function's size (the accepted spec's)
  Fn original;           // the trampoline, or the Extended collision port
  int n;
  Handler chain[kMaxChain];
  int order[kMaxChain];
};
static HookRt g_hooks[kMaxHooks];   // (zero-initialised: no dynamic init)
static int g_nhooks;
static wchar_t* g_data;             // HOD_FEATURE_DATA (heap), or null

// ---- the game's own code (guest check): the (feature, function) pairs of the installed hooks, armed at the end of
// boot (the self-check's synthetic chain runs before, with no guest memory) and run once at the first chain call
struct GuestPair {
  const char* feature;
  uint32_t guest;
};
static GuestPair* g_gpairs;        // (heap, made at boot)
static int g_ngpairs;
static volatile LONG g_gstate;     // 0 not armed, 1 armed, 2 checked (or being checked)
// The guest code of every installed hook's function against the title update 2 image's (hubmasks.h): one line, or a
// warning per feature and function that differs. base: the guest memory base (the chain's own)
static void guest_check(uint8_t* base) {
  std::vector<uint32_t> fns, bad;
  int unread = 0, unknown = 0;
  for (int i = 0; i < g_ngpairs; i++) {
    uint32_t g = g_gpairs[i].guest;
    if (std::find(fns.begin(), fns.end(), g) != fns.end()) continue;
    fns.push_back(g);
    const hubmasks::Entry* e = hubmasks::find(g);
    if (!e || !e->gsize) {
      unknown++;
    } else if (!readable(base + g, e->gsize)) {
      unread++;
    } else if (collshapes::fnv64(base + g, e->gsize) != e->gfnv) {
      bad.push_back(g);
    }
  }
  for (int i = 0; i < g_ngpairs; i++) {   // (once per feature and function, as the loader reads them per feature)
    const GuestPair& p = g_gpairs[i];
    if (std::find(bad.begin(), bad.end(), p.guest) == bad.end()) continue;
    bool said = false;
    for (int j = 0; j < i && !said; j++) said = g_gpairs[j].guest == p.guest && !strcmp(g_gpairs[j].feature, p.feature);
    if (!said)
      logf("features: warning: %s: sub_%08X: the game's own code is not HarmonyRecomp v0.6.0's with title update 2 "
           "(another game version?): hooked anyway", p.feature, (unsigned)p.guest);
  }
  int n = (int)fns.size(), same = n - (int)bad.size() - unread - unknown;
  if (same == n)
    logf("features: game code: all %d hooked functions are HarmonyRecomp v0.6.0's (title update 2)", n);
  else
    logf("features: game code: %d of %d hooked functions are HarmonyRecomp v0.6.0's (title update 2); %d differ, %d could "
         "not be read, %d not in the table (not checked)", same, n, (int)bad.size(), unread, unknown);
}

// ---- running a chain
static void run(int h, int pos, void* c, uint8_t* b) {
  const HookRt& r = g_hooks[h];
  if (pos < r.n) {
    Next nx{h, pos + 1};
    r.chain[pos](nx, c, b);
  } else {
    r.original(c, b);
  }
}
inline void Next::operator()(void* c, uint8_t* b) const { run(hook, pos, c, b); }
template <int N>
static void entry(void* c, uint8_t* b) {
  if (g_gstate == 1 && b && InterlockedCompareExchange(&g_gstate, 2, 1) == 1) guest_check(b);   // (once: the first call)
  run(N, 0, c, b);
}
template <size_t... I>
static constexpr std::array<Fn, sizeof...(I)> entries(std::index_sequence<I...>) {
  return {{&entry<(int)I>...}};
}
static const std::array<Fn, kMaxHooks> kEntries = entries(std::make_index_sequence<kMaxHooks>{});
#ifdef HOD_FORK_HOST
// OpenHoD (the fork, -DHOD_FORK_HOST=1): no entry jumps or trampolines. The fork's build compiles a source hook for
// each game function a hub feature may hook: a strong definition of the generated sub_<address> (REX_HOOK_RAW) that
// runs the game's own function (original, the generated __imp__sub_<address>) while its slot is -1, and the hub chain
// in hook slot `slot` once boot armed it (fork_run). fork_hook is the includer's (OpenHoD's behaviour host): the source
// hook of that game function, or null when this build has none (that hook can't be installed: its part or feature off).
struct ForkHook {
  uint32_t guest;
  Fn original;
  std::atomic<int>* slot;   // (-1 until boot arms it; stored with release once its chain is complete)
};
static const ForkHook* fork_hook(uint32_t guest);
// fork_in_source is the includer's too: a feature id OpenHoD answers in the game's own code (no hub chain; e.g.
// boss-rules, enemy-paths, gimmick-tags: src/hod/levelrules), so the hub leaves it out of the features it was asked for
static bool fork_in_source(const char* id);
static void fork_run(int h, void* c, uint8_t* b) {
  if (g_gstate == 1 && b && InterlockedCompareExchange(&g_gstate, 2, 1) == 1) guest_check(b);   // (once: the first call)
  run(h, 0, c, b);
}
#endif

// The feature's data folder (<HOD_FEATURE_DATA>\<id>), or an empty string
static std::wstring data_path(const char* id) {
  if (!g_data || !id) return std::wstring();
  std::wstring p(g_data);
  for (const char* q = id; *q; q++) p += (wchar_t)(unsigned char)*q;
  return p.insert(wcslen(g_data), L"\\");
}

// ---- parts (Spec::part): the parts boot turned off, set before any guest thread runs and fixed afterwards
constexpr int kMaxPartsOff = 16;
static struct {
  const char* feature;
  const char* part;
} g_parts_off[kMaxPartsOff];
static int g_nparts_off;
// false when boot turned that part of the feature off (its hooks are not installed); true otherwise
static bool part_on(const char* feature, const char* part) {
  if (!feature || !part) return true;
  for (int i = 0; i < g_nparts_off; i++)
    if (!strcmp(g_parts_off[i].feature, feature) && !strcmp(g_parts_off[i].part, part)) return false;
  return true;
}

// HOD_FEATURES names this feature id (comma separated, spaces around ids ignored)
static bool named(const char* id) {
  char v[4096];
  DWORD n = GetEnvironmentVariableA("HOD_FEATURES", v, sizeof v);
  if (!n || n >= sizeof v || !id) return false;
  size_t len = strlen(id);
  for (const char* p = v; *p;) {
    while (*p == ' ' || *p == '\t') p++;
    const char* e = p;
    while (*e && *e != ',') e++;
    const char* t = e;
    while (t > p && (t[-1] == ' ' || t[-1] == '\t')) t--;
    if ((size_t)(t - p) == len && !memcmp(p, id, len)) return true;
    p = *e ? e + 1 : e;
  }
  return false;
}
// An engine kind file (spec v0.28 F): <HOD_FEATURE_DATA>\kinds\<file> into out. 1 read, 0 not there, -1 unreadable or
// over 1 MB (the menu and gimmick kinds are a few lines)
static int kind_text(const char* file, std::string& out) {
  out.clear();
  std::wstring p = data_path("kinds");
  if (p.empty()) return 0;
  p += L"\\";
  for (const char* q = file; *q; q++) p += (wchar_t)(unsigned char)*q;
  FILE* f = _wfopen(p.c_str(), L"rb");
  if (!f) return GetFileAttributesW(p.c_str()) == INVALID_FILE_ATTRIBUTES ? 0 : -1;
  char buf[4096];
  size_t n;
  while ((n = fread(buf, 1, sizeof buf, f)) > 0 && out.size() <= (1u << 20)) out.append(buf, n);
  fclose(f);
  return out.size() > (1u << 20) ? -1 : 1;
}

// ---- the whitelist length decoder: the length of the instruction at p, or 0 when it is not one of the
// position-independent prologue forms (no RIP-relative or absolute memory operand, no branch, no other prefix)
static int insn_len(const uint8_t* p) {
  const uint8_t* s = p;
  bool w = false, o16 = false;
  if (*p == 0x66) {
    o16 = true;
    p++;
  }
  if ((*p & 0xF0) == 0x40) {
    w = (*p & 8) != 0;
    p++;
  }
  uint8_t op = *p++;
  auto modrm = [&](int imm, int need_reg) -> int {
    uint8_t m = *p++;
    int mod = m >> 6, reg = (m >> 3) & 7, rm = m & 7;
    if (need_reg >= 0 && reg != need_reg) return 0;
    if (mod != 3) {
      if (rm == 4) {
        uint8_t sib = *p++;
        if (mod == 0 && (sib & 7) == 5) return 0;   // (absolute address)
      } else if (mod == 0 && rm == 5) {
        return 0;   // (RIP-relative)
      }
      p += mod == 1 ? 1 : mod == 2 ? 4 : 0;
    }
    p += imm;
    return int(p - s);
  };
  if (op >= 0x50 && op <= 0x5F) return int(p - s);   // push / pop r
  if (op >= 0xB8 && op <= 0xBF) return int(p - s) + (w ? 8 : o16 ? 2 : 4);   // mov r, imm
  switch (op) {
    case 0x01: case 0x03: case 0x09: case 0x0B: case 0x21: case 0x23: case 0x29: case 0x2B: case 0x31: case 0x33:
    case 0x39: case 0x3B: case 0x63: case 0x85: case 0x88: case 0x89: case 0x8A: case 0x8B: case 0x8D:
      return modrm(0, -1);
    case 0x83: return modrm(1, -1);
    case 0x81: return modrm(o16 && !w ? 2 : 4, -1);   // (REX.W wins over 66: a 4-byte immediate)
    case 0xC7: return modrm(o16 && !w ? 2 : 4, 0);    // (mov r/m, imm only)
    case 0x0F: {
      uint8_t op2 = *p++;
      switch (op2) {
        case 0x10: case 0x11: case 0x28: case 0x29: case 0xB6: case 0xB7: case 0xBE: case 0xBF:
          return modrm(0, -1);
        case 0x6F: case 0x7F: return o16 ? modrm(0, -1) : 0;   // (movdqa only)
        case 0x1F: return modrm(0, 0);                          // (nop r/m)
      }
      if (op2 >= 0xC8 && op2 <= 0xCF) return int(p - s);       // bswap r (enemySwitch's params reader)
      return 0;
    }
    case 0x3D: return int(p - s) + (o16 && !w ? 2 : 4);         // cmp eax, imm (warpMirror's message handler)
  }
  return 0;
}
// how many bytes at p cover at least 14 (whole instructions), or 0
static int prologue_len(const uint8_t* p, uint32_t fn_size) {
  int n = 0;
  while (n < 14) {
    int l = insn_len(p + n);
    if (!l) return 0;
    n += l;
  }
  return (uint32_t)n <= fn_size ? n : 0;
}

// ---- executable memory and the entry jump
static uint8_t* g_exec;      // one block for trampolines (and the self-check's function)
static size_t g_exec_used, g_exec_size;
static uint8_t* exec_alloc(size_t n) {
  if (!g_exec) {
    g_exec_size = 1 << 16;
    g_exec = (uint8_t*)VirtualAlloc(nullptr, g_exec_size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!g_exec) return nullptr;
  }
  n = (n + 15) & ~size_t(15);
  if (g_exec_used + n > g_exec_size) return nullptr;
  uint8_t* p = g_exec + g_exec_used;
  g_exec_used += n;
  return p;
}
static bool exec_seal() {   // (written: execute and read only from now on)
  DWORD old;
  return g_exec && VirtualProtect(g_exec, g_exec_size, PAGE_EXECUTE_READ, &old) &&
         FlushInstructionCache(GetCurrentProcess(), g_exec, g_exec_size);
}
static void abs_jmp(uint8_t* at, const void* to) {
  at[0] = 0xFF;
  at[1] = 0x25;
  memset(at + 2, 0, 4);
  uint64_t a = (uint64_t)to;
  memcpy(at + 6, &a, 8);
}
// a trampoline for the n first bytes of fn: those bytes, then a jump back to fn + n
static Fn make_trampoline(uint8_t* fn, int n) {
  uint8_t* t = exec_alloc(n + 14);
  if (!t) return nullptr;
  memcpy(t, fn, n);
  abs_jmp(t + n, fn + n);
  return (Fn)t;
}
// the entry jumps, all or none: every page they touch made writable first (each given back its own protection after)
static bool write_jumps(uint8_t* const* at, const void* const* to, int n) {
  std::vector<uintptr_t> pages;
  for (int i = 0; i < n; i++)
    for (uintptr_t pg = (uintptr_t)at[i] & ~uintptr_t(0xFFF); pg <= (((uintptr_t)at[i] + 13) & ~uintptr_t(0xFFF)); pg += 0x1000)
      if (std::find(pages.begin(), pages.end(), pg) == pages.end()) pages.push_back(pg);
  std::vector<DWORD> old(pages.size());
  size_t k = 0;
  for (; k < pages.size(); k++)
    if (!VirtualProtect((void*)pages[k], 0x1000, PAGE_EXECUTE_READWRITE, &old[k])) break;
  DWORD t;
  if (k < pages.size()) {
    while (k-- > 0) VirtualProtect((void*)pages[k], 0x1000, old[k], &t);
    return false;
  }
  for (int i = 0; i < n; i++) abs_jmp(at[i], to[i]);
  for (k = 0; k < pages.size(); k++) VirtualProtect((void*)pages[k], 0x1000, old[k], &t);
  for (int i = 0; i < n; i++) FlushInstructionCache(GetCurrentProcess(), at[i], 14);
  return true;
}

// ---- late hooks (ModSpec): a hook slot each, and a 64-byte trampoline slot in their own 4 KB block, g_late_exec (kept
// apart from g_exec, sealed at boot: a late trampoline is written after boot, while the game runs). The block stays
// executable while a slot is written (PAGE_EXECUTE_READWRITE: another slot's trampoline on that page may be running)
constexpr int kMaxLate = 48, kLateSlot = 64;   // (slot kMaxLate: the self-check's)
static_assert((kMaxLate + 1) * kLateSlot <= 4096, "every late trampoline slot fits the late block");
static uint8_t* g_late_exec;
static uint8_t* late_block() {   // (made once: 0xCC-filled, execute and read only)
  if (!g_late_exec) {
    uint8_t* p = (uint8_t*)VirtualAlloc(nullptr, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!p) return nullptr;
    memset(p, 0xCC, 4096);
    DWORD old;
    if (!VirtualProtect(p, 4096, PAGE_EXECUTE_READ, &old)) {
      VirtualFree(p, 0, MEM_RELEASE);
      return nullptr;
    }
    g_late_exec = p;
  }
  return g_late_exec;
}
// n bytes written at `at` (code: its pages made writable and executable for the write, then given back their own
// protection; the instruction cache flushed). False: not writable
static bool patch_bytes(uint8_t* at, const void* src, size_t n) {
  DWORD old, t;
  if (!VirtualProtect(at, n, PAGE_EXECUTE_READWRITE, &old)) return false;
  memcpy(at, src, n);
  VirtualProtect(at, n, old, &t);
  FlushInstructionCache(GetCurrentProcess(), at, n);
  return true;
}
// The late hook's install on host (its function of `size` bytes) for g_hooks[h], with its trampoline in `slot`
// (kLateSlot bytes, executable): 1 hooked (a new trampoline), 2 kept (host already starts with the jump to h's entry:
// the library stayed mapped since an earlier install, so its trampoline is still the one in r.original; never copy
// the jump into a new trampoline, that would call itself forever), 0 refused (*why). The caller makes sure no thread
// runs host (late_install: a function registered by the load that is returning). Usable on synthetic functions
// (the self-check, test_hub.cpp)
static int late_patch(int h, uint8_t* host, uint32_t size, uint8_t* slot, const char** why) {
  *why = "";
  if (h < 0 || h >= kMaxHooks || !host || !slot) return (*why = "no hook slot"), 0;
  if (size < 14 || !readable(host, 14)) return (*why = "its host function is too short to hook"), 0;
  HookRt& r = g_hooks[h];
  uint8_t jmp[14];
  abs_jmp(jmp, (const void*)kEntries[h]);
  if (!memcmp(host, jmp, 14)) {   // (keep)
    if (!r.original) return (*why = "its host function already jumps to the hub, with no trampoline"), 0;
    r.host = host;
    r.size = size;
    return 2;
  }
  int n = prologue_len(host, size);
  if (!n) return (*why = "its host function starts with an instruction the hub does not move"), 0;
  if (n + 14 > kLateSlot) return (*why = "its prologue is too long for a trampoline slot"), 0;
  uint8_t t[kLateSlot];
  memset(t, 0xCC, sizeof t);
  memcpy(t, host, n);
  abs_jmp(t + n, host + n);
  if (!patch_bytes(slot, t, sizeof t)) return (*why = "its trampoline could not be written"), 0;
  r.host = host;
  r.size = size;
  r.original = (Fn)slot;
  MemoryBarrier();
  const void* to = (const void*)kEntries[h];
  if (!write_jumps(&host, &to, 1)) return (*why = "the module's code could not be made writable"), 0;
  return 1;
}
// FNV-1a 64 over n guest words at base + a as stored (big-endian), each lis/addis (opcode 15) with its immediate
// masked: the clone engine's code_sig (hodai_engine.cpp) and enemyclone's signatures
static uint64_t code_sig(const uint8_t* base, uint32_t a, uint32_t n) {
  uint64_t h = 0xCBF29CE484222325ull;
  for (uint32_t i = 0; i < n; i++) {
    const uint8_t* p = base + a + 4 * i;
    uint32_t w = (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
    if ((w >> 26) == 15) w &= 0xFFFF0000u;
    for (int b = 24; b >= 0; b -= 8) h = (h ^ ((w >> b) & 0xFF)) * 1099511628211ull;
  }
  return h;
}

// ---- the self-check: a synthetic function (ctx[0] += 1, with a game-like prologue) hooked by three handlers
static char g_st_log[16];
static int g_st_n;
static bool g_st_consume;
static void st_mark(char c) {
  if (g_st_n < 15) g_st_log[g_st_n++] = c;
}
static void st_a(const Next& next, void* c, uint8_t* b) {   // before
  st_mark('A');
  next(c, b);
}
static void st_c(const Next& next, void* c, uint8_t* b) {   // consumes when asked
  st_mark('C');
  if (!g_st_consume) next(c, b);
}
static void st_b(const Next& next, void* c, uint8_t* b) {   // after
  next(c, b);
  st_mark('B');
}
static bool add_handler(HookRt& r, Handler fn, int order);
static bool self_check(char* why, size_t wn) {
  static const uint8_t kFn[] = {
      0x56,                    // push rsi
      0x57,                    // push rdi
      0x48, 0x83, 0xEC, 0x28,  // sub rsp, 0x28
      0x48, 0x89, 0xD6,        // mov rsi, rdx
      0x48, 0x89, 0xCF,        // mov rdi, rcx
      0x8B, 0x81, 0, 0, 0, 0,  // mov eax, [rcx+0] (disp32: runs from byte 12 to 17, so the trampoline takes 18)
      0x83, 0xC0, 0x01,        // add eax, 1
      0x89, 0x01,              // mov [rcx], eax
      0x48, 0x83, 0xC4, 0x28,  // add rsp, 0x28
      0x5F,                    // pop rdi
      0x5E,                    // pop rsi
      0xC3,                    // ret
  };
  auto fail = [&](const char* w) {
    snprintf(why, wn, "%s", w);
    return false;
  };
  uint8_t* fn = exec_alloc(64);
  uint8_t* fn2 = exec_alloc(64);   // (the late round's function)
  if (!fn || !fn2) return fail("no executable memory");
  memcpy(fn, kFn, sizeof kFn);
  memcpy(fn2, kFn, sizeof kFn);
  if (prologue_len(fn, sizeof kFn) != 18) return fail("the decoder misread the test prologue");
  // decoder vectors: forms the game's prologues use, and forms that must be refused
  struct V {
    uint8_t b[12];
    int len;
  };
  static const V kVec[] = {
      {{0x41, 0x57}, 2},                                    // push r15
      {{0x48, 0x81, 0xEC, 0x48, 0x01, 0, 0}, 7},            // sub rsp, 0x148
      {{0x48, 0x8B, 0x89, 0x00, 0x01, 0, 0}, 7},            // mov rcx, [rcx+0x100]
      {{0x0F, 0x29, 0x74, 0x24, 0x30}, 5},                  // movaps [rsp+0x30], xmm6
      {{0x48, 0xC7, 0x41, 0x58, 0, 0, 0x92, 0x82}, 8},      // mov qword [rcx+0x58], imm32
      {{0xBB, 0x00, 0x1B, 0x37, 0x82}, 5},                  // mov ebx, imm32
      {{0x4C, 0x8D, 0x04, 0x10}, 4},                        // lea r8, [rax+rdx]
      {{0x45, 0x31, 0xC9}, 3},                              // xor r9d, r9d
      {{0x0F, 0x1F, 0x44, 0x00, 0x00}, 5},                  // nop dword [rax+rax]
      {{0x48, 0x8B, 0x05, 0, 0, 0, 0}, 0},                  // mov rax, [rip+x]: refused
      {{0xE8, 0, 0, 0, 0}, 0},                              // call: refused
      {{0xEB, 0x00}, 0},                                    // jmp: refused
      {{0x8B, 0x04, 0x25, 0, 0, 0, 0}, 0},                  // mov eax, [abs]: refused
      {{0xF3, 0x0F, 0x6F, 0x00}, 0},                        // movdqu: refused (other prefix)
      {{0x66, 0x48, 0x81, 0xC1, 1, 0, 0, 0}, 8},            // add rcx, imm32 (REX.W wins over 66)
      {{0x66, 0x81, 0xC1, 1, 0}, 5},                        // add cx, imm16
      {{0x41, 0x0F, 0xC8}, 3},                              // bswap r8d
      {{0x3D, 0, 0, 0, 0xE0}, 5},                           // cmp eax, 0xE0000000
  };
  for (const V& v : kVec)
    if (insn_len(v.b) != v.len) return fail("a decoder test vector failed");
  if (g_nhooks >= kMaxHooks) return fail("no hook slot");
  int h = g_nhooks;   // (the slot is used for the test, then given back)
  HookRt& r = g_hooks[h];
  r = HookRt{};
  r.original = make_trampoline(fn, 18);
  if (!r.original || memcmp((const void*)r.original, kFn, 18)) return fail("the trampoline is not the function's bytes");
  add_handler(r, &st_b, 30);   // (added out of order: the chain must run them by order: A 10, C 20, B 30)
  add_handler(r, &st_a, 10);
  add_handler(r, &st_c, 20);
  abs_jmp(fn, (const void*)kEntries[h]);   // (scratch memory: still writable)
  if (!exec_seal()) return fail("the executable memory could not be sealed");
  uint32_t ctx[4] = {41, 0, 0, 0};
  g_st_n = 0;
  ((Fn)fn)(ctx, nullptr);
  bool pass = ctx[0] == 42 && g_st_n == 3 && !memcmp(g_st_log, "ACB", 3);
  g_st_consume = true;
  g_st_n = 0;
  ((Fn)fn)(ctx, nullptr);
  bool consume = ctx[0] == 42 && g_st_n == 2 && !memcmp(g_st_log, "AC", 2);   // (B, after the consumer, never runs)
  g_hooks[h] = HookRt{};
  if (!pass) return fail("the chain did not run before, the game's function, after");
  if (!consume) return fail("a consuming handler did not stop the chain");
  // the late round (late_patch, after the block is sealed, as a module's function after boot): hook, keep (the jump
  // already there: no nested trampoline, one call still adds exactly 1), bytes restored and hooked again
  uint8_t* lb = late_block();
  if (!lb) return fail("no executable memory for late hooks");
  uint8_t* slot = lb + kMaxLate * kLateSlot;
  g_st_consume = false;
  add_handler(r, &st_b, 30);
  add_handler(r, &st_a, 10);
  const char* lw = "";
  auto late_call = [&](uint32_t want) {
    g_st_n = 0;
    ((Fn)fn2)(ctx, nullptr);
    return ctx[0] == want && g_st_n == 2 && !memcmp(g_st_log, "AB", 2);
  };
  int p1 = late_patch(h, fn2, sizeof kFn, slot, &lw);
  bool l1 = p1 == 1 && late_call(43);
  int p2 = l1 ? late_patch(h, fn2, sizeof kFn, slot, &lw) : 0;
  bool l2 = p2 == 2 && late_call(44);
  bool restored = l2 && patch_bytes(fn2, kFn, 14);
  int p3 = restored ? late_patch(h, fn2, sizeof kFn, slot, &lw) : 0;
  bool l3 = p3 == 1 && late_call(45);
  g_hooks[h] = HookRt{};
  uint8_t cc[kLateSlot];
  memset(cc, 0xCC, sizeof cc);
  patch_bytes(slot, cc, sizeof cc);
  if (!l1) return fail(p1 == 1 ? "a late hook did not run its chain and the function" : "a late hook was refused");
  if (!l2) return fail(p2 == 2 ? "a kept late hook did not run the function once" : "a late hook already in was not kept");
  if (!l3) return fail("a late hook did not go in again on restored bytes");
  return true;
}

// ---- services for the features' handlers (given by the includer at boot: hodproxy.cpp's guest calls)
// One byte of a call_ex frame: at the frame's sp + off (4..0xFF)
struct FrameByte {
  uint8_t off, value;
};
struct Services {
  // a game function by its guest address, called with the game's convention on the handler's own thread and context
  // (r3.. = args, at most 8; f1 = *f1_in when given; a frame below the guest r1): true when it ran; *r3 gets its r3,
  // *f1_out its f1 (a float result)
  bool (*call)(void* ctx, uint8_t* base, uint32_t guest, const uint64_t* args, int n, uint64_t* r3, const double* f1_in,
               double* f1_out);
  // `bytes` of the game's own heap: the guest address, 0 (none now: ask again later) or kRefused (never: the
  // allocator gave memory that can't be used)
  uint32_t (*alloc)(void* ctx, uint8_t* base, uint32_t bytes);
  // call with f2 too and bytes in the caller's frame: the callee's stack arguments (the frame's sp+4..+0xFF read as 0,
  // then each FrameByte written; a callee reads its caller's sp + k at its own r1 + frame size + k). Null in hosts
  // that don't give it: call_ex answers false
  bool (*call_ex)(void* ctx, uint8_t* base, uint32_t guest, const uint64_t* args, int n, uint64_t* r3,
                  const double* f1_in, const double* f2_in, const FrameByte* frame, int nframe);
  // whether a guest address is a function this host can call. Null: runs() asks the address range of the game's modules
  bool (*runs)(uint32_t guest);
};
constexpr uint32_t kRefused = 0xFFFFFFFFu;
static Services g_svc;
// Whether guest (a vtable's word, a function pointer) is a game function call() can run. A host that places modules
// anywhere (OpenHoD) answers by its function table; the proxy by the one range its modules lie in
static bool runs(uint32_t guest) { return g_svc.runs ? g_svc.runs(guest) : guest >= 0x82000000u && guest < 0x90000000u; }
static bool call(void* ctx, uint8_t* base, uint32_t guest, const uint64_t* args, int n, uint64_t* r3 = nullptr,
                 const double* f1_in = nullptr, double* f1_out = nullptr) {
  return g_svc.call && g_svc.call(ctx, base, guest, args, n, r3, f1_in, f1_out);
}
static bool call_ex(void* ctx, uint8_t* base, uint32_t guest, const uint64_t* args, int n, uint64_t* r3,
                    const double* f1_in, const double* f2_in, const FrameByte* frame, int nframe) {
  return g_svc.call_ex && g_svc.call_ex(ctx, base, guest, args, n, r3, f1_in, f2_in, frame, nframe);
}
// A feature's own block of guest memory (state the game's code reads, or that must sit in guest space): made on the
// game's heap at the first ask (from a handler, on a game thread: the heap exists by then), zeroed, kept for the whole
// game session; up to 64 KB per feature, its size fixed by the first ask that made it (ask with the same size each time). `id` must
// be the feature's static id string (it is kept). The guest address, or 0 (not made: no heap yet, or another thread is making
// it right now, or it was refused). No lock: a slot is claimed by compare-and-swap on its id, its state too, so two
// threads asking at once get one block, and a handler re-entered on the same thread gets 0, never a deadlock. (It
// calls the game's allocator: never ask from a handler on a function the allocator itself runs.)
struct Block {
  const char* volatile id;   // the feature's static id string (claimed once, never changed)
  volatile LONG state;       // 0 none, 1 being made, 2 made, 3 refused
  uint32_t addr, size;       // (written before state becomes 2; read after state is read as 2)
};
static Block g_blocks[kMaxFeatures];
static uint32_t block(const char* id, uint32_t bytes, void* ctx, uint8_t* base) {
  if (!id || !bytes || bytes > 0x10000) return 0;
  Block* b = nullptr;
  for (int i = 0; i < kMaxFeatures && !b; i++) {
    auto* slot = (void* volatile*)&g_blocks[i].id;
    const char* cur = (const char*)InterlockedCompareExchangePointer(slot, nullptr, nullptr);   // (an ordered read)
    if (!cur) cur = (const char*)InterlockedCompareExchangePointer(slot, (void*)id, nullptr);   // (claim it if free)
    if (!cur || cur == id || !strcmp(cur, id)) b = &g_blocks[i];   // (claimed now, or already this feature's)
  }
  if (!b) return 0;   // (every slot taken by other features)
  LONG st = InterlockedCompareExchange(&b->state, 0, 0);   // (an ordered read)
  if (st == 2) return b->size >= bytes ? b->addr : 0;
  if (st != 0 || InterlockedCompareExchange(&b->state, 1, 0) != 0) return 0;   // (being made, or refused)
  uint32_t a = g_svc.alloc ? g_svc.alloc(ctx, base, bytes) : 0;
  if (a == kRefused) {
    InterlockedExchange(&b->state, 3);
    logf("features: %s's guest memory was refused (the game's allocator gave memory that can't be used)", id);
    return 0;
  }
  if (!a) {
    InterlockedExchange(&b->state, 0);   // (no heap yet: asked again later)
    return 0;
  }
  memset(base + a, 0, bytes);
  b->addr = a;
  b->size = bytes;
  InterlockedExchange(&b->state, 2);
  logf("features: %s has %u bytes of guest memory at %08X", id, (unsigned)bytes, (unsigned)a);
  return a;
}
// Guest memory for one element of a feature's table that grows with the mods (T-recomp-fork-nolimit-script-tables c:
// one vtable copy per enemy or shot declaration), where block()'s one block per feature, fixed at its first size and
// at most 64 KB, would be a count. `bytes` of the game's heap, zeroed, kept for the whole game session (never freed):
// the guest address, 0 (none now: ask again later) or kRefused (never: the allocator gave memory that can't be used).
// The caller keeps the address and asks once per element, under its own lock (no slot here; the same rule as block():
// never from a handler on a function the allocator itself runs).
static uint32_t alloc(uint32_t bytes, void* ctx, uint8_t* base) {
  if (!bytes || !g_svc.alloc) return 0;
  uint32_t a = g_svc.alloc(ctx, base, bytes);
  if (a && a != kRefused) memset(base + a, 0, bytes);
  return a;
}

// ---- thunks: guest addresses that run a feature's host function (for slots of vtables a feature copies, as the
// base clones do): made at boot through the runtime's FunctionDispatcher::AllocateThunk, one per distinct function
struct ThunkSpec {
  const char* feature;
  const char* name;
  Fn fn;
};
using AllocThunkFn = uint32_t (*)(void* disp, Fn fn, uint32_t caller);
constexpr int kMaxThunks = 64;
static struct {
  const ThunkSpec* spec;
  uint32_t guest;
} g_thunks[kMaxThunks];
static int g_nthunks;
// the guest address of a feature's thunk, or 0
static uint32_t thunk(const char* feature, const char* name) {
  if (!feature || !name) return 0;
  for (int i = 0; i < g_nthunks; i++)
    if (!strcmp(g_thunks[i].spec->feature, feature) && !strcmp(g_thunks[i].spec->name, name)) return g_thunks[i].guest;
  return 0;
}

// ---- boot
using GetFn = Fn (*)(void* disp, uint32_t guest);
using PortOf = Fn (*)(uint32_t guest);   // the Extended collision port running at that function, or null

static bool feature_named(const char* id, const std::vector<std::string>& wanted) {
  for (const std::string& w : wanted)
    if (w == id) return true;
  return false;
}
// HOD_FEATURES set, or an implied feature wanted, but the hub never got to boot (the proxy's hook point failed): one line
static void off_if_asked(const char* why, bool implied = false) {   // (an empty HOD_FEATURES counts as not asked, as in boot)
  char v[2];
  if (GetEnvironmentVariableA("HOD_FEATURES", v, sizeof v) || implied) logf("features: off (%s)", why);
}
// The function's fingerprint (0.5.1): the raw FNV-1a 64 of its host code, else the AOB-style one (hubmasks.h: its
// relocatable address fields zeroed, so a build of the same code from another folder matches). False = the code
// itself differs (a game update?): the caller warns and hooks anyway, as the user asked ("do not block the mods").
static bool fingerprint_ok(const uint8_t* host, const Spec& s, const uint8_t* hi) {
  if (host + s.size > hi || !readable(host, s.size)) return false;
  if (collshapes::fnv64(host, s.size) == s.fnv) return true;
  const hubmasks::Entry* e = hubmasks::find(s.guest);
  return e && e->size == s.size && hubmasks::masked_fnv(host, *e) == e->fnv;
}
// a handler into a chain, by order; equal orders keep the order they were added in
static bool add_handler(HookRt& r, Handler fn, int order) {
  for (int k = 0; k < r.n; k++)   // (a handler two features share at one order, as hubcore.h's collision lock: once)
    if (r.chain[k] == fn && r.order[k] == order) return true;
  if (r.n >= kMaxChain) return false;
  int at = r.n;
  while (at > 0 && r.order[at - 1] > order) at--;
  for (int k = r.n; k > at; k--) {
    r.chain[k] = r.chain[k - 1];
    r.order[k] = r.order[k - 1];
  }
  r.chain[at] = fn;
  r.order[at] = order;
  r.n++;
  return true;
}

// ---- late hooks at run time (ModSpec; reserved at the end of boot): a feature's handler on the game's module load asks
// late_for(file) and late_registered before the load, and late_install after it, for each slot the load registered
constexpr int kMaxLateRows = 4;
struct LateRt {
  const ModSpec* rows[kMaxLateRows];   // (the rows on its function; rows[0] gives the module and the guest check)
  int nrows;
  int h;                 // its g_hooks slot
  uint8_t* tramp;        // its trampoline slot in g_late_exec
  uint8_t* logged;       // the host its "hooked in" line was written for
  bool warned;           // a refusal line written (once)
};
static LateRt g_late[kMaxLate];
static int g_nlate;                           // (fixed at boot, before any guest thread)
static GetFn g_late_get;
static void* g_late_disp;
static SRWLOCK g_late_lock = SRWLOCK_INIT;   // (every install; static init only: no dynamic init in DllMain)
// The late slots whose module is that guest file (a file name, any case): up to max into out; their count
static int late_for(const char* file, int* out, int max) {
  int n = 0;
  if (!file) return 0;
  for (int k = 0; k < g_nlate && n < max; k++)
    if (!_stricmp(g_late[k].rows[0]->module, file)) out[n++] = k;
  return n;
}
// The runtime answers a host function for the slot's guest now (its module is registered)
static bool late_registered(int k) {
  return k >= 0 && k < g_nlate && g_late_get && g_late_get(g_late_disp, g_late[k].rows[0]->guest) != nullptr;
}
// Hook the slot's function, right after the module load that registered it (the caller's rule: only a slot that was
// not registered before that load, so no thread runs it yet; one that was is never patched live). base: guest memory
static void late_install(int k, uint8_t* base) {
  if (k < 0 || k >= g_nlate || !g_late_get) return;
  AcquireSRWLockExclusive(&g_late_lock);
  LateRt& L = g_late[k];
  const ModSpec& s = *L.rows[0];
  uint8_t* host = (uint8_t*)g_late_get(g_late_disp, s.guest);
  char why[160] = "";
  int got = 0;
  if (!host) {
    ReleaseSRWLockExclusive(&g_late_lock);
    return;
  }
  if (s.gwords && (!base || !readable(base + s.guest, 4 * (size_t)s.gwords) || code_sig(base, s.guest, s.gwords) != s.gsig)) {
    snprintf(why, sizeof why, "sub_%08X in %s is not the code it was made for", (unsigned)s.guest, s.module);
  } else {
#if defined(_WIN32)
    DWORD64 ib = 0;
    PRUNTIME_FUNCTION rf = RtlLookupFunctionEntry((DWORD64)host, &ib, nullptr);
    if (!rf || ib + rf->BeginAddress != (DWORD64)host || rf->EndAddress <= rf->BeginAddress) {
      snprintf(why, sizeof why, "sub_%08X's host function has no unwind entry of its own", (unsigned)s.guest);
    } else {
      uint32_t size = rf->EndAddress - rf->BeginAddress;
      const char* w = "";
      if (!readable(host, size)) w = "its host function can't be read";
      else got = late_patch(L.h, host, size, L.tramp, &w);
      if (!got) snprintf(why, sizeof why, "sub_%08X: %s", (unsigned)s.guest, w);
    }
#else   // (OpenHoD, which patches no code)
    snprintf(why, sizeof why, "sub_%08X: no code is patched here", (unsigned)s.guest);
#endif
  }
  for (int j = 0; j < L.nrows; j++) {
    const ModSpec& q = *L.rows[j];
    if (!got && !L.warned)
      logf("features: warning: %s: %s not hooked (%s): the game's own code runs", q.feature, q.name ? q.name : "?", why);
    else if (got && L.logged != host)
      logf("features: %s: %s hooked in %s (sub_%08X)", q.feature, q.name ? q.name : "?", q.module, (unsigned)q.guest);
  }
  if (!got) L.warned = true;
  else L.logged = host;
  ReleaseSRWLockExclusive(&g_late_lock);
}

// specs: the features' hooks (features.h's kSpecs); svc: the services handlers may use; thunks: the features'
// thunks (features.h's kThunks), made with alloc_thunk (the runtime's AllocateThunk)
// implied: feature ids that run without HOD_FEATURES naming them (comma separated, or null): the proxy's own need, such
// as the collision guard whenever it registered a game mod's module (hodproxy.cpp).
// mods: the features' module functions (features.h's kModSpecs): a hook slot and a trampoline slot reserved for each
// row of a feature (and part) still on, at the end (after the exe's trampolines and jumps); installed by late_install
static void boot(GetFn get, void* disp, PortOf port_of, const Spec* specs, int nspecs, Services svc,
                 const ThunkSpec* thunks, int nthunks, AllocThunkFn alloc_thunk, const char* implied = nullptr,
                 const ModSpec* mods = nullptr, int nmods = 0) {
  std::vector<char> env(4096);
  DWORD n = GetEnvironmentVariableA("HOD_FEATURES", env.data(), (DWORD)env.size());
  if (!n && !implied) return;   // (not asked for: nothing runs, nothing is logged)
  if (n >= env.size()) {   // (the named features off; an implied one still runs)
    logf("features: the features named in HOD_FEATURES are off (HOD_FEATURES is too long)");
    if (!implied) return;
    n = 0;
  }
  if (!n) env[0] = 0;
  g_svc = svc;
  std::vector<std::string> wanted;
  for (const char* p = implied ? implied : ""; *p;) {
    const char* e = strchr(p, ',');
    std::string id(p, e ? e - p : strlen(p));
    if (!id.empty()) wanted.push_back(id);
    p = e ? e + 1 : p + strlen(p);
  }
  for (const char* p = env.data(); *p;) {
    const char* e = strchr(p, ',');
    std::string id(p, e ? e - p : strlen(p));
    while (!id.empty() && (id.back() == ' ' || id.back() == '\t')) id.pop_back();
    while (!id.empty() && (id[0] == ' ' || id[0] == '\t')) id.erase(0, 1);
#ifdef HOD_FORK_HOST
    if (!id.empty() && fork_in_source(id.c_str())) id.clear();   // (OpenHoD runs it in its own code: nothing here)
#endif
    if (!id.empty() && id != "pad-message-box" && id != "stage-list-99") wanted.push_back(id);   // (host-side, no
    p = e ? e + 1 : p + strlen(p);   // hook here: padbox.h and stagelist.h, run by hodproxy.cpp)
  }
  if (wanted.empty()) return;   // (only host-side features asked for: the hub has nothing to run, nothing is logged)
  std::vector<wchar_t> data(32768);
  DWORD dn = GetEnvironmentVariableW(L"HOD_FEATURE_DATA", data.data(), (DWORD)data.size());
  if (dn && dn < data.size()) {
    while (dn > 3 && (data[dn - 1] == L'\\' || data[dn - 1] == L'/')) data[--dn] = 0;
    g_data = new wchar_t[dn + 1];
    wcscpy_s(g_data, dn + 1, data.data());
  }
  for (const std::string& w : wanted) {
    bool known = false;
    for (int i = 0; i < nspecs; i++) known = known || (specs[i].feature && w == specs[i].feature);
    for (int i = 0; i < nthunks; i++) known = known || (thunks[i].feature && w == thunks[i].feature);
    if (!known) logf("features: %s off (no such feature in this proxy build)", w.c_str());
  }
  static char why[256];
#ifndef HOD_FORK_HOST   // (the fork patches no code: its source hooks are checked by its own offline tests)
  if (!self_check(why, sizeof why)) return logf("features: off (self-check failed: %s)", why);
#endif
  DWORD old;
  // (every way out from here: no hook left, the block executable again)
  auto off = [&](const char* fmt, auto... a) {
    g_nhooks = 0;
    g_nthunks = 0;
    if (g_exec) VirtualProtect(g_exec, g_exec_size, PAGE_EXECUTE_READ, &old);
    std::string m = std::string("features: off (") + fmt + ")";
    logf(m.c_str(), a...);
  };
#ifndef HOD_FORK_HOST
  if (!VirtualProtect(g_exec, g_exec_size, PAGE_READWRITE, &old)) return logf("features: off (executable memory)");
#endif

#ifndef HOD_FORK_HOST
  HMODULE exe = GetModuleHandleW(nullptr);
  auto* nt = (IMAGE_NT_HEADERS*)((BYTE*)exe + ((IMAGE_DOS_HEADER*)exe)->e_lfanew);
  uint8_t *lo = (uint8_t*)exe, *hi = lo + nt->OptionalHeader.SizeOfImage;
#endif
  // 1. which named features have all their hooks valid here
  struct Feat {
    const char* id;
    bool ok;
    char why[160];
  };
  std::vector<Feat> feats;
  for (int i = 0; i < nspecs; i++) {
    if (!specs[i].feature || !feature_named(specs[i].feature, wanted)) continue;
    bool seen = false;
    for (auto& f : feats) seen = seen || !strcmp(f.id, specs[i].feature);
    if (!seen) feats.push_back({specs[i].feature, true, ""});
  }
  for (int i = 0; i < nthunks; i++) {   // (a feature may have thunks and no hooks)
    if (!thunks[i].feature || !feature_named(thunks[i].feature, wanted)) continue;
    bool seen = false;
    for (auto& f : feats) seen = seen || !strcmp(f.id, thunks[i].feature);
    if (!seen) feats.push_back({thunks[i].feature, true, ""});
  }
  if (feats.size() > (size_t)kMaxFeatures) return off("more than %d features named", kMaxFeatures);
  std::vector<uint32_t> checked, differ;   // (distinct functions whose fingerprint was compared, and those that
  //  differ: one summary line below)
  auto add_once = [](std::vector<uint32_t>& v, uint32_t g) {   // (true: the chain's test goes on)
    if (std::find(v.begin(), v.end(), g) == v.end()) v.push_back(g);
    return true;
  };
  for (auto& f : feats) {
    for (int i = 0; i < nspecs && f.ok; i++) {
      const Spec& s = specs[i];
      if (!s.feature || strcmp(s.feature, f.id)) continue;
      for (int j = 0; j < i; j++)
        if (specs[j].feature && !strcmp(specs[j].feature, f.id) && specs[j].guest == s.guest && specs[j].fn == s.fn) {   // (a table slip)
          snprintf(f.why, sizeof f.why, "it lists the same handler on sub_%08X twice", (unsigned)s.guest);
          f.ok = false;
        }
      uint8_t* host = (uint8_t*)get(disp, s.guest);
      char hw[160] = "";   // (why this hook can't be installed here: its part off, or else its feature)
      if (!f.ok || !part_on(f.id, s.part)) {
      } else if (!s.fn) {
        snprintf(f.why, sizeof f.why, "its hook on sub_%08X has no handler", (unsigned)s.guest);
        f.ok = false;
#ifdef HOD_FORK_HOST
      } else if (!fork_hook(s.guest)) {
        snprintf(hw, sizeof hw, "sub_%08X has no source hook in this OpenHoD build", (unsigned)s.guest);
      } else if (!host) {
        snprintf(hw, sizeof hw, "sub_%08X is not a function of the game here", (unsigned)s.guest);
      }
      (void)add_once;
#else
      } else if (!host || host < lo || host + 32 > hi || !readable(host, 32)) {   // (only what can't be hooked at all; the
        // prologue decoder reads up to ~25 bytes)
        snprintf(hw, sizeof hw, "sub_%08X is not a function of the exe here", (unsigned)s.guest);
      } else if (port_of && port_of(s.guest)) {
        // (Extended collision runs this function: it checked the bytes itself; the chain ends in its port)
      } else if (!prologue_len(host, (std::min)(s.size, (uint32_t)(hi - host)))) {
        snprintf(hw, sizeof hw, "sub_%08X starts with an instruction the hub does not move", (unsigned)s.guest);
      } else if (add_once(checked, s.guest) && !fingerprint_ok(host, s, hi)) {   // (counted, never blocks: the game's
        // own code decides the warnings, at the first chain call: guest_check)
        add_once(differ, s.guest);
      }
#endif
      if (!hw[0]) continue;
      if (s.part && g_nparts_off < kMaxPartsOff) {   // (only that part's hooks left out; a warning the loader shows)
        g_parts_off[g_nparts_off++] = {f.id, s.part};
        logf("features: warning: %s: part %s off (%s): its hooks are left out, the rest of %s runs", f.id, s.part, hw, f.id);
      } else {
        snprintf(f.why, sizeof f.why, "%s", hw);
        f.ok = false;
      }
    }
  }
  if (!differ.empty())   // (one info line, no warning: PLAYER_LOG_2026-12-02.md 1.7)
    logf("features: %d of %d checked game functions are compiled differently from the tools' reference build of "
         "HarmonyRecomp v0.6.0 (normal for HarmonyRecomp's Setup, which compiles the game on each PC): hooked anyway; the game's "
         "own code is checked at its first call", (int)differ.size(), (int)checked.size());
  // 1b. the thunks of the features still on (each a distinct host function: the runtime keeps one thunk per function)
  for (auto& f : feats) {
    if (!f.ok) continue;
    int first = g_nthunks;
    for (int i = 0; i < nthunks && f.ok; i++) {
      const ThunkSpec& t = thunks[i];
      if (!t.feature || strcmp(t.feature, f.id)) continue;
      bool dup = !t.fn || !t.name;
      for (int k = 0; k < g_nthunks; k++)   // (a function a made thunk has, or a name the feature already used)
        dup = dup || g_thunks[k].spec->fn == t.fn || (!strcmp(g_thunks[k].spec->feature, f.id) && !strcmp(g_thunks[k].spec->name, t.name));
      uint32_t g = (!dup && alloc_thunk && g_nthunks < kMaxThunks) ? alloc_thunk(disp, t.fn, 0) : 0;
      for (int k = 0; k < g_nthunks; k++) dup = dup || g_thunks[k].guest == g;
      // (a guest address the game can reach: nonzero, 4-aligned, new, and the dispatcher answers it with ours)
      if (dup || !g || (g & 3) || get(disp, g) != t.fn) {
        snprintf(f.why, sizeof f.why, "its thunk %s could not be made (%08X)", t.name ? t.name : "(no name)", (unsigned)g);
        f.ok = false;
      } else {
        g_thunks[g_nthunks].spec = &t;
        g_thunks[g_nthunks].guest = g;
        g_nthunks++;
      }
    }
    if (!f.ok) g_nthunks = first;   // (a refused feature's thunks are not handed out)
  }
  for (auto& f : feats)   // (written now: a whole-hub off below must not hide why a feature was refused)
    if (!f.ok) logf("features: %s off (%s)", f.id, f.why);
  // 2. the hooks of the features left (in the table's order), their chains sorted by order; a hook whose `when` says
  // false is left out (asked once, here: g_data is set, so it may read its feature's data)
  std::vector<char> skip(nspecs, 0);
  for (int i = 0; i < nspecs; i++) {
    const Spec& s = specs[i];
    Feat* f = nullptr;
    for (auto& x : feats)
      if (s.feature && !strcmp(x.id, s.feature)) f = &x;
    if (!f || !f->ok) continue;
    if (!part_on(s.feature, s.part)) {   // (a part turned off in 1: every hook of it left out, the ones before too)
      skip[i] = 1;
      continue;
    }
    if (s.when && !s.when()) {
      skip[i] = 1;
      continue;
    }
    int h = 0;
    while (h < g_nhooks && g_hooks[h].guest != s.guest) h++;
    if (h == g_nhooks) {
      if (g_nhooks >= kMaxHooks) return off("more than %d hooked functions", kMaxHooks);
      uint8_t* host = (uint8_t*)get(disp, s.guest);
      for (int k = 0; k < g_nhooks; k++)   // (two guest addresses on one host function: one entry, two chains)
        if (g_hooks[k].host == host) return off("sub_%08X and sub_%08X are one host function", (unsigned)g_hooks[k].guest, (unsigned)s.guest);
      g_hooks[h] = HookRt{};
      g_hooks[h].guest = s.guest;
      g_hooks[h].host = host;
      g_hooks[h].size = s.size;
      g_nhooks++;
    }
    if (!add_handler(g_hooks[h], s.fn, s.order)) return off("more than %d handlers on sub_%08X", kMaxChain, (unsigned)s.guest);
  }
  bool any_on = false;
  for (auto& f : feats) any_on = any_on || f.ok;
  if (!any_on) return off("no feature asked for can run here");
  // 3. the originals (trampoline, or the collision port), then all entry jumps at once
  std::vector<uint8_t*> at;
  std::vector<const void*> to;
  for (int h = 0; h < g_nhooks; h++) {
    HookRt& r = g_hooks[h];
#ifdef HOD_FORK_HOST
    const ForkHook* fh = fork_hook(r.guest);
    r.original = fh ? fh->original : nullptr;
    if (!r.original) return off("no source hook for sub_%08X", (unsigned)r.guest);
    continue;
#endif
    Fn port = port_of ? port_of(r.guest) : nullptr;
    if (port) {
      r.original = port;
    } else {
      int len = prologue_len(r.host, r.size);
      r.original = len ? make_trampoline(r.host, len) : nullptr;
    }
    if (!r.original) return off("no trampoline for sub_%08X", (unsigned)r.guest);
    at.push_back(r.host);
    to.push_back((const void*)kEntries[h]);
  }
#ifdef HOD_FORK_HOST
  for (int h = 0; h < g_nhooks; h++) fork_hook(g_hooks[h].guest)->slot->store(h, std::memory_order_release);   // (armed:
  //  each chain is complete; a game thread already in the function finishes it unhooked)
#else
  if (!exec_seal()) return off("the trampolines could not be sealed");
  if (!at.empty() && !write_jumps(at.data(), to.data(), (int)at.size())) return off("the game's code could not be made writable");
#endif
  std::string list;
  for (auto& f : feats) {
    if (!f.ok) continue;
    int hooks = 0, th = 0;
    for (int i = 0; i < nspecs; i++) hooks += specs[i].feature && !strcmp(specs[i].feature, f.id) && !skip[i];
    for (int i = 0; i < g_nthunks; i++) th += !strcmp(g_thunks[i].spec->feature, f.id);
    char one[128];
    snprintf(one, sizeof one, "%s%s: %d hook%s%s", list.empty() ? "" : ", ", f.id, hooks, hooks == 1 ? "" : "s",
             th ? (th == 1 ? ", 1 thunk" : (", " + std::to_string(th) + " thunks").c_str()) : "");
    list += one;
  }
  int ports = 0;
  for (int h = 0; h < g_nhooks; h++) ports += port_of && port_of(g_hooks[h].guest);
#ifdef HOD_FORK_HOST
  logf("features: on (%s; %d hooked function%s, %d ending in an Extended collision port; source hooks)",
       list.c_str(), g_nhooks, g_nhooks == 1 ? "" : "s", ports);
#else
  logf("features: on (%s; %d hooked function%s, %d ending in an Extended collision port; self-check passed)",
       list.c_str(), g_nhooks, g_nhooks == 1 ? "" : "s", ports);
#endif
  // (the guest check's pairs: every installed hook's feature and function; armed last, the jumps are in)
  g_gpairs = new GuestPair[nspecs];
  g_ngpairs = 0;
  for (int i = 0; i < nspecs; i++) {
    const Spec& s = specs[i];
    bool on = false;
    for (auto& f : feats) on = on || (f.ok && s.feature && !strcmp(f.id, s.feature));
    if (on && !skip[i]) g_gpairs[g_ngpairs++] = {s.feature, s.guest};
  }
  if (g_ngpairs) InterlockedExchange(&g_gstate, 1);
  for (auto& f : feats) {   // (one line per feature naming its installed rows, so a test can tell them apart)
    if (!f.ok) continue;
    std::string rows;
    for (int i = 0; i < nspecs; i++) {
      if (!specs[i].feature || strcmp(specs[i].feature, f.id) || skip[i]) continue;
      char one[96];
      snprintf(one, sizeof one, "%s%s %08X", rows.empty() ? "" : ", ", specs[i].name ? specs[i].name : "?", (unsigned)specs[i].guest);
      rows += one;
    }
    if (!rows.empty()) logf("features: rows of %s: %s", f.id, rows.c_str());
  }
  // 4. the late hooks' slots (after 3: that loop never sees a slot without a host; never in g_gpairs, the exe's guest
  // check: late_install checks each module function's own guest code)
  g_late_get = get;
  g_late_disp = disp;
  for (auto& f : feats) {
    if (!f.ok) continue;
    std::string rows;
    for (int i = 0; i < nmods; i++) {
      const ModSpec& m = mods[i];
      if (!m.feature || strcmp(m.feature, f.id) || !part_on(m.feature, m.part)) continue;
      const char* refuse = nullptr;
      int k = 0;
      while (k < g_nlate && g_late[k].rows[0]->guest != m.guest) k++;
      bool exe_slot = false;
      for (int h = 0; h < g_nhooks && k == g_nlate; h++) exe_slot = exe_slot || g_hooks[h].guest == m.guest;
#ifdef HOD_FORK_HOST
      if (m.fn) refuse = "a game module's own functions are not hooked in OpenHoD yet";
      else
#endif
      if (!m.fn || !m.module || !m.name) refuse = "its row has no handler, module or name";
      else if (exe_slot) refuse = "its function is hooked as an exe function too";
      else if (k < g_nlate && _stricmp(g_late[k].rows[0]->module, m.module)) refuse = "another row names its function in another module";
      else if (k < g_nlate && g_late[k].nrows >= kMaxLateRows) refuse = "too many rows on its function";
      else if (k == g_nlate && (g_nlate >= kMaxLate || g_nhooks >= kMaxHooks || !late_block())) refuse = "no hook slot left";
      if (!refuse && k == g_nlate) {
        int h = g_nhooks++;
        g_hooks[h] = HookRt{};
        g_hooks[h].guest = m.guest;   // (host null until late_install)
        g_late[k] = LateRt{};
        g_late[k].h = h;
        g_late[k].tramp = g_late_exec + k * kLateSlot;
        g_nlate++;
      }
      if (!refuse && !add_handler(g_hooks[g_late[k].h], m.fn, m.order)) refuse = "too many handlers on its function";
      if (refuse) {
        logf("features: warning: %s: %s not hooked (%s): the game's own code runs", f.id, m.name ? m.name : "?", refuse);
        continue;
      }
      LateRt& L = g_late[k];
      bool have = false;
      for (int j = 0; j < L.nrows; j++) have = have || L.rows[j] == &m;
      if (!have) L.rows[L.nrows++] = &m;
      char one[128];
      snprintf(one, sizeof one, "%s%s %s %08X", rows.empty() ? "" : ", ", m.name, m.module, (unsigned)m.guest);
      rows += one;
    }
    if (!rows.empty()) logf("features: rows of %s (module functions, hooked when their module loads): %s", f.id, rows.c_str());
  }
}

}  // namespace hub
