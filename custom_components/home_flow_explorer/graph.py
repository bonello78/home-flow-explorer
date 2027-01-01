"""Build the Home Flow Explorer map from a plain snapshot of Home Assistant.

Nothing in this module imports Home Assistant: collect.py turns the registries
into plain dicts, this module turns those dicts into the card configuration
(nodes, edges, boxes, scenarios). That keeps the logic testable offline.
"""

from __future__ import annotations

from collections import Counter, deque
import hashlib
import re
from typing import Any

from .const import (
    CONF_AUTOMATIONS,
    CONF_EXCLUDED,
    CONF_HA_LINK,
    CONF_HOST_LABEL,
    CONF_MAX_AUTOMATIONS,
    CONF_MAX_GESTURES,
    CONF_OBJECTS,
    CONF_WIFI,
    DEFAULT_MAX_AUTOMATIONS,
    DEFAULT_MAX_GESTURES,
    OBJECT_KINDS,
)

# Integrations whose devices are network gear: shown as infrastructure, not as device groups.
NETWORK_DOMAINS = {
    "tplink_deco", "tplink_omada", "unifi", "fritz", "asuswrt", "netgear", "luci", "ubus",
    "mikrotik", "keenetic_ndms2", "huawei_lte", "vodafone_station", "ruckus_unleashed",
    "aruba", "cisco_ios", "linksys_smart", "tplink_router", "openwrt", "eero", "google_wifi",
    "nest_wifi", "orbi", "devolo_home_network", "ubiquiti",
}
NAS_DOMAINS = {"synology_dsm", "qnap", "qnap_qsw", "truenas", "unraid", "openmediavault"}
# Integrations that never make sense as a group of physical devices.
IGNORE_DOMAINS = {
    "hassio", "homeassistant", "backup", "cloud", "sun", "met", "nmap_tracker", "ping",
    "thermal_comfort", "scheduler", "alarmo", "nodered", "mobile_app", "zone", "person",
    "speedtestdotnet", "dnsip", "upnp", "co2signal", "forecast_solar", "open_meteo", "pun",
    "season", "workday", "holiday", "moon", "time_date", "uptime", "systemmonitor",
    "google_translate", "radio_browser", "shopping_list", "local_calendar", "local_todo",
    "home_flow_explorer", "ha_mcp_tools", "hacs", "spotify", "watchman",
}
IGNORE_TYPES = {"service", "system", "helper", "entity", "virtual", "hardware"}
HELPER_DOMAINS = {
    "input_boolean", "input_number", "input_select", "input_text", "input_datetime",
    "input_button", "counter", "timer", "group", "template", "script", "automation",
    "scene", "schedule", "variable", "zone", "person", "sun",
}
# What these do is decided somewhere the map does not open.
NESTED_DOMAINS = {"script", "scene", "group", "automation", "template"}
# Actions and entities that never leave Home Assistant.
LOCAL_DOMAINS = (HELPER_DOMAINS - NESTED_DOMAINS - {"person"}) | {
    "homeassistant", "persistent_notification", "system_log", "logbook", "logger", "recorder", "frontend", "mqtt",
}
ZIGBEE_TECH = {"zigbee2mqtt", "zha", "deconz", "zwave"}
# switch comes late: many integrations expose settings as switches next to the real device
CONTROL_PRIORITY = [
    "light", "cover", "climate", "media_player", "fan", "lock", "valve", "vacuum",
    "lawn_mower", "humidifier", "water_heater", "switch",
]
SENSOR_DOMAINS = {"binary_sensor", "sensor", "event"}

# --- security ---
SENSITIVE_DOMAINS = {"lock", "alarm_control_panel", "camera"}
SENSITIVE_CLASSES = {"garage", "gate", "door", "lock", "garage_door"}
SENSITIVE_WORDS = re.compile(r"\b(cancell\w*|garage|gate|portone|portoncino|serratur\w*|door ?lock|front ?door|allarm\w*|alarm)\b", re.I)
# Alarm clocks, timers and reminders (Alexa's "Ascending alarm", "Sveglia"...) are not security devices.
CLOCK_WORDS = re.compile(
    r"\b(?:ascending|wake ?up|snooze|alarm clocks?|alarm timers?|alarms? reminders?|timers?|reminders?|"
    r"sveglie?|promemoria)\b(?:\s+(?:alarms?|allarmi?))?", re.I)
KIND_OF_DOMAIN = {
    "camera": "video", "media_player": "media", "lock": "security", "alarm_control_panel": "security",
    "device_tracker": "location", "climate": "climate", "water_heater": "climate", "humidifier": "climate",
    "light": "commands", "switch": "commands", "cover": "commands", "fan": "commands", "valve": "commands",
    "vacuum": "commands", "lawn_mower": "commands", "sensor": "readings", "binary_sensor": "readings",
}
LOCAL_ALTERNATIVES = {
    "tuya": "Tuya Local / LocalTuya", "meross_cloud": "Meross LAN", "tplink_tapo": "TP-Link Smart Home",
    "smartthings": "Zigbee / Z-Wave", "ewelink": "SonoffLAN (local mode)", "sonoff": "SonoffLAN (local mode)",
    "netatmo": "HomeKit Device", "ecobee": "HomeKit Device", "nest": "Matter", "hue": "Philips Hue (local)",
    "yeelight_cloud": "Yeelight", "xiaomi_miio": "Xiaomi Miio (local token)", "broadlink": "Broadlink",
}

# Local alternatives that do not carry a camera's live video.
NO_LIVE_VIDEO = {"HomeKit Device"}

T = {
    "it": {
        "title": "Come viaggiano i messaggi in casa",
        "note": "Mappa generata da Home Flow Explorer. Topic e payload sono esempi.",
        "router": "Router", "router_sub": "rete di casa", "ha": "Home Assistant",
        "host": "Server", "mqtt": "MQTT", "mqtt_sub": "broker", "z2m": "Z2M", "z2m_sub": "Zigbee2MQTT",
        "coord": "Coordinatore", "coord_sub": "Zigbee", "zw_coord": "Controller", "zw_sub": "Z-Wave",
        "matter": "Matter", "matter_sub": "server",
        "phones": "Telefoni", "phones_mixed": "App companion",
        "pkind": {"phone": "telefono", "tablet": "tablet", "watch": "orologio", "computer": "computer"}, "phones_sub": "{n} app", "away": "Telefono", "away_sub": "fuori casa",
        "nabu": "Nabu Casa", "nabu_sub": "accesso remoto", "push": "Notifiche push", "push_apns": "APNs",
        "push_fcm": "FCM", "push_both": "APNs / FCM", "cloud_sub": "cloud",
        "devices": "{n} dispositivi", "device": "1 dispositivo",
        "iot": {
            "local_push": "locale, aggiornamenti immediati", "local_polling": "locale, a intervalli",
            "cloud_push": "cloud, aggiornamenti immediati", "cloud_polling": "cloud, a intervalli",
            "assumed_state": "stato presunto", "calculated": "calcolato",
        },
        "group_info": "{n} dispositivi dell'integrazione {name} ({iot}). Esempi: {examples}.",
        "cloud_info": "Il cloud usato dall'integrazione {name}: i comandi e gli stati passano da qui.",
        "nabu_info": "Tunnel cifrato che Home Assistant apre verso Nabu Casa: lo usano l'app fuori casa e gli assistenti vocali.",
        "push_info": "Il servizio che consegna le notifiche dell'app di Home Assistant ai telefoni.",
        "phones_info": "Dispositivi con l'app di Home Assistant: {names}.",
        "away_info": "Il telefono su rete mobile, con l'app di Home Assistant.",
        "ha_info": "Il centro di tutto: integrazioni, automazioni e interfaccia.",
        "mqtt_info": "Broker MQTT: ci passano Zigbee2MQTT e i dispositivi che parlano MQTT.",
        "z2m_info": "Traduce i messaggi Zigbee in MQTT e viceversa.",
        "coord_info": "La chiavetta o il gateway che parla con la rete Zigbee.",
        "zw_info": "Il controller che parla con la rete Z-Wave.",
        "matter_info": "Il Matter Server che parla con i dispositivi Matter.",
        "router_info": "Il router di casa.",
        "infra_info": "Rilevato dall'integrazione {name}.",
        "nas_info": "NAS rilevato dall'integrazione {name}.",
        # gestures
        "g_light": "Accendo {name} dall'app", "g_switch": "Accendo {name} dall'app",
        "g_cover": "Apro {name} dall'app", "g_climate": "Cambio la temperatura di {name}",
        "g_fan": "Accendo {name} dall'app", "g_media_player": "Accendo {name} dall'app",
        "g_lock": "Apro {name} dall'app", "g_valve": "Apro {name} dall'app",
        "g_vacuum": "Avvio {name} dall'app", "g_default": "Comando {name} dall'app",
        "g_summary_local": "Dall'app a {name}: il comando resta in casa, passando per {path}.",
        "g_summary_cloud": "Dall'app a {name}: il comando passa dal cloud {cloud}.",
        "off_local": "Senza internet funziona lo stesso: resta tutto in casa.",
        "off_cloud": "Senza internet non funziona: passa dal cloud {cloud}.",
        "s_tap": "Tocchi {name} nell'app", "s_tap_t": "L'app parla con Home Assistant sulla rete di casa e chiede il comando.",
        "s_ui": "Comando dall'interfaccia", "s_ui_t": "Dall'interfaccia di Home Assistant parte il comando.",
        "s_cmd": "Il comando arriva al dispositivo",
        "t_zigbee2mqtt": "Home Assistant pubblica il comando su MQTT, Zigbee2MQTT lo traduce in un messaggio Zigbee e il coordinatore lo trasmette.",
        "t_zha": "Home Assistant passa il comando al coordinatore Zigbee, che lo trasmette.",
        "t_deconz": "Home Assistant passa il comando al gateway deCONZ, che lo trasmette in Zigbee.",
        "t_zwave": "Home Assistant passa il comando al controller Z-Wave, che lo trasmette.",
        "t_mqtt": "Home Assistant pubblica il comando sul broker MQTT: il dispositivo è iscritto e lo esegue.",
        "t_matter": "Home Assistant passa il comando al Matter Server, che lo invia al dispositivo in rete locale.",
        "t_cloud": "L'integrazione {name} chiama il cloud del produttore, che inoltra il comando al dispositivo.",
        "t_local": "Home Assistant comanda il dispositivo in rete locale con l'integrazione {name}.",
        "t_local_generic": "Home Assistant comanda il dispositivo in rete locale con la sua integrazione.",
        "others": "Altri", "others_info": "{n} dispositivi locali di integrazioni diverse: {names}.",
        "s_push": "Il dispositivo conferma lo stato",
        "t_push": "Il dispositivo manda subito il nuovo stato: è questa conferma ad aggiornare l'interfaccia.",
        "t_push_cloud": "Il nuovo stato passa dal cloud prima di arrivare a Home Assistant.",
        "s_poll": "Home Assistant rilegge lo stato",
        "t_poll": "L'integrazione funziona a intervalli: Home Assistant chiede lo stato ogni tanto, quindi la conferma può arrivare con qualche secondo di ritardo.",
        "s_app": "L'app si aggiorna", "t_app": "Home Assistant manda il nuovo stato all'app.",
        "k_service": "Servizio", "k_entity": "Entità", "k_topic": "Topic", "k_payload": "Payload",
        "k_integration": "Integrazione", "k_class": "Tipo", "k_note": "Nota", "k_example": "esempio",
        "k_trigger": "Trigger", "k_automation": "Automazione", "k_conditions": "Condizioni", "k_mode": "Modalità",
        "k_cloud": "Cloud",
        # extra gestures
        "n_title": "Arriva una notifica sul telefono",
        "n_summary": "Home Assistant consegna la notifica al servizio push, che la porta al telefono.",
        "n_off": "Senza internet la notifica non arriva: passa dai server push.",
        "n_s1": "Home Assistant manda la notifica", "n_t1": "Il servizio di notifica dell'app consegna il messaggio al servizio push del telefono.",
        "n_s2": "Arriva sul telefono", "n_t2": "Il servizio push la consegna al telefono, in casa o fuori.",
        "v_title": "Chiedo ad Alexa di accendere {name}",
        "v_summary": "La voce va ad Amazon, Amazon passa il comando a Nabu Casa e Home Assistant accende {name}.",
        "v_off": "Senza internet Alexa non capisce nulla: la voce viene riconosciuta nel cloud.",
        "v_s1": "Parli con l'Echo", "v_t1": "L'Echo registra la frase e la manda ad Amazon.",
        "v_s2": "Amazon chiama Nabu Casa", "v_t2": "La skill di Home Assistant riceve il comando per l'entità esposta.",
        "v_s3": "Entra dal tunnel", "v_t3": "Il comando arriva a Home Assistant dal tunnel Nabu Casa, senza porte aperte.",
        "v_note": "solo se l'entità è esposta ad Alexa",
        "e_title": "Un sensore {tech} cambia stato",
        "e_summary": "{name} manda il nuovo stato a Home Assistant.",
        "e_s1": "{name} rileva qualcosa", "e_t1": "Il sensore si sveglia e manda il nuovo stato sulla sua rete.",
        "e_s2": "Arriva a Home Assistant", "e_t2": "Home Assistant aggiorna l'entità, che da qui può far partire automazioni.",
        # automations
        "a_summary": "Quando {trigger}, Home Assistant {action}.",
        "a_trigger_dev": "si attiva {name}", "a_trigger_time": "è l'orario impostato", "a_trigger_sun": "alba o tramonto",
        "a_trigger_other": "scatta il trigger", "a_action_dev": "comanda {name}", "a_action_other": "esegue le azioni",
        "a_s_trig": "{name} si attiva", "a_t_trig": "Il cambio di stato arriva a Home Assistant e fa partire l'automazione.",
        "a_s_time": "Arriva l'orario", "a_s_sun": "Alba o tramonto", "a_s_other": "Scatta il trigger",
        "a_s_start": "Home Assistant si avvia", "a_s_stop": "Home Assistant si sta spegnendo",
        "a_trigger_start": "il sistema si avvia", "a_trigger_stop": "il sistema si spegne", "a_action_notify": "manda una notifica",
        "a_s_trig_more": "{name} e altri {n}", "a_trigger_dev_more": "si attiva {name} (o uno degli altri {n})",
        "a_t_internal": "Il trigger nasce dentro Home Assistant.",
        "a_s_eval": "Home Assistant valuta l'automazione", "a_t_eval": "Controlla le condizioni e decide cosa fare.",
        "a_s_act": "Comanda {name}", "a_t_act_local": "Il comando arriva al dispositivo in casa.",
        "a_t_act_cloud": "Il comando passa dal cloud {cloud}.",
        "a_s_notify": "Manda una notifica", "a_s_helper": "Aggiorna {name}", "a_t_helper": "Cambia un'entità interna di Home Assistant.",
        "a_off_local": "Funziona anche senza internet.",
        "a_off_cloud": "Senza internet non si completa: passa da {cloud}.",
        "a_off_unknown": "Non si sa se funziona senza internet: una parte non è stata letta.",
        "u_title": "Una parte non letta",
        "u_text": "La mappa non sa dove arriva questa parte. Il flusso usa anche: {why}.",
        "u_why": {"template": "valori calcolati da un modello mentre gira",
                  "area": "destinatari indicati per area, piano, etichetta o dispositivo",
                  "nested": "script, scene, gruppi o entità calcolate, che la mappa non apre",
                  "other": "azioni o entità di cui non si conosce il percorso"},
        "time_at": "alle {at}", "sunrise": "all'alba", "sunset": "al tramonto",
        # security
        "sec_title_amazon": "Cosa sa Amazon", "sec_title_nabu": "Cosa passa da Nabu Casa",
        "sec_title_offline": "Se cade internet",
        "sec_sum_amazon": "Quello che Amazon riceve dalla casa: voce, stato degli Echo e le entità che le hai esposto.",
        "sec_sum_nabu": "Il tunnel verso Nabu Casa: da qui passano app da fuori, assistenti vocali, webhook e backup.",
        "sec_sum_offline": "Quello che smette di funzionare senza internet. Il resto continua in casa.",
        "sec_off_amazon": "Senza internet Amazon non riceve niente, e gli Echo non capiscono comandi.",
        "sec_off_nabu": "Senza internet il tunnel cade: niente app da fuori, voce e backup remoti.",
        "sec_off_offline": "Questo scenario è proprio il caso senza internet.",
        "s_voice": "La voce va ad Amazon", "s_voice_t": "Ogni frase detta all'Echo viene registrata e interpretata nei server Amazon.",
        "s_echo_state": "HA parla con gli Echo via cloud", "s_echo_state_t": "Alexa Media Player usa le API Amazon con le credenziali salvate in HA: volumi, media, annunci.",
        "s_exposed": "Amazon conosce le entità esposte", "s_exposed_t": "La skill di Home Assistant riceve nome e stato delle entità esposte ad Alexa e può comandarle.",
        "s_exposed_g": "Google conosce le entità esposte", "s_exposed_g_t": "Google Assistant riceve nome e stato delle entità esposte e può comandarle.",
        "s_remote": "L'app entra da fuori", "s_remote_t": "Il tunnel lo apre HA verso Nabu Casa: sul router non serve nessuna porta aperta.",
        "s_hooks": "Webhook raggiungibili da internet", "s_hooks_t": "Indirizzi Nabu Casa che, chiamati da fuori, arrivano dritti a un'integrazione o automazione.",
        "s_backup": "Il backup esce di casa", "s_backup_t": "Una copia completa della configurazione va su {name}, cifrata con la chiave di backup.",
        "s_stop": "Si ferma {name}", "s_stays": "Resta in casa", "s_stays_t": "Funzionano ancora {n} gruppi di dispositivi locali, automazioni e app dentro casa.",
        "k_exposed": "Entità esposte", "k_sensitive": "Sensibili", "k_hooks": "Webhook", "k_dest": "Destinazione",
        "k_level": "Livello", "k_what": "Cosa esce",
        # flows
        "f_cloud": "Comandi e stati di {n} dispositivi passano dal cloud {name}.", "f_cloud1": "Comandi e stati del dispositivo passano dal cloud {name}.",
        "f_cloud_sens": "Passano dal cloud anche dispositivi di sicurezza ({items}).",
        "f_local": "Per alcuni modelli c'è un'alternativa locale: {alt}.",
        "f_local_cam": "Per le videocamere {alt} dà solo istantanee e movimento, non il video dal vivo.",
        "f_voice": "{name} riceve {n} entità esposte tramite Nabu Casa.",
        "f_voice_sens": "Tra queste ci sono comandi sensibili: {items}.",
        "f_remote": "Accesso remoto attivo: l'app da fuori passa dal tunnel cifrato di Nabu Casa.",
        "f_hooks": "{n} webhook di Nabu Casa ricevono chiamate da internet.",
        "f_push": "Titolo e testo delle notifiche passano dai server push di Apple o Google.",
        "f_backup": "Backup automatici inviati a {name}, cifrati.",
        "f_analytics": "Statistiche anonime inviate a Home Assistant: {items}.",
        "app_info": "{name}, un'app del Supervisor: gira sulla stessa macchina di Home Assistant.",
        "app_tailscale": "Tailscale, un'app del Supervisor: collega la macchina alla tua rete privata. Il traffico passa dal servizio Tailscale.",
        "f_addon": "L'add-on {name} apre un canale verso l'esterno.",
        "f_url": "È impostato un indirizzo esterno ({url}) che non è di Nabu Casa: controlla le porte aperte sul router.",
        "f_object": "Servizio esterno aggiunto a mano.",
        "lvl_warn": "da controllare", "lvl_info": "informativo",
        "kinds": {"video": "video", "media": "media e voce", "security": "sicurezza", "location": "posizione",
                  "climate": "clima", "commands": "comandi", "readings": "letture",
                  "config": "configurazione completa", "notify": "notifiche", "stats": "statistiche"},
        "voice_alexa": "Alexa", "voice_google": "Google", "via_nabu": "via Nabu Casa",
        "analytics": "Statistiche HA", "analytics_sub": "analytics",
        "addon_sub": "add-on", "backup_sub": "backup",
        "an_items": {"base": "installazione", "usage": "integrazioni usate", "statistics": "numeri del sistema",
                     "diagnostics": "errori", "snapshots": "dati dei dispositivi"},
        # Node-RED
        "nr_sub": "flussi", "nr_info": "Node-RED: letti {chains} flussi in {tabs} schede. I nodi function ({logic}) contengono JavaScript che non viene analizzato: compaiono come logica non analizzata.",
        "nr_info_err": "Node-RED è configurato ma non si riesce a leggere: {reason}.",
        "nr_info_app": "Node-RED, un'app del Supervisor: gira sulla stessa macchina di Home Assistant.",
        "nr_info_remote": "Node-RED, letto dall'indirizzo impostato nelle Opzioni.",
        "nr_err": {"unreachable": "indirizzo non raggiungibile", "login": "utente o password non accettati",
                   "tls": "certificato non accettato", "plain_http": "il server vuole https", "page": "ha risposto con una pagina web", "status": "risposta inattesa dal server", "format": "risposta non riconosciuta",
                   "not_running": "l'app Node-RED non è in esecuzione", "forbidden": "l'app ha rifiutato l'utente (serve un amministratore)", "session": "sessione con l'app non aperta", "no_app": "app Node-RED non trovata"},
        "nr_title": "Node-RED · {tab} · {name}", "nr_group": "Node-RED",
        "nr_summary": "Scheda {tab}: {nt} trigger e {na} azioni{logic}.",
        "nr_summary_logic": " (logica non analizzata: {k} nodi function)",
        "nr_s_state": "{name} cambia stato", "nr_t_state": "Home Assistant manda il cambio di stato a Node-RED, collegato via websocket.",
        "nr_s_pattern": "Cambia un'entità che corrisponde a {pattern}",
        "nr_s_any": "Cambia un'entità", "nr_s_event": "Scatta l'evento {name}",
        "nr_t_event": "Home Assistant gira l'evento a Node-RED.",
        "nr_s_mqtt": "Arriva un messaggio su {topic}", "nr_t_mqtt": "Il broker lo consegna a Node-RED, iscritto al topic.",
        "nr_s_http_in": "Qualcuno chiama {path}", "nr_t_http_in": "Node-RED risponde su un suo endpoint HTTP.",
        "nr_s_webhook": "Arriva un webhook", "nr_t_webhook": "Home Assistant riceve la chiamata e la gira a Node-RED.",
        "nr_s_inject": "Il flusso parte da solo", "nr_t_inject": "Lo avvia un timer o un pulsante dentro Node-RED.",
        "nr_s_run": "Node-RED esegue il flusso", "nr_t_run": "{n} nodi nella scheda {tab}.",
        "nr_t_logic": "{n} nodi nella scheda {tab}. {k} sono nodi function: JavaScript non analizzato, quello che fanno non è sulla mappa.",
        "nr_s_logic": "Logica non analizzata",
        "nr_s_service": "Comanda {name}", "nr_t_service": "Node-RED chiede a Home Assistant di eseguire il servizio.",
        "nr_s_service_other": "Chiama {service}", "nr_s_service_dyn": "Chiama un servizio scelto a runtime",
        "nr_s_event_out": "Lancia l'evento {name}", "nr_t_event_out": "Node-RED manda l'evento a Home Assistant.",
        "nr_s_mqtt_out": "Pubblica su {topic}", "nr_t_mqtt_out": "Node-RED pubblica direttamente sul broker, senza passare da Home Assistant.",
        "nr_s_http": "Chiama {host}", "nr_t_http": "Node-RED manda una richiesta HTTP fuori casa.",
        "nr_s_http_dyn": "Chiama un indirizzo costruito a runtime",
        "nr_t_http_dyn": "L'indirizzo si decide mentre il flusso gira, quindi non si sa dove vada.",
        "f_nr_http": "Il flusso Node-RED \"{tab}\" chiama {host}: quello che porta la richiesta esce di casa.",
        "k_flow": "Flusso", "k_nodes": "Nodi", "k_logic": "Logica non analizzata", "k_method": "Metodo",
        "k_host": "Host", "k_path": "Percorso", "k_event": "Evento",
        "shared_info": "{n} di questi compaiono anche in un'altra integrazione: {examples}.",
        "wh_title": "Webhook", "wh_cloud": "raggiungibile da internet tramite Nabu Casa",
        "wh_local": "solo dalla rete di casa", "wh_open": "raggiungibile ovunque arrivi Home Assistant",
        "wh_nodered": "endpoint di Node-RED, sull'indirizzo di Node-RED",
        "wh_src_auto": "Automazione {name}", "wh_src_node": "Node-RED · {tab}", "wh_src_other": "Registrato da {name}",
    },
    "en": {
        "title": "How messages travel in our home",
        "note": "Map generated by Home Flow Explorer. Topics and payloads are examples.",
        "router": "Router", "router_sub": "home network", "ha": "Home Assistant",
        "host": "Server", "mqtt": "MQTT", "mqtt_sub": "broker", "z2m": "Z2M", "z2m_sub": "Zigbee2MQTT",
        "coord": "Coordinator", "coord_sub": "Zigbee", "zw_coord": "Controller", "zw_sub": "Z-Wave",
        "matter": "Matter", "matter_sub": "server",
        "phones": "Phones", "phones_mixed": "Companion apps",
        "pkind": {"phone": "phone", "tablet": "tablet", "watch": "watch", "computer": "computer"}, "phones_sub": "{n} apps", "away": "Phone", "away_sub": "away",
        "nabu": "Nabu Casa", "nabu_sub": "remote access", "push": "Push service", "push_apns": "APNs",
        "push_fcm": "FCM", "push_both": "APNs / FCM", "cloud_sub": "cloud",
        "devices": "{n} devices", "device": "1 device",
        "iot": {
            "local_push": "local, instant updates", "local_polling": "local, polled",
            "cloud_push": "cloud, instant updates", "cloud_polling": "cloud, polled",
            "assumed_state": "assumed state", "calculated": "calculated",
        },
        "group_info": "{n} devices from the {name} integration ({iot}). For example: {examples}.",
        "cloud_info": "The cloud used by the {name} integration: commands and states go through it.",
        "nabu_info": "Encrypted tunnel opened by Home Assistant to Nabu Casa, used by the app away from home and by voice assistants.",
        "push_info": "The service that delivers Home Assistant app notifications to phones.",
        "phones_info": "Devices with the Home Assistant app: {names}.",
        "away_info": "Your phone on mobile data, with the Home Assistant app.",
        "ha_info": "The hub: integrations, automations and the interface.",
        "mqtt_info": "MQTT broker for Zigbee2MQTT and devices that speak MQTT.",
        "z2m_info": "Translates Zigbee messages into MQTT and back.",
        "coord_info": "The stick or gateway that talks to the Zigbee network.",
        "zw_info": "The controller that talks to the Z-Wave network.",
        "matter_info": "The Matter Server that talks to Matter devices.",
        "router_info": "Your home router.",
        "infra_info": "Found by the {name} integration.",
        "nas_info": "NAS found by the {name} integration.",
        "g_light": "I turn on {name} from the app", "g_switch": "I turn on {name} from the app",
        "g_cover": "I open {name} from the app", "g_climate": "I change the temperature of {name}",
        "g_fan": "I turn on {name} from the app", "g_media_player": "I turn on {name} from the app",
        "g_lock": "I unlock {name} from the app", "g_valve": "I open {name} from the app",
        "g_vacuum": "I start {name} from the app", "g_default": "I control {name} from the app",
        "g_summary_local": "From the app to {name}: the command stays home, through {path}.",
        "g_summary_cloud": "From the app to {name}: the command goes through the {cloud} cloud.",
        "off_local": "Works without internet: everything stays home.",
        "off_cloud": "Does not work without internet: it goes through the {cloud} cloud.",
        "s_tap": "You tap {name} in the app", "s_tap_t": "The app talks to Home Assistant on the home network and asks for the command.",
        "s_ui": "Command from the interface", "s_ui_t": "The command starts from the Home Assistant interface.",
        "s_cmd": "The command reaches the device",
        "t_zigbee2mqtt": "Home Assistant publishes the command on MQTT, Zigbee2MQTT turns it into a Zigbee message and the coordinator sends it.",
        "t_zha": "Home Assistant hands the command to the Zigbee coordinator, which sends it.",
        "t_deconz": "Home Assistant hands the command to the deCONZ gateway, which sends it over Zigbee.",
        "t_zwave": "Home Assistant hands the command to the Z-Wave controller, which sends it.",
        "t_mqtt": "Home Assistant publishes the command on the MQTT broker: the device is subscribed and runs it.",
        "t_matter": "Home Assistant hands the command to the Matter Server, which sends it to the device on the local network.",
        "t_cloud": "The {name} integration calls the vendor cloud, which forwards the command to the device.",
        "t_local": "Home Assistant controls the device on the local network with the {name} integration.",
        "t_local_generic": "Home Assistant controls the device on the local network with its integration.",
        "others": "Others", "others_info": "{n} local devices from different integrations: {names}.",
        "s_push": "The device confirms its state",
        "t_push": "The device sends its new state right away: this confirmation is what updates the interface.",
        "t_push_cloud": "The new state goes through the cloud before reaching Home Assistant.",
        "s_poll": "Home Assistant reads the state again",
        "t_poll": "The integration polls: Home Assistant asks for the state every so often, so the confirmation can take a few seconds.",
        "s_app": "The app updates", "t_app": "Home Assistant sends the new state to the app.",
        "k_service": "Action", "k_entity": "Entity", "k_topic": "Topic", "k_payload": "Payload",
        "k_integration": "Integration", "k_class": "Type", "k_note": "Note", "k_example": "example",
        "k_trigger": "Trigger", "k_automation": "Automation", "k_conditions": "Conditions", "k_mode": "Mode",
        "k_cloud": "Cloud",
        "n_title": "A notification reaches my phone",
        "n_summary": "Home Assistant hands the notification to the push service, which delivers it to the phone.",
        "n_off": "Without internet the notification does not arrive: it goes through the push servers.",
        "n_s1": "Home Assistant sends the notification", "n_t1": "The app notification action hands the message to the phone's push service.",
        "n_s2": "It reaches the phone", "n_t2": "The push service delivers it, at home or away.",
        "v_title": "I ask Alexa to turn on {name}",
        "v_summary": "Your voice goes to Amazon, Amazon hands the command to Nabu Casa and Home Assistant turns on {name}.",
        "v_off": "Without internet Alexa understands nothing: speech recognition happens in the cloud.",
        "v_s1": "You talk to the Echo", "v_t1": "The Echo records the phrase and sends it to Amazon.",
        "v_s2": "Amazon calls Nabu Casa", "v_t2": "The Home Assistant skill receives the command for the exposed entity.",
        "v_s3": "Through the tunnel", "v_t3": "The command reaches Home Assistant through the Nabu Casa tunnel, with no open ports.",
        "v_note": "only if the entity is exposed to Alexa",
        "e_title": "A {tech} sensor changes state",
        "e_summary": "{name} sends its new state to Home Assistant.",
        "e_s1": "{name} detects something", "e_t1": "The sensor wakes up and sends its new state over its network.",
        "e_s2": "It reaches Home Assistant", "e_t2": "Home Assistant updates the entity, which can start automations from here.",
        "a_summary": "When {trigger}, Home Assistant {action}.",
        "a_trigger_dev": "{name} changes", "a_trigger_time": "the set time comes", "a_trigger_sun": "the sun rises or sets",
        "a_trigger_other": "the trigger fires", "a_action_dev": "controls {name}", "a_action_other": "runs the actions",
        "a_s_trig": "{name} changes", "a_t_trig": "The state change reaches Home Assistant and starts the automation.",
        "a_s_time": "The time comes", "a_s_sun": "Sunrise or sunset", "a_s_other": "The trigger fires",
        "a_s_start": "Home Assistant starts", "a_s_stop": "Home Assistant is shutting down",
        "a_trigger_start": "the system starts", "a_trigger_stop": "the system shuts down", "a_action_notify": "sends a notification",
        "a_s_trig_more": "{name} and {n} more", "a_trigger_dev_more": "{name} (or one of {n} others) fires",
        "a_t_internal": "The trigger starts inside Home Assistant.",
        "a_s_eval": "Home Assistant runs the automation", "a_t_eval": "It checks the conditions and decides what to do.",
        "a_s_act": "Controls {name}", "a_t_act_local": "The command reaches the device at home.",
        "a_t_act_cloud": "The command goes through the {cloud} cloud.",
        "a_s_notify": "Sends a notification", "a_s_helper": "Updates {name}", "a_t_helper": "Changes an internal Home Assistant entity.",
        "a_off_local": "Works without internet.",
        "a_off_cloud": "Does not complete without internet: it goes through {cloud}.",
        "a_off_unknown": "Whether it works without internet is not known: part of it was not read.",
        "u_title": "A part that was not read",
        "u_text": "The map does not know where this part goes. The flow also uses: {why}.",
        "u_why": {"template": "values a template works out while it runs",
                  "area": "targets given by area, floor, label or device",
                  "nested": "scripts, scenes, groups or calculated entities, which the map does not open",
                  "other": "actions or entities whose path is not known"},
        "time_at": "at {at}", "sunrise": "at sunrise", "sunset": "at sunset",
        # security
        "sec_title_amazon": "What Amazon knows", "sec_title_nabu": "What goes through Nabu Casa",
        "sec_title_offline": "If the internet goes down",
        "sec_sum_amazon": "What Amazon gets from the house: your voice, the Echo devices' state and the entities you exposed.",
        "sec_sum_nabu": "The tunnel to Nabu Casa: remote app access, voice assistants, webhooks and backups go through it.",
        "sec_sum_offline": "What stops working without internet. Everything else keeps running at home.",
        "sec_off_amazon": "Without internet Amazon gets nothing, and the Echo devices understand no commands.",
        "sec_off_nabu": "Without internet the tunnel drops: no remote app, voice or remote backups.",
        "sec_off_offline": "This flow is the no-internet case itself.",
        "s_voice": "Your voice goes to Amazon", "s_voice_t": "Every phrase said to an Echo is recorded and processed on Amazon's servers.",
        "s_echo_state": "HA talks to the Echo devices via the cloud", "s_echo_state_t": "Alexa Media Player uses Amazon's APIs with credentials stored in HA: volume, media, announcements.",
        "s_exposed": "Amazon knows the exposed entities", "s_exposed_t": "The Home Assistant skill receives the name and state of entities exposed to Alexa and can control them.",
        "s_exposed_g": "Google knows the exposed entities", "s_exposed_g_t": "Google Assistant receives the name and state of exposed entities and can control them.",
        "s_remote": "The app comes in from outside", "s_remote_t": "Home Assistant opens the tunnel to Nabu Casa: no open port is needed on the router.",
        "s_hooks": "Webhooks reachable from the internet", "s_hooks_t": "Nabu Casa addresses that, when called from outside, go straight to an integration or automation.",
        "s_backup": "The backup leaves the house", "s_backup_t": "A full copy of the configuration goes to {name}, encrypted with the backup key.",
        "s_stop": "{name} stops", "s_stays": "What stays home", "s_stays_t": "{n} groups of local devices, automations and the app at home keep working.",
        "k_exposed": "Exposed entities", "k_sensitive": "Sensitive", "k_hooks": "Webhooks", "k_dest": "Destination",
        "k_level": "Level", "k_what": "What leaves",
        "f_cloud": "Commands and states of {n} devices go through the {name} cloud.", "f_cloud1": "Commands and state of the device go through the {name} cloud.",
        "f_cloud_sens": "Security devices go through the cloud too ({items}).",
        "f_local": "Some models have a local alternative: {alt}.",
        "f_local_cam": "For cameras {alt} only gives snapshots and motion, not the live video.",
        "f_voice": "{name} receives {n} exposed entities through Nabu Casa.",
        "f_voice_sens": "They include sensitive controls: {items}.",
        "f_remote": "Remote access is on: the app away from home goes through the encrypted Nabu Casa tunnel.",
        "f_hooks": "{n} Nabu Casa webhooks accept calls from the internet.",
        "f_push": "Notification titles and text go through Apple's or Google's push servers.",
        "f_backup": "Automatic backups sent to {name}, encrypted.",
        "f_analytics": "Anonymous statistics sent to Home Assistant: {items}.",
        "app_info": "{name}, a Supervisor app: it runs on the same machine as Home Assistant.",
        "app_tailscale": "Tailscale, a Supervisor app: it joins the machine to your private network. Traffic goes through the Tailscale service.",
        "f_addon": "The {name} add-on opens a channel to the outside.",
        "f_url": "An external address is set ({url}) that is not Nabu Casa: check for open ports on the router.",
        "f_object": "External service added by hand.",
        "lvl_warn": "worth checking", "lvl_info": "informational",
        "kinds": {"video": "video", "media": "media and voice", "security": "security", "location": "location",
                  "climate": "climate", "commands": "commands", "readings": "readings",
                  "config": "full configuration", "notify": "notifications", "stats": "statistics"},
        "voice_alexa": "Alexa", "voice_google": "Google", "via_nabu": "via Nabu Casa",
        "analytics": "HA statistics", "analytics_sub": "analytics",
        "addon_sub": "add-on", "backup_sub": "backup",
        "an_items": {"base": "installation", "usage": "integrations in use", "statistics": "system figures",
                     "diagnostics": "errors", "snapshots": "device data"},
        # Node-RED
        "nr_sub": "flows", "nr_info": "Node-RED: {chains} flows read from {tabs} tabs. Function nodes ({logic}) hold JavaScript that is not analysed: they show up as logic not analysed.",
        "nr_info_err": "Node-RED is set up but could not be read: {reason}.",
        "nr_info_app": "Node-RED, a Supervisor app: it runs on the same machine as Home Assistant.",
        "nr_info_remote": "Node-RED, read from the address set in Options.",
        "nr_err": {"unreachable": "the address could not be reached", "login": "the user name or password was not accepted",
                   "tls": "the certificate was not accepted", "plain_http": "the server wants https", "page": "it answered with a web page", "status": "unexpected answer from the server", "format": "the answer was not recognised",
                   "not_running": "the Node-RED app is not running", "forbidden": "the app refused the user (an administrator is needed)", "session": "no session with the app could be opened", "no_app": "the Node-RED app was not found"},
        "nr_title": "Node-RED · {tab} · {name}", "nr_group": "Node-RED",
        "nr_summary": "Tab {tab}: {nt} triggers and {na} actions{logic}.",
        "nr_summary_logic": " (logic not analysed: {k} function nodes)",
        "nr_s_state": "{name} changes state", "nr_t_state": "Home Assistant sends the state change to Node-RED, which is connected over the websocket.",
        "nr_s_pattern": "An entity matching {pattern} changes",
        "nr_s_any": "An entity changes", "nr_s_event": "Event {name} fires",
        "nr_t_event": "Home Assistant passes the event to Node-RED.",
        "nr_s_mqtt": "A message arrives on {topic}", "nr_t_mqtt": "The broker delivers it to Node-RED, which is subscribed to the topic.",
        "nr_s_http_in": "Something calls {path}", "nr_t_http_in": "Node-RED answers on its own HTTP endpoint.",
        "nr_s_webhook": "A webhook arrives", "nr_t_webhook": "Home Assistant receives the call and passes it to Node-RED.",
        "nr_s_inject": "The flow starts by itself", "nr_t_inject": "A timer or a button inside Node-RED starts it.",
        "nr_s_run": "Node-RED runs the flow", "nr_t_run": "{n} nodes in the {tab} tab.",
        "nr_t_logic": "{n} nodes in the {tab} tab. {k} are function nodes: JavaScript that is not analysed, so what it does is not on the map.",
        "nr_s_logic": "Logic not analysed",
        "nr_s_service": "Commands {name}", "nr_t_service": "Node-RED asks Home Assistant to run the service.",
        "nr_s_service_other": "Calls {service}", "nr_s_service_dyn": "Calls a service chosen at run time",
        "nr_s_event_out": "Fires event {name}", "nr_t_event_out": "Node-RED sends the event to Home Assistant.",
        "nr_s_mqtt_out": "Publishes on {topic}", "nr_t_mqtt_out": "Node-RED publishes straight to the broker, without going through Home Assistant.",
        "nr_s_http": "Calls {host}", "nr_t_http": "Node-RED sends an HTTP request out of the house.",
        "nr_s_http_dyn": "Calls an address built at run time",
        "nr_t_http_dyn": "The address is decided while the flow runs, so there is no telling where it goes.",
        "f_nr_http": "The Node-RED flow \"{tab}\" calls {host}: whatever the request carries leaves the house.",
        "k_flow": "Flow", "k_nodes": "Nodes", "k_logic": "Logic not analysed", "k_method": "Method",
        "k_host": "Host", "k_path": "Path", "k_event": "Event",
        "shared_info": "{n} of them also appear in another integration: {examples}.",
        "wh_title": "Webhooks", "wh_cloud": "reachable from the internet through Nabu Casa",
        "wh_local": "home network only", "wh_open": "reachable wherever Home Assistant is reachable",
        "wh_nodered": "Node-RED endpoint, on the Node-RED address",
        "wh_src_auto": "Automation {name}", "wh_src_node": "Node-RED · {tab}", "wh_src_other": "Registered by {name}",
    },
}

# short names for the map; anything else uses the integration name
SHORT_NAMES = {
    "alexa_media": "Echo", "homekit_controller": "HomeKit", "meross_lan": "Meross", "braviatv": "Bravia",
    "tuya_local": "Tuya", "cast": "Cast", "apple_tv": "Apple TV", "google_assistant": "Google",
    "zcsazzurro": "ZCS Azzurro", "esphome": "ESPHome", "tasmota": "Tasmota", "hue": "Hue",
    "sonos": "Sonos", "philips_js": "Philips TV", "samsungtv": "Samsung TV", "webostv": "LG TV",
    "tplink": "TP-Link", "tuya": "Tuya", "xiaomi_miio": "Xiaomi", "smartthings": "SmartThings",
    "nest": "Nest", "ring": "Ring", "netatmo": "Netatmo", "reolink": "Reolink", "unifiprotect": "Protect",
}
TECH_NAMES = {"zigbee2mqtt": "Zigbee", "zha": "Zigbee", "deconz": "Zigbee", "zwave": "Z-Wave", "mqtt": "MQTT"}


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return s or "x"


def _hash(text: str) -> str:
    """Short stable digest, for ids that must not carry what they were made from (an email address, for example)."""
    return hashlib.sha256((text or "").encode()).hexdigest()[:8]


EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


def _scrub(value: Any) -> Any:
    """Replace any email address left in the output with a placeholder."""
    if isinstance(value, str):
        return EMAIL.sub("[email]", value)
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    if isinstance(value, dict):
        return {k: _scrub(v) for k, v in value.items()}
    return value


PERSONAL_KINDS = ("phone", "tablet", "watch", "computer")
_WATCH = re.compile(r"watch|wearable", re.I)
_TABLET = re.compile(r"ipad|tablet|\bsm-[tx]\d|pad\b", re.I)
_COMPUTER = re.compile(r"\bmac\b|macbook|imac|mac\d|[-_ ]mac[-_ ]|laptop|notebook|\bpc\b|desktop|windows|linux|computer", re.I)


def _personal_kind(d: dict) -> str:
    """Phone, tablet, watch or computer, from the model and the name the app reports."""
    model, name = d.get("model") or "", d.get("name") or ""
    for text in (model, name):
        if _WATCH.search(text):
            return "watch"
    for text in (model, name):
        if _TABLET.search(text):
            return "tablet"
    for text in (model, name):
        if _COMPUTER.search(text):
            return "computer"
    return "phone"


def _dedupe_personal(devices: list[dict]) -> list[dict]:
    """One entry per real device: the app registers the same watch or phone more than once."""
    seen: dict[tuple[str, str], dict] = {}
    for d in devices:
        key = (_personal_kind(d), re.sub(r"\s+", " ", (d.get("name") or d.get("model") or d["id"]).strip().lower()))
        seen.setdefault(key, d)
    return list(seen.values())


def _short(text: str, n: int = 16) -> str:
    text = (text or "").strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _is_template(v: Any) -> bool:
    return isinstance(v, str) and ("{{" in v or "{%" in v)


def _as_list(v: Any) -> list:
    if v is None:
        return []
    if isinstance(v, (list, tuple, set)):
        return [x for x in v if x is not None]
    return [v]


class Graph:
    """Nodes, edges and shortest paths."""

    def __init__(self) -> None:
        self.nodes: dict[str, dict] = {}
        self.edges: list[list[str]] = []
        self.adj: dict[str, set[str]] = {}

    def node(self, nid: str, **kw: Any) -> str:
        if nid not in self.nodes:
            self.nodes[nid] = {"id": nid, **kw}
            self.adj.setdefault(nid, set())
        return nid

    def edge(self, a: str, b: str, medium: str, guess: bool = False) -> None:
        """`guess`: Home Assistant does not say how these two are linked, the map assumes it."""
        if a == b or b in self.adj.get(a, set()):
            return
        self.edges.append([a, b, medium, "guess"] if guess else [a, b, medium])
        self.adj.setdefault(a, set()).add(b)
        self.adj.setdefault(b, set()).add(a)

    def path(self, a: str, b: str, avoid: set[str] | None = None) -> list[str]:
        if a == b:
            return [a]
        avoid = avoid or set()
        prev = {a: None}
        q = deque([a])
        while q:
            cur = q.popleft()
            for nxt in sorted(self.adj.get(cur, ())):
                if nxt in prev or (nxt in avoid and nxt != b):
                    continue
                prev[nxt] = cur
                if nxt == b:
                    out = [b]
                    while prev[out[-1]] is not None:
                        out.append(prev[out[-1]])
                    return out[::-1]
                q.append(nxt)
        return [a, b] if b in self.adj.get(a, set()) else [a]

    def via(self, *points: str) -> list[str]:
        out: list[str] = []
        for a, b in zip(points, points[1:]):
            seg = self.path(a, b)
            out.extend(seg if not out else seg[1:])
        return out or list(points[:1])


def build(snap: dict, opts: dict) -> dict:
    """Return the card configuration for a snapshot and the user's options."""
    lang = opts.get("language")
    if lang not in ("it", "en"):  # unset or "auto": follow the language Home Assistant gave us
        lang = snap.get("language") or "en"
    lang = "it" if str(lang).startswith("it") else "en"
    t = T[lang]
    g = Graph()
    integrations: dict[str, dict] = snap.get("integrations", {})
    excluded = set(opts.get(CONF_EXCLUDED) or [])
    devices = {d["id"]: {**d, "name": (d.get("name") or "").strip()} for d in snap.get("devices", [])}
    entities = snap.get("entities", [])
    ent_by_id = {e["entity_id"]: e for e in entities}
    ents_by_dev: dict[str, list[dict]] = {}
    for e in entities:
        if e.get("device_id") and not e.get("disabled"):
            ents_by_dev.setdefault(e["device_id"], []).append(e)
    entry_domains = {e["domain"] for e in snap.get("entries", []) if not e.get("disabled")}
    addons = {d["identifiers"][0][1] for d in devices.values()
              if d.get("identifiers") and d["identifiers"][0][0] == "hassio"}

    def iname(domain: str) -> str:
        return integrations.get(domain, {}).get("name") or domain.replace("_", " ").title()

    def iot(domain: str) -> str:
        return integrations.get(domain, {}).get("iot_class") or "local_push"

    # ---------------- infrastructure ----------------
    objects: list[dict] = list(opts.get(CONF_OBJECTS) or [])
    if not any(o.get("kind") == "router" for o in objects):
        objects.insert(0, {"id": "router", "name": t["router"], "kind": "router", "auto": True})
    boxes: list[dict] = [{"id": "ha_host", "label": opts.get(CONF_HOST_LABEL) or snap.get("host_label") or t["host"]}]
    # router first among net nodes: the card lays the first net node out as the router
    objects.sort(key=lambda o: 0 if o.get("kind") == "router" else 1)
    router_id = next(o["id"] for o in objects if o.get("kind") == "router")
    obj_box: dict[str, str] = {"home_assistant": "ha_host"}
    # replicas (a copy of a service on another machine) go inside the box of the machine they run on, so they come last
    for o in sorted(objects, key=lambda o: o.get("kind") == "replica"):
        zone = OBJECT_KINDS.get(o.get("kind", "other"), "device")
        extra = {}
        if o.get("kind") == "replica" and obj_box.get(o.get("connected_to") or ""):
            extra["box"] = obj_box[o["connected_to"]]
            obj_box[o["id"]] = extra["box"]
        elif zone == "server":
            boxes.append({"id": f"box_{o['id']}", "label": o.get("name")})
            extra["box"] = f"box_{o['id']}"
            obj_box[o["id"]] = extra["box"]
        g.node(o["id"], name=_short(o.get("name") or o["id"], 18), sub=_short(o.get("address") or "", 16),
               zone=zone, info=o.get("info") or "", origin="auto" if o.get("auto") else "manual", **extra)
    g.node("ha", name=t["ha"], sub=_short(snap.get("ha_address") or "", 16), zone="server", box="ha_host", info=t["ha_info"])
    ha_link = opts.get(CONF_HA_LINK) or router_id
    if ha_link not in g.nodes:
        ha_link = router_id
    g.edge("ha", ha_link, "cable")
    for o in objects:
        target = o.get("connected_to") or (None if o["id"] == router_id else router_id)
        if target == "home_assistant":
            target = "ha"
        if target and target in g.nodes and target != o["id"]:
            zone = g.nodes[o["id"]]["zone"]
            medium = o.get("medium") or ("internet" if zone == "cloud" else "cable")
            if o.get("kind") == "replica" and o.get("id") in obj_box and obj_box.get(target) == obj_box[o["id"]]:
                medium = "internal"
            g.edge(o["id"], target, medium)

    # auto-detected network gear and NAS
    infra_ids: dict[str, str] = {}
    for d in devices.values():
        dom = d.get("domain")
        if not dom or dom in excluded or d.get("disabled") or d.get("via"):
            continue
        if d.get("entry_type") == "service":
            continue
        if dom in NETWORK_DOMAINS or dom in NAS_DOMAINS:
            nid = "infra_" + d["id"][:8]
            is_nas = dom in NAS_DOMAINS
            extra = {}
            if is_nas:
                boxes.append({"id": f"box_{nid}", "label": _short(d["name"], 20)})
                extra["box"] = f"box_{nid}"
            g.node(nid, name=_short(d["name"], 16), sub=_short(d.get("model") or iname(dom), 16),
                   zone="server" if is_nas else "net",
                   info=(t["nas_info"] if is_nas else t["infra_info"]).format(name=iname(dom)), **extra)
            g.edge(nid, router_id, "cable", guess=True)
            infra_ids[d["id"]] = nid

    wifi = opts.get(CONF_WIFI) or ""
    if wifi.startswith("auto:"):
        wifi = infra_ids.get(wifi[5:], "")
    if wifi not in g.nodes:
        aps = [nid for nid in infra_ids.values() if g.nodes[nid]["zone"] == "net"]
        user_aps = [o["id"] for o in objects if o.get("kind") == "access_point"]
        wifi = (user_aps or aps or [router_id])[0]

    # ---------------- device groups ----------------
    def tech_of(d: dict) -> str:
        dom = d.get("domain")
        ids = [i[1] for i in d.get("identifiers") or [] if len(i) > 1 and isinstance(i[1], str)]
        via = devices.get(d.get("via") or "")
        if any(i.startswith("zigbee2mqtt_") for i in ids) or (via and (via.get("manufacturer") == "Zigbee2MQTT")):
            return "zigbee2mqtt"
        if dom == "zwave_js":
            return "zwave"
        return dom or ""

    groups: dict[str, dict] = {}
    phones: list[dict] = []
    for d in devices.values():
        dom = d.get("domain")
        if not dom or d.get("disabled") or d.get("entry_type") == "service":
            continue
        if dom == "mobile_app":
            phones.append(d)
            continue
        if dom in excluded or dom in IGNORE_DOMAINS or dom in NETWORK_DOMAINS or dom in NAS_DOMAINS:
            continue
        ids = [i[1] for i in d.get("identifiers") or [] if len(i) > 1 and isinstance(i[1], str)]
        if any(i.startswith("zigbee2mqtt_bridge") for i in ids):
            continue
        tech = tech_of(d)
        info = integrations.get(dom, {})
        if tech not in ZIGBEE_TECH and dom != "mqtt" and (
                info.get("type") in IGNORE_TYPES or info.get("iot_class") == "calculated"):
            continue
        grp = groups.setdefault(tech, {"tech": tech, "domain": dom, "devices": [], "domains": Counter()})
        grp["devices"].append(d)
        for e in ents_by_dev.get(d["id"], []):
            grp["domains"][e["entity_id"].split(".")[0]] += 1

    phones = _dedupe_personal(phones)
    for p in phones:
        p["kind"] = _personal_kind(p)

    # entities without a device created by MQTT (e.g. relays configured in YAML)
    mqtt_loose = [e for e in entities if e.get("platform") == "mqtt" and not e.get("device_id")
                  and not e.get("disabled") and e["entity_id"].split(".")[0] in CONTROL_PRIORITY]
    if mqtt_loose and "mqtt" not in excluded:
        grp = groups.setdefault("mqtt", {"tech": "mqtt", "domain": "mqtt", "devices": [], "domains": Counter()})
        grp["loose"] = mqtt_loose
        for e in mqtt_loose:
            grp["domains"][e["entity_id"].split(".")[0]] += 1

    # single local devices from many small integrations: one "other devices" node instead of ten
    alias: dict[str, str] = {}
    small = [k for k, gp in groups.items() if k not in ZIGBEE_TECH and k != "mqtt" and len(gp["devices"]) <= 1
             and not iot(gp["domain"]).startswith("cloud") and not gp.get("loose")]
    if len(small) >= 3:
        other = {"tech": "altri", "domain": "altri", "devices": [], "domains": Counter(), "members": []}
        for k in small:
            gp = groups.pop(k)
            other["devices"] += gp["devices"]
            other["domains"].update(gp["domains"])
            other["members"].append(iname(gp["domain"]))
            alias[k] = "altri"
        groups["altri"] = other

    def group_of(d: dict | None) -> dict | None:
        if not d:
            return None
        gp = groups.get(alias.get(tech_of(d), tech_of(d)))
        return gp if gp and d in gp["devices"] else None

    # ---------------- hubs inside the HA box ----------------
    has_mqtt = "mqtt" in entry_domains or any(gp["tech"] in ("zigbee2mqtt", "mqtt") for gp in groups.values())
    if has_mqtt:
        g.node("mqtt", name=t["mqtt"], sub=t["mqtt_sub"], zone="server", box="ha_host", info=t["mqtt_info"])
        g.edge("ha", "mqtt", "internal")
    zig_hub: dict[str, str] = {}
    if "zigbee2mqtt" in groups:
        g.node("z2m", name=t["z2m"], sub=t["z2m_sub"], zone="server", box="ha_host", info=t["z2m_info"], origin="auto")
        g.edge("mqtt", "z2m", "internal")
        g.node("coord", name=t["coord"], sub=t["coord_sub"], zone="server", box="ha_host", info=t["coord_info"], origin="auto")
        g.edge("z2m", "coord", "internal")
        zig_hub["zigbee2mqtt"] = "coord"
    for tech, label in (("zha", "coord"), ("deconz", "coord")):
        if tech in groups:
            nid = "coord_" + tech
            g.node(nid, name=t["coord"], sub=t["coord_sub"], zone="server", box="ha_host", info=t["coord_info"], origin="auto")
            g.edge("ha", nid, "internal")
            zig_hub[tech] = nid
    if "zwave" in groups:
        g.node("zw", name=t["zw_coord"], sub=t["zw_sub"], zone="server", box="ha_host", info=t["zw_info"], origin="auto")
        g.edge("ha", "zw", "internal")
        zig_hub["zwave"] = "zw"
    apps = [a for a in snap.get("apps") or [] if a.get("started", True)]
    for a in apps:
        if a["name"] == "Mosquitto":
            if "mqtt" in g.nodes:
                g.nodes["mqtt"]["sub"] = "Mosquitto"
            continue
        if a["name"] == "Tailscale":
            info = t["app_tailscale"]
        else:
            info = t["app_info"].format(name=a["name"])
        nid = "app_" + _slug(a["name"])
        g.node(nid, name=_short(a["name"], 12), sub=t["addon_sub"], zone="server", box="ha_host", info=info)
        g.edge("ha", nid, "internal")
        if a["name"] == "Node-RED" and "mqtt" in g.nodes:
            g.edge("mqtt", nid, "internal")
    nr = snap.get("nodered")  # None when no address is set
    nr_ok = bool(nr) and "error" not in nr
    nr_id = "app_node_red" if "app_node_red" in g.nodes else None
    if nr is not None:
        if nr_ok:
            nr_text = t["nr_info"].format(chains=len(nr["chains"]), tabs=nr["tabs"], logic=nr.get("unanalysed", 0))
        else:
            nr_text = t["nr_info_err"].format(reason=t["nr_err"].get(nr.get("error"), nr.get("error")))
        if nr_id is None:
            boxes.append({"id": "box_nodered", "label": "Node-RED"})
            g.node("nodered", name="Node-RED", sub=t["nr_sub"], zone="server", box="box_nodered",
                   info=f"{t['nr_info_remote']} {nr_text}", origin="nodered" if nr_ok else "manual")
            g.edge("nodered", "ha", "cable")
            nr_id = "nodered"
        else:
            g.nodes[nr_id]["info"] = f"{t['nr_info_app']} {nr_text}"
            if nr_ok:
                g.nodes[nr_id]["origin"] = "nodered"
    nr_chains = nr["chains"] if nr_ok else []

    if "matter" in groups:
        g.node("matter_srv", name=t["matter"], sub=t["matter_sub"], zone="server", box="ha_host", info=t["matter_info"], origin="auto")
        g.edge("ha", "matter_srv", "internal")

    # ---------------- cloud nodes ----------------
    has_nabu = "cloud" in entry_domains
    if has_nabu:
        g.node("nabu", name=t["nabu"], sub=t["nabu_sub"], zone="cloud", info=t["nabu_info"])
        g.edge("nabu", router_id, "internet")
    if phones:
        mans = {(p.get("manufacturer") or "").lower() for p in phones}
        apple = any("apple" in m for m in mans)
        other = any(m and "apple" not in m for m in mans)
        sub = t["push_both"] if apple and other else (t["push_apns"] if apple else t["push_fcm"])
        g.node("push", name=t["push"], sub=sub, zone="cloud", info=t["push_info"], origin="auto")
        g.edge("push", router_id, "internet")
        if has_nabu:
            g.node("away", name=t["away"], sub=t["away_sub"], zone="cloud", info=t["away_info"], origin="auto")
            g.edge("away", "nabu", "internet")
            g.edge("push", "away", "internet")

    # ---------------- group nodes ----------------
    def cloud_of(grp: dict) -> str | None:
        return f"cloud_{grp['domain']}" if iot(grp["domain"]).startswith("cloud") else None

    ordered = sorted(groups.values(), key=lambda gp: (gp["tech"] not in ZIGBEE_TECH, -len(gp["devices"]) - len(gp.get("loose", []))))
    for grp in ordered:
        tech, dom = grp["tech"], grp["domain"]
        nid = "grp_" + _slug(tech)
        grp["node"] = nid
        n = len(grp["devices"]) + len(grp.get("loose", []))
        names = [d.get("name") for d in grp["devices"][:4] if d.get("name")]
        if not names:
            names = [e.get("name") or e["entity_id"] for e in grp.get("loose", [])[:4]]
        display = t["others"] if tech == "altri" else (TECH_NAMES.get(tech) or SHORT_NAMES.get(dom) or iname(dom))
        info_txt = (t["others_info"].format(n=n, names=", ".join(grp["members"])) if tech == "altri" else
                    t["group_info"].format(n=n, name=iname(dom) if tech not in TECH_NAMES else TECH_NAMES[tech],
                                           iot=t["iot"].get(iot(dom), iot(dom)), examples=", ".join(names)))
        members = []
        for d in grp["devices"]:
            m = {"name": d.get("name") or d.get("model") or "?"}
            also = [iname(x) for x in d.get("domains") or [] if x != d.get("domain") and x not in IGNORE_DOMAINS
                    and x not in excluded]
            if also:
                m["also"] = also
            if tech == "altri":
                m["from"] = iname(d["domain"])
            members.append(m)
        members += [{"name": e.get("name") or e["entity_id"]} for e in grp.get("loose", [])]
        members.sort(key=lambda m: m["name"].lower())
        shared = [m for m in members if m.get("also")]
        if shared:
            info_txt += " " + t["shared_info"].format(
                n=len(shared), examples=", ".join(f"{m['name']} ({', '.join(m['also'])})" for m in shared[:3]))
        g.node(nid, name=_short(display, 12), sub=f"×{n}", zone="device", info=info_txt,
               members=members[:60], members_more=max(0, len(members) - 60), shared=len(shared),
               origin="auto" if tech == "altri" else "ha")
        if tech in zig_hub:
            g.edge(zig_hub[tech], nid, "zigbee")
        else:
            g.edge(wifi, nid, "wifi", guess=True)
        cloud = cloud_of(grp)
        if cloud and tech not in ZIGBEE_TECH:
            g.node(cloud, name=_short(SHORT_NAMES.get(dom) or iname(dom), 12), sub=t["cloud_sub"], zone="cloud",
                   info=t["cloud_info"].format(name=iname(dom)), origin="auto")
            g.edge(cloud, router_id, "internet")
            grp["cloud"] = cloud
        grp["display"] = display
    # Amazon <-> Nabu Casa for voice requests
    if has_nabu and "alexa_media" in groups and groups["alexa_media"].get("cloud"):
        g.edge(groups["alexa_media"]["cloud"], "nabu", "internet")

    if phones:
        pn = [f"{p['name']} ({t['pkind'][p['kind']]})" for p in phones if p.get("name")]
        mixed = any(p["kind"] != "phone" for p in phones)
        g.node("phones", name=t["phones_mixed"] if mixed else t["phones"], sub=f"×{len(phones)}", zone="device",
               info=t["phones_info"].format(names=", ".join(pn)))
        g.edge(wifi, "phones", "wifi", guess=True)

    # ---------------- helpers for scenarios ----------------
    def ent_device(eid: str) -> dict | None:
        e = ent_by_id.get(eid)
        return devices.get(e["device_id"]) if e and e.get("device_id") else None

    def ent_group(eid: str) -> dict | None:
        e = ent_by_id.get(eid)
        if not e:
            return None
        if e.get("device_id"):
            return group_of(devices.get(e["device_id"]))
        if e.get("platform") == "mqtt" and "mqtt" in groups:
            return groups["mqtt"]
        return None

    def ent_label(eid: str) -> str:
        d = ent_device(eid)
        if d and d.get("name"):
            return d["name"]
        e = ent_by_id.get(eid)
        return (e or {}).get("name") or eid.split(".", 1)[-1].replace("_", " ")

    def platform_reach(domain: str | None) -> tuple[str | None, str | None]:
        """(cloud it goes through, reason it cannot be told). Both None: it stays in the house."""
        if domain in NESTED_DOMAINS:
            return None, "nested"
        if domain in LOCAL_DOMAINS:
            return None, None
        cls = (integrations.get(domain or "") or {}).get("iot_class") or ""
        if cls.startswith("cloud"):
            return iname(domain), None
        if cls.startswith("local"):
            return None, None
        return None, "nested" if cls == "calculated" else "other"

    def group_reach(grp: dict) -> tuple[str | None, str | None]:
        return (cloud_name(grp) if grp.get("cloud") else None), None

    def ent_reach(eid: str) -> tuple[str | None, str | None]:
        gp = ent_group(eid)
        if gp:
            return group_reach(gp)
        dom = eid.split(".")[0]
        if dom in NESTED_DOMAINS or dom in LOCAL_DOMAINS:
            return platform_reach(dom)
        return platform_reach((ent_by_id.get(eid) or {}).get("platform"))

    def dev_reach(did: str) -> tuple[str | None, str | None]:
        gp = group_of(devices.get(did))
        return group_reach(gp) if gp else platform_reach((devices.get(did) or {}).get("domain"))

    def to_device(grp: dict) -> list[str]:
        tech = grp["tech"]
        if tech == "zigbee2mqtt":
            return g.via("ha", "mqtt", "z2m", "coord", grp["node"])
        if tech in zig_hub:
            return g.via("ha", zig_hub[tech], grp["node"])
        if tech == "mqtt":
            return g.via("ha", "mqtt", "ha", grp["node"]) if "mqtt" in g.nodes else g.via("ha", grp["node"])
        if tech == "matter" and "matter_srv" in g.nodes:
            return g.via("ha", "matter_srv", "ha", grp["node"])
        if grp.get("cloud"):
            return g.via("ha", grp["cloud"], grp["node"])
        return g.via("ha", grp["node"])

    def from_device(grp: dict) -> list[str]:
        tech = grp["tech"]
        if tech == "zigbee2mqtt":
            return g.via(grp["node"], "coord", "z2m", "mqtt", "ha")
        if tech in zig_hub:
            return g.via(grp["node"], zig_hub[tech], "ha")
        if tech == "mqtt" and "mqtt" in g.nodes:
            return g.via(grp["node"], "ha", "mqtt", "ha")
        if tech == "matter" and "matter_srv" in g.nodes:
            return g.via(grp["node"], "ha", "matter_srv", "ha")
        if grp.get("cloud"):
            return g.via(grp["node"], grp["cloud"], "ha")
        return g.via(grp["node"], "ha")

    def cmd_text(grp: dict) -> str:
        tech = grp["tech"]
        if grp.get("cloud"):
            return t["t_cloud"].format(name=iname(grp["domain"]))
        if tech == "altri":
            return t["t_local_generic"]
        key = "t_" + tech
        return t[key] if key in t else t["t_local"].format(name=iname(grp["domain"]))

    def is_push(grp: dict) -> bool:
        return grp["tech"] in ZIGBEE_TECH or iot(grp["domain"]).endswith("push") or grp["tech"] == "mqtt"

    def cloud_name(grp: dict) -> str:
        return iname(grp["domain"])

    def payload_rows(grp: dict, domain: str, dev_name: str) -> list[list[str]]:
        if grp["tech"] == "zigbee2mqtt":
            pl = '{"state": "ON"}' if domain in ("light", "switch", "fan") else '{"...": "..."}'
            return [[t["k_topic"], f"zigbee2mqtt/{dev_name}/set"], [t["k_payload"], pl], [t["k_note"], t["k_example"]]]
        if grp["tech"] == "altri":
            return []
        return [[t["k_integration"], iname(grp["domain"])], [t["k_class"], t["iot"].get(iot(grp["domain"]), "")]]

    # entities that automations and Node-RED flows actually use: the examples start from those
    used_ents: set[str] = set()
    for a in snap.get("automations", []):
        r = _analyze(a.get("config") or {})
        used_ents.update(r["trigger_entities"])
        for _svc, eids, _dids in r["actions"]:
            used_ents.update(eids)
    for ch in nr_chains:
        for det in ch["triggers"] + ch["actions"]:
            used_ents.update(det.get("entities") or [])

    def example_entity(grp: dict, domain: str) -> tuple[str, str] | None:
        found: list[tuple[str, str]] = []
        for d in grp["devices"]:
            for e in ents_by_dev.get(d["id"], []):
                if e["entity_id"].startswith(domain + ".") and not e.get("entity_category"):
                    found.append((e["entity_id"], d.get("name") or e["entity_id"]))
        for e in grp.get("loose", []):
            if e["entity_id"].startswith(domain + "."):
                found.append((e["entity_id"], e.get("name") or e["entity_id"].split(".", 1)[1].replace("_", " ")))
        return next((f for f in found if f[0] in used_ents), found[0] if found else None)

    def service_for(domain: str) -> str:
        return {"cover": "cover.open_cover", "climate": "climate.set_temperature", "lock": "lock.unlock",
                "valve": "valve.open_valve", "vacuum": "vacuum.start", "lawn_mower": "lawn_mower.start_mowing"
                }.get(domain, f"{domain}.turn_on")

    def unread_step(node: str, why: set[str]) -> dict:
        return {"title": t["u_title"], "path": [node], "certainty": "unread",
                "text": t["u_text"].format(why="; ".join(t["u_why"][k] for k in t["u_why"] if k in why))}

    def offline_text(clouds: list[str], unread: bool) -> str:
        """Only say that a flow works without internet when all of it was read."""
        if clouds:
            return t["a_off_cloud"].format(cloud=", ".join(clouds))
        return t["a_off_unknown"] if unread else t["a_off_local"]

    scenarios: list[dict] = []

    # ---------------- gestures ----------------
    max_g = int(opts.get(CONF_MAX_GESTURES, DEFAULT_MAX_GESTURES))
    cands = []
    for grp in groups.values():
        for prio, domain in enumerate(CONTROL_PRIORITY):
            if grp["domains"].get(domain):
                cands.append((grp, domain, prio))
                break
    # spread: zigbee first, then local Wi-Fi, then cloud, then the rest by size
    def g_rank(c: tuple) -> tuple:
        grp, domain, prio = c
        kind = 0 if grp["tech"] in ZIGBEE_TECH else (2 if grp.get("cloud") else 1)
        return (kind, prio, -len(grp["devices"]))
    cands.sort(key=g_rank)
    seen_kinds: list = []
    picked = []
    for c in cands:
        k = 0 if c[0]["tech"] in ZIGBEE_TECH else (2 if c[0].get("cloud") else 1)
        if k not in seen_kinds:
            picked.append(c)
            seen_kinds.append(k)
    for c in cands:
        if c not in picked:
            picked.append(c)
    gesture_count = 0
    first_light: tuple | None = None
    for grp, domain, _ in picked:
        if gesture_count >= max_g:
            break
        ex = example_entity(grp, domain)
        if not ex:
            continue
        eid, dname = ex
        if first_light is None and domain in ("light", "switch") and not grp.get("cloud"):
            first_light = (grp, domain, eid, dname)
        steps = []
        if phones:
            steps.append({"title": t["s_tap"].format(name=dname), "path": g.via("phones", "ha"), "text": t["s_tap_t"],
                          "data": [[t["k_service"], service_for(domain)], [t["k_entity"], eid]]})
        else:
            steps.append({"title": t["s_ui"], "path": ["ha"], "text": t["s_ui_t"],
                          "data": [[t["k_service"], service_for(domain)], [t["k_entity"], eid]]})
        steps.append({"title": t["s_cmd"], "path": to_device(grp), "out": bool(grp.get("cloud")),
                      "text": cmd_text(grp), "data": payload_rows(grp, domain, dname)})
        if is_push(grp):
            steps.append({"title": t["s_push"], "path": from_device(grp), "out": bool(grp.get("cloud")),
                          "text": t["t_push_cloud"] if grp.get("cloud") else t["t_push"]})
        else:
            steps.append({"title": t["s_poll"], "path": from_device(grp), "out": bool(grp.get("cloud")),
                          "text": t["t_poll"]})
        if phones:
            steps.append({"title": t["s_app"], "path": g.via("ha", "phones"), "text": t["t_app"]})
        hops = [g.nodes[x]["name"] for x in to_device(grp)[1:-1]]
        summary = (t["g_summary_cloud"].format(name=dname, cloud=cloud_name(grp)) if grp.get("cloud")
                   else t["g_summary_local"].format(name=dname, path=", ".join(hops) or t["ha"]))
        scenarios.append({"id": f"g_{_slug(grp['tech'])}_{domain}", "group": "gesti",
                          "title": t.get("g_" + domain, t["g_default"]).format(name=dname),
                          "summary": summary,
                          "offline": t["off_cloud"].format(cloud=cloud_name(grp)) if grp.get("cloud") else t["off_local"],
                          "steps": steps})
        gesture_count += 1

    # voice
    if has_nabu and "alexa_media" in groups and groups["alexa_media"].get("cloud") and first_light and gesture_count < max_g + 1:
        grp, domain, eid, dname = first_light
        amz = groups["alexa_media"]
        steps = [
            {"title": t["v_s1"], "path": g.via(amz["node"], amz["cloud"]), "out": True, "text": t["v_t1"]},
            {"title": t["v_s2"], "path": g.via(amz["cloud"], "nabu"), "out": True, "text": t["v_t2"],
             "data": [[t["k_entity"], eid], [t["k_note"], t["v_note"]]]},
            {"title": t["v_s3"], "path": g.via("nabu", "ha"), "out": True, "text": t["v_t3"]},
            {"title": t["s_cmd"], "path": to_device(grp), "text": cmd_text(grp), "data": payload_rows(grp, domain, dname)},
        ]
        scenarios.append({"id": "g_voice", "group": "gesti", "title": t["v_title"].format(name=dname),
                          "summary": t["v_summary"].format(name=dname), "offline": t["v_off"], "steps": steps})

    # notification
    if phones and gesture_count < max_g + 2:
        main = next((p for p in phones if p["kind"] == "phone"), phones[0])
        notify = "notify.mobile_app_" + _slug(main.get("name") or "phone")
        steps = [
            {"title": t["n_s1"], "path": g.via("ha", "push"), "out": True, "text": t["n_t1"],
             "data": [[t["k_service"], notify]]},
            {"title": t["n_s2"], "path": g.via("push", "phones"), "out": True, "text": t["n_t2"]},
        ]
        scenarios.append({"id": "g_notify", "group": "gesti", "title": t["n_title"], "summary": t["n_summary"],
                          "offline": t["n_off"], "steps": steps})

    # a sensor event on the zigbee mesh
    for tech in ("zigbee2mqtt", "zha", "deconz", "zwave"):
        grp = groups.get(tech)
        if not grp:
            continue
        ex = example_entity(grp, "binary_sensor") or example_entity(grp, "sensor")
        if not ex:
            continue
        eid, dname = ex
        rows = [[t["k_entity"], eid]]
        if tech == "zigbee2mqtt":
            rows += [[t["k_topic"], f"zigbee2mqtt/{dname}"], [t["k_note"], t["k_example"]]]
        scenarios.append({"id": "g_sensor", "group": "gesti",
                          "title": t["e_title"].format(tech=TECH_NAMES.get(tech, tech)),
                          "summary": t["e_summary"].format(name=dname), "offline": t["off_local"],
                          "steps": [
                              {"title": t["e_s1"].format(name=dname), "path": g.via(grp["node"], zig_hub[tech]), "text": t["e_t1"]},
                              {"title": t["e_s2"], "path": g.via(zig_hub[tech], *(["z2m", "mqtt"] if tech == "zigbee2mqtt" else []), "ha"),
                               "text": t["e_t2"], "data": rows}]})
        break

    # ---------------- automations ----------------
    max_a = int(opts.get(CONF_MAX_AUTOMATIONS, DEFAULT_MAX_AUTOMATIONS))
    chosen = set(opts.get(CONF_AUTOMATIONS) or [])
    autos = []
    for a in snap.get("automations", []):
        if chosen and a["entity_id"] not in chosen:
            continue
        if not chosen and not a.get("enabled", True):
            continue
        res = _analyze(a.get("config") or {})
        trig_groups = []
        for eid in res["trigger_entities"]:
            gp = ent_group(eid)
            if gp and gp not in [x[0] for x in trig_groups]:
                trig_groups.append((gp, eid))
        for did in res["trigger_devices"]:
            d = devices.get(did)
            if d:
                gp = group_of(d)
                if gp and gp not in [x[0] for x in trig_groups]:
                    trig_groups.append((gp, next((e["entity_id"] for e in ents_by_dev.get(did, [])), did)))
        act_groups = []
        helpers = []
        notifies = []
        for svc, eids, dids in res["actions"]:
            if svc.startswith("notify.mobile_app") or svc == "notify.notify":
                notifies.append(svc)
            for eid in eids:
                gp = ent_group(eid)
                if gp:
                    if gp not in [x[0] for x in act_groups]:
                        act_groups.append((gp, eid, svc))
                elif eid.split(".")[0] in HELPER_DOMAINS and len(helpers) < 2:
                    helpers.append((eid, svc))
            for did in dids:
                gp = group_of(devices.get(did))
                if gp and gp not in [x[0] for x in act_groups]:
                    act_groups.append((gp, next((e["entity_id"] for e in ents_by_dev.get(did, [])), did), svc))
        score = (2 if trig_groups else 0) + (3 if act_groups else 0) + (1 if notifies else 0)
        if chosen or trig_groups or act_groups or notifies:
            autos.append((score, a, res, trig_groups, act_groups, helpers, notifies))
    if not chosen:
        autos.sort(key=lambda x: (-x[0], x[1].get("name") or ""))
        autos = autos[:max_a]
    for score, a, res, trig_groups, act_groups, helpers, notifies in autos:
        steps = []
        # every trigger and action counts here, also the ones there is no room to show
        reach = [ent_reach(x) for x in res["trigger_entities"]] + [dev_reach(x) for x in res["trigger_devices"]]
        for i, (svc, eids, dids) in enumerate(res["actions"]):
            if svc in notifies:
                continue
            reach += [ent_reach(x) for x in eids] + [dev_reach(x) for x in dids]
            if not eids and not dids and i not in res["vague"]:
                reach.append(platform_reach(svc.split(".")[0]))
        unread = res["unread"] | {why for _, why in reach if why}
        if notifies and "push" not in g.nodes:
            unread.add("other")
        out_clouds: list[str] = [c for c, _ in reach if c]
        n_more = len(res["trigger_entities"]) - 1
        for gp, eid in trig_groups[:2]:
            name = _short(ent_label(eid), 30)
            title = (t["a_s_trig_more"].format(name=name, n=n_more) if n_more > 0 and len(trig_groups) == 1
                     else t["a_s_trig"].format(name=name))
            st = {"title": title, "path": from_device(gp),
                  "text": t["a_t_trig"], "data": [[t["k_trigger"], res["trigger_types"][0] if res["trigger_types"] else "state"], [t["k_entity"], eid]]}
            if gp.get("cloud"):
                st["out"] = True
            steps.append(st)
        if not trig_groups:
            ttype = res["trigger_types"][0] if res["trigger_types"] else ""
            if ttype == "time":
                at = ", ".join(res["times"][:3])
                steps.append({"title": t["a_s_time"], "path": ["ha"], "text": t["a_t_internal"],
                              "data": [[t["k_trigger"], t["time_at"].format(at=at) if at else "time"]]})
            elif res.get("ha_event"):
                steps.append({"title": t["a_s_start"] if res["ha_event"] == "start" else t["a_s_stop"],
                              "path": ["ha"], "text": t["a_t_internal"], "data": [[t["k_trigger"], "homeassistant." + res["ha_event"]]]})
            elif ttype == "sun":
                steps.append({"title": t["a_s_sun"], "path": ["ha"], "text": t["a_t_internal"], "data": [[t["k_trigger"], "sun"]]})
            else:
                steps.append({"title": t["a_s_other"], "path": ["ha"], "text": t["a_t_internal"],
                              "data": [[t["k_trigger"], ttype or "—"]] + ([[t["k_entity"], res["trigger_entities"][0]]] if res["trigger_entities"] else []),
                              **({"certainty": "unread"} if ttype == "template" else {})})
        cfg = a.get("config") or {}
        steps.append({"title": t["a_s_eval"], "path": ["ha"], "text": t["a_t_eval"],
                      "data": [[t["k_automation"], a.get("name") or a["entity_id"]],
                               [t["k_conditions"], str(res["n_conditions"])], [t["k_mode"], str(cfg.get("mode", "single"))]]})
        for gp, eid, svc in act_groups[:3]:
            name = ent_label(eid)
            st = {"title": t["a_s_act"].format(name=_short(name, 30)), "path": to_device(gp),
                  "text": t["a_t_act_cloud"].format(cloud=cloud_name(gp)) if gp.get("cloud") else t["a_t_act_local"],
                  "data": [[t["k_service"], svc], [t["k_entity"], eid]]}
            if gp.get("cloud"):
                st["out"] = True
            steps.append(st)
        if not act_groups:
            for eid, svc in helpers[:1]:
                steps.append({"title": t["a_s_helper"].format(name=_short(ent_label(eid), 30)), "path": ["ha"],
                              "text": t["a_t_helper"], "data": [[t["k_service"], svc], [t["k_entity"], eid]]})
        if notifies and "push" in g.nodes:
            steps.append({"title": t["a_s_notify"], "path": g.via("ha", "push", "phones"), "out": True,
                          "text": t["n_t1"], "data": [[t["k_service"], notifies[0]]]})
            out_clouds.append(t["push"])
        if unread:
            steps.append(unread_step("ha", unread))
        trig_txt = ((t["a_trigger_dev_more"] if n_more > 0 else t["a_trigger_dev"]).format(name=ent_label(trig_groups[0][1]), n=n_more) if trig_groups
                    else (t["a_trigger_start"] if res["ha_event"] == "start" else t["a_trigger_stop"]) if res.get("ha_event")
                    else t["a_trigger_time"] if res["trigger_types"][:1] == ["time"]
                    else t["a_trigger_sun"] if res["trigger_types"][:1] == ["sun"] else t["a_trigger_other"])
        act_txt = (t["a_action_dev"].format(name=ent_label(act_groups[0][1])) if act_groups else t["a_action_notify"] if notifies else t["a_action_other"])
        desc = (cfg.get("description") or "").strip()
        summary = desc.split("\n")[0]
        if len(summary) > 200:
            summary = summary[:197].rsplit(" ", 1)[0] + "…"
        out_clouds = list(dict.fromkeys(out_clouds))
        scenarios.append({"id": "a_" + _slug(a["entity_id"].split(".", 1)[-1]), "group": "automazioni",
                          "title": a.get("name") or a["entity_id"],
                          "summary": summary or t["a_summary"].format(trigger=trig_txt, action=act_txt),
                          "offline": offline_text(out_clouds, bool(unread)), **({"out": True} if out_clouds else {}),
                          "steps": steps})

    # ---------------- Node-RED: one chain, one scenario ----------------
    nr_hosts: list[tuple[str, str, str]] = []  # (node, host, tab) for the security list
    if nr_ok and nr_chains:
        max_n = int(opts.get(CONF_MAX_AUTOMATIONS, DEFAULT_MAX_AUTOMATIONS))

        def nr_mapped(ch: dict) -> int:
            return sum(1 for det in ch["triggers"] + ch["actions"] for e in det.get("entities") or [] if ent_group(e))

        picked_chains = sorted(enumerate(nr_chains),
                               key=lambda x: (-(2 * nr_mapped(x[1]) + len(x[1]["actions"]) + len(x[1]["triggers"])), x[0]))[:max_n]
        for idx, ch in sorted(picked_chains, key=lambda x: x[0]):
            tab = ch["tab"]
            steps, out_names = [], []
            reach = [ent_reach(e) for det in ch["triggers"] + ch["actions"] for e in det.get("entities") or []]
            hidden: set[str] = set()  # not read, and with no step of its own that says so
            for ac in ch["actions"]:
                if ac["kind"] != "ha_service":
                    continue
                if ac.get("indirect"):
                    hidden.add("area")
                elif ac.get("service") and not ac.get("entities") and not ac["service"].startswith("notify.mobile_app"):
                    reach.append(platform_reach(ac["service"].split(".")[0]))
            flow_row = [t["k_flow"], tab]

            def to_nr_from(gp: dict | None) -> list[str]:
                return (from_device(gp) if gp else ["ha"])[:-1] + g.via("ha", nr_id)

            if not ch["triggers"]:
                steps.append({"title": t["nr_s_inject"], "path": [nr_id], "text": t["nr_t_inject"], "data": [flow_row]})
            for tr in ch["triggers"][:2]:
                kind = tr["kind"]
                ents = tr.get("entities") or []
                if kind == "ha_state":
                    gp = next((ent_group(e) for e in ents if ent_group(e)), None)
                    if ents:
                        title = t["nr_s_state"].format(name=_short(ent_label(ents[0]), 30))
                    elif tr.get("pattern"):
                        title = t["nr_s_pattern"].format(pattern=_short(tr["pattern"], 30))
                    else:
                        title = t["nr_s_any"]
                    st = {"title": title, "path": to_nr_from(gp), "text": t["nr_t_state"],
                          "data": [[t["k_trigger"], "state"]] + ([[t["k_entity"], ents[0]]] if ents else []) + [flow_row]}
                    if not ents:
                        st["certainty"] = "unread"
                    if gp and gp.get("cloud"):
                        st["out"] = True
                elif kind == "ha_event":
                    st = {"title": t["nr_s_event"].format(name=_short(tr.get("event") or "?", 30)),
                          "path": g.via("ha", nr_id), "text": t["nr_t_event"],
                          "data": [[t["k_trigger"], "event"], [t["k_event"], tr.get("event") or "?"], flow_row]}
                elif kind == "ha_webhook":
                    st = {"title": t["nr_s_webhook"], "path": g.via("ha", nr_id), "text": t["nr_t_webhook"],
                          "data": [[t["k_trigger"], "webhook"], flow_row]}
                elif kind == "mqtt_in":
                    if "mqtt" in g.nodes:
                        g.edge("mqtt", nr_id, "internal" if g.nodes[nr_id].get("box") == "ha_host" else "cable")
                    st = {"title": t["nr_s_mqtt"].format(topic=_short(tr.get("topic") or "?", 30)),
                          "path": g.via("mqtt", nr_id) if "mqtt" in g.nodes else [nr_id], "text": t["nr_t_mqtt"],
                          "data": [[t["k_trigger"], "mqtt"], [t["k_topic"], tr.get("topic") or "?"], flow_row]}
                elif kind == "http_in":
                    st = {"title": t["nr_s_http_in"].format(path=_short(tr.get("path") or "?", 30)), "path": [nr_id],
                          "text": t["nr_t_http_in"],
                          "data": [[t["k_trigger"], "http"], [t["k_path"], tr.get("path") or "?"]]
                                  + ([[t["k_method"], tr["method"]]] if tr.get("method") else []) + [flow_row]}
                else:
                    st = {"title": t["nr_s_inject"], "path": [nr_id], "text": t["nr_t_inject"], "data": [flow_row]}
                steps.append(st)
            logic = ch.get("unanalysed", 0)
            steps.append({"title": t["nr_s_run"], "path": [nr_id],
                          "text": (t["nr_t_logic"] if logic else t["nr_t_run"]).format(n=ch["nodes"], tab=tab, k=logic),
                          "data": [flow_row, [t["k_nodes"], str(ch["nodes"])]] + ([[t["k_logic"], str(logic)]] if logic else []),
                          **({"certainty": "unread"} if logic else {})})
            seen_act: set[tuple] = set()
            for ac in ch["actions"]:
                kind = ac["kind"]
                key = (kind, ac.get("service") or ac.get("topic") or ac.get("host") or ac.get("event"),
                       tuple(ac.get("entities") or ()))
                if key in seen_act or len(seen_act) >= 3:
                    continue
                seen_act.add(key)
                ents = ac.get("entities") or []
                if kind == "ha_service":
                    gp = next((ent_group(e) for e in ents if ent_group(e)), None)
                    if gp:
                        eid = next(e for e in ents if ent_group(e))
                        st = {"title": t["nr_s_service"].format(name=_short(ent_label(eid), 30)),
                              "path": g.via(nr_id, "ha") + to_device(gp)[1:],
                              "text": t["a_t_act_cloud"].format(cloud=cloud_name(gp)) if gp.get("cloud") else t["nr_t_service"],
                              "data": [[t["k_service"], ac["service"]], [t["k_entity"], eid]]}
                        if gp.get("cloud"):
                            st["out"] = True
                    elif ac.get("service"):
                        st = {"title": t["nr_s_service_other"].format(service=ac["service"]), "path": g.via(nr_id, "ha"),
                              "text": t["nr_t_service"],
                              "data": [[t["k_service"], ac["service"]]] + ([[t["k_entity"], ents[0]]] if ents else [])}
                    else:
                        st = {"title": t["nr_s_service_dyn"], "path": g.via(nr_id, "ha"), "text": t["nr_t_service"],
                              "certainty": "unread"}
                elif kind == "ha_event_out":
                    st = {"title": t["nr_s_event_out"].format(name=_short(ac.get("event") or "?", 30)),
                          "path": g.via(nr_id, "ha"), "text": t["nr_t_event_out"],
                          "data": [[t["k_event"], ac.get("event") or "?"]]}
                elif kind == "mqtt_out":
                    if "mqtt" in g.nodes:
                        g.edge("mqtt", nr_id, "internal" if g.nodes[nr_id].get("box") == "ha_host" else "cable")
                    st = {"title": t["nr_s_mqtt_out"].format(topic=_short(ac.get("topic") or "?", 30)),
                          "path": g.via(nr_id, "mqtt") if "mqtt" in g.nodes else g.via(nr_id, "ha"),
                          "text": t["nr_t_mqtt_out"], "data": [[t["k_topic"], ac.get("topic") or "?"]]}
                else:  # http_out
                    host = ac.get("host")
                    if host:
                        hid = "nr_ext_" + _slug(host)
                        g.node(hid, name=_short(host, 14), sub=t["nr_sub"], zone="cloud", origin="nodered",
                               info=t["f_nr_http"].format(tab=tab, host=host))
                        g.edge(hid, router_id, "internet")
                        nr_hosts.append((hid, host, tab))
                        st = {"title": t["nr_s_http"].format(host=_short(host, 30)), "path": g.via(nr_id, hid), "out": True,
                              "text": t["nr_t_http"], "data": [[t["k_host"], host]] + ([[t["k_method"], ac["method"]]] if ac.get("method") else [])}
                    else:
                        st = {"title": t["nr_s_http_dyn"], "path": g.via(nr_id, router_id), "out": True,
                              "text": t["nr_t_http_dyn"], "certainty": "unread"}
                steps.append(st)
            out_names += [c for c, _ in reach if c] + [ac["host"] for ac in ch["actions"] if ac.get("host")]
            if any(ac["kind"] == "ha_service" and (ac.get("service") or "").startswith("notify.mobile_app") for ac in ch["actions"]):
                out_names.append(t["push"])
            hidden |= {why for _, why in reach if why}
            if hidden:
                steps.append(unread_step(nr_id, hidden))
            runtime = any((ac["kind"] == "ha_service" and not ac.get("service")) or (ac["kind"] == "http_out" and not ac.get("host"))
                          for ac in ch["actions"]) or any(tr["kind"] == "ha_state" and not tr.get("entities") for tr in ch["triggers"])
            first = ch["triggers"][0] if ch["triggers"] else {}
            cname = (first.get("name") or (ent_label(first["entities"][0]) if first.get("entities") else "")
                     or first.get("topic") or first.get("path") or first.get("event") or tab)
            names = list(dict.fromkeys(out_names))
            scenarios.append({
                "id": f"n_{_slug(tab)}_{idx}", "group": "nodered",
                "title": t["nr_title"].format(tab=_short(tab, 24), name=_short(cname, 36)),
                "summary": t["nr_summary"].format(
                    tab=tab, nt=len(ch["triggers"]), na=len(ch["actions"]),
                    logic=t["nr_summary_logic"].format(k=logic) if logic else ""),
                "offline": offline_text(names, bool(hidden or logic or runtime)), **({"out": True} if names else {}),
                "steps": steps})

    # ---------------- security: what leaves the house ----------------
    ext = snap.get("external") or {}
    flows: list[dict] = []
    risk_rank = {"info": 1, "warn": 2}

    def add_flow(fid: str, node: str, title: str, level: str, what: list[str], why: list[str],
                 local: str | None = None) -> None:
        flows.append({"id": fid, "node": node, "title": title, "level": level, "what": what,
                      "why": " ".join(w for w in why if w), "local": local})
        if node in g.nodes and risk_rank[level] > risk_rank.get(g.nodes[node].get("risk", ""), 0):
            g.nodes[node]["risk"] = level

    def ent_name(eid: str) -> str:
        e = ent_by_id.get(eid) or {}
        d = devices.get(e.get("device_id") or "")
        return e.get("name") or (d or {}).get("name") or eid.split(".", 1)[-1].replace("_", " ")

    def sensitive(eid: str) -> bool:
        dom = eid.split(".")[0]
        if dom in SENSITIVE_DOMAINS:
            return True
        e = ent_by_id.get(eid) or {}
        if dom == "cover" and e.get("device_class") in SENSITIVE_CLASSES:
            return True
        if dom in ("switch", "button", "cover", "binary_sensor"):
            text = CLOCK_WORDS.sub(" ", (eid + " " + ent_name(eid)).replace("_", " "))
            return dom != "binary_sensor" and bool(SENSITIVE_WORDS.search(text))
        return False

    # vendor clouds used by integrations
    for grp in groups.values():
        cloud = grp.get("cloud")
        if not cloud:
            continue
        ents = [e["entity_id"] for d in grp["devices"] for e in ents_by_dev.get(d["id"], [])]
        kinds = list(dict.fromkeys(KIND_OF_DOMAIN[x.split(".")[0]] for x in ents if x.split(".")[0] in KIND_OF_DOMAIN))
        sens = [ent_name(x) for x in ents if sensitive(x)]
        alt = LOCAL_ALTERNATIVES.get(grp["domain"])
        n = len(grp["devices"])
        add_flow("f_" + cloud, cloud, iname(grp["domain"]), "warn" if sens else "info",
                 [t["kinds"][k] for k in kinds],
                 [(t["f_cloud"] if n != 1 else t["f_cloud1"]).format(n=n, name=iname(grp["domain"])),
                  t["f_cloud_sens"].format(items=", ".join(sens[:4])) if sens else "",
                  t["f_local"].format(alt=alt) if alt else "",
                  t["f_local_cam"].format(alt=alt) if alt in NO_LIVE_VIDEO and "video" in kinds else ""], alt)

    cl = ext.get("cloud") or {}
    exposed = ext.get("exposed") or {}
    voice_nodes: dict[str, str] = {}
    if has_nabu and cl.get("logged_in"):
        for key, flag, label in (("cloud.alexa", "alexa", t["voice_alexa"]), ("cloud.google_assistant", "google", t["voice_google"])):
            items = exposed.get(key) or []
            if not cl.get(flag) or not items:
                continue
            nid = ("cloud_alexa_media" if flag == "alexa" and "cloud_alexa_media" in g.nodes else f"voice_{flag}")
            if nid not in g.nodes:
                g.node(nid, name=label, sub=t["via_nabu"], zone="cloud", info=t["f_voice"].format(n=len(items), name=label))
                g.edge(nid, router_id, "internet")
            g.edge(nid, "nabu", "internet")
            voice_nodes[flag] = nid
            sens = [ent_name(x) for x in items if sensitive(x)]
            add_flow(f"f_voice_{flag}", nid, f"{label} · {t['via_nabu']}", "warn" if sens else "info",
                     [t["kinds"]["commands"], t["kinds"]["readings"]],
                     [t["f_voice"].format(n=len(items), name=label),
                      t["f_voice_sens"].format(items=", ".join(sens[:5])) if sens else ""])
        if cl.get("remote"):
            add_flow("f_remote", "nabu", t["nabu"], "info", [t["kinds"]["commands"], t["kinds"]["readings"]],
                     [t["f_remote"]])
        if cl.get("cloudhooks"):
            add_flow("f_hooks", "nabu", t["k_hooks"], "info", [t["kinds"]["commands"]],
                     [t["f_hooks"].format(n=cl["cloudhooks"])])
    if "push" in g.nodes:
        add_flow("f_push", "push", t["push"], "info", [t["kinds"]["notify"]], [t["f_push"]])

    backup_nodes: list[tuple[str, str]] = []
    for agent in ext.get("backup_agents") or []:
        dom = agent.split(".")[0]
        if dom == "cloud" and has_nabu:
            nid, name = "nabu", t["nabu"]
        else:
            nid, name = f"backup_{_slug(dom)}", iname(dom)
            g.node(nid, name=_short(name, 12), sub=t["backup_sub"], zone="cloud", info=t["f_backup"].format(name=name))
            g.edge(nid, router_id, "internet")
        backup_nodes.append((nid, name))
        add_flow(f"f_backup_{_slug(dom)}_{_hash(agent)}", nid, f"{t['backup_sub'].capitalize()} · {name}", "info",
                 [t["kinds"]["config"]], [t["f_backup"].format(name=name)])

    an = ext.get("analytics") or {}
    an_on = [t["an_items"].get(k, k) for k, v in an.items() if v]
    if an_on:
        g.node("analytics", name=t["analytics"], sub=t["analytics_sub"], zone="cloud", info=t["f_analytics"].format(items=", ".join(an_on)))
        g.edge("analytics", router_id, "internet")
        add_flow("f_analytics", "analytics", t["analytics"], "info", an_on, [t["f_analytics"].format(items=", ".join(an_on))])

    for ad in ext.get("addons") or []:
        if not ad.get("started", True):
            continue
        nid = "addon_" + _slug(ad["slug"])
        g.node(nid, name=_short(ad["name"], 12), sub=t["addon_sub"], zone="cloud", info=t["f_addon"].format(name=ad["name"]))
        g.edge(nid, router_id, "internet")
        add_flow("f_" + nid, nid, ad["name"], "info", [t["kinds"]["commands"]], [t["f_addon"].format(name=ad["name"])])

    for nid, host, tab in nr_hosts:
        add_flow(f"f_{nid}_{_hash(tab)}", nid, host, "info", [], [t["f_nr_http"].format(tab=tab, host=host)])

    url = ext.get("external_url") or ""
    if url and "nabu.casa" not in url and "ui.nabu" not in url:
        add_flow("f_external_url", router_id, url, "warn", [], [t["f_url"].format(url=url)])

    for o in objects:
        if OBJECT_KINDS.get(o.get("kind", "")) == "cloud":
            add_flow("f_obj_" + _slug(o["id"]), o["id"], o.get("name") or o["id"], "info", [], [o.get("info") or t["f_object"]])

    # security flows on the map
    sec_scen: list[dict] = []
    amazon = next((gp for gp in groups.values() if gp["domain"] == "alexa_media"), None)
    am_steps = []
    if amazon and amazon.get("cloud"):
        am_steps.append({"title": t["s_voice"], "path": g.via(amazon["node"], amazon["cloud"]), "out": True,
                         "text": t["s_voice_t"]})
        am_steps.append({"title": t["s_echo_state"], "path": g.via("ha", amazon["cloud"]), "out": True,
                         "text": t["s_echo_state_t"]})
    if "alexa" in voice_nodes:
        items = exposed.get("cloud.alexa") or []
        sens = [ent_name(x) for x in items if sensitive(x)]
        am_steps.append({"title": t["s_exposed"], "path": g.via(voice_nodes["alexa"], "nabu", "ha"), "out": True,
                         "text": t["s_exposed_t"],
                         "data": [[t["k_exposed"], str(len(items))]] + ([[t["k_sensitive"], ", ".join(sens[:5])]] if sens else [])})
    if am_steps:
        sec_scen.append({"id": "s_amazon", "group": "sicurezza", "title": t["sec_title_amazon"],
                         "summary": t["sec_sum_amazon"], "offline": t["sec_off_amazon"], "steps": am_steps})
    if has_nabu:
        nb = []
        if cl.get("remote") and "away" in g.nodes:
            nb.append({"title": t["s_remote"], "path": g.via("away", "nabu", "ha"), "out": True, "text": t["s_remote_t"]})
        if "google" in voice_nodes:
            items = exposed.get("cloud.google_assistant") or []
            nb.append({"title": t["s_exposed_g"], "path": g.via(voice_nodes["google"], "nabu", "ha"), "out": True,
                       "text": t["s_exposed_g_t"], "data": [[t["k_exposed"], str(len(items))]]})
        if "alexa" in voice_nodes and not am_steps:
            nb.append({"title": t["s_exposed"], "path": g.via(voice_nodes["alexa"], "nabu", "ha"), "out": True,
                       "text": t["s_exposed_t"]})
        if cl.get("cloudhooks"):
            nb.append({"title": t["s_hooks"], "path": g.via("nabu", "ha"), "out": True, "text": t["s_hooks_t"],
                       "data": [[t["k_hooks"], str(cl["cloudhooks"])]]})
        for nid, name in backup_nodes:
            if nid == "nabu":
                nb.append({"title": t["s_backup"], "path": g.via("ha", "nabu"), "out": True,
                           "text": t["s_backup_t"].format(name=name)})
        if nb:
            sec_scen.append({"id": "s_nabu", "group": "sicurezza", "title": t["sec_title_nabu"],
                             "summary": t["sec_sum_nabu"], "offline": t["sec_off_nabu"], "steps": nb})
    ext_nodes = list(dict.fromkeys(f["node"] for f in flows if f["node"] in g.nodes and g.nodes[f["node"]]["zone"] == "cloud"))
    if ext_nodes:
        off = [{"title": t["s_stop"].format(name=g.nodes[nid]["name"]), "path": g.via(nid, router_id), "out": True,
                "text": next(f["why"] for f in flows if f["node"] == nid)} for nid in ext_nodes[:8]]
        local_groups = [gp for gp in groups.values() if not gp.get("cloud")]
        off.append({"title": t["s_stays"], "path": ["ha"], "text": t["s_stays_t"].format(n=len(local_groups))})
        sec_scen.append({"id": "s_offline", "group": "sicurezza", "title": t["sec_title_offline"],
                         "summary": t["sec_sum_offline"], "offline": t["sec_off_offline"], "steps": off})
    scenarios.extend(sec_scen)
    # "read" is about the step itself. The card shows it as likely when it runs over a guessed link.
    for s in scenarios:
        for st in s["steps"]:
            st.setdefault("certainty", "read")

    # webhooks: who registered each one and who can reach it. Ids are secrets, so only the start is shown.
    hook_items: list[dict] = []
    cloud_ids = set(cl.get("cloudhook_ids") or [])
    auto_hooks: dict[str, str] = {}
    for a in snap.get("automations", []):
        for wid in _webhook_ids(a.get("config") or {}):
            auto_hooks[wid] = a.get("name") or a["entity_id"]
    nr_hooks = {w["id"]: w["tab"] for w in (nr["webhooks"] if nr_ok else []) if w.get("id")}

    def add_hook(wid: str, source: str, local_only: bool = False) -> None:
        scope = "cloud" if wid in cloud_ids else ("local" if local_only else "open")
        hook_items.append({"id": wid[:4] + "…", "source": source, "scope": scope, "label": t["wh_" + scope]})

    registered = set()
    for h in ext.get("webhooks") or []:
        wid = h["id"]
        registered.add(wid)
        if wid in auto_hooks:
            src = t["wh_src_auto"].format(name=auto_hooks[wid])
        elif wid in nr_hooks:
            src = t["wh_src_node"].format(tab=nr_hooks[wid])
        else:
            src = t["wh_src_other"].format(name=h.get("name") or iname(h.get("domain") or "") or "?")
        add_hook(wid, src, bool(h.get("local_only")))
    for wid, name in auto_hooks.items():
        if wid not in registered:
            add_hook(wid, t["wh_src_auto"].format(name=name))
    for wid, tab in nr_hooks.items():
        if wid not in registered and wid not in auto_hooks:
            add_hook(wid, t["wh_src_node"].format(tab=tab))
    for w in (nr["webhooks"] if nr_ok else []):
        if not w.get("id"):
            hook_items.append({"id": w["path"], "source": t["wh_src_node"].format(tab=w["tab"]), "scope": "nodered",
                               "label": t["wh_nodered"]})
    scope_rank = {"cloud": 0, "open": 1, "nodered": 2, "local": 3}
    hook_items.sort(key=lambda h: (scope_rank[h["scope"]], h["source"].lower()))

    flows.sort(key=lambda f: (-risk_rank[f["level"]], f["title"].lower()))
    security = {"flows": flows, "total": len(flows), "warn": sum(1 for f in flows if f["level"] == "warn"),
                "labels": {"warn": t["lvl_warn"], "info": t["lvl_info"]},
                "webhooks": {"title": t["wh_title"], "items": hook_items}}

    # keep only the nodes that matter: every group stays, unused clouds go
    used = {x for s in scenarios for st in s["steps"] for x in st["path"]}
    for nid in list(g.nodes):
        if g.nodes[nid]["zone"] == "cloud" and nid not in used and nid not in ("nabu", "push") and not g.nodes[nid].get("risk"):
            # a vendor cloud with no flow still tells the story: keep it if a group depends on it
            if not any(gp.get("cloud") == nid for gp in groups.values()):
                del g.nodes[nid]
    edges = [e for e in g.edges if e[0] in g.nodes and e[1] in g.nodes]
    node_list = list(g.nodes.values())
    for n in node_list:
        n.setdefault("origin", "ha")
    # order: cloud, net (router first), server, device
    zone_rank = {"cloud": 0, "net": 1, "server": 2, "device": 3}
    node_list.sort(key=lambda n: (zone_rank.get(n["zone"], 4), 0 if n["id"] == router_id else 1))
    server_order = ["ha", "mqtt", "z2m", "coord", "matter_srv", "zw"]
    node_list.sort(key=lambda n: (zone_rank.get(n["zone"], 4), 0 if n["id"] == router_id else 1,
                                  server_order.index(n["id"]) if n["id"] in server_order else 99))
    used_boxes = {n.get("box") for n in node_list}
    return _scrub({
        "title": t["title"],
        "note": t["note"],
        "language": lang,
        "boxes": [b for b in boxes if b["id"] in used_boxes],
        "nodes": node_list,
        "edges": edges,
        "scenarios": scenarios,
        "security": security,
        **({"layout": opts["layout"]} if opts.get("layout") else {}),
    })


def _webhook_ids(cfg: dict) -> list[str]:
    """Webhook ids an automation listens on."""
    out = []
    for tr in _as_list(cfg.get("triggers", cfg.get("trigger"))):
        if isinstance(tr, dict) and str(tr.get("trigger") or tr.get("platform") or "") == "webhook":
            wid = tr.get("webhook_id")
            if isinstance(wid, str) and wid and not _is_template(wid):
                out.append(wid)
    return out


def _analyze(cfg: dict) -> dict:
    """Pull trigger entities/devices and action targets out of an automation config."""
    triggers = _as_list(cfg.get("triggers", cfg.get("trigger")))
    res = {"trigger_entities": [], "trigger_devices": [], "trigger_types": [], "times": [],
           "actions": [], "n_conditions": len(_as_list(cfg.get("conditions", cfg.get("condition")))),
           "unread": set(), "vague": set()}  # why a part cannot be read, and the actions (by position) it concerns
    for tr in triggers:
        if not isinstance(tr, dict):
            continue
        ttype = str(tr.get("trigger") or tr.get("platform") or "")
        res["trigger_types"].append(ttype.split(".")[-1] if ttype.startswith("time") else ttype)
        for key in ("entity_id",):
            for eid in _as_list(tr.get(key)):
                if isinstance(eid, str) and not _is_template(eid) and "." in eid and eid not in res["trigger_entities"]:
                    res["trigger_entities"].append(eid)
        tgt = tr.get("target") or {}
        if isinstance(tgt, dict):
            for eid in _as_list(tgt.get("entity_id")):
                if isinstance(eid, str) and not _is_template(eid) and eid not in res["trigger_entities"]:
                    res["trigger_entities"].append(eid)
        if ttype == "template" or any(_is_template(x) for x in _as_list(tr.get("entity_id"))):
            res["unread"].add("template")
        if tr.get("device_id") and not _is_template(tr.get("device_id")):
            res["trigger_devices"].append(tr["device_id"])
        if ttype == "homeassistant" and tr.get("event") in ("start", "shutdown"):
            res.setdefault("ha_event", tr["event"])
        if ttype == "time":
            for at in _as_list(tr.get("at")):
                if isinstance(at, str) and not _is_template(at):
                    res["times"].append(at[:5])
    # normalise trigger type names
    res["trigger_types"] = [("time" if x in ("time", "time_pattern") else x) for x in res["trigger_types"]]

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for x in node:
                walk(x)
            return
        if not isinstance(node, dict):
            return
        svc = node.get("action") if isinstance(node.get("action"), str) else node.get("service")
        if _is_template(svc) or _is_template(node.get("service_template")):
            res["unread"].add("template")
        elif isinstance(svc, str) and "." in svc:
            eids: list[str] = []
            dids: list[str] = []
            why: set[str] = set()
            for src in (node.get("target") or {}, node.get("data") or {}, node):
                if not isinstance(src, dict):
                    why.add("template")
                    continue
                for eid in _as_list(src.get("entity_id")):
                    if _is_template(eid):
                        why.add("template")
                    elif isinstance(eid, str):
                        eids.extend(x.strip() for x in eid.split(",") if "." in x)
                        if eid.strip() == "all":
                            why.add("area")
                for did in _as_list(src.get("device_id")):
                    if _is_template(did):
                        why.add("template")
                    elif isinstance(did, str):
                        dids.append(did)
                if any(src.get(k) for k in ("area_id", "floor_id", "label_id")):
                    why.add("area")
            if why:
                res["unread"] |= why
                res["vague"].add(len(res["actions"]))
            res["actions"].append((svc, list(dict.fromkeys(eids)), list(dict.fromkeys(dids))))
        elif isinstance(node.get("type"), str) and node.get("device_id") and node.get("domain"):
            if node["domain"] == "mobile_app":
                res["actions"].append(("notify.mobile_app", [], []))
            else:
                res["actions"].append((f"{node['domain']}.{node['type']}", [], [node["device_id"]]))
        for key, val in node.items():
            if key in ("target", "data", "entity_id", "device_id", "variables", "conditions", "condition",
                       "if", "while", "until", "wait_for_trigger"):
                continue
            if isinstance(val, (list, dict)):
                walk(val)

    actions = _as_list(cfg.get("actions", cfg.get("action")))
    walk(actions)
    if not actions:  # a blueprint, or a configuration Home Assistant could not give
        res["unread"].add("other")
    return res
