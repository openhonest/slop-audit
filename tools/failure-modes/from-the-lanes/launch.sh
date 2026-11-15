#!/bin/bash
# Start the next repositories in the TypeScript lane, two at a time, and never into a
# loaded box.
#
# THE CAP IS TWO AND IT IS NOT A TUNING KNOB. bigvps is a 24-core host carrying four
# language lanes at once, and it ran at load 137 to 177 through 2026-11-12. A starved suite
# fails on timing, so L1.20 counts the contention as the project's own flakiness and the
# next person chases a failure the host caused.
#
# Usage: ./launch.sh <list-file> [runner] [--wait]
#   list-file   repos_queue.txt, or any file of owner/repo lines
#   runner      sweep.sh for the panel's own 3600s suite timeout (the measurement),
#               sweepfast.sh for 600s with PANEL_SEEDS=1 (repair; its timeouts are its own)
#   --wait      hold until the lane has room rather than refusing, so a queue started in the
#               background drains by itself as earlier repositories finish
set -u
list="${1:?name a list file, such as repos_queue.txt}"
runner="sweep.sh"
wait_for_room="no"
for argument in "${@:2}"; do
  case "$argument" in
    --wait) wait_for_room="yes" ;;
    *) runner="$argument" ;;
  esac
done

# The ceiling depends on what the pass is for. A measurement pass holds at 48, because a
# starved suite fails on timing and L1.20 then records the host's load as the project's
# flakiness. A repair pass runs one seed, withholds the band for it, and keeps nothing, so a
# timing-sensitive failure there costs a wrong diagnosis and costs the data nothing.
ceiling=48
[ "$runner" = "sweepfast.sh" ] && ceiling=72

# One line per python interpreter actually driving a run, not one per process in the
# pipeline: a single repository is a timeout, a uv and a python, and counting processes
# reported ten repositories where two were running.
mine() { "$HOME/tslane/mine.sh"; }

while :; do
  running=$(mine)
  load=$(awk '{printf "%d", $1}' /proc/loadavg)
  if [ "${running:-0}" -lt 2 ] && [ "$load" -le "$ceiling" ]; then
    break
  fi
  if [ "$wait_for_room" = "no" ]; then
    [ "${running:-0}" -ge 2 ] \
      && echo "$running repositories from this lane are already running. The cap is two." \
      || echo "one-minute load average is $load, above $ceiling. Not starting."
    exit 1
  fi
  sleep 60
done

cd ~/tslane || exit 1
# pool.sh, not xargs, and its output is kept rather than discarded. xargs aborts the whole
# pool when one child dies by a signal, and sending its output to /dev/null threw away the
# one line that said so: this lane sat idle for 74 minutes on 2026-11-12 because killing one
# repository's pipeline by name reached the wrapper xargs had started. See pool.sh.
nohup setsid ./pool.sh "$list" "$runner" >> ~/tslane/pool.log 2>&1 </dev/null &
echo "started, two at a time, over $list with $runner; pool.log has every start"
