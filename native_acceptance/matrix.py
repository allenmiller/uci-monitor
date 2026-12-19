"""Finite e.1 inventory. F5S is a repeat of F5, not another family."""

ROWS = """
A1 VT U platform
A2 VTS P directory link fifo
A3 VTS U permit deny
A4 VTS U uuid
A5 V P filtered
B1 VTS P dedicated root escaped
B2 VTS P wrong-uuid other-volume wrong-type sub-bind
B3 VTS P absent restored
B4 VTS P intervening
B5 V P stack churn
C1 VTS P valid uid gid mode owner group other
C2 VTS P parent-link parent-file leaf-link leaf-file missing inaccessible
C3 VTS P protected writable missing inaccessible unreadable
C4 VTS P user-allow user-mask group-allow group-mask
D1 VTS P profile mismatch
D2 VTS P baseline translated
D3 VTS P allowed denied fallback
D4 VTS P ancestor fallback readonly unexplained
E1 VTS P accounting
E2 VT U equal bytes inodes both
E3 VTS P writable bind-ro super-ro
F1 VTS P quiet allocation
F2 VTS P object mount restriction
F3 V P namespace profile
F4 VTS P cycles deep pressure
F5 VT P withdrawal
F5S S P sandbox-withdrawal
G1 VTS U untrusted
G2 VTS P owner-low invalid unavailable
G3 VTS P writable bind-ro super-ro wrong absent disputed
G4 VTS P prefix
H1 T U inventory
H2 T P identification
H3 T P provision
H4 T P qualification discard abrupt power
H5 T P present absent restored wrong
H6 T P release
"""
SYNTHETIC = {
    "A5": "errno buffer abi", "D4": "temporary unresolved",
    "E2": "huge malformed", "F3": "credentials transition disputes",
    "F6": "close cleanup unwind limits", "G2": "provider",
    "G4": "namespace credentials cleanup",
    "G5": "request assurance empty stop profile duplicates retry evaluation discard",
}
GUEST = {"escaped", "wrong-type", "sub-bind", "mismatch", "translated", "deep", "pressure"}
CASES = {family + "." + variant: (env if variant not in GUEST else "V", privilege)
         for family, env, privilege, *variants in map(str.split, ROWS.strip().splitlines())
         for variant in variants}
CASES.update({family + "." + variant: ("Y", "-")
              for family, variants in SYNTHETIC.items() for variant in variants.split()})


def select(case, environment, role):
    scopes, privilege = CASES[case]
    if (environment not in tuple(scopes) or role not in ("collector", "compressor")
            or environment == "Y"):
        raise ValueError("invalid selection")
    if case == "D4.unexplained":
        raise ValueError("requires independently established unexplained denial")
    if environment != "V" or case.startswith("F5"):
        raise ValueError("requires later authorization and platform adapter")
    return privilege


def h4_budget(*, elapsed, payload, metadata, device_bytes, pending, extra_payload,
              extra_metadata, overhead, healthy):
    """Planning only. No hardware operations or implied authorization."""
    values = (elapsed, payload, metadata, device_bytes, pending, extra_payload,
              extra_metadata, overhead)
    if healthy is not True or any(type(n) is not int or n < 0 for n in values):
        return False
    return (elapsed < 14400 and not pending and overhead > 0
            and payload + extra_payload <= 16 * 2**30 and metadata + extra_metadata <= 2000
            and device_bytes >= payload and device_bytes + extra_payload + overhead < 20 * 2**30)
