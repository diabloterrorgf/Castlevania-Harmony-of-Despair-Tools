"""Tests for netplay_toml (temp tomls only): py -3.12 tools/hodlib/test_netplay_toml.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import netplay_toml as N  # noqa: E402


def rd(p):
    return open(p, "rb").read()


def main():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "harmonyrecomp.toml")
        # missing file: created
        w = N.set_netplay(p, True, "Tester", "")
        assert w == {"netplay_enabled": "true", "netplay_name": '"Tester"', "netplay_server": '""'}, w
        assert rd(p) == b'netplay_enabled = true\nnetplay_name = "Tester"\nnetplay_server = ""\n'
        # existing: replace in place, repeats dropped, other keys kept, table untouched, CRLF + BOM kept
        open(p, "wb").write(b'\xef\xbb\xbffullscreen = false\r\nnetplay_enabled = false\r\nnetplay_enabled = false\r\n'
                            b'[video]\r\nnetplay_name = "keep"\r\n')
        N.set_netplay(p, True, "A" * 40)
        got = rd(p)
        assert got.startswith(b"\xef\xbb\xbf") and b"\r\n" in got and b"\n" not in got.replace(b"\r\n", b"")
        assert got.count(b"netplay_enabled") == 1 and b"netplay_enabled = true" in got
        assert b'netplay_name = "%s"\r\n[video]' % (b"A" * 15) in got, got   # new key before the table
        assert b'[video]\r\nnetplay_name = "keep"' in got
        assert b"netplay_server" not in got       # None leaves the key alone
        # quoting and control characters
        assert N.clean_name('a"b\x01c') == 'a"bc' and N.clean_name("") == "Player"
        N.set_netplay(p, False, 'x"y')
        assert b'netplay_name = "x\\"y"' in rd(p) and b"netplay_enabled = false" in rd(p)
        # the install is refused, nothing written
        inst = os.path.join(d, "inst")
        os.makedirs(inst)
        q = os.path.join(inst, "harmonyrecomp.toml")
        try:
            N.set_netplay(q, True, protect=[os.path.join(inst, "harmonyrecomp.exe")])
            raise SystemExit("not refused")
        except ValueError:
            pass
        assert not os.path.exists(q)
    print("netplay_toml: ok")


if __name__ == "__main__":
    main()
