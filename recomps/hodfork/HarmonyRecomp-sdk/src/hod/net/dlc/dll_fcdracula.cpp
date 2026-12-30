//@game-copies cbb2cacca2af7d4deb301cfa3c106a9b31ddcf18f3c3c89e8d76a72e809d03ec
// openhod: Dracula's far-spell target past 32767 px (DLC module dll_fcdracula; OPENHOD_LIMITS.md N3,
// OPENHOD_NETPOS_DESIGN.md §5, T-recomp-fork-f5-late-hooks; RE in work/dlcnet/inv_ryu_dracula.md §2).
//
// Stock, the host (and an offline game) captures the target player's position as whole pixels truncated toward zero
// (fctiwz) and keeps only the low 16 bits: x at +17630, y - 48 at +17632. The far spell reads them back signed (lha),
// so a target past +-32767 px wraps, offline too. Online, the host sends the pair inside an 8-byte state record (w0,
// w1 = x << 16 | y-48) from +17852 through the exe stand-in ([obj+17408], [obj+17412] bytes); the guest's vt+332 puts
// {w0, w1} into a list that the think (8BF11E40, not ported) moves to a second list that the decoder pops.
//
// - Target slot: the full pair, s32 x and s32 (y - 48), lives in the object's wide area (+17928 / +17932). Its low 16
//   bits are always the stock halves (the capture writes both, the guest's decoder writes both); the far spell uses
//   it only while that holds, else the stock halves. Within +-32767 px it is the same value as the halves read
//   signed: bit-exact with stock on host, guest and offline; past that the target no longer wraps (the fix).
// - Send (§5.2, §5.4): the factory allocates the object 32 bytes bigger (zeroed). A sent state-10 record is copied
//   into the wide area with s32 x and s32 (y - 48), big-endian, behind it (16 bytes) and +17408 / +17412 point there.
// - Pointer rule: the module's writers of +17852 are 8BF14EF0 (every state record) and 8BF15068 (the 0x82 direction
//   record, also offline), both ported; +17408 / +17412 are written by the setup 8BF11A00 (stock pointer, 8), the
//   ctor (0) and these two ports. A send of any other record from 8BF14EF0, and every 8BF15068 record, puts the stock
//   pointer back when a state-10 send had moved it, so every message the module sends goes out from the right bytes.
// - Receive (§5.3): unported code (8BF11E40) moves the records between lists, so a module-local side ring per object
//   holds {w0, w1, x, y-48} for each state-10 record with a tail that belongs to its w1; the decoder takes the first
//   entry with the same (w0, w1) (8BF11E40 keeps every 0x81 record in order, so older entries are stale) and writes
//   the slot from it, else from the stock halves sign-extended. A message without the tail decodes as stock.
//
// The ports are copies of the generated code (src/hod/tests/gen/dlc_dra_ports.inc), kept in the generated statement
// form so every float, flag and register stays exact; each change is a line marked `// netpos:`.
// src/hod/tests/test_dlcnet_ryu_dracula.cpp runs each against the generated original.
//
// Compiled only into the dll_fcdracula target, with that module's harmonyrecomp_pch.h forced (the REX_ macros and
// types; the callees are declared below). HOD_PORT_TEST builds the file for the test instead.
#include <climits>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <deque>
#include <mutex>
#include <unordered_map>

#if defined(HOD_PORT_TEST)
#include "../../tests/gen_harness.h"
#endif

// The module functions and imports the ports call (generated code, or the other ports of this file).
extern "C" {
REX_FUNC(sub_8BF11550); REX_FUNC(sub_8BF15270); REX_FUNC(sub_8BF15558); REX_FUNC(sub_8BF14FA8);
REX_FUNC(sub_8BF157D0); REX_FUNC(sub_8BF15758); REX_FUNC(sub_8BF129A8); REX_FUNC(sub_8BF12380);
REX_FUNC(sub_8BF113E8); REX_FUNC(sub_8BF125B8); REX_FUNC(sub_8BF148E8); REX_FUNC(sub_8BF14EF0);
REX_FUNC(__imp__RtlEnterCriticalSection); REX_FUNC(__imp__RtlLeaveCriticalSection);
REX_FUNC(__savegprlr_24); REX_FUNC(__restgprlr_24); REX_FUNC(__savegprlr_28); REX_FUNC(__restgprlr_28);
REX_FUNC(__savegprlr_29); REX_FUNC(__restgprlr_29);
}
#define PORT_FUNC(name) extern "C" REX_FUNC(name)

#include "../netpos.h"
#include "moved.h"

namespace {
namespace dra {

constexpr u32 kStockSize = 17912;  // the factory's stock allocation
constexpr u32 kWideSize = 32;
constexpr u32 kWideArea = kStockSize;
constexpr u32 kStage = kWideArea;           // the 16-byte message: stock record (8), s32 x, s32 y-48
constexpr u32 kSlotX = kWideArea + 16;      // the target, s32 whole pixels
constexpr u32 kSlotY = kWideArea + 20;      // (y - 48)
constexpr u32 kRecord = 17852, kRecordLen = 8;
constexpr u32 kWireLen = kRecordLen + 8;    // 16
constexpr u32 kHalfX = 17630, kHalfY = 17632;
constexpr u32 kPayloadPtr = 17408, kPayloadLen = 17412;
constexpr size_t kRingCap = 64;  // state-10 records in flight; the far spell is rare

static_assert(kSlotY + 4 <= kWideArea + kWideSize);

struct Entry {
  u32 w0, w1;
  int32_t x, y;  // y is y - 48, as the halves
};

std::mutex g_mu;
std::unordered_map<u32, std::deque<Entry>> g_rings;  // key: object guest address

// A state record of the far spell (8BF15270: 0x81 | state 10 << 16).
bool IsTarget(u32 w0) { return (w0 >> 24) == 0x81 && ((w0 >> 16) & 0xFF) == 10; }
// A full pair belongs to the stock halves when they are its low 16 bits.
bool Belongs(int32_t x, int32_t y, u32 halves) {
  return ((static_cast<u32>(x) & 0xFFFFu) << 16 | (static_cast<u32>(y) & 0xFFFFu)) == halves;
}
u32 Halves(u8* base, u32 obj) {
  return static_cast<u32>(REX_LOAD_U16(obj + kHalfX)) << 16 | static_cast<u32>(REX_LOAD_U16(obj + kHalfY));
}

void NewObject(u8* base, u32 obj) {
  if (obj == 0) return;
  std::memset(REX_RAW_ADDR(obj + kWideArea), 0, kWideSize);
  std::lock_guard<std::mutex> lock(g_mu);
  g_rings.erase(obj);
}

// Capture: x and y are the full fctiwz results.
void StoreSlot(u8* base, u32 obj, int32_t x, int32_t y) {
  hod::net::StoreS32(REX_RAW_ADDR(obj + kSlotX), x);
  hod::net::StoreS32(REX_RAW_ADDR(obj + kSlotY), static_cast<int32_t>(static_cast<u32>(y) - 48u));
}

// Far spell: the slot replaces the lha of a half when the slot belongs to the halves.
bool Slot(u8* base, u32 obj, int32_t& x, int32_t& y) {
  x = hod::net::LoadS32(REX_RAW_ADDR(obj + kSlotX));
  y = hod::net::LoadS32(REX_RAW_ADDR(obj + kSlotY));
  return Belongs(x, y, Halves(base, obj));
}
void SlotX(u8* base, u32 obj, PPCRegister& r) {
  int32_t x, y;
  if (Slot(base, obj, x, y)) r.s64 = x;
}
void SlotY(u8* base, u32 obj, PPCRegister& r) {
  int32_t x, y;
  if (Slot(base, obj, x, y)) r.s64 = y;
}

// Any record that goes from +17852 itself: the stock pointer, if a state-10 send had moved it.
void StockPointer(u8* base, u32 obj) {
  if (REX_LOAD_U32(obj + kPayloadPtr) != obj + kStage) return;
  REX_STORE_U32(obj + kPayloadPtr, obj + kRecord);
  REX_STORE_U32(obj + kPayloadLen, kRecordLen);
}

// 8BF14EF0's send: the record just stored at +17852.
void StageSend(u8* base, u32 obj) {
  const u32 w0 = REX_LOAD_U32(obj + kRecord), w1 = REX_LOAD_U32(obj + kRecord + 4);
  const int32_t x = hod::net::LoadS32(REX_RAW_ADDR(obj + kSlotX));
  const int32_t y = hod::net::LoadS32(REX_RAW_ADDR(obj + kSlotY));
  if (!IsTarget(w0) || !Belongs(x, y, w1)) {
    StockPointer(base, obj);
    return;
  }
  std::memcpy(REX_RAW_ADDR(obj + kStage), REX_RAW_ADDR(obj + kRecord), kRecordLen);
  hod::net::StoreS32(REX_RAW_ADDR(obj + kStage + kRecordLen), x);
  hod::net::StoreS32(REX_RAW_ADDR(obj + kStage + kRecordLen + 4), y);
  REX_STORE_U32(obj + kPayloadPtr, obj + kStage);
  REX_STORE_U32(obj + kPayloadLen, kWireLen);
}

// Receive (under the list lock 17860; the ring has its own).
void Received(u8* base, u32 obj, u32 payload, u32 len) {
  if (len < kWireLen) return;
  const u32 w0 = REX_LOAD_U32(payload), w1 = REX_LOAD_U32(payload + 4);
  if (!IsTarget(w0)) return;
  const int32_t x = hod::net::LoadS32(REX_RAW_ADDR(payload + kRecordLen));
  const int32_t y = hod::net::LoadS32(REX_RAW_ADDR(payload + kRecordLen + 4));
  if (!Belongs(x, y, w1)) return;
  std::lock_guard<std::mutex> lock(g_mu);
  auto& ring = g_rings[obj];
  ring.push_back(Entry{w0, w1, x, y});
  if (ring.size() > kRingCap) ring.pop_front();
}

// Decoder, state 10 (w0, w1 the popped record; the halves are already stored).
void DecodeTarget(u8* base, u32 obj, u32 w0, u32 w1) {
  int32_t x = static_cast<int16_t>(w1 >> 16), y = static_cast<int16_t>(w1 & 0xFFFFu);
  {
    std::lock_guard<std::mutex> lock(g_mu);
    auto it = g_rings.find(obj);
    if (it != g_rings.end()) {
      auto& ring = it->second;
      for (auto e = ring.begin(); e != ring.end(); ++e) {
        if (e->w0 == w0 && e->w1 == w1) {
          x = e->x;
          y = e->y;
          ring.erase(ring.begin(), e + 1);
          break;
        }
      }
      if (ring.empty()) g_rings.erase(it);
    }
  }
  hod::net::StoreS32(REX_RAW_ADDR(obj + kSlotX), x);
  hod::net::StoreS32(REX_RAW_ADDR(obj + kSlotY), y);
}

}  // namespace dra
}  // namespace

// 8BF11490 factory (allocator from r3, 17912 bytes, ctor 8BF11550). netpos: allocates 32 bytes more and zeroes
// them (wide send area and target slot at +17912), and forgets any ring of an old object at the same address.
PORT_FUNC(sub_8BF11490) {
//@game dll_fcdracula sub_8BF11490 1 11
	ctx.r10.s64 = HOD_HERE_HIGH(-1947009024);
//@game dll_fcdracula sub_8BF11490 13 1
	ctx.r9.s64 = HOD_HERE_HIGH(-1947009024);
//@game dll_fcdracula sub_8BF11490 15 11
	ctx.r3.s64 = 17912 + dra::kWideSize;  // netpos: 32 bytes more (wide send area, target slot)
//@game dll_fcdracula sub_8BF11490 27 3
	ctx.lr = HOD_HERE(0x8BF114C4);
//@game dll_fcdracula sub_8BF11490 31 11
	dra::NewObject(base, ctx.r3.u32);  // netpos: zero the wide area, drop an old object's ring
//@game dll_fcdracula sub_8BF11490 42 1
	ctx.lr = HOD_HERE(0x8BF114D8);
//@game dll_fcdracula sub_8BF11490 44 15
}

// 8BF12268 target capture (s6; host and offline). netpos: also keeps the full fctiwz results in the slot: s32 x and
// s32 (y - 48), whole pixels (the stock halves +17630 / +17632 are their low 16 bits, unchanged).
PORT_FUNC(sub_8BF12268) {
	REX_FUNC_PROLOGUE();
	PPCRegister temp{};
	u32 ea{};
	int32_t netpos_x = 0;  // netpos: x's full fctiwz result (whole pixels)
//@game dll_fcdracula sub_8BF12268 4 21
	ctx.lr = HOD_HERE(0x8BF12290);
//@game dll_fcdracula sub_8BF12268 26 40
	ctx.lr = HOD_HERE(0x8BF122DC);
//@game dll_fcdracula sub_8BF12268 67 65
	netpos_x = static_cast<int32_t>(ctx.f0.s64);  // netpos
//@game dll_fcdracula sub_8BF12268 132 18
	dra::StoreSlot(base, ctx.r31.u32, netpos_x, static_cast<int32_t>(ctx.f0.s64));  // netpos: (x, y - 48), s32
//@game dll_fcdracula sub_8BF12268 150 13
}

// 8BF145F0 far spell (every machine). netpos: the spell point is the slot's s32 pair when its low halves equal
// +17630 / +17632, else the stock lha of the halves.
PORT_FUNC(sub_8BF145F0) {
//@game dll_fcdracula sub_8BF145F0 1 16
	ctx.r11.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF145F0 18 32
	ctx.r11.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF145F0 51 21
	ctx.r9.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF145F0 73 3
	ctx.r7.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF145F0 77 43
	ctx.r11.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF145F0 121 14
	dra::SlotY(base, ctx.r31.u32, ctx.r10);  // netpos: the slot's s32 y when it belongs to the halves
//@game dll_fcdracula sub_8BF145F0 135 11
	dra::SlotX(base, ctx.r31.u32, ctx.r11);  // netpos: the slot's s32 x when it belongs to the halves
//@game dll_fcdracula sub_8BF145F0 146 36
	ctx.lr = HOD_HERE(0x8BF1472C);
//@game dll_fcdracula sub_8BF145F0 183 15
	ctx.lr = HOD_HERE(0x8BF14744);
//@game dll_fcdracula sub_8BF145F0 199 2
	ctx.r10.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF145F0 202 47
	ctx.lr = HOD_HERE(0x8BF1479C);
//@game dll_fcdracula sub_8BF145F0 250 28
}

// 8BF14EF0 sender (state record via 8BF15270 to +17852). netpos: a sent state-10 record whose w1 is the slot's
// low halves is copied to the wide area with s32 x, s32 (y - 48) behind it and +17408 / +17412 point there (16
// bytes); any other sent record puts the stock pointer back (+17852, 8) if it was moved.
PORT_FUNC(sub_8BF14EF0) {
//@game dll_fcdracula sub_8BF14EF0 1 55
	ctx.lr = HOD_HERE(0x8BF14F50);
//@game dll_fcdracula sub_8BF14EF0 57 32
	dra::StageSend(base, ctx.r7.u32);  // netpos: state 10 from the wide area, else the stock pointer
//@game dll_fcdracula sub_8BF14EF0 89 7
	ctx.lr = HOD_HERE(0x8BF14F98);
//@game dll_fcdracula sub_8BF14EF0 97 10
}

// 8BF15068 second sender (0x82 direction record to +17852, also offline). netpos: puts the stock pointer back
// (+17852, 8) before marking the send if a state-10 send had moved it; nothing else.
PORT_FUNC(sub_8BF15068) {
//@game dll_fcdracula sub_8BF15068 1 6
	ctx.lr = HOD_HERE(0x8BF15070);
//@game dll_fcdracula sub_8BF15068 8 49
	ctx.r30.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF15068 58 20
	ctx.r11.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF15068 79 20
	ctx.r8.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF15068 100 4
	ctx.r11.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF15068 105 20
	ctx.r11.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF15068 126 99
	ctx.r11.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF15068 226 45
	dra::StockPointer(base, ctx.r31.u32);  // netpos: this record goes from +17852 (8 bytes)
//@game dll_fcdracula sub_8BF15068 271 9
	ctx.lr = HOD_HERE(0x8BF1524C);
//@game dll_fcdracula sub_8BF15068 281 23
}

// 8BF11830 receive (vt+332; r5 payload, r6 len): queues a node {w0, w1} into list +17888 exactly as stock.
// netpos: a state-10 record with a 16-byte tail that belongs to w1 also goes into the side ring.
PORT_FUNC(sub_8BF11830) {
	REX_FUNC_PROLOGUE();
	u32 ea{};
	const u32 netpos_obj = ctx.r3.u32, netpos_payload = ctx.r5.u32, netpos_len = ctx.r6.u32;  // netpos
//@game dll_fcdracula sub_8BF11830 3 3
	ctx.lr = HOD_HERE(0x8BF11838);
//@game dll_fcdracula sub_8BF11830 7 21
	ctx.lr = HOD_HERE(0x8BF1185C);
//@game dll_fcdracula sub_8BF11830 29 2
	ctx.r11.s64 = HOD_HERE_HIGH(-1947009024);
//@game dll_fcdracula sub_8BF11830 32 19
	ctx.lr = HOD_HERE(0x8BF11888);
//@game dll_fcdracula sub_8BF11830 52 41
	ctx.lr = HOD_HERE(0x8BF118C8);
//@game dll_fcdracula sub_8BF11830 94 9
	dra::Received(base, netpos_obj, netpos_payload, netpos_len);  // netpos: side ring (under 17860)
//@game dll_fcdracula sub_8BF11830 103 1
	ctx.lr = HOD_HERE(0x8BF118DC);
//@game dll_fcdracula sub_8BF11830 105 7
}

// 8BF12800 decoder (s7): pops list +17900 exactly as stock. netpos: for a state-10 record, after the stock stores
// of the halves, the slot gets the first ring entry with the same (w0, w1) (dropping older ones), else the
// stock halves sign-extended.
PORT_FUNC(sub_8BF12800) {
//@game dll_fcdracula sub_8BF12800 1 5
	ctx.lr = HOD_HERE(0x8BF12808);
//@game dll_fcdracula sub_8BF12800 7 13
	ctx.lr = HOD_HERE(0x8BF1281C);
//@game dll_fcdracula sub_8BF12800 21 7
	ctx.lr = HOD_HERE(0x8BF12828);
//@game dll_fcdracula sub_8BF12800 29 7
	ctx.lr = HOD_HERE(0x8BF12834);
//@game dll_fcdracula sub_8BF12800 37 33
	ctx.lr = HOD_HERE(0x8BF12870);
//@game dll_fcdracula sub_8BF12800 71 13
	ctx.lr = HOD_HERE(0x8BF12888);
//@game dll_fcdracula sub_8BF12800 85 24
	ctx.lr = HOD_HERE(0x8BF128B8);
//@game dll_fcdracula sub_8BF12800 110 12
	ctx.r12.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_fcdracula sub_8BF12800 123 5
	ctx.r12.s64 = HOD_HERE_HIGH(-1947140096);
//@game dll_fcdracula sub_8BF12800 129 34
	}
//@game dll_fcdracula sub_8BF12800 164 46
	dra::DecodeTarget(base, ctx.r31.u32, ctx.r29.u32, ctx.r30.u32);  // netpos: the slot from the ring
//@game dll_fcdracula sub_8BF12800 210 15
	ctx.lr = HOD_HERE(0x8BF12960);
//@game dll_fcdracula sub_8BF12800 226 33
	ctx.lr = HOD_HERE(0x8BF12998);
//@game dll_fcdracula sub_8BF12800 260 10
}
