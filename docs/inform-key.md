# UCI Inform authentication key

SSH authenticates the connection used to transport captured packets.
The device-specific Inform key authenticates and decrypts the message
inside each frame. Working SSH says nothing about the Inform key.
Changing the SSH identity cannot correct an Inform authentication error.

The operator [reproduced acquisition](project-status.md#6-authentication-key)
for the current controller environment and adoption. A protected in-memory
comparison matched the trusted Solstice credential. This guide grants no
authority to access a controller, inspect a credential, decode a capture
or change a running collector.

**Attended M1 requires reproducible acquisition and protected installation.**
Verify the installed copy, effective access and authenticated device identity.
The operator confirmed current-device authentication during M1 under Route B.
Historical key preservation is optional. M1 has no independent backup
restoration prerequisite. The [production checks](deployment-validation.md#135--separately-authorized-transport-and-provisioning)
remain separate.

## File and access requirements

Use a separate protected file containing 32 hexadecimal characters
representing 16 bytes. Supply only the **path** through
[`authentication.key_file`](configuration.md#file-reference) or the
collector's `--key-file` option. Never put the value in TOML, arguments,
environment variables, logs, tickets, reports, unit files or Git.
Protect the file from first creation. Git exclusions provide no access control.

| Context | Expected location and access |
|---|---|
| Solstice | Default `secrets/uci_authkey` under the working directory. Operator-owned directory `0700` and file `0600`. |
| Lagrange deployment design | `/etc/uci-monitor/credentials/inform.key`, directory `0750` and file `0640`, both `root:uci-monitor`. Use the explicit absolute path. |

Check the effective selection first. Explicit collector CLI options override
the selected TOML file, then defaults apply. Relative TOML paths start at
the selected file's directory. CLI paths start at the working directory.
The offline decoder has its own `--key-file` option and does not select
the collector TOML. A configuration check cannot verify the file's
ownership, readability or contents. The [deployment layout](deployment.md#boundaries-and-layout)
explains why the two permission models differ.

## What a successful decode proves

[The decoder](../uci_monitor/decoder.py) checks frame length and magic,
authenticates the payload with AES-GCM using the nonce and complete
40-byte header, then decompresses with zlib and parses a JSON object.
The [collector](../collect_inform.py) also compares the authenticated
header MAC with the configured **management** MAC. Keep the DOCSIS MAC
separate. The [offline decoder](../decode_inform.py) does not perform that
site-specific comparison and writes complete private records.

A successful historical decode supports the key for those frames only.
For current adoption evidence require independently confirmed device
identity, a known capture window after the latest relevant change,
complete frames from that device, successful authentication and decoding,
and a matching management identity. Reconcile expected and observed
counts. An empty selection or an unexplained mixed result leaves the
check open. Keep only redacted outcomes in the review record.

## Troubleshooting by failure stage

Use authorized, sanitized evidence. A single exception name or process
exit code may cover several causes. Stop at the first unresolved stage.

| Observation | Interpretation and next check |
|---|---|
| Configuration rejected before startup | Check the selected file, syntax and path resolution. No key has been tested. |
| Collector cannot load the key | A missing file, wrong working directory, unreadable parent or denied file access can stop startup. Check selection and permissions for the effective account. Keep permissions restrictive. |
| Invalid hex or decoded length | Check the protected candidate against the 32-hex-character convention without printing it. The loader decodes hex and requires 16 bytes. A well-formed value can still be wrong. |
| SSH, host verification, remote capture or tshark failure | Investigate transport and extraction separately. A retry or SSH exit 255 cannot diagnose the Inform key. Preserve strict host verification. |
| No complete frames, malformed fields, bad magic or length mismatch | Confirm capture scope, framing, extraction and completeness before interpreting authentication. Missing input provides no key evidence. |
| `AES-GCM authentication failed` (`InvalidTag`) | Check device and adoption period, key selection and frame integrity. An incorrect key, changed authenticated header or nonce, damaged ciphertext or altered tag can all produce rejection. Do not rotate on this symptom alone. |
| zlib, JSON or document shape failure after authentication | For that frame, authentication succeeded. Check payload compatibility and the decoding stage. A generic `ValueError` alone cannot locate the failing step. |
| Decoded record rejected or no accepted records | Check management identity, timestamp and subsequent acceptance or storage diagnostics. A rejected frame can keep the input timer healthy while the accepted-record watchdog expires. |

Key loading failures stop collector startup. The collector counts individual
authentication rejections and continues. Reconnection cannot reload a changed
key. See [watchdogs](../README.md#capture-watchdogs-and-observation-gaps)
and [session behavior](project-status.md#phase-10-capture-supervision).

## Replacement and recovery

After a controller upgrade, restore or migration, recheck the acquisition
method against the active controller and version. After modem replacement,
reset or re-adoption, confirm the management identity and unique adoption,
reacquire the applicable key and require post-change authentication.
Never assume a key stayed the same or changed. After file loss use the
verified acquisition procedure for that adoption. Stop on ambiguity.

Validate a protected candidate separately. Coordinate both applications,
maintain a single writer across hosts, and follow the
[replacement and rollback procedure](deployment.md#changes-and-rollback).
Use protected same-directory staging, durable atomic replacement and a
deliberate authorized restart. There is no live reload. Restore only a
known compatible, uncompromised prior version. Otherwise keep collection
inhibited and escalate. Preserve existing archives.

Superseded keys may enable authorized decoding of older encrypted captures.
Keeping them increases exposure. Retirement can foreclose future decoding.
Already decoded archives do not require that key for reading. The
[sensitive data workstream](project-status.md#secure-storage-and-management-of-sensitive-project-data)
remains proposed. No retention period, disposal, backup product or new
credential architecture is approved here.
