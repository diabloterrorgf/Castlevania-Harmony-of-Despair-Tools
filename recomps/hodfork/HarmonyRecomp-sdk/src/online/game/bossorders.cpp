// OpenHoD online: which boss an order is for (bossorders.h).
#include "bossorders.h"

#include <atomic>

#include "hostctx.h"

namespace online::game::bossorders {
namespace {

constexpr uint32_t kMark = 0x4F48424Fu;                    // "OHBO"
constexpr uint32_t kControllerHandler = 0x8225DFA0u;       // (8225D180: Dracula's controller, type 10)
constexpr uint32_t kStandinHandler = 0x822546D8u;          // (822510C8: hands the payload to the module's entry 83)
std::atomic<bool> g_on{false};

void Put32(uint8_t* p, uint32_t v) { p[0] = uint8_t(v >> 24), p[1] = uint8_t(v >> 16), p[2] = uint8_t(v >> 8), p[3] = uint8_t(v); }
uint32_t Get32(const uint8_t* p) { return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3]; }

}  // namespace

void WriteTail(const Tag& tag, uint8_t* out) {
  Put32(out, kMark);
  Put32(out + 4, tag.vtable);
  Put32(out + 8, uint32_t(tag.net_id) << 16 | uint16_t(~tag.net_id));
}

bool ReadTail(const uint8_t* payload, uint32_t len, Tag* out) {
  if (!payload || len < kTailBytes) return false;
  const uint8_t* p = payload + len - kTailBytes;
  const uint32_t id = Get32(p + 8);
  if (Get32(p) != kMark || uint16_t(id >> 16) != uint16_t(~id)) return false;
  out->vtable = Get32(p + 4);
  out->net_id = uint16_t(id >> 16);
  return true;
}

uint32_t ListensTo(uint32_t vtable, uint32_t standin_type) {
  if (vtable == hostctx::kStandin) return standin_type == 10 ? 10 : 0;
  switch (hostctx::DraculaForm(vtable)) {
    case 0: return 13;  // DRA3
    case 1: return 12;  // x1dr01
    case 2: return 11;  // fighter
    default: break;
  }
  return hostctx::IsBoss(vtable) || vtable == hostctx::kDraculaController ? 10 : 0;
}

uint32_t HandlerOf(uint32_t vtable) {
  if (vtable == hostctx::kStandin) return kStandinHandler;
  if (vtable == hostctx::kDraculaController) return kControllerHandler;
  for (const auto& b : hostctx::kBosses)
    if (b.vtable == vtable) return b.handler;
  return 0;
}

const Boss* Sender(uint32_t acting, const std::vector<Boss>& bosses, const uint8_t* payload, uint32_t len) {
  if (acting)
    for (const Boss& b : bosses)
      if (b.obj == acting) return &b;
  if (bosses.size() == 1) return &bosses[0];
  const Boss* only = nullptr;
  for (const Boss& b : bosses) {
    if (!hostctx::UncountedCommand(b.vtable, [&](uint32_t off, uint8_t* out) { return payload && off < len && (*out = payload[off], true); })) continue;
    if (only) return nullptr;
    only = &b;
  }
  return only;
}

const Boss* Receiver(const Tag& tag, const std::vector<Boss>& bosses) {
  for (const Boss& b : bosses)
    if (b.vtable == tag.vtable && b.net_id == tag.net_id) return &b;
  return nullptr;
}

uint32_t& Sending() {
  thread_local uint32_t t = 0;
  return t;
}
Route& Incoming() {
  thread_local Route t;
  return t;
}

bool On() { return g_on.load(std::memory_order_relaxed); }
void SetOn(bool on) { g_on.store(on, std::memory_order_relaxed); }

}  // namespace online::game::bossorders
