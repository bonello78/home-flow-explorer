"""Saved layout: where the user moved nodes on the map."""

from __future__ import annotations

from typing import Any

from .const import LAYOUT_LIMIT, LAYOUT_MAX_NODES, LAYOUT_MODES, LAYOUT_POSITIONS


def clean_layout(value: Any) -> dict | None:
    """Return the layout limited to what the card can use, or None if it is malformed.

    Shape: {"desktop": {"nodes": {id: [x, y, pos]}}, "mobile": {...}}. Anything else is dropped,
    so a pasted export cannot carry data that the card would then draw.
    """
    if not isinstance(value, dict):
        return None
    out: dict[str, dict] = {}
    lo, hi = LAYOUT_LIMIT
    for mode in LAYOUT_MODES:
        if mode not in value:
            continue
        nodes = (value[mode] or {}).get("nodes") if isinstance(value[mode], dict) else None
        if not isinstance(nodes, dict) or len(nodes) > LAYOUT_MAX_NODES:
            return None
        clean = {}
        for nid, pos in nodes.items():
            if not isinstance(nid, str) or not 0 < len(nid) <= 120:
                return None
            if not isinstance(pos, (list, tuple)) or len(pos) not in (2, 3):
                return None
            x, y = pos[0], pos[1]
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi for v in (x, y)):
                return None
            label = pos[2] if len(pos) == 3 else "d"
            if label not in LAYOUT_POSITIONS:
                return None
            clean[nid] = [round(float(x), 1), round(float(y), 1), label]
        if clean:
            out[mode] = {"nodes": clean}
    return out
