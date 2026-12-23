R = "/private/tmp/claude-501/s/002369167423/scratchpad/v470run/"
bad = set(open(R + "pit3/excluded_symbols.txt").read().split())
p = R + "base3/inputs/liq_hist.csv"
rows = open(p).readlines()
keep = [r for r in rows if r.split(",", 1)[0] not in bad]
dropped = {r.split(",", 1)[0] for r in rows} & bad
open(p, "w").writelines(keep)
print("dropped from screened:", len(dropped), "| names left:", len({r.split(",", 1)[0] for r in keep}))
