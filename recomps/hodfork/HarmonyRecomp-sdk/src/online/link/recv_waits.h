// OpenHoD online: counts, per connection, how long received game packets waited in the library until Poll() took them
// (Info::recv). Both backends use it: the message type and its clock are the same ISteamNetworkingSockets.
#pragma once

#include <steam/steamnetworkingtypes.h>

#include <map>
#include <mutex>

#include "link.h"

namespace online::link {

class RecvWaits {
 public:
  void Open(ConnId conn) {
    std::lock_guard lock(mu_);
    waits_[conn] = {};
  }
  void Close(ConnId conn) {
    std::lock_guard lock(mu_);
    waits_.erase(conn);
  }
  void Clear() {
    std::lock_guard lock(mu_);
    waits_.clear();
  }
  // `now`: the library's GetLocalTimestamp(), read right after the messages were taken. Connections that are not
  // open (the last packets of a closed one) are not counted.
  void Add(SteamNetworkingMessage_t* const* messages, int n, int64_t now) {
    std::lock_guard lock(mu_);
    for (int i = 0; i < n; ++i) {
      if (messages[i]->m_idxLane != static_cast<uint16>(Lane::kGame)) continue;
      if (auto it = waits_.find(messages[i]->m_conn); it != waits_.end())
        it->second.Add(now - messages[i]->m_usecTimeReceived);
    }
  }
  RecvWait Get(ConnId conn) const {
    std::lock_guard lock(mu_);
    auto it = waits_.find(conn);
    return it != waits_.end() ? it->second : RecvWait{};
  }

 private:
  mutable std::mutex mu_;
  std::map<ConnId, RecvWait> waits_;
};

}  // namespace online::link
