"""mix_v2_final.wav / .mp3: the whole film, 123 s. Narration v2 lines at the cues of film/shots.json, The Death of Aase
under the approved ducking (-34 LUFS under speech, -22 in the gaps, 0.5 s ramps, -40 dip before the 640 line), recorded sea
and wind beds, vote ticks, soft year ticks in the hero shot and the swells. Cue times are written to mix_v2_final_cues.txt."""
import json
import math
import os
import shutil
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from audio_lib import RATE, duration, measure, run, short_term_max_mean

HOME = Path.home() / "dev/personal/caspian"
ROOT = HOME / "out/film/audio"
DL = ROOT / "downloads"
SFX = ROOT / "sfx"
TOTAL = 123.0
RAMP = 0.5
OPEN_LUFS, DUCK_LUFS, DIP_LUFS = -22.0, -34.0, -40.0
DIP_FROM, DIP_TO = 78.5, 85.0
VOICE_ST = -16.0
SEA_LUFS, WIND_LUFS, SWELL_LUFS = -38.0, -44.0, -34.0
FADE_IN_BEDS = 2.0
# ending: after line 13 the music settles 2 dB under its open level (about -24 LUFS) over 1 s, holds, then falls in a
# straight line in dB to -60 dB at 122.0 (silent after); the beds carry on alone and fall the same way from 120.5 to
# -60 dB at 122.7; the last 0.3 s is digital silence.
END_RISE, END_HOLD_TO, END_MUSIC_OFF, END_SETTLE_DB = 116.0, 118.0, 122.0, -2.0
END_BED_FROM, END_BED_OFF, END_FLOOR_DB = 120.5, 122.7, -60.0
# one dB-linear ramp over 2.2 s drops 13.6 dB per 0.5 s window, so the beds fall at 10 dB/s (5 dB per window) to
# END_BED_KNEE_DB (about -55 dBFS in the mix), then steeply, still straight in dB, to the floor
END_BED_SLOPE, END_BED_KNEE_DB = 10.0, -17.0
KEEP_LEVELS = "--keep-levels" in sys.argv     # reuse the music and final gains of the last run, so only the ending changes
MUSIC_AT, MUSIC_FADE_IN = 1.0, 2.0
VOTE_GAIN_DB = -2.0              # tick_a peaks at -6 dBFS in its file, so a vote tick peaks at -8 dBFS before the final gain
YEAR_TICK_DB = VOTE_GAIN_DB - 10.0
HERO_START = 54.0
# film/look/hero.py: 30 fps, 2 s open, 10-frame dissolves, 0.5 s holds; the year text switches where the eased mix reaches 0.5
OPEN, DISS, HOLD, FPS = 60, 10, 15, 30
DROPPED = {1998, 1999, 2000, 2002, 2003, 2004, 2005, 2008, 2009, 2010, 2012, 2013, 2014}   # same set as hero.py

shots = json.loads((HOME / "film/shots.json").read_text())
vcue = {int(k): v for k, v in shots["voice_cues_s"].items()}
sfx_cues = shots["sfx_cues_s"]
assert shots["total_s"] == TOTAL
nar = json.loads((ROOT / "narration_v2_timing.json").read_text())


def ease(u, x1=0.4, y1=0.0, x2=0.2, y2=1.0):    # copy of film/look/render.py ease
    lo, hi = 0.0, 1.0
    for _ in range(40):
        t = (lo + hi) / 2
        x = 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t * t * x2 + t ** 3
        lo, hi = (t, hi) if x < u else (lo, t)
    t = (lo + hi) / 2
    return 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3


years = [y for y in range(1995, 2027) if y not in DROPPED]
year_ticks = []
for k in range(1, len(years)):
    start = OPEN + (k - 1) * (DISS + HOLD)
    first = next(i for i in range(DISS) if ease((i + 1) / (DISS + 1)) >= 0.5)
    year_ticks.append((years[k], HERO_START + (start + first) / FPS))

# ---- voice: each line cut from the processed narration and placed so its first audible sample sits on the cue
lines = {e["line"]: e for e in nar["lines"]}
print("line  cue    ends   next cue  gap")
shift = {}
overrun = []
for n in range(1, 14):
    e = lines[n]
    shift[n] = vcue[n] - e["start"]                   # narration time -> film time
    end = e["end"] + shift[n]
    nxt = vcue.get(n + 1, TOTAL)
    print(f"{n:3d} {vcue[n]:6.2f} {end:6.2f} {nxt:6.2f}  {nxt - end:5.2f}")
    if nxt - end < 0.4:
        overrun.append(n)
print("gaps under 0.4 s:", overrun or "none")
parts, labels = [], []
for n in range(1, 14):
    e = lines[n]
    a, b = e["placed_start"] - 0.05, e["placed_end"] + 0.15
    d = int(round((e["placed_start"] - 0.05 + shift[n]) * 1000))
    parts.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,adelay={d}:all=1[v{n}]")
    labels.append(f"[v{n}]")
voice_raw = DL / "_tmp_fin_voice.wav"
run(["-i", DL / "_proc_narration_v2.wav", "-filter_complex",
     ";".join(parts) + ";" + "".join(labels) + f"amix=inputs=13:normalize=0,apad=whole_dur={TOTAL}[o]", "-map", "[o]", "-t", TOTAL, voice_raw])
vgain = VOICE_ST - short_term_max_mean(voice_raw)
voice_wav = DL / "_tmp_fin_voice_limited.wav"
for _ in range(5):
    run(["-i", voice_raw, "-af", f"volume={vgain:.2f}dB,alimiter=limit=0.7:level=disabled", voice_wav])
    st = short_term_max_mean(voice_wav)
    if abs(st - VOICE_ST) < 0.1:
        break
    vgain += VOICE_ST - st

sents = [(s["start"] + shift[n], s["end"] + shift[n]) for n in range(1, 14) for s in lines[n]["sentences"]]


# ---- beds: a 40 s steady stretch of the source, looped with 3 s equal-power crossfades to the film length
def bed(src, ss, ln, extra, target, out):
    tmp = DL / "_tmp_fin_cut.wav"
    run(["-ss", ss, "-t", ln, "-i", src, "-ac", 2, "-ar", RATE, "-af", extra + "anull", tmp])
    x, sr = sf.read(tmp, dtype="float64")
    xf = int(3 * sr)
    fade = np.linspace(0, 1, xf)[:, None]
    cin, cout = np.sin(fade * np.pi / 2), np.cos(fade * np.pi / 2)
    y = x
    while len(y) < TOTAL * sr + xf:
        y = np.concatenate([y[:-xf], y[-xf:] * cout + x[:xf] * cin, x[xf:]])
    y = y[: int(TOTAL * sr)]
    n = int(FADE_IN_BEDS * sr)
    y[:n] *= (np.sin(np.linspace(0, np.pi / 2, n)) ** 2)[:, None]       # from silence
    sf.write(out, y.astype(np.float32), sr)
    g = target - measure(out)["I"]                    # level is set before the closing fade, so the rest of the film is unaffected
    t = np.arange(len(y)) / sr
    knee = END_BED_FROM - END_BED_KNEE_DB / END_BED_SLOPE
    d = np.where(t < END_BED_FROM, 0.0, np.where(t < knee, -END_BED_SLOPE * (t - END_BED_FROM),
        END_BED_KNEE_DB + (END_FLOOR_DB - END_BED_KNEE_DB) * (t - knee) / (END_BED_OFF - knee)))
    y = y * np.where(t >= END_BED_OFF, 0.0, 10 ** (d / 20))[:, None]
    sf.write(out, y.astype(np.float32), sr)
    return g


sea_wav, wind_wav = DL / "_tmp_fin_sea.wav", DL / "_tmp_fin_wind.wav"
sea_g = bed(DL / "sfx_src/commons_waves/Waves.ogg", 186, 40, "", SEA_LUFS, sea_wav)
wind_g = bed(DL / "sfx_src/ia_viento/viento.mp3", 48, 40, "highpass=f=80,", WIND_LUFS, wind_wav)


def sfx_gain(name, target, ln):
    tmp = DL / "_tmp_fin_x.wav"
    run(["-i", SFX / name, "-ac", 2, "-ar", RATE, tmp])
    return target - measure(tmp)["I"]


swell_g = sfx_gain("swell.mp3", SWELL_LUFS, 8.0)
swell_short_g = sfx_gain("swell_short.mp3", SWELL_LUFS, 2.5)

# ---- events: (file, gain dB, film time s, label)
ev = []
for i, t in enumerate(sfx_cues["tick"]):
    ev.append(("tick_a_slr_shutter.mp3", VOTE_GAIN_DB, t, f"vote tick {i + 1}"))
ev.append(("swell_short.mp3", swell_short_g, sfx_cues["swell_short"][0], "swell_short"))
for t in sfx_cues["swell"]:
    ev.append(("swell.mp3", swell_g, t, "swell (8 s)"))
for y, t in year_ticks:
    ev.append(("tick_a_slr_shutter.mp3", YEAR_TICK_DB, t, f"year tick {y}"))

# ---- music duck: speech terms (12 dB) plus the dip term (extra 18 dB) before the 640 line
depth, dip_depth = DUCK_LUFS - OPEN_LUFS, DIP_LUFS - OPEN_LUFS
terms = [f"(clip((t-{a - RAMP:.3f})/{RAMP},0,1)-clip((t-{b:.3f})/{RAMP},0,1))" for a, b in sents]
dip = f"(clip((t-{DIP_FROM - RAMP:.3f})/{RAMP},0,1)-clip((t-{DIP_TO - RAMP:.3f})/{RAMP},0,1))"
k = math.log(10) / 20
end_db = (f"if(lt(t,{END_RISE}),0,if(lt(t,{END_RISE + 1.0}),{END_SETTLE_DB}*(t-{END_RISE}),if(lt(t,{END_HOLD_TO}),{END_SETTLE_DB},"
          f"if(lt(t,{END_MUSIC_OFF}),{END_SETTLE_DB}+{END_FLOOR_DB}*(t-{END_HOLD_TO})/{END_MUSIC_OFF - END_HOLD_TO},-200))))")
duck_expr = f"exp({depth * k:.5f}*(" + "+".join(terms) + f")+{dip_depth * k:.5f}*{dip}+{k:.5f}*{end_db})"

mus_wav = DL / "_tmp_fin_mus.wav"
run(["-i", DL / "music/grieg_aase_death.flac", "-t", TOTAL - MUSIC_AT, "-ac", 2, "-ar", RATE,
     "-af", f"afade=t=in:d={MUSIC_FADE_IN},adelay={int(MUSIC_AT * 1000)}:all=1,apad=whole_dur={TOTAL}", mus_wav])


def measure_window(path, start, length):
    tmp = DL / "_tmp_win.wav"
    run(["-ss", start, "-t", length, "-i", path, tmp])
    v = measure(tmp)["I"]
    tmp.unlink()
    return v


# gap windows: middles of gaps between sentences longer than 1.4 s (so the window is at least 0.3 s), clear of the dip
wins = []
for (a0, b0), (a1, b1) in zip(sents, sents[1:]):
    if a1 - b0 > 1.4 and not (b0 < DIP_TO and a1 > DIP_FROM - 1.0):
        wins.append((b0 + RAMP + 0.05, a1 - b0 - 2 * RAMP - 0.1))
mgain = OPEN_LUFS - measure_window(mus_wav, MUSIC_AT + 3, 60)      # start from the loudness of the music's own first minute

bedw = DL / "_tmp_fin_bed.wav"
raw = DL / "_tmp_fin_raw.wav"
out_wav, out_mp3 = ROOT / "mix_v2_final.new.wav", ROOT / "mix_v2_final.new.mp3"   # moved over mix_v2_final.* when complete
inputs = ["-i", bedw, "-i", voice_wav, "-i", sea_wav, "-i", wind_wav]
labels = ["[0:a]", "[1:a]", "[s]", "[w]"]
graph = [f"[2:a]volume={sea_g:.2f}dB[s]", f"[3:a]volume={wind_g:.2f}dB[w]"]
for i, (f, g, t, _lab) in enumerate(ev):
    inputs += ["-i", SFX / f]
    graph.append(f"[{4 + i}:a]volume={g:.2f}dB,adelay={int(round(t * 1000))}:all=1[e{i}]")
    labels.append(f"[e{i}]")
graph.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0:duration=longest,apad=whole_dur={TOTAL}[o]")
if KEEP_LEVELS:
    prev = json.loads((DL / "final_report.json").read_text())
    mgain, gain = prev["music_gain_db"], prev["final_gain_db"]
for _round in range(1 if KEEP_LEVELS else 4):
    run(["-i", mus_wav, "-af", f"volume={mgain:.2f}dB,volume='{duck_expr}':eval=frame", bedw])
    run(inputs + ["-filter_complex", ";".join(graph), "-map", "[o]", "-t", TOTAL, raw])
    if not KEEP_LEVELS:
        gain = -16.0 - measure(raw)["I"]
    lim = 0.84
    for _ in range(1 if KEEP_LEVELS else 10):
        run(["-i", raw, "-af", f"volume={gain:.2f}dB,alimiter=limit={lim}:level=disabled,apad=whole_dur={TOTAL}", "-t", TOTAL, "-ar", RATE, out_wav])
        run(["-i", out_wav, "-b:a", "192k", out_mp3])
        res = measure(out_mp3)
        if KEEP_LEVELS:
            break
        if res["TP"] > -1.5:
            lim -= 0.03
            continue
        if abs(res["I"] + 16.0) < 0.15:
            break
        gain += -16.0 - res["I"]
    pw = sum(w[1] * 10 ** ((measure_window(bedw, *w) + gain) / 10) for w in wins) / sum(w[1] for w in wins)
    gap_lufs = 10 * math.log10(pw)
    if KEEP_LEVELS or abs(gap_lufs - OPEN_LUFS) < 0.4:
        break
    mgain += OPEN_LUFS - gap_lufs
sp = [(a + 0.1, b - a - 0.2) for a, b in sents]
sp_lufs = 10 * math.log10(sum(w[1] * 10 ** ((measure_window(bedw, *w) + gain) / 10) for w in sp) / sum(w[1] for w in sp))
dip_lufs = measure_window(bedw, DIP_FROM + 0.6, DIP_TO - DIP_FROM - 1.6) + gain
report = {"mp3_dur": round(duration(out_mp3), 3), "wav_dur": round(duration(out_wav), 3), **res, "final_gain_db": round(gain, 2),
          "music_gain_db": round(mgain, 2), "music_under_speech_lufs": round(sp_lufs, 1), "music_in_gaps_lufs": round(gap_lufs, 1),
          "music_in_dip_lufs": round(dip_lufs, 1), "voice_short_term": round(st, 2)}
print(report)

cues = [("music: Grieg, The Death of Aase, fade in 2 s (the piece is 273.8 s long)", MUSIC_AT),
        ("sea bed: Waves.ogg 186 s on, looped, fade in 2 s, " + f"{SEA_LUFS:.0f} LUFS", 0.0),
        ("wind bed: ia_viento 48 s on, 80 Hz high-pass, looped, fade in 2 s, " + f"{WIND_LUFS:.0f} LUFS", 0.0),
        ("ending: music settles 2 dB (about -24 LUFS) over 1 s", END_RISE), ("ending: music holds to here, then falls straight in dB", END_HOLD_TO),
        ("ending: music reaches -60 dB, silent after", END_MUSIC_OFF), ("ending: sea and wind begin falling in dB, 10 dB/s (alone)", END_BED_FROM),
        ("ending: sea and wind reach -60 dB, digital silence to 123.0", END_BED_OFF), ("ending: sea and wind steepen at -17 dB (about -55 dBFS)", END_BED_FROM - END_BED_KNEE_DB / END_BED_SLOPE),
        ("music dip to -40 LUFS begins (ramp down ends)", DIP_FROM), ("music dip ends (ramp up begins at 84.5)", DIP_TO)]
for n in range(1, 14):
    cues.append((f"voice line {n} starts", vcue[n]))
    cues.append((f"voice line {n} ends", lines[n]["end"] + shift[n]))
for f, g, t, lab in ev:
    cues.append((f"{lab}: {f} at {g:.1f} dB", t))
cues.sort(key=lambda c: c[1])
with open(ROOT / "mix_v2_final_cues.txt", "w") as fh:
    fh.write(f"mix_v2_final.mp3, {report['mp3_dur']} s: {res['I']} LUFS integrated, {res['TP']} dBTP (measured on the mp3)\n")
    fh.write("times in seconds from the start of the film; year ticks are hero.py year changes plus 54.0 s\n\n")
    for name, t in cues:
        fh.write(f"{t:8.2f}  {name}\n")
(DL / "final_report.json").write_text(json.dumps(report, indent=1))
os.replace(out_wav, ROOT / "mix_v2_final.wav")
os.replace(out_mp3, ROOT / "mix_v2_final.mp3")
shutil.copy(voice_wav, DL / "final_voice_stem.wav")     # kept for the position check by silence detection
for p in DL.glob("_tmp_fin_*"):
    p.unlink()
