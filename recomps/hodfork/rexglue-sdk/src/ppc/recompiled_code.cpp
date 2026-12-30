#include <rex/ppc/recompiled_code.h>

#include <array>
#include <atomic>
#include <mutex>

namespace rex::ppc {

namespace {

struct Slot {
  std::atomic<u64> begin{0};
  std::atomic<u64> end{0};
  u32 count = 0;
};

/** One link of the range list. Links are never freed, so a signal handler may walk them. */
struct Block {
  std::array<Slot, 64> slots;
  std::atomic<Block*> next{nullptr};
};

Block g_first;
std::mutex g_mutex; /**< Guards every change of the list. */

/** Returns the registered slot of a range, or null. The caller holds g_mutex. */
Slot* FindSlot(u64 begin, u64 end) {
  for (Block* block = &g_first; block; block = block->next.load(std::memory_order_relaxed)) {
    for (Slot& slot : block->slots) {
      if (slot.count > 0 && slot.begin.load(std::memory_order_relaxed) == begin &&
          slot.end.load(std::memory_order_relaxed) == end) {
        return &slot;
      }
    }
  }
  return nullptr;
}

/** Returns a slot no range uses and grows the list when there is none. The caller holds g_mutex. */
Slot& FreeSlot() {
  Block* block = &g_first;
  while (true) {
    for (Slot& slot : block->slots) {
      if (slot.count == 0) {
        return slot;
      }
    }
    Block* next = block->next.load(std::memory_order_relaxed);
    if (!next) {
      next = new Block;
      block->next.store(next, std::memory_order_release);
    }
    block = next;
  }
}

u64 Begin(std::span<const u8> code) {
  return reinterpret_cast<u64>(code.data());
}

}  // namespace

void AddRecompiledCode(std::span<const u8> code) {
  if (code.empty()) {
    return;
  }
  const u64 begin = Begin(code);
  const u64 end = begin + code.size();
  std::lock_guard lock(g_mutex);
  if (Slot* slot = FindSlot(begin, end)) {
    ++slot->count;
    return;
  }
  Slot& slot = FreeSlot();
  slot.count = 1;
  slot.end.store(end, std::memory_order_release);
  slot.begin.store(begin, std::memory_order_release);
}

void RemoveRecompiledCode(std::span<const u8> code) {
  const u64 begin = Begin(code);
  std::lock_guard lock(g_mutex);
  if (Slot* slot = FindSlot(begin, begin + code.size()); slot && --slot->count == 0) {
    slot->begin.store(0, std::memory_order_release);
    slot->end.store(0, std::memory_order_release);
  }
}

bool IsRecompiledCode(u64 address) {
  for (const Block* block = &g_first; block; block = block->next.load(std::memory_order_acquire)) {
    for (const Slot& slot : block->slots) {
      const u64 begin = slot.begin.load(std::memory_order_acquire);
      // The begin is read again: the slot may have gone to another range between the two reads.
      if (begin != 0 && address >= begin && address < slot.end.load(std::memory_order_acquire) &&
          slot.begin.load(std::memory_order_acquire) == begin) {
        return true;
      }
    }
  }
  return false;
}

}  // namespace rex::ppc
