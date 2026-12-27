from homeassistant.components.select import SelectEntity

from .engine import EXTRACT_MODES, MODES, SEASONS, SPLIT_PROFILES
from .entity import Base


class Choice(Base, SelectEntity):
    @property
    def options(self):
        if self.hub.single:
            return EXTRACT_MODES
        if self.key == "ac_profile":
            return SPLIT_PROFILES
        return MODES if self.key == "mode" else SEASONS

    @property
    def current_option(self):
        return self.hub.p[self.key]

    @property
    def extra_state_attributes(self):
        return {"vmc_zone": "extract" if self.hub.single else "dual"}

    async def async_select_option(self, option):
        await self.hub.change(self.key, option)


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.single:
        async_add_entities([Choice(entry.runtime_data, "mode", "Programma")])
        return
    async_add_entities(
        [
            Choice(entry.runtime_data, "mode", "Programma"),
            Choice(entry.runtime_data, "ac_profile", "Profilo split"),
            Choice(entry.runtime_data, "season", "Stagione"),
        ]
    )
