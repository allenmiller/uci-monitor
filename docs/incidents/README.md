# Incident records

Keep a shareable Markdown report in Git and the supporting evidence in a
private directory on the analysis host. The repository's `/data/` rule
excludes all evidence files. A clone contains the reports only.

Use the UTC date for the report and a UTC timestamp for each evidence set.
If several incidents occur on one day, give each its own heading and evidence
identifier in the daily report. Use a new identifier for a separate capture.
Never overwrite an existing evidence set.

```text
docs/incidents/2026-12-16.md
data/incidents/2026-12-16T2140Z/
├── input.jsonl
├── provenance.txt
├── SHA256SUMS
├── screenshots/
├── diagnostics/
├── rf/
├── transitions/
├── events/
├── rf.log
├── transitions.log
└── events.log
```

## Evidence handling

1. Create the private directories with owner-only access. Use a restrictive
   umask such as `077` when producing files. Git exclusions provide no access
   control or backup.
2. For an authorized investigation, preserve a fixed copy of the relevant
   complete JSONL records as `input.jsonl`. Keep the original archive intact.
   Record the source, selection criteria, UTC bounds, acquisition time, byte
   and record counts, and any incomplete tail in `provenance.txt`.
3. Store original screenshots and supporting diagnostics privately. Note
   their time zones, clock uncertainty and measurement intervals.
4. Run the [offline analyses](../analysis.md) against the same fixed input.
   Route each script's output and console log to its corresponding directory
   and log file. Record the Git revision, dependencies, commands, time zone
   and exit statuses in the provenance file. Preserve prior results on reruns.
5. Record the input SHA-256 at acquisition. After completing the investigation,
   verify that digest and write `SHA256SUMS` covering all evidence files except
   the manifest itself, using paths relative to the incident directory.
   Verify the manifest after copying the evidence to private backup storage.

## Report contents

Record the evidence identifier, observation window, symptoms, sources,
timeline, findings, uncertainties and follow-up actions. Distinguish measured
observations from hypotheses. Use UTC and label any local times explicitly.
Review the report for sensitive details before staging it. Keep raw logs,
device identifiers, credentials, screenshots and telemetry out of Git.
