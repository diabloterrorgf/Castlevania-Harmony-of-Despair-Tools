// HoD Tools: the Mod Loader, the level editor, the Enemy Maker and Music Packs in one window, without a browser or a
// console window.
//
// The tools are two local web servers (HoD Editor Files\tools\hodtools.exe "editor" / "loader"; the Enemy Maker and
// Music Packs are pages of the editor's). This program starts them hidden, shows their pages in tabs with WebView2 (the Edge engine
// that comes with Windows 10 and 11) and stops
// them when its window closes: they run in a job object that is killed with it. The game they start breaks away from
// that job, so closing the tools never closes the game. Where WebView2 is missing (Wine/Proton, very old Windows), the
// pages open in the default browser instead, and this window keeps the servers running until it is closed.
//
//   HoD Tools.exe [editor|enemies|music] (opens on the Mod Loader tab, or with "editor" on the level editor's,
//                                   "enemies" on the Enemy Maker's, "music" on Music Packs'; the other tools start when
//                                   their tab is first shown)
//
// Built by tools/build_host.py (Visual Studio's compiler, the WebView2 SDK's static loader, the static C runtime).

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <commctrl.h>
#include <shellapi.h>
#include <shlwapi.h>
#include <wrl.h>

#include <algorithm>
#include <deque>
#include <string>
#include <thread>
#include <vector>

#include "WebView2.h"

using Microsoft::WRL::Callback;
using Microsoft::WRL::ComPtr;

#ifndef HOD_VERSION
#define HOD_VERSION L"dev"
#endif

namespace {

const wchar_t kClass[] = L"HoDToolsHost";
const wchar_t kTitle[] = L"HoD Level Editor and Mod Loader " HOD_VERSION;
const UINT WM_APP_LINE = WM_APP + 1;   // lParam: Line* from a reader thread
const UINT WM_APP_EXIT = WM_APP + 2;   // wParam: tool index; its process ended
const DWORD kTermsClosed = 77;   // (hodlib/termsgate.py CLOSED)
const int kOpenButton = 101;     // (the plain window's button to the browser)
const UINT_PTR kTimer = 1;
const UINT_PTR kCloseTimer = 2;   // (a page that never answers the close question: ask without its answer)

struct Line {
  int tool;
  std::wstring text;
};

struct Tool {
  const wchar_t* label;     // the tab
  const wchar_t* command;   // hodtools.exe command
  int port;                 // where its server answers
  const wchar_t* path;      // its page on that server
  int server;               // the tab whose process serves the page (itself, or the level editor's for the Enemy Maker)
  const wchar_t* dirty_js;  // script: "dirty" when the page holds changes not yet saved or installed, "playing" when
                            // the game runs with game mods this tool puts in (they stop when it closes)
  const wchar_t* starting;  // what the page says while it starts
  std::deque<std::wstring> log;
  HANDLE process = nullptr;
  bool started = false, ready = false, ended = false, status_dirty = false, opened_externally = false;
  ULONGLONG started_at = 0;
  ComPtr<ICoreWebView2Controller> controller;
  ComPtr<ICoreWebView2> view;
  bool creating = false;
  bool no_view = false;      // (WebView2 is there, but this tab's view could not open: shown as without WebView2)
  bool script_set = false;   // (the tab-link script is in place: its pages may load)
  std::wstring terms;        // (the page with the Terms of Service its process waits for: hodlib/termsgate.py)
  bool terms_shown = false;  // (this tab was sent there)
  std::wstring pending;      // (an address of its page asked for before it could load: shown when it can)
};

// The address a tab's view goes to when it may load its page: one asked for meanwhile (a query or hash), else its page.
std::wstring NextUrl(Tool& t);

// The tabs, in order: the Mod Loader first (where the game is started), the level editor, then the Enemy Maker (a page
// of the editor's server: it starts with the editor, so its tab shows the editor's start-up messages).
const int kTools = 4;
Tool g_tools[kTools] = {
    {L"Mod Loader", L"loader", 8780, L"/", 0, L"(typeof closeQuestion === 'function') ? closeQuestion() : ''", L""},
    // (S and T are top-level consts of the editor's script: never window properties, so named bare)
    {L"Level Editor", L"editor", 8765, L"/", 1,
     L"(typeof S !== 'undefined' && S && (S.dirty || (typeof T !== 'undefined' && T && T.dirty))) ? 'dirty' : ''",
     L"The first start builds the editor's library from your game files: a few minutes."},
    // (S is also the Enemy Maker page's own top-level const)
    {L"Enemy Maker", L"editor", 8765, L"/enemies", 1,
     L"((typeof S !== 'undefined' && S && S.dirty) ? 'dirty ' : '') + (typeof emBusy === 'function' ? 'busy-' + emBusy() : '')",
     L"The Enemy Maker is part of the level editor, which is starting. Its first start builds the editor's library from "
     L"your game files: a few minutes."},
    // (the music pack maker, a page of the editor's server too; M is its page's top-level const)
    {L"Music Packs", L"editor", 8765, L"/music", 1,
     L"(typeof M !== 'undefined' && M && M.dirtyId) ? 'dirty' : ''",
     L"Music Packs is part of the level editor, which is starting. Its first start builds the editor's library from "
     L"your game files: a few minutes."},
};
const int kEditor = 1, kEnemies = 2, kMusic = 3;   // (g_tools indexes of the level editor, Enemy Maker, Music Packs)

HINSTANCE g_inst;
HWND g_win = nullptr, g_tabs = nullptr, g_text = nullptr, g_open = nullptr;   // g_text, g_open: the messages
                                            // and the button to the browser when WebView2 can't show the pages
HANDLE g_job = nullptr;
HFONT g_font = nullptr;
std::wstring g_root;   // this program's folder
ComPtr<ICoreWebView2Environment> g_env;
bool g_env_failed = false, g_env_pending = true, g_close_ok = false, g_close_playing = false;
bool g_close_build = false;   // (the Enemy Maker builds a module)
int g_current = 0, g_close_pending = 0;
std::vector<std::wstring> g_close_dirty;   // (the tabs that answered "dirty", in tab order)

std::wstring Utf8(const std::string& s) {
  if (s.empty()) return std::wstring();
  int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
  std::wstring w(n, L'\0');
  MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), &w[0], n);
  return w;
}

// Text for the status page: markup characters escaped, and everything outside ASCII as a numeric entity (the page is
// handed over as a string; entities read the same whatever encoding it is taken in).
std::wstring Html(const std::wstring& s) {
  std::wstring out;
  for (size_t k = 0; k < s.size(); k++) {
    unsigned c = s[k];
    if (c >= 0xD800 && c <= 0xDBFF && k + 1 < s.size() && s[k + 1] >= 0xDC00 && s[k + 1] <= 0xDFFF)
      c = 0x10000 + ((c - 0xD800) << 10) + (s[++k] - 0xDC00);
    if (c == L'<') out += L"&lt;";
    else if (c == L'>') out += L"&gt;";
    else if (c == L'&') out += L"&amp;";
    else if (c < 128) out += (wchar_t)c;
    else out += L"&#" + std::to_wstring(c) + L";";
  }
  return out;
}

std::wstring Url(const Tool& t) { return L"http://localhost:" + std::to_wstring(t.port) + t.path; }

std::wstring NextUrl(Tool& t) {
  std::wstring u = t.pending.empty() ? Url(t) : t.pending;
  t.pending.clear();
  return u;
}

// Which tab a page of the tools belongs to: the one whose page it is (the Enemy Maker for .../enemies, the editor for
// the rest of the editor's server), or -1 for anything else. (localhost or 127.0.0.1)
int ToolOf(const wchar_t* uri) {
  std::wstring u = uri ? uri : L"";
  for (const wchar_t* h : {L"http://localhost:", L"http://127.0.0.1:"}) {
    if (u.rfind(h, 0) != 0) continue;
    size_t at = wcslen(h);
    int port = _wtoi(u.c_str() + at);
    size_t slash = u.find(L'/', at);
    std::wstring path = slash == std::wstring::npos ? L"/" : u.substr(slash);
    int best = -1;
    size_t best_len = 0;
    for (int k = 0; k < kTools; k++) {
      const Tool& t = g_tools[k];
      size_t n = wcslen(t.path);
      bool match = t.port == port && path.rfind(t.path, 0) == 0 &&
                   (n == 1 || path.size() == n || wcschr(L"/?#.", path[n]));   // (/enemies, /enemies.html, not /enemiesX)
      if (match && n > best_len) best = k, best_len = n;
    }
    return best;
  }
  return -1;
}

bool IsLocal(const wchar_t* uri) {
  std::wstring u = uri ? uri : L"";
  for (const wchar_t* p : {L"http://localhost:", L"http://127.0.0.1:", L"about:", L"data:"})
    if (u.rfind(p, 0) == 0) return true;
  return false;
}

// Whether something answers on 127.0.0.1:port (the server is up).
bool PortAnswers(int port) {
  SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
  if (s == INVALID_SOCKET) return false;
  u_long nb = 1;
  ioctlsocket(s, FIONBIO, &nb);
  sockaddr_in a{};
  a.sin_family = AF_INET;
  a.sin_port = htons((u_short)port);
  inet_pton(AF_INET, "127.0.0.1", &a.sin_addr);
  connect(s, (sockaddr*)&a, sizeof(a));
  fd_set w, e;
  FD_ZERO(&w);
  FD_ZERO(&e);
  FD_SET(s, &w);
  FD_SET(s, &e);
  timeval tv{0, 150000};
  bool ok = select(0, nullptr, &w, &e, &tv) > 0 && FD_ISSET(s, &w) && !FD_ISSET(s, &e);
  closesocket(s);
  return ok;
}

RECT ViewRect() {
  RECT rc;
  GetClientRect(g_win, &rc);
  RECT tab = rc;
  if (g_tabs) {
    RECT item{};
    TabCtrl_GetItemRect(g_tabs, 0, &item);
    tab.bottom = item.bottom + 2;
    MoveWindow(g_tabs, 0, 0, rc.right, tab.bottom, TRUE);
  }
  rc.top = tab.bottom;
  return rc;
}

void AddLog(int i, const std::wstring& s) {
  Tool& t = g_tools[g_tools[i].server];   // (a tab's messages: in the log its status page shows)
  t.log.push_back(s);
  while (t.log.size() > 400) t.log.pop_front();
  for (auto& o : g_tools)
    if (&o == &t || &g_tools[o.server] == &t) o.status_dirty = true;   // (and the tabs this process serves)
}

// A tab without a view of its own: its page opens in the browser, and the window shows its messages as plain text.
bool Plain(int i) { return g_env_failed || g_tools[i].no_view; }

std::wstring ErrorCode(HRESULT hr) {
  wchar_t s[16];
  swprintf(s, ARRAYSIZE(s), L"0x%08X", (unsigned)hr);
  return s;
}

// The page the button to the browser opens: the Terms of Service while they wait for an answer, else the tab's own page
// once its server is up; empty while there is none.
std::wstring BrowserUrl(const Tool& t) {
  const std::wstring& terms = g_tools[t.server].terms;
  if (t.ended) return L"";
  if (t.ready) return Url(t);
  return terms;
}

void PlacePlain() {
  if (!g_text) return;
  RECT rc = ViewRect();
  const int pad = 8, h = MulDiv(30, GetDpiForSystem(), 96), w = MulDiv(220, GetDpiForSystem(), 96);
  MoveWindow(g_open, rc.left + pad, rc.top + pad, w, h, TRUE);
  const int top = rc.top + 2 * pad + h;
  MoveWindow(g_text, rc.left + pad, top, std::max(0L, rc.right - rc.left - 2 * pad), std::max(0L, rc.bottom - top - pad), TRUE);
}

// Shows the plain messages and the button for a tab without a view, and hides them for one that has its page.
void ShowPlain(int i) {
  if (Plain(i) && !g_text) {
    g_open = CreateWindowExW(0, L"BUTTON", L"Open the page in your browser", WS_CHILD | WS_TABSTOP | BS_PUSHBUTTON, 0, 0, 10, 10,
                             g_win, (HMENU)(INT_PTR)kOpenButton, g_inst, nullptr);
    g_text = CreateWindowExW(0, L"EDIT", L"", WS_CHILD | WS_VSCROLL | ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL, 0, 0, 10, 10,
                             g_win, nullptr, g_inst, nullptr);
    SendMessageW(g_open, WM_SETFONT, (WPARAM)g_font, TRUE);
    SendMessageW(g_text, WM_SETFONT, (WPARAM)g_font, TRUE);
    PlacePlain();
  }
  if (!g_text) return;
  ShowWindow(g_text, Plain(i) ? SW_SHOW : SW_HIDE);
  ShowWindow(g_open, Plain(i) ? SW_SHOW : SW_HIDE);
  EnableWindow(g_open, !BrowserUrl(g_tools[i]).empty());
}

std::wstring LogText(const Tool& t) {
  std::wstring out;
  for (const auto& l : g_tools[t.server].log) out += l + L"\r\n";   // (the messages of the process that serves it)
  return out;
}

// The page shown while a tool starts (or after it stopped): its messages, e.g. the first run's library build.
void ShowStatus(int i) {
  Tool& t = g_tools[i];
  t.status_dirty = false;
  const std::wstring& terms = g_tools[t.server].terms;
  if (terms.empty() || t.ended) {
    t.terms_shown = false;
  } else if (Plain(i)) {
    if (i == g_current && !t.terms_shown) {   // (no WebView2: in the browser, once)
      t.terms_shown = true;
      ShellExecuteW(nullptr, L"open", terms.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
    }
  } else {
    if (t.view && !t.ready && !t.terms_shown) {
      t.terms_shown = true;
      t.view->Navigate(terms.c_str());
    }
    return;
  }
  std::wstring head = t.ended ? std::wstring(t.label) + L" stopped" : L"Starting the " + std::wstring(t.label) + L"\u2026";
  std::wstring note = t.ended ? L"Its messages below say why. Close this window and start HoD Tools again to retry."
                              : std::wstring(t.starting);
  if (Plain(i)) {   // (no WebView2: a plain text view)
    if (i != g_current) return;
    ShowPlain(i);
    if (g_text) SetWindowTextW(g_text, (head + L"\r\n" + note + L"\r\n\r\n" + LogText(t)).c_str());
    return;
  }
  if (!t.view || t.ready) return;
  std::wstring html =
      L"<!doctype html><meta charset='utf-8'><style>html{color-scheme:dark}body{background:#1b1d22;color:#d7dae0;"
      L"font:14px 'Segoe UI',system-ui,sans-serif;margin:28px}h2{font-weight:600;margin:0 0 6px}p{color:#8a919c;margin:0 0 16px}"
      L"pre{white-space:pre-wrap;color:#8a919c;font:12px Consolas,monospace;margin:0}</style><h2>" + Html(head) +
      L"</h2><p>" + Html(note) + L"</p><pre id='log'>" + Html(LogText(t)) +
      L"</pre><script>scrollTo(0,document.body.scrollHeight)</script>";
  t.view->NavigateToString(html.c_str());
}

void ShowTool(int i);
void OpenInTab(int k, const wchar_t* uri);

void StartTool(int i) {
  Tool& t = g_tools[i];
  if (t.started) return;
  t.started = true;
  t.started_at = GetTickCount64();
  if (t.server != i) {   // (a page of another tab's server: that server starts, and this tab follows it in Poll)
    StartTool(t.server);
    t.ended = g_tools[t.server].ended;
    if (PortAnswers(t.port)) {
      t.ready = true;
      if (i == g_current) ShowTool(i);
    } else {
      ShowStatus(i);
    }
    return;
  }
  std::wstring dir = g_root + L"\\HoD Editor Files\\tools";
  std::wstring exe = dir + L"\\hodtools.exe";
  if (GetFileAttributesW(exe.c_str()) == INVALID_FILE_ATTRIBUTES) {
    AddLog(i, L"Not found: " + exe);
    AddLog(i, L"Keep HoD Tools.exe next to the \"HoD Editor Files\" folder.");
    t.ended = true;
    ShowStatus(i);
    return;
  }
  if (PortAnswers(t.port)) {   // (already running: another window, or a console start)
    t.ready = true;
    if (i == g_current) ShowTool(i);   // (not when started for another tab's page: that tab stays shown)
    return;
  }
  SECURITY_ATTRIBUTES sa{sizeof(sa), nullptr, TRUE};
  HANDLE rd = nullptr, wr = nullptr;
  CreatePipe(&rd, &wr, &sa, 0);
  SetHandleInformation(rd, HANDLE_FLAG_INHERIT, 0);
  HANDLE nul = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, nullptr);
  STARTUPINFOW si{sizeof(si)};
  si.dwFlags = STARTF_USESTDHANDLES;
  si.hStdInput = nul;
  si.hStdOutput = wr;
  si.hStdError = wr;
  std::wstring cmd = L"\"" + exe + L"\" " + t.command + L" --no-browser --ask-terms";
  std::vector<wchar_t> buf(cmd.begin(), cmd.end());
  buf.push_back(0);
  // (each line as it is printed: Python buffers output to a pipe otherwise)
  SetEnvironmentVariableW(L"PYTHONUNBUFFERED", L"1");
  PROCESS_INFORMATION pi{};
  BOOL ok = CreateProcessW(nullptr, buf.data(), nullptr, nullptr, TRUE, CREATE_NO_WINDOW | CREATE_SUSPENDED,
                           nullptr, dir.c_str(), &si, &pi);
  CloseHandle(wr);
  if (nul != INVALID_HANDLE_VALUE) CloseHandle(nul);
  if (!ok) {
    CloseHandle(rd);
    AddLog(i, L"Could not start hodtools.exe (error " + std::to_wstring(GetLastError()) + L").");
    t.ended = true;
    ShowStatus(i);
    return;
  }
  if (g_job) AssignProcessToJobObject(g_job, pi.hProcess);   // (and with it everything it starts)
  ResumeThread(pi.hThread);
  CloseHandle(pi.hThread);
  t.process = pi.hProcess;
  std::thread([i, rd]() {
    std::string pending;
    char chunk[4096];
    DWORD n = 0;
    while (ReadFile(rd, chunk, sizeof(chunk), &n, nullptr) && n) {
      pending.append(chunk, n);
      size_t at;
      while ((at = pending.find('\n')) != std::string::npos) {
        std::string line = pending.substr(0, at);
        pending.erase(0, at + 1);
        if (!line.empty() && line.back() == '\r') line.pop_back();
        PostMessageW(g_win, WM_APP_LINE, 0, (LPARAM) new Line{i, Utf8(line)});
      }
    }
    if (!pending.empty()) PostMessageW(g_win, WM_APP_LINE, 0, (LPARAM) new Line{i, Utf8(pending)});
    CloseHandle(rd);
    PostMessageW(g_win, WM_APP_EXIT, (WPARAM)i, 0);
  }).detach();
  ShowStatus(i);
}

void ConfigureView(int i) {
  Tool& t = g_tools[i];
  ComPtr<ICoreWebView2Settings> settings;
  if (SUCCEEDED(t.view->get_Settings(&settings))) {
    settings->put_AreDevToolsEnabled(FALSE);
    settings->put_IsZoomControlEnabled(FALSE);   // (Ctrl+wheel is the editor's own zoom)
    settings->put_IsStatusBarEnabled(FALSE);
    ComPtr<ICoreWebView2Settings3> s3;
    if (SUCCEEDED(settings.As(&s3))) s3->put_AreBrowserAcceleratorKeysEnabled(FALSE);   // (no F5/Ctrl+R reload by mistake)
  }
  // Links to the web open in the default browser; the tool's own pages stay here, and a page of another tab (the
  // editor's "Enemy Maker…" link, the Enemy Maker's "Level editor" link) opens in that tab instead of replacing this
  // one: one editor page at a time, and nothing unsaved is left behind.
  EventRegistrationToken tok;
  t.view->add_NavigationStarting(
      Callback<ICoreWebView2NavigationStartingEventHandler>([i](ICoreWebView2*, ICoreWebView2NavigationStartingEventArgs* a) {
        LPWSTR uri = nullptr;
        a->get_Uri(&uri);
        if (uri && !IsLocal(uri)) {
          a->put_Cancel(TRUE);
          ShellExecuteW(nullptr, L"open", uri, nullptr, nullptr, SW_SHOWNORMAL);
        } else if (uri) {
          int k = ToolOf(uri);
          if (k >= 0 && k != i) {
            a->put_Cancel(TRUE);
            OpenInTab(k, uri);
          }
        }
        CoTaskMemFree(uri);
        return S_OK;
      }).Get(),
      &tok);
  t.view->add_NewWindowRequested(
      Callback<ICoreWebView2NewWindowRequestedEventHandler>([i](ICoreWebView2*, ICoreWebView2NewWindowRequestedEventArgs* a) {
        LPWSTR uri = nullptr;
        a->get_Uri(&uri);
        a->put_Handled(TRUE);
        int k = uri ? ToolOf(uri) : -1;
        if (k >= 0) OpenInTab(k, uri);
        else if (uri && IsLocal(uri)) g_tools[i].view->Navigate(uri);
        else if (uri) ShellExecuteW(nullptr, L"open", uri, nullptr, nullptr, SW_SHOWNORMAL);
        CoTaskMemFree(uri);
        return S_OK;
      }).Get(),
      &tok);
  std::wstring tabs;   // (the pages of this tab's server: [path, tab])
  for (int k = 0; k < kTools; k++)
    if (g_tools[k].port == t.port) tabs += (tabs.empty() ? L"" : L",") + std::wstring(L"['") + g_tools[k].path + L"'," + std::to_wstring(k) + L"]";
  std::wstring js =
      L"(() => { const tabs = [" + tabs + L"], me = " + std::to_wstring(i) + L";"
      L" const owner = (p) => { let best = -1, len = 0; for (const [q, k] of tabs) {"
      L"   if (p.startsWith(q) && (q === '/' || p.length === q.length || '/?#.'.includes(p[q.length])) && q.length > len) { best = k; len = q.length; } }"
      L"   return best; };"
      L" window.addEventListener('click', (e) => {"
      L"   if (e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.shiftKey || e.metaKey || e.altKey) return;"
      L"   const a = e.target && e.target.closest ? e.target.closest('a[href]') : null;"
      L"   if (!a || a.target || a.hasAttribute('download') || a.origin !== location.origin) return;"
      L"   const k = owner(a.pathname); if (k < 0 || k === me) return;"
      L"   e.preventDefault(); window.open(a.href); }); })();";   // (bubble phase: after the page's own handlers)
  auto script_done = [i](HRESULT, LPCWSTR) {
    Tool& t = g_tools[i];   // (the first page only now, so the script is surely in it)
    t.script_set = true;
    if (t.ready && t.view) t.view->Navigate(NextUrl(t).c_str());
    else ShowStatus(i);
    return S_OK;
  };
  HRESULT added = t.view->AddScriptToExecuteOnDocumentCreated(
      js.c_str(), Callback<ICoreWebView2AddScriptToExecuteOnDocumentCreatedCompletedHandler>(script_done).Get());
  if (FAILED(added)) script_done(added, nullptr);   // (its handler never runs: load the page anyway)
  t.view->add_DocumentTitleChanged(
      Callback<ICoreWebView2DocumentTitleChangedEventHandler>([](ICoreWebView2*, IUnknown*) { return S_OK; }).Get(), &tok);
}

void ShowTool(int i) {
  g_current = i;
  if (g_tabs) TabCtrl_SetCurSel(g_tabs, i);
  StartTool(i);
  Tool& t = g_tools[i];
  ShowPlain(i);
  if (Plain(i)) {   // (no WebView2: the page opens in the browser once the server is up)
    for (int k = 0; k < kTools; k++)
      if (g_tools[k].controller) g_tools[k].controller->put_IsVisible(FALSE);
    ShowStatus(i);
    if (t.ready && !t.opened_externally) {
      t.opened_externally = true;
      ShellExecuteW(nullptr, L"open", Url(t).c_str(), nullptr, nullptr, SW_SHOWNORMAL);
      AddLog(i, std::wstring(t.label) + L" opened in your browser: " + Url(t) + L"   (keep this window open: closing it stops it)");
      ShowStatus(i);
    }
    return;
  }
  for (int k = 0; k < kTools; k++)
    if (g_tools[k].controller) g_tools[k].controller->put_IsVisible(k == i);
  if (!g_env || t.controller || t.creating) {
    if (t.controller && t.ready && t.script_set) {
      LPWSTR src = nullptr;
      t.view->get_Source(&src);
      bool there = src && ToolOf(src) == i;   // (on a page of this tab, localhost or 127.0.0.1)
      CoTaskMemFree(src);
      if (!t.pending.empty()) t.view->Navigate(NextUrl(t).c_str());
      else if (!there) t.view->Navigate(Url(t).c_str());
    }
    return;
  }
  t.creating = true;
  HRESULT asked = g_env->CreateCoreWebView2Controller(
      g_win, Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>(
                 [i](HRESULT hr, ICoreWebView2Controller* c) -> HRESULT {
                   Tool& t = g_tools[i];
                   t.creating = false;
                   if (hr == E_ABORT && g_close_ok) return S_OK;   // (this window is closing)
                   if (FAILED(hr) || !c) {
                     t.no_view = true;   // (else the window stays empty)
                     AddLog(i, L"(WebView2 could not open this page here, error " + ErrorCode(FAILED(hr) ? hr : E_POINTER) +
                                   L": it opens in your browser.)");
                     if (i == g_current) ShowTool(i);
                     return S_OK;
                   }
                   t.controller = c;
                   t.controller->get_CoreWebView2(&t.view);
                   ConfigureView(i);
                   RECT rc = ViewRect();
                   t.controller->put_Bounds(rc);
                   t.controller->put_IsVisible(i == g_current);
                   return S_OK;   // (the first page: once ConfigureView's script is in place)
                 })
                 .Get());
  if (FAILED(asked)) {   // (its handler never runs)
    t.creating = false;
    t.no_view = true;
    AddLog(i, L"(WebView2 could not open this page here, error " + ErrorCode(asked) + L": it opens in your browser.)");
    ShowTool(i);
  }
}

// A page of the tools opened from another tab: show its tab; when that tab already shows its page (with what was being
// edited there), it stays as it is. Only an address beyond the tab's own page (a query or hash) is navigated to.
void OpenInTab(int k, const wchar_t* uri) {
  if (Plain(k)) {   // (no WebView2: the page opens in the browser)
    ShellExecuteW(nullptr, L"open", uri, nullptr, nullptr, SW_SHOWNORMAL);
    return;
  }
  Tool& t = g_tools[k];
  std::wstring u = uri;
  size_t host = u.find(L"//"), slash = host == std::wstring::npos ? std::wstring::npos : u.find(L'/', host + 2);
  std::wstring path = slash == std::wstring::npos ? L"/" : u.substr(slash);
  std::wstring rest = path.substr(std::min(path.size(), wcslen(t.path)));
  bool page = path.rfind(t.path, 0) == 0 && (rest.empty() || rest[0] == L'?' || rest[0] == L'#');
  if (!page) {   // (not a page: in the browser, so no tab's page is replaced)
    ShellExecuteW(nullptr, L"open", uri, nullptr, nullptr, SW_SHOWNORMAL);
    return;
  }
  if (!rest.empty()) {   // (a query or hash: shown once the tab may load it, also when it is not open yet)
    if (t.view && t.ready && t.script_set) {
      ShowTool(k);
      t.view->Navigate(uri);
      return;
    }
    t.pending = uri;
  }
  ShowTool(k);
}

void Resize() {
  RECT rc = ViewRect();
  for (auto& t : g_tools)
    if (t.controller) t.controller->put_Bounds(rc);
  PlacePlain();
}

void Poll() {
  for (int i = 0; i < kTools; i++) {
    Tool& t = g_tools[i];
    if (t.server != i && t.started && !t.ready) t.ended = g_tools[t.server].ended;   // (its server stopped)
    if (t.started && !t.ready && !t.ended && (t.server != i ? g_tools[t.server].ready : PortAnswers(t.port))) {
      t.ready = true;
      if (i == g_current || Plain(i)) {
        if (i == g_current) ShowTool(i);
      } else if (t.view && t.script_set) {
        t.view->Navigate(NextUrl(t).c_str());
      }
    }
    if (t.status_dirty && !t.ready) ShowStatus(i);
  }
}

void FinishClose() {
  g_close_ok = true;
  PostMessageW(g_win, WM_CLOSE, 0, 0);
}

// Closing: a page with changes not yet saved (editor) or installed (loader) asks first, and so does a game running
// with game mods (the Mod Loader puts them in at each stage start: they stop with it).
int g_close_round = 0;        // (answers from an earlier close question are ignored)
bool g_close_asking = false;  // (a close question is out, or its message box is up)

void CloseAnswered(bool timed_out) {
  KillTimer(g_win, kCloseTimer);
  g_close_pending = 0;
  std::wstring msg;
  if (!g_close_dirty.empty()) {
    std::wstring who;
    for (size_t k = 0; k < g_close_dirty.size(); k++)
      who += (k == 0 ? L"" : k + 1 == g_close_dirty.size() ? L" and the " : L", the ") + g_close_dirty[k];
    msg = L"The " + who + (g_close_dirty.size() > 1 ? L" have" : L" has") + L" changes that are not saved or installed yet.\n\n";
  }
  if (g_close_build)
    msg += L"The Enemy Maker is building an enemy's module: closing stops the build.\n\n";
  if (g_close_playing)
    msg += L"The game is running with game mods. The Mod Loader puts them in each time a stage "
           L"starts, so they stop working once this window is closed.\n\n";
  if (timed_out)
    msg += L"A tool did not answer whether it has unsaved changes or game mods in use.\n\n";
  if (!msg.empty()) {
    msg += L"Close anyway?";
    bool yes = MessageBoxW(g_win, msg.c_str(), kTitle, MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) == IDYES;
    g_close_asking = false;
    if (!yes) return;
  }
  g_close_asking = false;
  FinishClose();
}

void AskClose() {
  if (g_close_asking) return;   // (the window's X clicked again while the pages are asked)
  int round = ++g_close_round;
  g_close_pending = 0;
  g_close_dirty.clear();
  g_close_playing = false;
  g_close_build = false;
  for (auto& t : g_tools)
    if (t.view && t.ready) g_close_pending++;
  if (!g_close_pending) return FinishClose();
  g_close_asking = true;
  SetTimer(g_win, kCloseTimer, 3000, nullptr);
  for (int i = 0; i < kTools; i++) {
    Tool& t = g_tools[i];
    if (!(t.view && t.ready)) continue;
    auto answered = [i, round](HRESULT hr, LPCWSTR r) {
      if (round != g_close_round || g_close_pending <= 0) return S_OK;
      if (SUCCEEDED(hr) && r && wcsstr(r, L"dirty")) {
        auto at = g_close_dirty.end();   // (in tab order, whichever page answers first)
        for (auto it = g_close_dirty.begin(); it != g_close_dirty.end(); ++it)
          if (std::find_if(g_tools, g_tools + kTools, [&](const Tool& o) { return o.label == *it; }) - g_tools > i) { at = it; break; }
        g_close_dirty.insert(at, g_tools[i].label);
      }
      if (SUCCEEDED(hr) && r && wcsstr(r, L"playing")) g_close_playing = true;
      if (SUCCEEDED(hr) && r && wcsstr(r, L"busy-build")) g_close_build = true;
      if (--g_close_pending == 0) CloseAnswered(false);
      return S_OK;
    };
    HRESULT hr = t.view->ExecuteScript(t.dirty_js, Callback<ICoreWebView2ExecuteScriptCompletedHandler>(answered).Get());
    if (FAILED(hr)) answered(hr, nullptr);   // (the page's browser is gone: it answers nothing)
  }
}

void NoWebView2(HRESULT hr) {
  g_env_failed = true;
  AddLog(g_current, L"(WebView2 is not available here, error " + ErrorCode(hr) + L": the pages open in your browser.)");
}

void CreateEnvironment() {
  std::wstring data = g_root + L"\\HoD Editor Files\\webview";   // (the pages' own storage: drafts, panel sizes)
  HRESULT hr = CreateCoreWebView2EnvironmentWithOptions(
      nullptr, data.c_str(), nullptr,
      Callback<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler>([](HRESULT hr, ICoreWebView2Environment* env) {
        g_env_pending = false;
        if (FAILED(hr) || !env) {
          g_env_failed = true;
        } else {
          g_env = env;
        }
        if (g_env_failed) NoWebView2(FAILED(hr) ? hr : E_POINTER);
        ShowTool(g_current);
        return S_OK;
      }).Get());
  if (FAILED(hr)) {   // (no runtime at all)
    g_env_pending = false;
    NoWebView2(hr);
    ShowTool(g_current);
  }
}

LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
  switch (msg) {
    case WM_SIZE:
      Resize();
      return 0;
    case WM_COMMAND:
      if (LOWORD(wp) == kOpenButton && HIWORD(wp) == BN_CLICKED) {
        const std::wstring url = BrowserUrl(g_tools[g_current]);
        if (!url.empty()) ShellExecuteW(nullptr, L"open", url.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
      }
      return 0;
    case WM_GETMINMAXINFO:
      ((MINMAXINFO*)lp)->ptMinTrackSize = {640, 420};
      return 0;
    case WM_NOTIFY:
      if (((NMHDR*)lp)->hwndFrom == g_tabs && ((NMHDR*)lp)->code == TCN_SELCHANGE) ShowTool(TabCtrl_GetCurSel(g_tabs));
      return 0;
    case WM_APP_LINE: {
      Line* l = (Line*)lp;
      const std::wstring mark = L"[terms] ";   // (hodlib/termsgate.py LINE: the page's address, then "answered")
      if (l->text.rfind(mark, 0) == 0) {
        const std::wstring rest = l->text.substr(mark.size());
        g_tools[l->tool].terms = rest.rfind(L"http://localhost:", 0) == 0 ? rest : L"";
        for (int k = 0; k < kTools; k++)
          if (g_tools[k].server == l->tool && g_tools[k].started && !g_tools[k].ready) ShowStatus(k);
      } else {
        AddLog(l->tool, l->text);
      }
      delete l;
      return 0;
    }
    case WM_APP_EXIT: {
      Tool& t = g_tools[(int)wp];
      DWORD code = 0;
      if (t.process && WaitForSingleObject(t.process, 2000) == WAIT_OBJECT_0 && GetExitCodeProcess(t.process, &code) &&
          code == kTermsClosed) {   // ("Close" on the page with the Terms of Service: nothing is running or unsaved)
        g_close_ok = true;
        PostMessageW(hwnd, WM_CLOSE, 0, 0);
        return 0;
      }
      if (!t.ready || !PortAnswers(t.port)) {
        for (int k = 0; k < kTools; k++) {   // (and the tabs it serves)
          Tool& o = g_tools[k];
          if (k != (int)wp && (o.server != (int)wp || !o.started)) continue;
          o.ended = true;
          o.ready = false;
          o.status_dirty = true;
          ShowStatus(k);
        }
      }
      return 0;
    }
    case WM_TIMER:
      if (wp == kCloseTimer) {
        if (g_close_asking && g_close_pending > 0) CloseAnswered(true);
        else KillTimer(hwnd, kCloseTimer);
        return 0;
      }
      Poll();
      return 0;
    case WM_CLOSE:
      if (g_close_ok) {
        DestroyWindow(hwnd);
      } else {
        AskClose();
      }
      return 0;
    case WM_DESTROY:
      KillTimer(hwnd, kTimer);
      for (auto& t : g_tools) {
        if (t.controller) t.controller->Close();
        t.view.Reset();
        t.controller.Reset();
      }
      PostQuitMessage(0);
      return 0;
  }
  return DefWindowProcW(hwnd, msg, wp, lp);
}

}  // namespace

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE, PWSTR cmdline, int show) {
  g_inst = inst;
  HANDLE mutex = CreateMutexW(nullptr, TRUE, L"Local\\HoDToolsHost");
  if (GetLastError() == ERROR_ALREADY_EXISTS) {   // (one window: bring the open one forward)
    HWND other = FindWindowW(kClass, nullptr);
    if (other) {
      ShowWindow(other, IsIconic(other) ? SW_RESTORE : SW_SHOW);
      SetForegroundWindow(other);
    }
    return 0;
  }
  wchar_t path[MAX_PATH * 4];
  GetModuleFileNameW(nullptr, path, ARRAYSIZE(path));
  PathRemoveFileSpecW(path);
  g_root = path;
  std::wstring args = cmdline ? cmdline : L"";
  std::transform(args.begin(), args.end(), args.begin(), ::towlower);
  if (args.find(L"editor") != std::wstring::npos) g_current = kEditor;   // (else the Mod Loader, the first tab)
  if (args.find(L"enemies") != std::wstring::npos) g_current = kEnemies;
  if (args.find(L"music") != std::wstring::npos) g_current = kMusic;

  CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
  WSADATA wsa;
  WSAStartup(MAKEWORD(2, 2), &wsa);
  INITCOMMONCONTROLSEX icc{sizeof(icc), ICC_TAB_CLASSES};
  InitCommonControlsEx(&icc);

  // The servers and everything they start end with this program, except what breaks away (the game).
  g_job = CreateJobObjectW(nullptr, nullptr);
  if (g_job) {
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION li{};
    li.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_BREAKAWAY_OK;
    SetInformationJobObject(g_job, JobObjectExtendedLimitInformation, &li, sizeof(li));
  }

  NONCLIENTMETRICSW ncm{sizeof(ncm)};
  SystemParametersInfoW(SPI_GETNONCLIENTMETRICS, sizeof(ncm), &ncm, 0);
  g_font = CreateFontIndirectW(&ncm.lfMessageFont);

  WNDCLASSEXW wc{sizeof(wc)};
  wc.lpfnWndProc = WndProc;
  wc.hInstance = inst;
  wc.hCursor = LoadCursorW(nullptr, IDC_ARROW);
  wc.hIcon = LoadIconW(inst, MAKEINTRESOURCEW(1));
  wc.hIconSm = static_cast<HICON>(LoadImageW(inst, MAKEINTRESOURCEW(1), IMAGE_ICON, GetSystemMetrics(SM_CXSMICON),
                                             GetSystemMetrics(SM_CYSMICON), LR_DEFAULTCOLOR));   // (the icon's own small drawing)
  wc.hbrBackground = CreateSolidBrush(RGB(0x1b, 0x1d, 0x22));
  wc.lpszClassName = kClass;
  RegisterClassExW(&wc);
  UINT dpi = GetDpiForSystem();
  g_win = CreateWindowExW(0, kClass, kTitle, WS_OVERLAPPEDWINDOW, CW_USEDEFAULT, CW_USEDEFAULT, MulDiv(1360, dpi, 96),
                          MulDiv(860, dpi, 96), nullptr, nullptr, inst, nullptr);
  g_tabs = CreateWindowExW(0, WC_TABCONTROLW, L"", WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS | TCS_FOCUSNEVER, 0, 0, 100, 30,
                           g_win, nullptr, inst, nullptr);
  SendMessageW(g_tabs, WM_SETFONT, (WPARAM)g_font, TRUE);
  for (int i = 0; i < kTools; i++) {
    TCITEMW item{TCIF_TEXT};
    item.pszText = (LPWSTR)g_tools[i].label;
    TabCtrl_InsertItem(g_tabs, i, &item);
  }
  TabCtrl_SetCurSel(g_tabs, g_current);
  ShowWindow(g_win, show == SW_SHOWDEFAULT ? SW_SHOWMAXIMIZED : show);
  UpdateWindow(g_win);
  SetTimer(g_win, kTimer, 300, nullptr);
  StartTool(g_current);   // (the server starts while WebView2 opens)
  CreateEnvironment();

  MSG m;
  while (GetMessageW(&m, nullptr, 0, 0)) {
    TranslateMessage(&m);
    DispatchMessageW(&m);
  }
  if (g_job) CloseHandle(g_job);   // (the servers end here)
  WSACleanup();
  CoUninitialize();
  if (mutex) CloseHandle(mutex);
  return 0;
}
