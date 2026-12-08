"""Number of data flows that leave the house."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, VERSION
from homeassistant.components.sensor import SensorEntity, SensorStateClass


def device_info(entry: ConfigEntry) -> DeviceInfo:
    """One service device that holds the integration's entities."""
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name="Home Flow Explorer",
                      manufacturer="bonello78", entry_type=DeviceEntryType.SERVICE, sw_version=VERSION)


def flow_list(data: dict, level: str | None = None) -> list[dict[str, Any]]:
    """Flows as short attribute rows."""
    return [{"title": f["title"], "level": f["level"], "detail": f["why"]}
            for f in data.get("flows") or [] if level is None or f["level"] == level]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    """Add the sensor."""
    async_add_entities([ExternalFlows(entry)])


class ExternalFlows(CoordinatorEntity, SensorEntity):
    """How many flows leave the house."""

    _attr_has_entity_name = True
    _attr_translation_key = "external_flows"
    _attr_icon = "mdi:home-export-outline"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__(entry.runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_external_flows"
        # Fixed on purpose: otherwise Home Assistant prefixes the area the device sits in (staff_home_flow_explorer_...).
        # Entities that are already registered keep the id they have.
        self.entity_id = "sensor.home_flow_explorer_external_flows"
        self._attr_device_info = device_info(entry)

    @property
    def native_value(self) -> int:
        return int((self.coordinator.data or {}).get("total", 0))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        return {"worth_checking": data.get("warn", 0), "flows": flow_list(data)}
