// test_guest_offset.cpp: the vendored engine's guest -> host mapping (hodsnd::host, collshapes GA) adds the build's
// offset from 0xE0000000 up, as the SDK's rex::memory::GuestPtr and the generated code (T-recomp-fork-guest-offset).
// Built three ways by run_tests.cmd:
//   default flags (REX_PHYSICAL_OFFSET_IN_CODE=0, OpenHoD on Windows): offset 0, compared with GuestPtr;
//   /DREX_PHYSICAL_OFFSET_IN_CODE=1 (a host whose code adds it): offset 0x1000, compared with GuestPtr;
//   /DHOD_STOCK (the macro undefined, no HOD_FORK_HOST: the HoD proxy on the stock recomp): offset 0x1000.
// Then bhsnd::cue_in_banks on a fake guest whose sound-bank list lives above 0xE0000000, stored where the build's
// own mapping puts it: the lookup must find the bank (the bug: +0x1000 on an SDK with offset 0 read 4 KiB off and
// answered "not known"), and a failing read names its step.
#ifdef HOD_STOCK
#undef REX_PHYSICAL_OFFSET_IN_CODE
#else
#define HOD_FORK_HOST 1
#include <rex/memory/mapped_ptr.h>
#endif
#define HOD_CTX_F0 0x160
#include <cstdio>
#include <map>

#include "../behaviour/proxy/enemyai/hodai_sound.h"
#include "../behaviour/proxy/hodproxy/collshapes.h"
#include "../behaviour/proxy/hodproxy/behaviour/bh_soundfind.h"

static int g_fail = 0;
#define EXPECT(c, ...)                                     \
  do {                                                     \
    if (!(c)) {                                            \
      std::printf("FAIL line %d: ", __LINE__);             \
      std::printf(__VA_ARGS__);                            \
      std::printf("\n");                                   \
      g_fail++;                                            \
    }                                                      \
  } while (0)

#ifdef HOD_STOCK
constexpr uint32_t kWant = 0x1000;
#else
constexpr uint32_t kWant = REX_PHYSICAL_OFFSET_IN_CODE ? 0x1000u : 0u;
#endif

// a fake guest: 32-bit words keyed by host offset (where the build's mapping stores a guest address)
struct Fake {
  std::map<uint32_t, uint32_t> w;
  std::map<uint32_t, uint32_t> fn_answer;   // function -> r3
  uint32_t calls = 0;
  void put(uint32_t guest, uint32_t v) { w[hodsnd::host(guest)] = v; }
  bool rd32(uint32_t a, uint32_t* v) {
    uint32_t h = hodsnd::host(a);
    auto it = w.find(h);
    if (!h || it == w.end()) return false;
    *v = it->second;
    return true;
  }
  bool call(uint32_t fn, uint32_t, uint32_t, uint64_t* r3) {
    calls++;
    auto it = fn_answer.find(fn);
    if (it == fn_answer.end()) return false;
    *r3 = it->second;
    return true;
  }
};

int main() {
  std::printf("guest offset: HOD_GUEST_PHYS_OFFSET %X, want %X\n", (unsigned)HOD_GUEST_PHYS_OFFSET, kWant);
  EXPECT(HOD_GUEST_PHYS_OFFSET == kWant, "HOD_GUEST_PHYS_OFFSET %X", (unsigned)HOD_GUEST_PHYS_OFFSET);

  // the mapping, below and above 0xE0000000, against GuestPtr (the generated code's own arithmetic)
  uint8_t* const base = reinterpret_cast<uint8_t*>(uintptr_t(0x100000000ull));   // (arithmetic only: never read)
  const uint32_t addrs[] = {0x00010000u, 0x8291CCF8u, 0xDFFFFFFCu, 0xE0000000u, 0xE0123450u, 0xFFFFEFFCu};
  for (uint32_t a : addrs) {
    const uint32_t want = a >= 0xE0000000u ? a + kWant : a;
    EXPECT(hodsnd::host(a) == want, "host(%08X) = %08X, want %08X", a, hodsnd::host(a), want);
    const uintptr_t ga = uintptr_t(collshapes::GA(base, a)) - uintptr_t(base);
    EXPECT(ga == uintptr_t(a) + (a >= 0xE0000000u ? kWant : 0u), "GA(%08X) at +%llX", a, (unsigned long long)ga);
#ifndef HOD_STOCK
    const uintptr_t gp = uintptr_t(rex::memory::GuestPtr(base, a)) - uintptr_t(base);
    EXPECT(ga == gp, "GA(%08X) +%llX, GuestPtr +%llX", a, (unsigned long long)ga, (unsigned long long)gp);
#endif
  }
  EXPECT(hodsnd::host(0xFFFFF000u) == 0, "the last page is never readable");

  // cue_in_banks: the bank list's array and a bank above 0xE0000000 (as the game's)
  const uint32_t arr = 0xE0042000u, bank = 0xE0050000u, vt = 0x82000100u, fn = 0x825CDB00u;
  {
    Fake g;
    g.put(bhsnd::kSbCap, 2);
    g.put(bhsnd::kSbPtr, arr);
    g.put(arr + 0 * bhsnd::kEntry + bhsnd::kEntryHandle, 0);      // (a free entry)
    g.put(arr + 1 * bhsnd::kEntry + bhsnd::kEntryHandle, bank);
    g.put(bank, vt);
    g.put(vt, fn);
    g.fn_answer[fn] = 7;   // (the cue's index)
    bhsnd::CueFail why;
    EXPECT(bhsnd::cue_in_banks(g, 0x82000200u, &why) == 1, "a loaded cue: step %s", why.step ? why.step : "-");
    g.fn_answer[fn] = 0xFFFF;
    EXPECT(bhsnd::cue_in_banks(g, 0x82000200u) == 0, "an unknown cue answers 0 (not known: -1)");
    EXPECT(g.calls == 2, "one call a lookup (%u)", g.calls);
  }
  {
    // the bug's picture: the list stored 4 KiB off from where this build reads (the other offset)
    Fake g;
    g.put(bhsnd::kSbCap, 1);
    g.put(bhsnd::kSbPtr, arr);
    g.w[arr + bhsnd::kEntryHandle + (kWant ^ 0x1000u)] = bank;
    bhsnd::CueFail why;
    EXPECT(bhsnd::cue_in_banks(g, 0x82000200u, &why) == -1, "a list read 4 KiB off is not known");
    EXPECT(why.step && !std::strcmp(why.step, "read an entry's handle") && why.a == arr + bhsnd::kEntryHandle &&
               why.v == 0,
           "the failing step is named: %s at %08X value %08X", why.step ? why.step : "-", why.a, why.v);
  }
  {
    Fake g;   // capacity unreadable
    bhsnd::CueFail why;
    EXPECT(bhsnd::cue_in_banks(g, 0, &why) == -1 && why.step && why.a == bhsnd::kSbCap, "capacity step");
  }

  std::printf(g_fail ? "test_guest_offset: %d FAILED\n" : "test_guest_offset: all passed\n", g_fail);
  return g_fail ? 1 : 0;
}
