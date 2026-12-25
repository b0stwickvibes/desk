"""ED-1: eight daily-bar rules on funds, judged together. Rules and pass marks are in PROTOCOL.md."""
import json, math
from datetime import date
from pathlib import Path
import numpy as np

P = json.loads((Path(__file__).parent / "protocol.json").read_text())
SEC, CTY, TRD = P["sectors"].split(), P["countries"].split(), P["trend"].split()
NAMES = list(dict.fromkeys(["SPY"] + SEC + CTY + TRD + P["other"].split())); AT = {n: k for k, n in enumerate(NAMES)}
class Bad(ValueError): pass

# ---------- prices ----------
def bars(raw, sym):
    if raw.get("symbol") != sym or raw.get("interval") != "day": raise Bad("wrong series")
    out = {}
    for b in raw["bars"]:
        d, o, c, h, l = b["begins_at"][:10], *(float(b[k + "_price"]) for k in ("open", "close", "high", "low"))
        if d in out: raise Bad("duplicate day")
        if b.get("interpolated") or (b["volume"] <= 0 and h == l): continue          # filler
        if not all(map(math.isfinite, (o, c, h, l))): raise Bad("bad number")
        if not l - 1e-6 <= min(o, c) <= max(o, c) <= h + 1e-6: raise Bad("price order")
        out[d] = (o, c)
    return out

def series(split, allin, days, sym):
    """-> open, close, payout per day. The 'all' feed is split minus later payouts in dollars, or (SPY) split times a factor. Only payouts are taken from it."""
    s, a = bars(split, sym), bars(allin, sym); both = [d for d in days if d in s and d in a]
    if not both or any(min(s[d]) <= 0 for d in both): raise Bad("no usable prices")
    x = np.array([(*s[d], *a[d]) for d in both]); gap = np.abs((x[:, 0] - x[:, 2]) - (x[:, 1] - x[:, 3])); rat = np.abs(x[:, 2] / x[:, 0] - x[:, 3] / x[:, 1])
    dollars = (gap < .0015).mean() > .9
    if not dollars and (rat < 1e-5).mean() <= .9: raise Bad("adjustment not understood")
    o, c, div = np.full(len(days), np.nan), np.full(len(days), np.nan), np.zeros(len(days)); pos = {d: i for i, d in enumerate(days)}; last = None
    for d, (so, sc, _, ac) in zip(both, x):
        i = pos[d]; o[i], c[i] = so, sc; adj = sc - ac if dollars else ac / sc
        if last:
            pay = last[0] - adj if dollars else last[1] * (1 - last[0] / adj)
            if pay < -.0015 - 1e-5 * last[1]: raise Bad("payout below zero on " + d)
            if pay > .0015 + 1e-5 * last[1]: div[i] = pay if pay <= P["large_payout"] * last[1] else np.nan
        last = (adj, sc)
    first = pos[both[0]]
    if np.isnan(c[first:]).mean() > P["max_missing"]: raise Bad("too many missing days")
    return o, c, div

class Market:
    """All funds on SPY's trading days. grow(n, a, b) is the log total return of fund n from close a to close b."""
    def __init__(self, days, data):
        T = len(days); self.days = days; self.d = [date.fromisoformat(x) for x in days]; self.O, self.C, self.D = (np.full((T, len(NAMES)), np.nan) for _ in range(3))
        for n, (o, c, v) in data.items(): self.O[:, AT[n]], self.C[:, AT[n]], self.D[:, AT[n]] = o, c, v
        r = np.full((T, len(NAMES)), np.nan)
        for n in range(len(NAMES)):
            k = np.flatnonzero(np.isfinite(self.C[:, n]))
            if len(k) > 1:
                r[k[0] + 1:, n] = 0; r[k[1:], n] = np.log((self.C[k[1:], n] + self.D[k[1:], n]) / self.C[k[:-1], n])
        self.r = r; self.bad = np.cumsum(np.isnan(r), 0); self.cum = np.cumsum(np.nan_to_num(r), 0)
        m = [(x.year, x.month) for x in self.d]; w = [(x.toordinal() - 1) // 7 for x in self.d]
        self.months = [(i, j) for i, j in blocks(m)]; self.weeks = [(i, j) for i, j in blocks(w)]
    def grow(self, n, a, b):
        n = [AT[x] for x in n]
        return np.full(len(n), np.nan) if a < 0 or b < a else np.where(self.bad[b, n] == self.bad[a, n], self.cum[b, n] - self.cum[a, n], np.nan)
    def legs(self, i, j):
        """Return of every fund: buy at the open of day i, sell at the close of day j, keep payouts in between."""
        x = (self.C[j] - self.O[i] + self.D[i + 1:j + 1].sum(0)) / self.O[i]
        return np.where(np.isfinite(self.O[i]) & np.isnan(self.C[j]), np.inf, x)          # inf = no exit price

def blocks(key):
    cut = [0] + [i for i in range(1, len(key)) if key[i] != key[i - 1]] + [len(key)]
    return [(a, b - 1) for a, b in zip(cut, cut[1:])]

def book(**w):
    x = np.zeros(len(NAMES))
    for n, v in w.items(): x[AT[n]] += v
    return x
def top(names, score, k, hedge):
    """Equal money in the k best scores, short the same money of the hedge."""
    ok = [i for i in np.argsort(-score, kind="stable") if np.isfinite(score[i])]
    return None if len(ok) < 2 * k else book(**{names[i]: 1 / k for i in ok[:k]}) + book(**{hedge: -1.})

# ---------- the eight rules: each yields (first day, last day, weights); weights use closes before the first day only ----------
def R1(M):
    """Sector momentum: each month hold the 3 sectors with the best 12-month return, skipping the latest month."""
    for m in range(13, len(M.months)): yield *M.months[m], top(SEC, M.grow(SEC, M.months[m - 13][1], M.months[m - 2][1]), 3, "SPY")
def R2(M):
    """Sector seasonality: each month hold the 3 sectors that did best against SPY in that same calendar month in earlier years (at least 4)."""
    for m in range(49, len(M.months)):
        h = np.array([M.grow(SEC, M.months[q - 1][1], M.months[q][1]) - M.grow(["SPY"], M.months[q - 1][1], M.months[q][1]) for q in range(m - 12, 0, -12)]); n = np.isfinite(h).sum(0)
        yield *M.months[m], top(SEC, np.where(n >= 4, np.nansum(h, 0) / np.maximum(n, 1), np.nan), 3, "SPY")
def last5(M):
    return [(b - 4, b, a) for a, b in M.months[1:] if b - a >= 14]
def R3(M):
    """Treasury month-end: own TLT for the last 5 trading days of the month."""
    for i, j, _ in last5(M): yield i, j, book(TLT=1.)
def R4(M):
    """Month-end rebalancing: for the last 5 trading days, buy whichever of SPY and TLT lagged this month and short the other."""
    for i, j, a in last5(M):
        g = M.grow(["SPY", "TLT"], a - 1, i - 1); s = np.sign(g[1] - g[0]); yield i, j, None if not np.isfinite(s) or s == 0 else book(SPY=.5 * s, TLT=-.5 * s)
def R5(M):
    """Options week: own SPY for the week that holds the third Friday."""
    for i, j in M.weeks:
        f = M.d[i].toordinal() - M.d[i].weekday() + 4
        if 15 <= date.fromordinal(f).day <= 21: yield i, j, book(SPY=1.)
def R6(M):
    """Country pullback: each week buy last week's 4 worst country funds, short EFA."""
    for q in range(2, len(M.weeks)): yield *M.weeks[q], top(CTY, -M.grow(CTY, M.weeks[q - 2][1], M.weeks[q - 1][1]), 4, "EFA")
def R7(M):
    """Credit leads stocks: each week be long SPY if HYG beat IEF over the last 10 days, short if it lagged."""
    for i, j in M.weeks:
        g = M.grow(["HYG", "IEF"], i - 11, i - 1); s = np.sign(g[0] - g[1]); yield i, j, None if not np.isfinite(s) or s == 0 else book(SPY=s)
def R8(M):
    """Trend in six markets: each month go with the sign of the 12-month return, sized by 1 / 60-day volatility, total size 1."""
    for m in range(12, len(M.months)):
        i, j = M.months[m]; g = np.sign(M.grow(TRD, M.months[m - 12][0] - 1 if m > 12 else 0, i - 1)); v = M.r[max(i - 60, 0):i, [AT[n] for n in TRD]].std(0)
        if not np.all(np.isfinite(g)) or not np.all(v > 0): yield i, j, None; continue
        w = g / v; yield i, j, book(**dict(zip(TRD, w / np.abs(w).sum())))
RULES = dict(R1=R1, R2=R2, R3=R3, R4=R4, R5=R5, R6=R6, R7=R7, R8=R8); FIXED = ("R3", "R5")
RATE = np.array([P["country_bp_side"] if n in CTY else P["bp_side"] for n in NAMES]) / 1e4

# ---------- judging ----------
def tstat(x):
    z = x - x.mean(); L = P["lags"]; v = z @ z + sum(2 * (1 - l / (L + 1)) * (z[l:] @ z[:-l]) for l in range(1, L + 1))
    return float(x.mean() / (math.sqrt(max(v, 1e-18)) / len(x)))

def trades(M, rule, span):
    """Weights and fund returns per trade. A trade whose period runs past the end of the data is dropped."""
    E = [(i, j, w) for i, j, w in RULES[rule](M) if w is not None and i > 0 and span[0] <= M.days[i] and M.days[j] <= span[1]]
    return np.array([(i, j) for i, j, _ in E], int).reshape(-1, 2), np.array([w for *_, w in E]).reshape(-1, len(NAMES)), np.array([M.legs(i, j) for i, j, _ in E]).reshape(-1, len(NAMES))
def pnl(W, R):
    """After-cost return per trade. A position with no exit price is charged 10% of its size, long or short."""
    x = np.where(np.isinf(R), P["missing_exit_charge"] * np.abs(W), W * np.where(np.isinf(R), 0, R))
    return np.where(W != 0, x, 0).sum(1) - 2 * (np.abs(W) * RATE).sum(1)

def placebo(M, rule, when, W, R, end):
    """Same trades with the timing broken: positions slid along the calendar, or, for the two fixed-date rules, dates moved 5 to 12 trading days."""
    n = len(W)
    if rule not in FIXED: return np.array([np.nanmean(pnl(np.roll(W, s, 0), R)) for s in range(P["placebo_gap"], n - P["placebo_gap"] + 1) if rule != "R2" or s % 12])
    lo, hi = P["date_shift"]; sh = [s for k in range(lo, hi + 1) for s in (-k, k)]; last = max(k for k, d in enumerate(M.days) if d <= end)
    A = np.array([[pnl(W[q:q + 1], M.legs(i + s, j + s)[None])[0] if i + s > 0 and j + s <= last else np.nan for s in sh] for q, (i, j) in enumerate(when)]); g = np.random.default_rng(P["seed"])
    return np.array([np.nanmean(A[np.arange(n), g.integers(0, len(sh), n)]) for _ in range(P["draws"])])

def judge(M, rule, span, exam=False, blind=False):
    when, W, R = trades(M, rule, span); n = len(W); r = dict(rule=rule, events=n)
    if n < P["exam_min_events" if exam else "min_events"]: return dict(verdict="NOT ENOUGH TRADES", **r)
    fake = placebo(M, rule, when, W, R, span[1]); r.update(first=M.days[when[0, 0]], noise_pct=float(np.nanstd(fake) * 100))
    if blind: return r
    x = pnl(W, R); keep = np.isfinite(x); x, i = x[keep], when[keep, 0]; cost = 2 * (np.abs(W[keep]) * RATE).sum(1); h = len(x) // 2; recent = np.array([M.days[k] >= P["recent_from"] for k in i])
    r.update(traded=len(x), gross_pct=(x + cost).mean() * 100, net_pct=x.mean() * 100, t=tstat(x), stress_pct=(x - cost).mean() * 100, placebo_pct=float((fake < x.mean()).mean() * 100), placebo_avg_pct=float(np.nanmean(fake) * 100), win_pct=(x > 0).mean() * 100,
             half1_pct=x[:h].mean() * 100, half2_pct=x[h:].mean() * 100, without_best5_pct=np.sort(x)[:-5].mean() * 100, recent_pct=x[recent].mean() * 100 if recent.any() else 0.)
    q = dict(after_costs=r["net_pct"] > 0 and r["t"] >= P["exam_min_t" if exam else "min_t"], double_costs=r["stress_pct"] > 0)
    if not exam: q.update(beats_wrong_timing=r["placebo_pct"] >= P["min_placebo_pct"], both_halves=min(r["half1_pct"], r["half2_pct"]) > 0, last_five_years=r["recent_pct"] > 0, without_best5=r["without_best5_pct"] > 0)
    return dict(verdict=("SURVIVES" if exam else "PASS TO EXAM") if all(q.values()) else "FAIL", checks={k: bool(v) for k, v in q.items()}, **r)
