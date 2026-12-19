# ARM64 laboratory qualification through e.2a.4b

**Interim checkpoint, 19 December 2026 UTC.** Kepler is stopped and UTM
has quit. [Stage D](#stage-d-results) and [DVD-only diagnostics](#dvd-only-diagnostics)
passed. Next is [e.2a.3c supplementary dependency acquisition](lab-setup.md#later-inputs)
pending separate authorization. No recoverable baseline has been established.
The [native storage cases](native-storage-acceptance.md) remain NOT_RUN.

The base installation checkpoint at `013fd7b87e6a9cc12a1fe8d747963a34e689c71a` had a clean
index and tracked tree. Six untracked review patches were retained. The
existing 1,258-test baseline (338 application/configuration, 820 deployment,
100 analysis) was not rerun for this work. No guest regression result exists.

## e.2a.1 and e.2a.2 — Host and application

The accepted preflight identified macOS 27.3 (26C62), Apple silicon,
12 logical CPUs, 24 GiB RAM and hypervisor support. The operator approved
a 128 GiB lab budget and a separate 200 GiB host free-space reserve.
The no-cost direct [UTM release](https://github.com/utmapp/UTM/releases/tag/v5.0.9-2)
provided bundled QEMU. The DMG matched the reviewed SHA-256. Source and
installed UTM 5.0.9 build 132 passed signature and Gatekeeper checks
(notarized Developer ID, Turing Software, LLC). Quarantine was preserved.

- Initial launches ran translocated. CLI version and inventory returned
  error `-1708`. After quitting and moving the actual bundle out of
  Applications and back in Finder, the operator observed the installed
  execution path and working interactive queries. This association does
  not establish the internal cause.
- With UTM already running, `-1743` persisted in a different execution
  context. iTerm2 already worked. Terminal worked after the operator
  restored UTM-specific Automation consent. In VS Code, a generic version
  query succeeded without prompting. A VM-count query prompted for VS Code
  consent. The operator approved only UTM control. Integrated-terminal and
  subsequent Codex checks passed. No broader access was needed.
- Five warm and five CLI-activated cold application cycles passed with
  version, empty inventory, negative control and cleanup checks. Recorded
  startup-to-identity ranges were 0.137–0.157 s and 0.587–0.623 s respectively.
  Earlier inconclusive quit observations were excluded. A transient
  `(UTM)` process name during exit permitted bounded observation only under
  the [termination rule](lab-setup.md#application-controls). It proved
  neither exit nor identity on its own. VM cold-start reliability remains open.

## e.2a.3a — Authentication

The initial tooling gap was resolved with Homebrew 7.0.21 after reviewing
the preview and comparing it immediately before installation. Eight ARM64
bottles including `gnupg` 2.5.24_1 were installed without source builds or
unrelated formula changes. The postinstall agent-stop attempt found no
agent. Both isolated binaries reported 2.5.24. A pre-install inventory
initially written to the wrong record directory was checked and relocated
without changing accepted entries. Use distinct destinations for every phase.

The authorization instructions omitted a digit when transcribing Debian's
correct published fingerprint. Authentication stopped at 39 digits. The operator
confirmed the omitted hexadecimal digit and authorized the corrected
candidate. The full fingerprint in the [guide](lab-setup.md#authenticated-inputs)
matched Debian's verification page and role key material. GnuPG verified
the RSA-4096 primary self-certification and sole encryption subkey binding.
Two third-party certification revocations were distinct from primary or
subkey revocation. Neither key showed expiration or revocation at review.
The official listing provided separate evidence of signing use.

The primary signed the DVD SHA512SUMS on 21 November 2026 with RSA/SHA-256.
Two isolated gpgv checks succeeded with matching status output. One exact
ARM64 DVD-1 entry matched the downloaded 3,993,284,608 bytes. The HTTPS
mirror transfer took 380.682 s at a 10 MiB/s limit without resume. The
authenticated image was promoted only after verification and rechecked
after ejection and shutdown.

## e.2a.3b — Inventory only

Host bsdtar read selected metadata without mounting the ISO. Release
lengths and SHA-256 matched main (4,478), contrib (3) and non-free firmware
(31) package entries. A preliminary name traversal reached 101 packages
(about 42 MiB compressed, 174 MiB declared installed). It did not solve
versions, providers, conflicts or guest state. All baseline candidates
were present. Missing attr, strace and quota tools were optional.
No supplementary Debian downloads are currently justified.

PyPI release, Simple API and core metadata supported a provisional
4.92 MiB binary closure for standard ARM64 CPython 3.13 with glibc 2.41.
No wheel payload was acquired. See [later inputs](lab-setup.md#later-inputs).

## e.2a.4a — Installed guest

The operator approved temporary default placement followed by UTM Move
before execution. The private bundle contained a standalone QCOW2 v3
disk with 20 GiB virtual capacity and 196,928 bytes initial file length.
The installed system booted after removal of the read-only DVD.

| Observation | Result |
|---|---|
| Runtime | QEMU ARM virt, UEFI, two CPUs, 3 GiB assigned, 2.9 GiB visible. Launcher showed `-accel hvf` with no TCG fallback and `-nic none` |
| System | Debian 13.8, kernel 6.12.117+deb13-arm64, aarch64, dpkg arm64, Python 3.13.5, glibc 2.41, systemd 257.13 running |
| VirtIO disk | vda1 16 MiB unmounted, vda2 967 MiB at /boot/efi, vda3 18 GiB at /, vda4 1 GiB active swap with zero observed use |
| Root | ext4 rw,relatime,errors=remount-ro. 904 MiB used, 16 GiB available, 1,144,358 free inodes |
| Console inventory | 313 installed rows after correction. File retained inside guest, checksum transcribed. No independent export or comparison |
| Clock | Pacific corrected to UTC. RTC matched UTC. NTP service active but unsynchronized. No clock readiness claim |
| Network | Only loopback, empty IPv4 and IPv6 main routes, reconfirmed by operator after reboot. OpenSSH client present, no server observed |

**Isolation exceptions.** The first boot halted at GRUB because disabling
USB sharing alone left three redirection devices. Setting the maximum to
zero removed them on the second launch. Dynamic display resizing, clipboard,
directory sharing and host USB sharing were disabled. The operator accepted
UTM's built-in guest-agent port only while dormant. Debian installed and
activated the agent, violating that condition. After reviewing a single
package purge and obtaining approval, the operator corrected the installation
and rebooted. No QEMU or SPICE package matched the console query and the
agent was inactive. No guest-agent commands were issued by this workflow.
Continuous isolation during installation is unproven. Recheck after package
changes and restores.

**Resource exception.** Memory pressure reached warning level 2 with zero
reported swap. Work paused and the operator accepted continuation for the
controlled reboot. This was a one-time decision. After guest poweroff,
two observations showed stopped with no launcher. UTM quit in 0.47 s and
helpers cleared. Pressure returned to level 1, with 827.11 GiB free, about
5.32 GiB used by the lab and 1.30 GiB by the VM. Concurrent sustained load
and collector continuity were not measured.

At the original base installation checkpoint, the 53-entry Kepler manifest
and preceding evidence were verified privately. The separate checkpoint
index links host records to operator observations. These checksums exclude
the mutable VM disk. No recovery baseline, scratch disks, diagnostic
provisioning, application environment,
native execution, target or service qualification, package lifecycle
acceptance or production authority follows from this result. See the later
[e.2a.4b diagnostic provisioning results](#dvd-only-diagnostics).

## Serial qualification

**13.2.2e.2a.4a.1 — PASS on Kepler.** Stages A–C used repository baseline
`b7e6b846ab69a9acd6a6cbf2ce97c04ee5ddc238`. The private controllers run
on Solstice outside the application and native runner. The
[operating guide](lab-setup.md#serial-management) describes reconstruction.

### A — Connection and login

UTM 5.0.9 build 132 rejected two minimal AppleScript configuration
requests with error `-1700`. The saved configuration stayed unchanged.
This workflow required the GUI. Adding one **Pseudo-TTY Device** with
**Automatic Serial Device** changed only the serial list. Runtime scripting
worked. The VM's single serial port reported a local address matching
the PTY master held by the registered guest's QEMU launcher.

The graphical console showed `/dev/ttyAMA0` as the active Linux console
with its serial getty already running. Operator login via `screen` confirmed
the same device, bidirectional communication and exit status 1 for
`false`. The operator confirmed return to the login prompt after logout.
Closing and reopening the client allowed fresh authentication. An earlier
tmux/client difficulty remains unexplained.

### B — Programmatic commands and recovery

The Python standard-library controller separates endpoint checks and
terminal I/O from framing and operator login. It checks the device owner,
tty group and mode 0620, excludes visible competing clients, requests
exclusive access and verifies its own PID and descriptor. This cannot
exclude privileged host interference. Synthetic testing exposed a pending
input flag on restoration. Flushing pending input during restoration fixed
the mismatch. The ownership check also needed to account for both fields
returned by the host's open-file query.

Two early runs stopped after identity validation. The exact rejection
cause remains unresolved. A separate login timeout was consistent with
an existing shell observed later. The sequence could not be established.
Recovery included a guest reboot and manual logout. The revised interface
check used fixed-format output. No uncertain command was replayed automatically.

The operator entered the password at a hidden local prompt. Each command
used a fresh 128-bit tag and separate start and completion lines with the
immediate exit status. The controller limited commands to 1,024 wire bytes
and output to 8,192 normalized bytes, with an eight-second ordinary deadline
and three-second idle limit. See the [operating limits](lab-setup.md#historical-stage-b-and-c-procedures).

The successful trial ran 12 fixed
unprivileged checks. Identity, isolation, empty and multiline output,
a deliberate nonzero status, marker-like text and repeated commands all
matched expectations. A five-second sleep exceeded the two-second trial
deadline. The controller closed the port and left the result unknown.
The graphical console showed the login had ended and the getty had returned.
Fresh discovery and authentication preceded five successful repeat checks
and clean logout. Controlled disconnection and reconnection passed.
Unexpected EOF was tested synthetically only.

### C — Bounded evidence export

Each C1 envelope carried a fresh identifier, byte count, SHA-256, canonical
Base64 and a completion field inside the command frame. The 4,096-byte
maximum used 5,464 Base64 characters and 5,576 normalized bytes including
metadata and newline, within the 8,192-byte command output limit.
The host checked framing, count, digest and expected bytes before publishing
by exclusive hard link from a private temporary file. Independent readback
confirmed all five files were regular, single-link and mode 0600 in a new
0700 directory. No temporary or oversized file remained.

| Disposable input | Bytes | Live result |
|---|---:|---|
| Empty | 0 | Matched |
| Multiline text | 13 | Matched |
| All possible byte values | 256 | Matched |
| Maximum binary fixture | 4,096 | Matched |
| One byte over limit | 4,097 | Rejected with status 42 |
| Sanitized architecture and Python major version | 22 | Matched |

For each match the guest count and digest agreed with decoded bytes,
independent host expectations and the final file. This establishes transfer
integrity without independently authenticating guest claims. Stage C did
not export the complete original package inventory. [Stage D](#stage-d-results)
subsequently exported and independently verified it. The separate
**47-test controller baseline** passed on the Stage C candidate
(23 inherited and 24 export tests).
It does not change the 1,258-test application baseline.

### Stage C isolation and scope

The launcher showed HVF and no NIC. Before and after export the guest
reported only loopback, empty main route output and no matches for the
checked agent processes or shared filesystem types. The dormant channel
exception remains. Serial logout, terminal restoration and descriptor
release passed. After graphical poweroff, two stopped checks agreed,
the launcher and PTY disappeared, UTM quit normally in 0.31 s and the
helper recheck was clear. Stage C pressure samples were level 1 with
zero swap. Final free space was 805.72 GiB and lab usage about 5.32 GiB.

The 4,096-byte limit applies to Stage C. Arbitrary interactive programs
and unrestricted streaming remain outside qualification.

### Stage D results

**PASS for bounded authenticated serial administration.** Stage D and
e.2a.4b used repository baseline `42607d20672c05efc026be0c28d366ef4c5b321e`.
The [routine procedure](lab-setup.md#routine-stage-d-operation) retains
exclusive local serial access, operator authentication and the dormant
guest-agent channel exception. All 70 controller tests passed (47 inherited,
23 new), separate from the 1,258 application tests.

The successful integrated session required two password entries, for login
and sudo. It verified identity and isolation, transferred a synthetic script
and confirmed root ownership of the package database with protected execution.
A five-second silent command completed and a deliberate exit status of 7
was reported correctly. Both exports verified. Logout, terminal restoration,
endpoint release, normal shutdown and independent cleanup checks passed.

An earlier privileged identity probe returned a control byte that failed
frame validation. Its exit status remains **unknown**. Independent inspection
confirmed an idle shell, unchanged inventory and no running privileged
operation. The probe was never replayed. The ownership check was a separate
operation.

| Live transfer | Bytes | Chunks | Elapsed | KiB/s |
|---|---:|---:|---:|---:|
| Script upload | 2,211 | 5 | 90 ms | 23.9 |
| Synthetic report export | 24,576 | 5 | 205 ms | 117.3 |
| Package inventory export | 15,872 | 3 | 115 ms | 135.4 |

Chunk round trips averaged 18 ms up and 38–41 ms down including
acknowledgement, framing and resource checks. Uploads use 480-byte chunks
and a 64 KiB script limit. Exports use 5,400-byte chunks with a 1 MiB file
limit and 8 MiB session limit. Maximum-size coverage was synthetic only.
Absolute and idle deadlines in seconds are 8/3 for short commands,
120/120 for quiet operations, 900/900 for package transactions and 15/15
per chunk. Each file’s chunk loop has a 300-second absolute deadline.
The sudo profile declares 90/60 seconds. Its authentication path enforces
the 90-second overall deadline with a 10-second serial idle limit. Guest
login has a 70-second deadline and the same serial idle limit. Both allow
up to 45 seconds for hidden input within the remaining deadline.

## DVD-only diagnostics

**13.2.2e.2a.4b — PASS.** One Stage D session required two password
entries. Three brief UTM media operations cleared the drive before boot,
inserted the authenticated DVD and detached it after use. APT retained its
source and trust settings. The privileged preview matched both preserved
simulations exactly. All five payloads came from the verified read-only
DVD with zero network acquisition.

| Package | Architecture | Version |
|---|---|---|
| `acl` | arm64 | `2.3.2-2+b1` |
| `python3-venv` | arm64 | `3.13.5-1` |
| `python3.13-venv` | arm64 | `3.13.5-2+deb13u5` |
| `python3-pip-whl` | all | `25.1.1+dfsg-1` |
| `python3-setuptools-whl` | all | `78.1.1-0.1` |

The inventory grew from 313 to 318 packages with zero upgrades, downgrades
or removals. Storage increased by 3.27 MiB. The package profile returned
status 0 in 0.680 seconds including checks, too short to exercise its extended
deadline. `dpkg --audit`, `apt-get check` and bounded utility checks passed,
including ACL, capability, namespace, filesystem and process tools.

The ordinary account created a disposable Python 3.13.5 environment and
bootstrapped pip 25.1.1 offline. The interpreter and pip belonged to that
environment. System site packages were excluded. The environment was removed
and no supplementary Python packages were installed.

Eight exports totaling 48,700 bytes verified independently on Solstice.
They comprise both inventories, two simulations, transaction and diagnostic
reports and both statuses. Guest originals remain intact. Guest-only scripts,
shutdown output and earlier unexported records remain outside host manifest
coverage. The DVD was unmounted before detachment and both media hashes
matched afterward. Checks found only loopback, no routes, prohibited agents
or shares. Normal shutdown, PTY disappearance, launcher exit, UTM termination
and helper cleanup were verified. Native cases remain NOT_RUN and production
deployment remains unauthorized. Actual service contexts remain unverified.
Lagrange retains [SSH-only management](native-storage-acceptance.md#management-and-transfer).

## Private evidence

Paths are relative to the private lab root. Verify each source or workflow
manifest from its controller directory. The inventory digests below identify
the independently exported files in the provisioning evidence manifest.

| Inventory | SHA-256 |
|---|---|
| Before (313) | `de15ad26fbe8e829ce922c3a928332da11fb2d17fa8866a25ecf90c88b1c1a2a` |
| After (318) | `8e149a93134e081bef2bd80b974a0da0a82f53fe2272f72b438182a7dd8b0fe9` |

| Manifest | SHA-256 |
|---|---|
| `checksums/kepler-4a-checkpoint-01.sha256` | `77ff09256da3fb2ed324b541ce469433a3f5c5c9eea1f8154b2443102373a483` |
| `checksums/kepler-serial-A-complete-02.sha256` | `a2ccf275e3e141f3af9f614f339368a43dbe6be93b4cd43266ea9602d0b199f0` |
| `tools/kepler-serial/stage-b-01/records/source-05.sha256` | `8b5961f6f51cfcdbdeecd4a6c4b81424b96d1ee4e0eda5d2c2ec808da2a3d821` |
| `checksums/kepler-serial-B-complete-01.sha256` | `e87ce870e97f4c6fb0846621e0a39315d8a59a0f0d007478da961e4d3124a850` |
| `tools/kepler-serial/stage-c-01/records/source-02.sha256` | `83effc68b1df91637d1aadafa6edb9d12b4052b10bc8d7942172222013efa5af` |
| `checksums/kepler-serial-C-complete-01.sha256` | `c6990fdeffc158566c5237f18d117ef374afea0f05719eac7b2db3830b2051e5` |
| `tools/kepler-serial/stage-d-01/records/source5.sha256` | `b2632e4e30dff8473f0c97186fe3b3af8fb6923a3ee270cfc567a58b08478761` |
| `tools/kepler-serial/stage-d-01/evidence.sha256` | `e32d08a27d581f1f3c14907535b76c30b103dc3548d15ea231b14781c2559571` |
| `records/kepler-4b-01/pause-01/manifest.sha256` | `3cf3cc25f54aa482c09f55bc716d85b6d37982185e03636f6509a39d4d9a5dd3` |
| `tools/kepler-serial/diagnostics-4b-02/records/workflow.sha256` | `602411da46637531418efb010b2bc2c6a106a51e42df163aadbd5f5491e4490c` |
| `tools/kepler-serial/diagnostics-4b-02/evidence.sha256` | `a4d6652de6b121a31ba1f9e5e627a6ab442d74f98e3a9a4e431c9479e0afbfcb` |
