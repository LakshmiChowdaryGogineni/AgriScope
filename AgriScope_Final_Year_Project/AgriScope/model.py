"""Reproducible training, grouped holdout evaluation and local persistence."""
import argparse
import csv
import json
import pickle
from pathlib import Path

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

from farm import NUMERIC, PROFILES, SEASONS, SOILS, field, number, option

ROOT = Path(__file__).resolve().parent
DEMO = ROOT / "data/demo_yields.csv"
MODEL = ROOT / "data/yield_model.pkl"
CATEGORICAL = ("soil", "season", "crop")
FEATURES = (*NUMERIC, *CATEGORICAL)


def generate(path=DEMO):
    rng = np.random.default_rng(42)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("field_id", *FEATURES, "yield_t_ha"))
        for group in range(180):
            field_effect = rng.normal(0, .06)
            soil = SOILS[group % len(SOILS)]
            for crop, profile in PROFILES.items():
                season_index = int(rng.integers(3))
                seasonal_effect = (1, .94, .86)[season_index]
                targets = np.array(profile[:8])
                spread = [4, 12, .65, 230, 12, 22, 14, 18]
                observations = targets + rng.normal(0, spread)
                observations = np.clip(observations, *np.array(list(NUMERIC.values())).T)
                stress = np.mean(((observations - targets) / np.array(spread)) ** 2)
                factor = seasonal_effect - .12 * stress - .08 * (soil != profile[10])
                yield_value = profile[8] * max(.08, factor + field_effect + rng.normal(0, .09))
                writer.writerow((f"SIM{group:03}", *observations.round(3), soil,
                                 SEASONS[season_index], crop, round(yield_value, 3)))


def load_training(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not set((*FEATURES, "field_id", "yield_t_ha")).issubset(reader.fieldnames or []):
            raise ValueError("Training CSV is missing required columns. See the data dictionary.")
        samples, targets, groups = [], [], []
        for line, row in enumerate(reader, 2):
            try:
                values = field(row)
                values["crop"] = option(row, "crop", PROFILES)
                group = (row.get("field_id") or "").strip()
                if not group:
                    raise ValueError("Missing field_id.")
                target = number(row, "yield_t_ha", 0, 500)
            except ValueError as error:
                raise ValueError(f"Training CSV line {line}: {error}") from error
            samples.append(vector(values))
            targets.append(target)
            groups.append(group)
    if len(samples) < 30 or len(set(groups)) < 10:
        raise ValueError("Provide at least 30 records across 10 distinct fields.")
    return np.array(samples, dtype=object), np.array(targets), np.array(groups)


def vector(values):
    return [values[key] for key in FEATURES]


def train(path, output=MODEL, demo=False):
    X, y, groups = load_training(path)
    fit, holdout = next(GroupShuffleSplit(test_size=.25, random_state=42).split(X, y, groups))
    calibration, test = next(GroupShuffleSplit(test_size=.5, random_state=43)
                             .split(X[holdout], y[holdout], groups[holdout]))
    cal, test = holdout[calibration], holdout[test]
    crops = sorted(set(X[fit, -1]))
    if set(crops) != set(X[:, -1]):
        raise ValueError("A crop is missing from the training split. Add more fields for rare crops.")
    prep = ColumnTransformer([("category", OneHotEncoder(handle_unknown="ignore"),
                               list(range(len(NUMERIC), len(FEATURES))))],
                             remainder="passthrough")
    forest = make_pipeline(prep, RandomForestRegressor(n_estimators=120, min_samples_leaf=3,
                                                        random_state=42, n_jobs=1))
    forest.fit(X[fit], y[fit])
    baseline = DummyRegressor(strategy="median").fit(X[fit], y[fit])
    cal_errors = abs(y[cal] - forest.predict(X[cal]))
    radius = float(np.quantile(cal_errors, .9, method="higher"))
    predictions = forest.predict(X[test])
    errors = abs(y[test] - predictions)
    ranges = {}
    for crop in crops:
        numeric = X[fit][X[fit, -1] == crop, :len(NUMERIC)].astype(float)
        ranges[crop] = {key: [float(numeric[:, i].min()), float(numeric[:, i].max())]
                        for i, key in enumerate(NUMERIC)}
    metrics = {"source": "Synthetic demo" if demo else "Custom CSV",
               "records": len(X), "training_fields": len(set(groups[fit])),
               "calibration_fields": len(set(groups[cal])),
               "test_fields": len(set(groups[test])), "test_rows": len(test),
               "mae": float(mean_absolute_error(y[test], predictions)),
               "rmse": float(root_mean_squared_error(y[test], predictions)),
               "r2": float(r2_score(y[test], predictions)) if len(test) > 1 else None,
               "baseline_mae": float(mean_absolute_error(y[test], baseline.predict(X[test]))),
               "interval_test_coverage": float(np.mean(errors <= radius)),
               "per_crop_mae": {crop: float(np.mean(errors[X[test, -1] == crop]))
                                for crop in crops if np.any(X[test, -1] == crop)}}
    bundle = {"model": forest, "radius": radius, "metrics": metrics, "ranges": ranges}
    temporary = output.with_suffix(".tmp")
    with temporary.open("wb") as stream:
        pickle.dump(bundle, stream)
    temporary.replace(output)
    return bundle


def predict(bundle, values, crop, area):
    bounds = bundle["ranges"].get(crop)
    if bounds is None:
        raise ValueError("This crop is absent from the trained yield model.")
    estimate = float(bundle["model"].predict([vector({**values, "crop": crop})])[0])
    radius = bundle["radius"]
    return {"t_ha": estimate, "low": max(0, estimate - radius), "high": estimate + radius,
            "total_t": estimate * area,
            "outside_training": [key for key, (low, high) in bounds.items()
                                 if not low <= values[key] <= high]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="Optional custom field/yield data")
    args = parser.parse_args()
    if args.csv is None:
        generate()
    print(json.dumps(train(args.csv or DEMO, demo=args.csv is None)["metrics"], indent=2))
