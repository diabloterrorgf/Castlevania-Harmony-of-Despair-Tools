"""Google's Android Emulator in toolchain/android-sdk: several Android versions to try app packages (.apk) on.

    py -3 -I tools/android_emu.py list                      the devices, and which are running
    py -3 -I tools/android_emu.py start android13 [--window]   boots one (no window unless asked) and waits until it's up
    py -3 -I tools/android_emu.py install android13 app.apk    installs a package
    py -3 -I tools/android_emu.py shot android13 out.png       a screenshot
    py -3 -I tools/android_emu.py adb android13 shell ...      any other adb command
    py -3 -I tools/android_emu.py stop android13               shuts it down

Everything stays in toolchain/ (git-ignored): the SDK, the devices (android-avd) and the emulator's own settings
(android-home). adb runs on port 5038, so another adb on this PC is left alone. No driver is needed: the emulator uses
Windows' own hypervisor (WHPX). Checked 2026-12-16: android11 and android16 run arm64 code through Google's translation,
android13 runs x86_64 packages only. The translation says nothing about speed on a phone.
"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TC = os.path.join(ROOT, "toolchain")
SDK = os.path.join(TC, "android-sdk")
AVD = os.path.join(TC, "android-avd")
HOME = os.path.join(TC, "android-home")
DEVICES = {"android11": (30, 5580), "android13": (33, 5582), "android16": (36, 5584)}   # name: (API level, console port)
EMU = os.path.join(SDK, "emulator", "emulator.exe")
ADB = os.path.join(SDK, "platform-tools", "adb.exe")


def env():
    e = dict(os.environ)
    e.update(ANDROID_HOME=SDK, ANDROID_SDK_ROOT=SDK, ANDROID_AVD_HOME=AVD, ANDROID_USER_HOME=HOME,
             ANDROID_EMULATOR_HOME=HOME, ANDROID_ADB_SERVER_PORT="5038")
    return e


def make(name):
    """Writes the device's two settings files when they aren't there yet."""
    api, _ = DEVICES[name]
    folder = os.path.join(AVD, name + ".avd")
    image = "system-images/android-%d/google_apis/x86_64/" % api
    if not os.path.isdir(os.path.join(SDK, image)):
        raise SystemExit("no Android image for %s in %s" % (name, SDK))
    os.makedirs(folder, exist_ok=True)
    os.makedirs(HOME, exist_ok=True)
    ini = os.path.join(AVD, name + ".ini")
    if not os.path.isfile(ini):
        with open(ini, "w", encoding="utf-8", newline="\n") as f:
            f.write("avd.ini.encoding=UTF-8\npath=%s\npath.rel=avd/%s.avd\ntarget=android-%d\n" % (folder, name, api))
    cfg = os.path.join(folder, "config.ini")
    if not os.path.isfile(cfg):
        v = {"AvdId": name, "avd.ini.displayname": name, "avd.ini.encoding": "UTF-8", "abi.type": "x86_64",
             "hw.cpu.arch": "x86_64", "hw.cpu.ncore": "4", "hw.ramSize": "4096", "vm.heapSize": "512",
             "disk.dataPartition.size": "8G", "hw.gpu.enabled": "yes", "hw.gpu.mode": "host",
             "hw.lcd.width": "1080", "hw.lcd.height": "2400", "hw.lcd.density": "420", "hw.keyboard": "yes",
             "hw.mainKeys": "no", "image.sysdir.1": image, "tag.id": "google_apis", "tag.display": "Google APIs",
             "PlayStore.enabled": "no", "fastboot.forceColdBoot": "yes", "target": "android-%d" % api}
        with open(cfg, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join("%s=%s\n" % kv for kv in v.items()))


def adb(name, *args, **kw):
    return subprocess.run([ADB, "-s", "emulator-%d" % DEVICES[name][1]] + list(args), env=env(), **kw)


def booted(name):
    try:
        r = adb(name, "shell", "getprop", "sys.boot_completed", capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:   # (up, but it answers nothing any more)
        return False
    return r.returncode == 0 and r.stdout.strip() == "1"


def start(name, window=False, wait=300):
    if booted(name):
        print(name, "is running already")
        return
    make(name)
    cmd = [EMU, "-avd", name, "-port", str(DEVICES[name][1]), "-no-snapshot", "-no-boot-anim", "-no-metrics"]
    if not window:
        cmd += ["-no-window", "-no-audio"]
    log = open(os.path.join(AVD, name + ".log"), "w")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | (0 if window else subprocess.CREATE_NO_WINDOW)
    p = subprocess.Popen(cmd, env=env(), stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags)
    end = time.time() + wait
    while time.time() < end:
        if p.poll() is not None:
            raise SystemExit("the emulator ended with code %d: see %s" % (p.returncode, log.name))
        if booted(name):
            print("%s is up after %d s" % (name, wait - (end - time.time())))
            return
        time.sleep(2)
    raise SystemExit("%s did not finish booting in %d s (it is still running): see %s" % (name, wait, log.name))


def main(a):
    if not a or a[0] not in ("list", "start", "install", "shot", "adb", "stop"):
        raise SystemExit(__doc__)
    if a[0] == "list":
        for n, (api, _) in DEVICES.items():
            print("%-10s API %d  %s" % (n, api, "running" if booted(n) else "off"))
        return 0
    if len(a) < 2 or a[1] not in DEVICES:
        raise SystemExit("name a device: " + ", ".join(DEVICES))
    op, name, rest = a[0], a[1], a[2:]
    if op == "start":
        start(name, "--window" in rest)
    elif op == "install":
        return adb(name, "install", "-r", *rest).returncode
    elif op == "shot":
        r = adb(name, "exec-out", "screencap", "-p", capture_output=True)
        if r.returncode or not r.stdout.startswith(b"\x89PNG"):
            raise SystemExit("no screenshot: " + r.stderr.decode("utf-8", "replace"))
        with open(rest[0], "wb") as f:
            f.write(r.stdout)
    elif op == "adb":
        return adb(name, *rest).returncode
    elif op == "stop":
        return adb(name, "emu", "kill").returncode
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
