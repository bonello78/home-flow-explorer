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
- **Node-RED flows**: nothing to set for the Node-RED app; for another Node-RED, its admin API address and a login if it asks for one. See [Node-RED flows](#node-red-flows).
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

What you can change from the card:

| Key | Effect |
|---|---|
| `nodes`, `boxes`, `scenarios` | An item with the same `id` is changed field by field (a scenario you rename keeps its generated steps). A new `id` is added. |
| `edges` | `[from, to, medium]`. If the generated map already links those two nodes, your entry replaces it (in either direction), so you can change a cable into Wi-Fi. A new pair is added. |
| `hide` | Node or flow ids to drop. Their links go too, and so do the flows that pass through a hidden node. |
| `hide_edges` | `[[from, to], ...]`: links to drop. Flows that used one of them are dropped as well, since a step needs a link between each pair of nodes. |
| `layout` | Positions for some nodes. They win over the saved layout. |

To see the generated configuration, run the action `home_flow_explorer.export` from **Developer tools → Actions** with "return response" on.

The export is masked by default, so you can paste it in a bug report. Names of devices, areas, entities, automations, your own objects, Node-RED tabs and nodes become `Device 3`, `Area 1` and so on, IP addresses become `192.0.2.x`, MAC addresses `02:00:00:00:…` and local host names `host-1.local`. The same real value always gets the same placeholder, so the map keeps its shape. Integration, manufacturer and model names stay. Look through the result before you post it anyway: free text you typed in the options (the "info" of an object, for instance) is not covered. Turn **Masked** off when you want the real configuration, for example to copy ids into the card's YAML.

### What gets generated

- **Nodes.** Vendor clouds (from each integration's IoT class), Nabu Casa, the push service, your router and objects, the Home Assistant machine with MQTT, Zigbee2MQTT, the Zigbee or Z-Wave coordinator and the Matter server, and one node per integration that has devices. Small local integrations with a single device are grouped under "Others".
- **Everyday flows.** One per kind of connection (Zigbee, local Wi-Fi, cloud, Matter…), using a real device as the example. Plus "Alexa turns on a light" when Alexa and Nabu Casa are there, "a notification reaches the phone" when the companion app is installed, and a Zigbee sensor event.
- **Automations.** Triggers and targets are read from the configuration. Each automation becomes a flow: the trigger device reaching Home Assistant, the decision, and every action reaching its device, through the cloud when the integration needs one.

- **Node-RED flows.** When an address is set, each chain of wired nodes becomes a flow, grouped by tab. See below.
- **Examples.** The everyday flows start from devices that your automations and Node-RED flows actually use, so the example is something you recognise.

Not covered: logic inside AppDaemon, JavaScript inside Node-RED function nodes, and anything behind templates. Add those by hand in the card.

### Where each node comes from

Tapping a node says how it got on the map:

- **read from Home Assistant**: devices, integrations, Supervisor apps, Nabu Casa, backups, voice exposure;
- **read from Node-RED**: the Node-RED node and the external hosts its flows call;
- **added by hand**: objects you created in Configure, including the router you named in the setup;
- **worked out by the map**: nodes the map infers from other data, such as the Zigbee2MQTT and coordinator chain, vendor clouds (from the integration's IoT class), the push service and the "Others" group. These are the ones to check first if something looks wrong.

An integration node with devices lists them when you tap it. Where the same device is also registered in a second integration (a Hue lamp that is also in HomeKit Device, say) the list says so, and so does the node's description.

### How sure each step is

Every step of a generated flow says how much of it was actually read:

| Mark | Meaning | On the map |
|---|---|---|
| **read** | taken from the configuration | the packet moves over normal lines |
| **likely** | it goes over a link Home Assistant does not describe, so the map assumes it: devices and phones on Wi-Fi, network gear on a cable to the router | the line is thin |
| **not read** | decided while the flow runs, or somewhere the map does not open: templates, targets given by area, floor or label, scripts, scenes, groups, function nodes | the packet carries a question mark |

A flow only says "works without internet" when all its triggers and actions were read. That includes the ones without a step of their own, since a flow shows at most three actions. If a part was not read, the text says that it is not known.

An assumed link stops being one when you list it yourself under `edges` in the card, for example `[router, grp_shelly, cable]`. Steps you write by hand carry no mark.

### Moving nodes: saved layout

The map places nodes by itself. To put some of them where you want, press **Edit layout** above the map, drag the nodes and press **Save**. A tap on a node without moving it changes the side its label sits on; with the keyboard, the arrow keys move the focused node by a small step.

The positions are kept in the integration's settings, so they follow you to every browser and every dashboard. Desktop and phone layouts are saved separately, depending on the width of the card when you edit. Only the nodes you moved are stored: everything else is still placed automatically, so a new device does not need a manual spot. **Automatic layout** forgets all saved positions.

Saved positions are part of **Export or import settings**. A `layout` written in the card's YAML wins over a saved one for the same node. Only administrators can save. Boxes (the machine around Home Assistant, for instance) do not move.

### Opening a group on the map

Tap an integration or a group such as Zigbee2MQTT and choose **Show on the map**: its devices appear in a ring around the node, as small dots with their names (the first 24, then a "+N"). They are not part of any flow and they are not clickable; **Remove from the map** closes the ring. Several groups can be open at once.

## Node-RED flows

**Node-RED as a Home Assistant app.** Nothing to set. With no address, Home Flow Explorer finds the app and reads its flows through the Supervisor, with no URL, password or certificate. It does this as a Home Assistant user: the owner, or the first administrator if there is no owner, because the app only opens its editor to administrators. It never sees a password; the Supervisor opens a session for that user, which lasts 15 minutes and is reused. Untick **Read the Node-RED app through Home Assistant** under Configure → **Node-RED flows** to stop it.

**Another Node-RED.** Set the address under Configure → **Node-RED flows**, for example `http://192.168.1.10:1880`. An address always wins over the app. It is checked when you save. If Node-RED asks for a login, enter the user and password: they are used to get a short-lived token, which is revoked right after the read. If Node-RED has no token endpoint, as in the Supervisor's Node-RED app, the same user and password are sent as HTTP Basic: use your Home Assistant login there.

If Node-RED runs with SSL (the Supervisor app does when `ssl` is on), the address must start with `https://`. When its certificate does not match the address, for instance because you reach it by IP, tick **Do not check the certificate**. That skips the check for this address only and is off by default.

Home Flow Explorer reads `GET /flows` from the admin API (or the app's ingress), at most once a minute, and nothing else. It never changes a flow. The address and password stay in the integration's own settings and are left out of **Export or import settings**, so an export can be pasted into a bug report.

One chain of wired nodes is one flow, and the flows are grouped by Node-RED tab. Disabled tabs and disabled nodes are skipped.

| Node-RED | On the map |
|---|---|
| State changed, trigger: state, poll state | trigger: the entity changes in Home Assistant and Home Assistant tells Node-RED |
| Events: all | trigger: a Home Assistant event |
| Webhook | trigger: a call that reaches Home Assistant, then Node-RED |
| MQTT in | trigger: a message from the broker |
| HTTP in | trigger: a call to a Node-RED endpoint |
| Inject | trigger: a timer or a button inside Node-RED |
| Call service | action: Node-RED asks Home Assistant, which reaches the device (through the vendor cloud when the integration needs one) |
| Fire event | action: an event sent to Home Assistant |
| MQTT out | action: published straight to the broker |
| HTTP request | action: a call to an outside host, which also shows up in **What leaves the house** |

**Function nodes are not analysed.** They hold JavaScript, and what it does cannot be read from the flow. They are not ignored: a flow that goes through one says so in its steps ("logic not analysed", with the number of function nodes) and in its summary, so you know the flow can do more than the map shows. Subflow instances are counted the same way. Values built at run time (a service or an address decided in a template) are shown as such. Only the host of an HTTP request is kept, never its path, query or credentials.

The Node-RED node sits next to Home Assistant. If you run the Node-RED app from the Supervisor, that node is used. Otherwise a separate Node-RED box is drawn, connected to Home Assistant. If the read fails (wrong address, login refused), the map is built without the flows and the node's description says why. The number of Node-RED flows shown follows **How many automations to show**.

## What leaves the house

The **What leaves the house** tab turns the map into a security view. The home boundary is drawn on the map, local links fade, and every link that goes out to the internet lights up. Each external node is marked as *informational* or *worth checking*, and tapping it explains what it receives.

The list is built from what Home Assistant knows:

- integrations that work through a vendor cloud, with what goes through them (commands, readings, video, voice, location) and a local alternative when one is common
- entities exposed to Alexa or Google through Home Assistant Cloud, flagged when they include locks, alarms, gates, garage doors or cameras
- Home Assistant Cloud: remote access and webhooks
- automatic backups sent off-site, anonymous analytics, push notifications
- add-ons that open a channel to the outside (Tailscale, Cloudflared and similar)
- an external URL that is not Home Assistant Cloud, which usually means an open port on the router
- outside hosts that Node-RED flows call

Below the list, **Webhooks** shows every webhook registered in Home Assistant, by automations, integrations or Node-RED, and who can reach it: through Nabu Casa from the internet, from the home network only, or wherever Home Assistant is reachable. A webhook id works like a password, so only its first four characters are shown. Node-RED HTTP endpoints are listed too, with their path.

Three flows are generated for it: *What Amazon knows*, *What goes through Nabu Casa* and *If the internet goes down*.

Two entities come with it, refreshed every 30 minutes and whenever the options change:

| Entity | Meaning |
|---|---|
| `sensor.home_flow_explorer_external_flows` | number of flows that leave the house, with the list as an attribute |
| `binary_sensor.home_flow_explorer_flows_worth_checking` | problem sensor, on when at least one flow is worth checking |

The view only covers what goes through Home Assistant. A TV, a smart speaker or a camera can also talk to its cloud on its own, without Home Assistant knowing.

## Security

The card runs in your browser with your Home Assistant session, and the integration runs inside Home Assistant itself, so both are kept to what the map needs.

The card makes no network requests of its own. It talks to the integration over two admin-only websocket commands: one to get the map and one to save the layout you arranged. With `debug: true` it writes a line to Home Assistant's log. Everything that comes from the configuration is escaped before it reaches the page. The integration reads Home Assistant's registries and settings. It starts no processes and writes no files, and it opens a connection in one case only: to read the Node-RED flows and nothing else, from the address you set in the options or, if none is set, from the Node-RED app through the Supervisor. That code lives in one module, and the audit fails if any other module touches the network or if an address is written in the code.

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
| `layout` | Hand-placed coordinates for `desktop` (1200 wide) and `mobile` (400 wide): `{desktop: {nodes: {id: [x, y, label_side]}}}`, label side one of `u`, `d`, `l`, `r` |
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
