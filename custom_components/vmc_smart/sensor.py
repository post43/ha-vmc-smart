from homeassistant.components.sensor import SensorEntity, SensorStateClass
from .split_options import view

from .entity import Base
from .probes import READINGS
from .smart import FIELDS

S = {
    **READINGS,
    "ac_period": ("Fascia split", None),
    "ac_goal": ("Obiettivo split", "°C"),
    "status": ("Stato", None),
    "climate": ("Richiesta climatica", None),
    "season_now": ("Stagione attiva", None),
    "power": ("Dispersione stimata", "W"),
    "energy": ("Perdita termica oggi", "kWh"),
    "changes": ("Ricambi stimati", "1/h"),
    "calibration": ("Livelli calibrati", None),
}
for j, l in enumerate(("interno", "esterno")):
    for k, label, u in [
        ("t", "Temperatura", "°C"),
        ("h", "Umidità", "%"),
        ("a", "Umidità assoluta", "g/m³"),
        ("d", "Punto di rugiada", "°C"),
        ("q", "Portata stimata", "m³/h"),
        ("hours", "Ore oggi", "h"),
    ]:
        S[k + str(j)] = (label + " • " + l, u)


class Reading(Base, SensorEntity):
    def __init__(self, hub, k, name, u):
        super().__init__(hub, k, name)
        self._attr_native_unit_of_measurement = u
        if (
            u
            and k not in ("energy", "hours0", "hours1", "clean", "filter")
            and u != "kWh"
        ):
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def extra_state_attributes(self):
        if self.key == "ac_status":
            attrs = {"split_options": view(self.hub, True), "split_entity": self.hub.entry.options.get("split")}
            if str(self.native_value).startswith("Pausa manuale"):
                attrs["pause_reason"] = self.hub.p.get("ac_pause_reason")
                attrs["pause_until"] = self.hub.p.get("ac_until")
            return attrs
        if self.key in ("q0", "q1"):
            return {"fan_level": self.hub.values.get("level" + self.key[-1])}
        return None

    @property
    def native_value(self):
        return self.hub.values.get(self.key)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Reading(entry.runtime_data, k, *v) for k, v in FIELDS.items()])
    if entry.runtime_data.single:
        names = {
            k: S[k]
            for k in (
                "status",
                "t0",
                "h0",
                "a0",
                "d0",
                "hours0",
                "q0",
                "changes",
                "climate",
            )
        }
        names["level0"] = ("Livello estrazione", None)
        async_add_entities(Reading(entry.runtime_data, k, *v) for k, v in names.items())
        return
    async_add_entities([Reading(entry.runtime_data, "ac_status", "Stato split", None)])
    async_add_entities(Reading(entry.runtime_data, k, *v) for k, v in S.items())
