"""sync_behaviour.py: line endings don't count as a difference, and a copy keeps its own.

py -3 -I tools/recompfork/test_sync_behaviour.py
"""
import contextlib
import io
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sync_behaviour as sb


def run(*args):
    old, sys.argv = sys.argv, ["sync_behaviour.py", *args]
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return sb.main()
    finally:
        sys.argv = old


def main():
    assert sb.same(b"a\r\nb\r\n", b"a\nb\n") and not sb.same(b"a\nc\n", b"a\nb\n")
    assert not sb.same(b"\0\r\n", b"\0\n")
    assert sb.keeping_endings(b"x\r\n", b"a\nb\n") == b"a\r\nb\r\n"
    assert sb.keeping_endings(b"x\n", b"a\r\nb\r\n") == b"a\nb\n"
    assert sb.keeping_endings(None, b"a\n") == b"a\n" and sb.keeping_endings(b"x\r\n", b"\0\n") == b"\0\n"

    # (one commit for the whole test: another session's commit in between would change the manifest's source commit)
    real = sb.git
    head = real("rev-parse", "HEAD").decode().strip()
    sb.git = lambda *a: real(*(head + x[4:] if x == "HEAD" or x.startswith("HEAD:") else x for x in a))
    with tempfile.TemporaryDirectory() as tmp:
        fork = Path(tmp)
        (fork / "src" / "hod").mkdir(parents=True)
        (fork / "src" / "hod" / "host.cpp").write_bytes(b"")
        assert run(tmp) == 0 and run(tmp, "--check") == 0
        files = [p for p in (fork / sb.DEST).rglob("*") if p.is_file()]
        for p in files:   # (a CRLF worktree of the same commit)
            p.write_bytes(sb.lf(p.read_bytes()).replace(b"\n", b"\r\n"))
        before = {p: p.read_bytes() for p in files}
        assert run(tmp, "--check") == 0, "CRLF copies must pass"
        assert run(tmp) == 0 and all(p.read_bytes() == d for p, d in before.items()), "a re-sync rewrites nothing"
        h = fork / sb.DEST / "hodproxy" / "hub.h"
        h.write_bytes(h.read_bytes() + b"// stale\r\n")
        assert run(tmp, "--check") == 1, "a real difference must fail"
        assert run(tmp) == 0 and run(tmp, "--check") == 0
        assert h.read_bytes() == before[h], "the replaced file keeps its CRLF"
    print("test_sync_behaviour: ok")


if __name__ == "__main__":
    main()
