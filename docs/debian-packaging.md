# Debian packaging and release engineering

**Phase 13.2.7 direction approved in principle. Architecture, dependency
compatibility and lifecycle decisions remain pending.**
Conventional Debian application packaging with Debian-managed Python
dependencies is preferred subject to compatibility and lifecycle acceptance.
The quilt format, private modules, immutable artifacts, signed distribution
and reproducibility objectives are approved in principle. The approved [versioned release
layout](deployment.md#boundaries-and-layout), manual procedure, dependency
pins and blocked service drafts remain in force. No package, installer,
repository, workflow or activation change is approved here.

## Decision gates

1. **13.2.7 design and build.** After a clean ARM64 compatibility trial,
   decide installation paths, Python ownership, architecture scope, release
   identity, signing and lifecycle controls. Review launcher paths and the
   maintenance contract with service design. Require reproducible artifacts
   and inspected maintainer scripts before installation testing.
2. **13.4 package acceptance.** Exercise the lifecycle matrix below on
   disposable clones, then repeat target-specific cases on isolated test
   media. Accept the exact candidate artifact, dependency set and rollback
   before provisioning. Run [e.4](native-storage-acceptance.md#actual-service-contexts)
   against the selected installed paths and final unit restrictions. A source
   checkout or an earlier unit cannot qualify a changed release layout.
3. **13.5 installation.** Under separate authorization verify the signed
   candidate, preview the transaction, confirm rollback media and install
   locally while inhibited. Provision independently, recheck installed files,
   imports, contexts and storage. Keep the exclusive collection cutover in
   13.6. Installation never grants permission to start.

Storage mechanism tests and SSD commissioning need not wait for packaging.
Reuse a clean offline clone of the e.2 ARM64 Debian 13 VM for local builds
with a clean sbuild environment. Keep build inputs separate from privileged
mount fixtures and test installation on another restored clone without build
dependencies. Do not build on the production collector.

### Preliminary effort

| Activity | Hands-on hours | Unattended hours |
| --- | ---: | ---: |
| 13.2.7 architecture, release and maintenance review | 2–3 | 0 |
| Debian Python compatibility trial | 2–4 | 0.5–1 |
| Package implementation and script inspection | 4–8 | 0.5–1 |
| Independent reproducibility builds and artifact verification | 2–4 | 1–2 |
| 13.4 package lifecycle and dependency transaction acceptance | 4–8 | 2–4 |

Budget separately for VM bootstrap, defect correction, signing infrastructure,
future automation and native service acceptance. Reuse the [selected lab platform](native-storage-acceptance.md#virtualization-selection)
by default. Consider Lima VZ templates only if a documented build automation
need justifies changing tools. Fork the clean disconnected ARM64 baseline into compatibility, independent build and minimal installation
clones. Restore the installation snapshot between lifecycle variants. Keep
native fault fixtures out of build inputs. RTC delivery gates neither packaging
design nor storage acceptance.

## Runtime and layout choices

Propose `/usr/bin/python3` with installed command wrappers under `/usr/bin`,
private modules under `/usr/share/uci-monitor` for pure Python, vendor
units under `/usr/lib/systemd/system` after separate approval and fictional
examples under `/usr/share/doc/uci-monitor/examples`. Test imports
outside the source tree with an empty user environment. Keep the existing
absolute configuration, policy, SSH, credential and state paths. No user-site
packages, working-directory imports or system pip installation.

This would replace the root-managed /opt release selector and per-release
virtual environment. dpkg normally replaces files in place. It does not
provide atomic selection of an entire Python release or retain the prior
dependency graph. Require quiescence, a verified prior artifact set and
interrupted-upgrade recovery. Review changes to both ExecStart commands,
launcher, sandbox assumptions, manual runbooks and rollback together.
Never leave two independently startable installations. The operator accepts
controlled maintenance downtime. Atomic side-by-side switching is optional.
Keep /opt until the formal architecture decision and lifecycle review.

### Dependencies and compatibility

- The [decoder](../uci_monitor/decoder.py) uses a 16-byte key, 16-byte
  nonce, 40-byte authenticated header and appended authentication tag with
  AESGCM.decrypt. The CLIs catch InvalidTag. Tests also use AESGCM.encrypt.
  The [Trixie package listing](https://packages.debian.org/trixie/python3-cryptography)
  reviewed lists 43.0.0-3+deb13u1 for arm64. The [43.0.0 API](https://cryptography.io/en/43.0.0/hazmat/primitives/aead/)
  covers these operations. No inspected call requires exactly 51.0.1.
  Keep [the pin](../requirements.txt) for the existing environment. API
  availability alone establishes neither runtime compatibility nor security
  support. Recheck the target candidate, Debian security coverage, backend
  and update policy before approving a separate Debian dependency range.
- Compare fixed synthetic vectors and malformed frames across both
  environments, including altered tag, header, nonce and wrong key. Require
  identical decoded results and rejection behavior. Run all 1,158 primary
  tests at this checkpoint and isolated installed CLI checks with synthetic
  keys, archives and local transport substitutes. Verify Python 3.13 and
  the installed interpreter and crypto backend actually used. Do not rely
  solely on round trips using the same library.
- Prefer Debian-managed python3, python3-cryptography, openssh-client and
  tshark. Review transitive dependencies and debconf behavior, especially
  dumpcap privileges. No capture group or local capture privilege is needed.
  Remote tcpdump remains external. The compressor needs no separate crypto
  environment. Keep [analysis dependencies](../requirements-analysis.txt)
  on Solstice, with the 100 warning-as-error analysis tests as a separate
  source gate. No pandas, NumPy or Matplotlib dependency on the collector.
- An isolated packaged environment could preserve a required upstream
  version if Debian compatibility fails. It adds architecture-specific
  wheels, backend and license inventory, path and ABI coupling, security
  rebuilds and separate patch ownership. Require offline, hash-verified,
  reproducible build inputs for the exact install prefix. Never copy a
  workstation venv, resolve packages during installation or silently fall
  back to bundled libraries. Prefer explicit review of any incompatibility.

## Source, build and distribution

- Propose one uci-monitor source package, upstream release tarball plus
  Debian revision using 3.0 (quilt). Debian-native distribution need not
  mean 3.0 (native) source format. Use debhelper compat 13, dh-python with
  dh-sequence-python3, pybuild, python3-all and a reviewed build backend.
  The current scripts need install metadata or explicit private-module
  installation rules. For PEP 517 consider the [pybuild plugin](https://packages.debian.org/trixie/pybuild-plugin-pyproject).
  Check generated Python dependencies and explicitly declare runtime tools.
  Follow [Debian Python Policy](https://www.debian.org/doc/packaging-manuals/python-policy/).
- Prefer one initial `Architecture: arm64` application binary if restricting
  normal installation to the supported AArch64 acquisition ABI is desired.
  This narrows distribution and requires an ARM64 build even for pure Python.
  It cannot prove kernel or service compatibility. `Architecture: all` is
  natural for portable Python with Debian-provided native extensions, but
  admits unsupported hosts and needs separate deployment enforcement.
  Review this tradeoff and Debian policy before selecting the field.
  Keep one package either way. No core split or analysis package is planned.
- Assign immutable release tags and monotonically increasing Debian
  versions, for example 0.1.0~rc1-1, 0.1.0-1 and packaging correction
  0.1.0-2. Check ordering with dpkg. Never replace published bytes under
  one version. Record revision, changelog, SOURCE_DATE_EPOCH, build image,
  package snapshot, compiler/interpreter versions and build dependencies.
  Build twice offline in clean different paths with controlled timestamps
  and locale. Compare .deb digests and investigate differences before
  promotion. Retain .dsc, source archives, .buildinfo, .changes, test logs,
  checksums and signatures privately until reviewed for publication.
- Export an allowlisted source tree from the exact revision. Audit source,
  installed defaults, examples, generated metadata and logs for embedded
  site values before sharing. Exclude .git, patches, local configuration,
  keys and data. Block publication if existing defaults expose site details.
- Initially transfer a verified .deb and signed checksum manifest offline
  or via approved GitHub Releases. Verify against an independently pinned
  signer before local APT installation. A bare file or adjacent unsigned
  hash does not authenticate origin. Include the exact offline dependency
  closure or verify an approved Debian snapshot is available beforehand.
- Later consider GitHub Actions on disposable native ARM64 runners with
  pinned actions, read-only build permissions, independent reproducibility
  comparison and protected tag-based promotion. Isolate signing from build
  jobs and untrusted contributions. No operational credentials or home
  network runner. Eventually use a signed APT archive with authenticated
  InRelease metadata, scoped Signed-By keyring, rotation, expiry, retained
  versions and tested rollback. Distribution must not enable unattended
  application upgrades. Offline recovery cannot depend on GitHub or APT
  reachability.

## Dependency maintenance

Treat updates to Python, cryptography, OpenSSL, libc, systemd, OpenSSH,
tshark and transitive libraries as potential runtime changes even when
uci-monitor itself is unchanged. Retain Debian security updates. Review
unattended-upgrades scope, pending reboot policy, service triggers and
needrestart or equivalent behavior in the target image. Application helper
flags cannot control these independent restart paths.

- Test dependency-only security upgrades and mixed transactions in a clone
  with enabled, inhibited and previously running test services. Inspect
  proposed actions, loaded versus installed versions, maintainer scripts,
  restart recommendations and actual service logs through reboot.
- Evaluate a narrow report-only restart exception for these services plus
  explicit operator-owned maintenance. Keep unrelated security updates
  enabled. If an update could replace in-use code or restart a role, arrange
  prompt controlled downtime before applying that transaction. Escalate
  urgent fixes with a named owner and deadline. Do not leave vulnerable
  processes running indefinitely. Unproven restart control blocks release.
- After updates verify dependency consistency, imports, fixed crypto vectors,
  CLI smoke tests with synthetic resources and relevant native ABI, sandbox
  and storage repeats on isolated fixtures. Recheck installed versions and
  readiness before explicit reactivation. Confirm expected process versions
  and archive freshness after authorized restart. On incompatibility keep
  inhibition, preserve evidence and review a compatible fix or safe rollback.

## Lifecycle safety and acceptance

Prefer shipping no active units until separately reviewed. For later units
inspect [dh_installsystemd](https://manpages.debian.org/trixie/debhelper/dh_installsystemd.1.en.html)
output for the exact toolchain. Default behavior can enable and start units
and restart running services after upgrade. Require both --no-enable and
--no-start. Evaluate --no-stop-on-upgrade to suppress helper stop/restart
only with a separately enforced quiescence gate. --no-restart-after-upgrade
can instead stop before unpack and start afterward. Never rely on that flag
or helper defaults for inhibition. Inspect generated preinst, prerm, postinst,
postrm, triggers, templates and preset handling for every release. Check
existing enablement, removal stops, purge disablement, daemon reload,
dependency restart tools and reboot behavior independently.

Require a persistent fail-closed administrative gate across reboot, including
fresh install, interrupted transactions and reinstall. No implicit clear on
upgrade, time expiry or package configuration. Before any replacement require
explicit maintenance, graceful stop of both roles, no outstanding writers
and confirmed rollback compatibility. Refuse unsafe active transitions before
file replacement. Review how to enforce this even for direct dpkg use and
failure recovery. Until demonstrated, package deployment is blocked.

| Transaction | Required behavior and test oracle |
| --- | --- |
| Install and reinstall | Start with no disk and no account, then with pre-existing protected state. Install inert code only. No automatic account adoption, enable, start, restart, SSH, key generation, archive creation or provisioning. Reconfiguration must be idempotent. |
| Upgrade | Test active refusal, stopped enabled and disabled states, masked units and interrupted unpack/configure. Preserve intent and local overrides. Recover to a complete inhibited version and revalidate before explicit restart. |
| Downgrade | Verify previous signed artifact, compatible dependencies, policy, archive format and private configuration backup first. Explicitly select prior version under maintenance. Refuse incompatible rollback. Never revert telemetry or blindly downgrade shared security packages. |
| Remove | Require controlled shutdown. Remove package-owned code and units only. Preserve administrator configuration, credentials, service UID/GID, home, archives and mount configuration. |
| Purge | Permit removal only of disposable package metadata. Ship no valuable configuration as purgeable conffiles. Preserve the same external state and account, prevent UID reuse and require independent authorization for any future decommissioning. |

Keep all operational state outside package ownership. No maintainer script,
tmpfiles rule, StateDirectory directive or dependency hook may create an
operational archive on root, recursively change ownership, follow a substituted
link, initialize a missing volume, compress or delete telemetry. Provision the
protected underlying mountpoint independently. Test with absent, wrong,
read-only and correct volumes, including sentinel data under the mount.
Compare private before/after hashes, ownership, permissions, identities,
unit states and activation logs across success, abort, retry and reboot.
Require zero implicit activations, unchanged valuable state and no fallback
writes. Use no production data. Record results using the [acceptance record](native-storage-acceptance.md#evidence-and-limitations).
