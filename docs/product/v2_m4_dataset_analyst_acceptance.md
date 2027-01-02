# V2 M4 — dataset-aware AI Analyst candidate

Baseline: `c07d34d2aca12ecfdbfa6e132df9759d9616e2f5` (`feature/metricloom-v2`).

## Contract

POST `/api/v1/analyst/query` accepts `question`, `max_rows`, and optional `dataset_id` in its JSON body. Omission retains the original dataset. Imported IDs are resolved only in the authenticated identity database's existing dataset library. The response echoes the resolved ID. An unknown import never falls back to the original. Imported metadata supplies ISO date bounds and dataset identity, but no name or raw records are sent to the model. The original engine, query lock, persisted Chroma fingerprint, SQL executor, authorization and CSRF protections are preserved. Concurrent submissions may receive HTTP 429; client cancellation does not guarantee immediate cancellation of the server's Ollama generation.

The four fixed dimension-value claims are neutralized when Vanna retrieves them; the existing trusted corpus and store need no retraining. The 20 stored SQL examples are canonical-schema examples. This is not evidence of model correctness or semantic validation of every possible question. The supported dataset contract remains the 21 canonical retail fields.

The workspace selector stays on Analyst when switching. The dataset-specific workspace mount cancels pending browser requests and separates session storage. Imported result restoration requires an exact dataset echo. Original legacy history remains readable. CSV filenames carry dataset identity. Recorded dates are obtained from the existing metadata endpoints; missing or inaccessible datasets block the Analyst UI.

## Verification on Windows

1. Apply the guarded update only to the exact, clean M3 branch. Run `python -m api.release_check --offline` and fix any failures before deployment.
2. Run `python -m scripts.evaluate_dataset_analyst` from the project root using the existing database, Chroma store and Ollama. The script imports the supplied sample into a temporary directory, runs 15 questions against each dataset, and compares full results with independent reference SQL. It makes real model calls, prints pass/fail/timings, and exits nonzero if any reference comparison fails. Its questions cover the same business concepts as the training set; it is not a held-out generalization benchmark. No resource measurement is claimed.
3. For Docker-hosted Ollama, use the existing working local model endpoint configuration; do not expose or modify the demo. Verify actual model readiness separately.
4. Only after the offline gates pass, refresh the main local deployment using the existing stop/refresh/start/check workflow.
5. Manually select Original and imported CSV/XLSX datasets. Ask total revenue, verify the SQL and result ($2,297,200.86 and $600 for the supplied sample), switch during generation, check histories, reopen saved reports from M3, and export CSV with the correct scoped filename. Test invalid and unavailable IDs, logout/login, and two browser tabs. Do not mark M4 accepted until live evidence is recorded.

## Verification status at package creation

76/76 Node frontend logic tests passed in the isolated source workspace. Python compilation passed. Full Python regression, TypeScript/Vite production build, lint, actual Vanna model evaluation, and Windows/Docker/browser acceptance were not run in that workspace (the pinned dependencies and runtime were not present). All remain required before release. The stable branch, datasets, identity database, vector store, and online demo were not modified.

## Windows acceptance results
- Live LLM benchmark: 30/30 numerically accurate.
- Docker deployment: 10/10 gates passed.
- Dataset switching, query history, CSV exports and stale response prevention: manually confirmed.
