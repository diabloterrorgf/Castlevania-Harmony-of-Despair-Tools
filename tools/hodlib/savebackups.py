"""Save backups before every game start, and the level editor Play's put-back of the save.

Every start from the Mod Loader (launch_game) and every Play in the level editor first copies every profile's save
folder to loader_data/save_backups/<YYYYmmdd-HHMMSS>_start_<id> (or _play_<id>), with hodmods.Mods.backup_saves.
These automatic backups, start and play counted together, are pruned to the player's setting (loader_data/
save_backups.json {"keep": N}; default 10, 1..100), oldest first. Backups made for a reason are never counted or
pruned: a game mod that backs up saves as it goes on (<time>_<mod id>_<id>), a chapter's records cleared
(savedata_*.dat), an imported save. They are one-off copies the player may want long after, and few. A start or Play
backup also holds the mod save data next to the saves (<content root>/hodmods: the behaviour mods' stores
<uuid32>-SAVES and the save remap's _profiles/<XUID>/numbers.json, which must match the save it numbers) in
<backup>/_mod_save_data; only those folders are copied (everything else in hodmods, such as store.lock and the
stores' own _backups, is left out). A start whose saves and mod save data are byte-identical to the newest automatic
backup makes none (refused Starts pressed again and again never push the older backups out).

Play never leaves a permanent change in the save: play_begin() backs up and writes play_pending.json before the game
starts; once the game has closed, play_restore() makes each save folder byte-identical to the backup (changed and
missing files copied back, new files, folders and whole new save folders removed). The save as the game left it is
kept in <backup>/_after_play first, so nothing is ever lost. Plain file copies around the game's lifetime: no proxy or
game hooks. A pending file left by an editor that died mid-Play is restored at the next Play, the next editor start or
the next Mod Loader Start (the game closed), and the caller tells the player.
"""
import filecmp
import glob
import json
import os
import re
import shutil
import time
import uuid

from hodlib import gamepaths, saveio

KEEP_DEFAULT = 10
KEEP_MIN, KEEP_MAX = 1, 100
FOLDER = "save_backups"
SETTINGS = "save_backups.json"     # (in loader_data: config.json is rewritten whole by the setup dialog)
PENDING = "play_pending.json"      # (in save_backups: the Play whose save is not put back yet)
LOCK = "play_restore.lock"
AFTER = "_after_play"              # (in a Play backup: the save as the game left it, before the put-back)
LATE = "put_back_late.txt"         # (in _after_play: the player may have gone on in this save; such a backup is never pruned)
MOD_DATA = "_mod_save_data"        # (in a backup: <content root>/hodmods's save data, modstores.py)
MOD_FOLDER, MOD_PROFILES, MOD_SUFFIX = "hodmods", "_profiles", "-SAVES"   # (modstores.FOLDER, PROFILES, SAVES_SUFFIX)
MOD_CHARACTERS = "_characters"   # (rows of characters whose mod isn't known: charsave.FALLBACK)
MOD_SAVE_EXT = "_save_ext"   # (what an OpenHoD save made stock kept aside: a Play's conversion takes it, saveconvert.py)
MOD_CHAPTERS = "_chapters"   # (a folder for each profile in it: the records of levels 33 to 99 of a save of the old format, chapters.json)
LEVELS_MARK = "_chapters.saved"   # (in MOD_DATA: this backup has the profiles' _chapters folders, so one that isn't there had no records)
AUTO_RE = re.compile(r"^(\d{8}-\d{6})_(start|play)_[0-9a-f]{4}$")
STARTING = 120                     # seconds a live editor's Play may take to start the game (the Mod Loader waits)


class Busy(Exception):
    """The game runs: the save is put back once it has closed."""


def folder(data_dir):
    return os.path.join(data_dir, FOLDER)


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:6])
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else None
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- the setting and pruning
def keep_count(data_dir):
    """How many automatic (start and Play) backups are kept."""
    v = (_read_json(os.path.join(data_dir, SETTINGS)) or {}).get("keep", KEEP_DEFAULT)
    try:
        v = int(v)
    except (TypeError, ValueError):
        return KEEP_DEFAULT
    return min(KEEP_MAX, max(KEEP_MIN, v))


def set_keep(data_dir, n):
    """Store the setting (ValueError outside 1..100) and prune to it at once -> (n, [backups removed])."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        raise ValueError("the number of save backups must be a whole number") from None
    if not KEEP_MIN <= n <= KEEP_MAX:
        raise ValueError("keep between %d and %d save backups" % (KEEP_MIN, KEEP_MAX))
    s = _read_json(os.path.join(data_dir, SETTINGS)) or {}
    s["keep"] = n
    _write_json(os.path.join(data_dir, SETTINGS), s)
    return n, prune(data_dir, n)


def automatic(data_dir):
    """The automatic backups' folders, oldest first."""
    root = folder(data_dir)
    try:
        names = os.listdir(root)
    except OSError:
        return []
    out = []
    for n in names:
        p = os.path.join(root, n)
        if AUTO_RE.match(n) and os.path.isdir(p):
            try:
                t = os.path.getmtime(p)
            except OSError:
                t = 0
            out.append((n[:15], t, p))
    return [p for _s, _t, p in sorted(out)]


def prune(data_dir, keep=None):
    """Remove the oldest automatic backups beyond `keep` (the setting); a Play backup whose save is not put back yet
    is never removed, nor one that a late put-back filled (LATE), which isn't counted either. -> [folders removed]."""
    keep = keep_count(data_dir) if keep is None else keep
    pend = play_pending(data_dir) or {}
    protect = os.path.normcase(os.path.abspath(pend["backup"])) if pend.get("backup") else None
    autos = [p for p in automatic(data_dir) if not os.path.isfile(os.path.join(p, AFTER, LATE))]
    extra = len(autos) - keep
    gone = []
    for p in autos:
        if extra <= 0:
            break
        if protect and os.path.normcase(os.path.abspath(p)) == protect:
            continue
        saveio.rmtree(p, ignore_errors=True)
        if not os.path.exists(p):
            gone.append(p)
            extra -= 1
    return gone


def _empty_backup(data_dir, why):
    p = os.path.join(folder(data_dir), "%s_%s_%s" % (time.strftime("%Y%m%d-%H%M%S"), why, uuid.uuid4().hex[:4]))
    os.makedirs(p)
    return p


def mod_items(root):
    """The mod save data folders in <root>/hodmods: _profiles, every <uuid32>-SAVES, _save_ext, _characters, and _chapters/<XUID>."""
    base = os.path.join(root, MOD_FOLDER)
    try:
        names = os.listdir(base)
    except OSError:
        return []
    try:   # (what else is in _chapters is the loader's own)
        names += [MOD_CHAPTERS + "/" + n for n in os.listdir(os.path.join(base, MOD_CHAPTERS)) if re.match(r"[0-9A-Fa-f]{16}\Z", n)]
    except OSError:
        pass
    return sorted(n for n in names if (n in (MOD_PROFILES, MOD_SAVE_EXT, MOD_CHARACTERS) or n.upper().endswith(MOD_SUFFIX) or "/" in n)
                  and os.path.isdir(os.path.join(base, n)))


def backup_mod_data(root, dst):
    """The mod save data copied into <dst>/_mod_save_data -> [the folders copied]."""
    items = mod_items(root)
    for n in items:
        shutil.copytree(os.path.join(root, MOD_FOLDER, n), os.path.join(dst, MOD_DATA, n))
    os.makedirs(os.path.join(dst, MOD_DATA), exist_ok=True)
    with open(os.path.join(dst, MOD_DATA, LEVELS_MARK), "wb"):
        pass
    return items


def _files(top, skip=()):
    """{relative path with /: full path} of every file under top (first-level names in skip left out)."""
    out = {}
    for here, dirs, files in os.walk(top):
        if here == top:
            dirs[:] = [d for d in dirs if d not in skip]
        for f in files:
            full = os.path.join(here, f)
            out[os.path.relpath(full, top).replace("\\", "/")] = full
    return out


def same_as_backup(backup, root, found):
    """Whether the saves (found: [(save name, folder)]) and the mod save data under root are byte-identical to what
    this backup holds (its _after_play left out)."""
    want = {}
    for name, fold in found:
        pre = "/".join(_parts(name))
        want.update({pre + "/" + r: p for r, p in _files(fold).items()})
    for n in mod_items(root):
        want.update({"%s/%s/%s" % (MOD_DATA, n, r): p for r, p in _files(os.path.join(root, MOD_FOLDER, n)).items()})
    have = _files(backup, skip=(AFTER,))
    if have.pop(MOD_DATA + "/" + LEVELS_MARK, None) is None:   # (an older one doesn't say whether there were level records)
        return False
    if set(want) != set(have):
        return False
    try:
        return all(filecmp.cmp(want[k], have[k], shallow=False) for k in want)
    except OSError:
        return False


def backup_names(backup):
    """The save folders a backup holds (<xuid>/<title>/00000001/<save>, with /), from its own files."""
    return sorted(os.path.relpath(os.path.dirname(d), backup).replace("\\", "/") for d in
                  glob.glob(os.path.join(glob.escape(backup), "*", "*", "00000001", "*", "savedata.dat")))


# ---------------------------------------------------------------- the Mod Loader's Start
def start_backup(mods, cfg, data_dir, found=None):
    """Before a Mod Loader start: every profile's save folders backed up (with the mod save data next to them), the
    old automatic ones pruned -> the backup's folder, or None when the game has no save yet. found: [(save name,
    folder)] as the game is now; when the newest automatic backup already holds exactly that (and the same mod save
    data), no new one is made and that one is returned."""
    autos = automatic(data_dir)
    if found is not None and autos and found and same_as_backup(autos[-1], cfg["content_root"], found):
        return autos[-1]
    where = mods.backup_saves(cfg, "start")
    if where:
        backup_mod_data(cfg["content_root"], where)
    prune(data_dir)
    return where


# ---------------------------------------------------------------- the level editor's Play
def play_pending(data_dir):
    p = _read_json(os.path.join(folder(data_dir), PENDING))
    return p if p and p.get("id") and p.get("backup") and p.get("content_root") else None


def pid_alive(pid):
    try:
        from hodlib import procs
        return any(p == int(pid) for p, _exe in procs.processes())
    except (ImportError, TypeError, ValueError, OSError):
        return False


def _now_in(rec):
    """The folder a Play's save goes back to: the one it came from, or the new one in Documents when this Play's own game has taken its
    saves over since (hodlib/newnames.py: at its first start, or by an update). Never another copy's: the game chosen now doesn't count, and
    a new folder that was in use before the Play is somebody else's."""
    root, exe = rec["content_root"], rec.get("exe")
    if not exe or not rec.get("may_move"):
        return root
    from modloader import gamesettings
    new = os.path.join(gamepaths.user_folder(), gamepaths.buildtarget.SAVES)
    exe = gamepaths.game_exe(exe)
    if os.path.isfile(exe) and os.path.normcase(os.path.abspath(gamesettings.effective_save_folder(exe))) == os.path.normcase(os.path.abspath(new)):
        return new
    return root


def play_begin(mods, cfg, data_dir, found, pid=None):
    """Before Play starts the game: the saves backed up (an empty backup when there is none yet, so a save the game
    makes is removed again), play_pending.json written, old automatic backups pruned. found: [(save name, folder)] as
    the game is now (modloader.save_folders). -> the pending record."""
    where = mods.backup_saves(cfg, "play") if found else None
    where = where or _empty_backup(data_dir, "play")
    rec = {"id": uuid.uuid4().hex, "backup": where, "content_root": cfg["content_root"],
           "exe": cfg.get("exe"), "may_move": gamepaths.saves_may_move(cfg["content_root"]),
           "folders": backup_names(where), "pid": os.getpid() if pid is None else pid,
           "time": time.time(), "mod_data": backup_mod_data(cfg["content_root"], where)}
    _write_json(os.path.join(folder(data_dir), PENDING), rec)
    prune(data_dir)
    return rec


def starting(rec):
    """A Play that is still starting its game (its editor alive, begun moments ago): nobody else puts it back."""
    return bool(rec) and time.time() - float(rec.get("time") or 0) < STARTING and pid_alive(rec.get("pid"))


class _Lock:
    """One put-back at a time, across the editor's and the Mod Loader's processes (a lock file; one older than a
    minute is a dead process's)."""
    def __init__(self, data_dir, wait=30.0):
        self.path, self.wait = os.path.join(folder(data_dir), LOCK), wait

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        t0 = time.time()
        while True:
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.path) > 60:
                        os.remove(self.path)
                        continue
                except OSError:
                    continue
                if time.time() - t0 > self.wait:
                    raise OSError("another program is putting the save back (%s)" % self.path)
                time.sleep(0.1)

    def __exit__(self, *exc):
        try:
            os.remove(self.path)
        except OSError:
            pass


def _parts(name):
    return [p for p in name.replace("\\", "/").split("/") if p]


def _mirror(src, dst):
    """Make dst byte-identical to src: files and folders not in src removed, the others copied where they differ."""
    if not os.path.isdir(src):   # (never: a missing backup would empty the save)
        raise OSError("the backup folder %s is missing: the save was left as it is" % src)
    os.makedirs(dst, exist_ok=True)
    for here, dirs, files in os.walk(dst, topdown=False):
        rel = os.path.relpath(here, dst)
        other = os.path.normpath(os.path.join(src, rel))
        for f in files:
            if not os.path.isfile(os.path.join(other, f)):
                saveio.remove(os.path.join(here, f))
        for d in dirs:
            if not os.path.isdir(os.path.join(other, d)):
                saveio.rmtree(os.path.join(here, d))
    for here, _dirs, files in os.walk(src):
        rel = os.path.relpath(here, src)
        out = os.path.normpath(os.path.join(dst, rel))
        os.makedirs(out, exist_ok=True)
        for f in files:
            a, b = os.path.join(here, f), os.path.join(out, f)
            if os.path.isfile(b) and filecmp.cmp(a, b, shallow=False):
                continue
            tmp = "%s.%s.tmp" % (b, uuid.uuid4().hex[:6])
            try:
                with open(a, "rb") as was, open(tmp, "wb") as now:
                    shutil.copyfileobj(was, now)
                    now.flush()
                    os.fsync(now.fileno())   # (on the disk before it takes the save's place: a power cut)
                shutil.copystat(a, tmp)
                saveio.replace(tmp, b)
            finally:
                if os.path.exists(tmp):
                    saveio.remove(tmp)


def _same_tree(a, b):
    """Both folders hold the same files with the same bytes."""
    def files(root):
        return {os.path.relpath(os.path.join(h, f), root) for h, _d, fs in os.walk(root) for f in fs}
    names = files(a)
    return names == files(b) and all(filecmp.cmp(os.path.join(a, n), os.path.join(b, n), shallow=False) for n in names)


def _keep_after(cur, after, rel, late, again):
    """The folder `cur` as the game left it, kept as <after>/<rel>, whole or not at all. The first copy stays (a
    put-back cut short left a half restored folder), but a late one's next try may find a save the player has gone on
    in since: that goes to <after>/<again>/<rel> as well."""
    keep = os.path.join(after, *_parts(rel))
    if os.path.exists(keep):
        if not late or _same_tree(cur, keep):
            return
        keep = os.path.join(after, again, *_parts(rel))
    part = keep + ".part"
    if os.path.isdir(part):
        saveio.rmtree(part)
    shutil.copytree(cur, part)
    for i in range(20):   # (a virus scanner may hold a file of the new copy for a moment)
        try:
            os.rename(part, keep)
            return
        except PermissionError:
            if i == 19:
                raise
            time.sleep(0.1)


def play_restore(data_dir, found_now, only_id=None, game_running=None, late=True):
    """Put the save back as it was before a Play: every save folder byte-identical to its backup, a save folder the
    game made since removed, and the same for the mod save data (stores, numbers.json) (all of it kept in <backup>/_after_play first). found_now(content_root) -> [(save name,
    folder)] as the game is now; game_running() -> raises Busy while the game runs. only_id: only that Play's (a
    watcher whose Play was replaced does nothing). late: not right after that Play's game closed, so the player may have
    gone on in this save since (LATE); False: the Play's own editor, at once. -> {"backup", "restored": [names], "removed": [names], "after"},
    or None when no such Play is pending. A pending record whose backup is gone is dropped ({"missing": True})."""
    with _Lock(data_dir):
        rec = play_pending(data_dir)
        if not rec or (only_id and rec["id"] != only_id):
            return None
        if game_running and game_running():
            raise Busy("the game is running")
        pend_path = os.path.join(folder(data_dir), PENDING)
        backup, root = rec["backup"], _now_in(rec)
        if not os.path.isdir(backup):
            os.remove(pend_path)
            return {"backup": backup, "restored": [], "removed": [], "after": None, "missing": True}
        names = list(rec.get("folders") or [])
        now = [n.replace("\\", "/") for n, _f in found_now(root)]
        new = [n for n in now if n not in names]
        after = os.path.join(backup, AFTER)
        again = "_again_" + time.strftime("%y%m%d%H%M%S")
        for n in names + new:
            if os.path.isdir(os.path.join(root, *_parts(n))):
                _keep_after(os.path.join(root, *_parts(n)), after, n, late, again)
        mod_then, mod_now = list(rec.get("mod_data") or []), mod_items(root)
        mod_base = os.path.join(root, MOD_FOLDER)
        gone = [n for n in names if not os.path.isdir(os.path.join(backup, *_parts(n)))] + \
               [n for n in mod_then if not os.path.isdir(os.path.join(backup, MOD_DATA, n))]
        if gone:   # (checked before anything changes: the save is never half put back or emptied)
            raise OSError("the backup %s is missing %s: the save was left as it is" % (backup, ", ".join(gone)))
        for n in mod_now:
            _keep_after(os.path.join(mod_base, n), after, MOD_DATA + "/" + n, late, again)
        for n in names:
            _mirror(os.path.join(backup, *_parts(n)), os.path.join(root, *_parts(n)))
        for n in mod_then:   # (the mod stores and numbers.json as they were: they go with the save put back)
            _mirror(os.path.join(backup, MOD_DATA, n), os.path.join(mod_base, n))
        for n in mod_now:
            known = os.path.isfile(os.path.join(backup, MOD_DATA, LEVELS_MARK)) if "/" in n else n not in (MOD_SAVE_EXT, MOD_CHARACTERS)
            if n not in mod_then and known:   # (a Play never makes that one: older tools' record leaves it out)
                saveio.rmtree(os.path.join(mod_base, n))
        root_n = os.path.normcase(os.path.abspath(root))
        for n in new:
            cur = os.path.join(root, *_parts(n))
            saveio.rmtree(cur, ignore_errors=True)
            up = os.path.dirname(cur)   # (folders the game made for it, left empty: gone too, never the content root)
            while os.path.normcase(os.path.abspath(up)).startswith(root_n + os.sep):
                try:
                    os.rmdir(up)
                except OSError:
                    break
                up = os.path.dirname(up)
        if late and os.path.isdir(after):
            # (the player may have started the game without the tools and
            #  gone on in this save. What it held is the only copy of that)
            with open(os.path.join(after, LATE), "w", encoding="utf-8") as f:
                f.write("The save as it was when it was put back late, after a level editor Play that had not ended "
                        "properly. HoD Tools never deletes this backup by itself.\n")
        os.remove(pend_path)
        return {"backup": backup, "restored": names, "removed": new,
                "after": after if os.path.isdir(after) else None}


def note(res, recovered=False):
    """What the player is told about a put-back."""
    if res.get("missing"):
        return ("an earlier Play's save backup (%s) is gone, so the save could not be put back as it was before that "
                "Play" % res["backup"])
    head = ("The level editor's last Play ended without putting the save back (the editor or its server closed while "
            "the game ran): the save is now put back as it was before that Play" if recovered else
            "The save is put back as it was before Play")
    tail = ""
    if res.get("removed"):
        tail += "; save folders the game made during it were removed (%s)" % ", ".join(res["removed"])
    if res.get("after"):
        tail += "; the save as the game left it is kept in %s" % res["after"]
    return head + tail
