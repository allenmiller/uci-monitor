# DOCSIS analytics readiness and implementation plan

December 30, 2026 · Increment 1 accepted · Increment 2.2 closed with qualifications

The frozen-window connection-health report and the separate
[multi-archive report](analysis.md#multi-archive-health-report) are accepted.
**Increment 3C is CLOSED WITH QUALIFICATIONS** following acceptance of
[3C.3](analysis-occurrences.md#increment-3c3-integrated-verification).
**Increment 3D is [CLOSED WITH QUALIFICATIONS](analysis-historical-3d.md#operator-acceptance).**
The operator accepted both attended selections, exact independent
reconciliation and the [qualified historical RF comparison](analysis-historical-3d.md#historical-rf-control-policy).
The execution exception has expired.

**[Increment 3E](analysis-occurrences.md#increment-3e-acceptance) · ACCEPTED WITH QUALIFICATIONS · CLOSED.**
F-3E-01 is resolved. The corrected analytical suite passed 460/460.
Version 1 remains the default. Opt-in version 2 separates sightings,
candidate event days and capture coverage. The report cannot independently
reconstruct missing versus invalid device-clock counts.

**[3F.1 batch revisions](analysis-occurrences.md#increment-3f1-batch-revisions) · ACCEPTED WITH QUALIFICATIONS.**
Each revised selection uses full replay. The private comparison separates
logical revisions from representation and coverage changes. Persistent
processing remains deferred.

**[Increment 4A daily summaries](analysis.md#increment-4a-daily-summaries) · ACCEPTED WITH QUALIFICATIONS.**
The private projection uses full batch replay and separates cross-day
intervals. [4B daily reporting](analysis.md#increment-4b-daily-reporting)
is **ACCEPTED WITH QUALIFICATIONS**. Explicit `--daily` selects version 3 and includes
occurrences. Longitudinal comparisons remain deferred.
Rates and cross-batch totals remain deferred.
These increments use offline data and are independent of Lagrange
deployment and the remaining native acceptance cases.

The original planning baseline was `aae60d6`. Existing evidence records 1,158 application,
168 runner and 100 analysis regression passes, and native acceptance of
152 PASS, 10 NOT_RUN and zero failures across 162 records. These are prior
results. The review used source, tests and recorded evidence inventories.
The separately authorized Increment 1 replay verified the frozen Incident 001
input. That replay does not establish the present contents of other archives.
[Implementation checkpoint](project-status.md)

## Readiness and limitations

| Area | Verified behavior and consequence |
|---|---|
| Input shape and ordering | `ArchiveSnapshot` replays a fixed byte prefix of one uncompressed JSONL. It ignores an unterminated tail, rejects malformed complete records and checks file identity and length. It assumes append-only input. It does not assemble UTC days, gzip or supplements. |
| Canonical days and late arrivals | Daily JSONL, its verified gzip and the late JSONL have different roles. A retained base and its gzip represent one stream. Late records extend that stream and can arrive out of capture-time order. Session identity can recover acceptance order within a modern session. Legacy records can lack that evidence, and frame and TCP stream numbers are reusable. A chronological view may reorder points for display. Counter and event comparisons need explicit adjacency and discontinuities. |
| Event identity | The offline extractor keeps the greatest observed multiplicity of each reconstructed timestamp and exact message within one input. Summing independent daily exports can double-count overlapping log entries. A reappearing identical event can be indistinguishable from a retained entry when the observations are incomplete. Month/day timestamps depend on modem time, timezone and DST interpretation. Daily reports need both event time and first-observation time, and persistent event identity needs a replay policy. |
| Counter continuity | The current downstream SC-QAM comparison rejects nonpositive intervals, gaps, invalid or falling uptime, duplicate or missing channels, changed slot/frequency assignments and decreasing counters. It does not bridge rejected intervals or reconstruct resets or wraps. Fractions use summed eligible error increments divided by summed eligible received increments. A zero denominator is unavailable. A changing channel population can make otherwise valid totals incomparable. |
| Coverage and saturation | Capture gaps bound missing observation time, with no implied count of lost modem messages or services affected. The coverage tool distinguishes missing, invalid and empty logs and compares adjacent line multisets. A zero-overlap replacement at the assumed export limit flags possible censoring. Neither exported capacity nor overlap establishes completeness. |
| Time and service correlation | Preserve capture UTC, modem event time, first observation and the original time provenance of external sources. Clock regression, rounding, unknown measurement windows and alert delays limit alignment. An RF or error observation spans samples. Gateway alerts and independent probe measurements have their own clocks, cadence and coverage. Timing can support an association, with causal and service-impact claims requiring corroboration. |

Source and behavior references are in [offline analysis](analysis.md),
[supplemental archives](project-status.md#supplemental-archives) and
[telemetry timing](telemetry-notes.md#phase-11-watchdogs-and-capture-gaps).

### Recorded datasets for controlled analysis

This inventory reflects the original planning review. The acceptance
records below describe subsequent authorized uses and their limits.

| Recorded evidence | Suitable use and access qualification |
|---|---|
| December 16 Incident 001 frozen input | Primary pilot. The recorded snapshot has 3,175 complete observations over about 19 h 38 min. Retained evidence includes checksummed reports, logs, provenance and dashboard captures. Later codeword, event and coverage replays used the same input. The redacted gateway CEF extract is separate corroborating evidence. Reconfirm the private input and manifest before any authorized replay. [Incident evidence](incidents/2026-12-16.md#evidence-dataset) |
| December 16 completed UTC archive and recorded December 17 rollover prefix | Useful for a later two-day replay and plain/gzip equivalence check. Historical validation recorded 3,448 December 16 records and 2,564 in the observed December 17 prefix, with both legacy and identified records in the latter. The December 16 gzip previously decompressed to the retained original byte for byte. Verify today's holdings and freeze a private copy before use. [Rollover evidence](project-status.md#december-17-rollover-and-session-validation) · [Compression evidence](project-status.md#historical-compression-validation) |
| December 18 overnight observation window | A comparison candidate for T3 recurrence and RF baselines. The record documents 2,054 consecutive observations in one session and a fixed archive prefix spanning part of the prior session. Availability of a separately retained raw copy remains unverified. The capture record supplies no independent service-availability measurement. [Overnight review](project-status.md#overnight-solstice-collection) |
| Synthetic tests and fixtures | Reusable coverage of reader, RF, counter, event and coverage edge cases. Use generated fixtures for cross-file, supplemental, ambiguous-order and corruption cases before requesting historical verification. Recorded late-file routing has synthetic evidence. A historical late-file dataset was not established by this review. [Analysis tests](analysis.md#environment-and-tests) |

Any additional archive inventory, retained prefix or comparison dataset
requires a separate authorized review. A clone contains documentation
and synthetic tests. Keep raw input, run manifests and derived results
in private storage.

## Prioritized products

| Priority | Product | Diagnostic value and evidence boundary |
|---|---|---|
| First report | Capture and rolling-log coverage | Show the observed span, gaps, usable adjacent pairs, log availability, parsing and timestamp exclusions, and possible saturation. Qualify zero observed events by coverage. An uncovered period carries no event or service conclusion. |
| First report | SC-QAM RF and codeword health | Report per-frequency downstream power/SNR and upstream transmit power distributions with sample counts and observed availability. Show downstream corrected and uncorrectable increments, per-second rates for eligible intervals and received-denominator fractions. Flag unavailable denominators and dissimilar reference populations. RF readings are modem observations. Counter errors do not measure IP packet loss. |
| First report | DOCSIS event activity | Count and group observed events by type and severity and group structured events by reported channel and profile where present. Highlight T3/T4, synchronization and ranging-related events. Distinguish initial carry-in from in-window activity, and make event-rate denominators explicit. An event channel ID needs corroborated mapping before joining to an RF slot or frequency. |
| After reliable replay and batch deduplication | Daily comparisons, longitudinal RF and incident views | Use per-channel distributions, availability or observed bonding changes, codeword coverage and fixed reference populations. Compare like channel plans and calibration periods across days. Show regime changes and anomalies as candidates. Use modem uptime decreases and event transitions to flag restart/recovery candidates. Incomplete channel tables, repeated failure messages and changing log coverage limit inference. |
| After field and identity checks | OFDM/OFDMA profile views and event clustering | Use OFDM/OFDMA presence and explicit profile IDs as observations. Validate whether the source reliably represents active profile state before claiming profile transitions. Compare bursts using marked time windows, stable channel identity and coverage. Counts, temporal clustering and candidate sequences have support. Episode pairing, elapsed outage duration and recovery rates remain unqualified by the existing study. [Sequence feasibility](findings/2026-12-16-docsis-event-sequences.md) |
| After source alignment and replay | Service correlation, dashboards and alerts | Juxtapose RF, codeword intervals, DOCSIS and independent probe or gateway evidence. Use minute-scale incident views, daily summaries and longer coverage-qualified trends. A live alert needs fresh inputs, tested persistence and hysteresis, suppression during known maintenance or stale coverage, and offline tests of false positives and recovery. Missing telemetry needs its own status. |

## Incremental roadmap

[Archive preparation](#archive-preparation-acceptance) and
[observation replay](#observation-replay-acceptance) are accepted with
qualifications. The [multi-archive report](#multi-archive-report-requirements)
completes the accepted replay work. The single-file report remains available.

| Increment | Deliverable and acceptance boundary |
|---|---|
| 1. Frozen-window report | **Accepted and closed on December 26.** One invocation creates a coverage-qualified connection-health report, two figures and a completion record. Synthetic and historical verification passed. [Acceptance record](#first-implementation-increment--frozen-window-connection-health-report) |
| 2. Deterministic multi-archive replay | **Increment 2.2 closed with qualifications.** Reconcile explicit frozen bases, equivalent copies and supplements, retain provenance and qualify continuity before computing intervals. Synthetic coverage includes rollover, redundant and conflicting copies and late arrivals. The [historical check](analysis-integration.md#historical-acceptance-gate) validates global suppression and separate local measurements in one window. |
| 3. Batch DOCSIS occurrence reconciliation | **3A, 3B.1, [3C.1](analysis-occurrences.md#increment-3c1-checkpoint), [3C.2](analysis-occurrences.md#increment-3c2-verified-replay-integration) and [3C.3](analysis-occurrences.md#increment-3c3-integrated-verification) accepted with qualifications.** [3D closed with qualifications](analysis-historical-3d.md#operator-acceptance). 3E closed with qualifications. 3F.1 accepted with qualifications. |
| 4. Daily and longitudinal summaries | Use replay and batch-deduplicated occurrences, with one explicit reporting zone or UTC, coverage per bucket and a report revision for newly incorporated late records. Establish references from reviewed baseline windows. Add linked incident views at minute and hourly scales, with profiles and trend comparisons only where comparable. Replays of the same input produce stable summaries. Partial days and changed reference populations remain visible. |
| 5. Persistent normalized analytical state | Carry forward batch observation provenance and event identity, then define durable checkpoints and late-data revisions. Keep derived state rebuildable and versioned. Require rerun idempotence and equivalence to batch replay on retained archives. Evaluate a local normalized store when queries, volume and correction behavior justify one. |
| 6. Historical external-source correlation | Import a bounded, authorized static gateway CEF or probe extract separately. Preserve event, receipt and measurement-window times where available. Accept aligned, offset and missing-source fixtures. Reconstruct the recorded Incident 001 ordering with explicit uncertainty and plausible alternative explanations. Offline correlation can proceed in parallel with persistent state if both reuse a frozen time/provenance contract. |
| 7. Incremental processing | Process explicitly released data, track replay positions and revisions, and handle appended supplements, missed runs and restarts. For the same input, match full replay after restart or a late arrival. Live production scheduling depends on archive access and safe handoff. It is outside the offline increments. |
| 8. Metrics, dashboards and alerting | Choose publication and UI boundaries after reporting cadence and metric definitions stabilize. Track enough history to evaluate persistence, hysteresis and suppression before delivery. Replay known incidents, noise and gaps and test maintenance, data freshness, repeated alerts and clear transitions. Report false positives and evidence gaps before enabling external notification. |

### Archive preparation acceptance

The operator accepted Increment 2.2A after independent review. The
[archive preparation library](analysis.md#explicit-archive-preparation)
verifies explicitly selected offline inputs, reconciles equivalent base
representations and keeps supplements separate. Each source supports
repeatable traversal with original record bytes and source positions.

The implementation checkpoint recorded 142 passing analytical tests
(114 existing and 28 replay cases) and 1,158 passing application and
deployment synthetic tests. Closeout reused those results. The new
same-size mutation test passed independently and again in the **29 passing
replay module tests**. With filesystem metadata checks disabled after
preparation, the final SHA-256 comparison detected the changed source
and blocked successful context exit.

Acceptance includes the [resource, verification, iteration and gzip
qualifications](analysis.md#snapshot-and-temporary-storage). Resource
limits and the remaining supplementary tests are deferred.

### Observation replay acceptance

**Increment 2.2B was accepted with qualifications** after independent
review and supplementary mathematical verification. The
[logical observation replay library](analysis.md#logical-observation-replay)
reconciles observation identities, retains source positions and uses
physical source order and session sequences to qualify adjacent pairs.

| Verification stage | Recorded evidence |
|---|---|
| Initial implementation | 174 isolated analytical tests passed, including 31 new observation replay tests. |
| Supplementary verification | Four targeted tests passed (one extended and three new). All 34 observation replay tests then passed, including those four. The combined analytical suite was not rerun after these additions. |
| Documentation closeout | No tests were run. The 1,158 application and deployment test passes remain prior evidence. Native acceptance remains 152 PASS, 10 NOT_RUN and zero failures across 162 records. |

The [synthetic ordering checks](../tests_analysis/test_observation_replay.py)
covered all 24 priority assignments for each of the 64 subsets of
increasing-index edges on four vertices. These 1,536 combinations
covered all 543 labeled four-vertex
directed acyclic graphs. The independent oracle examined 24 permutations
per combination (36,864 candidate orderings) and retained those satisfying
the precedence constraints. It compared replay with the lowest valid
priority tuple, checked which observations changed position and intersected
directed adjacent pairs across valid orders. The intersection exactly
matched consecutive fixed endpoints. The oracle found **zero mismatches**
in replay order, ambiguity or directed adjacency.

Two five-observation fixtures and one six-observation fixture passed.
They checked tied sequences, competing observations and fixed anchors
by enumerating real observations with explicit precedence edges in place
of auxiliary vertices. Reconciliation also correctly rejected an indirect
cycle formed by collapsing an exact duplicate shared across sources.

Acquisition order is bounded by the available physical source and session
constraints. Independent sources can leave few or no eligible pairs across
a batch. Unknown device identity can eliminate legacy comparisons.
The accepted [continuity policy](analysis.md#ordering-and-continuity)
remains unchanged.

### Historical comparison coverage assessment

The separately authorized two-day assessment is complete. Reconciliation
and integrity checks passed. All observations were retained with known
device identity. Independent source chains left all batch positions
ambiguous and suppressed every global comparison. Separate single-source
replays recovered substantial candidate coverage. The assessment identified
no implementation defect or ordering counterexample.

The original assessment stopped before measurement validation. The later
[report assessment](analysis-integration.md#historical-acceptance-gate)
used the same window. Exact results, input identities and integrity
records remain private. This window cannot establish typical coverage.

### Multi-archive report requirements

**Increment 2.2 complete with qualifications.** All three
[required review stages](analysis-integration.md#approved-review-sequence-and-reuse)
of 2.2C are accepted.

1. **2.2C.1 · Accepted with qualifications.** The [acceptance record](analysis-integration.md#batch-computation-checkpoint)
   covers batch observations and globally qualified intervals. SQ-01 remains
   deferred because row order affects only the rejection label.
2. **2.2C.2 · Accepted with qualifications.** [Source-local computation](analysis.md#source-local-computation)
   supports opt-in analysis per logical source, including the
   [forced-interior exclusion](analysis-integration.md#forced-interior-exclusion).
   Both requirements are resolved. Local eligibility is independent of
   global eligibility (Q-01). Directed candidates match projected neighbors
   exactly, including suppressed boundaries (Q-02). The [acceptance record](analysis-integration.md#source-local-computation-checkpoint)
   documents the F-01 terminology correction, deferred F-02 validation,
   supplementary fixture proposals and synthetic verification limits.
   Omitting this capability requires subsequent explicit review and approval.
3. **2.2C.3 · Accepted with qualifications.** The [reporting checkpoint](analysis-integration.md#report-integration-checkpoint)
   adds a separate batch entry point, versioned schema, summaries, figures,
   provenance and completion inventory. Each supplied inventory records its
   evidence source and applicability. Local measurements, totals and figures
   remain separate for each logical source.

Share one reconciled replay plan across all analytical passes.
Apply [continuity dispositions](analysis.md#ordering-and-continuity)
before measurement eligibility checks, report exclusions and preserve
uncertainty about first observations. Keep presentation ordering separate.
Use one [fixed downstream SC-QAM reference](analysis-integration.md#fixed-downstream-sc-qam-reference)
and report [measurement coverage by stage](analysis-integration.md#codeword-measurement-accounting).
Keep the existing transition gap rule. Default reports retain DOCSIS
sightings. Version 2 adds opt-in candidate reporting.

The [synthetic resource measurements](analysis-integration.md#synthetic-resource-measurements)
cover computation only. The [bounded report measurements](analysis-integration.md#bounded-report-measurements)
include serialization, figures and artifact verification. Neither establishes
production resource limits. The [historical assessment](analysis-integration.md#historical-acceptance-gate)
passed with qualifications. Separate source measurements proved useful
despite complete global suppression. Successful historical global counter
comparisons, modern cross-midnight sessions and supplemental archives remain
unverified. Further historical work requires separate authorization.

**Increment 2.2C publication requirement.** A multi-archive report may
publish `complete` only after the replay context exits successfully,
including final source and spool verification and spool cleanup. Any
failure during verification or cleanup must prevent successful publication,
even if all report artifacts already exist. If requested source-local work
cannot finish, the run must fail without falling back to batch-only output.

### Batch event semantics

Independent review found no blocking issues in the 3A evidence extractor.
The [acceptance record](analysis-occurrences.md#3a-acceptance) carries
forward Q-3A-01 on mutable device-clock values and Q-3A-02 on private
content handling. [Version 1](analysis-occurrences.md#version-1-reconciliation-policy)
counts maximum eligible simultaneous multiplicity, withholds UTC attribution
for homogeneous ambiguous folds and quarantines conflicting interpretations.
The [3B.1 acceptance record](analysis-occurrences.md#acceptance-of-increment-3b1)
distinguishes independent reproduction of the reference-model aggregates
from the prior 304 passing analytical tests. Acceptance covers the standalone
engine. Historical applicability and resource requirements remain unverified.
The multi-archive report continues to count sightings including repeats.

The operator approved [3C-P01 through P06 and Q-3C-01 through Q-3C-03](analysis-occurrences.md#approved-3c-decisions)
and the [three-stage sequence](analysis-occurrences.md#approved-review-sequence).
The operator accepted [3C.1](analysis-occurrences.md#increment-3c1-checkpoint)
with qualifications. Independent execution of the standalone candidate
matched the subset oracle in both 512-case populations. The
[verification record](analysis-occurrences.md#standalone-synthetic-results)
distinguishes that comparison from the 325 earlier Codex analytical passes.
Threshold times describe recorded captures within a batch. They cannot
identify individual occurrences or establish acquisition order.

The [accepted 3C.2 integration](analysis-occurrences.md#increment-3c2-verified-replay-integration)
shares one verified replay, one reconciled observation plan and one
log measurement per point across health and occurrence computation.
Independent source and fingerprint review found no blocking defects.
Codex previously ran the 15 focused tests and the full 340-test isolated
analytical suite. All passed.

**3C.3 is ACCEPTED WITH QUALIFICATIONS** following independent review in
ChatGPT. Codex ran the initial and supplemental cycles. Both confirmed
compatibility with ordinary analysis and both reports. The checks for
private evidence retention passed, and mutations of synthetic sources
and spool contents prevented successful return.

The [bounded assessment](analysis-occurrences.md#bounded-synthetic-measurements)
found no additional spool, record decoding or log measurement. Existing
reconciliation checks repeat timestamp resolution for eligible inputs.
All 48 process populations, invocation counts, spool allocations and
retained-result size estimates matched exactly on repeat. Production
sizing and historical applicability remain open.

The [approved 3D selection strategy](analysis-historical-3d.md#selection-and-existing-evidence)
covered a fixed prefix and the accepted 2.2 rollover window with verified
boundaries and controls. That window exercised global suppression and
separate local measurements.
Successful global counters, a modern session across UTC midnight and
historical supplements remain unverified. Additional selections require
separate decisions. The [acceptance gates](analysis-historical-3d.md#decision-gates)
distinguish exact numerical agreement from diagnostic usefulness.

The following remain longer-term verification goals.

- Preserve original positions, observation-local time evidence and simultaneous
  multiplicity across bases and supplements. A day or file boundary alone
  cannot establish a new event. Keep independent acquisition chains distinct.
- Preserve the 3E attribution of each resolved candidate once to its
  reconstructed event-day bucket.
  Keep capture-based evidence separate from reconstructed event time.
  Mark initial membership, carry-in and unresolved times independently.
  Order observations only where the input supports it. Do not silently
  split or join uncertain histories across gaps, device identities or clock
  discontinuities. If the same line could represent a new occurrence,
  report the ambiguity and qualify the count.
- Replaying the same manifest reproduces the same counts and provenance.
  Adding a late supplement produces a new batch revision and recomputes
  candidate counts and capture evidence across the full selection.
  Test overlapping midnight logs, simultaneous identical lines, late and
  out-of-order supplements, duplicate archive copies, ambiguous DST timestamps,
  missing days and a modem change. Reconcile bucket totals to the batch
  with carry-in and unresolved records accounted for. Daily and longitudinal
  event totals remain gated on these checks.

### Dependencies and open decisions

- Historical execution requires an authorized, immutable input and a private
  output location. Analysis uses the existing separate pandas, NumPy and
  Matplotlib environment. Archive, collector and deployment code remain
  independent.
- Confirm UTC versus display timezone, the reference RF population,
  comparisons spanning real day boundaries, and how to report days with
  uncertain ordering. Choose fixed population and gap semantics before
  comparing days. Keep parameters and exclusions in each report's provenance.
- Decide persistent event identity and correction policy using replay
  examples. Establish what late-data revision means before selecting storage
  or an exporter. CSV, Markdown and PNG are sufficient for initial delivery.
  Database, metrics and interactive visualization choices remain open.
- External correlation depends on independent service observations and
  provenance for their clock and measurement interval. NUT or gateway
  records can add context when available. They are unnecessary for the
  initial RF and event report. Live ingest and delivery are separate from
  historical analysis and remain independently authorized.

## First implementation increment · Frozen-window connection-health report

**Disposition.** Accepted and closed on December 26, 2026, after
114 passing isolated analytical tests, independent synthetic numerical and
visual review, and controlled replay of the frozen Incident 001 archive.
The replay matched all 31 retained RF groups, fixed-reference codeword
comparisons, DOCSIS classifications and rolling-log coverage. After the
presentation corrections, the historical JSON summary matched the original
byte for byte, both summaries matched the completion manifest, and both
figures passed independent visual review. The original replay artifacts
were retained. [Usage and verification](analysis.md#frozen-window-connection-health-summaries)

**Scope.** The offline command in `analysis/` takes one explicit,
immutable uncompressed JSONL input, one new private output directory,
the event timezone and an optional fixed downstream SC-QAM reference
frequency set. Report only the observed span, even when the input occupies
part of a day. Default the maximum interval gap to the existing 60 seconds
and the exported-log capacity assumption to 20, with both settings printed.
Use the existing derived reference rule when no fixed set is supplied
and visibly report an empty reference as unavailable. No source
materialization, recompression or archive modification is needed.

**Reuse.** Use one `ArchiveSnapshot` for every pass. Reuse
`rf_statistics.read_archive` and its existing active-channel rule,
`codeword_errors` snapshot and pair eligibility and exact-integer counter
math, `docsis_events.extract_events` and its timestamp and multiplicity
rules, and `docsis_log_coverage.analyze` for log and continuity evidence.
Use existing plotting conventions. Make small extractions from current
analysis functions only where needed to reuse computed results. Avoid
parsing console output or importing incident-specific plot windows.
Preserve existing analysis CLI behavior and output.

**Deliverables.** Write `health-summary.md`, a private machine-readable
`health-summary.json`, `rf-overview.png`, `codewords-and-events.png`
and `report-status.json`.
The RF plot separates downstream power/SNR and upstream power scales. The
combined timeline shows eligible codeword intervals and gaps, with distinct
labels and markers for reconstructed DOCSIS event time and first-observation
capture time. Both share the UTC display axis. Mark ambiguous reconstructions,
and report unresolved-time exclusions without inventing plotted timestamps.
The summary includes provenance (input digest,
byte boundary, revision, timezone and settings), first/last and min/max
capture times, observation and gap counts, per-frequency RF distributions
and observation counts, reference-comparison and rejection counts, received,
correctable and uncorrectable totals and ratios, and observed event and log
coverage summaries. Counts distinguish carry-in and in-span events when
event timestamps permit. Numeric rates, when shown, state their
denominator. Time-normalize per-interval codeword increments by actual
eligible elapsed seconds. Missing measurements stay unavailable. An empty
input produces an explicit unavailable report. A malformed complete record
fails without publishing a successful summary.

**Completion contract.** Start in a fresh private directory with a
machine-readable `in_progress` disposition. Set `complete` atomically only
after all analysis passes and the expected artifacts are finalized. Include
the output inventory and provenance in the final status, and exit successfully
only after that status is published. A completed report may contain unavailable
measurements or an empty observation span. On a handled pass or output
failure, exit nonzero and record `failed` and a sanitized failing stage if the
status can be written. An absent, unreadable or `in_progress` status means the
report is incomplete. Readers require `complete` and a matching output
inventory before treating the summary or charts as final.

**Acceptance checks completed.**

1. Synthetic fixtures exercise empty and partial windows, an incomplete
   tail and a malformed complete line, valid zero counters, zero progress
   with positive errors, a gap, a counter decrease or reassignment, repeated
   events, missing and empty logs, and an ambiguous or unresolved event
   timestamp. Verify input bytes remain untouched, output uses a fresh
   directory and the reported JSON and charts use the same byte boundary.
2. Assert sums and denominators directly rather than against printed
   summaries. Show missing intervals as gaps, reconcile complete, partial
   and unavailable reference counts, and keep event observations with
   uncertainty distinguishable from healthy or unavailable time. Check the
   two event-time bases with a known observation lag. Inject a failed late
   pass and failed output publication after earlier artifacts exist.
   Neither may leave a complete disposition. Test that an interrupted run
   with an in-progress marker is rejected and an empty successful run is
   distinguishable from a failed run. Existing
   analysis CLI output and semantics pass their regression checks during
   implementation.
3. After explicit approval, run on a verified private copy of Incident 001
   using the original fixed reference set and recorded settings. Reconcile
   3,175 snapshots and 3,174 pairs, with 3,168 complete, 3 partial and 3
   unavailable. The largest fixed-reference uncorrectable burst must match
   the recorded 83,123. Verify the event summary against the previously
   reported full-input counts using the same inclusion rules, and check
   log-coverage totals against the prior coverage replay. Inspect both
   graphics for readable labels, missing-data boundaries and correct UTC
   axes. Keep the input, reports and replay evidence private. [Codeword
   reference](analysis.md#incident-001-operational-validation) · [Log coverage
   replay](analysis.md#incident-001-coverage-replay)

**Original planning estimate.** About 1–2 focused development days for composition, figures,
synthetic checks and review, plus a controlled replay once the frozen input
is authorized and available. Reuse of callable results is the main
implementation uncertainty.

**Exclusions.** Multi-file replay, gzip and supplemental ingest, continuous
or scheduled reporting, persistent event identity, new RF or event
classifiers, gateway ingestion, dashboard or alert delivery, and changes to
the collector or deployment environment.

### Deferred analytical enhancements

- Incident-specific zoom and synchronized timelines.
- DOCSIS event-density views grouped by classification.
- Visual encoding of coincident event multiplicity while preserving
  distinct event and first-observation times.
- Improved long-duration coverage views for short gaps and incomplete
  comparisons.
- Per-frequency RF visualization and RF regime-change detection.
- Investigation of reported SNR semantics, including negative SC-QAM
  readings and zero OFDM readings. Preserve the raw reported field values.
  Physical meaning, calibration and any transformation require supporting
  evidence.
- Cross-source correlation with gateway CEF evidence, accounting for
  clock provenance and source coverage.

These are future capabilities beyond the accepted single-archive report.
