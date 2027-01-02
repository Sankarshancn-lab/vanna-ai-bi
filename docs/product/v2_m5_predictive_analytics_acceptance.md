# V2 M5 — predictive analytics acceptance candidate

Baseline: `1bec24465b702bd3b1b98e8f3e7dc150def0a358` on `feature/metricloom-v2`.

## Data and model contract

Authenticated `GET /api/v1/analytics/predictive` takes `dataset_id`, `metric` (`revenue`, `units`, or `profit`) and `horizon` (1–12 calendar months). The response echoes the explicit dataset ID and metric. Each request uses the original read-only database or one immutable, authorized import; no path accepted from the client, no LLM calls, no model cache or cross-dataset fallback. Concurrent forecasts can return 429. Missing imports and invalid parameters fail explicitly. All aggregation uses the observed order date and canonical SQL columns.

Models: seasonal naïve (12-month cycle), ETS additive damped trend with seasonal terms when at least two cycles are available, and ARIMA(0,1,1). The final six eligible months are chronologically held out. Models are compared on MAE/RMSE/MAPE (MAPE omitted if actual zero); the lowest-MAE successful fit is selected and refitted on all eligible history. Model selection uses the holdout, not an independent final test. The model specification can adapt to the amount of history available. Revenue and units forecasts are nonnegative; profit remains signed. The uncertainty display is a heuristic backtest-error band (maximum absolute holdout error times square root of elapsed forecast steps), **not a calibrated confidence or prediction interval**. Partial boundary months are excluded from the fit, and the forecast starts after the last recorded month. Interior months are assumed complete where transactions are recorded; missing months are not imputed. A minimum of 24 contiguous eligible months is required; a maximum of 240 calendar months limits resource use. A tiny, sparse or gapped dataset has historical observations only and no forecasts or anomaly classification.

Retrospective anomalies consider year-over-year changes using robust median/MAD and Isolation Forest with a reproducible seed and automatic threshold. The flags are screening signals, not confirmed errors or causal predictions. No anomaly result is fabricated for insufficient history. Historical, holdout, future and anomaly series are exported with dataset and metric identifiers.

## Verification gates

1. Run `python -m scripts.verify_predictive_dependencies` and check `python -m pip check`. The package pins use the versions reported from the laptop. The recursive metadata audit checks Linux and Windows dependency requirements against local metadata and the lock; if missing pins are reported, stop before Docker refresh. A Linux build is still required to verify reproducibility.
2. Run `python -m api.release_check --offline`. All seven gates must pass. Confirm the new tests execute the actual Statsmodels models, no dependency conflicts, and the previous M4 tests still pass.
3. Run `python -m scripts.verify_predictive`. It reconciles month aggregates with independently queried totals on Original Superstore, evaluates the three models on each metric, checks six future points and reports actual holdout scores/anomaly counts, then checks that the three-row sample returns insufficient history. No accuracy threshold is claimed before observing the scores.
4. Refresh the main Docker app only after successful checks (stop, refresh, start, check). Do not touch the ngrok demo or rerun prepare.
5. On the Predictive analytics page, verify Original Superstore for revenue, units sold and net profit, horizon selection (3, 6, 12), forecasts, comparison and backtest charts, signed values, anomalies, CSV export, dataset switch to the three-row sample (no forecasts), switch back and invalid/unavailable dataset handling. Test keyboard/mobile layout and rapid selection changes without stale results.
6. Commit M5 after all gates and manual acceptance. Do not claim 100% forecasting accuracy; report measured errors and model selection, plus the limitations above.

## Verification at candidate creation

81/81 Node frontend logic tests passed. Python source compilation succeeded. Isolated synthetic SQLite aggregation, insufficient history, seasonal forecast mechanics/holdout separation and Isolation Forest spike screening were checked; the local workspace's ML package versions differ from the target, and it lacks the pinned Statsmodels/Pytest/SQLGlot runtime and frontend dependencies. Full Python regression, actual ETS/ARIMA runs, TypeScript/Vite build, lint, Linux dependency closure/build, live historical model evaluation and browser acceptance are pending on the target. No original data, identity database, deployed app, trained LLM, or stable branch was modified.
