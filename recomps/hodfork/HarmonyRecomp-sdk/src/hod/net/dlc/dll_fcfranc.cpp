//@game-copies 8d0276e4205a775c73b7a354f28bb5524465b582d60c29afadaad2d02552742d
// openhod: wide positions in dll_fcfranc (The Creature): its hop target on the wire (OPENHOD_NETPOS_DESIGN.md §5;
// T-recomp-fork-f5-late-hooks; RE inventory work/dlcnet/inv_hop5.md). Compiled only into the dll_fcfranc DLL target.
//
// Stock, the host sends a 16-byte record (obj+17660) whose word +8 packs the boss's own +164/+168 as u16 tenths
// (wraps at 6553.6 px); the guest unpacks it into the target pair it hops to. Ports (shared code: hop_common.h):
// - 88A113F8 (factory, 24 insns, readable): allocates 17748 + 32 bytes (stock 17748); the 32-byte wide send area
//   at obj+17748 is zeroed before the constructor.
// - 88A12250 (sender): the stock sender unchanged (record, pending flag), then the record plus the NetPos of own
//   +164/+168 is staged at obj+17748 and +17408/+17412 point there (len 16 + 8 = 24).
// - 88A12110 (vt+332 receive, generated statement form): the list node is 24 + 8 bytes; the message's NetPos tail
//   (or the stock word's tenths for a 16-byte message) goes behind the record; under the boss lock at +17720, as stock.
// - 88A12350 (decoder, generated statement form): the pop reads the node's NetPos before the free; the two unpacks of
//   +17668/+17670 take its tenths (same fcfid/frsp/fmuls 0.1f, bit-identical to stock in [0, 6553.5]). The
//   host / offline branch (target = own +164/+168 raw) is unchanged.
// Each changed line is marked `// netpos:`. src/hod/tests/test_dlcnet_hop5.cpp runs every port against the generated
// originals (gen/dlc_hop_franc.inc). HOD_PORT_TEST builds this file for that test.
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
REX_FUNC(__restgprlr_28); REX_FUNC(__savegprlr_26); REX_FUNC(__savegprlr_28); REX_FUNC(sub_88A114A8);
REX_FUNC(sub_88A128C8); REX_FUNC(sub_88A12AC0); REX_FUNC(sub_88A12C18); REX_FUNC(sub_88A12D88);
REX_FUNC(sub_88A13358); REX_FUNC(sub_88A133F0); REX_FUNC(sub_88A13460);
REX_FUNC(HOP_ORIGINAL(sub_88A12250));
}
PORT_FUNC(sub_88A12250);

namespace {
constexpr hop::Module kFranc{17748, 17660, 16, 0x88A313E4, 0x88A313E8};
}  // namespace

// 88A113F8: factory (export). netpos: object 17748 -> 17748 + 32 bytes, the extra bytes zeroed.
PORT_FUNC(sub_88A113F8) {
  hop::Factory(ctx, base, kFranc, &sub_88A114A8);
}

// 88A12250: host sender (only caller: the decoder's host branch, online). netpos: after the stock body, the wide copy
// of the record plus the NetPos of own +164/+168, and +17408/+17412 on it.
PORT_FUNC(sub_88A12250) {
  const u32 obj = ctx.r3.u32;
  HOP_ORIGINAL(sub_88A12250)(ctx, base);
  hop::StageWide(base, obj, kFranc);  // netpos
}

// 88A12110: vt+332 receive (r4 sender, r5 payload, r6 len). netpos: node 24 -> 32 bytes, NetPos behind the record.
PORT_FUNC(sub_88A12110) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r5.u32, np_len = ctx.r6.u32;  // netpos: message, length
//@game dll_fcfranc sub_88A12110 2 54
	ctx.r3.s64 = 24 + hod::net::kWireSize;  // netpos: node 8 bytes bigger, the NetPos behind the record
//@game dll_fcfranc sub_88A12110 57 54
	if (ctx.r31.u32 != 0) hop::StoreNodeTail(base, ctx.r31.u32, kFranc, np_payload, np_len);  // netpos
//@game dll_fcfranc sub_88A12110 111 74
}

// 88A12350: decoder (guest: pop one record, decode it; host / offline: decide, send, target = own). netpos: the pop
// keeps the node's NetPos, the unpack of +17668/+17670 uses it.
PORT_FUNC(sub_88A12350) {
	REX_FUNC_PROLOGUE();
	hop::Popped np_rec;  // netpos: the NetPos of the node this call pops
//@game dll_fcfranc sub_88A12350 2 83
	hop::TakeNodeTail(base, ctx.r3.u32, kFranc, np_rec);  // netpos: read the NetPos before the free
//@game dll_fcfranc sub_88A12350 85 123
	ctx.r10.s64 = hop::WideTenths(base, ctx.r31.u32, kFranc, np_rec, false, ctx.r10.s32);  // netpos: the wide tenths
//@game dll_fcfranc sub_88A12350 209 26
	ctx.r11.s64 = hop::WideTenths(base, ctx.r31.u32, kFranc, np_rec, true, ctx.r11.s32);  // netpos: the wide tenths
//@game dll_fcfranc sub_88A12350 236 593
}
