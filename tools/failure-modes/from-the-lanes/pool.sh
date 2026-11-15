#!/bin/bash
# Work a list of repositories, two of this lane's at a time, and survive one of them being
# killed.
#
# XARGS ABORTS THE WHOLE POOL WHEN ONE CHILD DIES BY A SIGNAL. Proved on this host on
# 2026-11-12: a four-entry list whose second child SIGTERMs itself prints "xargs: terminated
# by signal 15", exits 125, and never reaches entries three and four. That is what stopped
# this lane for 74 minutes. I killed one repository's pipeline by matching its name, the
# match included the `sweepfast.sh` wrapper that xargs had started, and the pool went with
# it. launch.sh was sending the pool's output to /dev/null, so the one line that said so was
# discarded, and from outside a pool that aborted and a pool that finished its list look
# identical.
#
# A loop has no such rule: a child that is killed is one entry lost, and the next one starts.
# Every start is logged with a timestamp, to pool.log, because an idle lane has to be
# visible; status.sh reads that file to say how long it has been since anything began.
#
# Usage: ./pool.sh <list-file> <runner>   runner is sweep.sh or sweepfast.sh
set -u
list="${1:?name a list file}"
runner="${2:?name a runner, sweep.sh or sweepfast.sh}"
cd ~/tslane || exit 1
log="$HOME/tslane/pool.log"

# The cap is on THIS LANE, not on this pool, so it is read from the processes actually
# driving a run rather than from this shell's own children. A run of mine started by hand
# holds a slot too, which is the point.
mine() { "$HOME/tslane/mine.sh"; }

printf '%s pool started over %s with %s (%s entries)\n' \
  "$(date -u +%H:%M:%S)" "$list" "$runner" "$(wc -l < "$list")" >> "$log"

while read -r name; do
  [ -n "$name" ] || continue
  while [ "$(mine)" -ge 2 ]; do sleep 20; done
  before=$(mine)
  printf '%s starting %s\n' "$(date -u +%H:%M:%S)" "$name" >> "$log"
  # Not backgrounded into this shell's job table: the wrapper detaches so that killing a
  # repository's pipeline by name cannot reach this loop the way it reached xargs.
  setsid "./$runner" "$name" >> "$log" 2>&1 &
  child=$!
  # A STARTED CHILD IS NOT A COUNTABLE ONE FOR SEVERAL SECONDS, because the wrapper runs
  # `uv run python`, and uv resolves the project before any python appears. Reading the
  # count again straight away therefore saw the same number: this pool started four
  # repositories inside two seconds on 2026-11-12, under a cap of two. So each start waits
  # until it can be seen, or until the wrapper exits, which is what a guard refusal does
  # immediately and is why this cannot simply sleep.
  waited=$(date +%s)
  visible="no"
  while kill -0 "$child" 2>/dev/null; do
    [ "$(mine)" -gt "$before" ] && { visible="yes"; break; }
    if [ $(( $(date +%s) - waited )) -ge 120 ]; then
      # A TIMEOUT IS NOT PERMISSION TO START THE NEXT ONE. This is how the Java lane's pool
      # came to run 41 measurements at once for three hours on 2026-11-12, taking the box to
      # load 125: its pattern stopped matching the command it started, the count never rose,
      # and the loop read its own timeout as a go-ahead. A pool that cannot see its own work
      # cannot hold a cap, so it stops and says so rather than carrying on blind.
      printf '%s HALTED: started %s and could not see it after 120s. The cap cannot be held '\
'while the count is blind, so nothing more will start. Check mine.sh against what the '\
'runner actually starts.\n' "$(date -u +%H:%M:%S)" "$name" >> "$log"
      exit 1
    fi
    sleep 2
  done
  # A wrapper that exited without ever being visible is a guard refusal, which is ordinary.
  [ "$visible" = "yes" ] || printf '%s %s did not start a measurement (refused by a guard)\n' \
    "$(date -u +%H:%M:%S)" "$name" >> "$log"
done < "$list"

# Wait for the last ones, by the same count the cap uses rather than by `wait`, since the
# children are detached.
while [ "$(mine)" -gt 0 ]; do sleep 20; done
printf '%s pool finished %s\n' "$(date -u +%H:%M:%S)" "$list" >> "$log"
