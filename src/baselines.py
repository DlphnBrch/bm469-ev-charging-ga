import time
from dataclasses import dataclass
from typing import List
from config import ExperimentConfig
from src.data_loader import ChargingSession
from src.simulation import EvaluationResult, evaluate_chromosome, get_valid_start_bounds


@dataclass
class BaselineResult:
    name: str
    chromosome: List[int]
    evaluation: EvaluationResult
    elapsed_seconds: float


def _schedule_by_priority(
    sessions: List[ChargingSession],
    cfg: ExperimentConfig,
    priority_order: List[int],
    origin_hour: float = 0.0,
) -> List[int]:
    """
    Verilen öncelik sırasına göre her araca şebeke güç sınırını aşmayacağı
    en erken kesintisiz başlangıç slotunu atar. Sığmazsa yine en erken geçerli
    başlangıç slotuna koyar (ceza fonksiyonu ihlali yakalar).
    """
    horizon = max(s.departure_slot for s in sessions) + 5
    slot_load = [0.0] * horizon
    assigned_starts = [0] * len(sessions)

    for idx in priority_order:
        s = sessions[idx]
        earliest, latest = get_valid_start_bounds(s)
        chosen_start = earliest

        for candidate in range(earliest, latest + 1):
            fits = True
            for k in range(s.required_slots):
                slot_idx = candidate + k
                frac = s.last_slot_fraction if k == s.required_slots - 1 else 1.0
                power = cfg.charger_power_kw * frac
                if slot_load[slot_idx] + power > cfg.grid_power_limit_kw + 1e-6:
                    fits = False
                    break
            if fits:
                chosen_start = candidate
                break

        assigned_starts[idx] = chosen_start
        for k in range(s.required_slots):
            slot_idx = chosen_start + k
            frac = s.last_slot_fraction if k == s.required_slots - 1 else 1.0
            slot_load[slot_idx] += cfg.charger_power_kw * frac

    return assigned_starts


def run_fcfs(sessions: List[ChargingSession], cfg: ExperimentConfig, origin_hour: float = 0.0) -> BaselineResult:
    """FCFS (First-Come, First-Served): İlk bağlanan araca öncelik verir."""
    t0 = time.perf_counter()
    order = sorted(range(len(sessions)), key=lambda i: (sessions[i].connection_time, sessions[i].session_id))
    chrom = _schedule_by_priority(sessions, cfg, order, origin_hour)
    ev = evaluate_chromosome(chrom, sessions, cfg, origin_hour)
    return BaselineResult("FCFS", chrom, ev, round(time.perf_counter() - t0, 5))


def run_edf(sessions: List[ChargingSession], cfg: ExperimentConfig, origin_hour: float = 0.0) -> BaselineResult:
    """EDF (Earliest Deadline First): Ayrılış zamanı en yakın araca öncelik verir."""
    t0 = time.perf_counter()
    order = sorted(range(len(sessions)), key=lambda i: (sessions[i].disconnect_time, sessions[i].connection_time))
    chrom = _schedule_by_priority(sessions, cfg, order, origin_hour)
    ev = evaluate_chromosome(chrom, sessions, cfg, origin_hour)
    return BaselineResult("EDF", chrom, ev, round(time.perf_counter() - t0, 5))