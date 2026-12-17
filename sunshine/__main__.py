"""The ``sunshine`` command: serve on this machine only and open the browser."""

import argparse
import logging
import os
import socket
import threading
import webbrowser
from urllib.parse import urlencode

import uvicorn

from . import config
from .app import STATIC, create_app

HOST = "127.0.0.1"


def listen(port: int, tries: int = 20) -> socket.socket:
    """A socket on ``port``, or on the next free one (someone else's Sunshine)."""
    for candidate in range(port, port + tries):
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((HOST, candidate))
        except OSError:
            sock.close()
            continue
        return sock
    raise SystemExit(f"No free port in {port}-{port + tries - 1}")


def main():
    parser = argparse.ArgumentParser(prog="sunshine", description=__doc__)
    parser.add_argument("path", nargs="?", help="folder or dataset to open")
    parser.add_argument("--port", type=int, help="first port to try")
    parser.add_argument("--config", help=f"default: {config.DEFAULT_FILE}")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not os.path.isdir(STATIC):
        raise SystemExit(
            "The web page is not built: "
            "cd ui && pnpm install --frozen-lockfile && pnpm build"
        )
    settings = config.load(args.config)
    query = ""
    if args.path:
        path = os.path.abspath(args.path)
        if not os.path.exists(path):
            raise SystemExit(f"{path} not found")
        query = "?" + urlencode({"root" if os.path.isdir(path) else "path": path})

    sock = listen(args.port or settings.port)
    url = f"http://{HOST}:{sock.getsockname()[1]}/{query}"
    print(f"Sunshine: {url}  (Ctrl-C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, (url,)).start()
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(settings), log_level="warning", timeout_graceful_shutdown=2
        )
    )
    server.run(sockets=[sock])


if __name__ == "__main__":
    main()
