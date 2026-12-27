# Increment 3 · DOCSIS occurrence reconciliation

**Increment 3A accepted with qualifications.** Independent review found
no blocking issues. The architecture and staged roadmap remain approved.
The [batch report](analysis.md#multi-archive-health-report) continues to count
sightings including repeats. Increment 3B has not started and requires
separate approval of the cross-observation reconciliation policy.

## Approved principles

- **D-01.** Future totals will count analytical candidates under an explicit
  versioned policy. The export cannot establish exact modem event counts,
  an unconditional lower bound or completeness.
- **D-02.** Compare the exact extracted message after the existing outer
  whitespace trim. Preserve case, punctuation, internal spacing and suffixes.
  Classification, severity and structured fields describe the message.
  They cannot establish identity.
- Maximum simultaneous multiplicity is the preferred model. Two identical
  entries in one snapshot demonstrate two exported positions. A later single
  match cannot identify which entry survived or whether either survived.
  Future candidate slots serve only for accounting.
- Reuse one [logical replay](analysis.md#logical-observation-replay) and its
  source positions. Preserve [global and source-local policies](analysis-integration.md#four-analytical-domains).
  Chronological display supplies no acquisition edges. Keep local evidence
  separate per source and never sum local measurements into a batch total.

## 3A evidence contract

[extract_snapshot](../analysis/docsis_occurrences.py) takes an open
`BatchView`, one zero-based point index, a `ZoneInfo` and the positive
assumed capacity. It reads one verified document. The calling analysis
must still complete replay verification and cleanup.

| Evidence | Meaning |
|---|---|
| Snapshot | Original point with capture UTC, identity availability, source positions and replay qualifications. Missing and invalid logs have unavailable counts. Empty logs have zero entries. Capacity is an assumption. |
| Sighting | The parent point key and zero-based nonblank ordinal address each line. Preserve the existing parsing status, selected UTC, classification and nullable structured fields. Unknown modem identity stays unknown. |
| Content | For parsed lines, compare month-day and clock tokens plus the exact extracted message. Retain the original local timestamp text separately. Unparsed lines use their entire text with both tokens absent. |
| Multiplicity | Count equal content within this snapshot, even when time is unresolved or device identity is unavailable. Unparsed repetitions count only as repeated text. The coverage product still compares exact original nonblank lines including whitespace. |
| Device clock | Retain the presence and original value of the document's `time` field and the supplied zone. The existing resolver converts the value to a float. Capture UTC never substitutes for missing device time. |

The extractor calls [measure](../analysis/docsis_log_coverage.py) with fresh
fold state and uses the existing event expression again to recover private
fields omitted from the sighting rows. This small extra scan leaves the
accepted reporting path unchanged. The [resolver](../analysis/docsis_events.py)
exposes the selected instant and ambiguity flag. Alternative fold candidates,
rejected dates and detailed failure reasons are unavailable in its result.
Preserve the inputs for later review. An ambiguous selected UTC remains
provisional even if only one fold passed the forward-time check.

## 3A acceptance

The operator accepted the per-observation extractor after independent
review of the implementation and tests. The existing parser, timestamp
resolver, sighting behavior and both continuity policies remain unchanged.
Closeout reused the 16 focused and 282 total isolated analytical passes
without rerunning any suites.

| Reviewed file | SHA-256 |
|---|---|
| `analysis/docsis_occurrences.py` | `427a62cec02f6bfacf3dec685de1d692f0bb728d570add55fe6cf01a60b13922` |
| `tests_analysis/test_docsis_occurrences.py` | `640d1b2d12ec9cfdf79f5f92c0ac4f425fa002c1b156eddae6f80d34b8a138a1` |

Both supplementary qualifications are nonblocking for 3A.

- **Q-3A-01 · Shallow immutability.** Frozen dataclasses and read-only
  multiplicity mappings leave mutable objects inside raw device-clock
  values open to modification. Before 3B relies on long-lived evidence,
  establish ownership or defensive handling of those values.
- **Q-3A-02 · Privacy usage contract.** Ordinary representations suppress
  comparison text and the existing serializer rejects the evidence type.
  These safeguards cannot prevent explicit disclosure. Future analytical
  integration must prevent logging, serialization and unnecessary retention
  of private comparison content.

## Review qualifications

- **R-01 · Temporal compatibility.** If A is compatible with B and B with C,
  A and C may still conflict. Do not merge by transitive closure. Decide how
  to handle overlapping interpretations, differing folds, unresolved times
  and conflicting inferred years before 3B.
- **R-02 · Independent evidence.** Keep content, time attribution,
  simultaneous multiplicity, individual membership, acquisition lineage and
  coverage distinct. Missing snapshots, gaps and saturation cannot quantify
  event loss. Matching text alone cannot resolve a restart or clock change.
- **R-03 · Thresholds.** The first observation demonstrating a multiplicity
  is distinct from the first sighting of a particular occurrence. Keep
  capture extrema, supported acquisition order and event time separate.
- **R-04 · Privacy and cost.** Keep comparison text in memory only. Equal
  content shares one object within a snapshot. Ordinary representations omit
  text and the raw clock value. Never serialize or log the evidence or its
  private fields. Use archive positions to revisit originals. Keep future
  summaries compact and review any optional diagnostic inventory separately.

## Implementation and decision gates

| Stage | Deliverable and gate |
|---|---|
| 3A | [Accepted with qualifications](#3a-acceptance). Per-observation library and [synthetic fixtures](../tests_analysis/test_docsis_occurrences.py). |
| 3B | Approve the matching and temporal policy first, including ambiguous assignment, device scope, gaps and restart evidence. Then verify synthetic reconciliation against hand examples and an independent bounded assignment oracle. |
| 3C | Integrate qualified statistics with one replay. Approve first-observation rules. Verify membership accounting, local option independence, supplements, failures and resource use. |
| 3D | Separately authorize frozen historical numerical acceptance. Independently reconcile inputs, populations, qualifications and exclusions in private. |
| 3E | Review schema, time buckets, carry-in and optional diagnostics. Preserve sightings, verify figures and require complete artifact publication. Defer rates pending a defensible denominator. |
| 3F | Specify batch revisions and staged versus full replay equivalence before persistent processing. Late evidence can revise counts and first observations. No cross-batch identity guarantee. |

Later stages require separate authorization. Storage selection, live
processing, external ingestion, dashboards and alert delivery remain outside
this increment.
