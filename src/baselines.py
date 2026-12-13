"""Çevrimdışı, kesintisiz şarj için iki öncelik kuralı."""

import time
from dataclasses import dataclass

from config import ExperimentConfig, get_tou_tariff
from src.data_loader import ChargingSession
from src.simulation import (
    EPSILON,
    EvaluationResult,
    change_load,
    evaluate_chromosome,
    get_valid_start_bounds,
    grid_excess_kw,
    simulation_horizon,
)


@dataclass
class BaselineResult:
    name: str
    chromosome: list[int | None]  # None = hedefi tamamlayacak kesintisiz aralık bulunamadı.
    evaluation: EvaluationResult
    elapsed_seconds: float


def cheapest_starts(
    session: ChargingSession, cfg: ExperimentConfig, origin_hour: float
) -> tuple[float, list[int]]:
    """Tek aracın minimum maliyetini ve eşit maliyetli tüm başlangıçlarını bul."""
    first, last = get_valid_start_bounds(session)
    cheapest = float("inf")
    costs = []
    for start in range(first, last + 1):
        cost = 0.0
        for k in range(session.required_slots):
            fraction = session.last_slot_fraction if k == session.required_slots - 1 else 1.0
            energy = cfg.charger_power_kw * cfg.slot_duration_hours * fraction
            cost += energy * get_tou_tariff(start + k, origin_hour, cfg.slot_duration_hours)
        costs.append(cost)
        if cost < cheapest:
            cheapest = cost
    starts = []
    for i, cost in enumerate(costs):
        if cost <= cheapest + EPSILON:
            starts.append(first + i)
    return cheapest, starts


def independent_cost_lower_bound(
    sessions: list[ChargingSession], cfg: ExperimentConfig, origin_hour: float = 0.0
) -> float:
    """Ortak güç sınırını kaldırıp tek tek en düşük maliyetleri topla."""
    bound = 0.0
    for session in sessions:
        cheapest, _ = cheapest_starts(session, cfg, origin_hour)
        bound += cheapest
    return bound


def _priority_order(sessions: list[ChargingSession], *, by_deadline: bool) -> list[int]:
    """Ekleme sıralamasıyla önceliği belirle. Girdi ve kromozom sırası değişmez."""
    keys = []
    order = []
    for i, session in enumerate(sessions):
        if by_deadline:
            key = (session.disconnect_time, session.connection_time, session.session_id)
        else:
            key = (session.connection_time, session.session_id)
        keys.append(key)
        order.append(i)
        j = i
        while j > 0 and key < keys[order[j - 1]]:
            order[j] = order[j - 1]
            j -= 1
        order[j] = i
    return order


def _schedule_by_priority(
    sessions: list[ChargingSession],
    cfg: ExperimentConfig,
    priority_order: list[int],
) -> list[int | None]:
    """Her araca, önceki atamaları koruyarak sığdığı ilk tam aralığı ayır."""
    load_kw = [0.0] * simulation_horizon(sessions)
    starts: list[int | None] = [None] * len(sessions)
    for idx in priority_order:
        session = sessions[idx]
        earliest, latest = get_valid_start_bounds(session)
        for start in range(earliest, latest + 1):
            fits = True
            for slot in range(start, start + session.required_slots):
                # Son dilim kısa sürse de başlangıcında araç tam güç çeker.
                new_load = load_kw[slot] + cfg.charger_power_kw
                if grid_excess_kw(new_load, cfg.grid_power_limit_kw) > 0:
                    fits = False
                    break
            if fits:
                starts[idx] = start
                change_load(load_kw, start, session.required_slots, cfg.charger_power_kw)
                break
        # Hiçbir başlangıç uygun değilse yükü değiştirmeden sonraki araca geç.
    return starts


def _run_baseline(
    sessions: list[ChargingSession], cfg: ExperimentConfig, origin_hour: float, *, by_deadline: bool
) -> BaselineResult:
    t0 = time.perf_counter()
    order = _priority_order(sessions, by_deadline=by_deadline)
    starts = _schedule_by_priority(sessions, cfg, order)
    evaluation = evaluate_chromosome(starts, sessions, cfg, origin_hour, allow_unscheduled=True)
    name = "EDF" if by_deadline else "FCFS"
    return BaselineResult(name, starts, evaluation, round(time.perf_counter() - t0, 5))


def run_fcfs(sessions: list[ChargingSession], cfg: ExperimentConfig, origin_hour: float = 0.0) -> BaselineResult:
    """FCFS (First-Come, First-Served) ilk bağlanan araca öncelik verir."""
    return _run_baseline(sessions, cfg, origin_hour, by_deadline=False)


def run_edf(sessions: list[ChargingSession], cfg: ExperimentConfig, origin_hour: float = 0.0) -> BaselineResult:
    """EDF (Earliest Deadline First) en erken ayrılacak araca öncelik verir."""
    return _run_baseline(sessions, cfg, origin_hour, by_deadline=True)
