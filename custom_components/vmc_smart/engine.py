"""Pure functions. Fan indices 0 and 1 denote extract and supply."""

from math import exp, isfinite, log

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
EXTRACT_MODES = ["Monitor", "Manuale", "Orario", "Base", "Spenta"]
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


def plan(p, now, demand):
    mode = p["mode"]
    if mode == "Monitor":
        return None
    if mode == "Spenta":
        return (0, 0)
    if p["boost"] > now.timestamp():
        return (10, 10)
    if mode == "ACH":
        levels = []
        for j in (0, 1):
            q = curve(p, j)
            if q != sorted(q):
                raise ValueError("Curva non crescente")
            level = next(
                (i for i in range(1, 11) if q[i] + 1e-8 >= p["volume"] * p["ach"]), None
            )
            if level is None:
                raise ValueError("Obiettivo ACH fuori scala")
            levels.append(level)
        return tuple(levels)
    n = p["manual"]
    if mode in ("Base", "Automatica"):
        a, b, t = p["start"], p["end"], now.strftime("%H:%M:%S")
        active = a <= t < b if a < b else t >= a or t < b
        n = p["low"]
        if mode == "Automatica":
            if p["high"] < n:
                raise ValueError("Massimo inferiore al minimo")
            if active:
                n = max(n, p["day"])
            n = p["high"] if demand else min(n, p["high"])
    return int(n), int(max(1, min(10, n + p["trim"])))


def extract_plan(p, now):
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
    a, b, t = p["start"], p["end"], now.strftime("%H:%M:%S")
    active = a <= t < b if a < b else t >= a or t < b
    return (int(p["day"] if mode == "Orario" and active else p["low"]),)
