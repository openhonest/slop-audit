#!/bin/bash
# How many of this lane's measurements are running. The one owner of that count.
#
# THE PATTERN AND THE COMMAND MUST NOT BE ABLE TO DRIFT APART. The Java lane's pool held a
# cap of two by counting with a pattern that stopped matching the command it started, so the
# count never rose and the loop started 41 measurements at once for three hours on
# 2026-11-12, taking the box to load 125. The trigger was ordinary: its runner came to be
# invoked by absolute path. This lane's own pattern had the same hole, requiring
# `runone.py` to follow a space, which `/home/debian/runone.py` does not.
#
# So the match is on the runner's file name and the language ANYWHERE in the command line,
# and the line must be a python interpreter rather than a shell that merely mentions it: a
# pool wrapper, an ssh command or a grep naming the runner is not a measurement. Four
# callers read this - pool.sh, launch.sh, sweep.sh and sweepfast.sh - and a cap enforced
# from four copies of a regex is four chances to drift.
# The EXECUTABLE must be a python, read as the second field of pgrep's output, not the
# pattern appearing anywhere in the line. Matching anywhere counted an ssh command that
# merely quoted an interpreter path and reported four runs where two were going.
pgrep -af 'run(one|fast)\.py TypeScript' 2>/dev/null \
  | awk '{print $2}' | grep -cE 'python[0-9.]*$' || true
