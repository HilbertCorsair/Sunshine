"""HDF5 reader, packed images and worker pool."""

import gzip
import glob
import os
import shutil
import signal

import h5py
import numpy as np
import pytest

from sunshine.reader import nxmx, synth
from sunshine.reader.pool import WorkerError, WorkerPool


def test_meta_and_frames_across_containers(master):
    ds = nxmx.EigerDataset(master)
    assert (ds.meta.nx, ds.meta.ny, ds.meta.nframes, ds.meta.frames_per_container) == (
        200,
        180,
        6,
        4,
    )
    with h5py.File(master, "r") as f:
        raw5 = f["/entry/data/data_000002"][
            0
        ]  # frame 5 is the first of the 2nd container
    assert np.array_equal(ds.raw(5), raw5)
    summed = ds.frame(1, 2)
    assert np.isnan(summed[ds.mask]).all()
    with pytest.raises(IndexError):
        ds.frame(7)


def unpack(data, shape):
    """What the browser does with a packed image (api.js)."""
    planes = np.frombuffer(gzip.decompress(data), np.uint8).reshape(4, -1)
    u = planes.T.copy().view("<u4").reshape(shape)
    return np.where(u == nxmx.PACKED_MASKED, np.nan, u.astype(np.float32))


def test_parallel_sum_equals_serial_sum(master):
    """Decode processes give the plain sum of the stored frames."""
    pool = WorkerPool(size=1, timeout=60, decode_processes=2)
    try:
        r = pool.call("roi", master, 2, 4, 0, 0, 200, 180)
    finally:
        pool.close()
    parallel = np.frombuffer(r["data"], "<f4").reshape(r["shape"])
    serial = nxmx.EigerDataset(master).frame(2, 4)
    assert np.array_equal(parallel, serial, equal_nan=True)
    ds = nxmx.EigerDataset(master)
    plain = sum(ds.raw(k).astype(np.float64) for k in range(2, 6))
    keep = ~ds.mask
    assert np.array_equal(serial[keep], np.minimum(plain, ds.meta.saturation * 4)[keep])


def test_cache_stays_within_budget(master):
    cache = nxmx.DatasetCache(max_bytes=200 * 180 * 4 * 2)  # two frames
    for k in range(1, 6):
        cache.frame(master, k)
    assert sum(a.nbytes for a in cache._frames.values()) <= 200 * 180 * 4 * 2


def test_pool_round_trip(pool, master):
    meta = pool.call("meta", master)
    assert meta["nframes"] == 6 and meta["nx"] == 200
    assert pool.call("warm", master, 1, 3) is None
    im = pool.call("image", master, 1, 3)
    assert im["shape"] == (180, 200)
    expected = nxmx.EigerDataset(master).frame(1, 3)
    assert np.array_equal(unpack(im["data"], im["shape"]), expected, equal_nan=True)
    r = pool.call("roi", master, 3, 1, 10, 20, 30, 40)
    expected = nxmx.EigerDataset(master).frame(3)[20:60, 10:40]
    got = np.frombuffer(r["data"], "<f4").reshape(r["shape"])
    assert r["origin"] == (10, 20)
    assert np.array_equal(np.nan_to_num(got, nan=-1), np.nan_to_num(expected, nan=-1))
    assert pool.call("data_file_range", master.replace("master", "data_000002")) == (
        5,
        6,
    )


def test_pool_routes_one_frame_to_one_worker(pool, master):
    pids = {
        pool.call("ping", master, 3, 1, k) for k in range(8)
    }  # e.g. 8 tiles of frame 3
    assert len(pids) == 1
    by_frame = {pool.call("ping", master, f, 1) for f in range(1, 41)}
    assert len(by_frame) == 2  # frames spread over both workers


def test_pool_errors_and_dead_workers(pool, master):
    with pytest.raises(WorkerError, match="IndexError"):
        pool.call("roi", master, 99, 1, 0, 0, 10, 10)
    pid = pool.call("ping", master)
    os.kill(pid, signal.SIGKILL)
    with pytest.raises(EOFError):
        pool.call("ping", master)
    assert pool.call("ping", master) != pid  # replaced
    assert pool.call("meta", master)["nframes"] == 6


def test_master_reread_when_a_frame_is_new(tmp_path):
    """A live master that gains a data file is re-read, its mtime unchanged."""
    master = synth.make_dataset(
        str(tmp_path), nx=200, ny=180, nframes=6, per_container=4, nspots=3
    )
    complete = str(tmp_path / "complete_master.h5")
    shutil.copy(master, complete)
    stat = os.stat(master)
    with h5py.File(master, "r+") as f:  # as during the collection: first data file only
        f["/entry/instrument/detector/detectorSpecific/nimages"][()] = 4
        del f["/entry/data/data_000002"]
    os.utime(master, ns=(stat.st_atime_ns, stat.st_mtime_ns))

    cache = nxmx.DatasetCache()
    assert cache.dataset(master).meta.nframes == 4

    # the detector writes the second data file; the mtime has not caught up
    os.replace(complete, master)
    os.utime(master, ns=(stat.st_atime_ns, stat.st_mtime_ns))

    ds, img = cache.frame(master, 5)
    assert ds.meta.nframes == 6 and img.shape == (180, 200)


def test_histogram_from_counts_matches_numpy(master):
    ds = nxmx.EigerDataset(master)
    counts = ds.counts(1, 3)
    hist = nxmx.histogram(counts, ds.mask)
    v = ds.frame(1, 3)
    v = v[np.isfinite(v) & (v > 0)]
    assert list(hist["p"].values()) == np.percentile(v, [50, 90, 99, 99.9]).tolist()
    assert hist["counts"] == np.histogram(v, np.array(hist["edges"]))[0].tolist()
    assert hist["max"] == v.max()


def test_sum_of_50(long_master):
    pool = WorkerPool(size=1, timeout=60, decode_processes=4)
    try:
        im = pool.call("image", long_master, 3, 50)
        assert not glob.glob("/dev/shm/sunshine-*")
    finally:
        pool.close()
    ds = nxmx.EigerDataset(long_master)
    plain = sum(ds.raw(k).astype(np.int64) for k in range(3, 53)).astype(np.float32)
    plain[ds.mask] = np.nan
    assert np.array_equal(unpack(im["data"], im["shape"]), plain, equal_nan=True)


def test_worker_that_hangs_is_replaced(pool, master):
    pid = pool.call("ping", master)
    os.kill(pid, signal.SIGSTOP)
    pool.timeout = 0.5
    with pytest.raises(EOFError):
        pool.call("ping", master)
    pool.timeout = 60
    assert pool.call("ping", master) != pid
