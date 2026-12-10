// roster_core.h: the character roster's pure part (docs/research/CHARACTER_ROSTER_DESIGN.md §2 R-b, §3, §7): roster.txt
// read into a State, who can take a seat, the save rows' bookkeeping, characters.json's text, SHA-256. No game memory,
// no hooks (roster.h has them), so test_roster.cpp tests all of it on the host.
//
// Online (a swap told to the room): the "online" section (net_*), design §2b.
//
// roster.txt (HOD_FEATURE_DATA\roster.txt, the Mod Loader's Start: tools/hodlib/roster.py; UTF-8, LF or CRLF; "#" lines
// and empty lines skipped; any bad line refuses the whole file, one reason):
//   roster 1                                       (the first other line)
//   root game <absolute folder>                    (optional: what alias game paths are relative to)
//   root content <absolute folder>                 (optional: what "content:" alias game paths are relative to)
//   seat <12-15> <template> <character uuid> <mod uuid>
//   bench <17-31> <template> <character uuid> <mod uuid>
//   alias <seat 12-15> <character uuid> <game path>\t<absolute replacement>
//   rows <character uuid> <580 hex digits: the 290 save bytes>
// Each seat and bench id once, each character once; an alias names a seat with a seat line and a character of that
// seat's template; rows only for a benched character.
#pragma once

#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

namespace roster {

constexpr int kFirstSeat = 12, kSeats = 4;          // (the host seats 12-15)
constexpr int kFirstBench = 17, kLastBench = 31;    // (parking ids: the table's id mask holds 32 bits)
constexpr int kMaxChars = kSeats + (kLastBench - kFirstBench + 1);
constexpr uint32_t kRowBytes = 290;                 // (one character's save bytes, charsave.FIELDS)
// the 290 save bytes per character: (offset in the save model of id 1's field, bytes per id) (charsave.FIELDS)
constexpr uint32_t kRows[9][2] = {{0x0028, 60}, {0x2478, 4}, {0x24B8, 4}, {0x24F8, 4}, {0x2538, 15},
                                  {0x2628, 1},  {0x2638, 200}, {0x32B8, 1}, {0x32C9, 1}};

struct Char {
  char uuid[48];            // (as roster.txt wrote it)
  char mod[48];
  char tmpl[24];
  int home;                 // its line: a seat 12-15 or a bench id 17-31 (the record's id in the table)
  int eng;                  // the behaviour engine's number for it now (bh::char_swap): a seat, or a bench id
  uint8_t rows[kRowBytes];  // its save bytes while it is on no seat (zeros: none)
  bool blocked;             // can't take a seat this start (an alias refused, no record, no behaviour mod: logged)
  uint8_t hash[8];          // its online hash (uuid_hash8)
};
struct Alias {
  int seat, ch;             // the seat, and the character (index in State::ch) it serves the files of
  std::string game;         // the game path as written (relative to a root; "content:" for the content root)
  std::wstring real;        // the absolute replacement
};
struct State {
  bool on = false;
  std::wstring root_game, root_content;
  std::vector<Char> ch;
  std::vector<Alias> alias;
  int holder[kSeats];       // the character on each seat now (-1: the seat has no seat line)
  int home_of_seat[kSeats]; // the seat line's character (-1: none)
  State() {
    for (int i = 0; i < kSeats; i++) holder[i] = home_of_seat[i] = -1;
  }
};

// ---------------------------------------------------------------------------------------------------------- SHA-256
struct Sha256 {
  uint32_t h[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
  uint8_t buf[64];
  uint64_t len = 0;
  size_t fill = 0;
  static uint32_t ror(uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }
  void block(const uint8_t* p) {
    static const uint32_t k[64] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98,
        0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
        0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8,
        0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
        0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819,
        0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
        0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2};
    uint32_t w[64];
    for (int i = 0; i < 16; i++) w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (int i = 16; i < 64; i++) {
      uint32_t s0 = ror(w[i - 15], 7) ^ ror(w[i - 15], 18) ^ (w[i - 15] >> 3);
      uint32_t s1 = ror(w[i - 2], 17) ^ ror(w[i - 2], 19) ^ (w[i - 2] >> 10);
      w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
    for (int i = 0; i < 64; i++) {
      uint32_t t1 = hh + (ror(e, 6) ^ ror(e, 11) ^ ror(e, 25)) + ((e & f) ^ (~e & g)) + k[i] + w[i];
      uint32_t t2 = (ror(a, 2) ^ ror(a, 13) ^ ror(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
      hh = g, g = f, f = e, e = d + t1, d = c, c = b, b = a, a = t1 + t2;
    }
    h[0] += a, h[1] += b, h[2] += c, h[3] += d, h[4] += e, h[5] += f, h[6] += g, h[7] += hh;
  }
  void add(const uint8_t* p, size_t n) {
    len += n;
    while (n) {
      size_t k = 64 - fill < n ? 64 - fill : n;
      memcpy(buf + fill, p, k);
      fill += k, p += k, n -= k;
      if (fill == 64) block(buf), fill = 0;
    }
  }
  void finish() {
    uint64_t bits = len * 8;
    uint8_t one = 0x80, zero = 0;
    add(&one, 1);
    while (fill != 56) add(&zero, 1);
    uint8_t l[8];
    for (int i = 0; i < 8; i++) l[i] = (uint8_t)(bits >> (56 - 8 * i));
    add(l, 8);
  }
  void hex(char out[65]) {
    finish();
    for (int i = 0; i < 8; i++) snprintf(out + 8 * i, 9, "%08x", h[i]);
  }
};

// A character's 8-byte online hash (design §2 "Online"): the first 8 bytes of the SHA-256 of its uuid, lower case with
// no dashes (so two PCs' roster.txt spellings of one uuid give one hash)
static void uuid_hash8(const char* uuid, uint8_t out[8]) {
  Sha256 h;
  for (const char* p = uuid; *p; p++) {
    if (*p == '-') continue;
    uint8_t c = (uint8_t)(*p >= 'A' && *p <= 'Z' ? *p + 32 : *p);
    h.add(&c, 1);
  }
  h.finish();
  for (int i = 0; i < 8; i++) out[i] = (uint8_t)(h.h[i / 4] >> (24 - 8 * (i % 4)));
}

// -------------------------------------------------------------------------------------------------------------- parse
static bool uuid_ok(const char* s) {
  size_t n = strlen(s);
  if (n < 8 || n > 40) return false;
  for (size_t i = 0; i < n; i++) {
    char c = s[i];
    if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F') || c == '-')) return false;
  }
  return true;
}
static bool tmpl_ok(const char* s) {
  size_t n = strlen(s);
  if (n < 1 || n > 16 || s[0] < 'a' || s[0] > 'z') return false;
  for (size_t i = 1; i < n; i++)
    if (!((s[i] >= 'a' && s[i] <= 'z') || (s[i] >= '0' && s[i] <= '9'))) return false;
  return true;
}
static std::wstring wide8(const std::string& s) {   // (UTF-8; invalid bytes: empty)
  std::wstring w;
  if (s.empty()) return w;
  int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), nullptr, 0);
  if (n <= 0) return w;
  w.resize(n);
  MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), &w[0], n);
  return w;
}
static int char_by_uuid(const State& s, const char* u) {
  for (size_t i = 0; i < s.ch.size(); i++)
    if (!_stricmp(s.ch[i].uuid, u)) return (int)i;
  return -1;
}
static int hexv(char c) {
  return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}
// one decimal number in [lo, hi] spelled with no sign or leading zero; -1 otherwise
static int num(const char* s, int lo, int hi) {
  if (!*s || (s[0] == '0' && s[1]) || strlen(s) > 3) return -1;
  int v = 0;
  for (const char* p = s; *p; p++) {
    if (*p < '0' || *p > '9') return -1;
    v = v * 10 + (*p - '0');
  }
  return v >= lo && v <= hi ? v : -1;
}

// roster.txt's bytes -> s (on). false: why says which line and why (s is left off).
static bool parse(const char* data, size_t n, State& s, char* why, size_t whyn) {
  State t;
  bool header = false;
  int lineno = 0;
  std::vector<std::string> rows_lines;
  std::vector<int> rows_no;
  struct PendingAlias {
    int lineno, seat;
    std::string uuid, game, real;
  };
  std::vector<PendingAlias> pend;
  auto bad = [&](const char* w) {
    snprintf(why, whyn, "roster.txt line %d: %s", lineno, w);
    return false;
  };
  if (n >= 3 && !memcmp(data, "\xEF\xBB\xBF", 3)) data += 3, n -= 3;
  if (n > (4u << 20)) return snprintf(why, whyn, "roster.txt is over 4 MB"), false;
  size_t pos = 0;
  while (pos < n) {
    size_t e = pos;
    while (e < n && data[e] != '\n') e++;
    std::string line(data + pos, e - pos);
    pos = e + 1;
    lineno++;
    while (!line.empty() && line.back() == '\r') line.pop_back();
    if (line.empty() || line[0] == '#') continue;
    if (!header) {
      if (line != "roster 1") return bad("the first line is not \"roster 1\"");
      header = true;
      continue;
    }
    if (line.find('\0') != std::string::npos) return bad("a zero byte");
    if (!line.compare(0, 5, "root ")) {
      std::string rest = line.substr(5);
      std::wstring* slot = !rest.compare(0, 5, "game ") ? &t.root_game : !rest.compare(0, 8, "content ") ? &t.root_content : nullptr;
      if (!slot) return bad("a root other than game or content");
      std::wstring w = wide8(rest.substr(rest.find(' ') + 1));
      if (w.size() < 3 || w[1] != L':' || (w[2] != L'\\' && w[2] != L'/')) return bad("a root that is not an absolute folder");
      if (!slot->empty()) return bad("a root given twice");
      *slot = w;
      continue;
    }
    if (!line.compare(0, 6, "alias ")) {
      size_t tab = line.find('\t');
      if (tab == std::string::npos) return bad("an alias line without a tab before its replacement");
      char seat[8] = {0}, uuid[64] = {0};
      std::string head = line.substr(6, tab - 6);
      size_t sp1 = head.find(' '), sp2 = sp1 == std::string::npos ? sp1 : head.find(' ', sp1 + 1);
      if (sp2 == std::string::npos || sp1 >= sizeof seat || sp2 - sp1 - 1 >= sizeof uuid) return bad("alias <seat> <character uuid> <game path>\\t<replacement>");
      memcpy(seat, head.data(), sp1);
      memcpy(uuid, head.data() + sp1 + 1, sp2 - sp1 - 1);
      int sv = num(seat, kFirstSeat, kFirstSeat + kSeats - 1);
      std::string game = head.substr(sp2 + 1), real = line.substr(tab + 1);
      if (sv < 0 || !uuid_ok(uuid) || game.empty() || real.empty()) return bad("alias <seat 12-15> <character uuid> <game path>\\t<replacement>");
      pend.push_back({lineno, sv, uuid, game, real});
      continue;
    }
    char kind[8] = {0}, a[16] = {0}, b[24] = {0}, c[64] = {0}, d[64] = {0}, x[2] = {0};
    int got = sscanf(line.c_str(), "%7s %15s %23s %63s %63s %1s", kind, a, b, c, d, x);
    if (!strcmp(kind, "seat") || !strcmp(kind, "bench")) {
      bool seat = kind[0] == 's';
      int v = seat ? num(a, kFirstSeat, kFirstSeat + kSeats - 1) : num(a, kFirstBench, kLastBench);
      if (got != 5 || v < 0 || !tmpl_ok(b) || !uuid_ok(c) || !uuid_ok(d))
        return bad(seat ? "seat <12-15> <template> <character uuid> <mod uuid>" : "bench <17-31> <template> <character uuid> <mod uuid>");
      for (const Char& o : t.ch) {
        if (o.home == v) return bad(seat ? "a seat listed twice" : "a bench id listed twice");
        if (!_stricmp(o.uuid, c)) return bad("a character listed twice");
      }
      if ((int)t.ch.size() >= kMaxChars) return bad("too many characters");
      Char ch{};
      memcpy(ch.uuid, c, strlen(c) + 1);
      memcpy(ch.mod, d, strlen(d) + 1);
      memcpy(ch.tmpl, b, strlen(b) + 1);
      ch.home = ch.eng = v;
      uuid_hash8(ch.uuid, ch.hash);
      t.ch.push_back(ch);
      continue;
    }
    if (!strcmp(kind, "rows")) {   // (checked below, once every character is known)
      rows_lines.push_back(line);
      rows_no.push_back(lineno);
      continue;
    }
    return bad("an unknown line");
  }
  if (!header) return snprintf(why, whyn, "roster.txt is empty"), false;
  for (size_t i = 0; i < t.ch.size(); i++)
    if (t.ch[i].home < kFirstBench) t.holder[t.ch[i].home - kFirstSeat] = t.home_of_seat[t.ch[i].home - kFirstSeat] = (int)i;
  for (size_t i = 0; i < rows_lines.size(); i++) {
    lineno = rows_no[i];
    char u[64] = {0}, hex[600] = {0}, more[2] = {0};
    if (sscanf(rows_lines[i].c_str(), "rows %63s %599s %1s", u, hex, more) != 2 || strlen(hex) != 2 * kRowBytes) return bad("rows <character uuid> <580 hex digits>");
    int k = char_by_uuid(t, u);
    if (k < 0) return bad("rows of a character with no seat or bench line");
    if (t.ch[k].home < kFirstBench) return bad("rows of a seated character (its rows are in the save)");
    for (uint32_t j = 0; j < kRowBytes; j++) {
      int h = hexv(hex[2 * j]), l = hexv(hex[2 * j + 1]);
      if (h < 0 || l < 0) return bad("rows: not hex");
      t.ch[k].rows[j] = (uint8_t)(h * 16 + l);
    }
  }
  for (const PendingAlias& p : pend) {
    lineno = p.lineno;
    int k = char_by_uuid(t, p.uuid.c_str());
    int h = t.home_of_seat[p.seat - kFirstSeat];
    if (k < 0) return bad("an alias of a character with no seat or bench line");
    if (h < 0) return bad("an alias on a seat with no seat line");
    if (strcmp(t.ch[k].tmpl, t.ch[h].tmpl)) return bad("an alias of a character whose template is not the seat's");
    bool content = !p.game.compare(0, 8, "content:");
    if ((content ? t.root_content : t.root_game).empty()) return bad("an alias game path whose root has no root line");
    std::wstring real = wide8(p.real);
    if (real.size() < 3 || real[1] != L':' || (real[2] != L'\\' && real[2] != L'/')) return bad("an alias replacement that is not an absolute path");
    for (const Alias& o : t.alias)
      if (o.seat == p.seat && o.ch == k && !_stricmp(o.game.c_str(), p.game.c_str())) return bad("an alias listed twice");
    t.alias.push_back({p.seat, k, p.game, real});
  }
  t.on = true;
  s = std::move(t);
  return true;
}

// the absolute game path of an alias (its root joined, '/' made '\'), as the runtime names it
static std::wstring alias_game_path(const State& s, const Alias& a) {
  bool content = !a.game.compare(0, 8, "content:");
  std::wstring rel = wide8(content ? a.game.substr(8) : a.game), out = content ? s.root_content : s.root_game;
  while (!out.empty() && (out.back() == L'\\' || out.back() == L'/')) out.pop_back();
  out += L'\\';
  for (wchar_t c : rel) out += c == L'/' ? L'\\' : c;
  return out;
}

// ---------------------------------------------------------------------------------------------------------- the cycle
// which seat (0-3) a character sits on now, or -1
static int seat_of(const State& s, int k) {
  for (int i = 0; i < kSeats; i++)
    if (s.holder[i] == k) return i;
  return -1;
}
// whether character k may hold the seat (index 0-3) now: the seat has a seat line; k has its template; k is that seat
// line's own character (a seated character takes only its own seat: its files are aliased on that seat alone, §7) or a
// benched one; no other seat holds k; k is not blocked (unless it already holds this seat)
static bool can_take(const State& s, int si, int k) {
  if (si < 0 || si >= kSeats || k < 0 || k >= (int)s.ch.size()) return false;
  int home = s.home_of_seat[si];
  if (home < 0 || s.holder[si] < 0) return false;
  const Char& c = s.ch[k];
  if (strcmp(c.tmpl, s.ch[home].tmpl)) return false;
  if (c.home < kFirstBench && c.home != kFirstSeat + si) return false;
  int on = seat_of(s, k);
  if (on >= 0 && on != si) return false;
  return !c.blocked || k == s.holder[si];
}
// the character the seat (index 0-3) takes next when its swap button is pressed: the next one after its holder among
// the seat's own seat-line character and the benched ones of its template (bench id order) that can_take it; -1 when
// there is none (no seat line, or nobody else free with its template)
static int next_for_seat(const State& s, int si) {
  int h = s.holder[si];
  if (h < 0 || s.home_of_seat[si] < 0) return -1;
  std::vector<int> cyc;
  for (int pass = 0; pass < 2; pass++)
    for (size_t i = 0; i < s.ch.size(); i++)
      if ((s.ch[i].home >= kFirstBench) == (pass == 1) && can_take(s, si, (int)i)) cyc.push_back((int)i);
  if (cyc.size() < 2) return -1;
  for (size_t i = 0; i < cyc.size(); i++)
    if (cyc[i] == h) return cyc[(i + 1) % cyc.size()];
  return -1;
}

// ----------------------------------------------------------------------------------------------------------- online
// Design §2 "Online" and §2b. A swap is told to the room as the game's own message of type kNetType (82441518 sends
// it to every other member, 826141A8 hands every received one, any type 0-63, to 82613B68; the game registers handlers
// only for types < 60 (82441618) and uses 0-17, so no game code ever reads type 63; a PC without the roster drops it).
// The hod.net carrier (the player spawn event) can't be used: it needs this PC's live player, and the select screen
// has none.
//
// Each seat has a version (seq, nonce): seq counts the swaps the room saw on that seat, nonce is the PC that made it
// (random per game start); the larger (seq, then nonce) wins, so every PC ends on the same holder whatever order the
// messages came in. A PC whose own player stands on a seat (its character id is that seat) is that seat's authority:
// a newer version naming another holder makes it answer with (seq + 1, its nonce, its holder), so its player is never
// swapped from outside (and this PC's save rows for that seat never move: §2b). It doesn't answer while another PC's
// player stands on the same seat (two authorities with different holders would answer each other forever: review
// MAJOR 2): the larger version stands for the room, each authority keeps its own holder. A seat's version names its holder by
// the 8-byte hash; a PC that has that character (and may seat it: can_take) brings the seat to it. One that can't
// (not on its bench, or can_take refuses) keeps its own holder on the seat's record, and a room member standing on
// that seat is shown the way the game shows an official DLC character this PC doesn't own: as Axe Armor (id 16;
// net_fallback, roster.h's id_lookup; user decision 2026-12-05). No online restriction (CHARACTER_HOST_DESIGN H).
//
// The message (all big-endian; 4 + 15 per seat, 64 bytes at most):
//   'R', 1 (the format), stand (the sender's player's seat 12-15, or 0), n (0-4), then n times:
//   seat (12-15), seq (u16, >= 1), nonce (u32), hash (8 bytes)
// Sent at once after a change (a swap here, the stand moved, an answer), and every kNetEveryMs while online when there
// is anything to say (a versioned seat, or a stand): that is how a late joiner learns the holders, and how a lost
// datagram is repaired. Versions start over (seq 0) at each online session; going online claims seq 1 for each seat
// whose holder is not its seat line's (this PC's own earlier swaps), so the room's longer history wins over them.
constexpr uint32_t kNetType = 63;
constexpr uint8_t kNetMagic = 'R', kNetFormat = 1;
constexpr size_t kNetHead = 4, kNetEntry = 15, kNetMax = kNetHead + kSeats * kNetEntry;
constexpr uint64_t kNetEveryMs = 2000;   // (the periodic state)
constexpr uint64_t kNetPeerMs = 6000;    // (a peer's stand is believed this long after its last message)
constexpr int kNetPeers = 8;             // (the game's rooms hold 6)

struct NetVer {
  uint16_t seq;        // 0: never swapped in this session (the seat line's holder, unannounced)
  uint32_t nonce;
  uint8_t hash[8];
};
struct NetPeer {
  uint32_t id;         // the game's sender id (82613B68 r3)
  int stand;           // its player's seat 12-15, or 0
  uint64_t at;         // when its last message came (0: a free slot)
};
struct Net {
  uint32_t nonce = 1;  // this PC's (non-zero; set at boot)
  bool online = false;
  NetVer ver[kSeats] = {};
  NetPeer peer[kNetPeers] = {};
  int stand = 0;       // this PC's player's seat 12-15, or 0
  bool dirty = false;  // send at the next chance
  uint64_t sent_at = 0;
  uint16_t logged_seq[kSeats] = {};    // (the version last logged per seat: "keeps showing" once per version)
  uint32_t logged_nonce[kSeats] = {};
};

static bool net_newer(uint16_t seq, uint32_t nonce, const NetVer& v) {
  return seq > v.seq || (seq == v.seq && nonce > v.nonce);
}
static int char_by_hash(const State& s, const uint8_t h[8]) {
  for (size_t i = 0; i < s.ch.size(); i++)
    if (!memcmp(s.ch[i].hash, h, 8)) return (int)i;
  return -1;
}
// seat si's version now names this PC's own choice (a swap here, an answer as the seat's authority): seq = after
// `over` (the version it must beat), this PC's nonce, the holder's hash; told at once
static void net_claim(const State& s, Net& n, int si, uint16_t over) {
  if (si < 0 || si >= kSeats || s.holder[si] < 0) return;
  NetVer& v = n.ver[si];
  v.seq = over < 0xFFFF ? (uint16_t)(over + 1) : 0xFFFF;
  v.nonce = n.nonce;
  memcpy(v.hash, s.ch[s.holder[si]].hash, 8);
  n.dirty = true;
}
// the session went on or off line (asked every 500 ms): versions and peers start over; going on claims this PC's own
// swaps (seq 1). Returns whether it changed.
static bool net_set_online(const State& s, Net& n, bool on) {
  if (on == n.online) return false;
  n.online = on;
  for (int i = 0; i < kSeats; i++) n.ver[i] = {}, n.logged_seq[i] = 0, n.logged_nonce[i] = 0;
  for (NetPeer& p : n.peer) p = {};
  n.dirty = on;
  if (on)
    for (int i = 0; i < kSeats; i++)
      if (s.holder[i] >= 0 && s.holder[i] != s.home_of_seat[i]) net_claim(s, n, i, 0);
  return true;
}
// whether another PC's player stands on seat si (told by its own messages in the last kNetPeerMs)
static bool net_remote_stands(const Net& n, int si, uint64_t now) {
  for (const NetPeer& p : n.peer)
    if (p.at && (now < p.at || now - p.at < kNetPeerMs) && p.stand == kFirstSeat + si) return true;   // (now < at:
      // a receive on another thread after the caller read its clock)
  return false;
}
// this PC's player's seat (its character id when 12-15, else 0). On it this PC is the authority: a version it took from
// the room earlier that names another character than its holder is answered now (seq + 1, its own), so the room never
// keeps a holder for this PC's player that this PC doesn't show. Not while another PC's player stands on the seat too
// (review MAJOR 2, B-proxy-roster-seat-pingpong): two authorities with different holders would answer each other
// forever. Then the room's version order decides what the others show (the larger (seq, nonce)), each of the two keeps
// its own holder for its own player (net_target, net_fallback), and the answer comes once the other one leaves the seat.
static void net_set_stand(const State& s, Net& n, int id, uint64_t now) {
  int st = id >= kFirstSeat && id < kFirstSeat + kSeats ? id : 0;
  if (st != n.stand) n.stand = st, n.dirty = n.online;
  if (!st || !n.online) return;
  int si = st - kFirstSeat, h = s.holder[si];
  if (h >= 0 && n.ver[si].seq && memcmp(n.ver[si].hash, s.ch[h].hash, 8) && !net_remote_stands(n, si, now))
    net_claim(s, n, si, n.ver[si].seq);
}
// whether to send now; after a true the caller sends net_encode's bytes and calls net_sent
static bool net_due(const Net& n, uint64_t now) {
  if (!n.online) return false;
  if (n.dirty) return true;
  bool any = n.stand != 0;
  for (const NetVer& v : n.ver) any = any || v.seq;
  return any && now - n.sent_at >= kNetEveryMs;
}
static void net_sent(Net& n, uint64_t now) { n.dirty = false, n.sent_at = now ? now : 1; }
static size_t net_encode(const Net& n, uint8_t* out) {
  size_t k = kNetHead;
  uint8_t cnt = 0;
  for (int i = 0; i < kSeats; i++) {
    const NetVer& v = n.ver[i];
    if (!v.seq) continue;
    out[k++] = (uint8_t)(kFirstSeat + i);
    out[k++] = (uint8_t)(v.seq >> 8), out[k++] = (uint8_t)v.seq;
    for (int b = 0; b < 4; b++) out[k++] = (uint8_t)(v.nonce >> (24 - 8 * b));
    memcpy(out + k, v.hash, 8), k += 8;
    cnt++;
  }
  out[0] = kNetMagic, out[1] = kNetFormat, out[2] = (uint8_t)n.stand, out[3] = cnt;
  return k;
}
// A received message (untrusted: anything not exactly as above is dropped whole, false). `say(text)` gets one line per
// seat a newer version reached (what it means here).
template <class Say>
static bool net_receive(const State& s, Net& n, uint32_t sender, const uint8_t* d, size_t len, uint64_t now, Say say) {
  if (len < kNetHead || d[0] != kNetMagic || d[1] != kNetFormat || d[3] > kSeats || len != kNetHead + d[3] * kNetEntry)
    return false;
  if (d[2] && (d[2] < kFirstSeat || d[2] >= kFirstSeat + kSeats)) return false;
  bool seen[kSeats] = {};
  for (int e = 0; e < d[3]; e++) {
    const uint8_t* p = d + kNetHead + e * kNetEntry;
    if (p[0] < kFirstSeat || p[0] >= kFirstSeat + kSeats || seen[p[0] - kFirstSeat] || !(p[1] | p[2])) return false;
    seen[p[0] - kFirstSeat] = true;
  }
  if (!n.online) return true;   // (not in a session as far as this PC knows yet: the next periodic state comes again)
  NetPeer* slot = nullptr;
  for (NetPeer& p : n.peer)
    if (p.at && p.id == sender) slot = &p;
  for (NetPeer& p : n.peer)
    if (!slot && (!p.at || now - p.at >= kNetPeerMs)) slot = &p;
  if (!slot) {   // (all taken and fresh: the oldest goes)
    slot = &n.peer[0];
    for (NetPeer& p : n.peer)
      if (p.at < slot->at) slot = &p;
  }
  *slot = {sender, d[2], now ? now : 1};
  char msg[300];
  for (int e = 0; e < d[3]; e++) {
    const uint8_t* p = d + kNetHead + e * kNetEntry;
    int si = p[0] - kFirstSeat;
    uint16_t seq = (uint16_t)(p[1] << 8 | p[2]);
    uint32_t nonce = (uint32_t)p[3] << 24 | (uint32_t)p[4] << 16 | (uint32_t)p[5] << 8 | p[6];
    if (!net_newer(seq, nonce, n.ver[si])) continue;
    int h = s.holder[si];
    bool mine = n.stand == kFirstSeat + si && h >= 0 && memcmp(p + 7, s.ch[h].hash, 8);   // (this PC's player is on it)
    if (mine && !net_remote_stands(n, si, now ? now : 1)) {
      net_claim(s, n, si, seq);
      snprintf(msg, sizeof msg, "roster: online: seat %d: this PC's player is on it: it stays %s (told the room)",
               kFirstSeat + si, s.ch[h].uuid);
      say(msg);
      continue;
    }
    // (another PC's player is on it too, the sender or a third one: no answer, or the two would answer each other
    // until seq saturates (review MAJOR 2); the version is taken as the room's record, this PC's player keeps its own)
    NetVer& v = n.ver[si];
    v.seq = seq, v.nonce = nonce;
    memcpy(v.hash, p + 7, 8);
    int k = char_by_hash(s, v.hash);
    if (mine) {
      snprintf(msg, sizeof msg, "roster: online: seat %d: another player in the room is on it too: this PC's player "
               "stays %s, the room's record names another character", kFirstSeat + si, s.ch[h].uuid);
      say(msg);
    } else if (h >= 0 && k >= 0 && k != h) {
      snprintf(msg, sizeof msg, "roster: online: seat %d: the room swapped it to %s", kFirstSeat + si, s.ch[k].uuid);
      say(msg);
    }
  }
  return true;
}
// the character seat si should be brought to now (-1: leave it): its version's holder, when the seat has a seat line,
// this PC has that character and it isn't on the seat already, and this PC's player isn't on the seat
static int net_target(const State& s, const Net& n, int si) {
  if (si < 0 || si >= kSeats || !n.ver[si].seq || s.holder[si] < 0 || n.stand == kFirstSeat + si) return -1;
  int k = char_by_hash(s, n.ver[si].hash);
  return k == s.holder[si] ? -1 : k;
}
// The game's own stand-in for a character a PC doesn't have: Axe Armor, the hidden base-game id 16 (four exe sites
// retry their table lookup with it when the id isn't in the table: roster.h id_lookup).
constexpr int kFallbackId = 16;
// Whether a room member on seat si is shown as kFallbackId here: online, the room has a version for the seat, this
// PC's player isn't on it, the seat has a holder here, and the version names another character that this PC doesn't
// have or can't seat there (can_take). Read after net_apply has run, it is exactly the seats net_apply left as they
// are; before (the lobby, between two Character Select runs) a character it will bring in is not a fallback.
static bool net_fallback(const State& s, const Net& n, int si) {
  if (!n.online || si < 0 || si >= kSeats || !n.ver[si].seq || s.holder[si] < 0 || n.stand == kFirstSeat + si)
    return false;
  int k = char_by_hash(s, n.ver[si].hash);
  return k != s.holder[si] && (k < 0 || !can_take(s, si, k));
}
// Brings every seat to its target (net_target) through `swap(si, k) -> bool` (the game side: records, rows, aliases,
// engine; it updates s.holder), in passes (a character on another seat here frees up once that seat moved). A seat left
// as it is gets one `say` line per version: the character isn't on this PC's bench, or it can't take the seat now.
// Returns how many seats moved.
template <class Swap, class Say>
static int net_apply(State& s, Net& n, Swap swap, Say say) {
  int moved_total = 0;
  for (int pass = 0; pass <= kSeats; pass++) {
    bool moved = false;
    for (int si = 0; si < kSeats; si++) {
      int k = net_target(s, n, si);
      if (k >= 0 && can_take(s, si, k) && swap(si, k)) moved = true, moved_total++;
    }
    if (!moved) break;
  }
  char msg[300];
  for (int si = 0; si < kSeats; si++) {
    const NetVer& v = n.ver[si];
    int h = s.holder[si];
    if (!v.seq || h < 0 || n.stand == kFirstSeat + si || (n.logged_seq[si] == v.seq && n.logged_nonce[si] == v.nonce))
      continue;
    int k = char_by_hash(s, v.hash);
    if (k == h) continue;
    n.logged_seq[si] = v.seq, n.logged_nonce[si] = v.nonce;
    char hx[17];
    for (int i = 0; i < 8; i++) snprintf(hx + 2 * i, 3, "%02x", v.hash[i]);
    if (k < 0)
      snprintf(msg, sizeof msg, "roster: online: seat %d: the room's character (hash %s) is not on this PC's bench: a "
               "player on that seat is shown as Axe Armor (the game's stand-in for a character it doesn't have); "
               "the seat's row here keeps %s", kFirstSeat + si, hx, s.ch[h].uuid);
    else
      snprintf(msg, sizeof msg, "roster: online: seat %d: the room's character %s can't take the seat here now: a player "
               "on that seat is shown as Axe Armor; the seat's row here keeps %s", kFirstSeat + si, s.ch[k].uuid,
               s.ch[h].uuid);
    say(msg);
  }
  return moved_total;
}

// ----------------------------------------------------------------------------------------------- characters.json
// {"format": 1, "written": ..., "save_sha256": ..., "seats": {"<seat>": {"character", "mod"}}, "bench": {uuid: {"mod",
// "rows"}}} of a state (§7): seats = the seat lines' seats and who holds them; bench = every character on no seat
static std::string characters_json(const State& s, const char* written, const char* sha) {
  std::string o = "{\"format\": 1, \"written\": \"";
  o += written;
  o += "\", \"save_sha256\": \"";
  o += sha;
  o += "\", \"seats\": {";
  bool first = true;
  for (int i = 0; i < kSeats; i++) {
    if (s.holder[i] < 0) continue;
    const Char& c = s.ch[s.holder[i]];
    char t[200];
    snprintf(t, sizeof t, "%s\"%d\": {\"character\": \"%s\", \"mod\": \"%s\"}", first ? "" : ", ", kFirstSeat + i, c.uuid, c.mod);
    o += t;
    first = false;
  }
  o += "}, \"bench\": {";
  first = true;
  for (size_t k = 0; k < s.ch.size(); k++) {
    if (seat_of(s, (int)k) >= 0) continue;
    const Char& c = s.ch[k];
    char t[200];
    snprintf(t, sizeof t, "%s\"%s\": {\"mod\": \"%s\", \"rows\": \"", first ? "" : ", ", c.uuid, c.mod);
    o += t;
    for (uint32_t j = 0; j < kRowBytes; j++) {
      static const char h[] = "0123456789abcdef";
      o += h[c.rows[j] >> 4];
      o += h[c.rows[j] & 15];
    }
    o += "\"}";
    first = false;
  }
  o += "}}\n";
  return o;
}

// Every alias line through `check(alias)` (nullptr: fine; else the reason it is refused). A refused line is dropped
// from s.alias (never applied later: its game path keeps serving the boot file) and blocks: the character it serves,
// or, when it is a seat's own holder's line (a swap back could not restore that seat's files), every benched character
// of that holder's template. `say(text)` gets one line per refusal.
template <class Check, class Say>
static void drop_refused(State& s, Check check, Say say) {
  std::vector<Alias> kept;
  char msg[400];
  for (const Alias& a : s.alias) {
    const char* w = check(a);
    if (!w) {
      kept.push_back(a);
      continue;
    }
    Char& c = s.ch[a.ch];
    if (s.home_of_seat[a.seat - kFirstSeat] == a.ch) {
      snprintf(msg, sizeof msg, "roster: alias of seat %d's holder %s refused (%s): %s: its template's bench can't swap",
               a.seat, c.uuid, w, a.game.c_str());
      say(msg);
      for (Char& o : s.ch)
        if (!strcmp(o.tmpl, c.tmpl) && o.home >= kFirstBench) o.blocked = true;
    } else if (!c.blocked) {
      snprintf(msg, sizeof msg, "roster: %s can't take a seat this start: alias refused (%s): %s", c.uuid, w, a.game.c_str());
      say(msg);
      c.blocked = true;
    }
  }
  s.alias = std::move(kept);
}

}  // namespace roster
