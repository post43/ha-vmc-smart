"""Simulated Home Assistant with the real dual-flow coordinator."""
import asyncio, json, sys
from datetime import datetime
from types import SimpleNamespace as NS, ModuleType
from unittest.mock import AsyncMock, MagicMock

def stub(name,**attrs):
    m=sys.modules[name]=ModuleType(name)
    vars(m).update(attrs)

stub("voluptuous",Required=str,Optional=str,Schema=dict,In=list)
stub("homeassistant")
stub("homeassistant.helpers")
stub("homeassistant.core",callback=lambda f:f)
stub("homeassistant.helpers.event",async_track_state_change_event=None,async_track_time_interval=None)
stub("homeassistant.helpers.storage",Store=lambda *args:MagicMock())
register=MagicMock()
stub("homeassistant.helpers.service",async_register_admin_service=register)
stub("homeassistant.util",dt=datetime)
stub("homeassistant.exceptions",HomeAssistantError=ValueError)
sys.path.insert(0,"custom_components")
import vmc_smart as vmc

async def run():
    hass=NS(states={},services=NS(async_call=AsyncMock()),data={})
    entry=NS(entry_id="test",options={},data={"volume":33,"flow":590,"ach":2.7})
    hass.config_entries=NS(async_get_entry=lambda _:entry)
    await vmc.async_setup(hass,{})
    service=register.call_args.args[3]
    async def boot(saved):
        h=entry.runtime_data=vmc.Hub(hass,entry)
        h.store.async_load=AsyncMock(return_value=saved)
        h.store.async_save=AsyncMock()
        h.read=lambda k:{"fan":"on","preset":"ON","speed":"2","t":"20","h":"50"}[k[:-1]]
        h.control=AsyncMock(return_value="Conferma software")
        h.smart.finish=AsyncMock()
        await h.load()
        return h
    h=await boot({"mode":"ACH"})
    assert h.target==(2,2) and not h.profiles.cfg["enabled"]
    async def select(key):
        await service(NS(data=dict(entry_id="test",revision=h.profiles.cfg["rev"],action="select",profile=key)))
    await select("eco")
    try: await h.change("ach",17.9)
    except ValueError: pass
    else: raise AssertionError("ACH fuori scala")
    assert h.profiles.cfg["active"]=="eco"
    assert h.p["mode"]=="Automatica" and not h.p["ac_enabled"]
    h=await boot(json.loads(json.dumps(h.p)))
    assert h.profiles.cfg["active"]=="eco"
    await select("air")
    assert h.target==(10,10)
    await h.change("renewal",False)
    assert h.profiles.cfg["active"]=="eco"
    await h.change("mode","Manuale")
    assert not h.profiles.cfg["enabled"] and h.p["mode"]=="Manuale"
    await h.change("mode","Monitor")
    try: await select("open")
    except ValueError: pass
    else: raise AssertionError("Monitor")
    service_cal=register.call_args_list[0].args[3]
    async def cal(action,**extra):
        await service_cal(NS(data=dict(entry_id="test",action=action,
            revision=h.p["calibrations"]["rev"],**extra)))
    assert h.p["flow"]==590
    await cal("apply",profile="fa150")
    assert h.p["flow"]==689 and h.p["volume"]==33
    assert vmc.calibrations.ach_limits(h.p)[1]==20.8
    cfg=h.p["calibrations"]
    values=vmc.calibrations.snapshot(h.p)
    values["q1_10"]=650
    item=dict(name="Filtro nuovo",values=values,duct={"ductd1":118.6})
    item.update(model=dict(pressure=300,bend=0.25,filterPa=50,filterQ=100),
                sources={"q1_10":"meter"})
    broken=dict(item,sources={"q1_10":"sim"})
    try: await cal("save",item=broken)
    except ValueError: pass
    else: raise AssertionError("Manca geometria")
    before=h.control.await_count
    await cal("save",item=item)
    assert h.control.await_count==before and h.p["q1_10"]==0
    key=h.p["calibrations"]["items"][-1]["id"]
    await cal("apply",profile=key)
    h=await boot(json.loads(json.dumps(h.p)))
    assert h.p["calibrations"]["items"][-1]["sources"]["q1_10"]=="meter"
    assert h.p["q1_10"]==650 and h.p["calibrations"]["active"]==key
    try: await cal("delete",profile=key)
    except ValueError: pass
    else: raise AssertionError("Delete active")
    await cal("apply",profile="original")
    assert h.p["flow"]==590 and h.p["q1_10"]==0
    await cal("delete",profile=key)
    modelled=json.loads(json.dumps(broken))
    modelled["duct"].update(ductd0=118.6,ductl0=4.5,ductl1=4.5,ductk0=1,ductk1=1,
                            ductelbows0=2,ductelbows1=2,ductHEPA=True)
    await cal("save",item=modelled)
    assert h.p["calibrations"]["items"][-1]["sources"]["q1_10"]=="sim"
    assert h.p["flow"]==590
    await h.change("flow",600)
    await cal("apply",profile="fa150")
    assert h.p["calibrations"]["items"][-1]["values"]["flow"]==600
    hass.services.async_call.assert_not_called()
    print("OK hub")
asyncio.run(run())
