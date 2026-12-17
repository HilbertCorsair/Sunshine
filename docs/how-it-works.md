# How it works

One idea: **decode once, far from the server; send once, small; draw in the browser.**

```
 disk ──► decode processes ──► worker ──► server ──► browser
 HDF5,    each sums a share    joins,     FastAPI,   WebGL: contrast, colour,
 CBF      of the frames        packs,     127.0.0.1  rings, 3D
                               caches
 detector ──► Redis ──► live feed ──┘
```

## The path of an image

1. **Ask.** The page requests `/api/image?path&frame&count`. One image loads at a
   time; while it does, only the latest wish is remembered. Scrubbing never queues.
2. **Route.** A hash of (path, frame, count) picks the worker. Image, histogram and
   crops of one sum meet in the same process, so it is decoded once.
3. **Sum.** Frames are split between decode processes, which add their share into
   shared memory. No frame crosses a pipe. Integers throughout, so sums are exact.
   A sum is capped at the overload level × frames.
4. **Pack.** Pixels become `uint32`, stored by byte plane: all lowest bytes, then the
   next. High bytes are nearly all zero and compress to almost nothing. Gzip runs in
   threads. Masked pixels are `0xFFFFFFFF`.
5. **Draw.** The browser inflates and unpacks to `float32` (masked → NaN). From here
   contrast, scale and colour cost the server nothing.
6. **Look ahead.** The next sum is prepared while you look at this one.

Measured on a 4-core laptop (8 threads), synthetic EIGER 16M, server side:
sum of 10 in 1.1 s, sum of 50 in 2.3 s. Real data will differ.

**Why processes?** h5py holds Python's global lock while decompressing. In the server,
one large frame would freeze everything.

## Live follow

For each data file written, the detector side publishes on a Redis channel:

```json
{"master": "/path/x_master.h5", "frame": "/path/x_data_000007.h5"}
```

The feed waits 1 s for the file to settle, reads which frames it holds, prepares the
newest sum, then announces it. The page asks `/api/live` every 0.5 s.

- A sum ends on the newest frame and reaches back through earlier files. While fewer
  frames exist than you asked for, it holds those that do.
- An announcement older than the page marks its dataset *collecting*, but never moves
  your view.
- A frame the open master does not know is tried once more on a fresh copy: network
  disks can be slow to tell.
- Redis away? It is retried, from 2 s up to 60 s apart. Everything else carries on.

*Polling, not a stream:* browsers allow six connections per host. With a
stream per tab, a few tabs would spend them all, and images would wait forever.

## Formats

| | HDF5 (NXmx) | CBF |
|---|---|---|
| A dataset is | a master and its data files | files sharing a prefix and digit count |
| Frame N is | image N | the Nth file present; gaps shift the count |
| Geometry from | the master | the PILATUS header lines |
| Mask from | `pixel_mask` | negative pixels of the first frame |
| Noticed as changed by | the master's time | the folder's time |
| Live follow | yes | no |

Missing geometry falls back to defaults (beam at the centre, 100 mm, 1 Å). The image
stays true; the rings do not.

## What the numbers mean

- **d-spacing, rings:** flat detector, normal to the beam. A tilted or 2θ-swung
  detector is not modelled.
- **Auto contrast:** 90, 99 or 99.9 % of the valid, non-zero pixels.
- **Spots:** local maxima above 6σ of their 64×64 px neighbourhood and 20 counts over
  it, the 500 strongest. For the eye, not for processing: an ice ring will fool it.
- **3D panel:** background is the 30th percentile of the area; *integrated* is what
  stands above it; FWHM assumes one round peak. Indicative, not a measurement.

## API

`GET`, under `/api`. Also at `/docs` while running.

| Route | Parameters | Answer |
|---|---|---|
| `browse` | `directory`, `deep` | folders and datasets, newest first; `deep` goes 3 levels down |
| `meta` | `path` | size, frames, geometry |
| `image` | `path`, `frame`, `count`, `ahead` | packed pixels, `X-Shape: rows,cols` |
| `roi` | the same, with `x`, `y`, `w`, `h` | `float32`, `X-Shape`, `X-Origin: x0,y0` |
| `histogram` | `path`, `frame`, `count` | log-spaced bins, percentiles |
| `spots` | `path`, `frame`, `count` | `x`, `y`, `counts`, `snr` |
| `live` | | the last announcement, or `null` |

Errors: 403 not an image or no permission · 404 not there · 416 frame or area outside ·
422 unreadable · 503 the decoder stopped, try again.

The page's address: `?path` `&frame` `&sum` `&peak=x,y,w,h` `&root=folder`.
Looks (theme, colours, width of the dataset panel: drag its edge, 232–464 px) stay in the
browser's `localStorage`.

## Settings

| Key | Default | Note |
|---|---|---|
| `port` | 8050 | if taken, the next free one |
| `start_folder` | `/data1-1/proxima1-soleil` | your home folder if absent |
| `workers` | 2 | each keeps up to 600 MB of recent images |
| `decode_processes` | 4 | per worker; more did not help on 4 cores |
| `redis_host` | `195.221.8.84` | `""` turns live follow off |
| `redis_port` | 6379 | |
| `redis_channel` | `dectris-frames` | |

## Safety

- Bound to 127.0.0.1. Requests under any other host name are refused, so no web page
  can slip in by renaming itself.
- Only `*_master.h5` and `.cbf` files are opened as datasets, always read-only.
- A request may take 180 s; then its worker is replaced.

## The code

| Where | What |
|---|---|
| `sunshine/__main__.py` | the command |
| `sunshine/app.py` | the API |
| `sunshine/browse.py` | folders and datasets |
| `sunshine/live.py` | Redis feed, preparing sums |
| `sunshine/reader/nxmx.py` | HDF5, sums, packing, histogram, cache |
| `sunshine/reader/cbf.py` | CBF series |
| `sunshine/reader/pool.py`, `worker.py` | the processes and their pipes |
| `sunshine/reader/spots.py` | spots to look at |
| `ui/src/DataViewer/` | the page: image, timeline, 3D, panels |

To work on it:

    pip install -e '.[test]' && pytest
    sunshine --no-browser        # one terminal
    cd ui && pnpm start          # another: the page, reloading as you edit

No data at hand? `python -m sunshine.reader.synth DIR` grows some.

## Not yet proven

Tested on synthetic images and a local Redis. Real EIGER and PILATUS files, and the
beamline feed, are still to come.
