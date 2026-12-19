"""40 s of synthesised distant surf: pink noise, low-pass sliding 900 -> 400 Hz, slow swell, 4 dB quieter at the end."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from audio_lib import RATE, duration, measure, run

ROOT = Path.home() / "dev/personal/caspian/out/film/audio"
# default 40 s -> sea.mp3; make_mix.py asks for a longer run so the sea spans the whole mix
LEN = int(sys.argv[1]) if len(sys.argv) > 1 else 40
TARGET = -30.0
# per channel: noise seed, swell period (s), swell phase (rad)
CHANNELS = [("l", 11, 9.6, 0.0), ("r", 29, 11.4, 1.7)]


def channel(tag, seed, period, phase):
    swell = f"(0.5+0.5*sin(2*PI*t/{period}+{phase}))"
    shape = f"(0.25+0.75*{swell}*{swell})"          # swell from 0.25 to 1.0 of full level
    fall = f"exp(-0.4605*t/{LEN})"                   # 0 dB at start, -4 dB at the end
    return (
        f"anoisesrc=color=pink:seed={seed}:sample_rate={RATE}:duration={LEN},asplit=2[a{tag}][b{tag}];"
        f"[a{tag}]lowpass=f=900:poles=2,volume='(1-t/{LEN})*{shape}*{fall}':eval=frame[x{tag}];"
        f"[b{tag}]lowpass=f=400:poles=2,volume='(t/{LEN})*{shape}*{fall}':eval=frame[y{tag}];"
        f"[x{tag}][y{tag}]amix=inputs=2:normalize=0[c{tag}]"
    )


graph = ";".join(channel(*c) for c in CHANNELS) + (
    f";[cl][cr]join=inputs=2:channel_layout=stereo,afade=t=in:st=0:d=1,afade=t=out:st={LEN - 2}:d=2[o]"
)
tmp = ROOT / "downloads/_tmp_sea.wav"
run(["-filter_complex", graph, "-map", "[o]", "-ar", RATE, tmp])
m = measure(tmp)
gain = TARGET - m["I"]
out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "sea.mp3"
run(["-i", tmp, "-af", f"volume={gain:.2f}dB", "-b:a", "192k", out])
print(out.name, round(duration(out), 2), "gain", round(gain, 2), measure(out))
tmp.unlink()
