// OpenHoD online (F7.2): session advertisements and QoS data between the members (docs/research/F7_ONLINE.md §7 in
// the HoD Tools repo).
//
// Takes the place of HarmonyRecomp's LAN lobby service (src/netplay/lobby.cpp, Wrexxial and contributors,
// BSD-3-Clause; notice in OPENHOD.md; its advertisement format is kept). There is no broadcast and no request per
// search: every member pushes its own advertisements and QoS listen data to all other members over the vnet lobby
// channel whenever they change and whenever the roster changes. A search or a QoS lookup is then answered from what
// the members pushed; it waits (up to its timeout) only for a member it has not heard from yet, which happens right
// after a join. Build and DLC checks are the mesh's admission, so every member is a match.
//
// No SDK headers: unit-tested natively (src/online/tests/test_lobby.cpp).

#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace online::game::lobby {

struct Context {
  uint32_t id = 0;
  uint32_t value = 0;
};

// A session property as the game set it: id (type in the top nibble) and the raw big-endian value bytes (strings
// and binary: the payload itself).
struct Property {
  uint32_t id = 0;
  std::vector<uint8_t> value;
};

// What a member advertises for one session it hosts.
struct SessionAd {
  uint64_t id = 0;  // XNKID read as a big-endian u64
  uint8_t key[16] = {};
  uint32_t flags = 0;
  uint32_t max_public = 0;
  uint32_t max_private = 0;
  uint32_t filled_public = 0;
  uint32_t filled_private = 0;
  uint32_t state = 0;  // XSESSION_STATE
  std::string host_name;
  std::vector<Context> contexts;
  std::vector<Property> properties;  // all of them (Quick Search skips results without them: Dojutsu item 7)
};

// A session found by Search(): the advertisement and the virtual address of the member that hosts it.
struct Found {
  SessionAd ad;
  uint32_t host = 0;
  int rtt_ms = -1;  // the link's ping, -1 when unknown
};

struct QosResult {
  bool contacted = false;
  bool enabled = false;
  uint32_t rtt_ms = 0;
  std::vector<uint8_t> data;
};

// Registers the lobby channel and the roster hook on vnet. Call after vnet::Start; Stop before vnet::Stop.
void Start();
void Stop();

void Advertise(const SessionAd& ad);  // insert or replace by ad.id
void Withdraw(uint64_t session_id);

// XNetQosListen state for a session we host. `data` == nullptr keeps the current data.
void SetQosListen(uint64_t session_id, std::optional<bool> enabled, const std::vector<uint8_t>* data);
void ReleaseQosListen(uint64_t session_id);

// The sessions other members advertise (never our own). With `session_id`, only that one. Waits up to `timeout_ms`
// for members not heard from yet.
std::vector<Found> Search(int timeout_ms, std::optional<uint64_t> session_id = std::nullopt);

// QoS of the member at `vaddr` for `session_id`: contacted when it listens for that session (as XNet answers only
// then). Waits up to `timeout_ms` when the member was not heard from yet; a non-member is answered at once.
QosResult Qos(uint32_t vaddr, uint64_t session_id, int timeout_ms);

// Called (any thread) for a room list that was dropped as malformed or out of range; for the log.
void SetBadHandler(void (*fn)(uint32_t from, size_t size));

// Wire format, for tests.
std::vector<uint8_t> EncodeAdForTest(const SessionAd& ad);
bool DecodeAdForTest(const std::vector<uint8_t>& data, SessionAd* ad);

}  // namespace online::game::lobby
