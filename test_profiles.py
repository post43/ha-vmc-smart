from datetime import datetime, timedelta
from copy import deepcopy
import sys
sys.path.insert(0,"custom_components/vmc_smart")
from profiles import Profiles, validate, defaults, FIELDS, matches
from engine import NUM, plan, split_period
from renewal import Renewal

now=datetime(2026,12,28,10)
p={k:v[4] for k,v in NUM.items()}
p.update(mode="ACH",ac_heat=22,ac_cool=27,ac_low=18,ac_high=29,ac_profile="Sincronizzata",boost=0,volume=33,flow=590,ach=2.7,start="08:00",end="18:00")
base={k:p[k] for k in FIELDS}
air=Renewal()
m=Profiles(p,air)
c=m.cfg
def cmd(action,key="",items=None):
    m.command(action,key,items,c["rev"])
def tick(seconds=0,state="off"):
    m.update(now+timedelta(seconds=seconds),lambda _:state)
def check():
    assert all(p[k]==v for k,v in base.items())
tick()
assert not c["enabled"]
check()
items=defaults()
validate(items)
closed,early,opened,visit,rapid,eco,away=items
opened["slots"]=[dict(start="08:00",end="18:00",days=[0])]
closed["slots"]=[dict(start="18:00",end="08:00",days=[6])]
assert matches(closed,now.replace(hour=7),None)
visit.update(entity="binary_sensor.visit",next="air")
cmd("save",items=items)
cmd("auto")
tick()
assert c["active"]=="open" and p["ac_heat"]==21
tick(20,"on")
assert c["active"]=="visit"
tick(40,"unavailable")
assert c["active"]=="open" and not air.active
tick(60,"on")
tick(80,"off")
assert air.active and c["active"]=="air"
for i in range(80,1021,20):
    air.sample(now.timestamp()+i,33,590,590)
    tick(i)
assert c["active"]=="open" and not air.active
cmd("select","eco")
tick()
assert split_period(p,now,False)=="Ridotta"
cmd("select","air")
tick()
assert air.active
air.stop()
tick(20)
assert c["active"]=="eco"
cmd("disable")
check()
assert plan(p,now,False)==(2,2)
cmd("select","away")
tick()
assert m.target(now.timestamp()+600,(2,2))==(0,0)
cmd("select","early")
tick()
tick(1800)
assert c["active"]=="open"
cmd("disable")
check()
for key,value in [("next","closed"),("heat",30),("mode","bad"),("rh",90)]:
    bad=deepcopy(items)
    bad[0][key]=value
    try: validate(bad)
    except ValueError: pass
    else: raise AssertionError(key)
visit.update(entity="sensor.co2",op=">",value="900")
assert matches(visit,now,lambda _:"950")
assert not matches(visit,now,lambda _:"750")
print("OK profiles")
