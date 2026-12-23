"""Home Flow Explorer: a map of how messages travel through your home."""

from __future__ import annotations

from datetime import timedelta
import logging
from pathlib import Path

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .collect import async_snapshot
from .const import CARD_FILE, CONF_LAYOUT, DOMAIN, URL_BASE, VERSION
from .graph import build
from .layout import clean_layout
from .mask import mask_export

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = ["sensor", "binary_sensor"]
SCAN_INTERVAL = timedelta(minutes=30)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the card, register the websocket command and the export action."""
    www = Path(__file__).parent / "www"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(URL_BASE, str(www), cache_headers=False)]
    )
    add_extra_js_url(hass, f"{URL_BASE}/{CARD_FILE}?v={VERSION}")
    websocket_api.async_register_command(hass, ws_graph)
    websocket_api.async_register_command(hass, ws_save_layout)

    async def export(call: ServiceCall) -> ServiceResponse:
        if call.context.user_id:
            user = await hass.auth.async_get_user(call.context.user_id)
            if user is None or not user.is_admin:
                raise Unauthorized()
        entry = _entry(hass)
        if entry is None:
            raise HomeAssistantError("Home Flow Explorer is not set up")
        return await async_graph(hass, entry, masked=call.data["masked"])

    hass.services.async_register(DOMAIN, "export", export,
                                 schema=vol.Schema({vol.Optional("masked", default=True): cv.boolean}),
                                 supports_response=SupportsResponse.ONLY)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """The map is built on request; the security sensors refresh on a schedule."""

    async def _security() -> dict:
        return (await async_graph(hass, entry)).get("security") or {}

    coordinator = DataUpdateCoordinator(
        hass, _LOGGER, config_entry=entry, name=DOMAIN, update_method=_security, update_interval=SCAN_INTERVAL
    )
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    coordinator.settings = _without_layout(entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Options changed: reload, so the sensors follow the new settings.

    Moving a node on the map changes only the saved layout, which the sensors do not use.
    """
    if _without_layout(entry) == getattr(entry.runtime_data, "settings", None):
        return
    await hass.config_entries.async_reload(entry.entry_id)


def _without_layout(entry: ConfigEntry) -> dict:
    return {k: v for k, v in {**entry.data, **entry.options}.items() if k != CONF_LAYOUT}


@callback
def _entry(hass: HomeAssistant) -> ConfigEntry | None:
    entries = hass.config_entries.async_entries(DOMAIN)
    return entries[0] if entries else None


async def async_graph(hass: HomeAssistant, entry: ConfigEntry, language: str | None = None, masked: bool = False) -> dict:
    """Build the card configuration from the current registries.

    `language` is the viewer's language (the card sends it). It is used only while the
    "Text language" option is on Automatic; otherwise the option wins.
    """
    opts = {**entry.data, **entry.options}
    snap = await async_snapshot(hass, opts)
    if opts.get("language") not in ("it", "en") and language:
        opts["language"] = language[:2].lower()
    try:
        out = build(snap, opts)
        return mask_export(out, snap, opts) if masked else out
    except Exception as err:  # noqa: BLE001
        _LOGGER.exception("Could not build the map")
        raise HomeAssistantError(f"Could not build the map: {err}") from err


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/graph", vol.Optional("language"): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_graph(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Return the map for the card. Admins only: it describes the whole network."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_configured", "Home Flow Explorer is not set up")
        return
    try:
        data = await async_graph(hass, entry, msg.get("language"))
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "build_failed", str(err))
        return
    connection.send_result(msg["id"], data)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/save_layout", vol.Required("layout"): dict})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_layout(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Keep the node positions the user chose on the map. An empty layout resets them."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_configured", "Home Flow Explorer is not set up")
        return
    layout = clean_layout(msg["layout"])
    if layout is None:
        connection.send_error(msg["id"], "invalid_layout", "The layout is not valid")
        return
    options = {k: v for k, v in entry.options.items() if k != CONF_LAYOUT}
    if layout:
        options[CONF_LAYOUT] = layout
    hass.config_entries.async_update_entry(entry, options=options)
    connection.send_result(msg["id"], {"layout": layout})
