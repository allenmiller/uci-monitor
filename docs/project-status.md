# UCI Monitor — Project Status

**Last updated:** December 15, 2026  
**Status:** Proof of concept complete; continuous collector implementation pending.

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
| Production host | Raspberry Pi, deployment pending |
| Repository | ~/git/github/allenmiller/uci-monitor |
| Version control | Git, GitLab |
| Python environment | .venv |
| External Python dependency | cryptography |

Passwordless SSH access from Solstice to the gateway has been established and tested.

## 3. Current implementation status

### Completed

- [x] Identify UCI management traffic.
- [x] Identify gateway packet capture interface.
- [x] Establish passwordless SSH access.
- [x] Capture Inform traffic using native gateway tcpdump.
- [x] Extract complete HTTP Inform payloads using tshark.
- [x] Locate and retrieve UCI authentication key.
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

### Pending

- [ ] Implement automated decoder unit tests.
- [ ] Implement reusable live capture module.
- [ ] Implement continuous collector.
- [ ] Implement complete telemetry archive.
- [ ] Implement SQLite event database.
- [ ] Implement persistent event deduplication.
- [ ] Implement timestamp normalization.
- [ ] Implement capture gap detection.
- [ ] Implement possible event log gap detection.
- [ ] Implement automatic reconnection and watchdog.
- [ ] Implement TOML configuration.
- [ ] Implement configurable retention policies.
- [ ] Deploy Raspberry Pi systemd service.
- [ ] Implement RF metrics processing.
- [ ] Implement historical aggregation and visualization.

## 4. Repository structure

Current implemented files and local working data:

```text
uci-monitor/
├── .gitignore
├── decode_inform.py
├── requirements.txt
├── uci_monitor/
│   ├── __init__.py
│   └── decoder.py
├── docs/
│   └── telemetry-notes.md
├── tests/
├── systemd/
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

The authentication key, packet captures, decoded telemetry and virtual environment are excluded from version control.

The decoded Inform documents contain potentially sensitive device information and tokens. They must not be committed to GitLab.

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

The UCG-Ultra uses PostgreSQL rather than MongoDB for its UniFi Network database.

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

The key has already been retrieved and stored locally in:

```text
secrets/uci_authkey
```

It is excluded from Git.

The key may change if the modem is readopted.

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

This suggests that event log refreshes may occur independently of Inform transmission, possibly on a five-minute cadence. This is not yet confirmed.

Comparison of the two distinct event snapshots:

| Measurement | Count |
|---|---:|
| Previous snapshot | 20 |
| Current snapshot | 20 |
| Common events | 7 |
| Added events | 13 |
| Removed events | 13 |
|