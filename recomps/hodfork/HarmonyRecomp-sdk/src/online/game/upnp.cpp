// OpenHoD online (F7.4): the port on the router (upnp.h): the race of the two roads, and UPnP. COM runs on its own short
// thread (multithreaded apartment), so whatever apartment the caller's thread is in does not matter.
//
// The race: UPnP needs seconds to find its router and can't be stopped meanwhile. So it only looks, and asks before it maps
// (Race::TakeForUpnp). PCP and NAT-PMP are told to stop then and have deleted what they may have got before UPnP goes on:
// a router may keep all three in one table, and a late delete would take UPnP's mapping away.
//
// UPnP's lease: IUPnPNAT makes permanent mappings (no lease time), so a game that crashes leaves its mapping on the router.
// Each mapping is named "OpenHoD <pid>"; Map() first removes this PC's mappings whose game is no longer running
// (and old unnamed "OpenHoD" ones), so a crash's mapping lasts only until the next online start on this PC.

#include "upnp.h"

#include "test_gateway.h"

#include <condition_variable>
#include <cstdio>
#include <cstdlib>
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
#include <objbase.h>
#include <oleauto.h>
#include <natupnp.h>
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "oleaut32.lib")
#pragma comment(lib, "ws2_32.lib")
#else
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
#endif

namespace online::game::upnp {
namespace {

struct Held {
  std::mutex mu;
  uint16_t port = 0;                        // our UPnP mapping, 0 = none
  std::shared_ptr<portmap::Keeper> keeper;  // our PCP or NAT-PMP mapping
  bool test_parts = false;
  Parts parts;
};
Held& H() {
  static Held* h = new Held();  // (never destroyed: the UPnP thread may outlive the game's end)
  return *h;
}

#if defined(_WIN32)
std::string Narrow(BSTR s) {
  if (!s) return "";
  const int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, nullptr, 0, nullptr, nullptr);
  if (n <= 1) return "";
  std::string out(static_cast<size_t>(n - 1), '\0');
  WideCharToMultiByte(CP_UTF8, 0, s, -1, out.data(), n, nullptr, nullptr);
  return out;
}

// The router's mapping collection, or null (no UPnP router, or UPnP off on it). Caller has COM initialised.
IStaticPortMappingCollection* Collection(std::string* note) {
  IUPnPNAT* nat = nullptr;
  if (FAILED(CoCreateInstance(__uuidof(UPnPNAT), nullptr, CLSCTX_ALL, __uuidof(IUPnPNAT),
                              reinterpret_cast<void**>(&nat))) || !nat) {
    *note = "Windows' UPnP service is not available";
    return nullptr;
  }
  IStaticPortMappingCollection* coll = nullptr;
  if (FAILED(nat->get_StaticPortMappingCollection(&coll)) || !coll) {
    *note = "no UPnP router answered (or UPnP is off on it)";
    coll = nullptr;
  }
  nat->Release();
  return coll;
}

// A mapping description of ours whose game is gone: "OpenHoD" (builds before the pid) or "OpenHoD <pid>" with no
// such process running. Another OpenHoD still running on this PC keeps its mapping.
bool StaleDescription(const std::wstring& desc) {
  if (desc == L"OpenHoD") return true;
  if (desc.rfind(L"OpenHoD ", 0) != 0 || desc.size() <= 8) return false;
  DWORD pid = 0;
  for (size_t i = 8; i < desc.size(); ++i) {
    if (desc[i] < L'0' || desc[i] > L'9' || pid > 0x19999999u) return false;
    pid = pid * 10 + static_cast<DWORD>(desc[i] - L'0');
  }
  if (pid == 0 || pid == GetCurrentProcessId()) return false;
  HANDLE h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
  if (!h) return GetLastError() == ERROR_INVALID_PARAMETER;  // no such process (access denied = it runs)
  DWORD code = 0;
  const bool running = GetExitCodeProcess(h, &code) && code == STILL_ACTIVE;
  CloseHandle(h);
  return !running;
}

// Removes the UDP mappings to `lan` that a crashed OpenHoD left (StaleDescription), but the one at outside port `keep`:
// a router may have answered PCP or NAT-PMP with that very mapping (*left; Unmap() removes it). Returns how many.
int RemoveStale(IStaticPortMappingCollection* coll, const std::wstring& lan, uint16_t keep, uint16_t* left) {
  IUnknown* unk = nullptr;
  if (FAILED(coll->get__NewEnum(&unk)) || !unk) return 0;
  IEnumVARIANT* en = nullptr;
  const HRESULT qi = unk->QueryInterface(__uuidof(IEnumVARIANT), reinterpret_cast<void**>(&en));
  unk->Release();
  if (FAILED(qi) || !en) return 0;
  std::vector<long> stale;
  VARIANT v;
  VariantInit(&v);
  while (en->Next(1, &v, nullptr) == S_OK) {
    IStaticPortMapping* m = nullptr;
    if (v.vt == VT_DISPATCH && v.pdispVal &&
        SUCCEEDED(v.pdispVal->QueryInterface(__uuidof(IStaticPortMapping), reinterpret_cast<void**>(&m))) && m) {
      BSTR desc = nullptr, client = nullptr, proto = nullptr;
      long ext = 0;
      if (SUCCEEDED(m->get_Description(&desc)) && SUCCEEDED(m->get_InternalClient(&client)) &&
          SUCCEEDED(m->get_Protocol(&proto)) && SUCCEEDED(m->get_ExternalPort(&ext)) && desc && client && proto &&
          lan == client && _wcsicmp(proto, L"UDP") == 0 && StaleDescription(desc)) {
        if (keep && ext == keep) *left = keep;
        else stale.push_back(ext);
      }
      SysFreeString(desc);
      SysFreeString(client);
      SysFreeString(proto);
      m->Release();
    }
    VariantClear(&v);
  }
  en->Release();
  int removed = 0;
  BSTR udp = SysAllocString(L"UDP");
  for (long port : stale)
    if (SUCCEEDED(coll->Remove(port, udp))) ++removed;
  SysFreeString(udp);
  return removed;
}

void MapOnThisThread(uint16_t port, const Gate& gate, Result* r) {
  if (FAILED(CoInitializeEx(nullptr, COINIT_MULTITHREADED))) {
    r->note = "COM did not start";
    return;
  }
  if (IStaticPortMappingCollection* coll = Collection(&r->note)) {
    std::wstring lan(r->lan_ip.begin(), r->lan_ip.end());
    const bool ours = gate.take();
    r->stale_removed = RemoveStale(coll, lan, ours ? uint16_t{0} : gate.keep(), &r->stale_left);
    if (!ours) {
      r->note = "not needed any more";
      coll->Release();
      CoUninitialize();
      return;
    }
    BSTR proto = SysAllocString(L"UDP");
    const std::wstring name = L"OpenHoD " + std::to_wstring(GetCurrentProcessId());
    BSTR desc = SysAllocString(name.c_str());
    BSTR client = SysAllocString(lan.c_str());
    IStaticPortMapping* mapping = nullptr;
    const HRESULT hr = coll->Add(port, proto, port, client, VARIANT_TRUE, desc, &mapping);
    if (SUCCEEDED(hr) && mapping) {
      r->mapped = true;
      r->external_port = port;
      BSTR ext = nullptr;
      if (SUCCEEDED(mapping->get_ExternalIPAddress(&ext))) r->external_ip = Narrow(ext);
      SysFreeString(ext);
      mapping->Release();
      uint32_t ip = 0;
      if (portmap::ParseIp4(r->external_ip, &ip) && ip && !portmap::IsOutside(ip)) {
        coll->Remove(port, proto);
        r->mapped = false, r->behind = true;
        r->external_port = 0;
        r->external_ip.clear();
        r->note = "the router's own outside address is not a public one: it is behind a second router or the provider's";
      }
    } else {
      char buf[64];
      std::snprintf(buf, sizeof(buf), "the router refused the mapping (0x%08lX)", static_cast<unsigned long>(hr));
      r->note = buf;
    }
    SysFreeString(proto);
    SysFreeString(desc);
    SysFreeString(client);
    coll->Release();
  }
  CoUninitialize();
}

void UnmapOnThisThread(uint16_t port) {
  if (FAILED(CoInitializeEx(nullptr, COINIT_MULTITHREADED))) return;
  std::string note;
  if (IStaticPortMappingCollection* coll = Collection(&note)) {
    BSTR proto = SysAllocString(L"UDP");
    coll->Remove(port, proto);
    SysFreeString(proto);
    coll->Release();
  }
  CoUninitialize();
}

Result RunUpnp(uint16_t port, const std::string& lan, const Gate& gate) {
  Result r;
  r.lan_ip = lan;
  if (lan.empty()) r.note = "no network address found";
  else MapOnThisThread(port, gate, &r);
  return r;
}
#endif

// One Map(): what its two threads and the caller share. The UPnP thread may still look for its router when Map() is back.
struct Race {
  enum class Winner : uint8_t { kNone, kRouter, kUpnp, kBehind };
  std::mutex mu;
  std::condition_variable cv;
  Winner winner = Winner::kNone;
  bool router_done = false, upnp_done = false;
  portmap::Mapping router;
  Result upnp;
  std::shared_ptr<portmap::Keeper> keeper;

  // The UPnP thread, with its router found: true when it is to map the port.
  bool TakeForUpnp() {
    std::unique_lock lock(mu);
    if (winner == Winner::kNone && !router_done) {
      // (a router that is just answering the other road gets to finish: that mapping has a lease)
      if (!keeper->Heard()) keeper->Cancel();
      cv.wait(lock, [&] { return router_done; });
    }
    if (winner != Winner::kNone) return false;
    winner = Winner::kUpnp;
    return true;
  }
};

}  // namespace

static std::string TestGatewayText() {
#if defined(_WIN32)
  std::string text;
  char* value = nullptr;
  size_t size = 0;
  if (_dupenv_s(&value, &size, "HOD_TEST_GATEWAY") == 0 && value) text = value;
  std::free(value);
  return text;
#else
  const char* value = std::getenv("HOD_TEST_GATEWAY");
  return value ? value : "";
#endif
}

bool TestGateway(uint32_t* ip, uint16_t* port) { return ParseTestGateway(TestGatewayText(), ip, port); }

void SetPartsForTest(const Parts* parts) {
  std::lock_guard lock(H().mu);
  H().test_parts = parts != nullptr;
  H().parts = parts ? *parts : Parts{};
}

std::string LanAddress() {
#if defined(_WIN32)
  WSADATA wsa;
  if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) return "";
  using Size = int;
  const auto close_socket = [](SOCKET s) { closesocket(s); };
  const SOCKET none = INVALID_SOCKET;
#else
  using Size = socklen_t;
  const auto close_socket = [](int s) { close(s); };
  const int none = -1;
#endif
  std::string out;
  const auto s = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  if (s != none) {
    sockaddr_in to{};
    to.sin_family = AF_INET;
    to.sin_port = htons(53);
    inet_pton(AF_INET, "192.0.2.1", &to.sin_addr);  // TEST-NET-1: only picks the default route; nothing is sent
    if (connect(s, reinterpret_cast<sockaddr*>(&to), sizeof(to)) == 0) {
      sockaddr_in me{};
      Size len = sizeof(me);
      char buf[INET_ADDRSTRLEN] = {};
      if (getsockname(s, reinterpret_cast<sockaddr*>(&me), &len) == 0 &&
          inet_ntop(AF_INET, &me.sin_addr, buf, sizeof(buf)) && me.sin_addr.s_addr != 0)
        out = buf;
    }
    close_socket(s);
  }
#if defined(_WIN32)
  WSACleanup();
#endif
  return out;
}

Result Map(uint16_t port, std::function<void(const portmap::Event&)> changed) {
  using Winner = Race::Winner;
  Result r;
  r.lan_ip = LanAddress();
  Parts parts;
  uint32_t test_ip = 0;
  {
    std::lock_guard lock(H().mu);
    const Asked asked = WhoIsAsked(TestGatewayText());
    if (H().test_parts) {
      parts = H().parts;
    } else if (asked == Asked::kNobody) {
      r.note = "HOD_TEST_GATEWAY is not 127.x.x.x:port, so nobody is asked";
      return r;
    } else if (asked == Asked::kStandIn && TestGateway(&test_ip, &parts.router.server_port)) {
      parts.router.gateway = [test_ip](portmap::Gateway* g, std::string*) { return g->ip = test_ip, true; };
    } else {
#if defined(_WIN32)
      parts.upnp = &RunUpnp;
#endif
    }
  }
  parts.router.port = port;

  auto race = std::make_shared<Race>();
  race->keeper = std::make_shared<portmap::Keeper>(parts.router);
  race->upnp_done = !parts.upnp;
  if (parts.upnp) {
    std::thread([race, port, lan = r.lan_ip, run = parts.upnp] {
      const Gate gate{[race] { return race->TakeForUpnp(); },
                      [race] {
                        std::lock_guard lock(race->mu);
                        return race->router.port;
                      }};
      Result u = run(port, lan, gate);
      std::lock_guard lock(race->mu);
      if (u.stale_left) {
        std::lock_guard held(H().mu);
        if (H().keeper == race->keeper) H().port = u.stale_left;
      }
      race->upnp = std::move(u);
      race->upnp_done = true;
      race->cv.notify_all();
    }).detach();
  }
  std::thread([race] {
    const portmap::Mapping m = race->keeper->Open();
    std::lock_guard lock(race->mu);
    race->router = m;
    race->router_done = true;
    if (m.way != portmap::Way::kNone) race->winner = Winner::kRouter;
    else if (m.behind) race->winner = Winner::kBehind;
    race->cv.notify_all();
  }).detach();

  std::unique_lock lock(race->mu);
  race->cv.wait(lock, [&] {
    return race->winner == Winner::kRouter || race->winner == Winner::kBehind || (race->router_done && race->upnp_done);
  });
  const portmap::Mapping m = race->router;
  if (race->winner == Winner::kRouter) {
    r.mapped = true;
    r.external_ip = portmap::Ip4(m.ip);
    r.external_port = m.port;
    r.by = portmap::NameOf(m.way);
    {
      std::lock_guard held(H().mu);
      H().keeper = race->keeper;
    }
    race->keeper->Keep(std::move(changed));
    return r;
  }
  if (race->winner == Winner::kBehind) {
    r.behind = true;
    r.note = m.why;
    return r;
  }
  if (parts.upnp) {
    const std::string lan = r.lan_ip;
    r = race->upnp;
    r.lan_ip = lan;
  }
  if (r.mapped) {
    r.by = "UPnP";
    std::lock_guard held(H().mu);
    H().port = port;
  } else {
    r.note = m.why + (r.note.empty() ? "" : "; UPnP: " + r.note);
  }
  return r;
}

void Unmap() {
  uint16_t port;
  std::shared_ptr<portmap::Keeper> keeper;
  std::function<void(uint16_t)> remove;
  {
    std::lock_guard lock(H().mu);
    port = std::exchange(H().port, uint16_t{0});
    keeper = std::exchange(H().keeper, nullptr);
    remove = H().parts.upnp_remove;
  }
  if (keeper) keeper->Close();
  if (!port) return;
  if (remove) return remove(port);
#if defined(_WIN32)
  std::thread t(UnmapOnThisThread, port);
  t.join();
#endif
}

}  // namespace online::game::upnp
