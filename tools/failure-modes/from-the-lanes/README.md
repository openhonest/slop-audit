# The measurement lanes' own tools, kept because they would otherwise be lost

Four agents measured 300 repositories across nine languages on one server, and each built the tooling it needed in a home directory there: a queue, a slot cap, a classifier for why a row failed, a status line, a summary. None of it was ever part of this repository, and scratch space in a home directory is the first thing a cleanup empties.

They are kept here for two reasons. The classifiers encode which failures belong to the harness and which belong to the project, which is knowledge that took a day of measurement to get and exists nowhere else. And the queues encode the defects they were rewritten to survive, each of which cost real time on a shared machine:

- A pool driven by `xargs` dies entirely when one child is killed by a signal, and the lanes kill processes by PID all day to keep orphans off the box. One lane lost 74 minutes to that, invisible because the launcher sent the pool's output to `/dev/null`.
- A pool that counts its own running work by matching a command pattern stops counting the moment the command changes. One lane changed its runner to a full path, the count stayed at zero, the wait for a child to appear timed out, and the loop read its own timeout as permission: 41 measurements against a cap of two, and a load of 125 on a 24-core machine for three hours.
- A running shell reads its own script from disk as it goes, so editing a pool script while its loop waits moves the rest of the loop out from under it. Four added comment lines were enough once. That pool now copies itself to a temporary file and runs the copy.
- A log written with `>` is emptied the instant a new run starts, so starting a repository and killing it destroys whatever the previous attempt had recorded. All three Linux lanes shipped that, and two lost real verdicts to it.
- `bash -n` parses a generated script whose command line is nonsense and reports nothing wrong. Three repositories failed with `.py: command not found` and were filed as casualties of a load spike until somebody read the log. A generator now checks that its output contains the command it meant to emit.

The scripts are copies, not a build target, and they will go stale. They are dated by what they contain rather than by a stamp: read them as the state of the lanes on 2026-11-12, and read `../FAILURE-MODES.md` for the rules drawn out of them.
