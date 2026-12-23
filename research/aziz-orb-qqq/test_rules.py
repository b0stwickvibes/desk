"""Fill-rule checks on made-up bars. No market data. Plain asserts, run by run.sh."""
from backtest import build_day, simulate

FIRST = [("09:30", 100.0, 100.5, 99.5, 100.2), ("09:31", 100.2, 100.4, 100.0, 100.1),
         ("09:32", 100.1, 100.3, 100.0, 100.2), ("09:33", 100.2, 100.4, 100.1, 100.3),
         ("09:34", 100.3, 100.6, 100.2, 100.5)]


def bar(t: str, o: float, h: float, l: float, c: float) -> tuple[str, float, float, float, float]:
    return (t, o, h, l, c)


def main() -> None:
    # entry 100, risk 1: long stop 99 target 110; short stop 101 target 90
    both = [bar("09:35", 100, 111, 98, 100)]
    assert simulate(both, 100.0, 1.0, 1) == (99.0, "stop", "09:35"), "stop wins inside one bar"
    assert simulate(both, 100.0, 1.0, -1) == (101.0, "stop", "09:35")
    gap = [bar("09:35", 100, 100.2, 99.8, 100), bar("09:36", 97, 97.5, 96, 97)]
    assert simulate(gap, 100.0, 1.0, 1) == (97, "stop_gap", "09:36"), "gap through stop fills at open"
    up = [bar("09:35", 100, 100.2, 99.8, 100), bar("09:36", 112, 113, 111, 112)]
    assert simulate(up, 100.0, 1.0, 1) == (110.0, "target", "09:36"), "gap through target fills at target"
    touch = [bar("09:35", 100, 110.0, 99.5, 105), bar("15:59", 105, 106, 104, 105.5)]
    assert simulate(touch, 100.0, 1.0, 1) == (105.5, "eod", "15:59"), "a target touch is not a fill"
    assert simulate([bar("09:35", 100, 110.01, 99.5, 105)], 100.0, 1.0, 1)[:2] == (110.0, "target")
    assert simulate([bar("09:35", 100, 100.5, 99.0, 100)], 100.0, 1.0, 1)[:2] == (99.0, "stop"), "a stop touch fills"

    rest = [bar("09:35", 100.5, 100.8, 100.4, 100.6)]
    d = build_day("x", FIRST + rest)
    assert (d.status, d.side, d.entry, d.risk) == ("trade", 1, 100.5, 1.0), d
    assert build_day("x", FIRST[1:] + rest).status == "short_open"
    assert build_day("x", FIRST + [bar("09:36", 100.5, 100.8, 100.4, 100.6)]).status == "no_0935"
    assert build_day("x", FIRST + [bar("09:35", 99.5, 99.9, 99.0, 99.2)]).status == "r_le_0"
    flat = FIRST[:-1] + [bar("09:34", 100.3, 100.6, 99.9, 100.0)]
    assert build_day("x", flat + rest).status == "doji"
    print("fill-rule checks: ok")


if __name__ == "__main__":
    main()
