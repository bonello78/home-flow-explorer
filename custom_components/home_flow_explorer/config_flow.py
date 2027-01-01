"""Guided setup and options for Home Flow Explorer."""

from __future__ import annotations

import json
import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .collect import async_choices
from .layout import clean_layout
from .nodered import NodeRedError, async_fetch_flows, async_fetch_flows_app, find_app, parse_flows, pick_user_id, valid_url
from .const import (
    CONF_AUTOMATIONS,
    CONF_EXCLUDED,
    CONF_HA_LINK,
    CONF_HOST_LABEL,
    CONF_LANGUAGE,
    CONF_LAYOUT,
    CONF_MAX_AUTOMATIONS,
    CONF_MAX_GESTURES,
    CONF_NODERED_APP,
    CONF_NODERED_NO_TLS_CHECK,
    CONF_NODERED_PASSWORD,
    CONF_NODERED_URL,
    CONF_NODERED_USER,
    CONF_OBJECTS,
    CONF_WIFI,
    DEFAULT_MAX_AUTOMATIONS,
    DEFAULT_MAX_GESTURES,
    DOMAIN,
    MEDIA,
    OBJECT_KINDS,
    TRANSFER_KEYS,
)

LABELS = {
    "it": {
        "direct": "Cavo diretto al router", "via_switch": "Tramite uno switch",
        "wifi_router": "Wi-Fi del router", "wifi_new": "Un access point da aggiungere", "found": "rilevato",
        "kind": {"router": "Router", "access_point": "Access point", "switch": "Switch", "nas": "NAS",
                 "server": "Server", "cloud": "Servizio cloud (GitHub, Tailscale…)", "dns": "DNS esterno (DoT / DoH)",
                 "replica": "Replica di un servizio su un'altra macchina", "device": "Dispositivo", "other": "Altro"},
        "medium": {"cable": "Cavo", "wifi": "Wi-Fi", "zigbee": "Zigbee / radio", "internet": "Internet",
                   "internal": "Dentro la stessa macchina"},
        "ha": "Home Assistant", "it": "Italiano", "en": "English", "auto": "Automatica (segue Home Assistant)",
    },
    "en": {
        "direct": "Cable straight to the router", "via_switch": "Through a switch",
        "wifi_router": "The router's Wi-Fi", "wifi_new": "An access point to add", "found": "found",
        "kind": {"router": "Router", "access_point": "Access point", "switch": "Switch", "nas": "NAS",
                 "server": "Server", "cloud": "Cloud service (GitHub, Tailscale…)", "dns": "External DNS (DoT / DoH)",
                 "replica": "Replica of a service on another machine", "device": "Device", "other": "Other"},
        "medium": {"cable": "Cable", "wifi": "Wi-Fi", "zigbee": "Zigbee / radio", "internet": "Internet",
                   "internal": "Inside the same machine"},
        "ha": "Home Assistant", "it": "Italiano", "en": "English", "auto": "Automatic (follows Home Assistant)",
    },
}


def _lang(hass) -> str:
    return "it" if str(hass.config.language or "").startswith("it") else "en"


def parse_settings(text: str) -> dict[str, Any] | None:
    """Settings pasted from an export: a JSON object limited to the known keys, with the objects checked."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    out = {k: data[k] for k in TRANSFER_KEYS if k in data}
    objs = out.get(CONF_OBJECTS, [])
    if not isinstance(objs, list):
        return None
    clean = []
    for o in objs:
        if not isinstance(o, dict) or not isinstance(o.get("id"), str) or not isinstance(o.get("name"), str):
            return None
        if o.get("kind") not in OBJECT_KINDS:
            return None
        clean.append({k: v for k, v in o.items() if k in ("id", "name", "kind", "connected_to", "medium", "address", "info")
                      and isinstance(v, str)})
    if CONF_OBJECTS in out:
        out[CONF_OBJECTS] = clean
    for k in (CONF_EXCLUDED, CONF_AUTOMATIONS):
        if k in out and not (isinstance(out[k], list) and all(isinstance(x, str) for x in out[k])):
            return None
    for k in (CONF_MAX_GESTURES, CONF_MAX_AUTOMATIONS):
        if k in out and not isinstance(out[k], int):
            return None
    if CONF_LAYOUT in out:
        out[CONF_LAYOUT] = clean_layout(out[CONF_LAYOUT])
        if out[CONF_LAYOUT] is None:
            return None
    return out


def _slug(text: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_") or "obj"
    base = "obj_" + base
    out, n = base, 2
    while out in taken:
        out, n = f"{base}_{n}", n + 1
    return out


def _select(options: list[tuple[str, str]], multiple: bool = False, dropdown: bool = True) -> SelectSelector:
    return SelectSelector(SelectSelectorConfig(
        options=[SelectOptionDict(value=v, label=l) for v, l in options],
        multiple=multiple,
        mode=SelectSelectorMode.DROPDOWN if dropdown else SelectSelectorMode.LIST,
    ))


def _number(lo: int, hi: int) -> NumberSelector:
    return NumberSelector(NumberSelectorConfig(min=lo, max=hi, step=1, mode=NumberSelectorMode.BOX))


class HomeFlowExplorerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Guided setup: the network part Home Assistant cannot see, then what to show."""

    VERSION = 1

    def __init__(self) -> None:
        self._opts: dict[str, Any] = {}
        self._choices: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return HomeFlowExplorerOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        lab = LABELS[_lang(self.hass)]
        if not self._choices:
            self._choices = await async_choices(self.hass)
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get("ha_link") == "switch" and not (user_input.get("switch_name") or "").strip():
                errors["switch_name"] = "required"
            if user_input.get("wifi") == "new" and not (user_input.get("ap_name") or "").strip():
                errors["ap_name"] = "required"
            if not errors:
                objects = [{"id": "router", "name": user_input["router_name"].strip() or "Router", "kind": "router",
                            "address": (user_input.get("router_address") or "").strip()}]
                ha_link = "router"
                if user_input.get("ha_link") == "switch":
                    objects.append({"id": "switch", "name": user_input["switch_name"].strip(), "kind": "switch",
                                    "connected_to": "router", "medium": "cable"})
                    ha_link = "switch"
                wifi = user_input.get("wifi") or "router"
                if wifi == "new":
                    objects.append({"id": "ap", "name": user_input["ap_name"].strip(), "kind": "access_point",
                                    "connected_to": "router", "medium": "cable"})
                    wifi = "ap"
                self._opts = {
                    CONF_LANGUAGE: "auto",
                    CONF_OBJECTS: objects,
                    CONF_HA_LINK: ha_link,
                    CONF_WIFI: wifi,
                    CONF_HOST_LABEL: (user_input.get("host_label") or "").strip(),
                }
                return await self.async_step_scope()

        wifi_opts = [("router", lab["wifi_router"])]
        wifi_opts += [(f"auto:{did}", f"{name} ({lab['found']})") for did, name in self._choices["aps"]]
        wifi_opts.append(("new", lab["wifi_new"]))
        default_wifi = wifi_opts[1][0] if len(wifi_opts) > 2 else "router"
        schema = vol.Schema({
            vol.Required("router_name", default="Router"): TextSelector(),
            vol.Optional("router_address", default=""): TextSelector(),
            vol.Required("ha_link", default="router"): _select([("router", lab["direct"]), ("switch", lab["via_switch"])], dropdown=False),
            vol.Optional("switch_name", default=""): TextSelector(),
            vol.Required("wifi", default=default_wifi): _select(wifi_opts),
            vol.Optional("ap_name", default=""): TextSelector(),
            vol.Optional("host_label", default=self._choices.get("host_suggestion") or self._choices.get("host_label") or ""): TextSelector(),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_scope(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._opts.update({
                CONF_EXCLUDED: user_input.get(CONF_EXCLUDED, []),
                CONF_MAX_GESTURES: int(user_input.get(CONF_MAX_GESTURES, DEFAULT_MAX_GESTURES)),
                CONF_MAX_AUTOMATIONS: int(user_input.get(CONF_MAX_AUTOMATIONS, DEFAULT_MAX_AUTOMATIONS)),
                CONF_AUTOMATIONS: user_input.get(CONF_AUTOMATIONS, []),
            })
            text = (user_input.get("import_settings") or "").strip()
            if text:
                imported = parse_settings(text)
                if imported is None:
                    errors["import_settings"] = "invalid_settings"
                else:
                    self._opts = {**self._opts, **imported}
            if not errors:
                return self.async_create_entry(title="Home Flow Explorer", data={}, options=self._opts)
        schema = vol.Schema({
            vol.Optional(CONF_EXCLUDED, default=[]): _select(self._choices["integrations"], multiple=True),
            vol.Required(CONF_MAX_GESTURES, default=DEFAULT_MAX_GESTURES): _number(0, 10),
            vol.Required(CONF_MAX_AUTOMATIONS, default=DEFAULT_MAX_AUTOMATIONS): _number(0, 20),
            vol.Optional(CONF_AUTOMATIONS, default=[]): _select(self._choices["automations"], multiple=True),
            vol.Optional("import_settings", default=""): TextSelector(TextSelectorConfig(multiline=True)),
        })
        return self.async_show_form(step_id="scope", data_schema=schema, errors=errors)


class HomeFlowExplorerOptionsFlow(OptionsFlow):
    """Add, edit and remove the objects Home Assistant cannot see; change what is shown."""

    def __init__(self) -> None:
        self._opts: dict[str, Any] = {}
        self._editing: str | None = None
        self._choices: dict[str, Any] = {}

    def _load(self) -> None:
        if not self._opts:
            self._opts = {**self.config_entry.data, **self.config_entry.options}
            self._opts[CONF_OBJECTS] = [dict(o) for o in self._opts.get(CONF_OBJECTS, [])]

    @property
    def _lab(self) -> dict:
        return LABELS[_lang(self.hass)]

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._load()
        return self.async_show_menu(step_id="init", menu_options=["add_object", "ha_switch", "edit_object", "remove_object", "settings", "nodered", "transfer"])

    def _object_schema(self, obj: dict | None = None) -> vol.Schema:
        obj = obj or {}
        lab = self._lab
        targets = [(o["id"], o["name"]) for o in self._opts[CONF_OBJECTS] if o["id"] != obj.get("id")]
        targets.append(("home_assistant", lab["ha"]))
        default_target = obj.get("connected_to") or next((o["id"] for o in self._opts[CONF_OBJECTS] if o.get("kind") == "router"), "home_assistant")
        return vol.Schema({
            vol.Required("name", default=obj.get("name", "")): TextSelector(),
            vol.Required("kind", default=obj.get("kind", "access_point")): _select([(k, lab["kind"][k]) for k in OBJECT_KINDS]),
            vol.Required("connected_to", default=default_target): _select(targets),
            vol.Required("medium", default=obj.get("medium", "cable")): _select([(m, lab["medium"][m]) for m in MEDIA]),
            vol.Optional("address", default=obj.get("address", "")): TextSelector(),
            vol.Optional("info", default=obj.get("info", "")): TextSelector(),
        })

    async def async_step_add_object(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._load()
        if user_input is not None:
            taken = {o["id"] for o in self._opts[CONF_OBJECTS]}
            obj = {k: (v.strip() if isinstance(v, str) else v) for k, v in user_input.items()}
            obj["id"] = _slug(obj["name"], taken)
            self._opts[CONF_OBJECTS].append(obj)
            return self.async_create_entry(data=self._opts)
        return self.async_show_form(step_id="add_object", data_schema=self._object_schema())

    async def async_step_ha_switch(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Home Assistant sits behind a switch: add it (or update it) and point Home Assistant at it."""
        self._load()
        objs = self._opts[CONF_OBJECTS]
        current = next((o for o in objs if o["id"] == self._opts.get(CONF_HA_LINK) and o.get("kind") == "switch"), None)
        uplinks = [(o["id"], o["name"]) for o in objs if o.get("kind") in ("router", "switch", "access_point")
                   and (current is None or o["id"] != current["id"])]
        if user_input is not None:
            name = user_input["name"].strip()
            if current is None:
                current = {"id": _slug(name, {o["id"] for o in objs}), "kind": "switch", "medium": "cable"}
                objs.append(current)
            current.update({"name": name, "connected_to": user_input["connected_to"]})
            self._opts[CONF_HA_LINK] = current["id"]
            return self.async_create_entry(data=self._opts)
        default_up = (current or {}).get("connected_to") or next((o["id"] for o in objs if o.get("kind") == "router"), "router")
        schema = vol.Schema({
            vol.Required("name", default=(current or {}).get("name", "")): TextSelector(),
            vol.Required("connected_to", default=default_up): _select(uplinks or [("router", "Router")]),
        })
        return self.async_show_form(step_id="ha_switch", data_schema=schema)

    async def async_step_nodered(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Where Node-RED's admin API is. Checked on submit. An empty address reads the Supervisor's Node-RED app, if there is one."""
        self._load()
        errors: dict[str, str] = {}
        cur = self._opts
        url = cur.get(CONF_NODERED_URL) or ""
        user = cur.get(CONF_NODERED_USER) or ""
        if user_input is not None:
            url = (user_input.get(CONF_NODERED_URL) or "").strip()
            user = (user_input.get(CONF_NODERED_USER) or "").strip()
            password = user_input.get(CONF_NODERED_PASSWORD) or ""
            no_tls = bool(user_input.get(CONF_NODERED_NO_TLS_CHECK))
            app = bool(user_input.get(CONF_NODERED_APP, True))
            if not url:
                for k in (CONF_NODERED_URL, CONF_NODERED_USER, CONF_NODERED_PASSWORD, CONF_NODERED_NO_TLS_CHECK):
                    self._opts.pop(k, None)
                self._opts[CONF_NODERED_APP] = app
                if app and find_app(self.hass):
                    try:
                        user_id = await pick_user_id(self.hass)
                        if not user_id:
                            raise NodeRedError("session")
                        parse_flows(await async_fetch_flows_app(self.hass, user_id))
                    except NodeRedError as err:
                        errors["base"] = {"not_running": "nodered_app_not_running", "forbidden": "nodered_app_forbidden", "session": "nodered_app_session",
                                          "login": "nodered_app_session", "page": "nodered_page", "status": "nodered_status"}.get(err.reason, "nodered_unexpected")
                if not errors:
                    return self.async_create_entry(data=self._opts)
            elif not valid_url(url):
                errors[CONF_NODERED_URL] = "invalid_url"
            else:
                try:
                    parse_flows(await async_fetch_flows(self.hass, url, user, password, verify_tls=not no_tls))
                except NodeRedError as err:
                    errors["base"] = {"login": "nodered_login", "unreachable": "nodered_unreachable", "tls": "nodered_tls",
                                          "plain_http": "nodered_plain_http", "page": "nodered_page", "status": "nodered_status"}.get(err.reason, "nodered_unexpected")
                if not errors:
                    self._opts.update({CONF_NODERED_URL: url.rstrip("/"), CONF_NODERED_USER: user, CONF_NODERED_PASSWORD: password})
                    self._opts[CONF_NODERED_NO_TLS_CHECK] = no_tls
                    self._opts[CONF_NODERED_APP] = app
                    return self.async_create_entry(data=self._opts)
        schema = vol.Schema({
            vol.Optional(CONF_NODERED_URL, default=url): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
            vol.Optional(CONF_NODERED_USER, default=user): TextSelector(),
            vol.Optional(CONF_NODERED_PASSWORD, default=""): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            vol.Optional(CONF_NODERED_NO_TLS_CHECK, default=bool(cur.get(CONF_NODERED_NO_TLS_CHECK))): BooleanSelector(),
            vol.Optional(CONF_NODERED_APP, default=bool(cur.get(CONF_NODERED_APP, True))): BooleanSelector(),
        })
        return self.async_show_form(step_id="nodered", data_schema=schema, errors=errors)

    async def async_step_transfer(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Export: copy the text. Import: replace it with settings exported earlier and save."""
        self._load()
        errors: dict[str, str] = {}
        current = json.dumps({k: self._opts[k] for k in TRANSFER_KEYS if k in self._opts}, indent=2, ensure_ascii=False)
        if user_input is not None:
            imported = parse_settings(user_input["settings"])
            if imported is None:
                errors["settings"] = "invalid_settings"
                current = user_input["settings"]
            else:
                self._opts.update(imported)
                return self.async_create_entry(data=self._opts)
        schema = vol.Schema({vol.Required("settings", default=current): TextSelector(TextSelectorConfig(multiline=True))})
        return self.async_show_form(step_id="transfer", data_schema=schema, errors=errors)

    async def async_step_edit_object(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._load()
        if user_input is not None:
            self._editing = user_input["object"]
            return await self.async_step_edit_object_form()
        objs = [(o["id"], o["name"]) for o in self._opts[CONF_OBJECTS]]
        return self.async_show_form(step_id="edit_object", data_schema=vol.Schema({vol.Required("object"): _select(objs)}))

    async def async_step_edit_object_form(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        obj = next(o for o in self._opts[CONF_OBJECTS] if o["id"] == self._editing)
        if user_input is not None:
            obj.update({k: (v.strip() if isinstance(v, str) else v) for k, v in user_input.items()})
            return self.async_create_entry(data=self._opts)
        return self.async_show_form(step_id="edit_object_form", data_schema=self._object_schema(obj),
                                    description_placeholders={"name": obj["name"]})

    async def async_step_remove_object(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._load()
        removable = [(o["id"], o["name"]) for o in self._opts[CONF_OBJECTS] if o.get("kind") != "router"]
        if user_input is not None:
            gone = set(user_input.get("objects", []))
            self._opts[CONF_OBJECTS] = [o for o in self._opts[CONF_OBJECTS] if o["id"] not in gone]
            for o in self._opts[CONF_OBJECTS]:
                if o.get("connected_to") in gone:
                    o["connected_to"] = "router"
            if self._opts.get(CONF_HA_LINK) in gone:
                self._opts[CONF_HA_LINK] = "router"
            if self._opts.get(CONF_WIFI) in gone:
                self._opts[CONF_WIFI] = "router"
            return self.async_create_entry(data=self._opts)
        if not removable:
            return self.async_abort(reason="nothing_to_remove")
        return self.async_show_form(step_id="remove_object",
                                    data_schema=vol.Schema({vol.Optional("objects", default=[]): _select(removable, multiple=True)}))

    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._load()
        if not self._choices:
            self._choices = await async_choices(self.hass)
        lab = self._lab
        if user_input is not None:
            self._opts.update({
                CONF_LANGUAGE: user_input[CONF_LANGUAGE],
                CONF_HA_LINK: user_input[CONF_HA_LINK],
                CONF_WIFI: user_input[CONF_WIFI],
                CONF_HOST_LABEL: (user_input.get(CONF_HOST_LABEL) or "").strip(),
                CONF_EXCLUDED: user_input.get(CONF_EXCLUDED, []),
                CONF_MAX_GESTURES: int(user_input[CONF_MAX_GESTURES]),
                CONF_MAX_AUTOMATIONS: int(user_input[CONF_MAX_AUTOMATIONS]),
                CONF_AUTOMATIONS: user_input.get(CONF_AUTOMATIONS, []),
            })
            return self.async_create_entry(data=self._opts)
        objs = self._opts[CONF_OBJECTS]
        links = [(o["id"], o["name"]) for o in objs if o.get("kind") in ("router", "switch", "access_point", "server", "nas", "other")]
        wifi = [(o["id"], o["name"]) for o in objs if o.get("kind") in ("router", "access_point")]
        wifi += [(f"auto:{did}", f"{name} ({lab['found']})") for did, name in self._choices["aps"]]
        known_int = {v for v, _ in self._choices["integrations"]}
        known_aut = {v for v, _ in self._choices["automations"]}
        cur_wifi = self._opts.get(CONF_WIFI, "router")
        if cur_wifi not in {v for v, _ in wifi}:
            cur_wifi = wifi[0][0] if wifi else "router"
        schema = vol.Schema({
            vol.Required(CONF_LANGUAGE, default=self._opts.get(CONF_LANGUAGE) or "auto"): _select([("auto", lab["auto"]), ("it", lab["it"]), ("en", lab["en"])], dropdown=False),
            vol.Required(CONF_HA_LINK, default=self._opts.get(CONF_HA_LINK, "router")): _select(links or [("router", "Router")]),
            vol.Required(CONF_WIFI, default=cur_wifi): _select(wifi or [("router", "Router")]),
            vol.Optional(CONF_HOST_LABEL, default=self._opts.get(CONF_HOST_LABEL) or self._choices.get("host_suggestion") or ""): TextSelector(),
            vol.Optional(CONF_EXCLUDED, default=[x for x in self._opts.get(CONF_EXCLUDED, []) if x in known_int]): _select(self._choices["integrations"], multiple=True),
            vol.Required(CONF_MAX_GESTURES, default=self._opts.get(CONF_MAX_GESTURES, DEFAULT_MAX_GESTURES)): _number(0, 10),
            vol.Required(CONF_MAX_AUTOMATIONS, default=self._opts.get(CONF_MAX_AUTOMATIONS, DEFAULT_MAX_AUTOMATIONS)): _number(0, 20),
            vol.Optional(CONF_AUTOMATIONS, default=[x for x in self._opts.get(CONF_AUTOMATIONS, []) if x in known_aut]): _select(self._choices["automations"], multiple=True),
        })
        return self.async_show_form(step_id="settings", data_schema=schema)
