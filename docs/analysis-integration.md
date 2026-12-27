# Increment 2.2C · Multi-archive health report design

**Design approved with minor clarifications incorporated.**
[Increment 2.2C.1](#batch-computation-checkpoint) is accepted with
qualifications against published design revision
`062fbbc5c322968b51c4a191c9db95e405d5d211`.
[Increment 2.2C.2](#source-local-computation-checkpoint) is also accepted
with qualifications. The operator accepted [2.2C.3 reporting](#report-integration-checkpoint)
and **closed Increment 2.2 with qualifications** after supplementary
independent review and the [bounded historical assessment](#historical-acceptance-gate).
The [single-file report](analysis.md#frozen-window-connection-health-summaries)
still takes one frozen, uncompressed input. Accepted analytical policies
remain unchanged.

## Evidence and decision

**Verified.** In the separately authorized two-day coverage assessment,
archive reconciliation and integrity checks passed. Replay retained all
observations and device identity was available throughout. The sources
formed independent chains. Every position could vary and every batch
pair was suppressed. Running the accepted policy on each source separately
recovered substantial candidate coverage. No mathematical counterexample
or implementation defect was found.

That first assessment stopped before measurement validation. The later
report assessment demonstrated useful local measurements in the same
window. Neither assessment establishes typical coverage across windows.
Input identities, exact measurements and supporting evidence remain private.

**Approved scope.** Every successful report must show observation summaries
and actual batch coverage. Increment 2.2C provides opt-in source-local
analysis. An empty batch interval panel stays empty even when a local panel
has measurements. The accepted global ordering and continuity policy
remains unchanged.

## Four analytical domains

| Domain | Evidence and unit | Permitted interpretation | Boundary |
|---|---|---|---|
| Batch observations | One reconciled logical observation with its full source membership | Sample distributions, channel presence, observed log contents and capture UTC bounds | A sample count gives no duration or continuity guarantee. Retain unknown device status and qualify mixed identity coverage. |
| Global intervals | Consecutive observations in the accepted batch replay, with the right endpoint's continuity disposition | Only `session` and `legacy_local` pairs can reach subsequent measurement checks | A deterministic tie-break supplies no adjacency evidence. Keep every suppressed pair and its reasons. |
| Source-local intervals | Consecutive distinct observations in one logical source's physical order, under the separate rules below | Changes between endpoints observed in that source, conditional on local evidence | Other sources may have sampled inside the interval. No inference of uninterrupted capture, global adjacency or batch totals. |
| Chronological presentation | `presentation_order()` over capture UTC with replay order for equal times | Plot points, ranges and already qualified intervals | Sorting must never create pairs, repair clock order or select a historical first observation. |

The accepted global disposition `legacy_local` already requires globally
fixed positions. It remains a **global** result. Use a separate domain
field even where the same two observations qualify in both views.

## One plan and explicit pair interfaces

1. Accept explicit paths, expected UTC range, private temporary and output
   locations, timezone, maximum comparison gap, assumed log capacity and
   optional fixed reference frequencies. Preserve the single-file CLI and
   schema. Use a separate batch entry point and versioned result schema.
2. Enter [prepare_archives()](analysis.md#explicit-archive-preparation)
   once. Call [reconcile()](analysis.md#logical-observation-replay) once.
   A conflict in bytes, known devices, session ownership or ordering fails
   the whole run before any local analysis. All passes use this plan.
3. Expose a repeatable observation view keyed by batch ID, observation
   policy version and replay index. Supply capture UTC, qualifications,
   every source position and on-demand access to the verified envelope.
   Use the logical archive identity (UTC day, role, decoded length and
   digest) for source keys. File paths and selected representations belong
   only to private provenance.
4. Expose separate global and per-source pair iterators. Each candidate
   carries domain, policy version, optional source key, directed endpoint
   indexes, endpoint source memberships, timestamps, signed elapsed time,
   one continuity disposition and all reasons. Keep global ambiguity and
   pair relationship visible on local rows. Product validators add their
   own status and reasons without mutating continuity.
5. Consume candidates **before** filtering invalid samples. End a run or
   reset comparison state at each applicable exclusion. Never join the
   survivors across an intervening row. Pass only materialized measurements
   and qualifications to renderers. Finish all spool reads in context.

### Source-local policy

Project the reconciled observations onto **every** contributing logical
source using `Observation.positions`. Order by original line within each
source. A verified plain/gzip pair contributes one chain. A base and a
supplement contribute two, with no synthetic edge between their ends.
Collapse consecutive copies of the same reliable node, retaining all
positions. A nonconsecutive return to that node already contradicts source
order and fails reconciliation. Keep unkeyed repetitions as distinct
observations with their possible-duplicate flags. Never deduplicate on
timestamp, payload, frame or stream.

Reuse the endpoint tests underlying [batch continuity](analysis.md#ordering-and-continuity)
through a shared predicate with regression coverage. The global
`_continuity` combines [endpoint_reasons](../analysis/observation_replay.py)
with ambiguity and primary source positions. Calling it on a projection would lose useful local
pairs or misidentify shared membership. Keep local decisions in a
separately versioned policy. Never clear `order_ambiguous`, overwrite
the global disposition or rerun reconciliation on a subset for reporting.

| Local check, in order | Required action |
|---|---|
| Membership and identity | Require consecutive nodes in the named source and known matching devices. Suppress a supplied collector or session change. Preserve unknown device evidence even inside an identified session. |
| Capture evidence | Accept two legacy endpoints within that source, or require the same session and consecutive positive sequence numbers. A missing collector alone is allowed under the accepted session rule. Suppress mixed legacy/modern pairs, missing session or sequence, sequence ties and jumps. A reverse sequence within a source is a reconciliation conflict. |
| Intervening evidence | Suppress a pair if another real observation must occur between its endpoints. If another observation merely *could* intervene, retain that uncertainty on any local result. Never claim global adjacency from a local pass. |
| Time and product | Suppress equal or regressing timestamps. Record over-limit separation before rejecting it for delta calculations. Apply existing product checks to the immediate endpoints, including uptime, channel assignment and counter validity where applicable. |

### Forced-interior exclusion

Use the accepted constraint graph during planning. For a local edge
A → C, suppress the local comparison if a real observation B must follow
A and precede C. Ignore bookkeeping vertices as
observations. The public replay descriptors alone cannot distinguish a
forced interior observation from an arbitrary interleaving. Expose the
result of this check through the planning interface without
changing global order. A UTC point between endpoints or a chosen replay
index alone cannot establish this condition.

Number each source's chain and propagate the latest reachable
source predecessor forward and the earliest reachable source successor
backward through the graph, including auxiliary vertices. For each real
node outside that chain, consecutive bounds identify the local pair it
must interrupt. The chain's own ordering makes those bounds sufficient.
If either bound is missing or the bounds are not consecutive, that node
cannot witness a forced interior for a consecutive pair in this chain.

For S logical sources, V graph vertices (including auxiliary vertices)
and E graph edges, two passes per source cost **O(S(V + E))** in general.
Reuse O(V) scratch space across sources in addition to the shared O(V + E)
graph. Store affected pair indexes separately. No all-pairs reachability
matrix is required. This estimate covers the exclusion check alone.
See [verification and resource evidence](#forced-interior-and-resource-verification).

### Overlap and accounting

Use the directed pair of logical observation keys to compare views. Count
it once per source and once at most in global replay. Record whether it
is also a global candidate, its global disposition if present, and which
other sources contain that local pair. A local pair absent from the
chosen global neighbors has no global disposition. Do not borrow the
right endpoint's disposition for a different left endpoint.

In 2.2C.3, distinguish endpoint membership from comparison multiplicity.
`shared_source` counts candidates whose endpoints share at least one
source, including suppressed candidates. Every local pair shares its own
source. Use `local_sources` to list the chains in which that directed pair
is adjacent. Use `pair_overlap` to compare continuity-eligible memberships
and distinct directed pairs before product validation.

| Synthetic configuration | Required result |
|---|---|
| Independent chains A → B and X → Y | No global interval. Both local pairs may pass their own checks. A different valid interleaving cannot change local results. |
| Base and supplement both contain keyed A → B | One pair in the reconciled two-node batch. Each local view can show its membership. No addition of the two values. |
| One source contains A → C with consecutive session sequences. Another contains the same keyed anchors with a legacy B between them. | Suppress local A → C for the forced interior B. The two mixed-identity pairs also fail their own checks. |
| Independent eligible windows overlap in UTC or share one endpoint | Preserve source labels and original endpoints. Matching duration, time overlap or a shared endpoint cannot identify duplicate counter increments. |

Keep local totals, rates, fractions, peaks and durations separate **per
source**. Never sum or splice them across sources or into global results.
For diagnostic coverage only, count distinct eligible directed pairs in
the union of local sets minus the eligible global set. Report shared and
global-only pairs separately. This is a count of candidate comparisons,
not extra measured time or distinct errors. Never divide that difference
by global candidates as if all local pairs were global neighbors.

## Reporting contract

### Populations and missing data

Retain the [replay inventory](analysis.md#replay-provenance-and-cost).
Reconcile physical records minus redundant representations to prepared
records, then subtract extra reliable copies to get logical observations.
Show duplicate groups, possible duplicates, known and unknown devices,
capture identity classes, session and collector populations, fixed and
variable positions, expected and unselected dates, ignored tails and
known prefix limitations. Date selection alone cannot prove a full day.

For each interval domain with **N** observations, candidate pairs **P** equal
`max(N − 1, 0)`. For a local source use its projected distinct nodes.
Exclude the initial observation from pair counts. Reconcile eligible
**E** plus suppressed to **P** and report **E/P**. For each product show
valid **V**, rejected **E − V**, **V/E** and **V/P**, with the unit and
denominator. Count a rejected pair once even if several reasons apply.
Show reason frequencies separately. Partition global pairs into endpoints
sharing at least one logical source versus disjoint memberships. Count
shared-source pairs once in this partition.

| State | Example and encoding |
|---|---|
| Measured zero | A valid complete comparison found zero errors. Store numeric 0. Zero eligible out of positive P is also a defined coverage result. |
| Unavailable | No complete comparison, empty reference, undefined ratio or zero denominator. Store null with reason. Empty and singleton inputs have P = 0 and undefined comparison coverage. |
| Excluded | A present candidate failed continuity or product validation. Count its disposition and reasons. Emit no invented measurement. |
| Unobserved | An unselected date, missing sample or absent log offers no evidence of what occurred. Preserve that status separately from a valid empty log. Never zero-fill. |

### Product boundaries

| Product | Required computation and interpretation |
|---|---|
| RF distributions | Batch observations once each. Use locked positive frequencies by channel type. Keep distinct observations, channel rows, duplicate rows and separate valid power and reported SNR counts. Preserve supplied values and units. No physical SNR inference. |
| Channel availability | Show observed active presence per type/frequency over all logical observations as sample coverage. Separately report active, confirmed inactive or absent, and unknown counts. Use active divided by known states for measured availability. Neither fraction establishes service availability or duration. |
| Channel transitions | Compute channel states and upstream vectors per observation. Count changes only over qualified global or separately labeled local pairs with usable comparable states. Break runs on suppression, invalid vectors, reassignment affecting comparison or excessive gaps. Show changes per valid pair and observed run spans. A changed assignment may itself be reported as a state change. |
| Codewords | Use the same fixed downstream SC-QAM reference across both interval domains. Classify each continuity-eligible pair as complete, partial or unavailable. Only complete pairs contribute to reference totals, rates, ratios and peaks within that domain. |
| Capture coverage | Show sample counts, UTC extrema and replay endpoint times separately. Count long separations on continuity-eligible pairs before the measurement gap limit. Show clock anomalies and ambiguous boundaries as diagnostics. Local separations describe the named source only. No inferred missing message counts, outages or global gaps from display spacing. |
| DOCSIS log observations | Count snapshots by log status and observed nonblank lines by parsing result. Classify usable sightings with repeats explicitly included. Report reconstructed event UTC, ambiguity, out-of-span and unresolved counts separately from capture UTC. No batch occurrence totals, event rates or deduplicated delay statistics. |
| Rolling-log coverage | Measure missing, invalid, empty and populated logs over all observations. Use empty plus populated logs for capacity fractions. Compare line multisets only across qualified pairs passing log checks. Show content changes and order-only changes per valid pair. Report zero-overlap replacements among pairs with two populated logs. Flag possible saturation when the new count reaches or exceeds assumed capacity on such a replacement. Show flags per replacement and reset change timing across any break. |

### Fixed downstream SC-QAM reference

Select one reference from reconciled batch observations before interval
validation. Reuse it for global analysis and every source. Neither the
choice of local views nor counter validity may change the reference.
Record the selection method, sorted frequencies in MHz, contributing
table count, exclusions by reason and any empty-reference reason.

| Downstream table evidence | Effect on derivation and measurements |
|---|---|
| Missing field or null | Record missing data. Exclude the table from derivation. No channel state or counter endpoint is available. |
| Invalid structure or unusable channel membership | Record invalid data and exclude the table. A malformed archive record still fails replay under the existing input rules. |
| Incomplete or uncertain membership | Exclude the table from derivation. Preserve unambiguous reported rows for individual validation. Treat unreported or ambiguous channels as unknown. |
| Valid membership report | Include its set of locked, positive frequencies. A reported inactive channel or a frequency absent from a complete report is outside that active set. |

Determine membership from channel identity and state independently of
power, SNR and counter values. Require unambiguous frequency, slot and
state evidence and a complete inventory under the documented input format
or a verified channel plan before treating omissions as absence. If
completeness cannot be established, mark membership uncertain. A shorter
list, a gap in slot numbers or an unexplained empty table alone cannot
establish channel loss. Record the evidence used for this classification.
A complete report with all channels unlocked supplies an empty active set.

By default intersect the active sets of **only** the valid membership
reports. No contributing tables, a valid empty active set or nonempty
sets with no common frequency yield an empty reference. Report which
case occurred. Never substitute a union or a source-specific reference.
An explicit nonempty set of distinct, finite, positive MHz values overrides
derivation, including when no table qualifies. Reject invalid configuration.
Keep requested frequencies even if never observed. The override supplies
no missing evidence and waives no measurement check.

### Codeword measurement accounting

Count each stage separately for the global domain and each requested
source. Here P and E are candidate and continuity-eligible pair counts,
and R is the number of fixed reference frequencies. A slot in this
accounting is one pair and one reference frequency.

| Stage | Count | Interpretation |
|---|---|---|
| Potential | P × R | All reference opportunities before continuity checks. |
| Continuity eligible | E × R | Excludes (P − E) × R suppressed slots. No measurement has yet been validated. |
| Reaching channel validation | Q × R | Q eligible pairs pass elapsed-time, maximum-gap and uptime checks and have inspectable endpoint tables. Record (E − Q) × R pair-level exclusions separately. |
| Valid | K | Count successful frequency comparisons, including those on partial pairs. Record Q × R − K per-frequency failures. |

Apply the [existing rejection order](analysis.md#eligibility-and-rejection-order)
for time and uptime. Missing or wholly unusable endpoint tables block
the pair. For inspectable tables check every reference frequency, including
unknown membership, unlocked channels, missing or ambiguous slots,
reassignment, invalid counters and decreases. Preserve separate reasons
for unavailable evidence and reported absence. Never repair resets,
infer wraps or bridge failures.

Report K/(P × R) for overall slot coverage, K/(E × R) for coverage after
continuity and K/(Q × R) for the success rate among checked slots.
For one frequency use its own valid count over P, E and Q respectively.
Every zero denominator yields null. When R is zero all slot counts are
zero, all reference measurements are unavailable and no pair qualifies
as complete.

Partition E into complete (R positive and all R valid), partial (some
but fewer than R valid) and unavailable (none valid, including pair-level
exclusions). Report complete pairs over P and over E. Keep suppressed
pairs outside this partition. Per-frequency results retain valid increments
on partial pairs with their own counts and elapsed seconds. Never use
partial pairs to fill a complete-reference aggregate.

In a synthetic example with P = 5, E = 4, Q = 3 and R = 2, the first three stages
contain 10, 8 and 6 slots. If the checked pairs have 2, 1 and 0 valid
frequencies, K = 3. One pair is complete, one partial and two unavailable.
Only the complete pair contributes to the reference total.

### Counter arithmetic and time semantics

Sum exact received, correctable and uncorrectable increments on complete
pairs. Divide each interval increment by its actual positive elapsed
seconds. Divide summed errors by summed received increments over the same
pairs. Keep per-frequency comparisons separate from complete-reference
aggregates. Flag errors without received progress and leave zero-denominator
fractions unavailable. These fractions do not measure IP packet loss.
Report the largest uncorrectable **increment**, its endpoints, duration
and rate. Retain the first such pair in domain order on ties. Show zero
if complete comparisons all measured zero and null if none were complete.
Report summed eligible and valid seconds as sampled interval durations.
Clock reversals can cause UTC overlap, so these sums cannot establish
wall-clock coverage.

**Time semantics.** Plot each log sighting at capture UTC and any usable
reconstruction in a separate lane. Repeated sightings remain visible as
such. Mark ambiguous local times and unresolved timestamps. The earliest
capture UTC containing a line and the first row selected by replay can
differ. Neither establishes the first observation of a distinct occurrence.
Leave occurrence-level first-seen time, initial carry-in assignment and
cross-archive reconciliation to [Increment 3](analysis-roadmap.md#batch-event-semantics).

## Approved review sequence and reuse

| Checkpoint | Scope and interface boundary | Review gate |
|---|---|---|
| 2.2C.1 · Batch computation | Expose observation rows and qualified global candidates from one plan. Return structured results and exclusion counts without a new report command. | Independent populations reconcile. A fully suppressed batch still returns useful observation products. Existing single-file outputs remain compatible. |
| 2.2C.2 · Source-local computation | Add the reviewed source projections, forced-interior check, local policy and pair membership accounting. Reuse product validators behind explicit domain selection. | Show local independence from tie-breaking, separate denominators and unchanged global results with local analysis enabled or disabled. |
| 2.2C.3 · Report integration | Deliver the separate batch entry point, versioned summaries, figures, provenance and completion inventory. Include clearly labeled per-source sections and figures whenever requested. | Demonstrate artifact integrity, visual clarity and failure behavior, followed by separately authorized historical validation. |

**2.2C.1 was an intermediate computation checkpoint.** Acceptance of
2.2C also required source-local computation and report integration.
Users choose whether to enable local reporting for each run. Removing
the capability requires explicit review and approval.

- [RF statistics](../analysis/rf_statistics.py) currently opens a path or
  accepts an `ArchiveSnapshot`. Separate row extraction from that wrapper,
  reuse `summarize_channels` with measurement counts and expose the vector
  logic in [RF transitions](../analysis/rf_transitions.py) independently of
  its CLI. Preserve rounding and break runs for nonpositive intervals
  or gaps strictly greater than 60 seconds. Exactly 60 seconds passes
  the time check. The existing measurement and continuity gates still apply.
- [Codeword errors](../analysis/codeword_errors.py) supplies
  `snapshot`, `interval_error`, `compare`, `reference_status`, `totals`
  and `measures`. Feed explicit pairs to the validators. The current
  `frequency_population` intersects every snapshot, so classify table
  evidence before deriving a batch reference. The existing `archive_intervals`
  implicitly pairs iterable neighbors and cannot enforce the replay contract.
  Preserve both single-file interfaces.
- [Rolling-log coverage](../analysis/docsis_log_coverage.py) supplies
  `measure`, `uptime` and `compare`. Preserve its own uptime-decrease and
  endpoint rules. Scope provisional DST interpretation to the observation
  so unrelated replay choices cannot fix a fold. Reuse parsing, timestamp
  resolution and classification from [DOCSIS events](../analysis/docsis_events.py).
  The stateful `analyze` and `extract_events` loops assume a single stream.
  Keep their single-file behavior intact.
- Reuse decimal serialization, revision lookup and atomic status writing
  from [health reporting](../analysis/health_report.py) and UTC axis helpers
  from [health figures](../analysis/health_figures.py). The single-file interval
  figure cannot distinguish order suppression from incomplete references.
  Give the batch renderer explicit domain, reason and measurement fields.

## Private output and completion

Use separate `observations`, `global_intervals` and `source_intervals`
sections in JSON and Markdown. Key local sections by logical source and
distinguish disabled analysis from a computed empty result. Include input
and policy identities, physical and logical integrity metadata, parameters,
revision and dirty state, declared scope, counts, exclusions and units.
Keep raw messages, device and session identifiers out of summaries and
failure diagnostics. Keep the inventory and all outputs private.

For each supplied [verified slot inventory](analysis.md#batch-computation),
2.2C.3 must record its evidence source and applicability to the device,
channel type and selected window alongside the normalized identifiers.
Distinguish the caller's external assertion from structural table checks.

1. Create a fresh owner-only directory and atomically write `in_progress`.
   Declare the required inventory up front. Require `health-summary.md`,
   `health-summary.json`, `rf-overview.png` and `codewords-and-events.png`.
   When local reporting is requested, also require a separately titled
   interval figure per logical source, with stable inventory indexes.
   Reconcile the expected source list against the frozen inventory.
2. Render measured RF points and qualified global intervals on readable
   UTC axes. Use separate sighting and reconstructed-time markers. Distinguish
   gaps, suppressed boundaries and incomplete measurements. Avoid shading
   speculative spans across ambiguous neighbors. Label symmetric log axes,
   keep legends clear of peaks and omit numerical ticks on unavailable
   panels. Never connect across a break or substitute local marks in a
   global panel.
3. Treat all results as provisional until the replay context exits
   successfully, including final verification of every selected input and
   the spool, then spool cleanup. Verify the exact required artifacts,
   sizes and SHA-256 digests. Only then atomically replace `report-status.json`
   with `complete` and the inventory. Empty coverage may complete with
   explicit unavailable results.
4. Any analytical, rendering, verification, cleanup or publication failure
   prevents success. Return nonzero and record `failed` with a safe stage
   name where possible. Absent, unreadable, stale or `in_progress` status,
   or any inventory mismatch, leaves the report incomplete.

**Requested scope is binding.** If any requested local projection,
forced-interior check, computation, summary or figure cannot finish,
including through resource exhaustion, the entire report is incomplete.
Never retry silently in batch-only mode or drop a source. A fully computed
source with no eligible comparisons still gets an unavailable panel and
its coverage counts. Record requested and completed scopes separately.

## Verification requirements

### Batch computation checkpoint

**Increment 2.2C.1 — ACCEPTED WITH QUALIFICATIONS.** Supplementary
independent review and final diff review confirmed resolution of all four
findings. No blocking defects remain. Acceptance covers the
[batch library](analysis.md#batch-computation) for observations and
globally qualified intervals. This was the first of three required stages.

| Review finding | Accepted correction |
|---|---|
| F-01 · Ambiguous assignments | Keep reported RF rows and sample presence. Count only trustworthy states toward measured availability. |
| F-02 · Boolean readings | Exclude Boolean power and SNR from batch measurements while retaining numeric zero. Single-file numerical helpers retain their existing behavior. |
| F-03 · Counter diagnostics | Check structural defects and uncertain membership before numerical comparison. Conflicting membership cannot establish a decrease. |
| F-04 · Frequency precision | Select upstream frequencies by normalized decimal identity before conversion to floating-point labels. |

The initial checkpoint passed 28 batch tests and 205 isolated analytical
tests. After corrections, all 11 new tests passed separately, all 39
[batch tests](../tests_analysis/test_batch_health.py) passed together and
all 216 isolated analytical tests passed. Independent review and documentation
closeout used these results without running additional tests.

The following results apply to synthetic fixtures only.

| Fixture | Verified result |
|---|---|
| Independent legacy days | Four observations, three suppressed pairs, median power 2 dBmV and one T3 sighting. Global reference totals and peak unavailable. |
| Session across midnight | Two eligible comparisons over 2.5 seconds. Increments of 40 received, 3 correctable and 6 uncorrectable. Uncorrectable fraction 0.15. The first tied peak of 3 in 0.5 seconds gives 6 per second. |
| Plain/gzip twins and supplement | Seven physical records less two redundant representations and two duplicate copies leave three logical observations. Both source memberships survive. |
| Two-frequency accounting example | Ten potential slots, eight eligible, six checked and three valid. One complete pair contributes 30 received. At 387 MHz, complete and partial pairs together contribute 40 received. |
| Missing and partial tables | One active, one inactive, one confirmed absent and four unknown observations at 393 MHz. Sample presence is 1/7 and measured availability is 1/3. |
| Finalization failures | A changed source or spool fails final verification. Injected cleanup failure also prevents return of a result. |
| Ambiguous channel assignments | At 387 MHz, two of three observations reported locked rows. One state was active, one inactive and one unknown. At 399 MHz both comparisons remained valid, totaling 14 received. |
| Boolean and missing fields | Five rows yielded two valid power and two valid SNR readings. The medians were 1 dBmV and −3 dB. Boolean power broke the upstream run. |
| Conflicting membership | Both affected pairs were excluded for unknown membership even with decreasing or invalid counters. The valid pair retained 17 received and 2 uncorrectable. |
| Decimal frequency collision | A neighboring frequency with the same float representation as 16.4 MHz neither changed the exact vector nor filled its missing member. |
| Inventory and explicit reference | Missing, extra and substituted slots excluded three tables from derivation. A separate explicit 387 MHz fixture retained 12 received with either no plan or a disjoint automatic intersection. |
| Peak and log boundaries | An increment of 10 over 10 seconds outranked 6 over 1 second. Log change timing restarted after a suppressed pair. |

**Accepted qualifications**

- The caller establishes the complete inventory for each channel type
  throughout the batch. Structural agreement with [`verified_slots`](analysis.md#batch-computation)
  cannot verify that assertion. Stale or incorrect sets can produce false
  confirmed absences. [Report integration](#private-output-and-completion)
  must retain the evidence source and applicability.
- **SQ-01 · Deferred.** When competing non-active rows claim one slot,
  their order can change the rejection label. Measurement eligibility
  and numerical totals are unchanged.
- This computation checkpoint used synthetic inputs only. Production
  resource bounds remain unestablished.

### Source-local computation checkpoint

**Increment 2.2C.2 — ACCEPTED WITH QUALIFICATIONS.** Independent implementation
review and final diff review found no blocking defects or mathematical
counterexamples. Both interface requirements from 2.2C.1 are resolved.

The [opt-in library](analysis.md#source-local-computation)
uses one open `BatchView`, one reconciliation, one downstream reference,
the batch RF observations and the same log snapshots. With local analysis
disabled, replay skips the [projection planner](../analysis/source_projection.py).
When requested, the planner checks line order and record counts for all
memberships. It retains original batch indexes and one classification per
boundary. After propagation, an off-chain real observation with bounds
L and R can intervene in gaps i with L ≤ i < R. Missing bounds extend to
the corresponding chain end. Range additions mark possible gaps in
linear time. A forced witness takes precedence. Auxiliary vertices
propagate bounds but never contribute witnesses.

- **Q-01.** [LocalCandidate](../analysis/batch_health.py) applies version 1
  eligibility independently of the global labels. Its global link uses
  both original endpoint keys in order, including for suppressed pairs.
- **Q-02.** Preflight checks the inventory, every contributing point and
  the complete directed sequence before product validation.
  [measure_intervals](../analysis/batch_intervals.py) also checks count,
  endpoints, domain, source and elapsed time at its own boundary.

The 19 [analytical integration tests](../tests_analysis/test_source_local.py)
and two [oracle tests](../tests_analysis/test_source_projection.py) passed
together. All 237 isolated analytical tests passed, including the previous
216. Paired runs compared every original result field with local analysis
disabled and enabled, reversing input argument order.

| Synthetic fixture | Observed result |
|---|---|
| Two independent legacy chains | Three of three global candidates suppressed. Each source had one eligible pair. Received increments were 20 over 2 seconds and 80 over 5 seconds, respectively. Only the first log comparison flagged possible saturation. |
| Verified twins and repeated supplement anchors | Two local memberships, one distinct eligible pair shared with global replay. Both sources measured the same increment of 9. All positions survived two collapsed copies. |
| Shared anchors with an intervening row | A forced real witness suppressed the direct pair even with its timestamp outside the interval. A merely possible witness left the pair eligible under both priority orders. |
| Session across midnight | Three global eligible pairs, two shared and one global-only. Both local chains used the 387 MHz intersection. Disjoint complete inventories in a separate fixture left both local counter totals unavailable. |
| Sequence gap, excessive separation, reset and reassignment | Ten potential slots, eight eligible, six checked and three valid. One complete pair contributed 30 received. At 387 MHz the complete and partial comparisons contributed 40 received together. |
| Failures | Missing plans, dropped or reversed boundaries, planning exhaustion, a failed second source, final source or spool mutation and failed cleanup prevented successful return. |

The [independent oracle](#independent-oracle-results) covered 22,623
compatible graph and source-chain cases across all 543 labeled DAGs on four
real observations and 150 bounded auxiliary graphs. Two priorities yielded 45,246 planning
cases and 78,240 gap classifications with zero mismatches. All 20
[synthetic resource runs](#synthetic-resource-measurements) succeeded.
Independent review and documentation closeout reused the existing results
without running additional tests or benchmarks.

**Review findings and qualifications**

- **F-01 resolved in documentation.** Provenance counts complete records
  in every selected physical representation. Local `records` counts prepared
  records in that logical source before consecutive reliable-copy contraction.
  Subtract `collapsed_copies` to obtain its projected `observations`.
  A shared observation contributes to each applicable projection and only
  once to the reconciled batch.
- **F-02 deferred.** The supported `analyze_batch` interface requires a
  Boolean `source_local`. Matching validation in the lower-level `reconcile`
  interface remains a defensive improvement.
- Two nonblocking regression fixtures remain deferred. One would check a
  shared eligible local pair under global ambiguity. The other would check
  propagation through successive auxiliary vertices with shared anchors.
- The [verified slot evidence contract and SQ-01](#batch-computation-checkpoint)
  still apply. Historical validation followed at the reporting stage.
  Production resource bounds remain unestablished. Synthetic computation
  measurements cannot qualify real telemetry workloads or report rendering.

**2.2C.3 handoff.** Keep one reconciled replay plan and one fixed batch
reference. Separate batch observations, global intervals and each source's
intervals. Preserve independent eligibility, original directed endpoint keys,
[overlap accounting](#overlap-and-accounting) and separate complete-reference
and partial per-frequency results. Never sum or splice local measurements
across sources or into global totals.

The [completion contract](#private-output-and-completion) requires the exact
requested source inventory without silent fallback, separate figures and
measurements, and evidence source and applicability for each verified
inventory. Completion requires successful replay-context exit, including
final source and spool verification and spool cleanup.

### Verification across all stages

These checks define the synthetic review criteria. Historical evidence
is scoped separately in the [acceptance record](#historical-acceptance-gate).

| Synthetic fixture | Required assertion |
|---|---|
| Two independent two-row legacy days with known device and valid endpoints | Four logical observations, three global suppressions, two separately eligible local pairs. RF statistics remain populated. Global totals and peak are null. |
| One modern session spanning midnight, then a supplement | Consecutive sequences qualify across sources when globally fixed. No local pair crosses sources. Repeat with an unselected intermediate day, a sequence jump and a collector/session change. Each suppresses its affected boundary. |
| Plain, gzip and verified twins in varied argument order | Same logical keys, values and coverage. Account separately for redundant physical rows. Fail mismatched twins, orphan supplements and contradictory sequence evidence. |
| Duplicated anchors, overlapping windows and repeated unkeyed rows | Check the overlap examples above, including forced versus merely possible intervention against exhaustive small real orders. Preserve all positions and unkeyed copies. Fail conflicting keyed bytes or cycles before reporting. |
| Missing modem, missing sequence, tied sequence and conflicting known devices | Suppress affected pairs, retain unknown observations and refuse conflicting devices. No identity inheritance. |
| Equal times, regression, threshold equality and an excessive gap | Preserve acquisition evidence and UTC display order separately. No bridging, synthetic outage or duration inferred from the sort. Test valid rows on both sides of each break. |
| Missing, malformed, truncated and valid channel tables | Only valid inventories constrain the intersection. Contrast unknown omissions with confirmed absence. Cover no usable inventory, valid all-inactive and disjoint sets, an explicit override with unseen frequencies and invalid overrides. |
| Channel reassignment, reset, duplicate slot, missing RF fields and pair-level rejection | Reconcile all four slot counts and the numerical example above. Retain partial per-frequency results and one fixed reference across domains. Include valid zero errors, zero received progress, no complete pair and an empty reference. |
| Missing, invalid, empty, repeated and replaced logs, ambiguous and unresolved times | Reset comparison state, retain line multiplicity, distinguish capacity flags from loss and prevent accidental occurrence or first-seen claims. |
| Empty source, singleton, all suppressed and local option disabled | Check undefined versus zero coverage, unavailable panels, inventory and unchanged global values. |
| Requested local work fails | Inject planning or resource failure after global computation, and failure of one source or its figure. Require nonzero exit and no completion or fallback. Contrast with a successful run that explicitly omitted local analysis. |
| Final verification and output failures | Mutate an input or the spool after the last pass, inject close failure, missing or damaged figure and failed status replacement. Even with both summaries present, no case may publish a valid completion. |

### Forced-interior and resource verification

Require an independent exhaustive oracle for small graphs. Cover all
labeled directed acyclic graphs on four real observations and all compatible
source chains. Separately enumerate bounded cases with tied sequence groups
and auxiliary vertices.
Record the precise bounds and case counts. Generate valid orders by
filtering permutations against the explicit edges, independently of the
production traversal and propagation. Project out auxiliary vertices,
deduplicate projected real orders and cross-check against direct real
precedence edges for the same sequence groups.

For every consecutive source pair A → C, intersect the sets of real
observations strictly between A and C across all valid projected orders.
Require exact agreement between a nonempty intersection and the
forced-interior exclusion. Include possible interleaving, shared anchors,
auxiliary-only paths and varied source priorities. Verify unchanged
global flags and dispositions. The prior four-vertex ambiguity checks
do not verify this new exclusion.

Measure synthetic runs at increasing logical source counts, first holding
total observations fixed and then holding observations per source fixed.
Compare local analysis on and off for equivalent inputs. Record environment,
revision, source and observation counts, graph vertices and edges, input
and decompressed sizes, elapsed planning and total times, peak resident
memory, peak temporary storage and output volume. Include a case with
shared observations and tied groups. Report measurement methods, failures
and the tested bounds alongside the largest successful cases. State any
unmeasured resources explicitly. No production resource envelope has been
established. Synthetic bounds qualify only the workloads actually tested.

#### Independent oracle results

The [permutation oracle](../tests_analysis/test_source_projection.py)
tested all 4,096 loop-free directed edge masks on four labeled real
vertices, filtering 98,304 candidate orders. The auxiliary family used
five real vertices, two tied groups of two connected by one auxiliary
vertex, and a fifth real vertex either free, preceding one lower member
or following one upper member. Each of 30 group assignments had five
variants. Of 108,000 six-vertex permutations, 1,440 were valid. Removing
the auxiliary and deduplicating yielded the same 1,320 orders as direct
group edges over 18,000 five-vertex candidates.

Each compatible ordered subsequence, including empty and singleton
chains, added physical precedence to the base graph. The oracle filtered
the independent orders to that chain. Intersection of intervening sets
identified forced witnesses, and a nonempty union with empty intersection
identified possible intervention. Counts below are per priority order.

| Family | DAGs | Valid real orders | Graph and chain cases | Compatible orders across chains | Forced gaps | Possible only | Neither |
|---|---:|---:|---:|---:|---:|---:|---:|
| Four real | 543 | 1,536 | 12,123 | 24,576 | 1,704 | 4,056 | 10,560 |
| Five real plus auxiliary | 150 | 1,320 | 10,500 | 42,240 | 960 | 8,520 | 13,320 |

Natural and reversed real-node priorities gave 45,246 planning cases
and 78,240 gap checks. There were zero mismatches in ordering, ambiguity
or intervention classification. Only the four-real family exhausts all
labeled DAGs of its size.

#### Synthetic resource measurements

The [synthetic harness](../tests_analysis/measure_source_local.py) ran
on macOS 27.3.1 arm64, Python 3.15.3, pandas 3.1.2 and NumPy 2.5.5,
with the uncommitted 2.2C.2 implementation over
`2deef01a92391d7201f5d03619791ee46e4f8129`. Reproduce in the analysis
environment with `MPLBACKEND=Agg .venv-analysis/bin/python -B -W error::UserWarning -m tests_analysis.measure_source_local`.

Each day had a gzip base and a plain supplement, two common identified
anchors, two tied sequence groups with unknown devices and independent
legacy tails. Each observation had one downstream channel and one log
line. The explicit reference was 387 MHz. The first series fixed the
reconciled total at 2,048. The second fixed each chain at 256 observations
before cross-source reconciliation, yielding 255 × S logical observations.

S counts sources and N counts logical observations. V/E gives graph
vertices including auxiliary nodes and directed edges. Input, decoded
spool length and allocated spool space are bytes. The final four columns
give **disabled/enabled** values on the same inputs, one fresh process
per mode and workload.

| Fixed | S | N | V/E | Input | Decoded | Allocated | Plan ms | Total ms | Peak RSS MiB | Result bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Total | 2 | 2048 | 2049/2051 | 351409 | 680504 | 684032 | 28/33 | 146/175 | 123.9/130.8 | 1531962/2638836 |
| Total | 4 | 2048 | 2050/2054 | 352000 | 680976 | 684032 | 27/33 | 127/173 | 123.9/131.0 | 1529705/2638761 |
| Total | 8 | 2048 | 2052/2060 | 353887 | 683568 | 684032 | 27/33 | 128/170 | 123.8/130.8 | 1528677/2641179 |
| Total | 16 | 2048 | 2056/2072 | 357877 | 689248 | 692224 | 28/37 | 129/183 | 124.1/131.1 | 1530987/2650382 |
| Total | 32 | 2048 | 2064/2096 | 366260 | 701760 | 704512 | 28/41 | 144/182 | 124.0/131.0 | 1581946/2717317 |
| Per source | 2 | 510 | 511/513 | 88143 | 170230 | 172032 | 7/8 | 46/58 | 116.2/118.0 | 384392/661262 |
| Per source | 4 | 1020 | 1022/1026 | 176256 | 340460 | 344064 | 13/17 | 67/92 | 118.6/122.0 | 762683/1317439 |
| Per source | 8 | 2040 | 2044/2052 | 352519 | 680920 | 684032 | 27/35 | 127/178 | 123.7/130.7 | 1522709/2632595 |
| Per source | 16 | 4080 | 4088/4104 | 705014 | 1361840 | 1363968 | 55/82 | 215/316 | 133.9/147.6 | 3042986/5263237 |
| Per source | 32 | 8160 | 8176/8208 | 1410043 | 2723680 | 2723840 | 122/172 | 399/629 | 153.7/180.5 | 6256235/10699232 |

Elapsed wall time used `perf_counter`. Planning ran from reconciliation
through point, candidate and capture preparation up to RF measurement.
Total time covered the entire library call, including archive preparation,
final verification and cleanup. Peak process RSS from `getrusage` included
interpreter and imports. The spool grew only during preparation. Both
verification passes checked its final length and sampled allocated blocks
with `fstat`. Result volume is the in-memory protocol 5 pickle length
measured after timing and RSS sampling. It estimates serialized size.

All 20 calls succeeded. The largest runs reached 32 sources with 2,048
and 8,160 observations respectively. These single runs do not measure
timing variability, child-process memory, separate Python heap size,
filesystem caches, other temporary allocations or future report sizes.
Larger inventories, wider channel tables and longer logs remain untested
by this harness. No production capacity or latency guarantee follows.

### Report integration checkpoint

**Increment 2.2C.3 · ACCEPTED WITH QUALIFICATIONS.** The [batch command and schema](analysis.md#multi-archive-health-report)
use the accepted computation library without changes. One successful
`analyze_batch` call covers the entire requested scope, including final
input and spool verification and cleanup. A separate inventory derived
from explicit day and role selections determines the required local
filenames before computation. The report reconciles those selections and
full local identities with the verified result. JSON and Markdown share
one structured summary. Figures consume the same detached measurements.

At the initial checkpoint all 21 [synthetic reporting tests](../tests_analysis/test_batch_report.py)
passed separately and the isolated analytical suite passed all 258 tests.
These results complement the preceding 237 tests, 78,240 gap checks with
zero mismatches and 20 computation-only resource runs.

| Synthetic check | Verified evidence |
|---|---|
| [Reproducible example](analysis.md#reproducible-synthetic-example) | 30 base and 20 supplemental records share two anchors. The 48 observations yielded 47 global candidates, 46 eligible, 43 complete, two partial and one unavailable. One sequence jump was suppressed. |
| Reference and peak | 94 potential, 92 eligible, 90 checked and 88 valid slots. Complete totals were 9,460 received and 80 uncorrectable over 430 s. The largest increment was 72 over 10 s, or 7.2/s. The 387 MHz result included partial pairs and retained 4,500 received. |
| Membership and sightings | 47 eligible local memberships represented 46 distinct directed pairs. One pair appeared in both sources. Capture and reconstructed markers represented 101 log sightings with repeats. |
| Independent legacy chains | All three global candidates were suppressed. Global totals and peak stayed unavailable. Separate local received increments were 20 and 80. One local peak measured zero. |
| Twins and ambiguity | Seven physical records became five prepared records and three logical observations. Two local memberships yielded one distinct local-only comparison. |
| Cross-midnight precision | Preserved a 0.999999999 s interval, distinct decimal frequencies and an exact received increment of 36,893,488,147,419,103,240 across both channels. |
| Failure handling | Missing source results, local computation or rendering failure, unsupported serialization, input or spool mutation, cleanup failure, missing, extra or same-length damaged artifacts and failed final status replacement prevented completion. |

Independent readback of the example and the two independent legacy
chains matched the selected input sizes and digests, requested and
completed scopes, and all six required artifact sizes and SHA-256 digests
per report. Visual checks covered the peak ring, external legend, UTC axes,
source label, exclusion lanes and fully suppressed global panel. Summary
rounding is for display only. Dense markers can overlap on long spans.

#### Independent review corrections

The initial review placed the candidate on hold. Eight new tests plus
the existing replacement-failure test passed in the targeted run. All
266 isolated analytical tests passed after correction. Supplementary
independent review resolved the following reporting findings and returned
**READY FOR HISTORICAL ACCEPTANCE**.

- **F-01.** Markdown compares Decimal run spans numerically. All nine
  corrected rows reconciled with the numerical JSON. The example
  now shows a longest upstream vector span of 130 s globally, 120 s for
  the base and 110 s for the supplement. All six supplemental channel
  rows show 110 s. Tests also cover fractional spans and unavailable runs.
- **F-02.** Replay verification and cleanup, serialization, artifact
  readback and validation of the closed temporary manifest precede the
  [terminal atomic replacement](analysis.md#batch-schema-and-completion).
  No required verification or cleanup follows this commit point. Tests
  cover failed replacement and failed recovery. Process exit is separate.
- **Q-01.** Manifest checks enforce schema, requested and completed scope,
  exact inventory and strict types, rejecting Booleans in integer fields.
- **Q-02.** Figures identify codeword exclusions and distinguish missing
  log snapshots from observed empty ones. Annotations left peaks visible.
- **Q-03.** Sequential readback assumes the directory stays unchanged
  throughout verification. It provides no atomic snapshot of all files.

Both regenerated synthetic reports passed independent scope, size and
digest checks for all 12 artifacts. Only the run IDs changed in JSON.
Apart from run IDs, the Markdown changes were confined to the nine
corrected spans. Only the two legacy source figures changed.

#### Bounded report measurements

The [synthetic harness](../tests_analysis/measure_batch_report.py) ran
before the review corrections with the uncommitted reporting candidate over
`4808fce157a53198bd75701df9688bd9e3085afe` on macOS 27.3.1 arm64,
Python 3.15.3, pandas 3.1.2, NumPy 2.5.5 and Matplotlib 3.11.2.
Reproduce with `MPLBACKEND=Agg .venv-analysis/bin/python -B -W error::UserWarning -m tests_analysis.measure_batch_report --benchmark`.
Each mode used the same generated inputs for its workload, with the
[shared anchors and tied groups](#synthetic-resource-measurements)
and 32 or 64 prepared records per source. Each call used a fresh process.

| Sources | Logical observations | Local | Input bytes | Decoded bytes | Compute ms | Serialize ms | Figures ms | Verify ms | Total ms | Peak RSS MiB | Output bytes |
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 | 62 | Off | 11654 | 22080 | 26.09 | 2.80 | 222.52 | 0.30 | 253.20 | 124.4 | 353672 |
| 2 | 62 | On | 11654 | 22080 | 27.92 | 4.06 | 440.82 | 0.44 | 475.25 | 138.1 | 703579 |
| 4 | 252 | Off | 45100 | 86400 | 35.91 | 8.92 | 219.55 | 0.53 | 266.83 | 131.6 | 951896 |
| 4 | 252 | On | 45100 | 86400 | 40.66 | 15.58 | 637.21 | 0.99 | 697.99 | 141.3 | 2042652 |

All four calls succeeded. Wall time covers report generation through
completion publication. Computation includes replay verification and
cleanup. Serialization covers schema conversion and both summaries.
Figures include drawing and PNG encoding. Verification covers artifact
readback. Total time also includes file writes, initial digests and status
handling. Output volume includes the manifest. Peak RSS includes imports
and interpreter overhead. Fixture generation, process launch and the
subsequent consumer check are outside the timed call. Rendering dominated
these single trials. They establish no variability bounds, production
capacity, real telemetry performance or historical usefulness.

### Historical acceptance gate

**PASS WITH QUALIFICATIONS.** The operator accepted the bounded report
for the [previously assessed rollover window](analysis-roadmap.md#historical-comparison-coverage-assessment).
Authorization covered one execution with source-local reporting enabled.
It superseded the proposed paired historical runs. Equivalence of global
results with local analysis enabled and disabled has synthetic evidence
only. No minimum eligible percentage was required.

The private record binds the reviewed implementation and invocation to
the verified input boundaries, parameters, run ID and resource observations.
Preflight and postflight checks agreed. The command exited successfully
with the requested scope and a complete manifest. Independent checks
matched every required artifact size and SHA-256 digest and the retained
evidence inventory. Visual review confirmed legible UTC axes, units,
legends, exclusions and peak markers.

Independent reconciliation covered source positions, observation and
identity populations, overlapping suppression reasons, RF measurements,
counter increments, transitions, sightings and log coverage. There were
no unexplained numerical discrepancies or artifact integrity failures.
Independent source ordering again suppressed every global comparison.
Global counter totals correctly remained unavailable. Separate local
results distinguished a broad error burst from a frequency-specific one
without relaxing global continuity or adding totals across sources.

**Limits and deferred work**

- Successful historical global counter comparisons, modern cross-midnight
  sessions and supplemental archives remain unverified. Further runs need
  separate authorization, verified frozen inputs and fresh private output.
  This window establishes neither general applicability nor production
  readiness. Existing resource observations establish no production bounds.
- External inventory assertions still require independent evidence. The
  [batch](#batch-computation-checkpoint) and [source-local](#source-local-computation-checkpoint)
  qualifications, including SQ-01, lower-level Boolean validation and
  deferred regression fixtures, remain in force.
- A singleton span establishes neither dwell time nor absence of transitions.
  DOCSIS sightings can repeat. Physical interpretation of reported SNR
  remains unresolved. Timing alone cannot establish cause or service impact.
- Defer inline singleton explanations, explicit eligible-pair denominators
  on gap figures, clearer long-window exclusions and sighting density,
  focused synchronized timelines and per-frequency RF views.
