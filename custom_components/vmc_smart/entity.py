from homeassistant.helpers.entity import Entity


class Base(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, hub, key, label):
        self.hub = hub
        self.key = key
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
