"""Nothing in this directory is collected.

It holds work that has been superseded, kept as a record beside a README naming what replaced
each part. A superseded test imports a module that is no longer in the package, so collecting it
raises an ImportError during collection and stops the whole run rather than failing one test, and
this directory sits under `testpaths = ["tests"]`.

`collect_ignore_glob` is pytest's own answer to that. The two alternatives are worse: renaming
the files so the collector misses them hides what they are, and deleting them was ruled against
on 2026-11-14, when three lanes were told to move their classifiers aside rather than lose the
measurements written into them.
"""

collect_ignore_glob = ["*"]
