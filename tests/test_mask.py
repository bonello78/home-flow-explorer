"""Masked export: names and addresses go, the shape of the map stays."""

import json

from custom_components.home_flow_explorer.graph import build
from custom_components.home_flow_explorer.mask import mask_export
from tests.houses import OPTS, PRIVATE, SNAPSHOT


def _masked(snap=SNAPSHOT, opts=OPTS):
    return mask_export(build(snap, opts), snap, opts)


def test_nothing_private_survives():
    text = json.dumps(_masked(), ensure_ascii=False).lower()
    assert [p for p in PRIVATE if p.lower() in text] == []


def test_the_unmasked_map_does_carry_them():
    """If this fails the test above proves nothing: the made-up house must really contain the private words."""
    text = json.dumps(build(SNAPSHOT, OPTS), ensure_ascii=False).lower()
    assert sum(p.lower() in text for p in PRIVATE) >= 8


def test_shape_is_kept():
    raw, masked = build(SNAPSHOT, OPTS), _masked()
    assert [n["id"] for n in raw["nodes"] if "giulia" not in n["id"]] == [n["id"] for n in masked["nodes"] if n["id"] in
                                                                         {r["id"] for r in raw["nodes"]}]
    assert raw["edges"] == masked["edges"] or len(raw["edges"]) == len(masked["edges"])
    assert len(raw["scenarios"]) == len(masked["scenarios"])
    assert [len(s["steps"]) for s in raw["scenarios"]] == [len(s["steps"]) for s in masked["scenarios"]]
    assert masked["masked"] is True


def test_same_value_same_placeholder():
    masked = _masked()
    members = next(n for n in masked["nodes"] if n["id"] == "grp_mqtt")["members"]
    names = [m["name"] for m in members]
    assert len(set(names)) == len(names) == 3
    assert all(n in next(x for x in masked["nodes"] if x["id"] == "grp_mqtt")["info"] for n in names)


def test_deterministic():
    assert json.dumps(_masked(), sort_keys=True) == json.dumps(_masked(), sort_keys=True)


def test_addresses_and_macs():
    snap = {**SNAPSHOT, "devices": SNAPSHOT["devices"] + [{
        **SNAPSHOT["devices"][0], "id": "d9", "name": "Cam 10.0.0.7 / fe80::1:2:3:4 / AA-BB-CC-00-11-22 / 127.0.0.1"}]}
    text = json.dumps(_masked(snap), ensure_ascii=False)
    for private in ("10.0.0.7", "fe80", "AA-BB-CC", "aa:bb:cc"):
        assert private.lower() not in text.lower()
    assert "127.0.0.1" not in json.dumps(_masked())  # loopback is not private, but it is not in this house either


def test_loopback_and_versions_stay():
    from custom_components.home_flow_explorer.mask import _addresses
    table = _addresses(["http at 127.0.0.1, 0.0.0.0, version 2026.12.1, 192.168.0.1 and 192.168.0.12", "12:30:45"])
    assert set(table) == {"192.168.0.1", "192.168.0.12"}
    assert table["192.168.0.1"] != table["192.168.0.12"]
    assert all(v.startswith("192.0.2.") for v in table.values())


def test_generic_names_are_kept():
    snap = {**SNAPSHOT, "devices": [{**SNAPSHOT["devices"][0], "name": "Router"}]}
    out = json.dumps(_masked(snap))
    assert "Router" in out
