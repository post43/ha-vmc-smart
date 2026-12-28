"""Run with python test_probes_adaptive.py, without a running Home Assistant."""
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

root = Path(__file__).parent
src = root / "custom_components" / "vmc_smart"
pkg = ModuleType("_vmc_test")
pkg.__path__ = [str(src if src.exists() else root)]
with patch.dict(sys.modules, {"_vmc_test": pkg, "homeassistant": ModuleType("homeassistant"),
                              "homeassistant.exceptions": NS(HomeAssistantError=Exception)}):
    from _vmc_test.probes import Probes
    from _vmc_test.split import Split, init, signature


class TestProbes(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.p = dict(mode="ACH", start="08:00:00", end="18:00:00")
        init(self.p)
        self.sensor = Probes()
        self.ac = NS(entity_id="climate.example", state="heat",
                     attributes=dict(temperature=25, hvac_modes=["heat", "cool"]))

    def read(self, stamp, duct=21.6667, ac=25, level=1):
        self.ac.attributes["current_temperature"] = ac
        v = dict(t0=duct, t1=15, level0=level, level1=1,
                 status="Conferma software", season_now="Inverno")
        self.sensor.sample(self.p, v, stamp, self.ac)
        return v

    def test_timing(self):
        self.assertEqual(self.read(0, level=0)["t0"], 25)
        self.assertEqual(self.read(20)["weight"], 0)
        for t in range(40, 800, 20):
            self.assertFalse(self.read(t)["probe_alert"])
        v = self.read(800)
        self.assertEqual((v["probe_alert"], v["conflict"], v["weight"]), (True, False, 100))
        self.assertFalse(self.read(820, duct=24)["probe_alert"])
        self.assertFalse(self.read(1000)["probe_alert"])

    def test_faults(self):
        self.assertIsNone(self.read(0, ac=None)["t0"])
        self.assertEqual(self.read(60, duct=None)["t0"], 25)
        self.assertIsNone(self.read(120, None, None)["t0"])
        self.assertTrue(self.read(180, 15)["conflict"])
        self.assertFalse(self.read(200, 15, level=0)["conflict"])

    def test_learning(self):
        for t in range(0, 1800, 60):
            self.read(t, 23)
        self.assertEqual(self.read(1800)["probe_offset"], 1.5)
        self.ac.state = "cool"
        self.assertIsNone(self.read(1820)["probe_offset"])
        self.ac.state = "heat"
        self.p["binding_revision"] = 1
        self.assertIsNone(self.read(1840)["probe_offset"])

    async def test_virtual(self):
        eid = self.ac.entity_id
        now = datetime(2026, 12, 28, 10)
        self.assertFalse(self.p["ac_thermostat"])
        self.p.update(ac_enabled=True, ac_start=True, ac_set=True, ac_stop=True,
                      ac_bound=eid, ac_thermostat=True)
        self.ac.attributes["hvac_modes"].append("off")
        call = AsyncMock()
        hass = NS(states={eid: self.ac}, services=NS(async_call=call), data={})
        hub = NS(hass=hass, p=self.p, entry=NS(options={"split": eid}))
        control = Split(hub)
        control.ready = True
        async def run(mode, temp, summer=False, **opts):
            call.reset_mock()
            self.ac.state = mode
            self.ac.attributes["temperature"] = 26 if summer else 21
            self.p.update(ac_prev=signature(self.ac), ac_pending=None, ac_last=0,
                          ac_until=0, ac_stop=True, ac_owner=False, ac_band=0.5)
            self.p.update(opts)
            hub.values = dict(t0=temp, status="Conferma software",
                              season_now="Estate" if summer else "Inverno")
            await control.step(now)
            return call.await_args.args[2]["hvac_mode"] if call.await_count else None
        self.assertEqual(await run("heat", 21.5), "off")
        self.assertEqual(await run("off", 20.5), "heat")
        self.assertIsNone(await run("heat", 21.49))
        self.assertIsNone(await run("off", 20.51))
        self.assertIsNone(await run("heat", 21.6, ac_band=1))
        self.assertIsNone(await run("heat", 23, ac_stop=False))
        self.assertIsNone(await run("heat", 23, ac_last=now.timestamp()-299))
        self.assertIsNone(await run("heat", 23, ac_until=now.timestamp()+60))
        self.assertEqual(await run("cool", 25.5, True), "off")
        self.assertEqual(await run("off", 26.5, True), "cool")
        hass.data["clima_smart_advice"] = {eid: dict(expires=now.timestamp()+60, blocked=True)}
        self.assertIsNone(await run("off", 19))
        self.assertIsNone(await run("heat", 23, ac_thermostat=False))

    async def test_force_stop(self):
        eid = self.ac.entity_id
        now = datetime(2026, 12, 28, 22)
        self.assertFalse(self.p["ac_force_stop"])
        self.ac.attributes.update(temperature=21, hvac_modes=["heat","cool","off"])
        call = AsyncMock()
        hass = NS(states={eid: self.ac}, services=NS(async_call=call), data={})
        hub = NS(hass=hass, p=self.p, entry=NS(options={"split": eid}),
                 values=dict(t0=16, status="Conferma software", season_now="Inverno"),
                 smart=NS(occupied=True))
        control = Split(hub)
        control.ready = True
        initial = dict(self.p, ac_enabled=True, ac_bound=eid, ac_prev=signature(self.ac),
                       ac_stop=True, ac_set=True, ac_thermostat=True, ac_force_stop=True)
        for override in [dict(ac_force_stop=False), dict(ac_thermostat=False),
                         dict(ac_enabled=False), dict(ac_stop=False), dict(ac_presence=True),
                         dict(ac_profile="Continua 24h"), dict(ac_profile="Ridotta fuori fascia", ac_set=False),
                         dict(ac_until=now.timestamp()+60), dict(ac_last=now.timestamp()-299),
                         dict(ac_prev=["off",None]), dict(mode="Monitor")]:
            self.p.clear()
            self.p.update(initial | override)
            await control.step(now)
            call.assert_not_awaited()
        self.p.update(initial)
        await control.step(now.replace(hour=10))
        call.assert_not_awaited()
        await control.step(now)
        call.assert_awaited_once_with("climate", "set_hvac_mode",
                                      {"entity_id": eid, "hvac_mode": "off"}, blocking=True)
        self.ac.state = "off"
        self.assertEqual(await control.step(now), "Fuori fascia")
        self.assertEqual(call.await_count, 1)

    async def test_resume(self):
        eid = self.ac.entity_id
        now = datetime(2026, 12, 28, 22)
        self.ac.attributes.update(temperature=21, hvac_modes=["heat","off"])
        p = self.p
        p.update(ac_bound=eid, ac_enabled=True, ac_thermostat=True, ac_stop=True,
                 ac_set=True, ac_profile="Ridotta fuori fascia", ac_low=19,
                 ac_prev=["off",None], ac_last=now.timestamp()-50)
        call = AsyncMock()
        hub = NS(hass=NS(states={eid:self.ac}, data={}, services=NS(async_call=call)),
                 p=p, entry=NS(options={"split":eid}),
                 values=dict(t0=23, status="Conferma software", season_now="Inverno"))
        control = Split(hub)
        control.ready = True
        self.assertIn("Pausa manuale", await control.step(now))
        self.assertIn("off → heat", p["ac_pause_reason"])
        self.assertTrue(control.resume(now.timestamp()))
        self.assertFalse(control.resume(now.timestamp()))
        self.assertIn("Intervallo", await control.step(now))
        call.assert_not_awaited()
        p["ac_last"] = 0
        await control.step(now)
        self.assertEqual(call.await_args.args[2]["hvac_mode"], "off")
        self.assertFalse(control.resume(now.timestamp()))
        p.update(ac_pending=["heat",None,now.timestamp()], ac_just_started=True)
        self.ac.attributes["temperature"] = None
        await control.step(now)
        self.ac.attributes["temperature"] = 19
        hub.values["t0"] = 19
        self.assertEqual(await control.step(now), "Setpoint confermato")
        p["ac_low"] = 20
        self.assertNotIn("Pausa manuale", await control.step(now))
        self.ac.attributes["temperature"] = 20
        await control.step(now)
        self.ac.attributes["temperature"] = 22
        self.assertIn("Pausa manuale", await control.step(now))
        self.assertIn("20 → 22", p["ac_pause_reason"])

    async def test_auto_comfort(self):
        eid = self.ac.entity_id
        now = datetime(2026, 12, 28, 12)
        stamp = now.timestamp()
        self.assertFalse(self.p["ac_comfort"])
        self.ac.attributes.update(temperature=21, hvac_modes=["heat","cool","off"])
        call = AsyncMock()
        entries = []
        hass = NS(states={eid:self.ac}, data={}, services=NS(async_call=call),
                  config_entries=NS(async_entries=lambda _: entries))
        hub = NS(hass=hass, p=self.p, entry=NS(options={"split":eid}))
        ctrl = Split(hub)
        ctrl.ready = True
        self.p.update(ac_enabled=True, ac_bound=eid, ac_start=True, ac_set=True,
                      ac_stop=True, ac_comfort=True, ac_thermostat=True, cool=True)
        async def sample(mode, t, at=now, **fields):
            call.reset_mock()
            self.ac.state = mode
            self.p.update(ac_prev=signature(self.ac), ac_pending=None, ac_last=0)
            hub.values = dict(t0=t, status="Conferma software", season_now="Inverno", **fields)
            msg = await ctrl.step(at)
            return call.await_args.args[2].get("hvac_mode") if call.await_count else msg
        self.assertIn("comfort", await sample("off", 23))
        self.assertEqual(await sample("off", 20.5), "heat")
        self.assertEqual(await sample("off", 26.5), "cool")
        self.assertEqual(hub.values["season_now"], "Estate")
        self.p["ac_free"] = True
        self.assertIn("free cooling", await sample("off", 27, outside_ready=True, t1=21, a0=10, a1=8))
        self.assertIn("sonde", await sample("off", 28, conflict=True))
        self.assertIn("Fuori fascia", await sample("off", 28, now.replace(hour=22)))
        self.p.update(ac_profile="Ridotta fuori fascia", ac_low=19, ac_high=29)
        self.assertIn("19–29", await sample("off", 28, now.replace(hour=22)))
        self.assertEqual(await sample("heat", 21), "off")
        self.assertIn("inversione", await sample("off", 28))
        later = now.replace(minute=10)
        self.assertEqual(await sample("off", 28, later), "cool")
        entries.extend([NS(options={"group":"A","split":s}) for s in (eid,"climate.peer")])
        self.assertIn("coordin",await sample("off",28,later))
        advice = dict(season="heat", expires=stamp+640)
        hass.data["clima_smart_advice"] = {eid:advice}
        self.assertIn("coordin",await sample("off",28,later))
        advice["season"] = "cool"
        hass.states["climate.peer"] = NS(state="heat")
        self.assertIn("conflitto",await sample("off",28,later))
        hass.states["climate.peer"].state = "off"
        advice["blocked"] = True
        self.assertIn("verifica",await sample("off",28,later))
        advice["blocked"] = False
        self.assertEqual(await sample("off",28,later), "cool")
        self.assertEqual(await sample("cool",26,later), "off")
        self.p["ac_heat"] = 27
        self.assertIn("inferiore",await sample("off",28,later))

    async def test_control(self):
        for t in range(0, 800, 20):
            v = self.read(t)
        eid = self.ac.entity_id
        self.p.update(ac_enabled=True, ac_start=True, ac_set=True, ac_stop=True,
                      ac_bound=eid, ac_prev=signature(self.ac))
        call = AsyncMock()
        hass = NS(states={eid: self.ac}, services=NS(async_call=call), data={})
        hub = NS(hass=hass, p=self.p, values=v, entry=NS(options={"split": eid}))
        control = Split(hub)
        control.ready = True
        now = datetime(2026, 12, 28, 10)
        self.assertIn("Fuori fascia", await control.step(now.replace(hour=22)))
        call.assert_not_awaited()
        await control.step(now)
        call.assert_awaited_once_with("climate", "set_temperature",
                                      {"entity_id": eid, "temperature": 21}, blocking=True)
        self.ac.state = "off"
        self.p.update(ac_pending=None, ac_prev=signature(self.ac), ac_last=0)
        hub.values = self.read(800, 16, 25)
        self.assertIn("sospesa", await control.step(now))
        hub.values = self.read(820, 19, 20)
        await control.step(now)
        self.assertEqual(call.await_args.args[2]["hvac_mode"], "heat")


if __name__ == "__main__":
    unittest.main()
