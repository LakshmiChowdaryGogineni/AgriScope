"""Run AgriScope on localhost with Python's standard HTTP server."""
import argparse
import csv
import io
import json
import pickle
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import os

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from farm import DEFAULT, NUMERIC, PROFILES, SEASONS, SOILS, economics, field, number, option, recommend, water_budget
from model import DEMO, MODEL, generate, predict, train

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data/observations.sqlite3"


def leaf_screen(raw):
    try:
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 16_000_000:
                raise ValueError("Use an image below 16 megapixels.")
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((500, 500))
            r, g, b = np.asarray(image, dtype=np.int16).transpose(2, 0, 1)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as error:
        raise ValueError("Upload a readable JPEG, PNG or WebP image.") from error
    green = (g > r + 8) & (g > b + 14)
    yellow = (r > 115) & (g > 95) & (abs(r - g) < 75) & (b < g * .62) & ~green
    brown = (r > 65) & (r > g + 20) & (g > b + 8) & (g < 145) & ~yellow
    visible = int((green | yellow | brown).sum())
    if visible < .12 * r.size:
        raise ValueError("Too little leaf-like color. Use a close-up against a plain neutral background.")
    return {"green": 100 * green.sum().item() / visible,
            "yellow": 100 * yellow.sum().item() / visible,
            "brown": 100 * brown.sum().item() / visible,
            "image_covered": 100 * visible / r.size}


def sensor_summary(raw):
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    if not 1 <= len(rows) <= 1000:
        raise ValueError("Provide 1 to 1,000 sensor readings.")
    timeline = []
    for index, row in enumerate(rows, 2):
        try:
            stamp = datetime.fromisoformat(row.get("timestamp") or "")
            if stamp.tzinfo is None:
                raise ValueError("Timestamp must include a time zone.")
            timeline.append({"timestamp": stamp.astimezone(timezone.utc).isoformat(),
                             **{key: number(row, key, *bounds) for key, bounds in NUMERIC.items()}})
        except ValueError as error:
            raise ValueError(f"Sensor CSV line {index}: {error}") from error
    timeline.sort(key=lambda row: row["timestamp"])
    return {"count": len(timeline), "latest": timeline[-1], "recent": timeline[-30:]}


def analyze(values, bundle):
    reading = field(values)
    crop = option(values, "crop", bundle["ranges"])
    area = number(values, "area_ha", .01, 10000)
    forecast = predict(bundle, reading, crop, area)
    return {"crop": crop, "area_ha": area, "forecast": forecast, "ranking": recommend(reading),
            "water": water_budget(values, area, reading["soil_moisture"]),
            "economics": economics(values, area, forecast["t_ha"]),
            "source": bundle["metrics"]["source"]}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "web"), **kwargs)

    def respond(self, code, data):
        body = json.dumps(data, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/config":
            bundle = self.server.bundle
            crops = list(bundle["ranges"])
            default = {**DEFAULT, "crop": DEFAULT["crop"] if DEFAULT["crop"] in crops else crops[0]}
            self.respond(200, {"defaults": default, "crops": crops, "soils": SOILS,
                               "seasons": SEASONS, "metrics": bundle["metrics"]})
        elif path == "/api/history":
            with closing(sqlite3.connect(DB)) as db:
                rows = db.execute("SELECT id, created, name, result FROM runs ORDER BY id DESC LIMIT 100")
                data = [{"id": key, "created": stamp, "name": name, **json.loads(result)}
                        for key, stamp, name, result in rows]
            self.respond(200, data)
        else:
            super().do_GET()

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 1 <= length <= 6_000_000:
                raise ValueError("Upload a nonempty request under 6 MB.")
            raw = self.rfile.read(length)
            if self.path == "/api/leaf":
                self.respond(200, leaf_screen(raw))
                return
            if self.path == "/api/sensors":
                self.respond(200, sensor_summary(raw))
                return
            if self.path not in ("/api/analyze", "/api/history"):
                self.respond(404, {"error": "Unknown endpoint."})
                return
            if self.headers.get_content_type() != "application/json":
                raise ValueError("Expected application/json.")
            values = json.loads(raw)
            if not isinstance(values, dict):
                raise ValueError("Expected an input object.")
            result = analyze(values, self.server.bundle)
            if self.path == "/api/history":
                name = values.get("name")
                if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
                    raise ValueError("Provide a field name of 1 to 80 characters.")
                with closing(sqlite3.connect(DB)) as db, db:
                    cursor = db.execute("INSERT INTO runs(created, name, result) VALUES (?, ?, ?)",
                                        (datetime.now(timezone.utc).isoformat(), name.strip(),
                                         json.dumps(result)))
                    result["id"] = cursor.lastrowid
            self.respond(200, result)
        except (ValueError, TypeError) as error:
            self.respond(400, {"error": str(error)})
        except sqlite3.Error:
            self.respond(503, {"error": "Could not save this run. Try again."})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args()
    if MODEL.exists():
        with MODEL.open("rb") as stream:
            bundle = pickle.load(stream)
    else:
        if not DEMO.exists():
            generate()
        bundle = train(DEMO, demo=True)
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, "
                   "created TEXT NOT NULL, name TEXT NOT NULL, result TEXT NOT NULL)")
    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        server.bundle = bundle
        print(f"AgriScope is running at http://127.0.0.1:{args.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
