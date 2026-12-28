from datetime import datetime
import sys
sys.path.insert(0,"custom_components/vmc_smart")
from engine import NUM, plan, ach_limits, paired_rate, validate_ach

p={key:spec[4] for key,spec in NUM.items()}
p.update(volume=33,flow=590,mode="ACH",ach=2.7,boost=0)
now=datetime.now()
assert ach_limits(p)==(590/33,17.8)
assert plan(p,now,False)==(2,2)
assert paired_rate(33,118,118)==3.58
assert paired_rate(33,100,118)==3.03
assert paired_rate(33,0,118)==0 and paired_rate(33,None,118) is None
for i in range(1,179):
    p["ach"]=i/10
    e,s=plan(p,now,False)
    assert e==s and 59*(e-1)<p["ach"]*33<=59*e+1e-8
def invalid(goal):
    try: validate_ach(p,goal)
    except ValueError: return
    raise AssertionError(goal)
invalid(17.9)
p.update(q0_10=550)
assert ach_limits(p)[1]==16.6
invalid(16.7)
p.update(q1_2=87,ach=2.7)
assert plan(p,now,False)==(2,3)
p.update(q1_2=35)
invalid(2.7)
assert ach_limits(p,True)[1]==16.6
p.update(volume=0)
invalid(1)
print("OK ACH")
