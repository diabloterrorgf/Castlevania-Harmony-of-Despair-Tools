"""How loud an imported enemy's sounds are beside Harmony of Despair's own, and the gains that bring them there (rom_enemy_tables.py --loudness).

A sound's level is the root mean square of its audible part (20 ms at a time, what is above a tenth of its loudest moment) in dB below full scale, plus what the
game adds or takes on the way to the ear: the cue's volume, its distance curves close by, its category's volume in DHD_Sound.xgs and those above it.
HOD: that for HoD's own enemy sounds, measured on the USA files on 2026-12-28 with `measure`: the middle one and the loudest, by kind. Players' voices are not in it.
One gain serves all sounds of a kind of a game, so that their middle lies at HoD's and the differences between its enemies stay; a sound that would still be louder
than HoD's loudest gets a gain of its own. numpy only here: a player's PC reads the gains from the picture table."""
import math

RATE = 22050
# what our own banks do to a sound: volume byte 110 (-8.5; the cost of the distance curves is made up for), category 7 (2.5)
BANK_DB = -6.0
CATEGORY_DB = {7: 2.5, 8: 3.8, 21: 5.9, 22: 3.9}        # (enemies: a boss's effects, the others', a boss's voice, the others')
NEAR_DB = -4.13
HOD = {"voice": {"middle": -25.7, "loudest": -20.1}, "effect": {"middle": -28.9, "loudest": -13.3}}


def level(samples):
    """dB below full scale of 16-bit samples (any numbers, louder than full scale too), None for silence."""
    import numpy as np
    a = np.asarray(samples, float) / 32768
    n = RATE // 50
    parts = np.array([np.sqrt((a[i:i + n] ** 2).mean()) for i in range(0, max(1, len(a) - n + 1), n)])
    if not len(a) or parts.max() < 1e-4:
        return None
    parts = parts[parts > parts.max() / 10]
    return 20 * math.log10(math.sqrt((parts ** 2).mean()))


def volume_db(byte):
    """XACT's volume byte in dB (FAudio's curve)."""
    return (-96.0 - 67.7385212334047) / (1 + (byte / 80.1748600297963) ** 0.432254984608615) + 67.7385212334047 if byte else -96.0


def measure(sb, clip):
    """HOD anew. sb: SE_Presets.xsb read by xact; clip(cue name): its first wave as 16-bit samples at RATE, or None."""
    got = {"voice": [], "effect": []}
    for cue in sb.cues:
        sound = cue.sound
        if sound is None and isinstance(cue.variation, int) and 0 <= cue.variation < len(sb.variations):
            v = sb.variations[cue.variation]
            sound = next((e[0] for e in v.entries if v.type in (1, 3)), None) if v else None
        s = sb.sounds[sound] if isinstance(sound, int) else None
        if s is None or s.category not in CATEGORY_DB or cue.name.endswith("_SELECT"):
            continue
        a = clip(cue.name)
        at = level(a) if a is not None and len(a) >= 500 else None
        if at is not None:
            kind = "voice" if s.category in (21, 22) else "effect"
            got[kind].append(at + volume_db(s.volume) + (volume_db(s.clips[0].volume) if s.complex and s.clips else 0) + (NEAR_DB if s.rpc else 0) + CATEGORY_DB[s.category])
    return {k: {"middle": round(_middle(v), 1), "loudest": round(max(v), 1)} for k, v in got.items()}


def _middle(values):
    v = sorted(values)
    return (v[(len(v) - 1) // 2] + v[len(v) // 2]) / 2


def gains(levels):
    """{kind: gain in dB, "more": {name: what it gets besides}} for {kind: {sound's name: its level}}."""
    out = {"more": {}}
    for kind, named in sorted(levels.items()):
        if not named:
            continue
        g = out[kind] = round(HOD[kind]["middle"] - BANK_DB - _middle(named.values()), 1)
        for name, at in sorted(named.items()):
            over = at + g + BANK_DB - HOD[kind]["loudest"]
            if over > 0.05:
                out["more"][name] = -math.ceil(over * 10) / 10
    return out
