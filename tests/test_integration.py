"""End-to-end tests: guided setup, options, websocket command and export action."""

from unittest.mock import patch

from homeassistant import config_entries, data_entry_flow
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_flow_explorer.const import DOMAIN


async def _populate(hass):
    """A small home: a Zigbee2MQTT light and a cloud thermostat."""
    mqtt_entry = MockConfigEntry(domain="mqtt", title="MQTT")
    mqtt_entry.add_to_hass(hass)
    cloud_entry = MockConfigEntry(domain="netatmo", title="Netatmo")
    cloud_entry.add_to_hass(hass)
    deco_entry = MockConfigEntry(domain="tplink_deco", title="Deco")
    deco_entry.add_to_hass(hass)
    devreg = dr.async_get(hass)
    entreg = er.async_get(hass)
    bridge = devreg.async_get_or_create(config_entry_id=mqtt_entry.entry_id, identifiers={("mqtt", "zigbee2mqtt_bridge_0x1")},
                                        manufacturer="Zigbee2MQTT", name="Zigbee2MQTT Bridge")
    lamp = devreg.async_get_or_create(config_entry_id=mqtt_entry.entry_id, identifiers={("mqtt", "zigbee2mqtt_0x2")},
                                      manufacturer="IKEA", name="Floor lamp", via_device=("mqtt", "zigbee2mqtt_bridge_0x1"))
    valve = devreg.async_get_or_create(config_entry_id=cloud_entry.entry_id, identifiers={("netatmo", "v1")},
                                       manufacturer="Netatmo", name="Living valve")
    devreg.async_get_or_create(config_entry_id=deco_entry.entry_id, identifiers={("tplink_deco", "ap1")},
                               manufacturer="TP-Link", model="Deco M4R", name="Deco")
    entreg.async_get_or_create("light", "mqtt", "lamp1", device_id=lamp.id, suggested_object_id="floor_lamp")
    entreg.async_get_or_create("climate", "netatmo", "valve1", device_id=valve.id, suggested_object_id="living")
    return bridge


async def _setup(hass):
    await _populate(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "router_name": "Fritz!Box", "router_address": "192.168.0.1", "ha_link": "switch", "switch_name": "",
        "wifi": "new", "ap_name": "", "host_label": "Mini PC"})
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["errors"] == {"switch_name": "required", "ap_name": "required"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "router_name": "Fritz!Box", "router_address": "192.168.0.1", "ha_link": "switch", "switch_name": "Switch",
        "wifi": "new", "ap_name": "Attic AP", "host_label": "Mini PC"})
    assert result["step_id"] == "scope"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "excluded_integrations": [], "max_gestures": 5, "max_automations": 6, "automations": []})
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return hass.config_entries.async_entries(DOMAIN)[0]


async def test_setup_and_graph(hass, hass_ws_client):
    assert await async_setup_component(hass, "http", {})
    entry = await _setup(hass)
    kinds = {o["id"]: o["kind"] for o in entry.options["objects"]}
    assert kinds == {"router": "router", "switch": "switch", "ap": "access_point"}

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/graph"})
    msg = await client.receive_json()
    assert msg["success"], msg
    graph = msg["result"]
    ids = {n["id"] for n in graph["nodes"]}
    assert {"router", "switch", "ap", "ha", "mqtt", "z2m", "coord", "grp_zigbee2mqtt", "grp_netatmo", "cloud_netatmo"} <= ids
    edges = {tuple(sorted(e[:2])) for e in graph["edges"]}
    for s in graph["scenarios"]:
        for st in s["steps"]:
            for a, b in zip(st["path"], st["path"][1:]):
                assert tuple(sorted((a, b))) in edges, (s["id"], a, b)
    titles = [s["title"] for s in graph["scenarios"]]
    assert any("Floor lamp" in t for t in titles)
    assert any("Living valve" in t for t in titles)

    resp = await hass.services.async_call(DOMAIN, "export", {}, blocking=True, return_response=True)
    assert resp["nodes"]


async def test_options(hass):
    assert await async_setup_component(hass, "http", {})
    entry = await _setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "add_object"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {
        "name": "HomeNAS", "kind": "nas", "connected_to": "switch", "medium": "cable", "address": "192.168.0.40", "info": ""})
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    objs = {o["id"]: o for o in entry.options["objects"]}
    assert objs["obj_homenas"]["kind"] == "nas"

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "edit_object"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"object": "obj_homenas"})
    assert result["step_id"] == "edit_object_form"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {
        "name": "NAS", "kind": "nas", "connected_to": "router", "medium": "cable", "address": "", "info": "Backups"})
    await hass.async_block_till_done()
    assert {o["id"]: o for o in entry.options["objects"]}["obj_homenas"]["name"] == "NAS"

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "settings"})
    assert result["step_id"] == "settings"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {
        "language": "it", "ha_link": "switch", "wifi": "ap", "host_label": "Proxmox", "excluded_integrations": ["netatmo"],
        "max_gestures": 3, "max_automations": 2, "automations": []})
    await hass.async_block_till_done()
    assert entry.options["excluded_integrations"] == ["netatmo"]

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "remove_object"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"objects": ["obj_homenas"]})
    await hass.async_block_till_done()
    assert "obj_homenas" not in {o["id"] for o in entry.options["objects"]}

    resp = await hass.services.async_call(DOMAIN, "export", {}, blocking=True, return_response=True)
    assert resp["language"] == "it"
    assert "grp_netatmo" not in {n["id"] for n in resp["nodes"]}


async def test_single_instance(hass):
    assert await async_setup_component(hass, "http", {})
    await _setup(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] == data_entry_flow.FlowResultType.ABORT


async def test_automation_scenario(hass, fake_frontend):
    assert await async_setup_component(hass, "http", {})
    await _populate(hass)
    assert await async_setup_component(hass, "automation", {"automation": [{
        "id": "a1", "alias": "Lamp warms the living room",
        "triggers": [{"trigger": "state", "entity_id": "light.floor_lamp", "to": "on"}],
        "actions": [{"action": "climate.set_temperature", "target": {"entity_id": "climate.living"}, "data": {"temperature": 21}}],
    }]})
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "router_name": "Router", "router_address": "", "ha_link": "router", "switch_name": "",
        "wifi": "router", "ap_name": "", "host_label": ""})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "excluded_integrations": [], "max_gestures": 2, "max_automations": 5, "automations": []})
    await hass.async_block_till_done()
    fake_frontend.assert_called_once()
    assert "/home_flow_explorer_static/home-flow-explorer.js" in fake_frontend.call_args[0][1]
    resp = await hass.services.async_call(DOMAIN, "export", {"masked": False}, blocking=True, return_response=True)
    assert "masked" not in resp
    auto = [s for s in resp["scenarios"] if s["group"] == "automazioni"]
    assert auto and auto[0]["title"] == "Lamp warms the living room"
    masked = await hass.services.async_call(DOMAIN, "export", {}, blocking=True, return_response=True)
    assert masked["masked"] is True
    assert "Lamp warms" not in str(masked) and "floor_lamp" not in str(masked) and "192.168.0.1" not in str(masked)
    paths = [st["path"] for st in auto[0]["steps"]]
    assert paths[0][0] == "grp_zigbee2mqtt" and paths[0][-1] == "ha"
    assert paths[-1][-1] == "grp_netatmo" and auto[0]["steps"][-1].get("out") is True


async def test_security_flows_and_sensors(hass, hass_ws_client):
    """A cloud integration with a lock is worth checking; the sensors report it."""
    assert await async_setup_component(hass, "http", {})
    await _populate(hass)
    lock_entry = MockConfigEntry(domain="nuki_cloud", title="Lock cloud")
    lock_entry.add_to_hass(hass)
    devreg = dr.async_get(hass)
    door = devreg.async_get_or_create(config_entry_id=lock_entry.entry_id, identifiers={("nuki_cloud", "l1")},
                                      manufacturer="Acme", name="Front door")
    er.async_get(hass).async_get_or_create("lock", "nuki_cloud", "l1", device_id=door.id, suggested_object_id="front_door")
    fake = {"nuki_cloud": {"name": "Lock cloud", "iot_class": "cloud_polling", "type": "device"}}
    real = __import__("custom_components.home_flow_explorer.collect", fromlist=["x"])
    orig = real.async_snapshot

    async def snap(h, opts=None):
        data = await orig(h, opts)
        data["integrations"].update(fake)
        return data

    with patch("custom_components.home_flow_explorer.async_snapshot", snap):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "router_name": "Router", "router_address": "", "ha_link": "router", "switch_name": "",
            "wifi": "router", "ap_name": "", "host_label": "Mini PC"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "excluded_integrations": [], "max_gestures": 5, "max_automations": 6, "automations": []})
        await hass.async_block_till_done()
        graph = await hass.services.async_call(DOMAIN, "export", {}, blocking=True, return_response=True)
    sec = graph["security"]
    by_node = {f["node"]: f for f in sec["flows"]}
    assert by_node["cloud_nuki_cloud"]["level"] == "warn"
    assert by_node["cloud_netatmo"]["level"] == "info"
    assert sec["warn"] >= 1
    assert any(s["group"] == "sicurezza" or s["id"] == "s_offline" for s in graph["scenarios"])
    flows = hass.states.get("sensor.home_flow_explorer_external_flows")
    check = hass.states.get("binary_sensor.home_flow_explorer_flows_worth_checking")
    assert flows is not None and int(flows.state) == sec["total"], flows
    assert check is not None and check.state == "on", check


async def test_alarm_clocks_are_not_security(hass):
    """Echo alarm clocks and timers are not security devices; real alarms still are."""
    from custom_components.home_flow_explorer.graph import CLOCK_WORDS, SENSITIVE_WORDS

    def flagged(eid, name):
        text = CLOCK_WORDS.sub(" ", (eid + " " + name).replace("_", " "))
        return bool(SENSITIVE_WORDS.search(text))

    for eid, name in (
        ("switch.cucina_echo_cucina_ascending_alarm", "Cucina Echo Cucina Ascending alarm"),
        ("switch.echo_alarm_clock", "Alarm clock"),
        ("switch.echo_sveglia", "Sveglia mattina"),
        ("switch.echo_timer", "Kitchen timer"),
        ("switch.echo_reminder", "Reminder"),
    ):
        assert not flagged(eid, name), eid
    for eid, name in (
        ("switch.alarm_system", "Alarm system"),
        ("switch.allarme_casa", "Allarme casa"),
        ("cover.cancello", "Cancello"),
        ("switch.garage_timer", "Garage door timer"),
    ):
        assert flagged(eid, name), eid


async def test_entity_ids_ignore_the_device_area(hass):
    """A device placed in an area must not add the area name to the sensors' entity ids."""
    from homeassistant.helpers import area_registry as ar

    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, title="Home Flow Explorer", options={
        "language": "auto", "objects": [{"id": "router", "name": "Router", "kind": "router"}],
        "ha_link": "router", "wifi": "router"})
    entry.add_to_hass(hass)
    area = ar.async_get(hass).async_create("Staff")
    dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, entry.entry_id)},
                                           name="Home Flow Explorer", entry_type=dr.DeviceEntryType.SERVICE)
    dev = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, entry.entry_id)})
    dr.async_get(hass).async_update_device(dev.id, area_id=area.id)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    ids = {e.entity_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    assert ids == {"sensor.home_flow_explorer_external_flows", "binary_sensor.home_flow_explorer_flows_worth_checking"}


async def test_language_follows_the_viewer_when_automatic(hass, hass_ws_client):
    assert await async_setup_component(hass, "http", {})
    entry = await _setup(hass)
    assert entry.options["language"] == "auto"
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/graph", "language": "it-IT"})
    assert (await client.receive_json())["result"]["language"] == "it"
    await client.send_json({"id": 2, "type": f"{DOMAIN}/graph"})
    assert (await client.receive_json())["result"]["language"] == "en"  # core language of the test instance
    hass.config_entries.async_update_entry(entry, options={**entry.options, "language": "en"})
    await hass.async_block_till_done()
    await client.send_json({"id": 3, "type": f"{DOMAIN}/graph", "language": "it"})
    assert (await client.receive_json())["result"]["language"] == "en"  # an explicit choice wins


async def test_ha_switch_and_transfer(hass):
    entry = await _setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "ha_switch"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"name": "Core switch", "connected_to": "router"})
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    # _setup already put HA behind a switch: it is renamed, not duplicated
    assert entry.options["ha_link"] == "switch"
    assert [o["name"] for o in entry.options["objects"] if o["kind"] == "switch"] == ["Core switch"]

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "transfer"})
    exported = result["data_schema"]({})["settings"]
    assert '"objects"' in exported and "Core switch" in exported
    bad = await hass.config_entries.options.async_configure(result["flow_id"], {"settings": "nope"})
    assert bad["errors"] == {"settings": "invalid_settings"}
    ok = await hass.config_entries.options.async_configure(bad["flow_id"], {"settings": exported.replace("Core switch", "Main switch")})
    assert ok["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert any(o["name"] == "Main switch" for o in entry.options["objects"])


async def test_setup_can_import_settings(hass):
    await _populate(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "router_name": "Router", "router_address": "", "ha_link": "router", "switch_name": "",
        "wifi": "router", "ap_name": "", "host_label": ""})
    bad = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "excluded_integrations": [], "max_gestures": 5, "max_automations": 6, "automations": [], "import_settings": "x"})
    assert bad["errors"] == {"import_settings": "invalid_settings"}
    done = await hass.config_entries.flow.async_configure(bad["flow_id"], {
        "excluded_integrations": [], "max_gestures": 5, "max_automations": 6, "automations": [],
        "import_settings": '{"host_label": "Proxmox", "language": "it"}'})
    assert done["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert done["options"]["host_label"] == "Proxmox" and done["options"]["language"] == "it"


async def test_save_layout(hass, hass_ws_client):
    assert await async_setup_component(hass, "http", {})
    entry = await _setup(hass)
    client = await hass_ws_client(hass)

    layout = {"desktop": {"nodes": {"router": [100.4, 200, "r"], "ha": [300, 400, "u"]}}}
    await client.send_json({"id": 1, "type": f"{DOMAIN}/save_layout", "layout": layout})
    msg = await client.receive_json()
    assert msg["success"], msg
    assert entry.options["layout"]["desktop"]["nodes"]["router"] == [100.4, 200.0, "r"]

    # saving a position does not reload the entry (the sensors do not depend on it)
    assert entry.state is config_entries.ConfigEntryState.LOADED

    await client.send_json({"id": 2, "type": f"{DOMAIN}/graph"})
    graph = (await client.receive_json())["result"]
    assert graph["layout"]["desktop"]["nodes"]["ha"] == [300.0, 400.0, "u"]

    # bad data is refused and leaves the saved layout alone
    for i, bad in enumerate(({"desktop": {"nodes": {"ha": [1, 2, "x"]}}}, {"desktop": {"nodes": {"ha": ["a", 2]}}},
                              {"desktop": {"nodes": {"ha": [99999, 2]}}}, {"desktop": "no"})):
        await client.send_json({"id": 10 + i, "type": f"{DOMAIN}/save_layout", "layout": bad})
        msg = await client.receive_json()
        assert not msg["success"] and msg["error"]["code"] == "invalid_layout"
    assert "ha" in entry.options["layout"]["desktop"]["nodes"]

    # an empty layout resets it
    await client.send_json({"id": 20, "type": f"{DOMAIN}/save_layout", "layout": {}})
    assert (await client.receive_json())["success"]
    assert "layout" not in entry.options
    await client.send_json({"id": 21, "type": f"{DOMAIN}/graph"})
    assert "layout" not in (await client.receive_json())["result"]


async def test_save_layout_needs_admin(hass, hass_ws_client, hass_admin_user):
    assert await async_setup_component(hass, "http", {})
    await _setup(hass)
    hass_admin_user.groups = []
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/save_layout", "layout": {}})
    msg = await client.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "unauthorized"


async def test_layout_in_exported_settings(hass):
    from custom_components.home_flow_explorer.config_flow import parse_settings
    good = '{"layout": {"mobile": {"nodes": {"ha": [10, 20, "l"]}}}, "extra": 1}'
    assert parse_settings(good) == {"layout": {"mobile": {"nodes": {"ha": [10.0, 20.0, "l"]}}}}
    assert parse_settings('{"layout": {"mobile": {"nodes": {"ha": [10, 20, "z"]}}}}') is None
    assert parse_settings('{"layout": 3}') is None
