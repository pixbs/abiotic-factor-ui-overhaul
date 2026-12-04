#!/bin/sh
# Sends one command to the running game's dev console (mod/UIOverhaul/Scripts/dev/console.lua) and prints its answer.
#   tools/uio_cmd.sh reload | show | dump | lua <code>
DIR="$(cd "$(dirname "$0")/../mod/.dev" && pwd)"
ID=$(date +%s%N | cut -c1-16)
rm -f "$DIR/out.txt"
printf '%s %s' "$ID" "$*" > "$DIR/cmd.txt"
for i in $(seq 1 40); do
    sleep 0.25
    if [ -f "$DIR/out.txt" ] && grep -q "^$ID " "$DIR/out.txt"; then cut -d' ' -f2- "$DIR/out.txt"; echo; exit 0; fi
done
echo "no answer (is the game in a world and focused enough to tick?)"; exit 1
