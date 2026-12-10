// bh_feed.h: debug feeds, shapes an outside tool writes for a script's overlay (hod.debug_feed, bh_debugview.h; the AI
// view overlay, docs/research/AI_VIEW_OVERLAY_DESIGN.md §2). Generic: any tool may write one; nothing here knows what
// a script draws. A feed is the text file <exe folder>\hodmods\debug\<name>.txt (name: 1-32 of A-Z a-z 0-9 _ -), one
// shape a line, at most kLines lines read:
//   rect x0 y0 x1 y1 color label
//   point x y color label
//   line x0 y0 x1 y1 color label
// (stage pixels; color RRGGBB hex or "-" for the script's own; label: the rest of the line, at most 23 printable ASCII
// bytes, may be empty; "#" starts a comment line; a line that does not parse is skipped). Each feed is read again only
// when its file's write time or size changed, looked at most once every kCheckMs; its stamp counts the reads that
// changed it. No guest memory, no game calls; the lock is a leaf lock (no script runs while it is held).
#pragma once
#include <windows.h>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>

namespace bhfeed {

constexpr int kLines = 4096;            // lines read (and so shapes) per feed
constexpr int kSlots = 4;               // feeds kept at once (the least recently asked goes)
constexpr uint64_t kCheckMs = 1000;
constexpr DWORD kMaxBytes = 512 * 1024; // a bigger file: not read (the feed is nil)
constexpr float kMaxCoord = 1e7f;
constexpr uint32_t kNoColor = 0xFFFFFFFFu;

struct Shape {
  uint8_t kind;      // 1 rect, 2 point (x1, y1 = x0, y0), 3 line
  float v[4];
  uint32_t rgb;      // 0xRRGGBB, kNoColor for "-"
  char label[24];    // (NUL-terminated)
};

// Parses a feed's text (not NUL-terminated) into out (at most max shapes, at most kLines lines looked at): the count
static int parse(const char* t, size_t n, Shape* out, int max) {
  int got = 0, lines = 0;
  size_t i = 0;
  while (i < n && lines < kLines && got < max) {
    size_t e = i;
    while (e < n && t[e] != '\n') e++;
    lines++;
    char ln[256];   // (a longer line is cut: its label past 255 bytes is not needed)
    size_t k = e - i < sizeof ln - 1 ? e - i : sizeof ln - 1;
    memcpy(ln, t + i, k);
    ln[k] = 0;
    i = e + 1;
    if (k && ln[k - 1] == '\r') ln[--k] = 0;
    char* p = ln;
    while (*p == ' ' || *p == '\t') p++;
    if (!*p || *p == '#') continue;
    Shape s = {};
    int nv = 0;
    if (!strncmp(p, "rect", 4) && (p[4] == ' ' || p[4] == '\t')) s.kind = 1, nv = 4, p += 4;
    else if (!strncmp(p, "point", 5) && (p[5] == ' ' || p[5] == '\t')) s.kind = 2, nv = 2, p += 5;
    else if (!strncmp(p, "line", 4) && (p[4] == ' ' || p[4] == '\t')) s.kind = 3, nv = 4, p += 4;
    else continue;
    bool ok = true;
    for (int c = 0; c < nv && ok; c++) {
      char* q = nullptr;
      double v = strtod(p, &q);
      ok = q != p && (*q == ' ' || *q == '\t') && std::isfinite(v) && std::fabs(v) <= kMaxCoord;
      s.v[c] = (float)v;
      p = q;
    }
    if (!ok) continue;
    if (s.kind == 2) s.v[2] = s.v[0], s.v[3] = s.v[1];
    while (*p == ' ' || *p == '\t') p++;
    if (*p == '-' && (!p[1] || p[1] == ' ' || p[1] == '\t')) {
      s.rgb = kNoColor, p++;
    } else {
      char* q = nullptr;
      unsigned long c = strtoul(p, &q, 16);
      if (q - p != 6) continue;
      s.rgb = (uint32_t)c & 0xFFFFFF, p = q;
      if (*p && *p != ' ' && *p != '\t') continue;
    }
    while (*p == ' ' || *p == '\t') p++;
    int L = 0;
    for (; *p && L < (int)sizeof s.label - 1; p++) s.label[L++] = (*p >= 32 && *p < 127) ? *p : '?';
    while (L > 0 && s.label[L - 1] == ' ') s.label[--L] = 0;
    out[got++] = s;
  }
  return got;
}

static bool name_ok(const char* s, size_t n) {
  if (n < 1 || n > 32) return false;
  for (size_t i = 0; i < n; i++) {
    const char c = s[i];
    if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-')) return false;
  }
  return true;
}

struct Slot {
  char name[33];
  uint64_t asked;          // GetTickCount64 of its last ask (the least recent goes)
  uint64_t checked;        // ... of its last look at the file
  uint64_t wtime, size;    // the file as last read
  bool present;
  uint32_t stamp;          // counts the reads that changed it (1: the first)
  int n;
  Shape s[kLines];
};
static Slot g_slot[kSlots];
static SRWLOCK g_lk = SRWLOCK_INIT;
static uint32_t g_stamp;   // (the lock held: one counter for every feed, so a stamp never comes back for other shapes)
static uint32_t next_stamp() { return ++g_stamp ? g_stamp : ++g_stamp; }
static wchar_t g_dir[MAX_PATH + 32];   // <exe folder>\hodmods\debug\ ("" not known)
static INIT_ONCE g_dir_once = INIT_ONCE_STATIC_INIT;

static BOOL CALLBACK dir_init(PINIT_ONCE, PVOID, PVOID*) {
  wchar_t p[MAX_PATH];
  DWORD n = GetModuleFileNameW(nullptr, p, MAX_PATH);
  g_dir[0] = 0;
  if (!n || n >= MAX_PATH) return TRUE;
  while (n && p[n - 1] != L'\\' && p[n - 1] != L'/') n--;
  if (!n) return TRUE;
  p[n] = 0;
  _snwprintf_s(g_dir, _countof(g_dir), _TRUNCATE, L"%shodmods\\debug\\", p);
  return TRUE;
}
static const wchar_t* dir() {
  InitOnceExecuteOnce(&g_dir_once, dir_init, nullptr, nullptr);
  return g_dir;
}

// Reads the file into the slot (the lock held: a plain file read, no script). false: no file, too big, unreadable
static bool load(Slot& s, const wchar_t* path, uint64_t wtime, uint64_t size) {
  if (size > kMaxBytes) return false;
  HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                         OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (h == INVALID_HANDLE_VALUE) return false;
  static char buf[kMaxBytes];   // (the lock held: one reader at a time)
  DWORD got = 0;
  BOOL ok = ReadFile(h, buf, kMaxBytes, &got, nullptr);
  CloseHandle(h);
  if (!ok) return false;
  s.n = parse(buf, got, s.s, kLines);
  s.wtime = wtime, s.size = size, s.present = true, s.stamp = next_stamp();
  return true;
}

// The feed `name` as of now (looked at again when kCheckMs passed): copies its first `max` shapes to out (when out and
// its stamp differs from `have`), returns its whole count (-1: no such feed: a bad name, no file, too big); *stamp its
// stamp. A copy is skipped when have == the stamp (*copied false then)
static int get(const char* name, size_t nlen, uint64_t now, uint32_t have, Shape* out, uint32_t* stamp, bool* copied,
               int max = kLines) {
  *stamp = 0, *copied = false;
  if (!name_ok(name, nlen) || !dir()[0]) return -1;
  int n = -1;
  AcquireSRWLockExclusive(&g_lk);
  Slot* s = nullptr;
  for (auto& x : g_slot)
    if (x.name[0] && !strncmp(x.name, name, nlen) && !x.name[nlen]) s = &x;
  if (!s) {   // (a free slot, else the least recently asked)
    for (auto& x : g_slot)
      if (!s && !x.name[0]) s = &x;
    if (!s) {
      s = &g_slot[0];
      for (auto& x : g_slot)
        if (x.asked < s->asked) s = &x;
    }
    memset(s->name, 0, sizeof s->name);
    memcpy(s->name, name, nlen);
    s->checked = 0, s->present = false, s->n = 0, s->wtime = s->size = 0, s->stamp = next_stamp();
  }
  s->asked = now;
  if (!s->checked || now - s->checked >= kCheckMs) {
    s->checked = now ? now : 1;
    wchar_t path[MAX_PATH + 80];
    _snwprintf_s(path, _countof(path), _TRUNCATE, L"%s%.*S.txt", dir(), (int)nlen, name);
    WIN32_FILE_ATTRIBUTE_DATA fa;
    if (!GetFileAttributesExW(path, GetFileExInfoStandard, &fa) || (fa.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) {
      if (s->present) s->stamp = next_stamp();
      s->present = false, s->n = 0;
    } else {
      const uint64_t wt = (uint64_t)fa.ftLastWriteTime.dwHighDateTime << 32 | fa.ftLastWriteTime.dwLowDateTime;
      const uint64_t sz = (uint64_t)fa.nFileSizeHigh << 32 | fa.nFileSizeLow;
      if (!s->present || wt != s->wtime || sz != s->size) {
        if (!load(*s, path, wt, sz)) {
          if (s->present) s->stamp = next_stamp();
          s->present = false, s->n = 0;
        }
      }
    }
  }
  if (s->present) {
    n = s->n;
    *stamp = s->stamp;
    if (out && have != s->stamp) {
      memcpy(out, s->s, sizeof(Shape) * (size_t)(n < max ? n : max));
      *copied = true;
    }
  }
  ReleaseSRWLockExclusive(&g_lk);
  return n;
}

static void reset() {
  AcquireSRWLockExclusive(&g_lk);
  for (auto& x : g_slot) x.name[0] = 0, x.present = false, x.n = 0, x.checked = 0, x.asked = 0;
  ReleaseSRWLockExclusive(&g_lk);
}

}  // namespace bhfeed
