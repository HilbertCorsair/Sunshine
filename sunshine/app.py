"""HTTP API and web page.

``/api/image`` answers the whole frame at full resolution, packed (uint32 by
byte plane, gzip; see ``pack`` in reader/nxmx.py) with ``X-Shape: rows,cols``.
``/api/roi`` answers little-endian float32 with ``X-Shape`` and
``X-Origin: x0,y0``; masked pixels are NaN. Decoding happens in the worker
processes, never here.
"""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .browse import MASTER, browse
from .config import MAX_SUM, Config
from .live import LiveFeed, Warmer
from .reader.pool import WorkerError, WorkerPool

STATIC = os.path.join(os.path.dirname(__file__), "static")
SUBFOLDER_DEPTH = 3


def create_app(config: Config) -> FastAPI:
    pool = WorkerPool(config.workers, decode_processes=config.decode_processes)
    warmer = Warmer(pool)
    feed = LiveFeed(pool, warmer)

    @asynccontextmanager
    async def lifespan(_app):
        if config.redis_host:
            feed.start(config.redis_host, config.redis_port, config.redis_channel)
        yield
        pool.close()

    app = FastAPI(title="Sunshine", lifespan=lifespan)
    app.state.feed = feed
    app.state.pool = pool
    # a web page elsewhere must not reach the files by pointing its own host
    # name at 127.0.0.1
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"]
    )

    def call(name, path, *args):
        """Run a worker function on a dataset, mapping its errors to HTTP."""
        path = os.path.abspath(path)
        if not path.endswith((MASTER, ".cbf")):
            raise HTTPException(403, f"{path} is not a *{MASTER} or .cbf file")
        if not os.path.isfile(path):
            raise HTTPException(404, f"{path} not found")
        try:
            return pool.call(name, path, *args)
        except WorkerError as ex:
            outside = str(ex).startswith(("IndexError", "ValueError: ROI"))
            raise HTTPException(416 if outside else 422, str(ex)) from ex
        except EOFError as ex:
            raise HTTPException(503, f"{ex}, please try again") from ex

    def clamp(count):
        return min(max(count, 1), MAX_SUM)

    def pixels(result, **headers):
        rows, cols = result["shape"]
        return Response(
            result["data"],
            media_type="application/octet-stream",
            headers={
                "X-Shape": f"{rows},{cols}",
                # a frame never changes once written
                "Cache-Control": "private, max-age=600",
                **headers,
            },
        )

    @app.get("/api/meta")
    def meta(path: str):
        return call("meta", path)

    @app.get("/api/image")
    def image(path: str, frame: int = 1, count: int = 1, ahead: int = 1):
        count = feed.count = clamp(count)
        result = call("image", path, frame, count)
        # Stepping on through the dataset is the usual next move: be ready. Not
        # while the page follows a collection (ahead=0): those frames are not
        # written yet, and the live feed prepares the newest ones itself.
        if ahead:
            warmer.want(os.path.abspath(path), frame + count, count)
        return pixels(
            result, **{"Content-Encoding": "gzip", "X-Encoding": "u4-planes"}
        )

    @app.get("/api/roi")
    def roi(
        path: str,
        frame: int = 1,
        count: int = 1,
        x: int = 0,
        y: int = 0,
        w: int = 32,
        h: int = 32,
    ):
        result = call("roi", path, frame, clamp(count), x, y, w, h)
        x0, y0 = result["origin"]
        return pixels(result, **{"X-Origin": f"{x0},{y0}"})

    @app.get("/api/histogram")
    def histogram(path: str, frame: int = 1, count: int = 1):
        return call("histogram", path, frame, clamp(count))

    @app.get("/api/spots")
    def spots(path: str, frame: int = 1, count: int = 1):
        return call("spots", path, frame, clamp(count))

    @app.get("/api/browse")
    def list_folder(directory: str = "", deep: bool = False):
        """Folders and datasets of a directory (default: the start folder)."""
        directory = os.path.expanduser(directory) or config.start
        try:
            return browse(directory, SUBFOLDER_DEPTH if deep else 0)
        except PermissionError as ex:
            raise HTTPException(403, f"No permission to read {directory}") from ex
        except OSError as ex:
            raise HTTPException(404, f"No such folder: {directory}") from ex

    @app.get("/api/live")
    def live():
        """The last data file the detector announced (null before the first)."""
        return feed.last

    if os.path.isdir(STATIC):
        app.mount("/", StaticFiles(directory=STATIC, html=True))
    return app
