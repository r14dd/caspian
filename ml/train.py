"""Train a small network to find water in a plain colour satellite photo.

Input: the yearly true-colour pictures (out/rgb). Labels: the yearly water maps
made from the infrared test (out/masks). The south of the coast (Kura delta,
Gizil-Aghaj) is never shown in training and is used only for scoring.
A one-layer per-pixel colour rule is trained the same way as the baseline the
network has to beat.
"""

import json
import os
import sys
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
meta = json.load(open(f"{ROOT}/site/islands.json"))
W, H = meta["width"], meta["height"]
TILE = 128
TEST_FROM_ROW = 4100   # everything south of this row is test only
TRAIN_TO_ROW = 3950    # gap between the two so tiles never overlap
torch.manual_seed(0)
rng = np.random.default_rng(0)
torch.set_num_threads(4)


def load_mask(year):
    z = np.load(f"{ROOT}/out/masks/{year}.npz")
    un = lambda a: np.unpackbits(a)[: H * W].reshape(H, W).astype(bool)
    return un(z["water"]), un(z["seen"])


def tiles(years, row0, row1, per_year):
    xs, ys = [], []
    for y in years:
        rgb = np.load(f"{ROOT}/out/rgb/{y}.npy", mmap_mode="r")
        water, seen = load_mask(y)
        got = tries = 0
        while got < per_year and tries < per_year * 40:
            tries += 1
            r = int(rng.integers(row0, row1 - TILE))
            c = int(rng.integers(0, W - TILE))
            lab = water[r:r + TILE, c:c + TILE]
            frac = lab.mean()
            if not 0.03 < frac < 0.97 and rng.random() > 0.1:  # mostly tiles with a shoreline
                continue
            img = np.asarray(rgb[:, r:r + TILE, c:c + TILE])
            valid = (img > 0).all(0) & seen[r:r + TILE, c:c + TILE]
            if valid.mean() < 0.9:
                continue
            xs.append(img)
            ys.append(np.where(valid, lab, 255).astype("u1"))  # 255 = ignore
            got += 1
    return torch.from_numpy(np.stack(xs)), torch.from_numpy(np.stack(ys))


def block(i, o):
    return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                         nn.Conv2d(o, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True))


class UNet(nn.Module):
    def __init__(self, c=16):
        super().__init__()
        self.d1, self.d2, self.d3 = block(3, c), block(c, 2 * c), block(2 * c, 4 * c)
        self.u2, self.u1 = block(6 * c, 2 * c), block(3 * c, c)
        self.out = nn.Conv2d(c, 1, 1)

    def forward(self, x):
        a = self.d1(x)
        b = self.d2(F.max_pool2d(a, 2))
        m = self.d3(F.max_pool2d(b, 2))
        b = self.u2(torch.cat([F.interpolate(m, scale_factor=2.0), b], 1))
        a = self.u1(torch.cat([F.interpolate(b, scale_factor=2.0), a], 1))
        return self.out(a)[:, 0]


def prep(x):
    return x.float() / 255.0


def fit(model, xtr, ytr, epochs, lr):
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    n = len(xtr)
    for ep in range(epochs):
        model.train()
        perm = torch.randperm(n)
        total = 0.0
        for i in range(0, n, 16):
            idx = perm[i:i + 16]
            x, y = prep(xtr[idx]), ytr[idx]
            if torch.rand(1) < 0.5:
                x, y = x.flip(-1), y.flip(-1)
            keep = y != 255
            loss = F.binary_cross_entropy_with_logits(model(x)[keep], y[keep].float())
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        print(f"  epoch {ep + 1}/{epochs} loss {total / n:.4f}", flush=True)


def score(model, x, y):
    model.eval()
    tp = fp = fn = tn = 0
    edge_ok = edge_n = 0
    with torch.no_grad():
        for i in range(0, len(x), 32):
            p = model(prep(x[i:i + 32])) > 0
            t = y[i:i + 32]
            keep = t != 255
            t1 = t == 1
            tp += (p & t1 & keep).sum().item()
            fp += (p & ~t1 & keep).sum().item()
            fn += (~p & t1 & keep).sum().item()
            tn += (~p & ~t1 & keep).sum().item()
            # pixels within 3 px of the labelled shoreline: the hard part
            tf = t1.float()[:, None]
            near = (F.max_pool2d(tf, 7, 1, 3) != -F.max_pool2d(-tf, 7, 1, 3))[:, 0] & keep
            edge_ok += ((p == t1) & near).sum().item()
            edge_n += near.sum().item()
    return {"water_iou": round(tp / (tp + fp + fn), 4), "accuracy": round((tp + tn) / (tp + fp + fn + tn), 4),
            "near_shore_accuracy": round(edge_ok / max(edge_n, 1), 4)}


def main():
    years = sorted(int(f[:4]) for f in os.listdir(f"{ROOT}/out/rgb") if f.endswith(".npy"))
    t0 = time.time()
    xtr, ytr = tiles(years, 0, TRAIN_TO_ROW, 90)
    xte, yte = tiles(years, TEST_FROM_ROW, H, 40)
    print(f"{len(years)} years; train tiles {len(xtr)}, test tiles {len(xte)} ({time.time() - t0:.0f}s)", flush=True)

    print("baseline: per-pixel colour rule")
    base = nn.Sequential(nn.Conv2d(3, 1, 1), nn.Flatten(0, 1))
    fit(base, xtr, ytr, 3, 0.05)
    b = score(base, xte, yte)
    print("  ", b)

    print("network")
    net = UNet()
    params = sum(p.numel() for p in net.parameters())
    fit(net, xtr, ytr, int(sys.argv[1]) if len(sys.argv) > 1 else 8, 2e-3)
    s = score(net, xte, yte)
    print("  ", s)
    torch.save(net.state_dict(), f"{ROOT}/ml/water_unet.pt")
    json.dump({"years": [years[0], years[-1]], "train_tiles": len(xtr), "test_tiles": len(xte),
               "tile_px": TILE, "parameters": params, "baseline": b, "network": s,
               "test_area": "south of the Kura delta, never seen in training"},
              open(f"{ROOT}/site/model.json", "w"), indent=1)
    print(f"done in {time.time() - t0:.0f}s, {params} parameters")


if __name__ == "__main__":
    main()
