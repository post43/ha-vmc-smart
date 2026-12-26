from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt

from .engine import DAYS
from .entity import Base


class Toggle(Base, SwitchEntity):
    @property
    def extra_state_attributes(self):
        if self.key == "boost":
            return {"boost_end_epoch": self.hub.p["boost"] if self.is_on else 0}
        return None

    @property
    def is_on(self):
        return (
            self.hub.p["boost"] > dt.now().timestamp()
            if self.key == "boost"
            else self.hub.p[self.key]
        )

    async def async_turn_on(self, **kwargs):
        if self.key == "boost" and self.hub.p["mode"] in ("Spenta", "Monitor"):
            raise HomeAssistantError("Seleziona un programma attivo")
        await self.hub.change(
            self.key, dt.now().timestamp() + 900 if self.key == "boost" else True
        )

    async def async_turn_off(self, **kwargs):
        await self.hub.change(self.key, 0 if self.key == "boost" else False)


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.single:
        async_add_entities(
            [Toggle(entry.runtime_data, "boost", "Boost 15 min")]
            + [
                Toggle(entry.runtime_data, f"weekday{i}", day)
                for i, day in enumerate(DAYS)
            ]
        )
        return
    async_add_entities(
        [
            Toggle(entry.runtime_data, "boost", "Boost 15 min"),
            Toggle(entry.runtime_data, "cool", "Free cooling"),
        ]
    )
