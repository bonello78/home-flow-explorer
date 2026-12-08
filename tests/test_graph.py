"""Pure tests for graph.build(): no email address ends up in the map or the export."""

import json
import re

from custom_components.home_flow_explorer.graph import build

OPTS = {"language": "en", "objects": [{"id": "router", "name": "Router", "kind": "router"}],
        "ha_link": "router", "wifi": "router"}


def _snap(**kw):
    snap = {"external": {}, "language": "en", "host_label": None, "integrations": {}, "entries": [],
            "devices": [], "entities": [], "automations": []}
    snap.update(kw)
    return snap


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
