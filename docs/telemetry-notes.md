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
