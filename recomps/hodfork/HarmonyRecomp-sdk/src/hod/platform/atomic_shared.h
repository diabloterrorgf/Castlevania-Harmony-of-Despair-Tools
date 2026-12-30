// openhod: a shared_ptr that one thread replaces while others take copies. std::atomic<std::shared_ptr<T>> where the
// C++ library has it (Microsoft's, GNU's); LLVM's (Android, Apple) does not, so there a lock held for one copy.
#pragma once

#include <atomic>
#include <memory>
#include <mutex>
#include <utility>

namespace hod::platform {

#if defined(__cpp_lib_atomic_shared_ptr)
template <class T>
using AtomicShared = std::atomic<std::shared_ptr<T>>;
#else
template <class T>
class AtomicShared {
 public:
  void store(std::shared_ptr<T> p, std::memory_order = std::memory_order_seq_cst) {
    std::lock_guard lock(mu_);
    p_.swap(p);  // (the old one goes after the lock is let go: p is the caller's)
  }
  std::shared_ptr<T> load(std::memory_order = std::memory_order_seq_cst) const {
    std::lock_guard lock(mu_);
    return p_;
  }

 private:
  mutable std::mutex mu_;
  std::shared_ptr<T> p_;
};
#endif

}  // namespace hod::platform
