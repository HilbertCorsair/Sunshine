# Part of Sunshine, from the MXCuBE data viewer (https://github.com/mxcube).
# Free software under the GNU Lesser General Public License, version 3 or later;
# see COPYING.LESSER.
"""A few persistent worker.py processes, called from the server's threads.

Each worker answers one request at a time over its pipes. A worker that dies or
times out is replaced.

Requests are routed by their leading arguments (dataset path, frame, frames
summed): the image, histogram and crops of one frame go to the same worker,
which decodes the frame once and serves the rest from its cache, while
different frames decode in parallel on different workers.
"""

import glob
import hashlib
import os
import pickle
import struct
import subprocess
import sys
import threading

# must match SHARED_PREFIX in nxmx.py, which the server does not import
SHARED_FILES = "/dev/shm/sunshine-{pid}-*"

# leading arguments that identify the decoded data a request needs
AFFINITY_ARGS = 3


class WorkerError(Exception):
    """The worker ran the request and it raised (message from the worker)."""


class _Worker:
    def __init__(self, decode_processes):
        env = dict(
            os.environ,
            HDF5_USE_FILE_LOCKING="FALSE",
            SUNSHINE_DECODE_PROCESSES=str(decode_processes),
        )
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "sunshine.reader.worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            env=env,
            start_new_session=True,  # Ctrl-C is for the server, which closes us
        )

    def call(self, name, args):
        payload = pickle.dumps((name, args), protocol=pickle.HIGHEST_PROTOCOL)
        try:
            self.proc.stdin.write(struct.pack(">I", len(payload)) + payload)
            self.proc.stdin.flush()
        except BrokenPipeError:
            raise EOFError("the image decoder stopped") from None
        header = self._read(4)
        # our own worker process, over its private pipe
        ok, result = pickle.loads(self._read(struct.unpack(">I", header)[0]))
        if not ok:
            raise WorkerError(result)
        return result

    def _read(self, n):
        data = self.proc.stdout.read(n)
        if len(data) < n:
            raise EOFError("the image decoder stopped")
        return data

    def close(self):
        self.proc.kill()
        self.proc.wait()
        for pipe in (self.proc.stdin, self.proc.stdout):
            try:
                pipe.close()
            except OSError:
                pass  # unsent bytes for the killed worker
        for path in glob.glob(SHARED_FILES.format(pid=self.proc.pid)):
            os.unlink(path)


class WorkerPool:
    def __init__(self, size=2, timeout=180, decode_processes=0):
        self.size = max(1, int(size))
        self.decode_processes = int(decode_processes)  # per worker, for sums
        self.timeout = timeout
        self._workers = [None] * self.size
        self._locks = [threading.Lock() for _ in range(self.size)]
        self._closed = False

    def _slot(self, args):
        key = repr(args[:AFFINITY_ARGS]).encode()
        return (
            int.from_bytes(hashlib.blake2b(key, digest_size=4).digest(), "big")
            % self.size
        )

    def call(self, name, *args):
        """Run ``worker.<name>(*args)`` in a worker.

        Its errors raise WorkerError; a worker that died or timed out, EOFError.
        """
        slot = self._slot(args)
        with self._locks[slot]:
            if self._closed:
                raise EOFError("the image decoder stopped")
            if self._workers[slot] is None:
                self._workers[slot] = _Worker(self.decode_processes)
            worker = self._workers[slot]
            # killing the worker ends the read below
            timer = threading.Timer(self.timeout, worker.proc.kill)
            timer.daemon = True
            timer.start()
            try:
                return worker.call(name, args)
            except WorkerError:
                raise
            except BaseException:
                worker.close()  # dead or interrupted mid-message: unusable
                self._workers[slot] = None
                raise
            finally:
                timer.cancel()

    def close(self):
        self._closed = True
        for slot, lock in enumerate(self._locks):
            idle = lock.acquire(blocking=False)
            worker = self._workers[slot]
            if worker is not None and idle:
                worker.proc.stdin.close()  # it exits by itself, with its children
                try:
                    worker.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
                worker.close()
                self._workers[slot] = None
            elif worker is not None:
                worker.proc.kill()  # ends the call in progress, which cleans up
            if idle:
                lock.release()
