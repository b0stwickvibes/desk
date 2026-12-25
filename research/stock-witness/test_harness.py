import hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import pytest, fixtures, harness, hcases, witness as w

Q = "https://data.alpaca.markets/v2/stocks/bars?symbols=AAPL%2CCAT%2CDE%2CJNJ%2CLLY%2CMSFT%2CNVDA%2CUNH%2CUNP&timeframe=1Min"
STARTS = [Q + f"&start={d}T{a}%3A30%3A00Z&end={d}T{z}%3A59%3A00Z&feed=sip&adjustment=raw&asof={d}&sort=asc&limit=1000" for d, a, z in
          (("2021-07-19", 13, 19), ("2021-07-20", 13, 19), ("2021-11-05", 13, 19), ("2021-11-08", 14, 20), ("2021-11-26", 14, 17))]      # written out, not taken from the plan code

def go(folder, **k):
    c = fixtures.FixtureClock(); t = fixtures.FixtureTransport(c, **k); return harness.capture(folder, t, c), t

def test_full_synthetic_run(tmp_path):
    r, t = go(tmp_path / "a"); assert (r["status"], r["requests"], len(t.urls)) == ("CAPTURED", 18, 18)
    shutil.copytree(tmp_path / "a", tmp_path / "b"); v = w.validate(tmp_path / "a", r["manifest_sha256"], tmp_path / "b")
    assert v["verdict"] == "PASS" and v["synthetic"] and {c["state"] for c in v["cells"]} == {"COMPLETE"} and len(v["cells"]) == 45

def test_five_frozen_starts_and_token_chain(tmp_path):
    _, t = go(tmp_path / "a"); assert [u for u in t.urls if "page_token" not in u] == STARTS
    m = json.loads((tmp_path / "a/manifest.json").read_text()); assert [p["url"] for p in m["pages"]] == t.urls
    prev = None
    for p in m["pages"]:
        q = parse_qs(urlsplit(p["url"]).query); assert q.get("page_token", [None])[0] == prev and p["url"].startswith(next(s for s in STARTS if p["date"] in s))
        assert q["feed"] == ["sip"] and q["adjustment"] == ["raw"]; prev = json.loads((tmp_path / "a" / p["body_file"]).read_bytes())["next_page_token"]
    assert prev is None

def test_saved_bytes_are_the_response_bytes(tmp_path):
    seen = []; keep = lambda a: seen.append(a.body) or a
    r, _ = go(tmp_path / "a", fault={n: keep for n in range(1, 19)}); raw = (tmp_path / "a/manifest.json").read_bytes(); m = json.loads(raw)
    assert [(tmp_path / "a" / p["body_file"]).read_bytes() for p in m["pages"]] == seen and hashlib.sha256(raw).hexdigest() == r["manifest_sha256"]
    assert [p["body_sha256"] for p in m["pages"]] == [hashlib.sha256(b).hexdigest() for b in seen]

@pytest.mark.parametrize("name", hcases.STOPS)
def test_stops_at_once_and_cannot_validate(tmp_path, name):
    opts, why, sent = hcases.STOPS[name]; r, t = go(tmp_path / "a", **opts); assert r["status"] == "STOPPED" and why in r["why"], r
    assert r["requests"] == len(t.urls) == sent and len(set(t.urls)) == sent                       # nothing was asked twice
    s = json.loads((tmp_path / "a/stopped.json").read_text()); assert s["requests"] == sent and not (tmp_path / "a/manifest.json").exists()
    assert w.validate(tmp_path / "a", "0" * 64, tmp_path / "a")["verdict"] == "REJECTED"

def test_exact_ceilings_are_allowed(tmp_path):
    r, t = go(tmp_path / "a", seconds=600 / 18); assert r["status"] == "CAPTURED" and 0 < min(t.timeouts) and max(t.timeouts) == 30       # finishes at 10:00
    r, t = go(tmp_path / "b", page=639); assert (r["status"], r["requests"]) == ("CAPTURED", 27)

def test_page_that_reads_back_differently_stops_the_run(tmp_path, monkeypatch):
    real = Path.read_bytes; monkeypatch.setattr(Path, "read_bytes", lambda p: real(p) + (b" " if p.name == "2021-07-20_p02.json" else b""))
    r, _ = go(tmp_path / "a"); assert (r["status"], r["requests"]) == ("STOPPED", 6) and "saved bytes differ" in r["why"] and not (tmp_path / "a/manifest.json").exists()

def test_no_overwrite_or_top_up(tmp_path):
    go(tmp_path / "a", **hcases.STOPS["403 part way through"][0]); before = sorted(p.name for p in (tmp_path / "a").iterdir())
    with pytest.raises(FileExistsError): go(tmp_path / "a")
    assert sorted(p.name for p in (tmp_path / "a").iterdir()) == before

def test_only_the_fixture_transport_and_frozen_plan(tmp_path, monkeypatch):
    class Real(fixtures.FixtureTransport): pass
    c = fixtures.FixtureClock()
    with pytest.raises(harness.Stop, match="fixture transport"): harness.capture(tmp_path / "a", Real(c), c)
    monkeypatch.setattr(w, "SYMBOLS", w.SYMBOLS[:-1])
    with pytest.raises(harness.Stop, match="frozen"): go(tmp_path / "a")
    assert not (tmp_path / "a").exists()

def cli(*a, **env): return subprocess.run([sys.executable, "-B", "harness.py", *a], capture_output=True, text=True, cwd=Path(harness.__file__).parent, env={"PATH": os.environ["PATH"], **env})

def test_command_line(tmp_path):
    canary = dict(ALPACA_API_KEY="PKCANARYCANARYCANARY", ALPACA_SECRET_KEY="canary-value"); before = sorted(Path(harness.__file__).parent.iterdir())
    d = cli(**canary); assert d.returncode == 0 and "0 requests sent" in d.stdout and all(s in d.stdout for s in STARTS) and "NOT PASSED" in d.stdout
    assert sorted(Path(harness.__file__).parent.iterdir()) == before
    f = cli("--fixture", str(tmp_path / "x"), **canary); assert "CAPTURED" in f.stdout and "NOT PASSED" in f.stdout
    assert "canary" not in (d.stdout + f.stdout + f.stderr).lower() and not any(b"CANARY" in p.read_bytes() for p in (tmp_path / "x").iterdir())
    for bad in (["--real"], ["--fixture"], ["--live", "x"]): assert cli(*bad).returncode != 0

def test_nothing_reads_the_environment_or_opens_a_socket(tmp_path):
    code = ("import sys,os\nhits=[]\nsys.addaudithook(lambda e,a: hits.append(e) if e.startswith('socket.') else None)\n"
            "class E(dict):\n  def __getattribute__(s,n): hits.append('env'); return dict.__getattribute__(s,n)\n  def __getitem__(s,k): hits.append('env'); raise KeyError(k)\n"
            "import harness, fixtures, witness\nos.environ=E()\nharness.main(['--fixture', sys.argv[1]])\nprint('HITS', hits)")
    r = subprocess.run([sys.executable, "-B", "-c", code, str(tmp_path / "y")], capture_output=True, text=True, cwd=Path(harness.__file__).parent); assert "HITS []" in r.stdout, r
