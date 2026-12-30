// OpenHoD: Discord Rich Presence and Join, the pipe client (discord_client.h).

#include "discord_client.h"

#if defined(_WIN32)

#include <atomic>
#include <chrono>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

namespace online::discord {
namespace {

using Clock = std::chrono::steady_clock;

struct State {
  std::mutex mu;  // Start/Stop
  std::thread thread;
  HANDLE stop_event = nullptr;
  std::atomic<bool> ready{false};
};

State& G() {
  static State* s = new State();  // never destroyed: Stop may run during process exit
  return *s;
}

int64_t MsSince(Clock::time_point t) {
  return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - t).count();
}

class Connection {
 public:
  Connection(const ClientConfig& c, HANDLE stop) : c_(c), stop_(stop) {
    io_event_ = CreateEventW(nullptr, TRUE, FALSE, nullptr);
  }
  ~Connection() {
    Close();
    if (io_event_) CloseHandle(io_event_);
  }

  void Log(const std::string& line) const {
    if (c_.log) c_.log(line);
  }

  bool Open() {
    for (int i = 0; i < 10; ++i) {
      const std::wstring name = c_.pipe_base + std::to_wstring(i);
      HANDLE h = CreateFileW(name.c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING,
                             FILE_FLAG_OVERLAPPED, nullptr);
      if (h != INVALID_HANDLE_VALUE) {
        pipe_ = h;
        return true;
      }
    }
    return false;
  }

  void Close() {
    if (pipe_ != INVALID_HANDLE_VALUE) {
      CancelIoEx(pipe_, nullptr);
      CloseHandle(pipe_);
      pipe_ = INVALID_HANDLE_VALUE;
    }
    buf_.clear();
  }

  bool IsOpen() const { return pipe_ != INVALID_HANDLE_VALUE; }

  // One overlapped read or write, waited for up to io_timeout_ms (or until Stop). False: the pipe is closed.
  bool Io(bool write, void* data, DWORD n, DWORD* done) {
    OVERLAPPED ov{};
    ov.hEvent = io_event_;
    ResetEvent(io_event_);
    BOOL ok = write ? WriteFile(pipe_, data, n, nullptr, &ov) : ReadFile(pipe_, data, n, nullptr, &ov);
    if (!ok && GetLastError() != ERROR_IO_PENDING) return Fail();
    HANDLE waits[2] = {io_event_, stop_};
    const DWORD w = WaitForMultipleObjects(2, waits, FALSE, static_cast<DWORD>(c_.io_timeout_ms));
    if (w != WAIT_OBJECT_0) {
      CancelIoEx(pipe_, &ov);
      GetOverlappedResult(pipe_, &ov, done, TRUE);  // (the cancel completes it; the buffer is ours again)
      if (w == WAIT_TIMEOUT) Log("the pipe did not answer in time");
      return Fail();
    }
    if (!GetOverlappedResult(pipe_, &ov, done, FALSE)) return Fail();
    return true;
  }

  bool Send(uint32_t op, const std::string& json) {
    std::string frame = EncodeFrame(op, json);
    size_t at = 0;
    while (at < frame.size()) {
      DWORD done = 0;
      if (!Io(true, frame.data() + at, static_cast<DWORD>(frame.size() - at), &done) || done == 0) return false;
      at += done;
    }
    return true;
  }

  // Reads what the pipe has (never waits for more). False: the pipe closed or the stream is bad.
  bool Fill() {
    DWORD avail = 0;
    if (!PeekNamedPipe(pipe_, nullptr, 0, nullptr, &avail, nullptr)) return Fail();
    while (avail > 0) {
      const DWORD want = avail > 65536 ? 65536 : avail;
      const size_t old = buf_.size();
      buf_.resize(old + want);
      DWORD done = 0;
      if (!Io(false, buf_.data() + old, want, &done)) return false;
      buf_.resize(old + done);
      avail -= done < avail ? done : avail;
      if (buf_.size() > 4 * static_cast<size_t>(kMaxFrameBytes)) return Fail();
    }
    return true;
  }

  // The next whole frame from what was read, if any.
  bool NextFrame(uint32_t* op, std::string* payload, bool* bad) {
    *bad = false;
    uint32_t len = 0;
    if (buf_.size() < kHeaderBytes) return false;
    if (!DecodeHeader(buf_.data(), buf_.size(), op, &len)) {
      *bad = true;
      return false;
    }
    if (buf_.size() < kHeaderBytes + len) return false;
    payload->assign(reinterpret_cast<const char*>(buf_.data()) + kHeaderBytes, len);
    buf_.erase(buf_.begin(), buf_.begin() + kHeaderBytes + len);
    return true;
  }

 private:
  bool Fail() {
    Close();
    return false;
  }

  const ClientConfig& c_;
  HANDLE stop_;
  HANDLE io_event_ = nullptr;
  HANDLE pipe_ = INVALID_HANDLE_VALUE;
  std::vector<uint8_t> buf_;
};

bool Stopping(HANDLE stop, int wait_ms) { return WaitForSingleObject(stop, static_cast<DWORD>(wait_ms)) == WAIT_OBJECT_0; }

// What one frame means. Returns false when the connection must end.
enum class Got { kNothing, kReady, kEnd };

Got Handle(Connection& conn, const ClientConfig& c, uint32_t op, const std::string& payload) {
  switch (op) {
    case kOpPing:
      return conn.Send(kOpPong, payload) ? Got::kNothing : Got::kEnd;
    case kOpPong:
      return Got::kNothing;
    case kOpClose: {
      Incoming in;
      ParseIncoming(payload, &in);
      conn.Log("Discord closed the connection (code " + std::to_string(in.code) + ": " + in.message + ")");
      return Got::kEnd;
    }
    case kOpFrame: {
      Incoming in;
      if (!ParseIncoming(payload, &in)) {
        conn.Log("a message from Discord was not JSON; ignored");
        return Got::kNothing;
      }
      if (in.cmd == "DISPATCH" && in.evt == "READY") return Got::kReady;
      if (in.cmd == "DISPATCH" && in.evt == "ACTIVITY_JOIN") {
        if (c.on_join) c.on_join(in.secret);
        return Got::kNothing;
      }
      if (in.evt == "ERROR")
        conn.Log("Discord refused " + (in.cmd.empty() ? std::string("a request") : in.cmd) + " (code " +
                 std::to_string(in.code) + ": " + in.message + ")");
      return Got::kNothing;
    }
    default:
      conn.Log("Discord sent an unknown frame (op " + std::to_string(op) + "); reconnecting");
      return Got::kEnd;
  }
}

// Reads every whole frame waiting. kEnd: the connection is over.
Got Drain(Connection& conn, const ClientConfig& c) {
  if (!conn.Fill()) return Got::kEnd;
  Got result = Got::kNothing;
  uint32_t op;
  std::string payload;
  bool bad = false;
  while (conn.NextFrame(&op, &payload, &bad)) {
    const Got g = Handle(conn, c, op, payload);
    if (g == Got::kEnd) return Got::kEnd;
    if (g == Got::kReady) result = Got::kReady;
    if (!conn.IsOpen()) return Got::kEnd;
  }
  if (bad) {
    conn.Log("Discord sent a frame over 64 KiB; reconnecting");
    return Got::kEnd;
  }
  return result;
}

void Session(const ClientConfig& c, HANDLE stop, bool* said_absent) {
  Connection conn(c, stop);
  if (!conn.Open()) {
    if (!*said_absent) conn.Log("Discord is not running (no discord-ipc pipe); trying again now and then");
    *said_absent = true;
    return;
  }
  *said_absent = false;
  if (!conn.Send(kOpHandshake, HandshakeJson(c.app_id))) return;
  // READY within 10 s
  const auto asked = Clock::now();
  for (;;) {
    const Got g = Drain(conn, c);
    if (g == Got::kEnd) return;
    if (g == Got::kReady) break;
    if (MsSince(asked) > 10000) {
      conn.Log("Discord did not answer the handshake");
      return;
    }
    if (Stopping(stop, 50)) return;
  }
  G().ready.store(true);
  conn.Log("connected to Discord");
  uint64_t nonce = 0;
  auto next_nonce = [&] { return "hod-" + std::to_string(++nonce); };
  if (!conn.Send(kOpFrame, SubscribeJson("ACTIVITY_JOIN", next_nonce()))) return;

  bool sent = false;
  Presence last;
  auto last_send = Clock::now() - std::chrono::hours(1);
  auto last_poll = last_send;
  while (!Stopping(stop, 100)) {
    if (Drain(conn, c) == Got::kEnd) return;
    if (MsSince(last_poll) < c.poll_ms) continue;
    last_poll = Clock::now();
    const Presence p = c.presence ? c.presence() : Presence();
    if (sent && p == last) continue;
    if (MsSince(last_send) < c.min_update_ms) continue;  // (asked again at the next poll)
    if (!conn.Send(kOpFrame, SetActivityJson(p, c.pid, next_nonce()))) return;
    last = p;
    sent = true;
    last_send = Clock::now();
  }
}

void Run(ClientConfig c, HANDLE stop) {
  // A line repeated by every retry (a refused app id every 15 s) is logged once until something else is said.
  if (c.log) {
    auto out = c.log;
    auto last = std::make_shared<std::string>();
    c.log = [out, last](const std::string& line) {
      if (line == *last) return;
      *last = line;
      out(line);
    };
  }
  bool said_absent = false;
  for (;;) {
    Session(c, stop, &said_absent);
    if (G().ready.exchange(false) && c.log) c.log("the Discord connection ended");
    if (Stopping(stop, c.retry_ms)) return;
  }
}

}  // namespace

bool StartClient(const ClientConfig& config) {
  if (!ValidAppId(config.app_id)) return false;
  StopClient();
  auto& g = G();
  std::lock_guard lock(g.mu);
  g.stop_event = CreateEventW(nullptr, TRUE, FALSE, nullptr);
  if (!g.stop_event) return false;
  g.thread = std::thread(Run, config, g.stop_event);
  return true;
}

void StopClient() {
  auto& g = G();
  std::lock_guard lock(g.mu);
  if (g.stop_event) SetEvent(g.stop_event);
  if (g.thread.joinable()) g.thread.join();
  if (g.stop_event) {
    CloseHandle(g.stop_event);
    g.stop_event = nullptr;
  }
  g.ready.store(false);
}

bool ClientReady() { return G().ready.load(); }

}  // namespace online::discord

#else  // !_WIN32

// No Discord yet: Linux has the same protocol on a Unix socket, Android nothing to connect to (PLATFORMS_PLAN.md §2.1).
namespace online::discord {

bool StartClient(const ClientConfig&) { return false; }
void StopClient() {}
bool ClientReady() { return false; }

}  // namespace online::discord

#endif
