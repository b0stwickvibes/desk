"""Second implementation of the PS-1 rule in plain Python, written from PROTOCOL.md. Shares only the settings file."""
import json, math
from pathlib import Path
P = json.loads((Path(__file__).parent / "protocol.json").read_text())
mean = lambda v: sum(v) / len(v)
def mid(v): v = sorted(v); return (v[5] + v[6]) / 2                     # always 12 names

def fit(y, x): return sum(a * b for a, b in zip(y, x)) / sum(b * b for b in x)

def events(days):
    past, out = [], []
    for i, bar in enumerate(days):
        px = lambda n, k, f: float(bar[n][k][f]); gone = lambda n, k: math.isnan(px(n, k, 0))
        if any(gone(n, 0) or gone(n, 29) or sum(gone(n, k) for k in range(30)) > 1 for n in range(18)): continue
        early = [px(n, 29, 3) / px(n, 0, 0) - 1 for n in range(18)]
        late = [math.nan if gone(n, 31) or gone(n, 90) else px(n, 90, 0) / px(n, 31, 0) - 1 for n in range(18)]
        w = past[-P["warmup_sessions"]:]
        if len(w) == P["warmup_sessions"]:
            for k in range(3):
                own = list(range(6 * k, 6 * k + 6)); rest = [n for n in range(18) if n not in own]
                mk = [mid([e[n] for n in rest]) for e, _ in w]; now = mid([early[n] for n in rest]); z, own_past, own_now = {}, {}, {}
                for n in own:
                    b = fit([e[n] for e, _ in w], mk); own_past[n] = [e[n] - b * m for (e, _), m in zip(w, mk)]; own_now[n] = early[n] - b * now
                    z[n] = math.sqrt(mean([v * v for v in own_past[n]]))
                lead = [n for n in own if abs(own_now[n]) >= P["outsized_z"] * z[n]]
                if len(lead) != 1: continue
                peers = [n for n in own if n != lead[0]]; side = 1 if own_now[lead[0]] > 0 else -1
                lp, lr = [mean([l[n] for n in peers]) for _, l in w], [mean([l[n] for n in rest]) for _, l in w]; B = fit(lp, lr)
                want = mean([own_now[n] for n in peers])
                quiet = [(abs(mean([own_past[n][q] for n in peers]) - want), -q) for q in range(len(w)) if all(abs(own_past[n][q]) < P["outsized_z"] * z[n] for n in own)]
                if len(quiet) < P["control_days"]: continue
                near = [-q for _, q in sorted(quiet)[:P["control_days"]]]
                gross = side * (mean([late[n] for n in peers]) - B * mean([late[n] for n in rest])) * 1e4
                if math.isnan(gross): gross = -P["unresolved_charge_bp"]
                out.append((i, k, lead[0], side, gross, gross - side * mean([lp[q] - B * lr[q] for q in near]) * 1e4, gross - 2 * P["cost_bp_side"] * (1 + abs(B))))
        if not any(math.isnan(v) for v in late): past.append((early, late))
    return out

def tstat(x, lags=P["newey_west_lags"]):
    n, m = len(x), mean(x); g = lambda l: sum((x[i] - m) * (x[i - l] - m) for i in range(l, n)) / n
    return m / math.sqrt((g(0) + 2 * sum((1 - l / (lags + 1)) * g(l) for l in range(1, lags + 1))) / n)
