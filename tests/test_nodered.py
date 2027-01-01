import asyncio
"""Node-RED: parsing the flows, the map built from them, the HTTP read and the options step."""

import json

import pytest
from homeassistant import data_entry_flow
from homeassistant.setup import async_setup_component

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_flow_explorer.const import DOMAIN
from custom_components.home_flow_explorer.graph import build
from custom_components.home_flow_explorer.nodered import NodeRedError, async_fetch_flows, parse_flows, valid_url

FLOWS = [
    {"id": "t1", "type": "tab", "label": "Kitchen"},
    {"id": "t2", "type": "tab", "label": "Off tab", "disabled": True},
    # light turns on when the motion sensor fires, through a function node
    {"id": "a", "z": "t1", "type": "server-state-changed", "name": "Motion", "entityidfilter": "binary_sensor.motion",
     "entityidfiltertype": "exact", "wires": [["f"]]},
    {"id": "f", "z": "t1", "type": "function", "func": "return msg;", "wires": [["s", "h"]]},
    {"id": "s", "z": "t1", "type": "api-call-service", "domain": "light", "service": "turn_on",
     "entityId": "light.lamp", "wires": [[]]},
    {"id": "h", "z": "t1", "type": "http request", "method": "POST",
     "url": "https://user:hunter2@hooks.example.org/path?token=abc", "wires": [[]]},
    # a separate chain in the same tab
    {"id": "m", "z": "t1", "type": "mqtt in", "topic": "home/door", "wires": [["m2"]]},
    {"id": "m2", "z": "t1", "type": "mqtt out", "topic": "home/siren/set", "wires": []},
    {"id": "w", "z": "t1", "type": "ha-webhook", "webhookId": "abcd1234secret", "wires": [["x"]]},
    {"id": "x", "z": "t1", "type": "api-call-service", "domain": "{{msg.domain}}", "service": "x", "wires": []},
    {"id": "hi", "z": "t1", "type": "http in", "url": "/ping", "method": "get", "wires": [[]]},
    # chain with nothing recognisable, a disabled node, and a node on a disabled tab
    {"id": "c", "z": "t1", "type": "change", "wires": [[]]},
    {"id": "d", "z": "t1", "type": "mqtt in", "topic": "off", "d": True, "wires": [[]]},
    {"id": "o", "z": "t2", "type": "mqtt in", "topic": "gone", "wires": [[]]},
]


def _dev(i, name, domain, **kw):
    return {"id": i, "name": name, "domain": domain, "via": None, "identifiers": [[domain, i]], "manufacturer": None,
            "model": None, "entry_type": None, "disabled": False, "area": None, "domains": [domain], **kw}


OPTS = {"language": "en", "objects": [{"id": "router", "name": "Router", "kind": "router"}],
        "ha_link": "router", "wifi": "router"}


def _snap(**kw):
    snap = {"external": {}, "language": "en", "host_label": None, "integrations": {}, "entries": [],
            "devices": [], "entities": [], "automations": [], "nodered": None}
    snap.update(kw)
    return snap


def _ent(eid, dev, platform):
    return {"entity_id": eid, "device_id": dev, "platform": platform, "name": None, "entity_category": None,
            "disabled": False, "device_class": None}


def test_parse_flows_chains_and_decisions():
    out = parse_flows(FLOWS)
    assert out["tabs"] == 1
    tabs = {(c["tab"], c["triggers"][0]["kind"] if c["triggers"] else None) for c in out["chains"]}
    assert ("Kitchen", "ha_state") in tabs and ("Kitchen", "mqtt_in") in tabs
    motion = next(c for c in out["chains"] if c["triggers"][0]["kind"] == "ha_state")
    assert [a["kind"] for a in motion["actions"]] == ["ha_service", "http_out"]
    assert motion["actions"][0]["entities"] == ["light.lamp"]
    # function nodes are counted, not ignored
    assert motion["unanalysed"] == 1 and out["unanalysed"] == 1
    # the credentials and the query string of a URL never reach the result
    assert motion["actions"][1]["host"] == "hooks.example.org"
    assert "hunter2" not in json.dumps(out["chains"]) and "token" not in json.dumps(out["chains"])
    # a service chosen at run time is kept, without a name
    hook = next(c for c in out["chains"] if c["triggers"][0]["kind"] == "ha_webhook")
    assert hook["actions"][0]["service"] == ""
    # disabled tab and disabled node are skipped, a chain with nothing recognisable is not a chain
    assert not any(c["triggers"] and c["triggers"][0].get("topic") in ("gone", "off") for c in out["chains"])
    assert len(out["chains"]) == 4
    assert {w.get("path") for w in out["webhooks"] if not w["id"]} == {"/ping"}


def test_parse_accepts_v2_and_rejects_junk():
    assert parse_flows({"rev": "1", "flows": FLOWS})["tabs"] == 1
    with pytest.raises(NodeRedError):
        parse_flows({"nope": 1})


def test_valid_url():
    assert valid_url("http://192.168.1.2:1880") and valid_url("https://nr.local/admin")
    assert not valid_url("ftp://x") and not valid_url("http://user:pw@host") and not valid_url("")


def _home_snap(nodered):
    devs = [_dev("d1", "Lamp", "mqtt"), _dev("d2", "Motion", "mqtt")]
    ents = [_ent("light.lamp", "d1", "mqtt"), _ent("binary_sensor.motion", "d2", "mqtt")]
    return _snap(devices=devs, entities=ents, entries=[{"entry_id": "m", "domain": "mqtt", "disabled": False}],
                 integrations={"mqtt": {"name": "MQTT", "iot_class": "local_push", "type": "hub"}}, nodered=nodered)


def test_map_has_node_red_attached_to_ha_with_scenarios():
    out = build(_home_snap(parse_flows(FLOWS)), OPTS)
    nodes = {n["id"]: n for n in out["nodes"]}
    assert nodes["nodered"]["origin"] == "nodered"
    assert any(set(e[:2]) == {"nodered", "ha"} for e in out["edges"])
    scen = [s for s in out["scenarios"] if s["group"] == "nodered"]
    assert len(scen) == 4 and all(s["title"].startswith("Node-RED · Kitchen") for s in scen)
    motion = next(s for s in scen if "Motion" in s["title"])
    # the trigger comes from the device group through Home Assistant to Node-RED, the action goes back out
    first, run, act = motion["steps"][0], motion["steps"][1], motion["steps"][2]
    assert first["path"][-1] == "nodered" and "ha" in first["path"]
    assert "function nodes" in run["text"] and run["data"][-1] == ["Logic not analysed", "1"]
    assert act["path"][0] == "nodered" and act["path"][-1] == "grp_mqtt"
    ext = next(st for st in motion["steps"] if st["title"] == "Calls hooks.example.org")
    assert ext["out"] is True
    assert "nr_ext_hooks_example_org" in nodes and nodes["nr_ext_hooks_example_org"]["origin"] == "nodered"
    flow = next(f for f in out["security"]["flows"] if f["node"] == "nr_ext_hooks_example_org")
    assert "Kitchen" in flow["why"]
    # every path step is a real node
    ids = set(nodes)
    assert all(p in ids for s in out["scenarios"] for st in s["steps"] for p in st["path"])
    assert "hunter2" not in json.dumps(out) and "abcd1234secret" not in json.dumps(out)


def test_node_red_app_node_is_reused():
    snap = _home_snap(parse_flows(FLOWS))
    snap["apps"] = [{"slug": "a0d7b954_nodered", "name": "Node-RED", "started": True}]
    out = build(snap, OPTS)
    assert sum(1 for n in out["nodes"] if n["name"] == "Node-RED") == 1
    node = next(n for n in out["nodes"] if n["id"] == "app_node_red")
    assert node["origin"] == "nodered" and "Supervisor app" in node["info"]
    assert any(s["steps"][0]["path"][-1] == "app_node_red" for s in out["scenarios"] if s["group"] == "nodered")


def test_node_red_unreadable_keeps_the_map():
    out = build(_home_snap({"error": "login"}), OPTS)
    node = next(n for n in out["nodes"] if n["id"] == "nodered")
    assert "not accepted" in node["info"] and node["origin"] == "manual"
    assert not [s for s in out["scenarios"] if s["group"] == "nodered"]
    assert build(_home_snap(None), OPTS)["nodes"]  # not configured: no Node-RED node at all
    assert not any(n["id"] == "nodered" for n in build(_home_snap(None), OPTS)["nodes"])


def test_origin_of_every_node():
    out = build(_home_snap(None), {**OPTS, "objects": []})
    origins = {n["id"]: n["origin"] for n in out["nodes"]}
    assert origins["router"] == "auto" and origins["ha"] == "ha" and origins["grp_mqtt"] == "ha"
    opts = {**OPTS, "objects": [{"id": "router", "name": "Fritz", "kind": "router"},
                                {"id": "obj_nas", "name": "NAS", "kind": "nas", "connected_to": "router"}]}
    origins = {n["id"]: n["origin"] for n in build(_home_snap(None), opts)["nodes"]}
    assert origins["router"] == "manual" and origins["obj_nas"] == "manual"
    assert all(n["origin"] in ("auto", "ha", "nodered", "manual") for n in out["nodes"])


def test_groups_list_members_and_shared_devices():
    devs = [_dev("d1", "Kitchen light", "hue", domains=["hue", "homekit_controller"]), _dev("d2", "Desk light", "hue")]
    ents = [_ent("light.k", "d1", "hue"), _ent("light.d", "d2", "hue")]
    snap = _snap(devices=devs, entities=ents, entries=[{"entry_id": "h", "domain": "hue", "disabled": False}],
                 integrations={"hue": {"name": "Philips Hue", "iot_class": "local_push"},
                               "homekit_controller": {"name": "HomeKit Device", "iot_class": "local_push"}})
    node = next(n for n in build(snap, OPTS)["nodes"] if n["id"] == "grp_hue")
    assert [m["name"] for m in node["members"]] == ["Desk light", "Kitchen light"]
    assert node["shared"] == 1 and node["members"][1]["also"] == ["HomeKit Device"]
    assert "also appear in another integration: Kitchen light (HomeKit Device)" in node["info"]


def test_webhooks_list_masks_ids():
    auto = {"entity_id": "automation.gate", "name": "Gate", "enabled": True,
            "config": {"triggers": [{"trigger": "webhook", "webhook_id": "gatehook-123456"}], "actions": []}}
    ext = {"cloud": {"logged_in": True, "remote": False, "alexa": False, "google": False, "cloudhooks": 1,
                     "cloudhook_ids": ["gatehook-123456"]},
           "webhooks": [{"id": "gatehook-123456", "domain": "automation", "name": "Gate", "local_only": False},
                        {"id": "appxyz-999999", "domain": "mobile_app", "name": "Phone", "local_only": True},
                        {"id": "other-777777", "domain": "esphome", "name": None, "local_only": False}]}
    snap = _snap(automations=[auto], external=ext, entries=[{"entry_id": "c", "domain": "cloud", "disabled": False}],
                 integrations={"esphome": {"name": "ESPHome"}}, nodered=parse_flows(FLOWS))
    out = build(snap, OPTS)
    items = out["security"]["webhooks"]["items"]
    by_id = {h["id"]: h for h in items}
    assert by_id["gate…"]["scope"] == "cloud" and by_id["gate…"]["source"] == "Automation Gate"
    assert by_id["appx…"]["scope"] == "local"
    assert by_id["othe…"]["scope"] == "open" and "ESPHome" in by_id["othe…"]["source"]
    assert by_id["/ping"]["scope"] == "nodered"
    assert items[0]["scope"] == "cloud"
    text = json.dumps(out)
    assert "123456" not in text and "999999" not in text and "abcd1234secret" not in text


def test_examples_start_from_entities_in_use():
    devs = [_dev("d1", "Aaa light", "mqtt"), _dev("d2", "Zzz light", "mqtt")]
    ents = [_ent("light.aaa", "d1", "mqtt"), _ent("light.zzz", "d2", "mqtt")]
    auto = {"entity_id": "automation.z", "name": "Z", "enabled": True,
            "config": {"triggers": [{"trigger": "state", "entity_id": "light.zzz"}], "actions": []}}
    snap = _snap(devices=devs, entities=ents, automations=[auto],
                 entries=[{"entry_id": "m", "domain": "mqtt", "disabled": False}],
                 integrations={"mqtt": {"name": "MQTT", "iot_class": "local_push"}})
    titles = [s["title"] for s in build(snap, {**OPTS, "max_gestures": 1})["scenarios"] if s["group"] == "gesti"]
    assert "Zzz light" in titles[0]
    assert "Aaa light" in build(_snap(devices=devs, entities=ents, entries=snap["entries"], integrations=snap["integrations"]),
                                {**OPTS, "max_gestures": 1})["scenarios"][0]["title"]


async def test_fetch_flows_reads_only_flows(hass, aioclient_mock):
    aioclient_mock.get("http://nr.local:1880/flows", json=FLOWS)
    assert await async_fetch_flows(hass, "http://nr.local:1880/") == FLOWS
    assert [m for m, *_ in aioclient_mock.mock_calls] == ["GET"]


async def test_fetch_flows_with_login_revokes_token(hass, aioclient_mock):
    aioclient_mock.post("http://nr.local:1880/auth/token", json={"access_token": "tok"})
    aioclient_mock.get("http://nr.local:1880/flows", json=FLOWS)
    aioclient_mock.post("http://nr.local:1880/auth/revoke", json={})
    assert await async_fetch_flows(hass, "http://nr.local:1880", "me", "pw") == FLOWS
    calls = [(m, str(u)) for m, u, *_ in aioclient_mock.mock_calls]
    assert calls[0][1].endswith("/auth/token") and calls[-1][1].endswith("/auth/revoke")
    assert aioclient_mock.mock_calls[1][3]["Authorization"] == "Bearer tok"


@pytest.mark.parametrize("status,reason", [(401, "login"), (403, "login"), (500, "status")])
async def test_fetch_flows_errors(hass, aioclient_mock, status, reason):
    aioclient_mock.get("http://nr.local:1880/flows", status=status)
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows(hass, "http://nr.local:1880")
    assert err.value.reason == reason


async def test_fetch_flows_unreachable_and_bad_answer(hass, aioclient_mock):
    aioclient_mock.get("http://nr.local:1880/flows", exc=OSError("down"))
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows(hass, "http://nr.local:1880")
    assert err.value.reason == "unreachable"
    aioclient_mock.clear_requests()
    aioclient_mock.get("http://nr.local:1880/flows", text="<html>")
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows(hass, "http://nr.local:1880")
    assert err.value.reason == "page"


async def test_options_step_checks_and_keeps_credentials_out_of_export(hass, aioclient_mock):
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={"objects": [{"id": "router", "name": "R", "kind": "router"}],
                                                             "ha_link": "router", "wifi": "router"})
    entry.add_to_hass(hass)
    aioclient_mock.get("http://nr.local:1880/flows", json=FLOWS)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "nodered"})
    assert result["step_id"] == "nodered"
    bad = await hass.config_entries.options.async_configure(result["flow_id"], {"nodered_url": "http://u:p@nr.local"})
    assert bad["errors"] == {"nodered_url": "invalid_url"}
    done = await hass.config_entries.options.async_configure(
        result["flow_id"], {"nodered_url": "http://nr.local:1880/", "nodered_user": "", "nodered_password": ""})
    assert done["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert entry.options["nodered_url"] == "http://nr.local:1880"
    # the exported settings carry no Node-RED address or password
    from custom_components.home_flow_explorer.const import TRANSFER_KEYS
    assert not any(k.startswith("nodered") for k in TRANSFER_KEYS)
    # an empty address turns the reading off
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "nodered"})
    off = await hass.config_entries.options.async_configure(result["flow_id"], {"nodered_url": ""})
    assert off["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY and "nodered_url" not in entry.options


async def test_options_step_reports_unreachable(hass, aioclient_mock):
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={"objects": [{"id": "router", "name": "R", "kind": "router"}]})
    entry.add_to_hass(hass)
    aioclient_mock.get("http://nr.local:1880/flows", exc=OSError("down"))
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "nodered"})
    res = await hass.config_entries.options.async_configure(result["flow_id"], {"nodered_url": "http://nr.local:1880"})
    assert res["errors"] == {"base": "nodered_unreachable"}


async def test_export_includes_node_red_and_caches_the_read(hass, aioclient_mock):
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={
        "objects": [{"id": "router", "name": "R", "kind": "router"}], "ha_link": "router", "wifi": "router",
        "nodered_url": "http://nr.local:1880"})
    entry.add_to_hass(hass)
    aioclient_mock.get("http://nr.local:1880/flows", json=FLOWS)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    out = await hass.services.async_call(DOMAIN, "export", {}, blocking=True, return_response=True)
    assert any(s["group"] == "nodered" for s in out["scenarios"])
    assert any(n["id"] == "nodered" for n in out["nodes"])
    assert aioclient_mock.call_count == 1  # the sensors and the export share one read


def _nr_flow(*nodes):
    """The scenario of one chain: an inject node wired to `nodes`, one after the other."""
    raw = [{"id": "t", "type": "tab", "label": "T"}, {"id": "i", "z": "t", "type": "inject", "wires": [["n0"]]}]
    raw += [{"id": f"n{k}", "z": "t", "wires": [[f"n{k + 1}"]], **n} for k, n in enumerate(nodes)]
    snap = _snap(devices=[_dev("l", "Lamp", "shelly")], entities=[_ent("light.lamp", "l", "shelly")], nodered=parse_flows(raw),
                 integrations={"shelly": {"name": "Shelly", "iot_class": "local_push"}})
    out = build(snap, {**OPTS, "nodered_url": "http://192.0.2.1:1880"})
    return next(s for s in out["scenarios"] if s["group"] == "nodered")


def test_current_call_service_nodes_are_read():
    s = _nr_flow({"type": "api-call-service", "action": "light.turn_on", "entityId": ["light.lamp"]})
    assert s["offline"] == "Works without internet."
    assert {st["certainty"] for st in s["steps"]} == {"read"}


def test_what_node_red_hides_is_not_promised():
    for node in ({"type": "function"}, {"type": "api-call-service", "action": "light.turn_on", "areaId": ["kitchen"]},
                 {"type": "api-call-service", "action": "script.night"},
                 {"type": "api-call-service", "domain": "{{msg.d}}", "service": "x"}):
        s = _nr_flow({"type": "api-call-service", "action": "light.turn_on", "entityId": ["light.lamp"]}, node)
        assert "not known" in s["offline"], node
        assert "unread" in {st["certainty"] for st in s["steps"]}, node


async def test_fetch_flows_basic_login_when_there_is_no_token_endpoint(hass, aioclient_mock):
    aioclient_mock.post("http://nr.local:1880/auth/token", status=401)
    aioclient_mock.get("http://nr.local:1880/flows", json=FLOWS)
    assert await async_fetch_flows(hass, "http://nr.local:1880", "me", "pw") == FLOWS
    assert aioclient_mock.mock_calls[-1][3]["Authorization"] == "Basic bWU6cHc="
    assert [m for m, *_ in aioclient_mock.mock_calls] == ["POST", "GET"]


async def test_fetch_flows_wrong_login_still_says_login(hass, aioclient_mock):
    aioclient_mock.post("http://nr.local:1880/auth/token", status=401)
    aioclient_mock.get("http://nr.local:1880/flows", status=401)
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows(hass, "http://nr.local:1880", "me", "bad")
    assert err.value.reason == "login"


async def test_fetch_flows_plain_http_to_a_tls_port(hass, aioclient_mock):
    aioclient_mock.get("http://nr.local:1880/flows", status=400)
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows(hass, "http://nr.local:1880")
    assert err.value.reason == "plain_http"
    aioclient_mock.clear_requests()
    aioclient_mock.get("https://nr.local:1880/flows", status=400)
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows(hass, "https://nr.local:1880")
    assert err.value.reason == "status"


async def test_fetch_flows_certificate_error_and_opt_out(hass, aioclient_mock):
    class SSLCertVerificationError(Exception):
        pass

    aioclient_mock.get("https://nr.local:1880/flows", exc=SSLCertVerificationError("no match"))
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows(hass, "https://nr.local:1880")
    assert err.value.reason == "tls"
    aioclient_mock.clear_requests()
    aioclient_mock.get("https://nr.local:1880/flows", json=FLOWS)
    assert await async_fetch_flows(hass, "https://nr.local:1880", verify_tls=False) == FLOWS


def test_basic_header_matches_base64():
    import base64
    from custom_components.home_flow_explorer.nodered import _basic
    for u, p in [("me", "pw"), ("a", "b"), ("", "")]:
        assert _basic(u, p) == "Basic " + base64.b64encode(f"{u}:{p}".encode()).decode()
    # accented letters go as Latin-1, which is how the Supervisor reads them; what Latin-1 cannot hold falls back to UTF-8
    assert _basic("user", "pässwörd:x") == "Basic " + base64.b64encode("user:pässwörd:x".encode("latin-1")).decode()
    assert _basic("user", "pw€") == "Basic " + base64.b64encode("user:pw€".encode()).decode()


async def test_fetch_flows_token_page_or_redirect_falls_back_to_basic(hass, aioclient_mock):
    aioclient_mock.post("http://nr.local:1880/auth/token", text="<html>login</html>")
    aioclient_mock.get("http://nr.local:1880/flows", json=FLOWS)
    assert await async_fetch_flows(hass, "http://nr.local:1880", "me", "pw") == FLOWS
    assert aioclient_mock.mock_calls[-1][3]["Authorization"] == "Basic bWU6cHc="
    aioclient_mock.clear_requests()
    aioclient_mock.post("http://nr.local:1880/auth/token", status=302, headers={"Location": "/login"})
    aioclient_mock.get("http://nr.local:1880/flows", json=FLOWS)
    assert await async_fetch_flows(hass, "http://nr.local:1880", "me", "pw") == FLOWS


async def test_fetch_flows_redirect_is_login_and_page_is_page(hass, aioclient_mock):
    aioclient_mock.get("http://nr.local:1880/flows", status=302, headers={"Location": "/login"})
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows(hass, "http://nr.local:1880")
    assert err.value.reason == "login"
    aioclient_mock.clear_requests()
    aioclient_mock.get("http://nr.local:1880/flows", text="<!DOCTYPE html><html></html>", headers={"Content-Type": "text/html"})
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows(hass, "http://nr.local:1880")
    assert err.value.reason == "page"


async def test_fetch_flows_json_that_is_not_flows_is_format(hass, aioclient_mock):
    aioclient_mock.get("http://nr.local:1880/flows", json={"nope": 1})
    with pytest.raises(NodeRedError):
        parse_flows(await async_fetch_flows(hass, "http://nr.local:1880"))


@pytest.mark.enable_socket
async def test_fetch_flows_reads_a_large_answer_to_the_end(hass, socket_enabled):
    from aiohttp import web
    from aiohttp.test_utils import TestServer
    from custom_components.home_flow_explorer import nodered

    big = [{"id": f"n{i}", "type": "inject", "z": "t", "name": "x" * 200, "wires": [[]]} for i in range(8000)] + [
        {"id": "t", "type": "tab", "label": "Big"}]
    body = json.dumps(big)
    assert len(body) > 1_500_000

    async def flows(request):
        resp = web.StreamResponse(headers={"Content-Type": "application/json"})
        await resp.prepare(request)
        data = body.encode()
        for i in range(0, len(data), 20000):  # slow chunks: a single read() would stop early
            await resp.write(data[i:i + 20000])
            await asyncio.sleep(0)
        return resp

    app = web.Application()
    app.router.add_get("/flows", flows)
    server = TestServer(app)
    await server.start_server()
    try:
        got = await nodered.async_fetch_flows(hass, str(server.make_url("")).rstrip("/"))
    finally:
        await server.close()
    assert len(got) == len(big)


async def test_cached_read_is_not_reused_after_the_password_changes(hass, aioclient_mock):
    from custom_components.home_flow_explorer.collect import async_nodered
    aioclient_mock.post("http://nr.local:1880/auth/token", status=401)
    aioclient_mock.get("http://nr.local:1880/flows", status=401)
    base = {"nodered_url": "http://nr.local:1880", "nodered_user": "me"}
    assert (await async_nodered(hass, {**base, "nodered_password": "bad"}))["error"] == "login"
    aioclient_mock.clear_requests()
    aioclient_mock.get("http://nr.local:1880/flows", json=FLOWS)
    assert "error" not in await async_nodered(hass, {**base, "nodered_password": "good"})


# --- the Supervisor's Node-RED app, read through ingress ---------------------------------------------------------

APP_BASE = "http://supervisor"
APP_INFO = {"a0d7b954_nodered": {"state": "started", "ingress_entry": "/api/hassio_ingress/tok_en-1"}}


@pytest.fixture
def app(hass, aioclient_mock, monkeypatch):
    from custom_components.home_flow_explorer import nodered
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    import copy

    info = copy.deepcopy(APP_INFO)
    monkeypatch.setattr("homeassistant.components.hassio.get_addons_info", lambda _h: info, raising=False)
    monkeypatch.setattr(nodered, "_supervisor", lambda h: (async_get_clientsession(h), APP_BASE, {"Authorization": "Bearer core"}))
    aioclient_mock.post(f"{APP_BASE}/ingress/session", json={"result": "ok", "data": {"session": "sess1"}})
    aioclient_mock.get(f"{APP_BASE}/ingress/tok_en-1/flows", json=FLOWS)
    return info


async def test_app_flows_are_read_with_the_session_cookie_and_no_token(hass, aioclient_mock, app):
    from custom_components.home_flow_explorer.nodered import async_fetch_flows_app

    assert await async_fetch_flows_app(hass, "user1") == FLOWS
    post, get = aioclient_mock.mock_calls
    assert post[2] == {"user_id": "user1"}
    assert get[3].get("Authorization") is None
    # the session is kept: a second read opens none
    await async_fetch_flows_app(hass, "user1")
    assert [m for m, *_ in aioclient_mock.mock_calls].count("POST") == 1


async def test_app_session_is_renewed_once_on_401(hass, aioclient_mock, app):
    from custom_components.home_flow_explorer.nodered import async_fetch_flows_app

    await async_fetch_flows_app(hass, "user1")
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{APP_BASE}/ingress/session", json={"data": {"session": "sess2"}})
    aioclient_mock.get(f"{APP_BASE}/ingress/tok_en-1/flows", status=401)
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows_app(hass, "user1")
    assert err.value.reason == "login"
    assert [m for m, *_ in aioclient_mock.mock_calls] == ["GET", "POST", "GET"]


@pytest.mark.parametrize("status,reason", [(403, "forbidden"), (502, "not_running"), (503, "not_running"), (500, "status")])
async def test_app_errors(hass, aioclient_mock, app, status, reason):
    from custom_components.home_flow_explorer.nodered import async_fetch_flows_app

    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{APP_BASE}/ingress/session", json={"data": {"session": "s"}})
    aioclient_mock.get(f"{APP_BASE}/ingress/tok_en-1/flows", status=status)
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows_app(hass, "u")
    assert err.value.reason == reason


async def test_app_page_and_bad_json_and_no_session(hass, aioclient_mock, app):
    from custom_components.home_flow_explorer.nodered import async_fetch_flows_app

    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{APP_BASE}/ingress/session", json={"data": {"session": "s"}})
    aioclient_mock.get(f"{APP_BASE}/ingress/tok_en-1/flows", text="<html>")
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows_app(hass, "u")
    assert err.value.reason == "page"
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{APP_BASE}/ingress/session", status=400)
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows_app(hass, "other")
    assert err.value.reason == "session"


async def test_app_not_installed_or_stopped(hass, aioclient_mock, app):
    from custom_components.home_flow_explorer.nodered import async_fetch_flows_app

    app["a0d7b954_nodered"]["state"] = "stopped"
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows_app(hass, "u")
    assert err.value.reason == "not_running"
    app.clear()
    with pytest.raises(NodeRedError) as err:
        await async_fetch_flows_app(hass, "u")
    assert err.value.reason == "no_app"
    assert not aioclient_mock.mock_calls


async def test_app_is_read_as_the_owner_else_the_first_administrator(hass, monkeypatch):
    from types import SimpleNamespace as U

    from custom_components.home_flow_explorer.nodered import pick_user_id

    assert await pick_user_id(hass) is None
    owner = await hass.auth.async_create_user("Owner", group_ids=["system-admin"])  # the first user is the owner
    await hass.auth.async_create_user("Other admin", group_ids=["system-admin"])
    assert await pick_user_id(hass) == owner.id

    def users(**kw):
        return U(id=kw["id"], is_active=kw.get("active", True), system_generated=kw.get("system", False),
                 is_owner=False, is_admin=kw.get("admin", False))

    async def fake():
        return [users(id="kid"), users(id="sys", admin=True, system=True), users(id="off", admin=True, active=False),
                users(id="adm", admin=True)]

    monkeypatch.setattr(hass.auth, "async_get_users", fake)
    assert await pick_user_id(hass) == "adm"  # an ordinary user would get a 403 from the app


async def test_collect_reads_the_app_without_an_address_and_the_address_wins(hass, aioclient_mock, app):
    from custom_components.home_flow_explorer.collect import async_nodered

    await hass.auth.async_create_user("Admin", group_ids=["system-admin"])
    res = await async_nodered(hass, {})
    assert res and res["chains"]
    assert await async_nodered(hass, {"nodered_app": False}) is None
    aioclient_mock.clear_requests()
    aioclient_mock.get("http://nr.local:1880/flows", json=FLOWS)
    res = await async_nodered(hass, {"nodered_url": "http://nr.local:1880"})
    assert res and res["chains"]
    assert all("ingress" not in str(u) for _m, u, *_ in aioclient_mock.mock_calls)


async def test_collect_app_without_a_user_says_session(hass, aioclient_mock, app):
    from custom_components.home_flow_explorer.collect import async_nodered

    assert (await async_nodered(hass, {})) == {"error": "session"}


async def test_supervisor_fallback_uses_the_environment_of_older_core(hass, monkeypatch):
    from custom_components.home_flow_explorer import nodered

    monkeypatch.setenv("SUPERVISOR", "172.30.32.2")
    monkeypatch.setenv("SUPERVISOR_TOKEN", "t")
    try:
        from homeassistant.components.hassio.handler import get_supervisor_connection  # noqa: F401
    except ImportError:
        _s, base, headers = nodered._supervisor(hass)
        assert base == "http://172.30.32.2" and headers == {"Authorization": "Bearer t"}
        monkeypatch.delenv("SUPERVISOR")
        with pytest.raises(NodeRedError) as err:
            nodered._supervisor(hass)
        assert err.value.reason == "no_app"


async def test_options_step_reads_the_app_when_the_address_is_empty(hass, aioclient_mock, app):
    assert await async_setup_component(hass, "http", {})
    await hass.auth.async_create_user("Admin", group_ids=["system-admin"])
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={"objects": [{"id": "router", "name": "R", "kind": "router"}],
                                                             "ha_link": "router", "wifi": "router"})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "nodered"})
    done = await hass.config_entries.options.async_configure(result["flow_id"], {"nodered_url": ""})
    assert done["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert entry.options["nodered_app"] is True and "nodered_url" not in entry.options
    # a stopped app is said so, and nothing is saved
    app["a0d7b954_nodered"]["state"] = "stopped"
    aioclient_mock.clear_requests()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "nodered"})
    bad = await hass.config_entries.options.async_configure(result["flow_id"], {"nodered_url": ""})
    assert bad["errors"] == {"base": "nodered_app_not_running"}
    # with the option off nothing is read
    off = await hass.config_entries.options.async_configure(result["flow_id"], {"nodered_url": "", "nodered_app": False})
    assert off["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY and entry.options["nodered_app"] is False
