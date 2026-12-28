from homeassistant.components.button import ButtonEntity

from homeassistant.util import dt

from .entity import Base


class ResumeSplit(Base, ButtonEntity):
    async def async_press(self):
        hub = self.hub
        async with hub.lock:
            if hub.closed or not hub.split.resume(dt.now().timestamp()):
                return
            await hub.store.async_save(dict(hub.p))
            await hub.update()


class Completed(Base, ButtonEntity):
    async def async_press(self):
        async with self.hub.lock:
            if self.hub.closed:
                return
            key = self.key.removeprefix("reset_")
            self.hub.p[key] = 0
            self.hub.values[key] = 0
            self.hub.p.get("notified", {}).pop(key, None)
            await self.hub.store.async_save(dict(self.hub.p))
            self.async_write_ha_state()


async def async_setup_entry(hass, entry, async_add_entities):
    if not entry.runtime_data.single:
        async_add_entities([ResumeSplit(entry.runtime_data, "ac_resume", "Riprendi automazione")])
    async_add_entities(
        [
            Completed(entry.runtime_data, "reset_clean", "Pulizia eseguita"),
            Completed(entry.runtime_data, "reset_filter", "Filtro sostituito"),
        ]
    )
