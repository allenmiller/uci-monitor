# UCI Monitor — Project Status

**Consolidated implementation checkpoint** — December 25, 2026 Pacific time.
Public source baseline `06ef2806777447366abd637b5c21144b46ae79ef`.
Implementation descriptions come from source and test inspection. Verification
counts come from the cited prior records. December 25 hardware, service and
recovery observations were supplied by the operator.

### Analytical status

**Increment 3D · CLOSED WITH QUALIFICATIONS.** The operator accepted the
[attended pilot and multi-archive verification](analysis-historical-3d.md#operator-acceptance).
Independent reconciliation and ordinary versus integrated health were exact.
The historical comparison passed under the restricted RF policy.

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
No further historical execution is authorized.

### December 30 commissioning results

**24-hour provisional collection PASS.** The operator reported 3,905 records,
75,210,343 bytes and zero failures. Together with the three earlier trials
the verified archive totaled 6,189 records and 119,153,153 bytes. SHA-256
checksums matched an independent backup. The separate post-upgrade
compatibility check subsequently collected 10 records (189,920 bytes)
in 221.9 seconds with zero failures. It is outside those backup totals.

[Hardware results](lagrange-hardware.md#december-30-commissioning) include
ten-minute RTC retention, qualified boot media migration and a bounded UPS
trial. Permanent unattended collection, reconnect, native A1, storage
durability, full UPS endurance and automatic low-battery shutdown remain
open. SSD H3 destructive execution remains on HOLD.

### December 29 commissioning checkpoint

The 24-hour run started at 09:59:33 PST with synchronized writes, reconnect
and automatic restart disabled and Solstice stopped. See December 30 above
for closeout. Earlier [collection trials](lagrange-readiness.md) follow.

| Trial | Result | Elapsed seconds | Records | Bytes |
|---|---|---:|---:|---:|
| M1 · attended | PASS | 212.4 | 10 | 191,679 |
| M2 · supervised | PASS | 7,205 | 324 | 6,212,243 |
| M2B · transient service | PASS | 43,205 | 1,950 | 37,538,888 |
| **Completed trials** | | | **2,284** | **43,942,810** |

Independent reconciliation confirmed exactly 2,284 archive lines and
43,942,810 bytes. All three trials reported zero failures, unexpected
timeouts, capture gaps or timestamp regressions. The collector and gateway
capture processes terminated cleanly. M1 verified current-device authentication,
UTC-date naming and mode `0600`. M2B ran for 12 hours independently of
Solstice. Exit 124 was the expected duration limit. The 24-hour unit now
recognizes that status as successful.

Permanent deployment, reconnect qualification, native A1, H3, storage
durability and UPS shutdown remain open. H3 destructive work and historical
execution remain on HOLD.

### December 26 analytics acceptance

The [frozen-window connection-health report](analysis.md#frozen-window-connection-health-summaries)
passed final review, closing the [first analytics increment](analysis-roadmap.md#first-implementation-increment--frozen-window-connection-health-report).
All **114 isolated analytical regression tests** passed. The synthetic
report passed independent numerical and visual review. A controlled
[Incident 001](incidents/2026-12-16.md) replay matched the established
RF, fixed-reference codeword, DOCSIS classification and log-coverage
results. The corrected figures passed independent visual review, and the
original and corrected historical JSON summaries were byte-identical.
The report is accepted for one frozen, uncompressed JSONL input. Native
acceptance and deployment prerequisites retain the dispositions below.

### Analytics Increment 2.2A acceptance

The operator accepted [archive reconciliation and frozen-input preparation](analysis-roadmap.md#archive-preparation-acceptance)
with the documented [review qualifications](analysis.md#snapshot-and-temporary-storage).
The library verifies explicit offline selections and supports repeated
traversal of each source. The single-file report still takes one frozen JSONL.

At closeout the same-size source mutation test passed independently with
metadata checks disabled and again among all 29 passing replay tests.
The 142 analytical and 1,158 application and deployment test passes
remain prior evidence. No historical replay or native acceptance run
was performed for this checkpoint. Deployment prerequisites and native
acceptance dispositions remain unchanged.

### Analytics Increment 2.2B acceptance

The operator [accepted observation replay with qualifications](analysis-roadmap.md#observation-replay-acceptance)
after independent review. The library reconciles exact duplicates with
reliable identities, preserves source positions and flags uncertain
ordering. [Continuity dispositions](analysis.md#ordering-and-continuity)
identify adjacent pairs eligible for further measurement checks.

Four supplementary targeted tests passed, followed by all 34 observation
replay tests. Across 1,536 graph and priority combinations, the independent
oracle found no ordering, ambiguity or directed adjacency mismatches.
The earlier 174 analytical passes include the original 31 observation
tests. The combined suite was not rerun during 2.2B closeout.

The [two-day coverage assessment](analysis-roadmap.md#historical-comparison-coverage-assessment)
found that independent source order suppressed every batch comparison
despite known device identity. Separate source replays recovered
substantial candidate coverage. The later [report assessment](analysis-integration.md#historical-acceptance-gate)
checked measurements in that window.

### Analytics Increment 2.2C design acceptance

The [multi-archive health report design](analysis-integration.md) is
**approved with clarifications**. The single-file command remains available.

### Analytics Increment 2.2C.1 acceptance

**ACCEPTED WITH QUALIFICATIONS.** Supplementary independent review and
final diff review confirmed that F-01 through F-04 are resolved. No
blocking defects remain. [Batch computation](analysis.md#batch-computation)
returns observation measurements and globally qualified intervals in
memory from one reconciled plan. Single-file numerical behavior is unchanged.

The initial checkpoint passed 28 batch tests and 205 isolated analytical
tests. After corrections, the 11 new tests passed separately, the batch
module passed all 39 tests and the isolated analytical suite passed all
216 tests. The 1,158 application and deployment passes remain prior evidence.
No additional tests or historical replays ran during review or closeout.

The [acceptance record](analysis-integration.md#batch-computation-checkpoint)
retains the caller's responsibility for slot inventory evidence, the
deferred SQ-01 rejection-label issue and the limits of synthetic validation.
This checkpoint used synthetic inputs only.

The [three review stages](analysis-roadmap.md#multi-archive-report-requirements)
cover batch computation, required opt-in source-local analysis and report
integration. Batch computation alone cannot close the increment. The
accepted global continuity policy remains unchanged. Native acceptance
remains 152 PASS, 10 NOT_RUN and zero failures across 162 records.
Deployment prerequisites are unchanged.

### Analytics Increment 2.2C.2 acceptance

**ACCEPTED WITH QUALIFICATIONS.** Independent implementation review and
final diff review confirmed that [source-local computation](analysis.md#source-local-computation)
resolves Q-01 and Q-02. Each logical source uses the shared replay plan
and fixed batch reference. Local eligibility is evaluated independently
and leaves global dispositions unchanged.
Shared comparisons never justify adding measurements across sources.

All 19 new integration tests and two independent oracle tests passed,
as did all 237 isolated analytical tests. The [acceptance record](analysis-integration.md#source-local-computation-checkpoint)
documents 78,240 gap classifications with zero mismatches and 20 successful
synthetic resource runs through 32 logical sources. Review and closeout
reused this evidence without additional tests or benchmarks. The 1,158
application and deployment passes remain prior evidence. Native acceptance
remains 152 PASS, 10 NOT_RUN and zero failures across 162 records.

Both computation stages are accepted with qualifications. Historical
validation followed during report integration. Production resource bounds
remain unestablished.

### Analytics Increment 2.2C.3 report integration

**ACCEPTED WITH QUALIFICATIONS.** The operator accepted 2.2C.3 and closed
**Analytics Increment 2.2**. The separate [multi-archive command](analysis.md#multi-archive-health-report)
generates private Markdown and versioned JSON summaries, RF and interval
figures, and a completion manifest. Opting into source-local analysis
requires a separate interval figure for every logical source. DOCSIS
reporting counts sightings including repeats. The accepted single-file
command and both analytical computation stages remain unchanged.

The initial checkpoint passed 21 reporting tests and 258 isolated analytical
tests. After [review corrections](analysis-integration.md#independent-review-corrections),
nine targeted checks and all 266 isolated analytical tests passed. Both
synthetic reports retained their numerical JSON results. The four bounded
report measurements predate the corrections. Supplementary independent
review resolved F-01, F-02 and Q-01 through Q-03 and found the corrected
report ready for historical acceptance.

The [historical assessment](analysis-integration.md#historical-acceptance-gate)
passed with qualifications. One authorized execution reproduced complete
global suppression while revealing useful differences between source-local
error bursts. The accepted ordering and continuity policy is unchanged.
Independent reconciliation found no unexplained numerical discrepancies
or artifact integrity failures. Acceptance covers only that window.
Successful historical global counter comparisons, modern cross-midnight
sessions and supplemental archives remain unverified.

Production readiness, Lagrange deployment and native acceptance remain
separate. The 1,158 application and deployment passes remain prior evidence.
Native acceptance remains 152 PASS, 10 NOT_RUN and zero failures across
162 records. Closeout reused the existing results without further execution.

### Analytics Increment 3A · Per-observation DOCSIS evidence

**Accepted with qualifications.** The operator accepted 3A following
independent review of the implementation and test diff. No blocking issues
were identified. The [acceptance record](analysis-occurrences.md#3a-acceptance)
preserves both file fingerprints and the nonblocking qualifications on
shallow immutability (Q-3A-01) and privacy usage (Q-3A-02).
The [private extractor](../analysis/docsis_occurrences.py)
retains each logical sighting, its local and reconstructed time evidence,
exact comparison content and simultaneous multiplicity in one observation.
Existing reports still count sightings including repeats.

All 16 [focused synthetic tests](../tests_analysis/test_docsis_occurrences.py)
and all 282 isolated analytical tests passed. Documentation closeout reused
these results without rerunning any suites. The 1,158 application and
deployment passes remain prior evidence. Native acceptance remains
152 PASS, 10 NOT_RUN and zero failures across 162 records. No historical
analysis ran for 3A.

### Analytics Increment 3B.1 · Synthetic occurrence reconciliation

**Accepted with qualifications.** The operator accepted the bounded
[in-memory engine](../analysis/docsis_reconciliation.py) after independent
review of the complete six-file candidate found no blocking defects.
It validates the declared observation population and temporal evidence,
accounts for all sightings and counts qualified candidates. Conflicting
families retain diagnostic memberships and contribute no candidates.
Existing sighting products and both continuity policies remain unchanged.

The reviewer independently ran the finite reference models separately from
production reconciliation and reproduced both sets of aggregate results.
The [acceptance record](analysis-occurrences.md#acceptance-of-increment-3b1)
preserves the findings, fingerprints and limitations.

In the earlier Codex verification, all 20 focused tests and both exhaustive
tests passed. The engine matched the expected per-case results across 343
assignment sequences and 1,000 temporal sequences. All 304 isolated analytical
tests passed. Closeout reused this evidence without rerunning suites. The
1,158 application and deployment passes remain prior evidence. Native
acceptance remains 152 PASS, 10 NOT_RUN and zero failures across 162 records.

Historical applicability and resource requirements remain unverified.

### Analytics Increment 3C.1 · Standalone temporal evidence

**Accepted with qualifications.** The operator accepted the
[standalone summarizer](../analysis/docsis_temporal.py) after independent
review found no blocking defects. The summarizer validates the batch
and point population, separates earliest recorded content from eligible
multiplicity evidence and recovers tied witnesses on demand. Individual
first observations remain unassigned. Existing reconciliation, reporting
and continuity policies are unchanged.

The reviewer independently executed the candidate computation on detached
synthetic records. Threshold times, witness counts, recovered sets and
aggregates matched an independent oracle across 512 resolved and 512
ambiguous-calendar cases. This check excluded archive replay and the
repository regression suite. The [acceptance record](analysis-occurrences.md#increment-3c1-checkpoint)
documents the trusted input requirements and limits of the association checks.

Codex previously recorded 19 focused and two exhaustive oracle passes.
All 325 isolated analytical tests passed, including the prior 304. Closeout
reused this evidence. The 1,158 application and deployment passes remain
prior evidence. Native acceptance remains 152 PASS, 10 NOT_RUN and zero
failures across 162 records.

### Analytics Increment 3C.2 · Verified replay integration

**Accepted with qualifications.** The operator accepted the private
[analyze_batch_with_occurrences](analysis-occurrences.md#increment-3c2-verified-replay-integration)
entry point after independent review found no blocking defects.
It pairs the existing health result with detached occurrence and
temporal evidence. One verified replay, observation plan and batch view
supply all requested work. The shared extraction path measures each log
once and streams one snapshot per logical point. Ordinary batch analysis,
both interval policies and public reports retain their existing behavior.

The reviewer reconstructed the three changed Python files, verified syntax
and SHA-256 fingerprints, and reviewed the shared computation, evidence
ownership and cleanup paths. The reviewer ran no repository suites.
The earlier independent execution of 1,024 cases covered only 3C.1.

Codex previously recorded 15 [focused integration passes](../tests_analysis/test_batch_occurrences.py),
340 total isolated analytical passes and 1,158 application and deployment
passes. Native acceptance remains 152 PASS, 10 NOT_RUN and zero failures
across 162 records. Closeout reused this evidence without rerunning suites.

No historical analysis or resource benchmark ran for 3C.2.

### Analytics Increment 3C.3 · Integrated verification

**ACCEPTED WITH QUALIFICATIONS.** The operator accepted the
[December 28 verification](analysis-occurrences.md#increment-3c3-integrated-verification)
following independent review in ChatGPT. Codex executed the initial and
supplemental verification cycles. Neither required a production change.
In each cycle, all eight health comparisons agreed and all 17 report files
matched the pre-integration reference byte for byte with controlled
provenance and run IDs.
Actual changes to temporary synthetic inputs and spool contents, invalid
evidence, interrupted computation and simulated cleanup errors all
prevented successful return.

In each cycle, all 355 isolated analytical tests (including the 15 new
checks) and all 1,158 application and deployment tests passed.
The test identifiers matched. Documentation-only closeout reused both
cycles without further execution. The 168 synthetic runner passes remain
prior evidence. Native acceptance remains 152 PASS, 10 NOT_RUN and zero
failures across 162 records.

The [bounded assessment](analysis-occurrences.md#bounded-synthetic-measurements)
compared 24 ordinary and opt-in pairs in fresh processes per cycle.
Both paths used one spool and the same decoding and measurement counts.
The repeat reproduced the populations, invocation counts, spool allocations
and retained-result size estimates exactly for all 48 processes. Integrated
wall time relative to ordinary analysis was 1.28–2.20× initially and
1.27–2.21× on repeat. These results do not establish a production resource envelope.

**Increment 3C is CLOSED WITH QUALIFICATIONS.** All prior qualifications
remain in force. [Increment 3D](analysis-occurrences.md#implementation-and-decision-gates)
followed under separate authorization.
Reporting changes and persistence remain outside this acceptance.

### Analytics Increment 3D · Historical verification design

**Synthetic verification preparation is ACCEPTED WITH QUALIFICATIONS.** The
[design](analysis-historical-3d.md) uses the public 3C closeout at
`015ed13628d9a4f5b8be072250c27759f5213ac9`. It specifies a bounded
single-source pilot followed by the frozen 2.2 rollover selection,
independent accounting from source positions through tied witnesses,
and exact ordinary versus integrated health comparison. Diagnostic
usefulness and historical coverage require separate findings.

The operator approved [3D-P01 through 3D-P06](analysis-historical-3d.md#decisions-for-the-operator)
subject to Q-3D-01 through Q-3D-04. The [synthetic tooling](analysis-historical-3d.md#synthetic-qualification)
adds independent calculations, exact comparisons, corruption tests and
supervised execution under `tests_analysis/`. No production changes.
The [macOS probes](analysis-historical-3d.md#q-3d-01--resource-enforcement)
measured threshold overshoot. Independent review reproduced the reference
ordering and legacy fixture and found a shutdown defect with closed stdout.
Independent supplementary review is complete. [F-3D-01 and Q-3D-05](analysis-historical-3d.md#synthetic-preparation-acceptance)
are resolved. The documentation closeout retains Codex's 23 focused and
403 isolated analytical passes with all eight reviewed Python files unchanged.

The operator accepted [attended 128-record
pilot preparation](analysis-historical-3d.md#single-prefix-pilot) with
qualifications, including 46 focused synthetic passes and the
[Q-3D-06 containment controls](analysis-historical-3d.md#q-3d-06--whole-job-containment-on-solstice).

**December 29 · [Historical pilot](analysis-historical-3d.md#historical-pilot-acceptance)
ACCEPTED WITH QUALIFICATIONS.** The pilot reconciled exactly and demonstrated
the value of separating repeated sightings from candidate occurrences.
The [multi-archive candidate](analysis-historical-3d.md#multi-archive-synthetic-candidate)
and synthetic qualification are **ACCEPTED WITH QUALIFICATIONS**. The operator accepted
[control admission and structural preflight](analysis-historical-3d.md#reviewed-control-admission)
with qualifications and authorized one attended comparison of the exact
Increment 2.2 selection with full parameters. The [attempt](analysis-historical-3d.md#multi-archive-verification-attempt)
is **INCOMPLETE**. No numerical discrepancy was established. The operator accepted
the diagnostic correction with qualifications and authorized one attended
retry after guest qualification, isolation checks and fresh preflight.
That retry was incomplete. The operator accepted the projection diagnostics
with qualifications and 430 analytical passes. The subsequent attempt
was incomplete. The operator accepted aggregate diagnostics with
qualifications, including the cross-platform synthetic reproduction and
434 analytical passes. The operator accepted the diagnostic findings as
numerically insignificant and approved the [historical RF control policy](analysis-historical-3d.md#historical-rf-control-policy).
The final attended verification passed after clean source, focused
guest, containment and preflight checks. The operator closed 3D with
qualifications. The prior incomplete attempts remain recorded separately.
H3 destructive execution and all other operational holds remain in force.

### LC-04 foreground runtime acceptance

**LC-04A and LC-04B accepted with qualifications, December 28, 2026
Pacific.** The operator accepted the restricted Lagrange runtime and
synthetic foreground exercise for attended M1 preparation on
`8128ca47c2a6f2ecab0147a0425faa9a66ae6901`. Codex executed the checks.
ChatGPT reviewed the reported results and commissioning summary. That
review did not independently rerun the checks or audit the private bundle.
The retained results are 1,158 application and 168 synthetic runner passes
on Lagrange and 403 isolated analytical passes on Solstice, with zero
failures, errors or skips. The additional 18 decoder checks repeat coverage.

Synthetic authentication, offline tshark extraction, synchronized writes,
UTC rollover, exclusion of a second writer, credential rollback, restart
and cleanup passed in the tested context. The later trial results are recorded
[above](#december-29-commissioning-checkpoint). Native A1, full 13.4,
actual service contexts and production acceptance remain open. H3 and
historical execution stay on HOLD.

### Implementation and operational evidence

- **Collection and archival.** The live collector streams gateway tcpdump
  through SSH to local tshark, authenticates and decodes Inform messages, and
  retains the full decoded document and capture metadata. Offline decoding
  uses the same decoder. The archive writer appends daily UTC JSONL with
  collector and session identity, exclusive locking, tail recovery and
  supplements for late records. Archive fsync is enabled by default.
- **Collector reliability.** Transport failures can trigger replacement
  sessions with bounded exponential backoff. Separate monotonic watchdogs
  cover capture silence and lack of accepted records. Gap diagnostics use
  adjacent accepted timestamps. Isolated CLI checks exercised reconnect
  and watchdog recovery. Real transport recovery, live watchdog
  intervention and stalls in filesystem operations remain outside the
  demonstrated behavior. See [collector implementation](#12-continuous-collector-implementation).
- **Historical compression.** The manual compressor checks UTC eligibility,
  verifies the gzip against the source and publishes without overwrite. It
  retains originals by default. Historical compression with original
  retention, earlier UTC rollover, and later normal session identity were
  demonstrated on Solstice. [Operational archive validation](#14-phase-8-operational-validation-on-solstice)
- **Configuration and readiness.** Collector and compressor use explicit
  TOML selection. Separate deployment modules assess configuration and
  storage identity, capacity, directory safety, and Linux observations of
  mount and credential context. Production context authority and startup
  integration are incomplete. Both service templates remain blocked review
  drafts. [Deployment assessment](deployment.md#deployment-policy-and-configuration-checks)
- **Analysis and reporting.** The offline commands implement archive quality
  checks, RF statistics and transitions, downstream SC-QAM codeword analysis,
  DOCSIS event parsing and within-file deduplication, timing and count
  reports, and exported-log coverage. The [capability inventory](analysis.md#implemented-capabilities)
  distinguishes these reports from persistent event storage, automated
  sequence and gateway CEF correlation, metrics export and alerting.

### Verification and deployment disposition

| Scope | Recorded disposition |
|---|---|
| Software verification | 1,158 application tests and 168 runner checks passed in the documented Transition RC2 reconstruction. The 100 analysis tests are a separate historical synthetic result. Incident 001 analysis was also validated against a frozen archive. |
| Native guest acceptance | 152 PASS, 10 NOT_RUN and zero failures across 162 selectable records. F2.object, F2.mount, F2.restriction, G4.prefix and G3.disputed remain open for both roles. D4.unexplained and F5.withdrawal are separately gated outside the selectable count. |
| Lab infrastructure | Kepler remains suspended at its last reported checkpoint. F2.object passed a qualification-only rehearsal. G4 stopped before registration or boot. A separate ARM64 maintenance guest handled offline filesystem reduction and checksum-verified export. |
| Lagrange | Original microSD restored, wired SSH working, Wi-Fi disabled, RTC uninstalled, and NTP synchronized after boot. Initial wall-clock discrepancies reinforce the existing clock-readiness gates. The BX500 remains unpartitioned and unmounted. |
| UPS and network | NUT startup corrected and cold-boot demonstrated on both cards. Home Assistant telemetry resumed through the scoped exception. Both output branches metered December 27. Accuracy, relay restoration, battery-mode template suppression, sustained runtime and automatic shutdown remain unqualified. |
| Boot recovery | Verified full-size images and a derived image were retained. The smaller card passed all 12 operator-reported recovery checks. The operator reported two successful backup jobs on December 27 after image creation. Image inclusion and restoration from those backups remain unverified. |
| Production | Physical SSD and actual service-context acceptance remain pending. Production startup interlocks and collector cutover disposition are unchanged. |

[Native verification](native-runner.md#transition-rc2-and-f2object-rehearsal) ·
[Maintenance guest](lab-qualification.md#december-25-maintenance-guest) ·
[NUT cold-boot verification](lagrange-hardware.md#december-25-nut-cold-boot) ·
[Boot-media recovery](lagrange-hardware.md#december-25-boot-media-recovery)

**Phase 13 — Permanent Collector Deployment** has completed the 13.1 specification.
Phase 13.2.1 deployment policy and readiness evaluation foundations are complete.
Phase 13.2.2a storage identity evaluation is complete. Synthetic validation
passed. Native Linux acceptance remains pending.
Phase 13.2.2b directory safety evaluation is complete. Synthetic validation
passed. Native Linux acceptance remains pending.
Phase 13.2.2c capacity evaluation is complete. Synthetic validation passed.
Native Linux acceptance remains pending.
Phase 13.2.2d.1 integrated storage evaluation is complete. Synthetic validation
passed. Native Linux acceptance remains pending.
Phase 13.2.2d.2a descriptor-associated mount acquisition is complete.
Synthetic validation passed. Native Linux acceptance remains pending.
Phase 13.2.2d.2b filesystem UUID acquisition is complete and published
at `9334538`. Target ABI and service-context acceptance remain pending.
Phase 13.2.2d.3a structural directory acquisition is complete. Synthetic
validation passed. Native Linux acceptance remains pending.
Phase 13.2.2d.3b.1 execution credential acquisition is complete. Synthetic
validation passed. Native Linux acceptance remains pending.
Phase 13.2.2d.3b.2 is complete and published. Synthetic validation of provisional
effective access passed. Native Linux and service-context acceptance
remain pending. Phase 13.2.2d.4a is complete and published. Synthetic validation
passed. Native Linux and service-context acceptance remain pending.
Coordinated observation and revalidation (13.2.2d.4b) is complete and published.
Synthetic validation passed. Native Linux and service-context acceptance
remain pending. Evidence assembly, assurance interfaces and integrated
reporting (13.2.2d.4c) are complete and published. This completes the synthetic
storage readiness implementation. The [native acceptance plan](native-storage-acceptance.md)
is approved. The [19 December UTC lab checkpoint](lab-qualification.md)
closes e.2a laboratory preparation. [Scratch storage and lifecycle](lab-qualification.md#scratch-storage-and-recovery)
passed with [local recovery limited to the tested UTM installation](lab-qualification.md#local-cold-recovery).
At lab close Kepler and UTM were stopped and no native cases had run.
[13.2.2e.2b runner and fixtures](native-runner.md) are complete and published.
[Nondestructive Lagrange preparation](lagrange-hardware.md) is complete.
The smaller card booted with the SSD attached and unmounted on December 25.
[December 27 recovery without the SSD](lagrange-hardware.md#december-27-independent-recovery)
passed with qualifications. Physical SSD commissioning remains open.
On December 24, Lagrange moved to UPS power, bypassing the existing output
meter for the Pi and SSD. On December 25, the operator reported overnight
NUT availability, switched Lagrange to wired-only connectivity and integrated
Home Assistant through a scoped UniFi firewall exception. An approximately
90-second operational transfer test passed with limited retained evidence.
See the [measurement boundary and UPS limits](deployment.md#preliminary-ups-commissioning-and-measurement-coverage).
The operator's [December 27 H1/H2 observations](lagrange-hardware.md#december-27-inventory-and-ssd-closeout)
are complete with qualifications. Both UPS output branches are metered.
The SSD remains unpartitioned and unmounted. Independent review found no
blocking defect in the procedure and the operator approved the [H3
design](deployment.md#telemetry-storage). The [H3 admission review](native-storage-acceptance.md#december-27-h3-admission-review)
keeps both destructive steps on hold. Physical-target acceptance remains pending.
The six-record Kepler pilot and 12-record A2/B1 batch are accepted.
The 42 C1–C4 records, including all eight C4 ACL results, are accepted.
B2 through B5 added 18 accepted records. Six E1.accounting, E3.writable
and F1.quiet passes are accepted. D1, D3 and the protected D4 cases added
14 accepted records. All eight E2 passes are accepted. Guest execution is
suspended at the recorded checkpoint. Following restoration, both roles passed G2.owner-low, G2.invalid,
G3.writable, G3.absent, F4.deep and F4.cycles. The next
12 passes cover F4.pressure, A4.uuid, D4.readonly, E3.bind-ro, G3.bind-ro
and G3.wrong in both roles. Both roles also passed E3.super-ro and G3.super-ro.
Both roles subsequently passed A5.filtered, G2.unavailable, F1.allocation,
A3.permit, A3.deny, D2.baseline, F3.namespace and F3.profile.
The historical [150-record checkpoint](native-runner.md#150-record-checkpoint)
is preserved. Both D2.translated roles then passed on runner `a2b0fcc`,
bringing the [current checkpoint](native-runner.md#152-record-checkpoint)
to **152 PASS and 10 NOT_RUN** across 162 selectable guest records, with zero
failures. The December 25 infrastructure work did not change dispositions.
Transition RC2 (`5b3e4a3`) passed the F2.object rehearsal. The F2 collector
and G4 provisioning interruptions closed safely before native dispatch.
The [remaining execution plan](native-remaining-execution-plan.md) tracks
qualification and individual approval requirements for the five pending
pairs.
Lagrange target and actual service-context acceptance remain pending.
See [Kepler guest results](native-runner.md#kepler-guest-results).
Further acceptance work and hardware operations require separate authorization.
The Debian-managed packaging decision remains deferred
to Phase 13.2.7.
Production context authority remains
unavailable and production startup remains prohibited.
Both service templates remain blocked drafts awaiting Linux validation.
[Solstice collection resumed after a planned stop](#solstice-restart) on
December 18 UTC. Lagrange production collector commissioning
remains pending. See the [deployment milestones](#phase-13--permanent-collector-deployment).

**Phase 8 historical compression passed on Solstice with the original retained.** Historical automatic UTC rollover and normal Phase 9 session identity also passed.

Phase 13.2.1 passed **471 synthetic tests** across both suites, including
371 collector, configuration and deployment tests (338 existing and 33 new)
and 100 analysis tests. The existing isolated CLI fixture intermittently
exhausted its retry budget before the successful rerun. Follow-up isolated
runs passed 20/20 on each of 025e7ae and the refactored parser. Delaying
the replacement fixture by two seconds reproduced exhaustion on both via
two idle expirations. The original failure counters were unavailable, so
the cause remains open. Retain numeric diagnostics on future failures and
recheck this nonblocking observation during Linux acceptance. No host readiness or service activation was tested.

## 1. Project objectives

Develop a persistent monitoring and logging system for the Ubiquiti UniFi Cable Internet (UCI) modem.

Primary objectives:

- Continuously collect DOCSIS event logs before entries disappear from the modem's limited rolling log.
- Preserve complete Inform telemetry for subsequent analysis.
- Collect historical downstream and upstream RF statistics.
- Correlate DOCSIS events, signal levels, codeword errors and connectivity problems.
- Produce historical diagnostic evidence for troubleshooting Comcast/Xfinity service.
- Run unattended on a Raspberry Pi.
- Avoid installing additional software on the UniFi gateway.

## 2. Environment

| Component | Configuration |
|---|---|
| ISP | Comcast Xfinity |
| Cable modem | Ubiquiti UCI |
| UCI firmware | 1.5.3.413 |
| Gateway | UniFi Cloud Gateway Ultra |
| Gateway hostname | Wyatt-Cloud-Gateway-Ultra |
| UniFi Network version | 11.1.61 |
| Gateway capture interface | eth4 |
| UCI management MAC | d0:21:f9:00:14:60 |
| UCI DOCSIS MAC | d0:21:f9:00:14:5f |
| UCI management IPv6 | fe80::d221:f9ff:fe00:1460 |
| Inform protocol | HTTP POST /inform, TCP 8080 |
| Development host | Solstice, macOS |
| Production host | Lagrange, Raspberry Pi, deployment pending |
| Repository | ~/git/github/allenmiller/uci-monitor |
| Version control | Git, GitHub |
| Python environment | .venv |
| External Python dependency | cryptography |
| Development Python | 3.15.3 |
| Development tshark | 5.0.0 |

Passwordless SSH access from Solstice to the gateway has been established and tested.

## 3. Current implementation status

### Completed

- [x] Identify UCI management traffic.
- [x] Identify gateway packet capture interface.
- [x] Establish passwordless SSH access.
- [x] Capture Inform traffic using native gateway tcpdump.
- [x] Extract complete HTTP Inform payloads using tshark.
- [x] Locate and retrieve UCI authentication key.
- [x] Operator reproduced [acquisition for the current environment](#6-authentication-key)
  and reported a protected in-memory match against the working credential.
- [x] Implement AES-GCM decryption and zlib decompression.
- [x] Decode Inform payloads into JSON.
- [x] Investigate DOCSIS event log behavior.
- [x] Investigate RF telemetry fields.
- [x] Identify transient RF telemetry anomalies.
- [x] Validate multiset-based event deduplication.
- [x] Validate real-time SSH/tcpdump/tshark streaming.
- [x] Commit initial working decoder.
- [x] Refactor decoder into reusable Python module.
- [x] Record Python dependency.
- [x] Verify refactored decoder against original capture.
- [x] Commit successful refactoring.

- [x] Implement 18 decoder and 13 capture unit tests.
- [x] Implement continuous collector with SSH/tshark lifecycle management.
- [x] Validate count-limited and Ctrl-C shutdown, including local and remote process cleanup.
- [x] Implement daily JSONL archive writer and 10 storage tests.
- [x] Validate exact round trip of 14 real records.
- [x] Integrate archive writer into live collector.
- [x] Validate live archive permissions and persistence across restarts (eight chronological records).
- [x] Measure gzip compression efficiency.
- [x] Pass all 41 automated tests (standalone modules).
- [x] Start supervised collection in tmux on Solstice.

- [x] Implement standalone advisory locks and 11 synthetic locking tests.

- [x] Integrate collector and daily locks into the writer with 12 synthetic integration tests.

- [x] Add non-destructive tail recovery, filesystem safety checks and directory synchronization.

- [x] Prepare and independently verify temporary gzip copies under the writer's date lock.

- [x] Publish verified gzip archives without overwrite and recover interrupted publications in synthetic tests.

- [x] Preserve late records in append-only supplemental files and select UTC dates with exact epoch precision.

- [x] Add chronological archive discovery, an advisory preview and the standalone compressor CLI.

- [x] Upgrade the collector on Solstice and validate archive preservation, live locking and the compressor dry-run.

- [x] Verify automatic UTC rollover with the earlier collector and normal Phase 9 identity behavior with the current collector.

- [x] Implement Phase 10 transport reconnection, bounded backoff and orderly shutdown with synthetic tests.

- [x] Add Phase 11 capture and accepted-record watchdogs and capture gap reporting.

- [x] Complete [isolated end-to-end collector CLI validation](#isolated-collector-cli-validation) for Phases 9–11.

- [x] Implement and test the standalone [Phase 12.1 TOML loader](configuration.md).

- [x] Integrate explicit TOML selection into both applications in Phase 12.2 and validate using synthetic resources.

- [x] Complete A5.1 exploratory analysis and A5.1R reliability corrections.

- [x] Complete A4.1 downstream SC-QAM counter analysis and operational validation against the frozen Incident 001 dataset.

- [x] Complete A5.2.1 structured DOCSIS event parsing and operational validation against the frozen Incident 001 dataset.

- [x] Complete A5.2.2 channel-aware DOCSIS event statistics, operational validation and timeline review.

- [x] Complete A5.2.3 DOCSIS log coverage and saturation analysis, operational validation and chart review.

- [x] Complete the A5.2.4 DOCSIS failure/recovery correlation feasibility assessment.

### Pending

- [ ] Complete the session follow-up checks in section 14 under separate authorization.

- [ ] For production, verify independent credential recovery under
  [Phase 13.5](deployment-validation.md#135--separately-authorized-transport-and-provisioning).
- [ ] Complete production [target provisioning and rollback](deployment-validation.md#135--separately-authorized-transport-and-provisioning).
  M1 verified restricted access and authenticated decoding for the attended trial only.

- [ ] Implement SQLite event database.
- [ ] Implement persistent event deduplication.
- [ ] Implement persistent event timestamp normalization.
- [ ] Implement possible event log gap detection.
- [ ] Implement configurable retention policies.
- [ ] Deploy Raspberry Pi systemd service.
- [ ] Implement persistent RF metrics processing.
- [ ] Implement historical aggregation and visualization.

## 4. Repository structure

Current implemented files and local working data:

```text
uci-monitor/
├── .gitignore
├── AGENTS.md
├── README.md
├── collect_inform.py
├── compress_archives.py
├── decode_inform.py
├── requirements.txt
├── requirements-analysis.txt
├── analysis/
│   ├── archive_reader.py
│   ├── codeword_errors.py
│   ├── docsis_events.py
│   ├── rf_statistics.py
│   └── rf_transitions.py
├── tests_analysis/
│   ├── test_analysis.py
│   └── test_codeword_errors.py
├── uci_monitor/
│   ├── __init__.py
│   ├── decoder.py
│   ├── capture.py
│   ├── compression.py
│   ├── filesystem.py
│   ├── locking.py
│   └── storage.py
├── docs/
│   ├── analysis.md
│   ├── deployment.md
│   ├── deployment-validation.md
│   ├── project-status.md
│   └── telemetry-notes.md
├── tests/
│   ├── __init__.py
│   ├── test_decoder.py
│   ├── test_capture.py
│   ├── test_compression.py
│   ├── test_compressor_cli.py
│   ├── test_durability.py
│   ├── test_locking.py
│   ├── test_publication.py
│   ├── test_reconnect.py
│   ├── test_watchdog.py
│   ├── test_sessions.py
│   ├── test_storage.py
│   ├── test_supplemental.py
│   └── test_writer_locking.py
├── data/
│   ├── archive-test/
│   └── telemetry/
├── deployment/systemd/  (review templates only)
├── secrets/
│   └── uci_authkey
├── captures/
│   └── uci-inform.pcap
├── decoded/
│   ├── inform-0000.json
│   ├── ...
│   ├── inform-0013.json
│   └── regression/
└── .venv/
```

Empty directories may not be tracked by Git.

The authentication key, packet captures, decoded telemetry, persistent data directory and virtual environment are excluded from version control.

The decoded Inform documents contain potentially sensitive device information and tokens. They must not be committed to Git.

## 5. Inform protocol

The UCI sends Inform messages to the gateway approximately every 22 seconds.

Inform frame format:

| Offset | Length | Field |
|---|---:|---|
| 0 | 4 | Magic: TNBU |
| 4 | 4 | Version |
| 8 | 6 | Device MAC |
| 14 | 2 | Flags |
| 16 | 16 | AES-GCM nonce |
| 32 | 4 | Payload version |
| 36 | 4 | Payload length |
| 40 | Variable | Encrypted payload and authentication tag |

Header fields are big-endian.

Decryption procedure:

1. Validate magic and payload length.
2. Extract nonce from bytes 16–31.
3. Use the complete 40-byte header as authenticated additional data.
4. Decrypt the remaining payload using AES-GCM.
5. Decompress using zlib.
6. Parse the resulting JSON document.

The reusable decoder provides:

```python
from uci_monitor.decoder import (
    load_key,
    decode_inform,
    decode_capture_line,
)
```

`decode_capture_line()` returns a dictionary containing:

- `capture`: frame number, capture timestamp and TCP stream number.
- `header`: decoded Inform header.
- `document`: complete decoded telemetry.

## 6. Authentication key

**Historical findings.** The original investigation (`df1479f`) records
the [environment](#2-environment) and successful retrieval. The UCG-Ultra
investigated then used PostgreSQL for its UniFi Network database.

Relevant database details:

- PostgreSQL 14
- Main cluster port: 5432
- Apps cluster port: 5434
- Database: unifi-network
- Role: unifi_network_admin
- Unix socket: /var/run/postgresql
- Table: config.device
- JSONB column: dynamic_part
- Authentication key field: x_authkey
- AES-GCM configuration field: x_aes_gcm

The UCI authentication key is a 16-byte key represented as 32 hexadecimal characters.

The investigation recorded local storage at:

```text
secrets/uci_authkey
```

It is excluded from Git.

The key may change if the modem is readopted. The notes preserve neither
the acquisition commands nor the rule used to select one current device.
The two cluster ports above do not establish which session was used.
The [packet capture](#7-validated-packet-capture) documents capture and
offline decode commands, 14 complete messages, an expected 14 successes
and zero failures, and a successful comparison against prior decoded files.
That historical capture establishes neither current validity nor host recovery.

**Current acquisition verified by the operator.** The operator separately
repeated read-only acquisition for the currently adopted UCI and reported
MATCH against the trusted Solstice credential in memory. Connection and
selection details remain in the private runbook. The result applies to this
controller environment and adoption. Recheck after upgrades, migration,
replacement, reset or re-adoption. The operator verified protected installation and
[authenticated decoding](inform-key.md#what-a-successful-decode-proves)
during M1. Independent-host recovery remains a production requirement.

## 7. Validated packet capture

Capture a PCAP from Solstice:

```bash
ssh -T root@Wyatt-Cloud-Gateway-Ultra \
    "tcpdump -ni eth4 -s 0 -U -w - \
    'ether host d0:21:f9:00:14:60 and tcp port 8080'" \
    > captures/uci-inform.pcap
```

The existing five-minute capture contains 14 complete Inform messages.

Offline decoding:

```bash
source .venv/bin/activate

python decode_inform.py captures/uci-inform.pcap
```

Expected result:

```text
Successfully decoded: 14
Failed:               0
```

The refactored decoder has passed regression testing against the original decoded JSON files.

## 8. Validated real-time streaming

The following pipeline was successfully tested:

```bash
ssh -T root@Wyatt-Cloud-Gateway-Ultra \
    "tcpdump -ni eth4 -s 0 -U -w - \
    'ether host d0:21:f9:00:14:60 and tcp port 8080'" |
    tshark -l -n -r - \
        -d tcp.port==8080,http \
        -Y 'http.request.method == "POST" && http.request.uri == "/inform"' \
        -T fields \
        -e frame.number \
        -e frame.time_epoch \
        -e tcp.stream \
        -e http.file_data
```

The live test produced nine complete payloads over approximately three minutes.

| Measurement | Result |
|---|---:|
| Mean reporting interval | 22.381 seconds |
| Minimum interval | 20.127 seconds |
| Maximum interval | 24.144 seconds |
| Payload size | 3,554–3,570 bytes |
| Reported errors | None |

Messages arrived individually while the capture was running.

The `-l` option enables line-buffered tshark output.

No additional gateway software is required.

## 9. Available telemetry

Each decoded Inform document contains approximately 70 top-level fields.

Important fields:

| Field | Description |
|---|---|
| ev_log_docsis | DOCSIS event log |
| ev_log_unifi | UniFi event log |
| ds_table | Downstream SC-QAM statistics |
| us_table | Upstream SC-QAM statistics |
| ofdm_table | Downstream DOCSIS 3.1 statistics |
| ofdma_table | Upstream DOCSIS 3.1 statistics |
| ci_state_table | Cable interface state |
| sys_stats | System statistics |
| system-stats | Additional system statistics |
| time | Unix epoch seconds |
| time_ms | Millisecond component |
| timestamp | Local device timestamp |
| uptime | Device uptime in seconds |
| bootid | Reported as -1 |

## 10. DOCSIS event log discoveries

Every Inform message in the original capture contained exactly 20 DOCSIS event lines.

The log was unchanged across samples 0000–0002, then changed at sample 0003 and remained unchanged through sample 0013.

The [A5.2.3 frozen replay](analysis.md#a523-exported-log-coverage) supports
the earlier five-minute hypothesis for observed content changes. The median
interval was 300.85 seconds. The internal refresh schedule remains unknown.

Comparison of the two distinct event snapshots:

| Measurement | Count |
|---|---:|
| Previous snapshot | 20 |
| Current snapshot | 20 |
| Common events | 7 |
| Added events | 13 |
| Removed events | 13 |

The snapshots contain seven common events, but the longest exact suffix/prefix overlap is zero. The T3 event at 16:32:14 disappears while older entries remain. Consequently, a simple rolling-window overlap algorithm is insufficient.

A multiset comparison (`collections.Counter`) was validated on the two snapshots. There are 33 observed event occurrences across their multiset union: 17 T3 timeouts and 16 CM-STATUS notices. Persistent deduplication is not implemented yet. Proposed identity: modem, log type, resolved timestamp, full raw message and occurrence index. Track maximum observed multiplicity across snapshots, including reappearances. Identical events that never coexist in a snapshot cannot always be distinguished. Preserve raw snapshots and flag possible gaps rather than claiming lossless event capture.

## 11. RF telemetry and timestamp findings

See `docs/telemetry-notes.md` for detailed field observations. The original capture showed 26 active downstream SC-QAM channels, one downstream OFDM channel, four upstream SC-QAM channels and one upstream OFDMA channel. Treat a slot as active only when locked and its frequency is positive. Some zero-frequency slots misleadingly report `Locked`.

Two snapshots showed temporary zero-frequency/zero-counter values in a contiguous suffix of downstream slots. This may reflect incomplete statistics retrieval, but the cause is unconfirmed. Preserve raw values, mark invalid samples, and compare only adjacent eligible observations over their actual elapsed interval. Never bridge an invalid snapshot. Handle reboot, channel reassignment and counter resets separately. Downstream SNR is reported with a negative sign; preserve raw values until interpretation is validated. Upstream `pwr_1_6` appears bandwidth-normalized; do not compare it directly with aggregate OFDMA power.

The device epoch and local timestamp agreed with Pacific Standard Time in the original capture. DOCSIS event lines lack year and timezone. Future normalization should preserve raw timestamps, infer the year relative to device time, handle DST ambiguity and clock changes, and store UTC when resolvable. `bootid` was -1; use uptime and estimated boot epoch as additional evidence, not a guaranteed unique boot identifier.

## 12. Continuous collector implementation

`uci_monitor/capture.py` manages SSH and tshark subprocesses using a context manager and an OS pipe. SSH is noninteractive and uses keepalives; subprocess diagnostics remain on stderr. Unexpected EOF raises `TransportError`, a retryable subclass of `CaptureError`. Both subprocesses are cleaned up on context exit.

`collect_inform.py` validates the decoded management MAC, prints concise summaries and supports count-limited collection. It does not print complete telemetry. Default capture parameters match section 2 and can be overridden with `--gateway`, `--interface`, `--mac`, `--port`, `--user` and `--key-file`.

### Phase 9 capture session identification

The collector generates one canonical UUIDv4 `capture.collector_id` per invocation. Each call to `run_capture_session()` starts a single pipeline with a fresh canonical UUIDv4 `capture.session_id` and a new `capture.session_sequence` starting at 1. Startup diagnostics report the IDs. Phase 10 reuses this session boundary for replacement pipelines.

The collector adds the fields after decoding and acceptance checks, before append. The sequence advances on successful append, or after the checks with `--no-archive`. Rejections consume no numbers. Storage errors remain fatal. Display failures cannot reuse an accepted number. UTC rollover and supplemental routing preserve both identities and sequence continuity.

The decoder, offline output, modem document and Inform header remain unchanged. Existing records need no migration. Tail recovery validates each optional UUID and positive integer sequence when present and preserves malformed tails for inspection. See [live capture identity](telemetry-notes.md#live-capture-identity).

### Phase 10 capture supervision

`supervise_capture()` runs one pipeline at a time. Only `TransportError` triggers a retry. An unexpected EOF includes the observed SSH and tshark statuses when available. SSH exit 255 and immediate tshark EOF after launch remain retryable. Nonzero tshark status can also accompany truncated upstream input. No diagnostic text parsing is involved. Local launch and cleanup errors, archive or lock failures, key-loading failures and unexpected program errors are fatal. Rejected Inform records keep the current session alive and increment the record failure count.

The session duration covers the pipeline invocation through context exit. Monotonic time controls duration, retry deadlines and actual elapsed backoff, including interrupted waits. After a transport loss, double the delay up to the cap without computing an unbounded exponent. A session lasting at least 300 seconds with at least one accepted record resets the next delay to 5 seconds by default. The default maximum is 60 seconds. Recovery never replenishes the invocation-wide retry budget. See the [collector options and exit policy](../README.md#reconnection-and-shutdown).

Process callbacks stop and reap both children and close pipe descriptors before the supervisor can start a replacement. Each child gets bounded waits of five seconds after terminate and five after kill, including the fallback after a signaling error. A failed cleanup prevents retry. The archive instance and collector-wide lock survive backoff. `close_active_archive()` closes the daily file and releases its lock without changing totals. Subsequent appends re-evaluate publication state. Final shutdown releases directory ownership.

SIGINT and SIGTERM handlers only record shutdown intent. The collector checks it at startup, between records and in short waits during capture and backoff. Pipe reads preserve partial lines across reads and check shutdown even without a complete line. Phase 11 adds deadline checks to this polling loop. Previous handlers are restored after cleanup. The live writer uses nonblocking date lock attempts spaced 100 ms apart. Shutdown during contention cancels the pending record before file access and reports it without counting it. Collector ownership lasts through cleanup. Archive operations already in progress finish before shutdown. Other storage callers retain blocking acquisition by default.

UTC diagnostics and the final summary distinguish failed transports, scheduled delays, actual replacement attempts and per-record errors. Successful recovery alone leaves count-limited completion successful. Intentional shutdown before any records also succeeds unless there was a record or fatal failure. Retry exhaustion and disabled reconnection after an unexpected transport failure exit 1.

### Phase 11 watchdogs and gap reporting

The collector uses two cooperative, session-local monotonic timers. Default limits are 120 seconds without complete nonblank output and 300 seconds without acceptance. Both exclude processing time and can be disabled independently. The reader checks continuously readable input as well as idle waits. Shutdown takes priority over deadlines and does not interrupt durable writes. Indefinitely blocked filesystem operations remain outside watchdog coverage.

Each timeout unwinds the capture context and uses Phase 10 supervision. The summary separates ordinary transport losses, each watchdog reason and record rejections. Gap warnings use decimal capture timestamps across sessions in one invocation. The default positive threshold is strictly over 60 seconds. Equal timestamps and regressions remain observable independently. No automatic tuning, causal inference, persistent lifecycle log or historical replay is included. See [options](../README.md#capture-watchdogs-and-observation-gaps) and [timing details](telemetry-notes.md#phase-11-watchdogs-and-capture-gaps).

The live reader bounds pending input at 16 MiB per line and resynchronizes after the next LF. The summary counts oversized and invalid UTF-8 frames separately from record rejections. Live timestamp validation uses the storage UTC range before append in both modes. A local 40-digit decimal context preserves gap differences through 28 fractional places across the supported range. The storage format and recovery rules are unchanged.

### A5.1 and A5.1R exploratory analysis

The [offline analysis scripts](analysis.md) produce DOCSIS event, channel
statistics and RF transition reports for a single uncompressed JSONL archive.
The shared reader fixes one byte boundary per invocation. Capture extrema
define the reporting period, while archive order defines first observation.
The event report flags ambiguous local times. Frequency availability counts
distinct snapshots and reports duplicate rows.

Reference power uses equally weighted frequencies with valid power in every
snapshot after taking the median of duplicate readings. It is unavailable
when no frequency qualifies.

**Implementation validation** passed all 30 synthetic analysis tests using
Agg with Matplotlib UserWarning treated as an error. All 291 collector
regression tests also passed. These checks used no live telemetry.

**Exploratory findings** in sections 10 and 11 describe earlier observations.
The December 16 windows, transition markers and four upstream frequencies
are incident-specific inputs. The synthetic tests do not validate those
observations, their causes or the accuracy of any outage inference.
Persistent event storage, general archive replay and cross-file deduplication
remain future work.

### A4.1 downstream codeword counter analysis

[The A4.1 tool](analysis.md#a41-downstream-codeword-counters) compares
slot and frequency pairs in acquisition order. It rejects ambiguous channel
identities, invalid counter or uptime samples, decreases and timing gaps.
The six CSVs and three plots distinguish changing channel populations from
complete fixed-reference comparisons. Window totals require both endpoints
inside the window. Observed increments cannot identify exact error times.

The 36 A4.1 tests bring the synthetic analysis suite to 66 passing tests with
Agg and UserWarning treated as an error. All 291 collector tests passed.

**Operational validation passed.** The [frozen Incident 001 analysis](analysis.md#incident-001-operational-validation)
reproduced all principal numerical findings for the 19-frequency reference
population. Across 3,175 snapshots, 3,168 comparisons were complete, 3 partial
and 3 unavailable. Complete comparisons totaled 143,270 uncorrectable
increments. Incident coverage was 100%, with 13,511 correctable and 83,123
uncorrectable increments. Baseline and recovery each had zero uncorrectable
increments on the reference channels.

### Validation results

| Test | Result |
|---|---|
| Five-message capture | 5 decoded, 0 failures, 99.3 seconds |
| Ctrl-C capture | 3 decoded, 0 failures, exit status 0 |
| Local and remote process checks | No leftover capture processes detected in either test |
| Automated decoder tests | 18 passed |
| Automated capture tests | 13 passed |
| Automated storage tests | 10 passed |
| Automated locking tests | 11 passed |
| Writer and collector integration tests | 12 passed |
| Storage durability and safety tests | 21 passed |
| Verified compression tests | 28 passed |
| Publication and recovery tests | 31 passed |
| Supplemental archive and timestamp tests | 20 passed |
| Compressor CLI and discovery tests | 23 passed |
| Phase 9 capture identity and recovery tests | 13 passed |
| Phase 10 reconnection and shutdown tests | 45 passed |
| Phase 11 watchdog and gap tests | 46 passed |

Run tests from the repository root:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

All 291 tests passed, including the previous 279. Twelve review regressions covered oversized input with watchdogs disabled, resynchronization, framing counters, shutdown, timestamp rejection in both modes, UTC boundaries and decimal precision. Phase 11 synthetic checks covered controlled monotonic deadlines, processing delays, retry and shutdown precedence, decimal gap boundaries, rollover, supplements and bounded cleanup of stalled local Python children. Phase 10 validation used synthetic records, mocked pipelines, controlled monotonic time, local Python subprocesses, pipes and cross-process lock contention. It included compression during backoff and subsequent supplemental routing. Section 14 records live validation of normal Phase 9 identity behavior. Reconnection and watchdog intervention passed isolated CLI validation. Real transport recovery and live watchdog intervention remain unverified.

## 13. Persistent telemetry archive

`uci_monitor/storage.py` provides `TelemetryArchive` and `StorageError`. Complete decoded records are the authoritative historical data source; future event and metrics databases should be rebuildable from them.

- Compact UTF-8 JSONL, one complete record per line.
- Daily files named `inform-YYYY-MM-DD.jsonl`, using UTC packet capture date.
- Append across restarts; recover incomplete trailing lines on reopening.
- Flush each record and fsync by default; this reduces but does not eliminate crash-loss risk.
- Archive directory mode 0700 and file mode 0600.
- Exclusive directory ownership and daily locks for cooperating writers.
- Append later arrivals for a published date to its uncompressed supplemental archive.
- Storage errors should terminate collection rather than silently discard data.

Collector storage options: `--archive-dir` (default `data/telemetry`), `--no-archive`, `--no-fsync`. Archiving is enabled by default.

Validation: 14 offline records restored exactly, 246,113 bytes; live collection archived five records (87,802 bytes), followed by three more after restart. All eight records were valid JSON with 70 document fields and strictly increasing capture timestamps. File and directory permissions were verified. TCP stream numbers restarted at zero, so frame and stream numbers are not globally unique identifiers.

### Writer locking

Use `collector_lock(directory)` for exclusive nonblocking collector ownership and `archive_lock(directory, day, blocking=True)` for an exclusive UTC date lock. Pass a `datetime.date` and set `blocking=False` to skip a busy date. Both context managers yield the lock path and close descriptors on exit. Nonblocking contention raises `LockBusy`. Filesystem failures propagate as `OSError`.

Use an existing private local directory with trusted parent directories. Keep `.collector.lock` and `.inform-YYYY-MM-DD.lock` in place permanently. File existence does not indicate ownership. Only cooperating processes honor these advisory locks. The upgraded collector held both locks during validation. Section 14 records the independent contention checks.

`TelemetryArchive` claims the directory on context entry, before capture starts, or on first direct append. Direct callers must call `close()` in a finally block. The blocking date lock covers the compressed-file check, recovery and all writes. Rotation closes the file before releasing the date lock and retains directory ownership throughout. Shutdown releases directory ownership last. A busy directory stops startup with a distinct diagnostic. The collector bypasses both locks with `--no-archive`.

### Supplemental archives

On rotation the writer acquires the exclusive UTC date lock before inspecting names. With no final gzip or supplement it opens the usual JSONL. With a regular `inform-YYYY-MM-DD.jsonl.gz`, it appends only to `inform-YYYY-MM-DD.late.jsonl`, including when the original JSONL was retained. The writer never opens the published gzip or retained base for writing. It checks filesystem metadata without decompressing or certifying gzip contents.

A recognized interrupted publication with exactly two matching gzip links permits supplemental writing. Both names stay intact for later recovery. Unknown links, unsafe file types and symlinks fail explicitly. If a supplement exists without its final gzip, the writer and compression entry points reject the date even if a base JSONL exists. Preserve the files for manual inspection. Do not recreate a base or discard the supplement.

The writer logs the selected supplemental path on opening. The same directory ownership and date lock apply until file closure. The compressor skips a busy date through `LockBusy`. A reopened supplement gets the normal regular-file checks, mode `0600`, directory sync, checked writes, flush, fsync and non-destructive recovery. A damaged suffix uses `inform-YYYY-MM-DD.late.jsonl.recovery-<random>.bin`. The same `sync=False` limitations apply. `append()` and `current_path` identify the actual file. Counters include successful writes to either destination.

The date comes from the original capture timestamp. Decimal epoch strings are floored to whole seconds before UTC conversion, including negative values. ISO strings with offsets convert to UTC, and naive ISO strings are interpreted as UTC. The writer stores the supplied timestamp unchanged. Existing float inputs cannot regain precision already lost before storage. A clock regression can reopen an earlier date without changing the policy.

Future readers should group exact filenames by UTC day. Read the base JSONL when unpublished. For a published date use the verified gzip once, checking any retained JSONL for agreement before treating it as a duplicate. Flag conflicts or missing gzip counterparts for inspection. Include the supplemental JSONL once in addition to the base. Exclude scratch files, locks and recovery binaries. Arrival order may differ from capture order. Neither compression nor interrupted-publication recovery includes supplemental bytes in a digest or removes them. The compressor discovers supplemental names for consistency checks. Supplemental compression, merging, numbering and historical replay remain pending.

### Recovery and durability

The private local archive directory must belong to the effective user and have mode `0700`. The writer creates a missing directory with that requested mode. It rejects an unsafe existing directory without changing it. Trusted parents and cooperating processes remain necessary. The writer checks daily files before opening and again by descriptor, requires singly linked regular files and uses no-follow and nonblocking open flags. It sets daily files to `0600`. Lock file permissions are adjusted only after acquisition.

Recovery examines the unterminated suffix on each daily open under the date lock. Empty files and newline-terminated records are left alone. This does not validate earlier lines or authenticate archived content.

1. For a UTF-8 JSON object with object-valued `capture`, `header` and `document`, check a usable capture timestamp, nonnegative integer frame, TCP stream and payload length, and a colon-delimited MAC. Reject duplicate keys and nonfinite numbers. Leave document fields unrestricted. Restore a missing newline without reserializing valid bytes.
2. Otherwise, save the exact suffix in a new mode-`0600` file named `inform-YYYY-MM-DD.jsonl.recovery-<random>.bin` alongside the archive. Exclusive creation prevents overwrite. Flush and fsync the copy, close it, then fsync the directory. Only then truncate at the last newline, or to zero when there is no complete line. Flush and fsync the repaired archive before appending. Warnings include paths and byte counts without telemetry contents.
3. Creation, write, close or sync failure during preservation stops storage with the original bytes intact. After successful preservation a truncate or archive sync failure can leave either archive state on restart. Keep all recovery files for manual review. Interrupted operations can leave partial or duplicate copies. No recovery file is automatically replayed or deleted.

With synchronization enabled, `uci_monitor.filesystem.sync_directory()` calls `os.fsync` on the archive directory on each daily open, including creation and retries, and after recovery file publication. Each successful append flushes and fsyncs before counters advance. A short write closes the daily file so a retry rechecks the tail. Failed syncs propagate as storage failures. Bytes may already have reached disk even when an operation reports failure. Check for duplicates before manual replay.

`sync=False` (`--no-fsync`) retains locking, safety checks, preservation, checked writes and flushing, but skips file and directory fsync throughout. Power loss can then persist truncation before the recovery copy. Even with synchronization, guarantees depend on the OS, filesystem and storage hardware. Newly created ancestor directory entries are not separately synchronized. Parsing loads the entire unterminated suffix into memory. Raspberry Pi power-loss validation remains pending.

### Verified temporary gzip copies

`uci_monitor.compression.prepare_compression(directory, day, level=6)` is a context manager for one explicit UTC `datetime.date`. It requires an existing private archive directory. It takes the writer's exclusive date lock without waiting before inspecting the source. It enforces the same grace period as publication. It does not validate individual JSON records.

The source must be a nonempty, newline-terminated, singly linked regular file. The library opens it read-only with no-follow and nonblocking flags. It compares device, inode, size, nanosecond modification and status-change times, and link count on the open descriptor and directory entry. It rechecks after hashing, compression and verification. These checks assume trusted parents, a private local directory and cooperating writers. Normal reads may update access times.

The library hashes the original, streams a second pass into gzip, then decompresses the finalized copy through EOF for an independent SHA-256 and uncompressed byte-count comparison. Each pass uses 128 KiB chunks. The second source pass trades additional disk reads for a baseline independent of the compression code. The gzip header omits the source filename and uses zero modification time. The writer finishes the gzip trailer before flushing and synchronizing the underlying temporary file.

The yielded `PreparedArchive` exposes `source_path`, `temporary_path`, `source_identity`, `temporary_identity`, `digest` and `check_source()`. Preparation alone never publishes. Use the high-level operation below separately, outside this context, to avoid taking the lock twice. Lower-level `open_source`, `stream_digest`, `temporary_gzip` and `verify_gzip` do not acquire locks. Callers working on archives must hold the corresponding date lock throughout.

| Outcome | Caller action |
|---|---|
| `LockBusy` | Skip the date and retry later |
| `InvalidArchive` | Leave the candidate alone and inspect its eligibility |
| `SourceChanged` (an `InvalidArchive`) | Discard the result and investigate concurrent changes |
| `VerificationError` | Reject the gzip copy |
| `OSError` | Report the filesystem failure, including a missing source or failed sync |

Temporary files use exclusive creation with mode `0600` and names like `.inform-<random>.gz.tmp`. On exit the temporary context only removes its own singly linked scratch file. It leaves a second link to a published archive for recovery when interrupted. Cleanup errors propagate.

### Atomic publication and recovery

The [Solstice publication](#historical-compression-validation) passed after the eligibility cutoff. Supplemental routing has synthetic validation only. Live archive access requires explicit authorization.

`compress_archive(directory, day, *, keep_original=True, level=6, grace_hours=24, now=None)` handles one explicit UTC date. Both this operation and `prepare_compression` acquire the writer's nonblocking date lock independently. Each evaluates eligibility inside that lock. Supply an aware datetime for deterministic tests, otherwise the current UTC time is used. The grace period is a finite nonnegative number of hours after midnight ending the archive day. December 15 first qualifies at December 17 00:00 UTC by default. Zero permits yesterday, never today or a future day.

The publication state table considers only the base and gzip. A supplement without a gzip raises `InvalidArchive`. The result has `action` and `original_retained` fields. The latter is true only when a source remains after publication or recovery. Set `keep_original=False` explicitly to request removal.

| Files present | Action and behavior |
|---|---|
| JSONL only | `published` after verification, atomic linking and synchronization |
| Both | `recovered` after independent comparison and synchronization, without recompression |
| Gzip only | `already_compressed` leaves the files untouched. This does not certify gzip integrity |
| Neither | `missing` leaves archive names absent |

The lock spans inspection through the final directory sync. Busy dates raise `LockBusy`, ineligible dates raise `IneligibleDate`, and invalid grace periods raise `ValueError`. Conflicts raise `VerificationError`, `SourceChanged` or `InvalidArchive`. Filesystem errors propagate as `OSError`, including `FileExistsError` if a destination appears during linking.

1. Prepare and verify a private gzip. Recheck source and temporary fingerprints. Publish the final `inform-YYYY-MM-DD.jsonl.gz` atomically with `os.link`, which fails if that name exists. Synchronize the directory.
2. Check both names refer to the same two-link inode. Remove the temporary name and synchronize the directory again. Check identity, size, mtime, ownership and mode across expected link-count and ctime transitions. Independently verify the published bytes again.
3. For an existing pair, open both files read-only and compare the full decompressed SHA-256 and byte count with the original. Recheck descriptors and names before and after syncing the gzip and directory. If exactly two links exist, require a same-directory scratch name matching `.inform-[a-z0-9_]{8}.gz.tmp` on the same inode. Remove only that verified extra name, sync the directory and verify again. Unknown links are an error. Unrelated scratch files and recovery binaries are left alone.
4. Revalidate both names. When removal is requested, unlink only the original and sync the directory. An error before unlink leaves the source in place under the cooperating-writer assumption. A failed first directory sync or scratch unlink may leave a two-link gzip. A later failure may leave an ordinary pair. Retry the same date to verify those states. `RemovalError` means the source may already be gone and durability or cleanup is uncertain. Inspect before retrying. A gzip-only retry does not certify a previous directory sync.

The filesystem must support hard links, read-only file sync and directory sync. There is no overwrite fallback. The lock protects cooperating processes, with trusted parents and a private local directory. Name checks do not defend against arbitrary hostile directory mutation. A crash can leave sensitive scratch files for manual inspection. Scheduling and expiration remain pending.

### Batch processing

The [compressor CLI](../README.md#standalone-archive-compressor) requires an explicit private directory. Without `--date`, it groups exact `inform-YYYY-MM-DD.jsonl`, `inform-YYYY-MM-DD.jsonl.gz` and `inform-YYYY-MM-DD.late.jsonl` names by valid calendar date and sorts chronologically. It ignores scratch files, recovery binaries, lock files and noncanonical dates. Discovery collects names without following symlinks. A canonical symlink or unsafe file is a conflict on inspection. A supplied date bypasses enumeration.

Discovery and `preview_archive()` are advisory. Dry-run checks names, metadata and eligibility without reading payloads, changing permissions, taking locks or creating any files. Its prospective counts are separate from completed actions. It cannot detect a busy date, establish content equality or predict successful publication. Ordinary filesystem access times can change.

For real work the CLI delegates each date to `compress_archive()`, which revalidates state and measurements under the date lock. The result adds defaulted `original_bytes` and `gzip_bytes` fields excluded from equality comparisons for compatibility. Sizes refer to logical file lengths. Gzip-only dates contribute their existing compressed length and zero original bytes. Successfully recovered pairs contribute existing gzip bytes, never newly published bytes. The signed net change is newly published bytes minus confirmed JSONL removal bytes. It excludes block allocation, locks, temporary files, supplements and all failed operations, including uncertain removals. Dry-run reports no measured byte change.

Busy, ineligible and vanished discovered dates are skips. A missing explicitly selected date is an error. Conflicts and ordinary filesystem failures are counted separately and the batch continues. `RemovalError` stops the batch immediately. The last unlink may already have succeeded. An interrupt stops scheduling further dates and returns 130. Inspect interrupted dates before retrying. Exit 0 covers ordinary completion, 1 covers operational errors and 2 covers argument errors.

### Compression measurements and policy

| Metric | Measured or estimated value |
|---|---:|
| Sample records | 14 |
| Uncompressed bytes | 246,113 |
| Gzip level 6 bytes | 8,870 |
| Compression ratio | 27.75:1 |
| Savings | 96.4% |
| Estimated raw storage/day | 69.04 MB |
| Estimated compressed storage/day | 2.49 MB |
| Estimated compressed storage/year | 0.91 GB |

Estimates assume a 22-second interval and extrapolate a five-minute sample; long-term compression may differ. Proposed policy is indefinite retention by default, optional expiration, and gzip compression of completed UTC days. Current-day archives remain uncompressed. Publication passed on Solstice. Interrupted publication recovery has synthetic coverage.

## 14. Phase 8 operational validation on Solstice

Immediate checks and historical compression passed. Original removal remains untested and requires separate authorization.

The implementation baseline was `ab52fea` (Implement standalone archive compression CLI and date discovery). All 187 automated tests passed on Solstice in 0.563 seconds.

### Pre-upgrade collection

The initial sample contained 351 valid JSON records and zero invalid records. Mean record size was 17,598.8 bytes and the median capture interval was 22.117 seconds.

Two gaps longer than 60 seconds were consistent with earlier intentional collector restarts. TCP stream numbers reset while modem uptime continued to increase. During continuous collection there were no unexplained gaps longer than 60 seconds and no clock regressions.

### Coordinated collector upgrade

The original collector stopped gracefully. Local process and open-file checks after shutdown found no remaining capture processes or open archive descriptors.

| Final pre-upgrade archive measurement | Value |
|---|---|
| Archive | `inform-2026-12-16.jsonl` |
| Records | 371 |
| Bytes | 6,529,202 |
| SHA-256 | `13f9bdaf63fc66e11ada24b6cc659fa7cbd1ea048278872972a716aed3454ee4` |

The upgraded collector resumed collection at **2026-12-16 05:04:41.504 UTC** and successfully appended new telemetry. An independent SHA-256 check of the first 6,529,202 bytes matched the pre-upgrade digest, confirming byte-for-byte preservation of the original prefix. The table describes that prefix only. The completed daily archive includes later appends.

### Live concurrency and compressor dry-run

- The archive directory had mode `0700`. The active archive and both advisory lock files had mode `0600`.
- Open-file inspection confirmed that the collector held descriptors for the active archive, the collector-wide lock and the daily archive lock. Independent nonblocking attempts to acquire each lock raised `LockBusy`.
- The compressor dry-run examined one date and correctly skipped it as ineligible. It reported zero publications, recoveries, conflicts or failures and no archive modifications. Exit status was `0`.

### December 17 rollover and session validation

The read-only check on Solstice ran from 17:28:07 to 17:29:33 UTC at
checkout `654c501`. Each read used the size of the opened file as its
byte limit. Only newline-terminated records counted toward validation.
The second observation gave these results.

| UTC archive | Bytes | Valid records | Legacy | Identified |
|---|---:|---:|---:|---:|
| December 16 | 60,683,842 | 3,448 | 3,448 | 0 |
| December 17 | 45,248,165 | 2,564 | 2,345 | 219 |

Both files had mode `0600`. Neither contained invalid complete records,
incorrect UTC dates, timestamp regressions, equal adjacent timestamps
or incomplete trailing bytes.

**Historical automatic UTC rollover passed.** The last December 16 capture
at 23:59:55.839921 UTC and the first December 17 capture at 00:00:15.986246
UTC were 20.146325 seconds apart. TCP stream numbers advanced from 3,076
to 3,077 and frames from 40,952 to 40,966. Beyond correct date partitioning,
the prior collector's shutdown totals matched the archive exactly across
midnight. The 3,077 records after the verified 371-record prefix and the
first 2,345 December 17 records accounted for all 5,422 records and
95,507,206 bytes archived by that invocation.

**Expected collection interruption.** The operator stopped collection for
the commute. The interval from 06:27:09.448610 to 08:08:43.143528 PST on
December 17 was 6,093.694918 seconds between accepted observations.
Reported modem uptime rose from 242,459 to 248,553 seconds, an increase
of 6,094 seconds consistent with no reboot. The interval does not measure
process downtime or establish an outage, a missing-event count, automatic
reconnection or watchdog intervention.

**Normal session identity passed.** The resumed collector started at
08:08:24 PST. Its first 219 accepted observations shared one collector ID
and one distinct session ID. Both canonical UUIDv4 values matched startup
diagnostics. Session sequences ran consecutively from 1 through 219.
The preceding records were legacy observations without identity fields.

**Continued collection passed.** Over 75.07 seconds the December 17 archive
grew from 45,194,766 to 45,248,165 bytes. Its original prefix matched
byte-for-byte and three new valid records continued the same session with
sequences 217–219. The final process inspection showed open descriptors
for the active archive and both lock files. No locks were requested.
The completed December 16 archive retained its size and SHA-256 digest
`88603ba37a24fc701e5f5effa9e47eb2ec1d0052c33e4e71a03a88bf31b41f6f`.

Private evidence, field definitions and offline verification instructions
are in `data/analysis/rollover.ctSR7OVi/`. The SHA-256 of `SHA256SUMS` is
`31cf0ca2eae934d2975c169f64ffc6982ef38fc3dee997ec8bc21e3fa71978f5`.

### Isolated collector CLI validation

**Phases 9–11 complete in isolation.** On December 17, 2026, 17:44:59–17:45:09
UTC, nine independent CLI cases across five scenario groups passed on
Solstice at revision `b3ddace8c762a78e68aaa8202bfc358ea303071d`.
The production CLI decoded encrypted synthetic Inform frames and used the
normal archive writer with synchronization enabled. Only local stand-ins
for SSH and tshark were on the subprocess search path.

| Scenario and case | Sessions | Accepted | Elapsed (s) | Exit |
|---|---:|---:|---:|---:|
| Identity, first invocation across synthetic UTC midnight | 1 | 4 | 0.1054 | 0 |
| Identity, second invocation on the same archives | 1 | 2 | 0.0583 | 0 |
| Reconnection and bounded backoff | 6 | 6 | 4.8099 | 0 |
| Watchdog, idle pipeline | 2 | 2 | 1.1117 | 0 |
| Watchdog, continuous rejected input | 2 | 2 | 1.3996 | 1 |
| Observation gap boundaries | 3 | 8 | 0.7417 | 0 |
| Shutdown during active capture | 1 | 2 | 0.4466 | 0 |
| Shutdown during stalled capture | 1 | 1 | 0.5916 | 0 |
| Shutdown during reconnect backoff | 1 | 1 | 0.3490 | 0 |
| **Total** | **18** | **28** | | |

All nine collector IDs and 18 session IDs were distinct canonical UUIDv4
values. The collector ID persisted across reconnects. Each productive
session started at sequence 1. Both IDs and the sequence continued across
synthetic midnight. The second invocation preserved the original archive
bytes. All accepted records appeared once in order, with complete ending
newlines. No fixture subprocesses or locks remained after exit. All 36
children exited. During backoff the collector retained its lifetime lock
and released the daily lock.

**Backoff.** The five scheduled delays were 0.2, 0.4, 0.5, 0.5 and 0.2 seconds.
Elapsed times from scheduling to the next session diagnostic were 0.2051,
0.4051, 0.5045, 0.5052 and 0.2039 seconds. Reported backoff totaled 1.823
seconds. A 1.35-second attempt without accepted records did not reset the
delay. A session with two accepted records held for 1.35 seconds met the
1.2-second health threshold and reset the delay after the 0.5-second cap.

**Watchdogs.** Idle and accepted-record deadlines were 0.8 and 1.1 seconds
respectively. Wall time runs from the first accepted record diagnostic to
the failure diagnostic after cleanup. Both pipelines restarted successfully.

| Input | Monitored (s) | Wall (s) | Retry wait (s) |
|---|---:|---:|---:|
| Silence | 0.801749 | 0.8055 | 0.2018 |
| Malformed lines every 60 ms | 1.103910 | 1.1097 | 0.2033 |

The 18 rejected lines explain the expected exit status 1. The gap case
verified strict threshold comparison within and across sessions, equality
and regression handling. See [timing semantics](telemetry-notes.md#phase-11-watchdogs-and-capture-gaps).

**Shutdown.** Signal-to-exit times were 0.1827 seconds for active capture
(SIGINT), 0.1870 seconds for stalled capture (SIGTERM) and 0.1052 seconds
for SIGTERM during a scheduled four-second retry. No replacement started
after shutdown. Accepted records survived all three exits.

**Private evidence and replay.** The ignored directory
`data/analysis/cli-e2e.BkAvqqZk/` preserves the harness, stand-ins, fixtures,
arguments, process logs, archives and results. Use `verified/` and
`verified.jsonl` for the accepted run. The directories named `trial/` and
`final/` document earlier harness corrections. The SHA-256 of the 259-entry
`SHA256SUMS` is `183cc849c645d55c111edf1f4326c3c9c3e5eb7617d9590e8ca5088a98ad941f`.
Verify the manifest before reuse. For a future Linux or Raspberry Pi replay,
copy `harness.py` and `stub.py` together into a fresh private directory under
`data/analysis/` and follow the provenance and replay instructions in
`report.md` with that new directory. Run only the harness, never the saved
collector arguments directly.

### Session follow-up checks

- [x] Verify new collector and session IDs and sequence reset across a [planned Solstice restart](#solstice-restart).

- [ ] Confirm ID and sequence continuity through UTC rollover on the current version. The validated midnight boundary predates identification.
- [ ] Validate real gateway communication and SSH transport recovery under separate authorization.
- [ ] Under separate authorization, verify how actual OpenSSH interprets the
  option terminator, constructed destination and remote tcpdump command.
  Confirm the remote shell passes the intended interface and filter arguments.
- [ ] Verify real tshark packet processing and watchdog recovery on a live pipeline.
- [ ] Validate operation on Raspberry Pi, including a separate isolated harness replay.

### Historical compression validation

On Solstice, revision `7a087b0` used a temporary private TOML file with gzip
level 6 and a 24-hour grace period. A date-specific dry run skipped December 16
before 2026-12-18 00:00 UTC and selected it after the cutoff. At 00:00:16 UTC
the compressor published one gzip under the daily lock in 0.234 seconds.

The retained 60,683,842-byte JSONL produced a 1,349,353-byte gzip (44.97:1).
Independent decompression with the system gzip utility reproduced all 3,448
newline-terminated records, the byte count and the SHA-256 recorded above.
The original retained its inode, size, mtime, ctime and digest. Both files
had mode `0600`. Removal was neither requested nor tested.

The same collector process switched from December 17 to December 18 across
UTC midnight. It held the current archive and both lock files open before and
after publication. The active archive grew from 17,805 to 53,414 bytes by
00:00:59 UTC. These metadata checks showed continued writing without reading
active records or verifying sequence continuity across rollover.

### Solstice shutdown

The operator intentionally stopped collection for the commute at
`2026-12-18T00:04:52Z`. The last accepted capture was
`2026-12-18T00:04:38.691Z`. The operator reported 1,320 records and
23,462,829 archived bytes in 28,588.3 seconds, with zero decoding failures,
transport failures, reconnections, watchdog failures or detected capture gaps.
The shutdown summary describes one capture session. This run did not exercise
transport recovery.

### Solstice restart

Read-only validation on December 18 UTC at repository revision `c563338`
found 13 valid pre-shutdown records in the December 18 archive, sequences
1,308–1,320. The final capture at 00:04:38.691336 agrees with the shutdown
reference to the reported millisecond. The first resumed capture at
02:15:52.692517 had new collector and session UUIDv4 values and sequence 1.

The **7,874.001181-second** interval between captures represents planned
operator downtime for the commute. It does not measure exact process
downtime or establish an ISP outage, transport failure or watchdog recovery.

At 02:31:03 and 02:32:15 UTC, the same process held the same archive
open in append mode and had both lock files open. Each read stopped at
the size measured on its read-only descriptor. Over 72.14 seconds the
file grew from 959,885 to 1,013,276 bytes (54 to 57 complete records).
The SHA-256 of the first 959,885 bytes matched at both checks. The resumed
session advanced from 41 to 44 consecutive records, ending at 02:31:55.505452.
Both checks found strictly increasing capture times, correct UTC dates,
zero invalid complete records and no unterminated tail.

No pre-shutdown snapshot was available to verify byte-for-byte preservation
across the restart. The earlier day was outside this check, so the full
invocation byte count and midnight identity continuity remain unverified.

### Overnight Solstice collection

The December 17–18, 2026 overnight review (PST) covered captures from
02:15:52.692517 to 14:53:19.288186 UTC on December 18, starting with the
first record after the [planned restart](#solstice-restart). Over **12 h
37 m 26.596 s**, one collector instance and one capture session produced
2,054 accepted records numbered consecutively from 1 through 2,054.
Capture intervals ranged from 20.068 to 24.614 seconds with a median
of 22.126 seconds. No gap exceeded 60 seconds. Neither capture timestamps
nor reported modem uptime regressed.

The fixed 36,773,216-byte archive prefix contained 2,067 valid complete
records, including 13 from before the restart, with no invalid records or
partial tail. A subsequent valid append added 17,804 bytes and continued
the same session at sequence 2,055. This check provides no independent
evidence of Internet availability or latency throughout the window.

See the [periodic T3 observations](analysis.md#overnight-t3-observations)
and [801 MHz follow-up](findings/2026-12-16-rf-regimes.md#december-18-follow-up).

### Operational precautions

Solstice was collecting at the last check. Recheck process state before any authorized transition. Do not start or restart a collector without authorization. Do not start a second writer against the same directory. Healthy collection alone cannot demonstrate automatic recovery.

Do not access secrets, actual captures, decoded telemetry or live archive contents without explicit authorization. Do not modify the gateway or install software on it. Keep sensitive data outside Git; consider moving production data and credentials outside the development workspace. Git ignore rules are not access controls.

## 15. Revised development roadmap

Reliable permanent collection on the Raspberry Pi remains the deployment priority. Exploratory analysis proceeds independently. Historical archives allow later replay and correction of analytical algorithms.

**Isolated end-to-end CLI validation of Phases 9–11 is complete.** Phase 8 historical compression passed with the original retained.

1. Retain the verified December 16 original unless removal is separately authorized. Never compress an active file.
2. Complete the [session follow-up checks](#session-follow-up-checks) under separate authorization.
3. Keep retention deferred to Phase 12.3. Preserve explicit authorization for
   original removal and keep automatic deletion disabled.
4. Deploy on Raspberry Pi with systemd, secure credentials and appropriate service permissions. Verify restart, shutdown, recovery and long-running operation.
5. Implement archive replay, SQLite DOCSIS/UniFi event storage, timestamp normalization, persistent multiset deduplication and possible event-log gap detection.
6. Implement RF metrics processing, counter validation, error rates, historical aggregation and visualization.

**Medium-priority workstream** — [Secure Storage and Management of Sensitive Project Data](#secure-storage-and-management-of-sensitive-project-data).
Plan this independently of the numbered milestones. It does not gate Phase 12.2,
operational validation, collector reliability work or Raspberry Pi deployment.

### Phase 13 — Permanent Collector Deployment

Follow the [deployment architecture](deployment.md) and
[ordered acceptance gates](deployment-validation.md). Manual installation
and single-date compression with original retention are the initial policy.

| Phase | Milestone | Status |
|---|---|---|
| 13.1 | Specification, operational procedures and blocked service drafts | Specification complete |
| 13.2.1 | [Deployment policy and readiness results](deployment.md#deployment-policy-and-configuration-checks) | Complete, synthetic validation passed |
| 13.2.2a | [Storage policy and identity evaluation](deployment.md#storage-identity-evidence) | Complete, synthetic validation passed, native Linux acceptance pending |
| 13.2.2b | [Directory ownership, permissions and symlink protection](deployment.md#directory-safety-evidence) | Complete. Synthetic validation passed. Native Linux acceptance pending |
| 13.2.2c | [Free space, inode availability and capacity readiness](deployment.md#capacity-evidence) | Complete. Synthetic validation passed. Native Linux acceptance pending |
| 13.2.2d.1 | [Integrated storage readiness evaluation](deployment.md#integrated-storage-readiness) | Complete. Synthetic validation passed. Native Linux acceptance pending |
| 13.2.2d.2a | [Linux mount acquisition](deployment.md#linux-mount-acquisition) | Complete. Synthetic validation passed. Native Linux acceptance pending |
| 13.2.2d.2b | [Descriptor-associated filesystem UUID acquisition](deployment.md#descriptor-associated-filesystem-uuid) | Complete and published, native acceptance pending |
| 13.2.2d.3a | [Structural directory acquisition](deployment.md#structural-directory-acquisition) | Complete. Synthetic validation passed. Native Linux acceptance pending |
| 13.2.2d.3b.1 | [Execution credentials and service identity](deployment.md#execution-credential-evidence) | Complete. Synthetic validation passed. Native Linux acceptance pending |
| 13.2.2d.3b.2 | [Effective access acquisition and denial classification](deployment.md#effective-access-evidence) | Complete and published. Synthetic validation passed. Native Linux and service-context acceptance pending |
| 13.2.2d.4a | [Descriptor capacity acquisition](deployment.md#descriptor-capacity-acquisition) | Complete and published. Synthetic validation passed. Native Linux acceptance pending |
| 13.2.2d.4b | [Coordinated observation and revalidation](deployment.md#coordinated-storage-observation) | Complete and published. Synthetic validation passed. Native Linux acceptance pending |
| 13.2.2d.4c | [Evidence assembly, assurance interfaces and integrated reporting](deployment.md#storage-assessment) | Complete and published. Synthetic validation passed. Production assurance and native acceptance pending |
| 13.2.2e.1 | [Native storage acceptance design](native-storage-acceptance.md) | Approved and complete. Execution tracked under e.2c |
| 13.2.2e.2 | [Isolated ARM64 Debian mechanism validation](native-storage-acceptance.md#internal-e2-gates) | Lab preparation complete. Runner published. Guest execution suspended at the recorded checkpoint |
| 13.2.2e.2a | [Laboratory preparation](lab-qualification.md) | Complete with local firmware limitation |
| 13.2.2e.2a.4a.1 | [Serial management qualification](lab-qualification.md#serial-qualification) | PASS on Kepler, stages A–D. Separate 70-test controller baseline |
| 13.2.2e.2a.4b | [DVD-only diagnostic provisioning](lab-qualification.md#dvd-only-diagnostics) | PASS on Kepler, 318 packages |
| 13.2.2e.2a.3c | [Supplementary dependency acquisition](lab-qualification.md#supplementary-wheels) | PASS, three verified wheels |
| 13.2.2e.2a.4c | [Offline application verification](lab-qualification.md#offline-application-verification) | PASS, 1,158 primary tests on Kepler |
| 13.2.2e.2a.5 | [Scratch storage, lifecycle and recovery](lab-qualification.md#scratch-storage-and-recovery) | PASS with firmware limitation. Separate 88-test profile result (70 inherited, 18 new) |
| 13.2.2e.2b | [Native acceptance runner and fixtures](native-runner.md) | Complete and published. 73 synthetic runner tests passed |
| 13.2.2e.2c | Guest native execution | [Kepler guest results](native-runner.md#kepler-guest-results). Suspended. 152 of 162 selectable V records passed, 10 NOT_RUN. Remaining qualification and tickets require separate approval |
| 13.2.2e.3 | Lagrange SSD commissioning and target repeats | H1/H2 operator observations complete with qualifications. Native target cases remain NOT_RUN. H3 on hold pending review and separate authorization |
| 13.2.2e.4 | Actual collector and compressor context acceptance | Not run, pending launcher, unit and assurance review |
| Later 13.2 increments | Clock evidence, health checks, launcher and sustained retry | Pending |
| 13.2.7 | [Debian packaging and release engineering](debian-packaging.md) | Direction approved in principle. Architecture, dependency compatibility and lifecycle decisions pending. Lifecycle acceptance in 13.4 and installation in 13.5 remain gated |
| 13.3 | [Lagrange inventory](deployment.md#initial-lagrange-inventory) and native dependency validation | Partial. [LC-04A](#lc-04-foreground-runtime-acceptance) accepted with qualifications for M1. Native A1 remains open |
| 13.4 | Synthetic Linux service and filesystem commissioning | [LC-04B](#lc-04-foreground-runtime-acceptance) accepted with qualifications for M1 foreground work only. Full service commissioning pending |
| 13.5 | Provisioning and real transport validation | M1, M2 and M2B PASS. Provisional 24-hour run underway. Production gates remain open |
| 13.6 | Single-writer cutover to a new archive and rollback readiness | Pending |
| 13.7 | Rollover, manual compression and reliability observations | Pending |
| 13.8 | Review bounded compression scheduling and independent auditing | Deferred |

The December 17, 2026 read-only inventory was brought forward to inform
Phase 13.2.2 storage and Phase 13.2.3 clock design. The Pi 4 currently
uses SD/MMC root storage and no hardware RTC was detected. Ethernet was
selected for the gateway. Ordinary operator SSH succeeded. No tshark was
found in PATH at that inspection. LC-02 subsequently found tshark and
LC-04 verified the isolated native runtime. M1 verified transport under the restricted
account. Production service acceptance remains pending.

The BX500 remained unmounted through the December 25 diagnostics and boot
recovery. The operator verified and booted a 16 GB recovery card, then
reinstalled the original microSD. On December 27 local console and
independent SSH recovery passed without the SSD. The original card was
restored and the SSD remained unpartitioned and unmounted. Authenticated
console access, DS3231 installation and clock qualification, filesystem
and mount commissioning, and physical-target acceptance remain open.
Destructive work requires separate authorization under the
[target gates](native-storage-acceptance.md#target-commissioning).

While waiting, review the guest results before selecting another batch.
Commissioning design and
[Debian packaging planning](debian-packaging.md) can proceed independently
under separate approval. This checkpoint authorizes none of those activities.

The [resilience plan](deployment.md#hardware-and-resilience-plan) now includes
the installed 1500 VA / 900 W UPS. Runtime and coordinated shutdown remain
open. The existing UTR and phone have no configured or validated cellular failover.

Phase 13.2.2a extends the deployment policy with an expected mountpoint,
filesystem type and UUID for dedicated or root-backed ext4 storage. It
evaluates supplied evidence only. No native mount inspection or startup
gate is active. All **506 synthetic tests** passed (406 collector,
configuration and deployment tests including 35 new tests, plus 100 analysis
tests with plotting warnings treated as errors). Native acceptance is pending.

Phase 13.2.2b evaluates supplied directory and access evidence against the
service identity and storage observation. It distinguishes an exposed
fallback directory from the service-owned archive and preserves retry
eligibility during temporary SSD absence. All **559 synthetic tests** passed
(459 collector, configuration and deployment tests including 53 new tests,
plus 100 analysis tests). Native evidence acquisition, commissioning and
integrated startup checks remain pending.

Phase 13.2.2c requires explicit available byte and inode thresholds in the
deployment policy. All **599 synthetic tests** passed (499 collector,
configuration and deployment tests including 40 new tests, plus 100 analysis
tests with UserWarning treated as an error). Native acquisition and
operation-specific compression admission remain pending. Phase 13.2.4
must consider time to the startup floor when assessing capacity health.

Phase 13.2.2d.1 evaluates one storage identity observation and preserves
independent directory and capacity findings. A disputed window can retain
explicitly revalidated ancestor violations but cannot establish readiness.
All **634 synthetic tests** passed (534 collector, configuration and deployment
tests including 35 new tests, plus 100 analysis tests with UserWarning treated
as an error). No startup authorization or Linux acceptance is implied.

Phase 13.2.2d.2a checks thread-specific mount observations against a borrowed
directory descriptor. A disputed result withholds stale mount conclusions
even when its nested evidence is evaluated directly. All **704 synthetic
tests** passed (604 collector, configuration and deployment tests including
70 new tests, plus 100 analysis tests with UserWarning treated as an error).
Actual Linux procfs visibility and service namespace behavior remain unverified.

Phase 13.2.2d.2b queries the borrowed descriptor inside the mount observation
window. Coherent mount findings survive UUID-only failures. Disputed windows
discard stale identity evidence. All **739 synthetic tests** passed (639
collector, configuration and deployment tests including 35 new UUID tests,
plus 100 analysis tests with UserWarning treated as an error). Actual
AArch64 ABI, ext4 ioctl and service-account checks remain pending. Identity
readiness alone cannot authorize startup.

Phase 13.2.2d.3a adds a bounded, descriptor-relative walk with finalization
after cleanup. All **811 synthetic tests** passed (711 collector, configuration
and deployment tests including 72 new structural tests, plus 100 analysis
tests with UserWarning treated as an error). Service context, access and
coordinated pathname revalidation remain separate review gates.

Phase 13.2.2d.3b.1 compares two bounded thread-specific credential and
mapping samples against an independent service identity and privilege
profile. All **886 synthetic tests** passed (786 collector, configuration
and deployment tests including 75 new credential tests, plus 100 analysis
tests with UserWarning treated as an error). Local agreement cannot attest
to the intended service context or authorize startup.

Phase 13.2.2d.3b.2 uses borrowed directory descriptors and compares
credential samples across provisional access observations. All **980
synthetic tests** passed (880 collector, configuration and deployment
tests including 94 new access tests, plus 100 analysis tests with UserWarning
treated as an error). ABI verification used published sources and simulated
calls. No native service-context or administrative assurance is issued.

Phase 13.2.2d.4a adds 58 synthetic tests of provisional capacity and
read-only evidence. All **1,038 tests** passed (338 application and
configuration, 600 deployment and 100 analysis with UserWarning treated
as an error). Native observations and coordinated archive association
remain unvalidated. No production readiness decision is available.

Phase 13.2.2d.4b coordinates two structural walks with credential,
mount, UUID, access and capacity observations. All **1,159 tests** passed
(338 application and configuration, 721 deployment including 121 coordinator
tests, and 100 analysis with UserWarning treated as an error). The 27
refinement tests cover mount association, exposed fallback, finalized result
integrity, ancestor preservation and ordinary filesystem activity.
Injected operations exercised association and cleanup. Production context
assurance, integrated reporting and native Linux acceptance remain pending.
Verify mount and superblock restrictions against `ST_RDONLY` in both the
collector and compressor service contexts during native acceptance.

Phase 13.2.2d.4c assesses finalized observations without further acquisition.
All **1,258 tests** passed (338 application and configuration, 820 deployment
including 99 assessment tests, and 100 analysis with UserWarning treated
as an error). The 25 refinement tests cover partial assurance, structural
prefixes, fallback exposure, finding ownership and result binding.
Only synthetic fixtures issued complete context assurance.
The default remains unavailable. No startup authorization is provided.

No timer or retention changes. Phase 12.3 remains independent. Secure storage,
CEF collection and connectivity monitoring retain their existing priorities.

### Phase 12.1 standalone configuration

The [loader and example](configuration.md) support seven tables and 16 settings.
All 26 new synthetic configuration tests passed alongside 291 existing collector
tests and 100 analysis tests. Application integration followed in Phase 12.2.

### Phase 12.2 configuration selection and CLI integration

Both applications accept [explicit TOML selection](configuration.md) and
preserve working-directory defaults when the corresponding settings are omitted.
The command construction review covered SSH option boundaries, destination
validation, remote shell quoting and capture filter construction.

All 338 collector and configuration tests passed, including 21 new integration
tests. All 100 analysis tests passed with plotting UserWarning treated as an
error. A bounded local test ran both actual CLIs with synthetic Inform records
and an isolated PATH containing only SSH and tshark stand-ins. A 1.5-second
idle watchdog triggered reconnection. Two sessions shared one collector ID,
each starting at sequence 1. A ten-second observation interval exceeded the
configured 9.999999999-second threshold. A dry run with removal requested
preserved the archive. Normal compression retained the original and independent
decompression reproduced its bytes.

These checks do not validate real SSH, gateway capture, live historical
compression or Raspberry Pi operation.

The deployment target is Lagrange, directly connected by Ethernet to the
UCG-Ultra. This historical validation preceded UPS installation. Preserve
archive synchronization, unlimited reconnection by default and explicit
authorization for removal.

### Exploratory analysis priorities after Incident 001

[Incident 001, December 16, 2026](incidents/2026-12-16.md) documents a
reported latency excursion coinciding with DOCSIS synchronization loss
and 83,123 new uncorrectable codewords in one comparison across 19 downstream
frequencies. The physical cause and relationship to latency remain undetermined.

A4.1 is complete, operationally validated and pushed to main
(`6e1f877` and `b521398`). [RF Finding 001](findings/2026-12-16-rf-regimes.md)
reproduced a strong association between upstream power and 801 MHz
uncorrectable increments. The physical cause and sustained user impact
remain unresolved. [Historical compression validation](#historical-compression-validation)
passed on Solstice. Raspberry Pi deployment remains pending.

1. **A5.2 — detailed DOCSIS event analysis** is complete through the A5.2.4 assessment.
   - [A5.2.1 structured export](analysis.md#a521-structured-event-export)
     reproduced the RF Finding 001 window counts and preserved the original
     event columns and plots. All 78 analysis tests and 291 collector tests passed.
   - [A5.2.2 structured statistics and timeline](analysis.md#a522-structured-statistics-and-timeline)
     is complete and operationally validated. The two summaries reconcile to
     4,184 events and 2,029 structured occurrences. The sparse hourly CSV
     and channel timeline cover 2,015 in-period structured occurrences.
     Missing profiles remain represented. The replay preserved the earlier
     reports. All 85 analysis tests and 291 collector tests passed.
     Observations cannot establish capture completeness, outage duration
     or channel frequencies.
   - **A5.2.3 — DOCSIS event log refresh cadence, saturation and possible
     event loss** is complete and operationally validated. The separate coverage
     script identified 235 changes across 3,171 valid adjacent comparisons.
     Three excessive capture gaps broke continuity. Of 166 replacements
     with no overlap, 164 ended at the assumed 20-entry export limit.
     These observations suggest possible censoring without proving loss
     or establishing internal capacity. All eight A5.2.2 reports reproduced
     byte-for-byte. All 100 analysis tests and 291 collector tests passed.
   - The [A5.2.4 feasibility assessment](findings/2026-12-16-docsis-event-sequences.md)
     is complete. Per-identity counts and sequence statistics may be useful,
     but 1,847 of 2,013 transitions repeated the same direction. Defer a
     reusable reporter until needed. Do not infer episode matches, outage
     durations, recovery rates, MTTR or missing-event counts. Revisit
     pairing if more complete event telemetry becomes available.
2. Investigate RF state classification, generalized regime-dependent analysis
   and frequency-specific errors, including 465 and 801 MHz. The
   [December 16–18 follow-up](analysis.md#deferred-t3-and-rf-analysis)
   on T3 timing and changing 801 MHz behavior is deferred independently
   of Phase 13 deployment.
3. Correlate further incidents with independent latency measurements when
   available. The monitoring service remains deferred as described in section 17.

## 16. Development handoff

The initial Codex review is complete. Follow `AGENTS.md` for testing, security and operational constraints. Use synthetic fixtures and review diffs before committing.

At review time, local `main` and the local tracking reference `origin/main` both pointed to `b12bd53`. GitHub was not queried.

| Commit | Description |
|---|---|
| `b12bd53` | Update project documentation files |
| `961522a` | Integrate persistent telemetry archiving into live collector |
| `9b5b7dd` | Implement persistent daily JSONL telemetry archives |
| `44d241d` | Implement and test continuous live Inform collector |
| `fbc9756` | Add automated Inform decoder unit tests |
| `df1479f` | Document completed investigation and collector implementation roadmap |
| `6a1443e` | Extract reusable Inform decoder and capture line parser |
| `940036c` | Initial working UCI Inform decoder and telemetry investigation |

## 17. Future Enhancements

### Secure Storage and Management of Sensitive Project Data

**Proposed:** December 17, 2026\
**Priority:** Medium\
**Status:** Planned, pending architecture review and explicit implementation authorization

#### Objectives

Make site deployments reproducible and recoverable after loss of a workstation
or collector. Preserve selected real-world regression cases without exposing
their contents. Develop a convention for other projects that separates public
code, production credentials, site configuration, fixtures and operational data.

#### Data boundaries

| Material | Proposed handling |
|---|---|
| Application code, fictional `uci-monitor.example.toml` and public fixtures | Track normally. Use synthetic or reviewed, sanitized fixtures for public development and CI. |
| UCI authentication key and sensitive site settings | Evaluate tracking only approved encrypted copies. Keep runtime plaintext outside Git, including `secrets/uci_authkey` and the repository-root `uci-monitor.toml`. |
| Private regression fixtures | Consider minimal encrypted Inform messages, decoded JSON or small representative PCAPs under separate access controls. Only an explicitly enabled, authorized extended suite may require them. |
| Operational data | Keep raw captures, unselected decoded documents, telemetry, compressed archives, incident evidence and sensitive diagnostics outside Git. Preserve existing exclusions for `captures/`, `decoded/` and `data/`. |
| Private encryption identities and recovery keys | Keep outside Git and separate from the material they protect. Maintain independent offline recovery access. |

The [configuration reference](configuration.md) and [agent instructions](../AGENTS.md)
currently keep sensitive material private and restrict access. Any future
ciphertext exception needs explicit review, dedicated paths and documented
handling rules. Do not relax plaintext exclusions or authorize access to
existing private files through this plan. Keep both `tests/` and `tests_analysis/`
usable without private data or keys. Give GitHub Actions no access to production
secrets or private fixtures unless a separately reviewed requirement arises.

#### Preferred approach and open decisions

Evaluate SOPS with age alongside alternatives. Prefer whole-file encryption
where practical. Before publishing any ciphertext, review which filenames,
structure and metadata would remain visible. Decide whether each class is
suitable for a public repository at all.

Favor administrative decryption on Solstice followed by secure SSH provisioning
to Lagrange. Preserve the separate key file and site configuration interfaces.
Keep encryption dependencies out of the collector. The initial design should
allow Lagrange to start from protected local files without an age private key,
Solstice, GitHub or network access to a decryption service. Test restrictive
ownership and permissions, atomic replacement, rollback and restart after
interrupted provisioning, network loss and unplanned power loss, including
loss of UPS output.

Define independent recipient identities and least-privilege access for production
and fixtures. Decide who holds offline recovery keys, how to recover without
Solstice and how to test recovery independently. Treat every public Git revision
as permanently available. Removing a recipient or re-encrypting a later revision
cannot revoke access to old copies. A compromised private key may expose historical
credentials and fixture contents. Plan to replace compromised identities, rotate
affected credentials, review historical exposure and address any irreversible
disclosure of fixture data.

#### Proposed sequence and dependencies

1. With separate authorization, inventory and classify ignored sensitive data.
   Record categories and handling requirements without reproducing private values.
2. Audit Git history for disclosure and review existing ignore rules and coverage.
   Include site-specific values embedded in current source defaults and their
   Git history. Report exposure without reproducing the values.
3. Compare encryption options, recipient boundaries and recovery procedures.
   Review the proposed public ciphertext policy and update agent handling rules
   before any exception takes effect.
4. Prove encryption, independent offline recovery, rotation and compromise
   procedures using synthetic credentials. Test detection of plaintext placed
   at expected ciphertext paths.
5. Prepare encrypted credentials and site configuration after approval. Hold
   publication until the safeguards in step 6 pass.
6. Evaluate Gitleaks or equivalent with UCI-specific rules, pre-commit checks,
   GitHub secret scanning and push protection. Verify ciphertext format and
   authorized recovery. Test that logs, command output, test results, diagnostics
   and AI-generated verification reports disclose no sensitive values.
7. Validate secure provisioning against the agreed Phase 12.2 file interfaces
   and Lagrange service permissions. Verify unattended recovery.
8. Review the need for each private fixture, its minimum contents, recipient
   group and isolation from standard tests before enabling extended regressions.
9. Coordinate encrypted off-site backup, retention and restore requirements
   with Parallax. Evaluate Borg and rsync.net in that independently deliverable
   workstream. Operational data stays outside Git regardless of backup selection.

#### Acceptance criteria

- [ ] Git contains no sensitive plaintext or private encryption keys. Bulk
  operational data and incident evidence remain excluded.
- [ ] An authorized operator independently restores credentials and configuration
  using documented recovery procedures.
- [ ] Collector functionality and unattended startup and recovery are preserved.
- [ ] Public tests and CI run without private fixtures, credentials or decryption keys.
- [ ] Maintainers can repeat documented checks for disclosure prevention,
  provisioning, rotation and recovery without exposing sensitive values.

### Power Infrastructure Monitoring and Event Correlation

**Medium priority · independent · local and Home Assistant monitoring operating**

The operator reported successful [Home Assistant integration](deployment.md#wired-management-and-nut-integration).
Cold boots verified wired connectivity, Wi-Fi disablement, and NUT listener
and Home Assistant recovery after the service corrections. USB reconnection
recovery, sustained telemetry and utility-status transition evidence remain open.
The ordered Zigbee meter has not been reported installed. The existing plan
also covers battery-mode template validation and Prometheus/Grafana integration.
Sustained discharge, alarm-setting persistence and shutdown and
restart design remain open under the [UPS acceptance plan](deployment-validation.md#ups-acceptance).

Preserve source and receipt timestamps, clock uncertainty and evidence
coverage. Compare power events with DOCSIS telemetry, RF observations,
[gateway CEF events](#ucg-and-unifi-cef-events-via-remote-syslog) and
[independent probes](#independent-internet-latency-and-connectivity-monitoring)
to characterize Comcast availability during utility interruptions.
Coincident power, DOCSIS or WAN failures alone cannot establish causation.

### UniFi Network Architecture Review

**Deferred · separate infrastructure workstream**

Inventory physical and logical topology, VLANs, SSIDs, zones and trust
boundaries. Reconcile effective firewall policy with communication
dependencies, including Home Assistant, Matter, multicast and mDNS. Review
IPv6 policy, management and VPN access, and infrastructure resilience before
planning incremental migration and rollback. The [scoped NUT exception](deployment.md#wired-management-and-nut-integration)
addresses the immediate integration and carries no broader design disposition.

### Multi-WAN Connectivity Monitoring and Failover Analysis

**Medium priority · independent · deferred**

Track physical DOCSIS link health, Comcast WAN 1 and Verizon WAN 2 availability
separately from the active Internet path and overall connectivity. Record
failover and failback events alongside utility and UPS state. Correlate
transitions with [gateway CEF events](#ucg-and-unifi-cef-events-via-remote-syslog),
DOCSIS events, RF observations and [power telemetry](#power-infrastructure-monitoring-and-event-correlation).

A successful [Internet probe](#independent-internet-latency-and-connectivity-monitoring)
over cellular says nothing about Comcast health. Constrain Comcast probes to
WAN 1 with no WAN 2 fallback and verify actual egress during transitions.
Distinguish a failed probe from an unavailable measurement path or missing
evidence. Keep local UCI collection independent of WAN selection.
[Cellular failover](deployment.md#proposed-on-demand-cellular-backup) is a
separate network project and does not gate permanent deployment.

### Independent Internet latency and connectivity monitoring

**Proposed:** December 16, 2026\
**Status:** Deferred — exploratory feature

#### Motivation

During analysis of a latency incident on December 16, 2026, the UniFi Network dashboard reported a maximum latency of 62 ms, compared with a minimum of 14 ms, despite low WAN utilization and no reported packet loss.

The dashboard's aggregated measurements did not identify which individual probe destinations experienced elevated latency. This limits our ability to distinguish cable-access network impairments from destination-specific or wider Internet problems.

#### Objectives

- Collect independent, high-resolution latency and packet-loss measurements.
- Identify whether connectivity impairments affect individual destinations or multiple independent destinations simultaneously.
- Correlate connectivity measurements with UCI DOCSIS events, RF characteristics, codeword errors and modem state.
- Provide independently measured evidence when troubleshooting ISP performance.

#### Proposed implementation

Run a separate lightweight monitoring service on the Raspberry Pi hosting UCI Monitor. No additional software should be required on the UniFi gateway.

Initial candidate ICMP probe destinations:

| Destination              | Address          | Purpose                        |
| ------------------------ | ---------------- | ------------------------------ |
| Local gateway            | Configurable     | Local network reference        |
| First responding ISP hop | To be determined | ISP access-network observation |
| Cloudflare               | 1.1.1.1          | External reference             |
| Google                   | 8.8.8.8          | Independent external reference |
| Quad9                    | 9.9.9.9          | Additional external reference  |

Probe destinations, intervals, timeouts and IP protocol versions should be configurable.

An initial sampling interval of one second per destination is proposed.

Each observation should preserve:

- UTC timestamp.
- Destination identifier and IP address.
- Probe sequence number.
- Round-trip time.
- Probe outcome, including timeout or local execution error.

Use a monotonic clock for interval scheduling and duration measurements.

#### Storage and analysis

- Preserve individual observations rather than only aggregated statistics.
- Consider reusing the existing UCI Monitor archive, compression, retention and supervision design where appropriate.
- Maintain independently recoverable connectivity and DOCSIS telemetry streams.
- Support historical latency percentiles, jitter, packet loss and measurement coverage.
- Detect correlated latency excursions across multiple destinations.
- Produce synchronized connectivity and DOCSIS timelines.
- Eventually support automatic identification of connectivity incidents for subsequent diagnostic analysis.

#### Limitations

ICMP response behavior can be affected by rate limiting, prioritization and destination-specific routing. Missing or delayed ICMP responses do not necessarily indicate degradation of forwarded traffic.

Correlation between DOCSIS anomalies and latency excursions does not, by itself, establish causation.

Additional TCP or DNS probes may be considered if ICMP monitoring proves insufficient.

#### Implementation priority

Defer implementation until the initial DOCSIS and RF analysis phases are complete and the primary UCI collector is operational on the Raspberry Pi.

Keep the connectivity monitoring service independently deployable so that its operation does not compromise modem telemetry collection.

Compare per-destination probe observations with [gateway CEF alerts](#ucg-and-unifi-cef-events-via-remote-syslog)
to investigate which paths experienced elevated latency when UniFi generated an alert.

### UCG and UniFi CEF events via remote syslog

**Status:** Deferred — exploratory feature

[Incident 001](incidents/2026-12-16.md#supplemental-gateway-evidence) illustrates
how a timestamped gateway alert can narrow a dashboard observation window.
Investigate whether Lagrange can receive UCG-Ultra and UniFi CEF events via
remote syslog without affecting UCI collection.

- Preserve source timestamps and receipt times separately. Normalize to UTC
  and flag missing timestamps, uncertain clock alignment and delivery delays.
- Classify events by code, category, severity and WAN context. Preserve unknown
  event types and distinguish repeated alerts from duplicate deliveries.
- Correlate alerts with UCI capture intervals, DOCSIS event times and codeword
  counter changes. Account for sampling and log coverage before interpreting timing.
- Review transport protection, private storage and redaction before collection.
  Keep raw logs and sensitive identifiers out of Git and public reports.

Gateway alerts describe UniFi's view of WAN health. The complementary
[independent monitoring proposal](#independent-internet-latency-and-connectivity-monitoring)
would supply per-destination timing and loss observations. Investigate alert
thresholds, averaging and delivery semantics before comparing these sources.
