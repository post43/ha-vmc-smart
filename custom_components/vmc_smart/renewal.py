"""Indicative air dilution for the paired unit. No physical airflow sensor."""
from math import ceil, expm1, log

GOAL = log(100)
LIMIT = 3600


class Renewal:
    def __init__(self):
        self.active = False
        self.dose = 0
        self.status = "Pronto"
        self.last = None

    def start(self, now):
        if not self.active:
            self.active = True
            self.status = "In corso"
            self.dose = 0
            self.started = now
            self.last = None

    def stop(self, reason="Annullato"):
        if self.active:
            self.active = False
            self.status = reason

    def sample(self, now, volume, supply, extract):
        rate = None
        if volume > 0 and supply is not None and extract is not None:
            rate = max(0, min(supply, extract)) / volume
        if self.active:
            if self.last is not None:
                stamp, previous = self.last
                dt = now - stamp
                if dt < 0 or dt > 60:
                    self.stop("Interrotto · dati discontinui")
                elif previous and rate is not None:
                    self.dose += previous * dt / 3600
            self.last = now, rate
            if rate is None:
                self.stop("Interrotto · dati assenti")
            elif self.dose >= GOAL:
                self.stop("99% stimato raggiunto")
            elif now - self.started >= LIMIT:
                self.stop("Interrotto · limite di 60 min")
        dose = self.dose if self.active else 0
        def remaining(goal):
            if dose >= goal:
                return 0
            return ceil((goal-dose)*3600/rate) if rate else None
        return dict(status=self.status, percent=int(-1000*expm1(-self.dose))/10,
                    one=remaining(1+dose), to95=remaining(log(20)), to99=remaining(GOAL),
                    rate=round(rate, 2) if rate is not None else None)
