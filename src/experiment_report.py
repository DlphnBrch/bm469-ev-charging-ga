"""Kaydedilmiş GA koşularını özetler. İstatistikler algoritmanın kararlarına girmez."""

import json
from pathlib import Path

import pandas as pd


def validate_results(runs: pd.DataFrame, history: pd.DataFrame, settings: dict) -> None:
    """Eksik veya yinelenmiş koşuların başarı oranını değiştirmesine izin verme."""
    keys = ["case", "seed"]
    expected = {(case, seed) for case in settings["cases"] for seed in settings["base"]["seeds"]}
    if runs.duplicated(keys).any() or set(zip(runs["case"], runs["seed"])) != expected:
        raise ValueError("Koşullar veya başlangıç tohumları eksik ya da tekrarlanmış.")
    last = settings["base"]["generations"]
    if (history.duplicated(keys + ["generation"]).any()
            or set(zip(history["case"], history["seed"])) != expected
            or not history["generation"].between(0, last).all()
            or len(history) != (last + 1) * len(runs)):
        raise ValueError("Nesil kayıtları eksik veya tekrarlanmış.")
    end = history[history["generation"] == last].set_index(keys).sort_index()
    final = runs.set_index(keys).sort_index()
    for field in ("valid", "bound_hit", "fitness", "cost", "evaluations"):
        if not final[field].equals(end[field]):
            raise ValueError(f"Son nesil ile koşu kaydı uyuşmuyor: {field}")


def statistics_for(group: pd.DataFrame, bound: float) -> dict:
    """Maliyet için geçerli planları, süre ve başarı oranı için tüm koşuları kullan."""
    costs = group.loc[group["valid"], "cost"]
    count = len(group)
    hits = int(group["bound_hit"].sum())
    gap = (costs.mean() - bound) * 100 / bound if bound > 0 else float("nan")
    if abs(gap) < 1e-9:
        gap = 0.0
    return {
        "runs": count, "valid_runs": len(costs), "valid_pct": 100 * len(costs) / count,
        "bound_hits": hits, "bound_hit_pct": 100 * hits / count,
        "lower_bound": bound, "mean_gap_pct": gap,
        "mean_cost": costs.mean(), "std_cost": costs.std(ddof=1),
        "min_cost": costs.min(), "max_cost": costs.max(),
        "mean_cpu_s": group["cpu_s"].mean(), "std_cpu_s": group["cpu_s"].std(ddof=1),
        "mean_elapsed_s": group["elapsed_s"].mean(),
    }


def summarize(runs: pd.DataFrame, history: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Aynı tohumların farklı nesil bütçelerindeki durumlarını ayrı raporla."""
    summaries, checkpoints = [], []
    for name, group in runs.groupby("case", sort=False):
        first = group.iloc[0]
        bound = first["lower_bound"]
        fields = ("case", "records", "sessions", "target_kwh", "population", "mutation",
                  "crossover", "generations", "evaluations")
        row = {key: first[key] for key in fields}
        row.update(statistics_for(group, bound))
        hits = group.loc[group["bound_hit"], "first_hit"]
        row["median_first_hit"] = hits.median() if len(hits) else float("nan")
        summaries.append(row)
        trace = history[history["case"] == name]
        last = int(first["generations"])
        for g in sorted({0, 10, 25, 50, 75, 100, last}):
            if g > last:
                continue
            sample = trace[trace["generation"] == g]
            checkpoints.append({
                "case": name, "generation": g, "evaluations": (g + 1) * first["population"],
                **statistics_for(sample, bound),
            })
    return pd.DataFrame(summaries), pd.DataFrame(checkpoints)


def generate_report(output: Path) -> None:
    settings = json.loads((output / "settings.json").read_text(encoding="utf-8"))
    runs = pd.read_csv(output / "runs.csv")
    history = pd.read_csv(output / "history.csv")
    validate_results(runs, history, settings)
    summary, generations = summarize(runs, history)
    for filename, table in (("summary", summary), ("generations", generations)):
        table.round(7).to_csv(output / f"{filename}.csv", index=False, encoding="utf-8-sig")
    from src.experiment_plots import draw_experiments
    draw_experiments(summary.set_index("case"), history, output)
    print(summary[["case", "sessions", "valid_runs", "bound_hits", "mean_cost",
                   "std_cost", "mean_gap_pct", "mean_cpu_s"]].round(5).to_string(index=False))
