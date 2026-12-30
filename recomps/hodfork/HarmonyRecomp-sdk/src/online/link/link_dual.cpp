// OpenHoD online (F7.4): one Link over a Steam link and a GNS (direct IP) link, so a Steam host that allows IP
// joiners serves both kinds of player in one game (docs/research/F7_ONLINE.md §4 "Steam host + IP joiners").
//
// Connection ids are our own (1, 2, ...), mapped to (backend, backend id), so the two backends' handles never clash.
// Connect() picks the backend by address: "steam:<id>" or a plain decimal SteamID64 -> Steam, anything else -> IP.
// GetInfo().remote keeps the backend's own text ("steam:<id>" or "ip:port"), which the mesh reads as the kind.

#include <cctype>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

#include "link.h"

namespace online::link {
namespace {

class DualLink final : public Link {
 public:
  DualLink(std::unique_ptr<Link> steam, std::unique_ptr<Link> ip) : steam_(std::move(steam)), ip_(std::move(ip)) {}
  ~DualLink() override { Shutdown(); }

  Kind kind() const override { return Kind::kSteam; }

  // Steam: virtual port 0 always. IP: `port`, only when an IP link was given (a Steam host with IP joiners).
  bool Listen(uint16_t port, std::string* error) override {
    if (!steam_->Listen(0, error)) return false;
    if (ip_ && !ip_->Listen(port, error)) return false;
    return true;
  }

  uint16_t ListenPort() const override { return ip_ ? ip_->ListenPort() : 0; }

  ConnId Connect(const std::string& address, std::string* error) override {
    Link* backend = IsSteamAddress(address) ? steam_.get() : ip_.get();
    if (!backend) {
      if (error) *error = "this player is in Steam mode and does not connect by IP: " + address;
      return kNoConn;
    }
    ConnId inner = backend->Connect(address, error);
    if (inner == kNoConn) return kNoConn;
    std::lock_guard lock(mu_);
    return MapLocked(backend == steam_.get() ? 0 : 1, inner);
  }

  bool Send(ConnId conn, Lane lane, const void* data, size_t size) override {
    Link* backend;
    ConnId inner;
    if (!Resolve(conn, &backend, &inner)) return false;
    return backend->Send(inner, lane, data, size);
  }

  void Close(ConnId conn, int reason, const char* why) override {
    Link* backend;
    ConnId inner;
    if (!Resolve(conn, &backend, &inner)) return;
    backend->Close(inner, reason, why);
    std::lock_guard lock(mu_);
    Forget(conn);
  }

  void Poll(std::vector<Event>* events, std::vector<Message>* messages) override {
    PollOne(0, steam_.get(), events, messages);
    if (ip_) PollOne(1, ip_.get(), events, messages);
  }

  bool GetInfo(ConnId conn, Info* info) const override {
    Link* backend;
    ConnId inner;
    if (!Resolve(conn, &backend, &inner)) return false;
    return backend->GetInfo(inner, info);
  }

  void Shutdown() override {
    if (steam_) steam_->Shutdown();
    if (ip_) ip_->Shutdown();
    std::lock_guard lock(mu_);
    outer_.clear();
    inner_[0].clear();
    inner_[1].clear();
  }

 private:
  static bool IsSteamAddress(const std::string& a) {
    if (a.rfind("steam:", 0) == 0) return true;
    if (a.empty()) return false;
    for (char c : a)
      if (!std::isdigit(static_cast<unsigned char>(c))) return false;
    return true;
  }

  // mu_ held.
  ConnId MapLocked(int b, ConnId inner) {
    auto it = inner_[b].find(inner);
    if (it != inner_[b].end()) return it->second;
    ConnId outer = next_++;
    if (next_ == kNoConn) next_ = 1;
    outer_[outer] = {b, inner};
    inner_[b][inner] = outer;
    return outer;
  }

  // mu_ held.
  void Forget(ConnId outer) {
    auto it = outer_.find(outer);
    if (it == outer_.end()) return;
    inner_[it->second.first].erase(it->second.second);
    outer_.erase(it);
  }

  bool Resolve(ConnId outer, Link** backend, ConnId* inner) const {
    std::lock_guard lock(mu_);
    auto it = outer_.find(outer);
    if (it == outer_.end()) return false;
    *backend = it->second.first == 0 ? steam_.get() : ip_.get();
    *inner = it->second.second;
    return *backend != nullptr;
  }

  void PollOne(int b, Link* backend, std::vector<Event>* events, std::vector<Message>* messages) {
    std::vector<Event> ev;
    std::vector<Message> msg;
    backend->Poll(&ev, &msg);
    std::lock_guard lock(mu_);
    std::vector<ConnId> closed_now;
    for (auto& e : ev) {
      const bool closed = e.type == Event::Type::kClosed;
      auto known = inner_[b].find(e.conn);
      if (closed && known == inner_[b].end()) continue;  // never seen by the mesh
      ConnId outer = known != inner_[b].end() ? known->second : MapLocked(b, e.conn);
      e.conn = outer;
      events->push_back(std::move(e));
      if (closed) closed_now.push_back(outer);
    }
    for (auto& m : msg) {
      auto known = inner_[b].find(m.conn);
      if (known == inner_[b].end()) continue;
      m.conn = known->second;
      messages->push_back(std::move(m));
    }
    // Mapped messages of this poll are out; a closed connection's id is forgotten now (the backend closed it).
    for (ConnId c : closed_now) Forget(c);
  }

  std::unique_ptr<Link> steam_;
  std::unique_ptr<Link> ip_;  // null: Steam only
  mutable std::mutex mu_;
  ConnId next_ = 1;
  std::map<ConnId, std::pair<int, ConnId>> outer_;
  std::map<ConnId, ConnId> inner_[2];
};

}  // namespace

std::unique_ptr<Link> CreateDualLink(std::unique_ptr<Link> steam, std::unique_ptr<Link> ip) {
  if (!steam) return nullptr;
  return std::make_unique<DualLink>(std::move(steam), std::move(ip));
}

}  // namespace online::link
