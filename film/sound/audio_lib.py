"""Small ffmpeg helpers for the sound proof: run, measure loudness, apply a static gain."""
import re
import subprocess

FFMPEG = "/usr/local/bin/ffmpeg"
FFPROBE = "/usr/local/bin/ffprobe"
RATE = 48000

# Narrator settings shared by make_voice.py and make_narration.py (the approved samples used exactly these).
SPEED = 0.92
LEAD = 0.3  # silence before the first word, so a fade or edit never clips it
# High-pass 90 Hz, -2 dB at 250 Hz, +2 dB at 3 kHz, then a de-esser: everything above a 5 kHz crossover
# goes through a compressor (threshold 0.02, ratio 4, 2 ms / 50 ms), which tames the 5 to 8 kHz sibilance
# (ffmpeg's own deesser takes a 0..1 value, not Hz, so a band compressor is used instead).
# Loudness is a static gain after the chain, so the delivery keeps its natural dynamics.
CHAIN = (
    "[0:a]highpass=f=90,equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3000:t=q:w=1:g=2,"
    "acrossover=split=5000:order=4th[lo][hi];"
    "[hi]acompressor=threshold=0.02:ratio=4:attack=2:release=50:makeup=1[hc];"
    "[lo][hc]amix=inputs=2:normalize=0[o]"
)


def run(args):
    cmd = ["nice", "-n", "19", FFMPEG, "-hide_banner", "-nostats", "-y"] + [str(a) for a in args]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-1500:])
    return r.stderr


def duration(path):
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    ).stdout
    return float(out.strip())


def measure(path, af=""):
    """Integrated loudness (LUFS), true peak (dBTP), loudness range of a file, via ebur128."""
    chain = (af + "," if af else "") + "ebur128=peak=true"
    err = run(["-i", path, "-af", chain, "-f", "null", "-"])
    tail = err[err.rfind("Summary:"):]
    i = float(re.search(r"I:\s+(-?[\d.]+) LUFS", tail).group(1))
    lra = float(re.search(r"LRA:\s+(-?[\d.]+) LU", tail).group(1))
    tp = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail).group(1))
    return {"I": i, "LRA": lra, "TP": tp}


def short_term_max_mean(path):
    """Mean of the short-term (3 s) loudness readings that are above -50 LUFS."""
    err = run(["-i", path, "-af", "ebur128", "-f", "null", "-"])
    vals = [float(x) for x in re.findall(r"S:\s+(-?[\d.]+)", err)]
    vals = [v for v in vals if v > -50]
    return sum(vals) / len(vals) if vals else None
