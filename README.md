# Sunshine

A standalone viewer for diffraction images: the MXCuBE "Data vis." tab without
MXCuBE. It runs on your own machine, needs no login, and never writes to the data.

- EIGER-style HDF5 (`*_master.h5` with its data files) and CBF series
  (`name_0001.cbf`, `name_0002.cbf`...; one dataset per prefix)
- sums of 1 to 50 frames at full resolution
- resolution and ice rings, spots, 3D view of an area, contrast and colour maps
- follows running collections through the detector's Redis channel (HDF5)

## Install

Needs Python 3.11 or newer, and Node 20 or newer to build the page.

    cd ui && npm ci && npm run build && cd ..
    python3 -m venv .venv          # or use a conda environment
    .venv/bin/pip install .

After an update, run the same commands again.

## Use

    .venv/bin/sunshine                     # opens the browser
    .venv/bin/sunshine /path/to/folder     # or a *_master.h5 or .cbf file

`--port`, `--config FILE` and `--no-browser` are optional. If the port is taken,
the next free one is used. Ctrl-C stops it.

To change the start folder, the Redis server or the number of decoding processes,
copy `sunshine.toml` to `~/.config/sunshine.toml` and edit it. The file shows the
default values.

The address of a view (dataset, frames, area) can be bookmarked.

**Access:** Sunshine listens on 127.0.0.1 only. It has no login, so anyone logged
in on the same machine can open it while it runs, and read the images that the
person who started it can read.

## CBF notes

- Frame N is the Nth file present, so a missing file shifts the later numbers.
- Geometry comes from the PILATUS header lines. Values missing there fall back to
  defaults (beam at the image centre, 100 mm, 1 Å), which makes the rings wrong.
- Pixels that are negative in the first frame are masked.

## Develop

    pip install -e '.[test]' && pytest
    sunshine --no-browser      # in one terminal
    cd ui && npm start         # in another: page with live reload

| Where | What |
|---|---|
| `sunshine/app.py` | HTTP API |
| `sunshine/live.py` | Redis feed, and preparing the next sum |
| `sunshine/browse.py` | folder listing |
| `sunshine/reader/` | HDF5 and CBF readers, decoding processes |
| `ui/src/DataViewer/` | the page |

`python -m sunshine.reader.synth DIR` writes a small synthetic dataset to try.

The reader and the page come from the MXCuBE data viewer (LGPL v3 or later; see
`COPYING` and `COPYING.LESSER`).
