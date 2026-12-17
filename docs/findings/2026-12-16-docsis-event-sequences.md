# DOCSIS event sequences and failure/recovery pairing limitations

**A5.2.4 feasibility assessment complete · December 16, 2026 observations · UTC**

The exported events support per-identity counts and sequence statistics.
They do not reliably identify which recovery resolved a failure. For example,
the modem reported 581 QAM/FEC failures on channel 25 and 537 recoveries on
channel 23. Pairing those observations would cross channel identities.

## Evidence and ordering

The [Incident 001](../incidents/2026-12-16.md) frozen input contains 3,175
snapshots (55,870,937 bytes) from 02:42:08.355418 to 22:19:39.238933 UTC.
The assessment at revision `9cc94fa0f80d2aca6cdc1728783216f45d0ec9ab`
used the existing [structured events](../analysis.md#a521-structured-event-export)
and [log coverage](../analysis.md#a523-exported-log-coverage) reports.

Of 4,184 deduplicated occurrences, 2,029 belonged to the five CM-STATUS
families below. We preserved maximum multiplicity and reconstructed event
times. Each sequence requires the same code family and explicit DOCSIS
channel ID. Codes 16/24 also require the same explicit profile ID. Missing
IDs cannot match other values. All required IDs were present. No mapping
from DOCSIS IDs to UCI table slots or RF frequencies has been established.

We ordered each identity by reconstructed UTC event time. First observation
determined log coverage only. No event had an ambiguous local timestamp.
Seventeen seconds contained events on different identities, with no ties
within an identity. Fourteen events predated capture, including ten already
present in the first snapshot. The main analysis includes these retained events.

## Observed sequences

F means failure and R means recovery. The two-letter columns count adjacent
observations within each identity, then sum across identities in the family.

| Family | Codes | F | R | FF | FR | RF | RR |
|---|---|---:|---:|---:|---:|---:|---:|
| MDD | 1/4 | 1 | 8 | 0 | 1 | 1 | 5 |
| QAM/FEC | 2/5 | 583 | 568 | 580 | 0 | 0 | 561 |
| Downstream OFDM profile | 16/24 | 613 | 62 | 575 | 36 | 36 | 25 |
| NCP | 20/22 | 0 | 0 | 0 | 0 | 0 | 0 |
| PLC | 21/23 | 130 | 64 | 83 | 46 | 46 | 18 |
| **Total** | | **1,327** | **702** | **1,238** | **83** | **83** | **609** |

The 16 identities yielded 2,013 adjacent transitions. **1,847 (91.8%)**
were same-direction. Ten sequences began with recovery and six ended with
failure. No QAM/FEC channel had both codes. Repetition could reflect
repeated reporting, distinct episodes or intervening events absent from the
export. The lack of NCP observations leaves that family unevaluated.

## Candidate observed separations

The 83 adjacent F→R observations have a median event-time separation of
166 seconds (range 3–1,777). Requiring both endpoints inside capture leaves
81 candidates with a median of 162 seconds. These separations cannot measure
impairment duration.

| First-observation coverage | Candidates |
|---|---:|
| Both first seen in the same snapshot | 38 |
| Different snapshots, changes retained shared entries throughout | 22 |
| Different snapshots, crossed a full zero-overlap replacement | 20 |
| Different snapshots, crossed a capture gap over 60 seconds | 3 |

These categories were disjoint here. The same-snapshot median was 73.5 seconds,
versus 275 seconds for the 45 different-snapshot candidates. All 83 recoveries
and 81 failures first appeared in logs at the assumed 20-entry limit.
Even shared entries cannot establish complete capture.

A separate comparison of the event-time intervals with capture gaps found
**four** intersecting candidates. First observations may lag events, so this
test answers a different question from the three first-observation crossings.
For example, both ends of a 76-second PLC separation appeared together even
though the event-time interval intersected a gap.

## Before and after the sustained RF transition

Split sequences at 11:35:00 UTC using event time. The later period includes
the cutoff. The crossing row accounts for adjacency across the split.

| Period | F | R | FF | FR | RF | RR |
|---|---:|---:|---:|---:|---:|---:|
| Before | 669 | 135 | 587 | 78 | 79 | 55 |
| From cutoff | 658 | 567 | 648 | 4 | 4 | 553 |
| Crossing | — | — | 3 | 1 | 0 | 1 |

The 78 before, one crossing and four after persisted at alternate boundaries
of 11:35:36 and 11:36:17 UTC. The crossing candidate on channel 193, profile 1,
ran from 11:33:00 to 11:43:04 across two full replacements. All 581 channel 25
QAM/FEC failures and 521 of the 537 channel 23 recoveries occurred later.

By capture time of the new log, populated replacements with zero overlap
rose from **45/106 (42.5%)** to **121/129 (93.8%)** of valid changes.
Across the entire frozen dataset, the median full-log history was 210 seconds
and the median interval between observed content changes was 300.85 seconds.
The exported limit and cadence make censoring plausible.
The internal buffer size and refresh schedule remain unknown. The periods
differ in length, event population and coverage. The association with
[RF Finding 001](2026-12-16-rf-regimes.md) cannot establish causation.

## Decision and reproducibility

Retain per-identity counts and sequence statistics as potential diagnostics.
Defer a reusable sequence reporter until a demonstrated need arises. Do not
infer episode matches, outage durations, recovery rates, mean time to repair
(MTTR) or missing-event counts. Revisit pairing if more complete event
telemetry becomes available.

Private evidence is in `data/analysis/a524-final.8Lxix3tk/`. Verify
`SHA256SUMS` before following the replay instructions in `provenance.txt`.
The manifest SHA-256 is
`6bfcd23fa92e81e8769676fcf30a9b71575a83f0f16c585cdf21b9e41ae5106a`.
Diagnostics record source and reference hashes, gap intersections and cutoff
checks. Reproduction with full UTC datetimes preserved every numerical result.
