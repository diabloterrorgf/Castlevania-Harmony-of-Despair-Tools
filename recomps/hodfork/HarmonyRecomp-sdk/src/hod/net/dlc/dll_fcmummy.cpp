//@game-copies 7819f76e6df0032f51e052a369499bdd632fab3a4e65b5b8bcc2a91d56d349ec
// openhod: wide positions in dll_fcmummy (Mummy Man): its hop target on the wire (OPENHOD_NETPOS_DESIGN.md §5;
// T-recomp-fork-f5-late-hooks; RE inventory work/dlcnet/inv_hop5.md). Compiled only into the dll_fcmummy DLL target.
//
// Stock, the host sends a 20-byte record (obj+17660) whose word +8 packs the boss's own +164/+168 as u16 tenths
// (wraps at 6553.6 px); the guest unpacks it into the target pair it hops to. Ports (shared code: hop_common.h):
// - 88B913F8 (factory, 24 insns, readable): allocates 17752 + 32 bytes (stock 17752); the 32-byte wide send area
//   at obj+17752 is zeroed before the constructor.
// - 88B92218 (sender): the stock sender unchanged (record, pending flag), then the record plus the NetPos of own
//   +164/+168 is staged at obj+17752 and +17408/+17412 point there (len 20 + 8 = 28).
// - 88B920E8 (vt+332 receive, generated statement form): the list node is 28 + 8 bytes; the message's NetPos tail
//   (or the stock word's tenths for a 20-byte message) goes behind the record; under the boss lock at +17724, as stock.
// - 88B922F0 (decoder, generated statement form): the pop reads the node's NetPos before the free; the two unpacks of
//   +17668/+17670 take its tenths (same fcfid/frsp/fmuls 0.1f, bit-identical to stock in [0, 6553.5]). The
//   host / offline branch (target = own +164/+168 raw) is unchanged.
// Each changed line is marked `// netpos:`. src/hod/tests/test_dlcnet_hop5.cpp runs every port against the generated
// originals (gen/dlc_hop_mummy.inc). HOD_PORT_TEST builds this file for that test.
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
REX_FUNC(__restgprlr_27); REX_FUNC(__savegprlr_26); REX_FUNC(__savegprlr_27); REX_FUNC(sub_88B914A8);
REX_FUNC(sub_88B927D8); REX_FUNC(sub_88B929D0); REX_FUNC(sub_88B92D88); REX_FUNC(sub_88B93358);
REX_FUNC(sub_88B933F0); REX_FUNC(sub_88B934D0); REX_FUNC(sub_88B93528);
REX_FUNC(HOP_ORIGINAL(sub_88B92218));
}
PORT_FUNC(sub_88B92218);

namespace {
constexpr hop::Module kMummy{17752, 17660, 20, 0x88BB13E4, 0x88BB13E8};
}  // namespace

// 88B913F8: factory (export). netpos: object 17752 -> 17752 + 32 bytes, the extra bytes zeroed.
PORT_FUNC(sub_88B913F8) {
  hop::Factory(ctx, base, kMummy, &sub_88B914A8);
}

// 88B92218: host sender (only caller: the decoder's host branch, online). netpos: after the stock body, the wide copy
// of the record plus the NetPos of own +164/+168, and +17408/+17412 on it.
PORT_FUNC(sub_88B92218) {
  const u32 obj = ctx.r3.u32;
  HOP_ORIGINAL(sub_88B92218)(ctx, base);
  hop::StageWide(base, obj, kMummy);  // netpos
}

// 88B920E8: vt+332 receive (r4 sender, r5 payload, r6 len). netpos: node 28 -> 36 bytes, NetPos behind the record.
PORT_FUNC(sub_88B920E8) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r5.u32, np_len = ctx.r6.u32;  // netpos: message, length
//@game dll_fcmummy sub_88B920E8 2 56
	ctx.r3.s64 = 28 + hod::net::kWireSize;  // netpos: node 8 bytes bigger, the NetPos behind the record
//@game dll_fcmummy sub_88B920E8 59 56
	if (ctx.r31.u32 != 0) hop::StoreNodeTail(base, ctx.r31.u32, kMummy, np_payload, np_len);  // netpos
//@game dll_fcmummy sub_88B920E8 115 74
}

// 88B922F0: decoder (guest: pop one record, decode it; host / offline: decide, send, target = own). netpos: the pop
// keeps the node's NetPos, the unpack of +17668/+17670 uses it.
PORT_FUNC(sub_88B922F0) {
	REX_FUNC_PROLOGUE();
	hop::Popped np_rec;  // netpos: the NetPos of the node this call pops
//@game dll_fcmummy sub_88B922F0 2 83
	hop::TakeNodeTail(base, ctx.r3.u32, kMummy, np_rec);  // netpos: read the NetPos before the free
//@game dll_fcmummy sub_88B922F0 85 61
	ctx.r11.s64 = hop::WideTenths(base, ctx.r31.u32, kMummy, np_rec, false, ctx.r11.s32);  // netpos: the wide tenths
//@game dll_fcmummy sub_88B922F0 147 25
	ctx.r11.s64 = hop::WideTenths(base, ctx.r31.u32, kMummy, np_rec, true, ctx.r11.s32);  // netpos: the wide tenths
//@game dll_fcmummy sub_88B922F0 173 578
}
