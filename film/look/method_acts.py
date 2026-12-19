"""Real activations of ml/water_unet.pt on the Kura window, 1995, for the s3 walk-through.
Hooks the output of each UNet block of ml/train.py (d1, d2, d3, u2, u1; each ends in ReLU) and the output conv.
Per stage: mean absolute activation over channels, stretched between its own 2nd and 98th percentile, as uint8, at the
stage's own grid. Also the probability map (sigmoid of the output). Writes out/film/look_cache/method_acts.npz and
method_acts.json (layer names, channel counts, grid sizes read from the tensors).
Run:  nice -n 19 ml/.venv/bin/python film/look/method_acts.py"""
import json
import os
import sys

import numpy as np
import torch

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, f"{ROOT}/ml")
sys.path.insert(0, f"{ROOT}/film/look")
import method_net as mn  # noqa: E402

torch.set_num_threads(2)


def main(year=1995):
    net = mn.load()
    got, meta = {}, {}

    def hook(name):
        def f(_, __, out):
            a = out[0].detach().abs().mean(0).numpy()
            got[name] = a
            meta[name] = {"channels": int(out.shape[1]), "rows": int(out.shape[2]), "cols": int(out.shape[3])}
        return f

    for n in ("d1", "d2", "d3", "u2", "u1"):
        getattr(net, n).register_forward_hook(hook(n))
    rgb = np.load(f"{ROOT}/out/rgb/{year}.npy", mmap_mode="r")
    pad = 4 - mn.WW % 4
    x = torch.from_numpy(np.ascontiguousarray(rgb[:, mn.Y0:mn.Y0 + mn.HH, mn.X0:mn.X0 + mn.WW + pad])).float()[None] / 255.0
    meta["input"] = {"channels": 3, "rows": int(x.shape[2]), "cols": int(x.shape[3])}
    with torch.no_grad():
        lg = net(x)[0].numpy()
    meta["out"] = {"channels": 1, "rows": int(lg.shape[0]), "cols": int(lg.shape[1])}
    outd = {}
    for n, a in got.items():
        lo, hi = np.percentile(a, 2), np.percentile(a, 98)
        outd[n] = (np.clip((a - lo) / (hi - lo), 0, 1) * 255).astype("u1")
    outd["prob"] = (1 / (1 + np.exp(-lg))).astype("f4")
    np.savez_compressed(f"{ROOT}/out/film/look_cache/method_acts.npz", **outd)
    json.dump(meta, open(f"{ROOT}/out/film/look_cache/method_acts.json", "w"))
    print(meta, "water frac (p>0.5): %.3f" % (outd["prob"] > 0.5).mean())


if __name__ == "__main__":
    main()
