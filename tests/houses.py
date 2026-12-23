"""A made-up house, for the masked export tests. Every name, address and MAC below is invented and must not survive masking."""


def _dev(i, name, dom, man, model, via=None, area=None):
    return {"id": i, "name": name, "domain": dom, "via": via, "identifiers": [[dom, i]], "manufacturer": man,
            "model": model, "entry_type": None, "disabled": False, "area": area}


# Words that identify the house. None of them may appear in a masked export.
PRIVATE = ["Rossi", "Giulia", "Salotto", "Taverna", "lampada", "Fritz!Box", "Mini PC", "192.168.1.", "00:17:88:aa:bb:cc",
           "ABCD1234", "casa-rossi", "nas-giulia", "luci_giulia", "Luci di Giulia", "Pannello Taverna"]

SNAPSHOT = {
    "external": {
        "cloud": None, "exposed": {}, "backup_agents": [], "analytics": None, "addons": [],
        "external_url": "https://casa-rossi.duckdns.org", "webhooks": [
            {"id": "abcd1234efgh5678", "domain": "nodered", "name": "Citofono Rossi", "local_only": False}],
    },
    "language": "en", "host_label": "Mini PC Rossi",
    "integrations": {"mqtt": {"name": "MQTT"}, "hue": {"name": "Philips Hue"}, "mobile_app": {"name": "Mobile App"}},
    "entries": [],
    "devices": [
        _dev("d1", "Lampada Salotto Rossi", "mqtt", "IKEA", "TRADFRI bulb", area="Salotto"),
        _dev("d2", "Pannello Taverna", "mqtt", "Aqara", "WXKG11LM", area="Taverna"),
        _dev("d3", "Hue bridge 192.168.1.50 00:17:88:AA:BB:CC", "hue", "Philips", "BSB002"),
        _dev("d4", "iPhone di Giulia", "mobile_app", "Apple", "iPhone14,5"),
        _dev("d5", "nas-giulia.local", "mqtt", "Synology", "DS220"),
    ],
    "entities": [
        {"entity_id": "light.lampada_salotto", "device_id": "d1", "name": "Lampada Salotto Rossi", "domain": "light",
         "platform": "mqtt", "disabled": False},
    ],
    "automations": [
        {"entity_id": "automation.luci_giulia", "name": "Luci di Giulia", "enabled": True,
         "config": {"alias": "Luci di Giulia", "trigger": [{"platform": "state", "entity_id": "light.lampada_salotto"}],
                    "action": [{"service": "light.turn_on", "target": {"entity_id": "light.lampada_salotto"}}]}},
    ],
    "nodered": {"chains": [
        {"tab": "Casa Rossi", "triggers": [{"kind": "mqtt_in", "name": "Pulsante Taverna", "topic": "zigbee2mqtt/Pannello Taverna"}],
         "actions": [{"kind": "http_out", "name": "Avvisa Giulia", "host": "nas-giulia.local", "method": "POST"}],
         "nodes": 3, "unanalysed": 0}],
        "webhooks": [], "tabs": 1, "nodes": 3, "unanalysed": 0},
}

OPTS = {"language": "en", "ha_link": "router", "wifi": "router", "host_label": "Mini PC Rossi",
        "objects": [{"id": "router", "name": "Fritz!Box Rossi", "kind": "router", "address": "192.168.1.1"}]}
