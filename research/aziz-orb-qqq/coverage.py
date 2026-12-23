"""Coverage report for the cached bars. Computes no returns."""
import pandas as pd

from market import DATA, expected_sessions, load_daily, load_minutes


def main() -> None:
    raw = pd.read_csv(DATA / "qqq_1min_rth.csv.gz")
    daily, m = load_daily(), load_minutes()
    cal = expected_sessions("2016-01-01", "2026-12-22")
    have_m, have_d, want = set(raw.date), set(daily.date), set(cal.date)
    print(f"expected sessions 2016-01-01..2026-12-22: {len(cal)} (early closes {int((cal.close == '13:00').sum())})")
    print(f"daily bars: {len(have_d)}  minute sessions: {len(have_m)}")
    print(f"missing from minute: {sorted(want - have_m)}")
    print(f"missing from daily:  {sorted(want - have_d)}")
    print(f"unexpected minute dates: {sorted(have_m - want)}")
    print(f"unexpected daily dates:  {sorted(have_d - want)}")
    print(f"sessions 2016-01-01..2023-02-17: {int((cal.date <= '2023-02-17').sum())}; after: {int((cal.date > '2023-02-17').sum())}")

    g = m.groupby("date").agg(bars=("time", "size"), first=("time", "min"), last=("time", "max"))
    g = g.join(cal.set_index("date"))
    short = g[g.bars < g.minutes]
    print(f"\nshort sessions (fewer bars than the session has minutes): {len(short)}")
    for d, r in short.iterrows():
        print(f"  {d} {int(r.bars)}/{int(r.minutes)} first={r['first']} last={r['last']}")
    opening = ["09:30", "09:31", "09:32", "09:33", "09:34", "09:35"]
    n_open = m[m.time.isin(opening)].groupby("date").size()
    bad = [d for d in g.index if n_open.get(d, 0) < 6]
    print(f"sessions missing any 09:30-09:35 bar: {bad}")

    # early-close cross-check: share of 09:30-15:59 volume printed at or after 13:00
    late = raw[raw.time >= "13:00"].groupby("date").volume.sum() / raw.groupby("date").volume.sum()
    listed = set(cal[cal.close == "13:00"].date)
    print(f"\nafter-13:00 volume share: listed early closes max {late[late.index.isin(listed)].max():.3f}; "
          f"full days min {late[~late.index.isin(listed)].min():.3f}")

    # feed sanity: consolidated volume and bar-start stamping
    print(f"median daily volume (daily bars): {daily.volume.median():,.0f}")
    ratio = m.groupby("date").volume.sum() / daily.set_index("date").volume
    print(f"minute RTH volume / daily volume: median {ratio.median():.3f}, min {ratio.min():.3f}")
    first = m[m.time == "09:30"].set_index("date").open
    diff = (first / daily.set_index("date").open - 1).abs().dropna() * 1e4
    print(f"09:30 bar open vs daily open: median {diff.median():.2f} bp, 99th {diff.quantile(.99):.2f} bp")


if __name__ == "__main__":
    main()
