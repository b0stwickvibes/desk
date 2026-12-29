"""Read-only Yearly Leader snapshots and demo isolation."""
import shutil
import subprocess
from pathlib import Path

import pytest

CITY = Path(__file__).resolve().parents[1] / "dashboard" / "city"


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_yearly_record_and_demo_boundaries() -> None:
    script = """
    import assert from 'node:assert/strict';
    import { readFileSync } from 'node:fs';
    import { loadYearly, normalizeYearly, demoYearly, gapCents } from './js/yearly-data.js';
    import { yearSummary } from './js/year-sign.js';
    const sample = JSON.parse(readFileSync('data/sample.json'));
    const response = (raw, status = 200) => loadYearly(async (path, options) => {
      assert.equal(path, 'data/yearly.json');
      assert.equal(options.mode, 'same-origin');
      return { ok: status === 200, status, json: async () => raw };
    });
    assert.equal(yearSummary(await response(null, 404)), 'first purchase January 4, 2027');
    assert.equal((await response(null, 500)).status, 'invalid');
    assert.equal((await loadYearly(async () => {throw Error()})).status, 'invalid');
    for (const n of [1, 3, 6]) {
      const demo = demoYearly(sample, n);
      assert.equal(demo.demo, true);
      assert.equal(demo.floors.length, n);
      assert.equal((await response(demo)).status, 'invalid');
      assert.equal(demoYearly({...sample, mode:'live'}, n).status, 'invalid');
      assert.equal(Math.sign(gapCents(demo.total_value_now, demo.total_index_value_now)), n === 3 ? -1 : 1);
    }
    const record = sample.yearly.snapshots[6];
    assert.equal(normalizeYearly(record).status, 'running');
    assert(record.floors.some(f => f.value_now < f.index_value_now));
    for (const status of ['not_started','closed']) {
      assert.deepEqual(normalizeYearly({...record,status}), {status,floors:[]});
    }
    for (const patch of [{total_put_in:0}, {total_index_value_now:null}, {as_of:'invalid'},
                         {floors:[...record.floors,record.floors[0]]}]) {
      assert.equal(normalizeYearly({...record,...patch}).status, 'invalid');
    }
    for (const patch of [{buy_day:'2027-01-03'}, {ticker:'<script>'}, {put_in:0},
                         {value_now:null}, {index_value_now:NaN}, {stopped_trading:'yes'}]) {
      const bad = structuredClone(record);
      Object.assign(bad.floors[0], patch);
      assert.equal(normalizeYearly(bad).status, 'invalid');
    }
    assert.equal(yearSummary({...record,total_value_now:record.total_index_value_now}), 'Level with the S&P 500');
    """
    subprocess.run(["node", "--input-type=module", "-e", script], cwd=CITY, check=True, timeout=30)
