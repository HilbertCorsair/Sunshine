"""CBF series."""

import os

import numpy as np

from conftest import write_cbf
from sunshine.reader import nxmx


def test_geometry_from_the_header(cbf):
    meta = nxmx.open_dataset(cbf[0]).meta
    assert (meta.nx, meta.ny, meta.nframes) == (200, 180, 5)
    assert (meta.beam_x, meta.beam_y) == (98.5, 87.25)
    assert np.isclose(meta.distance, 350.12) and np.isclose(meta.pixel_size, 0.172)
    assert (meta.wavelength, meta.saturation) == (0.97857, 1009869)
    assert (meta.exposure, meta.omega_start, meta.omega_step) == (0.1, 12.5, 0.2)
    assert meta.detector == "PILATUS3 6M, S/N 60-0000"


def test_sum_and_mask(cbf, pool):
    path, frames = cbf
    r = pool.call("roi", path, 2, 3, 0, 0, 200, 180)
    got = np.frombuffer(r["data"], "<f4").reshape(r["shape"])
    expected = sum(frames[1:4]).astype(np.float32)
    expected[frames[0] < 0] = np.nan
    assert np.array_equal(got, expected, equal_nan=True)


def test_growing_series(cbf):
    path, _ = cbf
    cache = nxmx.DatasetCache()
    assert cache.dataset(path).meta.nframes == 5
    folder = os.path.dirname(path)
    write_cbf(os.path.join(folder, "lyso_1_0006.cbf"), 6)
    write_cbf(os.path.join(folder, "other_1_0001.cbf"), 1)
    assert cache.frame(path, 6)[0].meta.nframes == 6
