from homeassistant.components.select import SelectEntity

from .engine import MODES, SEASONS
from .entity import Base


class Choice(Base, SelectEntity):
    @property
    def options(self):
        return MODES if self.key == "mode" else SEASONS

    @property
    def current_option(self):
        return self.hub.p[self.key]

    async def async_select_option(self, option):
        await self.hub.change(self.key, option)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [
            Choice(entry.runtime_data, "mode", "Programma"),
            Choice(entry.runtime_data, "season", "Stagione"),
        ]
    )
