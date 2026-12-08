"""Pure tests for graph.build(): privacy of ids, personal devices, camera hint."""

import json
import re

from custom_components.home_flow_explorer.graph import _personal_kind, build

OPTS = {"language": "en", "objects": [{"id": "router", "name": "Router", "kind": "router"}],
        "ha_link": "router", "wifi": "router"}


def _phone(i, name, model, man="Apple"):
    return {"id": i, "name": name, "domain": "mobile_app", "via": None, "identifiers": [["mobile_app", i]],
            "manufacturer": man, "model": model, "entry_type": None, "disabled": False, "area": None}


def _snap(**kw):
    snap = {"external": {}, "language": "en", "host_label": None, "integrations": {}, "entries": [],
            "devices": [], "entities": [], "automations": []}
    snap.update(kw)
    return snap


def test_kinds():
    assert _personal_kind({"name": "BonelloPhone Apple Watch", "model": "Watch6,1"}) == "watch"
    assert _personal_kind({"name": "BonelloPad", "model": "iPad13,1"}) == "tablet"
    assert _personal_kind({"name": "IT-MAC-J3G96Q5H3X", "model": "Mac14,2"}) == "computer"
    assert _personal_kind({"name": "Pixel", "model": "Pixel 8"}) == "phone"
    assert _personal_kind({"name": "BonelloPhone", "model": "iPhone14,5"}) == "phone"


def test_phones_are_deduplicated_and_classified():
    devs = [_phone("1", "BonelloPhone", "iPhone14,5"), _phone("2", "BonelloPhone Apple Watch", "Watch6,1"),
            _phone("3", "BonelloPhone Apple Watch", "Watch6,1"), _phone("4", "IT-MAC-J3G96Q5H3X", "Mac14,2")]
    out = build(_snap(devices=devs), OPTS)
    node = next(n for n in out["nodes"] if n["id"] == "phones")
    assert node["sub"] == "×3"
    assert node["info"].count("Apple Watch") == 1
    assert "(watch)" in node["info"] and "(computer)" in node["info"] and "(phone)" in node["info"]


def test_backup_id_has_no_email():
    ext = {"backup_agents": ["google_drive.someone@gmail.com"]}
    out = build(_snap(external=ext, integrations={"google_drive": {"name": "Google Drive"}}), OPTS)
    flow = next(f for f in out["security"]["flows"] if f["id"].startswith("f_backup_"))
    assert re.fullmatch(r"f_backup_google_drive_[0-9a-f]{8}", flow["id"])
    assert "gmail" not in json.dumps(out)


def test_emails_are_scrubbed_from_names():
    dev = {"id": "d1", "name": "Drive someone@gmail.com", "domain": "mobile_app", "via": None,
           "identifiers": [["mobile_app", "d1"]], "manufacturer": "Apple", "model": "iPhone", "entry_type": None,
           "disabled": False, "area": None}
    assert "@" not in json.dumps(build(_snap(devices=[dev]), OPTS))


def test_homekit_hint_for_cameras():
    ent = {"entity_id": "camera.welcome", "device_id": "c1", "platform": "netatmo", "name": "Welcome",
           "entity_category": None, "disabled": False, "device_class": None}
    dev = {"id": "c1", "name": "Welcome", "domain": "netatmo", "via": None, "identifiers": [["netatmo", "c1"]],
           "manufacturer": "Netatmo", "model": "Welcome", "entry_type": None, "disabled": False, "area": None}
    snap = _snap(devices=[dev], entities=[ent], entries=[{"entry_id": "e", "domain": "netatmo", "disabled": False}],
                 integrations={"netatmo": {"name": "Netatmo", "iot_class": "cloud_polling", "type": "device"}})
    out = build(snap, OPTS)
    flow = next(f for f in out["security"]["flows"] if f["node"] == "cloud_netatmo")
    assert "HomeKit Device" in flow["why"] and "not the live video" in flow["why"]


def _addon_snap(**kw):
    return _snap(apps=[{"slug": "a0d7b954_adguard", "name": "AdGuard Home", "started": True},
                       {"slug": "a0d7b954_nodered", "name": "Node-RED", "started": True},
                       {"slug": "a0d7b954_tailscale", "name": "Tailscale", "started": True},
                       {"slug": "core_mosquitto", "name": "Mosquitto", "started": True},
                       {"slug": "a0d7b954_nodered2", "name": "Node-RED", "started": False}],
                 entries=[{"entry_id": "m", "domain": "mqtt", "disabled": False}], **kw)


def test_supervisor_apps_go_in_the_server_box():
    out = build(_addon_snap(), OPTS)
    nodes = {n["id"]: n for n in out["nodes"]}
    for nid in ("app_adguard_home", "app_node_red", "app_tailscale"):
        assert nodes[nid]["zone"] == "server" and nodes[nid]["box"] == "ha_host", nid
    assert nodes["mqtt"]["sub"] == "Mosquitto"
    assert "app_mosquitto" not in nodes


def test_stopped_apps_are_ignored():
    snap = _snap(apps=[{"slug": "x_adguard", "name": "AdGuard Home", "started": False}])
    assert "app_adguard_home" not in {n["id"] for n in build(snap, OPTS)["nodes"]}


def test_manual_objects_dns_and_replica():
    opts = {**OPTS, "objects": [
        {"id": "router", "name": "Router", "kind": "router"},
        {"id": "nas", "name": "NAS", "kind": "nas", "connected_to": "router"},
        {"id": "dns", "name": "Quad9 DoT", "kind": "dns", "connected_to": "router"},
        {"id": "gh", "name": "GitHub", "kind": "cloud", "connected_to": "router"},
        {"id": "adg2", "name": "AdGuard (NAS)", "kind": "replica", "connected_to": "nas"}]}
    out = build(_snap(), opts)
    nodes = {n["id"]: n for n in out["nodes"]}
    assert nodes["dns"]["zone"] == "cloud" and nodes["gh"]["zone"] == "cloud"
    assert nodes["adg2"]["box"] == nodes["nas"]["box"]
    assert {"f_obj_dns", "f_obj_gh"} <= {f["id"] for f in out["security"]["flows"]}


def test_host_suggestion():
    from custom_components.home_flow_explorer.collect import suggest_host_label

    assert suggest_host_label({"virtualization": "kvm", "host_label": "Home Assistant OS"}) == "Proxmox · VM HAOS"
    assert suggest_host_label({"virtualization": None, "host_label": "Mini PC"}) == "Mini PC"


def test_parse_settings():
    from custom_components.home_flow_explorer.config_flow import parse_settings

    ok = parse_settings(json.dumps({"language": "it", "objects": [{"id": "router", "name": "R", "kind": "router"}],
                                    "evil": 1, "max_gestures": 3}))
    assert ok == {"language": "it", "objects": [{"id": "router", "name": "R", "kind": "router"}], "max_gestures": 3}
    assert parse_settings("not json") is None
    assert parse_settings('{"objects": [{"id": "x", "name": "y", "kind": "bogus"}]}') is None
    assert parse_settings('{"max_gestures": "3"}') is None
