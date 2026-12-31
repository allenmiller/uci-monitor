# Lagrange hardware qualification

**December 19, 2026 Pacific time (December 20 UTC).** Nondestructive
preparation is complete. At the last observation Lagrange was running
headless over SSH with the SSD attached and unmounted. The system SD card
remained the only mounted physical storage. All Lagrange [native acceptance
cases](native-storage-acceptance.md) remain NOT_RUN. No commissioning,
production startup or cutover was authorized by that checkpoint.

**December 24, 2026 Pacific time.** The operator reported a clean shutdown,
relocation near the UPS and successful SSH access after startup. Direct
wired Ethernet to the UCG-Ultra was retained. The Pi now draws power from
a battery-backed outlet and the USB-powered SSD remains on USB 3.0. The UPS
data cable uses USB 2.0. These observations leave all physical-target native
cases open.

## Protected system storage

The [December 17 inventory](deployment.md#initial-lagrange-inventory)
and the preconnection checks agree on a Raspberry Pi 4 Model B Rev 1.5
with 4 GB RAM, four cores, Debian 13.8 ARM64, kernel
`6.18.65+rpt-rpi-v8`, systemd 257.13 and Python 3.13.5. NTP reported
synchronization. RTC installation and holdover qualification remain open.

Before USB connection the approximately 32 GB SD card was the only
physical disk. Three inventories agreed on 28 block nodes. The card
identity, kernel root selection, partition IDs, filesystem UUIDs, mount
sources and parent devices corroborated the following protection boundary.

| Protected object | Observed use |
|---|---|
| Entire SD card and partition table | Boot medium and parent of both system partitions |
| First partition, 512 MiB FAT | Firmware mounted at `/boot/firmware` |
| Second partition, 29.3 GiB ext4 | Root including `/boot`, about 20 GiB available |
| Active zram swap, about 2 GiB | Writeback through a loop device backed by `/var/swap` on root |

Exclude this entire chain and all aliases from SSD operations. Recheck
ancestry and live use before any later operation. Device names can change.

## Headless operation and rollback

The default PCManFM profile disabled startup mounting, removable mounting
and autorun. The active Wayland desktop still ran a deleted executable
whose digest differed from the installed binary. Its effective preferences
were uncertain, so connection paused. After the operator saved work and
independent SSH access passed, stopping LightDM closed the session.
Five GVFS volume monitors remained active until stopped separately.
Checks found no remaining desktop automounter, removable mount rule or
storage automount unit. UDisks and GVFS infrastructure remained installed.
No automatic SSD mount occurred. Recheck these conditions if a desktop
session returns.

After SSD identification, the only persistent desktop change was
`sudo systemctl set-default multi-user.target`. LightDM remains enabled
but stopped. Desktop packages and local tty1 recovery remain available.
The multi-user dependency tree includes SSH, NetworkManager, time
synchronization and the console. A fresh SSH login confirmed connectivity,
synchronized time and zero failed units. Available memory was 3,542 MiB
before and 3,535 MiB after the change, with 172 and 173 processes and no
swap use. Both samples followed desktop suspension.

At the December 19 checkpoint there had been no target isolation or reboot.
That boot still had `graphical.target` active. The later recovery boot
demonstrated SSH, synchronized time and system health with the SSD attached
and unmounted. The [December 27 exercise](#december-27-independent-recovery)
also demonstrated local console and SSH recovery without the SSD.
Explicit LightDM and boot-target observations remain outstanding.

**Rollback requires separate approval.** First establish safe SSD absence
or verify effective desktop automount exclusion. Restore the former default
with `sudo systemctl set-default graphical.target` and check
`systemctl get-default`. For an explicitly approved immediate return,
use `sudo systemctl start lightdm.service`. Verify graphical login,
mounts and SSH. Retain local console access throughout.

## SSD identification and power

The operator confirmed a Crucial BX500 240 GB (`CT240BX500SSD1`) on a
StarTech USB3S2SAT3CB direct SATA cable and a CanaKit DCAR-RSP-3A5C
supply rated 5.1 V, 3.5 A. Two settled inventories showed exactly one new
disk, 240,057,409,536 bytes, at 5 Gbps over USB 3 with UAS. The drive
serial, WWN, persistent aliases and USB path agreed. The bridge serial
looked generic and cannot identify the SSD independently.

Read-only `wipefs --no-act` and `blkid -p` found no recognized partition
table or filesystem signatures. No SSD partitions, mounts, swap use, holders
or dependency on the protected SD chain appeared. Absence of signatures
does not prove erasure or authorize writes.

Pi temperature rose from 31.6 °C before connection to 33.1 °C at the
settled sample. Throttling flags stayed at `0x0`. No USB resets, power
warnings or storage errors appeared during connection. These idle samples
leave sustained power margin and thermal behavior unqualified.

## SMART baseline

The simulated and actual transactions added only `smartmontools` 7.4-3
for ARM64 with no upgrades or removals. A temporary runtime mask prevented
smartd from starting during installation. After disabling the service and
removing the mask, checks found it inactive and disabled with no recorded
daemon execution. Package verification and dependency checks passed.
The drive database installer reported `NOT VERIFIED`. The installed database
matched the packaged copy byte for byte. Independent upstream database
signature verification remains unestablished.

On December 19, automatic bridge detection failed for this adapter. Standard
12-byte SAT passthrough (`smartctl -d sat,12`) returned matching drive identity and firmware
`M6CR056`. SMART was already enabled. All 30 attributes were retained
privately.

| Observation | Initial value |
|---|---|
| Drive health assessment | PASSED |
| SSD temperature | 26 °C, recorded range 19–26 °C |
| Normalized lifetime remaining | 100 |
| Power cycles, reported hours, host LBAs written | 1, 0, 0 |
| Unexpected power losses | **1, origin unknown**. Retain as the comparison baseline |
| Reallocated NAND blocks, program and erase failures | All zero |
| Reported uncorrectable errors, pending ECC and interface CRC errors | All zero |

The general capability byte indicated error logging, but ATA identification
and the SMART directory showed no conventional error log. Extended 48-bit
log access remains unqualified on SAT12. Historical error visibility is
limited. The self-test log was empty and no self-test was initiated.

## December 25 SSD characterization

The operator completed nondestructive characterization of the attached,
unmounted BX500 and StarTech adapter. The 240,057,409,536-byte drive
reported firmware `M6CR056`, 512-byte logical and physical sectors and a
6.0 Gb/s SATA link. The separate USB link negotiated 5000 Mbit/s with UAS.
The device appeared as `/dev/sda` with no detected partition or filesystem.
Identify the actual device again before any future operation.

With smartmontools 7.4-3, automatic bridge detection still failed. Explicit
SAT selection (`smartctl -x -d sat`) succeeded. SMART overall health passed
before and after the short and extended internal self-tests. Both completed
without error at 112 power-on hours with no first-error LBA. The unexpected
power-loss counter held at six, of unknown origin, and recorded host LBAs
written stayed at zero. These are comparisons with the earlier dated
baseline. SMART and the self-tests give limited evidence about media health
and future reliability. No storage errors, USB resets or undervoltage events
were apparent in the supplied diagnostic windows. Sustained-load behavior
remains untested.

The bridge reported transfer limits of `0xffff` logical blocks. At 512 bytes
each this matches the 33,553,920-byte optimal I/O size. The cause of that
value and its relationship to read-ahead are unverified. Neither establishes
NAND geometry. The bridge advertises UNMAP while reporting
logical-block provisioning management disabled. ATA reports native TRIM,
but Linux exposes zero discard limits. Actual UNMAP-to-TRIM translation
remains unverified. **TRIM qualification deferred.** Leave discard disabled,
with any future qualification restricted to authorized expendable data and
integrity checks.

MODE SENSE (6) confirmed write-back caching. MODE SENSE (10) for the caching
page and REPORT SUPPORTED OPERATION CODES queries returned transport errors.
The opcode queries shared the same reporting mechanism. **PASS — SYNCHRONIZE
CACHE (10) command acceptance.** The command completed successfully against
the unmounted SSD with no recorded host writes. ATA flush translation,
persistence of acknowledged writes and end-to-end power-loss durability
remain unverified.

Retain the SSD, adapter, UAS, write-back caching, default scheduler and
read-ahead, and the existing application `fsync` policy. Use explicit SAT
for SMART and leave discard disabled. The expected telemetry load favors
integrity and predictable failure behavior over tuning. Initial
characterization is complete. Filesystem commissioning, controlled storage
integrity and durability tests, and physical-target acceptance remain open.

## Commissioning limits

The December 24 inventory again identified the 240 GB BX500 at about
223.6 GiB through the StarTech adapter (`14b0:0206`), using `uas` at
5000 Mbit/s. Linux showed `/dev/sda`, a transient device name. The supplied
inventory showed no partitions, recognized filesystem or mounts. The
microSD still served boot and root. Hardware discovery for this connection
is complete. Partitioning, formatting, mounting and destructive testing
were outside this checkpoint. Current SMART access, discard support,
filesystem integrity, sustained I/O, flush behavior, durability and
production storage readiness remain separate from this inventory. The
December 19 SMART and discard observations remain the comparison
baseline.

- The SSD reports ATA TRIM and the [adapter specification](https://media.startech.com/cms/pdfs/usb3s2sat3cb_datasheet.pdf)
  lists TRIM. Linux reported full provisioning and zero discard granularity,
  maximum and hardware maximum. Treat discard as unavailable on this path.
  No discard, kernel override or maintenance change was attempted.
- The volatile write cache is enabled. ATA advertises FLUSH CACHE, FLUSH
  CACHE EXT and native FUA, while the Linux queue exposes write-back
  caching without FUA. [Linux flush handling](https://docs.kernel.org/block/writeback_cache_control.html)
  allows explicit flushes. End-to-end flush propagation and abrupt
  power-loss durability remain unverified.
- Destructive work still requires separate approval and the remaining target checks.
  Review production power-loss mitigation, including UPS coverage, and
  separately qualify sustained writes, temperature, power, endurance and
  recovery on disposable data. Track wear and unexpected power losses.
  Follow the [hardware checklist](deployment-validation.md#hardware-commissioning)
  and [target gates](native-storage-acceptance.md#target-commissioning).

## UPS USB and local NUT

The operator reported that Linux recognized the CyberPower CST1500SUC as
HID 1.10 over full-speed USB (12 Mbit/s). The device reported CPS as its
manufacturer, product `CST1500SUC`, revision 2.00 and USB ID `0764:0601`.
The device and NUT identification agree on the model even though the generic
USB database label names a different model. The supplied discovery output
showed no apparent USB errors or resets.

Initial local monitoring was commissioned on December 24 with Debian's
`nut-server` and `nut-client` packages, both `2.8.1-5+deb13u1`. The root USB
scanner selected `usbhid-ups`. The optional IPMI library warning was
unrelated to USB discovery. The profile matches by vendor and product ID
with `port = auto`, so transient USB bus and device numbers are unnecessary.

The scanner could see the UPS as root, but the unprivileged driver could
not open its HID device. The distribution's `62-nut-usbups.rules` already
assigned the matching device to group `nut` with mode `0664`. The UPS had
been attached before package installation and its existing node apparently
had yet to receive the policy. A rule reload and targeted USB change event
for `0764:0601` changed ownership from `root:root` to `root:nut` at the same
mode. The driver then started successfully under the packaged service.

On December 24, the driver and server were active and enabled. The server
listened on IPv4 loopback only and repeated local `upsc` queries succeeded. Monitoring-only
behavior depends on stopping and disabling `nut-monitor.service` and
leaving `MONITOR` unconfigured, alongside `MODE=standalone`. The UPS
reported utility online (`OL`), 100% charge and a firmware runtime estimate
of 6,925 seconds (1 h 55 min 25 s). The estimate does not demonstrate the
two-hour objective. The exposed load value was 4% and instantaneous real
power was unavailable. Its load basis and rounding are unknown. External
meters remain necessary for the [output measurement plan](deployment.md#preliminary-ups-commissioning-and-measurement-coverage).

At about 08:21 PST on December 25, Lagrange had been up for about 12 hours
18 minutes. The driver and server were active, neither reported a restart,
and no new problem messages were observed. Telemetry was available at the
overnight check. Individual poll continuity was not measured. The operator
disabled the audible alarm and confirmed the disabled state through NUT.
Persistence after a complete UPS power cycle and critical-alarm overrides
remain unverified. At this check the monitor service was disabled. No NUT
command authorization or automatic shutdown policy had been added.

See [wired NUT integration](deployment.md#wired-management-and-nut-integration)
and the [UPS acceptance checklist](deployment-validation.md#ups-acceptance)
for the updated listener scope, transfer observations and remaining checks.

## December 25 NUT cold boot

The operator reported that an early cold boot brought up the loopback
listener while the explicitly configured wired listener failed to bind.
Local NUT queries succeeded and network queries failed. The server had
started before its network was ready. The installed correction followed
the distribution unit's drop-in guidance.

`/etc/systemd/system/nut-server.service.d/network.conf`

```ini
[Unit]
Requires=network-online.target
After=network-online.target
```

NetworkManager wait-online was already enabled. The disabled
`nut-monitor.service` also started through `nut.target`'s `Wants=`
dependency and failed without a configured UPS power relationship. The
operator masked the monitor and cleared its failed state, preserving the
monitoring-only configuration and the packaged units.

On corrected cold boots from both cards, monotonic journal timestamps
showed wait-online completing before the server began. Both configured
listeners came up, local and Ethernet queries succeeded, and Home
Assistant telemetry resumed. NUT driver, server and target were active,
the monitor was masked and inactive, and there were zero failed units.
Wired address assignment and disabled Wi-Fi survived cold boots.
NTP synchronized after startup, following substantial initial wall-clock
discrepancies of unquantified magnitude. The RTC remains uninstalled.
Clock accuracy before synchronization and automatic UPS shutdown remain
unqualified.

## December 25 boot-media recovery

The following procedure records the operator-demonstrated recovery path and
its checks. It applies to this boot-media layout and has no operational
authorization. The device identities must be established separately for
each operation. Preserve the original card and both full-size masters.

1. **Acquire the offline source.** Cleanly shut down and read the original
   microSD as a complete raw image. Confirm hardware write protection for
   the refreshed full-size baseline, R2, which includes the NUT corrections.
   Verify full image length and checksum against an independent complete
   source read. Retain the master and its manifest read-only, and use only
   a verified working copy for resizing.
2. **Qualify the spare.** Verify usable capacity with F3 on expendable
   media, write the verification files, physically reconnect the card and
   read them back. The nominal 16 GB spare passed with zero lost, corrupted,
   changed or overwritten sectors and a clean offline ext4 check. A
   transient reader reconnection issue cleared before this verification.
   These checks establish tested capacity and persistent reads, with
   endurance unqualified.
3. **Derive the smaller image offline.** Import the working copy into the
   maintenance guest as a separate virtual disk. With its partitions
   unmounted, verify FAT32 and ext4 integrity and determine the minimum
   ext4 size. Shrink the ext4 filesystem first to 3,534,848 4 KiB blocks.
   Then shorten its partition, preserving its start and leaving an 8 MiB
   filesystem-to-partition margin. The 512-byte-sector layout has a boot
   partition at sector 16,384 for 1,048,576 sectors and a root partition
   at 1,064,960 for 28,295,168 sectors. Preserve the MBR identifier,
   filesystem UUIDs and partition UUIDs. Repeat offline integrity checks
   after the filesystem resize and partition change. Export exactly the
   first 14 GiB (15,032,385,536 bytes) from the working disk, verify its
   checksum against an independent read of that region and inspect the
   final geometry. This leaves about 580 MiB unused at the tail of the
   physical spare.
4. **Write and verify the spare.** Identify the spare by capacity, geometry
   and reader, exclude the active root/boot device and the SSD, and
   confirm the target is unmounted. Write the derived image and flush.
   Physically reconnect and independently hash exactly the image-length
   region before boot. Keep filesystems unmounted during verification.
   Separate direct whole-image verification from any filesystem inspection.
5. **Reconcile any discrepancy before boot.** In this run the root
   partition and MBR/alignment region matched. Differences in the first
   520 MiB were confined to FAT metadata and housekeeping evidence
   consistent with macOS automount. The tested volume-specific automount
   exclusion was ineffective. Read-only inspection succeeded through
   `diskutil mount readOnly`. The operator extracted and independently
   verified the exact 520 MiB prefix from the derived image, then restored
   only that region on the positively identified spare through an
   unmounted Linux reader path. The write was flushed. After physical
   reconnection, the complete 14 GiB readback matched the derived image.
   The original card and SSD were excluded from the write.
6. **Boot and restore.** With the original card removed, cold boot the
   spare. Verify boot and root identities and mounts, available root
   space, unchanged partition extent, unmounted SSD, wired SSH,
   disabled Wi-Fi, NTP, both NUT listeners, masked monitor and restored
   Home Assistant telemetry. Check failed units, throttling and
   temperature. The operator reported all 12 recovery checks passed, about
   5.2 GiB free at root and no automatic partition expansion.
   Normal boot writes change the card's pre-boot digest. Cleanly shut down,
   reinstall the original card, boot and repeat the identity, connectivity,
   service and time checks.

At about 20:39 PST on December 25, the operator confirmed the original
32 GB card and partitions were restored, boot and root mounted, the SSD
unmounted, both NUT queries reporting `OL`, Home Assistant telemetry
restored, Wi-Fi disabled, zero failed units, throttling flags `0x0`, and
NTP synchronized. This qualifies boot-media recovery of the tested
configuration with the SSD attached. The image inventory
and checksums are private. The working image inventory was on one host.

## December 27 independent recovery

**PASS with qualifications.** On December 27, 2026 the operator booted
the qualified spare offline with the SSD disconnected. Local console
access and administration succeeded. After Ethernet was connected,
independent SSH, remote administration and automatic NTP synchronization
passed with the SSD still absent. The operator restored the original card
and normal connections. The SSD was again unpartitioned and unmounted.
The earlier image verification applies only to the pre-boot readback.

After image creation the operator reported successful local and off-site
backup jobs on December 27. Coverage of the three images and checksum
manifests is expected. Neither inclusion in either backup nor recovery
from either has been independently verified. Before reliance, reconcile
each backup inventory and verify retrieved bytes against the original
manifests under separate authorization. The physical spare boot remains
independent evidence.

Authenticated console login and password-based administration remain
unverified. Recheck authenticated local recovery after security hardening.
Both cards showed stale time before synchronization. Retain these
observations for RTC qualification. Local UPS monitoring resumed, but
dashboard freshness was not independently verified. The existing
[metering limits](deployment.md#preliminary-ups-commissioning-and-measurement-coverage)
still apply.

This satisfies the pre-commissioning recovery checks only. It grants no
destructive authorization and closes no native case. The [target gates](native-storage-acceptance.md#target-commissioning),
including post-provisioning absence checks, remain in force. No destructive
storage work, security changes, firmware upgrades, collector changes or
production service installations took place.

## December 27 inventory and SSD closeout

**H1/H2 observations complete with qualifications.** The operator supplied
the December 27, 2026 observations at approximately 14:17–14:24 PST.
Codex reviewed the records offline. Formal native target dispositions
remain unchanged.

- **H1.** The original microSD was active with matching boot and root
  identities, writable root, about 20 GiB available and only zram listed as
  active swap. Include its backing chain in future exclusion checks. The
  Debian ARM64 and kernel baseline matched. NTP was synchronized, RTC
  absent, no units failed, throttling flags were clear and local UPS
  monitoring reported online with full charge.
- **H2.1.** Independent aliases agreed on the expected SSD. No partitions,
  mounts, holders or recognized disk or filesystem signatures appeared.
  Signature probes cannot rule out old data. Require a fresh physical
  identity and ancestry check and explicit clearance to destroy contents.
- **H2.2. SMART PASS with qualifications.** Since December 25 both power
  cycles and unexpected power losses rose from 6 to 12. Ordinary USB power
  removal could explain the correlation. It establishes neither cause,
  corruption nor failed Linux shutdown. Remaining lifetime was 100% and
  monitored media and link error counters were zero. Prior successful
  self-tests stand. Compare counters around each H4/H5 transition.
- **H2.3.** UAS and link speeds held. The supplied filtered current-boot
  journal showed clean attachment without resets, I/O errors or undervoltage.
  Retain transport, write-back cache, scheduler and read-ahead. Leave
  discard disabled. The observation window cannot establish durability.

Both UPS output branches are now metered. See the [measurement boundary
and remaining limitations](deployment.md#preliminary-ups-commissioning-and-measurement-coverage).
Independent review found no blocking defect in the H3 procedure. The
operator approved the [filesystem design](deployment.md#telemetry-storage).
The [H3 admission review](native-storage-acceptance.md#december-27-h3-admission-review)
keeps destructive work on hold. Confirm usable local administration and
installed tool compatibility before either write. Durability through
actual power removal remains unverified and separately gated.

## Private evidence

The private lab index `checksums/lagrange-hardware-01.sha256` covers
five verified manifests and 126 files across inventory, the connection
hold, identification, headless selection and SMART inspection. Keep the
scripts, raw reports, checksums and unique hardware identifiers private.

## December 30 commissioning

Operator-reported results, December 30, 2026.

- **RTC PASS for ten minutes.** The installed Adafruit DS3231 retained
  time through ten minutes without external power with NTP disabled.
  System time matched Solstice at the displayed one-second resolution.
  Long-term drift, battery health and bounded startup error remain open.
- **Cooling.** The fan moved to 3.3 V on physical pins 17 and 20. Ten
  readings peaked at 44.3 °C with no throttling flags. Sustained load
  and thermal margin remain unqualified.
- **Boot migration accepted with qualifications.** The SanDisk High
  Endurance 64 GB microSD matched the original root partition and pre-boot
  region byte for byte at comparison. The whole-disk checksum differed
  only in FAT32, consistent with macOS mounting. The cause is unproven.
  The original card is labelled and preserved. Expanded root has 48 GiB
  available. Endurance and independent qualification of the second card
  remain open.
- **UPS transfer and approximately 16 minutes of operation passed.**
  Charge fell from 100% to 87%. All 1,153 pings returned. Streaming and
  network operation continued without observed interruption. Cabling was
  reorganized and infrastructure restarted successfully. Full endurance
  and automatic low-battery shutdown remain unverified.

The separate gateway compatibility trial is recorded in
[project status](project-status.md#december-30-commissioning-results).
All ten native cases remain NOT_RUN. SSD H3 destructive testing stays
on HOLD. Permanent unattended operation remains unaccepted.
