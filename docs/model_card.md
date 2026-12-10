# Model card: NJ Transit late-stop classifier

Owner: Rohan Anumolu (modeling and evaluation), CS 210 Fall 2026.
Code: `analysis/features.py`, `analysis/models.py`, `analysis/model_experiments.py`.
All numbers below come from `reports/tables/`.

## What the model does

Predicts the probability that an NJ Transit rail stop will be **5 or more minutes late**. Two versions:

| Version | Features | When it can be used | Test ROC AUC |
|---|---|---|---|
| Pre-departure (XGBoost, schedule only) | line, station, hour, weekday, month, holiday/weekend/peak, trip length, stop number, share of trip done, minutes since departure, direction | before the train leaves | 0.747 (0.742 to 0.753) |
| Live (XGBoost, + previous-stop delay) | the above, plus weather, games, and the delay at the previous stop of the same train | while the train is running | 0.947 (0.942 to 0.951) |

Intervals are 95% paired day-block bootstrap intervals (500 replicates over the 121 test days).

## Training and evaluation data

* Source: `njt.stop_features` (one row per operated stop; cancelled stops have no delay and are excluded).
* Split by service date, never randomly: train March 2018 to June 2019 (3,530,753 stops; models fit on a
  shared 1.5 million-row sample), validation July to October 2019 (848,889), test November 2019 to
  February 2020 (865,636), stress March 1 to May 18, 2020 (425,656).
* Hyperparameters (depth 10, min child weight 50, learning rate 0.08, subsample 0.8) and the decision
  threshold were chosen on validation months only; test months were scored once per model.

## Performance

| Metric (test) | Pre-departure | Live |
|---|---|---|
| ROC AUC | 0.747 | 0.947 |
| PR AUC (base rate 0.272) | 0.529 | 0.907 |
| Precision / recall at validation threshold | 0.40 / 0.80 | 0.84 / 0.81 |
| Brier score / expected calibration error | 0.171 / 0.052 | 0.070 / 0.018 |

By line, the pre-departure model ranges from AUC 0.67 (Raritan Valley) to 0.79 (Montclair-Boonton).

## What we learned while building it

* **Weather should not be fed as raw readings.** Adding temperature, humidity, precipitation and wind
  lowered XGBoost's AUC by 0.012 (-0.020 to -0.006). Over three independent training samples, raw readings
  always hurt (-0.011 to -0.012) while seven condition flags were neutral (+0.000). Temperature stood in
  for the calendar: the coldest training weeks (December 2018 to February 2019) overlapped a service
  crisis, so the model learned "cold means late" and over-predicted the next winter
  (`temperature_shift_diagnostic.csv`). Refitting on more recent months did not remove the penalty.
* **Games add nothing measurable** (at most +0.001 AUC); only 0.5% of stops fall in a game window at
  their own station.
* **More data helps a little:** 0.719 AUC with 250,000 training stops, 0.734 with 1.5 million, 0.740
  with all 3.5 million (S+W+E features).

## Limits and known failure modes

* **Drift.** Probabilities run about 5 points high on the test months because the model expects
  late-2018 conditions to repeat; all ten worst-predicted days are December 2019 over-predictions.
  Retrain on a rolling window before any real use.
* **Regime change.** During the 2020 shutdown the pre-departure model's AUC fell to 0.683 and it predicted
  23% of stops late when 12% were. The live model held up (AUC 0.956).
* **Small or unusual lines.** The Atlantic City Line (suspended for 8 of the 16 training months) scores
  below its own baseline; the Princeton shuttle (2% late) is near chance.
* **Data.** Trained on a third-party scrape (about 90% of trains; final-stop times are estimates) and on
  observed weather from two airports, not forecasts. Cancellations are not in the target.

## Intended use

Course project and research on what drives delays. Suitable for ranking stops by delay risk and for
comparing conditions. Not suitable as a rider-facing forecast without retraining on current data,
forecast weather, per-line accuracy reporting and a calibration check.
