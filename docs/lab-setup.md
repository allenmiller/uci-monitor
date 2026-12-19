# Reconstructing the disconnected ARM64 lab

Use the [qualification report](lab-qualification.md) for observed versions,
exceptions and results. These instructions require separate authorization.
Laboratory preparation is complete. The [e.2b implementation](native-runner.md)
is complete and published. Execution requires separate e.2c authorization. Keep Kepler stopped and the
[local recovery baseline](#local-recovery) unregistered.
Never overwrite the existing bundle.

## Host and records

Use the tested Apple silicon host profile or qualify differences first.
Verify hypervisor support, normal memory pressure and space for media,
full disk growth and independent cold copies within 128 GiB while leaving
200 GiB free. Stop on pressure, collection delays, unexpected privileges,
unknown devices, integration or ambiguous state. Preserve failures before
review. Never adjust production services to accommodate lab load.

Use a private root outside the checkout, for example
`~/Library/Application Support/uci-monitor-lab/`. Use umask 077 and
owner-only directories. Check ownership, location and absence of symlinks
before writing. Separate these paths under the root.

- `media/` holds verified images and clearly named partial transfers.
- `machines/` holds the stopped or active UTM bundle.
- `openpgp/debian-cd/` contains independent `home/`, `candidate/`,
  `authenticated/` and `verification-logs/` directories.
- `records/<unique-step>/` and `checksums/<unique-step>.sha256` hold
  observations and manifests. Allocate new names and refuse collisions.

## Application controls

Use the [direct UTM DMG](https://github.com/utmapp/UTM/releases/tag/v5.0.9-2).
Verify SHA-256
`1a76ddcf61ab424a5ae1d1b68a16a9b2e84b748716afce905ee77740d8e86127`
against the reviewed release before read-only attachment. Preserve quarantine.
Check source and installed bundles using `codesign --verify --deep --strict`,
`codesign -dv --verbose=4` and `spctl -a -vv`. Require matching identity,
build 132, version 5.0.9 and Gatekeeper acceptance. Install the complete
bundle in Applications (ditto was used), detach and verify the running
executable path. A matching checksum alone does not authenticate the publisher.

Use the installed bundle's `Contents/MacOS/utmctl`. Bound each version,
list or status query to 12 seconds. Verify the expected inventory and
a meaningful failure for an absent VM. On a fresh lab test five GUI-first
and five CLI-activated cycles with no VM running. Verify the new process
and normal quit on each. Querying a closed application can activate it.
Use process observations instead for final cleanup.

- For `-1708` check App Translocation. Quit normally, move the actual app
  out and back using Finder, then launch from Applications and recheck.
- For `-1743` compare the same warm query in the intended execution host.
  Use only operator-approved macOS Automation access from that application
  to UTM. The consent-triggering query in the VS Code terminal was
  `osascript -e 'tell application id "com.utmapp.UTM" to count virtual machines'`.
  Recheck from the actual client. Respect separate sandbox approval.
  Do not reset TCC, strip quarantine or broaden permissions.
- Quit only after all guests have stopped. Request normal termination of
  the verified installed app. Within the original 15-second deadline,
  tolerate a bare `(UTM)` only for read-only polling after accepted quit
  with matching PID, effective UID and start time. Never act on that name.
  Start times have second precision. Require disappearance and a separate
  helper recheck. Stop on ambiguity, mismatch or timeout.

## Authenticated inputs

The tested host used Homebrew 7.0.21. Preview `brew install --dry-run
--formula gnupg` with `HOMEBREW_NO_AUTO_UPDATE=1`,
`HOMEBREW_NO_INSTALL_CLEANUP=1` and `HOMEBREW_NO_ANALYTICS=1`.
Stop for review before installation or any tap initialization. Recheck the
approved transaction, versions and ARM64 bottles immediately before running
the same command without the dry-run flag. Compare receipts, inventory and
binary hashes afterwards. Verify absolute Homebrew gnupg bin paths for
gpg and gpgv (both 2.5.24). Check for lingering agents.

1. Use explicit isolated HOME, GNUPGHOME and `--homedir` on every operation.
   For gpg use `--no-options --batch --no-autostart --no-auto-key-retrieve
   --auto-key-locate clear --no-default-keyring` and a dedicated candidate
   keyring. Keep personal configuration and private keys out of the lab.
2. Compare [Debian's image signing information](https://www.debian.org/CD/verify)
   with [Debian role key material](https://keyring.debian.org/). Reviewed
   primary fingerprint: `DF9B 9C49 EAA9 2984 3258 9D76 DA87 E80D 6294 BE9B`.
   Require all 40 digits and stop on any difference. Inspect `--show-keys`,
   isolated import, `--with-colons --check-sigs` and `--list-packets`.
   Check identity, capabilities, algorithms, dates, revocations and bindings.
   Require evidence of current authorization beyond the absence of revocation.
   Export only the verified certificate with `--export-options export-minimal`
   and its full fingerprint to the authenticated binary keyring. Hash it.
3. Keep original SHA512SUMS and SHA512SUMS.sign from the exact
   [ARM64 DVD distribution](https://www.debian.org/releases/trixie/debian-installer/).
   Current mirrors can change. Use isolated gpgv with explicit `--keyring`
   pointing only to that export, separate `--status-fd` and diagnostic logs.
   Require exit zero, exactly one expected GOODSIG and VALIDSIG, authorized
   full signing and primary fingerprints, acceptable time and algorithms,
   and no ambiguous or adverse status. Check certificate state separately.
4. Require one exact entry for `debian-13.8.0-arm64-DVD-1.iso`. Record HTTPS
   redirects and expected 3,993,284,608 bytes. Download to a fresh partial
   file at up to 10 MiB/s with finite connection, stall and transfer limits.
   Verify length and complete signed SHA-512 before promotion. Local SHA-256
   was `3a58d90491353ab3f9a84b7b37a6bd8a0dab7ae096f910f5cd9a3cc9f9a6ece0`.
   Never substitute another release on mismatch or unavailability.
5. Use macOS bsdtar to list and stream only `dists/trixie/Release` and
   selected `binary-arm64/Packages.gz` members. Verify lengths and digests
   before parsing. Keep the installer index separate from normal packages.

## Guest creation and installation

1. The installed CLI lacks create. Use UTM's New → Virtualize → Linux.
   Keep Apple Virtualization unchecked. Select QEMU ARM64 virt, two cores,
   3072 MiB, display without OpenGL, ISO boot and one 20 GiB disk.
   Leave sharing blank. Name the VM kepler and open settings after saving.
   Temporary default placement required explicit approval. While stopped,
   use **Move** to place `kepler.utm` under `machines/` before first boot.
2. Remove Network and Sound. Disable clipboard and dynamic resolution,
   select directory sharing None, leave USB 3 emulation for input and
   media, disable host USB sharing **and set its maximum to zero**.
   Keep UEFI and hypervisor enabled, local-time clock off, no custom
   arguments, passthrough or automatic startup. Reproduce the completed
   base installation without a serial device.
3. Recheck the saved plist and UTM's registered file and drive sources.
   Require the authenticated ISO on the read-only removable CD drive and
   one writable VirtIO disk in the private bundle. Verify QCOW2 virtual
   size 21,474,836,480 bytes, no backing file or external data, no path
   substitution. Inspect the header only while stopped. Reject unknown disks.
4. Use a bounded `utmctl start kepler` (60 seconds for launch only).
   Before proceeding past GRUB, inspect the matching UTM QEMULauncher
   twice. Require `-accel hvf`, no TCG fallback, `-nic none` and no network
   backends, USB redirection, passthrough, file sharing or SPICE agent
   integration. A guest-agent port alone is conditionally permitted.
   If redirection appears at GRUB, press C and use `halt`, verify shutdown,
   correct the maximum and recheck. Do not bypass UTM with custom arguments.
5. Use text Install, no Ethernet card, local lab accounts and UTC.
   Keep credentials in the console only. Verify administrative access
   without relying on paste. Confirm the sole VirtIO disk before writes.
   Use guided entire disk, all files together, EFI, ext4 and swap without
   LVM or encryption. Decline extra media, mirror and usage survey.
   Select standard system utilities only. Deselect SSH server and desktops.
6. At completion eject the ISO before continuing. An empty removable
   drive may omit its source property. Corroborate with zero host size,
   the correct fixed disk and a fresh ISO hash. Boot from disk.
7. Check packages and service state immediately. Debian installed an active
   agent despite the task selection. Stop on that finding. Preview
   `apt-get -s purge qemu-guest-agent`. The approved correction removed
   only that package with `sudo apt-get purge qemu-guest-agent`, without
   autoremove. Review any repeat transaction first. The operator also used
   `sudo timedatectl set-timezone UTC` and rebooted. Do not enable networking
   or configure NTP. Never use the agent for commands or transfers.

## Console and shutdown

Use the local console. Check `cat /etc/debian_version`, `uname -a`,
`dpkg --print-architecture`, `nproc`, `free -h`, `getconf GNU_LIBC_VERSION`,
`systemctl --version` and `python3 --version`. Use `lsblk`, `findmnt /`,
`df -h /`, `df -i /` and `cat /proc/swaps`. Record `timedatectl`,
`systemctl is-system-running` and `systemctl --failed`.

Require only loopback from `ip -br link` and `ip -br addr`. Empty main tables
from `ip route` and `ip -6 route` corroborate isolation but cannot establish
it independently. Also verify the host configuration and live QEMU arguments.
Repeat after reboot.

For future checks supplement `dpkg -l | grep -Ei 'qemu|spice|openssh'`
with explicit package and unit checks. Run user-service checks as the
logged-in guest user.

```sh
dpkg-query -W qemu-guest-agent spice-vdagent spice-webdavd openssh-server
systemctl is-active qemu-guest-agent.service spice-vdagentd.service spice-webdavd.service ssh.service ssh.socket
systemctl --user is-active spice-vdagent.service
pgrep -x 'qemu-ga|spice-vdagentd|spice-vdagent|spice-webdavd|sshd'
```

Require each prohibited package absent, no active service or socket and
no matching process. Check each result individually. Missing tools,
unavailable service managers and query failures need investigation.
An installed SSH client alone is permitted.
Preserve `dpkg -l | grep '^ii'` in a fresh guest file and record its count
and SHA-256. Do not overwrite the original inventory.

Use guest `sudo systemctl poweroff`, verify stopped twice and launcher exit,
then apply the application quit rule. Record host pressure and space again.
Keep private command results, timestamps, digests, exceptions and operator
observations separate from inferred conclusions. From the lab root, hash
each completed record with `shasum -a 256` into a new manifest and verify
with `shasum -a 256 -c`. Preserve preceding manifests unchanged.

## Serial management

**Phase 13.2.2e.2a.4a.1 passed on Kepler.** Use Stage D for routine
administration with the [phase-specific identity checks](lab-qualification.md#scratch-storage-and-recovery)
for three-disk Kepler. The original single-disk profile will reject it.
Keep the graphical console available for exceptional recovery.
See [qualification results](lab-qualification.md#serial-qualification).
The port setup below is for authorized reconstruction only. Do not add a
second port to Kepler.

### Configure and bind

1. With Kepler stopped, verify the bundle, fixed disk and isolation checks
   above. Save a private copy of the configuration for comparison. This
   does not back up the disk. In UTM **Edit → Devices → New → Serial**,
   choose **Pseudo-TTY Device** and **Automatic Serial Device (max 4)**.
   Save and require exactly one change from the graphical base, a single
   serial entry with mode `Ptty` and target `Auto`. Leave TCP, guest tools,
   shares, USB redirection and custom arguments disabled.
2. Start the verified VM by registered identity. Repeat launcher and
   isolation checks. On every launch or reconnect use the running VM's
   Details and UTM scripting interface. Match its ID, bundle and disk.
   Require one serial port with interface `ptty`. Read its `address` and
   match the slave minor to the launcher's PTY master via `lsof`. Require
   one PTY backend routed to the automatic serial device. Never select a
   path by name or recency. Discard the binding on reboot or connection loss.
3. Check the character device, current owner, tty group and mode 0620.
   Refuse competing clients. Open without following links, compare the
   descriptor identity to the path, request exclusive access, verify the
   sole visible PID and descriptor and recheck binding before input.
   Never change device permissions. Keep privileged host access trusted.
4. On the graphical console check `cat /sys/class/tty/console/active`,
   `who`, `ps -t ttyAMA0` and `systemctl is-active serial-getty@ttyAMA0`.
   Expect the observed `ttyAMA0`, an active getty and no authenticated
   serial session. Stop on a mismatch. No boot argument or service change
   was needed. For manual verification only, use `screen` with the freshly
   verified endpoint at 115200, log in normally, check `tty`, log out
   and close the client completely before controller access.

### Routine Stage D operation

Verify each source manifest from its stage directory. Copy only verified
sources and tests into a new owner-only sibling directory at the same depth
under `tools/kepler-serial/`. Create an empty private `records/` there and
verify the copy against the original manifest. Run from the copy to keep
accepted records unchanged.

1. Prepare the complete authorized workflow and verify its scripts on
   Solstice before requesting credentials. Use the private Python standard
   library controller outside the application and native runner. Preserve
   accepted stages A–C. Never rerun a qualification or installation script
   as a way to open a session.
2. Launch the prepared `.command` file with `open -a Terminal`. Require
   a user-owned foreground TTY with tracing and recording off. Keep existing
   UTM automation permissions. The optional System Events investigation for
   DVD controls was unnecessary, outside Stage D and discontinued after
   permission denial. Routine management requires neither System Events
   nor Accessibility automation. Use brief manual media changes when needed.
3. Rediscover and bind the verified PTY exclusively. Stop on competing
   clients. Authenticate the normal guest account and verify identity and
   isolation. Accept passwords only at hidden foreground prompts. Use
   normal sudo authentication and existing policy, without extending its
   lifetime. Never store credentials, grant additional privileges, enable
   passwordless sudo or install permanent privileged helpers.
4. Transfer only reviewed scripts in ordered chunks to private staging.
   Verify byte count and SHA-256 against the host source before atomic
   publication. For privileged execution, read bounded input into immutable
   bytes, verify length and digest again inside the privileged interpreter
   and execute those exact bytes without reopening a writable path.
5. Select the [bounded profile](lab-qualification.md#stage-d-results)
   for each operation. Persist the operation ID, start, completion and
   exit status. On disconnect or missing completion, preserve the unknown
   outcome. Never replay automatically. Independently check sessions and
   processes, then use fresh endpoint discovery and read-only reconciliation
   of locks, inventories, logs and artifacts before deciding how to proceed.
6. Export evidence in ordered, strictly decoded chunks within individual
   and aggregate limits. Recheck the source and verify full size and SHA-256
   before atomic publication to a host-selected private path. Verify the
   final file and retain guest originals. Repeat isolation checks, log out,
   restore the terminal and release the descriptor. Verify shutdown and
   endpoint disappearance independently.

### Historical Stage B and C procedures

These instructions describe the earlier qualification scope only.
Use a foreground host terminal with tracing and recording off. Run
`python3 -I -B -S serial_lab.py` with the appropriate single argument.

| Private controller under `tools/kepler-serial/` | Qualified mode |
|---|---|
| `stage-b-01/` | `trial` runs the fixed checks and intentional timeout. Use `reconnect` only after independent recovery checks. |
| `stage-c-01/` | `export` runs isolation checks, disposable fixtures and a sanitized report, then repeats the checks and logs out. |

- Enter the ordinary guest password only at the hidden operator prompt.
  Never put credentials in arguments, logs or evidence. Require fresh
  authentication, the expected guest, unprivileged account and serial TTY.
  Stages B and C reserved privileged operations for the graphical console.
- The controller uses raw 115200 serial I/O. Connection budget is 25 s,
  authentication 70 s with 10 s receive idle and 40 s for password entry.
  Fixed commands have a 1,024-byte wire limit, 8 s deadline and 3 s idle
  limit. Require fresh 128-bit identifiers, separate start and end lines,
  immediate guest exit status and the synchronized prompt. Validate the
  expected status separately from frame completion. Allow only the exact
  optional echo and printable ASCII with LF or CRLF, at most 8,192 normalized
  output bytes. Reject stale, duplicate, malformed or incomplete frames.
  Treat output as data and escape controls for display.
- On timeout or disconnect close the descriptor, restore terminal settings
  where possible and treat the outcome as uncertain. Never auto-replay.
  Check active sessions and processes independently on the graphical
  console. Resolve any remaining login before revalidation and fresh
  authentication. Stop for review on ambiguity.
- For export, the host chooses fixed sources and destinations. In a fresh
  private guest directory create the disposable regular file exclusively,
  verify path and descriptor identity and reject links. The qualified
  procedure **unlinks only that disposable fixture** and removes its empty
  directory while the descriptor remains open. Compare two bounded reads
  with the intended contents. Derive count, SHA-256 and Base64 from the
  same bytes. Future exports must preserve persistent diagnostics and
  evidence or operate on explicitly disposable copies.
- Require the exact C1 envelope and completion, fresh transfer ID, canonical
  Base64, matching count and digest and at most 4,096 decoded bytes.
  Reject existing destinations or substitutions. Verify expected bytes
  before exclusive publication in a fresh private directory, then verify
  final contents and permissions. Never use guest-selected host paths.
- Confirm logout, terminal restoration, released descriptor and isolation.
  Follow [console and shutdown](#console-and-shutdown) and check endpoint
  disappearance independently. Preserve failures and verify fresh manifests.
  Keep [management boundaries](native-storage-acceptance.md#management-and-transfer)
  in force.

## DVD-only diagnostic reconstruction

**e.2a.4b passed.** See the [diagnostic results](lab-qualification.md#dvd-only-diagnostics).
Do not repeat the transaction on the provisioned guest. For an authorized
reconstruction, use Stage D and the checks below.

If complete evidence exceeds the qualified export limit, retain it temporarily
in the guest. Record its guest location, byte count and guest-reported SHA-256.
Label it **guest-retained** until independently exported and verified on the
host. A host manifest can cover the metadata record alone.
The guest file remains outside its scope. Do not claim independent preservation.
Keep the original until verified export or explicit disposition.

Reverify the checkpoint index, prior manifests, ISO, stopped bundle,
disk identity, headroom and isolation. Boot the existing system disk
disconnected. Repeat identity checks and compare the saved inventory hash
and current installed versions before any change.

1. Inspect APT sources, pins, holds, architecture, available space and
   package database health. Reattach only the verified read-only DVD to
   the existing empty drive after boot. Check its label and source mapping.
   Require DVD-only resolution. Stop on missing registration, network
   sources in use, unexpected trust prompts or stale/unrelated candidates.
   Review any required media registration separately. No network update.
2. Identify missing tools by function and package. Check python3 and
   python3-venv, e2fsprogs, mount, util-linux, acl, libcap2-bin, procps,
   iproute2, coreutils, findutils, grep and sed. Check systemd, APT, sqv
   and debian-archive-keyring in place. Check namespace and capability
   tools explicitly. Do not assume package presence from the DVD.
3. Proposed preview: `apt-get -s --no-install-recommends install <missing-packages>`
   with an explicit reviewed list under the intended administration context.
   Skip installation if nothing is missing. Capture the full simulation,
   versions, origins, dependencies, projected disk cost and status.
   Cross-check every candidate against the authenticated DVD indexes
   (arm64 or applicable all). A simulation alone cannot prove fetchability.
4. **Stop for review on any failed or uncertain gate.** Require exactly
   the approved missing diagnostic targets and necessary dependencies,
   all version constraints satisfied and every payload present on the
   authenticated DVD with matching size and hash. No external acquisition,
   removals, upgrades, downgrades, held changes, unrelated or unnecessary
   recommended packages, guest agents, SSH server, desktop or unexpected
   network-facing services. Reject unexpected media registration, trust,
   privilege, security or transaction changes. Require additional installed
   storage at most 500 MiB, sufficient guest space, normal host pressure,
   lab budget and reserve intact and no collector impact. Defer attr,
   strace, quota, system pip, application packages and build tools.
5. Repeat the simulation immediately before execution. Require an unchanged
   plan and recheck all gates. Install only that list using the same DVD-only
   sources and `--no-install-recommends`. Stop on live prompt differences.
   No autoremove or blanket upgrades. Reconcile pre/post inventories and
   actual storage delta. Require clean `dpkg --audit` and `apt-get check`,
   working tools, healthy services and repeated agent and isolation checks.
6. As an unprivileged user create a disposable venv in a unique new private
   directory with `python3 -m venv`. Verify offline pip bootstrap from the
   local Debian wheel seeds using the venv interpreter's `-m pip --version`.
   Confirm pip belongs to that environment, `include-system-site-packages`
   is false in `pyvenv.cfg` and system package directories are absent from
   the default interpreter search path. No external Python packages.
   Remove only the verified environment created for this check. Eject
   and rehash media, shut down and preserve evidence. No scratch disks
   or native experiments.

## Later inputs

- **e.2a.3c passed.** Reuse the [verified private wheelhouse](lab-qualification.md#supplementary-wheels)
  and hash-pinned requirements. Verify the manifests and target tags before
  reuse. Any new acquisition requires separate approval. For Debian gaps
  verify archive keys independently of CD signing, fresh signed Release
  metadata, index hashes and exact package hashes. Stop on drift or expiry.
- **e.2a.4c passed.** Preserve the [guest environment](lab-qualification.md#offline-application-verification).
  For subsequent application input ISOs require Rock Ridge to preserve exact
  filenames. Before attachment verify the entire image on the host against
  the approved allowlist and manifests, including paths, types and bytes.
  Check the raw image digest in the guest, mount read-only and verify every
  payload entry before use. For reconstruction use a fresh isolated venv,
  local inputs only and the complete transitive lock with
  `python -I -m pip --isolated --no-cache-dir --disable-pip-version-check install`
  and `--no-index --find-links <local-wheelhouse> --only-binary=:all: --require-hashes -r <local-lock>`.
  Verify imports and pip consistency before and after primary regression.
  Keep analysis separate on Solstice. No real capture transport or Debian
  cryptography substitution. Unmount, detach and rehash the media.
- **e.2a.5 passed** with the [local firmware limitation](lab-qualification.md#local-cold-recovery).
  The original now has two scratch disks. Never repeat creation or formatting
  on an existing disk. Keep [packaging builds](debian-packaging.md) separate.

## Local recovery

For a separately authorized disposable environment use the private
`records/kepler-5-01/recovery.txt` and the [evidence index](lab-qualification.md#private-evidence).
The qualified source is the stopped `cold-kepler-5-01/bundle/`. Never
register, boot or write to it. Never restore over Kepler.

1. Reassess any UTM or firmware change first. On the tested Solstice
   installation verify UTM 5.0.9 build 132 and compare packaged firmware
   with the preserved copy. Cached firmware byte equivalence remains
   unverified. Confirm all guests stopped, no launcher or active endpoint,
   exclusive access, normal pressure, no unexpected swap or concurrent
   workload. Include full disk growth, overhead and temporary copies in
   the 128 GiB budget and leave 200 GiB free.
2. Verify the recorded SHA-256 of `cold-kepler-5-01/inventory.json` and
   each listed payload, the phase source manifest and original Kepler
   inventory. Use the private `tools/kepler-serial/storage-5-01/` procedure
   in a fresh working area. The accepted scripts and profiles retain
   trial-specific names, UUIDs and one-time output paths. Preserve them.
   Before reuse review fresh identifiers, unused destinations and pinned
   inputs independently. Never overwrite a profile or learn a new digest
   from a failed check.
3. Follow the `cold.py` recovery branch to copy the complete bundle into
   an unused private `machines/` location. Verify byte equality before
   changing only `Information.Name` and `Information.UUID` to the approved
   clone name and fresh UUID. Keep `Data/efi_vars.fd` and all three disk
   images. Check distinct file identities across all copies, QCOW2 v3
   headers, sizes and absence of links, external data and backing files.
4. Open only the new `.utm` in UTM to register it in place. While stopped,
   verify its unique registration, canonical bundle, two-field configuration
   change, isolation, empty removable drive and every disk reference and
   digest. Establish the exact profile once using the reviewed `establish.py`
   procedure. Check the profile digest independently before connecting.
5. Start only the clone by UUID with `utmctl start`. Recheck launcher
   ownership, start identity, HVF, firmware paths, drive arguments and
   exclusive PTY association. Use the pinned foreground Stage D recovery
   workflow. Confirm guest isolation and correlate serials, topology and
   [filesystem identities](lab-qualification.md#scratch-filesystems) before
   mounting. Verify all three original marker hashes, source manifest,
   isolated runtime, native imports and package inventory. Use recovery
   mode only. Creation and marker replacement were separate trial steps.
6. Sync, unmount both scratch filesystems, verify bounded exports and
   log out. Request `utmctl stop UUID --request`, confirm stopped state,
   launcher exit and endpoint release. Rehash Kepler and the baseline.
   Keep a failed or ambiguous copy for review. For authorized disposal
   verify identity, exclusive private paths, independence and stopped state
   again before removing only that clone. Confirm removal, quit UTM normally
   and repeat integrity and resource checks. Stop on any discrepancy.

## Proposed backup policy

Preserve records, manifests, authentication provenance and reconstruction
instructions. Evaluate separate backup coverage for the qualified cold copy.
Treat public media as reacquirable subject to fresh authentication and
availability. Consider excluding disposable clones and temporary transfers.
Off-host restore and Parallax coverage remain unverified. No backup settings changed.
