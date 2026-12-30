// OpenHoD online: the default gateway, the one device portmap.cpp asks (portmap.h, FindGateway).
//   * Windows: the route to an address on the internet (nothing is sent).
//   * Linux: /proc/net/route.
//   * Android: ConnectivityManager, for the Wi-Fi or cable network. It needs ACCESS_NETWORK_STATE, which the app has.

#include "portmap.h"

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#include <iphlpapi.h>
#pragma comment(lib, "iphlpapi.lib")
#elif defined(__ANDROID__)
#include <jni.h>

#include <SDL3/SDL_system.h>
#else
#include <arpa/inet.h>

#include <fstream>
#include <sstream>
#endif

namespace online::game::portmap {

#if defined(_WIN32)

bool FindGateway(Gateway* out, std::string* why) {
  MIB_IPFORWARDROW row{};
  if (GetBestRoute(htonl(0xC0000201), 0, &row) != NO_ERROR) {  // (192.0.2.1, TEST-NET-1)
    *why = "no network";
    return false;
  }
  out->ip = ntohl(row.dwForwardNextHop);
  if (out->ip == 0 || row.dwForwardType != MIB_IPROUTE_TYPE_INDIRECT) {
    *why = "this network has no router to ask";
    return false;
  }
  return true;
}

#elif defined(__ANDROID__)

namespace {

// Calls into Java from any thread. A call that throws gives null or 0, and nothing after it is called with that.
class Java {
 public:
  // SDL's own way to a thread's JNIEnv, every time: SDL attaches the thread, remembers that JNIEnv for its own calls
  // (SDL_GetAndroidActivity) and detaches the thread when it ends. Detaching it here would leave SDL with a dead one.
  Java() : env_(static_cast<JNIEnv*>(SDL_GetAndroidJNIEnv())) {
    if (!env_) return;
    framed_ = env_->PushLocalFrame(32) == 0;
    if (!framed_) env_->ExceptionClear();
  }
  ~Java() {
    if (framed_) env_->PopLocalFrame(nullptr);
  }
  Java(const Java&) = delete;
  Java& operator=(const Java&) = delete;

  bool ok() const { return framed_; }
  JNIEnv* env() const { return env_; }
  template <class... Args>
  jobject Object(jobject o, const char* cls, const char* name, const char* sig, Args... args) {
    jmethodID m = Method(o, cls, name, sig);
    jobject r = m ? env_->CallObjectMethod(o, m, args...) : nullptr;
    return Failed() ? nullptr : r;
  }
  template <class... Args>
  bool Bool(jobject o, const char* cls, const char* name, const char* sig, Args... args) {
    jmethodID m = Method(o, cls, name, sig);
    const jboolean r = m ? env_->CallBooleanMethod(o, m, args...) : JNI_FALSE;
    return !Failed() && r == JNI_TRUE;
  }
  jint Int(jobject o, const char* cls, const char* name) {
    jmethodID m = Method(o, cls, name, "()I");
    const jint r = m ? env_->CallIntMethod(o, m) : 0;
    return Failed() ? 0 : r;
  }
  jlong Long(jobject o, const char* cls, const char* name) {
    jmethodID m = Method(o, cls, name, "()J");
    const jlong r = m ? env_->CallLongMethod(o, m) : 0;
    return Failed() ? 0 : r;
  }
  // The references made in one round of a loop, however many rounds there are.
  class Frame {
   public:
    explicit Frame(Java& j) : env_(j.env()), ok_(env_->PushLocalFrame(32) == 0) {
      if (!ok_) env_->ExceptionClear();
    }
    ~Frame() {
      if (ok_) env_->PopLocalFrame(nullptr);
    }
    Frame(const Frame&) = delete;
    Frame& operator=(const Frame&) = delete;

   private:
    JNIEnv* env_;
    bool ok_;
  };
  bool Failed() {
    if (!env_->ExceptionCheck()) return false;
    env_->ExceptionClear();
    return true;
  }

 private:
  jmethodID Method(jobject o, const char* cls, const char* name, const char* sig) {
    if (!o) return nullptr;
    jclass c = env_->FindClass(cls);
    jmethodID m = c ? env_->GetMethodID(c, name, sig) : nullptr;
    if (c) env_->DeleteLocalRef(c);
    return Failed() ? nullptr : m;
  }

  JNIEnv* env_;
  bool framed_ = false;
};

constexpr char kManager[] = "android/net/ConnectivityManager", kCaps[] = "android/net/NetworkCapabilities";
constexpr jint kWifi = 1, kEthernet = 3, kVpn = 4;  // NetworkCapabilities.TRANSPORT_*

// The IPv4 address of the default route's gateway in a LinkProperties, 0 = none.
uint32_t GatewayOf(Java& j, jobject properties) {
  jobject routes = j.Object(properties, "android/net/LinkProperties", "getRoutes", "()Ljava/util/List;");
  const jint n = j.Int(routes, "java/util/List", "size");
  for (jint i = 0; i < n; ++i) {
    const Java::Frame frame(j);
    jobject route = j.Object(routes, "java/util/List", "get", "(I)Ljava/lang/Object;", i);
    if (!j.Bool(route, "android/net/RouteInfo", "isDefaultRoute", "()Z")) continue;
    jobject at = j.Object(route, "android/net/RouteInfo", "getGateway", "()Ljava/net/InetAddress;");
    auto bytes = static_cast<jbyteArray>(j.Object(at, "java/net/InetAddress", "getAddress", "()[B"));
    if (!bytes || j.env()->GetArrayLength(bytes) != 4) continue;  // (IPv6)
    jbyte b[4] = {};
    j.env()->GetByteArrayRegion(bytes, 0, 4, b);
    if (j.Failed()) continue;
    uint32_t ip = 0;
    for (const jbyte v : b) ip = ip << 8 | static_cast<uint8_t>(v);
    if (ip) return ip;
  }
  return 0;
}

}  // namespace

bool FindGateway(Gateway* out, std::string* why) {
  *why = "no Wi-Fi network with a router";
  Java j;
  if (!j.ok()) return false;
  jobject activity = static_cast<jobject>(SDL_GetAndroidActivity());
  jobject manager = activity ? j.Object(activity, "android/content/Context", "getSystemService", "(Ljava/lang/String;)Ljava/lang/Object;",
                                        j.env()->NewStringUTF("connectivity"))
                             : nullptr;
  if (!manager) return false;
  const auto caps_of = [&](jobject network) {
    return j.Object(manager, kManager, "getNetworkCapabilities", "(Landroid/net/Network;)Landroid/net/NetworkCapabilities;", network);
  };
  const auto has = [&](jobject caps, jint transport) { return j.Bool(caps, kCaps, "hasTransport", "(I)Z", transport); };
  const auto take = [&](jobject network) {
    jobject caps = network ? caps_of(network) : nullptr;
    if (!caps || has(caps, kVpn) || !(has(caps, kWifi) || has(caps, kEthernet))) return false;
    out->ip = GatewayOf(j, j.Object(manager, kManager, "getLinkProperties", "(Landroid/net/Network;)Landroid/net/LinkProperties;", network));
    out->network = static_cast<uint64_t>(j.Long(network, "android/net/Network", "getNetworkHandle"));
    return out->ip != 0 && out->network != 0;
  };
  jobject active = j.Object(manager, kManager, "getActiveNetwork", "()Landroid/net/Network;");
  // (a VPN takes the game's answers another way than the router's port: nobody would get in)
  if (active && has(caps_of(active), kVpn)) {
    *why = "this device is on a VPN";
    return false;
  }
  if (take(active)) return true;
  auto all = static_cast<jobjectArray>(j.Object(manager, kManager, "getAllNetworks", "()[Landroid/net/Network;"));
  const jsize n = all ? j.env()->GetArrayLength(all) : 0;
  for (jsize i = 0; i < n; ++i) {
    const Java::Frame frame(j);
    jobject network = j.env()->GetObjectArrayElement(all, i);
    if (!j.Failed() && take(network)) return true;
  }
  *out = Gateway{};
  return false;
}

#else

bool FindGateway(Gateway* out, std::string* why) {
  std::ifstream f("/proc/net/route");
  std::string line;
  unsigned long best = ~0ul;
  std::getline(f, line);  // (the headings)
  while (std::getline(f, line)) {
    std::istringstream in(line);
    std::string name;
    unsigned long to = 1, by = 0, flags = 0, used = 0, uses = 0, metric = 0, mask = 1;
    if (!(in >> name >> std::hex >> to >> by >> flags >> std::dec >> used >> uses >> metric >> std::hex >> mask)) continue;
    if (to || mask || !by || (flags & 3) != 3 || metric >= best) continue;  // (up, by a gateway)
    best = metric;
    out->ip = ntohl(static_cast<uint32_t>(by));
  }
  if (out->ip) return true;
  *why = "this network has no router to ask";
  return false;
}

#endif

}  // namespace online::game::portmap
