# Lagrange hardware qualification

**December 19, 2026 Pacific time (December 20 UTC).** Nondestructive
preparation is complete. At the last observation Lagrange was running
headless over SSH with the SSD attached and unmounted. The system SD card
remained the only mounted physical storage. All Lagrange [native acceptance
cases](native-storage-acceptance.md) remain NOT_RUN. No commissioning,
production startup or cutover is authorized by this record.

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

Automatic bridge detection failed for this adapter. Standard 12-byte SAT passthrough
(`smartctl -d sat,12`) returned matching drive identity and firmware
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

## Commissioning limits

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

## Private evidence

The private lab index `checksums/lagrange-hardware-01.sha256` covers
five verified manifests and 126 files across inventory, the connection
hold, identification, headless selection and SMART inspection. Keep the
scripts, raw reports, checksums and unique hardware identifiers private.
