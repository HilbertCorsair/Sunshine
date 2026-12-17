# Sunshine

Open a diffraction image. Look closely. Nothing else asked.

![Sunshine showing a synthetic dataset](docs/sunshine.png)

- **Reads** EIGER-style HDF5 (`*_master.h5`) and CBF series (`name_0001.cbf`…)
- **Sums** 1 to 50 frames, at full resolution
- **Shows** resolution and ice rings, spots, counts and d-spacing, any area in 3D
- **Follows** a running collection, frame by frame (HDF5)
- **Stays** on your machine: no login, and your data is only ever read

## Install

Python ≥ 3.11. Node ≥ 20 and pnpm 10 (`npm install -g pnpm@10`) to build the page.

    cd ui && pnpm install --frozen-lockfile && pnpm build && cd ..
    python3 -m venv .venv
    .venv/bin/pip install .

To update: pull, then repeat.

## Use

    .venv/bin/sunshine                  # opens the browser
    .venv/bin/sunshine /path/to/data    # a folder, a *_master.h5 or a .cbf

| Do | To |
|---|---|
| drag | select an area, see it in 3D |
| click | open the spot under the pointer |
| wheel · shift-drag · ctrl-drag | zoom · pan · zoom to a box |
| ← → (with shift: 10) | step through frames |
| **Follow live** | go where the detector goes |

The address bar holds the view. Share it or bookmark it.

Settings: copy [`sunshine.toml`](sunshine.toml) to `~/.config/sunshine.toml`.
Options: `--port`, `--config FILE`, `--no-browser`.

> Sunshine listens on 127.0.0.1 only. Without a login, anyone on the same machine
> can open it while it runs, and see what the person who started it can read.

How it works, and why: [docs/how-it-works.md](docs/how-it-works.md).

## Gratitude

Little here is new. Others found the way; we walked it with thanks.

| Project | By | What it taught us |
|---|---|---|
| [adxv](https://adxv.scripps.edu/adxv.html) ([about](https://docs.desy.de/maxwell/applications/adxv/)) | Andrew Arvai, Scripps Research | A spot seen as a surface in 3D. Summing frames to lift weak signal. Following the beamline live. |
| [Braggy](https://github.com/marcus-oscarsson/braggy) | Marcus Oskarsson | Diffraction belongs in a browser: a small Python server, a file panel, CBF beside HDF5. |
| Braggy 2 (prototype, no longer public) | [Axel Bocciarelli](https://github.com/axelboc) | h5web as the canvas. Rings, beam centre and readout drawn in the page. The frame in the address. |
| [Pumpkin](https://github.com/epanepucci/pumpkin) | Ezequiel Panepucci, Matheus Bernardi | Contrast set from percentiles, so hot pixels don't decide. Scrubbing and playing a series. d-spacing under the pointer. |

And the ground we stand on:
[MXCuBE](https://github.com/mxcube), where this viewer began;
[h5web](https://github.com/silx-kit/h5web) and
[FabIO](https://github.com/silx-kit/fabio) from silx-kit;
[h5py](https://www.h5py.org), [hdf5plugin](https://github.com/silx-kit/hdf5plugin),
[three.js](https://threejs.org), [FastAPI](https://fastapi.tiangolo.com);
and everyone who gave them their evenings.

If your name belongs here and is missing, the fault is ours. Please tell us.

## Licence

LGPL v3 or later: [COPYING.LESSER](COPYING.LESSER), [COPYING](COPYING).
