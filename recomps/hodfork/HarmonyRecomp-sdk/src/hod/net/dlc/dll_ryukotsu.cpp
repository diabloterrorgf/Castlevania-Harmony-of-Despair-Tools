//@game-copies e550e311ec9fbd312b4650ef456a439f90688874b54c69d54293b23c8206e2d0
// openhod: wide positions for Ryukotsuki (DLC module dll_ryukotsu; OPENHOD_NETPOS_DESIGN.md §5, T-recomp-fork-f5-late-hooks;
// RE in work/dlcnet/inv_ryu_dracula.md §1).
//
// Stock, the host sends one 12-byte record (+17712: state and flags, four bytes, then x and y as u16 tenths) through
// the exe stand-in (82254750 sends [obj+17408] with [obj+17412] bytes); the guest's vt+332 queues it in a guest vector
// (+17724, FIFO, soft cap 32) and the think's decoder applies the front record later, unpacking the u16 tenths into
// its own position (+164 / +168): past 6553.6 px it wraps.
//
// - Send (§5.2): the factory allocates the object 32 bytes bigger (zeroed: the wide send area at +17768). The sender
//   builds the stock record exactly as stock, copies it into the wide area with a hod::net::NetPos of (+164, +168)
//   behind it and points +17408 / +17412 at it (20 bytes). The in-object record keeps its stock value.
// - Pointer rule: 8BF119F0 is the module's only sender (the only writer of +17712..+17723); the other writers of
//   +17408 / +17412 are the setup 8BF11B38 (stock pointer, 12) and the ctor (0). Every send of the module goes through
//   the port, which sets both again each time, so the moved pointer is right for every message.
// - Receive (§5.3): unported code clears the queue (8BF11B38, 8BF11E70) and the receive's overflow clear drops all of
//   it, so a module-local side ring per object holds {stock 12 bytes, NetPos} for each queued record. Clears drop
//   everything and pushes go to the back, so trimming the ring's front to the queue count (under the queue's lock
//   17740) keeps ring and queue in step. The decoder uses the ring front's position only when its stock bytes equal
//   the record it applies, else the stock unpack. A message without the tail decodes as stock.
// - Offline: +17418 (online) is 0; none of the three message functions does anything, as stock. The factory's extra
//   32 bytes are the only difference.
//
// The ports are copies of the generated code (src/hod/tests/gen/dlc_ryu_ports.inc), kept in the generated statement
// form so every float, flag and register stays exact; each change is a line marked `// netpos:`.
// src/hod/tests/test_dlcnet_ryu_dracula.cpp runs each against the generated original.
//
// Compiled only into the dll_ryukotsu target, with that module's harmonyrecomp_pch.h forced (the REX_ macros and
// types; the callees are declared below). HOD_PORT_TEST builds the file for the test instead.
#include <climits>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <deque>
#include <mutex>
#include <optional>
#include <unordered_map>

#if defined(HOD_PORT_TEST)
#include "../../tests/gen_harness.h"
#endif

// The module functions and imports the ports call (generated code, or the other ports of this file).
extern "C" {
REX_FUNC(sub_8BF15FC8); REX_FUNC(sub_8BF17BE0); REX_FUNC(sub_8BF12360);
REX_FUNC(__imp__RtlInitializeCriticalSection); REX_FUNC(__imp__RtlEnterCriticalSection);
REX_FUNC(__imp__RtlLeaveCriticalSection);
REX_FUNC(__savegprlr_28); REX_FUNC(__restgprlr_28); REX_FUNC(__savegprlr_29); REX_FUNC(__restgprlr_29);
}
#define PORT_FUNC(name) extern "C" REX_FUNC(name)

#include "../netpos.h"
#include "moved.h"

namespace {
namespace ryu {

using hod::net::NetPos;

constexpr u32 kStockSize = 17768;  // the factory's stock allocation
constexpr u32 kWideSize = 32;
constexpr u32 kWideArea = kStockSize;  // stock record (12) + NetPos (8)
constexpr u32 kRecord = 17712, kRecordLen = 12;
constexpr u32 kWireLen = kRecordLen + hod::net::kWireSize;  // 20
constexpr u32 kPayloadPtr = 17408, kPayloadLen = 17412;
constexpr u32 kQueueBegin = 17728, kQueueEnd = 17732;
constexpr u32 kPosX = 164, kPosY = 168;
constexpr size_t kRingCap = 256;  // a hard bound; the queue itself holds 32 plus the priority kinds

static_assert(kWireLen <= kWideSize);

struct Entry {
  u8 stock[kRecordLen];
  bool wide;
  NetPos pos;
};

std::mutex g_mu;
std::unordered_map<u32, std::deque<Entry>> g_rings;  // key: object guest address

float LoadF(u8* base, u32 a) {
  const u32 u = REX_LOAD_U32(a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
void StoreF(u8* base, u32 a, float f) {
  u32 u;
  std::memcpy(&u, &f, 4);
  REX_STORE_U32(a, u);
}

// The queue's record count, as the stock code computes it ((end - begin) / 12, divw).
u32 QueueCount(u8* base, u32 obj) {
  const int32_t bytes = static_cast<int32_t>(REX_LOAD_U32(obj + kQueueEnd) - REX_LOAD_U32(obj + kQueueBegin));
  return bytes > 0 ? static_cast<u32>(bytes / 12) : 0u;
}

// Caller holds g_mu. Drops ring entries from the front until the ring is no longer than the queue.
void Trim(std::deque<Entry>& ring, u32 count) {
  while (ring.size() > count) ring.pop_front();
}

// A new object at obj (null: the allocation failed).
void NewObject(u8* base, u32 obj) {
  if (obj == 0) return;
  std::memset(REX_RAW_ADDR(obj + kWideArea), 0, kWideSize);
  std::lock_guard<std::mutex> lock(g_mu);
  g_rings.erase(obj);
}

// Sender: the stock record (just built at +17712) and the NetPos of the same position, sent from the wide area.
void StageSend(u8* base, u32 obj) {
  std::memcpy(REX_RAW_ADDR(obj + kWideArea), REX_RAW_ADDR(obj + kRecord), kRecordLen);
  hod::net::Store(REX_RAW_ADDR(obj + kWideArea + kRecordLen),
                  NetPos::Encode(LoadF(base, obj + kPosX), LoadF(base, obj + kPosY)));
  REX_STORE_U32(obj + kPayloadPtr, obj + kWideArea);
  REX_STORE_U32(obj + kPayloadLen, kWireLen);
}

// Receive (under the queue's lock): one ring entry per queued record, then the ring trimmed to the queue.
void Received(u8* base, u32 obj, u32 payload, u32 len, bool pushed) {
  std::lock_guard<std::mutex> lock(g_mu);
  auto it = g_rings.find(obj);
  if (pushed) {
    if (it == g_rings.end()) it = g_rings.emplace(obj, std::deque<Entry>{}).first;
    Entry e{};
    std::memcpy(e.stock, REX_RAW_ADDR(payload), kRecordLen);
    if (len >= kWireLen) {
      e.pos = hod::net::Load(REX_RAW_ADDR(payload + kRecordLen));
      e.wide = hod::net::Matches(e.pos, REX_LOAD_U32(payload + 8));
    }
    it->second.push_back(e);
    if (it->second.size() > kRingCap) it->second.pop_front();
  }
  if (it == g_rings.end()) return;
  Trim(it->second, QueueCount(base, obj));
  if (it->second.empty()) g_rings.erase(it);
}

// Decoder (under the queue's lock): the ring entry of the queue's front record, if there is one.
std::optional<Entry> Front(u8* base, u32 obj) {
  std::lock_guard<std::mutex> lock(g_mu);
  auto it = g_rings.find(obj);
  if (it == g_rings.end()) return std::nullopt;
  Trim(it->second, QueueCount(base, obj));
  if (it->second.empty()) return std::nullopt;
  return it->second.front();
}

// After the stock unpack of the front record `rec`: its wide position, when the entry belongs to it.
void Apply(u8* base, u32 obj, u32 rec, const std::optional<Entry>& front) {
  if (!front || !front->wide || std::memcmp(front->stock, REX_RAW_ADDR(rec), kRecordLen) != 0) return;
  StoreF(base, obj + kPosX, front->pos.X());
  StoreF(base, obj + kPosY, front->pos.Y());
}

// The front record was popped (the queue's end already moved): the ring follows the queue.
void Pop(u8* base, u32 obj) {
  std::lock_guard<std::mutex> lock(g_mu);
  auto it = g_rings.find(obj);
  if (it == g_rings.end()) return;
  Trim(it->second, QueueCount(base, obj));
  if (it->second.empty()) g_rings.erase(it);
}

}  // namespace ryu
}  // namespace

// 8BF113F0 factory (vtable-less create: allocator from r3, 17768 bytes, ctor 8BF15FC8). netpos: allocates
// 32 bytes more and zeroes them (the wide send area at +17768), and forgets any ring of an old object at the
// same address.
PORT_FUNC(sub_8BF113F0) {
//@game dll_ryukotsu sub_8BF113F0 1 16
	ctx.r10.s64 = HOD_HERE_HIGH(-1947009024);
//@game dll_ryukotsu sub_8BF113F0 18 1
	ctx.r9.s64 = HOD_HERE_HIGH(-1947009024);
//@game dll_ryukotsu sub_8BF113F0 20 13
	ctx.r3.s64 = 17768 + ryu::kWideSize;  // netpos: 32 bytes more (the wide send area)
//@game dll_ryukotsu sub_8BF113F0 34 3
	ctx.lr = HOD_HERE(0x8BF11430);
//@game dll_ryukotsu sub_8BF113F0 38 1
	ryu::NewObject(base, ctx.r3.u32);  // netpos: zero the wide area, drop an old object's ring
//@game dll_ryukotsu sub_8BF113F0 39 15
	ctx.lr = HOD_HERE(0x8BF1144C);
//@game dll_ryukotsu sub_8BF113F0 55 2
	ctx.r11.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_ryukotsu sub_8BF113F0 58 1
	ctx.r10.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_ryukotsu sub_8BF113F0 60 34
	ctx.lr = HOD_HERE(0x8BF11490);
//@game dll_ryukotsu sub_8BF113F0 95 2
	ctx.r10.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_ryukotsu sub_8BF113F0 98 30
}

// 8BF119F0 sender (host): builds the 12-byte record at +17712 exactly as stock. netpos: then copies it to the wide
// area with the NetPos of (+164, +168) behind it and points +17408 / +17412 there (20 bytes).
PORT_FUNC(sub_8BF119F0) {
//@game dll_ryukotsu sub_8BF119F0 1 48
	ctx.r11.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_ryukotsu sub_8BF119F0 50 119
	ryu::StageSend(base, ctx.r3.u32);  // netpos: stock record + NetPos in the wide area, sent from there
//@game dll_ryukotsu sub_8BF119F0 169 7
	ctx.lr = HOD_HERE(0x8BF11B24);
//@game dll_ryukotsu sub_8BF119F0 177 10
}

// 8BF11678 receive (vt+332; r5 payload, r6 len): queues the 12-byte record exactly as stock. netpos: for every
// record it queues, the side ring gets {stock bytes, the tail NetPos if len >= 20 and it belongs to the
// record}; the ring is then trimmed to the queue count (mirrors the overflow clear and the unported clears).
PORT_FUNC(sub_8BF11678) {
	REX_FUNC_PROLOGUE();
	u32 ea{};
	const u32 netpos_len = ctx.r6.u32;  // netpos: the message length (the stock code never reads it)
	bool netpos_pushed = false;  // netpos: a record was queued
//@game dll_ryukotsu sub_8BF11678 3 3
	ctx.lr = HOD_HERE(0x8BF11680);
//@game dll_ryukotsu sub_8BF11678 7 20
	ctx.lr = HOD_HERE(0x8BF116A4);
//@game dll_ryukotsu sub_8BF11678 28 169
	netpos_pushed = true;  // netpos
//@game dll_ryukotsu sub_8BF11678 197 10
	ctx.lr = HOD_HERE(0x8BF117F0);
//@game dll_ryukotsu sub_8BF11678 208 1
	netpos_pushed = true;  // netpos
//@game dll_ryukotsu sub_8BF11678 209 1
	ryu::Received(base, ctx.r31.u32, ctx.r30.u32, netpos_len, netpos_pushed);  // netpos: side ring (under 17740)
//@game dll_ryukotsu sub_8BF11678 210 3
	ctx.lr = HOD_HERE(0x8BF117F8);
//@game dll_ryukotsu sub_8BF11678 214 7
}

// 8BF11800 decoder (think): applies the front record exactly as stock. netpos: after the stock unpack of +164 /
// +168, the ring front's NetPos replaces it when the ring front holds the same 12 stock bytes; the ring front is
// popped with the record.
PORT_FUNC(sub_8BF11800) {
	REX_FUNC_PROLOGUE();
	PPCRegister temp{};
	u32 ea{};
	std::optional<ryu::Entry> netpos_front;  // netpos: the side ring entry of the front record
//@game dll_ryukotsu sub_8BF10000 3 3
	ctx.lr = HOD_HERE(0x8BF11808);
//@game dll_ryukotsu sub_8BF11800 8 61
	ctx.lr = HOD_HERE(0x8BF11874);
	__imp__RtlEnterCriticalSection(ctx, base);
	netpos_front = ryu::Front(base, ctx.r31.u32);  // netpos
//@game dll_ryukotsu sub_8BF11800 71 50
	ctx.lr = HOD_HERE(0x8BF118D0);
//@game dll_ryukotsu sub_8BF11800 122 9
	ctx.r11.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_ryukotsu sub_8BF11800 132 10
	ctx.r11.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_ryukotsu sub_8BF11800 143 16
	ctx.r9.s64 = HOD_HERE_HIGH(-1947205632);
//@game dll_ryukotsu sub_8BF11800 160 72
	ryu::Apply(base, ctx.r31.u32, ctx.r30.u32, netpos_front);  // netpos: the wide position over the stock unpack
//@game dll_ryukotsu sub_8BF11800 232 48
	ryu::Pop(base, ctx.r31.u32);  // netpos: the ring front goes with the record
//@game dll_ryukotsu sub_8BF11800 280 4
	ctx.lr = HOD_HERE(0x8BF119E8);
//@game dll_ryukotsu sub_8BF11800 285 7
}
