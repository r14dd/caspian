import sys, numpy as np
from scipy import ndimage
sys.path.insert(0, ".")
from caspian.maps.series import H, W, PX_KM2, load, sea
ws = []
for y in range(1990, 2027):
    try: ws.append(load(y)[0])
    except FileNotFoundError: pass
st = np.stack(ws); changed = st.any(0) & ~st.all(0)
s95 = sea(ws[5]); near = s95 & (ndimage.distance_transform_edt(s95) <= 10000 / 60)  # 1995 is index 5
cn = changed & near
print("grid km2", round(H * W * PX_KM2), "changed km2", round(changed.sum() * PX_KM2), "changed&near10km km2", round(cn.sum() * PX_KM2))
print("30 m px changed&near", int(cn.sum() * 4))
T = 256  # 512 px at 30 m = 256 px at 60 m
for name, m in (("changed", changed), ("changed&near", cn)):
    th, tw = -(-H // T), -(-W // T)
    pad = np.zeros((th * T, tw * T), bool); pad[:H, :W] = m
    hit = pad.reshape(th, T, tw, T).any((1, 3))
    print(name, "512px tiles hit", int(hit.sum()), "of", th * tw, f"= {hit.mean():.0%}")
