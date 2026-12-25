"""DR-3: do big dividend payers rise in the two weeks before their expected ex-dividend date? Rule in PROTOCOL.md."""
import json, math
from datetime import date, timedelta
from pathlib import Path
import numpy as np

P = json.loads((Path(__file__).parent / "protocol.json").read_text())
A, B, SH = P["entry_before"], P["exit_before"], P["control_shift"]
class Bad(ValueError): pass

def bars(raw, sym):
    """One Robinhood result -> {date: (open, close)}. Filler and zero-volume bars are dropped, malformed ones reject the stock."""
    if raw.get("symbol") != sym or raw.get("interval") != "day": raise Bad("wrong series")
    out = {}
    for b in raw["bars"]:
        if b.get("interpolated") or b["volume"] <= 0: continue
        d, o, c, h, l = b["begins_at"][:10], *(float(b[k + "_price"]) for k in ("open", "close", "high", "low"))
        if d in out: raise Bad("duplicate day")
        if not all(map(math.isfinite, (o, c, h, l))): raise Bad("bad number")
        if not l - 1e-6 <= min(o, c) <= max(o, c) <= h + 1e-6: raise Bad("price order")
        out[d] = (o, c)
    return out

def series(split, allin, days, sym, hedge=False):
    """-> open, close, cash dividend by trading day. For stocks the 'all' feed subtracts later dividends in dollars, so split minus all steps down
    on each ex-date. For SPY it scales by a percentage, so the ratio of closes steps up
    (its opens are wrong on some days and are not used). A payout above 3% is NaN: no trade may span it."""
    s, a = bars(split, sym), bars(allin, sym)
    if any(v[k] <= 0 for v in s.values() for k in (0, 1)): raise Bad("non-positive price")
    if not set(s) <= set(days): raise Bad("day outside calendar")
    o, c, q = (np.full(len(days), np.nan) for _ in range(3))
    for i, d in enumerate(days):
        if d in s and d in a:
            o[i], c[i] = s[d]; q[i] = a[d][1] / s[d][1] if hedge else s[d][1] - a[d][1]
            if not hedge and abs(s[d][0] - a[d][0] - q[i]) > .011: raise Bad("adjustment not a constant")
    if np.isnan(c).mean() > P["max_missing_bars"]: raise Bad("too many missing days")
    div, last, ref = np.zeros(len(days)), None, None
    for i in range(len(days)):
        if np.isnan(q[i]): continue
        if last is not None:
            step = ref * (1 - last / q[i]) if hedge else last - q[i]
            if step < -.011: raise Bad("adjustment rises")
            if step > .011: div[i] = step if step <= P["max_regular_yield"] * ref else np.nan
        last, ref = q[i], c[i]
    return o, c, div

def events(o, c, div, days, span):
    """Expected ex-dates (index into days): last year's ex-date plus 52 weeks. Uses only dividends paid at least 24 days before it."""
    dd = [date.fromisoformat(d) for d in days]; prev = np.r_[np.nan, c[:-1]]
    ex = [i for i in np.flatnonzero(div) if div[i] <= P["max_regular_yield"] * (prev[i] if np.isfinite(prev[i]) else c[i])]
    out, last = [], None
    for i in ex:
        paid = sum(0 <= (dd[j] - dd[i]).days <= P["history_days"] for j in ex); want = dd[i] + timedelta(days=P["repeat_days"])
        if not P["min_paid"] <= paid <= P["max_paid"] or not span[0] <= want.isoformat() <= span[1]: continue
        k = next((n for n in range(i, len(dd)) if dd[n] >= want), None)
        if k is None or (last is not None and (dd[k] - dd[last]).days < P["min_gap_days"]): continue
        out.append(k); last = k
    return out

def leg(s, i, j):
    """Buy at open of day i, sell at close of day j, keep dividends that go ex in between."""
    o, c, div = s
    if i < 0 or j >= len(o) or np.isnan(o[i]): return np.nan
    return P["missing_exit_charge"] if np.isnan(c[j]) else (c[j] - o[i] + div[i + 1:j + 1].sum()) / o[i]

def hedged(s, spy, k): return leg(s, k - A, k - B) - leg(spy, k - A, k - B)

def tstat(x, day, days):
    """Mean over its error, with events grouped by calendar week of entry (Newey-West across weeks)."""
    ok = np.isfinite(x); x, day = x[ok], day[ok]
    if len(x) < 30: return 0.0, math.inf
    wk = np.array([date.fromisoformat(days[d]).toordinal() // 7 for d in day]); z = np.bincount(wk - wk.min(), x - x.mean())
    v = z @ z + sum(2 * (1 - l / (P["newey_west_weeks"] + 1)) * (z[l:] @ z[:-l]) for l in range(1, P["newey_west_weeks"] + 1)); se = math.sqrt(max(v, 1e-18)) / len(x)
    return float(x.mean() / se), se

def table(data, spy, days, span):
    """Rows: stock number, expected ex-date index, control return before, control return after. No event return is computed here."""
    return [(n, k, hedged(s, spy, k - SH), hedged(s, spy, k + SH)) for n, s in enumerate(data.values()) for k in events(*s, days, span)]

def run(data, spy, days, span, draws, exam=False):
    T = table(data, spy, days, span); n = len(T); k = np.array([r[1] for r in T], int); who = np.array([r[0] for r in T], int)
    ctl = np.array([[r[2], r[3]] for r in T], float).reshape(-1, 2); _, se = tstat(ctl[:, 0], k - SH - A, days) if n else (0, math.inf); mde = P["power_multiple"] * se
    info = dict(stocks=len(data), events=n, mde_pct=mde * 100)
    if len(data) < P["min_stocks"] or n < P["exam_min_events" if exam else "min_events"] or (not exam and mde > P["max_mde"]): return dict(verdict="DATA INSUFFICIENT", **info)
    S = list(data.values()); g = np.array([hedged(S[a], spy, b) for a, b in zip(who, k)]); ok = np.isfinite(g); g, k, who, ctl = g[ok], k[ok], who[ok], ctl[ok]
    cost = 2 * (P["stock_bp_side"] + P["hedge_bp_side"]) / 1e4; net = g - cost; extra = g - ctl.mean(1); t, _ = tstat(net, k - A, days); xt, _ = tstat(extra, k - A, days)
    rng = np.random.default_rng(P["seed"]); fake = []
    for _ in range(draws):
        sh = rng.integers(P["placebo_shift"][0], P["placebo_shift"][1] + 1, len(S)); fake.append(np.nanmean([hedged(S[a], spy, b + sh[a] * (1 if b + sh[a] - B < len(days) else -1)) for a, b in zip(who, k)]))
    mid = np.median(k); tot = np.bincount(who, net, len(S)); r = dict(**info, traded=len(g), gross_pct=g.mean() * 100, net_pct=net.mean() * 100, t=t, excess_pct=np.nanmean(extra) * 100, excess_t=xt, stress_pct=(g.mean() - P["stress_multiple"] * cost) * 100,
        half1_pct=net[k < mid].mean() * 100, half2_pct=net[k >= mid].mean() * 100, without_best_pct=net[who != tot.argmax()].mean() * 100, win_pct=(net > 0).mean() * 100, sd_pct=net.std() * 100, placebo_pct=float((np.array(fake) < g.mean()).mean() * 100) if draws else 0.0, draws=draws)
    q = dict(after_costs=r["net_pct"] > 0 and t >= P["exam_min_t" if exam else "min_t"], beats_own_other_weeks=r["excess_pct"] > 0 and (exam or xt >= P["min_excess_t"]), stress=r["stress_pct"] > 0)
    if not exam: q.update(beats_random_dates=draws >= 40 and r["placebo_pct"] > P["min_placebo_pct"], steady=min(r["half1_pct"], r["half2_pct"], r["without_best_pct"]) > 0)
    return dict(verdict=("SURVIVES" if exam else "PASS TO EXAM") if all(q.values()) else "FAIL", checks={a: bool(b) for a, b in q.items()}, **r)
