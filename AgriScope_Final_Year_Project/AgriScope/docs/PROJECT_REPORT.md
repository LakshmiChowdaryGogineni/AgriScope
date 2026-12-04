# AgriScope project report

## Abstract

AgriScope combines a content-based recommender and supervised yield regression in
a local precision agriculture dashboard. It supports manual and CSV-based field
inputs, explains the recommendation score, calculates what-if water and budget
scenarios, and stores completed analyses. An image-processing module summarizes
visible leaf colors. The supplied dataset is a documented simulation designed for
reproducible demonstrations.

## Problem and objectives

Crop suitability, yield and farm budgets answer different questions. AgriScope
makes each output available from the same field record while showing the
assumptions for each calculation. Its objectives are to compare crop profiles,
estimate crop-specific yields and uncertainty, support existing sensor exports,
and retain an auditable record of analysis results.

## Architecture

```mermaid
flowchart TD
    A["Manual inputs or sensor CSV"] --> B["Validated field record"]
    B --> C["Crop profile ranking"]
    B --> D["Random Forest forecast"]
    B --> E["Water scenario"]
    D --> F["Budget scenario"]
    C --> G["Dashboard and SQLite history"]
    E --> G
    F --> G
    H["Leaf photo"] --> I["Color screening"]
```

The browser uses JSON endpoints for configuration, field analysis and saved runs.
The image and sensor endpoints take raw file uploads. SQLite saves a timestamp,
field name and a JSON snapshot. Refreshing the page keeps saved analyses available.

## Methods

**Recommendation.** For each crop, compute eight absolute feature differences
relative to its illustrative profile and divide them by feature-specific scales.
Take the square root of the mean squared scaled differences plus a soil mismatch
penalty of 0.12 when the soil differs. The similarity score is 100 × exp(−distance).
Higher scores mean closer profile matches. The interface shows the two largest
numeric differences and displays the preferred profile soil. Season is a feature
for yield forecasting only. The suitability score is a similarity index.

**Prediction.** One-hot encode soil, season and crop, then fit 120 randomized
regression trees. The model estimates yield per hectare from a selected crop and
field features. Multiply by area for total harvest. Hold out roughly one quarter
of the fields, then split that holdout into calibration and test sets. No field
ID occurs in more than one split. Fit the encoders and forest on training rows.
The interval radius is the empirical 90th-percentile absolute calibration error.
Pool residuals across crops and measure realized coverage on the test subset.
Compare to a constant training median and report errors per crop. This is an
empirical interval with no field-level coverage guarantee.

**Water.** Net water depth in mm equals the positive difference in volumetric
water fraction multiplied by the root-zone depth in metres and 1,000. Divide by
application efficiency as a fraction for gross depth. One mm over one hectare is
10,000 litres. The equation assumes uniform moisture and omits evapotranspiration,
rainfall contribution, drainage and runoff.

**Economics.** Revenue equals estimated total yield times price per tonne.
Cost equals area times cost per hectare. Margin is revenue minus cost. Break-even
yield is cost per hectare divided by price per tonne when price is positive.

**Leaf screening.** Resize to at most 500 pixels per edge, classify RGB pixels
with explicit color thresholds, and calculate the percentage of matched colors.
The demo illustrates image-processing limitations from lighting and background.
This method cannot identify a causal disease or recommend a chemical treatment.

## Evaluation and viva prompts

Use `data/demo_metrics.json` for the reproducible synthetic benchmark, then run
your own data through the same training entry point. MAE measures mean absolute
error in t/ha. RMSE weighs larger misses more heavily. R² measures improvement over
using the test-set mean as a squared-error reference. Coverage is the fraction of
test observations inside the empirical band. Because crops have very different
yield scales, also interpret the error by crop.

- Why use separate calibration and test sets? To set the interval radius without
  measuring coverage on the same rows used to choose it.
- Why group by field? Sensor observations from a given field can share properties
  that would inflate performance if the field appeared in both training and test.
- Why can a high-suitability crop have lower tonnage? Similarity compares field
  conditions to crop profiles, while tonnage also reflects the crop's typical
  productivity and measured training outcomes.
- What changes for a real deployment? Calibrate sensors, document forecast timing,
  add observed yield, benchmark against crop-wise averages, and validate by
  geography and season. Have the crop criteria reviewed locally.

## Extensions

A physical ESP32 logger can generate the documented CSV after calibration. Other
extensions include weather ingestion, a held-out-season benchmark and a separate
validated computer-vision classifier for a well-documented crop image dataset.
