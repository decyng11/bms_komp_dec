"""Encje sterowania falownika opisanego mapą: tryb („EMS Mode”) i moc („EMS Power Limit”)."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity
from homeassistant.components.select import SelectEntity

from ..access import require_admin_for_entity
from .coordinator import Coordinator
from .entity import SolarmanEntity


class _MapControl(SolarmanEntity):
    def __init__(self, coordinator: Coordinator, sensor: dict):
        super().__init__(coordinator, sensor)
        self.control = coordinator.device.control


class MapModeSelect(_MapControl, SelectEntity):
    def __init__(self, coordinator: Coordinator):
        modes = list(coordinator.device.control.map.steps)
        super().__init__(coordinator, {"key": "ems_mode_select", "name": "EMS Mode", "icon": "mdi:battery-sync", "options": modes})
        # po tych atrybutach planer poznaje, że falownikiem steruje się przez mapę, i jak go nazwać
        self._attr_extra_state_attributes |= {"ems_control": "map", "inverter_label": coordinator.device.map.label,
                                              "hold_idle": bool(coordinator.device.map.control.get("hold_idle"))}

    @property
    def current_option(self) -> str | None:
        return self.control.mode

    def update(self) -> None:
        self._attr_state = self.control.mode

    async def async_select_option(self, option: str) -> None:
        await require_admin_for_entity(self)
        await self.control.set_mode(option)
        self.update()
        self.async_write_ha_state()


class MapPowerNumber(_MapControl, NumberEntity):
    _attr_native_min_value = 0
    _attr_native_step = 10

    def __init__(self, coordinator: Coordinator):
        super().__init__(coordinator, {"key": "ems_power_limit_number", "name": "EMS Power Limit", "icon": "mdi:flash", "class": "power", "uom": "W"})
        self._attr_mode = "box"
        self.update()

    def update(self) -> None:
        self._attr_native_max_value = round(self.control.limit)
        self._attr_native_value = round(min(self.control.limit, self.control.power if self.control.power is not None else 3000.0))

    async def async_set_native_value(self, value: float) -> None:
        await require_admin_for_entity(self)
        await self.control.set_power(value)
        self.update()
        self.async_write_ha_state()


