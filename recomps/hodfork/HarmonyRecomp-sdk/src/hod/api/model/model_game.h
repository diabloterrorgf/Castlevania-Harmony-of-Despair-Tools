// OpenHoD game API: the model in the running game (model.h over the runtime's guest memory).
//   Boot  (the mod host's OnTitleLaunch: the game is loaded, its main thread not started) the boot check: reads only,
//         logs "openhod: api model ok (n fields)" or which facts failed and the names they turn off. Never changes
//         the game, arms nothing.
//   Live  the checked model the API's reads go through (T-recomp-fork-api-core serves it at the drain point).
//   LiveFast  Live()'s names (its boot check's on/off) over FastGuestMem: for hot readers (the behaviour engine reads
//         hundreds of fields a frame; GuestMem asks the heap about every read). Shared by every hot reader.
#pragma once

#include <cstdint>

#include "../../platform/guarded.h"
#include "../../guestaddr.h"
#include "model.h"

namespace rex::kernel {
class TitleRuntime;
}

namespace hod::api::model {

// Guest memory without the heap question: one copy at the guest base under a fault guard. A range the title could never
// use (below 64 KiB, past 4 GiB, a page or more, the 0x7F000000..0x80000000 gap) is refused before any access; any
// other bad address (reserved, uncommitted) is refused by the guard, never a host fault. base: the guest base now (null:
// no runtime yet, every access refused). Unlike GuestMem it does not check page protection: a write to a read-only
// committed page is refused by the guard too (an access violation), never done.
class FastGuestMem final : public Mem {
 public:
  explicit FastGuestMem(uint8_t* (*base)()) : base_(base) {}
  bool Read(uint32_t addr, void* out, uint32_t n) const override {
    uint8_t* b = base_ ? base_() : nullptr;
    return b && Usable(addr, n) && platform::GuardedCopy(out, GuestAt(b, addr), n);
  }
  bool Write(uint32_t addr, const void* in, uint32_t n) const override {
    uint8_t* b = base_ ? base_() : nullptr;
    return b && Usable(addr, n) && platform::GuardedCopy(GuestAt(b, addr), in, n);
  }
  static bool Usable(uint32_t addr, uint32_t n) {
    const uint64_t end = uint64_t(addr) + n;
    return n && n <= 0x1000 && addr >= 0x10000u && end <= 0x100000000ull && !(end > 0x7F000000ull && addr < 0x80000000u);
  }

 private:
  uint8_t* (*base_)();
};

// build: the running build's id as fields.toml's builds name them ("tu2": title update 2; anything else turns off
// every row that does not list it).
void Boot(rex::kernel::TitleRuntime& title, const char* build);
const Model& Live();
// Live()'s on/off names over FastGuestMem (the guest base of the calling thread, else the memory view's); refreshed by
// Boot (before it every name is on, as in Live()).
const Model& LiveFast();
const Mem& FastMem();

}  // namespace hod::api::model
