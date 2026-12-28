from homeassistant.components.number import NumberEntity, NumberMode

from .engine import EX_NUM, NUM, ach_limits
from .entity import Base
from .split import SETTINGS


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
    def native_max_value(self):
        if self.key == "ach":
            try:
                return ach_limits(self.hub.p, self.hub.single)[1]
            except ValueError:
                return self._attr_native_min_value
        return self._attr_native_max_value

    @property
    def extra_state_attributes(self):
        if self.key != "ach":
            return None
        try:
            capacity, limit = ach_limits(self.hub.p, self.hub.single)
        except ValueError as exc:
            return {"ach_error": str(exc)}
        return {"ach_capacity": round(capacity, 4), "ach_limit": limit,
                "ach_out_of_range": self.native_value > limit}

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
        for k, v in (
            EX_NUM if entry.runtime_data.single else {**NUM, **SETTINGS}
        ).items()
    )
