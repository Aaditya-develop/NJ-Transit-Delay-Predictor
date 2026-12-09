# Interim Part 3 (modeling), kept for reference

These are the modeling files from the interim report (December 2026), kept so the interim
report's references still resolve and the project history is visible. They are **not** run by
`run_pipeline.py` and their numbers are superseded by the final results.

| Interim file | Replaced by (final) |
|---|---|
| `model_ablation.py` (logistic regression + XGBoost, 4 stages, 100-replicate bootstrap) | `analysis/features.py`, `analysis/models.py`, `analysis/model_experiments.py`, `analysis/model_robustness.py`, `analysis/model_regression.py`, `analysis/model_figures.py` |
| `03_features_interim.sql` | `sql/03_features.sql` (weather flags no longer go NULL when a reading is missing; that NULL pattern leaked the year into the model) |
| `figures/fig7_shap_importance.png`, `figures/fig8_ablation_auc.png` | `reports/figures/fig10_model_comparison.png` to `fig14_subgroups.png` |
| `tables/model_ablation_test.csv`, `model_bootstrap_delta_auc.csv`, `shap_*.csv`, `model_run_info.json` | `reports/tables/model_comparison_test.csv`, `model_bootstrap_test.csv`, `shap_*_S_W_E*.csv`, `model_run_info.json` |

What changed between interim and final: random forest added; validation-only tuning grid;
paired 500-replicate day-block bootstrap; weather and event encoding experiment over three
training samples; seasonal refit; learning curve; delay-minutes regression; error analysis,
calibration, 10-minute target and pandemic stress test; deterministic row order.
