import runpy
from datetime import datetime
from pathlib import Path

e = runpy.run_path(str(Path(__file__).parent / "custom_components/vmc_smart/engine.py"))
p = {k: v[4] for k, v in e["NUM"].items()}
p.update(mode="Monitor", boost=0, start="22:00:00", end="06:00:00")


def plan(hour=1, demand=False):
    return e["plan"](p, datetime(2026, 1, 1, hour), demand)


assert plan() is None
p.update(mode="Automatica")
assert plan() == (3, 3) and plan(6) == (1, 1) and plan(7, True) == (10, 10)
p.update(mode="ACH", volume=40, flow=400)
for i in range(1, 101):
    p["ach"] = i / 10
    assert plan() == ((i + 9) // 10,) * 2
p.update(ach=5, q1_5=190)
assert plan() == (5, 6)
p.update(ach=11)
try:
    plan()
except ValueError:
    pass
else:
    raise AssertionError
p.update(boost=2e9)
assert plan() == (10, 10)
p.update(mode="Spenta")
assert plan() == (0, 0)
assert e["climate"](20, 0) == (None, None)
assert abs(e["climate"](20, 50)[0] - 8.64) < 0.05

# Single extract schedule, thresholds and pause
one = {k: v[4] for k, v in e["EX_NUM"].items()}
at = datetime(2026, 1, 1, 2)
one.update(
    mode="ACH", volume=40, flow=400, ach=4.2, start="22:00:00", end="06:00:00", boost=0
)
assert e["extract_plan"](one, at) == (5,)
one.update(mode="Automatica", weekday2=False)
assert e["extract_plan"](one, at) == (1,)
assert e["demand_step"](one, {"t0": 26, "h0": 61}, 0) == 4
one.update(mode="Intermittente", cycle_start=at.timestamp() - 720)
assert e["extract_plan"](one, at) == (0,)

# Daily, overnight and disabled-day split schedules.
period = e["split_period"]
sync, continuous, reduced = e["SPLIT_PROFILES"]
zone = {"start": "08:00:00", "end": "18:00:00", "ac_profile": sync, "ac_lead": 30}
assert period(zone, datetime(2026, 12, 21, 7, 29), False) == "Fuori fascia"
assert period(zone, datetime(2026, 12, 21, 7, 30), False) == "Anticipo"
assert period(zone, datetime(2026, 12, 21, 8), False) == "In fascia"
zone.update(ac_profile=reduced, weekday0=False)
assert period(zone, datetime(2026, 12, 21, 7, 30), False) == "Ridotta"
assert period(zone, datetime(2026, 12, 21, 10), True) == "Presenza"
zone.update(start="00:15:00", weekday0=True)
assert period(zone, datetime(2026, 12, 20, 23, 45), False) == "Anticipo"
zone.update(start="22:00:00", end="06:00:00")
assert period(zone, datetime(2026, 12, 21, 3), False) == "In fascia"
zone.update(ac_profile=continuous, weekday0=False)
assert period(zone, datetime(2026, 12, 21, 16), False) == "Continua 24h"
