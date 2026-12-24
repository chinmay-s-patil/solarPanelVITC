#!/bin/bash

LOGFILE=$1

if [ -z "$LOGFILE" ]; then
    echo "Usage: $0 <logfile>"
    exit 1
fi

source ~/python-envs/pyfoam-env/bin/activate

TMPLOG=/tmp/pyfoam_clean.log

rm -f $TMPLOG

grep -v "ExecutionTime" "$LOGFILE" > $TMPLOG

(
    tail -F "$LOGFILE" | \
    grep --line-buffered -v "ExecutionTime"
) >> $TMPLOG &

TAILPID=$!

trap "kill $TAILPID" EXIT

export GNUTERM=x11

pyFoamPlotWatcher.py $TMPLOG
