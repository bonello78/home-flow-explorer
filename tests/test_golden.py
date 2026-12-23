"""Golden exports: masked maps from real or made-up houses, checked at every release.

Each file in tests/golden is the output of `home_flow_explorer.export` (masked). To add a house, run the action
in Developer tools, read the result, and save it here. The checks need nothing else: they test what any export
must satisfy, so a map from a house we have never seen can fail a release before a user finds the problem.

`synthetic-house.json` is built from tests/houses.py and must match exactly. After changing how the map is
built on purpose, regenerate it with `HFE_UPDATE_GOLDEN=1 python -m pytest tests/test_golden.py`.
"""

import ipaddress
import json
import os
import re
from pathlib import Path

import pytest

from custom_components.home_flow_explorer.graph import build
from custom_components.home_flow_explorer.mask import mask_export
from tests.houses import OPTS, SNAPSHOT

GOLDEN = Path(__file__).parent / "golden"
FILES = sorted(GOLDEN.glob("*.json"))
PUBLIC_EXAMPLE = ("192.0.2.", "198.51.100.", "203.0.113.")


def test_synthetic_house_matches():
    path = GOLDEN / "synthetic-house.json"
    current = mask_export(build(SNAPSHOT, OPTS), SNAPSHOT, OPTS)
    if os.environ.get("HFE_UPDATE_GOLDEN"):
        path.write_text(json.dumps(current, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    assert json.loads(path.read_text(encoding="utf-8")) == json.loads(json.dumps(current, sort_keys=True))


def test_there_are_golden_files():
    assert FILES


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_export_is_consistent(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["masked"] is True, "a golden export must be masked"
    ids = [n["id"] for n in data["nodes"]]
    assert len(ids) == len(set(ids)), "duplicate node ids"
    nodes = set(ids)
    for a, b, *_ in data["edges"]:
        assert a in nodes and b in nodes, ("edge to a missing node", a, b)
    edges = {tuple(sorted(e[:2])) for e in data["edges"]}
    scenario_ids = [s["id"] for s in data["scenarios"]]
    assert len(scenario_ids) == len(set(scenario_ids)), "duplicate scenario ids"
    for s in data["scenarios"]:
        assert s["steps"], s["id"]
        for st in s["steps"]:
            assert set(st["path"]) <= nodes, (s["id"], st["path"])
            for a, b in zip(st["path"], st["path"][1:]):
                assert tuple(sorted((a, b))) in edges, (s["id"], a, b)
    for n in data["nodes"]:
        if n.get("box"):
            assert n["box"] in {b["id"] for b in data["boxes"]}, n["id"]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_export_has_nothing_private(path):
    text = path.read_text(encoding="utf-8")
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}", text), "an email address"
    for m in re.findall(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.]*\d)", text):
        ip = ipaddress.ip_address(m)
        assert ip.is_loopback or ip.is_unspecified or m.startswith(PUBLIC_EXAMPLE), ("an address", m)
    for m in re.findall(r"(?<![\w:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![\w:-])", text):
        assert m.lower().startswith("02:00:00:00:"), ("a MAC address", m)
    for m in re.findall(r"[\w-]+\.(?:local|lan|home|internal)\b", text, re.I):
        assert re.fullmatch(r"host-\d+\.local", m), ("a local host name", m)
