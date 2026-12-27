"""Optional zone inputs, elapsed run time, interval energy and notices."""

import logging

from homeassistant.exceptions import HomeAssistantError

from .engine import number, weekly

_LOG = logging.getLogger(__name__)
FIELDS = {
    "presence": ("Presenza", None),
    "ppm": ("CO2", "ppm"),
    "hvac": ("Climatizzazione", None),
    "reason": ("Regolazione aria", None),
    "fault": ("Anomalie", None),
    "service": ("Manutenzione", None),
    "clean": ("Ore pulizia", "h"),
    "filter": ("Ore filtro", "h"),
    "watts": ("Potenza elettrica", "W"),
}
for kind, label in (("loss", "Dispersione termica"), ("electric", "Energia elettrica")):
    for suffix, period in zip(("day", "month", "year"), ("oggi", "mese", "anno")):
        FIELDS[f"{kind}_{suffix}"] = (f"{label} {period}", "kWh")


def automatic(p, now, requested, occupied, co2, active, opts, single):
    if p["mode"] != "Automatica" or p["boost"] > now.timestamp() or requested is None:
        return requested, "Boost" if p["boost"] > now.timestamp() and p["mode"] not in (
            "Monitor",
            "Spenta",
        ) else p["mode"]
    base = int(p["day"] if weekly(p, now) else p["low"])
    if not single:
        base = max(base, int(p["low"]))
    if occupied:
        base = max(base, int(p["day"]))
    high = int(p["high"])
    level = max(base, requested[0])
    why = "Presenza" if occupied else "Programma"
    if requested[0] > base:
        why = "Soglie climatiche"
    if active and opts.get("economy", False) and level > base:
        level = base
        why = "Risparmio clima"
    if co2:
        level = high
        why = "Priorità CO₂"
    level = min(high, level)
    return (
        (level,) if single else (level, int(max(1, min(10, level + p["trim"]))))
    ), why


class Supervisor:
    def __init__(self, hub):
        self.hub = hub
        self.last = None
        self.errors = {}
        self.co2 = False
        self.until = 0
        self.retry = {}
        self.options = None

    def sample(self, now):
        h = self.hub
        v, o = h.values, h.entry.options
        if self.options != o:
            self.until = 0
            self.co2 = False
            self.options = dict(o)
            self.retry.clear()
        stamp = now.timestamp()
        self.alerts = {}

        def states(k):
            return [h.hass.states.get(x) for x in (o.get(k) or [])]

        def valid(s):
            return s and s.state not in ("unavailable", "unknown")

        def measure(key, units):
            s = h.hass.states.get(o[key]) if o.get(key) else None
            return (
                number(s.state)
                if valid(s) and s.attributes.get("unit_of_measurement") in units
                else None
            )

        occ = states("occupancy")
        if any(valid(x) and x.state == "on" for x in occ):
            self.until = stamp + 60 * o.get("hold", 10)
        self.occupied = stamp < self.until
        v["presence"] = (
            "Non collegata" if not occ else "Presente" if self.occupied else "Assente"
        )
        if any(not valid(x) for x in occ):
            self.alerts["presence"] = "Sensore presenza non disponibile"
            if not self.occupied:
                v["presence"] = "Dato assente"
        units = states("climates")
        if (
            not h.single
            and o.get("split")
            and o["split"] not in (o.get("climates") or [])
        ):
            units.append(h.hass.states.get(o["split"]))
        acts = {x.attributes.get("hvac_action") for x in units if valid(x)}
        self.active = bool(acts & {"heating", "cooling", "drying", "preheating"})
        v["hvac"] = (
            "Non collegata"
            if not units
            else "Attiva"
            if self.active
            else "Inattiva"
            if acts and None not in acts
            else "Azione ignota"
        )
        estimated = False
        for unit in units:
            if not valid(unit) or unit.attributes.get("hvac_action") is not None:
                continue
            t = number(unit.attributes.get("current_temperature"))
            target = number(unit.attributes.get("temperature"))
            if (
                t is not None
                and target is not None
                and (
                    (unit.state == "heat" and t < target - 0.5)
                    or (unit.state == "cool" and t > target + 0.5)
                )
            ):
                estimated = True
        if not self.active and estimated:
            self.active = True
            v["hvac"] = "Richiesta stimata"
        elif units and all(valid(u) and u.state == "off" for u in units):
            v["hvac"] = "Spenta"
        if any(not valid(x) for x in units):
            self.alerts["hvac"] = "Climatizzatore non disponibile"
        ppm = measure("carbon", ("ppm",))
        if ppm is not None and ppm <= 0:
            ppm = None
        v["ppm"] = ppm
        if ppm is None:
            if o.get("carbon"):
                self.alerts["carbon"] = "CO₂ non disponibile in ppm"
            self.co2 = False
        else:
            threshold = o.get("threshold", 1000)
            self.co2 = ppm >= (threshold - 100 if self.co2 else threshold)
            if self.co2:
                self.alerts["co2"] = "CO₂ sopra soglia impostata"
        power = states("meters")
        v["watts"] = None
        if power:
            readings = []
            for item in power:
                x = number(item.state) if valid(item) else None
                unit = item.attributes.get("unit_of_measurement") if item else None
                if x is None or x < 0 or unit not in ("W", "kW"):
                    self.alerts["meter"] = "Potenza elettrica assente o unità errata"
                    break
                readings.append(x * (1000 if unit == "kW" else 1))
            else:
                v["watts"] = round(sum(readings), 3)
        if h.single:
            inlet = measure("inlet", ("°C",))
            if o.get("inlet") and inlet is None:
                self.alerts["inlet"] = "Sonda reintegro non disponibile"
            v["power"] = (
                round(0.34 * v["q0"] * max(0, v["t0"] - inlet), 1)
                if inlet is not None and v["q0"] is not None and v["t0"] is not None
                else None
            )
        motors = [h.motor(j) for j in range(1 if h.single else 2)]
        if None in motors or any(
            m == "on" and v.get(f"level{j}") is None for j, m in enumerate(motors)
        ):
            self.alerts["motor"] = "Stato motore o livello incerto"
        if "on" in motors and "off" in motors:
            self.alerts["pair"] = "Una sola ventola risulta attiva"
        if v.get("a0") is None or (not h.single and v.get("a1") is None):
            self.alerts["env"] = "Dati climatici assenti"
        self.integrate(now, "on" in motors)

    def integrate(self, now, running):
        p, v = self.hub.p, self.hub.values
        stamp = now.timestamp()
        date = now.date().isoformat()
        span = stamp - self.last[0] if self.last else 0
        hours = span / 3600 if 0 < span <= 120 else 0
        for key in ("clean", "filter"):
            p[key] = p.get(key, 0) + (hours if self.last and self.last[1] else 0)
            v[key] = round(p[key], 3)
        for period, mark in (("day", date), ("month", date[:7]), ("year", date[:4])):
            bucket = p.setdefault("period_" + period, {})
            if bucket.get("date") != mark:
                bucket.clear()
                bucket["date"] = mark
                dt_hours = min(
                    hours,
                    max(
                        0,
                        stamp
                        - now.replace(
                            hour=0, minute=0, second=0, microsecond=0
                        ).timestamp(),
                    )
                    / 3600,
                )
            else:
                dt_hours = hours
            for idx, (key, source) in enumerate(
                (("loss", "power"), ("electric", "watts")), 2
            ):
                if self.last and self.last[idx] is not None and dt_hours:
                    bucket[key] = bucket.get(key, 0) + self.last[idx] * dt_hours / 1000
                if v.get(source) is not None:
                    bucket.setdefault(key, 0)
                v[key + "_" + period] = round(bucket[key], 5) if key in bucket else None
        self.last = (stamp, running, v.get("power"), v.get("watts"))

    async def finish(self, now):
        h = self.hub
        v, p, o = h.values, h.p, h.entry.options
        stamp = now.timestamp()
        if v["status"] not in (
            "Monitor",
            "Conferma software",
            "Attesa livelli",
            "Attesa conferma",
        ):
            self.alerts["controller"] = v["status"]
        due = []
        for k, label in (("clean", "Pulizia"), ("filter", "Filtro")):
            interval = o.get(k + "_hours", 0)
            if interval and p[k] >= interval:
                due.append(label)
                self.alerts[k] = label + " da verificare"
        v["service"] = (
            ", ".join(due)
            if due
            else "In regola"
            if o.get("clean_hours") or o.get("filter_hours")
            else "Scadenze disattivate"
        )
        sent = p.setdefault("notified", {})
        for k in set(self.errors) | set(sent):
            if k not in self.alerts:
                self.errors.pop(k, None)
                sent.pop(k, None)
                self.retry.pop(k, None)
        messages = {}
        for k, msg in self.alerts.items():
            first = self.errors.setdefault(k, stamp)
            delay = 0 if k in ("clean", "filter", "probes") else 300 if k == "co2" else 120
            if stamp - first >= delay:
                messages[k] = msg
        v["fault"] = (
            " · ".join(
                dict.fromkeys(
                    m for k, m in messages.items() if k not in ("clean", "filter")
                )
            )[:250]
            or "Nessuna"
        )
        for k, msg in messages.items():
            if sent.get(k) == msg or stamp < self.retry.get(k, 0):
                continue
            self.retry[k] = stamp + 300
            title = "VMC · " + h.entry.title
            try:
                if o.get("local", True):
                    await h.hass.services.async_call(
                        "persistent_notification",
                        "create",
                        {
                            "notification_id": f"vmc_{h.entry.entry_id}_{k}",
                            "title": title,
                            "message": msg,
                        },
                        blocking=True,
                    )
                phone = o.get("phone", "none")
                if phone.startswith("mobile_app_"):
                    await h.hass.services.async_call(
                        "notify", phone, {"title": title, "message": msg}, blocking=True
                    )
                sent[k] = msg
            except (HomeAssistantError, TimeoutError, ValueError, OSError):
                _LOG.exception("Notification unavailable for %s", k)

