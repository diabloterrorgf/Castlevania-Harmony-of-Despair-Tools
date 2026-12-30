// OpenHoD online: the room server in memory, for the tests (OPENHOD_ROOM_CODE_INTERFACE.md §4). One room, no limits but those a
// test sets. The real one: tools/roomserver in the HoD Tools repo.
#pragma once

#include <algorithm>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "../../hod/ids/json_min.h"
#include "../room/client.h"

namespace online_test {
namespace room = online::room;

class FakeServer {
 public:
  struct Line {  // one WebSocket
    std::vector<room::SocketEvent> to_game;
    int member = 0;
    bool up = true;
  };
  struct Member {
    std::shared_ptr<Line> line;
    std::string resume;
    bool admitted = false, gone = false;
  };

  std::string number = "K7QM4X";
  std::map<int, Member> members;
  int next = 1, passes = 0, renews_alone = 0, held = 0, pings = 0, connects = 0;
  bool open = false;
  bool answers = true;           // false: no answer at all
  std::string refuse;            // refuses every new connection with this word
  std::string refuse_renew;      // ... and "renew" with this one
  bool hold_renew = false;       // a "renew" isn't answered yet
  std::map<std::string, std::string> moves;  // address: where it sends whoever opens or joins
  int retry = 0;
  int ttl_s = 900, renew_s = 420;
  bool host_pass_is_old = false;  // the host gets a new pass with the next guest (the real server: when its last is 6 minutes old)
  bool lose_admit = false, lose_host_pass = false;  // the host's line breaks with that word on it (once)
  std::vector<std::string> seen;  // all that came, for "the server never learns..."
  std::function<void(int from, int to, std::string* d)> tamper;  // a dishonest server
  room::SocketRequest last;

  room::Connector Connect() {
    return [this](const room::SocketRequest& r) -> std::unique_ptr<room::Socket> {
      ++connects;
      last = r;
      seen.push_back(r.path);
      auto line = std::make_shared<Line>();
      auto socket = std::make_unique<Sock>(this, line);
      if (!answers) return socket;
      const auto header = [&](const char* name) {
        for (auto& [k, v] : r.headers) if (k == name) return v;
        return std::string();
      };
      std::string no = refuse;
      int who = 0;
      if (r.path == "/v1/open") {
        who = 1, open = true;
      } else if (r.path == "/v1/join/" + number && open) {
        who = -1;
      } else if (r.path == "/v1/resume/" + number && open) {
        for (auto& [m, s] : members) if (!s.gone && s.resume == header("X-HoD-Resume")) who = m;
      }
      if (no.empty() && who == 0) no = "no_room";
      const auto move = moves.find(r.server);
      if (move != moves.end() && !r.path.starts_with("/v1/resume/")) no = "moved";
      if (header("X-HoD-Protocol").empty()) no = "too_old";
      if (!no.empty()) {
        room::SocketEvent e;
        if (no == "moved") e.move = move->second;
        e.word = no, e.retry_s = retry, e.until = no == "limit" ? 1800000000 : 0, e.host_protocol = no == "other_version" ? 30 : 0;
        Break(line, e);
        return socket;
      }
      line->to_game.push_back({room::SocketEvent::Type::kOpen});
      if (r.path.starts_with("/v1/resume/")) {
        if (members[who].line) members[who].line->up = false;
        members[who].line = line, line->member = who;
        Say(who, "{\"t\":\"resumed\",\"member\":" + std::to_string(who) + ",\"admitted\":" + (members[who].admitted ? "true" : "false") + ",\"members\":[" + Inside() + "]}");
        if (who == 1)
          for (auto& [m, x] : members) if (!x.admitted && !x.gone) Say(1, "{\"t\":\"knock\",\"member\":" + std::to_string(m) + "}");
        return socket;
      }
      who = next++;
      Member& m = members[who];
      m.line = line, line->member = who;
      m.resume = std::string(31, 'a') + "0123456789"[who % 10];
      if (who == 1) {
        m.admitted = true;
        Say(1, "{\"t\":\"opened\",\"room\":\"" + number + "\",\"member\":1,\"resume\":\"" + m.resume + "\",\"max\":6}");
      } else {
        Say(who, "{\"t\":\"waiting\",\"member\":" + std::to_string(who) + ",\"resume\":\"" + m.resume + "\"}");
        Say(1, "{\"t\":\"knock\",\"member\":" + std::to_string(who) + "}");
      }
      return socket;
    };
  }

  std::string Inside() const {
    std::string inside;
    for (auto& [id, s] : members) if (s.admitted && !s.gone) inside += (inside.empty() ? "" : ",") + std::to_string(id);
    return inside;
  }
  std::string PassText() {
    const std::string n = std::to_string(++passes);
    return "{\"urls\":[\"turn:relay.test:3478\"],\"user\":\"user" + n + "\",\"cred\":\"secret" + n + "\",\"ttl\":" + std::to_string(ttl_s) + ",\"renew\":" + std::to_string(renew_s) + "}";
  }
  void Say(int to, const std::string& text) {
    auto it = members.find(to);
    if (it == members.end() || !it->second.line || !it->second.line->up) return;
    room::SocketEvent e;
    e.type = room::SocketEvent::Type::kText, e.text = text;
    it->second.line->to_game.push_back(e);
  }
  // The line breaks (a member's side hears it).
  void Drop(int member) { Break(members[member].line, {}); }
  void Out(int member, const std::string& why, bool tell) {
    Member& m = members[member];
    if (m.gone) return;
    if (tell) Say(member, "{\"t\":\"closed\",\"why\":\"" + why + "\"}");
    if (m.line) m.line->up = false;
    m.gone = true;
    for (auto& [id, other] : members)
      if (id != member && !other.gone && other.admitted && (m.admitted || id == 1)) Say(id, "{\"t\":\"gone\",\"member\":" + std::to_string(member) + "}");
  }

 private:
  class Sock final : public room::Socket {
   public:
    Sock(FakeServer* s, std::shared_ptr<Line> l) : server_(s), line_(std::move(l)) {}
    ~Sock() override { line_->up = false; }
    void Send(const std::string& text) override { if (line_->up) server_->Take(line_, text); }
    void Poll(std::vector<room::SocketEvent>* events) override {
      events->insert(events->end(), line_->to_game.begin(), line_->to_game.end());
      line_->to_game.clear();
    }
    FakeServer* server_;
    std::shared_ptr<Line> line_;
  };

  static void Break(const std::shared_ptr<Line>& line, room::SocketEvent e) {
    if (!line || !line->up) return;
    line->up = false;
    e.type = room::SocketEvent::Type::kClosed;
    line->to_game.push_back(e);
  }

  void Take(const std::shared_ptr<Line>& line, const std::string& text) {
    seen.push_back(text);
    const int from = line->member;
    if (text == "ping") {
      ++pings;
      if (answers) Say(from, "pong");
      return;
    }
    hod::json::Value v;
    std::string error;
    if (!hod::json::Parse(text, &v, &error)) return;
    const std::string t = v.Str("t");
    const auto number_of = [&](const char* key) { const auto* n = v.Get(key); return n ? static_cast<int>(n->number) : 0; };
    if (t == "msg") {
      const int to = number_of("to");
      if (!members[from].admitted && to != 1) return;
      std::string d = v.Str("d");
      if (tamper) tamper(from, to, &d);
      Say(to, "{\"t\":\"msg\",\"from\":" + std::to_string(from) + ",\"d\":\"" + d + "\"}");
    } else if (t == "admit" && from == 1) {
      const int m = number_of("member");
      if (std::exchange(lose_admit, false)) return Drop(1);
      if (!members.count(m) || members[m].gone || members[m].admitted) return;
      const bool lost = std::exchange(lose_host_pass, false);
      if (lost) ++passes, Drop(1);
      if (passes == 0 || std::exchange(host_pass_is_old, false)) Say(1, "{\"t\":\"pass\",\"pass\":" + PassText() + "}");
      const std::string inside = Inside();
      members[m].admitted = true;
      Say(m, "{\"t\":\"admitted\",\"pass\":" + PassText() + ",\"members\":[" + inside + "]}");
      for (auto& [id, s] : members) if (id != m && s.admitted && !s.gone) Say(id, "{\"t\":\"joined\",\"member\":" + std::to_string(m) + "}");
    } else if ((t == "refuse" || t == "remove") && from == 1) {
      Out(number_of("member"), v.Str("why"), true);
    } else if (t == "renew") {
      if (hold_renew) return void(++held);
      // (a pass nobody can use: refused, as the real one does)
      if (std::count_if(members.begin(), members.end(), [](auto& m) { return m.second.admitted && !m.second.gone; }) < 2) ++renews_alone, Say(from, "{\"t\":\"error\",\"why\":\"slow_down\",\"until\":0,\"retry\":60}");
      else if (!refuse_renew.empty()) Say(from, "{\"t\":\"error\",\"why\":\"" + refuse_renew + "\",\"until\":1800000000,\"retry\":0}");
      else Say(from, "{\"t\":\"pass\",\"pass\":" + PassText() + "}");
    } else if (t == "bye") {
      if (from != 1) return Out(from, "", false);
      for (auto& [id, s] : members) if (id != 1) Say(id, "{\"t\":\"closed\",\"why\":\"room_over\"}");
      open = false;
    }
  }
};

}  // namespace online_test
