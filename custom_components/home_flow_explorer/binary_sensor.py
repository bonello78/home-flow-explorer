"""On when a flow that leaves the house is worth checking."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, VERSION
from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from .sensor import device_info, flow_list


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    """Add the binary sensor."""
    async_add_entities([FlowsToCheck(entry)])


class FlowsToCheck(CoordinatorEntity, BinarySensorEntity):
    """Problem sensor: sensitive controls exposed to voice assistants, security devices through a cloud, open addresses."""

    _attr_has_entity_name = True
    _attr_translation_key = "flows_to_check"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__(entry.runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_flows_to_check"
        # Fixed on purpose: otherwise Home Assistant prefixes the area the device sits in (staff_home_flow_explorer_...).
        # Entities that are already registered keep the id they have.
        self.entity_id = "binary_sensor.home_flow_explorer_flows_worth_checking"
        self._attr_device_info = device_info(entry)

    @property
    def is_on(self) -> bool:
        return int((self.coordinator.data or {}).get("warn", 0)) > 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"flows": flow_list(self.coordinator.data or {}, "warn")}
