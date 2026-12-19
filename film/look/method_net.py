"""The network for net.png: reproduce out/train.log's water IoU, then draw its map of the Kura window.

1. Rebuilds the test tiles the way ml/train.py main() does (same seeds, same call order, rows from 4100
   south) and scores ml/water_unet.pt on them. out/train.log reports 0.8081; with today's out/rgb (rebuilt
   after training) this gives 0.7958, so the logged figure is not reproduced exactly.
2. Runs the network on the Kura window of out/rgb/YEAR.npy (all rows are 4180 and south: held out) and saves
   the logits to out/film/look_cache/method_net_kura_YEAR.npy.
Needs torch:  nice -n 19 ml/.venv/bin/python film/look/method_net.py [year]"""
import os
import sys

import numpy as np
import torch

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, f"{ROOT}/ml")
import train as T  # noqa: E402  (module level only reads islands.json and seeds)

torch.set_num_threads(2)
CACHE = f"{ROOT}/out/film/look_cache"
X0, Y0, WW, HH = 752, 4180, 878, 940


def load():
    net = T.UNet()
    net.load_state_dict(torch.load(f"{ROOT}/ml/water_unet.pt", map_location="cpu"))
    net.eval()
    return net


def reproduce(net):
    years = sorted(int(f[:4]) for f in os.listdir(f"{ROOT}/out/rgb") if f.endswith(".npy"))
    T.tiles(years, 0, T.TRAIN_TO_ROW, 90)                    # advances the generator exactly as training did
    xte, yte = T.tiles(years, T.TEST_FROM_ROW, T.H, 40)
    print("test tiles", len(xte), T.score(net, xte, yte))


def infer(net, year):
    rgb = np.load(f"{ROOT}/out/rgb/{year}.npy", mmap_mode="r")
    pad = 4 - WW % 4                                          # two pools: width must divide by 4
    x = torch.from_numpy(np.ascontiguousarray(rgb[:, Y0:Y0 + HH, X0:X0 + WW + pad])).float()[None] / 255.0
    with torch.no_grad():
        lg = net(x)[0].numpy()[:, :WW]
    np.save(f"{CACHE}/method_net_kura_{year}.npy", lg.astype("f4"))
    return lg


if __name__ == "__main__":
    year = int(sys.argv[1]) if len(sys.argv) > 1 else 1995
    net = load()
    reproduce(net)
    lg = infer(net, year)
    z = np.load(f"{ROOT}/out/masks/{year}.npz")
    w = np.unpackbits(z["water"])[: T.H * T.W].reshape(T.H, T.W).astype(bool)[Y0:Y0 + HH, X0:X0 + WW]
    p = lg > 0
    print(year, "Kura window: network water fraction %.3f, index water fraction %.3f, IoU %.4f"
          % (p.mean(), w.mean(), (p & w).sum() / (p | w).sum()))
