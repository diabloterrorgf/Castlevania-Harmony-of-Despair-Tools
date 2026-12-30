// openhod: boss copies' room values (RECOMP_FORK_PLAN.md §3 B, "Boss-copy room floats"; phase F4).
//
// Copies of base-game bosses placed in a custom level (base clones, clones.h: Gergoth "fafni", Menace "last", Brauner
// "brau", Dracula's controller "x1dr00") compare positions with exe-wide float literals of their stock fight room. For
// a copy only, each word of its class's table is written for the length of the copy's own call (`copy room edge +
// (stock value - stock room edge)`) and put back right after (RoomScope, vendor/roomscope.h); what other code also
// reads stays stock and is worked out again after the call, as the boss's code does (Menace's floor / ledge flags,
// target clamp, edge bands and online rects; Brauner's intro gate; Dracula's 2nd-form pick, 3rd-form brain slide and
// walk). A port of the HoD proxy's (HoD Map Editor tools/hodproxy/hodproxy.cpp, "Boss copies", game-tested), with its
// log lines ("openhod: bosscopy: ..."); left out: the AI view's recording.
//
// The proxy gave each copy a copy of its vtable. The fork wraps the stock functions instead (bosscopy_game.cpp:
// REX_HOOK_RAW on the generated sub_<address>, original __imp__sub_<address>): each wrapper first asks whether bosscopy
// is armed and whether the object is a copy (clones::ClassOfCopy; a Dracula form: one adopted from a copy
// controller's handles); otherwise it runs the original at once and nothing else. Armed only after Arm and a first
// stage whose vtables hold the functions this build wraps (CheckVtables).
//
// The core works on the guest memory's host base (a guest address a is base + a; every read checked by touching its pages)
// and a Guest (copy lookup and guest calls), so the tests run it on a fake guest.
#pragma once

#include <cstddef>
#include <cstdint>

namespace hod::bosscopy {

// The wrapped functions (title update 2): each class's vtable slot and the stock function there
inline constexpr uint32_t kFafniThink = 0x8228FE90, kFafniVt6c = 0x8228F3B8;                          // vt 821E2658
inline constexpr uint32_t kLastThink = 0x8229F598, kLastVt6c = 0x8229EBA8, kLastVt1c = 0x8229E898;    // vt 821E2748
inline constexpr uint32_t kBrauThink = 0x8226A990, kBrauVt24 = 0x82269628, kBrauVt6c = 0x82269CC0;    // vt 821E1F38
inline constexpr uint32_t kDraCtlVt14 = 0x8225DAE8;                                                   // vt 821E1AE8
inline constexpr uint32_t kDra2Vt6c = 0x8227AB30;                                                     // vt 821E22E0
inline constexpr uint32_t kDra3Vt6c = 0x82283288, kDra3Think = 0x82284478;                            // vt 821E2478
inline constexpr uint32_t kRectTest = 0x822ABC00;   // Menace's rect test (lastrects.h; not virtual)

// A guest call argument equal to this becomes the address of the call's data (hodai_exe.h kArgData)
inline constexpr uint64_t kArgData = 0xDA7A0000DA7A0000ull;
inline constexpr uint32_t kCallDataMax = 0x100;

// The running game (bosscopy_game.cpp) or a test's fake
class Guest {
 public:
  explicit Guest(uint8_t* b) : base(b) {}
  virtual ~Guest() = default;
  uint8_t* const base;  // guest address a is base + a
  // The base class index (clones.h kBaseClasses) of a live copy object, else -1
  virtual int ClassOfCopy(uint32_t obj) = 0;
  // Whether the game function at fn can be called
  virtual bool Has(uint32_t fn) = 0;
  // One call of the game function fn on this thread, in a frame of its own below the caller's r1 (every register put
  // back after, except the FP status): r3.. = args (kArgData: the address of `data`, len bytes copied in before and
  // out after), f1 / f2 when given; *r3 its r3. False when it can't run (no function, no stack room): nothing ran.
  virtual bool Call(uint32_t fn, const uint64_t* args, int n, const double* f1, uint64_t* r3, uint8_t* data = nullptr,
                    uint32_t len = 0, const double* f2 = nullptr) = 0;
};

// The wrapped function's own code
struct Original {
  void (*fn)(void* user);
  void* user;
  void operator()() const { fn(user); }
};

// The calls the fork wraps by an object's class (kFafniThink...kDraCtlVt14)
enum class Fn { kFafniThink, kFafniVt6c, kLastThink, kLastVt6c, kLastVt1c, kBrauThink, kBrauVt24, kBrauVt6c, kDraCtlVt14 };

// bosscopy_game.cpp: wants the wrappers (host.cpp, with the Mod Loader's inputs, after clones::Arm) and subscribes the
// stage start and end (RoomValuesReset; the vtable check at the first stage start). Title update 2 only.
void Arm(bool title_update);

// Where the log lines go (one line each, without a prefix); nullptr drops them
void SetLog(void (*log)(const char* line));

// Wanted: Arm ran (the Mod Loader's inputs, title update 2). Armed: wanted and CheckVtables passed at a stage start.
void SetWanted(bool on);
bool Armed();
// At each stage start while wanted and not yet decided: arms when every wrapped class's vtable holds the function
// this build wraps (else off for the session, logged). Answers Armed().
bool CheckVtables(uint8_t* base);

// A wrapped call of `which` on obj (r3): not armed, or obj not a copy of that class => orig() only.
void Wrapped(Fn which, Guest& g, uint32_t obj, Original orig);
// A Dracula form's call: form 0 the 2nd (x1dr01), 1 the 3rd (DRA3); k 0 vt+0x6C, 1 the think (dt: its f1). Not armed,
// or obj not a form of a copy => orig() only.
void DraForm(int form, int k, Guest& g, uint32_t obj, double dt, Original orig);
// The rect test 822ABC00 (lastrects.h): for one of a published Menace copy's four calls (return address lr, its object
// in r15), runs orig() with *f[0..3] (f1-f4) set to the copy's rect and puts them back; else orig() only.
void RectTest(uint32_t lr, uint32_t r15, double* const f[4], Original orig);

// Each stage start and end: every group's calls logged, every word back to stock, the home rooms and Dracula forms
// forgotten.
void RoomValuesReset(uint8_t* base, const char* when);

// The title is started again in this process: its image is a new one (every word stock, its pages read-only again), so
// the tables and vtables are checked again before anything is written (B-fork-bosscopy-restart-crash).
void NewLaunch();

// ---- exposed for the tests
bool StageRoomRect(uint8_t* base, float x, float y, float* l, float* t, float* r, float* b);
bool StageXSpan(uint8_t* base, float x, float y, float rl, float rr, float* l, float* r);
// Whether obj is an adopted form (0 / 1) of a copy, -1 not
int DraFormOf(uint8_t* base, uint32_t obj);
size_t DraFormCount();
// Every table unchecked, the once-logs and the arming decision cleared (between test cases)
void ResetForTest();

}  // namespace hod::bosscopy
