"""Sensor platform for Z-Control integration."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
import logging
import re
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import ZControlConfigEntry
from .const import DOMAIN
from .coordinator import ZControlCoordinator

_LOGGER = logging.getLogger(__name__)

_NUM_RE = re.compile(r"[-+]?\d*\.?\d+")


def _parse_num(raw: Any) -> float | None:
    """Extract numeric value from strings such as '13.25 V' or '7 Mins'."""
    if raw is None:
        return None
    match = _NUM_RE.search(str(raw))
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


SENSOR_DESCRIPTIONS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="wifi_signal",
        name="WiFi Signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        entity_registry_enabled_default=True,
    ),
    SensorEntityDescription(
        key="alarm_count",
        name="Alarm Count",
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=True,
    ),
    SensorEntityDescription(
        key="last_heartbeat",
        name="Last Heartbeat",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_registry_enabled_default=True,
    ),
    SensorEntityDescription(
        key="firmware",
        name="Firmware Version",
        entity_registry_enabled_default=False,
    ),
)

DETAIL_SENSOR_DESCRIPTIONS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="battery_voltage",
        name="Battery Voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        entity_registry_enabled_default=True,
    ),
    SensorEntityDescription(
        key="battery_current",
        name="Battery Current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        entity_registry_enabled_default=True,
    ),
    SensorEntityDescription(
        key="dc_pump_current",
        name="DC Pump Current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        entity_registry_enabled_default=True,
    ),
    SensorEntityDescription(
        key="operational_float_count",
        name="Operational Float Count",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_registry_enabled_default=True,
    ),
    SensorEntityDescription(
        key="high_water_float_count",
        name="High Water Float Count",
        icon="mdi:waves-arrow-up",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_registry_enabled_default=True,
    ),
    SensorEntityDescription(
        key="pump_runtime_min",
        name="Pump Runtime",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_registry_enabled_default=True,
    ),
    SensorEntityDescription(
        key="system_runtime_min",
        name="System Runtime",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_registry_enabled_default=True,
    ),
)

_DETAIL_KEYS: dict[str, tuple[str, bool]] = {
    "battery_voltage": ("Battery Voltage", False),
    "battery_current": ("Battery Current", False),
    "dc_pump_current": ("DC Pump Current", False),
    "operational_float_count": ("Operational Float Count", True),
    "high_water_float_count": ("High Water Float Count", True),
    "pump_runtime_min": ("Pump Runtime", True),
    "system_runtime_min": ("System Run Time", True),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ZControlConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Z-Control sensors from a config entry."""
    coordinator = entry.runtime_data.coordinator

    entities: list[ZControlSensor] = []

    for device_id, device in coordinator.data.get("devices", {}).items():
        for description in SENSOR_DESCRIPTIONS:
            entities.append(
                ZControlSensor(
                    coordinator=coordinator,
                    device_id=device_id,
                    device=device,
                    description=description,
                )
            )

        status_details = device.get("status_details", {})
        for description in DETAIL_SENSOR_DESCRIPTIONS:
            label, _ = _DETAIL_KEYS[description.key]
            if label in status_details:
                entities.append(
                    ZControlSensor(
                        coordinator=coordinator,
                        device_id=device_id,
                        device=device,
                        description=description,
                    )
                )

    async_add_entities(entities)


class ZControlSensor(CoordinatorEntity[ZControlCoordinator], SensorEntity):
    """Representation of a Z-Control sensor."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ZControlCoordinator,
        device_id: str,
        device: dict[str, Any],
        description: SensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_{description.key}"

        device_name = device.get("deviceName")
        if not device_name:
            device_name = f"Z-Control {device_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=device_name,
            manufacturer="Zoeller",
            model=device.get("family", "Z-Control"),
            sw_version=device.get("firmwareVersion"),
            configuration_url="https://account.zcontrolcloud.com",
        )

    @property
    def _device_data(self) -> dict[str, Any] | None:
        """Get current device data from coordinator."""
        return self.coordinator.get_device(self._device_id)

    @property
    def available(self) -> bool:
        """Return if entity is available."""
        return super().available and self._device_data is not None

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""
        device = self._device_data
        if device is None:
            return None

        key = self.entity_description.key

        if key == "wifi_signal":
            status_list = device.get("deviceStatusList", [])
            if status_list:
                device_class = status_list[0].get("deviceClass", {})
                return device_class.get("rssiSignalStrength")
            return None

        if key == "alarm_count":
            return device.get("alarmCount", 0)

        if key == "last_heartbeat":
            heartbeat = device.get("lastHeartbeat")
            if heartbeat:
                for fmt in [
                    "%m-%d-%Y %I:%M:%S %p",
                    "%Y-%m-%dT%H:%M:%S",
                    "%Y-%m-%dT%H:%M:%S.%f",
                ]:
                    try:
                        dt = datetime.strptime(heartbeat, fmt)
                        tz = ZoneInfo(self.coordinator.hass.config.time_zone)
                        return dt.replace(tzinfo=tz)
                    except ValueError:
                        continue
            return None

        if key == "firmware":
            return device.get("firmwareVersion")

        if key in _DETAIL_KEYS:
            label, is_int = _DETAIL_KEYS[key]
            val = _parse_num(self.coordinator.get_device_detail(self._device_id, label))
            if val is None:
                return None
            return int(val) if is_int else val

        return None
