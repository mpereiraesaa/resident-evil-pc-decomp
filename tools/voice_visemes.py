#!/usr/bin/env python3
"""Mouth shapes (visemes) over time for every voice clip, for lip sync.

Input: the clips' transcripts with word timings (faster-whisper output,
transcripts.json: {stem: {"duration", "segments": [{"words": [[start, end,
word, pitch], ...]}]}}). Each word is spelled out in sounds with the CMU
pronouncing dictionary (letters as a fallback), its sounds spread over the
word's time (vowels twice as long as consonants), and each sound mapped to
one of ten mouth shapes:

    X   rest (lips together, relaxed)     MBP lips pressed shut
    FV  lower lip to the upper teeth      AI  wide open (ah, a, i as in "my")
    E   open, spread (eh, ee, i)          O   open, round (oh, aw)
    U   small and round (oo, w)           L   slightly open (l, d, t, n, th)
    S   teeth close, spread (s, z)        R   loosely round (r, sh, ch, j)

Gaps between words longer than 0.15 s rest. Output, one line per clip:
"stem time shape time shape ..." (seconds), the file the engine reads as
<RE1_HD_MODELS_DIR>/voice_visemes.txt. The transcripts are private game
data: run this locally, never commit its input or output.

    voice_visemes.py transcripts.json voice_visemes.txt   (needs `cmudict`)
"""
from __future__ import annotations

import json
import re
import sys

PHONE_SHAPE = {
    "AA": "AI", "AE": "AI", "AH": "AI", "AY": "AI", "AW": "O",
    "EH": "E", "EY": "E", "IH": "E", "IY": "E", "ER": "R",
    "AO": "O", "OW": "O", "OY": "O", "UH": "U", "UW": "U", "W": "U",
    "M": "MBP", "B": "MBP", "P": "MBP", "F": "FV", "V": "FV",
    "L": "L", "D": "L", "T": "L", "N": "L", "DH": "L", "TH": "L", "NG": "L",
    "K": "L", "G": "L", "HH": "L", "Y": "E",
    "S": "S", "Z": "S", "SH": "R", "ZH": "R", "CH": "R", "JH": "R", "R": "R",
}
VOWELS = {"AA", "AE", "AH", "AY", "AW", "EH", "EY", "IH", "IY", "ER", "AO", "OW", "OY", "UH", "UW"}
LETTER_PHONES = {
    "a": "AE", "b": "B", "c": "K", "d": "D", "e": "EH", "f": "F", "g": "G", "h": "HH", "i": "IH", "j": "JH",
    "k": "K", "l": "L", "m": "M", "n": "N", "o": "AO", "p": "P", "q": "K", "r": "R", "s": "S", "t": "T",
    "u": "UH", "v": "V", "w": "W", "x": "S", "y": "Y", "z": "Z",
}
REST_GAP = 0.15


def phones_of(word, cmu):
    """The word's sounds (stress marks dropped); spelled letter by letter
    when the dictionary does not know it."""
    w = re.sub(r"[^a-z']", "", word.lower())
    if not w:
        return []
    if w in cmu:
        return [re.sub(r"\d", "", p) for p in cmu[w][0]]
    if w.replace("'", "") in cmu:
        return [re.sub(r"\d", "", p) for p in cmu[w.replace("'", "")][0]]
    out = []
    for ch in w:
        p = LETTER_PHONES.get(ch)
        if p and (not out or out[-1] != p):
            out.append(p)
    return out


def word_shapes(start, end, phones):
    """(time, shape) for each sound of a word spread over [start, end]."""
    if not phones:
        return []
    weights = [2.0 if p in VOWELS else 1.0 for p in phones]
    total = sum(weights)
    t, out = start, []
    for p, w in zip(phones, weights):
        out.append((t, PHONE_SHAPE.get(p, "L")))
        t += (end - start) * w / total
    return out


def clip_track(clip, cmu):
    """The clip's shape changes: [(time, shape)], starting at rest, merged
    where a shape repeats."""
    words = [w for s in clip.get("segments", []) for w in (s.get("words") or [])]
    track = [(0.0, "X")]
    last_end = 0.0
    for start, end, text, *_ in words:
        if start - last_end > REST_GAP:
            track.append((last_end, "X"))
        track += word_shapes(start, end, phones_of(text, cmu))
        last_end = end
    track.append((last_end, "X"))
    merged = []
    for t, s in sorted(track, key=lambda x: x[0]):
        if merged and merged[-1][1] == s:
            continue
        if merged and abs(merged[-1][0] - t) < 1e-6:
            merged[-1] = (t, s)
            continue
        merged.append((t, s))
    return merged


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    import cmudict
    cmu = cmudict.dict()
    clips = json.load(open(sys.argv[1]))
    with open(sys.argv[2], "w") as f:
        f.write("# Mouth shapes over each voice clip (tools/voice_visemes.py): stem, then time shape pairs.\n")
        for stem in sorted(clips):
            track = clip_track(clips[stem], cmu)
            f.write(stem + " " + " ".join(f"{t:.2f} {s}" for t, s in track) + "\n")
    print(len(clips), "clips")


if __name__ == "__main__":
    main()
