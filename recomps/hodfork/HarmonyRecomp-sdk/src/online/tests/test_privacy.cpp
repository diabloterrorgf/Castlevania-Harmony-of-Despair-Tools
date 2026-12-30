// OpenHoD online: what a log line may say about a player (privacy.h, B-fork-log-shows-address). Run by src/online/tests/run_tests.cmd.
// The addresses are the ones set aside for examples (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24, 2001:db8::/32).
#include <cstdio>
#include <string>

#include "../game/privacy.h"

static int g_failures = 0, g_checks = 0;
static void Same(const std::string& in, const std::string& want, int line) {
  ++g_checks;
  const std::string got = online::privacy::Private(in);
  if (got == want) return;
  std::printf("FAIL line %d: '%s'\n  gives  '%s'\n  wanted '%s'\n", line, in.c_str(), got.c_str(), want.c_str());
  ++g_failures;
}
#define SAME(in, want) Same(in, want, __LINE__)
#define STAYS(in) Same(in, in, __LINE__)

int main() {
  using namespace online::privacy;
  SetFull(false);
  // Addresses: numbered in the order they come, the same one always the same number.
  SAME("router: it forwards UDP port 50001 to our port 47661 (by PCP; outside address 203.0.113.7)", "router: it forwards UDP port 50001 to our port 47661 (by PCP; outside address <address 1>)");
  SAME("198.51.100.20:47661 did not answer, 203.0.113.7 did.", "<address 2>:47661 did not answer, <address 1> did.");
  SAME("203.0.113.7", "<address 1>");
  SAME("'198.51.100.20'", "'<address 2>'");
  SAME("ip=203.0.113.7/24", "ip=<address 1>/24");
  // A home network's, this PC's, none at all.
  STAYS("listening on 192.168.1.5, 10.0.0.2, 172.16.0.1, 172.31.255.1, 169.254.3.4 and 127.0.0.1 only");
  STAYS("0.0.0.0, 255.255.255.255, 224.0.0.1");
  SAME("172.32.0.1", "<address 3>");
  SAME("100.64.0.9", "<address 4>");  // (a provider's network: not the player's own)
  // Not addresses.
  STAYS("game 2.04, OpenHoD 0.15.0, SDK 0.15.0.3, driver 32.0.15.6094, v203.0.113.7, 203.0.113, 203.0.113.7.1, 1203.0.113.7, 203.0.113.256");
  STAYS("12:34:56, 1:2:3, a ratio of 16:9, std::string, online::game, dead::beef, 00:1A:2B:3C:4D:5E, ::1, ::");
  STAYS("a message of type 12 from member 3 (64 bytes); link to 'Ann': IP direct; 60.0 packets, 11.5 ms");
  // IPv6.
  SAME("[2001:db8::1]:47661 answered", "[<address 5>]:47661 answered");
  SAME("2001:db8:1:2:3:4:5:6", "<address 6>");
  SAME("host 2001:db8::1: gone", "host <address 5>: gone");
  STAYS("fe80::1ff:fe23:4567:890a, fd12:3456::1");
  SAME("::ffff:203.0.113.7", "::ffff:<address 1>");
  // A direct code: never its key, whatever stands before it.
  const std::string key = "ABCDEFGHIJKLMNOPQRSTUVWX23";
  SAME("join string 203.0.113.7:47661#" + key, "join string <address 1>:47661#<key>");
  SAME("join string 192.168.1.5:47661#" + key + ", as asked", "join string 192.168.1.5:47661#<key>, as asked");
  SAME("'[2001:db8::1]:47661#" + key + "'", "'[<address 5>]:47661#<key>'");
  SAME("my-home.example.org:47661#abcdefgh", "<address 7>:47661#<key>");
  SAME("again my-home.example.org:47661#abcdefgh", "again <address 7>:47661#<key>");
  SAME("localhost:47661#" + key, "localhost:47661#<key>");
  STAYS("not a join string (ip:port#KEY)");
  STAYS("chapter #12, 3 #a");
  AddSecret(key);
  AddSecret("no");  // (too short to be one)
  SAME("the key " + key + " is wrong, no " + key + ".", "the key <key> is wrong, no <key>.");
  AddSecret("203.0.113.9:47661" + key);
  SAME("hod.join: not a join string: 203.0.113.9:47661" + key, "hod.join: not a join string: <key>");
  // An IPv6 address with its port and no brackets, as a player may type it; a host's name by itself.
  SAME("not an ip:port address: 2001:db8::1:47661", "not an ip:port address: <address 5>:47661");
  SAME("2001:db8:1:2:3:4:5:6:47661", "<address 6>:47661");
  SAME("2001:db8:1:2:3:4:5:6:8080 answered", "<address 6>:8080 answered");
  STAYS("12:34:56789, abcd:12345, 1:2:3:4:5:6:7:8:9:10");
  STAYS("cannot connect to my-server.example.net:47661");
  AddHost("my-server.example.net");
  AddHost("localhost");
  SAME("cannot connect to my-server.example.net:47661", "cannot connect to <address 8>:47661");
  STAYS("not-my-server.example.net, my-server.example.networks, localhost");
  AddHost("address");
  SAME("no address: address, addresses", "no <address 9>: <address 9>, addresses");
  // Steam ids and rooms, in both forms.
  SAME("76561198000001234 left", "..1234 left");
  SAME("restarted into Steam lobby 109775240000005678; closing", "restarted into Steam lobby ..5678; closing");
  SAME("skipping lobby 0186000012345678 of 'Ann', peer 0110000100ABCDEF", "skipping lobby ..5678 of 'Ann', peer ..CDEF");
  STAYS("peer FE12345678ABCDEF, session 0000000012345678, obj 82ABCDEF, 12345678901234567, 0123456789abcdef0123456789abcdef");
  SAME("steam:76561198000001234", "steam:..1234");
  // What stays must not cost the line around it.
  STAYS("");
  STAYS("#");
  STAYS(std::string(5000, ':'));
  // Our tests' switch.
  SetFull(true);
  STAYS("join string 203.0.113.7:47661#" + key);
  SetFull(false);

  std::printf("test_privacy: %d checks, %d failed\n", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
