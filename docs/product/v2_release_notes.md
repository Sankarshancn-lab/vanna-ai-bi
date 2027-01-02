# MetricLoom BI V2 — Local release candidate

**Prepared:** 2 January 2027
**Verified source baseline:** `f0567bb27c91fedd5af174b5f0626e9a941672da`
**Development branch:** `feature/metricloom-v2`

V2 extends the original Superstore intelligence application into a bounded, multi-dataset retail BI workspace with local AI-assisted querying and statistical forecasting. The application code and locked dependencies are unchanged by this documentation release.

## What changed from V1

| Milestone | Change |
| :--- | :--- |
| M1 | Validated compatible CSV uploads, immutable dataset storage, catalog and data quality inspection. |
| M2 | CSV/XLSX inspection, matching header suggestions, manually confirmed mappings and full-record validation before publication. |
| M3 | Explicit dataset selection for dashboards, Explorer and saved report definitions. |
| M4 | Dataset-aware Vanna AI generation and read-only execution against the selected database; dataset-scoped query history and exports. |
| M5 | Statistical monthly forecasts and anomaly screening for revenue, units and profit. Chronological model comparison and insufficient-history protection. |
| M6 | Responsive workspace navigation, persistent sidebar preference, contextual dataset selection, shared status/error feedback and report search. |
| M7 local | Predictive SPA deep links, imported dataset preservation in new Docker snapshots, predictive audit events and expanded private-route/deployment smoke tests. |

## Recorded verification

- Windows offline release check: **7/7** gates passed.
- Local Docker: **21/21** gates passed (12 API and 9 frontend routes).
- Full Python regression, frontend regression, production build and lint: passed. Final per-test Python count was not included in the supplied output. The M7 candidate's frontend logic test run passed 85/85.
- Predictive dependency verification completed before the chained offline and model checks; predictive model acceptance and actual total reconciliation passed.
- Final actual Vanna/Ollama evaluation using Qwen2.5-Coder 3B: **30/30 numerically accurate**, 30/30 generated and executed, zero policy rejections; 0.858 seconds mean successful total time for this suite (equal weighting of both 15-case subsets).

| Dataset | Accuracy | Mean generation | Mean total |
| :--- | ---: | ---: | ---: |
| Original Superstore | 15/15 | 0.909 s | 0.915 s |
| Imported sample | 15/15 | 0.800 s | 0.801 s |

The model benchmark does not measure arbitrary questions, maximum throughput, memory utilization or production performance. Zero policy rejections in this suite means its expected valid queries passed; it does not prove that every malicious query is blocked.

### Predictive model results

Six-month chronological holdout; 46 eligible months of original Superstore history. Lowest successful holdout MAE selects ETS in each metric. Reported values are rounded.

| Metric | Seasonal naïve MAE | ETS MAE | ARIMA MAE | ETS MAPE |
| :--- | ---: | ---: | ---: | ---: |
| Revenue | 20,371.14 | 16,319.52 | 26,373.26 | 21.49% |
| Units | 267.67 | 152.34 | 387.79 | 11.05% |
| Profit | 4,546.84 | 2,072.02 | 2,112.03 | 23.66% |

Anomaly flags on original history: revenue 12, units 11, profit 11. For the imported three-row sample, insufficient history was returned and no predictions were fabricated. Holdout scores guide model selection, not independent generalization claims. The uncertainty bands are heuristic; flags require review.

## Compatibility, limitations and security

- Only the canonical 21-field retail transaction schema is supported, even if source headers differ. This is not general-schema analytics, automatic semantic understanding, or a multi-tenant service.
- The administrator controls imports. All authorized users in one workspace can access the workspace dataset library. Saved reports are owner-scoped.
- Current maximums: 16 MiB per upload, 100,000 rows, 128 source columns and 12 imported datasets. XLSX supports one visible sheet of values; unsupported file structures and formulas are rejected.
- Forecasts require eligible contiguous monthly history. Missing periods are not fabricated; statistical forecasts are estimates.
- The local Docker deployment is a single-worker, loopback-only deployment with separate private runtime state. The native environment and Docker runtime are not synchronized. Fresh preparation snapshots imported datasets; existing deployment refresh changes the build only.
- SSO/passkey placeholders are unconfigured. No public TLS endpoint, availability guarantee, formal security certification or cloud provisioning was demonstrated.
- Existing application/API/package version fields are unchanged. V2 here denotes the milestone release line, not a claim that a public Git tag already exists.

## Final acceptance and publication checklist

- [x] Windows offline release gates.
- [x] Docker deployment smoke gates.
- [x] Predictive acceptance.
- [x] Actual LLM numerical benchmark.
- [ ] Final authenticated acceptance: admin/viewer permissions, invitation redemption, MFA, dataset import/switching, live Analyst result, predictive display, saved reports, exports and responsive UI.
- [ ] Review the intended Git changes and any tracked historical reports/screenshots for data that must not be published; exclude private database files, identity state, MFA keys and training-store snapshots.
- [ ] Commit reviewed release documentation and publish the intended V2 branch/tag only after the owner's approval and acceptance.
- [ ] Permanent HTTPS hosting with a specifically agreed provider, protected data storage, secure origin/cookie policy, internal model endpoint, persistent state, backups and verified live URL.

The original roadmap specifies permanent cloud deployment for M7. Local hardening is committed and automated local checks are complete; the original M7 hosting objective is not complete. A local release can be published separately if clearly labelled as such.

For reproduction, see the [README](../../README.md) and [M7 acceptance record](v2_m7_release_acceptance.md). The exact Windows outputs have been summarized; no unperformed checks have been marked as passing.
