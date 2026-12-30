//@game-copies dc15cd559d11b6398979389a9c5f5656e3eb8dec4b282a404f40fac5f089bd98
// openhod: wide positions in dll_fcmedusa (Queen Medusa): its hop target on the wire (OPENHOD_NETPOS_DESIGN.md §5;
// T-recomp-fork-f5-late-hooks; RE inventory work/dlcnet/inv_hop5.md). Compiled only into the dll_fcmedusa DLL target.
//
// Stock, the host sends a 20-byte record (obj+17664) whose word +8 packs the boss's own +164/+168 as u16 tenths
// (wraps at 6553.6 px); the guest unpacks it into the target pair it hops to. Ports (shared code: hop_common.h):
// - 88B113F0 (factory, 24 insns, readable): allocates 17760 + 32 bytes (stock 17760); the 32-byte wide send area
//   at obj+17760 is zeroed before the constructor.
// - 88B11FD8 (sender): the stock sender unchanged (record, pending flag), then the record plus the NetPos of own
//   +164/+168 is staged at obj+17760 and +17408/+17412 point there (len 20 + 8 = 28).
// - 88B11EA8 (vt+332 receive, generated statement form): the list node is 28 + 8 bytes; the message's NetPos tail
//   (or the stock word's tenths for a 20-byte message) goes behind the record; under the boss lock at +17732, as stock.
// - 88B12088 (decoder, generated statement form): the pop reads the node's NetPos before the free; the two unpacks of
//   +17672/+17674 take its tenths (same fcfid/frsp/fmuls 0.1f, bit-identical to stock in [0, 6553.5]). The
//   host / offline branch (target = own +164/+168 raw) is unchanged.
// Each changed line is marked `// netpos:`. src/hod/tests/test_dlcnet_hop5.cpp runs every port against the generated
// originals (gen/dlc_hop_medusa.inc). HOD_PORT_TEST builds this file for that test.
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
REX_FUNC(__imp__RtlEnterCriticalSection); REX_FUNC(__imp__RtlLeaveCriticalSection); REX_FUNC(__restgprlr_25);
REX_FUNC(__restgprlr_26); REX_FUNC(__savegprlr_25); REX_FUNC(__savegprlr_26); REX_FUNC(sub_88B114A0);
REX_FUNC(sub_88B12658); REX_FUNC(sub_88B127C8); REX_FUNC(sub_88B128A0); REX_FUNC(sub_88B12D40);
REX_FUNC(sub_88B13310); REX_FUNC(sub_88B133A8); REX_FUNC(sub_88B13488); REX_FUNC(sub_88B134E0);
REX_FUNC(sub_88B150C8); REX_FUNC(sub_88B167D0); REX_FUNC(sub_88B168B0); REX_FUNC(sub_88B16990);
REX_FUNC(HOP_ORIGINAL(sub_88B11FD8));
}
PORT_FUNC(sub_88B11FD8);

namespace {
constexpr hop::Module kMedusa{17760, 17664, 20, 0x88B31564, 0x88B31568};
}  // namespace

// 88B113F0: factory (export). netpos: object 17760 -> 17760 + 32 bytes, the extra bytes zeroed.
PORT_FUNC(sub_88B113F0) {
  hop::Factory(ctx, base, kMedusa, &sub_88B114A0);
}

// 88B11FD8: host sender (only caller: the decoder's host branch, online). netpos: after the stock body, the wide copy
// of the record plus the NetPos of own +164/+168, and +17408/+17412 on it.
PORT_FUNC(sub_88B11FD8) {
  const u32 obj = ctx.r3.u32;
  HOP_ORIGINAL(sub_88B11FD8)(ctx, base);
  hop::StageWide(base, obj, kMedusa);  // netpos
}

// 88B11EA8: vt+332 receive (r4 sender, r5 payload, r6 len). netpos: node 28 -> 36 bytes, NetPos behind the record.
PORT_FUNC(sub_88B11EA8) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r5.u32, np_len = ctx.r6.u32;  // netpos: message, length
//@game dll_fcmedusa sub_88B11EA8 2 56
	ctx.r3.s64 = 28 + hod::net::kWireSize;  // netpos: node 8 bytes bigger, the NetPos behind the record
//@game dll_fcmedusa sub_88B11EA8 59 56
	if (ctx.r31.u32 != 0) hop::StoreNodeTail(base, ctx.r31.u32, kMedusa, np_payload, np_len);  // netpos
//@game dll_fcmedusa sub_88B11EA8 115 74
}

// 88B12088: decoder (guest: pop one record, decode it; host / offline: decide, send, target = own). netpos: the pop
// keeps the node's NetPos, the unpack of +17672/+17674 uses it.
PORT_FUNC(sub_88B12088) {
	REX_FUNC_PROLOGUE();
	hop::Popped np_rec;  // netpos: the NetPos of the node this call pops
//@game dll_fcmedusa sub_88B12088 2 81
	hop::TakeNodeTail(base, ctx.r3.u32, kMedusa, np_rec);  // netpos: read the NetPos before the free
//@game dll_fcmedusa sub_88B12088 83 214
	ctx.r11.s64 = hop::WideTenths(base, ctx.r31.u32, kMedusa, np_rec, false, ctx.r11.s32);  // netpos: the wide tenths
//@game dll_fcmedusa sub_88B12088 298 16
	ctx.r11.s64 = hop::WideTenths(base, ctx.r31.u32, kMedusa, np_rec, true, ctx.r11.s32);  // netpos: the wide tenths
//@game dll_fcmedusa sub_88B12088 315 569
}
