from homeassistant.helpers.entity import Entity


def entity_icon(key):
    for keys, icon in (
        (("t0", "t1", "duct", "ac_probe", "temp", "gap", "gap_limit", "ac_heat", "ac_cool"), "thermometer"),
        (("h0", "h1", "rh", "a0", "a1", "d0", "d1"), "water-percent"),
        (("q0", "level0"), "arrow-up-bold-circle-outline"),
        (("q1",), "arrow-down-bold-circle-outline"),
        (("ppm", "threshold"), "molecule-co2"),
        (("presence", "ac_presence"), "motion-sensor"),
        (("clean", "reset_clean"), "broom"),
        (("filter", "reset_filter", "service"), "air-filter"),
        (("fault",), "alert-circle-outline"),
        (("volume",), "cube-outline"),
        (("boost",), "fan-plus"),
        (("cool", "ac_free"), "snowflake"),
        (("season", "season_now"), "weather-partly-cloudy"),
        (("mode", "status", "reason"), "tune"),
        (("ach", "flow", "changes", "climate"), "weather-windy"),
        (("hvac",), "air-conditioner"),
    ):
        if key in keys:
            return "mdi:" + icon
    for prefix, icon in (
        ("ac_hold", "timer-outline"),
        ("ac_", "air-conditioner"),
        ("weekday", "calendar"),
        ("custom_week", "calendar-week"),
        ("start", "clock-start"),
        ("end", "clock-end"),
        ("hours", "clock-outline"),
        ("settle", "timer-outline"),
        ("weight", "scale-balance"),
        ("electric", "lightning-bolt"),
        ("watts", "lightning-bolt"),
        ("loss", "radiator"),
        ("power", "radiator"),
        ("energy", "radiator"),
        ("q", "tune"),
    ):
        if key.startswith(prefix):
            return "mdi:" + icon
    return "mdi:fan"


class Base(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, hub, key, label):
        self.hub = hub
        self.key = key
        self._attr_icon = entity_icon(key)
        e = hub.entry
        self._attr_unique_id = e.entry_id + "_" + key
        self._attr_name = label
        self._attr_device_info = {
            "identifiers": {("vmc_smart", e.entry_id)},
            "name": e.title,
            "manufacturer": "VMC Smart",
            "model": "Dual flow",
        }

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.hub.entities.add(self)
        self.async_on_remove(lambda: self.hub.entities.discard(self))
