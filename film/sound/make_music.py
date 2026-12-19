"""Cut five 40 s music excerpts with fades, static gain to -20 LUFS, 192 kbps mp3."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from audio_lib import RATE, duration, measure, run

ROOT = Path.home() / "dev/personal/caspian/out/film/audio"
SRC = ROOT / "downloads/music"
TARGET = -20.0
LEN = 40.0

# (n, short name, source file, start second where the sound begins, per silencedetect)
CANDIDATES = [
    (1, "chopin-prelude-b-minor", "chopin_prelude_op28_no6.mp3", 1.2),
    (2, "chopin-nocturne-c-sharp-minor", "chopin_nocturne_op27_no1.mp3", 1.6),
    (3, "grieg-aases-death", "grieg_aase_death.flac", 0.85),
    (4, "mendelssohn-hebrides", "mendelssohn_hebrides.flac", 0.65),
    (5, "grieg-morning-mood", "grieg_morning_mood.flac", 0.0),
]

report = {}
for n, name, fn, ss in CANDIDATES:
    tmp = ROOT / f"downloads/_tmp_music_{n}.wav"
    fade = f"afade=t=in:st=0:d=1.5,afade=t=out:st={LEN - 3.0}:d=3"
    run(["-ss", ss, "-t", LEN, "-i", SRC / fn, "-ac", 2, "-ar", RATE, "-af", fade, tmp])
    m = measure(tmp)
    gain = TARGET - m["I"]
    out = ROOT / f"music_{n}_{name}.mp3"
    run(["-i", tmp, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=disabled", "-b:a", "192k", out])
    after = measure(out)
    tmp.unlink()
    report[out.name] = {"start": ss, "gain_db": round(gain, 2), "dur": round(duration(out), 2), **after}
    print(out.name, report[out.name], flush=True)
(ROOT / "downloads/music_report.json").write_text(json.dumps(report, indent=1))
