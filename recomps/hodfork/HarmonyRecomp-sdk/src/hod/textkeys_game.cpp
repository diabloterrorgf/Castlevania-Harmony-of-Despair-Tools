// openhod: the text lookup sub_825B3890 ported (textkeys.h): the ids of the mod text table and the fork's own texts answered in source, every other
// id the game's own lookup with banks for every package number (ports/textbank.h), and each id the game has no string for noted (logged once, listed by text.missing).
// The behaviour hub's source hook (bh_hooks_gen.inc, gen_bh_hooks.py PORTED) runs this as the game's own function:
// with no feature on the hook, directly; with one, as the end of its chain (its item names answer first).
#include <atomic>

#include "ports/match_page.h"
#include "ports/port_common.h"
#include "textkeys.h"

REX_EXTERN(openhod_text_lookup);  // the game's text lookup (ports/textbank_ports.cpp)
REX_EXTERN(__imp__XGetLanguage);  // the kernel's language (the game's text banks follow it) [inferred]

namespace {

using hod::port::L32;
using hod::port::S8;
namespace tk = hod::textkeys;

std::atomic<int> g_lang{-1};
std::atomic<int> g_cut_logged{0};

// The language the table answers in: XGetLanguage's, asked once (on a copy of the context: it answers in r3 and may
// use the other volatile registers, which hold the lookup's arguments).
int GameLang(PPCContext& ctx, uint8_t* base) {
  int l = g_lang.load(std::memory_order_relaxed);
  if (l >= 0) return l;
  PPCContext c = ctx;
  __imp__XGetLanguage(c, base);
  l = tk::LangOfXLanguage(c.r3.u32);
  g_lang.store(l, std::memory_order_relaxed);
  PORT_LOG("openhod: textkeys: mod text in %s (XGetLanguage %u)", tk::LangName(l), c.r3.u32);
  return l;
}

// The lookup's caller's own caller: the caller's frame (r1 at the lookup's entry) holds its back chain at +0, and the
// caller saved its LR at back chain - 8 before its stwu (823DC188, 825B3598 and 82481CD0 all do: mflr r12 / stw
// r12,-8(r1)). 0 when the chain does not look like a stack frame.
uint32_t CallerOfCaller(uint8_t* base, uint32_t sp) {
  if (sp < 0x10000u || sp > 0xFFFE0000u || (sp & 3)) return 0;
  const uint32_t back = L32(base, sp);
  if (back <= sp || back - sp > 0x10000u || (back & 3)) return 0;
  return L32(base, back - 8);
}

}  // namespace

extern "C" REX_FUNC(openhod_port_sub_825B3890) {
  const uint32_t id = hod::matchpage::TextId((ctx.r6.u32 & 0x3FFu) << 22 | (ctx.r7.u32 & 0x3Fu) << 16 | (ctx.r8.u32 & 0xFFFFu));
  const uint32_t buf = ctx.r4.u32, size = ctx.r5.u32;
  if (((id & 0xFFFF0000u) == tk::kBase || (id & 0xFFFF0000u) == tk::kForkBase) && buf >= 0x10000u && size) {
    char text[tk::kMaxText + 1];
    const size_t room = size < sizeof text ? size : sizeof text;
    const int code = tk::Answer(id, GameLang(ctx, base), text, room);
    if (code >= 0) {
      for (size_t i = 0;; ++i) {
        S8(base, buf + static_cast<uint32_t>(i), static_cast<uint8_t>(text[i]));
        if (!text[i]) break;
      }
      if (code == 1 && g_cut_logged.fetch_add(1, std::memory_order_relaxed) < 16)
        PORT_LOG("openhod: textkeys: id 0x%08X cut to the caller's %u bytes (caller 0x%08X)", id, size,
                 static_cast<uint32_t>(ctx.lr));
      ctx.r3.u64 = 0;  // (found: a cut string still shows, the game's "too long" would show nothing)
      return;
    }
  }
  const uint32_t caller = static_cast<uint32_t>(ctx.lr), caller2 = CallerOfCaller(base, ctx.r1.u32);
  openhod_text_lookup(ctx, base);
  if (ctx.r3.u32 != 0) {
    bool log = false;
    tk::NoteMiss(id, ctx.r3.u32, caller, caller2, &log);
    if (log)
      PORT_LOG("openhod: text: id 0x%08X has no string (code %u: %s; caller 0x%08X, its caller 0x%08X)", id,
               ctx.r3.u32,
               ctx.r3.u32 == 1   ? "too long for the buffer"
               : ctx.r3.u32 == 2 ? "no such string"
               : ctx.r3.u32 == 3 ? "no such file"
                                 : "other",
               caller, caller2);
  }
}
