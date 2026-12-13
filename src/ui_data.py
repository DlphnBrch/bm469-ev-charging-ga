"""Yerel şarj paneli için anonim, JSON uyumlu sonuçlar."""

import csv
import json
import math
import re
from pathlib import Path

from config import ExperimentConfig, get_tou_tariff
from src.baselines import independent_cost_lower_bound, run_edf, run_fcfs
from src.data_loader import load_acn_sessions
from src.ga import run_genetic_algorithm
from src.simulation import evaluate_chromosome, simulation_horizon


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "acn_sessions.json"
OUTPUTS = ROOT / "outputs"
COUNT = 25


def _plan(starts, result):
    return {
        "starts": starts, "power": result.slot_power_profile, "cost": result.total_cost,
        "delivered": result.delivered_kwh, "target": result.target_kwh,
        "completed": result.completed_sessions, "valid": result.is_valid,
        "peak": result.peak_power_kw, "excess": result.grid_excess_kw_slots,
        "unmet": result.unmet_kwh,
    }


def _group(offset, cfg):
    if type(offset) is not int or offset not in (0, COUNT):
        raise ValueError("Kayıt grubu 1–25 veya 26–50 olmalı.")
    if not DATA.is_file():
        raise ValueError("data/raw/acn_sessions.json bulunamadı. ACN-Data dosyasını ekleyin.")
    try:
        sessions, excluded, origin = load_acn_sessions(
            DATA, COUNT, cfg.charger_power_kw, cfg.slot_duration_hours, offset=offset
        )
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise ValueError("ACN-Data dosyası okunamadı. Kayıtları ve saat dilimini kontrol edin.") from exc
    if not sessions or len(sessions) + len(excluded) != COUNT:
        raise ValueError("Seçilen grupta 25 kayıt ve en az bir uygun oturum gerekli.")
    hour = origin.hour + origin.minute / 60
    plans = {}
    for method in (run_fcfs, run_edf):
        result = method(sessions, cfg, hour)
        plans[result.name.lower()] = _plan(result.chromosome, result.evaluation)
    # Tanımlayıcı olarak sadece bu gruptaki sıra numarası kullanılır.
    group = {
        "offset": offset, "count": COUNT, "origin": origin.isoformat(),
        "slotHours": cfg.slot_duration_hours, "charger": cfg.charger_power_kw,
        "limit": cfg.grid_power_limit_kw,
        "bound": independent_cost_lower_bound(sessions, cfg, hour),
        "tariffs": [get_tou_tariff(i, hour, cfg.slot_duration_hours)
                    for i in range(simulation_horizon(sessions))],
        "sessions": [{
            "id": i, "kwh": s.kwh_target,
            "arrival": (s.connection_time - origin).total_seconds() / (3600 * cfg.slot_duration_hours),
            "departure": s.departure_position, "first": s.arrival_slot, "last": s.latest_start_slot,
            "duration": s.required_slots - 1 + s.last_slot_fraction,
        } for i, s in enumerate(sessions, 1)],
        "plans": plans,
        "config": {
            "population": cfg.population_size, "generations": cfg.generations,
            "mutation": cfg.mutation_rate, "crossover": cfg.crossover_rate,
        },
    }
    return group, sessions, hour


def _rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        yield from csv.DictReader(file)


def _number(text):
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise ValueError("Geçersiz ölçüm.")
    return value


def _history(group):
    """Ayrı deney dizinindeki eğriyi yalnızca aynı referans planıyla eşleşirse göster."""
    if group["offset"] != 0:
        return []
    directory = OUTPUTS / "experiments"
    seed = str(group["seed"])
    ga = group["plans"]["ga"]
    cfg = group["config"]
    try:
        row = next(r for r in _rows(directory / "runs.csv") if r["case"] == "base" and r["seed"] == seed)
        if (json.loads(row["starts"]) != ga["starts"]
                or any(float(row[k]) != v for k, v in cfg.items())):
            return []
        history = [
            {"generation": int(r["generation"]), "cost": _number(r["cost"]), "valid": r["valid"] == "True"}
            for r in _rows(directory / "history.csv") if r["case"] == "base" and r["seed"] == seed
        ]
        if (len(history) == cfg["generations"] + 1
                and all(r["generation"] == i for i, r in enumerate(history))
                and abs(history[-1]["cost"] - ga["cost"]) < 1e-8 and history[-1]["valid"] == ga["valid"]):
            return history
    except (OSError, StopIteration, KeyError, ValueError, TypeError, csv.Error):
        pass  # Parametre deneyleri isteğe bağlıdır.
    return []


def saved_group(offset: int) -> dict:
    """Kaydedilmiş başlangıçları geçerli veriyle karşılaştırıp yeniden puanla."""
    cfg = ExperimentConfig()
    group, sessions, hour = _group(offset, cfg)
    directory = OUTPUTS / "26-50" if offset else OUTPUTS
    command = "python run.py" + (" --offset 25 --count 25 --output-dir outputs/26-50" if offset else "")
    try:
        rows = list(_rows(directory / "session_plans.csv"))
        if len(rows) != len(sessions):
            raise ValueError
        name = next(k for k in rows[0] if re.fullmatch(r"GA \(seed \d+\)", k))
        seed = int(name[9:-1])
        starts = []
        for i, (row, session) in enumerate(zip(rows, sessions)):
            if (int(row["Oturum"]) != i + 1
                    or abs(_number(row["Hedef (kWh)"]) - session.kwh_target) > 1e-8
                    or int(row["İlk başlangıç"]) != session.arrival_slot
                    or int(row["Son başlangıç"]) != session.latest_start_slot
                    or int(row["Gereken dilim"]) != session.required_slots):
                raise ValueError
            for method in ("fcfs", "edf"):
                value = row[method.upper()]
                start = None if value == "Atanamadı" else int(value)
                if start != group["plans"][method]["starts"][i]:
                    raise ValueError
            start = int(row[name])
            if not session.arrival_slot <= start <= session.latest_start_slot:
                raise ValueError
            starts.append(start)
        ga = evaluate_chromosome(starts, sessions, cfg, hour)
        runs = []
        for row in _rows(directory / "ga_runs.csv"):
            if (int(row["Oturum"]) != len(sessions)
                    or abs(_number(row["Hedef (kWh)"]) - ga.target_kwh) > 0.00001):
                raise ValueError
            runs.append({
                "seed": int(row["Seed"]), "generation": int(row["En iyi nesil"]),
                "cost": _number(row["Maliyet"]), "peak": _number(row["Pik Güç (kW)"]),
                "seconds": _number(row["Süre (sn)"]), "valid": {"True": True, "False": False}[row["Geçerli"]],
            })
        best = next(r for r in runs if r["seed"] == seed)
        if (abs(best["cost"] - ga.total_cost) > 0.00001 or best["peak"] != ga.peak_power_kw
                or best["valid"] != ga.is_valid or [r["seed"] for r in runs] != cfg.seeds):
            raise ValueError
    except (OSError, StopIteration, KeyError, ValueError, TypeError, csv.Error) as exc:
        raise ValueError(f"Kayıtlı plan eksik veya veriyle uyumsuz. Yeniden çalıştırın → {command}") from exc

    group.update(seed=seed, runs=runs)
    group["plans"]["ga"] = _plan(starts, ga)
    group["history"] = _history(group)
    return group


def simulate(offset: int, seed: int, population: int, generations: int, mutation: float, crossover: float) -> dict:
    """Tek GA koşusunun sonuçlarını döndür. Arşivdeki sonuçları değiştirme."""
    cfg = ExperimentConfig(population_size=population, generations=generations,
                           mutation_rate=mutation, crossover_rate=crossover)
    group, sessions, hour = _group(offset, cfg)
    result = run_genetic_algorithm(sessions, cfg, seed, hour)
    ga = result.best_eval
    group["plans"]["ga"] = _plan(result.best_chromosome, ga)
    group["seed"] = seed
    group["runs"] = [{
        "seed": seed, "generation": result.best_generation, "cost": ga.total_cost,
        "peak": ga.peak_power_kw, "seconds": result.elapsed_seconds, "valid": ga.is_valid,
    }]
    group["history"] = [
        {"generation": i, "cost": cost, "valid": result.valid_history[i]}
        for i, cost in enumerate(result.cost_history)
    ]
    return group
