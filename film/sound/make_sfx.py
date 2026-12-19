"""Effects for the film: trims of the recorded sources in downloads/sfx_src/ (beds at fixed loudness, ticks at a fixed
peak) and two synthesised swells (low noise plus a 52 Hz sine under a raised-cosine envelope). Output: out/film/audio/sfx/."""
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from audio_lib import RATE, duration, measure, run

ROOT = Path.home() / "dev/personal/caspian/out/film/audio"
SRC = ROOT / "downloads/sfx_src"
OUT = ROOT / "sfx"
OUT.mkdir(exist_ok=True)
TMP = ROOT / "downloads/_tmp_sfx.wav"

# name, source, start s, length s, extra filter, target LUFS
BEDS = [
    ("sea_a_lake_shore.mp3", "commons_waves/Waves.ogg", 186, 40, "", -30.0),
    ("sea_b_beach_binaural.mp3", "ia_beach457149/457149.mp3", 592, 40, "", -30.0),
    ("wind_a_collserola.mp3", "ia_viento/viento.mp3", 48, 40, "highpass=f=80,", -34.0),   # 80 Hz high-pass drops mic rumble
]
# name, source, start s, length s: one click each, cut at the onset found in the file, peak set to -6 dBFS
TICKS = [
    ("tick_a_slr_shutter.mp3", "commons_slr1/slr1.oga", 0.29, 0.16),
    ("tick_b_camera_shutter.mp3", "ia_shutter/shutter.mp3", 1.17, 0.30),
    ("tick_c_holga_shutter.mp3", "commons_holga/holga.ogg", 0.36, 0.30),
]
TICK_PEAK_DB = -6.0

for name, src, ss, ln, extra, target in BEDS:
    run(["-ss", ss, "-t", ln, "-i", SRC / src, "-ac", 2, "-ar", RATE, "-af", f"{extra}afade=t=in:d=1.5,afade=t=out:st={ln - 2}:d=2", TMP])
    gain = target - measure(TMP)["I"]
    run(["-i", TMP, "-af", f"volume={gain:.2f}dB", "-b:a", "192k", OUT / name])
    print(name, round(duration(OUT / name), 2), measure(OUT / name), flush=True)

for name, src, ss, ln in TICKS:
    run(["-ss", ss, "-t", ln, "-i", SRC / src, "-ac", 2, "-ar", RATE, "-af", f"afade=t=in:d=0.002,afade=t=out:st={ln - 0.03}:d=0.03", TMP])
    peak = measure(TMP)["TP"]
    run(["-i", TMP, "-af", f"volume={TICK_PEAK_DB - peak:.2f}dB", "-b:a", "192k", OUT / name])
    print(name, round(duration(OUT / name), 2), measure(OUT / name), flush=True)


def swell(length, name, target=-28.0, f0=52.0):
    n = int(length * RATE)
    t = np.arange(n) / RATE
    env = np.sin(np.pi * t / length) ** 2                    # raised cosine: slow in, slow out, no edge
    rng = np.random.default_rng(7)
    chans = []
    for _ in range(2):
        spec = np.fft.rfft(rng.standard_normal(n))
        f = np.fft.rfftfreq(n, 1 / RATE)
        spec *= np.exp(-(f / 160.0) ** 2) / np.sqrt(np.maximum(f, 20.0) / 20.0)   # soft low pass, pink-ish below it
        noise = np.fft.irfft(spec, n)
        noise /= np.abs(noise).max()
        chans.append(0.45 * noise)
    tone = np.sin(2 * np.pi * f0 * t)
    sig = np.stack([env * (tone + c) for c in chans], axis=1).astype(np.float32)
    sf.write(TMP, sig, RATE)
    gain = target - measure(TMP)["I"]
    run(["-i", TMP, "-af", f"volume={gain:.2f}dB", "-b:a", "192k", OUT / name])
    print(name, round(duration(OUT / name), 2), "gain", round(gain, 2), measure(OUT / name), flush=True)


swell(8.0, "swell.mp3")
swell(2.5, "swell_short.mp3")
TMP.unlink()
