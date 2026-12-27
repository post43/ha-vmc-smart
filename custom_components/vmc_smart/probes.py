"""Air temperatures in Celsius. Humidity calculations stay with the duct probes."""

from .engine import number

SETTINGS = {
    "weight_idle": ("Peso aspirazione ferma", 0, 100, 1, 10, "%"),
    "weight_warm": ("Peso aspirazione avvio", 0, 100, 1, 30, "%"),
    "weight_run": ("Peso aspirazione stabile", 0, 100, 1, 60, "%"),
    "settle": ("Stabilizzazione sonde", 0, 30, 1, 3, "min"),
    "gap_limit": ("Soglia scostamento", 0.5, 15, 0.5, 3, "°C"),
}
READINGS = {
    "duct": ("Temperatura aspirazione", "°C"),
    "ac_probe": ("Temperatura split", "°C"),
    "gap": ("Scostamento sonde", "°C"),
    "weight": ("Peso aspirazione attivo", "%"),
    "inside_quality": ("Stato sonde interne", None),
    "outside_quality": ("Stato sonda esterna", None),
}


def split_temp(state):
    if not state or state.state in ("unknown", "unavailable"):
        return None
    if state.attributes.get("temperature_unit", "°C") != "°C":
        return None
    return indoor(state.attributes.get("current_temperature"))


def indoor(value):
    t = number(value)
    return t if t is not None and -10 < t < 55 else None


class Probes:
    def __init__(self):
        self.started = [None, None]

    def sample(self, p, v, stamp, split):
        stable = []
        for j in (0, 1):
            if not v[f"level{j}"]:
                self.started[j] = None
            elif self.started[j] is None:
                self.started[j] = stamp
            stable.append(
                self.started[j] is not None
                and stamp - self.started[j] >= 60 * p["settle"]
            )
        v["outside_ready"] = stable[1] and v["t1"] is not None
        v["outside_quality"] = (
            "Assente"
            if v["t1"] is None
            else "Flusso stabile"
            if stable[1]
            else "In stabilizzazione"
            if v["level1"]
            else "Attendibilità ridotta"
        )
        duct = v["duct"] = indoor(v["t0"])
        ac = v["ac_probe"] = split_temp(split)
        v["gap"] = None
        v["conflict"] = False
        if duct is None:
            v["t0"] = ac
            v["weight"] = 0 if ac is not None else None
            v["inside_quality"] = "Solo split" if ac is not None else "Sonde assenti"
        elif ac is None:
            v["weight"] = 100
            v["inside_quality"] = (
                "Solo aspirazione"
                if stable[0]
                else "Solo condotto • attendibilità ridotta"
            )
        else:
            gap = v["gap"] = round(abs(duct - ac), 3)
            v["conflict"] = gap > p["gap_limit"]
            phase = "run" if stable[0] else "warm" if v["level0"] else "idle"
            w = v["weight"] = p["weight_" + phase]
            v["t0"] = round((duct * w + ac * (100 - w)) / 100, 2)
            v["inside_quality"] = (
                "Scostamento elevato"
                if v["conflict"]
                else {
                    "run": "Flusso stabile",
                    "warm": "In stabilizzazione",
                    "idle": "Estrazione ferma o incerta",
                }[phase]
            )
