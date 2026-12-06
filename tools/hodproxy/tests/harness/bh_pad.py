"""One virtual Xbox 360 pad (ViGEm, vgamepad under py -3.12) for in-stage input in behaviour-engine tests.
usage: py -3.12 bh_pad.py <command file>   prints "pad ready", then follows the file's new lines:
  tap <BTN> [ms]   press and let go (default 150 ms)    down <BTN> / up <BTN>   hold / let go    wait <ms>    quit
BTN: A B X Y START BACK LB RB UP DOWN LEFT RIGHT L3 R3. The pad unplugs when the script ends.
"""
import os
import sys
import time

import vgamepad as vg

B = vg.XUSB_BUTTON
BTN = {"A": B.XUSB_GAMEPAD_A, "B": B.XUSB_GAMEPAD_B, "X": B.XUSB_GAMEPAD_X, "Y": B.XUSB_GAMEPAD_Y,
       "START": B.XUSB_GAMEPAD_START, "BACK": B.XUSB_GAMEPAD_BACK, "LB": B.XUSB_GAMEPAD_LEFT_SHOULDER,
       "RB": B.XUSB_GAMEPAD_RIGHT_SHOULDER, "UP": B.XUSB_GAMEPAD_DPAD_UP, "DOWN": B.XUSB_GAMEPAD_DPAD_DOWN,
       "LEFT": B.XUSB_GAMEPAD_DPAD_LEFT, "RIGHT": B.XUSB_GAMEPAD_DPAD_RIGHT, "L3": B.XUSB_GAMEPAD_LEFT_THUMB, "R3": B.XUSB_GAMEPAD_RIGHT_THUMB}


def main():
    path = sys.argv[1]
    open(path, "a").close()
    pad = vg.VX360Gamepad()
    time.sleep(1.0)
    print("pad ready", flush=True)
    pos = os.path.getsize(path)
    while True:
        with open(path, encoding="utf-8") as f:
            f.seek(pos)
            new = f.read()
            pos = f.tell()
        for line in new.splitlines():
            w = line.split()
            if not w:
                continue
            print(">", line, flush=True)
            if w[0] == "quit":
                return
            if w[0] == "wait":
                time.sleep(int(w[1]) / 1000)
            elif w[0] == "tap":
                pad.press_button(button=BTN[w[1].upper()])
                pad.update()
                time.sleep((int(w[2]) if len(w) > 2 else 150) / 1000)
                pad.release_button(button=BTN[w[1].upper()])
                pad.update()
                time.sleep(0.1)
            elif w[0] in ("down", "up"):   # (hold / let go: a guard held while another button taps)
                if w[0] == "down":
                    pad.press_button(button=BTN[w[1].upper()])
                else:
                    pad.release_button(button=BTN[w[1].upper()])
                pad.update()
                time.sleep(0.05)
        time.sleep(0.05)


if __name__ == "__main__":
    main()
