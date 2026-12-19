"""Narration v2: 13 lines read by Lewis (Kokoro), one sentence per synthesis call, same settings and voice chain as
make_voice.py. Audible speech is 1.8 s apart between lines, 3.0 s before the 640 line, 0.5 s between two sentences of
one line (make_mix.py spaces the clips, tails included, so its gaps are about 0.25 s longer to the ear).
Writes narration_v2_lewis.mp3 (-18 LUFS), narration_v2_timing.json, and the processed wav the mixes cut from.
start / end in the timing JSON are audible positions in the delivered mp3; placed_* are the clip bounds."""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from audio_lib import CHAIN, LEAD, RATE, SPEED, duration, measure, run
from kokoro_onnx import Kokoro

ROOT = Path.home() / "dev/personal/caspian/out/film/audio"
VOICE, LANG = "bm_lewis", "en-gb"
LINE_GAP, LONG_GAP, SENT_GAP = 1.8, 3.0, 0.5
LONG_MARK = "six hundred and forty"   # the long gap sits before the line containing this, found by text not by index
VILLAGE = "Nareemahnahbahd"   # respelling of Nərimanabad, chosen by phoneme distance (see the report)
# Narration v2 of out/drafts/film_concept.md, numbers as words; each inner list is one line, one string per sentence.
LINES = [
    ["This is the coast of Azerbaijan, photographed from orbit each summer."],
    ["In nineteen ninety-five, the Caspian Sea reached a peak.", "Today it is two point six metres lower."],
    ["How much land did that uncover?", "It was measured from free Landsat images."],
    ["No shoreline was drawn by hand."],
    ["Each pixel is scored for water."],
    ["The clearest summer passes vote."],
    ["The largest connected patch of water is the sea."],
    ["A neural network learned from these maps.", "It can copy them, but not correct them."],
    ["A colour rule with four parameters did as well on ground neither had seen."],
    [f"At the village of {VILLAGE}, the water's edge moved one point four kilometres."],
    ["Along Azerbaijan's coast, about six hundred and forty square kilometres of seabed has been uncovered, "
     "give or take one hundred and fifty."],
    ["The twenty twenty-one shoreline sits within one pixel of an outside map.",
     "The nineteen ninety-five shoreline has no independent check."],
    ["Across the whole Caspian, about twenty-two thousand six hundred square kilometres.",
     "Give or take three thousand."],
]
assert len(LINES) == 13
long_lines = [i for i, sents in enumerate(LINES) if LONG_MARK in " ".join(sents)]
assert len(long_lines) == 1, long_lines
LONG_IDX = long_lines[0]

k = Kokoro(str(ROOT / "downloads/kokoro/kokoro-v1.0.onnx"), str(ROOT / "downloads/kokoro/voices-v1.0.bin"))
sr = 24000


# Gaps are measured between audible speech (Kokoro's clips carry about 0.25 s of near-silent decay), so each inserted
# silence is the wanted gap minus the previous clip's tail and the next clip's head. Audible = above -45 dBFS in the
# delivered file; the static gain is about 9.2 dB (checked after the chain), so the raw-domain threshold starts from that.
GAIN_GUESS = 9.2
thr = 10 ** ((-45.0 - GAIN_GUESS) / 20)
clips = []                                   # (line index, sentence index, text, audio, head, tail), samples
for li, sents in enumerate(LINES):
    for si, s in enumerate(sents):
        a, sr_ = k.create(s, voice=VOICE, speed=SPEED, lang=LANG)
        assert sr_ == sr
        idx = np.nonzero(np.abs(a) > thr)[0]
        clips.append((li, si, s, a, int(idx[0]), len(a) - int(idx[-1]) - 1))
        print("synth", li + 1, si + 1, flush=True)


def want_gap(prev, cur):
    if cur[0] == prev[0]:
        return SENT_GAP
    return LONG_GAP if cur[0] == LONG_IDX else LINE_GAP


parts, placed = [], []                      # placed: start sample of each clip
pos = 0
first = clips[0]
lead = max(int(round(LEAD * sr)) - first[4], 0)
parts.append(np.zeros(lead, dtype=np.float32))
pos = lead
for n, c in enumerate(clips):
    if n:
        sil = int(round(want_gap(clips[n - 1], c) * sr)) - clips[n - 1][5] - c[4]
        assert sil > 0
        parts.append(np.zeros(sil, dtype=np.float32))
        pos += sil
    placed.append(pos)
    parts.append(c[3])
    pos += len(c[3])
parts.append(np.zeros(max(int(round(0.5 * sr)) - clips[-1][5], 0), dtype=np.float32))
audio = np.concatenate(parts)

timing = []
for n, c in enumerate(clips):
    if not timing or timing[-1]["line"] != c[0] + 1:
        timing.append({"line": c[0] + 1, "text": " ".join(LINES[c[0]]),
                       "text_display": " ".join(LINES[c[0]]).replace(VILLAGE, "Nərimanabad"), "sentences": []})
    timing[-1]["sentences"].append({"text": c[2], "placed_start": round(placed[n] / sr, 3),
                                    "placed_end": round((placed[n] + len(c[3])) / sr, 3), "_n": n})

raw = ROOT / "downloads/_raw_narration_v2.wav"
pre = ROOT / "downloads/_proc_narration_v2.wav"
out = ROOT / "narration_v2_lewis.mp3"
sf.write(raw, audio, sr)
run(["-i", raw, "-filter_complex", CHAIN, "-map", "[o]", "-ac", 2, "-ar", RATE, pre])
gain = -18.0 - measure(pre)["I"]
run(["-i", pre, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=disabled", "-b:a", "192k", out])

# start / end of each sentence are where the delivered file is audible (above -45 dBFS after the static gain, the level
# ffmpeg silencedetect is run at to check them); placed_* are the bounds of the synthesised clip, whose quiet decay
# runs about 0.25 s past the last audible sample.
thr = 10 ** ((-45.0 - gain) / 20)
for e in timing:
    for s_ in e["sentences"]:
        n = s_.pop("_n")
        a = clips[n][3]
        idx = np.nonzero(np.abs(a) > thr)[0]
        s_["start"] = round((placed[n] + idx[0]) / sr, 3)
        s_["end"] = round((placed[n] + idx[-1] + 1) / sr, 3)
    e["start"], e["end"] = e["sentences"][0]["start"], e["sentences"][-1]["end"]
    e["placed_start"], e["placed_end"] = e["sentences"][0]["placed_start"], e["sentences"][-1]["placed_end"]
    print(e["line"], e["start"], e["end"], flush=True)
speech = sum(s["end"] - s["start"] for e in timing for s in e["sentences"])
res = {"total_s": round(duration(out), 2), "speech_only_s": round(speech, 2), "raw_s": round(len(audio) / sr, 2),
       "gain_db": round(gain, 2), "long_gap_before_line": LONG_IDX + 1, "voice": VOICE, "speed": SPEED,
       "village_spelling": VILLAGE, **measure(out), "lines": timing}
(ROOT / "narration_v2_timing.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
print({k_: v for k_, v in res.items() if k_ != "lines"})
