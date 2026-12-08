"""Focused regression tests: no broker, credentials, account or network use."""
import ast
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from agents.calibration import DEFAULT_PARAMS, CalibrationEngine
from core import quote_health
from core.backtest.bars import Bar
from core.backtest.simulator import simulate_bracket
from core.risk import RiskManager, size_position
from core.risk_limits import MAX_CAPITAL_PCT_PER_TRADE
from core.trail_policy import effective_trail_pct


@pytest.mark.parametrize('value',[None,float('nan'),float('inf'),-1])
def test_unknown_quotes_block(value):
    assert quote_health.is_stale(value,30)
    assert quote_health.is_too_wide(value,100)


def test_quote_cache_ages(monkeypatch):
    monkeypatch.setattr(quote_health.time,'monotonic',lambda:110)
    monkeypatch.setattr(quote_health,'_CACHE',{'X':(100,25)})
    assert quote_health.quote_age_s('X')==35
    assert quote_health.is_stale(35,30)


def test_disabled_quote_guards():
    assert not quote_health.is_stale(None,0)
    assert not quote_health.is_too_wide(None,0)


def test_risk_cap_shared():
    assert MAX_CAPITAL_PCT_PER_TRADE == RiskManager.MAX_CAPITAL_PCT_PER_TRADE == 0.10
    assert size_position(10000,10,9,max_deploy_pct=1)*10 <= 1000
    r=RiskManager(10000).calculate_position_size(10,9,10)
    assert r.deployed_capital <= 1000


@pytest.mark.parametrize('data,validation',[(None,None),([],None),([{}],None),([{}],{'candidate_wins':False}),
    ([{}],{'candidate_wins':True,'candidate_score':float('nan'),'baseline_score':0.2,'improvement':0.1})])
def test_calibration_requires_positive_validation(monkeypatch,data,validation):
    e=CalibrationEngine()
    monkeypatch.setattr(e,'_propose',lambda *a:{'variable':'min_gap_pct','new_value':5.0})
    monkeypatch.setattr(e,'_backtest_validate',lambda *a:validation)
    r=e.run_cycle(trades=[],sessions=[],starting_equity=10000,current_params=DEFAULT_PARAMS,
                  backtest_dataset=data)
    assert r.new_params == DEFAULT_PARAMS
    assert r.experiment.new_value is None


def test_calibration_accepts_verified_win(monkeypatch):
    e=CalibrationEngine()
    monkeypatch.setattr(e,'_propose',lambda *a:{'variable':'min_gap_pct','new_value':5.0})
    monkeypatch.setattr(e,'_backtest_validate',lambda *a:{'candidate_wins':True,'candidate_score':0.4,
                                                       'baseline_score':0.2,'improvement':0.2})
    r=e.run_cycle(trades=[],sessions=[],starting_equity=10000,current_params=DEFAULT_PARAMS,backtest_dataset=[{}])
    assert r.new_params['min_gap_pct']==5


def bar(o,h,low,c):
    return Bar(open=o,high=h,low=low,close=c,volume=10000,timestamp=datetime(2026,1,2,15,0,tzinfo=UTC))


@pytest.mark.parametrize('frac',[0.2,0.5,0.8])
def test_scale_weights_and_independent_runner(frac):
    r=simulate_bracket(entry=100,stop=98,target=110,side='long',scale_frac=frac,
                       trail_pct=.30,forward_bars=[bar(100,101,99.9,100.5),bar(101,110,100.9,109)])
    assert r.exit_price == pytest.approx(frac*r.scaler_exit_price+(1-frac)*r.runner_exit_price)
    # Runner stops on the first bar at a 0.3% pullback, before scaler target.
    assert r.runner_exit_price == pytest.approx(101*.997)


def test_trail_policy_percent_and_tick_floors():
    assert effective_trail_pct(100,.30,2)==.30
    assert effective_trail_pct(10,.30,2)==.50
    assert effective_trail_pct(1,.30,5)==2


def test_live_and_replay_use_same_trail_function():
    # Public alias remains available without loading the broker module here.
    tree=ast.parse((Path(__file__).parents[1]/'core/executor.py').read_text())
    assert any(isinstance(n,ast.ImportFrom) and n.module=='core.trail_policy' and
               any(a.name=='effective_trail_pct' for a in n.names) for n in ast.walk(tree))

@pytest.mark.parametrize('rows',[[{'tickers':['FUTURE'],'valid_from':'2030-01-01'}],
                                [{'tickers':['UNKNOWN']}],[{'tickers':['BAD'],'valid_from':'junk'}]])
def test_historical_universe_never_falls_forward(monkeypatch,rows):
    from core.backtest import dataset
    monkeypatch.setattr(dataset,'_supabase_get',lambda *a:rows)
    assert dataset.load_universe_registry_tag('test',as_of='2026-01-01') == []


def test_historical_universe_latest_valid_snapshot(monkeypatch):
    from core.backtest import dataset
    monkeypatch.setattr(dataset,'_supabase_get',lambda *a:[
        {'tickers':['FUTURE'],'valid_from':'2030-01-01'},
        {'tickers':['old'],'valid_from':'2020-01-01'},
        {'tickers':['new'],'valid_from':'2025-01-01'}])
    assert dataset.load_universe_registry_tag('test',as_of='2026-01-01') == ['NEW']


def test_all_paused_means_no_live_detectors(monkeypatch):
    from core import config, setups
    monkeypatch.setattr(config,'overrides_load_state',lambda:'ok')
    monkeypatch.setattr(config,'resolve',lambda:{'active_detectors':''})
    monkeypatch.setattr(config,'paused_detectors',lambda:{d.setup_name for d in setups.ALL_DETECTORS})
    assert setups.active_detectors() == []
    assert setups.active_detectors(honor_pause=False) == setups.ALL_DETECTORS


def test_backtester_costs_and_short_signals(monkeypatch):
    from core.backtest import engine
    bt=engine.Backtester(min_warmup_bars=1)
    assert bt.costs.per_side_bps > 0
    assert engine._MAX_NOTIONAL_FRAC == .10
    match=SimpleNamespace(side='short',entry=100,stop=102,target=90,conviction='A',setup_name='short_test')
    monkeypatch.setattr(engine,'score_all',lambda *a,**k:[match])
    monkeypatch.setattr(engine,'best_match',lambda m:m[0] if m else None)
    result=bt.run([{'candidate':{'ticker':'TEST','gap_pct':10,'premkt_volume':1000000},
                   'bars':[bar(100,101,99,100),bar(100,101,99,100),bar(100,101,90,95)]}],{},starting_equity=10000)
    assert len(result.trades)==1
    assert result.trades[0]['side']=='short'
    assert result.trades[0]['cost']>0
    assert result.trades[0]['shares']*100 <= 1000


def test_api_auth_missing_fails_closed(monkeypatch):
    import hmac
    import os

    from fastapi import Depends, HTTPException
    from fastapi.security import HTTPBasic, HTTPBasicCredentials
    root=Path(__file__).parents[1]
    tree=ast.parse((root/'api/main.py').read_text())
    funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in {'_auth_configured','require_auth'}]
    ns={'os':os,'hmac':hmac,'HTTPException':HTTPException,'HTTPBasicCredentials':HTTPBasicCredentials,
        'Depends':Depends,'_security':HTTPBasic(auto_error=False),'status':SimpleNamespace(HTTP_401_UNAUTHORIZED=401)}
    exec(compile(ast.Module(body=funcs,type_ignores=[]),'api-auth-test','exec'),ns)
    monkeypatch.delenv('PYTHON_DASHBOARD_USER',raising=False)
    monkeypatch.delenv('PYTHON_DASHBOARD_PASS',raising=False)
    with pytest.raises(HTTPException) as e:
        ns['require_auth'](None)
    assert e.value.status_code==503


def test_macro_btc_never_uses_equity_executor():
    from worker.macro_multi_tf import _try_execute
    r=_try_execute(None,SimpleNamespace(symbol='BTC/USD'),equity=1000000,dry_run=False)
    assert r['shadow_only'] and not r['ok']


def test_legacy_cap_can_only_tighten(monkeypatch):
    from core.risk_limits import max_trade_pct
    monkeypatch.setenv('GAPGO_MAX_TRADE_PCT','0.50')
    assert max_trade_pct()==.10
    monkeypatch.setenv('GAPGO_MAX_TRADE_PCT','0.05')
    assert max_trade_pct()==.05
    monkeypatch.setenv('GAPGO_MAX_TRADE_PCT','nan')
    assert max_trade_pct()==0


def test_demotion_persists_disabled_roster_through_config_reload(monkeypatch):
    """Real demotion -> mocked durable DB -> real cache reload -> real roster."""
    import json
    from core import config,setups,edge_governance
    from worker import elevation_jobs
    store={'active_detectors':'orb,rsi_reversion'}
    class Response:
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def read(self):return json.dumps([{'key':k,'value':v} for k,v in store.items()]).encode()
    def request(req,timeout):
        if req.get_method() == 'POST':
            for row in json.loads(req.data):store[row['key']]=row['value']
        elif req.get_method() == 'DELETE':
            store.pop(req.full_url.split('key=eq.')[-1],None)
        return Response()
    monkeypatch.setattr(config,'_supa_creds',lambda:('https://test.invalid','fake'))
    monkeypatch.setattr(config._urlreq,'urlopen',request)
    monkeypatch.setattr(config,'_OV_CACHE',None)
    monkeypatch.setattr(config,'_OV_CACHE_TS',0)
    monkeypatch.setattr(config,'_OV_LOAD_STATE','never')
    monkeypatch.delenv('GAPGO_ACTIVE_DETECTORS',raising=False)
    monkeypatch.setattr(edge_governance,'auto_demote_enabled',lambda:True)
    monkeypatch.setattr(edge_governance,'should_sprt_auto_demote',lambda **k:True)
    monkeypatch.setattr(elevation_jobs,'_event',lambda *a,**k:None)
    monkeypatch.setattr(elevation_jobs,'_alert',lambda *a,**k:None)
    assert elevation_jobs._maybe_auto_demote_sprt(alarm=True,n_post_baseline=50,already_demoted=False,
                                                  roster='orb,rsi_reversion')
    assert store['active_detectors']=='none'
    config._OV_CACHE=None; config._OV_CACHE_TS=0; config._OV_LOAD_STATE='never'
    assert config.resolve()['active_detectors']=='none'
    assert setups.active_detectors()==[]
    snap=config.routing_snapshot()
    assert snap['explicit_disabled'] and not snap['full_roster'] and snap['live_detectors']==[]



def test_unroute_last_then_route_from_disabled(monkeypatch):
    from core import config,setups
    from pydantic import BaseModel
    root=Path(__file__).parents[1]
    tree=ast.parse((root/'api/routes/strategies.py').read_text())
    selected=[n for n in tree.body if (isinstance(n,ast.ClassDef) and n.name=='RouteResponse') or
              (isinstance(n,ast.FunctionDef) and n.name=='_set_routed')]
    store={'active_detectors':'orb'}
    monkeypatch.delenv('GAPGO_ACTIVE_DETECTORS',raising=False)
    monkeypatch.setattr(config,'resolve',lambda:dict(store))
    monkeypatch.setattr(config,'set_override',lambda k,v,**kw:store.update({k:v}))
    ns={'BaseModel':BaseModel,'_writes_enabled':lambda:True}
    exec(compile(ast.Module(body=selected,type_ignores=[]),'route-test','exec'),ns)
    r=ns['_set_routed']('orb',routed=False,updated_by='test')
    assert r.status=='ok' and r.active_detectors==[] and store['active_detectors']=='none'
    monkeypatch.setattr(config,'overrides_load_state',lambda:'ok')
    assert setups.active_detectors()==[]
    r=ns['_set_routed']('orb',routed=True,updated_by='test')
    assert r.status=='ok' and r.active_detectors==['orb'] and store['active_detectors']=='orb'


def test_decay_removal_expands_legacy_all_and_preserves_none():
    from core.edge_governance import remove_detectors
    from core.setups import ALL_DETECTORS
    names = [d.setup_name for d in ALL_DETECTORS]
    assert remove_detectors('', {names[0]}) == ','.join(names[1:])
    assert remove_detectors('', set(names)) == 'none'
    assert remove_detectors('none', {names[0]}) == 'none'
