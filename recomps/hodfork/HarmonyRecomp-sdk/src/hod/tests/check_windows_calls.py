#!/usr/bin/env python3
"""Offline check: no Windows header or call in the fork's own sources that a non-Windows build would compile.

HoD Tools docs/research/PLATFORMS_PLAN.md G1. Reads src/ as a compiler with no _WIN32 would: the branches of #if
conditions about _WIN32 / _MSC_VER are decided, any other condition counts as both. What is left may name no Windows
header, type or call. Write new ones in src/hod/platform (with a POSIX side) or behind a platform #if with a branch
for the others.

The behaviour engine's headers are shared with the HoD proxy, so they keep their Windows calls: off Windows their
<windows.h> is src/hod/platform/compat/windows.h. In COVERED a file may use what that one provides and nothing else: a
new call goes into src/hod/platform/wincompat.h first, with a line in test_wincompat.cpp.

  check_windows_calls.py            the check (exit 1 and one line per hit)
  check_windows_calls.py --selftest the reader on small samples first (run_tests.cmd runs this)
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SUFFIXES = {".cpp", ".cc", ".c", ".h", ".hpp", ".inc"}
SKIP = re.compile(r"(^|/)tests/|^src/vendor/|^src/hod/behaviour/vendor/|/behaviour/(lua|wasm3|wamr)/")  # (tests; other projects' code)

# Files other work still has to bring over. Remove an entry with the change that makes it unneeded.
WAITING = {}

# The engine and what includes its headers: the compatibility windows.h stands in off Windows
COVERED = ("src/hod/behaviour/", "src/hod/vendor/", "src/hod/grab/")
# ... and the headers of theirs that only a Windows branch includes (check_fork_arm64.py would stop at any other use)
WINDOWS_ONLY = {"src/hod/behaviour/proxy/hodproxy/copyopts.h"}  # (padmap.h: the launcher's pad options)
COMPAT = ("src/hod/platform/wincompat.h", "src/hod/platform/compat/windows.h", "src/hod/platform/compat/intrin.h")

# Windows names the fork has as functions of its own: the guest's calls, answered by the fork.
OWN = {
    "src/online/game/hooks.cpp": {"SetLastError", "SetEvent"},
    "src/online/game/gamesock.cpp": {"SetLastError"},
}

HEADERS = {
    "windows.h", "winsock2.h", "ws2tcpip.h", "windowsx.h", "shellapi.h", "shlobj.h", "shlwapi.h", "objbase.h",
    "combaseapi.h", "natupnp.h", "iphlpapi.h", "bcrypt.h", "wincrypt.h", "dbghelp.h", "psapi.h", "tlhelp32.h",
    "winternl.h", "winreg.h", "xinput.h", "mmsystem.h", "timeapi.h", "commdlg.h", "process.h", "direct.h", "io.h",
    "conio.h", "share.h", "intrin.h", "immintrin.h", "emmintrin.h", "xmmintrin.h", "pmmintrin.h", "tmmintrin.h",
    "smmintrin.h", "nmmintrin.h", "x86intrin.h", "crtdbg.h", "tchar.h", "eh.h", "excpt.h",
}

CALLS = re.compile(r"""\b(?:
    # types and constants
    HANDLE|HMODULE|HINSTANCE|HWND|HKEY|HRESULT|LPARAM|WPARAM|LRESULT|FARPROC|DWORD|ULONGLONG|LONGLONG|LARGE_INTEGER|
    LPC?W?STR|LPVOID|SRWLOCK\w*|CRITICAL_SECTION|CONDITION_VARIABLE|INIT_ONCE\w*|OVERLAPPED|MEMORY_BASIC_INFORMATION|
    EXCEPTION_\w+|PAGE_(?:NOACCESS|GUARD|READ\w+|EXECUTE\w*|WRITECOPY)|MEM_(?:COMMIT|RESERVE|RELEASE)|
    INVALID_(?:HANDLE_VALUE|FILE_ATTRIBUTES)|MAX_PATH|WINAPI|CALLBACK|APIENTRY|IMAGE_(?:DOS|NT|FILE)_\w+|
    # calls
    (?:(?:Try)?Acquire|Release|Initialize)SRWLock\w*|(?:Enter|Leave|Initialize|Delete|TryEnter)CriticalSection\w*|
    _?Interlocked\w+|GetTickCount(?:64)?|QueryPerformance\w+|QueryUnbiased\w+|GetSystemTime\w*|GetLocalTime|
    (?:Get|Set)EnvironmentVariable[AW]?|GetModule(?:FileName|Handle)(?:Ex)?[AW]?|LoadLibrary(?:Ex)?[AW]?|
    GetProcAddress|FreeLibrary|Virtual(?:Query|Protect|Alloc|Free|Lock)(?:Ex)?|(?:Get|Set)LastError|
    (?:Create|Delete|Move|Copy|Replace)File(?:Ex|Mapping|2)?[AW]?|MapViewOfFile(?:Ex)?|UnmapViewOfFile|
    (?:Read|Write|Flush)File(?:Ex|Buffers)?|CloseHandle|GetFile(?:Attributes|Size|Time|Type)(?:Ex)?[AW]?|
    SetFile(?:Attributes|Pointer|Time)(?:Ex)?[AW]?|Find(?:First|Next)File(?:Ex)?[AW]?|FindClose|
    (?:Create|Remove)Directory(?:Ex)?[AW]?|Get(?:Short|Full|Long|Temp)Path(?:Name)?[AW]?|
    MultiByteToWideChar|WideCharToMultiByte|OutputDebugString[AW]?|IsDebuggerPresent|DebugBreak|
    Create(?:Thread|Process|Event|Mutex|Semaphore|WaitableTimer|NamedPipe)(?:Ex)?[AW]?|WaitFor\w+Objects?(?:Ex)?|
    (?:Set|Reset)Event|GetCurrent(?:Process|Thread)(?:Id)?|OpenProcess|TerminateProcess|GetExitCodeProcess|
    ShellExecute(?:Ex)?[AW]?|MessageBox(?:Ex)?[AW]?|GetSystemMetrics|GetAsyncKeyState|PostMessage[AW]?|
    SendMessage[AW]?|EnumWindows|Reg(?:Open|Create|Close|Set|Query|Delete)\w*Key\w*|RegSetValueEx[AW]?|
    GetCommandLine[AW]?|CommandLineToArgvW|CoInitialize(?:Ex)?|CoCreateInstance|CoUninitialize|WSA(?!\w*Hook\b)\w+|
    # the compiler's and the C library's own
    __try|__except|__finally|__declspec|__forceinline|__assume|__int64|__cpuidex?|__rdtsc|_ReturnAddress|
    _AddressOfReturnAddress|_byteswap_\w+|_BitScan\w+|_rot[lr]\w*|_mm\d*_\w+|__m(?:64|128|256|512)[di]?|
    _dupenv_s|_putenv(?:_s)?|_wgetenv\w*|_w?fopen(?:_s)?|_w?fsopen|_fseeki64|_ftelli64|_getpid|_beginthread(?:ex)?|
    _str(?:n?icmp|dup|lwr|upr)|_wcs(?:n?icmp|dup)|_v?s?n?w?printf(?:_s)?|_countof|_finite|_isnan|_controlfp(?:_s)?|
    _alloca|_aligned_(?:malloc|free)|_mkgmtime|_access|_w?mkdir|_w?unlink|_TRUNCATE|
    (?:str|wcs)n?(?:cpy|cat)_s|s[nw]?w?printf_s|sscanf_s|fopen_s|localtime_s|gmtime_s|memcpy_s
)\b""", re.X)
# Short names a game or C++ source may use for itself: only as a call or a declaration of the Windows kind
CALLS2 = re.compile(r"(?<![\w.>:])Sleep(?:Ex)?\s*\(|(?<!\w)(?:volatile\s+|const\s+|\()(?:LONG|BYTE|BOOL)\b")

TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|R"([^()\\\s]{0,16})\(.*?\)\1"|"(?:\\.|[^"\\\n])*"|'
                   r"(?<![0-9A-Fa-f])'(?:\\.|[^'\\\n])+'", re.S)


def strip(text):
    """Comments and string literals out, line numbers and #include names kept."""
    def blank(m):
        s = m.group(0)
        if s[0] == '"' or s.startswith("R\""):
            before = text.rfind("\n", 0, m.start()) + 1
            if re.match(r"\s*#\s*include\b", text[before:m.start()]):
                return s
            return '""' + "\n" * s.count("\n")
        return " " + "\n" * s.count("\n")
    return TOKEN.sub(blank, text)


# (x64's own headers and calls belong to a branch of their own: the reader is an arm64 system's)
OFF_WINDOWS = {"_WIN32": False, "_WIN64": False, "WIN32": False, "_MSC_VER": False,
               "__x86_64__": False, "_M_X64": False, "__i386__": False, "_M_IX86": False, "__aarch64__": True,
               "HOD_FORK_HOST": True}  # (the engine in OpenHoD, not in the proxy: bh_guestcall.h)


def decide(cond):
    """A condition's value off Windows: True, False, or None when it hangs on something else."""
    def term(s):
        s = s.strip()
        while s.startswith("(") and matching(s) == len(s) - 1:
            s = s[1:-1].strip()
        for op, stop in (("||", True), ("&&", False)):
            parts = split(s, op)
            if len(parts) > 1:
                values = [term(p) for p in parts]
                return stop if stop in values else None if None in values else not stop
        if s.startswith("!") and not s.startswith("!="):
            v = term(s[1:])
            return None if v is None else not v
        m = re.fullmatch(r"defined\s*(?:\(\s*(\w+)\s*\)|(\w+))", s)
        if m:
            return OFF_WINDOWS.get(m.group(1) or m.group(2))
        if re.fullmatch(r"\d+", s):
            return int(s) != 0
        return OFF_WINDOWS.get(s)

    def matching(s):
        depth = 0
        for i, c in enumerate(s):
            depth += (c == "(") - (c == ")")
            if depth == 0:
                return i
        return -1

    def split(s, op):
        out, depth, at, i = [], 0, 0, 0
        while i < len(s):
            depth += (s[i] == "(") - (s[i] == ")")
            if depth == 0 and s.startswith(op, i):
                out.append(s[at:i])
                i += 2
                at = i
                continue
            i += 1
        return out + [s[at:]]

    return term(cond)


def active_lines(text):
    """(line number, line) of every line a non-Windows build may compile."""
    stack = []  # [this branch may compile, a branch taken for certain, the enclosing state]
    live = True
    lines = strip(text).split("\n")
    i = 0
    while i < len(lines):
        number, line = i + 1, lines[i]
        while line.rstrip().endswith("\\") and i + 1 < len(lines):
            i += 1
            line = line.rstrip()[:-1] + " " + lines[i]
        i += 1
        m = re.match(r"\s*#\s*(ifdef|ifndef|if|elifdef|elifndef|elif|else|endif)\b(.*)", line)
        if not m:
            if live:
                yield number, line
            continue
        word, rest = m.group(1), m.group(2).strip()
        if word.endswith("ifdef"):
            value = decide(f"defined({rest})")
        elif word.endswith("ifndef"):
            value = decide(f"!defined({rest})")
        else:
            value = decide(rest) if rest else None
        if word in ("if", "ifdef", "ifndef"):
            stack.append([value is True, live])
            live = live and value is not False
        elif not stack:
            continue
        elif word == "endif":
            live = stack.pop()[1]
        else:
            taken, outer = stack[-1]
            live = outer and not taken and (word == "else" or value is not False)
            stack[-1][0] = taken or value is True


def hits(text):
    out = []
    for number, line in active_lines(text):
        m = re.match(r'\s*#\s*include\s*[<"]([^>"]+)[>"]', line)
        if m:
            if m.group(1).lower() in HEADERS:
                out.append((number, f"#include <{m.group(1)}>"))
            continue
        if re.match(r"\s*#\s*(?:undef|pragma|error|warning)\b", line):
            continue
        names = [x.group(0) for x in CALLS.finditer(line)] + [x.group(0) for x in CALLS2.finditer(line)]
        out += [(number, n.strip()) for n in dict.fromkeys(names)]
    return out


def defined_macros(text):
    """The names a file's own active #defines make."""
    found = (re.match(r"\s*#\s*define\s+(\w+)", line) for _, line in active_lines(text))
    return {m.group(1) for m in found if m}


def provided(texts):
    """What the compatibility headers give the engine: their macros, and the types and functions of hod::wincompat."""
    names = set()
    for text in texts:
        names |= defined_macros(text)
        inner = 0  # (inside namespace detail, whose names are not global: its closing line says so)
        for raw, (_, line) in zip_lines(text):
            if re.match(r"namespace detail \{", line):
                inner = 1
            elif inner and re.match(r"\}\s*//\s*namespace detail", raw):
                inner = 0
            if inner:
                continue
            m = re.match(r"(?:using|struct|union|enum)\s+(\w+)\s*(?:=|\{)", line)
            names.update(m.groups() if m else ())
            m = re.match(r"(?:template <[^>]*>\s*)?inline\s+[\w:<>*&\s]*?\b(\w+)\(", line)
            names.update(m.groups() if m else ())
    return names


def zip_lines(text):
    """active_lines with each line's text before comments were taken out."""
    raw = text.split("\n")
    return [(raw[number - 1], (number, line)) for number, line in active_lines(text)]


def selftest():
    def names(text):
        return [n for _, n in hits(text)]
    checks = [
        ("a bare header", names("#include <windows.h>\n"), ["#include <windows.h>"]),
        ("a header in _WIN32", names("#ifdef _WIN32\n#include <windows.h>\n#endif\n"), []),
        ("the other branch", names("#if defined(_WIN32)\nint a;\n#else\nDWORD a;\n#endif\n"), ["DWORD"]),
        ("!defined", names("#if !defined(_WIN32)\nDWORD a;\n#else\nHANDLE b;\n#endif\n"), ["DWORD"]),
        ("an unknown condition: both", names("#if defined(X)\nDWORD a;\n#else\nHANDLE b;\n#endif\n"), ["DWORD", "HANDLE"]),
        ("and / or", names("#if defined(_WIN32) && defined(X)\nDWORD a;\n#endif\n"
                           "#if defined(_WIN32) || defined(X)\nHANDLE b;\n#endif\n"), ["HANDLE"]),
        ("elif", names("#if defined(_WIN32)\nDWORD a;\n#elif defined(__linux__)\nHANDLE b;\n#else\nHKEY c;\n#endif\n"),
         ["HANDLE", "HKEY"]),
        ("after a certain branch", names("#if !defined(_WIN32)\nint a;\n#elif defined(X)\nDWORD b;\n#else\nHKEY c;\n#endif\n"), []),
        ("nested", names("#ifdef _WIN32\n#ifndef NOMINMAX\n#define NOMINMAX\n#endif\nDWORD a;\n#endif\nint b;\n"), []),
        ("comments and strings", names('// DWORD\n/* HANDLE\n HKEY */ const char* s = "CreateFileW("; int a = 1\'000;\n'), []),
        ("a raw string", names('auto s = R"x(DWORD " )x"; DWORD b;\n'), ["DWORD"]),
        ("calls", names("AcquireSRWLockExclusive(&l); Sleep(1); std::Sleep(1); v = _byteswap_ulong(v);\n"),
         ["AcquireSRWLockExclusive", "_byteswap_ulong", "Sleep("]),
        ("a continued #if", names("#if defined(_WIN32) && \\\n  1\nDWORD a;\n#endif\n"), []),
        ("line numbers", hits("/* a\n b */\nDWORD a;\n"), [(3, "DWORD")]),
    ]
    sample = ("#if !defined(_WIN32)\nnamespace hod::wincompat {\nusing DWORD = uint32_t;\nusing HANDLE = void*;\n"
              "namespace detail {\ninline int Hidden(int a) { return a; }\n}  // namespace detail\n"
              "struct SRWLOCK {\n  int n;\n};\ninline void AcquireSRWLockShared(SRWLOCK* l) { Wait(l); }\n"
              "inline HANDLE CreateEventW(void*) {\n  return Other(1);\n}\n#else\nusing HKEY = int;\n#endif\n"
              "#define MAX_PATH 260\n#define YieldProcessor() Pause()\n")
    checks += [
        ("x64's own branch", names("#if defined(__x86_64__) || defined(_M_X64)\n#include <emmintrin.h>\n#else\nint a;\n#endif\n"), []),
        ("what a compatibility header provides", sorted(provided([sample])),
         ["AcquireSRWLockShared", "CreateEventW", "DWORD", "HANDLE", "MAX_PATH", "SRWLOCK", "YieldProcessor"]),
    ]
    bad = [f"selftest {what}: {got} instead of {want}" for what, got, want in checks if got != want]
    for line in bad:
        print(line)
    return not bad


def main():
    if "--selftest" in sys.argv and not selftest():
        return 1
    files, found, waiting, covered = 0, 0, {k: 0 for k in WAITING}, 0
    compat = provided([(REPO / rel).read_text(encoding="utf-8") for rel in COMPAT])
    for path in sorted((REPO / "src").rglob("*")):
        rel = path.relative_to(REPO).as_posix()
        if path.suffix not in SUFFIXES or SKIP.search(rel):
            continue
        files += 1
        if rel in COMPAT or rel in WINDOWS_ONLY:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        got = hits(text)
        key = next((k for k in WAITING if rel.startswith(k)), None)
        if key:
            waiting[key] += bool(got)
            continue
        allowed, where = OWN.get(rel, set()), "src/hod/platform, or a platform #if"
        if got and rel.startswith(COVERED):
            covered += 1
            allowed = allowed | compat | defined_macros(text) | {"#include <windows.h>", "#include <intrin.h>"}
            where = "src/hod/platform/wincompat.h doesn't have it: add it there, or a platform #if"
        for number, name in got:
            if name in allowed or name.rstrip("( ") in allowed or name.split()[-1].lstrip("(") in allowed:
                continue
            print(f"{rel}:{number}: {name}: not on other systems ({where})")
            found += 1
    for key, n in waiting.items():
        print(f"  waiting: {key} ({n} files): {WAITING[key]}")
    print(f"windows calls: {files} files ({covered} on the compatibility windows.h), {found} outside a platform #if")
    return 1 if found or not files else 0


if __name__ == "__main__":
    sys.exit(main())
