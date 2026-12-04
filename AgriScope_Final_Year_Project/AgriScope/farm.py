"""Input contract and transparent decision-support calculations."""
import math

# Illustrative simulation profiles, not agronomically calibrated targets.
# Each tuple gives temperature, humidity, pH, seasonal rain, moisture, N/P/K,
# baseline yield (t/ha), illustrative crop duration (days), and preferred soil.
PROFILES = {
    "Rice": (28, 82, 6.3, 950, 68, 95, 42, 48, 4.8, 125, "Clay"),
    "Maize": (26, 62, 6.5, 600, 46, 90, 49, 42, 5.4, 110, "Loam"),
    "Groundnut": (27, 56, 6.4, 510, 37, 30, 52, 51, 2.4, 115, "Sandy loam"),
    "Cotton": (30, 57, 7.2, 650, 42, 108, 48, 65, 2.0, 170, "Clay"),
    "Chickpea": (22, 48, 7.0, 320, 33, 25, 48, 45, 1.7, 110, "Loam"),
    "Tomato": (25, 65, 6.4, 470, 52, 93, 55, 77, 27.0, 100, "Sandy loam"),
}
NUMERIC = {
    "temperature": (-10, 60), "humidity": (0, 100), "soil_ph": (0, 14),
    "rainfall": (0, 3000), "soil_moisture": (0, 100),
    "N": (0, 300), "P": (0, 300), "K": (0, 300),
}
SOILS = ("Clay", "Loam", "Sandy loam")
SEASONS = ("Kharif", "Rabi", "Summer")
SCALES = (8, 24, 1.6, 550, 27, 65, 40, 55)
DEFAULT = dict(zip(NUMERIC, (27, 65, 6.5, 600, 42, 85, 48, 45)),
               soil="Loam", season="Kharif", area_ha=1, crop="Maize",
               moisture_target=50, root_depth_m=.25, efficiency=80,
               price_per_tonne=22000, cost_per_ha=45000)


def number(values, key, low, high):
    raw = values.get(key)
    try:
        value = float(raw) if not isinstance(raw, bool) else math.nan
    except (TypeError, ValueError, OverflowError):
        value = math.nan
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{key} must be between {low} and {high}.")
    return value


def option(values, key, choices):
    value = values.get(key)
    if value not in choices:
        raise ValueError(f"{key} must be one of: {', '.join(choices)}.")
    return value


def field(values):
    return {**{key: number(values, key, *bounds) for key, bounds in NUMERIC.items()},
            "soil": option(values, "soil", SOILS),
            "season": option(values, "season", SEASONS)}


def recommend(values):
    """Rank by distance to simulated profiles with no yield or price bias."""
    ranked = []
    for crop, profile in PROFILES.items():
        gaps = {key: abs(values[key] - target) / scale
                for key, target, scale in zip(NUMERIC, profile, SCALES)}
        soil_matches = values["soil"] == profile[10]
        distance = (sum(value ** 2 for value in gaps.values()) / len(gaps)
                    + (0 if soil_matches else .12)) ** .5
        ranked.append({"crop": crop, "match": round(100 * math.exp(-distance), 1),
                       "soil_matches": soil_matches, "profile_soil": profile[10],
                       "days": profile[9],
                       "largest_gaps": sorted(gaps, key=gaps.get, reverse=True)[:2]})
    return sorted(ranked, key=lambda row: -row["match"])


def water_budget(values, area, moisture):
    target = number(values, "moisture_target", 0, 100)
    depth = number(values, "root_depth_m", .01, 2)
    efficiency = number(values, "efficiency", 1, 100) / 100
    net_mm = max(0, target - moisture) / 100 * depth * 1000
    gross_mm = net_mm / efficiency
    return {"net_mm": net_mm, "gross_mm": gross_mm,
            "litres": gross_mm * area * 10000}


def economics(values, area, yield_estimate):
    price = number(values, "price_per_tonne", 0, 1e7)
    cost = number(values, "cost_per_ha", 0, 1e7) * area
    revenue = price * yield_estimate * area
    return {"revenue": revenue, "cost": cost, "margin": revenue - cost,
            "break_even_t_ha": cost / (price * area) if price else None}
