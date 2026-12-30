// OpenHoD: colors that arrive in the middle of a stage (palette_late_game.h). Game thread only.
//
// Numbers of the game (title update 2), read in the code (CUSTOM_PALETTE_RE_MEMORY.md in the notes):
// - The character table object +20: the players' handles by slot; sub_8245CD58(handle) the live player or 0; player +48 its sprite.
// - A sprite's palette: byte +0 is 0 once it is loaded, +12 the resource, +36 its palette holder, holder +8 the palette record, record
//   +8 its name (what sub_823CBD10 looks the texture up by), record +40 the material {+4 the texture, +8 u16 width}.
// - sub_826163F0(texture, 1, 1, &{16384, 16384, texels}) writes all 4096 texels.
#include "palette_late_game.h"

#include <cstring>
#include <map>
#include <optional>
#include <string>
#include <vector>

#include "../bus.h"
#include "../chars/current.h"
#include "../chars/looks.h"
#include "../chars/looks_stage.h"
#include "../chars/palette_game.h"
#include "../guestaddr.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>

#include "harmonyrecomp_funcs.h"
#endif

extern "C" REX_FUNC(sub_8245CD58);  // (handle) -> the live player or 0
extern "C" REX_FUNC(sub_825FC4B0);  // the game's allocator (heap, size, 0)
extern "C" REX_FUNC(sub_825FC588);  // and its free
extern "C" REX_FUNC(sub_826163F0);  // a texture's texels written

namespace hod::chars::palette::late {
namespace {

constexpr uint32_t kPlayerList = 20, kSlots = 6, kSprite = 48;
constexpr uint32_t kHeapHolder = 0x828F5778;  // +4: the heap
constexpr uint32_t kTexels = 4096 * 4, kWidth = 4096;

uint32_t L32(const uint8_t* b, uint32_t a) { return current_detail::L32(b, a); }
void P32(uint8_t* b, uint32_t a, uint32_t v) {
  v = __builtin_bswap32(v);
  std::memcpy(::hod::GuestAt(b, a), &v, 4);
}

uint32_t Call(PPCContext& ctx, uint8_t* base, PPCFunc* fn, uint32_t r3, uint32_t r4 = 0, uint32_t r5 = 0, uint32_t r6 = 0) {
  const PPCContext saved = ctx;
  ctx.r3.u64 = r3, ctx.r4.u64 = r4, ctx.r5.u64 = r5, ctx.r6.u64 = r6;
  fn(ctx, base);
  const uint32_t out = ctx.r3.u32;
  const auto fpscr = ctx.fpscr;
  ctx = saved;
  ctx.fpscr = fpscr;
  return out;
}

// What was written for a slot, for the Late with this number.
struct Written {
  uint64_t number = 0;
  uint32_t record = 0, texture = 0;
  bool colored = false;           // with the player's colors
  std::optional<Colors> colors;   // they came (kept: their sender may go while the stage runs)
};
std::map<uint32_t, Written> g_written;

// The palette record `name` starts with this file name's stem, whole: "v0123456789" or "v0123456789.col", any case.
bool Named(const uint8_t* base, uint32_t at, const std::string& stem) {
  for (size_t i = 0; i < stem.size(); ++i) {
    char c = char(base[at + i]);
    if (c >= 'A' && c <= 'Z') c = char(c - 'A' + 'a');
    if (c != stem[i]) return false;
  }
  const char end = char(base[at + stem.size()]);
  return !end || end == '.';
}

// The loaded palette of the player's own body in `slot`, when it is the pair named `stem`: the shared body's palette, or another
// player's, is never written. 0: not there (yet).
uint32_t TextureOf(PPCContext& ctx, uint8_t* base, uint32_t slot, const std::string& stem, uint32_t* record) {
  const uint32_t table = L32(base, kTableGlobal), list = table ? L32(base, table + kPlayerList) : 0;
  const uint32_t handle = list && slot < kSlots ? L32(base, list + 4 * slot) : 0;
  const uint32_t player = handle ? Call(ctx, base, &sub_8245CD58, handle) : 0;
  const uint32_t sprite = player ? L32(base, player + kSprite) : 0;
  if (!sprite || base[sprite]) return 0;
  const uint32_t resource = L32(base, sprite + 12), holder = resource ? L32(base, resource + 36) : 0;
  const uint32_t rec = holder ? L32(base, holder + 8) : 0, material = rec ? L32(base, rec + 40) : 0;
  if (!material || !Named(base, rec + 8, stem)) return 0;
  if ((uint32_t(base[material + 8]) << 8 | base[material + 9]) != kWidth) return 0;
  *record = rec;
  return L32(base, material + 4);
}

bool Write(PPCContext& ctx, uint8_t* base, uint32_t texture, const std::vector<uint8_t>& texels) {
  if (texels.size() != kTexels) return false;
  const uint32_t at = Call(ctx, base, &sub_825FC4B0, L32(base, kHeapHolder + 4), kTexels + 16);
  if (!at) return false;
  P32(base, at, kTexels), P32(base, at + 4, kTexels), P32(base, at + 8, at + 16);
  std::memcpy(::hod::GuestAt(base, at + 16), texels.data(), kTexels);
  Call(ctx, base, &sub_826163F0, texture, 1, 1, at);
  Call(ctx, base, &sub_825FC588, at);
  return true;
}

void One(PPCContext& ctx, uint8_t* base, const looks::Late& l) {
  Written& w = g_written[l.slot];
  if (w.number != l.number) w = Written{}, w.number = l.number;
  if (!w.colors)
    Read([&](const Set& set) {
      const auto s = set.Content(l.look);
      // (another base than the lobby said: the game's row isn't the palette's, the base color stays)
      if (s && s->character == l.character && s->base == l.base) w.colors = s->colors;
    });
  const std::string stem = LateStem(l.slot, l.character, l.base);
  if (stem.empty()) return;
  uint32_t record = 0;
  const uint32_t texture = TextureOf(ctx, base, l.slot, stem, &record);
  if (!texture) return;
  // (written without colors too: a texture the game kept from another stage may hold that stage's)
  if (record == w.record && texture == w.texture && w.colored == w.colors.has_value()) return;
  if (!Write(ctx, base, texture, LateTexels(l.slot, l.character, l.base, w.colors ? *w.colors : Colors{}))) return;
  w.record = record, w.texture = texture, w.colored = w.colors.has_value();
  if (w.colored) looks::LateColored(l);
}

bus::Result OnStageUpdate(bus::HookCall&, void*) {
#if !defined(HOD_PORT_TEST)
  const auto t = rex::ppc::GetBoundThread();
  if (t.ctx && t.base) Step(*t.ctx, t.base);
#endif
  return bus::Result::kContinue;
}

bool Gate(const bus::HookCall&, void*) { return looks::AnyLate(); }

}  // namespace

void Step(PPCContext& ctx, uint8_t* base) {
  for (const looks::Late& l : looks::Lates()) One(ctx, base, l);
}

void Arm() {
  static bus::Owner* owner = nullptr;
  if (owner) return;
  owner = bus::RegisterOwner("palettes that come late");
  bus::Subscribe(HookId::StageUpdate, owner, 40, &OnStageUpdate, nullptr, &Gate);
}

}  // namespace hod::chars::palette::late
