"""Read CBF image series: one file per frame, as PILATUS detectors write them.

Files with the same prefix and number of digits form a dataset, known by any of
its files. Frame N is the Nth file present. Geometry comes from the header
lines the detector writes ("# Wavelength 0.98 A"...).
"""

import os
import re

import fabio
import numpy as np

from .nxmx import PACKED_MASKED, EigerDataset, Meta

_NAME = re.compile(r"(.*?)(\d*)\.cbf")
_NUMBER = r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)"


def split_name(name: str) -> tuple[str, str]:
    """``lyso_1_0007.cbf`` as ``("lyso_1_", "0007")``."""
    return _NAME.fullmatch(name).groups()


def series(path: str) -> list[str]:
    """All files of the series ``path`` belongs to, in order."""
    directory, name = os.path.split(path)
    prefix, number = split_name(name)
    alike = re.compile(re.escape(prefix) + rf"\d{{{len(number)}}}\.cbf")
    return sorted(
        os.path.join(directory, n) for n in os.listdir(directory) if alike.fullmatch(n)
    )


def _value(header: str, key: str, default=None, scale: float = 1.0):
    found = re.search(rf"{key}\s*[=:]?\s*\(?\s*{_NUMBER}", header)
    return float(found[1]) * scale if found else default


class CbfDataset(EigerDataset):
    """A series with the interface of :class:`EigerDataset`."""

    def __init__(self, path: str):
        self.path = path
        self._files = series(path)
        with fabio.open(self._files[0]) as image:
            data = image.data
            header = image.header.get("_array_data.header_contents", "")
        ny, nx = data.shape
        self.mask = data < 0  # module gaps are -1, dead pixels -2
        beam = re.search(rf"Beam_xy\s*\(\s*{_NUMBER}\s*,\s*{_NUMBER}", header)
        detector = re.search(r"Detector:\s*(.+)", header)
        self.meta = Meta(
            path=path,
            nx=nx,
            ny=ny,
            nframes=len(self._files),
            frames_per_container=1,
            dtype=str(data.dtype),
            pixel_size=_value(header, "Pixel_size", 172e-6) * 1000.0,
            beam_x=float(beam[1]) if beam else nx / 2,
            beam_y=float(beam[2]) if beam else ny / 2,
            distance=_value(header, "Detector_distance", 0.1) * 1000.0,
            wavelength=_value(header, "Wavelength", 1.0),
            saturation=_value(header, "Count_cutoff", float(PACKED_MASKED - 1)),
            exposure=_value(header, "Exposure_period")
            or _value(header, "Exposure_time"),
            omega_start=_value(header, "Start_angle"),
            omega_step=_value(header, "Angle_increment"),
            detector=detector[1].strip() if detector else None,
        )

    def close(self):
        pass  # files are open only while they are read

    def raw(self, frame: int) -> np.ndarray:
        """Counts of one frame (1-based); masked pixels are 0."""
        self._check(frame)
        with fabio.open(self._files[frame - 1]) as image:
            return np.maximum(image.data, 0)
