"""A small simulation of how Content Patcher applies an EditData patch to a string-valued dictionary asset, for
round-trip tests (ContentPatcher/Framework/Patches/EditDataPatch.cs: ApplyRecords, then ApplyFields).

Fields: entries are grouped by key ignoring case (CP's GroupByIgnoreCase), the group's first key is looked up,
a missing entry or an out-of-range / non-integer index is a CP warning (raised here as CPError), the value is
split on the asset's delimiter (``^`` for Data/Achievements, ``/`` otherwise), the fields are set and re-joined."""

from __future__ import annotations


class CPError(ValueError):
    pass


def cp_delimiter(asset: str) -> str:
    return "^" if asset.lower() == "data/achievements" else "/"


def apply_patch(asset: str, data: dict, patch: dict) -> dict:
    """Return a copy of ``data`` with the patch's Entries and Fields applied, the way CP would."""
    out = dict(data)
    for k, v in (patch.get("Entries") or {}).items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    groups: dict[str, list[tuple[str, dict]]] = {}
    for k, fs in (patch.get("Fields") or {}).items():
        groups.setdefault(k.lower(), []).append((k, fs))
    sep = cp_delimiter(asset)
    for group in groups.values():
        key = group[0][0]
        if key not in out:
            raise CPError(f"there's no record matching key '{key}' under Fields")
        if not isinstance(out[key], str):
            raise CPError(f"{key}: object entries are not simulated")
        parts = out[key].split(sep)
        for _, fs in group:
            for i, v in fs.items():
                try:
                    n = int(i)
                except ValueError:
                    raise CPError(f"record '{key}' requires a field index (received {i!r})") from None
                if n < 0 or n > len(parts) - 1:
                    raise CPError(f"record '{key}' has no field with index {n} (must be 0 to {len(parts) - 1})")
                parts[n] = "" if v is None else v
        out[key] = sep.join(parts)
    return out
