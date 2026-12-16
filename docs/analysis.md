# Offline DOCSIS and RF analysis

A5.1 and A5.1R are complete. All 30 synthetic analysis tests and 291 collector
regression tests passed. After [Incident 001](incidents/2026-12-16.md), **A4.1 — codeword
counter analysis** takes priority over A5.2 — detailed DOCSIS event analysis.

Each script analyzes one uncompressed JSONL archive per invocation. It does not
discover compressed archives or combine daily and supplemental files.
Use an authorized offline copy and keep inputs and derived reports private.
No collector or gateway connection is required.

## Environment and tests

From the repository root, create a separate environment for analysis.

```bash
python3 -m venv .venv-analysis
.venv-analysis/bin/python -m pip install -r requirements-analysis.txt
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest discover -s tests_analysis -v
.venv/bin/python -m unittest discover -s tests -v
```

The analysis suite uses synthetic files and noninteractive plotting. The
validated packages are pandas 3.1.2, NumPy 2.5.5 and Matplotlib 3.11.2.
JupyterLab 4.7.0 is optional for exploration. It can be installed separately
with `.venv-analysis/bin/python -m pip install jupyterlab==4.7.0`.
Collector dependencies remain in `requirements.txt`.

## Producing reports

These examples use a synthetic input and separate directories for each report.

```bash
.venv-analysis/bin/python analysis/rf_statistics.py synthetic.jsonl --output-dir reports/run1/rf
.venv-analysis/bin/python analysis/rf_transitions.py synthetic.jsonl --output-dir reports/run1/transitions
.venv-analysis/bin/python analysis/docsis_events.py synthetic.jsonl --timezone America/Los_Angeles --output-dir reports/run1/events
```

Use a fresh output directory for every run. CSV and PNG filenames are fixed.
Reruns overwrite matching files and do not remove old outputs for skipped
reports. A failed run may leave partial output. Record the input identity,
reported byte boundary, timezone and code revision alongside retained results.

## What each run observes

The reader records the file identity and size once. Every pass reads only that
byte prefix, including the RF pass after event extraction. Appends are excluded
regardless of timestamp. A final fragment without LF is ignored even if it is
completed later. Malformed complete records fail with a line number. The reader
checks for replacement and shortening. It assumes append-only input and cannot
detect arbitrary in-place edits. Independent commands can see different
boundaries if the source grows between invocations.

Capture timestamps are converted from decimal epoch seconds to UTC at pandas
nanosecond resolution. Sub-nanosecond fractions round down. Values outside the
representable nanosecond range fail validation. First and last refer to file
order. Earliest and latest define the inclusive capture period, chronological
plot bounds and rate denominator. First-seen events, adjacent log comparisons,
uptime changes and upstream runs follow acquisition order even across a clock
regression. Equal timestamps remain distinct snapshots. For a zero span the
rate is unavailable. Very narrow time axes receive display padding only.
Hourly bars use UTC labels and include intervening hours with zero events.
When parsed events all fall outside the capture period, the hourly CSV retains
the UTC hour index without event columns and the hourly plot is skipped.

## Event interpretation

The modem log omits year and timezone. Use the device's local timezone
(default `America/Los_Angeles`). The resolver selects the nearest calendar
date from adjacent years relative to the device clock, checks each DST fold
by a UTC round trip, and allows up to 60 seconds of forward clock discrepancy.
A nonexistent spring-forward time or a date without a plausible candidate
increments `unresolved_timestamps` and contributes no inferred event.

During fall-back, the nearest plausible UTC candidate is provisional. The
first interpretation for each ambiguous local date, time and exact message
is reused throughout that file. The CSV marks `ambiguous_local_time` and
the summary counts affected log lines, including repeated observations.
The counter for each event retains the maximum number of identical entries
seen together. For example, counts of 2, 1, 0, 2 and 3 yield three occurrences.
Raw message text is used internally for matching and omitted from event CSVs.

A retained event cannot reliably be distinguished from an identical new event
in the second fold if the two never appear together. Reuse can therefore
undercount distinct events. Missing snapshots, long-lived logs, incorrect
device clocks or a wrong timezone can also make year and UTC inference
uncertain. These reports do not establish lossless event capture.

## RF interpretation and incident assumptions

An active channel is locked with positive frequency. Availability is the
number of distinct snapshots observing a channel type and frequency divided
by all complete snapshots, including those with no channels. The summary
separates `channel_rows` from `observations` and reports duplicate active
rows. Power and SNR statistics retain individual readings. Duplicate values
for one snapshot and frequency use the median in the upstream vector and SNR
heatmap. Unavailable measurements can leave blank panels or skipped plots.
Without a downstream reference population, completeness is unknown.

The transition script uses upstream SC-QAM frequencies 16.4, 22.8, 29.2 and
35.6 MHz and rounds power to two decimals. Incomplete vectors are unknown.
The two most frequent complete vectors are compared only at frequencies
with measured downstream power for both. A missing comparison does not
prevent subsequent reports. For downstream reference power, each snapshot
contributes one median valid power per active SC-QAM frequency. Only frequencies
with valid power in every snapshot qualify. The script lists those frequencies
and reports their equally weighted median for each snapshot. If none qualify,
it reports reference power as unavailable and leaves the CSV values blank.
Observed table completeness and OFDM presence
describe the captured data and cannot prove service availability.

The event script's December 16, 2026 UTC windows cover 05:50–06:35,
08:35–10:00 (477 MHz), 11:15–12:00 and 13:15–13:45. The vertical markers at
06:03:37, 06:15:05 and 11:35:36 UTC are also fixed incident annotations.
They are not automatically detected transitions. Review these assumptions
before applying the plots to other dates, channel plans or devices.
