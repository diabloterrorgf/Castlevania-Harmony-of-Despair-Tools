// OpenHoD online: R1 H6, chosen game message types on the reliable lane (HoD Tools docs/research/R1_NETSYNC_DESIGN.md
// §8 H6; F7_ONLINE.md §10).
//
// Off until R1 calls SetTypes() (R1 sets {3, 9, 16} only once every member has it: side::AllHave). While on, the
// game's sends of those types (the net_send tap, sub_82441518(type, data, len, dest)) are taken from the game's own
// datagrams and go over the side channel's reliable lane instead, to the destination member or to every other
// member. The receiving PC (always ready, whatever its own SetTypes) queues them on the pump thread; the game thread
// hands them, once per stage frame (stage_update), to the game's own receive callback sub_82613B68(sender member id,
// type, data, len) through the guest-call helper, from a guest heap copy: the game's type handler and the R1 dispatch
// tap see them as if they came in as datagrams. A message whose sender has no game member id yet waits (at most
// kWaitFrames frames, then it is dropped and counted). One that arrives while no stage runs here is dropped (the
// game's own handlers drop these types outside a stage), and the queue is emptied at each stage start and end. R1's
// send tap runs first and sees these types too.
//
// Wire (side channel internal kind kKind, reliable lane): u8 type, then the game's payload bytes.
//
// Queue (pure, unit-tested by src/online/tests/test_reltypes.cpp) and Encode/Decode here; reltypes_game.cpp: the
// send and the injection (SDK, game calls).
#pragma once

#include <cstddef>
#include <cstdint>
#include <deque>
#include <functional>
#include <mutex>
#include <set>
#include <vector>

namespace online::game::reltypes {

constexpr uint8_t kKind = 3;          // the side channel kind
constexpr uint8_t kKindAnnotated = 4; // the same with R1's trailer (R1 step 2, guard.h): only while every member has it
constexpr int kWaitFrames = 120;      // frames a message may wait for its sender's member id
constexpr size_t kQueueBytes = 16 * 1024 * 1024;  // received messages waiting (a guard: a game that never takes them); beyond it new
                                                  // ones are dropped
constexpr size_t kPendingBytes = 128;  // what each counts beside its bytes
constexpr uint32_t kMaxLen = 1023;    // the game's header keeps the length in 10 bits

std::vector<uint8_t> Encode(uint8_t type, const uint8_t* data, size_t len);
bool Decode(const uint8_t* wire, size_t size, uint8_t* type, std::vector<uint8_t>* payload);
// kKindAnnotated wire: u8 type, u16 payload length (little-endian), the payload, then R1's trailer.
std::vector<uint8_t> EncodeAnnotated(uint8_t type, const uint8_t* data, size_t len,
                                     const std::vector<uint8_t>& trailer);
bool DecodeAnnotated(const uint8_t* wire, size_t size, uint8_t* type, std::vector<uint8_t>* payload,
                     std::vector<uint8_t>* trailer);

struct Pending {
  uint32_t from = 0;  // the sender's virtual address
  uint8_t type = 0;
  std::vector<uint8_t> payload;
  std::vector<uint8_t> trailer;  // R1 step 2 (kKindAnnotated); empty for kKind
  int waited = 0;     // frames waited for the sender's member id
};

class Queue {
 public:
  bool Push(Pending p);  // false (and counted) when full
  // The game thread, once per frame: hands each message whose sender `id_of` maps (true + the id) to `deliver`, in
  // arrival order per sender; keeps the others one frame longer, dropping those that waited kWaitFrames.
  void Drain(const std::function<bool(uint32_t from, uint8_t* id)>& id_of,
             const std::function<void(uint8_t id, const Pending&)>& deliver);
  void Clear();
  uint64_t Dropped() const;  // full queue or no member id in time
  size_t Size() const;

 private:
  mutable std::mutex mu_;
  static size_t Bytes(const Pending& p) { return kPendingBytes + p.payload.size() + p.trailer.size(); }
  std::deque<Pending> q_;
  size_t bytes_ = 0;   // of all in q_
  uint64_t dropped_ = 0;
};

// reltypes_game.cpp.
void SetTypes(const std::set<int>& types);  // empty: off
uint64_t Types();                           // the current set (bit per type)
// R1 step 2 (guard.h), game thread: Annotate gives a trailer for a sent message (empty: send it plain, kKind); Filter
// may rewrite a received message's payload from its trailer before the game sees it (only messages that came with a
// trailer). nullptr removes. R1 sets both only while every member has "r1" v2 (they can read kKindAnnotated).
using Annotate = std::function<std::vector<uint8_t>(uint8_t type, const uint8_t* payload, size_t len)>;
using Filter = std::function<void(uint32_t from, uint8_t type, std::vector<uint8_t>* payload,
                                  const std::vector<uint8_t>& trailer)>;
void SetAnnotate(Annotate fn);
void SetFilter(Filter fn);
bool On(int type);
// nettap's send tap: true when the message went on the reliable lane (the game's own send is then skipped).
bool OnGameSend(uint32_t type, uint32_t data, uint32_t len, uint32_t dest);
// startup.cpp, with nettap: the receive handler and the stage_update drain.
void Arm(bool title_update);
void Disarm();
struct Counts {
  uint64_t sent = 0, received = 0, delivered = 0, dropped = 0;
};
Counts GetCounts();

}  // namespace online::game::reltypes
