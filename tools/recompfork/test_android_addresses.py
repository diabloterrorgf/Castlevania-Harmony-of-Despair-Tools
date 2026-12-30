"""What a phone's network library makes of the device's own addresses (patches/gns-android-addresses.patch, B-android-relay-no-addresses).

  py -3 -I tools/recompfork/test_android_addresses.py [--source GNS]     on Windows, under a minute; nothing is sent anywhere

GameNetworkingSockets' GetLocalAddresses() is taken out of the source as it stands, with our patch on it, and compiled as for Android with a
made-up getifaddrs(): no address, a refusal, Wi-Fi and mobile data at once, a VPN, IPv6 only. Without the patch each list has to come
back as "false", or the test itself is broken."""
import argparse
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import fork_env as fe  # noqa: E402

FILE = "src/steamnetworkingsockets/clientlib/steamnetworkingsockets_socketthread.cpp"
PATCH = os.path.join(HERE, "patches", "gns-android-addresses.patch")
HEAD = r"""
#define STEAMNETWORKINGSOCKETS_STATIC_LINK
#include <steam/steamnetworkingtypes.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
typedef unsigned char byte_; typedef uint32_t u32;
#define IsAndroid() true
#define IsPosix() true
#define IsPlaystation() false
#define IsNintendoSwitch() false
#define IsWindows() false
#define SpewError(...) ((void)0)
#define AssertMsg(...) ((void)0)
#define BigDWord(x) __builtin_bswap32(x)
#define AF_INET 2
#define AF_INET6 10
#define IFF_LOOPBACK 8
struct sockaddr { unsigned short sa_family; };
struct in_addr_ { u32 s_addr; }; struct in6_addr_ { unsigned char s6_addr[16]; };
struct sockaddr_in { unsigned short sin_family, sin_port; in_addr_ sin_addr; };
struct sockaddr_in6 { unsigned short sin6_family, sin6_port; u32 sin6_flowinfo; in6_addr_ sin6_addr; u32 scope; };
struct ifaddrs { ifaddrs *ifa_next; const char *ifa_name; unsigned ifa_flags; sockaddr *ifa_addr, *ifa_netmask; };
template <class T> struct CUtlVector { std::vector<T> v; T *AddToTailGetPtr() { v.emplace_back(); return &v.back(); } };
struct LocalAddress_t { SteamNetworkingIPAddr m_addr; int m_nPrefixLen = 0; };
static ifaddrs *g_list; static int g_rc, g_freed;
static int getifaddrs(ifaddrs **p) { if (g_rc) return g_rc; *p = g_list; return 0; }
static void freeifaddrs(ifaddrs *) { ++g_freed; }
"""
MAIN = r"""
struct Row { ifaddrs i{}; sockaddr_in6 a{}, m{}; };
static std::vector<Row *> rows;
static void v6(sockaddr_in6 &s, std::initializer_list<int> head, int last) { s.sin6_family = AF_INET6; int n = 0; for (int x : head) s.sin6_addr.s6_addr[n++] = (unsigned char)x; s.sin6_addr.s6_addr[15] = (unsigned char)last; }
static void mask6(sockaddr_in6 &s, int bits) { s.sin6_family = AF_INET6; for (int i = 0; i < bits; ++i) s.sin6_addr.s6_addr[i / 8] |= 0x80 >> (i % 8); }
static Row *add(unsigned flags) { Row *r = new Row; r->i.ifa_flags = flags; if (!rows.empty()) rows.back()->i.ifa_next = &r->i; rows.push_back(r); return r; }
static Row *four(int a, int b, int c, int d, u32 mask, unsigned flags = 0x41) {
  Row *r = add(flags); auto *s = (sockaddr_in *)&r->a; s->sin_family = AF_INET; s->sin_addr.s_addr = BigDWord((u32)a << 24 | b << 16 | c << 8 | d);
  r->i.ifa_addr = (sockaddr *)s; if (mask) { auto *m = (sockaddr_in *)&r->m; m->sin_family = AF_INET; m->sin_addr.s_addr = BigDWord(mask); r->i.ifa_netmask = (sockaddr *)m; } return r; }
static Row *six(std::initializer_list<int> head, int last, int bits, unsigned flags = 0x41) { Row *r = add(flags); v6(r->a, head, last); mask6(r->m, bits); r->i.ifa_addr = (sockaddr *)&r->a; r->i.ifa_netmask = (sockaddr *)&r->m; return r; }
static void say(const char *name) {
  g_list = rows.empty() ? nullptr : &rows[0]->i; g_freed = 0; CUtlVector<LocalAddress_t> got; bool ok = GetLocalAddresses(&got);
  printf("%s|%d|%d|", name, ok, g_freed);
  for (auto &e : got.v) { if (e.m_addr.IsIPv4()) { u32 x = e.m_addr.GetIPv4(); printf("%u.%u.%u.%u/%d ", x >> 24, x >> 16 & 255, x >> 8 & 255, x & 255, e.m_nPrefixLen); } else { for (int i = 0; i < 16; ++i) printf("%02x", e.m_addr.m_ipv6[i]); printf("/%d ", e.m_nPrefixLen); } }
  printf("\n"); rows.clear(); g_rc = 0; }
int main() {
  say("nothing");
  g_rc = -1; say("refused");
  four(127, 0, 0, 1, 0xff000000, 0x49); six({}, 1, 128, 0x49); say("loopback");
  four(127, 0, 0, 1, 0xff000000, 0); six({}, 1, 128, 0); say("loopback without its flag");
  four(169, 254, 7, 7, 0xffff0000); six({0xfe, 0x80}, 9, 64); say("link local");
  add(0x41); { Row *r = add(0x41); r->a.sin6_family = 17; r->i.ifa_addr = (sockaddr *)&r->a; } four(192, 168, 1, 20, 0xffffff00); say("no address, and another kind");
  four(192, 168, 1, 20, 0xffffff00); four(10, 21, 3, 4, 0xfffffffc); say("Wi-Fi and mobile data");
  four(192, 168, 1, 20, 0xffffff00); four(10, 8, 0, 2, 0xffffffff, 0x1091); say("VPN");
  six({0x20, 0x01, 0x0d, 0xb8}, 5, 64); four(192, 0, 0, 4, 0xffffffff); say("IPv6 with 464xlat");
  six({0x20, 0x01, 0x0d, 0xb8}, 5, 64); say("IPv6 only");
  four(192, 168, 1, 20, 0); four(192, 168, 1, 21, 0xff00ff00); say("no mask, and a broken one");
}
"""
V6 = "20010db8000000000000000000000005/64"
WANT = {"nothing": (1, 1, []), "refused": (0, 0, []), "loopback": (1, 1, []), "loopback without its flag": (1, 1, []), "link local": (1, 1, []),
        "no address, and another kind": (1, 1, ["192.168.1.20/24"]), "Wi-Fi and mobile data": (1, 1, ["192.168.1.20/24", "10.21.3.4/30"]),
        "VPN": (1, 1, ["192.168.1.20/24", "10.8.0.2/32"]), "IPv6 with 464xlat": (1, 1, [V6, "192.0.0.4/32"]), "IPv6 only": (1, 1, [V6]),
        "no mask, and a broken one": (1, 1, ["192.168.1.20/0", "192.168.1.21/0"])}


def part(text):
    """GetLocalAddresses() and what it calls, as they stand in the source."""
    a = text.index("inline bool GetLocalAddresses_IsReserved(")
    m = re.compile(r"\nbool GetLocalAddresses\(.*?\n}\n", re.S).search(text, a)
    return text[a:m.end()]


def both(text):
    """The source with our patch and without it (its lines for this file put in or turned back), whichever of the two `text` is."""
    with open(PATCH, encoding="utf-8") as f:
        hunk = f.read().split("diff --git ")[-1]
    ours, was = ([x[1:] for x in hunk.split("\n") if x.startswith(c) and not x.startswith(c * 3)] for c in "+-")
    ours, was = "\n".join(ours), "\n".join(was)
    if text.count(ours) == 1:
        return text, text.replace(ours, was)
    if text.count(was) == 1:   # (a source as it comes: the PC's library is built from one)
        return text.replace(was, ours), text
    raise SystemExit("the patch does not fit this source: " + PATCH)


def run(body, include, env, tmp, name):
    src, exe = os.path.join(tmp, name + ".cpp"), os.path.join(tmp, name + ".exe")
    with open(src, "w", encoding="utf-8", newline="\n") as f:
        f.write(HEAD + body + MAIN)
    r = subprocess.run([fe.which("clang++", env), "-std=c++17", "-O1", "-w", "-I" + include, src, "-o", exe], env=env, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("does not compile:\n" + r.stderr[:3000])
    out = subprocess.run([exe], capture_output=True, text=True, timeout=30)
    if out.returncode:
        raise SystemExit("%s ended with %d" % (name, out.returncode))
    return {n: (int(ok), int(freed), a.split()) for n, ok, freed, a in (x.split("|") for x in out.stdout.splitlines())}


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--source", default=os.path.join(fe.FORK, "gns"))
    src = ap.parse_args().source
    with open(os.path.join(src, FILE), encoding="utf-8") as f:
        text = f.read()
    env, bad = fe.build_env(), 0
    patched, plain = both(text)
    with tempfile.TemporaryDirectory(prefix="android_addresses_") as tmp:
        got = run(part(patched), os.path.join(src, "include"), env, tmp, "patched")
        old = run(part(plain), os.path.join(src, "include"), env, tmp, "as_it_comes")
    for n, want in WANT.items():
        good = got.get(n) == want
        bad += not good
        print("%s  %s%s" % ("ok  " if good else "FAIL", n, "" if good else ": %s, wanted %s" % (got.get(n), want)))
    proof = len(old) == len(WANT) and all(v == (0, 0, []) for v in old.values())
    print("%s  without the patch no list is ever read" % ("ok  " if proof else "FAIL"))
    bad += not proof
    print("ANDROID ADDRESSES %s" % ("OK" if not bad else "FAILED: %d" % bad))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
