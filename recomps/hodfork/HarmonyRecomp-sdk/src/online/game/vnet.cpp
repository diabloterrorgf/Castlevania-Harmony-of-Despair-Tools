// OpenHoD online (F7.2): the game's virtual network over the mesh. See vnet.h.

#include "vnet.h"

#include "faults.h"

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <map>
#include <memory>
#include <mutex>
#include <random>
#include <thread>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

namespace online::vnet {
namespace {

constexpr size_t kPortPrefix = 4;

std::string Env(const char* name) {
#if defined(_WIN32)
  char* value = nullptr;
  size_t size = 0;
  std::string out;
  if (_dupenv_s(&value, &size, name) == 0 && value) out = value;
  std::free(value);
  return out;
#else
  const char* value = std::getenv(name);
  return value ? value : "";
#endif
}

struct State {
  std::mutex mu;  // guards everything below except `mesh` (which has its own locks)
  std::unique_ptr<link::Link> owned_link;
  link::Link* link = nullptr;
  std::shared_ptr<mesh::Mesh> mesh;  // shared: a hook on a game thread keeps it alive across Stop()
  Options options;
  mesh::PeerId self_id = 0;
  std::string key;
  std::map<uint16_t, std::shared_ptr<Handler>> listeners;
  std::map<uint8_t, std::shared_ptr<AppHandler>> app_handlers;
  std::shared_ptr<std::function<void()>> tick;
  std::map<int, std::shared_ptr<std::function<void()>>> roster;  // by slot (SetRosterHook: 0; the side channel: 1)
  std::shared_ptr<std::function<void(const std::string&)>> notice_sink;
  std::shared_ptr<std::function<void(const std::string&)>> refused_sink;
  std::function<std::string(const mesh::modmatch::Diff&, bool)> mods_text;
  std::function<void(const std::string&)> host_mods_sink;
  bool manual_pump = false;

  // R1 H9 test faults (faults.h): outgoing game datagrams held for a delay, sent by the pump (FlushHeld).
  faults::Engine faults;
  std::atomic<bool> faults_on{false};
  struct Held {
    uint32_t dst;
    std::vector<uint8_t> bytes;
  };
  std::mutex held_mu;
  std::multimap<uint64_t, Held> held;
  // rdelay: reliable side-channel messages (channel byte included) in sending order; each waits for the ones before it.
  struct HeldApp {
    uint64_t release;
    Held msg;
  };
  std::deque<HeldApp> held_app;

  std::thread pump;
  std::atomic<bool> running{false};
  std::mutex session_mu;
  std::condition_variable session_cv;
};

State& S() {
  static State* s = new State();  // never destroyed: hooks may run during process exit
  return *s;
}

std::shared_ptr<Handler> FindListener(uint16_t port) {
  std::lock_guard lock(S().mu);
  auto it = S().listeners.find(port);
  return it == S().listeners.end() ? nullptr : it->second;
}

std::shared_ptr<AppHandler> FindApp(uint8_t channel) {
  std::lock_guard lock(S().mu);
  auto it = S().app_handlers.find(channel);
  return it == S().app_handlers.end() ? nullptr : it->second;
}

void Notice(const std::string& text) {
  std::shared_ptr<std::function<void(const std::string&)>> sink;
  {
    std::lock_guard lock(S().mu);
    sink = S().notice_sink;
  }
  if (sink && *sink) (*sink)(text);
}

void Refused(const std::string& text) {
  std::shared_ptr<std::function<void(const std::string&)>> sink;
  {
    std::lock_guard lock(S().mu);
    sink = S().refused_sink;
  }
  if (sink && *sink) (*sink)(text);
}

void OnGame(uint32_t from, const uint8_t* data, size_t size) {
  if (size < kPortPrefix) return;
  const uint16_t src_port = static_cast<uint16_t>(data[0] | (data[1] << 8));
  const uint16_t dst_port = static_cast<uint16_t>(data[2] | (data[3] << 8));
  if (auto h = FindListener(dst_port); h && *h) (*h)(from, src_port, data + kPortPrefix, size - kPortPrefix);
}

void OnApp(uint32_t from, const uint8_t* data, size_t size) {
  if (size < 1) return;
  if (auto h = FindApp(data[0]); h && *h) (*h)(from, data + 1, size - 1);
}

void OnRoster() {
  S().session_cv.notify_all();
  std::vector<std::shared_ptr<std::function<void()>>> hooks;
  {
    std::lock_guard lock(S().mu);
    for (auto& [slot, h] : S().roster) hooks.push_back(h);
  }
  for (auto& h : hooks)
    if (h && *h) (*h)();
}

uint64_t NowMs() {
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
                                   std::chrono::steady_clock::now().time_since_epoch())
                                   .count());
}

std::shared_ptr<mesh::Mesh> MeshPtr();

// Held (delayed) datagrams whose time has come, in release order.
void FlushHeld() {
  if (!S().faults_on.load(std::memory_order_acquire)) return;
  std::vector<State::Held> due, due_app;
  {
    std::lock_guard lock(S().held_mu);
    const uint64_t now = NowMs();
    auto& h = S().held;
    while (!h.empty() && h.begin()->first <= now) {
      due.push_back(std::move(h.begin()->second));
      h.erase(h.begin());
    }
    auto& a = S().held_app;
    while (!a.empty() && a.front().release <= now) {
      due_app.push_back(std::move(a.front().msg));
      a.pop_front();
    }
  }
  if (due.empty() && due_app.empty()) return;
  if (auto m = MeshPtr()) {
    for (auto& d : due) m->SendGame(d.dst, d.bytes.data(), d.bytes.size());
    for (auto& d : due_app) m->SendApp(d.dst, d.bytes.data(), d.bytes.size());  // (a member gone meanwhile gets nothing)
  }
}

void Tick() {
  FlushHeld();
  std::shared_ptr<std::function<void()>> tick;
  {
    std::lock_guard lock(S().mu);
    tick = S().tick;
  }
  if (tick && *tick) (*tick)();
}

std::shared_ptr<mesh::Mesh> MeshPtr() {
  std::lock_guard lock(S().mu);
  return S().mesh;
}

void PumpThread() {
#if defined(_WIN32)
  // About 0.5 ms between polls. Sleep(1) runs 1.5-2 ms on Windows (F7_ONLINE.md status, loopback measurement).
  HANDLE timer = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS);
  if (!timer) timer = CreateWaitableTimerExW(nullptr, nullptr, 0, TIMER_ALL_ACCESS);
#endif
  while (S().running.load(std::memory_order_acquire)) {
    if (auto m = MeshPtr()) m->Pump();
    Tick();
#if defined(_WIN32)
    if (timer) {
      LARGE_INTEGER due;
      due.QuadPart = -5000;  // 0.5 ms, relative, in 100 ns units
      if (SetWaitableTimer(timer, &due, 0, nullptr, nullptr, FALSE)) {
        WaitForSingleObject(timer, 5);
        continue;
      }
    }
#endif
    std::this_thread::sleep_for(std::chrono::microseconds(500));
  }
#if defined(_WIN32)
  if (timer) CloseHandle(timer);
#endif
}

std::string Trim(std::string s) {
  while (!s.empty() && (s.back() == ' ' || s.back() == '\r' || s.back() == '\n' || s.back() == '\t')) s.pop_back();
  size_t i = 0;
  while (i < s.size() && (s[i] == ' ' || s[i] == '\t')) ++i;
  return s.substr(i);
}

}  // namespace

Options OptionsFromEnvironment() {
  Options o;
  const std::string mode = Trim(Env("HOD_ONLINE"));
  if (mode == "ip-host") o.mode = Mode::kIpHost;
  if (mode == "ip-join") o.mode = Mode::kIpJoin;
  o.join = Trim(Env("HOD_JOIN"));
  if (auto port = Trim(Env("HOD_PORT")); !port.empty()) {
    char* end = nullptr;
    unsigned long v = std::strtoul(port.c_str(), &end, 10);
    if (end && *end == 0 && v > 0 && v < 65536) o.port = static_cast<uint16_t>(v);
  }
  o.name = Trim(Env("HOD_NAME"));
  o.modset = Trim(Env("HOD_MODSET"));
  o.advertise = Trim(Env("HOD_ADVERTISE"));
  return o;
}

mesh::PeerId LoadOrMakeIpPeerId(const std::filesystem::path& id_file, const std::filesystem::path& second) {
  constexpr mesh::PeerId kIpTop = 0xFEull << 56;
  for (const auto& file : {id_file, second}) {
    if (file.empty()) continue;
    std::ifstream in(file);
    std::string text;
    if (in && std::getline(in, text)) {
      text = Trim(text);
      char* end = nullptr;
      unsigned long long v = std::strtoull(text.c_str(), &end, 16);
      if (end && *end == 0 && (v >> 56) == 0xFE && (v & 0x00FFFFFFFFFFFFFFull) != 0) return v;
    }
  }
  std::random_device rd;
  mesh::PeerId id = 0;
  while ((id & 0x00FFFFFFFFFFFFFFull) == 0)
    id = kIpTop | ((static_cast<uint64_t>(rd()) << 32 | rd()) & 0x00FFFFFFFFFFFFFFull);
  char buf[32];
  std::snprintf(buf, sizeof(buf), "%016llX\n", static_cast<unsigned long long>(id));
  for (const auto& file : {id_file, second}) {
    if (file.empty()) continue;
    std::ofstream out(file, std::ios::trunc);
    if (out && out << buf && out.flush()) break;
  }
  return id;
}

bool Start(const Options& options, const mesh::Admission& admission, link::Link* link, std::string* error) {
  auto& s = S();
  if (options.mode == Mode::kOff) {
    if (error) *error = "online is off";
    return false;
  }
  Stop();
  std::string host_address, key;
  const bool steam = options.mode == Mode::kSteamHost || options.mode == Mode::kSteamJoin;
  if (options.mode == Mode::kIpJoin && !mesh::ParseJoinString(options.join, &host_address, &key)) {
    if (error) *error = "not a join string (ip:port#KEY): " + options.join;
    return false;
  }
  if (steam && (!link || link->kind() != link::Kind::kSteam || options.steam_id == 0)) {
    if (error) *error = "Steam mode needs the Steam link and our SteamID";
    return false;
  }
  const bool code = IsCode(options.mode);
  if (code && (!link || link->kind() != link::Kind::kCode || options.room_key.empty())) {
    if (error) *error = "a room by code needs its link and its key";
    return false;
  }
  if (options.mode == Mode::kCodeJoin) host_address = "code:1", key = options.room_key;
  if (options.mode == Mode::kSteamJoin) host_address = options.join;  // "steam:<host id>", no key
  std::unique_ptr<link::Link> owned;
  if (!link) {
    owned = link::CreateGnsLink(error);
    if (!owned) return false;
    link = owned.get();
  }
  std::function<std::string(const mesh::modmatch::Diff&, bool)> mods_text;
  std::function<void(const std::string&)> host_mods_sink;
  {
    std::lock_guard lock(s.mu);
    mods_text = s.mods_text;
    host_mods_sink = s.host_mods_sink;
  }
  auto m = std::make_shared<mesh::Mesh>(mesh::Callbacks{
      &OnGame, &OnApp, &OnRoster, [](const std::string& n) { Notice(n); },
      [](const std::string& r) { Refused(r); }, std::move(mods_text), std::move(host_mods_sink), options.put_out});
  mesh::Config cfg;
  cfg.self_id = steam ? options.steam_id : LoadOrMakeIpPeerId(options.id_file, options.id_file_second);
  cfg.name = options.name.empty() ? std::string("Player") : options.name;
  cfg.admission = admission;
  cfg.kind = steam ? link::Kind::kSteam : code ? link::Kind::kCode : link::Kind::kIp;
  if (code) cfg.direct_timeout_ms = 10000;  // (two places at the relay, and the messages about them over the server)
  cfg.listen_port = options.port;
  cfg.reachable = !steam && !code && !options.advertise.empty();
  cfg.advertised_host = steam || code ? std::string() : options.advertise;
  cfg.advertised_port = options.advertise_port;
  cfg.steam_admit = options.steam_admit;
  cfg.steam_welcome = options.steam_welcome;
  cfg.steam_seats = options.steam_seats;
  cfg.allows_direct = steam && options.steam_direct;
  bool ok;
  if (options.mode == Mode::kIpHost || options.mode == Mode::kSteamHost || options.mode == Mode::kCodeHost) {
    key = code ? options.room_key : mesh::MakeJoinKey();
    ok = m->Host(link, cfg, key, error);
  } else {
    ok = m->Join(link, cfg, host_address, key, error);
  }
  if (!ok) return false;
  {
    std::lock_guard lock(s.mu);
    s.owned_link = std::move(owned);
    s.link = link;
    s.mesh = std::move(m);
    s.options = options;
    s.self_id = cfg.self_id;
    s.key = key;
  }
  if (!s.manual_pump) {
    s.running.store(true, std::memory_order_release);
    s.pump = std::thread(PumpThread);
  }
  return true;
}

void Stop() {
  auto& s = S();
  if (s.running.exchange(false)) {
    if (s.pump.joinable()) s.pump.join();
  }
  std::shared_ptr<mesh::Mesh> m;
  std::unique_ptr<link::Link> owned;
  {
    std::lock_guard lock(s.mu);
    m = std::move(s.mesh);
    owned = std::move(s.owned_link);
    s.link = nullptr;
    s.key.clear();
    s.self_id = 0;
  }
  {
    std::lock_guard lock(s.held_mu);
    s.held.clear();
    s.held_app.clear();
  }
  if (m) m->Leave();
  m.reset();
  owned.reset();
  s.session_cv.notify_all();
}

void LeaveSession() {
  {
    std::lock_guard lock(S().held_mu);  // (held test-fault datagrams belong to the session we leave)
    S().held.clear();
    S().held_app.clear();
  }
  if (auto m = MeshPtr()) m->Leave();
  S().session_cv.notify_all();
}

bool Started() { return MeshPtr() != nullptr; }

bool InSession() {
  auto m = MeshPtr();
  return m && m->state() == mesh::State::kInSession;
}

std::string Failure() {
  auto m = MeshPtr();
  if (!m) return "";
  const auto st = m->state();
  if (st != mesh::State::kRefused && st != mesh::State::kLost) return "";
  const std::string why = m->refusal();
  return why.empty() ? std::string("left the game") : why;
}

bool JoinFailed() {
  auto m = MeshPtr();
  return m && m->state() == mesh::State::kRefused;
}

bool IsHost() {
  auto m = MeshPtr();
  return m && m->IsHost();
}

void SetRoomOpen(bool open) {
  if (auto m = MeshPtr()) m->SetOpen(open);
}

bool RoomOpen() {
  auto m = MeshPtr();
  return m && m->Open();
}

std::vector<std::string> ModTitles() {
  auto m = MeshPtr();
  return m ? m->ModTitles() : std::vector<std::string>();
}

std::string JoinString() {
  std::lock_guard lock(S().mu);
  auto& s = S();
  // A Steam host without IP joiners listens on no IP port: no join string (§4: it is never in lobby data either).
  if (!s.mesh || !s.mesh->IsHost() || !s.link || s.link->ListenPort() == 0) return "";
  const std::string ip = s.options.advertise.empty() ? std::string("127.0.0.1") : s.options.advertise;
  return ip + ":" + std::to_string(s.options.advertise_port ? s.options.advertise_port : s.link->ListenPort()) + "#" + s.key;
}

void SetAdvertise(const std::string& ip, uint16_t port) {
  std::lock_guard lock(S().mu);
  S().options.advertise = ip;
  S().options.advertise_port = port;
}

uint32_t SelfAddress() {
  auto m = MeshPtr();
  return m ? m->SelfAddress() : 0;
}

mesh::PeerId SelfId() {
  std::lock_guard lock(S().mu);
  return S().self_id;
}

std::string SelfName() {
  std::lock_guard lock(S().mu);
  return S().options.name.empty() ? std::string("Player") : S().options.name;
}

bool WaitForSession(int timeout_ms) {
  auto& s = S();
  std::unique_lock lock(s.session_mu);
  const auto joining = [] {
    auto m = MeshPtr();
    return m && m->state() == mesh::State::kJoining;
  };
  // (looked at again every 20 ms: a refusal tells nobody, and the pump's notify does not hold session_mu)
  const auto end = std::chrono::steady_clock::now() + std::chrono::milliseconds(timeout_ms);
  while (joining() && std::chrono::steady_clock::now() < end) s.session_cv.wait_for(lock, std::chrono::milliseconds(20));
  return InSession();
}

bool IsMember(uint32_t vaddr) {
  auto m = MeshPtr();
  mesh::Member member;
  return m && vaddr != 0 && m->FindByAddress(vaddr, &member);
}

std::vector<mesh::Member> Members() {
  auto m = MeshPtr();
  return m ? m->Members() : std::vector<mesh::Member>{};
}

uint32_t RouteOf(uint32_t vaddr) {
  auto m = MeshPtr();
  return m ? m->RouteConn(vaddr) : 0;
}

int PingMs(uint32_t vaddr) {
  auto m = MeshPtr();
  mesh::Member member;
  if (!m || !m->FindByAddress(vaddr, &member)) return -1;
  return vaddr == m->SelfAddress() ? 0 : member.ping_ms;
}

bool LinkInfo(uint32_t vaddr, link::ConnId* conn, link::Info* info) {
  std::shared_ptr<mesh::Mesh> m;
  link::Link* link;
  {
    std::lock_guard lock(S().mu);
    m = S().mesh;
    link = S().link;
  }
  *conn = m ? m->RouteConn(vaddr) : link::kNoConn;
  return *conn != link::kNoConn && link && link->GetInfo(*conn, info);
}

void Listen(uint16_t port, Handler handler) {
  std::lock_guard lock(S().mu);
  S().listeners[port] = std::make_shared<Handler>(std::move(handler));
}

void Unlisten(uint16_t port) {
  std::lock_guard lock(S().mu);
  S().listeners.erase(port);
}

bool Send(uint32_t dst, uint16_t src_port, uint16_t dst_port, const void* data, size_t size) {
  auto m = MeshPtr();
  if (!m || m->state() != mesh::State::kInSession) return false;
  if (dst == m->SelfAddress()) {
    if (auto h = FindListener(dst_port); h && *h) {
      (*h)(dst, src_port, static_cast<const uint8_t*>(data), size);
      return true;
    }
    return false;
  }
  thread_local std::vector<uint8_t> buf;
  buf.resize(kPortPrefix + size);
  buf[0] = static_cast<uint8_t>(src_port);
  buf[1] = static_cast<uint8_t>(src_port >> 8);
  buf[2] = static_cast<uint8_t>(dst_port);
  buf[3] = static_cast<uint8_t>(dst_port >> 8);
  if (size) std::memcpy(buf.data() + kPortPrefix, data, size);
  if (S().faults_on.load(std::memory_order_acquire)) {  // R1 H9 (kits only)
    uint64_t release = 0;
    const uint64_t now = NowMs();
    if (!S().faults.Decide(dst, now, &release)) return true;  // lost on the way, as UDP would: the send "worked"
    if (release > now) {
      std::lock_guard lock(S().held_mu);
      S().held.emplace(release, State::Held{dst, buf});
      return true;
    }
  }
  return m->SendGame(dst, buf.data(), buf.size());
}

void SetFaults(const faults::Config& config, uint64_t seed) {
  S().faults.Configure(config, seed);
  S().faults_on.store(config.Any(), std::memory_order_release);
}

faults::Engine& Faults() { return S().faults; }

bool DropDirect(uint32_t vaddr) {
  auto m = MeshPtr();
  return m && m->DropDirect(vaddr);
}

void SetAppHandler(uint8_t channel, AppHandler handler) {
  std::lock_guard lock(S().mu);
  if (handler)
    S().app_handlers[channel] = std::make_shared<AppHandler>(std::move(handler));
  else
    S().app_handlers.erase(channel);
}

bool SendApp(uint8_t channel, uint32_t dst, const void* data, size_t size) {
  auto m = MeshPtr();
  if (!m || m->state() != mesh::State::kInSession) return false;
  if (dst == m->SelfAddress()) {
    if (auto h = FindApp(channel); h && *h) {
      (*h)(dst, static_cast<const uint8_t*>(data), size);
      return true;
    }
    return false;
  }
  std::vector<uint8_t> buf(1 + size);
  buf[0] = channel;
  if (size) std::memcpy(buf.data() + 1, data, size);
  if (channel == kChannelNetsync && S().faults_on.load(std::memory_order_acquire)) {  // R1 H9 rdelay (kits only)
    const int kind = size ? static_cast<const uint8_t*>(data)[0] : -1;  // (side.cpp's framing: the side kind first)
    if (const int hold = S().faults.HoldReliable(dst, kind); hold > 0) {
      if (!IsMember(dst)) return false;
      std::lock_guard lock(S().held_mu);  // (the time is read under the lock: the queue stays in order)
      S().held_app.push_back({NowMs() + static_cast<uint64_t>(hold), State::Held{dst, std::move(buf)}});
      return true;
    }
  }
  return m->SendApp(dst, buf.data(), buf.size());
}

void SetTickHook(std::function<void()> hook) {
  std::lock_guard lock(S().mu);
  S().tick = std::make_shared<std::function<void()>>(std::move(hook));
}

void SetRosterHook(std::function<void()> hook) { SetRosterHookSlot(0, std::move(hook)); }

void SetRosterHookSlot(int slot, std::function<void()> hook) {
  std::lock_guard lock(S().mu);
  if (hook)
    S().roster[slot] = std::make_shared<std::function<void()>>(std::move(hook));
  else
    S().roster.erase(slot);
}

void SetManualPump(bool manual) {
  std::lock_guard lock(S().mu);
  S().manual_pump = manual;
}

void PumpOnce(uint64_t now_ms) {
  if (auto m = MeshPtr()) m->Pump(now_ms);
  Tick();
}

void SetNoticeSink(std::function<void(const std::string&)> sink) {
  std::lock_guard lock(S().mu);
  S().notice_sink = std::make_shared<std::function<void(const std::string&)>>(std::move(sink));
}

void PostNotice(const std::string& text) { Notice(text); }

void SetRefusedSink(std::function<void(const std::string&)> sink) {
  std::lock_guard lock(S().mu);
  S().refused_sink = std::make_shared<std::function<void(const std::string&)>>(std::move(sink));
}

void SetModsSinks(std::function<std::string(const mesh::modmatch::Diff&, bool)> text,
                  std::function<void(const std::string&)> host_list) {
  std::lock_guard lock(S().mu);
  S().mods_text = std::move(text);
  S().host_mods_sink = std::move(host_list);
}

}  // namespace online::vnet
