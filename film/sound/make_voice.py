"""Kokoro narrator samples: one sentence per call, 0.4 s gaps, then ffmpeg voice processing to -18 LUFS."""
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from audio_lib import CHAIN, LEAD, RATE, SPEED, duration, measure, run
from kokoro_onnx import Kokoro

ROOT = Path.home() / "dev/personal/caspian/out/film/audio"
TEXT = (
    "This is the coast of Azerbaijan, photographed from orbit every summer. "
    "In nineteen ninety-five, the Caspian Sea reached a peak. "
    "Today it stands two point six metres lower. "
    "I wanted to know how much land that uncovered. "
    "So I measured it, from free Landsat images. "
    "Along Azerbaijan's coast, about six hundred and forty square kilometres of seabed have come out of the water. "
    "Give or take one hundred and fifty."
)
SENTENCES = [
    "This is the coast of Azerbaijan, photographed from orbit every summer.",
    "In nineteen ninety-five, the Caspian Sea reached a peak.",
    "Today it stands two point six metres lower.",
    "I wanted to know how much land that uncovered.",
    "So I measured it, from free Landsat images.",
    "Along Azerbaijan's coast, about six hundred and forty square kilometres of seabed have come out of the water.",
    "Give or take one hundred and fifty.",
]
assert " ".join(SENTENCES) == TEXT

VOICES = [(1, "bm_george", "en-gb"), (2, "bm_lewis", "en-gb"), (3, "am_onyx", "en-us")]
GAP = 0.4

k = Kokoro(str(ROOT / "downloads/kokoro/kokoro-v1.0.onnx"), str(ROOT / "downloads/kokoro/voices-v1.0.bin"))
summary = {}
for n, voice, lang in VOICES:
    t0 = time.time()
    parts, timing, pos = [], [], LEAD
    sr_ = None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for i, s in enumerate(SENTENCES):
            a, sr = k.create(s, voice=voice, speed=SPEED, lang=lang)
            sr_ = sr
            timing.append({"sentence": i, "text": s, "start": round(pos, 3), "end": round(pos + len(a) / sr, 3)})
            pos += len(a) / sr + GAP
            parts.append(a)
            parts.append(np.zeros(int(GAP * sr), dtype=np.float32))
    parts.pop()  # no gap after the last sentence
    audio = np.concatenate([np.zeros(int(LEAD * sr_), dtype=np.float32)] + parts + [np.zeros(int(0.5 * sr_), dtype=np.float32)])
    raw = ROOT / f"downloads/_raw_voice_{n}.wav"
    sf.write(raw, audio, sr_)
    out = ROOT / f"voice_{n}_{voice.split('_')[1]}.mp3"
    pre = ROOT / f"downloads/_proc_voice_{n}.wav"
    run(["-i", raw, "-filter_complex", CHAIN, "-map", "[o]", "-ac", 2, "-ar", RATE, pre])
    m = measure(pre)
    gain = -18.0 - m["I"]
    run(["-i", pre, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=disabled", "-b:a", "192k", out])
    after = measure(out)
    (ROOT / f"downloads/voice_{n}_timing.json").write_text(json.dumps(timing, indent=1))
    warns = sorted({str(w.message)[:160] for w in caught})
    summary[out.name] = {"voice": voice, "lang": lang, "dur": round(duration(out), 2), "gain_db": round(gain, 2),
                         "warnings": warns, "synth_s": round(time.time() - t0, 1), **after}
    print(out.name, summary[out.name], flush=True)
(ROOT / "downloads/voice_report.json").write_text(json.dumps(summary, indent=1))
