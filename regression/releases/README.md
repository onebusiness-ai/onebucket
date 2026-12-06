# Published regression reports

One report for each OneBucket release, produced by a complete run of the [regression suite](../README.md) against the image published for that release.

| Release | Report |
| --- | --- |
| 1.0.2 | [1.0.2.md](1.0.2.md) |
| 1.0.1 | [1.0.1.md](1.0.1.md) |

A report is produced with `./run.sh --image onebusinessai/onebucket:X.Y.Z --publish X.Y.Z` and committed with the release. It records the result of that run on the machine named in it; run the suite yourself to check a release in your own environment.
