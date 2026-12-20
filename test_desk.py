import json
import os
import tempfile
import time
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["REV_DB"] = str(Path(tmp.name) / "test.db")
import pytest
from fastapi.testclient import TestClient

from backend import engine, gemini, samples, server, source


@pytest.mark.parametrize(
    "case,want",
    [
        ("identical", set()),
        ("transform", set()),
        ("width", {"width", "mismatch"}),
        ("bad", {"alignment"}),
        ("scale", {"scale"}),
        ("duplicate", {"ambiguous"}),
        ("consistent", {"width", "schedule"}),
    ],
)
def test_cases(case, want):
    r = engine.analyze(dict(zip("AB", samples.package(17, case))))
    assert {i["rule"] for i in r["issues"]} == want


def test_input():
    with pytest.raises(ValueError):
        source.check(b"invalid")
    with pytest.raises(ValueError):
        source.schedule(b"bad", "B")


def test_provider(monkeypatch):
    for k in ["GEMINI_API_KEY", "GEMINI_ENABLED", "ALLOW_EXTERNAL_AI"]:
        monkeypatch.setenv(k, "true")

    def send(*args):
        return json.dumps(dict(category="property", citation="fake", quote="door")), 10

    assert gemini.propose({"1": "door"}, send=send)["state"] == "abstained"

    def timeout(*args):
        raise TimeoutError()

    assert (
        gemini.propose({"1": "door"}, send=timeout)["state"] == "connection unavailable"
    )


def test_api():
    with TestClient(server.app, headers={"x-revguard": "desk"}) as c:
        files = {
            ("rows" if t == "csv" else "") + k: (k + "." + t, b)
            for k, d in zip("AB", samples.package())
            for t, b in d.items()
        }
        j = c.post("/api/upload", files=files).json()["id"]
        assert c.post("/api/demo").json()["id"] == j
        url = "/api/jobs/" + j
        for _ in range(100):
            d = c.get(url).json()
            if d["state"] in ("ready", "failed"):
                break
            time.sleep(0.1)
        assert d["state"] == "ready", d
        assert {
            "fire",
            "mismatch",
            "missing",
            "width",
            "added",
            "reference",
            "clause",
        } <= {i["rule"] for i in d["issues"] if i["verification"] == "corroborated"}
        assert c.get(url + "/page/B/1").content.startswith(b"\x89PNG")
        assert c.get(url + "/search?q=D02").json()
        assert c.get("/api/jobs/bad/page/B/1").status_code == 404
        gate = url + "/export?reviewed=true"
        assert c.get(gate).status_code == 409
        for i in d["issues"]:
            payload = dict(
                actor="Test", note="Read source", version=0, status="approved"
            )
            assert (
                c.post(url + "/review/" + str(i["id"]), json=payload).status_code == 200
            )
        assert c.get(gate).status_code == 200
        assert c.post(url + "/review/1", json=payload).status_code == 409
        c.post(url + "/review/1", json=dict(payload, version=1, status="corrected"))
        assert c.get(gate).status_code == 409
    with TestClient(server.app) as c:
        assert len(c.get(url).json()["audit"]) == len(d["issues"]) + 1


def test_verifier_rejects_altered_quote():
    s = {"files": dict(zip("AB", samples.package()))}
    s.update(engine.ingest(s))
    s.update(engine.compare(s))
    issue = next(i for i in s["issues"] if i["rule"] == "width")
    issue["evidence"][0]["quote"] = "invented evidence"
    engine.verify(s)
    assert issue["verification"] == "manual check"


def test_missing_schedule():
    a, b = samples.package(4, "identical")
    b.pop("csv")
    issues = engine.analyze({"A": a, "B": b})["issues"]
    assert "coverage" in {i["rule"] for i in issues}
    assert "missing" not in {i["rule"] for i in issues}
