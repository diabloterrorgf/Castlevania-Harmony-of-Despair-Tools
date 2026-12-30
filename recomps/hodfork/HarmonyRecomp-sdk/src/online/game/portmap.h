// OpenHoD online: asks the router to open our UDP port by PCP (RFC 6887) and NAT-PMP (RFC 6886), T-recomp-fork-nat-pmp. Both are
// small UDP messages to port 5351 of the default gateway, the same on every system; upnp.h goes this way and UPnP's side by side.
//
//   - Asked is for this start's own port only. Port 0, which means "all ports" in both protocols, is never sent.
//   - The socket is connected to the gateway: the system drops what others send. Lengths, our port and PCP's nonce are checked.
//   - The router may give another outside port than ours. What it gives is what the direct code has to say.
//   - A mapping has a lease. While the game hosts, the keeper asks for it again every two minutes, so a router that was started
//     again has it back soon; Close() deletes it. After a crash it ends with its lease.
//
// No SDK headers and no log: the caller writes the lines. Everything here blocks its own thread only.
#pragma once

#include <atomic>
#include <condition_variable>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace online::game::portmap {

// IPv4 addresses are numbers here, the first part highest (192.168.1.1 = 0xC0A80101).
struct Gateway {
  uint32_t ip = 0;
  uint64_t network = 0;  // Android: the Wi-Fi network's handle, so that the question goes out there with mobile data on, too
};
// The default gateway (Android: the Wi-Fi or cable network's). False with `why` when there is none to ask.
bool FindGateway(Gateway* out, std::string* why);

// Whether players on the internet can reach this address at all: false for home networks', a provider's shared ones
// (100.64.0.0/10) and those that are no address of one device.
bool IsOutside(uint32_t ip);
std::string Ip4(uint32_t ip);
bool ParseIp4(const std::string& text, uint32_t* out);

enum class Way : uint8_t { kNone, kPcp, kNatPmp };
const char* NameOf(Way way);

struct Options {
  uint16_t port = 0;                                               // our UDP port
  std::function<bool(Gateway*, std::string*)> gateway = &FindGateway;
  uint16_t server_port = 5351;
  std::vector<int> send_ms = {0, 250, 750};                        // when an unanswered question goes out
  int end_ms = 1250;                                               // no answer at all by then: this router doesn't do it
  int pcp_first_ms = 250;                                          // NAT-PMP answered: so long PCP may still
  int close_ms = 300;                                              // how long Close() waits for the router's yes
  uint32_t lease_s = 3600;                                         // what we ask for
  int check_ms = 120000;                                           // the keeper's round
  int retry_ms = 5000;                                             // ... after one without an answer (doubles, up to check_ms)
};

struct Mapping {
  Way way = Way::kNone;       // kNone: not mapped, `why`
  uint32_t ip = 0;            // the router's outside address
  uint16_t port = 0;          // the outside port
  uint32_t lease_s = 0;
  bool heard = false;         // the router answered something
  bool behind = false;        // it would open the port, but its own outside address is no public one
  std::string why;            // in English, for the log; never with an address
};

struct Event {
  enum class Kind : uint8_t {
    kMoved,      // the outside address or port is another one: `now`
    kLost,       // the lease ended and the router gives no new one: `now.why`
    kBack,       // open again, at the same address and port
    kRestarted,  // the router was started again since the last answer (it has the mapping again)
  };
  Kind kind;
  Mapping now;
};

class Keeper {
 public:
  explicit Keeper(Options options);
  ~Keeper();
  Keeper(const Keeper&) = delete;
  Keeper& operator=(const Keeper&) = delete;

  // Asks once. Ends early (kNone) after Cancel().
  Mapping Open();
  // After an Open() that got the port, also when a Cancel() came too late for it: from now on the lease is kept on a thread of its own, which calls `on` for what happens.
  void Keep(std::function<void(const Event&)> on);
  // From any thread: Open() gives up; whatever it may have got is deleted before it returns.
  void Cancel();
  // From any thread: the router has answered something.
  bool Heard() const { return heard_.load(); }
  // Stops the keeper and deletes the mapping. Waits close_ms at most for the router.
  void Close();

 private:
  Mapping Ask(Way only);
  void Release();
  void Run();

  Options o_;
  uint8_t nonce_[12];
  std::atomic<bool> stop_{false}, heard_{false};
  bool closed_ = false;          // under mu_: Close() came, no keeper after it
  std::mutex mu_;                // stop_ for the keeper's wait, thread_
  std::condition_variable cv_;
  std::thread thread_;
  std::function<void(const Event&)> on_;
  // Open's thread, then the keeper's, then Close's: never two at once
  Mapping now_;
  bool sent_pcp_ = false, sent_pmp_ = false;  // a mapping may stand on the router by this way
  uint32_t epoch_ = 0;           // the router's clock at its last answer, 0 = none
  int64_t epoch_at_ = 0;         // ... and ours, ms
  bool restarted_ = false;
};

namespace wire {  // (the messages, for the tests)
struct Answer {
  enum class Kind : uint8_t { kBad, kAddress, kMap, kPcp, kNoPcp, kNoNatPmp } kind = Kind::kBad;
  int result = 0;  // 0 = yes
  uint32_t epoch = 0, ip = 0, lease_s = 0;
  uint16_t port = 0;
};
std::vector<uint8_t> AskAddress();
// Empty for port 0.
std::vector<uint8_t> AskMap(uint16_t inside, uint16_t outside, uint32_t lease_s);
std::vector<uint8_t> AskPcp(const uint8_t nonce[12], uint32_t self, uint16_t inside, uint16_t outside, uint32_t outside_ip, uint32_t lease_s);
Answer Read(const uint8_t* data, size_t size, uint16_t inside, const uint8_t nonce[12]);
}  // namespace wire

}  // namespace online::game::portmap
