"""One ViGEm X360 pad for the whole test slot (plugged once, never re-plugged).
usage: py -3.12 paddaemon.py [--port N]   (listens on 127.0.0.1:47615; lines: 'set A,R' / 'reset' / 'rsy F' / 'quit';
'ls X Y' / 'rs X Y': the left / right stick, -1..1, right and up positive; 'lines' -> 'lines ls rs', what this
daemon knows beyond the older ones, which answer 'ok' to anything;
'xinput' -> 'slot K', the XInput slot 1-4 Windows gave this pad (0: none yet), nothing pressed or released)
Each connection is served in its own thread (one pad, changed under a lock): a client that leaves its connection
open no longer locks every later client out [live 2026-12-06: a held connection made later connects refused]. A
connection ending releases the buttons it holds, never another's; 'quit' unplugs the pad and ends the daemon."""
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
HOLDER = [None]   # (the connection whose `set` / `rsy` holds now)
srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 47615))
srv.listen(8)
print("pad plugged, listening", flush=True)
stop = threading.Event()


def release(c=None):
    """All buttons up; c: only when that connection holds them (one that ends late must not end the next one's press)."""
    with LOCK:
        if c is None or HOLDER[0] is c:
            HOLDER[0] = None
            pad.reset()
            pad.update()


def xinput_slot():
    """The XInput slot (1-4) of this pad, as the ViGEm bus tells it; 0 while Windows has given it none."""
    import ctypes
    from vgamepad.win import vigem_client as vcli
    n = ctypes.c_ulong(99)
    with LOCK:
        rc = vcli.vigem_target_x360_get_user_index(pad._busp, pad._devicep, ctypes.byref(n))
    return n.value + 1 if rc == 0x20000000 and n.value < 4 else 0   # VIGEM_ERROR_NONE


def serve(c):
    try:
        f = c.makefile("rw")
        for line in f:
            w = line.split()
            if not w:
                continue
            if w[0] in ("GET", "POST", "PUT", "HEAD", "OPTIONS"):   # (a web page, not Game-sense)
                break
            if w[0] == "quit":
                stop.set()
                try:
                    srv.close()          # (wakes the accept loop)
                except OSError:
                    pass
                break
            if w[0] == "xinput":
                f.write("slot %d\n" % xinput_slot())
                f.flush()
                continue
            if w[0] == "lines":
                f.write("lines ls rs\n")
                f.flush()
                continue
            with LOCK:
                HOLDER[0] = c if w[0] in ("set", "rsy", "ls") and len(w) > 1 else None
                pad.reset()
                if w[0] == "rsy" and len(w) > 1:
                    pad.right_joystick_float(x_value_float=0.0, y_value_float=float(w[1]))
                if w[0] == "rs" and len(w) > 2:      # (the right stick on both axes, right and up positive)
                    pad.right_joystick_float(x_value_float=float(w[1]), y_value_float=float(w[2]))
                if w[0] == "ls" and len(w) > 2:      # (the left stick on both axes)
                    pad.left_joystick_float(x_value_float=float(w[1]), y_value_float=float(w[2]))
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
        release(c)


while not stop.is_set():
    try:
        c, _ = srv.accept()
    except OSError:
        break
    threading.Thread(target=serve, args=(c,), daemon=True).start()
release()
print("pad unplugged", flush=True)
