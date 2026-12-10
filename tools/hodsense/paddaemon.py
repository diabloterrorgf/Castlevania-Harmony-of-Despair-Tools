"""One ViGEm X360 pad for the whole test slot (plugged once, never re-plugged).
usage: py -3.12 paddaemon.py   (listens on 127.0.0.1:47615; lines: 'set A,R' / 'reset' / 'rsy F' / 'quit')
Each connection is served in its own thread (one pad, changed under a lock): a client that leaves its connection
open no longer locks every later client out [live 2026-12-06: a held connection made later connects refused]. A
connection ending releases the buttons; 'quit' unplugs the pad and ends the daemon."""
import socket
import threading

import os
import sys

# (checked before anything is plugged: nothing here installs, repairs or starts a driver or a package)
if os.name == "nt":
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\ViGEmBus"))
    except OSError:
        sys.exit("ViGEmBus isn't installed: install it yourself from the ViGEmBus releases page, then run again")
try:
    import vgamepad as vg
except ImportError:
    sys.exit("vgamepad is missing for this Python (%s): install it there yourself (pip install vgamepad), then run "
             "again. Nothing installs it for you." % sys.executable)

Bt = vg.XUSB_BUTTON
BTN = {"A": Bt.XUSB_GAMEPAD_A, "B": Bt.XUSB_GAMEPAD_B, "X": Bt.XUSB_GAMEPAD_X, "Y": Bt.XUSB_GAMEPAD_Y,
       "RB": Bt.XUSB_GAMEPAD_RIGHT_SHOULDER, "LB": Bt.XUSB_GAMEPAD_LEFT_SHOULDER, "R": Bt.XUSB_GAMEPAD_DPAD_RIGHT,
       "L": Bt.XUSB_GAMEPAD_DPAD_LEFT, "D": Bt.XUSB_GAMEPAD_DPAD_DOWN, "U": Bt.XUSB_GAMEPAD_DPAD_UP,
       "START": Bt.XUSB_GAMEPAD_START, "BACK": Bt.XUSB_GAMEPAD_BACK, "LS": Bt.XUSB_GAMEPAD_LEFT_THUMB,
       "RS": Bt.XUSB_GAMEPAD_RIGHT_THUMB}
pad = vg.VX360Gamepad()
pad.reset()
pad.update()
LOCK = threading.Lock()
srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", 47615))
srv.listen(8)
print("pad plugged, listening", flush=True)
stop = threading.Event()


def release():
    with LOCK:
        pad.reset()
        pad.update()


def serve(c):
    try:
        f = c.makefile("rw")
        for line in f:
            w = line.split()
            if not w:
                continue
            if w[0] == "quit":
                stop.set()
                try:
                    srv.close()          # (wakes the accept loop)
                except OSError:
                    pass
                break
            with LOCK:
                pad.reset()
                if w[0] == "rsy" and len(w) > 1:
                    pad.right_joystick_float(x_value_float=0.0, y_value_float=float(w[1]))
                if w[0] == "set" and len(w) > 1:
                    for b in w[1].split(","):
                        if b in BTN:
                            pad.press_button(button=BTN[b])
                        elif b == "LT":
                            pad.left_trigger(value=255)
                        elif b == "RT":
                            pad.right_trigger(value=255)
                        elif b == "LSU":     # (left stick full up: Julius's whip swing needs the stick, not the d-pad)
                            pad.left_joystick_float(x_value_float=0.0, y_value_float=1.0)
                pad.update()
            f.write("ok\n")
            f.flush()
    except (OSError, ValueError) as e:      # (a client gone mid-line: that connection ends, the daemon stays)
        print("connection ended: %s" % e, flush=True)
    finally:
        try:
            c.close()
        except OSError:
            pass
        release()


while not stop.is_set():
    try:
        c, _ = srv.accept()
    except OSError:
        break
    threading.Thread(target=serve, args=(c,), daemon=True).start()
release()
print("pad unplugged", flush=True)
