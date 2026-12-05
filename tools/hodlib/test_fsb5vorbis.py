"""Checks for FSB5 Vorbis samples rebuilt as Ogg (hodlib/fsb5vorbis.py; docs/research/ROM_ART_RECIPES.md section 16).

  python tools/hodlib/test_fsb5vorbis.py

FMOD's table (fsb5/vorbis_headers.bin): it loads, 161 setup headers, each one's modes found. Ogg pages: CRC, page
numbers, flags, lacing (a packet of a multiple of 255 bytes, one over 255 segments carried on to the next page),
granule positions. A round trip, when ffmpeg is here: a tone made Ogg Vorbis by ffmpeg's libvorbis, taken apart as
FSB5 keeps it (its packets with u16 sizes, its setup header given to the table under a made-up CRC-32), rebuilt here
and decoded by ffmpeg to the same samples as the original. Damaged samples refused. (Gestalt's own clips are read
from the player's install in test_pcgames.py.)
"""
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import ffmpegtools, fsb5vorbis  # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def refused(fn, words, what):
    try:
        fn()
    except fsb5vorbis.Fsb5VorbisError as e:
        check(words in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (not refused)")


def read_pages(ogg):
    """[(flags, granule, seq, [segment sizes], body)] of an Ogg file, each page's CRC checked."""
    pages, at = [], 0
    while at < len(ogg):
        assert ogg[at:at + 4] == b"OggS", "page %d: no OggS" % len(pages)
        _v, flags, gran, _serial, seq, crc, n = struct.unpack_from("<BBqIIIB", ogg, at + 4)
        segs = list(ogg[at + 27:at + 27 + n])
        size = 27 + n + sum(segs)
        page = bytearray(ogg[at:at + size])
        struct.pack_into("<I", page, 22, 0)
        assert fsb5vorbis.ogg_crc(page) == crc, "page %d: its CRC" % seq
        pages.append((flags, gran, seq, segs, bytes(ogg[at + 27 + n:at + size])))
        at += size
    return pages


def read_packets(ogg):
    """[(packet, granule of the page it ends on or None when another packet ends after it there)]."""
    out, cur = [], b""
    for flags, gran, _seq, segs, body in read_pages(ogg):
        assert bool(flags & 1) == bool(cur), "a continued page's flag"
        at, ends = 0, []
        for n in segs:
            cur += body[at:at + n]
            at += n
            if n < 255:
                ends.append(cur)
                cur = b""
        for i, p in enumerate(ends):
            out.append((p, gran if i == len(ends) - 1 else None))
    assert not cur, "a packet left open at the end"
    return out


def table_checks():
    print("-- FMOD's table")
    t = fsb5vorbis.table()
    check(len(t) == 161 and all(v[:7] == b"\x05vorbis" for v in t.values()), "161 setup headers")
    counts = {}
    for k, v in t.items():
        m = fsb5vorbis.setup_modes(v)
        counts[len(m)] = counts.get(len(m), 0) + 1
    check(set(counts) <= {1, 2} and sum(counts.values()) == 161, "each one's modes found: %s" % counts)
    check(fsb5vorbis.table() is t, "read once")


def page_checks():
    print("-- Ogg pages")
    big = bytes(range(256)) * 300   # (76800 bytes: 302 segments, over one page)
    pk = [(b"head", 0, True), (b"c" * 255, None, False), (b"s" * 510, 0, False), (b"a" * 10, 0, True),
          (big, 128, False), (b"b" * 20, 300, False)]
    ogg = fsb5vorbis.ogg_pages(pk)
    pages = read_pages(ogg)
    check([p[2] for p in pages] == list(range(len(pages))), "page numbers 0, 1, 2 ... (%d pages)" % len(pages))
    check(pages[0][0] == 2 and pages[-1][0] & 4 and not any(p[0] & 6 for p in pages[1:-1]),
          "the first page begins the stream, the last ends it")
    check(pages[0][3] == [4] and pages[0][1] == 0, "an own-page packet alone on its page")
    check(pages[1][3] == [255, 0, 255, 255, 0] and pages[1][1] == 0, "a packet of 255 bytes ends with a 0 segment; "
          "two packets share a page, its granule the last one's")
    check(pages[2][3] == [10], "the first audio packet on its own page")
    check(any(p[0] & 1 for p in pages) and any(p[1] == -1 for p in pages),
          "a packet over 255 segments carried on: the next page continued, a page where no packet ends granule -1")
    got = read_packets(ogg)
    check([p for p, _g in got] == [p for p, _g, _o in pk], "the packets read back whole")
    check(got[-1][1] == 300, "the last page's granule the last packet's")


def _setup_of(ogg):
    return read_packets(ogg)[2][0]


def round_trip():
    print("-- a round trip through ffmpeg")
    exe = ffmpegtools.path()
    if not exe:
        print("skip: no ffmpeg here")
        return
    with tempfile.TemporaryDirectory(prefix="test-fsb5v-") as d:
        for ch, secs in ((1, 0.08), (2, 1.3)):
            src, ogg = os.path.join(d, "t%d.wav" % ch), os.path.join(d, "t%d.ogg" % ch)
            subprocess.run([exe, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:"
                            "duration=%s" % secs, "-ac", str(ch), "-c:a", "libvorbis", "-q:a", "3", ogg],
                           check=True, capture_output=True)
            orig = open(ogg, "rb").read()
            pk = read_packets(orig)
            if pk[0][0][28] != 0xB8:
                print("skip: ffmpeg's libvorbis did not use FMOD's block sizes here")
                continue
            setup = pk[2][0]
            modes = fsb5vorbis.setup_modes(setup)
            data = b"".join(struct.pack("<H", len(p)) + p for p, _g in pk[3:])
            last = [g for _p, g in pk if g is not None][-1]
            keep = fsb5vorbis._table
            fsb5vorbis._table = {0x1234ABCD: setup}
            try:
                out = fsb5vorbis.rebuild(ch, 44100, 0x1234ABCD, data, last, "t")
            finally:
                fsb5vorbis._table = keep
            back = read_packets(out)
            check(len(back) == len(pk) and all(a[0] == b[0] for a, b in zip(back[2:], pk[2:])),
                  "%d ch: the setup header and the %d audio packets carried over (modes %s)" % (
                      ch, len(pk) - 3, modes))
            check(back[-1][1] == last, "%d ch: the last granule the sample's length (%d)" % (ch, last))
            pcm = []
            for blob in (orig, out):
                p = os.path.join(d, "x.ogg")
                open(p, "wb").write(blob)
                r = subprocess.run([exe, "-v", "error", "-i", p, "-f", "s16le", "-c:a", "pcm_s16le", "-"],
                                   capture_output=True)
                pcm.append((r.returncode, r.stderr.strip(), r.stdout))
            # (ffmpeg counts the first audio packet as 128 samples long when every audio packet is on one page, as
            # in its own short file, and so cuts 128 off its end: the rebuilt file's first audio packet has a page
            # of its own, and all of it decodes)
            cut = 0 if len(pcm[0][2]) == last * 2 * ch else 128 * 2 * ch
            check(pcm[1][0] == 0 and not pcm[1][1] and len(pcm[1][2]) == last * 2 * ch and
                  pcm[1][2][:len(pcm[1][2]) - cut] == pcm[0][2], "%d ch: ffmpeg decodes the rebuilt file to the "
                  "sample's %d samples, the original's%s" % (ch, last, " and its last 128" if cut else ""))
            if ch == 1:
                fsb5vorbis._table = {7: setup}
                try:
                    cut = fsb5vorbis.rebuild(1, 44100, 7, data, last - 100, "t")
                finally:
                    fsb5vorbis._table = keep
                p = os.path.join(d, "c.ogg")
                open(p, "wb").write(cut)
                r = subprocess.run([exe, "-v", "error", "-i", p, "-f", "s16le", "-"], capture_output=True)
                check(len(r.stdout) == (last - 100) * 2, "a shorter sample length cuts the end (%d)" % (last - 100))


def refusals():
    print("-- damaged samples")
    crc, setup = next(iter(fsb5vorbis.table().items()))
    good = struct.pack("<H", 3) + b"\x00ab"
    refused(lambda: fsb5vorbis.rebuild(1, 44100, 0xDEAD, good, 0, "s"), "not in FMOD's table", "an unknown CRC-32")
    refused(lambda: fsb5vorbis.rebuild(1, 44100, crc, struct.pack("<H", 9) + b"\x00ab", 0, "s"), "runs past",
            "a packet past the data")
    refused(lambda: fsb5vorbis.rebuild(1, 44100, crc, struct.pack("<H", 1) + b"\x01", 0, "s"), "not audio",
            "a packet that is not audio")
    refused(lambda: fsb5vorbis.rebuild(1, 44100, crc, b"\0\0", 0, "s"), "no Vorbis packets", "no packets")
    refused(lambda: fsb5vorbis.rebuild(0, 44100, crc, good, 0, "s"), "channels", "0 channels")
    refused(lambda: fsb5vorbis.setup_modes(b"\x05vorbis" + bytes(40)), "framing bit", "a setup header without its "
            "framing bit")
    refused(lambda: fsb5vorbis.setup_modes(b"\x01vorbis" + bytes(40)), "not a Vorbis setup", "not a setup header")
    if len(fsb5vorbis.setup_modes(setup)) == 1:
        check(fsb5vorbis.rebuild(1, 44100, crc, good, 0, "s")[:4] == b"OggS", "one packet makes an Ogg file")


def main():
    table_checks()
    page_checks()
    round_trip()
    refusals()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
