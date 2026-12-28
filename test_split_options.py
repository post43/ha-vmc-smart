"""Run directly with Python, without a running Home Assistant."""
import sys, asyncio, importlib, types
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

root=next((Path(__file__).parent/"custom_components").glob("*_smart"))
sys.path.insert(0,str(root))
import split_options as opts

async def run():
    vmc=root.name=="vmc_smart"
    if not vmc:
        opts.__package__="mock"
        sys.modules["mock.engine"]=NS(PROFILES=["Comfort","Eco"])
    calls=[]
    eid="climate.z"
    def entity(key):
        return NS(entity_id=key,platform="tcl",config_entry_id="z",device_id="same",
                  translation_key=None,original_name=None,entity_category=None)
    aux=["switch.health","switch.reset","select.vertical_direction"]
    registry=NS(async_get=lambda k:entity(k))
    er=NS(async_get=lambda h:registry,async_entries_for_device=lambda r,k:list(map(entity,aux)))
    sys.modules["homeassistant.helpers"]=NS(entity_registry=er)
    sys.modules["voluptuous"]=NS(Schema=dict,Required=str,Optional=str)
    sys.modules["homeassistant.exceptions"]=NS(HomeAssistantError=ValueError)
    sys.modules["homeassistant.helpers.service"]=NS(async_register_admin_service=lambda *a:calls.append(a[3]))
    attrs=dict(fan_modes=["auto","low"],fan_mode="auto",swing_modes=["on","off"],swing_horizontal_modes=["left","right"])
    states={eid:NS(state="off",attributes=attrs),**{k:NS(state="off",attributes={"options":["a","b"]}) for k in aux}}
    class Unit: pass
    u=Unit()
    u.entry=NS(entry_id="1",runtime_data=u,options={"split":eid})
    u.d={"split":eid}
    u.mode="Comfort"
    u.model=NS(data={})
    u.p={}
    u.profiles=NS(cfg=dict(items=[dict(id="eco",name="Eco")]))
    u.lock=asyncio.Lock()
    u.entities=u.listeners=[]
    u.single=u.closed=False
    u.store=NS(async_save=AsyncMock())
    send=AsyncMock()
    u.hass=NS(states=states,services=NS(async_call=send),config_entries=NS(async_get_entry=lambda _:u.entry),
              data={root.name:dict(lock=u.lock,zones=[u])})
    opts.register(u.hass,root.name,Unit)
    save=calls[0]
    key="*" if vmc else "Comfort"
    data=dict(entry_id="1",revision=0,profile=key,split=eid)
    for invalid in [{"switch.other":"on"},{"switch.reset":"on"},{"fan_mode":"turbo"},{"hvac_mode":"heat"}]:
        try:await save(NS(data=dict(data,options=invalid)))
        except ValueError:pass
        else:raise AssertionError(invalid)
    values={"fan_mode":"auto","swing_horizontal_mode":"right","switch.health":"on","select.vertical_direction":"a"}
    await save(NS(data=dict(data,options=values)))
    send.assert_not_awaited()
    cfg=(u.p if vmc else u.model.data)["split_options"]
    assert cfg["values"][key]==values
    try:await save(NS(data=dict(data,options={})))
    except ValueError:pass
    else:raise AssertionError("revision")
    async def tick(enabled=True):
        await opts.apply(u,eid,"heat","eco" if vmc else key,cfg,lambda:enabled)
    await tick()
    states[eid].state="heat"
    await tick(False)
    send.assert_not_awaited()
    for _ in range(6):await tick()
    assert [c.args[1] for c in send.await_args_list]==["set_swing_horizontal_mode","turn_on","select_option"]
    attrs["fan_mode"]="low"
    await tick()
    assert send.await_count==3
    opts.reset_cycle(u)
    await tick()
    assert send.await_count==4 and send.await_args.args[1]=="set_fan_mode"
    if vmc:
        await save(NS(data=dict(data,profile="eco",revision=1,options={})))
        assert u.p["split_options"]["values"]["eco"]=={}
    print("OK",root.name)
if __name__=="__main__":asyncio.run(run())
