// Offline checks for roster_core.h (the character roster's pure part: roster.txt, the swap cycle, characters.json,
// SHA-256, the online part with a simulation of peers in one room). Build and run:
//   clang++ -std=c++20 -O1 tools/hodproxy/test_roster.cpp -o work/roster_dev/out/test_roster.exe
#include <windows.h>
#include "roster_core.h"
#include <cstdio>
#include <string>

static int g_fail = 0, g_n = 0;
#define CHECK(c)                                                                \
  do {                                                                          \
    g_n++;                                                                      \
    if (!(c)) g_fail++, std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); \
  } while (0)

using namespace roster;

static const char* U1 = "11111111-1111-4111-8111-111111111111";
static const char* U2 = "22222222-2222-4222-8222-222222222222";
static const char* U3 = "33333333-3333-4333-8333-333333333333";
static const char* U4 = "44444444-4444-4444-8444-444444444444";
static const char* M1 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";

static std::string base() {
  std::string t = "# a comment\nroster 1\nroot game C:\\g\\assets\nroot content C:\\g\\user\\pk\n";
  t += std::string("seat 12 soma ") + U1 + " " + M1 + "\n";
  t += std::string("seat 13 simon ") + U2 + " " + M1 + "\n";
  t += std::string("bench 17 soma ") + U3 + " " + M1 + "\n";
  t += std::string("bench 18 soma ") + U4 + " " + M1 + "\r\n";
  return t;
}
static bool parses(const std::string& t, State& s, char* why) { return parse(t.data(), t.size(), s, why, 300); }

static void test_parse() {
  State s;
  char why[300] = {0};
  std::string t = base();
  t += std::string("alias 12 ") + U1 + " content:somapk/data/opd/player/ch12/p_ch12.opd\tC:\\f\\roster\\12\\p_ch12.opd\n";
  t += std::string("alias 12 ") + U3 + " content:somapk/data/opd/player/ch12/p_ch12.opd\tC:\\f\\roster\\17\\p_ch12.opd\n";
  std::string rows = std::string("rows ") + U3 + " ";
  for (int i = 0; i < 290; i++) rows += i == 0 ? "ab" : "00";
  t += rows + "\n";
  CHECK(parses(t, s, why));
  if (!s.on) return (void)std::printf("  why: %s\n", why);
  CHECK(s.on);
  CHECK(s.ch.size() == 4);
  CHECK(s.holder[0] == 0 && s.holder[1] == 1 && s.holder[2] == -1 && s.holder[3] == -1);
  CHECK(s.home_of_seat[0] == 0 && s.home_of_seat[1] == 1);
  CHECK(s.ch[2].home == 17 && s.ch[2].eng == 17 && s.ch[2].rows[0] == 0xAB && s.ch[2].rows[1] == 0);
  CHECK(s.alias.size() == 2 && s.alias[1].ch == 2 && s.alias[1].seat == 12);
  CHECK(alias_game_path(s, s.alias[0]) == L"C:\\g\\user\\pk\\somapk\\data\\opd\\player\\ch12\\p_ch12.opd");
  CHECK(s.alias[1].real == L"C:\\f\\roster\\17\\p_ch12.opd");

  // refusals: each refuses the whole file, s untouched
  struct Bad {
    std::string text;
    const char* why;
  } bads[] = {
      {"roster 2\n", "first line"},
      {"", "empty"},
      {base() + "seat 12 soma " + U3 + " " + M1 + "\n", "seat listed twice"},
      {base() + "bench 19 soma " + U1 + " " + M1 + "\n", "character listed twice"},
      {base() + "bench 16 soma 55555555-5555-4555-8555-555555555555 " + M1 + "\n", "bench <17-31>"},
      {base() + "bench 32 soma 55555555-5555-4555-8555-555555555555 " + M1 + "\n", "bench <17-31>"},
      {base() + "seat 11 soma 55555555-5555-4555-8555-555555555555 " + M1 + "\n", "seat <12-15>"},
      {base() + "seat 014 soma 55555555-5555-4555-8555-555555555555 " + M1 + "\n", "seat <12-15>"},
      {base() + "seat 14 Soma 55555555-5555-4555-8555-555555555555 " + M1 + "\n", "seat <12-15>"},
      {base() + "seat 14 soma xyz " + M1 + "\n", "seat <12-15>"},
      {base() + "seat 14 soma 55555555-5555-4555-8555-555555555555 " + M1 + " extra\n", "seat <12-15>"},
      {base() + "frobnicate\n", "unknown"},
      {base() + "root other C:\\x\n", "root other"},
      {base() + "root game C:\\x\n", "twice"},
      {base() + "rows " + U1 + " " + std::string(580, '0') + "\n", "seated"},
      {base() + "rows 55555555-5555-4555-8555-555555555555 " + std::string(580, '0') + "\n", "no seat or bench"},
      {base() + "rows " + U3 + " " + std::string(578, '0') + "\n", "580 hex"},
      {base() + "rows " + U3 + " " + std::string(578, '0') + "zz\n", "not hex"},
      {base() + "alias 12 " + U2 + " a.opd\tC:\\x\\a.opd\n", "template is not the seat's"},
      {base() + "alias 14 " + U1 + " a.opd\tC:\\x\\a.opd\n", "no seat line"},
      {base() + "alias 12 " + U1 + " a.opd C:\\x\\a.opd\n", "without a tab"},
      {base() + "alias 12 " + U1 + " a.opd\trelative\\a.opd\n", "absolute"},
      {base() + "alias 12 " + U1 + " a.opd\tC:\\x\\a.opd\n" + "alias 12 " + U1 + " a.opd\tC:\\x\\b.opd\n", "twice"},
      {base() + "alias 12 55555555-5555-4555-8555-555555555555 a.opd\tC:\\x\\a.opd\n", "no seat or bench"},
      {"roster 1\nseat 12 soma " + std::string(U1) + " " + M1 + "\nalias 12 " + U1 + " a.opd\tC:\\x\\a.opd\n", "root"},
  };
  for (auto& b : bads) {
    State z;
    char w[300] = {0};
    bool ok = parses(b.text, z, w);
    CHECK(!ok && !z.on);
    if (ok || !strstr(w, b.why)) std::printf("  (case '%s': %s)\n", b.why, w);
    CHECK(strstr(w, b.why) != nullptr);
  }
  // a BOM and CRLF are fine
  State z;
  CHECK(parses("\xEF\xBB\xBF" + base(), z, why) && z.ch.size() == 4);
  // every benched character dropped this start: just the header, the feature stays on (ids >= 17 still cut)
  State e;
  CHECK(parses("roster 1\n", e, why) && e.on && e.ch.empty() && e.holder[0] == -1);
}

static void test_cycle() {
  State s;
  char why[300];
  std::string t = base() + "seat 14 soma 55555555-5555-4555-8555-555555555555 " + M1 + "\n";
  CHECK(parses(t, s, why));
  int c5 = char_by_uuid(s, "55555555-5555-4555-8555-555555555555");
  // seat 12 (soma): holder U1; candidates: U1, (U5 is on 14: skipped), U3, U4
  CHECK(next_for_seat(s, 0) == 2);
  s.holder[0] = 2;   // U3 on 12
  CHECK(next_for_seat(s, 0) == 3);
  s.holder[0] = 3;
  CHECK(next_for_seat(s, 0) == 0);   // (wraps to the seat's own)
  // seat 14 (soma, holder U5): U1 is seat 12's own (never on 14); U4 sits on 12: U3 only
  CHECK(next_for_seat(s, 2) == 2);
  s.holder[2] = 2;   // U3 on 14
  CHECK(next_for_seat(s, 2) == c5);   // (back to the seat's own)
  s.holder[0] = 0;   // U1 back on 12, U4 free
  CHECK(next_for_seat(s, 2) == 3);   // (the cycle U5, U3, U4: U3 -> U4 now that U4 is free)
  s.holder[2] = c5;
  CHECK(next_for_seat(s, 2) == 2);
  // seat 13 (simon): nobody else of its template
  CHECK(next_for_seat(s, 1) == -1);
  // seat 15: no seat line
  CHECK(next_for_seat(s, 3) == -1);
  // blocked characters are skipped, unless they hold the seat
  State b;
  CHECK(parses(base(), b, why));
  b.ch[2].blocked = true;
  CHECK(next_for_seat(b, 0) == 3);
  b.holder[0] = 2;   // (a blocked one holding the seat still cycles on)
  CHECK(next_for_seat(b, 0) == 3);
  CHECK(seat_of(b, 2) == 0 && seat_of(b, 0) == -1);
}

static void test_sha() {
  Sha256 h;
  char out[65];
  h.hex(out);
  CHECK(!strcmp(out, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"));
  Sha256 a;
  a.add((const uint8_t*)"abc", 3);
  a.hex(out);
  CHECK(!strcmp(out, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"));
  Sha256 l;   // (two blocks, fed in odd pieces)
  const char* m = "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
  for (size_t i = 0; i < strlen(m); i += 5) l.add((const uint8_t*)m + i, strlen(m + i) < 5 ? strlen(m + i) : 5);
  l.hex(out);
  CHECK(!strcmp(out, "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"));
  Sha256 big;   // (15,104 bytes: the save's size)
  std::string z(15104, 'x');
  big.add((const uint8_t*)z.data(), z.size());
  big.hex(out);
  CHECK(strlen(out) == 64);
}

static void test_json() {
  State s;
  char why[300];
  CHECK(parses(base(), s, why));
  s.ch[2].rows[0] = 0x7F;
  s.holder[0] = 3;   // (U4 on 12: U1 and U3 benched)
  std::string j = characters_json(s, "2026-12-05T00:00:00Z", "ab12000000000000000000000000000000000000000000000000000000000000");
  std::printf("  %s", j.substr(0, 200).c_str());
  CHECK(j.find("\"format\": 1") != std::string::npos);
  CHECK(j.find("\"save_sha256\": \"ab1200") != std::string::npos);
  CHECK(j.find(std::string("\"12\": {\"character\": \"") + U4) != std::string::npos);
  CHECK(j.find(std::string("\"13\": {\"character\": \"") + U2) != std::string::npos);
  CHECK(j.find("\"14\"") == std::string::npos);
  CHECK(j.find(std::string("\"") + U1 + "\": {\"mod\"") != std::string::npos);
  CHECK(j.find(std::string("\"") + U3 + "\": {\"mod\": \"" + M1 + "\", \"rows\": \"7f00") != std::string::npos);
  CHECK(j.find(std::string("\"") + U4 + "\": {\"mod\"") == std::string::npos);   // (seated: not on the bench)
  if (const char* out = getenv("ROSTER_JSON_OUT")) {   // (for the Mod Loader's reader: tools/hodlib/charsave.py)
    FILE* f = fopen(out, "wb");
    if (f) fwrite(j.data(), 1, j.size(), f), fclose(f);
  }
  size_t r = j.find("\"rows\": \"");
  CHECK(r != std::string::npos && j.find('"', r + 9) - (r + 9) == 580);
}

static void test_refused() {
  std::string t = base();
  t += std::string("alias 12 ") + U1 + " content:pk/a.opd\tC:\\f\\12\\a.opd\n";
  t += std::string("alias 12 ") + U3 + " content:pk/a.opd\tC:\\f\\17\\a.opd\n";
  t += std::string("alias 12 ") + U4 + " content:pk/a.opd\tC:\\f\\18\\a.opd\n";
  char why[300];
  int said = 0;
  auto say = [&](const char*) { said++; };
  // a bench character's line refused: that character blocked, its line dropped, the rest kept
  State a;
  CHECK(parses(t, a, why));
  drop_refused(a, [](const Alias& x) -> const char* { return x.real == L"C:\\f\\17\\a.opd" ? "size" : nullptr; }, say);
  CHECK(a.alias.size() == 2 && a.alias[0].ch == 0 && a.alias[1].ch == 3);
  CHECK(a.ch[2].blocked && !a.ch[3].blocked && !a.ch[0].blocked && said == 1);
  // the seat's own holder's line refused: dropped (the boot file stays), every bench character of its template blocked
  State b;
  said = 0;
  CHECK(parses(t, b, why));
  drop_refused(b, [](const Alias& x) -> const char* { return x.real == L"C:\\f\\12\\a.opd" ? "outside" : nullptr; }, say);
  CHECK(b.alias.size() == 2 && b.alias[0].ch == 2 && b.alias[1].ch == 3);
  CHECK(!b.ch[0].blocked && b.ch[2].blocked && b.ch[3].blocked && !b.ch[1].blocked && said == 1);
  CHECK(next_for_seat(b, 0) == -1);   // (seat 12 can't cycle: nobody else may take it)
  // nothing refused: all kept
  State c;
  said = 0;
  CHECK(parses(t, c, why));
  drop_refused(c, [](const Alias&) -> const char* { return nullptr; }, say);
  CHECK(c.alias.size() == 3 && said == 0 && !c.ch[2].blocked);
}

// ------------------------------------------------------------------------------------------------- online (net_*)
static const char* U5 = "55555555-5555-4555-8555-555555555555";

// a peer: its state, its net, and what it said
struct Peer {
  State s;
  Net n;
  int said = 0;
  std::string last;
};
static bool make_peer(Peer& p, const std::string& txt, uint32_t nonce) {
  char why[300];
  if (!parses(txt, p.s, why)) return false;
  p.n.nonce = nonce;
  return true;
}
// a swap here, as roster.h's swap_seat does it for the pure part: the holder moves, the version is claimed
static void local_swap(Peer& p, int si, int k) {
  p.s.holder[si] = k;
  net_claim(p.s, p.n, si, p.n.ver[si].seq);
}
// one message from `from` delivered to `to` (sender id = from's nonce), then `to` applies (its game side: holder only)
static bool deliver(Peer& from, Peer& to, uint64_t now) {
  uint8_t buf[kNetMax];
  size_t n = net_encode(from.n, buf);
  net_sent(from.n, now);
  auto say = [&](const char* t) { to.said++, to.last = t; };
  if (!net_receive(to.s, to.n, from.n.nonce, buf, n, now, say)) return false;
  net_apply(to.s, to.n, [&](int si, int k) { to.s.holder[si] = k; return true; }, say);
  return true;
}
static std::string without(const std::string& txt, const char* uuid) {   // (a roster.txt with one character's line gone)
  std::string o;
  size_t pos = 0;
  while (pos < txt.size()) {
    size_t e = txt.find('\n', pos);
    if (e == std::string::npos) e = txt.size() - 1;
    std::string line = txt.substr(pos, e - pos + 1);
    if (line.find(uuid) == std::string::npos) o += line;
    pos = e + 1;
  }
  return o;
}

static void test_net_hash() {
  uint8_t a[8], b[8], c[8];
  uuid_hash8("ABCDEF01-2345", a);
  uuid_hash8("abcdef012345", b);
  uuid_hash8(U1, c);
  CHECK(!memcmp(a, b, 8) && memcmp(a, c, 8));
  // the first 8 bytes of sha256("abc"): ba7816bf8f01cfea
  uuid_hash8("abc", a);
  static const uint8_t want[8] = {0xba, 0x78, 0x16, 0xbf, 0x8f, 0x01, 0xcf, 0xea};
  CHECK(!memcmp(a, want, 8));
  State s;
  char why[300];
  CHECK(parses(base(), s, why));
  CHECK(char_by_hash(s, s.ch[2].hash) == 2 && memcmp(s.ch[2].hash, s.ch[3].hash, 8));
}

static void test_can_take() {
  State s;
  char why[300];
  CHECK(parses(base(), s, why));   // (12 soma U1 = 0, 13 simon U2 = 1, bench soma U3 = 2, U4 = 3)
  CHECK(can_take(s, 0, 0) && can_take(s, 0, 2) && can_take(s, 0, 3));
  CHECK(!can_take(s, 0, 1) && !can_take(s, 1, 2) && can_take(s, 1, 1));   // (template; a seated one's own seat)
  CHECK(!can_take(s, 2, 2) && !can_take(s, -1, 0) && !can_take(s, 0, 9));   // (no seat line; out of range)
  s.ch[3].blocked = true;
  CHECK(!can_take(s, 0, 3));
  s.holder[0] = 3;
  CHECK(can_take(s, 0, 3) && can_take(s, 0, 0));   // (blocked, but it holds the seat already)
}

static void test_net_wire() {
  Peer a;
  CHECK(make_peer(a, base(), 0x01020304));
  net_set_online(a.s, a.n, true);
  CHECK(a.n.online && a.n.dirty && net_due(a.n, 5));   // (going online: say who stands where at once)
  uint8_t buf[kNetMax];
  CHECK(net_encode(a.n, buf) == kNetHead && buf[0] == 'R' && buf[1] == 1 && buf[2] == 0 && buf[3] == 0);
  net_sent(a.n, 5);
  CHECK(!net_due(a.n, 5 + 10 * kNetEveryMs));   // (nothing to say: no periodic state)
  net_set_stand(a.s, a.n, 13, 6);
  CHECK(a.n.stand == 13 && net_due(a.n, 6));
  net_sent(a.n, 6);
  CHECK(!net_due(a.n, 6 + kNetEveryMs - 1) && net_due(a.n, 6 + kNetEveryMs));   // (a stand: every 2 s)
  net_set_stand(a.s, a.n, 3, 6);   // (Charlotte: a stock character is no seat)
  CHECK(a.n.stand == 0 && a.n.dirty);
  local_swap(a, 0, 2);
  size_t n = net_encode(a.n, buf);
  CHECK(n == kNetHead + kNetEntry && buf[3] == 1 && buf[4] == 12 && buf[5] == 0 && buf[6] == 1);
  CHECK(buf[7] == 1 && buf[8] == 2 && buf[9] == 3 && buf[10] == 4 && !memcmp(buf + 11, a.s.ch[2].hash, 8));
  // what a receiver drops whole
  Peer b;
  CHECK(make_peer(b, base(), 9));
  net_set_online(b.s, b.n, true);
  auto say = [](const char*) {};
  uint8_t bad[kNetMax + 1];
  auto refused = [&](void (*edit)(uint8_t*, size_t&)) {
    memcpy(bad, buf, n);
    size_t m = n;
    edit(bad, m);
    return !net_receive(b.s, b.n, 1, bad, m, 10, say);
  };
  CHECK(refused([](uint8_t* d, size_t&) { d[0] = 'X'; }));
  CHECK(refused([](uint8_t* d, size_t&) { d[1] = 2; }));
  CHECK(refused([](uint8_t* d, size_t&) { d[2] = 11; }));
  CHECK(refused([](uint8_t* d, size_t&) { d[3] = 5; }));
  CHECK(refused([](uint8_t*, size_t& m) { m--; }));
  CHECK(refused([](uint8_t* d, size_t& m) { d[m++] = 0; }));
  CHECK(refused([](uint8_t* d, size_t&) { d[4] = 16; }));
  CHECK(refused([](uint8_t* d, size_t&) { d[5] = 0, d[6] = 0; }));
  CHECK(refused([](uint8_t* d, size_t& m) {   // (one seat twice)
    memcpy(d + m, d + kNetHead, kNetEntry), m += kNetEntry, d[3] = 2;
  }));
  CHECK(!net_receive(b.s, b.n, 1, buf, 2, 10, say));
  CHECK(b.n.ver[0].seq == 0 && b.s.holder[0] == 0);   // (nothing taken from them)
  CHECK(net_receive(b.s, b.n, 1, buf, n, 10, say) && b.n.ver[0].seq == 1 && b.n.ver[0].nonce == 0x01020304);
  // offline: well formed, nothing taken
  Peer c;
  CHECK(make_peer(c, base(), 7));
  CHECK(net_receive(c.s, c.n, 1, buf, n, 10, say) && c.n.ver[0].seq == 0);
}

static void test_net_peers() {
  Peer a, b;
  CHECK(make_peer(a, base(), 100) && make_peer(b, base(), 200));
  net_set_online(a.s, a.n, true), net_set_online(b.s, b.n, true);
  net_set_stand(b.s, b.n, 12, 999);
  // 1. P1 swaps a seat, P2 (which has the character, nobody of its own on the seat) shows it
  local_swap(a, 1 - 1, 2);   // (seat 12 -> U3)
  CHECK(deliver(a, b, 1000));   // (b stands on 12 ...)
  CHECK(b.s.holder[0] == 0 && b.n.ver[0].seq == 2 && b.n.ver[0].nonce == 200 && b.n.dirty);   // (... and answers)
  CHECK(b.last.find("this PC's player is on it") != std::string::npos);
  CHECK(deliver(b, a, 1001));
  CHECK(a.s.holder[0] == 0 && a.n.ver[0].seq == 2);   // (the seat's authority wins: back to U1 on P1)
  CHECK(net_remote_stands(a.n, 0, 1002) && !net_remote_stands(a.n, 1, 1002));
  CHECK(!net_remote_stands(a.n, 0, 1001 + kNetPeerMs));   // (a stand is forgotten without messages)
  // b's player leaves seat 12: P1's swap goes through now
  net_set_stand(b.s, b.n, 0, 1099);
  CHECK(deliver(b, a, 1100) && !net_remote_stands(a.n, 0, 1101));
  local_swap(a, 0, 3);   // (seat 12 -> U4)
  CHECK(a.n.ver[0].seq == 3 && a.n.ver[0].nonce == 100);
  CHECK(deliver(a, b, 1200) && b.s.holder[0] == 3 && b.n.ver[0].seq == 3);
  CHECK(b.last.find("the room swapped it to") != std::string::npos);
  // the same message again changes nothing (periodic state)
  int said = b.said;
  CHECK(deliver(a, b, 3200) && b.s.holder[0] == 3 && b.said == said);
  // 2. no bench: P3 doesn't have U4: its record keeps its own holder, a player on the seat is shown as Axe Armor
  // (net_fallback: the game's stand-in), said once per version
  Peer c;
  CHECK(make_peer(c, without(base(), U4), 300));
  CHECK(!net_fallback(c.s, c.n, 0));   // (off line)
  net_set_online(c.s, c.n, true);
  CHECK(!net_fallback(c.s, c.n, 0));   // (no version yet: the seat line's holder)
  CHECK(deliver(a, c, 3300) && c.s.holder[0] == 0 && c.n.ver[0].seq == 3);
  CHECK(c.last.find("not on this PC's bench: a player on that seat is shown as Axe Armor") != std::string::npos);
  CHECK(c.last.find("the seat's row here keeps " + std::string(U1)) != std::string::npos);
  CHECK(net_fallback(c.s, c.n, 0) && !net_fallback(c.s, c.n, 1) && kFallbackId == 16);
  CHECK(!net_fallback(c.s, c.n, -1) && !net_fallback(c.s, c.n, kSeats));
  net_set_stand(c.s, c.n, 12, 3301);
  CHECK(!net_fallback(c.s, c.n, 0));   // (this PC's own player on the seat: never a fallback; it answers instead)
  net_set_stand(c.s, c.n, 0, 3301);
  c.n.ver[0] = a.n.ver[0];   // (back to the room's version: the answer above claimed the seat for c)
  CHECK(net_fallback(c.s, c.n, 0));
  net_set_online(c.s, c.n, false);
  CHECK(!net_fallback(c.s, c.n, 0));   // (off line: versions forgotten)
  net_set_online(c.s, c.n, true);
  CHECK(deliver(a, c, 3301) && net_fallback(c.s, c.n, 0));
  // a character b has and can seat is not a fallback before the apply either (the lobby: brought in at the next run)
  {
    Peer x;
    CHECK(make_peer(x, base(), 301));
    net_set_online(x.s, x.n, true);
    uint8_t m[kNetMax];
    size_t mn = net_encode(a.n, m);
    CHECK(net_receive(x.s, x.n, 100, m, mn, 3302, [](const char*) {}) && !net_fallback(x.s, x.n, 0));
  }
  said = c.said;
  CHECK(deliver(a, c, 5300) && c.said == said);   // (once per version)
  local_swap(a, 0, 2);   // (seat 12 -> U3, which c has)
  CHECK(deliver(a, c, 5400) && c.s.holder[0] == 2);
  // 3. a race: two PCs swap one seat at once: the larger (seq, nonce) wins on both
  Peer d, e;
  CHECK(make_peer(d, base(), 400) && make_peer(e, base(), 500));
  net_set_online(d.s, d.n, true), net_set_online(e.s, e.n, true);
  local_swap(d, 0, 2), local_swap(e, 0, 3);
  uint8_t md[kNetMax], me[kNetMax];
  size_t nd = net_encode(d.n, md), ne = net_encode(e.n, me);
  auto quiet = [](const char*) {};
  auto hold = [](State& s) { return [&s](int si, int k) { s.holder[si] = k; return true; }; };
  CHECK(net_receive(d.s, d.n, 500, me, ne, 10, quiet) && net_receive(e.s, e.n, 400, md, nd, 10, quiet));
  net_apply(d.s, d.n, hold(d.s), quiet), net_apply(e.s, e.n, hold(e.s), quiet);
  CHECK(d.s.holder[0] == 3 && e.s.holder[0] == 3 && d.n.ver[0].nonce == 500 && e.n.ver[0].nonce == 500);
  // 4. a late joiner learns the holders from the periodic state; its own earlier swap (seq 1) loses to the room's
  Peer f;
  CHECK(make_peer(f, base(), 999));
  f.s.holder[0] = 2;   // (swapped offline, before joining)
  net_set_online(f.s, f.n, true);
  CHECK(f.n.ver[0].seq == 1 && f.n.ver[0].nonce == 999 && f.n.dirty);
  local_swap(d, 0, 0);   // (d: seat 12 back to U1, seq 2)
  CHECK(deliver(d, f, 20) && f.s.holder[0] == 0);
  CHECK(deliver(f, d, 21) && d.s.holder[0] == 0);   // (f's state is the room's now: nothing changes on d)
  // the stand moves onto a seat whose room version names another character: this PC answers at once (review 1)
  Peer g2, h2;
  CHECK(make_peer(g2, base(), 600) && make_peer(h2, base(), 700));
  net_set_online(g2.s, g2.n, true), net_set_online(h2.s, h2.n, true);
  local_swap(h2, 0, 2);   // (the room: seat 12 -> U3)
  CHECK(deliver(h2, g2, 30) && g2.s.holder[0] == 2);
  g2.s.holder[0] = 3;     // (g2's player swaps to U4 and confirms it, between two ticks: the claim below is the tick's)
  g2.n.ver[0] = h2.n.ver[0];
  net_set_stand(g2.s, g2.n, 12, 30);
  CHECK(g2.n.ver[0].seq == 2 && g2.n.ver[0].nonce == 600 && !memcmp(g2.n.ver[0].hash, g2.s.ch[3].hash, 8));
  CHECK(deliver(g2, h2, 31) && h2.s.holder[0] == 3);
  net_set_stand(g2.s, g2.n, 12, 31);   // (again: nothing more to answer)
  CHECK(g2.n.ver[0].seq == 2);
  // going off line forgets the room: versions and stands
  net_set_stand(f.s, f.n, 13, 40);
  net_set_online(f.s, f.n, false);
  CHECK(!f.n.ver[0].seq && !f.n.online && !net_due(f.n, 100000));
}

static void test_net_apply_order() {
  // two soma seats (12, 14): a character on the other seat here frees up once that seat moved
  std::string t = base();
  t += std::string("seat 14 soma ") + U5 + " " + M1 + "\n";   // (12 U1 = 0, 13 U2 = 1, 17 U3 = 2, 18 U4 = 3, 14 U5 = 4)
  Peer a, b;
  CHECK(make_peer(a, t, 1) && make_peer(b, t, 2));
  net_set_online(a.s, a.n, true), net_set_online(b.s, b.n, true);
  local_swap(b, 2, 2);   // (b: seat 14 holds U3)
  local_swap(a, 2, 3), local_swap(a, 0, 2);   // (the room: 12 -> U3, 14 -> U4)
  b.n.ver[2] = {};   // (b's own claim on 14 is older than the room's)
  CHECK(deliver(a, b, 10));
  CHECK(b.s.holder[0] == 2 && b.s.holder[2] == 3);
  // a cycle (12 holds U4, 14 holds U3 here; the room the other way round): left as it is, said once per seat
  Peer c;
  CHECK(make_peer(c, t, 3));
  net_set_online(c.s, c.n, true);
  c.s.holder[0] = 3, c.s.holder[2] = 2;
  c.n.ver[0] = c.n.ver[2] = {};
  CHECK(deliver(a, c, 10) && c.s.holder[0] == 3 && c.s.holder[2] == 2 && c.said >= 2);
  CHECK(c.last.find("can't take the seat here now: a player on that seat is shown as Axe Armor") != std::string::npos);
  CHECK(net_fallback(c.s, c.n, 0) && net_fallback(c.s, c.n, 2));   // (a cycle: each seat's room character can't come in)
  // a refused game swap (the engine said no): nothing moves, the next apply tries again
  Peer d;
  CHECK(make_peer(d, t, 4));
  net_set_online(d.s, d.n, true);
  uint8_t buf[kNetMax];
  size_t n = net_encode(a.n, buf);
  auto quiet = [](const char*) {};
  CHECK(net_receive(d.s, d.n, 1, buf, n, 10, quiet));
  CHECK(net_apply(d.s, d.n, [](int, int) { return false; }, quiet) == 0 && d.s.holder[0] == 0);
  CHECK(net_apply(d.s, d.n, [&](int si, int k) { d.s.holder[si] = k; return true; }, quiet) == 2);
}

// review MAJOR 2 (B-proxy-roster-seat-pingpong): two PCs whose players both stand on seat 12, with different holders
// there, must not answer each other (before the fix: one claim per round trip until seq saturated at 0xFFFF)
static void test_net_two_authorities() {
  auto quiet_rounds = [](Peer& a, Peer& b, uint64_t& t, int rounds) {
    for (int i = 0; i < rounds; i++) {
      if (!deliver(a, b, t++)) return false;
      net_set_stand(b.s, b.n, 12, t++);   // (the 500 ms stand read in between)
      if (!deliver(b, a, t++)) return false;
      net_set_stand(a.s, a.n, 12, t++);
    }
    return true;
  };
  // 1. the review's trace: A swapped seat 12 to U3 earlier, B has the seat line's U1
  {
    Peer a, b, c;
    CHECK(make_peer(a, base(), 100) && make_peer(b, base(), 200) && make_peer(c, base(), 300));
    a.s.holder[0] = 2;
    net_set_online(a.s, a.n, true), net_set_online(b.s, b.n, true), net_set_online(c.s, c.n, true);
    net_set_stand(a.s, a.n, 12, 1), net_set_stand(b.s, b.n, 12, 1);
    CHECK(a.n.ver[0].seq == 1 && b.n.ver[0].seq == 0);   // (going online: only A has a swap of its own to claim)
    uint64_t t = 10;
    CHECK(quiet_rounds(a, b, t, 50));
    CHECK(a.n.ver[0].seq == 1 && b.n.ver[0].seq == 1 && b.n.ver[0].nonce == 100);   // (one exchange, no answers)
    CHECK(a.s.holder[0] == 2 && b.s.holder[0] == 0);   // (each keeps its own player's character)
    CHECK(!net_fallback(a.s, a.n, 0) && !net_fallback(b.s, b.n, 0));
    CHECK(b.last.find("another player in the room is on it too") != std::string::npos);
    int said = b.said;
    CHECK(quiet_rounds(a, b, t, 5) && b.said == said);   // (said once per version: no log line per message)
    CHECK(deliver(a, c, t++) && c.s.holder[0] == 2);    // (a third PC shows the room's record)
    // B's player leaves the seat: A has nothing to answer (the room's record is A's own)
    net_set_stand(b.s, b.n, 0, t++);
    CHECK(deliver(b, a, t++));
    net_set_stand(a.s, a.n, 12, t++);
    CHECK(a.n.ver[0].seq == 1);
  }
  // 2. both swapped before going online (U3 on A, U4 on B): both claim seq 1, the larger nonce stands for the room
  {
    Peer a, b, c;
    CHECK(make_peer(a, base(), 100) && make_peer(b, base(), 200) && make_peer(c, base(), 300));
    a.s.holder[0] = 2, b.s.holder[0] = 3;
    net_set_online(a.s, a.n, true), net_set_online(b.s, b.n, true), net_set_online(c.s, c.n, true);
    net_set_stand(a.s, a.n, 12, 1), net_set_stand(b.s, b.n, 12, 1);
    uint64_t t = 10;
    CHECK(quiet_rounds(a, b, t, 50));
    CHECK(a.n.ver[0].seq == 1 && a.n.ver[0].nonce == 200 && b.n.ver[0].seq == 1 && b.n.ver[0].nonce == 200);
    CHECK(a.s.holder[0] == 2 && b.s.holder[0] == 3);
    CHECK(deliver(a, c, t++) && c.s.holder[0] == 3 && deliver(b, c, t++) && c.s.holder[0] == 3);   // (same on both)
    // a third PC's relay of the room's state (it doesn't stand) brings no answer either while both stand
    CHECK(deliver(c, a, t++) && deliver(c, b, t++) && a.n.ver[0].seq == 1 && b.n.ver[0].seq == 1);
    // a message from a third PC that doesn't stand, with a newer version, while both stand: no answer from either
    Peer d;
    CHECK(make_peer(d, base(), 400));
    net_set_online(d.s, d.n, true);
    d.n.ver[0] = c.n.ver[0];
    local_swap(d, 0, 0);   // (d: seat 12 back to U1, seq 2; its swap button would refuse, a stale stand could let it)
    CHECK(deliver(d, a, t++) && deliver(d, b, t++));
    CHECK(a.n.ver[0].seq == 2 && b.n.ver[0].seq == 2 && !a.n.dirty && !b.n.dirty);
    CHECK(a.s.holder[0] == 2 && b.s.holder[0] == 3);
    // B's player leaves the seat: now A is the seat's only authority and answers once (seq 3, its holder)
    net_set_stand(b.s, b.n, 0, t++);
    CHECK(deliver(b, a, t++));
    net_set_stand(a.s, a.n, 12, t++);
    CHECK(a.n.ver[0].seq == 3 && a.n.ver[0].nonce == 100 && !memcmp(a.n.ver[0].hash, a.s.ch[2].hash, 8));
    CHECK(deliver(a, b, t++) && b.s.holder[0] == 2 && deliver(a, c, t++) && c.s.holder[0] == 2);
    net_set_stand(a.s, a.n, 12, t++);
    CHECK(a.n.ver[0].seq == 3);   // (nothing more to answer)
    // a peer's stand is forgotten without messages: then the authority answers again
    Peer e, f;
    CHECK(make_peer(e, base(), 500) && make_peer(f, base(), 600));
    e.s.holder[0] = 2, f.s.holder[0] = 3;
    net_set_online(e.s, e.n, true), net_set_online(f.s, f.n, true);
    net_set_stand(e.s, e.n, 12, 1), net_set_stand(f.s, f.n, 12, 1);
    CHECK(deliver(f, e, 100));   // (f's (1, 600, U4) is newer: e takes it, no answer)
    net_set_stand(e.s, e.n, 12, 101);
    CHECK(e.n.ver[0].nonce == 600);
    net_set_stand(e.s, e.n, 12, 100 + kNetPeerMs);
    CHECK(e.n.ver[0].seq == 2 && e.n.ver[0].nonce == 500);
  }
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  test_parse();
  test_refused();
  test_cycle();
  test_sha();
  test_json();
  test_net_hash();
  test_can_take();
  test_net_wire();
  test_net_peers();
  test_net_apply_order();
  test_net_two_authorities();
  std::printf("%d checks, %d failed\n", g_n, g_fail);
  return g_fail ? 1 : 0;
}
