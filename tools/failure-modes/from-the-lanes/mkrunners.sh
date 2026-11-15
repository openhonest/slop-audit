#!/bin/bash
# Write sweep.sh and sweepfast.sh, which differ only in the runner, the budget and where
# they log. Generated rather than hand-edited, because the last two hand-made copies each
# drifted from the other.
set -eu
out="${1:?name the directory to write into}"

for pair in "sweep:runone.py:21600:logs:done.txt:the measurement" \
            "sweepfast:runfast.py:5400:fastlogs:donefast.txt:this repair"; do
  IFS=: read -r base runner budget dir donefile which <<<"$pair"
  cat > "$out/$base.sh" <<RUNNER
#!/bin/bash
# Run one repository through $runner and record its verdict. \$1 = owner/repo
set -u
export PATH="\$HOME/.local/bin:\$PATH"
name="\$1"
safe="\${name//\\//__}"
log="\$HOME/tslane/$dir/\$safe.log"
stamp="\$HOME/tslane/$dir/\$safe.instrument"
cd "\$HOME" || exit 1

# WHICH INSTRUMENT PRODUCED AN ANSWER, so a fixed harness does not inherit a wrong verdict.
#
# ASKED OF THE DRIVER, never computed here. run_panel.write_manifest hashes every analyzer
# module and the driver itself, and it is what stamps the panel's own results. This script
# computed its own for an hour and got a7afccef8bba906c where the driver said
# 17063914270cb896, because it hashed the file digests rather than the name-and-digest pairs
# the driver hashes. Two digests that disagree about what the instrument is are worse than
# none, because each of the three lanes using this would invalidate a different set of
# answers. See tslane/instrument.py.
instrument() {
  uv run python "\$HOME/tslane/instrument.py" 2>/dev/null
}

# TWO REASONS NOT TO START, both checked before anything is cloned.
#
# ALREADY RUNNING. A queue list is built from what is unmeasured, and a repository in flight
# is unmeasured, so a list built while two runs were going started one of them a second
# time: Fission-AI/OpenSpec ran twice at once on 2026-11-12, two clones of one repository
# competing for the same cores under a cap meant to stop exactly that.
if pgrep -af 'run(one|fast)\\.py TypeScript' 2>/dev/null \\
     | grep -E 'python[0-9.]*  *[^ ]*run(one|fast)' \\
     | grep -qE "(^| )\$name( |\\\$)"; then
  echo "\$name is already running; not starting a second copy" >&2
  exit 0
fi

verdict=""
[ -f "\$log" ] && verdict=\$(grep -o 'VERDICT: .*' "\$log" | tail -1 | sed 's/VERDICT: //')

# ALREADY ANSWERED. The log is opened for writing, so restarting a repository destroys the
# verdict it had produced: abhigyanpatwari/GitNexus finished, a resumed queue started it
# again, and its result was gone. Skipping an answered repository is also what makes the
# queue resumable, which is worth more than the duplicate it prevents.
#
# A STALE DIGEST IS NOT A REASON TO RUN ONE AGAIN. It was, for an hour, and that is a
# treadmill: the authoritative panel is one serial run of all 300 on a quiet host, so every
# row is re-measured there anyway and a row re-measured now goes stale at the next fix. The
# C# lane put all 33 of its rows back in its queue before the rule was written down. Adam's
# rule is the general form: it does not matter which version we test as long as we record
# it, and that covers our own analyzer as much as a repository's commit. So the digest is
# recorded beside every answer, below, and decides nothing.
#
# A LIMIT OF OURS IS STILL NOT AN ANSWER. runone.py prints WE STOPPED IT when one of our
# budgets ran out, which is a sentence about this harness and not about the repository, so
# such a row has produced no reading and the slots go to rows like it.
if [ -n "\$verdict" ] && [ "\$verdict" != "WE STOPPED IT" ]; then
  echo "\$name already answered '\$verdict' from $which pass; not re-measuring" >&2
  exit 0
fi

# WRITTEN ASIDE AND MOVED INTO PLACE, so an interrupted run cannot destroy the answer the
# last one produced. A shell redirection truncates the log the instant the run starts, and
# KeygraphHQ/shannon lost its recorded verdict twice on 2026-11-12 to a run that was started
# and then killed. The guard above stops a queue from overwriting an answer; it cannot stop
# a kill, and only an atomic write can. A move within one directory is atomic on this
# filesystem, so a reader sees either the old answer or the new one.
partial="\$log.partial"
timeout $budget uv run python $runner TypeScript "\$name" > "\$partial" 2>&1
status=\$?
# Only a run that produced a verdict replaces the answer. A run killed before it printed one
# leaves the previous log where it was, which is the whole point of writing aside.
if grep -q 'VERDICT: ' "\$partial"; then
  mv "\$partial" "\$log"
  instrument > "\$stamp"
else
  echo "\$name produced no verdict; the previous answer is left where it was" >&2
  mv "\$partial" "\$log.incomplete"
fi
echo "\$status \$name" >> "\$HOME/tslane/$donefile"
RUNNER
  bash -n "$out/$base.sh"
  # AND THE COMMAND LINE IS CHECKED, not only the syntax. `bash -n` parses a script whose
  # runner line has been mangled by this generator's own quoting and says nothing: an
  # intermediate version of this file shipped `.py` as a command, three repositories were
  # taken off the queue and produced no verdict, and the logs read "command not found" where
  # a reader was looking for a measurement. A generator whose output is never run is a
  # generator that can emit anything.
  expected="timeout $budget uv run python $runner TypeScript"
  if ! grep -qF "$expected" "$out/$base.sh"; then
    echo "REFUSING $out/$base.sh: its runner line is not '$expected'" >&2
    grep -n 'timeout .* uv run' "$out/$base.sh" >&2 || true
    exit 1
  fi
  chmod +x "$out/$base.sh"
  echo "wrote, parsed and checked the runner line of $out/$base.sh"
done
