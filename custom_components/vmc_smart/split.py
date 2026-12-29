"""One explicitly selected climate device per dual-flow entry."""

import asyncio
import logging

from homeassistant.exceptions import HomeAssistantError

from .engine import SPLIT_PROFILES, number, split_period
from .probes import SETTINGS as PROBE_SETTINGS

LOG = logging.getLogger(__name__)
SWITCHES = {
    "ac_duct_fallback": "Aspirazione con scarto estremo",
    "ac_comfort": "Auto caldo freddo",
    "ac_force_stop": "Forza spegnimento fuori fascia",
    "ac_thermostat": "Termostato virtuale split",
    "ac_enabled": "Controllo split",
    "ac_start": "Avvio split",
    "ac_stop": "Arresto split",
    "ac_set": "Setpoint split",
    "ac_presence": "Presenza split",
    "ac_free": "Risparmio split",
}
SETTINGS = {
    **PROBE_SETTINGS,
    "ac_band": ("Isteresi split", 0.3, 3, 0.1, 0.5, "°C"),
    "ac_lead": ("Anticipo split", 0, 180, 5, 0, "min"),
    "ac_low": ("Inverno fuori fascia", 16, 30, 1, 17, "°C"),
    "ac_high": ("Estate fuori fascia", 16, 30, 1, 29, "°C"),
    "ac_heat": ("Obiettivo inverno", 16, 30, 1, 21, "°C"),
    "ac_cool": ("Obiettivo estate", 16, 30, 1, 26, "°C"),
    "ac_hold": ("Pausa manuale", 5, 720, 5, 60, "min"),
}


def init(p):
    p.setdefault("ac_profile", SPLIT_PROFILES[0])
    for k in SWITCHES:
        p.setdefault(k, False)
    for k, spec in SETTINGS.items():
        p.setdefault(k, spec[4])


def signature(state):
    return [
        state.state,
        number(state.attributes.get("temperature")) if state.state != "off" else None,
    ]


def reset(p):
    p.update(
        ac_enabled=False,
        ac_bound=None,
        ac_until=0,
        ac_pending=None,
        ac_prev=None,
        ac_pause_reason=None,
        ac_owner=False,
        ac_just_started=False,
    )


def comfort_enabled(p):
    return p.get("ac_comfort") and p.get("ac_thermostat") and p.get("ac_enabled")


def bounds(p, period):
    low, high = p["ac_heat"], p["ac_cool"]
    if period == "Ridotta":
        low, high = min(low, p["ac_low"]), max(high, p["ac_high"])
    return low, high


def direction(p, period, mode, temp):
    if mode in ("heat", "cool"):
        return mode  # Stop before considering the opposite cycle.
    if temp is None or period == "Fuori fascia":
        return None
    low, high = bounds(p, period)
    if temp <= low - p["ac_band"]:
        return "heat"
    if temp >= high + p["ac_band"]:
        return "cool"
    return None


def group_guard(hass, eid, season, stamp, request):
    entries = hass.config_entries.async_entries("clima_smart")
    configs = [e.options or e.data for e in entries]
    own = [d for d in configs if d.get("split") == eid]
    if not own and not request:
        return None
    if len(own) != 1 or stamp >= request.get("expires", 0) or request.get("season") != season:
        return "Auto • attesa coordinamento Clima Smart"
    group = own[0].get("group")
    if group:
        peers = [d for d in configs if d.get("group") == group and d.get("split") != eid]
        if not peers:
            return "Auto • gruppo incompleto"
        for peer in peers:
            state = hass.states.get(peer.get("split"))
            if not state or state.state not in ("off", season):
                return "Auto • conflitto unità esterna"
        shared = hass.data.get("clima_smart", {})
        lock = shared.get("lock")
        if (lock and lock.locked()) or stamp - shared.get("last", 0) < 30:
            return "Auto • attesa unità esterna"
    return None


class Split:
    def __init__(self, hub):
        self.h = hub
        self.ready = False

    def change(self, key, val):
        h = self.h
        p = h.p
        if key == "ac_enabled":
            p.pop("ac_error", None)
            if not val:
                p["clima_release"] = h.entry.options.get("split")
            device = h.entry.options.get("split")
            if val and (
                not device or not any(p[k] for k in ("ac_start", "ac_stop", "ac_set"))
            ):
                raise HomeAssistantError(
                    "Scegli lo split nelle opzioni e abilita almeno un permesso."
                )
            if val and p.get("ac_enabled"):
                return
            if val:
                state = h.hass.states.get(device)
                if state is None or state.state in ("unknown", "unavailable"):
                    raise HomeAssistantError("Split non disponibile")
                p["clima_release"] = None
                p.update(
                    ac_bound=device,
                    ac_prev=signature(state),
                    ac_until=0,
                    ac_pending=None,
                    ac_owner=False,
                )
            else:
                reset(p)

    def resume(self, stamp):
        h = self.h
        p = h.p
        eid = h.entry.options.get("split")
        if (not eid or p.get("ac_bound") != eid or not p.get("ac_enabled")
                or p.get("ac_pending") or p.get("ac_error")
                or stamp >= p.get("ac_until", 0)):
            return False
        state = h.hass.states.get(eid)
        if not state or state.state in ("unknown", "unavailable"):
            raise HomeAssistantError("Split non raggiungibile")
        if signature(state) != p.get("ac_prev"):
            raise HomeAssistantError("Stato cambiato. Attendi il prossimo aggiornamento e riprova.")
        p.update(ac_until=0, ac_pause_reason=None)
        return True

    async def tick(self, now):
        h = self.h
        p = h.p
        try:
            status = await self.step(now)
        except Exception:
            LOG.exception("Split control suspended")
            reset(p)
            status = "Errore split • riabilitare"
            p["ac_error"] = status
        if p.get("split_options"):
            from .split_options import reset_cycle
            if not p.get("ac_enabled") or h.values.get("ac_period") == "Fuori fascia" or status in ("Controllo disattivato","Pausa split da profilo") or (p.get("ac_prev") or [None])[0]=="off":
                reset_cycle(h)
        if p.get("ac_error"):
            status = p["ac_error"]
            h.smart.alerts["split"] = status
        h.values["ac_status"] = status

    async def step(self, now):
        h = self.h
        p, v = h.p, h.values
        period = v["ac_period"] = split_period(
            p, now, p["ac_presence"] and h.smart.occupied
        )
        v["ac_goal"] = None
        eid = h.entry.options.get("split")
        stamp = now.timestamp()
        if p.get("ac_bound") != eid:
            reset(p)
        if not eid:
            return "Nessuno split selezionato"
        state = h.hass.states.get(eid)
        if not state or state.state in ("unknown", "unavailable"):
            h.smart.alerts["split"] = "Split non raggiungibile"
            return "Split non raggiungibile"
        attr = state.attributes
        mode, target = cur = signature(state)
        if not p["ac_enabled"]:
            return "Controllo disattivato"
        auto = comfort_enabled(p)
        if mode in ("heat", "cool"):
            p.update(ac_cycle=mode, ac_cycle_running=True)
        elif mode == "off" and p.get("ac_cycle_running"):
            p.update(ac_cycle_running=False, ac_cycle_end=stamp)
        pending = p.get("ac_pending")
        if pending:
            if mode == pending[0] and (pending[1] is None or target == pending[1]):
                p["ac_pending"] = None
                p["ac_prev"] = cur
            elif stamp - pending[2] < 90:
                return "Attesa conferma split"
            else:
                reset(p)
                p["ac_error"] = "Comando non confermato • riabilitare"
                return p["ac_error"]
        prev = p.get("ac_prev")
        # A missing setpoint is not a manual edit. Some devices report
        # the mode first, followed by the setpoint on the next poll.
        if prev and mode == prev[0] and mode != "off":
            if target is None:
                cur = prev
            elif prev[1] is None:
                p["ac_prev"] = cur
                prev = cur
        if cur != prev:
            reason = "Variazione dello split"
            if prev:
                if mode != prev[0]:
                    reason = f"Modalità: {prev[0]} → {mode}"
                elif target is not None and prev[1] is not None:
                    reason = f"Temperatura impostata: {prev[1]:g} → {target:g} °C"
            p.update(
                ac_pause_reason=reason,
                ac_prev=cur,
                ac_until=stamp + 60 * p["ac_hold"],
                ac_owner=False,
                ac_just_started=False,
            )
        if stamp < p.get("ac_until", 0):
            return (
                "Pausa manuale • "
                + str(int((p["ac_until"] - stamp + 59) // 60))
                + " min"
            )
        if p.get("profile_climate")=="Pausa":
            return "Pausa split da profilo"
        if p["mode"] not in ("Automatica", "ACH") and p.get("profile_climate") not in ("Comfort","Ridotta"):
            return "In attesa di Automatica o ACH"
        if v["status"] != "Conferma software":
            return "Attesa conferma VMC"
        if not self.ready:
            self.ready = True
            return "Sincronizzazione split"
        request = h.hass.data.get("clima_smart_advice", {}).get(eid, {})
        managed_auto = (mode == "auto" and stamp < request.get("expires", 0)
                        and request.get("manage_auto") and p["ac_start"] and p["ac_set"])
        if mode not in ("off", "cool", "heat") and not managed_auto:
            return "Modalità manuale protetta"
        if (
            period in ("Ridotta", "Fuori fascia", "Presenza")
            and p["ac_presence"]
            and h.entry.options.get("occupancy")
            and v["presence"] == "Dato assente"
        ):
            return "Presenza non disponibile"
        active = period != "Fuori fascia"
        season = "cool" if v["season_now"] == "Estate" else "heat"
        if auto:
            choice = direction(p, period, mode, v.get("t0"))
            if choice:
                season = choice
                v["season_now"] = "Estate" if choice == "cool" else "Inverno"
        if mode not in ("off", season) and not managed_auto:
            return "Modalità diversa dalla stagione"
        desired = p["ac_" + season]
        if period == "Ridotta":
            desired = (
                min(desired, p["ac_low"])
                if season == "heat"
                else max(desired, p["ac_high"])
            )
        temp = v.get("t0")
        limit = stamp - p.get("ac_last", 0) < 300
        args = {"entity_id": eid}
        if not active:
            if mode == "off":
                return "Fuori fascia"
            force = (p.get("ac_force_stop", False) and p.get("ac_thermostat", False)
                     and p["ac_profile"] == SPLIT_PROFILES[0])
            if not p["ac_stop"] or not (p.get("ac_owner") or force):
                return ("Fuori fascia • arresto disabilitato" if not p["ac_stop"]
                        else "Fuori fascia • split non in gestione VMC")
            if force and "off" not in attr.get("hvac_modes", []):
                return "Fuori fascia • spegnimento non supportato"
            action = "set_hvac_mode"
            args["hvac_mode"] = "off"
            expected = ["off", None]
        else:
            # With unresolved disagreement, only let the thermostat stop
            # when even the less favourable probe has crossed the threshold.
            stop_only = v.get("conflict") and not v.get("duct_fallback")
            if stop_only:
                readings = (v.get("duct"), v.get("ac_probe"))
                if (mode != season or not p.get("ac_thermostat") or not p["ac_stop"]
                        or None in readings):
                    return "Scarto estremo • avvio e regolazione sospesi"
                temp = min(readings) if season == "heat" else max(readings)
            if temp is None or not -10 < temp < 55:
                return "Sonda interna assente"
            if auto:
                low, high = bounds(p, period)
                if low >= high:
                    return "Auto • obiettivo inverno deve essere inferiore a estate"
                if not choice and not managed_auto:
                    return f"Auto • comfort {low:g}–{high:g} °C"
                if not p["ac_stop"] or "off" not in attr.get("hvac_modes", []):
                    return "Auto • abilita arresto split e verifica modalità OFF"
            if season not in attr.get("hvac_modes", []):
                return "Modalità non supportata"
            if attr.get("temperature_unit", "°C") != "°C":
                return "Richiesti gradi Celsius"
            free = (
                period != "Ridotta"
                and not v.get("conflict")
                and p["ac_free"]
                and v.get("outside_ready")
                and p["cool"]
                and season == "cool"
                and v.get("t1") is not None
                and 18 <= v["t1"] <= temp - 2
                and v.get("a0") is not None
                and v.get("a1") is not None
                and v["a1"] <= v["a0"]
            )
            if free and not auto:
                desired += 1
            if not attr.get("min_temp", 16) <= desired <= attr.get("max_temp", 30):
                return "Setpoint fuori intervallo"
            v["ac_goal"] = desired
            virtual = p.get("ac_thermostat", False)
            band = p.get("ac_band", 0.5) if virtual else 0.5
            # A positive demand calls for heat in winter or cooling in summer.
            demand = round(desired - temp if season == "heat" else temp - desired, 4)
            if virtual and p["ac_stop"] and (
                (auto and managed_auto) or
                (mode == season and demand <= (0 if auto else -band))
            ):
                if "off" not in attr.get("hvac_modes", []):
                    return "Termostato • spegnimento non supportato"
                action = "set_hvac_mode"
                args["hvac_mode"] = "off"
                expected = ["off", None]
            elif stop_only:
                return "Scarto estremo • sonde non concordi per arresto"
            elif mode == "off" or managed_auto:
                if auto:
                    if free and demand < 1 + band:
                        return "Auto • free cooling prioritario"
                    if p.get("ac_cycle") not in (None, season):
                        remaining = p.get("ac_cycle_end", stamp) + 600 - stamp
                        if remaining > 0:
                            return f"Auto • attesa inversione {int((remaining + 59) // 60)} min"
                    reason = group_guard(h.hass, eid, season, stamp, request)
                    if reason:
                        return reason
                if not p["ac_start"]:
                    return "Avvio non consentito"
                if not p["ac_set"]:
                    return "Avvio richiede permesso setpoint"
                if demand < band:
                    if virtual:
                        return "Termostato • in attesa di richiesta"
                    return "Temperatura in fascia"
                action = "set_hvac_mode"
                args["hvac_mode"] = season
                expected = [season, None]
            elif not p["ac_set"] or (target is not None and target == desired):
                if p.get("split_options") and mode == season:
                    from .split_options import apply
                    await apply(h,eid,mode,h.profiles.cfg.get("active") or "*",p["split_options"],
                                lambda: p.get("ac_enabled") and not p.get("ac_error") and h.entry.options.get("split")==eid)
                if p["ac_set"]:
                    p["ac_just_started"] = False
                    return "Free cooling • +1 °C" if free and not auto else "Setpoint confermato"
                return "Setpoint manuale"
            elif target is None:
                return "Setpoint non disponibile"
            else:
                action = "set_temperature"
                args["temperature"] = desired
                expected = [season, desired]
                if p.get("ac_just_started"):
                    limit = False
        request = h.hass.data.get("clima_smart_advice", {}).get(eid, {})
        if stamp < request.get("expires", 0) and (mode == "off" or managed_auto) and expected[0] != "off":
            if request.get("blocked"):
                return "Clima Smart • verifica unità esterna"
            if request.get("reduce"):
                return "Clima Smart • avvio rinviato per potenza"
        if limit:
            return "Intervallo fra comandi"
        if h.hass.states.get(eid) is not state or h.entry.options.get("split") != eid:
            return "Aggiornamento split"
        p["ac_pending"] = [*expected, stamp]
        p["ac_last"] = stamp
        p["ac_just_started"] = action == "set_hvac_mode" and (mode == "off" or managed_auto)
        if action == "set_hvac_mode":
            p["ac_owner"] = mode == "off" or bool(managed_auto)
        monitor = h.hass.data.get("clima_smart_trace")
        if monitor:
            try:
                monitor.command(eid, "VMC Smart", action, args)
            except Exception:
                LOG.exception("Diagnostica non disponibile")
        await asyncio.wait_for(
            h.hass.services.async_call("climate", action, args, blocking=True), 12
        )
        return "Attesa conferma split"
