// The runner of the copy-port fuzzer (port_fuzz.py builds it; see there for what is compared and what is faked).
//   port_fuzz IMAGE ITERATIONS SEED [sub_X ...] [-v] [-ms N]     every case, or the named ones
//   IMAGE: the game's decoded program (0x82000000), or "-" (random words there too)
#include "port_fuzz.h"

#include <algorithm>
#include <atomic>
#include <set>
#include <string>
#include <unordered_map>
#include <thread>

#include "../../chars/current.h"
#include "../../items/packrows.h"

namespace pf {
std::jmp_buf g_out;
int g_steps = 0;
bool g_original = false;
bool g_ext = false;
bool g_quiet = false;  // callees leave the memory alone (a port that makes other calls on purpose: their work would differ)
u64 g_state = 0;
unsigned g_ms = 5000;
unsigned char g_cov[1 << 16];
void ResetHost();  // fakes: the host state the helpers keep, back to "no mods"

namespace {
constexpr u32 kImage = 0x82000000, kArena = 0x40000000, kArenaBytes = 0x10000, kStack = 0x7F010000,
              kTable = 0x40100000, kSp = kStack - 0x1000, kHandle = 0x30005;
constexpr u32 kDataFrom = 0x82880000;  // the program's data from here on is state: its zero words are made up too
constexpr unsigned kMaxCalls = 600;
constexpr unsigned kLeast = 300;  // runs, however busy the PC is

std::vector<u8> g_image;
u64 g_seed = 0;
const Case* g_case = nullptr;
bool g_data_random = false, g_official = true;

struct Rng {
  u64 s;
  u64 Next() {
    u64 z = (s += 0x9E3779B97F4A7C15ull);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
  }
  u32 Below(u32 n) { return u32(Next() >> 32) % n; }
};

const u32 kKnown[] = {0x82933588, 0x829345A0, 0x82933588 + 60, 0x8291D968};
const u32 kTypes[] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};

u32 Small(Rng& r) {
  switch (r.Below(4)) {
    case 0: return g_case->dict_size ? u32(g_case->dict[r.Below(g_case->dict_size)] + i32(r.Below(3)) - 1) : r.Below(4);
    case 1: return kTypes[r.Below(17)] + r.Below(3) - 1;
    case 2: return r.Below(18);
    default: return r.Below(8332);
  }
}
u32 Pointer(Rng& r) { return r.Below(8) ? kArena + (r.Below(kArenaBytes) & ~15u) : kKnown[r.Below(4)]; }
u32 AnyWord(Rng& r) {
  const u32 k = r.Below(100);
  if (k < 40) return Small(r);
  if (k < 65) return Pointer(r);
  if (k < 75) return 0;
  if (k < 80) return 0xFFFFFFFFu;
  if (k < 93) {  // four bytes
    u32 w = 0;
    for (int i = 0; i < 4; ++i) w = w << 8 | (r.Below(3) ? r.Below(18) : Small(r) & 0xFF);
    return w;
  }
  if (k < 97) {
    const float f = float(i32(r.Below(4001)) - 2000) / 8.f;
    u32 w;
    std::memcpy(&w, &f, 4);
    return w;
  }
  const u32 w = u32(r.Next());
  return w >= 0x10000 && w < 0x1010000 ? w & 0xFFFF : w;  // (extension item ids are the ports' own: a listed difference)
}

u32 Word(Rng& r) {
  const u32 w = AnyWord(r);  // (no NaN but -1: the compiler may quiet a signaling one or not)
  return (w & 0x7F800000) == 0x7F800000 && w != 0xFFFFFFFF ? w & 0xBFFFFFFF : w;
}

struct Side {
  u8* base = nullptr;
  std::vector<u32> pages;   // touched
};
Side g_side[2];
std::vector<u8> g_have[2];  // by page

// Made-up pages: a pool of them, made once for a case (its constants are in them); a page takes one by its address and the seed.
constexpr unsigned kPool = 256;
std::vector<u32> g_pool;
std::vector<u8> g_coin;  // which zero words of the program's data stay zero
void MakePool() {
  Rng r{0x1234567};
  g_pool.resize(kPool * 1024);
  for (u32& w : g_pool) w = __builtin_bswap32(Word(r));
  g_coin.resize(4096);
  for (u8& c : g_coin) c = u8(r.Below(2));
}

void Fill(u32 page, u8* to) {
  Rng r{g_seed * 0x100000001B3ull ^ (u64(page) << 20) ^ 0x5bd1e995};
  u32* w = reinterpret_cast<u32*>(to);
  const u64 off = u64(page) * 4096 - kImage;
  const bool image = page >= (kImage >> 12) && off + 4096 <= g_image.size();
  const u32* const made = &g_pool[r.Below(kPool) * 1024];
  const u32 shift = r.Below(1024), coin = r.Below(3072);
  if (image)
    std::memcpy(to, g_image.data() + off, 4096);
  else
    std::memcpy(to, made + shift, (1024 - shift) * 4), std::memcpy(to + (1024 - shift) * 4, made, shift * 4);
  if (image && g_data_random && u64(page) * 4096 >= kDataFrom)
    for (int i = 0; i < 1024; ++i)
      if (!w[i] && g_coin[coin + i]) w[i] = made[i];
  auto put = [&](u32 a, u32 v) {
    if (a >> 12 == page) w[(a & 0xFFF) / 4] = __builtin_bswap32(v);
  };
  // the character table: the official roster (the wide ids look a run id up in it)
  put(hod::chars::kTableGlobal, kTable);
  put(kTable + hod::chars::kBegin, kTable + 0x1000);
  put(kTable + hod::chars::kEnd, kTable + 0x1000 + 12 * hod::chars::kRecBytes);
  put(kTable + hod::chars::kCapEnd, kTable + 0x1000 + 12 * hod::chars::kRecBytes);
  for (u32 i = 0; i < 12; ++i) put(kTable + 0x1000 + i * hod::chars::kRecBytes, i < 11 ? i + 1 : 16);
  if (page == (0x82933588u + 0xFC0u) >> 12) {  // the current character: an id of the roster most of the time
    to[(0x82933588u + 0xFC1u) & 0xFFF] = g_official ? u8(1 + r.Below(11)) : u8(r.Below(24));
    to[(0x82933588u + 0xFC0u) & 0xFFF] = u8(r.Below(12));
  }
}

bool Touch(int s, u32 page) {
  if (g_have[s][page]) return true;
  u8* const at = g_side[s].base + u64(page) * 4096;
  if (!VirtualAlloc(at, 4096, MEM_COMMIT, PAGE_READWRITE)) return false;
  g_have[s][page] = 1;
  g_side[s].pages.push_back(page);
  Fill(page, at);
  return true;
}

LONG CALLBACK OnFault(EXCEPTION_POINTERS* e) {
  if (e->ExceptionRecord->ExceptionCode != EXCEPTION_ACCESS_VIOLATION) return EXCEPTION_CONTINUE_SEARCH;
  const u64 a = e->ExceptionRecord->ExceptionInformation[1];
  for (int s = 0; s < 2; ++s) {
    const u64 b = reinterpret_cast<u64>(g_side[s].base);
    if (a >= b && a < b + 0x100010000ull && Touch(s, u32((a - b) >> 12))) return EXCEPTION_CONTINUE_EXECUTION;
  }
  const u64 mod = reinterpret_cast<u64>(GetModuleHandleW(nullptr));
  std::printf("[seed %llu %s: fault at %llX, code +%llX, base %llX] ", g_seed, g_original ? "original" : "port", a,
              reinterpret_cast<u64>(e->ExceptionRecord->ExceptionAddress) - mod, reinterpret_cast<u64>(g_side[g_original ? 0 : 1].base));
  std::fflush(stdout);
  return EXCEPTION_CONTINUE_SEARCH;
}

struct Call {
  u32 target;
  u64 r[13];  // r3-r12, r1, lr, r13
  u64 f[13];
  u64 state;       // the memory's state (g_state)
  u32 behind[8][4];  // what r3-r10 point at on the stack: 16 bytes each
};
std::vector<Call> g_calls[2];
u64 g_end_state[2];
std::unordered_map<u32, u32> g_asked[2];  // by callee: how often
int g_now = 0;
bool g_drop_roll = false;  // the function under test is a drop roll

void Reset() {
  for (int s = 0; s < 2; ++s) {
    for (u32 p : g_side[s].pages) {
      VirtualFree(g_side[s].base + u64(p) * 4096, 4096, MEM_DECOMMIT);
      g_have[s][p] = 0;
    }
    g_side[s].pages.clear();
    g_calls[s].clear();
    g_asked[s].clear();
  }
}

u64* Gpr(PPCContext& c, int i) {
  PPCRegister* const r[32] = {&c.r0,  &c.r1,  &c.r2,  &c.r3,  &c.r4,  &c.r5,  &c.r6,  &c.r7,  &c.r8,  &c.r9,  &c.r10,
                              &c.r11, &c.r12, &c.r13, &c.r14, &c.r15, &c.r16, &c.r17, &c.r18, &c.r19, &c.r20, &c.r21,
                              &c.r22, &c.r23, &c.r24, &c.r25, &c.r26, &c.r27, &c.r28, &c.r29, &c.r30, &c.r31};
  return &r[i]->u64;
}
u64* Fpr(PPCContext& c, int i) {
  PPCRegister* const f[32] = {&c.f0,  &c.f1,  &c.f2,  &c.f3,  &c.f4,  &c.f5,  &c.f6,  &c.f7,  &c.f8,  &c.f9,  &c.f10,
                              &c.f11, &c.f12, &c.f13, &c.f14, &c.f15, &c.f16, &c.f17, &c.f18, &c.f19, &c.f20, &c.f21,
                              &c.f22, &c.f23, &c.f24, &c.f25, &c.f26, &c.f27, &c.f28, &c.f29, &c.f30, &c.f31};
  return &f[i]->u64;
}
double Real(Rng& r) { return r.Below(4) ? double(i32(r.Below(4001)) - 2000) / 8. : double(r.Below(3)); }

int Run(int s, PPCFunc* f, PPCContext& ctx) {
  g_now = s;
  g_original = s == 0;
  g_steps = 6000;
  g_ext = false;
  g_state = 0;
  ResetHost();
  _mm_setcsr(ctx.fpscr.csr);  // (the context says which mode the CPU is in: the run before may have left the other)
  const int out = setjmp(g_out);
  if (out == 0) f(ctx, g_side[s].base);
  g_end_state[s] = g_state;
  return out;
}

// What a function's data must be for its loops to mean anything: written into both memories before a run.
void Shape(const std::string& name, Rng& r, PPCContext& ctx) {
  auto both = [](u32 a, u32 v) {
    for (int s = 0; s < 2; ++s) {
      g_now = s;
      u8* base = g_side[s].base;
      REX_STORE_U32(a, v);
    }
  };
  // an object of its own, on a word: so that a list of meant differences can name its fields (r3+X)
  static const char* const kObjects[] = {"sub_822498E8", "sub_822C69F0", "sub_823E6EB0", "sub_823E75A8", "sub_823FF438", "sub_823FFBF0", "sub_823FFFE0",
                                         "sub_82400140", "sub_82401228", "sub_82598780", "sub_82593438", "sub_823F7178", "sub_823F82A0"};
  for (const char* n : kObjects)
    if (name == n) ctx.r3.u64 = kTable + 0x50000;
  if (name == "sub_823E6EB0") both(ctx.r3.u32 + 0x80, r.Below(12));  // the Controls page's cursor: a row the game has
  // the stage list: none, or an official chapter runs (a mod chapter's rules are the fork's own)
  const u32 list = kTable + 0xC000, chapter = r.Below(12);
  both(0x8291D9C8, chapter ? list : 0);
  both(list + 12, 0), both(list + 0xCC, list + 0x200), both(list + 0xD0, list + 0x204), both(list + 0x200, list + 0x300);
  both(list + 0x300, chapter);
  // the tables of dark magic, spirits and beasts: the base game's, no package's (most runs)
  if (r.Below(8))
    for (u32 k = 0; k < 3; ++k) {
      const u32 m = kTable + 0x20000 + 0x100 * k, file = m + 0x60, data = kTable + 0x21000 + 0x1000 * k;
      both((const u32[]){hod::items::packrows::kDarkMagic, hod::items::packrows::kSpirit, hod::items::packrows::kBeast}[k], m);
      both(m + 4, file), both(m + 16, m), both(m + 20, m), both(file + 16, data), both(data + 8, r.Below(12)), both(hod::items::packrows::kReady, 1);
    }
  // the registry of shots: a few modules
  const u32 shots = kTable + 0x30000;
  both(0x8291D9C4, shots), both(shots + 68, shots + 0x100), both(shots + 72, shots + 0x100 + 424 * r.Below(12));
  for (u32 k = 0; k < 12; ++k) both(shots + 0x100 + 424 * k, r.Below(16)), both(shots + 0x104 + 424 * k, r.Below(60));
  // the data a function looks for at its start (most runs; the rest see made-up data there and leave at once)
  auto word = [&](u32 a) {
    u8* base = g_side[0].base;
    return REX_LOAD_U32(a);
  };
  auto is = [&](const char* n) { return name == n && r.Below(8); };
  const u32 obj = kTable + 0x10000, ent = kTable + 0x12000;
  if (name == "sub_824626F0") {  // a player's record: its tag, and 0 in the bits the game leaves 0 (net/records_wide.h)
    ctx.r4.u64 = obj, both(obj, word(word(0x82903C40 + 4 * r.Below(6))));
    const u32 tag = word(obj);
    if (tag == 0x5041444D) both(obj + 24, word(obj + 24) & 0xFF800000), both(obj + 28, 0);  // PADM
    if (tag == 0x50414D41) both(obj + 32, word(obj + 32) & 1);                              // PAMA
  }
  // the entity table with one entity in it, which is the player of the first seat (8245CD58 finds him by his handle)
  const u32 handle = kHandle, entities = obj + 0x200, seats = kTable + 0x40000;
  if (r.Below(8)) {
    both(0x8291D9F0, entities), both(entities + 0xAC, obj + 0x400), both(entities + 0xB0, obj + 0x800);
    both(obj + 0x450, handle), both(obj + 0x454, ent);
    both(kTable + 20, seats);
    for (u32 k = 0; k < 6; ++k) both(seats + 4 * k, k ? 0 : handle);
  }
  if (is("sub_8245D008")) ctx.r3.u64 = handle, both(ent + 2352, 1), ctx.r4.u64 = "\1\3\6\7"[r.Below(4)];
  if (is("sub_82448F08")) {  // the local player with a shot of a glyph
    both(ctx.r3.u32 + 2352, 1), both(ctx.r3.u32 + 2504, obj), both(obj + 56, 2321 + r.Below(5000)), both(obj + 76, 1);
    both(ctx.r3.u32 + 2380, r.Below(2));
  }
  if (is("sub_82243248"))  // a dying enemy whose record has a soul, dropped often
    both(ctx.r3.u32 + 192, obj), both(obj + 36, 1 + r.Below(200)), both(obj + 44, 1000 << 16);
  // the drop rolls: rings, Luck and chances as in the game, so a chance fits its 16 bits; past them the port differs on
  // purpose (items/loot_game.h HoldChance; test_loot.cpp TestManyRings)
  g_drop_roll = name == "sub_82242F18" || name == "sub_82243248";
  if (name == "sub_82242F18")
    both(ctx.r3.u32 + 192, obj), both(obj + 28, Word(r)), both(obj + 32, Word(r)), both(obj + 68, r.Below(300)), both(obj + 72, r.Below(300) << 16);
  if (name == "sub_82243248" && !(word(ctx.r3.u32 + 192) == obj)) both(ctx.r3.u32 + 192, obj), both(obj + 44, r.Below(300) << 16);
  if (is("sub_82460F40")) ctx.r4.u64 = obj, both(obj + 4, 260);  // the pick-up message
  if (is("sub_8244B838")) {  // a hit on an enemy that carries a soul
    both(ctx.r3.u32 + 2352, 1), ctx.r4.u64 = obj, both(obj, obj + 0x100), both(obj + 0x110, handle);
    both(ent + 8, 8), both(ent + 280, 1861 + r.Below(200)), both(0x82933588 + 4024, 0);
  }
  if (name == "sub_8240A058" || name == "sub_8240B550") ctx.r3.u64 = ent;  // (the lobby object: not over the game's globals)
  if (is("sub_8245D320")) {                                      // a character's own skill rows
    ctx.r3.u64 = r.Below(12);
    const u32 rec = kTable + 0x1000 + ctx.r3.u32 * hod::chars::kRecBytes;
    both(rec + 788, (1 + r.Below(2)) << 16 | r.Below(12)), both(rec + 796, ent), both(rec + 792, ent + 0x800);
  }
  auto real = [&](float f) {
    u32 w;
    std::memcpy(&w, &f, 4);
    return w;
  };
  if (name == "sub_82241F10" && ctx.r3.u32 - 0x10000 > 0xF0000000) ctx.r3.u64 = Pointer(r);  // (an enemy: the paths don't look below 64 KiB)
  if (name == "sub_82241F10")  // an enemy's speed: a number the CPU's modes agree on (not a denormal)
    for (u32 o : {128u, 132u}) both(ctx.r3.u32 + o, real(float(i32(r.Below(65)) - 32) * 15.f));
  if (name == "sub_823F82A0" || name == "sub_823F7700") {  // the Compendium's list: the entry's index as the port's list has it, and as the game's
    const u32 e = kTable + 0xE000, i = r.Below(256);
    both(ctx.r3.u32 + 196, e), both(ctx.r3.u32 + 188, 0), both(e + 16, e + 0x40), [&] { for (u32 k = 0; k < 16; ++k) both(e + 0x40 + 4 * k, e + 0x80); }();
    both(e + 0x80, e + 0x100), both(e + 0x84, i << 24 | r.Below(2) << 16), both(e + 0x88, i);
    if (name == "sub_823F7700") both(e, r.Below(16)), both(e + 20, e + 0x40 + 4 * (1 + r.Below(16)));  // (chosen, end)
  }
  if (name == "sub_824073A0" || name == "sub_82225238" || name == "sub_822251E0")  // the lobby's 32 pairs of bytes, each its own
    for (u32 i = 0; i < 32; ++i) both((name == "sub_824073A0" ? ctx.r3.u32 + 72 : ctx.r6.u32) + 4 * i, kTable + 0x8000 + 16 * i);
  if (name == "sub_823F27A8" || name == "sub_823F1AE0")  // the BGM menu's list: chapter, place (two bytes)
    for (int k = 0; k < 40; k += 2) both(kTable + 0xA000 + 2 * k, r.Below(33) << 24 | r.Below(3) << 16 | r.Below(33) << 8 | r.Below(3));
  if (name == "sub_823F27A8") both(ctx.r3.u32 + 316, kTable + 0xA000), both(ctx.r3.u32 + 268, r.Below(40));
}
char g_text[400];

u32 ArgsOf(u32 target) {
  const Args* const end = kArgs + kArgsCount;
  const Args* const at = std::lower_bound(kArgs, end, target, [](const Args& x, u32 v) { return x.target < v; });
  return at != end && at->target == target ? at->mask : 0x38 | 1u << 17;  // (through a vtable: r3-r5, f1)
}

// One difference: `hard` when the game can see it; else in what a call may change and nobody should read (an argument
// register the callee doesn't read, a volatile register at the end, the stack below the caller's). `kind`: the same
// without its values, for port_fuzz.py KNOWN.
struct Diff {
  bool hard;
  std::string text, kind;
};
constexpr u32 kHeap = 0x48000000;  // what the game's allocator gives: one block in each 64 KiB
u32 g_self = 0;                    // r3 at the start

// Where in the game's data an address is, in words a list can name.
std::string Place(u32 at) {
  char s[40];
  at &= ~3u;
  if (g_self >= 0x10000 && at - g_self < 0x12000)
    std::snprintf(s, sizeof s, "r3+%X", at - g_self);
  else if (at - kHeap < 0x1000000)
    std::snprintf(s, sizeof s, "new %u+%X", (at - kHeap) >> 16, at & 0xFFFF);
  else if (at >= kImage)
    std::snprintf(s, sizeof s, "%08X", at);
  else
    return "elsewhere";
  return s;
}

// Every difference of a run: it goes on past one, so that a meant one hides no other.
std::vector<Diff> Compare(PPCContext& a, PPCContext& b, int oa, int ob) {
  std::vector<Diff> out;
  auto add = [&](bool hard, const std::string& kind, const char* fmt, auto... v) {
    std::snprintf(g_text, sizeof g_text, fmt, v...);
    if (out.size() < 200) out.push_back({hard, kind + g_text, kind});
  };
  const auto &xs = g_calls[0], &ys = g_calls[1];
  // the state numbers can be compared when both sides' stores all went into them: at the end they agree as memory does
  const bool tracked = g_end_state[0] == g_end_state[1];
  static const int kReg[13] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 100, 13};
  auto name = [](const Call& c) {
    char s[64];
    std::snprintf(s, sizeof s, "%08X (lr %08X)", c.target, u32(c.r[11]));
    return std::string(s);
  };
  size_t i = 0, j = 0;
  while (i < xs.size() || j < ys.size()) {
    if (i == xs.size() || j == ys.size() || xs[i].target != ys[j].target) {
      // calls that only one side makes: on to the nearest place where both make the same one
      size_t di = xs.size() - i, dj = ys.size() - j;
      for (size_t sum = 1; sum < 60 && sum < di + dj; ++sum)
        for (size_t k = 0; k <= sum; ++k)
          if (i + k < xs.size() && j + sum - k < ys.size() && xs[i + k].target == ys[j + sum - k].target && di + dj > sum) {
            di = k, dj = sum - k;
            break;
          }
      for (; di; --di, ++i) add(true, "missing call " + name(xs[i]), "");
      for (; dj; --dj, ++j) add(true, "a call more " + name(ys[j]), "");
      continue;
    }
    const Call &x = xs[i++], &y = ys[j++];
    const u32 reads = ArgsOf(x.target);
    const std::string at = "call " + name(x) + ": ";
    for (int k = 0; k < 13; ++k)
      if (x.r[k] != y.r[k]) {
        const bool low = u32(x.r[k]) == u32(y.r[k]);  // (only the upper half, which 32-bit code doesn't see)
        const bool hard = !low && (kReg[k] == 1 || kReg[k] == 13 || (k < 8 && (reads >> kReg[k] & 1)));
        add(hard, at + (kReg[k] == 100 ? "lr" : "r" + std::to_string(kReg[k])), " = %llX, the original %llX", y.r[k], x.r[k]);
      }
    if (tracked && x.state != y.state) add(true, at + "memory", " is not what the original's callee finds");
    for (int k = 0; k < 8; ++k)
      if (std::memcmp(x.behind[k], y.behind[k], 16))
        // (the first two words behind a pointer the callee reads: what it is given; the rest may be left over)
        add((reads >> (3 + k) & 1) && std::memcmp(x.behind[k], y.behind[k], 8), at + "what r" + std::to_string(3 + k), " points at on the stack: %08X %08X, the original %08X %08X",
            __builtin_bswap32(y.behind[k][0]), __builtin_bswap32(y.behind[k][1]), __builtin_bswap32(x.behind[k][0]), __builtin_bswap32(x.behind[k][1]));
    for (int k = 0; k < 13; ++k)
      if (x.f[k] != y.f[k]) add(k < 8 && (reads >> (17 + k) & 1), at + "f" + std::to_string(k + 1), "");
  }
  if (oa != ob) add(true, "end", " by %d, the original by %d (0 done, 1 steps, 2 trap, 3 calls)", ob, oa);
  for (int s = 0; s < 2; ++s)
    for (size_t k = 0; k < g_side[s].pages.size(); ++k) Touch(1 - s, g_side[s].pages[k]);
  for (u32 p : g_side[0].pages) {
    const u8 *x = g_side[0].base + u64(p) * 4096, *y = g_side[1].base + u64(p) * 4096;
    if (std::memcmp(x, y, 4096))
      for (int k = 0; k < 4096; k += 4)
        if (std::memcmp(x + k, y + k, 4)) {
          const u32 at = p * 4096 + k;
          const bool stack = at >= kSp - 0x4000 && at < kSp;
          add(!stack, stack ? "stack" : "word " + Place(at), " %08X = %08X, the original %08X", at, __builtin_bswap32(*reinterpret_cast<const u32*>(y + k)),
              __builtin_bswap32(*reinterpret_cast<const u32*>(x + k)));
        }
  }
  if (oa != kDone || ob != kDone) return out;  // (a run cut short: the compiler may still hold registers of its own)
  // what a caller may read: the answers and the kept registers
  for (int k = 0; k < 32; ++k)
    if (*Gpr(a, k) != *Gpr(b, k))
      add(!(k == 0 || (k > 3 && k < 13)) && (k != 3 || u32(*Gpr(a, k)) != u32(*Gpr(b, k))), "r" + std::to_string(k) + " at the end",
          " = %llX, the original %llX", *Gpr(b, k), *Gpr(a, k));
  if (std::memcmp(&a.cr2, &b.cr2, sizeof a.cr2) || std::memcmp(&a.cr3, &b.cr3, sizeof a.cr3) || std::memcmp(&a.cr4, &b.cr4, sizeof a.cr4))
    add(true, "cr2-cr4 at the end", "");
  for (int k = 0; k < 32; ++k)
    if (*Fpr(a, k) != *Fpr(b, k)) add(k == 1 || k > 13, "f" + std::to_string(k) + " at the end", "");
  return out;
}
}  // namespace

// A callee: what it was asked is kept; it answers, and leaves the registers a call may change, by the call's number.
void Fake(u32 target, PPCContext& ctx, u8* base) {
  auto& log = g_calls[g_now];
  if (log.size() >= kMaxCalls) std::longjmp(g_out, kCalls);
  Call c{target, {}, {}, 0, {}};
  for (int i = 0; i < 10; ++i) c.r[i] = *Gpr(ctx, 3 + i);
  c.r[10] = ctx.r1.u64;
  c.r[11] = ctx.lr;
  c.r[12] = ctx.r13.u64;
  for (int i = 0; i < 13; ++i) c.f[i] = *Fpr(ctx, 1 + i);
  c.state = g_state;
  for (int i = 0; i < 8; ++i) {
    const u32 p = *Gpr(ctx, 3 + i);
    if (p >= ctx.r1.u32 && p < kStack - 16) std::memcpy(c.behind[i], base + p, 16);
  }
  // (the answers go by the callee and how often it was asked: a call more of another one doesn't change them)
  const u32 nth = g_asked[g_now][target]++;
  Rng r{g_seed * 0x9E3779B1ull ^ (u64(target) << 24) ^ (u64(nth) << 50) ^ 0xC2B2AE35};
  r.Next();
  log.push_back(c);
  // out parameters: a pointer to the stack gets a value or two (of the arguments the callee reads)
  const u32 reads = ArgsOf(target);
  for (int i = 3; i < 7; ++i) {
    if (!(reads >> i & 1)) continue;
    const u32 p = *Gpr(ctx, i);
    if (p >= ctx.r1.u32 && p < kStack && !(p & 3) && r.Below(3)) {
      REX_STORE_U32(p, Word(r));
      if (r.Below(2)) REX_STORE_U32(p + 4, Word(r));
    }
  }
  // the callee's own work: words of the objects it was given, and now and then of the game's data
  for (int i = 3; i < 7 && !g_quiet; ++i) {
    if (!(reads >> i & 1)) continue;
    const u32 p = *Gpr(ctx, i);
    if (p >= kArena && p < kHeap + 0x1000000 && !(p & 3) && r.Below(3) == 0) REX_STORE_U32(p + 4 * (r.Below(4) ? 1 + r.Below(60) : r.Below(900)), Word(r));
  }
  if (!g_quiet && r.Below(12) == 0) REX_STORE_U32(kKnown[0] + 4 * r.Below(5000), Word(r));
  const u32 keep = ctx.r3.u32;
  for (int i = 4; i < 13; ++i) *Gpr(ctx, i) = Word(r);
  *Gpr(ctx, 0) = Word(r);
  const u32 k = r.Below(10);
  ctx.r3.u64 = k < 2 ? 0 : k < 4 ? 1 : k < 6 ? keep : k < 7 ? kHandle : Word(r);  // (kHandle: an entity that is there)
  if (target == 0x82223348) ctx.r3.u64 = kKnown[0];                                        // the game's data
  if (target == 0x825FC4B0) ctx.r3.u64 = r.Below(12) ? kHeap + (nth % 256) * 0x10000 : 0;  // memory
  for (int i = 0; i < 14; ++i) {
    const double v = Real(r);
    std::memcpy(Fpr(ctx, i), &v, 8);
  }
  if (g_drop_roll && target == 0x82452ED0) ctx.f1.f64 = r.Below(8);    // rings
  if (g_drop_roll && target == 0x822300F0) ctx.f1.f64 = r.Below(300);  // Luck
}

int Main(int argc, char** argv) {
  if (argc < 4) return 2;
  bool verbose = false;
  std::vector<std::string> only;
  for (int i = 4; i < argc; ++i)
    if (std::string(argv[i]) == "-v") verbose = true; else if (std::string(argv[i]) == "-quiet") g_quiet = true; else if (std::string(argv[i]) == "-ms" && i + 1 < argc) g_ms = std::strtoul(argv[++i], nullptr, 0); else only.push_back(argv[i]);
  if (std::string(argv[1]) != "-") {
    FILE* f = std::fopen(argv[1], "rb");
    if (!f) return std::printf("no image %s\n", argv[1]), 2;
    std::fseek(f, 0, SEEK_END);
    g_image.resize(std::ftell(f));
    std::rewind(f);
    if (std::fread(g_image.data(), 1, g_image.size(), f) != g_image.size()) return 2;
    std::fclose(f);
  }
  const unsigned iterations = std::strtoul(argv[2], nullptr, 0);
  const u64 seed0 = std::strtoull(argv[3], nullptr, 0);
  for (int s = 0; s < 2; ++s) {
    g_side[s].base = static_cast<u8*>(VirtualAlloc(nullptr, 0x100010000ull, MEM_RESERVE, PAGE_NOACCESS));
    if (!g_side[s].base) return std::printf("no address space\n"), 2;
    g_have[s].assign((1 << 20) + 16, 0)  /* a read at FFFFFFFF ends past 4 GiB */;
  }
  AddVectoredExceptionHandler(1, OnFault);
  // a helper that walks made-up data may never end, and counts no steps: told with its seed
  static std::atomic<u64> began{GetTickCount64()};
  std::thread([] {
    for (;; Sleep(500))
      if (const u64 at = began; i64(GetTickCount64() - at) > 20000 && at == began) {
        std::printf("HANGS: seed %llu, the %s\n", g_seed, g_original ? "original" : "port");
        std::fflush(stdout);
        TerminateProcess(GetCurrentProcess(), 3);
      }
  }).detach();
  int bad = 0;
  for (unsigned c = 0; c < kCaseCount; ++c) {
    const Case& cs = kCases[c];
    if (!only.empty() && std::find(only.begin(), only.end(), cs.name) == only.end()) continue;
    g_case = &cs;
    MakePool();
    std::memset(g_cov, 0, sizeof g_cov);
    unsigned fails = 0, soft = 0, ext = 0, ends[4] = {};
    u64 calls = 0, first_seed = 0;
    std::string first;
    std::set<std::string> kinds;  // the differences without their values: port_fuzz.py KNOWN and SOFT name them
    std::printf("%s ", cs.name);  // (a crash is told by the name without a result)
    std::fflush(stdout);
    const u64 until = GetTickCount64() + g_ms;  // (a slow one gets fewer runs: the line says how many)
    unsigned it = 0;
    for (; it < iterations && (GetTickCount64() < until || (it < kLeast && GetTickCount64() < until + 20000)); ++it) {
      g_seed = seed0 + it;
      began = GetTickCount64();
      Rng r{g_seed ^ 0xA5A5A5A5ull};
      g_data_random = r.Below(4) != 0;
      g_official = r.Below(4) != 0;
      PPCContext a{};
      for (int i = 0; i < 32; ++i) *Gpr(a, i) = Word(r);
      if (r.Below(10)) a.r3.u64 = Pointer(r);
      if (r.Below(4) == 0) a.r3.u64 = kKnown[r.Below(2)];
      a.r1.u64 = kSp;
      a.r13.u64 = kArena;
      for (int i = 0; i < 32; ++i) {
        const double v = Real(r);
        std::memcpy(Fpr(a, i), &v, 8);
      }
      a.lr = 0x82001234;
      a.fpscr.csr = 0x1F80;
      Shape(cs.name, r, a);
      PPCContext b = a;
      const u32 r3 = g_self = a.r3.u32;
      const double f1 = a.f1.f64;
      const int oa = Run(0, cs.original, a), ob = Run(1, cs.port, b);
      ends[oa]++;
      calls += g_calls[0].size();
      if (g_ext) {  // the run met what only a mod or a package brings (port_notes.h)
        ++ext;
      } else {
        bool hard = false, any = false;
        for (const Diff& d : Compare(a, b, oa, ob)) {
          if (first.empty() || (d.hard && !fails && !hard)) first = d.text, first_seed = g_seed;
          hard |= d.hard, any = true;
          if (kinds.size() < 400) kinds.insert((d.hard ? "HARD " : "SOFT ") + d.kind);
          if (verbose) std::printf("\n  seed %llu (r3 %08X f1 %g): %s%s", g_seed, r3, f1, d.hard ? "" : "soft: ", d.text.c_str());
        }
        fails += hard, soft += any && !hard;
      }
      Reset();
    }
    unsigned cov = 0;
    for (unsigned i = 0; i < cs.labels; ++i) cov += g_cov[i];
    std::printf("%s runs %u ended %u steps %u trap %u calls %u labels %u/%u differ %u soft %u ext %u", fails ? "DIFF" : soft ? "soft" : "same", it, ends[0],
                ends[1], ends[2], ends[3], cov, cs.labels, fails, soft, ext);
    if (fails || soft) std::printf(" first seed %llu: %s", first_seed, first.c_str());
    for (const std::string& k : kinds) std::printf("\n  KIND %s", k.c_str());
    bad += fails || soft;
    std::printf("\n");
    if (verbose && cov < cs.labels) {
      std::printf("  not reached:");
      for (unsigned i = 0; i < cs.labels; ++i)
        if (!g_cov[i]) std::printf(" %u", i);
      std::printf("\n");
    }
    std::fflush(stdout);
  }
  return bad ? 1 : 0;
}
}  // namespace pf

int main(int argc, char** argv) { return pf::Main(argc, argv); }
