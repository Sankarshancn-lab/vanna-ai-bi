"""Run real local predictive models on Original Superstore and the tiny sample."""
from pathlib import Path
from tempfile import TemporaryDirectory

from api.dataset_library import create_dataset, library_root, read_database, safe_path
from config.settings import PROJECT_ROOT
from src.database_manager import readonly_connection
from src.predictive_analytics import predictive_result, read_monthly
from contextlib import closing


def main() -> int:
    results_ok = True
    for metric in ("revenue", "units", "profit"):
        with readonly_connection() as connection:
            history = read_monthly(connection, metric)
            expected = connection.execute("SELECT SUM(sales), SUM(quantity), SUM(profit) FROM order_items").fetchone()[{"revenue": 0, "units": 1, "profit": 2}[metric]]
        observed = sum(row.value or 0 for row in history.months)
        assert abs(observed - float(expected)) <= max(1e-6, abs(float(expected)) * 1e-9)
        result = predictive_result(history, metric, 6)
        print(f"Original Superstore {metric}: {result['status']}; eligible months={result['eligible_months']}; actual total reconciliation=PASS")
        for score in result["models"]:
            print(f"  {score['model']}: {score['status']}; MAE={score['mae']}; RMSE={score['rmse']}; MAPE={score['mape']}")
        if result["status"] == "ready":
            print(f"  Selected: {result['selected_model']}; forecast months={len(result['forecast'])}; anomaly flags={sum(x['flagged'] for x in result['anomalies'])}")
        results_ok = results_ok and result["status"] == "ready" and len(result["forecast"]) == 6 and all(row["status"] == "ok" for row in result["models"])
    with TemporaryDirectory(prefix="metricloom-m5-") as tmp:
        identity = Path(tmp) / "isolated.sqlite3"
        source = PROJECT_ROOT / "docs" / "product" / "sample_retail_v2.csv"
        entry = create_dataset(identity, "Predictive sample", source.read_bytes(), "utf-8-sig")
        with closing(read_database(safe_path(library_root(identity), entry.id))) as connection:
            sample = predictive_result(read_monthly(connection, "revenue"), "revenue", 6)
        sample_ok = sample["status"] == "insufficient_history" and not sample["forecast"] and not sample["anomalies"] and sample["history"][0]["value"] == 600
        print(f"Imported three-row sample: {'PASS' if sample_ok else 'FAIL'}; {sample['status']}; no fabricated predictions")
        results_ok = results_ok and sample_ok
    print(f"Predictive model acceptance: {'PASS' if results_ok else 'FAIL'}")
    return int(not results_ok)


if __name__ == "__main__":
    raise SystemExit(main())
