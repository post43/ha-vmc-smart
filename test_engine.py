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
