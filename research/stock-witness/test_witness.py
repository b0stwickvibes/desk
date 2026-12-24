import ast, json, shutil
from datetime import date
from pathlib import Path
import pytest, cases, synth, witness as w
ALL = cases.INCOMPLETE | cases.CONTENT | cases.PROVENANCE

def test_complete_capture_passes(tmp_path):
    r = w.validate(*cases.capture(tmp_path / "x"))
    assert r["verdict"] == "PASS" and r["synthetic"] and [c["state"] for c in r["cells"]] == ["COMPLETE"] * 45

@pytest.mark.parametrize("name", ALL)
def test_bad_capture_rejected(tmp_path, name):
    r = w.validate(*cases.capture(tmp_path / "x", name)); assert r["verdict"] == "REJECTED"
    import re; assert re.search(ALL[name][1], r["why"]), r["why"]

def test_every_cell_is_reported_when_a_page_is_lost(tmp_path):
    r = w.validate(*cases.capture(tmp_path / "x", "last page lost, looks finished"))
    assert len(r["cells"]) == 45 and [(c["symbol"], c["have"]) for c in r["cells"] if c["state"] == "FAIL"] == [("UNH", 270), ("UNP", 0)]

def test_small_single_gaps_are_listed_not_filled(tmp_path):
    pg = synth.pages(synth.rows()); cases.drop(pg, "2021-11-08", "CAT", [100, 120, 140]); r = w.validate(*synth.save(tmp_path / "x", *synth.build(pg)))
    c = next(c for c in r["cells"] if c["symbol"] == "CAT" and c["date"] == "2021-11-08"); assert r["verdict"] == "PASS" and (c["state"], c["have"], len(c["missing"])) == ("GAPS LISTED", 387, 3)

def test_allowed_retries_are_recorded_and_accepted(tmp_path):
    m, b = synth.build(synth.pages(synth.rows())); cases.fail(429, 3)(m, b); assert w.validate(*synth.save(tmp_path / "x", m, b))["verdict"] == "PASS"

def test_second_copy_and_recorded_hash(tmp_path):
    a, h, b = cases.capture(tmp_path / "x")
    assert "second copy" in w.validate(a, h)["why"] and "second copy" in w.validate(a, h, a)["why"]
    assert "recorded at capture" in w.validate(a, "0" * 64, b)["why"]
    p = next(b.glob("*p01.json")); p.write_bytes(p.read_bytes() + b" "); assert "second copy differs" in w.validate(a, h, b)["why"]
    p.unlink(); assert w.validate(a, h, b)["verdict"] == "REJECTED"; shutil.rmtree(b); assert w.validate(a, h, b)["verdict"] == "REJECTED"

def test_plan_dates_clocks_and_saved_plan():
    assert [date.fromisoformat(d).strftime("%a") for d in w.DATES] == ["Mon", "Tue", "Fri", "Mon", "Fri"]
    assert [w.minutes(d)[0][11:16] + "-" + w.minutes(d)[-1][11:16] for d in w.DATES] == ["13:30-19:59", "13:30-19:59", "13:30-19:59", "14:30-20:59", "14:30-17:59"]
    m = w.minutes("2021-07-19"); assert tuple(m[i][11:16] for i in (0, 29, 31, 90)) == ("13:30", "13:59", "14:01", "15:00") and w.KEY_MINUTES == ("09:30", "09:59", "10:01", "11:00")
    assert json.loads((Path(w.__file__).parent / "plan.json").read_text()) == json.loads(json.dumps(w.plan())) and len(w.SYMBOLS) == 9

def test_no_networking_code():
    for f in ("witness.py", "synth.py", "cases.py"):
        t = ast.parse((Path(w.__file__).parent / f).read_text()); mods = {a.name for n in ast.walk(t) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(t) if isinstance(n, ast.ImportFrom)}
        assert not {x for x in mods if x.split(".")[0] in ("requests", "socket", "http", "alpaca", "urllib3", "subprocess", "os") or x == "urllib.request"}
