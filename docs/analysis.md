# Offline DOCSIS and RF analysis

[A4.1 downstream codeword counters](#incident-001-operational-validation) and
[A5.2.1 structured event parsing](#a521-structured-event-export) are complete
and operationally validated against the frozen Incident 001 dataset.
**A5.2.2 — structured event statistics and channel-aware analysis** is
complete and operationally validated. **A5.2.3 — DOCSIS event log refresh
cadence, saturation and possible event loss** is complete and operationally validated.
The [A5.2.4 feasibility assessment](findings/2026-12-16-docsis-event-sequences.md)
is complete. It adds no production command.

The [multi-archive command](#multi-archive-health-report) analyzes an
explicit batch. The single-file commands still take one uncompressed JSONL.
The separate [archive preparation library](#explicit-archive-preparation)
verifies selected daily inputs for [logical observation replay](#logical-observation-replay).
Use an authorized offline copy and keep inputs and derived reports private.
No collector or gateway connection is required.

The [analysis readiness review and implementation plan](analysis-roadmap.md)
records the acceptance boundaries for both health reports and the
remaining analytical work.

## Implemented capabilities

This inventory includes the accepted frozen-window and multi-archive reports.

| Capability | Implemented behavior and evidence boundary |
|---|---|
| Archive quality and coverage | `archive_reader.py` bounds replay by file identity and byte length, ignores an unterminated tail, rejects malformed complete records, and reports file-order and chronological bounds. It assumes append-only input and has no cross-file continuity audit. |
| Explicit archive preparation | `archive_replay.py` reconciles selected base representations and freezes each logical source for repeated traversal. |
| Logical observation replay | `observation_replay.py` reconciles identified records, preserves source positions and qualifies ordering and adjacent comparisons. |
| [Multi-archive report](#multi-archive-health-report) | `batch_report.py` publishes private summaries, figures and a completion manifest. Increment 2.2C.3 is accepted with qualifications. |
| [Batch computation](#batch-computation) | `batch_health.py` returns private observation statistics and globally qualified measurements in memory. Increment 2.2C.1 is accepted with qualifications. |
| [Source-local computation](#source-local-computation) | Increment 2.2C.2 is accepted with qualifications. It provides optional interval results per logical source and counts comparison overlap. |
| RF and channel statistics | `rf_statistics.py` extracts SC-QAM and OFDM/OFDMA observations, reports active-channel counts, duplicate rows, per-frequency availability, power and SNR statistics, and produces CSV and plots. Availability measures observations from the archive. |
| Channel transitions | `rf_transitions.py` groups complete, rounded upstream power vectors into acquisition-order runs, treats missing vectors as unknown, breaks runs on gaps or nonpositive intervals, and compares downstream regimes where measurements overlap. Transition windows bound observations. |
| Codeword counters | `codeword_errors.py` reports eligible adjacent downstream SC-QAM deltas, rates, fractions and coverage, with per-frequency, interval and window summaries. Invalid or missing endpoints, reassignment, uptime decrease, counter decrease and excessive gaps are excluded. |
| DOCSIS events | `docsis_events.py` reconstructs timestamps with timezone and DST qualifications, classifies and parses structured fields, deduplicates by maximum within-snapshot multiplicity across one file, and exports event records, severity and channel-aware statistics, hourly counts and timelines. Persistent cross-archive deduplication and a database are absent. |
| Log coverage and saturation | `docsis_log_coverage.py` reports missing and empty logs, adjacent multiset overlap and changes, observation-delay distributions and possible saturation. Export limits are assumptions, and neither exact loss nor internal buffer capacity is established. |
| Frozen-window connection health | `health_report.py` composes RF, codeword, event and log-coverage results over one fixed input prefix. The command publishes Markdown, JSON and two figures under an explicit completion disposition. |
| Correlation and export | Existing DOCSIS/RF plots use the same archive and include incident-specific overlays. The failure/recovery sequence study and comparison with gateway alerts were offline investigations. The repository has no CEF receiver, parser or automated gateway correlation. Existing outputs include console statistics, CSV, PNG, Markdown and JSON. There is no application metrics endpoint, Prometheus exporter, live dashboard or alert-delivery pipeline. |

Synthetic coverage lives in `tests_analysis/`. Historical frozen-archive
validation covers the structured event, codeword and log-coverage tools
described below. Standalone NUT and Home Assistant telemetry are separate
infrastructure behavior.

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

## Explicit archive preparation

Increment 2.2A provides a Python context manager for explicitly selected,
immutable offline copies. The example assumes synthetic files in a trusted
private directory. The caller supplies the paths. No directory is scanned
for additional inputs.

```python
from datetime import date
from pathlib import Path
from analysis.archive_replay import prepare_archives

root = Path("private-synthetic")
paths = [root / "inform-2025-01-01.jsonl.gz",
         root / "inform-2025-01-01.late.jsonl",
         root / "inform-2025-01-02.jsonl"]
with prepare_archives(paths, expected_range=(date(2025, 1, 1), date(2025, 1, 2)),
                      temp_dir=root) as snapshot:
    inventory = snapshot.manifest()
    for archive in snapshot.archives:
        count = sum(1 for _ in snapshot.records(archive))
        assert count == archive.record_count
```

Treat the results as provisional until the context exits successfully.
Keep the inventory and all source material private. The library writes no
report or persistent manifest.

### Selection and integrity

Select at most one singly linked regular file per UTC day and filename
form. Duplicate paths, symlinks, scratch and recovery names, noncanonical
dates and multiple copies of the same form fail selection. An empty
selection also fails.

| Selected form for `inform-YYYY-MM-DD` | Handling |
|---|---|
| `.jsonl` alone | Use the original as the base. |
| `.jsonl.gz` alone | Verify gzip decoding and trailers through EOF. Equivalence to an original remains unknown. |
| Both base forms | Require equal decompressed length and SHA-256 against the original. Read the gzip as one logical base. A conflict fails preparation. |
| `.late.jsonl` | Require the corresponding gzip in the selection. Keep the supplement as a separate logical source. Omission of the gzip establishes only an incomplete selection. |

An optional inclusive pair of UTC dates must enclose every selected day.
Otherwise the inventory spans the first through last selected dates.
`range_supplied` distinguishes those cases. Dates in `unselected_dates`
have no selected input. Their presence on disk and collection coverage
remain unknown. An empty logical archive has zero records and still
appears in the inventory.

Each LF-terminated record must be UTF-8 JSON with unique keys, a usable
decimal epoch capture timestamp on the named UTC day and an object-valued
document. A supplied header must be an object. Missing modem and session
identities remain unknown. An unterminated plain suffix contributes to
byte counts and hashes but is excluded from traversal, even if it parses.
Published gzip content with such a suffix fails. No input is repaired.

### Identity and traversal

`manifest()` records each physical file's canonical name, filesystem
identity, timestamps, byte count and SHA-256. Each logical source records
its selected representation, decompressed size and SHA-256, record and
ignored-byte counts, `gzip_verified` and `original_equivalence_verified`.
The latter is true only for a verified pair. The versioned `batch_id`
hashes the ordered UTC days, roles, decompressed lengths and digests.
It is stable across copies, gzip encodings, input argument permutations
and inventory range changes. A changed suffix or added supplement changes
the identity.

Inventory order is UTC day, then base before supplement. Within one
archive, `records(archive)` yields the one-based line number, zero-based
decompressed byte offset and original bytes including LF. Traversal can
be repeated inside the context. Use `archive_reader.parse_record` with
`strict=True` to retrieve the capture time and complete envelope.
Inventory order establishes no cross-file acquisition order. Archive
preparation preserves repeated observations for a separate reconciliation
step.

### Snapshot and temporary storage

Increment 2.2A was [accepted with qualifications](analysis-roadmap.md#archive-preparation-acceptance)
for controlled offline inputs. The gzip reader accepts valid concatenated
members as one decompressed stream and permits trailing zero padding.
Padding contributes to the physical digest only. Concatenated members
have synthetic coverage. The padding behavior was confirmed by source
review.

Preparation records all selected file identities and sizes before copying,
bounds reads to those sizes and checks path and descriptor metadata.
`verify()` checks the spool and rehashes every selected file, including
any retained original. It runs before the caller receives the snapshot
and again on normal context exit. Detected appends, replacements, removals,
truncations or edits invalidate the run. Final verification is sequential.
An earlier file can change while a later one is being checked. Inputs are
individually frozen without a writer lock or atomic cross-file snapshot.
Use trusted parent directories.

Finish all traversal inside the replay context. Single-threaded callers
can interleave iterators. Concurrent threaded traversal is unsupported.
Starting traversal after closure raises `ReplayError`. Resuming a suspended
iterator after closure can raise the underlying file's `ValueError` on
its next read.

Allow temporary space for one decompressed copy of each logical source,
including tails. Preparation reads a whole decompressed line or trailing
fragment into memory. There is no enforced record size or temporary
storage limit, so a large line can exhaust memory and highly compressed
input can exhaust disk space. Repeated traversal avoids further decompression.
The seekable `TemporaryFile` requests owner-only access and uses an unnamed
or immediately unlinked file on Linux and macOS. Supply a trusted private
`temp_dir` or ensure the system temporary location is appropriate.
Normal exit and handled failures close the spool. Abrupt termination
can bypass final verification and application cleanup. The OS normally
reclaims unlinked storage when the last descriptor closes. Secure erasure
and cleanup after a system crash are not guaranteed.

## Logical observation replay

Increment 2.2B was [accepted with qualifications](analysis-roadmap.md#observation-replay-acceptance)
for offline observation replay. Using the synthetic paths and private
directory from [archive preparation](#explicit-archive-preparation),
build one reconciled plan inside the replay context and reuse it for
every pass.

```python
from analysis.observation_replay import reconcile

with prepare_archives(paths, temp_dir=root) as snapshot:
    replay = reconcile(snapshot)
    inventory = replay.manifest()
    assert sum(1 for item in replay) == inventory["observations"]["logical_records"]
    display_indexes = replay.presentation_order()
```

Each traversal yields the same compact descriptors. Within the context,
`item.raw` reads and verifies the original line from the shared spool and
`item.envelope` decodes a fresh complete record. The original timestamp
remains available alongside `item.stamp`, the existing UTC timestamp
floored to nanoseconds. Each entry in `item.positions` gives a zero-based
index into `snapshot.archives`, a one-based line, a zero-based decompressed
offset and a byte length including LF. Keep descriptors, inventories and
record contents private. Finish iteration and record access before exit.

### Observation identity

- A batch admits at most one known modem. The decoder supplies a
  colon-separated hexadecimal address in `header.mac`. Compare it in lower
  case. Missing addresses stay unknown, including within a known session.
  Malformed supplied addresses and conflicting known addresses fail replay.
- The [live collector](telemetry-notes.md#live-capture-identity) assigns a
  canonical lowercase UUIDv4 to each invocation and another to each
  pipeline. A session sequence is a positive integer in acceptance order.
  Reject invalid supplied fields and conflicting collector IDs for a
  session. Frame and stream numbers can recur. Neither capture time nor
  payload equality establishes identity.
- `identified`, `partial` and `legacy` describe all three, some or none of
  the collector, session and sequence fields. Device evidence is separate.
  With a known modem, a session and a sequence suffice for reconciliation
  even if the collector ID is absent. Require byte equality including line
  endings for a repeated key. Emit one observation with all positions or
  fail on conflicting bytes.
- Retain every record without that key. Flag matching whole-line SHA-256
  digests among these records as `possible_duplicate`. Session sequence
  evidence can still order records with missing modem identity. It cannot
  supply that identity or authorize comparisons across those records.

### Ordering and continuity

Physical order supplies an edge between consecutive distinct observations
in each source. Exact copies with a reliable key share a node, so every
contributing source constrains its position. Consecutive copies need no self-edge.
An intervening distinct record between copies in one source creates a
cycle and fails reconciliation. Within a session, each observed sequence
group precedes the next higher group, including across midnight and
supplements. Equal sequences alone supply no ordering edge.

A topological sort selects the earliest available first source position
in canonical inventory order. Contradictory constraints fail the batch.
The sort records when a different observation could have been selected.
Repeating the walk backwards in reverse replay order detects observations
that could have appeared earlier. Either condition marks a variable
position as `order_ambiguous`. A fixed prefix or suffix can still support
comparisons around an ambiguous region. Two consecutive replay observations
with fixed positions are adjacent in that direction in every valid order.
Knowing which observation came first can still leave room for another
observation between them.

These guarantees extend only to the modeled physical source and session
constraints. Independent sources can interleave even between consecutive
records in one file. This can eliminate all eligible pairs across a batch,
even when the sources cover disjoint capture times. Missing modem identity
can suppress every legacy comparison within a single source. The
[historical assessment](analysis-roadmap.md#historical-comparison-coverage-assessment)
confirmed that ordering ambiguity alone can eliminate batch eligibility
even when device identity is known throughout.

Replay order is deterministic. For chronological display,
`presentation_order()` returns replay indexes sorted by capture UTC,
preserving replay order on ties. Always evaluate continuity against the
immediately preceding **replay** observation. Never skip an intervening
observation to find a usable baseline.

The first observation has `continuity="initial"`. A `session` pair has
consecutive sequences in one session. A `legacy_local` pair preserves
the within-source legacy convention. Both require known device identity,
fixed positions, positive elapsed time and no intervening unselected day.
Apply these dispositions before measurement eligibility checks. Consecutive
sequences alone cannot establish uninterrupted capture. Uptime,
comparison gap limits, counter validity and log coverage still need
separate evaluation. A `suppressed` pair records all applicable reasons.

| Reason | Meaning |
|---|---|
| `order_ambiguous` | At least one endpoint can move in another valid order. |
| `device_unknown` | At least one modem identity is unavailable. |
| `unselected_day` | An intermediate UTC date is outside the selected inputs. This says nothing about archive existence or service availability. |
| `equal_timestamp`, `clock_regression` | Capture time is unchanged or decreases. |
| `collector_change`, `session_change` | Supplied invocation or pipeline identities differ. |
| `legacy_cross_source` | Two legacy observations come from different logical sources. |
| `incomplete_identity` | A nonlegacy or mixed pair lacks a session or sequence at either endpoint. |
| `sequence_gap`, `sequence_tie` | A session sequence jumps or repeats among retained observations. |

Here `legacy_local` still requires fixed **batch** positions. The
[approved source-local design](analysis-integration.md#source-local-policy)
requires separate evaluation of neighbors within each logical source.
The [local policy](#source-local-computation) preserves every batch suppression.

### Replay provenance and cost

The private manifest retains the archive `batch_id`. Pair it with
`observations.policy_version` to identify the replay policy for that
content. Physical complete records include both verified representations
when selected. Subtract redundant representation records to obtain the
prepared population, then subtract extra keyed copies to obtain the
logical population. All remaining counts use logical observations.
Session and collector size arrays follow first appearance, with missing
fields counted separately. Only a nonempty batch with every device known
has `device_fully_identified` set. Duplicate groups include all prepared
source positions. Ambiguity, possible duplicates and discontinuities
use zero-based replay indexes. Continuity counts exclude the initial
observation and sum to the number of adjacent pairs.

For N prepared records the graph uses linear space and ordering takes
O(N log N) time. Tied sequence groups share an intermediate vertex when
needed to avoid all-pairs edges. Scanning and byte comparisons also depend
on input volume. Replay keeps metadata and spool references in memory
without retaining decoded documents. The [spool qualifications](#snapshot-and-temporary-storage)
still apply. Under the [multi-archive report requirements](analysis-roadmap.md#multi-archive-report-requirements),
publication of `complete` must wait for successful replay-context exit,
including final source and spool integrity verification and spool cleanup.
The [report command](#multi-archive-health-report) consumes the ordinary
library result and continues to report DOCSIS sightings, including repeats.
The private `analyze_batch_with_occurrences` entry point, [accepted with
qualifications in 3C.2](analysis-occurrences.md#increment-3c2-verified-replay-integration),
also computes occurrence and temporal evidence within the same replay.

### Batch computation

**Increment 2.2C.1 is [accepted with qualifications](analysis-integration.md#batch-computation-checkpoint).**
The [analyze_batch](../analysis/batch_health.py) library computes batch
observations and global intervals. Single-file numerical helpers retain
their existing behavior. The example assumes independent evidence that
the synthetic downstream plan has exactly two slots across both days.

```python
from analysis.batch_health import analyze_batch

result = analyze_batch(
    ["inform-2025-01-01.jsonl.gz", "inform-2025-01-02.jsonl"],
    zone="UTC", max_gap=60, capacity=20, verified_slots={"DS-SCQAM": [1, 2]},
)
reference = result["observations"]["rf"]["reference"]
slots = result["global_intervals"]["codewords"]["slots"]
```

Use explicit offline paths. The optional `expected_range` and `temp_dir`
go to [archive preparation](#explicit-archive-preparation). The defaults
are `America/Los_Angeles` for modem event times, 60 seconds for codeword
and log comparisons, and 20 lines for assumed log capacity. Keep the
in-memory result private. It contains typed values including Decimal
numbers, UTC timestamps and tuple keys. It has no published file schema.

One preparation and one reconciliation supply every pass. Inside the
context, `BatchView` repeatedly yields points and their replay observations.
A point key combines batch ID, policy version and zero-based replay index.
Source indexes resolve through the logical archives in `provenance`.
The result retains positions and memberships, inventory and identity counts,
revision, analysis worktree state and parameters. It excludes raw documents
and log text. Return requires final source and spool verification and
successful cleanup. A failed exit raises an error.

**Inventory evidence.** The documented [zero-frequency placeholders](telemetry-notes.md#transient-incomplete-downstream-channel-statistics)
can even report `Locked`. The input format provides no reliable completeness
flag. [Channel inspection](../analysis/batch_channels.py) therefore requires
a caller-verified, batch-wide set of slot IDs per channel type to establish
absence. Every expected slot must occur exactly once with no extra rows,
a unique positive frequency and an explicit `Locked` or `Unlocked` state.
Power, reported SNR and counters do not determine inventory completeness.
Do not infer a plan from observed row counts or slot ranges.

`verified_slots` maps each supplied type (`DS-SCQAM`, `US-SCQAM`,
`DS-OFDM` or `US-OFDMA`) to a nonempty collection of distinct nonnegative
integer identifiers. The caller must establish that each set covers the
entire expected inventory for the relevant device and channel type, that
each slot represents one channel assignment, and that this interpretation
and inventory apply throughout the batch. Frequencies may change within
that set. Omit the type when the inventory changes or the evidence is
insufficient. An explicit comparison reference remains available.

Matching the supplied set checks the table structure only. A stale or
incorrect assertion can make a truncated table appear complete and turn
an unknown omission into a false confirmed absence. The result retains
the normalized sets in `parameters.verified_slots` and the selection method,
contributors and exclusions in `observations.rf.reference`. The caller
remains responsible for the supporting evidence.

- Missing or null tables are missing. Malformed structures are invalid.
  Empty lists, placeholders and uncertain inventories cannot prove absence.
  Without a verified plan, even plausible tables remain incomplete.
  Retain usable rows for measurement. No positive frequency to inspect
  blocks counter validation for the entire endpoint.
- Derive the downstream SC-QAM reference once by intersecting locked
  frequencies across complete inventories. Record contributing indexes
  and excluded table counts. No complete table, an empty active set and
  disjoint active sets have distinct empty reasons. A nonempty `reference`
  of distinct positive finite MHz values overrides derivation. It cannot
  establish membership, repair measurements or alter single-file selection.
- Locked rows contribute RF readings in dBmV and reported SNR in dB.
  Count distinct observations, rows, duplicates and valid values separately.
  Sample presence divides observations reporting a locked frequency by
  all observations. Measured availability divides known active states by
  known active, inactive and confirmed absent states. Duplicate frequencies,
  conflicting slot claims (including placeholders), invalid slots and
  uncertain lock states leave affected membership unknown. Other unique
  assignments remain usable. Boolean power and SNR fields contribute no
  measurement. Numeric zero and negative reported SNR retain their values.
  Neither measure establishes uptime or physical SNR.

**Interval interpretation.** `observations.capture` separates replay
endpoints, UTC extrema and presentation indexes. `global_intervals.pairs`
retains all original boundaries with signed seconds and continuity reasons.
Only `session` and `legacy_local` reach [product validation](../analysis/batch_intervals.py).
No exclusion creates a new neighbor. Long separations use eligible pairs
before applying the comparison limit. Transitions preserve the independent
60-second inclusive limit. Runs track state and assignment, including the
rounded four-frequency upstream power vector. Vector membership uses exact
normalized decimal MHz values (16.4, 22.8, 29.2 and 35.6) before conversion
to the existing pivot labels. Missing power breaks a vector run. Run spans
measure only observed endpoints.

After continuity and pair-level checks, batch counter diagnostics prioritize
structural defects at either active endpoint (previous first), including
duplicate frequencies, ambiguous slots and invalid slots. Direct evidence
of reassignment or a placeholder at the other endpoint's slot also precedes
membership checks. Uncertain membership then yields `unknown_membership`.
Confirmed inactive or absent channels remain excluded. Only two known
active assignments at the same slot reach numerical comparison. An
uncertain endpoint cannot establish a counter decrease.

**SQ-01 · Deferred diagnostic issue.** If an unlocked row and a
zero-frequency placeholder claim the same slot, reversing their order
can change the rejection label between `unknown_membership` and
`zero_or_invalid_frequency`. Both exclude the comparison and leave
numerical totals unchanged.

The [four slot counts](analysis-integration.md#codeword-measurement-accounting)
separate potential, eligible, checked and valid comparisons. Complete
totals and the first largest uncorrectable increment exclude partial
pairs. Per-frequency totals retain valid partial contributions. Rates use
valid elapsed seconds and fractions use summed received increments.
Undefined ratios and unavailable totals or peaks are `None`. A measured
zero remains zero. Error fractions do not measure packet loss.

`observations.docsis` retains one sighting per nonblank line, including
repeats. Each has a capture UTC and a separate reconstructed event UTC
when available. Ambiguous folds are provisional within each observation.
Unparsed, unresolved and out-of-span sightings remain visible. Capacity
fractions use populated and empty logs. Qualified multiset comparisons
reset change timing at breaks. A zero-overlap replacement of populated
logs reaching assumed capacity flags possible saturation. Neither actual
loss nor distinct occurrences, first-seen times or event rates follow.

Memory grows with observations, readings, sightings and interval results.
Channel runs can scale with observations times distinct frequencies.
Decoded inputs also require [temporary storage](#snapshot-and-temporary-storage).
Production resource bounds remain unestablished. The [historical assessment](analysis-integration.md#historical-acceptance-gate)
validated global suppression. Successful global counter comparisons
remain unverified on historical inputs.

### Source-local computation

**Increment 2.2C.2 is [accepted with qualifications](analysis-integration.md#source-local-computation-checkpoint).**
Pass `source_local=True`
to [analyze_batch](../analysis/batch_health.py) to request every logical
source in the same call. The default skips projection and omits both
`source_intervals` and `pair_overlap`. The option requires a Boolean.

```python
result = analyze_batch(paths, zone="UTC", reference=[387], source_local=True)
overlap = result["pair_overlap"]
for source, local in result["source_intervals"].items():
    coverage = local["codewords"]["complete"]["coverage"]
    peak = local["codewords"]["complete"]["largest_uncorrectable_burst"]
```

Here `paths` is the explicit batch selection and 387 MHz is an example
fixed reference. Each [SourceKey](../analysis/source_projection.py)
contains the UTC day, role, decoded byte length and SHA-256 digest.
Use `source_index` for private inventory lookup. Verified twins share
one key. A supplement has its own key. Each projection retains the
original batch points and directed pairs, including empty pair sequences.

| Population | Counting rule |
|---|---|
| Selected physical records | `result["provenance"]["observations"]["physical_records"]` counts complete records in every selected representation, including both verified twins. |
| Prepared records per logical source | Local `records` counts prepared records in that source before consecutive reliable-copy contraction. A verified plain/gzip pair contributes one prepared stream. |
| Projected observations per logical source | Local `observations` equals `records - collapsed_copies`. Repeated unkeyed observations remain distinct. |

For example, selecting two equivalent representations with two distinct
records each gives four physical records, two prepared records and two
projected observations. A shared anchor can occur in multiple projections.
Use the reconciled batch count for the number of distinct logical observations.

Local policy version 1 admits only `source_session` and `source_legacy`.
Each pair retains its reasons, both endpoints' positions and global
ambiguity. The [endpoint rules](analysis-integration.md#source-local-policy)
apply in physical order. A real observation forced between the two
endpoints suppresses the pair with `forced_interior`. The `interior` field
distinguishes `forced`, `possible` and `none` under the modeled graph.
Possible interleaving alone permits local measurement. Even `none`
cannot establish uninterrupted capture.

`shared_source` counts candidates whose endpoints have any source in
common, including suppressed pairs. It equals the candidate count within
each local domain, even if no second source contains the pair.
`local_sources` lists all chains where those directed endpoints are
immediate neighbors, including the current chain.
`global_candidate` gives the exact global neighbor pair
or `None`. For continuity-eligible pairs, `pair_overlap` counts local
memberships and distinct local keys separately. The latter equal
`shared + local_only`, while `global_eligible` equals `shared + global_only`.
`eligible_in_multiple_sources` counts distinct keys repeated across local
chains. These counts describe comparison opportunities before product
validation. They cannot quantify additional time, errors or log events.

Each source uses the same batch reference, observations and log snapshots.
Read separations, transitions, run spans, complete and partial counter
results and rolling-log comparisons independently for that source. Never
add local measurements across sources or to the global values. Any
missing source, alignment error or failed computation prevents return.
See the [synthetic evidence and limits](analysis-integration.md#source-local-computation-checkpoint).

## Multi-archive health report

**Increment 2.2C.3 · [Accepted with qualifications](analysis-integration.md#report-integration-checkpoint).**
The [command](../analysis/batch_report.py)
uses one reconciled plan and keeps [four analytical domains](analysis-integration.md#four-analytical-domains)
separate. This closes Increment 2.2. In the authorized historical window,
source-local reporting exposed useful interval measurements even though
ordering ambiguity suppressed every global comparison. Each local total
describes only its own projection. Keep it separate from all other totals.

```text
.venv-analysis/bin/python -m analysis.batch_report ARCHIVE [ARCHIVE ...]
    --output-dir NEW_DIRECTORY [--temp-dir PRIVATE_DIRECTORY]
    [--expected-range FIRST LAST] [--timezone ZONE]
    [--max-gap-seconds SECONDS] [--capacity LINES]
    [--reference-frequencies MHz[,MHz...]] [--slot-inventory FILE]
    [--source-local] [--occurrences] [--daily]
```

Supply [canonical inputs](#explicit-archive-preparation) individually.
No files are discovered. FIRST and LAST are inclusive UTC dates in
`YYYY-MM-DD` form. Without them the inventory spans the selected days.
Unselected dates are unobserved. Use an existing trusted private parent
for the new output directory and a private location for the temporary
spool. The default uses the system temporary directory. The event zone
defaults to `America/Los_Angeles`, the comparison limit to 60 seconds and
the assumed log capacity to 20 lines. The transition limit stays at 60 s.

### Reproducible synthetic example

From the repository root with the [analysis environment](#environment-and-tests)
installed, generate one gzip base, one supplement and their slot evidence.

```bash
work=$(mktemp -d)
export MPLBACKEND=Agg
.venv-analysis/bin/python -m tests_analysis.measure_batch_report --example-dir "$work/inputs"
.venv-analysis/bin/python -m analysis.batch_report \
  "$work/inputs/inform-2025-01-01.jsonl.gz" \
  "$work/inputs/inform-2025-01-01.late.jsonl" \
  --output-dir "$work/report" --temp-dir "$work" \
  --expected-range 2025-01-01 2025-01-01 --timezone UTC \
  --max-gap-seconds 60 --capacity 3 \
  --slot-inventory "$work/inputs/slots.json" --source-local
printf '%s\n' "$work/report"
```

The [synthetic example](analysis-integration.md#report-integration-checkpoint)
has 48 logical observations and 43 complete global comparisons. To exercise
global-only reporting, repeat the report command with a fresh output path,
omit `--source-local` and optionally supply `--reference-frequencies 387,393`.

### Verified slot evidence

The optional UTF-8 JSON file maps each verified channel type to an
inventory and a caller attestation. For example, the synthetic input uses

```json
{
  "DS-SCQAM": {
    "slots": [1, 2],
    "evidence_source": "synthetic-example",
    "applies_to_selected_device": true,
    "utc_dates": ["2025-01-01", "2025-01-01"]
  }
}
```

Use a non-sensitive evidence reference of 1–80 ASCII letters, digits,
periods, underscores or hyphens. The device attestation must be true and
the inclusive date bounds must cover every selected archive day. The
caller must independently establish the [inventory](#batch-computation)
for that device, channel type and window. A stale assertion can produce
false confirmed absences. Omit unverified channel types.

The [batch reference rule](analysis-integration.md#fixed-downstream-sc-qam-reference)
separates unavailable channel inventories from confirmed absence. One
fixed reference applies across interval domains. The [measurement counts](analysis-integration.md#codeword-measurement-accounting)
separate continuity eligibility, channel validation and valid comparisons.
An explicit reference selects frequencies without asserting inventory
completeness. Without verified complete downstream tables or an explicit
reference, counter measurements are unavailable.

### Increment 4A daily summaries

**ACCEPTED WITH QUALIFICATIONS.** The operator accepted 4A following
independent ChatGPT source review. Both reconstructed SHA-256 fingerprints
matched the values below, both Python files passed syntax verification and
all eight synthetic test methods were present. The review identified no
blocking analytical correctness defects.

Codex executed the focused and regression suites recorded below before
review. Closeout verified the starting HEAD and both fingerprints without
rerunning tests. Acceptance covers the private in-memory interface. Report
integration, longitudinal trends, event rates and historical validation
remain deferred.

The [daily projection](../analysis/daily_summary.py)
takes the unchanged verified pair from one offline selection. For example,
use the synthetic gzip base and supplement from the example above.

```python
from analysis.batch_health import analyze_batch_with_occurrences
from analysis.daily_summary import daily_summary

pair = analyze_batch_with_occurrences(
    [base_gzip, supplement], zone="UTC", reference=[387, 393], capacity=3)
daily = daily_summary(*pair)
for date, day in daily["days"].items():
    if day["coverage"] is None:
        continue
    intervals = day["intervals"]
    print(date, day["coverage"]["points"], day["resolved"]["total"],
          len(intervals["long_separations"]), intervals["codewords"]["totals"])
```

Keep the result private with the batch provenance and settings. The library
returns JSON-compatible values without publishing files or changing either
batch report version. A changed selection requires full replay and a fresh
projection. Use [3F.1](analysis-occurrences.md#increment-3f1-batch-revisions)
to compare revisions. A late conflict can remove an entire event day.

- Dates use the configured zone. RF and snapshot coverage use capture time.
  Resolved candidates use reconstructed event time, counted once across the
  entire batch. Ambiguous candidates, exclusions and carry-in totals stay
  in `batch_occurrences`. Event-only dates have null capture coverage,
  RF and intervals. Dates missing from the sparse result have neither
  observations nor attributed candidates. No day implies continuous coverage.
- Compare RF by channel type and exact MHz. Review locked-row sample counts,
  duplicate rows and valid power and SNR counts before comparing distributions.
  A missing frequency cannot establish absence. The codeword reference is
  fixed across this selection. Derived references can change on revision.
- Global acquisition neighbors contribute to a day only when both endpoints
  fall on it. `cross_day` holds the others, including suppressed boundaries.
  No splitting, interpolation or source-local addition occurs. For example,
  daily received increments 10 and 30 with 20 across midnight reconcile to
  60. Only complete-reference comparisons contribute to totals. Null totals
  indicate no valid comparison. A measured zero is retained.
- For closer inspection use UTC bounds of `long_separations` and
  `largest_uncorrectable_burst` alongside rejection and suppression counts.
  The peak is the largest complete increment, even if zero. Long separations
  use eligible pairs over the configured limit. Suppressed boundaries can
  hide gaps. Neither metric establishes outages, loss or causation.

[Synthetic verification](../tests_analysis/test_daily_summary.py) on
`5709f53160b12ae9ed9bd303d333f04fe486f870` used Python 3.15.3 with the
existing analysis environment and a temporary Matplotlib cache.

```bash
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest -v tests_analysis.test_daily_summary
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest discover -s tests_analysis -v
```

The initial fold fixture placed a local midnight entry hours ahead of its
device clock. The resolver correctly withheld it. Correcting the synthetic
capture time and adding a missing-RF case gave 8/8 focused passes in 0.293 s.
Analytical discovery passed 474/474 in 84.583 s (466 prior plus eight new)
with no failures, errors or skips.
Application and deployment discovery and native runner checks were omitted
for this isolated analytical consumer. No shared fixtures, rendering,
deployment, storage or runtime inputs changed.

| Input | SHA-256 |
|---|---|
| `analysis/daily_summary.py` | `7c3920353f7d14e214c91a5705f8bc4268326322da708fd6259cf715245008a0` |
| `tests_analysis/test_daily_summary.py` | `4bf3fec71711b18d124f43ebc0602a43eb3b50715c7f4ece8ef7bfc97a58665a` |

### Increment 4B daily reporting

**ACCEPTED WITH QUALIFICATIONS** from `8c92a9d7dde637451b37a05250e96adccb336ffa`.
The operator accepted 4B following independent ChatGPT review of the tracked
source diff and both synthetic Markdown reports.

ChatGPT reconstructed `analysis/daily_summary.py` from the accepted 4A
source and supplied 4B diff. Both the baseline and candidate SHA-256
fingerprints matched exactly. Candidate syntax passed. ChatGPT confirmed
all six new integration test methods and independently reconciled the
displayed daily and global measurements in the overlap and Pacific midnight
reports, including cross-day increments, valid durations, occurrence
attribution and coverage. Review identified no blocking correctness or
presentation defects. ChatGPT did not independently verify the other four
modified Python files’ full-file fingerprints or the figure bytes.

Codex executed the regression and artifact checks recorded below. Closeout
confirmed the recorded source and manifest fingerprints without rerunning
tests. Observations may cover only part of a day. Historical scalability
remains unqualified and longitudinal reporting remains deferred.

For the synthetic example above, use a fresh output directory.

```bash
MPLBACKEND=Agg .venv-analysis/bin/python -m analysis.batch_report \
  "$work/inputs/inform-2025-01-01.jsonl.gz" "$work/inputs/inform-2025-01-01.late.jsonl" \
  --temp-dir "$work" --output-dir "$work/daily" --timezone UTC --capacity 3 \
  --slot-inventory "$work/inputs/slots.json" --source-local --daily
```

| Options | Summary and manifest version | Scope |
|---|---:|---|
| Default | 1 | Batch health |
| `--occurrences` | 2 | Adds batch occurrence evidence |
| `--daily` with or without `--occurrences` | 3 | Adds both `occurrences: true` and `daily: true` |

Version 3 embeds the [4A projection](#increment-4a-daily-summaries) in
`daily` alongside the unchanged occurrence section. Use `days` for local
capture and event dates, `cross_day` for comparisons crossing dates and
`batch_occurrences` for batch qualifications. Complete-reference valid
seconds measure accepted comparisons only. Gap and peak windows are UTC.
The Markdown tables round RF figures for display. JSON retains the full
distributions. Source-local intervals never add to global daily totals.
Figures keep their original sighting semantics.

The same private artifact inventory and atomic completion checks apply.
Validation reconstructs the daily projection from retained global rows,
parameters and occurrence evidence and checks typed JSON equality before
publication and during readback. This costs additional memory and computation.
Use matching analytical dependencies and timezone rules for verification.
It cannot establish original archive authenticity or reconstruct private
clock and membership evidence. Recompute the selection after late inputs.
Keep the batch ID, report run ID, reference and configuration with results.
No historical scalability or cross-day trend qualification follows.

#### 4B synthetic verification by Codex

Python 3.15.3 in the project environments with a temporary Matplotlib cache.

```bash
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest -v tests_analysis.test_batch_report tests_analysis.test_daily_summary
.venv/bin/python -m unittest discover -s tests -v
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest discover -s tests_analysis -v
```

Focused tests passed 52/52 in 12.744 s. Application and deployment passed
1,158/1,158 in 3.596 s with 31 expected synthetic warnings.
Analytical discovery passed 480/480 in 86.448 s (474 prior plus six new
integration tests). Neither suite had failures, errors or skips.
The separate native runner is unaffected by offline reporting changes.
Its dependencies, storage and deployment interfaces and runtime did not change.

Both untracked synthetic reports passed retained verification. Visual review
covered RF, global and source-local figures. Identical inputs produced
byte-identical v1 and v3 figures. In the Pacific midnight example, the two
dates contributed 100 and 300 received codewords with 10 and 30 valid
seconds. The crossing added 100 over 10 seconds. The three uncorrectable
increments were 1, 5 and 4 respectively. Three long separations were excluded.

| Candidate file | SHA-256 |
|---|---|
| `analysis/batch_report.py` | `75e6b713f52e22bb1a18ca5134311b05d7d36f9573a568af6b450e3a290c74d8` |
| `analysis/batch_summary.py` | `1c86444537775cc6f8a823fd846042c982490a77d89f2e9f76ca12c248808ad1` |
| `analysis/batch_markdown.py` | `68c9003964f3222ffbe8c4fc697daa2e9b9099c8914d14c90e400400a4eec680` |
| `analysis/daily_summary.py` | `34174f1561c89194108587fcbc9e961d83a89bc51a74eb33e55ecabd78bd5ca5` |
| `tests_analysis/test_batch_report.py` | `a8edfb9a2f84bd0f0cafdb56cf997e6426802289a33262ad217b83cc3740d0d5` |
| `review-4b/overlap/report-status.json` | `7beb0ecd803c3daebcf5201964b932554c478fed99d745e483d69d5b2b0ed741` |
| `review-4b/pacific-midnight/report-status.json` | `cb00b03f0a576727a756520ca4e2fbc51a86982d27bc94e5497854197fc3a82e` |

### Batch schema and completion

The [JSON schema](../analysis/batch_summary.py) uses `schema` =
`uci-monitor.batch-health` and defaults to `schema_version` = 1. Keep all results private.

**3E.2 accepted with qualifications.** Add `--occurrences` to the synthetic example above
with a fresh output directory. Version 2 adds `occurrences: true` to both
scopes in the JSON summary and completion manifest, plus one top-level
`occurrences` section in the summary. Read the existing sighting rows
alongside the new Markdown tables. Figures still show repeated sightings.
The file inventory, private directory and atomic completion protocol apply
to both versions. The single-archive command is unchanged.

- `sightings` partitions nonblank lines by [disposition](analysis-occurrences.md#families-signatures-and-dispositions).
  `by_type` counts all candidates. `ambiguous_by_type` is the subset withheld
  from event-day and span assignment. Read counts with `evidence_state`.
- `resolved_days` uses local event dates. `resolved_span` independently
  classifies the same candidates against inclusive UTC capture extrema.
  `initial` describes eligible membership at the fixed first replay position.
- `observation_days` uses local capture dates. Gaps in this sparse table
  mean no observations. The configured event zone governs both date tables.
  Verification pairs every point with its DOCSIS snapshot and checks local
  dates, exact UTC capture extrema and daily counts using the installed
  timezone rules. Two counts, `missing_clock` and `invalid_clock`, can
  only be checked for nonnegative integer values and a combined total
  within the day's point count. The report omits per-point clock status.
  See [projection policy](analysis-occurrences.md#increment-3e1-aggregate-projection)
  for multiplicity and temporal qualifications. Counts apply to the complete
  selection. Never sum overlapping batches or source projections.

| Section | Meaning |
|---|---|
| `provenance`, `parameters`, `policies` | Physical and logical inventories with digests, lengths, ignored tails, batch ID, revision and dirty state, zone, limits, explicit reference, verified slots, supporting evidence and independent continuity versions. |
| `observations` | One array of batch points, capture order and extrema, RF tables, measurements, fixed reference, log snapshots and repeated sightings. A point key combines batch ID, observation policy version and zero-based index. |
| `global_intervals` | Directed pairs use original `left` and `right` point indexes. Retain suppressed pairs, eligible durations, exclusions, runs, complete and per-frequency measurements, peaks and rolling-log coverage. |
| `source_intervals` | Null when disabled. Otherwise one entry per logical source, ordered by zero-based inventory index. Each has the full source key, projected point indexes and independent results. Local pairs carry `local_sources` and the exact matching `global_candidate` or null. |
| `pair_overlap` | Null when disabled. Otherwise [directed comparison populations](#source-local-computation) before measurement checks. Never add local measurements across sources or into global totals. |
| `requested_scope`, `completed_scope`, `run_id` | Requested and computed domains and source indexes, bound to one invocation. The summary alone cannot certify publication. |

Counters are exact JSON integers. Read them with an arbitrary-precision
integer parser. Decimal measurements and frequency identities use decimal
strings. UTC timestamps include the offset and available fractional precision.
RF floating-point statistics remain finite JSON numbers. Tuples become
arrays and sets become sorted arrays. Channel maps use rows with
`channel_type`, `frequency_mhz` and `value`. Frequency-only maps use
`frequency_mhz` and `value`. Source keys contain day, role, decoded bytes
and digest. Unsupported values and nonfinite numbers fail serialization.
Null denotes unavailable values, including zero-denominator ratios.
Check coverage, `unavailable_reason`, reference selection and exclusions
before interpreting numeric zero.

Read transition spans alongside the eligible comparison count. A single
observation gives a zero-second span and no measured dwell time. It cannot
establish that the channel stayed unchanged. Gap-limit counts cover only
continuity-eligible pairs. A suppressed boundary can span a long break even
when no eligible gap exceeds the limit. Treat negative SC-QAM and zero OFDM
SNR values as device reports whose physical interpretation remains unresolved.

The [Markdown summary](../analysis/batch_markdown.py) links the
[figures](../analysis/batch_figures.py). Interval marks use endpoint UTC.
The ring identifies the largest complete increment. Exclusion lanes can
overlap. Each local figure uses its own capture span. Capture and reconstructed
times occupy separate lanes. Larger coincident markers indicate repeated
sightings with capped size. Unusable and out-of-span reconstructions remain
counted. Dense marks can overlap. Repeated DOCSIS sightings do not establish
distinct event occurrences or event rates. Codeword fractions cannot
establish packet loss, and timing alone cannot establish causation.
The exclusion panel covers continuity, codeword comparisons and the gap
limit. Rolling-log and transition eligibility are reported separately in
the summaries. When no log lines are visible, the figure distinguishes
observed empty snapshots from missing or invalid evidence.

Each successful invocation creates a fresh owner-only directory. The atomic
`report-status.json` declares the scope and filenames at `in_progress`.
Required artifacts are `health-summary.md`, `health-summary.json`,
`rf-overview.png`, `codewords-and-events.png` and, when requested,
`source-000-intervals.png` onward, including empty or fully suppressed
sources. Successful replay verification and cleanup precede rendering.
The writer checks the exact inventory and rereads sizes and SHA-256 digests
against the generated bytes. It validates the serialized completion manifest
in a closed temporary file, including the schema, both scopes, ordered source
indexes and required inventory. Scope flags must be Booleans. Schema version,
source indexes and byte counts must be integers.

Atomic replacement of the status with `complete` commits the report.
The command requires no further readback or cleanup after replacement.
If publication fails beforehand and recording `failed` also fails, an
absent or `in_progress` manifest leaves the report incomplete. Process
exit and filesystem publication are separate events. External termination
immediately after replacement can leave a complete manifest without an
observed successful exit.

Require exit zero and retain the run ID independently for later checks.
Call `analysis.batch_report.verify_report(Path(directory), expected_run_id)`
using the recorded ID. A failed check, stale ID, absent or unreadable
manifest, incomplete disposition or inventory mismatch invalidates the
report. Both writer and reader verify files sequentially. Keep the report
directory unchanged by other processes throughout generation and verification.
These checks provide no atomic snapshot across files. A failed run may leave partial
artifacts and a safe failure stage. Retry only in a fresh directory.

## Producing reports

These examples use a synthetic input and separate directories for each report.

```bash
.venv-analysis/bin/python analysis/rf_statistics.py synthetic.jsonl --output-dir reports/run1/rf
.venv-analysis/bin/python analysis/rf_transitions.py synthetic.jsonl --output-dir reports/run1/transitions
.venv-analysis/bin/python analysis/docsis_events.py synthetic.jsonl --timezone America/Los_Angeles --output-dir reports/run1/events
```

Use a fresh output directory for every run. CSV and PNG filenames are fixed.
The first three scripts overwrite matching files and leave old outputs for
skipped reports. The codeword tool requires a new or private empty directory.
A failed run may leave partial output. Record the input identity,
reported byte boundary, timezone and code revision alongside retained results.

## Frozen-window connection-health summaries

Run the offline command on one uncompressed, immutable synthetic JSONL
file or an independently authorized frozen archive. Choose a fresh output
directory under an existing trusted parent.

```bash
.venv-analysis/bin/python -m analysis.health_report synthetic.jsonl \
  --output-dir reports/health-run1 --timezone UTC --reference-frequencies 387,393
```

The command uses one byte boundary for every pass. It hashes that prefix
before analysis and again before publishing completion, after the analytical
passes and figure generation. The digest includes any ignored unterminated bytes. Git
provenance records HEAD and whether the analysis worktree differs from it
when Git metadata is available.

`health-summary.md` provides the overview. `health-summary.json` contains
the capture bounds, gaps, RF statistics, complete-reference codeword
totals and peak, event groups and rolling-log coverage. Valid power and valid
SNR counts are separate from channel rows and distinct observations. Codeword fractional
values, exact frequencies and decimal timing values are decimal strings
in JSON. The largest uncorrectable burst is zero when complete comparisons
found no increments, and null when there are no complete comparisons. Event counts
remain observations conditional on capture and log coverage.

The RF summary and figure display the reported SNR field as supplied. The
physical interpretation of negative downstream SC-QAM values and zero OFDM
values remains open. Field labels and numerical availability counts do
not establish calibration or justify sign changes, sentinel conversion
or inferred physical SNR.

`rf-overview.png` uses separate downstream power, downstream SNR and upstream
power panels. Points represent observed measurements and shaded regions
mark capture gaps. `codewords-and-events.png` shows complete-reference
uncorrectable rates at the ends of their intervals, with missing comparisons
marked separately. The rate axis identifies its symmetric log scale when
used. Both legends sit beside the combined timeline panels so the plotted
points stay clear. The event panel uses separate markers for reconstructed
event time and capture time of first observation on a shared UTC axis.
Ambiguous and unresolved times are qualified and out-of-span event times
are counted separately.

Treat the two summaries and two figures as final only when
`report-status.json` says `complete` and its inventory matches all four
sizes and SHA-256 digests.
A handled failure exits nonzero and records the failing stage when possible.
An interrupted run can leave `in_progress` and an absent or unreadable
status also indicates an incomplete run. An empty archive can complete
with unavailable measurements.

### Historical verification and acceptance

The December 26 report passed all **114 isolated analytical tests** and
independent synthetic numerical and visual review. The authorized
[Incident 001](incidents/2026-12-16.md) replay matched the retained RF,
codeword, event and log-coverage results. Across 3,175 observations the
fixed 19-frequency comparison had 3,168 complete, 3 partial and 3 unavailable
pairs. It reproduced the previously recorded largest uncorrectable
increment of 83,123. These counter increments do not establish IP packet
loss or service impact.

The original and corrected historical JSON summaries were byte-identical.
Both corrected summaries matched their completion-manifest sizes and
SHA-256 digests, and both corrected figures passed independent visual
review. The original replay artifacts were preserved. The report is
accepted for a single frozen input. Further historical replays require
separate authorization. The earlier summary-only checkpoint of 109 passing
analytical tests remains a separate record.
[Acceptance and deferred enhancements](analysis-roadmap.md#first-implementation-increment--frozen-window-connection-health-report)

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

### A5.2.1 structured event export

`docsis_events.csv` keeps its original eight columns and appends the following
nullable fields in order. A run with no parsed events writes the header alone.

| Column | Source |
|---|---|
| `severity` | Leading bracketed syslog severity, optionally preceded by a colon |
| `cm_status_code` | CM-STATUS Event Type Code |
| `docsis_channel_id` | Explicit Chan ID |
| `profile_id` | Explicit OFDM/OFDMA Profile ID |
| `cm_status_description` | Recognized code meaning below |

Only messages beginning with the CM-STATUS marker after an optional colon
and bracketed label qualify for numeric metadata. An unknown severity leaves
severity blank without blocking a valid message. Mentions elsewhere do not
qualify. Other events retain severity and legacy classification.

The parser accepts the observed `CM-STATUS message sent.` prefix and the
short `CM-STATUS` form. Semicolons separate fields. A comma also separates
fields when followed by a recognized numeric label and colon. A period
before a separate \`MAC=\` or \`CM-MAC=\` suffix also ends a field. After trimming
whitespace and allowing one terminal period, the entire value must contain
1–19 decimal digits in the nonnegative signed 64-bit range, including zero.
Values such as `2,000` and `25 garbage` are invalid. Missing, N/A, malformed
or conflicting values leave that field blank. Repeated values must all be
valid and numerically equal. An absent or ambiguous code also leaves its
description blank. Unknown numeric codes retain their value without a description.
Only standard syslog severity names and common abbreviations are exported.
Unknown bracket contents, raw messages, MAC addresses and arbitrary fields
are excluded. Parsing follows the exact-message multiplicity check and
does not change legacy classification, even for malformed numeric prefixes.
Explicit DOCSIS IDs cannot be mapped to UCI table slots or RF frequencies
from this evidence.

| Code | Description | Code | Description |
|---:|---|---:|---|
| 1 | MDD timeout | 20 | NCP profile failure |
| 2 | QAM/FEC lock failure | 21 | PLC failure |
| 4 | MDD recovery | 22 | NCP profile recovery |
| 5 | QAM/FEC lock recovery | 23 | PLC recovery |
| 16 | Downstream OFDM profile failure | 24 | Downstream OFDM profile recovery |

References include [CableLabs MULPI CM-SP-MULPIv3.1-I21-201020](https://account.cablelabs.com/server/alfresco/3a751ba9-593c-464a-bc91-3675e1824e30)
and [Cisco DOCSIS 3.1 Downstream Resiliency](https://www.cisco.com/c/en/us/td/docs/cable/remote-phy-devices/configuration/guide/b_rpd_full_book_10_x/d31_ds_resiliency.pdf#page=2).

All 78 analysis tests (plotting UserWarning treated as an error) and 291
collector tests passed. The frozen Incident 001 replay preserved all eight original fields in order
for 4,184 rows. The hourly CSV and both charts matched byte-for-byte.
Counts below use half-open UTC event-time windows on December 16, 2026.
A dash denotes an absent numeric profile.

| Code | Channel | Profile | 11:20–11:35 | 11:35–11:45 | 11:45–11:55 |
|---:|---:|---:|---:|---:|---:|
| 16 | 193 | 1 | 2 | 0 | 0 |
| 16 | 193 | 2 | 4 | 0 | 0 |
| 16 | 193 | 3 | 14 | 5 | 0 |
| 21 | 193 | — | 5 | 2 | 0 |
| 23 | 193 | — | 1 | 0 | 0 |
| 24 | 193 | 1 | 2 | 1 | 0 |
| 2 | 25 | — | 0 | 4 | 9 |
| 5 | 23 | — | 1 | 8 | 11 |

Summing profiles reproduces every [RF Finding 001](findings/2026-12-16-rf-regimes.md)
code/channel count. No extra simultaneous copies of identical signatures
increased these window counts. Other datasets can yield higher multiset
counts than distinct-line counts.

### A5.2.2 structured statistics and timeline

The same event command produces four additional reports from the deduplicated
occurrences in `docsis_events.csv`. Use a fresh output directory for each run.

| Output | Population and grouping |
|---|---|
| `event_summary.csv` | All occurrences by legacy event type and severity |
| `cm_status_summary.csv` | All occurrences with a numeric CM-STATUS code by code, description, DOCSIS channel ID and profile ID |
| `cm_status_hourly.csv` | In-period structured occurrences by UTC event hour and the same four keys |
| `cm_status_timeline.png` | In-period structured occurrences by event time, channel, code and profile when reported |

Each occurrence contributes once to its group's `observed_count`. Both
summaries count overlapping subsets in `within_capture_count`,
`initial_snapshot_count` and `ambiguous_local_time_count`. Never sum these
subsets to infer a total. Initial means present in the first snapshot.
The hourly CSV also includes the ambiguous count. CSVs sort by their grouping
keys, retain missing keys as blank cells distinct from zero, and include
headers even when empty. Unknown numeric codes retain a blank description.
The console reports the structured population and legacy CM-STATUS rows
without usable codes. Those rows remain in the event summary only.

Hourly and timeline inclusion uses reconstructed event time, including
both capture endpoints. UTC hours begin on the hour. Missing combinations
in the sparse hourly CSV mean no captured occurrences in that group and
hour. They cannot establish channel health or complete event capture.

Down triangles mark failures or timeouts, up triangles mark recoveries,
and diamonds show other codes. Missing channels appear as Unknown.
Simultaneous occurrences may overlap. Read counts from the CSVs.
No plot is generated without eligible events. Markers do not pair events,
measure outage durations or establish continuous channel state. DOCSIS
channel IDs do not establish UCI slot or frequency mappings.

#### Frozen Incident 001 verification

All 85 analysis tests (Agg with UserWarning treated as an error) and 291
collector tests passed. The structured event CSV matched A5.2.1 byte for
byte. The preserved hourly CSV and both original charts also matched.

| Population | Rows in grouped CSV | Observed | In capture | Initial | Ambiguous |
|---|---:|---:|---:|---:|---:|
| All events | 12 | 4,184 | 4,156 | 20 | 0 |
| Structured CM-STATUS | 21 | 2,029 | 2,015 | 10 | 0 |
| Hourly structured | 119 | 2,015 | 2,015 | — | 0 |

All legacy CM-STATUS records had usable codes. The summary retained 1,354
records without a profile ID. Each group's counts reconciled with the event
CSV. The half-open transition windows above reproduced RF Finding 001,
including the shift from channel 193 profile failures to code 2 on channel
25 and code 5 on channel 23. These are observed counts over unequal windows.
Visual review confirmed that the timeline distinguishes channels, codes
and profiles and shows the transition documented in RF Finding 001.
Actual event rates remain unknown.

### A5.2.3 exported log coverage

Run the separate coverage command on one authorized, uncompressed JSONL
file. It requires a new output directory and requests mode 0700. The command
below shows the defaults for all optional arguments.

```bash
MPLBACKEND=Agg .venv-analysis/bin/python analysis/docsis_log_coverage.py synthetic.jsonl \
  --output-dir reports/run1/coverage --timezone America/Los_Angeles \
  --capacity 20 --max-gap-seconds 60
```

Both passes share one ArchiveSnapshot byte boundary. Keep the source prefix
intact. The first pass compares exact nonblank lines, including whitespace
and repeated occurrences, in archive order. The second uses the existing
deduplicated event extractor for first-observation delays. Neither raw
messages nor device identifiers are exported. Save console output privately
for the counts, fractions and duration distributions.

| CSV | Unit and interpretation |
|---|---|
| `docsis_log_snapshots.csv` | One zero-based observation with UTC capture time, status, entry, timestamped, malformed and ambiguous counts, event bounds, history span, newest age and capacity flags. |
| `docsis_log_transitions.csv` | One adjacent pair with IDs, times, interval, endpoint sizes, validity, reasons, uptime and empty-log flags, overlap counts, content and ordering flags, separation and capacity indicators. |
| `docsis_log_changes.csv` | Valid multiset changes only. Previous and current observations bound the change. Includes window width, elapsed time between observed changes, overlap, current history and uncertainty flags. |

Missing fields and invalid types have unavailable counts. Empty strings
and whitespace-only logs are available with zero entries. Populated logs
include malformed lines in content comparisons. The positive integer
`--capacity` is an assumed exported limit based on observations. It cannot
establish internal ring-buffer size. The reports distinguish exactly at,
above and at or above that threshold. Available fractions include empty
logs. Change fractions use the new endpoint of each valid change.

Invalid pairs retain all applicable reasons. Missing or invalid endpoints,
clock regression, equal times, a gap strictly above the positive finite
`--max-gap-seconds` or a decrease between available uptime values reset
cadence. Blank uptime flags indicate insufficient data. No pair bridges a
discontinuity. For valid pairs, common uses minimum multiplicity. Common
plus removed equals the previous size and common plus added equals the new
size. A changed multiset retaining any lines has partial overlap. Reordering
alone is recorded separately. An unchanged export cannot rule out a refresh.

Initial content is a baseline. Each subsequent change occurred somewhere
between the last old observation and first new observation. Cadence uses
the latter capture times, with no interval for the first change per segment.
Transitions to or from empty count as changes but cannot trigger the
possible saturation flag. The flag requires two populated logs, zero overlap
and a new log at or above capacity. It signals possible censoring. Neither
this flag nor complete collector coverage establishes how many events
occurred or whether any were lost.

Event times follow the timezone and provisional fold rules above. A snapshot
can show bounds reconstructed from only some entries. Check
`timestamps_usable` before interpreting them. Spans, ages and separations
in ordinary summaries require all entries to resolve without ambiguity.
Negative newest ages remain visible and are counted separately. Positive
separation measures the gap from previous newest to current oldest event.
The CSVs retain measured positive separations even when a newest event
postdates its capture. The console counts and excludes such separations
from the distribution if either endpoint has a negative newest age.
Blank separation means unavailable or no positive gap. Separation cannot
be converted to a missing-event count.

Both full-log span summaries require at least the assumed capacity and
fully resolved, unambiguous timestamps. The **observation-weighted** summary
counts every qualifying snapshot, including repeated identical contents.
The **at valid changes** summary counts only qualifying new endpoints of
valid multiset changes. Initial observations, unchanged repeats, order-only
changes and the first observation after a discontinuity contribute no
change sample. A later return to earlier content can count again.

Delay is first capture minus reconstructed event time. The primary
population excludes initial occurrences, events outside the inclusive
capture bounds, ambiguous times and negative or nonfinite delays. Exclusion
counts can overlap. Duration summaries show eligible sample count, minimum,
median, mean, p90, p95, p99 and maximum in seconds. Empty populations are
unavailable. Charts with no eligible data are skipped.

- `01_log_refresh_cadence.png` shows change intervals at first observation.
- `02_log_saturation.png` shows counts, usable spans and common entries at
  changes. Missing measurements leave gaps, distinct from measured zero.
- `03_event_observation_delay.png` shows the primary delay distribution.

#### Incident 001 coverage replay

All 3,175 logs were populated and parseable. Of 3,174 adjacent pairs,
three exceeded 60 seconds. The remaining 3,171 yielded 235 changes and
233 same-segment intervals. Of these, 230 lasted 270–330 seconds. The
three roughly 21-second intervals each ended with 20 entries after a
shorter export of 10, 3 or 12 entries. This supports a roughly five-minute
pattern in visible changes. The modem's internal schedule remains unknown.

Exactly 3,172/3,175 snapshots and 232/235 changed logs held 20 entries.
None exceeded 20. Of 166 populated replacements without overlap, 164
ended at capacity. The other 69 changes retained some entries. No changes
were order-only. Of 4,184 events, 20 were initial and 28 outside the capture
period, including all 20 initial events. None had ambiguous or negative delays.

| Seconds | n | Min | Median | Mean | p90 | p95 | p99 | Max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Change interval | 233 | 21.08 | 300.85 | 296.51 | 311.93 | 313.91 | 317.34 | 320.76 |
| Full log span, observation-weighted | 3,172 | 67 | 210 | 271.33 | 521 | 755 | 952 | 1,034 |
| Full log span at valid changes | 232 | 67 | 210 | 269.39 | 517.50 | 740.70 | 939.91 | 1,034 |
| Positive separation | 166 | 9 | 130.50 | 125.86 | 204 | 212.50 | 226.80 | 233 |
| First-observation delay | 4,156 | 2.24 | 98.06 | 112.16 | 222.53 | 259.81 | 303.76 | 339.10 |

No snapshot had a negative newest age, so all 166 positive separations
qualified. The median full-log span was 210 seconds under both weightings.

Visual review of all three charts showed that observed content changes
remained predominantly about 300 seconds apart throughout the dataset.
Around the sustained [RF regime transition](findings/2026-12-16-rf-regimes.md)
near 11:35 UTC, the history represented by the exported log generally
shortened. Replacements with zero overlap became more frequent later in
the observation period. Between roughly 13:15 and 15:30 UTC, both the
represented history and the number of shared entries increased intermittently.

These patterns may be associated with changes in RF conditions and the
event population. They do not establish causation or quantify missing events.
The replay reproduced all eight A5.2.2 reports byte-for-byte. All 100 analysis
tests passed under Agg with UserWarning treated as an error, along with
291 collector tests.

### A5.2.4 event sequence feasibility

The [frozen sequence investigation](findings/2026-12-16-docsis-event-sequences.md)
found 83 adjacent failure-to-recovery observations across 16 identities.
No QAM/FEC channel exhibited both codes. A candidate separation uses the
two reconstructed event timestamps. First-observation separation uses the
capture timestamps of the first snapshots containing each event. Two events
can have different event times yet first appear together, giving a zero
first-observation separation. The exported log may omit intervening events.

Per-identity counts and sequence statistics may aid diagnosis. Defer a
reusable reporter until needed. Do not infer episode matches, outage
durations, recovery rates, MTTR or missing-event counts. More complete
event telemetry would warrant reassessing pairing.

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

## A4.1 downstream codeword counters

Use a private output directory and keep the source file unchanged. For example,
to compare three synthetic reference frequencies over a named UTC interval:

```bash
MPLBACKEND=Agg .venv-analysis/bin/python analysis/codeword_errors.py synthetic.jsonl \
  --output-dir reports/run1/codewords --max-gap-seconds 60 --top 10 \
  --reference-frequencies 387,393,399 \
  --window Example,2026-01-01T00:00:00Z,2026-01-01T01:00:00Z
```

| Argument | Behavior |
|---|---|
| `archive` | One uncompressed JSONL file. Both passes read the same fixed byte prefix. |
| `--output-dir` | Defaults to `data/analysis/codewords`. New directories request mode 0700. Existing directories must be empty with no group or other permission bits. The tool rejects unsafe permissions before writing reports and never changes them. |
| `--max-gap-seconds` | Positive finite decimal seconds, default 60. Equality is accepted. |
| `--reference-frequencies` | Comma-separated distinct positive MHz values. No substitutions for missing frequencies. |
| `--top` | Positive integer, default 10. Ties retain acquisition order. |
| `--window` | Repeatable unique name, start and end separated by commas. Use ISO dates and times with Z or numeric UTC offsets. Start must precede end. Windows can overlap. |

The first pass finds the reporting population. Without an explicit reference,
the candidate set is the intersection of locked positive frequencies in
**every** complete snapshot. This describes observed activity before identity
and counter validation. One empty snapshot makes this intersection empty.
An explicit set remains fixed even when a frequency never appears. The
selected population is printed and flagged in the channel summary.

### Eligibility and rejection order

The second pass numbers complete records from zero and compares only adjacent
records in acquisition order. Identity is the pair of normalized numeric
`ch_id` and MHz frequency in `document.ds_table`. A telemetry slot is not
assumed to be the DOCSIS Channel ID in a CM-STATUS event. Slots must be
nonnegative whole numbers. Frequencies must be finite and positive.

1. Reject nonpositive elapsed time, then excessive gaps, then invalid or
   decreasing uptime. Both uptime values must be finite and nonnegative.
2. Check the previous endpoint before the current one. For absent active
   frequencies, report an unlocked observation, a reassigned slot, a
   zero or invalid frequency placeholder, or a missing channel as applicable.
   For active rows, reject duplicate frequencies, ambiguous slot assignments,
   invalid slots and invalid counters in that order. An unlocked row or a
   zero or invalid frequency placeholder claiming the same normalized slot
   invalidates the active observation, even at the same frequency. Row order
   and invalid counters cannot hide a conflict. Duplicate active frequencies
   retain priority over slot ambiguity.
3. Reject a slot change for the same frequency. Reject a decrease in any
   counter and list every decreasing field. All three deltas are withheld.

The reader rejects malformed complete JSON records. Counter fields must be
nonnegative JSON integers or unsigned ASCII digit strings. Booleans,
fractional values, nonfinite values, missing fields and floating-point
representations are invalid. Subtraction and totals use Python integers
without a float conversion, assumed counter width, wrap correction or reset
reconstruction. Keep the CSV columns as integers or strings when importing
large values. A rejected interval never reconnects the next observation to an
older baseline. A valid endpoint after a decrease may start a fresh pair.

### Reading the reports

| File | Contents |
|---|---|
| `channel_deltas.csv` | One row per adjacent pair and observed or configured frequency. Both snapshot IDs, UTC timestamps, slots, seconds, validity, reason, deltas, progress flags and ratios. |
| `channel_summary.csv` | Reference membership, valid and rejected counts, received progress, totals, maximum increments and ratios by MHz. |
| `interval_summary.csv` | Every pair, time or uptime rejection, reference status, valid channels and variable-population totals. Variable coverage divides valid channels by distinct positive frequencies seen anywhere in the file. |
| `reference_summary.csv` | Every pair, valid reference count, fraction, status and complete-only increments and ratios. |
| `largest_bursts.csv` | Highest positive uncorrectable increments from complete reference pairs, with both endpoints and all three deltas. |
| `window_summary.csv` | One row per requested window, or headers only. Both timestamps must be in [start, end). Includes coverage, status counts, complete-only totals, largest uncorrectable increment and ratios. |

The denominator for each frequency is **all adjacent archive intervals**.
For N snapshots, valid and rejected comparisons sum to N−1 (zero for an empty
archive). An interval with the frequency absent at both endpoints counts as
rejected and contributes no increments.

Complete means every reference frequency has a valid comparison. Partial
means some qualify. Unavailable means none qualify, including an empty
reference set. In a window, `complete_fraction` is the share of complete
intervals. Measurement coverage is the fraction of all expected channel
comparisons that were valid, including partial intervals. A window with no
complete comparisons has `aggregate_available=False` and blank totals.
Blank measurements are unavailable. A measured zero is retained.

Ratios divide observed correctable or uncorrectable increments by the
`total_received` increment. Aggregates divide summed increments over the
eligible comparisons, including asynchronous updates. Zero received progress
is flagged. Positive errors without received progress are preserved and
flagged separately. A zero denominator leaves the ratio blank. These are
counter ratios with uncertain update timing and denominator semantics.
They cannot quantify IP packet loss or establish an impairment's cause.

The timeline (`01_codeword_timeline.png`) shows complete reference increments
at the later UTC capture, using a symmetric log scale that includes zero.
Each point covers the interval since the preceding observation. The exact
time of the change is unknown. The frequency plot (`02_codeword_frequency.png`)
shows totals for measured channels with potentially different coverage.
The coverage plot (`03_measurement_coverage.png`) distinguishes all three
reference states by valid channel count. Empty inputs retain CSV headers
and plots with unavailable measurements identified.

### Incident 001 operational validation

A4.1 reproduced all principal numerical findings of the preliminary
[Incident 001 investigation](incidents/2026-12-16.md) for the fixed reference
population. The frozen input contained 3,175 snapshots (55,870,937 bytes).
The validation explicitly selected 19 downstream SC-QAM frequencies from
387 through 495 MHz in 6 MHz steps, including 465 MHz.

Of 3,174 adjacent snapshot pairs, 3,168 were complete, 3 partial and 3
unavailable. Complete comparisons across the full snapshot totaled 143,270
uncorrectable increments. The largest burst was 83,123 at 21:44:19 UTC,
followed in size by 11,055.

| December 16, 2026 window (UTC) | Uncorrectable increments |
|---|---:|
| Baseline 20:40–21:40 | 0 |
| Incident 21:40–21:50 | 83,123 |
| Recovery 21:50–22:10 | 0 |

The incident window also recorded 13,511 correctable increments.
Reference measurement coverage was **100% during the incident window**.
Both endpoints of each comparison had to fall inside the half-open window.
The zero baseline and recovery counts apply to uncorrectable increments
on the selected channels. They do not describe 801 MHz or other frequencies
outside the reference set.

Keep validation reports private and separate from the original evidence
bundle and its checksum manifest. Multi-file replay and counter wrap
inference remain outside A4.1.

### RF Finding 001 and next steps

[RF Finding 001](findings/2026-12-16-rf-regimes.md) combines A4.1 per-frequency
deltas with upstream vector runs, OFDM reporting and captured DOCSIS events.
Use the individual channel comparisons for 801 MHz because the Incident 001
reference population ends at 495 MHz. The report includes the private
reproduction procedure and coverage denominators.

The [A5.2.2 reports](#a522-structured-statistics-and-timeline) extend
structured parsing to statistics by code, channel and profile.
The finding's distinct log-line counts are specific to this investigation.
Retain the existing multiset method for repeated identical events.

### Overnight T3 observations

Within the [December 17–18 Solstice window](project-status.md#overnight-solstice-collection),
multiset deduplication yielded **152 T3 timeouts** with reconstructed modem
event timestamps in the window. Successive timestamps were 293–309 seconds
apart, with a median of 300 seconds. No T4 timeouts, synchronization loss,
partial service or CM-STATUS events were observed with timestamps in that
window. The initial log contained older entries, excluded from these counts.

The physical event may precede the timestamp the modem assigns. The collector
first observes an entry when a captured log snapshot contains it. The reported
separations describe modem timestamps only. They do not establish the timing
of individual ranging attempts or the completeness of the exported log.
Periodic ranging activity, firmware rate limiting, event aggregation and
timestamp assignment are possible explanations for the regularity.

### Deferred T3 and RF analysis

This work is independent of Phase 13 deployment.

- Measure recurrence phase stability and drift against a five-minute reference.
  Compare modem timestamps with first-observation times and estimate observation
  latency, accounting for clock alignment and capture intervals. Check whether
  either series tracks the [log refresh cadence](#a523-exported-log-coverage).
- Locate the transition between frequent observed 801 MHz errors on December 16
  and [zero observed increments on December 18](findings/2026-12-16-rf-regimes.md#december-18-follow-up).
  Compare upstream power vectors, downstream channel assignments, received and
  error counters, and DOCSIS events. Preserve gaps and rejected intervals when
  bounding the transition.
