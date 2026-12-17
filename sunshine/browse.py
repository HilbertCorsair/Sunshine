"""List the folders and diffraction datasets of a directory."""

import os

from .reader.cbf import split_name

MASTER = "_master.h5"


def _scan(directory: str) -> tuple[list[str], list[dict]]:
    """Subfolder names and datasets of one folder."""
    folders, found, series = [], [], {}
    with os.scandir(directory) as entries:
        for entry in entries:
            if entry.name.startswith("."):
                continue
            if entry.name.endswith(MASTER):
                found.append((entry.name[: -len(MASTER)], entry.path, entry.path))
            elif entry.name.endswith(".cbf"):
                prefix, number = split_name(entry.name)
                key = (prefix, len(number))
                first, last = series.get(key, (entry.name, entry.name))
                series[key] = (min(first, entry.name), max(last, entry.name))
            else:
                try:
                    if entry.is_dir():
                        folders.append(entry.name)
                except OSError:
                    continue
    for (prefix, _), (first, last) in series.items():
        name = prefix.rstrip("_-.") or first
        found.append(
            (name, os.path.join(directory, first), os.path.join(directory, last))
        )
    datasets = []
    for name, path, newest in found:
        try:
            mtime = os.path.getmtime(newest)
        except OSError:
            continue
        datasets.append({"path": path, "name": name, "dir": directory, "mtime": mtime})
    return folders, datasets


def browse(directory: str, depth: int = 0) -> dict:
    """The folders in ``directory`` and its datasets, newest first.

    Datasets of subfolders down to ``depth`` levels are listed too. Raises the
    OSError of a folder that cannot be read; unreadable subfolders are skipped.
    """
    directory = os.path.abspath(directory)
    folders, datasets = _scan(directory)
    level = [os.path.join(directory, f) for f in folders]
    for _ in range(depth):
        below = []
        for folder in level:
            if os.path.islink(folder):
                continue  # links could lead round in circles
            try:
                names, more = _scan(folder)
            except OSError:
                continue
            datasets += more
            below += [os.path.join(folder, n) for n in names]
        level = below
    parent = os.path.dirname(directory)
    return {
        "directory": directory,
        "parent": parent if parent != directory else None,
        "folders": sorted(folders, key=str.lower),
        "datasets": sorted(datasets, key=lambda d: d["mtime"], reverse=True),
    }
