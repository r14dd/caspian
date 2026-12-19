/* The water U-Net, forward pass in plain typed arrays. Runs as a Web Worker for site/lab/net.js, and
   loads in Node unchanged (module.exports at the bottom) so the same maths can be checked against PyTorch.

   Weights: net.json lists each layer (conv3x3 or 1x1 with its BatchNorm already fused in) and the byte
   offsets of its float32 weights [out][in][k][k] and bias [out] inside net.bin.
   Messages in:  {type:'init', base, fixture?}  then  {type:'run', id, rgba}   (rgba: 128 x 128 x 4 bytes)
   Messages out: {type:'ready', fixture}  and  {type:'result', id, ms, logits, acts}  */
(function () {
  'use strict';

  var T = 128;

  /* out = relu?(conv(in) + bias), padding 1; in and out are planar [channel][h][w] */
  function conv(inp, cin, w, h, L, W, relu) {
    var cout = L.out, k = L.k, hw = w * h, out = new Float32Array(cout * hw);
    var wo = L.w / 4, bo = L.b / 4, oc, ic, y, x, o, i, wb, b, v, oi, r0, r1, r2, s, wv;
    var a0, a1, a2, a3, a4, a5, a6, a7, a8, last = w - 1;
    for (oc = 0; oc < cout; oc++) {
      o = oc * hw;
      b = W[bo + oc];
      for (i = 0; i < hw; i++) out[o + i] = b;
      for (ic = 0; ic < cin; ic++) {
        i = ic * hw;
        wb = wo + (oc * cin + ic) * k * k;
        if (k === 1) {
          wv = W[wb];
          for (x = 0; x < hw; x++) out[o + x] += wv * inp[i + x];
          continue;
        }
        // one pass over the plane: the nine taps of each output pixel are added together, so the
        // output row is read and written once per input channel; rows outside the plane count as 0
        for (y = 0; y < h; y++) {
          oi = o + y * w;
          r1 = i + y * w;
          r0 = y > 0 ? r1 - w : r1;
          r2 = y < h - 1 ? r1 + w : r1;
          s = y > 0 ? 1 : 0;
          a0 = W[wb] * s; a1 = W[wb + 1] * s; a2 = W[wb + 2] * s;
          a3 = W[wb + 3]; a4 = W[wb + 4]; a5 = W[wb + 5];
          s = y < h - 1 ? 1 : 0;
          a6 = W[wb + 6] * s; a7 = W[wb + 7] * s; a8 = W[wb + 8] * s;
          out[oi] += a1 * inp[r0] + a2 * inp[r0 + 1] + a4 * inp[r1] + a5 * inp[r1 + 1] + a7 * inp[r2] + a8 * inp[r2 + 1];
          for (x = 1; x < last; x++) {
            out[oi + x] += a0 * inp[r0 + x - 1] + a1 * inp[r0 + x] + a2 * inp[r0 + x + 1] +
              a3 * inp[r1 + x - 1] + a4 * inp[r1 + x] + a5 * inp[r1 + x + 1] +
              a6 * inp[r2 + x - 1] + a7 * inp[r2 + x] + a8 * inp[r2 + x + 1];
          }
          out[oi + last] += a0 * inp[r0 + last - 1] + a1 * inp[r0 + last] + a3 * inp[r1 + last - 1] + a4 * inp[r1 + last] +
            a6 * inp[r2 + last - 1] + a7 * inp[r2 + last];
        }
      }
      if (relu) {
        for (i = 0; i < hw; i++) { v = out[o + i]; if (v < 0) out[o + i] = 0; }
      }
    }
    return out;
  }

  function block(inp, cin, w, h, a, b, W) {
    return conv(conv(inp, cin, w, h, a, W, true), a.out, w, h, b, W, true);
  }

  function pool(inp, c, w, h) {
    var w2 = w >> 1, h2 = h >> 1, out = new Float32Array(c * w2 * h2), ch, y, x, i, j, m, v;
    for (ch = 0; ch < c; ch++) {
      for (y = 0; y < h2; y++) {
        for (x = 0; x < w2; x++) {
          i = ch * w * h + 2 * y * w + 2 * x;
          m = inp[i];
          v = inp[i + 1]; if (v > m) m = v;
          v = inp[i + w]; if (v > m) m = v;
          v = inp[i + w + 1]; if (v > m) m = v;
          out[ch * w2 * h2 + y * w2 + x] = m;
        }
      }
    }
    return out;
  }

  /* nearest-neighbour x2 of `a` (ac channels), then the skip tensor `s` (sc channels) behind it */
  function upCat(a, ac, w, h, s, sc) {
    var w2 = w * 2, h2 = h * 2, hw2 = w2 * h2, out = new Float32Array((ac + sc) * hw2), ch, y, x, v, o;
    for (ch = 0; ch < ac; ch++) {
      for (y = 0; y < h2; y++) {
        o = ch * hw2 + y * w2;
        for (x = 0; x < w2; x++) out[o + x] = a[ch * w * h + (y >> 1) * w + (x >> 1)];
      }
    }
    out.set(s, ac * hw2);
    return out;
  }

  /* each map scaled to 0..255 on its own; flat maps (nothing switched on, or all equal) are marked */
  function pack(a, c, w, h, id) {
    var hw = w * h, u8 = new Uint8Array(c * hw), flat = new Uint8Array(c), hi = new Float32Array(c);
    var ch, i, lo, mx, v, s;
    for (ch = 0; ch < c; ch++) {
      lo = Infinity; mx = -Infinity;
      for (i = 0; i < hw; i++) { v = a[ch * hw + i]; if (v < lo) lo = v; if (v > mx) mx = v; }
      hi[ch] = mx;
      if (!(mx > lo)) { flat[ch] = 1; continue; }
      s = 255 / (mx - lo);
      for (i = 0; i < hw; i++) u8[ch * hw + i] = (a[ch * hw + i] - lo) * s + 0.5;
    }
    return { id: id, c: c, w: w, h: h, u8: u8, flat: flat, hi: hi };
  }

  /* rgba: T x T x 4 bytes. Returns the logits (water where > 0) and the 5 block outputs. */
  function forward(net, rgba, keep) {
    var W = net.W, L = net.L, hw = T * T, x = new Float32Array(3 * hw), i, c = 16;
    for (i = 0; i < hw; i++) {
      x[i] = rgba[i * 4] / 255;
      x[hw + i] = rgba[i * 4 + 1] / 255;
      x[2 * hw + i] = rgba[i * 4 + 2] / 255;
    }
    var a = block(x, 3, T, T, L.d1a, L.d1b, W);
    var b = block(pool(a, c, T, T), c, 64, 64, L.d2a, L.d2b, W);
    var m = block(pool(b, 2 * c, 64, 64), 2 * c, 32, 32, L.d3a, L.d3b, W);
    var u2 = block(upCat(m, 4 * c, 32, 32, b, 2 * c), 6 * c, 64, 64, L.u2a, L.u2b, W);
    var u1 = block(upCat(u2, 2 * c, 64, 64, a, c), 3 * c, T, T, L.u1a, L.u1b, W);
    var logits = conv(u1, c, T, T, L.out, W, false);
    var acts = keep === false ? null : [
      pack(a, c, T, T, 'd1'), pack(b, 2 * c, 64, 64, 'd2'), pack(m, 4 * c, 32, 32, 'd3'),
      pack(u2, 2 * c, 64, 64, 'u2'), pack(u1, c, T, T, 'u1')
    ];
    return { logits: logits, acts: acts };
  }

  /* net.json (parsed) + net.bin (ArrayBuffer) -> what forward() takes */
  function build(meta, buf) {
    var L = {};
    meta.layers.forEach(function (l) { L[l.name] = l; });
    return { L: L, W: new Float32Array(buf, 0, meta.fixture.patch / 4), meta: meta };
  }

  var api = { forward: forward, build: build, T: T };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;

  if (typeof self !== 'undefined' && typeof importScripts === 'function') {
    var net = null;
    self.onmessage = function (e) {
      var m = e.data;
      if (m.type === 'init') {
        Promise.all([fetch(m.base + 'net.json').then(function (r) { return r.json(); }),
                     fetch(m.base + 'net.bin').then(function (r) { return r.arrayBuffer(); })])
          .then(function (r) {
            var meta = r[0], buf = r[1], f = meta.fixture, px = new Uint8Array(buf, f.patch, T * T * 3), rgba = new Uint8ClampedArray(T * T * 4), i;
            net = build(meta, buf);
            for (i = 0; i < T * T; i++) { rgba[i * 4] = px[i * 3]; rgba[i * 4 + 1] = px[i * 3 + 1]; rgba[i * 4 + 2] = px[i * 3 + 2]; rgba[i * 4 + 3] = 255; }
            self.postMessage({ type: 'ready', meta: meta, fixture: !m.fixture ? null : { rgba: rgba, logits: new Float32Array(buf.slice(f.logits, f.logits + T * T * 4)) } });
          })
          .catch(function (err) { self.postMessage({ type: 'error', message: String(err) }); });
      } else if (m.type === 'run' && net) {
        var t0 = performance.now(), r = forward(net, m.rgba), ms = performance.now() - t0, tr = [r.logits.buffer];
        r.acts.forEach(function (a) { tr.push(a.u8.buffer, a.flat.buffer, a.hi.buffer); });
        self.postMessage({ type: 'result', id: m.id, ms: ms, logits: r.logits, acts: r.acts }, tr);
      }
    };
  }
})();
