"""Median pitch (autocorrelation) of one sentence per candidate voice, to pick the third voice."""
import sys, time
import numpy as np
from kokoro_onnx import Kokoro

ROOT = sys.argv[1]
k = Kokoro(f"{ROOT}/downloads/kokoro/kokoro-v1.0.onnx", f"{ROOT}/downloads/kokoro/voices-v1.0.bin")
S = "In nineteen ninety-five, the Caspian Sea reached a peak."

def f0(x, sr):
    fr, hop = int(0.04 * sr), int(0.02 * sr)
    out = []
    for i in range(0, len(x) - fr, hop):
        w = x[i:i + fr] - x[i:i + fr].mean()
        if np.sqrt((w ** 2).mean()) < 0.02:
            continue
        ac = np.correlate(w, w, "full")[fr - 1:]
        lo, hi = int(sr / 300), int(sr / 70)
        p = ac[lo:hi].argmax() + lo
        if ac[p] > 0.4 * ac[0]:
            out.append(sr / p)
    return float(np.median(out)) if out else None

for v in ["bm_george", "bm_lewis", "bm_daniel", "bm_fable", "am_michael", "am_onyx"]:
    t = time.time()
    a, sr = k.create(S, voice=v, speed=0.92, lang="en-gb" if v.startswith("b") else "en-us")
    print(v, "dur %.2f s" % (len(a) / sr), "median F0 %.0f Hz" % f0(a, sr), "synth %.1f s" % (time.time() - t), flush=True)
