<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png">
    <img src="docs/logo.png" alt="Home Flow Explorer" height="96">
  </picture>
</p>

# Home Flow Explorer

[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/bonello78/home-flow-explorer/badge)](https://scorecard.dev/viewer/?uri=github.com/bonello78/home-flow-explorer)

A map of how messages actually travel through your smart home. Pick something that happens ("I turn on the floor lamp from the app", "the irrigation automation runs at 7") and a packet walks the path hop by hop: phone, Wi-Fi, Home Assistant, MQTT, Zigbee2MQTT, coordinator, device, or out to a vendor cloud and back. Each hop shows what is sent and whether it stays local or leaves the house.

![Home Flow Explorer](docs/screenshot.png)

It answers questions like "what stops working if the internet goes down?" or "why does this thermostat need the cloud?".

## How it works

Home Flow Explorer is an integration with a card:

1. **Add the integration.** It reads your devices, integrations, add-ons and automations.
2. **Answer the guided setup.** Home Assistant cannot see your router, your access points or how its own machine is wired, so it asks.
3. **Add the card wherever you like.** `type: custom:home-flow-explorer` with `source: auto`. The integration serves the card file, there is no resource to register.

The map rebuilds every time the card loads, so new devices and automations show up on their own.

## Install

### Marketplace / HACS

1. Open the **Marketplace** (HACS on 2026.10 and older), search for **Home Flow Explorer** and install it.
2. Restart Home Assistant.
3. **Settings → Devices & services → Add integration → Home Flow Explorer.**

If you installed version 1 as a dashboard card, remove it first: the integration now ships the card.

### Manual

Copy `custom_components/home_flow_explorer` into your `config/custom_components` folder and restart.

## Setup

The guided setup asks four things:

- **Router name and address**, shown on the map.
- **How Home Assistant is connected**: straight to the router or through a switch.
- **Where Wi-Fi comes from**: the router, an access point found by an integration (TP-Link Deco, UniFi, Fritz!Box…) or one you add now.
- **What to show**: integrations to hide, how many everyday flows and automations.

Everything else is read from Home Assistant.

### Things Home Assistant cannot see

Open the integration and press **Configure**:

- **Add an object**: access points, switches, a NAS, a server, a cloud service (GitHub, Tailscale…), an external DNS (DoT/DoH), a replica of a service on another machine (AdGuard on the NAS) or any other device. Pick its type (it decides where it sits on the map), what it is connected to and how (cable, Wi-Fi, radio, internet).
- **Home Assistant behind a switch**: add the switch between the router and Home Assistant in one step.
- **Edit** or **remove** objects.
- **Map settings**: language (Automatic follows Home Assistant), links, the name of the machine box, hidden integrations, which automations to show. When the Supervisor reports a KVM guest, the machine box is suggested as "Proxmox · VM HAOS".
- **Export or import settings**: copy your configuration as text, or paste it back after a reinstall. The setup can import it too.

AdGuard Home, Node-RED, Tailscale and Mosquitto are recognised from the list of Supervisor apps and drawn inside the Home Assistant box (Mosquitto labels the MQTT broker).

## The card

```yaml
type: custom:home-flow-explorer
source: auto
```

Put it in a **panel** view so it gets the full width. The map describes your whole network, so only administrators can load it.

You can add to the generated map or change it from the card configuration. Anything with the same `id` replaces the generated item, anything new is added:

```yaml
type: custom:home-flow-explorer
source: auto
title: Our home
hide: [grp_vesync]            # node or flow ids to drop
nodes:
  - {id: router, sub: 192.168.1.1}
scenarios:
  - id: my-flow
    group: automazioni
    title: Something Home Assistant cannot see
    steps:
      - {title: First hop, path: [ha, mqtt], text: What happens here.}
```

To see the generated configuration, run the action `home_flow_explorer.export` from **Developer tools → Actions** with "return response" on.

### What gets generated

- **Nodes.** Vendor clouds (from each integration's IoT class), Nabu Casa, the push service, your router and objects, the Home Assistant machine with MQTT, Zigbee2MQTT, the Zigbee or Z-Wave coordinator and the Matter server, and one node per integration that has devices. Small local integrations with a single device are grouped under "Others".
- **Everyday flows.** One per kind of connection (Zigbee, local Wi-Fi, cloud, Matter…), using a real device as the example. Plus "Alexa turns on a light" when Alexa and Nabu Casa are there, "a notification reaches the phone" when the companion app is installed, and a Zigbee sensor event.
- **Automations.** Triggers and targets are read from the configuration. Each automation becomes a flow: the trigger device reaching Home Assistant, the decision, and every action reaching its device, through the cloud when the integration needs one.

Not covered: logic inside Node-RED or AppDaemon, and anything behind templates. Add those by hand in the card.

## What leaves the house

The **What leaves the house** tab turns the map into a security view. The home boundary is drawn on the map, local links fade, and every link that goes out to the internet lights up. Each external node is marked as *informational* or *worth checking*, and tapping it explains what it receives.

The list is built from what Home Assistant knows:

- integrations that work through a vendor cloud, with what goes through them (commands, readings, video, voice, location) and a local alternative when one is common
- entities exposed to Alexa or Google through Home Assistant Cloud, flagged when they include locks, alarms, gates, garage doors or cameras
- Home Assistant Cloud: remote access and webhooks
- automatic backups sent off-site, anonymous analytics, push notifications
- add-ons that open a channel to the outside (Tailscale, Cloudflared and similar)
- an external URL that is not Home Assistant Cloud, which usually means an open port on the router

Three flows are generated for it: *What Amazon knows*, *What goes through Nabu Casa* and *If the internet goes down*.

Two entities come with it, refreshed every 30 minutes and whenever the options change:

| Entity | Meaning |
|---|---|
| `sensor.home_flow_explorer_external_flows` | number of flows that leave the house, with the list as an attribute |
| `binary_sensor.home_flow_explorer_flows_worth_checking` | problem sensor, on when at least one flow is worth checking |

The view only covers what goes through Home Assistant. A TV, a smart speaker or a camera can also talk to its cloud on its own, without Home Assistant knowing.

## Security

The card runs in your browser with your Home Assistant session, and the integration runs inside Home Assistant itself, so both are kept to what the map needs.

The card makes no network requests of its own. It asks the integration for the map over one admin-only websocket command, and with `debug: true` it writes a line to Home Assistant's log. Everything that comes from the configuration is escaped before it reaches the page. The integration reads Home Assistant's registries and settings and nothing else: it opens no connections, starts no processes and writes no files.

Every change is checked by CI before it can be released. `tools/audit.mjs` scans the card for anything outside that scope (network calls, storage, dynamic code, unexpected Home Assistant calls), then runs it in a sandbox to confirm it defines only the card and its picker entry. `tools/audit.py` does the same for the integration's Python code. Both audits also run against copies with planted code, to prove they would catch it. A release is created only after these checks pass on `main`.

The Marketplace installs Home Flow Explorer from the source of the release tag, with no extra files. Once a week a job checks that the latest tag still points at a commit on `main`, that nothing has been attached to the release, and that the code at the tag still passes both audits.

## Manual mode

Without `source: auto` the card takes the whole map from its configuration: `nodes`, `edges`, `scenarios`, optional `boxes` and `layout`. A complete example is in [`examples/demo.yaml`](examples/demo.yaml), and [`examples/demo.html`](examples/demo.html) runs it in a browser without Home Assistant.

| Key | Description |
|---|---|
| `nodes` | `{id, name, sub, zone: cloud\|net\|server\|device, box, info}` |
| `edges` | `[from, to, cable\|wifi\|zigbee\|internet\|internal]` |
| `scenarios` | `{id, group, title, summary, offline, steps: [{title, path, out, text, data}]}` |
| `boxes` | `{id, label}`: containers for server nodes |
| `layout` | Hand-placed coordinates for `desktop` (1200 wide) and `mobile` (400 wide) |
| `language` | `it` or `en`, default the Home Assistant language |
| `start`, `autoplay`, `title`, `intro`, `note`, `group_labels` | Optional |

Every consecutive pair in a step `path` must be an edge.

## Troubleshooting

- **"Configuration error" in the phone app after installing**: the companion app loads its resources only when it starts. Reset the frontend cache (Settings → Companion app → Debugging) and restart the app.
- **The card asks to set up the integration**: add it from Devices & services.
- **Blank map**: set `debug: true` on the card; it then writes its size and any drawing error to the Home Assistant log (logger `home_flow_explorer`).

## Development

The map builder (`custom_components/home_flow_explorer/graph.py`) does not import Home Assistant and can be tested on plain data. Integration tests use `pytest-homeassistant-custom-component`:

```
pip install pytest-homeassistant-custom-component
pytest tests
```

## License

MIT
