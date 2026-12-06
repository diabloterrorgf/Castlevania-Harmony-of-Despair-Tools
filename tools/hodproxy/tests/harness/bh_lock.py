"""The shared computer-test lock (C:\\Users\\<you>\\Desktop\\COMPUTER_TEST_LOCK.md), kept line endings as found.
  python -I bh_lock.py show | take <minutes> | release
take: only when the holder is "none" or its expected end is more than 15 minutes past; prints TAKEN or BUSY."""
import datetime
import re
import sys

PATH = r"C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md"
ME = "HoD proxy behaviour proof (proof parts 1-3 game test, copy game_bhproof)"


def read():
    b = open(PATH, "rb").read()
    nl = "\r\n" if b"\r\n" in b else "\n"
    lines = b.decode("utf-8").split(nl)
    i = lines.index("## Current holder")
    return nl, lines, i + 1


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    nl, lines, at = read()
    holder = lines[at]
    if cmd == "show":
        print(holder)
        return
    now = datetime.datetime.now()
    if cmd == "take":
        free = holder.strip() == "none"
        m = re.search(r"expected end (\d\d):(\d\d)", holder)
        if not free and m:
            end = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
            if end - now > datetime.timedelta(hours=12):
                end -= datetime.timedelta(days=1)
            free = now - end > datetime.timedelta(minutes=15)
        if not free:
            print("BUSY:", holder)
            return
        end = now + datetime.timedelta(minutes=int(sys.argv[2]) if len(sys.argv) > 2 else 45)
        lines[at] = "%s (since %s, expected end %s KST)" % (ME, now.strftime("%Y-%m-%d %H:%M"), end.strftime("%H:%M"))
    elif cmd == "release":
        if not lines[at].startswith(ME):
            print("not mine:", lines[at])
            return
        lines[at] = "none"
    open(PATH, "wb").write(nl.join(lines).encode("utf-8"))
    nl2, lines2, at2 = read()
    print("TAKEN" if cmd == "take" and lines2[at2].startswith(ME) else "RELEASED" if cmd == "release" else "?", lines2[at2])


if __name__ == "__main__":
    main()
