// openhod: byte streams between programs of one user on one machine (localstream.h).
#include "localstream.h"

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <thread>
#include <vector>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>
#include <afunix.h>
#include <windows.h>
#pragma comment(lib, "ws2_32.lib")
#pragma comment(lib, "advapi32.lib")
#else
#include <fcntl.h>
#include <poll.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>
#endif

#include "platform.h"

namespace hod::platform::local {
namespace {

constexpr size_t kPiece = 64 * 1024;   // one read or write call's share; longer data takes more calls
constexpr int kRetryMs = 100;          // after a failed accept

using Clock = std::chrono::steady_clock;

int LeftMs(Clock::time_point until) {
  const auto left = std::chrono::duration_cast<std::chrono::milliseconds>(until - Clock::now()).count();
  return left > 0 ? static_cast<int>(left) : 0;
}

std::string PathText(const std::filesystem::path& p) {
  const std::u8string s = p.u8string();
  return std::string(s.begin(), s.end());
}

// The folder the sockets are in.
std::filesystem::path SocketFolder() {
  if (const std::string dir = Env("HOD_IPC_DIR"); !dir.empty()) return Utf8Path(dir);
#if defined(_WIN32)
  std::string temp = Env("TEMP");
  if (temp.empty()) temp = Env("TMP");
  return Utf8Path(temp) / "openhod";
#else
  if (const std::string run = Env("XDG_RUNTIME_DIR"); !run.empty()) return Utf8Path(run) / "openhod";
  std::string temp = Env("TMPDIR");
  if (temp.empty()) temp = "/tmp";
  return Utf8Path(temp) / ("openhod-" + std::to_string(geteuid()));
#endif
}

}  // namespace

Address AddressOf(std::string_view service, int instance) {
  const std::string name = std::string(service) + "-" + std::to_string(instance < 1 ? 1 : instance);
  Address a;
#if defined(_WIN32)
  if (Env("HOD_IPC") != "socket") {
    a.kind = Address::Kind::kPipe;
    a.name = "\\\\.\\pipe\\" + name;
    return a;
  }
#endif
  a.kind = Address::Kind::kSocket;
#if defined(__ANDROID__)
  if (Env("HOD_IPC_DIR").empty()) {
    a.name = "@" + name;
    return a;
  }
#endif
  a.name = PathText(SocketFolder() / (name + ".sock"));
  return a;
}

bool Stream::WriteAll(std::string_view data, int ms) {
  for (size_t at = 0; at < data.size(); at += kPiece)
    if (!Write(std::string(data.substr(at, kPiece))) || !FinishWrite(ms)) return false;
  return true;
}

// ---- Signal

#if defined(_WIN32)

struct Signal::Impl {
  HANDLE h = nullptr;
};
Signal::Signal(bool manual) : impl_(new Impl) { impl_->h = CreateEventW(nullptr, manual, FALSE, nullptr); }
Signal::~Signal() {
  if (impl_->h) CloseHandle(impl_->h);
}
bool Signal::ok() const { return impl_->h != nullptr; }
void Signal::Set() { SetEvent(impl_->h); }
void Signal::Reset() { ResetEvent(impl_->h); }
bool Signal::WaitMs(int ms) { return WaitForSingleObject(impl_->h, static_cast<DWORD>(ms)) == WAIT_OBJECT_0; }

#else

namespace {
bool Unblocked(int fd) {
  const int flags = fcntl(fd, F_GETFL);
  return flags >= 0 && fcntl(fd, F_SETFL, flags | O_NONBLOCK) == 0 && fcntl(fd, F_SETFD, FD_CLOEXEC) == 0;
}
// poll() that a signal handler doesn't end early.
int Poll(pollfd* fds, nfds_t n, int ms) {
  const auto until = Clock::now() + std::chrono::milliseconds(ms);
  for (;;) {
    const int r = poll(fds, n, ms < 0 ? -1 : LeftMs(until));
    if (r >= 0 || errno != EINTR) return r;
  }
}
}  // namespace

struct Signal::Impl {   // (a pipe holding a byte while set: poll() takes it beside a socket on every system)
  int fd[2] = {-1, -1};
  bool manual = false;
  void Drain() {
    char b[64];
    while (read(fd[0], b, sizeof b) > 0) {
    }
  }
};
Signal::Signal(bool manual) : impl_(new Impl) {
  impl_->manual = manual;
  if (pipe(impl_->fd) != 0) {
    impl_->fd[0] = impl_->fd[1] = -1;
  } else if (!Unblocked(impl_->fd[0]) || !Unblocked(impl_->fd[1])) {
    for (int& fd : impl_->fd) {
      close(fd);
      fd = -1;
    }
  }
}
Signal::~Signal() {
  for (const int fd : impl_->fd)
    if (fd >= 0) close(fd);
}
bool Signal::ok() const { return impl_->fd[0] >= 0; }
void Signal::Set() {
  const char b = 1;   // (a full pipe is set already)
  while (write(impl_->fd[1], &b, 1) < 0 && errno == EINTR) {
  }
}
void Signal::Reset() { impl_->Drain(); }
bool Signal::WaitMs(int ms) {
  pollfd p{impl_->fd[0], POLLIN, 0};
  if (Poll(&p, 1, ms) <= 0) return false;
  if (!impl_->manual) impl_->Drain();
  return true;
}

#endif

// ---- the Windows named pipe

#if defined(_WIN32)
namespace {

std::wstring Wide(const std::string& s) { return Utf8Path(s).wstring(); }

// The user a process runs as (its SID); empty when the system doesn't say.
std::vector<uint8_t> UserOf(HANDLE process) {
  std::vector<uint8_t> sid;
  HANDLE token = nullptr;
  if (!OpenProcessToken(process, TOKEN_QUERY, &token)) return sid;
  DWORD n = 0;
  GetTokenInformation(token, TokenUser, nullptr, 0, &n);
  std::vector<uint8_t> info(n);
  if (n && GetTokenInformation(token, TokenUser, info.data(), n, &n)) {
    const PSID user = reinterpret_cast<const TOKEN_USER*>(info.data())->User.Sid;
    sid.resize(GetLengthSid(user));
    if (!CopySid(static_cast<DWORD>(sid.size()), sid.data(), user)) sid.clear();
  }
  CloseHandle(token);
  return sid;
}

// The rights of a new pipe: this user's alone, whatever program. (Windows' default lets every user of the PC open it for
// reading, which takes the one place of a `single` pipe)
class OwnRights {
 public:
  OwnRights() : user_(UserOf(GetCurrentProcess())) {
    if (user_.empty()) return;
    acl_.resize(sizeof(ACL) + sizeof(ACCESS_ALLOWED_ACE) + user_.size());
    ACL* const acl = reinterpret_cast<ACL*>(acl_.data());
    ok_ = InitializeAcl(acl, static_cast<DWORD>(acl_.size()), ACL_REVISION) &&
          AddAccessAllowedAce(acl, ACL_REVISION, GENERIC_ALL, user_.data()) &&
          InitializeSecurityDescriptor(&rights_, SECURITY_DESCRIPTOR_REVISION) &&
          SetSecurityDescriptorDacl(&rights_, TRUE, acl, FALSE) &&
          SetSecurityDescriptorControl(&rights_, SE_DACL_PROTECTED, SE_DACL_PROTECTED);
    attributes_ = {sizeof attributes_, &rights_, FALSE};
  }
  OwnRights(const OwnRights&) = delete;
  OwnRights& operator=(const OwnRights&) = delete;
  SECURITY_ATTRIBUTES* get() { return ok_ ? &attributes_ : nullptr; }

 private:
  std::vector<uint8_t> user_;
  std::vector<uint8_t> acl_;
  SECURITY_DESCRIPTOR rights_{};
  SECURITY_ATTRIBUTES attributes_{};
  bool ok_ = false;
};

class PipeStream final : public Stream {
 public:
  // owned: closing the stream closes the handle; else it only disconnects the client (the listener's one instance).
  PipeStream(HANDLE h, bool owned) : h_(h), owned_(owned), buf_(kPiece) {
    r_.hEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    w_.hEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    gone_ = !r_.hEvent || !w_.hEvent;
  }
  ~PipeStream() override {
    if (reading_ || writing_) {
      CancelIoEx(h_, nullptr);
      DWORD n = 0;
      if (reading_) GetOverlappedResult(h_, &r_, &n, TRUE);
      if (writing_) GetOverlappedResult(h_, &w_, &n, TRUE);
    }
    SecureZeroMemory(buf_.data(), buf_.size());   // (a hello's token)
    if (r_.hEvent) CloseHandle(r_.hEvent);
    if (w_.hEvent) CloseHandle(w_.hEvent);
    // (no FlushFileBuffers: it waits until the client has read everything, forever for a stuck one. An owned handle is
    // closed without DisconnectNamedPipe, which drops what the client has not read yet, such as a refusal)
    if (owned_)
      CloseHandle(h_);
    else
      DisconnectNamedPipe(h_);
  }

  Io Read(std::string* out) override {
    if (!Arm()) return Io::kGone;
    if (!HasOverlappedIoCompleted(&r_)) return Io::kPending;
    reading_ = false;
    DWORD got = 0;
    if (!GetOverlappedResult(h_, &r_, &got, FALSE) || got == 0) {
      gone_ = true;
      return Io::kGone;
    }
    out->append(buf_.data(), got);
    return Io::kDone;
  }

  bool Write(std::string data) override {
    if (gone_) return false;
    if (data.empty()) return true;
    out_ = std::move(data);
    ResetEvent(w_.hEvent);
    if (!WriteFile(h_, out_.data(), static_cast<DWORD>(out_.size()), nullptr, &w_) &&
        GetLastError() != ERROR_IO_PENDING) {
      gone_ = true;
      return false;
    }
    writing_ = true;
    return true;
  }

  Io PollWrite() override {
    if (!writing_) return gone_ ? Io::kGone : Io::kDone;
    if (!HasOverlappedIoCompleted(&w_)) return Io::kPending;
    return EndWrite(FALSE);
  }

  bool FinishWrite(int ms) override {
    if (!writing_) return !gone_;
    if (WaitForSingleObject(w_.hEvent, static_cast<DWORD>(ms)) != WAIT_OBJECT_0) CancelIoEx(h_, &w_);
    return EndWrite(TRUE) == Io::kDone;
  }

  void Wait(Signal& stop, Signal& wake, int ms) override {
    if (!Arm()) return;
    HANDLE waits[4] = {stop.impl()->h, r_.hEvent, wake.impl()->h, w_.hEvent};
    WaitForMultipleObjects(writing_ ? 4 : 3, waits, FALSE, static_cast<DWORD>(ms));
  }

 private:
  // A read is under way (or done and not taken yet).
  bool Arm() {
    if (gone_) return false;
    if (reading_) return true;
    ResetEvent(r_.hEvent);
    if (!ReadFile(h_, buf_.data(), static_cast<DWORD>(buf_.size()), nullptr, &r_) &&
        GetLastError() != ERROR_IO_PENDING) {
      gone_ = true;
      return false;
    }
    reading_ = true;
    return true;
  }
  Io EndWrite(BOOL wait) {
    writing_ = false;
    DWORD n = 0;
    if (GetOverlappedResult(h_, &w_, &n, wait) && n == out_.size()) return Io::kDone;
    gone_ = true;
    return Io::kGone;
  }

  HANDLE h_;
  const bool owned_;
  std::vector<char> buf_;
  std::string out_;
  OVERLAPPED r_{}, w_{};
  bool reading_ = false, writing_ = false, gone_ = false;
};

class PipeListener final : public Listener {
 public:
  PipeListener(std::wstring name, bool single) : name_(std::move(name)), single_(single) {
    c_.hEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
  }
  ~PipeListener() override {
    if (h_ != INVALID_HANDLE_VALUE) {
      DisconnectNamedPipe(h_);
      CloseHandle(h_);
    }
    if (c_.hEvent) CloseHandle(c_.hEvent);
  }
  bool Open(std::string* error) {
    if (!rights_.get()) {
      if (error) *error = "cannot make the pipe: this user's rights can't be read";
      return false;
    }
    h_ = c_.hEvent ? Make(true) : INVALID_HANDLE_VALUE;
    if (h_ != INVALID_HANDLE_VALUE) return true;
    if (error) *error = "cannot make the pipe (error " + std::to_string(GetLastError()) + ")";
    return false;
  }

  std::unique_ptr<Stream> Accept(Signal& stop) override {
    if (h_ == INVALID_HANDLE_VALUE && (h_ = Make(false)) == INVALID_HANDLE_VALUE) {
      stop.WaitMs(kRetryMs);
      return nullptr;
    }
    ResetEvent(c_.hEvent);
    bool connected = ConnectNamedPipe(h_, &c_) != FALSE;
    if (!connected) {
      const DWORD e = GetLastError();
      if (e == ERROR_PIPE_CONNECTED) {
        connected = true;
      } else if (e == ERROR_IO_PENDING) {
        HANDLE waits[2] = {stop.impl()->h, c_.hEvent};
        DWORD unused = 0;
        if (WaitForMultipleObjects(2, waits, FALSE, INFINITE) == WAIT_OBJECT_0) {
          CancelIoEx(h_, &c_);
          GetOverlappedResult(h_, &c_, &unused, TRUE);
          return nullptr;
        }
        connected = GetOverlappedResult(h_, &c_, &unused, FALSE) != FALSE;
      }
    }
    if (!connected) {   // (don't spin)
      DisconnectNamedPipe(h_);
      stop.WaitMs(kRetryMs);
      return nullptr;
    }
    const HANDLE h = h_;
    if (!single_) h_ = Make(false);   // (at once: the name stays ours when this client goes; a failure is tried again)
    return std::make_unique<PipeStream>(h, !single_);
  }

 private:
  HANDLE Make(bool first) {
    return CreateNamedPipeW(name_.c_str(),
                            PIPE_ACCESS_DUPLEX | FILE_FLAG_OVERLAPPED | (first ? FILE_FLAG_FIRST_PIPE_INSTANCE : 0),
                            PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT | PIPE_REJECT_REMOTE_CLIENTS,
                            single_ ? 1 : PIPE_UNLIMITED_INSTANCES, static_cast<DWORD>(kPiece),
                            static_cast<DWORD>(kPiece), 0, rights_.get());
  }
  const std::wstring name_;
  const bool single_;
  OwnRights rights_;
  HANDLE h_ = INVALID_HANDLE_VALUE;   // the instance that waits for the next client
  OVERLAPPED c_{};
};

}  // namespace
#endif

// ---- the Unix-domain socket

namespace {

#if defined(_WIN32)
using Sock = SOCKET;
using socklen_t = int;
constexpr Sock kNoSock = INVALID_SOCKET;
int SockError() { return WSAGetLastError(); }
bool WouldBlock(int e) { return e == WSAEWOULDBLOCK; }
void CloseSock(Sock s) { closesocket(s); }
constexpr int kSendFlags = 0;
constexpr int kShutWrite = SD_SEND;
bool SocketsReady() {
  static const bool ok = [] {
    WSADATA d;
    return WSAStartup(MAKEWORD(2, 2), &d) == 0;
  }();
  return ok;
}
bool SockSetup(Sock s) {
  u_long on = 1;
  return ioctlsocket(s, FIONBIO, &on) == 0 &&
         SetHandleInformation(reinterpret_cast<HANDLE>(s), HANDLE_FLAG_INHERIT, 0);
}
bool Writable(Sock s, int ms) {
  WSAPOLLFD p{s, POLLWRNORM, 0};
  return WSAPoll(&p, 1, ms) > 0;
}
#else
using Sock = int;
constexpr Sock kNoSock = -1;
int SockError() { return errno; }
bool WouldBlock(int e) { return e == EAGAIN || e == EWOULDBLOCK || e == EINTR; }
void CloseSock(Sock s) { close(s); }
#if defined(MSG_NOSIGNAL)
constexpr int kSendFlags = MSG_NOSIGNAL;   // (a client that went must not end the game with SIGPIPE)
#else
constexpr int kSendFlags = 0;
#endif
constexpr int kShutWrite = SHUT_WR;
bool SocketsReady() { return true; }
bool SockSetup(Sock s) {
#if defined(SO_NOSIGPIPE)
  const int on = 1;
  setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
#endif
  return Unblocked(s);
}
bool Writable(Sock s, int ms) {
  pollfd p{s, POLLOUT, 0};
  return Poll(&p, 1, ms) > 0;
}
#endif

class SocketStream final : public Stream {
 public:
  explicit SocketStream(Sock s) : s_(s), buf_(kPiece) {
#if defined(_WIN32)
    ev_ = WSACreateEvent();
    gone_ = ev_ == WSA_INVALID_EVENT || WSAEventSelect(s_, ev_, FD_READ | FD_WRITE | FD_CLOSE) != 0;
#endif
  }
  ~SocketStream() override {
    // The client still reads what was sent, then sees the end. (What it sent and nobody read is taken first: closing a
    // socket with bytes waiting can reset the connection and lose the refusal line)
    shutdown(s_, kShutWrite);
    std::string rest;
    for (size_t taken = 0; taken < kPiece * 16 && !gone_ && Read(&rest) == Io::kDone; rest.clear()) taken += rest.size();
    volatile char* p = buf_.data();
    for (size_t i = 0; i < buf_.size(); i++) p[i] = 0;   // (a hello's token)
    CloseSock(s_);
#if defined(_WIN32)
    if (ev_ != WSA_INVALID_EVENT) WSACloseEvent(ev_);
#endif
  }

  Io Read(std::string* out) override {
    more_ = false;
    if (gone_) return Io::kGone;
    const auto n = recv(s_, buf_.data(), static_cast<int>(buf_.size()), 0);
    if (n > 0) {
      out->append(buf_.data(), static_cast<size_t>(n));
      more_ = true;   // (there may be more: the next Wait doesn't wait)
      return Io::kDone;
    }
    if (n < 0 && WouldBlock(SockError())) return Io::kPending;
    gone_ = true;
    return Io::kGone;
  }

  bool Write(std::string data) override {
    if (gone_) return false;
    out_ = std::move(data);
    at_ = 0;
    return PollWrite() != Io::kGone;
  }

  Io PollWrite() override {
    if (gone_) return Io::kGone;
    while (at_ < out_.size()) {
      const auto n = send(s_, out_.data() + at_, static_cast<int>(std::min(out_.size() - at_, kPiece)), kSendFlags);
      if (n < 0) {
        if (WouldBlock(SockError())) return Io::kPending;
        gone_ = true;
        return Io::kGone;
      }
      at_ += static_cast<size_t>(n);
    }
    out_.clear();
    at_ = 0;
    return Io::kDone;
  }

  bool FinishWrite(int ms) override {
    const auto until = Clock::now() + std::chrono::milliseconds(ms);
    for (;;) {
      const Io io = PollWrite();
      if (io != Io::kPending) return io == Io::kDone;
      if (Clock::now() >= until || !Writable(s_, LeftMs(until))) {
        gone_ = true;   // (half a line went out: nothing may follow it)
        return false;
      }
    }
  }

  void Wait(Signal& stop, Signal& wake, int ms) override {
    if (more_ || gone_) return;
#if defined(_WIN32)
    // (the system sets ev_ again when bytes come after a recv that found none, or room after a send that found none)
    HANDLE waits[3] = {stop.impl()->h, ev_, wake.impl()->h};
    if (WaitForMultipleObjects(3, waits, FALSE, static_cast<DWORD>(ms)) == WAIT_OBJECT_0 + 1) {
      WSANETWORKEVENTS unused;
      WSAEnumNetworkEvents(s_, ev_, &unused);   // (resets ev_ and what the system recorded, together)
    }
#else
    const short want = static_cast<short>(POLLIN | (at_ < out_.size() ? POLLOUT : 0));
    pollfd p[3] = {{stop.impl()->fd[0], POLLIN, 0}, {s_, want, 0}, {wake.impl()->fd[0], POLLIN, 0}};
    if (Poll(p, 3, ms) > 0 && p[2].revents) wake.impl()->Drain();
#endif
  }

 private:
  const Sock s_;
  std::vector<char> buf_;
  std::string out_;
  size_t at_ = 0;
  bool more_ = false, gone_ = false;
#if defined(_WIN32)
  WSAEVENT ev_ = WSA_INVALID_EVENT;
#endif
};

// The socket address of a name. false + error: the system's address holds fewer bytes (108, 104 on Apple).
bool MakeSockAddr(const std::string& name, sockaddr_un* a, socklen_t* size, std::string* error) {
  std::memset(a, 0, sizeof *a);
  a->sun_family = AF_UNIX;
  const bool abstract = !name.empty() && name[0] == '@';
#if !defined(__linux__)
  if (abstract) {
    if (error) *error = "this system has no abstract sockets";
    return false;
  }
#endif
  if (name.empty() || name.size() >= sizeof a->sun_path) {
    if (error)
      *error = "the socket's path has " + std::to_string(name.size()) + " bytes and the system takes at most " +
               std::to_string(sizeof a->sun_path - 1) + ": set HOD_IPC_DIR to a shorter folder (" + name + ")";
    return false;
  }
  std::memcpy(a->sun_path, name.data(), name.size());
  if (abstract) a->sun_path[0] = '\0';
  *size = static_cast<socklen_t>(offsetof(sockaddr_un, sun_path) + name.size() + (abstract ? 0 : 1));
  return true;
}

#if defined(_WIN32)

// "" when the client may be served; else why not.
std::string PeerRefused(Sock s, const ListenOptions&) {
  ULONG pid = 0;
  DWORD got = 0;
  if (WSAIoctl(s, SIO_AF_UNIX_GETPEERPID, nullptr, 0, &pid, sizeof pid, &got, nullptr, nullptr) != 0 || !pid)
    return "the system doesn't say who it is (error " + std::to_string(WSAGetLastError()) + ")";
  const HANDLE p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
  const std::vector<uint8_t> theirs = p ? UserOf(p) : std::vector<uint8_t>();
  if (p) CloseHandle(p);
  if (theirs.empty()) return "process " + std::to_string(pid) + "'s user can't be read";
  if (theirs != UserOf(GetCurrentProcess())) return "process " + std::to_string(pid) + " belongs to another user";
  return {};
}

// Holds <path>.lock for this process: one owner of the name at a time, gone with the process however it ends.
class NameLock {
 public:
  ~NameLock() {
    if (h_ != INVALID_HANDLE_VALUE) CloseHandle(h_);
  }
  bool Take(const std::string& path) {
    h_ = CreateFileW(Wide(path + ".lock").c_str(), GENERIC_READ | DELETE, 0, nullptr, OPEN_ALWAYS,
                     FILE_FLAG_DELETE_ON_CLOSE, nullptr);
    return h_ != INVALID_HANDLE_VALUE;
  }

 private:
  HANDLE h_ = INVALID_HANDLE_VALUE;
};

void RemoveFile(const std::string& path) { DeleteFileW(Wide(path).c_str()); }

// (the folder's access rights come from %TEMP%, the user's own; every client's user is checked as well)
bool MakeFolder(const std::filesystem::path& dir, std::string* error) {
  std::error_code ec;
  std::filesystem::create_directories(dir, ec);
  if (std::filesystem::is_directory(dir, ec)) return true;
  if (error) *error = "cannot make the folder " + PathText(dir);
  return false;
}

#else

std::string PeerRefused(Sock s, const ListenOptions& options) {
  uid_t uid = 0;
#if defined(__linux__)
  ucred c{};
  socklen_t n = sizeof c;
  if (getsockopt(s, SOL_SOCKET, SO_PEERCRED, &c, &n) != 0) return "the system doesn't say who it is";
  uid = c.uid;
#else
  gid_t gid = 0;
  if (getpeereid(s, &uid, &gid) != 0) return "the system doesn't say who it is";
#endif
  if (uid == geteuid()) return {};
#if defined(__ANDROID__)
  constexpr uid_t kRoot = 0, kShell = 2000;   // (AID_ROOT, AID_SHELL: who adbd runs as)
  if (options.debug_shell && (uid == kShell || uid == kRoot)) return {};
#else
  (void)options;
#endif
  return "user " + std::to_string(uid) + " is not this game's";
}

class NameLock {
 public:
  ~NameLock() {
    if (fd_ >= 0) close(fd_);
  }
  // (the file stays: removing it would let two processes hold a lock on two files of one name)
  bool Take(const std::string& path) {
    fd_ = open((path + ".lock").c_str(), O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    return fd_ >= 0 && flock(fd_, LOCK_EX | LOCK_NB) == 0;
  }

 private:
  int fd_ = -1;
};

void RemoveFile(const std::string& path) { unlink(path.c_str()); }

// The folder, this user's alone: in a shared /tmp another user could have made it first.
bool MakeFolder(const std::filesystem::path& dir, std::string* error) {
  std::error_code ec;
  std::filesystem::create_directories(dir.parent_path(), ec);
  mkdir(dir.c_str(), 0700);
  struct stat st {};
  if (lstat(dir.c_str(), &st) == 0 && S_ISDIR(st.st_mode) && st.st_uid == geteuid() && (st.st_mode & 077) == 0)
    return true;
  if (error) *error = "the folder " + PathText(dir) + " is not this user's alone (mode 0700)";
  return false;
}

#endif

class SocketListener final : public Listener {
 public:
  SocketListener(std::string name, const ListenOptions& options) : name_(std::move(name)), options_(options) {}
  ~SocketListener() override {
    if (s_ != kNoSock) CloseSock(s_);
    if (bound_ && name_[0] != '@') RemoveFile(name_);
#if defined(_WIN32)
    if (ev_ != WSA_INVALID_EVENT) WSACloseEvent(ev_);
#endif
  }

  bool Open(std::string* error) {
    sockaddr_un a;
    socklen_t size = 0;
    if (!MakeSockAddr(name_, &a, &size, error)) return false;
    if (name_[0] != '@') {   // (an abstract name is the system's: one socket at a time, gone with it)
      if (!MakeFolder(Utf8Path(name_).parent_path(), error)) return false;
      if (!lock_.Take(name_)) {
        if (error) *error = "cannot take the socket's name: another process has it (" + name_ + ")";
        return false;
      }
      RemoveFile(name_);   // (left by a game that ended without closing it: the lock says none runs)
    }
    auto fail = [&](const char* what) {
      if (error) *error = std::string("cannot ") + what + " the socket (error " + std::to_string(SockError()) + ")";
      return false;
    };
    if (!SocketsReady()) return fail("start");
    s_ = socket(AF_UNIX, SOCK_STREAM, 0);
    if (s_ == kNoSock || !SockSetup(s_)) return fail("make");
    if (bind(s_, reinterpret_cast<const sockaddr*>(&a), size) != 0) return fail("bind");
    bound_ = true;
#if !defined(_WIN32)
    if (name_[0] != '@' && chmod(name_.c_str(), 0600) != 0) return fail("protect");
#endif
    if (listen(s_, SOMAXCONN) != 0) return fail("listen on");
#if defined(_WIN32)
    ev_ = WSACreateEvent();
    if (ev_ == WSA_INVALID_EVENT || WSAEventSelect(s_, ev_, FD_ACCEPT) != 0) return fail("wait on");
#endif
    return true;
  }

  std::unique_ptr<Stream> Accept(Signal& stop) override {
    for (;;) {
      const Sock c = accept(s_, nullptr, nullptr);
      if (c == kNoSock) {
        if (!WouldBlock(SockError())) {
          stop.WaitMs(kRetryMs);
          return nullptr;
        }
#if defined(_WIN32)
        HANDLE waits[2] = {stop.impl()->h, ev_};
        if (WaitForMultipleObjects(2, waits, FALSE, INFINITE) == WAIT_OBJECT_0) return nullptr;
        WSANETWORKEVENTS unused;
        WSAEnumNetworkEvents(s_, ev_, &unused);
#else
        pollfd p[2] = {{stop.impl()->fd[0], POLLIN, 0}, {s_, POLLIN, 0}};
        Poll(p, 2, -1);
        if (p[0].revents) return nullptr;
#endif
        continue;
      }
      const std::string refused = PeerRefused(c, options_);
      if (!refused.empty() || !SockSetup(c)) {
        CloseSock(c);
        if (options_.log) options_.log(("a client was refused: " + (refused.empty() ? "no socket" : refused)).c_str());
        if (stop.WaitMs(0)) return nullptr;
        continue;
      }
      return std::make_unique<SocketStream>(c);
    }
  }

 private:
  const std::string name_;
  const ListenOptions options_;
  NameLock lock_;
  Sock s_ = kNoSock;
  bool bound_ = false;
#if defined(_WIN32)
  WSAEVENT ev_ = WSA_INVALID_EVENT;
#endif
};

}  // namespace

std::unique_ptr<Listener> Listen(const Address& address, const ListenOptions& options, std::string* error) {
  if (address.kind == Address::Kind::kPipe) {
#if defined(_WIN32)
    auto l = std::make_unique<PipeListener>(Wide(address.name), options.single);
    if (!l->Open(error)) return nullptr;
    return l;
#else
    if (error) *error = "this system has no named pipes of Windows' kind";
    return nullptr;
#endif
  }
  auto l = std::make_unique<SocketListener>(address.name, options);
  if (!l->Open(error)) return nullptr;
  return l;
}

std::unique_ptr<Stream> Connect(const Address& address, int ms) {
  const auto until = Clock::now() + std::chrono::milliseconds(ms);
  for (;; std::this_thread::sleep_for(std::chrono::milliseconds(5))) {
    if (address.kind == Address::Kind::kPipe) {
#if defined(_WIN32)
      const HANDLE h = CreateFileW(Wide(address.name).c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING,
                                   FILE_FLAG_OVERLAPPED, nullptr);
      if (h != INVALID_HANDLE_VALUE) return std::make_unique<PipeStream>(h, true);
#else
      return nullptr;
#endif
    } else {
      sockaddr_un a;
      socklen_t size = 0;
      if (!SocketsReady() || !MakeSockAddr(address.name, &a, &size, nullptr)) return nullptr;
      const Sock s = socket(AF_UNIX, SOCK_STREAM, 0);
      if (s == kNoSock) return nullptr;
      if (connect(s, reinterpret_cast<const sockaddr*>(&a), size) == 0 && SockSetup(s))
        return std::make_unique<SocketStream>(s);
      CloseSock(s);
    }
    if (Clock::now() >= until) return nullptr;
  }
}

// ---- the token text's ways in

bool ReadInheritedPipe(const std::string& number_text, size_t max_bytes, int ms, std::string* out, std::string* error) {
  auto fail = [&](std::string why) {
    if (error) *error = std::move(why);
    return false;
  };
  if (number_text.empty()) return fail("no token handle");
  char* end = nullptr;
  const unsigned long long n = std::strtoull(number_text.c_str(), &end, 0);
  if (!end || *end || n == 0 || n > 0x7FFFFFFFull) return fail("the token handle is not a number");
  const auto until = Clock::now() + std::chrono::milliseconds(ms);
  std::string text;
  std::vector<char> buf(max_bytes + 1);   // (one more than fits: a longer text shows)
  bool eof = false;
#if defined(_WIN32)
  const HANDLE h = reinterpret_cast<HANDLE>(static_cast<uintptr_t>(n));
  // (only a pipe: a stray number must not make us read, or close, another of the process's handles)
  if (GetFileType(h) != FILE_TYPE_PIPE) return fail("the token handle is not an inherited pipe");
  while (!eof && text.size() <= max_bytes) {
    DWORD avail = 0, got = 0;
    if (!PeekNamedPipe(h, nullptr, 0, nullptr, &avail, nullptr)) {
      eof = GetLastError() == ERROR_BROKEN_PIPE;   // (the starter wrote and closed its end)
      break;
    }
    if (avail) {
      const DWORD want = static_cast<DWORD>(std::min<size_t>(avail, buf.size() - text.size()));
      if (!::ReadFile(h, buf.data(), want, &got, nullptr)) break;
      text.append(buf.data(), got);
    } else if (Clock::now() >= until) {
      break;
    } else {
      Sleep(5);
    }
  }
  CloseHandle(h);   // (read once: the handle goes with it)
#else
  const int fd = static_cast<int>(n);
  struct stat st {};
  if (fstat(fd, &st) != 0 || !S_ISFIFO(st.st_mode)) return fail("the token handle is not an inherited pipe");
  while (text.size() <= max_bytes) {
    pollfd p{fd, POLLIN, 0};
    if (Poll(&p, 1, LeftMs(until)) <= 0) break;
    const ssize_t got = read(fd, buf.data(), buf.size() - text.size());
    if (got <= 0) {
      eof = got == 0;
      break;
    }
    text.append(buf.data(), static_cast<size_t>(got));
  }
  close(fd);
#endif
  volatile char* b = buf.data();
  for (size_t i = 0; i < buf.size(); i++) b[i] = 0;
  const bool fits = text.size() <= max_bytes;
  if (eof && fits) {
    *out = std::move(text);
    return true;
  }
  volatile char* t = text.data();
  for (size_t i = 0; i < text.size(); i++) t[i] = 0;
  return fail(fits ? "the starter did not write and close the token pipe in time" : "the token text is too long");
}

bool TakePrivateFile(const std::string& path, size_t max_bytes, std::string* out, std::string* error) {
  auto fail = [&](const char* why) {
    if (error) *error = why;
    return false;
  };
  const std::filesystem::path p = Utf8Path(path);
#if !defined(_WIN32)
  struct stat st {};
  if (lstat(p.c_str(), &st) != 0) return fail("no token file");
  if (!S_ISREG(st.st_mode) || st.st_uid != geteuid() || (st.st_mode & 077) != 0)
    return fail("the token file is not this user's own with mode 0600");
#endif
  const FileRead r = ReadWholeFile(p, max_bytes, out);
  std::error_code ec;
  const bool deleted = r == FileRead::kMissing || std::filesystem::remove(p, ec);   // (used or not: once only)
  if (r == FileRead::kMissing) return fail("no token file");
  if (r != FileRead::kOk) return fail("the token file can't be read or is too long");
  if (deleted) return true;
  out->clear();
  return fail("the token file can't be deleted");
}

}  // namespace hod::platform::local
