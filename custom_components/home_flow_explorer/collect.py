"""Read Home Assistant's registries into the plain snapshot graph.build() expects."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.loader import async_get_integrations
from homeassistant.util import dt as dt_util

from .const import CONF_NODERED_APP, CONF_NODERED_NO_TLS_CHECK, CONF_NODERED_PASSWORD, CONF_NODERED_URL, CONF_NODERED_USER, DOMAIN
from .nodered import NodeRedError, async_fetch_flows, async_fetch_flows_app, find_app, parse_flows, pick_user_id

_LOGGER = logging.getLogger(__name__)


NODERED_CACHE_SECONDS = 60


async def async_nodered(hass: HomeAssistant, opts: dict[str, Any]) -> dict[str, Any] | None:
    """Node-RED chains, or None when there is nothing to read. A failure comes back as {"error": reason}.

    With an address, that address is read. Without one, the Supervisor's Node-RED app is read through
    ingress (as the owner, or the first administrator) unless the option is off or the app is not installed.
    The result is kept for a minute: the map and the sensors can ask in quick succession.
    """
    url = (opts.get(CONF_NODERED_URL) or "").strip()
    use_app = not url and opts.get(CONF_NODERED_APP, True) and find_app(hass) is not None
    if not url and not use_app:
        return None
    key = ("app" if use_app else url, opts.get(CONF_NODERED_USER) or "", opts.get(CONF_NODERED_PASSWORD) or "", bool(opts.get(CONF_NODERED_NO_TLS_CHECK)))
    cache = hass.data.setdefault(f"{DOMAIN}_nodered", {})
    hit = cache.get("hit")
    now = dt_util.utcnow()
    if hit and hit[0] == key and (now - hit[1]).total_seconds() < NODERED_CACHE_SECONDS:
        return hit[2]
    try:
        if use_app:
            user_id = await pick_user_id(hass)
            if not user_id:
                raise NodeRedError("session")
            raw = await async_fetch_flows_app(hass, user_id)
        else:
            raw = await async_fetch_flows(hass, url, opts.get(CONF_NODERED_USER) or "", opts.get(CONF_NODERED_PASSWORD) or "",
                                        verify_tls=not opts.get(CONF_NODERED_NO_TLS_CHECK))
        result: dict[str, Any] = parse_flows(raw)
    except NodeRedError as err:
        result = {"error": err.reason}
    except Exception:  # noqa: BLE001 - a flow the parser did not expect must not break the map
        _LOGGER.debug("Node-RED flows not readable", exc_info=True)
        result = {"error": "format"}
    cache["hit"] = (key, now, result)
    return result


async def async_snapshot(hass: HomeAssistant, opts: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return devices, entities, integrations and automations as plain data."""
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)
    entries = hass.config_entries.async_entries()
    entry_domain = {e.entry_id: e.domain for e in entries}

    domains = {e.domain for e in entries}
    integrations: dict[str, dict] = {}
    try:
        loaded = await async_get_integrations(hass, domains)
    except Exception:  # noqa: BLE001 - a broken custom integration must not break the map
        loaded = {}
    for dom, integ in loaded.items():
        if isinstance(integ, Exception):
            continue
        integrations[dom] = {
            "name": getattr(integ, "name", dom),
            "iot_class": getattr(integ, "iot_class", None),
            "type": getattr(integ, "integration_type", None),
        }

    devices = []
    host_label = None
    for d in _device_entries(dev_reg):
        entry_id = _device_entry_id(d)
        ident = [list(i) for i in d.identifiers]
        if ident and ident[0][0] == "hassio" and ident[0][1] == "OS":
            host_label = d.model or d.name
        devices.append({
            "id": d.id,
            "name": d.name_by_user or d.name or "",
            "domain": entry_domain.get(entry_id),
            "via": d.via_device_id,
            "identifiers": ident,
            "manufacturer": d.manufacturer,
            "model": d.model,
            "entry_type": d.entry_type.value if d.entry_type else None,
            "disabled": d.disabled_by is not None,
            "area": d.area_id,
            "domains": sorted({entry_domain[i] for i in _device_entry_ids(d) if i in entry_domain}),
        })

    entities = []
    for e in ent_reg.entities.values():
        entities.append({
            "entity_id": e.entity_id,
            "device_id": e.device_id,
            "platform": e.platform,
            "name": e.name or e.original_name,
            "entity_category": e.entity_category.value if e.entity_category else None,
            "disabled": e.disabled_by is not None,
            "device_class": e.device_class or e.original_device_class,
        })

    automations = []
    component = hass.data.get("automation")
    for ent in list(getattr(component, "entities", []) or []):
        cfg = getattr(ent, "raw_config", None)
        if not isinstance(cfg, dict):
            continue
        state = hass.states.get(ent.entity_id)
        automations.append({
            "entity_id": ent.entity_id,
            "name": (state.attributes.get("friendly_name") if state else None) or cfg.get("alias") or ent.entity_id,
            "enabled": state is None or state.state != "off",
            "config": cfg,
        })

    return {
        "external": _external(hass, [e["entity_id"] for e in entities if not e["disabled"]]),
        "language": hass.config.language,
        "host_label": host_label,
        "virtualization": _virtualization(hass),
        "apps": _apps(hass),
        "integrations": integrations,
        "entries": [{"entry_id": e.entry_id, "domain": e.domain, "disabled": e.disabled_by is not None} for e in entries],
        "devices": devices,
        "entities": entities,
        "automations": automations,
        "nodered": await async_nodered(hass, opts or {}),
    }


async def async_choices(hass: HomeAssistant) -> dict[str, Any]:
    """Data the setup and options forms need: integrations with devices, APs found, automations."""
    from .graph import IGNORE_DOMAINS, NETWORK_DOMAINS  # pylint: disable=import-outside-toplevel

    snap = await async_snapshot(hass)
    counts: dict[str, int] = {}
    aps: list[tuple[str, str]] = []
    for d in snap["devices"]:
        dom = d["domain"]
        if not dom or d["disabled"] or d["entry_type"] == "service":
            continue
        if dom in NETWORK_DOMAINS and not d["via"]:
            aps.append((d["id"], d["name"] or d["model"] or dom))
        if dom in IGNORE_DOMAINS:
            continue
        counts[dom] = counts.get(dom, 0) + 1
    names = {k: v.get("name") or k for k, v in snap["integrations"].items()}
    return {
        "integrations": sorted(((dom, f"{names.get(dom, dom)} ({n})") for dom, n in counts.items() if n),
                               key=lambda x: x[1].lower()),
        "aps": aps,
        "automations": sorted(((a["entity_id"], a["name"]) for a in snap["automations"]), key=lambda x: x[1].lower()),
        "host_label": snap["host_label"],
        "host_suggestion": suggest_host_label(snap),
        "language": snap["language"],
    }


def suggest_host_label(snap: dict[str, Any]) -> str:
    """A name for the machine box: Proxmox when the Supervisor says the host is a KVM guest, else what HA reports."""
    if str(snap.get("virtualization") or "").lower() == "kvm":
        return "Proxmox · VM HAOS"
    return snap.get("host_label") or ""


def _virtualization(hass: HomeAssistant) -> str | None:
    """`virtualization` from the Supervisor's host info (empty on bare metal)."""
    try:
        from homeassistant.components.hassio import get_host_info

        return (get_host_info(hass) or {}).get("virtualization") or None
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Host info not readable", exc_info=True)
        return None


# Supervisor apps recognised by slug, and the name shown for them.
KNOWN_APPS = (("adguard", "AdGuard Home"), ("nodered", "Node-RED"), ("node-red", "Node-RED"),
              ("tailscale", "Tailscale"), ("mosquitto", "Mosquitto"))


def _apps(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Known Supervisor apps that are installed, with whether they are running."""
    out: list[dict[str, Any]] = []
    try:
        from homeassistant.components.hassio import get_addons_info

        for slug, info in (get_addons_info(hass) or {}).items():
            low = slug.lower().replace("_", "")
            for key, name in KNOWN_APPS:
                if key.replace("-", "") in low.replace("-", ""):
                    out.append({"slug": slug, "name": name, "started": (info or {}).get("state") in (None, "started")})
                    break
    except Exception:  # noqa: BLE001
        _LOGGER.debug("App list not readable", exc_info=True)
    return out


def _device_entries(dev_reg) -> list:
    """Device entries on any Core version: newer registries iterate entries, older ones are mappings."""
    items = list(dev_reg.devices)
    if items and isinstance(items[0], str):
        return list(dev_reg.devices.values())
    return items


def _device_entry_ids(d) -> set[str]:
    """Every config entry of a device: config_entries where it still exists, else config_entry_id."""
    ids = set(getattr(d, "config_entries", None) or ())
    for attr in ("config_entry_id", "primary_config_entry"):
        try:
            val = object.__getattribute__(d, attr)
        except AttributeError:
            continue
        if val:
            ids.add(val)
    return ids


def _device_entry_id(d) -> str | None:
    """The device's config entry: config_entry_id on newer Core, primary_config_entry before it."""
    for attr in ("config_entry_id", "primary_config_entry"):
        try:
            val = object.__getattribute__(d, attr)
        except AttributeError:
            continue
        if val:
            return val
    entries = getattr(d, "config_entries", None)
    return next(iter(entries), None) if entries else None


# Add-ons that open a channel to the outside on purpose (slug fragments).
EXTERNAL_ADDONS = (
    "tailscale", "cloudflared", "zerotier", "wireguard", "ngrok", "duckdns", "letsencrypt",
    "nginx_proxy", "npm", "remote", "frp", "openvpn", "teleport", "pangolin", "newt",
)


def _external(hass: HomeAssistant, entity_ids: list[str]) -> dict[str, Any]:
    """What Home Assistant itself sends outside: Nabu Casa, voice exposure, backups, analytics, add-ons.

    Every read is guarded: these are other integrations' internals and change between versions.
    """
    out: dict[str, Any] = {"cloud": None, "exposed": {}, "backup_agents": [], "analytics": None,
                           "addons": [], "external_url": None, "webhooks": []}
    # Nabu Casa
    try:
        cloud = hass.data.get("cloud")
        if cloud is not None:
            prefs = cloud.client.prefs
            out["cloud"] = {
                "logged_in": bool(getattr(cloud, "is_logged_in", False)),
                "remote": bool(getattr(prefs, "remote_enabled", False)),
                "alexa": bool(getattr(prefs, "alexa_enabled", False)),
                "google": bool(getattr(prefs, "google_enabled", False)),
                "cloudhooks": len(getattr(prefs, "cloudhooks", None) or {}),
                "cloudhook_ids": [k for k in (getattr(prefs, "cloudhooks", None) or {}) if isinstance(k, str)],
            }
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Nabu Casa preferences not readable", exc_info=True)
    # webhooks registered in Home Assistant: id, who registered it, whether it is local only
    try:
        hooks = []
        for wid, info in (hass.data.get("webhook") or {}).items():
            if isinstance(wid, str) and isinstance(info, dict):
                hooks.append({"id": wid, "domain": info.get("domain"), "name": info.get("name"),
                              "local_only": bool(info.get("local_only"))})
        out["webhooks"] = hooks
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Webhooks not readable", exc_info=True)
    # entities exposed to voice assistants
    try:
        from homeassistant.components.homeassistant.exposed_entities import async_should_expose

        for assistant in ("cloud.alexa", "cloud.google_assistant", "conversation"):
            out["exposed"][assistant] = [eid for eid in entity_ids if async_should_expose(hass, assistant, eid)]
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Exposed entities not readable", exc_info=True)
    # automatic backups and where they go
    try:
        manager = hass.data.get("backup")
        agents = list(manager.config.data.create_backup.agent_ids) if manager is not None else []
        out["backup_agents"] = [a for a in agents if a and not a.startswith(("backup.", "hassio."))]
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Backup configuration not readable", exc_info=True)
    # anonymous statistics
    try:
        analytics = hass.data.get("analytics")
        if analytics is not None:
            out["analytics"] = {k: bool(v) for k, v in analytics.preferences.items()}
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Analytics preferences not readable", exc_info=True)
    # add-ons that talk to the outside
    try:
        from homeassistant.components.hassio import get_addons_info

        for slug, info in (get_addons_info(hass) or {}).items():
            low = slug.lower()
            if any(k in low for k in EXTERNAL_ADDONS):
                out["addons"].append({"slug": slug, "name": (info or {}).get("name") or slug,
                                      "started": (info or {}).get("state") in (None, "started")})
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Add-on list not readable", exc_info=True)
    try:
        out["external_url"] = hass.config.external_url
    except Exception:  # noqa: BLE001
        pass
    return out
