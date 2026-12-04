#!/bin/sh
# Measures the running game's screen: one colour-probe pass per tree depth, each read off a lossless capture.
#   tools/uio_probe.sh [board]      -> mod/.dev/measured.json (screen pixels)
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
DEV="$HERE/../mod/.dev"
PY="${PYTHON:-/c/Users/hey/AppData/Local/Programs/Python/Python313/python.exe}"
rm -f "$DEV/measured.json"
capture() { powershell -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "$HERE/uio_capture.ps1")" "$(cygpath -w "$1")" > /dev/null; }
sh "$HERE/uio_cmd.sh" show $1 > /dev/null
sleep 0.7
capture "$DEV/baseline.bmp"
for depth in 0 1 2 3 4 5; do
    answer=$(sh "$HERE/uio_cmd.sh" probe $depth $1)
    case "$answer" in *" 0 nodes"*) break ;; esac
    sleep 0.7
    capture "$DEV/capture.bmp"
    "$PY" -I "$HERE/uio_measure.py" "$(cygpath -m "$DEV/capture.bmp")" "$(cygpath -m "$DEV/probe.json")" "$(cygpath -m "$DEV/measured.json")" "$(cygpath -m "$DEV/baseline.bmp")"
done
sh "$HERE/uio_cmd.sh" show $1 > /dev/null
