// OpenHoD online (F7.2): the game's own sockets, fully virtual over vnet (docs/research/F7_ONLINE.md §6, §10a in
// the HoD Tools repo).
//
// Ported from HarmonyRecomp's src/netplay/gamesock.cpp (Wrexxial and contributors, BSD-3-Clause; notice in
// OPENHOD.md). Changes: no native sockets at all (two game copies on one PC would both bind the VDP port), datagrams
// go through vnet, v0.14 SDK APIs, a pending receive completes on the pump thread as soon as its datagram arrives.
// Online off: every call goes to the SDK's own body (ONLINE_HOOK), as a stock v0.14 build.
//
// Why these imports are replaced at all (as in v0.8): the SDK's WSARecvFrom/WSAGetOverlappedResult/WSASendTo are not
// usable for a network game (no overlapped completion), and the game posts one overlapped receive per socket, waits
// on its event, then calls WSAGetOverlappedResult.

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <deque>
#include <map>
#include <mutex>
#include <thread>
#include <vector>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/object/event_object.h>
#include <rex/kernel/object/kernel_thread.h>
#include <rex/kernel/object/object_table.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/hook.h>
#include <rex/types.h>

#include "game.h"
#include "vnet.h"

namespace online::game::gamesock {
namespace {

constexpr uint32_t kStatusPending = 0x103;        // STATUS_PENDING in overlapped.internal
constexpr uint32_t kStatusErrorTag = 0xC0DE0000;  // our failures: tag | WSA error

constexpr uint32_t kWsaIoIncomplete = 996;
constexpr uint32_t kWsaIoPending = 997;
constexpr uint32_t kWsaOperationAborted = 995;
constexpr uint32_t kWsaEFault = 10014;
constexpr uint32_t kWsaEInval = 10022;
constexpr uint32_t kWsaEWouldBlock = 10035;
constexpr uint32_t kWsaENotSock = 10038;
constexpr uint32_t kWsaENetDown = 10050;
constexpr uint32_t kWsaEAfNoSupport = 10047;
constexpr uint32_t kWsaEAddrInUse = 10048;

constexpr size_t kInboxLimit = 256;  // per socket; nobody reading: keep it bounded
constexpr size_t kMaxDatagram = 65507;  // the largest UDP payload: the game can send none longer
constexpr uint16_t kEphemeralFirst = 49152;

struct GuestOverlapped {
  rex::be_u32 internal;
  rex::be_u32 internal_high;
  rex::be_u32 offset;
  rex::be_u32 offset_high;
  rex::be_u32 event_handle;
};

struct GuestWsaBuf {
  rex::be_u32 len;
  rex::be_u32 buf;
};

// Guest XSOCKADDR_IN: family (BE), then port and address in network order.
struct GuestSockaddrIn {
  rex::be_u16 family;
  uint8_t port[2];
  uint8_t addr[4];
  uint8_t zero[8];
};

template <typename T>
T* G(uint32_t guest_address) {
  if (!guest_address) return nullptr;
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().TranslateVirtual<T*>(guest_address) : nullptr;
}

thread_local uint32_t t_host_last_error = 0;
void SetError(uint32_t error) {
  if (auto* thread = rex::kernel::KernelThread::GetCallingThread()) {
    thread->SetLastError(error);
  } else {
    t_host_last_error = error;
  }
}

struct Datagram {
  uint32_t src_ip = 0;
  uint16_t src_port = 0;
  std::vector<uint8_t> data;
};

struct RecvOp {
  uint32_t buffers = 0;
  uint32_t count = 0;
  uint32_t flags_ptr = 0;
  uint32_t from_ptr = 0;
  uint32_t fromlen_ptr = 0;
  uint32_t overlapped = 0;
};

struct Socket {
  int type = 0;      // 1 stream, 2 datagram
  int protocol = 0;  // 6 TCP, 17 UDP, 254 VDP
  uint16_t port = 0;  // 0 until bound
  bool nonblocking = false;
  std::deque<Datagram> inbox;
  std::deque<RecvOp> pending;  // overlapped receives, oldest first
};

constexpr uint32_t kSocketHandleBase = 0x5C000004;

// One lock for the table, the inboxes and the pending receives. Never held while calling into vnet (whose handlers
// take it on the pump thread).
std::mutex g_mutex;
std::condition_variable g_cv;  // a datagram arrived or a socket closed
std::map<uint32_t, Socket> g_table;
bool g_ended = false;          // the title ended: no sockets until the next launch
uint32_t g_next_handle = kSocketHandleBase;
uint16_t g_next_ephemeral = kEphemeralFirst;

std::atomic<uint32_t> g_recv_count{0};

void NoteReceive(uint32_t bytes) {
  uint32_t n = ++g_recv_count;
  if (n == 1 || n == 100 || n % 10000 == 0) ONLINE_LOG("game traffic: {} packets received (last {} bytes)", n, bytes);
}

void SignalEvent(uint32_t event_handle, bool set) {
  if (!event_handle) return;
  auto* runtime = REX_RUNTIME();
  if (!runtime) return;
  if (auto ev = runtime->GetObjectTable().Get<rex::kernel::EventObject>(event_handle)) {
    if (set) {
      ev->Set();
    } else {
      ev->Reset();
    }
  }
}

void CompleteOverlapped(uint32_t overlapped, uint32_t status, uint32_t bytes) {
  auto* ov = G<GuestOverlapped>(overlapped);
  if (!ov) return;
  ov->internal_high = bytes;
  std::atomic_thread_fence(std::memory_order_release);
  ov->internal = status;
  SignalEvent(ov->event_handle, true);
}

void WriteFrom(uint32_t from_ptr, uint32_t fromlen_ptr, uint32_t ip, uint16_t port) {
  if (auto* out = G<GuestSockaddrIn>(from_ptr)) {
    out->family = static_cast<uint16_t>(2);  // AF_INET
    out->port[0] = static_cast<uint8_t>(port >> 8);
    out->port[1] = static_cast<uint8_t>(port);
    out->addr[0] = static_cast<uint8_t>(ip >> 24);
    out->addr[1] = static_cast<uint8_t>(ip >> 16);
    out->addr[2] = static_cast<uint8_t>(ip >> 8);
    out->addr[3] = static_cast<uint8_t>(ip);
    std::memset(out->zero, 0, sizeof(out->zero));
  }
  if (auto* len = G<rex::be_u32>(fromlen_ptr)) *len = static_cast<uint32_t>(sizeof(GuestSockaddrIn));
}

bool ReadTo(uint32_t to_ptr, uint32_t* ip, uint16_t* port) {
  auto* in = G<GuestSockaddrIn>(to_ptr);
  if (!in) return false;
  *port = static_cast<uint16_t>(in->port[0] << 8 | in->port[1]);
  *ip = uint32_t(in->addr[0]) << 24 | uint32_t(in->addr[1]) << 16 | uint32_t(in->addr[2]) << 8 | in->addr[3];
  return true;
}

// Copies one datagram into the guest buffers. False (dropped) when it is larger than they are, as the console's
// network stack does for VDP.
bool CopyOut(const RecvOp& op, const Datagram& d, uint32_t* bytes) {
  auto* bufs = G<GuestWsaBuf>(op.buffers);
  size_t capacity = 0;
  for (uint32_t i = 0; bufs && i < op.count; ++i) capacity += bufs[i].len;
  if (d.data.size() > capacity) return false;
  size_t offset = 0;
  for (uint32_t i = 0; i < op.count && offset < d.data.size(); ++i) {
    size_t chunk = std::min<size_t>(bufs[i].len, d.data.size() - offset);
    if (auto* dst = G<uint8_t>(bufs[i].buf)) std::memcpy(dst, d.data.data() + offset, chunk);
    offset += chunk;
  }
  WriteFrom(op.from_ptr, op.fromlen_ptr, d.src_ip, d.src_port);
  if (auto* flags = G<rex::be_u32>(op.flags_ptr)) *flags = 0u;
  *bytes = static_cast<uint32_t>(d.data.size());
  return true;
}

// g_mutex held. Pops datagrams until one fits the op. True when the op got one.
bool TryFill(Socket& s, const RecvOp& op, uint32_t* bytes) {
  while (!s.inbox.empty()) {
    Datagram d = std::move(s.inbox.front());
    s.inbox.pop_front();
    if (CopyOut(op, d, bytes)) return true;
  }
  return false;
}

// g_mutex held: completes the socket's pending overlapped receives while datagrams are there.
void Drain(Socket& s) {
  while (!s.pending.empty() && !s.inbox.empty()) {
    uint32_t bytes = 0;
    if (!TryFill(s, s.pending.front(), &bytes)) break;
    CompleteOverlapped(s.pending.front().overlapped, 0, bytes);
    s.pending.pop_front();
    NoteReceive(bytes);
  }
}

// g_mutex held: queues a datagram on the socket bound to `port` and completes its pending receives.
void DeliverLocked(uint16_t port, Datagram d) {
  for (auto& [handle, s] : g_table) {
    if (s.port != port) continue;
    if (s.inbox.size() >= kInboxLimit) s.inbox.pop_front();
    s.inbox.push_back(std::move(d));
    Drain(s);
    break;
  }
}

// vnet handler (pump thread): a datagram for a bound port. It goes to the game at once, also when the game has not
// joined its sender yet: the game calls XSessionJoinRemote because of a message in those first frames ("add player",
// sub_82789088 > sub_82787D30), so keeping them back until the join only delays the join
// (B-fork-join-hold-always-times-out). What has to wait, a newcomer's messages until the host has confirmed it, waits in
// the game's own network library (newmember_game.cpp).
void Deliver(uint16_t port, uint32_t src, uint16_t src_port, const uint8_t* data, size_t size) {
  if (size > kMaxDatagram) {
    static std::atomic<int> logged{0};
    if (logged.fetch_add(1) < 20) ONLINE_LOG("a game packet of {} bytes from {:08X} dropped: longer than any", size, src);
    return;
  }
  {
    std::lock_guard lock(g_mutex);
    DeliverLocked(port, Datagram{src, src_port, std::vector<uint8_t>(data, data + size)});
  }
  g_cv.notify_all();
}

void ListenPort(uint16_t port) {
  vnet::Listen(port, [port](uint32_t src, uint16_t sp, const uint8_t* d, size_t n) { Deliver(port, src, sp, d, n); });
}

// g_mutex held.
bool PortInUse(uint16_t port) {
  for (auto& [h, s] : g_table)
    if (s.port == port) return true;
  return false;
}

// g_mutex held. Binds an unbound socket to a free ephemeral port (a send before bind, as the OS does).
uint16_t EnsureBound(uint32_t handle, Socket& s, bool* newly) {
  *newly = false;
  if (s.port) return s.port;
  for (int i = 0; i < 16384; ++i) {
    uint16_t p = g_next_ephemeral;
    g_next_ephemeral = g_next_ephemeral == 65535 ? kEphemeralFirst : uint16_t(g_next_ephemeral + 1);
    if (!PortInUse(p)) {
      s.port = p;
      *newly = true;
      return p;
    }
  }
  (void)handle;
  return 0;
}

// ---- Hooked imports ---------------------------------------------------------------

u32 SocketHook(u32 caller, u32 af, u32 type, u32 protocol) {
  (void)caller;
  if (af != 2) {
    SetError(kWsaEAfNoSupport);
    return ~0u;
  }
  std::lock_guard lock(g_mutex);
  if (g_ended) {
    SetError(kWsaENetDown);
    return ~0u;
  }
  uint32_t handle = g_next_handle;
  g_next_handle += 4;
  Socket s;
  s.type = static_cast<int>(type);
  s.protocol = static_cast<int>(protocol);
  g_table[handle] = std::move(s);
  if (Enabled()) ONLINE_LOG("game socket {:08X} opened (type {}, protocol {})", handle, type, protocol);
  return handle;
}

u32 BindHook(u32 caller, u32 socket, u32 name_ptr, u32 name_len) {
  (void)caller;
  (void)name_len;
  uint32_t ip = 0;
  uint16_t port = 0;
  if (!ReadTo(name_ptr, &ip, &port)) {
    SetError(kWsaEFault);
    return ~0u;
  }
  bool newly = false;
  {
    std::lock_guard lock(g_mutex);
    auto it = g_table.find(socket);
    if (it == g_table.end()) {
      SetError(kWsaENotSock);
      return ~0u;
    }
    if (it->second.port) {
      SetError(kWsaEInval);
      return ~0u;
    }
    if (port == 0) {
      port = EnsureBound(socket, it->second, &newly);
    } else if (PortInUse(port)) {
      SetError(kWsaEAddrInUse);
      return ~0u;
    } else {
      it->second.port = port;
      newly = true;
    }
  }
  if (newly) ListenPort(port);
  if (Enabled()) ONLINE_LOG("game socket {:08X} bound to virtual port {}", socket, port);
  return 0;
}

u32 SetSockOptHook(u32 caller, u32 socket, u32 level, u32 optname, u32 optval_ptr, u32 optlen) {
  (void)caller;
  (void)level;
  (void)optname;
  (void)optval_ptr;
  (void)optlen;
  std::lock_guard lock(g_mutex);
  if (!g_table.count(socket)) {
    SetError(kWsaENotSock);
    return ~0u;
  }
  return 0;  // buffers, broadcast, reuse, Xbox socket security: nothing to set on a virtual socket
}

u32 IoctlSocketHook(u32 caller, u32 socket, u32 cmd, u32 arg_ptr) {
  (void)caller;
  constexpr u32 kFionbio = 0x8004667E;
  constexpr u32 kFionread = 0x4004667F;
  auto* arg = G<rex::be_u32>(arg_ptr);
  std::lock_guard lock(g_mutex);
  auto it = g_table.find(socket);
  if (it == g_table.end()) {
    SetError(kWsaENotSock);
    return ~0u;
  }
  if (cmd == kFionbio) {
    it->second.nonblocking = arg && static_cast<uint32_t>(*arg) != 0;
  } else if (cmd == kFionread) {
    if (arg) *arg = it->second.inbox.empty() ? 0u : static_cast<uint32_t>(it->second.inbox.front().data.size());
  }
  return 0;
}

u32 WSARecvFromHook(u32 caller, u32 socket, u32 buffers, u32 buffer_count, u32 bytes_ptr, u32 flags_ptr,
                    u32 from_ptr, u32 fromlen_ptr, u32 overlapped, u32 completion_routine) {
  (void)caller;
  if (completion_routine) {
    static std::once_flag warned;
    std::call_once(warned, [] { ONLINE_LOG("WSARecvFrom: completion routines are not supported"); });
  }
  RecvOp op{buffers, buffer_count, flags_ptr, from_ptr, fromlen_ptr, overlapped};
  std::lock_guard lock(g_mutex);
  auto it = g_table.find(socket);
  if (it == g_table.end()) {
    SetError(kWsaENotSock);
    return ~0u;
  }
  Socket& s = it->second;
  uint32_t bytes = 0;
  if (s.pending.empty() && TryFill(s, op, &bytes)) {
    if (auto* out = G<rex::be_u32>(bytes_ptr)) *out = bytes;
    CompleteOverlapped(overlapped, 0, bytes);
    NoteReceive(bytes);
    return 0;
  }
  if (!overlapped) {
    SetError(kWsaEWouldBlock);
    return ~0u;
  }
  if (auto* ov = G<GuestOverlapped>(overlapped)) {
    ov->internal_high = 0u;
    ov->internal = kStatusPending;
    SignalEvent(ov->event_handle, false);
  }
  // Its flags come with WSAGetOverlappedResult, as on the console. flags_ptr is only for a receive that is done within
  // this call: the game passes a variable on its stack (sub_827A7DB8, r1+100), and by the time a datagram comes that
  // place holds something of another function (B-fork-receive-flags-late: sub_827A51D0 with r3 = 0 as a player joins).
  op.flags_ptr = 0;
  s.pending.push_back(op);
  SetError(kWsaIoPending);
  return ~0u;
}

// Gathers the guest buffers and sends to a member (or ourselves). A datagram to an unknown address is dropped and
// still reported as sent, as UDP would (Dojutsu review item 4).
u32 SendCommon(u32 socket, const std::vector<uint8_t>& data, uint32_t to_ip, uint16_t to_port) {
  uint16_t src_port = 0;
  bool newly = false;
  {
    std::lock_guard lock(g_mutex);
    auto it = g_table.find(socket);
    if (it == g_table.end()) {
      SetError(kWsaENotSock);
      return ~0u;
    }
    src_port = EnsureBound(socket, it->second, &newly);
  }
  if (newly) ListenPort(src_port);
  if (!vnet::Send(to_ip, src_port, to_port, data.data(), data.size())) {
    static std::atomic<uint32_t> dropped{0};
    if (++dropped <= 5) ONLINE_LOG("game send to {:08X}:{}: not a member or no route (yet)", to_ip, to_port);
  }
  return static_cast<u32>(data.size());
}

std::vector<uint8_t> Gather(u32 buffers, u32 buffer_count) {
  std::vector<uint8_t> data;
  auto* bufs = G<GuestWsaBuf>(buffers);
  for (uint32_t i = 0; bufs && i < buffer_count; ++i) {
    const uint32_t len = bufs[i].len;
    if (auto* src = G<uint8_t>(bufs[i].buf)) data.insert(data.end(), src, src + len);
  }
  return data;
}

u32 WSASendToHook(u32 caller, u32 socket, u32 buffers, u32 buffer_count, u32 bytes_sent_ptr, u32 flags, u32 to_ptr,
                  u32 to_len, u32 overlapped, u32 completion_routine) {
  (void)caller;
  (void)flags;
  (void)to_len;
  (void)completion_routine;
  uint32_t ip = 0;
  uint16_t port = 0;
  if (!ReadTo(to_ptr, &ip, &port)) {
    SetError(kWsaEFault);  // a virtual socket is never connected: sends need an address
    return ~0u;
  }
  u32 n = SendCommon(socket, Gather(buffers, buffer_count), ip, port);
  if (n == ~0u) return ~0u;
  if (auto* out = G<rex::be_u32>(bytes_sent_ptr)) *out = n;
  CompleteOverlapped(overlapped, 0, n);
  return 0;
}

u32 WSAGetOverlappedResultHook(u32 caller, u32 socket, u32 overlapped, u32 bytes_ptr, u32 wait, u32 flags_ptr) {
  (void)caller;
  (void)socket;
  auto* ov = G<GuestOverlapped>(overlapped);
  if (!ov) {
    SetError(kWsaEFault);
    return 0;
  }
  uint32_t status = ov->internal;
  if (status == kStatusPending) {
    if (!wait) {
      SetError(kWsaIoIncomplete);
      return 0;
    }
    // (the SDK's sleep: it ends this thread when the title stops)
    while ((status = ov->internal) == kStatusPending) rex::kernel::KernelThread::SleepFor(std::chrono::milliseconds(1));
  }
  std::atomic_thread_fence(std::memory_order_acquire);
  if (status == 0) {
    if (auto* out = G<rex::be_u32>(bytes_ptr)) *out = static_cast<uint32_t>(ov->internal_high);
    if (auto* flags = G<rex::be_u32>(flags_ptr)) *flags = 0u;
    return 1;
  }
  SetError((status & 0xFFFF0000u) == kStatusErrorTag ? (status & 0xFFFF) : kWsaOperationAborted);
  return 0;
}

u32 RecvFromHook(u32 caller, u32 socket, u32 buf_ptr, u32 buf_len, u32 flags, u32 from_ptr, u32 fromlen_ptr) {
  (void)caller;
  (void)flags;
  std::unique_lock lock(g_mutex);
  for (;;) {
    auto it = g_table.find(socket);
    if (it == g_table.end()) {
      SetError(kWsaENotSock);
      return ~0u;
    }
    Socket& s = it->second;
    if (!s.inbox.empty()) {
      Datagram d = std::move(s.inbox.front());
      s.inbox.pop_front();
      const size_t n = std::min<size_t>(d.data.size(), buf_len);
      if (auto* out = G<uint8_t>(buf_ptr)) std::memcpy(out, d.data.data(), n);
      WriteFrom(from_ptr, fromlen_ptr, d.src_ip, d.src_port);
      return static_cast<u32>(n);
    }
    if (s.nonblocking) {
      SetError(kWsaEWouldBlock);
      return ~0u;
    }
    rex::kernel::KernelThread::CheckStop();  // (the title stops: this thread ends here)
    g_cv.wait_for(lock, std::chrono::milliseconds(100));  // blocking socket: wait for data or the close
  }
}

// Guest fd_set: be32 count, be32 handles[64].
struct GuestFdSet {
  rex::be_u32 count;
  rex::be_u32 handles[64];
};

u32 SelectHook(u32 caller, u32 nfds, u32 read_ptr, u32 write_ptr, u32 except_ptr, u32 timeout_ptr) {
  (void)caller;
  (void)nfds;
  GuestFdSet* sets[3] = {G<GuestFdSet>(read_ptr), G<GuestFdSet>(write_ptr), G<GuestFdSet>(except_ptr)};
  std::vector<uint32_t> members[3];
  for (int k = 0; k < 3; ++k)
    if (sets[k])
      for (uint32_t i = 0; i < std::min<uint32_t>(sets[k]->count, 64); ++i) members[k].push_back(sets[k]->handles[i]);
  bool infinite = true;
  std::chrono::microseconds timeout{0};
  if (auto* tv = G<rex::be_u32>(timeout_ptr)) {
    infinite = false;
    timeout = std::chrono::seconds(static_cast<uint32_t>(tv[0])) + std::chrono::microseconds(static_cast<uint32_t>(tv[1]));
  }
  const auto end = std::chrono::steady_clock::now() + timeout;
  std::unique_lock lock(g_mutex);
  for (;;) {
    std::vector<uint32_t> ready[3];
    for (int k = 0; k < 3; ++k) {
      for (uint32_t h : members[k]) {
        auto it = g_table.find(h);
        if (it == g_table.end()) {
          SetError(kWsaENotSock);
          return ~0u;
        }
        if ((k == 0 && !it->second.inbox.empty()) || k == 1) ready[k].push_back(h);  // writes never block
      }
    }
    const size_t total = ready[0].size() + ready[1].size();
    const bool any = !members[0].empty() || !members[1].empty() || !members[2].empty();
    if (total || (!infinite && std::chrono::steady_clock::now() >= end) || (!any && infinite)) {
      for (int k = 0; k < 3; ++k) {
        if (!sets[k]) continue;
        sets[k]->count = static_cast<uint32_t>(ready[k].size());
        for (size_t i = 0; i < ready[k].size(); ++i) sets[k]->handles[i] = ready[k][i];
      }
      return static_cast<u32>(total);
    }
    rex::kernel::KernelThread::CheckStop();
    const auto look_again = std::chrono::steady_clock::now() + std::chrono::milliseconds(100);
    g_cv.wait_until(lock, infinite ? look_again : std::min<std::chrono::steady_clock::time_point>(look_again, end));
  }
}

u32 CloseSocketHook(u32 caller, u32 socket) {
  (void)caller;
  uint16_t port = 0;
  int aborted = 0;
  {
    std::lock_guard lock(g_mutex);
    auto it = g_table.find(socket);
    if (it == g_table.end()) {
      SetError(kWsaENotSock);
      return ~0u;
    }
    for (auto& op : it->second.pending) {
      CompleteOverlapped(op.overlapped, kStatusErrorTag | kWsaOperationAborted, 0);
      ++aborted;
    }
    port = it->second.port;
    g_table.erase(it);
  }
  g_cv.notify_all();
  if (port) vnet::Unlisten(port);
  if (Enabled()) ONLINE_LOG("game socket {:08X} closed{}", socket, aborted ? " (pending receive aborted)" : "");
  return 0;
}

}  // namespace

void NewLaunch() {
  std::vector<uint16_t> ports;
  {
    std::lock_guard lock(g_mutex);
    for (const auto& [handle, s] : g_table)
      if (s.port) ports.push_back(s.port);
    if (!g_table.empty()) ONLINE_LOG("{} game socket(s) of the last title forgotten", g_table.size());
    g_table.clear();  // (its posted receives too: they point into memory that is gone)
  }
  g_cv.notify_all();
  for (uint16_t port : ports) vnet::Unlisten(port);
}

uint32_t HostLastError() { return t_host_last_error; }

// The title ended: its receives name memory that is about to go, and the next launch in this process (the SDK's
// "Restart") binds the same ports again.
void TitleEnded() {
  std::vector<uint16_t> ports;
  {
    std::lock_guard lock(g_mutex);
    g_ended = true;
    for (const auto& [handle, s] : g_table)
      if (s.port) ports.push_back(s.port);
    g_table.clear();
  }
  g_cv.notify_all();
  for (const uint16_t port : ports) vnet::Unlisten(port);
}
void TitleLaunches() {
  std::lock_guard lock(g_mutex);
  g_ended = false;
}

}  // namespace online::game::gamesock

ONLINE_HOOK(__imp__NetDll_socket, online::game::gamesock::SocketHook)
ONLINE_HOOK(__imp__NetDll_bind, online::game::gamesock::BindHook)
ONLINE_HOOK(__imp__NetDll_setsockopt, online::game::gamesock::SetSockOptHook)
ONLINE_HOOK(__imp__NetDll_ioctlsocket, online::game::gamesock::IoctlSocketHook)
ONLINE_HOOK(__imp__NetDll_select, online::game::gamesock::SelectHook)
ONLINE_HOOK(__imp__NetDll_closesocket, online::game::gamesock::CloseSocketHook)
ONLINE_HOOK(__imp__NetDll_recvfrom, online::game::gamesock::RecvFromHook)
ONLINE_HOOK(__imp__NetDll_WSARecvFrom, online::game::gamesock::WSARecvFromHook)
ONLINE_HOOK(__imp__NetDll_WSASendTo, online::game::gamesock::WSASendToHook)
ONLINE_HOOK(__imp__NetDll_WSAGetOverlappedResult, online::game::gamesock::WSAGetOverlappedResultHook)
