# MetricLoom BI — M3 Advanced AI Analyst acceptance

## Scope and architecture

The existing Vanna AI / Ollama / ChromaDB / read-only SQL backend remains unchanged. The updated Analyst route is lazy-loaded and uses the same POST /api/v1/analyst/query endpoint; the only transmitted fields are the current question and selected max_rows. The existing Overview route and all dashboard files stay intact.

- Chat-style independent analysis requests with up to 12 recent turns and a 2 MB encoded session-history budget. History lives in the current browser tab, not on the server; it can be cleared and is restored on reload. A restored pending turn is marked interrupted, never success. Oldest entries are removed to meet limits without cutting result rows. In-flight requests survive navigation inside the workspace.
- Strict runtime validation for successful API responses, row widths/counts/limits, values, matching question and observed timings. An invalid response is not displayed as a successful answer. Values outside the safe JavaScript integer range are rejected instead of silently losing integer precision.
- Single-value answers appear in KPI cards, with exact values available in the result table. Unique ISO date/month or explicit year labels with compatible numeric measures use a line chart (up to 120 points). Unique categorical labels with numeric measures use a bar chart (up to 20 groups). Multiple measures are selected individually so unlike units do not share an axis. Ambiguous, duplicate, large, mixed-type or multidimensional results fall back to the exact table rather than inventing aggregations or cropping rows. Nulls are not zero.
- Deterministic summaries describe returned SQL values, scope and ties; no second LLM call. Known monetary aliases are displayed in USD; uncertain units are not inferred. This is not a guarantee that the generated SQL is semantically correct for the question. Review SQL and reconcile important figures.
- Detailed result tables page 25/50/100 rows at a time. CSV exports all returned rows (not just the visible page), with original column order and values, escaping and protection against formula injection. A truncated result is explicitly marked; CSV cannot recover omitted database rows.
- Generated SQL, copy with manual fallback, observed generation/execution/total timing, retry and edit controls. Controlled API failures, empty results, busy responses, malformed responses, and local service unavailability have clear states.
- Each question is independent. Clear referential fragments prompt the user to restate a complete business question. Conversation history is not sent to the model. Authenticated or durable server-side history, multi-turn query context, saved reports and other data sources remain later milestones.

## Local verification

From frontend:

```cmd
node --test tests/overview_logic.test.mjs tests/overview_stage3.test.mjs tests/analyst_logic.test.mjs
npm run build
npm run lint
```

From project root with the existing virtual environment:

```cmd
python -m pytest -q
python -m ruff check .
python -m pip check
curl.exe --max-time 15 http://127.0.0.1:8000/api/v1/readiness
git status --short
```

## Real-data acceptance

1. Open /analyst on the running Vite instance. Ask **What is the total revenue?** Confirm SQL-backed revenue $2,297,200.86 (raw precision approximately 2297200.8603), one row, a scalar answer, SQL and observed timings. Open Table and export CSV. Compare the exact value with the verified database metric, not just the formatted card.
2. Ask **Show monthly revenue trends for 2017.** Confirm 12 month rows if SQL asks for a complete recorded year, date ordering, chart when the shape is eligible, and exact table values. December 2017 revenue reference $83,829.32; November 2017 $118,447.83. If SQL uses different aliases/types or a non-chartable shape, inspect the table rather than forcing a chart.
3. Ask **Show revenue and profit by region.** Confirm four distinct regions, West revenue $725,457.82, and separate measure selection when the result has one region label and numeric measures. Compare returned records with the dashboard regional context.
4. Ask a detailed query with 100-row limit (e.g., show order IDs, product names and sales). If truncated, confirm explicit notice, pagination and CSV containing exactly the returned rows plus header. SQL output may differ with model behavior, so inspect SQL and do not claim a benchmark pass from UI alone.
5. Ask another independent question. Confirm earlier turns remain visible, reload restores tab history, and navigation to Overview and back retains results without re-running queries; copy SQL, clear history after confirmation. Ask "What about 2017?" to verify explicit unsupported-context guidance.
6. Confirm a rejected generated query produces an error rather than a fabricated result; backend SQL policy remains the final enforcement layer. Check unavailable Ollama / backend readiness and retry after recovery. Avoid intentionally running destructive SQL against production databases. Verify 360, 768 and 1440 CSS px and both themes, keyboard operation and console behavior.

## Evidence and limits

Source-workspace tests use isolated SQL fixtures and mocked Analyst API transport. They verify frontend processing and interactions, not live Vanna SQL generation accuracy. The real Superstore database/configuration and model were not included in the source archive. Rerun the existing 287-test backend suite and live benchmark questions on Windows before accepting M3.

| M3 work package | Evidence requirement |
|---|---|
| Source audit and API request/response handling | Unit tests and guarded source |
| Independent conversation history | Unit and fixture browser checks |
| Result inference and deterministic summaries | Unit and fixture browser checks |
| UI, SQL transparency, CSV, errors | Unit and fixture browser checks |
| Quality, regressions and safe installer | Build/lint, browser and installer tests |
| Live Windows acceptance | Actual Vanna requests and dataset reconciliation |

## Source-workspace QA results

| Check | Result |
|---|---|
| Original dashboard logic tests | 22/22 passed |
| New Analyst logic tests | 19/19 passed |
| Combined frontend logic tests | 41/41 passed |
| TypeScript and production build | Passed |
| ESLint | Passed |
| New Analyst browser fixture checks | 39/39 passed |
| Existing dashboard browser fixture regression checks | 40/40 passed |
| Unexpected browser console/page errors | 0 |
| Responsive document overflow (360/768/1440, both themes) | Passed |
| Installer baseline check, dry-run, intended paths, idempotence, exact rollback, conflict checks and injected write-failure rollback | Passed |

Live Windows acceptance remains pending. Project progress is tracked by accepted work packages, not source-line count or assumed model accuracy.
