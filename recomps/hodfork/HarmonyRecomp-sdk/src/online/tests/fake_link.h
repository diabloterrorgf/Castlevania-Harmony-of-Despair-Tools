// OpenHoD online (F7): an in-memory fake link for the offline tests (no network).
#pragma once

#include <deque>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "../link/link.h"

namespace online_test {
using online::link::ConnId;
namespace link = online::link;

// ---- Fake network: links named "fake:N"; a dial reaches a listening link unless it is blocked. A link named
// "steam:<id>" is a Steam link (kind kSteam); GetInfo().remote is the other end's name, as the real links report. ----
class FakeLink;
struct FakeNet {
  std::map<std::string, FakeLink*> listeners;
  std::set<std::string> unreachable;  // addresses a dial never reaches
  ConnId next_conn = 100;
  struct End { FakeLink* link; ConnId conn; };
  std::map<ConnId, End> peer_of;  // conn -> the other end
  std::vector<std::string> calls;  // every address dialled, as the mesh named it ("steam:<id>+direct")

  // A slow way between two PCs: what the first sends the second (messages and closes) waits, in order, until Release().
  std::set<std::pair<std::string, std::string>> slow;
  struct Waiting { std::string from, to; std::function<void()> arrive; };
  std::deque<Waiting> waiting;
  void Arrive(const std::string& from, const std::string& to, std::function<void()> fn);
  bool Release(const std::string& from, const std::string& to);  // the oldest one arrives; false: none waits
  // An address whose game is gone and answers nothing: a dial waits there, and Answer() hands it to the game that listens now.
  std::set<std::string> silent;
  std::map<ConnId, End> dialled;  // the dials that wait (conn -> the dialler)
  std::map<ConnId, std::string> dialled_to;
  void Answer(const std::string& address);
  // `at` finds out that its links to `gone` are dead (no word from there for too long).
  void TimeOut(const std::string& at, const std::string& gone);
  std::map<std::string, FakeLink*> links;  // by address: the newest game there
  bool slow_handshake = false;    // a dial comes in at once, but is up on both ends only when shaking() is called
  std::function<void()> shaking;
};

class FakeLink final : public link::Link {
 public:
  friend struct FakeNet;
  FakeLink(FakeNet* net, std::string addr) : net_(net), addr_(std::move(addr)) { net_->links[addr_] = this; }
  link::Kind kind() const override { return link::KindOfRemote(addr_); }
  bool Listen(uint16_t, std::string* error) override {
    if (port_taken) {
      if (error) *error = "cannot listen on UDP port 1";
      return false;
    }
    net_->listeners[addr_] = this;
    return true;
  }
  uint16_t ListenPort() const override { return net_->listeners.count(addr_) ? 1 : 0; }
  ConnId Connect(const std::string& named, std::string*) override {
    net_->calls.push_back(named);
    const std::string address = named.substr(0, named.find("+direct"));
    ConnId mine = net_->next_conn++;
    if (net_->silent.count(address)) {
      net_->dialled[mine] = {this, 0};
      net_->dialled_to[mine] = address;
      open_.insert(mine);
      return mine;
    }
    auto it = net_->listeners.find(address);
    if (it == net_->listeners.end() || net_->unreachable.count(address)) {
      events_.push_back({link::Event::Type::kClosed, mine, 0, "unreachable"});
      return mine;
    }
    Open(mine, it->second);
    return mine;
  }
  bool Send(ConnId conn, link::Lane lane, const void* data, size_t size) override {
    if (on_send) on_send();
    if (!open_.count(conn)) return false;
    // Test switch: refuse the next N mesh app messages (kApp = 7) on the control lane, as a full send buffer would.
    if (refuse_app > 0 && lane == link::Lane::kControl && size && static_cast<const uint8_t*>(data)[0] == 7) {
      --refuse_app;
      return false;
    }
    auto it = net_->peer_of.find(conn);
    if (it == net_->peer_of.end()) return false;
    const auto* p = static_cast<const uint8_t*>(data);
    net_->Arrive(addr_, it->second.link->addr_,
                 [to = it->second, msg = link::Message{it->second.conn, lane, std::vector<uint8_t>(p, p + size)}] {
                   to.link->inbox_.push_back(msg);
                 });
    ++sent;
    if (lane == link::Lane::kGame) ++sent_game;
    return true;
  }
  void Close(ConnId conn, int, const char* why) override {
    if (!open_.erase(conn)) return;
    auto it = net_->peer_of.find(conn);
    if (it != net_->peer_of.end()) {
      FakeLink* other = it->second.link;
      ConnId oc = it->second.conn;
      // Reliable data already sent still arrives (linger), then the close.
      net_->Arrive(addr_, other->addr_, [other, oc, reason = std::string(why && *why ? why : "closed by peer")] {
        other->pending_close_.push_back({oc, reason});  // (as the real links: the other end reads the reason)
        other->open_.erase(oc);
      });
    }
    events_.push_back({link::Event::Type::kClosed, conn, 0, why ? why : ""});
  }
  void Poll(std::vector<link::Event>* events, std::vector<link::Message>* messages) override {
    events->insert(events->end(), events_.begin(), events_.end());
    events_.clear();
    messages->insert(messages->end(), inbox_.begin(), inbox_.end());
    inbox_.clear();
    for (auto& [c, reason] : pending_close_) events->push_back({link::Event::Type::kClosed, c, 0, reason});
    pending_close_.clear();
  }
  bool GetInfo(ConnId conn, link::Info* info) const override {
    info->connected = open_.count(conn) > 0;
    info->encrypted = true;
    info->ping_ms = no_ping.count(conn) ? -1 : 1;
    auto it = net_->peer_of.find(conn);
    info->remote = it != net_->peer_of.end() ? it->second.link->addr_ : std::string();
    return info->connected;
  }
  void Shutdown() override {
    std::vector<ConnId> all(open_.begin(), open_.end());
    for (ConnId c : all) Close(c, 0, "shutdown");
    net_->listeners.erase(addr_);
  }
  // Drop everything for a "crashed" process: the peers see a close.
  int refuse_app = 0;
  bool port_taken = false;  // Listen() fails
  std::set<ConnId> no_ping;  // links the library has no status of (it has closed them)
  std::function<void()> on_send;  // called before each send
  void Crash() { Shutdown(); events_.clear(); }
  int GetOpen() const { return static_cast<int>(open_.size()); }

  int sent = 0;
  int sent_game = 0;

 private:
  void Open(ConnId mine, FakeLink* to) {
    ConnId theirs = net_->next_conn++;
    net_->peer_of[mine] = {to, theirs};
    net_->peer_of[theirs] = {this, mine};
    open_.insert(mine);
    to->open_.insert(theirs);
    to->events_.push_back({link::Event::Type::kIncoming, theirs, 0, ""});
    if (net_->slow_handshake) {
      net_->shaking = [=, this] {
        to->events_.push_back({link::Event::Type::kConnected, theirs, 0, ""});
        events_.push_back({link::Event::Type::kConnected, mine, 0, ""});
      };
      return;
    }
    to->events_.push_back({link::Event::Type::kConnected, theirs, 0, ""});
    events_.push_back({link::Event::Type::kConnected, mine, 0, ""});
  }

  FakeNet* net_;
  std::string addr_;
  std::set<ConnId> open_;
  std::vector<link::Event> events_;
  std::vector<link::Message> inbox_;
  std::vector<std::pair<ConnId, std::string>> pending_close_;
};

inline void FakeNet::Arrive(const std::string& from, const std::string& to, std::function<void()> fn) {
  if (slow.count({from, to})) waiting.push_back({from, to, std::move(fn)});
  else fn();
}
inline bool FakeNet::Release(const std::string& from, const std::string& to) {
  for (auto it = waiting.begin(); it != waiting.end(); ++it) {
    if (it->from != from || it->to != to) continue;
    auto fn = std::move(it->arrive);
    waiting.erase(it);
    fn();
    return true;
  }
  return false;
}
inline void FakeNet::Answer(const std::string& address) {
  silent.erase(address);
  for (auto it = dialled.begin(); it != dialled.end();) {
    if (dialled_to[it->first] != address) {
      ++it;
      continue;
    }
    if (it->second.link->open_.count(it->first)) it->second.link->Open(it->first, listeners.at(address));  // (else given up)
    it = dialled.erase(it);
  }
}
inline void FakeNet::TimeOut(const std::string& at, const std::string& gone) {
  FakeLink* l = links.at(at);
  const std::set<ConnId> open = l->open_;
  for (ConnId c : open)
    if (auto p = peer_of.find(c); p != peer_of.end() && p->second.link->addr_ == gone) {
      l->open_.erase(c);
      l->events_.push_back({link::Event::Type::kClosed, c, 0, "timed out"});
    }
}

}  // namespace online_test
