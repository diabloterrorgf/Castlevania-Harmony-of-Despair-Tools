// Offline checks for gameport.h (the game port option), padmap.h (the pad option) and copyopts.h. Build and run:
//   clang++ -std=c++20 -O1 tools/hodproxy/test_gameport.cpp -lws2_32 -o work/behaviour_dev/out/test_gameport.exe
//   test_gameport.exe
// Plays two copies of the game in one process on the real Windows sockets: "copy 1" binds the game port 49000 with
// WS2_32's own bind (stock), "copy 2" goes through the wrappers with the option on. Also checks install() on this
// test exe's own import slots (it imports bind/getsockname/closesocket from WS2_32 like harmonyrecomp.exe).
#include <winsock2.h>
#include <ws2tcpip.h>
#include "gameport.h"
#include "padmap.h"
#include <cstdarg>
#include <cstdio>
#include <string>

static int g_fail = 0, g_n = 0;
#define CHECK(c)                                                                \
  do {                                                                          \
    g_n++;                                                                      \
    if (!(c)) g_fail++, std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); \
  } while (0)

static std::string g_last;
static void logv(const char* fmt, ...) {
  char b[512];
  va_list a;
  va_start(a, fmt);
  vsnprintf(b, sizeof b, fmt, a);
  va_end(a);
  g_last = b;
  std::printf("  log: %s\n", b);
}

static void test_parse() {
  CHECK(gameport::parse("0") == 0);
  CHECK(gameport::parse(" 49100 \r\n") == 49100);
  CHECK(gameport::parse("1024") == 1024);
  CHECK(gameport::parse("65535") == 65535);
  CHECK(gameport::parse("1023") == -1);
  CHECK(gameport::parse("65536") == -1);
  CHECK(gameport::parse("") == -1);
  CHECK(gameport::parse("  ") == -1);
  CHECK(gameport::parse("49k") == -1);
  CHECK(gameport::parse("-1") == -1);
  CHECK(gameport::parse("0000049100") == -1);   // (more than 5 digits)
  CHECK(gameport::parse("1 2") == -1);
}

static void test_remap() {
  using gameport::remap;
  CHECK(remap(49000, 0) == 0);
  CHECK(remap(49000, 49100) == 49100);
  CHECK(remap(49001, 49100) == 49101);
  CHECK(remap(48001, 49100) == 48101);
  CHECK(remap(49023, 65530) == 0);     // (off the end: any free port)
  CHECK(remap(48001, 1024) == 0);      // (below 1024: any free port)
  CHECK(remap(48000, 49100) == -1);    // (game port 0: not remapped; gamesock leaves port 0 as 0)
  CHECK(remap(49024, 49100) == -1);
  CHECK(remap(47658, 49100) == -1);    // (the lobby)
  CHECK(remap(0, 49100) == -1);        // (the online client's any-port socket)
  CHECK(remap(3074, 0) == -1);
}

// 127.0.0.1 only: on every address each new build folder made Windows ask about the firewall (12 questions a run).
static sockaddr_in local_port(uint16_t p) {
  sockaddr_in a{};
  a.sin_family = AF_INET;
  a.sin_port = htons(p);
  a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  return a;
}
static uint16_t real_port(SOCKET s) {
  sockaddr_in a{};
  int l = sizeof a;
  return ::getsockname(s, (sockaddr*)&a, &l) == 0 ? ntohs(a.sin_port) : 0;
}

// The wrappers on the real sockets, with the originals set by hand.
static void test_two_copies(int base) {
  std::printf("two copies, base %d\n", base);
  gameport::o_bind = (gameport::BindFn)&::bind;
  gameport::o_getsockname = (gameport::NameFn)&::getsockname;
  gameport::o_closesocket = (gameport::CloseFn)&::closesocket;
  gameport::g_log = &logv;
  gameport::g_base = base;
  SOCKET c1 = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  SOCKET c2 = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  sockaddr_in a = local_port(49000);
  int r1 = ::bind(c1, (sockaddr*)&a, sizeof a);   // copy 1: stock
  if (r1 != 0) {
    std::printf("  (port 49000 is in use on this PC: the stock half can't be shown; skipped)\n");
    closesocket(c1);
    closesocket(c2);
    return;
  }
  CHECK(::bind(c2, (sockaddr*)&a, sizeof a) != 0);   // (the clash itself: the second stock bind fails)
  SOCKET c3 = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);   // (a fresh socket: c2's failed bind)
  CHECK(gameport::h_bind(c3, &a, sizeof a) == 0);        // copy 2 through the wrapper
  uint16_t rp = real_port(c3);
  CHECK(rp != 0 && rp != 49000);
  if (base) CHECK(rp == base);
  sockaddr_in got{};
  int gl = sizeof got;
  CHECK(gameport::h_getsockname(c3, &got, &gl) == 0);
  CHECK(ntohs(got.sin_port) == 49000);   // (what the older PC build's Bind reads back: GamePort(49000) = 1000)
  CHECK(got.sin_family == AF_INET);
  // the copy's datagrams still arrive on its real port
  SOCKET tx = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  sockaddr_in ta = local_port(0);
  CHECK(::bind(tx, (sockaddr*)&ta, sizeof ta) == 0);   // (else sendto binds it on every address)
  sockaddr_in to{};
  to.sin_family = AF_INET;
  to.sin_port = htons(rp);
  inet_pton(AF_INET, "127.0.0.1", &to.sin_addr);
  CHECK(sendto(tx, "hi", 2, 0, (sockaddr*)&to, sizeof to) == 2);
  char buf[8] = {};
  CHECK(recv(c3, buf, sizeof buf, 0) == 2 && buf[0] == 'h');
  // other binds pass through: the lobby's port and the online client's any-port socket
  SOCKET lob = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  sockaddr_in la = local_port(47658);
  if (gameport::h_bind(lob, &la, sizeof la) == 0) {
    CHECK(real_port(lob) == 47658);
    gl = sizeof got;
    CHECK(gameport::h_getsockname(lob, &got, &gl) == 0 && ntohs(got.sin_port) == 47658);
  }
  SOCKET on = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  sockaddr_in oa = local_port(0);
  CHECK(gameport::h_bind(on, &oa, sizeof oa) == 0);
  gl = sizeof got;
  CHECK(gameport::h_getsockname(on, &got, &gl) == 0 && ntohs(got.sin_port) == real_port(on));
  // closesocket forgets: the table no longer names c3
  CHECK(gameport::asked_for(c3) == 49000);
  CHECK(gameport::h_closesocket(c3) == 0);
  CHECK(gameport::asked_for(c3) == 0);
  // a short buffer for getsockname is left to WS2_32 (it fails with WSAEFAULT, nothing written by the wrapper)
  SOCKET c4 = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  CHECK(gameport::h_bind(c4, &a, sizeof a) == 0);
  char tiny[8] = {};
  int sl = sizeof tiny;
  CHECK(gameport::h_getsockname(c4, tiny, &sl) != 0);
  CHECK(gameport::h_closesocket(c4) == 0);
  closesocket(c1);
  closesocket(c2);
  closesocket(tx);
  closesocket(lob);
  closesocket(on);
}

static void test_off() {
  std::printf("option off\n");
  gameport::g_base = -1;
  SOCKET s = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  sockaddr_in a = local_port(0);
  CHECK(gameport::h_bind(s, &a, sizeof a) == 0);
  CHECK(gameport::asked_for(s) == 0);
  closesocket(s);
}

static void test_table() {
  std::printf("table\n");
  for (uintptr_t i = 1; i <= gameport::kSlots; i++) gameport::remember(i * 4, 49000);
  g_last.clear();
  gameport::remember(9999, 49000);   // (full)
  CHECK(g_last.find("table full") != std::string::npos);
  gameport::remember(8, 49001);      // (an existing socket: updated in place)
  CHECK(gameport::asked_for(8) == 49001);
  for (uintptr_t i = 1; i <= gameport::kSlots; i++) gameport::forget(i * 4);
  CHECK(gameport::asked_for(8) == 0);
}

// install() on this exe's own WS2_32 import slots.
static void test_install() {
  std::printf("install\n");
  wchar_t dir[MAX_PATH];
  GetTempPathW(MAX_PATH, dir);   // (no hodmods\copy.txt there)
  SetEnvironmentVariableW(L"HOD_GAME_PORT", nullptr);
  g_last.clear();
  gameport::g_base = -1;
  gameport::install(GetModuleHandleW(nullptr), dir, &logv);
  CHECK(g_last.empty());   // (not asked for: nothing logged)
  SetEnvironmentVariableW(L"HOD_GAME_PORT", L"12");
  gameport::install(GetModuleHandleW(nullptr), dir, &logv);
  CHECK(g_last.find("off (bad value \"12\"") != std::string::npos);
  CHECK(gameport::g_base == -1);
  SetEnvironmentVariableW(L"HOD_GAME_PORT", L"0");
  gameport::install(GetModuleHandleW(nullptr), dir, &logv);
  CHECK(g_last.find("gameport: on") != std::string::npos);
  CHECK(gameport::g_base == 0);
  // this exe's own calls now go through the wrappers (the import slots were rewritten)
  SOCKET c1 = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  SOCKET c2 = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  sockaddr_in a = local_port(49000);
  int r1 = bind(c1, (sockaddr*)&a, sizeof a);   // (through the wrapper too: any free port)
  int r2 = bind(c2, (sockaddr*)&a, sizeof a);
  CHECK(r1 == 0 && r2 == 0);   // (both "copies" bound "49000")
  sockaddr_in g1{}, g2{};
  int l1 = sizeof g1, l2 = sizeof g2;
  CHECK(getsockname(c1, (sockaddr*)&g1, &l1) == 0 && ntohs(g1.sin_port) == 49000);
  CHECK(getsockname(c2, (sockaddr*)&g2, &l2) == 0 && ntohs(g2.sin_port) == 49000);
  CHECK(gameport::asked_for(c1) == 49000);
  closesocket(c1);
  CHECK(gameport::asked_for(c1) == 0);
  closesocket(c2);
}

// ---- padmap.h
static DWORD g_seen_user = 99;
static DWORD WINAPI fake_state(DWORD u, void*) { g_seen_user = u; return 0; }
static DWORD WINAPI fake_caps(DWORD u, DWORD, void*) { g_seen_user = u; return 0; }
static DWORD WINAPI fake_key(DWORD u, DWORD, void* ks) {
  g_seen_user = u;
  ((uint8_t*)ks)[6] = (uint8_t)u;
  return 0;
}

static void test_pad_pure() {
  std::printf("pad: pure\n");
  CHECK(padmap::parse("1") == 0);
  CHECK(padmap::parse(" 4 ") == 3);
  CHECK(padmap::parse("0") == -1);
  CHECK(padmap::parse("5") == -1);
  CHECK(padmap::parse("x") == -1);
  { bool f = false;
    CHECK(padmap::parse("4f", &f) == 3 && f);
    CHECK(padmap::parse(" 2F ", &f) == 1 && f);
    CHECK(padmap::parse("3", &f) == 2 && !f);
    CHECK(padmap::parse("f", &f) == -1);
    CHECK(padmap::parse("5f", &f) == -1);
    CHECK(padmap::parse("4ff", &f) == -1); }
  CHECK(padmap::map_user(0, 2) == 2);
  CHECK(padmap::map_user(0xFF, 2) == 2);
  CHECK(padmap::map_user(1, 2) == -1);
  CHECK(padmap::map_user(3, 0) == -1);
  CHECK(padmap::map_user(3, -1) == 3);   // (off: as asked)
  padmap::g_pad = -1;
  CHECK(padmap::reads(0) && padmap::reads(3));
  padmap::g_pad = 1;
  CHECK(!padmap::reads(0) && padmap::reads(1) && !padmap::reads(2));
  padmap::g_pad = -1;
}

static void test_pad_gpa() {
  std::printf("pad: GetProcAddress wrapper\n");
  HMODULE x = LoadLibraryW(L"xinput1_4.dll");
  CHECK(x != nullptr);
  if (!x) return;
  padmap::o_gpa = &::GetProcAddress;
  padmap::g_log = &logv;
  padmap::g_pad = -1;
  FARPROC real = ::GetProcAddress(x, "XInputGetState");
  CHECK(padmap::h_gpa(x, "XInputGetState") == real);   // (off: the real one)
  padmap::g_pad = 2;
  CHECK(padmap::h_gpa(x, "XInputGetState") == (FARPROC)&padmap::h_state);
  CHECK(padmap::o_state == (padmap::GetStateFn)real);
  CHECK(padmap::h_gpa(x, (LPCSTR)100) == (FARPROC)&padmap::h_state_ex);
  CHECK(padmap::h_gpa(x, "XInputGetCapabilities") == (FARPROC)&padmap::h_caps);
  CHECK(padmap::h_gpa(x, "XInputSetState") == (FARPROC)&padmap::h_set);
  CHECK(padmap::h_gpa(x, "XInputGetKeystroke") == (FARPROC)&padmap::h_key);
  CHECK(padmap::h_gpa(x, "XInputEnable") == ::GetProcAddress(x, "XInputEnable"));   // (not wrapped)
  HMODULE k = GetModuleHandleW(L"kernel32.dll");
  CHECK(padmap::h_gpa(k, "GetProcAddress") == ::GetProcAddress(k, "GetProcAddress"));
  CHECK(padmap::h_gpa(k, "XInputGetState") == nullptr);   // (kernel32 has none: passed through)
  // the wrappers map user 0 to pad 3 (index 2) and hide users 1-3
  padmap::o_state = &fake_state;
  padmap::o_state_ex = &fake_state;
  padmap::o_caps = &fake_caps;
  padmap::o_set = &fake_state;
  padmap::o_key = &fake_key;
  char st[32] = {};
  g_seen_user = 99;
  CHECK(padmap::h_state(0, st) == 0 && g_seen_user == 2);
  g_seen_user = 99;
  CHECK(padmap::h_state(1, st) == padmap::kNotConnected && g_seen_user == 99);
  CHECK(padmap::h_state_ex(0, st) == 0 && g_seen_user == 2);
  CHECK(padmap::h_state_ex(3, st) == padmap::kNotConnected);
  g_seen_user = 99;
  CHECK(padmap::h_caps(0, 1, st) == 0 && g_seen_user == 2);
  CHECK(padmap::h_caps(2, 1, st) == padmap::kNotConnected);
  CHECK(padmap::h_set(0, st) == 0 && g_seen_user == 2);
  CHECK(padmap::h_set(1, st) == padmap::kNotConnected);
  CHECK(padmap::h_key(0xFF, 0, st) == 0 && g_seen_user == 2 && st[6] == 0);   // (UserIndex reads as user 0)
  CHECK(padmap::h_key(1, 0, st) == padmap::kNotConnected);
  padmap::g_pad = -1;
}

// install() on this exe's own GetProcAddress slot, and the copy.txt file.
static void test_pad_install() {
  std::printf("pad: install + copy.txt\n");
  wchar_t tmp[MAX_PATH];
  GetTempPathW(MAX_PATH, tmp);
  std::wstring dir = std::wstring(tmp) + L"test_gameport_copy\\";
  CreateDirectoryW(dir.c_str(), nullptr);
  CreateDirectoryW((dir + L"hodmods").c_str(), nullptr);
  FILE* f = _wfopen((dir + L"hodmods\\copy.txt").c_str(), L"wb");
  std::fputs("\xEF\xBB\xBF# copy 2\r\n  pad 2   # the second pad\r\ngame_port 49100\r\npadx 3\r\n", f);
  CHECK(f != nullptr);
  if (!f) return;
  std::fclose(f);
  char v[64];
  SetEnvironmentVariableW(L"HOD_PAD", nullptr);
  SetEnvironmentVariableW(L"HOD_GAME_PORT", nullptr);
  CHECK(copyopts::read(dir.c_str(), L"HOD_PAD", "pad", v, sizeof v) && !strcmp(v, "2"));
  CHECK(copyopts::read(dir.c_str(), L"HOD_GAME_PORT", "game_port", v, sizeof v) && !strcmp(v, "49100"));
  CHECK(!copyopts::read(dir.c_str(), L"HOD_NOPE", "nope", v, sizeof v));
  SetEnvironmentVariableW(L"HOD_PAD", L"3");   // (the variable wins)
  CHECK(copyopts::read(dir.c_str(), L"HOD_PAD", "pad", v, sizeof v) && !strcmp(v, "3"));
  SetEnvironmentVariableW(L"HOD_PAD", L"9");
  g_last.clear();
  padmap::install(GetModuleHandleW(nullptr), dir.c_str(), &logv);
  CHECK(g_last.find("pad: off (bad value \"9\"") != std::string::npos && padmap::g_pad == -1);
  SetEnvironmentVariableW(L"HOD_PAD", nullptr);   // (the file's "pad 2")
  padmap::install(GetModuleHandleW(nullptr), dir.c_str(), &logv);
  CHECK(g_last.find("pad: on (XInput pad 2") != std::string::npos && padmap::g_pad == 1);
  HMODULE x = LoadLibraryW(L"xinput1_4.dll");
  if (x) CHECK(GetProcAddress(x, "XInputGetState") == (FARPROC)&padmap::h_state);   // (this exe's own call, wrapped)
  DeleteFileW((dir + L"hodmods\\copy.txt").c_str());
  RemoveDirectoryW((dir + L"hodmods").c_str());
  RemoveDirectoryW(dir.c_str());
}

static void log_all(const char* fmt, ...) {   // (keeps every line, not only the last)
  char b[512];
  va_list a;
  va_start(a, fmt);
  vsnprintf(b, sizeof b, fmt, a);
  va_end(a);
  g_last += b;
  g_last += "\n";
}

// Owner mode (HOD_PAD_OWNER): the launcher's shared block, not the foreground window, picks the copy reading the pad.
static void test_pad_owner() {
  std::printf("pad: owner mode\n");
  wchar_t nm[64];
  CHECK(padmap::owner_name("HoDPadOwner", nm, 64) && !wcscmp(nm, L"Local\\HoDPadOwner"));
  CHECK(padmap::owner_name("  a.b-c_9 \r\n", nm, 64) && !wcscmp(nm, L"Local\\a.b-c_9"));
  CHECK(!padmap::owner_name("", nm, 64));
  CHECK(!padmap::owner_name("a b", nm, 64));
  CHECK(!padmap::owner_name("Global\\x", nm, 64));
  CHECK(!padmap::owner_name("x/y", nm, 64));
  CHECK(!padmap::owner_name("0123456789012345678901234567890123456789012345678", nm, 64));   // (49)
  CHECK(padmap::owner_name("012345678901234567890123456789012345678901234567", nm, 64));     // (48)
  CHECK(!padmap::owner_name("abc", nm, 8));   // (out too small)
  uint8_t b[4] = {0, 0, 0, 5};
  CHECK(padmap::owner_says(b, 3, 5) && !padmap::owner_says(b, 3, 4) && !padmap::owner_says(b, 0, 5));
  CHECK(!padmap::owner_says(nullptr, 3, 5) && !padmap::owner_says(b, 4, 5) && !padmap::owner_says(b, -1, 5));

  // in_front() with the block: absent -> untouched; then made, and the byte decides (the foreground is not asked)
  wchar_t name[64];
  swprintf(name, 64, L"HoDPadOwnerTest%lu", GetCurrentProcessId());
  char an[64];
  snprintf(an, sizeof an, "HoDPadOwnerTest%lu", GetCurrentProcessId());
  padmap::g_log = &logv;
  CHECK(padmap::owner_name(an, padmap::g_owner, 64));
  padmap::g_owner_view = nullptr;
  padmap::g_owner_next = 0;
  padmap::g_owner_logged = 0;
  padmap::g_focus = true;
  padmap::g_pad = 3;
  padmap::g_inst = 5;
  g_last.clear();
  CHECK(!padmap::in_front() && g_last.find("not there yet") != std::string::npos);
  CHECK(!padmap::reads(3));
  HANDLE h = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, 4, (std::wstring(L"Local\\") + name).c_str());
  auto* w = h ? (volatile uint8_t*)MapViewOfFile(h, FILE_MAP_WRITE, 0, 0, 4) : nullptr;
  CHECK(w != nullptr);
  if (!w) return;
  w[3] = 5;
  CHECK(!padmap::in_front());   // (looked for again only after a second)
  padmap::g_owner_next = 0;
  CHECK(padmap::in_front() && g_last.find("found") != std::string::npos);
  CHECK(padmap::reads(3) && !padmap::reads(0));
  w[3] = 4;
  CHECK(!padmap::in_front() && !padmap::reads(3));
  // the wrappers: not the owner -> untouched state, empty keystroke, no rumble; the owner -> the pad as it is
  padmap::o_state = &fake_state;
  padmap::o_key = &fake_key;
  padmap::o_set = &fake_state;
  char st[32];
  memset(st, 0x55, sizeof st);
  CHECK(padmap::h_state(0, st) == 0 && st[4] == 0 && st[15] == 0 && (uint8_t)st[16] == 0x55);
  g_seen_user = 99;
  CHECK(padmap::h_set(0, st) == 0 && g_seen_user == 99);
  CHECK(padmap::h_key(0, 0, st) == padmap::kEmpty);
  w[3] = 5;
  memset(st, 0x55, sizeof st);
  CHECK(padmap::h_state(0, st) == 0 && (uint8_t)st[4] == 0x55);
  CHECK(padmap::h_set(0, st) == 0 && g_seen_user == 3);
  w[3] = 0;   // (nobody)
  CHECK(!padmap::in_front());
  UnmapViewOfFile((void*)w);
  CloseHandle(h);   // (the copy's own view keeps the block)
  UnmapViewOfFile((void*)padmap::g_owner_view);
  padmap::g_owner_view = nullptr;
  padmap::g_owner[0] = 0;
  padmap::g_focus = false;
  padmap::g_pad = -1;

  // install(): the option's messages (each ends before the import slot is touched, or fails on a slot already taken)
  wchar_t tmp[MAX_PATH];
  GetTempPathW(MAX_PATH, tmp);
  std::wstring dir = std::wstring(tmp) + L"test_gameport_owner\\";   // (no copy.txt: the variables only)
  SetEnvironmentVariableW(L"HOD_PAD", L"4f");
  SetEnvironmentVariableW(L"HOD_PAD_OWNER", L"bad name");
  g_last.clear();
  padmap::install(GetModuleHandleW(nullptr), dir.c_str(), &logv);
  CHECK(g_last.find("pad: off (bad owner name") != std::string::npos && padmap::g_pad == -1 && !padmap::g_owner[0]);
  SetEnvironmentVariableW(L"HOD_PAD_OWNER", L"HoDPadOwner");
  SetEnvironmentVariableW(L"HOD_INSTANCE", L"7");
  padmap::install(GetModuleHandleW(nullptr), dir.c_str(), &logv);
  CHECK(g_last.find("pad: off (owner mode needs an instance number") != std::string::npos && !padmap::g_owner[0]);
  SetEnvironmentVariableW(L"HOD_INSTANCE", L"5");
  padmap::install(GetModuleHandleW(nullptr), dir.c_str(), &logv);   // (this exe's slot holds h_gpa by now)
  CHECK(g_last.find("pad: off (rexruntime.dll's GetProcAddress import slot not found") != std::string::npos);
  CHECK(!padmap::g_owner[0] && !padmap::g_focus && padmap::g_inst == 5);
  SetEnvironmentVariableW(L"HOD_PAD", L"2");   // (owner left out without "<n>f": logged, the pad option goes on)
  g_last.clear();
  padmap::install(GetModuleHandleW(nullptr), dir.c_str(), &log_all);
  CHECK(g_last.find("pad: owner \"HoDPadOwner\" left out") != std::string::npos && !padmap::g_owner[0]);
  SetEnvironmentVariableW(L"HOD_PAD", nullptr);
  SetEnvironmentVariableW(L"HOD_PAD_OWNER", nullptr);
  SetEnvironmentVariableW(L"HOD_INSTANCE", nullptr);
  padmap::g_pad = -1;
  padmap::g_focus = false;
}

int main() {
  WSADATA w;
  WSAStartup(MAKEWORD(2, 2), &w);
  test_parse();
  test_remap();
  test_two_copies(0);
  test_two_copies(49100);
  test_off();
  test_table();
  test_install();
  test_pad_pure();
  test_pad_gpa();
  test_pad_install();
  test_pad_owner();
  std::printf("%d checks, %d failed\n", g_n, g_fail);
  return g_fail ? 1 : 0;
}
