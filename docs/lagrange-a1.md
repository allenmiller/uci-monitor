# Lagrange A1 target acceptance

**Proposed evidence procedure only. No target run authorized.** The
[platform row](native-storage-acceptance.md#matrix-conventions) is
`A1.platform`, T, U. H1 requires it before H3. Inventory and the
[collection preflight](lagrange-readiness.md) cannot close this row.
Keep the [H3 hold](native-storage-acceptance.md#december-27-h3-admission-review).

## Admission and isolation

1. Approve the e.2d disposition and the physical adapter for this scope.
   The [existing runner](native-runner.md#execution-contract) has **no T
   invocation**. Require a reviewed target command or equivalently reviewed
   procedure for the two restricted observations, one per role. Resolve
   the ordinary matching-mount and stable-control requirements explicitly
   with independently verified disposable fixtures before use. If that
   cannot be done safely before formatting, stop for plan review.
2. Pin application, tests, runner, adapter, package locks and manifests.
   Approve the target, boot, identities, namespaces, supervision, deadline,
   temporary storage, recovery and private export. Use the selected revision
   throughout. Verify complete allowlists and digests independently. Keep
   provisioning, dependency installation and fixture preparation separate.
3. Run synthetic work separately as an ordinary user, from the root of a
   clean validation copy. Restrict writes to approved disposable space
   outside the SSD and all real archives. Isolate home, caches and temp
   directories. Exclude credentials, configuration, device access and
   network. Require synthetic SSH and tshark substitutes with no route to
   live commands. Use clean interpreter paths and no warning overrides.
   The approved environment supplies `MANIFEST` for each host and `UAPI`
   for the verified exported target headers. Stop at any unexpected exit,
   origin, skip, missing evidence or drift.

## Platform and runtime evidence

Record build and package deltas against [H1](native-storage-acceptance.md#target-commissioning).
Verify the manifest before and after. Compare the observed file inventory
with the allowlist as well, since a checksum list cannot detect extra files.

```sh
sha256sum --check --strict "$MANIFEST"
cat /etc/debian_version
uname -srmv
dpkg --print-architecture
getconf GNU_LIBC_VERSION
getconf LONG_BIT
systemd --version
python3 -VV
cat .venv/pyvenv.cfg
.venv/bin/python -VV
.venv/bin/python -B -m pip check
.venv/bin/python -B -m pip list --format=freeze
.venv/bin/python -B - <<'PY'
from pathlib import Path
import platform, struct, sys, venv
import cryptography, cryptography.hazmat.bindings._rust as rust
import _cffi_backend, cffi, pycparser
from cryptography.hazmat.backends.openssl.backend import backend
from uci_monitor import decoder, deployment, linux_storage, storage_assessment

widths = tuple(map(struct.calcsize, "lPi"))
print(platform.uname(), platform.libc_ver(), sys.version, sys.byteorder, widths)
print(sys.executable, sys.prefix, sys.base_prefix, sys.path)
print(cryptography.__version__, backend.openssl_version_text())
for module in (cryptography, rust, _cffi_backend, cffi, pycparser,
               decoder, deployment, linux_storage, storage_assessment):
    print(module.__name__, module.__file__)
if (platform.system(), platform.machine(), sys.byteorder, widths) != (
        "Linux", "aarch64", "little", (8, 8, 4)):
    raise SystemExit("ABI mismatch")
if (sys.prefix == sys.base_prefix or Path(sys.prefix).resolve() != Path(".venv").resolve()
        or sys.version_info < (3, 11) or cryptography.__version__ != "51.0.1"):
    raise SystemExit("runtime mismatch")
PY
.venv/bin/python -B -m unittest -v tests.test_decoder
.venv/bin/python -B collect_inform.py --help
.venv/bin/python -B decode_inform.py --help
.venv/bin/python -B compress_archives.py --help
```

Confirm `.venv/pyvenv.cfg` excludes system packages. Reconcile versions and
import origins with the selected [application pin](../requirements.txt)
and approved ARM64 wheels, including Rust and CFFI. The [guest reference](lab-qualification.md#offline-application-verification)
used CPython 3.13.5, cffi 2.1.1 and pycparser 3.12. Distinguish the
cryptography backend from system OpenSSL. Repeat dependency, import,
decoder and help checks after regression. Check real OpenSSH and tshark
availability against the deployment PATH separately under [13.3](deployment-validation.md#133--inventory-and-isolated-installation).
Keep them outside synthetic execution.

## Header proof

Tie the exported arm64 UAPI and include trace to the exact running build.
For a reviewed AArch64 compiler and self-contained header export, check
the [contract constants](../native_acceptance/contract.py) without running
a compiled program. A separately reviewed offline comparison of matching
headers can supply this proof if the compiler is unavailable on target.
An unrelated distribution header set cannot.

```sh
cc --version
cc -dumpmachine
cc -std=c11 -fsyntax-only -nostdinc -isystem "$UAPI" -H -x c - <<'C'
#include <asm/unistd.h>
#include <linux/fcntl.h>
#include <linux/fs.h>
#if !defined(__aarch64__) || __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error unexpected target
#endif
_Static_assert(sizeof(long)==8 && sizeof(void *)==8 && sizeof(int)==4, "ABI");
_Static_assert(__NR_faccessat2==439 && __NR_fstatfs==44, "syscalls");
_Static_assert((AT_EMPTY_PATH | AT_EACCESS)==0x1200, "access flags");
_Static_assert(sizeof(struct fsuuid2)==17 && FS_IOC_GETFSUUID==0x80111500UL, "UUID");
C
```

Header agreement leaves actual filtered access and ext4 ioctl behavior
to A3 and A4.

## Isolated suites and acceptance

Follow [13.3](deployment-validation.md#133--inventory-and-isolated-installation).
On the Pi run the full application, collector, deployment and storage
suite. Include the separate synthetic runner checks for the target
runtime and adapter work. Neither command dispatches native cases.

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -B -m unittest -v native_acceptance.checks
```

Run the analytical suite separately on the same revision in the supported
[analysis environment](../requirements-analysis.txt). Pin the host in the
approval. Use Solstice for the existing analysis workflow and record ARM
package gaps separately. If on-target analysis coverage is required, use
a separately approved isolated ARM environment or leave that requirement
open. Never count Solstice results as Pi execution or add analysis packages
to the collector runtime. Verify the analysis manifest before and after
with `shasum -a 256 -c "$MANIFEST"` on Solstice.

```sh
.venv-analysis/bin/python -B -m pip check
.venv-analysis/bin/python -B -m pip list --format=freeze
MPLBACKEND=Agg .venv-analysis/bin/python -B -c 'import numpy, pandas, matplotlib; print(numpy.__version__, pandas.__version__, matplotlib.__version__)'
MPLBACKEND=Agg .venv-analysis/bin/python -W error::UserWarning -m unittest discover -s tests_analysis -v
```

Reconcile discovery with the selected sources. Prior checkpoints of 1,158
application, 340 analytical and 168 runner checks are comparisons only.
Record hosts, commands, timings, exits, totals, skips, failures, environment
and cleanup. Report package gaps separately from storage findings and hold
any unsupported claim.

Pin independent provenance, header and regression records by SHA-256.
Under separate collector and compressor tickets compare the restricted
observer's platform, venv, credentials and stable controls with those
records. Require independent exit, cleanup, repeat and evidence integrity
checks under the [record rules](native-runner.md#records-and-verification).
Keep raw evidence private. Review both results before closing A1. These
command blocks alone produce no native disposition or authority for H2/H3.
