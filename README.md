# Caspian shoreline

**How far the Caspian Sea has pulled back from Azerbaijan's coast since 1995, measured from free Landsat images.**

The page: [riad.cc/caspian](https://riad.cc/caspian/).

<p align="center">
  <img src="film/preview.gif" width="720" alt="Gizil-Aghaj bay from 1995 to 2026: the water's edge runs back from the yellow 1995 shoreline and the uncovered seabed fills in behind it">
</p>

Yellow is the 1995 shoreline, terracotta is seabed uncovered since. This is the opening of the
[two-minute film](#the-film).

By Riad Mukhtarov.

I measured how far the Caspian Sea has pulled back from Azerbaijan's coast, from free Landsat
satellite images, and show it on a static English and Azerbaijani page in `site/`. Measured
against the 1995 sea level peak, the sea had uncovered about 640 km² of seabed by 2026, within
10 km of the 1995 shoreline, give or take 150 km². The 2021 shoreline agrees with ESA WorldCover
to within one pixel; the 1995 shoreline has no outside check at all, and that is the weak point.

## What the page shows

- A map with a year slider from 1990 to 2026 and a play button, for the whole coast and three
  close-ups: Absheron, the Kura delta and Gizil-Aghaj bay. Views: detected shorelines (one
  colour per year, 1995 to 2026), satellite photo, plain map, model test.
- Satellite photos with the detected shoreline on top, 60 m per pixel, and 30 m on large screens.
  Point at any spot to see whether it was water or land in each year. New islands are boxed.
- Two charts: seabed exposed since 1995, and sea level compared with 1995. A list of named
  places and how far the water's edge has moved at each, in metres.
- A Future view: where new land would appear if the sea fell 0.25 to 1 m further. It is a
  what-if, not a forecast, and the page says so.
- "Whole sea and 1977": the 1995 to 2026 change for the whole Caspian, and a slider comparing
  the Kura delta in 1977 and 2024.
- "Methods": a small neural network you can run in the browser, how one pixel is decided as
  water, sea level against exposed seabed, the 2018 to 2026 forecast test, its uncertainty, and
  the outside checks and known problems.
- The film with English captions, below the charts, and a dark and a light mode that follow the choice made on riad.cc.

## The film

A two-minute narrated film of the result, in 1080p: `caspian_film.mp4` on the
[releases page](https://github.com/r14dd/caspian/releases/latest) (301 MB).

- Every frame is drawn in Python from the same yearly water maps and photos as the page
  (`film/look/`). `film/shots.json` is the cue sheet: eight segments with their start times and
  the voice and sound cues. `film/assemble.sh` joins the segments with one-second dissolves and
  lays the mix under them.
- The sound is built in `film/sound/`. The narration is a synthesised voice, over a public
  domain orchestral recording, with public domain and CC0 field recordings underneath.
- In the opening the shoreline passes through 19 measured years between 1995 and 2026. Between
  those years its position is interpolated, not measured.
- The headline numbers on screen (640 km², 22,600 km², 1.4 km, the two sea levels) are the
  page's numbers. The per-step counts, such as the pixel and patch counts, are computed in the
  film scripts from the same water maps.
- The film scripts read the pipeline's working files in `out/`, which are not committed, so
  they run only after the pipeline has.

## Layout

- `src/caspian/`: the pipeline, as a package of five subpackages:
  - `maps/`: Landsat to yearly water maps, photos, shorelines, islands, places, sea level.
  - `future/`: seabed depth, the lowered-sea simulation and the forecast model.
  - `checks/`: validation against outside products and between satellites.
  - `whole/`: water masks and seabed change for the whole Caspian.
  - `lab/`: the exhibits for the Methods page, and the 1977 ground work behind them.
- `site/`: the static page and every output it shows.
- `qa/`: Node and Playwright tests of the page, `run_all.sh` to run them, and `tools/` with the helper scripts.
- `ml/`: the PyTorch U-Net and its export, and the OmniWaterMask second opinion (own environments).
- `film/`: the film. `look/` draws the picture, `sound/` builds the narration and the mix,
  `shots.json` is the cue sheet and `assemble.sh` joins it all.
- `research/`: dated one-off experiments and superseded first versions.
- `data/`: small committed inputs. `out/`: working files, not committed.

## How it works

1. Imagery: `caspian.maps.series` reads Landsat Collection 2 Level 2 scenes for June to September of each
   year from Microsoft Planetary Computer, on a 60 m grid. It keeps up to three scenes per
   satellite path and row; Landsat 7 goes last because its later scenes are striped.
2. Water index: a pixel is water if the infrared index MNDWI is above 0, or the USGS water flag
   is set. The flag is needed because the index misreads dark deep water in Landsat 8 and 9.
3. Vote: the scenes of one year vote per pixel and the majority wins. A pixel with no clear
   view takes last year's value.
4. Open sea: the largest connected water area is the sea (`series.sea`). Seabed exposed is open
   sea in 1995 that is not water in a later year, counted within 10 km of the 1995 shoreline
   (`caspian.maps.frames`, which also writes `site/data.json` and the map frames).
5. Sea level: `caspian.maps.level` averages the NASA Global Water Monitor altimeter series for June to
   September into `data/level.csv`. `caspian.maps.islands` follows islands from year to year.
6. Pictures: `caspian.maps.composite` makes a median of up to three clear views per year,
   `caspian.maps.photos` cuts the site photos, `caspian.maps.sharp` the 30 m ones,
   `caspian.maps.rings` the shoreline lines, `caspian.maps.history` the per-pixel memory behind
   the probe, `caspian.maps.places` the places list (names from OpenStreetMap).
7. Seabed depth: `caspian.future.depth` estimates ground height from the yearly maps and sea levels,
   and `caspian.future.sim` lowers the sea on it using NOAA ETOPO 2022 below today's level. The
   Future view no longer uses this; it uses the forecast. `caspian.future.sdb` tried depth from
   water colour and failed.
8. The two trained models. `caspian.future.forecast` is a gradient boosting model (scikit-learn) that is
   given data up to 2018 and asked where new land appears by 2026; `caspian.future.forecast future` writes
   the Future view. `ml/train.py` is a small U-Net (PyTorch) that finds water in colour photos;
   the page uses it only in the Methods exhibit.
9. Checks: `caspian.checks.validate`, `caspian.checks.validate1995*`,
   `caspian.checks.validate_io_growth` and `caspian.checks.bridge` compare the maps with
   outside products and between satellites. `ml/second.py` runs OmniWaterMask, a
   pretrained model by others, as a second opinion on 2026.
10. Whole sea and 1977: `caspian.whole.whole` builds water masks for the whole Caspian, one small file per
    scene; `caspian.whole.whole_area`, `caspian.whole.whole_check`, `caspian.whole.whole_range`
    and `caspian.lab.lab_whole` use them. The 1977 work is in `research/2026-12-17/`,
    `caspian.lab.ground_1977` and `caspian.lab.lab_kura77`.

## Run it

View the page: `python3 -m http.server --directory site`, then open the address it prints.
`site/` holds every output, so the page needs no pipeline run.

Set up Python 3.12 with `uv sync`. PyTorch is not in `pyproject.toml`: `ml/train.py` needs it,
and `ml/lab_net.py` is run with `ml/.venv/bin/python`. `ml/second.py` needs its own environment;
its header gives the install commands.

Run from the repo root, for example `uv run python -m caspian.maps.series`. `out/` is not
committed, so everything that follows starts from `caspian.maps.series`.

| Script | Writes |
| --- | --- |
| `caspian.maps.series` | yearly masks in `out/masks/`, `out/series.csv` |
| `caspian.maps.frames` | `site/frames/`, `site/data.json` |
| `caspian.maps.islands` | `site/islands.json` |
| `caspian.maps.composite` | `out/refl/`, `out/rgb/` |
| `caspian.maps.photos`, `caspian.maps.sharp` | `site/photos/`, `site/overlay/` |
| `caspian.maps.rings`, `caspian.maps.history` | `site/rings/`, `site/history/` |
| `caspian.maps.places` | `site/places.json` |
| `caspian.future.forecast` (also `retest`, `export`, `future`) | `site/future*`, `site/hindcast*` |
| `ml/train.py` | `ml/water_unet.pt`, `site/model.json` |
| `caspian.lab.lab_*` | `site/lab/` |

Large downloads: `caspian.maps.series`, `caspian.maps.composite` and `caspian.maps.sharp` read
Landsat scenes over the network. `caspian.whole.whole` reads thousands of scenes, 8,314 in the
whole-sea run. `caspian.checks.validate`, `caspian.checks.validate1995`,
`caspian.checks.validate1995_monthly`, `caspian.checks.bridge` and `caspian.maps.islands_review`
fetch data too, and `caspian.maps.places` queries OpenStreetMap unless `data/osm_places.json` is
cached. Script headers say more.

## Tests

`qa/` holds Node scripts that drive the page in Chrome with Playwright (`playwright-core`).
Run `npm install` in `qa/` once; Chrome is expected at the macOS path set in `qa/lib.js`.

- All suites: `bash qa/run_all.sh`. It serves `site/` on a free port, runs the 22 suites one at
  a time, prints one line per suite (exit code and number of `FAIL` lines) and ends with
  `ALL SUITES PASSED` or the number of suites with failures. Logs go to `out/qa-logs/<suite>.log`.
- One suite: serve the site yourself (`python3 -m http.server 8765 --directory site`) and run
  `node qa/probe_qa.js`. Every suite reads the page address from `QA_URL` (default
  `http://localhost:8765/`), for example `QA_URL=http://localhost:9000/ node qa/widths_qa.js`.
- Each suite prints `PASS` or `FAIL` per check and exits non-zero when any check failed.
  `widths_qa.js` covers window widths between phone and 1280 px.
- `qa/tools/` holds scripts that are not tests: `az_review.js` (the Azerbaijani review sheet,
  `out/az_review.html`), `share.js` (the share clip), and screenshot helpers. Run them from the
  repo root, for example `node qa/tools/az_review.js`.

## Limits

The full log is in `LIMITS.md`; these are the main ones.

- The 1995 shoreline has no outside check, and a 1996 radar check failed (345 m against 60 m).
- The ±150 km² is a one-pixel bias along the 1995 edge; my later error budget gives 560 to 740.
- What counts as water moves the answer: open sea only gives 719 km² instead of 644.
- Pixels are 60 m, and a satellite-to-satellite check failed its bar, so no sensor correction.
- The forecast passed 12 of 15 retests, with total area off by up to 29%: a what-if only.

## Data and credits

- Landsat imagery courtesy of the U.S. Geological Survey, accessed through Microsoft Planetary
  Computer.
- Sea level courtesy of NASA and the USDA/FAS (Global Water Monitor).
- Seabed depths: NOAA ETOPO 2022 (`data/etopo_caspian.tif`, used by `caspian.future.sim`).
- Land cover: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021)
  processed by ESA WorldCover consortium, CC BY 4.0.
- Radar images: ERS-1 and ERS-2, produced from ESA remote sensing data (European Space Agency -
  ESA). Used only in the checks under `research/`.
- Place names © OpenStreetMap contributors.
- Water maps of the EC Joint Research Centre (Global Surface Water, Pekel et al. 2016, CC BY 4.0),
  used in `caspian.checks.validate1995*`.
- Annual land cover by Impact Observatory, used in `caspian.checks.validate`.
- Sentinel-2 images: contains modified Copernicus Sentinel data, used in `caspian.maps.islands_review`.
- OmniWaterMask (MIT licence), pretrained by its authors, used in `ml/second.py`.
- Film, whole-Caspian picture: NASA Worldview snapshot, VIIRS (Suomi NPP) corrected reflectance,
  22 August 2026.
- Film, music: Grieg, Peer Gynt Suite No. 1, Op. 46, II. The Death of Aase, played by the Musopen
  Symphony and released into the public domain by Musopen (Wikimedia Commons).
- Film, sound: "Waves.ogg" by Dsw4 (public domain, Wikimedia Commons), "Viento Collserola Sobre
  Chaparro" by Albert Murillo (CC0, Internet Archive) and an SLR shutter recording by Smial (CC0,
  Wikimedia Commons).
- Film, narration: synthesised with the Kokoro text-to-speech model (Apache 2.0) through
  kokoro-onnx (MIT licence).
- Fonts: Manrope, JetBrains Mono and Cormorant Garamond, in `site/fonts/`, each under the SIL Open
  Font License (`site/fonts/OFL-*.txt`). One letter Manrope lacks (the capital schwa) comes from
  Schibsted Grotesk, and two maths signs from Noto Sans Math, under the same licence.

## Licence

My code is under the MIT licence, see `LICENSE`. The satellite data and every third-party
dataset listed above keep their own terms; the MIT licence does not cover them.
