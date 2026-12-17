import fabio.cbfimage
import numpy as np
import pytest

from sunshine.reader import synth
from sunshine.reader.pool import WorkerPool

HEADER = """# Detector: PILATUS3 6M, S/N 60-0000
# Pixel_size 172e-6 m x 172e-6 m
# Exposure_time 0.0990000 s
# Exposure_period 0.1000000 s
# Count_cutoff 1009869 counts
# Wavelength 0.97857 A
# Detector_distance 0.35012 m
# Beam_xy (98.50, 87.25) pixels
# Start_angle 12.5000 deg.
# Angle_increment 0.2000 deg."""


def write_cbf(path, frame):
    """One 180x200 frame: Poisson counts + frame number, a gap and a dead pixel."""
    data = np.random.default_rng(frame).poisson(5, (180, 200)).astype(np.int32) + frame
    data[60:70] = -1
    data[5, 7] = -2
    image = fabio.cbfimage.CbfImage(
        data=data, header={"_array_data.header_contents": HEADER}
    )
    image.write(str(path))
    return data


@pytest.fixture(scope="session")
def master(tmp_path_factory):
    d = tmp_path_factory.mktemp("eiger")
    return synth.make_dataset(
        str(d), nx=200, ny=180, nframes=6, per_container=4, nspots=20
    )


@pytest.fixture(scope="session")
def long_master(tmp_path_factory):
    d = tmp_path_factory.mktemp("long")
    return synth.make_dataset(
        str(d), nx=200, ny=180, nframes=60, per_container=25, dtype=np.uint16
    )


@pytest.fixture
def cbf(tmp_path):
    """First file of a 5-frame series, and the frames."""
    frames = [write_cbf(tmp_path / f"lyso_1_{k:04d}.cbf", k) for k in range(1, 6)]
    return str(tmp_path / "lyso_1_0001.cbf"), frames


@pytest.fixture
def pool():
    p = WorkerPool(size=2, timeout=60)
    yield p
    p.close()
