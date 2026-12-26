import datetime

from homeassistant.components.time import TimeEntity

from .entity import Base


class Schedule(Base, TimeEntity):
    @property
    def native_value(self):
        return datetime.time.fromisoformat(self.hub.p[self.key])

    async def async_set_value(self, value):
        await self.hub.change(self.key, value.isoformat(timespec="seconds"))


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [
            Schedule(entry.runtime_data, "start", "Inizio fascia"),
            Schedule(entry.runtime_data, "end", "Fine fascia"),
        ]
    )
