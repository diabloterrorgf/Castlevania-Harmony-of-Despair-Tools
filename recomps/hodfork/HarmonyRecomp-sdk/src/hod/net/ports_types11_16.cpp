//@game-copies 99f0bbfd6dca81c7a1870617c19f9e0475c9fc317c3a4152a58861ab8f45889f
// openhod: wide positions in message types 11, 12, 13, 15 and 16 (OPENHOD_NETPOS_DESIGN.md §1.2 second bullet, §1.4,
// §1.5; T-recomp-fork-limit-net-positions; RE in work/netpos/inv_types11_16.md). Objects: x1dr00 (11), x1dr01 (12),
// DRA3 (13), succ, final, frank and dula00 (15), and the two spawner classes (16).
//
// Stock, each of these messages carries a position as one packed word (sub_8243F648: x and y as u16 tenths, wrapping
// at 6553.6 px). The ports keep the stock payload byte for byte (the packed word still holds its stock value, and the
// object's own send buffer is filled exactly as stock) and append one 8-byte hod::net::NetPos per packed word, in
// packing order, after the stock payload: the message grows by 8 per position. Receivers read the position from the
// tail instead of unpacking the word; nothing else moves.
//
// - Every sender's buffer is inside the object with live fields right after it, so the ported senders send a copy of
//   the stock payload plus the tail from a frame pushed on the guest stack for the send (SendFromStack).
// - Types 11, 12, 13 and 16 decode straight from the payload. The type-15 receives (succ, final/frank, dula00) copy
//   the payload into a record in the object and the object's decoder reads it later under the same lock; the record
//   has no room, so the receive also posts the position to hod::net::GameMailbox() (object, record word) and the
//   decoder takes it with its record copy. The record's pending flag, set by the same receive, keeps the pair fresh.
// - A position is used only if it agrees with the stock word (same low 16 bits of the tenths); else, and for a
//   message without the tail length (a stock sender), the receiver decodes the word.
// - succ kind 2 comes from the big function 82356AE0 (not ported): two [[call_redirect]]s there (HodNetSucc_BoxPoint
//   on its box-point call, HodNetSend_Succ on its send) give it the tail; see below.
// - Type 16 (the spawners): the big senders 82249EF8 and 822C6C00 are not ported. The game builds the message in 128
//   bytes inside the object, [obj+44..172), right before the pointer to it, and checks nothing: the 14th respawn point
//   drawn in one step (spawner 2: the 10th) overwrites the pointer. Two [[call_redirect]]s in each take the building
//   over: HodNetSpawner_Draw1 / 2 (the packer call, once per entry) keep the entries here and leave the game's own
//   writes on the buffer's first entry; HodNetSend_Spawner1 / 2 (the send call) send what was kept, in as many
//   messages as it takes. See "type 16" below. The receivers (vtable +0x4C; the dispatcher 8224B730 passes payload + 4
//   and len - 4) take every entry; the game's own take entry 0 only, so a guest missed the others.
//
// The ported functions are copies of the generated code (title update 2, src/hod/tests/gen/netpos_types11_16.inc),
// kept in the generated statement form so every float, flag and register the game relies on stays exact; each change
// is a line marked `// netpos:`. src/hod/tests/test_netpos_types11_16.cpp runs each pair against the generated
// originals.
//
// HOD_PORT_TEST builds the file for that test: plain C functions instead of hooks.
#include <algorithm>
#include <climits>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <optional>
#include <vector>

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

// The game functions the ports call (generated code).
extern "C" {
REX_FUNC(__imp__RtlEnterCriticalSection); REX_FUNC(__imp__RtlLeaveCriticalSection); REX_FUNC(__restfpr_28);
REX_FUNC(__restgprlr_25); REX_FUNC(__restgprlr_27); REX_FUNC(__restgprlr_28); REX_FUNC(__restgprlr_29);
REX_FUNC(__savefpr_28); REX_FUNC(__savegprlr_25); REX_FUNC(__savegprlr_27); REX_FUNC(__savegprlr_28);
REX_FUNC(__savegprlr_29); REX_FUNC(rexshim_memcpy); REX_FUNC(sub_822328E8); REX_FUNC(sub_82280728);
REX_FUNC(sub_82285218); REX_FUNC(sub_8228D7E8); REX_FUNC(sub_8228DEF0); REX_FUNC(sub_82303040);
REX_FUNC(sub_82316D90); REX_FUNC(sub_82340028); REX_FUNC(sub_8243F648); REX_FUNC(sub_8243F6D0);
REX_FUNC(sub_82440E68); REX_FUNC(sub_82440EC0); REX_FUNC(sub_82440F20); REX_FUNC(sub_82441B00);
REX_FUNC(sub_82441F48); REX_FUNC(sub_8245CCE8); REX_FUNC(sub_825C07C8); REX_FUNC(sub_825C09A8);
REX_FUNC(sub_825FC4B0);
REX_FUNC(sub_82441518);  // the send (r3 type, r4 payload, r5 len, r6 dest)
REX_FUNC(sub_82613970);  // the session (its u16 at +432: the largest message the send takes, len + 2)
}

namespace {
namespace np {

using hod::net::NetPos;
using hod::net::kWireSize;

// Mailbox fields: the record word each position belongs to, as an object offset.
constexpr u32 kSuccA = 62392;     // succ queue A record 62388 (payload +8)
constexpr u32 kSuccB = 62432;     // succ queue B record 62428 (payload +8)
constexpr u32 kFinalRec = 62400;  // final / frank record 62388 + 4 (payload +8)
constexpr u32 kDulaRec = 62724;   // dula00 record 62712 + 4 (payload +8)

// Type-16 entry sizes: u8 slot index, u32 packed word, then u32 timer (spawner 1) or u32 rng, u32 timer (spawner 2).
constexpr u32 kSpawner1Entry = 9;
constexpr u32 kSpawner2Entry = 13;
constexpr u32 kSpawnerHeader = 8;  // u16 [obj+252], u16 [obj+212], u32 time
constexpr u32 kSpawnerBlock = 4;   // the trailer of a message whose slots are past 255

using hod::net::FromStockWord;
using hod::net::Matches;

// The position packed in `word`, read from the message's wide tail: entry i of n, after the stock_len stock bytes.
// A message without the tail length (a stock sender), or a tail that does not belong to the word, gives the word.
inline NetPos TailOr(u8* base, u32 payload, u32 len, u32 stock_len, u32 n, u32 i, u32 word) {
  if (n != 0 && i < n && len == stock_len + kWireSize * n) {
    const NetPos p = hod::net::Load(REX_RAW_ADDR(payload + stock_len + kWireSize * i));
    if (Matches(p, word)) return p;
  }
  return FromStockWord(word);
}

// The position of the one entry a spawner's receiver body gets (TakeSpawnerMessage hands it over as a message of its
// own: u32 time, the entry, and with a wide one its position).
inline NetPos SpawnerTail(u8* base, u32 msg, u32 len, u32 entry, u32 word) {
  return TailOr(base, msg, len, 4 + entry, 1, 0, word);
}

// Receive -> decoder hand-over (the type-15 records).
inline void Post(u32 obj, u32 field, NetPos p) { hod::net::GameMailbox().Put(obj, field, p); }
inline std::optional<NetPos> Take(u32 obj, u32 field) { return hod::net::GameMailbox().Get(obj, field); }
inline NetPos Resolve(const std::optional<NetPos>& m, u32 word) {
  return (m && Matches(*m, word)) ? *m : FromStockWord(word);
}

inline float LoadF(u8* base, u32 a) {
  const u32 u = REX_LOAD_U32(a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

// The wide positions of one send: the packer's input (two f32 at r4) at each sub_8243F648 call, in order. More than
// kCap packs (x1dr00 with a target count past 8, which its receiver drops anyway) send no tail.
struct Tail {
  static constexpr u32 kCap = 8;
  NetPos pos[kCap];
  u32 n = 0;
  bool over = false;
  void Add(PPCContext& ctx, u8* base) {
    const NetPos p = NetPos::Encode(LoadF(base, ctx.r4.u32), LoadF(base, ctx.r4.u32 + 4));
    if (n < kCap)
      pos[n++] = p;
    else
      over = true;
  }
};

// sub_82441518(r3 type, r4 payload, r5 len, r6 dest) with the payload copied into a frame pushed below r1 and n
// positions appended: r1 + 0 back chain, the payload at r1 + 80 (above the area a callee may use, as the game's own
// frames place their locals). The object's buffer is left exactly as the stock code wrote it. The send copies the
// message out before it returns.
inline void SendWide(PPCContext& ctx, u8* base, const NetPos* pos, u32 n) {
  constexpr u32 kLocals = 80;
  const u32 len = ctx.r5.u32, src = ctx.r4.u32, sp = ctx.r1.u32;
  const u32 wide = len + kWireSize * n;
  const u32 frame = (kLocals + wide + 15) & ~15u;
  const u32 nsp = sp - frame;
  REX_STORE_U32(nsp, sp);
  std::memmove(REX_RAW_ADDR(nsp + kLocals), REX_RAW_ADDR(src), len);
  for (u32 i = 0; i < n; ++i) hod::net::Store(REX_RAW_ADDR(nsp + kLocals + len + kWireSize * i), pos[i]);
  ctx.r1.u64 = nsp;
  ctx.r4.u64 = nsp + kLocals;
  ctx.r5.u64 = wide;
  sub_82441518(ctx, base);
  ctx.r1.u64 = sp;
}
inline void SendFromStack(PPCContext& ctx, u8* base, const Tail& tail) {
  SendWide(ctx, base, tail.pos, tail.over ? 0 : tail.n);
}

// ---- type 16
// On the wire: the stock header (8 bytes) and n stock entries (u8 slot, u32 word, [u32 rng,] u32 timer), then n
// positions, then, only when the slots are past 255, a u32: the number of 256-slot blocks before them (the entries' u8
// is the slot within its block). One message holds slots of one block.

// One respawn point a spawner drew in this step.
struct Drawn {
  u32 slot;  // its index in [[obj+240]]
  u32 word;  // as packed
  u32 timer, rng;
  NetPos pos;
};
// The points drawn since the last send, all of one spawner (its step draws and sends before the next one runs).
struct DrawnList {
  u32 obj = 0;
  std::vector<Drawn> points;
};
inline DrawnList& DrawnPoints() {
  static thread_local DrawnList list;
  return list;
}

// The packer call in a spawner's loop (sub_8243F648: r3 the word out, r4 the point, the slot's +12). Keeps the entry,
// and puts the loop's write pointer and length back to the first entry, so what the loop writes after this call always
// lands at [buffer + 8], however many slots it draws.
inline void DrawSpawnerEntry(PPCContext& ctx, u8* base, u32 obj, u32 slot, PPCRegister& write, PPCRegister& len) {
  const u32 out = ctx.r3.u32, at = ctx.r4.u32;
  sub_8243F648(ctx, base);
  Drawn d;
  d.slot = slot;
  d.word = REX_LOAD_U32(out);
  d.timer = REX_LOAD_U32(at - 4);
  d.rng = 0;
  d.pos = NetPos::Encode(LoadF(base, at), LoadF(base, at + 4));
  if (!Matches(d.pos, d.word)) d.pos = FromStockWord(d.word);
  DrawnList& list = DrawnPoints();
  if (list.obj != obj) list.points.clear();
  list.obj = obj;
  list.points.push_back(d);
  write.u64 = REX_LOAD_U32(obj + 172) + kSpawnerHeader;
  len.u64 = kSpawnerHeader;
}

// The longest message sub_82441518 takes: a 10-bit length, and it drops one with len + 2 > [session+432].
inline u32 LongestMessage(PPCContext& ctx, u8* base) {
  sub_82613970(ctx, base);
  const u32 limit = REX_LOAD_U16(ctx.r3.u32 + 432);
  return std::min<u32>(0x3FF, limit > 2 ? limit - 2 : 0);
}

// The send call of 82249EF8 / 822C6C00 (r4 = the object's buffer, obj + 44: sub_82249798 sets [obj+172] to it and
// nothing writes +172 again). The header and, for spawner 2, the rng value the loop wrote after the packer call come
// from the buffer, the rest from the kept points. Spawner 2 calls the send for every slot after the first one drawn in
// a step, and the game sends the same entries again each time: here each point goes out once.
inline void SendSpawner(PPCContext& ctx, u8* base, u32 entry) {
  const u32 type = ctx.r3.u32, payload = ctx.r4.u32, dest = ctx.r6.u32, sp = ctx.r1.u32;
  DrawnList& list = DrawnPoints();
  if (list.obj != payload - 44 || list.points.empty()) return;
  std::vector<Drawn> points;
  points.swap(list.points);
  if (entry == kSpawner2Entry) points.back().rng = REX_LOAD_U32(payload + kSpawnerHeader + 5);
  const u32 longest = LongestMessage(ctx, base);
  for (size_t first = 0; first < points.size();) {
    const u32 block = points[first].slot >> 8;
    const u32 around = kSpawnerHeader + (block ? kSpawnerBlock : 0), each = entry + kWireSize;
    const u32 fit = longest >= around + each ? (longest - around) / each : 1;
    u32 n = 1;
    while (n < fit && first + n < points.size() && points[first + n].slot >> 8 == block) ++n;
    const u32 len = around + each * n;
    // a frame below r1, as SendWide's
    const u32 nsp = sp - ((80 + len + 15) & ~15u), msg = nsp + 80;
    REX_STORE_U32(nsp, sp);
    std::memmove(REX_RAW_ADDR(msg), REX_RAW_ADDR(payload), kSpawnerHeader);
    for (u32 i = 0; i < n; ++i) {
      const Drawn& d = points[first + i];
      const u32 e = msg + kSpawnerHeader + entry * i;
      REX_STORE_U8(e, static_cast<u8>(d.slot));
      REX_STORE_U32(e + 1, d.word);
      if (entry == kSpawner2Entry) REX_STORE_U32(e + 5, d.rng);
      REX_STORE_U32(e + entry - 4, d.timer);
      hod::net::Store(REX_RAW_ADDR(msg + kSpawnerHeader + entry * n + kWireSize * i), d.pos);
    }
    if (block) REX_STORE_U32(msg + len - kSpawnerBlock, block);
    ctx.r1.u64 = nsp;
    ctx.r3.u64 = type;
    ctx.r4.u64 = msg;
    ctx.r5.u64 = len;
    ctx.r6.u64 = dest;
    sub_82441518(ctx, base);
    ctx.r1.u64 = sp;
    first += n;
  }
}

// A spawner's receive (r3 obj, r4 sender, r5 = payload + 4, r6 = len - 4): runs `body`, the game's receive of one
// entry, for each entry of the message, with its slot's number. A message without positions (n stock entries) is taken
// too. An entry that names no slot of this spawner is left out.
using SpawnerBody = void (*)(PPCContext&, u8*, u32 slot);
inline void TakeSpawnerMessage(PPCContext& ctx, u8* base, u32 entry, SpawnerBody body) {
  const u32 obj = ctx.r3.u32, sender = ctx.r4.u32, len = ctx.r6.u32 & 0xFFFF, sp = ctx.r1.u32;
  if (len < 4 + entry) return;
  // (a copy: the body calls the game)
  const std::vector<u8> msg(REX_RAW_ADDR(ctx.r5.u32), REX_RAW_ADDR(ctx.r5.u32) + len);
  const auto word = [&msg](size_t at) { return static_cast<u32>(hod::net::LoadS32(msg.data() + at)); };
  const u32 entries = len - 4, each = entry + kWireSize;
  // n entries with their positions, each of which must be its entry's
  const auto wide = [&](u32 bytes) {
    if (bytes == 0 || bytes % each != 0) return false;
    const u32 n = bytes / each;
    for (u32 i = 0; i < n; ++i)
      if (!Matches(hod::net::Load(msg.data() + 4 + entry * n + kWireSize * i), word(4 + entry * i + 1))) return false;
    return true;
  };
  u32 n = 0, block = 0;
  bool tail = true;
  if (wide(entries)) {
    n = entries / each;
  } else if (entries > kSpawnerBlock && wide(entries - kSpawnerBlock)) {
    n = (entries - kSpawnerBlock) / each;
    block = word(len - kSpawnerBlock);
  } else {
    n = entries / entry;
    tail = false;
  }
  for (u32 i = 0; i < n; ++i) {
    const u8* e = msg.data() + 4 + entry * i;
    const u64 slot = static_cast<u64>(block) << 8 | e[0];
    const u32 slots = REX_LOAD_U32(obj + 240);
    if (slot >= (REX_LOAD_U32(obj + 244) - slots) >> 2) continue;
    // a frame below r1: the back chain, and at +80 a message of this entry alone
    const u32 nsp = sp - 128, one = nsp + 80;
    static_assert(80 + 4 + kSpawner2Entry + kWireSize <= 128);
    REX_STORE_U32(nsp, sp);
    std::memcpy(REX_RAW_ADDR(one), msg.data(), 4);
    std::memcpy(REX_RAW_ADDR(one + 4), e, entry);
    if (tail) std::memcpy(REX_RAW_ADDR(one + 4 + entry), msg.data() + 4 + entry * n + kWireSize * i, kWireSize);
    ctx.r1.u64 = nsp;
    ctx.r3.u64 = obj;
    ctx.r4.u64 = sender;
    ctx.r5.u64 = one;
    ctx.r6.u64 = 4 + entry + (tail ? kWireSize : 0);
    body(ctx, base, static_cast<u32>(slot));
    ctx.r1.u64 = sp;
  }
}

}  // namespace np
}  // namespace

// [[call_redirect]] targets (the ABI of the function each replaces; the Draw ones also read and write the caller's
// registers named here).
// 82249EF8 (spawner): 9-byte entries, the packer call at 8224AB88 (r31 the object, r23 the slot, r22 the write pointer,
// r18 the length), one send after the loop (8224ACEC).
extern "C" REX_FUNC(HodNetSpawner_Draw1) {
  np::DrawSpawnerEntry(ctx, base, ctx.r31.u32, ctx.r23.u32, ctx.r22, ctx.r18);
}
extern "C" REX_FUNC(HodNetSend_Spawner1) { np::SendSpawner(ctx, base, np::kSpawner1Entry); }
// 822C6C00 (spawner 2): 13-byte entries, the packer call at 822C7078 (r31 the object, r27 the slot, r28 the write
// pointer, r26 the length), the send at 822C73A8 inside the loop.
extern "C" REX_FUNC(HodNetSpawner_Draw2) {
  np::DrawSpawnerEntry(ctx, base, ctx.r31.u32, ctx.r27.u32, ctx.r28, ctx.r26);
}
extern "C" REX_FUNC(HodNetSend_Spawner2) { np::SendSpawner(ctx, base, np::kSpawner2Entry); }

// succ kind 2 (82356AE0, send at 82357D10). The position it packs is the box point sub_822400E0(r3 out, r4 obj, 0, 0)
// returns: r3 points at 8 bytes (two f32: the out buffer, or the global default when the object has no box), which
// the code copies (call at 82357CA8, ld/std at 82357CB4/82357CD0, pack at 82357CE0) to the packer's input with no
// call, branch or label in between; the send (82357D10) follows the pack with no call in between. Two [[call_redirect]]s in 82356AE0:
// - callee 0x822400E0 -> HodNetSucc_BoxPoint: the original, then the point it returns, recorded for the object (the
//   call's r4). 82356AE0 calls 822400E0 at 16 more places; each records too, and the one at 82357CA8 is the last
//   before the pack on the only path to the send, so the send sees that one. The result and registers are the
//   original's.
// - callee 0x82441518 -> HodNetSend_Succ: the only send in 82356AE0 (type 15, len 12, payload obj+62376: addis r26,
//   r31,1 / addi r26,r26,-3160). Appends the recorded point if it gives the packed word at payload +8; else stock.
namespace {
namespace np {
constexpr u32 kSuccPayload = 62376;    // the succ's type-15 send buffer
constexpr u32 kSuccSendPoint = 62384;  // mailbox field: the box point of the next kind-2 send (the payload word)
}  // namespace np
}  // namespace

extern "C" {
REX_FUNC(__imp__sub_822400E0);  // the box point (r3 out, r4 obj, r5, r6) -> r3: the 8-byte point
}
extern "C" REX_FUNC(HodNetSucc_BoxPoint) {
  const u32 obj = ctx.r4.u32;
  __imp__sub_822400E0(ctx, base);
  const u32 p = ctx.r3.u32;
  np::Post(obj, np::kSuccSendPoint, hod::net::NetPos::Encode(np::LoadF(base, p), np::LoadF(base, p + 4)));
}
extern "C" REX_FUNC(HodNetSend_Succ) {
  const u32 payload = ctx.r4.u32, len = ctx.r5.u32;
  if (ctx.r3.u32 == 15 && len == 12) {
    const std::optional<hod::net::NetPos> p = np::Take(payload - np::kSuccPayload, np::kSuccSendPoint);
    if (p && np::Matches(*p, REX_LOAD_U32(payload + 8))) {
      np::SendWide(ctx, base, &*p, 1);
      return;
    }
  }
  sub_82441518(ctx, base);
}

// 822796E0: x1dr00 send, message type 11 (len 40). netpos: one tail position per packed target (kind 3: up to the
// count at 62564), len 40 + 8 n, sent from a stack copy (63124 is live right after the payload).
PORT_FUNC(sub_822796E0) {
	REX_FUNC_PROLOGUE();
	np::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_822796E0 2 123
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_822796E0 125 87
	np::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_822796E0 213 12
}

// 82279878: x1dr00 receive (type 11). netpos: kind 3 decodes target i (62516 + 8 i) from tail entry i.
PORT_FUNC(sub_82279878) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r4.u32, np_len = ctx.r5.u32;  // netpos: the message, for the tail
	hod::net::NetPos np_pos;
//@game default sub_82279878 2 190
	np_pos = np::TailOr(base, np_payload, np_len, 40, REX_LOAD_U8(np_payload + 36), (ctx.r10.u32 - np_payload - 8) / 4, ctx.r9.u32);  // netpos: target i, wide
//@game default sub_82279878 192 1
	ctx.r8.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r9)
//@game default sub_82279878 194 1
	ctx.r9.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r9)
//@game default sub_82279878 196 233
}

// 82280340: x1dr01 send, type 12 (len 16). netpos: kinds 1 and 3 pack obj+88: tail at +16, len 24, from a stack copy.
PORT_FUNC(sub_82280340) {
	REX_FUNC_PROLOGUE();
	np::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_82280340 2 115
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_82280340 117 79
	np::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_82280340 197 12
}

// 822804A0: x1dr01 receive (type 12). netpos: kinds 1 and 3 decode the point (payload +8) from the tail.
PORT_FUNC(sub_822804A0) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r4.u32, np_len = ctx.r5.u32;  // netpos: the message, for the tail
	hod::net::NetPos np_pos;
//@game default sub_822804A0 2 106
	np_pos = np::TailOr(base, np_payload, np_len, 16, 1, 0, ctx.r11.u32);  // netpos: kind 3 point, wide
//@game default sub_822804A0 108 1
	ctx.r10.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r11)
//@game default sub_822804A0 110 1
	ctx.r11.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r11)
//@game default sub_822804A0 112 136
	np_pos = np::TailOr(base, np_payload, np_len, 16, 1, 0, ctx.r7.u32);  // netpos: kind 1 point, wide
//@game default sub_822804A0 248 1
	ctx.r6.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r7)
//@game default sub_822804A0 250 1
	ctx.r7.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r7)
//@game default sub_822804A0 252 116
}

// 8228C970: DRA3 send, type 13 (len 20). netpos: kinds 1 and 4 pack obj+88: tail at +20, len 28, from a stack copy.
PORT_FUNC(sub_8228C970) {
	REX_FUNC_PROLOGUE();
	np::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_8228C970 2 90
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_8228C970 92 62
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_8228C970 154 20
	np::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_8228C970 175 12
}

// 8228CAC0: DRA3 receive (type 13). netpos: kind 1 decodes x (payload +8 high half) from the tail (y stays the
// object's own, as stock).
PORT_FUNC(sub_8228CAC0) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r4.u32, np_len = ctx.r5.u32;  // netpos: the message, for the tail
	hod::net::NetPos np_pos;
//@game default sub_8228CAC0 2 480
	np_pos = np::TailOr(base, np_payload, np_len, 20, 1, 0, ctx.r9.u32);  // netpos: kind 1 point, wide
//@game default sub_8228CAC0 482 1
	ctx.r9.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r9)
//@game default sub_8228CAC0 484 134
}

// 82359878: succ kind-1 send, type 15 (len 12). netpos: tail at +12, len 20, from a stack copy.
PORT_FUNC(sub_82359878) {
	REX_FUNC_PROLOGUE();
	np::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_82359878 2 44
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_82359878 46 31
	np::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_82359878 78 5
}

// 82359720: succ receive (type 15). netpos: kinds 1 and 2 also post the wide position (tail, or the stock word) to
// the mailbox, keyed by the record word (62392 queue A, 62432 queue B), under the record lock.
PORT_FUNC(sub_82359720) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r5.u32, np_len = ctx.r6.u32;  // netpos: the message, for the tail
//@game default sub_82359720 2 107
	np::Post(ctx.r31.u32, np::kSuccB, np::TailOr(base, np_payload, np_len, 12, 1, 0, ctx.r8.u32));  // netpos: queue B position, wide
//@game default sub_82359720 109 73
	np::Post(ctx.r31.u32, np::kSuccA, np::TailOr(base, np_payload, np_len, 12, 1, 0, ctx.r6.u32));  // netpos: queue A position, wide
//@game default sub_82359720 182 18
}

// 82359910: succ decoder. netpos: queue A (-> 62712/62716) and queue B (-> 62720/62724) decode the mailbox
// position taken with the record copy, if it belongs to the copied word.
PORT_FUNC(sub_82359910) {
	REX_FUNC_PROLOGUE();
	std::optional<hod::net::NetPos> np_a, np_b;  // netpos: the receive's positions, taken with the record copies
	hod::net::NetPos np_pos;
//@game default sub_82359910 2 72
	np_a = np::Take(ctx.r31.u32, np::kSuccA);  // netpos: with the queue A record, under its lock
//@game default sub_82359910 74 71
	np_pos = np::Resolve(np_a, ctx.r10.u32);  // netpos: queue A position
//@game default sub_82359910 145 1
	ctx.r7.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r10)
//@game default sub_82359910 147 1
	ctx.r10.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r10)
//@game default sub_82359910 149 131
	np_b = np::Take(ctx.r31.u32, np::kSuccB);  // netpos: with the queue B record, under its lock
//@game default sub_82359910 280 52
	np_pos = np::Resolve(np_b, ctx.r11.u32);  // netpos: queue B position
//@game default sub_82359910 332 1
	ctx.r7.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r11)
//@game default sub_82359910 334 3
	ctx.r11.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r11)
//@game default sub_82359910 338 56
}

// 823109B0: final send, type 15 (len 16). netpos: tail at +16, len 24, from a stack copy.
PORT_FUNC(sub_823109B0) {
	REX_FUNC_PROLOGUE();
	np::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_823109B0 2 126
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_823109B0 128 46
	np::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_823109B0 175 5
}

// 82310920: final and frank receive (type 15; vtable 0x821E40A8 +0x80 is this function too). netpos: posts the
// wide position for the record word 62400.
PORT_FUNC(sub_82310920) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r5.u32, np_len = ctx.r6.u32;  // netpos: the message, for the tail
//@game default sub_82310920 2 64
	np::Post(ctx.r30.u32, np::kFinalRec, np::TailOr(base, np_payload, np_len, 16, 1, 0, REX_LOAD_U32(np_payload + 8)));  // netpos: the record's position, wide
//@game default sub_82310920 66 17
}

// 8230EBE0: final decoder. netpos: 62516/62520 decode the mailbox position (record word 62400).
PORT_FUNC(sub_8230EBE0) {
	REX_FUNC_PROLOGUE();
	std::optional<hod::net::NetPos> np_rec;  // netpos: the receive's position, taken with the record copy
	hod::net::NetPos np_pos;
//@game default sub_8230EBE0 2 53
	np_rec = np::Take(ctx.r31.u32, np::kFinalRec);  // netpos: with the record copy, under its lock
//@game default sub_8230EBE0 55 119
	np_pos = np::Resolve(np_rec, ctx.r11.u32);  // netpos: the record's position
//@game default sub_8230EBE0 174 1
	ctx.r10.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r11)
//@game default sub_8230EBE0 176 1
	ctx.r11.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r11)
//@game default sub_8230EBE0 178 177
}

// 82317B68: frank send, type 15 (len 16). netpos: tail at +16, len 24, from a stack copy.
PORT_FUNC(sub_82317B68) {
	REX_FUNC_PROLOGUE();
	np::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_82317B68 2 62
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_82317B68 64 68
	np::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_82317B68 133 5
}

// 82317C58: frank send 2, type 15 (len 16). netpos: tail at +16, len 24, from a stack copy.
PORT_FUNC(sub_82317C58) {
	REX_FUNC_PROLOGUE();
	np::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_82317C58 2 46
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_82317C58 48 64
	np::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_82317C58 113 5
}

// 823162D0: frank decoder. netpos: the three decodes (62548/62552 for 0x80, 62524/62528 for nibble 7, else
// 62548/62552) use the mailbox position (record word 62400).
PORT_FUNC(sub_823162D0) {
	REX_FUNC_PROLOGUE();
	std::optional<hod::net::NetPos> np_rec;  // netpos: the receive's position, taken with the record copy
	hod::net::NetPos np_pos;
//@game default sub_823162D0 2 53
	np_rec = np::Take(ctx.r31.u32, np::kFinalRec);  // netpos: with the record copy, under its lock
//@game default sub_823162D0 55 148
	np_pos = np::Resolve(np_rec, ctx.r11.u32);  // netpos: kind 0x80 position
//@game default sub_823162D0 203 1
	ctx.r7.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r11)
//@game default sub_823162D0 205 1
	ctx.r8.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r11)
//@game default sub_823162D0 207 152
	np_pos = np::Resolve(np_rec, ctx.r11.u32);  // netpos: nibble 7 position
//@game default sub_823162D0 359 1
	ctx.r9.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r11)
//@game default sub_823162D0 361 1
	ctx.r11.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r11)
//@game default sub_823162D0 363 28
	np_pos = np::Resolve(np_rec, ctx.r11.u32);  // netpos: other nibbles' position
//@game default sub_823162D0 391 1
	ctx.r9.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r11)
//@game default sub_823162D0 393 1
	ctx.r11.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r11)
//@game default sub_823162D0 395 74
}

// 82309240: dula00 send, type 15 (len 20). netpos: tail at +20, len 28, from a stack copy.
PORT_FUNC(sub_82309240) {
	REX_FUNC_PROLOGUE();
	np::Tail np_tail;  // netpos: one wide position per packed word, in packing order
//@game default sub_82309240 2 124
	np_tail.Add(ctx, base);  // netpos: the packer's input (r4), kept wide for the tail
//@game default sub_82309240 126 53
	np::SendFromStack(ctx, base, np_tail);  // netpos: the stock payload plus the wide tail, from a stack copy
//@game default sub_82309240 180 5
}

// 823091B0: dula00 receive (type 15). netpos: posts the wide position for the record word 62724.
PORT_FUNC(sub_823091B0) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r5.u32, np_len = ctx.r6.u32;  // netpos: the message, for the tail
//@game default sub_823091B0 2 68
	np::Post(ctx.r31.u32, np::kDulaRec, np::TailOr(base, np_payload, np_len, 20, 1, 0, REX_LOAD_U32(np_payload + 8)));  // netpos: the record's position, wide
//@game default sub_823091B0 70 17
}

// 82302000: dula00 decoder. netpos: 62696/62700 decode the mailbox position (record word 62724).
PORT_FUNC(sub_82302000) {
	REX_FUNC_PROLOGUE();
	std::optional<hod::net::NetPos> np_rec;  // netpos: the receive's position, taken with the record copy
	hod::net::NetPos np_pos;
//@game default sub_82302000 2 42
	np_rec = np::Take(ctx.r31.u32, np::kDulaRec);  // netpos: with the record copy, under its lock
//@game default sub_82302000 44 122
	np_pos = np::Resolve(np_rec, ctx.r11.u32);  // netpos: the record's position
//@game default sub_82302000 166 1
	ctx.r7.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r11)
//@game default sub_82302000 168 1
	ctx.r11.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r11)
//@game default sub_82302000 170 56
}

// 82249C80: spawner (class 82249798) receive, type 16, one entry (r5 = u32 time and the entry, r6 its length). netpos:
// the slot point decodes the entry's position, and the slot is np_slot (the entry's u8 can't say one past 255).
static void SpawnerEntry1(PPCContext& ctx, u8* base, u32 np_slot) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r5.u32, np_len = ctx.r6.u32;  // netpos: the message, for the tail
	hod::net::NetPos np_pos;
//@game default sub_82249C80 2 140
	ctx.r31.u64 = np_slot << 2;  // netpos: stock the entry's u8
//@game default sub_82249C80 143 2
	np_pos = np::SpawnerTail(base, np_payload, np_len, np::kSpawner1Entry, ctx.r10.u32);  // netpos: the entry, wide
//@game default sub_82249C80 145 1
	ctx.r9.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r10)
//@game default sub_82249C80 147 1
	ctx.r10.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r10)
//@game default sub_82249C80 149 130
}
PORT_FUNC(sub_82249C80) { np::TakeSpawnerMessage(ctx, base, np::kSpawner1Entry, SpawnerEntry1); }

// 822C7760: spawner 2 (class of 822C6C00, derived from 82249798) receive, type 16, one entry. netpos: as
// SpawnerEntry1, 13-byte entries.
static void SpawnerEntry2(PPCContext& ctx, u8* base, u32 np_slot) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r5.u32, np_len = ctx.r6.u32;  // netpos: the message, for the tail
	hod::net::NetPos np_pos;
//@game default sub_822C7760 2 193
	ctx.r30.u64 = np_slot << 2;  // netpos: stock the entry's u8
//@game default sub_822C7760 196 3
	ctx.r28.u64 = np_slot;  // netpos: as r30
//@game default sub_822C7760 200 2
	np_pos = np::SpawnerTail(base, np_payload, np_len, np::kSpawner2Entry, ctx.r11.u32);  // netpos: the entry, wide
//@game default sub_822C7760 202 1
	ctx.r10.s64 = np_pos.y10;  // netpos: y tenths of the wide position (stock: the low u16 of r11)
//@game default sub_822C7760 204 1
	ctx.r9.s64 = np_pos.x10;  // netpos: x tenths of the wide position (stock: the high u16 of r11)
//@game default sub_822C7760 206 125
}
PORT_FUNC(sub_822C7760) { np::TakeSpawnerMessage(ctx, base, np::kSpawner2Entry, SpawnerEntry2); }
