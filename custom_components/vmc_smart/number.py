from homeassistant.components.number import NumberEntity, NumberMode

from .engine import NUM
from .entity import Base


class Setting(Base, NumberEntity):
    _attr_mode = NumberMode.BOX

    def __init__(self, hub, k, spec):
        name, lo, hi, step, _, unit = spec
        super().__init__(hub, k, name)
        self._attr_native_min_value = lo
        self._attr_native_max_value = hi
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self):
        return self.hub.p[self.key]

    async def async_set_native_value(self, value):
        await self.hub.change(
            self.key, round(value) if self.native_step == 1 else value
        )


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        Setting(entry.runtime_data, k, v)
        for k, v in NUM.items()
        if not entry.runtime_data.single or k in ("manual", "low", "day")
    )
