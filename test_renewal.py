import sys
sys.path.insert(0,"custom_components/vmc_smart")
from renewal import Renewal
r=Renewal()
def sample(t,q=590):
    return r.sample(t,33,q,590)
assert sample(0,118)["one"]==1007
r.start(0)
assert sample(0)["to99"]==928
for t in range(20,941,20):
    a=sample(t)
    assert r.active == (t<928)
assert a["percent"]>=99
r.start(950)
sample(950,118)
sample(970)
sample(990)
assert abs(r.dose-708*20/3600/33)<1e-8
r.stop()
assert not r.active and sample(1000)["status"]=="Annullato"
r.start(1100)
sample(1100,None)
assert not r.active
r.start(0)
sample(0)
sample(70)
assert not r.active
r.start(0)
for t in range(0,3601,20):
    sample(t,0)
assert not r.active and not r.dose
