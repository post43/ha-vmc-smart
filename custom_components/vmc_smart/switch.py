from copy import deepcopy
from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt

from .engine import DAYS
from .entity import Base
from .split import SWITCHES


class Toggle(Base, SwitchEntity):
    _unrecorded_attributes = frozenset({"profiles","profile_entry","calibrations"})

    @property
    def extra_state_attributes(self):
        if self.key == "renewal":
            cfg=self.hub.profiles.cfg
            public={k:deepcopy(cfg[k]) for k in ("enabled","items","active","manual","rev","until","missing") if k in cfg}
            return dict(self.hub.values.get("renewal",{}), calibrations=dict(deepcopy(self.hub.p["calibrations"]), flow_editor=1), profiles=public, profile_entry=self.hub.entry.entry_id)
        if self.key == "boost":
            return {"boost_end_epoch": self.hub.p["boost"] if self.is_on else 0}
        return None

    @property
    def is_on(self):
        if self.key == "renewal":
            return self.hub.renewal.active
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
    hub = entry.runtime_data
    items = [
        Toggle(hub, "boost", "Boost 15 min"),
        Toggle(hub, "custom_week", "Orari distinti"),
    ]
    if not hub.single:
        items.append(Toggle(hub, "renewal", "Ricambio rapido"))
        items.append(Toggle(hub, "cool", "Free cooling"))
        items.extend(Toggle(hub, k, name) for k, name in SWITCHES.items())
    items.extend(Toggle(hub, f"weekday{i}", day) for i, day in enumerate(DAYS))
    async_add_entities(items)
