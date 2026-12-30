"""Files from other people (mods, chapters, lists, enemies, saves, sounds) can't fill the memory or the disk, name a
Windows device or make ffmpeg open other files (enemy DLLs: test_no_shared_dlls.py).  py -3 tools/hodlib/test_foreign_files.py"""
import bz2
import io
import json
import os
import struct
import sys
import tempfile
import tracemalloc
import wave
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import chapterpack, enemylib, enemysounds, ffmpegtools, hodmod, identity, musicpack, saveremap, sharepack, \
    sotn_sprites, soundbudget, ziputil  # noqa: E402
from modloader import modlist  # noqa: E402

BAD = []
BIG = 96 << 20      # what the lying entries really hold
CAP = 24 << 20      # what reading them may use
PACKED = {}


def check(ok, what):
    print("ok  " if ok else "FAIL", what)
    if not ok:
        BAD.append(what)


def lying_zip(names, method, claim=100, others=()):
    """A zip whose entries `names` claim `claim` bytes and inflate to BIG."""
    if method not in PACKED:
        c = bz2.BZ2Compressor() if method == zipfile.ZIP_BZIP2 else zlib.compressobj(9, zlib.DEFLATED, -15)
        PACKED[method] = c.compress(bytes(BIG)) + c.flush()
    raw = PACKED[method]
    out, cd = io.BytesIO(), b""
    entries = [(n, raw, method, claim, 0) for n in names] + [(n, b, 0, len(b), zlib.crc32(b)) for n, b in others]
    for n, body, m, size, crc in entries:
        at, nb = out.tell(), n.encode()
        out.write(struct.pack("<4s5H3I2H", b"PK\3\4", 46, 0, m, 0, 33, crc, len(body), size, len(nb), 0) + nb + body)
        cd += struct.pack("<4s6H3I5H2I", b"PK\1\2", 46, 46, 0, m, 0, 33, crc, len(body), size, len(nb), 0, 0, 0, 0, 0, at) + nb
    at = out.tell()
    out.write(cd + struct.pack("<4s4H2IH", b"PK\5\6", 0, 0, len(entries), len(entries), len(cd), at, 0))
    return out.getvalue()


def refused(what, fn, *errors, data=None):
    """fn(data), or fn(), raises one of `errors` within CAP bytes (the test's own zip is made before measuring)."""
    tracemalloc.start()
    try:
        fn() if data is None else fn(data)
        said = None
    except errors as e:
        said = str(e)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    check(said is not None and peak < CAP, "%s: refused, %d MB used (%s)" % (what, peak >> 20, (said or "NOT refused")[:70]))


def sizes(d):
    for method, m in ((zipfile.ZIP_BZIP2, "bz2"), (zipfile.ZIP_DEFLATED, "deflate")):
        def put(name, data):
            p = os.path.join(d, m + name)
            with open(p, "wb") as f:
                f.write(data)
            return p
        refused("a mod, " + m, hodmod.Patch, hodmod.PatchError, data=lying_zip(["hodmod.json"], method))
        refused("a chapter, " + m, chapterpack.read_manifest, chapterpack.PackError,
                data=lying_zip(["manifest.json"], method, others=[("package.header", b"x")]))
        refused("a chapter shared into the editor, " + m, sharepack.chapter_level, ValueError,
                data=lying_zip([sharepack.CHAPTER_EDITOR_PART], method, others=[("package/x", b"x")]))
        refused("an enemy, " + m, enemylib.import_pack, enemylib.EnemyLibError, data=lying_zip(["enemy.json"], method))
        p = put("a.hodlist", lying_zip([modlist.LIST_NAME], method))
        refused("a list, " + m, lambda: modlist.read(p), modlist.ListError)
        q = put("a.hodsave", lying_zip([saveremap.BUNDLE_SAVE], method, claim=saveremap.SAVE_SIZE))
        refused("a save, " + m, lambda: saveremap.read_bundle(q), saveremap.RemapError)
    z = lying_zip(["a"], zipfile.ZIP_BZIP2)
    refused("hashing a chapter with a bz2 entry", modlist.pack_hash, modlist.ListError, ValueError,
            data=lying_zip(["package/a"], zipfile.ZIP_BZIP2))
    refused("a stream read to its end", lambda: ziputil.SafeZip(io.BytesIO(z)).open("a").read(), ziputil.ZipLimitError)


def rom_enemies(d):
    """A chapter whose ROM enemy's build record lies about its size, or is no deflate data: read at every look at the list."""
    from hodlib import customenemies
    from hodlib.scratch import ownkind, ownrom
    rec = json.dumps({"enemies": [{"name": "A", "own": {"name": "DLL_ABCDE", "rom": {"game": "x"}}}]}).encode()
    own = "package/%s/dll_abcde/own.json" % ownkind.STAGE_DIR
    z = lying_zip([own], zipfile.ZIP_DEFLATED, others=[("package/" + customenemies.RECIPE, rec)])
    for what, data in (("lies about its size", z), ("is no deflate data", z.replace(PACKED[zipfile.ZIP_DEFLATED], b"\xff" * len(PACKED[zipfile.ZIP_DEFLATED])))):
        p = os.path.join(d, "%d.hodchapter" % len(what))
        with open(p, "wb") as f:
            f.write(data)
        tracemalloc.start()
        try:
            got = ownrom.pack_status(p)
        except Exception as e:  # noqa: BLE001
            got = e
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        check(got == [] and peak < CAP, "a chapter's ROM enemy record that %s: none, %d MB used (%r)" % (what, peak >> 20, got))


def streams():
    b = io.BytesIO()
    body = os.urandom(3 << 20) + bytes(5 << 20)
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("a", body)
        z.writestr("b/c.json", '{"x": 1}')
    z = ziputil.SafeZip(io.BytesIO(b.getvalue()))
    check(z.read("a") == body and z.open("a").read() == body, "an honest entry reads whole, both ways")
    p = os.path.join(tempfile.gettempdir(), "hod_foreign_%d.zip" % os.getpid())
    with open(p, "wb") as f:
        f.write(b.getvalue())
    f = ziputil.SafeZip(p).open("a")
    f.read(3)
    del f
    try:
        os.remove(p)
        check(True, "a stream left open lets go of its file")
    except OSError as e:
        check(False, "a stream left open lets go of its file (%s)" % e)
    f = z.open("a")
    check(f.read(10) + f.read(5 << 20) + f.read() == body, "and in pieces")
    with z.open("b/c.json") as f:
        check(json.load(f) == {"x": 1}, "json.load from a stream")
    try:
        z.read("none")
        check(False, "a missing entry is a KeyError")
    except KeyError:
        check(True, "a missing entry is a KeyError")


def file_list():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for i in range(2000):
            z.writestr("n%05d" % i + "x" * 200, b"")
    refused("a zip listing far more files than its kind has", lambda: ziputil.SafeZip(io.BytesIO(b.getvalue()), max_entries=100),
            ziputil.ZipLimitError)


def small_readers(d):
    """T-tools-small-gaps-1225: the last three that opened a zip the plain way."""
    trace = "sotn_spell_traces/00_0.json"
    for kind, method in (("deflate", zipfile.ZIP_DEFLATED), ("bzip2", zipfile.ZIP_BZIP2)):
        z = lying_zip([trace], method)
        refused("spell traces, %s that lies about its size" % kind, lambda b: sotn_sprites.Traces.open(io.BytesIO(b)),
                ValueError, zipfile.BadZipFile, data=z)
    good = io.BytesIO()
    with zipfile.ZipFile(good, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("modding/build/" + trace, b"{}")
        z.writestr("readme.txt", b"x")
    check(list(sotn_sprites.Traces.open(good).files) == ["spell/00_0"], "a good zip of spell traces is still read")
    old, sotn_sprites.TRACES_MAX = sotn_sprites.TRACES_MAX, 1
    try:
        refused("spell traces past their budget", lambda: sotn_sprites.Traces.open(good), ziputil.ZipLimitError)
    finally:
        sotn_sprites.TRACES_MAX = old
    mod = os.path.join(d, "lies.hodmod")
    with open(mod, "wb") as f:
        f.write(lying_zip(["hodmod.json"], zipfile.ZIP_BZIP2))
    refused("identity --migrate, bzip2 that lies about its size", lambda: identity.migrate_file(mod), identity.IdentityError)
    with zipfile.ZipFile(mod, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("hodmod.json", json.dumps({"id": "good", "author": "x"}))
    check(len(identity.migrate_file(mod)) == 1, "identity --migrate still reads a good mod")
    pack = os.path.join(d, "banks.hodmusic")
    with zipfile.ZipFile(pack, "w") as z:
        z.writestr("data/sound/BGM_A.xwb", b"12345")
    check((soundbudget.measure(pack, True) or {}).get("music") is not None, "the sound budget still reads a music pack")
    with zipfile.ZipFile(pack, "w") as z:
        for i in range(20001):
            z.writestr("n" * 320 + "%05d" % i, b"")
    check(soundbudget.measure(pack, True) is None, "a music pack with an endless file list is not measured")


def list_totals(d):
    n = modlist.MAX_BUNDLE // (1 << 30) + 1
    names = ["files/%064x.hodchapter" % i for i in range(n)]
    check(all(modlist.MEMBER_RE.match(x) for x in names), "(the test's member names are ones a list may have)")
    p = os.path.join(d, "big.hodlist")
    data = lying_zip(names, zipfile.ZIP_DEFLATED, claim=1 << 30, others=[(modlist.LIST_NAME, b"{}")])
    with open(p, "wb") as f:
        f.write(data)
    try:
        modlist.read(p)
        said = ""
    except modlist.ListError as e:
        said = str(e)
    check("holds too much" in said, "a small list that unpacks to %d GB is refused (%s)" % (n, said))


def names():
    for n in ("package/data/con", "package/data/nul.png", "package/data/x./y", "package/data/x /y"):
        check(not chapterpack._safe_name(n), "a chapter's %s is refused" % n)
        if "nul" not in n and "con" not in n:   # (a wrapper folder such as "Pack by J.D." is fine there: it is stripped)
            continue
        try:
            musicpack._norm(n)
            check(False, "a music pack's %s is refused" % n)
        except musicpack.MusicPackError:
            check(True, "a music pack's %s is refused" % n)
    for n in ("data/con", "data/nul.png", "data/x./y"):
        try:
            hodmod._data_path(n, "x")
            check(False, "a mod's %s is refused" % n)
        except hodmod.PatchError:
            check(True, "a mod's %s is refused" % n)
    check(chapterpack._safe_name("package/data/stage/console.dat") and hodmod._data_path("data/opd/com10x.opd", "x"),
          "names that only start like a device stay good")


def nested():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("hodmod.json", '{"a":' + "[" * 100000 + "]" * 100000 + "}")
    try:
        hodmod.Patch(b.getvalue())
        check(False, "a deeply nested hodmod.json is refused")
    except hodmod.PatchError as e:
        check(True, "a deeply nested hodmod.json is a damaged mod (%s)" % str(e)[:60])


def sounds(d):
    ff = ffmpegtools.path()
    if not ff:
        print("skip: no ffmpeg here (the sound checks need it)")
        return
    import import_music
    secret = os.path.join(d, "secret.wav")
    with wave.open(secret, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(22050)
        w.writeframes(b"\x10\x20" * 22050)
    m4a = os.path.join(d, "secret.m4a")
    import subprocess
    subprocess.run([ff, "-v", "error", "-y", "-i", secret, m4a], check=True)
    url = "file:" + m4a.replace("\\", "/")
    dash = ('<?xml version="1.0"?><MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static" mediaPresentationDuration="PT1S" '
            'profiles="urn:mpeg:dash:profile:isoff-on-demand:2011"><Period><AdaptationSet mimeType="audio/mp4"><Representation '
            'id="1" bandwidth="1000" mimeType="audio/mp4" codecs="mp4a.40.2"><BaseURL>%s</BaseURL></Representation>'
            '</AdaptationSet></Period></MPD>' % url)
    fake = os.path.join(d, "song.mp3")
    with open(fake, "w") as f:
        f.write(dash)
    for what, fn in (("a library sound", lambda: enemysounds.import_sound(fake, d, "out")),
                     ("a music track", lambda: import_music.decode_audio(fake, 22050, 1))):
        try:
            fn()
            check(False, "%s that is a playlist naming another file is refused" % what)
        except (enemysounds.SoundError, RuntimeError):
            check(True, "%s that is a playlist naming another file is refused" % what)
    for p in (secret, m4a):
        check(len(import_music.decode_audio(p, 22050, 1)) > 20000, "a real %s still decodes" % p[-4:])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        sizes(tmp)
        rom_enemies(tmp)
        streams()
        file_list()
        small_readers(tmp)
        list_totals(tmp)
        names()
        nested()
        sounds(tmp)
    print("%d failed" % len(BAD) if BAD else "all ok")
    sys.exit(1 if BAD else 0)
