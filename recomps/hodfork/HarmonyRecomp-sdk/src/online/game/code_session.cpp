// OpenHoD online: a room by code (code_session.h).

#include "code_session.h"

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <ctime>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>
#include <vector>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#else
#include <arpa/inet.h>
#include <netdb.h>
#include <netinet/in.h>
#include <sys/socket.h>
#endif

#include "../room/code.h"
#include "../room/door.h"
#include "../room/player_text.h"
#include "game.h"
#include "privacy.h"
#include "vnet.h"

namespace online::game::code_session {
namespace {

using room::Door;
using room::DoorEvent;
namespace word = room::word;

constexpr uint64_t kSetupMs = 45000;    // the server's own limit for a knock is 30 s
constexpr uint64_t kResolveMs = 10000;  // for the relay's address, before a guest gives up
constexpr uint64_t kResolveAgainMs = 5000;
constexpr int kLateMs = 130000;          // two tries for a new pass (client.cpp: up to 60 s after it is due, and 60 s later) have failed by then
constexpr size_t kMaxHeld = 256;        // connection messages that wait for the relay's address

enum class Phase { kStarting, kUp, kFailed };

struct Session {
  std::mutex mu;
  std::condition_variable cv;
  Phase phase = Phase::kStarting;
  std::string error;
  Status status;
  bool hosting = false;
  bool discord = false;  // Discord may offer Join (LaunchOptions::code_discord)
  std::thread thread;
  std::atomic<bool> stop{false}, leave{false};
  Parts parts;
};

Session& S() {
  static Session* s = new Session();  // never destroyed: a hook may ask during process exit
  return *s;
}

uint64_t SteadyMs() {
  return static_cast<uint64_t>(
      std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
}

void Report(Phase phase, const std::string& error) {
  {
    std::lock_guard lock(S().mu);
    S().phase = phase;
    S().error = error;
  }
  S().cv.notify_all();
}

template <class Fn>
void Change(Fn fn) {
  std::lock_guard lock(S().mu);
  fn(S().status);
}

// The relay's name as a number. The library would do this itself, but inside its own lock, and every link would wait. IPv4 only:
// Cloudflare gives no other places, and the library pairs only addresses of one kind.
std::string ResolveIp4(const std::string& host) {
  addrinfo want{}, *found = nullptr;
  want.ai_family = AF_INET;
  want.ai_socktype = SOCK_DGRAM;
  if (getaddrinfo(host.c_str(), nullptr, &want, &found) != 0 || !found) return {};
  char text[INET_ADDRSTRLEN] = {};
  inet_ntop(AF_INET, &reinterpret_cast<sockaddr_in*>(found->ai_addr)->sin_addr, text, sizeof text);
  freeaddrinfo(found);
  return text;
}

// Looks a name up on a thread of its own, which nobody waits for.
class Resolver {
 public:
  explicit Resolver(std::function<std::string(const std::string&)> how) : how_(std::move(how)) {}
  void Begin(const std::string& host) {
    answer_ = std::make_shared<Answer>();
    std::thread([how = how_, answer = answer_, host] {
      std::string ip = how(host);
      std::lock_guard lock(answer->mu);
      answer->ip = std::move(ip);
      answer->done = true;
    }).detach();
  }
  bool Busy() const { return answer_ != nullptr; }
  // True once: the answer is here ("" = none).
  bool Take(std::string* ip) {
    if (!answer_) return false;
    {
      std::lock_guard lock(answer_->mu);
      if (!answer_->done) return false;
      *ip = answer_->ip;
    }
    answer_.reset();
    return true;
  }

 private:
  struct Answer {
    std::mutex mu;
    bool done = false;
    std::string ip;
  };
  std::function<std::string(const std::string&)> how_;
  std::shared_ptr<Answer> answer_;
};

// About 0.5 ms between polls, as vnet's own pump thread.
class PumpClock {
 public:
#if defined(_WIN32)
  PumpClock() : timer_(CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS)) {
    if (!timer_) timer_ = CreateWaitableTimerExW(nullptr, nullptr, 0, TIMER_ALL_ACCESS);
  }
  ~PumpClock() {
    if (timer_) CloseHandle(timer_);
  }
  void Wait() {
    LARGE_INTEGER due;
    due.QuadPart = -5000;
    if (timer_ && SetWaitableTimer(timer_, &due, 0, nullptr, nullptr, FALSE)) {
      WaitForSingleObject(timer_, 5);
      return;
    }
    std::this_thread::sleep_for(std::chrono::microseconds(500));
  }

 private:
  HANDLE timer_;
#else
  void Wait() { std::this_thread::sleep_for(std::chrono::microseconds(500)); }
#endif
};

// One room, on the session's thread.
class Room {
 public:
  Room(const LaunchOptions& launch, const mesh::Admission& admission, const Parts& parts)
      : launch_(launch), admission_(admission), host_(launch.net.mode == vnet::Mode::kCodeHost),
        late_ms_(static_cast<uint64_t>(parts.late_ms ? parts.late_ms : kLateMs)), make_link_(parts.link ? parts.link : &link::CreateCodeLink), resolver_(parts.resolve ? parts.resolve : &ResolveIp4),
        door_(parts.connect ? parts.connect : &room::OpenSocket, launch.room_server, mesh::kProtocolVersion) {}

  // Until the room stands and vnet runs in it. False: failed (reported) or stopped.
  bool SetUp() {
    if (launch_.room_server.empty()) return Fail(word::kUnreachable, 0, 0, 0);
    const uint64_t began = SteadyMs();
    uint64_t ready_at = 0;
    if (host_) door_.Host();
    else door_.Join(launch_.net.join);
    for (;;) {
      if (S().stop.load() || S().leave.load()) {
        door_.Bye();
        Change([](Status& s) { s = {}; });
        Report(Phase::kFailed, "left before the room was reached");
        return false;
      }
      const uint64_t now = SteadyMs();
      Listen(now);
      if (over_) return Fail(failed_.word, failed_.until, failed_.retry_s, failed_.host_protocol);
      if (ready_ && !ready_at) ready_at = now;
      if (ready_ && (host_ || !relay_ip_.empty())) break;
      if (ready_at && now - ready_at > kResolveMs) return Fail(word::kRelayUnreachable, 0, 0, 0);
      if (now - began > kSetupMs) return Fail(word::kUnreachable, 0, 0, 0);
      std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }

    std::string error;
    link_ = make_link_(door_.Self(), &error);
    if (!link_) return Fail(word::kRelayUnreachable, 0, 0, 0, error);
    SetRelay();
    vnet::Options net = launch_.net;
    net.room_key = door_.JoinKey();
    net.put_out = [this](const std::string& endpoint, const char* why) {  // (inside PumpOnce, on this thread)
      door_.Remove(static_cast<room::MemberId>(std::atoi(endpoint.c_str() + 5)), why);  // ("code:<number>")
    };
    vnet::SetManualPump(true);
    if (!vnet::Start(net, admission_, link_.get(), &error)) {
      vnet::SetManualPump(false);
      link_.reset();
      return Fail(word::kRelayUnreachable, 0, 0, 0, error);
    }
    Report(Phase::kUp, "");
    return true;
  }

  void Run() {
    PumpClock clock;
    while (!S().stop.load(std::memory_order_acquire)) {
      if (S().leave.exchange(false)) {
        vnet::LeaveSession();
        GiveUpSeat();
      }
      vnet::PumpOnce();
      std::vector<std::string> lines;
      link_->TakeLines(&lines);
      for (const auto& line : lines) ONLINE_LOG("code room: {}", line);
      if (!gone_) {
        Listen(SteadyMs());
        std::vector<link::CodeLink::Signal> out;
        link_->TakeSignals(&out);
        for (const auto& s : out) door_.SendSignal(s.to, s.data);  // (not taken: the library says it again)
        // Refused, or the host is gone: our seat in the room is free for somebody else. vnet keeps the reason.
        if (!vnet::Failure().empty()) GiveUpSeat();
      }
      clock.Wait();
    }
    vnet::Stop();  // the mesh leaves and shuts the link down, on this thread
    vnet::SetManualPump(false);
    GiveUpSeat();
    link_.reset();
  }

 private:
  bool Fail(const std::string& w, int64_t until, int retry_s, int host_protocol, const std::string& more = {}) {
    door_.Bye();
    std::string error = w == word::kOtherVersion && host_protocol > 0 && host_protocol < 0x10000 && host_protocol != mesh::kProtocolVersion
                            ? mesh::ProtocolRefusal(static_cast<uint16_t>(host_protocol), mesh::kProtocolVersion, false)
                            : room::Meaning(w);
    if (!more.empty()) error += " (" + more + ")";
    Change([&](Status& s) {
      s = {};
      s.word = w;
      s.until = until ? until : retry_s > 0 ? static_cast<int64_t>(std::time(nullptr)) + retry_s : 0;
    });
    ONLINE_LOG("code room: failed: {}", w);
    Report(Phase::kFailed, error);
    return false;
  }

  void GiveUpSeat() {
    if (std::exchange(gone_, true)) return;
    door_.Bye();
    // (the code goes, too: we are not in that room any more, and Discord's Join may bring us back into it)
    Change([&](Status& s) {
      s.code.clear(), s.party = 0, s.server = Now::Server::kNone, s.ends = 0;
      if (!over_ && !std::exchange(s.ending, false)) s.word.clear(), s.until = 0;  // (a warning of the running game: what ended it has its own reason)
    });
  }

  void SetRelay() {
    if (!link_ || relay_ip_.empty() || pass_.user.empty()) return;
    link_->SetRelay(relay_ip_ + ":" + std::to_string(pass_.port), pass_.user, pass_.password);
    for (auto& [from, data] : std::exchange(held_, {})) link_->OnSignal(from, data);
  }

  // What the server and the others said, and the relay's address.
  void Listen(uint64_t now) {
    if (!over_) {
      std::vector<DoorEvent> events;
      door_.Poll(now, &events);
      for (auto& e : events) OnEvent(e);
    }
    // Alone, no new pass is asked for and none is missed: the next guest brings one, and nothing ends when this one does.
    if (const bool alone = door_.Alone(); alone != alone_) {
      alone_ = alone;
      together_at_ = now;
      const bool warned = alone && !over_ && (ending_ || !refused_.empty());  // (over: its word stays the reason)
      if (warned) ending_ = false, refused_.clear();
      Change([&](Status& s) {
        s.ends = EndsNow();
        if (warned) s.ending = false, s.word.clear(), s.until = 0;
      });
    }
    // ... and a refusal that such a host reads (a guest it couldn't let in) isn't cleared by a new pass: its time is.
    if (alone_ && !over_ && !refused_.empty() && refused_ != word::kLimit && now > refused_at_ + late_ms_) {
      refused_.clear();
      Change([](Status& s) { s.word.clear(), s.until = 0; });
    }
    if (pass_at_ && !ending_ && !alone_ && now > std::max(pass_at_ + static_cast<uint64_t>(pass_.renew_s) * 1000, together_at_) + late_ms_) {
      ending_ = true;
      const std::string why = !refused_.empty() ? refused_ : door_.Connected() ? word::kDown : word::kUnreachable;
      int64_t ends = 0;
      Change([&](Status& s) { s.ending = true, s.word = why, ends = s.ends; });
      vnet::PostNotice(room::EndingText(why, ends));
      ONLINE_LOG("code room: no new pass for the relay ({}): without one the game ends when the last one does", why);
    }
    if (std::string ip; resolver_.Take(&ip) && asked_ == pass_.host) {  // (else the relay's name changed meanwhile: looked up below)
      if (!ip.empty()) {
        relay_ip_ = ip;  // (for links from now on: the open ones stay with the place they have)
        look_up_ = false;
        SetRelay();
      } else if (relay_ip_.empty()) {
        ONLINE_LOG("code room: the relay's name has no address; asked again");
        ask_again_ = now + kResolveAgainMs;
      } else {
        look_up_ = false;  // (the address we have still counts, until the next pass)
      }
    }
    if (look_up_ && !pass_.host.empty() && !resolver_.Busy() && now >= ask_again_) resolver_.Begin(asked_ = pass_.host);
  }

  // When the game ends without a new pass; 0: it doesn't, or nobody is there to play with.
  int64_t EndsNow() const { return alone_ ? 0 : pass_ends_; }

  static int64_t UntilOf(const DoorEvent& e) { return e.until ? e.until : e.retry_s > 0 ? static_cast<int64_t>(std::time(nullptr)) + e.retry_s : 0; }

  void OnEvent(DoorEvent& e) {
    using Type = DoorEvent::Type;
    switch (e.type) {
      case Type::kReady: {
        ready_ = true;
        const std::string code = door_.Code();
        for (const std::string& secret : {code, room::ShowCode(code), room::KeyOf(code), door_.JoinKey()}) privacy::AddSecret(secret);
        uint64_t party = 0;
        for (uint8_t b : door_.Party()) party = party << 8 | b;
        Change([&](Status& s) { s.code = room::ShowCode(code), s.server = Now::Server::kOk, s.party = party; });
        ONLINE_LOG("code room: {} (member {})", host_ ? "the room is open" : "the host let us in", door_.Self());
        break;
      }
      case Type::kPass: {
        privacy::AddSecret(e.pass.user);
        privacy::AddSecret(e.pass.password);
        const bool first = pass_.user.empty();
        if (pass_.host != e.pass.host) relay_ip_.clear();  // (another relay: its address first, then its pass)
        pass_ = e.pass;
        pass_at_ = SteadyMs();
        ending_ = false;
        refused_.clear();
        look_up_ = true;  // (again with each pass: a name's address can change)
        pass_ends_ = static_cast<int64_t>(std::time(nullptr)) + e.pass.ttl_s;
        Change([&](Status& s) {
          s.ends = EndsNow(), s.word.clear(), s.until = 0, s.ending = false;
          if (s.server == Now::Server::kLimit) s.server = Now::Server::kOk;
        });
        ONLINE_LOG("code room: {} pass for the relay, good for {} s", first ? "the first" : "a new", e.pass.ttl_s);
        SetRelay();
        break;
      }
      case Type::kSignal:
        if (link_ && !relay_ip_.empty()) link_->OnSignal(e.member, e.data);
        else if (held_.size() < kMaxHeld) held_.emplace_back(e.member, std::move(e.data));
        break;
      case Type::kGone:
        ONLINE_LOG("code room: member {} left the room", e.member);
        break;
      case Type::kAway:
        Change([](Status& s) { if (s.server == Now::Server::kOk) s.server = Now::Server::kAway; });
        ONLINE_LOG("code room: the line to the room server broke; the game goes on");
        break;
      case Type::kBack:
        Change([](Status& s) { if (s.server == Now::Server::kAway) s.server = Now::Server::kOk; });
        ONLINE_LOG("code room: the line to the room server is back");
        break;
      case Type::kWarning:
        refused_ = e.word;
        refused_at_ = SteadyMs();
        Change([&](Status& s) {
          s.word = e.word, s.until = UntilOf(e);
          if (e.word == word::kLimit) s.server = Now::Server::kLimit;
        });
        ONLINE_LOG("code room: the room server refused a request: {}", e.word);
        break;
      case Type::kShut:
        ONLINE_LOG("code room: 5 wrong keys: nobody is let in for a minute");
        break;
      case Type::kFailed:
        // In a running game the links live on: until the last pass ends, or the mesh hears from the host itself.
        over_ = true;
        failed_ = e;
        refused_ = e.word;
        Change([&](Status& s) { s.word = e.word, s.until = UntilOf(e), s.server = Now::Server::kAway; });
        ONLINE_LOG("code room: over for the room server: {}", e.word);
        break;
    }
  }

  const LaunchOptions launch_;
  const mesh::Admission admission_;
  const bool host_;
  const uint64_t late_ms_;
  std::function<std::unique_ptr<link::CodeLink>(uint16_t, std::string*)> make_link_;
  Resolver resolver_;
  Door door_;
  std::unique_ptr<link::CodeLink> link_;
  room::Pass pass_;
  std::string relay_ip_;
  uint64_t pass_at_ = 0;   // when the last pass came (0: none yet)
  int64_t pass_ends_ = 0;  // when it runs out (unix)
  bool alone_ = true;      // nobody else is inside
  uint64_t together_at_ = 0;  // since when that is so, or isn't
  bool ending_ = false;
  std::string refused_;    // the server's word since then
  uint64_t refused_at_ = 0;
  std::string asked_;  // the name being looked up
  uint64_t ask_again_ = 0;
  bool look_up_ = false;
  std::vector<std::pair<uint16_t, std::vector<uint8_t>>> held_;
  bool ready_ = false, over_ = false, gone_ = false;
  DoorEvent failed_;
};

}  // namespace

bool Start(const LaunchOptions& launch, const mesh::Admission& admission, std::string* w, std::string* error) {
  auto& s = S();
  Stop();
  Parts parts;
  {
    std::lock_guard lock(s.mu);
    s.phase = Phase::kStarting;
    s.error.clear();
    s.status = {};
    s.discord = launch.code_discord;
    s.hosting = launch.net.mode == vnet::Mode::kCodeHost;
    parts = s.parts;
  }
  s.stop.store(false);
  s.leave.store(false);
  s.thread = std::thread([launch, admission, parts] {
    Room room(launch, admission, parts);
    if (room.SetUp()) room.Run();
  });
  std::unique_lock lock(s.mu);
  s.cv.wait(lock, [&] { return s.phase != Phase::kStarting; });  // (SetUp has its own time limits)
  if (s.phase == Phase::kUp) return true;
  if (error) *error = s.error;
  if (w) *w = s.status.word;
  lock.unlock();
  if (s.thread.joinable()) s.thread.join();
  return false;
}

void Stop() {
  auto& s = S();
  s.stop.store(true, std::memory_order_release);
  if (s.thread.joinable()) s.thread.join();
}

void RequestLeave() { S().leave.store(true); }

Status Look() {
  std::lock_guard lock(S().mu);
  Status s = S().status;
  s.open = S().discord && S().hosting && !s.code.empty() && s.server == Now::Server::kOk;
  return s;
}

void SetParts(Parts parts) {
  std::lock_guard lock(S().mu);
  S().parts = std::move(parts);
}

}  // namespace online::game::code_session
