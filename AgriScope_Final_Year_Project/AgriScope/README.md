# AgriScope
## Precision agriculture decision-support system

AgriScope is a final-year B.Tech project that turns field measurements into a ranked
crop shortlist, a yield forecast, and water and budget scenarios. It runs locally
with Python, scikit-learn, SQLite, and a browser. No API key or hardware is required
for the demo.

### Modules

| Module | What it does |
| --- | --- |
| Field planner | Compares six crops using a distance-based recommendation system. Shows the largest differences from each crop profile. |
| Yield prediction | Trains a Random Forest regressor and predicts tonnes per hectare and total harvest. Shows an empirical error band and flags out-of-range numeric inputs. |
| Water and farm economics | Estimates gross water volume from user assumptions and projects revenue, margin and break-even yield in INR. |
| Sensor CSV | Imports timestamped readings, charts recent moisture, and fills the planner with the latest reading. |
| Leaf screening | Summarizes green, yellow and brown pixels in a photo. This is a visual screening feature. |
| Saved analyses | Stores up to the latest 100 displayed runs from local SQLite and exports a CSV. |
| Evaluation | Compares holdout MAE against a median baseline and reports RMSE, R², band coverage and per-crop MAE. |

### Run on Windows

Extract the ZIP. Open the **AgriScope** folder in VS Code and run in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The first start trains a
model from the included CSV and creates the database. Stop the server with Ctrl+C.
If port 8000 is in use, add `--port 8001` and open the corresponding URL.
If Python 3.11 is unavailable, use an installed Python 3.11 or newer release by
adjusting the launcher command. On macOS/Linux, use `python3 -m venv .venv`,
then `.venv/bin/python -m pip install -r requirements.txt` and
`.venv/bin/python app.py`.

### Demo in five minutes

1. Open **Field planner**, keep the prefilled maize example, and click **Analyze field**.
2. Compare the suitability scores with the forecast. Change area from 1 to 2 ha and rerun.
   Yield per hectare stays the same while total harvest doubles.
3. Open **Sensor data** and use the sample CSV. Inspect the moisture trend and apply
   the latest reading to the planner.
4. Try the illustrated sample in **Leaf screening**. Uploads are analyzed in memory.
5. Save a field analysis, open **Saved analyses**, and export a CSV. Finish on
   **Model evaluation** and describe how the holdout was built.

### Train your own yield model

Use the Python interpreter from the virtual environment for these commands.

```text
python model.py --csv path/to/field_yields.csv
python app.py
```

Stop and restart the app after retraining to load the new artifact. Run
`python model.py` to regenerate the demo model. Yield models are saved under
`data/yield_model.pkl`. Only use model files you generated locally.
See [data dictionary](docs/DATA_DICTIONARY.md) for the schema. The demo
uses 1,080 synthetic rows. Metrics from that dataset measure simulation performance.
For a real evaluation, collect matched field measurements and harvests, then report
results on unseen farms or seasons. The suitability profiles stay illustrative
after yield retraining and need independent agronomic validation.

Run automated checks with `python -m unittest discover -s tests -v`.

### Files

- `app.py` handles local HTTP endpoints, sensor parsing, image screening and SQLite.
- `farm.py` defines validated inputs and the suitability, water and budget equations.
- `model.py` generates demo data, trains the model and evaluates it.
- `web/` contains the dashboard and upload samples.
- `data/` contains demonstration records and sample evaluation output.
- `docs/` contains the data dictionary and final-year project report.
- `tests/` covers the model and HTTP workflow.
