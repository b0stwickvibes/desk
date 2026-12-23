set -e
P=/Users/devin/claude-os/projects/gap-go-v2/.venv/bin/python
R=/private/tmp/claude-501/s/002369167423/scratchpad/v470run
cd $R/var
$P matched.py $R/pit3 lag > matched_pit_lag.log 2>&1
$P matched.py $R/pit3 nolag > matched_pit_nolag.log 2>&1
$P matched.py $R/base3 lag > matched_fs_lag.log 2>&1
D=/Users/devin/claude-os/projects/desk/research/v470-cost-rerun/pit-delisting/lag-matched
mkdir -p $D
cp matched.py lagdiff.py runm.sh matched_pit_lag.log matched_pit_nolag.log matched_fs_lag.log out_pit3lag.log $D/
$P lagdiff.py | grep -v Warn > $D/lagdiff.log
echo ALLDONE
