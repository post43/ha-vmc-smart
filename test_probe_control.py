"""Regression cases for extreme probe disagreements in both seasons."""
import asyncio
from datetime import datetime
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from test_profile_hub import vmc
from vmc_smart.split import init, signature, Split
from vmc_smart.probes import Probes

async def run(mode,duct,ac,summer=False,allow=False,minutes=14,pause=False,stop=True):
    eid="climate.test"
    state=NS(state=mode,entity_id=eid,attributes=dict(hvac_modes=["off","heat","cool"],current_temperature=ac,temperature=22))
    p={}
    init(p)
    assert not p["ac_duct_fallback"]
    p.update(mode="ACH",ac_enabled=True,ac_bound=eid,ac_thermostat=True,ac_start=True,
             ac_stop=stop,ac_set=True,ac_profile="Continua 24h",ac_duct_fallback=allow,
             ac_prev=signature(state),ac_until=10**11 if pause else 0)
    v=dict(status="Conferma software",level0=3,level1=3,t1=12,season_now="Estate" if summer else "Inverno")
    probes=Probes()
    now=datetime.now()
    for i in range(minutes+1):
        v["t0"]=duct
        probes.sample(p,v,now.timestamp()-(minutes-i)*60,state)
    assert v["conflict"]
    assert v["duct_fallback"]==(allow and minutes>=13)
    if v["duct_fallback"]:
        assert v["t0"]==duct and v["weight"]==100
    send=AsyncMock()
    h=NS(entry=NS(options={"split":eid}),p=p,values=v,smart=NS(occupied=False),
         hass=NS(data={},states={eid:state},services=NS(async_call=send)))
    split=Split(h)
    split.ready=True
    await split.step(now)
    return send.await_args.args[2] if send.await_count else {}

async def cases():
    assert (await run("heat",22,30))["hvac_mode"]=="off"
    assert (await run("cool",24,16,True))["hvac_mode"]=="off"
    assert not await run("heat",18,27)
    assert not await run("heat",22,30,stop=False)
    assert not await run("off",18,27)
    assert not await run("off",18,27,allow=True,minutes=12)
    assert (await run("off",18,27,allow=True))["hvac_mode"]=="heat"
    assert (await run("off",29,19,True,True))["hvac_mode"]=="cool"
    assert not await run("off",18,27,allow=True,pause=True)
    assert (await run("heat",22,14,allow=True))["hvac_mode"]=="off"

if __name__=="__main__":
    asyncio.run(cases())
