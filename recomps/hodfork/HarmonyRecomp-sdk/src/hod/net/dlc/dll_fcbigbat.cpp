//@game-copies f100a461510a605b64b5f72ba9b7f441ee8d1a424fa1d4433970aab551cc40cd
// openhod: wide positions in dll_fcbigbat (Phantom Bat): its hop target on the wire (OPENHOD_NETPOS_DESIGN.md §5;
// T-recomp-fork-f5-late-hooks; RE inventory work/dlcnet/inv_hop5.md). Compiled only into the dll_fcbigbat DLL target.
//
// Stock, the host sends a 32-byte record (obj+17664) whose word +8 packs the boss's own +164/+168 as u16 tenths
// (wraps at 6553.6 px); the guest unpacks it into the target pair it hops to. Ports (shared code: hop_common.h):
// - 88A913F0 (factory, 24 insns, readable): allocates 17740 + 40 bytes (stock 17740); the 40-byte wide send area
//   at obj+17740 is zeroed before the constructor.
// - 88A92200 (sender): the stock sender unchanged (record, pending flag), then the record plus the NetPos of own
//   +164/+168 is staged at obj+17740 and +17408/+17412 point there (len 32 + 8 = 40).
// - 88A92100 (vt+332 receive, generated statement form): the list node is 40 + 8 bytes; the message's NetPos tail
//   (or the stock word's tenths for a 32-byte message) goes behind the record; no lock (stock has none here).
// - 88A922B0 (decoder, generated statement form): the pop reads the node's NetPos before the free; the two unpacks of
//   +17672/+17674 take its tenths (same fcfid/frsp/fmuls 0.1f, bit-identical to stock in [0, 6553.5]). The
//   host / offline branch (target = own +164/+168 raw) is unchanged.
// Each changed line is marked `// netpos:`. src/hod/tests/test_dlcnet_hop5.cpp runs every port against the generated
// originals (gen/dlc_hop_bigbat.inc). HOD_PORT_TEST builds this file for that test.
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
REX_FUNC(__restgprlr_27); REX_FUNC(__restgprlr_28); REX_FUNC(__savegprlr_27); REX_FUNC(__savegprlr_28);
REX_FUNC(sub_88A914A0); REX_FUNC(sub_88A927A0); REX_FUNC(sub_88A92990); REX_FUNC(sub_88A92A60);
REX_FUNC(sub_88A92B30); REX_FUNC(sub_88A92BB8); REX_FUNC(sub_88A92F50); REX_FUNC(sub_88A93520);
REX_FUNC(sub_88A935B8); REX_FUNC(sub_88A93698); REX_FUNC(sub_88A936F0); REX_FUNC(sub_88A95258);
REX_FUNC(sub_88A952D8); REX_FUNC(sub_88A98EA0);
REX_FUNC(HOP_ORIGINAL(sub_88A92200));
}
PORT_FUNC(sub_88A92200);

namespace {
constexpr hop::Module kBigbat{17740, 17664, 32, 0x88AB1564, 0x88AB1568};
}  // namespace

// 88A913F0: factory (export). netpos: object 17740 -> 17740 + 40 bytes, the extra bytes zeroed.
PORT_FUNC(sub_88A913F0) {
  hop::Factory(ctx, base, kBigbat, &sub_88A914A0);
}

// 88A92200: host sender (only caller: the decoder's host branch, online). netpos: after the stock body, the wide copy
// of the record plus the NetPos of own +164/+168, and +17408/+17412 on it.
PORT_FUNC(sub_88A92200) {
  const u32 obj = ctx.r3.u32;
  HOP_ORIGINAL(sub_88A92200)(ctx, base);
  hop::StageWide(base, obj, kBigbat);  // netpos
}

// 88A92100: vt+332 receive (r4 sender, r5 payload, r6 len). netpos: node 40 -> 48 bytes, NetPos behind the record.
PORT_FUNC(sub_88A92100) {
	REX_FUNC_PROLOGUE();
	const u32 np_payload = ctx.r5.u32, np_len = ctx.r6.u32;  // netpos: message, length
//@game dll_fcbigbat sub_88A92100 2 38
	ctx.r3.s64 = 40 + hod::net::kWireSize;  // netpos: node 8 bytes bigger, the NetPos behind the record
//@game dll_fcbigbat sub_88A92100 41 43
	if (ctx.r31.u32 != 0) hop::StoreNodeTail(base, ctx.r31.u32, kBigbat, np_payload, np_len);  // netpos
//@game dll_fcbigbat sub_88A92100 84 69
}

// 88A922B0: decoder (guest: pop one record, decode it; host / offline: decide, send, target = own). netpos: the pop
// keeps the node's NetPos, the unpack of +17672/+17674 uses it.
PORT_FUNC(sub_88A922B0) {
	REX_FUNC_PROLOGUE();
	hop::Popped np_rec;  // netpos: the NetPos of the node this call pops
//@game dll_fcbigbat sub_88A922B0 2 69
	hop::TakeNodeTail(base, ctx.r3.u32, kBigbat, np_rec);  // netpos: read the NetPos before the free
//@game dll_fcbigbat sub_88A922B0 71 112
	ctx.r11.s64 = hop::WideTenths(base, ctx.r31.u32, kBigbat, np_rec, false, ctx.r10.s32);  // netpos: the wide tenths
//@game dll_fcbigbat sub_88A922B0 184 25
	ctx.r11.s64 = hop::WideTenths(base, ctx.r31.u32, kBigbat, np_rec, true, ctx.r11.s32);  // netpos: the wide tenths
//@game dll_fcbigbat sub_88A922B0 210 528
}
