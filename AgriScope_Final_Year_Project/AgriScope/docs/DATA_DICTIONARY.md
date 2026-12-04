# Data dictionary

## Yield training CSV

Required header:

```csv
field_id,temperature,humidity,soil_ph,rainfall,soil_moisture,N,P,K,soil,season,crop,yield_t_ha
```

| Column | Meaning |
| --- | --- |
| field_id | Stable field identifier. Repeat it for observations from the same field. When multiple fields share a farm with similar conditions consider grouping by farm ID instead. |
| temperature | Air temperature in °C. For real data choose and document a pre-harvest aggregation window. |
| humidity | Relative humidity, 0–100%. |
| soil_ph | pH, 0–14. |
| rainfall | Cumulative or expected seasonal rainfall in mm. Use only information available at the intended forecast date. |
| soil_moisture | Volumetric water content, 0–100%. Calibrate hardware readings before converting. |
| N, P, K | Soil nutrient measurements in mg/kg using consistent lab methods. |
| soil | Clay, Loam or Sandy loam. |
| season | Kharif, Rabi or Summer. |
| crop | Rice, Maize, Groundnut, Cotton, Chickpea or Tomato. |
| yield_t_ha | Observed harvest in metric tonnes divided by harvested area in hectares. |

The importer requires at least 30 observations and 10 field IDs. Plan for many more
and check sample sizes by crop, district, season and soil. The demo generator emits
all six crops for each field group. A custom dataset can contain a subset. Forecasts
are enabled only for crops represented in the trained model.

## Sensor input

The included `web/sample_sensors.csv` has a timezone-qualified ISO 8601 timestamp
and eight numeric features. Rainfall and soil nutrients may be added to logger
exports from other sources. The dashboard sorts readings chronologically and uses
the latest input for the planner. A sensor snapshot and a seasonal average are
different measurements. Use the same feature definitions during training and inference.

## Real-data collection

The Government of India [DES Area, Production and Yield portal](https://data.desagri.gov.in/website/crops-apy-report-web)
is a reference for crop-level historical statistics. Match the geographic level,
time period and units before using it. District-level yield is suitable for a
district-level benchmark and cannot substitute for matched per-field records.
For the field model, retain crop, sensor measurement dates, area and weighed
harvest for each observation. Use forecast-time input records and keep a separate
season or district for external validation.
