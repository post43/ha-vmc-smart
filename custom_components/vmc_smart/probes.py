"""Air temperatures in Celsius. Humidity calculations stay with the duct probes."""

from statistics import median

from .engine import number

SETTINGS = {
    "gap_delay": ("Conferma scostamento", 1, 60, 1, 10, "min"),
    "weight_idle": ("Peso aspirazione ferma", 0, 100, 1, 10, "%"),
    "weight_warm": ("Peso aspirazione avvio", 0, 100, 1, 30, "%"),
    "weight_run": ("Peso aspirazione stabile", 0, 100, 1, 60, "%"),
    "settle": ("Stabilizzazione sonde", 0, 30, 1, 3, "min"),
    "gap_limit": ("Soglia scostamento", 0.5, 15, 0.5, 3, "°C"),
}
READINGS = {
    "probe_offset": ("Scarto tipico split meno aspirazione", "°C"),
    "gap_residual": ("Scostamento residuo", "°C"),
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
        self.last = self.since = self.context = None

    def sample(self, p, v, stamp, split):
        if self.last is None or not 0 <= stamp - self.last <= 90:
            self.started = [None, None]
            self.since = None
        self.last = stamp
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
        v.update(gap=None, conflict=False, probe_alert=False, duct_fallback=False,
                 probe_offset=None, gap_residual=None)
        if duct is None or ac is None:
            self.since = None
            if ac is not None:
                v.update(t0=ac, weight=0, inside_quality="Solo split")
            elif duct is None:
                v.update(t0=None, weight=None, inside_quality="Sonde assenti")
            elif not stable[0] and (split is not None or v.get("split_configured")):
                v.update(t0=None, weight=None, inside_quality="Attesa aspirazione stabile")
            else:
                v.update(t0=duct, weight=100, inside_quality="Solo aspirazione" if stable[0]
                         else "Solo condotto • attendibilità ridotta")
            return

        phase = "run" if stable[0] else "warm" if v["level0"] else "idle"
        weight = p["weight_" + phase]
        quality = {"run": "Flusso stabile", "warm": "In stabilizzazione",
                   "idle": "Estrazione ferma o incerta"}[phase]
        delta = ac - duct
        v["gap"] = round(abs(delta), 3)
        limit = p["gap_limit"]
        delay = p.get("gap_delay", 10) * 60
        if not stable[0]:
            self.since = None
            if abs(delta) > limit:
                weight, quality = 0, quality + " • solo split"
        else:
            binding = [getattr(split, "entity_id", ""), p.get("binding_revision", 0)]
            mode = split.state if split.state in ("heat", "cool") else "other"
            context = (binding, mode, limit, delay)
            if self.context != context:
                self.context, self.since = context, None
            if p.get("probe_binding") != binding:
                p.update(probe_binding=binding, probe_history={})
            history = p.setdefault("probe_history", {}).setdefault(mode, [])
            history[:] = [row for row in history if 0 <= stamp - row[0] <= 86400]
            cap = min(1.5, limit / 2)
            offset = 0
            if len(history) >= 6:
                offset = max(-cap, min(cap, median(row[1] for row in history)))
                v["probe_offset"] = round(offset, 3)
            residual = v["gap_residual"] = round(abs(delta - offset), 3)
            if residual <= limit:
                self.since = None
                if abs(delta) <= limit and (not history or stamp - history[-1][0] >= 300):
                    history.append([stamp, round(delta, 3)])
                    del history[:-24]
            else:
                if self.since is None:
                    self.since = stamp
                v["probe_alert"] = stamp - self.since >= delay
                if residual > 2 * limit:
                    v["conflict"] = True
                    quality = "Scarto estremo • solo arresto concorde"
                    if p.get("ac_duct_fallback") and v["probe_alert"]:
                        v["duct_fallback"] = True
                        weight, quality = 100, "Scarto estremo • solo aspirazione stabile"
                elif v["probe_alert"]:
                    weight, quality = 100, "Scarto confermato • solo aspirazione"
                else:
                    quality = "Scostamento in verifica"
        v.update(weight=weight, inside_quality=quality,
                 t0=round((duct * weight + ac * (100 - weight)) / 100, 2))

