# Reconstructing the disconnected ARM64 lab

Use the [qualification report](lab-qualification.md) for observed versions,
exceptions and results. These instructions require separate authorization.
For the existing stopped guest, skip reconstruction and
[resume at e.2a.4b](#resume-at-e2a4b). Never overwrite the existing bundle.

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
   arguments, serial integration, passthrough or automatic startup.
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

Require only loopback from `ip -br link` and `ip -br addr`, empty main tables
from `ip route` and `ip -6 route`, no QEMU or SPICE agents or SSH server
in `dpkg -l | grep -Ei 'qemu|spice|openssh'` and an inactive or missing
`systemctl is-active qemu-guest-agent` result. Repeat after reboot.
Preserve `dpkg -l | grep '^ii'` in a fresh guest file and record its count
and SHA-256. Do not overwrite the original inventory.

Use guest `sudo systemctl poweroff`, verify stopped twice and launcher exit,
then apply the application quit rule. Record host pressure and space again.
Keep private command results, timestamps, digests, exceptions and operator
observations separate from inferred conclusions. From the lab root, hash
each completed record with `shasum -a 256` into a new manifest and verify
with `shasum -a 256 -c`. Preserve preceding manifests unchanged.

## Resume at e.2a.4b

**Pending separate authorization.** First reverify the checkpoint index,
prior manifests, ISO, stopped bundle, disk identity, headroom and isolation.
Boot the existing system disk disconnected. Repeat console checks and compare
the saved inventory hash and current installed versions before any change.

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
4. **Stop for transaction review before installation.** Require only
   justified additions and necessary dependencies. Reject removals,
   upgrades, downgrades, held changes, broken dependencies, unrelated
   packages, external retrieval, trust overrides or reintroduced agents,
   SSH server or desktop. Defer attr, strace, quota, system pip, application
   packages and build tools. Report gaps without substituting packages.
5. Only after approval, repeat the preview, require an unchanged plan,
   install just that list from DVD with the same recommendation policy
   and review the live prompt. No autoremove or blanket upgrades.
   Verify tools, versions, package delta, service health, agent absence,
   routes and isolation. Eject and rehash media, shut down and preserve
   evidence. No scratch storage or native experiments in this step.

## Later inputs

- **e.2a.3c** follows 4b. Review any gaps using Debian archive keys
  independently of CD signing, fresh signed Release metadata, index
  hashes and exact package hashes. Stop on version drift or expired
  metadata. Recheck guest tags and PyPI metadata before acquiring
  cryptography 51.0.1 (cp311-abi3 manylinux 2.34 AArch64), cffi 2.1.1
  (cp313-cp313 manylinux2014 AArch64) and pycparser 3.12 (py3-none-any).
  Check reviewed SHA-256 pins, embedded metadata and provenance. Index
  hashes alone do not authenticate a publisher signature.
- **e.2a.4c** would use reviewed read-only input media and a clean venv
  with binary-only, no-index, hash-required installation. Verify imports,
  pip consistency and isolated regressions. Keep analysis separate on
  Solstice. No real capture transport or Debian cryptography substitution.
- **e.2a.5** adds two independent disposable 4 GiB disks and the
  [platform and three-disk recovery checks](native-storage-acceptance.md#virtualization-selection).
  Independent cold recovery and marker restoration remain unqualified.
  Keep [packaging builds](debian-packaging.md) separate.

## Proposed backup policy

Preserve records, manifests, authentication provenance and reconstruction
instructions. Select stopped qualified baselines for backup when available.
Treat public media as reacquirable subject to fresh authentication and
availability. Consider excluding disposable clones and temporary transfers.
Backup coverage and restore integrity are unverified. No backup settings changed.
