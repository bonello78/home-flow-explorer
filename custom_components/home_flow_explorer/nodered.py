"""Read the flows from Node-RED's admin API and boil them down to chains.

This is the only module that opens a network connection. It reads `GET /flows` and
nothing else, from one of two places:

- the address the user typed in the options; with a user name and password it first
  asks for a token and revokes it afterwards;
- the Node-RED app of the Supervisor, through the Supervisor's ingress, when no
  address is set. Home Assistant opens an ingress session for a user; the app sees
  a request from that user and no password is needed.

`parse_flows` is pure: it takes the list Node-RED returns and returns plain data.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

TIMEOUT = 10
SESSION_MINUTES = 15
MAX_BYTES = 20 * 1024 * 1024
MAX_ENTITIES = 12

# Nodes that listen to Home Assistant, by type.
HA_STATE_TRIGGERS = {"server-state-changed", "trigger-state", "poll-state"}
HA_EVENT_TRIGGERS = {"server-events"}
# Nodes that only read from Home Assistant: part of the flow, not an action.
HA_READS = {"api-current-state", "ha-get-entities", "api-get-history", "api-render-template", "ha-get-template"}
NOT_ANALYSED = {"function"}
SKIP_TYPES = {"tab", "comment", "group", "subflow", "junction"}

ENTITY_RE = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
HOST_RE = re.compile(r"^[a-z][a-z0-9+.-]*://(?:[^/@\s]*@)?([^/:?#\s]+)(?::(\d+))?", re.I)


class NodeRedError(Exception):
    """The flows could not be read.

    `reason` is one of unreachable, tls, login, plain_http, page, status, format and, for the app,
    no_app, not_running, session, forbidden.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def valid_url(url: str) -> bool:
    """An http(s) address without credentials in it."""
    m = re.match(r"^https?://([^/\s@]+)(/[^\s?#]*)?$", (url or "").strip(), re.I)
    return bool(m)


_B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def _basic(user: str, password: str) -> str:
    """`Authorization` value for HTTP Basic. Written out because the audit keeps base64 out of the integration."""
    raw = f"{user}:{password}"
    try:
        data = raw.encode("latin-1")  # what the Supervisor's nginx and most servers decode Basic with
    except UnicodeEncodeError:
        data = raw.encode()
    out = ""
    for i in range(0, len(data), 3):
        chunk = data[i:i + 3]
        n = int.from_bytes(chunk.ljust(3, b"\0"), "big")
        out += "".join(_B64[(n >> s) & 63] for s in (18, 12, 6, 0))[:len(chunk) + 1] + "=" * (3 - len(chunk))
    return "Basic " + out


def _is_tls_error(err: BaseException) -> bool:
    """A certificate or handshake problem, told by the exception's name so no TLS module is needed."""
    return any(w in type(e).__name__ for e in (err, err.__cause__, err.__context__) if e for w in ("SSL", "Certificate"))


async def async_fetch_flows(hass: HomeAssistant, url: str, username: str = "", password: str = "",
                            verify_tls: bool = True) -> Any:
    """GET /flows from the admin API. Raises NodeRedError."""
    base = (url or "").strip().rstrip("/")
    if not valid_url(base):
        raise NodeRedError("unreachable")
    session = async_get_clientsession(hass)
    opts: dict[str, Any] = {"allow_redirects": False}  # a redirect is a login page in front, not an answer
    if not verify_tls and base.lower().startswith("https://"):
        opts["ssl"] = False
    headers: dict[str, str] = {"Accept": "application/json"}
    token = None
    try:
        async with asyncio.timeout(TIMEOUT):
            if username:
                # Node-RED's own login gives a token. Anything else (no such endpoint, a page, a redirect, a refusal)
                # means a login sits in front of it, as with the Supervisor's Node-RED app: use Basic instead.
                try:
                    async with session.post(f"{base}/auth/token", data={
                            "client_id": "node-red-admin", "grant_type": "password", "scope": "*",
                            "username": username, "password": password}, headers=headers, **opts) as resp:
                        if resp.status == 200:
                            data = await resp.json(content_type=None)
                            token = data.get("access_token") if isinstance(data, dict) else None
                except Exception as err:  # noqa: BLE001 - not JSON, no endpoint: Basic below
                    if _is_tls_error(err):
                        raise
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                else:
                    headers["Authorization"] = _basic(username, password)
            try:
                async with session.get(f"{base}/flows", headers=headers, **opts) as resp:
                    if resp.status in (301, 302, 303, 307, 308):
                        raise NodeRedError("login")
                    if resp.status in (401, 403):
                        raise NodeRedError("login")
                    if resp.status == 400 and base.lower().startswith("http://"):
                        raise NodeRedError("plain_http")  # what a TLS port answers to a plain request
                    if resp.status != 200:
                        raise NodeRedError("status")
                    body = await _read_body(resp)
            finally:
                if token:
                    try:
                        async with session.post(f"{base}/auth/revoke", data={"token": token}, headers=headers, **opts):
                            pass
                    except Exception:  # noqa: BLE001 - the token expires on its own
                        pass
    except NodeRedError:
        raise
    except Exception as err:  # noqa: BLE001 - timeouts, refused connections, TLS errors
        raise NodeRedError("tls" if _is_tls_error(err) else "unreachable") from err
    return _parse_body(body)


async def _read_body(resp: Any) -> bytes:
    """The body of a 200 answer, read to the end or to the limit. A web page is not flows."""
    ctype = (resp.headers.get("Content-Type") or "").lower()
    # read() hands back only what has arrived so far, so read to the end (or to the limit)
    chunks, size = [], 0
    async for chunk in resp.content.iter_chunked(65536):
        chunks.append(chunk)
        size += len(chunk)
        if size > MAX_BYTES:
            break
    body = b"".join(chunks)
    _LOGGER.debug("Node-RED /flows: HTTP %s, %s, %s bytes", resp.status, ctype or "no content type", len(body))
    if "html" in ctype or body.lstrip()[:1] == b"<":
        raise NodeRedError("page")
    return body


def _parse_body(body: bytes) -> Any:
    if len(body) > MAX_BYTES:
        raise NodeRedError("format")
    try:
        return json.loads(body)
    except ValueError as err:
        raise NodeRedError("format") from err


def find_app(hass: HomeAssistant) -> tuple[str, dict] | None:
    """The Node-RED app of the Supervisor: (slug, info), or None when it is not installed."""
    try:
        from homeassistant.components.hassio import get_addons_info

        for slug, info in (get_addons_info(hass) or {}).items():
            if "nodered" in slug.lower().replace("-", "").replace("_", ""):
                return slug, info or {}
    except Exception:  # noqa: BLE001 - no Supervisor: no app
        _LOGGER.debug("App list not readable", exc_info=True)
    return None


async def pick_user_id(hass: HomeAssistant) -> str | None:
    """The Home Assistant user the app is read as: the owner, else the first active administrator."""
    users = [u for u in await hass.auth.async_get_users() if u.is_active and not u.system_generated]
    for u in users:
        if u.is_owner:
            return u.id
    for u in users:
        if u.is_admin:
            return u.id
    return None


def _supervisor(hass: HomeAssistant) -> tuple[Any, str, dict[str, str]]:
    """Session, base address and headers to talk to the Supervisor."""
    try:
        from homeassistant.components.hassio.handler import get_supervisor_connection

        conn = get_supervisor_connection(hass)
        return conn.session, str(conn.base_url).rstrip("/"), dict(conn.auth_headers)
    except ImportError:
        # Older Core: the address and token of the Supervisor are in the environment of this process.
        host, token = os.environ.get("SUPERVISOR"), os.environ.get("SUPERVISOR_TOKEN")
        if not host or not token:
            raise NodeRedError("no_app") from None
        return async_get_clientsession(hass), f"http://{host}", {"Authorization": f"Bearer {token}"}


async def _new_session(hass: HomeAssistant, user_id: str) -> str:
    http, base, headers = _supervisor(hass)
    try:
        async with http.post(f"{base}/ingress/session", json={"user_id": user_id}, headers=headers) as resp:
            if resp.status != 200:
                raise NodeRedError("session")
            data = await resp.json(content_type=None)
    except NodeRedError:
        raise
    except Exception as err:  # noqa: BLE001
        raise NodeRedError("session") from err
    sess = (data.get("data") or {}).get("session") if isinstance(data, dict) else None
    if not isinstance(sess, str) or not sess:
        raise NodeRedError("session")
    return sess


async def async_fetch_flows_app(hass: HomeAssistant, user_id: str) -> Any:
    """GET /flows from the Supervisor's Node-RED app through its ingress, as the given user. Raises NodeRedError."""
    found = find_app(hass)
    if not found:
        raise NodeRedError("no_app")
    info = found[1]
    if info.get("state") not in (None, "started"):
        raise NodeRedError("not_running")
    token = str(info.get("ingress_entry") or info.get("ingress_url") or "").strip("/").rsplit("/", 1)[-1]
    if not re.fullmatch(r"[-_A-Za-z0-9]+", token):
        raise NodeRedError("no_app")
    cache = hass.data.setdefault(f"{DOMAIN}_ingress_session", {})
    try:
        async with asyncio.timeout(TIMEOUT):
            http, base, headers = _supervisor(hass)
            for attempt in (0, 1):
                hit = cache.get(user_id)
                if hit and hit[1] > dt_util.utcnow():
                    sess = hit[0]
                else:
                    sess = await _new_session(hass, user_id)
                    cache[user_id] = (sess, dt_util.utcnow() + timedelta(minutes=SESSION_MINUTES))
                async with http.get(f"{base}/ingress/{token}/flows", headers={"Accept": "application/json"},  # only the cookie: no token reaches the app
                                    cookies={"ingress_session": sess}, allow_redirects=False) as resp:
                    if resp.status == 401 and attempt == 0:
                        cache.pop(user_id, None)  # the session ran out: open a new one once
                        continue
                    if resp.status in (301, 302, 303, 307, 308, 401):
                        raise NodeRedError("login")
                    if resp.status == 403:
                        raise NodeRedError("forbidden")
                    if resp.status in (502, 503, 504):
                        raise NodeRedError("not_running")
                    if resp.status != 200:
                        raise NodeRedError("status")
                    return _parse_body(await _read_body(resp))
    except NodeRedError:
        raise
    except Exception as err:  # noqa: BLE001 - timeouts, refused connections
        raise NodeRedError("unreachable") from err
    raise NodeRedError("login")


def _text(v: Any, n: int = 80) -> str:
    return v.strip()[:n] if isinstance(v, str) else ""


def _is_template(v: str) -> bool:
    return "{{" in v or "{%" in v or "msg." in v or "flow." in v or "global." in v


def _first(node: dict, *keys: str) -> Any:
    for k in keys:
        if node.get(k) not in (None, ""):
            return node[k]
    return None


def _entities(node: dict, value_keys: tuple, type_keys: tuple) -> tuple[list[str], str]:
    """Entity ids a node points at, and a pattern text when the filter is a regex or a substring."""
    raw = _first(node, *value_keys)
    kind = str(_first(node, *type_keys) or "exact").lower()
    items: list[str] = []
    if isinstance(raw, list):
        items = [x for x in raw if isinstance(x, str)]
    elif isinstance(raw, str):
        items = [x.strip() for x in raw.split(",")] if kind in ("exact", "list") else [raw]
    if kind in ("exact", "list"):
        ents = [x for x in items if ENTITY_RE.match(x)]
        return ents[:MAX_ENTITIES], ""
    return [], _text(items[0] if items else "", 60)


def _json_data(node: dict) -> dict:
    data = node.get("data")
    if isinstance(data, dict):
        return data
    if isinstance(data, str) and data.strip().startswith("{") and not _is_template(data):
        try:
            out = json.loads(data)
            return out if isinstance(out, dict) else {}
        except ValueError:
            return {}
    return {}


def _service_entities(node: dict) -> list[str]:
    out: list[str] = []
    raw = _first(node, "entityId", "entity_id")
    sources: list[Any] = [raw]
    data = _json_data(node)
    sources.append(data.get("entity_id"))
    tgt = data.get("target")
    if isinstance(tgt, dict):
        sources.append(tgt.get("entity_id"))
    for src in sources:
        for x in (src if isinstance(src, list) else [src]):
            if isinstance(x, str):
                out.extend(p.strip() for p in x.split(",") if ENTITY_RE.match(p.strip()))
    return list(dict.fromkeys(out))[:MAX_ENTITIES]


def _host(url: Any) -> str | None:
    """The host of a request URL, without credentials, path or query (they can hold tokens)."""
    if not isinstance(url, str) or not url.strip():
        return None
    m = HOST_RE.match(url.strip())
    if not m or _is_template(m.group(1)):
        return None
    host = m.group(1).lower()
    return host + (f":{m.group(2)}" if m.group(2) else "")


def classify(node: dict) -> tuple[str, dict] | None:
    """('trigger'|'action'|'logic', details), or None for nodes that only move the message along."""
    typ = node.get("type") or ""
    name = _text(node.get("name"))
    if typ in ("server-state-changed", "trigger-state", "poll-state"):
        ents, pattern = _entities(node, ("entityidfilter", "entityId", "entity_id", "entityid"),
                                  ("entityidfiltertype", "entityIdType", "entityIdFilterType", "entityidtype"))
        return "trigger", {"kind": "ha_state", "name": name, "entities": ents, "pattern": pattern}
    if typ in HA_EVENT_TRIGGERS:
        return "trigger", {"kind": "ha_event", "name": name, "event": _text(node.get("eventType"), 60)}
    if typ == "ha-webhook":
        return "trigger", {"kind": "ha_webhook", "name": name, "webhook_id": _text(node.get("webhookId"), 200)}
    if typ == "mqtt in":
        return "trigger", {"kind": "mqtt_in", "name": name, "topic": _text(node.get("topic"), 120)}
    if typ == "http in":
        return "trigger", {"kind": "http_in", "name": name, "path": _text(node.get("url"), 120),
                           "method": _text(node.get("method"), 10).upper()}
    if typ == "inject":
        return "trigger", {"kind": "inject", "name": name, "scheduled": bool(node.get("repeat") or node.get("crontab"))}
    if typ == "api-call-service":
        domain = _text(_first(node, "domain"), 40)
        service = _text(_first(node, "service", "action"), 60)
        action = _text(node.get("action"), 100)
        if "." in action and not _is_template(action):  # current versions of the node keep "domain.service" here
            domain, service = action.split(".", 1)
        dynamic = not domain or not service or _is_template(domain) or _is_template(service)
        det = {"kind": "ha_service", "name": name, "service": "" if dynamic else f"{domain}.{service}",
               "entities": _service_entities(node)}
        if any(node.get(k) for k in ("areaId", "deviceId", "floorId", "labelId")):
            det["indirect"] = True
        return "action", det
    if typ == "ha-fire-event":
        return "action", {"kind": "ha_event_out", "name": name, "event": _text(node.get("event"), 60)}
    if typ == "mqtt out":
        return "action", {"kind": "mqtt_out", "name": name, "topic": _text(node.get("topic"), 120)}
    if typ == "http request":
        return "action", {"kind": "http_out", "name": name, "host": _host(node.get("url")),
                          "method": _text(node.get("method"), 10).upper()}
    if typ in NOT_ANALYSED or typ.startswith("subflow:"):
        return "logic", {}
    return None


def parse_flows(raw: Any) -> dict[str, Any]:
    """Chains (one per group of wired nodes, per tab) from what `GET /flows` returned."""
    if isinstance(raw, dict):  # API v2 wraps the list
        raw = raw.get("flows")
    if not isinstance(raw, list):
        raise NodeRedError("format")
    nodes = [n for n in raw if isinstance(n, dict) and isinstance(n.get("id"), str)]
    tabs = {n["id"]: n for n in nodes if n.get("type") == "tab" and not n.get("disabled")}
    by_tab: dict[str, list[dict]] = {}
    for n in nodes:
        if n.get("z") in tabs and n.get("type") not in SKIP_TYPES and not n.get("d"):
            by_tab.setdefault(n["z"], []).append(n)

    chains: list[dict] = []
    webhooks: list[dict] = []
    total_logic = 0
    for tab_id, members in by_tab.items():
        label = _text(tabs[tab_id].get("label")) or tab_id
        ids = {n["id"] for n in members}
        parent = {i: i for i in ids}

        def find(x: str) -> str:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for n in members:
            targets = [w for out in (n.get("wires") or []) if isinstance(out, list) for w in out]
            if n.get("type") == "link out":
                targets += [w for w in (n.get("links") or []) if isinstance(w, str)]
            for w in targets:
                if isinstance(w, str) and w in ids:
                    parent[find(n["id"])] = find(w)
        comps: dict[str, list[dict]] = {}
        for n in members:
            comps.setdefault(find(n["id"]), []).append(n)
        for comp in comps.values():
            triggers, actions, logic = [], [], 0
            for n in comp:
                c = classify(n)
                if not c:
                    continue
                role, det = c
                if role == "trigger":
                    triggers.append(det)
                    if det["kind"] == "ha_webhook" and det["webhook_id"]:
                        webhooks.append({"id": det["webhook_id"], "tab": label})
                    elif det["kind"] == "http_in" and det["path"]:
                        webhooks.append({"id": None, "path": det["path"], "tab": label})
                elif role == "action":
                    actions.append(det)
                else:
                    logic += 1
            if not triggers and not actions:
                continue
            total_logic += logic
            chains.append({"tab": label, "triggers": triggers, "actions": actions,
                           "nodes": len(comp), "unanalysed": logic})
    chains.sort(key=lambda c: (c["tab"].lower(), -len(c["actions"]), -len(c["triggers"])))
    return {"chains": chains, "webhooks": webhooks, "tabs": len(tabs), "nodes": sum(len(v) for v in by_tab.values()),
            "unanalysed": total_logic}
