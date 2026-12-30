"""Build OpenSSL's libcrypto, which GameNetworkingSockets uses off Windows (docs/research/PLATFORMS_PLAN.md G6).
Normal priority.

usage: py -3 -I tools/recompfork/build_openssl.py [--target android-arm64] [--out DIR] [--jobs N] [--keep]

Only for Android, with the NDK in toolchain\\ (fork_env.ndk_dir). A build on Linux or a Mac runs OpenSSL's own
Configure and make there and puts the two things below in the same place.
Source (git-ignored): the one recomps/hodfork/downloads/openssl-*/openssl-*.tar.gz. Nothing here downloads.
Output: recomps/hodfork/openssl-out/<target> with include/ and lib/libcrypto.a, where build_gns.py looks.
On a Windows PC the build runs in a folder under TEMP, as OpenSSL's Makefile can't handle this project's path with
spaces, with the Perl of Git for Windows and the make of the NDK. --keep leaves that folder there.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fork_env as fe  # noqa: E402

TARGETS = {"android-arm64": "android-arm64"}   # our target id: OpenSSL's
OPTIONS = ["no-shared", "no-tests", "no-apps", "no-docs", "no-module", "no-dso", "no-engine"]
# Git for Windows' Perl lacks core modules that OpenSSL's Configure loads and hardly uses.
PERL_MODULES = {"IPC/Cmd.pm": r"""package IPC::Cmd;
use Exporter 'import';
our @EXPORT_OK = qw(can_run);
sub can_run {
  my $n = shift;
  return $n if $n =~ m|/| && -x $n;
  for my $d (split /:/, $ENV{PATH}) {
    for my $e ('', '.exe') { return "$d/$n$e" if -f "$d/$n$e" && -x _; }
  }
  return;
}
1;
""", "Pod/Usage.pm": r"""package Pod::Usage;
use Exporter 'import';
our @EXPORT = qw(pod2usage);
sub pod2usage { die "usage\n" }
1;
"""}


def git_usr():
    """The usr folder of Git for Windows (bash, Perl)."""
    git = shutil.which("git") or ""
    for top in (os.path.dirname(os.path.dirname(git)), os.path.dirname(os.path.dirname(os.path.dirname(git))),
                r"C:\Program Files\Git"):
        if top and os.path.isfile(os.path.join(top, "usr", "bin", "perl.exe")):
            return os.path.join(top, "usr")
    return None


def posix(path):
    return subprocess.run([os.path.join(git_usr(), "bin", "cygpath.exe"), "-u", path], capture_output=True, text=True,
                          check=True).stdout.strip()


def link(new, to):
    """A folder that is another one under a path without spaces (a junction: needs no rights)."""
    import _winapi
    _winapi.CreateJunction(to, new)


def source():
    found = glob.glob(os.path.join(fe.FORK, "downloads", "openssl-*", "openssl-*.tar.gz"))
    if len(found) != 1:
        sys.exit("error: need one recomps/hodfork/downloads/openssl-*/openssl-*.tar.gz, found %d" % len(found))
    return found[0]


def build(target, out, jobs, top):
    with tarfile.open(source()) as t:
        t.extractall(top, filter="data")
    src = glob.glob(os.path.join(top, "openssl-*"))[0]
    link(os.path.join(top, "ndk"), fe.ndk_dir())
    for name, text in PERL_MODULES.items():
        path = os.path.join(top, "perl", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    ndk = posix(os.path.join(top, "ndk"))
    host = "/prebuilt/windows-x86_64/bin"
    env = dict(os.environ, ANDROID_NDK_ROOT=ndk, PERL5LIB=posix(os.path.join(top, "perl")))
    configure = "perl Configure %s %s -D__ANDROID_API__=%d --prefix=/openssl --openssldir=/openssl" % (
        TARGETS[target], " ".join(OPTIONS), fe.ANDROID_API)
    # (CC here: the NDK's aarch64-linux-android29-clang is a shell script, one more process per file)
    # (PERL: the NDK's make turns PERL5LIB into a Windows path, which this Perl can't read)
    make = 'make -j%d CC="clang --target=aarch64-linux-android%d" PERL="perl -I../perl" ' % (jobs, fe.ANDROID_API)
    script = 'set -e; export PATH="%s/toolchains/llvm%s:%s%s:/usr/bin"; %s; %sbuild_generated; %slibcrypto.a' % (
        ndk, host, ndk, host, configure, make, make)
    if subprocess.run([os.path.join(git_usr(), "bin", "bash.exe"), "-c", script], cwd=src, env=env).returncode:
        sys.exit("error: OpenSSL's build failed")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(os.path.join(out, "lib"))
    shutil.copy2(os.path.join(src, "libcrypto.a"), os.path.join(out, "lib"))
    shutil.copytree(os.path.join(src, "include", "openssl"), os.path.join(out, "include", "openssl"),
                    ignore=shutil.ignore_patterns("*.in"))
    shutil.copy2(os.path.join(src, "LICENSE.txt"), out)


def main(argv=None):
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--target", choices=sorted(TARGETS), default="android-arm64")
    ap.add_argument("--out")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args(argv)
    if os.name != "nt":
        sys.exit("error: here, run OpenSSL's own Configure and make (see --help)")
    if fe.why_not(a.target):
        sys.exit("missing: " + fe.why_not(a.target))
    if not git_usr():
        sys.exit("missing: Git for Windows (its bash and Perl)")
    top = tempfile.mkdtemp(prefix="hodssl_")
    if " " in top:
        sys.exit("error: %s has a space in its path: set TEMP to a folder without one" % top)
    out = os.path.abspath(a.out or os.path.join(fe.FORK, "openssl-out", fe.GNS_DIRS[a.target]))
    try:
        build(a.target, out, a.jobs, top)
    finally:
        if a.keep:
            print("kept " + top)
        else:
            junction = os.path.join(top, "ndk")   # (the link goes first, so nothing can reach the NDK behind it)
            if os.path.lexists(junction):
                os.rmdir(junction)
            shutil.rmtree(top, ignore_errors=True)
    print("OPENSSL BUILD OK (%s): %s" % (a.target, out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
