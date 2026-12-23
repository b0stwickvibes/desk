import re
V = "/private/tmp/claude-501/s/002369167423/scratchpad/v470run/var/"
s = open(V + "fetch3.py").read()
new = r'bad=re.compile(r"\b(warrants?|rights?|units?|preferred|depositary|notes?|debentures?|ETF|ETN|funds?|first trust|portfolio|index|ishares|proshares|direxion|spdr|wisdomtree|invesco|vaneck|leveraged|bull|bear)\b|% ",re.I)'
s, n = re.subn(r'bad=re\.compile\(r".*?",re\.I\)', lambda m: new, s)
assert n == 1
s = s.replace("var/liq_hist3.csv", "var/liq_hist4.csv").replace("FETCH3DONE", "FETCH4DONE")
open(V + "fetch4.py", "w").write(s)
