# Changelog

## 2.8.0

Node-RED as a Home Assistant app is read without an address or a password.

What's new:

- With no Node-RED address set, Home Flow Explorer finds the Node-RED app and reads its flows through the Supervisor's ingress, as the owner (or the first administrator). No URL, login or certificate setting. The read is `GET /flows` only, and a session is reused for 15 minutes.
- Configure → Node-RED flows has a new option, **Read the Node-RED app through Home Assistant**, on by default. Turn it off to read nothing without an address. An address you set still wins, so an external Node-RED works as before.
- New messages when the app is stopped, refuses the user, or no session can be opened.
- The audit now also keeps the Supervisor connection and `os` inside `nodered.py`.

Fixes:

- A device's integrations are read from `config_entry_id` when Home Assistant no longer has `config_entries` on devices (announced for 2027.10). Before, the list of integrations on a device would have come out empty there. Older versions behave as before.

## 2.7.2

Node-RED app, second try.

Fixes:

- Large flows are read to the end. The answer used to be cut after the first part that had arrived (somewhere between 10 and 130 KB for 1.2 MB of flows) and was then not valid JSON.
- A password with accented letters is sent as Latin-1 in the Basic login, which is how the Supervisor reads it. UTF-8 is used when Latin-1 cannot hold it.
- Correcting the password no longer shows the old error for up to a minute.
- A redirect is no longer followed. The Node-RED app sends you to a login page when it does not like the login; that page used to be taken for an answer and ended in "answered, but not with a list of flows".
- With a user and password, Basic login is used whenever the token request does not give a token, whatever it answered.
- A web page where the flows should be now has its own message, and "needs a login" is reported when the app redirects to one.

## 2.7.1

Reading Node-RED from the Supervisor's Node-RED app.

Fixes:

- With a user and password, Node-RED is now also tried with plain HTTP Basic login when it has no token endpoint. The Node-RED app answers that way, because Home Assistant's own login sits in front of it.
- The options say what went wrong instead of "answered, but not with a list of flows": a certificate that was not accepted, a plain `http://` address sent to a port that wants `https://`, or an error answer.

New:

- Node-RED options: **Do not check the certificate**, off by default and only used for an `https://` address. The Node-RED app's certificate rarely matches an IP address.

Not tried against a real Node-RED app yet.

## 2.7.0

The map says how sure it is, and stops promising what it has not checked.

New:

- Every step of a generated flow is marked **read** (taken from the configuration), **likely** (it goes over a link the map assumes, such as a device on Wi-Fi) or **not read** (decided while the flow runs, or somewhere the map does not open). The words are next to the step and in the list of steps, and a flow with a part that was not read says so on its card, instead of "stays local".
- On the map, assumed links are thin and the packet of a step that was not read carries a question mark. Neither relies on colour.
- A flow that uses templates, targets given by area, floor or label, scripts, scenes, groups or actions with an unknown path ends with a step, "A part that was not read", that says which.
- If you know better than the map, list the link under `edges` in the card: it is no longer an assumption.

Fixes:

- "Works without internet" is only written when every trigger and action was read. Before, a target chosen by a template was dropped and the flow could still claim it. When a part is unknown the text now says so.
- All the triggers and actions of a flow count for that sentence, also the ones there is no room to show as a step. An automation with a cloud device in fourth place used to look local.
- Device actions other than on, off and toggle are read, and conditions inside `if`, `while`, `until` and `wait_for_trigger` are no longer taken for actions.
- Node-RED: call service nodes that keep `domain.service` in one field are read instead of shown as "chosen at run time".

## 2.6.0

The export can be pasted in a bug report.

New:

- The `home_flow_explorer.export` action returns a masked map by default. Names of devices, areas, entities, automations, your objects, the machine, Node-RED tabs and nodes and webhooks are replaced with numbered placeholders, IPv4 and IPv6 addresses with documentation addresses, MAC addresses with `02:00:00:00:…` and `.local` style host names with `host-N.local`. The same value always gets the same placeholder, so the map keeps its shape. Integration, manufacturer and model names stay.
- A **Masked** option on the action. Turn it off to get the real configuration.
- Golden tests: masked exports in `tests/golden/` are checked at every release (links, flows and paths are consistent, no address or MAC left). Anyone can add a house by saving an export there.
- The bug report form now points to the masked export.

Changes:

- The export is masked unless you ask otherwise. If you copy ids from it into the card's YAML, set **Masked** to off.

## 2.4.0

The card gets more control: you can override the generated map more precisely, arrange it by hand, and open groups on the map.

New:

- Saved layout. **Edit layout** above the map lets you drag nodes, change the side of a label with a tap, and save. Positions are stored in the integration, for desktop and phone separately, and are part of the exported settings. **Automatic layout** resets them.
- Groups open on the map. Tap a group and choose **Show on the map** to see its devices around the node.
- `hide_edges` in the card configuration drops generated links, and an `edges` entry now replaces the generated link between the same two nodes instead of drawing a second one.
- `tools/test-card.mjs` tests how the card configuration is merged over the generated map, and runs in CI.

Changes:

- The card audit allows one more websocket command, `home_flow_explorer/save_layout`. Any other command still fails it.
- A scenario or node you override in the card keeps the generated fields you do not mention (this was already so for nodes; it is now covered by tests).

## 2.3.0

Node-RED flows, and more about where the map's content comes from.

New:

- Node-RED flows. Set the address of Node-RED's admin API in Configure (and a login if it asks for one) and every chain of wired nodes becomes a flow, grouped by tab: state changes and events from Home Assistant, MQTT, webhooks and HTTP endpoints as triggers, service calls, events, MQTT and HTTP requests as actions. Node-RED appears on the map next to Home Assistant. The password stays out of the exported settings.
- Function nodes are shown as "logic not analysed" instead of being ignored. The README explains why and what that means.
- Calls from Node-RED to outside hosts are listed in "What leaves the house" (host only, never the path or query).
- Every node says where it comes from: read from Home Assistant, read from Node-RED, added by hand or worked out by the map.
- Integration nodes list their devices when you tap them, and say when a device is also registered in a second integration.
- A list of webhooks under "What leaves the house": who registered each one and who can reach it. Only the first four characters of an id are shown.
- The everyday flows now start from devices that your automations and Node-RED flows use, so the example is one you recognise.

Changes:

- The integration's audit now allows one network connection, from `nodered.py` to the address in the options. Any other module that touches the network fails it.

## 2.2.1

The README now installs from the Marketplace instead of as a custom repository, and the repository has an OpenSSF Scorecard check with a badge. No functional changes.

## 2.2.0

This release also carries the fixes below, numbered 2.1.5 because they were ready first.

New:

- Home Assistant behind a switch: a new entry in Configure adds the switch between the router and Home Assistant, so Home Assistant is no longer drawn straight on the router.
- The machine box can be renamed in the settings. When the Supervisor reports a KVM guest the suggested name is "Proxmox · VM HAOS".
- AdGuard Home, Node-RED, Tailscale and Mosquitto are recognised from the Supervisor apps and drawn inside the Home Assistant box. Mosquitto labels the MQTT broker instead of adding a second node.
- New object types: external DNS (DoT/DoH) and a replica of a service on another machine, such as AdGuard on the NAS. The generic cloud service type now says it fits GitHub, Tailscale and the like.
- Export and import of the settings, from Configure and from the setup, so a reinstall no longer loses the manual configuration.

Fixes (2.1.5), from a test on a real installation:

- Text language: new installs start on "Automatic". The map follows the language of the person looking at it, and Home Assistant's own language when there is no viewer (export, sensors). Pick Italiano or English in Options to force one. Existing installs keep the language they have saved.
- The two sensors always get the entity ids `sensor.home_flow_explorer_external_flows` and `binary_sensor.home_flow_explorer_flows_worth_checking`. When the service device sat in an area, Home Assistant had added the area name in front (for example `staff_`). Entities that already exist keep their id.
- The backup flow id no longer contains the backup account. It used to be built from the agent name, which can be an email address (Google Drive), so the address ended up in the map and in the export. It is now a short hash, and any email address left in the output is replaced.
- The phones node removes duplicates (the same watch registered twice) and tells phones, tablets, watches and computers apart.
- Netatmo and other cloud cameras: the HomeKit Device alternative is now described as snapshots and motion only, without live video.
- The manifest declares its category (`computers_network.monitoring`), which clears the HACS validation warning.

## 2.1.4

- "What leaves the house" no longer counts alarm clocks, timers and reminders as security devices. Alexa Media Player's "Ascending alarm" switches were making the Echo flows show up as security flows and turning on "Flows worth checking". Real alarm panels, locks, cameras, garage doors and gates are still flagged.

## 2.1.3

Security: code audits and release checks. No functional changes.

- `tools/audit.mjs` checks that the card does nothing beyond drawing the map, and `tools/audit.py` that the integration only reads Home Assistant; both run in CI together with a test that planted code is caught
- Releases are checked right after they are published, and again every week: the tag must point at a commit on `main`, the release must carry no attached files, and the code at the tag must pass both audits
- Third-party actions pinned to a commit, minimal workflow permissions, Dependabot for actions and test dependencies
- New Security section in the README

## 2.1.2

- Card: edge types from the configuration are escaped before they reach the map, and manual layout values (`layout.desktop` and `layout.mobile`: coordinates, boxes, height, boundary) are read as numbers, with label positions limited to `u`, `d`, `l`, `r`. A crafted configuration could otherwise add attributes or elements to the dashboard markup. Thanks to @frenck for the review.

## 2.1.1

- Checks on every change: hassfest, the HACS validation, the tests, the card and the translations
- Releases are created automatically after the checks pass, with these notes
- `manifest.json` lists its optional dependencies (analytics, backup, cloud, hassio); `hacs.json` no longer carries a leftover file name from the card-only days
- Issue templates for bugs and feature requests

## 2.1.0

This release is about the data that leaves the house.

- New **What leaves the house** tab: home boundary on the map, outgoing links highlighted, external nodes marked as informational or worth checking
- Flows read from Home Assistant: vendor clouds, entities exposed to Alexa and Google, Home Assistant Cloud remote access and webhooks, off-site backups, analytics, push notifications, add-ons that reach the outside, an external URL that is not Home Assistant Cloud
- Generated flows: What Amazon knows, What goes through Nabu Casa, If the internet goes down
- New entities: `sensor.home_flow_explorer_external_flows` and the problem sensor `binary_sensor.home_flow_explorer_flows_worth_checking`
- Icon and logo: shown in Settings → Integrations (Home Assistant 2026.3 or later) and at the top of the README
- Automations started by Home Assistant itself (start or shutdown), automations that only send a notification and triggers on many entities read better
- Device registry read without the calls Home Assistant marks as deprecated

## 2.0.0

Home Flow Explorer is now an integration that builds the map by itself.

- Guided setup: router, how Home Assistant is connected, where Wi-Fi comes from
- Reads devices, integrations, add-ons and automations and generates nodes, links and flows
- Local or cloud comes from each integration's declared IoT class; push or polling decides how state comes back
- Zigbee2MQTT, ZHA, deCONZ, Z-Wave, MQTT and Matter get their own chain inside the Home Assistant box
- Network gear and NAS found by their integrations show up on their own; anything else (access points, switches, servers, cloud services) can be added and classified from Configure
- Everyday flows generated from real devices, plus voice, notifications and a sensor event when they apply
- Automations: triggers and targets read from their configuration, with the physical path of every hop
- The integration serves the card itself: no dashboard resource to add
- `source: auto` on the card; anything written in the card config adds to or overrides the generated map; `hide` removes nodes or flows
- `home_flow_explorer.export` action returns the generated configuration
- Fix: label backgrounds no longer stretch to the corner when a node has no second line

## 1.0.0

First public release: a card configured by hand.
