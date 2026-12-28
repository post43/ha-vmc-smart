"""Paired ventilation controller."""

import asyncio
import logging
from datetime import timedelta

from homeassistant.core import callback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt

from .engine import EX_NUM, NUM, climate, curve, demand_step, extract_plan, plan
from .engine import number as parse_number
from .probes import Probes
from .renewal import Renewal
from . import calibrations
from .profiles import Profiles, FIELDS
from homeassistant.helpers.service import async_register_admin_service
import voluptuous as vol
from homeassistant.exceptions import HomeAssistantError
from .smart import Supervisor, automatic
from .split import Split, comfort_enabled, direction, reset
from .engine import split_period, validate_ach, paired_rate
from .split import init as init_split

PLATFORMS = ["button", "sensor", "number", "select", "switch", "time", "fan"]
LOGGER = logging.getLogger(__name__)


class Hub:
    single = False

    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.sources = dict(entry.data)
        self.store = Store(hass, 1, "vmc_smart." + entry.entry_id)
        self.entities = set()
        self.lock = asyncio.Lock()
        self.pending = None
        self.demand = False
        self.last = None
        self.values = {}
        self.smart = Supervisor(self)
        if not self.single:
            self.split = Split(self)
            self.probes = Probes()
        self.closed = False
        self.misses = 0

    async def load(self):
        self.p = {k: self.entry.data.get(k, v[4]) for k, v in NUM.items()}
        self.p.update(
            mode="Monitor",
            season="Calendario",
            cool=False,
            boost=0,
            start="08:00:00",
            end="18:00:00",
        )
        saved = await self.store.async_load() or {}
        self.p.update(saved)
        self.renewal = Renewal()
        if not self.single:
            init_split(self.p)
            calibrations.init(self.p)
            self.profiles = Profiles(self.p, self.renewal)
        revision = self.sources.get("binding_revision", 0)
        if self.p.get("binding_revision", 0) != revision:
            if not self.single:
                self.profiles.disable()
            self.p.update(mode="Monitor", boost=0, binding_revision=revision)
            if not self.single:
                reset(self.p)
                self.p.pop("ac_error", None)
            await self.store.async_save(dict(self.p))
        for i in range(7):
            self.p.setdefault(f"weekday{i}", True)
            self.p.setdefault(f"start{i}", self.p["start"])
            self.p.setdefault(f"end{i}", self.p["end"])
        self.p.setdefault("custom_week", False)
        if self.single:
            if not saved.get("extract_v2"):
                self.p.update(volume=0, flow=0, extract_v2=True)
            for k, spec in EX_NUM.items():
                self.p.setdefault(k, spec[4])
            self.p.setdefault("cycle_start", dt.now().timestamp())
            self.extra = 0
            self.waiting = None
        await self.tick()

    def read(self, key):
        s = self.hass.states.get(self.sources[key])
        return s.state if s else None

    async def change(self, key, val):
        async with self.lock:
            if self.closed:
                return
            if key == "ach" or (key == "mode" and val == "ACH"):
                try:
                    goal = val if key == "ach" else self.p.get("profiles", {}).get("base", {}).get("ach", self.p["ach"])
                    validate_ach(self.p, goal, self.single)
                except ValueError as exc:
                    raise HomeAssistantError(str(exc)) from exc
            if key == "renewal":
                if val:
                    now = dt.now().timestamp()
                    if self.single or self.p["mode"] in ("Monitor", "Spenta") or self.p["boost"] > now:
                        raise HomeAssistantError("Seleziona un programma attivo senza Boost")
                    self.renewal.start(now)
                else:
                    self.renewal.stop()
                self.misses = 0
                await self.update()
                return
            if not self.single and key in FIELDS and self.profiles.cfg["enabled"]:
                self.profiles.disable()
                self.profiles.cfg["rev"] += 1
            if key == "mode" or (key == "boost" and val):
                self.renewal.stop()
            if self.single and key == "mode":
                self.extra = 0
                self.waiting = None
                if val == "Intermittente":
                    self.p["cycle_start"] = dt.now().timestamp()
            if key == "custom_week" and val and not self.p.get("week_initialized"):
                for i in range(7):
                    for keytime in ("start", "end"):
                        self.p[f"{keytime}{i}"] = self.p[keytime]
                self.p["week_initialized"] = True
            if not self.single:
                self.split.change(key, val)
            if not self.single and key in calibrations.KEYS and self.p[key]!=val:
                self.p["calibrations"]["active"]=""
                self.p["calibrations"]["rev"]+=1
            self.p[key] = val
            if key == "mode" and val in ("Spenta", "Monitor"):
                self.p["boost"] = 0
            self.misses = 0
            await self.store.async_save(dict(self.p))
            await self.update()

    async def tick(self, *args):
        async with self.lock:
            if not self.closed:
                await self.update()

    async def send(self, key, val):
        if self.sources != self.entry.data:
            raise RuntimeError("Zone configuration changed")
        entity = self.sources[key]
        domain = entity.split(".")[0]
        service, field = (
            ("set_value", "value")
            if domain == "number"
            else ("select_option", "option")
        )
        await asyncio.wait_for(
            self.hass.services.async_call(
                domain, service, {"entity_id": entity, field: val}, blocking=True
            ),
            12,
        )

    def motor(self, j):
        """Estimate operation from the mode, not the retained power flag."""
        preset = self.read(f"preset{j}")
        if preset == "OFF":
            return "off"
        if preset == "ON" and self.read(f"fan{j}") == "on":
            return "on"
        return None

    async def control(self, target):
        if target is None:
            return "Monitor"
        status = [self.read(f"preset{j}") for j in range(len(target))]
        if any(s not in ("ON", "OFF") for s in status):
            return "Sospesa • modalità Tuya"
        if target[0] and any(
            self.read(f"fan{j}") not in ("on", "off")
            or parse_number(self.read(f"speed{j}")) is None
            for j in range(len(target))
        ):
            return "Sospesa • dispositivo assente"
        mode = "ON" if target[0] else "OFF"
        mismatch = any(
            self.motor(j) != mode.lower()
            or status[j] != mode
            or (target[j] and parse_number(self.read(f"speed{j}")) != target[j])
            for j in range(len(target))
        )
        if not mismatch:
            self.misses = 0
            return "Conferma software"
        self.misses += 1
        if self.misses > 3:
            return "Verifica sul posto • riseleziona programma"
        if target[0]:
            for j, n in enumerate(target):
                if parse_number(self.read(f"speed{j}")) != n:
                    await self.send(f"speed{j}", n)
            if any(
                parse_number(self.read(f"speed{j}")) != n for j, n in enumerate(target)
            ):
                return "Attesa livelli"
        results = await asyncio.gather(
            *(
                self.send(f"preset{j}", mode)
                for j in range(len(target))
                if status[j] != mode
            ),
            return_exceptions=True,
        )
        if any(isinstance(x, Exception) for x in results):
            return "Errore comando • verifica ventole"
        return "Attesa conferma"

    async def update(self):
        now = dt.now()
        stamp = now.timestamp()
        p = self.p
        v = self.values
        self.profiles.update(now, lambda eid: getattr(self.hass.states.get(eid),"state",None))
        summer = p["season"] == "Estate" or (
            p["season"] == "Calendario" and 5 <= now.month <= 9
        )
        v["season_now"] = "Estate" if summer else "Inverno"
        for j in (0, 1):
            t, h = [parse_number(self.read(k + str(j))) for k in ("t", "h")]
            v[f"t{j}"], v[f"h{j}"] = t, h
            v[f"a{j}"], v[f"d{j}"] = climate(t, h)
            n = parse_number(self.read(f"speed{j}"))
            state = self.motor(j)
            v[f"q{j}"] = (
                0
                if state == "off"
                else curve(p, j)[int(n)]
                if state == "on" and n and n.is_integer() and 1 <= n <= 10
                else None
            )
            v[f"level{j}"] = (
                None if v[f"q{j}"] is None else 0 if state == "off" else int(n)
            )
        eid = self.entry.options.get("split")
        v["split_configured"] = bool(eid)
        split_state = self.hass.states.get(eid) if eid else None
        self.probes.sample(p, v, stamp, split_state)
        if comfort_enabled(p) and split_state and p["mode"] in ("Automatica", "ACH"):
            period = split_period(p, now, p["ac_presence"] and getattr(self.smart, "occupied", False))
            cycle = direction(p, period, split_state.state, v["t0"])
            if cycle:
                # Clima Smart reads season_now before issuing its group advice.
                summer = cycle == "cool"
                v["season_now"] = "Estate" if summer else "Inverno"
        valid = v["a0"] is not None and v["a1"] is not None and v["t0"] is not None
        if v["conflict"] or not v["outside_ready"]:
            self.demand = False
            self.pending = None
        request = False
        if valid and not v["conflict"] and v["outside_ready"]:
            delta = v["a0"] - v["a1"]
            i, o = v["t0"], v["t1"]
            request = (v["h0"] > p["rh"] + 3 and delta > 1 and abs(i - o) <= 6) or (
                summer
                and p["cool"]
                and delta >= 0
                and i > p["temp"]
                and 18 <= o <= i - 2
            )
        if request == self.demand:
            self.pending = None
        elif self.pending is None:
            self.pending = stamp
        elif stamp - self.pending >= (180 if request else 300):
            self.demand = request
            self.pending = None
        v["climate"] = (
            "Sensori assenti"
            if not valid
            else "Intensiva"
            if self.demand
            else "Ordinaria"
        )
        i, o = v["t0"], v["t1"]
        v["renewal"] = self.renewal.sample(stamp, p["volume"], v["q1"], v["q0"])
        if self.profiles.cfg.get("air") and not self.renewal.active:
            self.profiles.update(now, lambda eid: getattr(self.hass.states.get(eid),"state",None))
        q = v["q1"]
        v["changes"] = paired_rate(p["volume"], v["q0"], v["q1"])
        v["power"] = (
            0.0
            if q == 0
            else round(0.34 * q * max(0, i - o), 1)
            if i is not None and o is not None and q is not None
            else None
        )
        if p.get("date") != now.date().isoformat():
            p.update(date=now.date().isoformat(), energy=0, hours0=0, hours1=0)
            self.last = None
        if self.last:
            start, w, states = self.last
            hours = max(0, stamp - start) / 3600 if stamp - start <= 120 else 0
            p["energy"] += hours * (w or 0) / 1000
            for j, s in enumerate(states):
                if s == "on":
                    p[f"hours{j}"] += hours
        self.last = (stamp, v["power"], [self.motor(j) for j in (0, 1)])
        for k in ("energy", "hours0", "hours1"):
            v[k] = round(p[k], 4)
        v["calibration"] = sum(p[k] > 0 for k in NUM if k.startswith("q"))
        self.smart.sample(now)
        if v["probe_alert"]:
            self.smart.alerts["probes"] = "Scostamento persistente • " + v["inside_quality"]
        try:
            target = plan(p, now, self.demand)
            target, v["reason"] = automatic(
                p,
                now,
                target,
                self.smart.occupied,
                self.smart.co2,
                self.smart.active,
                self.entry.options,
                self.single,
            )
            target = self.profiles.target(stamp, target, self.smart.co2)
            if self.profiles.cfg.get("active"):
                v["reason"] = "Profilo • " + next(x["name"] for x in self.profiles.cfg["items"] if x["id"]==self.profiles.cfg["active"])
            if self.renewal.active and target is not None and p["mode"] not in ("Monitor", "Spenta"):
                target = (10, 10)
                v["reason"] = "Ricambio rapido"
            if target != getattr(self, "target", None):
                self.misses = 0
            self.target = target
            v["status"] = await self.control(target)
        except ValueError as exc:
            v["status"] = "Errore • " + str(exc)
        except Exception:
            LOGGER.exception("VMC Smart command failed")
            v["status"] = "Errore • verifica locale"
        if self.renewal.active and v["status"].startswith(("Errore", "Verifica", "Sospesa")):
            self.renewal.stop("Interrotto · verifica ventole")
            v["renewal"] = self.renewal.sample(stamp, p["volume"], v["q1"], v["q0"])
        if self.sources == self.entry.data:
            await self.split.tick(now)
        await self.smart.finish(now)
        self.store.async_delay_save(lambda: dict(p), 10)
        for entity in tuple(self.entities):
            entity.async_write_ha_state()


class ExtractHub(Hub):
    single = True

    async def update(self):
        now = dt.now()
        stamp = now.timestamp()
        p, v = self.p, self.values
        state = self.motor(0)
        speed = parse_number(self.read("speed0"))
        v["level0"] = (
            0
            if state == "off"
            else int(speed)
            if state == "on" and speed and speed.is_integer() and 1 <= speed <= 10
            else None
        )
        v["t0"] = parse_number(self.read("t0"))
        v["h0"] = parse_number(self.read("h0"))
        v["a0"], v["d0"] = climate(v["t0"], v["h0"])
        level = v["level0"]
        q = curve(p, 0)[level] if level is not None and p["flow"] else None
        v["q0"] = round(q, 2) if q is not None else None
        v["changes"] = (
            round(q / p["volume"], 2) if q is not None and p["volume"] else None
        )
        goal = demand_step(p, v, self.extra)
        if goal == self.extra:
            self.waiting = None
        elif not self.waiting or self.waiting[0] != goal:
            self.waiting = (goal, stamp)
        elif stamp - self.waiting[1] >= (120 if goal > self.extra else 300):
            self.extra = goal
            self.waiting = None
        v["climate"] = (
            "Sensori incompleti"
            if v["a0"] is None
            else "In attesa"
            if self.waiting
            else "Intensiva"
            if self.extra
            else "Ordinaria"
        )
        if p.get("date") != now.date().isoformat():
            p.update(date=now.date().isoformat(), hours0=0)
            self.last = None
        if self.last:
            previous, running = self.last
            if running and 0 < stamp - previous <= 120:
                p["hours0"] += (stamp - previous) / 3600
        self.last = (stamp, state == "on")
        v["hours0"] = round(p["hours0"], 4)
        self.smart.sample(now)
        try:
            target = extract_plan(p, now, self.extra)
            target, v["reason"] = automatic(
                p,
                now,
                target,
                self.smart.occupied,
                self.smart.co2,
                self.smart.active,
                self.entry.options,
                self.single,
            )
            if target != getattr(self, "target", None):
                self.misses = 0
            self.target = target
            v["status"] = await self.control(target)
            if state is None and target is None:
                v["status"] = "Monitor • stato incerto"
        except ValueError as exc:
            v["status"] = str(exc)
        except Exception:
            LOGGER.exception("Extract command failed")
            v["status"] = "Errore • verifica locale"
        await self.smart.finish(now)
        self.store.async_delay_save(lambda: dict(p), 10)
        for entity in tuple(self.entities):
            entity.async_write_ha_state()


async def async_setup(hass, config):
    async def calibration(call):
        data=call.data
        entry=hass.config_entries.async_get_entry(data["entry_id"])
        hub=getattr(entry,"runtime_data",None)
        if not isinstance(hub,Hub) or hub.single:
            raise HomeAssistantError("VMC doppio flusso non disponibile")
        async with hub.lock:
            if hub.closed:
                raise HomeAssistantError("VMC non disponibile")
            from copy import deepcopy
            updated=deepcopy(hub.p)
            try:
                calibrations.change(updated,data,hub.renewal,dt.now().timestamp())
            except (TypeError,KeyError,ValueError) as err:
                raise HomeAssistantError(str(err)) from err
            await hub.store.async_save(updated)
            hub.p["calibrations"]=updated["calibrations"]
            if data["action"]=="apply":
                hub.p.update(calibrations.snapshot(updated))
                hub.misses=0
                await hub.update()
            else:
                for entity in tuple(hub.entities):
                    if getattr(entity,"key",None)=="renewal":
                        entity.async_write_ha_state()
    async_register_admin_service(hass,"vmc_smart","calibration",calibration,vol.Schema({
        vol.Required("entry_id"):str,vol.Required("revision"):int,
        vol.Required("action"):vol.In(["apply","save","delete"]),
        vol.Optional("profile"):str,vol.Optional("item"):dict,
    }))

    from . import split_options
    split_options.register(hass,"vmc_smart",Hub)

    async def command(call):
        data = call.data
        entry = hass.config_entries.async_get_entry(data["entry_id"])
        hub = getattr(entry, "runtime_data", None)
        if not isinstance(hub, Hub) or hub.single or hub.closed:
            raise HomeAssistantError("VMC doppio flusso non disponibile")
        async with hub.lock:
            if hub.closed:
                raise HomeAssistantError("VMC non disponibile")
            try:
                if data["action"] in ("select", "auto"):
                    cfg = hub.profiles.cfg
                    pending = [data.get("profile")] if data["action"] == "select" else [
                        x["id"] for x in cfg["items"] if x["slots"] or x["entity"]]
                    by_id = {x["id"]: x for x in cfg["items"]}
                    seen = set()
                    while pending:
                        key = pending.pop()
                        if key in seen or key not in by_id:
                            continue
                        seen.add(key)
                        profile = by_id[key]
                        if profile["mode"] == "ACH":
                            validate_ach(hub.p, profile["ach"])
                        pending.append(profile["next"])
                hub.profiles.command(data["action"], data.get("profile",""),
                                     data.get("items"), data["revision"])
            except (TypeError, ValueError, KeyError) as err:
                raise HomeAssistantError(str(err)) from err
            hub.misses = 0
            await hub.update()
            await hub.store.async_save(dict(hub.p))
    async_register_admin_service(hass, "vmc_smart", "profiles", command, vol.Schema({
        vol.Required("entry_id"):str, vol.Required("revision"):int,
        vol.Required("action"):vol.In(["auto","select","disable","save"]),
        vol.Optional("profile"):str, vol.Optional("items"):list,
    }))
    return True


async def async_setup_entry(hass, entry):
    hub = (ExtractHub if entry.data.get("extract_only") else Hub)(hass, entry)
    entry.runtime_data = hub
    await hub.load()

    @callback
    def movement(event):
        state = event.data.get("new_state")
        if state and state.state == "on":
            hub.smart.until = dt.now().timestamp() + 60 * entry.options.get("hold", 10)

    unsubscribe = None

    @callback
    def watch():
        nonlocal unsubscribe
        if unsubscribe:
            unsubscribe()
        sensors = entry.options.get("occupancy") or []
        unsubscribe = (
            async_track_state_change_event(hass, sensors, movement) if sensors else None
        )

    async def options_changed(hass, entry):
        if hub.closed or hub.sources != entry.data:
            return
        watch()
        await hub.tick()

    watch()
    entry.async_on_unload(lambda: unsubscribe() if unsubscribe else None)
    entry.async_on_unload(entry.add_update_listener(options_changed))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(
        async_track_time_interval(hass, hub.tick, timedelta(seconds=20))
    )
    return True


async def async_unload_entry(hass, entry):
    hub = entry.runtime_data
    async with hub.lock:
        ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        if ok:
            hub.closed = True
            await hub.store.async_save(dict(hub.p))
        return ok


async def async_remove_entry(hass, entry):
    await Store(hass, 1, "vmc_smart." + entry.entry_id).async_remove()
