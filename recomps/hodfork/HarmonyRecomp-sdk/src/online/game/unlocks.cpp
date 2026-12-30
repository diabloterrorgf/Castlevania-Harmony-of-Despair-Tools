// OpenHoD online: what each member has open, on the receive side (unlocks.h).

#include "unlocks.h"

#include <atomic>
#include <format>
#include <mutex>
#include <set>
#include <string>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>

#include "../../hod/ports/chapter_unlocks.h"
#include "chsync.h"
#include "chsync_game.h"
#include "game.h"
#include "members.h"
#include "xnet.h"

namespace online::game::unlocks {
namespace {

namespace co = hod::chapters::online;

std::mutex g_mu;
std::set<std::string> g_noticed;  // log lines said once per start
std::atomic<bool> g_armed{false};
std::atomic<uint64_t> g_translated{0}, g_no_table{0}, g_dropped{0};

bool FirstTime(const std::string& key) {
  std::lock_guard lock(g_mu);
  return g_noticed.size() < chsync::kMaxSaid && g_noticed.insert(key).second;
}

}  // namespace

void OnDispatch(uint32_t sender, uint32_t type, uint32_t data, uint32_t len) {
  if (!data) return;
  uint8_t* bytes = G<uint8_t>(data);
  if (!bytes || !co::MaskedLength(type, bytes, len)) return;
  const uint8_t id = static_cast<uint8_t>(sender & 0xFF);
  members::Member m;
  const uint32_t vaddr = members::ById(id, &m) ? m.vaddr : 0;
  uint32_t missing = 0;
  const auto open = chsync::PeerOpen(vaddr, &missing);
  if (!open) {  // (chsync holds these messages until the table comes: a race only)
    g_no_table.fetch_add(1, std::memory_order_relaxed);
    if (FirstTime(std::format("notable/{}", id)))
      REXLOG_WARN("[online] chapters: member {}'s unlocks came without its chapter table: taken as the message has them", id);
    return;
  }
  co::SetMember(id, *open);
  co::PutStockMask(type, bytes, len, *open);
  g_translated.fetch_add(1, std::memory_order_relaxed);
  if (missing) g_dropped.fetch_add(missing, std::memory_order_relaxed);
}

void OnMemberLeft(uint8_t member_id) { co::ForgetMember(member_id); }

void Arm() {
  co::ClearMembers();
  g_armed.store(true);
  std::lock_guard lock(g_mu);
  g_noticed.clear();
}

void Disarm() {
  co::ClearMembers();
  if (!g_armed.exchange(false)) return;
  ONLINE_LOG("chapter unlocks: {} member masks translated ({} chapters not installed here dropped), {} without the "
             "chapter table",
             g_translated.exchange(0), g_dropped.exchange(0), g_no_table.exchange(0));
}

}  // namespace online::game::unlocks
