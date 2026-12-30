// OpenHoD online: the WebSocket to the room server where the system has none of its own (socket.h). The protocol is ws_frames.h; the
// encrypted connection under it is the system's, which also checks the server's certificate and name:
//   * Linux: libcurl, loaded when it is needed (every desktop has it). Without it: "unreachable".
//   * Android: Java's SSLSocket, called from here (classes of the system only, so any thread can).
#if !defined(_WIN32)

#include <chrono>
#include <deque>
#include <mutex>
#include <thread>
#include <utility>

#if defined(__ANDROID__)
#include <jni.h>

#include <SDL3/SDL_system.h>
#else
#include <dlfcn.h>
#include <poll.h>
#endif

#include "code.h"
#include "server.h"
#include "socket.h"
#include "ws_frames.h"

namespace online::room {
namespace {

constexpr int kConnectMs = 10000;
constexpr int kStepMs = 50;  // how long one look for something new waits; what we send waits for it, too
constexpr size_t kMaxQueue = 256;

// The bytes under the WebSocket. One thread uses it.
class Stream {
 public:
  virtual ~Stream() = default;
  virtual bool Open(const ws::Address& a) = 0;
  virtual bool Write(std::string_view data) = 0;             // all of it
  virtual int Read(char* out, int size, int wait_ms) = 0;    // 0: nothing yet; -1: over
};

#if !defined(__ANDROID__)

struct Curl {
  using Handle = void*;
  Handle (*init)() = nullptr;
  int (*setopt)(Handle, int, ...) = nullptr;
  int (*perform)(Handle) = nullptr;
  int (*getinfo)(Handle, int, ...) = nullptr;
  int (*send)(Handle, const void*, size_t, size_t*) = nullptr;
  int (*recv)(Handle, void*, size_t, size_t*) = nullptr;
  void (*cleanup)(Handle) = nullptr;
  bool ok = false;

  static const Curl& Get() {
    static const Curl c = [] {
      Curl x;
      void* lib = nullptr;
      for (const char* name : {"libcurl.so.4", "libcurl-gnutls.so.4", "libcurl-nss.so.4"})
        if ((lib = dlopen(name, RTLD_NOW | RTLD_LOCAL))) break;
      if (!lib) return x;
      const auto find = [&](auto* to, const char* name) {
        *to = reinterpret_cast<std::remove_pointer_t<decltype(to)>>(dlsym(lib, name));
        return *to != nullptr;
      };
      int (*global)(long) = nullptr;
      x.ok = find(&global, "curl_global_init") && global(3 /* CURL_GLOBAL_ALL */) == 0 && find(&x.init, "curl_easy_init") &&
             find(&x.setopt, "curl_easy_setopt") && find(&x.perform, "curl_easy_perform") && find(&x.getinfo, "curl_easy_getinfo") &&
             find(&x.send, "curl_easy_send") && find(&x.recv, "curl_easy_recv") && find(&x.cleanup, "curl_easy_cleanup");
      return x;
    }();
    return c;
  }
};

// (from curl.h, which isn't needed for building; the numbers are part of its fixed interface)
constexpr int kCurlUrl = 10002, kCurlConnectOnly = 141, kCurlConnectTimeoutMs = 156, kCurlNoSignal = 99, kCurlHttpVersion = 84, kCurlProxy = 10004;
constexpr int kCurlActiveSocket = 0x500000 + 44, kCurlAgain = 81;

class CurlStream final : public Stream {
 public:
  ~CurlStream() override {
    if (h_) c_.cleanup(h_);
  }
  bool Open(const ws::Address& a) override {
    if (!c_.ok || !(h_ = c_.init())) return false;
    const std::string url = (a.tls ? "https://" : "http://") + a.host + ":" + std::to_string(a.port) + "/";
    c_.setopt(h_, kCurlUrl, url.c_str());
    c_.setopt(h_, kCurlConnectOnly, 1L);
    c_.setopt(h_, kCurlConnectTimeoutMs, static_cast<long>(kConnectMs));
    c_.setopt(h_, kCurlNoSignal, 1L);
    c_.setopt(h_, kCurlHttpVersion, 2L);  // 1.1: a WebSocket begins with it (else the server may be told "HTTP/2")
    if (!a.tls) c_.setopt(h_, kCurlProxy, "");
    // (the check of the certificate and of the name in it is curl's default, and stays)
    return c_.perform(h_) == 0 && c_.getinfo(h_, kCurlActiveSocket, &fd_) == 0 && fd_ >= 0;
  }
  bool Write(std::string_view data) override {
    for (int waits = 0; !data.empty();) {
      size_t n = 0;
      const int rc = c_.send(h_, data.data(), data.size(), &n);
      if (rc == kCurlAgain) {
        if (++waits > kConnectMs / kStepMs) return false;
        pollfd p{fd_, POLLOUT, 0};
        poll(&p, 1, kStepMs);
        continue;
      }
      if (rc != 0) return false;
      data.remove_prefix(n);
    }
    return true;
  }
  int Read(char* out, int size, int wait_ms) override {
    for (int turn = 0; turn < 2; ++turn) {
      size_t n = 0;
      const int rc = c_.recv(h_, out, static_cast<size_t>(size), &n);  // (first: curl may hold decrypted bytes the socket knows nothing of)
      if (rc == 0) return n > 0 ? static_cast<int>(n) : -1;
      if (rc != kCurlAgain) return -1;
      if (turn == 0) {
        pollfd p{fd_, POLLIN, 0};
        if (poll(&p, 1, wait_ms) <= 0) return 0;
      }
    }
    return 0;
  }

 private:
  const Curl& c_ = Curl::Get();
  Curl::Handle h_ = nullptr;
  int fd_ = -1;
};

std::unique_ptr<Stream> NewStream() { return std::make_unique<CurlStream>(); }

#else

JavaVM* Vm() {
  static JavaVM* vm = [] {
    JavaVM* v = nullptr;
    if (auto* env = static_cast<JNIEnv*>(SDL_GetAndroidJNIEnv())) env->GetJavaVM(&v);
    return v;
  }();
  return vm;
}

// In Java:  Socket s = new Socket(); s.connect(new InetSocketAddress(host, port), 10000);
//           SSLSocket t = (SSLSocket) ((SSLSocketFactory) SSLSocketFactory.getDefault()).createSocket(s, host, port, true);
//           SSLParameters p = t.getSSLParameters(); p.setEndpointIdentificationAlgorithm("HTTPS"); t.setSSLParameters(p);
//           t.startHandshake();
// The third line has Java compare the certificate with the server's name, which an SSLSocket alone does not.
class JavaStream final : public Stream {
 public:
  ~JavaStream() override {
    if (!env_) return;
    if (socket_) Call(socket_, "java/net/Socket", "close", "()V");
    for (jobject o : {socket_, in_, out_, static_cast<jobject>(buffer_)}) if (o) env_->DeleteGlobalRef(o);
    env_->ExceptionClear();
    if (attached_) Vm()->DetachCurrentThread();
  }
  bool Open(const ws::Address& a) override {
    if (!Vm()) return false;
    if (Vm()->GetEnv(reinterpret_cast<void**>(&env_), JNI_VERSION_1_6) != JNI_OK) {
      if (Vm()->AttachCurrentThread(&env_, nullptr) != JNI_OK) return env_ = nullptr, false;
      attached_ = true;
    }
    if (env_->PushLocalFrame(32) != 0) return Failed(), false;
    const bool ok = Connect(a);
    env_->PopLocalFrame(nullptr);
    return ok;
  }
  bool Write(std::string_view data) override {
    if (env_->PushLocalFrame(8) != 0) return Failed(), false;
    const auto n = static_cast<jsize>(data.size());
    jbyteArray bytes = env_->NewByteArray(n);
    if (bytes) {
      env_->SetByteArrayRegion(bytes, 0, n, reinterpret_cast<const jbyte*>(data.data()));
      env_->CallVoidMethod(out_, write_, bytes);
    }
    const bool ok = bytes && !Failed();
    env_->PopLocalFrame(nullptr);
    return ok;
  }
  int Read(char* out, int size, int) override {  // (waits kStepMs: setSoTimeout)
    if (size > kBuffer) size = kBuffer;
    const jint n = env_->CallIntMethod(in_, read_, buffer_, 0, static_cast<jint>(size));
    if (jthrowable t = env_->ExceptionOccurred()) {
      env_->ExceptionClear();
      jclass timeout = env_->FindClass("java/net/SocketTimeoutException");
      const bool nothing_yet = timeout && env_->IsInstanceOf(t, timeout);
      env_->ExceptionClear();
      if (timeout) env_->DeleteLocalRef(timeout);
      env_->DeleteLocalRef(t);
      return nothing_yet ? 0 : -1;
    }
    if (n <= 0) return -1;
    env_->GetByteArrayRegion(buffer_, 0, n, reinterpret_cast<jbyte*>(out));
    return n;
  }

 private:
  static constexpr int kBuffer = 16 * 1024;

  bool Failed() {
    if (!env_->ExceptionCheck()) return false;
    env_->ExceptionClear();
    return true;
  }
  jmethodID Method(const char* cls, const char* name, const char* sig) {
    jclass c = env_->FindClass(cls);
    jmethodID m = c ? env_->GetMethodID(c, name, sig) : nullptr;
    return Failed() ? nullptr : m;
  }
  template <class... Args>
  bool Call(jobject o, const char* cls, const char* name, const char* sig, Args... args) {
    jmethodID m = Method(cls, name, sig);
    if (!m) return false;
    env_->CallVoidMethod(o, m, args...);
    return !Failed();
  }
  template <class... Args>
  jobject Object(jobject o, const char* cls, const char* name, const char* sig, Args... args) {
    jmethodID m = Method(cls, name, sig);
    jobject r = m ? env_->CallObjectMethod(o, m, args...) : nullptr;
    return Failed() ? nullptr : r;
  }
  template <class... Args>
  jobject New(const char* cls, const char* sig, Args... args) {
    jmethodID m = Method(cls, "<init>", sig);
    jobject r = m ? env_->NewObject(env_->FindClass(cls), m, args...) : nullptr;
    return Failed() ? nullptr : r;
  }

  bool Connect(const ws::Address& a) {
    jstring host = env_->NewStringUTF(a.host.c_str());
    jobject where = New("java/net/InetSocketAddress", "(Ljava/lang/String;I)V", host, static_cast<jint>(a.port));
    jobject s = New("java/net/Socket", "()V");
    if (!where || !s) return false;
    socket_ = env_->NewGlobalRef(s);
    if (!Call(s, "java/net/Socket", "connect", "(Ljava/net/SocketAddress;I)V", where, static_cast<jint>(kConnectMs))) return false;
    if (a.tls) {
      constexpr char kFactory[] = "javax/net/ssl/SSLSocketFactory", kSocket[] = "javax/net/ssl/SSLSocket", kParameters[] = "javax/net/ssl/SSLParameters";
      if (!Call(s, "java/net/Socket", "setSoTimeout", "(I)V", static_cast<jint>(kConnectMs))) return false;  // (the handshake)
      jclass factory_class = env_->FindClass(kFactory);
      jmethodID get = factory_class ? env_->GetStaticMethodID(factory_class, "getDefault", "()Ljavax/net/SocketFactory;") : nullptr;
      jobject factory = get ? env_->CallStaticObjectMethod(factory_class, get) : nullptr;
      if (Failed() || !factory) return false;
      jobject t = Object(factory, kFactory, "createSocket", "(Ljava/net/Socket;Ljava/lang/String;IZ)Ljava/net/Socket;", s, host, static_cast<jint>(a.port),
                         static_cast<jboolean>(JNI_TRUE));
      if (!t) return false;
      env_->DeleteGlobalRef(socket_);
      socket_ = env_->NewGlobalRef(t);
      jobject p = Object(t, kSocket, "getSSLParameters", "()Ljavax/net/ssl/SSLParameters;");
      if (!p || !Call(p, kParameters, "setEndpointIdentificationAlgorithm", "(Ljava/lang/String;)V", env_->NewStringUTF("HTTPS")) ||
          !Call(t, kSocket, "setSSLParameters", "(Ljavax/net/ssl/SSLParameters;)V", p) || !Call(t, kSocket, "startHandshake", "()V"))
        return false;
      s = t;
    }
    jobject in = Object(s, "java/net/Socket", "getInputStream", "()Ljava/io/InputStream;");
    jobject out = Object(s, "java/net/Socket", "getOutputStream", "()Ljava/io/OutputStream;");
    if (!in || !out || !Call(s, "java/net/Socket", "setSoTimeout", "(I)V", static_cast<jint>(kStepMs)) ||
        !Call(s, "java/net/Socket", "setTcpNoDelay", "(Z)V", static_cast<jboolean>(JNI_TRUE)))
      return false;
    in_ = env_->NewGlobalRef(in);
    out_ = env_->NewGlobalRef(out);
    jbyteArray b = env_->NewByteArray(kBuffer);
    if (Failed() || !b) return false;
    buffer_ = static_cast<jbyteArray>(env_->NewGlobalRef(b));
    read_ = Method("java/io/InputStream", "read", "([BII)I");
    write_ = Method("java/io/OutputStream", "write", "([B)V");
    return read_ && write_;
  }

  JNIEnv* env_ = nullptr;
  bool attached_ = false;
  jobject socket_ = nullptr, in_ = nullptr, out_ = nullptr;
  jbyteArray buffer_ = nullptr;
  jmethodID read_ = nullptr, write_ = nullptr;
};

std::unique_ptr<Stream> NewStream() { return std::make_unique<JavaStream>(); }

#endif

struct State {
  std::mutex mu;
  std::vector<SocketEvent> events;
  std::deque<std::string> out;
  bool stop = false;  // the Socket object is gone: what is queued still goes out
  void Push(SocketEvent e) {
    std::lock_guard lock(mu);
    events.push_back(std::move(e));
  }
  size_t Waiting() {
    std::lock_guard lock(mu);
    return events.size();
  }
  bool Stopped() {
    std::lock_guard lock(mu);
    return stop;
  }
};

// The connection's one thread; it outlives the Socket object, which doesn't wait for it.
void Run(std::shared_ptr<State> s, SocketRequest r) {
  const auto over = [&](std::string why) {
    SocketEvent e;
    e.word = std::move(why);
    s->Push(std::move(e));
  };
  if (!GoodServerAddress(r.server)) return over(word::kUnreachable);
  const auto stream = NewStream();
  if (!stream->Open(ws::Split(r.server)) || s->Stopped() || !stream->Write(ws::Request(r))) return over(word::kUnreachable);

  char buffer[4096];
  std::string head;
  const auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(kConnectMs);
  size_t end;
  while ((end = head.find("\r\n\r\n")) == std::string::npos) {
    const int n = stream->Read(buffer, sizeof buffer, kStepMs);
    if (n < 0 || head.size() > 16 * 1024 || s->Stopped() || std::chrono::steady_clock::now() > until) return over(word::kUnreachable);
    head.append(buffer, static_cast<size_t>(n));
  }
  const std::string rest = head.substr(end + 4);
  SocketEvent answer = ws::Answer(std::string_view(head).substr(0, end + 2));
  const bool open = answer.type == SocketEvent::Type::kOpen;
  s->Push(std::move(answer));
  if (!open) return;

  ws::Reader reader;
  std::string_view more = rest;
  for (;;) {
    std::vector<std::string> texts;
    std::string reply;
    const bool good = reader.Take(more, &texts, &reply);
    for (auto& t : texts) {
      SocketEvent e;
      e.type = SocketEvent::Type::kText;
      e.text = std::move(t);
      s->Push(std::move(e));
    }
    if (!reply.empty()) stream->Write(reply);
    if (!good || s->Waiting() >= kMaxServerWaiting) break;
    std::deque<std::string> out;
    bool stop;
    {
      std::lock_guard lock(s->mu);
      out.swap(s->out);
      stop = s->stop;
    }
    bool sent = true;
    for (const auto& t : out) sent = sent && stream->Write(ws::Frame(ws::kText, t));
    if (stop) {
      stream->Write(ws::Frame(ws::kClose, std::string_view("\x03\xE8", 2)));
      std::this_thread::sleep_for(std::chrono::milliseconds(300));  // (the last words have left by then)
      return;
    }
    const int n = sent ? stream->Read(buffer, sizeof buffer, kStepMs) : -1;
    if (n < 0) break;
    more = std::string_view(buffer, static_cast<size_t>(n));
  }
  over({});  // (it was open)
}

class OwnSocket final : public Socket {
 public:
  explicit OwnSocket(const SocketRequest& r) { std::thread(Run, state_, r).detach(); }
  ~OwnSocket() override {
    std::lock_guard lock(state_->mu);
    state_->stop = true;
  }
  void Send(const std::string& text) override {
    std::lock_guard lock(state_->mu);
    if (state_->out.size() < kMaxQueue) state_->out.push_back(text);
  }
  void Poll(std::vector<SocketEvent>* events) override {
    std::lock_guard lock(state_->mu);
    for (auto& e : state_->events) events->push_back(std::move(e));
    state_->events.clear();
  }

 private:
  std::shared_ptr<State> state_ = std::make_shared<State>();
};

}  // namespace

std::unique_ptr<Socket> OpenSocket(const SocketRequest& request) { return std::make_unique<OwnSocket>(request); }

}  // namespace online::room

#endif
