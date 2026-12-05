r"""Owed 288 (guest without records): run instance 2 with the 0.6.1 release's dxgi.dll while instance 1 keeps the new one.

Windows loads dxgi.dll from the exe's folder, so every Mod Loader instance of one game copy gets the same proxy
(recipes\cotm_online.md "288"). This helper gives instance 2 a game folder of its own:

  prepare  makes <dst> (default recomps\wrexxial\game_mi2) from <src> (default game_mi): big files (>= 1 MiB) are hard
           links (no disk use; read-only game files), small files are copies, *.log files and the top "user" folder
           (instance 1's profile and installed chapters) are left out, and dxgi.dll is the 0.6.1 release's
           (dist\original_0.6.1_assets\HoD-Editor-0.6.1-SUPERALPHA.zip). Run it AFTER the kit's installs and module
           builds (a file the Mod Loader replaces later would leave a stale link). --fresh removes an earlier <dst> first.
  swap     with the harness's instances up (gt_up --keep-up), finds instance 2's process by its command line
           (--user_data_root=...\instances\2\user), copies its command line, folder and environment, stops it by its PID
           and starts the same command from <dst>'s harmonyrecomp.exe. Prints the new PID: stop it by that PID (the old
           proxy may not put "Instance 2" in its window title, so title-based stops can't tell it from instance 1).
           Writes swap.json (old/new PID, command, the HOD_* variables) to --out.
  --dry-run  prints what would be done, changes nothing.

usage (py -3.12, which has psutil; -I):
  py -3.12 -I old_dxgi_inst2.py prepare [--src DIR] [--dst DIR] [--fresh] [--dry-run]
  py -3.12 -I old_dxgi_inst2.py swap [--dst DIR] [--out DIR] [--dry-run]"""
import json
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
GAMES = os.path.join(REPO, "recomps", "wrexxial")
SRC = os.path.join(GAMES, "game_mi")
DST = os.path.join(GAMES, "game_mi2")
ZIP = os.path.join(REPO, "dist", "original_0.6.1_assets", "HoD-Editor-0.6.1-SUPERALPHA.zip")
ZIP_DXGI = "HoD Editor Files/tools/bin/hodproxy/dxgi.dll"
OUT = os.path.join(REPO, "work", "catacombs_online_kit")
LINK_MIN = 1 << 20
SKIP_TOP = {"user"}


def plan_tree(src):
    """[(kind, rel)] for every file of src: kind 'link' or 'copy'; dxgi.dll, *.log and the top user folder left out."""
    out = []
    for root, dirs, files in os.walk(src):
        rel_root = os.path.relpath(root, src)
        if rel_root == ".":
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_TOP]
        for f in files:
            rel = os.path.normpath(os.path.join(rel_root, f))
            if f.lower().endswith(".log") or rel.lower() == "dxgi.dll":
                continue
            size = os.path.getsize(os.path.join(root, f))
            out.append(("link" if size >= LINK_MIN else "copy", rel))
    return out


def prepare(src, dst, fresh, dry, zip_path=ZIP):
    if not os.path.isfile(os.path.join(src, "harmonyrecomp.exe")):
        raise SystemExit("not a game copy: %s" % src)
    a, b = os.path.normcase(os.path.abspath(src)), os.path.normcase(os.path.abspath(dst))
    if a == b or a.startswith(b.rstrip("\\/") + os.sep) or b.startswith(a.rstrip("\\/") + os.sep):
        raise SystemExit("src and dst must be separate folders (neither inside the other)")
    with zipfile.ZipFile(zip_path) as z:
        old = z.read(ZIP_DXGI)
    items = plan_tree(src)
    n_link = sum(1 for k, _ in items if k == "link")
    print("%s -> %s: %d hard links, %d copies, dxgi.dll from %s (%d bytes)" % (
        src, dst, n_link, len(items) - n_link, os.path.basename(zip_path), len(old)))
    if dry:
        return 0
    if os.path.exists(dst):
        if not fresh:
            raise SystemExit("%s exists: pass --fresh to remake it" % dst)
        if os.path.basename(os.path.normpath(dst)).lower() == os.path.basename(os.path.normpath(src)).lower():
            raise SystemExit("refusing to remove a folder named like the source")
        shutil.rmtree(dst)   # (hard links: removes only this folder's names; the source's files stay)
    for kind, rel in items:
        s, d = os.path.join(src, rel), os.path.join(dst, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if kind == "link":
            os.link(s, d)
        else:
            shutil.copy2(s, d)
    os.makedirs(os.path.join(dst, "user"), exist_ok=True)
    with open(os.path.join(dst, "dxgi.dll"), "wb") as f:
        f.write(old)
    print("made", dst)
    return 0


def _instance_proc(n):
    import psutil
    want = ("\\instances\\%d\\user" % n).lower()
    found = []
    for p in psutil.process_iter(["name", "cmdline"]):
        if (p.info["name"] or "").lower() != "harmonyrecomp.exe":
            continue
        cmd = p.info["cmdline"] or []
        if any(a.lower().startswith("--user_data_root=") and a.lower().rstrip("\\/").endswith(want) for a in cmd):
            found.append(p)
    if len(found) != 1:
        raise SystemExit("instance %d: %d matching game processes (want 1)" % (n, len(found)))
    return found[0]


def swap(dst, out, dry):
    import psutil
    exe = os.path.join(dst, "harmonyrecomp.exe")
    if not os.path.isfile(exe) or not os.path.isfile(os.path.join(dst, "dxgi.dll")):
        raise SystemExit("%s is not prepared: run prepare first" % dst)
    with zipfile.ZipFile(ZIP) as z:
        if open(os.path.join(dst, "dxgi.dll"), "rb").read() != z.read(ZIP_DXGI):
            raise SystemExit("%s\\dxgi.dll is not the 0.6.1 release's: run prepare --fresh" % dst)
    p = _instance_proc(2)
    cmd, env, cwd = p.cmdline(), p.environ(), p.cwd()
    new_cmd = [exe] + cmd[1:]
    new_cwd = dst if os.path.normcase(cwd) == os.path.normcase(os.path.dirname(cmd[0])) else cwd
    hod = {k: v for k, v in env.items() if k.upper().startswith("HOD_")}
    # The 0.6.1 proxy has no instance support (no HOD_INSTANCE_DIR redirect of the settings file): the game would read
    # <dst>\harmonyrecomp.toml, instance 1's copy (same online name and ports). Put instance 2's own file there.
    inst_toml = os.path.join(hod.get("HOD_INSTANCE_DIR", ""), "harmonyrecomp.toml")
    dst_toml = os.path.join(dst, "harmonyrecomp.toml")
    if not hod.get("HOD_INSTANCE_DIR") or not os.path.isfile(inst_toml):
        raise SystemExit("instance 2 has no HOD_INSTANCE_DIR settings file: %s" % inst_toml)
    if os.path.isfile(dst_toml) and os.stat(dst_toml).st_nlink > 1:
        raise SystemExit("%s is a hard link: refusing to write it (run prepare --fresh)" % dst_toml)
    print("instance 2: pid %d, %s" % (p.pid, " ".join(cmd)))
    print("  new: %s (cwd %s)" % (" ".join(new_cmd), new_cwd))
    print("  settings: %s -> %s" % (inst_toml, dst_toml))
    print("  HOD_ variables:", json.dumps(hod)[:600])
    if dry:
        return 0
    shutil.copyfile(inst_toml, dst_toml)
    p.kill()
    try:
        p.wait(15)
    except psutil.TimeoutExpired:
        raise SystemExit("instance 2 (pid %d) did not stop" % p.pid)
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    q = subprocess.Popen(new_cmd, cwd=new_cwd, env=env, creationflags=flags, close_fds=True)
    os.makedirs(out, exist_ok=True)
    rec = {"old_pid": p.pid, "new_pid": q.pid, "cmd": new_cmd, "cwd": new_cwd, "hod_env": hod}
    with open(os.path.join(out, "swap.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1)
    print("started instance 2 from %s: pid %d (stop it by this pid)" % (dst, q.pid))
    return 0


def main(argv):
    if not argv or argv[0] not in ("prepare", "swap"):
        raise SystemExit(__doc__)
    get = lambda k, d: argv[argv.index(k) + 1] if k in argv else d
    dry = "--dry-run" in argv
    if argv[0] == "prepare":
        return prepare(get("--src", SRC), get("--dst", DST), "--fresh" in argv, dry)
    return swap(get("--dst", DST), get("--out", OUT), dry)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
