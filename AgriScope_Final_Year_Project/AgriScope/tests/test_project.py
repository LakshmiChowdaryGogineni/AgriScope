import io
import json
import tempfile
import threading
import unittest
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image

import app
from farm import DEFAULT, recommend, water_budget
from model import DEMO, train


class ProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        output = Path(cls.directory.name)
        cls.bundle = train(DEMO, output / "test.pkl", demo=True)
        database = patch.object(app, "DB", output / "runs.sqlite3")
        database.start()
        cls.addClassCleanup(database.stop)
        with closing(app.sqlite3.connect(app.DB)) as db, db:
            db.execute("CREATE TABLE runs (id INTEGER PRIMARY KEY, "
                       "created TEXT NOT NULL, name TEXT NOT NULL, result TEXT NOT NULL)")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        cls.server.bundle = cls.bundle
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)

    def fetch(self, path, data=None):
        headers = {}
        if isinstance(data, dict):
            data = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
        url = f"http://127.0.0.1:{self.server.server_port}/{path}"
        with urlopen(Request(url, data, headers), timeout=5) as response:
            return response.read()

    def test_analysis_and_history(self):
        self.assertIn(b"Field planning dashboard", self.fetch(""))
        config = json.loads(self.fetch("api/config"))
        values = config["defaults"]
        result = json.loads(self.fetch("api/analyze", values))
        doubled = json.loads(self.fetch("api/analyze", {**values, "area_ha": 2}))
        self.assertAlmostEqual(doubled["forecast"]["total_t"], 2 * result["forecast"]["total_t"])
        save = json.loads(self.fetch("api/history", {**values, "name": "Demo plot"}))
        history = json.loads(self.fetch("api/history"))
        self.assertEqual(history[0]["id"], save["id"])
        self.assertEqual(history[0]["name"], "Demo plot")
        self.assertLess(config["metrics"]["mae"], config["metrics"]["baseline_mae"])

    def test_invalid_input(self):
        with self.assertRaises(HTTPError) as error:
            self.fetch("api/analyze", {**DEFAULT, "soil_ph": "NaN"})
        self.assertEqual(error.exception.code, 400)

    def test_sensor_and_image(self):
        uploads = app.ROOT / "web"
        result = json.loads(self.fetch("api/sensors", (uploads / "sample_sensors.csv").read_bytes()))
        self.assertEqual(result["count"], 4)
        self.assertEqual(result["latest"]["soil_moisture"], 42)
        result = json.loads(self.fetch("api/leaf", (uploads / "sample_leaf.png").read_bytes()))
        self.assertAlmostEqual(sum(result[k] for k in ("green", "yellow", "brown")), 100)
        neutral = io.BytesIO()
        Image.new("RGB", (30, 30), "white").save(neutral, format="PNG")
        with self.assertRaises(HTTPError) as error:
            self.fetch("api/leaf", neutral.getvalue())
        self.assertEqual(error.exception.code, 400)

    def test_profile_and_water_math(self):
        self.assertEqual(recommend(DEFAULT)[0]["crop"], "Maize")
        result = water_budget(DEFAULT, 1, 42)
        self.assertAlmostEqual(result["net_mm"], 20)
        self.assertAlmostEqual(result["litres"], 250000)
        self.assertEqual(water_budget(DEFAULT, 1, 55)["litres"], 0)
