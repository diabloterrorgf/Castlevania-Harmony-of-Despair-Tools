// openhod: src/hod/platform/localstream.h, offline. Over the named pipe (Windows) and the Unix-domain socket: long data
// both ways, a client that goes, a refusal still read after the server closed, one that stops reading, stop and wake,
// one owner of a name; the socket's addresses, a file left by a crash, a path too long; the token text's ways in.
// Also built for Android by hand (its POSIX side): the file uses no Windows call outside #if.
// Build and run: src\hod\tests\run_tests.cmd.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <string>
#include <thread>

#include "../platform/localstream.h"
#include "../platform/platform.h"

#if defined(_WIN32)
#include <windows.h>
#include <aclapi.h>
#pragma comment(lib, "advapi32.lib")
#else
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

namespace fs = std::filesystem;
using namespace hod::platform;
using local::Address;
using local::Io;

static int g_fail, g_pass;
#define CHECK(c, ...)                          \
  do {                                         \
    if (c) {                                   \
      g_pass++;                                \
    } else {                                   \
      g_fail++;                                \
      std::printf("FAIL line %d: ", __LINE__); \
      std::printf(__VA_ARGS__);                \
      std::printf("\n");                       \
    }                                          \
  } while (0)

static void SetEnv(const char* name, const std::string& value) {
#if defined(_WIN32)
  SetEnvironmentVariableW(Utf8Path(name).c_str(), value.empty() ? nullptr : Utf8Path(value).c_str());
#else
  if (value.empty())
    unsetenv(name);
  else
    setenv(name, value.c_str(), 1);
#endif
}

static std::string ReadAll(local::Stream& s, size_t want, int ms = 10000) {
  local::Signal stop(true), wake(false);
  std::string got;
  const auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(ms);
  while (got.size() < want && std::chrono::steady_clock::now() < until) {
    if (s.Read(&got) == Io::kGone) break;
    if (got.size() < want) s.Wait(stop, wake, 50);
  }
  return got;
}

static bool Gone(local::Stream& s, int ms = 5000) {
  local::Signal stop(true), wake(false);
  std::string got;
  const auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(ms);
  while (std::chrono::steady_clock::now() < until) {
    if (s.Read(&got) == Io::kGone) return true;
    s.Wait(stop, wake, 50);
  }
  return false;
}

static std::string Big(size_t n) {
  std::string s(n, 0);
  for (size_t i = 0; i < n; i++) s[i] = static_cast<char>(i * 31 + (i >> 11));
  return s;
}

static void TestStream(const Address& a) {
  std::string err;
  local::Signal stop(true), wake(false);
  auto l = local::Listen(a, {}, &err);
  CHECK(l != nullptr, "listen: %s", err.c_str());
  if (!l) return;
  CHECK(!local::Listen(a, {}, &err) && !err.empty(), "a second owner of the name is refused");

  const std::string big = Big(3 * 1024 * 1024);
  {
    auto c = local::Connect(a, 3000);
    auto s = l->Accept(stop);
    CHECK(c && s, "connect and accept");
    if (!c || !s) return;
    std::string none;
    CHECK(s->Read(&none) == Io::kPending && none.empty(), "nothing sent: nothing read");
    s->Wait(stop, wake, 100);   // (a new socket may end the first wait: it has room to write)
    const auto t0 = std::chrono::steady_clock::now();
    s->Wait(stop, wake, 100);
    CHECK(std::chrono::steady_clock::now() - t0 > std::chrono::milliseconds(50), "nothing sent: a wait waits");
    // both ways at once, 3 MiB each
    std::string at_client;
    std::thread t([&] {
      at_client = ReadAll(*c, big.size());
      c->WriteAll(big, 5000);
    });
    CHECK(s->Write(big), "a long write starts");
    std::string at_server;
    const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(20);
    while (at_server.size() < big.size() && std::chrono::steady_clock::now() < until) {
      if (s->PollWrite() == Io::kGone || s->Read(&at_server) == Io::kGone) break;
      s->Wait(stop, wake, 50);
    }
    t.join();
    CHECK(at_client == big, "the client got all %zu bytes (%zu)", big.size(), at_client.size());
    CHECK(at_server == big, "the server got all %zu bytes (%zu)", big.size(), at_server.size());
    CHECK(s->PollWrite() == Io::kDone, "the write ended");
    // wake ends a wait, once; stop stays
    std::thread w([&] {
      std::this_thread::sleep_for(std::chrono::milliseconds(50));
      wake.Set();
    });
    const auto t1 = std::chrono::steady_clock::now();
    none.clear();
    while (s->Read(&none) == Io::kDone) {
    }
    // (a wait may also end early because the socket has room to write: wait again until wake's time has come, and once
    // more to take it if the last wait ended just before it)
    do s->Wait(stop, wake, 5000);
    while (std::chrono::steady_clock::now() - t1 < std::chrono::milliseconds(45));
    w.join();
    s->Wait(stop, wake, 100);
    CHECK(std::chrono::steady_clock::now() - t1 < std::chrono::seconds(3), "wake ends a wait");
    CHECK(!wake.WaitMs(0), "... and is taken by it");
    c.reset();
    CHECK(Gone(*s), "the client went");
    CHECK(!s->WriteAll(big, 500), "nothing can be written to it");
  }
  {
    // a refusal is read although the server closed at once, with bytes of the client's unread
    auto c = local::Connect(a, 3000);
    auto s = l->Accept(stop);
    CHECK(c && s, "connect and accept 2");
    if (!c || !s) return;
    CHECK(c->WriteAll(Big(20000), 3000), "the client writes");
    CHECK(s->WriteAll("refused\n", 1000), "the server answers");
    s.reset();
    CHECK(ReadAll(*c, 8) == "refused\n", "the answer is read after the close");
    CHECK(Gone(*c), "then the end");
  }
  {
    // a client that stopped reading: the write gives up, it doesn't hang
    auto c = local::Connect(a, 3000);
    auto s = l->Accept(stop);
    CHECK(c && s, "connect and accept 3");
    if (!c || !s) return;
    const auto t0 = std::chrono::steady_clock::now();
    CHECK(!s->WriteAll(Big(64 * 1024 * 1024), 300), "a client that stopped reading fails the write");
    CHECK(std::chrono::steady_clock::now() - t0 < std::chrono::seconds(20), "... in time");
  }
  // stop ends a waiting accept
  std::thread t([&] {
    std::this_thread::sleep_for(std::chrono::milliseconds(50));
    stop.Set();
  });
  CHECK(!l->Accept(stop), "stop ends an accept");
  t.join();
  CHECK(stop.WaitMs(0) && stop.WaitMs(0), "a manual signal stays set");
  stop.Reset();
  CHECK(!stop.WaitMs(0), "... until it is reset");
  l.reset();
  CHECK(!local::Connect(a, 50), "closed: nobody answers");
  l = local::Listen(a, {}, &err);
  CHECK(l != nullptr, "the name is free again: %s", err.c_str());
  l.reset();

  // one client at a time: the next is served after the first went
  local::ListenOptions one;
  one.single = true;
  l = local::Listen(a, one, &err);
  CHECK(l != nullptr, "listen for one: %s", err.c_str());
  if (!l) return;
  for (int i = 0; i < 2; i++) {
    std::unique_ptr<local::Stream> c;   // (a pipe's one instance takes a client only while an accept waits)
    std::thread opens([&] {
      c = local::Connect(a, 3000);
      if (!c) stop.Set();
    });
    auto s = l->Accept(stop);
    opens.join();
    CHECK(c && s && c->WriteAll("hi", 1000) && ReadAll(*s, 2) == "hi", "one at a time: client %d", i);
    c.reset();
    CHECK(s && Gone(*s), "client %d went", i);
  }
}

#if defined(_WIN32)
// The pipe is this user's alone: one entry in its rights, ours, and somebody else (here: nobody, the anonymous user,
// whom Windows' default rights let read) can't open it, so can't take its one place.
static void TestPipeRights() {
  const Address a{Address::Kind::kPipe, "\\\\.\\pipe\\openhod-test-rights-" + std::to_string(ProcessId())};
  for (const bool single : {true, false}) {
    local::ListenOptions o;
    o.single = single;
    std::string err;
    local::Signal stop(true);
    auto l = local::Listen(a, o, &err);
    CHECK(l != nullptr, "listen: %s", err.c_str());
    if (!l) return;
    for (int i = 0; i < 2; i++) {   // (the first instance, and the one made after a client: its rights are its own)
      std::unique_ptr<local::Stream> served;
      std::thread accepts([&] { served = l->Accept(stop); });
      std::this_thread::sleep_for(std::chrono::milliseconds(50));   // (it waits for a client now)
      CHECK(ImpersonateAnonymousToken(GetCurrentThread()) != FALSE, "anonymous: error %lu", GetLastError());
      const HANDLE other = CreateFileA(a.name.c_str(), GENERIC_READ, 0, nullptr, OPEN_EXISTING, 0, nullptr);
      const DWORD why = other == INVALID_HANDLE_VALUE ? GetLastError() : 0;
      RevertToSelf();
      CHECK(why == ERROR_ACCESS_DENIED, "another user opens the pipe for reading: error %lu", why);
      if (other != INVALID_HANDLE_VALUE) CloseHandle(other);
      const HANDLE own = CreateFileA(a.name.c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, 0, nullptr);
      CHECK(own != INVALID_HANDLE_VALUE, "this user opens it (round %d): error %lu", i, GetLastError());
      if (own == INVALID_HANDLE_VALUE) stop.Set();
      accepts.join();
      stop.Reset();
      PACL acl = nullptr;
      PSECURITY_DESCRIPTOR sd = nullptr;
      if (own != INVALID_HANDLE_VALUE &&
          GetSecurityInfo(own, SE_KERNEL_OBJECT, DACL_SECURITY_INFORMATION, nullptr, nullptr, &acl, nullptr, &sd) == 0) {
        BYTE me[256];
        DWORD n = 0;
        HANDLE token = nullptr;
        OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &token);
        GetTokenInformation(token, TokenUser, me, sizeof me, &n);
        CloseHandle(token);
        ACCESS_ALLOWED_ACE* ace = nullptr;
        CHECK(acl && acl->AceCount == 1 && GetAce(acl, 0, reinterpret_cast<void**>(&ace)) &&
                  EqualSid(&ace->SidStart, reinterpret_cast<TOKEN_USER*>(me)->User.Sid),
              "one entry, this user's (%d)", acl ? acl->AceCount : -1);
        LocalFree(sd);
      } else {
        CHECK(false, "the pipe's rights can't be read");
      }
      if (own != INVALID_HANDLE_VALUE) CloseHandle(own);
    }
  }
}
#endif

static void TestSocketFiles(const fs::path& dir) {
  const Address a{Address::Kind::kSocket, (dir / "left.sock").string()};
  fs::create_directories(dir);
  fs::permissions(dir, fs::perms::owner_all);
  std::FILE* f = std::fopen(a.name.c_str(), "wb");   // (what a crash leaves: a name nobody listens on)
  std::fclose(f);
  std::string err;
  auto l = local::Listen(a, {}, &err);
  CHECK(l && local::Connect(a, 1000), "a file left by a crash is replaced: %s", err.c_str());
  l.reset();
  std::error_code ec;
  CHECK(!fs::exists(fs::symlink_status(dir / "left.sock", ec)), "the socket's file goes with its listener");
  CHECK(!local::Listen({Address::Kind::kSocket, (dir / std::string(150, 'x')).string()}, {}, &err) &&
            err.find("HOD_IPC_DIR") != std::string::npos,
        "a path too long for the system says so: %s", err.c_str());
#if !defined(_WIN32)
  const fs::path open = dir / "open";
  mkdir(open.c_str(), 0700);
  chmod(open.c_str(), 0755);
  CHECK(!local::Listen({Address::Kind::kSocket, (open / "a.sock").string()}, {}, &err), "a folder open to others");
#endif
}

static void TestAddress(const fs::path& dir) {
  SetEnv("HOD_IPC", "");
  SetEnv("HOD_IPC_DIR", "");
#if defined(_WIN32)
  Address p = local::AddressOf("openhod-api", 3);
  CHECK(p.kind == Address::Kind::kPipe && p.name == "\\\\.\\pipe\\openhod-api-3", "Windows: pipes by default");
  CHECK(local::AddressOf("hodfork", 0).name == "\\\\.\\pipe\\hodfork-1", "an instance below 1 is 1");
  SetEnv("HOD_IPC", "socket");
  p = local::AddressOf("hodfork", 2);
  CHECK(p.kind == Address::Kind::kSocket && p.name.ends_with("\\openhod\\hodfork-2.sock"), "HOD_IPC=socket: %s",
        p.name.c_str());
#else
  const Address p = local::AddressOf("hodfork", 2);
  CHECK(p.kind == Address::Kind::kSocket && p.name.find("hodfork-2") != std::string::npos, "a socket: %s",
        p.name.c_str());
#if defined(__ANDROID__)
  CHECK(p.name == "@hodfork-2", "Android: an abstract name");
  TestStream({Address::Kind::kSocket, "@openhod-test-" + std::to_string(ProcessId())});
#endif
#endif
  SetEnv("HOD_IPC_DIR", dir.string());
  CHECK(local::AddressOf("openhod-api", 1).name == (dir / "openhod-api-1.sock").string(), "HOD_IPC_DIR");
  SetEnv("HOD_IPC", "");
  SetEnv("HOD_IPC_DIR", "");
}

#if !defined(_WIN32)
static void TestInheritedPipe() {   // (Windows: test_api_pipe.cpp)
  std::string out, err;
  int p[2];
  CHECK(pipe(p) == 0 && write(p[1], "abc", 3) == 3, "pipe");
  CHECK(!local::ReadInheritedPipe(std::to_string(p[0]), 100, 100, &out, &err), "an end never closed: refused");
  close(p[1]);
  CHECK(pipe(p) == 0 && write(p[1], "abc", 3) == 3, "pipe 2");
  close(p[1]);
  CHECK(local::ReadInheritedPipe(std::to_string(p[0]), 3, 1000, &out, &err) && out == "abc", "read: %s", err.c_str());
  CHECK(fcntl(p[0], F_GETFD) < 0, "closed after the read");
  CHECK(pipe(p) == 0 && write(p[1], "abcd", 4) == 4, "pipe 3");
  close(p[1]);
  CHECK(!local::ReadInheritedPipe(std::to_string(p[0]), 3, 1000, &out, &err), "too long: refused");
}
#endif

// By hand, for the check of the client's user: `--serve NAME [shell]` answers each client it accepts with "served"
// for 10 s and prints who it refused; `--ask NAME` connects and prints what it gets.
static int Other(const std::string& what, const std::string& name, bool shell) {
  const Address a{Address::Kind::kSocket, name};
  if (what == "--ask") {
    auto c = local::Connect(a, 3000);
    const std::string got = c ? ReadAll(*c, 6, 3000) : "no server";
    std::printf("asked: '%s'\n", got.c_str());
    return got == "served" ? 0 : 1;
  }
  local::ListenOptions o;
  o.debug_shell = shell;
  o.log = [](const char* line) { std::printf("%s\n", line); };
  std::string err;
  local::Signal stop(true);
  auto l = local::Listen(a, o, &err);
  if (!l) {
    std::printf("%s\n", err.c_str());
    return 1;
  }
  std::thread t([&] {
    std::this_thread::sleep_for(std::chrono::seconds(10));
    stop.Set();
  });
  while (!stop.WaitMs(0))
    if (auto s = l->Accept(stop)) s->WriteAll("served", 1000);
  t.join();
  return 0;
}

int main(int argc, char** argv) {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  if (argc > 2 && argv[1][0] == '-') return Other(argv[1], argv[2], argc > 3);
  // (argv[1]: a folder to work in; the temp folder otherwise)
  const fs::path dir = (argc > 1 ? fs::path(argv[1]) : fs::temp_directory_path()) / ("ohls-" + std::to_string(ProcessId()));
#if defined(_WIN32)
  std::printf("named pipe\n");
  TestStream({Address::Kind::kPipe, "\\\\.\\pipe\\openhod-test-" + std::to_string(ProcessId())});
  TestPipeRights();
#else
  TestInheritedPipe();
#endif
  std::printf("Unix-domain socket\n");
  TestStream({Address::Kind::kSocket, (dir / "s" / "t.sock").string()});
  TestSocketFiles(dir / "f");
  TestAddress(dir / "a");
  std::error_code ec;
  fs::remove_all(dir, ec);
  std::printf("test_localstream: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
