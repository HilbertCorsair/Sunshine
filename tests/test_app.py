"""HTTP API, folder listing and live feed."""

import gzip
import json
import os
import shutil
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from sunshine import live
from sunshine.app import create_app
from sunshine.config import Config


@pytest.fixture
def client(master):
    config = Config(
        redis_host="", decode_processes=0, start_folder=os.path.dirname(master)
    )
    with TestClient(create_app(config), base_url="http://localhost:8050") as c:
        yield c


def test_image_is_the_packed_sum(client, master):
    query = {"path": master, "frame": 2, "count": 3, "ahead": 0}
    with client.stream("GET", "/api/image", params=query) as resp:
        raw = b"".join(resp.iter_raw())
    assert resp.status_code == 200
    assert resp.headers["X-Shape"] == "180,200"
    planes = np.frombuffer(gzip.decompress(raw), np.uint8).reshape(4, -1)
    counts = planes.T.copy().view("<u4").reshape(180, 200)
    whole = {**query, "w": 200, "h": 180}
    expected = client.get("/api/roi", params=whole).content
    expected = np.frombuffer(expected, "<f4").reshape(180, 200)
    masked = np.isnan(expected)
    assert (counts[masked] == 0xFFFFFFFF).all()
    assert np.array_equal(counts[~masked], expected[~masked])


def test_roi_histogram_and_spots(client, master):
    query = {"path": master, "frame": 1, "count": 2}
    resp = client.get("/api/roi", params={**query, "x": 190, "y": 5})
    assert (resp.headers["X-Origin"], resp.headers["X-Shape"]) == ("190,5", "32,10")
    hist = client.get("/api/histogram", params=query).json()
    assert set(hist["p"]) == {"p50", "p90", "p99", "p999"}
    spots = client.get("/api/spots", params=query).json()
    assert spots and all({"x", "y", "counts", "snr"} <= set(s) for s in spots)


def test_sum_is_capped_at_50(client, long_master):
    def roi(count):
        query = {"path": long_master, "count": count}
        return client.get("/api/roi", params=query).content

    assert roi(60) == roi(50) != roi(49)


def test_errors(client, master):
    def status(path, url="/api/meta", **params):
        return client.get(url, params={"path": path, **params}).status_code

    assert status("/etc/passwd") == 403
    assert status(master.replace("synth_1", "nothing")) == 404
    assert status(master, "/api/image", frame=99) == 416


def test_other_host_names_are_refused(client):
    resp = client.get("/api/live", headers={"Host": "evil.example:8050"})
    assert resp.status_code == 400


def test_browse(client, master, cbf, tmp_path):
    start = client.get("/api/browse").json()
    assert [d["path"] for d in start["datasets"]] == [master]

    sub = tmp_path / "run" / "raw"
    sub.mkdir(parents=True)
    shutil.copy(master, sub / "deep_1_master.h5")
    (tmp_path / ".hidden").mkdir()
    closed = tmp_path / "closed"
    closed.mkdir(mode=0o000)

    def browse(directory, **params):
        return client.get("/api/browse", params={"directory": directory, **params})

    here = browse(str(tmp_path)).json()
    assert here["folders"] == ["closed", "run"]
    assert here["parent"] == str(tmp_path.parent)
    assert [(d["name"], d["path"]) for d in here["datasets"]] == [("lyso_1", cbf[0])]
    deep = browse(str(tmp_path), deep=True).json()
    assert {d["name"] for d in deep["datasets"]} == {"lyso_1", "deep_1"}
    assert browse(str(closed)).status_code == 403
    assert browse(str(tmp_path / "none")).status_code == 404
    closed.chmod(0o700)


def test_live_announcement(client, master, monkeypatch):
    monkeypatch.setattr(live, "FILE_SETTLE_TIME", 0)
    assert client.get("/api/live").json() is None
    feed = client.app.state.feed
    feed.receive(b"not json")
    feed.receive(json.dumps({"master": master, "frame": "/nope.h5"}).encode())
    data_file = master.replace("master", "data_000002")
    feed.receive(json.dumps({"master": master, "frame": data_file}).encode())
    for _ in range(100):
        if feed.last:
            break
        time.sleep(0.1)
    got = client.get("/api/live").json()
    assert got.pop("seq") > 0
    assert got == {"master": master, "data_file": data_file, "first": 5, "last": 6}


def test_live_sum_ends_on_the_newest_frame(master):
    """It reaches into earlier data files, and never past the written frames."""

    class Pool:
        def call(self, *_args):
            return first, last

    class Warmer:
        def want(self, *job):
            self.job = job

    feed = live.LiveFeed(Pool(), Warmer())
    feed.count = 50
    for (first, last), expected in [((1, 20), (1, 20)), ((61, 80), (31, 50))]:
        feed.announce(master, "data")
        assert feed._warmer.job == (master, *expected)
