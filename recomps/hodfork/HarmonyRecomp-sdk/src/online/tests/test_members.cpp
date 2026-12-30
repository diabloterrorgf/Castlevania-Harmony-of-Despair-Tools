// OpenHoD online: R1 H3 member map, Build and the cache (members.h). Run by src/online/tests/run_tests.cmd.
#include <cstdio>

#include "../game/identity.h"
#include "../game/members.h"

using namespace online;
using namespace online::game;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static mesh::Member MeshMember(uint64_t peer, uint32_t vaddr) {
  mesh::Member m;
  m.peer_id = peer;
  m.vaddr = vaddr;
  m.online = true;
  return m;
}

int main() {
  const uint64_t peer_a = 0x1111, peer_b = 0x2222;
  const uint64_t xa = identity::XuidForPeer(peer_a), xb = identity::XuidForPeer(peer_b);
  const std::vector<mesh::Member> mesh_members = {MeshMember(peer_a, 0x0A000001), MeshMember(peer_b, 0x0A000002)};

  // Build: XUID -> mesh member, local and host flags, unknown XUIDs kept without a mesh member, duplicate ids once.
  {
    const auto map = members::Build({{3, xa}, {5, xb}, {7, 0x0009ABCDEF000001ull}, {3, xb}}, mesh_members, xb, 3);
    CHECK(map.size() == 3);
    CHECK(map[0].id == 3 && map[0].vaddr == 0x0A000001 && map[0].peer_id == peer_a && map[0].host && !map[0].local);
    CHECK(map[1].id == 5 && map[1].vaddr == 0x0A000002 && map[1].peer_id == peer_b && map[1].local && !map[1].host);
    CHECK(map[2].id == 7 && map[2].vaddr == 0 && map[2].peer_id == 0 && !map[2].local && !map[2].host);
    CHECK(map[0].slot == -1 && map[1].slot == -1);  // (no slot given: none)
  }
  {
    // The player slot comes through from the game entry (Refresh reads it from the character manager).
    const auto map = members::Build({{3, xa, 1}, {5, xb, 0}, {7, 0x0009ABCDEF000001ull, -1}}, mesh_members, xb, 3);
    CHECK(map.size() == 3 && map[0].slot == 1 && map[1].slot == 0 && map[2].slot == -1);
  }
  // Another room: nothing of the last one's map stays (its ids are given again); the same room's stays.
  {
    members::OfSession(7);
    members::Set(members::Build({{32, xa}, {33, xb}}, mesh_members, xb, 32));
    const uint32_t rooms = members::Rooms();
    members::OfSession(7);
    CHECK(members::Complete(33) && members::Rooms() == rooms);
    members::OfSession(0);
    CHECK(members::All().empty() && !members::Complete(33) && members::Rooms() == rooms + 1);
    members::Set(members::Build({{32, xa}, {33, xb}}, mesh_members, xb, 32));
    members::OfSession(8);
    CHECK(members::All().empty());
  }
  // No host (-1) marks nobody, even member id 0; no own XUID marks nobody local.
  {
    const auto map = members::Build({{0, xa}}, mesh_members, 0, -1);
    CHECK(map.size() == 1 && !map[0].host && !map[0].local);
  }
  // A mesh member with vaddr 0 is never matched; XUID 0 never matches.
  {
    const auto map = members::Build({{1, xa}, {2, 0}}, {MeshMember(peer_a, 0)}, 0, -1);
    CHECK(map.size() == 2 && map[0].vaddr == 0 && map[1].vaddr == 0);
  }
  // Complete: an entry without a mesh member, or a map without a local or host member, is not complete.
  {
    members::Set(members::Build({{3, xa}, {7, 0x0009ABCDEF000001ull}}, mesh_members, xa, 3));
    CHECK(members::Complete(3) && !members::Complete(7));
    members::Set(members::Build({{3, xa}}, mesh_members, 0, 3));
    CHECK(!members::Complete(3));  // (no local member)
    members::Set(members::Build({{3, xa}}, mesh_members, xa, -1));
    CHECK(!members::Complete(3));  // (no host member)
  }
  // A player whose game crashed is back under a new id before the old entry goes.
  {
    members::Set(members::Build({{32, xa}, {33, xb}, {34, xb}, {35, 0}, {36, 0}}, mesh_members, xa, 32));
    CHECK(members::Twice(33) && members::Twice(34) && !members::Twice(32) && !members::Twice(35) && !members::Twice(40));
    members::Forget(33);
    CHECK(!members::Twice(34));
  }
  // The cache.
  {
    members::Set(members::Build({{3, xa}, {5, xb}}, mesh_members, xb, 3));
    members::Member m;
    CHECK(members::ById(3, &m) && m.peer_id == peer_a);
    CHECK(members::ById(5, nullptr) && !members::ById(4, &m));
    CHECK(members::ByVaddr(0x0A000002, &m) && m.id == 5);
    CHECK(!members::ByVaddr(0, &m));
    CHECK(members::Local(&m) && m.id == 5);
    CHECK(members::Host(&m) && m.id == 3);
    CHECK(members::Complete(3) && members::Complete(5) && !members::Complete(4));
    members::Forget(3);
    CHECK(!members::ById(3, &m) && !members::Host(&m) && members::All().size() == 1);
    members::Clear();
    CHECK(members::All().empty() && !members::Local(&m));
  }

  std::printf(g_failures ? "test_members: %d failure(s)\n" : "test_members: all passed\n", g_failures);
  return g_failures ? 1 : 0;
}
