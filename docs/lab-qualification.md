# ARM64 laboratory qualification through e.2a.4a

**Interim checkpoint, 19 December 2026 UTC.** Kepler is stopped and UTM
has quit. The disconnected base installation is complete with the exceptions
below. The base installation used the graphical console. The proposed
[serial qualification](lab-setup.md#serial-management) is NOT_RUN and
requires separate authorization before e.2a.4b.
The [native storage cases](native-storage-acceptance.md) remain NOT_RUN.

Source revision `013fd7b87e6a9cc12a1fe8d747963a34e689c71a` had a clean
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

The 53-entry final Kepler manifest and preceding evidence were verified
privately. The separate checkpoint index links host records to operator
observations. These checksums exclude the mutable VM disk. No recovery
baseline, scratch disks, diagnostic provisioning, application environment,
native execution, target or service qualification, package lifecycle
acceptance or production authority follows from this result.
