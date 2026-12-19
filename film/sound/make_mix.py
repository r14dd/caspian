"""Rough mixes with ffmpeg: voice over a music bed with the sea underneath. The sentences are re-spaced (1.8 s gaps,
3 s before the area sentence) and the music is ducked by a drawn curve: 0.5 s down before each sentence, 0.5 s up after."""
import json
import math
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from audio_lib import RATE, duration, measure, run, short_term_max_mean

ROOT = Path.home() / "dev/personal/caspian/out/film/audio"
DL = ROOT / "downloads"
HERE = Path(__file__).parent

VOICE_N = 2                    # default pick, inferred from measurements (nobody has listened)
LEAD = 3.0                     # music alone for 3 s before the first word
GAP, LONG_GAP, LONG_BEFORE = 1.8, 3.0, 5   # gap before sentence index 5 ("about six hundred and forty ...") is 3 s
TAIL = 5.0
RAMP = 0.5
OPEN_LUFS, DUCK_LUFS = -22.0, -34.0
VOICE_ST = -16.0
SEA_IN_MIX = -38.0             # sea level inside the mixes only; sea.mp3 alone stays at -30 LUFS
MIXES = [
    ("mix_piano.mp3", "chopin_nocturne_op27_no1.mp3", 1.6),
    ("mix_orchestra.mp3", "grieg_aase_death.flac", 0.85),
]

def measure_window(path, start, length):
    """Integrated loudness of one window of a file, in LUFS."""
    tmp = DL / "_tmp_win.wav"
    run(["-ss", start, "-t", length, "-i", path, tmp])
    v = measure(tmp)["I"]
    tmp.unlink()
    return v


timing = json.loads((DL / f"voice_{VOICE_N}_timing.json").read_text())
pos, t = [], LEAD
for i, s in enumerate(timing):
    if i:
        t += LONG_GAP if i == LONG_BEFORE else GAP
    pos.append(t)                              # new start time of sentence i
    t += s["end"] - s["start"]
speech_end = t
TOTAL = math.ceil(speech_end + TAIL)

# ---- voice stem: each sentence cut from the processed voice and placed at its new start time
PAD_IN, PAD_OUT = 0.05, 0.15
parts, labels = [], []
for i, s in enumerate(timing):
    a, b = s["start"] - PAD_IN, s["end"] + PAD_OUT
    d = int(round((pos[i] - PAD_IN) * 1000))
    parts.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,adelay={d}:all=1[v{i}]")
    labels.append(f"[v{i}]")
voice_graph = ";".join(parts) + ";" + "".join(labels) + f"amix=inputs={len(timing)}:normalize=0,apad=whole_dur={TOTAL}[o]"
voice_src = DL / f"_proc_voice_{VOICE_N}.wav"
voice_raw = DL / "_tmp_voice_placed.wav"
run(["-i", voice_src, "-filter_complex", voice_graph, "-map", "[o]", "-t", TOTAL, voice_raw])
vgain = VOICE_ST - short_term_max_mean(voice_raw)
voice_wav = DL / "_tmp_voice_limited.wav"
for _ in range(5):
    run(["-i", voice_raw, "-af", f"volume={vgain:.2f}dB,alimiter=limit=0.7:level=disabled", voice_wav])
    st = short_term_max_mean(voice_wav)
    if abs(st - VOICE_ST) < 0.1:
        break
    vgain += VOICE_ST - st

# ---- sea as long as the mix
sea_wav = DL / "_tmp_sea_mix.wav"
subprocess.run(["nice", "-n", "19", sys.executable, "-I", str(HERE / "make_sea.py"), str(TOTAL), str(sea_wav)], check=True)

# ---- duck expression: dB depth times a 0..1 curve, ramps linear in dB; ramps never overlap (gaps >= 1.8 s)
depth = DUCK_LUFS - OPEN_LUFS
terms = []
for i, s in enumerate(timing):
    p0, p1 = pos[i], pos[i] + s["end"] - s["start"]
    terms.append(f"(clip((t-{p0 - RAMP:.3f})/{RAMP},0,1)-clip((t-{p1:.3f})/{RAMP},0,1))")
duck_expr = f"exp({depth * math.log(10) / 20:.5f}*(" + "+".join(terms) + "))"

report = {"voice_gain_db": round(vgain, 2), "voice_short_term": round(st, 2), "sea_in_mix_lufs": SEA_IN_MIX,
          "total_s": TOTAL, "sentence_starts": [round(p, 2) for p in pos], "speech_end": round(speech_end, 2)}
for name, src, ss in MIXES:
    mus_wav = DL / "_tmp_mus_mix.wav"
    run(["-ss", ss, "-t", TOTAL, "-i", DL / "music" / src, "-ac", 2, "-ar", RATE,
         "-af", f"afade=t=in:st=0:d=1.5,afade=t=out:st={TOTAL - 4}:d=4", mus_wav])
    mgain = OPEN_LUFS - measure(mus_wav)["I"]
    bed = DL / f"_tmp_bed_{name}.wav"          # music alone, gained and ducked
    raw = DL / f"_tmp_{name}.wav"
    final = ROOT / name

    # fully open stretches: the middle of each gap between sentences (the ramps are left out)
    wins = []
    for i in range(1, len(timing)):
        prev_end = pos[i - 1] + timing[i - 1]["end"] - timing[i - 1]["start"]
        wins.append((prev_end + RAMP + 0.05, pos[i] - RAMP - 0.05 - (prev_end + RAMP + 0.05)))

    for _round in range(4):
        run(["-i", mus_wav, "-af", f"volume={mgain:.2f}dB,volume='{duck_expr}':eval=frame", bed])
        run(["-i", bed, "-i", voice_wav, "-i", sea_wav, "-filter_complex",
             f"[2:a]volume={SEA_IN_MIX + 30.0}dB[sea];[0:a][1:a][sea]amix=inputs=3:normalize=0:duration=longest[o]",
             "-map", "[o]", "-t", TOTAL, raw])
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
        # music level in the gaps, in the delivered mix (bed level plus the final gain), power-averaged by length
        pw = sum(w[1] * 10 ** ((measure_window(bed, *w) + gain) / 10) for w in wins) / sum(w[1] for w in wins)
        gap_lufs = 10 * math.log10(pw)
        if abs(gap_lufs - OPEN_LUFS) < 0.4:
            break
        mgain += OPEN_LUFS - gap_lufs

    # one gap and one sentence, as heard in the delivered mix
    g_i = LONG_BEFORE
    prev_end = pos[g_i - 1] + timing[g_i - 1]["end"] - timing[g_i - 1]["start"]
    gap_win = (prev_end + RAMP + 0.1, 1.6)     # inside the 3 s gap
    sp_win = (pos[g_i] + 0.5, 4.0)             # inside the "about 640 square kilometres" sentence
    report[name] = {"music_gain_db": round(mgain, 2), "final_gain_db": round(gain, 2), "dur": round(duration(final), 2),
                    **res, "gap_mean_lufs": round(gap_lufs, 1),
                    "bed_in_3s_gap_lufs": round(measure_window(bed, *gap_win) + gain, 1),
                    "bed_under_sentence_lufs": round(measure_window(bed, *sp_win) + gain, 1)}
    raw.unlink()
    bed.unlink()
    mus_wav.unlink()
    print(name, report[name], flush=True)
for f in (sea_wav, voice_raw, voice_wav):
    f.unlink()
(DL / "mix_report.json").write_text(json.dumps(report, indent=1))
