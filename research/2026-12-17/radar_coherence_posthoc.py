"""AFTER the radar_coherence.py comparison (FAIL, commit f80b146): was a coverage flag the cause?

radar_coherence.coherence() marked a 3 x 15 block as not covered if ANY of its 45 samples had
zero amplitude in either image. Calm, dark sea in 16-bit integers has many true zeros, so open
sea was dropped from "seen by both" and read as land in `radar_sea`. Here a block counts as
covered when at least one of its samples is non-zero in both images; the threshold (0.422), window,
band, mark and every other rule are those of the committed run. This is a diagnostic written after
the result, not a second attempt: the verdict of radar_coherence.json stands.
Run from the repo root: nice -n 19 uv run --frozen python -W ignore research/2026-12-17/radar_coherence_posthoc.py
"""
import json

import numpy as np
import rasterio

import radar_coherence as R

R.GROUND = f"{R.OUT}/ground_posthoc.npz"
R.RESULT_JSON = "research/2026-12-17/radar_coherence_posthoc.json"
R.QUICKLOOK = f"{R.OUT}/coherence_shorelines_posthoc.png"


def coherence_loose(shape, phase):
    d1 = rasterio.open(R.E1)
    reg = np.load(R.REG + ".npy", mmap_mode="r")
    la, lr = R.LOOKS
    nb, nc = shape[0] // la, shape[1] // lr
    coh, amp, ok = np.zeros((nb, nc), "f4"), np.zeros((nb, nc), "f4"), np.zeros((nb, nc), bool)
    step = (R.STRIP // la) * la
    for r0 in range(0, nb * la, step):
        r1 = min(r0 + step, nb * la)
        s1 = d1.read(1, window=((r0, r1), (0, nc * lr))).astype("c8")
        s2 = np.asarray(reg[r0:r1, :nc * lr])
        r = np.arange(r0, r1)[:, None] + np.zeros((1, nc * lr))
        c = np.arange(nc * lr)[None, :] + np.zeros((r1 - r0, 1))
        x = s1 * np.conj(s2) * np.exp(-1j * phase(r, c)).astype("c8")
        blk = lambda z: z.reshape((r1 - r0) // la, la, nc, lr).sum((1, 3))
        i1, i2 = blk(np.abs(s1) ** 2), blk(np.abs(s2) ** 2)
        some = blk((np.abs(s1) > 0) & (np.abs(s2) > 0)) >= 1
        g = np.abs(blk(x)) / np.sqrt(np.maximum(i1 * i2, 1e-12))
        coh[r0 // la:r1 // la], amp[r0 // la:r1 // la], ok[r0 // la:r1 // la] = np.where(some, g, 0), i1 / (la * lr), some
    return coh, amp, ok


log = lambda d: print(json.dumps(d), flush=True)
shape = (29648, 4991)
phase, _, _ = R.fringe_model(shape, log)
coh, amp, ok = coherence_loose(shape, phase)
win, tr, out, ortho, N = R.ground_coherence(coh, amp, ok, log)
thr = float(np.load(f"{R.OUT}/ground.npz")["thr"])
np.savez_compressed(R.GROUND, win=np.array(win), coh=out["dem"]["coh"], ortho=ortho, thr=thr)
R.stage_compare()
