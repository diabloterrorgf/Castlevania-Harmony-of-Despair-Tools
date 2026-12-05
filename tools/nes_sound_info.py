"""The author's side of rom-sound's nes-sound: list the sounds of your own Castlevania NES ROM, or save one as a WAV
to listen to (docs/research/ROM_ART_RECIPES.md section 14, rom-sound).

    python tools/nes_sound_info.py <your .nes> --list
    python tools/nes_sound_info.py <your .nes> --wav 3 --out sound3.wav [--seconds 4]

--list plays every sound number for up to 8 seconds and prints how long it sounds ("loops" when it still plays at
the end: a song). Nothing is written but the WAV you ask for."""
import argparse
import os
import sys
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hodlib import dumps, nes_sound  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("rom")
    ap.add_argument("--list", action="store_true", help="every sound number and how long it plays")
    ap.add_argument("--wav", type=lambda v: int(v, 0), help="a sound number to save (decimal or 0x..)")
    ap.add_argument("--out", help="the WAV to write (with --wav)")
    ap.add_argument("--seconds", type=float, default=4.0)
    a = ap.parse_args(argv)
    d = dumps.open_dump(a.rom, "nes-rom")
    try:
        code = d.game_code
        if code not in nes_sound.GAMES:
            print("not a release the sound player knows (the USA Castlevania, Simon's Quest or Dracula's Curse)")
            return 1
        body = d.read_range(0, d.body_size)
    finally:
        d.close()
    if a.list:
        print("%s: sounds 1 to %d (0x%02X)" % (code, nes_sound.GAMES[code]["last"], nes_sound.GAMES[code]["last"]))
        for n in range(1, nes_sound.GAMES[code]["last"] + 1):
            pcm = nes_sound.render(body, code, n, 8.0)
            loud = [i for i, v in enumerate(pcm) if abs(v) > 200]
            if not loud:
                print("  %3d (0x%02X)  silent alone" % (n, n))
                continue
            end = loud[-1] / float(nes_sound.OUT_RATE)
            print("  %3d (0x%02X)  %s" % (n, n, "loops (a song)" if end > 7.9 else "%.2f s" % end))
        return 0
    if a.wav is not None:
        if not a.out:
            ap.error("--wav needs --out")
        pcm = nes_sound.render(body, code, a.wav, a.seconds)
        with wave.open(a.out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(nes_sound.OUT_RATE)
            if sys.byteorder != "little":
                pcm.byteswap()
            w.writeframes(pcm.tobytes())
        print("wrote", a.out)
        return 0
    ap.error("say --list or --wav N --out file.wav")


if __name__ == "__main__":
    sys.exit(main())
