import json, sys, math, hashlib, numpy as np, pandas as pd, tlib as lib, signals as g

def legs(S, keep):
    """One row per symbol-trade: day index, heavy flag, fade return before costs in bp, size of the block move in bp."""
    out = []
    for sym in lib.SYMS:
        d, hi, lo = g.masks(S[sym]); f = S[sym]["fill"]; y = -d * (f[:, 1:] / f[:, :-1] - 1) * 1e4
        size = np.zeros_like(y); size[:, 1:] = np.abs(S[sym]["px"][:, 1:] / S[sym]["px"][:, :-1] - 1) * 1e4
        for m, h in ((hi, 1), (lo, 0)):
            i, k = np.nonzero(m & keep[:, None]); out.append(np.c_[i, np.full(len(i), h), y[i, k], size[i, k]])
    return np.concatenate(out)

def contrast(L):
    """Heavy minus normal at equal move size (linear control), t clustered by day. Also the two raw means."""
    X = np.c_[np.ones(len(L)), L[:, 1], L[:, 3]]; A = np.linalg.inv(X.T @ X); b = A @ X.T @ L[:, 2]; u = (L[:, 2] - X @ b)[:, None] * X
    s = pd.DataFrame(u).groupby(L[:, 0]).sum().to_numpy(); V = A @ (s.T @ s) @ A
    return float(L[L[:, 1] == 1, 2].mean()), float(L[L[:, 1] == 0, 2].mean()), float(b[1]), float(b[1] / math.sqrt(V[1, 1]))

def positions(S):
    P = {}
    for sym in lib.SYMS:
        d, hi, _ = g.masks(S[sym]); P[sym] = np.where(hi, -d, 0.0)
    return P

def run(days, S, keep):
    P = positions(S); r, x = lib.score("VS-1", P, S, keep)
    calm = ~((days[keep] >= "2020-02-20") & (days[keep] <= "2020-04-30"))
    hv, nv, diff, ct = contrast(legs(S, keep)); se = r["net_bp"] / r["t"] if r["t"] else float("inf")
    r.update(ex_crisis_bp=float(x[calm].mean() * 1e4), heavy_gross_bp_per_trade=hv, normal_gross_bp_per_trade=nv, diff_bp=diff, diff_t=ct,
             upper95_bp=float(r["net_bp"] + 1.645 * abs(se)), net_at_2bp_side=float(lib.score("", P, S, keep, 0.0002)[1].mean() * 1e4),
             heavy_trades=int(sum((P[s][keep] != 0).sum() for s in lib.SYMS)))
    gates = {"1 net>0 and t>=2.54": r["net_bp"] > 0 and r["t"] >= 2.54, "2 above 95th shift": r["above_p95"],
             "3 both halves, both symbols": min(r["half1_bp"], r["half2_bp"], r["spy_bp"], r["qqq_bp"]) > 0,
             "4 positive without the 2020 crash": r["ex_crisis_bp"] > 0, "5 heavy beats normal volume": diff > 0 and ct >= 1.645}
    r["gates"] = {k: bool(v) for k, v in gates.items()}
    r["verdict"] = "SCREEN PASSED" if all(gates.values()) else "NOT WORTH TRADING" if r["upper95_bp"] < 1 else "COULDN'T TELL"
    return r

if __name__ == "__main__":
    h = hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()
    if h != "acd39543dce87b418b45ab39e50f2b14d64b78eb38e3241aba2a334990cfb126": sys.exit("STOP: wrong data file")
    r = run(*g.load(sys.argv[1])); json.dump(r, open("result.json", "w"), indent=1)
    for k, v in r.items(): print(f"{k:28} {round(v, 3) if isinstance(v, float) else v}")
