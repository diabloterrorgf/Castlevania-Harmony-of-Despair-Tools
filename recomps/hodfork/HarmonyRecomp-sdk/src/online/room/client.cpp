// OpenHoD online: our side of the talk with the room server (client.h).
#include "client.h"

#include <algorithm>
#include <utility>

#include "code.h"
#include "message.h"
#include "server.h"

namespace online::room {
namespace {

constexpr uint64_t kFirstAnswerMs = 15000;  // from the start of a connection to the server's first message
constexpr uint64_t kPingEveryMs = 30000, kPongWithinMs = 20000;
constexpr uint64_t kRenewAgainMs = 60000;
constexpr int kMaxWaitS = 60;
constexpr size_t kMaxCommands = 64;
constexpr int kMaxFaults = 3;   // broken or unasked messages on one connection; the next one ends it

// Refusals of a "resume" after which there is no way back into the room.
bool IsFinal(const std::string& w, bool admitted) {
  return w == word::kNoRoom || w == word::kRoomOver || w == word::kTooOld || w == word::kOtherVersion || w == word::kRefused ||
         w == word::kReplaced || (!admitted && (w == word::kWrongKey || w == word::kDoorClosed || w == word::kFull));
}

}  // namespace

Client::Client(Connector connect, std::string server, int protocol)
    : connect_(std::move(connect)), server_(std::move(server)), protocol_(protocol) {}

void Client::Open() {
  if (phase_ != Phase::kIdle) return;
  first_path_ = "/v1/open";
  phase_ = Phase::kWaiting;
}

void Client::Join(const std::string& room_number) {
  if (phase_ != Phase::kIdle) return;
  room_ = room_number;
  first_path_ = "/v1/join/" + room_number;
  phase_ = Phase::kWaiting;
}

void Client::Connect(uint64_t now_ms) {
  SocketRequest r;
  r.server = server_;
  r.path = resume_.empty() ? first_path_ : "/v1/resume/" + room_;
  r.headers.emplace_back("X-HoD-Protocol", std::to_string(protocol_));
  if (!resume_.empty()) r.headers.emplace_back("X-HoD-Resume", resume_);
  socket_ = connect_(r);
  phase_ = Phase::kConnecting;
  opened_at_ = now_ms;
  pong_by_ = 0;
  faults_ = 0;
}

void Client::Fail(const std::string& w, int64_t until, int retry_s, int host_protocol, std::vector<ClientEvent>* events) {
  socket_.reset();
  phase_ = Phase::kOver;
  ClientEvent e;
  e.type = ClientEvent::Type::kFailed;
  e.word = w;
  e.until = until;
  e.retry_s = retry_s;
  e.host_protocol = host_protocol;
  events->push_back(std::move(e));
}

void Client::Lost(uint64_t now_ms, int retry_s, std::vector<ClientEvent>* events) {
  socket_.reset();
  phase_ = Phase::kWaiting;
  pass_due_ = pass_due_ || std::exchange(renew_asked_, false);
  const int wait = std::max(std::min(1 << std::min(tries_, 6), kMaxWaitS), std::clamp(retry_s, 0, 600));
  ++tries_;
  next_try_ = now_ms + static_cast<uint64_t>(wait) * 1000;
  if (!std::exchange(away_said_, true)) {
    ClientEvent e;
    e.type = ClientEvent::Type::kAway;
    events->push_back(std::move(e));
  }
}

void Client::Poll(uint64_t now_ms, std::vector<ClientEvent>* events) {
  if (phase_ == Phase::kIdle || phase_ == Phase::kOver) return;
  if (phase_ == Phase::kWaiting) {
    if (now_ms < next_try_) return;
    Connect(now_ms);
  }
  std::vector<SocketEvent> in;
  if (socket_) socket_->Poll(&in);
  for (auto& e : in) {
    // The server lives somewhere else now: asked once more there. Once, before we have a place in a room, and only on the word of a
    // server whose certificate was checked.
    if (e.type == SocketEvent::Type::kClosed && e.word == word::kMoved && !moved_ && resume_.empty() && server_.starts_with("https://") && GoodNewAddress(e.move)) {
      moved_ = true;
      server_ = e.move;
      return Connect(now_ms);
    }
    CheckRefusal(&e);
    switch (e.type) {
      case SocketEvent::Type::kOpen:
        break;  // (up with the server's first message)
      case SocketEvent::Type::kText:
        pong_by_ = 0;  // (whatever comes shows that the line is alive. Our own "ping" is due all the same: the server counts by it)
        if (e.text == "pong") break;
        if (!Read(e.text, now_ms, events)) {
          // Broken, or not in its place: dropped. A line that begins so, or keeps on, is of no use.
          if (resume_.empty()) return Fail(word::kDown, 0, 0, 0, events);
          if (phase_ == Phase::kConnecting || ++faults_ > kMaxFaults) return Lost(now_ms, 0, events);
        }
        if (phase_ == Phase::kOver || !socket_) return;
        break;
      case SocketEvent::Type::kClosed: {
        const std::string& w = e.word;
        if (resume_.empty()) return Fail(w.empty() ? std::string(word::kUnreachable) : w, e.until, e.retry_s, e.host_protocol, events);
        if (IsFinal(w, admitted_)) return Fail(w == word::kNoRoom ? std::string(word::kRoomOver) : w, e.until, e.retry_s, e.host_protocol, events);
        return Lost(now_ms, e.retry_s, events);
      }
    }
  }
  if (phase_ == Phase::kConnecting && now_ms - opened_at_ > kFirstAnswerMs) {
    if (resume_.empty()) return Fail(word::kUnreachable, 0, 0, 0, events);
    return Lost(now_ms, 0, events);
  }
  if (phase_ != Phase::kUp) return;
  if (pong_by_ && now_ms > pong_by_) return Lost(now_ms, 0, events);
  if (!pong_by_ && now_ms >= ping_at_) {
    socket_->Send("ping");
    pong_by_ = now_ms + kPongWithinMs;
    ping_at_ = now_ms + kPingEveryMs;
  }
  if (renew_at_ && now_ms >= renew_at_ && !Alone()) {  // (alone: the next guest brings the host a new pass, or makes this one due)
    socket_->Send("{\"t\":\"renew\"}");
    renew_asked_ = true;
    renew_at_ = now_ms + std::min(kRenewAgainMs, std::max<uint64_t>(renew_ms_, 1000));  // (a new pass moves it)
  }
}

bool Client::Read(const std::string& text, uint64_t now_ms, std::vector<ClientEvent>* events) {
  using Type = ClientEvent::Type;
  using Kind = ServerMessage::Type;
  ServerMessage m;
  switch (ReadServerMessage(text, &m)) {
    case Reading::kGood: break;
    case Reading::kUnknown: return phase_ != Phase::kConnecting;  // (a newer server's: nothing to us, but no beginning either)
    case Reading::kBadData: return true;  // (dropped: whoever knocks could else break our line with it)
    case Reading::kBroken: return false;
  }
  ClientEvent e;
  e.member = m.member;

  const auto up = [&] {
    phase_ = Phase::kUp;
    tries_ = 0;
    ping_at_ = now_ms + kPingEveryMs;
  };
  const auto over = [&] {
    if (resume_.empty() || !admitted_ || IsFinal(m.word, admitted_)) Fail(m.word, m.until, m.retry_s, 0, events);
    else Lost(now_ms, m.retry_s, events);
    return true;
  };
  const auto take_pass = [&] {
    e.pass = std::move(m.pass);
    renew_asked_ = pass_due_ = pass_may_come_ = false;
    passed_ = true;
    // (the tries are spread: after a break of the server everybody would come at once. Never later than a pass that lasts a
    // moment only, as in a test, allows)
    renew_ms_ = static_cast<uint64_t>(e.pass.renew_s) * 1000;
    renew_at_ = now_ms + renew_ms_ + rng_() % std::min(kRenewAgainMs, renew_ms_);
  };

  if (phase_ == Phase::kConnecting) {
    if (m.type == Kind::kClosed) return over();
    if (!resume_.empty()) {
      if (m.type != Kind::kResumed || m.member != self_) return false;
      admitted_ = admitted_ || m.admitted;
      // (a pass that went by while the line was broken: a guest's first one, the host's with its first guest, or a new one)
      if (admitted_ && (pass_due_ || (!passed_ && self_ != kHostMember))) pass_due_ = true, renew_at_ = now_ms;
      up();
      away_said_ = false;
      others_ = {m.members.begin(), m.members.end()};
      if (self_ != kHostMember) others_.insert(kHostMember);  // (a guest's room is over without the host)
      others_.erase(self_);
      e.type = Type::kBack;
      e.members = std::move(m.members);
      events->push_back(std::move(e));
      Flush();
      return true;
    }
    if (m.type != (first_path_ == "/v1/open" ? Kind::kOpened : Kind::kWaiting)) return false;
    self_ = m.member;
    resume_ = m.resume;
    if (m.type == Kind::kOpened) {
      room_ = m.room;
      admitted_ = true;
      e.type = Type::kOpened;
      e.room = room_;
    } else {
      e.type = Type::kWaiting;
    }
    up();
    events->push_back(std::move(e));
    return true;
  }

  switch (m.type) {
    case Kind::kMessage:
      if (m.member == self_) return false;
      e.type = Type::kMessage;
      e.data = std::move(m.data);
      break;
    case Kind::kKnock:
      if (self_ != kHostMember || m.member == self_) return false;
      e.type = Type::kKnock;
      break;
    case Kind::kAdmitted: {
      if (admitted_) return false;
      take_pass();
      admitted_ = true;
      ClientEvent pass;
      pass.type = Type::kPass;
      pass.pass = std::move(e.pass);
      events->push_back(std::move(pass));  // (first: whoever hears "admitted" can use the relay)
      e.type = Type::kAdmitted;
      e.pass = {};
      others_ = {m.members.begin(), m.members.end()};
      others_.insert(kHostMember);
      others_.erase(self_);
      e.members = std::move(m.members);
      break;
    }
    case Kind::kJoined:
    case Kind::kGone:
      e.type = m.type == Kind::kJoined ? Type::kJoined : Type::kGone;
      if (m.type == Kind::kGone) others_.erase(m.member);
      else if (m.member != self_) others_.insert(m.member);
      break;
    case Kind::kPass:
      if (!renew_asked_ && !pass_due_ && !pass_may_come_) return false;  // (each one sets work going: only what we asked for, or have coming)
      take_pass();
      e.type = Type::kPass;
      break;
    case Kind::kError:
      e.type = Type::kRefused;
      e.word = m.word;
      e.until = m.until;
      e.retry_s = m.retry_s;
      if (std::exchange(renew_asked_, false)) {
        pass_due_ = false;
        pass_may_come_ = true;  // (the refusal may have been for another request, and the pass on its way)
        renew_at_ = now_ms + std::max<uint64_t>(std::min(kRenewAgainMs, std::max<uint64_t>(renew_ms_, 1000)), static_cast<uint64_t>(e.retry_s) * 1000);
        if (Alone()) return true;  // (the last guest left while we asked: nothing the player needs to hear)
      }
      break;
    case Kind::kClosed:
      return over();
    default:
      return false;  // (a second beginning)
  }
  events->push_back(std::move(e));
  return true;
}

bool Client::SendTo(MemberId member, const Bytes& data) {
  if (phase_ != Phase::kUp || !socket_) return false;
  const std::string d = ToBase64(data);
  if (d.size() > kMaxData) return false;
  socket_->Send("{\"t\":\"msg\",\"to\":" + std::to_string(member) + ",\"d\":\"" + d + "\"}");
  return true;
}

void Client::Command(std::string text) {
  if (phase_ == Phase::kOver) return;
  if (commands_.size() >= kMaxCommands) commands_.pop_front();
  commands_.push_back(std::move(text));
  if (phase_ == Phase::kUp) Flush();
}

void Client::Flush() {
  while (socket_ && !commands_.empty()) {
    socket_->Send(commands_.front());
    commands_.pop_front();
  }
}

void Client::Admit(MemberId m) {
  pass_due_ = pass_due_ || !passed_;  // (the host's own comes with its first guest)
  pass_may_come_ = true;              // (and a new one with a later guest, when the last is some minutes old)
  Command("{\"t\":\"admit\",\"member\":" + std::to_string(m) + "}");
}
void Client::Refuse(MemberId m, const std::string& w) {
  Command("{\"t\":\"refuse\",\"member\":" + std::to_string(m) + ",\"why\":\"" + KnownWord(w) + "\"}");
}
void Client::Remove(MemberId m, const std::string& w) {
  Command("{\"t\":\"remove\",\"member\":" + std::to_string(m) + ",\"why\":\"" + KnownWord(w) + "\"}");
}

void Client::Bye() {
  if (phase_ == Phase::kUp && socket_) socket_->Send("{\"t\":\"bye\"}");
  socket_.reset();
  phase_ = Phase::kOver;
}

}  // namespace online::room
