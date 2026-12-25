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

There was no target isolation or reboot. The current boot still had
`graphical.target` active. During the separately authorized SD recovery
exercise, verify the default and actual boot target, inactive LightDM,
absence of a desktop login, local console, fresh SSH access, time and
system health with the SSD absent.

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

The bridge reported transfer limits of `0xffff` logical blocks, accounting
for the 33,553,920-byte optimal I/O size. This describes the transport, not
NAND geometry. The unusually large read-ahead value may be related, but the
relationship is unverified. The bridge advertises UNMAP while reporting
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
- Defer destructive work until independent SD backup and recovery pass.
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
remain unverified. The monitor service remains disabled, and no NUT command
authorization or automatic shutdown policy was added.

See [wired NUT integration](deployment.md#wired-management-and-nut-integration)
and the [UPS acceptance checklist](deployment-validation.md#ups-acceptance)
for the updated listener scope, transfer observations and remaining checks.

## Private evidence

The private lab index `checksums/lagrange-hardware-01.sha256` covers
five verified manifests and 126 files across inventory, the connection
hold, identification, headless selection and SMART inspection. Keep the
scripts, raw reports, checksums and unique hardware identifiers private.
