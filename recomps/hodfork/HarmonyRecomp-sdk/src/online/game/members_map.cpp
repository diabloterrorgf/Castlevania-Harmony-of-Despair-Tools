// OpenHoD online: R1 H3 member map, the cache and Build (members.h). No SDK headers.

#include <algorithm>
#include <mutex>

#include "identity.h"
#include "members.h"

namespace online::game::members {
namespace {

struct State {
  std::mutex mu;
  std::vector<Member> map;
  uint64_t session = 0;
  uint32_t rooms = 0;
};

State& S() {
  static State* s = new State();  // never destroyed: a game thread may still be in a hook at exit
  return *s;
}

template <typename Pred>
bool Find(Pred pred, Member* out) {
  std::lock_guard lock(S().mu);
  auto it = std::find_if(S().map.begin(), S().map.end(), pred);
  if (it == S().map.end()) return false;
  if (out) *out = *it;
  return true;
}

}  // namespace

std::vector<Member> Build(const std::vector<GameEntry>& game, const std::vector<mesh::Member>& mesh_members,
                          uint64_t own_xuid, int host_id) {
  std::vector<Member> out;
  for (const auto& g : game) {
    if (std::any_of(out.begin(), out.end(), [&](const Member& m) { return m.id == g.id; })) continue;
    Member m;
    m.id = g.id;
    m.xuid = g.xuid;
    m.slot = g.slot;
    m.local = own_xuid != 0 && g.xuid == own_xuid;
    m.host = host_id >= 0 && g.id == static_cast<uint8_t>(host_id);
    for (const auto& mm : mesh_members) {
      if (mm.vaddr != 0 && g.xuid != 0 && identity::XuidForPeer(mm.peer_id) == g.xuid) {
        m.vaddr = mm.vaddr;
        m.peer_id = mm.peer_id;
        break;
      }
    }
    out.push_back(m);
  }
  return out;
}

std::vector<Member> All() {
  std::lock_guard lock(S().mu);
  return S().map;
}

bool ById(uint8_t id, Member* out) {
  return Find([id](const Member& m) { return m.id == id; }, out);
}
bool ByVaddr(uint32_t vaddr, Member* out) {
  return vaddr != 0 && Find([vaddr](const Member& m) { return m.vaddr == vaddr; }, out);
}
bool Local(Member* out) {
  return Find([](const Member& m) { return m.local; }, out);
}
bool Host(Member* out) {
  return Find([](const Member& m) { return m.host; }, out);
}

bool Complete(uint8_t id) {
  std::lock_guard lock(S().mu);
  const auto& map = S().map;
  return std::any_of(map.begin(), map.end(), [id](const Member& m) { return m.id == id && m.vaddr != 0; }) &&
         std::any_of(map.begin(), map.end(), [](const Member& m) { return m.local; }) &&
         std::any_of(map.begin(), map.end(), [](const Member& m) { return m.host; });
}

bool Twice(uint8_t id) {
  std::lock_guard lock(S().mu);
  const auto& map = S().map;
  const auto it = std::find_if(map.begin(), map.end(), [id](const Member& m) { return m.id == id; });
  return it != map.end() && it->vaddr != 0 &&
         std::any_of(map.begin(), map.end(), [&](const Member& m) { return m.id != id && m.vaddr == it->vaddr; });
}

void Set(std::vector<Member> map) {
  std::lock_guard lock(S().mu);
  S().map = std::move(map);
}

void Forget(uint8_t id) {
  std::lock_guard lock(S().mu);
  std::erase_if(S().map, [id](const Member& m) { return m.id == id; });
}

void Clear() { Set({}); }

uint32_t Rooms() {
  std::lock_guard lock(S().mu);
  return S().rooms;
}

void OfSession(uint64_t id) {
  std::lock_guard lock(S().mu);
  if (S().session == id) return;
  S().session = id;
  ++S().rooms;
  S().map.clear();
}

}  // namespace online::game::members
