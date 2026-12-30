//@game-copies 8b4cfe4e89ff2f255fad35af28aed485e5efa619a4b5dfefb3d0947f91eaae6c
// openhod: wide positions in the type-10 boss messages (OPENHOD_NETPOS_DESIGN.md §1.2 second bullet, §1.5;
// T-recomp-fork-limit-net-positions). Bosses: asyu, brau, fafni (Gergoth), last (Menace), puppet, death.
//
// Stock, each of these messages carries a position as one packed word (sub_8243F648: x and y as u16 tenths, wrapping
// at 6553.6 px). The ports keep the stock payload byte for byte (the packed word still holds its stock value, and the
// object's own send buffer is filled exactly as stock) and append one 8-byte hod::net::NetPos per packed word, in
// packing order, after the stock payload: the message grows by 8 per position. Receivers read the position from the
// tail instead of unpacking the word; nothing else in a receiver moves.
//
// - Senders whose buffer is inside the object with live fields right after it (asyu, brau, fafni, last) send a copy
//   of the stock payload plus the tail from a frame pushed on the guest stack for the send (SendFromStack). puppet
//   and death own 256 / 260-byte buffers that the stock kinds use 14 / 15 bytes of: the tail is appended in place.
// - fafni, puppet and death decode straight from the payload: the handler reads the tail. asyu, brau and last copy
//   the payload into a record in the object and decode it later under the same lock; the record has no room, so the
//   receive also posts the position to hod::net::GameMailbox() (object, record field) and the decoder takes it with
//   its record copy. The record's pending flag, set by the same receive, keeps the pair fresh.
// - A position is used only if it agrees with the stock word (same low 16 bits of the tenths); else, and for a
//   message without the tail length, the receiver decodes the stock word (protocol v2 makes that not happen).
// - Stock quirks kept: last never stores its own position (its decoder writes 0,0 from a record word nothing
//   writes); puppet kind 7's hit point is ignored by the receive; puppet kind 2's "len > 9" rule applies to the
//   stock length.
//
// The functions are copies of the generated code (title update 2, src/hod/tests/gen/netpos_type10.inc), kept in
// the generated statement form so every float, flag and register the game relies on stays exact; each change is a
// line marked `// netpos:`. src/hod/tests/test_netpos_type10.cpp runs each pair against the generated originals.
//
// HOD_PORT_TEST builds the file for that test: plain C functions instead of hooks.
#include <climits>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <optional>

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#include <rex/ppc/vmx.h>
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
#else
#include "harmonyrecomp_pch.h"
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

#include "mailbox.h"
#include "netpos.h"

// The game functions the ports call (generated code, or the other ports of this file).
extern "C" {
REX_FUNC(sub_82224210); REX_FUNC(sub_82228D38); REX_FUNC(sub_822328E8); REX_FUNC(sub_82246DF0);
REX_FUNC(sub_82247990); REX_FUNC(sub_8224E4E8); REX_FUNC(sub_8225AFA0); REX_FUNC(sub_8225CEC0);
REX_FUNC(sub_82261E40); REX_FUNC(sub_82266A00); REX_FUNC(sub_82268290); REX_FUNC(sub_8229A6A8);
REX_FUNC(sub_8229A9F8); REX_FUNC(sub_8229CE08); REX_FUNC(sub_8229FDB0); REX_FUNC(sub_822B9C70);
REX_FUNC(sub_822BBB88); REX_FUNC(sub_822BBF78); REX_FUNC(sub_822BC260); REX_FUNC(sub_822BD550);
REX_FUNC(sub_822BD7C8); REX_FUNC(sub_822BD880); REX_FUNC(sub_822BE200); REX_FUNC(sub_822BE840);
REX_FUNC(sub_822BEBB0); REX_FUNC(sub_822BF498); REX_FUNC(sub_822C01F8); REX_FUNC(sub_822C0AA8);
REX_FUNC(sub_822C0F58); REX_FUNC(sub_822C1718); REX_FUNC(sub_822C1D60); REX_FUNC(sub_822C25E0);
REX_FUNC(sub_822C4F28); REX_FUNC(sub_822C57D8); REX_FUNC(sub_822C6498); REX_FUNC(sub_822C6888);
REX_FUNC(sub_82340028); REX_FUNC(sub_823C70A8); REX_FUNC(sub_8243F648); REX_FUNC(sub_8243F6D0);
REX_FUNC(sub_82440E68); REX_FUNC(sub_82440EC0); REX_FUNC(sub_82440F20); REX_FUNC(sub_82441518);
REX_FUNC(sub_82441B00); REX_FUNC(sub_82441F48); REX_FUNC(sub_8245CCE8); REX_FUNC(sub_82599F08);
REX_FUNC(sub_825C07C8); REX_FUNC(sub_825C08C8); REX_FUNC(sub_825C09A8); REX_FUNC(sub_825C1CC0);
REX_FUNC(sub_825FC4B0);
REX_FUNC(rexshim_memcpy); REX_FUNC(__imp__RtlEnterCriticalSection); REX_FUNC(__imp__RtlLeaveCriticalSection);
REX_FUNC(__savegprlr_21); REX_FUNC(__savegprlr_23); REX_FUNC(__savegprlr_24); REX_FUNC(__savegprlr_25);
REX_FUNC(__savegprlr_26); REX_FUNC(__savegprlr_27); REX_FUNC(__savegprlr_28); REX_FUNC(__savegprlr_29);
REX_FUNC(__restgprlr_21); REX_FUNC(__restgprlr_23); REX_FUNC(__restgprlr_24); REX_FUNC(__restgprlr_25);
REX_FUNC(__restgprlr_26); REX_FUNC(__restgprlr_27); REX_FUNC(__restgprlr_28); REX_FUNC(__restgprlr_29);
REX_FUNC(__savefpr_28); REX_FUNC(__restfpr_28);
}
// Ports of this file that other ports call.
PORT_FUNC(sub_82290B58);
PORT_FUNC(sub_822BC028);

namespace t10 {

using hod::net::NetPos;

// Mailbox fields (the record word each position belongs to, as an object offset).
inline constexpr u32 kAsyuPos = 62384;    // asyu record 62376 + 8 (payload +8)
inline constexpr u32 kBrauOwn = 62448;    // brau record (payload +12)
inline constexpr u32 kBrauPoint = 62460;  // brau record (payload +28)
inline constexpr u32 kLastPoint = 63472;  // last record (payload +20)

using hod::net::FromStockWord;
using hod::net::Matches;

// The position packed in `word`, read from the message's wide tail: entry i of n, after the stock_len stock bytes.
// A message without the tail length (a stock sender), or a tail that does not belong to the word, gives the word.
inline NetPos TailOr(u8* base, u32 payload, u32 len, u32 stock_len, u32 n, u32 i, u32 word) {
  if (n != 0 && i < n && len == stock_len + hod::net::kWireSize * n) {
    const NetPos p = hod::net::Load(REX_RAW_ADDR(payload + stock_len + hod::net::kWireSize * i));
    if (Matches(p, word)) return p;
  }
  return FromStockWord(word);
}

// Receive -> decoder hand-over (deferred decoders).
inline void Post(u32 obj, u32 field, NetPos p) { hod::net::GameMailbox().Put(obj, field, p); }
inline std::optional<NetPos> Take(u32 obj, u32 field) { return hod::net::GameMailbox().Get(obj, field); }
inline NetPos Resolve(const std::optional<NetPos>& m, u32 word) {
  return (m && Matches(*m, word)) ? *m : FromStockWord(word);
}

// puppet kind 2: 9 bytes stock (one point) or 14 (two points); wide 17 or 30.
struct Kind2Len {
  u32 stock_len = 0, n = 0;
};
inline Kind2Len PuppetKind2(u32 len) {
  if (len == 9 + hod::net::kWireSize) return {9, 1};
  if (len == 14 + 2 * hod::net::kWireSize) return {14, 2};
  return {len, 0};
}

// The wide positions of one send: the packer's input (two f32 at r4) at each sub_8243F648 call, in order.
struct Tail {
  NetPos pos[4];
  u32 n = 0;
  void Add(PPCContext& ctx, u8* base) {
    u32 bx, by;
    std::memcpy(&bx, REX_RAW_ADDR(ctx.r4.u32), 4);
    std::memcpy(&by, REX_RAW_ADDR(ctx.r4.u32 + 4), 4);
    bx = __builtin_bswap32(bx);
    by = __builtin_bswap32(by);
    float x, y;
    std::memcpy(&x, &bx, 4);
    std::memcpy(&y, &by, 4);
    if (n < 4) pos[n++] = NetPos::Encode(x, y);
  }
  void StoreAt(u8* p) const {
    for (u32 i = 0; i < n; ++i) hod::net::Store(p + hod::net::kWireSize * i, pos[i]);
  }
};

// sub_82441518(r3 type, r4 payload, r5 len, r6 dest) with the payload copied into a frame pushed below r1 and the
// tail appended: r1 + 0 back chain, the payload at r1 + 80 (above the area a callee may use, as the game's own
// frames place their locals). The object's buffer is left exactly as the stock code wrote it.
inline void SendFromStack(PPCContext& ctx, u8* base, const Tail& tail) {
  constexpr u32 kLocals = 80;
  const u32 len = ctx.r5.u32, src = ctx.r4.u32, sp = ctx.r1.u32;
  const u32 wide = len + hod::net::kWireSize * tail.n;
  const u32 frame = (kLocals + wide + 15) & ~15u;
  const u32 nsp = sp - frame;
  const u32 chain = __builtin_bswap32(sp);
  std::memcpy(REX_RAW_ADDR(nsp), &chain, 4);
  std::memmove(REX_RAW_ADDR(nsp + kLocals), REX_RAW_ADDR(src), len);
  tail.StoreAt(REX_RAW_ADDR(nsp + kLocals + len));
  ctx.r1.u64 = nsp;
  ctx.r4.u64 = nsp + kLocals;
  ctx.r5.u64 = wide;
  sub_82441518(ctx, base);
  ctx.r1.u64 = sp;
}

// The same with the tail appended in the object's own send buffer (room bytes; the stock kinds use at most 15).
inline void SendInPlace(PPCContext& ctx, u8* base, const Tail& tail, u32 room) {
  const u32 len = ctx.r5.u32;
  const u32 wide = len + hod::net::kWireSize * tail.n;
  if (wide > room) {
    SendFromStack(ctx, base, tail);
    return;
  }
  tail.StoreAt(REX_RAW_ADDR(ctx.r4.u32 + len));
  ctx.r5.u64 = wide;
  sub_82441518(ctx, base);
}

}  // namespace t10


// 82261D20: asyu kind 0 send (len 16). netpos: the packed own +88/+92 also goes wide in a tail at +16 (len 24),
// sent from a stack copy: the object buffer (62528) has live fields right after it.
PORT_FUNC(sub_82261D20) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_82261D20 2 50
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_82261D20 52 94
	t10::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_82261D20 147 18
}

// 82261A80: asyu receive. netpos: kind 0 (copied to the record 62376 for the decoder) also posts the tail's
// position to the mailbox (object, 62384). Kind 1 has no position.
PORT_FUNC(sub_82261A80) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r4.u32, np_len = ctx.r5.u32;  // netpos: the message, for the tail
//@game default sub_82261A80 2 356
	t10::Post(ctx.r27.u32, t10::kAsyuPos, t10::TailOr(base, np_payload, np_len, 16, 1, 0, ctx.r11.u32));  // netpos: the record's position, wide, for the decoder
//@game default sub_82261A80 358 26
}

// 82260908: asyu decoder. netpos: the snap to +88/+92 decodes the wide position the receive posted (taken with
// the record copy, under the same lock), else the stock word.
PORT_FUNC(sub_82260908) {
	REX_FUNC_PROLOGUE();
	std::optional<hod::net::NetPos> np_wide;
	hod::net::NetPos np_pos{};
//@game default sub_82260908 2 53
	np_wide = t10::Take(ctx.r31.u32, t10::kAsyuPos);  // netpos: the receive's wide position, with the record copy
//@game default sub_82260908 55 150
	np_pos = t10::Resolve(np_wide, ctx.r11.u32);  // netpos
//@game default sub_82260908 205 31
	ctx.f13.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_82260908 237 4
	ctx.f0.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_82260908 242 303
}

// 82269360: brau kind 1 send (len 32). netpos: tail +32 own (+88/+92), +40 AI point (62764/62768), len 48, sent
// from a stack copy (the buffer 62404 is followed by the receive record).
PORT_FUNC(sub_82269360) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_82269360 2 174
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_82269360 176 31
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_82269360 207 65
	t10::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_82269360 273 132
}

// 822707E0: brau receive. netpos: kind 1 posts both tail positions (record 62448 own, 62460 point) to the
// mailbox. Kind 2 has no position.
PORT_FUNC(sub_822707E0) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r4.u32, np_len = ctx.r5.u32;  // netpos: the message, for the tail
//@game default sub_822707E0 2 183
	t10::Post(ctx.r31.u32, t10::kBrauOwn, t10::TailOr(base, np_payload, np_len, 32, 2, 0, ctx.r25.u32));  // netpos
//@game default sub_822707E0 185 4
	t10::Post(ctx.r31.u32, t10::kBrauPoint, t10::TailOr(base, np_payload, np_len, 32, 2, 1, ctx.r23.u32));  // netpos
//@game default sub_822707E0 189 18
}

// 82270958: brau decoder. netpos: own -> 62816/62820 and point -> 62764/62768 decode the mailbox positions.
PORT_FUNC(sub_82270958) {
	REX_FUNC_PROLOGUE();
	std::optional<hod::net::NetPos> np_wide;
	hod::net::NetPos np_pos{};
	std::optional<hod::net::NetPos> np_wide2;
	hod::net::NetPos np_pos2{};
//@game default sub_82270958 2 74
	np_wide = t10::Take(ctx.r31.u32, t10::kBrauOwn);  // netpos: the receive's wide positions, with the record copy
	np_wide2 = t10::Take(ctx.r31.u32, t10::kBrauPoint);
//@game default sub_82270958 76 35
	np_pos = t10::Resolve(np_wide, ctx.r11.u32);  // netpos: own position (record 62448)
	np_pos2 = t10::Resolve(np_wide2, ctx.r10.u32);  // netpos: AI point (record 62460)
//@game default sub_82270958 111 102
	ctx.f13.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_82270958 214 4
	ctx.f13.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_82270958 219 4
	ctx.f13.f64 = np_pos2.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_82270958 224 4
	ctx.f0.f64 = np_pos2.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_82270958 229 78
}

// 82290B58: fafni kind 1 send (len 24). netpos: tail +24 own, len 32, from a stack copy (65856 is live).
PORT_FUNC(sub_82290B58) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_82290B58 2 249
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_82290B58 251 19
	t10::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_82290B58 271 73
}

// 82290F48: fafni kind 6 send (len 24). netpos: tail +24 own, len 32, from a stack copy. (It may also call the
// kind 1 send, which is ported.)
PORT_FUNC(sub_82290F48) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_82290F48 2 143
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_82290F48 145 27
	t10::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_82290F48 173 20
}

// 8229C698: fafni receive (decodes from the payload). netpos: kinds 1, 2 and 6 read the position from the tail at
// +24 (len 32). No exe sender of kind 2 was found; it follows the same rule.
PORT_FUNC(sub_8229C698) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r4.u32, np_len = ctx.r5.u32;  // netpos: the message, for the tail
	hod::net::NetPos np_pos{};
//@game default sub_8229C698 2 181
	np_pos = t10::TailOr(base, np_payload, np_len, 24, 1, 0, ctx.r8.u32);  // netpos: kind 6
//@game default sub_8229C698 183 45
	ctx.f13.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_8229C698 229 4
	ctx.f0.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_8229C698 234 113
	np_pos = t10::TailOr(base, np_payload, np_len, 24, 1, 0, ctx.r11.u32);  // netpos: kind 2
//@game default sub_8229C698 347 75
	ctx.f13.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_8229C698 423 4
	ctx.f0.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_8229C698 428 149
	np_pos = t10::TailOr(base, np_payload, np_len, 24, 1, 0, ctx.r11.u32);  // netpos: kind 1
//@game default sub_8229C698 577 43
	ctx.f10.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_8229C698 621 4
	ctx.f0.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_8229C698 626 31
}

// 8229E548: last (Menace) kind 1 send (len 44). netpos: tail +44 own, +52 point (62484/62488), len 60, from a
// stack copy. The other kinds carry no position and are not ported.
PORT_FUNC(sub_8229E548) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_8229E548 2 241
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_8229E548 243 97
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_8229E548 340 47
	t10::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_8229E548 388 61
}

// 822AAD78: last receive. netpos: kind 1 posts the point (tail 1) to the mailbox (record 63472). Stock never stores
// the own position (p+12): kept, so the decoder still writes 0,0 to 62492/62496 as stock.
PORT_FUNC(sub_822AAD78) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r4.u32, np_len = ctx.r5.u32;  // netpos: the message, for the tail
//@game default sub_822AAD78 2 112
	}
//@game default sub_822AAD78 115 58
	// netpos: the point (tail 1) goes to the decoder; the own position (p+12, tail 0) is dropped, as stock never
	// stores p+12 (record 63464 stays as the constructor left it).
	t10::Post(ctx.r31.u32, t10::kLastPoint, t10::TailOr(base, np_payload, np_len, 44, 2, 1, ctx.r25.u32));
//@game default sub_822AAD78 173 184
}

// 822AAA68: last decoder. netpos: the point -> 62484/62488 decodes the mailbox position. The first unpack
// (record 63464, never written by the receive: stock always decodes 0,0) is kept as stock.
PORT_FUNC(sub_822AAA68) {
	REX_FUNC_PROLOGUE();
	std::optional<hod::net::NetPos> np_wide;
	hod::net::NetPos np_pos{};
//@game default sub_822AAA68 2 74
	np_wide = t10::Take(ctx.r31.u32, t10::kLastPoint);  // netpos: the receive's wide point, with the record copy
//@game default sub_822AAA68 76 113
	np_pos = t10::Resolve(np_wide, ctx.r11.u32);  // netpos: the point (record 63472)
//@game default sub_822AAA68 189 28
	ctx.f12.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822AAA68 218 4
	ctx.f0.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822AAA68 223 67
}

// 822B8218: puppet kind 2 send (len 9, or 14 with a second point). netpos: tail of 1 or 2 positions appended in
// place (len 17 or 30).
PORT_FUNC(sub_822B8218) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_822B8218 2 54
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_822B8218 56 36
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_822B8218 92 20
	t10::SendInPlace(ctx, base, np_tail, 256);  // netpos: the wide tail appended in the 256-byte buffer
//@game default sub_822B8218 113 5
}

// 822B82E8: puppet kind 5 send (len 13). netpos: tail +13 point (63232/63236), len 21, in place.
PORT_FUNC(sub_822B82E8) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_822B82E8 2 101
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_822B82E8 103 15
	t10::SendInPlace(ctx, base, np_tail, 256);  // netpos: the wide tail appended in the 256-byte buffer
//@game default sub_822B82E8 119 6
}

// 822AF140: puppet kind 10 send (len 13). netpos: tail +13 own, len 21, in place.
PORT_FUNC(sub_822AF140) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_822AF140 2 110
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_822AF140 112 19
	t10::SendInPlace(ctx, base, np_tail, 256);  // netpos: the wide tail appended in the 256-byte buffer
//@game default sub_822AF140 132 8
}

// 822AEEA8: puppet kind 7 send (len 13). netpos: tail +13 hit point, len 21, in place. (The receive ignores the
// hit point, as stock.)
PORT_FUNC(sub_822AEEA8) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_822AEEA8 2 259
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_822AEEA8 261 17
	t10::SendInPlace(ctx, base, np_tail, 256);  // netpos: the wide tail appended in the 256-byte buffer
//@game default sub_822AEEA8 279 82
}

// 822B8958: puppet receive (decodes from the payload). netpos: kinds 2 (one or two points), 5 and 10 read the
// tail. Kind 2's "len > 9: second point" rule is applied to the stock length (9 or 14). Kind 7 reads
// no position, as stock.
PORT_FUNC(sub_822B8958) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r4.u32, np_len = ctx.r5.u32;  // netpos: the message, for the tail
	hod::net::NetPos np_pos{};
	t10::Kind2Len np_k2{};
//@game default sub_822B8958 2 100
	}
//@game default sub_822B8958 103 131
	np_k2 = t10::PuppetKind2(np_len);  // netpos: kind 2 is 9 or 14 bytes stock, 17 or 30 wide
	np_pos = t10::TailOr(base, np_payload, np_len, np_k2.stock_len, np_k2.n, 0, ctx.r11.u32);
//@game default sub_822B8958 234 35
	ctx.r9.u64 = np_k2.stock_len & 0xFFFF;  // netpos: the stock rule (len > 9: a second point) on the stock length
//@game default sub_822B8958 270 7
	ctx.f13.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822B8958 278 4
	ctx.f13.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822B8958 283 7
	np_pos = t10::TailOr(base, np_payload, np_len, np_k2.stock_len, np_k2.n, 1, ctx.r10.u32);  // netpos
//@game default sub_822B8958 290 35
	ctx.f13.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822B8958 326 6
	ctx.f0.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822B8958 333 178
	np_pos = t10::TailOr(base, np_payload, np_len, 13, 1, 0, ctx.r11.u32);  // netpos: kind 5
//@game default sub_822B8958 511 43
	ctx.f13.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822B8958 555 4
	ctx.f0.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822B8958 560 172
	np_pos = t10::TailOr(base, np_payload, np_len, 13, 1, 0, ctx.r10.u32);  // netpos: kind 10
//@game default sub_822B8958 732 47
	ctx.f12.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822B8958 780 4
	ctx.f0.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822B8958 785 24
}

// 822BC028: death kind 1 send (len 15). netpos: tail +15 own, len 23, in place.
PORT_FUNC(sub_822BC028) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_822BC028 2 261
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_822BC028 263 39
	t10::SendInPlace(ctx, base, np_tail, 260);  // netpos: the wide tail appended in the 260-byte buffer
//@game default sub_822BC028 303 26
}

// 822BA9A0: death think: its kind 2 send (len 10). netpos: tail +10 own, len 18, in place.
PORT_FUNC(sub_822BA9A0) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_822BA9A0 2 496
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_822BA9A0 498 15
	t10::SendInPlace(ctx, base, np_tail, 260);  // netpos: the wide tail appended in the 260-byte buffer
//@game default sub_822BA9A0 514 113
	}
//@game default sub_822BA9A0 628 172
}

// 822BB2A8: death kind 4 send (len 13). netpos: tail +13 own, len 21, in place.
PORT_FUNC(sub_822BB2A8) {
	REX_FUNC_PROLOGUE();
	t10::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_822BB2A8 2 141
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_822BB2A8 143 19
	t10::SendInPlace(ctx, base, np_tail, 260);  // netpos: the wide tail appended in the 260-byte buffer
//@game default sub_822BB2A8 163 6
}

// 822C5AC8: death receive (decodes from the payload). netpos: kinds 4, 2 and 1 (action 1) read the tail.
PORT_FUNC(sub_822C5AC8) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r4.u32, np_len = ctx.r5.u32;  // netpos: the message, for the tail
	hod::net::NetPos np_pos{};
//@game default sub_822C5AC8 2 100
	np_pos = t10::TailOr(base, np_payload, np_len, 13, 1, 0, ctx.r9.u32);  // netpos: kind 4
//@game default sub_822C5AC8 102 54
	ctx.f13.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822C5AC8 157 4
	ctx.f0.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822C5AC8 162 66
	np_pos = t10::TailOr(base, np_payload, np_len, 10, 1, 0, ctx.r10.u32);  // netpos: kind 2
//@game default sub_822C5AC8 228 57
	ctx.f12.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822C5AC8 286 9
	ctx.f0.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822C5AC8 296 73
	np_pos = t10::TailOr(base, np_payload, np_len, 15, 1, 0, ctx.r28.u32);  // netpos: kind 1, action 1
//@game default sub_822C5AC8 369 33
	ctx.f12.f64 = np_pos.Y();  // netpos: y from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822C5AC8 403 4
	ctx.f0.f64 = np_pos.X();  // netpos: x from the wide position (stock: the u16 tenths times 0.1f)
//@game default sub_822C5AC8 408 118
}
