"""Pure functions. Fan indices 0 and 1 denote extract and supply."""

from math import exp, floor, isfinite, log

NUM = {
    "volume": ("Volume", 1, 5000, 0.1, 50, "m³"),
    "flow": ("Portata nominale", 1, 5000, 1, 300, "m³/h"),
    "ach": ("Obiettivo ACH", 0.1, 50, 0.1, 3, "1/h"),
    "low": ("Minimo automatico", 1, 10, 1, 1, None),
    "day": ("Livello in fascia", 1, 10, 1, 3, None),
    "high": ("Massimo automatico", 1, 10, 1, 10, None),
    "manual": ("Livello manuale", 1, 10, 1, 1, None),
    "trim": ("Correzione immissione", -9, 9, 1, 0, None),
    "rh": ("Umidità obiettivo", 30, 85, 1, 55, "%"),
    "temp": ("Soglia estiva", 16, 35, 0.5, 25, "°C"),
}
for j, label in enumerate(["Estrazione", "Immissione"]):
    for i in range(1, 11):
        NUM[f"q{j}_{i}"] = (f"{label} taratura {i}", 0, 5000, 0.1, 0, "m³/h")
MODES = ["Monitor", "Manuale", "Automatica", "Base", "ACH", "Spenta"]
EXTRACT_MODES = [
    "Monitor",
    "Manuale",
    "Automatica",
    "Umidità",
    "Temperatura",
    "Orario",
    "Base",
    "ACH",
    "Intermittente",
    "Spenta",
]
DAYS = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"]
EX_NUM = {
    k: v for k, v in NUM.items() if k not in ("trim",) and not k.startswith("q1_")
}
EX_NUM.update(
    volume=("Volume", 0, 5000, 0.1, 0, "m³"),
    flow=("Portata nominale", 0, 5000, 1, 0, "m³/h"),
    run=("Minuti accesa", 1, 720, 1, 10, "min"),
    pause=("Minuti pausa", 1, 720, 1, 20, "min"),
)

SEASONS = ["Calendario", "Estate", "Inverno"]


def number(x):
    try:
        f = float(x)
        if isfinite(f):
            return f
    except (ValueError, TypeError):
        pass
    return None


def climate(t, h):
    if t is None or h is None or not (-50 < t < 60 and 0 < h <= 100):
        return None, None
    g = log(h / 100) + 17.62 * t / (243.12 + t)
    return round(216.7 * 6.112 * exp(g) / (273.15 + t), 2), round(
        243.12 * g / (17.62 - g), 2
    )


def curve(p, j):
    return [0] + [p[f"q{j}_{i}"] or p["flow"] * i / 10 for i in range(1, 11)]


def ach_limits(p, single=False):
    """Report configured bounds, never infer measured airflow from a speed."""
    if not p["volume"] or not p["flow"]:
        raise ValueError("Impostare volume e portata")
    curves = [curve(p, j) for j in range(1 if single else 2)]
    for j, points in enumerate(curves):
        if points != sorted(points):
            branch = "immissione" if j else "estrazione"
            raise ValueError(f"Curva non crescente · {branch}")
    capacity = min(q[-1] for q in curves) / p["volume"]
    limit = min(50, floor(capacity * 10 + 1e-9) / 10)
    if limit < 0.1:
        raise ValueError("Portata insufficiente per 0,1 ACH")
    return capacity, limit


def validate_ach(p, goal, single=False):
    _, limit = ach_limits(p, single)
    if not 0.1 <= goal <= limit:
        raise ValueError(f"Obiettivo ACH fuori scala · massimo impostabile {limit:g}")


def paired_rate(volume, extract, supply):
    if not volume or supply is None or extract is None:
        return None
    return round(min(extract, supply) / volume, 2)


def plan(p, now, demand):
    mode = p["mode"]
    if mode == "Monitor":
        return None
    if mode == "Spenta":
        return (0, 0)
    if p["boost"] > now.timestamp():
        return (10, 10)
    if mode == "ACH":
        validate_ach(p, p["ach"])
        levels = []
        for j in (0, 1):
            q = curve(p, j)
            level = next(
                (i for i in range(1, 11) if q[i] + 1e-8 >= p["volume"] * p["ach"]), None
            )
            if level is None:
                raise ValueError("Obiettivo ACH fuori scala")
            levels.append(level)
        return tuple(levels)
    n = p["manual"]
    if mode in ("Base", "Automatica"):
        active = weekly(p, now)
        n = p["low"]
        if mode == "Automatica":
            if p["high"] < n:
                raise ValueError("Massimo inferiore al minimo")
            if active:
                n = max(n, p["day"])
            n = p["high"] if demand else min(n, p["high"])
    return int(n), int(max(1, min(10, n + p["trim"])))


def demand_step(p, values, prior):
    mode = p["mode"]
    if mode not in ("Automatica", "Umidità", "Temperatura"):
        return 0
    intensity = 0
    for kind, key, goal, width in (
        ("Umidità", "h0", "rh", 3),
        ("Temperatura", "t0", "temp", 1),
    ):
        if mode not in ("Automatica", kind):
            continue
        val = values.get(key)
        if val is None or not ((0 < val <= 100) if key == "h0" else (-50 < val < 60)):
            continue
        diff = val - p[goal]
        if diff >= width:
            intensity = max(intensity, min(10, 2 * int(diff / width)))
        elif diff > 0 and prior:
            intensity = max(intensity, 2)
    return intensity


def extract_plan(p, now, extra=0):
    mode = p["mode"]
    if mode == "Monitor":
        return None
    if mode == "Spenta":
        return (0,)
    if mode not in EXTRACT_MODES:
        raise ValueError("Programma non supportato")
    if p["boost"] > now.timestamp():
        return (10,)
    if mode == "Manuale":
        return (int(p["manual"]),)
    active = weekly(p, now)
    base = int(p["day"] if active else p["low"])
    if mode == "ACH":
        validate_ach(p, p["ach"], single=True)
        points = curve(p, 0)
        for idx in range(1, 11):
            if points[idx] + 1e-8 >= p["volume"] * p["ach"]:
                return (idx,)
        raise ValueError("Obiettivo ACH fuori scala")
    if mode == "Intermittente":
        elapsed = max(0, now.timestamp() - p["cycle_start"])
        return (
            int(p["day"])
            if elapsed % (60 * (p["run"] + p["pause"])) < 60 * p["run"]
            else 0,
        )
    if mode in ("Automatica", "Umidità", "Temperatura"):
        return (int(min(p["high"], base + extra)),)
    return (base if mode == "Orario" else int(p["low"]),)


def weekly(p, now):
    if p.get("profile_day"):
        return True
    t = now.strftime("%H:%M:%S")
    for back in (0, 1):
        day = (now.weekday() - back) % 7
        if not p.get(f"weekday{day}", True):
            continue
        suffix = str(day) if p.get("custom_week") else ""
        a, b = p["start" + suffix], p["end" + suffix]
        if back == 0 and (a == b or (a < b and a <= t < b) or (a > b and t >= a)):
            return True
        if back == 1 and a > b and t < b:
            return True
    return False


SPLIT_PROFILES = ["Sincronizzata", "Continua 24h", "Ridotta fuori fascia"]


def split_period(p, now, occupied):
    if p.get("profile_climate")=="Ridotta":
        return "Ridotta"
    if p.get("profile_climate")=="Comfort":
        return "Continua 24h"
    if p["ac_profile"] == SPLIT_PROFILES[1]:
        return "Continua 24h"
    if weekly(dict(p,profile_day=False), now):
        return "In fascia"
    if occupied:
        return "Presenza"
    seconds = now.hour * 3600 + now.minute * 60 + now.second
    for offset in (0, 1):
        day = (now.weekday() + offset) % 7
        if not p.get(f"weekday{day}", True):
            continue
        suffix = str(day) if p.get("custom_week") else ""
        start = p["start" + suffix]
        if start == p["end" + suffix]:
            start = "00:00:00"
        parts = [int(x) for x in start.split(":")]
        opening = sum(x * factor for x, factor in zip(parts, (3600, 60, 1)))
        if 0 < offset * 86400 + opening - seconds <= 60 * p["ac_lead"]:
            return "Anticipo"
    if p["ac_profile"] == SPLIT_PROFILES[2]:
        return "Ridotta"
    return "Fuori fascia"
