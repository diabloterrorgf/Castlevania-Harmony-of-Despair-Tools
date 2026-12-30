// OpenHoD: characters of other players that this PC hasn't got (notinstalled.h).
#include "notinstalled.h"

#include <atomic>
#include <map>
#include <mutex>
#include <utility>
#include <vector>

#include "../behaviour/proxy/hodproxy/charhost_tmpl.h"
#include "current.h"

namespace hod::chars::notinstalled {
namespace {

std::mutex g_mu;
std::map<Uuid, uint32_t> g_ordinal;  // (never erased: a number means one character for the whole run)
std::vector<Uuid> g_others;          // by ordinal
std::map<uint32_t, uint32_t> g_stage;  // by member: the character it is shown as
std::atomic<bool> g_any{false};

const charhost::Template* TemplateOfId(uint32_t id) {
  for (int i = 0; i < charhost::kNumTemplates; ++i)
    if (uint32_t(charhost::kTemplates[i].base_id) == id) return &charhost::kTemplates[i];
  return nullptr;
}

}  // namespace

uint32_t NumberFor(const Uuid& u) {
  std::lock_guard lock(g_mu);
  const auto [it, fresh] = g_ordinal.emplace(u, uint32_t(g_others.size()));
  if (fresh) g_others.push_back(u);
  SetShownAsRule(&ShownAs);
  g_any.store(true, std::memory_order_release);
  return StandInIdAt(it->second);
}

bool UuidOf(uint32_t number, Uuid* out) {
  if (!g_any.load(std::memory_order_acquire) || !IsStandInId(number)) return false;
  const uint32_t n = StandInOrdinal(number);
  std::lock_guard lock(g_mu);
  if (n >= g_others.size()) return false;
  *out = g_others[n];
  return true;
}

uint32_t ShownAs(uint8_t*, uint32_t number) {
  Uuid u;
  return UuidOf(number, &u) ? kAxeArmor : 0;
}

uint32_t TemplateId(const std::string& name) {
  const charhost::Template* t = charhost::template_named(name.c_str());
  return t ? uint32_t(t->base_id) : 0;
}

void StageBegin() {
  std::lock_guard lock(g_mu);
  g_stage.clear();
}

void StageMember(uint8_t* base, uint32_t member, uint32_t character) {
  const uint32_t id = ShownAs(base, character);
  std::lock_guard lock(g_mu);
  if (id) g_stage[member & 0xFF] = id;
  else g_stage.erase(member & 0xFF);
}

uint32_t StageShownAs(uint32_t member) {
  if (!g_any.load(std::memory_order_acquire)) return 0;
  std::lock_guard lock(g_mu);
  const auto it = g_stage.find(member & 0xFF);
  return it == g_stage.end() ? 0 : it->second;
}

uint32_t FitState(uint32_t shown_as, uint32_t state, bool in_air, uint32_t* arg) {
  const charhost::Template* t = TemplateOfId(shown_as);
  if (!t || charhost::own_state(*t, int(state))) return state;
  *arg = 0;
  return uint32_t(in_air ? t->fall : t->idle);
}

}  // namespace hod::chars::notinstalled
