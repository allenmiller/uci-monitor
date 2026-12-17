## Transient incomplete downstream channel statistics

**Firmware:** UCI 1.5.3.413

**Observed:** December 14, 2026

During analysis of 14 consecutive Inform messages, two messages contained transient zeroed downstream SC-QAM channel records.

Affected records reported:

- `state = "Locked"`

- `freq = "0.0"`

- `total_received = 0`

- `correctable = 0`

- `uncorrectable = 0`

Affected slots:

- Inform sample 0004: slot 30

- Inform sample 0008: slots 25–30

Subsequent Inform messages restored the expected channel frequencies and cumulative counters.

### Hypothesis

The firmware may expose partially populated channel statistics due to asynchronous collection or incomplete statistics retrieval. The underlying cause has not been confirmed.

### Collector requirements

- Preserve original telemetry.

- Flag transient invalid channel measurements.

- Exclude zero-frequency records from active channel counts.

- Maintain last-valid per-channel counter baselines.

- Do not interpret transient zeroed records as counter resets.

- Calculate counter rates using elapsed time between valid samples.

## Live capture identity

Phase 9 adds three fields to the live collector's `capture` object. The collector supplies them locally. The authenticated Inform header and modem document are unchanged.

| Field | Meaning |
|---|---|
| `collector_id` | Canonical lowercase, hyphenated UUIDv4 generated once per collector invocation |
| `session_id` | Separate canonical UUIDv4 generated once per SSH/tshark pipeline invocation |
| `session_sequence` | Positive integer giving acceptance order within the session, starting at 1 |

A collector restart creates both IDs anew. Another pipeline in the same invocation will keep the collector ID, change the session ID and start numbering at 1. UTC midnight, out-of-order dates and switching to supplemental files do not start sessions.

Use `(session_id, session_sequence)` to distinguish accepted records within a session. Frame numbers and TCP stream numbers can repeat across sessions. Sequence order reflects collector acceptance order, which may differ from capture-time order. An unbroken sequence cannot establish uninterrupted modem reporting. Missing transmissions, failed authentication, decode errors and rejected records consume no sequence numbers.

The writer receives the proposed sequence before append. It counts as accepted only after append succeeds. With `--no-archive`, decoding and the normal acceptance checks suffice. A later diagnostic failure cannot reuse the number. A storage failure ends collection and may leave bytes on disk even when append did not report success.

Historical and offline records can omit the fields. Readers should leave unknown identity and order unspecified. No backfill is required. For an unterminated final record, recovery validates each supplied identifier and rejects nonpositive, boolean or noninteger sequence values. A malformed suffix is preserved in a private recovery file. Completed historical lines are not rewritten.

All 13 synthetic Phase 9 tests passed as part of the 200-test suite, including simulated pipeline changes, UTC rollover, failure paths, mixed legacy and session records, and unchanged offline decoding. The [December 17 Solstice check](project-status.md#december-17-rollover-and-session-validation) validated normal identity behavior across 219 accepted observations in one session. The previous invocation used legacy records.

The [isolated CLI validation](project-status.md#isolated-collector-cli-validation)
confirmed that the collector ID survived pipeline replacement. Each new
pipeline received a fresh session ID, including attempts with no accepted
records. Only productive sessions appear in the archive. One session's
sequence continued from 1 through 4 across synthetic UTC midnight. A second
invocation appended sequences 1 and 2 with two fresh IDs, preserving both
existing archive prefixes. Live rollover with identifiers remains unverified.

## Phase 10 reconnection boundaries

Each replacement SSH/tshark invocation has a new session ID, a new sequence starting at 1 and no previous capture timestamp for its first interval. The collector ID, accepted record count, record failures, archive counters and global count limit persist. An unsuccessful session may have no archived rows. Scheduled retries cancelled during shutdown do not count as pipeline attempts.

A changed session ID with the same collector ID marks a pipeline boundary. It does not establish when connectivity was lost or whether the modem rebooted. Use the last and first accepted capture timestamps on either side, retaining uncertainty about missing packets, rejected records, clock changes and transport downtime. The monotonic backoff total measures actual waiting only. It excludes pipeline startup, cleanup and time until the next accepted record.

Only newline-terminated tshark frames reach the live decoder. EOF or shutdown discards an incomplete frame, including partial UTF-8, without counting a rejected Inform. Shutdown while waiting for a busy date lock can also leave a decoded record unaccepted. Neither event consumes a session sequence number. JSONL archive tail recovery is unchanged.

The daily archive can be compressed during a disconnected period. Include supplements when interpreting a returning session. No durable lifecycle log or detailed gap classification is generated. Phase 10 responds to transport termination. Phase 11 adds independent inactivity checks. Validation used synthetic fixtures only.


## Phase 11 watchdogs and capture gaps

In the isolated CLI run, silence triggered capture inactivity. Continuous
malformed lines kept that timer below its deadline while the accepted-record
timer expired. Both cases reconnected. The latter exited 1 after recovery
because 18 rejected records still counted toward final status.

With a 10-second test threshold, 9.999999999 seconds and exact equality
produced no warning. Equality also passed across a session boundary.
The collector flagged 10.000000001 seconds within a session and 12.5 seconds
between sessions. It separately counted equal timestamps and a one-second
regression. These measurements describe synthetic observation intervals
and cannot establish network availability.

**Monitored time.** The pipe reader measures monotonic nanoseconds between checks. Each new pipeline starts both counters at zero when reading begins. The reader charges elapsed time before and after waiting and while framing continuous input, including blank or partial traffic. It checks for expiration at or beyond the configured duration before delivering a ready line. Shutdown wins a tie, followed by capture inactivity and then accepted-record inactivity.

A complete nonblank UTF-8 line clears only the capture idle counter. The reader yields that line to the collector. On resumption it starts a new measured span, preserving prior accumulated time. Decoding, authentication, acceptance checks, archive lock waits, recovery, writes, sync and reporting are outside that span. Only acceptance clears the second counter. This excludes slow rejected-record processing without forgiving earlier inactivity. A blocked filesystem operation can still stall collection indefinitely. Startup, cleanup and backoff do not consume the next session's budget. Phase 10 retry health still measures whole session duration.

**Framing errors.** The monitored reader retains at most 16 MiB of pending line bytes plus bounded read and decoding overhead. The limit excludes LF. Crossing it counts one oversized frame immediately, clears pending bytes and starts discarding through LF or session end. There is no reconnect solely for framing errors. A complete, in-limit line with invalid UTF-8 counts once in a separate counter. Discarded bytes reset neither timer. These counters span sessions and exclude ordinary incomplete tails at EOF.

**Capture time.** The collector compares adjacent accepted epoch timestamps in acceptance order using decimal seconds and a decimal threshold. Live timestamps must be decimal epoch seconds in the half-open range `[-62135596800, 253402300800)`. The collector and storage share the range check. Invalid timestamps reject the record before append regardless of archive mode. They cannot reset acceptance or move the comparison baseline. A complete nonblank line still resets capture inactivity. The storage-only ISO timestamp fallback remains available for synthetic fixtures.

Gap subtraction uses a local 40-significant-digit decimal context. This covers 12 integer digits and 28 fractional decimal places across the full UTC range, including nanosecond timestamps. Finer differences can round. The threshold is parsed directly as a decimal. Original timestamp strings remain unchanged. The session-local interval display still starts over at each pipeline. Gap comparison continues across sessions, UTC midnight and supplemental routing until the collector exits. There is no startup archive scan, schema change or persistent lifecycle history.

An interval strictly above a positive threshold counts as an intra-session or inter-session gap according to the two session IDs. A session change alone is insufficient. The longest gap covers both categories. Zero disables positive gap detection. Equal timestamps still count, and negative intervals produce a signed warning. Every accepted observation becomes the next baseline, including a regression. Rejected records and failed appends never advance it.

A gap measures separation between accepted observations. It cannot establish modem transmission behavior, an ISP outage, a reboot, the extent of capture downtime or the loss of Inform messages or DOCSIS events. The observed roughly 22-second cadence is not guaranteed. No thresholds adapt to it and no missing-message counts are inferred. Historical replay and persistent lifecycle recording remain future work.
