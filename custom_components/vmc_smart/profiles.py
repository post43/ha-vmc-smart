"""Per-unit profile validation, scheduling and temporary program overlays."""
import re
from time import time

MODES = ("Automatica", "ACH", "Base", "Manuale", "Intermittente", "Ricambio")
LIMITS = dict(low=(1,10), high=(1,10), day=(1,10), ach=(0.1,50),
              rh=(30,85), heat=(16,30), cool=(16,30), duration=(0,1440),
              run=(1,720), pause=(1,720), priority=(1,99))
FIELDS = ("mode","low","high","day","manual","ach","rh","ac_heat","ac_cool",
          "ac_low","ac_high","ac_profile")


def defaults():
    def item(key,name,icon,mode="ACH",climate="Comfort",**kw):
        return dict(id=key,name=name,icon=icon,color="#36bbaa",mode=mode,
                    climate=climate,low=1,high=10,day=3,ach=2.7,rh=55,
                    heat=21,cool=26,duration=0,run=10,pause=20,priority=10,
                    slots=[],entity="",op="=",value="on",next="") | kw
    return [
        item("closed","Ambulatorio chiuso","🌙","Automatica","Ridotta",day=1,heat=17,cool=29),
        item("early","Preapertura","🌅",duration=30,next="open"),
        item("open","Ambulatorio aperto","🏥"),
        item("visit","Visita in corso","🩺",priority=30),
        item("air","Tra pazienti","🌬️","Ricambio","Eredita",priority=40),
        item("eco","Risparmio energetico","🌿","Automatica","Ridotta",heat=19,cool=28,high=4),
        item("away","Chiusura prolungata","📅","Intermittente","Ridotta",heat=16,cool=30),
    ]


def require(ok, message="Profilo non valido"):
    if not ok:
        raise ValueError(message)


def validate(items):
    require(type(items) is list and len(items)<=32)
    ids=set()
    for x in items:
        require(type(x) is dict and x.keys()==defaults()[0].keys())
        for field in ("name","icon","color","id","next","entity","value","op","climate","mode"):
            require(type(x[field]) is str and len(x[field]) <= (128 if field=="entity" else 48))
        require(x["name"].strip() and x["icon"].strip() and len(x["icon"])<=12)
        require(re.fullmatch("[a-z0-9_]{1,32}",x["id"]) and x["id"] not in ids)
        ids.add(x["id"])
        require(re.fullmatch("#[0-9a-fA-F]{6}",x["color"]))
        require(x["mode"] in MODES and x["climate"] in ("Eredita","Comfort","Ridotta","Pausa"))
        for k,(lo,hi) in LIMITS.items():
            n=x[k]
            require(type(n) in (int,float) and lo<=n<=hi and (k=="ach" or int(n)==n),k+" fuori intervallo")
        require(x["mode"]!="Automatica" or x["low"]<=x["day"]<=x["high"],"Controlla minimo, livello e massimo")
        require(x["heat"]<x["cool"],"Inverno deve essere inferiore a estate")
        require(not x["entity"] or re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+",x["entity"]),"Entità non valida")
        require(x["op"] in ("=",">","<") and x["value"].strip())
        if x["op"]!="=":
            float(x["value"])
        require(type(x["slots"]) is list and len(x["slots"])<=14)
        for slot in x["slots"]:
            require(type(slot) is dict and set(slot)=={"days","start","end"})
            require(type(slot["days"]) is list and 1<=len(slot["days"])<=7 and
                    all(type(i) is int and 0<=i<=6 for i in slot["days"]),"Seleziona almeno un giorno")
            for k in ("start","end"):
                require(type(slot[k]) is str and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",slot[k]))
    links={x["id"]:x["next"] for x in items}
    for key in ids:
        seen=set()
        while key:
            require(key in ids and key not in seen,"Sequenza circolare o profilo successivo mancante")
            seen.add(key)
            key=links[key]
    return items


def matches(x,now,read):
    t=now.strftime("%H:%M")
    d=now.weekday()
    def inside(slot):
        a,b,days=slot["start"],slot["end"],slot["days"]
        if a==b:
            return d in days
        if a<b:
            return d in days and a<=t<b
        return (d in days and t>=a) or ((d-1)%7 in days and t<b)
    if x["slots"] and not any(map(inside,x["slots"])):
        return False
    if not x["entity"]:
        return bool(x["slots"])
    state=read(x["entity"])
    if state in (None,"unavailable","unknown"):
        return None
    if x["op"]=="=":
        return state==x["value"]
    try:
        return float(state)>float(x["value"]) if x["op"]==">" else float(state)<float(x["value"])
    except ValueError:
        return None


class Profiles:
    def __init__(self,p,renewal):
        self.p=p
        self.air=renewal
        self.cfg=p.setdefault("profiles",dict(items=defaults(),enabled=False,rev=0))
        self.cfg.pop("missing",None)
        if self.cfg.get("air"):
            self.cfg.setdefault("skip",[]).append(self.cfg["active"])
            self.clear()
            self.cfg["manual"]=""
        self.cfg.setdefault("manual","")

    def clear(self):
        c=self.cfg
        if c.pop("air",False):
            self.air.stop()
        self.p.update(c.pop("base",{}))
        self.p.pop("profile_climate",None)
        self.p.pop("profile_day",None)
        c.pop("resume",None)
        c.update(active="",until=0,started=0)

    def disable(self):
        self.clear()
        self.cfg.update(enabled=False,manual="",skip=[])

    def command(self,action,key,items,rev):
        c=self.cfg
        require(rev==c["rev"],"Configurazione cambiata, riapri la scheda")
        if action=="save":
            validate(items)
            self.disable()
            c["items"]=items
        elif action=="disable":
            self.disable()
        else:
            require(action in ("auto","select"))
            require(self.p["mode"] not in ("Monitor","Spenta"),"Seleziona prima un programma attivo")
            require(action=="auto" or any(x["id"]==key for x in c["items"]))
            if action=="select" and next(x for x in c["items"] if x["id"]==key)["mode"]=="Ricambio":
                require(not self.air.active and self.p.get("boost",0)<=time(),
                        "Attendi la fine del Boost o del ricambio in corso")
            resume=c.get("manual") if action=="select" and key!=c.get("manual") else ""
            self.clear()
            c["resume"]=resume
            c.update(enabled=True,manual=key if action=="select" else "",skip=[])
        c["rev"]+=1

    def update(self,now,read):
        c,p=self.cfg,self.p
        if not c["enabled"]:
            return
        stamp=now.timestamp()
        by={x["id"]:x for x in c["items"]}
        matched={k:matches(x,now,read) for k,x in by.items()}
        c["missing"]=[k for k,v in matched.items() if v is None]
        skip=c["skip"]=[k for k in c.get("skip",[]) if matched.get(k) is not False]
        current=c.get("active")
        old=by.get(current)
        if old:
            air=c.get("air")
            expired=c["until"] and stamp>=c["until"]
            ended=not c["manual"] and matched[current] is not True
            if (air and not self.air.active) or (not air and (expired or ended)):
                success=self.air.status=="99% stimato raggiunto" if air else expired or matched[current] is False
                if matched[current] is True:
                    skip.append(current)
                resume=c.get("resume","") if air else ""
                self.clear()
                c["manual"]=(old["next"] if success else "") or resume
            elif air:
                return
        eligible=[x for k,x in by.items() if matched[k] and k not in skip]
        chosen=by.get(c["manual"]) or max(eligible,key=lambda x:x["priority"],default=None)
        if not chosen:
            self.clear()
            return
        if chosen["id"]==c.get("active"):
            return
        x=chosen
        if x["mode"]=="Ricambio" and (p["boost"]>stamp or self.air.active):
            return
        resume=c.get("resume","")
        self.clear()
        if x["mode"]=="Ricambio":
            c["resume"]=resume
        c.update(active=x["id"],base={k:p[k] for k in FIELDS},started=stamp,
                 until=stamp+x["duration"]*60 if x["duration"] and x["mode"]!="Ricambio" else 0)
        if x["mode"]=="Ricambio":
            c["air"]=True
            self.air.start(stamp)
        else:
            p["profile_day"]=True
            p.update({k:x[k] for k in ("low","day","high","rh","ach")})
            p.update(mode="Automatica" if x["mode"]=="Intermittente" else x["mode"],manual=x["day"])
        p["profile_climate"]=x["climate"]
        if x["climate"] in ("Comfort","Ridotta"):
            p.update(ac_heat=x["heat"],ac_cool=x["cool"],ac_low=x["heat"],ac_high=x["cool"])

    def target(self,stamp,target,co2=False):
        c=self.cfg
        if not c.get("active") or self.p["boost"]>stamp:
            return target
        x=next(x for x in c["items"] if x["id"]==c["active"])
        if x["mode"]=="Intermittente":
            if co2:
                return target
            minute=max(0,stamp-c["started"])/60 % (x["run"]+x["pause"])
            if minute>=x["run"]:
                return (0,0)
            return (int(x["day"]),)*2
        return target
