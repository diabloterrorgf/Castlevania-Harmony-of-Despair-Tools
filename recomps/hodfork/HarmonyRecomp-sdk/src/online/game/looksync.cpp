// OpenHoD online: the looks of the lobby's members on the receive side (looksync.h).

#include "looksync.h"

#include <format>
#include <mutex>
#include <set>
#include <string>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>

#include "../../hod/chars/looks_game.h"
#include "../../hod/chars/looks_net.h"
#include "../../hod/net/char_tail.h"
#include "chsync.h"
#include "game.h"
#include "members.h"
#include "palsync_game.h"
#include "xnet.h"

namespace online::game::looksync {
namespace {

namespace lk = hod::chars::looks;
namespace ct = hod::net::chartail;

std::mutex g_mu;
std::set<std::string> g_said;  // log lines said once per start

bool FirstTime(const std::string& key) {
  std::lock_guard lock(g_mu);
  return g_said.size() < chsync::kMaxSaid && g_said.insert(key).second;
}

// This PC's member id when it is the host, else -1.
int HostHere() {
  members::Member host;
  if (!members::Host(&host) && !(members::Refresh() && members::Host(&host))) return -1;
  return host.local ? host.id : -1;
}

}  // namespace

void OnDispatch(uint32_t sender, uint32_t type, uint32_t data, uint32_t len) {
  if (type != 5 || !data || len < 2) return;
  const uint8_t* bytes = G<uint8_t>(data);
  if (!bytes) return;
  const uint32_t id = sender & 0xFF;
  const bool pick = bytes[0] == 0 && bytes[1] == 2;
  lk::Uuid look;
  const lk::Heard heard = lk::Receive(id, type, bytes, len, pick ? HostHere() : -1, &look);
  if (heard == lk::Heard::kMember) {  // (a custom palette whose colors aren't here is asked for: palsync.h)
    members::Member m;
    if (members::ById(static_cast<uint8_t>(id), &m) && m.vaddr && !m.local) palsync::Stated(m.vaddr, look);
  }
  if (heard != lk::Heard::kMember || look.IsNil()) return;
  lk::Uuid character;
  const int at = ct::Offset(type, bytes, len);  // (this PC's number: idsync mapped it)
  const bool known = at >= 0 && lk::CharacterUuid(ct::Read(bytes + at), &character);
  const auto list = lk::Installed();
  const lk::Look* l = list->Find(look);
  const char* how = !l && lk::IsCustom(look) ? "is a custom palette whose colors aren't here yet: shown in its color"
                    : !l ? "isn't installed here: shown in its color"
                    : !known || l->character != character ? "belongs to another character: shown in its color"
                                                          : "is installed here";
  if (!FirstTime(std::format("{}/{}/{}", id, hod::ids::Format(look), how))) return;
  ONLINE_LOG("looks: member {} wears the look {}{}, which {}", id, hod::ids::Format(look),
             l ? std::format(" \"{}\"", l->name) : std::string(), how);
}

void OnMemberLeft(uint8_t member_id) { lk::MemberLeft(member_id); }

void Arm() {
  lk::LobbyOver();
  lk::SetHostSelf(&HostHere);  // (the host's check tells its own pick from a guest's by it, looks_net.h)
  std::lock_guard lock(g_mu);
  g_said.clear();
}

void Disarm() {
  lk::SetHostSelf(nullptr);
  lk::LobbyOver();
}

}  // namespace online::game::looksync
