// OpenHoD: Character Select's voice for mod characters, the game side (selvoice_game.h).
#include "selvoice_game.h"

#include <atomic>
#include <chrono>
#include <cstring>
#include <map>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "../behaviour/bh_guestcall.h"
#include "../behaviour/bh_host.h"
#include "../behaviour/proxy/enemyai/hodai_sound.h"
#include "../bus.h"
#include "../hooks_gen.h"
#include "../ids/ids_game.h"
#include "../ports/port_common.h"
#include "chars.h"
#include "select.h"
#include "selvoice.h"

extern "C" REX_FUNC(sub_8259B9C0);  // (package table, number) -> the package's record (+0 its mount, char[0x24]) or 0
extern "C" REX_FUNC(sub_82590680);  // (path, kind, group) -> 1, 0: no memory
extern "C" REX_FUNC(sub_82590878);  // the loader starts on what was queued
extern "C" REX_FUNC(sub_82590788);  // (group, kind): unload requests for the group's banks of that kind; 0: no room
extern "C" REX_FUNC(sub_82591CB8);  // (sound category) -> 1 while one of its sounds plays
// The play by name (name, 0). The game's own one, under the voice-language hook (features.h behaviour_vl_play): the cue
// given here is already the one for the character's language.
extern "C" REX_FUNC(__imp__sub_82591818);
extern "C" REX_FUNC(__imp__sub_823DC320);

namespace hod::chars::selvoice {
namespace {

using hod::port::L32;
using hod::port::L8;

constexpr uint32_t kPackageTable = 0x8291D9D4;
constexpr uint32_t kVoiceLanguage = 0x8291CB84;                    // 0 English, 1 Japanese
constexpr uint32_t kGameState = 0x82933588, kGsTrial = 19280;      // u8: no full licence (sub_82224210) [code]
constexpr uint32_t kGroup = 3, kVoices = 17;                       // the sound group (selvoice.h); the voice category
constexpr uint32_t kTextBytes = 0x100;

struct Line {
  Bank bank;
  std::string cue;  // empty: none in this language
};
struct Voice {
  Line en, ja;  // (each language is in a bank of its own)
};
std::map<Uuid, Voice> g_voices;  // (written by Arm only)
std::atomic<bool> g_armed{false};
// The select's confirm and the frame end both run on the game's main thread.
Player g_player;
uint32_t g_text = 0;  // guest memory for one path or cue name (the game copies it)

uint64_t Now() {
  return uint64_t(std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch())
                      .count());
}

struct Guest final : Game {
  PPCContext& ctx;
  uint8_t* base;
  Guest(PPCContext& c, uint8_t* b) : ctx(c), base(b) {}

  // False when the call could not be made.
  template <size_t N>
  bool Call(PPCFunc* fn, const uint64_t (&args)[N], uint32_t* r3) {
    uint64_t r = 0;
    if (!behaviour::CallGuest(ctx, base, reinterpret_cast<void (*)(void*, uint8_t*)>(fn), args, int(N), &r, nullptr,
                              nullptr, nullptr, nullptr, 0))
      return false;
    if (r3) *r3 = uint32_t(r);
    return true;
  }
  uint32_t Text(const std::string& s) {
    if (!g_text)
      if (auto* runtime = REX_RUNTIME()) g_text = runtime->GetGuestHeap().SystemHeapAlloc(kTextBytes);
    if (!g_text || s.size() >= kTextBytes) return 0;
    std::memcpy(base + hodsnd::host(g_text), s.c_str(), s.size() + 1);
    return g_text;
  }
  auto Lists() {
    auto ok = [b = base](uint32_t a, uint32_t n) { return behaviour::ProbeGuest(b, a, n); };
    return hodsnd::Game<decltype(ok)>{base, ok};
  }

  std::string Path(const Bank& b) override {
    const uint32_t table = L32(base, kPackageTable);
    uint32_t rec = 0;
    const uint64_t args[2] = {table, b.package};
    if (!table || !Call(&sub_8259B9C0, args, &rec) || !rec) return {};
    const uint32_t at = hodsnd::host(rec);
    std::string mount;
    for (uint32_t k = 0; k < 0x23 && L8(base, at + k); ++k) mount += char(L8(base, at + k));
    return mount.empty() ? std::string() : mount + ":\\data\\sound\\" + b.name;
  }
  bool Queue(uint32_t kind, const std::string& path) override {
    const uint32_t at = Text(path);
    if (!at) return false;  // (the loader's lists grow: ports/soundlists.h; it refuses only without memory)
    const uint64_t args[3] = {at, kind, kGroup};
    uint32_t r3 = 0;
    if (!Call(&sub_82590680, args, &r3) || !r3) return false;
    if (kind == 1) REXLOG_INFO("openhod: select voice: {} queued", path);
    return true;
  }
  void Kick() override {
    const uint64_t args[1] = {0};
    Call(&sub_82590878, args, nullptr);
  }
  bool Unload() override {
    bool all = true;
    for (uint32_t kind = 1; kind <= 2 && all; ++kind) {
      const uint64_t args[2] = {kGroup, kind};
      uint32_t r3 = 0;
      all = Call(&sub_82590788, args, &r3) && (r3 & 0xFF);
    }
    Kick();
    return all;
  }
  bool Loaded(const std::string& path) override {
    auto g = Lists();
    return g.in_list(hodsnd::kSbCap, hodsnd::kSbPtr, (path + ".xsb").c_str()) &&
           g.in_list(hodsnd::kWbCap, hodsnd::kWbPtr, (path + ".xwb").c_str());
  }
  bool Idle() override { return L32(base, hodsnd::kLive) == 0; }
  bool VoicePlaying() override {
    const uint64_t args[1] = {kVoices};
    uint32_t r3 = 0;
    return !Call(&sub_82591CB8, args, &r3) || (r3 & 0xFF);
  }
  void Play(const std::string& cue) override {
    const uint32_t at = Text(cue);
    const uint64_t args[2] = {at, 0};
    uint32_t r3 = 0xFFFFFFFFu;
    const bool ok = at && Call(&__imp__sub_82591818, args, &r3);
    REXLOG_INFO("openhod: select voice: {} {}", cue, ok && r3 != 0xFFFFFFFFu ? "played" : "not played (its cue isn't loaded, or no cue slot is free)");
  }
  void Log(const std::string& line) override { REXLOG_INFO("openhod: {}", line); }
};

// What a character says in the language set now. nullptr: nothing declared, or its behaviour script plays a voice of its
// own (right after the game's function: features.h behaviour_select_voice).
const Line* LineOf(uint8_t* base, uint32_t run, const Uuid& u) {
  const auto it = g_voices.find(u);
  if (it == g_voices.end()) return nullptr;
  int language = int(L32(base, kVoiceLanguage));
  if (behaviour::ScriptSelectVoice(ids::Format(u).c_str(), int32_t(run), &language)) return nullptr;
  return language == 1 && !it->second.ja.cue.empty() ? &it->second.ja : &it->second.en;
}

bool StageRunning(Guest& g) {
  uint32_t manager = 0;
  float elapsed = 0;
  return g.Lists().stage_running(&manager, &elapsed);
}

bus::Result OnFrameEnd(bus::HookCall&, void*) {
  Uuid cursor;
  if (!g_armed.load(std::memory_order_acquire)) return bus::Result::kContinue;
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (!bound.ctx || !bound.base) return bus::Result::kContinue;
  const bool open = select::Cursor(bound.base, &cursor);
  if (!open && !g_player.Busy()) [[likely]]
    return bus::Result::kContinue;
  Guest g(*bound.ctx, bound.base);
  // (the trial's "buy the game" screen has a bank of the group: nothing there)
  if (StageRunning(g) || L8(bound.base, kGameState + kGsTrial)) {
    g_player.Forget();
    return bus::Result::kContinue;
  }
  uint32_t run = 0;
  const Line* v = open && !cursor.IsNil() && Global().Lookup(cursor, &run) && !IsOfficialId(run)
                      ? LineOf(bound.base, run, cursor)
                      : nullptr;
  g_player.Tick(g, open, v ? &v->bank : nullptr, Now());
  return bus::Result::kContinue;
}

// After the game's own select voice (nothing for a mod character): the declared one.
void OnConfirm(uint8_t* base, uint32_t run) {
  if (!g_armed.load(std::memory_order_acquire) || IsOfficialId(run)) return;
  Uuid u;
  if (!Global().UuidOfRun(run, &u)) return;
  if (const Line* v = LineOf(base, run, u)) g_player.Confirm(v->bank, v->cue, Now());
}

}  // namespace

void Arm(bool title_update) {
  if (!title_update) return;
  // (the SDK's Restart launches again in this process: new guest memory, the packages read anew)
  g_armed.store(false, std::memory_order_release);
  g_text = 0;
  g_player = Player{};
  g_voices.clear();
  for (const auto& d : ids::DeclaredSelectVoices())
    g_voices.emplace(d.character, Voice{{{d.package, d.decl.bank}, d.decl.cue}, {{d.package, d.decl.bank_ja}, d.decl.cue_ja}});
  if (g_voices.empty()) return;
  REXLOG_INFO("openhod: select voice: {} mod character(s) have one", g_voices.size());
  static bool subscribed = false;
  if (!subscribed) bus::Subscribe(HookId::ApiFrameEnd, bus::RegisterOwner("selvoice"), 60, &OnFrameEnd);
  subscribed = true;
  g_armed.store(true, std::memory_order_release);
}

}  // namespace hod::chars::selvoice

// (ported for the behaviour engine's source hook, which keeps the game's name: gen_bh_hooks.py PORTED)
extern "C" REX_FUNC(openhod_port_sub_823DC320) {
  const uint32_t run = ctx.r3.u32;
  __imp__sub_823DC320(ctx, base);
  hod::chars::selvoice::OnConfirm(base, run);
}
