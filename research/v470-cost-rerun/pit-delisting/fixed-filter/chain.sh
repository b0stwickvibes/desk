set -e
R=/private/tmp/claude-501/s/002369167423/scratchpad/v470run
P=/Users/devin/claude-os/projects/gap-go-v2/.venv/bin/python
mkdir -p $R/pit3/inputs
cp $R/pit2/prep2.py $R/pit2/b89.py $R/pit2/b92.py $R/pit2/engine.py $R/pit2/grid.py $R/pit2/gridA.py $R/pit3/
cd $R/var
$P mk.py
set -a; . /Users/devin/claude-os/projects/gap-go-v2/.env; set +a
$P fetch4.py > fetch4.log 2>&1
unset ALPACA_API_KEY ALPACA_SECRET_KEY
$P mkpit3.py > mkpit3.log 2>&1
$P port.py $R/var/liq_hist4.csv > port_out4.log 2>&1
cd $R/pit3
$P prep2.py > prep2.log 2>&1
$P b89.py > b89.log 2>&1
$P grid.py 200 base > grid_base.log 2>&1 &
a=$!
$P grid.py 200 stress > grid_stress.log 2>&1 &
b=$!
$P gridA.py 200 base > gridA_base.log 2>&1 &
c=$!
wait $a
wait $b
wait $c
echo ALLDONE
