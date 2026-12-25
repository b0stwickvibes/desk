"""Second implementation in plain Python from PROTOCOL.md: events and net returns straight from the raw feed."""
import json
from datetime import date, timedelta
from pathlib import Path
P = json.loads((Path(__file__).parent / "protocol.json").read_text())
def load(pair, percent=False):
    s, a = ({b["begins_at"][:10]: b for b in x["bars"] if not b.get("interpolated") and b["volume"] > 0} for x in pair)
    px, cash, last = {}, {}, None
    for d in sorted(set(s) & set(a)):
        px[d] = float(s[d]["open_price"]), float(s[d]["close_price"]); adj = float(a[d]["close_price"])
        if last:
            paid = last[0] * (1 - (last[1] / last[0]) / (adj / px[d][1])) if percent else (last[0] - last[1]) - (px[d][1] - adj)
            if paid > .011: cash[d] = paid if paid <= .03 * last[0] else None
        last = px[d][1], adj
    return px, cash
def trades(raw, days, span):
    pos = {d: i for i, d in enumerate(days)}; SPY = load(raw["SPY"], True); out = []
    def gain(x, i, j):
        px, cash = x
        if i < 0 or j >= len(days) or days[i] not in px: return None
        if days[j] not in px: return -.10
        if any(v is None for d, v in cash.items() if days[i] < d <= days[j]): return None
        return (px[days[j]][1] - px[days[i]][0] + sum(v for d, v in cash.items() if days[i] < d <= days[j])) / px[days[i]][0]
    for sym in raw:
        if sym == "SPY": continue
        x = load(raw[sym]); px, cash = x; known = sorted(px); reg = []
        for d in sorted(cash):
            if cash[d] is not None: reg.append(d)
        prior = None
        for d in reg:
            t = date.fromisoformat(d); count = len([e for e in reg if t <= date.fromisoformat(e) <= t + timedelta(days=340)]); want = (t + timedelta(days=364)).isoformat()
            if count < 3 or count > 5 or want < span[0] or want > span[1]: continue
            later = [e for e in days if e >= want]
            if not later or (prior and (date.fromisoformat(later[0]) - date.fromisoformat(prior)).days < 30): continue
            prior = later[0]; k = pos[prior]; a, b = gain(x, k - 10, k - 1), gain(SPY, k - 10, k - 1)
            if a is not None and b is not None: out.append((sym, prior, a - b - .0012))
    return out
