"""mix_v2_demo.mp3: lines 5 to 9 of Narration v2 over The Death of Aase with the approved ducking (make_mix.py: music
-34 LUFS under speech, -22 in the gaps, 0.5 s ramps), plus the recorded sea, light wind, three ticks after line 6 and
the 2.5 s swell under the start of line 7. Ducking and cues follow the audible start and end of each sentence in narration_v2_timing.json."""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from audio_lib import RATE, duration, measure, run, short_term_max_mean

ROOT = Path.home() / "dev/personal/caspian/out/film/audio"
DL = ROOT / "downloads"
SFX = ROOT / "sfx"

FIRST, LAST = 5, 9             # narration lines in the demo (1-based)
LEAD, TOTAL = 4.5, 40          # seconds before the first word; length of the demo
RAMP = 0.5
OPEN_LUFS, DUCK_LUFS = -22.0, -34.0
VOICE_ST = -16.0
SEA_LUFS, WIND_LUFS, SWELL_LUFS = -38.0, -44.0, -22.0
SEA_FILE, WIND_FILE = "sea_a_lake_shore.mp3", "wind_a_collserola.mp3"
TICK_FILE, TICK_GAIN_DB = "tick_a_slr_shutter.mp3", -2.0     # file peak is -6 dBFS, so the ticks peak at -8 dBFS before final gain
TICK_AT, TICK_STEP = 0.6, 0.35  # first tick this long after line 6 ends, then every 0.35 s
# `make_demo_v2.py OUT.mp3` renders the same mix with ticks and swell muted, for a with/without comparison; no cues are written.
MUTE_OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
if MUTE_OUT:
    TICK_GAIN_DB = -120.0
MUSIC_SRC, MUSIC_SS = DL / "music/grieg_aase_death.flac", 0.85


def measure_window(path, start, length):
    tmp = DL / "_tmp_win.wav"
    run(["-ss", start, "-t", length, "-i", path, tmp])
    v = measure(tmp)["I"]
    tmp.unlink()
    return v


nar = json.loads((ROOT / "narration_v2_timing.json").read_text())
lines = nar["lines"][FIRST - 1:LAST]
t0 = lines[0]["placed_start"]
shift = LEAD - t0                                  # narration time -> demo time
sents = [s for e in lines for s in e["sentences"]]
speech_end = lines[-1]["placed_end"] + shift
assert speech_end + 4 < TOTAL, speech_end

# ---- voice stem: one contiguous cut of the processed narration, placed at LEAD
voice_raw = DL / "_tmp_demo_voice.wav"
a, b = t0 - 0.05, lines[-1]["placed_end"] + 0.15
run(["-i", DL / "_proc_narration_v2.wav", "-filter_complex",
     f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,adelay={int(round((LEAD - 0.05) * 1000))}:all=1,apad=whole_dur={TOTAL}[o]",
     "-map", "[o]", "-t", TOTAL, voice_raw])
vgain = VOICE_ST - short_term_max_mean(voice_raw)
voice_wav = DL / "_tmp_demo_voice_limited.wav"
for _ in range(5):
    run(["-i", voice_raw, "-af", f"volume={vgain:.2f}dB,alimiter=limit=0.7:level=disabled", voice_wav])
    st = short_term_max_mean(voice_wav)
    if abs(st - VOICE_ST) < 0.1:
        break
    vgain += VOICE_ST - st

# ---- beds and effects, each at its own loudness in the stem
def level(src, target, out, extra="", ss=0, ln=TOTAL):
    run(["-ss", ss, "-t", ln, "-i", src, "-ac", 2, "-ar", RATE, "-af", extra + "anull", out])
    g = target - measure(out)["I"]
    return g

sea_g = level(SFX / SEA_FILE, SEA_LUFS, DL / "_tmp_demo_sea.wav")
wind_g = level(SFX / WIND_FILE, WIND_LUFS, DL / "_tmp_demo_wind2.wav")
swell_g = level(SFX / "swell_short.mp3", SWELL_LUFS, DL / "_tmp_demo_swell.wav", ln=2.5) - (120 if MUTE_OUT else 0)

# ---- cues, in demo time
assert lines[1]["line"] == 6 and lines[2]["line"] == 7
l6_end = lines[1]["end"] + shift                          # audible end of line 6
l7_start = lines[2]["start"] + shift                      # audible start of line 7
ticks = [l6_end + TICK_AT + i * TICK_STEP for i in range(3)]
swell_at = l7_start
cues = [("music: Grieg, The Death of Aase (ducked)", 0.0), ("sea: " + SEA_FILE + f" at {SEA_LUFS:.0f} LUFS", 0.0),
        (f"wind: {WIND_FILE} at {WIND_LUFS:.0f} LUFS", 0.0)]
cues += [(f"tick {i + 1}: {TICK_FILE} at {TICK_GAIN_DB:.0f} dB (peak -8 dBFS before final gain)", t) for i, t in enumerate(ticks)]
cues += [(f"swell: swell_short.mp3 (2.5 s) at {SWELL_LUFS:.0f} LUFS", swell_at)]
for e in lines:
    cues.append((f"voice line {e['line']} starts", e["start"] + shift))
    cues.append((f"voice line {e['line']} ends", e["end"] + shift))
cues.sort(key=lambda c: c[1])

# ---- duck expression as in make_mix.py: dB depth times a 0..1 curve, ramps linear in dB
depth = DUCK_LUFS - OPEN_LUFS
terms = [f"(clip((t-{s['start'] + shift - RAMP:.3f})/{RAMP},0,1)-clip((t-{s['end'] + shift:.3f})/{RAMP},0,1))" for s in sents]
duck_expr = f"exp({depth * math.log(10) / 20:.5f}*(" + "+".join(terms) + "))"

mus_wav = DL / "_tmp_demo_mus.wav"
run(["-ss", MUSIC_SS, "-t", TOTAL, "-i", MUSIC_SRC, "-ac", 2, "-ar", RATE,
     "-af", f"afade=t=in:d=1.5,afade=t=out:st={TOTAL - 4}:d=4", mus_wav])
mgain = OPEN_LUFS - measure(mus_wav)["I"]

# open stretches in the delivered mix: middle of each gap between sentences longer than 1 s, and the lead
wins = [(0.5, LEAD - 0.5 - RAMP - 0.5)]
for x, y in zip(sents, sents[1:]):
    p, q = x["end"] + shift, y["start"] + shift
    if q - p > 1.0:
        wins.append((p + RAMP + 0.05, q - p - 2 * RAMP - 0.1))

bed = DL / "_tmp_demo_bed.wav"
raw = DL / "_tmp_demo_raw.wav"
final = MUTE_OUT or ROOT / "mix_v2_demo.mp3"
tick_delays = "".join(f"[1:a]volume={TICK_GAIN_DB}dB,adelay={int(round(t * 1000))}:all=1[k{i}];" for i, t in enumerate(ticks))
for _round in range(4):
    run(["-i", mus_wav, "-af", f"volume={mgain:.2f}dB,volume='{duck_expr}':eval=frame", bed])
    graph = (
        f"{tick_delays}"
        f"[2:a]volume={swell_g:.2f}dB,adelay={int(round(swell_at * 1000))}:all=1[sw];"
        f"[3:a]volume={sea_g:.2f}dB[sea];[4:a]volume={wind_g:.2f}dB[wind];"
        f"[0:a][5:a][sea][wind][sw][k0][k1][k2]amix=inputs=8:normalize=0:duration=longest[o]"
    )
    run(["-i", bed, "-i", SFX / TICK_FILE, "-i", DL / "_tmp_demo_swell.wav", "-i", DL / "_tmp_demo_sea.wav",
         "-i", DL / "_tmp_demo_wind2.wav", "-i", voice_wav, "-filter_complex", graph, "-map", "[o]", "-t", TOTAL, raw])
    gain = -16.0 - measure(raw)["I"]
    lim = 0.84
    for _ in range(8):
        run(["-i", raw, "-af", f"volume={gain:.2f}dB,alimiter=limit={lim}:level=disabled", "-b:a", "192k", final])
        res = measure(final)
        if res["TP"] > -1.5:
            lim -= 0.03
            continue
        if abs(res["I"] + 16.0) < 0.15:
            break
        gain += -16.0 - res["I"]
    pw = sum(w[1] * 10 ** ((measure_window(bed, *w) + gain) / 10) for w in wins) / sum(w[1] for w in wins)
    gap_lufs = 10 * math.log10(pw)
    if abs(gap_lufs - OPEN_LUFS) < 0.4:
        break
    mgain += OPEN_LUFS - gap_lufs

sp_wins = [(x["start"] + shift + 0.1, x["end"] - x["start"] - 0.2) for x in sents]   # inside every sentence
pw = sum(w[1] * 10 ** ((measure_window(bed, *w) + gain) / 10) for w in sp_wins) / sum(w[1] for w in sp_wins)
speech_lufs = 10 * math.log10(pw)
report = {"dur": round(duration(final), 2), **res, "final_gain_db": round(gain, 2), "music_gain_db": round(mgain, 2),
          "gap_mean_lufs": round(gap_lufs, 1), "bed_under_speech_lufs": round(speech_lufs, 1),
          "voice_short_term": round(st, 2), "total_s": TOTAL}
print(report)
if MUTE_OUT:
    for p in DL.glob("_tmp_demo_*"):
        p.unlink()
    sys.exit()
with open(ROOT / "mix_v2_demo_cues.txt", "w") as f:
    f.write("mix_v2_demo.mp3: cue times in seconds from the start of the demo (lines 5 to 9 of Narration v2)\n")
    f.write(f"measured on the mp3: {res['I']} LUFS integrated, {res['TP']} dBTP, duration {report['dur']} s\n\n")
    for name, t in cues:
        f.write(f"{t:7.2f}  {name}\n")
(DL / "demo_report.json").write_text(json.dumps(report, indent=1))
for p in DL.glob("_tmp_demo_*"):
    p.unlink()
