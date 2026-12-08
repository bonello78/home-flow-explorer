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
