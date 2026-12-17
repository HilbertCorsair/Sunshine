"""Follow running collections, and prepare the sums that are likely asked next.

The detector side publishes ``{"master": path, "frame": data file path}`` as
JSON on a Redis channel for every data file it writes.
"""

import json
import logging
import threading
import time

from .config import DEFAULT_SUM
from .reader.pool import WorkerPool

log = logging.getLogger("sunshine")

# seconds to let the detector finish writing a data file before reading it
FILE_SETTLE_TIME = 1.0


class Warmer:
    """Prepares one sum at a time; a newer request replaces one still waiting."""

    def __init__(self, pool: WorkerPool):
        self._pool = pool
        self._next = None
        self._wanted = threading.Condition()
        threading.Thread(target=self._run, daemon=True).start()

    def want(self, path: str, frame: int, count: int):
        with self._wanted:
            self._next = (path, frame, count)
            self._wanted.notify()

    def _run(self):
        while True:
            with self._wanted:
                self._wanted.wait_for(lambda: self._next)
                job, self._next = self._next, None
            try:
                self._pool.call("warm", *job)
            except Exception as ex:  # past the last frame, or not written yet
                log.debug("no head start for %s (%s)", job, ex)


class LiveFeed:
    """``last`` is the newest announcement: master, data_file, first, last, seq."""

    def __init__(self, pool: WorkerPool, warmer: Warmer):
        self._pool, self._warmer = pool, warmer
        self.last = None
        self.count = DEFAULT_SUM  # frames summed by the page, as last requested

    def start(self, host: str, port: int, channel: str):
        threading.Thread(
            target=self._listen, args=(host, port, channel), daemon=True
        ).start()

    def _listen(self, host, port, channel):
        import redis

        delay = 2
        while True:
            try:
                client = redis.Redis(
                    host=host, port=port, socket_connect_timeout=5, socket_keepalive=True
                )
                pubsub = client.pubsub(ignore_subscribe_messages=True)
                pubsub.subscribe(channel)
                log.info("following %s on %s", channel, host)
                delay = 2
                while True:
                    message = pubsub.get_message(timeout=1.0)
                    if message and message.get("type") == "message":
                        self.receive(message["data"])
            except Exception as ex:  # Redis down or unreachable: retry
                log.warning(
                    "live feed on %s unavailable (%s), retry in %d s", host, ex, delay
                )
                time.sleep(delay)
                delay = min(delay * 2, 60)

    def receive(self, raw: bytes):
        """Announce the data file of one message, once it has settled."""
        try:
            data = json.loads(raw)
            master, data_file = data["master"], data["frame"]
        except (ValueError, KeyError, TypeError) as ex:
            log.debug("ignored live message %r (%s)", raw, ex)
            return
        timer = threading.Timer(FILE_SETTLE_TIME, self.announce, (master, data_file))
        timer.daemon = True
        timer.start()

    def announce(self, master: str, data_file: str):
        try:
            first, last = self._pool.call("data_file_range", data_file)
        except Exception as ex:  # not readable: skip it
            log.debug("cannot read %s (%s)", data_file, ex)
            return
        # the sum the page asks for next: ready before it asks
        count = min(self.count, last)
        self._warmer.want(master, last - count + 1, count)
        self.last = {
            "master": master,
            "data_file": data_file,
            "first": first,
            "last": last,
            "seq": time.time_ns() // 1_000_000,
        }
