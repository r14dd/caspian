"""Export the small water U-Net for the in-browser exhibit (site/lab/net.js).

Writes site/lab/net.bin (float32, little-endian) and site/lab/net.json (shapes and byte offsets).
BatchNorm is fused into the convolution before it, so the browser runs plain
conv + bias + ReLU. The tail of net.bin holds one parity fixture: a 128 x 128 patch decoded from the
Kura photo and the logits the original PyTorch model (eval mode, unfused) gives for it.

Needs torch (ml/.venv) and a JPEG/PNG reader (rasterio, in the root .venv); no one environment has
both, so the pictures are read by a child process of the root .venv python.
Run from the repo root:  nice -n 19 ml/.venv/bin/python ml/lab_net.py
"""

import io
import json
import os
import subprocess
import sys

import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, f"{ROOT}/ml")
from train import UNet  # noqa: E402  (module level only reads islands.json and seeds)

torch.set_num_threads(2)
OUT = f"{ROOT}/site/lab"
T = 128
# Only ground the network never saw in training (rows 3950 and up of the grid): Kura delta, Gizil-Aghaj.
REGIONS = ("kura", "gizil")
PHOTO_YEAR = 2026

# Reads one region's photo and its project water map for PHOTO_YEAR; prints an .npy of H x W x 4 uint8:
# red, green, blue, water (0/1). Packing as in history.py: year i of a part sits in colour i // 8, bit i % 8.
READER = r"""
import json, sys, numpy as np, rasterio
site, rid, year = sys.argv[1], sys.argv[2], int(sys.argv[3])
rd = lambda p: rasterio.open(p).read()
photo = rd(f"{site}/photos/{rid}/{year}.jpg")
years = json.load(open(f"{site}/history.json"))["years"]
k = years.index(year)
h = rd(f"{site}/history/{rid}_{'a' if k < 24 else 'b'}.png")
kk = k % 24
water = (h[kk // 8] >> (kk % 8)) & 1
out = np.concatenate([photo, water[None]]).transpose(1, 2, 0).astype("u1")
import io
buf = io.BytesIO()
np.save(buf, out)
sys.stdout.buffer.write(buf.getvalue())
"""


def read_region(rid):
    res = subprocess.run([f"{ROOT}/.venv/bin/python", "-I", "-c", READER, f"{ROOT}/site", rid, str(PHOTO_YEAR)],
                         check=True, capture_output=True)
    return np.load(io.BytesIO(res.stdout))


def fuse(conv, bn):
    """Fold an eval-mode BatchNorm into the convolution before it, in float64."""
    w = conv.weight.double()
    b = conv.bias.double()
    s = bn.weight.double() / torch.sqrt(bn.running_var.double() + bn.eps)
    return (w * s[:, None, None, None]).float(), ((b - bn.running_mean.double()) * s + bn.bias.double()).float()


def layers(net):
    out = []
    for name in ("d1", "d2", "d3", "u2", "u1"):
        seq = getattr(net, name)
        for j, tag in ((0, "a"), (3, "b")):
            w, b = fuse(seq[j], seq[j + 1])
            out.append((name + tag, w, b))
    out.append(("out", net.out.weight.detach().float(), net.out.bias.detach().float()))
    return out


def iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else float("nan")


def main():
    net = UNet()
    net.load_state_dict(torch.load(f"{ROOT}/ml/water_unet.pt", map_location="cpu"))
    net.eval()
    params = sum(p.numel() for p in net.parameters())
    assert params == 118913, params

    chunks, spec, pos = [], [], 0
    for name, w, b in layers(net):
        wb, bb = w.detach().numpy().astype("<f4").tobytes(), b.detach().numpy().astype("<f4").tobytes()
        spec.append({"name": name, "in": w.shape[1], "out": w.shape[0], "k": w.shape[2], "w": pos, "b": pos + len(wb)})
        chunks += [wb, bb]
        pos += len(wb) + len(bb)

    regions, frames, sizes = {}, {}, {}
    for rid in REGIONS:
        regions[rid] = read_region(rid)
        sizes[rid] = [regions[rid].shape[1], regions[rid].shape[0]]

    # Default frame per region: among 16 px grid positions whose project water map is 35-65% water (a shoreline
    # in view), the one whose network-vs-project IoU is closest to the median of those. Typical, not the best.
    for rid, a in regions.items():
        cand = []
        for y in range(0, a.shape[0] - T + 1, 16):
            for x in range(0, a.shape[1] - T + 1, 16):
                wm = a[y:y + T, x:x + T, 3] > 0
                if 0.35 <= wm.mean() <= 0.65:
                    cand.append((x, y, wm))
        with torch.no_grad():
            ious = []
            for x, y, wm in cand:
                p = torch.from_numpy(np.ascontiguousarray(a[y:y + T, x:x + T, :3])).permute(2, 0, 1)[None].float() / 255.0
                ious.append(iou(net(p)[0].numpy() > 0, wm))
        med = float(np.nanmedian(ious))
        k = min(range(len(cand)), key=lambda i: (abs(ious[i] - med), abs(cand[i][2].mean() - 0.5)))
        frames[rid] = [cand[k][0], cand[k][1]]
        print(rid, len(cand), "candidate frames; median IoU", round(med, 3), "chosen", frames[rid], round(ious[k], 3))

    def run(rid, x, y):
        a = regions[rid]
        patch = np.ascontiguousarray(a[y:y + T, x:x + T, :3])
        with torch.no_grad():
            lg = net(torch.from_numpy(patch).permute(2, 0, 1)[None].float() / 255.0)[0].numpy()
        return patch, lg, a[y:y + T, x:x + T, 3] > 0

    patch, lg, wm = run("kura", *frames["kura"])
    print("kura frame", frames["kura"], "project water fraction", round(float(wm.mean()), 3),
          "network vs project IoU", round(iou(lg > 0, wm), 3))
    print("gizil frame", frames["gizil"])

    fx, fy = frames["kura"]
    pad = (-pos) % 4
    chunks.append(b"\0" * pad)
    pos += pad
    fixture = {"region": "kura", "x": fx, "y": fy, "patch": pos}
    chunks.append(patch.astype("u1").tobytes())          # H x W x 3, as decoded from the JPEG
    pos += patch.size
    fixture["logits"] = pos
    chunks.append(lg.astype("<f4").tobytes())            # H x W, PyTorch eval-mode logits
    pos += lg.size * 4

    os.makedirs(OUT, exist_ok=True)
    open(f"{OUT}/net.bin", "wb").write(b"".join(chunks))
    json.dump({"params": params, "tile": T, "year": PHOTO_YEAR, "layers": spec, "fixture": fixture,
               "regions": {r: {"w": sizes[r][0], "h": sizes[r][1], "frame": frames[r]} for r in REGIONS}},
              open(f"{OUT}/net.json", "w"), separators=(",", ":"))
    print("net.bin", pos, "bytes;", len(spec), "layers")


if __name__ == "__main__":
    main()
