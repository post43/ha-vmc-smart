"""Named calibration snapshots for a single dual-flow installation."""
from copy import deepcopy
from uuid import uuid4

from .engine import NUM, ach_limits, validate_ach

KEYS = ["flow","volume"] + [f"q{j}_{i}" for j in (0,1) for i in range(1,11)]
GEOMETRY = {f"duct{k}{j}": bounds for j in (0,1) for k,bounds in
            (("d",(10,2000)),("l",(0,500)),("elbows",(0,100)),("k",(0,1000)))}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def snapshot(p):
    return {k:p[k] for k in KEYS}


def init(p):
    if "calibrations" in p:
        return
    original = dict(id="original",name="Configurazione iniziale",values=snapshot(p),duct={})
    nominal = dict(id="fa150",name="FA150 · nominale",duct=dict(
        ductd0=118.6,ductd1=118.6,ductl0=4.5,ductl1=4.5,ductelbows0=2,ductelbows1=2,ductHEPA=True),
        values=dict.fromkeys(KEYS,0))
    nominal["values"].update(flow=689,volume=p["volume"])
    p["calibrations"]=dict(rev=0,active="original",items=[original,nominal])


def validate(item):
    check(isinstance(item,dict) and set(item)=={"name","values","duct"},"Dati incompleti")
    name=item["name"]
    check(isinstance(name,str) and 0<len(name.strip())<=60,"Nome non valido")
    v=item["values"]
    check(isinstance(v,dict) and set(v)==set(KEYS),"Servono volume, portata e 20 punti")
    for k,n in v.items():
        _,lo,hi,step,*_=NUM[k]
        check(type(n) in (float,int) and lo<=n<=hi and abs(n/step-round(n/step))<1e-6,
              f"Valore o passo non valido per {k}")
    duct=item["duct"]
    check(isinstance(duct,dict),"Geometria non valida")
    for k,n in duct.items():
        if k=="ductHEPA":
            check(type(n) is bool,"Filtro non valido")
        else:
            check(k in GEOMETRY and type(n) in (float,int) and GEOMETRY[k][0]<=n<=GEOMETRY[k][1],
                  "Geometria non valida")
    ach_limits(v)


def change(p,data,air,now):
    cfg=p["calibrations"]
    check(data["revision"]==cfg["rev"],"Tarature cambiate. Ricarica il profilo.")
    key=data.get("profile","")
    item=next((x for x in cfg["items"] if x["id"]==key),None)
    action=data["action"]
    if action=="save":
        new=deepcopy(data["item"])
        validate(new)
        check(len(cfg["items"])<24,"Limite di 24 tarature")
        new["name"]=new["name"].strip()
        check(not any(x["name"].casefold()==new["name"].casefold() for x in cfg["items"]),
              "Scegli un nome diverso")
        cfg["items"].append(dict(new,id=uuid4().hex))
    elif action=="delete":
        check(item and key not in ("original","fa150",cfg["active"]),"Taratura protetta")
        cfg["items"].remove(item)
    else:
        check(action=="apply" and item,"Seleziona una taratura")
        check(not air.active and p["boost"]<=now,"Attendi la fine del ricambio o Boost")
        values=item["values"]
        ach_limits(values)
        profiles=p["profiles"]
        if p["mode"]=="ACH":
            validate_ach(values,p["ach"])
        base=profiles.get("base",{})
        if base.get("mode")=="ACH":
            validate_ach(values,base["ach"])
        if profiles["enabled"]:
            for x in profiles["items"]:
                if x["mode"]=="ACH" and (x["slots"] or x["entity"] or
                    any(y["next"]==x["id"] for y in profiles["items"])):
                    validate_ach(values,x["ach"])
        old=snapshot(p)
        if not any(x["values"]==old for x in cfg["items"]):
            check(len(cfg["items"])<24,"Libera uno spazio per salvare la taratura corrente")
            cfg["items"].append(dict(id=uuid4().hex,name=f"Precedente · {cfg['rev']}",values=old,duct={}))
        p.update(values)
        cfg["active"]=key
    cfg["rev"]+=1
