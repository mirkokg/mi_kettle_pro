"""Shared base entity for Mi Kettle Pro."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import MiKettleProCoordinator


class MiKettleProEntity(CoordinatorEntity[MiKettleProCoordinator]):
    """Base entity: shared device_info + availability."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: MiKettleProCoordinator) -> None:
        super().__init__(coordinator)
        self._mac = coordinator.mac_address

    @property
    def device_info(self) -> DeviceInfo:
        # Prefer identity the firmware actually served (GAP/DIS), fall back to
        # sensible defaults for whatever this unit doesn't expose.
        fields = self.coordinator.device_info_fields
        info = DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.entry.entry_id)},
            connections={("bluetooth", self._mac)},
            name=self.coordinator.entry.data.get("device_name")
            or fields.get("name")
            or "Mi Kettle Pro",
            manufacturer=fields.get("manufacturer") or "Xiaomi",
            model=f"{self.coordinator.model.name} ({self.coordinator.model.model})",
            sw_version=self.coordinator.sw_version,
        )
        if fields.get("hw"):
            info["hw_version"] = fields["hw"]
        if fields.get("serial"):
            info["serial_number"] = fields["serial"]
        return info

    @property
    def available(self) -> bool:
        return self.coordinator.connected
