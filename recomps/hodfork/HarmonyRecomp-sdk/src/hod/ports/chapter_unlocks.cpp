// openhod: any number of chapters online (chapter_unlocks.h).
#include "chapter_unlocks.h"

#include <atomic>
#include <map>
#include <mutex>

#include "port_common.h"
#include "../chars/current.h"
#include "../chars/looks_net.h"
#include "../net/char_tail.h"

#if defined(HOD_PORT_TEST)
#include <rex/ppc/recompiled_code.h>
#endif

extern "C" REX_FUNC(sub_82441518);  // the game's message send (type, data, len, dest)

namespace hod::chapters::online {
namespace {

using port::L32;
using port::L8;
using port::S32;
using port::S8;

constexpr uint32_t kStageMgrGlobal = 0x8291D9C8, kStagesBegin = 204, kStagesEnd = 208;  // (stagelist.h)
constexpr uint32_t kCleared = 14012;      // model +14012: cleared u8[32][2]
constexpr uint32_t kHardOpen = 14022;     // model +14022: chapter 6 cleared on Normal (gm+18142)

std::mutex g_mu;  // the member masks (the dispatch tap and the game thread)
std::map<uint8_t, Unlock> g_members;

std::atomic<uint64_t (*)(const Unlock&)> g_state{nullptr};

// The lobby table's pairs for the chapters above 32, by number (game thread only: the lobby code). None: no such chapter.
std::map<uint32_t, Open> g_pairs;
uint32_t g_table = 0;  // the lobby's table address they belong to (0: none yet)

// f(number) for every entry of the stage list.
template <typename F>
void EachStage(uint8_t* base, F&& f) {
  const uint32_t mgr = L32(base, kStageMgrGlobal);
  if (!mgr) return;
  const uint32_t begin = L32(base, mgr + kStagesBegin), end = L32(base, mgr + kStagesEnd);
  for (uint32_t at = begin; at < end; at += 4)
    if (const uint32_t entry = L32(base, at)) f(L32(base, entry));
}

// The number of the room's chapter (lobby +200, a place in the stage list); 1 as the game's senders say when it has none.
uint32_t RoomChapter(uint8_t* base) {
  const uint32_t lobby = L32(base, kGameState + kLobbyOff), mgr = L32(base, kStageMgrGlobal);
  if (!lobby || !mgr) return 1;
  const uint32_t row = L32(base, lobby + kRoomRow), begin = L32(base, mgr + kStagesBegin), end = L32(base, mgr + kStagesEnd);
  if (end < begin || row >= (end - begin) / 4) return 1;
  const uint32_t entry = L32(base, begin + 4 * row);
  return entry ? L32(base, entry) : 1;
}

}  // namespace

bool InStageList(uint8_t* base, uint32_t c) {
  bool there = false;
  EachStage(base, [&](uint32_t n) { there = there || n == c; });
  return there;
}

uint64_t Unlock::ToStock() const {
  uint32_t lo = 0, hi = 0;
  for (const auto& [c, open] : of) {
    if (c < 1 || c > kStock) continue;
    if (open.normal) lo |= 1u << (c - 1);
    if (open.hard) hi |= 1u << (c - 1);
  }
  return (uint64_t(hi) << 32) | lo;
}

Unlock Unlock::FromStock(uint64_t v) {
  Unlock u;
  for (uint32_t i = 0; i < kStock; ++i) {
    const Open open{((v >> i) & 1) != 0, ((v >> (32 + i)) & 1) != 0};
    if (open.normal || open.hard) u.of[i + 1] = open;
  }
  return u;
}

uint32_t MaskedLength(uint32_t type, const uint8_t* data, uint32_t len) {
  if (type != 5 || len < 2) return 0;
  const uint32_t op = (uint32_t(data[0]) << 8) | data[1];
  if (op == 0) return 14;
  if (op == 1 || op == 4) return 13;
  return 0;
}

Unlock Compute(uint8_t* base) {
  Unlock u;
  const bool hard_open = L8(base, kModel + kHardOpen) != 0;
  EachStage(base, [&](uint32_t c) {
    if (!c) return;
    if (c <= 6)
      u.of[c] = {L8(base, kModel + kCleared + (c - 1) * 2) != 0, L8(base, kModel + kCleared + (c - 1) * 2 + 1) != 0};
    else
      u.of[c] = {true, hard_open};
  });
  return u;
}

void SetStateUnlocks(uint64_t (*state)(const Unlock&)) { g_state.store(state, std::memory_order_release); }

void SetMember(uint8_t id, const Unlock& u) {
  std::lock_guard lock(g_mu);
  g_members[id] = u;
}

bool GetMember(uint8_t id, Unlock* out) {
  std::lock_guard lock(g_mu);
  auto it = g_members.find(id);
  if (it == g_members.end()) return false;
  *out = it->second;
  return true;
}

void ForgetMember(uint8_t id) {
  std::lock_guard lock(g_mu);
  g_members.erase(id);
}

void ClearMembers() {
  std::lock_guard lock(g_mu);
  g_members.clear();
}

uint8_t Pair(uint8_t* base, uint32_t table, uint32_t index, uint32_t which) {
  if (index < kStock) return L8(base, L32(base, table + index * 4) + which);
  if (!table || table != g_table) return 0;
  const auto it = g_pairs.find(index + 1);
  return it != g_pairs.end() && (which & 1 ? it->second.hard : it->second.normal) ? 1 : 0;
}

void SetPair(uint8_t* base, uint32_t table, uint32_t index, uint32_t which, uint8_t v) {
  if (index < kStock) return S8(base, L32(base, table + index * 4) + which, v);
  if (!table || table != g_table) return;
  const auto it = g_pairs.find(index + 1);
  if (it != g_pairs.end()) (which & 1 ? it->second.hard : it->second.normal) = v != 0;
}

void Fill(uint8_t* base, uint32_t lobby) {
  g_table = lobby + kTableOff;
  g_pairs.clear();
  const bool hard = L8(base, kModel + kHardOpen) != 0;
  EachStage(base, [&](uint32_t c) {
    if (c > kStock) g_pairs[c] = {true, hard};
  });
}

void Narrow(uint8_t* base, uint32_t lobby, uint32_t record) {
  Unlock u;
  if (!GetMember(L8(base, record), &u)) {
    const uint64_t v = (uint64_t(L32(base, record + kRecordMask)) << 32) | L32(base, record + kRecordMask + 4);
    u = Unlock::FromStock(v);
  }
  const uint32_t table = lobby + kTableOff;
  for (uint32_t i = 0; i < kStock; ++i) {
    const Open open = u.At(i + 1);
    if (!open.normal) SetPair(base, table, i, 0, 0);
    if (!open.hard) SetPair(base, table, i, 1, 0);
  }
  if (table != g_table) return;
  for (auto& [c, pair] : g_pairs) {
    const Open open = u.At(c);
    pair.normal = pair.normal && open.normal;
    pair.hard = pair.hard && open.hard;
  }
}

void Send(PPCContext& ctx, uint8_t* base) {
  namespace ct = hod::net::chartail;
  const uint32_t type = ctx.r3.u32, data = ctx.r4.u32, len = ctx.r5.u32;
  const uint8_t head[2] = {len >= 2 ? L8(base, data) : uint8_t(0), len >= 2 ? L8(base, data + 1) : uint8_t(0)};
  const bool start = type == 4 && len == ct::kStartStock;
  const bool masked = len != 0 && MaskedLength(type, head, len) == len;
  if (!start && !masked) return sub_82441518(ctx, base);
  uint8_t tail[ct::kTailBytes] = {};
  const uint32_t extra = start ? ct::kChapterBytes : ct::kTailBytes;
  if (start || len == 14) {  // (the chapter: both senders have it from the room's place in the stage list)
    const uint8_t n = L8(base, data + (start ? 4 : 13)) & uint8_t(~ct::kWireHard);
    ct::Write(tail, n < ct::kWireWhole ? n : RoomChapter(base));
  }
  if (masked) {
    auto* state = g_state.load(std::memory_order_acquire);
    ct::Write64(tail + ct::kChapterBytes, state ? state(Compute(base)) : 0);
    // (the wide id the sender's port kept for the packet's +2 byte; the byte itself when none)
    ct::Write(tail + ct::kHeadBytes, hod::chars::GetWideByte(base, data + ct::kIdOffset));
    // (and the look this PC wears: each of these messages states its sender)
    const hod::ids::Uuid look = hod::chars::looks::StateOwnLook(base);  // (a custom palette's colors go first: palsync)
    for (uint32_t i = 0; i < ct::kLookBytes; ++i) tail[ct::kHeadBytes + ct::kBytes + i] = look.b[i];
  }
  // A copy with the tail, on the guest stack below the caller's frame (back chain stored, 96 bytes kept clear for
  // the callee's own frame as the ABI wants), for the length of the send.
  const uint32_t old_sp = ctx.r1.u32;
  const uint32_t room = (len + extra + 96 + 15) & ~15u;
  ctx.r1.u64 = old_sp - room;
  S32(base, ctx.r1.u32, old_sp);
  const uint32_t copy = ctx.r1.u32 + 96;
  for (uint32_t i = 0; i < len; ++i) S8(base, copy + i, L8(base, data + i));
  for (uint32_t i = 0; i < extra; ++i) S8(base, copy + len + i, tail[i]);
  ctx.r4.u64 = copy;
  ctx.r5.u64 = len + extra;
  sub_82441518(ctx, base);
  ctx.r1.u64 = old_sp;
}

namespace {
uint32_t Whole(uint8_t* base, uint8_t byte, uint32_t at) {
  uint8_t whole[4];
  for (uint32_t i = 0; i < 4; ++i) whole[i] = L8(base, at + i);
  return hod::net::chartail::WholeOf(byte, whole);
}
}  // namespace

uint32_t ChapterOfStart(uint8_t* base, uint32_t msg) {
  return Whole(base, L8(base, msg + 4), msg + hod::net::chartail::kStartStock);
}
uint32_t ChapterOfRoom(uint8_t* base, uint32_t msg, uint32_t byte) { return Whole(base, uint8_t(byte), msg + 14); }

bool PutStockMask(uint32_t type, uint8_t* bytes, uint32_t len, const Unlock& ours) {
  const uint32_t stock = bytes ? MaskedLength(type, bytes, len) : 0;
  if (!stock || len < stock) return false;
  hod::net::chartail::Write64(bytes + kMsgMask, ours.ToStock());
  return true;
}

void ResetForTest() {
  ClearMembers();
  g_state.store(nullptr);
  g_pairs.clear();
  g_table = 0;
}

}  // namespace hod::chapters::online
