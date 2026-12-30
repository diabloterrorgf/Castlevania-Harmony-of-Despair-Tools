// OpenHoD online: R1 H3, the game's member map (HoD Tools docs/research/R1_NETSYNC_DESIGN.md §8 H3, F7_ONLINE.md
// §10): the game's small member id <-> its XUID <-> the mesh member (virtual address, peer id), which member is this
// PC's and which is the host.
//
// Where the game keeps them (RE in F7_ONLINE.md): the session object at 0x829034E0 holds a member container at +32
// (0 when there is no session) and this PC's XUID at +88 (a u64). Container vt+52() = member count, vt+56(i) = member
// by index, vt+124(id) = member by id (unused here); member vt+0() = its XUID (u64), member vt+120() = its member id,
// member vt+40() != 0 = it is the session's host (as sub_82441F48 tests it; game run 2026-12-12 17:12 showed the
// earlier key [gm+4] = the active user's member, i.e. this PC's own: sub_82441B00 is the LOCAL member id).
// All are game code reached by virtual calls, so Refresh() calls them through
// the SDK's host-to-guest call (rex::ppc::HostToGuestCall) and must run on a guest thread (a hook, the game thread).
// Everything else reads the cached map and runs on any thread.
//
// A game XUID maps to a mesh member by identity::XuidForPeer(peer id) (the XUIDs the fork gives the game).
// The player slot (R1 H3's third column, RE 2026-12-12 on title update 2): the stage loader (82479998) makes one
// player per session member, member i of the container through 8247B9D0 -> 8245C990(character, slot i), which puts
// the player's handle in the character manager's slot array: manager = [0x8291D968], handles = [manager+20], slot s
// = [handles + 4s] (s < 6). A handle resolves as 8245CD58 does: entry = [[0x8291D9F0]+172] + ((handle << 4) &
// 0xFFFF0), [entry] == handle, player = [entry+4]; the player's member id is at +2360 (+2352: 1 local, 2 remote).
// Players exist only in a stage (from the stage load on), so the slot is -1 outside one; Refresh reads it each time.
//
// members_map.cpp (the map, no SDK headers: unit-tested by src/online/tests/test_members.cpp) and members_guest.cpp
// (Refresh, the guest calls).

#pragma once

#include <cstdint>
#include <vector>

#include "../mesh/mesh.h"

namespace online::game::members {

struct Member {
  uint8_t id = 0;         // the game's member id (the byte its member table and net messages use)
  uint64_t xuid = 0;      // as the game holds it
  uint32_t vaddr = 0;     // the mesh member's virtual address; 0 when no mesh member has this XUID
  uint64_t peer_id = 0;   // the mesh member's peer id (Steam id or IP-mode id); 0 as vaddr
  bool local = false;     // this PC's member
  bool host = false;      // the session's host
  int slot = -1;          // the player slot of this member's player in the stage (0-5); -1 when it has none
};

// One member as the game listed it.
struct GameEntry {
  uint8_t id = 0;
  uint64_t xuid = 0;
  int slot = -1;
};

// The map from what the game lists, the mesh members, this PC's XUID and the host's member id (-1: none). Pure.
std::vector<Member> Build(const std::vector<GameEntry>& game, const std::vector<mesh::Member>& mesh_members,
                          uint64_t own_xuid, int host_id);

// The cached map (any thread).
std::vector<Member> All();
bool ById(uint8_t id, Member* out);
bool ByVaddr(uint32_t vaddr, Member* out);
bool Local(Member* out);
bool Host(Member* out);
// True when the map has this id with a mesh member, and has a local and a host member: otherwise the hooks refresh.
bool Complete(uint8_t id);
// The mesh member with this id is in the map under another id too: a player whose game crashed is back in the room before the
// game dropped the entry of the old one. That entry's leave must not touch what the new game told us, which is kept by
// the mesh member's address. (What the old game owned in a stage does go to the host: the new one knows nothing of it.)
bool Twice(uint8_t id);
// Replaces the cache (Refresh, tests).
void Set(std::vector<Member> map);
// A member the game said has left (nettap's leave hook, after R1's leave callback ran).
void Forget(uint8_t id);
// Online stopped.
void Clear();
// This PC's session (the room) is `id` now, 0 for none (sessions.cpp: XSessionCreate and -Delete): another one than before
// drops the map. The next room's members get the same ids again from 32 up, and not every way out of a room tells of the
// others' leave (82479758 takes the game's callback out first): an old entry would pass for whoever has its id now.
void OfSession(uint64_t id);
// How often OfSession dropped the map: another number is another room.
uint32_t Rooms();

// Reads the game's member list again (guest calls). Guest thread only: false (cache unchanged) on any other thread,
// and false with an empty cache when the game has no session.
bool Refresh();

}  // namespace online::game::members
