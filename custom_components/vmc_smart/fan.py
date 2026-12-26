from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.exceptions import HomeAssistantError

from .entity import Base


class Paired(Base, FanEntity):
    _attr_supported_features = FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF

    @property
    def available(self):
        return self.hub.p["mode"] != "Monitor"

    @property
    def is_on(self):
        if self.hub.single:
            state = self.hub.motor(0)
            return state == "on" if state else None
        states = [self.hub.motor(j) for j in (0, 1)]
        if "on" in states:
            return True
        if states == ["off", "off"]:
            return False
        return None

    async def async_turn_on(self, percentage=None, preset_mode=None, **kwargs):
        if not self.available:
            raise HomeAssistantError("Monitor")
        await self.hub.change("mode", "Manuale" if self.hub.single else "Automatica")

    async def async_turn_off(self, **kwargs):
        if not self.available:
            raise HomeAssistantError("Monitor")
        await self.hub.change("mode", "Spenta")


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Paired(entry.runtime_data, "pair", "VMC")])
