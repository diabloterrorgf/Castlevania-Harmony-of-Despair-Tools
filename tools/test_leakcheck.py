"""leakcheck.py: a folder of the Windows PC is found in every spelling, also when the check runs on Linux (WSL packaging).
   py -3 tools/test_leakcheck.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import leakcheck

ms = leakcheck.marks(["C:/Users/Some Body"])
for text in (r"C:\Users\Some Body\x", "c:/users/some body/x", r'"C:\\Users\\Some Body\\x"'):
    for enc in ("utf-8", "utf-16-le"):
        assert leakcheck.names_user(text.encode(enc), ms), (text, enc)
assert not leakcheck.names_user(rb"C:\Users\Other\x", ms)
if os.name != "nt":
    assert leakcheck.names_user(b"/mnt/c/Users/Some Body/x", leakcheck.marks(["/mnt/c/Users/Some Body"]))
print("ok")
