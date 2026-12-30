// OpenHoD: software pads, the stream and the pads' states (feed.h).
#include "feed.h"

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <utility>

#if defined(_WIN32)
#include <process.h>
#else
#include <unistd.h>
#endif

#include "../api/json.h"

namespace hod::softpad {

namespace local = platform::local;
using api::json::Value;

namespace {

constexpr int kTryAgainMs = 250;
constexpr int kWriteMs = 1000;
constexpr size_t kMaxLine = 256 * 1024;

int ProcessId() {
#if defined(_WIN32)
  return _getpid();
#else
  return static_cast<int>(getpid());
#endif
}

// A whole number from lo to hi in a field; missing counts as 0.
bool Field(const Value& v, const char* key, int64_t lo, int64_t hi, int64_t* out) {
  const Value* f = v.Find(key);
  *out = 0;
  if (!f) return true;
  if (!f->is_integer() || f->as_int() < lo || f->as_int() > hi) return false;
  *out = f->as_int();
  return true;
}

int64_t Reach(int16_t x, int16_t y) { return int64_t{x} * x + int64_t{y} * y; }

}  // namespace

bool ParseAddress(const std::string& text, local::Address* out) {
#if defined(_WIN32)
  constexpr std::string_view kPipe = "pipe:\\\\.\\pipe\\openhod-pad-";
  if (text.size() > kPipe.size() && text.compare(0, kPipe.size(), kPipe) == 0) {
    *out = {local::Address::Kind::kPipe, text.substr(5)};
    return true;
  }
#endif
  constexpr std::string_view kSocket = "socket:";
  if (text.size() > kSocket.size() && text.compare(0, kSocket.size(), kSocket) == 0) {
    *out = {local::Address::Kind::kSocket, text.substr(kSocket.size())};
    return true;
  }
  return false;
}

bool ParseLine(std::string_view line, uint64_t* seq, std::vector<Pad>* pads) {
  Value v;
  std::string error;
  if (!api::json::Parse(line, &v, &error, 4, kMaxLine) || !v.is_object()) return false;
  const Value* s = v.Find("seq");
  const Value* list = v.Find("pads");
  if (!s || !s->is_integer() || s->as_int() < 0 || !list || !list->is_array()) return false;
  std::vector<Pad> out;
  for (const Value& p : list->items()) {
    int64_t id, b, lt, rt, lx, ly, rx, ry;
    if (!p.is_object() || !p.Find("id") || !Field(p, "id", 1, 0x7FFFFFFF, &id) || !Field(p, "b", 0, 0xFFFF, &b) ||
        !Field(p, "lt", 0, 255, &lt) || !Field(p, "rt", 0, 255, &rt) || !Field(p, "lx", -32768, 32767, &lx) ||
        !Field(p, "ly", -32768, 32767, &ly) || !Field(p, "rx", -32768, 32767, &rx) ||
        !Field(p, "ry", -32768, 32767, &ry))
      return false;
    for (const Pad& other : out)
      if (other.id == static_cast<uint32_t>(id)) return false;
    Pad pad;
    pad.id = static_cast<uint32_t>(id);
    pad.state = {static_cast<uint16_t>(b), static_cast<uint8_t>(lt), static_cast<uint8_t>(rt), static_cast<int16_t>(lx),
                 static_cast<int16_t>(ly), static_cast<int16_t>(rx), static_cast<int16_t>(ry)};
    out.push_back(pad);
  }
  *seq = static_cast<uint64_t>(s->as_int());
  *pads = std::move(out);
  return true;
}

void Feed::Start(local::Address address, int instance, void (*log)(const char* line)) {
  Stop();
  stop_.Reset();
  {
    std::lock_guard<std::mutex> lock(mutex_);
    has_first_ = false;
  }
  thread_ = std::thread([this, address = std::move(address), instance, log] { Run(address, instance, log); });
}

void Feed::Stop() {
  stop_.Set();
  if (thread_.joinable()) thread_.join();
}

bool Feed::WaitFirst(int ms) {
  std::unique_lock<std::mutex> lock(mutex_);
  return first_.wait_for(lock, std::chrono::milliseconds(ms), [&] { return has_first_; });
}

uint64_t Feed::Revision() const {
  std::lock_guard<std::mutex> lock(mutex_);
  return revision_;
}

std::vector<uint32_t> Feed::Ids() const {
  std::lock_guard<std::mutex> lock(mutex_);
  std::vector<uint32_t> ids;
  for (const Held& h : pads_) ids.push_back(h.pad.id);
  return ids;
}

Feed::Held* Feed::Find(uint32_t id) {
  for (Held& h : pads_)
    if (h.pad.id == id) return &h;
  return nullptr;
}

bool Feed::Read(uint32_t id, State* out) const {
  std::lock_guard<std::mutex> lock(mutex_);
  const Held* h = const_cast<Feed*>(this)->Find(id);
  if (h) *out = h->pad.state;
  return h != nullptr;
}

uint16_t Feed::TakePresses(uint32_t id) {
  std::lock_guard<std::mutex> lock(mutex_);
  Held* h = Find(id);
  return h ? std::exchange(h->presses, uint16_t{0}) : uint16_t{0};
}

bool Feed::TakeExtremes(uint32_t id, State* out) {
  std::lock_guard<std::mutex> lock(mutex_);
  Held* h = Find(id);
  if (!h || !h->moved) return false;
  *out = std::exchange(h->extremes, State{});
  h->moved = false;
  return true;
}

void Feed::Apply(const std::vector<Pad>& pads) {
  std::lock_guard<std::mutex> lock(mutex_);
  std::vector<Held> now;
  bool changed = pads.size() != pads_.size();
  for (const Pad& p : pads) {
    const Held* old = Find(p.id);
    changed = changed || !old;
    Held h = old ? *old : Held{};
    h.presses |= static_cast<uint16_t>(p.state.buttons & ~h.pad.state.buttons);
    h.pad = p;
    if (Reach(p.state.lx, p.state.ly) > Reach(h.extremes.lx, h.extremes.ly))
      h.extremes.lx = p.state.lx, h.extremes.ly = p.state.ly;
    if (Reach(p.state.rx, p.state.ry) > Reach(h.extremes.rx, h.extremes.ry))
      h.extremes.rx = p.state.rx, h.extremes.ry = p.state.ry;
    h.extremes.lt = std::max(h.extremes.lt, p.state.lt);
    h.extremes.rt = std::max(h.extremes.rt, p.state.rt);
    h.moved = true;
    now.push_back(h);
  }
  pads_ = std::move(now);
  if (changed) ++revision_;
}

const char* Feed::Serve(local::Stream& stream) {
  std::string in;
  for (;;) {
    if (stop_.WaitMs(0)) return "the game ends";
    const local::Io got = stream.Read(&in);
    if (got == local::Io::kGone) return "the server closed it";
    if (got == local::Io::kPending) {
      stream.Wait(stop_, wake_, 250);
      continue;
    }
    bool any = false;
    uint64_t seq = 0;
    size_t at = 0;
    for (size_t end; (end = in.find('\n', at)) != std::string::npos; at = end + 1) {
      std::vector<Pad> pads;
      if (!ParseLine(std::string_view(in).substr(at, end - at), &seq, &pads)) return "a line that is no pad state";
      Apply(pads);
      any = true;
    }
    in.erase(0, at);
    if (in.size() > kMaxLine) return "a line without an end";
    if (!any) continue;
    {
      std::lock_guard<std::mutex> lock(mutex_);
      has_first_ = true;
    }
    first_.notify_all();
    if (!stream.WriteAll("{\"ack\":" + std::to_string(seq) + "}\n", kWriteMs)) return "the server takes no answer";
  }
}

void Feed::Run(local::Address address, int instance, void (*log)(const char* line)) {
  bool said = false;   // (a server that is not there is told once, not four times a second)
  while (!stop_.WaitMs(0)) {
    const auto stream = local::Connect(address, 0);
    if (!stream) {
      if (!said && log) log("software pads: the pad server does not answer yet");
      said = true;
      stop_.WaitMs(kTryAgainMs);
      continue;
    }
    const char* why = "the server takes no hello";
    if (stream->WriteAll("{\"softpad\":1,\"instance\":" + std::to_string(instance) + ",\"pid\":" + std::to_string(ProcessId()) +
                             "}\n", kWriteMs)) {
      if (log) log("software pads: connected to the pad server");
      why = Serve(*stream);
    }
    Apply({});   // (never a button held by a server that is gone)
    if (log) log((std::string("software pads: every pad unplugged (") + why + ")").c_str());
    said = true;
    stop_.WaitMs(kTryAgainMs);
  }
}

}  // namespace hod::softpad
