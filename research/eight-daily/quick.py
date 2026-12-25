import sys, time, synth, rules as r
from multiprocessing import Pool
def market(days, raw): return r.Market(days, {n: r.series(*v, days, n) for n, v in raw.items()})
def one(a):
    seed, plant = a; M = market(*synth.make(seed, plant)); return plant, [r.judge(M, k, (r.P["start"][k], r.P["end_a"])) for k in ([plant] if plant else r.RULES)]
if __name__ == "__main__":
    n = int(sys.argv[1]); m = int(sys.argv[2])
    with Pool(4) as p: R = p.map(one, [(s, k) for k in r.RULES for s in range(n)] + [(1000 + s, None) for s in range(m)], 1)
    for k in r.RULES:
        x = [q[0] for pl, q in R if pl == k]; z = [w for pl, q in R if not pl for w in q if w["rule"] == k]
        print(f"{k} {(r.RULES[k].__doc__.split(':')[0]):28} planted: found {sum(w['verdict'] == 'PASS TO EXAM' for w in x)}/{n}, net {sum(w['net_pct'] for w in x) / n:5.2f}% t {sum(w['t'] for w in x) / n:4.1f} pl {sum(w['placebo_pct'] for w in x) / n:5.1f} | nothing planted: passed {sum(w['verdict'] == 'PASS TO EXAM' for w in z)}/{m}, t {sum(w['t'] for w in z) / m:4.1f}, events {z[0]['events']}")
