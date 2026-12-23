set -e
R=/private/tmp/claude-501/s/002369167423/scratchpad/v470run
P=/Users/devin/claude-os/projects/gap-go-v2/.venv/bin/python
mkdir -p $R/base3/inputs
cp $R/base/prep2.py $R/base/b89.py $R/base/b92.py $R/base/engine.py $R/base/grid.py $R/base/gridA.py $R/base3/
$P $R/var/mkbase3.py
cd $R/base3
$P prep2.py > prep2.log 2>&1
$P b89.py > b89.log 2>&1
$P grid.py 200 base > grid.log 2>&1 &
a=$!
$P gridA.py 200 base > gridA.log 2>&1 &
c=$!
wait $a
wait $c
echo ALLDONE
