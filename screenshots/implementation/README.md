# Implementation evidence

**Project:** SQL Business Intelligence with Vanna AI  
**Internship:** Cynaris Solutions  
**Capture date:** 18 December 2026

These screenshots document the verified implementation milestone. They show actual
local execution and exploratory data analysis, not the planned Streamlit interface.

## 1. Data quality validation

17 of 17 validation checks passed on 9,994 records and 21 columns.

![Data quality validation](01_data_quality_validation.png)

## 2. Vanna knowledge training and retrieval

One schema entry, 28 business documentation entries and 20 SQL examples were
stored; the retrieval probe returned one DDL entry, five docs and three SQL examples.

![Vanna knowledge training](02_vanna_knowledge_training.png)

## 3. Executive business dashboard

Six key business indicators for the Superstore reporting period (2014–2017).

![Executive KPI dashboard](03_executive_kpi_dashboard.png)

## 4. Monthly revenue and profitability

Monthly revenue, a three-month rolling average and monthly profit/loss.

![Monthly revenue and profitability](04_monthly_revenue_profit.png)

## 5. Natural language-to-SQL demonstration

The regional revenue and profit question returned four rows through the
read-only SQL query service. The captured run completed in 1.599 seconds.

![Natural language to SQL](05_natural_language_sql.png)

## 6. Held-out evaluation

All ten previously unseen benchmark questions passed SQL policy checks,
executed successfully and matched independently written reference queries.
This run achieved 100% execution accuracy on the ten-question benchmark
and a mean generation attempt time of 1.194 seconds. These metrics do not
establish accuracy on all possible business questions.

![AI accuracy evaluation](06_ai_accuracy_evaluation.png)
