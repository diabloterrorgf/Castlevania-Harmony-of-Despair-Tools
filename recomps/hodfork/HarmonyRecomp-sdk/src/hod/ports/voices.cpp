// openhod: the setting "Character voices" (voices.h). Two hooks around the game's own functions, read from the generated code of
// title update 2. With the choice "default" each is the game's function and one test.
//
// HOD_PORT_TEST builds the file for the test: the hooks are port_sub_X.
#include "voices.h"

#include <atomic>
#include <string>

#include <rex/memory/mapped_ptr.h>
#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

#include "soundcues.h"

#if defined(HOD_PORT_TEST)
#define PORT_FUNC(name) extern "C" REX_FUNC(port_##name)
#else
#include <rex/ppc/hook.h>
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

extern "C" REX_FUNC(sub_82657AA8);  // wait for a handle (r3, r4 = -1: no time limit)
extern "C" REX_FUNC(sub_82657AB0);  // release a mutex (r3)
extern "C" REX_FUNC(sub_825CCDE0);  // an order for the sound engine (r3)
extern "C" REX_FUNC(__imp__sub_82453960);
extern "C" REX_FUNC(__imp__sub_82239218);

namespace hod::voices {

namespace {

namespace sc = hod::soundcues;

std::atomic<Choice> g_choice{Choice::kDefault};
thread_local bool t_line = false;  // this thread is in sub_82453960, for "everywhere"

constexpr uint32_t kNone = 0xFFFFFFFF;
constexpr uint32_t kZoom = 0x8291CB80, kListener = 0x82930B14;                     // (7-11; two floats)
constexpr uint32_t kBanks = 0x8291CCF8, kBankCount = 0x8291CCF4, kBankBytes = 0x10C, kBankObject = 0x100;
constexpr uint32_t kBankVtable = 0x821F5620, kBankFile = 0x108;                    // (the object's .xsb: its method +0x48)
constexpr uint32_t kLoaderMutex = 0x82930B10;                                                // (banks come and go only under it)
constexpr uint32_t kPlayerVoice = 0xB28, kPlayerX = 0x8EC, kPlayerY = 0x8F0;       // (sub_82453960's character)

inline uint8_t* P(uint8_t* b, uint32_t a) { return rex::memory::GuestPtr<uint8_t*>(b, a); }
inline uint32_t L(uint8_t* b, uint32_t a) {
  return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(P(b, a)));
}
inline float F(uint8_t* b, uint32_t a) {
  const uint32_t v = L(b, a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
inline void S(uint8_t* b, uint32_t a, uint32_t v) {
  *reinterpret_cast<volatile uint32_t*>(P(b, a)) = __builtin_bswap32(v);
}

// Holds one of the sound engine's mutexes (its owner may take it again).
class Locked {
 public:
  Locked(PPCContext& ctx, uint8_t* base, uint32_t mutex) : ctx_(ctx), base_(base), mutex_(mutex) {
    ctx.r3.u64 = L(base, mutex);
    ctx.r4.s64 = -1;
    sub_82657AA8(ctx, base);
  }
  ~Locked() {
    ctx_.r3.u64 = L(base_, mutex_);
    sub_82657AB0(ctx_, base_);
  }
  Locked(const Locked&) = delete;
  Locked& operator=(const Locked&) = delete;

 private:
  PPCContext& ctx_;
  uint8_t* base_;
  uint32_t mutex_;
};

// The cue's name of a playing sound; empty when the handle is an old one.
std::string CueOf(PPCContext& ctx, uint8_t* base, uint32_t handle) {
  Locked lock(ctx, base, sc::kSlotMutex);
  const uint32_t slot = handle & 0xFFFF, slots = L(base, sc::kSlots);
  if (slots == 0 || slot >= L(base, sc::kSlotCount)) return {};
  const uint32_t at = slots + slot * sc::kSlotBytes;
  if ((L(base, at + 4) >> 16) != (handle >> 16)) return {};
  const char* name = reinterpret_cast<const char*>(P(base, at + 6));
  return {name, strnlen(name, 0x80)};
}

// The sound of a cue in the bank the engine plays it from: the first loaded one that has the cue. No bank may go meanwhile:
// Fade asks under the ring's mutex, as the engine itself goes through the list (the loader doesn't take that one, but lets a bank
// go only once nothing plays, and a sound of the bank has just begun); PlayersLine, before the play, under the loader's.
Sound SoundOf(uint8_t* base, std::string_view cue) {
  const uint32_t banks = L(base, kBanks), count = L(base, kBankCount);
  if (banks == 0) return {};
  for (uint32_t i = 0; i < count; ++i) {
    const uint32_t bank = L(base, banks + i * kBankBytes + kBankObject);
    if (bank == 0 || L(base, bank) != kBankVtable) continue;
    const uint32_t file = L(base, bank + kBankFile);
    if (file == 0) continue;
    const Sound sound = FindSound([&](uint32_t o) { return *P(base, file + o); }, cue);
    if (sound.has >= 0) return sound;
  }
  return {};
}

// Whether a cue that is played by its name is a line of a playable character: a voice's name, and the game's group for
// players' voices. The game may play it in the other language, and a mod may have loaded only that one's bank. While the loader is
// at work for longer than 4 ms (hod.sound's own lookup waits as long): no, and the line fades this once.
bool PlayersLine(PPCContext& ctx, uint8_t* base, std::string_view cue) {
  const Name name = Split(cue);
  if (name.line.empty()) return false;
  if (ScriptTag(name.tag)) return true;
  const std::string other = (cue[2] == 'J' ? "VX_" : "VXJ_") + std::string(cue.substr(cue[2] == 'J' ? 4 : 3));
  const PPCContext saved = ctx;
  Sound sound;
  const uint32_t loader = L(base, kLoaderMutex);
  ctx.r3.u64 = loader;
  ctx.r4.s64 = 4;
  if (loader != 0) sub_82657AA8(ctx, base);
  if (loader != 0 && (ctx.r3.u32 == 0 || ctx.r3.u32 == 0x80)) {  // (taken; taken after its owner ended)
    sound = SoundOf(base, cue);
    if (sound.has < 0) sound = SoundOf(base, other);
    ctx.r3.u64 = loader;
    sub_82657AB0(ctx, base);
  }
  ctx = saved;
  return PlayerVoice(sound.category);
}

void SetVolume(PPCContext& ctx, uint8_t* base, uint32_t handle, float gain) {
  const uint32_t sp = ctx.r1.u32, frame = (sp - 0x200) & ~0xFu, order = frame + 0x50;
  std::memset(P(base, order), 0, sc::kOrderBytes);
  S(base, frame, sp);
  S(base, order, 0x80000005);
  S(base, order + 4, handle);
  uint32_t v;
  std::memcpy(&v, &gain, 4);
  S(base, order + 0x98, v);
  ctx.r1.u64 = frame;
  ctx.r3.u64 = order;
  sub_825CCDE0(ctx, base);
  ctx.r1.u64 = sp;
}

// "Local": the volume of a line that was just started at (x, y) and has no block.
void Fade(PPCContext& ctx, uint8_t* base, uint32_t handle, float x, float y) {
  const PPCContext saved = ctx;
  {
    Locked ring(ctx, base, sc::kRingMutex);
    const std::string cue = CueOf(ctx, base, handle);
    const Name name = Split(cue);
    if (!name.line.empty() && !ToEverybody(name.line) && !ModTag(name.tag) && SoundOf(base, cue).has == 0) {
      const float gain = Gain(L(base, kZoom), std::hypot(x - F(base, kListener), y - F(base, kListener + 4)));
      if (gain < 1) SetVolume(ctx, base, handle, gain);
    }
  }
  ctx = saved;
}

}  // namespace

void SetChoice(std::string_view text) { g_choice.store(ChoiceOf(text), std::memory_order_relaxed); }

}  // namespace hod::voices

// sub_82453960(character's part r3, line r4; -1: stop): plays a line of a playable character at its place, and keeps the
// sound's handle.
PORT_FUNC(sub_82453960) {
  using namespace hod::voices;
  const Choice choice = g_choice.load(std::memory_order_relaxed);
  if (choice == Choice::kDefault) {
    __imp__sub_82453960(ctx, base);
    return;
  }
  if (choice == Choice::kEverywhere) {
    t_line = true;
    __imp__sub_82453960(ctx, base);
    t_line = false;
    return;
  }
  const uint32_t who = ctx.r3.u32, before = L(base, who + kPlayerVoice);
  __imp__sub_82453960(ctx, base);
  const uint32_t handle = L(base, who + kPlayerVoice);
  if (handle != before && handle != kNone) Fade(ctx, base, handle, F(base, who + kPlayerX), F(base, who + kPlayerY));
}

// sub_82239218(name r3, x r4, y r5, force r6): plays a cue by name at a place. Here only for "everywhere": the lines of
// sub_82453960, and the players' voices a script plays.
PORT_FUNC(sub_82239218) {
  using namespace hod::voices;
  if (g_choice.load(std::memory_order_relaxed) == Choice::kEverywhere) {
    const char* cue = reinterpret_cast<const char*>(P(base, ctx.r3.u32));
    if (t_line || (ctx.r3.u32 != 0 && PlayersLine(ctx, base, {cue, strnlen(cue, 0x40)}))) {
      const Spot at = Beside(ctx.r4.s32, ctx.r5.s32, F(base, kListener), F(base, kListener + 4));
      ctx.r4.s64 = at.x;
      ctx.r5.s64 = at.y;
    }
  }
  __imp__sub_82239218(ctx, base);
}
