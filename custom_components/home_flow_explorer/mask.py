"""Masked export: the generated map with names, addresses and MACs replaced, safe to paste in a report.

The map is built as usual, then every string in it goes through one pass. What is replaced:

- names you chose or that describe your house: devices, areas, entities, automations, your own
  objects, the machine's label, Node-RED tabs and nodes, webhook names, your external URL;
- IPv4 and IPv6 addresses, MAC addresses, and local host names (`.local`, `.lan`, ...).

Each real value always becomes the same placeholder (`Device 3`, `192.0.2.2`, ...), so the shape of
the map, which node talks to which, survives. Placeholders are numbered in alphabetical order of the
real values, so the same house gives the same export every time.

What stays: integration, manufacturer and model names, add-on names, and the words the map itself
writes. Those are what makes a report useful, and they say nothing about your house.
"""
from __future__ import annotations

import ipaddress
import re
from typing import Any

MIN_LENGTH = 3
TRUNCATED_FROM = 6

IPV4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.]*\d)")
IPV6 = re.compile(r"(?<![\w:])(?:[0-9A-Fa-f]{1,4}:){3,7}[0-9A-Fa-f]{1,4}(?![\w:])|(?<![\w:])(?:[0-9A-Fa-f]{1,4}:){1,7}:(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6})?(?![\w:])")
MAC = re.compile(r"(?<![\w:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![\w:-])")
LOCAL_HOST = re.compile(r"(?<![\w.-])[A-Za-z0-9][A-Za-z0-9-]*(?:\.[A-Za-z0-9-]+)*\.(?:local|lan|home|internal|localdomain)(?![\w-])", re.I)

# Words the map writes by itself: a device or object named like one of them is not masked.
GENERIC = {"router", "switch", "access point", "ap", "nas", "server", "home assistant", "mqtt", "zigbee", "phone", "phones",
           "light", "camera", "sensor", "thermostat", "cloud", "internet", "wifi", "wi-fi"}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _walk(value: Any):
    """Every string inside nested lists and dicts."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for v in value:
            yield from _walk(v)
    elif isinstance(value, dict):
        for v in value.values():
            yield from _walk(v)


def _host(url: str) -> str:
    return re.sub(r"^[a-z]+://", "", url.strip(), flags=re.I).split("/")[0].split(":")[0]


def _collect(snap: dict, opts: dict) -> tuple[dict[str, set[str]], set[str]]:
    """Names to hide, by kind, and the words that must stay."""
    names: dict[str, set[str]] = {"Device": set(), "Area": set(), "Entity": set(), "Automation": set(), "Object": set(),
                                  "Machine": set(), "Flow": set(), "Webhook": set(), "Host": set()}
    keep = set(GENERIC)
    for dom, info in (snap.get("integrations") or {}).items():
        keep.update((dom.lower(), _text((info or {}).get("name")).lower()))
    for d in snap.get("devices") or []:
        keep.update((_text(d.get("manufacturer")).lower(), _text(d.get("model")).lower(), _text(d.get("domain")).lower()))
    for a in (snap.get("apps") or []):
        if isinstance(a, dict):
            keep.update((_text(a.get("name")).lower(), _text(a.get("slug")).lower()))

    for d in snap.get("devices") or []:
        names["Device"].add(_text(d.get("name")))
        names["Area"].add(_text(d.get("area")))
    for e in snap.get("entities") or []:
        names["Entity"].add(_text(e.get("name")))
        eid = _text(e.get("entity_id"))
        if "." in eid:
            names["Entity"].add(eid.split(".", 1)[1])
    for a in snap.get("automations") or []:
        names["Automation"].add(_text(a.get("name")))
        cfg = a.get("config") if isinstance(a.get("config"), dict) else {}
        names["Automation"].add(_text(cfg.get("alias")))
        eid = _text(a.get("entity_id"))
        if "." in eid:
            names["Automation"].add(eid.split(".", 1)[1])
    for o in opts.get("objects") or []:
        if isinstance(o, dict):
            names["Object"].add(_text(o.get("name")))
            names["Object"].add(_text(o.get("address")))
    names["Machine"].update((_text(opts.get("host_label")), _text(snap.get("host_label"))))
    ext = snap.get("external") or {}
    for w in ext.get("webhooks") or []:
        if isinstance(w, dict):
            names["Webhook"].add(_text(w.get("name")))
    if ext.get("external_url"):
        names["Host"].add(_host(str(ext["external_url"])))
    nodered = snap.get("nodered") or {}
    for chain in nodered.get("chains") or []:
        if not isinstance(chain, dict):
            continue
        names["Flow"].add(_text(chain.get("tab")))
        for item in list(chain.get("triggers") or []) + list(chain.get("actions") or []):
            if isinstance(item, dict):
                names["Flow"].add(_text(item.get("name")))
    return names, keep


def _placeholders(names: dict[str, set[str]], keep: set[str]) -> dict[str, str]:
    """Lower-case real value (and its slug) -> placeholder."""
    out: dict[str, str] = {}
    for kind, values in names.items():
        n = 0
        for value in sorted((v for v in values if len(v) >= MIN_LENGTH), key=str.casefold):
            low, slug = value.lower(), _slug(value)
            if low in keep or slug in keep or low in out:
                continue
            n += 1
            label = f"{kind} {n}"
            out[low] = label
            if slug and slug != low and len(slug) >= MIN_LENGTH and slug not in out:
                out[slug] = _slug(label)
    return out


def _cut_pattern(key: str) -> str:
    """Regex for `key` cut short: at least TRUNCATED_FROM characters, then any longer start of it."""
    head, tail = re.escape(key[:TRUNCATED_FROM]), key[TRUNCATED_FROM:]
    out = ""
    for ch in reversed(tail):
        out = f"(?:{re.escape(ch)}{out})?"
    return head + out


def _cut_value(text: str, cut: dict[str, str]) -> str:
    low = text.lower()
    for key in sorted(cut, key=len, reverse=True):
        if key.startswith(low):
            return cut[key]
    return text


def _fake_ipv4(n: int) -> str:
    block = ("192.0.2", "198.51.100", "203.0.113")[(n // 254) % 3]
    return f"{block}.{n % 254 + 1}"


def _addresses(strings: list[str]) -> dict[str, str]:
    """Real address -> documentation address, MAC or host name."""
    out: dict[str, str] = {}
    v4: set[str] = set()
    v6: set[str] = set()
    macs: set[str] = set()
    hosts: set[str] = set()
    for s in strings:
        for m in IPV4.findall(s):
            try:
                ip = ipaddress.IPv4Address(m)
            except ValueError:
                continue
            if not (ip.is_loopback or ip.is_unspecified or ip.is_multicast):
                v4.add(m)
        for m in IPV6.findall(s):
            try:
                ip6 = ipaddress.IPv6Address(m)
            except ValueError:
                continue
            if not (ip6.is_loopback or ip6.is_unspecified):
                v6.add(m)
        macs.update(m for m in MAC.findall(s))
        hosts.update(m.lower() for m in LOCAL_HOST.findall(s))
    for i, m in enumerate(sorted(v4, key=lambda a: tuple(int(p) for p in a.split(".")))):
        out[m] = _fake_ipv4(i)
    for i, m in enumerate(sorted(v6, key=str.lower)):
        out[m] = f"2001:db8::{i + 1:x}"
    seen_macs: dict[str, str] = {}
    for m in sorted(macs, key=str.lower):
        key = re.sub(r"[:-]", "", m).lower()
        if key not in seen_macs:
            seen_macs[key] = f"02:00:00:00:{len(seen_macs) // 256:02x}:{len(seen_macs) % 256:02x}"
        out[m] = seen_macs[key]
    for i, h in enumerate(sorted(hosts)):
        out[h] = f"host-{i + 1}.local"
    return out


def mask_export(data: dict, snap: dict, opts: dict) -> dict:
    """A copy of the generated map with names and addresses replaced. `snap` and `opts` are what it was built from."""
    names, keep = _collect(snap, opts)
    table = _placeholders(names, keep)
    strings = list(_walk(data))
    # addresses that appear inside a name are masked with the name, so look for them in the text that is left
    name_re = None
    if table:
        keys = sorted(table, key=len, reverse=True)
        name_re = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(k) for k in keys) + r")(?![A-Za-z0-9])", re.I)

    # The map shortens long names with an ellipsis ("nas-giulia.lo…"): a name cut that way is masked too.
    cut = {k: v for k, v in table.items() if len(k) > TRUNCATED_FROM}
    cut_re = None
    if cut:
        cut_re = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(_cut_pattern(k) for k in sorted(cut, key=len, reverse=True)) + ")…", re.I)

    def names_out(text: str) -> str:
        if name_re:
            text = name_re.sub(lambda m: table[m.group(0).lower()], text)
        if cut_re:
            text = cut_re.sub(lambda m: _cut_value(m.group(0)[:-1], cut) + "…", text)
        return text

    after_names = [names_out(s) for s in strings]
    addr = _addresses(after_names)
    addr_re = None
    if addr:
        addr_re = re.compile(r"(?<![\w.:-])(?:" + "|".join(re.escape(k) for k in sorted(addr, key=len, reverse=True)) + r")(?![\w:-]|\.\d)", re.I)

    def clean(value: Any) -> Any:
        if isinstance(value, str):
            text = names_out(value)
            return addr_re.sub(lambda m: addr.get(m.group(0)) or addr.get(m.group(0).lower(), m.group(0)), text) if addr_re else text
        if isinstance(value, list):
            return [clean(v) for v in value]
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items()}
        return value

    out = clean(data)
    out["masked"] = True
    return out
