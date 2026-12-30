"""Build HoD Tools.exe: the window that shows the level editor and the Mod Loader without a browser (tools/host).

  python tools/build_host.py [--out work/host]

Needs Visual Studio's C++ compiler (Build Tools 2022 or later) and the WebView2 SDK in toolchain/webview2/<version>/
(Microsoft's NuGet package Microsoft.Web.WebView2; only its headers and static loader are used). The exe links the C
runtime and the WebView2 loader statically: players need nothing but Windows 10/11, which carries the WebView2 runtime.
Its icon is OpenHoD's (tools/recompfork/icon). make_package.py puts it at the package's top, next to "HoD Editor Files".
"""
import argparse
import glob
import os
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
HOST = os.path.join(TOOLS, "host")
EXE_NAME = "HoD Tools.exe"


def vcvars():
    vswhere = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Microsoft Visual Studio",
                           "Installer", "vswhere.exe")
    roots = []
    if os.path.isfile(vswhere):
        for extra in (["-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"], []):
            out = subprocess.run([vswhere, "-products", "*", "-latest", *extra, "-property", "installationPath"],
                                 capture_output=True, text=True).stdout.splitlines()   # (paths hold spaces)
            roots += [r.strip() for r in out if r.strip()]
    for r in roots:
        p = os.path.join(r, "VC", "Auxiliary", "Build", "vcvars64.bat")
        if os.path.isfile(p):
            return p
    raise SystemExit("Visual Studio's C++ build tools were not found (install Build Tools for Visual Studio 2022)")


def webview2_sdk():
    found = sorted(glob.glob(os.path.join(ROOT, "toolchain", "webview2", "*", "build", "native")))
    if not found:
        raise SystemExit("the WebView2 SDK is not in toolchain/webview2/<version>/ (Microsoft.Web.WebView2 from nuget.org)")
    return found[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "work", "host"))
    a = ap.parse_args()
    sys.path.insert(0, TOOLS)
    from hodlib.version import NAME, NUMERIC, VERSION
    sdk = webview2_sdk()
    os.makedirs(a.out, exist_ok=True)
    nums = NUMERIC.replace(".", ",")
    rc = os.path.join(a.out, "hodtools_host.rc")
    with open(rc, "w", encoding="utf-8") as f:   # (version information shown in the file's properties)
        f.write('#include <winver.h>\n1 ICON "%s"\n' % os.path.join(TOOLS, "recompfork", "icon", "openhod.ico").replace("\\", "\\\\"))
        f.write('1 VERSIONINFO\nFILEVERSION %s\nPRODUCTVERSION %s\nFILEOS VOS_NT_WINDOWS32\n'
                'FILETYPE VFT_APP\nBEGIN\n BLOCK "StringFileInfo"\n BEGIN\n  BLOCK "040904B0"\n  BEGIN\n'
                '   VALUE "CompanyName", "HoD Map Editor"\n   VALUE "FileDescription", "%s"\n'
                '   VALUE "FileVersion", "%s"\n   VALUE "ProductName", "%s"\n   VALUE "ProductVersion", "%s"\n'
                '   VALUE "OriginalFilename", "%s"\n  END\n END\n BLOCK "VarFileInfo"\n BEGIN\n'
                '  VALUE "Translation", 0x409, 1200\n END\nEND\n' % (nums, nums, NAME, VERSION, NAME, VERSION, EXE_NAME))
    exe = os.path.join(a.out, EXE_NAME)
    res = os.path.join(a.out, "hodtools_host.res")
    libs = ("WebView2LoaderStatic.lib user32.lib gdi32.lib ole32.lib oleaut32.lib shell32.lib shlwapi.lib comctl32.lib "
            "ws2_32.lib advapi32.lib version.lib")
    script = (
        'call "%s" >nul\r\n'
        'rc /nologo /c65001 /fo "%s" "%s" || exit /b 1\r\n'
        'cl /nologo /utf-8 /EHsc /std:c++17 /O2 /MT /W3 /DUNICODE /D_UNICODE /DHOD_VERSION=L\\"%s\\" /I "%s" /Fo"%s\\\\" '
        '"%s" "%s" /link /SUBSYSTEM:WINDOWS /MANIFEST:EMBED /MANIFESTINPUT:"%s" /LIBPATH:"%s" %s /OUT:"%s" || exit /b 1\r\n'
        % (vcvars(), res, rc, VERSION, os.path.join(sdk, "include"), a.out, os.path.join(HOST, "hodtools_host.cpp"), res,
           os.path.join(HOST, "hodtools_host.manifest"), os.path.join(sdk, "x64"), libs, exe))
    bat = os.path.join(a.out, "build_host.cmd")
    with open(bat, "w", encoding="mbcs" if os.name == "nt" else "utf-8", newline="") as f:
        f.write(script)
    r = subprocess.call(["cmd", "/c", bat], cwd=a.out)
    if r or not os.path.isfile(exe):
        raise SystemExit("building %s failed (exit %d)" % (EXE_NAME, r))
    print("built %s (%.0f KB)" % (exe, os.path.getsize(exe) / 1024))


if __name__ == "__main__":
    main()
