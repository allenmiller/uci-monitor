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

All 13 synthetic Phase 9 tests passed as part of the 200-test suite, including simulated pipeline changes, UTC rollover, failure paths, mixed legacy and session records, and unchanged offline decoding. No live session validation was performed.

## Phase 10 reconnection boundaries

Each replacement SSH/tshark invocation has a new session ID, a new sequence starting at 1 and no previous capture timestamp for its first interval. The collector ID, accepted record count, record failures, archive counters and global count limit persist. An unsuccessful session may have no archived rows. Scheduled retries cancelled during shutdown do not count as pipeline attempts.

A changed session ID with the same collector ID marks a pipeline boundary. It does not establish when connectivity was lost or whether the modem rebooted. Use the last and first accepted capture timestamps on either side, retaining uncertainty about missing packets, rejected records, clock changes and transport downtime. The monotonic backoff total measures actual waiting only. It excludes pipeline startup, cleanup and time until the next accepted record.

Only newline-terminated tshark frames reach the live decoder. EOF or shutdown discards an incomplete frame, including partial UTF-8, without counting a rejected Inform. Shutdown while waiting for a busy date lock can also leave a decoded record unaccepted. Neither event consumes a session sequence number. JSONL archive tail recovery is unchanged.

The daily archive can be compressed during a disconnected period. Include supplements when interpreting a returning session. No durable lifecycle log or detailed gap classification is generated. Phase 10 responds to transport termination. A silent live pipeline may remain undetected until Phase 11. Validation used synthetic fixtures only.
