// OpenHoD online (F7.2): the game's Xbox Live imports (users, XGI sessions, XNet, QoS) while online
// (docs/research/F7_ONLINE.md §3, §7, §10a in the HoD Tools repo).
//
// Ported from HarmonyRecomp's src/netplay/hooks.cpp (Wrexxial and contributors, BSD-3-Clause; notice in OPENHOD.md).
// The hooks define the import symbols in the game executable, so they replace the SDK's forwards. Online off, every
// call goes to the SDK's own body (rex::xam::FindOriginalXAMBody), so an offline start is the stock v0.14 one.
// Changes from v0.8: addresses are the members' virtual addresses; XNetGetTitleXnAddr waits for the session (a
// joiner may ask before the host's welcome); QoS is answered from what the members pushed (no 900 ms probe).

#include <algorithm>
#include <atomic>
#include <cstring>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <thread>
#include <vector>

#include <rex/kernel/object/event_object.h>
#include <rex/kernel/object/kernel_thread.h>
#include <rex/kernel/object/object_table.h>
#include <rex/kernel/thread_registry.h>
#include <rex/module.h>

#include "../../hod/drawnname.h"  // (CutAt)
#include "game.h"
#include "guest.h"
#include "guestjobs.h"
#include "lobby.h"
#include "sessions.h"
#include "xnet.h"

namespace online::game::hooks {
namespace {

using namespace guest;

constexpr uint32_t kSignedInToLive = 2;

void SetLastError(uint32_t error) {
  if (auto* thread = rex::kernel::KernelThread::GetCallingThread()) thread->SetLastError(error);
}

void SetEvent(uint32_t event_handle) {
  if (!event_handle) return;
  auto* runtime = REX_RUNTIME();
  if (!runtime) return;
  if (auto ev = runtime->GetObjectTable().Get<rex::kernel::EventObject>(event_handle)) ev->Set();
}

// ---- Users (raw hooks: only user 0 while online; everything else is the SDK's) ----------------------------------

struct X_USER_SIGNIN_INFO {
  be<uint64_t> xuid;
  be<uint32_t> flags;
  be<uint32_t> signin_state;
  be<uint32_t> guest_number;
  be<uint32_t> sponsor_user_index;
  char name[16];
};
static_assert(sizeof(X_USER_SIGNIN_INFO) == 40);

void WriteName(char* out, uint32_t capacity) {
  if (capacity == 0) return;
  const std::string name = hod::drawnname::CutAt(Gamertag(), std::min<uint32_t>(capacity, 16) - 1);  // (at a whole letter)
  std::memcpy(out, name.data(), name.size());
  out[name.size()] = 0;
}

// ---- Sessions (XGI app 0xFB) -------------------------------------------------------------------------------------

u32 XamSessionCreateHandle(u32 handle_ptr) {
  auto* out = G<be<uint32_t>>(handle_ptr);
  if (!out) return X_E_INVALIDARG;
  *out = sessions::CreateHandle();
  return X_ERROR_SUCCESS;
}

u32 XamSessionRefObjByHandle(u32 handle, u32 obj_ptr) {
  auto* out = G<be<uint32_t>>(obj_ptr);
  if (!out) return X_E_INVALIDARG;
  *out = sessions::ObjectForHandle(handle);
  return X_ERROR_SUCCESS;
}

// ---- XNet --------------------------------------------------------------------------------------------------------

constexpr u32 kXnAddrPending = 0x00;
constexpr u32 kXnAddrDhcp = 0x08;
constexpr u32 kXnAddrGateway = 0x20;
constexpr u32 kXnAddrDns = 0x40;
constexpr u32 kXnAddrOnline = 0x80;
constexpr u32 kConnectStatusConnected = 2;
constexpr int kTitleAddrWaitMs = 5000;  // F7_ONLINE.md §3: a joiner may ask before the welcome

std::mutex g_xnet_mutex;
std::map<uint32_t, uint64_t> g_ip_sessions;  // IN_ADDR -> XNKID it was resolved with
std::atomic<bool> g_addr_waited{false};  // XNetGetTitleXnAddr waited for the session once in this title

u32 XNetGetTitleXnAddr(u32 caller, u32 addr_ptr) {
  (void)caller;
  auto* addr = G<XNADDR>(addr_ptr);
  if (!addr) return 1;
  // Waits once (the first ask, usually at boot); later asks while still joining return pending at once, so a game
  // thread that polls is never held up again.
  if (!vnet::InSession() && (g_addr_waited.exchange(true) || !vnet::WaitForSession(kTitleAddrWaitMs))) {
    std::memset(addr, 0, sizeof(XNADDR));
    return kXnAddrPending;  // the game asks again
  }
  FillXnAddr(LocalIp(), addr);
  return kXnAddrDhcp | kXnAddrGateway | kXnAddrDns | kXnAddrOnline;
}

u32 XNetXnAddrToInAddr(u32 caller, u32 xna_ptr, u32 xnkid_ptr, u32 in_addr_ptr) {
  (void)caller;
  auto* xna = G<XNADDR>(xna_ptr);
  auto* xnkid = G<XNKID>(xnkid_ptr);
  auto* in_addr = G<be<uint32_t>>(in_addr_ptr);
  if (!xna || !in_addr) return X_E_INVALIDARG;
  const uint32_t ip = IpFromXnAddr(*xna);
  *in_addr = ip;
  std::lock_guard lock(g_xnet_mutex);
  g_ip_sessions[ip] = xnkid ? ReadXnkid(*xnkid) : sessions::CurrentSessionId();
  return 0;
}

u32 XNetInAddrToXnAddr(u32 caller, u32 ina, u32 xna_ptr, u32 xnkid_ptr) {
  (void)caller;
  if (auto* xna = G<XNADDR>(xna_ptr)) FillXnAddr(ina, xna);
  if (auto* xnkid = G<XNKID>(xnkid_ptr)) {
    uint64_t id = sessions::CurrentSessionId();
    {
      std::lock_guard lock(g_xnet_mutex);
      if (auto it = g_ip_sessions.find(ina); it != g_ip_sessions.end() && it->second) id = it->second;
    }
    WriteXnkid(id, xnkid);
  }
  return 0;
}

// Secure associations: the mesh links are encrypted and admitted already, nothing to set up.
u32 XNetConnect(u32 caller, u32 ina) {
  (void)caller;
  (void)ina;
  return 0;
}
u32 XNetGetConnectStatus(u32 caller, u32 ina) {
  (void)caller;
  (void)ina;
  return kConnectStatusConnected;
}
u32 XNetRegisterKey(u32 caller, u32 xnkid, u32 key) {
  (void)caller;
  (void)xnkid;
  (void)key;
  return 0;
}
u32 XNetReplaceKey(u32 caller, u32 old_id, u32 new_id) {
  (void)caller;
  (void)old_id;
  (void)new_id;
  return 0;
}
u32 XNetUnregisterInAddr(u32 caller, u32 ina) {
  (void)caller;
  std::lock_guard lock(g_xnet_mutex);
  g_ip_sessions.erase(ina);
  return 0;
}

// ---- QoS ---------------------------------------------------------------------------------------------------------

constexpr u32 kQosListenEnable = 0x01;
constexpr u32 kQosListenDisable = 0x02;
constexpr u32 kQosListenSetData = 0x04;
constexpr u32 kQosListenRelease = 0x10;
constexpr int kQosWaitMs = 1000;  // only for a member not heard from yet (right after a join)

u32 XNetQosListen(u32 caller, u32 xnkid_ptr, u32 data_ptr, u32 data_size, u32 bps, u32 flags) {
  (void)caller;
  (void)bps;
  auto* xnkid = G<XNKID>(xnkid_ptr);
  if (!xnkid) return X_E_INVALIDARG;
  const uint64_t id = ReadXnkid(*xnkid);
  if (flags & kQosListenRelease) {
    lobby::ReleaseQosListen(id);
    ONLINE_LOG("XNetQosListen {:016X} release", id);
    return 0;
  }
  std::optional<bool> enabled;
  if (flags & kQosListenEnable) enabled = true;
  if (flags & kQosListenDisable) enabled = false;
  std::vector<uint8_t> data;
  const bool set_data = flags & kQosListenSetData;
  if (set_data) {
    if (auto* src = G<uint8_t>(data_ptr); src && data_size <= 1024) data.assign(src, src + data_size);
  }
  lobby::SetQosListen(id, enabled, set_data ? &data : nullptr);
  ONLINE_LOG("XNetQosListen {:016X} flags {:02X} data {} bytes", id, flags, data.size());
  return 0;
}

// Lookups in flight, so XNetQosRelease can wait for the worker to finish.
struct QosLookup {
  std::mutex mutex;
  bool done = false;
  bool release_requested = false;
  std::vector<uint32_t> data_blocks;
};
std::mutex g_qos_mutex;
std::map<uint32_t, std::shared_ptr<QosLookup>> g_qos_lookups;
guestjobs::Book g_qos_jobs;  // (the title may end while a lookup's worker waits for a member)

void FreeQos(uint32_t qos_ptr, const std::vector<uint32_t>& blocks) {
  for (uint32_t b : blocks) SystemFree(b);
  SystemFree(qos_ptr);
}

u32 XNetQosLookup(u32 caller, u32 count, u32 xnaddrs_ptr, u32 xnkids_ptr, u32 xnkeys_ptr, u32 gateway_count,
                  u32 gateways_ptr, u32 service_ids_ptr, u32 probes, u32 bps, u32 flags, u32 event_handle,
                  u32 out_qos_ptr) {
  (void)caller;
  (void)xnkeys_ptr;
  (void)gateways_ptr;
  (void)service_ids_ptr;
  (void)bps;
  (void)flags;
  auto* out_qos = G<be<uint32_t>>(out_qos_ptr);
  if (!out_qos) return X_E_INVALIDARG;

  struct Target {
    uint32_t ip = 0;
    uint64_t session = 0;
  };
  std::vector<Target> targets;
  auto* addr_ptrs = G<be<uint32_t>>(xnaddrs_ptr);
  auto* kid_ptrs = G<be<uint32_t>>(xnkids_ptr);
  for (uint32_t i = 0; i < count; ++i) {
    Target t;
    if (addr_ptrs)
      if (auto* a = G<XNADDR>(addr_ptrs[i])) t.ip = IpFromXnAddr(*a);
    if (kid_ptrs)
      if (auto* k = G<XNKID>(kid_ptrs[i])) t.session = ReadXnkid(*k);
    targets.push_back(t);
  }

  const uint32_t total = count + gateway_count;
  const uint32_t size = sizeof(XNQOS) + sizeof(XNQOSINFO) * (total ? total - 1 : 0);
  const uint32_t qos_ptr = SystemAlloc(size);
  if (!qos_ptr) return X_ERROR_FUNCTION_FAILED;
  auto job = g_qos_jobs.Begin(qos_ptr);
  if (!job) {  // (the title is ending)
    SystemFree(qos_ptr);
    return X_ERROR_FUNCTION_FAILED;
  }
  std::memset(G<uint8_t>(qos_ptr), 0, size);
  auto* qos = G<XNQOS>(qos_ptr);
  qos->count = total;
  qos->count_pending = total;
  *out_qos = qos_ptr;

  auto lookup = std::make_shared<QosLookup>();
  {
    std::lock_guard lock(g_qos_mutex);
    g_qos_lookups[qos_ptr] = lookup;
  }
  ONLINE_LOG("XNetQosLookup {} target(s), {} gateway(s)", count, gateway_count);

  const uint16_t probe_count = static_cast<uint16_t>(probes ? probes : 1);
  // A worker as in v0.8: the answers are there at once unless a member was not heard from yet.
  auto run = [=] {
    // (every write to guest memory is inside g_qos_jobs.Write: the title may have ended during the wait)
    for (uint32_t i = 0; i < total; ++i) {
      lobby::QosResult r;
      if (i < targets.size()) r = lobby::Qos(targets[i].ip, targets[i].session, kQosWaitMs);
      const bool alive = g_qos_jobs.Write(qos_ptr, job, false, [&] {
        auto* q = G<XNQOS>(qos_ptr);
        if (!q) return;
        XNQOSINFO& info = q->info[i];
        if (i < targets.size()) {
          info.probes_xmit = probe_count;
          if (r.contacted) {
            info.probes_recv = probe_count;
            info.rtt_min_ms = static_cast<uint16_t>(std::min<uint32_t>(r.rtt_ms, 0xFFFF));
            info.rtt_med_ms = static_cast<uint16_t>(std::min<uint32_t>(r.rtt_ms, 0xFFFF));
            info.up_bits_per_sec = 10'000'000u;
            info.down_bits_per_sec = 10'000'000u;
            uint8_t f = kQosComplete | kQosTargetContacted;
            if (!r.enabled) f |= kQosTargetDisabled;
            if (!r.data.empty()) {
              if (const uint32_t block = SystemAlloc(static_cast<uint32_t>(r.data.size()))) {
                std::memcpy(G<uint8_t>(block), r.data.data(), r.data.size());
                info.data_ptr = block;
                info.data_len = static_cast<uint16_t>(r.data.size());
                f |= kQosDataReceived;
                std::lock_guard lock(lookup->mutex);
                lookup->data_blocks.push_back(block);
              }
            }
            info.flags = f;
          } else {
            info.flags = kQosComplete;
          }
          ONLINE_LOG("QoS {} session {:016X}: {} rtt {} ms, {} data bytes", IpText(targets[i].ip), targets[i].session,
                     r.contacted ? (r.enabled ? "ok" : "disabled") : "no answer", r.rtt_ms, r.data.size());
        } else {
          // Security gateways (Live data centers) do not exist; report them reachable so the game does not treat
          // the connection as broken.
          info.probes_xmit = probe_count;
          info.probes_recv = probe_count;
          info.rtt_min_ms = static_cast<uint16_t>(20);
          info.rtt_med_ms = static_cast<uint16_t>(20);
          info.up_bits_per_sec = 10'000'000u;
          info.down_bits_per_sec = 10'000'000u;
          info.flags = kQosComplete | kQosTargetContacted;
        }
        q->count_pending = static_cast<uint32_t>(q->count_pending) - 1;
      });
      if (!alive) return;
    }
    g_qos_jobs.Write(qos_ptr, job, true, [&] {
      SetEvent(event_handle);
      bool free_now = false;
      std::vector<uint32_t> blocks;
      {
        std::lock_guard lock(lookup->mutex);
        lookup->done = true;
        free_now = lookup->release_requested;
        blocks = lookup->data_blocks;
      }
      if (free_now) {
        {
          std::lock_guard lock(g_qos_mutex);  // (before the block is free: the next lookup may get the same address)
          g_qos_lookups.erase(qos_ptr);
        }
        FreeQos(qos_ptr, blocks);
      }
    });
  };
  std::thread(run).detach();
  return 0;
}

u32 XNetQosRelease(u32 caller, u32 qos_ptr) {
  (void)caller;
  if (!qos_ptr) return rex::kernel::X_STATUS_INVALID_PARAMETER;
  std::shared_ptr<QosLookup> lookup;
  {
    std::lock_guard lock(g_qos_mutex);
    auto it = g_qos_lookups.find(qos_ptr);
    if (it != g_qos_lookups.end()) {
      lookup = it->second;
      std::lock_guard l2(lookup->mutex);
      if (!lookup->done) {
        lookup->release_requested = true;  // the worker frees it when finished
        return 0;
      }
      g_qos_lookups.erase(it);
    }
  }
  // Ours (with its data blocks) or one from the SDK's XNetQosServiceLookup.
  FreeQos(qos_ptr, lookup ? lookup->data_blocks : std::vector<uint32_t>{});
  return 0;
}

}  // namespace

void TitleEnded() {
  g_qos_jobs.End();
  std::lock_guard lock(g_qos_mutex);
  g_qos_lookups.clear();
}
void TitleLaunches() { g_qos_jobs.Open(); }

void NewLaunch() {
  g_addr_waited.store(false);
  {
    std::lock_guard lock(g_xnet_mutex);
    g_ip_sessions.clear();
  }
  std::lock_guard lock(g_qos_mutex);
  g_qos_lookups.clear();  // (their blocks were in the last title's heap)
}

}  // namespace online::game::hooks

namespace oh = online::game::hooks;

// ---- Users -----------------------------------------------------------------------------------------------------------

REX_HOOK_RAW(__imp__XamUserGetSigninState) {
  if (online::game::Enabled() && ctx.r3.u32 == 0) {
    ctx.r3.u64 = online::game::hooks::kSignedInToLive;
    return;
  }
  ONLINE_CALL_ORIGINAL(__imp__XamUserGetSigninState);
}

// The game cancels a room search and frees its request right after (guestjobs.h). The SDK's own body only waits for the
// request's event, which HoD's searches do not have.
REX_HOOK_RAW(__imp__XMsgCancelIORequest) {
  online::game::sessions::CancelRequest(ctx.r3.u32);
  ONLINE_CALL_ORIGINAL(__imp__XMsgCancelIORequest);
}

// XamUserGetSigninInfo(user, flags, info): the SDK fills it (offline XUID, profile), then user 0 gets the online
// XUID (flags: 1 = online XUID only, 2 = offline XUID only), the signed-in-to-Live state and the gamertag.
REX_HOOK_RAW(__imp__XamUserGetSigninInfo) {
  const uint32_t user = ctx.r3.u32;
  const uint32_t flags = ctx.r4.u32;
  const uint32_t info_ptr = ctx.r5.u32;
  ONLINE_CALL_ORIGINAL(__imp__XamUserGetSigninInfo);
  if (!online::game::Enabled() || user != 0 || ctx.r3.u32 != 0) return;
  if (auto* info = online::game::G<oh::X_USER_SIGNIN_INFO>(info_ptr)) {
    if (!(flags & 2)) info->xuid = online::game::OnlineXuid();
    info->signin_state = oh::kSignedInToLive;
    std::memset(info->name, 0, sizeof(info->name));
    oh::WriteName(info->name, sizeof(info->name));
  }
}

// Only the online XUID changes: the offline one (and with it anything tied to the profile, such as save ownership)
// stays what the SDK reports.
REX_HOOK_RAW(__imp__XamUserGetXUID) {
  const uint32_t user = ctx.r3.u32;
  const uint32_t mask = ctx.r4.u32;
  if (online::game::Enabled() && user == 0 && (mask & (2 | 4))) {
    if (auto* out = online::game::G<online::game::guest::be<uint64_t>>(ctx.r5.u32)) {
      *out = online::game::OnlineXuid();
      ctx.r3.u64 = online::game::X_E_SUCCESS;
      return;
    }
  }
  ONLINE_CALL_ORIGINAL(__imp__XamUserGetXUID);
}

REX_HOOK_RAW(__imp__XamUserGetName) {
  const uint32_t user = ctx.r3.u32;
  const uint32_t len = ctx.r5.u32;
  if (online::game::Enabled() && user == 0 && len) {
    if (auto* buffer = online::game::G<char>(ctx.r4.u32)) {
      oh::WriteName(buffer, len);
      ctx.r3.u64 = online::game::X_E_SUCCESS;
      return;
    }
  }
  ONLINE_CALL_ORIGINAL(__imp__XamUserGetName);
}

REX_HOOK_RAW(__imp__XamUserCheckPrivilege) {
  if (online::game::Enabled() && ctx.r3.u32 == 0) {
    if (auto* out = online::game::G<online::game::guest::be<uint32_t>>(ctx.r5.u32)) {
      *out = 1u;  // multiplayer, communications, ... all allowed
      ctx.r3.u64 = online::game::X_ERROR_SUCCESS;
      return;
    }
  }
  ONLINE_CALL_ORIGINAL(__imp__XamUserCheckPrivilege);
}

// ---- Sessions and messages -------------------------------------------------------------------------------------------

ONLINE_HOOK(__imp__XamSessionCreateHandle, oh::XamSessionCreateHandle)
ONLINE_HOOK(__imp__XamSessionRefObjByHandle, oh::XamSessionRefObjByHandle)

// XMsgStartIORequest(app, message, overlapped, buffer, length): XGI session messages (app 0xFB) while online; the
// rest (and contexts/properties, recorded here too) go to the SDK.
REX_HOOK_RAW(__imp__XMsgStartIORequest) {
  if (online::game::Enabled() && ctx.r3.u32 == 0xFB) {
    uint32_t result = 0;
    if (online::game::sessions::HandleXgi(ctx.r4.u32, ctx.r6.u32, ctx.r7.u32, ctx.r5.u32, &result)) {
      if (result == online::game::X_ERROR_SUCCESS || result == online::game::X_ERROR_IO_PENDING)
        oh::SetLastError(0);
      ctx.r3.u64 = result;
      return;
    }
  }
  ONLINE_CALL_ORIGINAL(__imp__XMsgStartIORequest);
}

// XMsgInProcessCall(app, message, arg1, arg2): XUserMuteListQuery (XLiveBase 0xFC, 0x5800E), which the SDK does
// not answer. The game checks it when a player joins; without an answer the flag stays uninitialized and the joining
// player is dropped. Nobody is muted here. (Answered offline too, as v0.8: an offline game never asks.)
REX_HOOK_RAW(__imp__XMsgInProcessCall) {
  constexpr uint32_t kXLiveBaseApp = 0xFC;
  constexpr uint32_t kMsgUserMuteListQuery = 0x0005800E;
  if (ctx.r3.u32 == kXLiveBaseApp && ctx.r4.u32 == kMsgUserMuteListQuery) {
    if (auto* muted = online::game::G<online::game::guest::be<uint32_t>>(ctx.r6.u32)) *muted = 0u;
    static std::atomic_flag logged;
    if (auto* req = online::game::G<uint8_t>(ctx.r5.u32); req && !logged.test_and_set()) {
      const uint64_t xuid = *reinterpret_cast<online::game::guest::be<uint64_t>*>(req + 8);
      ONLINE_LOG("XUserMuteListQuery {:016X} -> not muted", xuid);
    }
    ctx.r3.u64 = online::game::X_ERROR_SUCCESS;
    return;
  }
  ONLINE_CALL_ORIGINAL(__imp__XMsgInProcessCall);
}

// ---- XNet and QoS --------------------------------------------------------------------------------------------------

ONLINE_HOOK(__imp__NetDll_XNetGetTitleXnAddr, oh::XNetGetTitleXnAddr)
ONLINE_HOOK(__imp__NetDll_XNetXnAddrToInAddr, oh::XNetXnAddrToInAddr)
ONLINE_HOOK(__imp__NetDll_XNetInAddrToXnAddr, oh::XNetInAddrToXnAddr)
ONLINE_HOOK(__imp__NetDll_XNetConnect, oh::XNetConnect)
ONLINE_HOOK(__imp__NetDll_XNetGetConnectStatus, oh::XNetGetConnectStatus)
ONLINE_HOOK(__imp__NetDll_XNetRegisterKey, oh::XNetRegisterKey)
ONLINE_HOOK(__imp__NetDll_XNetReplaceKey, oh::XNetReplaceKey)
ONLINE_HOOK(__imp__NetDll_XNetUnregisterInAddr, oh::XNetUnregisterInAddr)
ONLINE_HOOK(__imp__NetDll_XNetQosListen, oh::XNetQosListen)
ONLINE_HOOK(__imp__NetDll_XNetQosLookup, oh::XNetQosLookup)
ONLINE_HOOK(__imp__NetDll_XNetQosRelease, oh::XNetQosRelease)
