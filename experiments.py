"""Aşama 5. Tek faktörlü deneyleri aynı rastgele başlangıç tohumlarıyla çalıştır."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
import hashlib
import json
from pathlib import Path
import sys

import pandas as pd

from config import ExperimentConfig
from src.baselines import cheapest_starts, independent_cost_lower_bound
from src.data_loader import ChargingSession, prepare_sessions, read_acn_records
from src.ga import run_genetic_algorithm
from src.simulation import EPSILON, evaluate_chromosome, simulation_horizon


ROOT = Path(__file__).resolve().parent
DEFAULT_DATA = ROOT / "data" / "raw" / "acn_sessions.json"
DEFAULT_OUTPUT = ROOT / "outputs" / "experiments"


@dataclass
class Trial:
    case: str
    cfg: ExperimentConfig
    seed: int
    sessions: list[ChargingSession]
    origin_hour: float
    lower_bound: float


def scenarios(base: ExperimentConfig) -> dict[str, ExperimentConfig]:
    """Merkez ayarı yalnızca bir kez çalıştır. Diğer her satırda tek alan değişir."""
    return {
        "base": base,
        "pop40": replace(base, population_size=40),
        "pop120": replace(base, population_size=120),
        "mut0": replace(base, mutation_rate=0.0),
        "mut10": replace(base, mutation_rate=0.10),
        "mut40": replace(base, mutation_rate=0.40),
        "cross0": replace(base, crossover_rate=0.0),
        "cross65": replace(base, crossover_rate=0.65),
        "cross100": replace(base, crossover_rate=1.0),
        "small": replace(base, target_session_count=21),
        "large": replace(base, target_session_count=30),
    }


def make_trials(data_path: Path, base: ExperimentConfig) -> list[Trial]:
    records, _ = read_acn_records(data_path)
    if not base.seeds or len(set(base.seeds)) != len(base.seeds):
        raise ValueError("Deney için birbirinden farklı tohumlar gerekli.")
    groups = {}
    cases = scenarios(base)
    for cfg in cases.values():
        count = cfg.target_session_count
        if count in groups:
            continue
        if count > len(records):
            raise ValueError(f"Deney için en az {count} temiz kayıt gerekli.")
        sessions, _, origin = prepare_sessions(records, count, cfg.charger_power_kw, cfg.slot_duration_hours)
        if not sessions:
            raise ValueError(f"İlk {count} kayıtta planlanabilir oturum bulunamadı.")
        hour = origin.hour + origin.minute / 60
        bound = independent_cost_lower_bound(sessions, cfg, hour)
        groups[count] = (sessions, hour, bound)

    # Aynı ayarın tüm koşularını arka arkaya çalıştırmak yerine tohum bazında ilerle.
    return [Trial(name, cfg, seed, *groups[cfg.target_session_count])
            for seed in base.seeds for name, cfg in cases.items()]


def capacity_conflict(trial: Trial) -> tuple[int, int, int, int] | None:
    """En ucuz seçeneklerin kapasiteyi zorunlu olarak aştığı ilk kısa aralığı ara."""
    cfg = trial.cfg
    simultaneous = int((cfg.grid_power_limit_kw + EPSILON) / cfg.charger_power_kw)
    horizon = simulation_horizon(trial.sessions)
    choices = []
    for session in trial.sessions:
        _, starts = cheapest_starts(session, cfg, trial.origin_hour)
        choices.append((starts, session.required_slots))
    for width in range(1, horizon + 1):
        capacity = width * simultaneous
        for left in range(horizon - width + 1):
            right = left + width
            demand = 0
            for starts, duration in choices:
                # Tüm ucuz başlangıçlar arasından bu aralığa en az yük bindireni al.
                least = duration
                for start in starts:
                    begin = left if left > start else start
                    end = right if right < start + duration else start + duration
                    if end <= begin:
                        least = 0
                        break
                    if end - begin < least:
                        least = end - begin
                demand += least
            if demand > capacity:
                return left, right, demand, capacity
    # Bu test kapasite çelişkisi bulamadığında erişilebilirlik hâlâ belirsizdir.
    return None


def check_bounds(data_path: Path) -> None:
    trials = make_trials(data_path, ExperimentConfig())
    seen = set()
    for trial in trials:
        count = trial.cfg.target_session_count
        if count in seen:
            continue
        seen.add(count)
        conflict = capacity_conflict(trial)
        print(f"{len(trial.sessions)} oturum, bağımsız alt sınır {trial.lower_bound:.5f}")
        if conflict is None:
            print("  En ucuz seçeneklerde zorunlu kapasite aşımı saptanmadı.")
        else:
            left, right, demand, capacity = conflict
            print(f"  [{left}, {right}) aralığında en az {demand} araç-dilim gerekir. "
                  f"Kapasite {capacity} araç-dilim. Bu alt sınıra ulaşılamaz.")


def run_trial(trial: Trial) -> tuple[dict, list[dict]]:
    """Süreler yalnızca GA'yı kapsar. Alt sınır GA'ya verilmez."""
    cfg = trial.cfg
    result = run_genetic_algorithm(trial.sessions, cfg, trial.seed, trial.origin_hour)
    ev = result.best_eval
    if evaluate_chromosome(result.best_chromosome, trial.sessions, cfg, trial.origin_hour) != ev:
        raise ValueError("Kaydedilen kromozomun değerlendirmesi tutarsız.")

    history = []
    first_hit = None
    for g in range(cfg.generations + 1):
        valid = result.valid_history[g]
        cost = result.cost_history[g]
        if valid and cost < trial.lower_bound - EPSILON:
            raise ValueError("Geçerli plan bağımsız maliyet alt sınırının altında.")
        hit = valid and abs(cost - trial.lower_bound) <= EPSILON
        if hit and first_hit is None:
            first_hit = g
        history.append({
            "case": trial.case, "seed": trial.seed, "generation": g,
            "evaluations": (g + 1) * cfg.population_size,
            "fitness": result.fitness_history[g], "cost": cost, "valid": valid,
            "bound_hit": hit, "cpu_s": result.cpu_history[g],
            "elapsed_s": result.elapsed_history[g],
        })
    row = {
        "case": trial.case, "seed": trial.seed, "records": cfg.target_session_count,
        "sessions": len(trial.sessions), "population": cfg.population_size,
        "mutation": cfg.mutation_rate, "crossover": cfg.crossover_rate,
        "generations": cfg.generations, "evaluations": history[-1]["evaluations"],
        "target_kwh": ev.target_kwh, "delivered_kwh": ev.delivered_kwh,
        "energy_pct": ev.energy_fulfillment_ratio * 100, "peak_kw": ev.peak_power_kw,
        "grid_violations": ev.grid_violations, "time_violations": ev.time_violations,
        "valid": ev.is_valid, "fitness": ev.fitness, "cost": ev.total_cost,
        "lower_bound": trial.lower_bound, "bound_hit": history[-1]["bound_hit"],
        "first_hit": first_hit, "best_generation": result.best_generation,
        "cpu_s": result.cpu_history[-1], "elapsed_s": result.elapsed_history[-1],
        "starts": json.dumps(result.best_chromosome),
    }
    return row, history


def collect(data_path: Path, output: Path, workers: int) -> None:
    base = ExperimentConfig()
    trials = make_trials(data_path, base)
    results, history = [], []
    print(f"{len(trials)} koşu, {workers} işçi, {base.generations} nesil", flush=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for index, (row, trace) in enumerate(pool.map(run_trial, trials), 1):
            results.append(row)
            history.extend(trace)
            if index % 5 == 0 or index == len(trials):
                print(f"{index}/{len(trials)} koşu tamamlandı.", flush=True)
    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(results).to_csv(output / "runs.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(history).to_csv(output / "history.csv", index=False, encoding="utf-8-sig")
    metadata = {
        "data_sha256": hashlib.sha256(data_path.read_bytes()).hexdigest(),
        "workers": workers, "python": sys.version.split()[0],
        "base": asdict(base), "cases": list(scenarios(base)),
    }
    (output / "settings.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="GA parametre ve problem büyüklüğü deneyleri")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--workers", type=int, default=4, help="Eş zamanlı bağımsız GA koşusu sayısı")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-bound", action="store_true", help="GA çalıştırmadan alt sınırın kapasiteyle uyumunu sına")
    mode.add_argument("--collect-only", action="store_true", help="Sadece ham sonuçları üret")
    mode.add_argument("--report-only", action="store_true", help="Kayıtlı sonuçlardan özet ve grafikleri üret")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("İşçi sayısı pozitif olmalı.")
    try:
        if args.check_bound:
            check_bounds(args.data)
            return
        if not args.report_only:
            collect(args.data, args.output_dir, args.workers)
        if not args.collect_only:
            from src.experiment_report import generate_report
            generate_report(args.output_dir)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Sonuç klasörü: {args.output_dir}")


if __name__ == "__main__":
    main()
