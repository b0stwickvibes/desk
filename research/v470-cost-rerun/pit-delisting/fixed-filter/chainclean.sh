set -e
R=/private/tmp/claude-501/s/002369167423/scratchpad/v470run
P=/Users/devin/claude-os/projects/gap-go-v2/.venv/bin/python
$P $R/var/dropg.py
cd $R/base3
$P prep2.py > prep2.log 2>&1
$P b89.py > b89.log 2>&1
$P grid.py 200 base > grid.log 2>&1 &
a=$!
$P gridA.py 200 base > gridA.log 2>&1 &
c=$!
wait $a
wait $c
cd $R/var
$P variants.py $R/base3 fs > out_fs3.log 2>&1
echo ALLDONE
