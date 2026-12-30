//@game-copies c36b5bb9b7135864f9a77bf14acd5a243b6687ce4b5df84fe7b2218663cc313d
// openhod: wide positions in dll_fcnomi (Fleaman): its hop target on the wire (OPENHOD_NETPOS_DESIGN.md §5;
// T-recomp-fork-f5-late-hooks; RE inventory work/dlcnet/inv_hop5.md). Compiled only into the dll_fcnomi DLL target.
//
// Stock, the host sends a 20-byte record (obj+17696) whose word +8 packs the boss's own +164/+168 as u16 tenths
// (wraps at 6553.6 px); the guest unpacks it into the target pair it hops to. Ports (shared code: hop_common.h):
// - 888913F0 (factory, 24 insns, readable): allocates 17788 + 32 bytes (stock 17788); the 32-byte wide send area
//   at obj+17788 is zeroed before the constructor.
// - 888932F8 (sender): the stock sender unchanged (record, pending flag), then the record plus the NetPos of own
//   +164/+168 is staged at obj+17788 and +17408/+17412 point there (len 20 + 8 = 28).
// - 888931C8 (vt+332 receive, generated statement form): the list node is 28 + 8 bytes; the message's NetPos tail
//   (or the stock word's tenths for a 20-byte message) goes behind the record; under the boss lock at +17760, as stock.
// - 888933D0 (decoder, generated statement form): the pop reads the node's NetPos before the free; the two unpacks of
//   +17704/+17706 take its tenths (same fcfid/frsp/fmuls 0.1f, bit-identical to stock in [0, 6553.5]). The
//   host / offline branch (target = own +164/+168 raw) is unchanged.
// Each changed line is marked `// netpos:`. src/hod/tests/test_dlcnet_hop5.cpp runs every port against the generated
// originals (gen/dlc_hop_nomi.inc). HOD_PORT_TEST builds this file for that test.
#include <cmath>
#include <climits>
#include <cstdint>
#include <cstring>

#if defined(HOD_PORT_TEST)
#include "../../tests/gen_harness.h"
#include <rex/ppc/vmx.h>
#define HOP_ORIGINAL(name) gen_##name
#else
#define HOP_ORIGINAL(name) __imp__##name
#endif
#define PORT_FUNC(name) extern "C" REX_FUNC(name)

#include "hop_common.h"

namespace hop = hod::net::dlc_hop;

// The module functions the ports call (generated code; the sender's original body is HOP_ORIGINAL).
extern "C" {
REX_FUNC(__imp__RtlEnterCriticalSection); REX_FUNC(__imp__RtlLeaveCriticalSection); REX_FUNC(__restgprlr_26);
REX_FUNC(__restgprlr_28); REX_FUNC(__savegprlr_26); REX_FUNC(__savegprlr_28); REX_FUNC(sub_888914A0);
REX_FUNC(sub_888937A8); REX_FUNC(sub_88893E00); REX_FUNC(sub_88893F70); REX_FUNC(sub_88894538);
REX_FUNC(sub_888945D0); REX_FUNC(sub_88894640);
REX_FUNC(HOP_ORIGINAL(sub_888932F8));
}
PORT_FUNC(sub_888932F8);

namespace {
constexpr hop::Module kNomi{17788, 17696, 20, 0x888B14A4, 0x888B14A8};
}  // namespace

// 888913F0: factory (export). netpos: object 17788 -> 17788 + 32 bytes, the extra bytes zeroed.
PORT_FUNC(sub_888913F0) {
  hop::Factory(ctx, base, kNomi, &sub_888914A0);
}

// 888932F8: host sender (only caller: the decoder's host branch, online). netpos: after the stock body, the wide copy
// of the record plus the NetPos of own +164/+168, and +17408/+17412 on it.
PORT_FUNC(sub_888932F8) {
  const u32 obj = ctx.r3.u32;
  HOP_ORIGINAL(sub_888932F8)(ctx, base);
  hop::StageWide(base, obj, kNomi);  // netpos
}

// 888931C8: vt+332 receive (r4 sender, r5 payload, r6 len). netpos: node 28 -> 36 bytes, NetPos behind the record.
PORT_FUNC(sub_888931C8) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r5.u32, np_len = ctx.r6.u32;  // netpos: message, length
//@game dll_fcnomi sub_888931C8 2 56
	ctx.r3.s64 = 28 + hod::net::kWireSize;  // netpos: node 8 bytes bigger, the NetPos behind the record
//@game dll_fcnomi sub_888931C8 59 56
	if (ctx.r31.u32 != 0) hop::StoreNodeTail(base, ctx.r31.u32, kNomi, np_payload, np_len);  // netpos
//@game dll_fcnomi sub_888931C8 115 74
}

// 888933D0: decoder (guest: pop one record, decode it; host / offline: decide, send, target = own). netpos: the pop
// keeps the node's NetPos, the unpack of +17704/+17706 uses it.
PORT_FUNC(sub_888933D0) {
	REX_FUNC_PROLOGUE();
	hop::Popped np_rec;  // netpos: the NetPos of the node this call pops
//@game dll_fcnomi sub_888933D0 2 81
	hop::TakeNodeTail(base, ctx.r3.u32, kNomi, np_rec);  // netpos: read the NetPos before the free
//@game dll_fcnomi sub_888933D0 83 123
	ctx.r11.s64 = hop::WideTenths(base, ctx.r31.u32, kNomi, np_rec, false, ctx.r11.s32);  // netpos: the wide tenths
//@game dll_fcnomi sub_888933D0 207 22
	ctx.r11.s64 = hop::WideTenths(base, ctx.r31.u32, kNomi, np_rec, true, ctx.r11.s32);  // netpos: the wide tenths
//@game dll_fcnomi sub_888933D0 230 353
}
