"""Text report for a completed rolling-origin benchmark."""

from .features import HORIZONS

MODEL_NAMES = {
    "persistence": "Persistence",
    "seasonal_naive": "Seasonal naive",
    "logistic": "Logistic / ridge",
    "lightgbm": "LightGBM",
    "graph_mlp": "Graph MLP",
}


def display(value, digits=3):
    return "—" if value is None else f"{value:.{digits}f}"


def result_table(rows):
    if not rows:
        return ["No forecast cases were scored by every requested method."]
    return [
        "| Lead time | Model | Cases | Below MSP | AUROC | PR-AUC | Brier | Gap MAE (₹/qtl) |",
        "|---:|---|---:|---:|---:|---:|---:|---:|",
        *(f"| {row['horizon']} days | {name} | {row['n']:,} | {row['positive']:,} | "
          f"{display(row['auroc'])} | {display(row['pr_auc'])} | {display(row['brier'])} | "
          f"{display(row['gap_mae_inr_qtl'], 2)} |" for horizon in HORIZONS
          for model, name in MODEL_NAMES.items() for row in rows
          if row["horizon"] == horizon and row["model"] == model),
    ]


def benchmark_report(result):
    meta = result["metadata"]
    comparison = result["comparison"]
    coverage = meta["data_coverage"]
    trained = [row for row in comparison if row["method_set"] == "trained"]
    lines = [
        "# Below-MSP historical benchmark", "",
        f"Observation window {meta['start']} through {meta['end']}. The sample contains "
        f"{meta['area_pairs']:,} mandi-crop series and uses a {meta['origin_stride_days']}-day "
        "forecast-origin stride.", "",
        "| State | District | Crop | Mandis | Price days retained | With matched arrivals |",
        "|---|---|---|---:|---:|---:|",
    ]
    for row in coverage:
        location = [row[field].replace("_", " ").title() for field in ("state", "district", "commodity")]
        lines.append(f"| {' | '.join(location)} | {row['markets']:,} | {row['market_days']:,} | "
                     f"{row['arrival_matched_days']:,} |")
    lines += [
        "", "## Persistence and trained models", "",
        *result_table([row for row in trained if row["cohort"] == "all"]), "",
        "## Comparison including the seasonal baseline", "",
        *result_table([row for row in comparison if row["method_set"] == "all" and row["cohort"] == "all"]), "",
        "## Possible new crossings", "",
        "The latest eligible quote was at or above MSP for every case in this subset.", "",
        *result_table([row for row in trained if row["cohort"] == "latest_at_or_above_msp"]), "",
        "## Evaluation notes", "",
        "- Each marketing-season fold trains on earlier labels. Targets require an eligible observation on the exact forecast date.",
        f"- Historical revisions are evaluated using the archived snapshot and a simulated "
        f"{meta['simulated_price_reporting_lag_days']}-day market reporting lag.",
        "- Each table compares its methods on the same forecast cases at each lead time. "
        "Availability of prior-year quotes limits the seasonal baseline. "
        "The JSON includes performance on each method's available cases and reliability bins.",
        "- PR-AUC uses average precision. Lower Brier and gap MAE are better. "
        "Expected gap measures the nonnegative downside below MSP.",
        "- Results describe the covered crops, districts and reporting days.", "",
    ]
    if not any(meta["context_counts"].values()):
        lines += ["This run uses market prices, arrivals, MSP and district-level price comparisons. "
                  "The archive contains no weather, harvest, procurement or coordinate records.", ""]
    lines += [f"The reporting screen excluded {meta['quality_excluded_quote_rows']:,} quote rows.", ""]
    if meta["source_counts"].get("ceda"):
        lines += [
            "Data credit. [CEDA Agri Market Data, Centre for Economic Data & Analysis, Ashoka University]"
            "(https://agmarknet.ceda.ashoka.edu.in/).", "",
        ]
    return "\n".join(lines)
