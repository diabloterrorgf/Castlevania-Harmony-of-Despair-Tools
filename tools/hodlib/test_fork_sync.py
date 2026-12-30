"""The proxy sync on an OpenHoD build (hodfork.json beside the exe; RECOMP_FORK_PLAN.md §4.3, phase F2): the HoD proxy is
never placed there, a stale one of ours is taken away (another program's dxgi.dll is left alone, and one kept as
dxgi.chain.dll goes back), Play's fast start goes the slow way, and the proxy's messages say why. A stock install
next to it still gets the proxy as before. Fake game folders and proxy files; the game is never started.
  .venv/Scripts/python.exe -I tools/hodlib/test_fork_sync.py"""
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import enemyproxy as ep  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def fake_pe():
    b = bytearray(0x400)
    b[0:2] = b"MZ"
    struct.pack_into("<I", b, 0x3C, 0x80)
    b[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<I", b, 0x80 + 8, 0x6AF3B5DA)
    struct.pack_into("<I", b, 0x80 + 24 + 56, 0x00D40000)
    return bytes(b)


def game(root, name, fork):
    gdir = os.path.join(root, name)
    exe = os.path.join(gdir, "harmonyrecomp.exe")
    write(exe, b"MZ fake exe importing rexruntime.dll")
    write(os.path.join(gdir, "rexruntime.dll"), fake_pe())
    if fork:
        write(os.path.join(gdir, ep.FORK_STAMP), b'{"hodfork": 1, "mod_host_api": 1}\n')
    return exe


def main():
    root = tempfile.mkdtemp(prefix="fork_sync_")
    saved = (ep.PROXY, ep._approved_path, ep._game_running)
    try:
        tools_proxy = os.path.join(root, "tools", "dxgi.dll")
        write(tools_proxy, ep.PROXY_MARK + b"\0tools build")
        ep.PROXY = tools_proxy
        ep._approved_path = lambda: os.path.join(root, "approved.json")
        ep._game_running = lambda e: False
        market = os.path.join(root, "market")
        os.makedirs(market)
        fork_exe = game(root, "fork", True)
        stock_exe = game(root, "stock", False)
        fdir, sdir = os.path.dirname(fork_exe), os.path.dirname(stock_exe)
        fdxgi, fchain = os.path.join(fdir, "dxgi.dll"), os.path.join(fdir, ep.CHAIN)

        check(ep.is_fork(fork_exe) and not ep.is_fork(stock_exe) and not ep.is_fork(None), "is_fork")
        check(ep.fork_note(stock_exe) == "" and "OpenHoD" in ep.fork_note(fork_exe), "fork_note")
        # the old stamp name (before the rename to OpenHoD) still makes a fork, with its api read
        old_exe = game(root, "forkold", True)
        old_dir = os.path.dirname(old_exe)
        os.replace(os.path.join(old_dir, ep.FORK_STAMP), os.path.join(old_dir, ep.FORK_STAMP_OLD))
        check(ep.is_fork(old_exe) and ep.fork_api(old_exe) == 1, "is_fork / fork_api: the old hodfork.json is still accepted")

        # Play's fast start: the stock install gets the proxy, the fork never does
        check(ep.prepare_fastplay(stock_exe, market) and ep.proxy_current(stock_exe), "stock: fast start places the proxy")
        check(ep.prepare_fastplay(fork_exe, market) is None, "fork: no fast start")
        check(not os.path.exists(fdxgi), "fork: no proxy placed by the fast start")
        check(not os.path.exists(os.path.join(fdir, ep.FOLDER, ep.KEEP)), "fork: no fastplay.keep left")

        # a keep file (Extended collision) wants the proxy: not on the fork
        write(os.path.join(fdir, ep.FOLDER, "collision-shapes.keep"), b"x")
        ep._SHA.clear()
        ep.sync(fork_exe, market)
        check(not os.path.exists(fdxgi), "fork: a keep file places no proxy")
        check(not ep.proxy_current(fork_exe), "fork: proxy_current is false")

        # a stale proxy of ours (left from before the fork, or copied over) is taken away
        write(fdxgi, ep.PROXY_MARK + b"\0an older build")
        ep._SHA.clear()
        ep.sync(fork_exe, market)
        check(not os.path.exists(fdxgi), "fork: a stale HoD proxy is taken away (keep file present)")
        os.remove(os.path.join(fdir, ep.FOLDER, "collision-shapes.keep"))
        write(fdxgi, ep.PROXY_MARK + b"\0tools build")   # (even the current build)
        ep._SHA.clear()
        ep.sync(fork_exe, market)
        check(not os.path.exists(fdxgi), "fork: the current HoD proxy is taken away too (nothing wanted)")

        # the proxy with another program's dxgi.dll kept as the chain: the other one goes back in its place
        write(fdxgi, ep.PROXY_MARK + b"\0tools build")
        write(fchain, b"MZ another program's dxgi")
        ep._SHA.clear()
        ep.sync(fork_exe, market)
        check(os.path.exists(fdxgi) and not ep.is_ours(fdxgi) and not os.path.exists(fchain),
              "fork: another program's dxgi.dll is put back from dxgi.chain.dll")
        # another program's dxgi.dll alone: left alone
        ep._SHA.clear()
        ep.sync(fork_exe, market)
        check(os.path.exists(fdxgi) and not ep.is_ours(fdxgi), "fork: another program's dxgi.dll stays")

        # a test asks for the proxy on the fork (hodmods/proxy-on-fork.keep): placed and kept like on stock
        os.remove(fdxgi)
        write(os.path.join(fdir, ep.FOLDER, ep.FORK_PROXY_KEEP), b"x")
        ep._SHA.clear()
        check(ep.prepare_fastplay(fork_exe, market) and ep.proxy_current(fork_exe),
              "fork + proxy-on-fork.keep: fast start places the proxy")
        ep._SHA.clear()
        ep.sync(fork_exe, market)
        check(ep.proxy_current(fork_exe) and ep.fork_note(fork_exe) == "", "fork + proxy-on-fork.keep: the proxy stays")
        os.remove(os.path.join(fdir, ep.FOLDER, ep.FORK_PROXY_KEEP))
        ep._SHA.clear()
        ep.sync(fork_exe, market)
        check(not ep.is_ours(fdxgi) if os.path.exists(fdxgi) else True, "fork: keep file gone, the proxy goes again")

        # the stock install keeps its proxy as before
        ep._SHA.clear()
        ep.sync(stock_exe, market)
        check(ep.proxy_current(stock_exe), "stock: the proxy stays")
    finally:
        ep.PROXY, ep._approved_path, ep._game_running = saved
        shutil.rmtree(root, ignore_errors=True)
    print("%s: %d failed" % ("FAIL" if FAILS else "PASS", len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
