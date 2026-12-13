from dataclasses import dataclass
from typing import Sequence

from config import ExperimentConfig, get_tou_tariff
from src.data_loader import ChargingSession


EPSILON = 1e-9  # Ondalık hesaplardan kalan sayısal gürültü için.


@dataclass
class EvaluationResult:
    fitness: float
    total_cost: float
    delivered_kwh: float
    target_kwh: float
    completed_sessions: int       # Enerji hedefini karşılayan oturum sayısı
    energy_fulfillment_ratio: float
    peak_power_kw: float
    grid_violations: int           # Sınırın aşıldığı dilim sayısı
    time_violations: int           # Geçerli başlangıç aralığına toplam uzaklık (dilim)
    is_valid: bool
    slot_power_profile: list[float]  # Her dilimde görülen en yüksek güç (kW)
    slot_energy_kwh: list[float]     # Aynı dilimde aktarılan enerji (kWh)
    unmet_kwh: float
    grid_excess_kw_slots: float
    energy_penalty: float
    grid_penalty: float
    time_penalty: float


def get_valid_start_bounds(session: ChargingSession) -> tuple[int, int]:
    """Oturumun başlayabileceği ilk ve son dilim, iki sınır da dahil."""
    if session.latest_start_slot < session.arrival_slot:
        raise ValueError(f"{session.session_id} için geçerli başlangıç zamanı yok.")
    return session.arrival_slot, session.latest_start_slot


def _check_chromosome(
    chromosome: Sequence[int | None], sessions: list[ChargingSession], *, allow_unscheduled: bool = False
) -> None:
    if not sessions or len(chromosome) != len(sessions):
        raise ValueError("En az bir oturum ve her oturum için tam bir başlangıç değeri gerekli.")
    for start in chromosome:
        if allow_unscheduled and start is None:
            continue
        if type(start) is not int:
            raise ValueError("Başlangıç dilimleri tam sayı olmalı.")


def simulation_horizon(sessions: list[ChargingSession]) -> int:
    """Son aracın ayrıldığı kısmi dilim dahil simülasyon uzunluğu."""
    horizon = 0
    for session in sessions:
        if session.departure_slot > horizon:
            horizon = session.departure_slot
    return horizon


def grid_excess_kw(power_kw: float, limit_kw: float) -> float:
    """Dilim başındaki anlık güç sınırını aşan kısım."""
    if power_kw > limit_kw + EPSILON:
        return power_kw - limit_kw
    return 0.0


def change_load(load_kw: list[float], start: int, duration: int, delta_kw: float) -> None:
    """Geçerli bir şarjı ekler veya çıkarır. Kısmi dilimde de tam güç çekilir."""
    for slot in range(start, start + duration):
        load_kw[slot] += delta_kw


def _extra_excess(load_kw: list[float], start: int, duration: int, cfg: ExperimentConfig) -> float:
    """Bu aracı eklemenin toplam aşıma katkısı (kW-dilim)."""
    increase = 0.0
    limit = cfg.grid_power_limit_kw
    for slot in range(start, start + duration):
        power = load_kw[slot]
        increase += grid_excess_kw(power + cfg.charger_power_kw, limit) - grid_excess_kw(power, limit)
    return increase


def repair_chromosome(
    chromosome: list[int],
    sessions: list[ChargingSession],
    cfg: ExperimentConfig,
) -> list[int]:
    """Zaman ihlallerini düzeltir, ardından yalnızca güç aşımını azaltan hamleler yapar."""
    _check_chromosome(chromosome, sessions)
    repaired = []
    load = [0.0] * simulation_horizon(sessions)
    for i, session in enumerate(sessions):
        first, last = get_valid_start_bounds(session)
        start = chromosome[i]
        if start < first:
            start = first
        elif start > last:
            start = last
        repaired.append(start)
        change_load(load, start, session.required_slots, cfg.charger_power_kw)

    # Her değişiklik toplam aşımı kesin olarak azaltır. Çözülemeyen ihlaller
    # değerlendirmeye kalır. Geçerli bir planın genleri korunur.
    improved = True
    while improved:
        improved = False
        for i, session in enumerate(sessions):
            first, last = get_valid_start_bounds(session)
            if first == last:
                continue
            start = repaired[i]
            duration = session.required_slots
            for slot in range(start, start + duration):
                if grid_excess_kw(load[slot], cfg.grid_power_limit_kw) > 0:
                    break
            else:
                continue

            change_load(load, start, duration, -cfg.charger_power_kw)
            best_start = start
            best_excess = _extra_excess(load, start, duration, cfg)
            for candidate in range(first, last + 1):
                if candidate == start:
                    continue
                excess = _extra_excess(load, candidate, duration, cfg)
                if excess < best_excess - EPSILON:
                    best_start = candidate
                    best_excess = excess
                elif abs(excess - best_excess) <= EPSILON and abs(candidate - start) < abs(best_start - start):
                    best_start = candidate

            change_load(load, best_start, duration, cfg.charger_power_kw)
            if best_start != start:
                repaired[i] = best_start
                improved = True

    return repaired


def evaluate_chromosome(
    chromosome: Sequence[int | None],
    sessions: list[ChargingSession],
    cfg: ExperimentConfig,
    origin_hour: float = 0.0,
    *,
    allow_unscheduled: bool = False,
) -> EvaluationResult:
    """Aynı hedef kümesini değerlendirir. Yalnızca baz yöntemlerde boş atama kabul edilir."""
    _check_chromosome(chromosome, sessions, allow_unscheduled=allow_unscheduled)
    horizon = simulation_horizon(sessions)
    slot_powers = [0.0] * horizon
    slot_energy = [0.0] * horizon
    target_kwh = 0.0
    unmet_kwh = 0.0
    completed_sessions = 0
    time_violations = 0

    for i, session in enumerate(sessions):
        start = chromosome[i]
        target_kwh += session.kwh_target
        if start is None:
            # Yer ayrılamayan araç güç çekmez. Hedefi paydada ve açıkta kalır.
            unmet_kwh += session.kwh_target
            continue
        if start < session.arrival_slot:
            time_violations += session.arrival_slot - start
        if start > session.latest_start_slot:
            time_violations += start - session.latest_start_slot

        supplied = 0.0
        for k in range(session.required_slots):
            slot = start + k
            if slot < session.arrival_slot or slot >= session.departure_slot:
                continue

            fraction = 1.0
            if k == session.required_slots - 1:
                fraction = session.last_slot_fraction
            if slot == session.departure_slot - 1 and fraction > session.last_available_fraction:
                fraction = session.last_available_fraction

            # Dilim içinde yeni şarj başlamaz. Pik güç dilim başında görülür.
            # Şarj erken biterse yalnızca süre ve dolayısıyla enerji azalır.
            slot_powers[slot] += cfg.charger_power_kw
            energy = cfg.charger_power_kw * cfg.slot_duration_hours * fraction
            slot_energy[slot] += energy
            supplied += energy

        deficit = session.kwh_target - supplied
        if deficit > EPSILON:
            unmet_kwh += deficit
        else:
            completed_sessions += 1

    total_cost = 0.0
    peak_power = 0.0
    grid_violations = 0
    grid_excess = 0.0
    for slot in range(horizon):
        if slot_energy[slot] > 0:
            tariff = get_tou_tariff(slot, origin_hour, cfg.slot_duration_hours)
            total_cost += slot_energy[slot] * tariff
        if slot_powers[slot] > peak_power:
            peak_power = slot_powers[slot]
        excess = grid_excess_kw(slot_powers[slot], cfg.grid_power_limit_kw)
        if excess > 0:
            grid_violations += 1
            grid_excess += excess

    delivered_kwh = target_kwh - unmet_kwh
    energy_penalty = cfg.penalty_unmet_energy * unmet_kwh
    grid_penalty = cfg.penalty_grid_excess * grid_excess
    time_penalty = cfg.penalty_time_window * time_violations
    fitness = total_cost + energy_penalty + grid_penalty + time_penalty
    is_valid = grid_violations == 0 and time_violations == 0 and unmet_kwh == 0

    return EvaluationResult(
        fitness=fitness,
        total_cost=total_cost,
        delivered_kwh=delivered_kwh,
        target_kwh=target_kwh,
        completed_sessions=completed_sessions,
        energy_fulfillment_ratio=delivered_kwh / target_kwh,
        peak_power_kw=peak_power,
        grid_violations=grid_violations,
        time_violations=time_violations,
        is_valid=is_valid,
        slot_power_profile=slot_powers,
        slot_energy_kwh=slot_energy,
        unmet_kwh=unmet_kwh,
        grid_excess_kw_slots=grid_excess,
        energy_penalty=energy_penalty,
        grid_penalty=grid_penalty,
        time_penalty=time_penalty,
    )
