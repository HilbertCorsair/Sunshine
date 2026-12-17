"""Settings, from an optional TOML file (see sunshine.toml in the repository)."""

import os
import tomllib
from dataclasses import dataclass

DEFAULT_FILE = "~/.config/sunshine.toml"
MAX_SUM = 50  # frames summed into one image
DEFAULT_SUM = 10


@dataclass
class Config:
    port: int = 8050
    start_folder: str = "/data1-1/proxima1-soleil"
    workers: int = 2
    decode_processes: int = 4
    redis_host: str = "195.221.8.84"
    redis_port: int = 6379
    redis_channel: str = "dectris-frames"

    @property
    def start(self) -> str:
        folder = os.path.expanduser(self.start_folder)
        return folder if os.path.isdir(folder) else os.path.expanduser("~")


def load(path: str | None = None) -> Config:
    """The settings in ``path``, else in DEFAULT_FILE if it exists, else defaults."""
    file = path or os.path.expanduser(DEFAULT_FILE)
    if path is None and not os.path.isfile(file):
        return Config()
    with open(file, "rb") as f:
        return Config(**tomllib.load(f))
