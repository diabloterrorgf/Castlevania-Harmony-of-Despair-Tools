"""Castle Brawl's own tune, "Bones in a Hurry": written for it and played by this script (no sample, no other game's music).
32 bars, 176 beats a minute, C minor with a sunny middle in E flat: a bone xylophone over a hopping bass, harpsichord chords
between the beats, a slide whistle for the silly moments. It loops without a gap.
Run:  python examples/castle_brawl_music.py OUT.wav      imported in the Level Editor's Music tab as BGM_U_BONES_HURRY; its files are in examples/levels/music"""
import sys
import wave

import numpy as np

RATE, BPM = 44100, 176
EIGHTH, SWING = 30.0 / BPM, 0.16                 # seconds; how much later every second eighth comes (in eighths)
NAMES = {"C": 0, "Db": 1, "C#": 1, "D": 2, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "Ab": 8, "A": 9, "Bb": 10, "B": 11}
BARS = 32
N = int(round(BARS * 8 * EIGHTH * RATE))
out = np.zeros((N, 2))
rng = np.random.default_rng(7)

# a bar: notes with their length in eighths, "-" a rest. The tune of the outer parts, and of the middle one
A = ["G5 - C6 B5 C6 - Eb6:2", "D6 C#6 D6 B5 G5:2 -:2", "C6 - Eb6 D6 Eb6 - G6:2", "Bb5 C6 E6 G6 Bb6:2 -:2",
     "Ab6 - F6 E6 F6 - C6:2", "G6 - Eb6 D6 Eb6 - C6:2", "A5 D6 F#6 A6 G6 F6 D6 B5", "C6 - G5 - C6:2 -:2"]
A2 = A[:3] + ["Bb6 G6 E6 C6 Bb5:2 -:2", "F6 - Ab6 G6 Ab6 - C7:2", "Bb6 A6 Ab6 G6 F#6 G6 Eb6:2", "D6 F#6 A6 F#6 G6 B5 D6 F6", "Eb6 D6 C6 B5 C6:2 -:2"]
B = ["G5:3 Bb5 Eb6:3 D6", "C6 D6 C6 Bb5 Ab5:2 F5:2", "G5:3 Bb5 G6:3 F6", "Eb6:2 Db6:2 Bb5:2 -:2",
     "C6:3 Eb6 Ab6:2 G6 F6", "Gb6 Eb6 C6 A5 C6:2 -:2", "Bb5 Eb6 G6 Bb6 G6 E6 C6 Bb5", "A5 C6 Eb6 F6 G6 F6 D6 B5"]
TUNE = A + A2 + B + A2
CA = [("C", "Eb", "G")] * 2, [("G", "B", "F")] * 2, [("C", "Eb", "G")] * 2, [("C", "E", "Bb")] * 2, [("F", "Ab", "C")] * 2, [("C", "Eb", "G")] * 2, [("D", "F#", "C"), ("G", "B", "F")], [("C", "Eb", "G")] * 2
CB = [("Eb", "G", "Bb")] * 2, [("Bb", "D", "Ab")] * 2, [("Eb", "G", "Bb")] * 2, [("Eb", "G", "Db")] * 2, [("Ab", "C", "Eb")] * 2, [("A", "C", "Gb")] * 2, [("Bb", "Eb", "G"), ("C", "E", "Bb")], [("F", "A", "Eb"), ("G", "B", "F")]
CHORDS = CA + CA + CB + CA


def hz(name, octave=None):
    if octave is None:
        name, octave = name[:-1], int(name[-1])
    return 440.0 * 2 ** ((NAMES[name] + 12 * (octave - 4) - 9) / 12)


def at(eighths):
    whole = int(eighths)
    return (whole + (SWING if whole % 2 else 0) + eighths - whole) * EIGHTH


def put(sound, eighths, gain, pan=0.0):
    """Adds a sound; what rings past the end goes on at the beginning, so the loop has no gap."""
    i = int(at(eighths) * RATE)
    idx = (i + np.arange(len(sound))) % N
    out[idx, 0] += sound * gain * np.sqrt((1 - pan) / 2)
    out[idx, 1] += sound * gain * np.sqrt((1 + pan) / 2)


def time(seconds):
    return np.arange(int(seconds * RATE)) / RATE


def fade(s, a=0.002, r=0.01):
    n, m = int(a * RATE), int(r * RATE)
    s[:n] *= np.linspace(0, 1, n)
    s[-m:] *= np.linspace(1, 0, m)
    return s


def bone(f):
    """A bone of the xylophone: a hard knock, a short bright tone."""
    t = time(0.42)
    s = np.sin(2 * np.pi * f * t) * np.exp(-t * 11) + 0.45 * np.sin(2 * np.pi * 3 * f * t) * np.exp(-t * 26) + 0.16 * np.sin(2 * np.pi * 6.2 * f * t) * np.exp(-t * 48)
    return fade(s + 0.25 * rng.standard_normal(len(t)) * np.exp(-t * 320))


def pluck(f, seconds=0.24):
    """A harpsichord string."""
    t, s = time(seconds), 0
    for k in range(1, 15):
        if k * f < 15000:
            s = s + np.sin(2 * np.pi * k * f * t + k) / k ** 0.75 * np.exp(-t * (7 + 2.2 * k))
    return fade(s * 0.5, r=0.04)


def tuba(f):
    t = time(0.26)
    s = np.sin(2 * np.pi * f * t) + 0.55 * np.sin(4 * np.pi * f * t) + 0.25 * np.sin(6 * np.pi * f * t)
    return fade(np.tanh(1.3 * s) * np.exp(-t * 5), 0.006, 0.06)


def whistle(f0, f1, seconds, back=False):
    """A slide whistle, from one pitch to another (back: and down again)."""
    t = time(seconds)
    u = t / seconds
    u = np.sin(np.pi * u) if back else u * u * (3 - 2 * u)
    f = f0 * (f1 / f0) ** u * (1 + 0.012 * np.sin(2 * np.pi * 7 * t))
    p = 2 * np.pi * np.cumsum(f) / RATE
    return fade(np.sin(p) + 0.12 * np.sin(2 * p) + 0.02 * rng.standard_normal(len(t)), 0.03, 0.05)


def flute(f, seconds):
    t = time(seconds)
    p = 2 * np.pi * np.cumsum(f * (1 + 0.006 * np.sin(2 * np.pi * 5.6 * t) * np.minimum(1, t * 6))) / RATE
    return fade(np.sin(p) + 0.28 * np.sin(2 * p) + 0.1 * np.sin(3 * p), 0.018, 0.05)


def noise(seconds, decay, smooth=1):
    t = time(seconds)
    s = rng.standard_normal(len(t))
    if smooth > 1:
        s = s - np.convolve(s, np.ones(smooth) / smooth, "same")
    return fade(s * np.exp(-t * decay))


def block(f):
    t = time(0.09)
    return fade((np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * 1.62 * f * t)) * np.exp(-t * 60))


def drum():
    t = time(0.2)
    return fade(np.sin(2 * np.pi * (52 * t + 9 * (1 - np.exp(-t * 28)))) * np.exp(-t * 17))


for b in range(BARS):
    first, middle = b * 8, 16 <= b < 24
    e = first
    for word in TUNE[b].split():
        name, _, n = word.partition(":")
        n = int(n or 1)
        if name != "-":
            f = hz(name)
            if middle:                                      # the middle part: a flute sings it, the bones only dot it
                put(flute(f, n * EIGHTH * 0.92), e, 0.20, -0.15)
                put(bone(2 * f), e, 0.08, 0.3)
            else:
                put(bone(f), e, 0.34, 0.12)
                if b >= 24:                                 # the last time around with a second player, a third or so below
                    put(flute(f / 2, n * EIGHTH * 0.6), e, 0.09, -0.3)
        e += n
    for half, chord in enumerate(CHORDS[b]):
        low = NAMES[chord[0]]
        root = hz(chord[0], 2 if low >= 3 else 3) if low < 9 else hz(chord[0], 1)
        fifth = root * (2 ** (6 / 12) if chord == ("A", "C", "Gb") else 2 ** (7 / 12))
        two = CHORDS[b][0] != CHORDS[b][1]
        put(tuba(root if half == 0 or two else fifth / 2 if fifth > 110 else fifth), first + 4 * half, 0.36, -0.05)
        for beat in (2,):                                   # the chord hops in between
            for k, n in enumerate(chord):
                put(pluck(hz(n, 4)), first + 4 * half + beat, 0.10, -0.45 + 0.1 * k)
        if b % 2:                                           # and once more, early, in every second bar
            for n in chord:
                put(pluck(hz(n, 4), 0.14), first + 4 * half + 3, 0.055, -0.4)
        put(drum(), first + 4 * half, 0.42)
        put(noise(0.12, 34, 6), first + 4 * half + 2, 0.13, 0.05)
    for k in range(8):
        put(noise(0.03, 160, 3), first + k, 0.05 if k % 2 else 0.028, 0.35)
    if b % 4 == 3:                                          # bones clatter where the tune takes a breath
        for k, f in enumerate((1250, 940, 1250, 780)):
            put(block(f), first + 6 + 0.5 * k, 0.16, 0.5 - 0.25 * k)
    if b in (1, 17):
        put(block(990), first + 6, 0.2, -0.4), put(block(740), first + 7, 0.2, -0.4)
    if b in (3, 11, 27):
        put(whistle(500, 1500, 2 * EIGHTH), first + 6, 0.10, -0.3)
    if b in (7, 19):
        put(whistle(1500, 420, 2 * EIGHTH), first + 6, 0.10, 0.3)
    if b == 23:
        put(whistle(420, 1700, 6 * EIGHTH, back=True), first + 2, 0.09)

peak = np.abs(out).max()
pcm = (np.tanh(out / peak * 1.25) / np.tanh(1.25) * 0.86 * 32767).astype("<i2")
if __name__ == "__main__":
    with wave.open(sys.argv[1], "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    print("%s: %.2f s, loudness %.1f dB" % (sys.argv[1], N / RATE, 20 * np.log10(np.sqrt(np.mean((pcm / 32768.0) ** 2)))))
