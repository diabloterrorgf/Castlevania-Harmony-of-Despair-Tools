// openhod: R1 step 6, the prediction block on fork-to-fork player records (HoD Tools
// docs/research/R1_NETSYNC_DESIGN.md §10; row T-recomp-r1-prediction).
//
// Every player record (message types 0/1, built by the port of sub_8243F738 and parsed by the port of sub_82440108 in
// ports_player.cpp) ends with the history trail `u8 n | u32 time | n NetPos`. The fork caps n at 60 (the ring's size),
// so bit 7 of the count byte is never set by a fork build without this block. With the block, the sender sets bit 7
// and writes, right after the trail:
//
//   u32 tick   the sender's net time (netframe.h) in 100 us units when it built the record (wraps after ~5 days)
//   f32 vx     the sender's own player velocity, px per second (0 when it does not know one)
//   f32 vy
//
// big-endian like the rest of the record (12 bytes). The sender writes it only while every member of the session
// reports the "r1p" capability (the online module's RoomHas), so a build without it never sees bit 7.
//
// The online module fills the two slots below while R1 prediction is armed (online/game/pred_game.cpp); with no slot
// set the ports send and parse exactly as before (no bit 7, no block).
#pragma once

#include <atomic>
#include <cstdint>

namespace hod::net::pred {

inline constexpr uint8_t kTrailFlag = 0x80;   // bit 7 of the trail's count byte: a block follows the trail
inline constexpr uint8_t kTrailCount = 0x7F;  // the count itself
inline constexpr uint32_t kBlockSize = 12;

struct Block {
  uint32_t tick = 0;  // sender net time, 100 us units
  float vx = 0.f, vy = 0.f;
};

// The sender: for the local `player`, fill `out` (false: send no block). Game thread (the record send).
using SendFn = bool (*)(uint32_t player, Block* out);
// The receiver: a record from game `member` for the remote copy `player`, record type `type` (0 PAMA, 1 PAAT, 3 PASH,
// 2/4/5 raw), parsed (and, for PAMA, about to be queued with its position x, y). `block` is null when the record
// carried none. Called on the thread that parses records.
using RecvFn = void (*)(uint32_t member, uint32_t player, uint8_t type, const Block* block, float x, float y);

inline std::atomic<SendFn>& SendSlot() {
  static std::atomic<SendFn> slot{nullptr};
  return slot;
}
inline std::atomic<RecvFn>& RecvSlot() {
  static std::atomic<RecvFn> slot{nullptr};
  return slot;
}
inline void Set(SendFn send, RecvFn recv) {
  SendSlot().store(send, std::memory_order_release);
  RecvSlot().store(recv, std::memory_order_release);
}
inline bool MakeBlock(uint32_t player, Block* out) {
  const SendFn fn = SendSlot().load(std::memory_order_acquire);
  return fn != nullptr && fn(player, out);
}
inline void OnRecord(uint32_t member, uint32_t player, uint8_t type, const Block* block, float x, float y) {
  const RecvFn fn = RecvSlot().load(std::memory_order_acquire);
  if (fn != nullptr) fn(member, player, type, block, x, y);
}

// Big-endian wire form (plain bytes: the ports copy it to and from guest memory byte by byte).
inline void Store(const Block& b, uint8_t out[kBlockSize]) {
  uint32_t w[3] = {b.tick, 0, 0};
  static_assert(sizeof(float) == 4);
  __builtin_memcpy(&w[1], &b.vx, 4);
  __builtin_memcpy(&w[2], &b.vy, 4);
  for (int i = 0; i < 3; ++i)
    for (int k = 0; k < 4; ++k) out[4 * i + k] = static_cast<uint8_t>(w[i] >> (24 - 8 * k));
}
inline Block Load(const uint8_t in[kBlockSize]) {
  uint32_t w[3];
  for (int i = 0; i < 3; ++i)
    w[i] = (uint32_t{in[4 * i]} << 24) | (uint32_t{in[4 * i + 1]} << 16) | (uint32_t{in[4 * i + 2]} << 8) |
           uint32_t{in[4 * i + 3]};
  Block b;
  b.tick = w[0];
  __builtin_memcpy(&b.vx, &w[1], 4);
  __builtin_memcpy(&b.vy, &w[2], 4);
  return b;
}

}  // namespace hod::net::pred
