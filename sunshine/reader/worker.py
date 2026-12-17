# Part of Sunshine, from the MXCuBE data viewer (https://github.com/mxcube).
# Free software under the GNU Lesser General Public License, version 3 or later;
# see COPYING.LESSER.
"""Data viewer worker process: decodes frames off the server process.

h5py holds the GIL while it decompresses, so reading an EIGER 16M frame inside
the server would freeze it for ~0.3 s. The server instead keeps
a few of these processes running (see pool.py) and sends them requests.

Protocol on stdin/stdout: each message is a 4-byte big-endian length followed
by a pickle. Requests are ``(function_name, args)``; replies are
``(True, result)`` or ``(False, "ExceptionType: message")``. Anything a library
prints goes to stderr, so stdout carries only replies.

Run with ``python -m sunshine.reader.worker``.
"""

import os
import pickle
import struct
import sys

import numpy as np

from . import nxmx
from . import spots as spot_picker

cache = nxmx.DatasetCache(
    decode_processes=int(os.environ.get("SUNSHINE_DECODE_PROCESSES", "0"))
)


def meta(path):
    return cache.dataset(path).meta.as_dict()


def _pixels(arr: np.ndarray, origin):
    return {
        "data": np.ascontiguousarray(arr, dtype="<f4").tobytes(),
        "shape": arr.shape,
        "origin": origin,
    }


def image(path, frame, count):
    """The whole sum at full resolution, packed for the browser (see nxmx.pack)."""
    ds, data = cache.packed(path, frame, count)
    return {"data": data, "shape": (ds.meta.ny, ds.meta.nx)}


def warm(path, frame, count):
    """Decode and pack a sum ahead of its request (next frames, live data)."""
    cache.packed(path, frame, count)


def roi(path, frame, count, x, y, w, h):
    _, img = cache.frame(path, frame, count)
    out, origin = nxmx.roi(img, x, y, w, h)
    return _pixels(out, origin)


def histogram(path, frame, count):
    return cache.histogram(path, frame, count)


def spots(path, frame, count):
    _, img = cache.frame(path, frame, count)
    return spot_picker.find_spots(img)


def data_file_range(path):
    """First and last image numbers held by one data file of a dataset."""
    import h5py

    with h5py.File(path, "r") as f:
        d = f["/entry/data/data"]
        low = int(d.attrs.get("image_nr_low", 1))
        high = int(d.attrs.get("image_nr_high", low + d.shape[0] - 1))
    return low, high


def ping(*_routing):
    """Process id of the worker that answered (arguments only steer the routing)."""
    return os.getpid()


FUNCTIONS = {
    f.__name__: f
    for f in (meta, image, warm, roi, histogram, spots, data_file_range, ping)
}


def _read_exact(stream, n):
    buf = b""
    while len(buf) < n:
        chunk = stream.read(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def main():
    # keep the real stdout for replies; send everything else printed to stderr
    replies = os.fdopen(os.dup(1), "wb", buffering=0)
    os.dup2(2, 1)
    requests = sys.stdin.buffer
    while True:
        header = _read_exact(requests, 4)
        if header is None:
            return  # server closed the pipe
        # from the server that started this process, over its private pipe
        request = _read_exact(requests, struct.unpack(">I", header)[0])
        name, args = pickle.loads(request)  # noqa: S301
        try:
            reply = (True, FUNCTIONS[name](*args))
        except Exception as ex:  # noqa: BLE001  reported back to the caller
            reply = (False, f"{type(ex).__name__}: {ex}")
        payload = pickle.dumps(reply, protocol=pickle.HIGHEST_PROTOCOL)
        replies.write(struct.pack(">I", len(payload)) + payload)


if __name__ == "__main__":
    main()
