// openhod: byte streams between programs of one user on one machine: the game API's pipe (src/hod/api/api_pipe.cpp) and
// the Mod Loader's control channel (src/online/game/pipe.cpp) serve their lines over these (HoD Tools
// docs/research/PLATFORMS_PLAN.md §2 G5). Two kinds, the same behaviour for the server on top:
//   pipe    a Windows named pipe, \\.\pipe\<service>-<instance>: the default on Windows. The first instance owns the
//           name (FILE_FLAG_FIRST_PIPE_INSTANCE); other PCs are refused (PIPE_REJECT_REMOTE_CLIENTS), and the pipe's
//           rights are this user's alone: nobody else can open it, not even to read (T-api-pipe-rights).
//   socket  a Unix-domain stream socket, <folder>/<service>-<instance>.sock: every other system, and Windows with
//           HOD_IPC=socket. Folder: HOD_IPC_DIR, else $XDG_RUNTIME_DIR/openhod, $TMPDIR/openhod-<uid>,
//           /tmp/openhod-<uid>; on Windows %TEMP%\openhod. A lock file beside it, held while serving, owns the name, so
//           a socket file left by a crash is replaced and a running game's never is. Android: the abstract socket
//           @<service>-<instance> (adb forward localabstract:...), which needs no file.
// Only the same user is served: a pipe's rights say so; each socket client's user is asked from the system before a byte
// is read from it, and the folder belongs to that user alone (mode 0700).
//
// One thread owns a Stream and calls its functions; only Signal may be used from others. No Windows header here.
#pragma once

#include <cstddef>
#include <memory>
#include <string>
#include <string_view>

namespace hod::platform::local {

struct Address {
  enum class Kind { kPipe, kSocket };
  Kind kind = Kind::kPipe;
  std::string name;  // UTF-8: the pipe's path, the socket's path, or '@' and an abstract socket's name (Linux, Android)
};

// Where this start serves `service` ("openhod-api", "hodfork") for an instance (below 1: 1): see the top.
Address AddressOf(std::string_view service, int instance);

// An event other threads set and one thread waits for. Manual: stays set until Reset; otherwise a Wait takes it.
class Signal {
 public:
  explicit Signal(bool manual);
  ~Signal();
  Signal(const Signal&) = delete;
  Signal& operator=(const Signal&) = delete;
  bool ok() const;
  void Set();
  void Reset();
  bool WaitMs(int ms);  // true when it was set within ms

  struct Impl;
  Impl* impl() const { return impl_.get(); }

 private:
  std::unique_ptr<Impl> impl_;
};

enum class Io { kDone, kPending, kGone };

class Stream {
 public:
  virtual ~Stream() = default;  // closes; what was written before can still be read by the client (but see `single`)

  // Appends bytes that have arrived. kDone: there were some; kPending: none now; kGone: the client closed.
  virtual Io Read(std::string* out) = 0;
  // Starts writing all of data; only when no write is under way (PollWrite() == kDone). false: the client is gone.
  virtual bool Write(std::string data) = 0;
  // Moves the write on. kDone: none under way; kGone: it failed.
  virtual Io PollWrite() = 0;
  // Waits for the write to end: gives up (and drops its rest) after ms, also when a slow client still reads.
  virtual bool FinishWrite(int ms) = 0;
  // Returns when bytes may have arrived, the write may have moved, stop or wake is set, or after ms.
  virtual void Wait(Signal& stop, Signal& wake, int ms) = 0;

  // data in pieces, each within ms (a client that keeps reading gets any length; one that stopped fails).
  bool WriteAll(std::string_view data, int ms);
};

struct ListenOptions {
  // One client at a time on one pipe instance: a second client finds the pipe busy (a socket's waits its turn), and a
  // client that goes loses what it has not read. false: any number at once.
  bool single = false;
  // Android: also serve the debug shell's user (adb forward connects as it). Only for a start whose tokens came through
  // run-as, which the system allows on debuggable builds only.
  bool debug_shell = false;
  void (*log)(const char* line) = nullptr;  // a refused client
};

class Listener {
 public:
  virtual ~Listener() = default;  // the name is free again; streams it accepted live on (not with `single`)
  // The next client; blocks. nullptr: stop is set, or an accept failed (it has waited a moment: call again).
  virtual std::unique_ptr<Stream> Accept(Signal& stop) = 0;
};

// Takes the name. nullptr + error: another process has it, or it can't be made.
std::unique_ptr<Listener> Listen(const Address& address, const ListenOptions& options, std::string* error);

// The client's end (the offline tests; tools have their own in HoD Tools' tools/hodlib/openhodapi.py). Tries until the
// name answers or ms have passed; nullptr then.
std::unique_ptr<Stream> Connect(const Address& address, int ms);

// The whole text a starter left on an inherited anonymous pipe, whose handle (elsewhere: file descriptor) number is
// number_text (decimal or 0x hex); the pipe is closed after. false + error: not a number or not a pipe (left open: it
// may be another of the process's), not written and closed within ms, or longer than max_bytes.
bool ReadInheritedPipe(const std::string& number_text, size_t max_bytes, int ms, std::string* out, std::string* error);

// The whole text of a file only this user can have written, which is deleted: the way in for a phone's debug build,
// whose starter cannot hand it a pipe (`adb ... run-as <package>` writes it into the app's own folder). false + error:
// missing, longer than max_bytes, not deleted, or (off Windows) not this user's own file with mode 0600.
bool TakePrivateFile(const std::string& path, size_t max_bytes, std::string* out, std::string* error);

}  // namespace hod::platform::local
