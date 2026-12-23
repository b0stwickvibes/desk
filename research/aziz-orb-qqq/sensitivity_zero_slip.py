"""POST-RESULT sensitivity, written after the verdict. Cannot change it (protocol.md fixes comm+1bp).

Question: would edge tests E1-E5 pass at the paper's own cost (commission, zero slippage)?
"""
import numpy as np

import backtest as bt


def main() -> None:
    post = [d for d in bt.build_days("2016-01-01", bt.END) if d.date > bt.SPLIT]
    half = len(post) // 2
    halves = [post[:half], post[half:]]
    trades = [d for d in post if d.status == "trade"]
    for cost in ("gross", "comm"):
        base, ctl = bt.metrics(post, cost), bt.controls(post, cost)
        r = bt.run(trades, np.array([[t.side for t in trades]]), cost).acct_r[0]
        years = {}
        for t, v in zip(trades, r):
            years[t.date[:4]] = years.get(t.date[:4], 0.0) + float(v)
        best_year = max(years, key=years.get)
        no_trade = bt.metrics(post, cost, frozenset([trades[int(r.argmax())].date]))["mean_R"]
        no_year = bt.metrics([d for d in post if d.date[:4] != best_year], cost)["mean_R"]
        h = [bt.metrics(s, cost)["mean_R"] for s in halves]
        print(f"[{cost}] mean R {base['mean_R']:.4f}, avg trade {base['avg_trade_pct']:.4f}% -> E1 {'pass' if base['mean_R'] > 0 and base['avg_trade_pct'] > 0 else 'fail'}")
        print(f"[{cost}] percentile of random {ctl['strategy_percentile_R']:.1f} (needs 95) -> E2 {'pass' if ctl['strategy_mean_R'] >= ctl['random_p95_mean_R'] else 'fail'}")
        print(f"[{cost}] always-long mean R {ctl['always_long_mean_R']:.4f} -> E3 {'pass' if ctl['strategy_mean_R'] > ctl['always_long_mean_R'] else 'fail'}")
        print(f"[{cost}] halves {h[0]:.4f} / {h[1]:.4f} -> E4 {'pass' if min(h) > 0 else 'fail'}")
        print(f"[{cost}] without best trade {no_trade:.4f}, without best year {best_year} {no_year:.4f} -> E5 {'pass' if no_trade > 0 and no_year > 0 else 'fail'}")


if __name__ == "__main__":
    main()
