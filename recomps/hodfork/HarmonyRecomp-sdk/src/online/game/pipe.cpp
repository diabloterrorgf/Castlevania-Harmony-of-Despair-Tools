// OpenHoD online (F7.4): the pipe to the Mod Loader (pipe.h).

#include "pipe.h"

#include <atomic>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <deque>
#include <memory>
#include <mutex>
#include <thread>

namespace online::game::pipe {

namespace local = hod::platform::local;

namespace {

constexpr int kPollMs = 250;
constexpr int kHelloTimeoutMs = 5000;
constexpr int kWriteTimeoutMs = 1000;
constexpr size_t kMaxLine = 512 * 1024;  // a client line longer than this is dropped with the client (F7.5 ctl lines
                                         // carry up to 256 KB as base64)
constexpr size_t kMaxQueuedBytes = 16 * 1024 * 1024;  // lines for a helloed client; past it new lines are dropped

struct State {
  std::mutex mu;
  std::deque<std::string> queue;  // lines for the client (without '\n')
  size_t queued_bytes = 0;
  bool helloed = false;           // a client is connected and said hello (guarded by mu)
  Config config;
  std::thread thread;
  std::atomic<bool> running{false};
  local::Signal stop{true};
  local::Signal wake{false};
};

State& S() {
  static State* s = new State();  // never destroyed
  return *s;
}

// `client_only`: only for a client that said hello (F7.5 ctl lines: nobody else could use them).
bool Enqueue(std::string line, bool client_only = false) {
  {
    std::lock_guard lock(S().mu);
    auto& s = S();
    if (s.helloed) {
      if (s.queued_bytes + line.size() > kMaxQueuedBytes) return false;  // the client stopped reading
    } else {
      if (client_only) return false;
      // Kept until a client said hello (notices from the start reach a Mod Loader that connects later).
      if (s.queue.size() > 256) {  // nobody reading: the oldest go
        s.queued_bytes -= s.queue.front().size();
        s.queue.pop_front();
      }
    }
    s.queued_bytes += line.size();
    s.queue.push_back(std::move(line));
  }
  S().wake.Set();
  return true;
}

// Skips spaces; true when s[i] is `c` (and moves past it).
bool Eat(const std::string& s, size_t* i, char c) {
  while (*i < s.size() && std::isspace(static_cast<unsigned char>(s[*i]))) ++*i;
  if (*i < s.size() && s[*i] == c) {
    ++*i;
    return true;
  }
  return false;
}

// A JSON string at s[i] (after spaces): its text with \" \\ \/ \n \t \r unescaped. \u is refused (ids are ASCII).
bool ReadString(const std::string& s, size_t* i, std::string* out) {
  if (!Eat(s, i, '"')) return false;
  out->clear();
  while (*i < s.size()) {
    char c = s[(*i)++];
    if (c == '"') return true;
    if (c == '\\') {
      if (*i >= s.size()) return false;
      char e = s[(*i)++];
      if (e == 'n') c = '\n';
      else if (e == 't') c = '\t';
      else if (e == 'r') c = '\r';
      else if (e == '"' || e == '\\' || e == '/') c = e;
      else return false;
    }
    out->push_back(c);
  }
  return false;
}

// {"<key>": <value>} with one member; `value_at` is where the value starts.
bool OneMember(const std::string& line, const char* key, size_t* value_at) {
  size_t i = 0;
  std::string k;
  if (!Eat(line, &i, '{') || !ReadString(line, &i, &k) || k != key || !Eat(line, &i, ':')) return false;
  *value_at = i;
  return true;
}

bool EndsObject(const std::string& line, size_t i) {
  if (!Eat(line, &i, '}')) return false;
  while (i < line.size() && std::isspace(static_cast<unsigned char>(line[i]))) ++i;
  return i == line.size();
}

// Writes one line; false when the client is gone or a piece of it waited a second (the client stopped reading: a long
// F7.5 ctl line only needs the client to keep reading, not to read it at once).
bool WriteLine(local::Stream& stream, const std::string& line) { return stream.WriteAll(line + "\n", kWriteTimeoutMs); }

// Serves one connected client until it goes, says something wrong, or Stop().
void Serve(local::Stream& stream) {
  auto& s = S();
  std::string pending;
  std::string last_state;
  bool helloed = false;
  const auto connected_at = std::chrono::steady_clock::now();
  for (;;) {
    stream.Wait(s.stop, s.wake, kPollMs);
    if (s.stop.WaitMs(0)) break;  // Stop()
    const local::Io read = stream.Read(&pending);
    if (read == local::Io::kGone) break;
    if (read == local::Io::kDone) {
      bool drop = false;
      for (size_t nl; (nl = pending.find('\n')) != std::string::npos;) {
        std::string line = pending.substr(0, nl);
        pending.erase(0, nl + 1);
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        if (!helloed) {
          std::string id;
          if (!ParseHello(line, &id) || s.config.launch_id.empty() || id != s.config.launch_id) {
            drop = true;  // launcher spec §3.3: a wrong or missing hello drops the client
            break;
          }
          helloed = true;
          std::lock_guard lock(s.mu);
          s.helloed = true;
        } else if (ParseLeave(line)) {
          if (s.config.on_leave) s.config.on_leave();
        } else if (std::string value; ParseStringMember(line, "ctl", &value)) {
          if (s.config.on_ctl) s.config.on_ctl(value);
        } else if (ParseStringMember(line, "who", &value)) {
          if (s.config.on_who) s.config.on_who(value);
        }
      }
      if (drop || pending.size() > kMaxLine) break;
    }
    if (!helloed) {
      if (std::chrono::steady_clock::now() - connected_at > std::chrono::milliseconds(kHelloTimeoutMs)) break;
      continue;
    }
    if (s.config.on_poll) s.config.on_poll();
    // State on change, then the queued notices.
    if (s.config.state) {
      std::string state = s.config.state();
      if (!state.empty() && state != last_state) {
        if (!WriteLine(stream, state)) break;
        last_state = std::move(state);
      }
    }
    std::deque<std::string> out;
    {
      std::lock_guard lock(s.mu);
      out.swap(s.queue);
      s.queued_bytes = 0;
    }
    bool ok = true;
    for (auto& line : out)
      if (!(ok = WriteLine(stream, line))) break;
    if (!ok) break;
  }
  {
    std::lock_guard lock(s.mu);
    s.helloed = false;
  }
}

void Run(std::unique_ptr<local::Listener> listener) {
  auto& s = S();
  while (s.running.load())
    if (auto stream = listener->Accept(s.stop)) Serve(*stream);
}

}  // namespace

std::string Quote(const std::string& text) {
  std::string out = "\"";
  for (unsigned char c : text) {
    switch (c) {
      case '"': out += "\\\""; break;
      case '\\': out += "\\\\"; break;
      case '\n': out += "\\n"; break;
      case '\r': out += "\\r"; break;
      case '\t': out += "\\t"; break;
      default:
        if (c < 0x20) {
          char buf[8];
          std::snprintf(buf, sizeof(buf), "\\u%04x", c);
          out += buf;
        } else {
          out += static_cast<char>(c);  // UTF-8 passes through
        }
    }
  }
  return out + "\"";
}

bool ParseHello(const std::string& line, std::string* id) {
  size_t i;
  std::string v;
  if (!OneMember(line, "hello", &i) || !ReadString(line, &i, &v) || !EndsObject(line, i)) return false;
  *id = v;
  return true;
}

bool ParseStringMember(const std::string& line, const char* key, std::string* value) {
  size_t i;
  std::string v;
  if (!OneMember(line, key, &i) || !ReadString(line, &i, &v) || !EndsObject(line, i)) return false;
  *value = std::move(v);
  return true;
}

bool ParseLeave(const std::string& line) {
  size_t i;
  if (!OneMember(line, "leave", &i)) return false;
  while (i < line.size() && std::isspace(static_cast<unsigned char>(line[i]))) ++i;
  if (line.compare(i, 4, "true") != 0) return false;
  return EndsObject(line, i + 4);
}

void Notice(const std::string& text) { Enqueue("{\"notice\": " + Quote(text) + "}"); }
void Refused(const std::string& reason) { Enqueue("{\"refused\": " + Quote(reason) + "}"); }
void HostMods(const std::string& list) { Enqueue("{\"mods_differ\": " + Quote(list) + "}"); }
bool SendLine(const std::string& line) { return Enqueue(line, true); }

bool Start(const Config& config, std::string* error) {
  auto& s = S();
  Stop();
  s.config = config;
  if (!s.stop.ok() || !s.wake.ok()) {
    if (error) *error = "no stop or wake signal";
    return false;
  }
  local::ListenOptions options;
  options.single = true;
  auto listener = local::Listen(config.address, options, error);
  if (!listener) return false;
  s.stop.Reset();
  s.running.store(true);
  s.thread = std::thread(Run, std::move(listener));
  return true;
}

void Stop() {
  auto& s = S();
  if (!s.running.exchange(false)) return;
  s.stop.Set();
  if (s.thread.joinable()) s.thread.join();
}

}  // namespace online::game::pipe
