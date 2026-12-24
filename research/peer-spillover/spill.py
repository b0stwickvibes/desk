"""PS-1: do a stock's close peers follow its outsized first half hour? Rule and gates. Synthetic use only; see PROTOCOL.md."""
import json, math
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np

HERE = Path(__file__).parent
P = json.loads((HERE / "protocol.json").read_text())
NAMES = [n for s in P["sectors"].values() for n in s]
SECTOR = np.repeat(np.arange(3), 6)
ET, BARS = ZoneInfo("America/New_York"), 91            # bars 09:30 .. 11:00 inclusive, labelled by start minute
OPEN, SIG, ENTRY, EXIT = 0, 29, 31, 90                 # 09:30 open, 09:59 close, 10:01 open, 11:00 open
WARM, Z, NEAR, LAGS = P["warmup_sessions"], P["outsized_z"], P["control_days"], P["newey_west_lags"]

class Bad(ValueError): pass
class Blocked(RuntimeError): pass

def real_run(*_):
    raise Blocked("PS-1 has no authorized data source, calendar receipt, retention or processing clearance")

def read_day(day, rows):
    """Rows (symbol, bar) for one date -> array [18 names, 91 minutes, open/high/low/close]; NaN = no bar. Any malformed row rejects the date."""
    out, seen = np.full((18, BARS, 4), np.nan), set()
    for s, b in rows:
        if s not in NAMES: raise Bad(f"unexpected name {s}")
        try: t = datetime.fromisoformat(b["t"].replace("Z", "+00:00"))
        except (KeyError, ValueError, AttributeError): raise Bad("bad timestamp")
        if t.tzinfo is None or t.second or t.microsecond: raise Bad("timestamp not a whole zoned minute")
        t = t.astimezone(ET)
        if t.date().isoformat() != day: raise Bad("bar from another date")
        k = t.hour * 60 + t.minute - 570
        if not 0 <= k < BARS: raise Bad("bar outside 09:30-11:00 ET")
        if (s, k) in seen: raise Bad("duplicate bar")
        seen.add((s, k))
        x = [b.get(q) for q in "ohlcv"]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0 for v in x): raise Bad("bad number")
        o, h, l, c, _ = x
        if not l <= min(o, c) <= max(o, c) <= h: raise Bad("price order")
        out[NAMES.index(s), k] = o, h, l, c
    return out

def signal(day):
    """09:30 open to 09:59 close, or None if the date is unusable. Sees bars before 10:00 only."""
    d = day[:, :SIG + 1]; gap = np.isnan(d[:, :, 0])
    if gap[:, OPEN].any() or gap[:, SIG].any() or (gap.sum(1) > 1).any(): return None
    return d[:, SIG, 3] / d[:, OPEN, 0] - 1

def later(day):
    """10:01 open to 11:00 open. NaN where either trade price is missing: never filled."""
    return day[:, EXIT, 0] / day[:, ENTRY, 0] - 1

def slope(y, x):
    q = (x * x).sum()
    return (y * (x if y.ndim == 1 else x[:, None])).sum(0) / q if q > 0 else np.nan

def decide(hr, hf, r, sector=SECTOR):
    """Events for one date from WARM earlier complete sessions (hr signal, hf later returns) and today's signal. No later price is an argument."""
    ev = []
    for k in range(3):
        own, oth = np.flatnonzero(sector == k), np.flatnonzero(sector != k)
        m, M = np.median(hr[:, oth], 1), np.median(r[oth])      # median: one wild outsider must not fake an event
        b = slope(hr[:, own], m); D = hr[:, own] - b * m[:, None]; d = r[own] - b * M
        s = np.sqrt((D * D).mean(0))
        if not np.isfinite(b).all() or not (s > 0).all(): continue
        big = np.abs(d / s) >= Z
        if big.sum() != 1: continue                                     # none, or a sector-wide move
        j = int(big.argmax()); keep = np.arange(6) != j; peers = own[keep]
        F, H = hf[:, peers].mean(1), hf[:, oth].mean(1); B = slope(F, H)
        quiet = np.flatnonzero(~(np.abs(D / s) >= Z).any(1))
        if len(quiet) < NEAR or not np.isfinite(B): continue
        far = np.abs(D[quiet][:, keep].mean(1) - d[keep].mean())
        near = quiet[np.lexsort((-quiet, far))[:NEAR]]                  # closest peer move; ties go to the latest date
        ev.append(dict(sector=k, leader=int(own[j]), g=float(np.sign(d[j])), peers=peers, others=oth, B=float(B), base=(F - B * H)[near]))
    return ev

def nw_t(x):
    x = np.asarray(x, float); n = len(x)
    if n < 10: return 0.0
    e = x - x.mean(); v = (e @ e) / n
    for l in range(1, LAGS + 1): v += 2 * (1 - l / (LAGS + 1)) * (e[l:] @ e[:-l]) / n
    return float(x.mean() / math.sqrt(v / n)) if v > 0 else 0.0

def walk(sig, fut, sector=SECTOR):
    """Chronological pass. sig[d] is None for an unusable date. -> list of (date index, event)."""
    hist, out = [], []
    for i, r in enumerate(sig):
        if r is None: continue
        if len(hist) == WARM: out += [(i, e) for e in decide(np.array([sig[h] for h in hist]), fut[hist], r, sector)]
        if np.isfinite(fut[i]).all(): hist = (hist + [i])[-WARM:]
    return out

def blind(events, scheduled, usable):
    """Support and noise before any event outcome is read. Uses only the quiet control days."""
    n = len({i for i, _ in events}); per = [sum(e["sector"] == k for _, e in events) for k in range(3)]
    sd = math.sqrt(np.mean([np.mean(e["base"] ** 2) for _, e in events])) * 1e4 if events else math.inf
    mde = P["power_multiple"] * sd / math.sqrt(n) if n else math.inf
    ok = usable >= P["min_usable"] * scheduled and n >= P["min_event_dates"] and min(per) >= P["min_events_per_sector"] and mde <= P["max_mde_bp"]
    return dict(event_dates=n, per_sector=per, noise_bp=sd, mde_bp=mde, usable=usable / scheduled if scheduled else 0, ok=bool(ok))

def outcomes(events, fut):
    """Rows: date, sector, gross bp, excess over quiet days bp, gross turnover factor, unresolved flag."""
    rows = []
    for i, e in events:
        f = fut[i]; need = np.r_[e["peers"], e["others"]]; miss = not np.isfinite(f[need]).all()
        y = -P["unresolved_charge_bp"] if miss else e["g"] * (f[e["peers"]].mean() - e["B"] * f[e["others"]].mean()) * 1e4
        rows.append((i, e["sector"], y, y - e["g"] * e["base"].mean() * 1e4, 1 + abs(e["B"]), miss))
    return np.array(rows, float).reshape(-1, 6)

def daily(rows, col):
    """One value per event date."""
    d = rows[:, 0]; return np.array([col[d == u].mean() for u in np.unique(d)])

def fakes(sig, fut, draws, seed):
    """Same rule on made-up groups holding two names from each real sector. -> gross t values."""
    rng, out = np.random.default_rng(seed), []
    for _ in range(draws):
        lab = np.empty(18, int)
        for k in range(3): lab[rng.permutation(np.flatnonzero(SECTOR == k))] = [0, 0, 1, 1, 2, 2]
        w = outcomes(walk(sig, fut, lab), fut); out.append(nw_t(daily(w, w[:, 2])) if len(w) else 0.0)
    return np.array(out)

def score(rows, n_dates, fake=None, first=0):
    cost = lambda c: rows[:, 2] - 2 * c * rows[:, 4]
    base, hard = cost(P["cost_bp_side"]), cost(P["stress_bp_side"]); net = daily(rows, base); days = np.unique(rows[:, 0]); mid = (first + n_dates) / 2
    by = [base[rows[:, 1] == k].sum() for k in range(3)]; rest = rows[:, 1] != int(np.argmax(by)); ex = daily(rows, rows[:, 3]); gross = daily(rows, rows[:, 2])
    se = abs(net.mean() / nw_t(net)) if nw_t(net) else math.inf
    r = dict(gross=gross.mean(), net=net.mean(), t=nw_t(net), upper=net.mean() + 1.96 * se, excess=ex.mean(), excess_t=nw_t(ex), stress=daily(rows, hard).mean(),
             half1=net[days < mid].mean() if (days < mid).any() else -1., half2=net[days >= mid].mean() if (days >= mid).any() else -1., without_best=daily(rows[rest], base[rest]).mean() if rest.any() else -1.)
    if fake is not None: r["fake_pct"] = float((fake < nw_t(gross)).mean() * 100)
    r["gates"] = dict(net=r["net"] > 0 and r["t"] >= P["min_t"], own_move=r["excess"] > 0 and r["excess_t"] >= P["min_excess_t"], real_peers=fake is not None and r["fake_pct"] > P["min_fake_pct"],
                      stress=r["stress"] > 0, stable=min(r["half1"], r["half2"], r["without_best"]) > 0)
    return r

def plan_dates(calendar, period, warmup=WARM):
    """Full sessions for a period plus the warm-up before it. calendar: raw bytes of a reviewed [[date, close], ...] list."""
    import hashlib
    if hashlib.sha256(calendar).hexdigest() not in P["calendar_receipts"]: raise Blocked("no reviewed exchange calendar")
    rows = json.loads(calendar); d = [r[0] for r in rows]
    if d != sorted(set(d)): raise Bad("calendar order")
    full = [a for a, close in rows if close == "16:00" and a not in P["sw1_dates_never_used"]]
    a, b = P[period]; inside = [x for x in full if a <= x <= b]; before = [x for x in full if x < a][-warmup:]
    if len(before) < warmup or not inside or d[0] > before[0] or d[-1] < b: raise Bad("calendar does not cover the period")
    return before + inside

def study(days, draws=0, seed=P["seed"]):
    """Period A. days: arrays from read_day in date order. Stops before outcomes if support or power fails."""
    sig = [signal(d) for d in days]; fut = np.array([later(d) for d in days]); ev = walk(sig, fut)
    first = next((i + 1 for i in range(len(days)) if sum(s is not None and np.isfinite(fut[q]).all() for q, s in enumerate(sig[:i + 1])) == WARM), len(days))
    b = blind(ev, len(days) - first, sum(s is not None for s in sig[first:]))
    if not b["ok"]: return dict(verdict="DATA INSUFFICIENT", blind=b)
    rows = outcomes(ev, fut)
    if rows[:, 5].mean() > P["max_unresolved"]: return dict(verdict="DATA INSUFFICIENT", blind=b, unresolved=float(rows[:, 5].mean()))
    r = score(rows, len(days), fakes(sig, fut, draws, seed) if draws else None, first)
    return dict(verdict="PASS TO EXAM" if all(r["gates"].values()) else "FAIL", draws=draws, blind=b, **r)

def exam(days, period_a):
    """Period B, opened once and only after period A passes every gate. Same rule, nothing refitted."""
    if period_a.get("verdict") != "PASS TO EXAM" or period_a.get("draws", 0) < P["fake_draws"]: raise Blocked("period A has not passed")
    sig = [signal(d) for d in days]; fut = np.array([later(d) for d in days]); rows = outcomes(walk(sig, fut), fut)
    n = len(np.unique(rows[:, 0]))
    if n < P["min_exam_dates"] or np.mean([s is not None for s in sig]) < P["min_usable"] or rows[:, 5].mean() > P["max_unresolved"]: return dict(verdict="DATA INSUFFICIENT", event_dates=n)
    r = score(rows, len(days)); g = dict(net=r["net"] > 0 and r["t"] >= P["min_exam_t"], own_move=r["excess"] > 0, stress=r["stress"] > 0)
    r["gates"] = g; return dict(verdict="SURVIVES" if all(g.values()) else "FAIL", event_dates=n, **r)
