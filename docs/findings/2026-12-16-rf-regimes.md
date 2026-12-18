# RF Finding 001 — Upstream power regimes and 801 MHz downstream impairment

**December 16, 2026 · UTC · Reproduced offline**

At 801 MHz, none of the 1,029 valid comparisons with the higher upstream
power vector at both endpoints showed an uncorrectable increment. With
the two common lower-power vectors, 436 of 936 valid comparisons did.
Errors appeared during two brief morning departures from higher power
and became frequent after the sustained change around 11:35.

This association spans much more of the day than [Incident 001](../incidents/2026-12-16.md).
That investigation covered a latency excursion and a burst across 19
reference frequencies from 387 to 495 MHz. **801 MHz lies outside that
population.** Continuous user-visible degradation has not been established.

The [December 18 follow-up](#december-18-follow-up) limits how far this
association can be generalized.

## Power and counter measurements

The four upstream transmit powers are in dBmV. Labels depend on the frozen
dataset. Compare frequencies and values across runs, never labels alone.

| Vector | 16.4 MHz | 22.8 MHz | 29.2 MHz | 35.6 MHz |
|---|---:|---:|---:|---:|
| V02, higher | 47.77 | 47.52 | 45.77 | 45.52 |
| V01, lower | 42.77 | 43.02 | 43.02 | 43.77 |
| V03, lower | 42.77 | 43.02 | 43.02 | 43.52 |

Across all 3,174 adjacent pairs, 1,984 were valid at 801 MHz and 443
had positive uncorrectable increments. Received, correctable and
uncorrectable counters advanced by 1,819,618,455, 1,025,315 and 5,073,011
respectively. The largest single increment was 55,040. Only 502
uncorrectable increments were observed in pairs ending before 11:00 UTC.

| 801 MHz metric | V02 | V01 | V03 |
|---|---:|---:|---:|
| Adjacent pairs with matching vector | 1,386 | 1,549 | 212 |
| Valid comparisons | 1,029 | 801 | 135 |
| Coverage (%) | 74.242 | 51.711 | 63.679 |
| Received increments | 987,249,873 | 693,218,265 | 114,878,348 |
| Correctable increments | 1 | 857,638 | 161,465 |
| Uncorrectable increments | 0 | 4,106,659 | 931,623 |
| Positive uncorrectable intervals | 0 | 376 | 60 |
| Uncorrectables per million received increments | 0 | 5,924.049 | 8,109.648 |

Stable pairs have the same vector at both endpoints. Coverage divides valid
pairs by all such pairs, including missing measurements. The full total also
includes other vectors and transitions. Rates divide summed uncorrectable
increments by summed received increments and multiply by one million.
These counter ratios cannot measure IP packet loss. Unequal coverage and
time of day limit comparisons. A zero observed count says nothing about
rejected intervals.

## Transition chronology

Times below omit fractional seconds. Capture times mark observations.
DOCSIS entries use modem event times converted from America/Los_Angeles.

| UTC | Temporary changes |
|---|---|
| 06:03:37 | First departure from sustained V02 and first observed 801 MHz uncorrectable increment. |
| 06:07:26 | V02 returned. No further increments observed during this run. |
| 06:15:05 | Another departure from V02 and renewed increments. |
| 06:25:49 | V02 returned. No further increments observed until the sustained transition. |

| UTC | Sustained change and selected events |
|---|---|
| 11:35:12 | Last sustained V02 observation. |
| 11:35:36 | V07 appeared. Slot 29 reported zero frequency. |
| 11:36:17 | Lower-power V01 established. |
| 11:36:56 | CM-STATUS 5, channel 23. |
| 11:37:01 | Slot 29 again reported 801 MHz and `Locked`. |
| 11:37:22 and 11:37:45 | Slot 29 reported `QFMLocked`. |
| 11:37:58 and 11:38:26 | CM-STATUS 2, channel 25. |
| 11:38:33 | First substantial observed 801 MHz burst after the change, 12,222 uncorrectable increments. |
| 11:39:16 | Another 24,965 increments. |
| 11:39:38 | Slot 29 again reported `QFMLocked`. |

Missing and ineligible measurements prevent dating physical onset.
Repeated changes strengthen the association. Neither causal direction
nor a physical cause is established. The data cannot identify an
interference source, ISP equipment fault, attenuation change or firmware defect.

## Checks on alternative explanations

For each valid 801 MHz comparison, inspect the immediately preceding
adjacent pair at that frequency without bridging rejected samples.

| Metric | Immediately after rejection | Other valid pairs |
|---|---:|---:|
| Valid pairs | 328 | 1,656 |
| Positive uncorrectable intervals | 63 | 380 |
| Uncorrectable increments | 846,729 | 4,226,282 |
| Per million received increments | 4,414.239 | 2,596.314 |

Most increments occurred outside the first valid pair after rejection.
Stable V02 had zero in both groups. Returning telemetry alone does not
adequately explain the pattern. Other reporting artifacts remain possible.

Keeping only stable pairs with matching OFDM reporting at both endpoints
gave these 801 MHz uncorrectable increments per million received increments.

| Vector | OFDM present | OFDM not reported |
|---|---:|---:|
| V02 | 0 | 0 |
| V01 | 4,278.740 | 6,202.239 |
| V03 | 5,237.461 | 8,982.984 |

Absence from telemetry cannot establish physical OFDM channel loss.

### Comparison with 465 MHz

Of 3,168 valid pairs, 24 had positive uncorrectable increments. Totals
were 61,063 uncorrectable and 4,173 correctable, with a peak of 11,055
uncorrectable. Incident 001 accounted for 4,323 in the 21:40–21:50 window
(both endpoints inside, end excluded). Only three of 1,981 jointly valid
pairs had positive uncorrectable increments on both frequencies.
The 465 MHz pattern was episodic and less clearly associated with power.
Even stable V02 had 12 positive intervals at 465 MHz.

## Captured CM-STATUS signatures

Counts use distinct timestamped log lines in half-open UTC windows.
Periodic refresh and a finite ring buffer can hide events. These counts
describe captured signatures only.

| Code | Interpretation | Channel ID | 11:20–11:35 | 11:35–11:45 | 11:45–11:55 |
|---|---|---:|---:|---:|---:|
| 16 | Downstream OFDM profile failure | 193 | 20 | 5 | 0 |
| 21 | PLC failure | 193 | 5 | 2 | 0 |
| 23 | PLC recovery | 193 | 1 | 0 | 0 |
| 24 | OFDM profile recovery | 193 | 2 | 1 | 0 |
| 2 | QAM/FEC lock failure | 25 | 0 | 4 | 9 |
| 5 | QAM/FEC lock recovery | 23 | 1 | 8 | 11 |

See [CableLabs DOCSIS 3.1 MULPI, CM-SP-MULPIv3.1-I21-201020](https://account.cablelabs.com/server/alfresco/3a751ba9-593c-464a-bc91-3675e1824e30)
and [Cisco DOCSIS 3.1 Downstream Resiliency](https://www.cisco.com/c/en/us/td/docs/cable/remote-phy-devices/configuration/guide/b_rpd_full_book_10_x/d31_ds_resiliency.pdf#page=2).

Codes 2 and 5 here concern **different channels** and cannot be paired as
one failure and recovery. UCI table slots 23, 25 and 29 showed 495, 771
and 801 MHz respectively when populated. No mapping from DOCSIS channel
IDs to UCI slots has been demonstrated. Channel 25 cannot be assigned to
801 MHz from these observations.

The literal state `QFMLocked` remains undefined. A4.1 continues to require
`Locked` and a valid frequency. Future rejection reports could distinguish
individual non-Locked states without accepting their counters.

## Evidence and reproduction

The [Incident 001 evidence](../incidents/2026-12-16.md) contains
3,175 snapshots (55,870,937 bytes) from 02:42:08.355418 through
22:19:39.238933 UTC. All 43 original files passed manifest verification.
The input SHA-256 is `c45379b18f6426327e2ccb8a6365b9b408b3643ea3d59330b8f8fc5e44a50c97`.

The separate private directory `data/findings/2026-12-16-rf-regimes/`
contains provenance, commands, software versions, the exploratory script,
aggregate output and A4.1 reruns. Its manifest SHA-256 is
`813ebb65ef6164756359bf53c5d7557c9b9b2a676358de4fec491d157a445ee8`.
The input stays in the original bundle. From the repository root on an
authorized offline host with both evidence sets, run these read-only checks.

```sh
D=data/findings/2026-12-16-rf-regimes
(cd "$D" && shasum -a 256 -c SHA256SUMS)
.venv-analysis/bin/python "$D/rf001.py" | cmp - "$D/results.txt"
```

At revision `b521398`, all six [A4.1](../analysis.md#a41-downstream-codeword-counters)
CSVs reproduced byte-for-byte with a 60-second gap limit, 19 reference
frequencies and `--top 20`. The default top 10 shortened only the ranking.
The script verifies the original manifest and joins both snapshot IDs and
UTC times to the preserved transition summary. It groups by ending UTC hour,
matching run or matching vector, and compares simultaneous valid pairs.
It reads slot states and CM-STATUS code, channel and profile from the frozen
input. All 2,029 distinct CM-STATUS signatures reconcile by time and code
with the preserved event report. No numerical discrepancies were found.

## December 18 follow-up

The separate [overnight Solstice review](../project-status.md#overnight-solstice-collection)
found zero observed correctable and zero uncorrectable increments across
49,581 valid downstream frequency-level comparisons under A4.1 rules.
At 801 MHz, the received counter advanced by **1,497,619,938** across
1,559 of 2,053 adjacent intervals (**75.94% coverage**). The other 494
intervals had zero or invalid frequency observations (370) or missing
channel observations (124). Error behavior there remains unknown.

Two overnight upstream power vectors matched the December 16 V01 and V03
values exactly at all four frequencies. Valid 801 MHz comparisons with
the same vector at both endpoints included 526 V01 matches and 404 V03
matches. Neither group showed codeword error increments.

**Lower upstream power alone is insufficient to explain the earlier
801 MHz impairment.** The association in the frozen December 16 dataset
stands. The windows differ in coverage and received-counter progression,
so raw counts cannot be compared as normalized rates. The physical cause
and timing of the change remain unresolved. The reproduction instructions
above apply only to the original December 16 investigation.
