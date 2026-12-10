// hsrec: record ONE window and ONE process tree's audio to an H.264 + AAC MP4, live, through the tools' ffmpeg.
//
//   hsrec.exe --hwnd N --pid P --out F.mp4 --ffmpeg ffmpeg.exe [--fps 30] [--seconds S] [--venc "ffmpeg args"]
//             [--stats F.json] [--frames-csv F.csv] [--stop-on-stdin]
//   hsrec.exe --synthetic 320x240 ...   no capture: generated frames + a 1 kHz beep each second, a white frame on each
//                                       beep (the offline pipeline and A/V sync test)
//   hsrec.exe --demo-window ...         capture a small window this process opens off-screen (the offline WGC test)
//
// Video: Windows Graphics Capture of the window alone (Direct3D11CaptureFramePool, free-threaded, polled), so a
// covered window records what it draws, never what covers it, and the window is never focused. Only the client area
// is kept. A pacer emits exactly one frame per tick of a fixed clock (t0 + n / fps): the newest captured frame, or a
// copy of the last one when nothing new came ("repeated"). Ticks the pacer reached late (the encoder or the machine
// fell behind) are still written, as copies, and counted "dropped", so the video's length always equals wall time.
// Audio: WASAPI process loopback (VAD\Process_Loopback, the target pid's process tree only; no system mix), 48 kHz
// 16-bit PCM. Each packet is placed by its QPC time on the same clock as the video; gaps (the game silent) become
// silence. Both streams go to ffmpeg through two named pipes; ffmpeg encodes them while the capture runs.
// Stop: --seconds, Ctrl+C / Ctrl+Break, the window closing, or (--stop-on-stdin) a line "q" or EOF on stdin.
// The result is one JSON line on stdout (also written to --stats).
// Nothing is installed; needs Windows 10 2004+ (process loopback, cursor-free capture). Build: hs_record.py build.

#define NOMINMAX
#include <unknwn.h>
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <dwmapi.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <audioclientactivationparams.h>

#include <winrt/base.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Metadata.h>
#include <winrt/Windows.Graphics.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>

#include <atomic>
#include <cmath>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <deque>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <algorithm>
#include <vector>

using std::max;
using std::min;
namespace wgc = winrt::Windows::Graphics::Capture;
namespace wdx = winrt::Windows::Graphics::DirectX;
namespace wd3 = winrt::Windows::Graphics::DirectX::Direct3D11;

static const int RATE = 48000;

// ------------------------------------------------------------------------------------------------- options, state
struct Opt {
    HWND hwnd = nullptr;
    DWORD pid = 0;
    bool pid_self = false;
    int fps = 30;
    double seconds = 0;
    std::wstring out, ffmpeg, venc = L"-c:v libx264 -preset veryfast -crf 23", stats, csv;
    bool stop_on_stdin = false, demo = false;
    int syn_w = 0, syn_h = 0;
} O;

static std::atomic<bool> g_stop{false};
static std::string g_err;                 // first fatal error (guarded by g_err_mx)
static std::mutex g_err_mx;
static HANDLE g_ff = nullptr;             // ffmpeg's process
static LARGE_INTEGER g_qf;
static std::atomic<int64_t> g_t0{0};      // QPC ticks of video tick 0 (0 = not started)
static double g_t0_unix = 0;               // the system clock (Unix s) at video tick 0: hs_clips maps read times to video

static std::string narrow_msg(const winrt::hstring& h) {
    std::wstring w(h.c_str());
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, nullptr, 0, nullptr, nullptr);
    std::string s(n > 0 ? n - 1 : 0, '\0');
    if (n > 1) WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, s.data(), n, nullptr, nullptr);
    return s;
}
static std::string hr_s(const char* what, HRESULT hr);
static bool has_err() { std::lock_guard<std::mutex> l(g_err_mx); return !g_err.empty(); }
static void fail(const std::string& e) {
    std::lock_guard<std::mutex> l(g_err_mx);
    if (g_err.empty()) g_err = e;
    g_stop = true;
}
// C++/WinRT throws winrt::hresult_error (a protected window, a lost device, a window closing mid-call): never let one
// end the process (std::terminate would leave the MP4 without its index); callers turn it into fail() or a skip.
static std::string what_of(std::exception_ptr ep) {
    try { std::rethrow_exception(ep); }
    catch (const winrt::hresult_error& e) { return hr_s(narrow_msg(e.message()).c_str(), e.code()); }
    catch (const std::exception& e) { return e.what(); }
    catch (...) { return "unknown exception"; }
}
static int64_t qpc() { LARGE_INTEGER q; QueryPerformanceCounter(&q); return q.QuadPart; }
static int64_t qpc_to_100ns(int64_t q) { return (q / g_qf.QuadPart) * 10000000 + (q % g_qf.QuadPart) * 10000000 / g_qf.QuadPart; }
static std::string hr_s(const char* what, HRESULT hr) { char b[96]; sprintf_s(b, "%s 0x%08X", what, (unsigned)hr); return b; }
static std::string narrow(const std::wstring& w) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, nullptr, 0, nullptr, nullptr);
    std::string s(n > 0 ? n - 1 : 0, '\0');
    if (n > 1) WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, s.data(), n, nullptr, nullptr);
    return s;
}
static std::string jstr(const std::string& s) {
    std::string r = "\"";
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { r += '\\'; r += (char)c; }
        else if (c < 0x20) { char b[8]; sprintf_s(b, "\\u%04x", c); r += b; }
        else r += (char)c;
    }
    return r + "\"";
}

// ------------------------------------------------------------------------------------- pipes to ffmpeg (overlapped)
struct Pipe {
    HANDLE h = INVALID_HANDLE_VALUE, ev = nullptr;
    std::wstring name;
    bool connected = false;
    bool create(const wchar_t* tag) {
        wchar_t b[128];
        swprintf_s(b, L"\\\\.\\pipe\\hsrec-%lu-%llu-%s", GetCurrentProcessId(), (unsigned long long)qpc(), tag);
        name = b;
        h = CreateNamedPipeW(b, PIPE_ACCESS_OUTBOUND | FILE_FLAG_OVERLAPPED | FILE_FLAG_FIRST_PIPE_INSTANCE,
                             PIPE_TYPE_BYTE | PIPE_WAIT | PIPE_REJECT_REMOTE_CLIENTS, 1, 1 << 20, 0, 0, nullptr);
        ev = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        return h != INVALID_HANDLE_VALUE && ev;
    }
    // waits for ffmpeg's open, or ffmpeg's exit (false)
    bool wait_io(OVERLAPPED& ov, DWORD* got) {
        HANDLE hs[2] = {ev, g_ff};
        DWORD w = WaitForMultipleObjects(2, hs, FALSE, INFINITE);
        if (w != WAIT_OBJECT_0) { CancelIoEx(h, &ov); GetOverlappedResult(h, &ov, got, TRUE); return false; }
        return GetOverlappedResult(h, &ov, got, FALSE) != 0;
    }
    bool connect() {
        OVERLAPPED ov{}; ov.hEvent = ev; ResetEvent(ev);
        DWORD got = 0;
        if (ConnectNamedPipe(h, &ov)) return connected = true;
        DWORD e = GetLastError();
        if (e == ERROR_PIPE_CONNECTED) return connected = true;
        if (e != ERROR_IO_PENDING) return false;
        return connected = wait_io(ov, &got);
    }
    bool write(const void* d, size_t n) {
        const char* p = (const char*)d;
        while (n) {
            DWORD part = (DWORD)(n > (1u << 24) ? (1u << 24) : n), got = 0;
            OVERLAPPED ov{}; ov.hEvent = ev; ResetEvent(ev);
            if (!WriteFile(h, p, part, nullptr, &ov)) {
                if (GetLastError() != ERROR_IO_PENDING) return false;
                if (!wait_io(ov, &got)) return false;
            } else if (!GetOverlappedResult(h, &ov, &got, FALSE)) return false;
            if (!got) return false;
            p += got; n -= got;
        }
        return true;
    }
    void close() {
        if (h != INVALID_HANDLE_VALUE) { if (connected) FlushFileBuffers(h); CloseHandle(h); h = INVALID_HANDLE_VALUE; }
        if (ev) { CloseHandle(ev); ev = nullptr; }
    }
};

// A bounded queue of byte buffers between a producer (capture) and a writer thread (the pipe).
struct Queue {
    std::mutex mx;
    std::condition_variable cv;
    std::deque<std::shared_ptr<const std::vector<uint8_t>>> q;
    size_t bytes = 0, cap_bytes = 0;
    bool closed = false, broken = false;
    // false when the writer is gone (ffmpeg failed): the producer stops
    bool push(std::shared_ptr<const std::vector<uint8_t>> b) {
        std::unique_lock<std::mutex> l(mx);
        cv.wait(l, [&] { return broken || bytes + b->size() <= cap_bytes || q.empty(); });
        if (broken) return false;
        bytes += b->size(); q.push_back(std::move(b));
        cv.notify_all();
        return true;
    }
    std::shared_ptr<const std::vector<uint8_t>> pop() {
        std::unique_lock<std::mutex> l(mx);
        cv.wait(l, [&] { return closed || !q.empty(); });
        if (q.empty()) return nullptr;
        auto b = q.front(); q.pop_front(); bytes -= b->size();
        cv.notify_all();
        return b;
    }
    void close() { std::lock_guard<std::mutex> l(mx); closed = true; cv.notify_all(); }
    void brk() { std::lock_guard<std::mutex> l(mx); broken = true; q.clear(); bytes = 0; cv.notify_all(); }
};

// Each writer closes its own pipe as soon as its stream ends: ffmpeg opens its inputs one after the other and reads
// the video input before it opens the audio one, so a video pipe left open (empty, e.g. a stop before the first
// frame) until the audio writer ended would deadlock both (B-sense-recorder-next-case).
static void writer(Pipe* p, Queue* q, const char* what) {
    if (!p->connect()) { q->brk(); p->close(); fail(std::string("ffmpeg never opened the ") + what + " pipe (see the ffmpeg log)"); return; }
    while (auto b = q->pop()) {
        if (!p->write(b->data(), b->size())) { q->brk(); p->close(); fail(std::string("ffmpeg stopped reading ") + what + " (see the ffmpeg log)"); return; }
    }
    p->close();
}

// ------------------------------------------------------------------------------------------------------- audio
struct ActHandler : winrt::implements<ActHandler, IActivateAudioInterfaceCompletionHandler, ::IAgileObject> {
    HANDLE done = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    HRESULT hr = E_FAIL;
    winrt::com_ptr<IAudioClient> client;
    ~ActHandler() { CloseHandle(done); }
    STDMETHOD(ActivateCompleted)(IActivateAudioInterfaceAsyncOperation* op) override {
        HRESULT act = E_FAIL;
        winrt::com_ptr<IUnknown> unk;
        HRESULT h = op->GetActivateResult(&act, unk.put());
        if (FAILED(h)) hr = h;
        else if (FAILED(act)) hr = act;
        else hr = unk->QueryInterface(IID_PPV_ARGS(client.put()));
        SetEvent(done);
        return S_OK;
    }
};

struct Audio {
    winrt::com_ptr<IAudioClient> client;
    winrt::com_ptr<IAudioCaptureClient> cap;
    HANDLE ev = nullptr;
    int ch = 2;
    std::string err;
    int64_t written = 0, packets = 0, silent_fill = 0, trimmed = 0;
    Queue* q = nullptr;

    winrt::com_ptr<IAudioClient> activate(DWORD pid) {
        AUDIOCLIENT_ACTIVATION_PARAMS ap{};
        ap.ActivationType = AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK;
        ap.ProcessLoopbackParams.TargetProcessId = pid;
        ap.ProcessLoopbackParams.ProcessLoopbackMode = PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE;
        PROPVARIANT pv{}; pv.vt = VT_BLOB; pv.blob.cbSize = sizeof(ap); pv.blob.pBlobData = (BYTE*)&ap;
        auto h = winrt::make_self<ActHandler>();
        winrt::com_ptr<IActivateAudioInterfaceAsyncOperation> op;
        HRESULT hr = ActivateAudioInterfaceAsync(VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK, __uuidof(IAudioClient), &pv, h.get(), op.put());
        if (FAILED(hr)) { err = hr_s("ActivateAudioInterfaceAsync", hr); return nullptr; }
        if (WaitForSingleObject(h->done, 10000) != WAIT_OBJECT_0) { err = "audio activation timed out"; return nullptr; }
        if (FAILED(h->hr)) { err = hr_s("process loopback activation", h->hr); return nullptr; }
        return h->client;
    }
    bool open(DWORD pid) {
        for (int c : {2, 1}) {                       // stereo, else mono
            client = activate(pid);
            if (!client) return false;
            WAVEFORMATEX f{WAVE_FORMAT_PCM, (WORD)c, RATE, (DWORD)(RATE * 2 * c), (WORD)(2 * c), 16, 0};
            HRESULT hr = client->Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_LOOPBACK | AUDCLNT_STREAMFLAGS_EVENTCALLBACK |
                                            AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY,
                                            2000000, 0, &f, nullptr);
            if (SUCCEEDED(hr)) { ch = c; break; }
            err = hr_s("IAudioClient::Initialize", hr);
            client = nullptr;
        }
        if (!client) return false;
        ev = CreateEventW(nullptr, FALSE, FALSE, nullptr);
        HRESULT hr = client->SetEventHandle(ev);
        if (SUCCEEDED(hr)) hr = client->GetService(IID_PPV_ARGS(cap.put()));
        if (SUCCEEDED(hr)) hr = client->Start();
        if (FAILED(hr)) { err = hr_s("audio start", hr); return false; }
        err.clear();
        return true;
    }
    void silence(int64_t frames) {
        while (frames > 0) {
            int64_t n = frames > RATE ? RATE : frames;
            if (!q->push(std::make_shared<std::vector<uint8_t>>((size_t)(n * 2 * ch), 0))) return;
            written += n; silent_fill += n; frames -= n;
        }
    }
    // frame position (48 kHz) of a 100 ns QPC time on the video clock
    static int64_t pos_of(int64_t t100) { return (t100 - qpc_to_100ns(g_t0)) * RATE / 10000000; }
    void run() {
        const int64_t tol = RATE / 50;               // 20 ms: smaller misplacements are timing jitter, left alone
        const int64_t lag = RATE / 10;               // 100 ms: no packet by then = the game is silent there
        while (!g_stop) {
            WaitForSingleObject(ev, 20);
            if (!g_t0) {                             // (before tick 0: drained and dropped)
                UINT32 n = 0; BYTE* d; DWORD fl; UINT64 dp, qp;
                while (SUCCEEDED(cap->GetNextPacketSize(&n)) && n && SUCCEEDED(cap->GetBuffer(&d, &n, &fl, &dp, &qp))) cap->ReleaseBuffer(n);
                continue;
            }
            for (;;) {
                UINT32 n = 0;
                if (FAILED(cap->GetNextPacketSize(&n)) || !n) break;
                BYTE* d = nullptr; UINT32 frames = 0; DWORD fl = 0; UINT64 dp = 0, qp = 0;
                if (FAILED(cap->GetBuffer(&d, &frames, &fl, &dp, &qp))) break;
                packets++;
                int64_t at = qp ? pos_of((int64_t)qp) : written, skip = 0;
                if (at > written + tol) silence(at - written);
                else if (at < written - tol) skip = written - at;      // (overlaps what the gap filler already wrote)
                if (skip < (int64_t)frames) {
                    size_t bytes = (size_t)(frames - skip) * 2 * ch;
                    auto b = std::make_shared<std::vector<uint8_t>>(bytes, 0);
                    if (!(fl & AUDCLNT_BUFFERFLAGS_SILENT) && d) memcpy(b->data(), d + skip * 2 * ch, bytes);
                    written += frames - skip;
                    if (!q->push(std::move(b))) { cap->ReleaseBuffer(frames); return; }
                }
                trimmed += skip < (int64_t)frames ? skip : frames;
                cap->ReleaseBuffer(frames);
            }
            int64_t now = pos_of(qpc_to_100ns(qpc()));
            if (now - lag > written) silence(now - lag - written);
        }
        client->Stop();
    }
};

// ------------------------------------------------------------------------------------------- synthetic sources
// beep: 1 kHz for the first 100 ms of every second; the video's white frame is the tick at each whole second.
static void synthetic_audio(Queue* q, int64_t* written) {
    const int64_t chunk = RATE / 100;
    while (!g_stop) {
        if (!g_t0) { Sleep(2); continue; }
        int64_t now = (qpc() - g_t0) * RATE / g_qf.QuadPart;
        while (*written + chunk <= now) {
            auto b = std::make_shared<std::vector<uint8_t>>((size_t)chunk * 4, 0);
            int16_t* s = (int16_t*)b->data();
            for (int64_t i = 0; i < chunk; i++) {
                int64_t k = *written + i;
                int16_t v = (k % RATE) < RATE / 10 ? (int16_t)(12000 * sin(6.283185307 * 1000.0 * k / RATE)) : 0;
                s[2 * i] = s[2 * i + 1] = v;
            }
            *written += chunk;
            if (!q->push(std::move(b))) return;
        }
        Sleep(5);
    }
}

static HWND demo_window() {
    HANDLE ready = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    static HWND made = nullptr;
    std::thread([ready] {
        WNDCLASSW wc{};
        wc.lpfnWndProc = [](HWND h, UINT m, WPARAM w, LPARAM l) -> LRESULT {
            if (m == WM_TIMER) { InvalidateRect(h, nullptr, FALSE); return 0; }
            if (m == WM_PAINT) {
                PAINTSTRUCT ps; HDC dc = BeginPaint(h, &ps);
                RECT r; GetClientRect(h, &r);
                int64_t ms = qpc() * 1000 / g_qf.QuadPart;
                int k = (int)((ms / 50) % 6);                       // a new colour every 50 ms
                static const COLORREF cols[6] = {RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255), RGB(255, 255, 0), RGB(0, 255, 255), RGB(255, 0, 255)};
                HBRUSH b = CreateSolidBrush(cols[k]); FillRect(dc, &r, b); DeleteObject(b);
                EndPaint(h, &ps);
                return 0;
            }
            return DefWindowProcW(h, m, w, l);
        };
        wc.hInstance = GetModuleHandleW(nullptr);
        wc.lpszClassName = L"hsrec_demo";
        RegisterClassW(&wc);
        // On the primary screen (DWM composes nothing off-screen), at the bottom of the z-order (so covered by whatever
        // is open: the covered-window case) and all but transparent (alpha 1/255: nobody sees it), never activated.
        made = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED | WS_EX_TRANSPARENT, wc.lpszClassName,
                               L"hsrec demo", WS_POPUP, 0, 0, 320, 240, nullptr, nullptr, wc.hInstance, nullptr);
        SetLayeredWindowAttributes(made, 0, 1, LWA_ALPHA);
        SetWindowPos(made, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW);
        SetTimer(made, 1, 10, nullptr);
        SetEvent(ready);
        MSG m;
        while (GetMessageW(&m, nullptr, 0, 0) > 0) DispatchMessageW(&m);
    }).detach();
    WaitForSingleObject(ready, 5000);
    CloseHandle(ready);
    return made;
}

// ------------------------------------------------------------------------------------------------------- video
struct Video {
    winrt::com_ptr<ID3D11Device> dev;
    winrt::com_ptr<ID3D11DeviceContext> ctx;
    wd3::IDirect3DDevice rtdev{nullptr};
    wgc::GraphicsCaptureItem item{nullptr};
    wgc::Direct3D11CaptureFramePool pool{nullptr};
    wgc::GraphicsCaptureSession session{nullptr};
    winrt::Windows::Graphics::SizeInt32 pool_size{};
    winrt::com_ptr<ID3D11Texture2D> stage;
    UINT stage_w = 0, stage_h = 0;
    int W = 0, H = 0;                       // output size (the client area at start, even)
    int64_t last_src = 0;                   // SystemRelativeTime of the last fresh frame (100 ns)

    bool client_box(int* x, int* y, int* w, int* h) {
        RECT ext{}, cr{};
        POINT p{0, 0};
        if (!GetClientRect(O.hwnd, &cr) || !ClientToScreen(O.hwnd, &p)) return false;
        if (FAILED(DwmGetWindowAttribute(O.hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, &ext, sizeof ext))) GetWindowRect(O.hwnd, &ext);
        *x = p.x - ext.left; *y = p.y - ext.top; *w = cr.right; *h = cr.bottom;
        return true;
    }
    bool open() {
        HRESULT hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0,
                                       D3D11_SDK_VERSION, dev.put(), nullptr, ctx.put());
        if (FAILED(hr)) { fail(hr_s("D3D11CreateDevice", hr)); return false; }
        auto dxgi = dev.as<IDXGIDevice>();
        winrt::com_ptr<::IInspectable> insp;
        hr = CreateDirect3D11DeviceFromDXGIDevice(dxgi.get(), insp.put());
        if (FAILED(hr)) { fail(hr_s("CreateDirect3D11DeviceFromDXGIDevice", hr)); return false; }
        rtdev = insp.as<wd3::IDirect3DDevice>();
        if (!wgc::GraphicsCaptureSession::IsSupported()) { fail("Windows Graphics Capture is not supported here"); return false; }
        auto interop = winrt::get_activation_factory<wgc::GraphicsCaptureItem, IGraphicsCaptureItemInterop>();
        hr = interop->CreateForWindow(O.hwnd, winrt::guid_of<wgc::GraphicsCaptureItem>(), winrt::put_abi(item));
        if (FAILED(hr)) { fail(hr_s("GraphicsCaptureItem for the window", hr)); return false; }
        int x, y, w, h;
        if (!client_box(&x, &y, &w, &h)) { fail("the window is gone"); return false; }
        W = w & ~1; H = h & ~1;
        if (W < 16 || H < 16) { fail("the window's client area is too small (minimized?)"); return false; }
        pool_size = item.Size();
        pool = wgc::Direct3D11CaptureFramePool::CreateFreeThreaded(rtdev, wdx::DirectXPixelFormat::B8G8R8A8UIntNormalized, 2, pool_size);
        session = pool.CreateCaptureSession(item);
        try { session.IsCursorCaptureEnabled(false); } catch (...) {}
        try { session.IsBorderRequired(false); } catch (...) {}       // (Windows 11; else the yellow border shows)
        session.StartCapture();
        return true;
    }
    // newest frame into a new buffer, or nullptr when nothing new came since the last call
    std::shared_ptr<std::vector<uint8_t>> grab() {
        wgc::Direct3D11CaptureFrame frame{nullptr}, f{nullptr};
        while ((f = pool.TryGetNextFrame())) { if (frame) frame.Close(); frame = f; }
        if (!frame) return nullptr;
        auto cs = frame.ContentSize();
        last_src = frame.SystemRelativeTime().count();
        auto access = frame.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
        winrt::com_ptr<ID3D11Texture2D> tex;
        access->GetInterface(IID_PPV_ARGS(tex.put()));
        D3D11_TEXTURE2D_DESC td{};
        tex->GetDesc(&td);
        if (cs.Width != pool_size.Width || cs.Height != pool_size.Height) {    // (the window was resized)
            pool_size = cs;
            pool.Recreate(rtdev, wdx::DirectXPixelFormat::B8G8R8A8UIntNormalized, 2, cs);
        }
        int x = 0, y = 0, w = W, h = H;
        client_box(&x, &y, &w, &h);
        x = max(x, 0);
        y = max(y, 0);
        UINT sw = (UINT)min((int)td.Width - x, min(w, W)), sh = (UINT)min((int)td.Height - y, min(h, H));
        sw = min(sw, (UINT)max(0, cs.Width - x)); sh = min(sh, (UINT)max(0, cs.Height - y));
        auto buf = std::make_shared<std::vector<uint8_t>>((size_t)W * H * 4, 0);
        if ((int)sw > 0 && (int)sh > 0) {
            if (!stage || stage_w != (UINT)W || stage_h != (UINT)H) {
                D3D11_TEXTURE2D_DESC d{};
                d.Width = W; d.Height = H; d.MipLevels = 1; d.ArraySize = 1; d.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
                d.SampleDesc.Count = 1; d.Usage = D3D11_USAGE_STAGING; d.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
                stage = nullptr;
                if (FAILED(dev->CreateTexture2D(&d, nullptr, stage.put()))) { frame.Close(); return buf; }
                stage_w = W; stage_h = H;
            }
            D3D11_BOX box{(UINT)x, (UINT)y, 0, (UINT)x + sw, (UINT)y + sh, 1};
            ctx->CopySubresourceRegion(stage.get(), 0, 0, 0, 0, tex.get(), 0, &box);
            D3D11_MAPPED_SUBRESOURCE m{};
            if (SUCCEEDED(ctx->Map(stage.get(), 0, D3D11_MAP_READ, 0, &m))) {
                for (UINT r = 0; r < sh; r++) memcpy(buf->data() + (size_t)r * W * 4, (uint8_t*)m.pData + (size_t)r * m.RowPitch, (size_t)sw * 4);
                ctx->Unmap(stage.get(), 0);
            }
        }
        frame.Close();
        return buf;
    }
    void close() {
        if (session) session.Close();
        if (pool) pool.Close();
    }
};

static std::shared_ptr<std::vector<uint8_t>> synthetic_frame(int64_t n) {
    auto b = std::make_shared<std::vector<uint8_t>>((size_t)O.syn_w * O.syn_h * 4, 0);
    bool flash = n % O.fps == 0;
    int bar = (int)(n % O.syn_w);
    for (int y = 0; y < O.syn_h; y++)
        for (int x = 0; x < O.syn_w; x++) {
            uint8_t* p = b->data() + ((size_t)y * O.syn_w + x) * 4;
            if (flash) { p[0] = p[1] = p[2] = 255; }
            else { p[0] = (uint8_t)(n * 3); p[1] = 40; p[2] = (uint8_t)(x == bar ? 255 : 60); }
            p[3] = 255;
        }
    return b;
}

// --------------------------------------------------------------------------------------------------------- main
static BOOL WINAPI on_ctrl(DWORD) { g_stop = true; return TRUE; }

static bool parse(int argc, wchar_t** argv) {
    for (int i = 1; i < argc; i++) {
        std::wstring a = argv[i];
        auto next = [&]() -> std::wstring { return i + 1 < argc ? argv[++i] : L""; };
        if (a == L"--hwnd") O.hwnd = (HWND)(intptr_t)_wcstoi64(next().c_str(), nullptr, 0);
        else if (a == L"--pid") { auto v = next(); if (v == L"self") O.pid_self = true; else O.pid = wcstoul(v.c_str(), nullptr, 0); }
        else if (a == L"--fps") O.fps = _wtoi(next().c_str());
        else if (a == L"--seconds") O.seconds = _wtof(next().c_str());
        else if (a == L"--out") O.out = next();
        else if (a == L"--ffmpeg") O.ffmpeg = next();
        else if (a == L"--venc") O.venc = next();
        else if (a == L"--stats") O.stats = next();
        else if (a == L"--frames-csv") O.csv = next();
        else if (a == L"--stop-on-stdin") O.stop_on_stdin = true;
        else if (a == L"--demo-window") O.demo = true;
        else if (a == L"--synthetic") { auto v = next(); if (swscanf_s(v.c_str(), L"%dx%d", &O.syn_w, &O.syn_h) != 2) return false; O.syn_w &= ~1; O.syn_h &= ~1; }
        else return false;
    }
    if (O.pid_self) O.pid = GetCurrentProcessId();
    return !O.out.empty() && !O.ffmpeg.empty() && O.fps >= 1 && O.fps <= 120 && (O.hwnd || O.demo || O.syn_w > 0);
}

int wmain(int argc, wchar_t** argv) {
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    QueryPerformanceFrequency(&g_qf);
    if (!parse(argc, argv)) {
        fprintf(stderr, "usage: hsrec --hwnd N|--demo-window|--synthetic WxH --out F.mp4 --ffmpeg EXE [--pid P|self] [--fps 30] "
                        "[--seconds S] [--venc ARGS] [--stats F] [--frames-csv F] [--stop-on-stdin]\n");
        return 2;
    }
    winrt::init_apartment(winrt::apartment_type::multi_threaded);
    SetConsoleCtrlHandler(on_ctrl, TRUE);
    if (O.demo) { O.hwnd = demo_window(); if (!O.hwnd) { fprintf(stderr, "demo window failed\n"); return 1; } }

    Video v;
    bool syn = O.syn_w > 0;
    int W = O.syn_w, H = O.syn_h;
    if (!syn) {
        if (!IsWindow(O.hwnd)) fail("no such window");
        else {
            bool opened = false;
            try { opened = v.open(); } catch (...) { fail("capture start: " + what_of(std::current_exception())); }
            if (opened) { W = v.W; H = v.H; }
        }
    }
    Audio a;
    bool have_audio = syn || (O.pid && g_err.empty() && a.open(O.pid));
    std::string audio_note = syn ? "synthetic" : !O.pid ? "none (no --pid)" : have_audio ? "process loopback" : a.err;
    int ch = syn ? 2 : a.ch;

    Pipe pv, pa;
    Queue qv, qa;
    std::thread tv, ta, tcap, tstdin;
    int64_t frames = 0, fresh = 0, repeated = 0, dropped = 0, syn_written = 0, grab_errors = 0;
    std::string grab_error;
    double late_max_ms = 0;
    DWORD ff_exit = (DWORD)-1;
    std::wstring fflog = O.out + L".ffmpeg.log";
    FILE* csv = nullptr;
    if (g_err.empty()) {
        if (!pv.create(L"v") || (have_audio && !pa.create(L"a"))) fail("CreateNamedPipe failed");
    }
    if (g_err.empty()) {
        wchar_t sz[64]; swprintf_s(sz, L"%dx%d", W, H);
        std::wstring cmd = L"\"" + O.ffmpeg + L"\" -hide_banner -nostdin -loglevel warning -y -f rawvideo -pix_fmt bgra -s " + sz +
                           L" -framerate " + std::to_wstring(O.fps) + L" -thread_queue_size 64 -i " + pv.name;
        if (have_audio)
            cmd += L" -f s16le -ar " + std::to_wstring(RATE) + L" -ch_layout " + (ch == 2 ? std::wstring(L"stereo") : std::wstring(L"mono")) + L" -thread_queue_size 4096 -i " + pa.name;
        cmd += L" -map 0:v" + std::wstring(have_audio ? L" -map 1:a" : L"") + L" " + O.venc + L" -pix_fmt yuv420p -g " +
               std::to_wstring(O.fps * 2) + (have_audio ? L" -c:a aac -b:a 160k" : L"") + L" -movflags +faststart \"" + O.out + L"\"";
        SECURITY_ATTRIBUTES sa{sizeof sa, nullptr, TRUE};
        HANDLE log = CreateFileW(fflog.c_str(), GENERIC_WRITE, FILE_SHARE_READ, &sa, CREATE_ALWAYS, 0, nullptr);
        HANDLE nul = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, nullptr);
        STARTUPINFOW si{sizeof si};
        si.dwFlags = STARTF_USESTDHANDLES; si.hStdInput = nul; si.hStdOutput = log; si.hStdError = log;
        PROCESS_INFORMATION pi{};
        HANDLE job = CreateJobObjectW(nullptr, nullptr);               // (ffmpeg dies with us)
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION jl{};
        jl.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        SetInformationJobObject(job, JobObjectExtendedLimitInformation, &jl, sizeof jl);
        std::vector<wchar_t> cl(cmd.begin(), cmd.end()); cl.push_back(0);
        if (!CreateProcessW(nullptr, cl.data(), nullptr, nullptr, TRUE, CREATE_NO_WINDOW | CREATE_SUSPENDED, nullptr, nullptr, &si, &pi))
            fail("ffmpeg did not start: " + narrow(O.ffmpeg));
        else {
            AssignProcessToJobObject(job, pi.hProcess);
            ResumeThread(pi.hThread); CloseHandle(pi.hThread);
            g_ff = pi.hProcess;
        }
        if (log != INVALID_HANDLE_VALUE) CloseHandle(log);
        if (nul != INVALID_HANDLE_VALUE) CloseHandle(nul);
    }
    if (g_err.empty()) {
        size_t fb = (size_t)W * H * 4;
        qv.cap_bytes = max(fb * 8, (size_t)384 << 20);
        qa.cap_bytes = (size_t)RATE * 2 * ch * 30;                      // (30 s of sound)
        tv = std::thread(writer, &pv, &qv, "video");
        if (have_audio) {
            ta = std::thread(writer, &pa, &qa, "audio");
            a.q = &qa;
            tcap = syn ? std::thread(synthetic_audio, &qa, &syn_written) : std::thread([&a] {
                try { winrt::init_apartment(winrt::apartment_type::multi_threaded); a.run(); }
                catch (...) { a.err = "audio capture: " + what_of(std::current_exception()); a.q->brk(); }
            });
        }
        if (O.stop_on_stdin)
            tstdin = std::thread([] {
                char b[64]; DWORD n;
                HANDLE in = GetStdHandle(STD_INPUT_HANDLE);
                while (ReadFile(in, b, sizeof b, &n, nullptr) && n) for (DWORD i = 0; i < n; i++) if (b[i] == 'q') { g_stop = true; return; }
                g_stop = true;
            });
        if (!O.csv.empty()) { _wfopen_s(&csv, O.csv.c_str(), L"w"); if (csv) fprintf(csv, "n,target_ms,emit_ms,source_ms,kind\n"); }

        // tick 0: the first captured frame (up to 1 s), so the video does not start black. A stop (not an error) that
        // came before it still gets this one frame: a case that ends at once leaves a short video, not a failure.
        std::shared_ptr<const std::vector<uint8_t>> last;
        if (!syn) {
            int64_t until = qpc() + g_qf.QuadPart;
            while ((!g_stop || !has_err()) && qpc() < until) {
                std::shared_ptr<std::vector<uint8_t>> b;
                try { b = v.grab(); } catch (...) {}
                if (b) { last = b; break; }
                Sleep(2);
            }
            if (!last) last = std::make_shared<std::vector<uint8_t>>(fb, 0);
        }
        HANDLE timer = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS);
        g_t0 = qpc();
        {   // (Python's time.time() reads the same clock: GetSystemTimePreciseAsFileTime)
            FILETIME ft; GetSystemTimePreciseAsFileTime(&ft);
            g_t0_unix = (double)((((int64_t)ft.dwHighDateTime << 32) | ft.dwLowDateTime) - 116444736000000000LL) / 1e7;
        }
        const int64_t t0 = g_t0;
        const double period = (double)g_qf.QuadPart / O.fps;
        const int64_t limit = O.seconds > 0 ? (int64_t)llround(O.seconds * O.fps) : INT64_MAX;
        bool first_fresh = !syn;
        while ((!g_stop || (frames == 0 && !has_err())) && frames < limit) {
            int64_t now = qpc();
            int64_t due = (int64_t)floor((now - t0) / period);         // the newest tick that is due
            if (due < frames) {                                         // early: sleep to the next tick
                int64_t wait100 = (int64_t)((t0 + (frames)*period - now) * 10000000 / g_qf.QuadPart);
                LARGE_INTEGER li; li.QuadPart = -max(wait100, (int64_t)1);
                if (timer && SetWaitableTimer(timer, &li, 0, nullptr, nullptr, FALSE)) WaitForSingleObject(timer, 1000);
                else Sleep(1);
                continue;
            }
            if (!syn && !IsWindow(O.hwnd)) { fail("the window closed"); break; }
            // ticks before `due` were missed: written as copies, counted dropped
            while (frames < due && frames < limit) {
                if (!qv.push(syn ? synthetic_frame(frames) : last)) break;
                if (csv) fprintf(csv, "%lld,%.2f,%.2f,,dropped\n", frames, frames * 1000.0 / O.fps, (now - t0) * 1000.0 / g_qf.QuadPart);
                dropped++; frames++;
            }
            if (frames >= limit || (g_stop && (frames > 0 || has_err()))) break;
            const char* kind = "fresh";
            if (syn) { last = synthetic_frame(frames); fresh++; }
            else {
                std::shared_ptr<std::vector<uint8_t>> b;
                try { b = v.grab(); }
                catch (...) {                                          // (this tick repeats; the window gone ends it)
                    if (!IsWindow(O.hwnd)) { fail("the window closed"); break; }
                    if (!grab_errors++) grab_error = what_of(std::current_exception());
                }
                if (b) { last = b; fresh++; }
                else if (first_fresh) { fresh++; }                     // (tick 0 holds the frame grabbed above)
                else { kind = "repeated"; repeated++; }
            }
            first_fresh = false;
            double late = (qpc() - (t0 + frames * period)) * 1000.0 / g_qf.QuadPart;
            if (late > late_max_ms) late_max_ms = late;
            if (!qv.push(last)) break;
            if (csv) {
                // source_ms: when the game's frame was presented (WGC SystemRelativeTime, QPC-based), on the same clock
                double src = v.last_src ? (double)(v.last_src - qpc_to_100ns(t0)) / 10000.0 : -1;
                if (syn) fprintf(csv, "%lld,%.2f,%.2f,,%s\n", frames, frames * 1000.0 / O.fps, (qpc() - t0) * 1000.0 / g_qf.QuadPart, kind);
                else fprintf(csv, "%lld,%.2f,%.2f,%.2f,%s\n", frames, frames * 1000.0 / O.fps, (qpc() - t0) * 1000.0 / g_qf.QuadPart, src, kind);
            }
            frames++;
        }
        g_stop = true;
        if (timer) CloseHandle(timer);
        if (csv) fclose(csv);
        if (tcap.joinable()) tcap.join();
        if (have_audio && !qa.broken) {                                 // audio as long as the video
            int64_t want = frames * RATE / O.fps, have = syn ? syn_written : a.written;
            for (int64_t left = want - have; left > 0;) {
                int64_t n = left > RATE ? RATE : left;
                if (!qa.push(std::make_shared<std::vector<uint8_t>>((size_t)(n * 2 * ch), 0))) break;
                if (!syn) a.silent_fill += n;
                left -= n;
            }
        }
        qv.close(); qa.close();
        if (tv.joinable()) tv.join();
        if (ta.joinable()) ta.join();
        pv.close(); pa.close();
        if (WaitForSingleObject(g_ff, 120000) != WAIT_OBJECT_0) { TerminateProcess(g_ff, 1); fail("ffmpeg did not finish in 2 minutes"); }
        GetExitCodeProcess(g_ff, &ff_exit);
        if (ff_exit != 0 && g_err.empty()) fail("ffmpeg exit " + std::to_string((int)ff_exit) + " (see the ffmpeg log)");
    }
    try { v.close(); } catch (...) {}
    bool reason_window = g_err == "the window closed";
    if (reason_window && ff_exit == 0) { std::lock_guard<std::mutex> l(g_err_mx); g_err.clear(); }       // (a normal end of a recording)
    WIN32_FILE_ATTRIBUTE_DATA fa{};
    if (ff_exit == 0 && GetFileAttributesExW(fflog.c_str(), GetFileExInfoStandard, &fa) && !fa.nFileSizeLow && !fa.nFileSizeHigh)
        DeleteFileW(fflog.c_str());
    char js[2048];
    sprintf_s(js, "{\"ok\": %s, \"out\": %s, \"width\": %d, \"height\": %d, \"fps\": %d, \"frames\": %lld, \"seconds\": %.3f, "
                  "\"fresh\": %lld, \"repeated\": %lld, \"dropped\": %lld, \"late_max_ms\": %.1f, \"audio\": %s, \"channels\": %d, "
                  "\"audio_packets\": %lld, \"audio_silence_ms\": %lld, \"audio_trimmed_ms\": %lld, \"ffmpeg_exit\": %d, "
                  "\"ended_by\": %s, \"grab_errors\": %lld, \"grab_error\": %s, \"error\": %s, \"t0_unix\": %.6f}",
              g_err.empty() ? "true" : "false", jstr(narrow(O.out)).c_str(), W, H, O.fps, frames, (double)frames / O.fps, fresh,
              repeated, dropped, late_max_ms, jstr(audio_note).c_str(), have_audio ? ch : 0, a.packets,
              a.silent_fill * 1000 / RATE, a.trimmed * 1000 / RATE, (int)ff_exit,
              jstr(reason_window ? "window closed" : frames >= (O.seconds > 0 ? (int64_t)llround(O.seconds * O.fps) : INT64_MAX) ? "seconds" : "stop").c_str(),
              grab_errors, jstr(grab_error).c_str(), jstr(g_err).c_str(), g_t0_unix);
    printf("%s\n", js);
    fflush(stdout);
    if (!O.stats.empty()) {
        FILE* f = nullptr;
        if (!_wfopen_s(&f, O.stats.c_str(), L"w") && f) { fprintf(f, "%s\n", js); fclose(f); }
    }
    ExitProcess(g_err.empty() ? 0 : 1);       // (the stdin reader may still be blocked in ReadFile)
}
