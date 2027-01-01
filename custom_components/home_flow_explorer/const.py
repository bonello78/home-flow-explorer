"""Constants for Home Flow Explorer."""

DOMAIN = "home_flow_explorer"
VERSION = "2.8.0"

URL_BASE = "/home_flow_explorer_static"
CARD_FILE = "home-flow-explorer.js"

CONF_LANGUAGE = "language"
CONF_OBJECTS = "objects"
CONF_HA_LINK = "ha_link"
CONF_WIFI = "wifi"
CONF_HOST_LABEL = "host_label"
CONF_EXCLUDED = "excluded_integrations"
CONF_MAX_AUTOMATIONS = "max_automations"
CONF_MAX_GESTURES = "max_gestures"
CONF_AUTOMATIONS = "automations"
CONF_LAYOUT = "layout"
CONF_NODERED_URL = "nodered_url"
CONF_NODERED_USER = "nodered_user"
CONF_NODERED_PASSWORD = "nodered_password"
CONF_NODERED_NO_TLS_CHECK = "nodered_no_tls_check"
CONF_NODERED_APP = "nodered_app"  # read the Supervisor's Node-RED app through ingress when no address is set

DEFAULT_MAX_AUTOMATIONS = 6
DEFAULT_MAX_GESTURES = 5

# Kinds of objects the user can add by hand, and the map zone each one lands in.
OBJECT_KINDS = {
    "router": "net",
    "access_point": "net",
    "switch": "net",
    "nas": "server",
    "server": "server",
    "cloud": "cloud",
    "dns": "cloud",
    "replica": "server",
    "device": "device",
    "other": "device",
}

MEDIA = ["cable", "wifi", "zigbee", "internet", "internal"]

# The Node-RED address and login are not in TRANSFER_KEYS: an export is meant to be pasted into a report, so it carries no credentials.
# Settings that can be exported and imported (the map's own configuration, nothing read from Home Assistant).
TRANSFER_KEYS = (CONF_LANGUAGE, CONF_OBJECTS, CONF_HA_LINK, CONF_WIFI, CONF_HOST_LABEL, CONF_EXCLUDED,
                 CONF_MAX_AUTOMATIONS, CONF_MAX_GESTURES, CONF_AUTOMATIONS, CONF_LAYOUT)

# Saved layout: positions of nodes the user dragged on the map, per screen size.
LAYOUT_MODES = ("desktop", "mobile")
LAYOUT_POSITIONS = ("u", "d", "l", "r")
LAYOUT_MAX_NODES = 500
LAYOUT_LIMIT = (-2000, 4000)
