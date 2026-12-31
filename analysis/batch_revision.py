"""Compare two trusted, detached occurrence runs without retaining private memberships."""

from .occurrence_summary import project_occurrences


def compare_revisions(previous, current):
    """Compare unchanged pairs from analyze_batch_with_occurrences under one policy.

    Each selection must have completed full verified replay. Changes describe
    inventories and signed population differences, never individual events.
    """
    before, old = previous
    after, new = current
    left, right = before["provenance"], after["provenance"]

    def context(health, evidence):
        r = evidence.reconciliation
        return (health["parameters"], "source_intervals" in health,
                r.observation_policy, r.occurrence_policy, evidence.temporal.attribution_policy)

    if context(before, old) != context(after, new):
        raise ValueError("Incompatible batch revision settings")

    def inventory(manifest):
        return {(a["day"], a["role"]): a for a in manifest["archives"]}

    a, b = inventory(left), inventory(right)
    shared = a.keys() & b.keys()
    changed = {k for k in shared if (a[k]["bytes"], a[k]["sha256"]) != (b[k]["bytes"], b[k]["sha256"])}
    revised = a.keys() != b.keys() or bool(changed)
    if revised != (left["batch_id"] != right["batch_id"]):
        raise ValueError("Inconsistent batch revision identity")

    first = project_occurrences(before, old)
    last = project_occurrences(after, new)
    if not revised and (first != last or old != new):
        raise ValueError("Same logical selection produced different occurrence evidence")

    return dict(
        revised=revised,
        added=len(b.keys() - a.keys()), removed=len(a.keys() - b.keys()), changed=len(changed),
        physical_changes_on_unchanged_sources=sum(
            a[k]["physical_inputs"] != b[k]["physical_inputs"] for k in shared - changed),
        coverage_request_changed=any(left[k] != right[k] for k in ("inventory_range", "range_supplied")),
        sighting_deltas={k: last["sightings"][k] - first["sightings"][k] for k in "DPUQRF"},
        candidate_deltas={k: last[k] - first[k] for k in ("resolved", "ambiguous", "candidates")},
    )
